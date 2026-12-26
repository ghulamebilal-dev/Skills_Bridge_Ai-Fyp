"""Phase 02 dashboards: one clean, role-scoped API surface for the five
dashboards (student / teacher / researcher-mentor / psychologist / admin).

Rules enforced here, in the backend (never only in the UI):
- Every aggregate is a real database query for the signed-in user; empty
  data is 0 / [] / null, never invented numbers. Teacher earnings come from
  sandbox PaymentTransaction rows and are labelled sandbox.
- RBAC: profile fields belonging to another role are rejected with 403,
  availability is teacher/researcher/psychologist only, admin detail views
  are admin only.
- Privacy: a psychologist's license_number appears ONLY in their own
  profile and the admin verification detail (audit-logged). It is never in
  admin user lists/details, marketplace, or search. Mental-health screening
  data is never read by any endpoint in this module.
"""
import json
import re
import time as _time
from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from pydantic import BaseModel, Field, ValidationError, field_validator
from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session

from app.core.audit import audit, notify
from app.core.deps import get_current_user, require_roles
from app.core.security import hash_password, verify_password
from app.core.storage import get_storage
from app.db.models import (AuditLog, Availability, Booking, ListingStatus,
                           Notification, PsychologistProfile,
                           RefreshToken, ResearcherMentorshipRequest,
                           ResearcherProfile, Review, Role, ServiceKind,
                           StudentProfile, Subject, Skill, AcademicLevel,
                           TeacherCredential, TeacherLevel, TeacherProfile,
                           TeacherService, TeacherSkill, TeacherSubject,
                           TeachingMode, User, VerificationStatus)
from app.db.models_phase2 import (AssessmentAttempt, Enrollment,
                                  LearningActivityEvent, LessonProgress,
                                  MentorshipSession, PaymentStatus,
                                  PaymentTransaction, PsychologistAvailability,
                                  ResearchDocument, ResearchProject,
                                  ResearchProjectMember, StudentBadge,
                                  WellbeingAppointment, XpEvent)
from app.db.session import get_db
from app.serializers import notification_out, user_out

router = APIRouter(prefix="/phase02", tags=["phase02"])
admin_only = require_roles(Role.ADMIN)

_PROCESS_START = _time.monotonic()
_ACADEMIC_LEVELS = ("MATRIC", "INTERMEDIATE", "BS", "MPHIL_MS", "PHD")
_PENDING = (VerificationStatus.PENDING, VerificationStatus.UNDER_REVIEW)


# ------------------------------------------------------------------ helpers --
def _naive(dt: datetime | None) -> datetime:
    if dt is None:
        return datetime.min
    return dt.replace(tzinfo=None) if dt.tzinfo else dt


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt else None


def _loads_list(raw: str | None) -> list:
    try:
        value = json.loads(raw or "[]")
    except (ValueError, TypeError):
        return []
    return value if isinstance(value, list) else []


def _count(db: Session, model, *where) -> int:
    return db.scalar(select(func.count()).select_from(model).where(*where)) or 0


def _notifications(db: Session, user_id: str, limit: int = 5) -> dict:
    rows = db.scalars(select(Notification).where(Notification.user_id == user_id)
                      .order_by(Notification.created_at.desc()).limit(limit)).all()
    unread = _count(db, Notification, Notification.user_id == user_id,
                    Notification.is_read.is_(False))
    return {"items": [notification_out(n) for n in rows], "unread": unread}


def _monthly_series(pairs: list[tuple[datetime | None, float]], months: int = 6,
                    value_key: str = "count") -> list[dict]:
    """Last `months` calendar months (incl. current), zero-filled, summing
    the real (timestamp, value) pairs that fall in each month."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    buckets: list[tuple[int, int]] = []
    year, month = now.year, now.month
    for _ in range(months):
        buckets.append((year, month))
        month -= 1
        if month == 0:
            year, month = year - 1, 12
    buckets.reverse()
    totals = {bucket: 0.0 for bucket in buckets}
    for stamp, value in pairs:
        if stamp is None:
            continue
        key = (_naive(stamp).year, _naive(stamp).month)
        if key in totals:
            totals[key] += value
    series = []
    for (y, m) in buckets:
        total = totals[(y, m)]
        total = int(total) if float(total).is_integer() else round(total, 2)
        series.append({"month": f"{y:04d}-{m:02d}",
                       "label": datetime(y, m, 1).strftime("%b %Y"),
                       value_key: total, "value": total})
    return series


def _activity(kind: str, title: str, created_at: datetime | None,
              detail: str | None = None, href: str | None = None,
              entity_id: str | None = None) -> dict:
    return {"id": entity_id, "kind": kind, "title": title, "detail": detail,
            "href": href, "created_at": _iso(created_at),
            "_sort": _naive(created_at)}


def _finish_activity(items: list[dict], limit: int = 10) -> list[dict]:
    items.sort(key=lambda i: i["_sort"], reverse=True)
    for item in items[:limit]:
        item.pop("_sort", None)
    return items[:limit]


def _ensure_profile(db: Session, user: User):
    """The caller's role profile, created empty if registration left none."""
    attr_model = {Role.STUDENT: ("student_profile", StudentProfile),
                  Role.TEACHER: ("teacher_profile", TeacherProfile),
                  Role.RESEARCHER: ("researcher_profile", ResearcherProfile),
                  Role.PSYCHOLOGIST: ("psychologist_profile", PsychologistProfile)}
    if user.role not in attr_model:
        return None
    attr, model = attr_model[user.role]
    profile = getattr(user, attr)
    if profile is None:
        profile = model(user_id=user.id)
        db.add(profile); db.commit(); db.refresh(profile)
    return profile


