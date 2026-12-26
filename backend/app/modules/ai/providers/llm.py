"""LLM provider adapters: OpenAI-compatible HTTP and Google Gemini (official SDK).

Configuration (server-side .env only, never embedded keys or logged):
  Shared: LLM_ENABLED=true|false, LLM_PROVIDER, LLM_MODEL,
          LLM_TIMEOUT_SECONDS.
  LLM_PROVIDER=openai_compatible (or any custom label): LLM_BASE_URL, and
          optional LLM_API_KEY (may be blank for keyless local servers).
  LLM_PROVIDER=gemini: GEMINI_API_KEY (required). Uses the official
          `google-genai` SDK; LLM_BASE_URL is ignored.
  Legacy AI_LLM_PROVIDER/BASE_URL/API_KEY/MODEL/TIMEOUT_SECONDS values are
  honoured as a per-field fallback when the matching LLM_* value is blank.
  GEMINI_API_KEY is never read from AI_LLM_API_KEY; use GEMINI_API_KEY.
With no provider configured (or LLM_ENABLED=false) the selected provider
reports not configured/disabled and callers run their clearly labelled
deterministic fallback — no fake model output is ever presented as a real
completion. Keys are only used for their provider call and are never logged
or returned by the API.
"""
from dataclasses import dataclass
from typing import Any, Callable, Protocol

import httpx

from app.core.config import Settings, get_settings


class LLMNotConfigured(Exception):
    pass


class LLMProviderError(Exception):
    pass


@dataclass
class LLMResult:
    text: str
    provider: str
    model: str
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    mode: str = "real"  # always a real provider response


class LLMProvider(Protocol):
    """Common interface implemented by every LLM adapter (duck-typed)."""

    @property
    def configured(self) -> bool: ...

    @property
    def provider_name(self) -> str: ...

    @property
    def model(self) -> str: ...

    def status(self) -> dict: ...

    def complete(self, messages: list[dict], max_tokens: int = 800,
                 temperature: float = 0.2) -> LLMResult: ...


# Selected provider aliases routed to the native Gemini adapter. Every other
# non-blank provider label keeps using the OpenAI-compatible adapter.
GEMINI_PROVIDER_NAMES = frozenset({
    "gemini", "google_gemini", "google-genai", "google_genai",
})


def _effective_provider_name(settings: Settings) -> str:
    return (getattr(settings, "llm_provider", "")
            or settings.ai_llm_provider or "").strip()


def _effective_model(settings: Settings) -> str:
    return (getattr(settings, "llm_model", "")
            or settings.ai_llm_model or "").strip()


def _effective_timeout(settings: Settings) -> float:
    """LLM_TIMEOUT_SECONDS primary; AI_LLM_TIMEOUT_SECONDS legacy fallback.

    Settings populate defaults eagerly, so use model_fields_set (when
    available) to tell an explicitly supplied LLM_TIMEOUT_SECONDS apart from
    the default 30 and only then fall back to the legacy AI_* value.
    """
    fields = getattr(settings, "model_fields_set", set())
    current = getattr(settings, "llm_timeout_seconds", None)
    legacy = getattr(settings, "ai_llm_timeout_seconds", None)
    if "llm_timeout_seconds" not in fields and "ai_llm_timeout_seconds" in fields:
        return float(legacy or 30.0)
    return float(current or legacy or 30.0)


def _clamp_tokens(value) -> int | None:
    try:
        return max(0, min(int(value), 10_000_000))
    except (TypeError, ValueError):
        return None


def _provider_status(enabled: bool, configured: bool, provider_name: str,
                     model: str) -> dict:
    if not enabled:
        label, mode = "AI Provider Disabled", "fallback"
    elif configured:
        label, mode = "Model Available", "real"
    else:
        label, mode = "AI Provider Not Configured", "fallback"
    return {
        "configured": configured,
        "enabled": enabled,
        "mode": mode,
        "status_label": label,
        "fallback_label": (None if mode == "real" else
                           "Deterministic fallback — no LLM configured; "
                           "answers are rule-based, not model-generated"),
        "provider": provider_name or None,
        "model": model or None,
    }


