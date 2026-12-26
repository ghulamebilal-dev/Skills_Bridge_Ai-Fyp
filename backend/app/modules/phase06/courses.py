"""Phase 06 LMS: categories, course CRUD/publish/moderation, explore,
enrolment, curriculum structure, materials, learning progress, completion
and certificates. Prefix /lms (mounted under /api/v1)."""
import json
import re
from datetime import timedelta

from fastapi import (APIRouter, Depends, File, Form, HTTPException, Query,
                     UploadFile)
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.audit import audit, notify
from app.core.config import get_settings
from app.core.deps import get_current_user, optional_user, require_roles
from app.core.phase2 import log_activity, rate_limit
from app.core.storage import get_storage
from app.db.models import (Course, ListingStatus, Review, Role, ServiceKind,
                           Subject, TeacherProfile, TeacherService,
                           TeachingMode, User, VerificationStatus)
from app.db.models_phase06 import (CourseCategory, CourseCertificate,
                                   CoursePrerequisite, LessonNote)
from app.db.models_phase2 import (CourseModule, Enrollment, EnrollmentStatus,
                                  Lesson, LessonMaterial, LessonProgress,
                                  PaymentStatus, PaymentTransaction)
from app.db.session import get_db
from app.modules.phase06.common import (
    IMAGE_EXTENSIONS, MATERIAL_EXTENSIONS, audit_admin, award_lms_xp,
    aware, can_access_content, category_out, certificate_out, certificate_pdf,
    check_module_complete, completion_breakdown, completion_config, config_out,
    course_lessons, course_modules, course_out, curriculum_out,
    enrolled_student_ids, enrollment_access, enrollment_any,
    evaluate_completion, file_download, get_course, is_owner,
    is_verified_teacher, iso, lesson_out, material_out, missing_prerequisites,
    module_lessons, now, progress_out, publish_validation, read_private,
    read_validated_upload, require_content_access, require_owner,
    require_owner_or_admin, sanitize_text, teacher_profile,
    validate_https_url, validate_video_url)
from app.modules.phase06.schemas import (
    CategoryIn, CategoryUpdateIn, CompletionConfigIn, CourseIn,
    CourseUpdateIn, HeartbeatIn, LessonIn, LessonUpdateIn, ModuleIn,
    ModuleUpdateIn, MoveIn, NoteIn, PrerequisitesIn, ReasonIn, ReorderIn,
    ReviewIn)

router = APIRouter(prefix="/lms", tags=["lms-courses"])
student_only = require_roles(Role.STUDENT)
teacher_only = require_roles(Role.TEACHER)
admin_only = require_roles(Role.ADMIN)


