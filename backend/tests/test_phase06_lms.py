"""Phase 06 LMS backend tests: courses, enrolment, learning, materials,
live classes, attendance, assignments, quizzes, completion/certificates,
discussions/moderation, dashboards, XP-once and RBAC."""
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.db.models import TeacherProfile, User, VerificationStatus
from app.db.models_phase06 import AttendanceRecord, LiveClass
from app.db.models_phase2 import AssessmentAttempt, XpEvent
from app.db.session import SessionLocal
from tests.conftest import auth, login, register

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
PDF = b"%PDF-1.4\n% demo\n" + b"0" * 64


def _email(prefix):
    return f"{prefix}-{uuid.uuid4().hex[:10]}@test.example"


def make_teacher(client, verified=True):
    data = register(client, _email("teacher"), role="TEACHER", name="LMS Teacher")
    if verified:
        with SessionLocal() as db:
            user = db.scalar(select(User).where(User.email == data["user"]["email"]))
            profile = db.scalar(select(TeacherProfile).where(
                TeacherProfile.user_id == user.id))
            profile.verification_status = VerificationStatus.VERIFIED
            db.commit()
    return data


def make_student(client, name="LMS Student"):
    return register(client, _email("student"), role="STUDENT", name=name)


def admin_token(client):
    return login(client, "admin@test.example", "AdminPass123")["access_token"]


def make_course(client, teacher, price=0, lessons=2, publish=True, **extra):
    token = auth(teacher["access_token"])
    payload = {"title": f"LMS Course {uuid.uuid4().hex[:8]}",
               "description": "A complete demo course for LMS tests.",
               "price_pkr": price, "difficulty": "beginner",
               "language": "English", "objectives": ["Learn things"]}
    payload.update(extra)
    r = client.post("/api/v1/lms/courses", json=payload, headers=token)
    assert r.status_code == 201, r.text
    course = r.json()
    r = client.post(f"/api/v1/lms/courses/{course['id']}/modules",
                    json={"title": "Module One"}, headers=token)
    assert r.status_code == 201, r.text
    module = r.json()
    lesson_ids = []
    for i in range(lessons):
        r = client.post(
            f"/api/v1/lms/courses/{course['id']}/modules/{module['id']}/lessons",
            json={"title": f"Lesson {i + 1}", "lesson_type": "text",
                  "content": f"Content {i + 1}", "duration_minutes": 20},
            headers=token)
        assert r.status_code == 201, r.text
        lesson_ids.append(r.json()["id"])
    if publish:
        r = client.post(f"/api/v1/lms/courses/{course['id']}/publish",
                        headers=token)
        assert r.status_code == 200, r.text
        assert r.json()["lms_status"] == "published"
    return course, module, lesson_ids


def enroll(client, student, course_id):
    return client.post(f"/api/v1/lms/courses/{course_id}/enroll",
                       headers=auth(student["access_token"]))


def xp_events(student_email, action=None):
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == student_email))
        query = select(XpEvent).where(XpEvent.student_id == user.id)
        if action:
            query = query.where(XpEvent.action == action)
        return db.scalars(query).all()


# ------------------------------------------------------------------ courses --
def test_unverified_teacher_draft_only(client):
    teacher = make_teacher(client, verified=False)
    course, _m, _l = make_course(client, teacher, publish=False)
    assert course["lms_status"] == "draft"
    assert course["publish_block_reason"]
    r = client.post(f"/api/v1/lms/courses/{course['id']}/publish",
                    headers=auth(teacher["access_token"]))
    assert r.status_code == 403
    assert "verified" in r.json()["detail"].lower()


def test_publish_validation_and_preview(client):
    teacher = make_teacher(client)
    token = auth(teacher["access_token"])
    r = client.post("/api/v1/lms/courses", json={
        "title": "Empty Course", "description": "No modules yet at all.",
        "price_pkr": 0}, headers=token)
    course = r.json()
    r = client.post(f"/api/v1/lms/courses/{course['id']}/publish", headers=token)
    assert r.status_code == 400
    problems = r.json()["detail"]["problems"]
    assert any("module" in p for p in problems)
    assert any("lesson" in p for p in problems)
    r = client.get(f"/api/v1/lms/courses/{course['id']}/preview", headers=token)
    assert r.status_code == 200
    assert r.json()["publish_problems"] == problems
    assert r.json()["moderation_enabled"] is False


def test_course_crud_archive_and_delete_rules(client):
    teacher = make_teacher(client)
    token = auth(teacher["access_token"])
    course, _m, _l = make_course(client, teacher)
    r = client.patch(f"/api/v1/lms/courses/{course['id']}",
                     json={"title": "Renamed LMS Course"}, headers=token)
    assert r.status_code == 200 and r.json()["title"] == "Renamed LMS Course"
    # Published delete = archive.
    r = client.delete(f"/api/v1/lms/courses/{course['id']}", headers=token)
    assert r.status_code == 200 and r.json()["lms_status"] == "archived"
    # Draft delete = hard delete.
    draft, _m2, _l2 = make_course(client, teacher, publish=False)
    r = client.delete(f"/api/v1/lms/courses/{draft['id']}", headers=token)
    assert r.status_code == 200 and r.json()["lms_status"] == "deleted"
    r = client.get(f"/api/v1/lms/courses/{draft['id']}", headers=token)
    assert r.status_code == 404


