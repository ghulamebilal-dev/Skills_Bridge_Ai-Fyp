"""Learning ecosystem: student dashboard data, goals, courses, assessments,
adaptive-learning baseline, learning paths and gamification."""
import json
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.audit import audit, notify
from app.core.deps import get_current_user, optional_user, require_roles
from app.core.phase2 import (award_xp, baseline_teacher_recommendations,
                             current_streak, ensure_gamification_catalog,
                             level_for_xp, log_activity, rate_limit, total_xp,
                             _grant_badge)
from app.core.storage import DOCUMENT_TYPES, get_storage, validate_upload
from app.db.models import (AccountStatus, Booking, BookingStatus,
                           ListingStatus, Notification, Role, ServiceKind,
                           StudentProfile, TeacherProfile, TeacherService,
                           TrialRequest, User, VerificationStatus)
from app.db.models_phase2 import (Assessment, AssessmentAttempt,
                                  AssessmentQuestion, AssessmentResponse,
                                  AttemptStatus, Badge, Challenge,
                                  ChallengeCompletion, CourseModule, Difficulty,
                                  Enrollment, EnrollmentStatus,
                                  GamificationGoal, GoalStatus, KnowledgeGap,
                                  LearningGoal, Lesson, LessonMaterial,
                                  LessonProgress, PaymentStatus,
                                  PaymentTransaction, StudentBadge, XpEvent)
from app.db.session import get_db
from app.schemas_phase2 import (AssessmentIn, GamificationGoalIn,
                                LearningGoalIn, LearningGoalUpdateIn, LessonIn,
                                ModuleIn, QuestionIn, StudentPreferencesIn,
                                SubmitAttemptIn)
from app.serializers import booking_out, service_out, trial_out

router = APIRouter(tags=["learning"])
student_only = require_roles(Role.STUDENT)
teacher_only = require_roles(Role.TEACHER)


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _student_profile(db: Session, user: User) -> StudentProfile:
    profile = user.student_profile
    if profile is None:
        profile = StudentProfile(user_id=user.id)
        db.add(profile); db.flush()
    return profile


def _teacher_profile(db: Session, user: User) -> TeacherProfile:
    profile = user.teacher_profile
    if profile is None:
        raise HTTPException(404, "Teacher profile not found")
    return profile


def _course(db: Session, course_id: str) -> TeacherService:
    course = db.get(TeacherService, course_id)
    if course is None or course.kind != ServiceKind.COURSE:
        raise HTTPException(404, "Course not found")
    return course


def _is_course_owner(db: Session, course: TeacherService, user: User | None) -> bool:
    return bool(user and course.teacher and course.teacher.user_id == user.id)


def _enrollment(db: Session, student_id: str, course_id: str) -> Enrollment | None:
    """Access-granting enrollment only: PENDING_PAYMENT (paid course not
    yet paid via sandbox checkout) grants no content access."""
    return db.scalar(select(Enrollment).where(
        Enrollment.student_id == student_id,
        Enrollment.course_service_id == course_id,
        Enrollment.status.in_((EnrollmentStatus.ACTIVE,
                               EnrollmentStatus.COMPLETED))))


def _enrollment_any(db: Session, student_id: str, course_id: str) -> Enrollment | None:
    return db.scalar(select(Enrollment).where(
        Enrollment.student_id == student_id,
        Enrollment.course_service_id == course_id,
        Enrollment.status != EnrollmentStatus.CANCELLED))


def _course_lessons(db: Session, course_id: str) -> list[Lesson]:
    return list(db.scalars(
        select(Lesson).join(CourseModule, Lesson.module_id == CourseModule.id)
        .where(CourseModule.course_service_id == course_id)
        .order_by(CourseModule.sort_order, Lesson.sort_order)).all())


def _course_progress(db: Session, student_id: str, course_id: str) -> dict:
    lessons = _course_lessons(db, course_id)
    if not lessons:
        return {"total_lessons": 0, "completed_lessons": 0, "percent": 0,
                "next_lesson_id": None}
    done = set(db.scalars(select(LessonProgress.lesson_id).where(
        LessonProgress.student_id == student_id,
        LessonProgress.lesson_id.in_([l.id for l in lessons]),
        LessonProgress.completed.is_(True))).all())
    nxt = next((l.id for l in lessons if l.id not in done), None)
    return {"total_lessons": len(lessons), "completed_lessons": len(done),
            "percent": round(100 * len(done) / len(lessons), 1),
            "next_lesson_id": nxt}


def course_out(db: Session, course: TeacherService, user: User | None = None) -> dict:
    owner_or_admin = bool(user and (user.role == Role.ADMIN or _is_course_owner(db, course, user)))
    data = service_out(course, include_moderation=owner_or_admin)
    data["teacher_name"] = course.teacher.user.full_name if course.teacher else None
    data["teacher_user_id"] = course.teacher.user_id if course.teacher else None
    data["enrolled_count"] = int(db.scalar(select(func.count()).select_from(Enrollment).where(
        Enrollment.course_service_id == course.id,
        Enrollment.status.in_((EnrollmentStatus.ACTIVE,
                               EnrollmentStatus.COMPLETED)))) or 0)
    data["lessons_count"] = len(_course_lessons(db, course.id))
    if user and user.role == Role.STUDENT:
        enr = _enrollment(db, user.id, course.id)
        any_enr = _enrollment_any(db, user.id, course.id)
        data["enrolled"] = enr is not None
        data["enrollment_status"] = any_enr.status.value if any_enr else None
        if enr:
            data["progress"] = _course_progress(db, user.id, course.id)
    return data


