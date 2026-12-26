"""Phase 07 AI assistant entities.

Conversations/messages REUSE ai_conversations/ai_messages (extended with
course/agent/citation columns by the Phase 07 migration) so there is one
conversation store, not a parallel one. New tables here are genuinely new
concepts: course knowledge documents/chunks (course-scoped ACL metadata the
Phase 3 ai_documents table cannot express), study materials, practice
sets/questions/attempts, AI usage records, the admin AI config singleton,
per-course AI settings and per-assignment AI policy.

Portable types only (JSON as Text), like earlier phases.
"""
from datetime import datetime

from sqlalchemy import (Boolean, CheckConstraint, DateTime, Float, ForeignKey,
                        Index, Integer, String, Text, UniqueConstraint, text)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models import TimestampMixin, _now, _uuid
from app.db.session import Base


class KnowledgeDocument(Base, TimestampMixin):
    """One indexed source: course description, a lesson, a lesson material,
    a teacher knowledge upload, or an admin/public approved document.

    ACL is derived, never stored per-user: visibility='course' -> enrolled
    students + course owner; 'public' -> any authenticated user (approved);
    'private' -> owner only. ai_accessible=False removes it from retrieval
    for everyone except management views. status: pending|indexed|failed.
    """
    __tablename__ = "ai_knowledge_documents"
    __table_args__ = (
        UniqueConstraint("course_id", "source_type", "source_ref",
                         name="uq_knowledge_course_source"),
        Index("ix_knowledge_course_status", "course_id", "status"),
        CheckConstraint("visibility IN ('course','public','private')",
                        name="ck_knowledge_visibility"),
        CheckConstraint("status IN ('pending','indexed','failed')",
                        name="ck_knowledge_status"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    course_id: Mapped[str | None] = mapped_column(
        ForeignKey("teacher_services.id", ondelete="CASCADE"), index=True)
    owner_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True)
    lesson_id: Mapped[str | None] = mapped_column(
        ForeignKey("lessons.id", ondelete="SET NULL"), index=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    source_type: Mapped[str] = mapped_column(
        String(30), index=True, nullable=False)
    # course_description|lesson|material|teacher_upload|public
    source_ref: Mapped[str] = mapped_column(String(200), nullable=False)
    visibility: Mapped[str] = mapped_column(
        String(20), default="course", index=True, nullable=False)
    ai_accessible: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("true"), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), default="pending", index=True, nullable=False)
    error: Mapped[str | None] = mapped_column(Text)
    storage_key: Mapped[str | None] = mapped_column(String(255))
    original_filename: Mapped[str | None] = mapped_column(String(255))
    content_type: Mapped[str | None] = mapped_column(String(120))
    size_bytes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    checksum: Mapped[str | None] = mapped_column(String(64))
    indexed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class KnowledgeChunk(Base, TimestampMixin):
    __tablename__ = "ai_knowledge_chunks"
    __table_args__ = (
        UniqueConstraint("document_id", "chunk_index",
                         name="uq_knowledge_chunk_doc_index"),
        Index("ix_knowledge_chunk_course", "course_id"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    document_id: Mapped[str] = mapped_column(
        ForeignKey("ai_knowledge_documents.id", ondelete="CASCADE"),
        index=True, nullable=False)
    course_id: Mapped[str | None] = mapped_column(
        ForeignKey("teacher_services.id", ondelete="CASCADE"), index=True)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    page_number: Mapped[int | None] = mapped_column(Integer)
    lesson_title: Mapped[str | None] = mapped_column(String(300))
    token_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    embedding_json: Mapped[str | None] = mapped_column(Text)  # JSON list[float]
    embedding_model: Mapped[str | None] = mapped_column(String(200))
    embedding_dim: Mapped[int | None] = mapped_column(Integer)
    metadata_json: Mapped[str | None] = mapped_column(Text)


class StudyMaterial(Base, TimestampMixin):
    __tablename__ = "ai_study_materials"
    __table_args__ = (Index("ix_study_user_created", "user_id", "created_at"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    course_id: Mapped[str | None] = mapped_column(
        ForeignKey("teacher_services.id", ondelete="SET NULL"), index=True)
    lesson_id: Mapped[str | None] = mapped_column(
        ForeignKey("lessons.id", ondelete="SET NULL"))
    type: Mapped[str] = mapped_column(String(30), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    content_markdown: Mapped[str] = mapped_column(Text, nullable=False)
    flashcards_json: Mapped[str | None] = mapped_column(Text)
    citations_json: Mapped[str | None] = mapped_column(Text)
    generated_label: Mapped[str] = mapped_column(String(200), nullable=False)


class PracticeSet(Base, TimestampMixin):
    __tablename__ = "ai_practice_sets"
    __table_args__ = (Index("ix_practice_user_created", "user_id", "created_at"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    course_id: Mapped[str | None] = mapped_column(
        ForeignKey("teacher_services.id", ondelete="SET NULL"), index=True)
    lesson_id: Mapped[str | None] = mapped_column(
        ForeignKey("lessons.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    topic: Mapped[str | None] = mapped_column(String(300))
    difficulty: Mapped[str] = mapped_column(String(20), nullable=False)
    generated_label: Mapped[str] = mapped_column(String(200), nullable=False)
    xp_awarded: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PracticeQuestion(Base, TimestampMixin):
    __tablename__ = "ai_practice_questions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    set_id: Mapped[str] = mapped_column(
        ForeignKey("ai_practice_sets.id", ondelete="CASCADE"),
        index=True, nullable=False)
    type: Mapped[str] = mapped_column(String(20), nullable=False)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    options_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    correct_answer: Mapped[str] = mapped_column(Text, nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    topic: Mapped[str | None] = mapped_column(String(300))
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class PracticeAttempt(Base, TimestampMixin):
    __tablename__ = "ai_practice_attempts"
    __table_args__ = (Index("ix_practice_attempt_set_user", "set_id", "user_id"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    set_id: Mapped[str] = mapped_column(
        ForeignKey("ai_practice_sets.id", ondelete="CASCADE"),
        index=True, nullable=False)
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    answers_json: Mapped[str] = mapped_column(Text, nullable=False)
    score_percent: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    correct: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    xp_awarded: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    weak_areas_json: Mapped[str | None] = mapped_column(Text)


class AiUsageRecord(Base, TimestampMixin):
    """One row per Phase 07 AI request: quota, admin usage/errors, teacher
    FAQ aggregates. Stores NO message text — only a normalized topic label
    (for FAQ aggregation), agent/feature, latency, tokens, status."""
    __tablename__ = "ai_usage_records"
    __table_args__ = (
        Index("ix_usage_user_created", "user_id", "created_at"),
        Index("ix_usage_course_created", "course_id", "created_at"),
        CheckConstraint("status IN ('ok','error')", name="ck_usage_status"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True)
    course_id: Mapped[str | None] = mapped_column(
        ForeignKey("teacher_services.id", ondelete="SET NULL"), index=True)
    agent: Mapped[str] = mapped_column(String(60), index=True, nullable=False)
    feature: Mapped[str] = mapped_column(String(40), nullable=False)
    provider_mode: Mapped[str] = mapped_column(String(30), nullable=False)
    provider: Mapped[str | None] = mapped_column(String(80))
    model: Mapped[str | None] = mapped_column(String(200))
    prompt_tokens: Mapped[int | None] = mapped_column(Integer)
    completion_tokens: Mapped[int | None] = mapped_column(Integer)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="ok", index=True,
                                        nullable=False)
    error: Mapped[str | None] = mapped_column(Text)
    topic: Mapped[str | None] = mapped_column(String(200), index=True)
    tools_json: Mapped[str | None] = mapped_column(Text)


class AiConfig(Base, TimestampMixin):
    """Admin-editable NON-SECRET AI config singleton (id='default').
    Provider keys live only in server env, never here, never returned."""
    __tablename__ = "ai_config"
    __table_args__ = (
        CheckConstraint("temperature BETWEEN 0 AND 2", name="ck_ai_config_temp"),
        CheckConstraint("max_tokens BETWEEN 64 AND 8000",
                        name="ck_ai_config_max_tokens"),
        CheckConstraint("daily_quota BETWEEN 1 AND 100000",
                        name="ck_ai_config_quota"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default="default")
    temperature: Mapped[float] = mapped_column(Float, default=0.2, nullable=False)
    max_tokens: Mapped[int] = mapped_column(Integer, default=800, nullable=False)
    daily_quota: Mapped[int] = mapped_column(Integer, default=50, nullable=False)
    features_json: Mapped[str | None] = mapped_column(Text)


class CourseAiSettings(Base, TimestampMixin):
    __tablename__ = "course_ai_settings"
    __table_args__ = (UniqueConstraint("course_id",
                                       name="uq_course_ai_settings_course"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    course_id: Mapped[str] = mapped_column(
        ForeignKey("teacher_services.id", ondelete="CASCADE"), nullable=False)
    instructions: Mapped[str | None] = mapped_column(Text)
    enabled: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("true"), nullable=False)


class AssignmentAiPolicy(Base, TimestampMixin):
    __tablename__ = "assignment_ai_policies"
    __table_args__ = (
        UniqueConstraint("assignment_id", name="uq_assignment_ai_policy"),
        CheckConstraint(
            "policy IN ('allowed','concepts_only','not_allowed')",
            name="ck_assignment_ai_policy"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    assignment_id: Mapped[str] = mapped_column(
        ForeignKey("assignments.id", ondelete="CASCADE"), nullable=False)
    policy: Mapped[str] = mapped_column(
        String(20), default="concepts_only", nullable=False)
    set_by: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"))
