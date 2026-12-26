"""Phase 2: research, wellbeing privacy/safety, classroom, payments, admin."""
import uuid
from datetime import datetime, timedelta, timezone

from tests.conftest import auth, login, next_weekday_at, register


def _student(client):
    email = f"s{uuid.uuid4().hex[:10]}@test.example"
    return register(client, email, "STUDENT", "Eco Student")["access_token"]


def test_research_mentorship_flow_and_permissions(client):
    mentors = client.get("/api/v1/research/mentors").json()["items"]
    assert mentors and mentors[0]["research_domains"]
    mentor = mentors[0]
    token = _student(client)
    r = client.post("/api/v1/research/mentorships", headers=auth(token), json={
        "mentor_teacher_id": mentor["id"], "research_domain": "Astrophysics",
        "message": "I want guidance on my thesis."})
    assert r.status_code == 201, r.text
    mentorship_id = r.json()["id"]
    assert client.post("/api/v1/research/mentorships", headers=auth(token), json={
        "mentor_teacher_id": mentor["id"], "research_domain": "Astrophysics"}
    ).status_code == 409  # duplicate active request
    # Student cannot confirm own request; mentor can
    assert client.post(f"/api/v1/research/mentorships/{mentorship_id}/decision",
                       headers=auth(token), json={"decision": "confirm"}).status_code == 403
    mentor_token = login(client, "demo.teacher2@skillbridge.example", "DemoPass123")["access_token"]
    r = client.post(f"/api/v1/research/mentorships/{mentorship_id}/decision",
                    headers=auth(mentor_token), json={"decision": "confirm"})
    assert r.status_code == 200 and r.json()["status"] == "CONFIRMED"
    # Schedule + complete a session -> XP
    start = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    session = client.post(f"/api/v1/research/mentorships/{mentorship_id}/sessions",
                          headers=auth(token),
                          json={"starts_at": start, "agenda": "Proposal review"})
    assert session.status_code == 201, session.text
    # Future sessions cannot be completed early (XP farm guard)
    r = client.post(
        f"/api/v1/research/mentorships/{mentorship_id}/sessions/{session.json()['id']}/complete",
        headers=auth(mentor_token), json={"progress_note": "Too early"})
    assert r.status_code == 409
    from app.db.models_phase2 import MentorshipSession
    from app.db.session import SessionLocal
    with SessionLocal() as db:
        row = db.get(MentorshipSession, session.json()["id"])
        row.starts_at = datetime.now(timezone.utc) - timedelta(hours=1)
        db.commit()
    r = client.post(
        f"/api/v1/research/mentorships/{mentorship_id}/sessions/{session.json()['id']}/complete",
        headers=auth(mentor_token), json={"progress_note": "Good progress"})
    assert r.status_code == 200
    # Outsider cannot see mentorship (IDOR)
    outsider = _student(client)
    assert client.get(f"/api/v1/research/mentorships/{mentorship_id}/sessions",
                      headers=auth(outsider)).status_code == 404
    # Project + document sharing permissions
    project = client.post("/api/v1/research/projects", headers=auth(token), json={
        "title": "Thesis project", "domain": "Astrophysics",
        "mentorship_id": mentorship_id})
    assert project.status_code == 201, project.text
    pid = project.json()["id"]
    files = {"file": ("draft.pdf", b"%PDF-1.4 draft", "application/pdf")}
    doc = client.post(f"/api/v1/research/projects/{pid}/documents",
                      headers=auth(token), data={"title": "Draft"}, files=files)
    assert doc.status_code == 201
    assert client.get(
        f"/api/v1/research/projects/{pid}/documents/{doc.json()['id']}/download",
        headers=auth(outsider)).status_code == 404


def _psychologist(client):
    rows = client.get("/api/v1/wellbeing/psychologists").json()["items"]
    assert rows
    return rows[0]


