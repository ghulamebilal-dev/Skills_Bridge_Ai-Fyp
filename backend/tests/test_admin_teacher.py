import io

from tests.conftest import auth, login, register

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def _admin(client):
    return login(client, "admin@test.example", "AdminPass123")


def test_teacher_verification_and_listing_moderation_flow(client):
    teacher = register(client, "new.teacher@test.example", role="TEACHER", name="New Teacher")
    th = auth(teacher["access_token"])
    r = client.put("/api/v1/teachers/me", headers=th, json={
        "headline": "Chemistry tutor", "bio": "I teach chemistry.",
        "qualifications": "MPhil Chemistry", "experience_years": 5,
        "subject_names": ["Chemistry"], "level_codes": ["BS"]})
    assert r.status_code == 200, r.text
    # Credential upload (private)
    r = client.post("/api/v1/teachers/me/credentials?title=MPhil%20degree", headers=th,
                    files={"file": ("degree.png", io.BytesIO(PNG), "image/png")})
    assert r.status_code == 201, r.text
    cred_id = r.json()["id"]
    r = client.post("/api/v1/teachers/me/submit-for-verification", headers=th)
    assert r.status_code == 200 and r.json()["verification_status"] == "UNDER_REVIEW"
    # Not public yet
    items = client.get("/api/v1/marketplace/teachers").json()["items"]
    assert all(t["full_name"] != "New Teacher" for t in items)

    admin = _admin(client); ah = auth(admin["access_token"])
    queue = client.get("/api/v1/admin/verification-queue", headers=ah).json()["items"]
    entry = next(t for t in queue if t["full_name"] == "New Teacher")
    # Credential download is admin-only
    student = register(client, "snoop@test.example")
    assert client.get(f"/api/v1/admin/credentials/{cred_id}/download",
                      headers=auth(student["access_token"])).status_code == 403
    dl = client.get(f"/api/v1/admin/credentials/{cred_id}/download", headers=ah)
    assert dl.status_code == 200 and dl.content == PNG
    r = client.post(f"/api/v1/admin/credentials/{cred_id}/decision", headers=ah,
                    json={"decision": "approve"})
    assert r.status_code == 200
    r = client.post(f"/api/v1/admin/teachers/{entry['id']}/verification", headers=ah,
                    json={"decision": "verify"})
    assert r.status_code == 200
    items = client.get("/api/v1/marketplace/teachers", params={"q": "Chemistry"}).json()["items"]
    assert any(t["full_name"] == "New Teacher" for t in items)

    # Listing starts PENDING_REVIEW, invisible until approved
    r = client.post("/api/v1/teachers/me/services", headers=th, json={
        "kind": "SERVICE", "title": "Organic chemistry session",
        "description": "Deep dive into organic chemistry.", "subject_name": "Chemistry",
        "level_code": "BS", "price_pkr": 2200, "duration_minutes": 60})
    assert r.status_code == 201 and r.json()["status"] == "PENDING_REVIEW"
    service_id = r.json()["id"]
    public = client.get("/api/v1/marketplace/services", params={"q": "Organic"}).json()
    assert public["total"] == 0
    r = client.post(f"/api/v1/admin/listings/{service_id}/decision", headers=ah,
                    json={"decision": "approve"})
    assert r.status_code == 200
    public = client.get("/api/v1/marketplace/services", params={"q": "Organic"}).json()
    assert public["total"] == 1

    # Audit log recorded the admin actions
    logs = client.get("/api/v1/admin/audit-logs", headers=ah).json()["items"]
    actions = {a["action"] for a in logs}
    assert "admin.teacher_verify" in actions and "admin.listing_approve" in actions


def test_upload_validation(client):
    teacher = register(client, "upload.teacher@test.example", role="TEACHER", name="Upload Teacher")
    th = auth(teacher["access_token"])
    r = client.post("/api/v1/teachers/me/credentials?title=Fake", headers=th,
                    files={"file": ("evil.png", io.BytesIO(b"MZ executable"), "image/png")})
    assert r.status_code == 415  # magic-byte mismatch
    r = client.post("/api/v1/teachers/me/credentials?title=Exe", headers=th,
                    files={"file": ("evil.exe", io.BytesIO(b"MZ"), "application/octet-stream")})
    assert r.status_code == 415


def test_admin_stats_and_reports(client):
    admin = _admin(client); ah = auth(admin["access_token"])
    stats = client.get("/api/v1/admin/stats", headers=ah).json()
    assert stats["teachers_verified"] >= 4 and stats["students"] >= 1
    student = register(client, "reporter@test.example")
    teacher = client.get("/api/v1/marketplace/teachers").json()["items"][0]
    r = client.post("/api/v1/reports", headers=auth(student["access_token"]), json={
        "target_type": "teacher", "target_id": teacher["id"], "reason": "Test report reason"})
    assert r.status_code == 201
    reports = client.get("/api/v1/admin/reports", headers=ah).json()["items"]
    assert any(rep["id"] == r.json()["id"] for rep in reports)
    r2 = client.post(f"/api/v1/admin/reports/{r.json()['id']}/decision", headers=ah,
                     json={"decision": "resolve", "note": "Checked"})
    assert r2.status_code == 200


def test_contact_and_notifications(client):
    r = client.post("/api/v1/contact", json={
        "name": "Visitor", "email": "visitor@test.example",
        "subject": "Question", "body": "How do trials work exactly?"})
    assert r.status_code == 201
    student = register(client, "notify@test.example")
    notes = client.get("/api/v1/notifications", headers=auth(student["access_token"]))
    assert notes.status_code == 200 and "unread" in notes.json()


def test_health_and_ai_status(client):
    assert client.get("/api/v1/health").json()["status"] == "ok"
    token = login(client, "demo.student@skillbridge.example")["access_token"]
    ai = client.get("/api/v1/ai/status", headers=auth(token)).json()
    assert ai["ai_configured"] is False  # honest: no fake AI in Phase 1
