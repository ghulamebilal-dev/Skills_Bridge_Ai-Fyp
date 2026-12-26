"""Phase 2 shared services: gamification ledger, activity events, baseline
recommendations, in-app rate limiting.

Gamification rules (transparent, documented in docs/GAMIFICATION.md):
  lesson_complete 20 XP | course_enroll 10 | course_complete 100
  assessment_submit 30  | assessment_pass_bonus 20 | booking_complete 25
  trial_complete 15     | goal_complete 40 | mentorship_session 25
Every award carries a unique idempotency key, so the same real-world action
can never pay out twice. There is no XP loss and no streak punishment:
missing days simply pause a streak, they never remove XP or badges.
"""
import json
import hashlib
import math
import time as time_mod
import uuid
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from ipaddress import ip_address, ip_network

from fastapi import HTTPException, Request
import redis
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.audit import notify
from app.core.config import get_settings
from app.db.models import TeacherProfile, TeacherService, User, VerificationStatus
from app.db.models_phase2 import (Badge, Challenge, ChallengeCompletion,
                                  LearningActivityEvent, RecommendationResult,
                                  StudentBadge, XpEvent)

XP_RULES = {
    "lesson_complete": 20, "course_enroll": 10, "course_complete": 100,
    "assessment_submit": 30, "assessment_pass_bonus": 20,
    "booking_complete": 25, "trial_complete": 15, "goal_complete": 40,
    "mentorship_session": 25, "challenge_reward": 0,  # amount from challenge
}

BADGE_DEFS = [
    ("first_lesson", "First Steps", "Complete your first lesson.", "footprints"),
    ("course_finisher", "Course Finisher", "Complete every lesson in a course.", "graduation-cap"),
    ("assessment_ace", "Assessment Ace", "Score 80% or more on an assessment.", "target"),
    ("streak_3", "3-Day Streak", "Learn on 3 consecutive days.", "flame"),
    ("streak_7", "7-Day Streak", "Learn on 7 consecutive days.", "flame"),
    ("xp_500", "500 XP Club", "Earn 500 total XP.", "star"),
    ("goal_setter", "Goal Setter", "Create your first learning goal.", "flag"),
    ("researcher", "Research Explorer", "Start a research mentorship.", "microscope"),
]

CHALLENGE_DEFS = [
    ("lessons_5", "Lesson Sprint", "Complete 5 lessons.", "lesson_complete", 5, 50),
    ("assessments_3", "Quiz Trio", "Submit 3 assessments.", "assessment_submit", 3, 60),
    ("bookings_2", "Session Starter", "Complete 2 booked sessions.", "booking_complete", 2, 50),
]


def ensure_gamification_catalog(db: Session) -> None:
    for code, name, desc, icon in BADGE_DEFS:
        if not db.scalar(select(Badge).where(Badge.code == code)):
            db.add(Badge(code=code, name=name, description=desc, icon=icon))
    for code, title, desc, action, target, reward in CHALLENGE_DEFS:
        if not db.scalar(select(Challenge).where(Challenge.code == code)):
            db.add(Challenge(code=code, title=title, description=desc, action=action,
                             target_count=target, reward_xp=reward))
    db.flush()


def log_activity(db: Session, student_id: str, event_type: str,
                 entity_type: str | None = None, entity_id: str | None = None,
                 metadata: dict | None = None) -> None:
    db.add(LearningActivityEvent(
        student_id=student_id, event_type=event_type, entity_type=entity_type,
        entity_id=entity_id,
        metadata_json=json.dumps(metadata) if metadata else None))


def total_xp(db: Session, student_id: str) -> int:
    return int(db.scalar(select(func.coalesce(func.sum(XpEvent.points), 0))
                         .where(XpEvent.student_id == student_id)) or 0)


def level_for_xp(xp: int) -> dict:
    """Level n starts at 100*(n-1)^2 XP (L1=0, L2=100, L3=400, L4=900...)."""
    level = int(math.sqrt(xp / 100)) + 1 if xp > 0 else 1
    floor = 100 * (level - 1) ** 2
    ceiling = 100 * level ** 2
    return {"level": level, "xp": xp, "level_floor_xp": floor,
            "next_level_xp": ceiling,
            "progress_percent": round(100 * (xp - floor) / max(1, ceiling - floor), 1)}