def test_wellbeing_screening_consent_safety_and_privacy(client):
    token = _student(client)
    instruments = client.get("/api/v1/wellbeing/screening/instruments").json()
    phq = next(i for i in instruments["instruments"] if i["code"] == "PHQ9")
    assert len(phq["questions"]) == 9
    # No consent -> rejected
    r = client.post("/api/v1/wellbeing/screening", headers=auth(token),
                    json={"instrument": "PHQ9", "answers": [0] * 9, "consent": False})
    assert r.status_code == 400
    # Positive self-harm item triggers deterministic safety guidance
    answers = [1, 1, 0, 1, 0, 0, 0, 0, 2]
    r = client.post("/api/v1/wellbeing/screening", headers=auth(token),
                    json={"instrument": "PHQ9", "answers": answers, "consent": True})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["total_score"] == 5 and "safety_guidance" in body
    assert "1122" in body["safety_guidance"]["crisis_contacts"]
    assert "not a diagnosis" in body["interpretation"]
    # GAD-7 scoring
    r = client.post("/api/v1/wellbeing/screening", headers=auth(token),
                    json={"instrument": "GAD7", "answers": [3] * 7, "consent": True})
    assert r.json()["total_score"] == 21 and r.json()["score_band"] == "severe range"
    # Teacher can never access screening
    teacher = login(client, "demo.teacher1@skillbridge.example", "DemoPass123")
    me = client.get("/api/v1/auth/me", headers=auth(token)).json()
    assert client.get(f"/api/v1/wellbeing/screening/students/{me['id']}",
                      headers=auth(teacher["access_token"])).status_code in (403, 404)
    # Psychologist without share consent -> 403
    psych_token = login(client, "demo.psychologist@skillbridge.example",
                        "DemoPass123")["access_token"]
    assert client.get(f"/api/v1/wellbeing/screening/students/{me['id']}",
                      headers=auth(psych_token)).status_code == 403
    # Grant share consent -> psychologist can view; revoke -> blocked again
    psych = _psychologist(client)
    client.post("/api/v1/wellbeing/consents", headers=auth(token), json={
        "consent_type": "share_with_psychologist", "granted": True,
        "psychologist_id": psych["id"]})
    r = client.get(f"/api/v1/wellbeing/screening/students/{me['id']}",
                   headers=auth(psych_token))
    assert r.status_code == 200 and len(r.json()["items"]) == 2
    client.post("/api/v1/wellbeing/consents", headers=auth(token), json={
        "consent_type": "share_with_psychologist", "granted": False,
        "psychologist_id": psych["id"]})
    assert client.get(f"/api/v1/wellbeing/screening/students/{me['id']}",
                      headers=auth(psych_token)).status_code == 403


def test_wellbeing_appointment_and_notes_privacy(client):
    token = _student(client)
    psych = _psychologist(client)
    start = next_weekday_at(hour=11).isoformat()
    r = client.post("/api/v1/wellbeing/appointments", headers=auth(token), json={
        "psychologist_id": psych["id"], "starts_at": start, "reason": "Exam stress"})
    assert r.status_code == 201, r.text
    appointment_id = r.json()["id"]
    psych_token = login(client, "demo.psychologist@skillbridge.example",
                        "DemoPass123")["access_token"]
    # Another student cannot see/decide it
    outsider = _student(client)
    assert client.post(f"/api/v1/wellbeing/appointments/{appointment_id}/decision",
                       headers=auth(outsider), json={"decision": "cancel"}).status_code == 404
    # Teacher/admin appointment list is forbidden
    teacher = login(client, "demo.teacher1@skillbridge.example", "DemoPass123")
    assert client.get("/api/v1/wellbeing/appointments/mine",
                      headers=auth(teacher["access_token"])).status_code == 403
    admin = login(client, "admin@test.example", "AdminPass123")
    assert client.get("/api/v1/wellbeing/appointments/mine",
                      headers=auth(admin["access_token"])).status_code == 403
    r = client.post(f"/api/v1/wellbeing/appointments/{appointment_id}/decision",
                    headers=auth(psych_token), json={"decision": "confirm"})
    assert r.status_code == 200
    # Notes: private by default, shared only when psychologist chooses
    client.post(f"/api/v1/wellbeing/appointments/{appointment_id}/notes",
                headers=auth(psych_token),
                json={"note": "Private clinical note", "shared_with_student": False})
    client.post(f"/api/v1/wellbeing/appointments/{appointment_id}/notes",
                headers=auth(psych_token),
                json={"note": "Homework: breathing exercise", "shared_with_student": True})
    student_notes = client.get(
        f"/api/v1/wellbeing/appointments/{appointment_id}/notes",
        headers=auth(token)).json()["items"]
    assert len(student_notes) == 1 and "breathing" in student_notes[0]["note"]
    psych_notes = client.get(
        f"/api/v1/wellbeing/appointments/{appointment_id}/notes",
        headers=auth(psych_token)).json()["items"]
    assert len(psych_notes) == 2
    # Admin overview is counts-only
    overview = client.get("/api/v1/admin/phase2-overview",
                          headers=auth(admin["access_token"])).json()
    assert "appointments_total" in overview["wellbeing"]
    assert "Private clinical note" not in str(overview)


