"""Baseline hybrid recommendations (transparent weighted scoring — NOT a
trained model; labelled "Baseline Recommendation" in the API).

Eligibility is hard-filtered before scoring: teachers must be VERIFIED with
an ACTIVE account; courses must be APPROVED listings from verified teachers
and not already enrolled. Every item carries a score breakdown + reasons.
Weights come from settings (AI_REC_WEIGHT_*) via RecommendationWeights.
A learned ranker can later implement the Ranker protocol behind the same
response shape.
"""
import json
from dataclasses import dataclass
from typing import Protocol, Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.models import (AccountStatus, ListingStatus, ServiceKind,
                           TeacherProfile, TeacherService, User,
                           VerificationStatus)
from app.db.models_phase2 import Enrollment, EnrollmentStatus, LearningGoal, RecommendationResult


@dataclass
class RecommendationWeights:
    subject: float = 3.0
    level: float = 2.0
    budget: float = 1.5
    language: float = 1.0
    rating: float = 2.0
    trial: float = 0.5
    experience: float = 1.0

    @classmethod
    def from_settings(cls, s: Settings | None = None):
        s = s or get_settings()
        clamp = lambda v: max(0.0, min(100.0, float(v)))  # noqa: E731
        return cls(subject=clamp(s.ai_rec_weight_subject),
                   level=clamp(s.ai_rec_weight_level),
                   budget=clamp(s.ai_rec_weight_budget),
                   language=clamp(s.ai_rec_weight_language),
                   rating=clamp(s.ai_rec_weight_rating),
                   trial=clamp(s.ai_rec_weight_trial),
                   experience=clamp(s.ai_rec_weight_experience))


class Ranker(Protocol):
    def rank_teachers(self, db: Session, student: User, limit: int) -> Sequence[dict]: ...
    def rank_courses(self, db: Session, student: User, limit: int) -> Sequence[dict]: ...


def _interests(student: User) -> list[str]:
    profile = student.student_profile
    if profile and profile.subjects_interests:
        try:
            return [str(x).lower() for x in json.loads(profile.subjects_interests)]
        except (ValueError, TypeError):
            return []
    return []


def recommend_teachers(db: Session, student: User, limit: int = 6,
                       subject: str | None = None, max_budget: int | None = None,
                       level: str | None = None,
                       weights: RecommendationWeights | None = None,
                       record: bool = True) -> list[dict]:
    w = weights or RecommendationWeights.from_settings()
    profile = student.student_profile
    interests = _interests(student)
    if subject:
        interests = list({*interests, subject.lower()})
    level = level or (profile.academic_level if profile else None)
    budget = max_budget if max_budget is not None else (
        profile.budget_max_pkr if profile else None)
    language = (profile.preferred_language or "").lower() if profile else ""

    teachers = db.scalars(select(TeacherProfile).where(
        TeacherProfile.verification_status == VerificationStatus.VERIFIED)).all()
    scored = []
    for t in teachers:
        if t.user.status != AccountStatus.ACTIVE:
            continue
        subjects = [ts.subject.name for ts in t.subjects]
        levels = [tl.level.code for tl in t.levels]
        if subject and subject.lower() not in [s.lower() for s in subjects]:
            continue
        if level and levels and level not in levels and subject is None and False:
            continue  # level is a soft signal, not a hard filter
        approved = [s for s in t.services if s.status == ListingStatus.APPROVED]
        if not approved:
            continue  # hard eligibility: must have a bookable approved listing
        prices = [s.price_pkr for s in approved]
        price_from = min(prices) if prices else None
        if max_budget is not None and (price_from is None or price_from > max_budget):
            continue
        breakdown, reasons = {}, []
        matched = [s for s in subjects if s.lower() in interests]
        breakdown["subject_match"] = round(w.subject * min(2, len(matched)), 2)
        if matched:
            reasons.append(f"Teaches your interest: {', '.join(matched)}")
        breakdown["level_match"] = w.level if (level and level in levels) else 0.0
        if breakdown["level_match"]:
            reasons.append(f"Teaches at your level ({level.replace('_', '/')})")
        breakdown["budget_fit"] = w.budget if (
            budget and price_from is not None and price_from <= budget) else 0.0
        if breakdown["budget_fit"]:
            reasons.append(f"Has sessions within your PKR {budget:,} budget")
        breakdown["language_match"] = w.language if (
            language and language in (t.languages or "").lower()) else 0.0
        if breakdown["language_match"]:
            reasons.append(f"Teaches in {profile.preferred_language}")
        breakdown["rating"] = round(
            w.rating * min(1.0, t.rating_avg / 5.0), 2) if t.rating_count else 0.0
        if t.rating_count:
            reasons.append(f"Rated {t.rating_avg:.1f} by {t.rating_count} students")
        breakdown["trial"] = w.trial if t.trial_available else 0.0
        if t.trial_available:
            reasons.append("Offers a free trial")
        breakdown["experience"] = round(
            w.experience * min(1.0, t.experience_years / 10.0), 2)
        if t.experience_years:
            reasons.append(f"{t.experience_years} years of experience")
        if not reasons:
            reasons.append("Verified teacher on SkillBridge")
        score = round(sum(breakdown.values()), 2)
        scored.append((score, t, breakdown, reasons, subjects, levels, price_from))
    scored.sort(key=lambda x: (-x[0], x[1].id))
    out = []
    for score, t, breakdown, reasons, subjects, levels, price_from in scored[:limit]:
        if record:
            db.add(RecommendationResult(
                student_id=student.id, kind="teacher", entity_id=t.id, score=score,
                reason="; ".join(reasons), method="baseline_hybrid"))
        out.append({
            "teacher_id": t.id, "name": t.user.full_name, "headline": t.headline,
            "score": score, "breakdown": breakdown, "reasons": reasons,
            "subjects": subjects, "levels": levels,
            "rating": round(t.rating_avg, 2), "rating_count": t.rating_count,
            "price_from_pkr": price_from, "is_verified": True,
            "trial_available": t.trial_available})
    return out


