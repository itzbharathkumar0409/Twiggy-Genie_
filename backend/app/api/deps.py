"""Shared FastAPI dependencies (authentication, DB session)."""

from __future__ import annotations

from fastapi import Depends, Header
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import AppError
from app.models import User
from app.security import decode_access_token


def authenticate_token(db: Session, token: str) -> User:
    payload = decode_access_token(token)
    user_id = payload["sub"]
    user = db.get(User, user_id)
    if user is None:
        raise AppError(
            code="USER_NOT_FOUND",
            message="Authenticated user does not exist.",
            hint="Sign up or request a fresh eval token.",
            status_code=401,
        )
    if payload.get("tv", 1) != user.token_version:
        raise AppError(
            code="TOKEN_REVOKED",
            message="This session has been logged out.",
            hint="Log in again to get a new token.",
            status_code=401,
        )
    return user


def get_current_user(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> User:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise AppError(
            code="AUTH_REQUIRED",
            message="Missing Bearer token in Authorization header.",
            hint="Log in or obtain a token via POST /api/eval/token.",
            status_code=401,
        )
    token = authorization.split(" ", 1)[1].strip()
    return authenticate_token(db, token)
