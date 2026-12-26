import os
import tempfile
from datetime import datetime, timedelta, timezone

# Must be set before app imports (settings are cached).
# Never send test-triggered exceptions/logs to the real Sentry project.
os.environ["SENTRY_DSN"] = ""
_tmp = tempfile.mkdtemp(prefix="skillbridge-test-")
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_tmp}/test.db")
os.environ.setdefault("STORAGE_DIR", f"{_tmp}/storage")
os.environ.setdefault("EXPOSE_DEV_TOKENS", "true")
os.environ.setdefault("JWT_SECRET", "test-secret-not-for-production-0123456789")
os.environ.setdefault("ADMIN_EMAIL", "admin@test.example")
os.environ.setdefault("ADMIN_PASSWORD", "AdminPass123")

import pytest
from fastapi.testclient import TestClient

from app.db.session import Base, SessionLocal, engine
from app.main import app
from app.seed import seed, seed_phase04, seed_phase2, seed_phase3


@pytest.fixture(scope="session", autouse=True)
def database():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed(db)
        seed_phase2(db)
        seed_phase3(db)
        seed_phase04(db)
    yield


@pytest.fixture()
def client():
    return TestClient(app)


@pytest.fixture(autouse=True)
def clear_in_memory_rate_limit_buckets():
    from app.core.phase2 import _hits
    _hits.clear()
    yield
    _hits.clear()


def register(client, email, role="STUDENT", name="Test User", password="Password123"):
    r = client.post("/api/v1/auth/register", json={
        "email": email, "password": password, "full_name": name, "role": role})
    assert r.status_code == 201, r.text
    data = r.json()
    token = data.get("dev_email_verification_token")
    assert token, "Test registration must expose its dev verification token"
    verified = client.post("/api/v1/auth/verify-email", json={"token": token})
    assert verified.status_code == 200, verified.text
    logged_in = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert logged_in.status_code == 200, logged_in.text
    session = logged_in.json()
    if session.get("requires_2fa"):
        two_factor = client.post("/api/v1/auth/2fa/verify", json={
            "code": session["dev_2fa_code"], "challenge_token": session["challenge_token"]})
        assert two_factor.status_code == 200, two_factor.text
        session = two_factor.json()
    data.update(session)
    return data


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def login(client, email, password="DemoPass123"):
    r = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    data=r.json()
    if data.get("requires_2fa"):
        r2=client.post("/api/v1/auth/2fa/verify",json={"code":data["dev_2fa_code"],"challenge_token":data["challenge_token"]})
        assert r2.status_code==200, r2.text
        return r2.json()
    return data


def next_weekday_at(hour=10, minute=0, days_ahead_min=1):
    """Next Mon-Fri 10:00 Asia/Karachi (UTC+5) as an aware UTC datetime."""
    from zoneinfo import ZoneInfo
    tz = ZoneInfo("Asia/Karachi")
    candidate = (datetime.now(tz) + timedelta(days=days_ahead_min)).replace(
        hour=hour, minute=minute, second=0, microsecond=0)
    while candidate.weekday() >= 5:
        candidate += timedelta(days=1)
    return candidate.astimezone(timezone.utc)