class OpenAICompatibleProvider:
    """Works with any OpenAI-compatible /chat/completions endpoint
    (OpenAI, Azure OpenAI gateways, Ollama/LM Studio/vLLM local servers…)."""

    def __init__(self, settings: Settings | None = None,
                 transport: httpx.BaseTransport | None = None):
        self.settings = settings or get_settings()
        self.transport = transport  # injectable for tests (MockTransport)

    # Effective config: LLM_* primary, AI_LLM_* legacy fallback.
    @property
    def enabled(self) -> bool:
        return bool(getattr(self.settings, "llm_enabled", True))

    @property
    def provider_name(self) -> str:
        return _effective_provider_name(self.settings)

    @property
    def base_url(self) -> str:
        s = self.settings
        return (getattr(s, "llm_base_url", "") or s.ai_llm_base_url or "").strip()

    @property
    def model(self) -> str:
        return _effective_model(self.settings)

    @property
    def _api_key(self) -> str:
        s = self.settings
        return getattr(s, "llm_api_key", "") or s.ai_llm_api_key or ""

    @property
    def _timeout(self) -> float:
        return _effective_timeout(self.settings)

    @property
    def configured(self) -> bool:
        return bool(self.enabled and self.provider_name
                    and self.provider_name.lower()
                    not in ("none", "not_configured", "disabled", "fake")
                    and self.base_url and self.model)

    def status(self) -> dict:
        return _provider_status(self.enabled, self.configured,
                                self.provider_name, self.model)

    def complete(self, messages: list[dict], max_tokens: int = 800,
                 temperature: float = 0.2) -> LLMResult:
        if not self.enabled:
            raise LLMNotConfigured("AI provider is disabled (LLM_ENABLED=false)")
        if not self.configured:
            raise LLMNotConfigured("AI provider is not configured")
        url = self.base_url.rstrip("/") + "/chat/completions"
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        try:
            with httpx.Client(timeout=self._timeout,
                              transport=self.transport) as client:
                resp = client.post(url, headers=headers, json={
                    "model": self.model, "messages": messages,
                    "temperature": temperature, "max_tokens": max_tokens})
                resp.raise_for_status()
                data = resp.json()
        except httpx.TimeoutException as exc:
            raise LLMProviderError(
                f"LLM provider timed out after {self._timeout:g}s") from exc
        except httpx.HTTPStatusError as exc:
            raise LLMProviderError(
                f"LLM provider returned HTTP {exc.response.status_code}"
            ) from exc
        except httpx.HTTPError as exc:
            # Never echo headers/keys; status/type only.
            raise LLMProviderError(
                f"LLM provider request failed: {type(exc).__name__}") from exc
        except ValueError as exc:
            raise LLMProviderError("LLM provider returned invalid JSON") from exc
        try:
            text = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMProviderError(
                "LLM provider response had no completion") from exc
        usage = data.get("usage") or {}

        return LLMResult(text=str(text).strip()[:20000],
                         provider=self.provider_name,
                         model=self.model,
                         prompt_tokens=_clamp_tokens(usage.get("prompt_tokens")),
                         completion_tokens=_clamp_tokens(
                             usage.get("completion_tokens")))


def _load_genai_sdk():
    """Import the official Google Gen AI SDK lazily.

    Kept behind a helper so the rest of the app stays importable if the
    dependency is missing and so tests can simulate an unavailable SDK.
    """
    from google import genai
    from google.genai import errors as genai_errors
    from google.genai import types
    return genai, types, genai_errors


def _is_timeout_error(exc: BaseException) -> bool:
    if isinstance(exc, TimeoutError):
        return True
    return any("Timeout" in cls.__name__ for cls in type(exc).__mro__)


