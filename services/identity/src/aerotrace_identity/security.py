"""Password and token hashing for the identity service."""

from __future__ import annotations

import hashlib
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    """Hash a plaintext password with Argon2id."""
    return _hasher.hash(password)


def verify_password(hashed: str, password: str) -> bool:
    """Constant-time password verification; never raises on a bad hash."""
    try:
        return _hasher.verify(hashed, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def generate_refresh_token() -> str:
    """Return a new opaque refresh token (URL-safe, high entropy)."""
    return secrets.token_urlsafe(48)


def hash_token(token: str) -> str:
    """Hash an opaque token for at-rest storage (SHA-256 hex)."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
