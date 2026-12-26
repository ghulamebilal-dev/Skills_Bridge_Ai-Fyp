"""Phase 06 LMS shared helpers: RBAC, serializers, file validation,
completion evaluation, XP hooks, certificate PDF.

Reuse rules (docs/PHASE06_AUDIT.md): courses are TeacherService rows,
XP goes through the Phase 05 ledger service, payments/notifications/audit/
storage/rate-limit are the existing infrastructure. Nothing here creates a
parallel course/enrolment/XP system."""
import hashlib
import html
import json
import re
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

from fastapi import HTTPException, Response, UploadFile
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.audit import audit, notify
from app.core.config import get_settings
from app.core.phase2 import log_activity
from app.core.storage import get_storage
from app.db.models import (Course, ListingStatus, Review, Role, ServiceKind,
                           TeacherProfile, TeacherService, User,
                           VerificationStatus)
from app.db.models_phase06 import (Assignment, AssignmentSubmission,
                                   AttendanceRecord, CourseCategory,
                                   CourseCertificate, CourseCompletionConfig,
                                   CoursePrerequisite, LiveClass)
from app.db.models_phase2 import (Assessment, AssessmentAttempt, AttemptStatus,
                                  CourseModule, Enrollment, EnrollmentStatus,
                                  Lesson, LessonMaterial, LessonProgress)

LMS_STATUS = {ListingStatus.DRAFT: "draft",
              ListingStatus.PENDING_REVIEW: "pending_approval",
              ListingStatus.APPROVED: "published",
              ListingStatus.REJECTED: "rejected",
              ListingStatus.SUSPENDED: "suspended",
              ListingStatus.ARCHIVED: "archived"}
DIFFICULTIES = ("beginner", "intermediate", "advanced", "all_levels")
LESSON_TYPES = ("video", "text", "pdf", "presentation", "external", "file")


def now() -> datetime:
    return datetime.now(timezone.utc)


def aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def iso(dt: datetime | None) -> str | None:
    return aware(dt).isoformat() if dt else None


# ------------------------------------------------------------------- RBAC --
def teacher_profile(db: Session, user: User) -> TeacherProfile:
    profile = user.teacher_profile
    if profile is None:
        raise HTTPException(404, "Teacher profile not found")
    return profile


def is_verified_teacher(user: User | None) -> bool:
    return bool(user and user.role == Role.TEACHER and user.teacher_profile
                and user.teacher_profile.verification_status == VerificationStatus.VERIFIED
                and user.status.value == "ACTIVE")


def get_course(db: Session, course_id: str) -> TeacherService:
    course = db.get(TeacherService, course_id)
    if course is None or course.kind != ServiceKind.COURSE:
        raise HTTPException(404, "Course not found")
    return course


def is_owner(course: TeacherService, user: User | None) -> bool:
    return bool(user and course.teacher and course.teacher.user_id == user.id)


def require_owner(course: TeacherService, user: User) -> None:
    if not is_owner(course, user):
        raise HTTPException(403, "Only the course owner can do this")


def require_owner_or_admin(course: TeacherService, user: User) -> None:
    if user.role != Role.ADMIN and not is_owner(course, user):
        raise HTTPException(403, "Only the course owner or an admin can do this")


def enrollment_access(db: Session, student_id: str, course_id: str) -> Enrollment | None:
    """Content-granting enrolment (PENDING_PAYMENT grants nothing)."""
    return db.scalar(select(Enrollment).where(
        Enrollment.student_id == student_id,
        Enrollment.course_service_id == course_id,
        Enrollment.status.in_((EnrollmentStatus.ACTIVE, EnrollmentStatus.COMPLETED))))


def enrollment_any(db: Session, student_id: str, course_id: str) -> Enrollment | None:
    return db.scalar(select(Enrollment).where(
        Enrollment.student_id == student_id,
        Enrollment.course_service_id == course_id,
        Enrollment.status != EnrollmentStatus.CANCELLED))


