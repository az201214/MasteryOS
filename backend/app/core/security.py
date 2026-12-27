from datetime import datetime, timedelta, timezone
from typing import Optional
import hashlib
import json
import base64
import binascii
import hmac

from argon2 import PasswordHasher
from argon2.exceptions import (
    VerifyMismatchError,
    VerificationError,
    InvalidHashError,
)

from .config import settings

ALGORITHM = "HS256"
password_hasher = PasswordHasher()


def _legacy_password_hash(plain: str) -> str:
    """Verify passwords created by the previous SHA-256 implementation."""
    return hashlib.sha256(
        (plain + settings.SECRET_KEY).encode()
    ).hexdigest()


def verify_password(plain: str, hashed: str) -> bool:
    if not plain or not hashed:
        return False

    if hashed.startswith("$argon2"):
        try:
            return password_hasher.verify(hashed, plain)
        except (VerifyMismatchError, VerificationError, InvalidHashError):
            return False

    return hmac.compare_digest(
        _legacy_password_hash(plain),
        hashed,
    )


def get_password_hash(password: str) -> str:
    if not password:
        raise ValueError("Password must not be empty")
    return password_hasher.hash(password)


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    to_encode.update({"exp": int(expire.timestamp())})

    payload_str = json.dumps(to_encode, separators=(",", ":"))
    sig = hmac.new(
        settings.SECRET_KEY.encode(),
        payload_str.encode(),
        hashlib.sha256,
    ).hexdigest()

    token_bytes = base64.urlsafe_b64encode(
        f"{payload_str}::{sig}".encode()
    )
    return token_bytes.decode()


def decode_token(token: str) -> dict:
    try:
        raw = base64.urlsafe_b64decode(token.encode()).decode()
        payload_str, sig = raw.rsplit("::", 1)

        expected_sig = hmac.new(
            settings.SECRET_KEY.encode(),
            payload_str.encode(),
            hashlib.sha256,
        ).hexdigest()

        if not hmac.compare_digest(sig, expected_sig):
            return {}

        payload = json.loads(payload_str)
        if not isinstance(payload, dict):
            return {}

        expiry = payload.get("exp")
        if expiry is None or datetime.now(timezone.utc).timestamp() >= float(expiry):
            return {}

        return payload
    except (ValueError, TypeError, UnicodeDecodeError, json.JSONDecodeError, binascii.Error):
        return {}
