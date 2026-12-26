"""Phase 2: courses, assessments, adaptive baseline, gamification."""
import uuid
from datetime import datetime, timedelta, timezone

from app.db.session import SessionLocal
from app.seed import seed_all
from tests.conftest import auth, login, register


def _student(client):
    email = f"s{uuid.uuid4().hex[:10]}@test.example"
    return register(client, email, "STUDENT", "Phase2 Student")["access_token"]


def _enroll_and_pay(client, token, course_id):
    """Paid courses unlock only after sandbox checkout succeeds."""
    r = client.post(f"/api/v1/courses/{course_id}/enroll", headers=auth(token))
    assert r.status_code == 201, r.text
    if r.json()["status"] == "PENDING_PAYMENT":
        txn = client.post("/api/v1/payments/checkout", headers=auth(token),
                          json={"course_service_id": course_id})
        assert txn.status_code == 201, txn.text
        paid = client.post(
            f"/api/v1/payments/{txn.json()['id']}/sandbox-pay",
            headers=auth(token), json={"outcome": "success"})
        assert paid.status_code == 200, paid.text
    return r


def _demo_course(client):
    courses = client.get("/api/v1/courses").json()["items"]
    assert courses, "seeded demo courses expected"
    return next(c for c in courses if "Mathematics" in c["title"])


def test_complete_demo_seed_teacher_discovery_and_paid_enrollment(client):
    with SessionLocal() as db:
        seed_all(db)
        seed_all(db)

        marketplace = client.get("/api/v1/marketplace/teachers", params={"q": "Demo"}).json()
        demo_teachers = {teacher["full_name"]: teacher for teacher in marketplace["items"]}
        expected_names = {"Dr. Ayesha Khan (Demo)", "Prof. Bilal Ahmed (Demo)",
                  "Ms. Fatima Noor (Demo)", "Mr. Hassan Raza (Demo)"}
        assert expected_names <= demo_teachers.keys()
        assert all(demo_teachers[name]["rating_count"] == 0 for name in expected_names)

    courses = client.get("/api/v1/courses").json()["items"]
    course = next(c for c in courses if c["title"] == "Matric Mathematics crash course")
    assert course["price_pkr"] == 18000
    student = login(client, "demo.student@skillbridge.example", "DemoPass123")
    headers = auth(student["access_token"])

    enrolled = client.post(f"/api/v1/courses/{course['id']}/enroll", headers=headers)
    assert enrolled.status_code == 201
    assert enrolled.json()["status"] == "PENDING_PAYMENT"

    checkout = client.post("/api/v1/payments/checkout", headers=headers,
                           json={"course_service_id": course["id"]})
    assert checkout.status_code == 201
    assert checkout.json()["is_sandbox"] is True
    paid = client.post(f"/api/v1/payments/{checkout.json()['id']}/sandbox-pay",
                       headers=headers, json={"outcome": "success"})
    assert paid.status_code == 200

    detail = client.get(f"/api/v1/courses/{course['id']}", headers=headers).json()
    assert detail["enrolled"] is True
    assert detail["enrollment_status"] == "ACTIVE"


def test_course_discovery_enroll_progress_and_xp_idempotent(client):
    token = _student(client)
    course = _demo_course(client)
    detail = client.get(f"/api/v1/courses/{course['id']}", headers=auth(token)).json()
    lessons = [l for m in detail["modules"] for l in m["lessons"]]
    assert lessons
    # Non-preview lesson content hidden before enrollment
    locked = [l for l in lessons if not l["is_preview"]]
    assert locked and locked[0]["content"] is None and not locked[0]["accessible"]

    _enroll_and_pay(client, token, course["id"])
    assert client.post(f"/api/v1/courses/{course['id']}/enroll",
                       headers=auth(token)).status_code == 409

    lesson = lessons[0]
    r = client.post(f"/api/v1/courses/{course['id']}/lessons/{lesson['id']}/complete",
                    headers=auth(token))
    assert r.status_code == 200, r.text
    assert r.json()["progress"]["completed_lessons"] == 1
    xp_after_first = client.get("/api/v1/gamification/me", headers=auth(token)).json()["xp"]
    # Completing again must not award XP twice (duplicate reward prevention)
    client.post(f"/api/v1/courses/{course['id']}/lessons/{lesson['id']}/complete",
                headers=auth(token))
    xp_after_second = client.get("/api/v1/gamification/me", headers=auth(token)).json()["xp"]
    assert xp_after_first == xp_after_second
    assert xp_after_first >= 30  # 10 enroll + 20 lesson


def test_lesson_completion_requires_enrollment(client):
    token = _student(client)
    course = _demo_course(client)
    detail = client.get(f"/api/v1/courses/{course['id']}").json()
    lesson = detail["modules"][0]["lessons"][0]
    r = client.post(f"/api/v1/courses/{course['id']}/lessons/{lesson['id']}/complete",
                    headers=auth(token))
    assert r.status_code == 403