def award_xp(db: Session, student_id: str, action: str, idempotency_key: str,
             detail: str | None = None, points: int | None = None,
             category: str | None = None, source_type: str | None = None,
             source_id: str | None = None) -> bool:
    """Returns True if XP was newly awarded, False if this exact action had
    already paid out (duplicate/retry/replay). Caller commits.

    Phase 05: points read the admin XP config (defaults equal the legacy
    XP_RULES values), meaningful actions record daily activity, and
    post-award evaluation delegates to the Phase 05 services."""
    if points is not None:
        pts = points
    else:
        try:
            from app.modules.phase05.catalog import ensure_catalog, xp_points
            ensure_catalog(db)
            pts = xp_points(db, action, XP_RULES.get(action, 0))
        except Exception:  # pre-Phase-05 schema: legacy values still apply
            pts = XP_RULES.get(action, 0)
    if pts <= 0:
        return False
    existing = db.scalar(select(XpEvent).where(XpEvent.idempotency_key == idempotency_key))
    if existing:
        return False
    try:
        # SAVEPOINT: a concurrent duplicate must roll back only this insert,
        # never the caller's whole transaction (lesson progress, attempt
        # submission, enrollment...).
        with db.begin_nested():
            db.add(XpEvent(student_id=student_id, action=action, points=pts,
                           idempotency_key=idempotency_key, detail=detail,
                           category=category, source_type=source_type,
                           source_id=source_id))
            db.flush()
    except IntegrityError:  # concurrent duplicate — DB unique key wins
        return False
    try:
        from app.modules.phase05.streaks import (MEANINGFUL_XP_ACTIONS,
                                                 record_daily_activity)
        if action in MEANINGFUL_XP_ACTIONS:
            record_daily_activity(db, student_id, source=action, evaluate=False)
    except Exception:
        pass  # daily-activity tracking must never break the awarding flow
    _check_badges_and_challenges(db, student_id)
    try:
        from app.modules.phase05.xp import evaluate_all
        evaluate_all(db, student_id)
    except Exception:
        pass  # Phase 05 evaluation is idempotent and re-runs on next read
    return True


def _grant_badge(db: Session, student_id: str, code: str) -> None:
    badge = db.scalar(select(Badge).where(Badge.code == code))
    if not badge:
        return
    if db.scalar(select(StudentBadge).where(StudentBadge.student_id == student_id,
                                            StudentBadge.badge_id == badge.id)):
        return
    try:
        with db.begin_nested():
            db.add(StudentBadge(student_id=student_id, badge_id=badge.id))
            db.flush()
    except IntegrityError:
        return  # concurrent grant won; badge already awarded once
    try:
        from app.modules.phase05.notifications import notify_once
        notify_once(db, student_id, "badge", f"badge:{badge.code}",
                    f"Badge earned: {badge.name}", badge.description)
    except Exception:
        notify(db, student_id, "achievement", f"Badge earned: {badge.name}",
               badge.description, "/gamification")


def current_streak(db: Session, student_id: str) -> int:
    """Consecutive UTC days with learning activity ending today or yesterday.
    A break resets the count to the new run — XP/badges are never removed."""
    rows = db.scalars(select(LearningActivityEvent.created_at)
                      .where(LearningActivityEvent.student_id == student_id)).all()
    days = {r.date() for r in rows}
    today = datetime.now(timezone.utc).date()
    cursor = today if today in days else today - timedelta(days=1)
    streak = 0
    while cursor in days:
        streak += 1
        cursor -= timedelta(days=1)
    return streak


