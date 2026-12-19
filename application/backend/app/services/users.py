"""Creating and updating staff accounts (drivers, dispatchers, admins)."""

from datetime import date

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.constants import ASSIGNED, IN_TRANSIT_STATUSES, PENDING
from app.errors import bad_request, conflict
from app.models import Order, User
from app.security import hash_password
from app.services import dispatch
from app.services.slots import local_today


def create_staff(db: Session, *, role: str, username: str, email: str, full_name: str, phone: str | None, password: str) -> User:
    if db.scalars(select(User.id).where(func.lower(User.username) == username.lower())).first():
        raise conflict("That username is already taken.")
    if db.scalars(select(User.id).where(func.lower(User.email) == email.lower())).first():
        raise conflict("Another account already uses that email.")
    user = User(role=role, username=username, email=email, full_name=full_name, phone=phone, password_hash=hash_password(password))
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise conflict("That username or email is already in use.") from None
    return user


def update_staff(db: Session, user: User, actor: User, fields: dict) -> None:
    """Apply profile changes. Deactivating a driver hands their unstarted deliveries to others."""
    if "email" in fields and fields["email"] and fields["email"].lower() != user.email.lower():
        if db.scalars(select(User.id).where(func.lower(User.email) == fields["email"].lower(), User.id != user.id)).first():
            raise conflict("Another account already uses that email.")
        user.email = fields["email"]
    if fields.get("full_name"):
        user.full_name = fields["full_name"]
    if "phone" in fields:
        user.phone = fields["phone"]
    if fields.get("password"):
        user.password_hash = hash_password(fields["password"])
        user.token_version += 1
    if fields.get("is_active") is False and user.is_active:
        if user.id == actor.id:
            raise bad_request("You can't deactivate your own account.")
        if user.role == "driver":
            release_driver(db, user, actor)
        user.is_active = False
        user.token_version += 1
    elif fields.get("is_active") is True:
        user.is_active = True


def release_driver(db: Session, driver: User, actor: User) -> None:
    """Unassign a driver's not-yet-picked-up orders (today onward) and reassign them."""
    in_transit = db.scalars(
        select(Order.order_number).where(Order.driver_id == driver.id, Order.status.in_(IN_TRANSIT_STATUSES))
    ).all()
    if in_transit:
        raise conflict(
            f"{driver.full_name} still has deliveries on the truck ({', '.join(in_transit)}). "
            "Finish or reassign those first."
        )
    driver.is_active = False  # so the reassignment below skips this driver
    db.flush()
    waiting = db.scalars(
        select(Order)
        .where(Order.driver_id == driver.id, Order.status.in_((PENDING, ASSIGNED)), Order.delivery_date >= local_today())
        .order_by(Order.delivery_date, Order.id)
    ).all()
    days: set[date] = set()
    for order in waiting:
        order.driver_id, order.route_position = None, None
        dispatch.set_status(db, order, PENDING, actor.id, note=f"{driver.full_name} deactivated")
        days.add(order.delivery_date)
    db.flush()
    for order in waiting:
        dispatch.assign_order(db, order, actor.id)
