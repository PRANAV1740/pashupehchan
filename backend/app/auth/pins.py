"""PIN hashing and phone-number normalisation.

PINs are 4-6 digits, hashed with PBKDF2-HMAC-SHA256 and a per-user random salt
(stdlib only, no native dependency). Verification is constant-time.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets

ITERATIONS = 310_000
_ALGO = "pbkdf2_sha256"

# Trivial PINs refused at registration.
WEAK_PINS = {"0000", "1111", "1234", "12345", "123456", "4321", "000000", "111111", "2222", "9999", "1212"}
_PIN_RE = re.compile(r"^\d{4,6}$")
# Indian mobile numbers: 10 digits starting 6-9 (optionally prefixed +91 / 91 / 0).
_PHONE_RE = re.compile(r"^(?:\+?91|0)?([6-9]\d{9})$")


class PinPolicyError(ValueError):
    pass


def normalise_phone(raw: str) -> str | None:
    digits = re.sub(r"[\s\-()]", "", raw or "")
    m = _PHONE_RE.match(digits)
    return f"+91{m.group(1)}" if m else None


def check_pin_policy(pin: str) -> None:
    if not _PIN_RE.match(pin or ""):
        raise PinPolicyError("pin_format")
    if pin in WEAK_PINS or len(set(pin)) == 1:
        raise PinPolicyError("pin_too_weak")


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def hash_pin(pin: str, *, iterations: int = ITERATIONS) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", pin.encode(), salt, iterations)
    return f"{_ALGO}${iterations}${_b64(salt)}${_b64(dk)}"


def verify_pin(pin: str, stored: str | None) -> bool:
    if not stored:
        # Burn comparable time so unknown/PIN-less accounts aren't distinguishable by timing.
        hashlib.pbkdf2_hmac("sha256", (pin or "").encode(), b"\0" * 16, ITERATIONS)
        return False
    try:
        algo, iters, salt, expected = stored.split("$")
        if algo != _ALGO:
            return False
        dk = hashlib.pbkdf2_hmac("sha256", (pin or "").encode(), _unb64(salt), int(iters))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(_b64(dk), expected)