def can_access_content(db: Session, course: TeacherService, user: User | None) -> bool:
    if user is None:
        return False
    if user.role == Role.ADMIN or is_owner(course, user):
        return True
    return user.role == Role.STUDENT and enrollment_access(db, user.id, course.id) is not None


def require_content_access(db: Session, course: TeacherService, user: User) -> None:
    if not can_access_content(db, course, user):
        raise HTTPException(403, "Enroll in this course to access its content")


def enrolled_student_ids(db: Session, course_id: str) -> list[str]:
    return list(db.scalars(select(Enrollment.student_id).where(
        Enrollment.course_service_id == course_id,
        Enrollment.status.in_((EnrollmentStatus.ACTIVE,
                               EnrollmentStatus.COMPLETED)))).all())


def notify_enrolled(db: Session, course: TeacherService, kind: str, title: str,
                    body: str, link: str | None = None,
                    exclude_user_id: str | None = None) -> int:
    count = 0
    for sid in enrolled_student_ids(db, course.id):
        if sid == exclude_user_id:
            continue
        notify(db, sid, kind, title, body, link or f"/courses/{course.id}")
        count += 1
    return count


# -------------------------------------------------------------- curriculum --
def course_modules(db: Session, course_id: str) -> list[CourseModule]:
    return list(db.scalars(select(CourseModule).where(
        CourseModule.course_service_id == course_id)
        .order_by(CourseModule.sort_order, CourseModule.created_at)).all())


def module_lessons(db: Session, module_id: str) -> list[Lesson]:
    return list(db.scalars(select(Lesson).where(Lesson.module_id == module_id)
                           .order_by(Lesson.sort_order, Lesson.created_at)).all())


def course_lessons(db: Session, course_id: str) -> list[Lesson]:
    return list(db.scalars(
        select(Lesson).join(CourseModule, Lesson.module_id == CourseModule.id)
        .where(CourseModule.course_service_id == course_id)
        .order_by(CourseModule.sort_order, Lesson.sort_order,
                  Lesson.created_at)).all())


def completed_lesson_ids(db: Session, student_id: str,
                         lesson_ids: list[str]) -> set[str]:
    if not lesson_ids:
        return set()
    return set(db.scalars(select(LessonProgress.lesson_id).where(
        LessonProgress.student_id == student_id,
        LessonProgress.lesson_id.in_(lesson_ids),
        LessonProgress.completed.is_(True))).all())


def progress_out(db: Session, student_id: str, course_id: str) -> dict:
    lessons = course_lessons(db, course_id)
    done = completed_lesson_ids(db, student_id, [l.id for l in lessons])
    nxt = next((l.id for l in lessons if l.id not in done), None)
    return {"total_lessons": len(lessons), "completed_lessons": len(done),
            "percent": round(100 * len(done) / len(lessons), 1) if lessons else 0,
            "next_lesson_id": nxt}


def course_rating(db: Session, course_id: str) -> dict | None:
    """Real course reviews only; null when none exist (never invented)."""
    row = db.execute(select(func.avg(Review.rating), func.count()).where(
        Review.course_service_id == course_id)).one()
    if not row[1]:
        return None
    return {"average": round(float(row[0]), 2), "count": int(row[1])}


def prerequisite_rows(db: Session, course_id: str) -> list[CoursePrerequisite]:
    return list(db.scalars(select(CoursePrerequisite).where(
        CoursePrerequisite.course_service_id == course_id)).all())


def missing_prerequisites(db: Session, student_id: str,
                          course: TeacherService) -> list[dict]:
    missing = []
    for row in prerequisite_rows(db, course.id):
        pre = db.get(TeacherService, row.prerequisite_course_service_id)
        done = db.scalar(select(Enrollment).where(
            Enrollment.student_id == student_id,
            Enrollment.course_service_id == row.prerequisite_course_service_id,
            Enrollment.status == EnrollmentStatus.COMPLETED))
        if not done:
            missing.append({"id": row.prerequisite_course_service_id,
                            "title": pre.title if pre else None})
    return missing


