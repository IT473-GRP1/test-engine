"""Shopping carts (DynamoDB) and checkout quotes. Guests and signed-in customers both use these."""

from typing import Annotated

from fastapi import APIRouter, Path

from app.errors import conflict
from app.schemas.common import CART_ID_PATTERN
from app.schemas.requests import CartItemAdd, CartItemSet, QuoteRequest
from app.security import DB, OptionalUser
from app.services import cart_store, orders
from app.services.pricing import Invoice

router = APIRouter(tags=["carts"])

CartIdPath = Annotated[str, Path(pattern=CART_ID_PATTERN)]


@router.post("/carts", status_code=201)
def create_cart(db: DB, user: OptionalUser) -> dict:
    owner = user.id if user is not None and user.role == "customer" else None
    return orders.cart_view(db, cart_store.create(owner_id=owner))


@router.get("/carts/{cart_id}")
def get_cart(db: DB, user: OptionalUser, cart_id: CartIdPath) -> dict:
    return orders.cart_view(db, orders.load_cart(cart_id, user))


@router.post("/carts/{cart_id}/items")
def add_item(body: CartItemAdd, db: DB, user: OptionalUser, cart_id: CartIdPath) -> dict:
    """Add to the quantity already in the cart."""
    cart = orders.load_cart(cart_id, user)
    return orders.change_cart(db, cart, body.product_id, cart.lines.get(body.product_id, 0) + body.quantity)


@router.put("/carts/{cart_id}/items/{product_id}")
def set_item(body: CartItemSet, db: DB, user: OptionalUser, product_id: int, cart_id: CartIdPath) -> dict:
    """Set the quantity (0 removes the item)."""
    return orders.change_cart(db, orders.load_cart(cart_id, user), product_id, body.quantity)


@router.delete("/carts/{cart_id}/items/{product_id}")
def remove_item(db: DB, user: OptionalUser, product_id: int, cart_id: CartIdPath) -> dict:
    return orders.change_cart(db, orders.load_cart(cart_id, user), product_id, 0)


@router.delete("/carts/{cart_id}/items")
def clear_cart(db: DB, user: OptionalUser, cart_id: CartIdPath) -> dict:
    cart = orders.load_cart(cart_id, user)
    try:
        cart_store.clear(cart)
    except cart_store.CartClosed:
        raise conflict("This cart has already been ordered. Please start a new cart.") from None
    return orders.cart_view(db, cart)


def invoice_json(invoice: Invoice) -> dict:
    return {
        "subtotal": float(invoice.subtotal),
        "discountCode": invoice.discount_code,
        "discountAmount": float(invoice.discount_amount),
        "taxableAmount": float(invoice.taxable_amount),
        "taxRate": float(invoice.tax_rate),
        "taxAmount": float(invoice.tax_amount),
        "deliveryFee": float(invoice.delivery_fee),
        "total": float(invoice.total),
    }


@router.post("/checkout/quote")
def checkout_quote(body: QuoteRequest, db: DB, user: OptionalUser) -> dict:
    """Invoice preview for a cart, with an optional discount code."""
    cart = orders.load_cart(body.cart_id, user)
    return invoice_json(orders.quote(db, cart, body.discount_code))
