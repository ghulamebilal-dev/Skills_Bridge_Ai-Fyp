"""Web security regression tests: SQL injection, CSRF/cookie/CORS controls,
XSS reflection, expired/tampered tokens, IDOR and privilege escalation.

Complements ``test_production_hardening.py`` (SMTP capture, OTP brute force,
reset/session revocation, webhook dedupe/refund/spoof, trusted proxy).
No external network or real credentials are used.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import jwt

from app.core.config import get_settings
from tests.conftest import auth, login, register


def _email(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}@test.example"


# --------------------------------------------------------------- SQL injection
def test_sqli_payloads_do_not_bypass_auth_or_widen_queries(client):
    email = _email("sqli")
    register(client, email)
    client.cookies.clear()

    # Classic SQLi payloads in the login body never authenticate.
    for bad_email, bad_password in [
        ("' OR '1'='1' --", "' OR '1'='1' --"),
        (email, "' OR '1'='1"),
        (f"{email}' OR 1=1 --", "Password123"),
        ("admin@test.example' --", "anything"),
    ]:
        r = client.post("/api/v1/auth/login",
                        json={"email": bad_email, "password": bad_password})
        assert r.status_code in (401, 422), (bad_email, r.status_code, r.text)
        assert "access_token" not in r.text

    # Forgot-password with hostile input is handled literally, never leaks
    # whether an account matched, and never issues someone else's token.
    r = client.post("/api/v1/auth/forgot-password",
                    json={"email": "' OR 1=1 --@test.example"})
    assert r.status_code in (200, 422)
    assert "dev_reset_token" not in r.text

    # Marketplace search is bound-parameterised: injection text matches
    # nothing instead of widening the result set or leaking rows.
    baseline = client.get("/api/v1/marketplace/teachers?page_size=50")
    assert baseline.status_code == 200 and baseline.json()["total"] >= 1
    for payload in ("' OR '1'='1", "%' OR 1=1 --",
                    "' UNION SELECT * FROM users --"):
        r = client.get("/api/v1/marketplace/teachers", params={"q": payload})
        assert r.status_code == 200, r.text
        assert r.json()["total"] == 0
        assert "@test.example" not in r.text

    # Admin user search: forbidden for students even with an injection
    # payload; for the admin the payload is literal text (no rows).
    student = register(client, _email("sqli-s"))
    assert client.get("/api/v1/admin/users",
                      params={"q": "' OR 1=1 --"},
                      headers=auth(student["access_token"])).status_code == 403
    admin = login(client, "admin@test.example", "AdminPass123")
    client.cookies.clear()
    r = client.get("/api/v1/admin/users", params={"q": "%' OR '1'='1"},
                   headers=auth(admin["access_token"]))
    assert r.status_code == 200 and r.json()["total"] == 0


# ------------------------------------------------------ CSRF / cookies / CORS
def test_auth_cookies_are_samesite_lax_httponly_and_cors_blocks_foreign_origins(client):
    email = _email("csrf")
    register(client, email)
    client.cookies.clear()
    r = client.post("/api/v1/auth/login",
                    json={"email": email, "password": "Password123"})
    assert r.status_code == 200
    set_cookies = r.headers.get_list("set-cookie")
    access = next(c for c in set_cookies if c.startswith("access_token="))
    refresh = next(c for c in set_cookies if c.startswith("refresh_token="))
    for cookie in (access, refresh):
        low = cookie.lower()
        assert "httponly" in low, cookie
        assert "samesite=lax" in low.replace(" ", ""), cookie
    # SameSite=Lax keeps these cookies off cross-site POST/PUT/DELETE
    # requests, which is the CSRF boundary for the cookie fallback auth.

    # Untrusted origins receive no CORS grant on state-changing API calls.
    evil = client.options("/api/v1/auth/logout", headers={
        "Origin": "https://evil.example",
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "authorization,content-type",
    })
    assert evil.headers.get("access-control-allow-origin") is None
    allowed = get_settings().cors_origin_list[0]
    good = client.options("/api/v1/auth/logout", headers={
        "Origin": allowed,
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "authorization,content-type",
    })
    assert good.headers.get("access-control-allow-origin") == allowed
    client.cookies.clear()


# ------------------------------------------------------------------------ XSS
def test_xss_payloads_are_not_reflected_in_auth_or_search_responses(client):
    client.cookies.clear()
    script = '<script>alert("xss")</script>'
    # A failed login never reflects the submitted credentials, and all API
    # errors are JSON (never an HTML page a browser would execute markup in).
    r = client.post("/api/v1/auth/login", json={
        "email": _email("xss-probe"),
        "password": script + "<img src=x onerror=alert(1)>",
    })
    assert r.status_code == 401
    assert r.headers.get("content-type", "").startswith("application/json")
    assert "<script" not in r.text.lower()
    assert "onerror" not in r.text.lower()

    # Validation errors are JSON-encoded (FastAPI includes the rejected input
    # as a JSON string, which is data — never rendered as HTML by clients).
    r = client.post("/api/v1/auth/login", json={
        "email": f"{script}@test.example", "password": "x"})
    assert r.status_code == 422
    assert r.headers.get("content-type", "").startswith("application/json")

    for payload in (script, '<img src=x onerror=alert(1)>',
                    '"><svg onload=alert(1)>'):
        r = client.get("/api/v1/marketplace/teachers", params={"q": payload})
        assert r.status_code == 200
        assert r.headers.get("content-type", "").startswith("application/json")
        assert "<script" not in r.text.lower()
        assert "onerror" not in r.text.lower()
        assert "onload" not in r.text.lower()


# ----------------------------------------------------- tokens: invalid/expired
def test_invalid_expired_and_wrong_type_tokens_are_rejected(client):
    user = register(client, _email("tokens"))
    client.cookies.clear()
    token = user["access_token"]

    header, payload, sig = token.split(".")
    tampered = f"{header}.{payload}.{sig[:-4]}AAAA"
    assert client.get("/api/v1/auth/me", headers=auth(tampered)).status_code == 401
    assert client.get("/api/v1/auth/me", headers=auth("not-a-jwt")).status_code == 401
    assert client.get("/api/v1/auth/me",
                      headers=auth("")).status_code in (401, 403)

    s = get_settings()
    now = datetime.now(timezone.utc)
    expired = jwt.encode(
        {"sub": user["user"]["id"], "role": "STUDENT", "type": "access",
         "iat": now - timedelta(hours=2), "exp": now - timedelta(hours=1)},
        s.jwt_secret, algorithm=s.jwt_algorithm)
    assert client.get("/api/v1/auth/me", headers=auth(expired)).status_code == 401

    wrong_type = jwt.encode(
        {"sub": user["user"]["id"], "role": "STUDENT", "type": "refresh",
         "iat": now, "exp": now + timedelta(minutes=5)},
        s.jwt_secret, algorithm=s.jwt_algorithm)
    assert client.get("/api/v1/auth/me", headers=auth(wrong_type)).status_code == 401

    # Garbage refresh token is rejected.
    assert client.post("/api/v1/auth/refresh",
                       json={"refresh_token": "garbage"}).status_code == 401

    # A junk Authorization header must never fall back to session cookies.
    register(client, _email("cookie"))
    r = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer junk"})
    assert r.status_code == 401
    assert client.get("/api/v1/auth/me").status_code == 200  # cookie works alone
    client.cookies.clear()


# ------------------------------------------------------- IDOR + privilege gates
def test_cross_user_idor_and_privilege_escalation_are_blocked(client):
    a = register(client, _email("idor-a"))
    client.cookies.clear()
    b = register(client, _email("idor-b"))
    client.cookies.clear()
    headers_a = auth(a["access_token"])
    headers_b = auth(b["access_token"])

    # Student B cannot revoke a session owned by student A (IDOR).
    sessions = client.get("/api/v1/auth/sessions", headers=headers_a).json()["items"]
    assert sessions
    r = client.delete(f"/api/v1/auth/sessions/{sessions[0]['id']}", headers=headers_b)
    assert r.status_code == 404
    # ... while A can still use that session.
    assert client.get("/api/v1/auth/me", headers=headers_a).status_code == 200

    # Self-service role change is ignored and cannot grant admin/teacher APIs.
    r = client.patch("/api/v1/auth/me", json={"role": "ADMIN"},
                     headers=headers_b)
    assert r.status_code == 200 and r.json()["role"] == "STUDENT"
    for path in ("/api/v1/admin/stats", "/api/v1/admin/users",
                 "/api/v1/admin/email-deliveries", "/api/v1/admin/webhook-events",
                 "/api/v1/teachers/me", "/api/v1/researcher/me/publications"):
        r = client.get(path, headers=headers_b)
        assert r.status_code == 403, (path, r.status_code)

    # Payment/admin monitoring endpoints reject unauthenticated requests.
    client.cookies.clear()
    for path in ("/api/v1/auth/me", "/api/v1/admin/stats",
                 "/api/v1/admin/payments", "/api/v1/admin/email-deliveries",
                 "/api/v1/admin/webhook-events"):
        assert client.get(path).status_code == 401, path