def category_out(c: CourseCategory) -> dict:
    return {"id": c.id, "name": c.name, "slug": c.slug,
            "description": c.description, "is_active": c.is_active,
            "sort_order": c.sort_order}


def course_out(db: Session, course: TeacherService,
               user: User | None = None) -> dict:
    owner_or_admin = bool(user and (user.role == Role.ADMIN or is_owner(course, user)))
    category = db.get(CourseCategory, course.category_id) if course.category_id else None
    lessons = course_lessons(db, course.id)
    total_minutes = course.total_duration_minutes or sum(
        l.duration_minutes or 0 for l in lessons) or course.duration_minutes
    data = {
        "id": course.id, "title": course.title, "description": course.description,
        "status": course.status.value, "lms_status": LMS_STATUS[course.status],
        "price_pkr": course.price_pkr, "is_free": course.price_pkr == 0,
        "category": category_out(category) if category else None,
        "category_id": course.category_id,
        "subject": course.subject.name if course.subject else None,
        "level_code": course.level_code, "difficulty": course.difficulty,
        "objectives": json.loads(course.objectives_json or "[]"),
        "prerequisites_text": course.prerequisites_text,
        "prerequisite_mode": course.prerequisite_mode,
        "prerequisite_courses": [
            {"id": r.prerequisite_course_service_id,
             "title": (db.get(TeacherService, r.prerequisite_course_service_id).title
                       if db.get(TeacherService, r.prerequisite_course_service_id) else None)}
            for r in prerequisite_rows(db, course.id)],
        "language": course.language, "mode": course.mode.value,
        "total_duration_minutes": total_minutes,
        "thumbnail_url": (f"/api/v1/files/public/{course.thumbnail_key}"
                          if course.thumbnail_key else None),
        "is_demo": course.is_demo,
        "teacher": ({"id": course.teacher.id, "user_id": course.teacher.user_id,
                     "full_name": course.teacher.user.full_name,
                     "headline": course.teacher.headline,
                     "verification_status": course.teacher.verification_status.value}
                    if course.teacher else None),
        "enrolled_count": len(enrolled_student_ids(db, course.id)),
        "modules_count": len(course_modules(db, course.id)),
        "lessons_count": len(lessons),
        "rating": course_rating(db, course.id),
        "published_at": iso(course.published_at),
        "created_at": iso(course.created_at), "updated_at": iso(course.updated_at),
        "moderation_note": course.moderation_note if owner_or_admin else None,
        "can_publish": bool(owner_or_admin and is_verified_teacher(user)),
    }
    if user and user.role == Role.STUDENT:
        enr = enrollment_access(db, user.id, course.id)
        any_enr = enrollment_any(db, user.id, course.id)
        data["enrolled"] = enr is not None
        data["enrollment_status"] = any_enr.status.value if any_enr else None
        data["progress"] = progress_out(db, user.id, course.id) if enr else None
        data["missing_prerequisites"] = missing_prerequisites(db, user.id, course)
    return data


def lesson_out(lesson: Lesson, accessible: bool, completed: bool = False,
               progress: LessonProgress | None = None,
               materials: list[dict] | None = None) -> dict:
    video = parse_video_url(lesson.video_url) if lesson.video_url else None
    return {
        "id": lesson.id, "module_id": lesson.module_id, "title": lesson.title,
        "lesson_type": lesson.lesson_type, "order_index": lesson.sort_order,
        "duration_minutes": lesson.duration_minutes, "is_preview": lesson.is_preview,
        "accessible": accessible, "completed": completed,
        "content": lesson.content if accessible else None,
        "video_url": lesson.video_url if accessible else None,
        "video_provider": video[0] if (video and accessible) else None,
        "video_embed_url": video[1] if (video and accessible) else None,
        "external_url": lesson.external_url if accessible else None,
        "video_position_seconds": progress.video_position_seconds if progress else 0,
        "video_duration_seconds": progress.video_duration_seconds if progress else None,
        "watch_percent": progress.watch_percent if progress else 0,
        "materials": materials if materials is not None else [],
    }