# ------------------------------------------------------- student dashboard ---
@router.get("/students/me/dashboard")
def student_dashboard(db: Session = Depends(get_db), user: User = Depends(student_only)):
    profile = _student_profile(db, user)
    now = datetime.now(timezone.utc)
    bookings = db.scalars(select(Booking).where(Booking.student_id == user.id)
                          .order_by(Booking.starts_at.desc()).limit(20)).all()
    trials = db.scalars(select(TrialRequest).where(TrialRequest.student_id == user.id)
                        .order_by(TrialRequest.starts_at.desc()).limit(20)).all()
    enrollments = db.scalars(select(Enrollment).where(
        Enrollment.student_id == user.id,
        Enrollment.status != EnrollmentStatus.CANCELLED)).all()
    courses = []
    for enr in enrollments:
        course = db.get(TeacherService, enr.course_service_id)
        if course:
            item = course_out(db, course, user)
            item["enrollment_status"] = enr.status.value
            courses.append(item)
    attempts = db.scalars(select(AssessmentAttempt).where(
        AssessmentAttempt.student_id == user.id,
        AssessmentAttempt.status == AttemptStatus.SUBMITTED)
        .order_by(AssessmentAttempt.submitted_at.desc()).limit(10)).all()
    upcoming = [b for b in bookings if _aware(b.starts_at) > now
                and b.status in (BookingStatus.PENDING, BookingStatus.CONFIRMED)]
    unread = int(db.scalar(select(func.count()).select_from(Notification).where(
        Notification.user_id == user.id, Notification.is_read.is_(False))) or 0)
    xp = total_xp(db, user.id)
    recommendations = baseline_teacher_recommendations(db, user, limit=4)
    db.commit()  # persist recommendation records
    return {
        "profile": {
            "full_name": user.full_name, "email": user.email,
            "academic_level": profile.academic_level, "institution": profile.institution,
            "subjects_interests": json.loads(profile.subjects_interests or "[]"),
            "preferred_language": profile.preferred_language,
            "budget_min_pkr": profile.budget_min_pkr, "budget_max_pkr": profile.budget_max_pkr,
            "weekly_availability": json.loads(profile.weekly_availability or "[]"),
            "leaderboard_opt_in": profile.leaderboard_opt_in,
            "calm_mode": profile.calm_mode,
        },
        "goals": [goal_out(g) for g in db.scalars(select(LearningGoal).where(
            LearningGoal.student_id == user.id).order_by(LearningGoal.created_at.desc())).all()],
        "bookings": [booking_out(b) for b in bookings],
        "trial_history": [trial_out(t, teacher_name=(db.get(TeacherProfile, t.teacher_id).user.full_name
                                                     if db.get(TeacherProfile, t.teacher_id) else None))
                          for t in trials],
        "enrolled_courses": courses,
        "upcoming_classes": [booking_out(b) for b in sorted(upcoming, key=lambda b: b.starts_at)],
        "recent_assessments": [attempt_out(db, a) for a in attempts],
        "gamification": {**level_for_xp(xp), "streak_days": current_streak(db, user.id)},
        "achievements": [badge_out(sb) for sb in db.scalars(
            select(StudentBadge).where(StudentBadge.student_id == user.id)
            .order_by(StudentBadge.awarded_at.desc())).all()],
        "unread_notifications": unread,
        "recommended_teachers": recommendations,
    }


@router.put("/students/me/preferences")
def update_preferences(payload: StudentPreferencesIn, db: Session = Depends(get_db),
                       user: User = Depends(student_only)):
    profile = _student_profile(db, user)
    data = payload.model_dump(exclude_unset=True)
    merged_min = data.get("budget_min_pkr", profile.budget_min_pkr)
    merged_max = data.get("budget_max_pkr", profile.budget_max_pkr)
    if merged_min is not None and merged_max is not None and merged_min > merged_max:
        raise HTTPException(400, "budget_min_pkr cannot exceed budget_max_pkr")
    for field in ("academic_level", "institution", "preferred_language",
                  "budget_min_pkr", "budget_max_pkr", "leaderboard_opt_in", "calm_mode"):
        if field in data and data[field] is not None:
            setattr(profile, field, data[field])
    if "subjects_interests" in data:
        interests = data["subjects_interests"] or []
        if len(interests) > 30 or any(len(str(x)) > 80 for x in interests):
            raise HTTPException(400, "subjects_interests: at most 30 items of 80 chars")
        profile.subjects_interests = json.dumps(interests)
    if "weekly_availability" in data:
        slots = data["weekly_availability"] or []
        if len(slots) > 50:
            raise HTTPException(400, "weekly_availability: at most 50 slots")
        for slot in slots:
            weekday = slot.get("weekday") if isinstance(slot, dict) else None
            if not isinstance(slot, dict) \
                    or not isinstance(weekday, int) or isinstance(weekday, bool) \
                    or not (0 <= weekday <= 6) \
                    or not isinstance(slot.get("start"), str) \
                    or not isinstance(slot.get("end"), str) \
                    or len(slot["start"]) > 10 or len(slot["end"]) > 10:
                raise HTTPException(400, "weekly_availability slots need weekday 0-6, start, end")
        profile.weekly_availability = json.dumps(slots)
    db.commit()
    return {"detail": "Preferences saved"}


def goal_out(g: LearningGoal) -> dict:
    return {"id": g.id, "title": g.title, "description": g.description,
            "subject_name": g.subject_name,
            "target_date": g.target_date.isoformat() if g.target_date else None,
            "status": g.status.value, "progress_percent": g.progress_percent,
            "created_at": g.created_at.isoformat()}


@router.get("/students/me/goals")
def list_goals(db: Session = Depends(get_db), user: User = Depends(student_only)):
    return {"items": [goal_out(g) for g in db.scalars(select(LearningGoal).where(
        LearningGoal.student_id == user.id).order_by(LearningGoal.created_at.desc())).all()]}


@router.post("/students/me/goals", status_code=201)
def create_goal(payload: LearningGoalIn, db: Session = Depends(get_db),
                user: User = Depends(student_only)):
    goal = LearningGoal(student_id=user.id, **payload.model_dump())
    db.add(goal); db.flush()
    ensure_gamification_catalog(db)
    _grant_badge(db, user.id, "goal_setter")
    log_activity(db, user.id, "goal_created", "learning_goal", goal.id)
    db.commit(); db.refresh(goal)
    return goal_out(goal)


@router.patch("/students/me/goals/{goal_id}")
def update_goal(goal_id: str, payload: LearningGoalUpdateIn,
                db: Session = Depends(get_db), user: User = Depends(student_only)):
    goal = db.get(LearningGoal, goal_id)
    if goal is None or goal.student_id != user.id:
        raise HTTPException(404, "Goal not found")
    data = payload.model_dump(exclude_unset=True)
    if "status" in data and data["status"] is not None:
        try:
            goal.status = GoalStatus(data["status"])
        except ValueError:
            raise HTTPException(400, "Invalid goal status")
        data.pop("status")
    for k, v in data.items():
        if v is not None:  # explicit nulls ignored, never 500
            setattr(goal, k, v)
    if goal.progress_percent >= 100 and goal.status == GoalStatus.ACTIVE:
        goal.status = GoalStatus.COMPLETED
    if goal.status == GoalStatus.COMPLETED:
        # Anti-farm: at most 3 goal-completion XP awards per day (goals are
        # self-set, so create+complete loops must not mint unlimited XP).
        day_start = datetime.now(timezone.utc).replace(
            hour=0, minute=0, second=0, microsecond=0)
        today = db.scalar(select(func.count()).select_from(XpEvent).where(
            XpEvent.student_id == user.id, XpEvent.action == "goal_complete",
            XpEvent.created_at >= day_start)) or 0
        if today < 3:
            award_xp(db, user.id, "goal_complete", f"goal:{goal.id}", goal.title)
    db.commit(); db.refresh(goal)
    return goal_out(goal)


