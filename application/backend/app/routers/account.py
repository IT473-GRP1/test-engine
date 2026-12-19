"""Customer account: profile, saved address, password, order history, reorder, cancel."""

from fastapi import APIRouter
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.errors import ApiError, conflict, not_found
from app.models import Order
from app.routers.auth import email_taken
from app.schemas.requests import AccountUpdate, CancelRequest, PasswordChange, PasswordConfirm
from app.security import DB, Customer, create_token, hash_password, verify_password
from app.serializers import account_json
from app.services import orders

router = APIRouter(prefix="/account", tags=["account"])


@router.get("")
def get_account(user: Customer) -> dict:
    return account_json(user)


@router.patch("")
def update_account(body: AccountUpdate, db: DB, user: Customer) -> dict:
    fields = body.model_fields_set
    if "email" in fields and body.email and body.email != user.email:
        if email_taken(db, body.email, exclude_id=user.id):
            raise conflict("Another account already uses that email.")
        user.email = body.email
    if "full_name" in fields and body.full_name:
        user.full_name = body.full_name
    if "phone" in fields and body.phone:
        user.phone = body.phone
    if "address" in fields:
        a = body.address
        user.street, user.unit, user.city, user.state, user.zip = (
            (a.street, a.unit, a.city, a.state, a.zip) if a else (None, None, None, None, None)
        )
    db.commit()
    return account_json(user)


@router.post("/password")
def change_password(body: PasswordChange, db: DB, user: Customer) -> dict:
    if not verify_password(user.password_hash, body.current_password):
        raise ApiError(400, "Your current password is incorrect.")
    user.password_hash = hash_password(body.new_password)
    user.token_version += 1  # signs out other sessions
    db.commit()
    return {"token": create_token(user)}


@router.delete("")
def close_account(body: PasswordConfirm, db: DB, user: Customer) -> dict:
    """Deactivate the account. Past orders are kept for invoicing."""
    if not verify_password(user.password_hash, body.password):
        raise ApiError(400, "Your password is incorrect.")
    user.is_active = False
    user.token_version += 1
    db.commit()
    return {"ok": True}


def _my_order(db, user, order_number: str, *, lock: bool = False) -> Order:
    order = orders.get_by_number(db, order_number, lock=lock)
    if order.customer_id != user.id:
        raise not_found("Order not found.")
    return order


@router.get("/orders")
def my_orders(db: DB, user: Customer) -> list[dict]:
    rows = db.scalars(
        select(Order)
        .where(Order.customer_id == user.id)
        .options(selectinload(Order.lines))
        .order_by(Order.created_at.desc(), Order.id.desc())
        .limit(200)
    )
    return [orders.summary_json(o) for o in rows]


@router.get("/orders/{order_number}")
def my_order(order_number: str, db: DB, user: Customer) -> dict:
    result = orders.detail_json(_my_order(db, user, order_number))
    db.commit()
    return result


@router.post("/orders/{order_number}/reorder", status_code=201)
def reorder(order_number: str, db: DB, user: Customer) -> dict:
    """Start a new cart with the items of a past order (as many as are in stock now)."""
    cart, skipped = orders.reorder(db, _my_order(db, user, order_number), user)
    return {"cart": orders.cart_view(db, cart), "skipped": skipped}


@router.post("/orders/{order_number}/cancel")
def cancel(order_number: str, body: CancelRequest, db: DB, user: Customer) -> dict:
    order = _my_order(db, user, order_number, lock=True)
    orders.cancel(db, order, user, f"Cancelled by customer: {body.reason}")
    db.commit()
    return orders.detail_json(order)
