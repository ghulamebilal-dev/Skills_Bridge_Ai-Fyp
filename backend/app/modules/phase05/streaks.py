"""Streaks from meaningful daily activity in the student's timezone.

Meaningful = lesson/milestone/assessment/course completion or a valid
study session >= 10 minutes. Login alone never counts. Freeze rules:
earn 1 freeze each time a streak run reaches a multiple of 7 days
(max 2 banked); a banked freeze auto-covers a single missed day that
sits between real activity days (freezes never chain). XP/badges are
never removed when a streak breaks.
"""
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models_phase03 import SkillAttempt, StudentPreferences
from app.db.models_phase05 import DailyActivity, GamificationNotificationLog
from app.db.models_phase2 import LearningActivityEvent, XpEvent
from app.modules.phase05.common import aware, get_account, get_settings_row, tz_of
from app.modules.phase05.notifications import notify_once

MEANINGFUL_XP_ACTIONS = {"lesson_complete", "course_complete", "milestone_complete",
                         "assessment_complete", "assessment_submit",
                         "module_complete", "assignment_evaluated", "quiz_pass"}
MEANINGFUL_EVENTS = {"lesson_completed", "assessment_submitted", "course_completed"}
MAX_FREEZES = 2


def _today(db: Session, student_id: str, now: datetime | None) -> date:
    tz = tz_of(get_settings_row(db, student_id).timezone)
    return (now or datetime.now(timezone.utc)).astimezone(tz).date()


def _rows(db: Session, student_id: str) -> dict[date, DailyActivity]:
    return {r.local_date: r for r in db.scalars(select(DailyActivity).where(
        DailyActivity.student_id == student_id)).all()}


def backfill(db: Session, student_id: str) -> None:
    """One-time merge of pre-Phase-05 activity into daily rows (local dates
    from LearningActivityEvent, meaningful XpEvents, completed Phase 03
    attempts). Milestones have no completed_at, so their XP ledger rows
    (source_type=milestone) cover them once Phase 05 hooks run."""
    marker = db.scalar(select(GamificationNotificationLog).where(
        GamificationNotificationLog.student_id == student_id,
        GamificationNotificationLog.dedupe_key == "backfill:v1"))
    if marker:
        return
    tz = tz_of(get_settings_row(db, student_id).timezone)
    days: set[date] = set()
    for ts in db.scalars(select(LearningActivityEvent.created_at).where(
            LearningActivityEvent.student_id == student_id,
            LearningActivityEvent.event_type.in_(MEANINGFUL_EVENTS))).all():
        days.add(aware(ts).astimezone(tz).date())
    for ts in db.scalars(select(XpEvent.created_at).where(
            XpEvent.student_id == student_id,
            XpEvent.action.in_(MEANINGFUL_XP_ACTIONS))).all():
        days.add(aware(ts).astimezone(tz).date())
    for ts in db.scalars(select(SkillAttempt.completed_at).where(
            SkillAttempt.user_id == student_id,
            SkillAttempt.status == "COMPLETED",
            SkillAttempt.completed_at.is_not(None))).all():
        days.add(aware(ts).astimezone(tz).date())
    existing = _rows(db, student_id)
    for day in days:
        if day not in existing:
            db.add(DailyActivity(student_id=student_id, local_date=day,
                                 activity_count=1, source="backfill"))
    try:
        with db.begin_nested():
            db.add(GamificationNotificationLog(student_id=student_id,
                                               dedupe_key="backfill:v1",
                                               category="system"))
            db.flush()
    except IntegrityError:
        pass
    db.flush()


def _apply_freeze(db: Session, student_id: str, today: date) -> None:
    """Cover yesterday if it was missed between real activity days."""
    account = get_account(db, student_id)
    if account.streak_freezes <= 0:
        return
    rows = _rows(db, student_id)
    yesterday = today - timedelta(days=1)
    if yesterday in rows:
        return
    before = rows.get(yesterday - timedelta(days=1))
    if before is None or before.activity_count <= 0:
        return  # no real activity before the gap; freezes never chain
    db.add(DailyActivity(student_id=student_id, local_date=yesterday,
                         activity_count=0, minutes=0, freeze_used=True,
                         source="streak_freeze"))
    account.streak_freezes -= 1
    db.flush()
    notify_once(db, student_id, "streak", f"freeze-used:{yesterday.isoformat()}",
                "Streak freeze used",
                f"A banked freeze covered {yesterday.isoformat()} so your streak continues.")


def _runs(days: set[date]) -> list[tuple[date, date, int]]:
    runs = []
    for day in sorted(days):
        if runs and day == runs[-1][1] + timedelta(days=1):
            runs[-1] = (runs[-1][0], day, runs[-1][2] + 1)
        else:
            runs.append((day, day, 1))
    return runs


