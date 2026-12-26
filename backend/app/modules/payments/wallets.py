"""Easypaisa / JazzCash hosted-checkout adapters.

NOT LIVE-TESTED: no merchant account was available. The structure follows
each provider's documented merchant pattern (hosted form POST with an
HMAC-SHA256 secure hash over the sorted fields; signed server callback),
but the exact field set / hash recipe / refund endpoint MUST be confirmed
against the merchant onboarding pack issued with the operator's own
merchant account before PAYMENTS_LIVE_ENABLED is turned on for a wallet.
Test/sandbox merchant credentials go in .env by default; nothing here
embeds keys or moves money without those credentials.
"""
from __future__ import annotations

import hashlib
import hmac
from datetime import datetime, timedelta, timezone

import httpx

from app.modules.payments.providers import (CheckoutResult, PaymentProvider,
                                            PaymentProviderError,
                                            RefundResult, canonical_fields,
                                            hmac_hex)

SIGNATURE_FIELDS = {"signature", "securehash", "pp_securehash", "hash"}


def verify_callback_signature(fields: dict, secret: str) -> bool:
    """HMAC-SHA256 hex over canonical sorted fields (signature excluded)."""
    if not secret:
        return False
    provided = ""
    for key, value in fields.items():
        if key.lower() in SIGNATURE_FIELDS:
            provided = str(value)
    if not provided:
        return False
    lowered = {k.lower(): v for k, v in fields.items()}
    expected = hmac_hex(secret, canonical_fields(
        lowered, SIGNATURE_FIELDS))
    return hmac.compare_digest(expected.lower(), provided.lower())


class _WalletProvider(PaymentProvider):
    success_codes: tuple[str, ...] = ()
    not_live_tested = True

    def _refund_via_api(self, payload: dict, secret: str,
                        amount_pkr: int, reference: str) -> RefundResult:
        # Not-live-tested merchant refund call; confirm path/payload with
        # the provider's onboarding docs before enabling live mode.
        self._require_configured()
        payload = dict(payload)
        payload["signature"] = hmac_hex(
            secret, canonical_fields({k.lower(): v for k, v in payload.items()},
                                     SIGNATURE_FIELDS))
        base = self._base_url().rstrip("/")
        try:
            with httpx.Client(timeout=30.0, transport=self.transport) as c:
                resp = c.post(f"{base}/refund", json=payload)
                resp.raise_for_status()
                body = resp.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise PaymentProviderError(
                f"{self.name} refund failed: {type(exc).__name__} "
                "(adapter not live-tested; verify merchant API docs)"
            ) from exc
        return RefundResult(provider=self.name,
                            provider_reference=str(
                                body.get("refundId") or body.get("pp_RetreivalReferenceNo")
                                or reference),
                            amount_pkr=amount_pkr,
                            status=str(body.get("status")
                                       or body.get("pp_ResponseCode")
                                       or "pending"))

    def _base_url(self) -> str:
        raise NotImplementedError


class EasypaisaProvider(_WalletProvider):
    name = "easypaisa"
    success_codes = ("0000", "0", "SUCCESS", "PAID")

    @property
    def configured(self) -> bool:
        s = self.settings
        return bool(s.easypaisa_merchant_id.strip()
                    and s.easypaisa_api_key.strip()
                    and s.easypaisa_api_base_url.strip())

    def _base_url(self) -> str:
        return self.settings.easypaisa_api_base_url

    def create_checkout(self, *, transaction_id, amount_pkr, description,
                        customer_email=None, success_url=None,
                        cancel_url=None, idempotency_key=None):
        self._require_configured()
        s = self.settings
        fields = {
            "storeId": s.easypaisa_store_id or s.easypaisa_merchant_id,
            "orderId": transaction_id,
            "transactionAmount": f"{amount_pkr:.2f}",
            "transactionType": "MA",
            "postBackURL": success_url or s.easypaisa_return_url,
            "expiryDate": (datetime.now(timezone.utc)
                           + timedelta(hours=1)).strftime("%Y%m%d %H%M%S"),
            "merchantPaymentMethod": "",
            "emailAddr": customer_email or "",
            "mobileNum": "",
            "paymentMethod": "InitialRequest",
            "description": description[:120],
        }
        fields = {k: v for k, v in fields.items() if v != ""}
        fields["signature"] = hmac_hex(s.easypaisa_api_key, canonical_fields(
            {k.lower(): v for k, v in fields.items()}, SIGNATURE_FIELDS))
        return CheckoutResult(provider=self.name,
                              provider_reference=transaction_id,
                              checkout_url=s.easypaisa_api_base_url,
                              mode=self.mode, form_fields=fields)

    def refund(self, *, provider_reference, amount_pkr, idempotency_key=None):
        return self._refund_via_api(
            {"storeId": self.settings.easypaisa_store_id
             or self.settings.easypaisa_merchant_id,
             "orderId": provider_reference,
             "transactionAmount": f"{amount_pkr:.2f}",
             "idempotencyKey": idempotency_key or provider_reference},
            self.settings.easypaisa_api_key, amount_pkr, provider_reference)

    def callback_outcome(self, fields: dict) -> tuple[bool, str | None, int | None]:
        code = str(fields.get("responseCode") or fields.get("status")
                   or fields.get("statusCode") or "")
        amount = fields.get("transactionAmount") or fields.get("amount")
        return (code.upper() in self.success_codes,
                fields.get("orderId") or fields.get("transactionId"),
                int(float(amount)) if amount not in (None, "") else None)


