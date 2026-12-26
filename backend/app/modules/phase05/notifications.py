"""Gamification notifications: per-category prefs + dedupe ledger.

A notification is created at most once per (student, dedupe_key). XP
notifications follow xp_notify_mode: 'threshold' (default) notifies
immediately only for awards >= 50 XP, smaller awards are recorded in the
XP history for digest; 'immediate' notifies every award; 'off' never.
"""
import json

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.audit import notify
from app.db.models_phase05 import GamificationNotificationLog
from app.modules.phase05.common import get_settings_row

CATEGORIES = ("xp", "level", "badge", "challenge", "streak", "leaderboard")
XP_NOTIFY_THRESHOLD = 50


def prefs(db: Session, student_id: str) -> dict:
    row = get_settings_row(db, student_id)
    try:
        stored = json.loads(row.notification_prefs_json or "{}")
    except (ValueError, TypeError):
        stored = {}
    return {c: bool(stored.get(c, True)) for c in CATEGORIES}


def notify_once(db: Session, student_id: str, category: str, dedupe_key: str,
                title: str, body: str, link: str = "/gamification") -> bool:
    """Create the notification unless prefs disable the category or this
    exact event was already notified. Returns True if created."""
    if not prefs(db, student_id).get(category, True):
        return False
    if db.scalar(select(GamificationNotificationLog).where(
            GamificationNotificationLog.student_id == student_id,
            GamificationNotificationLog.dedupe_key == dedupe_key)):
        return False
    try:
        with db.begin_nested():
            db.add(GamificationNotificationLog(student_id=student_id,
                                               dedupe_key=dedupe_key,
                                               category=category))
            db.flush()
    except IntegrityError:
        return False
    notify(db, student_id, f"gamification_{category}", title, body, link)
    return True


def notify_xp(db: Session, student_id: str, points: int, action: str,
              idempotency_key: str, detail: str | None) -> bool:
    row = get_settings_row(db, student_id)
    if row.xp_notify_mode == "off":
        return False
    if row.xp_notify_mode == "threshold" and points < XP_NOTIFY_THRESHOLD:
        return False  # recorded in XP history; surfaced via digest/dashboard
    return notify_once(db, student_id, "xp", f"xp:{idempotency_key}",
                       f"+{points} XP", detail or action.replace("_", " ").title())
