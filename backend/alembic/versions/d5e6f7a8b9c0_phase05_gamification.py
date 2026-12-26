"""Phase 05 gamification: XP config, levels, accounts, settings, daily
activity/streaks, study sessions, challenge progress, rewards, notification
dedupe, leaderboard snapshots; extends xp_events/badges/challenges.

Revision ID: d5e6f7a8b9c0
Revises: c9d0e1f2a3b4
"""
from alembic import op
import sqlalchemy as sa

revision = "d5e6f7a8b9c0"
down_revision = "c9d0e1f2a3b4"
branch_labels = None
depends_on = None


def _ts():
    return [sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False)]


def upgrade() -> None:
    with op.batch_alter_table("xp_events") as batch:
        batch.add_column(sa.Column("category", sa.String(80)))
        batch.add_column(sa.Column("source_type", sa.String(60)))
        batch.add_column(sa.Column("source_id", sa.String(64)))
    op.create_index("ix_xp_events_category", "xp_events", ["category"])
    with op.batch_alter_table("badges") as batch:
        batch.add_column(sa.Column("category", sa.String(40), nullable=False,
                                   server_default="general"))
        batch.add_column(sa.Column("condition_type", sa.String(60)))
        batch.add_column(sa.Column("condition_threshold", sa.Integer(),
                                   nullable=False, server_default="1"))
        batch.add_column(sa.Column("is_active", sa.Boolean(), nullable=False,
                                   server_default=sa.true()))
    with op.batch_alter_table("challenges") as batch:
        batch.add_column(sa.Column("period_type", sa.String(10), nullable=False,
                                   server_default="ONE_OFF"))
        batch.add_column(sa.Column("metric", sa.String(60)))
        batch.add_column(sa.Column("difficulty", sa.String(20), nullable=False,
                                   server_default="MEDIUM"))
        batch.add_column(sa.Column("starts_at", sa.DateTime(timezone=True)))
        batch.add_column(sa.Column("ends_at", sa.DateTime(timezone=True)))
        batch.add_column(sa.Column("is_template", sa.Boolean(), nullable=False,
                                   server_default=sa.false()))

    op.create_table("xp_configs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("key", sa.String(60), nullable=False),
        sa.Column("points", sa.Integer(), nullable=False),
        sa.Column("label", sa.String(160), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        *_ts())
    op.create_index("ix_xp_configs_key", "xp_configs", ["key"], unique=True)

    op.create_table("gamification_levels",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("level", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("min_xp", sa.Integer(), nullable=False),
        sa.Column("benefits", sa.Text()),
        sa.Column("icon", sa.String(60), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        *_ts())
    op.create_index("ix_gamification_levels_level", "gamification_levels", ["level"], unique=True)

    op.create_table("student_gamification_accounts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("student_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("total_xp", sa.Integer(), nullable=False),
        sa.Column("current_level", sa.Integer(), nullable=False),
        sa.Column("streak_freezes", sa.Integer(), nullable=False),
        sa.Column("freezes_earned_total", sa.Integer(), nullable=False),
        *_ts())
    op.create_index("ix_student_gamification_accounts_student_id",
                    "student_gamification_accounts", ["student_id"], unique=True)

    op.create_table("level_up_records",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("student_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("level", sa.Integer(), nullable=False),
        sa.Column("total_xp_at", sa.Integer(), nullable=False),
        *_ts(),
        sa.UniqueConstraint("student_id", "level", name="uq_level_up_student_level"))
    op.create_index("ix_level_up_records_student_id", "level_up_records", ["student_id"])

    op.create_table("student_gamification_settings",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("student_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("timezone", sa.String(64), nullable=False, server_default="Asia/Karachi"),
        sa.Column("leaderboard_opt_in", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("display_mode", sa.String(20), nullable=False, server_default="first_initial"),
        sa.Column("alias", sa.String(60)),
        sa.Column("show_avatar", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("notification_prefs_json", sa.Text(), nullable=False),
        sa.Column("xp_notify_mode", sa.String(20), nullable=False, server_default="threshold"),
        *_ts())
    op.create_index("ix_student_gamification_settings_student_id",
                    "student_gamification_settings", ["student_id"], unique=True)

    op.create_table("daily_activities",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("student_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("local_date", sa.Date(), nullable=False),
        sa.Column("activity_count", sa.Integer(), nullable=False),
        sa.Column("minutes", sa.Integer(), nullable=False),
        sa.Column("freeze_used", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("source", sa.String(60)),
        *_ts(),
        sa.UniqueConstraint("student_id", "local_date", name="uq_daily_activity_student_date"))
    op.create_index("ix_daily_activities_student_id", "daily_activities", ["student_id"])
    op.create_index("ix_daily_activities_local_date", "daily_activities", ["local_date"])

    op.create_table("study_sessions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("student_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("subject", sa.String(120)),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_heartbeat_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("heartbeat_count", sa.Integer(), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
        sa.Column("duration_minutes", sa.Integer(), nullable=False),
        sa.Column("is_valid", sa.Boolean(), nullable=False, server_default=sa.false()),
        *_ts())
    op.create_index("ix_study_sessions_student_id", "study_sessions", ["student_id"])
    op.create_index("ix_study_sessions_status", "study_sessions", ["status"])
    op.create_index("ix_study_session_student_status", "study_sessions", ["student_id", "status"])

    op.create_table("challenge_progress",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("student_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("challenge_id", sa.String(36), sa.ForeignKey("challenges.id", ondelete="CASCADE"), nullable=False),
        sa.Column("period_key", sa.String(20), nullable=False),
        sa.Column("progress", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("window_start", sa.DateTime(timezone=True)),
        sa.Column("window_end", sa.DateTime(timezone=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("xp_awarded", sa.Integer(), nullable=False),
        *_ts(),
        sa.UniqueConstraint("student_id", "challenge_id", "period_key",
                            name="uq_challenge_progress_student_challenge_period"))
    op.create_index("ix_challenge_progress_student_id", "challenge_progress", ["student_id"])
    op.create_index("ix_challenge_progress_challenge_id", "challenge_progress", ["challenge_id"])
    op.create_index("ix_challenge_progress_status", "challenge_progress", ["status"])

    op.create_table("reward_definitions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("code", sa.String(60), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("unlock_type", sa.String(40), nullable=False),
        sa.Column("unlock_value", sa.String(80)),
        sa.Column("icon", sa.String(60), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        *_ts())
    op.create_index("ix_reward_definitions_code", "reward_definitions", ["code"], unique=True)

    op.create_table("student_rewards",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("student_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("reward_id", sa.String(36), sa.ForeignKey("reward_definitions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("verification_id", sa.String(36), nullable=False),
        sa.Column("is_equipped", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("awarded_at", sa.DateTime(timezone=True), nullable=False),
        *_ts(),
        sa.UniqueConstraint("student_id", "reward_id", name="uq_student_reward"))
    op.create_index("ix_student_rewards_student_id", "student_rewards", ["student_id"])
    op.create_index("ix_student_rewards_verification_id", "student_rewards",
                    ["verification_id"], unique=True)

    op.create_table("gamification_notification_logs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("student_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("dedupe_key", sa.String(200), nullable=False),
        sa.Column("category", sa.String(40), nullable=False),
        *_ts(),
        sa.UniqueConstraint("student_id", "dedupe_key", name="uq_gam_notif_student_key"))
    op.create_index("ix_gamification_notification_logs_student_id",
                    "gamification_notification_logs", ["student_id"])

    op.create_table("leaderboard_snapshots",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("student_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("window", sa.String(20), nullable=False),
        sa.Column("period_key", sa.String(20), nullable=False),
        sa.Column("subject", sa.String(80), nullable=False, server_default=""),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column("xp", sa.Integer(), nullable=False),
        *_ts(),
        sa.UniqueConstraint("student_id", "window", "period_key", "subject",
                            name="uq_leaderboard_snapshot"))
    op.create_index("ix_leaderboard_snapshots_student_id", "leaderboard_snapshots", ["student_id"])


def downgrade() -> None:
    for table in ("leaderboard_snapshots", "gamification_notification_logs",
                  "student_rewards", "reward_definitions", "challenge_progress",
                  "study_sessions", "daily_activities",
                  "student_gamification_settings", "level_up_records",
                  "student_gamification_accounts", "gamification_levels",
                  "xp_configs"):
        op.drop_table(table)
    with op.batch_alter_table("challenges") as batch:
        for column in ("is_template", "ends_at", "starts_at", "difficulty",
                       "metric", "period_type"):
            batch.drop_column(column)
    with op.batch_alter_table("badges") as batch:
        for column in ("is_active", "condition_threshold", "condition_type", "category"):
            batch.drop_column(column)
    op.drop_index("ix_xp_events_category", table_name="xp_events")
    with op.batch_alter_table("xp_events") as batch:
        for column in ("source_id", "source_type", "category"):
            batch.drop_column(column)
