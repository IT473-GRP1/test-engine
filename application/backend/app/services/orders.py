"""Checkout, order status changes, and the JSON shapes orders are returned in."""

import logging
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.config import get_settings
from app.constants import (
    ACTIVE_STATUSES,
    ASSIGNED,
    CANCELLED,
    DELIVERED,
    DRIVER_NEXT_STATUS,
    IN_TRANSIT_STATUSES,
    NOT_DELIVERED,
    NOT_DELIVERED_REASONS,
    OUT_FOR_DELIVERY,
    PENDING,
    PICKED_UP,
)
from app.errors import bad_request, conflict, forbidden, not_found
from app.models import DiscountCode, Order, OrderEvent, OrderLine, Product, User
from app.services import cart_store, dispatch, email, inventory, photos, pricing
from app.services.geocode import geocode
from app.services.slots import validate_window, window_label

log = logging.getLogger("foodfast.orders")


# ---------------------------------------------------------------- lookups


def order_number_for(order_id: int) -> str:
    return f"FF-{order_id:05d}"


def get_by_number(db: Session, order_number: str, *, lock: bool = False) -> Order:
    query = (
        select(Order)
        .where(Order.order_number == order_number.upper())
        .options(selectinload(Order.lines), selectinload(Order.photos), selectinload(Order.driver))
    )
    if lock:
        query = query.with_for_update(of=Order)
    order = db.scalars(query).first()
    if order is None:
        raise not_found("Order not found.")
    return order


def find_discount(db: Session, code: str | None, *, lock: bool = False) -> DiscountCode | None:
    if not code:
        return None
    query = select(DiscountCode).where(DiscountCode.code == code.upper())
    if lock:
        query = query.with_for_update()
    found = db.scalars(query).first()
    if found is None:
        raise bad_request("That discount code isn't valid.")
    return found


# ---------------------------------------------------------------- carts


def load_cart(cart_id: str, user: User | None) -> cart_store.Cart:
    """A cart the caller may use. Carts owned by a customer are invisible to everyone else.
    A signed-in customer who opens an unowned (guest) cart adopts it."""
    cart = cart_store.get(cart_id)
    if cart is None:
        raise not_found("Cart not found. It may have expired.")
    if cart.owner_id is not None and (user is None or user.id != cart.owner_id):
        raise not_found("Cart not found. It may have expired.")
    if cart.owner_id is None and user is not None and user.role == "customer" and cart.is_open:
        cart_store.set_owner(cart, user.id)
    return cart


def cart_view(db: Session, cart: cart_store.Cart) -> dict:
    products = {p.id: p for p in db.scalars(select(Product).where(Product.id.in_(list(cart.lines))))} if cart.lines else {}
    lines, subtotal, problems = [], Decimal("0"), 0
    for product_id, quantity in sorted(cart.lines.items()):
        p = products.get(product_id)
        problem = inventory.shortage_message(p, quantity)
        problems += problem is not None
        price = p.price if p else Decimal("0")
        line_total = price * quantity
        subtotal += line_total
        lines.append({
            "productId": product_id,
            "name": p.name if p else "Unavailable item",
            "category": p.category if p else "",
            "unit": p.unit if p else "",
            "emoji": p.emoji if p else None,
            "image": p.image_url if p else None,
            "price": float(price),
            "quantity": quantity,
            "lineTotal": float(pricing.money(line_total)),
            "available": p.stock_quantity if p and p.is_active else 0,
            "problem": problem,
        })
    return {
        "cartId": cart.cart_id,
        "status": cart.status,
        "orderNumber": cart.order_number,
        "lines": lines,
        "itemCount": sum(cart.lines.values()),
        "subtotal": float(pricing.money(subtotal)),
        "canCheckout": cart.is_open and bool(lines) and problems == 0,
    }


