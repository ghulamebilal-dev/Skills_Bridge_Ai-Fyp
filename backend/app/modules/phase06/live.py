"""Phase 06 LMS live classes + teacher-marked attendance.

Join events are evidence only and NEVER create attendance. The host link
is serialized only for the host teacher and admins."""
from datetime import timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import audit, notify
from app.core.deps import get_current_user, require_roles
from app.db.models import Role, TeacherService, User
from app.db.models_phase06 import (AttendanceRecord, LiveClass,
                                   LiveClassJoinEvent)
from app.db.models_phase2 import CourseModule, Enrollment, EnrollmentStatus
from app.db.session import get_db
from app.modules.phase06.common import (
    attendance_percent, aware, can_access_content, enrolled_student_ids,
    enrollment_access, get_course, is_owner, iso, notify_enrolled, now,
    require_owner, require_owner_or_admin, validate_https_url,
    validate_meeting_url)
from app.modules.phase06.providers import get_provider, provider_status
from app.modules.phase06.schemas import (AttendanceBulkIn, AttendanceRecordIn,
                                         LiveClassIn, LiveClassUpdateIn,
                                         RecordingIn)

router = APIRouter(prefix="/lms", tags=["lms-live-classes"])
student_only = require_roles(Role.STUDENT)
teacher_only = require_roles(Role.TEACHER)


def computed_state(live: LiveClass) -> str:
    """scheduled | live_window | ended | cancelled (computed, not stored)."""
    if live.cancelled_at:
        return "cancelled"
    if live.ended_at:
        return "ended"
    start, end = aware(live.starts_at), aware(live.starts_at) + timedelta(
        minutes=live.duration_minutes)
    current = now()
    if live.started_at and current <= end + timedelta(minutes=30):
        return "live_window"
    if start - timedelta(minutes=15) <= current <= end:
        return "live_window"
    if current > end:
        return "ended"
    return "scheduled"


def live_out(db: Session, live: LiveClass, user: User) -> dict:
    course = db.get(TeacherService, live.course_service_id)
    host_or_admin = user.id == live.host_user_id or user.role == Role.ADMIN
    enrolled = (user.role == Role.STUDENT
                and enrollment_access(db, user.id, live.course_service_id) is not None)
    state = computed_state(live)
    data = {
        "id": live.id, "course_id": live.course_service_id,
        "course_title": course.title if course else None,
        "module_id": live.module_id, "host_user_id": live.host_user_id,
        "title": live.title, "description": live.description,
        "starts_at": iso(live.starts_at),
        "ends_at": iso(aware(live.starts_at) + timedelta(minutes=live.duration_minutes)),
        "duration_minutes": live.duration_minutes, "timezone": live.timezone,
        "provider_type": live.provider_type, "state": state,
        "is_demo": live.is_demo,
        "started_at": iso(live.started_at), "ended_at": iso(live.ended_at),
        "cancelled_at": iso(live.cancelled_at),
        # Participant link: enrolled students + host/admin only, and not
        # for cancelled classes. Host link: host/admin ONLY, always.
        "participant_url": (live.participant_url
                            if (host_or_admin or enrolled) and state != "cancelled"
                            else None),
        "recording_url": (live.recording_url
                          if (host_or_admin or enrolled) else None),
        "join_window_opens_at": iso(aware(live.starts_at) - timedelta(minutes=15)),
    }
    if host_or_admin:
        data["host_url"] = live.host_url
        data["provider_meeting_id"] = live.provider_meeting_id
        data["provider_status"] = live.provider_status
    return data


def _get_live(db: Session, live_id: str) -> LiveClass:
    live = db.get(LiveClass, live_id)
    if live is None:
        raise HTTPException(404, "Live class not found")
    return live


def _validate_timezone(name: str) -> None:
    try:
        ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        raise HTTPException(400, f"Unknown timezone: {name}")


@router.get("/live-classes/provider-status")
def live_provider_status(user: User = Depends(get_current_user)):
    return provider_status()