def material_out(m: LessonMaterial) -> dict:
    return {"id": m.id, "title": m.title, "lesson_id": m.lesson_id,
            "course_id": m.course_service_id, "material_kind": m.material_kind,
            "original_filename": m.original_filename,
            "content_type": m.content_type, "size_bytes": m.size_bytes,
            "is_demo": m.is_demo, "created_at": iso(m.created_at),
            "download_url": f"/api/v1/lms/materials/{m.id}/download"}


def curriculum_out(db: Session, course: TeacherService, user: User | None,
                   full_content: bool) -> list[dict]:
    """full_content=True only for owner/admin/enrolled. Preview lessons on a
    published course by a verified teacher are accessible to everyone."""
    done: set[str] = set()
    progress_by_lesson: dict[str, LessonProgress] = {}
    if user and user.role == Role.STUDENT:
        rows = db.scalars(select(LessonProgress).where(
            LessonProgress.student_id == user.id)).all()
        progress_by_lesson = {r.lesson_id: r for r in rows}
        done = {r.lesson_id for r in rows if r.completed}
    out = []
    for module in course_modules(db, course.id):
        lessons = []
        for lesson in module_lessons(db, module.id):
            accessible = full_content or (
                lesson.is_preview and course.status == ListingStatus.APPROVED
                and course.teacher
                and course.teacher.verification_status == VerificationStatus.VERIFIED
                and course.teacher.user.status.value == "ACTIVE")
            mats = []
            if full_content:
                mats = [material_out(m) for m in db.scalars(select(LessonMaterial).where(
                    LessonMaterial.lesson_id == lesson.id)).all()]
            lessons.append(lesson_out(lesson, accessible, lesson.id in done,
                                      progress_by_lesson.get(lesson.id), mats))
        out.append({"id": module.id, "title": module.title,
                    "description": module.description,
                    "order_index": module.sort_order, "lessons": lessons})
    return out


# ------------------------------------------------------------- sanitizing --
_ALLOWED_TAGS = {"p", "br", "b", "strong", "i", "em", "ul", "ol", "li",
                 "h3", "h4", "code", "pre", "blockquote"}


def sanitize_text(value: str | None) -> str | None:
    """Strip scripts/iframes/event handlers/javascript: URLs; keep a small
    formatting allowlist. Frontend must still render as sanitized HTML/text."""
    if value is None:
        return None
    text = re.sub(r"(?is)<(script|style|iframe|object|embed|form)[^>]*>.*?</\1>", "", value)
    text = re.sub(r"(?is)<(script|style|iframe|object|embed|form)[^>]*/?>", "", text)

    def _tag(match: re.Match) -> str:
        closing, name = match.group(1), match.group(2).lower()
        if name in _ALLOWED_TAGS:
            return f"</{name}>" if closing else f"<{name}>"
        if name == "a" and not closing:
            href = re.search(r'href\s*=\s*["\'](https?://[^"\']+)["\']',
                             match.group(0), re.I)
            if href:
                return f'<a href="{html.escape(href.group(1), quote=True)}" rel="noopener noreferrer">'
            return ""
        return "</a>" if (name == "a" and closing) else ""

    text = re.sub(r"<(/?)([a-zA-Z][a-zA-Z0-9]*)[^>]*>", _tag, text)
    return text.strip()


def validate_https_url(value: str, field: str) -> str:
    parsed = urlparse(value.strip())
    if parsed.scheme != "https" or not parsed.netloc:
        raise HTTPException(400, f"{field} must be a valid https URL")
    return value.strip()