def recommend_courses(db: Session, student: User, limit: int = 6,
                      weights: RecommendationWeights | None = None,
                      record: bool = True) -> list[dict]:
    w = weights or RecommendationWeights.from_settings()
    profile = student.student_profile
    interests = set(_interests(student))
    goals = db.scalars(select(LearningGoal).where(
        LearningGoal.student_id == student.id)).all()
    goal_subjects = {g.subject_name.lower() for g in goals if g.subject_name}
    level = profile.academic_level if profile else None
    budget = profile.budget_max_pkr if profile else None
    enrolled = set(db.scalars(select(Enrollment.course_service_id).where(
        Enrollment.student_id == student.id,
        Enrollment.status.in_((EnrollmentStatus.ACTIVE, EnrollmentStatus.COMPLETED,
                               EnrollmentStatus.PENDING_PAYMENT)))).all())
    courses = db.scalars(select(TeacherService).where(
        TeacherService.kind == ServiceKind.COURSE,
        TeacherService.status == ListingStatus.APPROVED)).all()
    scored = []
    for course in courses:
        teacher = course.teacher
        if (course.id in enrolled or teacher is None
                or teacher.verification_status != VerificationStatus.VERIFIED
                or teacher.user.status != AccountStatus.ACTIVE):
            continue
        subject_name = course.subject.name if course.subject else None
        breakdown, reasons = {}, []
        subject_hit = bool(subject_name and subject_name.lower() in interests)
        goal_hit = bool(subject_name and subject_name.lower() in goal_subjects)
        breakdown["subject_match"] = w.subject if subject_hit else 0.0
        if subject_hit:
            reasons.append(f"Matches your interest in {subject_name}")
        breakdown["goal_match"] = w.subject if goal_hit else 0.0
        if goal_hit:
            reasons.append(f"Supports your {subject_name} learning goal")
        breakdown["level_match"] = w.level if (level and course.level_code == level) else 0.0
        if breakdown["level_match"]:
            reasons.append(f"Pitched at your level ({level.replace('_', '/')})")
        breakdown["budget_fit"] = w.budget if (budget and course.price_pkr <= budget) else 0.0
        if breakdown["budget_fit"]:
            reasons.append(f"Within your PKR {budget:,} budget")
        breakdown["rating"] = round(
            w.rating * min(1.0, teacher.rating_avg / 5.0), 2) if teacher.rating_count else 0.0
        if teacher.rating_count:
            reasons.append(f"Teacher rated {teacher.rating_avg:.1f} by {teacher.rating_count} students")
        if not reasons:
            reasons.append("Approved course from a verified teacher")
        score = round(sum(breakdown.values()), 2)
        scored.append((score, course, breakdown, reasons, subject_name))
    scored.sort(key=lambda x: (-x[0], x[1].id))
    out = []
    for score, course, breakdown, reasons, subject_name in scored[:limit]:
        if record:
            db.add(RecommendationResult(
                student_id=student.id, kind="course", entity_id=course.id, score=score,
                reason="; ".join(reasons), method="baseline_hybrid"))
        out.append({
            "course_id": course.id, "title": course.title, "score": score,
            "breakdown": breakdown, "reasons": reasons,
            "price_pkr": course.price_pkr, "level": course.level_code,
            "subject": subject_name,
            "teacher_name": course.teacher.user.full_name if course.teacher else None})
    return out


class BaselineHybridRanker:
    """Default Ranker implementation (transparent baseline, not ML)."""

    def rank_teachers(self, db, student, limit=6):
        return recommend_teachers(db, student, limit=limit)

    def rank_courses(self, db, student, limit=6):
        return recommend_courses(db, student, limit=limit)
