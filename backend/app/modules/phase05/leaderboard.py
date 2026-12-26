"""Leaderboard: opt-in only, public fields only.

Windows: global (all-time), weekly, monthly, subject (XP category tag),
peers (same academic level from onboarding/profile, fallback same goal).
Rank is computed from ledger sums in the window; rank change compares
against the previous equivalent window computed directly, and a snapshot
row is written on fetch. The requesting student's own rank is always
returned privately even when they have not opted in.
"""
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import AccountStatus, Role, StudentProfile, User
from app.db.models_phase03 import StudentOnboarding
from app.db.models_phase05 import (LeaderboardSnapshot,
                                   StudentGamificationSettings)
from app.db.models_phase2 import StudentBadge, XpEvent
from app.modules.phase05.common import get_settings_row
from app.modules.phase05.levels import level_for_total
from app.modules.phase05.notifications import notify_once
from app.modules.phase05.rewards import equipped

WINDOWS = ("global", "weekly", "monthly", "subject", "peers")


def _window_bounds(window: str, now: datetime):
    """(period_key, start, end, prev_start, prev_end); None bounds = all time."""
    if window in ("global", "subject", "peers"):
        return "all", None, None, None, None
    if window == "weekly":
        monday = (now - timedelta(days=now.weekday())).replace(
            hour=0, minute=0, second=0, microsecond=0)
        iso = now.isocalendar()
        return (f"{iso[0]}-W{iso[1]:02d}", monday, monday + timedelta(days=7),
                monday - timedelta(days=7), monday)
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    prev_end = start
    prev_start = (start - timedelta(days=1)).replace(day=1)
    next_start = (start + timedelta(days=32)).replace(day=1)
    return start.strftime("%Y-%m"), start, next_start, prev_start, prev_end


def _peer_ids(db: Session, student_id: str) -> set[str] | None:
    onboarding = db.scalar(select(StudentOnboarding).where(
        StudentOnboarding.user_id == student_id))
    profile = db.scalar(select(StudentProfile).where(
        StudentProfile.user_id == student_id))
    level = (onboarding.academic_level if onboarding else None) or \
        (profile.academic_level if profile else None)
    if level:
        ids = {r.user_id for r in db.scalars(select(StudentProfile).where(
            StudentProfile.academic_level == level)).all()}
        ids |= {r.user_id for r in db.scalars(select(StudentOnboarding).where(
            StudentOnboarding.academic_level == level)).all()}
        return ids | {student_id}
    goals = profile.goals if profile else None
    if goals:
        return {r.user_id for r in db.scalars(select(StudentProfile).where(
            StudentProfile.goals == goals)).all()} | {student_id}
    return None  # no peer signal: fall back to everyone


def _scores(db: Session, start, end, subject: str | None,
            peer_ids: set[str] | None) -> list[tuple[str, int]]:
    stmt = select(XpEvent.student_id, func.sum(XpEvent.points)).group_by(XpEvent.student_id)
    if start is not None:
        stmt = stmt.where(XpEvent.created_at >= start, XpEvent.created_at < end)
    if subject:
        stmt = stmt.where(XpEvent.category == subject)
    rows = [(sid, int(xp)) for sid, xp in db.execute(stmt).all()]
    if peer_ids is not None:
        rows = [(sid, xp) for sid, xp in rows if sid in peer_ids]
    rows.sort(key=lambda r: (-r[1], r[0]))
    return rows


def _display_name(user: User, settings: StudentGamificationSettings | None) -> str:
    mode = settings.display_mode if settings else "first_initial"
    if mode == "alias" and settings and settings.alias:
        return settings.alias
    if mode == "full":
        return user.full_name
    parts = user.full_name.split()
    if len(parts) > 1:
        return f"{parts[0]} {parts[-1][0].upper()}."
    return parts[0] if parts else "Student"


