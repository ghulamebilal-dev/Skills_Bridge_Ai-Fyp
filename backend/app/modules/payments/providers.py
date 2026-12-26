"""Real payment-provider adapters (Blueprint v2 §11.3, user override of R-15).

Default is TEST mode. Live money moves only when PAYMENTS_LIVE_ENABLED=true
and the operator supplies their own live keys in .env (enforced in
app.core.config). No card data ever touches this platform: checkout is the
provider's hosted page and confirmation arrives by signed webhook/callback.
Amounts are calculated server-side in whole PKR; Stripe minor units are
PKR*100 (PKR is a two-decimal currency at Stripe).
"""
from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass, field

import httpx

from app.core.config import Settings, get_settings


class PaymentProviderError(Exception):
    """Provider call failed; message never contains keys or card data."""


class PaymentNotConfigured(PaymentProviderError):
    pass


@dataclass
class CheckoutResult:
    provider: str
    provider_reference: str          # Stripe session id / wallet order id
    checkout_url: str | None         # hosted page to redirect the student to
    mode: str                        # "test" | "live"
    form_fields: dict = field(default_factory=dict)  # wallet hosted-form POST


@dataclass
class RefundResult:
    provider: str
    provider_reference: str
    amount_pkr: int
    status: str


def pkr_to_minor(amount_pkr: int) -> int:
    if amount_pkr < 0:
        raise ValueError("amount_pkr must be >= 0")
    return amount_pkr * 100


def minor_to_pkr(amount_minor: int) -> int:
    # Whole-PKR ledger: reject/round sub-rupee remainders conservatively down
    # only for display of provider-reported refunds; exact amounts we send
    # are always whole rupees * 100.
    return int(amount_minor) // 100


def hmac_hex(secret: str, message: str) -> str:
    return hmac.new(secret.encode(), message.encode(),
                    hashlib.sha256).hexdigest()


def canonical_fields(fields: dict, exclude: set[str]) -> str:
    """Deterministic k=v&... string over sorted non-empty fields."""
    return "&".join(f"{k}={fields[k]}" for k in sorted(fields)
                    if k not in exclude and fields[k] not in (None, ""))


class PaymentProvider:
    name = "base"

    def __init__(self, settings: Settings | None = None,
                 transport: httpx.BaseTransport | None = None):
        self.settings = settings or get_settings()
        self.transport = transport  # injectable for tests (MockTransport)

    @property
    def mode(self) -> str:
        return self.settings.payments_mode

    @property
    def configured(self) -> bool:
        raise NotImplementedError

    def create_checkout(self, *, transaction_id: str, amount_pkr: int,
                        description: str, customer_email: str | None = None,
                        success_url: str | None = None,
                        cancel_url: str | None = None,
                        idempotency_key: str | None = None) -> CheckoutResult:
        raise NotImplementedError

    def refund(self, *, provider_reference: str, amount_pkr: int,
               idempotency_key: str | None = None) -> RefundResult:
        raise NotImplementedError

    def _require_configured(self) -> None:
        if not self.configured:
            raise PaymentNotConfigured(
                f"{self.name} is not configured: set its merchant keys in "
                ".env (test keys by default; live only with "
                "PAYMENTS_LIVE_ENABLED=true and your own live keys)")


def get_payment_provider(name: str, settings: Settings | None = None,
                         transport: httpx.BaseTransport | None = None
                         ) -> PaymentProvider:
    from app.modules.payments.stripe_provider import StripeProvider
    from app.modules.payments.wallets import EasypaisaProvider, JazzCashProvider
    registry = {"stripe": StripeProvider, "easypaisa": EasypaisaProvider,
                "jazzcash": JazzCashProvider}
    key = (name or "").strip().lower()
    if key not in registry:
        raise PaymentNotConfigured(
            f"Unknown payment provider {name!r}; use stripe, easypaisa or "
            "jazzcash (sandbox uses /payments/checkout)")
    return registry[key](settings, transport=transport)