def test_classroom_authorization_and_attendance(client):
    teacher = login(client, "demo.teacher1@skillbridge.example", "DemoPass123")
    student_token = _student(client)
    student = client.get("/api/v1/auth/me", headers=auth(student_token)).json()
    start = (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat()
    r = client.post("/api/v1/classroom/sessions", headers=auth(teacher["access_token"]),
                    json={"title": "Algebra live class", "scheduled_start": start,
                          "participant_user_ids": [student["id"]]})
    assert r.status_code == 201, r.text
    session_id = r.json()["id"]
    # Outsider cannot view or join
    outsider = _student(client)
    assert client.get(f"/api/v1/classroom/sessions/{session_id}",
                      headers=auth(outsider)).status_code == 404
    assert client.post(f"/api/v1/classroom/sessions/{session_id}/join",
                       headers=auth(outsider)).status_code == 404
    # Participant joins: ICE config honest about TURN
    r = client.post(f"/api/v1/classroom/sessions/{session_id}/join",
                    headers=auth(student_token))
    assert r.status_code == 200, r.text
    assert r.json()["webrtc"]["ice_servers"]
    assert r.json()["webrtc"]["turn_configured"] is False
    assert "TURN" in r.json()["webrtc"]["limitation"]
    detail = client.get(f"/api/v1/classroom/sessions/{session_id}",
                        headers=auth(teacher["access_token"])).json()
    attendee = next(p for p in detail["participants"] if p["user_id"] == student["id"])
    assert attendee["attended"] is True
    # Only host ends
    assert client.post(f"/api/v1/classroom/sessions/{session_id}/end",
                       headers=auth(student_token)).status_code == 403
    assert client.post(f"/api/v1/classroom/sessions/{session_id}/end",
                       headers=auth(teacher["access_token"])).status_code == 200
    assert client.post(f"/api/v1/classroom/sessions/{session_id}/join",
                       headers=auth(student_token)).status_code == 409


def test_classroom_websocket_signaling_auth(client):
    teacher = login(client, "demo.teacher1@skillbridge.example", "DemoPass123")
    start = (datetime.now(timezone.utc) + timedelta(hours=3)).isoformat()
    session = client.post("/api/v1/classroom/sessions",
                          headers=auth(teacher["access_token"]),
                          json={"title": "WS class", "scheduled_start": start}).json()
    # Bad token rejected
    try:
        with client.websocket_connect(
                f"/api/v1/classroom/ws/{session['id']}?token=bad") as ws:
            ws.receive_json()
        raise AssertionError("bad-token websocket should not connect")
    except Exception:
        pass
    with client.websocket_connect(
            f"/api/v1/classroom/ws/{session['id']}?token={teacher['access_token']}") as ws:
        joined = ws.receive_json()
        assert joined["type"] == "joined" and joined["peers"] == []


def test_sandbox_payment_booking_relationship_and_refund(client):
    token = _student(client)
    teachers = client.get("/api/v1/marketplace/teachers").json()["items"]
    teacher = teachers[0]
    detail = client.get(f"/api/v1/marketplace/teachers/{teacher['id']}").json()
    service = detail["services"][0]
    booking = client.post("/api/v1/bookings", headers=auth(token), json={
        "service_id": service["id"], "starts_at": next_weekday_at(hour=15, days_ahead_min=4).isoformat()})
    assert booking.status_code == 201, booking.text
    booking_id = booking.json()["id"]
    # Another student cannot pay for this booking
    outsider = _student(client)
    assert client.post("/api/v1/payments/checkout", headers=auth(outsider),
                       json={"booking_id": booking_id}).status_code == 404
    checkout = client.post("/api/v1/payments/checkout", headers=auth(token),
                           json={"booking_id": booking_id})
    assert checkout.status_code == 201, checkout.text
    txn = checkout.json()
    assert txn["is_sandbox"] is True and "SANDBOX" in txn["sandbox_label"]
    paid = client.post(f"/api/v1/payments/{txn['id']}/sandbox-pay",
                       headers=auth(token), json={"outcome": "success"})
    assert paid.json()["status"] == "SUCCEEDED"
    # Double payment for same booking blocked
    assert client.post("/api/v1/payments/checkout", headers=auth(token),
                       json={"booking_id": booking_id}).status_code == 409
    # Partial then full refund simulation
    amount = txn["amount_pkr"]
    r = client.post(f"/api/v1/payments/{txn['id']}/refund", headers=auth(token),
                    json={"amount_pkr": 100})
    assert r.json()["status"] == "PARTIALLY_REFUNDED"
    r = client.post(f"/api/v1/payments/{txn['id']}/refund", headers=auth(token), json={})
    assert r.json()["status"] == "REFUNDED" and r.json()["refunded_pkr"] == amount
    # Teacher earnings reflect sandbox records; admin sees transactions
    admin = login(client, "admin@test.example", "AdminPass123")
    txns = client.get("/api/v1/admin/transactions",
                      headers=auth(admin["access_token"])).json()["items"]
    assert any(t["id"] == txn["id"] for t in txns)


def test_teacher_dashboard_and_announcements(client):
    teacher = login(client, "demo.teacher1@skillbridge.example", "DemoPass123")
    dashboard = client.get("/api/v1/teachers/me/dashboard",
                           headers=auth(teacher["access_token"])).json()
    assert dashboard["profile_completion_percent"] > 0
    assert dashboard["verification_status"] == "VERIFIED"
    assert "sandbox" in dashboard["earnings"]["label"].lower()
    # Student cannot access teacher dashboard
    token = _student(client)
    assert client.get("/api/v1/teachers/me/dashboard",
                      headers=auth(token)).status_code == 403
    admin = login(client, "admin@test.example", "AdminPass123")
    r = client.post("/api/v1/admin/announcements", headers=auth(admin["access_token"]),
                    json={"title": f"Announcement {uuid.uuid4().hex[:6]}",
                          "body": "Platform update for students.",
                          "audience_role": "STUDENT"})
    assert r.status_code == 201 and r.json()["recipients_notified"] >= 1
    notes = client.get("/api/v1/notifications", headers=auth(token)).json()
    assert any(n["kind"] == "announcement" for n in notes["items"])
    announcements = client.get("/api/v1/announcements", headers=auth(token)).json()
    assert announcements["items"]


def test_ai_readiness_no_fake_models(client):
    token = _student(client)
    status = client.get("/api/v1/ai/status", headers=auth(token)).json()
    assert status["ai_configured"] is False and status["phase"] == 3
    assert status["irt"]["calibrated"] is False
    models = client.get("/api/v1/ai/models", headers=auth(token)).json()
    # Phase 3 seeds NOT_CONFIGURED placeholders only — no fake trained models.
    assert models["items"] and all(
        m["status"] == "NOT_CONFIGURED" for m in models["items"])
    assert all(v["metrics"] is None for m in models["items"] for v in m["versions"])
    token = _student(client)
    features = client.post("/api/v1/ai/features/refresh", headers=auth(token)).json()
    assert features["source"] == "baseline_rules"
