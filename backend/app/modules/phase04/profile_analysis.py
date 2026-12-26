"""Structured student learning profile built from Phase 03 state.

Sources: StudentOnboarding, StudentPreferences, StudentProfile, latest
COMPLETED SkillAttempt + its SkillCategoryResult rows. The snapshot is
persisted in StudentLearningProfile and refreshed by hash-check on every
Phase 04 read/generate, so a new assessment or preference change is
picked up automatically (version increments only when the hash changes).
No Phase 03 router hook is needed; that is deliberate and documented here.
"""
import hashlib
import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import StudentProfile, User
from app.db.models_phase03 import (SkillAttempt, StudentOnboarding,
                                   StudentPreferences)
from app.db.models_phase04 import StudentLearningProfile

GOALS = ("Become an AI Engineer", "Become a Full-Stack Developer",
         "Become a Data Scientist", "Become a Cybersecurity Engineer",
         "Become a Software Engineer", "Improve programming skills",
         "Prepare for technical interviews",
         "Explore research opportunities")


def _loads(raw, default):
    try:
        value = json.loads(raw) if raw else default
    except (ValueError, TypeError):
        return default
    return value if isinstance(value, type(default)) else default


def build_profile(db: Session, user: User) -> dict:
    onboarding = db.scalar(select(StudentOnboarding).where(
        StudentOnboarding.user_id == user.id))
    prefs = db.scalar(select(StudentPreferences).where(
        StudentPreferences.user_id == user.id))
    student = db.scalar(select(StudentProfile).where(
        StudentProfile.user_id == user.id))
    attempt = db.scalar(select(SkillAttempt).where(
        SkillAttempt.user_id == user.id, SkillAttempt.status == "COMPLETED")
        .order_by(SkillAttempt.completed_at.desc(), SkillAttempt.created_at.desc()))

    interests = _loads(onboarding.learning_interests, []) if onboarding else []
    if not interests and student:
        interests = _loads(student.subjects_interests, [])
    technical = _loads(onboarding.technical_skills, {}) if onboarding else {}
    languages = _loads(onboarding.programming_languages, []) if onboarding else []
    goals = _loads(prefs.goals, []) if prefs else []
    categories = []
    if attempt:
        categories = [{"category": r.category, "percent": r.percent,
                       "classification": r.classification}
                      for r in attempt.category_results]
    weak = [c["category"] for c in categories if c["classification"] == "WEAK"]
    strong = [c["category"] for c in categories if c["classification"] == "STRONG"]
    intermediate = [c["category"] for c in categories
                    if c["classification"] == "INTERMEDIATE"]

    profile = {
        "user_id": user.id,
        "academic_level": (onboarding.academic_level if onboarding else None)
                          or (student.academic_level if student else None),
        "institution": (onboarding.institution if onboarding else None)
                       or (student.institution if student else None),
        "degree_program": onboarding.degree_program if onboarding else None,
        "interests": interests,
        "technical_skills": technical,
        "programming_languages": languages,
        "goals": goals,
        "custom_goal": prefs.custom_goal if prefs else None,
        "budget": prefs.budget if prefs else None,
        "learning_mode": prefs.learning_mode if prefs else None,
        "available_days": _loads(prefs.available_days, []) if prefs else [],
        "preferred_start": prefs.preferred_start if prefs else None,
        "preferred_end": prefs.preferred_end if prefs else None,
        "daily_minutes": prefs.daily_minutes if prefs else None,
        "weekly_hours": prefs.weekly_hours if prefs else None,
        "research_mode": bool(prefs.research_mode) if prefs else False,
        "research_domains": _loads(prefs.research_domains, []) if prefs else [],
        "skill_level": attempt.skill_level if attempt else None,
        "latest_score": attempt.score_percent if attempt else None,
        "theta": attempt.theta if attempt else None,
        "categories": categories,
        "weak_areas": weak,
        "strong_areas": strong,
        "intermediate_areas": intermediate,
        "has_assessment": attempt is not None,
        "onboarding_completed": bool(onboarding and onboarding.status == "COMPLETED"),
        "preferences_completed": bool(prefs and prefs.status == "COMPLETED"),
    }
    checks = [
        ("academic level", bool(profile["academic_level"])),
        ("learning interests", bool(interests)),
        ("technical skills", bool(technical)),
        ("learning goals", bool(goals or profile["custom_goal"])),
        ("budget preference", bool(profile["budget"])),
        ("learning mode", bool(profile["learning_mode"])),
        ("weekly availability", bool(profile["available_days"])),
        ("weekly study hours", bool(profile["weekly_hours"])),
        ("skill assessment", attempt is not None),
    ]
    profile["completeness"] = round(100 * sum(ok for _, ok in checks) / len(checks))
    profile["missing"] = [label for label, ok in checks if not ok]
    # Cold start: no assessment signal and a mostly-empty profile. Ranking
    # still works (content/rules on whatever exists + popularity-free
    # neutral components), it is just less personal.
    profile["cold_start"] = attempt is None and profile["completeness"] < 50
    profile["profile_text"] = profile_text(profile)
    return profile


def profile_text(profile: dict) -> str:
    parts = []
    parts += profile.get("interests") or []
    parts += profile.get("goals") or []
    if profile.get("custom_goal"):
        parts.append(profile["custom_goal"])
    parts += profile.get("research_domains") or []
    parts += profile.get("programming_languages") or []
    for skill, level in (profile.get("technical_skills") or {}).items():
        if level and level != "None":
            parts.append(skill)
    # Weak areas are learning needs, so they belong in the query text.
    parts += profile.get("weak_areas") or []
    if profile.get("degree_program"):
        parts.append(profile["degree_program"])
    if profile.get("research_mode"):
        parts.append("research mentorship thesis")
    return " ".join(str(p) for p in parts if p)


def profile_hash(profile: dict) -> str:
    canonical = {k: v for k, v in profile.items()
                 if k not in ("completeness", "missing", "cold_start",
                              "profile_text")}
    raw = json.dumps(canonical, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def refresh_profile(db: Session, user: User) -> tuple[dict, StudentLearningProfile]:
    """Build + persist snapshot; version bumps only on hash change."""
    profile = build_profile(db, user)
    digest = profile_hash(profile)
    row = db.scalar(select(StudentLearningProfile).where(
        StudentLearningProfile.user_id == user.id))
    if row is None:
        row = StudentLearningProfile(user_id=user.id, version=1,
                                     profile_hash=digest,
                                     data_json=json.dumps(profile),
                                     completeness=profile["completeness"])
        db.add(row)
    elif row.profile_hash != digest:
        row.version += 1
        row.profile_hash = digest
        row.data_json = json.dumps(profile)
        row.completeness = profile["completeness"]
    else:
        row.data_json = json.dumps(profile)
        row.completeness = profile["completeness"]
    db.flush()
    profile["version"] = row.version
    profile["profile_hash"] = digest
    return profile, row