def change_cart(db: Session, cart: cart_store.Cart, product_id: int, quantity: int) -> dict:
    """Set a product's quantity in the cart, refusing anything out of stock or inactive."""
    if not cart.is_open:
        raise conflict(_already_ordered(cart.order_number))
    if quantity > get_settings().max_line_quantity:
        raise bad_request(f"You can order at most {get_settings().max_line_quantity} of one item.")
    if quantity > 0:
        product = db.get(Product, product_id)
        problem = inventory.shortage_message(product, quantity)
        if problem:
            raise conflict(problem)
        if product_id not in cart.lines and len(cart.lines) >= cart_store.MAX_LINES:
            raise bad_request(f"A cart can hold at most {cart_store.MAX_LINES} different products.")
    try:
        cart_store.set_quantity(cart, product_id, quantity)
    except cart_store.CartClosed:
        raise conflict(_already_ordered(cart.order_number)) from None
    return cart_view(db, cart)


def _already_ordered(order_number: str | None) -> str:
    suffix = f" as order {order_number}" if order_number else ""
    return f"This cart has already been ordered{suffix}. Please start a new cart."


# ---------------------------------------------------------------- checkout


@dataclass
class CheckoutRequest:
    cart_id: str
    customer_name: str
    customer_email: str
    customer_phone: str
    street: str
    unit: str | None
    city: str
    state: str
    zip: str
    notes: str
    delivery_date: date
    window_start: time
    discount_code: str | None


def quote(db: Session, cart: cart_store.Cart, discount_code: str | None) -> pricing.Invoice:
    view = cart_view(db, cart)
    subtotal = Decimal(str(view["subtotal"]))
    code = find_discount(db, discount_code)
    if code is not None:
        pricing.check_discount(code, subtotal)
    return pricing.build_invoice(subtotal, code)


def place_order(db: Session, req: CheckoutRequest, user: User | None) -> Order:
    """Turn an open cart into an order. Raises 409 if the cart was already ordered or an
    item ran out, 400 for a bad delivery window or discount code."""
    cart = load_cart(req.cart_id, user)
    if not cart.is_open:
        raise conflict(_already_ordered(cart.order_number))
    if not cart.lines:
        raise bad_request("Your cart is empty.")
    window_start, window_end = validate_window(req.delivery_date, req.window_start)

    existing = db.scalars(select(Order.order_number).where(Order.cart_id == cart.cart_id)).first()
    if existing:
        cart_store.mark_ordered(cart, existing)
        raise conflict(_already_ordered(existing))

    products = inventory.lock_products(db, cart.lines)
    problems = [m for pid, qty in sorted(cart.lines.items()) if (m := inventory.shortage_message(products.get(pid), qty))]
    if problems:
        raise conflict(" ".join(problems))

    subtotal = sum((products[pid].price * qty for pid, qty in cart.lines.items()), Decimal("0"))
    code = find_discount(db, req.discount_code, lock=True)
    if code is not None:
        pricing.check_discount(code, pricing.money(subtotal))
    invoice = pricing.build_invoice(subtotal, code)

    order = Order(
        cart_id=cart.cart_id,
        customer_id=user.id if user is not None and user.role == "customer" else None,
        customer_name=req.customer_name,
        customer_email=req.customer_email,
        customer_phone=req.customer_phone,
        street=req.street, unit=req.unit, city=req.city, state=req.state, zip=req.zip,
        notes=req.notes,
        delivery_date=req.delivery_date, window_start=window_start, window_end=window_end,
        subtotal=invoice.subtotal,
        discount_code_id=code.id if code else None,
        discount_code=invoice.discount_code,
        discount_amount=invoice.discount_amount,
        tax_rate=invoice.tax_rate,
        tax_amount=invoice.tax_amount,
        delivery_fee=invoice.delivery_fee,
        total=invoice.total,
        status=PENDING,
        created_at=datetime.now(UTC),
    )
    order.lat, order.lng = geocode(order.address)
    db.add(order)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise conflict(_already_ordered(None)) from None
    order.order_number = order_number_for(order.id)

    for pid, qty in sorted(cart.lines.items()):
        p = products[pid]
        order.lines.append(OrderLine(
            product_id=p.id, product_name=p.name, unit=p.unit, unit_price=p.price,
            quantity=qty, line_total=pricing.money(p.price * qty),
        ))
        inventory.adjust(db, p, -qty, f"Order {order.order_number}", order_id=order.id, user_id=user.id if user else None)
    if code is not None:
        code.times_used += 1

    db.add(OrderEvent(order_id=order.id, from_status=None, to_status=PENDING, user_id=user.id if user else None, note="Order placed"))
    db.flush()
    dispatch.assign_order(db, order)
    email.queue(db, "order_confirmation", order, email.order_confirmation(order))

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise conflict(_already_ordered(None)) from None

    try:
        cart_store.mark_ordered(cart, order.order_number)
    except Exception:  # noqa: BLE001 - the order is saved; the unique cart_id still blocks a repeat
        log.exception("Order %s saved but cart %s could not be closed", order.order_number, cart.cart_id)
    return order


