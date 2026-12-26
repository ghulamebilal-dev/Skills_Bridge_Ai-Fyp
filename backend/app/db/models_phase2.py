"""Phase 2 entities: learning ecosystem on top of the Phase 1 schema.

Same database, portable types (JSON payloads stored as Text so SQLite tests
and PostgreSQL production behave identically). Sensitive wellbeing tables
(screening_results, consultation_notes) are deliberately separate with no
teacher-facing access path anywhere in the API.
"""
import enum
from datetime import datetime, time

from sqlalchemy import (Boolean, CheckConstraint, DateTime, Enum, Float,
                        ForeignKey, Index, Integer, String, Text, Time,
                        UniqueConstraint, text)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.models import TimestampMixin, _now, _uuid
from app.db.session import Base


class GoalStatus(str, enum.Enum):
    ACTIVE = "ACTIVE"; COMPLETED = "COMPLETED"; PAUSED = "PAUSED"; ARCHIVED = "ARCHIVED"


class EnrollmentStatus(str, enum.Enum):
    ACTIVE = "ACTIVE"; COMPLETED = "COMPLETED"; CANCELLED = "CANCELLED"
    PENDING_PAYMENT = "PENDING_PAYMENT"


class Difficulty(str, enum.Enum):
    EASY = "EASY"; MEDIUM = "MEDIUM"; HARD = "HARD"


class AttemptStatus(str, enum.Enum):
    IN_PROGRESS = "IN_PROGRESS"; SUBMITTED = "SUBMITTED"; EXPIRED = "EXPIRED"


class RequestStatus(str, enum.Enum):
    PENDING = "PENDING"; CONFIRMED = "CONFIRMED"; REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"; COMPLETED = "COMPLETED"


class PaymentStatus(str, enum.Enum):
    PENDING = "PENDING"; SUCCEEDED = "SUCCEEDED"; FAILED = "FAILED"
    REFUNDED = "REFUNDED"; PARTIALLY_REFUNDED = "PARTIALLY_REFUNDED"


class SessionStatus(str, enum.Enum):
    SCHEDULED = "SCHEDULED"; LIVE = "LIVE"; ENDED = "ENDED"; CANCELLED = "CANCELLED"


# ---------------------------------------------------------------- student ---
class LearningGoal(Base, TimestampMixin):
    __tablename__ = "learning_goals"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    subject_name: Mapped[str | None] = mapped_column(String(120))
    target_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[GoalStatus] = mapped_column(Enum(GoalStatus, native_enum=False, length=20),
                                               default=GoalStatus.ACTIVE, nullable=False)
    progress_percent: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


# ---------------------------------------------------------------- courses ---
class CourseModule(Base, TimestampMixin):
    __tablename__ = "course_modules"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    course_service_id: Mapped[str] = mapped_column(
        ForeignKey("teacher_services.id", ondelete="CASCADE"), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)  # Phase 06
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    lessons = relationship("Lesson", back_populates="module", cascade="all, delete-orphan",
                           order_by="Lesson.sort_order")


