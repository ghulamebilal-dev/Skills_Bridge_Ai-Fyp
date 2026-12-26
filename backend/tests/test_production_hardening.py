"""Production-hardening verification: real SMTP capture, branded templates,
delivery tracking and retries; session management/revocation; OTP brute-force
lockout; password-reset session invalidation; Stripe webhook dedupe / delayed
success / refunds / spoof rejection; researcher publication records and admin
monitoring endpoints.

All external network is local/mocked — no real inbox or Stripe calls.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import socket
import socketserver
import threading
import time
import uuid
from email import message_from_bytes
from email.policy import default as default_policy

import pytest
from pydantic import ValidationError
from sqlalchemy import select

from app.core.config import Settings, get_settings
from app.core.email import TEMPLATES, render_template, send_email
from app.db.models import ActionToken, Notification, RefreshToken
from app.db.models_prod import EmailDelivery, WebhookEvent
from app.db.session import SessionLocal
from tests.conftest import auth, login, register

WEBHOOK_SECRET = "whsec_hardening_test_secret"


# --------------------------------------------------------- SMTP capture ---
class _CaptureSMTPHandler(socketserver.StreamRequestHandler):
    def handle(self):
        self.wfile.write(b"220 localhost ESMTP SkillBridge test\r\n")
        self.wfile.flush()
        while True:
            line = self.rfile.readline()
            if not line:
                break
            cmd = line.decode("utf-8", "replace").strip()
            upper = cmd.upper()
            if upper.startswith("EHLO"):
                self.wfile.write(
                    b"250-localhost\r\n250-SIZE 10485760\r\n250 HELP\r\n")
            elif upper.startswith(("HELO", "MAIL FROM", "RCPT TO", "RSET", "NOOP")):
                self.wfile.write(b"250 OK\r\n")
            elif upper == "DATA":
                self.wfile.write(
                    b"354 End data with <CR><LF>.<CR><LF>\r\n")
                self.wfile.flush()
                chunks = []
                while True:
                    data_line = self.rfile.readline()
                    if not data_line or data_line == b".\r\n":
                        break
                    if data_line.startswith(b".."):
                        data_line = data_line[1:]
                    chunks.append(data_line)
                self.server.captured.append(b"".join(chunks))
                self.wfile.write(b"250 OK queued\r\n")
            elif upper == "QUIT":
                self.wfile.write(b"221 Bye\r\n")
                self.wfile.flush()
                break
            else:
                self.wfile.write(b"250 OK\r\n")
            self.wfile.flush()


class _CaptureSMTPServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.captured: list[bytes] = []


@pytest.fixture()
def smtp_capture(monkeypatch):
    server = _CaptureSMTPServer(("127.0.0.1", 0), _CaptureSMTPHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    settings = get_settings()
    monkeypatch.setattr(settings, "smtp_host", "127.0.0.1")
    monkeypatch.setattr(settings, "smtp_port", server.server_address[1])
    monkeypatch.setattr(settings, "smtp_user", "")
    monkeypatch.setattr(settings, "smtp_password", "")
    monkeypatch.setattr(settings, "smtp_use_tls", False)
    monkeypatch.setattr(settings, "smtp_use_ssl", False)
    monkeypatch.setattr(settings, "smtp_from", "no-reply@skillbridge.test")
    monkeypatch.setattr(settings, "smtp_timeout_seconds", 5.0)
    monkeypatch.setattr(settings, "smtp_max_attempts", 2)
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


def _decode_message(raw: bytes):
    msg = message_from_bytes(raw, policy=default_policy)
    html = text = ""
    for part in msg.walk():
        ctype = part.get_content_type()
        if ctype == "text/html":
            html = part.get_content()
        elif ctype == "text/plain":
            text = part.get_content()
    return msg, html, text


def test_smtp_delivery_tracking_dedupe_and_branded_content(smtp_capture):
    dedupe = f"verify:{uuid.uuid4().hex}"
    to = f"smtp-{uuid.uuid4().hex[:8]}@test.example"
    ctx = {"full_name": "Ayesha Khan",
           "verify_url": "https://app.skillbridge.test/verify-email?token=abc123"}
    with SessionLocal() as db:
        sent, row = send_email(db, to=to, template="verify_email", context=ctx,
                               dedupe_key=dedupe)
        db.commit()
        row_id = row.id
    assert sent is True and row.status == "sent"
    assert row.attempts == 1 and row.sent_at is not None
    assert row.last_error is None
    assert len(smtp_capture.captured) == 1
    msg, html, text = _decode_message(smtp_capture.captured[0])
    assert msg["To"] == to
    assert msg["Subject"] == "Verify your SkillBridge AI email"
    assert msg["From"].endswith("<no-reply@skillbridge.test>")
    assert "<!DOCTYPE html>" in html and "SkillBridge" in html
    assert "linear-gradient" in html  # branded header
    assert "Verify email" in html and ctx["verify_url"] in html
    assert "Verify email:" in text and "abc123" in text
    # Delivery ledger never stores message bodies/tokens.
    with SessionLocal() as db:
        stored = db.get(EmailDelivery, row_id)
        assert stored is not None
        assert not hasattr(stored, "body") and not hasattr(stored, "token")
        assert "abc123" not in (stored.subject + (stored.last_error or ""))
    # Duplicate dedupe key: acknowledged as sent, NOT delivered again.
    with SessionLocal() as db:
        sent2, row2 = send_email(db, to=to, template="verify_email", context=ctx,
                                dedupe_key=dedupe)
        db.commit()
        assert sent2 is True and row2.id == row_id and row2.attempts == 1
    assert len(smtp_capture.captured) == 1


def test_smtp_failure_retries_and_unconfigured_are_never_faked(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "smtp_max_attempts", 2)
    monkeypatch.setattr("app.core.email.time.sleep", lambda _s: None)
    # Closed local port -> immediate connection refused.
    probe = socket.socket()
    probe.bind(("127.0.0.1", 0))
    closed_port = probe.getsockname()[1]
    probe.close()
    monkeypatch.setattr(settings, "smtp_host", "127.0.0.1")
    monkeypatch.setattr(settings, "smtp_port", closed_port)
    monkeypatch.setattr(settings, "smtp_use_tls", False)
    monkeypatch.setattr(settings, "smtp_use_ssl", False)
    monkeypatch.setattr(settings, "smtp_timeout_seconds", 1.0)
    dedupe = f"otp:{uuid.uuid4().hex}"
    with SessionLocal() as db:
        sent, row = send_email(
            db, to="fail@test.example", template="otp_code",
            context={"full_name": "Failure", "code": "654321",
                     "expires_minutes": 5},
            dedupe_key=dedupe)
        db.commit()
        assert sent is False
        assert row.status == "failed" and row.attempts == 2
        assert row.sent_at is None
        assert row.last_error and "654321" not in row.last_error
        assert row.last_error.startswith(("ConnectionRefusedError",
                                          "OSError"))
    # Unconfigured SMTP: honest failed row, single attempt, no retry sleep.
    monkeypatch.setattr(settings, "smtp_host", "")
    with SessionLocal() as db:
        sent, row = send_email(
            db, to="nosmtp@test.example", template="password_reset",
            context={"full_name": "No SMTP",
                     "reset_url": "https://app.test/reset?token=x"},
            dedupe_key=f"reset:{uuid.uuid4().hex}")
        db.commit()
        assert sent is False and row.status == "failed"
        assert row.attempts == 1
        assert row.last_error == "SMTP not configured"
    with SessionLocal() as db:
        failed = db.scalars(select(EmailDelivery).where(
            EmailDelivery.to_email.in_(["fail@test.example",
                                        "nosmtp@test.example"]))).all()
        assert len(failed) == 2
        assert all(r.status == "failed" for r in failed)


def test_all_templates_render_branded_html_and_escape_user_content():
    ctx = {
        "verify_email": {"full_name": "<script>alert(1)</script>",
                         "verify_url": "https://app.test/verify?token=t"},
        "welcome": {"full_name": "A", "role_label": "Student",
                     "login_url": "https://app.test/login"},
        "password_reset": {"full_name": "A",
                            "reset_url": "https://app.test/reset?token=t"},
        "login_alert": {"full_name": "A", "login_time": "now",
                        "ip_address": "127.0.0.1",
                        "login_url": "https://app.test/login"},
        "otp_code": {"full_name": "A", "code": "123456",
                     "expires_minutes": 5},
        "notification": {"full_name": "A", "heading": "Update",
                         "message": "Something happened", "action_url": "/x"},
        "payment_receipt": {"full_name": "A", "amount_pkr": 1500,
                            "description": "<b>Course</b>",
                            "transaction_id": "txn1", "provider": "stripe",
                            "provider_label": "Stripe (test mode)",
                            "status": "SUCCEEDED",
                            "history_url": "https://app.test/settings"},
        "payment_refund": {"full_name": "A", "amount_pkr": 500,
                           "description": "Course"},
        "verification_update": {"full_name": "A", "role_label": "teacher",
                                "verification_status": "VERIFIED",
                                "note": "Looks good",
                                "action_url": "/expert"},
        "booking": {"full_name": "A", "heading": "Booking confirmed",
                    "message": "Your booking was confirmed.",
                    "action_url": "/dashboard"},
        "enrollment": {"full_name": "A", "course_title": "Maths",
                       "course_url": "/courses/1"},
    }
    assert set(ctx) == set(TEMPLATES)
    for name, context in ctx.items():
        rendered = render_template(name, context)
        assert rendered.subject
        assert rendered.html.startswith("<!DOCTYPE html>")
        assert "SkillBridge" in rendered.html
        assert "SkillBridge AI" in rendered.text
        assert "<script>" not in rendered.html
        if name == "verify_email":
            assert "&lt;script&gt;" in rendered.html
        if name == "payment_receipt":
            assert "1,500" in rendered.html and "&lt;b&gt;Course&lt;/b&gt;" in rendered.html
        if name == "otp_code":
            assert "123456" in rendered.html and "123456" in rendered.text


# -------------------------------------------------------- auth/session ---
def test_auth_sessions_list_revoke_and_revoke_all(client):
    from app.core.security import hash_token

    email = f"session-{uuid.uuid4().hex[:8]}@test.example"
    first = register(client, email)
    second = login(client, email, "Password123")
    third = login(client, email, "Password123")

    listed = client.get("/api/v1/auth/sessions", headers=auth(third["access_token"]))
    assert listed.status_code == 200
    items = listed.json()["items"]
    assert len(items) >= 3
    for item in items:
        assert "token_hash" not in item
        assert "id" in item and "created_at" in item and "expires_at" in item

    # Revoking one session invalidates only its own refresh token.
    with SessionLocal() as db:
        second_row = db.scalar(select(RefreshToken).where(
            RefreshToken.token_hash == hash_token(second["refresh_token"])))
        assert second_row is not None
    revoke = client.delete(f"/api/v1/auth/sessions/{second_row.id}",
                           headers=auth(third["access_token"]))
    assert revoke.status_code == 200
    # Revoking one session leaves the other sessions usable.
    rotated = client.post("/api/v1/auth/refresh",
                          json={"refresh_token": first["refresh_token"]})
    assert rotated.status_code == 200, rotated.text
    first_new = rotated.json()
    # Replaying the revoked token is detected: all remaining sessions for the
    # account are revoked as a theft precaution.
    replay = client.post("/api/v1/auth/refresh",
                         json={"refresh_token": second["refresh_token"]})
    assert replay.status_code == 401
    assert client.post("/api/v1/auth/refresh",
                       json={"refresh_token": third["refresh_token"]}
                       ).status_code == 401
    assert client.post("/api/v1/auth/refresh",
                       json={"refresh_token": first_new["refresh_token"]}
                       ).status_code == 401

    # Use a fresh login as the current session (cookie matches it) while an
    # older session is still active, then revoke all others keeping current.
    extra = login(client, email, "Password123")
    current = login(client, email, "Password123")
    result = client.post("/api/v1/auth/sessions/revoke-all?keep_current=true",
                         headers=auth(current["access_token"]))
    assert result.status_code == 200
    assert result.json()["revoked"] >= 1
    still = client.post("/api/v1/auth/refresh",
                        json={"refresh_token": current["refresh_token"]})
    assert still.status_code == 200, still.text
    # Without keep_current, the current session is revoked too.
    latest_body = still.json()
    all_gone = client.post("/api/v1/auth/sessions/revoke-all",
                           headers=auth(latest_body["access_token"]))
    assert all_gone.status_code == 200
    assert all_gone.json()["revoked"] >= 1
    assert client.post("/api/v1/auth/refresh",
                       json={"refresh_token": latest_body["refresh_token"]}
                       ).status_code == 401
    assert client.post("/api/v1/auth/refresh",
                       json={"refresh_token": extra["refresh_token"]}
                       ).status_code == 401


def test_password_reset_revokes_sessions_and_resend_rotates_tokens(client):
    email = f"reset-{uuid.uuid4().hex[:8]}@test.example"
    data = register(client, email)
    old_refresh = data["refresh_token"]
    forgot = client.post("/api/v1/auth/forgot-password", json={"email": email})
    assert forgot.status_code == 200
    reset_token = forgot.json()["dev_reset_token"]
    changed = client.post("/api/v1/auth/reset-password", json={
        "token": reset_token, "new_password": "BrandNewPass456"})
    assert changed.status_code == 200
    # Single-use reset token
    reuse = client.post("/api/v1/auth/reset-password", json={
        "token": reset_token, "new_password": "AnotherPass789"})
    assert reuse.status_code == 400
    # All refresh sessions revoked by password reset.
    stale = client.post("/api/v1/auth/refresh",
                        json={"refresh_token": old_refresh})
    assert stale.status_code == 401
    new_session = login(client, email, "BrandNewPass456")
    assert new_session["access_token"]

    # Resend verification rotates the token and invalidates the old link.
    email2 = f"resend-{uuid.uuid4().hex[:8]}@test.example"
    reg = client.post("/api/v1/auth/register", json={
        "email": email2, "password": "Password123", "full_name": "Resend User",
        "role": "STUDENT"})
    assert reg.status_code == 201
    token1 = reg.json()["dev_email_verification_token"]
    again = client.post("/api/v1/auth/resend-verification", json={"email": email2})
    assert again.status_code == 200
    token2 = again.json()["dev_email_verification_token"]
    assert token2 and token2 != token1
    # Old token is retired immediately; new token works once.
    assert client.post("/api/v1/auth/verify-email",
                       json={"token": token1}).status_code == 400
    ok = client.post("/api/v1/auth/verify-email", json={"token": token2})
    assert ok.status_code == 200
    assert client.post("/api/v1/auth/verify-email",
                       json={"token": token2}).status_code == 400


def test_privileged_2fa_otp_brute_force_locks_challenge(client):
    email = f"otp-{uuid.uuid4().hex[:8]}@test.example"
    register(client, email, role="TEACHER", name="OTP Teacher")
    login_resp = client.post("/api/v1/auth/login", json={
        "email": email, "password": "Password123"})
    assert login_resp.status_code == 200
    body = login_resp.json()
    assert body["requires_2fa"] is True
    challenge = body["challenge_token"]
    code = body["dev_2fa_code"]
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(5):
        r = client.post("/api/v1/auth/2fa/verify", json={
            "challenge_token": challenge, "code": wrong})
        assert r.status_code == 401
    # Challenge is burned after five failures, even with the correct code.
    locked = client.post("/api/v1/auth/2fa/verify", json={
        "challenge_token": challenge, "code": code})
    assert locked.status_code in (401, 429)
    with SessionLocal() as db:
        row = db.scalar(select(ActionToken).where(
            ActionToken.purpose == f"2fa:{challenge}"))
        assert row is not None and row.attempts == 5 and row.used_at is not None
    # A fresh login/challenge still succeeds (brute force is scoped).
    fresh = client.post("/api/v1/auth/login", json={
        "email": email, "password": "Password123"}).json()
    ok = client.post("/api/v1/auth/2fa/verify", json={
        "challenge_token": fresh["challenge_token"],
        "code": fresh["dev_2fa_code"]})
    assert ok.status_code == 200, ok.text
    assert ok.json()["access_token"]


def test_dev_tokens_never_returned_when_disabled_and_prod_flags_refused(
        client, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "expose_dev_tokens", False)
    monkeypatch.setattr(settings, "smtp_host", "")
    email = f"nodev-{uuid.uuid4().hex[:8]}@test.example"
    reg = client.post("/api/v1/auth/register", json={
        "email": email, "password": "Password123", "full_name": "No Dev",
        "role": "STUDENT"})
    assert reg.status_code == 201
    body = reg.json()
    assert body["verification_email_sent"] is False
    assert "dev_email_verification_token" not in body
    forgot = client.post("/api/v1/auth/forgot-password", json={"email": email})
    assert forgot.status_code == 200
    assert forgot.json()["email_sent"] is False
    assert "dev_reset_token" not in forgot.json()
    # Privileged login cannot proceed when email is neither sent nor dev.
    teacher = f"nodev-t-{uuid.uuid4().hex[:8]}@test.example"
    with SessionLocal() as db:
        from app.core.security import hash_password
        from app.db.models import Role, User
        db.add(User(email=teacher, password_hash=hash_password("Password123"),
                    full_name="Priv", role=Role.TEACHER, email_verified=True))
        db.commit()
    blocked = client.post("/api/v1/auth/login", json={
        "email": teacher, "password": "Password123"})
    assert blocked.status_code == 503
    assert "dev_2fa_code" not in blocked.json()

    base = {
        "environment": "production",
        "database_url": "postgresql+psycopg://skillbridge:secure-production-database-password-123@db:5432/skillbridge",
        "jwt_secret": "secure-production-jwt-secret-at-least-32-characters",
        "cors_origins": "https://skillbridge.example",
        "frontend_url": "https://skillbridge.example",
        "smtp_host": "smtp.mail-provider.example.net",
        "smtp_from": "no-reply@skillbridge.example.net",
        "smtp_user": "mailer", "smtp_password": "smtp-test-secret",
        "expose_dev_tokens": False, "payment_sandbox_enabled": False,
    }
    with pytest.raises(ValidationError, match="REQUIRE_2FA_PRIVILEGED"):
        Settings(_env_file=None, require_2fa_privileged=False, **base)
    with pytest.raises(ValidationError, match="SMTP"):
        Settings(_env_file=None, **{**base, "smtp_use_tls": False,
                                    "smtp_use_ssl": False})
    assert Settings(_env_file=None, **base).environment == "production"


def test_trusted_proxy_client_ip_only_honors_configured_proxies(monkeypatch):
    from starlette.requests import Request
    from app.core.phase2 import client_ip
    settings = get_settings()

    def req(peer: str, xff: str = ""):
        headers = [(b"x-forwarded-for", xff.encode())] if xff else []
        return Request({"type": "http", "method": "GET", "path": "/",
                        "headers": headers, "client": (peer, 1234),
                        "scheme": "http", "server": ("test", 80)})

    monkeypatch.setattr(settings, "trusted_proxy_ips", "")
    assert client_ip(req("172.18.0.1", "203.0.113.9")) == "172.18.0.1"
    monkeypatch.setattr(settings, "trusted_proxy_ips", "172.18.0.0/16")
    assert client_ip(req("172.18.0.1", "203.0.113.9")) == "203.0.113.9"
    # Client-supplied prefix is ignored; the right-most hop (appended by the
    # trusted proxy) is authoritative.
    assert client_ip(req("172.18.0.1", "1.2.3.4, 203.0.113.9")) == "203.0.113.9"
    assert client_ip(req("172.18.0.1", "not-an-ip")) == "172.18.0.1"
    # Untrusted peers cannot inject forwarded headers.
    assert client_ip(req("198.51.100.7", "203.0.113.9")) == "198.51.100.7"
    monkeypatch.setattr(settings, "trusted_proxy_ips", "172.18.0.1")
    assert client_ip(req("172.18.0.1", "203.0.113.9")) == "203.0.113.9"


def test_admin_suspend_revokes_sessions_and_admin_monitor_rbac(client):
    email = f"suspend-{uuid.uuid4().hex[:8]}@test.example"
    data = register(client, email)
    suspended = client.post(
        f"/api/v1/admin/users/{data['user']['id']}/status",
        json={"decision": "suspend", "note": "Policy review"},
        headers=auth(login_session := login(
            client, "admin@test.example", "AdminPass123")["access_token"]))
    assert suspended.status_code == 200
    assert client.post("/api/v1/auth/refresh",
                       json={"refresh_token": data["refresh_token"]}
                       ).status_code == 401
    assert client.post("/api/v1/auth/login", json={
        "email": email, "password": "Password123"}).status_code == 403
    with SessionLocal() as db:
        from sqlalchemy import update as sa_update
        from app.db.models import AccountStatus, User
        db.execute(sa_update(User).where(User.id == data["user"]["id"]).values(
            status=AccountStatus.ACTIVE))
        db.commit()
    assert login(client, email, "Password123")["access_token"]

    for path in ("/api/v1/admin/payments",
                 "/api/v1/admin/email-deliveries",
                 "/api/v1/admin/webhook-events"):
        assert client.get(path, headers=auth(data["access_token"])).status_code == 403
        assert client.get(path, headers=auth(login_session)).status_code == 200

    # Suspending also kills pending 2FA challenges for privileged accounts.
    t_email = f"susp-t-{uuid.uuid4().hex[:8]}@test.example"
    register(client, t_email, role="TEACHER", name="Suspend Teacher")
    pending = client.post("/api/v1/auth/login", json={
        "email": t_email, "password": "Password123"}).json()
    assert pending["requires_2fa"]
    listed = client.get("/api/v1/admin/users?q=" + t_email,
                        headers=auth(login_session)).json()["items"]
    t_id = listed[0]["id"]
    r = client.post(f"/api/v1/admin/users/{t_id}/status",
                    json={"decision": "suspend"},
                    headers=auth(login_session))
    assert r.status_code == 200
    blocked = client.post("/api/v1/auth/2fa/verify", json={
        "challenge_token": pending["challenge_token"],
        "code": pending["dev_2fa_code"]})
    assert blocked.status_code == 401


# ------------------------------------------------------------- stripe ---
def _stripe_signature(payload: bytes, secret: str = WEBHOOK_SECRET) -> str:
    ts = int(time.time())
    sig = hmac.new(secret.encode(), f"{ts}.".encode() + payload,
                   hashlib.sha256).hexdigest()
    return f"t={ts},v1={sig}"


def _configure_stripe(monkeypatch):
    from app.modules.payments import router as payments_router
    import httpx
    settings = get_settings()
    monkeypatch.setattr(settings, "stripe_secret_key", "sk_test_hardening")
    monkeypatch.setattr(settings, "stripe_webhook_secret", WEBHOOK_SECRET)
    monkeypatch.setattr(settings, "stripe_success_url",
                        "https://app.example/ok")
    monkeypatch.setattr(settings, "stripe_cancel_url",
                        "https://app.example/no")

    def handler(request):
        if request.url.path.endswith("/checkout/sessions"):
            return httpx.Response(200, json={
                "id": f"cs_test_{uuid.uuid4().hex[:12]}",
                "url": "https://checkout.stripe.com/c/pay/x"})
        return httpx.Response(404, json={})

    from app.modules.payments.stripe_provider import StripeProvider
    transport = httpx.MockTransport(handler)
    monkeypatch.setattr(
        payments_router, "get_payment_provider",
        lambda name, s=None: StripeProvider(s or settings, transport=transport))


def _post_event(client, event: dict, secret: str = WEBHOOK_SECRET,
                signature: str | None = None):
    payload = json.dumps(event).encode()
    headers = {"content-type": "application/json",
               "stripe-signature": signature or _stripe_signature(payload, secret)}
    return client.post("/api/v1/payments/webhook/stripe", content=payload,
                       headers=headers)


def _new_checkout(client):
    email = f"pay-{uuid.uuid4().hex[:8]}@test.example"
    token = register(client, email, "STUDENT", "Pay Student")["access_token"]
    courses = client.get("/api/v1/courses").json()["items"]
    course = next(c for c in courses if "Mathematics" in c["title"])
    r = client.post("/api/v1/payments/checkout/session", headers=auth(token),
                    json={"provider": "stripe", "course_service_id": course["id"]})
    assert r.status_code == 201, r.text
    return token, course, r.json()


def test_stripe_webhook_dedupe_delayed_refund_and_monitoring(client, monkeypatch):
    _configure_stripe(monkeypatch)
    token, course, txn = _new_checkout(client)
    amount = txn["amount_pkr"]
    event_id = f"evt_dup_{uuid.uuid4().hex[:10]}"

    def success_event(evt_id, txn_id):
        return {"id": evt_id, "type": "checkout.session.completed",
                "data": {"object": {
                    "id": txn["provider_reference"], "payment_status": "paid",
                    "payment_intent": "pi_hardening_1",
                    "amount_total": amount * 100, "currency": "pkr",
                    "metadata": {"transaction_id": txn_id}}}}

    # Spoofed signature refused, nothing recorded.
    spoof = _post_event(client, success_event("evt_spoof", txn["id"]),
                        signature="t=1,v1=deadbeef")
    assert spoof.status_code == 400
    with SessionLocal() as db:
        assert db.scalar(select(WebhookEvent).where(
            WebhookEvent.event_id == "evt_spoof")) is None
    # Amount mismatch refused and not recorded.
    bad = success_event("evt_bad_amount", txn["id"])
    bad["data"]["object"]["amount_total"] = 100
    assert _post_event(client, bad).status_code == 400
    with SessionLocal() as db:
        assert db.scalar(select(WebhookEvent).where(
            WebhookEvent.event_id == "evt_bad_amount")) is None

    first = _post_event(client, success_event(event_id, txn["id"]))
    assert first.status_code == 200 and first.json()["status"] == "SUCCEEDED"
    replay = _post_event(client, success_event(event_id, txn["id"]))
    assert replay.status_code == 200 and replay.json()["duplicate"] is True
    with SessionLocal() as db:
        hooks = db.scalars(select(WebhookEvent).where(
            WebhookEvent.event_id == event_id)).all()
        assert len(hooks) == 1 and hooks[0].status == "processed"
        notes = db.scalars(select(Notification).where(
            Notification.user_id == txn["payer_id"],
            Notification.kind == "course_enrollment")).all()
        assert len(notes) == 1
        receipts = db.scalars(select(EmailDelivery).where(
            EmailDelivery.dedupe_key == f"receipt:{txn['id']}")).all()
        assert len(receipts) == 1
    mine = client.get("/api/v1/payments/mine", headers=auth(token)).json()
    settled = next(t for t in mine["items"] if t["id"] == txn["id"])
    assert settled["status"] == "SUCCEEDED"

    # Refund webhook is idempotent and updates ledger exactly once.
    refund_event = {
        "id": f"evt_refund_{uuid.uuid4().hex[:10]}", "type": "charge.refunded",
        "data": {"object": {"id": "ch_refund_1",
                            "amount_refunded": amount * 100,
                            "metadata": {"transaction_id": txn["id"]}}}}
    refunded = _post_event(client, refund_event)
    assert refunded.status_code == 200 and refunded.json()["status"] == "REFUNDED"
    refund_replay = _post_event(client, refund_event)
    assert refund_replay.status_code == 200 and refund_replay.json()["duplicate"] is True
    mine = client.get("/api/v1/payments/mine", headers=auth(token)).json()
    settled = next(t for t in mine["items"] if t["id"] == txn["id"])
    assert settled["refunded_pkr"] == amount
    # Replayed refund must not double-notify.
    with SessionLocal() as db:
        refund_notes = db.scalars(select(Notification).where(
            Notification.user_id == txn["payer_id"],
            Notification.kind == "payment_refund")).all()
        assert len(refund_notes) == 1

    # Delayed success: expired checkout -> FAILED, then payment_intent.succeeded.
    token2, _, txn2 = _new_checkout(client)
    amount2 = txn2["amount_pkr"]
    expired = {"id": f"evt_exp_{uuid.uuid4().hex[:8]}",
               "type": "checkout.session.expired",
               "data": {"object": {"id": txn2["provider_reference"],
                                   "metadata": {"transaction_id": txn2["id"]}}}}
    assert _post_event(client, expired).status_code == 200
    mine2 = client.get("/api/v1/payments/mine", headers=auth(token2)).json()
    assert next(t for t in mine2["items"] if t["id"] == txn2["id"])["status"] == "FAILED"
    delayed = {"id": f"evt_delay_{uuid.uuid4().hex[:8]}",
               "type": "payment_intent.succeeded",
               "data": {"object": {"id": "pi_delayed_1",
                                   "amount_received": amount2 * 100,
                                   "currency": "pkr",
                                   "metadata": {"transaction_id": txn2["id"]}}}}
    settled2 = _post_event(client, delayed)
    assert settled2.status_code == 200, settled2.text
    assert settled2.json()["status"] == "SUCCEEDED"
    mine2 = client.get("/api/v1/payments/mine", headers=auth(token2)).json()
    row2 = next(t for t in mine2["items"] if t["id"] == txn2["id"])
    assert row2["status"] == "SUCCEEDED"
    # Open redirect via checkout return URLs is refused.
    redirect = client.post("/api/v1/payments/checkout/session",
                           headers=auth(token2),
                           json={"provider": "stripe",
                                 "course_service_id": course["id"],
                                 "success_url": "https://evil.example/phish"})
    assert redirect.status_code == 400

    admin_token = login(client, "admin@test.example",
                        "AdminPass123")["access_token"]
    events = client.get("/api/v1/admin/webhook-events?page_size=200",
                        headers=auth(admin_token)).json()
    assert events["total"] >= 4
    assert any(e["event_id"] == event_id for e in events["items"])
    ledger = client.get("/api/v1/admin/payments?page_size=200",
                        headers=auth(admin_token)).json()
    assert ledger["summary"]["gross_settled_pkr"] >= amount + amount2
    assert ledger["summary"]["refunded_pkr"] >= amount
    assert ledger["summary"]["net_pkr"] == (
        ledger["summary"]["gross_settled_pkr"] - ledger["summary"]["refunded_pkr"])
    found = next(t for t in ledger["items"] if t["id"] == txn["id"])
    assert found["payer_email"] and found["mode"] == "test"
    emails = client.get("/api/v1/admin/email-deliveries?page_size=200",
                        headers=auth(admin_token)).json()
    assert emails["summary"]["failed"] + emails["summary"]["sent"] >= 1


# -------------------------------------------------- researcher records ---
def test_researcher_publications_crud_ownership_and_public_profile(client):
    email = f"pub-{uuid.uuid4().hex[:8]}@test.example"
    data = register(client, email, role="RESEARCHER", name="Dr. Pub")
    token = data["access_token"]
    headers = auth(token)
    created = client.post("/api/v1/researcher/me/publications", headers=headers,
                          json={"title": "Diabetes prediction with ML",
                                "authors": "Dr. Pub, A. Student",
                                "venue": "IEEE Health", "year": 2026,
                                "doi": "10.1000/test",
                                "url": "https://doi.org/10.1000/test",
                                "abstract": "A study."})
    assert created.status_code == 201, created.text
    pub_id = created.json()["id"]
    listed = client.get("/api/v1/researcher/me/publications", headers=headers)
    assert listed.status_code == 200
    assert [p["id"] for p in listed.json()["items"]] == [pub_id]
    # Unsafe URL scheme rejected (stored XSS via javascript:).
    bad_url = client.post("/api/v1/researcher/me/publications", headers=headers,
                          json={"title": "Bad link", "url": "javascript:alert(1)"})
    assert bad_url.status_code == 422
    updated = client.put(f"/api/v1/researcher/me/publications/{pub_id}",
                         headers=headers,
                         json={"title": "Updated publication title",
                               "venue": "Springer", "year": 2027})
    assert updated.status_code == 200
    assert updated.json()["title"] == "Updated publication title"
    assert updated.json()["year"] == 2027

    # Another researcher cannot modify or delete it (ownership/IDOR).
    other_email = f"pub2-{uuid.uuid4().hex[:8]}@test.example"
    other = register(client, other_email, role="RESEARCHER", name="Dr. Other")
    other_headers = auth(other["access_token"])
    assert client.put(f"/api/v1/researcher/me/publications/{pub_id}",
                      headers=other_headers,
                      json={"title": "Hijacked"}).status_code == 404
    assert client.delete(f"/api/v1/researcher/me/publications/{pub_id}",
                         headers=other_headers).status_code == 404
    # Students cannot access researcher endpoints.
    student = register(client, f"pub-s-{uuid.uuid4().hex[:8]}@test.example")
    assert client.get("/api/v1/researcher/me/publications",
                      headers=auth(student["access_token"])).status_code == 403

    # Public directory includes publication_records once admin-verified.
    admin_token = login(client, "admin@test.example",
                        "AdminPass123")["access_token"]
    profile_id = client.get("/api/v1/auth/me", headers=headers).json()[
        "researcher_profile"]["id"]
    verify = client.post(f"/api/v1/admin/verification/researcher/{profile_id}",
                         json={"decision": "verify"},
                         headers=auth(admin_token))
    assert verify.status_code == 200
    public = client.get("/api/v1/researchers").json()["items"]
    match = next(r for r in public if r["id"] == profile_id)
    assert match["publication_records"][0]["title"] == "Updated publication title"
    # Public directory never leaks email addresses.
    assert all("email" not in r for r in public)
    # Delete, then public profile no longer lists it.
    deleted = client.delete(f"/api/v1/researcher/me/publications/{pub_id}",
                            headers=headers)
    assert deleted.status_code == 200
    assert client.get("/api/v1/researcher/me/publications",
                      headers=headers).json()["items"] == []
    public = client.get("/api/v1/researchers").json()["items"]
    match = next(r for r in public if r["id"] == profile_id)
    assert match["publication_records"] == []
