"""Teacher Management module: own profile, listings, availability, credentials."""
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import audit
from app.core.deps import require_roles
from app.core.storage import DOCUMENT_TYPES, get_storage, validate_upload
from app.db.models import (AcademicLevel, Availability, Course, ListingStatus,
                           Role, Seminar, ServiceKind, Skill, Subject,
                           TeacherCredential, TeacherLevel, TeacherProfile,
                           TeacherService, TeacherSkill, TeacherSubject, User,
                           VerificationStatus, Workshop)
from app.db.session import get_db
from app.schemas import AvailabilityIn, ServiceIn, TeacherProfileIn
from app.serializers import availability_out, service_out, teacher_detail

router = APIRouter(prefix="/teachers", tags=["teachers"])
teacher_only = require_roles(Role.TEACHER)


def _own_profile(db: Session, user: User) -> TeacherProfile:
    profile = db.scalar(select(TeacherProfile).where(TeacherProfile.user_id == user.id))
    if profile is None:
        raise HTTPException(404, "Teacher profile not found")
    return profile


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def _clean_names(names: list[str]) -> list[str]:
    """Strip, de-duplicate (case-insensitive) and length-check subject/skill
    names so duplicates cannot violate the composite PK (previously a 500)."""
    seen: dict[str, str] = {}
    for name in names:
        cleaned = name.strip()
        if not cleaned:
            continue
        if len(cleaned) > 120:
            raise HTTPException(400, "Subject/skill names must be 120 characters or fewer")
        seen.setdefault(cleaned.lower(), cleaned)
    return list(seen.values())


def _validate_level_code(db: Session, level_code: str | None) -> None:
    if level_code is not None and not db.scalar(
            select(AcademicLevel).where(AcademicLevel.code == level_code)):
        raise HTTPException(400, f"Unknown academic level: {level_code}")


def _get_or_create_subject(db: Session, name: str) -> Subject:
    subject = db.scalar(select(Subject).where(Subject.name.ilike(name.strip())))
    if subject is None:
        subject = Subject(name=name.strip(), slug=_slug(name)); db.add(subject); db.flush()
    return subject


def _get_or_create_skill(db: Session, name: str) -> Skill:
    skill = db.scalar(select(Skill).where(Skill.name.ilike(name.strip())))
    if skill is None:
        skill = Skill(name=name.strip()); db.add(skill); db.flush()
    return skill


@router.get("/me")
def my_profile(db: Session = Depends(get_db), user: User = Depends(teacher_only)):
    profile = _own_profile(db, user)
    data = teacher_detail(profile)
    data["services"] = [service_out(s, include_moderation=True) for s in profile.services]  # own
    data["credentials"] = [{"id": c.id, "title": c.title, "status": c.status.value,
                            "original_filename": c.original_filename,
                            "review_note": c.review_note} for c in profile.credentials]
    return data


@router.put("/me")
def update_my_profile(payload: TeacherProfileIn, db: Session = Depends(get_db),
                      user: User = Depends(teacher_only)):
    profile = _own_profile(db, user)
    data = payload.model_dump(exclude_unset=True)
    subject_names = data.pop("subject_names", None)
    skill_names = data.pop("skill_names", None)
    level_codes = data.pop("level_codes", None)
    for field, value in data.items():
        setattr(profile, field, value)
    if subject_names is not None:
        profile.subjects = [TeacherSubject(subject=_get_or_create_subject(db, n))
                            for n in _clean_names(subject_names)]
    if skill_names is not None:
        profile.skills = [TeacherSkill(skill=_get_or_create_skill(db, n))
                          for n in _clean_names(skill_names)]
    if level_codes is not None:
        levels = []
        for code in dict.fromkeys(level_codes):
            level = db.scalar(select(AcademicLevel).where(AcademicLevel.code == code))
            if level is None:
                raise HTTPException(400, f"Unknown academic level: {code}")
            levels.append(TeacherLevel(level=level))
        profile.levels = levels
    if profile.verification_status == VerificationStatus.REJECTED:
        profile.verification_status = VerificationStatus.PENDING  # resubmission
    db.commit(); db.refresh(profile)
    return teacher_detail(profile)


@router.post("/me/submit-for-verification")
def submit_for_verification(db: Session = Depends(get_db), user: User = Depends(teacher_only)):
    profile = _own_profile(db, user)
    if not profile.bio or not profile.qualifications:
        raise HTTPException(400, "Add a biography and qualifications before submitting")
    if not profile.credentials:
        raise HTTPException(400, "Upload at least one credential document before submitting")
    if profile.verification_status == VerificationStatus.VERIFIED:
        return {"detail": "Already verified"}
    if profile.verification_status == VerificationStatus.SUSPENDED:
        raise HTTPException(403, "Your teacher profile is suspended by an admin; "
                                 "contact support instead of resubmitting")
    profile.verification_status = VerificationStatus.UNDER_REVIEW
    audit(db, user, "teacher.submit_verification", "teacher_profile", profile.id)
    db.commit()
    return {"detail": "Submitted for admin review", "verification_status": "UNDER_REVIEW"}


