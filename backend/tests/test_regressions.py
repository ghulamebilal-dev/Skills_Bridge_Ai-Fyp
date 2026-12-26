"""Regression tests for bugs found in the 2026-12-12 end-to-end workflow pass."""
import io

from tests.conftest import auth, login, next_weekday_at, register

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def _admin(client):
    return auth(login(client, "admin@test.example", "AdminPass123")["access_token"])


def test_duplicate_subjects_skills_levels_do_not_500(client):
    teacher = register(client, "dup.subjects@test.example", role="TEACHER", name="Dup Subjects")
    r = client.put("/api/v1/teachers/me", headers=auth(teacher["access_token"]), json={
        "bio": "Bio", "qualifications": "BS",
        "subject_names": ["Chemistry", "chemistry", " Chemistry "],
        "skill_names": ["IELTS", "IELTS"], "level_codes": ["BS", "BS"]})
    assert r.status_code == 200, r.text
    assert r.json()["subjects"] == ["Chemistry"]
    assert r.json()["levels"] == ["BS"]


def test_bogus_level_and_timezone_rejected(client):
    teacher = register(client, "bogus.level@test.example", role="TEACHER", name="Bogus Level")
    th = auth(teacher["access_token"])
    r = client.post("/api/v1/teachers/me/services", headers=th, json={
        "kind": "SERVICE", "title": "Some listing", "description": "0123456789x",
        "level_code": "BOGUS", "price_pkr": 100, "duration_minutes": 60})
    assert r.status_code == 400
    r = client.post("/api/v1/teachers/me/availability", headers=th, json={
        "weekday": 0, "start_time": "09:00", "end_time": "17:00", "timezone": "Not/AZone"})
    assert r.status_code == 400
    r = client.get("/api/v1/marketplace/services", params={"kind": "BOGUS"})
    assert r.status_code == 400


def test_suspended_teacher_cannot_resubmit_and_stays_in_admin_queue(client):
    teacher = register(client, "susp.teacher@test.example", role="TEACHER", name="Susp Teacher")
    th = auth(teacher["access_token"])
    client.put("/api/v1/teachers/me", headers=th, json={"bio": "Bio", "qualifications": "BS"})
    client.post("/api/v1/teachers/me/credentials?title=Degree", headers=th,
                files={"file": ("d.png", io.BytesIO(PNG), "image/png")})
    assert client.post("/api/v1/teachers/me/submit-for-verification", headers=th).status_code == 200
    profile_id = client.get("/api/v1/teachers/me", headers=th).json()["id"]
    ah = _admin(client)
    r = client.post(f"/api/v1/admin/teachers/{profile_id}/verification", headers=ah,
                    json={"decision": "suspend"})
    assert r.json()["verification_status"] == "SUSPENDED"
    # Self-resubmission must not lift an admin suspension.
    r = client.post("/api/v1/teachers/me/submit-for-verification", headers=th)
    assert r.status_code == 403
    assert client.get("/api/v1/teachers/me", headers=th).json()["verification_status"] == "SUSPENDED"
    # Admin can still see (and reinstate) them in the queue.
    queue = client.get("/api/v1/admin/verification-queue", headers=ah).json()["items"]
    assert any(t["id"] == profile_id for t in queue)


def test_suspended_account_verified_teacher_hidden_everywhere(client):
    ah = _admin(client)
    teachers = client.get("/api/v1/marketplace/teachers",
                          params={"q": "Hassan Raza"}).json()["items"]
    target = next(t for t in teachers if "Hassan Raza" in t["full_name"])
    client.post(f"/api/v1/admin/users/{target['user_id']}/status", headers=ah,
                json={"decision": "suspend"})
    try:
        assert client.get(f"/api/v1/marketplace/teachers/{target['id']}").status_code == 404
        services = client.get("/api/v1/marketplace/services",
                              params={"q": "Python programming"}).json()["items"]
        assert all(s["teacher_id"] != target["id"] for s in services)
        student = register(client, "susp.check@test.example")
        r = client.post("/api/v1/bookings/trials", headers=auth(student["access_token"]), json={
            "teacher_id": target["id"], "starts_at": next_weekday_at(11, days_ahead_min=2).isoformat()})
        assert r.status_code == 404
    finally:
        client.post(f"/api/v1/admin/users/{target['user_id']}/status", headers=ah,
                    json={"decision": "activate"})
    assert client.get(f"/api/v1/marketplace/teachers/{target['id']}").status_code == 200


def test_review_preserves_rating_aggregate(client):
    teachers = client.get("/api/v1/marketplace/teachers",
                          params={"q": "Ayesha Khan"}).json()["items"]
    teacher = next(t for t in teachers if "Ayesha Khan" in t["full_name"])
    before_avg, before_count = teacher["rating_avg"], teacher["rating_count"]
    detail = client.get(f"/api/v1/marketplace/teachers/{teacher['id']}").json()
    service = next(s for s in detail["services"] if s["kind"] == "SERVICE")
    student = register(client, "rating.check@test.example")
    start = next_weekday_at(16, days_ahead_min=3)
    r = client.post("/api/v1/bookings", headers=auth(student["access_token"]), json={
        "service_id": service["id"], "starts_at": start.isoformat()})
    assert r.status_code == 201, r.text
    booking_id = r.json()["id"]
    th = auth(login(client, "demo.teacher1@skillbridge.example")["access_token"])
    client.post(f"/api/v1/bookings/{booking_id}/decision", headers=th, json={"decision": "confirm"})
    client.post(f"/api/v1/bookings/{booking_id}/decision", headers=th, json={"decision": "complete"})
    r = client.post(f"/api/v1/bookings/{booking_id}/review",
                    headers=auth(student["access_token"]), json={"rating": 5})
    assert r.status_code == 201, r.text
    after = client.get(f"/api/v1/marketplace/teachers/{teacher['id']}").json()
    assert after["rating_count"] == before_count + 1
    assert after["rating_avg"] >= min(before_avg, 4.8)


def test_admin_pagination_validation_and_reset_password_strength(client):
    ah = _admin(client)
    assert client.get("/api/v1/admin/users", headers=ah,
                      params={"page": 0}).status_code == 422
    assert client.get("/api/v1/admin/audit-logs", headers=ah,
                      params={"page_size": -1}).status_code == 422
    register(client, "reset.strength@test.example")
    r = client.post("/api/v1/auth/forgot-password", json={"email": "reset.strength@test.example"})
    r = client.post("/api/v1/auth/reset-password", json={
        "token": r.json()["dev_reset_token"], "new_password": "onlyletters"})
    assert r.status_code == 422
