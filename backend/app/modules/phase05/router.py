"""Phase 05 gamification API (prefix /phase05).

Student endpoints are scoped to the authenticated student only; no
student_id parameter is accepted for own-data endpoints. There is no
endpoint to grant XP — XP comes only from real server-side events.
Admin endpoints require the ADMIN role and audit every mutation.
"""
import json
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.audit import audit
from app.core.deps import require_roles
from app.core.phase2 import rate_limit
from app.db.models import AuditLog, Role, StudentProfile, User
from app.db.models_phase04 import LearningMilestone, LearningPath
from app.db.models_phase05 import (DailyActivity, GamificationLevel,
                                   RewardDefinition, StudentReward, XpConfig)
from app.db.models_phase2 import Badge, Challenge, StudentBadge, XpEvent
from app.db.session import get_db
from app.modules.phase05 import badges as badges_svc
from app.modules.phase05 import challenges as challenges_svc
from app.modules.phase05 import leaderboard as leaderboard_svc
from app.modules.phase05 import notifications as notif_svc
from app.modules.phase05 import rewards as rewards_svc
from app.modules.phase05 import streaks as streaks_svc
from app.modules.phase05 import study_sessions as sessions_svc
from app.modules.phase05.catalog import METRICS, ensure_catalog
from app.modules.phase05.common import (aware, get_account, get_settings_row,
                                        valid_timezone)
from app.modules.phase05.levels import all_levels, level_for_total
from app.modules.phase05.xp import evaluate_all

router = APIRouter(prefix="/phase05", tags=["phase05"])
student_only = require_roles(Role.STUDENT)
admin_only = require_roles(Role.ADMIN)


def _prepare(db: Session, user: User, notify_available: bool = False) -> None:
    ensure_catalog(db)
    if notify_available:
        # Instantiate first so "new challenges available" can notify once
        # per period before the general evaluation runs.
        challenges_svc.evaluate_challenges(db, user.id, notify_available=True)
    evaluate_all(db, user.id)


# --------------------------------------------------------------- student ---
@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db), user: User = Depends(student_only)):
    _prepare(db, user, notify_available=True)
    rows = challenges_svc.evaluate_challenges(db, user.id)
    account = get_account(db, user.id)
    now = datetime.now(timezone.utc)
    week_start = (now - timedelta(days=now.weekday())).replace(
        hour=0, minute=0, second=0, microsecond=0)
    week_xp = int(db.scalar(select(func.coalesce(func.sum(XpEvent.points), 0)).where(
        XpEvent.student_id == user.id, XpEvent.created_at >= week_start)) or 0)
    badge_list = badges_svc.badges_out(db, user.id)
    earned = sorted([b for b in badge_list if b["earned"]],
                    key=lambda b: b["awarded_at"] or "", reverse=True)
    by_category: dict[str, dict] = defaultdict(lambda: {"earned": 0, "total": 0})
    for b in badge_list:
        by_category[b["category"]]["total"] += 1
        by_category[b["category"]]["earned"] += 1 if b["earned"] else 0
    board = leaderboard_svc.leaderboard(db, user.id, window="weekly")
    path = db.scalar(select(LearningPath).where(
        LearningPath.user_id == user.id, LearningPath.status == "ACTIVE")
        .order_by(LearningPath.created_at.desc()))
    path_summary = None
    if path:
        milestones = db.scalars(select(LearningMilestone).where(
            LearningMilestone.path_id == path.id)).all()
        done = sum(1 for m in milestones if m.status == "COMPLETED")
        path_summary = {"id": path.id, "goal": path.goal,
                        "milestones_total": len(milestones),
                        "milestones_completed": done,
                        "percent": round(100 * done / len(milestones), 1) if milestones else 0}
    # Analytics: daily XP + activity for 7d / 30d / all (capped 365d).
    events = db.scalars(select(XpEvent).where(XpEvent.student_id == user.id)).all()
    daily_rows = {r.local_date: r for r in db.scalars(select(DailyActivity).where(
        DailyActivity.student_id == user.id)).all()}

    def series(days: int):
        today = now.date()
        out = []
        for offset in range(days - 1, -1, -1):
            day = today - timedelta(days=offset)
            xp = sum(e.points for e in events if aware(e.created_at).date() == day)
            row = daily_rows.get(day)
            out.append({"date": day.isoformat(), "xp": xp,
                        "activity_count": row.activity_count if row else 0,
                        "minutes": row.minutes if row else 0})
        return out

    db.commit()
    return {
        "level": level_for_total(db, account.total_xp),
        "total_xp": account.total_xp, "week_xp": week_xp,
        "streak": streaks_svc.streak_info(db, user.id),
        "daily_goal": streaks_svc.daily_goal_status(db, user.id),
        "badges_recent": earned[:5], "badges_earned": len(earned),
        "badges_total": len(badge_list), "badges_by_category": dict(by_category),
        "active_challenges": [challenges_svc.challenge_out(r) for r in rows
                              if r.status == "ACTIVE"],
        "leaderboard_position": board["you"],
        "equipped": rewards_svc.equipped(db, user.id),
        "learning_path": path_summary,
        "analytics": {"7d": series(7), "30d": series(30),
                      "all": series(min(365, max(1, (now.date() - min(
                          (aware(e.created_at).date() for e in events),
                          default=now.date())).days + 1)))},
    }