def test_categories_admin_crud_and_explore_filters(client):
    admin = auth(admin_token(client))
    name = f"Cat {uuid.uuid4().hex[:8]}"
    r = client.post("/api/v1/lms/admin/categories",
                    json={"name": name, "description": "Test"}, headers=admin)
    assert r.status_code == 201, r.text
    category = r.json()
    student = make_student(client)
    r = client.post("/api/v1/lms/admin/categories", json={"name": "Nope"},
                    headers=auth(student["access_token"]))
    assert r.status_code == 403
    teacher = make_teacher(client)
    course, _m, _l = make_course(client, teacher, category_id=category["id"],
                                 language="Urdu", price=5000)
    r = client.get("/api/v1/lms/explore", params={
        "category_id": category["id"], "price": "paid", "language": "urdu",
        "difficulty": "beginner"})
    assert r.status_code == 200
    assert [c["id"] for c in r.json()["items"]] == [course["id"]]
    assert r.json()["items"][0]["rating"] is None  # no real reviews yet
    r = client.get("/api/v1/lms/explore", params={"price": "free",
                                                  "category_id": category["id"]})
    assert r.json()["items"] == []
    # Category in use cannot be deleted; deactivate instead.
    r = client.delete(f"/api/v1/lms/admin/categories/{category['id']}",
                      headers=admin)
    assert r.status_code == 409
    r = client.patch(f"/api/v1/lms/admin/categories/{category['id']}",
                     json={"is_active": False}, headers=admin)
    assert r.status_code == 200 and r.json()["is_active"] is False


def test_admin_moderation_flow_and_audit(client):
    from app.core.config import get_settings
    settings = get_settings()
    teacher = make_teacher(client)
    token = auth(teacher["access_token"])
    course, _m, _l = make_course(client, teacher, publish=False)
    admin = auth(admin_token(client))
    settings.course_moderation_enabled = True
    try:
        r = client.post(f"/api/v1/lms/courses/{course['id']}/publish",
                        headers=token)
        assert r.status_code == 200, r.text
        assert r.json()["lms_status"] == "pending_approval"
        # Not publicly visible while pending (invalid bearer defeats the
        # test client's retained login cookie -> truly anonymous).
        r = client.get(f"/api/v1/lms/courses/{course['id']}",
                       headers={"Authorization": "Bearer invalid"})
        assert r.status_code == 404
        r = client.get("/api/v1/lms/admin/courses",
                       params={"status": "pending_approval"}, headers=admin)
        assert course["id"] in [c["id"] for c in r.json()["items"]]
        # Reject needs a reason, then approve path on resubmit.
        r = client.post(f"/api/v1/lms/admin/courses/{course['id']}/reject",
                        json={}, headers=admin)
        assert r.status_code == 400
        r = client.post(f"/api/v1/lms/admin/courses/{course['id']}/reject",
                        json={"reason": "Needs more lessons"}, headers=admin)
        assert r.json()["lms_status"] == "rejected"
        r = client.post(f"/api/v1/lms/courses/{course['id']}/publish",
                        headers=token)
        assert r.json()["lms_status"] == "pending_approval"
        r = client.post(f"/api/v1/lms/admin/courses/{course['id']}/approve",
                        json={}, headers=admin)
        assert r.json()["lms_status"] == "published"
    finally:
        settings.course_moderation_enabled = False
    # Suspend + restore, audited.
    r = client.post(f"/api/v1/lms/admin/courses/{course['id']}/suspend",
                    json={"reason": "Policy review"}, headers=admin)
    assert r.json()["lms_status"] == "suspended"
    r = client.get("/api/v1/lms/explore", params={"q": course["title"]})
    assert course["id"] not in [c["id"] for c in r.json()["items"]]
    r = client.post(f"/api/v1/lms/admin/courses/{course['id']}/restore",
                    json={}, headers=admin)
    assert r.json()["lms_status"] == "published"
    with SessionLocal() as db:
        from app.db.models import AuditLog
        actions = [a.action for a in db.scalars(select(AuditLog).where(
            AuditLog.entity_id == course["id"])).all()]
    assert "lms.admin_course_suspend" in actions
    assert "lms.admin_course_approve" in actions


def test_thumbnail_upload_validation(client):
    teacher = make_teacher(client)
    token = auth(teacher["access_token"])
    course, _m, _l = make_course(client, teacher, publish=False)
    r = client.post(f"/api/v1/lms/courses/{course['id']}/thumbnail",
                    files={"file": ("thumb.png", PNG, "image/png")},
                    headers=token)
    assert r.status_code == 200, r.text
    assert r.json()["thumbnail_url"].endswith(".png")
    r = client.post(f"/api/v1/lms/courses/{course['id']}/thumbnail",
                    files={"file": ("thumb.png", b"not an image", "image/png")},
                    headers=token)
    assert r.status_code == 415
    r = client.post(f"/api/v1/lms/courses/{course['id']}/thumbnail",
                    files={"file": ("thumb.exe", PNG, "image/png")},
                    headers=token)
    assert r.status_code == 415


def test_reorder_modules_and_lessons_persisted(client):
    teacher = make_teacher(client)
    token = auth(teacher["access_token"])
    course, module, lessons = make_course(client, teacher, lessons=3)
    r = client.post(f"/api/v1/lms/courses/{course['id']}/modules",
                    json={"title": "Module Two"}, headers=token)
    module2 = r.json()
    r = client.post(f"/api/v1/lms/courses/{course['id']}/modules/reorder",
                    json={"ordered_ids": [module2["id"], module["id"]]},
                    headers=token)
    assert [m["id"] for m in r.json()["items"]] == [module2["id"], module["id"]]
    reversed_lessons = list(reversed(lessons))
    r = client.post(
        f"/api/v1/lms/courses/{course['id']}/modules/{module['id']}/lessons/reorder",
        json={"ordered_ids": reversed_lessons}, headers=token)
    assert [l["id"] for l in r.json()["items"]] == reversed_lessons
    # Move up/down.
    r = client.post(
        f"/api/v1/lms/courses/{course['id']}/lessons/{reversed_lessons[1]}/move",
        json={"direction": "up"}, headers=token)
    assert r.json()["items"][0]["id"] == reversed_lessons[1]
    # Incomplete reorder list is rejected.
    r = client.post(f"/api/v1/lms/courses/{course['id']}/modules/reorder",
                    json={"ordered_ids": [module["id"]]}, headers=token)
    assert r.status_code == 400
    # Persisted in detail outline.
    r = client.get(f"/api/v1/lms/courses/{course['id']}", headers=token)
    assert r.json()["modules"][0]["id"] == module2["id"]


