"""Challenges: daily/weekly templates auto-instantiated per student in
their timezone, progress computed from real records inside the window.

Metric notes:
- learning_activities: lesson/assessment activity events + milestone and
  course completions + valid study sessions in the window.
- xp_earned excludes challenge_reward XP (a challenge cannot complete
  itself).
- weak_review: a completed remediation/review milestone, or a completed
  assessment that covered a category classified WEAK.
- weak_improvement: latest in-window category percent above the previous
  attempt's percent for a category that was weak (<40% / WEAK).
Legacy ONE_OFF challenges keep the legacy completion + XP idempotency key
(``challenge:{id}:{student}``) so Phase 2 and Phase 05 can never double-pay.
"""
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models_phase03 import SkillAttempt, SkillCategoryResult, SkillResponse
from app.db.models_phase04 import LearningMilestone
from app.db.models_phase05 import ChallengeProgress, DailyActivity, StudySession
from app.db.models_phase2 import (AssessmentAttempt, AssessmentResponse, AttemptStatus,
                                  Challenge, ChallengeCompletion,
                                  LearningActivityEvent, XpEvent)
from app.modules.phase05.catalog import ensure_catalog
from app.modules.phase05.common import aware, get_settings_row, tz_of
from app.modules.phase05.notifications import notify_once
from app.modules.phase05.streaks import MEANINGFUL_EVENTS


def period_window(db: Session, student_id: str, challenge: Challenge,
                  now: datetime | None = None):
    """(period_key, utc_start, utc_end) for the current period, or None if
    a dated ONE_OFF challenge is not currently running."""
    now = now or datetime.now(timezone.utc)
    tz = tz_of(get_settings_row(db, student_id).timezone)
    local = now.astimezone(tz)
    if challenge.period_type == "DAILY":
        start = local.replace(hour=0, minute=0, second=0, microsecond=0)
        return local.date().isoformat(), start.astimezone(timezone.utc), \
            (start + timedelta(days=1)).astimezone(timezone.utc)
    if challenge.period_type == "WEEKLY":
        monday = (local - timedelta(days=local.weekday())).replace(
            hour=0, minute=0, second=0, microsecond=0)
        iso = local.isocalendar()
        return f"{iso[0]}-W{iso[1]:02d}", monday.astimezone(timezone.utc), \
            (monday + timedelta(days=7)).astimezone(timezone.utc)
    start, end = aware(challenge.starts_at), aware(challenge.ends_at)
    if start and now < start:
        return None
    if end and now >= end:
        return None
    return "once", start or datetime(2000, 1, 1, tzinfo=timezone.utc), \
        end or datetime(2100, 1, 1, tzinfo=timezone.utc)


def _count(db: Session, stmt) -> int:
    return int(db.scalar(stmt) or 0)


