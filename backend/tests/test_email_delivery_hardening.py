"""Transactional email hardening tests: verified SMTP TLS, encrypted durable
queue + worker retries/backoff, signed provider webhooks, and dev-token
lockdown.

All external network is mocked/local; no real inbox, provider or charge is
contacted.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import smtplib
import ssl
import time
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from pydantic import ValidationError
from sqlalchemy import select

from app.core.config import Settings, dev_tokens_enabled, get_settings
from app.core.email import (_deliver_once, _smtp_ssl_context, decrypt_context,
                            encrypt_context, enqueue_email, render_template,
                            send_email)
from app.core.email_crypto import EmailPayloadError, sanitize_error
from app.core import email_worker
from app.core.email_worker import (process_due_emails, recover_stale_leases)
from app.db.models import User
from app.db.models_prod import EmailDelivery, WebhookEvent
from app.db.session import SessionLocal
from tests.conftest import auth, login, register


def _unique(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}@test.example"


def _configure_smtp(monkeypatch, *, host="smtp.test.example", tls=True,
                    ssl_mode=False, user="", password=""):
    settings = get_settings()
    monkeypatch.setattr(settings, "smtp_host", host)
    monkeypatch.setattr(settings, "smtp_port", 587)
    monkeypatch.setattr(settings, "smtp_user", user)
    monkeypatch.setattr(settings, "smtp_password", password)
    monkeypatch.setattr(settings, "smtp_from", "no-reply@skillbridge.test")
    monkeypatch.setattr(settings, "smtp_from_name", "SkillBridge AI")
    monkeypatch.setattr(settings, "smtp_use_tls", tls)
    monkeypatch.setattr(settings, "smtp_use_ssl", ssl_mode)
    monkeypatch.setattr(settings, "smtp_timeout_seconds", 5.0)
    monkeypatch.setattr(settings, "smtp_ca_file", "")
    monkeypatch.setattr(settings, "smtp_max_attempts", 2)
    monkeypatch.setattr(settings, "email_payload_key",
                        "unit-test-email-payload-key-0123456789abcdef")
    monkeypatch.setattr(settings, "email_max_attempts", 3)
    monkeypatch.setattr(settings, "email_retry_base_seconds", 10)
    monkeypatch.setattr(settings, "email_retry_max_seconds", 100)
    monkeypatch.setattr(settings, "email_worker_lease_seconds", 60)
    return settings


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


# --------------------------------------------------------------- SMTP TLS ---

class _FakeSMTPBase:
    instances: list["_FakeSMTPBase"] = []

    def __init__(self, host, port, timeout=None, context=None):
        self.host = host
        self.port = port
        self.timeout = timeout
        self.context = context
        self.starttls_context = None
        self.logged_in = None
        self.sent = None
        type(self).instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def ehlo(self):
        return (250, b"ok")

    def starttls(self, context=None):
        self.starttls_context = context

    def login(self, user, password):
        self.logged_in = (user, password)

    def send_message(self, msg):
        self.sent = msg


class _FakeSMTP(_FakeSMTPBase):
    instances: list[_FakeSMTPBase] = []


class _FakeSMTPSSL(_FakeSMTPBase):
    instances: list[_FakeSMTPBase] = []


def test_smtp_uses_verified_tls_context_and_refuses_plaintext_credentials(monkeypatch):
    settings = _configure_smtp(monkeypatch, user="mailer", password="smtp-secret-pass")
    monkeypatch.setattr("app.core.email.smtplib.SMTP", _FakeSMTP)
    monkeypatch.setattr("app.core.email.smtplib.SMTP_SSL", _FakeSMTPSSL)
    _FakeSMTP.instances.clear()
    _FakeSMTPSSL.instances.clear()

    # Direct context factory: certificate + hostname verification on.
    context = _smtp_ssl_context(settings)
    assert isinstance(context, ssl.SSLContext)
    assert context.verify_mode == ssl.CERT_REQUIRED
    assert context.check_hostname is True
    assert context.minimum_version >= ssl.TLSVersion.TLSv1_2

    with SessionLocal() as db:
        sent, row = send_email(
            db, to=_unique("tls-starttls"), template="verify_email",
            context={"full_name": "TLS", "verify_url": "https://app.test/verify?token=tls1"},
            dedupe_key=f"tls:{uuid.uuid4().hex}")
        db.commit()
        assert sent is True and row.status == "sent"
        assert len(_FakeSMTP.instances) == 1
        instance = _FakeSMTP.instances[0]
        assert instance.starttls_context is not None
        assert instance.starttls_context.verify_mode == ssl.CERT_REQUIRED
        assert instance.starttls_context.check_hostname is True
        assert instance.logged_in == ("mailer", "smtp-secret-pass")
        assert instance.sent["Message-ID"] == f"<{row.message_id}>"

    # Implicit TLS (port 465 style) also uses the verified context.
    monkeypatch.setattr(settings, "smtp_use_tls", False)
    monkeypatch.setattr(settings, "smtp_use_ssl", True)
    with SessionLocal() as db:
        sent, row = send_email(
            db, to=_unique("tls-ssl"), template="verify_email",
            context={"full_name": "SSL", "verify_url": "https://app.test/verify?token=tls2"},
            dedupe_key=f"tls:{uuid.uuid4().hex}")
        db.commit()
        assert sent is True and row.status == "sent"
        assert len(_FakeSMTPSSL.instances) == 1
        ssl_ctx = _FakeSMTPSSL.instances[0].context
        assert ssl_ctx is not None
        assert ssl_ctx.verify_mode == ssl.CERT_REQUIRED
        assert ssl_ctx.check_hostname is True
        assert _FakeSMTPSSL.instances[0].starttls_context is None

    # Plaintext SMTP with credentials must be refused (no login attempted).
    monkeypatch.setattr(settings, "smtp_use_tls", False)
    monkeypatch.setattr(settings, "smtp_use_ssl", False)
    _FakeSMTP.instances.clear()
    with SessionLocal() as db:
        sent, row = send_email(
            db, to=_unique("tls-plain"), template="password_reset",
            context={"full_name": "Plain", "reset_url": "https://app.test/reset?token=plain1"},
            dedupe_key=f"tls:{uuid.uuid4().hex}")
        db.commit()
        assert sent is False and row.status == "failed"
        assert row.attempts == 1
        assert "require TLS" in (row.last_error or "")
        assert "smtp-secret-pass" not in (row.last_error or "")
    assert _FakeSMTP.instances == []

    # Invalid custom CA file fails closed, never falls back to no verification.
    settings.smtp_use_tls = True
    settings.smtp_ca_file = "/tmp/does-not-exist-ca-bundle.pem"
    with pytest.raises(OSError):
        _smtp_ssl_context(settings)
    # If an SMTP reply/exception echoes the configured password, it is
    # redacted from the recorded error (never logged or stored verbatim).
    settings.smtp_ca_file = ""

    class _LeakySMTP(_FakeSMTP):
        instances: list[_FakeSMTPBase] = []

        def send_message(self, msg):
            raise smtplib.SMTPAuthenticationError(
                535, b"535 auth failed smtp-secret-pass")

    monkeypatch.setattr("app.core.email.smtplib.SMTP", _LeakySMTP)
    with SessionLocal() as db:
        sent, row = send_email(
            db, to=_unique("tls-leaky"), template="verify_email",
            context={"full_name": "Leaky",
                     "verify_url": "https://app.test/verify?token=leak1"},
            dedupe_key=f"tls:{uuid.uuid4().hex}")
        db.commit()
        assert sent is False and row.status == "failed" and row.attempts == 1
        assert "smtp-secret-pass" not in (row.last_error or "")
        assert "[redacted]" in (row.last_error or "")


# ------------------------------------------------------- queue / worker ---

def _fake_deliver(monkeypatch, outcomes):
    calls = []
    queue = list(outcomes)

    def fake(to, rendered, message_id=None):
        calls.append({"to": to, "rendered": rendered, "message_id": message_id})
        if queue:
            return queue.pop(0)
        return True, None, False

    monkeypatch.setattr(email_worker, "_deliver_once", fake)
    return calls


def test_enqueue_encrypts_payload_at_rest_and_worker_delivers(monkeypatch):
    settings = _configure_smtp(monkeypatch)
    calls = _fake_deliver(monkeypatch, [(True, None, False)])
    token = f"verify-secret-{uuid.uuid4().hex}"
    to = _unique("queue-deliver")
    dedupe = f"verify:{uuid.uuid4().hex}"
    context = {"full_name": "Queue User",
               "verify_url": f"https://app.test/verify-email?token={token}"}
    with SessionLocal() as db:
        result = enqueue_email(db, to=to, template="verify_email",
                               context=context, dedupe_key=dedupe)
        db.commit()
        row_id = result.row.id
        assert result.queued is True and result.sent is False
        row = db.get(EmailDelivery, row_id)
        assert row.status == "queued" and row.attempts == 0
        assert row.max_attempts == 3
        assert row.message_id and row.next_attempt_at is not None
        assert row.payload_encrypted and token not in row.payload_encrypted
        for value in (row.subject, row.last_error, row.template, row.to_email,
                      row.message_id, row.provider_message_id, row.dedupe_key):
            assert not value or token not in str(value)
        assert decrypt_context(row.payload_encrypted, settings) == context

        # Duplicate enqueue with same dedupe key does not create/re-arm a row.
        duplicate = enqueue_email(db, to=to, template="verify_email",
                                  context=context, dedupe_key=dedupe)
        db.commit()
        assert duplicate.row.id == row_id and duplicate.queued is True
        assert db.scalar(select(EmailDelivery).where(
            EmailDelivery.dedupe_key == dedupe)) is not None
        count = len(db.scalars(select(EmailDelivery).where(
            EmailDelivery.dedupe_key == dedupe)).all())
        assert count == 1

        summary = process_due_emails(db, worker_id="test-worker",
                                     settings=settings)
        assert summary["sent"] >= 1
        delivered = db.get(EmailDelivery, row_id)
        db.refresh(delivered)
        assert delivered.status == "sent"
        assert delivered.attempts == 1
        assert delivered.sent_at is not None
        assert delivered.last_error is None
        assert delivered.payload_encrypted is None
        assert delivered.locked_at is None and delivered.locked_by is None
        assert len(calls) == 1
        assert calls[0]["to"] == to
        assert calls[0]["message_id"] == delivered.message_id
        assert token in calls[0]["rendered"].html
        assert token in calls[0]["rendered"].text

        # Already sent rows are not re-claimed or re-sent.
        next_summary = process_due_emails(db, worker_id="test-worker",
                                          settings=settings)
        assert next_summary["sent"] == 0 and len(calls) == 1


def test_worker_retry_exponential_backoff_and_permanent_failure(monkeypatch):
    settings = _configure_smtp(monkeypatch)
    settings.email_max_attempts = 3
    # Random unique error text with a token-like pair must be sanitized.
    leaked_token = f"token-{uuid.uuid4().hex}"
    calls = _fake_deliver(monkeypatch, [
        (False, f"OSError: 421 temporary failure token={leaked_token}", False),
        (False, "OSError: 421 still temporary", False),
        (True, None, False),
        (False, "SMTPAuthenticationError: bad credentials", True),
        (False, "OSError: connection reset", False),
        (False, "OSError: connection reset", False),
    ])
    token = f"otp-secret-{uuid.uuid4().hex}"
    context = {"full_name": "Retry User", "code": "123456",
               "expires_minutes": 5}
    with SessionLocal() as db:
        row = enqueue_email(db, to=_unique("retry"), template="otp_code",
                            context=context, dedupe_key=f"otp:{uuid.uuid4().hex}").row
        db.commit()
        row_id = row.id
        t0 = datetime.now(timezone.utc)

        first = process_due_emails(db, worker_id="w1", now=t0, settings=settings)
        assert first["retrying"] >= 1
        db.refresh(row)
        assert row.status == "retrying" and row.attempts == 1
        assert row.payload_encrypted is not None
        assert leaked_token not in (row.last_error or "")
        assert "token=[redacted]" in (row.last_error or "")
        due1 = _aware(row.next_attempt_at)
        assert due1 == t0 + timedelta(seconds=10)

        # Before next_attempt_at: not claimed, no delivery attempt.
        before = process_due_emails(db, worker_id="w1",
                                    now=t0 + timedelta(seconds=5),
                                    settings=settings)
        assert before["claimed"] == 0
        db.refresh(row)
        assert row.attempts == 1 and row.status == "retrying"

        t1 = due1 + timedelta(seconds=1)
        second = process_due_emails(db, worker_id="w1", now=t1, settings=settings)
        assert second["retrying"] >= 1
        db.refresh(row)
        assert row.status == "retrying" and row.attempts == 2
        due2 = _aware(row.next_attempt_at)
        assert due2 == t1 + timedelta(seconds=20)  # exponential base*2^1

        third = process_due_emails(db, worker_id="w1",
                                   now=due2 + timedelta(seconds=1),
                                   settings=settings)
        assert third["sent"] >= 1
        db.refresh(row)
        assert row.status == "sent" and row.attempts == 3
        assert row.payload_encrypted is None and row.sent_at is not None

        # Permanent failure: single attempt, payload cleared, no retry.
        permanent = enqueue_email(
            db, to=_unique("perm-fail"), template="password_reset",
            context={"full_name": "Perm", "reset_url":
                     f"https://app.test/reset?token={uuid.uuid4().hex}"},
            dedupe_key=f"reset:{uuid.uuid4().hex}").row
        db.commit()
        perm_id = permanent.id
        process_due_emails(db, worker_id="w2", settings=settings)
        db.refresh(permanent)
        assert permanent.status == "failed" and permanent.attempts == 1
        assert "SMTPAuthenticationError" in (permanent.last_error or "")
        assert permanent.payload_encrypted is None
        assert permanent.next_attempt_at is None
        assert process_due_emails(db, worker_id="w2", settings=settings)["claimed"] == 0

        # Exhausted attempts -> failed and payload cleared.
        settings.email_max_attempts = 2
        exhausted = enqueue_email(
            db, to=_unique("exhausted"), template="verify_email",
            context={"full_name": "Exhausted", "verify_url":
                     f"https://app.test/verify?token={uuid.uuid4().hex}"},
            dedupe_key=f"verify:{uuid.uuid4().hex}").row
        db.commit()
        exhausted_id = exhausted.id
        process_due_emails(db, worker_id="w3", settings=settings)
        db.refresh(exhausted)
        assert exhausted.status == "retrying" and exhausted.attempts == 1
        process_due_emails(db, worker_id="w3",
                           now=_aware(exhausted.next_attempt_at) + timedelta(seconds=1),
                           settings=settings)
        db.refresh(exhausted)
        assert exhausted.status == "failed" and exhausted.attempts == 2
        assert exhausted.payload_encrypted is None
        assert exhausted_id != row_id
        # Token/OTP value never appears in the delivery row.
        assert token not in (exhausted.last_error or "")


def test_worker_recovers_stale_leases(monkeypatch):
    settings = _configure_smtp(monkeypatch)
    settings.email_worker_lease_seconds = 60
    now = datetime.now(timezone.utc)
    old = now - timedelta(seconds=120)
    context = {"full_name": "Lease", "verify_url":
               "https://app.test/verify?token=lease-secret"}
    calls = _fake_deliver(monkeypatch, [(True, None, False)])
    with SessionLocal() as db:
        retryable = enqueue_email(
            db, to=_unique("lease-retry"), template="verify_email",
            context=context, dedupe_key=f"lease:{uuid.uuid4().hex}").row
        terminal = enqueue_email(
            db, to=_unique("lease-dead"), template="verify_email",
            context=context, dedupe_key=f"lease:{uuid.uuid4().hex}").row
        db.commit()
        # Simulate a worker crash mid-delivery after 1 of 3 attempts.
        retryable.status = "processing"
        retryable.locked_at = old
        retryable.locked_by = "dead-worker"
        retryable.attempts = 1
        retryable.max_attempts = 3
        # Simulate crash on the final allowed attempt.
        terminal.status = "processing"
        terminal.locked_at = old
        terminal.locked_by = "dead-worker"
        terminal.attempts = 2
        terminal.max_attempts = 2
        db.commit()
        retryable_id, terminal_id = retryable.id, terminal.id

        recovered = recover_stale_leases(db, settings=settings, now=now)
        db.commit()
        assert recovered >= 2
        db.refresh(retryable); db.refresh(terminal)
        assert retryable.status == "retrying"
        assert retryable.locked_at is None and retryable.locked_by is None
        assert _aware(retryable.next_attempt_at) == now
        assert retryable.payload_encrypted is not None
        assert terminal.status == "failed"
        assert terminal.locked_at is None
        assert terminal.payload_encrypted is None
        assert "lease expired" in (terminal.last_error or "").lower()
        assert terminal_id != retryable_id
        assert isinstance(calls, list)
        # Keep this recovered row from being picked up by later tests.
        retryable.status = "failed"
        retryable.payload_encrypted = None
        retryable.next_attempt_at = None
        db.commit()


# --------------------------------------------------- crypto / input rules ---

def test_payload_encryption_tamper_and_sensitive_context_rejection(monkeypatch):
    settings = _configure_smtp(monkeypatch)
    context = {"full_name": "Crypto", "code": "987654",
               "verify_url": "https://app.test/verify?token=crypto-token"}
    blob1 = encrypt_context(context, settings)
    blob2 = encrypt_context(context, settings)
    assert blob1 != blob2
    assert "crypto-token" not in blob1 and "987654" not in blob1
    assert decrypt_context(blob1, settings) == context
    assert decrypt_context(blob2, settings) == context

    # Tampered ciphertext / tag and wrong key are rejected.
    parts = blob1.split(".")
    tampered = ".".join(parts[:2] + [parts[2][:-2] + "AA", parts[3]])
    with pytest.raises(EmailPayloadError):
        decrypt_context(tampered, settings)
    other = SimpleNamespace(email_payload_key="x" * 40,
                            jwt_secret="y" * 40)
    with pytest.raises(EmailPayloadError):
        decrypt_context(blob1, other)

    # Password/secret-like fields are refused before queueing.
    for bad_context in (
            {"full_name": "X", "password": "hunter2"},
            {"full_name": "X", "smtp_password": "hunter2"},
            {"full_name": "X", "nested": {"api_key": "hunter2"}},
            {"full_name": "X", "secret_token": "hunter2"}):
        with pytest.raises(ValueError):
            encrypt_context(bad_context, settings)
        with SessionLocal() as db:
            dedupe = f"bad:{uuid.uuid4().hex}"
            with pytest.raises(ValueError):
                enqueue_email(db, to=_unique("badctx"), template="verify_email",
                              context=bad_context, dedupe_key=dedupe)
            assert db.scalar(select(EmailDelivery).where(
                EmailDelivery.dedupe_key == dedupe)) is None

    # Error sanitizer redacts URLs, key/value secrets, JWTs and opaque tokens.
    raw = ("smtp failed token=abc123 "
           "https://app.test/reset?token=supersecret&x=1 "
           "eyJabcdefghij.klmnopqrstuv.wxyz1234567890 "
           + "A" * 60)
    clean = sanitize_error(raw)
    assert "supersecret" not in clean
    assert "abc123" not in clean
    assert "eyJabcdefghij" not in clean
    assert "A" * 60 not in clean
    assert "token=[redacted]" in clean
    assert "?[redacted]" in clean


# ------------------------------------------------------- provider webhooks ---

GENERIC_SECRET = "generic-webhook-secret-0123456789"
RESEND_KEY = b"resend-test-signing-key-32-bytes!!"
RESEND_SECRET = "whsec_" + base64.b64encode(RESEND_KEY).decode()
MAILGUN_KEY = "mailgun-signing-key-0123456789"


def _configure_webhooks(monkeypatch):
    settings = _configure_smtp(monkeypatch)
    monkeypatch.setattr(settings, "email_webhook_secret", GENERIC_SECRET)
    monkeypatch.setattr(settings, "resend_webhook_secret", RESEND_SECRET)
    monkeypatch.setattr(settings, "mailgun_webhook_signing_key", MAILGUN_KEY)
    monkeypatch.setattr(settings, "email_webhook_tolerance_seconds", 300)
    monkeypatch.setattr(settings, "email_webhook_max_body_bytes", 65536)
    return settings


def _sent_row(to=None, template="verify_email"):
    with SessionLocal() as db:
        row = enqueue_email(
            db, to=to or _unique("webhook"), template=template,
            context={"full_name": "Webhook User",
                     "verify_url": f"https://app.test/verify?token={uuid.uuid4().hex}"},
            dedupe_key=f"wh:{uuid.uuid4().hex}").row
        db.commit()
        row.status = "sent"
        row.sent_at = datetime.now(timezone.utc)
        row.payload_encrypted = None
        db.commit()
        return row.id, row.to_email, row.message_id


def _generic_headers(payload: bytes, secret: str = GENERIC_SECRET,
                     ts: int | None = None):
    timestamp = int(time.time()) if ts is None else ts
    sig = hmac.new(secret.encode(), f"{timestamp}.".encode() + payload,
                   hashlib.sha256).hexdigest()
    return {"content-type": "application/json",
            "X-SkillBridge-Signature": f"t={timestamp},v1={sig}"}


def test_generic_email_webhook_signature_dedupe_and_status_transitions(
        client, monkeypatch):
    _configure_webhooks(monkeypatch)
    row_id, to, message_id = _sent_row()

    delivered = json.dumps({
        "event_id": f"evt-{uuid.uuid4().hex}", "type": "email.delivered",
        "message_id": f"<{message_id}>", "recipient": to,
    }).encode()
    good = client.post("/api/v1/email/webhook/generic", content=delivered,
                       headers=_generic_headers(delivered))
    assert good.status_code == 200, good.text
    body = good.json()
    assert body["duplicate"] is False and body["matched"] is True
    assert body["status"] == "delivered" and body["outcome"] == "delivered"
    event_id = json.loads(delivered)["event_id"]
    with SessionLocal() as db:
        row = db.get(EmailDelivery, row_id)
        assert row.status == "delivered" and row.delivered_at is not None
        assert row.payload_encrypted is None
        hook = db.scalar(select(WebhookEvent).where(
            WebhookEvent.provider == "generic",
            WebhookEvent.event_id == event_id))
        assert hook is not None and hook.status == "processed"
        assert hook.event_type == "email.delivered"
        assert to not in (hook.detail or "")
        delivered_at = row.delivered_at
    replay = client.post("/api/v1/email/webhook/generic", content=delivered,
                         headers=_generic_headers(delivered))
    assert replay.status_code == 200 and replay.json()["duplicate"] is True
    with SessionLocal() as db:
        hooks = db.scalars(select(WebhookEvent).where(
            WebhookEvent.event_id == event_id)).all()
        assert len(hooks) == 1
        assert db.get(EmailDelivery, row_id).delivered_at == delivered_at

    # Spoofed signature (wrong secret) is refused before parsing/recording.
    spoof_payload = json.dumps({
        "event_id": f"evt-spoof-{uuid.uuid4().hex}",
        "type": "email.delivered", "message_id": message_id,
    }).encode()
    spoof = client.post("/api/v1/email/webhook/generic", content=spoof_payload,
                        headers=_generic_headers(spoof_payload,
                                                 secret="wrong-secret-000000000"))
    assert spoof.status_code == 400
    # Stale timestamp refused (replay window).
    stale = client.post("/api/v1/email/webhook/generic", content=spoof_payload,
                        headers=_generic_headers(spoof_payload,
                                                 ts=int(time.time()) - 10000))
    assert stale.status_code == 400
    with SessionLocal() as db:
        assert db.scalar(select(WebhookEvent).where(
            WebhookEvent.event_id == json.loads(spoof_payload)["event_id"])) is None

    # Bounced and complained transitions (normalizing message id without <>)...
    bounce_row, bounce_to, bounce_mid = _sent_row()
    bounce_payload = json.dumps({
        "event_id": f"evt-{uuid.uuid4().hex}", "type": "email.bounced",
        "data": {"message_id": bounce_mid, "recipient": bounce_to},
    }).encode()
    bounced = client.post("/api/v1/email/webhook/generic", content=bounce_payload,
                          headers=_generic_headers(bounce_payload))
    assert bounced.status_code == 200 and bounced.json()["status"] == "bounced"
    with SessionLocal() as db:
        row = db.get(EmailDelivery, bounce_row)
        assert row.status == "bounced" and row.bounced_at is not None

    complaint_row, complaint_to, complaint_mid = _sent_row()
    complaint_payload = json.dumps({
        "event_id": f"evt-{uuid.uuid4().hex}", "type": "email.complained",
        "message_id": complaint_mid, "recipient": complaint_to,
    }).encode()
    complaint = client.post("/api/v1/email/webhook/generic",
                            content=complaint_payload,
                            headers=_generic_headers(complaint_payload))
    assert complaint.status_code == 200 and complaint.json()["status"] == "complained"
    with SessionLocal() as db:
        row = db.get(EmailDelivery, complaint_row)
        assert row.status == "complained" and row.complained_at is not None

    # Unknown event type -> recorded ignored; unknown message id -> ignored.
    unknown_payload = json.dumps({
        "event_id": f"evt-{uuid.uuid4().hex}", "type": "email.opened",
        "message_id": message_id,
    }).encode()
    unknown = client.post("/api/v1/email/webhook/generic", content=unknown_payload,
                          headers=_generic_headers(unknown_payload))
    assert unknown.status_code == 200 and unknown.json()["ignored"] is True
    unmatched_payload = json.dumps({
        "event_id": f"evt-{uuid.uuid4().hex}", "type": "email.delivered",
        "message_id": "no-such-message-id@skillbridge.local",
    }).encode()
    unmatched = client.post("/api/v1/email/webhook/generic",
                            content=unmatched_payload,
                            headers=_generic_headers(unmatched_payload))
    assert unmatched.status_code == 200
    assert unmatched.json()["matched"] is False and unmatched.json()["ignored"] is True

    # Oversized body, unknown provider, unconfigured secret.
    assert client.post("/api/v1/email/webhook/generic", content=b"x" * 70000,
                       headers={"X-SkillBridge-Signature": "t=1,v1=00"}
                       ).status_code == 413
    assert client.post("/api/v1/email/webhook/unknown", content=b"{}").status_code == 404
    monkeypatch.setattr(get_settings(), "email_webhook_secret", "")
    assert client.post("/api/v1/email/webhook/generic", content=delivered,
                       headers=_generic_headers(delivered)).status_code == 503


def test_resend_and_mailgun_signed_email_webhooks(client, monkeypatch):
    _configure_webhooks(monkeypatch)
    row_id, to, _mid = _sent_row()
    with SessionLocal() as db:
        row = db.get(EmailDelivery, row_id)
        row.provider_message_id = "re_email_123"
        db.commit()

    payload = json.dumps({
        "type": "email.delivered", "created_at": "2026-12-26T00:00:00Z",
        "data": {"email_id": "re_email_123", "to": [to]},
    }).encode()
    svix_id = f"msg_{uuid.uuid4().hex[:10]}"
    ts = str(int(time.time()))
    signed = f"{svix_id}.{ts}.".encode() + payload
    sig = base64.b64encode(hmac.new(RESEND_KEY, signed, hashlib.sha256).digest()).decode()
    headers = {"content-type": "application/json", "svix-id": svix_id,
               "svix-timestamp": ts, "svix-signature": f"v1,{sig}"}
    ok = client.post("/api/v1/email/webhook/resend", content=payload, headers=headers)
    assert ok.status_code == 200, ok.text
    assert ok.json()["status"] == "delivered" and ok.json()["matched"] is True
    replay = client.post("/api/v1/email/webhook/resend", content=payload, headers=headers)
    assert replay.status_code == 200 and replay.json()["duplicate"] is True
    bad_headers = {**headers, "svix-signature": "v1,AAAA"}
    assert client.post("/api/v1/email/webhook/resend",
                       content=payload + b" ", headers=bad_headers).status_code == 400
    stale_payload = json.dumps({
        "type": "email.bounced",
        "data": {"email_id": "re_email_123"}}).encode()
    stale_ts = str(int(time.time()) - 10000)
    stale_sig = base64.b64encode(hmac.new(
        RESEND_KEY, f"{svix_id}.{stale_ts}.".encode() + stale_payload,
        hashlib.sha256).digest()).decode()
    assert client.post("/api/v1/email/webhook/resend", content=stale_payload,
                       headers={**headers, "svix-timestamp": stale_ts,
                                "svix-signature": f"v1,{stale_sig}"}).status_code == 400
    with SessionLocal() as db:
        assert db.get(EmailDelivery, row_id).status == "delivered"
        assert db.scalar(select(WebhookEvent).where(
            WebhookEvent.provider == "resend", WebhookEvent.event_id == svix_id)) is not None

    # Mailgun delivered event.
    mg_row, mg_to, mg_mid = _sent_row()
    ts_text = str(int(time.time()))
    token = uuid.uuid4().hex * 2
    mg_sig = hmac.new(MAILGUN_KEY.encode(), (ts_text + token).encode(),
                      hashlib.sha256).hexdigest()
    mg_payload_obj = {
        "signature": {"timestamp": ts_text, "token": token, "signature": mg_sig},
        "event-data": {
            "id": f"mg-{uuid.uuid4().hex}", "event": "delivered",
            "recipient": mg_to,
            "message": {"headers": {"Message-Id": f"<{mg_mid}>"}},
        },
    }
    mg_payload = json.dumps(mg_payload_obj).encode()
    mg = client.post("/api/v1/email/webhook/mailgun", content=mg_payload,
                     headers={"content-type": "application/json"})
    assert mg.status_code == 200, mg.text
    assert mg.json()["status"] == "delivered"
    assert client.post("/api/v1/email/webhook/mailgun", content=mg_payload,
                       headers={"content-type": "application/json"}
                       ).json()["duplicate"] is True
    # Wrong Mailgun signature refused.
    bad_mg = json.loads(json.dumps(mg_payload_obj))
    bad_mg["signature"]["signature"] = "0" * 64
    bad_mg["event-data"]["id"] = f"mg-{uuid.uuid4().hex}"
    assert client.post("/api/v1/email/webhook/mailgun",
                       content=json.dumps(bad_mg).encode(),
                       headers={"content-type": "application/json"}).status_code == 400
    # Permanent Mailgun failure maps to bounced; temporary failure ignored.
    failed_row, failed_to, failed_mid = _sent_row()
    ts2 = str(int(time.time()))
    tok2 = uuid.uuid4().hex * 2
    sig2 = hmac.new(MAILGUN_KEY.encode(), (ts2 + tok2).encode(), hashlib.sha256).hexdigest()
    failed_payload = json.dumps({
        "signature": {"timestamp": ts2, "token": tok2, "signature": sig2},
        "event-data": {
            "id": f"mg-{uuid.uuid4().hex}", "event": "failed",
            "severity": "permanent", "recipient": failed_to,
            "message": {"headers": {"message-id": failed_mid}},
        },
    }).encode()
    failed = client.post("/api/v1/email/webhook/mailgun", content=failed_payload,
                         headers={"content-type": "application/json"})
    assert failed.status_code == 200 and failed.json()["status"] == "bounced"
    with SessionLocal() as db:
        assert db.get(EmailDelivery, failed_row).bounced_at is not None


# ---------------------------------------------------- auth integration +++ ---

def test_auth_flows_queue_encrypted_email_and_worker_sends(client, monkeypatch):
    settings = _configure_smtp(monkeypatch)
    calls = _fake_deliver(monkeypatch, [])

    email = _unique("async-register")
    registered = client.post("/api/v1/auth/register", json={
        "email": email, "password": "Password123", "full_name": "Async Student",
        "role": "STUDENT"})
    assert registered.status_code == 201, registered.text
    body = registered.json()
    assert body["verification_email_sent"] is False
    assert body["verification_email_queued"] is True
    verify_token = body["dev_email_verification_token"]

    with SessionLocal() as db:
        rows = db.scalars(select(EmailDelivery).where(
            EmailDelivery.to_email == email,
            EmailDelivery.template == "verify_email")).all()
        assert len(rows) == 1
        row = rows[0]
        assert row.status == "queued" and row.payload_encrypted
        assert verify_token not in (row.payload_encrypted or "")
        assert verify_token not in (row.subject or "") + (row.last_error or "")
        row_id = row.id
        summary = process_due_emails(db, worker_id="auth-test", settings=settings)
        assert summary["sent"] >= 1
        db.refresh(row)
        assert db.get(EmailDelivery, row_id).status == "sent"
        assert db.get(EmailDelivery, row_id).payload_encrypted is None
    assert len(calls) == 1
    assert f"token={verify_token}" in calls[0]["rendered"].text

    verified = client.post("/api/v1/auth/verify-email", json={"token": verify_token})
    assert verified.status_code == 200, verified.text
    # Welcome email was queued asynchronously; process it.
    with SessionLocal() as db:
        welcome = db.scalar(select(EmailDelivery).where(
            EmailDelivery.to_email == email,
            EmailDelivery.template == "welcome"))
        assert welcome is not None and welcome.status == "queued"
        process_due_emails(db, worker_id="auth-test", settings=settings)
    assert len(calls) == 2

    # Forgot password queues an encrypted reset link and remains single-use.
    forgot = client.post("/api/v1/auth/forgot-password", json={"email": email})
    assert forgot.status_code == 200
    forgot_body = forgot.json()
    assert forgot_body["email_sent"] is False
    assert forgot_body["email_queued"] is True
    reset_token = forgot_body["dev_reset_token"]
    with SessionLocal() as db:
        reset_row = db.scalar(select(EmailDelivery).where(
            EmailDelivery.to_email == email,
            EmailDelivery.template == "password_reset"))
        assert reset_row is not None and reset_row.status == "queued"
        assert reset_token not in (reset_row.payload_encrypted or "")
        process_due_emails(db, worker_id="auth-test", settings=settings)
        db.refresh(reset_row)
        assert reset_row.status == "sent" and reset_row.payload_encrypted is None
    assert f"token={reset_token}" in calls[-1]["rendered"].text
    reset = client.post("/api/v1/auth/reset-password", json={
        "token": reset_token, "new_password": "NewPassword456"})
    assert reset.status_code == 200, reset.text

    # Privileged login queues the OTP code (never plaintext at rest).
    teacher_email = _unique("async-teacher")
    teacher_reg = client.post("/api/v1/auth/register", json={
        "email": teacher_email, "password": "Password123",
        "full_name": "Async Teacher", "role": "TEACHER"})
    assert teacher_reg.status_code == 201
    teacher_token = teacher_reg.json()["dev_email_verification_token"]
    assert client.post("/api/v1/auth/verify-email",
                       json={"token": teacher_token}).status_code == 200
    with SessionLocal() as db:
        process_due_emails(db, worker_id="auth-test", settings=settings)
    login_resp = client.post("/api/v1/auth/login", json={
        "email": teacher_email, "password": "Password123"})
    assert login_resp.status_code == 200, login_resp.text
    login_body = login_resp.json()
    assert login_body["requires_2fa"] is True
    code = login_body["dev_2fa_code"]
    with SessionLocal() as db:
        otp_row = db.scalar(select(EmailDelivery).where(
            EmailDelivery.to_email == teacher_email,
            EmailDelivery.template == "otp_code"))
        assert otp_row is not None and otp_row.status == "queued"
        assert code not in (otp_row.payload_encrypted or "")
        process_due_emails(db, worker_id="auth-test", settings=settings)
        db.refresh(otp_row)
        assert otp_row.status == "sent" and otp_row.payload_encrypted is None
    assert code in calls[-1]["rendered"].text
    two_factor = client.post("/api/v1/auth/2fa/verify", json={
        "challenge_token": login_body["challenge_token"], "code": code})
    assert two_factor.status_code == 200, two_factor.text
    # Drain the queued post-2FA login alert so no row is left for later tests.
    with SessionLocal() as db:
        process_due_emails(db, worker_id="auth-test", settings=settings)
        alerts = db.scalars(select(EmailDelivery).where(
            EmailDelivery.to_email == teacher_email,
            EmailDelivery.template == "login_alert")).all()
        assert len(alerts) == 1 and alerts[0].status == "sent"
        assert alerts[0].payload_encrypted is None


# ---------------------------------------------- honest unconfigured queue ---

def test_enqueue_without_smtp_fails_honestly_and_stores_no_payload(monkeypatch):
    settings = _configure_smtp(monkeypatch)
    monkeypatch.setattr(settings, "smtp_host", "")
    token = f"unconfigured-token-{uuid.uuid4().hex}"
    with SessionLocal() as db:
        result = enqueue_email(
            db, to=_unique("no-smtp"), template="password_reset",
            context={"full_name": "No SMTP",
                     "reset_url": f"https://app.test/reset?token={token}"},
            dedupe_key=f"nosmtp:{uuid.uuid4().hex}")
        db.commit()
        row = result.row
        assert result.sent is False and result.queued is False
        assert row.status == "failed" and row.attempts == 1
        assert row.last_error == "SMTP not configured"
        assert row.payload_encrypted is None
        assert row.next_attempt_at is None
        assert token not in (row.subject or "") + (row.last_error or "")
        # A failed row is not claimable by the worker (not queued/retrying).
        assert email_worker._CLAIMABLE == ("queued", "retrying")
        assert db.scalar(select(EmailDelivery.id).where(
            EmailDelivery.id == row.id,
            EmailDelivery.status.in_(email_worker._CLAIMABLE))) is None


def test_email_queue_and_webhook_settings_are_validated():
    base = {"_env_file": None, "environment": "development"}
    with pytest.raises(ValidationError, match="EMAIL_PAYLOAD_KEY"):
        Settings(**base, email_payload_key="too-short")
    with pytest.raises(ValidationError, match="EMAIL_MAX_ATTEMPTS"):
        Settings(**base, email_max_attempts=0)
    with pytest.raises(ValidationError, match="EMAIL_RETRY_MAX_SECONDS"):
        Settings(**base, email_retry_base_seconds=100,
                 email_retry_max_seconds=10)
    with pytest.raises(ValidationError, match="EMAIL_WEBHOOK_SECRET"):
        Settings(**base, email_webhook_secret="short")
    with pytest.raises(ValidationError, match="RESEND_WEBHOOK_SECRET"):
        Settings(**base, resend_webhook_secret="not-a-svix-secret")
    with pytest.raises(ValidationError, match="EMAIL_WEBHOOK_TOLERANCE_SECONDS"):
        Settings(**base, email_webhook_tolerance_seconds=0)
    # Valid values construct cleanly.
    valid = Settings(**base, email_payload_key="k" * 32,
                     email_webhook_secret="w" * 16,
                     resend_webhook_secret="whsec_" + base64.b64encode(b"k" * 16).decode(),
                     mailgun_webhook_signing_key="m" * 16)
    assert valid.email_max_attempts == 5


# ------------------------------------------------------ dev-token lockdown ---

def test_dev_tokens_always_disabled_in_production(client, monkeypatch):
    assert dev_tokens_enabled(SimpleNamespace(
        expose_dev_tokens=True, environment="production")) is False
    assert dev_tokens_enabled(SimpleNamespace(
        expose_dev_tokens=True, environment=" PRODUCTION ")) is False
    assert dev_tokens_enabled(SimpleNamespace(
        expose_dev_tokens=True, environment="development")) is True
    assert dev_tokens_enabled(SimpleNamespace(
        expose_dev_tokens=False, environment="development")) is False

    settings = get_settings()
    monkeypatch.setattr(settings, "expose_dev_tokens", True)
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "smtp_host", "")
    from app.modules.auth.router import _dev_tokens_enabled
    assert _dev_tokens_enabled() is False

    # Blueprint guardian consent flow also must not expose dev_token in prod.
    monkeypatch.setattr(settings, "environment", "development")
    student_email = _unique("guardian-student")
    data = register(client, student_email)
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "expose_dev_tokens", True)
    assert _dev_tokens_enabled() is False
    guardian = client.post("/api/v1/consent/guardian/request",
                           headers=auth(data["access_token"]),
                           json={"guardian_email": "guardian@test.example"})
    assert guardian.status_code == 200, guardian.text
    assert "dev_token" not in guardian.json()