@router.get("/badges")
def get_badges(db: Session = Depends(get_db), user: User = Depends(student_only)):
    _prepare(db, user)
    out = badges_svc.badges_out(db, user.id)
    db.commit()
    return {"items": out, "earned": sum(1 for b in out if b["earned"]),
            "total": len(out)}


@router.get("/challenges")
def get_challenges(db: Session = Depends(get_db), user: User = Depends(student_only)):
    _prepare(db, user, notify_available=True)
    rows = challenges_svc.evaluate_challenges(db, user.id)
    history = db.scalars(select(challenges_svc.ChallengeProgress).where(
        challenges_svc.ChallengeProgress.student_id == user.id,
        challenges_svc.ChallengeProgress.status.in_(("COMPLETED", "EXPIRED")))
        .order_by(challenges_svc.ChallengeProgress.updated_at.desc()).limit(20)).all()
    db.commit()
    return {"items": [challenges_svc.challenge_out(r) for r in rows],
            "history": [challenges_svc.challenge_out(r) for r in history]}


@router.get("/leaderboard")
def get_leaderboard(window: str = "global", subject: str | None = None,
                    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
                    db: Session = Depends(get_db), user: User = Depends(student_only)):
    ensure_catalog(db)
    out = leaderboard_svc.leaderboard(db, user.id, window=window, subject=subject,
                                      page=page, page_size=page_size)
    db.commit()
    return out


@router.get("/rewards")
def get_rewards(db: Session = Depends(get_db), user: User = Depends(student_only)):
    _prepare(db, user)
    out = rewards_svc.rewards_out(db, user.id)
    db.commit()
    return {"items": out, "equipped": rewards_svc.equipped(db, user.id)}


@router.post("/rewards/{reward_id}/equip")
def equip_reward(reward_id: str, db: Session = Depends(get_db),
                 user: User = Depends(student_only)):
    _prepare(db, user)
    mine = rewards_svc.equip(db, user.id, reward_id)
    if mine is None:
        db.rollback()
        raise HTTPException(404, "Reward not unlocked or not equippable")
    db.commit()
    return {"equipped": rewards_svc.equipped(db, user.id)}


