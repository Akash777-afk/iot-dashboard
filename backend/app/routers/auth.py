from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import CurrentUser
from ..models import User
from ..schemas import LoginIn, TokenOut, UserOut
from ..security import DUMMY_HASH, create_access_token, login_throttle, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])

Db = Annotated[Session, Depends(get_db)]


def _authenticate(db: Session, username: str, password: str) -> TokenOut:
    key = username.strip().lower()

    retry_after = login_throttle.retry_after(key)
    if retry_after is not None:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many failed attempts. Try again in {max(1, retry_after // 60)} minute(s).",
            headers={"Retry-After": str(retry_after)},
        )

    user = db.scalar(select(User).where(User.username == key))
    # Always run bcrypt, even for unknown users, so timing doesn't reveal which IDs exist.
    password_ok = verify_password(password, user.password_hash if user else DUMMY_HASH)
    if user is None or not password_ok or not user.is_active:
        login_throttle.record_failure(key)
        # Same message for every case — never reveal whether the user ID exists.
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect user ID or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    login_throttle.reset(key)
    user.last_login_at = func.now()
    db.commit()

    token, expires_at = create_access_token(user.id, user.username, user.role)
    return TokenOut(access_token=token, expires_at=expires_at, user=UserOut.model_validate(user))


@router.post("/login", response_model=TokenOut)
def login(payload: LoginIn, db: Db):
    """Sign in with a user ID and password; returns a bearer token for the Authorization header."""
    return _authenticate(db, payload.username, payload.password)


@router.post("/token", include_in_schema=False)
def token(form: Annotated[OAuth2PasswordRequestForm, Depends()], db: Db):
    """OAuth2 form version of /login, used by the Authorize button on /docs."""
    result = _authenticate(db, form.username, form.password)
    return {"access_token": result.access_token, "token_type": "bearer"}


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser):
    """The signed-in user — also a cheap way to check a token is still valid."""
    return user
