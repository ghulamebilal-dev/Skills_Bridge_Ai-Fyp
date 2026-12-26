"""Durable asynchronous email worker.

Run as a separate process/service (``python -m app.worker``). It claims due
rows from ``email_deliveries`` atomically, decrypts the template context just
in memory, delivers once over verified-TLS SMTP, records the outcome and
schedules retries with bounded exponential backoff. Terminal states clear the
encrypted payload so tokens/OTP codes do not linger at rest.

Delivery lifecycle:
  queued -> processing -> sent (SMTP accepted) -> delivered/bounced/complained
                      \\-> retrying -> processing ... -> failed (exhausted/permanent)

Any worker can crash mid-delivery: a lease older than
``EMAIL_WORKER_LEASE_SECONDS`` is recovered by the next worker cycle (retried
if attempts remain, otherwise marked failed).
"""
from __future__ import annotations

import logging
import os
import signal
import socket
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.email import (_deliver_once, new_message_id, normalize_message_id,
                            render_template)
from app.core.email_crypto import (EmailPayloadError, decrypt_context,
                                   sanitize_error)
from app.db.models_prod import EmailDelivery
from app.db.session import SessionLocal

log = logging.getLogger("skillbridge.email.worker")

_CLAIMABLE = ("queued", "retrying")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def default_worker_id() -> str:
    return f"{socket.gethostname()}:{os.getpid()}:{uuid.uuid4().hex[:8]}"[:80]


def build_ssl_context(settings: Settings | None = None):
    """Expose the verified SMTP TLS context factory for diagnostics/tests."""
    from app.core.email import _smtp_ssl_context
    return _smtp_ssl_context(settings or get_settings())


def recover_stale_leases(db: Session, *, settings: Settings | None = None,
                         now: datetime | None = None,
                         lease_seconds: int | None = None) -> int:
    """Requeue (or fail) rows abandoned in `processing` by a dead worker."""
    s = settings or get_settings()
    now = now or _utcnow()
    lease = int(lease_seconds if lease_seconds is not None
                else s.email_worker_lease_seconds)
    cutoff = now - timedelta(seconds=max(1, lease))
    rows = db.scalars(select(EmailDelivery).where(
        EmailDelivery.status == "processing",
        or_(EmailDelivery.locked_at.is_(None),
            EmailDelivery.locked_at <= cutoff))).all()
    recovered = 0
    for row in rows:
        recovered += 1
        row.locked_at = None
        row.locked_by = None
        row.next_attempt_at = None
        if (row.attempts or 0) >= (row.max_attempts or 1):
            row.status = "failed"
            row.last_error = "Worker lease expired before delivery completed"
            row.payload_encrypted = None
        else:
            row.status = "retrying"
            row.last_error = "Worker lease expired; retrying"
            row.next_attempt_at = now
    db.flush()
    return recovered


def claim_due_batch(db: Session, *, settings: Settings | None = None,
                    worker_id: str, limit: int | None = None,
                    now: datetime | None = None) -> list[str]:
    """Atomically claim due rows, incrementing attempts and taking a lease."""
    s = settings or get_settings()
    now = now or _utcnow()
    batch = int(limit if limit is not None else s.email_worker_batch_size)
    candidates = db.scalars(
        select(EmailDelivery.id).where(
            EmailDelivery.status.in_(_CLAIMABLE),
            EmailDelivery.attempts < EmailDelivery.max_attempts,
            or_(EmailDelivery.next_attempt_at.is_(None),
                EmailDelivery.next_attempt_at <= now),
        ).order_by(EmailDelivery.next_attempt_at.asc(),
                   EmailDelivery.created_at.asc()).limit(max(1, batch))).all()
    claimed: list[str] = []
    for row_id in candidates:
        result = db.execute(
            update(EmailDelivery).where(
                EmailDelivery.id == row_id,
                EmailDelivery.status.in_(_CLAIMABLE),
                EmailDelivery.attempts < EmailDelivery.max_attempts,
                or_(EmailDelivery.next_attempt_at.is_(None),
                    EmailDelivery.next_attempt_at <= now),
            ).values(
                status="processing",
                locked_at=now,
                locked_by=worker_id[:80],
                attempts=EmailDelivery.attempts + 1,
                last_attempt_at=now,
                next_attempt_at=None,
            ).execution_options(synchronize_session=False))
        if result.rowcount == 1:
            claimed.append(row_id)
    db.commit()
    return claimed


def _mark_failed(row: EmailDelivery, error: str, now: datetime) -> None:
    row.status = "failed"
    row.last_error = sanitize_error(error)
    row.payload_encrypted = None
    row.next_attempt_at = None
    row.locked_at = None
    row.locked_by = None


