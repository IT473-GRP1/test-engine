import threading
from decimal import Decimal

from sqlalchemy import select, text

from app.models import EmailOutbox, InventoryAdjustment, Order, Product
from app.services import email

SHRIMP = 12  # seeded with 0 stock
SALMON = 11  # seeded with 8


def test_catalog_has_20_products_with_stock_flags(api):
    products = api.get("/products").json()
    assert len(products) == 20
    assert [p["id"] for p in products] == list(range(1, 21))
    shrimp = next(p for p in products if p["id"] == SHRIMP)
    assert shrimp["inStock"] is False and shrimp["available"] == 0
    tomatoes = products[0]
    assert tomatoes == {**tomatoes, "name": "Roma Tomatoes", "price": 28.5, "inStock": True, "emoji": "🍅"}


def test_catalog_search_and_category(api):
    assert [p["name"] for p in api.get("/products", params={"q": "cheddar"}).json()] == ["Cheddar Block"]
    assert {p["category"] for p in api.get("/products", params={"category": "dairy"}).json()} == {"Dairy"}


def test_out_of_stock_items_cannot_be_added(api):
    cart_id = api.cart({})
    r = api.post(f"/carts/{cart_id}/items", {"productId": SHRIMP, "quantity": 1})
    assert r.status_code == 409
    assert r.json()["detail"] == "Large Shrimp 21/25 is out of stock."


def test_cannot_add_more_than_in_stock(api):
    cart_id = api.cart({SALMON: 5})
    r = api.post(f"/carts/{cart_id}/items", {"productId": SALMON, "quantity": 4})
    assert r.status_code == 409
    assert "Only 8 of Atlantic Salmon Fillets left" in r.json()["detail"]
    r = api.put(f"/carts/{cart_id}/items/{SALMON}", {"quantity": 8})
    assert r.status_code == 200 and r.json()["lines"][0]["quantity"] == 8


def test_cart_lines_use_current_prices(api, db):
    cart_id = api.cart({1: 2, 3: 1})
    cart = api.get(f"/carts/{cart_id}").json()
    assert cart["subtotal"] == 28.5 * 2 + 16.75
    assert cart["itemCount"] == 3 and cart["canCheckout"] is True
    db.execute(text("UPDATE products SET price = 30 WHERE id = 1"))
    db.commit()
    assert api.get(f"/carts/{cart_id}").json()["subtotal"] == 30 * 2 + 16.75


def test_cart_flags_items_that_ran_out(api, db):
    cart_id = api.cart({1: 2})
    db.execute(text("UPDATE products SET stock_quantity = 0 WHERE id = 1"))
    db.commit()
    cart = api.get(f"/carts/{cart_id}").json()
    assert cart["canCheckout"] is False
    assert cart["lines"][0]["problem"] == "Roma Tomatoes is out of stock."
    r = api.post("/orders", api.checkout_body(cart_id))
    assert r.status_code == 409 and "out of stock" in r.json()["detail"]


def test_remove_and_clear(api):
    cart_id = api.cart({1: 1, 2: 1})
    assert len(api.delete(f"/carts/{cart_id}/items/1").json()["lines"]) == 1
    assert api.delete(f"/carts/{cart_id}/items").json()["lines"] == []


def test_unknown_cart_is_404(api):
    assert api.get("/carts/7c9e6679-7425-40de-944b-e07fc1f90ae7").status_code == 404
    assert api.get("/carts/not-a-uuid").status_code == 422


def test_quote_applies_discount_before_tax(api):
    admin = api.staff("admin", "boss")
    api.post("/admin/discount-codes", {"code": "save10", "kind": "percent", "value": 10}, token=admin)
    cart_id = api.cart({8: 1})  # $98.00
    q = api.post("/checkout/quote", {"cartId": cart_id, "discountCode": "SAVE10"}).json()
    assert q == {
        "subtotal": 98.0, "discountCode": "SAVE10", "discountAmount": 9.8, "taxableAmount": 88.2,
        "taxRate": 0.07, "taxAmount": 6.17, "deliveryFee": 14.99, "total": 109.36,
    }
    bad = api.post("/checkout/quote", {"cartId": cart_id, "discountCode": "NOPE"})
    assert bad.status_code == 400 and bad.json()["detail"] == "That discount code isn't valid."


def test_guest_checkout_end_to_end(api, db):
    cart_id = api.cart({1: 2, 20: 1})
    r = api.post("/orders", api.checkout_body(cart_id))
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["orderNumber"] == "FF-00001"
    assert body["invoice"] == {
        "subtotal": 98.0, "discountCode": None, "discountAmount": 0.0, "taxableAmount": 98.0,
        "taxRate": 0.07, "taxAmount": 6.86, "deliveryFee": 14.99, "total": 119.85,
    }
    order = db.scalars(select(Order)).one()
    assert order.customer_id is None and order.customer_phone == "404-555-0100"
    assert order.total == Decimal("119.85")
    # stock reserved and logged
    assert db.get(Product, 1).stock_quantity == 58
    assert db.scalars(select(InventoryAdjustment).where(InventoryAdjustment.order_id == order.id)).all()
    # cart is closed
    cart = api.get(f"/carts/{cart_id}").json()
    assert cart["status"] == "ordered" and cart["orderNumber"] == "FF-00001"
    assert api.post(f"/carts/{cart_id}/items", {"productId": 2, "quantity": 1}).status_code == 409