def test_lesson_types_and_video_validation(client):
    teacher = make_teacher(client)
    token = auth(teacher["access_token"])
    course, module, _l = make_course(client, teacher, publish=False)
    base = f"/api/v1/lms/courses/{course['id']}/modules/{module['id']}/lessons"
    r = client.post(base, json={
        "title": "Video lesson", "lesson_type": "video",
        "video_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"},
        headers=token)
    assert r.status_code == 201, r.text
    assert r.json()["video_provider"] == "youtube"
    assert "embed/dQw4w9WgXcQ" in r.json()["video_embed_url"]
    r = client.post(base, json={
        "title": "Bad video", "lesson_type": "video",
        "video_url": "https://example.com/movie.mov"}, headers=token)
    assert r.status_code == 400
    r = client.post(base, json={
        "title": "MP4 lesson", "lesson_type": "video",
        "video_url": "https://cdn.example.com/lesson.mp4"}, headers=token)
    assert r.status_code == 201 and r.json()["video_provider"] == "mp4"
    r = client.post(base, json={
        "title": "Script lesson", "lesson_type": "text",
        "content": "<script>alert(1)</script><p onclick='x()'>Hello</p>"},
        headers=token)
    assert r.status_code == 201
    assert "script" not in r.json()["content"]
    assert "onclick" not in r.json()["content"]


# --------------------------------------------------------------- enrolment --
def test_free_enrol_duplicate_and_outline_privacy(client):
    teacher = make_teacher(client)
    course, _m, lessons = make_course(client, teacher)
    student = make_student(client)
    # Public detail: outline without lesson content.
    r = client.get(f"/api/v1/lms/courses/{course['id']}")
    assert r.status_code == 200
    outline_lesson = r.json()["modules"][0]["lessons"][0]
    assert outline_lesson["content"] is None
    assert outline_lesson["accessible"] is False
    r = enroll(client, student, course["id"])
    assert r.status_code == 201 and r.json()["status"] == "ACTIVE"
    r = enroll(client, student, course["id"])
    assert r.status_code == 409
    r = client.get("/api/v1/lms/my-learning",
                   headers=auth(student["access_token"]))
    assert course["id"] in [i["id"] for i in r.json()["items"]]
    r = client.get(f"/api/v1/lms/courses/{course['id']}/learn",
                   headers=auth(student["access_token"]))
    assert r.json()["modules"][0]["lessons"][0]["content"] == "Content 1"
    # Teacher sees enrolled students with progress.
    r = client.get(f"/api/v1/lms/courses/{course['id']}/students",
                   headers=auth(teacher["access_token"]))
    assert r.json()["total"] == 1
    assert r.json()["items"][0]["progress"]["percent"] == 0


def test_paid_enrol_sandbox_flow(client):
    teacher = make_teacher(client)
    course, _m, lessons = make_course(client, teacher, price=10000)
    student = make_student(client)
    token = auth(student["access_token"])
    r = enroll(client, student, course["id"])
    assert r.status_code == 201
    assert r.json()["status"] == "PENDING_PAYMENT"
    assert "SANDBOX" in r.json()["payment"]["sandbox_label"]
    # No content access while pending.
    r = client.get(f"/api/v1/lms/courses/{course['id']}/learn", headers=token)
    assert r.status_code == 403
    # Existing sandbox checkout activates the enrolment.
    r = client.post("/api/v1/payments/checkout",
                    json={"course_service_id": course["id"]}, headers=token)
    assert r.status_code == 201, r.text
    txn = r.json()
    assert txn["is_sandbox"] is True
    r = client.post(f"/api/v1/payments/{txn['id']}/sandbox-pay",
                    json={"outcome": "success"}, headers=token)
    assert r.status_code == 200, r.text
    r = client.get(f"/api/v1/lms/courses/{course['id']}/learn", headers=token)
    assert r.status_code == 200


def test_prerequisite_warn_and_block(client):
    teacher = make_teacher(client)
    token = auth(teacher["access_token"])
    prereq, _m, _l = make_course(client, teacher)
    blocked, _m2, _l2 = make_course(
        client, teacher, prerequisite_course_ids=[prereq["id"]],
        prerequisite_mode="block")
    student = make_student(client)
    r = enroll(client, student, blocked["id"])
    assert r.status_code == 403
    assert r.json()["detail"]["missing_prerequisites"][0]["id"] == prereq["id"]
    warned, _m3, _l3 = make_course(
        client, teacher, prerequisite_course_ids=[prereq["id"]],
        prerequisite_mode="warn")
    r = enroll(client, student, warned["id"])
    assert r.status_code == 201
    assert r.json()["warnings"][0]["type"] == "prerequisite_incomplete"


def test_course_review_rating_only_when_real(client):
    teacher = make_teacher(client)
    course, _m, _l = make_course(client, teacher)
    student = make_student(client)
    r = client.post(f"/api/v1/lms/courses/{course['id']}/reviews",
                    json={"rating": 5}, headers=auth(student["access_token"]))
    assert r.status_code == 403  # not enrolled
    enroll(client, student, course["id"])
    r = client.post(f"/api/v1/lms/courses/{course['id']}/reviews",
                    json={"rating": 4, "comment": "Good"},
                    headers=auth(student["access_token"]))
    assert r.status_code == 201
    r = client.get(f"/api/v1/lms/courses/{course['id']}")
    assert r.json()["rating"] == {"average": 4.0, "count": 1}


# ----------------------------------------------------------------- learning --
def test_lesson_completion_xp_once_module_and_course(client):
    teacher = make_teacher(client)
    course, _m, lessons = make_course(client, teacher, lessons=2)
    student = make_student(client)
    token = auth(student["access_token"])
    enroll(client, student, course["id"])
    url = f"/api/v1/lms/courses/{course['id']}/lessons/{lessons[0]}/complete"
    r = client.post(url, headers=token)
    assert r.status_code == 200, r.text
    assert r.json()["xp_award"]["awarded"] is True
    assert r.json()["progress"]["percent"] == 50.0
    r = client.post(url, headers=token)  # again: no double XP
    assert r.json()["xp_award"] is None
    assert len(xp_events(student["user"]["email"], "lesson_complete")) == 1
    r = client.post(
        f"/api/v1/lms/courses/{course['id']}/lessons/{lessons[1]}/complete",
        headers=token)
    assert r.json()["enrollment_status"] == "COMPLETED"
    assert r.json()["module_xp_award"]["awarded"] is True
    assert r.json()["completion"]["certificate"]["status"] == "valid"
    assert len(xp_events(student["user"]["email"], "course_complete")) == 1
    assert len(xp_events(student["user"]["email"], "module_complete")) == 1
    # Re-evaluating completion does not re-award.
    r = client.post(f"/api/v1/lms/courses/{course['id']}/evaluate-completion",
                    headers=token)
    assert r.json()["xp_award"] is None
    assert len(xp_events(student["user"]["email"], "course_complete")) == 1