# ------------------------------------------------------------------ profile --
def _profile_out(db: Session, user: User, *, for_admin: bool = False) -> dict:
    """Unified role profile. `for_admin` strips the psychologist license:
    admins see it only in the audit-logged verification detail."""
    profile = _ensure_profile(db, user)
    out = {**user_out(user), "profile_id": profile.id if profile else None}
    if user.role == Role.STUDENT and profile:
        interests = _loads_list(profile.subjects_interests)
        out.update({
            "academic_level": profile.academic_level,
            "institution": profile.institution, "goals": profile.goals,
            "interests": interests, "subjects_interests": interests,
            "preferred_language": profile.preferred_language,
            "budget_min_pkr": profile.budget_min_pkr,
            "budget_max_pkr": profile.budget_max_pkr,
            "weekly_availability": _loads_list(profile.weekly_availability),
            "leaderboard_opt_in": profile.leaderboard_opt_in,
            "calm_mode": profile.calm_mode})
    elif user.role == Role.TEACHER and profile:
        out.update({
            "headline": profile.headline, "bio": profile.bio,
            "qualifications": profile.qualifications,
            "expertise": profile.expertise,
            "hourly_price_pkr": profile.hourly_price_pkr,
            "experience_years": profile.experience_years,
            "languages": profile.languages,
            "teaching_mode": profile.teaching_mode.value,
            "city": profile.city, "trial_available": profile.trial_available,
            "trial_duration_minutes": profile.trial_duration_minutes,
            "subjects": [ts.subject.name for ts in profile.subjects],
            "skills": [ts.skill.name for ts in profile.skills],
            "levels": [tl.level.code for tl in profile.levels],
            "is_research_mentor": profile.is_research_mentor,
            "research_domains": _loads_list(profile.research_domains),
            "rating_avg": round(profile.rating_avg, 2),
            "rating_count": profile.rating_count,
            "weekly_availability": _availability_out(db, user),
            "verification_status": profile.verification_status.value,
            "verification_note": profile.verification_note})
    elif user.role == Role.RESEARCHER and profile:
        interests = _loads_list(profile.research_interests)
        out.update({
            "headline": profile.headline, "bio": profile.bio,
            "institution": profile.institution,
            "publications": profile.publications,
            "academic_background": profile.academic_background,
            "research_interests": interests, "interests": interests,
            "expertise": profile.expertise, "languages": profile.languages,
            "experience_years": profile.experience_years,
            "weekly_availability": _loads_list(profile.weekly_availability),
            "verification_status": profile.verification_status.value,
            "verification_note": profile.verification_note})
    elif user.role == Role.PSYCHOLOGIST and profile:
        out.update({
            "specialization": profile.specialization, "bio": profile.bio,
            "qualifications": profile.qualifications,
            "experience_years": profile.experience_years,
            "languages": profile.languages,
            "session_fee_pkr": profile.session_fee_pkr,
            "weekly_availability": _availability_out(db, user),
            "verification_status": profile.verification_status.value,
            "verification_note": profile.verification_note})
        if not for_admin:
            out["license_number"] = profile.license_number
    out["profile"] = {k: v for k, v in out.items() if k != "profile"}
    return out


class ProfileIn(BaseModel):
    # common
    full_name: str | None = Field(default=None, min_length=2, max_length=160)
    phone: str | None = Field(default=None, max_length=40)
    timezone: str | None = Field(default=None, max_length=64)
    avatar_url: str | None = Field(default=None, max_length=500)
    # student
    academic_level: str | None = Field(default=None, max_length=40)
    institution: str | None = Field(default=None, max_length=200)
    goals: str | None = Field(default=None, max_length=5000)
    interests: list[str] | None = None
    subjects_interests: list[str] | None = None
    preferred_language: str | None = Field(default=None, max_length=60)
    budget_min_pkr: int | None = Field(default=None, ge=0, le=100_000_000)
    budget_max_pkr: int | None = Field(default=None, ge=0, le=100_000_000)
    leaderboard_opt_in: bool | None = None
    calm_mode: bool | None = None
    # teacher
    headline: str | None = Field(default=None, max_length=200)
    bio: str | None = Field(default=None, max_length=5000)
    qualifications: str | None = Field(default=None, max_length=5000)
    expertise: str | None = Field(default=None, max_length=5000)
    hourly_price_pkr: int | None = Field(default=None, ge=0, le=100_000_000)
    experience_years: int | None = Field(default=None, ge=0, le=80)
    languages: str | None = Field(default=None, max_length=300)
    teaching_mode: str | None = Field(default=None, max_length=20)
    city: str | None = Field(default=None, max_length=120)
    trial_available: bool | None = None
    trial_duration_minutes: int | None = Field(default=None, ge=15, le=120)
    subjects: list[str] | None = None
    subject_names: list[str] | None = None
    skills: list[str] | None = None
    skill_names: list[str] | None = None
    levels: list[str] | None = None
    level_codes: list[str] | None = None
    is_research_mentor: bool | None = None
    research_domains: list[str] | None = None
    # researcher
    publications: str | None = Field(default=None, max_length=10000)
    academic_background: str | None = Field(default=None, max_length=5000)
    research_interests: list[str] | None = None
    # psychologist
    specialization: str | None = Field(default=None, max_length=200)
    license_number: str | None = Field(default=None, max_length=80)
    session_fee_pkr: int | None = Field(default=None, ge=0, le=100_000_000)
    # shared weekly availability (validated as slots, not free JSON)
    weekly_availability: list[dict] | None = None

    @field_validator("full_name")
    @classmethod
    def _name_not_blank(cls, v):
        if v is None:
            return v
        v = v.strip()
        if len(v) < 2:
            raise ValueError("Full name is required")
        return v


_COMMON_FIELDS = {"full_name", "phone", "timezone", "avatar_url"}
_ROLE_FIELDS = {
    Role.STUDENT: _COMMON_FIELDS | {
        "academic_level", "institution", "goals", "interests",
        "subjects_interests", "preferred_language", "budget_min_pkr",
        "budget_max_pkr", "leaderboard_opt_in", "calm_mode",
        "weekly_availability"},
    Role.TEACHER: _COMMON_FIELDS | {
        "headline", "bio", "qualifications", "expertise", "hourly_price_pkr",
        "experience_years", "languages", "teaching_mode", "city",
        "trial_available", "trial_duration_minutes", "subjects",
        "subject_names", "skills", "skill_names", "levels", "level_codes",
        "is_research_mentor", "research_domains", "weekly_availability"},
    Role.RESEARCHER: _COMMON_FIELDS | {
        "headline", "bio", "institution", "publications",
        "academic_background", "research_interests", "interests", "expertise",
        "languages", "experience_years", "weekly_availability"},
    Role.PSYCHOLOGIST: _COMMON_FIELDS | {
        "specialization", "bio", "qualifications", "license_number",
        "experience_years", "languages", "session_fee_pkr",
        "weekly_availability"},
    Role.ADMIN: set(_COMMON_FIELDS),
}
# Read-only fields a client may echo back from GET; ignored, never written.
_READ_ONLY_FIELDS = {"id", "user_id", "profile_id", "email", "role", "status",
                     "email_verified", "verification_status",
                     "verification_note", "rating_avg", "rating_count",
                     "created_at", "updated_at", "profile_completion",
                     "profile_completion_percent"}
_ALL_WRITABLE = set().union(*_ROLE_FIELDS.values())


@router.get("/profile")
def get_profile(db: Session = Depends(get_db),
                user: User = Depends(get_current_user)):
    return _profile_out(db, user)


def _clean_str_list(values: list[str] | None, limit: int = 20) -> list[str]:
    seen: dict[str, str] = {}
    for value in values or []:
        cleaned = str(value).strip()
        if cleaned:
            if len(cleaned) > 160:
                raise HTTPException(400, "List entries must be 160 characters or fewer")
            seen.setdefault(cleaned.lower(), cleaned)
    return list(seen.values())[:limit]


