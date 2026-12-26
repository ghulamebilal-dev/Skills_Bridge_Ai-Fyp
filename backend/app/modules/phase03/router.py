"""Phase 03 student journey API: onboarding, adaptive skill assessment,
results, learning goals/preferences. Student-only; every record is scoped
to the authenticated student (cross-student access is 404, other roles 403).

Answer-key protection: question payloads before completion contain only
id/category/difficulty/prompt/options. correct_option_index and explanation
are serialized ONLY for the owner's completed attempt review.
"""
import json
from datetime import datetime, time, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.audit import audit, notify
from app.core.deps import require_roles
from app.db.models import AuditLog, Role, StudentProfile, User
from app.db.models_phase03 import (SkillAttempt, SkillCategoryResult,
                                   SkillQuestion, SkillResponse,
                                   StudentOnboarding, StudentPreferences)
from app.db.session import get_db
from app.modules.phase03 import engine

router = APIRouter(prefix="/phase03", tags=["phase03"])
student_only = require_roles(Role.STUDENT)

ACADEMIC_LEVELS = ("MATRIC", "INTERMEDIATE", "BS", "MPHIL_MS", "PHD")
TECHNICAL_SKILLS = ("Programming Languages", "Web Development",
                    "Database Management", "Data Structures and Algorithms",
                    "Artificial Intelligence", "Machine Learning",
                    "Computer Networks", "Cybersecurity")
SKILL_LEVELS = ("None", "Beginner", "Intermediate", "Advanced")
INTERESTS = ("Artificial Intelligence", "Machine Learning", "Web Development",
             "Mobile App Development", "Data Science", "Cybersecurity",
             "Cloud Computing", "Software Engineering", "Competitive Programming")
GOALS = ("Become an AI Engineer", "Become a Full-Stack Developer",
         "Become a Data Scientist", "Become a Cybersecurity Engineer",
         "Become a Software Engineer", "Improve programming skills",
         "Prepare for technical interviews", "Explore research opportunities")
BUDGETS = ("FREE", "LOW", "MEDIUM", "PREMIUM")
MODES = ("ONLINE", "PHYSICAL", "HYBRID")
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday",
            "Saturday", "Sunday")
RESEARCH_DOMAINS = ("Artificial Intelligence", "Machine Learning", "Data Science",
                    "Cybersecurity", "Computer Networks", "Software Engineering",
                    "Human-Computer Interaction", "Computer Vision",
                    "Natural Language Processing", "Other")


def _loads(raw, default):
    try:
        value = json.loads(raw) if raw else default
    except (ValueError, TypeError):
        return default
    return value if isinstance(value, type(default)) else default


def _iso(dt):
    return dt.isoformat() if dt else None


def _profile(db: Session, user: User) -> StudentProfile:
    profile = db.scalar(select(StudentProfile).where(StudentProfile.user_id == user.id))
    if profile is None:
        profile = StudentProfile(user_id=user.id)
        db.add(profile)
        db.flush()
    return profile


# --------------------------------------------------------------- onboarding --
def _onboarding(db: Session, user: User) -> StudentOnboarding:
    row = db.scalar(select(StudentOnboarding).where(StudentOnboarding.user_id == user.id))
    if row is None:
        row = StudentOnboarding(user_id=user.id)
        profile = _profile(db, user)
        row.academic_level = profile.academic_level
        row.institution = profile.institution
        interests = _loads(profile.subjects_interests, [])
        row.learning_interests = json.dumps([i for i in interests if i in INTERESTS])
        db.add(row)
        db.flush()
    return row


def onboarding_percent(row: StudentOnboarding) -> int:
    if row.status == "COMPLETED":
        return 100
    checks = [bool(row.academic_level), bool(row.institution),
              bool(row.degree_program), bool(row.current_semester),
              bool(_loads(row.technical_skills, {})),
              bool(_loads(row.learning_interests, []))]
    return round(100 * sum(checks) / len(checks))


