"""Phase 06 LMS entities. Courses/modules/lessons/enrolments/progress/
assessments/announcements/reports/reviews are the existing tables extended
with columns (see docs/PHASE06_AUDIT.md); only genuinely new concepts get
new tables here. Portable types only (JSON as Text), like earlier phases."""
from datetime import datetime

from sqlalchemy import (Boolean, CheckConstraint, DateTime, Float, ForeignKey,
                        Index, Integer, String, Text, UniqueConstraint, text)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models import TimestampMixin, _now, _uuid
from app.db.session import Base


class CourseCategory(Base, TimestampMixin):
    __tablename__ = "course_categories"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    slug: Mapped[str] = mapped_column(String(120), unique=True, index=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True,
                                            server_default=text("true"), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class CoursePrerequisite(Base, TimestampMixin):
    __tablename__ = "course_prerequisites"
    __table_args__ = (
        UniqueConstraint("course_service_id", "prerequisite_course_service_id",
                         name="uq_course_prerequisite"),
        CheckConstraint("course_service_id != prerequisite_course_service_id",
                        name="ck_prerequisite_not_self"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    course_service_id: Mapped[str] = mapped_column(
        ForeignKey("teacher_services.id", ondelete="CASCADE"), index=True, nullable=False)
    prerequisite_course_service_id: Mapped[str] = mapped_column(
        ForeignKey("teacher_services.id", ondelete="CASCADE"), index=True, nullable=False)


class CourseCompletionConfig(Base, TimestampMixin):
    """Per-course completion requirements, evaluated server-side.
    Defaults reproduce legacy behaviour (100% lessons, nothing else)."""
    __tablename__ = "course_completion_configs"
    __table_args__ = (UniqueConstraint("course_service_id",
                                       name="uq_completion_config_course"),
                      CheckConstraint("required_lesson_percent BETWEEN 1 AND 100",
                                      name="ck_completion_lesson_percent"))
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    course_service_id: Mapped[str] = mapped_column(
        ForeignKey("teacher_services.id", ondelete="CASCADE"), nullable=False)
    required_lesson_percent: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    require_all_assignments: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False)
    require_all_quizzes_passed: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False)
    min_attendance_percent: Mapped[int | None] = mapped_column(Integer)


class LessonNote(Base, TimestampMixin):
    __tablename__ = "lesson_notes"
    __table_args__ = (UniqueConstraint("student_id", "lesson_id",
                                       name="uq_lesson_note_student_lesson"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"),
                                            index=True, nullable=False)
    lesson_id: Mapped[str] = mapped_column(ForeignKey("lessons.id", ondelete="CASCADE"),
                                           index=True, nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)


class LiveClass(Base, TimestampMixin):
    """Scheduled live class for a course. provider_type=external_link means
    the teacher pasted a Zoom/Meet/Teams URL; host_url is NEVER returned to
    students. provider_type=env_api rows are only created when the env
    meeting provider is configured (otherwise creation is refused with a
    not_configured error — nothing is faked)."""
    __tablename__ = "live_classes"
    __table_args__ = (Index("ix_live_class_course_start", "course_service_id", "starts_at"),
                      CheckConstraint("duration_minutes > 0", name="ck_live_duration_pos"))
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    course_service_id: Mapped[str] = mapped_column(
        ForeignKey("teacher_services.id", ondelete="CASCADE"), index=True, nullable=False)
    module_id: Mapped[str | None] = mapped_column(
        ForeignKey("course_modules.id", ondelete="SET NULL"))
    host_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"),
                                              index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    duration_minutes: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Karachi", nullable=False)
    provider_type: Mapped[str] = mapped_column(String(20), default="external_link",
                                               nullable=False)  # external_link|env_api
    participant_url: Mapped[str | None] = mapped_column(String(1000))
    host_url: Mapped[str | None] = mapped_column(String(1000))
    provider_meeting_id: Mapped[str | None] = mapped_column(String(200))
    provider_status: Mapped[str | None] = mapped_column(String(40))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    recording_url: Mapped[str | None] = mapped_column(String(1000))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False,
                                          server_default=text("false"), nullable=False)


class LiveClassJoinEvent(Base, TimestampMixin):
    """Evidence a user clicked join. NEVER creates/updates attendance."""
    __tablename__ = "live_class_join_events"
    __table_args__ = (Index("ix_join_event_class_user", "live_class_id", "user_id"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    live_class_id: Mapped[str] = mapped_column(ForeignKey("live_classes.id", ondelete="CASCADE"),
                                               index=True, nullable=False)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"),
                                         index=True, nullable=False)
    role_in_class: Mapped[str] = mapped_column(String(20), default="student", nullable=False)
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now,
                                                nullable=False)


class AttendanceRecord(Base, TimestampMixin):
    """Teacher-marked attendance only (present|absent|late|excused)."""
    __tablename__ = "attendance_records"
    __table_args__ = (UniqueConstraint("live_class_id", "student_id",
                                       name="uq_attendance_class_student"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    live_class_id: Mapped[str] = mapped_column(ForeignKey("live_classes.id", ondelete="CASCADE"),
                                               index=True, nullable=False)
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"),
                                            index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    marked_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    note: Mapped[str | None] = mapped_column(String(500))


class Assignment(Base, TimestampMixin):
    __tablename__ = "assignments"
    __table_args__ = (Index("ix_assignment_course_deadline", "course_service_id", "deadline"),
                      CheckConstraint("max_marks > 0", name="ck_assignment_max_marks_pos"))
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    course_service_id: Mapped[str] = mapped_column(
        ForeignKey("teacher_services.id", ondelete="CASCADE"), index=True, nullable=False)
    module_id: Mapped[str | None] = mapped_column(
        ForeignKey("course_modules.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    instructions: Mapped[str] = mapped_column(Text, nullable=False)
    deadline: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    max_marks: Mapped[float] = mapped_column(Float, default=100.0, nullable=False)
    allowed_formats_json: Mapped[str | None] = mapped_column(Text)  # JSON list of extensions
    submission_type: Mapped[str] = mapped_column(String(20), default="either",
                                                 nullable=False)  # text|file|either
    allow_update_before_deadline: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("true"), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="draft", index=True,
                                        nullable=False)  # draft|published
    reference_material_id: Mapped[str | None] = mapped_column(
        ForeignKey("lesson_materials.id", ondelete="SET NULL"))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False,
                                          server_default=text("false"), nullable=False)


class AssignmentSubmission(Base, TimestampMixin):
    __tablename__ = "assignment_submissions"
    __table_args__ = (UniqueConstraint("assignment_id", "student_id",
                                       name="uq_submission_assignment_student"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    assignment_id: Mapped[str] = mapped_column(ForeignKey("assignments.id", ondelete="CASCADE"),
                                               index=True, nullable=False)
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"),
                                            index=True, nullable=False)
    text_body: Mapped[str | None] = mapped_column(Text)
    storage_key: Mapped[str | None] = mapped_column(String(255), unique=True)
    original_filename: Mapped[str | None] = mapped_column(String(255))
    content_type: Mapped[str | None] = mapped_column(String(120))
    size_bytes: Mapped[int | None] = mapped_column(Integer)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now,
                                                   nullable=False)
    is_late: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # submitted|under_review|evaluated|revision_required (pending/late are
    # computed display states: no row = pending, submitted+is_late = late)
    status: Mapped[str] = mapped_column(String(30), default="submitted", index=True,
                                        nullable=False)
    marks: Mapped[float | None] = mapped_column(Float)
    feedback: Mapped[str | None] = mapped_column(Text)
    evaluated_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    evaluated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DiscussionThread(Base, TimestampMixin):
    __tablename__ = "discussion_threads"
    __table_args__ = (Index("ix_thread_course_created", "course_service_id", "created_at"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    course_service_id: Mapped[str] = mapped_column(
        ForeignKey("teacher_services.id", ondelete="CASCADE"), index=True, nullable=False)
    lesson_id: Mapped[str | None] = mapped_column(ForeignKey("lessons.id", ondelete="SET NULL"))
    author_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"),
                                           index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    is_hidden: Mapped[bool] = mapped_column(Boolean, default=False,
                                            server_default=text("false"), nullable=False)
    hidden_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    hidden_reason: Mapped[str | None] = mapped_column(String(500))


class DiscussionReply(Base, TimestampMixin):
    __tablename__ = "discussion_replies"
    __table_args__ = (Index("ix_reply_thread_created", "thread_id", "created_at"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    thread_id: Mapped[str] = mapped_column(ForeignKey("discussion_threads.id", ondelete="CASCADE"),
                                           index=True, nullable=False)
    author_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"),
                                           nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    is_hidden: Mapped[bool] = mapped_column(Boolean, default=False,
                                            server_default=text("false"), nullable=False)
    hidden_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    hidden_reason: Mapped[str | None] = mapped_column(String(500))


class CourseCertificate(Base, TimestampMixin):
    __tablename__ = "course_certificates"
    __table_args__ = (UniqueConstraint("student_id", "course_service_id",
                                       name="uq_certificate_student_course"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"),
                                            index=True, nullable=False)
    course_service_id: Mapped[str] = mapped_column(
        ForeignKey("teacher_services.id", ondelete="CASCADE"), index=True, nullable=False)
    enrollment_id: Mapped[str | None] = mapped_column(
        ForeignKey("enrollments.id", ondelete="SET NULL"))
    verification_id: Mapped[str] = mapped_column(String(40), unique=True, index=True,
                                                 nullable=False)
    verification_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    name_on_certificate: Mapped[str] = mapped_column(String(160), nullable=False)
    course_title: Mapped[str] = mapped_column(String(200), nullable=False)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now,
                                                nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="valid", index=True,
                                        nullable=False)  # valid|revoked
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    revoke_reason: Mapped[str | None] = mapped_column(String(500))