class Lesson(Base, TimestampMixin):
    __tablename__ = "lessons"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    module_id: Mapped[str] = mapped_column(ForeignKey("course_modules.id", ondelete="CASCADE"),
                                           index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    content: Mapped[str | None] = mapped_column(Text)
    video_url: Mapped[str | None] = mapped_column(String(500))
    duration_minutes: Mapped[int] = mapped_column(Integer, default=15, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_preview: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # Phase 06: video|text|pdf|presentation|external|file
    lesson_type: Mapped[str] = mapped_column(
        String(20), default="text", server_default="text", nullable=False)
    external_url: Mapped[str | None] = mapped_column(String(1000))
    module = relationship("CourseModule", back_populates="lessons")
    materials = relationship("LessonMaterial", back_populates="lesson", cascade="all, delete-orphan")


class LessonMaterial(Base, TimestampMixin):
    """Uploaded file in the private bucket; served only to the course owner,
    enrolled students, or admins through an authenticated endpoint."""
    __tablename__ = "lesson_materials"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    # Phase 06: lesson_id nullable for course-level materials.
    lesson_id: Mapped[str | None] = mapped_column(ForeignKey("lessons.id", ondelete="CASCADE"),
                                                  index=True)
    course_service_id: Mapped[str | None] = mapped_column(
        ForeignKey("teacher_services.id", ondelete="CASCADE"), index=True)
    uploaded_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    material_kind: Mapped[str] = mapped_column(
        String(30), default="file", server_default="file", nullable=False)
    is_demo: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(120), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    lesson = relationship("Lesson", back_populates="materials")


class Enrollment(Base, TimestampMixin):
    __tablename__ = "enrollments"
    __table_args__ = (UniqueConstraint("student_id", "course_service_id",
                                       name="uq_enrollment_student_course"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    course_service_id: Mapped[str] = mapped_column(
        ForeignKey("teacher_services.id", ondelete="CASCADE"), index=True, nullable=False)
    status: Mapped[EnrollmentStatus] = mapped_column(
        Enum(EnrollmentStatus, native_enum=False, length=20), default=EnrollmentStatus.ACTIVE, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_lesson_id: Mapped[str | None] = mapped_column(String(36))
    last_accessed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # Phase 06


class LessonProgress(Base, TimestampMixin):
    __tablename__ = "lesson_progress"
    __table_args__ = (UniqueConstraint("student_id", "lesson_id", name="uq_progress_student_lesson"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    lesson_id: Mapped[str] = mapped_column(ForeignKey("lessons.id", ondelete="CASCADE"), index=True, nullable=False)
    completed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Phase 06 video heartbeat/resume (server-capped; see phase06 services).
    video_position_seconds: Mapped[int] = mapped_column(
        Integer, default=0, server_default=text("0"), nullable=False)
    video_duration_seconds: Mapped[int | None] = mapped_column(Integer)
    watch_percent: Mapped[float] = mapped_column(
        Float, default=0.0, server_default=text("0"), nullable=False)
    last_heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# ------------------------------------------------------------- assessments ---
class Assessment(Base, TimestampMixin):
    __tablename__ = "assessments"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    course_service_id: Mapped[str | None] = mapped_column(ForeignKey("teacher_services.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    subject_name: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    topic: Mapped[str | None] = mapped_column(String(160), index=True)
    level_code: Mapped[str | None] = mapped_column(String(40))
    duration_minutes: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    require_all_answers: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    pass_percent: Mapped[int] = mapped_column(Integer, default=50, nullable=False)
    is_published: Mapped[bool] = mapped_column(Boolean, default=False, index=True, nullable=False)
    # Practice assessments feed the adaptive (IRT) item bank. Graded
    # assessments must never be adaptive-practice material: per-answer
    # correctness feedback would turn adaptive sessions into an answer-key
    # oracle for the graded attempt.
    is_practice: Mapped[bool] = mapped_column(Boolean, default=False, index=True, nullable=False)
    # Phase 06 LMS quiz fields (course-scoped rows created via /lms quizzes).
    available_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    available_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    results_visibility: Mapped[str] = mapped_column(
        String(20), default="immediate", server_default="immediate",
        nullable=False)  # immediate|after_grading|hidden
    is_demo: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False)
    questions = relationship("AssessmentQuestion", back_populates="assessment",
                             cascade="all, delete-orphan", order_by="AssessmentQuestion.sort_order")


class AssessmentQuestion(Base, TimestampMixin):
    __tablename__ = "assessment_questions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    assessment_id: Mapped[str] = mapped_column(ForeignKey("assessments.id", ondelete="CASCADE"),
                                               index=True, nullable=False)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    options_json: Mapped[str] = mapped_column(Text, nullable=False)  # JSON list[str]
    correct_option_index: Mapped[int] = mapped_column(Integer, nullable=False)
    difficulty: Mapped[Difficulty] = mapped_column(Enum(Difficulty, native_enum=False, length=20),
                                                   default=Difficulty.MEDIUM, nullable=False)
    topic: Mapped[str | None] = mapped_column(String(160), index=True)
    points: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    # IRT readiness: item parameters stay NULL until a calibrated model exists.
    irt_discrimination: Mapped[float | None] = mapped_column(Float)   # 2PL "a"
    irt_difficulty: Mapped[float | None] = mapped_column(Float)       # 1PL/2PL "b"
    # Phase 06: mcq|true_false|short_answer. Short-answer rows have
    # options_json="[]", correct_option_index=-1, correct_answer_text set
    # (reference answer for the manual grader; never sent to students).
    question_type: Mapped[str] = mapped_column(
        String(20), default="mcq", server_default="mcq", nullable=False)
    correct_answer_text: Mapped[str | None] = mapped_column(Text)
    explanation: Mapped[str | None] = mapped_column(Text)
    assessment = relationship("Assessment", back_populates="questions")


class AssessmentAttempt(Base, TimestampMixin):
    __tablename__ = "assessment_attempts"
    __table_args__ = (Index("ix_attempt_student_assessment", "student_id", "assessment_id"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    assessment_id: Mapped[str] = mapped_column(ForeignKey("assessments.id", ondelete="CASCADE"),
                                               index=True, nullable=False)
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    status: Mapped[AttemptStatus] = mapped_column(Enum(AttemptStatus, native_enum=False, length=20),
                                                  default=AttemptStatus.IN_PROGRESS, nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    score_points: Mapped[int | None] = mapped_column(Integer)
    max_points: Mapped[int | None] = mapped_column(Integer)
    percent: Mapped[float | None] = mapped_column(Float)
    passed: Mapped[bool | None] = mapped_column(Boolean)
    # Baseline ability estimate (not IRT); irt_theta stays NULL until calibrated.
    baseline_ability: Mapped[float | None] = mapped_column(Float)
    irt_theta: Mapped[float | None] = mapped_column(Float)
    # Phase 06 manual grading (short-answer quizzes).
    grading_status: Mapped[str] = mapped_column(
        String(20), default="auto_graded", server_default="auto_graded",
        nullable=False)  # auto_graded|pending_manual|graded
    graded_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    graded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AssessmentResponse(Base, TimestampMixin):
    """One row per answered question — the response history adaptive
    learning and a future IRT calibration will train on."""
    __tablename__ = "assessment_responses"
    __table_args__ = (UniqueConstraint("attempt_id", "question_id", name="uq_response_attempt_question"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    attempt_id: Mapped[str] = mapped_column(ForeignKey("assessment_attempts.id", ondelete="CASCADE"),
                                            index=True, nullable=False)
    question_id: Mapped[str] = mapped_column(ForeignKey("assessment_questions.id", ondelete="CASCADE"),
                                             nullable=False)
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    # Phase 06: nullable for short-answer responses (text_answer instead);
    # is_correct NULL until manual grading.
    selected_option_index: Mapped[int | None] = mapped_column(Integer)
    is_correct: Mapped[bool | None] = mapped_column(Boolean)
    text_answer: Mapped[str | None] = mapped_column(Text)
    awarded_points: Mapped[float | None] = mapped_column(Float)
    grader_feedback: Mapped[str | None] = mapped_column(Text)
    topic: Mapped[str | None] = mapped_column(String(160), index=True)
    difficulty: Mapped[str] = mapped_column(String(20), default="MEDIUM", nullable=False)


class KnowledgeGap(Base, TimestampMixin):
    __tablename__ = "knowledge_gaps"
    __table_args__ = (UniqueConstraint("student_id", "subject_name", "topic",
                                       name="uq_gap_student_subject_topic"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    subject_name: Mapped[str] = mapped_column(String(120), nullable=False)
    topic: Mapped[str] = mapped_column(String(160), nullable=False)
    accuracy_percent: Mapped[float] = mapped_column(Float, nullable=False)
    responses_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="OPEN", nullable=False)  # OPEN|IMPROVING|RESOLVED


# ------------------------------------------------------------ gamification ---
class XpEvent(Base, TimestampMixin):
    """Append-only XP ledger. The unique idempotency key makes duplicate
    awards (retries, double-clicks, replayed requests) impossible at DB level."""
    __tablename__ = "xp_events"
    __table_args__ = (CheckConstraint("points > 0", name="ck_xp_points_pos"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    action: Mapped[str] = mapped_column(String(60), nullable=False)
    points: Mapped[int] = mapped_column(Integer, nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(200), unique=True, nullable=False)
    detail: Mapped[str | None] = mapped_column(String(300))
    # Phase 05: subject/category tag (leaderboard subject window) + origin.
    category: Mapped[str | None] = mapped_column(String(80), index=True)
    source_type: Mapped[str | None] = mapped_column(String(60))
    source_id: Mapped[str | None] = mapped_column(String(64))


class Badge(Base, TimestampMixin):
    __tablename__ = "badges"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    code: Mapped[str] = mapped_column(String(60), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    icon: Mapped[str] = mapped_column(String(60), default="award", nullable=False)
    # Phase 05 badge definition extension.
    category: Mapped[str] = mapped_column(String(40), default="general",
                                          server_default="general", nullable=False)
    condition_type: Mapped[str | None] = mapped_column(String(60))
    condition_threshold: Mapped[int] = mapped_column(Integer, default=1,
                                                     server_default="1", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True,
                                            server_default=text("true"), nullable=False)


class StudentBadge(Base, TimestampMixin):
    __tablename__ = "student_badges"
    __table_args__ = (UniqueConstraint("student_id", "badge_id", name="uq_student_badge"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    badge_id: Mapped[str] = mapped_column(ForeignKey("badges.id", ondelete="CASCADE"), nullable=False)
    awarded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    badge = relationship("Badge")


class GamificationGoal(Base, TimestampMixin):
    """Daily/weekly learning goals (student-set, never punitive)."""
    __tablename__ = "gamification_goals"
    __table_args__ = (UniqueConstraint("student_id", "period", name="uq_gam_goal_student_period"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    period: Mapped[str] = mapped_column(String(10), nullable=False)  # DAILY | WEEKLY
    target_xp: Mapped[int] = mapped_column(Integer, default=50, nullable=False)


class Challenge(Base, TimestampMixin):
    __tablename__ = "challenges"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    code: Mapped[str] = mapped_column(String(60), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    action: Mapped[str] = mapped_column(String(60), nullable=False)  # xp action counted
    target_count: Mapped[int] = mapped_column(Integer, nullable=False)
    reward_xp: Mapped[int] = mapped_column(Integer, default=50, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # Phase 05 challenge extension. Legacy rows are ONE_OFF lifetime
    # challenges whose metric falls back to the xp `action` counted.
    period_type: Mapped[str] = mapped_column(String(10), default="ONE_OFF",
                                             server_default="ONE_OFF", nullable=False)
    metric: Mapped[str | None] = mapped_column(String(60))
    difficulty: Mapped[str] = mapped_column(String(20), default="MEDIUM",
                                            server_default="MEDIUM", nullable=False)
    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_template: Mapped[bool] = mapped_column(Boolean, default=False,
                                              server_default=text("false"), nullable=False)


class ChallengeCompletion(Base, TimestampMixin):
    __tablename__ = "challenge_completions"
    __table_args__ = (UniqueConstraint("student_id", "challenge_id", name="uq_challenge_completion"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    challenge_id: Mapped[str] = mapped_column(ForeignKey("challenges.id", ondelete="CASCADE"), nullable=False)
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


# ---------------------------------------------------------------- research ---
class MentorshipRequest(Base, TimestampMixin):
    __tablename__ = "mentorship_requests"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    mentor_teacher_id: Mapped[str] = mapped_column(ForeignKey("teacher_profiles.id", ondelete="CASCADE"),
                                                   index=True, nullable=False)
    research_domain: Mapped[str] = mapped_column(String(160), nullable=False)
    message: Mapped[str | None] = mapped_column(Text)
    status: Mapped[RequestStatus] = mapped_column(Enum(RequestStatus, native_enum=False, length=20),
                                                  default=RequestStatus.PENDING, index=True, nullable=False)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MentorshipSession(Base, TimestampMixin):
    __tablename__ = "mentorship_sessions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    mentorship_id: Mapped[str] = mapped_column(ForeignKey("mentorship_requests.id", ondelete="CASCADE"),
                                               index=True, nullable=False)
    scheduled_by: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    agenda: Mapped[str | None] = mapped_column(Text)
    status: Mapped[RequestStatus] = mapped_column(Enum(RequestStatus, native_enum=False, length=20),
                                                  default=RequestStatus.CONFIRMED, nullable=False)
    progress_note: Mapped[str | None] = mapped_column(Text)


class ResearchGoal(Base, TimestampMixin):
    __tablename__ = "research_goals"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    mentorship_id: Mapped[str | None] = mapped_column(ForeignKey("mentorship_requests.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[GoalStatus] = mapped_column(Enum(GoalStatus, native_enum=False, length=20),
                                               default=GoalStatus.ACTIVE, nullable=False)
    progress_percent: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class ResearchProject(Base, TimestampMixin):
    __tablename__ = "research_projects"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    mentorship_id: Mapped[str | None] = mapped_column(ForeignKey("mentorship_requests.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    domain: Mapped[str | None] = mapped_column(String(160))


class ResearchProjectMember(Base, TimestampMixin):
    __tablename__ = "research_project_members"
    __table_args__ = (UniqueConstraint("project_id", "user_id", name="uq_project_member"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(ForeignKey("research_projects.id", ondelete="CASCADE"),
                                            index=True, nullable=False)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    role_in_project: Mapped[str] = mapped_column(String(40), default="COLLABORATOR", nullable=False)


class ResearchDocument(Base, TimestampMixin):
    __tablename__ = "research_documents"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(ForeignKey("research_projects.id", ondelete="CASCADE"),
                                            index=True, nullable=False)
    uploaded_by: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(120), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)


# --------------------------------------------------------------- wellbeing ---
class PsychologistAvailability(Base):
    __tablename__ = "psychologist_availability"
    __table_args__ = (CheckConstraint("end_time > start_time", name="ck_psy_availability_window"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    psychologist_id: Mapped[str] = mapped_column(
        ForeignKey("psychologist_profiles.id", ondelete="CASCADE"), index=True, nullable=False)
    weekday: Mapped[int] = mapped_column(Integer, nullable=False)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Karachi", nullable=False)


class ConsentRecord(Base, TimestampMixin):
    __tablename__ = "consent_records"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    consent_type: Mapped[str] = mapped_column(String(60), index=True, nullable=False)
    # screening | share_with_psychologist | consultation_notes | leaderboard
    granted: Mapped[bool] = mapped_column(Boolean, nullable=False)
    psychologist_id: Mapped[str | None] = mapped_column(String(36))  # profile id when scoped
    detail: Mapped[str | None] = mapped_column(Text)


class WellbeingAppointment(Base, TimestampMixin):
    __tablename__ = "wellbeing_appointments"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    psychologist_id: Mapped[str] = mapped_column(
        ForeignKey("psychologist_profiles.id", ondelete="CASCADE"), index=True, nullable=False)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)  # student-written, visible to chosen psychologist only
    status: Mapped[RequestStatus] = mapped_column(Enum(RequestStatus, native_enum=False, length=20),
                                                  default=RequestStatus.PENDING, index=True, nullable=False)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ScreeningResult(Base, TimestampMixin):
    """SENSITIVE. Separate table, strict access: the student themselves, and a
    psychologist only with explicit share consent. Never teachers, never
    admin detail views, never gamification (calm-mode flag only)."""
    __tablename__ = "screening_results"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    instrument: Mapped[str] = mapped_column(String(20), nullable=False)  # PHQ9 | GAD7
    answers_json: Mapped[str] = mapped_column(Text, nullable=False)
    total_score: Mapped[int] = mapped_column(Integer, nullable=False)
    score_band: Mapped[str] = mapped_column(String(60), nullable=False)
    safety_guidance_shown: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class ConsultationNote(Base, TimestampMixin):
    """SENSITIVE. Authoring psychologist only (plus student if consent allows
    sharing); admins have NO access — enforced in the wellbeing router."""
    __tablename__ = "consultation_notes"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    appointment_id: Mapped[str] = mapped_column(
        ForeignKey("wellbeing_appointments.id", ondelete="CASCADE"), index=True, nullable=False)
    psychologist_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    note: Mapped[str] = mapped_column(Text, nullable=False)
    shared_with_student: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


# --------------------------------------------------------------- classroom ---
class ClassroomSession(Base, TimestampMixin):
    __tablename__ = "classroom_sessions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    host_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    booking_id: Mapped[str | None] = mapped_column(ForeignKey("bookings.id", ondelete="SET NULL"))
    trial_id: Mapped[str | None] = mapped_column(ForeignKey("trial_requests.id", ondelete="SET NULL"))
    course_service_id: Mapped[str | None] = mapped_column(ForeignKey("teacher_services.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    scheduled_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    scheduled_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[SessionStatus] = mapped_column(Enum(SessionStatus, native_enum=False, length=20),
                                                  default=SessionStatus.SCHEDULED, index=True, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    participants = relationship("ClassroomParticipant", back_populates="session",
                                cascade="all, delete-orphan")


class ClassroomParticipant(Base, TimestampMixin):
    __tablename__ = "classroom_participants"
    __table_args__ = (UniqueConstraint("session_id", "user_id", name="uq_classroom_participant"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    session_id: Mapped[str] = mapped_column(ForeignKey("classroom_sessions.id", ondelete="CASCADE"),
                                            index=True, nullable=False)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    role_in_session: Mapped[str] = mapped_column(String(20), default="PARTICIPANT", nullable=False)
    joined_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    left_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attended: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    session = relationship("ClassroomSession", back_populates="participants")


# ---------------------------------------------------------------- payments ---
class PaymentTransaction(Base, TimestampMixin):
    """SANDBOX ONLY. No raw card data is ever accepted or stored."""
    __tablename__ = "payment_transactions"
    __table_args__ = (CheckConstraint("amount_pkr >= 0", name="ck_payment_amount_nonneg"),
                      CheckConstraint("refunded_pkr <= amount_pkr",
                                      name="ck_payment_refund_cap"),
                      CheckConstraint("refunded_pkr >= 0",
                                      name="ck_payment_refunded_nonneg"),
                      Index("ix_payment_payer_status", "payer_id", "status"))
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    payer_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    payee_teacher_id: Mapped[str | None] = mapped_column(ForeignKey("teacher_profiles.id", ondelete="SET NULL"))
    booking_id: Mapped[str | None] = mapped_column(ForeignKey("bookings.id", ondelete="SET NULL"), index=True)
    course_service_id: Mapped[str | None] = mapped_column(ForeignKey("teacher_services.id", ondelete="SET NULL"))
    amount_pkr: Mapped[int] = mapped_column(Integer, nullable=False)
    refunded_pkr: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[PaymentStatus] = mapped_column(Enum(PaymentStatus, native_enum=False, length=30),
                                                  default=PaymentStatus.PENDING, index=True, nullable=False)
    is_sandbox: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    provider: Mapped[str] = mapped_column(String(60), default="sandbox", nullable=False)
    provider_reference: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    # Provider payment reference (e.g. Stripe PaymentIntent pi_...) recorded
    # from signed webhooks so refund webhooks can be matched reliably.
    provider_payment_reference: Mapped[str | None] = mapped_column(
        String(120), index=True)
    description: Mapped[str | None] = mapped_column(String(300))


class Announcement(Base, TimestampMixin):
    __tablename__ = "announcements"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    audience_role: Mapped[str | None] = mapped_column(String(20))  # NULL = everyone
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # Phase 06 course announcements (NULL = platform announcement).
    course_service_id: Mapped[str | None] = mapped_column(
        ForeignKey("teacher_services.id", ondelete="CASCADE"), index=True)
    is_hidden: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False)


# --------------------------------------------------------- AI/ML readiness ---
class LearningActivityEvent(Base, TimestampMixin):
    __tablename__ = "learning_activity_events"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    event_type: Mapped[str] = mapped_column(String(60), index=True, nullable=False)
    entity_type: Mapped[str | None] = mapped_column(String(60))
    entity_id: Mapped[str | None] = mapped_column(String(64))
    metadata_json: Mapped[str | None] = mapped_column(Text)


class StudentFeatureRecord(Base, TimestampMixin):
    """Feature snapshot for future ML. Values are computed transparently from
    real activity; no model consumes them yet."""
    __tablename__ = "student_feature_records"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    features_json: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(String(60), default="baseline_rules", nullable=False)


class RecommendationResult(Base, TimestampMixin):
    __tablename__ = "recommendation_results"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    kind: Mapped[str] = mapped_column(String(40), nullable=False)  # teacher|service|course|activity
    entity_id: Mapped[str] = mapped_column(String(64), nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    method: Mapped[str] = mapped_column(String(60), default="baseline_rules", nullable=False)
    model_version_id: Mapped[str | None] = mapped_column(String(36))  # NULL until a real model exists


class ModelMetadata(Base, TimestampMixin):
    __tablename__ = "model_metadata"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    task: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)


class ModelVersion(Base, TimestampMixin):
    __tablename__ = "model_versions"
    __table_args__ = (UniqueConstraint("model_id", "version", name="uq_model_version"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    model_id: Mapped[str] = mapped_column(ForeignKey("model_metadata.id", ondelete="CASCADE"), nullable=False)
    version: Mapped[str] = mapped_column(String(60), nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="REGISTERED", nullable=False)
    # Metrics stay NULL until a real trained model is evaluated — never faked.
    metrics_json: Mapped[str | None] = mapped_column(Text)
    artifact_uri: Mapped[str | None] = mapped_column(String(500))
    # Phase 3 registry extensions (all nullable; NOT_CONFIGURED seed rows
    # leave them NULL). dataset_id references ai_datasets (models_phase3).
    dataset_id: Mapped[str | None] = mapped_column(
        ForeignKey("ai_datasets.id", ondelete="SET NULL"))
    config_json: Mapped[str | None] = mapped_column(Text)
    feature_schema_json: Mapped[str | None] = mapped_column(Text)
    trained_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    previous_version_id: Mapped[str | None] = mapped_column(
        ForeignKey("model_versions.id", ondelete="SET NULL"))
    artifact_checksum: Mapped[str | None] = mapped_column(String(64))


class InferenceLog(Base, TimestampMixin):
    __tablename__ = "inference_logs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    model_version_id: Mapped[str | None] = mapped_column(ForeignKey("model_versions.id", ondelete="SET NULL"))
    student_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    input_summary: Mapped[str | None] = mapped_column(Text)
    output_summary: Mapped[str | None] = mapped_column(Text)
    latency_ms: Mapped[int | None] = mapped_column(Integer)


class AiConversation(Base, TimestampMixin):
    __tablename__ = "ai_conversations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    title: Mapped[str | None] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(30), default="OPEN", nullable=False)
    # Phase 07: course-scoped assistant conversations share this table;
    # source distinguishes legacy Phase 3 rows from Phase 07 rows.
    course_id: Mapped[str | None] = mapped_column(
        ForeignKey("teacher_services.id", ondelete="SET NULL"), index=True)
    source: Mapped[str] = mapped_column(String(20), default="legacy",
                                        server_default="legacy", nullable=False)


class RetrievedDocumentRef(Base, TimestampMixin):
    __tablename__ = "retrieved_document_refs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("ai_conversations.id", ondelete="CASCADE"),
                                                 index=True, nullable=False)
    document_type: Mapped[str] = mapped_column(String(60), nullable=False)
    document_id: Mapped[str] = mapped_column(String(64), nullable=False)
    relevance_score: Mapped[float | None] = mapped_column(Float)


class AgentExecutionTrace(Base, TimestampMixin):
    __tablename__ = "agent_execution_traces"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    conversation_id: Mapped[str | None] = mapped_column(ForeignKey("ai_conversations.id", ondelete="SET NULL"))
    agent_name: Mapped[str] = mapped_column(String(120), nullable=False)
    step: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="RECORDED", nullable=False)
    detail_json: Mapped[str | None] = mapped_column(Text)
