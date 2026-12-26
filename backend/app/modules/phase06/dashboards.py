"""Phase 06 LMS dashboard aggregates (student / teacher / admin).
Every number is a real DB aggregate; learning hours = valid Phase 05 study
sessions + completed lesson durations (documented in PHASE06_API.md)."""
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.deps import get_current_user, require_roles
from app.db.models import ListingStatus, Report, Role, ServiceKind, TeacherService, User
from app.db.models_phase05 import StudySession
from app.db.models_phase06 import (Assignment, AssignmentSubmission,
                                   AttendanceRecord, CourseCategory,
                                   CourseCertificate, LiveClass)
from app.db.models_phase2 import (Assessment, AssessmentAttempt, AttemptStatus,
                                  Enrollment, EnrollmentStatus, Lesson,
                                  LessonProgress, XpEvent)
from app.db.session import get_db
from app.modules.phase06.common import (attendance_percent, course_out,
                                        get_course, iso, now, progress_out,
                                        require_owner_or_admin, teacher_profile)
from app.modules.phase06.live import computed_state, live_out
from app.modules.phase06.work import assignment_out, attempt_out, display_status

router = APIRouter(prefix="/lms", tags=["lms-dashboards"])
student_only = require_roles(Role.STUDENT)
teacher_only = require_roles(Role.TEACHER)
admin_only = require_roles(Role.ADMIN)


def _learning_minutes(db: Session, student_id: str) -> dict:
    study = int(db.scalar(select(func.coalesce(func.sum(
        StudySession.duration_minutes), 0)).where(
        StudySession.student_id == student_id,
        StudySession.is_valid.is_(True))) or 0)
    lesson_minutes = int(db.scalar(
        select(func.coalesce(func.sum(Lesson.duration_minutes), 0))
        .join(LessonProgress, LessonProgress.lesson_id == Lesson.id)
        .where(LessonProgress.student_id == student_id,
               LessonProgress.completed.is_(True))) or 0)
    return {"study_session_minutes": study,
            "completed_lesson_minutes": lesson_minutes,
            "total_minutes": study + lesson_minutes,
            "total_hours": round((study + lesson_minutes) / 60, 2),
            "method": "valid Phase 05 study sessions + durations of "
                      "completed lessons"}


@router.get("/dashboard/student")
def student_dashboard(db: Session = Depends(get_db),
                      user: User = Depends(student_only)):
    enrollments = db.scalars(select(Enrollment).where(
        Enrollment.student_id == user.id,
        Enrollment.status != EnrollmentStatus.CANCELLED)).all()
    active = [e for e in enrollments if e.status == EnrollmentStatus.ACTIVE]
    completed = [e for e in enrollments
                 if e.status == EnrollmentStatus.COMPLETED]
    pending_payment = [e for e in enrollments
                       if e.status == EnrollmentStatus.PENDING_PAYMENT]
    progresses = []
    continue_learning = []
    for enr in active + completed:
        course = db.get(TeacherService, enr.course_service_id)
        if course is None:
            continue
        prog = progress_out(db, user.id, course.id)
        progresses.append(prog["percent"])
        if enr.status == EnrollmentStatus.ACTIVE:
            continue_learning.append({
                "course": course_out(db, course, user), "progress": prog,
                "last_lesson_id": enr.last_lesson_id,
                "last_accessed_at": iso(enr.last_accessed_at)})
    continue_learning.sort(key=lambda i: i["last_accessed_at"] or "",
                           reverse=True)
    course_ids = [e.course_service_id for e in active + completed]
    upcoming = []
    if course_ids:
        for live in db.scalars(select(LiveClass).where(
                LiveClass.course_service_id.in_(course_ids))
                .order_by(LiveClass.starts_at)).all():
            if computed_state(live) in ("scheduled", "live_window"):
                upcoming.append(live_out(db, live, user))
    pending_assignments = []
    if course_ids:
        for a in db.scalars(select(Assignment).where(
                Assignment.course_service_id.in_(course_ids),
                Assignment.status == "published")
                .order_by(Assignment.deadline)).all():
            sub = db.scalar(select(AssignmentSubmission).where(
                AssignmentSubmission.assignment_id == a.id,
                AssignmentSubmission.student_id == user.id))
            if display_status(sub) in ("pending", "revision_required"):
                course = db.get(TeacherService, a.course_service_id)
                item = assignment_out(a, sub, include_submission=True)
                item["course_title"] = course.title if course else None
                pending_assignments.append(item)
    recent_quizzes = []
    for attempt in db.scalars(select(AssessmentAttempt).where(
            AssessmentAttempt.student_id == user.id,
            AssessmentAttempt.status == AttemptStatus.SUBMITTED)
            .order_by(AssessmentAttempt.submitted_at.desc()).limit(10)).all():
        quiz = db.get(Assessment, attempt.assessment_id)
        if quiz and quiz.course_service_id:
            recent_quizzes.append(attempt_out(db, attempt, user))
    total_xp = int(db.scalar(select(func.coalesce(func.sum(XpEvent.points), 0))
                             .where(XpEvent.student_id == user.id)) or 0)
    attendance_rows = db.scalars(select(AttendanceRecord).where(
        AttendanceRecord.student_id == user.id)).all()
    counted = [r for r in attendance_rows if r.status != "excused"]
    attended = [r for r in counted if r.status in ("present", "late")]
    certificates = db.scalars(select(CourseCertificate).where(
        CourseCertificate.student_id == user.id,
        CourseCertificate.status == "valid")).all()
    return {
        "enrolled_courses": len(active) + len(completed),
        "in_progress_courses": len(active),
        "completed_courses": len(completed),
        "pending_payment_courses": len(pending_payment),
        "overall_progress_percent": (round(sum(progresses) / len(progresses), 1)
                                     if progresses else 0),
        "learning_time": _learning_minutes(db, user.id),
        "total_xp": total_xp,
        "upcoming_live_classes": upcoming[:10],
        "pending_assignments": pending_assignments[:10],
        "recent_quiz_results": recent_quizzes,
        "attendance": {
            "percent": (round(100 * len(attended) / len(counted), 1)
                        if counted else None),
            "marked": len(attendance_rows), "attended": len(attended)},
        "certificates": len(certificates),
        "continue_learning": continue_learning[:5],
    }


