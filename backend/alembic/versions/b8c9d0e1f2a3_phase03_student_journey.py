"""Phase 03 student journey: onboarding, preferences, adaptive assessment.

New tables only; no existing table is altered, so upgrading a Phase 02
database with legacy rows is safe and needs no backfill.

Revision ID: b8c9d0e1f2a3
Revises: a7b8c9d0e1f2
"""
from alembic import op
import sqlalchemy as sa

revision = "b8c9d0e1f2a3"
down_revision = "a7b8c9d0e1f2"
branch_labels = None
depends_on = None

_TS = [sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
       sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False)]


def upgrade() -> None:
    op.create_table(
        "student_onboarding",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36),
                  sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("academic_level", sa.String(40)),
        sa.Column("institution", sa.String(200)),
        sa.Column("degree_program", sa.String(160)),
        sa.Column("current_semester", sa.String(60)),
        sa.Column("previous_background", sa.String(300)),
        sa.Column("relevant_experience", sa.Text()),
        sa.Column("technical_skills", sa.Text()),
        sa.Column("programming_languages", sa.Text()),
        sa.Column("learning_interests", sa.Text()),
        sa.Column("current_step", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        *_TS,
        sa.UniqueConstraint("user_id"),
    )
    op.create_index("ix_student_onboarding_user_id", "student_onboarding", ["user_id"])
    op.create_index("ix_student_onboarding_status", "student_onboarding", ["status"])

    op.create_table(
        "student_preferences",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36),
                  sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("goals", sa.Text()),
        sa.Column("custom_goal", sa.String(300)),
        sa.Column("budget", sa.String(20)),
        sa.Column("learning_mode", sa.String(20)),
        sa.Column("available_days", sa.Text()),
        sa.Column("preferred_start", sa.String(10)),
        sa.Column("preferred_end", sa.String(10)),
        sa.Column("daily_minutes", sa.Integer()),
        sa.Column("weekly_hours", sa.Float()),
        sa.Column("research_mode", sa.Boolean()),
        sa.Column("research_domains", sa.Text()),
        sa.Column("current_step", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        *_TS,
        sa.UniqueConstraint("user_id"),
    )
    op.create_index("ix_student_preferences_user_id", "student_preferences", ["user_id"])
    op.create_index("ix_student_preferences_status", "student_preferences", ["status"])

    op.create_table(
        "skill_questions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("slug", sa.String(120), nullable=False),
        sa.Column("category", sa.String(80), nullable=False),
        sa.Column("difficulty", sa.String(20), nullable=False),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("options_json", sa.Text(), nullable=False),
        sa.Column("correct_option_index", sa.Integer(), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("irt_a", sa.Float(), nullable=False),
        sa.Column("irt_b", sa.Float(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        *_TS,
        sa.UniqueConstraint("slug"),
    )
    op.create_index("ix_skill_questions_slug", "skill_questions", ["slug"])
    op.create_index("ix_skill_questions_category", "skill_questions", ["category"])
    op.create_index("ix_skill_questions_is_active", "skill_questions", ["is_active"])
    op.create_index("ix_skill_q_category_difficulty", "skill_questions",
                    ["category", "difficulty"])

    op.create_table(
        "skill_attempts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36),
                  sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("prior_theta", sa.Float(), nullable=False),
        sa.Column("theta", sa.Float(), nullable=False),
        sa.Column("standard_error", sa.Float(), nullable=False),
        sa.Column("current_question_id", sa.String(36),
                  sa.ForeignKey("skill_questions.id", ondelete="SET NULL")),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("total_questions", sa.Integer()),
        sa.Column("correct_count", sa.Integer()),
        sa.Column("score_percent", sa.Float()),
        sa.Column("skill_level", sa.String(30)),
        *_TS,
    )
    op.create_index("ix_skill_attempts_user_id", "skill_attempts", ["user_id"])
    op.create_index("ix_skill_attempts_status", "skill_attempts", ["status"])
    op.create_index("ix_skill_attempt_user_status", "skill_attempts",
                    ["user_id", "status"])

    op.create_table(
        "skill_responses",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("attempt_id", sa.String(36),
                  sa.ForeignKey("skill_attempts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("question_id", sa.String(36),
                  sa.ForeignKey("skill_questions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("category", sa.String(80), nullable=False),
        sa.Column("selected_option_index", sa.Integer(), nullable=False),
        sa.Column("is_correct", sa.Boolean(), nullable=False),
        sa.Column("theta_after", sa.Float(), nullable=False),
        sa.Column("se_after", sa.Float(), nullable=False),
        sa.Column("answered_at", sa.DateTime(timezone=True), nullable=False),
        *_TS,
        sa.UniqueConstraint("attempt_id", "question_id",
                            name="uq_skill_response_attempt_question"),
        sa.UniqueConstraint("attempt_id", "sequence",
                            name="uq_skill_response_attempt_sequence"),
    )
    op.create_index("ix_skill_responses_attempt_id", "skill_responses", ["attempt_id"])
    op.create_index("ix_skill_responses_question_id", "skill_responses", ["question_id"])

    op.create_table(
        "skill_category_results",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("attempt_id", sa.String(36),
                  sa.ForeignKey("skill_attempts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("category", sa.String(80), nullable=False),
        sa.Column("asked", sa.Integer(), nullable=False),
        sa.Column("correct", sa.Integer(), nullable=False),
        sa.Column("percent", sa.Float(), nullable=False),
        sa.Column("category_theta", sa.Float()),
        sa.Column("classification", sa.String(20), nullable=False),
        *_TS,
        sa.UniqueConstraint("attempt_id", "category",
                            name="uq_skill_category_attempt_category"),
    )
    op.create_index("ix_skill_category_results_attempt_id",
                    "skill_category_results", ["attempt_id"])


def downgrade() -> None:
    op.drop_table("skill_category_results")
    op.drop_table("skill_responses")
    op.drop_table("skill_attempts")
    op.drop_table("skill_questions")
    op.drop_table("student_preferences")
    op.drop_table("student_onboarding")