def test_teacher_creates_course_content_and_moderation_gate(client):
    teacher = login(client, "demo.teacher1@skillbridge.example", "DemoPass123")
    ttoken = teacher["access_token"]
    r = client.post("/api/v1/teachers/me/services", headers=auth(ttoken), json={
        "kind": "COURSE", "title": f"Test Course {uuid.uuid4().hex[:6]}",
        "description": "A course created in tests for content management.",
        "subject_name": "Mathematics", "level_code": "BS", "price_pkr": 5000,
        "duration_minutes": 60, "mode": "ONLINE"})
    assert r.status_code == 201, r.text
    course = r.json()
    # Not public until admin approves
    public_ids = [c["id"] for c in client.get("/api/v1/courses").json()["items"]]
    assert course["id"] not in public_ids
    module = client.post(f"/api/v1/courses/{course['id']}/modules",
                         headers=auth(ttoken), json={"title": "Module 1"}).json()
    lesson = client.post(
        f"/api/v1/courses/{course['id']}/modules/{module['id']}/lessons",
        headers=auth(ttoken),
        json={"title": "Lesson 1", "content": "Secret content"}).json()
    # Another teacher cannot edit this course (IDOR)
    other = login(client, "demo.teacher3@skillbridge.example", "DemoPass123")
    r = client.post(f"/api/v1/courses/{course['id']}/modules",
                    headers=auth(other["access_token"]), json={"title": "Hijack"})
    assert r.status_code == 403
    # Material upload + access control
    files = {"file": ("notes.pdf", b"%PDF-1.4 test", "application/pdf")}
    r = client.post(f"/api/v1/courses/{course['id']}/lessons/{lesson['id']}/materials",
                    headers=auth(ttoken), data={"title": "Notes"}, files=files)
    assert r.status_code == 201, r.text
    material_id = r.json()["id"]
    student_token = _student(client)
    r = client.get(f"/api/v1/courses/materials/{material_id}/download",
                   headers=auth(student_token))
    assert r.status_code == 403  # not enrolled
    # Admin approves listing -> student can enroll -> material downloadable
    admin = login(client, "admin@test.example", "AdminPass123")
    r = client.post(f"/api/v1/admin/listings/{course['id']}/decision",
                    headers=auth(admin["access_token"]), json={"decision": "approve"})
    assert r.status_code == 200, r.text
    _enroll_and_pay(client, student_token, course["id"])
    r = client.get(f"/api/v1/courses/materials/{material_id}/download",
                   headers=auth(student_token))
    assert r.status_code == 200 and r.content.startswith(b"%PDF")


def _make_assessment(client, max_attempts=1, duration=30):
    teacher = login(client, "demo.teacher1@skillbridge.example", "DemoPass123")
    r = client.post("/api/v1/assessments", headers=auth(teacher["access_token"]), json={
        "title": f"Quiz {uuid.uuid4().hex[:6]}", "subject_name": "Mathematics",
        "topic": "Algebra", "duration_minutes": duration, "max_attempts": max_attempts,
        "questions": [
            {"prompt": "2+2?", "options": ["3", "4"], "correct_option_index": 1,
             "difficulty": "EASY", "topic": "Arithmetic"},
            {"prompt": "3*3?", "options": ["6", "9", "12"], "correct_option_index": 1,
             "difficulty": "MEDIUM", "topic": "Algebra"},
        ]})
    assert r.status_code == 201, r.text
    assessment = r.json()
    client.post(f"/api/v1/assessments/{assessment['id']}/publish",
                headers=auth(teacher["access_token"]))
    return assessment


def test_assessment_flow_scoring_and_answer_hiding(client):
    assessment = _make_assessment(client)
    token = _student(client)
    detail = client.get(f"/api/v1/assessments/{assessment['id']}",
                        headers=auth(token)).json()
    assert "questions" not in detail  # hidden until attempt starts (timer integrity)
    attempt = client.post(f"/api/v1/assessments/{assessment['id']}/attempts",
                          headers=auth(token))
    assert attempt.status_code == 201, attempt.text
    attempt_id = attempt.json()["id"]
    questions = attempt.json()["assessment"]["questions"]
    # Duplicate attempt while one is in progress
    assert client.post(f"/api/v1/assessments/{assessment['id']}/attempts",
                       headers=auth(token)).status_code == 409
    # Incomplete submission rejected
    r = client.post(f"/api/v1/assessments/attempts/{attempt_id}/submit",
                    headers=auth(token),
                    json={"answers": [{"question_id": questions[0]["id"],
                                       "selected_option_index": 1}]})
    assert r.status_code == 400
    # Duplicate question + invalid option rejected
    r = client.post(f"/api/v1/assessments/attempts/{attempt_id}/submit",
                    headers=auth(token), json={"answers": [
                        {"question_id": questions[0]["id"], "selected_option_index": 1},
                        {"question_id": questions[0]["id"], "selected_option_index": 0}]})
    assert r.status_code == 400
    r = client.post(f"/api/v1/assessments/attempts/{attempt_id}/submit",
                    headers=auth(token), json={"answers": [
                        {"question_id": questions[0]["id"], "selected_option_index": 9},
                        {"question_id": questions[1]["id"], "selected_option_index": 1}]})
    assert r.status_code == 400
    # Cross-assessment question rejected
    r = client.post(f"/api/v1/assessments/attempts/{attempt_id}/submit",
                    headers=auth(token), json={"answers": [
                        {"question_id": str(uuid.uuid4()), "selected_option_index": 0},
                        {"question_id": questions[1]["id"], "selected_option_index": 1}]})
    assert r.status_code == 400
    # Valid submission: one right, one wrong = 50%
    r = client.post(f"/api/v1/assessments/attempts/{attempt_id}/submit",
                    headers=auth(token), json={"answers": [
                        {"question_id": questions[0]["id"], "selected_option_index": 1},
                        {"question_id": questions[1]["id"], "selected_option_index": 0}]})
    assert r.status_code == 200, r.text
    assert r.json()["percent"] == 50.0
    # Resubmission + exceeding max attempts blocked
    assert client.post(f"/api/v1/assessments/attempts/{attempt_id}/submit",
                       headers=auth(token), json={"answers": []}).status_code == 409
    assert client.post(f"/api/v1/assessments/{assessment['id']}/attempts",
                       headers=auth(token)).status_code == 409
    # Adaptive profile reflects real responses, labelled baseline
    adaptive = client.get("/api/v1/students/me/adaptive", headers=auth(token)).json()
    assert "baseline" in adaptive["method"]
    assert adaptive["irt"]["theta_estimate"] is None
    assert adaptive["topic_performance"]


