"""Blueprint v2 real providers: Stripe/Easypaisa/JazzCash + LLM.

All network is mocked (httpx.MockTransport); no real keys, no real charges.
Live-mode guards, webhook/callback signatures, idempotent settlement,
enrollment state machine, refunds and earnings are covered.
"""
import hashlib
import hmac
import json
import time
import uuid
from types import SimpleNamespace
from urllib.parse import parse_qs

import httpx
import pytest
from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.modules.ai.providers.llm import (LLMNotConfigured, LLMProviderError,
                                          OpenAICompatibleProvider)
from app.modules.payments import router as payments_router
from app.modules.payments.providers import (PaymentNotConfigured,
                                            get_payment_provider,
                                            pkr_to_minor)
from app.modules.payments.stripe_provider import (StripeProvider,
                                                  verify_stripe_signature)
from app.modules.payments.wallets import (EasypaisaProvider, JazzCashProvider,
                                          verify_callback_signature)
from tests.conftest import auth, login, register

WEBHOOK_SECRET = "whsec_testsecret"


def _settings(**kw):
    return Settings(_env_file=None, **kw)


def _production_settings(**kw):
    values = {
        "environment": "production",
        "database_url": "postgresql+psycopg://skillbridge:secure-production-database-password-123@db:5432/skillbridge",
        "jwt_secret": "secure-production-jwt-secret-at-least-32-characters",
        "cors_origins": "https://skillbridge.example",
        "frontend_url": "https://skillbridge.example",
        "smtp_host": "smtp.mail-provider.example.net",
        "smtp_from": "no-reply@skillbridge.example.net",
        "smtp_user": "mailer",
        "smtp_password": "smtp-test-secret",
        "expose_dev_tokens": False,
        "payment_sandbox_enabled": False,
    }
    values.update(kw)
    return Settings(_env_file=None, **values)


def _student(client):
    email = f"v2{uuid.uuid4().hex[:10]}@test.example"
    return register(client, email, "STUDENT", "V2 Student")["access_token"]


def _course(client):
    courses = client.get("/api/v1/courses").json()["items"]
    return next(c for c in courses if "Mathematics" in c["title"])


def _stripe_signature(payload: bytes, secret=WEBHOOK_SECRET, ts=None):
    ts = ts or int(time.time())
    sig = hmac.new(secret.encode(), f"{ts}.".encode() + payload,
                   hashlib.sha256).hexdigest()
    return f"t={ts},v1={sig}"


def _mock_stripe_client(responses):
    calls = []

    class Resource:
        def __init__(self, path):
            self.path = path

        def create(self, params, options=None):
            calls.append((f"{self.path}.create", params, options))
            return responses[f"{self.path}.create"]

        def retrieve(self, object_id, params=None, options=None):
            calls.append((f"{self.path}.retrieve", object_id, params, options))
            return responses[f"{self.path}.retrieve"]

    client = SimpleNamespace(v1=SimpleNamespace(
        checkout=SimpleNamespace(sessions=Resource("checkout.sessions")),
        payment_intents=Resource("payment_intents"),
        refunds=Resource("refunds")))
    return client, calls


# ------------------------------------------------------------- config ---
def test_live_stripe_key_refused_without_flag():
    with pytest.raises(ValidationError, match="LIVE key"):
        _settings(stripe_secret_key="sk_live_abc")
    with pytest.raises(ValidationError, match="LIVE key"):
        _settings(stripe_publishable_key="pk_live_abc")


def test_test_key_refused_in_live_mode_and_live_needs_own_keys():
    with pytest.raises(ValidationError, match="TEST key"):
        _settings(payments_live_enabled=True, payment_provider="stripe",
                  stripe_secret_key="sk_test_abc",
                  stripe_webhook_secret=WEBHOOK_SECRET)
    with pytest.raises(ValidationError, match="incomplete"):
        _settings(payments_live_enabled=True, payment_provider="stripe")
    with pytest.raises(ValidationError, match="contradictory"):
        _settings(payments_live_enabled=True, payment_provider="sandbox")
    ok = _settings(payments_live_enabled=True, payment_provider="stripe",
                   stripe_secret_key="sk_live_abc",
                   stripe_webhook_secret=WEBHOOK_SECRET)
    assert ok.payments_mode == "live"
    assert _settings(stripe_secret_key="sk_test_abc").payments_mode == "test"


