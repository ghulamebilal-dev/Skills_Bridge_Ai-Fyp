"""Researcher / Mentor module (Phase 01 exact-UI brief).

A first-class RESEARCHER role: own profile (admin-verified before public
listing), a public directory of verified researchers, student mentorship
requests, and accept/decline management. Research resources are the
researcher's own research projects where present; no invented content.
"""
import json

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.audit import audit, notify
from app.core.deps import get_current_user, require_roles
from app.db.models import (ResearcherMentorshipRequest, ResearcherProfile,
                           Role, User, VerificationStatus)
from app.db.models_prod import ResearchPublication
from app.db.session import get_db

router = APIRouter(tags=["researcher"])
researcher_only = require_roles(Role.RESEARCHER)
student_only = require_roles(Role.STUDENT)


class ResearcherProfileIn(BaseModel):
    headline: str | None = Field(default=None, max_length=200)
    bio: str | None = None
    institution: str | None = Field(default=None, max_length=200)
    research_interests: list[str] | None = None
    expertise: str | None = None
    languages: str | None = Field(default=None, max_length=300)
    experience_years: int | None = Field(default=None, ge=0, le=80)
    publications: str | None = Field(default=None, max_length=10000)
    academic_background: str | None = Field(default=None, max_length=5000)


class MentorshipRequestIn(BaseModel):
    topic: str = Field(min_length=3, max_length=200)
    message: str | None = Field(default=None, max_length=2000)


class MentorshipDecisionIn(BaseModel):
    decision: str  # accept | decline