def onboarding_out(row: StudentOnboarding) -> dict:
    return {
        "academic_level": row.academic_level, "institution": row.institution,
        "degree_program": row.degree_program,
        "current_semester": row.current_semester,
        "previous_background": row.previous_background,
        "relevant_experience": row.relevant_experience,
        "technical_skills": _loads(row.technical_skills, {}),
        "programming_languages": _loads(row.programming_languages, []),
        "learning_interests": _loads(row.learning_interests, []),
        "current_step": row.current_step, "status": row.status,
        "percent": onboarding_percent(row),
        "completed_at": _iso(row.completed_at),
        "options": {"academic_levels": list(ACADEMIC_LEVELS),
                    "technical_skills": list(TECHNICAL_SKILLS),
                    "skill_levels": list(SKILL_LEVELS),
                    "interests": list(INTERESTS)},
    }


class OnboardingIn(BaseModel):
    academic_level: str | None = None
    institution: str | None = Field(default=None, max_length=200)
    degree_program: str | None = Field(default=None, max_length=160)
    current_semester: str | None = Field(default=None, max_length=60)
    previous_background: str | None = Field(default=None, max_length=300)
    relevant_experience: str | None = Field(default=None, max_length=2000)
    technical_skills: dict[str, str] | None = None
    programming_languages: list[str] | None = None
    learning_interests: list[str] | None = None
    current_step: int | None = Field(default=None, ge=1, le=4)

    @field_validator("academic_level")
    @classmethod
    def _level(cls, v):
        if v is not None and v not in ACADEMIC_LEVELS:
            raise ValueError("Invalid academic level")
        return v

    @field_validator("technical_skills")
    @classmethod
    def _skills(cls, v):
        if v is None:
            return v
        for skill, level in v.items():
            if skill not in TECHNICAL_SKILLS:
                raise ValueError(f"Unknown technical skill: {skill}")
            if level not in SKILL_LEVELS:
                raise ValueError(f"Invalid experience level: {level}")
        return v

    @field_validator("learning_interests")
    @classmethod
    def _interests(cls, v):
        if v is not None and any(i not in INTERESTS for i in v):
            raise ValueError("Unknown learning interest")
        return v

    @field_validator("programming_languages")
    @classmethod
    def _languages(cls, v):
        if v is not None:
            v = [s.strip()[:60] for s in v if s and s.strip()][:20]
        return v


def _sync_profile_from_onboarding(db: Session, user: User, row: StudentOnboarding) -> None:
    profile = _profile(db, user)
    if row.academic_level:
        profile.academic_level = row.academic_level
    if row.institution:
        profile.institution = row.institution
    interests = _loads(row.learning_interests, [])
    if interests:
        profile.subjects_interests = json.dumps(interests)


@router.get("/onboarding")
def get_onboarding(db: Session = Depends(get_db), user: User = Depends(student_only)):
    row = _onboarding(db, user)
    db.commit()
    return onboarding_out(row)


@router.put("/onboarding")
def put_onboarding(payload: OnboardingIn, db: Session = Depends(get_db),
                   user: User = Depends(student_only)):
    row = _onboarding(db, user)
    data = payload.model_dump(exclude_unset=True)
    for field in ("academic_level", "institution", "degree_program",
                  "current_semester", "previous_background",
                  "relevant_experience", "current_step"):
        if field in data:
            setattr(row, field, data[field])
    if "technical_skills" in data and data["technical_skills"] is not None:
        row.technical_skills = json.dumps(data["technical_skills"])
    if "programming_languages" in data and data["programming_languages"] is not None:
        row.programming_languages = json.dumps(data["programming_languages"])
    if "learning_interests" in data and data["learning_interests"] is not None:
        row.learning_interests = json.dumps(data["learning_interests"])
    _sync_profile_from_onboarding(db, user, row)
    db.commit()
    return onboarding_out(row)


@router.post("/onboarding/complete")
def complete_onboarding(db: Session = Depends(get_db),
                        user: User = Depends(student_only)):
    row = _onboarding(db, user)
    missing = []
    if not row.academic_level:
        missing.append("academic level")
    if not row.institution:
        missing.append("institution")
    if not row.degree_program:
        missing.append("degree/program")
    if not row.current_semester:
        missing.append("current semester")
    if not _loads(row.technical_skills, {}):
        missing.append("technical background")
    if not _loads(row.learning_interests, []):
        missing.append("learning interests")
    if missing:
        raise HTTPException(422, "Onboarding incomplete: " + ", ".join(missing))
    first = row.status != "COMPLETED"
    row.status = "COMPLETED"
    row.current_step = 4
    row.completed_at = row.completed_at or datetime.now(timezone.utc)
    _sync_profile_from_onboarding(db, user, row)
    from app.modules.phase05.xp import on_onboarding_completed
    on_onboarding_completed(db, user.id)  # Phase 05 XP, once ever (idempotent)
    if first:
        audit(db, user, "phase03.onboarding_completed", "student_onboarding", row.id)
        notify(db, user.id, "onboarding", "Onboarding complete",
               "Your learning profile is ready. Next, take the adaptive "
               "skill assessment.", "/student/assessment")
    db.commit()
    return onboarding_out(row)


