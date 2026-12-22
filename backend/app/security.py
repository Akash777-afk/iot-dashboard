"""Password hashing, login tokens (JWT) and login-attempt throttling."""

import logging
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from .config import settings

log = logging.getLogger(__name__)

ALGORITHM = "HS256"
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_BYTES = 72  # bcrypt only looks at the first 72 bytes; reject longer instead of truncating

if settings.jwt_secret:
    if len(settings.jwt_secret) < 32:
        raise RuntimeError("JWT_SECRET in backend/.env must be at least 32 characters long.")
    _SECRET = settings.jwt_secret
else:
    _SECRET = secrets.token_urlsafe(48)
    log.warning(
        "JWT_SECRET is not set in backend/.env — using a temporary key. "
        "Everyone will be logged out whenever the server restarts."
    )


# ---- Passwords ---------------------------------------------------------------------------


def password_problem(password: str) -> str | None:
    """Why a new password is unacceptable, or None if it's fine."""
    if len(password) < MIN_PASSWORD_LENGTH:
        return f"Password must be at least {MIN_PASSWORD_LENGTH} characters."
    if len(password.encode()) > MAX_PASSWORD_BYTES:
        return f"Password must be at most {MAX_PASSWORD_BYTES} bytes."
    return None


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    data = password.encode()
    if len(data) > MAX_PASSWORD_BYTES:
        return False
    return bcrypt.checkpw(data, password_hash.encode())


# Checked against when the user ID doesn't exist, so a wrong user ID takes as long as a wrong
# password and response times don't reveal which accounts exist.
DUMMY_HASH = hash_password(secrets.token_urlsafe(16))


# ---- Tokens ------------------------------------------------------------------------------


def create_access_token(user_id: int, username: str, role: str) -> tuple[str, datetime]:
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=settings.jwt_expire_minutes)
    payload = {"sub": str(user_id), "username": username, "role": role, "iat": now, "exp": expires_at}
    return jwt.encode(payload, _SECRET, algorithm=ALGORITHM), expires_at


def decode_access_token(token: str) -> dict:
    """Raises jwt.ExpiredSignatureError / jwt.InvalidTokenError on a bad token."""
    return jwt.decode(token, _SECRET, algorithms=[ALGORITHM], options={"require": ["sub", "exp"]})


# ---- Brute-force protection --------------------------------------------------------------


class LoginThrottle:
    """Locks a user ID for `window` seconds after `max_failures` wrong passwords within that window.

    In-memory, so it resets on restart and isn't shared between multiple server processes —
    enough for a single-server deployment.
    """

    def __init__(self, max_failures: int = 5, window: int = 300):
        self.max_failures = max_failures
        self.window = window
        self._failures: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def _recent(self, key: str, now: float) -> list[float]:
        recent = [t for t in self._failures.get(key, []) if now - t < self.window]
        if recent:
            self._failures[key] = recent
        else:
            self._failures.pop(key, None)
        return recent

    def retry_after(self, key: str) -> int | None:
        """Seconds until `key` may try again, or None if it isn't locked."""
        now = time.monotonic()
        with self._lock:
            recent = self._recent(key, now)
            if len(recent) < self.max_failures:
                return None
            return max(1, int(recent[-self.max_failures] + self.window - now) + 1)

    def record_failure(self, key: str) -> None:
        with self._lock:
            self._failures.setdefault(key, []).append(time.monotonic())

    def reset(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)


login_throttle = LoginThrottle()