class PublicationIn(BaseModel):
    title: str = Field(min_length=2, max_length=300)
    authors: str | None = Field(default=None, max_length=500)
    venue: str | None = Field(default=None, max_length=300)
    year: int | None = Field(default=None, ge=1900, le=2100)
    doi: str | None = Field(default=None, max_length=200)
    url: str | None = Field(default=None, max_length=500)
    abstract: str | None = Field(default=None, max_length=5000)

    @field_validator("url")
    @classmethod
    def url_scheme(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        cleaned = value.strip()
        if not cleaned.lower().startswith(("http://", "https://")):
            raise ValueError("URL must start with http:// or https://")
        return cleaned


def publication_out(p: ResearchPublication) -> dict:
    return {"id": p.id, "researcher_id": p.researcher_id, "title": p.title,
            "authors": p.authors, "venue": p.venue, "year": p.year,
            "doi": p.doi, "url": p.url, "abstract": p.abstract,
            "created_at": p.created_at.isoformat() if p.created_at else None}


def _publications(db: Session, profile_id: str) -> list[ResearchPublication]:
    return db.scalars(select(ResearchPublication).where(
        ResearchPublication.researcher_id == profile_id).order_by(
        ResearchPublication.year.desc(), ResearchPublication.created_at.desc())).all()


def profile_out(p: ResearcherProfile, *, include_email: bool = False,
                publications: list[ResearchPublication] | None = None) -> dict:
    out = {
        "id": p.id, "user_id": p.user_id,
        "full_name": p.user.full_name if p.user else None,
        "headline": p.headline, "bio": p.bio, "institution": p.institution,
        "research_interests": json.loads(p.research_interests or "[]"),
        "expertise": p.expertise, "languages": p.languages,
        "publications": p.publications,
        "academic_background": p.academic_background,
        "experience_years": p.experience_years,
        "verification_status": p.verification_status.value,
        "publication_records": [publication_out(x) for x in (publications or [])],
    }
    if include_email and p.user:
        out["email"] = p.user.email
    return out


def _own_profile(db: Session, user: User) -> ResearcherProfile:
    profile = user.researcher_profile
    if profile is None:
        profile = ResearcherProfile(user_id=user.id)
        db.add(profile); db.commit(); db.refresh(profile)
    return profile


def _request_out(db: Session, r: ResearcherMentorshipRequest) -> dict:
    student = db.get(User, r.student_id)
    return {"id": r.id, "researcher_id": r.researcher_id,
            "student_id": r.student_id,
            "student_name": student.full_name if student else None,
            "topic": r.topic, "message": r.message, "status": r.status,
            "created_at": r.created_at.isoformat()}


@router.get("/researchers")
def list_researchers(db: Session = Depends(get_db)):
    """Public directory: admin-verified researchers only."""
    rows = db.scalars(select(ResearcherProfile).where(
        ResearcherProfile.verification_status == VerificationStatus.VERIFIED)
        .order_by(ResearcherProfile.created_at)).all()
    return {"items": [profile_out(p, publications=_publications(db, p.id))
                      for p in rows]}


@router.post("/researchers/{researcher_id}/mentorship-requests", status_code=201)
def request_mentorship(researcher_id: str, payload: MentorshipRequestIn,
                       db: Session = Depends(get_db),
                       user: User = Depends(student_only)):
    profile = db.get(ResearcherProfile, researcher_id)
    if profile is None or profile.verification_status != VerificationStatus.VERIFIED:
        raise HTTPException(404, "Verified researcher not found")
    existing = db.scalar(select(ResearcherMentorshipRequest).where(
        ResearcherMentorshipRequest.researcher_id == profile.id,
        ResearcherMentorshipRequest.student_id == user.id,
        ResearcherMentorshipRequest.status == "PENDING"))
    if existing:
        raise HTTPException(409, "You already have a pending request with this mentor")
    row = ResearcherMentorshipRequest(researcher_id=profile.id, student_id=user.id,
                                      topic=payload.topic.strip(),
                                      message=(payload.message or "").strip() or None)
    db.add(row); db.flush()
    notify(db, profile.user_id, "mentorship_request", "New mentorship request",
           f"{user.full_name} requested mentorship: {row.topic}", "/researcher")
    audit(db, user, "mentorship.request", "researcher_mentorship_request", row.id)
    db.commit(); db.refresh(row)
    return _request_out(db, row)


@router.get("/researcher/me")
def my_profile(db: Session = Depends(get_db), user: User = Depends(researcher_only)):
    profile = _own_profile(db, user)
    return profile_out(profile, include_email=True,
                       publications=_publications(db, profile.id))


@router.put("/researcher/me")
def update_my_profile(payload: ResearcherProfileIn, db: Session = Depends(get_db),
                      user: User = Depends(researcher_only)):
    profile = _own_profile(db, user)
    data = payload.model_dump(exclude_unset=True)
    if "research_interests" in data:
        interests = [str(i).strip() for i in (data.pop("research_interests") or []) if str(i).strip()]
        profile.research_interests = json.dumps(interests[:20])
    for field, value in data.items():
        if value is not None:
            setattr(profile, field, value)
    audit(db, user, "researcher.profile_update", "researcher_profile", profile.id)
    db.commit(); db.refresh(profile)
    return profile_out(profile, include_email=True,
                       publications=_publications(db, profile.id))


@router.get("/researcher/me/publications")
def list_my_publications(db: Session = Depends(get_db),
                         user: User = Depends(researcher_only)):
    profile = _own_profile(db, user)
    return {"items": [publication_out(p) for p in _publications(db, profile.id)]}


@router.post("/researcher/me/publications", status_code=201)
def add_publication(payload: PublicationIn, db: Session = Depends(get_db),
                    user: User = Depends(researcher_only)):
    profile = _own_profile(db, user)
    row = ResearchPublication(researcher_id=profile.id, **payload.model_dump())
    db.add(row); db.flush()
    audit(db, user, "researcher.publication_added", "research_publication", row.id)
    db.commit(); db.refresh(row)
    return publication_out(row)


@router.put("/researcher/me/publications/{publication_id}")
def update_publication(publication_id: str, payload: PublicationIn,
                       db: Session = Depends(get_db),
                       user: User = Depends(researcher_only)):
    profile = _own_profile(db, user)
    row = db.get(ResearchPublication, publication_id)
    if row is None or row.researcher_id != profile.id:
        raise HTTPException(404, "Publication not found")
    for field, value in payload.model_dump().items():
        setattr(row, field, value)
    audit(db, user, "researcher.publication_updated", "research_publication", row.id)
    db.commit(); db.refresh(row)
    return publication_out(row)


@router.delete("/researcher/me/publications/{publication_id}")
def delete_publication(publication_id: str, db: Session = Depends(get_db),
                       user: User = Depends(researcher_only)):
    profile = _own_profile(db, user)
    row = db.get(ResearchPublication, publication_id)
    if row is None or row.researcher_id != profile.id:
        raise HTTPException(404, "Publication not found")
    db.delete(row)
    audit(db, user, "researcher.publication_deleted", "research_publication",
          publication_id)
    db.commit()
    return {"detail": "Publication removed"}


@router.post("/researcher/me/submit-for-verification")
def submit_for_verification(db: Session = Depends(get_db),
                            user: User = Depends(researcher_only)):
    profile = _own_profile(db, user)
    if profile.verification_status == VerificationStatus.VERIFIED:
        return {"detail": "Profile is already verified",
                "verification_status": profile.verification_status.value}
    profile.verification_status = VerificationStatus.UNDER_REVIEW
    audit(db, user, "researcher.submit_verification", "researcher_profile", profile.id)
    db.commit()
    return {"detail": "Submitted for admin verification",
            "verification_status": profile.verification_status.value}


@router.get("/researcher/me/dashboard")
def researcher_dashboard(db: Session = Depends(get_db),
                         user: User = Depends(researcher_only)):
    profile = _own_profile(db, user)
    requests = db.scalars(select(ResearcherMentorshipRequest).where(
        ResearcherMentorshipRequest.researcher_id == profile.id)
        .order_by(ResearcherMentorshipRequest.created_at.desc())).all()
    # Research resources: the researcher's own research-workspace projects,
    # when the research module has any for this user. Empty is honest.
    resources = []
    try:
        from app.db.models_phase2 import ResearchProject
        projects = db.scalars(select(ResearchProject).where(
            ResearchProject.owner_id == user.id)
            .order_by(ResearchProject.created_at.desc()).limit(20)).all()
        resources = [{"id": p.id, "title": getattr(p, "title", None),
                      "status": str(getattr(p, "status", "") or "")} for p in projects]
    except Exception:
        resources = []
    return {
        "profile": profile_out(profile, include_email=True,
                               publications=_publications(db, profile.id)),
        "verification_status": profile.verification_status.value,
        "publication_records": [publication_out(p) for p in
                                _publications(db, profile.id)],
        "mentorship_requests": [_request_out(db, r) for r in requests],
        "counts": {
            "pending": sum(1 for r in requests if r.status == "PENDING"),
            "accepted": sum(1 for r in requests if r.status == "ACCEPTED"),
            "declined": sum(1 for r in requests if r.status == "DECLINED"),
            "mentees": len({r.student_id for r in requests if r.status == "ACCEPTED"}),
        },
        "research_resources": resources,
    }


@router.post("/researcher/me/mentorship-requests/{request_id}/decision")
def decide_mentorship(request_id: str, payload: MentorshipDecisionIn,
                      db: Session = Depends(get_db),
                      user: User = Depends(researcher_only)):
    profile = _own_profile(db, user)
    row = db.get(ResearcherMentorshipRequest, request_id)
    if row is None or row.researcher_id != profile.id:
        raise HTTPException(404, "Mentorship request not found")
    mapping = {"accept": "ACCEPTED", "decline": "DECLINED"}
    if payload.decision not in mapping:
        raise HTTPException(400, "Decision must be accept or decline")
    if row.status != "PENDING":
        raise HTTPException(409, f"Request already {row.status.lower()}")
    row.status = mapping[payload.decision]
    notify(db, row.student_id, "mentorship_decision", "Mentorship request update",
           f"Your mentorship request was {row.status.lower()}.", "/student")
    audit(db, user, f"mentorship.{payload.decision}",
          "researcher_mentorship_request", row.id)
    db.commit()
    return _request_out(db, row)
