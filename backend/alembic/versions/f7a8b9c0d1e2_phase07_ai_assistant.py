"""Phase 07 AI assistant: course knowledge documents/chunks, study
materials, practice sets/questions/attempts, AI usage records, AI config
singleton, course AI settings, assignment AI policies; extends
ai_conversations (course_id, source) and ai_messages (agent, provider_mode,
mode_label, followups_json, request_json) so Phase 07 reuses the existing
conversation store. Legacy rows keep source='legacy' and NULL metadata.

Revision ID: f7a8b9c0d1e2
Revises: e6f7a8b9c0d1
"""
from alembic import op
import sqlalchemy as sa

revision = "f7a8b9c0d1e2"
down_revision = "e6f7a8b9c0d1"
branch_labels = None
depends_on = None


def _ts():
    return [sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False)]


def _fk(table, ondelete="CASCADE", name=None):
    return sa.ForeignKey(f"{table}.id", ondelete=ondelete, name=name)


def upgrade() -> None:
    op.create_table(
        "ai_knowledge_documents",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("course_id", sa.String(36),
                  _fk("teacher_services", name="fk_knowledge_course")),
        sa.Column("owner_id", sa.String(36),
                  _fk("users", "SET NULL", name="fk_knowledge_owner")),
        sa.Column("lesson_id", sa.String(36),
                  _fk("lessons", "SET NULL", name="fk_knowledge_lesson")),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("source_type", sa.String(30), nullable=False),
        sa.Column("source_ref", sa.String(200), nullable=False),
        sa.Column("visibility", sa.String(20), nullable=False,
                  server_default="course"),
        sa.Column("ai_accessible", sa.Boolean(), nullable=False,
                  server_default=sa.true()),
        sa.Column("status", sa.String(20), nullable=False,
                  server_default="pending"),
        sa.Column("error", sa.Text()),
        sa.Column("storage_key", sa.String(255)),
        sa.Column("original_filename", sa.String(255)),
        sa.Column("content_type", sa.String(120)),
        sa.Column("size_bytes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("checksum", sa.String(64)),
        sa.Column("indexed_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("course_id", "source_type", "source_ref",
                            name="uq_knowledge_course_source"),
        sa.CheckConstraint("visibility IN ('course','public','private')",
                           name="ck_knowledge_visibility"),
        sa.CheckConstraint("status IN ('pending','indexed','failed')",
                           name="ck_knowledge_status"),
        *_ts())
    op.create_index("ix_ai_knowledge_documents_course_id",
                    "ai_knowledge_documents", ["course_id"])
    op.create_index("ix_ai_knowledge_documents_owner_id",
                    "ai_knowledge_documents", ["owner_id"])
    op.create_index("ix_ai_knowledge_documents_lesson_id",
                    "ai_knowledge_documents", ["lesson_id"])
    op.create_index("ix_ai_knowledge_documents_source_type",
                    "ai_knowledge_documents", ["source_type"])
    op.create_index("ix_ai_knowledge_documents_visibility",
                    "ai_knowledge_documents", ["visibility"])
    op.create_index("ix_ai_knowledge_documents_status",
                    "ai_knowledge_documents", ["status"])
    op.create_index("ix_knowledge_course_status", "ai_knowledge_documents",
                    ["course_id", "status"])

    op.create_table(
        "ai_knowledge_chunks",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("document_id", sa.String(36),
                  _fk("ai_knowledge_documents", name="fk_knowledge_chunk_doc"),
                  nullable=False),
        sa.Column("course_id", sa.String(36),
                  _fk("teacher_services", name="fk_knowledge_chunk_course")),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("page_number", sa.Integer()),
        sa.Column("lesson_title", sa.String(300)),
        sa.Column("token_count", sa.Integer(), nullable=False,
                  server_default="0"),
        sa.Column("embedding_json", sa.Text()),
        sa.Column("embedding_model", sa.String(200)),
        sa.Column("embedding_dim", sa.Integer()),
        sa.Column("metadata_json", sa.Text()),
        sa.UniqueConstraint("document_id", "chunk_index",
                            name="uq_knowledge_chunk_doc_index"),
        *_ts())
    op.create_index("ix_ai_knowledge_chunks_document_id",
                    "ai_knowledge_chunks", ["document_id"])
    op.create_index("ix_ai_knowledge_chunks_course_id",
                    "ai_knowledge_chunks", ["course_id"])
    op.create_index("ix_knowledge_chunk_course", "ai_knowledge_chunks",
                    ["course_id"])

    op.create_table(
        "ai_study_materials",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), _fk("users", name="fk_study_user"),
                  nullable=False),
        sa.Column("course_id", sa.String(36),
                  _fk("teacher_services", "SET NULL", name="fk_study_course")),
        sa.Column("lesson_id", sa.String(36),
                  _fk("lessons", "SET NULL", name="fk_study_lesson")),
        sa.Column("type", sa.String(30), nullable=False),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("content_markdown", sa.Text(), nullable=False),
        sa.Column("flashcards_json", sa.Text()),
        sa.Column("citations_json", sa.Text()),
        sa.Column("generated_label", sa.String(200), nullable=False),
        *_ts())
    op.create_index("ix_ai_study_materials_user_id", "ai_study_materials",
                    ["user_id"])
    op.create_index("ix_ai_study_materials_course_id", "ai_study_materials",
                    ["course_id"])
    op.create_index("ix_study_user_created", "ai_study_materials",
                    ["user_id", "created_at"])

    op.create_table(
        "ai_practice_sets",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36),
                  _fk("users", name="fk_practice_set_user"), nullable=False),
        sa.Column("course_id", sa.String(36),
                  _fk("teacher_services", "SET NULL",
                      name="fk_practice_set_course")),
        sa.Column("lesson_id", sa.String(36),
                  _fk("lessons", "SET NULL", name="fk_practice_set_lesson")),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("topic", sa.String(300)),
        sa.Column("difficulty", sa.String(20), nullable=False),
        sa.Column("generated_label", sa.String(200), nullable=False),
        sa.Column("xp_awarded", sa.Integer(), nullable=False,
                  server_default="0"),
        sa.Column("submitted_at", sa.DateTime(timezone=True)),
        *_ts())
    op.create_index("ix_ai_practice_sets_user_id", "ai_practice_sets",
                    ["user_id"])
    op.create_index("ix_ai_practice_sets_course_id", "ai_practice_sets",
                    ["course_id"])
    op.create_index("ix_practice_user_created", "ai_practice_sets",
                    ["user_id", "created_at"])

    op.create_table(
        "ai_practice_questions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("set_id", sa.String(36),
                  _fk("ai_practice_sets", name="fk_practice_question_set"),
                  nullable=False),
        sa.Column("type", sa.String(20), nullable=False),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("options_json", sa.Text(), nullable=False,
                  server_default="[]"),
        sa.Column("correct_answer", sa.Text(), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("topic", sa.String(300)),
        sa.Column("sort_order", sa.Integer(), nullable=False,
                  server_default="0"),
        *_ts())
    op.create_index("ix_ai_practice_questions_set_id",
                    "ai_practice_questions", ["set_id"])

    op.create_table(
        "ai_practice_attempts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("set_id", sa.String(36),
                  _fk("ai_practice_sets", name="fk_practice_attempt_set"),
                  nullable=False),
        sa.Column("user_id", sa.String(36),
                  _fk("users", name="fk_practice_attempt_user"),
                  nullable=False),
        sa.Column("answers_json", sa.Text(), nullable=False),
        sa.Column("score_percent", sa.Float(), nullable=False,
                  server_default="0"),
        sa.Column("correct", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("xp_awarded", sa.Integer(), nullable=False,
                  server_default="0"),
        sa.Column("weak_areas_json", sa.Text()),
        *_ts())
    op.create_index("ix_ai_practice_attempts_set_id", "ai_practice_attempts",
                    ["set_id"])
    op.create_index("ix_ai_practice_attempts_user_id", "ai_practice_attempts",
                    ["user_id"])
    op.create_index("ix_practice_attempt_set_user", "ai_practice_attempts",
                    ["set_id", "user_id"])

    op.create_table(
        "ai_usage_records",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36),
                  _fk("users", "SET NULL", name="fk_usage_user")),
        sa.Column("course_id", sa.String(36),
                  _fk("teacher_services", "SET NULL", name="fk_usage_course")),
        sa.Column("agent", sa.String(60), nullable=False),
        sa.Column("feature", sa.String(40), nullable=False),
        sa.Column("provider_mode", sa.String(30), nullable=False),
        sa.Column("provider", sa.String(80)),
        sa.Column("model", sa.String(200)),
        sa.Column("prompt_tokens", sa.Integer()),
        sa.Column("completion_tokens", sa.Integer()),
        sa.Column("latency_ms", sa.Integer()),
        sa.Column("status", sa.String(20), nullable=False, server_default="ok"),
        sa.Column("error", sa.Text()),
        sa.Column("topic", sa.String(200)),
        sa.Column("tools_json", sa.Text()),
        sa.CheckConstraint("status IN ('ok','error')", name="ck_usage_status"),
        *_ts())
    op.create_index("ix_ai_usage_records_user_id", "ai_usage_records",
                    ["user_id"])
    op.create_index("ix_ai_usage_records_course_id", "ai_usage_records",
                    ["course_id"])
    op.create_index("ix_ai_usage_records_agent", "ai_usage_records", ["agent"])
    op.create_index("ix_ai_usage_records_status", "ai_usage_records", ["status"])
    op.create_index("ix_ai_usage_records_topic", "ai_usage_records", ["topic"])
    op.create_index("ix_usage_user_created", "ai_usage_records",
                    ["user_id", "created_at"])
    op.create_index("ix_usage_course_created", "ai_usage_records",
                    ["course_id", "created_at"])

    op.create_table(
        "ai_config",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("temperature", sa.Float(), nullable=False,
                  server_default="0.2"),
        sa.Column("max_tokens", sa.Integer(), nullable=False,
                  server_default="800"),
        sa.Column("daily_quota", sa.Integer(), nullable=False,
                  server_default="50"),
        sa.Column("features_json", sa.Text()),
        sa.CheckConstraint("temperature BETWEEN 0 AND 2",
                           name="ck_ai_config_temp"),
        sa.CheckConstraint("max_tokens BETWEEN 64 AND 8000",
                           name="ck_ai_config_max_tokens"),
        sa.CheckConstraint("daily_quota BETWEEN 1 AND 100000",
                           name="ck_ai_config_quota"),
        *_ts())

    op.create_table(
        "course_ai_settings",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("course_id", sa.String(36),
                  _fk("teacher_services", name="fk_course_ai_settings_course"),
                  nullable=False),
        sa.Column("instructions", sa.Text()),
        sa.Column("enabled", sa.Boolean(), nullable=False,
                  server_default=sa.true()),
        sa.UniqueConstraint("course_id", name="uq_course_ai_settings_course"),
        *_ts())

    op.create_table(
        "assignment_ai_policies",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("assignment_id", sa.String(36),
                  _fk("assignments", name="fk_assignment_ai_policy_assignment"),
                  nullable=False),
        sa.Column("policy", sa.String(20), nullable=False,
                  server_default="concepts_only"),
        sa.Column("set_by", sa.String(36),
                  _fk("users", "SET NULL", name="fk_assignment_ai_policy_user")),
        sa.UniqueConstraint("assignment_id", name="uq_assignment_ai_policy"),
        sa.CheckConstraint(
            "policy IN ('allowed','concepts_only','not_allowed')",
            name="ck_assignment_ai_policy"),
        *_ts())

    with op.batch_alter_table("ai_conversations") as batch:
        batch.add_column(sa.Column(
            "course_id", sa.String(36),
            _fk("teacher_services", "SET NULL",
                name="fk_ai_conversations_course")))
        batch.add_column(sa.Column("source", sa.String(20), nullable=False,
                                   server_default="legacy"))
    op.create_index("ix_ai_conversations_course_id", "ai_conversations",
                    ["course_id"])

    with op.batch_alter_table("ai_messages") as batch:
        batch.add_column(sa.Column("agent", sa.String(60)))
        batch.add_column(sa.Column("provider_mode", sa.String(30)))
        batch.add_column(sa.Column("mode_label", sa.String(200)))
        batch.add_column(sa.Column("followups_json", sa.Text()))
        batch.add_column(sa.Column("request_json", sa.Text()))


def downgrade() -> None:
    with op.batch_alter_table("ai_messages") as batch:
        batch.drop_column("request_json")
        batch.drop_column("followups_json")
        batch.drop_column("mode_label")
        batch.drop_column("provider_mode")
        batch.drop_column("agent")
    op.drop_index("ix_ai_conversations_course_id", table_name="ai_conversations")
    with op.batch_alter_table("ai_conversations") as batch:
        batch.drop_column("source")
        batch.drop_column("course_id")
    for table in ("assignment_ai_policies", "course_ai_settings", "ai_config",
                  "ai_usage_records", "ai_practice_attempts",
                  "ai_practice_questions", "ai_practice_sets",
                  "ai_study_materials", "ai_knowledge_chunks",
                  "ai_knowledge_documents"):
        op.drop_table(table)