@router.post("/courses/{course_id}/live-classes", status_code=201)
def schedule_live_class(course_id: str, payload: LiveClassIn,
                        db: Session = Depends(get_db),
                        user: User = Depends(teacher_only)):
    course = get_course(db, course_id)
    require_owner(course, user)
    _validate_timezone(payload.timezone)
    if payload.module_id:
        module = db.get(CourseModule, payload.module_id)
        if module is None or module.course_service_id != course.id:
            raise HTTPException(404, "Module not found")
    starts = aware(payload.starts_at)
    if starts < now() - timedelta(minutes=5):
        raise HTTPException(400, "Live class cannot be scheduled in the past")
    provider = get_provider(payload.provider_type)
    links = provider.create_meeting(title=payload.title,
                                    participant_url=payload.participant_url,
                                    host_url=payload.host_url)
    live = LiveClass(course_service_id=course.id, module_id=payload.module_id,
                     host_user_id=user.id, title=payload.title,
                     description=payload.description, starts_at=starts,
                     duration_minutes=payload.duration_minutes,
                     timezone=payload.timezone,
                     provider_type=payload.provider_type,
                     participant_url=links.participant_url,
                     host_url=links.host_url,
                     provider_meeting_id=links.provider_meeting_id,
                     provider_status=links.provider_status)
    db.add(live)
    db.flush()
    notify_enrolled(db, course, "live_class", "Live class scheduled",
                    f"'{payload.title}' starts at {starts.isoformat()} "
                    f"({payload.timezone}).", f"/courses/{course.id}")
    audit(db, user, "lms.live_class_schedule", "live_class", live.id)
    db.commit()
    db.refresh(live)
    return live_out(db, live, user)


@router.get("/courses/{course_id}/live-classes")
def list_live_classes(course_id: str, when: str | None = None,
                      db: Session = Depends(get_db),
                      user: User = Depends(get_current_user)):
    course = get_course(db, course_id)
    if not can_access_content(db, course, user):
        raise HTTPException(403, "Enroll in this course to see its live classes")
    rows = db.scalars(select(LiveClass).where(
        LiveClass.course_service_id == course.id)
        .order_by(LiveClass.starts_at)).all()
    items = [live_out(db, live, user) for live in rows]
    if when == "upcoming":
        items = [i for i in items if i["state"] in ("scheduled", "live_window")]
    elif when == "past":
        items = [i for i in items if i["state"] in ("ended", "cancelled")]
    elif when is not None:
        raise HTTPException(400, "when must be upcoming or past")
    return {"items": items, "total": len(items)}


@router.get("/live-classes/{live_id}")
def live_detail(live_id: str, db: Session = Depends(get_db),
                user: User = Depends(get_current_user)):
    live = _get_live(db, live_id)
    course = get_course(db, live.course_service_id)
    if not can_access_content(db, course, user):
        raise HTTPException(403, "Enroll in this course to see this live class")
    return live_out(db, live, user)


@router.patch("/live-classes/{live_id}")
def update_live_class(live_id: str, payload: LiveClassUpdateIn,
                      db: Session = Depends(get_db),
                      user: User = Depends(teacher_only)):
    live = _get_live(db, live_id)
    course = get_course(db, live.course_service_id)
    require_owner(course, user)
    if live.cancelled_at or live.ended_at:
        raise HTTPException(409, "Cancelled or ended live classes cannot be edited")
    data = payload.model_dump(exclude_unset=True)
    rescheduled = False
    if data.get("starts_at") is not None:
        starts = aware(data.pop("starts_at"))
        if starts < now() - timedelta(minutes=5):
            raise HTTPException(400, "Live class cannot be rescheduled into the past")
        rescheduled = starts != aware(live.starts_at)
        live.starts_at = starts
    if data.get("timezone"):
        _validate_timezone(data["timezone"])
    if data.get("participant_url"):
        live.participant_url = validate_meeting_url(
            data.pop("participant_url"), "participant_url")
    if data.get("host_url"):
        live.host_url = validate_meeting_url(data.pop("host_url"), "host_url")
    if data.get("module_id"):
        module = db.get(CourseModule, data["module_id"])
        if module is None or module.course_service_id != course.id:
            raise HTTPException(404, "Module not found")
    for key, value in data.items():
        if value is not None:
            setattr(live, key, value)
    if rescheduled:
        notify_enrolled(db, course, "live_class", "Live class rescheduled",
                        f"'{live.title}' now starts at "
                        f"{aware(live.starts_at).isoformat()} ({live.timezone}).",
                        f"/courses/{course.id}")
    audit(db, user, "lms.live_class_update", "live_class", live.id,
          "rescheduled" if rescheduled else None)
    db.commit()
    return live_out(db, live, user)


