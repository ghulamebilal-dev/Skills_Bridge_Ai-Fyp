"""Teacher dashboard aggregation + announcements + admin Phase 2 extensions.
Teachers only ever see their own students; admin wellbeing oversight is
counts-only (no notes, no screening detail — enforced here by design)."""
import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.audit import audit, notify
from app.core.deps import get_current_user, require_roles
from app.db.models import (Booking, BookingStatus, ListingStatus, Review, Role,
                           ServiceKind, TeacherProfile, TeacherService,
                           TrialRequest, User)
from app.db.models_phase2 import (Announcement, Assessment, Challenge,
                                  Enrollment, EnrollmentStatus, MentorshipRequest,
                                  PaymentStatus, PaymentTransaction,
                                  ScreeningResult, WellbeingAppointment)
from app.db.session import get_db
from app.modules.learning.router import _course_progress, course_out
from app.schemas_phase2 import AnnouncementIn
from app.serializers import booking_out, service_out, trial_out

router = APIRouter(tags=["dashboards"])
teacher_only = require_roles(Role.TEACHER)
admin_only = require_roles(Role.ADMIN)


def _aware(dt):
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


@router.get("/teachers/me/dashboard")
def teacher_dashboard(db: Session = Depends(get_db), user: User = Depends(teacher_only)):
    profile = user.teacher_profile
    if profile is None:
        raise HTTPException(404, "Teacher profile not found")
    checks = {
        "headline": bool(profile.headline), "bio": bool(profile.bio),
        "qualifications": bool(profile.qualifications),
        "subjects": bool(profile.subjects), "levels": bool(profile.levels),
        "availability": bool(profile.availability),
        "services": bool(profile.services),
        "credentials": bool(profile.credentials),
        "avatar": bool(user.avatar_key),
    }
    completion = round(100 * sum(checks.values()) / len(checks))
    bookings = db.scalars(select(Booking).where(Booking.teacher_id == profile.id)
                          .order_by(Booking.starts_at.desc())).all()
    trials = db.scalars(select(TrialRequest).where(TrialRequest.teacher_id == profile.id)
                        .order_by(TrialRequest.starts_at.desc())).all()
    now = datetime.now(timezone.utc)
    upcoming = sorted([b for b in bookings if _aware(b.starts_at) > now
                       and b.status in (BookingStatus.PENDING, BookingStatus.CONFIRMED)],
                      key=lambda b: b.starts_at)
    # Own students only: from own bookings, trials and course enrollments.
    student_ids = {b.student_id for b in bookings} | {t.student_id for t in trials}
    my_courses = [s for s in profile.services if s.kind == ServiceKind.COURSE]
    enrollments = db.scalars(select(Enrollment).where(
        Enrollment.course_service_id.in_([c.id for c in my_courses]) if my_courses
        else Enrollment.id.is_(None),
        Enrollment.status != EnrollmentStatus.CANCELLED)).all()
    student_ids |= {e.student_id for e in enrollments}
    students = []
    for sid in student_ids:
        student = db.get(User, sid)
        if not student:
            continue
        course_progress = [
            {"course_id": e.course_service_id,
             "progress": _course_progress(db, sid, e.course_service_id)}
            for e in enrollments if e.student_id == sid]
        students.append({"student_id": sid, "full_name": student.full_name,
                         "course_progress": course_progress})
    reviews = db.scalars(select(Review).where(Review.teacher_id == profile.id)
                         .order_by(Review.created_at.desc()).limit(20)).all()
    txns = db.scalars(select(PaymentTransaction).where(
        PaymentTransaction.payee_teacher_id == profile.id)).all()
    earned = sum(t.amount_pkr - t.refunded_pkr for t in txns
                 if t.status in (PaymentStatus.SUCCEEDED, PaymentStatus.PARTIALLY_REFUNDED))
    mentorships = db.scalars(select(MentorshipRequest).where(
        MentorshipRequest.mentor_teacher_id == profile.id)).all()
    return {
        "profile_completion_percent": completion,
        "profile_checks": checks,
        "verification_status": profile.verification_status.value,
        "rating_avg": round(profile.rating_avg, 2), "rating_count": profile.rating_count,
        "services": [service_out(s, include_moderation=True) for s in profile.services],
        "courses": [course_out(db, c, user) for c in my_courses],
        "booking_calendar": [booking_out(b) for b in sorted(bookings, key=lambda b: b.starts_at)],
        "upcoming_sessions": [booking_out(b) for b in upcoming],
        "trial_requests": [trial_out(t, student_name=(db.get(User, t.student_id).full_name
                                                      if db.get(User, t.student_id) else None))
                           for t in trials],
        "students": students,
        "enrolment_overview": {"total_enrollments": len(enrollments),
                               "active": sum(1 for e in enrollments
                                             if e.status == EnrollmentStatus.ACTIVE),
                               "completed": sum(1 for e in enrollments
                                                if e.status == EnrollmentStatus.COMPLETED)},
        "reviews": [{"rating": r.rating, "comment": r.comment,
                     "created_at": r.created_at.isoformat()} for r in reviews],
        "earnings": {"sandbox_earned_pkr": earned,
                     "transactions": len(txns),
                     "label": "Sandbox transactions only — no real payouts yet."},
        "mentorship_requests": len(mentorships),
    }


