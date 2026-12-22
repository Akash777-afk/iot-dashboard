"""Tests run against a throwaway SQLite file loaded with the real CSV, so they need no PostgreSQL."""

import os
import sys
import tempfile
from pathlib import Path

import pytest

_tmp = Path(tempfile.mkdtemp()) / "test.db"
# Must be set before anything imports app.config / app.database.
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp.as_posix()}"
os.environ["JWT_SECRET"] = "test-secret-not-for-production-0123456789abcdef"

ADMIN = ("admin@test.io", "admin-pass-123")
VIEWER = ("viewer@test.io", "viewer-pass-123")
DISABLED = ("disabled@test.io", "disabled-pass-123")
LOCKME = ("lockme@test.io", "lockme-pass-123")


@pytest.fixture(scope="session")
def app():
    from scripts import init_db

    sys.argv = ["init_db"]
    assert init_db.main() == 0

    from app.database import SessionLocal
    from app.main import app as fastapi_app
    from app.models import User
    from app.security import hash_password

    with SessionLocal() as db:
        for (username, password), role, active in (
            (ADMIN, "admin", True),
            (VIEWER, "viewer", True),
            (DISABLED, "operator", False),
            (LOCKME, "operator", True),
        ):
            db.add(
                User(
                    username=username,
                    full_name=username.split("@")[0].title(),
                    role=role,
                    password_hash=hash_password(password),
                    is_active=active,
                )
            )
        db.commit()
    return fastapi_app


def _signed_in(app, username, password):
    from fastapi.testclient import TestClient

    c = TestClient(app)
    r = c.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    c.headers["Authorization"] = f"Bearer {r.json()['accessToken']}"
    return c


@pytest.fixture(scope="session")
def anon(app):
    from fastapi.testclient import TestClient

    return TestClient(app)


@pytest.fixture(scope="session")
def client(app):
    """Signed in as an admin."""
    return _signed_in(app, *ADMIN)


@pytest.fixture(scope="session")
def viewer(app):
    return _signed_in(app, *VIEWER)