class GeminiProvider:
    """Google Gemini adapter using the official `google-genai` SDK.

    Implements the same interface as OpenAICompatibleProvider so callers
    (assistant orchestration, Phase 07 service, status endpoints) are
    provider-agnostic. Reads GEMINI_API_KEY only; LLM_MODEL and
    LLM_TIMEOUT_SECONDS (with legacy AI_LLM_* fallback) are shared.
    """

    def __init__(self, settings: Settings | None = None,
                 client_factory: Callable[..., Any] | None = None):
        self.settings = settings or get_settings()
        # Injectable for tests: called with api_key=... and http_options=...
        self._client_factory = client_factory

    @property
    def enabled(self) -> bool:
        return bool(getattr(self.settings, "llm_enabled", True))

    @property
    def provider_name(self) -> str:
        return "gemini"

    @property
    def model(self) -> str:
        return _effective_model(self.settings)

    @property
    def _api_key(self) -> str:
        return (getattr(self.settings, "gemini_api_key", "") or "").strip()

    @property
    def _timeout(self) -> float:
        return _effective_timeout(self.settings)

    @property
    def configured(self) -> bool:
        return bool(self.enabled and self._api_key and self.model)

    def status(self) -> dict:
        return _provider_status(self.enabled, self.configured,
                                self.provider_name, self.model)

    def complete(self, messages: list[dict], max_tokens: int = 800,
                 temperature: float = 0.2) -> LLMResult:
        if not self.enabled:
            raise LLMNotConfigured("AI provider is disabled (LLM_ENABLED=false)")
        if not self.configured:
            raise LLMNotConfigured("AI provider is not configured")
        try:
            genai, types, genai_errors = _load_genai_sdk()
        except ImportError as exc:
            raise LLMProviderError(
                "Gemini provider unavailable: google-genai package is not installed"
            ) from exc
        except Exception as exc:
            # Import-time failures other than missing package are sanitized
            # to the exception type only (never raw provider/SDK text).
            raise LLMProviderError(
                "Gemini provider unavailable: "
                f"google-genai SDK failed to load ({type(exc).__name__})"
            ) from exc
        system_instruction, contents = self._build_contents(messages, types)
        try:
            config = types.GenerateContentConfig(
                temperature=float(temperature),
                max_output_tokens=int(max_tokens),
                **({"system_instruction": system_instruction}
                   if system_instruction else {}))
            http_options = types.HttpOptions(
                timeout=max(1, int(round(self._timeout * 1000))))
            if self._client_factory is not None:
                client = self._client_factory(
                    api_key=self._api_key, http_options=http_options)
            else:
                client = genai.Client(
                    api_key=self._api_key, http_options=http_options)
            response = client.models.generate_content(
                model=self.model, contents=contents, config=config)
        except genai_errors.APIError as exc:
            code = getattr(exc, "code", None)
            if code in (408, 504):
                raise LLMProviderError(
                    f"Gemini provider timed out after {self._timeout:g}s"
                ) from exc
            raise LLMProviderError(
                f"Gemini provider returned HTTP {code or 'error'}") from exc
        except LLMProviderError:
            raise
        except Exception as exc:
            # Never echo provider/transport exception text: it may contain
            # request details. Report only a timeout or exception type.
            if _is_timeout_error(exc):
                raise LLMProviderError(
                    f"Gemini provider timed out after {self._timeout:g}s"
                ) from exc
            raise LLMProviderError(
                f"Gemini provider request failed: {type(exc).__name__}"
            ) from exc

        text = self._extract_text(response)
        usage = getattr(response, "usage_metadata", None)
        return LLMResult(
            text=text.strip()[:20000],
            provider=self.provider_name,
            model=self.model,
            prompt_tokens=_clamp_tokens(
                getattr(usage, "prompt_token_count", None)),
            completion_tokens=_clamp_tokens(
                getattr(usage, "candidates_token_count", None)))

    @staticmethod
    def _build_contents(messages: list[dict], types):
        """Map OpenAI-style messages to Gemini contents + system instruction.

        System messages become GenerateContentConfig.system_instruction;
        assistant/model roles become Gemini's "model" role; consecutive
        same-role messages are merged into one Content with multiple parts.
        """
        if not isinstance(messages, (list, tuple)) or not messages:
            raise LLMProviderError("Gemini provider request had no messages")
        system_parts: list[str] = []
        contents: list[Any] = []
        for message in messages:
            if not isinstance(message, dict):
                raise LLMProviderError(
                    "Gemini provider received an invalid message")
            role = str(message.get("role", "user") or "user").strip().lower()
            content = message.get("content", "")
            if content is None:
                content = ""
            if not isinstance(content, str):
                content = str(content)
            if role == "system":
                if content.strip():
                    system_parts.append(content)
                continue
            if not content.strip():
                continue
            gemini_role = "model" if role in ("assistant", "model") else "user"
            if contents and contents[-1].role == gemini_role:
                contents[-1].parts.append(types.Part.from_text(text=content))
            else:
                contents.append(types.Content(
                    role=gemini_role,
                    parts=[types.Part.from_text(text=content)]))
        if not contents:
            raise LLMProviderError("Gemini provider request had no messages")
        system_instruction = "\n\n".join(system_parts) or None
        return system_instruction, contents

    @staticmethod
    def _extract_text(response) -> str:
        try:
            text = getattr(response, "text", None)
        except Exception as exc:
            # The SDK can raise when a prompt is blocked or candidates are empty.
            raise LLMProviderError(
                "Gemini provider returned no completion") from exc
        if not isinstance(text, str) or not text.strip():
            raise LLMProviderError("Gemini provider returned no completion")
        return text


def get_llm_provider(settings: Settings | None = None) -> LLMProvider:
    s = settings or get_settings()
    if _effective_provider_name(s).lower() in GEMINI_PROVIDER_NAMES:
        return GeminiProvider(s)
    return OpenAICompatibleProvider(s)
