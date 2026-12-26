"""Google Gemini LLM provider tests — official SDK shapes, fully mocked.

No network calls and no real keys: the SDK client is replaced by a fake
factory that records calls and returns/raises scripted responses/errors.
"""
from types import SimpleNamespace

import pytest
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import ValidationError

from app.core.config import Settings
from app.modules.ai.providers import llm as llm_module
from app.modules.ai.providers.llm import (GeminiProvider, LLMNotConfigured,
                                          LLMProviderError,
                                          OpenAICompatibleProvider,
                                          get_llm_provider)

TEST_KEY = "test-gemini-key-not-real"
TEST_MODEL = "gemini-2.5-flash"


def _settings(**kw):
    values = dict(llm_enabled=True, llm_provider="", llm_base_url="",
                  llm_api_key="", llm_model="", llm_timeout_seconds=30.0,
                  gemini_api_key="", ai_llm_provider="", ai_llm_base_url="",
                  ai_llm_api_key="", ai_llm_model="",
                  ai_llm_timeout_seconds=30.0)
    values.update(kw)
    return Settings(_env_file=None, **values)


class _FakeModels:
    def __init__(self, response=None, exc=None):
        self.response = response
        self.exc = exc
        self.calls = []

    def generate_content(self, *, model, contents, config=None):
        self.calls.append({"model": model, "contents": contents,
                           "config": config})
        if self.exc is not None:
            raise self.exc
        return self.response


def _factory(models):
    """Returns (client_factory, seen_kwargs) without any network client."""
    seen = {}

    def factory(**kwargs):
        seen.update(kwargs)
        return SimpleNamespace(models=models)

    return factory, seen


def _response(text="  Gemini answer  ", prompt_tokens=17,
              completion_tokens=5):
    return SimpleNamespace(text=text, usage_metadata=SimpleNamespace(
        prompt_token_count=prompt_tokens,
        candidates_token_count=completion_tokens))


# ------------------------------------------------------------- selection ---
@pytest.mark.parametrize("name", ["gemini", "GEMINI", " gemini ",
                                  "google_gemini", "GOOGLE-GENAI",
                                  "google_genai"])
def test_factory_selects_gemini_provider_from_env_value(name):
    s = _settings(llm_provider=name, gemini_api_key=TEST_KEY,
                  llm_model=TEST_MODEL)
    provider = get_llm_provider(s)
    assert isinstance(provider, GeminiProvider)
    assert provider.provider_name == "gemini"
    assert provider.configured


def test_factory_default_and_other_providers_keep_openai_adapter():
    s = _settings(llm_provider="openai_compatible",
                  llm_base_url="https://api.openai.com/v1",
                  llm_model="gpt-test", llm_api_key="test-openai-key")
    assert isinstance(get_llm_provider(s), OpenAICompatibleProvider)
    assert isinstance(get_llm_provider(_settings()),
                      OpenAICompatibleProvider)
    # Legacy AI_LLM_* selects Gemini and supplies the shared model fallback.
    legacy = get_llm_provider(_settings(
        ai_llm_provider="gemini", ai_llm_model="gemini-2.5-pro",
        gemini_api_key=TEST_KEY))
    assert isinstance(legacy, GeminiProvider)
    assert legacy.model == "gemini-2.5-pro"


