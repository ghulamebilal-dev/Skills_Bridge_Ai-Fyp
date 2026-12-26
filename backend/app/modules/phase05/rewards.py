"""Rewards: frames/titles/certificates unlocked by level, path/course
completion or badges. One equipped frame and one equipped title at a time.
Certificates download as Markdown (brief allows PDF/Markdown) carrying a
verification id; only the owner can download theirs."""
import hashlib

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import User
from app.db.models_phase05 import RewardDefinition, StudentReward
from app.db.models_phase2 import Badge, StudentBadge, XpEvent
from app.modules.phase05.badges import badge_metrics
from app.modules.phase05.catalog import ensure_catalog
from app.modules.phase05.common import aware, get_account
from app.modules.phase05.levels import level_for_total
from app.modules.phase05.notifications import notify_once


def _unlocked(db: Session, student_id: str, reward: RewardDefinition,
              metrics: dict, level: int) -> bool:
    if reward.unlock_type == "level":
        return level >= int(reward.unlock_value or 0)
    if reward.unlock_type == "path_completed":
        return metrics.get("path_completed", 0) >= 1
    if reward.unlock_type == "course_completed":
        return metrics.get("course_complete", 0) >= 1
    if reward.unlock_type == "badge":
        badge = db.scalar(select(Badge).where(Badge.code == reward.unlock_value))
        return bool(badge and db.scalar(select(StudentBadge).where(
            StudentBadge.student_id == student_id, StudentBadge.badge_id == badge.id)))
    return False


def evaluate_rewards(db: Session, student_id: str) -> list[str]:
    ensure_catalog(db)
    account = get_account(db, student_id)
    level = level_for_total(db, account.total_xp)["level"]
    metrics = badge_metrics(db, student_id)
    owned = {r.reward_id for r in db.scalars(select(StudentReward).where(
        StudentReward.student_id == student_id)).all()}
    newly = []
    for reward in db.scalars(select(RewardDefinition).where(
            RewardDefinition.is_active.is_(True))).all():
        if reward.id in owned or not _unlocked(db, student_id, reward, metrics, level):
            continue
        try:
            with db.begin_nested():
                db.add(StudentReward(student_id=student_id, reward_id=reward.id))
                db.flush()
        except IntegrityError:
            continue
        newly.append(reward.code)
        notify_once(db, student_id, "badge", f"reward:{reward.code}",
                    f"Reward unlocked: {reward.name}", reward.description)
    return newly


def rewards_out(db: Session, student_id: str) -> list[dict]:
    ensure_catalog(db)
    account = get_account(db, student_id)
    level = level_for_total(db, account.total_xp)["level"]
    metrics = badge_metrics(db, student_id)
    owned = {r.reward_id: r for r in db.scalars(select(StudentReward).where(
        StudentReward.student_id == student_id)).all()}
    out = []
    for reward in db.scalars(select(RewardDefinition).order_by(
            RewardDefinition.kind, RewardDefinition.name)).all():
        mine = owned.get(reward.id)
        out.append({
            "id": reward.id, "code": reward.code, "name": reward.name,
            "description": reward.description, "kind": reward.kind,
            "icon": reward.icon, "unlock_type": reward.unlock_type,
            "unlock_value": reward.unlock_value, "is_active": reward.is_active,
            "unlocked": mine is not None,
            "student_reward_id": mine.id if mine else None,
            "is_equipped": bool(mine and mine.is_equipped),
            "awarded_at": aware(mine.awarded_at).isoformat() if mine else None,
            "verification_id": mine.verification_id if mine else None,
        })
    return out


def equipped(db: Session, student_id: str) -> dict:
    rows = db.scalars(select(StudentReward).where(
        StudentReward.student_id == student_id,
        StudentReward.is_equipped.is_(True))).all()
    out = {"frame": None, "title": None}
    for row in rows:
        key = row.reward.kind.lower()
        if key in out:
            out[key] = {"code": row.reward.code, "name": row.reward.name,
                        "icon": row.reward.icon}
    return out


def equip(db: Session, student_id: str, reward_id: str) -> StudentReward | None:
    """Equip a frame/title (unequipping any other of the same kind).
    Returns None if the student does not own it / it is not equippable."""
    mine = db.scalar(select(StudentReward).where(
        StudentReward.student_id == student_id,
        StudentReward.reward_id == reward_id))
    if mine is None or mine.reward.kind not in ("FRAME", "TITLE"):
        return None
    for other in db.scalars(select(StudentReward).where(
            StudentReward.student_id == student_id,
            StudentReward.is_equipped.is_(True))).all():
        if other.reward.kind == mine.reward.kind and other.id != mine.id:
            other.is_equipped = False
    mine.is_equipped = True
    db.flush()
    return mine


def certificate_markdown(db: Session, student_id: str,
                         reward_id: str) -> tuple[str, str] | None:
    mine = db.scalar(select(StudentReward).where(
        StudentReward.student_id == student_id,
        StudentReward.reward_id == reward_id))
    if mine is None or mine.reward.kind != "CERTIFICATE":
        return None
    user = db.get(User, student_id)
    account = get_account(db, student_id)
    digest = hashlib.sha256(
        f"{mine.verification_id}:{student_id}:{mine.reward.code}".encode()).hexdigest()[:16]
    awarded = aware(mine.awarded_at).date().isoformat()
    md = f"""# Certificate of Achievement

## {mine.reward.name}

This certifies that **{user.full_name if user else 'SkillBridge Student'}**
has earned the **{mine.reward.name}** on SkillBridge AI.

{mine.reward.description}

- Date awarded: {awarded}
- Total XP at issue: {account.total_xp}
- Verification ID: {mine.verification_id}
- Verification hash: {digest}

Verify this certificate by matching the verification ID above with the
student's SkillBridge AI rewards record.
"""
    return md, f"skillbridge-{mine.reward.code}-certificate.md"
