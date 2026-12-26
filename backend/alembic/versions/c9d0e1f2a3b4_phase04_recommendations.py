"""Phase 04 recommendations: learning profile snapshots, catalog, runs,
feedback/saved/signals, learning paths. New tables only; no existing
table is altered.

Revision ID: c9d0e1f2a3b4
Revises: b8c9d0e1f2a3
"""
from alembic import op
import sqlalchemy as sa

revision = "c9d0e1f2a3b4"
down_revision = "b8c9d0e1f2a3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table("student_learning_profiles",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("profile_hash", sa.String(64), nullable=False),
        sa.Column("data_json", sa.Text(), nullable=False),
        sa.Column("completeness", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_student_learning_profiles_user_id", "student_learning_profiles", ["user_id"], unique=True)

    op.create_table("catalog_resources",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("slug", sa.String(140), nullable=False),
        sa.Column("title", sa.String(240), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("subject", sa.String(120), nullable=False),
        sa.Column("topics_json", sa.Text(), nullable=False),
        sa.Column("difficulty", sa.String(20), nullable=False),
        sa.Column("required_skills_json", sa.Text(), nullable=False),
        sa.Column("duration_hours", sa.Float()),
        sa.Column("format", sa.String(60)),
        sa.Column("item_type", sa.String(20), nullable=False),
        sa.Column("mode", sa.String(20), nullable=False),
        sa.Column("provider", sa.String(160), nullable=False),
        sa.Column("price_pkr", sa.Integer(), nullable=False),
        sa.Column("is_sample", sa.Boolean(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("overview_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_catalog_resources_slug", "catalog_resources", ["slug"], unique=True)
    op.create_index("ix_catalog_kind_active", "catalog_resources", ["item_type", "is_active"])
    op.create_index("ix_catalog_resources_is_active", "catalog_resources", ["is_active"])
    op.create_index("ix_catalog_resources_item_type", "catalog_resources", ["item_type"])
    op.create_index("ix_catalog_resources_subject", "catalog_resources", ["subject"])

    op.create_table("recommendation_runs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("profile_version", sa.Integer(), nullable=False),
        sa.Column("profile_hash", sa.String(64), nullable=False),
        sa.Column("trigger", sa.String(30), nullable=False),
        sa.Column("weights_json", sa.Text(), nullable=False),
        sa.Column("item_count", sa.Integer(), nullable=False),
        sa.Column("duration_ms", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_rec_run_user_created", "recommendation_runs", ["user_id", "created_at"])
    op.create_index("ix_recommendation_runs_user_id", "recommendation_runs", ["user_id"])

    op.create_table("recommendation_records",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("run_id", sa.String(36), sa.ForeignKey("recommendation_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("item_id", sa.String(64), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("breakdown_json", sa.Text(), nullable=False),
        sa.Column("reasons_json", sa.Text(), nullable=False),
        sa.Column("title_snapshot", sa.String(300), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_rec_record_run_rank", "recommendation_records", ["run_id", "kind", "rank"])
    op.create_index("ix_rec_record_user_kind", "recommendation_records", ["user_id", "kind"])
    op.create_index("ix_recommendation_records_kind", "recommendation_records", ["kind"])
    op.create_index("ix_recommendation_records_run_id", "recommendation_records", ["run_id"])
    op.create_index("ix_recommendation_records_user_id", "recommendation_records", ["user_id"])

    op.create_table("saved_recommendations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("item_id", sa.String(64), nullable=False),
        sa.Column("title_snapshot", sa.String(300), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "kind", "item_id", name="uq_saved_rec_user_kind_item"),
    )
    op.create_index("ix_saved_recommendations_user_id", "saved_recommendations", ["user_id"])

    op.create_table("recommendation_feedback",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("item_id", sa.String(64), nullable=False),
        sa.Column("action", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "kind", "item_id", "action", name="uq_rec_feedback_user_kind_item_action"),
    )
    op.create_index("ix_recommendation_feedback_user_id", "recommendation_feedback", ["user_id"])

    op.create_table("interaction_signals",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("item_id", sa.String(64), nullable=False),
        sa.Column("signal_type", sa.String(30), nullable=False),
        sa.Column("weight", sa.Float(), nullable=False),
        sa.Column("is_demo", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "kind", "item_id", "signal_type", name="uq_interaction_user_kind_item_type"),
    )
    op.create_index("ix_interaction_kind_item", "interaction_signals", ["kind", "item_id"])
    op.create_index("ix_interaction_signals_user_id", "interaction_signals", ["user_id"])

    op.create_table("learning_paths",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("goal", sa.String(200), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("weekly_hours", sa.Float(), nullable=False),
        sa.Column("estimated_weeks", sa.Integer(), nullable=False),
        sa.Column("total_hours", sa.Float(), nullable=False),
        sa.Column("profile_version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_learning_path_user_status", "learning_paths", ["user_id", "status"])
    op.create_index("ix_learning_paths_status", "learning_paths", ["status"])
    op.create_index("ix_learning_paths_user_id", "learning_paths", ["user_id"])

    op.create_table("learning_milestones",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("path_id", sa.String(36), sa.ForeignKey("learning_paths.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("topic", sa.String(240), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("category", sa.String(120), nullable=False),
        sa.Column("prerequisites_json", sa.Text(), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.Column("estimated_hours", sa.Float(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("resource_ids_json", sa.Text(), nullable=False),
        sa.Column("skip_reason", sa.String(300)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_learning_milestones_path_id", "learning_milestones", ["path_id"])
    op.create_index("ix_milestone_path_order", "learning_milestones", ["path_id", "sort_order"])

def downgrade() -> None:
    op.drop_table("learning_milestones")
    op.drop_table("learning_paths")
    op.drop_table("interaction_signals")
    op.drop_table("recommendation_feedback")
    op.drop_table("saved_recommendations")
    op.drop_table("recommendation_records")
    op.drop_table("recommendation_runs")
    op.drop_table("catalog_resources")
    op.drop_table("student_learning_profiles")