# ---------------------------------------------------------------- status ---
def test_gemini_status_requires_enabled_key_and_model():
    ok = GeminiProvider(_settings(
        llm_provider="gemini", gemini_api_key=TEST_KEY,
        llm_model=TEST_MODEL))
    assert ok.status() == {
        "configured": True,
        "enabled": True,
        "mode": "real",
        "status_label": "Model Available",
        "fallback_label": None,
        "provider": "gemini",
        "model": TEST_MODEL,
    }

    no_key = GeminiProvider(_settings(
        llm_provider="gemini", llm_model=TEST_MODEL))
    status = no_key.status()
    assert status["configured"] is False
    assert status["mode"] == "fallback"
    assert status["status_label"] == "AI Provider Not Configured"
    assert status["fallback_label"]
    called = []
    provider = GeminiProvider(
        _settings(llm_provider="gemini", llm_model=TEST_MODEL),
        client_factory=lambda **kw: called.append(kw))
    with pytest.raises(LLMNotConfigured):
        provider.complete([{"role": "user", "content": "hi"}])
    assert called == []

    disabled = GeminiProvider(_settings(
        llm_enabled=False, llm_provider="gemini",
        gemini_api_key=TEST_KEY, llm_model=TEST_MODEL))
    assert disabled.status()["status_label"] == "AI Provider Disabled"
    with pytest.raises(LLMNotConfigured):
        disabled.complete([{"role": "user", "content": "hi"}])

    # Startup validation still refuses a selected provider without a model.
    with pytest.raises(ValidationError, match="LLM_MODEL is blank"):
        _settings(llm_provider="gemini", gemini_api_key=TEST_KEY)
    # Legacy provider + missing model is reported unconfigured, never guesses.
    missing_model = get_llm_provider(_settings(
        ai_llm_provider="gemini", gemini_api_key=TEST_KEY))
    assert isinstance(missing_model, GeminiProvider)
    assert missing_model.configured is False


def test_gemini_key_is_only_read_from_gemini_api_key():
    generic_key = "sk-openai-style-key"
    current = GeminiProvider(_settings(
        llm_provider="gemini", llm_model=TEST_MODEL,
        llm_api_key=generic_key, ai_llm_api_key=generic_key))
    assert current.configured is False
    legacy = GeminiProvider(_settings(
        ai_llm_provider="gemini", ai_llm_model=TEST_MODEL,
        ai_llm_api_key=generic_key))
    assert legacy.configured is False


# --------------------------------------------------------------- success ---
def test_gemini_complete_maps_messages_config_timeout_usage_and_result():
    models = _FakeModels(_response())
    factory, seen = _factory(models)
    provider = GeminiProvider(
        _settings(llm_provider="gemini", gemini_api_key=TEST_KEY,
                  llm_model=TEST_MODEL, llm_timeout_seconds=12.5),
        client_factory=factory)
    result = provider.complete([
        {"role": "system", "content": "Rule one."},
        {"role": "system", "content": "Rule two."},
        {"role": "user", "content": "First user part."},
        {"role": "user", "content": "Second user part."},
        {"role": "assistant", "content": "Model reply."},
        {"role": "user", "content": "Final question."},
    ], max_tokens=321, temperature=0.4)

    assert result.text == "Gemini answer"
    assert (result.provider, result.model, result.mode) == (
        "gemini", TEST_MODEL, "real")
    assert result.prompt_tokens == 17
    assert result.completion_tokens == 5

    # The official SDK client gets the key and millisecond timeout.
    assert seen["api_key"] == TEST_KEY
    assert isinstance(seen["http_options"], types.HttpOptions)
    assert seen["http_options"].timeout == 12500
    assert len(models.calls) == 1
    call = models.calls[0]
    assert call["model"] == TEST_MODEL

    config = call["config"]
    assert isinstance(config, types.GenerateContentConfig)
    assert config.temperature == 0.4
    assert config.max_output_tokens == 321
    assert config.system_instruction == "Rule one.\n\nRule two."

    contents = call["contents"]
    assert [c.role for c in contents] == ["user", "model", "user"]
    assert [p.text for p in contents[0].parts] == [
        "First user part.", "Second user part."]
    assert [p.text for p in contents[1].parts] == ["Model reply."]
    assert [p.text for p in contents[2].parts] == ["Final question."]


def test_gemini_legacy_ai_llm_timeout_seconds_is_honoured(monkeypatch):
    monkeypatch.delenv("LLM_TIMEOUT_SECONDS", raising=False)
    settings = Settings(_env_file=None, ai_llm_provider="gemini",
                        ai_llm_model=TEST_MODEL,
                        ai_llm_timeout_seconds=7.5,
                        gemini_api_key=TEST_KEY)
    factory, seen = _factory(_FakeModels(_response()))
    provider = get_llm_provider(settings)
    assert isinstance(provider, GeminiProvider)
    provider._client_factory = factory
    assert provider.complete([{"role": "user", "content": "hi"}]).text == (
        "Gemini answer")
    assert seen["http_options"].timeout == 7500


