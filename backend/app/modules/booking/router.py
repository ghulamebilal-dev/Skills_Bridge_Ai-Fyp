"""Booking & Scheduling module.

Trial business rules (documented, enforced here + DB partial unique index):
- A student may hold free trials with at most 3 DIFFERENT teachers.
- One active trial per student+teacher (PENDING/CONFIRMED/COMPLETED).
- REJECTED or CANCELLED trials do not consume the allowance and the student
  may re-request from the same teacher later.
- Identity always comes from the authenticated token, never the request body.
"""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.audit import audit, notify
from app.core.phase2 import award_xp, log_activity
from app.core.deps import get_current_user, require_roles
from app.db.models import (AccountStatus, Availability, Booking, BookingStatus, ListingStatus,
                           Review, Role, TeacherProfile, TeacherService,
                           TrialRequest, User, VerificationStatus)
from app.db.session import get_db
from app.schemas import BookingIn, DecisionIn, ReviewIn, TrialRequestIn
from app.serializers import booking_out, trial_out

router = APIRouter(prefix="/bookings", tags=["bookings"])
student_only = require_roles(Role.STUDENT)
teacher_only = require_roles(Role.TEACHER)
ACTIVE = (BookingStatus.PENDING, BookingStatus.CONFIRMED)
COUNTED_TRIAL = (BookingStatus.PENDING, BookingStatus.CONFIRMED, BookingStatus.COMPLETED)
MAX_TRIAL_TEACHERS = 3
TRANSITIONS = {
    BookingStatus.PENDING: {BookingStatus.CONFIRMED, BookingStatus.REJECTED, BookingStatus.CANCELLED},
    BookingStatus.CONFIRMED: {BookingStatus.CANCELLED, BookingStatus.COMPLETED},
    BookingStatus.REJECTED: set(), BookingStatus.CANCELLED: set(), BookingStatus.COMPLETED: set(),
}
DECISIONS = {"confirm": BookingStatus.CONFIRMED, "reject": BookingStatus.REJECTED,
             "cancel": BookingStatus.CANCELLED, "complete": BookingStatus.COMPLETED}


def _aware(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        raise HTTPException(400, "Timestamps must include a timezone offset")
    return dt.astimezone(timezone.utc)


def _check_availability(db: Session, teacher: TeacherProfile, start: datetime, end: datetime) -> None:
    slots = db.scalars(select(Availability).where(Availability.teacher_id == teacher.id)).all()
    if not slots:
        raise HTTPException(409, "Teacher has not published any availability")
    for slot in slots:
        try:
            tz = ZoneInfo(slot.timezone)
        except ZoneInfoNotFoundError:
            tz = timezone.utc
        local_start, local_end = start.astimezone(tz), end.astimezone(tz)
        if (local_start.weekday() == slot.weekday and local_start.date() == local_end.date()
                and slot.start_time <= local_start.time() and local_end.time() <= slot.end_time):
            return
    raise HTTPException(409, "Requested time is outside the teacher's published availability")


def _check_conflicts(db: Session, student_id: str, teacher_id: str,
                     start: datetime, end: datetime) -> None:
    overlap = lambda model: (model.starts_at < end) & (model.ends_at > start)  # noqa: E731
    teacher_clash = db.scalar(select(func.count()).select_from(Booking).where(
        Booking.teacher_id == teacher_id, Booking.status.in_(ACTIVE), overlap(Booking))) or \
        db.scalar(select(func.count()).select_from(TrialRequest).where(
            TrialRequest.teacher_id == teacher_id, TrialRequest.status.in_(ACTIVE),
            overlap(TrialRequest)))
    if teacher_clash:
        raise HTTPException(409, "Teacher already has a session at that time")
    student_clash = db.scalar(select(func.count()).select_from(Booking).where(
        Booking.student_id == student_id, Booking.status.in_(ACTIVE), overlap(Booking))) or \
        db.scalar(select(func.count()).select_from(TrialRequest).where(
            TrialRequest.student_id == student_id, TrialRequest.status.in_(ACTIVE),
            overlap(TrialRequest)))
    if student_clash:
        raise HTTPException(409, "You already have a session at that time")


def _verified_teacher(db: Session, teacher_id: str) -> TeacherProfile:
    teacher = db.get(TeacherProfile, teacher_id)
    if (teacher is None or teacher.verification_status != VerificationStatus.VERIFIED
            or teacher.user.status != AccountStatus.ACTIVE):
        raise HTTPException(404, "Teacher is not available for booking")
    return teacher


@router.post("/trials", status_code=201)
def request_trial(payload: TrialRequestIn, db: Session = Depends(get_db),
                  user: User = Depends(student_only)):
    teacher = _verified_teacher(db, payload.teacher_id)
    if not teacher.trial_available:
        raise HTTPException(409, "This teacher does not offer free trials")
    start = _aware(payload.starts_at)
    if start < datetime.now(timezone.utc):
        raise HTTPException(400, "Trial time must be in the future")
    end = start + timedelta(minutes=teacher.trial_duration_minutes)

    duplicate = db.scalar(select(TrialRequest).where(
        TrialRequest.student_id == user.id, TrialRequest.teacher_id == teacher.id,
        TrialRequest.status.in_(COUNTED_TRIAL)))
    if duplicate:
        raise HTTPException(409, "You already have a trial with this teacher")
    distinct_teachers = db.scalar(select(func.count(func.distinct(TrialRequest.teacher_id))).where(
        TrialRequest.student_id == user.id, TrialRequest.status.in_(COUNTED_TRIAL))) or 0
    if distinct_teachers >= MAX_TRIAL_TEACHERS:
        raise HTTPException(409, "Free trial limit reached: maximum 3 trials with 3 different teachers")

    _check_availability(db, teacher, start, end)
    _check_conflicts(db, user.id, teacher.id, start, end)
    trial = TrialRequest(student_id=user.id, teacher_id=teacher.id, starts_at=start,
                         ends_at=end, message=payload.message)
    db.add(trial)
    notify(db, teacher.user_id, "trial_request", "New free trial request",
           f"{user.full_name} requested a trial session.", "/dashboard/teacher")
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "You already have an active trial with this teacher")
    db.refresh(trial)
    return trial_out(trial, teacher_name=teacher.user.full_name, student_name=user.full_name)