def test_wallet_live_mode_refuses_sandbox_url_and_missing_merchant():
    with pytest.raises(ValidationError, match="sandbox"):
        _settings(payments_live_enabled=True, payment_provider="easypaisa",
                  easypaisa_merchant_id="m1", easypaisa_api_key="k",
                  easypaisa_api_base_url="https://sandbox.example/pay")
    with pytest.raises(ValidationError, match="incomplete"):
        _settings(payments_live_enabled=True, payment_provider="jazzcash",
                  jazzcash_merchant_id="m1")


def test_production_settings_fail_closed_and_accept_secure_test_mode():
    assert _production_settings().environment == "production"
    with pytest.raises(ValidationError, match="EXPOSE_DEV_TOKENS"):
        _production_settings(expose_dev_tokens=True)
    with pytest.raises(ValidationError, match="PAYMENT_SANDBOX_ENABLED"):
        _production_settings(payment_sandbox_enabled=True)
    with pytest.raises(ValidationError, match="JWT_SECRET"):
        _production_settings(jwt_secret="change-me")
    with pytest.raises(ValidationError, match="HTTPS"):
        _production_settings(frontend_url="http://localhost:3000")
    with pytest.raises(ValidationError, match="SMTP"):
        _production_settings(smtp_host="")


# -------------------------------------------------------------- stripe ---
def test_stripe_checkout_form_minor_units_and_idempotency():
    client, calls = _mock_stripe_client({
        "checkout.sessions.create": SimpleNamespace(
            id="cs_test_123", url="https://checkout.stripe.com/c/pay/x")})
    provider = StripeProvider(_settings(stripe_secret_key="sk_test_abc"),
                              stripe_client=client)
    result = provider.create_checkout(
        transaction_id="txn-1", amount_pkr=5000, description="Course",
        customer_email="s@test.example",
        success_url="https://app.example/ok", cancel_url="https://app.example/no",
        idempotency_key="key-1")
    assert result.checkout_url.startswith("https://checkout.stripe.com/")
    assert result.mode == "test"
    assert calls[0][0] == "checkout.sessions.create"
    assert calls[0][2] == {"idempotency_key": "key-1"}
    checkout = calls[0][1]
    assert checkout["line_items"][0]["price_data"]["unit_amount"] == 500000
    assert checkout["line_items"][0]["price_data"]["currency"] == "pkr"
    assert checkout["metadata"]["transaction_id"] == "txn-1"
    assert checkout["payment_intent_data"]["metadata"]["transaction_id"] == "txn-1"
    assert pkr_to_minor(1) == 100


def test_stripe_refund_resolves_session_to_payment_intent():
    client, calls = _mock_stripe_client({
        "checkout.sessions.retrieve": SimpleNamespace(
            id="cs_test_9", payment_intent="pi_9"),
        "refunds.create": SimpleNamespace(
            id="re_1", amount=100000, status="succeeded")})
    provider = StripeProvider(_settings(stripe_secret_key="sk_test_abc"),
                              stripe_client=client)
    refund = provider.refund(provider_reference="cs_test_9", amount_pkr=1000)
    assert refund.amount_pkr == 1000 and refund.status == "succeeded"
    assert calls[0] == ("checkout.sessions.retrieve", "cs_test_9", None, None)
    assert calls[1][0] == "refunds.create"
    assert calls[1][1] == {"payment_intent": "pi_9", "amount": "100000"}


def test_stripe_webhook_signature_good_bad_and_stale():
    payload = b'{"type":"checkout.session.completed"}'
    assert verify_stripe_signature(payload, _stripe_signature(payload),
                                   WEBHOOK_SECRET)
    assert not verify_stripe_signature(payload, _stripe_signature(payload, "whsec_wrong"),
                                       WEBHOOK_SECRET)
    stale = _stripe_signature(payload, ts=int(time.time()) - 10_000)
    assert not verify_stripe_signature(payload, stale, WEBHOOK_SECRET)
    assert not verify_stripe_signature(payload, "garbage", WEBHOOK_SECRET)
    assert not verify_stripe_signature(payload, _stripe_signature(payload), "")


def test_unconfigured_provider_raises_not_configured():
    with pytest.raises(PaymentNotConfigured):
        get_payment_provider("stripe", _settings()).create_checkout(
            transaction_id="t", amount_pkr=100, description="x",
            success_url="https://a.example", cancel_url="https://b.example")
    with pytest.raises(PaymentNotConfigured):
        get_payment_provider("nope", _settings())


