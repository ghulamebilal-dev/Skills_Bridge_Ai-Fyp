"""Embedding access for Phase 04, wrapping the existing Phase 3 provider.

Honest labelling: the default provider is signed feature hashing. It
captures lexical overlap, not trained semantics, and is labelled
'hashing embeddings (lexical-semantic approximation, not a trained
semantic model)' wherever it surfaces. If sentence-transformers is
configured and importable it is used instead; if configured but missing,
we fall back to hashing AND say so via the label (never silently claim a
transformer ran).
"""
from app.modules.ai.embeddings.providers import (EmbeddingUnavailable,
                                                 HashingEmbeddingProvider,
                                                 cosine, get_embedding_provider)

HASHING_LABEL = ("hashing embeddings (lexical-semantic approximation, "
                 "not a trained semantic model)")


class Phase04Embedder:
    def __init__(self):
        self._provider = get_embedding_provider()
        self._fallback = False
        if getattr(self._provider, "name", "") == "sentence_transformers" \
                and not self._provider.available:
            self._provider = HashingEmbeddingProvider(self._provider.dimension)
            self._fallback = True

    @property
    def label(self) -> str:
        if getattr(self._provider, "name", "") == "hashing":
            suffix = " [sentence-transformers configured but not installed]" \
                if self._fallback else ""
            return HASHING_LABEL + suffix
        return f"sentence-transformers embeddings ({self._provider.model})"

    def embed(self, text: str) -> list[float]:
        try:
            return self._provider.embed(text or "")
        except EmbeddingUnavailable:
            self._provider = HashingEmbeddingProvider(self._provider.dimension)
            self._fallback = True
            return self._provider.embed(text or "")


def similarity(a: list[float], b: list[float]) -> float:
    return cosine(a, b)
