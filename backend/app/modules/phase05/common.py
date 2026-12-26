"""Shared Phase 05 helpers: timezone handling, settings, account cache."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import StudentProfile, User
from app.db.models_phase05 import (StudentGamificationAccount,
                                   StudentGamificationSettings)
from app.db.models_phase2 import XpEvent

DEFAULT_TZ = "Asia/Karachi"


def tz_of(name: str | None) -> ZoneInfo:
    try:
        return ZoneInfo(name or DEFAULT_TZ)
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo(DEFAULT_TZ)


def valid_timezone(name: str) -> bool:
    try:
        ZoneInfo(name)
        return True
    except (ZoneInfoNotFoundError, ValueError):
        return False


def aware(dt: datetime | None) -> datetime | None:
    """SQLite returns naive datetimes; stored values are UTC."""
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def get_settings_row(db: Session, student_id: str) -> StudentGamificationSettings:
    row = db.scalar(select(StudentGamificationSettings).where(
        StudentGamificationSettings.student_id == student_id))
    if row is None:
        user = db.get(User, student_id)
        profile = db.scalar(select(StudentProfile).where(
            StudentProfile.user_id == student_id))
        row = StudentGamificationSettings(
            student_id=student_id,
            timezone=(user.timezone if user and user.timezone else DEFAULT_TZ),
            leaderboard_opt_in=bool(profile.leaderboard_opt_in) if profile else False)
        db.add(row)
        db.flush()
    return row


def ledger_total(db: Session, student_id: str) -> int:
    return int(db.scalar(select(func.coalesce(func.sum(XpEvent.points), 0))
                         .where(XpEvent.student_id == student_id)) or 0)


def get_account(db: Session, student_id: str) -> StudentGamificationAccount:
    """Cached account, reconciled to the ledger sum on every access so the
    cache can never silently diverge from the source of truth."""
    account = db.scalar(select(StudentGamificationAccount).where(
        StudentGamificationAccount.student_id == student_id))
    if account is None:
        account = StudentGamificationAccount(student_id=student_id)
        db.add(account)
        db.flush()
    total = ledger_total(db, student_id)
    if account.total_xp != total:
        account.total_xp = total
        db.flush()
    return account


def local_day_bounds_utc(tz_name: str, now: datetime | None = None):
    """(local_date, utc_start, utc_end) for the student's current local day."""
    tz = tz_of(tz_name)
    local_now = (now or datetime.now(timezone.utc)).astimezone(tz)
    start_local = local_now.replace(hour=0, minute=0, second=0, microsecond=0)
    return (local_now.date(), start_local.astimezone(timezone.utc),
            (start_local + timedelta(days=1)).astimezone(timezone.utc))
