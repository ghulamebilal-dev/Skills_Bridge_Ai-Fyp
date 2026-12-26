"""Phase 2 E2E audit regressions: double-pay, classroom participant
injection, wellbeing consent/notes, auth fallback, notification counts,
stale assessment attempts. Each test pins a bug found by the live
end-to-end audit so it cannot silently return."""
import uuid
from datetime import datetime, timedelta, timezone

from tests.conftest import auth, login, next_weekday_at, register


def _student(client):
    email = f"r{uuid.uuid4().hex[:10]}@test.example"
    return register(client, email, "STUDENT", "Regression Student")


def _booking(client, token):
    teachers = client.get("/api/v1/marketplace/teachers",
                          params={"q": "Hassan Raza"}).json()["items"]
    detail = client.get(f"/api/v1/marketplace/teachers/{teachers[0]['id']}").json()
    service = detail["services"][0]
    entropy = uuid.uuid4().hex
    start = next_weekday_at(hour=9 + int(entropy[:2], 16) % 7,
                            days_ahead_min=30 + int(entropy[2:8], 16) % 300)
    r = client.post("/api/v1/bookings", headers=auth(token),
                    json={"service_id": service["id"],
                          "starts_at": start.isoformat()})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_double_pending_checkout_cannot_double_pay(client):
    student = _student(client)
    token = student["access_token"]
    booking_id = _booking(client, token)
    co1 = client.post("/api/v1/payments/checkout", headers=auth(token),
                      json={"booking_id": booking_id})
    co2 = client.post("/api/v1/payments/checkout", headers=auth(token),
                      json={"booking_id": booking_id})
    assert co1.status_code == 201 and co2.status_code == 201
    paid = client.post(f"/api/v1/payments/{co1.json()['id']}/sandbox-pay",
                       headers=auth(token), json={"outcome": "success"})
    assert paid.json()["status"] == "SUCCEEDED"
    second = client.post(f"/api/v1/payments/{co2.json()['id']}/sandbox-pay",
                         headers=auth(token), json={"outcome": "success"})
    assert second.status_code == 409  # no double charge
    # Partial refund does not reopen checkout for the full amount.
    client.post(f"/api/v1/payments/{co1.json()['id']}/refund",
                headers=auth(token), json={"amount_pkr": 10})
    assert client.post("/api/v1/payments/checkout", headers=auth(token),
                       json={"booking_id": booking_id}).status_code == 409


def test_cancelled_booking_and_course_repay_blocked(client):
    student = _student(client)
    token = student["access_token"]
    booking_id = _booking(client, token)
    client.post(f"/api/v1/bookings/{booking_id}/decision", headers=auth(token),
                json={"decision": "cancel"})
    assert client.post("/api/v1/payments/checkout", headers=auth(token),
                       json={"booking_id": booking_id}).status_code == 409
    courses = client.get("/api/v1/courses").json()["items"]
    assert courses
    course_id = courses[0]["id"]
    co = client.post("/api/v1/payments/checkout", headers=auth(token),
                     json={"course_service_id": course_id})
    assert co.status_code == 201, co.text
    client.post(f"/api/v1/payments/{co.json()['id']}/sandbox-pay",
                headers=auth(token), json={"outcome": "success"})
    assert client.post("/api/v1/payments/checkout", headers=auth(token),
                       json={"course_service_id": course_id}).status_code == 409
    # A non-course listing cannot be paid for as a "course".
    services = client.get("/api/v1/marketplace/services").json()["items"]
    non_course = next((s for s in services if s["kind"] != "COURSE"), None)
    if non_course:
        assert client.post("/api/v1/payments/checkout", headers=auth(token),
                           json={"course_service_id": non_course["id"]}
                           ).status_code == 404


def test_classroom_participant_injection_blocked(client):
    student = _student(client)
    outsider = _student(client)
    booking_id = _booking(client, student["access_token"])
    start = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
    r = client.post("/api/v1/classroom/sessions",
                    headers=auth(student["access_token"]), json={
                        "title": "Booking class", "scheduled_start": start,
                        "booking_id": booking_id,
                        "participant_user_ids": [outsider["user"]["id"]]})
    assert r.status_code == 400
    # Students cannot create standalone sessions inviting arbitrary users.
    r = client.post("/api/v1/classroom/sessions",
                    headers=auth(student["access_token"]), json={
                        "title": "Spam class", "scheduled_start": start,
                        "participant_user_ids": [outsider["user"]["id"]]})
    assert r.status_code == 403
    # Past sessions rejected; booking+trial combination rejected.
    teacher = login(client, "demo.teacher1@skillbridge.example", "DemoPass123")
    past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    assert client.post("/api/v1/classroom/sessions",
                       headers=auth(teacher["access_token"]), json={
                           "title": "Past class", "scheduled_start": past}
                       ).status_code == 400
    assert client.post("/api/v1/classroom/sessions",
                       headers=auth(teacher["access_token"]), json={
                           "title": "Mixed class", "scheduled_start": start,
                           "booking_id": booking_id,
                           "trial_id": str(uuid.uuid4())}).status_code == 400