# ---------------------------------------------------------------- status changes


def _ensure_driver_owns(order: Order, user: User) -> None:
    if user.role == "driver" and order.driver_id != user.id:
        raise forbidden("This delivery isn't assigned to you.")


def update_status(db: Session, order: Order, user: User, status: str) -> None:
    """Drivers move their own orders one step forward; dispatchers may set any delivery step."""
    _ensure_driver_owns(order, user)
    if status not in DRIVER_NEXT_STATUS.values() and status != ASSIGNED:
        raise bad_request(f"Use the dedicated actions to set an order to {status}." if status in (NOT_DELIVERED, CANCELLED, PENDING) else "That isn't a valid status.")
    if order.status not in (ASSIGNED, PICKED_UP, OUT_FOR_DELIVERY, DELIVERED):
        raise conflict(f"Order {order.order_number} is {order.status} and can't be updated this way.")
    if user.role == "driver" and DRIVER_NEXT_STATUS.get(order.status) != status:
        nxt = DRIVER_NEXT_STATUS.get(order.status)
        raise bad_request(f"The next step for this order is {nxt}." if nxt else "This order is already delivered.")
    if order.driver_id is None:
        raise conflict("Assign a driver before updating this order.")
    dispatch.lock_day(db, order.delivery_date)
    dispatch.set_status(db, order, status, user.id)
    if status == DELIVERED:
        order.delivered_at, order.route_position = datetime.now(UTC), None
    else:
        order.delivered_at = None
    dispatch.resequence_driver(db, order.driver_id, order.delivery_date)


def mark_not_delivered(db: Session, order: Order, user: User, reason: str, note: str | None) -> None:
    _ensure_driver_owns(order, user)
    if order.status not in IN_TRANSIT_STATUSES:
        raise conflict("Only orders that are picked up or out for delivery can be marked not delivered.")
    if reason not in NOT_DELIVERED_REASONS:
        raise bad_request("Choose a reason from the list.")
    if reason == "other" and not note:
        raise bad_request("Please describe what happened.")
    label = NOT_DELIVERED_REASONS[reason]
    dispatch.set_status(db, order, NOT_DELIVERED, user.id, note=f"{label}: {note}" if note else label)
    order.not_delivered_reason, order.not_delivered_note, order.route_position = reason, note, None
    dispatch.resequence_driver(db, order.driver_id, order.delivery_date)
    email.queue(db, "not_delivered", order, email.not_delivered_notice(order))