def parse_video_url(value: str | None) -> tuple[str, str] | None:
    """(provider, embed_url) for mp4/YouTube/Vimeo, else None."""
    if not value:
        return None
    parsed = urlparse(value.strip())
    host = (parsed.netloc or "").lower()
    if parsed.scheme != "https":
        return None
    if host in ("www.youtube.com", "youtube.com", "m.youtube.com"):
        vid = None
        if parsed.path == "/watch":
            from urllib.parse import parse_qs
            vid = (parse_qs(parsed.query).get("v") or [None])[0]
        elif parsed.path.startswith("/embed/"):
            vid = parsed.path.split("/")[2]
        if vid and re.fullmatch(r"[A-Za-z0-9_-]{6,20}", vid):
            return ("youtube", f"https://www.youtube.com/embed/{vid}")
        return None
    if host == "youtu.be":
        vid = parsed.path.strip("/")
        if re.fullmatch(r"[A-Za-z0-9_-]{6,20}", vid):
            return ("youtube", f"https://www.youtube.com/embed/{vid}")
        return None
    if host in ("vimeo.com", "www.vimeo.com", "player.vimeo.com"):
        vid = parsed.path.strip("/").split("/")[-1]
        if vid.isdigit():
            return ("vimeo", f"https://player.vimeo.com/video/{vid}")
        return None
    if parsed.path.lower().endswith(".mp4"):
        return ("mp4", value.strip())
    return None


def validate_video_url(value: str) -> str:
    if parse_video_url(value) is None:
        raise HTTPException(
            400, "video_url must be an https .mp4 URL or a YouTube/Vimeo URL")
    return value.strip()


MEETING_HOSTS = ("zoom.us", "meet.google.com", "teams.microsoft.com",
                 "teams.live.com")


def validate_meeting_url(value: str, field: str = "participant_url") -> str:
    url = validate_https_url(value, field)
    host = (urlparse(url).netloc or "").lower().split(":")[0]
    if not any(host == h or host.endswith("." + h) for h in MEETING_HOSTS):
        raise HTTPException(
            400, f"{field} must be a Zoom, Google Meet or Microsoft Teams https URL")
    return url


# ------------------------------------------------------------------- files --
# extension -> (kind, magic checker). Magic bytes are the authority;
# content-type from the client is recorded but never trusted alone.
def _magic_ok(ext: str, data: bytes) -> bool:
    if ext == ".pdf":
        return data.startswith(b"%PDF")
    if ext == ".png":
        return data.startswith(b"\x89PNG")
    if ext in (".jpg", ".jpeg"):
        return data.startswith(b"\xff\xd8\xff")
    if ext == ".webp":
        return data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    if ext in (".pptx", ".docx", ".xlsx"):
        return data.startswith(b"PK\x03\x04")
    if ext in (".ppt", ".doc"):
        return data.startswith(b"\xd0\xcf\x11\xe0")
    if ext == ".mp4":
        return len(data) > 8 and data[4:8] == b"ftyp"
    if ext in (".txt", ".md", ".csv"):
        if b"\x00" in data:
            return False
        try:
            data.decode("utf-8")
            return True
        except UnicodeDecodeError:
            return False
    return False


FILE_KINDS = {
    ".pdf": "pdf", ".png": "image", ".jpg": "image", ".jpeg": "image",
    ".webp": "image", ".ppt": "presentation", ".pptx": "presentation",
    ".doc": "document", ".docx": "document", ".txt": "document",
    ".md": "document", ".csv": "document", ".xlsx": "document",
    ".mp4": "video",
}
MATERIAL_EXTENSIONS = set(FILE_KINDS) - {".mp4"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}


async def read_validated_upload(file: UploadFile, allowed_extensions: set[str],
                                max_mb: int | None = None) -> tuple[bytes, str, str]:
    """Returns (data, extension, kind). Extension + magic + size validated."""
    filename = file.filename or ""
    ext = ("." + filename.rsplit(".", 1)[-1].lower()) if "." in filename else ""
    if ext not in allowed_extensions:
        raise HTTPException(
            415, f"Unsupported file type '{ext or filename}'; allowed: "
                 + ", ".join(sorted(allowed_extensions)))
    limit_mb = max_mb or get_settings().lms_max_upload_mb
    chunks, total = [], 0
    while chunk := await file.read(1024 * 1024):
        total += len(chunk)
        if total > limit_mb * 1024 * 1024:
            raise HTTPException(413, f"File exceeds {limit_mb} MB limit")
        chunks.append(chunk)
    data = b"".join(chunks)
    if not data:
        raise HTTPException(400, "Empty file")
    if not _magic_ok(ext, data):
        raise HTTPException(415, "File content does not match its extension")
    return data, ext, FILE_KINDS[ext]


