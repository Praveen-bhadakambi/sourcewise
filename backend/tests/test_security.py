"""Password hashing and token tests. These need no database."""
from datetime import datetime, timedelta, timezone

import jwt
import pytest

from app import security
from app.config import settings


# ----- passwords -----

def test_correct_password_verifies():
    stored = security.hash_password("correct horse battery")
    assert security.verify_password("correct horse battery", stored)


def test_wrong_password_is_rejected():
    stored = security.hash_password("correct horse battery")
    assert not security.verify_password("wrong password", stored)


def test_same_password_gets_different_hashes():
    assert security.hash_password("same-password") != security.hash_password("same-password")


def test_hash_does_not_contain_the_password():
    assert "my-secret-pass" not in security.hash_password("my-secret-pass")


def test_unicode_password_works():
    stored = security.hash_password("pässwörd-密码")
    assert security.verify_password("pässwörd-密码", stored)


@pytest.mark.parametrize("garbage", ["", "plaintext", "scrypt$1$2", "bcrypt$a$b$c$d$e", "scrypt$x$y$z$!!$!!"])
def test_malformed_stored_hash_is_rejected_not_crashing(garbage):
    assert security.verify_password("anything", garbage) is False


# ----- tokens -----

def test_token_round_trip():
    token = security.create_access_token("user-123")
    assert security.decode_access_token(token) == "user-123"


def test_expired_token_is_rejected():
    token = security.create_access_token("user-123", minutes=-1)
    with pytest.raises(security.InvalidToken):
        security.decode_access_token(token)


def test_tampered_token_is_rejected():
    token = security.create_access_token("user-123")
    header, payload, signature = token.split(".")
    flipped = ("A" if signature[0] != "A" else "B") + signature[1:]
    with pytest.raises(security.InvalidToken):
        security.decode_access_token(f"{header}.{payload}.{flipped}")


def test_token_signed_with_another_secret_is_rejected():
    forged = jwt.encode(
        {"sub": "user-123", "exp": datetime.now(timezone.utc) + timedelta(minutes=5)},
        "a-completely-different-secret-key-of-32+chars", algorithm="HS256",
    )
    with pytest.raises(security.InvalidToken):
        security.decode_access_token(forged)


def test_unsigned_token_with_alg_none_is_rejected():
    unsigned = jwt.encode(
        {"sub": "user-123", "exp": datetime.now(timezone.utc) + timedelta(minutes=5)},
        key=None, algorithm="none",
    )
    with pytest.raises(security.InvalidToken):
        security.decode_access_token(unsigned)


def test_token_without_expiry_is_rejected():
    no_exp = jwt.encode({"sub": "user-123"}, settings.jwt_secret, algorithm="HS256")
    with pytest.raises(security.InvalidToken):
        security.decode_access_token(no_exp)


def test_garbage_token_is_rejected():
    with pytest.raises(security.InvalidToken):
        security.decode_access_token("not.a.token")


def test_short_or_missing_secret_is_refused(monkeypatch):
    monkeypatch.setattr(settings, "jwt_secret", "short")
    with pytest.raises(RuntimeError):
        security.create_access_token("user-123")
    monkeypatch.setattr(settings, "jwt_secret", "")
    with pytest.raises(RuntimeError):
        security.check_jwt_secret()
