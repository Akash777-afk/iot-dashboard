from datetime import datetime, timedelta, timezone

import jwt
import pytest

from tests.conftest import ADMIN, DISABLED, LOCKME, VIEWER

PROTECTED = [
    ("get", "/api/devices"),
    ("get", "/api/devices/export.csv"),
    ("get", "/api/devices/SM-177806"),
    ("get", "/api/devices/SM-177806/history"),
    ("get", "/api/analytics/summary"),
    ("get", "/api/analytics/issues"),
    ("patch", "/api/devices/SM-177806"),
    ("post", "/api/devices/SM-177806/applet-upgrade"),
    ("post", "/api/devices/applet-upgrade/bulk"),
    ("get", "/api/auth/me"),
]


def test_health_is_public(anon):
    assert anon.get("/api/health").status_code == 200


@pytest.mark.parametrize("method,path", PROTECTED)
def test_everything_else_needs_sign_in(anon, method, path):
    r = getattr(anon, method)(path)
    assert r.status_code == 401
    assert r.headers["www-authenticate"] == "Bearer"


def test_login_returns_token_and_user(anon):
    r = anon.post("/api/auth/login", json={"username": "  ADMIN@Test.io ", "password": ADMIN[1]})
    assert r.status_code == 200  # user ID is case- and whitespace-insensitive
    body = r.json()
    assert body["tokenType"] == "bearer"
    assert body["user"] == {"id": body["user"]["id"], "username": ADMIN[0], "fullName": "Admin", "role": "admin"}
    me = anon.get("/api/auth/me", headers={"Authorization": f"Bearer {body['accessToken']}"})
    assert me.json()["username"] == ADMIN[0]


def test_wrong_password_and_unknown_user_look_identical(anon):
    wrong = anon.post("/api/auth/login", json={"username": ADMIN[0], "password": "nope-nope"})
    unknown = anon.post("/api/auth/login", json={"username": "ghost@test.io", "password": "nope-nope"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json() == {"detail": "Incorrect user ID or password"}


def test_disabled_user_cannot_sign_in(anon):
    r = anon.post("/api/auth/login", json={"username": DISABLED[0], "password": DISABLED[1]})
    assert r.status_code == 401


def test_tampered_and_expired_tokens_rejected(anon, client):
    token = client.headers["Authorization"].split()[1]
    tampered = token[:-4] + ("AAAA" if not token.endswith("AAAA") else "BBBB")
    assert anon.get("/api/auth/me", headers={"Authorization": f"Bearer {tampered}"}).status_code == 401

    from app import security

    past = datetime.now(timezone.utc) - timedelta(minutes=5)
    expired = jwt.encode({"sub": "1", "exp": past}, security._SECRET, algorithm=security.ALGORITHM)
    r = anon.get("/api/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert r.status_code == 401
    assert "expired" in r.json()["detail"].lower()

    forged = jwt.encode({"sub": "1", "exp": past + timedelta(days=1)}, "someone-elses-key-that-is-long-enough-for-hs256", algorithm="HS256")
    assert anon.get("/api/auth/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401


def test_viewer_can_read_but_not_write(viewer):
    assert viewer.get("/api/devices", params={"pageSize": 1}).status_code == 200
    assert viewer.get("/api/analytics/summary").status_code == 200
    assert viewer.patch("/api/devices/SM-177806", json={"security": "Blacklisted"}).status_code == 403
    assert (
        viewer.post("/api/devices/SM-177806/applet-upgrade", json={"targetVersion": "v2.1.0"}).status_code
        == 403
    )
    assert (
        viewer.post("/api/devices/applet-upgrade/bulk", json={"count": 1, "targetVersion": "v2.1.0"}).status_code
        == 403
    )


def test_swagger_form_login(anon):
    r = anon.post("/api/auth/token", data={"username": VIEWER[0], "password": VIEWER[1]})
    assert r.status_code == 200
    assert r.json()["token_type"] == "bearer"


def test_lockout_after_repeated_failures(anon):
    for _ in range(5):
        assert anon.post("/api/auth/login", json={"username": LOCKME[0], "password": "wrong-pass"}).status_code == 401
    # Locked now — even the correct password is refused until the window passes.
    r = anon.post("/api/auth/login", json={"username": LOCKME[0], "password": LOCKME[1]})
    assert r.status_code == 429
    assert int(r.headers["retry-after"]) > 0
    # Other accounts are unaffected.
    assert anon.post("/api/auth/login", json={"username": VIEWER[0], "password": VIEWER[1]}).status_code == 200