def test_assessment_late_submission_rejected(client):
    assessment = _make_assessment(client, duration=1)
    token = _student(client)
    attempt = client.post(f"/api/v1/assessments/{assessment['id']}/attempts",
                          headers=auth(token)).json()
    # Backdate the attempt beyond duration + grace via direct DB access
    from app.db.models_phase2 import AssessmentAttempt
    from app.db.session import SessionLocal
    with SessionLocal() as db:
        row = db.get(AssessmentAttempt, attempt["id"])
        row.started_at = datetime.now(timezone.utc) - timedelta(minutes=10)
        db.commit()
    questions = attempt["assessment"]["questions"]
    r = client.post(f"/api/v1/assessments/attempts/{attempt['id']}/submit",
                    headers=auth(token), json={"answers": [
                        {"question_id": q["id"], "selected_option_index": 0}
                        for q in questions]})
    assert r.status_code == 409


def test_student_dashboard_goals_preferences_and_path(client):
    token = _student(client)
    r = client.put("/api/v1/students/me/preferences", headers=auth(token), json={
        "academic_level": "BS", "subjects_interests": ["Mathematics"],
        "preferred_language": "Urdu", "budget_max_pkr": 5000,
        "weekly_availability": [{"weekday": 1, "start": "18:00", "end": "20:00"}],
        "leaderboard_opt_in": True})
    assert r.status_code == 200, r.text
    goal = client.post("/api/v1/students/me/goals", headers=auth(token), json={
        "title": "Master algebra", "subject_name": "Mathematics"})
    assert goal.status_code == 201
    dashboard = client.get("/api/v1/students/me/dashboard", headers=auth(token)).json()
    assert dashboard["profile"]["subjects_interests"] == ["Mathematics"]
    assert dashboard["goals"] and dashboard["recommended_teachers"]
    assert "baseline" in dashboard["recommended_teachers"][0]["method"]
    path = client.get("/api/v1/students/me/learning-path", headers=auth(token)).json()
    assert path["steps"] and all(s["reason"] for s in path["steps"])
    # Goal completion awards XP once
    gid = goal.json()["id"]
    client.patch(f"/api/v1/students/me/goals/{gid}", headers=auth(token),
                 json={"progress_percent": 100})
    xp1 = client.get("/api/v1/gamification/me", headers=auth(token)).json()["xp"]
    client.patch(f"/api/v1/students/me/goals/{gid}", headers=auth(token),
                 json={"progress_percent": 100})
    xp2 = client.get("/api/v1/gamification/me", headers=auth(token)).json()["xp"]
    assert xp1 == xp2 and xp1 >= 40
    # Another student cannot touch this goal (IDOR)
    other = _student(client)
    assert client.patch(f"/api/v1/students/me/goals/{gid}", headers=auth(other),
                        json={"progress_percent": 5}).status_code == 404


def test_gamification_leaderboard_privacy(client):
    token = _student(client)
    board = client.get("/api/v1/gamification/leaderboard", headers=auth(token)).json()
    assert board["you_opted_in"] is False
    assert all(not e["is_you"] for e in board["items"])
    client.put("/api/v1/students/me/preferences", headers=auth(token),
               json={"leaderboard_opt_in": True})
    # Earn XP then appear
    course = _demo_course(client)
    _enroll_and_pay(client, token, course["id"])
    board = client.get("/api/v1/gamification/leaderboard", headers=auth(token)).json()
    assert any(e["is_you"] for e in board["items"])
    # Calm mode removes from leaderboard
    client.put("/api/v1/students/me/preferences", headers=auth(token),
               json={"calm_mode": True})
    board = client.get("/api/v1/gamification/leaderboard", headers=auth(token)).json()
    assert all(not e["is_you"] for e in board["items"])
