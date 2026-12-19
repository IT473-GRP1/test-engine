"""Sign up (customers), sign in (everyone), and the current user."""

from fastapi import APIRouter, Request
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError

from app.config import get_settings
from app.errors import ApiError, conflict
from app.models import User
from app.ratelimit import check as rate_limit
from app.schemas.requests import LoginRequest, SignupRequest
from app.security import DB, CurrentUser, create_token, hash_password, verify_password
from app.serializers import account_json, user_json

router = APIRouter(prefix="/auth", tags=["auth"])


def email_taken(db, email: str, exclude_id: int | None = None) -> bool:
    query = select(User.id).where(func.lower(User.email) == email.lower())
    if exclude_id is not None:
        query = query.where(User.id != exclude_id)
    return db.scalars(query).first() is not None


@router.post("/signup", status_code=201)
def signup(body: SignupRequest, request: Request, db: DB) -> dict:
    rate_limit(request, "signup", get_settings().rate_limit_signup_per_hour, 3600)
    if email_taken(db, body.email):
        raise conflict("An account with that email already exists. Try signing in.")
    user = User(
        role="customer", email=body.email, full_name=body.full_name, phone=body.phone,
        password_hash=hash_password(body.password),
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise conflict("An account with that email already exists. Try signing in.") from None
    db.refresh(user)
    return {"token": create_token(user), "user": user_json(user)}


@router.post("/login")
def login(body: LoginRequest, request: Request, db: DB) -> dict:
    rate_limit(request, "login", get_settings().rate_limit_login_per_minute, 60)
    name = body.username.strip().lower()
    user = db.scalars(
        select(User).where(or_(func.lower(User.username) == name, func.lower(User.email) == name))
    ).first()
    ok = verify_password(user.password_hash if user else None, body.password)
    if not ok or user is None or not user.is_active:
        raise ApiError(401, "Invalid username or password.")
    return {"token": create_token(user), "user": user_json(user)}


@router.get("/me")
def me(user: CurrentUser) -> dict:
    return account_json(user)