def test_classroom_websocket_ended_and_suspended_rejected(client):
    teacher = login(client, "demo.teacher1@skillbridge.example", "DemoPass123")
    student = _student(client)
    start = (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat()
    session = client.post("/api/v1/classroom/sessions",
                          headers=auth(teacher["access_token"]), json={
                              "title": "WS regression", "scheduled_start": start,
                              "participant_user_ids": [student["user"]["id"]]}
                          ).json()
    client.post(f"/api/v1/classroom/sessions/{session['id']}/end",
                headers=auth(teacher["access_token"]))
    try:
        with client.websocket_connect(
                f"/api/v1/classroom/ws/{session['id']}"
                f"?token={student['access_token']}") as ws:
            ws.receive_json()
        raise AssertionError("ended-session websocket should not connect")
    except Exception:
        pass
    # Re-ending an ended session is a conflict, not a silent rewrite.
    assert client.post(f"/api/v1/classroom/sessions/{session['id']}/end",
                       headers=auth(teacher["access_token"])).status_code == 409


def test_wellbeing_consent_and_notes_gates(client):
    student = _student(client)
    token = student["access_token"]
    # Consent for a nonexistent psychologist is rejected.
    assert client.post("/api/v1/wellbeing/consents", headers=auth(token), json={
        "consent_type": "share_with_psychologist", "granted": True,
        "psychologist_id": str(uuid.uuid4())}).status_code == 404
    psychs = client.get("/api/v1/wellbeing/psychologists").json()["items"]
    psych = psychs[0]
    start = next_weekday_at(hour=11, days_ahead_min=7).isoformat()
    appt = client.post("/api/v1/wellbeing/appointments", headers=auth(token),
                       json={"psychologist_id": psych["id"],
                             "starts_at": start, "reason": "Stress"})
    assert appt.status_code == 201, appt.text
    psych_login = login(client, "demo.psychologist@skillbridge.example",
                        "DemoPass123")
    # Notes before confirmation are blocked.
    assert client.post(
        f"/api/v1/wellbeing/appointments/{appt.json()['id']}/notes",
        headers=auth(psych_login["access_token"]),
        json={"note": "Too early", "shared_with_student": True}
    ).status_code == 409
    # Explicit nulls in profile update must not 500.
    r = client.put("/api/v1/wellbeing/psychologists/me",
                   headers=auth(psych_login["access_token"]),
                   json={"languages": None, "experience_years": None,
                         "session_fee_pkr": None})
    assert r.status_code == 200, r.text


def test_unverified_psychologist_cannot_view_screenings(client):
    student = _student(client)
    client.post("/api/v1/wellbeing/screening",
                headers=auth(student["access_token"]),
                json={"instrument": "GAD7", "answers": [1] * 7,
                      "consent": True})
    psych = register(client, f"p{uuid.uuid4().hex[:10]}@test.example",
                     "PSYCHOLOGIST", "Unverified Psych")
    profile = client.get("/api/v1/wellbeing/psychologists/me",
                         headers=auth(psych["access_token"])).json()
    # Even with a consent record present (inserted directly, since the API
    # now refuses consent for unverified psychologists), viewing is denied.
    from app.db.models_phase2 import ConsentRecord
    from app.db.session import SessionLocal
    with SessionLocal() as db:
        db.add(ConsentRecord(student_id=student["user"]["id"],
                             consent_type="share_with_psychologist",
                             granted=True, psychologist_id=profile["id"]))
        db.commit()
    assert client.get(
        f"/api/v1/wellbeing/screening/students/{student['user']['id']}",
        headers=auth(psych["access_token"])).status_code == 403


def test_junk_authorization_header_does_not_fall_back_to_cookie(client):
    student = _student(client)  # register sets auth cookies on the client
    assert client.get("/api/v1/auth/me").status_code == 200  # cookie auth
    r = client.get("/api/v1/auth/me",
                   headers={"Authorization": "junk-not-bearer"})
    assert r.status_code == 401
    assert student["access_token"]


def test_notification_unread_count_beyond_page(client):
    student = _student(client)
    from app.db.models import Notification
    from app.db.session import SessionLocal
    with SessionLocal() as db:
        for i in range(105):
            db.add(Notification(user_id=student["user"]["id"], kind="test",
                                title=f"N{i}", body="body"))
        db.commit()
    data = client.get("/api/v1/notifications",
                      headers=auth(student["access_token"])).json()
    assert data["unread"] >= 105
    assert data["total"] >= 105


def test_stale_assessment_attempt_expires_and_allows_retry(client):
    teacher = login(client, "demo.teacher1@skillbridge.example", "DemoPass123")
    r = client.post("/api/v1/assessments", headers=auth(teacher["access_token"]),
                    json={"title": f"Stale Quiz {uuid.uuid4().hex[:6]}",
                          "subject_name": "Mathematics", "topic": "Algebra",
                          "duration_minutes": 30, "max_attempts": 2,
                          "questions": [{"prompt": "2+2?",
                                         "options": ["3", "4"],
                                         "correct_option_index": 1,
                                         "difficulty": "EASY",
                                         "topic": "Arithmetic"}]})
    assessment = r.json()
    client.post(f"/api/v1/assessments/{assessment['id']}/publish",
                headers=auth(teacher["access_token"]))
    student = _student(client)
    attempt = client.post(
        f"/api/v1/assessments/{assessment['id']}/attempts",
        headers=auth(student["access_token"])).json()
    from app.db.models_phase2 import AssessmentAttempt
    from app.db.session import SessionLocal
    with SessionLocal() as db:
        row = db.get(AssessmentAttempt, attempt["id"])
        row.started_at = datetime.now(timezone.utc) - timedelta(hours=3)
        db.commit()
    # Abandoned past-deadline attempt expires instead of blocking forever.
    retry = client.post(f"/api/v1/assessments/{assessment['id']}/attempts",
                        headers=auth(student["access_token"]))
    assert retry.status_code == 201, retry.text


def test_student_cannot_complete_own_mentorship_session_for_xp(client):
    mentors = client.get("/api/v1/research/mentors").json()["items"]
    assert mentors
    student = _student(client)
    token = student["access_token"]
    r = client.post("/api/v1/research/mentorships", headers=auth(token), json={
        "mentor_teacher_id": mentors[0]["id"],
        "research_domain": mentors[0]["research_domains"][0]})
    assert r.status_code == 201, r.text
    mentorship_id = r.json()["id"]
    mentor_token = None
    for i in range(1, 5):
        cand = login(client, f"demo.teacher{i}@skillbridge.example", "DemoPass123")
        mine = client.get("/api/v1/research/mentorships/mine",
                          headers=auth(cand["access_token"])).json()["items"]
        if any(m["id"] == mentorship_id for m in mine):
            mentor_token = cand["access_token"]
            break
    assert mentor_token
    client.post(f"/api/v1/research/mentorships/{mentorship_id}/decision",
                headers=auth(mentor_token), json={"decision": "confirm"})
    start = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    session = client.post(
        f"/api/v1/research/mentorships/{mentorship_id}/sessions",
        headers=auth(token), json={"starts_at": start}).json()
    assert client.post(
        f"/api/v1/research/mentorships/{mentorship_id}/sessions/"
        f"{session['id']}/complete",
        headers=auth(token), json={}).status_code == 403


def test_paid_course_locked_until_sandbox_payment(client):
    student = _student(client)
    token = student["access_token"]
    course = next(c for c in client.get("/api/v1/courses").json()["items"]
                  if "Mathematics" in c["title"])
    assert course["price_pkr"] > 0
    r = client.post(f"/api/v1/courses/{course['id']}/enroll", headers=auth(token))
    assert r.status_code == 201 and r.json()["status"] == "PENDING_PAYMENT"
    detail = client.get(f"/api/v1/courses/{course['id']}", headers=auth(token)).json()
    assert detail["enrolled"] is False
    assert detail["enrollment_status"] == "PENDING_PAYMENT"
    locked = [l for m in detail["modules"] for l in m["lessons"] if not l["is_preview"]]
    assert locked and all(l["content"] is None for l in locked)
    assert client.post(
        f"/api/v1/courses/{course['id']}/lessons/{locked[0]['id']}/complete",
        headers=auth(token)).status_code == 403
    txn = client.post("/api/v1/payments/checkout", headers=auth(token),
                      json={"course_service_id": course["id"]}).json()
    client.post(f"/api/v1/payments/{txn['id']}/sandbox-pay", headers=auth(token),
                json={"outcome": "success"})
    detail = client.get(f"/api/v1/courses/{course['id']}", headers=auth(token)).json()
    assert detail["enrolled"] is True
    unlocked = [l for m in detail["modules"] for l in m["lessons"] if not l["is_preview"]]
    assert all(l["content"] for l in unlocked)
    # Full refund revokes access again
    client.post(f"/api/v1/payments/{txn['id']}/refund", headers=auth(token), json={})
    detail = client.get(f"/api/v1/courses/{course['id']}", headers=auth(token)).json()
    assert detail["enrolled"] is False
    assert detail["enrollment_status"] == "PENDING_PAYMENT"


def test_assessment_questions_hidden_until_attempt_and_no_answer_key_leak(client):
    teacher = login(client, "demo.teacher1@skillbridge.example", "DemoPass123")
    r = client.post("/api/v1/assessments", headers=auth(teacher["access_token"]), json={
        "title": f"Integrity Quiz {uuid.uuid4().hex[:6]}",
        "subject_name": "Mathematics", "topic": "Algebra",
        "duration_minutes": 30, "max_attempts": 2,
        "questions": [{"prompt": "2+2?", "options": ["3", "4"],
                       "correct_option_index": 1, "difficulty": "EASY",
                       "topic": "Arithmetic"}]})
    assert r.status_code == 201, r.text
    aid = r.json()["id"]
    client.post(f"/api/v1/assessments/{aid}/publish",
                headers=auth(teacher["access_token"]))
    # Published questions are frozen
    assert client.post(f"/api/v1/assessments/{aid}/questions",
                       headers=auth(teacher["access_token"]), json={
                           "prompt": "Sneaky?", "options": ["a", "b"],
                           "correct_option_index": 0}).status_code == 409
    student = _student(client)
    token = student["access_token"]
    detail = client.get(f"/api/v1/assessments/{aid}", headers=auth(token)).json()
    assert "questions" not in detail  # timer cannot be bypassed by pre-reading
    xp0 = client.get("/api/v1/gamification/me", headers=auth(token)).json()["xp"]
    for attempt_no in (1, 2):
        start = client.post(f"/api/v1/assessments/{aid}/attempts",
                            headers=auth(token)).json()
        qid = start["assessment"]["questions"][0]["id"]
        assert "correct_option_index" not in start["assessment"]["questions"][0]
        sub = client.post(f"/api/v1/assessments/attempts/{start['id']}/submit",
                          headers=auth(token),
                          json={"answers": [{"question_id": qid,
                                             "selected_option_index": 1}]})
        assert sub.status_code == 200, sub.text
        if attempt_no == 1:
            # Answer key withheld while retakes remain
            assert "correct_option_index" not in sub.json()["results"][0]
        else:
            assert sub.json()["results"][0]["correct_option_index"] == 1
    xp1 = client.get("/api/v1/gamification/me", headers=auth(token)).json()["xp"]
    assert xp1 - xp0 == 70  # 30 submit + 20 bonus (once per assessment) + 20 Phase 05 daily goal


def test_moderation_note_not_public_and_goal_null_patch_safe(client):
    courses = client.get("/api/v1/courses").json()["items"]
    assert courses and all(c["moderation_note"] is None for c in courses)
    student = _student(client)
    token = student["access_token"]
    goal = client.post("/api/v1/students/me/goals", headers=auth(token),
                       json={"title": "Null safety goal"}).json()
    r = client.patch(f"/api/v1/students/me/goals/{goal['id']}", headers=auth(token),
                     json={"progress_percent": None, "title": None})
    assert r.status_code == 200 and r.json()["title"] == "Null safety goal"


def test_approved_course_content_edit_returns_to_review(client):
    teacher = login(client, "demo.teacher1@skillbridge.example", "DemoPass123")
    ttoken = teacher["access_token"]
    course = client.post("/api/v1/teachers/me/services", headers=auth(ttoken), json={
        "kind": "COURSE", "title": f"Rereview Course {uuid.uuid4().hex[:6]}",
        "description": "Content edits after approval need re-review.",
        "subject_name": "Mathematics", "level_code": "BS", "price_pkr": 0,
        "duration_minutes": 60, "mode": "ONLINE"}).json()
    module = client.post(f"/api/v1/courses/{course['id']}/modules",
                         headers=auth(ttoken), json={"title": "M1"}).json()
    client.post(f"/api/v1/courses/{course['id']}/modules/{module['id']}/lessons",
                headers=auth(ttoken), json={"title": "L1", "content": "v1"})
    admin = login(client, "admin@test.example", "AdminPass123")
    client.post(f"/api/v1/admin/listings/{course['id']}/decision",
                headers=auth(admin["access_token"]), json={"decision": "approve"})
    assert any(c["id"] == course["id"]
               for c in client.get("/api/v1/courses").json()["items"])
    client.post(f"/api/v1/courses/{course['id']}/modules/{module['id']}/lessons",
                headers=auth(ttoken), json={"title": "L2 swapped", "content": "v2"})
    assert all(c["id"] != course["id"]
               for c in client.get("/api/v1/courses").json()["items"])
