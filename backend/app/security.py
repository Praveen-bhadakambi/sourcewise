"""Password hashing (scrypt, from Python's standard library) and JWT access tokens (PyJWT)."""
import base64
import hashlib
import hmac
import os
from datetime import datetime, timedelta, timezone

import jwt

from app.config import settings

# ---------- passwords ----------

_N, _R, _P = 2**14, 8, 1   # scrypt cost settings (about 16 MB of memory per hash)


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii")


def hash_password(password: str) -> str:
    """Return 'scrypt$N$r$p$salt$hash'. Every password gets its own random salt."""
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=_N, r=_R, p=_P, dklen=32)
    return f"scrypt${_N}${_R}${_P}${_b64(salt)}${_b64(digest)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt_b64, digest_b64 = stored.split("$")
        if scheme != "scrypt":
            return False
        expected = base64.urlsafe_b64decode(digest_b64)
        computed = hashlib.scrypt(
            password.encode("utf-8"),
            salt=base64.urlsafe_b64decode(salt_b64),
            n=int(n), r=int(r), p=int(p), dklen=len(expected),
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(computed, expected)


_dummy_hash: str | None = None


def dummy_verify(password: str) -> None:
    """Spend the same time as a real check, so 'unknown email' and 'wrong password'
    take about equally long and cannot be told apart by timing."""
    global _dummy_hash
    if _dummy_hash is None:
        _dummy_hash = hash_password("not-a-real-password")
    verify_password(password, _dummy_hash)


# ---------- tokens ----------

class InvalidToken(Exception):
    """The token is missing, malformed, tampered with, or expired."""


def check_jwt_secret() -> str:
    secret = settings.jwt_secret
    if len(secret) < 32:
        raise RuntimeError(
            "JWT_SECRET is missing or too short. Generate one with:\n"
            "  python -c \"import secrets; print(secrets.token_urlsafe(48))\"\n"
            "then add JWT_SECRET=<the value> to backend/.env and restart."
        )
    return secret


def create_access_token(user_id, minutes: int | None = None) -> str:
    secret = check_jwt_secret()
    now = datetime.now(timezone.utc)
    lifetime = settings.access_token_minutes if minutes is None else minutes
    payload = {"sub": str(user_id), "iat": now, "exp": now + timedelta(minutes=lifetime)}
    return jwt.encode(payload, secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> str:
    """Return the user id inside a valid token, or raise InvalidToken."""
    secret = check_jwt_secret()
    try:
        payload = jwt.decode(
            token, secret, algorithms=[settings.jwt_algorithm],   # never trust the token's own 'alg'
            options={"require": ["exp", "sub"]},
        )
    except jwt.PyJWTError as exc:
        raise InvalidToken(str(exc)) from exc
    return str(payload["sub"])