def _get_or_create_subject(db: Session, name: str) -> Subject:
    subject = db.scalar(select(Subject).where(Subject.name.ilike(name)))
    if subject is None:
        slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
        subject = Subject(name=name, slug=slug or name.lower())
        db.add(subject); db.flush()
    return subject


def _get_or_create_skill(db: Session, name: str) -> Skill:
    skill = db.scalar(select(Skill).where(Skill.name.ilike(name)))
    if skill is None:
        skill = Skill(name=name); db.add(skill); db.flush()
    return skill


@router.put("/profile")
def update_profile(payload: dict = Body(...), db: Session = Depends(get_db),
                   user: User = Depends(get_current_user)):
    data = dict(payload or {})
    nested = data.pop("profile", None)
    if isinstance(nested, dict):  # accept {profile: {...}} as well as flat
        data = {**nested, **data}
    allowed = _ROLE_FIELDS[user.role]
    for key, value in data.items():
        if key in _ALL_WRITABLE and key not in allowed and value is not None:
            raise HTTPException(
                403, f"Field '{key}' does not belong to the {user.role.value} profile")
    sent = {k: v for k, v in data.items() if k in allowed}
    try:
        parsed = ProfileIn(**sent)
    except ValidationError as exc:
        raise HTTPException(422, exc.errors()[0]["msg"]
                            if exc.errors() else "Invalid profile data")
    values = {k: getattr(parsed, k) for k in sent}

    profile = _ensure_profile(db, user)
    # --- common user fields
    if values.get("full_name") is not None:
        user.full_name = values["full_name"]
    if "phone" in values:
        user.phone = (values["phone"] or "").strip() or None
    if values.get("timezone"):
        try:
            ZoneInfo(values["timezone"])
        except (ZoneInfoNotFoundError, ValueError):
            raise HTTPException(400, f"Unknown timezone: {values['timezone']}")
        user.timezone = values["timezone"]
    if "avatar_url" in values:
        avatar = values["avatar_url"]
        if not avatar:
            if user.avatar_key:
                get_storage().delete("public", user.avatar_key)
            user.avatar_key = None
        elif "/api/v1/files/public/" in avatar:
            key = avatar.rsplit("/api/v1/files/public/", 1)[-1].strip("/")
            if not key or "/" in key or ".." in key:
                raise HTTPException(400, "Invalid avatar_url")
            user.avatar_key = key
        else:
            raise HTTPException(
                400, "avatar_url must come from the avatar upload endpoint")

    # --- role fields (explicit null clears nullable text fields)
    def set_text(field: str, attr: str | None = None):
        if field in values:
            raw = values[field]
            setattr(profile, attr or field,
                    raw.strip() if isinstance(raw, str) and raw.strip() else
                    (None if raw is None or (isinstance(raw, str) and not raw.strip())
                     else raw))

    if user.role == Role.STUDENT:
        if values.get("academic_level") is not None \
                and values["academic_level"] not in _ACADEMIC_LEVELS:
            raise HTTPException(400, f"Unknown academic level: {values['academic_level']}")
        for field in ("academic_level", "institution", "goals"):
            set_text(field)
        interests = values.get("subjects_interests", values.get("interests"))
        if "interests" in values or "subjects_interests" in values:
            profile.subjects_interests = json.dumps(_clean_str_list(interests))
        if values.get("preferred_language"):
            profile.preferred_language = values["preferred_language"].strip()
        for field in ("budget_min_pkr", "budget_max_pkr"):
            if field in values:
                setattr(profile, field, values[field])
        if profile.budget_min_pkr is not None and profile.budget_max_pkr is not None \
                and profile.budget_min_pkr > profile.budget_max_pkr:
            raise HTTPException(400, "budget_min_pkr cannot exceed budget_max_pkr")
        for field in ("leaderboard_opt_in", "calm_mode"):
            if values.get(field) is not None:
                setattr(profile, field, values[field])
        if "weekly_availability" in values:
            profile.weekly_availability = json.dumps(
                _validate_slots(values["weekly_availability"] or []))
    elif user.role == Role.TEACHER:
        for field in ("headline", "bio", "qualifications", "expertise", "city"):
            set_text(field)
        if values.get("hourly_price_pkr") is not None:
            profile.hourly_price_pkr = values["hourly_price_pkr"]
        if values.get("experience_years") is not None:
            profile.experience_years = values["experience_years"]
        if values.get("languages"):
            profile.languages = values["languages"].strip()
        if values.get("teaching_mode"):
            try:
                profile.teaching_mode = TeachingMode(values["teaching_mode"])
            except ValueError:
                raise HTTPException(400, f"Unknown teaching mode: {values['teaching_mode']}")
        if values.get("trial_available") is not None:
            profile.trial_available = values["trial_available"]
        if values.get("trial_duration_minutes") is not None:
            profile.trial_duration_minutes = values["trial_duration_minutes"]
        if values.get("is_research_mentor") is not None:
            profile.is_research_mentor = values["is_research_mentor"]
        if "research_domains" in values:
            profile.research_domains = json.dumps(
                _clean_str_list(values["research_domains"]))
        subjects = values.get("subject_names", values.get("subjects"))
        if "subjects" in values or "subject_names" in values:
            profile.subjects = [TeacherSubject(subject=_get_or_create_subject(db, n))
                                for n in _clean_str_list(subjects)]
        skills = values.get("skill_names", values.get("skills"))
        if "skills" in values or "skill_names" in values:
            profile.skills = [TeacherSkill(skill=_get_or_create_skill(db, n))
                              for n in _clean_str_list(skills)]
        levels = values.get("level_codes", values.get("levels"))
        if "levels" in values or "level_codes" in values:
            rows = []
            for code in dict.fromkeys(levels or []):
                level = db.scalar(select(AcademicLevel).where(
                    AcademicLevel.code == code))
                if level is None:
                    raise HTTPException(400, f"Unknown academic level: {code}")
                rows.append(TeacherLevel(level=level))
            profile.levels = rows
        if "weekly_availability" in values:
            _sync_teacher_availability(
                db, user, profile, _validate_slots(values["weekly_availability"] or []))
        if profile.verification_status == VerificationStatus.REJECTED:
            profile.verification_status = VerificationStatus.PENDING  # resubmission
    elif user.role == Role.RESEARCHER:
        for field in ("headline", "bio", "institution", "publications",
                      "academic_background", "expertise"):
            set_text(field)
        interests = values.get("research_interests", values.get("interests"))
        if "research_interests" in values or "interests" in values:
            profile.research_interests = json.dumps(_clean_str_list(interests))
        if values.get("languages"):
            profile.languages = values["languages"].strip()
        if values.get("experience_years") is not None:
            profile.experience_years = values["experience_years"]
        if "weekly_availability" in values:
            profile.weekly_availability = json.dumps(
                _validate_slots(values["weekly_availability"] or []))
    elif user.role == Role.PSYCHOLOGIST:
        for field in ("specialization", "bio", "qualifications", "license_number"):
            set_text(field)
        if values.get("experience_years") is not None:
            profile.experience_years = values["experience_years"]
        if values.get("languages"):
            profile.languages = values["languages"].strip()
        if values.get("session_fee_pkr") is not None:
            profile.session_fee_pkr = values["session_fee_pkr"]
        if "weekly_availability" in values:
            _sync_psychologist_availability(
                db, user, profile, _validate_slots(values["weekly_availability"] or []))

    audit(db, user, "phase02.profile_update", "user", user.id,
          f"role={user.role.value}")
    db.commit(); db.refresh(user)
    return _profile_out(db, user)


