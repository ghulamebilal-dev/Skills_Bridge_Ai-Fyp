"""Phase 05 gamification tables.

Single source of truth: the append-only ``xp_events`` ledger (Phase 2,
extended with category/source columns). ``StudentGamificationAccount``
holds only a cached total/level that is reconciled against the ledger sum
on every award and on dashboard reads; it can never diverge silently.
"""
import uuid
from datetime import date, datetime, timezone

from sqlalchemy import (Boolean, Date, DateTime, Float, ForeignKey, Index,
                        Integer, String, Text, UniqueConstraint, text)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.now(timezone.utc)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now, nullable=False)


class XpConfig(Base, TimestampMixin):
    """Admin-editable XP values. Defaults seeded idempotently; the ledger
    stores the points actually awarded, so later config edits never
    rewrite history."""
    __tablename__ = "xp_configs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    key: Mapped[str] = mapped_column(String(60), unique=True, index=True, nullable=False)
    points: Mapped[int] = mapped_column(Integer, nullable=False)
    label: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True,
                                            server_default=text("true"), nullable=False)


class GamificationLevel(Base, TimestampMixin):
    __tablename__ = "gamification_levels"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    level: Mapped[int] = mapped_column(Integer, unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    min_xp: Mapped[int] = mapped_column(Integer, nullable=False)
    benefits: Mapped[str | None] = mapped_column(Text)
    icon: Mapped[str] = mapped_column(String(60), default="star", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True,
                                            server_default=text("true"), nullable=False)


class StudentGamificationAccount(Base, TimestampMixin):
    """Cached projection of the ledger (total_xp/current_level) plus streak
    freeze bank. Reconciled to SUM(xp_events.points) on every award."""
    __tablename__ = "student_gamification_accounts"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"),
                                            unique=True, index=True, nullable=False)
    total_xp: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    current_level: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    streak_freezes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    freezes_earned_total: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class LevelUpRecord(Base, TimestampMixin):
    """One row per (student, level) ever reached: level-up notification and
    reward unlock fire exactly once per level."""
    __tablename__ = "level_up_records"
    __table_args__ = (UniqueConstraint("student_id", "level", name="uq_level_up_student_level"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"),
                                            index=True, nullable=False)
    level: Mapped[int] = mapped_column(Integer, nullable=False)
    total_xp_at: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class StudentGamificationSettings(Base, TimestampMixin):
    """Per-student timezone, leaderboard privacy and notification prefs.

    Leaderboard is opt-in (default False). ``leaderboard_opt_in`` is kept in
    sync with the legacy StudentProfile flag so older endpoints agree.
    Notification prefs JSON: {category: bool} for xp/level/badge/
    challenge/streak/leaderboard; xp_notify_mode: threshold|immediate|off.
    """
    __tablename__ = "student_gamification_settings"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"),
                                            unique=True, index=True, nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Karachi",
                                          server_default="Asia/Karachi", nullable=False)
    leaderboard_opt_in: Mapped[bool] = mapped_column(Boolean, default=False,
                                                     server_default=text("false"), nullable=False)
    display_mode: Mapped[str] = mapped_column(String(20), default="first_initial",
                                              server_default="first_initial", nullable=False)
    alias: Mapped[str | None] = mapped_column(String(60))
    show_avatar: Mapped[bool] = mapped_column(Boolean, default=False,
                                              server_default=text("false"), nullable=False)
    notification_prefs_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    xp_notify_mode: Mapped[str] = mapped_column(String(20), default="threshold",
                                                server_default="threshold", nullable=False)


