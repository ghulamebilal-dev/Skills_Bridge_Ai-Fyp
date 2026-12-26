"""Embedding providers.

Default: a deterministic signed-hashing embedder (pure Python, no download,
no model weights). It is a lexical baseline — useful for hybrid retrieval
with BM25, NOT a semantic model — and is labelled as such everywhere.
Optional: sentence-transformers (backend/requirements-ai.txt, not in the
base image because it pulls torch). That adapter imports lazily and fails
with a clear status when the package/model is absent; it never silently
falls back while claiming to be a transformer.
"""
import hashlib
import importlib.util
import math
import re

from app.core.config import Settings, get_settings

_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)


def tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall((text or "").lower())


class EmbeddingUnavailable(Exception):
    pass


class HashingEmbeddingProvider:
    name = "hashing"
    model = "hashing-v1 (deterministic baseline, not semantic)"

    def __init__(self, dimension: int = 384):
        self.dimension = max(16, int(dimension))

    def embed(self, text: str) -> list[float]:
        vec = [0.0] * self.dimension
        tokens = tokenize(text)
        features = tokens + [f"{a} {b}" for a, b in zip(tokens, tokens[1:])]
        for feat in features:
            digest = hashlib.sha256(feat.encode("utf-8")).digest()
            idx = int.from_bytes(digest[:4], "big") % self.dimension
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vec[idx] += sign
        norm = math.sqrt(sum(v * v for v in vec))
        if norm:
            vec = [v / norm for v in vec]
        return vec

    def status(self) -> dict:
        return {"provider": self.name, "model": self.model,
                "dimension": self.dimension,
                "status_label": "Deterministic Hashing Embeddings (baseline)"}


class SentenceTransformersProvider:
    """Lazy optional adapter; construction never imports torch."""

    name = "sentence_transformers"

    def __init__(self, model: str, dimension: int = 384):
        self.model = model or "sentence-transformers/all-MiniLM-L6-v2"
        self.dimension = dimension
        self._encoder = None

    @property
    def available(self) -> bool:
        return importlib.util.find_spec("sentence_transformers") is not None

    def _load(self):
        if self._encoder is None:
            if not self.available:
                raise EmbeddingUnavailable(
                    "sentence-transformers is not installed in this image "
                    "(optional extra: backend/requirements-ai.txt)")
            from sentence_transformers import SentenceTransformer  # lazy, heavy
            self._encoder = SentenceTransformer(self.model)
            get_dim = getattr(self._encoder, "get_sentence_embedding_dimension", None)
            if callable(get_dim):
                self.dimension = int(get_dim())
        return self._encoder

    def embed(self, text: str) -> list[float]:
        encoder = self._load()
        vec = encoder.encode([text], normalize_embeddings=True)[0]
        return [float(v) for v in vec]

    def status(self) -> dict:
        return {"provider": self.name, "model": self.model,
                "dimension": self.dimension,
                "status_label": "Sentence Transformers" if self.available
                                else "Sentence Transformers Not Installed (optional extra)"}


def get_embedding_provider(settings: Settings | None = None):
    s = settings or get_settings()
    if (s.ai_embedding_provider or "").strip().lower() == "sentence_transformers":
        return SentenceTransformersProvider(s.ai_embedding_model, s.ai_embedding_dimension)
    return HashingEmbeddingProvider(s.ai_embedding_dimension)


def cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0
