"""Phase 02 dashboards: unified profile/dashboard/availability/search APIs,
admin verification detail, privacy regressions, and the Phase 02 migration.

All stats assertions use freshly-created users/rows so the shared seeded
database cannot leak into the expected numbers.
"""
import os
import sqlite3
import subprocess
import sys
import uuid
from datetime import datetime, timedelta, timezone

from tests.conftest import auth, login, register

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
PDF = b"%PDF-1.4\n" + b"\x00" * 64


def _email(prefix):
    return f"p02-{prefix}-{uuid.uuid4().hex[:8]}@test.example"


def _admin(client):
    return login(client, "admin@test.example", "AdminPass123")["access_token"]


def _profile_id(client, token):
    return client.get("/api/v1/phase02/profile",
                      headers=auth(token)).json()["profile_id"]


def _verify(client, admin_token, kind, profile_id):
    r = client.post(f"/api/v1/admin/verification/{kind}/{profile_id}",
                    headers=auth(admin_token), json={"decision": "verify"})
    assert r.status_code == 200, r.text


# ------------------------------------------------------------------ profile --
def test_student_profile_persistence_and_dashboard(client):
    data = register(client, _email("student"), role="STUDENT", name="Sara Student")
    token = data["access_token"]
    r = client.put("/api/v1/phase02/profile", headers=auth(token), json={
        "full_name": "Sara Ahmed", "phone": "0300-1234567",
        "timezone": "Asia/Karachi", "academic_level": "BS",
        "institution": "Punjab University", "goals": "Learn Python",
        "interests": ["Python", "Data Science"], "preferred_language": "Urdu"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["full_name"] == "Sara Ahmed" and body["academic_level"] == "BS"
    assert body["interests"] == ["Python", "Data Science"]
    assert body["avatar_url"] is None

    again = client.get("/api/v1/phase02/profile", headers=auth(token)).json()
    assert again["institution"] == "Punjab University"
    echo = client.put("/api/v1/phase02/profile", headers=auth(token), json=again)
    assert echo.status_code == 200, echo.text  # read-only fields ignored
    assert again["goals"] == "Learn Python" and again["phone"] == "0300-1234567"

    dash = client.get("/api/v1/phase02/dashboard", headers=auth(token)).json()
    assert dash["role"] == "STUDENT" and dash["academic_level"] == "BS"
    assert dash["courses"] == 0 and dash["assessments"] == 0
    assert dash["achievements"] == 0
    assert 0 < dash["profile_completion"] <= 100
    assert len(dash["learning_activity"]) == 6
    assert all(m["count"] == 0 for m in dash["learning_activity"])
    assert dash["recent_activity"] == []
    assert dash["unread_notifications"] == dash["notifications"]["unread"]


def test_teacher_profile_persistence_and_validation(client):
    data = register(client, _email("teacher"), role="TEACHER", name="Tariq Teacher")
    token = data["access_token"]
    r = client.put("/api/v1/phase02/profile", headers=auth(token), json={
        "headline": "Physics teacher", "bio": "Ten years of teaching.",
        "qualifications": "MPhil Physics", "expertise": "Mechanics, Optics",
        "hourly_price_pkr": 2500, "experience_years": 10,
        "languages": "English, Urdu", "teaching_mode": "HYBRID",
        "city": "Lahore", "subjects": ["Physics"], "skills": ["Problem solving"],
        "levels": ["BS"]})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["hourly_price_pkr"] == 2500
    assert body["expertise"] == "Mechanics, Optics"
    assert body["subjects"] == ["Physics"] and body["levels"] == ["BS"]
    assert body["verification_status"] == "PENDING"

    assert client.put("/api/v1/phase02/profile", headers=auth(token),
                      json={"hourly_price_pkr": -1}).status_code == 422
    assert client.put("/api/v1/phase02/profile", headers=auth(token),
                      json={"experience_years": -2}).status_code == 422
    assert client.put("/api/v1/phase02/profile", headers=auth(token),
                      json={"timezone": "Not/AZone"}).status_code == 400
    dash = client.get("/api/v1/phase02/dashboard", headers=auth(token)).json()
    assert dash["total_courses"] == 0 and dash["enrolled_students"] == 0
    assert dash["earnings_total_pkr"] == 0 and dash["earnings"]["is_sandbox"]
    assert "Sandbox" in dash["earnings"]["label"]
    assert len(dash["earnings_monthly"]) == 6


def test_researcher_and_psychologist_profile_persistence(client):
    researcher = register(client, _email("researcher"), role="RESEARCHER",
                          name="Rania Researcher")
    r = client.put("/api/v1/phase02/profile",
                   headers=auth(researcher["access_token"]), json={
                       "headline": "AI in education",
                       "institution": "Test University",
                       "publications": "Paper A (2024); Paper B (2025)",
                       "academic_background": "PhD Computer Science",
                       "research_interests": ["Adaptive learning"],
                       "expertise": "Learning analytics", "experience_years": 8})
    assert r.status_code == 200, r.text
    assert r.json()["publications"].startswith("Paper A")
    assert r.json()["academic_background"] == "PhD Computer Science"
    dash = client.get("/api/v1/phase02/dashboard",
                      headers=auth(researcher["access_token"])).json()
    assert dash["papers_count"] == 0 and dash["projects_count"] == 0
    assert dash["interests"] == ["Adaptive learning"]
    assert len(dash["mentorship_monthly"]) == 6

    psych = register(client, _email("psych"), role="PSYCHOLOGIST",
                     name="Dr Sana Psych")
    license_no = f"LIC-{uuid.uuid4().hex[:8]}"
    r = client.put("/api/v1/phase02/profile", headers=auth(psych["access_token"]),
                   json={"specialization": "Anxiety", "bio": "Clinical psychologist.",
                         "qualifications": "MS Clinical Psychology",
                         "license_number": license_no, "experience_years": 6,
                         "session_fee_pkr": 4000})
    assert r.status_code == 200, r.text
    assert r.json()["license_number"] == license_no  # own profile only
    assert r.json()["qualifications"] == "MS Clinical Psychology"
    dash = client.get("/api/v1/phase02/dashboard",
                      headers=auth(psych["access_token"])).json()
    assert dash["sessions_total"] == 0 and dash["upcoming_sessions"] == []
    assert dash["clients_count"] == 0 and dash["rating_avg"] is None


def test_cross_role_profile_fields_and_admin_endpoints_forbidden(client):
    student = register(client, _email("xstudent"), role="STUDENT")
    token = student["access_token"]
    for payload in ({"license_number": "LIC-1"}, {"hourly_price_pkr": 100},
                    {"publications": "x"}, {"session_fee_pkr": 100}):
        assert client.put("/api/v1/phase02/profile", headers=auth(token),
                          json=payload).status_code == 403, payload
    teacher = register(client, _email("xteacher"), role="TEACHER")
    assert client.put("/api/v1/phase02/profile",
                      headers=auth(teacher["access_token"]),
                      json={"license_number": "LIC-1"}).status_code == 403
    # Admin detail endpoints are admin-only.
    me = client.get("/api/v1/auth/me", headers=auth(token)).json()
    assert client.get(f"/api/v1/phase02/admin/users/{me['id']}",
                      headers=auth(token)).status_code == 403
    assert client.get("/api/v1/phase02/admin/verification/teacher/whatever",
                      headers=auth(token)).status_code == 403
    # Unauthenticated dashboard/profile are 401 (clear auth cookies first:
    # register/login set them and cookie auth is a supported fallback).
    client.cookies.clear()
    assert client.get("/api/v1/phase02/dashboard").status_code == 401
    assert client.get("/api/v1/phase02/profile").status_code == 401


# ------------------------------------------------------------ avatar/password --
def test_avatar_upload_validation_and_delete(client):
    data = register(client, _email("avatar"), role="STUDENT")
    token = data["access_token"]
    bad = client.post("/api/v1/auth/me/avatar", headers=auth(token),
                      files={"file": ("notes.txt", b"hello", "text/plain")})
    assert bad.status_code == 415, bad.text
    fake = client.post("/api/v1/auth/me/avatar", headers=auth(token),
                       files={"file": ("fake.png", b"not a png", "image/png")})
    assert fake.status_code == 415, fake.text

    ok = client.post("/api/v1/auth/me/avatar", headers=auth(token),
                     files={"file": ("me.png", PNG, "image/png")})
    assert ok.status_code == 200, ok.text
    assert ok.json()["avatar_url"].startswith("/api/v1/files/public/")
    profile = client.get("/api/v1/phase02/profile", headers=auth(token)).json()
    assert profile["avatar_url"] == ok.json()["avatar_url"]

    deleted = client.delete("/api/v1/phase02/avatar", headers=auth(token))
    assert deleted.status_code == 200 and deleted.json()["avatar_url"] is None
    profile = client.get("/api/v1/phase02/profile", headers=auth(token)).json()
    assert profile["avatar_url"] is None
    # Idempotent second delete.
    assert client.delete("/api/v1/phase02/avatar",
                         headers=auth(token)).status_code == 200


def test_change_password_revokes_refresh_tokens(client):
    email = _email("password")
    data = register(client, email, role="STUDENT", password="OldPass123")
    token, refresh = data["access_token"], data["refresh_token"]
    wrong = client.post("/api/v1/phase02/change-password", headers=auth(token),
                        json={"current_password": "WrongPass123",
                              "new_password": "NewPass456"})
    assert wrong.status_code == 400, wrong.text
    weak = client.post("/api/v1/phase02/change-password", headers=auth(token),
                       json={"current_password": "OldPass123",
                             "new_password": "onlyletters"})
    assert weak.status_code == 422, weak.text
    ok = client.post("/api/v1/phase02/change-password", headers=auth(token),
                     json={"current_password": "OldPass123",
                           "new_password": "NewPass456"})
    assert ok.status_code == 200, ok.text
    assert ok.json()["refresh_tokens_revoked"] >= 1
    # The pre-change refresh token is dead.
    assert client.post("/api/v1/auth/refresh",
                       json={"refresh_token": refresh}).status_code == 401
    assert client.post("/api/v1/auth/login", json={
        "email": email, "password": "OldPass123"}).status_code == 401
    assert client.post("/api/v1/auth/login", json={
        "email": email, "password": "NewPass456"}).status_code == 200


# --------------------------------------------------------------- availability --
def test_availability_save_sync_and_validation(client):
    from app.db.models import Availability
    from app.db.models_phase2 import PsychologistAvailability
    from app.db.session import SessionLocal
    from sqlalchemy import select

    slots = [{"weekday": 0, "start": "09:00", "end": "11:00"},
             {"weekday": 2, "start": "14:00", "end": "16:30"}]
    teacher = register(client, _email("avail-teacher"), role="TEACHER")
    token = teacher["access_token"]
    r = client.put("/api/v1/phase02/availability", headers=auth(token),
                   json={"slots": slots})
    assert r.status_code == 200, r.text
    assert [(s["weekday"], s["start"], s["end"]) for s in r.json()["items"]] == \
        [(0, "09:00", "11:00"), (2, "14:00", "16:30")]
    profile_id = _profile_id(client, token)
    with SessionLocal() as db:  # synced into the booking Availability table
        rows = db.scalars(select(Availability).where(
            Availability.teacher_id == profile_id)).all()
        assert len(rows) == 2
    # Replace-all semantics.
    client.put("/api/v1/phase02/availability", headers=auth(token),
               json=[{"weekday": 4, "start": "10:00", "end": "12:00"}])
    got = client.get("/api/v1/phase02/availability", headers=auth(token)).json()
    assert len(got["items"]) == 1 and got["items"][0]["weekday"] == 4

    psych = register(client, _email("avail-psych"), role="PSYCHOLOGIST")
    ptoken = psych["access_token"]
    assert client.put("/api/v1/phase02/availability", headers=auth(ptoken),
                      json={"slots": slots}).status_code == 200
    with SessionLocal() as db:
        rows = db.scalars(select(PsychologistAvailability).where(
            PsychologistAvailability.psychologist_id
            == _profile_id(client, ptoken))).all()
        assert len(rows) == 2
    profile = client.get("/api/v1/phase02/profile", headers=auth(ptoken)).json()
    assert len(profile["weekly_availability"]) == 2

    researcher = register(client, _email("avail-researcher"), role="RESEARCHER")
    rtoken = researcher["access_token"]
    assert client.put("/api/v1/phase02/availability", headers=auth(rtoken),
                      json={"slots": slots}).status_code == 200
    got = client.get("/api/v1/phase02/availability", headers=auth(rtoken)).json()
    assert len(got["items"]) == 2

    # Validation + RBAC.
    for bad in ([{"weekday": 0, "start": "11:00", "end": "09:00"}],
                [{"weekday": 7, "start": "09:00", "end": "10:00"}],
                [{"weekday": 0, "start": "9am", "end": "10:00"}]):
        assert client.put("/api/v1/phase02/availability", headers=auth(token),
                          json={"slots": bad}).status_code == 400, bad
    student = register(client, _email("avail-student"), role="STUDENT")
    assert client.get("/api/v1/phase02/availability",
                      headers=auth(student["access_token"])).status_code == 403
    assert client.put("/api/v1/phase02/availability",
                      headers=auth(student["access_token"]),
                      json={"slots": slots}).status_code == 403
    admin = _admin(client)
    assert client.get("/api/v1/phase02/availability",
                      headers=auth(admin)).status_code == 403


# ------------------------------------------------- verification + notifications --
def test_admin_reject_requires_reason_and_notifies(client):
    admin = _admin(client)
    psych = register(client, _email("reject-psych"), role="PSYCHOLOGIST")
    token = psych["access_token"]
    profile_id = _profile_id(client, token)

    no_reason = client.post(
        f"/api/v1/admin/verification/psychologist/{profile_id}",
        headers=auth(admin), json={"decision": "reject"})
    assert no_reason.status_code == 400, no_reason.text
    blank = client.post(
        f"/api/v1/admin/verification/psychologist/{profile_id}",
        headers=auth(admin), json={"decision": "reject", "note": "  "})
    assert blank.status_code == 400

    rejected = client.post(
        f"/api/v1/admin/verification/psychologist/{profile_id}",
        headers=auth(admin),
        json={"decision": "reject", "note": "License document unreadable"})
    assert rejected.status_code == 200, rejected.text
    profile = client.get("/api/v1/phase02/profile", headers=auth(token)).json()
    assert profile["verification_status"] == "REJECTED"
    assert profile["verification_note"] == "License document unreadable"
    notes = client.get("/api/v1/notifications", headers=auth(token)).json()
    assert any("License document unreadable" in n["body"]
               for n in notes["items"]), notes
    unread_before = notes["unread"]
    assert unread_before >= 1
    first = notes["items"][0]
    assert client.post(f"/api/v1/notifications/{first['id']}/read",
                       headers=auth(token)).status_code == 200
    after = client.get("/api/v1/notifications", headers=auth(token)).json()
    assert after["unread"] == unread_before - 1

    # Teacher-specific endpoint has the same rule.
    teacher = register(client, _email("reject-teacher"), role="TEACHER")
    teacher_profile = _profile_id(client, teacher["access_token"])
    assert client.post(f"/api/v1/admin/teachers/{teacher_profile}/verification",
                       headers=auth(admin),
                       json={"decision": "reject"}).status_code == 400
    assert client.post(f"/api/v1/admin/teachers/{teacher_profile}/verification",
                       headers=auth(admin),
                       json={"decision": "reject",
                             "note": "No credential uploaded"}).status_code == 200
    tnotes = client.get("/api/v1/notifications",
                        headers=auth(teacher["access_token"])).json()
    assert any("No credential uploaded" in n["body"] for n in tnotes["items"])

    # Approve path notifies too (researcher).
    researcher = register(client, _email("approve-researcher"), role="RESEARCHER")
    _verify(client, admin, "researcher",
            _profile_id(client, researcher["access_token"]))
    rnotes = client.get("/api/v1/notifications",
                        headers=auth(researcher["access_token"])).json()
    assert any(n["kind"] == "verification" and "VERIFIED" in n["body"]
               for n in rnotes["items"])


def test_mentorship_notifications_created_and_read(client):
    admin = _admin(client)
    researcher = register(client, _email("mentor"), role="RESEARCHER",
                          name="Mentor Maryam")
    rtoken = researcher["access_token"]
    researcher_profile = _profile_id(client, rtoken)
    _verify(client, admin, "researcher", researcher_profile)

    student = register(client, _email("mentee"), role="STUDENT", name="Mentee Ali")
    stoken = student["access_token"]
    created = client.post(
        f"/api/v1/researchers/{researcher_profile}/mentorship-requests",
        headers=auth(stoken),
        json={"topic": "Thesis topic selection", "message": "Please guide me."})
    assert created.status_code == 201, created.text
    rnotes = client.get("/api/v1/notifications", headers=auth(rtoken)).json()
    assert any(n["kind"] == "mentorship_request" for n in rnotes["items"])

    decided = client.post(
        f"/api/v1/researcher/me/mentorship-requests/{created.json()['id']}/decision",
        headers=auth(rtoken), json={"decision": "accept"})
    assert decided.status_code == 200, decided.text
    snotes = client.get("/api/v1/notifications", headers=auth(stoken)).json()
    assert any(n["kind"] == "mentorship_decision" for n in snotes["items"])
    assert client.post("/api/v1/notifications/read-all",
                       headers=auth(stoken)).status_code == 200
    assert client.get("/api/v1/notifications",
                      headers=auth(stoken)).json()["unread"] == 0


# ------------------------------------------------------------- admin detail --
def test_admin_verification_detail_and_audit(client):
    admin = _admin(client)
    teacher = register(client, _email("detail-teacher"), role="TEACHER",
                       name="Detail Teacher")
    ttoken = teacher["access_token"]
    upload = client.post("/api/v1/teachers/me/credentials?title=MPhil%20degree",
                         headers=auth(ttoken),
                         files={"file": ("degree.pdf", PDF, "application/pdf")})
    assert upload.status_code == 201, upload.text
    teacher_profile = _profile_id(client, ttoken)
    detail = client.get(f"/api/v1/phase02/admin/verification/teacher/{teacher_profile}",
                        headers=auth(admin))
    assert detail.status_code == 200, detail.text
    creds = detail.json()["credentials"]
    assert len(creds) == 1 and creds[0]["original_filename"] == "degree.pdf"
    assert "storage_key" not in creds[0]

    psych = register(client, _email("detail-psych"), role="PSYCHOLOGIST")
    license_no = f"LIC-{uuid.uuid4().hex[:8]}"
    client.put("/api/v1/phase02/profile", headers=auth(psych["access_token"]),
               json={"license_number": license_no,
                     "qualifications": "MS Clinical Psychology"})
    psych_profile = _profile_id(client, psych["access_token"])
    detail = client.get(
        f"/api/v1/phase02/admin/verification/psychologist/{psych_profile}",
        headers=auth(admin)).json()
    assert detail["license_number"] == license_no
    assert detail["qualifications"] == "MS Clinical Psychology"

    researcher = register(client, _email("detail-researcher"), role="RESEARCHER")
    client.put("/api/v1/phase02/profile", headers=auth(researcher["access_token"]),
               json={"publications": "Paper X", "academic_background": "MPhil CS",
                     "institution": "Test University"})
    detail = client.get(
        "/api/v1/phase02/admin/verification/researcher/"
        + _profile_id(client, researcher["access_token"]),
        headers=auth(admin)).json()
    assert detail["publications"] == "Paper X"
    assert detail["academic_background"] == "MPhil CS"

    audit_logs = client.get("/api/v1/admin/audit-logs?page_size=100",
                            headers=auth(admin)).json()
    viewed = [a for a in audit_logs["items"]
              if a["action"] == "admin.verification_detail_viewed"]
    assert {a["entity_id"] for a in viewed} >= {teacher_profile, psych_profile}

    assert client.get("/api/v1/phase02/admin/verification/bogus/x",
                      headers=auth(admin)).status_code == 404
    assert client.get("/api/v1/phase02/admin/users/nonexistent-id",
                      headers=auth(admin)).status_code == 404


def test_license_and_screening_privacy_regressions(client):
    admin = _admin(client)
    psych = register(client, _email("privacy-psych"), role="PSYCHOLOGIST",
                     name="Privacy Psychologist")
    license_no = f"SECRET-LIC-{uuid.uuid4().hex[:8]}"
    client.put("/api/v1/phase02/profile", headers=auth(psych["access_token"]),
               json={"license_number": license_no,
                     "qualifications": "MS Clinical Psychology",
                     "specialization": "Privacy testing"})
    psych_profile = _profile_id(client, psych["access_token"])
    _verify(client, admin, "psychologist", psych_profile)
    psych_user_id = client.get("/api/v1/auth/me",
                               headers=auth(psych["access_token"])).json()["id"]

    # License never in admin user list/detail, public list, or search.
    users = client.get("/api/v1/admin/users?q=Privacy%20Psychologist",
                       headers=auth(admin))
    assert license_no not in users.text
    detail = client.get(f"/api/v1/phase02/admin/users/{psych_user_id}",
                        headers=auth(admin))
    assert detail.status_code == 200 and license_no not in detail.text
    assert "license_number" not in detail.json()
    public = client.get("/api/v1/wellbeing/psychologists")
    assert license_no not in public.text
    found = client.get("/api/v1/phase02/search?q=Privacy",
                       headers=auth(admin))
    assert license_no not in found.text

    # Screening: student creates one; admin can never read it.
    student = register(client, _email("privacy-student"), role="STUDENT")
    stoken = student["access_token"]
    created = client.post("/api/v1/wellbeing/screening", headers=auth(stoken),
                          json={"instrument": "PHQ9", "consent": True,
                                "answers": [1, 1, 1, 1, 1, 1, 1, 1, 0]})
    assert created.status_code == 201, created.text
    student_id = client.get("/api/v1/auth/me", headers=auth(stoken)).json()["id"]
    assert client.get("/api/v1/wellbeing/screening/mine",
                      headers=auth(admin)).status_code == 403
    assert client.get(f"/api/v1/wellbeing/screening/students/{student_id}",
                      headers=auth(admin)).status_code == 403
    assert client.get("/api/v1/wellbeing/appointments/mine",
                      headers=auth(admin)).status_code == 403
    sdetail = client.get(f"/api/v1/phase02/admin/users/{student_id}",
                         headers=auth(admin))
    assert sdetail.status_code == 200
    assert "screening" not in sdetail.text.lower()
    assert "total_score" not in sdetail.text
    adash = client.get("/api/v1/phase02/dashboard", headers=auth(admin))
    assert "screening" not in adash.text.lower()


# --------------------------------------------------------- dashboard correctness --
def test_dashboard_stats_from_real_rows(client):
    from app.db.models import (Booking, BookingStatus, ListingStatus,
                               ServiceKind, TeacherService)
    from app.db.models_phase2 import (Badge, Enrollment,
                                      LearningActivityEvent, PaymentStatus,
                                      PaymentTransaction, ResearchDocument,
                                      ResearchProject, StudentBadge,
                                      WellbeingAppointment)
    from app.db.session import SessionLocal

    teacher = register(client, _email("stats-teacher"), role="TEACHER")
    student = register(client, _email("stats-student"), role="STUDENT")
    ttoken, stoken = teacher["access_token"], student["access_token"]
    teacher_profile = _profile_id(client, ttoken)
    student_id = client.get("/api/v1/auth/me", headers=auth(stoken)).json()["id"]
    now = datetime.now(timezone.utc)

    with SessionLocal() as db:
        course = TeacherService(
            teacher_id=teacher_profile, kind=ServiceKind.COURSE,
            title="Stats Course", description="A course for dashboard stats.",
            price_pkr=5000, duration_minutes=60, status=ListingStatus.APPROVED)
        db.add(course); db.flush()
        db.add(Enrollment(student_id=student_id, course_service_id=course.id))
        db.add(PaymentTransaction(
            payer_id=student_id, payee_teacher_id=teacher_profile,
            course_service_id=course.id, amount_pkr=5000, refunded_pkr=1000,
            status=PaymentStatus.PARTIALLY_REFUNDED, is_sandbox=True,
            provider="sandbox", provider_reference=f"p02-{uuid.uuid4().hex}"))
        booking = Booking(student_id=student_id, teacher_id=teacher_profile,
                          service_id=course.id, starts_at=now - timedelta(days=1),
                          ends_at=now - timedelta(days=1, hours=-1),
                          status=BookingStatus.COMPLETED, price_pkr_snapshot=5000)
        db.add(booking); db.flush()
        from app.db.models import Review
        db.add(Review(booking_id=booking.id, student_id=student_id,
                      teacher_id=teacher_profile, rating=4, comment="Good"))
        badge = Badge(code=f"p02-{uuid.uuid4().hex[:8]}", name="Stats Badge",
                      description="For tests")
        db.add(badge); db.flush()
        db.add(StudentBadge(student_id=student_id, badge_id=badge.id))
        for i in range(2):
            db.add(LearningActivityEvent(student_id=student_id,
                                         event_type="lesson_completed",
                                         entity_type="lesson",
                                         entity_id=f"lesson-{i}"))
        db.commit()

    tdash = client.get("/api/v1/phase02/dashboard", headers=auth(ttoken)).json()
    assert tdash["total_courses"] == 1 and tdash["enrolled_students"] == 1
    assert tdash["earnings_total_pkr"] == 4000  # 5000 - 1000 refunded
    assert tdash["earnings_monthly"][-1]["amount_pkr"] == 4000
    assert tdash["rating_avg"] == 4.0 and tdash["rating_count"] == 1
    assert tdash["recent_activity"]

    sdash = client.get("/api/v1/phase02/dashboard", headers=auth(stoken)).json()
    assert sdash["courses"] == 1 and sdash["achievements"] == 1
    # 2 learning events + 1 enrollment, all this month.
    assert sdash["learning_activity"][-1]["count"] == 3

    researcher = register(client, _email("stats-researcher"), role="RESEARCHER")
    rtoken = researcher["access_token"]
    researcher_id = client.get("/api/v1/auth/me", headers=auth(rtoken)).json()["id"]
    with SessionLocal() as db:
        project = ResearchProject(owner_id=researcher_id, title="Stats Project")
        db.add(project); db.flush()
        db.add(ResearchDocument(
            project_id=project.id, uploaded_by=researcher_id, title="Stats Paper",
            storage_key=f"p02-{uuid.uuid4().hex}.pdf",
            original_filename="paper.pdf", content_type="application/pdf",
            size_bytes=123))
        db.commit()
    rdash = client.get("/api/v1/phase02/dashboard", headers=auth(rtoken)).json()
    assert rdash["papers_count"] == 1 and rdash["projects_count"] == 1
    assert rdash["resources_count"] == 2

    psych = register(client, _email("stats-psych"), role="PSYCHOLOGIST")
    ptoken = psych["access_token"]
    psych_profile = _profile_id(client, ptoken)
    with SessionLocal() as db:
        db.add(WellbeingAppointment(
            student_id=student_id, psychologist_id=psych_profile,
            starts_at=now + timedelta(days=2), ends_at=now + timedelta(days=2, hours=1),
            reason="private reason"))
        db.commit()
    pdash = client.get("/api/v1/phase02/dashboard", headers=auth(ptoken)).json()
    assert pdash["sessions_total"] == 1 and pdash["clients_count"] == 1
    assert len(pdash["upcoming_sessions"]) == 1
    assert "private reason" not in str(pdash)

    admin = _admin(client)
    adash = client.get("/api/v1/phase02/dashboard", headers=auth(admin)).json()
    assert adash["role"] == "ADMIN"
    assert adash["students"] >= 1 and adash["teachers"] >= 1
    assert adash["researchers"] >= 1 and adash["psychologists"] >= 1
    assert adash["users_total"] == (adash["students"] + adash["teachers"]
                                    + adash["researchers"]
                                    + adash["psychologists"] + adash["admins"])
    assert adash["pending_verification"] >= 1
    assert adash["system_health"]["database"] == "ok"
    assert adash["system_health"]["uptime_seconds"] >= 0
    assert adash["verification_requests"]  # pending preview, no license
    assert "license" not in str(adash["verification_requests"]).lower()


# -------------------------------------------------------------------- search --
def test_role_scoped_search(client):
    admin = _admin(client)
    marker = uuid.uuid4().hex[:6]
    teacher = register(client, _email("search-teacher"), role="TEACHER",
                       name=f"Zubair{marker} Teacher")
    ttoken = teacher["access_token"]
    teacher_profile = _profile_id(client, ttoken)
    _verify(client, admin, "teacher", teacher_profile)
    created = client.post("/api/v1/teachers/me/services", headers=auth(ttoken),
                          json={"kind": "COURSE", "title": f"Algebra{marker} Course",
                                "description": "Algebra from scratch for students.",
                                "price_pkr": 3000, "duration_minutes": 60,
                                "total_sessions": 10})
    assert created.status_code == 201, created.text
    assert client.post(
        f"/api/v1/admin/listings/{created.json()['id']}/decision",
        headers=auth(admin), json={"decision": "approve"}).status_code == 200

    student = register(client, _email("search-student"), role="STUDENT",
                       name=f"Seeker{marker} Student")
    stoken = student["access_token"]
    results = client.get(f"/api/v1/phase02/search?q=Algebra{marker}",
                         headers=auth(stoken)).json()["items"]
    assert any(r["kind"] == "course" for r in results), results
    results = client.get(f"/api/v1/phase02/search?q=Zubair{marker}",
                         headers=auth(stoken)).json()["items"]
    assert any(r["kind"] == "teacher" for r in results), results
    # Student search never returns other students / admin user records.
    results = client.get(f"/api/v1/phase02/search?q=Seeker{marker}",
                         headers=auth(stoken)).json()["items"]
    assert results == []

    # Teacher finds own course; another teacher does not.
    own = client.get(f"/api/v1/phase02/search?q=Algebra{marker}",
                     headers=auth(ttoken)).json()["items"]
    assert any(r["kind"] == "course" for r in own)
    other = register(client, _email("search-other"), role="TEACHER")
    assert client.get(f"/api/v1/phase02/search?q=Algebra{marker}",
                      headers=auth(other["access_token"])).json()["items"] == []

    # Admin finds users by name; blank query is empty; limit respected.
    found = client.get(f"/api/v1/phase02/search?q=Zubair{marker}",
                       headers=auth(admin)).json()["items"]
    assert found and found[0]["kind"] == "user"
    assert client.get("/api/v1/phase02/search?q=",
                      headers=auth(admin)).json()["items"] == []
    many = client.get("/api/v1/phase02/search?q=a", headers=auth(admin)).json()["items"]
    assert len(many) <= 10


# ------------------------------------------------------------------ migration --
def _insert_legacy_row(conn, table, overrides):
    columns = conn.execute(f"PRAGMA table_info({table})").fetchall()
    values = {}
    for _cid, name, coltype, notnull, default, _pk in columns:
        if name in overrides:
            values[name] = overrides[name]
        elif notnull and default is None:
            upper = (coltype or "").upper()
            if "INT" in upper or "FLOAT" in upper or "REAL" in upper:
                values[name] = 0
            elif "BOOL" in upper:
                values[name] = 0
            elif "DATETIME" in upper or "DATE" in upper:
                values[name] = "2026-01-01 00:00:00"
            else:
                values[name] = "legacy"
    names = ", ".join(values)
    marks = ", ".join("?" for _ in values)
    conn.execute(f"INSERT INTO {table} ({names}) VALUES ({marks})",
                 list(values.values()))


def test_migration_upgrade_from_phase01_head_with_legacy_rows(tmp_path):
    backend = os.path.join(os.path.dirname(__file__), "..")
    db_path = tmp_path / "legacy.db"
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{db_path}"}

    def alembic(*args):
        result = subprocess.run([sys.executable, "-m", "alembic", *args],
                                cwd=backend, env=env, capture_output=True,
                                text=True)
        assert result.returncode == 0, result.stderr
        return result

    alembic("upgrade", "f1a2b3c4d5e6")
    conn = sqlite3.connect(db_path)
    _insert_legacy_row(conn, "users", {
        "id": "legacy-teacher-user", "email": "legacy@old.example",
        "full_name": "Legacy Teacher", "role": "TEACHER"})
    _insert_legacy_row(conn, "teacher_profiles", {
        "id": "legacy-teacher", "user_id": "legacy-teacher-user"})
    _insert_legacy_row(conn, "users", {
        "id": "legacy-psych-user", "email": "legacy-psych@old.example",
        "full_name": "Legacy Psych", "role": "PSYCHOLOGIST"})
    _insert_legacy_row(conn, "psychologist_profiles", {
        "id": "legacy-psych", "user_id": "legacy-psych-user"})
    _insert_legacy_row(conn, "users", {
        "id": "legacy-researcher-user", "email": "legacy-res@old.example",
        "full_name": "Legacy Researcher", "role": "RESEARCHER"})
    _insert_legacy_row(conn, "researcher_profiles", {
        "id": "legacy-researcher", "user_id": "legacy-researcher-user"})
    conn.commit(); conn.close()

    alembic("upgrade", "head")
    conn = sqlite3.connect(db_path)
    teacher_cols = {r[1] for r in conn.execute("PRAGMA table_info(teacher_profiles)")}
    assert {"hourly_price_pkr", "expertise"} <= teacher_cols
    researcher_cols = {r[1] for r in
                       conn.execute("PRAGMA table_info(researcher_profiles)")}
    assert {"publications", "academic_background",
            "weekly_availability"} <= researcher_cols
    psych_cols = {r[1] for r in
                  conn.execute("PRAGMA table_info(psychologist_profiles)")}
    assert {"qualifications", "verification_note",
            "weekly_availability"} <= psych_cols
    # Existing rows survive; new fields default safely.
    assert conn.execute("SELECT hourly_price_pkr, expertise FROM teacher_profiles "
                        "WHERE id='legacy-teacher'").fetchone() == (0, None)
    assert conn.execute("SELECT publications FROM researcher_profiles "
                        "WHERE id='legacy-researcher'").fetchone() == (None,)
    assert conn.execute("SELECT qualifications, verification_note FROM "
                        "psychologist_profiles WHERE id='legacy-psych'"
                        ).fetchone() == (None, None)
    conn.close()

    alembic("downgrade", "f1a2b3c4d5e6")
    conn = sqlite3.connect(db_path)
    teacher_cols = {r[1] for r in conn.execute("PRAGMA table_info(teacher_profiles)")}
    assert "hourly_price_pkr" not in teacher_cols
    conn.close()
    alembic("upgrade", "head")  # re-upgrade is clean too