@router.post("/live-classes/{live_id}/cancel")
def cancel_live_class(live_id: str, db: Session = Depends(get_db),
                      user: User = Depends(teacher_only)):
    live = _get_live(db, live_id)
    course = get_course(db, live.course_service_id)
    require_owner(course, user)
    if live.cancelled_at:
        raise HTTPException(409, "Live class is already cancelled")
    if live.ended_at:
        raise HTTPException(409, "Ended live classes cannot be cancelled")
    live.cancelled_at = now()
    live.provider_status = get_provider(live.provider_type).cancel_meeting(
        live.provider_meeting_id)
    notify_enrolled(db, course, "live_class", "Live class cancelled",
                    f"'{live.title}' scheduled for "
                    f"{aware(live.starts_at).isoformat()} was cancelled.",
                    f"/courses/{course.id}")
    audit(db, user, "lms.live_class_cancel", "live_class", live.id)
    db.commit()
    return live_out(db, live, user)


@router.post("/live-classes/{live_id}/start")
def start_live_class(live_id: str, db: Session = Depends(get_db),
                     user: User = Depends(teacher_only)):
    live = _get_live(db, live_id)
    course = get_course(db, live.course_service_id)
    require_owner(course, user)
    if live.cancelled_at or live.ended_at:
        raise HTTPException(409, "Cancelled or ended live classes cannot be started")
    live.started_at = live.started_at or now()
    audit(db, user, "lms.live_class_start", "live_class", live.id)
    db.commit()
    return live_out(db, live, user)


@router.post("/live-classes/{live_id}/end")
def end_live_class(live_id: str, db: Session = Depends(get_db),
                   user: User = Depends(teacher_only)):
    live = _get_live(db, live_id)
    course = get_course(db, live.course_service_id)
    require_owner(course, user)
    if live.cancelled_at:
        raise HTTPException(409, "Cancelled live classes cannot be ended")
    if live.ended_at:
        raise HTTPException(409, "Live class is already ended")
    live.ended_at = now()
    audit(db, user, "lms.live_class_end", "live_class", live.id)
    db.commit()
    return live_out(db, live, user)


@router.post("/live-classes/{live_id}/join")
def join_live_class(live_id: str, db: Session = Depends(get_db),
                    user: User = Depends(get_current_user)):
    """Records a join event (evidence only — attendance is teacher-marked)
    and returns the join link. Students: enrolled only, from 15 minutes
    before start until the scheduled end (or host end)."""
    live = _get_live(db, live_id)
    course = get_course(db, live.course_service_id)
    is_host = user.id == live.host_user_id
    if live.cancelled_at:
        raise HTTPException(409, "This live class was cancelled")
    if live.ended_at:
        raise HTTPException(409, "This live class has ended")
    if not is_host and user.role != Role.ADMIN:
        if user.role != Role.STUDENT or enrollment_access(
                db, user.id, course.id) is None:
            raise HTTPException(403, "Only enrolled students can join this live class")
        opens = aware(live.starts_at) - timedelta(minutes=15)
        closes = aware(live.starts_at) + timedelta(minutes=live.duration_minutes)
        if now() < opens:
            raise HTTPException(
                403, f"Joining opens 15 minutes before the class "
                     f"({opens.isoformat()})")
        if now() > closes and not live.started_at:
            raise HTTPException(409, "This live class has ended")
    db.add(LiveClassJoinEvent(live_class_id=live.id, user_id=user.id,
                              role_in_class="host" if is_host else "student"))
    db.commit()
    data = live_out(db, live, user)
    data["join_url"] = (live.host_url or live.participant_url) if is_host \
        else live.participant_url
    data["attendance_marked"] = False
    data["attendance_note"] = ("Joining is recorded as evidence only; "
                               "attendance is marked by your teacher.")
    return data


