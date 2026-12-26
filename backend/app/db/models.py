"""All Phase 1 entities. PostgreSQL is the production database; the schema
uses only portable types so the test-suite can run on SQLite when PostgreSQL
is unavailable (disclosed in docs/TESTING.md)."""
import enum
import uuid
from datetime import datetime, time, timezone

from sqlalchemy import (Boolean, CheckConstraint, DateTime, Enum, Float,
                        ForeignKey, Index, Integer, String, Text,
                        Time, UniqueConstraint, text)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Role(str, enum.Enum):
    STUDENT = "STUDENT"; TEACHER = "TEACHER"; ADMIN = "ADMIN"; PSYCHOLOGIST = "PSYCHOLOGIST"
    RESEARCHER = "RESEARCHER"  # Researcher / Mentor (Phase 01 exact-UI brief)


class AccountStatus(str, enum.Enum):
    ACTIVE = "ACTIVE"; SUSPENDED = "SUSPENDED"; DISABLED = "DISABLED"


class VerificationStatus(str, enum.Enum):
    PENDING = "PENDING"; UNDER_REVIEW = "UNDER_REVIEW"; VERIFIED = "VERIFIED"
    REJECTED = "REJECTED"; SUSPENDED = "SUSPENDED"


class ListingStatus(str, enum.Enum):
    DRAFT = "DRAFT"; PENDING_REVIEW = "PENDING_REVIEW"; APPROVED = "APPROVED"
    REJECTED = "REJECTED"; ARCHIVED = "ARCHIVED"
    SUSPENDED = "SUSPENDED"  # Phase 06 LMS: admin-suspended published course


class ServiceKind(str, enum.Enum):
    SERVICE = "SERVICE"; COURSE = "COURSE"; WORKSHOP = "WORKSHOP"; SEMINAR = "SEMINAR"


class TeachingMode(str, enum.Enum):
    ONLINE = "ONLINE"; IN_PERSON = "IN_PERSON"; HYBRID = "HYBRID"


class BookingStatus(str, enum.Enum):
    PENDING = "PENDING"; CONFIRMED = "CONFIRMED"; REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"; COMPLETED = "COMPLETED"


class CredentialStatus(str, enum.Enum):
    PENDING = "PENDING"; APPROVED = "APPROVED"; REJECTED = "REJECTED"


class ReportStatus(str, enum.Enum):
    OPEN = "OPEN"; REVIEWING = "REVIEWING"; RESOLVED = "RESOLVED"; DISMISSED = "DISMISSED"


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now, nullable=False)


class User(Base, TimestampMixin):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    role: Mapped[Role] = mapped_column(Enum(Role, native_enum=False, length=20), index=True, nullable=False)
    status: Mapped[AccountStatus] = mapped_column(
        Enum(AccountStatus, native_enum=False, length=20), default=AccountStatus.ACTIVE, nullable=False)
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    phone: Mapped[str | None] = mapped_column(String(40))
    avatar_key: Mapped[str | None] = mapped_column(String(255))
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Karachi", nullable=False)

    student_profile = relationship("StudentProfile", back_populates="user", uselist=False, cascade="all, delete-orphan")
    teacher_profile = relationship("TeacherProfile", back_populates="user", uselist=False, cascade="all, delete-orphan")
    psychologist_profile = relationship("PsychologistProfile", back_populates="user", uselist=False, cascade="all, delete-orphan")
    researcher_profile = relationship("ResearcherProfile", back_populates="user", uselist=False, cascade="all, delete-orphan")


class StudentProfile(Base, TimestampMixin):
    __tablename__ = "student_profiles"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    academic_level: Mapped[str | None] = mapped_column(String(40))
    institution: Mapped[str | None] = mapped_column(String(200))
    goals: Mapped[str | None] = mapped_column(Text)
    # Phase 2 preferences
    subjects_interests: Mapped[str | None] = mapped_column(Text)  # JSON list of names
    preferred_language: Mapped[str] = mapped_column(String(60), default="English", server_default="English", nullable=False)
    budget_min_pkr: Mapped[int | None] = mapped_column(Integer)
    budget_max_pkr: Mapped[int | None] = mapped_column(Integer)
    weekly_availability: Mapped[str | None] = mapped_column(Text)  # JSON list of {weekday,start,end}
    leaderboard_opt_in: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"), nullable=False)
    calm_mode: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"), nullable=False)
    user = relationship("User", back_populates="student_profile")