def test_gemini_complete_without_system_or_usage_and_truncates():
    models = _FakeModels(SimpleNamespace(text="x" * 25000))
    factory, seen = _factory(models)
    provider = GeminiProvider(
        _settings(llm_provider="gemini", gemini_api_key=TEST_KEY,
                  llm_model=TEST_MODEL),
        client_factory=factory)
    result = provider.complete([{"role": "user", "content": "hello"}])

    assert len(result.text) == 20000
    assert result.prompt_tokens is None
    assert result.completion_tokens is None
    assert models.calls[0]["config"].system_instruction is None
    assert models.calls[0]["config"].max_output_tokens == 800
    assert seen["http_options"].timeout == 30000


# ---------------------------------------------------------------- errors ---
@pytest.mark.parametrize("code", [400, 401, 403, 429, 500, 503])
def test_gemini_api_error_never_leaks_key_or_body(code):
    secret_body = f"provider said key {TEST_KEY} is invalid"
    error = genai_errors.APIError(
        code, {"error": {"code": code, "message": secret_body,
                         "status": "ERROR"}})
    provider = GeminiProvider(
        _settings(llm_provider="gemini", gemini_api_key=TEST_KEY,
                  llm_model=TEST_MODEL),
        client_factory=_factory(_FakeModels(exc=error))[0])
    with pytest.raises(LLMProviderError) as excinfo:
        provider.complete([{"role": "user", "content": "hi"}])
    message = str(excinfo.value)
    assert message == f"Gemini provider returned HTTP {code}"
    assert TEST_KEY not in message
    assert "provider said" not in message


@pytest.mark.parametrize("code", [408, 504])
def test_gemini_timeout_status_codes_report_timeout(code):
    error = genai_errors.APIError(
        code, {"error": {"code": code, "message": f"slow {TEST_KEY}"}})
    provider = GeminiProvider(
        _settings(llm_provider="gemini", gemini_api_key=TEST_KEY,
                  llm_model=TEST_MODEL, llm_timeout_seconds=12.5),
        client_factory=_factory(_FakeModels(exc=error))[0])
    with pytest.raises(LLMProviderError) as excinfo:
        provider.complete([{"role": "user", "content": "hi"}])
    assert str(excinfo.value) == "Gemini provider timed out after 12.5s"
    assert TEST_KEY not in str(excinfo.value)


def test_gemini_transport_timeout_and_generic_error_are_sanitized():
    settings = _settings(llm_provider="gemini", gemini_api_key=TEST_KEY,
                         llm_model=TEST_MODEL)
    timeout_provider = GeminiProvider(
        settings,
        client_factory=_factory(_FakeModels(
            exc=TimeoutError(f"connect timed out for {TEST_KEY}")))[0])
    with pytest.raises(LLMProviderError) as excinfo:
        timeout_provider.complete([{"role": "user", "content": "hi"}])
    assert str(excinfo.value) == "Gemini provider timed out after 30s"
    assert TEST_KEY not in str(excinfo.value)

    generic_provider = GeminiProvider(
        settings,
        client_factory=_factory(_FakeModels(
            exc=RuntimeError(f"reset while using {TEST_KEY}")))[0])
    with pytest.raises(LLMProviderError) as excinfo:
        generic_provider.complete([{"role": "user", "content": "hi"}])
    assert str(excinfo.value) == (
        "Gemini provider request failed: RuntimeError")
    assert TEST_KEY not in str(excinfo.value)
    assert "reset while" not in str(excinfo.value)


