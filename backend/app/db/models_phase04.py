"""Phase 04 recommendation tables.

Kinds are singular everywhere in this phase: teacher | course | mentor |
resource. item_id points at TeacherProfile.id / TeacherService.id or
CatalogResource.id (courses) / ResearcherProfile.id / CatalogResource.id
(resources). JSON payloads are stored as Text, matching Phase 03 style.
No trained model is implied by these tables: scores come from the
transparent hybrid ranker in app.modules.phase04.
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import (Boolean, DateTime, Float, ForeignKey, Index, Integer,
                        String, Text, UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.now(timezone.utc)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now, nullable=False)


class StudentLearningProfile(Base, TimestampMixin):
    """Versioned snapshot of the structured profile used for ranking.

    Refreshed by hash-check on every Phase 04 read/generate, so assessment
    or preference changes are picked up without hooking the Phase 03 router.
    version increments only when profile_hash changes."""
    __tablename__ = "student_learning_profiles"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"),
                                         unique=True, index=True, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    profile_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    data_json: Mapped[str] = mapped_column(Text, nullable=False)
    completeness: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class CatalogResource(Base, TimestampMixin):
    """Internal course/resource catalog (sample rows are labelled is_sample)."""
    __tablename__ = "catalog_resources"
    __table_args__ = (Index("ix_catalog_kind_active", "item_type", "is_active"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    slug: Mapped[str] = mapped_column(String(140), unique=True, index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    subject: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    topics_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    difficulty: Mapped[str] = mapped_column(String(20), nullable=False)  # BEGINNER|INTERMEDIATE|ADVANCED
    required_skills_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    duration_hours: Mapped[float | None] = mapped_column(Float)
    format: Mapped[str | None] = mapped_column(String(60))
    item_type: Mapped[str] = mapped_column(String(20), index=True, nullable=False)  # COURSE|RESOURCE
    mode: Mapped[str] = mapped_column(String(20), default="ONLINE", nullable=False)
    provider: Mapped[str] = mapped_column(String(160), nullable=False)
    price_pkr: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_sample: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True, nullable=False)
    overview_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)


class RecommendationRun(Base, TimestampMixin):
    __tablename__ = "recommendation_runs"
    __table_args__ = (Index("ix_rec_run_user_created", "user_id", "created_at"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"),
                                         index=True, nullable=False)
    profile_version: Mapped[int] = mapped_column(Integer, nullable=False)
    profile_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    trigger: Mapped[str] = mapped_column(String(30), nullable=False)  # auto|manual|alternatives
    weights_json: Mapped[str] = mapped_column(Text, nullable=False)
    item_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duration_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    records = relationship("RecommendationRecord", back_populates="run",
                           cascade="all, delete-orphan")


class RecommendationRecord(Base, TimestampMixin):
    __tablename__ = "recommendation_records"
    __table_args__ = (Index("ix_rec_record_user_kind", "user_id", "kind"),
                      Index("ix_rec_record_run_rank", "run_id", "kind", "rank"))
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    run_id: Mapped[str] = mapped_column(ForeignKey("recommendation_runs.id", ondelete="CASCADE"),
                                        index=True, nullable=False)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"),
                                         index=True, nullable=False)
    kind: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    item_id: Mapped[str] = mapped_column(String(64), nullable=False)
    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    breakdown_json: Mapped[str] = mapped_column(Text, nullable=False)
    reasons_json: Mapped[str] = mapped_column(Text, nullable=False)
    title_snapshot: Mapped[str] = mapped_column(String(300), nullable=False)
    run = relationship("RecommendationRun", back_populates="records")


class SavedRecommendation(Base, TimestampMixin):
    __tablename__ = "saved_recommendations"
    __table_args__ = (UniqueConstraint("user_id", "kind", "item_id",
                                       name="uq_saved_rec_user_kind_item"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"),
                                         index=True, nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    item_id: Mapped[str] = mapped_column(String(64), nullable=False)
    title_snapshot: Mapped[str] = mapped_column(String(300), nullable=False)


class RecommendationFeedback(Base, TimestampMixin):
    __tablename__ = "recommendation_feedback"
    __table_args__ = (UniqueConstraint("user_id", "kind", "item_id", "action",
                                       name="uq_rec_feedback_user_kind_item_action"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"),
                                         index=True, nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    item_id: Mapped[str] = mapped_column(String(64), nullable=False)
    action: Mapped[str] = mapped_column(String(20), nullable=False)  # LIKE|DISLIKE|NOT_INTERESTED|RELEVANT


class InteractionSignal(Base, TimestampMixin):
    """Explicit collaborative-filtering signal. is_demo rows (if an operator
    ever seeds any) stay labelled; Phase 04 seeds none."""
    __tablename__ = "interaction_signals"
    __table_args__ = (UniqueConstraint("user_id", "kind", "item_id", "signal_type",
                                       name="uq_interaction_user_kind_item_type"),
                      Index("ix_interaction_kind_item", "kind", "item_id"))
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"),
                                         index=True, nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    item_id: Mapped[str] = mapped_column(String(64), nullable=False)
    signal_type: Mapped[str] = mapped_column(String(30), nullable=False)
    weight: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class LearningPath(Base, TimestampMixin):
    __tablename__ = "learning_paths"
    __table_args__ = (Index("ix_learning_path_user_status", "user_id", "status"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"),
                                         index=True, nullable=False)
    goal: Mapped[str] = mapped_column(String(200), nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", index=True, nullable=False)  # ACTIVE|ARCHIVED
    weekly_hours: Mapped[float] = mapped_column(Float, default=6.0, nullable=False)
    estimated_weeks: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_hours: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    profile_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    milestones = relationship("LearningMilestone", back_populates="path",
                              cascade="all, delete-orphan",
                              order_by="LearningMilestone.sort_order")


class LearningMilestone(Base, TimestampMixin):
    __tablename__ = "learning_milestones"
    __table_args__ = (Index("ix_milestone_path_order", "path_id", "sort_order"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    path_id: Mapped[str] = mapped_column(ForeignKey("learning_paths.id", ondelete="CASCADE"),
                                         index=True, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False)
    topic: Mapped[str] = mapped_column(String(240), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(120), nullable=False)
    prerequisites_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    priority: Mapped[int] = mapped_column(Integer, default=2, nullable=False)  # 1 high .. 3 low
    estimated_hours: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="PENDING", nullable=False)
    resource_ids_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    skip_reason: Mapped[str | None] = mapped_column(String(300))
    path = relationship("LearningPath", back_populates="milestones")
