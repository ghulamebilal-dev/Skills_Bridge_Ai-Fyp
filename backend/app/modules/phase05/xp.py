"""XP awarding on the single Phase 2 ledger + post-award evaluation.

There is deliberately NO API endpoint that grants XP: awards happen only
from real server-side events (hooks below and the legacy Phase 2 call
sites, which delegate evaluation here). Every award is idempotency-keyed
at DB level; the cached account total is reconciled to the ledger sum.
"""
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models_phase2 import XpEvent
from app.modules.phase05.catalog import ensure_catalog, xp_points
from app.modules.phase05.common import get_account, get_settings_row, local_day_bounds_utc
from app.modules.phase05.notifications import notify_xp

ASSESSMENT_DAILY_CAP = 3  # max Phase 03 assessment XP awards per local day


def evaluate_all(db: Session, student_id: str,
                 now: datetime | None = None) -> dict:
    """Levels/badges/challenges/streak rewards/rewards. Loops (max 3) while
    challenge/streak awards change the total, so cascades settle; every
    step is idempotent so re-running is always safe."""
    from app.modules.phase05.badges import evaluate_badges
    from app.modules.phase05.challenges import evaluate_challenges
    from app.modules.phase05.levels import evaluate_level
    from app.modules.phase05.rewards import evaluate_rewards
    from app.modules.phase05.streaks import evaluate_streak_rewards
    ensure_catalog(db)
    result = {"new_levels": [], "new_badges": [], "new_rewards": []}
    for _ in range(3):
        before = get_account(db, student_id).total_xp
        result["new_levels"] += evaluate_level(db, student_id)
        evaluate_streak_rewards(db, student_id, now=now)
        evaluate_challenges(db, student_id, now=now)
        result["new_badges"] += evaluate_badges(db, student_id)
        result["new_rewards"] += evaluate_rewards(db, student_id)
        result["new_levels"] += evaluate_level(db, student_id)
        if get_account(db, student_id).total_xp == before:
            break
    return result


def award(db: Session, student_id: str, action: str, idempotency_key: str,
          detail: str | None = None, points: int | None = None,
          category: str | None = None, source_type: str | None = None,
          source_id: str | None = None, evaluate: bool = True,
          now: datetime | None = None) -> dict:
    """Award XP once per idempotency key. Points come from the admin XP
    config unless explicitly passed (challenge rewards). Caller commits."""
    ensure_catalog(db)
    pts = points if points is not None else xp_points(db, action)
    account = get_account(db, student_id)
    if pts <= 0:
        return {"awarded": False, "points": 0, "total_xp": account.total_xp,
                "reason": "zero_points"}
    if db.scalar(select(XpEvent).where(XpEvent.idempotency_key == idempotency_key)):
        return {"awarded": False, "points": 0, "total_xp": account.total_xp,
                "reason": "duplicate"}
    try:
        with db.begin_nested():  # savepoint: concurrent duplicate rolls back alone
            db.add(XpEvent(student_id=student_id, action=action, points=pts,
                           idempotency_key=idempotency_key, detail=detail,
                           category=category, source_type=source_type,
                           source_id=source_id))
            db.flush()
    except IntegrityError:
        return {"awarded": False, "points": 0,
                "total_xp": get_account(db, student_id).total_xp,
                "reason": "duplicate"}
    account = get_account(db, student_id)  # reconciles cache to ledger sum
    notify_xp(db, student_id, pts, action, idempotency_key, detail)
    evaluation = evaluate_all(db, student_id, now=now) if evaluate else {}
    return {"awarded": True, "points": pts,
            "total_xp": get_account(db, student_id).total_xp,
            "evaluation": evaluation}


# ------------------------------------------------------------- event hooks --
def on_assessment_completed(db: Session, student_id: str, attempt_id: str,
                            score_percent: float,
                            category: str | None = None) -> dict:
    """Phase 03 assessment XP: 30 complete + 40 extra at >=80%, once per
    attempt, capped at 3 assessment awards per local day (further
    completions still count for badges/challenges, just no XP)."""
    from app.modules.phase05.streaks import record_daily_activity
    settings = get_settings_row(db, student_id)
    _, start, end = local_day_bounds_utc(settings.timezone)
    todays = int(db.scalar(select(func.count()).select_from(XpEvent).where(
        XpEvent.student_id == student_id, XpEvent.action == "assessment_complete",
        XpEvent.created_at >= start, XpEvent.created_at < end)) or 0)
    already = db.scalar(select(XpEvent).where(
        XpEvent.idempotency_key == f"phase03-assessment:{attempt_id}"))
    awarded = []
    if already:
        pass
    elif todays >= ASSESSMENT_DAILY_CAP:
        awarded.append({"awarded": False, "reason": "daily_cap",
                        "cap": ASSESSMENT_DAILY_CAP})
    else:
        awarded.append(award(db, student_id, "assessment_complete",
                             f"phase03-assessment:{attempt_id}",
                             detail="Skill assessment completed",
                             category=category, source_type="skill_attempt",
                             source_id=attempt_id, evaluate=False))
        if score_percent >= 80:
            awarded.append(award(db, student_id, "assessment_high_score",
                                 f"phase03-assessment-high:{attempt_id}",
                                 detail="Assessment score 80% or higher",
                                 category=category, source_type="skill_attempt",
                                 source_id=attempt_id, evaluate=False))
    record_daily_activity(db, student_id, source="assessment", evaluate=False)
    evaluation = evaluate_all(db, student_id)
    return {"awards": awarded, "evaluation": evaluation,
            "daily_cap": ASSESSMENT_DAILY_CAP, "awards_today": todays}


def on_milestone_completed(db: Session, student_id: str, milestone_id: str,
                           topic: str, category: str | None = None) -> dict:
    """50 XP once ever per milestone id, even if status toggles
    COMPLETED -> PENDING -> COMPLETED (idempotency key)."""
    from app.modules.phase05.streaks import record_daily_activity
    result = award(db, student_id, "milestone_complete",
                   f"milestone:{milestone_id}", detail=topic,
                   category=category, source_type="milestone",
                   source_id=milestone_id, evaluate=False)
    record_daily_activity(db, student_id, source="milestone", evaluate=False)
    result["evaluation"] = evaluate_all(db, student_id)
    return result


def on_onboarding_completed(db: Session, student_id: str) -> dict:
    return award(db, student_id, "onboarding_complete",
                 f"onboarding:{student_id}", detail="Onboarding completed",
                 source_type="onboarding", source_id=student_id)


def on_preferences_completed(db: Session, student_id: str) -> dict:
    return award(db, student_id, "preferences_complete",
                 f"preferences:{student_id}", detail="Learning preferences completed",
                 source_type="preferences", source_id=student_id)
