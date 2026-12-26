"""Levels from the seeded/admin-editable threshold table.

Level 5 Rising Expert starts at 500 XP (a student on 620 XP is Level 5).
Admins may add levels or edit thresholds; thresholds must stay strictly
increasing with level (validated in the admin API).
"""
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models_phase05 import GamificationLevel, LevelUpRecord
from app.modules.phase05.catalog import ensure_catalog
from app.modules.phase05.common import get_account
from app.modules.phase05.notifications import notify_once


def all_levels(db: Session) -> list[GamificationLevel]:
    ensure_catalog(db)
    return list(db.scalars(select(GamificationLevel)
                           .where(GamificationLevel.is_active.is_(True))
                           .order_by(GamificationLevel.level)).all())


def level_for_total(db: Session, total_xp: int) -> dict:
    levels = all_levels(db)
    current = levels[0]
    nxt = None
    for row in levels:
        if total_xp >= row.min_xp:
            current = row
        elif nxt is None:
            nxt = row
    if nxt is None and current is not levels[-1]:
        nxt = levels[levels.index(current) + 1]
    span = (nxt.min_xp - current.min_xp) if nxt else 0
    progress = round(100 * (total_xp - current.min_xp) / span, 1) if span else 100.0
    return {
        "level": current.level, "name": current.name, "icon": current.icon,
        "benefits": current.benefits, "total_xp": total_xp,
        "level_floor_xp": current.min_xp,
        "next_level": ({"level": nxt.level, "name": nxt.name, "min_xp": nxt.min_xp}
                       if nxt else None),
        "next_level_xp": nxt.min_xp if nxt else None,
        "xp_to_next_level": max(0, nxt.min_xp - total_xp) if nxt else 0,
        "progress_percent": min(100.0, progress),
    }


def evaluate_level(db: Session, student_id: str) -> list[int]:
    """Record level-ups (once per level ever) + notify. Returns new levels.
    The first evaluation for a student records their current level silently
    if they already had XP before Phase 05 (no notification spam), except
    level 1 which is never a level-up."""
    account = get_account(db, student_id)
    info = level_for_total(db, account.total_xp)
    reached = [row for row in all_levels(db) if account.total_xp >= row.min_xp]
    existing = {r.level for r in db.scalars(select(LevelUpRecord).where(
        LevelUpRecord.student_id == student_id)).all()}
    first_evaluation = not existing and account.current_level <= 1
    new_levels = []
    for row in reached:
        if row.level <= 1 or row.level in existing:
            continue
        try:
            with db.begin_nested():
                db.add(LevelUpRecord(student_id=student_id, level=row.level,
                                     total_xp_at=account.total_xp))
                db.flush()
        except IntegrityError:
            continue
        new_levels.append(row.level)
        if not (first_evaluation and row.level < info["level"]):
            notify_once(db, student_id, "level", f"level:{row.level}",
                        f"Level {row.level}: {row.name}",
                        row.benefits or f"You reached Level {row.level}.")
    if account.current_level != info["level"]:
        account.current_level = info["level"]
        db.flush()
    return new_levels
