"""Badge auto-evaluation from real records, with locked-badge progress."""
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models_phase03 import SkillAttempt, SkillCategoryResult
from app.db.models_phase04 import LearningMilestone, LearningPath
from app.db.models_phase05 import ChallengeProgress
from app.db.models_phase2 import (AssessmentAttempt, AttemptStatus, Badge, Challenge,
                                  LearningGoal, MentorshipRequest, StudentBadge,
                                  XpEvent)
from app.modules.phase05.catalog import ensure_catalog
from app.modules.phase05.common import aware, ledger_total
from app.modules.phase05.notifications import notify_once
from app.modules.phase05.streaks import streak_info


def _count(db: Session, stmt) -> int:
    return int(db.scalar(stmt) or 0)


def badge_metrics(db: Session, student_id: str) -> dict[str, int]:
    xp_counts = dict(db.execute(
        select(XpEvent.action, func.count()).where(XpEvent.student_id == student_id)
        .group_by(XpEvent.action)).all())
    streak = streak_info(db, student_id)
    skill_attempts = db.scalars(select(SkillAttempt).where(
        SkillAttempt.user_id == student_id, SkillAttempt.status == "COMPLETED")).all()
    legacy = db.scalars(select(AssessmentAttempt).where(
        AssessmentAttempt.student_id == student_id,
        AssessmentAttempt.status == AttemptStatus.SUBMITTED)).all()
    scores = [a.score_percent or 0 for a in skill_attempts] + \
             [a.percent or 0 for a in legacy]
    quick = sum(1 for a in skill_attempts
                if (a.score_percent or 0) >= 80 and a.completed_at
                and aware(a.completed_at) - aware(a.started_at) <= timedelta(minutes=10))
    categories = {c for c in db.scalars(select(XpEvent.category).where(
        XpEvent.student_id == student_id, XpEvent.category.is_not(None))).all() if c}
    categories |= {c for c in db.scalars(
        select(SkillCategoryResult.category).join(
            SkillAttempt, SkillCategoryResult.attempt_id == SkillAttempt.id)
        .where(SkillAttempt.user_id == student_id)).all() if c}
    paths_done = 0
    for path in db.scalars(select(LearningPath).where(
            LearningPath.user_id == student_id)).all():
        milestones = db.scalars(select(LearningMilestone).where(
            LearningMilestone.path_id == path.id)).all()
        if milestones and all(m.status == "COMPLETED" for m in milestones):
            paths_done += 1
    weekly_done = _count(db, select(func.count()).select_from(ChallengeProgress)
                         .join(Challenge, ChallengeProgress.challenge_id == Challenge.id)
                         .where(ChallengeProgress.student_id == student_id,
                                ChallengeProgress.status == "COMPLETED",
                                Challenge.period_type == "WEEKLY"))
    return {
        "first_activity": sum(xp_counts.values()) + streak["total_active_days"],
        "active_days": streak["total_active_days"],
        "streak_days": max(streak["current_streak"], streak["longest_streak"]),
        "course_complete": xp_counts.get("course_complete", 0),
        "lesson_complete": xp_counts.get("lesson_complete", 0),
        "path_completed": paths_done,
        "categories_explored": len(categories),
        "perfect_assessments": sum(1 for s in scores if s >= 100),
        "assessments_completed": len(scores),
        "quick_high_assessment": quick,
        "high_assessments_90": sum(1 for s in scores if s >= 90),
        "high_assessment_80": sum(1 for s in scores if s >= 80),
        "weekly_challenges_completed": weekly_done,
        "goals_created": _count(db, select(func.count()).select_from(LearningGoal)
                                .where(LearningGoal.student_id == student_id)),
        "research_started": _count(db, select(func.count()).select_from(MentorshipRequest)
                                   .where(MentorshipRequest.student_id == student_id)),
        "total_xp": ledger_total(db, student_id),
        "community_contributions": 0,  # no community feature exists yet
    }


def grant_badge(db: Session, student_id: str, badge: Badge) -> bool:
    if db.scalar(select(StudentBadge).where(StudentBadge.student_id == student_id,
                                            StudentBadge.badge_id == badge.id)):
        return False
    try:
        with db.begin_nested():
            db.add(StudentBadge(student_id=student_id, badge_id=badge.id))
            db.flush()
    except IntegrityError:
        return False
    notify_once(db, student_id, "badge", f"badge:{badge.code}",
                f"Badge earned: {badge.name}", badge.description)
    return True


def evaluate_badges(db: Session, student_id: str) -> list[str]:
    ensure_catalog(db)
    metrics = badge_metrics(db, student_id)
    earned = {sb.badge_id for sb in db.scalars(select(StudentBadge).where(
        StudentBadge.student_id == student_id)).all()}
    newly = []
    for badge in db.scalars(select(Badge).where(Badge.is_active.is_(True))).all():
        if badge.id in earned or not badge.condition_type:
            continue
        if metrics.get(badge.condition_type, 0) >= max(1, badge.condition_threshold):
            if grant_badge(db, student_id, badge):
                newly.append(badge.code)
    return newly


def badges_out(db: Session, student_id: str) -> list[dict]:
    ensure_catalog(db)
    metrics = badge_metrics(db, student_id)
    earned = {sb.badge_id: sb for sb in db.scalars(select(StudentBadge).where(
        StudentBadge.student_id == student_id)).all()}
    out = []
    for badge in db.scalars(select(Badge).order_by(Badge.category, Badge.name)).all():
        progress = metrics.get(badge.condition_type or "", 0)
        out.append({
            "id": badge.id, "code": badge.code, "name": badge.name,
            "description": badge.description, "icon": badge.icon,
            "category": badge.category, "condition_type": badge.condition_type,
            "threshold": badge.condition_threshold, "is_active": badge.is_active,
            "earned": badge.id in earned,
            "awarded_at": earned[badge.id].awarded_at.isoformat() if badge.id in earned else None,
            "progress": min(progress, badge.condition_threshold),
            "progress_percent": round(100 * min(progress, badge.condition_threshold)
                                      / max(1, badge.condition_threshold), 1),
        })
    return out