def test_same_cart_cannot_become_two_orders(api, db):
    cart_id = api.cart({1: 1})
    assert api.post("/orders", api.checkout_body(cart_id)).status_code == 201
    again = api.post("/orders", api.checkout_body(cart_id))
    assert again.status_code == 409
    assert "already been ordered as order FF-00001" in again.json()["detail"]
    assert db.scalar(select(text("count(*)")).select_from(Order)) == 1


def test_duplicate_cart_blocked_even_if_cart_was_not_closed(api, db, monkeypatch):
    """The database's unique cart_id is the real guard, even if DynamoDB missed the update."""
    from app.services import cart_store

    monkeypatch.setattr(cart_store, "mark_ordered", lambda cart, number: None)
    cart_id = api.cart({1: 1})
    assert api.post("/orders", api.checkout_body(cart_id)).status_code == 201
    assert api.post("/orders", api.checkout_body(cart_id)).status_code == 409
    assert db.scalar(select(text("count(*)")).select_from(Order)) == 1


def test_parallel_checkouts_cannot_oversell(api, db):
    db.execute(text("UPDATE products SET stock_quantity = 1 WHERE id = 6"))
    db.commit()
    carts = [api.cart({6: 1}) for _ in range(4)]
    results = []

    def go(cart_id):
        results.append(api.post("/orders", api.checkout_body(cart_id)).status_code)

    threads = [threading.Thread(target=go, args=(c,)) for c in carts]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(results) == [201, 409, 409, 409]
    db.expire_all()
    assert db.get(Product, 6).stock_quantity == 0


def test_discount_code_usage_is_counted_and_limited(api):
    admin = api.staff("admin", "boss")
    api.post("/admin/discount-codes", {"code": "ONCE", "kind": "amount", "value": 5, "maxUses": 1}, token=admin)
    first = api.order({1: 1}, discount="ONCE")
    assert first["invoice"]["discountAmount"] == 5.0
    cart_id = api.cart({1: 1})
    r = api.post("/orders", api.checkout_body(cart_id, discount="ONCE"))
    assert r.status_code == 400 and "fully redeemed" in r.json()["detail"]


def test_confirmation_email_is_queued_and_sent(api, db, caplog):
    caplog.set_level("INFO", logger="foodfast.email")
    api.order({1: 1})
    message = db.scalars(select(EmailOutbox)).one()
    assert message.to_address == "jane@example.com"
    assert message.subject == "Food Fast order FF-00001 confirmed"
    assert "Tax (7%): $2.00" in message.body_text
    assert "Delivery fee: $14.99" in message.body_text
    assert "https://shop.example/track?order=FF-00001&email=jane%40example.com" in message.body_text
    db.expire_all()
    assert db.get(EmailOutbox, message.id).status == "sent"  # background task ran
    assert "Food Fast order FF-00001 confirmed" in caplog.text


def test_email_retries_then_gives_up(api, db, monkeypatch):
    monkeypatch.setattr(email, "_send", lambda m: (_ for _ in ()).throw(RuntimeError("SES down")))
    api.order({1: 1})
    msg = db.scalars(select(EmailOutbox)).one()
    db.expire_all()
    msg = db.get(EmailOutbox, msg.id)
    assert msg.status == "pending" and msg.attempts == 1 and "SES down" in msg.last_error
    for _ in range(4):
        db.execute(text("UPDATE email_outbox SET next_attempt_at = now() - interval '1 minute'"))
        db.commit()
        email.send_due()
    db.expire_all()
    assert db.get(EmailOutbox, msg.id).status == "failed"


def test_ses_backend(api, db, monkeypatch):
    import boto3

    monkeypatch.setenv("EMAIL_BACKEND", "ses")
    monkeypatch.setenv("EMAIL_SENDER", "orders@foodfast.example")
    from app.config import get_settings

    get_settings.cache_clear()
    boto3.client("sesv2", region_name="us-east-2").create_email_identity(EmailIdentity="orders@foodfast.example")
    api.order({1: 1})
    db.expire_all()
    msg = db.scalars(select(EmailOutbox)).one()
    assert msg.status == "sent" and msg.provider_message_id


def test_track_order(api):
    placed = api.order({1: 1})
    r = api.get("/orders/track", params={"order_number": placed["orderNumber"].lower(), "email": "JANE@example.com"})
    assert r.status_code == 200
    t = r.json()
    assert t["status"] in ("Received", "Assigned")
    assert t["invoice"]["total"] == placed["total"]
    assert t["delivery"]["label"].endswith("AM") or t["delivery"]["label"].endswith("PM")
    wrong = api.get("/orders/track", params={"order_number": placed["orderNumber"], "email": "x@example.com"})
    missing = api.get("/orders/track", params={"order_number": "FF-99999", "email": "jane@example.com"})
    assert wrong.status_code == missing.status_code == 404
    assert wrong.json() == missing.json()


def test_track_is_rate_limited(api, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_TRACK_PER_MINUTE", "3")
    from app.config import get_settings

    get_settings.cache_clear()
    codes = [api.get("/orders/track", params={"order_number": "FF-00001", "email": "a@b.co"}).status_code for _ in range(4)]
    assert codes == [404, 404, 404, 429]