@router.post("", status_code=201)
def create_booking(payload: BookingIn, db: Session = Depends(get_db),
                   user: User = Depends(student_only)):
    service = db.get(TeacherService, payload.service_id)
    if service is None or service.status != ListingStatus.APPROVED:
        raise HTTPException(404, "Service is not available for booking")
    teacher = _verified_teacher(db, service.teacher_id)
    start = _aware(payload.starts_at)
    if start < datetime.now(timezone.utc):
        raise HTTPException(400, "Booking time must be in the future")
    end = start + timedelta(minutes=service.duration_minutes)
    _check_availability(db, teacher, start, end)
    _check_conflicts(db, user.id, teacher.id, start, end)
    booking = Booking(student_id=user.id, teacher_id=teacher.id, service_id=service.id,
                      starts_at=start, ends_at=end, price_pkr_snapshot=service.price_pkr,
                      message=payload.message)
    db.add(booking)
    notify(db, teacher.user_id, "booking_request", "New booking request",
           f"{user.full_name} booked '{service.title}'.", "/dashboard/teacher")
    db.commit(); db.refresh(booking)
    return booking_out(booking)


def _apply_decision(db: Session, record, payload: DecisionIn, user: User, kind: str) -> None:
    target = DECISIONS.get(payload.decision)
    if target is None:
        raise HTTPException(400, f"Unknown decision: {payload.decision}")
    if target not in TRANSITIONS[record.status]:
        raise HTTPException(409, f"Cannot move from {record.status.value} to {target.value}")
    is_student = record.student_id == user.id
    teacher = db.get(TeacherProfile, record.teacher_id)
    is_teacher = teacher is not None and teacher.user_id == user.id
    if user.role == Role.ADMIN:
        pass
    elif target == BookingStatus.CANCELLED and (is_student or is_teacher):
        pass
    elif target in (BookingStatus.CONFIRMED, BookingStatus.REJECTED, BookingStatus.COMPLETED) and is_teacher:
        pass
    else:
        raise HTTPException(403, "You cannot perform this action on this record")
    record.status = target
    record.decided_at = datetime.now(timezone.utc)
    if target == BookingStatus.COMPLETED:
        award_xp(db, record.student_id,
                 "booking_complete" if kind == "booking" else "trial_complete",
                 f"{kind}-complete:{record.id}", f"{kind.title()} completed")
        log_activity(db, record.student_id, f"{kind}_completed", kind, record.id)
    other_id = teacher.user_id if is_student else record.student_id
    notify(db, other_id, f"{kind}_{target.value.lower()}", f"{kind.title()} {target.value.lower()}",
           f"A {kind} was {target.value.lower()}.", "/dashboard",
           template="booking",
           context={"heading": f"{kind.title()} {target.value.lower()}",
                    "message": f"Your {kind} was {target.value.lower()}.",
                    "action_url": "/dashboard"})
    audit(db, user, f"{kind}.{target.value.lower()}", kind, record.id)
    db.commit()


