"""Password hashing (argon2), JWTs, and role checks."""

from datetime import UTC, datetime, timedelta
from functools import lru_cache
from typing import Annotated

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.aws import get_secret
from app.config import get_settings
from app.db import get_db
from app.errors import ApiError, forbidden
from app.models import User

_hasher = PasswordHasher()
# Used to spend the same time on unknown usernames as on wrong passwords.
_DUMMY_HASH = _hasher.hash("not-a-real-password-1")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerificationError, InvalidHashError):
        return False


@lru_cache
def _jwt_secret() -> str:
    s = get_settings()
    if s.jwt_secret:
        secret = s.jwt_secret
    elif s.jwt_secret_arn:
        value = get_secret(s.jwt_secret_arn, max_age_seconds=10**9)
        secret = value if isinstance(value, str) else value["secret"]
    else:
        raise RuntimeError("Set JWT_SECRET or JWT_SECRET_ARN")
    if len(secret) < 32:
        raise RuntimeError("The JWT secret must be at least 32 characters")
    return secret


def create_token(user: User) -> str:
    now = datetime.now(UTC)
    claims = {
        "sub": str(user.id),
        "role": user.role,
        "ver": user.token_version,
        "iat": now,
        "exp": now + timedelta(minutes=get_settings().jwt_ttl_minutes),
    }
    return jwt.encode(claims, _jwt_secret(), algorithm="HS256")


def _unauthorized(message: str = "Please sign in") -> ApiError:
    return ApiError(401, message, headers={"WWW-Authenticate": "Bearer"})


def _bearer(request: Request) -> str | None:
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        return None
    return token.strip()


def optional_user(request: Request, db: Annotated[Session, Depends(get_db)]) -> User | None:
    """The signed-in user, or None for guests. A token that is present but bad is a 401."""
    token = _bearer(request)
    if token is None:
        return None
    try:
        claims = jwt.decode(token, _jwt_secret(), algorithms=["HS256"], options={"require": ["exp", "sub"]})
        user_id = int(claims["sub"])
    except (jwt.PyJWTError, ValueError, KeyError):
        raise _unauthorized("Your session has expired. Please sign in again.") from None
    user = db.get(User, user_id)
    if user is None or not user.is_active or claims.get("ver") != user.token_version:
        raise _unauthorized("Your session has expired. Please sign in again.")
    return user


def current_user(user: Annotated[User | None, Depends(optional_user)]) -> User:
    if user is None:
        raise _unauthorized()
    return user


def require_roles(*roles: str):
    def check(user: Annotated[User, Depends(current_user)]) -> User:
        if user.role not in roles:
            raise forbidden()
        return user

    return check


OptionalUser = Annotated[User | None, Depends(optional_user)]
CurrentUser = Annotated[User, Depends(current_user)]
Customer = Annotated[User, Depends(require_roles("customer"))]
Driver = Annotated[User, Depends(require_roles("driver"))]
Dispatcher = Annotated[User, Depends(require_roles("dispatcher", "admin"))]
Staff = Annotated[User, Depends(require_roles("driver", "dispatcher", "admin"))]
Admin = Annotated[User, Depends(require_roles("admin"))]
DB = Annotated[Session, Depends(get_db)]