def test_heartbeat_video_completion_and_resume_and_notes(client):
    teacher = make_teacher(client)
    token = auth(teacher["access_token"])
    course, module, lessons = make_course(client, teacher, lessons=1)
    r = client.post(
        f"/api/v1/lms/courses/{course['id']}/modules/{module['id']}/lessons",
        json={"title": "Video", "lesson_type": "video",
              "video_url": "https://vimeo.com/123456789",
              "duration_minutes": 10}, headers=token)
    video_lesson = r.json()["id"]
    student = make_student(client)
    stoken = auth(student["access_token"])
    enroll(client, student, course["id"])
    heartbeat = (f"/api/v1/lms/courses/{course['id']}/lessons/"
                 f"{video_lesson}/heartbeat")
    r = client.post(heartbeat, json={"position_seconds": 300,
                                     "duration_seconds": 600}, headers=stoken)
    assert r.status_code == 200, r.text
    assert r.json()["watch_percent"] == 50.0
    assert r.json()["completed"] is False
    # Resume returns last lesson + position.
    r = client.get(f"/api/v1/lms/courses/{course['id']}/resume", headers=stoken)
    assert r.json()["lesson"]["id"] == video_lesson
    assert r.json()["lesson"]["video_position_seconds"] == 300
    # Notes round-trip.
    note_url = f"/api/v1/lms/courses/{course['id']}/lessons/{video_lesson}/note"
    r = client.put(note_url, json={"body": "Remember this"}, headers=stoken)
    assert r.status_code == 200
    r = client.get(note_url, headers=stoken)
    assert r.json()["body"] == "Remember this"
    # >=90% completes (position jump within seek allowance from 300).
    r = client.post(heartbeat, json={"position_seconds": 420,
                                     "duration_seconds": 600}, headers=stoken)
    assert r.json()["watch_percent"] == 70.0
    r = client.post(heartbeat, json={"position_seconds": 540,
                                     "duration_seconds": 600}, headers=stoken)
    assert r.json()["completed"] is True
    assert r.json()["completed_now"] is True
    assert len(xp_events(student["user"]["email"], "lesson_complete")) == 1


def test_materials_validation_and_enrolled_only_download(client):
    teacher = make_teacher(client)
    token = auth(teacher["access_token"])
    course, _m, lessons = make_course(client, teacher)
    url = f"/api/v1/lms/courses/{course['id']}/lessons/{lessons[0]}/materials"
    r = client.post(url, data={"title": "Notes"},
                    files={"file": ("notes.pdf", PDF, "application/pdf")},
                    headers=token)
    assert r.status_code == 201, r.text
    material = r.json()
    assert material["material_kind"] == "pdf"
    # Magic mismatch and bad extension rejected.
    r = client.post(url, data={"title": "Fake"},
                    files={"file": ("fake.pdf", b"MZ executable",
                                    "application/pdf")}, headers=token)
    assert r.status_code == 415
    r = client.post(url, data={"title": "Exe"},
                    files={"file": ("x.exe", PDF, "application/pdf")},
                    headers=token)
    assert r.status_code == 415
    # PPTX (zip magic) accepted.
    r = client.post(f"/api/v1/lms/courses/{course['id']}/materials",
                    data={"title": "Slides"},
                    files={"file": ("slides.pptx", b"PK\x03\x04" + b"0" * 50,
                                    "application/vnd.openxmlformats-officedocument.presentationml.presentation")},
                    headers=token)
    assert r.status_code == 201 and r.json()["material_kind"] == "presentation"
    outsider = make_student(client)
    r = client.get(f"/api/v1/lms/materials/{material['id']}/download",
                   headers=auth(outsider["access_token"]))
    assert r.status_code == 403
    student = make_student(client)
    enroll(client, student, course["id"])
    r = client.get(f"/api/v1/lms/materials/{material['id']}/download",
                   headers=auth(student["access_token"]))
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    # Traversal-shaped ids never reach the filesystem.
    r = client.get("/api/v1/lms/materials/..%2F..%2Fetc%2Fpasswd/download",
                   headers=auth(student["access_token"]))
    assert r.status_code in (403, 404)


# -------------------------------------------------------------- live classes --
def _schedule_live(client, teacher, course_id, starts_in_minutes=60, **extra):
    payload = {"title": "Live session",
               "starts_at": (datetime.now(timezone.utc)
                             + timedelta(minutes=starts_in_minutes)).isoformat(),
               "duration_minutes": 60, "timezone": "Asia/Karachi",
               "provider_type": "external_link",
               "participant_url": "https://meet.google.com/abc-defg-hij",
               "host_url": "https://meet.google.com/abc-defg-hij?authuser=host"}
    payload.update(extra)
    return client.post(f"/api/v1/lms/courses/{course_id}/live-classes",
                       json=payload, headers=auth(teacher["access_token"]))