def metric_progress(db: Session, student_id: str, metric: str,
                    start: datetime, end: datetime) -> int:
    if metric == "learning_activities":
        events = _count(db, select(func.count()).select_from(LearningActivityEvent).where(
            LearningActivityEvent.student_id == student_id,
            LearningActivityEvent.event_type.in_(MEANINGFUL_EVENTS),
            LearningActivityEvent.created_at >= start, LearningActivityEvent.created_at < end))
        xp = _count(db, select(func.count()).select_from(XpEvent).where(
            XpEvent.student_id == student_id,
            XpEvent.action.in_(("milestone_complete", "course_complete")),
            XpEvent.created_at >= start, XpEvent.created_at < end))
        skill = _count(db, select(func.count()).select_from(SkillAttempt).where(
            SkillAttempt.user_id == student_id, SkillAttempt.status == "COMPLETED",
            SkillAttempt.completed_at >= start, SkillAttempt.completed_at < end))
        return events + xp + skill + metric_progress(db, student_id, "sessions", start, end)
    if metric == "assessment_questions":
        return (_count(db, select(func.count()).select_from(SkillResponse)
                       .join(SkillAttempt, SkillResponse.attempt_id == SkillAttempt.id)
                       .where(SkillAttempt.user_id == student_id,
                              SkillResponse.answered_at >= start,
                              SkillResponse.answered_at < end))
                + _count(db, select(func.count()).select_from(AssessmentResponse).where(
                    AssessmentResponse.student_id == student_id,
                    AssessmentResponse.created_at >= start,
                    AssessmentResponse.created_at < end)))
    if metric == "study_minutes":
        tz = tz_of(get_settings_row(db, student_id).timezone)
        first, last = start.astimezone(tz).date(), (end - timedelta(seconds=1)).astimezone(tz).date()
        return int(db.scalar(select(func.coalesce(func.sum(DailyActivity.minutes), 0)).where(
            DailyActivity.student_id == student_id,
            DailyActivity.local_date >= first, DailyActivity.local_date <= last)) or 0)
    if metric == "milestones":
        return _count(db, select(func.count()).select_from(XpEvent).where(
            XpEvent.student_id == student_id, XpEvent.action == "milestone_complete",
            XpEvent.created_at >= start, XpEvent.created_at < end))
    if metric == "sessions":
        return _count(db, select(func.count()).select_from(StudySession).where(
            StudySession.student_id == student_id, StudySession.is_valid.is_(True),
            StudySession.ended_at >= start, StudySession.ended_at < end))
    if metric == "xp_earned":
        return int(db.scalar(select(func.coalesce(func.sum(XpEvent.points), 0)).where(
            XpEvent.student_id == student_id, XpEvent.action != "challenge_reward",
            XpEvent.created_at >= start, XpEvent.created_at < end)) or 0)
    if metric == "assessments":
        return (_count(db, select(func.count()).select_from(SkillAttempt).where(
                    SkillAttempt.user_id == student_id, SkillAttempt.status == "COMPLETED",
                    SkillAttempt.completed_at >= start, SkillAttempt.completed_at < end))
                + _count(db, select(func.count()).select_from(AssessmentAttempt).where(
                    AssessmentAttempt.student_id == student_id,
                    AssessmentAttempt.status == AttemptStatus.SUBMITTED,
                    AssessmentAttempt.submitted_at >= start,
                    AssessmentAttempt.submitted_at < end)))
    if metric == "weak_review":
        milestone_ids = [e.source_id for e in db.scalars(select(XpEvent).where(
            XpEvent.student_id == student_id, XpEvent.action == "milestone_complete",
            XpEvent.created_at >= start, XpEvent.created_at < end)).all() if e.source_id]
        review = 0
        for mid in milestone_ids:
            m = db.get(LearningMilestone, mid)
            text = f"{m.topic} {m.category}".lower() if m else ""
            if any(word in text for word in ("weak", "remediat", "review", "revise")):
                review += 1
        weak_attempts = _count(db, select(func.count(func.distinct(SkillAttempt.id)))
                               .select_from(SkillAttempt)
                               .join(SkillCategoryResult,
                                     SkillCategoryResult.attempt_id == SkillAttempt.id)
                               .where(SkillAttempt.user_id == student_id,
                                      SkillAttempt.status == "COMPLETED",
                                      SkillAttempt.completed_at >= start,
                                      SkillAttempt.completed_at < end,
                                      SkillCategoryResult.classification == "WEAK"))
        return review + weak_attempts
    if metric == "weak_improvement":
        attempts = db.scalars(select(SkillAttempt).where(
            SkillAttempt.user_id == student_id, SkillAttempt.status == "COMPLETED")
            .order_by(SkillAttempt.completed_at)).all()
        previous: dict[str, tuple[float, str]] = {}
        improved = 0
        for attempt in attempts:
            results = db.scalars(select(SkillCategoryResult).where(
                SkillCategoryResult.attempt_id == attempt.id)).all()
            in_window = attempt.completed_at and start <= aware(attempt.completed_at) < end
            for r in results:
                prev = previous.get(r.category)
                if in_window and prev and (prev[0] < 40 or prev[1] == "WEAK") \
                        and r.percent > prev[0]:
                    improved = 1
                previous[r.category] = (r.percent, r.classification)
        return improved
    # Legacy fallback: metric is an xp action name counted in the window.
    return _count(db, select(func.count()).select_from(XpEvent).where(
        XpEvent.student_id == student_id, XpEvent.action == metric,
        XpEvent.created_at >= start, XpEvent.created_at < end))