def _check_badges_and_challenges(db: Session, student_id: str) -> None:
    ensure_gamification_catalog(db)
    counts = dict(db.execute(
        select(XpEvent.action, func.count()).where(XpEvent.student_id == student_id)
        .group_by(XpEvent.action)).all())
    if counts.get("lesson_complete", 0) >= 1:
        _grant_badge(db, student_id, "first_lesson")
    if counts.get("course_complete", 0) >= 1:
        _grant_badge(db, student_id, "course_finisher")
    if counts.get("assessment_pass_bonus", 0) >= 1:
        _grant_badge(db, student_id, "assessment_ace")
    if total_xp(db, student_id) >= 500:
        _grant_badge(db, student_id, "xp_500")
    streak = current_streak(db, student_id)
    if streak >= 3:
        _grant_badge(db, student_id, "streak_3")
    if streak >= 7:
        _grant_badge(db, student_id, "streak_7")
    for challenge in db.scalars(select(Challenge).where(Challenge.is_active.is_(True))).all():
        if counts.get(challenge.action, 0) < challenge.target_count:
            continue
        if db.scalar(select(ChallengeCompletion).where(
                ChallengeCompletion.student_id == student_id,
                ChallengeCompletion.challenge_id == challenge.id)):
            continue
        try:
            with db.begin_nested():
                db.add(ChallengeCompletion(student_id=student_id,
                                           challenge_id=challenge.id))
                db.flush()
        except IntegrityError:
            continue
        notify(db, student_id, "achievement", f"Challenge complete: {challenge.title}",
               f"You earned {challenge.reward_xp} bonus XP.", "/gamification")
        award_xp(db, student_id, "challenge_reward",
                 f"challenge:{challenge.id}:{student_id}",
                 detail=challenge.title, points=challenge.reward_xp)


# ------------------------------------------------------------- rate limit ---
_hits: dict[str, deque] = defaultdict(deque)
_REDIS_RATE_LIMIT_SCRIPT = """
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', ARGV[1])
local count = redis.call('ZCARD', KEYS[1])
if count >= tonumber(ARGV[4]) then return 0 end
redis.call('ZADD', KEYS[1], ARGV[2], ARGV[3])
redis.call('PEXPIRE', KEYS[1], ARGV[5])
return 1
"""


@lru_cache(maxsize=8)
def _rate_limit_redis(url: str):
    return redis.Redis.from_url(url, socket_connect_timeout=0.25,
                                socket_timeout=0.25, decode_responses=True)


def client_ip(request: Request) -> str:
    """Client IP for rate limits and audit metadata.

    X-Forwarded-For is honored only when the direct peer is listed in
    TRUSTED_PROXY_IPS (exact IP/CIDR, e.g. the reverse proxy). The right-most
    hop is used because a trusted proxy appends the address it observed, so
    a client-supplied spoofed prefix is ignored.
    """
    host = request.client.host if request.client else "unknown"
    raw = str(getattr(get_settings(), "trusted_proxy_ips", "") or "").strip()
    xff = request.headers.get("x-forwarded-for", "")
    if not raw or not xff:
        return host
    trusted = False
    for entry in (e.strip() for e in raw.split(",") if e.strip()):
        if entry == host:
            trusted = True
            break
        try:
            if "/" in entry:
                if ip_address(host) in ip_network(entry, strict=False):
                    trusted = True
                    break
            elif ip_address(host) == ip_address(entry):
                trusted = True
                break
        except ValueError:
            continue
    if not trusted:
        return host
    parts = [p.strip() for p in xff.split(",") if p.strip()]
    if not parts:
        return host
    try:
        return str(ip_address(parts[-1]))
    except ValueError:
        return host


