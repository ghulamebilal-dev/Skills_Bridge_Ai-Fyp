"""Real own-data features for performance prediction. Values are computed
from the student's actual activity; when no DEPLOYED model exists the API
returns these features with status NOT_TRAINED and prediction=None —
never an invented score."""
import json

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.phase2 import total_xp
from app.db.models import User
from app.db.models_phase2 import (AssessmentAttempt, AttemptStatus, Enrollment,
                                  LearningActivityEvent, LessonProgress,
                                  StudentFeatureRecord)
from app.modules.ai.training.linear import FEATURES


def compute_features(db: Session, student: User) -> dict:
    attempts = db.scalars(select(AssessmentAttempt).where(
        AssessmentAttempt.student_id == student.id,
        AssessmentAttempt.status == AttemptStatus.SUBMITTED)).all()
    percents = [a.percent for a in attempts if a.percent is not None]
    features = {
        "assessment_attempts": len(attempts),
        "average_percent": round(sum(percents) / len(percents), 2) if percents else None,
        "enrollments": int(db.scalar(select(func.count()).select_from(Enrollment).where(
            Enrollment.student_id == student.id)) or 0),
        "lessons_completed": int(db.scalar(select(func.count()).select_from(LessonProgress).where(
            LessonProgress.student_id == student.id,
            LessonProgress.completed.is_(True))) or 0),
        "activity_events": int(db.scalar(select(func.count()).select_from(
            LearningActivityEvent).where(
            LearningActivityEvent.student_id == student.id)) or 0),
        "total_xp": total_xp(db, student.id),
    }
    assert set(features) == set(FEATURES)
    return features


def refresh_feature_record(db: Session, student: User) -> StudentFeatureRecord:
    record = StudentFeatureRecord(
        student_id=student.id,
        features_json=json.dumps(compute_features(db, student)),
        source="phase3_features")
    db.add(record)
    db.flush()
    return record
