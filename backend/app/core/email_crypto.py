"""Email payload protection and log-safe error handling.

Queued transactional emails need their template context (verification/reset
links, OTP codes, names, receipt details) until a background worker renders
and sends them. That payload is encrypted at rest with an authenticated,
stdlib-only construction (HKDF-style key separation + HMAC-SHA256 CTR-mode
keystream + encrypt-then-MAC). No tokens, OTP codes, URLs or message bodies
are ever written to logs or returned by admin APIs in plaintext.

The master key is EMAIL_PAYLOAD_KEY when set (recommended, >= 32 chars),
otherwise a domain-separated key derived from JWT_SECRET (production config
already enforces a strong non-placeholder JWT_SECRET).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re

from app.core.config import Settings, get_settings

_TOKEN_VERSION = b"v1"
_NONCE_BYTES = 16
_TAG_BYTES = 32

# Keys that must never be placed in an email template context. Tokens/OTP
# codes are carried inside encrypted URL/code values and are allowed.
_FORBIDDEN_KEY_PARTS = (
    "password", "passwd", "secret", "credential", "private_key",
    "api_key", "apikey", "smtp_", "jwt_", "password_hash", "token_hash",
)


class EmailPayloadError(ValueError):
    """Raised when an encrypted queue payload is missing, tampered or invalid."""


def validate_email_context(context: object) -> dict:
    """Ensure the context is a JSON object and contains no password/secret
    fields. Raises ValueError without echoing sensitive values."""
    if not isinstance(context, dict):
        raise ValueError("Email context must be a JSON object")

    def _walk(value: object) -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                lowered = str(key).strip().lower()
                if any(part in lowered for part in _FORBIDDEN_KEY_PARTS):
                    raise ValueError(
                        f"Email context must not contain sensitive field: {key}")
                _walk(child)
        elif isinstance(value, (list, tuple)):
            for child in value:
                _walk(child)
        elif value is not None and not isinstance(value, (str, int, float, bool)):
            raise ValueError("Email context values must be JSON primitives")

    _walk(context)
    try:
        json.dumps(context, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ValueError("Email context is not JSON serializable") from exc
    return context


def _master_key(settings: Settings) -> bytes:
    if settings.email_payload_key.strip():
        material = settings.email_payload_key.strip().encode("utf-8")
    else:
        material = settings.jwt_secret.encode("utf-8")
    if not material:
        raise EmailPayloadError("Email payload encryption key is not configured")
    return hmac.new(material, b"skillbridge.email.payload.master.v1",
                    hashlib.sha256).digest()


def _subkeys(master: bytes) -> tuple[bytes, bytes]:
    enc_key = hmac.new(master, b"skillbridge.email.payload.enc.v1",
                       hashlib.sha256).digest()
    mac_key = hmac.new(master, b"skillbridge.email.payload.mac.v1",
                       hashlib.sha256).digest()
    return enc_key, mac_key


def _keystream(enc_key: bytes, nonce: bytes, length: int) -> bytes:
    chunks = bytearray()
    counter = 0
    while len(chunks) < length:
        chunks.extend(hmac.new(enc_key, nonce + counter.to_bytes(8, "big"),
                               hashlib.sha256).digest())
        counter += 1
    return bytes(chunks[:length])


def _b64e(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii")


def _b64d(value: str) -> bytes:
    try:
        return base64.urlsafe_b64decode(value.encode("ascii"))
    except Exception as exc:  # malformed base64
        raise EmailPayloadError("Invalid encrypted payload") from exc


def encrypt_bytes(plaintext: bytes, settings: Settings | None = None) -> str:
    s = settings or get_settings()
    enc_key, mac_key = _subkeys(_master_key(s))
    nonce = os.urandom(_NONCE_BYTES)
    stream = _keystream(enc_key, nonce, len(plaintext))
    ciphertext = bytes(a ^ b for a, b in zip(plaintext, stream))
    tag = hmac.new(mac_key, _TOKEN_VERSION + nonce + ciphertext,
                   hashlib.sha256).digest()
    return ".".join((_TOKEN_VERSION.decode(), _b64e(nonce), _b64e(ciphertext),
                     _b64e(tag)))


def decrypt_bytes(token: str, settings: Settings | None = None) -> bytes:
    s = settings or get_settings()
    if not isinstance(token, str):
        raise EmailPayloadError("Invalid encrypted payload")
    parts = token.split(".")
    if len(parts) != 4 or parts[0] != _TOKEN_VERSION.decode():
        raise EmailPayloadError("Invalid encrypted payload")
    nonce, ciphertext, tag = _b64d(parts[1]), _b64d(parts[2]), _b64d(parts[3])
    if len(nonce) != _NONCE_BYTES or len(tag) != _TAG_BYTES:
        raise EmailPayloadError("Invalid encrypted payload")
    enc_key, mac_key = _subkeys(_master_key(s))
    expected = hmac.new(mac_key, _TOKEN_VERSION + nonce + ciphertext,
                        hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected):
        raise EmailPayloadError("Encrypted payload authentication failed")
    stream = _keystream(enc_key, nonce, len(ciphertext))
    return bytes(a ^ b for a, b in zip(ciphertext, stream))


def encrypt_context(context: dict, settings: Settings | None = None) -> str:
    validate_email_context(context)
    raw = json.dumps(context, sort_keys=True, separators=(",", ":"),
                     ensure_ascii=False, allow_nan=False).encode("utf-8")
    return encrypt_bytes(raw, settings)


def decrypt_context(token: str, settings: Settings | None = None) -> dict:
    raw = decrypt_bytes(token, settings)
    try:
        value = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise EmailPayloadError("Decrypted email payload is not valid JSON") from exc
    if not isinstance(value, dict):
        raise EmailPayloadError("Decrypted email payload must be a JSON object")
    return value


# ------------------------------------------------------------------ log safety

_URL_QUERY_RE = re.compile(r"(?i)\b(https?://[^\s<>\"']+)\?[^\s<>\"']+")
_KV_SECRET_RE = re.compile(
    r"(?i)\b(token|code|otp|password|passwd|secret|api[_-]?key|"
    r"authorization|signature)=([^\s&,;]+)")
_JWT_RE = re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b")
_LONG_OPAQUE_RE = re.compile(r"\b[A-Za-z0-9_-]{40,}\b")
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]+")


def sanitize_error(value: object, max_len: int = 300) -> str:
    """Make SMTP/webhook errors safe for delivery rows and logs: strip
    control characters, redact URLs with query strings, token/code/password
    key-value pairs, JWTs and long opaque tokens, then truncate."""
    text = "" if value is None else str(value)
    text = _CONTROL_RE.sub(" ", text)
    text = _URL_QUERY_RE.sub(r"\1?[redacted]", text)
    text = _JWT_RE.sub("[redacted-jwt]", text)
    text = _KV_SECRET_RE.sub(r"\1=[redacted]", text)
    text = _LONG_OPAQUE_RE.sub("[redacted]", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > max_len:
        text = text[: max(0, max_len - 3)] + "..."
    return text