def test_live_class_host_secrecy_join_gating_and_attendance(client):
    teacher = make_teacher(client)
    course, _m, _l = make_course(client, teacher)
    student = make_student(client)
    enroll(client, student, course["id"])
    r = _schedule_live(client, teacher, course["id"], starts_in_minutes=10)
    assert r.status_code == 201, r.text
    live = r.json()
    assert live["host_url"]  # host sees it
    assert live["state"] == "live_window"  # within 15-min early window
    # Student view: participant link yes, host link absent.
    r = client.get(f"/api/v1/lms/courses/{course['id']}/live-classes",
                   headers=auth(student["access_token"]))
    item = r.json()["items"][0]
    assert item["participant_url"]
    assert "host_url" not in item
    # Join records evidence, never attendance.
    r = client.post(f"/api/v1/lms/live-classes/{live['id']}/join",
                    headers=auth(student["access_token"]))
    assert r.status_code == 200, r.text
    assert r.json()["attendance_marked"] is False
    assert "host_url" not in r.json()
    with SessionLocal() as db:
        assert db.scalars(select(AttendanceRecord).where(
            AttendanceRecord.live_class_id == live["id"])).all() == []
    # Outsider cannot join or see the link.
    outsider = make_student(client)
    r = client.post(f"/api/v1/lms/live-classes/{live['id']}/join",
                    headers=auth(outsider["access_token"]))
    assert r.status_code == 403
    # Teacher marks attendance (bulk), student sees own %.
    r = client.put(f"/api/v1/lms/live-classes/{live['id']}/attendance",
                   json={"records": [{"student_id": student["user"]["id"],
                                      "status": "present"}]},
                   headers=auth(teacher["access_token"]))
    assert r.status_code == 200, r.text
    assert r.json()["items"][0]["join_events"] == 1
    r = client.get("/api/v1/lms/my-attendance",
                   headers=auth(student["access_token"]))
    assert r.json()["percent"] == 100.0
    # Student cannot mark attendance.
    r = client.put(f"/api/v1/lms/live-classes/{live['id']}/attendance",
                   json={"records": [{"student_id": student["user"]["id"],
                                      "status": "present"}]},
                   headers=auth(student["access_token"]))
    assert r.status_code == 403


def test_live_class_early_join_blocked_reschedule_cancel_recording(client):
    teacher = make_teacher(client)
    token = auth(teacher["access_token"])
    course, _m, _l = make_course(client, teacher)
    student = make_student(client)
    enroll(client, student, course["id"])
    r = _schedule_live(client, teacher, course["id"], starts_in_minutes=180)
    live = r.json()
    assert live["state"] == "scheduled"
    r = client.post(f"/api/v1/lms/live-classes/{live['id']}/join",
                    headers=auth(student["access_token"]))
    assert r.status_code == 403  # opens 15 min before
    # Bad meeting host rejected.
    r = _schedule_live(client, teacher, course["id"],
                       participant_url="https://evil.example.com/meet")
    assert r.status_code == 400
    # Reschedule + cancel notify (notification rows exist).
    new_start = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    r = client.patch(f"/api/v1/lms/live-classes/{live['id']}",
                     json={"starts_at": new_start}, headers=token)
    assert r.status_code == 200
    r = client.post(f"/api/v1/lms/live-classes/{live['id']}/cancel",
                    headers=token)
    assert r.json()["state"] == "cancelled"
    assert r.json()["participant_url"] is None
    r = client.post(f"/api/v1/lms/live-classes/{live['id']}/join",
                    headers=auth(student["access_token"]))
    assert r.status_code == 409
    # Recording after end, enrolled-only.
    r = _schedule_live(client, teacher, course["id"], starts_in_minutes=30)
    live2 = r.json()
    r = client.put(f"/api/v1/lms/live-classes/{live2['id']}/recording",
                   json={"recording_url": "https://example.com/rec.mp4"},
                   headers=token)
    assert r.status_code == 409  # not ended yet
    client.post(f"/api/v1/lms/live-classes/{live2['id']}/start", headers=token)
    client.post(f"/api/v1/lms/live-classes/{live2['id']}/end", headers=token)
    r = client.put(f"/api/v1/lms/live-classes/{live2['id']}/recording",
                   json={"recording_url": "https://example.com/rec.mp4"},
                   headers=token)
    assert r.status_code == 200
    r = client.get(f"/api/v1/lms/live-classes/{live2['id']}",
                   headers=auth(student["access_token"]))
    assert r.json()["recording_url"] == "https://example.com/rec.mp4"
    assert r.json()["state"] == "ended"


def test_env_provider_not_configured_honest(client):
    teacher = make_teacher(client)
    course, _m, _l = make_course(client, teacher)
    r = client.get("/api/v1/lms/live-classes/provider-status",
                   headers=auth(teacher["access_token"]))
    assert r.status_code == 200
    assert r.json()["env_api"]["status"] == "not_configured"
    assert r.json()["external_link"]["status"] == "ready"
    r = _schedule_live(client, teacher, course["id"], provider_type="env_api",
                       participant_url=None, host_url=None)
    assert r.status_code == 503
    assert r.json()["detail"]["provider_status"] == "not_configured"


# -------------------------------------------------------------- assignments --
def _make_assignment(client, teacher, course_id, deadline_hours=48, **extra):
    payload = {"title": "Homework", "instructions": "Do the work.",
               "deadline": (datetime.now(timezone.utc)
                            + timedelta(hours=deadline_hours)).isoformat(),
               "max_marks": 20, "allowed_formats": ["txt", "pdf"],
               "submission_type": "either", "publish": True}
    payload.update(extra)
    r = client.post(f"/api/v1/lms/courses/{course_id}/assignments",
                    json=payload, headers=auth(teacher["access_token"]))
    assert r.status_code == 201, r.text
    return r.json()