def file_download(data: bytes, filename: str, content_type: str | None) -> Response:
    safe = "".join(c for c in (filename or "file") if c.isalnum() or c in "._-") or "file"
    return Response(content=data,
                    media_type=content_type or "application/octet-stream",
                    headers={"Content-Disposition": f'attachment; filename="{safe}"',
                             "X-Content-Type-Options": "nosniff"})


def read_private(storage_key: str) -> bytes:
    # LocalStorage rejects keys containing "/" or ".." (traversal guard).
    return get_storage().read("private", storage_key)


# ---------------------------------------------------------------------- XP --
def award_lms_xp(db: Session, student_id: str, action: str, key: str,
                 detail: str, source_type: str, source_id: str) -> dict:
    """Phase 05 ledger award + streak activity + badge/challenge evaluation.
    Idempotent per key; caller commits."""
    from app.modules.phase05.streaks import record_daily_activity
    from app.modules.phase05.xp import award, evaluate_all
    result = award(db, student_id, action, key, detail=detail,
                   source_type=source_type, source_id=source_id, evaluate=False)
    if result.get("awarded"):
        record_daily_activity(db, student_id, source=action, evaluate=False)
        result["evaluation"] = evaluate_all(db, student_id)
    return result


def check_module_complete(db: Session, student_id: str, lesson: Lesson) -> dict | None:
    lessons = module_lessons(db, lesson.module_id)
    done = completed_lesson_ids(db, student_id, [l.id for l in lessons])
    if lessons and len(done) == len(lessons):
        module = db.get(CourseModule, lesson.module_id)
        log_activity(db, student_id, "module_completed", "course_module",
                     lesson.module_id)
        return award_lms_xp(db, student_id, "module_complete",
                            f"module:{student_id}:{lesson.module_id}",
                            module.title if module else "Module",
                            "course_module", lesson.module_id)
    return None


# --------------------------------------------------------------- completion --
def completion_config(db: Session, course_id: str) -> CourseCompletionConfig:
    cfg = db.scalar(select(CourseCompletionConfig).where(
        CourseCompletionConfig.course_service_id == course_id))
    if cfg is None:
        cfg = CourseCompletionConfig(course_service_id=course_id)
        db.add(cfg)
        db.flush()
    return cfg


def config_out(cfg: CourseCompletionConfig) -> dict:
    return {"course_id": cfg.course_service_id,
            "required_lesson_percent": cfg.required_lesson_percent,
            "require_all_assignments": cfg.require_all_assignments,
            "require_all_quizzes_passed": cfg.require_all_quizzes_passed,
            "min_attendance_percent": cfg.min_attendance_percent}


def attendance_percent(db: Session, student_id: str, course_id: str) -> dict:
    rows = db.scalars(select(AttendanceRecord).join(
        LiveClass, AttendanceRecord.live_class_id == LiveClass.id).where(
        LiveClass.course_service_id == course_id,
        AttendanceRecord.student_id == student_id)).all()
    counted = [r for r in rows if r.status != "excused"]
    attended = [r for r in counted if r.status in ("present", "late")]
    return {"marked": len(rows), "counted": len(counted),
            "attended": len(attended),
            "percent": round(100 * len(attended) / len(counted), 1) if counted else None,
            "by_status": {s: sum(1 for r in rows if r.status == s)
                          for s in ("present", "absent", "late", "excused")}}


