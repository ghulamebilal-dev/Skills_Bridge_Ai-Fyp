"""Phase 03 student journey: onboarding, adaptive skill assessment (IRT),
results, and learning goals/preferences.

Single source of truth notes:
- Academic level / institution / interests / goals are mirrored onto the
  Phase 2 StudentProfile row on every save so profile pages and dashboards
  never diverge; this module's tables hold the richer journey state.
- SkillQuestion.correct_option_index and explanation are server-only until
  an attempt is completed (enforced in the phase03 router serializers).
- IRT parameters are PROVISIONAL (assigned by difficulty band at seed time,
  see docs/ADAPTIVE_ASSESSMENT_MODEL.md) - not calibrated measurement.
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


class StudentOnboarding(Base, TimestampMixin):
    __tablename__ = "student_onboarding"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"),
                                         unique=True, index=True, nullable=False)
    # Step 1 academic
    academic_level: Mapped[str | None] = mapped_column(String(40))
    institution: Mapped[str | None] = mapped_column(String(200))
    degree_program: Mapped[str | None] = mapped_column(String(160))
    current_semester: Mapped[str | None] = mapped_column(String(60))
    previous_background: Mapped[str | None] = mapped_column(String(300))
    relevant_experience: Mapped[str | None] = mapped_column(Text)
    # Step 2 technical: JSON {skill: level} + named programming languages
    technical_skills: Mapped[str | None] = mapped_column(Text)
    programming_languages: Mapped[str | None] = mapped_column(Text)  # JSON list
    # Step 3 interests: JSON list
    learning_interests: Mapped[str | None] = mapped_column(Text)
    current_step: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="IN_PROGRESS",
                                        index=True, nullable=False)  # IN_PROGRESS|COMPLETED
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class StudentPreferences(Base, TimestampMixin):
    __tablename__ = "student_preferences"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"),
                                         unique=True, index=True, nullable=False)
    goals: Mapped[str | None] = mapped_column(Text)  # JSON list
    custom_goal: Mapped[str | None] = mapped_column(String(300))
    budget: Mapped[str | None] = mapped_column(String(20))  # FREE|LOW|MEDIUM|PREMIUM
    learning_mode: Mapped[str | None] = mapped_column(String(20))  # ONLINE|PHYSICAL|HYBRID
    available_days: Mapped[str | None] = mapped_column(Text)  # JSON list of weekday names
    preferred_start: Mapped[str | None] = mapped_column(String(10))  # HH:MM
    preferred_end: Mapped[str | None] = mapped_column(String(10))
    daily_minutes: Mapped[int | None] = mapped_column(Integer)
    weekly_hours: Mapped[float | None] = mapped_column(Float)
    research_mode: Mapped[bool | None] = mapped_column(Boolean)
    research_domains: Mapped[str | None] = mapped_column(Text)  # JSON list
    current_step: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="IN_PROGRESS",
                                        index=True, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SkillQuestion(Base, TimestampMixin):
    """Adaptive-assessment item bank. Provisional 2PL parameters."""
    __tablename__ = "skill_questions"
    __table_args__ = (Index("ix_skill_q_category_difficulty", "category", "difficulty"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    slug: Mapped[str] = mapped_column(String(120), unique=True, index=True, nullable=False)
    category: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    difficulty: Mapped[str] = mapped_column(String(20), nullable=False)  # EASY|MEDIUM|HARD
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    options_json: Mapped[str] = mapped_column(Text, nullable=False)
    correct_option_index: Mapped[int] = mapped_column(Integer, nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    irt_a: Mapped[float] = mapped_column(Float, nullable=False)  # discrimination
    irt_b: Mapped[float] = mapped_column(Float, nullable=False)  # difficulty
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True, nullable=False)


class SkillAttempt(Base, TimestampMixin):
    __tablename__ = "skill_attempts"
    __table_args__ = (Index("ix_skill_attempt_user_status", "user_id", "status"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"),
                                         index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="IN_PROGRESS",
                                        index=True, nullable=False)  # IN_PROGRESS|COMPLETED
    prior_theta: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    theta: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    standard_error: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    current_question_id: Mapped[str | None] = mapped_column(
        ForeignKey("skill_questions.id", ondelete="SET NULL"))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    total_questions: Mapped[int | None] = mapped_column(Integer)
    correct_count: Mapped[int | None] = mapped_column(Integer)
    score_percent: Mapped[float | None] = mapped_column(Float)
    skill_level: Mapped[str | None] = mapped_column(String(30))
    responses = relationship("SkillResponse", back_populates="attempt",
                             cascade="all, delete-orphan",
                             order_by="SkillResponse.sequence")
    category_results = relationship("SkillCategoryResult", back_populates="attempt",
                                    cascade="all, delete-orphan")


class SkillResponse(Base, TimestampMixin):
    __tablename__ = "skill_responses"
    __table_args__ = (UniqueConstraint("attempt_id", "question_id",
                                       name="uq_skill_response_attempt_question"),
                      UniqueConstraint("attempt_id", "sequence",
                                       name="uq_skill_response_attempt_sequence"))
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    attempt_id: Mapped[str] = mapped_column(ForeignKey("skill_attempts.id", ondelete="CASCADE"),
                                            index=True, nullable=False)
    question_id: Mapped[str] = mapped_column(ForeignKey("skill_questions.id", ondelete="CASCADE"),
                                             nullable=False)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    category: Mapped[str] = mapped_column(String(80), nullable=False)
    selected_option_index: Mapped[int] = mapped_column(Integer, nullable=False)
    is_correct: Mapped[bool] = mapped_column(Boolean, nullable=False)
    theta_after: Mapped[float] = mapped_column(Float, nullable=False)
    se_after: Mapped[float] = mapped_column(Float, nullable=False)
    answered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    attempt = relationship("SkillAttempt", back_populates="responses")
    question = relationship("SkillQuestion")


class SkillCategoryResult(Base, TimestampMixin):
    __tablename__ = "skill_category_results"
    __table_args__ = (UniqueConstraint("attempt_id", "category",
                                       name="uq_skill_category_attempt_category"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    attempt_id: Mapped[str] = mapped_column(ForeignKey("skill_attempts.id", ondelete="CASCADE"),
                                            index=True, nullable=False)
    category: Mapped[str] = mapped_column(String(80), nullable=False)
    asked: Mapped[int] = mapped_column(Integer, nullable=False)
    correct: Mapped[int] = mapped_column(Integer, nullable=False)
    percent: Mapped[float] = mapped_column(Float, nullable=False)
    category_theta: Mapped[float | None] = mapped_column(Float)
    classification: Mapped[str] = mapped_column(String(20), nullable=False)  # STRONG|INTERMEDIATE|WEAK
    attempt = relationship("SkillAttempt", back_populates="category_results")