def test_assignment_lifecycle_marks_privacy_xp(client):
    teacher = make_teacher(client)
    course, _m, _l = make_course(client, teacher)
    assignment = _make_assignment(client, teacher, course["id"])
    student = make_student(client)
    other = make_student(client)
    enroll(client, student, course["id"])
    enroll(client, other, course["id"])
    token = auth(student["access_token"])
    r = client.post(f"/api/v1/lms/assignments/{assignment['id']}/submit",
                    data={"text_body": "My answer"}, headers=token)
    assert r.status_code == 200, r.text
    submission = r.json()
    assert submission["display_status"] == "submitted"
    assert submission["is_late"] is False
    # Other student cannot see it.
    r = client.get(f"/api/v1/lms/submissions/{submission['id']}",
                   headers=auth(other["access_token"]))
    assert r.status_code == 404
    # Marks validation.
    ttoken = auth(teacher["access_token"])
    r = client.post(f"/api/v1/lms/submissions/{submission['id']}/evaluate",
                    json={"marks": 25}, headers=ttoken)
    assert r.status_code == 400
    r = client.post(f"/api/v1/lms/submissions/{submission['id']}/evaluate",
                    json={"marks": 18, "feedback": "Well done"}, headers=ttoken)
    assert r.status_code == 200, r.text
    assert r.json()["xp_award"]["awarded"] is True
    # Re-evaluate: no double XP.
    r = client.post(f"/api/v1/lms/submissions/{submission['id']}/evaluate",
                    json={"marks": 19}, headers=ttoken)
    assert r.json()["xp_award"] is None
    assert len(xp_events(student["user"]["email"], "assignment_evaluated")) == 1
    # Student sees own marks; summary counts for teacher.
    r = client.get(f"/api/v1/lms/assignments/{assignment['id']}/my-submission",
                   headers=token)
    assert r.json()["submission"]["marks"] == 19
    r = client.get(f"/api/v1/lms/assignments/{assignment['id']}/submissions",
                   headers=ttoken)
    assert r.json()["summary"]["evaluated"] == 1
    assert r.json()["summary"]["pending"] == 1


def test_assignment_late_revision_and_file(client):
    teacher = make_teacher(client)
    course, _m, _l = make_course(client, teacher)
    assignment = _make_assignment(client, teacher, course["id"],
                                  deadline_hours=-1)  # already past
    student = make_student(client)
    enroll(client, student, course["id"])
    token = auth(student["access_token"])
    r = client.post(f"/api/v1/lms/assignments/{assignment['id']}/submit",
                    files={"file": ("answer.txt", b"my work", "text/plain")},
                    headers=token)
    assert r.status_code == 200, r.text
    assert r.json()["is_late"] is True
    assert r.json()["display_status"] == "late"
    submission = r.json()
    # Wrong format rejected on a fresh assignment.
    assignment2 = _make_assignment(client, teacher, course["id"])
    r = client.post(f"/api/v1/lms/assignments/{assignment2['id']}/submit",
                    files={"file": ("answer.png", PNG, "image/png")},
                    headers=token)
    assert r.status_code == 415
    # Revision flow: teacher returns, student resubmits.
    ttoken = auth(teacher["access_token"])
    r = client.post(
        f"/api/v1/lms/submissions/{submission['id']}/request-revision",
        json={"feedback": "Expand section 2"}, headers=ttoken)
    assert r.json()["status"] == "revision_required"
    r = client.post(f"/api/v1/lms/assignments/{assignment['id']}/submit",
                    data={"text_body": "Expanded answer"}, headers=token)
    assert r.status_code == 200
    assert r.json()["status"] == "submitted"
    # Teacher downloads the file submission of another student.
    student2 = make_student(client)
    enroll(client, student2, course["id"])
    r = client.post(f"/api/v1/lms/assignments/{assignment2['id']}/submit",
                    files={"file": ("answer.txt", b"hello", "text/plain")},
                    headers=auth(student2["access_token"]))
    sub2 = r.json()
    r = client.get(f"/api/v1/lms/submissions/{sub2['id']}/download",
                   headers=ttoken)
    assert r.status_code == 200 and r.content == b"hello"
    r = client.get(f"/api/v1/lms/submissions/{sub2['id']}/download",
                   headers=token)
    assert r.status_code == 404


# ------------------------------------------------------------------ quizzes --
def _make_quiz(client, teacher, course_id, **extra):
    payload = {"title": "Quiz One", "duration_minutes": 30, "max_attempts": 2,
               "pass_percent": 50, "publish": True,
               "questions": [
                   {"prompt": "2 + 2 = ?", "question_type": "mcq",
                    "options": ["3", "4", "5"], "correct_option_index": 1,
                    "points": 2},
                   {"prompt": "The sky is blue.", "question_type": "true_false",
                    "correct_option_index": 0, "points": 1},
                   {"prompt": "Explain gravity briefly.",
                    "question_type": "short_answer",
                    "correct_answer_text": "Mass attracts mass.",
                    "points": 2}]}
    payload.update(extra)
    r = client.post(f"/api/v1/lms/courses/{course_id}/quizzes", json=payload,
                    headers=auth(teacher["access_token"]))
    assert r.status_code == 201, r.text
    return r.json()


def test_quiz_no_answer_leak_manual_grading_and_xp_once(client):
    teacher = make_teacher(client)
    course, _m, _l = make_course(client, teacher)
    quiz = _make_quiz(client, teacher, course["id"])
    student = make_student(client)
    enroll(client, student, course["id"])
    token = auth(student["access_token"])
    # Detail has no questions/answers for students.
    r = client.get(f"/api/v1/lms/quizzes/{quiz['id']}", headers=token)
    assert "questions" not in r.json()
    r = client.post(f"/api/v1/lms/quizzes/{quiz['id']}/attempts", headers=token)
    assert r.status_code == 201, r.text
    attempt = r.json()
    for q in attempt["questions"]:
        assert "correct_option_index" not in q
        assert "correct_answer_text" not in q
        assert "explanation" not in q
    qids = {q["question_type"]: q["id"] for q in attempt["questions"]}
    r = client.post(f"/api/v1/lms/quiz-attempts/{attempt['id']}/submit",
                    json={"answers": [
                        {"question_id": qids["mcq"], "selected_option_index": 1},
                        {"question_id": qids["true_false"],
                         "selected_option_index": 0},
                        {"question_id": qids["short_answer"],
                         "text_answer": "Things fall down."}]}, headers=token)
    assert r.status_code == 200, r.text
    assert r.json()["grading_status"] == "pending_manual"
    assert r.json()["passed"] is None
    assert r.json()["results_visible"] is False
    # Teacher grading queue shows reference answer; grade it.
    ttoken = auth(teacher["access_token"])
    r = client.get(f"/api/v1/lms/quizzes/{quiz['id']}/grading-queue",
                   headers=ttoken)
    assert r.json()["total"] == 1
    assert r.json()["items"][0]["answers"][0]["reference_answer"]
    r = client.post(f"/api/v1/lms/quiz-attempts/{attempt['id']}/grade",
                    json={"grades": [{"question_id": qids["short_answer"],
                                      "awarded_points": 2,
                                      "feedback": "Good"}]}, headers=ttoken)
    assert r.status_code == 200, r.text
    assert r.json()["passed"] is True
    assert r.json()["percent"] == 100.0
    assert r.json()["xp_award"]["awarded"] is True
    assert len(xp_events(student["user"]["email"], "quiz_pass")) == 1
    # Second attempt pass does not re-award quiz XP.
    r = client.post(f"/api/v1/lms/quizzes/{quiz['id']}/attempts", headers=token)
    attempt2 = r.json()
    client.post(f"/api/v1/lms/quiz-attempts/{attempt2['id']}/submit",
                json={"answers": [
                    {"question_id": qids["mcq"], "selected_option_index": 1},
                    {"question_id": qids["true_false"],
                     "selected_option_index": 0},
                    {"question_id": qids["short_answer"],
                     "text_answer": "Mass attracts."}]}, headers=token)
    client.post(f"/api/v1/lms/quiz-attempts/{attempt2['id']}/grade",
                json={"grades": [{"question_id": qids["short_answer"],
                                  "awarded_points": 2}]}, headers=ttoken)
    assert len(xp_events(student["user"]["email"], "quiz_pass")) == 1
    # Attempt limit enforced (max 2 submitted).
    r = client.post(f"/api/v1/lms/quizzes/{quiz['id']}/attempts", headers=token)
    assert r.status_code == 409