def test_payment_config_reports_mode_without_exposing_provider_secrets(client):
    response = client.get("/api/v1/payments/config")
    assert response.status_code == 200
    body = response.json()
    assert body["mode"] in ("test", "live")
    assert isinstance(body["sandbox_enabled"], bool)
    assert isinstance(body["provider_configured"], bool)
    assert not any("key" in field.lower() or "secret" in field.lower()
                   for field in body)


# ------------------------------------------------------------- wallets ---
def test_easypaisa_checkout_signed_and_callback_verifies():
    s = _settings(easypaisa_merchant_id="m1", easypaisa_store_id="store1",
                  easypaisa_api_key="hashkey",
                  easypaisa_api_base_url="https://sandbox.example/easypaisa",
                  easypaisa_return_url="https://app.example/return")
    provider = EasypaisaProvider(s)
    result = provider.create_checkout(transaction_id="txn-ep",
                                      amount_pkr=2500, description="Course")
    assert result.form_fields["orderId"] == "txn-ep"
    assert result.form_fields["transactionAmount"] == "2500.00"
    assert result.mode == "test"
    callback = {"orderId": "txn-ep", "responseCode": "0000",
                "transactionAmount": "2500.00"}
    from app.modules.payments.providers import canonical_fields, hmac_hex
    callback["signature"] = hmac_hex(
        "hashkey", canonical_fields(
            {k.lower(): v for k, v in callback.items()}, {"signature"}))
    assert verify_callback_signature(callback, "hashkey")
    assert not verify_callback_signature({**callback, "transactionAmount": "1.00"},
                                         "hashkey")
    assert provider.callback_outcome(callback) == (True, "txn-ep", 2500)


def test_jazzcash_checkout_secure_hash_and_callback():
    s = _settings(jazzcash_merchant_id="MC1", jazzcash_password="pw",
                  jazzcash_integrity_salt="salt123",
                  jazzcash_api_base_url="https://sandbox.example/jazzcash",
                  jazzcash_return_url="https://app.example/return")
    provider = JazzCashProvider(s)
    result = provider.create_checkout(transaction_id="txn-jc-1",
                                      amount_pkr=3000, description="Course")
    assert result.form_fields["pp_Amount"] == "300000"  # paisa
    assert result.form_fields["pp_SecureHash"]
    callback = {"pp_ResponseCode": "000", "pp_Amount": "300000",
                "ppmpf_1": "txn-jc-1", "pp_TxnRefNo": "txnjc1"}
    callback["pp_SecureHash"] = provider._secure_hash(callback)
    assert provider.verify_callback(callback)
    assert not provider.verify_callback({**callback, "pp_Amount": "100"})
    assert provider.callback_outcome(callback) == (True, "txn-jc-1", 3000)


# ----------------------------------------------------------------- LLM ---
def test_llm_real_completion_via_mocked_http():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("authorization")
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={
            "choices": [{"message": {"content": "  Real answer  "}}],
            "usage": {"prompt_tokens": 11, "completion_tokens": 3}})

    s = _settings(llm_provider="openai_compatible",
                  llm_base_url="https://api.openai.com/v1",
                  llm_api_key="sk-test-llm", llm_model="gpt-test")
    provider = OpenAICompatibleProvider(
        s, transport=httpx.MockTransport(handler))
    assert provider.status()["mode"] == "real"
    result = provider.complete([{"role": "user", "content": "hi"}])
    assert result.text == "Real answer" and result.mode == "real"
    assert result.prompt_tokens == 11
    assert seen["url"] == "https://api.openai.com/v1/chat/completions"
    assert seen["auth"] == "Bearer sk-test-llm"
    assert seen["body"]["model"] == "gpt-test"


def test_llm_disabled_and_unconfigured_fallback_labels():
    disabled = OpenAICompatibleProvider(_settings(llm_enabled=False))
    assert disabled.status()["status_label"] == "AI Provider Disabled"
    assert disabled.status()["fallback_label"]
    with pytest.raises(LLMNotConfigured):
        disabled.complete([{"role": "user", "content": "hi"}])
    blank = OpenAICompatibleProvider(_settings())
    assert blank.status()["mode"] == "fallback"
    assert "Not Configured" in blank.status()["status_label"]
    with pytest.raises(LLMNotConfigured):
        blank.complete([{"role": "user", "content": "hi"}])
    # Legacy AI_LLM_* still configures the provider.
    legacy = OpenAICompatibleProvider(_settings(
        ai_llm_provider="openai_compatible",
        ai_llm_base_url="https://api.openai.com/v1", ai_llm_model="m"))
    assert legacy.configured