# -------------------------------------------------------------- preferences --
def _preferences(db: Session, user: User) -> StudentPreferences:
    row = db.scalar(select(StudentPreferences).where(StudentPreferences.user_id == user.id))
    if row is None:
        row = StudentPreferences(user_id=user.id)
        db.add(row)
        db.flush()
    return row


def preferences_percent(row: StudentPreferences) -> int:
    if row.status == "COMPLETED":
        return 100
    checks = [bool(_loads(row.goals, []) or row.custom_goal), bool(row.budget),
              bool(row.learning_mode),
              bool(_loads(row.available_days, []) and row.daily_minutes),
              row.research_mode is not None]
    return round(100 * sum(checks) / len(checks))


def preferences_out(row: StudentPreferences) -> dict:
    return {
        "goals": _loads(row.goals, []), "custom_goal": row.custom_goal,
        "budget": row.budget, "learning_mode": row.learning_mode,
        "available_days": _loads(row.available_days, []),
        "preferred_start": row.preferred_start, "preferred_end": row.preferred_end,
        "daily_minutes": row.daily_minutes, "weekly_hours": row.weekly_hours,
        "research_mode": row.research_mode,
        "research_domains": _loads(row.research_domains, []),
        "current_step": row.current_step, "status": row.status,
        "percent": preferences_percent(row),
        "completed_at": _iso(row.completed_at),
        "options": {"goals": list(GOALS), "budgets": list(BUDGETS),
                    "modes": list(MODES), "weekdays": list(WEEKDAYS),
                    "research_domains": list(RESEARCH_DOMAINS)},
    }


class PreferencesIn(BaseModel):
    goals: list[str] | None = None
    custom_goal: str | None = Field(default=None, max_length=300)
    budget: str | None = None
    learning_mode: str | None = None
    available_days: list[str] | None = None
    preferred_start: str | None = None
    preferred_end: str | None = None
    daily_minutes: int | None = Field(default=None, ge=15, le=720)
    weekly_hours: float | None = Field(default=None, ge=0.5, le=80)
    research_mode: bool | None = None
    research_domains: list[str] | None = Field(default=None, max_length=20)
    current_step: int | None = Field(default=None, ge=1, le=6)

    @field_validator("goals")
    @classmethod
    def _goals(cls, v):
        if v is not None and any(g not in GOALS for g in v):
            raise ValueError("Unknown learning goal")
        return v

    @field_validator("budget")
    @classmethod
    def _budget(cls, v):
        if v is not None and v not in BUDGETS:
            raise ValueError("Invalid budget preference")
        return v

    @field_validator("learning_mode")
    @classmethod
    def _mode(cls, v):
        if v is not None and v not in MODES:
            raise ValueError("Invalid learning mode")
        return v

    @field_validator("available_days")
    @classmethod
    def _days(cls, v):
        if v is not None and any(d not in WEEKDAYS for d in v):
            raise ValueError("Invalid weekday")
        return v

    @field_validator("preferred_start", "preferred_end")
    @classmethod
    def _clock(cls, v):
        if v is not None:
            try:
                time.fromisoformat(v)
            except ValueError:
                raise ValueError("Time must be HH:MM")
        return v


@router.get("/preferences")
def get_preferences(db: Session = Depends(get_db), user: User = Depends(student_only)):
    row = _preferences(db, user)
    db.commit()
    return preferences_out(row)