@router.get("/rewards/{reward_id}/certificate")
def download_certificate(reward_id: str, db: Session = Depends(get_db),
                         user: User = Depends(student_only)):
    _prepare(db, user)
    result = rewards_svc.certificate_markdown(db, user.id, reward_id)
    if result is None:
        db.rollback()
        raise HTTPException(404, "Certificate not unlocked")
    db.commit()
    markdown, filename = result
    return Response(content=markdown, media_type="text/markdown",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.get("/xp-history")
def xp_history(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
               db: Session = Depends(get_db), user: User = Depends(student_only)):
    ensure_catalog(db)
    total = int(db.scalar(select(func.count()).select_from(XpEvent).where(
        XpEvent.student_id == user.id)) or 0)
    rows = db.scalars(select(XpEvent).where(XpEvent.student_id == user.id)
                      .order_by(XpEvent.created_at.desc(), XpEvent.id.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    account = get_account(db, user.id)
    db.commit()
    return {"items": [{"id": e.id, "action": e.action, "points": e.points,
                       "detail": e.detail, "category": e.category,
                       "source_type": e.source_type, "source_id": e.source_id,
                       "created_at": aware(e.created_at).isoformat()} for e in rows],
            "total": total, "page": page, "page_size": page_size,
            "total_xp": account.total_xp,
            "ledger_total_xp": account.total_xp}  # reconciled to ledger sum


@router.get("/levels")
def get_levels(db: Session = Depends(get_db), user: User = Depends(student_only)):
    _prepare(db, user)
    account = get_account(db, user.id)
    current = level_for_total(db, account.total_xp)
    db.commit()
    return {"current": current,
            "levels": [{"level": r.level, "name": r.name, "min_xp": r.min_xp,
                        "benefits": r.benefits, "icon": r.icon,
                        "reached": account.total_xp >= r.min_xp}
                       for r in all_levels(db)]}


@router.get("/streaks")
def get_streaks(db: Session = Depends(get_db), user: User = Depends(student_only)):
    _prepare(db, user)
    info = streaks_svc.streak_info(db, user.id)
    info["daily_goal"] = streaks_svc.daily_goal_status(db, user.id)
    db.commit()
    return info


class StudyStartIn(BaseModel):
    subject: str | None = Field(default=None, max_length=120)
    # duration fields are deliberately not accepted: server computes it.


@router.post("/study-sessions/start", status_code=201,
             dependencies=[Depends(rate_limit("phase05-study-start", limit=30))])
def start_study(body: StudyStartIn, db: Session = Depends(get_db),
                user: User = Depends(student_only)):
    ensure_catalog(db)
    row = sessions_svc.start_session(db, user.id, subject=body.subject)
    db.commit()
    return sessions_svc.session_out(row)


@router.post("/study-sessions/{session_id}/heartbeat",
             dependencies=[Depends(rate_limit("phase05-study-heartbeat", limit=120))])
def study_heartbeat(session_id: str, db: Session = Depends(get_db),
                    user: User = Depends(student_only)):
    row = sessions_svc.heartbeat(db, user.id, session_id)
    if row is None:
        raise HTTPException(404, "Active study session not found")
    db.commit()
    return sessions_svc.session_out(row)


@router.post("/study-sessions/{session_id}/end")
def end_study(session_id: str, db: Session = Depends(get_db),
              user: User = Depends(student_only)):
    row = sessions_svc.end_session(db, user.id, session_id)
    if row is None:
        raise HTTPException(404, "Study session not found")
    out = sessions_svc.session_out(row)
    out["daily_goal"] = streaks_svc.daily_goal_status(db, user.id)
    out["streak"] = streaks_svc.streak_info(db, user.id)
    db.commit()
    return out


class SettingsIn(BaseModel):
    timezone: str | None = Field(default=None, max_length=64)
    leaderboard_opt_in: bool | None = None
    display_mode: str | None = None
    alias: str | None = Field(default=None, max_length=60)
    show_avatar: bool | None = None
    notification_prefs: dict[str, bool] | None = None
    xp_notify_mode: str | None = None


def _settings_out(db: Session, user: User) -> dict:
    row = get_settings_row(db, user.id)
    return {"timezone": row.timezone, "leaderboard_opt_in": row.leaderboard_opt_in,
            "display_mode": row.display_mode, "alias": row.alias,
            "show_avatar": row.show_avatar,
            "notification_prefs": notif_svc.prefs(db, user.id),
            "xp_notify_mode": row.xp_notify_mode}


@router.get("/settings")
def get_settings(db: Session = Depends(get_db), user: User = Depends(student_only)):
    out = _settings_out(db, user)
    db.commit()
    return out


@router.put("/settings")
def put_settings(body: SettingsIn, db: Session = Depends(get_db),
                 user: User = Depends(student_only)):
    row = get_settings_row(db, user.id)
    data = body.model_dump(exclude_unset=True)
    if data.get("timezone") is not None:
        if not valid_timezone(data["timezone"]):
            raise HTTPException(422, "Unknown timezone")
        row.timezone = data["timezone"]
        user.timezone = data["timezone"]
    if data.get("display_mode") is not None:
        if data["display_mode"] not in ("full", "first_initial", "alias"):
            raise HTTPException(422, "display_mode must be full, first_initial or alias")
        row.display_mode = data["display_mode"]
    if data.get("xp_notify_mode") is not None:
        if data["xp_notify_mode"] not in ("threshold", "immediate", "off"):
            raise HTTPException(422, "xp_notify_mode must be threshold, immediate or off")
        row.xp_notify_mode = data["xp_notify_mode"]
    if "alias" in data:
        row.alias = (data["alias"] or "").strip() or None
    if data.get("show_avatar") is not None:
        row.show_avatar = data["show_avatar"]
    if data.get("leaderboard_opt_in") is not None:
        row.leaderboard_opt_in = data["leaderboard_opt_in"]
        profile = db.scalar(select(StudentProfile).where(
            StudentProfile.user_id == user.id))
        if profile is not None:  # keep legacy flag in sync
            profile.leaderboard_opt_in = data["leaderboard_opt_in"]
    if data.get("notification_prefs") is not None:
        unknown = set(data["notification_prefs"]) - set(notif_svc.CATEGORIES)
        if unknown:
            raise HTTPException(422, f"Unknown notification categories: {sorted(unknown)}")
        merged = notif_svc.prefs(db, user.id)
        merged.update(data["notification_prefs"])
        row.notification_prefs_json = json.dumps(merged)
    db.commit()
    return _settings_out(db, user)


# ----------------------------------------------------------------- admin ---
def _xp_config_out(c: XpConfig) -> dict:
    return {"id": c.id, "key": c.key, "points": c.points, "label": c.label,
            "description": c.description, "is_active": c.is_active}


@router.get("/admin/xp-config")
def admin_xp_config(db: Session = Depends(get_db), user: User = Depends(admin_only)):
    ensure_catalog(db)
    rows = db.scalars(select(XpConfig).order_by(XpConfig.key)).all()
    db.commit()
    return {"items": [_xp_config_out(c) for c in rows]}


class XpConfigIn(BaseModel):
    points: int | None = Field(default=None, ge=0, le=1000)
    label: str | None = Field(default=None, max_length=160)
    description: str | None = None
    is_active: bool | None = None


@router.put("/admin/xp-config/{key}")
def admin_update_xp_config(key: str, body: XpConfigIn,
                           db: Session = Depends(get_db),
                           user: User = Depends(admin_only)):
    ensure_catalog(db)
    cfg = db.scalar(select(XpConfig).where(XpConfig.key == key))
    if cfg is None:
        raise HTTPException(404, "XP config key not found")
    for field, value in body.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(cfg, field, value)
    audit(db, user, "phase05.xp_config.update", "xp_config", cfg.id,
          f"{key}={cfg.points} active={cfg.is_active}")
    db.commit()
    return _xp_config_out(cfg)


def _validate_thresholds(db: Session, changed_level: int, changed_min: int) -> None:
    rows = [(r.level, changed_min if r.level == changed_level else r.min_xp)
            for r in db.scalars(select(GamificationLevel).order_by(
                GamificationLevel.level)).all()]
    if changed_level not in [level for level, _ in rows]:
        rows.append((changed_level, changed_min))
        rows.sort()
    mins = [m for _, m in rows]
    if mins != sorted(mins) or len(set(mins)) != len(mins):
        raise HTTPException(422, "Level XP thresholds must strictly increase with level")
    if rows and rows[0][1] != 0:
        raise HTTPException(422, "Level 1 threshold must be 0 XP")


class LevelIn(BaseModel):
    level: int | None = Field(default=None, ge=1, le=100)
    name: str | None = Field(default=None, max_length=120)
    min_xp: int | None = Field(default=None, ge=0, le=1000000)
    benefits: str | None = None
    icon: str | None = Field(default=None, max_length=60)
    is_active: bool | None = None


def _level_out(r: GamificationLevel) -> dict:
    return {"id": r.id, "level": r.level, "name": r.name, "min_xp": r.min_xp,
            "benefits": r.benefits, "icon": r.icon, "is_active": r.is_active}


@router.get("/admin/levels")
def admin_levels(db: Session = Depends(get_db), user: User = Depends(admin_only)):
    ensure_catalog(db)
    rows = db.scalars(select(GamificationLevel).order_by(GamificationLevel.level)).all()
    db.commit()
    return {"items": [_level_out(r) for r in rows]}


@router.post("/admin/levels", status_code=201)
def admin_create_level(body: LevelIn, db: Session = Depends(get_db),
                       user: User = Depends(admin_only)):
    ensure_catalog(db)
    if body.level is None or body.min_xp is None or not body.name:
        raise HTTPException(422, "level, name and min_xp are required")
    if db.scalar(select(GamificationLevel).where(GamificationLevel.level == body.level)):
        raise HTTPException(409, "Level already exists")
    _validate_thresholds(db, body.level, body.min_xp)
    row = GamificationLevel(level=body.level, name=body.name, min_xp=body.min_xp,
                            benefits=body.benefits, icon=body.icon or "star")
    db.add(row)
    db.flush()
    audit(db, user, "phase05.level.create", "gamification_level", row.id,
          f"level={row.level} min_xp={row.min_xp}")
    db.commit()
    return _level_out(row)


@router.put("/admin/levels/{level}")
def admin_update_level(level: int, body: LevelIn, db: Session = Depends(get_db),
                       user: User = Depends(admin_only)):
    ensure_catalog(db)
    row = db.scalar(select(GamificationLevel).where(GamificationLevel.level == level))
    if row is None:
        raise HTTPException(404, "Level not found")
    if body.min_xp is not None:
        _validate_thresholds(db, level, body.min_xp)
        row.min_xp = body.min_xp
    for field in ("name", "benefits", "icon", "is_active"):
        value = getattr(body, field)
        if value is not None:
            setattr(row, field, value)
    audit(db, user, "phase05.level.update", "gamification_level", row.id,
          f"level={level} min_xp={row.min_xp}")
    db.commit()
    return _level_out(row)


class BadgeIn(BaseModel):
    code: str | None = Field(default=None, max_length=60)
    name: str | None = Field(default=None, max_length=120)
    description: str | None = None
    icon: str | None = Field(default=None, max_length=60)
    category: str | None = Field(default=None, max_length=40)
    condition_type: str | None = Field(default=None, max_length=60)
    condition_threshold: int | None = Field(default=None, ge=1, le=100000)
    is_active: bool | None = None


def _badge_def_out(b: Badge) -> dict:
    return {"id": b.id, "code": b.code, "name": b.name, "description": b.description,
            "icon": b.icon, "category": b.category,
            "condition_type": b.condition_type,
            "condition_threshold": b.condition_threshold, "is_active": b.is_active}


@router.get("/admin/badges")
def admin_badges(db: Session = Depends(get_db), user: User = Depends(admin_only)):
    ensure_catalog(db)
    rows = db.scalars(select(Badge).order_by(Badge.category, Badge.name)).all()
    db.commit()
    return {"items": [_badge_def_out(b) for b in rows]}


@router.post("/admin/badges", status_code=201)
def admin_create_badge(body: BadgeIn, db: Session = Depends(get_db),
                       user: User = Depends(admin_only)):
    ensure_catalog(db)
    if not body.code or not body.name or not body.description:
        raise HTTPException(422, "code, name and description are required")
    if db.scalar(select(Badge).where(Badge.code == body.code)):
        raise HTTPException(409, "Badge code already exists")
    row = Badge(code=body.code, name=body.name, description=body.description,
                icon=body.icon or "award", category=body.category or "general",
                condition_type=body.condition_type,
                condition_threshold=body.condition_threshold or 1,
                is_active=body.is_active if body.is_active is not None else True)
    db.add(row)
    db.flush()
    audit(db, user, "phase05.badge.create", "badge", row.id, row.code)
    db.commit()
    return _badge_def_out(row)


@router.put("/admin/badges/{badge_id}")
def admin_update_badge(badge_id: str, body: BadgeIn, db: Session = Depends(get_db),
                       user: User = Depends(admin_only)):
    ensure_catalog(db)
    row = db.get(Badge, badge_id)
    if row is None:
        raise HTTPException(404, "Badge not found")
    for field, value in body.model_dump(exclude_unset=True).items():
        if value is not None and field != "code":
            setattr(row, field, value)
    audit(db, user, "phase05.badge.update", "badge", row.id, row.code)
    db.commit()
    return _badge_def_out(row)


class ChallengeIn(BaseModel):
    code: str | None = Field(default=None, max_length=60)
    title: str | None = Field(default=None, max_length=200)
    description: str | None = None
    period_type: str | None = None
    metric: str | None = Field(default=None, max_length=60)
    target_count: int | None = Field(default=None, ge=1, le=100000)
    reward_xp: int | None = Field(default=None, ge=0, le=1000)
    difficulty: str | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    is_active: bool | None = None
    is_template: bool | None = None


def _challenge_def_out(c: Challenge) -> dict:
    return {"id": c.id, "code": c.code, "title": c.title,
            "description": c.description, "period_type": c.period_type,
            "metric": c.metric or c.action, "target_count": c.target_count,
            "reward_xp": c.reward_xp, "difficulty": c.difficulty,
            "starts_at": aware(c.starts_at).isoformat() if c.starts_at else None,
            "ends_at": aware(c.ends_at).isoformat() if c.ends_at else None,
            "is_active": c.is_active, "is_template": c.is_template}


def _validate_challenge(body: ChallengeIn) -> None:
    if body.period_type is not None and body.period_type not in ("DAILY", "WEEKLY", "ONE_OFF"):
        raise HTTPException(422, "period_type must be DAILY, WEEKLY or ONE_OFF")
    if body.metric is not None and body.metric not in METRICS:
        raise HTTPException(422, f"metric must be one of: {', '.join(METRICS)}")
    if body.difficulty is not None and body.difficulty not in ("EASY", "MEDIUM", "HARD"):
        raise HTTPException(422, "difficulty must be EASY, MEDIUM or HARD")
    if body.starts_at and body.ends_at and body.ends_at <= body.starts_at:
        raise HTTPException(422, "ends_at must be after starts_at")


@router.get("/admin/challenges")
def admin_challenges(db: Session = Depends(get_db), user: User = Depends(admin_only)):
    ensure_catalog(db)
    rows = db.scalars(select(Challenge).order_by(Challenge.period_type, Challenge.title)).all()
    db.commit()
    return {"items": [_challenge_def_out(c) for c in rows]}


@router.post("/admin/challenges", status_code=201)
def admin_create_challenge(body: ChallengeIn, db: Session = Depends(get_db),
                           user: User = Depends(admin_only)):
    ensure_catalog(db)
    _validate_challenge(body)
    if not body.code or not body.title or not body.description or not body.metric \
            or body.target_count is None:
        raise HTTPException(422, "code, title, description, metric and target_count are required")
    if db.scalar(select(Challenge).where(Challenge.code == body.code)):
        raise HTTPException(409, "Challenge code already exists")
    row = Challenge(code=body.code, title=body.title, description=body.description,
                    action=body.metric, metric=body.metric,
                    target_count=body.target_count,
                    reward_xp=body.reward_xp if body.reward_xp is not None else 50,
                    period_type=body.period_type or "ONE_OFF",
                    difficulty=body.difficulty or "MEDIUM",
                    starts_at=body.starts_at, ends_at=body.ends_at,
                    is_active=body.is_active if body.is_active is not None else True,
                    is_template=body.is_template or False)
    db.add(row)
    db.flush()
    audit(db, user, "phase05.challenge.create", "challenge", row.id, row.code)
    db.commit()
    return _challenge_def_out(row)


@router.put("/admin/challenges/{challenge_id}")
def admin_update_challenge(challenge_id: str, body: ChallengeIn,
                           db: Session = Depends(get_db),
                           user: User = Depends(admin_only)):
    ensure_catalog(db)
    _validate_challenge(body)
    row = db.get(Challenge, challenge_id)
    if row is None:
        raise HTTPException(404, "Challenge not found")
    for field, value in body.model_dump(exclude_unset=True).items():
        if value is not None and field != "code":
            setattr(row, field, value)
    if body.metric:
        row.action = body.metric
    audit(db, user, "phase05.challenge.update", "challenge", row.id,
          f"{row.code} active={row.is_active}")
    db.commit()
    return _challenge_def_out(row)


class RewardIn(BaseModel):
    code: str | None = Field(default=None, max_length=60)
    name: str | None = Field(default=None, max_length=160)
    description: str | None = None
    kind: str | None = None
    unlock_type: str | None = None
    unlock_value: str | None = Field(default=None, max_length=80)
    icon: str | None = Field(default=None, max_length=60)
    is_active: bool | None = None


def _reward_def_out(r: RewardDefinition) -> dict:
    return {"id": r.id, "code": r.code, "name": r.name, "description": r.description,
            "kind": r.kind, "unlock_type": r.unlock_type,
            "unlock_value": r.unlock_value, "icon": r.icon, "is_active": r.is_active}


@router.get("/admin/rewards")
def admin_rewards(db: Session = Depends(get_db), user: User = Depends(admin_only)):
    ensure_catalog(db)
    rows = db.scalars(select(RewardDefinition).order_by(RewardDefinition.kind)).all()
    db.commit()
    return {"items": [_reward_def_out(r) for r in rows]}


@router.post("/admin/rewards", status_code=201)
def admin_create_reward(body: RewardIn, db: Session = Depends(get_db),
                        user: User = Depends(admin_only)):
    ensure_catalog(db)
    if not body.code or not body.name or not body.description \
            or body.kind not in ("FRAME", "TITLE", "CERTIFICATE") \
            or body.unlock_type not in ("level", "path_completed", "course_completed", "badge"):
        raise HTTPException(422, "code, name, description, valid kind and unlock_type are required")
    if db.scalar(select(RewardDefinition).where(RewardDefinition.code == body.code)):
        raise HTTPException(409, "Reward code already exists")
    row = RewardDefinition(code=body.code, name=body.name, description=body.description,
                           kind=body.kind, unlock_type=body.unlock_type,
                           unlock_value=body.unlock_value, icon=body.icon or "award",
                           is_active=body.is_active if body.is_active is not None else True)
    db.add(row)
    db.flush()
    audit(db, user, "phase05.reward.create", "reward_definition", row.id, row.code)
    db.commit()
    return _reward_def_out(row)


@router.put("/admin/rewards/{reward_id}")
def admin_update_reward(reward_id: str, body: RewardIn, db: Session = Depends(get_db),
                        user: User = Depends(admin_only)):
    ensure_catalog(db)
    row = db.get(RewardDefinition, reward_id)
    if row is None:
        raise HTTPException(404, "Reward not found")
    for field, value in body.model_dump(exclude_unset=True).items():
        if value is not None and field != "code":
            setattr(row, field, value)
    audit(db, user, "phase05.reward.update", "reward_definition", row.id, row.code)
    db.commit()
    return _reward_def_out(row)


@router.get("/admin/activity")
def admin_activity(page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200),
                   action: str | None = None,
                   db: Session = Depends(get_db), user: User = Depends(admin_only)):
    """XP ledger review (read-only; admins cannot grant XP here either)."""
    ensure_catalog(db)
    stmt = select(XpEvent).order_by(XpEvent.created_at.desc())
    count_stmt = select(func.count()).select_from(XpEvent)
    if action:
        stmt = stmt.where(XpEvent.action == action)
        count_stmt = count_stmt.where(XpEvent.action == action)
    total = int(db.scalar(count_stmt) or 0)
    rows = db.scalars(stmt.offset((page - 1) * page_size).limit(page_size)).all()
    db.commit()
    return {"items": [{"id": e.id, "student_id": e.student_id, "action": e.action,
                       "points": e.points, "detail": e.detail, "category": e.category,
                       "source_type": e.source_type, "source_id": e.source_id,
                       "created_at": aware(e.created_at).isoformat()} for e in rows],
            "total": total, "page": page, "page_size": page_size}


@router.get("/admin/analytics")
def admin_analytics(db: Session = Depends(get_db), user: User = Depends(admin_only)):
    ensure_catalog(db)
    now = datetime.now(timezone.utc)
    since_7d, since_30d = now - timedelta(days=7), now - timedelta(days=30)

    def xp_since(start):
        return int(db.scalar(select(func.coalesce(func.sum(XpEvent.points), 0))
                             .where(XpEvent.created_at >= start)) or 0)

    def active_students(start):
        return int(db.scalar(select(func.count(func.distinct(XpEvent.student_id)))
                             .where(XpEvent.created_at >= start)) or 0)

    by_action = {a: {"events": int(n), "xp": int(x)} for a, n, x in db.execute(
        select(XpEvent.action, func.count(), func.sum(XpEvent.points))
        .group_by(XpEvent.action)).all()}
    db.commit()
    return {
        "total_xp_awarded": xp_since(datetime(2000, 1, 1, tzinfo=timezone.utc)),
        "xp_7d": xp_since(since_7d), "xp_30d": xp_since(since_30d),
        "active_students_7d": active_students(since_7d),
        "active_students_30d": active_students(since_30d),
        "badges_awarded": int(db.scalar(select(func.count()).select_from(StudentBadge)) or 0),
        "rewards_awarded": int(db.scalar(select(func.count()).select_from(StudentReward)) or 0),
        "by_action": by_action,
        "audit_events": int(db.scalar(select(func.count()).select_from(AuditLog).where(
            AuditLog.action.like("phase05.%"))) or 0),
    }