def _slug(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "category"
    return slug[:120]


def _subject_id(db: Session, name: str | None) -> str | None:
    if not name:
        return None
    subject = db.scalar(select(Subject).where(
        func.lower(Subject.name) == name.strip().lower()))
    if subject is None:
        subject = Subject(name=name.strip()[:120], slug=_slug(name))
        db.add(subject)
        db.flush()
    return subject.id


def _validate_category(db: Session, category_id: str | None) -> None:
    if category_id and db.get(CourseCategory, category_id) is None:
        raise HTTPException(400, "category_id does not exist")


def _set_prerequisites(db: Session, course: TeacherService,
                       prerequisite_ids: list[str]) -> None:
    ids = list(dict.fromkeys(prerequisite_ids))
    if course.id in ids:
        raise HTTPException(400, "A course cannot be its own prerequisite")
    for pid in ids:
        get_course(db, pid)  # 404 if not a real course
    for row in db.scalars(select(CoursePrerequisite).where(
            CoursePrerequisite.course_service_id == course.id)).all():
        db.delete(row)
    db.flush()
    for pid in ids:
        db.add(CoursePrerequisite(course_service_id=course.id,
                                  prerequisite_course_service_id=pid))


# --------------------------------------------------------------- categories --
@router.get("/categories")
def list_categories(include_inactive: bool = False,
                    db: Session = Depends(get_db),
                    user: User | None = Depends(optional_user)):
    query = select(CourseCategory).order_by(CourseCategory.sort_order,
                                            CourseCategory.name)
    if not (include_inactive and user and user.role == Role.ADMIN):
        query = query.where(CourseCategory.is_active.is_(True))
    rows = db.scalars(query).all()
    return {"items": [category_out(c) for c in rows], "total": len(rows)}


@router.post("/admin/categories", status_code=201)
def create_category(payload: CategoryIn, db: Session = Depends(get_db),
                    admin: User = Depends(admin_only)):
    slug = _slug(payload.name)
    if db.scalar(select(CourseCategory).where(
            (CourseCategory.slug == slug)
            | (func.lower(CourseCategory.name) == payload.name.strip().lower()))):
        raise HTTPException(409, "A category with this name already exists")
    category = CourseCategory(name=payload.name.strip(), slug=slug,
                              description=payload.description,
                              sort_order=payload.sort_order,
                              is_active=payload.is_active)
    db.add(category)
    db.flush()
    audit_admin(db, admin, "lms.category_create", "course_category", category.id)
    db.commit()
    db.refresh(category)
    return category_out(category)


@router.patch("/admin/categories/{category_id}")
def update_category(category_id: str, payload: CategoryUpdateIn,
                    db: Session = Depends(get_db),
                    admin: User = Depends(admin_only)):
    category = db.get(CourseCategory, category_id)
    if category is None:
        raise HTTPException(404, "Category not found")
    data = payload.model_dump(exclude_unset=True)
    if data.get("name"):
        clash = db.scalar(select(CourseCategory).where(
            func.lower(CourseCategory.name) == data["name"].strip().lower(),
            CourseCategory.id != category.id))
        if clash:
            raise HTTPException(409, "A category with this name already exists")
        category.name = data.pop("name").strip()
        category.slug = _slug(category.name)
    for key, value in data.items():
        if value is not None:
            setattr(category, key, value)
    audit_admin(db, admin, "lms.category_update", "course_category", category.id)
    db.commit()
    return category_out(category)


@router.delete("/admin/categories/{category_id}")
def delete_category(category_id: str, db: Session = Depends(get_db),
                    admin: User = Depends(admin_only)):
    category = db.get(CourseCategory, category_id)
    if category is None:
        raise HTTPException(404, "Category not found")
    in_use = db.scalar(select(func.count()).select_from(TeacherService).where(
        TeacherService.category_id == category.id)) or 0
    if in_use:
        raise HTTPException(
            409, f"Category is used by {in_use} course(s); deactivate it "
                 "instead (PATCH is_active=false)")
    db.delete(category)
    audit_admin(db, admin, "lms.category_delete", "course_category", category_id)
    db.commit()
    return {"detail": "Category deleted"}


# ------------------------------------------------------------------- create --
@router.post("/courses", status_code=201)
def create_course(payload: CourseIn, db: Session = Depends(get_db),
                  user: User = Depends(teacher_only)):
    """Any teacher may create a DRAFT. Only verified teachers can publish
    (see publish endpoint); the response says so plainly."""
    profile = teacher_profile(db, user)
    _validate_category(db, payload.category_id)
    course = TeacherService(
        teacher_id=profile.id, kind=ServiceKind.COURSE, title=payload.title.strip(),
        description=payload.description, subject_id=_subject_id(db, payload.subject_name),
        level_code=payload.level_code, price_pkr=payload.price_pkr,
        duration_minutes=60, mode=TeachingMode.ONLINE, status=ListingStatus.DRAFT,
        category_id=payload.category_id, difficulty=payload.difficulty,
        objectives_json=json.dumps(payload.objectives),
        prerequisites_text=payload.prerequisites_text,
        prerequisite_mode=payload.prerequisite_mode, language=payload.language,
        total_duration_minutes=payload.total_duration_minutes)
    db.add(course)
    db.flush()
    db.add(Course(service_id=course.id, total_sessions=1,
                  curriculum=payload.prerequisites_text))
    _set_prerequisites(db, course, payload.prerequisite_course_ids)
    completion_config(db, course.id)
    audit(db, user, "lms.course_create", "course", course.id)
    db.commit()
    db.refresh(course)
    data = course_out(db, course, user)
    data["publish_block_reason"] = (
        None if is_verified_teacher(user) else
        "Your teacher account is not verified yet: this course stays a "
        "draft until an admin verifies you.")
    return data


@router.get("/courses/mine")
def my_courses(db: Session = Depends(get_db), user: User = Depends(teacher_only)):
    profile = teacher_profile(db, user)
    rows = db.scalars(select(TeacherService).where(
        TeacherService.teacher_id == profile.id,
        TeacherService.kind == ServiceKind.COURSE)
        .order_by(TeacherService.created_at.desc())).all()
    return {"items": [course_out(db, c, user) for c in rows], "total": len(rows)}


def _published_query(db: Session):
    return [c for c in db.scalars(select(TeacherService).where(
        TeacherService.kind == ServiceKind.COURSE,
        TeacherService.status == ListingStatus.APPROVED)).all()
        if c.teacher and c.teacher.verification_status == VerificationStatus.VERIFIED
        and c.teacher.user.status.value == "ACTIVE"]


@router.get("/explore")
@router.get("/courses")
def explore_courses(q: str | None = None, category_id: str | None = None,
                    difficulty: str | None = None, price: str | None = None,
                    max_price: int | None = Query(default=None, ge=0),
                    language: str | None = None, sort: str = "newest",
                    limit: int = Query(default=50, ge=1, le=200),
                    offset: int = Query(default=0, ge=0),
                    db: Session = Depends(get_db),
                    user: User | None = Depends(optional_user)):
    """Published courses by verified teachers only."""
    if price is not None and price not in ("free", "paid"):
        raise HTTPException(400, "price must be free or paid")
    rows = _published_query(db)
    out = []
    for course in rows:
        if q and q.lower() not in (course.title + " " + course.description).lower():
            continue
        if category_id and course.category_id != category_id:
            continue
        if difficulty and course.difficulty != difficulty:
            continue
        if price == "free" and course.price_pkr != 0:
            continue
        if price == "paid" and course.price_pkr == 0:
            continue
        if max_price is not None and course.price_pkr > max_price:
            continue
        if language and course.language.lower() != language.lower():
            continue
        out.append(course)
    if sort == "price_asc":
        out.sort(key=lambda c: c.price_pkr)
    elif sort == "price_desc":
        out.sort(key=lambda c: -c.price_pkr)
    elif sort == "rating":
        from app.modules.phase06.common import course_rating
        out.sort(key=lambda c: -(course_rating(db, c.id) or {"average": 0})["average"])
    else:
        out.sort(key=lambda c: aware(c.published_at or c.created_at), reverse=True)
    total = len(out)
    page = out[offset:offset + limit]
    return {"items": [course_out(db, c, user) for c in page], "total": total,
            "limit": limit, "offset": offset}


@router.get("/courses/{course_id}")
def course_detail(course_id: str, db: Session = Depends(get_db),
                  user: User | None = Depends(optional_user)):
    course = get_course(db, course_id)
    full = can_access_content(db, course, user)
    pending = bool(user and user.role == Role.STUDENT
                   and enrollment_any(db, user.id, course.id))
    if course.status != ListingStatus.APPROVED and not full and not pending:
        raise HTTPException(404, "Course not found")
    data = course_out(db, course, user)
    # Non-enrolled viewers get the curriculum outline (titles/durations)
    # without lesson content; preview lessons stay accessible.
    data["modules"] = curriculum_out(db, course, user, full_content=full)
    data["course_materials"] = (
        [material_out(m) for m in db.scalars(select(LessonMaterial).where(
            LessonMaterial.course_service_id == course.id,
            LessonMaterial.lesson_id.is_(None))).all()] if full else [])
    if user and user.role == Role.STUDENT and enrollment_access(db, user.id, course.id):
        data["completion"] = completion_breakdown(db, user.id, course)
    return data


@router.patch("/courses/{course_id}")
def update_course(course_id: str, payload: CourseUpdateIn,
                  db: Session = Depends(get_db), user: User = Depends(teacher_only)):
    course = get_course(db, course_id)
    require_owner(course, user)
    if course.status == ListingStatus.ARCHIVED:
        raise HTTPException(409, "Archived courses cannot be edited")
    data = payload.model_dump(exclude_unset=True)
    if "category_id" in data:
        _validate_category(db, data["category_id"])
        course.category_id = data.pop("category_id")
    if data.get("subject_name"):
        course.subject_id = _subject_id(db, data.pop("subject_name"))
    else:
        data.pop("subject_name", None)
    if "objectives" in data and data["objectives"] is not None:
        course.objectives_json = json.dumps(data.pop("objectives"))
    else:
        data.pop("objectives", None)
    for key, value in data.items():
        if value is not None:
            setattr(course, key, value)
    audit(db, user, "lms.course_update", "course", course.id)
    db.commit()
    return course_out(db, course, user)


@router.delete("/courses/{course_id}")
def delete_course(course_id: str, db: Session = Depends(get_db),
                  user: User = Depends(teacher_only)):
    """Unpublished (draft/rejected) with no enrolments: hard delete.
    Published/pending/suspended: archive (enrolled students keep records)."""
    course = get_course(db, course_id)
    require_owner(course, user)
    if course.status == ListingStatus.ARCHIVED:
        raise HTTPException(409, "Course is already archived")
    enrolments = db.scalar(select(func.count()).select_from(Enrollment).where(
        Enrollment.course_service_id == course.id)) or 0
    if course.status in (ListingStatus.DRAFT, ListingStatus.REJECTED) and not enrolments:
        db.delete(course)
        audit(db, user, "lms.course_delete", "course", course_id)
        db.commit()
        return {"detail": "Course deleted", "lms_status": "deleted"}
    course.status = ListingStatus.ARCHIVED
    audit(db, user, "lms.course_archive", "course", course.id)
    db.commit()
    return {"detail": "Course archived (published courses are archived, not deleted)",
            "lms_status": "archived"}


@router.post("/courses/{course_id}/thumbnail")
async def upload_thumbnail(course_id: str, file: UploadFile = File(...),
                           db: Session = Depends(get_db),
                           user: User = Depends(teacher_only)):
    course = get_course(db, course_id)
    require_owner(course, user)
    data, ext, _kind = await read_validated_upload(file, IMAGE_EXTENSIONS, max_mb=5)
    key = get_storage().save("public", data, ext)
    if course.thumbnail_key:
        get_storage().delete("public", course.thumbnail_key)
    course.thumbnail_key = key
    db.commit()
    return {"thumbnail_url": f"/api/v1/files/public/{key}"}


@router.get("/courses/{course_id}/preview")
def preview_course(course_id: str, db: Session = Depends(get_db),
                   user: User = Depends(get_current_user)):
    course = get_course(db, course_id)
    require_owner_or_admin(course, user)
    data = course_out(db, course, user)
    data["modules"] = curriculum_out(db, course, user, full_content=True)
    data["publish_problems"] = publish_validation(db, course)
    data["moderation_enabled"] = get_settings().course_moderation_enabled
    data["teacher_verified"] = bool(
        course.teacher
        and course.teacher.verification_status == VerificationStatus.VERIFIED)
    return data


@router.post("/courses/{course_id}/publish")
def publish_course(course_id: str, db: Session = Depends(get_db),
                   user: User = Depends(teacher_only)):
    course = get_course(db, course_id)
    require_owner(course, user)
    if not is_verified_teacher(user):
        raise HTTPException(
            403, "Only verified teachers can publish courses. Your course "
                 "remains a draft until an admin verifies your account.")
    if course.status == ListingStatus.APPROVED:
        raise HTTPException(409, "Course is already published")
    if course.status == ListingStatus.SUSPENDED:
        raise HTTPException(409, "Course is suspended by an admin and cannot "
                                 "be republished by the teacher")
    if course.status == ListingStatus.ARCHIVED:
        raise HTTPException(409, "Archived courses cannot be published")
    problems = publish_validation(db, course)
    if problems:
        raise HTTPException(400, {"message": "Course is not ready to publish",
                                  "problems": problems})
    if get_settings().course_moderation_enabled:
        course.status = ListingStatus.PENDING_REVIEW
        detail = "Course submitted for admin approval (COURSE_MODERATION_ENABLED)"
    else:
        course.status = ListingStatus.APPROVED
        course.published_at = now()
        detail = "Course published"
    course.moderation_note = None
    audit(db, user, "lms.course_publish", "course", course.id, detail)
    db.commit()
    return {"detail": detail, "lms_status": course_out(db, course, user)["lms_status"],
            "course": course_out(db, course, user)}


@router.post("/courses/{course_id}/unpublish")
def unpublish_course(course_id: str, db: Session = Depends(get_db),
                     user: User = Depends(teacher_only)):
    course = get_course(db, course_id)
    require_owner(course, user)
    if course.status not in (ListingStatus.APPROVED, ListingStatus.PENDING_REVIEW):
        raise HTTPException(409, "Only a published or pending course can be unpublished")
    course.status = ListingStatus.DRAFT
    audit(db, user, "lms.course_unpublish", "course", course.id)
    db.commit()
    return {"detail": "Course unpublished (draft)", "lms_status": "draft"}


@router.put("/courses/{course_id}/prerequisites")
def set_prerequisites(course_id: str, payload: PrerequisitesIn,
                      db: Session = Depends(get_db),
                      user: User = Depends(teacher_only)):
    course = get_course(db, course_id)
    require_owner(course, user)
    _set_prerequisites(db, course, payload.prerequisite_course_ids)
    if payload.prerequisite_mode:
        course.prerequisite_mode = payload.prerequisite_mode
    db.commit()
    return course_out(db, course, user)


@router.get("/courses/{course_id}/completion-config")
def get_completion_config(course_id: str, db: Session = Depends(get_db),
                          user: User = Depends(get_current_user)):
    course = get_course(db, course_id)
    if not can_access_content(db, course, user):
        raise HTTPException(403, "Enroll in this course to see its completion requirements")
    return config_out(completion_config(db, course.id))


@router.put("/courses/{course_id}/completion-config")
def set_completion_config(course_id: str, payload: CompletionConfigIn,
                          db: Session = Depends(get_db),
                          user: User = Depends(teacher_only)):
    course = get_course(db, course_id)
    require_owner(course, user)
    cfg = completion_config(db, course.id)
    for key, value in payload.model_dump().items():
        setattr(cfg, key, value)
    audit(db, user, "lms.completion_config", "course", course.id)
    db.commit()
    return config_out(cfg)


# ------------------------------------------------------------- admin courses --
@router.get("/admin/courses")
def admin_courses(status: str | None = None, db: Session = Depends(get_db),
                  admin: User = Depends(admin_only)):
    rows = db.scalars(select(TeacherService).where(
        TeacherService.kind == ServiceKind.COURSE)
        .order_by(TeacherService.created_at.desc())).all()
    items = [item for item in (course_out(db, c, admin) for c in rows)
             if status is None or item["lms_status"] == status]
    return {"items": items, "total": len(items),
            "moderation_enabled": get_settings().course_moderation_enabled}


def _admin_course_decision(db, admin, course_id, action, new_status, reason,
                           notify_title):
    course = get_course(db, course_id)
    course.status = new_status
    course.moderation_note = reason
    if new_status == ListingStatus.APPROVED:
        course.published_at = now()
    audit_admin(db, admin, action, "course", course.id, reason)
    if course.teacher:
        notify(db, course.teacher.user_id, "course_moderation", notify_title,
               f"'{course.title}' is now {course_out(db, course)['lms_status']}"
               + (f". Reason: {reason}" if reason else "."),
               f"/courses/{course.id}")
    db.commit()
    return course_out(db, course, admin)


@router.post("/admin/courses/{course_id}/approve")
def admin_approve_course(course_id: str, payload: ReasonIn,
                         db: Session = Depends(get_db),
                         admin: User = Depends(admin_only)):
    course = get_course(db, course_id)
    if course.status not in (ListingStatus.PENDING_REVIEW, ListingStatus.SUSPENDED):
        raise HTTPException(409, "Only pending-approval or suspended courses can be approved")
    problems = publish_validation(db, course)
    if problems:
        raise HTTPException(400, {"message": "Course does not meet publish requirements",
                                  "problems": problems})
    return _admin_course_decision(db, admin, course_id, "lms.admin_course_approve",
                                  ListingStatus.APPROVED, payload.reason,
                                  "Course approved")


@router.post("/admin/courses/{course_id}/reject")
def admin_reject_course(course_id: str, payload: ReasonIn,
                        db: Session = Depends(get_db),
                        admin: User = Depends(admin_only)):
    if not payload.reason:
        raise HTTPException(400, "A rejection reason is required")
    course = get_course(db, course_id)
    if course.status != ListingStatus.PENDING_REVIEW:
        raise HTTPException(409, "Only pending-approval courses can be rejected")
    return _admin_course_decision(db, admin, course_id, "lms.admin_course_reject",
                                  ListingStatus.REJECTED, payload.reason,
                                  "Course rejected")


@router.post("/admin/courses/{course_id}/suspend")
def admin_suspend_course(course_id: str, payload: ReasonIn,
                         db: Session = Depends(get_db),
                         admin: User = Depends(admin_only)):
    if not payload.reason:
        raise HTTPException(400, "A suspension reason is required")
    course = get_course(db, course_id)
    if course.status != ListingStatus.APPROVED:
        raise HTTPException(409, "Only published courses can be suspended")
    return _admin_course_decision(db, admin, course_id, "lms.admin_course_suspend",
                                  ListingStatus.SUSPENDED, payload.reason,
                                  "Course suspended")


@router.post("/admin/courses/{course_id}/restore")
def admin_restore_course(course_id: str, payload: ReasonIn,
                         db: Session = Depends(get_db),
                         admin: User = Depends(admin_only)):
    course = get_course(db, course_id)
    if course.status != ListingStatus.SUSPENDED:
        raise HTTPException(409, "Only suspended courses can be restored")
    return _admin_course_decision(db, admin, course_id, "lms.admin_course_restore",
                                  ListingStatus.APPROVED, payload.reason,
                                  "Course restored")


# ---------------------------------------------------------------- enrolment --
@router.post("/courses/{course_id}/enroll", status_code=201)
def enroll(course_id: str, db: Session = Depends(get_db),
           user: User = Depends(student_only)):
    course = get_course(db, course_id)
    if (course.status != ListingStatus.APPROVED or not course.teacher
            or course.teacher.verification_status != VerificationStatus.VERIFIED
            or course.teacher.user.status.value != "ACTIVE"):
        raise HTTPException(404, "Course is not available for enrollment")
    existing = db.scalar(select(Enrollment).where(
        Enrollment.student_id == user.id,
        Enrollment.course_service_id == course.id))
    if existing and existing.status != EnrollmentStatus.CANCELLED:
        raise HTTPException(409, "Already enrolled in this course")
    missing = missing_prerequisites(db, user.id, course)
    if missing and course.prerequisite_mode == "block":
        raise HTTPException(403, {
            "message": "Complete the prerequisite course(s) before enrolling",
            "missing_prerequisites": missing})
    already_paid = db.scalar(select(PaymentTransaction.id).where(
        PaymentTransaction.course_service_id == course.id,
        PaymentTransaction.payer_id == user.id,
        PaymentTransaction.status.in_((PaymentStatus.SUCCEEDED,
                                       PaymentStatus.PARTIALLY_REFUNDED)))) is not None
    needs_payment = course.price_pkr > 0 and not already_paid
    target = (EnrollmentStatus.PENDING_PAYMENT if needs_payment
              else EnrollmentStatus.ACTIVE)
    if existing:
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
    warnings = ([{"type": "prerequisite_incomplete",
                  "missing_prerequisites": missing}] if missing else [])
    if needs_payment:
        notify(db, user.id, "course_enrollment", "Enrollment pending payment",
               f"Complete checkout to unlock '{course.title}'.",
               f"/courses/{course.id}")
        db.commit()
        return {"id": enrollment.id, "course_id": course.id,
                "status": enrollment.status.value, "price_pkr": course.price_pkr,
                "warnings": warnings,
                "payment": {"required": True, "mode": "sandbox",
                            "sandbox_label": "SANDBOX — simulated payment, "
                                             "no real money moves",
                            "checkout_url": "/api/v1/payments/checkout",
                            "checkout_body": {"course_service_id": course.id},
                            "then": "POST /api/v1/payments/{transaction_id}"
                                    "/sandbox-pay {\"outcome\": \"success\"}"}}
    award_lms_xp(db, user.id, "course_enroll", f"enroll:{enrollment.id}",
                 course.title, "course", course.id)
    log_activity(db, user.id, "course_enrolled", "course", course.id)
    notify(db, course.teacher.user_id, "course_enrollment", "New course enrollment",
           f"{user.full_name} enrolled in '{course.title}'.", "/dashboard/teacher")
    notify(db, user.id, "course_enrollment", "Enrollment confirmed",
           f"You are enrolled in '{course.title}'.", f"/courses/{course.id}",
           template="enrollment",
           context={"course_title": course.title,
                    "course_url": f"/courses/{course.id}"})
    db.commit()
    return {"id": enrollment.id, "course_id": course.id,
            "status": enrollment.status.value, "price_pkr": course.price_pkr,
            "warnings": warnings, "payment": {"required": False}}


@router.get("/my-learning")
def my_learning(db: Session = Depends(get_db), user: User = Depends(student_only)):
    rows = db.scalars(select(Enrollment).where(
        Enrollment.student_id == user.id,
        Enrollment.status != EnrollmentStatus.CANCELLED)
        .order_by(Enrollment.created_at.desc())).all()
    items = []
    for enr in rows:
        course = db.get(TeacherService, enr.course_service_id)
        if course is None:
            continue
        item = course_out(db, course, user)
        item["enrollment"] = {
            "id": enr.id, "status": enr.status.value,
            "enrolled_at": iso(enr.created_at),
            "completed_at": iso(enr.completed_at),
            "last_lesson_id": enr.last_lesson_id,
            "last_accessed_at": iso(enr.last_accessed_at)}
        items.append(item)
    return {"items": items, "total": len(items)}


@router.get("/courses/{course_id}/students")
def course_students(course_id: str, db: Session = Depends(get_db),
                    user: User = Depends(get_current_user)):
    course = get_course(db, course_id)
    require_owner_or_admin(course, user)
    rows = db.scalars(select(Enrollment).where(
        Enrollment.course_service_id == course.id,
        Enrollment.status != EnrollmentStatus.CANCELLED)).all()
    out = []
    for enr in rows:
        student = db.get(User, enr.student_id)
        out.append({"student_id": enr.student_id,
                    "full_name": student.full_name if student else None,
                    "email": student.email if student else None,
                    "status": enr.status.value,
                    "enrolled_at": iso(enr.created_at),
                    "completed_at": iso(enr.completed_at),
                    "progress": progress_out(db, enr.student_id, course.id)})
    return {"items": out, "total": len(out)}


@router.post("/courses/{course_id}/reviews", status_code=201,
             dependencies=[Depends(rate_limit("lms-review", limit=20))])
def create_review(course_id: str, payload: ReviewIn, db: Session = Depends(get_db),
                  user: User = Depends(student_only)):
    course = get_course(db, course_id)
    if enrollment_access(db, user.id, course.id) is None:
        raise HTTPException(403, "Only enrolled students can review this course")
    if db.scalar(select(Review).where(Review.student_id == user.id,
                                      Review.course_service_id == course.id)):
        raise HTTPException(409, "You have already reviewed this course")
    review = Review(booking_id=None, course_service_id=course.id,
                    student_id=user.id, teacher_id=course.teacher_id,
                    rating=payload.rating, comment=payload.comment)
    db.add(review)
    try:
        with db.begin_nested():
            db.flush()
    except IntegrityError:
        raise HTTPException(409, "You have already reviewed this course")
    db.commit()
    return {"id": review.id, "course_id": course.id, "rating": review.rating,
            "comment": review.comment, "created_at": iso(review.created_at)}


@router.get("/courses/{course_id}/reviews")
def list_reviews(course_id: str, db: Session = Depends(get_db),
                 user: User | None = Depends(optional_user)):
    course = get_course(db, course_id)
    rows = db.scalars(select(Review).where(
        Review.course_service_id == course.id)
        .order_by(Review.created_at.desc())).all()
    items = []
    for r in rows:
        student = db.get(User, r.student_id)
        items.append({"id": r.id, "student_name": student.full_name if student else None,
                      "rating": r.rating, "comment": r.comment,
                      "created_at": iso(r.created_at)})
    from app.modules.phase06.common import course_rating
    return {"items": items, "rating": course_rating(db, course.id)}


# ---------------------------------------------------------------- structure --
def _get_module(db: Session, course: TeacherService, module_id: str) -> CourseModule:
    module = db.get(CourseModule, module_id)
    if module is None or module.course_service_id != course.id:
        raise HTTPException(404, "Module not found")
    return module


def _get_lesson(db: Session, course: TeacherService, lesson_id: str) -> Lesson:
    lesson = db.get(Lesson, lesson_id)
    if lesson is None:
        raise HTTPException(404, "Lesson not found")
    module = db.get(CourseModule, lesson.module_id)
    if module is None or module.course_service_id != course.id:
        raise HTTPException(404, "Lesson not found")
    return lesson


def _module_out(module: CourseModule) -> dict:
    return {"id": module.id, "course_id": module.course_service_id,
            "title": module.title, "description": module.description,
            "order_index": module.sort_order}


def _validate_lesson_fields(lesson_type: str, video_url: str | None,
                            external_url: str | None) -> None:
    if video_url:
        validate_video_url(video_url)
    if external_url:
        validate_https_url(external_url, "external_url")
    if lesson_type == "video" and not video_url:
        raise HTTPException(400, "video lessons require video_url")
    if lesson_type == "external" and not external_url:
        raise HTTPException(400, "external lessons require external_url")


@router.post("/courses/{course_id}/modules", status_code=201)
def add_module(course_id: str, payload: ModuleIn, db: Session = Depends(get_db),
               user: User = Depends(teacher_only)):
    course = get_course(db, course_id)
    require_owner(course, user)
    order = payload.order_index
    if order is None:
        order = len(course_modules(db, course.id))
    module = CourseModule(course_service_id=course.id, title=payload.title,
                          description=payload.description, sort_order=order)
    db.add(module)
    db.commit()
    db.refresh(module)
    return _module_out(module)


@router.patch("/courses/{course_id}/modules/{module_id}")
def update_module(course_id: str, module_id: str, payload: ModuleUpdateIn,
                  db: Session = Depends(get_db), user: User = Depends(teacher_only)):
    course = get_course(db, course_id)
    require_owner(course, user)
    module = _get_module(db, course, module_id)
    data = payload.model_dump(exclude_unset=True)
    if data.get("title"):
        module.title = data["title"]
    if "description" in data:
        module.description = data["description"]
    if data.get("order_index") is not None:
        module.sort_order = data["order_index"]
    db.commit()
    return _module_out(module)


@router.delete("/courses/{course_id}/modules/{module_id}")
def delete_module(course_id: str, module_id: str, db: Session = Depends(get_db),
                  user: User = Depends(teacher_only)):
    course = get_course(db, course_id)
    require_owner(course, user)
    module = _get_module(db, course, module_id)
    db.delete(module)
    db.commit()
    return {"detail": "Module deleted"}


def _reorder(rows: list, ordered_ids: list[str], label: str) -> None:
    by_id = {r.id: r for r in rows}
    if set(ordered_ids) != set(by_id) or len(ordered_ids) != len(rows):
        raise HTTPException(
            400, f"ordered_ids must list every {label} id exactly once")
    for index, row_id in enumerate(ordered_ids):
        by_id[row_id].sort_order = index


@router.post("/courses/{course_id}/modules/reorder")
def reorder_modules(course_id: str, payload: ReorderIn,
                    db: Session = Depends(get_db),
                    user: User = Depends(teacher_only)):
    course = get_course(db, course_id)
    require_owner(course, user)
    _reorder(course_modules(db, course.id), payload.ordered_ids, "module")
    db.commit()
    return {"items": [_module_out(m) for m in course_modules(db, course.id)]}


@router.post("/courses/{course_id}/modules/{module_id}/move")
def move_module(course_id: str, module_id: str, payload: MoveIn,
                db: Session = Depends(get_db), user: User = Depends(teacher_only)):
    course = get_course(db, course_id)
    require_owner(course, user)
    modules = course_modules(db, course.id)
    ids = [m.id for m in modules]
    if module_id not in ids:
        raise HTTPException(404, "Module not found")
    index = ids.index(module_id)
    swap = index - 1 if payload.direction == "up" else index + 1
    if 0 <= swap < len(ids):
        ids[index], ids[swap] = ids[swap], ids[index]
        _reorder(modules, ids, "module")
        db.commit()
    return {"items": [_module_out(m) for m in course_modules(db, course.id)]}


@router.post("/courses/{course_id}/modules/{module_id}/lessons", status_code=201)
def add_lesson(course_id: str, module_id: str, payload: LessonIn,
               db: Session = Depends(get_db), user: User = Depends(teacher_only)):
    course = get_course(db, course_id)
    require_owner(course, user)
    module = _get_module(db, course, module_id)
    _validate_lesson_fields(payload.lesson_type, payload.video_url,
                            payload.external_url)
    order = payload.order_index
    if order is None:
        order = len(module_lessons(db, module.id))
    lesson = Lesson(module_id=module.id, title=payload.title,
                    lesson_type=payload.lesson_type,
                    content=sanitize_text(payload.content),
                    video_url=payload.video_url, external_url=payload.external_url,
                    duration_minutes=payload.duration_minutes, sort_order=order,
                    is_preview=payload.is_preview)
    db.add(lesson)
    db.commit()
    db.refresh(lesson)
    return lesson_out(lesson, accessible=True)


@router.patch("/courses/{course_id}/lessons/{lesson_id}")
def update_lesson(course_id: str, lesson_id: str, payload: LessonUpdateIn,
                  db: Session = Depends(get_db), user: User = Depends(teacher_only)):
    course = get_course(db, course_id)
    require_owner(course, user)
    lesson = _get_lesson(db, course, lesson_id)
    data = payload.model_dump(exclude_unset=True)
    if data.get("module_id"):
        lesson.module_id = _get_module(db, course, data.pop("module_id")).id
    else:
        data.pop("module_id", None)
    new_type = data.get("lesson_type") or lesson.lesson_type
    new_video = data["video_url"] if "video_url" in data else lesson.video_url
    new_external = data["external_url"] if "external_url" in data else lesson.external_url
    _validate_lesson_fields(new_type, new_video, new_external)
    if "content" in data:
        lesson.content = sanitize_text(data.pop("content"))
    if "order_index" in data and data["order_index"] is not None:
        lesson.sort_order = data.pop("order_index")
    else:
        data.pop("order_index", None)
    for key, value in data.items():
        if value is not None:
            setattr(lesson, key, value)
    db.commit()
    return lesson_out(lesson, accessible=True)


@router.delete("/courses/{course_id}/lessons/{lesson_id}")
def delete_lesson(course_id: str, lesson_id: str, db: Session = Depends(get_db),
                  user: User = Depends(teacher_only)):
    course = get_course(db, course_id)
    require_owner(course, user)
    lesson = _get_lesson(db, course, lesson_id)
    db.delete(lesson)
    db.commit()
    return {"detail": "Lesson deleted"}


@router.post("/courses/{course_id}/modules/{module_id}/lessons/reorder")
def reorder_lessons(course_id: str, module_id: str, payload: ReorderIn,
                    db: Session = Depends(get_db),
                    user: User = Depends(teacher_only)):
    course = get_course(db, course_id)
    require_owner(course, user)
    module = _get_module(db, course, module_id)
    _reorder(module_lessons(db, module.id), payload.ordered_ids, "lesson")
    db.commit()
    return {"items": [lesson_out(l, accessible=True)
                      for l in module_lessons(db, module.id)]}


@router.post("/courses/{course_id}/lessons/{lesson_id}/move")
def move_lesson(course_id: str, lesson_id: str, payload: MoveIn,
                db: Session = Depends(get_db), user: User = Depends(teacher_only)):
    course = get_course(db, course_id)
    require_owner(course, user)
    lesson = _get_lesson(db, course, lesson_id)
    lessons = module_lessons(db, lesson.module_id)
    ids = [l.id for l in lessons]
    index = ids.index(lesson_id)
    swap = index - 1 if payload.direction == "up" else index + 1
    if 0 <= swap < len(ids):
        ids[index], ids[swap] = ids[swap], ids[index]
        _reorder(lessons, ids, "lesson")
        db.commit()
    return {"items": [lesson_out(l, accessible=True)
                      for l in module_lessons(db, lesson.module_id)]}


# ---------------------------------------------------------------- materials --
async def _upload_material(db, course, user, title, file, lesson_id=None):
    data, ext, kind = await read_validated_upload(file, MATERIAL_EXTENSIONS)
    key = get_storage().save("private", data, ext)
    material = LessonMaterial(
        lesson_id=lesson_id, course_service_id=course.id, uploaded_by=user.id,
        material_kind=kind, title=title[:200], storage_key=key,
        original_filename=(file.filename or "material")[:255],
        content_type=file.content_type or "application/octet-stream",
        size_bytes=len(data))
    db.add(material)
    db.commit()
    db.refresh(material)
    return material_out(material)


@router.post("/courses/{course_id}/materials", status_code=201,
             dependencies=[Depends(rate_limit("lms-upload", limit=60))])
async def upload_course_material(course_id: str, title: str = Form(...),
                                 file: UploadFile = File(...),
                                 db: Session = Depends(get_db),
                                 user: User = Depends(teacher_only)):
    course = get_course(db, course_id)
    require_owner(course, user)
    return await _upload_material(db, course, user, title, file)


@router.post("/courses/{course_id}/lessons/{lesson_id}/materials", status_code=201,
             dependencies=[Depends(rate_limit("lms-upload", limit=60))])
async def upload_lesson_material(course_id: str, lesson_id: str,
                                 title: str = Form(...),
                                 file: UploadFile = File(...),
                                 db: Session = Depends(get_db),
                                 user: User = Depends(teacher_only)):
    course = get_course(db, course_id)
    require_owner(course, user)
    lesson = _get_lesson(db, course, lesson_id)
    return await _upload_material(db, course, user, title, file, lesson.id)


def _material_course(db: Session, material: LessonMaterial) -> TeacherService:
    course_id = material.course_service_id
    if course_id is None and material.lesson_id:
        lesson = db.get(Lesson, material.lesson_id)
        module = db.get(CourseModule, lesson.module_id) if lesson else None
        course_id = module.course_service_id if module else None
    if course_id is None:
        raise HTTPException(404, "Material not found")
    return get_course(db, course_id)


@router.get("/courses/{course_id}/materials")
def list_materials(course_id: str, db: Session = Depends(get_db),
                   user: User = Depends(get_current_user)):
    course = get_course(db, course_id)
    require_content_access(db, course, user)
    lesson_ids = [l.id for l in course_lessons(db, course.id)]
    rows = db.scalars(select(LessonMaterial).where(
        (LessonMaterial.course_service_id == course.id)
        | (LessonMaterial.lesson_id.in_(lesson_ids) if lesson_ids
           else LessonMaterial.id.is_(None)))
        .order_by(LessonMaterial.created_at.desc())).all()
    return {"items": [material_out(m) for m in rows], "total": len(rows)}


@router.get("/materials/{material_id}")
def material_metadata(material_id: str, db: Session = Depends(get_db),
                      user: User = Depends(get_current_user)):
    material = db.get(LessonMaterial, material_id)
    if material is None:
        raise HTTPException(404, "Material not found")
    course = _material_course(db, material)
    require_content_access(db, course, user)
    return material_out(material)


@router.get("/materials/{material_id}/download")
def download_material(material_id: str, db: Session = Depends(get_db),
                      user: User = Depends(get_current_user)):
    material = db.get(LessonMaterial, material_id)
    if material is None:
        raise HTTPException(404, "Material not found")
    course = _material_course(db, material)
    require_content_access(db, course, user)
    return file_download(read_private(material.storage_key),
                         material.original_filename, material.content_type)


@router.delete("/materials/{material_id}")
def delete_material(material_id: str, db: Session = Depends(get_db),
                    user: User = Depends(get_current_user)):
    material = db.get(LessonMaterial, material_id)
    if material is None:
        raise HTTPException(404, "Material not found")
    course = _material_course(db, material)
    require_owner_or_admin(course, user)
    get_storage().delete("private", material.storage_key)
    db.delete(material)
    db.commit()
    return {"detail": "Material deleted"}


# ----------------------------------------------------------------- learning --
@router.get("/courses/{course_id}/learn")
def learn_course(course_id: str, db: Session = Depends(get_db),
                 user: User = Depends(get_current_user)):
    course = get_course(db, course_id)
    require_content_access(db, course, user)
    data = course_out(db, course, user)
    data["modules"] = curriculum_out(db, course, user, full_content=True)
    data["course_materials"] = [material_out(m) for m in db.scalars(
        select(LessonMaterial).where(
            LessonMaterial.course_service_id == course.id,
            LessonMaterial.lesson_id.is_(None))).all()]
    if user.role == Role.STUDENT:
        enr = enrollment_access(db, user.id, course.id)
        if enr:
            enr.last_accessed_at = now()
            db.commit()
        data["progress"] = progress_out(db, user.id, course.id)
        data["completion"] = completion_breakdown(db, user.id, course)
    return data


def _progress_row(db: Session, student_id: str, lesson_id: str) -> LessonProgress:
    row = db.scalar(select(LessonProgress).where(
        LessonProgress.student_id == student_id,
        LessonProgress.lesson_id == lesson_id))
    if row is None:
        row = LessonProgress(student_id=student_id, lesson_id=lesson_id)
        db.add(row)
        try:
            with db.begin_nested():
                db.flush()
        except IntegrityError:
            row = db.scalar(select(LessonProgress).where(
                LessonProgress.student_id == student_id,
                LessonProgress.lesson_id == lesson_id))
    return row


def _complete_lesson(db: Session, course: TeacherService, lesson: Lesson,
                     user: User) -> dict:
    enrollment = enrollment_access(db, user.id, course.id)
    if enrollment is None:
        raise HTTPException(403, "Enroll in this course before marking lessons complete")
    progress = _progress_row(db, user.id, lesson.id)
    first = not progress.completed
    progress.completed = True
    progress.completed_at = progress.completed_at or now()
    enrollment.last_lesson_id = lesson.id
    enrollment.last_accessed_at = now()
    db.flush()
    xp = None
    if first:
        xp = award_lms_xp(db, user.id, "lesson_complete",
                          f"lesson:{user.id}:{lesson.id}", lesson.title,
                          "lesson", lesson.id)
        log_activity(db, user.id, "lesson_completed", "lesson", lesson.id)
    module_xp = check_module_complete(db, user.id, lesson)
    completion = evaluate_completion(db, enrollment, course, user)
    db.commit()
    return {"lesson_id": lesson.id, "completed": True,
            "progress": progress_out(db, user.id, course.id),
            "xp_award": xp, "module_xp_award": module_xp,
            "enrollment_status": enrollment.status.value,
            "completion": completion}


@router.post("/courses/{course_id}/lessons/{lesson_id}/complete")
def complete_lesson(course_id: str, lesson_id: str, db: Session = Depends(get_db),
                    user: User = Depends(student_only)):
    course = get_course(db, course_id)
    lesson = _get_lesson(db, course, lesson_id)
    return _complete_lesson(db, course, lesson, user)


@router.post("/courses/{course_id}/lessons/{lesson_id}/heartbeat",
             dependencies=[Depends(rate_limit("lms-heartbeat", limit=120))])
def lesson_heartbeat(course_id: str, lesson_id: str, payload: HeartbeatIn,
                     db: Session = Depends(get_db),
                     user: User = Depends(student_only)):
    """Video position heartbeat. Server caps: position cannot exceed the
    declared duration, cannot jump more than 120s past the last accepted
    position unless at least that much wall-clock time has passed, and
    watch_percent is monotonic. >=90% completes the lesson (XP once)."""
    course = get_course(db, course_id)
    lesson = _get_lesson(db, course, lesson_id)
    enrollment = enrollment_access(db, user.id, course.id)
    if enrollment is None:
        raise HTTPException(403, "Enroll in this course to track lesson progress")
    progress = _progress_row(db, user.id, lesson.id)
    duration = payload.duration_seconds or progress.video_duration_seconds
    if duration is None and lesson.duration_minutes:
        duration = lesson.duration_minutes * 60
    position = payload.position_seconds
    if duration:
        position = min(position, duration)
    last_at = aware(progress.last_heartbeat_at)
    if last_at and position > progress.video_position_seconds:
        elapsed = (now() - last_at).total_seconds()
        max_advance = elapsed + 120  # generous seek allowance, still capped
        if position - progress.video_position_seconds > max_advance:
            position = int(progress.video_position_seconds + max_advance)
    progress.video_position_seconds = max(progress.video_position_seconds, position)
    if duration:
        progress.video_duration_seconds = duration
        progress.watch_percent = max(
            progress.watch_percent,
            round(100 * progress.video_position_seconds / duration, 1))
    progress.last_heartbeat_at = now()
    enrollment.last_lesson_id = lesson.id
    enrollment.last_accessed_at = now()
    db.flush()
    completed_now = False
    result = None
    if progress.watch_percent >= 90 and not progress.completed:
        result = _complete_lesson(db, course, lesson, user)
        completed_now = True
    else:
        db.commit()
    return {"lesson_id": lesson.id,
            "video_position_seconds": progress.video_position_seconds,
            "video_duration_seconds": progress.video_duration_seconds,
            "watch_percent": progress.watch_percent,
            "completed": progress.completed, "completed_now": completed_now,
            "completion": result["completion"] if result else None}


@router.get("/courses/{course_id}/resume")
def resume_course(course_id: str, db: Session = Depends(get_db),
                  user: User = Depends(student_only)):
    course = get_course(db, course_id)
    enrollment = enrollment_access(db, user.id, course.id)
    if enrollment is None:
        raise HTTPException(403, "Enroll in this course to resume learning")
    lessons = course_lessons(db, course.id)
    prog = progress_out(db, user.id, course.id)
    target_id = enrollment.last_lesson_id or prog["next_lesson_id"]
    lesson = next((l for l in lessons if l.id == target_id), None)
    if lesson is None and lessons:
        lesson = lessons[0]
    progress = None
    if lesson:
        progress = db.scalar(select(LessonProgress).where(
            LessonProgress.student_id == user.id,
            LessonProgress.lesson_id == lesson.id))
    return {"course_id": course.id, "progress": prog,
            "lesson": (lesson_out(lesson, accessible=True,
                                  completed=bool(progress and progress.completed),
                                  progress=progress) if lesson else None)}


@router.get("/courses/{course_id}/progress")
def course_progress(course_id: str, db: Session = Depends(get_db),
                    user: User = Depends(student_only)):
    course = get_course(db, course_id)
    if enrollment_access(db, user.id, course.id) is None:
        raise HTTPException(403, "Enroll in this course to see progress")
    return {"course_id": course.id,
            "progress": progress_out(db, user.id, course.id),
            "completion": completion_breakdown(db, user.id, course)}


@router.put("/courses/{course_id}/lessons/{lesson_id}/note")
def save_note(course_id: str, lesson_id: str, payload: NoteIn,
              db: Session = Depends(get_db), user: User = Depends(student_only)):
    course = get_course(db, course_id)
    lesson = _get_lesson(db, course, lesson_id)
    if enrollment_access(db, user.id, course.id) is None:
        raise HTTPException(403, "Enroll in this course to keep lesson notes")
    note = db.scalar(select(LessonNote).where(
        LessonNote.student_id == user.id, LessonNote.lesson_id == lesson.id))
    if note is None:
        note = LessonNote(student_id=user.id, lesson_id=lesson.id, body=payload.body)
        db.add(note)
    else:
        note.body = payload.body
    db.commit()
    return {"lesson_id": lesson.id, "body": note.body, "updated_at": iso(note.updated_at)}


@router.get("/courses/{course_id}/lessons/{lesson_id}/note")
def get_note(course_id: str, lesson_id: str, db: Session = Depends(get_db),
             user: User = Depends(student_only)):
    course = get_course(db, course_id)
    lesson = _get_lesson(db, course, lesson_id)
    note = db.scalar(select(LessonNote).where(
        LessonNote.student_id == user.id, LessonNote.lesson_id == lesson.id))
    return {"lesson_id": lesson.id, "body": note.body if note else None,
            "updated_at": iso(note.updated_at) if note else None}


@router.post("/courses/{course_id}/evaluate-completion")
def evaluate_course_completion(course_id: str, db: Session = Depends(get_db),
                               user: User = Depends(student_only)):
    course = get_course(db, course_id)
    enrollment = enrollment_access(db, user.id, course.id)
    if enrollment is None:
        raise HTTPException(403, "Enroll in this course first")
    result = evaluate_completion(db, enrollment, course, user)
    db.commit()
    return result


# -------------------------------------------------------------- certificates --
@router.get("/certificates/mine")
def my_certificates(db: Session = Depends(get_db), user: User = Depends(student_only)):
    rows = db.scalars(select(CourseCertificate).where(
        CourseCertificate.student_id == user.id)
        .order_by(CourseCertificate.issued_at.desc())).all()
    return {"items": [certificate_out(c) for c in rows], "total": len(rows)}


@router.get("/certificates/verify/{verification_id}")
def verify_certificate(verification_id: str, db: Session = Depends(get_db)):
    """Public, minimal: validity, course, date, name on certificate."""
    cert = db.scalar(select(CourseCertificate).where(
        CourseCertificate.verification_id == verification_id))
    if cert is None:
        raise HTTPException(404, "Certificate not found")
    return {"verification_id": cert.verification_id,
            "valid": cert.status == "valid", "status": cert.status,
            "name_on_certificate": cert.name_on_certificate,
            "course_title": cert.course_title,
            "issued_at": iso(cert.issued_at)}


def _get_certificate(db: Session, certificate_id: str, user: User) -> CourseCertificate:
    cert = db.get(CourseCertificate, certificate_id)
    if cert is None or (cert.student_id != user.id and user.role != Role.ADMIN):
        raise HTTPException(404, "Certificate not found")
    return cert


@router.get("/certificates/{certificate_id}")
def certificate_detail(certificate_id: str, db: Session = Depends(get_db),
                       user: User = Depends(get_current_user)):
    return certificate_out(_get_certificate(db, certificate_id, user))


@router.get("/certificates/{certificate_id}/download")
def download_certificate(certificate_id: str, db: Session = Depends(get_db),
                         user: User = Depends(get_current_user)):
    cert = _get_certificate(db, certificate_id, user)
    if cert.status != "valid":
        raise HTTPException(410, "This certificate has been revoked")
    course = db.get(TeacherService, cert.course_service_id)
    teacher_name = (course.teacher.user.full_name
                    if course and course.teacher else None)
    return file_download(certificate_pdf(cert, teacher_name),
                         f"certificate-{cert.verification_id}.pdf",
                         "application/pdf")


@router.get("/admin/certificates")
def admin_certificates(status: str | None = None, db: Session = Depends(get_db),
                       admin: User = Depends(admin_only)):
    query = select(CourseCertificate).order_by(CourseCertificate.issued_at.desc())
    if status:
        query = query.where(CourseCertificate.status == status)
    rows = db.scalars(query).all()
    return {"items": [certificate_out(c) for c in rows], "total": len(rows)}


@router.post("/admin/certificates/{certificate_id}/revoke")
def revoke_certificate(certificate_id: str, payload: ReasonIn,
                       db: Session = Depends(get_db),
                       admin: User = Depends(admin_only)):
    if not payload.reason:
        raise HTTPException(400, "A revocation reason is required")
    cert = db.get(CourseCertificate, certificate_id)
    if cert is None:
        raise HTTPException(404, "Certificate not found")
    if cert.status == "revoked":
        raise HTTPException(409, "Certificate is already revoked")
    cert.status = "revoked"
    cert.revoked_at = now()
    cert.revoked_by = admin.id
    cert.revoke_reason = payload.reason
    audit_admin(db, admin, "lms.certificate_revoke", "course_certificate",
                cert.id, payload.reason)
    notify(db, cert.student_id, "certificate", "Certificate revoked",
           f"Your certificate for '{cert.course_title}' was revoked: "
           f"{payload.reason}", "/certificates")
    db.commit()
    return certificate_out(cert)
