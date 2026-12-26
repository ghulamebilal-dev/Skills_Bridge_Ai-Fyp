import asyncio
from types import SimpleNamespace

import pytest
import redis
from fastapi import HTTPException
from starlette.requests import Request

from app.core.phase2 import rate_limit
from tests.conftest import auth, login, register


def test_unverified_user_cannot_log_in(client):
    response = client.post("/api/v1/auth/register", json={
        "email": "unverified@test.example", "password": "Password123",
        "full_name": "Unverified User", "role": "STUDENT"})
    assert response.status_code == 201

    response = client.post("/api/v1/auth/login", json={
        "email": "unverified@test.example", "password": "Password123"})
    assert response.status_code == 403
    assert "verify your email" in response.json()["detail"].lower()


def test_login_and_two_factor_attempts_are_rate_limited(client):
    for _ in range(8):
        response = client.post("/api/v1/auth/login", json={
            "email": "bruteforce@test.example", "password": "WrongPassword123"})
        assert response.status_code == 401
    blocked = client.post("/api/v1/auth/login", json={
        "email": "bruteforce@test.example", "password": "WrongPassword123"})
    assert blocked.status_code == 429

    for _ in range(5):
        response = client.post("/api/v1/auth/2fa/verify", json={
            "challenge_token": "challenge-for-rate-test", "code": "000000"})
        assert response.status_code == 401
    blocked = client.post("/api/v1/auth/2fa/verify", json={
        "challenge_token": "challenge-for-rate-test", "code": "000000"})
    assert blocked.status_code == 429


def test_production_rate_limit_uses_redis_and_fails_closed(monkeypatch):
    calls = []

    class FakeRedis:
        def eval(self, *args):
            calls.append(args)
            return 1

    monkeypatch.setattr("app.core.phase2.get_settings", lambda: SimpleNamespace(
        environment="staging", redis_url="redis://redis:6379/0",
        rate_limit_per_minute=60))
    monkeypatch.setattr("app.core.phase2._rate_limit_redis", lambda _url: FakeRedis())
    dependency = rate_limit("production-test", limit=4, window_seconds=60,
                            key_from_body="email")
    scope = {"type": "http", "method": "POST", "path": "/login",
             "headers": [], "client": ("192.0.2.10", 1234), "query_string": b""}

    async def receive():
        return {"type": "http.request", "body": b'{"email":"demo@example.net"}',
                "more_body": False}

    asyncio.run(dependency(Request(scope, receive)))
    assert calls and "ZREMRANGEBYSCORE" in calls[0][0]
    assert calls[0][1] == 1
    assert calls[0][2].startswith("skillbridge:rate:production-test:")

    def redis_unavailable(_url):
        class OfflineRedis:
            def eval(self, *_args):
                raise redis.ConnectionError("offline")
        return OfflineRedis()

    monkeypatch.setattr("app.core.phase2._rate_limit_redis", redis_unavailable)
    with pytest.raises(HTTPException) as error:
        asyncio.run(dependency(Request(scope, receive)))
    assert error.value.status_code == 503


def test_register_login_me(client):
    data = register(client, "auth1@test.example")
    assert data["user"]["role"] == "STUDENT"
    me = client.get("/api/v1/auth/me", headers=auth(data["access_token"]))
    assert me.status_code == 200 and me.json()["email"] == "auth1@test.example"
    again = login(client, "auth1@test.example", "Password123")
    assert again["access_token"]


def test_public_admin_registration_rejected(client):
    r = client.post("/api/v1/auth/register", json={
        "email": "evil@test.example", "password": "Password123",
        "full_name": "Evil", "role": "ADMIN"})
    assert r.status_code == 403


def test_duplicate_email_and_bad_login(client):
    register(client, "dup@test.example")
    r = client.post("/api/v1/auth/register", json={
        "email": "dup@test.example", "password": "Password123",
        "full_name": "Dup", "role": "STUDENT"})
    assert r.status_code == 409
    r = client.post("/api/v1/auth/login", json={"email": "dup@test.example", "password": "wrong"})
    assert r.status_code == 401


def test_refresh_rotation_and_logout(client):
    data = register(client, "refresh@test.example")
    r = client.post("/api/v1/auth/refresh", json={"refresh_token": data["refresh_token"]})
    assert r.status_code == 200
    # Old refresh token must not work twice (rotation).
    r2 = client.post("/api/v1/auth/refresh", json={"refresh_token": data["refresh_token"]})
    assert r2.status_code == 401
    new = r.json()
    out = client.post("/api/v1/auth/logout", json={"refresh_token": new["refresh_token"]},
                      headers=auth(new["access_token"]))
    assert out.status_code == 200
    r3 = client.post("/api/v1/auth/refresh", json={"refresh_token": new["refresh_token"]})
    assert r3.status_code == 401


def test_user_cannot_change_own_role(client):
    data = register(client, "role@test.example")
    r = client.patch("/api/v1/auth/me", json={"role": "ADMIN", "full_name": "Still Student"},
                     headers=auth(data["access_token"]))
    assert r.status_code == 200
    assert r.json()["role"] == "STUDENT"


def test_email_verification_and_password_reset(client):
    response = client.post("/api/v1/auth/register", json={
        "email": "verify@test.example", "password": "Password123",
        "full_name": "Verify User", "role": "STUDENT"})
    assert response.status_code == 201
    data = response.json()
    assert "access_token" not in data
    token = data["dev_email_verification_token"]
    blocked = client.post("/api/v1/auth/login", json={
        "email": "verify@test.example", "password": "Password123"})
    assert blocked.status_code == 403
    r = client.post("/api/v1/auth/verify-email", json={"token": token})
    assert r.status_code == 200
    logged_in = login(client, "verify@test.example", "Password123")
    me = client.get("/api/v1/auth/me", headers=auth(logged_in["access_token"])).json()
    assert me["email_verified"] is True

    r = client.post("/api/v1/auth/forgot-password", json={"email": "verify@test.example"})
    reset_token = r.json()["dev_reset_token"]
    r = client.post("/api/v1/auth/reset-password",
                    json={"token": reset_token, "new_password": "NewPassword456"})
    assert r.status_code == 200
    login(client, "verify@test.example", "NewPassword456")


def test_rbac_student_cannot_use_admin_or_teacher(client):
    data = register(client, "rbac@test.example")
    assert client.get("/api/v1/admin/stats", headers=auth(data["access_token"])).status_code == 403
    assert client.get("/api/v1/teachers/me", headers=auth(data["access_token"])).status_code == 403
    client.cookies.clear()  # drop login cookies set by earlier calls
    assert client.get("/api/v1/auth/me").status_code == 401


def test_suspended_user_blocked(client):
    data = register(client, "suspendme@test.example")
    admin = login(client, "admin@test.example", "AdminPass123")
    r = client.post(f"/api/v1/admin/users/{data['user']['id']}/status",
                    json={"decision": "suspend"}, headers=auth(admin["access_token"]))
    assert r.status_code == 200
    assert client.get("/api/v1/auth/me", headers=auth(data["access_token"])).status_code == 403
    r = client.post("/api/v1/auth/login",
                    json={"email": "suspendme@test.example", "password": "Password123"})
    assert r.status_code == 403