def streak_info(db: Session, student_id: str, now: datetime | None = None,
                apply_freeze: bool = True) -> dict:
    backfill(db, student_id)
    today = _today(db, student_id, now)
    if apply_freeze:
        _apply_freeze(db, student_id, today)
    rows = _rows(db, student_id)
    days = set(rows)
    runs = _runs(days)
    current, run_start = 0, None
    for start, end, length in runs:
        if end >= today - timedelta(days=1) and start <= today:
            current, run_start = length, start
    account = get_account(db, student_id)
    calendar = []
    for offset in range(89, -1, -1):
        day = today - timedelta(days=offset)
        row = rows.get(day)
        calendar.append({"date": day.isoformat(),
                         "active": bool(row and row.activity_count > 0),
                         "freeze_used": bool(row and row.freeze_used),
                         "minutes": row.minutes if row else 0,
                         "activity_count": row.activity_count if row else 0})
    return {
        "current_streak": current,
        "longest_streak": max((length for _, _, length in runs), default=0),
        "total_active_days": sum(1 for r in rows.values() if r.activity_count > 0),
        "run_start": run_start.isoformat() if run_start else None,
        "active_today": bool(rows.get(today) and rows[today].activity_count > 0),
        "freezes_banked": account.streak_freezes,
        "freezes_earned_total": account.freezes_earned_total,
        "max_freezes": MAX_FREEZES,
        "timezone": get_settings_row(db, student_id).timezone,
        "calendar_90d": calendar,
        "today": today.isoformat(),
    }


def evaluate_streak_rewards(db: Session, student_id: str,
                            now: datetime | None = None) -> None:
    """Freeze earning (per 7-day multiple in the current run), streak_7 XP
    (75, once per run reaching 7; key includes run start) and milestone
    notifications. Awards use evaluate=False; the caller's evaluate loop
    re-checks badges/challenges afterwards."""
    from app.modules.phase05.xp import award  # lazy: xp imports streaks
    info = streak_info(db, student_id, now=now)
    current, run_start = info["current_streak"], info["run_start"]
    if not run_start or current <= 0:
        return
    account = get_account(db, student_id)
    for multiple in range(7, current + 1, 7):
        key = f"freeze-earn:{run_start}:{multiple}"
        if db.scalar(select(GamificationNotificationLog).where(
                GamificationNotificationLog.student_id == student_id,
                GamificationNotificationLog.dedupe_key == key)):
            continue
        try:
            with db.begin_nested():
                db.add(GamificationNotificationLog(student_id=student_id,
                                                   dedupe_key=key, category="streak"))
                db.flush()
        except IntegrityError:
            continue
        if account.streak_freezes < MAX_FREEZES:
            account.streak_freezes += 1
            account.freezes_earned_total += 1
            db.flush()
            notify_once(db, student_id, "streak", f"freeze-earned:{run_start}:{multiple}",
                        "Streak freeze earned",
                        f"You banked a streak freeze ({account.streak_freezes}/{MAX_FREEZES}).")
    if current >= 7:
        award(db, student_id, "streak_7", f"streak7:{student_id}:{run_start}",
              detail="7-day streak", evaluate=False)
    for milestone in (3, 7, 30):
        if current >= milestone:
            notify_once(db, student_id, "streak",
                        f"streak-milestone:{run_start}:{milestone}",
                        f"{milestone}-day streak",
                        f"You have learned {current} days in a row.")


def daily_goal_status(db: Session, student_id: str,
                      now: datetime | None = None) -> dict:
    today = _today(db, student_id, now)
    row = _rows(db, student_id).get(today)
    minutes = row.minutes if row else 0
    count = row.activity_count if row else 0
    prefs = db.scalar(select(StudentPreferences).where(
        StudentPreferences.user_id == student_id))
    target_minutes = prefs.daily_minutes if prefs and prefs.daily_minutes else None
    if target_minutes:
        met = minutes >= target_minutes
        rule = f"{target_minutes} study minutes (your preference)"
    else:
        target_minutes = 30
        met = minutes >= 30 or count >= 1
        rule = "30 study minutes or 1 meaningful activity"
    return {"date": today.isoformat(), "minutes": minutes, "activity_count": count,
            "target_minutes": target_minutes, "met": met, "rule": rule}


def check_daily_goal(db: Session, student_id: str,
                     now: datetime | None = None) -> bool:
    from app.modules.phase05.xp import award
    status = daily_goal_status(db, student_id, now=now)
    if not status["met"]:
        return False
    result = award(db, student_id, "daily_goal",
                   f"daily-goal:{student_id}:{status['date']}",
                   detail="Daily goal completed", evaluate=False)
    return bool(result["awarded"])


def record_daily_activity(db: Session, student_id: str, minutes: int = 0,
                          source: str = "activity",
                          now: datetime | None = None,
                          evaluate: bool = True) -> DailyActivity:
    """Record meaningful activity for the student's local today, then run
    freeze/daily-goal/streak-reward checks (and full evaluation unless the
    caller is about to evaluate anyway)."""
    backfill(db, student_id)
    today = _today(db, student_id, now)
    row = db.scalar(select(DailyActivity).where(
        DailyActivity.student_id == student_id, DailyActivity.local_date == today))
    if row is None:
        row = DailyActivity(student_id=student_id, local_date=today,
                            activity_count=0, minutes=0, source=source)
        db.add(row)
        db.flush()
    row.activity_count += 1
    row.minutes += max(0, minutes)
    row.source = source
    db.flush()
    _apply_freeze(db, student_id, today)
    check_daily_goal(db, student_id, now=now)
    evaluate_streak_rewards(db, student_id, now=now)
    if evaluate:
        from app.modules.phase05.xp import evaluate_all
        evaluate_all(db, student_id, now=now)
    return row