@router.put("/live-classes/{live_id}/recording")
def set_recording(live_id: str, payload: RecordingIn, db: Session = Depends(get_db),
                  user: User = Depends(teacher_only)):
    live = _get_live(db, live_id)
    course = get_course(db, live.course_service_id)
    require_owner(course, user)
    end = aware(live.starts_at) + timedelta(minutes=live.duration_minutes)
    if not live.ended_at and now() < end:
        raise HTTPException(409, "Recording can be added after the class ends")
    live.recording_url = validate_https_url(payload.recording_url, "recording_url")
    notify_enrolled(db, course, "live_class", "Live class recording available",
                    f"The recording of '{live.title}' is now available.",
                    f"/courses/{course.id}")
    audit(db, user, "lms.live_class_recording", "live_class", live.id)
    db.commit()
    return live_out(db, live, user)


@router.get("/my-live-classes")
def my_live_classes(when: str | None = None, db: Session = Depends(get_db),
                    user: User = Depends(get_current_user)):
    if user.role == Role.TEACHER:
        rows = db.scalars(select(LiveClass).where(
            LiveClass.host_user_id == user.id)
            .order_by(LiveClass.starts_at)).all()
    elif user.role == Role.STUDENT:
        course_ids = list(db.scalars(select(Enrollment.course_service_id).where(
            Enrollment.student_id == user.id,
            Enrollment.status.in_((EnrollmentStatus.ACTIVE,
                                   EnrollmentStatus.COMPLETED)))).all())
        rows = db.scalars(select(LiveClass).where(
            LiveClass.course_service_id.in_(course_ids)
            if course_ids else LiveClass.id.is_(None))
            .order_by(LiveClass.starts_at)).all()
    else:
        raise HTTPException(403, "Only students and teachers have live classes")
    items = [live_out(db, live, user) for live in rows]
    if when == "upcoming":
        items = [i for i in items if i["state"] in ("scheduled", "live_window")]
    elif when == "past":
        items = [i for i in items if i["state"] in ("ended", "cancelled")]
    elif when is not None:
        raise HTTPException(400, "when must be upcoming or past")
    return {"items": items, "total": len(items)}


# --------------------------------------------------------------- attendance --
def _roster(db: Session, live: LiveClass) -> list[dict]:
    records = {r.student_id: r for r in db.scalars(select(AttendanceRecord).where(
        AttendanceRecord.live_class_id == live.id)).all()}
    joins: dict[str, int] = {}
    for event in db.scalars(select(LiveClassJoinEvent).where(
            LiveClassJoinEvent.live_class_id == live.id)).all():
        joins[event.user_id] = joins.get(event.user_id, 0) + 1
    out = []
    for sid in enrolled_student_ids(db, live.course_service_id):
        student = db.get(User, sid)
        record = records.get(sid)
        out.append({"student_id": sid,
                    "full_name": student.full_name if student else None,
                    "status": record.status if record else None,
                    "note": record.note if record else None,
                    "marked_by": record.marked_by if record else None,
                    "join_events": joins.get(sid, 0)})
    return out


