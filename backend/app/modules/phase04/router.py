"""Phase 04 API: recommendations, feedback/saved, learning path, mentor
express-interest. Student-only (other roles 403); records are scoped to
the authenticated student (cross-student access 404).
"""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import audit
from app.core.deps import require_roles
from app.db.models import (ResearcherMentorshipRequest, ResearcherProfile,
                           Role, User, VerificationStatus)
from app.db.models_phase04 import (LearningMilestone, LearningPath,
                                   RecommendationFeedback, RecommendationRun,
                                   SavedRecommendation)
from app.db.session import get_db
from app.modules.phase04 import hybrid, learning_path as lp, service
from app.modules.phase04.profile_analysis import GOALS, refresh_profile

router = APIRouter(prefix="/phase04", tags=["phase04"])
student_only = require_roles(Role.STUDENT)

PLURAL_TO_KIND = {"teachers": "teacher", "courses": "course",
                  "mentors": "mentor", "resources": "resource"}
FEEDBACK_ACTIONS = ("LIKE", "DISLIKE", "SAVE", "UNSAVE", "NOT_INTERESTED",
                    "RELEVANT", "CLEAR")


def _public(items):
    return [hybrid.strip_internal(i) for i in items]


def _profile_summary(profile: dict) -> dict:
    return {
        "completeness": profile["completeness"],
        "skill_level": profile.get("skill_level"),
        "latest_score": profile.get("latest_score"),
        "goals": profile.get("goals") or [],
        "interests": profile.get("interests") or [],
        "weak_areas": profile.get("weak_areas") or [],
        "strong_areas": profile.get("strong_areas") or [],
        "budget": profile.get("budget"),
        "learning_mode": profile.get("learning_mode"),
        "weekly_hours": profile.get("weekly_hours"),
        "cold_start": profile.get("cold_start", False),
        "missing": profile.get("missing") or [],
    }


@router.get("/overview")
def overview(user: User = Depends(student_only), db: Session = Depends(get_db)):
    result = service.generate(db, user, trigger="auto")
    profile = result["profile"]
    path = lp.active_path(db, user)
    db.commit()
    return {
        "profile": _profile_summary(profile),
        "recommendations": {
            "teachers": _public(result["items"]["teacher"][:4]),
            "courses": _public(result["items"]["course"][:4]),
            "mentors": _public(result["items"]["mentor"][:4]),
            "resources": _public(result["items"]["resource"][:4]),
        },
        "learning_path": lp.serialize_path(db, path) if path else None,
        "methodology": {
            "embedding_label": result["meta"]["embedding_label"],
            "weights": result["weights"],
            "collaborative_density": result["meta"]["density"],
            "signal_users": result["meta"]["signal_users"],
            "note": ("Match score is a normalized ranking score, not a "
                     "success probability."),
        },
        "generated_at": result["generated_at"],
        "profile_version": profile.get("version"),
    }


@router.get("/recommendations/{kind}")
def recommendations(kind: str, subject: str | None = None,
                    expertise: str | None = None,
                    max_price: float | None = None,
                    min_experience: float | None = None,
                    min_rating: float | None = None,
                    availability: str | None = Query(default=None),
                    mode: str | None = None, level: str | None = None,
                    price: str | None = None, search: str | None = None,
                    user: User = Depends(student_only),
                    db: Session = Depends(get_db)):
    if kind not in PLURAL_TO_KIND:
        raise HTTPException(404, "Unknown recommendation kind")
    result = service.generate(db, user, trigger="auto")
    items = result["items"][PLURAL_TO_KIND[kind]]
    profile = result["profile"]

    def keep(item):
        meta, internal = item["meta"], item["_internal"]
        text = internal.get("text", "").lower()
        if subject and subject.lower() not in (
                (meta.get("subject") or "").lower()
                + " " + " ".join(meta.get("subjects") or []).lower()):
            return False
        if expertise and expertise.lower() not in text:
            return False
        item_price = meta.get("hourly_price_pkr") if item["kind"] == "teacher" \
            else meta.get("price_pkr")
        if max_price is not None and item_price is not None \
                and item_price > max_price:
            return False
        if min_experience is not None and \
                (meta.get("experience_years") or 0) < min_experience:
            return False
        if min_rating is not None and (meta.get("rating") or 0) < min_rating:
            return False
        if availability:
            slots = meta.get("availability") or []
            if availability == "available" and \
                    item["_components"]["availability"] < 0.5:
                return False
            if availability == "weekday" and not any(
                    (s.get("weekday") or 0) < 5 for s in slots):
                return False
            if availability == "weekend" and not any(
                    (s.get("weekday") or 0) >= 5 for s in slots):
                return False
            if availability == "evening" and not any(
                    str(s.get("end", "")) > "17:00" for s in slots):
                return False
        if mode and meta.get("mode") != mode:
            return False
        if level and level.upper() not in (
                (meta.get("level") or "").upper(),
                (meta.get("difficulty") or "").upper()):
            return False
        if price == "free" and item_price not in (0, None):
            return False
        if price == "paid" and not (item_price or 0) > 0:
            return False
        if search and search.lower() not in (
                item["title"].lower() + " " + (item["description"] or "").lower()
                + " " + text):
            return False
        return True

    filtered = [i for i in items if keep(i)]
    db.commit()
    return {"kind": kind, "items": _public(filtered),
            "cold_start": profile.get("cold_start", False),
            "missing": profile.get("missing") or []}