def _course_analytics(db: Session, course: TeacherService) -> dict:
    enrollments = db.scalars(select(Enrollment).where(
        Enrollment.course_service_id == course.id,
        Enrollment.status != EnrollmentStatus.CANCELLED)).all()
    active_completed = [e for e in enrollments if e.status in (
        EnrollmentStatus.ACTIVE, EnrollmentStatus.COMPLETED)]
    completed = [e for e in enrollments
                 if e.status == EnrollmentStatus.COMPLETED]
    quiz_ids = list(db.scalars(select(Assessment.id).where(
        Assessment.course_service_id == course.id,
        Assessment.is_practice.is_(False))).all())
    percents = []
    if quiz_ids:
        percents = [p for p in db.scalars(select(AssessmentAttempt.percent).where(
            AssessmentAttempt.assessment_id.in_(quiz_ids),
            AssessmentAttempt.status == AttemptStatus.SUBMITTED)).all()
            if p is not None]
    live_ids = list(db.scalars(select(LiveClass.id).where(
        LiveClass.course_service_id == course.id)).all())
    att_percent = None
    if live_ids:
        rows = db.scalars(select(AttendanceRecord).where(
            AttendanceRecord.live_class_id.in_(live_ids))).all()
        counted = [r for r in rows if r.status != "excused"]
        if counted:
            att_percent = round(100 * sum(
                1 for r in counted if r.status in ("present", "late"))
                / len(counted), 1)
    return {
        "course_id": course.id, "title": course.title,
        "lms_status": course_out(db, course)["lms_status"],
        "enrollments": len(active_completed),
        "pending_payment": sum(1 for e in enrollments
                               if e.status == EnrollmentStatus.PENDING_PAYMENT),
        "completed": len(completed),
        "completion_rate_percent": (
            round(100 * len(completed) / len(active_completed), 1)
            if active_completed else None),
        "average_quiz_percent": (round(sum(percents) / len(percents), 1)
                                 if percents else None),
        "attendance_percent": att_percent,
    }


@router.get("/courses/{course_id}/analytics")
def course_analytics(course_id: str, db: Session = Depends(get_db),
                     user: User = Depends(get_current_user)):
    course = get_course(db, course_id)
    require_owner_or_admin(course, user)
    return _course_analytics(db, course)


