from pydantic import BaseModel, Field


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=4000)

    def model_post_init(self, __context):
        if not self.message.strip():
            raise ValueError("message must not be blank")
    conversation_id: str | None = None
    language: str | None = Field(default="auto", pattern="^(auto|en|ur)$")


class FeedbackIn(BaseModel):
    rating: int  # must be 1 or -1 (checked below)
    comment: str | None = Field(default=None, max_length=1000)

    def model_post_init(self, __context):
        if self.rating not in (1, -1):
            raise ValueError("rating must be 1 or -1")


class DocumentSearchIn(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    top_k: int | None = Field(default=None, ge=1, le=20)


class AdaptiveSessionIn(BaseModel):
    assessment_id: str | None = None
    subject: str | None = Field(default=None, max_length=120)
    topic: str | None = Field(default=None, max_length=160)
    max_questions: int | None = Field(default=None, ge=1, le=20)


class AdaptiveAnswerIn(BaseModel):
    question_id: str
    selected_option: int = Field(ge=0, le=20)


class TeacherDraftIn(BaseModel):
    kind: str = Field(pattern="^(lesson_outline|course_description|quiz_questions|announcement)$")
    topic: str = Field(min_length=1, max_length=300)
    level: str | None = Field(default=None, max_length=40)
    language: str | None = Field(default="auto", pattern="^(auto|en|ur)$")


class ModelCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=120, pattern=r"^[a-z0-9_\-]+$")
    task: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=1000)


class ModelVersionCreateIn(BaseModel):
    version: str = Field(min_length=1, max_length=60)


class ModelVersionStatusIn(BaseModel):
    status: str = Field(min_length=1, max_length=30)


class TrainIn(BaseModel):
    dataset_id: str
    algorithm: str = Field(default="ridge", pattern="^(linear|ridge)$")
    alpha: float | None = Field(default=None, ge=0, le=1000)


class RetrievalEvalIn(BaseModel):
    queries: list[dict] = Field(min_length=1, max_length=50)
    k: int = Field(default=5, ge=1, le=20)


class RecommendationEvalIn(BaseModel):
    ranked_ids: list[str] = Field(max_length=200)
    relevant_ids: list[str] = Field(max_length=200)
    k: int = Field(default=5, ge=1, le=50)
