"""Signed transactional-email provider webhooks.

POST /api/v1/email/webhook/{provider} accepts delivered / bounced / complained
events from:

- generic: HMAC-SHA256 header ``X-SkillBridge-Signature: t=<unix>,v1=<hex>``
  over ``"<t>." + raw_body`` using ``EMAIL_WEBHOOK_SECRET``.
- resend: Svix signature (``svix-id`` / ``svix-timestamp`` / ``svix-signature``)
  using ``RESEND_WEBHOOK_SECRET`` (starts with ``whsec_``).
- mailgun: ``signature: {timestamp, token, signature}`` HMAC using
  ``MAILGUN_WEBHOOK_SIGNING_KEY``.

Raw bodies are verified BEFORE trusting/parsing payload fields. Events are
deduplicated via ``WebhookEvent(provider, event_id)`` and update the matching
``EmailDelivery`` (correlated by Message-ID / provider message id) status to
``delivered`` / ``bounced`` / ``complained``. No webhook payload or secret is
logged or stored beyond a short sanitized detail string.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import time
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.email import normalize_message_id
from app.core.email_crypto import sanitize_error
from app.db.models_prod import EmailDelivery, WebhookEvent
from app.db.session import get_db

router = APIRouter(prefix="/email", tags=["email"])

SUPPORTED_PROVIDERS = ("generic", "resend", "mailgun")

_ACTION_TYPES = {
    "delivered": "delivered",
    "email.delivered": "delivered",
    "message.delivered": "delivered",
    "email_delivered": "delivered",
    "bounced": "bounced",
    "email.bounced": "bounced",
    "bounce": "bounced",
    "email_bounce": "bounced",
    "complained": "complained",
    "email.complained": "complained",
    "complaint": "complained",
    "spam_complaint": "complained",
}


# ------------------------------------------------------------ signatures ---

def _parse_generic_header(header: str) -> tuple[int, list[str]] | None:
    if not header:
        return None
    timestamp: int | None = None
    signatures: list[str] = []
    for part in header.split(","):
        part = part.strip()
        if "=" not in part:
            continue
        key, value = part.split("=", 1)
        key = key.strip().lower()
        value = value.strip()
        if key == "t":
            try:
                timestamp = int(value)
            except ValueError:
                return None
        elif key == "v1" and value:
            signatures.append(value)
    if timestamp is None or not signatures:
        return None
    return timestamp, signatures


def verify_generic_signature(payload: bytes, header: str, secret: str,
                             tolerance: int, now: float | None = None) -> bool:
    if not secret or not header:
        return False
    parsed = _parse_generic_header(header)
    if parsed is None:
        return False
    timestamp, signatures = parsed
    current = time.time() if now is None else now
    if abs(current - timestamp) > tolerance:
        return False
    expected = hmac.new(secret.encode("utf-8"),
                        f"{timestamp}.".encode("ascii") + payload,
                        hashlib.sha256).hexdigest()
    return any(hmac.compare_digest(expected, sig.lower()) for sig in signatures)


def _resend_key(secret: str) -> bytes | None:
    text = (secret or "").strip()
    if not text.startswith("whsec_"):
        return None
    raw = text[len("whsec_"):]
    if not raw:
        return None
    try:
        padded = raw + "=" * (-len(raw) % 4)
        key = base64.b64decode(padded, validate=True)
    except (binascii.Error, ValueError):
        return None
    return key or None


def verify_svix_signature(payload: bytes, headers: dict[str, str], secret: str,
                          tolerance: int, now: float | None = None) -> bool:
    key = _resend_key(secret)
    if key is None:
        return False
    msg_id = (headers.get("svix-id") or "").strip()
    timestamp_text = (headers.get("svix-timestamp") or "").strip()
    signature_header = (headers.get("svix-signature") or "").strip()
    if not msg_id or not timestamp_text or not signature_header:
        return False
    try:
        timestamp = int(timestamp_text)
    except ValueError:
        return False
    current = time.time() if now is None else now
    if abs(current - timestamp) > tolerance:
        return False
    signed = f"{msg_id}.{timestamp_text}.".encode("utf-8") + payload
    expected = base64.b64encode(
        hmac.new(key, signed, hashlib.sha256).digest()).decode("ascii")
    for part in signature_header.split():
        if "," in part:
            version, sig = part.split(",", 1)
            if version.strip() == "v1" and hmac.compare_digest(expected, sig.strip()):
                return True
        elif hmac.compare_digest(expected, part.strip()):
            return True
    return False


def verify_mailgun_signature(signature: object, signing_key: str,
                             tolerance: int, now: float | None = None) -> bool:
    if not isinstance(signature, dict) or not signing_key:
        return False
    timestamp_text = str(signature.get("timestamp")
                         or signature.get("Timestamp") or "").strip()
    token = str(signature.get("token") or signature.get("Token") or "").strip()
    provided = str(signature.get("signature")
                   or signature.get("Signature") or "").strip()
    if not timestamp_text or not token or not provided:
        return False
    try:
        timestamp = int(timestamp_text)
    except ValueError:
        return False
    current = time.time() if now is None else now
    if abs(current - timestamp) > tolerance:
        return False
    expected = hmac.new(signing_key.encode("utf-8"),
                        (timestamp_text + token).encode("utf-8"),
                        hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, provided.lower())


# ---------------------------------------------------------- normalization ---

def _first_text(mapping: dict, keys: tuple[str, ...]) -> str:
    for key in keys:
        value = mapping.get(key)
        if isinstance(value, (str, int)) and str(value).strip():
            return str(value).strip()
    return ""


def _normalize_delivery_event(*, event_id: str, raw_type: str,
                              message_id: object, provider_message_id: object,
                              recipient: object) -> dict:
    if isinstance(recipient, (list, tuple)):
        recipient = recipient[0] if recipient else None
    return {
        "event_id": str(event_id or "").strip()[:200],
        "raw_type": str(raw_type or "unknown").strip()[:120],
        "action": _ACTION_TYPES.get(str(raw_type or "").strip().lower()),
        "message_id": normalize_message_id(
            _first_text({"v": message_id}, ("v",)) or None),
        "provider_message_id": (normalize_message_id(
            _first_text({"v": provider_message_id}, ("v",)) or None) or "")[:120] or None,
        "recipient": str(recipient).strip().lower()[:320] if recipient else None,
    }


def normalize_generic_event(payload: object) -> dict | None:
    if not isinstance(payload, dict):
        return None
    data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
    raw_type = _first_text(payload, ("type", "event", "event_type")) or \
        _first_text(data, ("type", "event", "event_type"))
    event_id = _first_text(payload, ("event_id", "id")) or \
        _first_text(data, ("event_id", "id"))
    message_id = payload.get("message_id") or payload.get("messageId") or \
        payload.get("message-id") or payload.get("provider_message_id") or \
        data.get("message_id") or data.get("messageId") or data.get("message-id")
    provider_message_id = payload.get("provider_message_id") or \
        data.get("provider_message_id") or data.get("email_id")
    recipient = payload.get("recipient") or payload.get("email") or \
        payload.get("to") or data.get("recipient") or data.get("email") or data.get("to")
    return _normalize_delivery_event(
        event_id=event_id, raw_type=raw_type, message_id=message_id,
        provider_message_id=provider_message_id, recipient=recipient)


def _resend_event(payload: object, svix_id: str) -> dict | None:
    if not isinstance(payload, dict):
        return None
    data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
    raw_type = _first_text(payload, ("type", "event"))
    event_id = svix_id or _first_text(payload, ("id", "event_id")) or \
        _first_text(data, ("id", "event_id"))
    headers = data.get("headers") if isinstance(data.get("headers"), dict) else {}
    header_mid = ""
    for key, value in headers.items():
        if str(key).lower() == "message-id" and value:
            header_mid = str(value)
            break
    message_id = _first_text(data, ("message_id", "message-id")) or header_mid
    provider_message_id = _first_text(data, ("email_id",))
    recipient = data.get("to") or data.get("recipient") or payload.get("to")
    return _normalize_delivery_event(
        event_id=event_id, raw_type=raw_type, message_id=message_id,
        provider_message_id=provider_message_id, recipient=recipient)


def _mailgun_event(payload: dict, token: str) -> dict | None:
    event_data = payload.get("event-data")
    if not isinstance(event_data, dict):
        return None
    raw_type = _first_text(event_data, ("event",))
    action = _ACTION_TYPES.get(raw_type.lower())
    if raw_type.lower() == "failed":
        severity = str(event_data.get("severity") or "").lower()
        delivery = event_data.get("delivery-status")
        code = ""
        if isinstance(delivery, dict):
            code = str(delivery.get("code") or "")
            severity = severity or str(delivery.get("description") or "").lower()
        if severity == "permanent" or code.startswith("5"):
            action = "bounced"
    event_id = _first_text(event_data, ("id",)) or (f"mailgun:{token}" if token else "")
    message = event_data.get("message")
    message = message if isinstance(message, dict) else {}
    headers = message.get("headers")
    headers = headers if isinstance(headers, dict) else {}
    header_mid = ""
    for key, value in headers.items():
        if str(key).lower() == "message-id" and value:
            header_mid = str(value)
            break
    message_id = event_data.get("message-id") or header_mid
    recipient = event_data.get("recipient")
    if not recipient:
        envelope = event_data.get("envelope")
        if isinstance(envelope, dict):
            recipient = envelope.get("targets")
    normalized = _normalize_delivery_event(
        event_id=event_id, raw_type=raw_type or "unknown",
        message_id=message_id, provider_message_id=None, recipient=recipient)
    normalized["action"] = action
    return normalized


# ------------------------------------------------------------ correlation ---

def _find_delivery(db: Session, event: dict) -> EmailDelivery | None:
    candidates: list[str] = []
    for value in (event.get("message_id"), event.get("provider_message_id")):
        norm = normalize_message_id(value)
        if norm and norm not in candidates:
            candidates.append(norm)
    recipient = (event.get("recipient") or "").strip().lower()
    for candidate in candidates:
        row = db.scalar(select(EmailDelivery).where(
            EmailDelivery.message_id == candidate))
        if row is None:
            row = db.scalar(select(EmailDelivery).where(
                EmailDelivery.provider_message_id == candidate))
        if row is None:
            continue
        if recipient and row.to_email.lower() != recipient:
            continue
        provider_mid = event.get("provider_message_id")
        if provider_mid and not row.provider_message_id:
            row.provider_message_id = normalize_message_id(provider_mid)
        return row
    return None


def _apply_provider_event(row: EmailDelivery, action: str,
                          now: datetime) -> tuple[str, str]:
    status = row.status
    if action == "delivered":
        if status == "delivered":
            return "ignored", "Delivery already marked delivered"
        if status not in ("sent", "delivered"):
            return "ignored", f"Status {status} does not accept delivered event"
        row.status = "delivered"
        row.delivered_at = now
        row.payload_encrypted = None
        return "delivered", "Delivery confirmed by provider"
    if action == "bounced":
        if status == "bounced":
            return "ignored", "Delivery already marked bounced"
        if status not in ("sent", "delivered"):
            return "ignored", f"Status {status} does not accept bounced event"
        row.status = "bounced"
        row.bounced_at = now
        row.payload_encrypted = None
        return "bounced", "Bounce recorded from provider"
    if action == "complained":
        if status == "complained":
            return "ignored", "Delivery already marked complained"
        if status not in ("sent", "delivered"):
            return "ignored", f"Status {status} does not accept complained event"
        row.status = "complained"
        row.complained_at = now
        row.payload_encrypted = None
        return "complained", "Spam complaint recorded from provider"
    return "ignored", "Unsupported delivery event"


def _reserve_event(db: Session, provider: str, event_id: str,
                   event_type: str) -> tuple[WebhookEvent | None, bool]:
    existing = db.scalar(select(WebhookEvent).where(
        WebhookEvent.provider == provider,
        WebhookEvent.event_id == event_id))
    if existing is not None:
        return existing, True
    hook = WebhookEvent(provider=provider, event_id=event_id,
                        event_type=event_type[:120], status="processing")
    try:
        with db.begin_nested():
            db.add(hook)
            db.flush()
    except IntegrityError:
        existing = db.scalar(select(WebhookEvent).where(
            WebhookEvent.provider == provider,
            WebhookEvent.event_id == event_id))
        return existing, True
    return hook, False


# --------------------------------------------------------------- endpoint ---

@router.post("/webhook/{provider}")
async def email_provider_webhook(provider: str, request: Request,
                                 db: Session = Depends(get_db)):
    settings = get_settings()
    provider = (provider or "").strip().lower()
    if provider not in SUPPORTED_PROVIDERS:
        raise HTTPException(404, "Unknown email webhook provider")
    body = await request.body()
    if not body:
        raise HTTPException(400, "Empty webhook payload")
    if len(body) > int(settings.email_webhook_max_body_bytes):
        raise HTTPException(413, "Webhook payload too large")
    tolerance = int(settings.email_webhook_tolerance_seconds)

    if provider == "generic":
        secret = settings.email_webhook_secret.strip()
        if not secret:
            raise HTTPException(503, "Email webhook verification is not configured")
        if not verify_generic_signature(
                body, request.headers.get("x-skillbridge-signature", ""),
                secret, tolerance):
            raise HTTPException(400, "Invalid webhook signature")
        try:
            payload = json.loads(body)
        except (ValueError, UnicodeDecodeError) as exc:
            raise HTTPException(400, "Invalid webhook JSON") from exc
        event = normalize_generic_event(payload)
        if event is None:
            raise HTTPException(400, "Webhook payload must be a JSON object")
        if not event["event_id"]:
            raise HTTPException(400, "Webhook payload is missing event_id")
    elif provider == "resend":
        secret = settings.resend_webhook_secret.strip()
        if not secret:
            raise HTTPException(503, "Resend webhook verification is not configured")
        headers = {
            "svix-id": request.headers.get("svix-id", ""),
            "svix-timestamp": request.headers.get("svix-timestamp", ""),
            "svix-signature": request.headers.get("svix-signature", ""),
        }
        if not verify_svix_signature(body, headers, secret, tolerance):
            raise HTTPException(400, "Invalid webhook signature")
        try:
            payload = json.loads(body)
        except (ValueError, UnicodeDecodeError) as exc:
            raise HTTPException(400, "Invalid webhook JSON") from exc
        event = _resend_event(payload, headers["svix-id"])
        if event is None:
            raise HTTPException(400, "Webhook payload must be a JSON object")
        if not event["event_id"]:
            raise HTTPException(400, "Webhook payload is missing event id")
    else:
        key = settings.mailgun_webhook_signing_key.strip()
        if not key:
            raise HTTPException(503, "Mailgun webhook verification is not configured")
        try:
            payload = json.loads(body)
        except (ValueError, UnicodeDecodeError) as exc:
            raise HTTPException(400, "Invalid webhook JSON") from exc
        if not isinstance(payload, dict):
            raise HTTPException(400, "Webhook payload must be a JSON object")
        sig_obj = payload.get("signature")
        if not isinstance(sig_obj, dict):
            sig_obj = payload
        if not verify_mailgun_signature(sig_obj, key, tolerance):
            raise HTTPException(400, "Invalid webhook signature")
        token = str(sig_obj.get("token") or sig_obj.get("Token") or "")
        event = _mailgun_event(payload, token)
        if event is None:
            raise HTTPException(400, "Webhook payload is missing event-data")
        if not event["event_id"]:
            raise HTTPException(400, "Webhook payload is missing event id")

    event_id = event["event_id"][:200]
    raw_type = event["raw_type"] or "unknown"
    hook, duplicate = _reserve_event(db, provider, event_id, raw_type)
    if duplicate:
        return {"received": True, "duplicate": True, "event_id": event_id,
                "status": hook.status if hook else "duplicate"}

    action = event["action"]
    if action is None:
        if hook is not None:
            hook.status = "ignored"
            hook.detail = sanitize_error(f"Unsupported event type: {raw_type}", 500)
        db.commit()
        return {"received": True, "duplicate": False, "ignored": True,
                "event_id": event_id, "status": "ignored"}

    row = _find_delivery(db, event)
    if row is None:
        if hook is not None:
            hook.status = "ignored"
            hook.detail = "No matching email delivery for provider event"
        db.commit()
        return {"received": True, "duplicate": False, "matched": False,
                "ignored": True, "event_id": event_id, "status": "ignored"}

    outcome, detail = _apply_provider_event(row, action, datetime.now(timezone.utc))
    if hook is not None:
        hook.status = "ignored" if outcome == "ignored" else "processed"
        hook.detail = sanitize_error(detail, 500)
    db.commit()
    return {"received": True, "duplicate": False, "matched": True,
            "applied": outcome != "ignored", "event_id": event_id,
            "status": row.status, "outcome": outcome}
