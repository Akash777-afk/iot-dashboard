"""Auth dependencies: who is calling, and are they allowed to change data."""

from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from .database import get_db
from .models import WRITE_ROLES, User
from .security import decode_access_token

# tokenUrl powers the "Authorize" button on /docs.
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/token", auto_error=False)


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    token: Annotated[str | None, Depends(oauth2_scheme)],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    if not token:
        raise _unauthorized("Not signed in")
    try:
        payload = decode_access_token(token)
        user_id = int(payload["sub"])
    except jwt.ExpiredSignatureError:
        raise _unauthorized("Session expired — please sign in again")
    except (jwt.InvalidTokenError, ValueError):
        raise _unauthorized("Invalid session — please sign in again")

    user = db.get(User, user_id)
    # Re-checked on every request, so deactivating a user locks them out immediately.
    if user is None or not user.is_active:
        raise _unauthorized("Account not found or disabled")
    return user


def require_writer(user: Annotated[User, Depends(get_current_user)]) -> User:
    if user.role not in WRITE_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account is read-only (viewer role) and can't make changes",
        )
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
Writer = Annotated[User, Depends(require_writer)]