def process_claimed_row(db: Session, delivery_id: str, *, worker_id: str,
                        settings: Settings | None = None,
                        now: datetime | None = None) -> str:
    """Deliver one already-claimed row. Returns sent|retrying|failed|skipped."""
    s = settings or get_settings()
    now = now or _utcnow()
    row = db.get(EmailDelivery, delivery_id)
    if row is not None:
        # Claiming used a bulk UPDATE with synchronize_session=False, and the
        # session is configured with expire_on_commit=False; refresh so a
        # previously loaded instance cannot look stale/unclaimed here.
        db.refresh(row)
    if row is None or row.status != "processing" or row.locked_by != worker_id[:80]:
        return "skipped"
    if not row.payload_encrypted:
        _mark_failed(row, "Missing encrypted email payload", now)
        db.flush()
        return "failed"
    try:
        context = decrypt_context(row.payload_encrypted, s)
        rendered = render_template(row.template, context)
    except (EmailPayloadError, ValueError, KeyError, TypeError, AttributeError) as exc:
        # Never log/record decrypted values; only the failure class.
        _mark_failed(row, f"Email payload error ({type(exc).__name__})", now)
        db.flush()
        return "failed"
    message_id = row.message_id or new_message_id()
    row.message_id = normalize_message_id(message_id)
    try:
        sent, error, permanent = _deliver_once(row.to_email, rendered,
                                               row.message_id)
    except Exception as exc:  # defensive: a worker loop must keep running
        sent, error, permanent = (
            False, sanitize_error(f"{type(exc).__name__}: {exc}"), False)
    row.locked_at = None
    row.locked_by = None
    if sent:
        row.status = "sent"
        row.sent_at = now
        row.last_error = None
        row.payload_encrypted = None
        row.next_attempt_at = None
        db.flush()
        return "sent"
    error_text = sanitize_error(error or "SMTP delivery failed")
    max_attempts = max(1, int(row.max_attempts or 1))
    if permanent or (row.attempts or 0) >= max_attempts:
        row.status = "failed"
        row.last_error = error_text
        row.payload_encrypted = None
        row.next_attempt_at = None
        db.flush()
        return "failed"
    delay = min(
        int(s.email_retry_base_seconds) * (2 ** max(0, (row.attempts or 1) - 1)),
        int(s.email_retry_max_seconds),
    )
    row.status = "retrying"
    row.last_error = error_text
    row.next_attempt_at = now + timedelta(seconds=max(1, delay))
    db.flush()
    return "retrying"


def process_due_emails(db: Session, *, worker_id: str | None = None,
                       settings: Settings | None = None,
                       now: datetime | None = None,
                       limit: int | None = None) -> dict:
    """Recover stale leases and process one batch of due deliveries."""
    s = settings or get_settings()
    now = now or _utcnow()
    wid = (worker_id or default_worker_id())[:80]
    recovered = recover_stale_leases(db, settings=s, now=now)
    db.commit()
    claimed = claim_due_batch(db, settings=s, worker_id=wid, limit=limit, now=now)
    summary = {"recovered": recovered, "claimed": len(claimed),
               "sent": 0, "retrying": 0, "failed": 0, "skipped": 0}
    for delivery_id in claimed:
        outcome = process_claimed_row(db, delivery_id, worker_id=wid,
                                      settings=s, now=now)
        summary[outcome] = summary.get(outcome, 0) + 1
        db.commit()
    return summary


def write_heartbeat(settings: Settings | None = None,
                    payload: str | None = None) -> None:
    """Touch the worker heartbeat file (used by Docker/compose healthcheck)."""
    s = settings or get_settings()
    path_text = (s.email_worker_heartbeat_file or "").strip()
    if not path_text:
        return
    try:
        path = Path(path_text)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
        tmp.write_text(payload or f"{int(time.time())}\n", encoding="utf-8")
        os.replace(tmp, path)
    except OSError:
        log.warning("Could not write email worker heartbeat file")


def run_worker(*, once: bool = False, worker_id: str | None = None) -> dict | None:
    """Run the worker loop until SIGTERM/SIGINT (or one batch when once)."""
    settings = get_settings()
    wid = (worker_id or default_worker_id())[:80]
    stop = threading.Event()

    def _stop(_signum, _frame):
        stop.set()

    if threading.current_thread() is threading.main_thread():
        signal.signal(signal.SIGTERM, _stop)
        signal.signal(signal.SIGINT, _stop)
    if once:
        with SessionLocal() as db:
            summary = process_due_emails(db, worker_id=wid, settings=settings)
        write_heartbeat(settings)
        return summary
    log.info("Email worker started (id=%s poll=%ss)", wid,
             settings.email_worker_poll_seconds)
    while not stop.is_set():
        try:
            with SessionLocal() as db:
                summary = process_due_emails(db, worker_id=wid, settings=settings)
            if any(summary.get(k) for k in ("claimed", "recovered")):
                log.info("Email worker batch id=%s summary=%s", wid, summary)
        except Exception as exc:  # keep the worker alive; never log payloads
            log.error("Email worker cycle failed: %s", type(exc).__name__)
        write_heartbeat(settings)
        stop.wait(max(0.05, float(settings.email_worker_poll_seconds)))
    log.info("Email worker stopped (id=%s)", wid)
    return None
