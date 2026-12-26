"""Phase 3 entities: AI documents/RAG, assistant messages, executions,
datasets/evaluations and adaptive (IRT) sessions.

Portable types only (JSON payloads as Text) so SQLite tests and PostgreSQL
production behave identically — the same convention as Phase 2.

pgvector: Phase 1/2 deliberately never mapped a Vector column (see the note
on TeacherProfile: "embedding column is added by a later phase migration
once an embedding model is chosen"). Mapping pgvector.sqlalchemy.Vector in
the ORM would break SQLite create_all and make the model dimension-bound.
So the ORM stores embeddings as JSON text (embedding_json) and the Phase 3
migration additionally creates, on PostgreSQL only, a real
``embedding_vector vector(384)`` column plus an HNSW index via raw SQL.
That column is intentionally unmapped: retrieval reads embedding_json today
and can switch to the pgvector column (backfilled from the JSON) without a
schema change when corpus size justifies ANN search.
"""
from datetime import datetime

from sqlalchemy import (Boolean, CheckConstraint, DateTime, Float, ForeignKey,
                        Index, Integer, String, Text, UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.models import TimestampMixin, _uuid
from app.db.session import Base

# Document visibility: PRIVATE = owner only; SHARED = any authenticated user;
# PUBLIC_SAMPLE = seeded/admin-published sample readable by any authenticated
# user. Status: PENDING | READY | FAILED.
# Model lifecycle statuses live on model_versions.status (String):
# NOT_CONFIGURED | REGISTERED | TRAINING | TRAINED | EVALUATED | APPROVED |
# DEPLOYED | ARCHIVED | FAILED.


class AiDocument(Base, TimestampMixin):
    __tablename__ = "ai_documents"
    __table_args__ = (Index("ix_ai_doc_owner_visibility", "owner_id", "visibility"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    owner_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    filename: Mapped[str] = mapped_column(String(300), nullable=False)
    content_type: Mapped[str] = mapped_column(String(120), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    visibility: Mapped[str] = mapped_column(String(20), default="PRIVATE", index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="PENDING", index=True, nullable=False)
    error: Mapped[str | None] = mapped_column(Text)
    is_sample: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    storage_key: Mapped[str | None] = mapped_column(String(255))
    checksum: Mapped[str | None] = mapped_column(String(64))
    chunks = relationship("AiDocumentChunk", back_populates="document",
                          cascade="all, delete-orphan")


class AiDocumentChunk(Base, TimestampMixin):
    __tablename__ = "ai_document_chunks"
    __table_args__ = (UniqueConstraint("document_id", "chunk_index",
                                       name="uq_ai_chunk_doc_index"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    document_id: Mapped[str] = mapped_column(
        ForeignKey("ai_documents.id", ondelete="CASCADE"), index=True, nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    page_number: Mapped[int | None] = mapped_column(Integer)
    token_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    embedding_json: Mapped[str | None] = mapped_column(Text)  # JSON list[float]
    embedding_model: Mapped[str | None] = mapped_column(String(160))
    embedding_dim: Mapped[int | None] = mapped_column(Integer)
    # PostgreSQL-only unmapped column added by migration: embedding_vector.
    document = relationship("AiDocument", back_populates="chunks")


class AiExecution(Base, TimestampMixin):
    """One assistant/tool/model execution. Summaries are redacted and
    truncated; full user messages live only in ai_messages (own-data)."""
    __tablename__ = "ai_executions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    request_id: Mapped[str] = mapped_column(String(36), unique=True, index=True,
                                            default=_uuid, nullable=False)
    user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True)
    workflow: Mapped[str] = mapped_column(String(60), default="assistant", nullable=False)
    intent: Mapped[str | None] = mapped_column(String(60))
    provider: Mapped[str | None] = mapped_column(String(80))
    model: Mapped[str | None] = mapped_column(String(160))
    mode: Mapped[str] = mapped_column(String(40), default="deterministic_fallback", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="OK", index=True, nullable=False)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    prompt_tokens: Mapped[int | None] = mapped_column(Integer)
    completion_tokens: Mapped[int | None] = mapped_column(Integer)
    tools_json: Mapped[str | None] = mapped_column(Text)
    retrieval_refs_json: Mapped[str | None] = mapped_column(Text)
    error: Mapped[str | None] = mapped_column(Text)


class AiToolExecution(Base, TimestampMixin):
    __tablename__ = "ai_tool_executions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    execution_id: Mapped[str] = mapped_column(
        ForeignKey("ai_executions.id", ondelete="CASCADE"), index=True, nullable=False)
    tool_name: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="OK", nullable=False)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    input_summary: Mapped[str | None] = mapped_column(Text)   # redacted
    output_summary: Mapped[str | None] = mapped_column(Text)  # redacted


class AiMessage(Base, TimestampMixin):
    __tablename__ = "ai_messages"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("ai_conversations.id", ondelete="CASCADE"), index=True, nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)  # user|assistant|system
    content: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str | None] = mapped_column(String(10))
    intent: Mapped[str | None] = mapped_column(String(60))
    mode: Mapped[str | None] = mapped_column(String(40))
    citations_json: Mapped[str | None] = mapped_column(Text)
    tools_json: Mapped[str | None] = mapped_column(Text)
    execution_id: Mapped[str | None] = mapped_column(
        ForeignKey("ai_executions.id", ondelete="SET NULL"))
    # Phase 07 assistant metadata (agent routing, honest provider mode,
    # follow-up prompts, and the original request for regeneration).
    agent: Mapped[str | None] = mapped_column(String(60))
    provider_mode: Mapped[str | None] = mapped_column(String(30))
    mode_label: Mapped[str | None] = mapped_column(String(200))
    followups_json: Mapped[str | None] = mapped_column(Text)
    request_json: Mapped[str | None] = mapped_column(Text)


class AiFeedback(Base, TimestampMixin):
    __tablename__ = "ai_feedback"
    __table_args__ = (CheckConstraint("rating IN (-1, 1)", name="ck_ai_feedback_rating"),
                      UniqueConstraint("message_id", "user_id", name="uq_ai_feedback_msg_user"))
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    message_id: Mapped[str] = mapped_column(
        ForeignKey("ai_messages.id", ondelete="CASCADE"), index=True, nullable=False)
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    rating: Mapped[int] = mapped_column(Integer, nullable=False)  # 1 | -1
    comment: Mapped[str | None] = mapped_column(Text)


class AiDataset(Base, TimestampMixin):
    """Registered training dataset. source_type REAL | SYNTHETIC_SMOKE —
    synthetic datasets can train smoke models that can never be approved
    or deployed (enforced in the registry lifecycle guards)."""
    __tablename__ = "ai_datasets"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    version: Mapped[str] = mapped_column(String(60), default="1", nullable=False)
    task: Mapped[str] = mapped_column(String(120), nullable=False)
    source_type: Mapped[str] = mapped_column(String(20), default="REAL", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="REGISTERED", nullable=False)
    schema_json: Mapped[str | None] = mapped_column(Text)
    row_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    storage_key: Mapped[str | None] = mapped_column(String(255))
    checksum: Mapped[str | None] = mapped_column(String(64))
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class AiEvaluation(Base, TimestampMixin):
    __tablename__ = "ai_evaluations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    model_version_id: Mapped[str | None] = mapped_column(
        ForeignKey("model_versions.id", ondelete="SET NULL"), index=True)
    dataset_id: Mapped[str | None] = mapped_column(
        ForeignKey("ai_datasets.id", ondelete="SET NULL"), index=True)
    kind: Mapped[str] = mapped_column(String(60), nullable=False)  # regression|retrieval|recommendation
    metrics_json: Mapped[str | None] = mapped_column(Text)
    report_json: Mapped[str | None] = mapped_column(Text)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class AdaptiveSession(Base, TimestampMixin):
    """IRT adaptive session. calibrated=False until item parameters come
    from a real calibration; difficulty-mapped parameters are labelled."""
    __tablename__ = "adaptive_sessions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    student_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    assessment_id: Mapped[str | None] = mapped_column(
        ForeignKey("assessments.id", ondelete="SET NULL"), index=True)
    subject: Mapped[str | None] = mapped_column(String(120))
    topic: Mapped[str | None] = mapped_column(String(160))
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", index=True, nullable=False)
    theta: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    theta_se: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    calibrated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    max_questions: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    current_question_id: Mapped[str | None] = mapped_column(
        ForeignKey("assessment_questions.id", ondelete="SET NULL"))


class AdaptiveResponse(Base, TimestampMixin):
    __tablename__ = "adaptive_responses"
    __table_args__ = (UniqueConstraint("session_id", "question_id",
                                       name="uq_adaptive_session_question"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    session_id: Mapped[str] = mapped_column(
        ForeignKey("adaptive_sessions.id", ondelete="CASCADE"), index=True, nullable=False)
    question_id: Mapped[str] = mapped_column(
        ForeignKey("assessment_questions.id", ondelete="CASCADE"), nullable=False)
    selected_option: Mapped[int] = mapped_column(Integer, nullable=False)
    is_correct: Mapped[bool] = mapped_column(Boolean, nullable=False)
    difficulty_b: Mapped[float] = mapped_column(Float, nullable=False)
    discrimination_a: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    theta_after: Mapped[float | None] = mapped_column(Float)
    topic: Mapped[str | None] = mapped_column(String(160))