class PsychologistProfile(Base, TimestampMixin):
    __tablename__ = "psychologist_profiles"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    license_number: Mapped[str | None] = mapped_column(String(80))
    specialization: Mapped[str | None] = mapped_column(String(200))
    bio: Mapped[str | None] = mapped_column(Text)
    experience_years: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"), nullable=False)
    languages: Mapped[str] = mapped_column(String(300), default="English, Urdu", server_default="English, Urdu", nullable=False)
    session_fee_pkr: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"), nullable=False)
    # Phase 02 dashboard profile fields. license_number stays private: own
    # profile + admin verification detail only, never general lists/search.
    qualifications: Mapped[str | None] = mapped_column(Text)
    verification_note: Mapped[str | None] = mapped_column(Text)
    weekly_availability: Mapped[str | None] = mapped_column(Text)  # JSON list of {weekday,start,end}
    verification_status: Mapped[VerificationStatus] = mapped_column(
        Enum(VerificationStatus, native_enum=False, length=20), default=VerificationStatus.PENDING, nullable=False)
    user = relationship("User", back_populates="psychologist_profile")


class ResearcherProfile(Base, TimestampMixin):
    """Researcher / Mentor profile (Phase 01). Verification mirrors teacher /
    psychologist profiles: admin approve/reject before public listing."""
    __tablename__ = "researcher_profiles"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    headline: Mapped[str | None] = mapped_column(String(200))
    bio: Mapped[str | None] = mapped_column(Text)
    institution: Mapped[str | None] = mapped_column(String(200))
    research_interests: Mapped[str | None] = mapped_column(Text)  # JSON list of strings
    expertise: Mapped[str | None] = mapped_column(Text)
    languages: Mapped[str] = mapped_column(String(300), default="English, Urdu", server_default="English, Urdu", nullable=False)
    experience_years: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"), nullable=False)
    verification_status: Mapped[VerificationStatus] = mapped_column(
        Enum(VerificationStatus, native_enum=False, length=20), default=VerificationStatus.PENDING,
        index=True, nullable=False)
    verification_note: Mapped[str | None] = mapped_column(Text)
    # Phase 02 dashboard profile fields.
    publications: Mapped[str | None] = mapped_column(Text)
    academic_background: Mapped[str | None] = mapped_column(Text)
    weekly_availability: Mapped[str | None] = mapped_column(Text)  # JSON list of {weekday,start,end}
    user = relationship("User", back_populates="researcher_profile")


class ResearcherMentorshipRequest(Base, TimestampMixin):
    """A student's mentorship request to a Researcher / Mentor."""
    __tablename__ = "researcher_mentorship_requests"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    researcher_id: Mapped[str] = mapped_column(
        ForeignKey("researcher_profiles.id", ondelete="CASCADE"), index=True, nullable=False)
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    topic: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="PENDING", server_default="PENDING",
                                        index=True, nullable=False)  # PENDING|ACCEPTED|DECLINED



class Subject(Base):
    __tablename__ = "subjects"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(120), unique=True, index=True, nullable=False)
    slug: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)


class Skill(Base):
    __tablename__ = "skills"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(120), unique=True, index=True, nullable=False)