@router.get("/announcements")
def list_announcements(db: Session = Depends(get_db),
                       user: User = Depends(get_current_user)):
    rows = db.scalars(select(Announcement).where(Announcement.is_active.is_(True))
                      .order_by(Announcement.created_at.desc())).all()
    return {"items": [{"id": a.id, "title": a.title, "body": a.body,
                       "created_at": a.created_at.isoformat()}
                      for a in rows
                      if a.audience_role is None or a.audience_role == user.role.value]}


# ------------------------------------------------------------ admin Phase 2 ---
@router.get("/admin/phase2-overview")
def admin_phase2_overview(db: Session = Depends(get_db), admin: User = Depends(admin_only)):
    def count(model, *where):
        return int(db.scalar(select(func.count()).select_from(model).where(*where)) or 0)
    txns = db.scalars(select(PaymentTransaction)).all()
    return {
        "courses": count(TeacherService, TeacherService.kind == ServiceKind.COURSE),
        "courses_pending_review": count(
            TeacherService, TeacherService.kind == ServiceKind.COURSE,
            TeacherService.status == ListingStatus.PENDING_REVIEW),
        "enrollments": count(Enrollment),
        "assessments": count(Assessment),
        "assessments_published": count(Assessment, Assessment.is_published.is_(True)),
        "mentorships": count(MentorshipRequest),
        "challenges": count(Challenge),
        "sandbox_transactions": len(txns),
        "sandbox_volume_pkr": sum(t.amount_pkr - t.refunded_pkr for t in txns
                                  if t.status in (PaymentStatus.SUCCEEDED,
                                                  PaymentStatus.PARTIALLY_REFUNDED)),
        # Wellbeing oversight is aggregate-only: no notes, no scores, no answers.
        "wellbeing": {
            "appointments_total": count(WellbeingAppointment),
            "screenings_total": count(ScreeningResult),
            "privacy_note": "Counts only. Consultation notes and screening "
                            "details are not accessible to admins.",
        },
    }


@router.get("/admin/transactions")
def admin_transactions(db: Session = Depends(get_db), admin: User = Depends(admin_only)):
    from app.modules.payments.router import txn_out
    rows = db.scalars(select(PaymentTransaction)
                      .order_by(PaymentTransaction.created_at.desc()).limit(200)).all()
    return {"items": [txn_out(t) for t in rows]}


@router.post("/admin/announcements", status_code=201)
def create_announcement(payload: AnnouncementIn, db: Session = Depends(get_db),
                        admin: User = Depends(admin_only)):
    if payload.audience_role and payload.audience_role not in (
            "STUDENT", "TEACHER", "PSYCHOLOGIST", "RESEARCHER", "ADMIN"):
        raise HTTPException(400, "Invalid audience_role")
    announcement = Announcement(created_by=admin.id, **payload.model_dump())
    db.add(announcement); db.flush()
    recipients = db.scalars(select(User).where(
        User.status == "ACTIVE",
        *([User.role == payload.audience_role] if payload.audience_role else []))).all()
    notified = 0
    for recipient in recipients:
        if recipient.id != admin.id:
            notify(db, recipient.id, "announcement", payload.title, payload.body, "/notifications")
            notified += 1
    audit(db, admin, "announcement.create", "announcement", announcement.id,
          f"{notified} recipients")
    db.commit(); db.refresh(announcement)
    return {"id": announcement.id, "recipients_notified": notified}


@router.post("/admin/assessments/{assessment_id}/unpublish")
def admin_unpublish_assessment(assessment_id: str, db: Session = Depends(get_db),
                               admin: User = Depends(admin_only)):
    assessment = db.get(Assessment, assessment_id)
    if assessment is None:
        raise HTTPException(404, "Assessment not found")
    assessment.is_published = False
    audit(db, admin, "assessment.admin_unpublish", "assessment", assessment.id)
    db.commit()
    return {"id": assessment.id, "is_published": False}


@router.post("/admin/challenges/{challenge_id}/toggle")
def admin_toggle_challenge(challenge_id: str, db: Session = Depends(get_db),
                           admin: User = Depends(admin_only)):
    challenge = db.get(Challenge, challenge_id)
    if challenge is None:
        raise HTTPException(404, "Challenge not found")
    challenge.is_active = not challenge.is_active
    audit(db, admin, "challenge.toggle", "challenge", challenge.id, str(challenge.is_active))
    db.commit()
    return {"id": challenge.id, "is_active": challenge.is_active}
