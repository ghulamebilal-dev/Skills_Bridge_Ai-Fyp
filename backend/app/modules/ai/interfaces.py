"""AI interfaces. Phase 1 shipped protocols only; Phase 3 implements them
in the subpackages (providers/embeddings/rag/tools/orchestration/
recommendations/adaptive_learning/training/registry). These protocols
remain the swap points for optional heavy implementations
(backend/requirements-ai.txt)."""

from typing import Protocol, Sequence


class RecommendationService(Protocol):
    def recommend_teachers(self, student_id: str, limit: int = 10) -> Sequence[str]:
        """Return ranked teacher profile ids for a student."""
        ...


class EmbeddingService(Protocol):
    model_version: str

    def embed(self, text: str) -> list[float]:
        """Return an embedding vector (stored in pgvector in a later phase)."""
        ...


class AssistantService(Protocol):
    def answer(self, user_id: str, question: str) -> str: ...


class ModelRegistry(Protocol):
    def active_version(self, model_name: str) -> str | None: ...


class NotConfigured:
    """Raised by placeholder implementations until a real model is wired in."""

    def __getattr__(self, name):
        def _raise(*args, **kwargs):
            raise NotImplementedError(
                "AI features are not configured in Phase 1; see docs/ARCHITECTURE.md")
        return _raise


# ------------------------------------------------------------- Phase 2 ---
class IrtModel(Protocol):
    """Item Response Theory interface for future calibrated 1PL/2PL models.

    1PL (Rasch): P(correct) = logistic(theta - b)
    2PL:         P(correct) = logistic(a * (theta - b))
    Item parameters live on assessment_questions (irt_discrimination,
    irt_difficulty) and theta on assessment_attempts (irt_theta); all stay
    NULL until a model is calibrated on real response data. The current
    baseline (difficulty-weighted accuracy) is NOT an IRT estimate.
    """
    model_name: str  # "irt_1pl" | "irt_2pl"

    def probability_correct(self, theta: float, difficulty_b: float,
                            discrimination_a: float = 1.0) -> float: ...

    def estimate_theta(self, responses: Sequence[tuple[bool, float, float]]) -> float:
        """responses: (is_correct, difficulty_b, discrimination_a) per item."""
        ...


class BaselineAbilityEstimator:
    """Transparent stand-in used until IRT calibration exists: difficulty-
    weighted accuracy in [0, 1]. Deliberately not called theta."""

    weights = {"EASY": 1.0, "MEDIUM": 1.5, "HARD": 2.0}

    def estimate(self, responses: Sequence[tuple[bool, str]]) -> float | None:
        total = sum(self.weights[d] for _, d in responses)
        if not total:
            return None
        return round(sum(self.weights[d] for ok, d in responses if ok) / total, 3)