@router.put("/preferences")
def put_preferences(payload: PreferencesIn, db: Session = Depends(get_db),
                    user: User = Depends(student_only)):
    row = _preferences(db, user)
    data = payload.model_dump(exclude_unset=True)
    for field in ("custom_goal", "budget", "learning_mode", "preferred_start",
                  "preferred_end", "daily_minutes", "weekly_hours",
                  "research_mode", "current_step"):
        if field in data:
            setattr(row, field, data[field])
    for field in ("goals", "available_days", "research_domains"):
        if field in data and data[field] is not None:
            setattr(row, field, json.dumps(data[field]))
    if row.preferred_start and row.preferred_end and row.preferred_end <= row.preferred_start:
        raise HTTPException(422, "Preferred end time must be after start time")
    goals = _loads(row.goals, [])
    if goals or row.custom_goal:
        _profile(db, user).goals = "; ".join(goals + ([row.custom_goal] if row.custom_goal else []))
    db.commit()
    return preferences_out(row)


@router.post("/preferences/complete")
def complete_preferences(db: Session = Depends(get_db),
                         user: User = Depends(student_only)):
    row = _preferences(db, user)
    missing = []
    if not _loads(row.goals, []) and not row.custom_goal:
        missing.append("learning goals")
    if not row.budget:
        missing.append("budget")
    if not row.learning_mode:
        missing.append("learning mode")
    if not _loads(row.available_days, []) or not row.daily_minutes or not row.weekly_hours:
        missing.append("availability")
    if row.research_mode is None:
        missing.append("research preference")
    if row.research_mode and not _loads(row.research_domains, []):
        missing.append("research domains")
    if missing:
        raise HTTPException(422, "Preferences incomplete: " + ", ".join(missing))
    first = row.status != "COMPLETED"
    row.status = "COMPLETED"
    row.current_step = 6
    row.completed_at = row.completed_at or datetime.now(timezone.utc)
    from app.modules.phase05.xp import on_preferences_completed
    on_preferences_completed(db, user.id)  # Phase 05 XP, once ever (idempotent)
    if first:
        audit(db, user, "phase03.preferences_completed", "student_preferences", row.id)
        notify(db, user.id, "preferences", "Learning preferences saved",
               "Your goals and preferences are saved to your profile.", "/student")
    db.commit()
    return preferences_out(row)


# --------------------------------------------------------------- assessment --
def _question_out(q: SkillQuestion) -> dict:
    """Pre-completion payload: NO correct answer, NO explanation."""
    return {"id": q.id, "category": q.category, "difficulty": q.difficulty,
            "prompt": q.prompt, "options": _loads(q.options_json, [])}


def _responses(db: Session, attempt: SkillAttempt) -> list[SkillResponse]:
    return list(db.scalars(select(SkillResponse)
                           .where(SkillResponse.attempt_id == attempt.id)
                           .order_by(SkillResponse.sequence)).all())


def _ready(attempt: SkillAttempt, answered: int) -> bool:
    return engine.should_stop(answered, attempt.standard_error)


def attempt_out(db: Session, attempt: SkillAttempt) -> dict:
    rows = _responses(db, attempt)
    current = db.get(SkillQuestion, attempt.current_question_id) \
        if attempt.current_question_id else None
    started = attempt.started_at
    if started.tzinfo is None:
        started = started.replace(tzinfo=timezone.utc)
    end = attempt.completed_at or datetime.now(timezone.utc)
    if end.tzinfo is None:
        end = end.replace(tzinfo=timezone.utc)
    return {
        "id": attempt.id, "status": attempt.status,
        "answered": len(rows), "min_questions": engine.MIN_ITEMS,
        "max_questions": engine.MAX_ITEMS,
        "question_number": min(len(rows) + 1, engine.MAX_ITEMS),
        "progress_percent": round(100 * len(rows) / engine.MAX_ITEMS),
        "theta": attempt.theta, "standard_error": attempt.standard_error,
        "provisional": True,
        "elapsed_seconds": max(0, int((end - started).total_seconds())),
        "started_at": _iso(attempt.started_at),
        "completed_at": _iso(attempt.completed_at),
        "ready_to_submit": attempt.status == "IN_PROGRESS" and _ready(attempt, len(rows)),
        "current_question": _question_out(current) if current and attempt.status == "IN_PROGRESS" else None,
        # Read-only review of answered items (no keys before completion).
        "answered_items": [{
            "sequence": r.sequence, "category": r.category,
            "prompt": r.question.prompt if r.question else "",
            "options": _loads(r.question.options_json, []) if r.question else [],
            "selected_option_index": r.selected_option_index,
        } for r in rows],
    }