class RegenerateIn(BaseModel):
    alternatives: bool = False


@router.post("/regenerate")
def regenerate(body: RegenerateIn, user: User = Depends(student_only),
               db: Session = Depends(get_db)):
    """Rate limit: a manual regenerate within 2s of the last run is 429
    (alternatives requests are exempt, they are a different result set)."""
    if not body.alternatives:
        latest = db.scalar(select(RecommendationRun).where(
            RecommendationRun.user_id == user.id)
            .order_by(RecommendationRun.created_at.desc()))
        if latest:
            created = latest.created_at
            if created.tzinfo is None:
                created = created.replace(tzinfo=timezone.utc)
            if (datetime.now(timezone.utc) - created).total_seconds() < 2:
                raise HTTPException(
                    429, "Recommendations were just generated; wait a moment")
    result = service.generate(db, user, trigger="manual",
                              alternatives=body.alternatives)
    audit(db, user, "phase04.regenerate", "recommendation_run",
          result["run"].id, f"alternatives={body.alternatives}")
    db.commit()
    return {
        "recommendations": {
            "teachers": _public(result["items"]["teacher"][:12]),
            "courses": _public(result["items"]["course"][:12]),
            "mentors": _public(result["items"]["mentor"][:12]),
            "resources": _public(result["items"]["resource"][:12]),
        },
        "generated_at": result["generated_at"],
        "profile_version": result["profile"].get("version"),
        "alternatives": body.alternatives,
        "duration_ms": result.get("duration_ms"),
    }


@router.get("/detail/{kind}/{item_id}")
def detail(kind: str, item_id: str, user: User = Depends(student_only),
           db: Session = Depends(get_db)):
    if kind not in service.KINDS:
        raise HTTPException(404, "Unknown recommendation kind")
    profile, _ = refresh_profile(db, user)
    ranked, _meta = service.rank_all(db, user, profile,
                                     ignore_not_interested=True)
    for item in ranked:
        if item["kind"] == kind and item["item_id"] == item_id:
            db.commit()
            return hybrid.strip_internal(item)
    db.rollback()
    raise HTTPException(404, "Item not found or not eligible")


class FeedbackIn(BaseModel):
    kind: str
    item_id: str
    action: str


