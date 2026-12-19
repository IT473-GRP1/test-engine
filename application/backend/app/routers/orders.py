"""Checkout, order tracking, and delivery updates (status, not delivered, proof photos)."""

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, File, Query, Request, UploadFile

from app.config import get_settings
from app.constants import DELIVERED, OUT_FOR_DELIVERY
from app.errors import ApiError, conflict, forbidden, not_found
from app.models import Order, User
from app.ratelimit import check as rate_limit
from app.schemas.requests import CheckoutRequestBody, NotDeliveredRequest, StatusUpdate
from app.security import DB, OptionalUser, Staff
from app.services import email, orders, photos

router = APIRouter(tags=["orders"])

@router.post("/orders", status_code=201)
def place_order(body: CheckoutRequestBody, db: DB, user: OptionalUser, background: BackgroundTasks) -> dict:
    """Guest or customer checkout from a cart. Prices, stock and discounts are checked
    here, never taken from the client."""
    if user is not None and user.role != "customer":
        raise forbidden("Staff accounts can't place orders. Sign out to order as a guest.")
    order = orders.place_order(
        db,
        orders.CheckoutRequest(
            cart_id=body.cart_id,
            customer_name=body.customer.name,
            customer_email=body.customer.email,
            customer_phone=body.customer.phone,
            street=body.address.street, unit=body.address.unit, city=body.address.city,
            state=body.address.state, zip=body.address.zip,
            notes=body.notes,
            delivery_date=body.delivery_date,
            window_start=body.window_start,
            discount_code=body.discount_code,
        ),
        user,
    )
    background.add_task(email.send_due)
    return {
        "orderNumber": order.order_number,
        "status": order.status,
        "total": float(order.total),
        "invoice": orders.invoice_json(order),
        "delivery": orders.delivery_json(order),
        "email": order.customer_email,
    }


@router.get("/orders/track")
def track(
    request: Request,
    db: DB,
    order_number: Annotated[str, Query(min_length=4, max_length=20)],
    email_address: Annotated[str, Query(alias="email", min_length=3, max_length=254)],
) -> dict:
    """Order status for customers. Order number and email must both match; otherwise the
    same 404 is returned, so this can't be used to find out which order numbers exist."""
    s = get_settings()
    rate_limit(request, "track", s.rate_limit_track_per_minute, 60)
    generic = not_found("No order found for that order number and email.")
    try:
        order = orders.get_by_number(db, order_number.strip())
    except ApiError:
        raise generic from None
    if order.customer_email.lower() != email_address.strip().lower():
        raise generic
    result = orders.track_json(order)
    db.commit()  # photo status may have been refreshed
    return result


def _order_for_staff(db, order_number: str, user: User, *, lock: bool = False) -> Order:
    order = orders.get_by_number(db, order_number, lock=lock)
    if user.role == "driver" and order.driver_id != user.id:
        raise forbidden("This delivery isn't assigned to you.")
    return order


@router.patch("/orders/{order_number}/status")
def update_status(order_number: str, body: StatusUpdate, db: DB, user: Staff) -> dict:
    """Drivers advance their own deliveries one step; dispatchers may set any delivery step."""
    if user.role == "admin":
        raise forbidden("Use a dispatcher account to update deliveries.")
    order = _order_for_staff(db, order_number, user, lock=True)
    orders.update_status(db, order, user, body.status)
    db.commit()
    return orders.ticket_json(order)


@router.post("/orders/{order_number}/not-delivered")
def not_delivered(order_number: str, body: NotDeliveredRequest, db: DB, user: Staff, background: BackgroundTasks) -> dict:
    if user.role == "admin":
        raise forbidden("Use a dispatcher account to update deliveries.")
    order = _order_for_staff(db, order_number, user, lock=True)
    orders.mark_not_delivered(db, order, user, body.reason, body.note)
    db.commit()
    background.add_task(email.send_due)
    return orders.ticket_json(order)


@router.post("/orders/{order_number}/photos", status_code=201)
async def upload_photo(order_number: str, db: DB, user: Staff, photo: Annotated[UploadFile, File()]) -> dict:
    """Proof of delivery. Multipart field "photo": a JPEG, PNG or WebP image."""
    if user.role != "driver":
        raise forbidden("Only the assigned driver can upload a delivery photo.")
    limit = get_settings().max_photo_bytes
    data = await photo.read(limit + 1)
    order = _order_for_staff(db, order_number, user)
    if order.status not in (OUT_FOR_DELIVERY, DELIVERED):
        raise conflict("Upload the photo when you're out for delivery or have delivered the order.")
    saved = photos.save(db, order, user, data)
    db.commit()
    return photos.describe(saved)


@router.get("/orders/{order_number}/photos")
def list_photos(order_number: str, db: DB, user: Staff) -> list[dict]:
    order = _order_for_staff(db, order_number, user)
    result = [photos.describe(p) for p in order.photos]
    db.commit()
    return result
