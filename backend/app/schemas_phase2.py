from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, field_validator

LEVELS = ("MATRIC", "INTERMEDIATE", "BS", "MPHIL_MS", "PHD")


def _level(v):
    if v is not None and v not in LEVELS:
        raise ValueError(f"Unknown academic level: {v}")
    return v


class StudentPreferencesIn(BaseModel):
    academic_level: Optional[str] = None
    institution: Optional[str] = Field(default=None, max_length=200)
    subjects_interests: Optional[list[str]] = None
    preferred_language: Optional[str] = Field(default=None, max_length=60)
    budget_min_pkr: Optional[int] = Field(default=None, ge=0, le=100_000_000)
    budget_max_pkr: Optional[int] = Field(default=None, ge=0, le=100_000_000)
    weekly_availability: Optional[list[dict]] = None
    leaderboard_opt_in: Optional[bool] = None
    calm_mode: Optional[bool] = None

    _check_level = field_validator("academic_level")(_level)


class LearningGoalIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: Optional[str] = Field(default=None, max_length=2000)
    subject_name: Optional[str] = Field(default=None, max_length=120)
    target_date: Optional[datetime] = None


class LearningGoalUpdateIn(BaseModel):
    title: Optional[str] = Field(default=None, min_length=3, max_length=200)
    description: Optional[str] = Field(default=None, max_length=2000)
    subject_name: Optional[str] = Field(default=None, max_length=120)
    target_date: Optional[datetime] = None
    status: Optional[str] = None
    progress_percent: Optional[int] = Field(default=None, ge=0, le=100)


class ModuleIn(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    sort_order: int = Field(default=0, ge=-10000, le=10000)


class LessonIn(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    content: Optional[str] = Field(default=None, max_length=50000)
    video_url: Optional[str] = Field(default=None, max_length=500)
    duration_minutes: int = Field(default=15, ge=1, le=600)
    sort_order: int = Field(default=0, ge=-10000, le=10000)
    is_preview: bool = False

    @field_validator("video_url")
    @classmethod
    def _video(cls, v):
        if v and not v.startswith(("https://", "http://")):
            raise ValueError("video_url must be an http(s) URL")
        return v


class QuestionIn(BaseModel):
    prompt: str = Field(min_length=3, max_length=2000)
    options: list[str] = Field(min_length=2, max_length=8)
    correct_option_index: int = Field(ge=0)
    difficulty: str = "MEDIUM"
    topic: Optional[str] = Field(default=None, max_length=160)
    points: int = Field(default=1, ge=1, le=100)

    @field_validator("options")
    @classmethod
    def _opts(cls, v):
        if any(len(o) > 500 for o in v):
            raise ValueError("options must be at most 500 chars")
        return v

    @field_validator("difficulty")
    @classmethod
    def _diff(cls, v):
        if v not in ("EASY", "MEDIUM", "HARD"):
            raise ValueError("difficulty must be EASY, MEDIUM or HARD")
        return v


class AssessmentIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: Optional[str] = Field(default=None, max_length=5000)
    subject_name: str = Field(min_length=2, max_length=120)
    topic: Optional[str] = Field(default=None, max_length=160)
    level_code: Optional[str] = None
    course_service_id: Optional[str] = None
    duration_minutes: int = Field(default=30, ge=1, le=600)
    max_attempts: int = Field(default=1, ge=1, le=20)
    require_all_answers: bool = True
    pass_percent: int = Field(default=50, ge=0, le=100)
    is_practice: bool = False  # practice bank for adaptive sessions
    questions: list[QuestionIn] = Field(default_factory=list, max_length=200)

    _check_level = field_validator("level_code")(_level)


class AnswerIn(BaseModel):
    question_id: str
    selected_option_index: int = Field(ge=0)


class SubmitAttemptIn(BaseModel):
    answers: list[AnswerIn] = Field(max_length=500)


class GamificationGoalIn(BaseModel):
    period: str
    target_xp: int = Field(ge=10, le=100_000)

    @field_validator("period")
    @classmethod
    def _period(cls, v):
        if v not in ("DAILY", "WEEKLY"):
            raise ValueError("period must be DAILY or WEEKLY")
        return v


class MentorProfileIn(BaseModel):
    is_research_mentor: bool
    research_domains: list[str] = Field(default_factory=list, max_length=30)


class MentorshipRequestIn(BaseModel):
    mentor_teacher_id: str
    research_domain: str = Field(min_length=2, max_length=160)
    message: Optional[str] = Field(default=None, max_length=2000)


class MentorshipSessionIn(BaseModel):
    starts_at: datetime
    duration_minutes: int = Field(default=60, ge=15, le=480)
    agenda: Optional[str] = Field(default=None, max_length=2000)


class ResearchGoalIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: Optional[str] = Field(default=None, max_length=2000)
    mentorship_id: Optional[str] = None


class ResearchGoalUpdateIn(BaseModel):
    status: Optional[str] = None
    progress_percent: Optional[int] = Field(default=None, ge=0, le=100)


class ResearchProjectIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: Optional[str] = Field(default=None, max_length=5000)
    domain: Optional[str] = Field(default=None, max_length=160)
    mentorship_id: Optional[str] = None


class ProjectMemberIn(BaseModel):
    email: str = Field(min_length=3, max_length=254)


class PsychologistProfileIn(BaseModel):
    specialization: Optional[str] = Field(default=None, max_length=200)
    bio: Optional[str] = Field(default=None, max_length=5000)
    license_number: Optional[str] = Field(default=None, max_length=80)
    experience_years: Optional[int] = Field(default=None, ge=0, le=60)
    languages: Optional[str] = Field(default=None, max_length=300)
    session_fee_pkr: Optional[int] = Field(default=None, ge=0, le=100_000_000)
    qualifications: Optional[str] = Field(default=None, max_length=5000)


class AppointmentIn(BaseModel):
    psychologist_id: str
    starts_at: datetime
    duration_minutes: int = Field(default=50, ge=15, le=240)
    reason: Optional[str] = Field(default=None, max_length=2000)


class ConsentIn(BaseModel):
    consent_type: str
    granted: bool
    psychologist_id: Optional[str] = Field(default=None, max_length=36)
    detail: Optional[str] = Field(default=None, max_length=1000)


class ScreeningIn(BaseModel):
    instrument: str
    answers: list[int]
    consent: bool

    @field_validator("instrument")
    @classmethod
    def _inst(cls, v):
        if v not in ("PHQ9", "GAD7"):
            raise ValueError("instrument must be PHQ9 or GAD7")
        return v


class ConsultationNoteIn(BaseModel):
    note: str = Field(min_length=1, max_length=10000)
    shared_with_student: bool = False


class ClassroomSessionIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    scheduled_start: datetime
    duration_minutes: int = Field(default=60, ge=10, le=600)
    booking_id: Optional[str] = None
    trial_id: Optional[str] = None
    course_service_id: Optional[str] = None
    participant_user_ids: list[str] = Field(default_factory=list, max_length=50)


class CheckoutIn(BaseModel):
    booking_id: Optional[str] = None
    course_service_id: Optional[str] = None


class SandboxPayIn(BaseModel):
    outcome: str = "success"  # success | failure (sandbox simulation only)

    @field_validator("outcome")
    @classmethod
    def _outcome(cls, v):
        if v not in ("success", "failure"):
            raise ValueError("outcome must be success or failure")
        return v


class RefundIn(BaseModel):
    amount_pkr: Optional[int] = Field(default=None, ge=1)


class AnnouncementIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    body: str = Field(min_length=3, max_length=5000)
    audience_role: Optional[str] = None
