"""Stripe integration using the official Python SDK.

The SDK client can be injected directly (`stripe_client=`) or built on top of
an injected httpx transport (`transport=`) so the full signing/serialization
path is exercised in tests without any network access or real keys.
"""
from __future__ import annotations

import time
from typing import Any, Mapping

import httpx
import stripe

from app.modules.payments.providers import (CheckoutResult, PaymentProvider,
                                            PaymentProviderError,
                                            RefundResult, minor_to_pkr,
                                            pkr_to_minor)

STRIPE_API_BASE = "https://api.stripe.com/v1"
STRIPE_VERSION = "2024-06-20"
WEBHOOK_TOLERANCE_SECONDS = 300


class _TransportHTTPClient(stripe.HTTPClient):
    """Bridges the Stripe SDK's synchronous HTTPClient to an httpx transport.

    Only used when a transport is injected (tests / custom egress proxies).
    The production default remains the SDK's own client.
    """

    name = "skillbridge-httpx"

    def __init__(self, transport: httpx.BaseTransport, timeout: float = 30.0):
        super().__init__()
        self._http = httpx.Client(transport=transport, timeout=timeout)

    def request(self, method: str, url: str, headers: Mapping[str, str],
                post_data: Any = None, *, _usage=None):
        try:
            resp = self._http.request(method, url, headers=dict(headers),
                                      content=post_data)
        except httpx.HTTPError as exc:
            raise stripe.APIConnectionError(
                f"Stripe transport error: {type(exc).__name__}",
                should_retry=False) from exc
        return resp.content, resp.status_code, resp.headers

    def request_stream(self, method: str, url: str,
                       headers: Mapping[str, str], post_data: Any = None,
                       *, _usage=None):
        try:
            request = self._http.build_request(method, url,
                                               headers=dict(headers),
                                               content=post_data)
            resp = self._http.send(request, stream=True)
        except httpx.HTTPError as exc:
            raise stripe.APIConnectionError(
                f"Stripe transport error: {type(exc).__name__}",
                should_retry=False) from exc
        return resp.iter_bytes(), resp.status_code, resp.headers

    def close(self):
        self._http.close()


def verify_stripe_signature(payload: bytes, signature_header: str,
                            secret: str,
                            tolerance: int = WEBHOOK_TOLERANCE_SECONDS) -> bool:
    """Use Stripe's SDK to validate signature and timestamp tolerance."""
    if not secret or not signature_header:
        return False
    try:
        stripe.Webhook.construct_event(payload, signature_header, secret,
                                       tolerance=tolerance)
        return True
    except (stripe.SignatureVerificationError, ValueError, TypeError):
        return False


class StripeProvider(PaymentProvider):
    name = "stripe"

    def __init__(self, settings=None, transport=None, stripe_client=None):
        super().__init__(settings, transport)
        self._stripe_client = stripe_client

    @property
    def client(self):
        if self._stripe_client is None:
            http_client = (_TransportHTTPClient(self.transport)
                           if self.transport is not None else None)
            self._stripe_client = stripe.StripeClient(
                self.settings.stripe_secret_key,
                stripe_version=STRIPE_VERSION,
                max_network_retries=2,
                http_client=http_client)
        return self._stripe_client

    @property
    def configured(self) -> bool:
        return bool(self.settings.stripe_secret_key.strip())

    def _request(self, method: str, path: str, data: dict | None = None,
                 idempotency_key: str | None = None):
        options = ({"idempotency_key": idempotency_key}
                   if idempotency_key else None)
        try:
            if method == "POST" and path == "/checkout/sessions":
                return self.client.v1.checkout.sessions.create(data, options=options)
            if method == "GET" and path.startswith("/checkout/sessions/"):
                return self.client.v1.checkout.sessions.retrieve(
                    path.rsplit("/", 1)[-1])
            if method == "POST" and path == "/payment_intents":
                return self.client.v1.payment_intents.create(data, options=options)
            if method == "POST" and path == "/refunds":
                return self.client.v1.refunds.create(data, options=options)
            raise PaymentProviderError("Unsupported Stripe operation")
        except stripe.StripeError as exc:
            raise PaymentProviderError(
                f"Stripe request failed: {type(exc).__name__}") from exc

    def create_checkout(self, *, transaction_id, amount_pkr, description,
                        customer_email=None, success_url=None,
                        cancel_url=None, idempotency_key=None):
        self._require_configured()
        s = self.settings
        success = success_url or s.stripe_success_url
        cancel = cancel_url or s.stripe_cancel_url
        if not success or not cancel:
            raise PaymentProviderError(
                "Stripe checkout needs success/cancel URLs "
                "(STRIPE_SUCCESS_URL / STRIPE_CANCEL_URL or request fields)")
        data = {
            "mode": "payment",
            "success_url": success,
            "cancel_url": cancel,
            "client_reference_id": transaction_id,
            "metadata": {"transaction_id": transaction_id},
            "payment_intent_data": {
                "metadata": {"transaction_id": transaction_id}},
            "line_items": [{
                "quantity": 1,
                "price_data": {
                    "currency": s.stripe_currency.lower(),
                    "unit_amount": pkr_to_minor(amount_pkr),
                    "product_data": {"name": description[:250]},
                },
            }],
        }
        if customer_email:
            data["customer_email"] = customer_email
        session = self._request(
            "POST", "/checkout/sessions", data,
            idempotency_key=idempotency_key or f"checkout:{transaction_id}")
        if not getattr(session, "id", None) or not getattr(session, "url", None):
            raise PaymentProviderError("Stripe checkout session had no URL")
        return CheckoutResult(provider=self.name,
                              provider_reference=session.id,
                              checkout_url=session.url, mode=self.mode)

    def create_payment_intent(self, *, transaction_id, amount_pkr,
                              idempotency_key=None) -> dict:
        """Optional direct PaymentIntent (e.g. for a future Elements UI)."""
        return self._request("POST", "/payment_intents", {
            "amount": pkr_to_minor(amount_pkr),
            "currency": self.settings.stripe_currency.lower(),
            "metadata": {"transaction_id": transaction_id},
            "automatic_payment_methods": {"enabled": True},
        }, idempotency_key=idempotency_key or f"pi:{transaction_id}")

    def retrieve_checkout_session(self, session_id: str) -> dict:
        session = self._request("GET", f"/checkout/sessions/{session_id}")
        return {"id": getattr(session, "id", None) or session_id,
                "payment_intent": getattr(session, "payment_intent", None)}

    def refund(self, *, provider_reference, amount_pkr, idempotency_key=None):
        payment_intent = provider_reference
        if provider_reference.startswith("cs_"):
            session = self.retrieve_checkout_session(provider_reference)
            payment_intent = session.get("payment_intent")
            if not payment_intent:
                raise PaymentProviderError(
                    "Stripe session has no PaymentIntent to refund yet")
        body = self._request("POST", "/refunds", {
            "payment_intent": payment_intent,
            "amount": str(pkr_to_minor(amount_pkr)),
        }, idempotency_key=idempotency_key
            or f"refund:{provider_reference}:{amount_pkr}")
        return RefundResult(provider=self.name,
                    provider_reference=getattr(body, "id", provider_reference),
                    amount_pkr=minor_to_pkr(getattr(body, "amount", 0))
                            or amount_pkr,
                    status=getattr(body, "status", "pending"))