@router.post("/trials/{trial_id}/decision")
def trial_decision(trial_id: str, payload: DecisionIn, db: Session = Depends(get_db),
                   user: User = Depends(get_current_user)):
    trial = db.get(TrialRequest, trial_id)
    if trial is None:
        raise HTTPException(404, "Trial request not found")
    _apply_decision(db, trial, payload, user, "trial")
    teacher = db.get(TeacherProfile, trial.teacher_id)
    return trial_out(trial, teacher_name=teacher.user.full_name if teacher else None)


@router.post("/{booking_id}/decision")
def booking_decision(booking_id: str, payload: DecisionIn, db: Session = Depends(get_db),
                     user: User = Depends(get_current_user)):
    booking = db.get(Booking, booking_id)
    if booking is None:
        raise HTTPException(404, "Booking not found")
    _apply_decision(db, booking, payload, user, "booking")
    return booking_out(booking)


@router.get("/mine")
def my_bookings(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if user.role == Role.STUDENT:
        bookings = db.scalars(select(Booking).where(Booking.student_id == user.id)
                              .order_by(Booking.starts_at.desc())).all()
        trials = db.scalars(select(TrialRequest).where(TrialRequest.student_id == user.id)
                            .order_by(TrialRequest.starts_at.desc())).all()
    elif user.role == Role.TEACHER:
        profile = db.scalar(select(TeacherProfile).where(TeacherProfile.user_id == user.id))
        if profile is None:
            return {"bookings": [], "trials": [], "trial_teachers_used": 0}
        bookings = db.scalars(select(Booking).where(Booking.teacher_id == profile.id)
                              .order_by(Booking.starts_at.desc())).all()
        trials = db.scalars(select(TrialRequest).where(TrialRequest.teacher_id == profile.id)
                            .order_by(TrialRequest.starts_at.desc())).all()
    else:
        raise HTTPException(403, "Bookings are available to students and teachers")
    trial_items = []
    for t in trials:
        teacher = db.get(TeacherProfile, t.teacher_id)
        student = db.get(User, t.student_id)
        trial_items.append(trial_out(t, teacher.user.full_name if teacher else None,
                                     student.full_name if student else None))
    used = 0
    if user.role == Role.STUDENT:
        used = db.scalar(select(func.count(func.distinct(TrialRequest.teacher_id))).where(
            TrialRequest.student_id == user.id, TrialRequest.status.in_(COUNTED_TRIAL))) or 0
    return {"bookings": [booking_out(b) for b in bookings], "trials": trial_items,
            "trial_teachers_used": used, "trial_teachers_limit": MAX_TRIAL_TEACHERS}


@router.post("/{booking_id}/review", status_code=201)
def review_booking(booking_id: str, payload: ReviewIn, db: Session = Depends(get_db),
                   user: User = Depends(student_only)):
    booking = db.get(Booking, booking_id)
    if booking is None or booking.student_id != user.id:
        raise HTTPException(404, "Booking not found")
    if booking.status != BookingStatus.COMPLETED:
        raise HTTPException(409, "Only completed bookings can be reviewed")
    if db.scalar(select(Review).where(Review.booking_id == booking.id)):
        raise HTTPException(409, "This booking has already been reviewed")
    review = Review(booking_id=booking.id, student_id=user.id, teacher_id=booking.teacher_id,
                    rating=payload.rating, comment=payload.comment)
    db.add(review)
    teacher = db.get(TeacherProfile, booking.teacher_id)
    # Weighted update so pre-existing aggregate (e.g. seed/imported history)
    # is preserved instead of collapsing to just this one review.
    teacher.rating_avg = ((teacher.rating_avg * teacher.rating_count + payload.rating)
                          / (teacher.rating_count + 1))
    teacher.rating_count = teacher.rating_count + 1
    db.commit()
    return {"id": review.id, "rating": review.rating, "comment": review.comment}