@router.delete("/students/me/goals/{goal_id}")
def delete_goal(goal_id: str, db: Session = Depends(get_db),
                user: User = Depends(student_only)):
    goal = db.get(LearningGoal, goal_id)
    if goal is None or goal.student_id != user.id:
        raise HTTPException(404, "Goal not found")
    db.delete(goal); db.commit()
    return {"detail": "Goal deleted"}


# ------------------------------------------------------------------ courses ---
@router.get("/courses")
def list_courses(q: str | None = None, level: str | None = None,
                 subject: str | None = None, max_price: int | None = None,
                 db: Session = Depends(get_db), user: User | None = Depends(optional_user)):
    rows = db.scalars(select(TeacherService).where(
        TeacherService.kind == ServiceKind.COURSE,
        TeacherService.status == ListingStatus.APPROVED)).all()
    out = []
    for c in rows:
        if not c.teacher or c.teacher.verification_status != VerificationStatus.VERIFIED \
                or c.teacher.user.status.value != "ACTIVE":
            continue
        if q and q.lower() not in (c.title + " " + c.description).lower():
            continue
        if level and c.level_code != level:
            continue
        if subject and not (c.subject and c.subject.name.lower() == subject.lower()):
            continue
        if max_price is not None and c.price_pkr > max_price:
            continue
        out.append(course_out(db, c, user))
    return {"items": out, "total": len(out)}