def _in_progress(db: Session, user: User) -> SkillAttempt | None:
    return db.scalar(select(SkillAttempt).where(
        SkillAttempt.user_id == user.id, SkillAttempt.status == "IN_PROGRESS")
        .order_by(SkillAttempt.started_at.desc()))


def _pick_next(db: Session, attempt: SkillAttempt) -> SkillQuestion | None:
    rows = _responses(db, attempt)
    used = {r.question_id for r in rows}
    candidates = [q for q in db.scalars(select(SkillQuestion).where(
        SkillQuestion.is_active.is_(True))).all() if q.id not in used]
    return engine.select_next(attempt.theta, candidates,
                              [r.category for r in rows])


@router.get("/assessment/bank-info")
def bank_info(db: Session = Depends(get_db), user: User = Depends(student_only)):
    engine.seed_bank(db)
    rows = db.execute(select(SkillQuestion.category, SkillQuestion.difficulty,
                             func.count()).where(SkillQuestion.is_active.is_(True))
                      .group_by(SkillQuestion.category, SkillQuestion.difficulty)).all()
    counts: dict[str, dict[str, int]] = {}
    for category, difficulty, n in rows:
        counts.setdefault(category, {})[difficulty] = n
    return {"categories": counts, "total": sum(sum(v.values()) for v in counts.values()),
            "min_questions": engine.MIN_ITEMS, "max_questions": engine.MAX_ITEMS,
            "provisional": True}


@router.post("/assessment/start")
def start_assessment(db: Session = Depends(get_db), user: User = Depends(student_only)):
    engine.seed_bank(db)
    existing = _in_progress(db, user)
    if existing is not None:
        return attempt_out(db, existing)  # resume interrupted attempt
    today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    started_today = db.scalar(select(func.count()).select_from(SkillAttempt).where(
        SkillAttempt.user_id == user.id, SkillAttempt.started_at >= today)) or 0
    if started_today >= 10:
        raise HTTPException(429, "Daily assessment attempt limit reached; try again tomorrow")
    onboarding = _onboarding(db, user)
    prior = engine.prior_from_technical(_loads(onboarding.technical_skills, {}))
    attempt = SkillAttempt(user_id=user.id, prior_theta=prior, theta=prior,
                           standard_error=1.0)
    db.add(attempt)
    db.flush()
    first = _pick_next(db, attempt)
    if first is None:
        raise HTTPException(503, "Question bank is empty")
    attempt.current_question_id = first.id
    audit(db, user, "phase03.assessment_started", "skill_attempt", attempt.id)
    db.commit()
    return attempt_out(db, attempt)


@router.get("/assessment/current")
def current_assessment(db: Session = Depends(get_db), user: User = Depends(student_only)):
    attempt = _in_progress(db, user)
    if attempt is None:
        return {"attempt": None}
    return {"attempt": attempt_out(db, attempt)}


class AnswerIn(BaseModel):
    question_id: str
    selected_option_index: int = Field(ge=0, le=3)


@router.post("/assessment/answer")
def answer_question(payload: AnswerIn, db: Session = Depends(get_db),
                    user: User = Depends(student_only)):
    attempt = _in_progress(db, user)
    if attempt is None:
        raise HTTPException(404, "No assessment in progress")
    if attempt.current_question_id != payload.question_id:
        raise HTTPException(409, "This is not the current question; answers "
                                 "that drove adaptation cannot be changed")
    question = db.get(SkillQuestion, payload.question_id)
    if question is None:
        raise HTTPException(404, "Question not found")
    options = _loads(question.options_json, [])
    if payload.selected_option_index >= len(options):
        raise HTTPException(422, "Selected option is out of range")
    rows = _responses(db, attempt)
    if any(r.question_id == question.id for r in rows):
        raise HTTPException(409, "Question already answered")
    is_correct = payload.selected_option_index == question.correct_option_index
    history = [(r.is_correct, r.question.irt_b, r.question.irt_a) for r in rows]
    history.append((is_correct, question.irt_b, question.irt_a))
    theta, se = engine.estimate_theta(history, prior_mean=attempt.prior_theta)
    db.add(SkillResponse(attempt_id=attempt.id, question_id=question.id,
                         sequence=len(rows) + 1, category=question.category,
                         selected_option_index=payload.selected_option_index,
                         is_correct=is_correct, theta_after=theta, se_after=se))
    attempt.theta, attempt.standard_error = theta, se
    db.flush()
    if engine.should_stop(len(rows) + 1, se):
        attempt.current_question_id = None
    else:
        nxt = _pick_next(db, attempt)
        attempt.current_question_id = nxt.id if nxt else None
    db.commit()
    return attempt_out(db, attempt)