def test_llm_provider_error_never_leaks_key():
    def handler(request):
        return httpx.Response(401, json={"error": "bad key sk-secret-llm"})

    s = _settings(llm_provider="openai_compatible",
                  llm_base_url="https://api.openai.com/v1",
                  llm_api_key="sk-secret-llm", llm_model="gpt-test")
    provider = OpenAICompatibleProvider(
        s, transport=httpx.MockTransport(handler))
    with pytest.raises(LLMProviderError) as exc:
        provider.complete([{"role": "user", "content": "hi"}])
    assert "sk-secret-llm" not in str(exc.value)
    assert "401" in str(exc.value)


# --------------------------------------------------------- integration ---
def _mock_stripe(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "stripe_secret_key", "sk_test_abc")
    monkeypatch.setattr(settings, "stripe_webhook_secret", WEBHOOK_SECRET)
    monkeypatch.setattr(settings, "stripe_success_url", "https://app.example/ok")
    monkeypatch.setattr(settings, "stripe_cancel_url", "https://app.example/no")

    def handler(request):
        if request.url.path.endswith("/checkout/sessions"):
            return httpx.Response(200, json={
                "id": f"cs_test_{uuid.uuid4().hex[:12]}",
                "url": "https://checkout.stripe.com/c/pay/x"})
        if "/checkout/sessions/" in request.url.path:
            return httpx.Response(200, json={"payment_intent": "pi_test_1"})
        if request.url.path.endswith("/refunds"):
            form = parse_qs(request.content.decode())
            return httpx.Response(200, json={
                "id": "re_test_1", "amount": int(form["amount"][0]),
                "status": "succeeded"})
        return httpx.Response(404, json={})

    transport = httpx.MockTransport(handler)
    monkeypatch.setattr(
        payments_router, "get_payment_provider",
        lambda name, s=None: StripeProvider(s or settings,
                                            transport=transport))


def test_stripe_checkout_webhook_settles_enrollment_once(client, monkeypatch):
    _mock_stripe(monkeypatch)
    token = _student(client)
    course = _course(client)
    r = client.post("/api/v1/payments/checkout/session", headers=auth(token),
                    json={"provider": "stripe",
                          "course_service_id": course["id"]})
    assert r.status_code == 201, r.text
    txn = r.json()
    assert txn["status"] == "PENDING" and txn["mode"] == "test"
    assert txn["checkout_url"].startswith("https://checkout.stripe.com/")
    amount = txn["amount_pkr"]
    assert amount > 0
    # Bad signature is refused and settles nothing.
    event = {"type": "checkout.session.completed",
             "data": {"object": {"id": txn["provider_reference"],
                                 "payment_status": "paid",
                                 "amount_total": amount * 100,
                                 "currency": "pkr",
                                 "metadata": {"transaction_id": txn["id"]}}}}
    payload = json.dumps(event).encode()
    bad = client.post("/api/v1/payments/webhook/stripe", content=payload,
                      headers={"stripe-signature": "t=1,v1=deadbeef",
                               "content-type": "application/json"})
    assert bad.status_code == 400
    # Amount mismatch is refused too.
    wrong = json.loads(payload)
    wrong["data"]["object"]["amount_total"] = 100
    wrong_payload = json.dumps(wrong).encode()
    mismatch = client.post(
        "/api/v1/payments/webhook/stripe", content=wrong_payload,
        headers={"stripe-signature": _stripe_signature(wrong_payload),
                 "content-type": "application/json"})
    assert mismatch.status_code == 400
    # Good webhook settles; replay is a duplicate, not a double settle.
    ok = client.post("/api/v1/payments/webhook/stripe", content=payload,
                     headers={"stripe-signature": _stripe_signature(payload),
                              "content-type": "application/json"})
    assert ok.status_code == 200 and ok.json()["status"] == "SUCCEEDED"
    replay = client.post("/api/v1/payments/webhook/stripe", content=payload,
                         headers={"stripe-signature": _stripe_signature(payload),
                                  "content-type": "application/json"})
    assert replay.json()["duplicate"] is True
    mine = client.get("/api/v1/payments/mine", headers=auth(token)).json()
    settled = next(t for t in mine["items"] if t["id"] == txn["id"])
    assert settled["status"] == "SUCCEEDED" and settled["is_sandbox"] is True
    # Provider refund (mocked Stripe) partially then fully.
    r1 = client.post("/api/v1/payments/refund", headers=auth(token),
                     json={"transaction_id": txn["id"], "amount_pkr": 100})
    assert r1.status_code == 200 and r1.json()["status"] == "PARTIALLY_REFUNDED"
    r2 = client.post("/api/v1/payments/refund", headers=auth(token),
                     json={"transaction_id": txn["id"]})
    assert r2.json()["status"] == "REFUNDED"
    assert r2.json()["refunded_pkr"] == amount