@router.get("/live-classes/{live_id}/attendance")
def get_attendance(live_id: str, db: Session = Depends(get_db),
                   user: User = Depends(get_current_user)):
    live = _get_live(db, live_id)
    course = get_course(db, live.course_service_id)
    require_owner_or_admin(course, user)
    roster = _roster(db, live)
    return {"live_class_id": live.id, "items": roster,
            "summary": {s: sum(1 for r in roster if r["status"] == s)
                        for s in ("present", "absent", "late", "excused")},
            "unmarked": sum(1 for r in roster if r["status"] is None)}


def _mark_attendance(db: Session, live: LiveClass, marker: User,
                     records: list[AttendanceRecordIn]) -> list[dict]:
    enrolled = set(enrolled_student_ids(db, live.course_service_id))
    for item in records:
        if item.student_id not in enrolled:
            raise HTTPException(
                400, f"Student {item.student_id} is not enrolled in this course")
    for item in records:
        record = db.scalar(select(AttendanceRecord).where(
            AttendanceRecord.live_class_id == live.id,
            AttendanceRecord.student_id == item.student_id))
        if record is None:
            record = AttendanceRecord(live_class_id=live.id,
                                      student_id=item.student_id,
                                      status=item.status)
            db.add(record)
        record.status = item.status
        record.note = item.note
        record.marked_by = marker.id
    audit(db, marker, "lms.attendance_mark", "live_class", live.id,
          f"{len(records)} record(s)")
    db.commit()
    return _roster(db, live)


@router.put("/live-classes/{live_id}/attendance")
def mark_attendance_bulk(live_id: str, payload: AttendanceBulkIn,
                         db: Session = Depends(get_db),
                         user: User = Depends(get_current_user)):
    live = _get_live(db, live_id)
    course = get_course(db, live.course_service_id)
    require_owner_or_admin(course, user)
    return {"live_class_id": live.id,
            "items": _mark_attendance(db, live, user, payload.records)}


@router.put("/live-classes/{live_id}/attendance/{student_id}")
def mark_attendance_one(live_id: str, student_id: str,
                        payload: AttendanceRecordIn,
                        db: Session = Depends(get_db),
                        user: User = Depends(get_current_user)):
    live = _get_live(db, live_id)
    course = get_course(db, live.course_service_id)
    require_owner_or_admin(course, user)
    if payload.student_id != student_id:
        raise HTTPException(400, "student_id in body must match the URL")
    items = _mark_attendance(db, live, user, [payload])
    return next(i for i in items if i["student_id"] == student_id)


@router.get("/my-attendance")
def my_attendance(course_id: str | None = None, db: Session = Depends(get_db),
                  user: User = Depends(student_only)):
    query = (select(AttendanceRecord, LiveClass)
             .join(LiveClass, AttendanceRecord.live_class_id == LiveClass.id)
             .where(AttendanceRecord.student_id == user.id)
             .order_by(LiveClass.starts_at.desc()))
    if course_id:
        query = query.where(LiveClass.course_service_id == course_id)
    rows = db.execute(query).all()
    history = [{"live_class_id": live.id, "title": live.title,
                "course_id": live.course_service_id,
                "starts_at": iso(live.starts_at), "status": record.status,
                "note": record.note} for record, live in rows]
    counted = [r for r, _ in rows if r.status != "excused"]
    attended = [r for r in counted if r.status in ("present", "late")]
    return {"percent": (round(100 * len(attended) / len(counted), 1)
                        if counted else None),
            "marked": len(rows), "attended": len(attended),
            "by_status": {s: sum(1 for r, _ in rows if r.status == s)
                          for s in ("present", "absent", "late", "excused")},
            "history": history}


@router.get("/courses/{course_id}/my-attendance")
def my_course_attendance(course_id: str, db: Session = Depends(get_db),
                         user: User = Depends(student_only)):
    course = get_course(db, course_id)
    if enrollment_access(db, user.id, course.id) is None:
        raise HTTPException(403, "Enroll in this course to see attendance")
    return {"course_id": course.id,
            **attendance_percent(db, user.id, course.id)}