class DailyActivity(Base, TimestampMixin):
    """One row per student per LOCAL date with meaningful learning activity
    (lesson/milestone/assessment/course completion, study session >=10min).
    Login alone never creates a row. freeze_used marks a missed day covered
    by a banked streak freeze."""
    __tablename__ = "daily_activities"
    __table_args__ = (UniqueConstraint("student_id", "local_date",
                                       name="uq_daily_activity_student_date"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"),
                                            index=True, nullable=False)
    local_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    activity_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    minutes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    freeze_used: Mapped[bool] = mapped_column(Boolean, default=False,
                                              server_default=text("false"), nullable=False)
    source: Mapped[str | None] = mapped_column(String(60))


class StudySession(Base, TimestampMixin):
    """Server-timestamped study session. The client only sends heartbeats;
    duration is computed server-side (see study_sessions service)."""
    __tablename__ = "study_sessions"
    __table_args__ = (Index("ix_study_session_student_status", "student_id", "status"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"),
                                            index=True, nullable=False)
    subject: Mapped[str | None] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", index=True,
                                        nullable=False)  # ACTIVE|ENDED|EXPIRED
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    last_heartbeat_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    heartbeat_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_minutes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_valid: Mapped[bool] = mapped_column(Boolean, default=False,
                                           server_default=text("false"), nullable=False)


class ChallengeProgress(Base, TimestampMixin):
    """Per-student instance of a challenge for one period. period_key is
    the local date (DAILY), ISO year-week (WEEKLY) or 'once' (ONE_OFF)."""
    __tablename__ = "challenge_progress"
    __table_args__ = (UniqueConstraint("student_id", "challenge_id", "period_key",
                                       name="uq_challenge_progress_student_challenge_period"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"),
                                            index=True, nullable=False)
    challenge_id: Mapped[str] = mapped_column(ForeignKey("challenges.id", ondelete="CASCADE"),
                                              index=True, nullable=False)
    period_key: Mapped[str] = mapped_column(String(20), nullable=False)
    progress: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", index=True,
                                        nullable=False)  # ACTIVE|COMPLETED|EXPIRED
    window_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    window_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    xp_awarded: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    challenge = relationship("Challenge")


class RewardDefinition(Base, TimestampMixin):
    __tablename__ = "reward_definitions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    code: Mapped[str] = mapped_column(String(60), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)  # FRAME|TITLE|CERTIFICATE
    unlock_type: Mapped[str] = mapped_column(String(40), nullable=False)
    # level|path_completed|course_completed|badge
    unlock_value: Mapped[str | None] = mapped_column(String(80))
    icon: Mapped[str] = mapped_column(String(60), default="award", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True,
                                            server_default=text("true"), nullable=False)


class StudentReward(Base, TimestampMixin):
    __tablename__ = "student_rewards"
    __table_args__ = (UniqueConstraint("student_id", "reward_id",
                                       name="uq_student_reward"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"),
                                            index=True, nullable=False)
    reward_id: Mapped[str] = mapped_column(ForeignKey("reward_definitions.id", ondelete="CASCADE"),
                                           nullable=False)
    verification_id: Mapped[str] = mapped_column(String(36), unique=True, default=_uuid, nullable=False)
    is_equipped: Mapped[bool] = mapped_column(Boolean, default=False,
                                              server_default=text("false"), nullable=False)
    awarded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    reward = relationship("RewardDefinition")


class GamificationNotificationLog(Base, TimestampMixin):
    """Dedupe ledger for gamification notifications: one notification per
    (student, dedupe_key) ever, regardless of how often evaluation runs."""
    __tablename__ = "gamification_notification_logs"
    __table_args__ = (UniqueConstraint("student_id", "dedupe_key",
                                       name="uq_gam_notif_student_key"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"),
                                            index=True, nullable=False)
    dedupe_key: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False)


class LeaderboardSnapshot(Base, TimestampMixin):
    """Rank snapshot per student/window/period, written on leaderboard
    fetch; rank change is also computed directly from the previous window
    so it works before any snapshot exists."""
    __tablename__ = "leaderboard_snapshots"
    __table_args__ = (UniqueConstraint("student_id", "window", "period_key", "subject",
                                       name="uq_leaderboard_snapshot"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"),
                                            index=True, nullable=False)
    window: Mapped[str] = mapped_column(String(20), nullable=False)
    period_key: Mapped[str] = mapped_column(String(20), nullable=False)
    subject: Mapped[str] = mapped_column(String(80), default="", server_default="", nullable=False)
    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    xp: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