@router.post("/me/credentials", status_code=201)
async def upload_credential(file: UploadFile, title: str, db: Session = Depends(get_db),
                            user: User = Depends(teacher_only)):
    profile = _own_profile(db, user)
    title = title.strip()
    if not title or len(title) > 200:
        raise HTTPException(400, "Credential title must be 1-200 characters")
    data, ext = await validate_upload(file, DOCUMENT_TYPES)
    key = get_storage().save("private", data, ext)  # private bucket: never publicly served
    cred = TeacherCredential(teacher_id=profile.id, title=title, storage_key=key,
                             original_filename=(file.filename or "document")[:255],
                             content_type=file.content_type, size_bytes=len(data))
    db.add(cred); db.commit(); db.refresh(cred)
    return {"id": cred.id, "title": cred.title, "status": cred.status.value}


@router.delete("/me/credentials/{credential_id}")
def delete_credential(credential_id: str, db: Session = Depends(get_db),
                      user: User = Depends(teacher_only)):
    profile = _own_profile(db, user)
    cred = db.get(TeacherCredential, credential_id)
    if cred is None or cred.teacher_id != profile.id:
        raise HTTPException(404, "Credential not found")
    get_storage().delete("private", cred.storage_key)
    db.delete(cred); db.commit()
    return {"detail": "Credential deleted"}


@router.post("/me/services", status_code=201)
def create_service(payload: ServiceIn, db: Session = Depends(get_db),
                   user: User = Depends(teacher_only)):
    profile = _own_profile(db, user)
    _validate_level_code(db, payload.level_code)
    service = TeacherService(
        teacher_id=profile.id, kind=payload.kind, title=payload.title,
        description=payload.description,
        subject_id=_get_or_create_subject(db, payload.subject_name).id if payload.subject_name else None,
        level_code=payload.level_code, price_pkr=payload.price_pkr,
        duration_minutes=payload.duration_minutes, mode=payload.mode,
        status=ListingStatus.PENDING_REVIEW)
    db.add(service); db.flush()
    if payload.kind == ServiceKind.COURSE:
        db.add(Course(service_id=service.id, total_sessions=payload.total_sessions or 1,
                      curriculum=payload.curriculum))
    elif payload.kind == ServiceKind.WORKSHOP:
        db.add(Workshop(service_id=service.id, max_participants=payload.max_participants or 20))
    elif payload.kind == ServiceKind.SEMINAR:
        db.add(Seminar(service_id=service.id, max_participants=payload.max_participants or 100,
                       agenda=payload.agenda))
    audit(db, user, "teacher.create_listing", "teacher_service", service.id, payload.kind.value)
    db.commit(); db.refresh(service)
    return service_out(service)


@router.put("/me/services/{service_id}")
def update_service(service_id: str, payload: ServiceIn, db: Session = Depends(get_db),
                   user: User = Depends(teacher_only)):
    profile = _own_profile(db, user)
    service = db.get(TeacherService, service_id)
    if service is None or service.teacher_id != profile.id:
        raise HTTPException(404, "Listing not found")
    _validate_level_code(db, payload.level_code)
    for field in ("title", "description", "level_code", "price_pkr", "duration_minutes", "mode"):
        setattr(service, field, getattr(payload, field))
    if payload.subject_name:
        service.subject_id = _get_or_create_subject(db, payload.subject_name).id
    service.status = ListingStatus.PENDING_REVIEW  # edits require re-moderation
    db.commit(); db.refresh(service)
    return service_out(service)


@router.delete("/me/services/{service_id}")
def archive_service(service_id: str, db: Session = Depends(get_db),
                    user: User = Depends(teacher_only)):
    profile = _own_profile(db, user)
    service = db.get(TeacherService, service_id)
    if service is None or service.teacher_id != profile.id:
        raise HTTPException(404, "Listing not found")
    service.status = ListingStatus.ARCHIVED; db.commit()
    return {"detail": "Listing archived"}


@router.post("/me/availability", status_code=201)
def add_availability(payload: AvailabilityIn, db: Session = Depends(get_db),
                     user: User = Depends(teacher_only)):
    if payload.end_time <= payload.start_time:
        raise HTTPException(400, "End time must be after start time")
    try:
        ZoneInfo(payload.timezone)
    except (ZoneInfoNotFoundError, ValueError):
        raise HTTPException(400, f"Unknown timezone: {payload.timezone}")
    profile = _own_profile(db, user)
    duplicate = db.scalar(select(Availability).where(
        Availability.teacher_id == profile.id, Availability.weekday == payload.weekday,
        Availability.start_time == payload.start_time, Availability.end_time == payload.end_time,
        Availability.timezone == payload.timezone))
    if duplicate:
        raise HTTPException(409, "That availability slot already exists")
    row = Availability(teacher_id=profile.id, **payload.model_dump())
    db.add(row); db.commit(); db.refresh(row)
    return availability_out(row)


@router.delete("/me/availability/{availability_id}")
def delete_availability(availability_id: str, db: Session = Depends(get_db),
                        user: User = Depends(teacher_only)):
    profile = _own_profile(db, user)
    row = db.get(Availability, availability_id)
    if row is None or row.teacher_id != profile.id:
        raise HTTPException(404, "Availability slot not found")
    db.delete(row); db.commit()
    return {"detail": "Availability removed"}
