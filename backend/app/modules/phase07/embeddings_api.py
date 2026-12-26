"""Phase 07 embedding provider selection.

Configured path: OpenAI-compatible POST {EMBEDDING_BASE_URL}/embeddings
(env EMBEDDING_PROVIDER/BASE_URL/API_KEY/MODEL, server-side only).
Unconfigured path: the existing deterministic signed-hashing embedder,
labelled lexical — never presented as semantic. API failures raise
EmbeddingApiError; callers keep chunks BM25-searchable and label honestly
instead of silently mixing vector spaces.
"""
import httpx

from app.core.config import Settings, get_settings
from app.modules.ai.embeddings.providers import HashingEmbeddingProvider


class EmbeddingApiError(Exception):
    pass


class ApiEmbeddingProvider:
    name = "embedding_api"

    def __init__(self, settings: Settings | None = None,
                 transport: httpx.BaseTransport | None = None):
        self.settings = settings or get_settings()
        self.transport = transport  # injectable for tests (MockTransport)

    @property
    def provider_name(self) -> str:
        return (getattr(self.settings, "embedding_provider", "") or "").strip()

    @property
    def base_url(self) -> str:
        return (getattr(self.settings, "embedding_base_url", "") or "").strip()

    @property
    def model(self) -> str:
        return (getattr(self.settings, "embedding_model", "") or "").strip()

    @property
    def _api_key(self) -> str:
        return getattr(self.settings, "embedding_api_key", "") or ""

    @property
    def configured(self) -> bool:
        return bool(self.provider_name
                    and self.provider_name.lower()
                    not in ("none", "not_configured", "disabled", "fake",
                            "hashing")
                    and self.base_url and self.model)

    def embed_many(self, texts: list[str]) -> list[list[float]]:
        if not self.configured:
            raise EmbeddingApiError("Embedding provider is not configured")
        if not texts:
            return []
        url = self.base_url.rstrip("/") + "/embeddings"
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        timeout = float(getattr(self.settings,
                                "embedding_timeout_seconds", 30.0) or 30.0)
        try:
            with httpx.Client(timeout=timeout,
                              transport=self.transport) as client:
                resp = client.post(url, headers=headers, json={
                    "model": self.model, "input": texts})
                resp.raise_for_status()
                data = resp.json()
        except httpx.TimeoutException as exc:
            raise EmbeddingApiError(
                f"Embedding provider timed out after {timeout:g}s") from exc
        except httpx.HTTPStatusError as exc:
            raise EmbeddingApiError(
                f"Embedding provider returned HTTP {exc.response.status_code}"
            ) from exc
        except httpx.HTTPError as exc:
            raise EmbeddingApiError(
                f"Embedding provider request failed: {type(exc).__name__}"
            ) from exc
        except ValueError as exc:
            raise EmbeddingApiError(
                "Embedding provider returned invalid JSON") from exc
        try:
            items = sorted(data["data"], key=lambda d: d.get("index", 0))
            vectors = [[float(v) for v in item["embedding"]]
                       for item in items]
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise EmbeddingApiError(
                "Embedding provider response had no embeddings") from exc
        if len(vectors) != len(texts) or not all(vectors):
            raise EmbeddingApiError(
                "Embedding provider returned a mismatched vector count")
        return vectors

    def embed(self, text: str) -> list[float]:
        return self.embed_many([text])[0]


# Test hook: tests monkeypatch this factory (or pass transports directly).
EMBEDDING_TRANSPORT: httpx.BaseTransport | None = None


def get_phase07_embedding_provider(settings: Settings | None = None):
    """Returns (provider, configured_bool). Provider always has .embed,
    .embed_many, .model. Hashing fallback is labelled lexical."""
    s = settings or get_settings()
    api = ApiEmbeddingProvider(s, transport=EMBEDDING_TRANSPORT)
    if api.configured:
        return api, True
    hashing = HashingEmbeddingProvider(s.ai_embedding_dimension)
    hashing.embed_many = lambda texts: [hashing.embed(t) for t in texts]  # type: ignore[attr-defined]
    return hashing, False


def embedding_status(settings: Settings | None = None) -> dict:
    provider, configured = get_phase07_embedding_provider(settings)
    if configured:
        return {"configured": True, "mode": "embedding_api",
                "label": f"Embedding API ({provider.model})",
                "provider": provider.provider_name, "model": provider.model}
    return {"configured": False, "mode": "lexical_hashing",
            "label": "Lexical hashing embeddings (baseline, not semantic) "
                     "— embedding provider not configured",
            "provider": None, "model": provider.model}