def test_gemini_empty_blocked_and_invalid_requests():
    settings = _settings(llm_provider="gemini", gemini_api_key=TEST_KEY,
                         llm_model=TEST_MODEL)
    for response in (SimpleNamespace(text="   "), SimpleNamespace(text=""),
                     SimpleNamespace(text=None), None):
        provider = GeminiProvider(
            settings, client_factory=_factory(_FakeModels(response))[0])
        with pytest.raises(LLMProviderError, match="no completion"):
            provider.complete([{"role": "user", "content": "hi"}])

    class Blocked:
        usage_metadata = None

        @property
        def text(self):
            raise ValueError(f"blocked prompt containing {TEST_KEY}")

    provider = GeminiProvider(
        settings, client_factory=_factory(_FakeModels(Blocked()))[0])
    with pytest.raises(LLMProviderError) as excinfo:
        provider.complete([{"role": "user", "content": "hi"}])
    assert str(excinfo.value) == "Gemini provider returned no completion"
    assert TEST_KEY not in str(excinfo.value)

    models = _FakeModels(_response())
    provider = GeminiProvider(
        settings, client_factory=_factory(models)[0])
    for messages in ([], [{"role": "system", "content": "only system"}],
                     ["not-a-dict"]):
        with pytest.raises(LLMProviderError):
            provider.complete(messages)
    assert models.calls == []


def test_gemini_missing_sdk_reports_provider_error(monkeypatch):
    called = []

    def missing():
        raise ImportError("No module named 'google'")

    monkeypatch.setattr(llm_module, "_load_genai_sdk", missing)
    provider = GeminiProvider(
        _settings(llm_provider="gemini", gemini_api_key=TEST_KEY,
                  llm_model=TEST_MODEL),
        client_factory=lambda **kw: called.append(kw))
    with pytest.raises(LLMProviderError, match="not installed"):
        provider.complete([{"role": "user", "content": "hi"}])
    assert called == []

    def broken():
        raise RuntimeError(f"SDK init error with {TEST_KEY}")

    monkeypatch.setattr(llm_module, "_load_genai_sdk", broken)
    with pytest.raises(LLMProviderError) as excinfo:
        provider.complete([{"role": "user", "content": "hi"}])
    assert str(excinfo.value) == (
        "Gemini provider unavailable: google-genai SDK failed to load "
        "(RuntimeError)")
    assert TEST_KEY not in str(excinfo.value)
    assert called == []


# ------------------------------------------------------------ integration ---
def test_phase07_llm_status_reports_gemini(monkeypatch):
    from app.modules.phase07 import service as svc

    provider = GeminiProvider(_settings(
        llm_provider="gemini", gemini_api_key=TEST_KEY,
        llm_model=TEST_MODEL))
    monkeypatch.setattr(svc, "get_llm_provider", lambda: provider)
    assert svc.llm_status() == {
        "configured": True,
        "mode": "llm",
        "label": f"AI provider configured (gemini / {TEST_MODEL})",
        "provider": "gemini",
        "model": TEST_MODEL,
    }


def test_admin_settings_reports_gemini_configured_without_leaking_key(
        client, monkeypatch):
    from app.modules.blueprint_api import router as blueprint_router
    from tests.conftest import auth, login

    token = login(client, "admin@test.example", "AdminPass123")[
        "access_token"]
    configured = GeminiProvider(_settings(
        llm_provider="gemini", gemini_api_key=TEST_KEY,
        llm_model=TEST_MODEL))
    monkeypatch.setattr(blueprint_router, "get_llm_provider",
                        lambda: configured)
    r = client.get("/api/v1/admin/settings", headers=auth(token))
    assert r.status_code == 200, r.text
    assert r.json()["llm_configured"] is True
    assert TEST_KEY not in r.text

    unconfigured = GeminiProvider(_settings(
        llm_provider="gemini", llm_model=TEST_MODEL))
    monkeypatch.setattr(blueprint_router, "get_llm_provider",
                        lambda: unconfigured)
    r = client.get("/api/v1/admin/settings", headers=auth(token))
    assert r.status_code == 200, r.text
    assert r.json()["llm_configured"] is False