def _complete(db: Session, student_id: str, row: ChallengeProgress,
              challenge: Challenge, now: datetime) -> None:
    from app.modules.phase05.xp import award  # lazy: xp imports challenges
    row.status, row.completed_at = "COMPLETED", now
    if challenge.period_type == "ONE_OFF":
        if not db.scalar(select(ChallengeCompletion).where(
                ChallengeCompletion.student_id == student_id,
                ChallengeCompletion.challenge_id == challenge.id)):
            try:
                with db.begin_nested():
                    db.add(ChallengeCompletion(student_id=student_id,
                                               challenge_id=challenge.id))
                    db.flush()
            except IntegrityError:
                pass
        key = f"challenge:{challenge.id}:{student_id}"
    else:
        key = f"challenge:{challenge.id}:{student_id}:{row.period_key}"
    if challenge.reward_xp > 0:
        result = award(db, student_id, "challenge_reward", key,
                       detail=challenge.title, points=challenge.reward_xp,
                       source_type="challenge", source_id=challenge.id,
                       evaluate=False)
        row.xp_awarded = challenge.reward_xp if result["awarded"] else row.xp_awarded
    db.flush()
    notify_once(db, student_id, "challenge", f"challenge-complete:{key}",
                f"Challenge complete: {challenge.title}",
                f"You earned {challenge.reward_xp} bonus XP.")


def evaluate_challenges(db: Session, student_id: str,
                        now: datetime | None = None,
                        notify_available: bool = False) -> list[ChallengeProgress]:
    """Expire stale instances, instantiate the current period for active
    challenges, recompute progress from real records, complete + award."""
    ensure_catalog(db)
    now = now or datetime.now(timezone.utc)
    for row in db.scalars(select(ChallengeProgress).where(
            ChallengeProgress.student_id == student_id,
            ChallengeProgress.status == "ACTIVE")).all():
        if row.window_end and aware(row.window_end) <= now:
            row.status = "EXPIRED"
    db.flush()
    current: list[ChallengeProgress] = []
    available_periods = set()
    for challenge in db.scalars(select(Challenge).where(
            Challenge.is_active.is_(True))).all():
        window = period_window(db, student_id, challenge, now=now)
        if window is None:
            continue
        period_key, start, end = window
        row = db.scalar(select(ChallengeProgress).where(
            ChallengeProgress.student_id == student_id,
            ChallengeProgress.challenge_id == challenge.id,
            ChallengeProgress.period_key == period_key))
        if row is None:
            try:
                with db.begin_nested():
                    row = ChallengeProgress(student_id=student_id,
                                            challenge_id=challenge.id,
                                            period_key=period_key,
                                            window_start=start, window_end=end)
                    db.add(row)
                    db.flush()
                if challenge.period_type in ("DAILY", "WEEKLY"):
                    available_periods.add((challenge.period_type, period_key))
            except IntegrityError:
                row = db.scalar(select(ChallengeProgress).where(
                    ChallengeProgress.student_id == student_id,
                    ChallengeProgress.challenge_id == challenge.id,
                    ChallengeProgress.period_key == period_key))
        if row is None:
            continue
        row.window_start, row.window_end = start, end
        if row.status == "ACTIVE":
            row.progress = metric_progress(db, student_id, challenge.metric or challenge.action,
                                           start, end)
            db.flush()
            if row.progress >= challenge.target_count:
                _complete(db, student_id, row, challenge, now)
        current.append(row)
    if notify_available:
        for period_type, period_key in sorted(available_periods):
            notify_once(db, student_id, "challenge",
                        f"challenge-available:{period_type}:{period_key}",
                        f"New {period_type.lower()} challenges available",
                        "Fresh challenges are ready on your gamification dashboard.")
    return current


def challenge_out(row: ChallengeProgress) -> dict:
    ch = row.challenge
    return {
        "id": row.id, "challenge_id": ch.id, "code": ch.code, "title": ch.title,
        "description": ch.description, "period_type": ch.period_type,
        "metric": ch.metric or ch.action, "difficulty": ch.difficulty,
        "progress": min(row.progress, ch.target_count), "target": ch.target_count,
        "progress_percent": round(100 * min(row.progress, ch.target_count)
                                  / max(1, ch.target_count), 1),
        "reward_xp": ch.reward_xp, "xp_awarded": row.xp_awarded,
        "status": row.status, "period_key": row.period_key,
        "window_start": aware(row.window_start).isoformat() if row.window_start else None,
        "window_end": aware(row.window_end).isoformat() if row.window_end else None,
        "completed_at": aware(row.completed_at).isoformat() if row.completed_at else None,
    }