def test_quiz_auto_grade_timer_and_window(client):
    teacher = make_teacher(client)
    course, _m, _l = make_course(client, teacher)
    quiz = _make_quiz(client, teacher, course["id"], questions=[
        {"prompt": "Pick B", "question_type": "mcq", "options": ["A", "B"],
         "correct_option_index": 1, "points": 1}], max_attempts=3)
    student = make_student(client)
    enroll(client, student, course["id"])
    token = auth(student["access_token"])
    r = client.post(f"/api/v1/lms/quizzes/{quiz['id']}/attempts", headers=token)
    attempt = r.json()
    qid = attempt["questions"][0]["id"]
    # Expire the attempt server-side, submit must be rejected.
    with SessionLocal() as db:
        row = db.get(AssessmentAttempt, attempt["id"])
        row.started_at = datetime.now(timezone.utc) - timedelta(hours=2)
        db.commit()
    r = client.post(f"/api/v1/lms/quiz-attempts/{attempt['id']}/submit",
                    json={"answers": [{"question_id": qid,
                                       "selected_option_index": 1}]},
                    headers=token)
    assert r.status_code == 409
    # Fresh attempt auto-grades immediately.
    r = client.post(f"/api/v1/lms/quizzes/{quiz['id']}/attempts", headers=token)
    assert r.status_code == 201, r.text
    attempt = r.json()
    r = client.post(f"/api/v1/lms/quiz-attempts/{attempt['id']}/submit",
                    json={"answers": [{"question_id": qid,
                                       "selected_option_index": 1}]},
                    headers=token)
    assert r.json()["grading_status"] == "auto_graded"
    assert r.json()["passed"] is True
    assert r.json()["answers"][0]["correct_option_index"] == 1
    # Publish window: future quiz cannot be attempted.
    future = _make_quiz(client, teacher, course["id"], questions=[
        {"prompt": "Pick B", "question_type": "mcq", "options": ["A", "B"],
         "correct_option_index": 1, "points": 1}],
        available_from=(datetime.now(timezone.utc)
                        + timedelta(days=1)).isoformat())
    r = client.post(f"/api/v1/lms/quizzes/{future['id']}/attempts",
                    headers=token)
    assert r.status_code == 403


# ------------------------------------------------- completion / certificates --
def test_completion_config_requirements_and_certificate_revoke(client):
    teacher = make_teacher(client)
    ttoken = auth(teacher["access_token"])
    course, _m, lessons = make_course(client, teacher, lessons=1)
    assignment = _make_assignment(client, teacher, course["id"])
    r = client.put(f"/api/v1/lms/courses/{course['id']}/completion-config",
                   json={"required_lesson_percent": 100,
                         "require_all_assignments": True,
                         "require_all_quizzes_passed": False,
                         "min_attendance_percent": None}, headers=ttoken)
    assert r.status_code == 200
    student = make_student(client)
    token = auth(student["access_token"])
    enroll(client, student, course["id"])
    r = client.post(
        f"/api/v1/lms/courses/{course['id']}/lessons/{lessons[0]}/complete",
        headers=token)
    # Lessons done but assignment not evaluated: not complete, no cert.
    assert r.json()["enrollment_status"] == "ACTIVE"
    assert r.json()["completion"]["breakdown"]["assignments"]["met"] is False
    assert r.json()["completion"]["certificate"] is None
    r = client.post(f"/api/v1/lms/assignments/{assignment['id']}/submit",
                    data={"text_body": "done"}, headers=token)
    sub = r.json()
    r = client.post(f"/api/v1/lms/submissions/{sub['id']}/evaluate",
                    json={"marks": 20}, headers=ttoken)
    assert r.json()["completion"]["enrollment_status"] == "COMPLETED"
    cert = r.json()["completion"]["certificate"]
    assert cert["verification_id"].startswith("SB-")
    # Public verify (no auth), minimal fields.
    r = client.get(f"/api/v1/lms/certificates/verify/{cert['verification_id']}")
    assert r.status_code == 200
    assert r.json()["valid"] is True
    assert "student_id" not in r.json()
    # Owner downloads a real PDF; another student cannot.
    r = client.get(f"/api/v1/lms/certificates/{cert['id']}/download",
                   headers=token)
    assert r.status_code == 200
    assert r.content.startswith(b"%PDF")
    other = make_student(client)
    r = client.get(f"/api/v1/lms/certificates/{cert['id']}/download",
                   headers=auth(other["access_token"]))
    assert r.status_code == 404
    # Admin revoke with reason + audit; verify flips to invalid.
    admin = auth(admin_token(client))
    r = client.post(f"/api/v1/lms/admin/certificates/{cert['id']}/revoke",
                    json={"reason": "Issued in error"}, headers=admin)
    assert r.json()["status"] == "revoked"
    r = client.get(f"/api/v1/lms/certificates/verify/{cert['verification_id']}")
    assert r.json()["valid"] is False
    r = client.get(f"/api/v1/lms/certificates/{cert['id']}/download",
                   headers=token)
    assert r.status_code == 410


