"""Phase 06 LMS request schemas. Enums are lower_snake strings; see
docs/PHASE06_API.md for the full contract."""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, field_validator

from app.modules.phase06.common import DIFFICULTIES, LESSON_TYPES


def _difficulty(v):
    if v is not None and v not in DIFFICULTIES:
        raise ValueError(f"difficulty must be one of {DIFFICULTIES}")
    return v


class CategoryIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: Optional[str] = Field(default=None, max_length=1000)
    sort_order: int = Field(default=0, ge=-10000, le=10000)
    is_active: bool = True


class CategoryUpdateIn(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    description: Optional[str] = Field(default=None, max_length=1000)
    sort_order: Optional[int] = Field(default=None, ge=-10000, le=10000)
    is_active: Optional[bool] = None


class CourseIn(BaseModel):
    title: str = Field(min_length=4, max_length=200)
    description: str = Field(min_length=10, max_length=10000)
    category_id: Optional[str] = None
    subject_name: Optional[str] = Field(default=None, max_length=120)
    level_code: Optional[str] = Field(default=None, max_length=40)
    difficulty: Optional[str] = None
    objectives: list[str] = Field(default_factory=list, max_length=30)
    prerequisites_text: Optional[str] = Field(default=None, max_length=5000)
    prerequisite_mode: str = "warn"  # warn|block
    prerequisite_course_ids: list[str] = Field(default_factory=list, max_length=20)
    language: str = Field(default="English", min_length=2, max_length=60)
    price_pkr: int = Field(default=0, ge=0, le=100_000_000)
    total_duration_minutes: Optional[int] = Field(default=None, ge=1, le=100000)

    _check_difficulty = field_validator("difficulty")(_difficulty)

    @field_validator("prerequisite_mode")
    @classmethod
    def _mode(cls, v):
        if v not in ("warn", "block"):
            raise ValueError("prerequisite_mode must be warn or block")
        return v

    @field_validator("objectives")
    @classmethod
    def _objectives(cls, v):
        if any(len(str(x)) > 300 for x in v):
            raise ValueError("objectives items must be at most 300 chars")
        return v


class CourseUpdateIn(BaseModel):
    title: Optional[str] = Field(default=None, min_length=4, max_length=200)
    description: Optional[str] = Field(default=None, min_length=10, max_length=10000)
    category_id: Optional[str] = None
    subject_name: Optional[str] = Field(default=None, max_length=120)
    level_code: Optional[str] = Field(default=None, max_length=40)
    difficulty: Optional[str] = None
    objectives: Optional[list[str]] = Field(default=None, max_length=30)
    prerequisites_text: Optional[str] = Field(default=None, max_length=5000)
    prerequisite_mode: Optional[str] = None
    language: Optional[str] = Field(default=None, min_length=2, max_length=60)
    price_pkr: Optional[int] = Field(default=None, ge=0, le=100_000_000)
    total_duration_minutes: Optional[int] = Field(default=None, ge=1, le=100000)

    _check_difficulty = field_validator("difficulty")(_difficulty)

    @field_validator("prerequisite_mode")
    @classmethod
    def _mode(cls, v):
        if v is not None and v not in ("warn", "block"):
            raise ValueError("prerequisite_mode must be warn or block")
        return v


class PrerequisitesIn(BaseModel):
    prerequisite_course_ids: list[str] = Field(max_length=20)
    prerequisite_mode: Optional[str] = None

    @field_validator("prerequisite_mode")
    @classmethod
    def _mode(cls, v):
        if v is not None and v not in ("warn", "block"):
            raise ValueError("prerequisite_mode must be warn or block")
        return v


class CompletionConfigIn(BaseModel):
    required_lesson_percent: int = Field(default=100, ge=1, le=100)
    require_all_assignments: bool = False
    require_all_quizzes_passed: bool = False
    min_attendance_percent: Optional[int] = Field(default=None, ge=0, le=100)


class ReasonIn(BaseModel):
    reason: Optional[str] = Field(default=None, max_length=1000)


class ModuleIn(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    description: Optional[str] = Field(default=None, max_length=2000)
    order_index: Optional[int] = Field(default=None, ge=-10000, le=10000)


class ModuleUpdateIn(BaseModel):
    title: Optional[str] = Field(default=None, min_length=2, max_length=200)
    description: Optional[str] = Field(default=None, max_length=2000)
    order_index: Optional[int] = Field(default=None, ge=-10000, le=10000)


class LessonIn(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    lesson_type: str = "text"
    content: Optional[str] = Field(default=None, max_length=50000)
    video_url: Optional[str] = Field(default=None, max_length=1000)
    external_url: Optional[str] = Field(default=None, max_length=1000)
    duration_minutes: int = Field(default=15, ge=1, le=600)
    order_index: Optional[int] = Field(default=None, ge=-10000, le=10000)
    is_preview: bool = False

    @field_validator("lesson_type")
    @classmethod
    def _type(cls, v):
        if v not in LESSON_TYPES:
            raise ValueError(f"lesson_type must be one of {LESSON_TYPES}")
        return v


class LessonUpdateIn(BaseModel):
    title: Optional[str] = Field(default=None, min_length=2, max_length=200)
    lesson_type: Optional[str] = None
    content: Optional[str] = Field(default=None, max_length=50000)
    video_url: Optional[str] = Field(default=None, max_length=1000)
    external_url: Optional[str] = Field(default=None, max_length=1000)
    duration_minutes: Optional[int] = Field(default=None, ge=1, le=600)
    order_index: Optional[int] = Field(default=None, ge=-10000, le=10000)
    is_preview: Optional[bool] = None
    module_id: Optional[str] = None  # move lesson to another module

    @field_validator("lesson_type")
    @classmethod
    def _type(cls, v):
        if v is not None and v not in LESSON_TYPES:
            raise ValueError(f"lesson_type must be one of {LESSON_TYPES}")
        return v


class ReorderIn(BaseModel):
    ordered_ids: list[str] = Field(min_length=1, max_length=500)


class MoveIn(BaseModel):
    direction: str  # up|down

    @field_validator("direction")
    @classmethod
    def _dir(cls, v):
        if v not in ("up", "down"):
            raise ValueError("direction must be up or down")
        return v


class HeartbeatIn(BaseModel):
    position_seconds: int = Field(ge=0, le=86400)
    duration_seconds: Optional[int] = Field(default=None, ge=1, le=86400)


class NoteIn(BaseModel):
    body: str = Field(min_length=1, max_length=20000)


class ReviewIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: Optional[str] = Field(default=None, max_length=2000)


class LiveClassIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: Optional[str] = Field(default=None, max_length=5000)
    module_id: Optional[str] = None
    starts_at: datetime
    duration_minutes: int = Field(default=60, ge=5, le=600)
    timezone: str = Field(default="Asia/Karachi", max_length=64)
    provider_type: str = "external_link"  # external_link|env_api
    participant_url: Optional[str] = Field(default=None, max_length=1000)
    host_url: Optional[str] = Field(default=None, max_length=1000)

    @field_validator("provider_type")
    @classmethod
    def _provider(cls, v):
        if v not in ("external_link", "env_api"):
            raise ValueError("provider_type must be external_link or env_api")
        return v


class LiveClassUpdateIn(BaseModel):
    title: Optional[str] = Field(default=None, min_length=3, max_length=200)
    description: Optional[str] = Field(default=None, max_length=5000)
    module_id: Optional[str] = None
    starts_at: Optional[datetime] = None
    duration_minutes: Optional[int] = Field(default=None, ge=5, le=600)
    timezone: Optional[str] = Field(default=None, max_length=64)
    participant_url: Optional[str] = Field(default=None, max_length=1000)
    host_url: Optional[str] = Field(default=None, max_length=1000)


class RecordingIn(BaseModel):
    recording_url: str = Field(max_length=1000)


class AttendanceRecordIn(BaseModel):
    student_id: str
    status: str  # present|absent|late|excused
    note: Optional[str] = Field(default=None, max_length=500)

    @field_validator("status")
    @classmethod
    def _status(cls, v):
        if v not in ("present", "absent", "late", "excused"):
            raise ValueError("status must be present, absent, late or excused")
        return v


class AttendanceBulkIn(BaseModel):
    records: list[AttendanceRecordIn] = Field(min_length=1, max_length=500)


class AssignmentIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    instructions: str = Field(min_length=3, max_length=20000)
    module_id: Optional[str] = None
    deadline: datetime
    max_marks: float = Field(default=100.0, gt=0, le=100000)
    allowed_formats: list[str] = Field(default_factory=list, max_length=20)
    submission_type: str = "either"  # text|file|either
    allow_update_before_deadline: bool = True
    reference_material_id: Optional[str] = None
    publish: bool = False

    @field_validator("submission_type")
    @classmethod
    def _type(cls, v):
        if v not in ("text", "file", "either"):
            raise ValueError("submission_type must be text, file or either")
        return v


class AssignmentUpdateIn(BaseModel):
    title: Optional[str] = Field(default=None, min_length=3, max_length=200)
    instructions: Optional[str] = Field(default=None, max_length=20000)
    module_id: Optional[str] = None
    deadline: Optional[datetime] = None
    max_marks: Optional[float] = Field(default=None, gt=0, le=100000)
    allowed_formats: Optional[list[str]] = Field(default=None, max_length=20)
    submission_type: Optional[str] = None
    allow_update_before_deadline: Optional[bool] = None
    reference_material_id: Optional[str] = None

    @field_validator("submission_type")
    @classmethod
    def _type(cls, v):
        if v is not None and v not in ("text", "file", "either"):
            raise ValueError("submission_type must be text, file or either")
        return v


class EvaluateIn(BaseModel):
    marks: float = Field(ge=0, le=100000)
    feedback: Optional[str] = Field(default=None, max_length=5000)


class FeedbackIn(BaseModel):
    feedback: str = Field(min_length=1, max_length=5000)


class QuizQuestionIn(BaseModel):
    prompt: str = Field(min_length=3, max_length=2000)
    question_type: str = "mcq"  # mcq|true_false|short_answer
    options: list[str] = Field(default_factory=list, max_length=8)
    correct_option_index: Optional[int] = Field(default=None, ge=0)
    correct_answer_text: Optional[str] = Field(default=None, max_length=5000)
    explanation: Optional[str] = Field(default=None, max_length=2000)
    points: int = Field(default=1, ge=1, le=100)

    @field_validator("question_type")
    @classmethod
    def _type(cls, v):
        if v not in ("mcq", "true_false", "short_answer"):
            raise ValueError("question_type must be mcq, true_false or short_answer")
        return v


class QuizIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: Optional[str] = Field(default=None, max_length=5000)
    duration_minutes: int = Field(default=30, ge=1, le=600)
    max_attempts: int = Field(default=1, ge=1, le=20)
    pass_percent: int = Field(default=50, ge=0, le=100)
    available_from: Optional[datetime] = None
    available_until: Optional[datetime] = None
    results_visibility: str = "immediate"  # immediate|after_grading|hidden
    questions: list[QuizQuestionIn] = Field(default_factory=list, max_length=200)
    publish: bool = False

    @field_validator("results_visibility")
    @classmethod
    def _vis(cls, v):
        if v not in ("immediate", "after_grading", "hidden"):
            raise ValueError("results_visibility must be immediate, after_grading or hidden")
        return v


class QuizUpdateIn(BaseModel):
    title: Optional[str] = Field(default=None, min_length=3, max_length=200)
    description: Optional[str] = Field(default=None, max_length=5000)
    duration_minutes: Optional[int] = Field(default=None, ge=1, le=600)
    max_attempts: Optional[int] = Field(default=None, ge=1, le=20)
    pass_percent: Optional[int] = Field(default=None, ge=0, le=100)
    available_from: Optional[datetime] = None
    available_until: Optional[datetime] = None
    results_visibility: Optional[str] = None

    @field_validator("results_visibility")
    @classmethod
    def _vis(cls, v):
        if v is not None and v not in ("immediate", "after_grading", "hidden"):
            raise ValueError("results_visibility must be immediate, after_grading or hidden")
        return v


class QuizAnswerIn(BaseModel):
    question_id: str
    selected_option_index: Optional[int] = Field(default=None, ge=0)
    text_answer: Optional[str] = Field(default=None, max_length=10000)


class QuizSubmitIn(BaseModel):
    answers: list[QuizAnswerIn] = Field(max_length=500)


class QuizGradeItemIn(BaseModel):
    question_id: str
    awarded_points: float = Field(ge=0, le=100)
    feedback: Optional[str] = Field(default=None, max_length=2000)


class QuizGradeIn(BaseModel):
    grades: list[QuizGradeItemIn] = Field(min_length=1, max_length=200)


class AnnouncementIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    body: str = Field(min_length=3, max_length=10000)


class ThreadIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    body: str = Field(min_length=1, max_length=10000)
    lesson_id: Optional[str] = None


class ReplyIn(BaseModel):
    body: str = Field(min_length=1, max_length=10000)


class ReportIn(BaseModel):
    target_type: str  # discussion_thread|discussion_reply|course_announcement|course
    target_id: str
    reason: str = Field(min_length=3, max_length=2000)

    @field_validator("target_type")
    @classmethod
    def _type(cls, v):
        if v not in ("discussion_thread", "discussion_reply",
                     "course_announcement", "course"):
            raise ValueError("unsupported report target_type")
        return v


class ReportDecisionIn(BaseModel):
    decision: str  # hide|remove|resolve|dismiss
    note: Optional[str] = Field(default=None, max_length=1000)

    @field_validator("decision")
    @classmethod
    def _decision(cls, v):
        if v not in ("hide", "remove", "resolve", "dismiss"):
            raise ValueError("decision must be hide, remove, resolve or dismiss")
        return v
