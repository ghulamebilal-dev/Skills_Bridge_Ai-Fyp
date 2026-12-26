"""User-based collaborative filtering over real interaction signals.

Signals: explicit InteractionSignal rows plus derived real behaviour
(Enrollment->course, Favourite->teacher, Review>=4->teacher,
ResearcherMentorshipRequest->mentor, SavedRecommendation,
RecommendationFeedback LIKE/RELEVANT positive, DISLIKE/NOT_INTERESTED
negative). No demo interactions are seeded; is_demo rows, if an operator
adds any, remain labelled in the table.

Density scaling: density = min(1, max(0, signal_users-1)/10), so the
collaborative weight reaches its configured share only once ~11 users
have signals; the unused share is redistributed to content (see hybrid).
A student with no signals of their own is a CF cold start (density 0).
"""
import math

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (Favourite, ResearcherMentorshipRequest, Review)
from app.db.models_phase04 import (InteractionSignal, RecommendationFeedback,
                                   SavedRecommendation)


def collect_signals(db: Session) -> dict:
    """user_id -> {(kind, item_id): weight}"""
    signals: dict[str, dict] = {}

    def add(user_id, kind, item_id, weight):
        bucket = signals.setdefault(user_id, {})
        key = (kind, str(item_id))
        bucket[key] = bucket.get(key, 0.0) + weight

    for row in db.scalars(select(InteractionSignal)):
        add(row.user_id, row.kind, row.item_id, row.weight)
    try:
        from app.db.models_phase2 import Enrollment
        for row in db.scalars(select(Enrollment)):
            add(row.student_id, "course", row.course_service_id, 2.0)
    except Exception:
        pass
    for row in db.scalars(select(Favourite)):
        add(row.student_id, "teacher", row.teacher_id, 1.5)
    for row in db.scalars(select(Review).where(Review.rating >= 4)):
        add(row.student_id, "teacher", row.teacher_id, 1.5)
    for row in db.scalars(select(ResearcherMentorshipRequest)):
        add(row.student_id, "mentor", row.researcher_id, 1.5)
    for row in db.scalars(select(SavedRecommendation)):
        add(row.user_id, row.kind, row.item_id, 1.0)
    for row in db.scalars(select(RecommendationFeedback)):
        weight = {"LIKE": 1.0, "RELEVANT": 1.0, "DISLIKE": -1.0,
                  "NOT_INTERESTED": -1.0}.get(row.action, 0.0)
        if weight:
            add(row.user_id, row.kind, row.item_id, weight)
    return signals


def _cosine(a: dict, b: dict) -> float:
    keys = set(a) & set(b)
    if not keys:
        return 0.0
    dot = sum(a[k] * b[k] for k in keys)
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    return dot / (na * nb) if na and nb else 0.0


def collaborative_scores(signals: dict, user_id: str,
                         items: list[dict]) -> tuple[dict, float, int]:
    """Returns ({(kind,item_id): 0..1}, density, signal_user_count)."""
    signal_users = len([u for u, s in signals.items() if s])
    mine = signals.get(user_id) or {}
    if not mine or signal_users < 2:
        return {(i["kind"], i["item_id"]): 0.0 for i in items}, 0.0, signal_users
    density = min(1.0, max(0, signal_users - 1) / 10)
    neighbours = []
    for other_id, theirs in signals.items():
        if other_id == user_id or not theirs:
            continue
        sim = _cosine(mine, theirs)
        if sim > 0:
            neighbours.append((sim, theirs))
    scores = {}
    for item in items:
        key = (item["kind"], item["item_id"])
        num = den = 0.0
        for sim, theirs in neighbours:
            if key in theirs:
                num += sim * max(0.0, min(1.0, theirs[key] / 2.0))
                den += sim
        scores[key] = round(num / den, 4) if den else 0.0
    return scores, density, signal_users