@router.get("/dashboard/teacher")
def teacher_dashboard(db: Session = Depends(get_db),
                      user: User = Depends(teacher_only)):
    profile = teacher_profile(db, user)
    courses = db.scalars(select(TeacherService).where(
        TeacherService.teacher_id == profile.id,
        TeacherService.kind == ServiceKind.COURSE)).all()
    course_ids = [c.id for c in courses]
    published = [c for c in courses if c.status == ListingStatus.APPROVED]
    enrolled_students = set()
    if course_ids:
        enrolled_students = set(db.scalars(select(Enrollment.student_id).where(
            Enrollment.course_service_id.in_(course_ids),
            Enrollment.status.in_((EnrollmentStatus.ACTIVE,
                                   EnrollmentStatus.COMPLETED)))).all())
    upcoming = [live_out(db, live, user) for live in db.scalars(
        select(LiveClass).where(LiveClass.host_user_id == user.id)
        .order_by(LiveClass.starts_at)).all()
        if computed_state(live) in ("scheduled", "live_window")]
    pending_evaluations = 0
    if course_ids:
        assignment_ids = list(db.scalars(select(Assignment.id).where(
            Assignment.course_service_id.in_(course_ids))).all())
        if assignment_ids:
            pending_evaluations = int(db.scalar(
                select(func.count()).select_from(AssignmentSubmission).where(
                    AssignmentSubmission.assignment_id.in_(assignment_ids),
                    AssignmentSubmission.status.in_(
                        ("submitted", "under_review")))) or 0)
    pending_quiz_grading = 0
    if course_ids:
        quiz_ids = list(db.scalars(select(Assessment.id).where(
            Assessment.course_service_id.in_(course_ids))).all())
        if quiz_ids:
            pending_quiz_grading = int(db.scalar(
                select(func.count()).select_from(AssessmentAttempt).where(
                    AssessmentAttempt.assessment_id.in_(quiz_ids),
                    AssessmentAttempt.grading_status == "pending_manual")) or 0)
    return {
        "published_courses": len(published),
        "total_courses": len(courses),
        "courses_by_status": {
            status: sum(1 for c in courses
                        if course_out(db, c)["lms_status"] == status)
            for status in ("draft", "pending_approval", "published",
                           "rejected", "suspended", "archived")},
        "enrolled_students": len(enrolled_students),
        "upcoming_live_classes": upcoming[:10],
        "pending_assignment_evaluations": pending_evaluations,
        "pending_quiz_grading": pending_quiz_grading,
        "per_course": [_course_analytics(db, c) for c in courses],
    }


@router.get("/dashboard/admin")
def admin_dashboard(db: Session = Depends(get_db),
                    admin: User = Depends(admin_only)):
    courses = db.scalars(select(TeacherService).where(
        TeacherService.kind == ServiceKind.COURSE)).all()
    review_queue = [course_out(db, c, admin) for c in courses
                    if c.status == ListingStatus.PENDING_REVIEW]
    enrollments = db.scalars(select(Enrollment)).all()
    assignments = db.scalars(select(Assignment)).all()
    live_classes = db.scalars(select(LiveClass)).all()
    certificates = db.scalars(select(CourseCertificate)).all()
    reports = db.scalars(select(Report).where(Report.target_type.in_(
        ("discussion_thread", "discussion_reply", "course_announcement",
         "course")))).all()
    lessons_completed = int(db.scalar(
        select(func.count()).select_from(LessonProgress).where(
            LessonProgress.completed.is_(True))) or 0)
    quiz_attempts = db.scalars(select(AssessmentAttempt).where(
        AssessmentAttempt.status == AttemptStatus.SUBMITTED)).all()
    course_quiz_attempts = []
    for attempt in quiz_attempts:
        quiz = db.get(Assessment, attempt.assessment_id)
        if quiz and quiz.course_service_id:
            course_quiz_attempts.append(attempt)
    return {
        "moderation_enabled": get_settings().course_moderation_enabled,
        "course_review_queue": review_queue,
        "courses_by_status": {
            status: sum(1 for c in courses
                        if course_out(db, c)["lms_status"] == status)
            for status in ("draft", "pending_approval", "published",
                           "rejected", "suspended", "archived")},
        "categories": int(db.scalar(select(func.count()).select_from(
            CourseCategory)) or 0),
        "enrollments": {
            "total": len([e for e in enrollments
                          if e.status != EnrollmentStatus.CANCELLED]),
            "active": sum(1 for e in enrollments
                          if e.status == EnrollmentStatus.ACTIVE),
            "completed": sum(1 for e in enrollments
                             if e.status == EnrollmentStatus.COMPLETED),
            "pending_payment": sum(
                1 for e in enrollments
                if e.status == EnrollmentStatus.PENDING_PAYMENT)},
        "reported_content": {
            "open": sum(1 for r in reports if r.status.value == "OPEN"),
            "total": len(reports)},
        "assignments": {
            "total": len(assignments),
            "published": sum(1 for a in assignments if a.status == "published"),
            "submissions": int(db.scalar(select(func.count()).select_from(
                AssignmentSubmission)) or 0),
            "pending_evaluation": int(db.scalar(
                select(func.count()).select_from(AssignmentSubmission).where(
                    AssignmentSubmission.status.in_(
                        ("submitted", "under_review")))) or 0)},
        "live_classes": {
            "total": len(live_classes),
            "upcoming": sum(1 for live in live_classes
                            if computed_state(live) in ("scheduled", "live_window")),
            "cancelled": sum(1 for live in live_classes if live.cancelled_at)},
        "certificates": {
            "total": len(certificates),
            "valid": sum(1 for c in certificates if c.status == "valid"),
            "revoked": sum(1 for c in certificates if c.status == "revoked")},
        "learning_analytics": {
            "lessons_completed": lessons_completed,
            "course_quiz_attempts": len(course_quiz_attempts),
            "course_completions": sum(
                1 for e in enrollments
                if e.status == EnrollmentStatus.COMPLETED)},
    }
