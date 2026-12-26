"""Phase 01 exact-UI brief: Researcher/Mentor role, unified admin
verification, email verification / resend, password recovery, RBAC."""
import uuid

from tests.conftest import auth, login, register


def _email(prefix):
    return f"{prefix}-{uuid.uuid4().hex[:8]}@test.example"


def _admin(client):
    return login(client, "admin@test.example", "AdminPass123")["access_token"]


def test_researcher_registration_profile_and_dashboard(client):
    data = register(client, _email("researcher"), role="RESEARCHER",
                    name="Rania Researcher")
    token = data["access_token"]
    me = client.get("/api/v1/auth/me", headers=auth(token)).json()
    assert me["role"] == "RESEARCHER"
    assert me["researcher_profile"]["verification_status"] == "PENDING"

    r = client.put("/api/v1/researcher/me", headers=auth(token), json={
        "headline": "Learning analytics researcher",
        "institution": "Test University",
        "research_interests": ["Adaptive learning", "Mentorship"],
        "experience_years": 6})
    assert r.status_code == 200, r.text
    assert r.json()["research_interests"] == ["Adaptive learning", "Mentorship"]

    dash = client.get("/api/v1/researcher/me/dashboard", headers=auth(token))
    assert dash.status_code == 200, dash.text
    assert dash.json()["counts"] == {"pending": 0, "accepted": 0,
                                     "declined": 0, "mentees": 0}
    assert dash.json()["research_resources"] == []

    # Not publicly listed until an admin verifies the profile.
    listed = client.get("/api/v1/researchers").json()["items"]
    assert all(i["id"] != me["researcher_profile"]["id"] for i in listed)


def test_researcher_wrong_role_and_student_mentorship_flow(client):
    researcher = register(client, _email("mentor"), role="RESEARCHER")
    student = register(client, _email("mentee"), role="STUDENT")
    r_token, s_token = researcher["access_token"], student["access_token"]
    profile_id = client.get("/api/v1/auth/me", headers=auth(r_token)).json(
    )["researcher_profile"]["id"]

    # RBAC: a student cannot use researcher endpoints and vice versa.
    assert client.get("/api/v1/researcher/me/dashboard",
                      headers=auth(s_token)).status_code == 403
    assert client.post(f"/api/v1/researchers/{profile_id}/mentorship-requests",
                       headers=auth(r_token),
                       json={"topic": "Thesis help"}).status_code == 403
    # Unverified researcher cannot receive requests yet.
    assert client.post(f"/api/v1/researchers/{profile_id}/mentorship-requests",
                       headers=auth(s_token),
                       json={"topic": "Thesis help"}).status_code == 404

    # Admin approves -> publicly listed -> student requests -> mentor accepts.
    admin = _admin(client)
    queue = client.get("/api/v1/admin/verification-requests",
                       headers=auth(admin)).json()["items"]
    assert any(i["id"] == profile_id and i["kind"] == "researcher" for i in queue)
    r = client.post(f"/api/v1/admin/verification/researcher/{profile_id}",
                    headers=auth(admin), json={"decision": "verify"})
    assert r.status_code == 200 and r.json()["verification_status"] == "VERIFIED"
    listed = client.get("/api/v1/researchers").json()["items"]
    assert any(i["id"] == profile_id for i in listed)

    req = client.post(f"/api/v1/researchers/{profile_id}/mentorship-requests",
                      headers=auth(s_token),
                      json={"topic": "Final-year project direction",
                            "message": "Please guide my topic selection."})
    assert req.status_code == 201, req.text
    request_id = req.json()["id"]
    # Duplicate pending request is refused.
    assert client.post(f"/api/v1/researchers/{profile_id}/mentorship-requests",
                       headers=auth(s_token),
                       json={"topic": "Again"}).status_code == 409

    dash = client.get("/api/v1/researcher/me/dashboard",
                      headers=auth(r_token)).json()
    assert dash["counts"]["pending"] == 1
    decided = client.post(
        f"/api/v1/researcher/me/mentorship-requests/{request_id}/decision",
        headers=auth(r_token), json={"decision": "accept"})
    assert decided.status_code == 200 and decided.json()["status"] == "ACCEPTED"
    # A decided request cannot be decided again.
    assert client.post(
        f"/api/v1/researcher/me/mentorship-requests/{request_id}/decision",
        headers=auth(r_token), json={"decision": "decline"}).status_code == 409


