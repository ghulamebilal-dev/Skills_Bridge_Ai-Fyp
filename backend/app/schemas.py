from datetime import datetime, time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from typing import Optional

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.db.models import Role, ServiceKind, TeachingMode


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=160)
    role: Role  # ADMIN is rejected in the service layer — no public admin registration

    @field_validator("password")
    @classmethod
    def password_strength(cls, v: str) -> str:
        if not any(c.isdigit() for c in v) or not any(c.isalpha() for c in v):
            raise ValueError("Password must contain letters and numbers")
        return v

    @field_validator("full_name")
    @classmethod
    def full_name_not_blank(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 2:
            raise ValueError("Full name is required")
        return v


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class RefreshIn(BaseModel):
    refresh_token: str


class ForgotPasswordIn(BaseModel):
    email: EmailStr


class ResendVerificationIn(BaseModel):
    email: EmailStr


class ResetPasswordIn(BaseModel):
    token: str
    new_password: str = Field(min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def password_strength(cls, v: str) -> str:
        if not any(c.isdigit() for c in v) or not any(c.isalpha() for c in v):
            raise ValueError("Password must contain letters and numbers")
        return v


class VerifyEmailIn(BaseModel):
    token: str


class ProfileUpdateIn(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=160)
    phone: Optional[str] = Field(default=None, max_length=40)
    timezone: Optional[str] = Field(default=None, max_length=64)
    # Deliberately no `role` field: users can never change their own role.

    @field_validator("full_name")
    @classmethod
    def full_name_not_blank(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        v = v.strip()
        if len(v) < 2:
            raise ValueError("Full name is required")
        return v

    @field_validator("timezone")
    @classmethod
    def timezone_valid(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        try:
            ZoneInfo(v)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError(f"Unknown timezone: {v}")
        return v


class StudentProfileIn(BaseModel):
    academic_level: Optional[str] = None

    @field_validator("academic_level")
    @classmethod
    def level_known(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in ("MATRIC", "INTERMEDIATE", "BS", "MPHIL_MS", "PHD"):
            raise ValueError(f"Unknown academic level: {v}")
        return v
    institution: Optional[str] = Field(default=None, max_length=200)
    goals: Optional[str] = None


class TeacherProfileIn(BaseModel):
    headline: Optional[str] = Field(default=None, max_length=200)
    bio: Optional[str] = None
    qualifications: Optional[str] = None
    experience_years: Optional[int] = Field(default=None, ge=0, le=60)
    languages: Optional[str] = Field(default=None, max_length=300)
    teaching_mode: Optional[TeachingMode] = None
    city: Optional[str] = Field(default=None, max_length=120)
    trial_available: Optional[bool] = None
    trial_duration_minutes: Optional[int] = Field(default=None, ge=15, le=120)
    hourly_price_pkr: Optional[int] = Field(default=None, ge=0, le=100_000_000)
    expertise: Optional[str] = None
    subject_names: Optional[list[str]] = None
    skill_names: Optional[list[str]] = None
    level_codes: Optional[list[str]] = None


class ServiceIn(BaseModel):
    kind: ServiceKind = ServiceKind.SERVICE
    title: str = Field(min_length=4, max_length=200)
    description: str = Field(min_length=10)
    subject_name: Optional[str] = None
    level_code: Optional[str] = None
    price_pkr: int = Field(ge=0, le=100_000_000)
    duration_minutes: int = Field(gt=0, le=600)
    mode: TeachingMode = TeachingMode.ONLINE
    total_sessions: Optional[int] = Field(default=None, ge=1, le=1000)       # courses
    max_participants: Optional[int] = Field(default=None, ge=1, le=100000)     # workshops/seminars
    curriculum: Optional[str] = None
    agenda: Optional[str] = None


class AvailabilityIn(BaseModel):
    weekday: int = Field(ge=0, le=6)
    start_time: time
    end_time: time
    timezone: str = "Asia/Karachi"


class TrialRequestIn(BaseModel):
    teacher_id: str
    starts_at: datetime
    message: Optional[str] = Field(default=None, max_length=1000)


class BookingIn(BaseModel):
    service_id: str
    starts_at: datetime
    message: Optional[str] = Field(default=None, max_length=1000)


class DecisionIn(BaseModel):
    decision: str  # confirm | reject | cancel | complete


class ReviewIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: Optional[str] = Field(default=None, max_length=2000)


class ReportIn(BaseModel):
    target_type: str
    target_id: str
    reason: str = Field(min_length=5, max_length=2000)


class ContactIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    subject: str = Field(min_length=3, max_length=200)
    body: str = Field(min_length=10, max_length=5000)


class AdminDecisionIn(BaseModel):
    decision: str
    note: Optional[str] = None