def leaderboard(db: Session, student_id: str, window: str = "global",
                subject: str | None = None, page: int = 1, page_size: int = 20,
                now: datetime | None = None) -> dict:
    if window not in WINDOWS:
        window = "global"
    now = now or datetime.now(timezone.utc)
    period_key, start, end, prev_start, prev_end = _window_bounds(window, now)
    subject_filter = subject if window == "subject" else None
    peer_ids = _peer_ids(db, student_id) if window == "peers" else None
    scores = _scores(db, start, end, subject_filter, peer_ids)
    prev_scores = _scores(db, prev_start, prev_end, subject_filter, peer_ids) \
        if prev_start is not None else []
    prev_rank = {sid: i + 1 for i, (sid, _) in enumerate(prev_scores)}

    settings_by_id = {s.student_id: s for s in db.scalars(
        select(StudentGamificationSettings)).all()}
    profiles = {p.user_id: p for p in db.scalars(select(StudentProfile)).all()}

    def opted_in(sid: str) -> bool:
        s = settings_by_id.get(sid)
        if s is not None:
            return s.leaderboard_opt_in
        p = profiles.get(sid)
        return bool(p and p.leaderboard_opt_in)

    # Public list: opted-in active students only, ranked among themselves
    # by window XP. Own rank uses the same public ranking when opted in,
    # otherwise a private rank among all students in the window.
    public = [(sid, xp) for sid, xp in scores
              if opted_in(sid)
              and (u := db.get(User, sid)) is not None
              and u.role == Role.STUDENT and u.status == AccountStatus.ACTIVE
              and not (profiles.get(sid) and profiles[sid].calm_mode)]
    total = len(public)
    page = max(1, page)
    page_size = min(100, max(1, page_size))
    items = []
    for index, (sid, xp) in enumerate(public):
        rank = index + 1
        if not ((page - 1) * page_size < rank <= page * page_size):
            continue
        user = db.get(User, sid)
        s = settings_by_id.get(sid)
        total_xp_all = int(db.scalar(select(func.coalesce(func.sum(XpEvent.points), 0))
                                     .where(XpEvent.student_id == sid)) or 0)
        items.append({
            "rank": rank, "display_name": _display_name(user, s),
            "xp": xp, "level": level_for_total(db, total_xp_all)["level"],
            "badges_count": int(db.scalar(select(func.count()).select_from(StudentBadge)
                                          .where(StudentBadge.student_id == sid)) or 0),
            "avatar_key": user.avatar_key if (s and s.show_avatar) else None,
            "equipped": equipped(db, sid),
            "is_you": sid == student_id,
            "rank_change": (prev_rank[sid] - rank) if sid in prev_rank else None,
        })
    my_public_rank = next((i + 1 for i, (sid, _) in enumerate(public)
                           if sid == student_id), None)
    my_xp = next((xp for sid, xp in scores if sid == student_id), 0)
    my_rank = my_public_rank or (next((i + 1 for i, (sid, _) in enumerate(scores)
                                       if sid == student_id), None))
    # Snapshot + top-10 entry notification (once per window/period).
    if my_rank is not None:
        snap = db.scalar(select(LeaderboardSnapshot).where(
            LeaderboardSnapshot.student_id == student_id,
            LeaderboardSnapshot.window == window,
            LeaderboardSnapshot.period_key == period_key,
            LeaderboardSnapshot.subject == (subject_filter or "")))
        if snap is None:
            try:
                with db.begin_nested():
                    db.add(LeaderboardSnapshot(
                        student_id=student_id, window=window, period_key=period_key,
                        subject=subject_filter or "", rank=my_rank, xp=my_xp))
                    db.flush()
            except IntegrityError:
                pass
        else:
            snap.rank, snap.xp = my_rank, my_xp
        if my_public_rank is not None and my_public_rank <= 10:
            notify_once(db, student_id, "leaderboard",
                        f"top10:{window}:{period_key}:{subject_filter or ''}",
                        "Top 10 on the leaderboard",
                        f"You are ranked #{my_public_rank} ({window}).")
    my_settings = get_settings_row(db, student_id)
    return {
        "window": window, "subject": subject_filter, "period_key": period_key,
        "items": items, "total": total, "page": page, "page_size": page_size,
        "pages": max(1, (total + page_size - 1) // page_size),
        "you": {"rank": my_rank, "public_rank": my_public_rank, "xp": my_xp,
                "opted_in": my_settings.leaderboard_opt_in,
                "rank_change": (prev_rank[student_id] - my_rank)
                               if my_rank and student_id in prev_rank else None},
        "note": "Only students who opted in are listed. Your own rank is always shown to you privately.",
    }