# ------------------------------------------------------------- interaction --
def test_announcements_discussions_report_moderation(client):
    teacher = make_teacher(client)
    ttoken = auth(teacher["access_token"])
    course, _m, lessons = make_course(client, teacher)
    student = make_student(client)
    enroll(client, student, course["id"])
    token = auth(student["access_token"])
    r = client.post(f"/api/v1/lms/courses/{course['id']}/announcements",
                    json={"title": "Welcome", "body": "Class starts Monday."},
                    headers=ttoken)
    assert r.status_code == 201
    assert r.json()["notified_students"] == 1
    r = client.get(f"/api/v1/lms/courses/{course['id']}/announcements",
                   headers=token)
    assert r.json()["total"] == 1
    # Discussion thread + reply, enrolled only.
    r = client.post(f"/api/v1/lms/courses/{course['id']}/discussions",
                    json={"title": "Question", "body": "Why?",
                          "lesson_id": lessons[0]}, headers=token)
    assert r.status_code == 201, r.text
    thread = r.json()
    outsider = make_student(client)
    r = client.get(f"/api/v1/lms/courses/{course['id']}/discussions",
                   headers=auth(outsider["access_token"]))
    assert r.status_code == 403
    r = client.post(f"/api/v1/lms/discussions/{thread['id']}/replies",
                    json={"body": "Because."}, headers=ttoken)
    assert r.status_code == 201
    reply = r.json()
    # Report the reply; admin hides it.
    r = client.post("/api/v1/lms/reports",
                    json={"target_type": "discussion_reply",
                          "target_id": reply["id"], "reason": "Spam"},
                    headers=token)
    assert r.status_code == 201
    report = r.json()
    admin = auth(admin_token(client))
    r = client.get("/api/v1/lms/admin/reports", params={"status": "open"},
                   headers=admin)
    assert report["id"] in [i["id"] for i in r.json()["items"]]
    r = client.post(f"/api/v1/lms/admin/reports/{report['id']}/decision",
                    json={"decision": "hide", "note": "Confirmed spam"},
                    headers=admin)
    assert r.json()["status"] == "resolved"
    r = client.get(f"/api/v1/lms/discussions/{thread['id']}", headers=token)
    assert r.json()["replies"] == []  # hidden from students
    # Teacher hides own-course thread.
    r = client.post(f"/api/v1/lms/discussions/{thread['id']}/hide",
                    json={"reason": "Off topic"}, headers=ttoken)
    assert r.json()["is_hidden"] is True
    r = client.get(f"/api/v1/lms/courses/{course['id']}/discussions",
                   headers=token)
    assert r.json()["items"] == []


def test_dashboards_aggregates(client):
    teacher = make_teacher(client)
    course, _m, lessons = make_course(client, teacher, lessons=1)
    student = make_student(client)
    token = auth(student["access_token"])
    enroll(client, student, course["id"])
    _make_assignment(client, teacher, course["id"])
    _schedule_live(client, teacher, course["id"], starts_in_minutes=120)
    client.post(f"/api/v1/lms/courses/{course['id']}/lessons/{lessons[0]}/complete",
                headers=token)
    r = client.get("/api/v1/lms/dashboard/student", headers=token)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["completed_courses"] == 1
    assert data["total_xp"] > 0
    assert data["learning_time"]["completed_lesson_minutes"] >= 20
    assert len(data["upcoming_live_classes"]) == 1
    assert len(data["pending_assignments"]) == 1
    assert data["certificates"] == 1
    r = client.get("/api/v1/lms/dashboard/teacher",
                   headers=auth(teacher["access_token"]))
    assert r.json()["published_courses"] >= 1
    assert r.json()["enrolled_students"] >= 1
    per_course = [c for c in r.json()["per_course"]
                  if c["course_id"] == course["id"]][0]
    assert per_course["completion_rate_percent"] == 100.0
    r = client.get("/api/v1/lms/dashboard/admin",
                   headers=auth(admin_token(client)))
    assert r.status_code == 200
    assert r.json()["enrollments"]["completed"] >= 1
    assert r.json()["certificates"]["valid"] >= 1
    # Role guards.
    assert client.get("/api/v1/lms/dashboard/admin",
                      headers=token).status_code == 403
    assert client.get("/api/v1/lms/dashboard/student",
                      headers=auth(teacher["access_token"])).status_code == 403


def test_seed_phase06_demo_course(client):
    from app.seed import seed_phase06
    with SessionLocal() as db:
        seed_phase06(db)
        seed_phase06(db)  # idempotent
    r = client.get("/api/v1/lms/explore", params={"q": "Python Basics"})
    items = [c for c in r.json()["items"] if c["is_demo"]]
    assert len(items) == 1
    course = items[0]
    assert course["category"]["name"] == "Programming"
    student = make_student(client)
    enroll(client, student, course["id"])
    token = auth(student["access_token"])
    r = client.get(f"/api/v1/lms/courses/{course['id']}/assignments",
                   headers=token)
    assert r.json()["total"] == 1
    r = client.get(f"/api/v1/lms/courses/{course['id']}/quizzes", headers=token)
    assert r.json()["total"] == 1
    r = client.get(f"/api/v1/lms/courses/{course['id']}/live-classes",
                   headers=token)
    assert r.json()["total"] == 1
    assert "host_url" not in r.json()["items"][0]
    r = client.get(f"/api/v1/lms/courses/{course['id']}/materials",
                   headers=token)
    assert r.json()["total"] == 1
    assert r.json()["items"][0]["is_demo"] is True