def test_admin_rejects_teacher_and_psychologist(client):
    admin = _admin(client)
    for role, kind in (("TEACHER", "teacher"), ("PSYCHOLOGIST", "psychologist")):
        data = register(client, _email(kind), role=role)
        me = client.get("/api/v1/auth/me", headers=auth(data["access_token"])).json()
        queue = client.get("/api/v1/admin/verification-requests",
                           headers=auth(admin)).json()["items"]
        mine = [i for i in queue if i["kind"] == kind and i["user_id"] == me["id"]]
        assert mine, f"{kind} missing from verification queue"
        r = client.post(f"/api/v1/admin/verification/{kind}/{mine[0]['id']}",
                        headers=auth(admin),
                        json={"decision": "reject", "note": "Incomplete credentials"})
        assert r.status_code == 200 and r.json()["verification_status"] == "REJECTED"
    # Non-admins cannot decide verification.
    student = register(client, _email("plain"), role="STUDENT")
    assert client.get("/api/v1/admin/verification-requests",
                      headers=auth(student["access_token"])).status_code == 403


def test_admin_cannot_self_register(client):
    r = client.post("/api/v1/auth/register", json={
        "email": _email("wouldbeadmin"), "password": "AdminPass123",
        "full_name": "Would Be Admin", "role": "ADMIN"})
    assert r.status_code == 403


def test_email_verification_and_resend_dev_flow(client):
    email = _email("verify")
    response = client.post("/api/v1/auth/register", json={
        "email": email, "password": "Password123",
        "full_name": "Pending Verify", "role": "STUDENT"})
    assert response.status_code == 201, response.text
    data = response.json()
    assert "access_token" not in data
    assert client.post("/api/v1/auth/login", json={
        "email": email, "password": "Password123"}).status_code == 403
    # No SMTP in tests: delivery status must be honest, dev token exposed.
    assert data["verification_email_sent"] is False
    assert data["dev_email_verification_token"]

    resent = client.post("/api/v1/auth/resend-verification", json={"email": email})
    assert resent.status_code == 200
    assert resent.json()["email_sent"] is False
    assert resent.json()["dev_email_verification_token"]

    verified = client.post("/api/v1/auth/verify-email",
                           json={"token": resent.json()["dev_email_verification_token"]})
    assert verified.status_code == 200
    logged_in = client.post("/api/v1/auth/login", json={
        "email": email, "password": "Password123"})
    assert logged_in.status_code == 200
    me = client.get("/api/v1/auth/me", headers=auth(logged_in.json()["access_token"])).json()
    assert me["email_verified"] is True
    again = client.post("/api/v1/auth/resend-verification", json={"email": email})
    assert again.json()["email_sent"] is False


def test_password_recovery_flow(client):
    email = _email("recover")
    register(client, email, role="STUDENT", password="OldPass123")
    forgot = client.post("/api/v1/auth/forgot-password", json={"email": email})
    assert forgot.status_code == 200
    reset_token = forgot.json()["dev_reset_token"]
    reset = client.post("/api/v1/auth/reset-password",
                        json={"token": reset_token, "new_password": "NewPass456"})
    assert reset.status_code == 200
    assert client.post("/api/v1/auth/login",
                       json={"email": email, "password": "OldPass123"}).status_code == 401
    assert login(client, email, "NewPass456")["access_token"]
    # Reset tokens are single-use.
    assert client.post("/api/v1/auth/reset-password",
                       json={"token": reset_token,
                             "new_password": "Another789"}).status_code == 400


def test_seed_demo_researcher_and_pending_queue(client):
    listed = client.get("/api/v1/researchers").json()["items"]
    assert any(i["full_name"].startswith("Demo Researcher") for i in listed)
    admin = _admin(client)
    queue = client.get("/api/v1/admin/verification-requests",
                       headers=auth(admin)).json()["items"]
    kinds = {(i["kind"], i["email"]) for i in queue
             if i["verification_status"] in ("PENDING", "UNDER_REVIEW")}
    assert ("teacher", "demo.pending.teacher@skillbridge.example") in kinds
    assert ("psychologist", "demo.pending.psychologist@skillbridge.example") in kinds
    assert ("researcher", "demo.pending.researcher@skillbridge.example") in kinds
    stats = client.get("/api/v1/admin/stats", headers=auth(admin)).json()
    assert stats["researchers"] >= 2 and stats["verification_pending"] >= 3
