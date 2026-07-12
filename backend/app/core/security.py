from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt


def _urlsafe_b64encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("utf-8")


def _urlsafe_b64decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value.encode("utf-8"))


def _derive_scrypt(secret: str, salt: bytes) -> bytes:
    return hashlib.scrypt(secret.encode("utf-8"), salt=salt, n=2**14, r=8, p=1)


def hash_secret(secret: str) -> str:
    salt = secrets.token_bytes(16)
    derived = _derive_scrypt(secret, salt)
    return "scrypt$" + _urlsafe_b64encode(salt) + "$" + _urlsafe_b64encode(derived)


def verify_secret(secret: str, stored_hash: str) -> bool:
    try:
        algorithm, encoded_salt, encoded_hash = stored_hash.split("$", maxsplit=2)
    except ValueError:
        return False

    if algorithm != "scrypt":
        return False

    salt = _urlsafe_b64decode(encoded_salt)
    expected_hash = _urlsafe_b64decode(encoded_hash)
    candidate_hash = _derive_scrypt(secret, salt)
    return hmac.compare_digest(candidate_hash, expected_hash)


def generate_opaque_secret(length: int = 32) -> str:
    return secrets.token_urlsafe(length)


def create_access_token(
    *,
    secret_key: str,
    subject: str,
    organization_id: str,
    role: str,
    session_version: int,
    ttl_minutes: int,
    now: datetime | None = None,
) -> str:
    issued_at = now or datetime.now(UTC)
    expires_at = issued_at + timedelta(minutes=ttl_minutes)
    payload = {
        "sub": subject,
        "organization_id": organization_id,
        "role": role,
        "session_version": session_version,
        "type": "access",
        "iat": int(issued_at.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    return jwt.encode(payload, secret_key, algorithm="HS256")


def decode_access_token(token: str, secret_key: str) -> dict[str, Any]:
    payload = jwt.decode(token, secret_key, algorithms=["HS256"])
    if payload.get("type") != "access":
        raise jwt.InvalidTokenError("invalid token type")
    return payload


def generate_development_password(length: int = 20) -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789!@#$%^&*"
    return "".join(secrets.choice(alphabet) for _ in range(length))
