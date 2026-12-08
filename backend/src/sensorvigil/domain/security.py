"""API key generation and verification.

Keys are 256-bit random tokens, so a fast hash (SHA-256) is enough: there
is nothing to brute-force the way there is with a human password. Only the
hash is stored, and comparison runs in constant time.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets

KEY_BYTES = 32


def generate_api_key() -> str:
    return secrets.token_urlsafe(KEY_BYTES)


def hash_api_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def verify_api_key(key: str, expected_hash: str) -> bool:
    return hmac.compare_digest(hash_api_key(key), expected_hash)