@router.post("/feedback")
def feedback(body: FeedbackIn, user: User = Depends(student_only),
             db: Session = Depends(get_db)):
    if body.kind not in service.KINDS or body.action not in FEEDBACK_ACTIONS:
        raise HTTPException(422, "Invalid kind or action")
    profile, _ = refresh_profile(db, user)
    ranked, _meta = service.rank_all(db, user, profile,
                                     ignore_budget_hard=True,
                                     ignore_not_interested=True)
    item = next((i for i in ranked if i["kind"] == body.kind
                 and i["item_id"] == body.item_id), None)
    if item is None:
        db.rollback()
        raise HTTPException(404, "Item not found or not eligible")
    if body.action == "SAVE":
        if not db.scalar(select(SavedRecommendation).where(
                SavedRecommendation.user_id == user.id,
                SavedRecommendation.kind == body.kind,
                SavedRecommendation.item_id == body.item_id)):
            db.add(SavedRecommendation(user_id=user.id, kind=body.kind,
                                       item_id=body.item_id,
                                       title_snapshot=item["title"][:300]))
    elif body.action == "UNSAVE":
        row = db.scalar(select(SavedRecommendation).where(
            SavedRecommendation.user_id == user.id,
            SavedRecommendation.kind == body.kind,
            SavedRecommendation.item_id == body.item_id))
        if row:
            db.delete(row)
    elif body.action == "CLEAR":
        # Clears feedback rows only; saved state has its own UNSAVE action.
        for row in db.scalars(select(RecommendationFeedback).where(
                RecommendationFeedback.user_id == user.id,
                RecommendationFeedback.kind == body.kind,
                RecommendationFeedback.item_id == body.item_id)):
            db.delete(row)
    else:
        if body.action in ("LIKE", "RELEVANT"):
            opposite = db.scalar(select(RecommendationFeedback).where(
                RecommendationFeedback.user_id == user.id,
                RecommendationFeedback.kind == body.kind,
                RecommendationFeedback.item_id == body.item_id,
                RecommendationFeedback.action == "DISLIKE"))
            if opposite:
                db.delete(opposite)
        if body.action == "DISLIKE":
            for act in ("LIKE", "RELEVANT"):
                row = db.scalar(select(RecommendationFeedback).where(
                    RecommendationFeedback.user_id == user.id,
                    RecommendationFeedback.kind == body.kind,
                    RecommendationFeedback.item_id == body.item_id,
                    RecommendationFeedback.action == act))
                if row:
                    db.delete(row)
        if not db.scalar(select(RecommendationFeedback).where(
                RecommendationFeedback.user_id == user.id,
                RecommendationFeedback.kind == body.kind,
                RecommendationFeedback.item_id == body.item_id,
                RecommendationFeedback.action == body.action)):
            db.add(RecommendationFeedback(user_id=user.id, kind=body.kind,
                                          item_id=body.item_id,
                                          action=body.action))
    audit(db, user, f"phase04.feedback.{body.action.lower()}",
          "recommendation", body.item_id, body.kind)
    db.flush()
    saved = db.scalar(select(SavedRecommendation).where(
        SavedRecommendation.user_id == user.id,
        SavedRecommendation.kind == body.kind,
        SavedRecommendation.item_id == body.item_id)) is not None
    actions = [row.action for row in db.scalars(
        select(RecommendationFeedback).where(
            RecommendationFeedback.user_id == user.id,
            RecommendationFeedback.kind == body.kind,
            RecommendationFeedback.item_id == body.item_id))]
    if saved:
        actions.append("SAVE")
    db.commit()
    return {"kind": body.kind, "item_id": body.item_id, "saved": saved,
            "actions": sorted(actions)}


@router.get("/saved")
def saved_items(user: User = Depends(student_only),
                db: Session = Depends(get_db)):
    profile, _ = refresh_profile(db, user)
    ranked, _meta = service.rank_all(db, user, profile,
                                     ignore_budget_hard=True,
                                     ignore_not_interested=True)
    by_key = {(i["kind"], i["item_id"]): i for i in ranked}
    rows = db.scalars(select(SavedRecommendation).where(
        SavedRecommendation.user_id == user.id)
        .order_by(SavedRecommendation.created_at.desc())).all()
    items = [hybrid.strip_internal(by_key[(r.kind, r.item_id)])
             for r in rows if (r.kind, r.item_id) in by_key]
    db.commit()
    return {"items": items}


@router.get("/profile")
def learning_profile(user: User = Depends(student_only),
                     db: Session = Depends(get_db)):
    profile, row = refresh_profile(db, user)
    db.commit()
    return {**profile, "version": row.version,
            "profile_hash": row.profile_hash}


@router.get("/learning-path")
def get_learning_path(user: User = Depends(student_only),
                      db: Session = Depends(get_db)):
    profile, _ = refresh_profile(db, user)
    path = lp.active_path(db, user)
    goals = profile.get("goals") or []
    db.commit()
    return {"path": lp.serialize_path(db, path) if path else None,
            "suggested_goal": goals[0] if goals else GOALS[0]}


class LearningPathIn(BaseModel):
    goal: str | None = None