def result_out(db: Session, attempt: SkillAttempt, review: bool = False) -> dict:
    rows = _responses(db, attempt)
    categories = [{
        "category": c.category, "asked": c.asked, "correct": c.correct,
        "percent": c.percent, "category_theta": c.category_theta,
        "classification": c.classification, "low_n": c.asked < 3,
    } for c in attempt.category_results]
    categories.sort(key=lambda c: engine.CATEGORIES.index(c["category"])
                    if c["category"] in engine.CATEGORIES else 99)
    out = {
        "attempt_id": attempt.id, "status": attempt.status,
        "score_percent": attempt.score_percent,
        "skill_level": attempt.skill_level,
        "theta": attempt.theta, "standard_error": attempt.standard_error,
        "provisional": True,
        "total_questions": attempt.total_questions,
        "correct": attempt.correct_count,
        "incorrect": (attempt.total_questions or 0) - (attempt.correct_count or 0),
        "categories": categories,
        "strong": [c["category"] for c in categories if c["classification"] == "STRONG"],
        "intermediate": [c["category"] for c in categories if c["classification"] == "INTERMEDIATE"],
        "weak": [c["category"] for c in categories if c["classification"] == "WEAK"],
        "started_at": _iso(attempt.started_at),
        "completed_at": _iso(attempt.completed_at),
        "level_explanation": (
            "Provisional estimate from a 2PL IRT model: Beginner theta < -1.0, "
            "Elementary -1.0 to -0.2, Intermediate -0.2 to 0.8, Advanced above "
            "0.8. Item parameters are assigned by difficulty band and are not "
            "yet calibrated on real response data."),
    }
    if review:
        out["review"] = [{
            "sequence": r.sequence, "category": r.category,
            "difficulty": r.question.difficulty if r.question else None,
            "prompt": r.question.prompt if r.question else "",
            "options": _loads(r.question.options_json, []) if r.question else [],
            "selected_option_index": r.selected_option_index,
            "correct_option_index": r.question.correct_option_index if r.question else None,
            "is_correct": r.is_correct,
            "explanation": r.question.explanation if r.question else "",
        } for r in rows]
    return out


@router.post("/assessment/submit")
def submit_assessment(db: Session = Depends(get_db), user: User = Depends(student_only)):
    attempt = _in_progress(db, user)
    if attempt is None:
        # Idempotent duplicate submit: return the latest completed result.
        latest = db.scalar(select(SkillAttempt).where(
            SkillAttempt.user_id == user.id, SkillAttempt.status == "COMPLETED")
            .order_by(SkillAttempt.completed_at.desc()))
        if latest is not None:
            return result_out(db, latest)
        raise HTTPException(404, "No assessment to submit")
    rows = _responses(db, attempt)
    if not _ready(attempt, len(rows)):
        raise HTTPException(409, "Assessment is not complete yet; answer the "
                                 "current question to continue")
    results = engine.build_results([{
        "category": r.category, "is_correct": r.is_correct,
        "b": r.question.irt_b, "a": r.question.irt_a} for r in rows])
    attempt.status = "COMPLETED"
    attempt.completed_at = datetime.now(timezone.utc)
    attempt.current_question_id = None
    attempt.total_questions = results["total"]
    attempt.correct_count = results["correct"]
    attempt.score_percent = results["score_percent"]
    attempt.skill_level = engine.skill_level(attempt.theta)
    for c in results["categories"]:
        db.add(SkillCategoryResult(
            attempt_id=attempt.id, category=c["category"], asked=c["asked"],
            correct=c["correct"], percent=c["percent"],
            category_theta=c["category_theta"],
            classification=c["classification"]))
    # Phase 05 XP: 30 complete + 40 at >=80%, once per attempt, max 3
    # assessment awards per local day. Tagged with the weakest category.
    from app.modules.phase05.xp import on_assessment_completed
    weakest = min(results["categories"], key=lambda c: c["percent"], default=None)
    on_assessment_completed(db, user.id, attempt.id, results["score_percent"],
                            category=weakest["category"] if weakest else None)
    audit(db, user, "phase03.assessment_completed", "skill_attempt", attempt.id,
          detail=f"score={results['score_percent']}% level={attempt.skill_level}")
    notify(db, user.id, "assessment", "Assessment results ready",
           f"You scored {results['score_percent']}% "
           f"({attempt.skill_level}, provisional estimate).",
           "/student/assessment/results")
    db.commit()
    db.refresh(attempt)
    return result_out(db, attempt)


