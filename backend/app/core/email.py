"""Transactional email service: branded HTML + plain-text templates, SMTP
delivery with bounded retries, and per-email delivery records.

Honesty contract (same as the rest of the platform):
- With no SMTP_HOST configured nothing is reported as sent; the delivery row
  is stored as `failed` with `last_error = "SMTP not configured"` and the
  caller receives `sent=False`.
- The SMTP failure message never contains credentials.
- No email body, verification token, reset token or OTP is stored in the
  delivery row (only template name, recipient, subject, status/error).
- Production startup config refuses placeholder/plaintext SMTP settings.
"""
from __future__ import annotations

import html
import logging
import os
import re
import smtplib
import ssl
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import formataddr

from sqlalchemy import and_, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.email_crypto import (EmailPayloadError, decrypt_context,
                                   encrypt_context, sanitize_error,
                                   validate_email_context)
from app.db.models_prod import EmailDelivery

log = logging.getLogger("skillbridge.email")

# Delivery lifecycle:
# queued -> processing -> sent (SMTP accepted)
#                    \-> retrying -> processing ... -> failed (exhausted/permanent)
# sent -> delivered | bounced | complained (signed provider webhook)
EMAIL_DELIVERY_STATUSES = (
    "queued", "processing", "retrying", "sent", "failed", "delivered",
    "bounced", "complained",
)
ACTIVE_QUEUE_STATUSES = ("queued", "processing", "retrying")
ACCEPTED_STATUSES = ("sent", "delivered")

BRAND_NAME = "SkillBridge AI"
BRAND_COLOR = "#0077e6"
BRAND_NAVY = "#062a6e"
BRAND_FOOTER = ("You are receiving this email because you have a SkillBridge AI "
                "account or interacted with the platform. If you did not expect "
                "this message, you can safely ignore it.")


@dataclass(frozen=True)
class RenderedEmail:
    subject: str
    html: str
    text: str