def reschedule(db: Session, order: Order, user: User, day: date, start: time) -> None:
    if order.status not in (PENDING, ASSIGNED, NOT_DELIVERED):
        raise conflict(f"Order {order.order_number} is {order.status} and can't be rescheduled.")
    window_start, window_end = validate_window(day, start)
    old_day, old_driver = order.delivery_date, order.driver_id
    order.delivery_date, order.window_start, order.window_end = day, window_start, window_end
    order.driver_id, order.route_position = None, None
    order.not_delivered_reason = order.not_delivered_note = None
    dispatch.set_status(db, order, PENDING, user.id, note=f"Rescheduled to {day:%Y-%m-%d} {window_label(window_start, window_end)}")
    if old_driver is not None:
        dispatch.resequence_driver(db, old_driver, old_day)
    db.flush()
    dispatch.assign_order(db, order, user.id)


def cancel(db: Session, order: Order, user: User, reason: str) -> None:
    """Cancel an order that isn't on a truck yet, and put its items back in stock."""
    allowed = (PENDING, ASSIGNED) if user.role == "customer" else (PENDING, ASSIGNED, NOT_DELIVERED)
    if order.status not in allowed:
        if user.role == "customer":
            raise conflict("This order is already on its way and can't be cancelled. Please contact us.")
        raise conflict(f"Order {order.order_number} is {order.status} and can't be cancelled.")
    products = inventory.lock_products(db, [line.product_id for line in order.lines])
    for line in order.lines:
        inventory.adjust(db, products[line.product_id], line.quantity, f"Cancelled order {order.order_number}", order_id=order.id, user_id=user.id)
    if order.discount_code_id:
        code = db.get(DiscountCode, order.discount_code_id, with_for_update=True)
        if code and code.times_used > 0:
            code.times_used -= 1
    old_driver = order.driver_id
    dispatch.set_status(db, order, CANCELLED, user.id, note=reason)
    order.driver_id, order.route_position = None, None
    if old_driver is not None:
        dispatch.resequence_driver(db, old_driver, order.delivery_date)


def assign_manually(db: Session, order: Order, user: User, driver: User | None) -> None:
    if order.status not in (PENDING, ASSIGNED):
        raise conflict("Only orders that haven't been picked up can be reassigned.")
    dispatch.lock_day(db, order.delivery_date)
    old_driver = order.driver_id
    order.driver_id = driver.id if driver else None
    if driver is None:
        order.route_position = None
        dispatch.set_status(db, order, PENDING, user.id, note="Unassigned by dispatch")
    else:
        dispatch.set_status(db, order, ASSIGNED, user.id, note=f"Assigned to {driver.full_name} by dispatch")
        dispatch.resequence_driver(db, driver.id, order.delivery_date)
    if old_driver is not None and old_driver != order.driver_id:
        dispatch.resequence_driver(db, old_driver, order.delivery_date)


def reorder(db: Session, order: Order, user: User) -> tuple[cart_store.Cart, list[dict]]:
    """A new cart with the items of a past order, limited to what's in stock now."""
    products = {p.id: p for p in db.scalars(select(Product).where(Product.id.in_([l.product_id for l in order.lines])))}
    lines, skipped = {}, []
    for line in order.lines:
        p = products.get(line.product_id)
        if p is None or not p.is_active:
            skipped.append({"productId": line.product_id, "name": line.product_name, "reason": "No longer available"})
        elif p.stock_quantity <= 0:
            skipped.append({"productId": p.id, "name": p.name, "reason": "Out of stock"})
        else:
            quantity = min(line.quantity, p.stock_quantity)
            if quantity < line.quantity:
                skipped.append({"productId": p.id, "name": p.name, "reason": f"Only {quantity} of {line.quantity} available"})
            lines[p.id] = quantity
    if not lines:
        raise conflict("None of the items from that order are available right now.")
    return cart_store.create(owner_id=user.id, lines=lines), skipped


# ---------------------------------------------------------------- JSON shapes


def customer_status(status: str) -> str:
    return "Received" if status == PENDING else status


def invoice_json(order: Order) -> dict:
    return {
        "subtotal": float(order.subtotal),
        "discountCode": order.discount_code,
        "discountAmount": float(order.discount_amount),
        "taxableAmount": float(order.subtotal - order.discount_amount),
        "taxRate": float(order.tax_rate),
        "taxAmount": float(order.tax_amount),
        "deliveryFee": float(order.delivery_fee),
        "total": float(order.total),
    }