@router.get("/assessment/attempts")
def list_attempts(db: Session = Depends(get_db), user: User = Depends(student_only)):
    rows = db.scalars(select(SkillAttempt).where(SkillAttempt.user_id == user.id)
                      .order_by(SkillAttempt.started_at.desc())).all()
    return {"items": [{
        "id": a.id, "status": a.status, "score_percent": a.score_percent,
        "skill_level": a.skill_level, "total_questions": a.total_questions,
        "started_at": _iso(a.started_at), "completed_at": _iso(a.completed_at),
    } for a in rows]}


@router.get("/assessment/attempts/{attempt_id}")
def get_attempt(attempt_id: str, db: Session = Depends(get_db),
                user: User = Depends(student_only)):
    attempt = db.get(SkillAttempt, attempt_id)
    if attempt is None or attempt.user_id != user.id:
        raise HTTPException(404, "Attempt not found")
    if attempt.status == "COMPLETED":
        return result_out(db, attempt, review=True)
    return attempt_out(db, attempt)


@router.get("/assessment/results")
def latest_results(db: Session = Depends(get_db), user: User = Depends(student_only)):
    latest = db.scalar(select(SkillAttempt).where(
        SkillAttempt.user_id == user.id, SkillAttempt.status == "COMPLETED")
        .order_by(SkillAttempt.completed_at.desc()))
    if latest is None:
        return {"result": None}
    return {"result": result_out(db, latest, review=True)}


# ------------------------------------------------------------------ journey --
@router.get("/journey")
def journey(db: Session = Depends(get_db), user: User = Depends(student_only)):
    onboarding = _onboarding(db, user)
    preferences = _preferences(db, user)
    in_progress = _in_progress(db, user)
    latest = db.scalar(select(SkillAttempt).where(
        SkillAttempt.user_id == user.id, SkillAttempt.status == "COMPLETED")
        .order_by(SkillAttempt.completed_at.desc()))
    activity = db.scalars(select(AuditLog).where(
        AuditLog.actor_id == user.id,
        AuditLog.action.like("phase03.%"))
        .order_by(AuditLog.created_at.desc()).limit(8)).all()
    titles = {"phase03.onboarding_completed": "Onboarding completed",
              "phase03.assessment_started": "Adaptive assessment started",
              "phase03.assessment_completed": "Assessment completed",
              "phase03.preferences_completed": "Learning preferences saved"}
    db.commit()
    return {
        "onboarding": {"status": onboarding.status,
                       "percent": onboarding_percent(onboarding),
                       "current_step": onboarding.current_step},
        "preferences": {"status": preferences.status,
                        "percent": preferences_percent(preferences),
                        "goals": _loads(preferences.goals, []),
                        "custom_goal": preferences.custom_goal,
                        "learning_mode": preferences.learning_mode,
                        "budget": preferences.budget,
                        "available_days": _loads(preferences.available_days, []),
                        "daily_minutes": preferences.daily_minutes,
                        "weekly_hours": preferences.weekly_hours},
        "assessment": {
            "status": "IN_PROGRESS" if in_progress else
                      ("COMPLETED" if latest else "NOT_STARTED"),
            "in_progress_answered": len(_responses(db, in_progress)) if in_progress else 0,
            "latest": result_out(db, latest) if latest else None,
        },
        "recent_activity": [{
            "title": titles.get(a.action, a.action), "detail": a.detail,
            "created_at": _iso(a.created_at)} for a in activity],
    }