# ------------------------------------------------------------- availability --
_SLOT_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def _validate_slots(raw) -> list[dict]:
    """Weekly slots [{weekday 0-6, start 'HH:MM', end 'HH:MM'}], end>start.
    Accepts start_time/end_time aliases from the older availability API."""
    if not isinstance(raw, list):
        raise HTTPException(400, "Availability must be a list of slots")
    if len(raw) > 50:
        raise HTTPException(400, "At most 50 availability slots")
    slots, seen = [], set()
    for entry in raw:
        if not isinstance(entry, dict):
            raise HTTPException(400, "Each availability slot must be an object")
        weekday = entry.get("weekday")
        start = entry.get("start") or entry.get("start_time")
        end = entry.get("end") or entry.get("end_time")
        if isinstance(start, str):
            start = start[:5]
        if isinstance(end, str):
            end = end[:5]
        if not isinstance(weekday, int) or isinstance(weekday, bool) \
                or not 0 <= weekday <= 6:
            raise HTTPException(400, "weekday must be an integer 0 (Mon) to 6 (Sun)")
        if not (isinstance(start, str) and _SLOT_RE.match(start)
                and isinstance(end, str) and _SLOT_RE.match(end)):
            raise HTTPException(400, "Slot start/end must be HH:MM (24-hour)")
        if end <= start:
            raise HTTPException(400, "Slot end must be after start")
        key = (weekday, start, end)
        if key not in seen:
            seen.add(key)
            slots.append({"weekday": weekday, "start": start, "end": end,
                          "start_time": start, "end_time": end})
    slots.sort(key=lambda s: (s["weekday"], s["start"]))
    return slots


def _parse_hhmm(value: str) -> time:
    hour, minute = value.split(":")
    return time(int(hour), int(minute))


def _sync_teacher_availability(db: Session, user: User,
                               profile: TeacherProfile, slots: list[dict]):
    for row in list(profile.availability):
        db.delete(row)
    db.flush()
    for slot in slots:
        db.add(Availability(teacher_id=profile.id, weekday=slot["weekday"],
                            start_time=_parse_hhmm(slot["start"]),
                            end_time=_parse_hhmm(slot["end"]),
                            timezone=user.timezone))


def _sync_psychologist_availability(db: Session, user: User,
                                    profile: PsychologistProfile,
                                    slots: list[dict]):
    rows = db.scalars(select(PsychologistAvailability).where(
        PsychologistAvailability.psychologist_id == profile.id)).all()
    for row in rows:
        db.delete(row)
    db.flush()
    for slot in slots:
        db.add(PsychologistAvailability(
            psychologist_id=profile.id, weekday=slot["weekday"],
            start_time=_parse_hhmm(slot["start"]),
            end_time=_parse_hhmm(slot["end"]), timezone=user.timezone))
    profile.weekly_availability = json.dumps(slots)


def _availability_out(db: Session, user: User) -> list[dict]:
    profile = _ensure_profile(db, user)
    if user.role == Role.TEACHER:
        rows = db.scalars(select(Availability).where(
            Availability.teacher_id == profile.id)
            .order_by(Availability.weekday, Availability.start_time)).all()
        return [{"weekday": r.weekday, "start": r.start_time.strftime("%H:%M"),
                 "end": r.end_time.strftime("%H:%M"),
                 "start_time": r.start_time.strftime("%H:%M"),
                 "end_time": r.end_time.strftime("%H:%M"),
                 "timezone": r.timezone} for r in rows]
    if user.role == Role.PSYCHOLOGIST:
        rows = db.scalars(select(PsychologistAvailability).where(
            PsychologistAvailability.psychologist_id == profile.id)
            .order_by(PsychologistAvailability.weekday,
                      PsychologistAvailability.start_time)).all()
        if rows:
            return [{"weekday": r.weekday,
                     "start": r.start_time.strftime("%H:%M"),
                     "end": r.end_time.strftime("%H:%M"),
                     "start_time": r.start_time.strftime("%H:%M"),
                     "end_time": r.end_time.strftime("%H:%M"),
                     "timezone": r.timezone} for r in rows]
        return _validate_slots(_loads_list(profile.weekly_availability))
    if user.role == Role.RESEARCHER:
        return _validate_slots(_loads_list(profile.weekly_availability))
    raise HTTPException(403, "Availability is only for teachers, researchers "
                             "and psychologists")


@router.get("/availability")
def get_availability(db: Session = Depends(get_db),
                     user: User = Depends(get_current_user)):
    slots = _availability_out(db, user)
    return {"items": slots, "slots": slots, "timezone": user.timezone}


@router.put("/availability")
def put_availability(payload=Body(...), db: Session = Depends(get_db),
                     user: User = Depends(get_current_user)):
    if user.role not in (Role.TEACHER, Role.RESEARCHER, Role.PSYCHOLOGIST):
        raise HTTPException(403, "Availability is only for teachers, "
                                 "researchers and psychologists")
    raw = payload
    if isinstance(payload, dict):
        raw = payload.get("slots", payload.get("items",
                                               payload.get("weekly_availability")))
    slots = _validate_slots(raw if raw is not None else [])
    profile = _ensure_profile(db, user)
    if user.role == Role.TEACHER:
        _sync_teacher_availability(db, user, profile, slots)
    elif user.role == Role.PSYCHOLOGIST:
        _sync_psychologist_availability(db, user, profile, slots)
    else:
        profile.weekly_availability = json.dumps(slots)
    audit(db, user, "phase02.availability_update", "user", user.id,
          f"slots={len(slots)}")
    db.commit()
    saved = _availability_out(db, user)
    return {"items": saved, "slots": saved, "timezone": user.timezone}


# ------------------------------------------------------- password / avatar --
class ChangePasswordIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=8, max_length=200)

    @field_validator("new_password")
    @classmethod
    def _strength(cls, v: str) -> str:
        if not any(c.isdigit() for c in v) or not any(c.isalpha() for c in v):
            raise ValueError("Password must contain letters and numbers")
        return v