def test_wallet_checkout_and_signed_callbacks(client, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "easypaisa_merchant_id", "m1")
    monkeypatch.setattr(settings, "easypaisa_store_id", "store1")
    monkeypatch.setattr(settings, "easypaisa_api_key", "hashkey")
    monkeypatch.setattr(settings, "easypaisa_api_base_url",
                        "https://sandbox.example/easypaisa")
    monkeypatch.setattr(settings, "easypaisa_return_url",
                        "https://app.example/return")
    monkeypatch.setattr(settings, "jazzcash_merchant_id", "MC1")
    monkeypatch.setattr(settings, "jazzcash_password", "pw")
    monkeypatch.setattr(settings, "jazzcash_integrity_salt", "salt123")
    monkeypatch.setattr(settings, "jazzcash_api_base_url",
                        "https://sandbox.example/jazzcash")
    monkeypatch.setattr(settings, "jazzcash_return_url",
                        "https://app.example/return")
    course = _course(client)

    token = _student(client)
    r = client.post("/api/v1/payments/checkout/session", headers=auth(token),
                    json={"provider": "easypaisa",
                          "course_service_id": course["id"]})
    assert r.status_code == 201, r.text
    txn = r.json()
    assert txn["form_fields"]["signature"]
    callback = {"orderId": txn["id"], "responseCode": "0000",
                "transactionAmount": f"{txn['amount_pkr']:.2f}"}
    from app.modules.payments.providers import canonical_fields, hmac_hex
    callback["signature"] = hmac_hex(
        "hashkey", canonical_fields(
            {k.lower(): v for k, v in callback.items()}, {"signature"}))
    bad = client.post("/api/v1/payments/webhook/easypaisa",
                      json={**callback, "signature": "deadbeef"})
    assert bad.status_code == 400
    ok = client.post("/api/v1/payments/webhook/easypaisa", json=callback)
    assert ok.status_code == 200 and ok.json()["status"] == "SUCCEEDED"

    token2 = _student(client)
    r = client.post("/api/v1/payments/checkout/session", headers=auth(token2),
                    json={"provider": "jazzcash",
                          "course_service_id": course["id"]})
    assert r.status_code == 201, r.text
    txn2 = r.json()
    jc = {"pp_ResponseCode": "000",
          "pp_Amount": str(txn2["amount_pkr"] * 100),
          "ppmpf_1": txn2["id"], "pp_TxnRefNo": "ref1"}
    jc["pp_SecureHash"] = JazzCashProvider(settings)._secure_hash(jc)
    ok2 = client.post("/api/v1/payments/webhook/jazzcash", data=jc)
    assert ok2.status_code == 200 and ok2.json()["status"] == "SUCCEEDED"


def test_checkout_session_unconfigured_provider_503(client, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "stripe_secret_key", "")
    token = _student(client)
    course = _course(client)
    r = client.post("/api/v1/payments/checkout/session", headers=auth(token),
                    json={"provider": "stripe",
                          "course_service_id": course["id"]})
    assert r.status_code == 503
    assert "not configured" in r.json()["detail"]


def test_earnings_mine_teacher_ledger_and_student_forbidden(client):
    teacher = login(client, "demo.teacher1@skillbridge.example", "DemoPass123")
    r = client.get("/api/v1/payments/earnings/mine",
                   headers=auth(teacher["access_token"]))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["currency"] == "PKR"
    assert body["net_pkr"] == body["gross_pkr"] - body["refunded_pkr"]
    assert isinstance(body["by_provider"], list)
    token = _student(client)
    assert client.get("/api/v1/payments/earnings/mine",
                      headers=auth(token)).status_code == 403