def completion_breakdown(db: Session, student_id: str,
                         course: TeacherService) -> dict:
    cfg = completion_config(db, course.id)
    prog = progress_out(db, student_id, course.id)
    lessons_ok = prog["total_lessons"] > 0 and prog["percent"] >= cfg.required_lesson_percent

    assignments = db.scalars(select(Assignment).where(
        Assignment.course_service_id == course.id,
        Assignment.status == "published")).all()
    evaluated = 0
    for a in assignments:
        sub = db.scalar(select(AssignmentSubmission).where(
            AssignmentSubmission.assignment_id == a.id,
            AssignmentSubmission.student_id == student_id))
        if sub and sub.status == "evaluated":
            evaluated += 1
    assignments_ok = (not cfg.require_all_assignments) or evaluated == len(assignments)

    quizzes = db.scalars(select(Assessment).where(
        Assessment.course_service_id == course.id,
        Assessment.is_published.is_(True),
        Assessment.is_practice.is_(False))).all()
    passed = 0
    for q in quizzes:
        if db.scalar(select(AssessmentAttempt.id).where(
                AssessmentAttempt.assessment_id == q.id,
                AssessmentAttempt.student_id == student_id,
                AssessmentAttempt.passed.is_(True))):
            passed += 1
    quizzes_ok = (not cfg.require_all_quizzes_passed) or passed == len(quizzes)

    att = attendance_percent(db, student_id, course.id)
    attendance_ok = (cfg.min_attendance_percent is None
                     or (att["percent"] is not None
                         and att["percent"] >= cfg.min_attendance_percent))
    return {
        "course_id": course.id, "config": config_out(cfg),
        "lessons": {**prog, "required_percent": cfg.required_lesson_percent,
                    "met": lessons_ok},
        "assignments": {"published": len(assignments), "evaluated": evaluated,
                        "required": cfg.require_all_assignments, "met": assignments_ok},
        "quizzes": {"published": len(quizzes), "passed": passed,
                    "required": cfg.require_all_quizzes_passed, "met": quizzes_ok},
        "attendance": {**att, "required_percent": cfg.min_attendance_percent,
                       "met": attendance_ok},
        "complete": bool(lessons_ok and assignments_ok and quizzes_ok and attendance_ok),
    }


def issue_certificate(db: Session, enrollment: Enrollment,
                      course: TeacherService, student: User) -> CourseCertificate:
    existing = db.scalar(select(CourseCertificate).where(
        CourseCertificate.student_id == student.id,
        CourseCertificate.course_service_id == course.id))
    if existing:
        return existing
    verification_id = "SB-" + secrets.token_hex(6).upper()
    digest = hashlib.sha256(
        f"{verification_id}|{student.id}|{course.id}|{student.full_name}".encode()
    ).hexdigest()
    cert = CourseCertificate(
        student_id=student.id, course_service_id=course.id,
        enrollment_id=enrollment.id, verification_id=verification_id,
        verification_hash=digest, name_on_certificate=student.full_name,
        course_title=course.title)
    try:
        with db.begin_nested():
            db.add(cert)
            db.flush()
    except IntegrityError:  # concurrent completion issued it first
        cert = db.scalar(select(CourseCertificate).where(
            CourseCertificate.student_id == student.id,
            CourseCertificate.course_service_id == course.id))
    return cert


def certificate_out(cert: CourseCertificate) -> dict:
    return {"id": cert.id, "student_id": cert.student_id,
            "course_id": cert.course_service_id,
            "verification_id": cert.verification_id,
            "verification_hash": cert.verification_hash,
            "name_on_certificate": cert.name_on_certificate,
            "course_title": cert.course_title, "issued_at": iso(cert.issued_at),
            "status": cert.status, "revoked_at": iso(cert.revoked_at),
            "revoke_reason": cert.revoke_reason,
            "download_url": f"/api/v1/lms/certificates/{cert.id}/download",
            "verify_url": f"/api/v1/lms/certificates/verify/{cert.verification_id}"}