@router.post("/change-password")
def change_password(payload: ChangePasswordIn, db: Session = Depends(get_db),
                    user: User = Depends(get_current_user)):
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(400, "Current password is incorrect")
    if payload.new_password == payload.current_password:
        raise HTTPException(400, "New password must differ from the current one")
    user.password_hash = hash_password(payload.new_password)
    now = datetime.now(timezone.utc)
    revoked = 0
    for row in db.scalars(select(RefreshToken).where(
            RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))):
        row.revoked_at = now; revoked += 1
    audit(db, user, "phase02.change_password", "user", user.id,
          f"refresh_tokens_revoked={revoked}")
    notify(db, user.id, "security", "Password changed",
           "Your password was changed and other sessions were signed out.")
    db.commit()
    return {"detail": "Password updated. Other sessions have been signed out.",
            "refresh_tokens_revoked": revoked}


@router.delete("/avatar")
def delete_avatar(db: Session = Depends(get_db),
                  user: User = Depends(get_current_user)):
    if user.avatar_key:
        get_storage().delete("public", user.avatar_key)
        user.avatar_key = None
        audit(db, user, "phase02.avatar_delete", "user", user.id)
        db.commit()
    return {"detail": "Avatar removed", "avatar_url": None}


# ---------------------------------------------------------------- dashboard --
def _student_dashboard(db: Session, user: User) -> dict:
    profile = _ensure_profile(db, user)
    interests = _loads_list(profile.subjects_interests)
    checks = [bool(user.full_name), bool(user.phone), bool(user.avatar_key),
              bool(profile.academic_level), bool(profile.institution),
              bool(profile.goals), bool(interests),
              bool(profile.preferred_language), bool(user.timezone)]
    completion = round(100 * sum(checks) / len(checks))

    enrollments = db.scalars(select(Enrollment).where(
        Enrollment.student_id == user.id)).all()
    attempts = db.scalars(select(AssessmentAttempt).where(
        AssessmentAttempt.student_id == user.id)).all()
    badges = _count(db, StudentBadge, StudentBadge.student_id == user.id)
    xp_total = db.scalar(select(func.coalesce(func.sum(XpEvent.points), 0))
                         .where(XpEvent.student_id == user.id)) or 0

    events = db.scalars(select(LearningActivityEvent).where(
        LearningActivityEvent.student_id == user.id)
        .order_by(LearningActivityEvent.created_at.desc()).limit(50)).all()
    progress = db.scalars(select(LessonProgress).where(
        LessonProgress.student_id == user.id)).all()
    # Events above were capped for display; use the full event history for
    # the monthly series so older months are not under-counted.
    all_event_stamps = db.scalars(select(LearningActivityEvent.created_at)
                                  .where(LearningActivityEvent.student_id
                                         == user.id)).all()
    pairs = ([(stamp, 1) for stamp in all_event_stamps]
             + [(e.created_at, 1) for e in enrollments]
             + [(p.updated_at, 1) for p in progress])
    series = _monthly_series(pairs)

    activity = [_activity("learning", e.event_type.replace("_", " ").title(),
                          e.created_at, entity_id=e.id) for e in events[:10]]
    for enrollment in enrollments:
        service = db.get(TeacherService, enrollment.course_service_id)
        activity.append(_activity(
            "enrollment",
            f"Enrolled in {service.title}" if service else "Course enrollment",
            enrollment.created_at, detail=enrollment.status.value,
            href=f"/courses/{enrollment.course_service_id}",
            entity_id=enrollment.id))
    for attempt in attempts:
        if attempt.submitted_at:
            activity.append(_activity(
                "assessment", "Assessment submitted", attempt.submitted_at,
                detail=(f"{attempt.percent:.0f}%" if attempt.percent is not None
                        else attempt.status.value),
                entity_id=attempt.id))

    stats = {
        "profile_completion": completion,
        "profile_completion_percent": completion,
        "academic_level": profile.academic_level,
        "courses": len(enrollments), "enrolled_courses": len(enrollments),
        "completed_courses": sum(1 for e in enrollments
                                 if e.status.value == "COMPLETED"),
        "assessments": len(attempts), "assessment_attempts": len(attempts),
        "achievements": badges, "badges": badges, "xp_total": int(xp_total),
    }
    return {**stats, "stats": stats, "counts": stats,
            "interests": interests,
            "learning_activity": series,
            "learning_activity_monthly": series, "monthly_activity": series,
            "activity_series": series,
            "recent_activity": _finish_activity(activity)}


def _teacher_dashboard(db: Session, user: User) -> dict:
    profile = _ensure_profile(db, user)
    services = db.scalars(select(TeacherService).where(
        TeacherService.teacher_id == profile.id)).all()
    courses = [s for s in services if s.kind == ServiceKind.COURSE]
    service_ids = [s.id for s in services]
    enrollments = db.scalars(select(Enrollment).where(
        Enrollment.course_service_id.in_(service_ids))).all() if service_ids else []
    bookings = db.scalars(select(Booking).where(
        Booking.teacher_id == profile.id)
        .order_by(Booking.created_at.desc()).limit(20)).all()
    reviews = db.scalars(select(Review).where(Review.teacher_id == profile.id)
                         .order_by(Review.created_at.desc()).limit(20)).all()
    if reviews:
        all_ratings = db.scalars(select(Review.rating).where(
            Review.teacher_id == profile.id)).all()
        rating_avg = round(sum(all_ratings) / len(all_ratings), 2)
        rating_count = len(all_ratings)
    else:
        rating_avg, rating_count = round(profile.rating_avg, 2), profile.rating_count

    payments = db.scalars(select(PaymentTransaction).where(
        PaymentTransaction.payee_teacher_id == profile.id,
        PaymentTransaction.status.in_((PaymentStatus.SUCCEEDED,
                                       PaymentStatus.PARTIALLY_REFUNDED)))).all()
    earnings_total = sum(p.amount_pkr - p.refunded_pkr for p in payments)
    earnings_series = _monthly_series(
        [(p.created_at, p.amount_pkr - p.refunded_pkr) for p in payments],
        value_key="amount_pkr")
    earnings = {"total_pkr": earnings_total, "currency": "PKR",
                "is_sandbox": True, "sandbox": True,
                "label": "Sandbox earnings (demo payments, not real money)",
                "monthly": earnings_series, "series": earnings_series}

    activity = []
    for enrollment in enrollments:
        student = db.get(User, enrollment.student_id)
        service = db.get(TeacherService, enrollment.course_service_id)
        activity.append(_activity(
            "enrollment",
            f"{student.full_name if student else 'A student'} enrolled"
            + (f" in {service.title}" if service else ""),
            enrollment.created_at, entity_id=enrollment.id))
    for booking in bookings:
        student = db.get(User, booking.student_id)
        activity.append(_activity(
            "booking",
            f"Booking from {student.full_name if student else 'a student'}",
            booking.created_at, detail=booking.status.value,
            entity_id=booking.id))
    for review in reviews:
        activity.append(_activity("review", f"New {review.rating}-star review",
                                  review.created_at, detail=review.comment,
                                  entity_id=review.id))

    stats = {
        "verification_status": profile.verification_status.value,
        "verification_note": profile.verification_note,
        "total_courses": len(courses), "courses": len(courses),
        "total_listings": len(services),
        "enrolled_students": len({e.student_id for e in enrollments}),
        "students_count": len({e.student_id for e in enrollments}),
        "students": len({e.student_id for e in enrollments}),
        "bookings": _count(db, Booking, Booking.teacher_id == profile.id),
        "earnings_total_pkr": earnings_total,
        "rating_avg": rating_avg, "rating_count": rating_count,
    }
    return {**stats, "stats": stats, "counts": stats, "earnings": earnings,
            "rating": {"avg": rating_avg, "count": rating_count},
            "earnings_monthly": earnings_series,
            "earnings_label": earnings["label"], "is_sandbox": True,
            "recent_activity": _finish_activity(activity)}