class JazzCashProvider(_WalletProvider):
    name = "jazzcash"
    success_codes = ("000", "SUCCESS", "PAID")

    @property
    def configured(self) -> bool:
        s = self.settings
        return bool(s.jazzcash_merchant_id.strip()
                    and s.jazzcash_integrity_salt.strip()
                    and s.jazzcash_api_base_url.strip())

    def _base_url(self) -> str:
        return self.settings.jazzcash_api_base_url

    def _secure_hash(self, fields: dict) -> str:
        # JazzCash pattern: HMAC-SHA256 keyed by the integrity salt over
        # "salt&value&value..." with values in alphabetical field order.
        salt = self.settings.jazzcash_integrity_salt
        values = [str(fields[k]) for k in sorted(fields)
                  if k != "pp_SecureHash" and fields[k] not in (None, "")]
        return hmac.new(salt.encode(), "&".join([salt, *values]).encode(),
                        hashlib.sha256).hexdigest().upper()

    def create_checkout(self, *, transaction_id, amount_pkr, description,
                        customer_email=None, success_url=None,
                        cancel_url=None, idempotency_key=None):
        self._require_configured()
        s = self.settings
        now = datetime.now(timezone.utc)
        fields = {
            "pp_Version": "1.1",
            "pp_TxnType": "MWALLET",
            "pp_Language": "EN",
            "pp_MerchantID": s.jazzcash_merchant_id,
            "pp_Password": s.jazzcash_password,
            "pp_TxnRefNo": transaction_id.replace("-", "")[:20],
            "pp_Amount": str(amount_pkr * 100),  # paisa
            "pp_TxnCurrency": "PKR",
            "pp_TxnDateTime": now.strftime("%Y%m%d%H%M%S"),
            "pp_BillReference": transaction_id,
            "pp_Description": description[:120],
            "pp_TxnExpiryDateTime": (now + timedelta(hours=1)
                                     ).strftime("%Y%m%d%H%M%S"),
            "pp_ReturnURL": success_url or s.jazzcash_return_url,
            "ppmpf_1": transaction_id,
        }
        fields["pp_SecureHash"] = self._secure_hash(fields)
        return CheckoutResult(provider=self.name,
                              provider_reference=transaction_id,
                              checkout_url=s.jazzcash_api_base_url,
                              mode=self.mode, form_fields=fields)

    def refund(self, *, provider_reference, amount_pkr, idempotency_key=None):
        return self._refund_via_api(
            {"pp_MerchantID": self.settings.jazzcash_merchant_id,
             "pp_TxnRefNo": provider_reference.replace("-", "")[:20],
             "pp_Amount": str(amount_pkr * 100),
             "pp_BillReference": provider_reference},
            self.settings.jazzcash_integrity_salt, amount_pkr,
            provider_reference)

    def verify_callback(self, fields: dict) -> bool:
        provided = str(fields.get("pp_SecureHash") or "")
        return bool(provided) and hmac.compare_digest(
            self._secure_hash(fields), provided.upper())

    def callback_outcome(self, fields: dict) -> tuple[bool, str | None, int | None]:
        code = str(fields.get("pp_ResponseCode") or fields.get("status") or "")
        amount = fields.get("pp_Amount") or fields.get("amount")
        txn_id = fields.get("ppmpf_1") or fields.get("pp_BillReference")
        return (code.upper() in self.success_codes, txn_id,
                int(amount) // 100 if amount not in (None, "") else None)