@router.post("/learning-path/generate")
def generate_learning_path(body: LearningPathIn,
                           user: User = Depends(student_only),
                           db: Session = Depends(get_db)):
    profile, _ = refresh_profile(db, user)
    service.ensure_catalog(db)
    goal = body.goal or (profile.get("goals") or [GOALS[0]])[0]
    if goal not in GOALS:
        db.rollback()
        raise HTTPException(422, f"Goal must be one of: {', '.join(GOALS)}")
    path = lp.generate_path(db, user, profile, goal)
    audit(db, user, "phase04.learning_path.generate", "learning_path",
          path.id, goal)
    db.commit()
    return lp.serialize_path(db, path)


class MilestoneIn(BaseModel):
    status: str


@router.patch("/learning-path/milestones/{milestone_id}")
def patch_milestone(milestone_id: str, body: MilestoneIn,
                    user: User = Depends(student_only),
                    db: Session = Depends(get_db)):
    if body.status not in ("PENDING", "IN_PROGRESS", "COMPLETED", "SKIPPED"):
        raise HTTPException(422, "Invalid milestone status")
    milestone = db.scalar(select(LearningMilestone).join(
        LearningPath, LearningMilestone.path_id == LearningPath.id).where(
        LearningMilestone.id == milestone_id,
        LearningPath.user_id == user.id))
    if milestone is None:
        raise HTTPException(404, "Milestone not found")
    milestone.status = body.status
    if body.status != "SKIPPED":
        milestone.skip_reason = None
    db.flush()
    if body.status == "COMPLETED":
        # Phase 05 XP: 50 once ever per milestone, even if toggled.
        from app.modules.phase05.xp import on_milestone_completed
        on_milestone_completed(db, user.id, milestone.id, milestone.topic,
                               category=milestone.category)
    path = db.get(LearningPath, milestone.path_id)
    result = lp.serialize_path(db, path)
    db.commit()
    return result


@router.get("/learning-path/download")
def download_learning_path(user: User = Depends(student_only),
                           db: Session = Depends(get_db)):
    path = lp.active_path(db, user)
    if path is None:
        raise HTTPException(404, "No learning path yet")
    markdown = lp.path_markdown(db, path)
    return Response(content=markdown, media_type="text/markdown",
                    headers={"Content-Disposition":
                             "attachment; filename=skillbridge-learning-path.md"})


class ExpressInterestIn(BaseModel):
    topic: str = Field(min_length=3, max_length=200)
    message: str | None = Field(default=None, max_length=2000)


@router.post("/mentors/{mentor_id}/express-interest")
def express_interest(mentor_id: str, body: ExpressInterestIn,
                     user: User = Depends(student_only),
                     db: Session = Depends(get_db)):
    mentor = db.get(ResearcherProfile, mentor_id) or db.scalar(
        select(ResearcherProfile).where(
            ResearcherProfile.user_id == mentor_id))
    if mentor is None or mentor.verification_status != VerificationStatus.VERIFIED:
        raise HTTPException(404, "Mentor not found or not verified")
    owner = db.get(User, mentor.user_id)
    if owner is None or owner.status.value != "ACTIVE":
        raise HTTPException(404, "Mentor not found or not verified")
    existing = db.scalar(select(ResearcherMentorshipRequest).where(
        ResearcherMentorshipRequest.researcher_id == mentor.id,
        ResearcherMentorshipRequest.student_id == user.id,
        ResearcherMentorshipRequest.status == "PENDING"))
    if existing:
        return Response(content=_request_json(existing), status_code=200,
                        media_type="application/json")
    request = ResearcherMentorshipRequest(
        researcher_id=mentor.id, student_id=user.id, topic=body.topic,
        message=body.message, status="PENDING")
    db.add(request)
    db.flush()
    audit(db, user, "phase04.mentor.express_interest",
          "researcher_mentorship_request", request.id, mentor.id)
    db.commit()
    db.refresh(request)
    return Response(content=_request_json(request), status_code=201,
                    media_type="application/json")


def _request_json(request: ResearcherMentorshipRequest) -> str:
    import json
    return json.dumps({
        "id": request.id, "mentor_id": request.researcher_id,
        "topic": request.topic, "message": request.message,
        "status": request.status,
        "created_at": request.created_at.isoformat()
        if request.created_at else None})