def _researcher_dashboard(db: Session, user: User) -> dict:
    profile = _ensure_profile(db, user)
    requests = db.scalars(select(ResearcherMentorshipRequest).where(
        ResearcherMentorshipRequest.researcher_id == profile.id)
        .order_by(ResearcherMentorshipRequest.created_at.desc())).all()
    member_project_ids = set(db.scalars(select(ResearchProjectMember.project_id)
                                        .where(ResearchProjectMember.user_id
                                               == user.id)).all())
    owned = db.scalars(select(ResearchProject).where(
        ResearchProject.owner_id == user.id)).all()
    project_ids = member_project_ids | {p.id for p in owned}
    documents = db.scalars(select(ResearchDocument).where(
        ResearchDocument.uploaded_by == user.id)
        .order_by(ResearchDocument.created_at.desc()).limit(20)).all()
    documents_count = _count(db, ResearchDocument,
                             ResearchDocument.uploaded_by == user.id)
    sessions_count = _count(db, MentorshipSession,
                            MentorshipSession.scheduled_by == user.id)
    series = _monthly_series([(r.created_at, 1) for r in requests])

    activity = []
    for request in requests[:10]:
        student = db.get(User, request.student_id)
        activity.append(_activity(
            "mentorship_request",
            f"Mentorship request: {request.topic}", request.created_at,
            detail=(f"{student.full_name} · {request.status}" if student
                    else request.status),
            href="/researcher", entity_id=request.id))
    for project in owned:
        activity.append(_activity("research_project", project.title,
                                  project.created_at, detail="Research project",
                                  href="/researcher/resources",
                                  entity_id=project.id))
    for document in documents:
        activity.append(_activity("research_document", document.title,
                                  document.created_at, detail="Research document",
                                  entity_id=document.id))

    stats = {
        "verification_status": profile.verification_status.value,
        "verification_note": profile.verification_note,
        "papers_count": documents_count, "documents_count": documents_count,
        "projects_count": len(project_ids),
        "resources_count": documents_count + len(project_ids),
        "mentorship_requests": len(requests),
        "pending_requests": sum(1 for r in requests if r.status == "PENDING"),
        "accepted_requests": sum(1 for r in requests if r.status == "ACCEPTED"),
        "mentees": len({r.student_id for r in requests
                        if r.status == "ACCEPTED"}),
        "sessions_count": sessions_count, "papers": documents_count,
        "requests": len(requests), "resources": documents_count + len(project_ids),
        "sessions": sessions_count,
    }
    return {**stats, "stats": stats, "counts": stats,
            "interests": _loads_list(profile.research_interests),
            "research_interests": _loads_list(profile.research_interests),
            "mentorship_monthly": series, "monthly_activity": series,
            "activity_series": series,
            "recent_activity": _finish_activity(activity)}


def _psychologist_dashboard(db: Session, user: User) -> dict:
    profile = _ensure_profile(db, user)
    appointments = db.scalars(select(WellbeingAppointment).where(
        WellbeingAppointment.psychologist_id == profile.id)
        .order_by(WellbeingAppointment.starts_at.desc())).all()
    now = datetime.now(timezone.utc)
    upcoming = [a for a in appointments
                if _naive(a.starts_at) >= _naive(now)
                and a.status.value in ("PENDING", "CONFIRMED")]
    upcoming.sort(key=lambda a: _naive(a.starts_at))
    upcoming_out = []
    for appointment in upcoming[:10]:
        student = db.get(User, appointment.student_id)
        # No appointment "reason" here: names/times/status are enough for a
        # dashboard list; detail stays in the wellbeing module.
        upcoming_out.append({
            "id": appointment.id, "student_id": appointment.student_id,
            "student_name": student.full_name if student else None,
            "client_name": student.full_name if student else None,
            "starts_at": _iso(appointment.starts_at),
            "ends_at": _iso(appointment.ends_at),
            "status": appointment.status.value})
    resources_count = _count(db, ResearchDocument,
                             ResearchDocument.uploaded_by == user.id)
    activity = []
    for appointment in appointments[:10]:
        student = db.get(User, appointment.student_id)
        activity.append(_activity(
            "appointment",
            f"Session with {student.full_name if student else 'a client'}",
            appointment.created_at, detail=appointment.status.value,
            entity_id=appointment.id))
    stats = {
        "verification_status": profile.verification_status.value,
        "verification_note": profile.verification_note,
        "sessions_total": len(appointments), "total_sessions": len(appointments),
        "upcoming_sessions_count": len(upcoming),
        "completed_sessions": sum(1 for a in appointments
                                  if a.status.value == "COMPLETED"),
        "clients_count": len({a.student_id for a in appointments}),
        "clients": len({a.student_id for a in appointments}),
        "sessions": len(appointments), "resources": resources_count,
        "resources_count": resources_count,
        # No psychologist rating model exists; null, never an invented score.
        "rating_avg": None, "rating_count": 0,
    }
    return {**stats, "stats": stats, "counts": stats, "rating": None,
            "upcoming_sessions": upcoming_out, "upcoming": upcoming_out,
            "recent_activity": _finish_activity(activity)}


