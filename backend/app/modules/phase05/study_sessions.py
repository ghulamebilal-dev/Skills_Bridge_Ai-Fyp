"""Study sessions with server-side duration.

Rules (documented): start/heartbeat/end all use server timestamps; the
client cannot supply a duration. Duration = min(elapsed since start,
heartbeat span + 2-minute grace), capped at 4 hours. A session is valid
(counts for streak/daily goal/challenges) when duration >= 10 minutes
with at least 2 heartbeats, or elapsed >= 10 minutes with a heartbeat in
the last 2 minutes before ending.
"""
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models_phase05 import StudySession
from app.modules.phase05.common import aware

GRACE = timedelta(minutes=2)
MAX_DURATION = timedelta(hours=4)
MIN_VALID_MINUTES = 10


def start_session(db: Session, student_id: str, subject: str | None = None,
                  now: datetime | None = None) -> StudySession:
    now = now or datetime.now(timezone.utc)
    # One active session per student: expire any stale one first.
    for stale in db.scalars(select(StudySession).where(
            StudySession.student_id == student_id,
            StudySession.status == "ACTIVE")).all():
        _finish(db, stale, now, expired=True)
    row = StudySession(student_id=student_id, subject=subject, status="ACTIVE",
                       started_at=now, last_heartbeat_at=now, heartbeat_count=1)
    db.add(row)
    db.flush()
    return row


def heartbeat(db: Session, student_id: str, session_id: str,
              now: datetime | None = None) -> StudySession | None:
    row = db.scalar(select(StudySession).where(
        StudySession.id == session_id, StudySession.student_id == student_id))
    if row is None or row.status != "ACTIVE":
        return None
    row.last_heartbeat_at = now or datetime.now(timezone.utc)
    row.heartbeat_count += 1
    db.flush()
    return row


def _finish(db: Session, row: StudySession, now: datetime,
            expired: bool = False) -> StudySession:
    started, last = aware(row.started_at), aware(row.last_heartbeat_at)
    elapsed = now - started
    heartbeat_span = (last - started) + GRACE
    duration = min(elapsed, heartbeat_span, MAX_DURATION)
    minutes = max(0, int(duration.total_seconds() // 60))
    valid = minutes >= MIN_VALID_MINUTES and (
        row.heartbeat_count >= 2 or (now - last) <= GRACE)
    row.status = "EXPIRED" if expired else "ENDED"
    row.ended_at = now
    row.duration_minutes = minutes
    row.is_valid = valid
    db.flush()
    if valid:
        from app.modules.phase05.streaks import record_daily_activity
        record_daily_activity(db, row.student_id, minutes=minutes,
                              source="study_session", now=now)
    return row


def end_session(db: Session, student_id: str, session_id: str,
                now: datetime | None = None) -> StudySession | None:
    row = db.scalar(select(StudySession).where(
        StudySession.id == session_id, StudySession.student_id == student_id))
    if row is None:
        return None
    if row.status != "ACTIVE":
        return row  # idempotent end
    return _finish(db, row, now or datetime.now(timezone.utc))


def session_out(row: StudySession) -> dict:
    return {"id": row.id, "subject": row.subject, "status": row.status,
            "started_at": aware(row.started_at).isoformat(),
            "last_heartbeat_at": aware(row.last_heartbeat_at).isoformat(),
            "heartbeat_count": row.heartbeat_count,
            "ended_at": aware(row.ended_at).isoformat() if row.ended_at else None,
            "duration_minutes": row.duration_minutes, "is_valid": row.is_valid}