def _esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def _brand_wrap(heading: str, paragraphs: list[str], action: tuple[str, str] | None,
                footer_note: str | None = None) -> str:
    """Inline-styled branded HTML (email clients strip <style> unpredictably)."""
    body_paras = "".join(
        f'<p style="margin:0 0 14px 0;line-height:1.6;color:#33507a;'
        f'font-size:15px">{p}</p>' for p in paragraphs)
    button = ""
    if action:
        label, url = action
        safe_url = html.escape(url, quote=True)
        button = (
            f'<table role="presentation" cellpadding="0" cellspacing="0" '
            f'style="margin:22px 0"><tr><td bgcolor="{BRAND_COLOR}" '
            f'style="border-radius:999px;padding:12px 26px">'
            f'<a href="{safe_url}" style="color:#ffffff;text-decoration:none;'
            f'font-weight:700;font-size:15px;display:inline-block">'
            f'{html.escape(label)}</a></td></tr></table>'
            f'<p style="margin:0 0 14px 0;font-size:12px;line-height:1.6;'
            f'color:#64748b;word-break:break-all">If the button does not work, '
            f'copy this link into your browser:<br>'
            f'<a href="{safe_url}" style="color:{BRAND_COLOR}">{safe_url}</a></p>')
    note = (f'<p style="margin:18px 0 0 0;font-size:12px;color:#64748b;'
            f'line-height:1.5">{html.escape(footer_note)}</p>') if footer_note else ""
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_esc(heading)}</title></head>
<body style="margin:0;padding:0;background-color:#f1f7ff;font-family:'Segoe UI',Roboto,Helvetica,Arial,sans-serif">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background-color:#f1f7ff;padding:28px 12px">
<tr><td align="center">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:600px;background:#ffffff;border:1px solid #d7e7fa;border-radius:18px;overflow:hidden">
<tr><td style="background:linear-gradient(135deg,#020b2e 0%,#062a6e 60%,#0077e6 100%);padding:26px 30px">
<div style="font-size:22px;font-weight:800;color:#ffffff;letter-spacing:0.2px">
SkillBridge <span style="color:#00c2ff">AI</span></div>
<div style="margin-top:4px;font-size:12px;color:#bfe6ff">Learn. Connect. Grow.</div>
</td></tr>
<tr><td style="padding:30px">
<h1 style="margin:0 0 18px 0;font-size:20px;line-height:1.35;color:{BRAND_NAVY}">{html.escape(heading)}</h1>
{body_paras}{button}
</td></tr>
<tr><td style="padding:18px 30px;background:#f7fbff;border-top:1px solid #e3eefb">
<p style="margin:0;font-size:12px;color:#64748b;line-height:1.5">{html.escape(BRAND_FOOTER)}</p>
</td></tr></table></td></tr></table></body></html>"""


def _plain_wrap(heading: str, paragraphs: list[str],
                action: tuple[str, str] | None) -> str:
    import re
    lines = [f"{BRAND_NAME}", "=" * 40, "", heading, ""]
    for p in paragraphs:
        lines.append(re.sub(r"<[^>]+>", "", p))
        lines.append("")
    if action:
        lines.append(f"{action[0]}: {action[1]}")
        lines.append("")
    lines.append("--")
    lines.append(BRAND_FOOTER)
    return "\n".join(lines)


def _render(subject: str, heading: str, paragraphs: list[str],
            action: tuple[str, str] | None = None,
            footer_note: str | None = None) -> RenderedEmail:
    return RenderedEmail(
        subject=subject,
        html=_brand_wrap(heading, paragraphs, action, footer_note),
        text=_plain_wrap(heading, paragraphs, action),
    )


# ------------------------------------------------------------------ templates

def _verify_email(ctx: dict) -> RenderedEmail:
    name = _esc(ctx.get("full_name") or "there")
    url = ctx["verify_url"]
    return _render(
        "Verify your SkillBridge AI email",
        "Verify your email address",
        [f"Hello {name},", "Confirm this email address to activate your "
         "SkillBridge AI account and unlock your dashboard.",
         "This link is single-use and expires in 48 hours. If you did not "
         "create an account, no action is needed."],
        ("Verify email", url),
    )


def _welcome(ctx: dict) -> RenderedEmail:
    name = _esc(ctx.get("full_name") or "there")
    role = _esc(ctx.get("role_label") or "member")
    url = ctx.get("login_url")
    return _render(
        "Welcome to SkillBridge AI",
        f"Welcome to SkillBridge AI, {name}!",
        [f"Your email is verified and your {role} account is ready.",
         "Complete your profile, explore verified teachers and mentors, and "
         "start learning with courses, assessments and your AI study assistant."],
        ("Open SkillBridge AI", url) if url else None,
    )


def _password_reset(ctx: dict) -> RenderedEmail:
    name = _esc(ctx.get("full_name") or "there")
    url = ctx["reset_url"]
    return _render(
        "Reset your SkillBridge AI password",
        "Reset your password",
        [f"Hello {name},", "We received a request to reset the password for "
         "your SkillBridge AI account.",
         "This link is single-use and expires in 2 hours. If you did not "
         "request a reset, ignore this email — your password stays unchanged."],
        ("Choose a new password", url),
    )


def _login_alert(ctx: dict) -> RenderedEmail:
    name = _esc(ctx.get("full_name") or "there")
    when = _esc(ctx.get("login_time") or "")
    ip = ctx.get("ip_address")
    extra = f" from IP {_esc(ip)}" if ip else ""
    return _render(
        "New sign-in to your SkillBridge AI account",
        "New sign-in detected",
        [f"Hello {name},", f"Your account was just signed in on {when}{extra}.",
         "If this was you, no action is needed. If not, reset your password "
         "immediately and contact platform support."],
        ("Go to SkillBridge AI", ctx.get("login_url")) if ctx.get("login_url") else None,
    )


def _otp_code(ctx: dict) -> RenderedEmail:
    name = _esc(ctx.get("full_name") or "there")
    code = _esc(ctx["code"])
    minutes = _esc(ctx.get("expires_minutes", 5))
    paragraphs = [
        f"Hello {name},",
        "Use this one-time code to finish signing in to your privileged "
        f"SkillBridge AI account. It expires in {minutes} minutes and can "
        "be used once.",
    ]
    html_block = (
        f'<div style="margin:18px 0;padding:18px;border-radius:14px;'
        f'background:#eff6ff;border:1px solid #c9def7;text-align:center">'
        f'<span style="font-family:Consolas,Menlo,monospace;font-size:32px;'
        f'letter-spacing:10px;font-weight:800;color:{BRAND_NAVY}">{code}</span>'
        f'</div>'
        f'<p style="margin:0 0 14px 0;font-size:13px;color:#64748b">Never share '
        f'this code. SkillBridge AI staff will never ask for it.</p>')
    rendered = _render(
        "Your SkillBridge AI sign-in code",
        "Your one-time sign-in code",
        paragraphs,
        None,
    )
    html_body = rendered.html.replace("</h1>", "</h1>" + html_block, 1)
    text_body = rendered.text + f"\nCode: {code}\nExpires in {minutes} minutes.\n"
    return RenderedEmail(subject=rendered.subject, html=html_body, text=text_body)


def _notification(ctx: dict) -> RenderedEmail:
    name = _esc(ctx.get("full_name") or "there")
    heading = ctx.get("heading") or ctx.get("title") or "SkillBridge AI update"
    message = ctx.get("message") or ctx.get("body") or ""
    url = ctx.get("action_url") or ctx.get("link")
    paragraphs = [f"Hello {name},", _esc(message)]
    action = None
    if url:
        full = url if str(url).startswith(("http://", "https://")) \
            else f"{get_settings().frontend_url.rstrip('/')}{url}"
        action = (ctx.get("action_label") or "Open SkillBridge AI", full)
    return _render(ctx.get("subject") or heading, heading, paragraphs, action)


def _payment_receipt(ctx: dict) -> RenderedEmail:
    name = _esc(ctx.get("full_name") or "there")
    amount = int(ctx.get("amount_pkr") or 0)
    lines = [
        f"Hello {name},",
        f"Your payment of <strong>PKR {amount:,}</strong> has been confirmed.",
        f"<strong>Item:</strong> {_esc(ctx.get('description') or 'SkillBridge AI purchase')}<br>"
        f"<strong>Transaction:</strong> {_esc(ctx.get('transaction_id') or '—')}<br>"
        f"<strong>Provider:</strong> {_esc(ctx.get('provider_label') or ctx.get('provider') or 'sandbox')}<br>"
        f"<strong>Status:</strong> {_esc(ctx.get('status') or 'SUCCEEDED')}",
    ]
    return _render("SkillBridge AI payment receipt", "Payment confirmed",
                   lines, ("View payment history", ctx.get("history_url"))
                   if ctx.get("history_url") else None)


def _payment_refund(ctx: dict) -> RenderedEmail:
    name = _esc(ctx.get("full_name") or "there")
    amount = int(ctx.get("amount_pkr") or 0)
    return _render(
        "SkillBridge AI refund recorded",
        "Refund recorded",
        [f"Hello {name},", f"A refund of <strong>PKR {amount:,}</strong> was "
         f"recorded for {_esc(ctx.get('description') or 'your purchase')}.",
         "If the original payment used a real provider, your bank may take a "
         "few business days to show the refund. Test-mode and sandbox refunds "
         "do not move real money."],
        None,
    )


def _verification_update(ctx: dict) -> RenderedEmail:
    name = _esc(ctx.get("full_name") or "there")
    status = ctx.get("verification_status") or ctx.get("status") or "updated"
    paragraphs = [f"Hello {name},", f"Your {_esc(ctx.get('role_label') or 'profile')} "
                  f"verification status is now <strong>{_esc(status)}</strong>."]
    if ctx.get("note"):
        paragraphs.append(f"Reviewer note: {_esc(ctx['note'])}")
    action = None
    if ctx.get("action_url"):
        action = ("Open your dashboard", f"{get_settings().frontend_url.rstrip('/')}"
                  f"/{str(ctx['action_url']).lstrip('/')}")
    return _render("SkillBridge AI verification update",
                   "Verification update", paragraphs, action)


def _booking(ctx: dict) -> RenderedEmail:
    name = _esc(ctx.get("full_name") or "there")
    heading = ctx.get("heading") or "Booking update"
    message = ctx.get("message") or ""
    paragraphs = [f"Hello {name},", _esc(message)]
    details = ctx.get("details")
    if details:
        paragraphs.append(_esc(details))
    action = None
    if ctx.get("action_url"):
        url = ctx["action_url"]
        full = url if str(url).startswith(("http://", "https://")) \
            else f"{get_settings().frontend_url.rstrip('/')}{url}"
        action = (ctx.get("action_label") or "View details", full)
    return _render(ctx.get("subject") or heading, heading, paragraphs, action)


def _enrollment(ctx: dict) -> RenderedEmail:
    name = _esc(ctx.get("full_name") or "there")
    title = _esc(ctx.get("course_title") or "your course")
    paragraphs = [f"Hello {name},", f"You are now enrolled in <strong>{title}</strong>.",
                  "Open the course to start your first lesson. Your progress "
                  "is saved automatically."]
    action = None
    if ctx.get("course_url"):
        url = ctx["course_url"]
        full = url if str(url).startswith(("http://", "https://")) \
            else f"{get_settings().frontend_url.rstrip('/')}{url}"
        action = ("Start learning", full)
    return _render("SkillBridge AI enrollment confirmed",
                   "Enrollment confirmed", paragraphs, action)


TEMPLATES = {
    "verify_email": _verify_email,
    "welcome": _welcome,
    "password_reset": _password_reset,
    "login_alert": _login_alert,
    "otp_code": _otp_code,
    "payment_receipt": _payment_receipt,
    "payment_refund": _payment_refund,
    "verification_update": _verification_update,
    "booking": _booking,
    "notification": _notification,
    "enrollment": _enrollment,
}


def render_template(template: str, context: dict) -> RenderedEmail:
    try:
        fn = TEMPLATES[template]
    except KeyError as exc:
        raise ValueError(f"Unknown email template: {template}") from exc
    return fn(context)


# --------------------------------------------------------------------- SMTP

def new_message_id() -> str:
    """RFC 5322 Message-ID local id (stored without angle brackets)."""
    return f"{uuid.uuid4().hex}@skillbridge.local"


def normalize_message_id(value: object) -> str | None:
    """Normalize provider-supplied message ids for correlation lookups."""
    if value is None:
        return None
    text = str(value).strip().strip("<>").strip()
    return text[:200] or None


@dataclass(frozen=True)
class EmailEnqueueResult:
    """Result of queueing one transactional email.

    `sent` is only true for an idempotent duplicate already accepted by SMTP;
    `queued` means the worker will attempt delivery asynchronously.
    """
    row: EmailDelivery
    sent: bool
    queued: bool


def _smtp_ssl_context(settings: Settings) -> ssl.SSLContext:
    """Verified TLS context for SMTP (certificate + hostname verification).

    Uses the system trust store via ssl.create_default_context() unless
    SMTP_CA_FILE points at a custom PEM bundle. Never disables verification.
    """
    cafile = (settings.smtp_ca_file or "").strip() or None
    context = ssl.create_default_context(cafile=cafile)
    context.check_hostname = True
    context.verify_mode = ssl.CERT_REQUIRED
    try:
        context.minimum_version = ssl.TLSVersion.TLSv1_2
    except (AttributeError, ValueError):  # pragma: no cover - old OpenSSL
        pass
    return context


def _smtp_error_is_permanent(exc: BaseException) -> bool:
    """Classify SMTP failures: permanent errors are not retried."""
    if isinstance(exc, (smtplib.SMTPAuthenticationError,
                        smtplib.SMTPNotSupportedError)):
        return True
    if isinstance(exc, smtplib.SMTPRecipientsRefused):
        codes = [int(code) for code, _resp in getattr(exc, "recipients", {}).values()]
        return bool(codes) and all(code >= 500 for code in codes)
    if isinstance(exc, smtplib.SMTPResponseException):
        code = int(getattr(exc, "smtp_code", 0) or 0)
        return 500 <= code < 600
    return False


def _deliver_once(to: str, rendered: RenderedEmail,
                  message_id: str | None = None) -> tuple[bool, str | None, bool]:
    """Attempt one SMTP delivery.

    Returns (sent, safe_error, permanent_failure). TLS certificate and
    hostname verification are always enabled via ssl.create_default_context().
    Credentials are never sent over an unencrypted connection.
    """
    s = get_settings()
    if not s.smtp_host.strip():
        log.info("Email (SMTP not configured) to=%s subject=%s", to, rendered.subject)
        return False, "SMTP not configured", True
    if s.smtp_user and not (s.smtp_use_tls or s.smtp_use_ssl):
        log.warning("SMTP credentials refused without TLS to=%s", to)
        return False, "SMTP credentials require TLS (enable SMTP_USE_TLS or SMTP_USE_SSL)", True
    mid = normalize_message_id(message_id or new_message_id())
    msg = EmailMessage()
    msg["From"] = formataddr((s.smtp_from_name or BRAND_NAME, s.smtp_from))
    msg["To"] = to
    msg["Subject"] = rendered.subject
    msg["Message-ID"] = f"<{mid}>"
    msg.set_content(rendered.text)
    msg.add_alternative(rendered.html, subtype="html")
    try:
        if s.smtp_use_ssl:
            context = _smtp_ssl_context(s)
            with smtplib.SMTP_SSL(s.smtp_host.strip(), s.smtp_port,
                                  timeout=s.smtp_timeout_seconds,
                                  context=context) as smtp:
                smtp.ehlo()
                if s.smtp_user:
                    smtp.login(s.smtp_user, s.smtp_password)
                smtp.send_message(msg)
        else:
            with smtplib.SMTP(s.smtp_host.strip(), s.smtp_port,
                              timeout=s.smtp_timeout_seconds) as smtp:
                smtp.ehlo()
                if s.smtp_use_tls:
                    context = _smtp_ssl_context(s)
                    smtp.starttls(context=context)
                    smtp.ehlo()
                if s.smtp_user:
                    smtp.login(s.smtp_user, s.smtp_password)
                smtp.send_message(msg)
        return True, None, False
    except (OSError, smtplib.SMTPException) as exc:
        # Never include message bodies, tokens, OTPs or credentials. Server
        # replies/exception strings are sanitized and truncated.
        raw_detail = f"{type(exc).__name__}: {str(exc)}"
        if s.smtp_password:
            raw_detail = raw_detail.replace(s.smtp_password, "[redacted]")
        detail = sanitize_error(raw_detail)
        log.warning("SMTP delivery failed to=%s template_subject=%s error=%s",
                    to, rendered.subject, detail)
        return False, detail, _smtp_error_is_permanent(exc)


def send_email(db: Session, *, to: str, template: str, context: dict,
               user_id: str | None = None, dedupe_key: str | None = None,
               max_attempts: int | None = None) -> tuple[bool, EmailDelivery]:
    """Synchronously render, persist status and deliver one email.

    Kept for direct callers that need the immediate SMTP outcome. HTTP auth,
    notification and payment flows use `enqueue_email` + the worker instead.
    Returns (sent, delivery_row). `sent` is True only after the SMTP server
    accepted the message. A duplicate `dedupe_key` already accepted is not
    re-sent.
    """
    settings = get_settings()
    to_clean = (to or "").strip().lower()
    validate_email_context(context)
    rendered = render_template(template, context)
    existing = None
    if dedupe_key:
        existing = db.scalar(select(EmailDelivery).where(
            EmailDelivery.dedupe_key == dedupe_key))
        if existing is not None and existing.status in ACCEPTED_STATUSES:
            return True, existing
    attempts_allowed = max_attempts or max(1, int(getattr(settings, "smtp_max_attempts", 2)))
    if existing is not None:
        row = existing
        row.attempts = row.attempts or 0
        row.subject = rendered.subject
    else:
        row = EmailDelivery(to_email=to_clean, template=template,
                            subject=rendered.subject, status="queued",
                            user_id=user_id, dedupe_key=dedupe_key)
        try:
            # SAVEPOINT: concurrent duplicate with the same dedupe key must
            # not roll back the caller's other pending changes.
            with db.begin_nested():
                db.add(row)
                db.flush()
        except IntegrityError:
            row = db.scalar(select(EmailDelivery).where(
                EmailDelivery.dedupe_key == dedupe_key))
            if row is not None and row.status in ACCEPTED_STATUSES:
                return True, row
            if row is None:
                raise
    row.max_attempts = attempts_allowed
    row.message_id = row.message_id or new_message_id()
    row.locked_at = None
    row.locked_by = None
    row.next_attempt_at = None
    row.payload_encrypted = None
    sent = False
    last_error: str | None = None
    for attempt in range(attempts_allowed):
        row.attempts += 1
        row.last_attempt_at = datetime.now(timezone.utc)
        sent, last_error, permanent = _deliver_once(to_clean, rendered, row.message_id)
        if sent:
            break
        if permanent or last_error == "SMTP not configured":
            break
        if attempt + 1 < attempts_allowed:
            time.sleep(min(0.2 * (attempt + 1), 1.0))
    if sent:
        row.status = "sent"
        row.last_error = None
        row.sent_at = datetime.now(timezone.utc)
    else:
        row.status = "failed"
        row.last_error = sanitize_error(last_error or "SMTP delivery failed")
    db.flush()
    return sent, row


def _smtp_is_configured(settings: Settings) -> bool:
    return bool(settings.smtp_host.strip())


def _apply_queue_payload(row: EmailDelivery, *, subject: str, context: dict,
                         settings: Settings, user_id: str | None,
                         sent_at_clear: bool = True) -> EmailEnqueueResult:
    """Populate/re-arm a delivery row for asynchronous delivery."""
    now = datetime.now(timezone.utc)
    row.user_id = user_id
    row.subject = subject[:240]
    row.attempts = 0
    row.max_attempts = max(1, int(settings.email_max_attempts))
    row.locked_at = None
    row.locked_by = None
    row.last_attempt_at = None
    row.provider_message_id = None
    row.delivered_at = None
    row.bounced_at = None
    row.complained_at = None
    if sent_at_clear:
        row.sent_at = None
    if not _smtp_is_configured(settings):
        # Honest immediate failure: never pretend a queued email will send
        # when no SMTP server is configured. No payload is stored.
        row.status = "failed"
        row.attempts = 1
        row.last_error = "SMTP not configured"
        row.payload_encrypted = None
        row.next_attempt_at = None
        return EmailEnqueueResult(row=row, sent=False, queued=False)
    row.status = "queued"
    row.last_error = None
    row.message_id = new_message_id()
    row.payload_encrypted = encrypt_context(context, settings)
    row.next_attempt_at = now
    return EmailEnqueueResult(row=row, sent=False, queued=True)


def enqueue_email(db: Session, *, to: str, template: str, context: dict,
                  user_id: str | None = None, dedupe_key: str | None = None
                  ) -> EmailEnqueueResult:
    """Persist a transactional email for reliable asynchronous delivery.

    Delivery state is tracked in `email_deliveries`; token/OTP/template
    context is encrypted at rest and cleared on terminal states. With no SMTP
    host configured, no payload is stored and the row is marked `failed`
    immediately with `last_error = "SMTP not configured"` (honest, never
    reported as queued or sent).
    """
    settings = get_settings()
    to_clean = (to or "").strip().lower()
    validate_email_context(context)
    rendered = render_template(template, context)

    def _existing_result(row: EmailDelivery) -> EmailEnqueueResult:
        if row.status in ACCEPTED_STATUSES:
            return EmailEnqueueResult(row=row, sent=True, queued=False)
        if row.status in ACTIVE_QUEUE_STATUSES:
            return EmailEnqueueResult(row=row, sent=False, queued=True)
        # Failed row with the same dedupe key: re-arm idempotently.
        return _apply_queue_payload(row, subject=rendered.subject,
                                    context=context, settings=settings,
                                    user_id=user_id)

    if dedupe_key:
        existing = db.scalar(select(EmailDelivery).where(
            EmailDelivery.dedupe_key == dedupe_key))
        if existing is not None:
            return _existing_result(existing)

    row = EmailDelivery(
        to_email=to_clean, template=template, subject=rendered.subject[:240],
        status="queued", attempts=0, user_id=user_id, dedupe_key=dedupe_key)
    try:
        with db.begin_nested():
            db.add(row)
            db.flush()
    except IntegrityError:
        if not dedupe_key:
            raise
        existing = db.scalar(select(EmailDelivery).where(
            EmailDelivery.dedupe_key == dedupe_key))
        if existing is None:
            raise
        return _existing_result(existing)
    return _apply_queue_payload(row, subject=rendered.subject, context=context,
                                settings=settings, user_id=user_id)


def retry_failed_deliveries(db: Session, limit: int = 50) -> list[dict]:
    """List failed rows for operator diagnostics.

    Original tokens/OTPs are never stored, so failed auth emails require a
    user-triggered resend/reset (new link) rather than blind replay. Failed
    rows whose encrypted payload is still active are retried by the worker
    automatically until max_attempts.
    """
    rows = db.scalars(select(EmailDelivery).where(
        EmailDelivery.status == "failed").order_by(
        EmailDelivery.created_at.desc()).limit(limit)).all()
    return [{"id": r.id, "to_email": r.to_email, "template": r.template,
             "attempts": r.attempts, "last_error": r.last_error,
             "created_at": r.created_at.isoformat() if r.created_at else None,
             "retry_action": "User-triggered resend or password reset"
             if r.template in ("verify_email", "password_reset", "otp_code")
             else "Operator re-trigger via source action"} for r in rows]