class AcademicLevel(Base):
    __tablename__ = "academic_levels"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)  # MATRIC, INTERMEDIATE, BS, MPHIL_MS, PHD
    label: Mapped[str] = mapped_column(String(80), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class TeacherProfile(Base, TimestampMixin):
    __tablename__ = "teacher_profiles"
    __table_args__ = (Index("ix_teacher_verification_rating", "verification_status", "rating_avg"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    headline: Mapped[str | None] = mapped_column(String(200))
    bio: Mapped[str | None] = mapped_column(Text)
    qualifications: Mapped[str | None] = mapped_column(Text)
    experience_years: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    languages: Mapped[str] = mapped_column(String(300), default="English, Urdu", nullable=False)
    teaching_mode: Mapped[TeachingMode] = mapped_column(
        Enum(TeachingMode, native_enum=False, length=20), default=TeachingMode.ONLINE, nullable=False)
    city: Mapped[str | None] = mapped_column(String(120))
    trial_available: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    trial_duration_minutes: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    verification_status: Mapped[VerificationStatus] = mapped_column(
        Enum(VerificationStatus, native_enum=False, length=20), default=VerificationStatus.PENDING,
        index=True, nullable=False)
    verification_note: Mapped[str | None] = mapped_column(Text)
    # Phase 02 dashboard profile fields.
    hourly_price_pkr: Mapped[int] = mapped_column(
        Integer, default=0, server_default=text("0"), nullable=False)
    expertise: Mapped[str | None] = mapped_column(Text)
    research_domains: Mapped[str | None] = mapped_column(Text)  # JSON list (Phase 2 mentorship)
    is_research_mentor: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"), nullable=False)
    rating_avg: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    rating_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    # pgvector readiness: embedding column is added by a later phase migration
    # once an embedding model is chosen; see app/modules/ai/interfaces.py.
    user = relationship("User", back_populates="teacher_profile")
    subjects = relationship("TeacherSubject", back_populates="teacher", cascade="all, delete-orphan")
    skills = relationship("TeacherSkill", back_populates="teacher", cascade="all, delete-orphan")
    levels = relationship("TeacherLevel", back_populates="teacher", cascade="all, delete-orphan")
    services = relationship("TeacherService", back_populates="teacher", cascade="all, delete-orphan")
    availability = relationship("Availability", back_populates="teacher", cascade="all, delete-orphan")
    credentials = relationship("TeacherCredential", back_populates="teacher", cascade="all, delete-orphan")


class TeacherSubject(Base):
    __tablename__ = "teacher_subjects"
    teacher_id: Mapped[str] = mapped_column(ForeignKey("teacher_profiles.id", ondelete="CASCADE"), primary_key=True)
    subject_id: Mapped[str] = mapped_column(ForeignKey("subjects.id", ondelete="CASCADE"), primary_key=True)
    teacher = relationship("TeacherProfile", back_populates="subjects")
    subject = relationship("Subject")


class TeacherSkill(Base):
    __tablename__ = "teacher_skills"
    teacher_id: Mapped[str] = mapped_column(ForeignKey("teacher_profiles.id", ondelete="CASCADE"), primary_key=True)
    skill_id: Mapped[str] = mapped_column(ForeignKey("skills.id", ondelete="CASCADE"), primary_key=True)
    teacher = relationship("TeacherProfile", back_populates="skills")
    skill = relationship("Skill")


class TeacherLevel(Base):
    __tablename__ = "teacher_levels"
    teacher_id: Mapped[str] = mapped_column(ForeignKey("teacher_profiles.id", ondelete="CASCADE"), primary_key=True)
    level_id: Mapped[str] = mapped_column(ForeignKey("academic_levels.id", ondelete="CASCADE"), primary_key=True)
    teacher = relationship("TeacherProfile", back_populates="levels")
    level = relationship("AcademicLevel")


class TeacherCredential(Base, TimestampMixin):
    __tablename__ = "teacher_credentials"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    teacher_id: Mapped[str] = mapped_column(ForeignKey("teacher_profiles.id", ondelete="CASCADE"), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)  # private bucket key
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(120), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[CredentialStatus] = mapped_column(
        Enum(CredentialStatus, native_enum=False, length=20), default=CredentialStatus.PENDING, nullable=False)
    review_note: Mapped[str | None] = mapped_column(Text)
    teacher = relationship("TeacherProfile", back_populates="credentials")


class TeacherService(Base, TimestampMixin):
    """One listing table for services/courses/workshops/seminars (kind column);
    Course/Workshop/Seminar detail rows below hold kind-specific fields."""
    __tablename__ = "teacher_services"
    __table_args__ = (
        Index("ix_service_status_price", "status", "price_pkr"),
        CheckConstraint("price_pkr >= 0", name="ck_service_price_nonneg"),
        CheckConstraint("duration_minutes > 0", name="ck_service_duration_pos"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    teacher_id: Mapped[str] = mapped_column(ForeignKey("teacher_profiles.id", ondelete="CASCADE"), index=True, nullable=False)
    kind: Mapped[ServiceKind] = mapped_column(Enum(ServiceKind, native_enum=False, length=20), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    subject_id: Mapped[str | None] = mapped_column(ForeignKey("subjects.id", ondelete="SET NULL"))
    level_code: Mapped[str | None] = mapped_column(String(40))
    price_pkr: Mapped[int] = mapped_column(Integer, nullable=False)  # whole rupees
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    mode: Mapped[TeachingMode] = mapped_column(
        Enum(TeachingMode, native_enum=False, length=20), default=TeachingMode.ONLINE, nullable=False)
    status: Mapped[ListingStatus] = mapped_column(
        Enum(ListingStatus, native_enum=False, length=20), default=ListingStatus.PENDING_REVIEW, index=True, nullable=False)
    moderation_note: Mapped[str | None] = mapped_column(Text)
    # Phase 06 LMS course fields (kind=COURSE rows; harmless on other kinds).
    category_id: Mapped[str | None] = mapped_column(
        ForeignKey("course_categories.id", ondelete="SET NULL"), index=True)
    difficulty: Mapped[str | None] = mapped_column(String(20))  # beginner|intermediate|advanced|all_levels
    objectives_json: Mapped[str | None] = mapped_column(Text)  # JSON list[str]
    prerequisites_text: Mapped[str | None] = mapped_column(Text)
    prerequisite_mode: Mapped[str] = mapped_column(
        String(10), default="warn", server_default="warn", nullable=False)  # warn|block
    thumbnail_key: Mapped[str | None] = mapped_column(String(255))  # public bucket key
    language: Mapped[str] = mapped_column(
        String(60), default="English", server_default="English", nullable=False)
    total_duration_minutes: Mapped[int | None] = mapped_column(Integer)
    is_demo: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    teacher = relationship("TeacherProfile", back_populates="services")
    subject = relationship("Subject")


class Course(Base):
    __tablename__ = "courses"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    service_id: Mapped[str] = mapped_column(ForeignKey("teacher_services.id", ondelete="CASCADE"), unique=True, nullable=False)
    total_sessions: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    curriculum: Mapped[str | None] = mapped_column(Text)


class Workshop(Base):
    __tablename__ = "workshops"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    service_id: Mapped[str] = mapped_column(ForeignKey("teacher_services.id", ondelete="CASCADE"), unique=True, nullable=False)
    max_participants: Mapped[int] = mapped_column(Integer, default=20, nullable=False)
    materials: Mapped[str | None] = mapped_column(Text)


class Seminar(Base):
    __tablename__ = "seminars"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    service_id: Mapped[str] = mapped_column(ForeignKey("teacher_services.id", ondelete="CASCADE"), unique=True, nullable=False)
    max_participants: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    agenda: Mapped[str | None] = mapped_column(Text)


class Availability(Base):
    __tablename__ = "availability"
    __table_args__ = (CheckConstraint("end_time > start_time", name="ck_availability_window"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    teacher_id: Mapped[str] = mapped_column(ForeignKey("teacher_profiles.id", ondelete="CASCADE"), index=True, nullable=False)
    weekday: Mapped[int] = mapped_column(Integer, nullable=False)  # 0=Mon .. 6=Sun, in teacher timezone
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Karachi", nullable=False)
    teacher = relationship("TeacherProfile", back_populates="availability")


class Favourite(Base, TimestampMixin):
    __tablename__ = "favourites"
    __table_args__ = (UniqueConstraint("student_id", "teacher_id", name="uq_favourite_student_teacher"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    teacher_id: Mapped[str] = mapped_column(ForeignKey("teacher_profiles.id", ondelete="CASCADE"), nullable=False)


class TrialRequest(Base, TimestampMixin):
    __tablename__ = "trial_requests"
    __table_args__ = (
        # DB-level duplicate guard: at most one ACTIVE trial per student+teacher.
        # REJECTED/CANCELLED rows are excluded so a student may re-request later
        # (documented business rule); the 3-teacher cap is enforced in the service
        # layer inside the same transaction.
        Index("uq_active_trial_student_teacher", "student_id", "teacher_id", unique=True,
              postgresql_where=text("status IN ('PENDING','CONFIRMED','COMPLETED')"),
              sqlite_where=text("status IN ('PENDING','CONFIRMED','COMPLETED')")),
        CheckConstraint("ends_at > starts_at", name="ck_trial_window"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    teacher_id: Mapped[str] = mapped_column(ForeignKey("teacher_profiles.id", ondelete="CASCADE"), index=True, nullable=False)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[BookingStatus] = mapped_column(
        Enum(BookingStatus, native_enum=False, length=20), default=BookingStatus.PENDING, index=True, nullable=False)
    message: Mapped[str | None] = mapped_column(Text)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Booking(Base, TimestampMixin):
    __tablename__ = "bookings"
    __table_args__ = (CheckConstraint("ends_at > starts_at", name="ck_booking_window"),
                      Index("ix_booking_teacher_start", "teacher_id", "starts_at"),
                      Index("ix_booking_student_start", "student_id", "starts_at"))
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    teacher_id: Mapped[str] = mapped_column(ForeignKey("teacher_profiles.id", ondelete="CASCADE"), index=True, nullable=False)
    service_id: Mapped[str] = mapped_column(ForeignKey("teacher_services.id", ondelete="RESTRICT"), nullable=False)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[BookingStatus] = mapped_column(
        Enum(BookingStatus, native_enum=False, length=20), default=BookingStatus.PENDING, index=True, nullable=False)
    price_pkr_snapshot: Mapped[int] = mapped_column(Integer, nullable=False)
    message: Mapped[str | None] = mapped_column(Text)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    service = relationship("TeacherService")


class Review(Base, TimestampMixin):
    __tablename__ = "reviews"
    __table_args__ = (CheckConstraint("rating BETWEEN 1 AND 5", name="ck_review_rating"),
                      UniqueConstraint("booking_id", name="uq_review_booking"),
                      # Phase 06: one course review per student+course
                      # (NULL course on booking reviews never collides).
                      UniqueConstraint("student_id", "course_service_id",
                                       name="uq_review_student_course"))
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    booking_id: Mapped[str | None] = mapped_column(ForeignKey("bookings.id", ondelete="CASCADE"))
    # Phase 06 course review (booking_id NULL for these rows).
    course_service_id: Mapped[str | None] = mapped_column(
        ForeignKey("teacher_services.id", ondelete="CASCADE"), index=True)
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    teacher_id: Mapped[str] = mapped_column(ForeignKey("teacher_profiles.id", ondelete="CASCADE"), index=True, nullable=False)
    rating: Mapped[int] = mapped_column(Integer, nullable=False)
    comment: Mapped[str | None] = mapped_column(Text)


class Notification(Base, TimestampMixin):
    __tablename__ = "notifications"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    kind: Mapped[str] = mapped_column(String(60), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    link: Mapped[str | None] = mapped_column(String(300))
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class AuditLog(Base, TimestampMixin):
    __tablename__ = "audit_logs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    actor_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    action: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    entity_type: Mapped[str] = mapped_column(String(80), nullable=False)
    entity_id: Mapped[str | None] = mapped_column(String(64))
    detail: Mapped[str | None] = mapped_column(Text)


class RefreshToken(Base, TimestampMixin):
    __tablename__ = "refresh_tokens"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Session metadata for /auth/sessions (never stores the raw token).
    user_agent: Mapped[str | None] = mapped_column(String(300))
    ip_address: Mapped[str | None] = mapped_column(String(64))
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ActionToken(Base, TimestampMixin):
    """Email-verification and password-reset tokens (hashed at rest)."""
    __tablename__ = "action_tokens"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    purpose: Mapped[str] = mapped_column(String(40), nullable=False)  # verify_email | reset_password
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Failed OTP guesses for this challenge; a challenge is burned at 5.
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class Report(Base, TimestampMixin):
    __tablename__ = "reports"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    reporter_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    target_type: Mapped[str] = mapped_column(String(40), nullable=False)  # teacher | service | user
    target_id: Mapped[str] = mapped_column(String(64), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[ReportStatus] = mapped_column(
        Enum(ReportStatus, native_enum=False, length=20), default=ReportStatus.OPEN, index=True, nullable=False)
    resolution_note: Mapped[str | None] = mapped_column(Text)


class ContactMessage(Base, TimestampMixin):
    __tablename__ = "contact_messages"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    is_handled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