def rate_limit(bucket: str, limit: int | None = None, window_seconds: int = 60,
               key_from_body: str | None = None):
    """Shared Redis sliding-window limits in production; local memory in dev.

    Sensitive payload identifiers are hashed and combined with the client IP,
    limiting repeated attempts without storing raw emails or OTP challenges.
    """
    async def _check(request: Request) -> None:
        from app.core.security import decode_access_token
        max_hits = limit or get_settings().rate_limit_per_minute
        # Key by authenticated user id (decoded subject), never by raw
        # header text — junk Authorization headers must not mint buckets.
        auth = request.headers.get("authorization", "")
        token = auth[7:] if auth.lower().startswith("bearer ") else \
            (request.cookies.get("access_token") if not auth else "")
        payload = decode_access_token(token) if token else None
        identity = payload["sub"] if payload else client_ip(request)
        if key_from_body:
            try:
                body = await request.json()
            except Exception:
                body = {}
            value = body.get(key_from_body) if isinstance(body, dict) else None
            if isinstance(value, str) and value:
                digest = hashlib.sha256(value.strip().lower().encode()).hexdigest()[:24]
                identity = f"{identity}:{digest}"
        key = f"{bucket}:{identity}"
        settings = get_settings()
        if settings.environment not in ("development", "test"):
            now_ms = int(time_mod.time() * 1000)
            window_ms = window_seconds * 1000
            redis_key = f"skillbridge:rate:{bucket}:{hashlib.sha256(identity.encode()).hexdigest()}"
            try:
                allowed = _rate_limit_redis(settings.redis_url).eval(
                    _REDIS_RATE_LIMIT_SCRIPT, 1, redis_key,
                    now_ms - window_ms, now_ms,
                    f"{now_ms}:{uuid.uuid4().hex}", max_hits, window_ms)
            except redis.RedisError as exc:
                raise HTTPException(503, "Rate limiting service is unavailable") from exc
            if not allowed:
                raise HTTPException(429, "Too many requests — please wait a moment and try again")
            return
        now = time_mod.monotonic()
        # Evict stale buckets so the dict cannot grow without bound.
        if len(_hits) > 10000:
            for stale in [k for k, v in _hits.items()
                          if not v or v[-1] < now - window_seconds]:
                _hits.pop(stale, None)
        dq = _hits[key]
        while dq and dq[0] < now - window_seconds:
            dq.popleft()
        if len(dq) >= max_hits:
            raise HTTPException(429, "Too many requests — please wait a moment and try again")
        dq.append(now)
    return _check


# ------------------------------------------------- baseline recommendations ---
def baseline_teacher_recommendations(db: Session, student: User, limit: int = 6) -> list[dict]:
    """Transparent rule-based ranking — NOT machine learning. Every result
    carries the human-readable reasons that produced its score."""
    profile = student.student_profile
    interests: list[str] = []
    if profile and profile.subjects_interests:
        try:
            interests = [str(x).lower() for x in json.loads(profile.subjects_interests)]
        except (ValueError, TypeError):
            interests = []
    level = profile.academic_level if profile else None
    budget_max = profile.budget_max_pkr if profile else None
    language = (profile.preferred_language or "").lower() if profile else ""

    teachers = db.scalars(select(TeacherProfile).where(
        TeacherProfile.verification_status == VerificationStatus.VERIFIED)).all()
    scored = []
    for t in teachers:
        if t.user.status.value != "ACTIVE":
            continue
        score, reasons = 0.0, []
        subjects = [ts.subject.name for ts in t.subjects]
        matched = [s for s in subjects if s.lower() in interests]
        if matched:
            score += 3 * len(matched)
            reasons.append(f"Teaches your interest: {', '.join(matched)}")
        if level and level in [tl.level.code for tl in t.levels]:
            score += 2
            reasons.append(f"Teaches at your level ({level.replace('_', '/')})")
        approved = [s for s in t.services if s.status.value == "APPROVED"]
        prices = [s.price_pkr for s in approved]
        if budget_max and prices and min(prices) <= budget_max:
            score += 1.5
            reasons.append(f"Has sessions within your PKR {budget_max:,} budget")
        if language and language in (t.languages or "").lower():
            score += 1
            reasons.append(f"Teaches in {profile.preferred_language}")
        if t.rating_count:
            score += min(2.0, t.rating_avg / 2.5)
            reasons.append(f"Rated {t.rating_avg:.1f} by {t.rating_count} students")
        if t.trial_available:
            score += 0.5
            reasons.append("Offers a free trial")
        if not reasons:
            reasons.append("Verified teacher on SkillBridge")
        scored.append((score, t, reasons))
    scored.sort(key=lambda x: -x[0])
    out = []
    for score, t, reasons in scored[:limit]:
        db.add(RecommendationResult(student_id=student.id, kind="teacher", entity_id=t.id,
                                    score=round(score, 2), reason="; ".join(reasons),
                                    method="baseline_rules"))
        out.append({"teacher_id": t.id, "full_name": t.user.full_name,
                    "headline": t.headline, "rating_avg": round(t.rating_avg, 2),
                    "subjects": [ts.subject.name for ts in t.subjects],
                    "score": round(score, 2), "reasons": reasons,
                    "method": "baseline_rules (not machine learning)"})
    return out