@router.get("/courses/mine")
def my_courses(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if user.role == Role.TEACHER:
        profile = _teacher_profile(db, user)
        rows = db.scalars(select(TeacherService).where(
            TeacherService.teacher_id == profile.id,
            TeacherService.kind == ServiceKind.COURSE)).all()
        return {"items": [course_out(db, c, user) for c in rows]}
    if user.role == Role.STUDENT:
        enrollments = db.scalars(select(Enrollment).where(
            Enrollment.student_id == user.id,
            Enrollment.status != EnrollmentStatus.CANCELLED)).all()
        items = []
        for enr in enrollments:
            course = db.get(TeacherService, enr.course_service_id)
            if course:
                items.append(course_out(db, course, user))
        return {"items": items}
    raise HTTPException(403, "Only students and teachers have courses")


@router.get("/courses/{course_id}")
def course_detail(course_id: str, db: Session = Depends(get_db),
                  user: User | None = Depends(optional_user)):
    course = _course(db, course_id)
    owner = _is_course_owner(db, course, user)
    enrolled = bool(user and user.role == Role.STUDENT and _enrollment(db, user.id, course.id))
    pending = bool(user and user.role == Role.STUDENT
                   and _enrollment_any(db, user.id, course.id))
    if course.status != ListingStatus.APPROVED and not owner and not enrolled \
            and not pending and not (user and user.role == Role.ADMIN):
        raise HTTPException(404, "Course not found")
    data = course_out(db, course, user)
    modules = db.scalars(select(CourseModule).where(
        CourseModule.course_service_id == course.id)
        .order_by(CourseModule.sort_order)).all()
    done = set()
    if enrolled:
        done = set(db.scalars(select(LessonProgress.lesson_id).where(
            LessonProgress.student_id == user.id,
            LessonProgress.completed.is_(True))).all())
    data["modules"] = []
    for m in modules:
        lessons = []
        for lesson in m.lessons:
            accessible = owner or enrolled or (user and user.role == Role.ADMIN) or (
                lesson.is_preview and course.status == ListingStatus.APPROVED
                and course.teacher
                and course.teacher.verification_status == VerificationStatus.VERIFIED
                and course.teacher.user.status.value == "ACTIVE")
            lessons.append({
                "id": lesson.id, "title": lesson.title,
                "content": lesson.content if accessible else None,
                "video_url": lesson.video_url if accessible else None,
                "duration_minutes": lesson.duration_minutes,
                "is_preview": lesson.is_preview, "accessible": accessible,
                "completed": lesson.id in done,
                "materials": [{"id": mat.id, "title": mat.title,
                               "original_filename": mat.original_filename,
                               "size_bytes": mat.size_bytes}
                              for mat in lesson.materials] if (owner or enrolled) else [],
            })
        data["modules"].append({"id": m.id, "title": m.title, "lessons": lessons})
    return data


@router.post("/courses/{course_id}/publish")
def publish_course(course_id: str, db: Session = Depends(get_db),
                   user: User = Depends(teacher_only)):
    course = _course(db, course_id)
    if not _is_course_owner(db, course, user):
        raise HTTPException(403, "Only the course owner can publish it")
    if course.status == ListingStatus.APPROVED:
        raise HTTPException(409, "Course is already published (approved)")
    course.status = ListingStatus.PENDING_REVIEW
    audit(db, user, "course.submit_for_review", "course", course.id)
    db.commit()
    return {"detail": "Course submitted for admin review before it goes public",
            "status": course.status.value}


@router.post("/courses/{course_id}/unpublish")
def unpublish_course(course_id: str, db: Session = Depends(get_db),
                     user: User = Depends(teacher_only)):
    course = _course(db, course_id)
    if not _is_course_owner(db, course, user):
        raise HTTPException(403, "Only the course owner can unpublish it")
    course.status = ListingStatus.DRAFT
    audit(db, user, "course.unpublish", "course", course.id)
    db.commit()
    return {"detail": "Course unpublished", "status": course.status.value}



def _content_edited(db: Session, course: TeacherService, user: User) -> None:
    """Editing approved course content sends it back for admin review so
    moderated content cannot be swapped post-approval. Enrolled students
    keep access meanwhile; the public catalogue hides it until re-approved."""
    if course.status == ListingStatus.APPROVED:
        course.status = ListingStatus.PENDING_REVIEW
        audit(db, user, "course.content_edit_rereview", "course", course.id)
        notify(db, course.teacher.user_id, "course_review", "Course back in review",
               f"Content edits to '{course.title}' need admin re-approval "
               "before it is public again.", f"/courses/{course.id}")

@router.post("/courses/{course_id}/modules", status_code=201)
def add_module(course_id: str, payload: ModuleIn, db: Session = Depends(get_db),
               user: User = Depends(teacher_only)):
    course = _course(db, course_id)
    if not _is_course_owner(db, course, user):
        raise HTTPException(403, "Only the course owner can edit content")
    module = CourseModule(course_service_id=course.id, **payload.model_dump())
    db.add(module); _content_edited(db, course, user)
    db.commit(); db.refresh(module)
    return {"id": module.id, "title": module.title, "sort_order": module.sort_order}


@router.delete("/courses/{course_id}/modules/{module_id}")
def delete_module(course_id: str, module_id: str, db: Session = Depends(get_db),
                  user: User = Depends(teacher_only)):
    course = _course(db, course_id)
    module = db.get(CourseModule, module_id)
    if not _is_course_owner(db, course, user) or module is None \
            or module.course_service_id != course.id:
        raise HTTPException(404, "Module not found")
    db.delete(module); _content_edited(db, course, user); db.commit()
    return {"detail": "Module deleted"}


@router.post("/courses/{course_id}/modules/{module_id}/lessons", status_code=201)
def add_lesson(course_id: str, module_id: str, payload: LessonIn,
               db: Session = Depends(get_db), user: User = Depends(teacher_only)):
    course = _course(db, course_id)
    module = db.get(CourseModule, module_id)
    if not _is_course_owner(db, course, user) or module is None \
            or module.course_service_id != course.id:
        raise HTTPException(404, "Module not found")
    lesson = Lesson(module_id=module.id, **payload.model_dump())
    db.add(lesson); _content_edited(db, course, user)
    db.commit(); db.refresh(lesson)
    return {"id": lesson.id, "title": lesson.title}


@router.delete("/courses/{course_id}/lessons/{lesson_id}")
def delete_lesson(course_id: str, lesson_id: str, db: Session = Depends(get_db),
                  user: User = Depends(teacher_only)):
    course = _course(db, course_id)
    lesson = db.get(Lesson, lesson_id)
    if not _is_course_owner(db, course, user) or lesson is None \
            or lesson.module.course_service_id != course.id:
        raise HTTPException(404, "Lesson not found")
    db.delete(lesson); _content_edited(db, course, user); db.commit()
    return {"detail": "Lesson deleted"}


@router.post("/courses/{course_id}/lessons/{lesson_id}/materials", status_code=201)
async def upload_material(course_id: str, lesson_id: str, title: str = Form(...),
                          file: UploadFile = File(...), db: Session = Depends(get_db),
                          user: User = Depends(teacher_only)):
    course = _course(db, course_id)
    lesson = db.get(Lesson, lesson_id)
    if not _is_course_owner(db, course, user) or lesson is None \
            or lesson.module.course_service_id != course.id:
        raise HTTPException(404, "Lesson not found")
    data, ext = await validate_upload(file, DOCUMENT_TYPES)
    key = get_storage().save("private", data, ext)
    material = LessonMaterial(lesson_id=lesson.id, title=title[:200], storage_key=key,
                              original_filename=(file.filename or "material")[:255],
                              content_type=file.content_type, size_bytes=len(data))
    db.add(material); _content_edited(db, course, user)
    db.commit(); db.refresh(material)
    return {"id": material.id, "title": material.title}


@router.get("/courses/materials/{material_id}/download")
def download_material(material_id: str, db: Session = Depends(get_db),
                      user: User = Depends(get_current_user)):
    material = db.get(LessonMaterial, material_id)
    if material is None:
        raise HTTPException(404, "Material not found")
    course_id = material.lesson.module.course_service_id
    course = _course(db, course_id)
    allowed = _is_course_owner(db, course, user) or user.role == Role.ADMIN or (
        user.role == Role.STUDENT and _enrollment(db, user.id, course_id) is not None)
    if not allowed:
        raise HTTPException(403, "Enroll in this course to access its materials")
    data = get_storage().read("private", material.storage_key)
    safe_name = "".join(c for c in material.original_filename if c.isalnum() or c in "._-") or "material"
    return Response(content=data, media_type=material.content_type,
                    headers={"Content-Disposition": f'attachment; filename="{safe_name}"'})


@router.post("/courses/{course_id}/enroll", status_code=201)
def enroll(course_id: str, db: Session = Depends(get_db),
           user: User = Depends(student_only)):
    course = _course(db, course_id)
    if course.status != ListingStatus.APPROVED or not course.teacher \
            or course.teacher.verification_status != VerificationStatus.VERIFIED \
            or course.teacher.user.status.value != "ACTIVE":
        raise HTTPException(404, "Course is not available for enrollment")
    existing = db.scalar(select(Enrollment).where(
        Enrollment.student_id == user.id, Enrollment.course_service_id == course.id))
    if existing and existing.status != EnrollmentStatus.CANCELLED:
        raise HTTPException(409, "Already enrolled in this course")
    already_paid = db.scalar(select(PaymentTransaction.id).where(
        PaymentTransaction.course_service_id == course.id,
        PaymentTransaction.payer_id == user.id,
        PaymentTransaction.status.in_((PaymentStatus.SUCCEEDED,
                                       PaymentStatus.PARTIALLY_REFUNDED)))) is not None
    needs_payment = course.price_pkr > 0 and not already_paid
    target = (EnrollmentStatus.PENDING_PAYMENT if needs_payment
              else EnrollmentStatus.ACTIVE)
    if existing:  # re-enroll after cancelling
        existing.status = target
        existing.completed_at = None
        enrollment = existing
    else:
        enrollment = Enrollment(student_id=user.id, course_service_id=course.id,
                                status=target)
        db.add(enrollment)
    try:
        with db.begin_nested():
            db.flush()
    except IntegrityError:
        raise HTTPException(409, "Already enrolled in this course")
    if needs_payment:
        notify(db, user.id, "course_enrollment", "Enrollment pending payment",
               f"Complete the sandbox checkout to unlock '{course.title}'.",
               f"/courses/{course.id}")
        db.commit()
        return {"id": enrollment.id, "course_id": course.id,
                "status": enrollment.status.value, "price_pkr": course.price_pkr,
                "payment_note": "Paid course: complete sandbox checkout to "
                                "unlock content. No real money moves."}
    award_xp(db, user.id, "course_enroll", f"enroll:{enrollment.id}", course.title)
    log_activity(db, user.id, "course_enrolled", "course", course.id)
    notify(db, course.teacher.user_id, "course_enrollment", "New course enrollment",
           f"{user.full_name} enrolled in '{course.title}'.", "/dashboard/teacher")
    notify(db, user.id, "course_enrollment", "Enrollment confirmed",
           f"You are enrolled in '{course.title}'.", f"/courses/{course.id}",
           template="enrollment",
           context={"course_title": course.title,
                    "course_url": f"/courses/{course.id}"})
    db.commit()
    return {"id": enrollment.id, "course_id": course.id, "status": enrollment.status.value,
            "price_pkr": course.price_pkr,
            "payment_note": "Free course or already paid — content unlocked."}


@router.post("/courses/{course_id}/lessons/{lesson_id}/complete")
def complete_lesson(course_id: str, lesson_id: str, db: Session = Depends(get_db),
                    user: User = Depends(student_only)):
    course = _course(db, course_id)
    lesson = db.get(Lesson, lesson_id)
    if lesson is None or lesson.module.course_service_id != course.id:
        raise HTTPException(404, "Lesson not found")
    enrollment = _enrollment(db, user.id, course.id)
    if enrollment is None:
        raise HTTPException(403, "Enroll in this course before marking lessons complete")
    progress = db.scalar(select(LessonProgress).where(
        LessonProgress.student_id == user.id, LessonProgress.lesson_id == lesson.id))
    if progress is None:
        progress = LessonProgress(student_id=user.id, lesson_id=lesson.id)
        db.add(progress)
    first_completion = not progress.completed
    progress.completed = True
    progress.completed_at = datetime.now(timezone.utc)
    enrollment.last_lesson_id = lesson.id
    try:
        with db.begin_nested():
            db.flush()
    except IntegrityError:
        # Concurrent completion won the unique (student, lesson) race —
        # treat as already completed instead of returning a 500. XP is
        # idempotency-keyed, so no double award either way.
        first_completion = False
        progress = db.scalar(select(LessonProgress).where(
            LessonProgress.student_id == user.id,
            LessonProgress.lesson_id == lesson.id))
        enrollment.last_lesson_id = lesson.id
        db.flush()
    if first_completion:
        award_xp(db, user.id, "lesson_complete", f"lesson:{user.id}:{lesson.id}", lesson.title)
        log_activity(db, user.id, "lesson_completed", "lesson", lesson.id)
    summary = _course_progress(db, user.id, course.id)
    # Phase 06: completion is evaluated against the per-course config
    # (default = legacy 100% lessons, same XP key/certificate/notify).
    from app.modules.phase06.common import check_module_complete, evaluate_completion
    if first_completion:
        check_module_complete(db, user.id, lesson)
    evaluate_completion(db, enrollment, course, user)
    db.commit()
    return {"lesson_id": lesson.id, "completed": True, "progress": summary,
            "enrollment_status": enrollment.status.value}


@router.get("/courses/{course_id}/students")
def course_students(course_id: str, db: Session = Depends(get_db),
                    user: User = Depends(get_current_user)):
    course = _course(db, course_id)
    if not (_is_course_owner(db, course, user) or user.role == Role.ADMIN):
        raise HTTPException(403, "Only the course owner can see enrolled students")
    rows = db.scalars(select(Enrollment).where(
        Enrollment.course_service_id == course.id,
        Enrollment.status != EnrollmentStatus.CANCELLED)).all()
    out = []
    for enr in rows:
        student = db.get(User, enr.student_id)
        out.append({"student_id": enr.student_id,
                    "full_name": student.full_name if student else None,
                    "status": enr.status.value,
                    "progress": _course_progress(db, enr.student_id, course.id)})
    return {"items": out}


# -------------------------------------------------------------- assessments ---
def assessment_out(a: Assessment, include_questions: bool = False,
                   reveal_answers: bool = False) -> dict:
    data = {"id": a.id, "title": a.title, "description": a.description,
            "subject_name": a.subject_name, "topic": a.topic,
            "level_code": a.level_code, "course_service_id": a.course_service_id,
            "duration_minutes": a.duration_minutes, "max_attempts": a.max_attempts,
            "require_all_answers": a.require_all_answers,
            "pass_percent": a.pass_percent, "is_published": a.is_published,
            "is_practice": a.is_practice,
            "questions_count": len(a.questions), "created_by": a.created_by}
    if include_questions:
        data["questions"] = []
        for q in a.questions:
            item = {"id": q.id, "prompt": q.prompt,
                    "options": json.loads(q.options_json),
                    "difficulty": q.difficulty.value, "topic": q.topic,
                    "points": q.points}
            if reveal_answers:
                item["correct_option_index"] = q.correct_option_index
            data["questions"].append(item)
    return data


def attempt_out(db: Session, attempt: AssessmentAttempt) -> dict:
    assessment = db.get(Assessment, attempt.assessment_id)
    return {"id": attempt.id, "assessment_id": attempt.assessment_id,
            "assessment_title": assessment.title if assessment else None,
            "subject_name": assessment.subject_name if assessment else None,
            "status": attempt.status.value,
            "started_at": attempt.started_at.isoformat(),
            "submitted_at": attempt.submitted_at.isoformat() if attempt.submitted_at else None,
            "score_points": attempt.score_points, "max_points": attempt.max_points,
            "percent": attempt.percent, "passed": attempt.passed}


def _add_question(db: Session, assessment: Assessment, payload: QuestionIn, order: int) -> None:
    if payload.correct_option_index >= len(payload.options):
        raise HTTPException(400, "correct_option_index is outside the options list")
    if len({o.strip().lower() for o in payload.options}) != len(payload.options):
        raise HTTPException(400, "Options must be distinct")
    db.add(AssessmentQuestion(
        assessment_id=assessment.id, prompt=payload.prompt,
        options_json=json.dumps(payload.options),
        correct_option_index=payload.correct_option_index,
        difficulty=Difficulty(payload.difficulty),
        topic=payload.topic or assessment.topic, points=payload.points,
        sort_order=order))


@router.post("/assessments", status_code=201)
def create_assessment(payload: AssessmentIn, db: Session = Depends(get_db),
                      user: User = Depends(require_roles(Role.TEACHER, Role.ADMIN))):
    if payload.course_service_id:
        course = _course(db, payload.course_service_id)
        if user.role == Role.TEACHER and not _is_course_owner(db, course, user):
            raise HTTPException(403, "You can only attach assessments to your own courses")
    assessment = Assessment(created_by=user.id,
                            **payload.model_dump(exclude={"questions"}))
    db.add(assessment); db.flush()
    for i, q in enumerate(payload.questions):
        _add_question(db, assessment, q, i)
    audit(db, user, "assessment.create", "assessment", assessment.id)
    db.commit(); db.refresh(assessment)
    return assessment_out(assessment, include_questions=True, reveal_answers=True)


@router.get("/assessments")
def list_assessments(db: Session = Depends(get_db),
                     user: User | None = Depends(optional_user)):
    rows = db.scalars(select(Assessment).order_by(Assessment.created_at.desc())).all()
    out = []
    for a in rows:
        if user and (user.role == Role.ADMIN or a.created_by == user.id):
            out.append(assessment_out(a))
        elif a.is_published:
            if a.course_service_id and not (user and user.role == Role.STUDENT
                                            and _enrollment(db, user.id, a.course_service_id)):
                continue  # course assessments are for enrolled students
            out.append(assessment_out(a))
    return {"items": out}


@router.get("/assessments/{assessment_id}")
def assessment_detail(assessment_id: str, db: Session = Depends(get_db),
                      user: User = Depends(get_current_user)):
    a = db.get(Assessment, assessment_id)
    if a is None:
        raise HTTPException(404, "Assessment not found")
    owner = a.created_by == user.id or user.role == Role.ADMIN
    if not a.is_published and not owner:
        raise HTTPException(404, "Assessment not found")
    if a.course_service_id and not owner and not (
            user.role == Role.STUDENT and _enrollment(db, user.id, a.course_service_id)):
        raise HTTPException(403, "Enroll in the linked course to access this assessment")
    # Students see metadata only here; questions are served when an attempt
    # starts so the duration timer cannot be bypassed by pre-reading.
    return assessment_out(a, include_questions=owner, reveal_answers=owner)


@router.post("/assessments/{assessment_id}/questions", status_code=201)
def add_question(assessment_id: str, payload: QuestionIn, db: Session = Depends(get_db),
                 user: User = Depends(require_roles(Role.TEACHER, Role.ADMIN))):
    a = db.get(Assessment, assessment_id)
    if a is None or (a.created_by != user.id and user.role != Role.ADMIN):
        raise HTTPException(404, "Assessment not found")
    if a.is_published:
        raise HTTPException(409, "Unpublish the assessment before editing questions")
    _add_question(db, a, payload, len(a.questions))
    db.commit()
    return {"detail": "Question added", "questions_count": len(a.questions) + 1}


@router.post("/assessments/{assessment_id}/publish")
def publish_assessment(assessment_id: str, db: Session = Depends(get_db),
                       user: User = Depends(require_roles(Role.TEACHER, Role.ADMIN))):
    a = db.get(Assessment, assessment_id)
    if a is None or (a.created_by != user.id and user.role != Role.ADMIN):
        raise HTTPException(404, "Assessment not found")
    if not a.questions:
        raise HTTPException(400, "Add at least one question before publishing")
    if not a.is_published and user.role == Role.TEACHER:
        profile = user.teacher_profile
        if not profile or profile.verification_status != VerificationStatus.VERIFIED:
            raise HTTPException(403, "Only verified teachers can publish assessments")
    a.is_published = not a.is_published
    audit(db, user, "assessment.publish_toggle", "assessment", a.id, str(a.is_published))
    db.commit()
    return {"id": a.id, "is_published": a.is_published}


@router.post("/assessments/{assessment_id}/attempts", status_code=201)
def start_attempt(assessment_id: str, db: Session = Depends(get_db),
                  user: User = Depends(student_only)):
    a = db.get(Assessment, assessment_id)
    if a is None or not a.is_published:
        raise HTTPException(404, "Assessment not found")
    if a.course_service_id and not _enrollment(db, user.id, a.course_service_id):
        raise HTTPException(403, "Enroll in the linked course to attempt this assessment")
    profile = _student_profile(db, user)
    if a.level_code and a.level_code != profile.academic_level:
        raise HTTPException(403, f"This assessment is for {a.level_code} students")
    existing = db.scalars(select(AssessmentAttempt).where(
        AssessmentAttempt.assessment_id == a.id,
        AssessmentAttempt.student_id == user.id)).all()
    in_progress = [x for x in existing if x.status == AttemptStatus.IN_PROGRESS]
    for stale in list(in_progress):
        # An attempt abandoned past its deadline must not block retries
        # forever — expire it (same rule as late submission).
        if datetime.now(timezone.utc) > _aware(stale.started_at) + timedelta(
                minutes=a.duration_minutes, seconds=60):
            stale.status = AttemptStatus.EXPIRED
            in_progress.remove(stale)
    if in_progress:
        raise HTTPException(409, f"Attempt already in progress: {in_progress[0].id}")
    submitted = [x for x in existing if x.status == AttemptStatus.SUBMITTED]
    if len(submitted) >= a.max_attempts:
        raise HTTPException(409, "Maximum attempts reached for this assessment")
    attempt = AssessmentAttempt(assessment_id=a.id, student_id=user.id)
    db.add(attempt); db.commit(); db.refresh(attempt)
    return {**attempt_out(db, attempt),
            "deadline": (_aware(attempt.started_at)
                         + timedelta(minutes=a.duration_minutes)).isoformat(),
            "assessment": assessment_out(a, include_questions=True)}


@router.post("/assessments/attempts/{attempt_id}/submit",
             dependencies=[Depends(rate_limit("assessment-submit", limit=30))])
def submit_attempt(attempt_id: str, payload: SubmitAttemptIn,
                   db: Session = Depends(get_db), user: User = Depends(student_only)):
    attempt = db.get(AssessmentAttempt, attempt_id)
    if attempt is None or attempt.student_id != user.id:
        raise HTTPException(404, "Attempt not found")
    if attempt.status != AttemptStatus.IN_PROGRESS:
        raise HTTPException(409, "This attempt has already been submitted")
    a = db.get(Assessment, attempt.assessment_id)
    deadline = _aware(attempt.started_at) + timedelta(minutes=a.duration_minutes, seconds=60)
    if datetime.now(timezone.utc) > deadline:
        attempt.status = AttemptStatus.EXPIRED
        db.commit()
        raise HTTPException(409, "Submission time has expired for this attempt")
    questions = {q.id: q for q in a.questions}
    seen: set[str] = set()
    for answer in payload.answers:
        if answer.question_id in seen:
            raise HTTPException(400, "Duplicate answer for the same question")
        seen.add(answer.question_id)
        question = questions.get(answer.question_id)
        if question is None:
            raise HTTPException(400, "Answer references a question outside this assessment")
        if answer.selected_option_index >= len(json.loads(question.options_json)):
            raise HTTPException(400, "Selected option does not exist for a question")
    if a.require_all_answers and seen != set(questions):
        raise HTTPException(400, "All questions must be answered before submitting")
    score = max_points = 0
    weighted_correct = weighted_total = 0.0
    weights = {"EASY": 1.0, "MEDIUM": 1.5, "HARD": 2.0}
    results = []
    for qid, question in questions.items():
        max_points += question.points
        answer = next((x for x in payload.answers if x.question_id == qid), None)
        if answer is None:
            continue
        correct = answer.selected_option_index == question.correct_option_index
        if correct:
            score += question.points
        w = weights[question.difficulty.value]
        weighted_total += w
        weighted_correct += w if correct else 0
        db.add(AssessmentResponse(
            attempt_id=attempt.id, question_id=qid, student_id=user.id,
            selected_option_index=answer.selected_option_index, is_correct=correct,
            topic=question.topic or a.topic or a.subject_name,
            difficulty=question.difficulty.value))
        results.append({"question_id": qid, "is_correct": correct,
                        "_correct_option_index": question.correct_option_index})
    attempt.status = AttemptStatus.SUBMITTED
    attempt.submitted_at = datetime.now(timezone.utc)
    attempt.score_points, attempt.max_points = score, max_points
    attempt.percent = round(100 * score / max_points, 1) if max_points else 0
    attempt.passed = attempt.percent >= a.pass_percent
    # Transparent baseline ability: difficulty-weighted accuracy in [0,1].
    # This is NOT an IRT theta estimate; see adaptive module docs.
    attempt.baseline_ability = round(weighted_correct / weighted_total, 3) if weighted_total else None
    db.flush()
    _refresh_knowledge_gaps(db, user.id, a.subject_name)
    # XP once per assessment (not per attempt) and never for empty submits,
    # so retakes cannot farm XP. Bonus once, first time reaching 80%+.
    if payload.answers:
        award_xp(db, user.id, "assessment_submit",
                 f"assessment:{a.id}:{user.id}", a.title)
        if attempt.percent >= 80:
            award_xp(db, user.id, "assessment_pass_bonus",
                     f"assessment-bonus:{a.id}:{user.id}", a.title)
    submitted_count = db.scalar(select(func.count()).select_from(AssessmentAttempt).where(
        AssessmentAttempt.assessment_id == a.id,
        AssessmentAttempt.student_id == user.id,
        AssessmentAttempt.status == AttemptStatus.SUBMITTED)) or 0
    reveal = submitted_count >= a.max_attempts
    for item in results:
        correct_index = item.pop("_correct_option_index")
        if reveal:
            item["correct_option_index"] = correct_index
    log_activity(db, user.id, "assessment_submitted", "assessment", a.id,
                 {"percent": attempt.percent})
    notify(db, user.id, "assessment_result", "Assessment result ready",
           f"You scored {attempt.percent}% on '{a.title}'.", "/assessments")
    db.commit()
    return {**attempt_out(db, attempt), "results": results,
            "baseline_ability": attempt.baseline_ability,
            "ability_method": "difficulty-weighted accuracy (baseline, not IRT)"}


def _refresh_knowledge_gaps(db: Session, student_id: str, subject_name: str) -> None:
    # Portable aggregation in Python (Boolean sum differs across dialects).
    responses = db.scalars(
        select(AssessmentResponse)
        .join(AssessmentAttempt, AssessmentResponse.attempt_id == AssessmentAttempt.id)
        .join(Assessment, AssessmentAttempt.assessment_id == Assessment.id)
        .where(AssessmentResponse.student_id == student_id,
               Assessment.subject_name == subject_name)).all()
    by_topic: dict[str, list[bool]] = {}
    for r in responses:
        by_topic.setdefault(r.topic or subject_name, []).append(r.is_correct)
    for topic, outcomes in by_topic.items():
        accuracy = round(100 * sum(outcomes) / len(outcomes), 1)
        gap = db.scalar(select(KnowledgeGap).where(
            KnowledgeGap.student_id == student_id,
            KnowledgeGap.subject_name == subject_name,
            KnowledgeGap.topic == topic))
        if gap is None:
            gap = KnowledgeGap(student_id=student_id, subject_name=subject_name, topic=topic,
                               accuracy_percent=accuracy, responses_count=len(outcomes))
            db.add(gap)
        gap.accuracy_percent = accuracy
        gap.responses_count = len(outcomes)
        gap.status = "OPEN" if accuracy < 60 else "IMPROVING" if accuracy < 80 else "RESOLVED"
    db.flush()


@router.get("/students/me/assessments")
def my_attempts(db: Session = Depends(get_db), user: User = Depends(student_only)):
    attempts = db.scalars(select(AssessmentAttempt).where(
        AssessmentAttempt.student_id == user.id)
        .order_by(AssessmentAttempt.started_at.desc())).all()
    submitted = [a for a in attempts if a.status == AttemptStatus.SUBMITTED]
    summary = {
        "attempts": len(submitted),
        "average_percent": round(sum(a.percent or 0 for a in submitted) / len(submitted), 1)
        if submitted else None,
        "passed": sum(1 for a in submitted if a.passed),
    }
    return {"items": [attempt_out(db, a) for a in attempts], "summary": summary}


# ------------------------------------------------- adaptive + learning path ---
@router.get("/students/me/adaptive")
def adaptive_profile(db: Session = Depends(get_db), user: User = Depends(student_only)):
    responses = db.scalars(select(AssessmentResponse).where(
        AssessmentResponse.student_id == user.id)).all()
    by_topic: dict[str, list[bool]] = {}
    by_difficulty: dict[str, list[bool]] = {}
    for r in responses:
        by_topic.setdefault(r.topic or "General", []).append(r.is_correct)
        by_difficulty.setdefault(r.difficulty, []).append(r.is_correct)
    attempts = db.scalars(select(AssessmentAttempt).where(
        AssessmentAttempt.student_id == user.id,
        AssessmentAttempt.status == AttemptStatus.SUBMITTED)
        .order_by(AssessmentAttempt.submitted_at)).all()
    gaps = db.scalars(select(KnowledgeGap).where(
        KnowledgeGap.student_id == user.id).order_by(KnowledgeGap.accuracy_percent)).all()
    return {
        "method": "transparent baseline rules — no trained IRT model is deployed yet",
        "irt": {"status": "interface_ready", "models_planned": ["1PL", "2PL"],
                "item_parameters": "stored as NULL until calibration data exists",
                "theta_estimate": None},
        "topic_performance": [
            {"topic": t, "responses": len(v),
             "accuracy_percent": round(100 * sum(v) / len(v), 1)}
            for t, v in sorted(by_topic.items())],
        "difficulty_performance": [
            {"difficulty": d, "responses": len(v),
             "accuracy_percent": round(100 * sum(v) / len(v), 1)}
            for d, v in sorted(by_difficulty.items())],
        "knowledge_gaps": [
            {"subject": g.subject_name, "topic": g.topic,
             "accuracy_percent": g.accuracy_percent, "status": g.status,
             "responses": g.responses_count} for g in gaps],
        "ability_trend": [
            {"submitted_at": a.submitted_at.isoformat() if a.submitted_at else None,
             "percent": a.percent, "baseline_ability": a.baseline_ability}
            for a in attempts],
        "estimated_progress_percent": round(
            sum(a.percent or 0 for a in attempts) / len(attempts), 1) if attempts else None,
    }


@router.get("/students/me/learning-path")
def learning_path(db: Session = Depends(get_db), user: User = Depends(student_only)):
    """Baseline-rule learning path. Every step explains why it is suggested;
    nothing here is presented as machine learning."""
    profile = _student_profile(db, user)
    steps: list[dict] = []
    gaps = db.scalars(select(KnowledgeGap).where(
        KnowledgeGap.student_id == user.id, KnowledgeGap.status == "OPEN")
        .order_by(KnowledgeGap.accuracy_percent)).all()
    for gap in gaps[:3]:
        steps.append({"kind": "practice", "title": f"Strengthen {gap.topic}",
                      "reason": f"Your accuracy in {gap.topic} ({gap.subject_name}) is "
                                f"{gap.accuracy_percent}% across {gap.responses_count} answers, "
                                f"below the 60% baseline threshold.",
                      "link": "/assessments"})
    enrollments = db.scalars(select(Enrollment).where(
        Enrollment.student_id == user.id,
        Enrollment.status == EnrollmentStatus.ACTIVE)).all()
    for enr in enrollments:
        course = db.get(TeacherService, enr.course_service_id)
        if not course:
            continue
        progress = _course_progress(db, user.id, course.id)
        if progress["next_lesson_id"]:
            steps.append({"kind": "continue_course", "title": f"Continue {course.title}",
                          "reason": f"You have completed {progress['completed_lessons']} of "
                                    f"{progress['total_lessons']} lessons "
                                    f"({progress['percent']}%).",
                          "link": f"/courses/{course.id}"})
    goals = db.scalars(select(LearningGoal).where(
        LearningGoal.student_id == user.id,
        LearningGoal.status == GoalStatus.ACTIVE)).all()
    approved_courses = db.scalars(select(TeacherService).where(
        TeacherService.kind == ServiceKind.COURSE,
        TeacherService.status == ListingStatus.APPROVED)).all()
    enrolled_ids = {e.course_service_id for e in enrollments}
    for goal in goals:
        if not goal.subject_name:
            continue
        for course in approved_courses:
            if course.id in enrolled_ids:
                continue
            if course.subject and course.subject.name.lower() == goal.subject_name.lower():
                steps.append({"kind": "course", "title": course.title,
                              "reason": f"Matches your goal '{goal.title}' in "
                                        f"{goal.subject_name}.",
                              "link": f"/courses/{course.id}"})
                break
    if not steps:
        steps.append({"kind": "explore", "title": "Explore teachers and courses",
                      "reason": "Set subjects, level and goals in your preferences and take an "
                                "assessment so baseline recommendations can personalise.",
                      "link": "/marketplace"})
    recommendations = baseline_teacher_recommendations(db, user, limit=3)
    db.commit()
    return {"method": "baseline_rules (not machine learning)", "steps": steps,
            "recommended_teachers": recommendations}


# -------------------------------------------------------------- gamification ---
def badge_out(sb: StudentBadge) -> dict:
    return {"code": sb.badge.code, "name": sb.badge.name,
            "description": sb.badge.description, "icon": sb.badge.icon,
            "awarded_at": sb.awarded_at.isoformat()}


@router.get("/gamification/me")
def gamification_me(db: Session = Depends(get_db), user: User = Depends(student_only)):
    ensure_gamification_catalog(db); db.commit()
    profile = _student_profile(db, user)
    xp = total_xp(db, user.id)
    now = datetime.now(timezone.utc)
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week_start = day_start - timedelta(days=day_start.weekday())
    def xp_since(start):
        return int(db.scalar(select(func.coalesce(func.sum(XpEvent.points), 0)).where(
            XpEvent.student_id == user.id, XpEvent.created_at >= start)) or 0)
    goals = {g.period: g.target_xp for g in db.scalars(select(GamificationGoal).where(
        GamificationGoal.student_id == user.id)).all()}
    counts = dict(db.execute(select(XpEvent.action, func.count()).where(
        XpEvent.student_id == user.id).group_by(XpEvent.action)).all())
    challenges = []
    for ch in db.scalars(select(Challenge).where(Challenge.is_active.is_(True))).all():
        done = db.scalar(select(ChallengeCompletion).where(
            ChallengeCompletion.student_id == user.id,
            ChallengeCompletion.challenge_id == ch.id)) is not None
        challenges.append({"code": ch.code, "title": ch.title, "description": ch.description,
                           "progress": min(counts.get(ch.action, 0), ch.target_count),
                           "target": ch.target_count, "reward_xp": ch.reward_xp,
                           "completed": done})
    earned = {sb.badge.code: sb for sb in db.scalars(select(StudentBadge).where(
        StudentBadge.student_id == user.id)).all()}
    return {
        **level_for_xp(xp),
        "streak_days": current_streak(db, user.id),
        "calm_mode": profile.calm_mode,
        "daily_goal": {"target_xp": goals.get("DAILY", 50), "earned_xp": xp_since(day_start)},
        "weekly_goal": {"target_xp": goals.get("WEEKLY", 250), "earned_xp": xp_since(week_start)},
        "badges": [{**{"code": b.code, "name": b.name, "description": b.description,
                       "icon": b.icon}, "earned": b.code in earned}
                   for b in db.scalars(select(Badge)).all()],
        "challenges": challenges,
        "recent_xp": [{"action": e.action, "points": e.points, "detail": e.detail,
                       "created_at": e.created_at.isoformat()}
                      for e in db.scalars(select(XpEvent).where(
                          XpEvent.student_id == user.id)
                          .order_by(XpEvent.created_at.desc()).limit(20)).all()],
        "rules_note": "XP is never removed and breaks never punish you; streaks simply pause.",
    }


@router.put("/gamification/goals")
def set_gamification_goal(payload: GamificationGoalIn, db: Session = Depends(get_db),
                          user: User = Depends(student_only)):
    goal = db.scalar(select(GamificationGoal).where(
        GamificationGoal.student_id == user.id,
        GamificationGoal.period == payload.period))
    if goal is None:
        goal = GamificationGoal(student_id=user.id, period=payload.period,
                                target_xp=payload.target_xp)
        db.add(goal)
    else:
        goal.target_xp = payload.target_xp
    db.commit()
    return {"period": payload.period, "target_xp": payload.target_xp}


@router.get("/gamification/leaderboard")
def leaderboard(db: Session = Depends(get_db), user: User = Depends(student_only)):
    """Opt-in only. Students who have not opted in (or who use calm mode)
    never appear, and no wellbeing data is involved at any point."""
    profile = _student_profile(db, user)
    # Filter opt-in/calm/active in the query itself: filtering after a
    # LIMIT would hide opted-in students ranked below non-opted-in earners.
    rows = db.execute(
        select(XpEvent.student_id, func.sum(XpEvent.points).label("xp"))
        .join(StudentProfile, StudentProfile.user_id == XpEvent.student_id)
        .join(User, User.id == XpEvent.student_id)
        .where(StudentProfile.leaderboard_opt_in.is_(True),
               StudentProfile.calm_mode.is_(False),
               User.status == AccountStatus.ACTIVE)
        .group_by(XpEvent.student_id).order_by(func.sum(XpEvent.points).desc())
        .limit(20)).all()
    entries = []
    for student_id, xp in rows:
        other = db.get(User, student_id)
        if not other:
            continue
        entries.append({"rank": len(entries) + 1, "full_name": other.full_name,
                        "xp": int(xp), "level": level_for_xp(int(xp))["level"],
                        "is_you": student_id == user.id})
        if len(entries) >= 20:
            break
    return {"items": entries, "you_opted_in": profile.leaderboard_opt_in,
            "calm_mode": profile.calm_mode,
            "note": "Only students who opted in are listed. Enable it in preferences to join."}