def _verification_preview(db: Session, limit: int = 10) -> list[dict]:
    """Pending professional verifications. No license numbers, ever."""
    items = []
    for kind, model in (("teacher", TeacherProfile),
                        ("psychologist", PsychologistProfile),
                        ("researcher", ResearcherProfile)):
        rows = db.scalars(select(model).where(
            model.verification_status.in_(_PENDING))
            .order_by(model.created_at)).all()
        for profile in rows:
            owner = db.get(User, profile.user_id)
            items.append({
                "id": profile.id, "kind": kind, "user_id": profile.user_id,
                "full_name": owner.full_name if owner else None,
                "email": owner.email if owner else None,
                "verification_status": profile.verification_status.value,
                "detail": (getattr(profile, "headline", None)
                           or getattr(profile, "specialization", None)
                           or getattr(profile, "institution", None)),
                "created_at": _iso(profile.created_at),
                "_sort": _naive(profile.created_at)})
    items.sort(key=lambda i: i["_sort"])
    for item in items[:limit]:
        item.pop("_sort", None)
    return items[:limit]


def _admin_dashboard(db: Session, user: User) -> dict:
    # students / teachers / researchers / psychologists / admins
    totals = {role.value.lower() + "s": _count(db, User, User.role == role)
              for role in Role}
    pending_by_kind = {
        "teacher": _count(db, TeacherProfile,
                          TeacherProfile.verification_status.in_(_PENDING)),
        "psychologist": _count(db, PsychologistProfile,
                               PsychologistProfile.verification_status.in_(_PENDING)),
        "researcher": _count(db, ResearcherProfile,
                             ResearcherProfile.verification_status.in_(_PENDING)),
    }
    audit_rows = db.scalars(select(AuditLog)
                            .order_by(AuditLog.created_at.desc()).limit(10)).all()
    activity = []
    for row in audit_rows:
        actor = db.get(User, row.actor_id) if row.actor_id else None
        activity.append(_activity(
            "audit", row.action, row.created_at,
            detail=(f"{actor.full_name} · {row.entity_type}" if actor
                    else row.entity_type),
            entity_id=row.id))
    try:
        db.execute(text("SELECT 1"))
        database = "ok"
    except Exception:
        database = "error"
    health = {"status": "ok" if database == "ok" else "degraded",
              "database": database, "api": "ok",
              "uptime_seconds": int(_time.monotonic() - _PROCESS_START)}
    stats = {
        "users_total": _count(db, User), "total_users": _count(db, User),
        "mentors": totals.get("researchers", 0),
        "pending_requests": sum(pending_by_kind.values()), **totals,
        "pending_verification": sum(pending_by_kind.values()),
        "verification_pending": sum(pending_by_kind.values()),
        "pending_by_kind": pending_by_kind,
    }
    return {**stats, "stats": stats, "counts": stats, "totals": stats,
            "verification_requests": _verification_preview(db),
            "system_health": health, "health": health,
            "recent_activity": _finish_activity(activity)}


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db),
              user: User = Depends(get_current_user)):
    builders = {Role.STUDENT: _student_dashboard, Role.TEACHER: _teacher_dashboard,
                Role.RESEARCHER: _researcher_dashboard,
                Role.PSYCHOLOGIST: _psychologist_dashboard,
                Role.ADMIN: _admin_dashboard}
    data = builders[user.role](db, user)
    notifications = _notifications(db, user.id)
    return {"role": user.role.value, "full_name": user.full_name,
            "user": user_out(user),
            "notifications": notifications,
            "notifications_preview": notifications["items"],
            "unread_notifications": notifications["unread"], **data}


# ------------------------------------------------------------------- search --
def _like(q: str) -> str:
    escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _result(title, subtitle, href, kind) -> dict:
    return {"title": title, "subtitle": subtitle, "href": href, "kind": kind}


@router.get("/search")
def search(q: str = Query(default="", max_length=200),
           db: Session = Depends(get_db),
           user: User = Depends(get_current_user)):
    """Role-scoped search over real rows only; at most 10 results and no
    confidential fields (no license numbers, no screening/appointment
    reasons, no other users' private data)."""
    query = q.strip()
    if not query:
        return {"items": []}
    like = _like(query)
    results: list[dict] = []

    if user.role == Role.STUDENT:
        courses = db.scalars(
            select(TeacherService)
            .join(TeacherProfile, TeacherService.teacher_id == TeacherProfile.id)
            .join(User, TeacherProfile.user_id == User.id)
            .where(TeacherService.kind == ServiceKind.COURSE,
                   TeacherService.status == ListingStatus.APPROVED,
                   TeacherProfile.verification_status == VerificationStatus.VERIFIED,
                   or_(TeacherService.title.ilike(like),
                       TeacherService.description.ilike(like)))
            .limit(5)).all()
        for course in courses:
            teacher = db.get(TeacherProfile, course.teacher_id)
            owner = db.get(User, teacher.user_id) if teacher else None
            results.append(_result(course.title,
                                   f"Course · {owner.full_name}" if owner else "Course",
                                   f"/courses/{course.id}", "course"))
        teachers = db.scalars(
            select(TeacherProfile).join(User, TeacherProfile.user_id == User.id)
            .where(TeacherProfile.verification_status == VerificationStatus.VERIFIED,
                   or_(User.full_name.ilike(like),
                       TeacherProfile.headline.ilike(like),
                       TeacherProfile.expertise.ilike(like)))
            .limit(5)).all()
        for teacher in teachers:
            owner = db.get(User, teacher.user_id)
            results.append(_result(owner.full_name if owner else "Teacher",
                                   teacher.headline or "Verified teacher",
                                   f"/teachers/{teacher.id}", "teacher"))
        researchers = db.scalars(
            select(ResearcherProfile).join(User, ResearcherProfile.user_id == User.id)
            .where(ResearcherProfile.verification_status == VerificationStatus.VERIFIED,
                   or_(User.full_name.ilike(like),
                       ResearcherProfile.headline.ilike(like),
                       ResearcherProfile.research_interests.ilike(like),
                       ResearcherProfile.expertise.ilike(like)))
            .limit(5)).all()
        for researcher in researchers:
            owner = db.get(User, researcher.user_id)
            results.append(_result(owner.full_name if owner else "Researcher",
                                   researcher.headline or "Verified researcher / mentor",
                                   f"/researchers/{researcher.id}", "researcher"))

    elif user.role == Role.TEACHER:
        profile = _ensure_profile(db, user)
        services = db.scalars(select(TeacherService).where(
            TeacherService.teacher_id == profile.id,
            or_(TeacherService.title.ilike(like),
                TeacherService.description.ilike(like))).limit(5)).all()
        for service in services:
            results.append(_result(service.title,
                                   f"Your {service.kind.value.lower()} · "
                                   f"{service.status.value}",
                                   f"/courses/{service.id}", "course"))
        student_ids = set(db.scalars(
            select(Enrollment.student_id)
            .join(TeacherService, Enrollment.course_service_id == TeacherService.id)
            .where(TeacherService.teacher_id == profile.id)).all())
        student_ids |= set(db.scalars(select(Booking.student_id).where(
            Booking.teacher_id == profile.id)).all())
        if student_ids:
            students = db.scalars(select(User).where(
                User.id.in_(student_ids), User.full_name.ilike(like)).limit(5)).all()
            for student in students:
                results.append(_result(student.full_name, "Your student",
                                       "/expert/students", "student"))

    elif user.role == Role.RESEARCHER:
        profile = _ensure_profile(db, user)
        requests = db.scalars(select(ResearcherMentorshipRequest).where(
            ResearcherMentorshipRequest.researcher_id == profile.id,
            ResearcherMentorshipRequest.topic.ilike(like)).limit(5)).all()
        for request in requests:
            student = db.get(User, request.student_id)
            results.append(_result(
                request.topic,
                f"Mentorship request · {student.full_name if student else ''} "
                f"· {request.status}",
                "/researcher", "mentorship_request"))
        projects = db.scalars(select(ResearchProject).where(
            ResearchProject.owner_id == user.id,
            or_(ResearchProject.title.ilike(like),
                ResearchProject.domain.ilike(like))).limit(5)).all()
        for project in projects:
            results.append(_result(project.title, "Your research project",
                                   "/researcher/resources", "project"))
        documents = db.scalars(select(ResearchDocument).where(
            ResearchDocument.uploaded_by == user.id,
            ResearchDocument.title.ilike(like)).limit(5)).all()
        for document in documents:
            results.append(_result(document.title, "Your research document",
                                   "/researcher/resources",
                                   "document"))

    elif user.role == Role.PSYCHOLOGIST:
        profile = _ensure_profile(db, user)
        appointments = db.scalars(select(WellbeingAppointment).where(
            WellbeingAppointment.psychologist_id == profile.id)).all()
        counts: dict[str, int] = {}
        for appointment in appointments:
            counts[appointment.student_id] = counts.get(appointment.student_id, 0) + 1
        if counts:
            clients = db.scalars(select(User).where(
                User.id.in_(list(counts)), User.full_name.ilike(like)).limit(10)).all()
            for client in clients:
                results.append(_result(
                    client.full_name,
                    f"Client · {counts[client.id]} appointment(s)",
                    "/psychologist/appointments", "client"))

    elif user.role == Role.ADMIN:
        users = db.scalars(select(User).where(
            or_(User.full_name.ilike(like), User.email.ilike(like)))
            .order_by(User.created_at.desc()).limit(10)).all()
        for row in users:
            results.append(_result(row.full_name,
                                   f"{row.role.value} · {row.status.value}",
                                   "/admin/users", "user"))

    seen, unique = set(), []
    for item in results:
        key = (item["kind"], item["href"], item["title"])
        if key not in seen:
            seen.add(key); unique.append(item)
    return {"items": unique[:10]}


