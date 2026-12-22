"""Passwords and sign-in tokens, using only the Python standard library.
Passwords are stored as salted scrypt hashes. Tokens are signed with HMAC-SHA256 and expire."""
import base64
import hashlib
import hmac
import json
import os
import secrets
import time

from app.config import settings

_DEV_SECRET = secrets.token_urlsafe(32)  # used only when SECRET_KEY is not set (development). Tokens reset on restart.
_SCRYPT = {"n": 2**14, "r": 8, "p": 1, "dklen": 32}


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, **_SCRYPT)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, salt_hex, digest_hex = stored.split("$")
        digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt_hex), **_SCRYPT)
    except ValueError:
        return False
    return hmac.compare_digest(digest.hex(), digest_hex)


def _secret() -> bytes:
    return (settings.secret_key or _DEV_SECRET).encode()


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _sign(body: str) -> str:
    return _b64(hmac.new(_secret(), body.encode(), hashlib.sha256).digest())


def create_token(user_id: str, ttl_hours: float | None = None, now: float | None = None) -> str:
    expires = (now or time.time()) + (ttl_hours or settings.token_hours) * 3600
    body = _b64(json.dumps({"sub": user_id, "exp": int(expires)}).encode())
    return f"{body}.{_sign(body)}"


def read_token(token: str, now: float | None = None) -> str | None:
    """Returns the user id if the token is genuine and not expired, otherwise None."""
    try:
        body, signature = token.split(".")
    except ValueError:
        return None
    if not hmac.compare_digest(_sign(body), signature):
        return None
    try:
        data = json.loads(_unb64(body))
    except (ValueError, json.JSONDecodeError):
        return None
    if data.get("exp", 0) < (now or time.time()):
        return None
    return data.get("sub")