def evaluate_completion(db: Session, enrollment: Enrollment,
                        course: TeacherService, student: User) -> dict:
    """Server-evaluated completion. On first completion: status, course XP
    once (legacy key), certificate, notification. Caller commits."""
    breakdown = completion_breakdown(db, student.id, course)
    xp = None
    cert = db.scalar(select(CourseCertificate).where(
        CourseCertificate.student_id == student.id,
        CourseCertificate.course_service_id == course.id))
    if breakdown["complete"] and enrollment.status != EnrollmentStatus.COMPLETED:
        enrollment.status = EnrollmentStatus.COMPLETED
        enrollment.completed_at = now()
        xp = award_lms_xp(db, student.id, "course_complete",
                          f"course-complete:{enrollment.id}", course.title,
                          "course", course.id)
        log_activity(db, student.id, "course_completed", "course", course.id)
        cert = issue_certificate(db, enrollment, course, student)
        notify(db, student.id, "course_completion", "Course completed",
               f"You completed '{course.title}'. Your certificate is ready.",
               f"/courses/{course.id}")
    elif enrollment.status == EnrollmentStatus.COMPLETED and cert is None:
        cert = issue_certificate(db, enrollment, course, student)
    return {"breakdown": breakdown,
            "enrollment_status": enrollment.status.value,
            "completed_at": iso(enrollment.completed_at),
            "xp_award": xp,
            "certificate": certificate_out(cert) if cert else None}


def publish_validation(db: Session, course: TeacherService) -> list[str]:
    problems = []
    if not course.title or len(course.title.strip()) < 4:
        problems.append("title is required (min 4 characters)")
    if not course.description or len(course.description.strip()) < 10:
        problems.append("description is required (min 10 characters)")
    if course.price_pkr is None or course.price_pkr < 0:
        problems.append("price_pkr must be 0 (free) or more")
    modules = course_modules(db, course.id)
    if not modules:
        problems.append("at least one module is required")
    if not course_lessons(db, course.id):
        problems.append("at least one lesson is required")
    return problems


# ----------------------------------------------------------- certificate PDF --
def certificate_pdf(cert: CourseCertificate, teacher_name: str | None) -> bytes:
    """Minimal hand-written PDF 1.4 (reportlab is not a backend dependency).
    Text is escaped; non-Latin-1 characters are replaced, never raw-injected."""
    def esc(value: str) -> str:
        cleaned = value.encode("latin-1", "replace").decode("latin-1")
        return cleaned.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    lines = [
        ("SkillBridge AI", 26, 500), ("Certificate of Completion", 20, 455),
        ("This is to certify that", 12, 410),
        (cert.name_on_certificate, 24, 372),
        ("has successfully completed the course", 12, 335),
        (cert.course_title, 18, 300),
    ]
    if teacher_name:
        lines.append((f"Instructor: {teacher_name}", 12, 262))
    lines += [
        (f"Issued: {aware(cert.issued_at).date().isoformat()}", 11, 222),
        (f"Verification ID: {cert.verification_id}", 11, 202),
        (f"Verify at /api/v1/lms/certificates/verify/{cert.verification_id}", 9, 182),
    ]
    stream = ["BT /F1 12 Tf 0.15 0.2 0.35 rg"]
    for text_value, size, y in lines:
        width = len(text_value) * size * 0.52
        x = max(40, (842 - width) / 2)
        stream.append(f"/F1 {size} Tf 1 0 0 1 {x:.0f} {y} Tm ({esc(text_value)}) Tj")
    stream.append("ET")
    stream.append("0.15 0.2 0.35 RG 3 w 36 36 770 523 re S")
    content = "\n".join(stream).encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 842 595] "
        b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n"
        + content + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>",
    ]
    pdf = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, obj in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf += f"{i} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref = len(pdf)
    pdf += f"xref\n0 {len(objects) + 1}\n".encode()
    pdf += b"0000000000 65535 f \n"
    for offset in offsets:
        pdf += f"{offset:010d} 00000 n \n".encode()
    pdf += (f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref}\n%%EOF\n").encode()
    return bytes(pdf)


def audit_admin(db: Session, admin: User, action: str, entity_type: str,
                entity_id: str | None, detail: str | None = None) -> None:
    audit(db, admin, action, entity_type, entity_id, detail)