# ------------------------------------------------------------- admin detail --
@router.get("/admin/users/{user_id}")
def admin_user_detail(user_id: str, db: Session = Depends(get_db),
                      admin: User = Depends(admin_only)):
    """Profile summary for one user. Deliberately NO mental-health screening
    data and NO psychologist license (that lives only in the audit-logged
    verification detail below)."""
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(404, "User not found")
    data = _profile_out(db, target, for_admin=True)
    data.pop("profile", None)
    counts = {}
    if target.role == Role.STUDENT:
        counts = {"enrollments": _count(db, Enrollment,
                                        Enrollment.student_id == target.id),
                  "bookings": _count(db, Booking, Booking.student_id == target.id),
                  "assessment_attempts": _count(
                      db, AssessmentAttempt,
                      AssessmentAttempt.student_id == target.id)}
    elif target.role == Role.TEACHER and target.teacher_profile:
        counts = {"listings": _count(db, TeacherService,
                                     TeacherService.teacher_id
                                     == target.teacher_profile.id),
                  "bookings": _count(db, Booking, Booking.teacher_id
                                     == target.teacher_profile.id),
                  "credentials": _count(db, TeacherCredential,
                                        TeacherCredential.teacher_id
                                        == target.teacher_profile.id)}
    elif target.role == Role.RESEARCHER and target.researcher_profile:
        counts = {"mentorship_requests": _count(
                      db, ResearcherMentorshipRequest,
                      ResearcherMentorshipRequest.researcher_id
                      == target.researcher_profile.id),
                  "projects": _count(db, ResearchProject,
                                     ResearchProject.owner_id == target.id),
                  "documents": _count(db, ResearchDocument,
                                      ResearchDocument.uploaded_by == target.id)}
    elif target.role == Role.PSYCHOLOGIST and target.psychologist_profile:
        counts = {"appointments": _count(
            db, WellbeingAppointment, WellbeingAppointment.psychologist_id
            == target.psychologist_profile.id)}
    data["counts"] = counts
    data["profile"] = {k: v for k, v in data.items() if k != "profile"}
    return data


_VERIFICATION_MODELS = {"teacher": TeacherProfile,
                        "psychologist": PsychologistProfile,
                        "researcher": ResearcherProfile}


@router.get("/admin/verification/{kind}/{profile_id}")
def admin_verification_detail(kind: str, profile_id: str,
                              db: Session = Depends(get_db),
                              admin: User = Depends(admin_only)):
    """Full verification evidence for one professional. Viewing teacher
    credentials / a psychologist license is audit-logged."""
    model = _VERIFICATION_MODELS.get(kind)
    if model is None:
        raise HTTPException(404, "Unknown verification kind")
    profile = db.get(model, profile_id)
    if profile is None:
        raise HTTPException(404, f"{kind.title()} profile not found")
    owner = db.get(User, profile.user_id)
    data = _profile_out(db, owner, for_admin=True) if owner else {}
    data.pop("profile", None)
    data.update({"id": profile.id, "profile_id": profile.id, "kind": kind,
                 "verification_status": profile.verification_status.value,
                 "verification_note": getattr(profile, "verification_note", None)})
    if kind == "teacher":
        credentials = db.scalars(select(TeacherCredential).where(
            TeacherCredential.teacher_id == profile.id)
            .order_by(TeacherCredential.created_at)).all()
        # Metadata only: storage keys stay private, files go through the
        # existing audited download endpoint.
        data["credentials"] = [{
            "id": c.id, "title": c.title, "status": c.status.value,
            "original_filename": c.original_filename,
            "content_type": c.content_type, "size_bytes": c.size_bytes,
            "review_note": c.review_note, "created_at": _iso(c.created_at)}
            for c in credentials]
    elif kind == "psychologist":
        data["license_number"] = profile.license_number
        data["qualifications"] = profile.qualifications
    elif kind == "researcher":
        data["publications"] = profile.publications
        data["academic_background"] = profile.academic_background
        data["institution"] = profile.institution
    audit(db, admin, "admin.verification_detail_viewed", f"{kind}_profile",
          profile.id, "credentials/license detail viewed" if kind != "researcher"
          else "verification detail viewed")
    db.commit()
    data["profile"] = {k: v for k, v in data.items() if k != "profile"}
    return data
