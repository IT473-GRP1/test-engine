"""Shopping carts in DynamoDB (table from cs-testapp-dynamodb.yaml: key cartID + itemID).

One cart is a set of items sharing a cartID:
  itemID "META"      status (open | ordered), ownerId, orderNumber, createdAt, updatedAt
  itemID "P#000012"  productId, quantity
Every item carries expiresAt (Unix seconds). It's pushed forward on each change, so an
abandoned cart disappears ~7 days after it was last touched (DynamoDB TTL).

Carts only hold product ids and quantities. Names, prices and stock always come from
PostgreSQL when a cart is read, so the price shown is the current price.
"""

import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime

from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from app.aws import dynamodb_table
from app.config import get_settings

META = "META"
MAX_LINES = 50


def _table():
    return dynamodb_table(get_settings().cart_table_name)


def _line_key(product_id: int) -> str:
    return f"P#{product_id:06d}"


def _expires_at() -> int:
    return int(time.time()) + get_settings().cart_ttl_days * 86400


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class CartClosed(Exception):
    """The cart has already become an order and can't be changed."""


@dataclass
class Cart:
    cart_id: str
    status: str = "open"
    owner_id: int | None = None
    order_number: str | None = None
    lines: dict[int, int] = field(default_factory=dict)  # product id -> quantity

    @property
    def is_open(self) -> bool:
        return self.status == "open"


def create(owner_id: int | None = None, lines: dict[int, int] | None = None) -> Cart:
    cart = Cart(cart_id=str(uuid.uuid4()), owner_id=owner_id, lines=dict(lines or {}))
    _write_all(cart, new=True)
    return cart


def get(cart_id: str) -> Cart | None:
    items = []
    kwargs = {"KeyConditionExpression": Key("cartID").eq(cart_id), "ConsistentRead": True}
    while True:
        page = _table().query(**kwargs)
        items.extend(page["Items"])
        if "LastEvaluatedKey" not in page:
            break
        kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]
    meta = next((i for i in items if i["itemID"] == META), None)
    if meta is None:
        return None
    cart = Cart(
        cart_id=cart_id,
        status=meta.get("status", "open"),
        owner_id=int(meta["ownerId"]) if meta.get("ownerId") is not None else None,
        order_number=meta.get("orderNumber"),
    )
    for item in items:
        if item["itemID"].startswith("P#"):
            cart.lines[int(item["productId"])] = int(item["quantity"])
    return cart


def set_quantity(cart: Cart, product_id: int, quantity: int) -> Cart:
    """Set one product's quantity (0 removes it) and refresh the cart's expiry."""
    if quantity <= 0:
        cart.lines.pop(product_id, None)
        _write_all(cart)  # checks the cart is still open before anything is deleted
        _table().delete_item(Key={"cartID": cart.cart_id, "itemID": _line_key(product_id)})
    else:
        cart.lines[product_id] = quantity
        _write_all(cart)
    return cart


def clear(cart: Cart) -> Cart:
    removed = list(cart.lines)
    cart.lines = {}
    _write_all(cart)  # checks the cart is still open before anything is deleted
    with _table().batch_writer() as batch:
        for product_id in removed:
            batch.delete_item(Key={"cartID": cart.cart_id, "itemID": _line_key(product_id)})
    return cart


def set_owner(cart: Cart, owner_id: int) -> Cart:
    cart.owner_id = owner_id
    _write_all(cart)
    return cart


def mark_ordered(cart: Cart, order_number: str) -> None:
    """Close the cart. Only an open cart can be closed (the database's unique cart_id is
    what actually prevents a second order; this keeps the cart itself in step)."""
    try:
        _table().update_item(
            Key={"cartID": cart.cart_id, "itemID": META},
            UpdateExpression="SET #s = :ordered, orderNumber = :n, updatedAt = :now",
            ConditionExpression="attribute_exists(cartID) AND (#s = :open OR (#s = :ordered AND orderNumber = :n))",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={":ordered": "ordered", ":open": "open", ":n": order_number, ":now": _now()},
        )
    except ClientError as exc:
        if exc.response["Error"]["Code"] != "ConditionalCheckFailedException":
            raise
    cart.status, cart.order_number = "ordered", order_number


def _write_all(cart: Cart, *, new: bool = False) -> None:
    expires = _expires_at()
    now = _now()
    meta = {
        "cartID": cart.cart_id,
        "itemID": META,
        "status": cart.status,
        "updatedAt": now,
        "expiresAt": expires,
    }
    if new:
        meta["createdAt"] = now
    if cart.owner_id is not None:
        meta["ownerId"] = cart.owner_id
    if cart.order_number:
        meta["orderNumber"] = cart.order_number
    if new:
        _table().put_item(Item=meta, ConditionExpression="attribute_not_exists(cartID)")
    else:
        names = {"#s": "status"}
        values = {":s": cart.status, ":u": now, ":e": expires, ":open": "open"}
        update = "SET #s = :s, updatedAt = :u, expiresAt = :e"
        if cart.owner_id is not None:
            update += ", ownerId = :o"
            values[":o"] = cart.owner_id
        # Never touch a cart that has already become an order.
        try:
            _table().update_item(
                Key={"cartID": cart.cart_id, "itemID": META},
                UpdateExpression=update,
                ConditionExpression="#s = :open",
                ExpressionAttributeNames=names,
                ExpressionAttributeValues=values,
            )
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
                raise CartClosed(cart.cart_id) from None
            raise
    with _table().batch_writer() as batch:
        for product_id, quantity in cart.lines.items():
            batch.put_item(
                Item={
                    "cartID": cart.cart_id,
                    "itemID": _line_key(product_id),
                    "productId": product_id,
                    "quantity": quantity,
                    "expiresAt": expires,
                }
            )