def lines_json(order: Order) -> list[dict]:
    return [
        {"productId": l.product_id, "name": l.product_name, "unit": l.unit, "price": float(l.unit_price),
         "quantity": l.quantity, "lineTotal": float(l.line_total)}
        for l in order.lines
    ]


def delivery_json(order: Order) -> dict:
    return {
        "date": order.delivery_date.isoformat(),
        "windowStart": order.window_start.strftime("%H:%M"),
        "windowEnd": order.window_end.strftime("%H:%M"),
        "label": window_label(order.window_start, order.window_end),
    }


def not_delivered_json(order: Order) -> dict | None:
    if not order.not_delivered_reason:
        return None
    return {
        "reason": order.not_delivered_reason,
        "reasonLabel": NOT_DELIVERED_REASONS.get(order.not_delivered_reason, order.not_delivered_reason),
        "note": order.not_delivered_note,
    }


def address_json(order: Order) -> dict:
    return {"street": order.street, "unit": order.unit, "city": order.city, "state": order.state, "zip": order.zip}


def summary_json(order: Order) -> dict:
    return {
        "orderNumber": order.order_number,
        "createdAt": order.created_at,
        "status": order.status,
        "total": float(order.total),
        "itemCount": sum(l.quantity for l in order.lines),
        "delivery": delivery_json(order),
        "canCancel": order.status in (PENDING, ASSIGNED),
    }


def detail_json(order: Order) -> dict:
    return {
        **summary_json(order),
        "customer": {"name": order.customer_name, "email": order.customer_email, "phone": order.customer_phone},
        "address": order.address,
        "addressParts": address_json(order),
        "notes": order.notes,
        "lines": lines_json(order),
        "invoice": invoice_json(order),
        "driverName": order.driver.full_name.split()[0] if order.driver and order.status in ACTIVE_STATUSES else None,
        "notDelivered": not_delivered_json(order),
        "photos": [photos.describe(p) for p in order.photos if order.status == DELIVERED],
    }


def track_json(order: Order) -> dict:
    stops_ahead = None
    if order.route_position and order.status in ACTIVE_STATUSES and order.status != PENDING:
        stops_ahead = order.route_position - 1
    delivered_photo = next((p for p in (photos.describe(x) for x in order.photos) if p["url"]), None)
    return {
        "orderNumber": order.order_number,
        "status": customer_status(order.status),
        "createdAt": order.created_at,
        "total": float(order.total),
        "address": order.address,
        "lines": lines_json(order),
        "invoice": invoice_json(order),
        "delivery": delivery_json(order),
        "driverName": order.driver.full_name.split()[0] if order.driver and order.status in ACTIVE_STATUSES else None,
        "stopsAhead": stops_ahead,
        "notDelivered": not_delivered_json(order),
        "deliveredAt": order.delivered_at,
        "photoUrl": delivered_photo["url"] if delivered_photo and order.status == DELIVERED else None,
    }


def ticket_json(order: Order) -> dict:
    return {
        "orderNumber": order.order_number,
        "createdAt": order.created_at,
        "status": order.status,
        "routePosition": order.route_position,
        "customer": {"name": order.customer_name, "email": order.customer_email, "phone": order.customer_phone},
        "address": order.address,
        "notes": order.notes,
        "lat": order.lat,
        "lng": order.lng,
        "lines": lines_json(order),
        "total": float(order.total),
        "delivery": delivery_json(order),
        "notDelivered": not_delivered_json(order),
        "photos": [photos.describe(p) for p in order.photos],
    }


def board_order_json(order: Order) -> dict:
    return {
        **ticket_json(order),
        "driverId": order.driver_id,
        "driverName": order.driver.full_name if order.driver else None,
    }
