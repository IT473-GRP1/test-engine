import pytest
from sqlalchemy import text

from app.models import Product


def test_signup_login_me(api):
    token = api.customer()
    me = api.get("/auth/me", token=token).json()
    assert me["role"] == "customer" and me["email"] == "cook@example.com" and me["phone"] == "404-555-0199"
    assert api.post("/auth/login", {"username": "COOK@example.com", "password": "secret123"}).status_code == 200


def test_signup_rejects_duplicate_email(api):
    api.customer("dup@example.com")
    r = api.post("/auth/signup", {"fullName": "Other", "email": "DUP@example.com", "phone": "4045550100", "password": "secret123"})
    assert r.status_code == 409


def test_bad_login_is_generic(api):
    api.customer()
    wrong_pw = api.post("/auth/login", {"username": "cook@example.com", "password": "nope12345"})
    no_user = api.post("/auth/login", {"username": "ghost@example.com", "password": "nope12345"})
    assert wrong_pw.status_code == no_user.status_code == 401
    assert wrong_pw.json() == no_user.json() == {"detail": "Invalid username or password."}


def test_login_rate_limit(api):
    codes = [api.post("/auth/login", {"username": "x@y.co", "password": "bad"}).status_code for _ in range(11)]
    assert codes[-1] == 429


@pytest.mark.parametrize(
    ("body", "field", "message"),
    [
        ({"email": "not-an-email"}, "email", "must be a valid email address"),
        ({"phone": "555-0100"}, "phone", "10-digit US phone number"),
        ({"phone": "123-555-0100"}, "phone", "10-digit US phone number"),
        ({"password": "short1"}, "password", "8-128 characters"),
        ({"password": "allletters"}, "password", "one letter and one number"),
        ({"fullName": "<script>"}, "fullName", "can't contain < or >"),
        ({"fullName": "12345"}, "fullName", "must contain a letter"),
        ({"isAdmin": True}, "isAdmin", "is not an allowed field"),
    ],
)
def test_signup_validation(api, body, field, message):
    payload = {"fullName": "Casey Cook", "email": "c@example.com", "phone": "404-555-0199", "password": "secret123", **body}
    r = api.post("/auth/signup", payload)
    assert r.status_code == 422
    errors = {e["field"]: e["message"] for e in r.json()["errors"]}
    assert message in errors[field], errors
    assert isinstance(r.json()["detail"], str)


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"address": {"street": "Main St", "city": "Atlanta", "state": "GA", "zip": "30303"}}, "address.street"),
        ({"address": {"street": "1 Main St", "city": "Atlanta", "state": "XX", "zip": "30303"}}, "address.state"),
        ({"address": {"street": "1 Main St", "city": "Atlanta", "state": "GA", "zip": "3030"}}, "address.zip"),
        ({"address": {"street": "1 Main St", "city": "A1", "state": "GA", "zip": "30303"}}, "address.city"),
        ({"customer": {"name": "Jo", "email": "jo@example.com", "phone": "abc"}}, "customer.phone"),
        ({"notes": "x" * 501}, "notes"),
        ({"windowStart": "09:30"}, "windowStart"),
        ({"deliveryDate": "next tuesday"}, "deliveryDate"),
        ({"discountCode": "no spaces"}, "discountCode"),
        ({"cartId": "abc"}, "cartId"),
    ],
)
def test_checkout_validation(api, change, field):
    cart_id = api.cart({1: 1})
    body = {**api.checkout_body(cart_id), **change}
    r = api.post("/orders", body)
    assert r.status_code == 422, r.text
    assert field in {e["field"] for e in r.json()["errors"]}


def test_quantity_must_be_a_whole_number_in_range(api):
    cart_id = api.cart({})
    for qty in (0, 100, 1.5, "2", True):
        assert api.post(f"/carts/{cart_id}/items", {"productId": 1, "quantity": qty}).status_code == 422, qty


def test_account_profile_and_address(api):
    token = api.customer()
    r = api.patch("/account", {"fullName": "Casey Q Cook", "address": {"street": "55 Peachtree St", "unit": "Suite 4", "city": "Atlanta", "state": "ga", "zip": "30303"}}, token=token)
    assert r.status_code == 200
    assert r.json()["address"] == {"street": "55 Peachtree St", "unit": "Suite 4", "city": "Atlanta", "state": "GA", "zip": "30303"}
    assert api.patch("/account", {"address": None}, token=token).json()["address"] is None


def test_password_change_signs_out_old_tokens(api):
    token = api.customer()
    r = api.post("/account/password", {"currentPassword": "secret123", "newPassword": "newpass456"}, token=token)
    assert r.status_code == 200
    assert api.get("/account", token=token).status_code == 401
    assert api.get("/account", token=r.json()["token"]).status_code == 200
    assert api.post("/account/password", {"currentPassword": "wrong", "newPassword": "newpass789"}, token=r.json()["token"]).status_code == 400


def test_close_account(api):
    token = api.customer()
    assert api.delete("/account", {"password": "secret123"}, token=token).status_code == 200
    assert api.post("/auth/login", {"username": "cook@example.com", "password": "secret123"}).status_code == 401


def test_customer_orders_history_and_carts_are_private(api):
    alice = api.customer("alice@example.com")
    bob = api.customer("bob@example.com")
    placed = api.order({1: 1}, token=alice, email="alice@example.com")
    assert [o["orderNumber"] for o in api.get("/account/orders", token=alice).json()] == [placed["orderNumber"]]
    assert api.get("/account/orders", token=bob).json() == []
    assert api.get(f"/account/orders/{placed['orderNumber']}", token=bob).status_code == 404
    detail = api.get(f"/account/orders/{placed['orderNumber']}", token=alice).json()
    assert detail["invoice"]["deliveryFee"] == 14.99 and detail["lines"][0]["name"] == "Roma Tomatoes"
    # Alice's cart is hers alone.
    cart_id = api.cart({2: 1}, token=alice)
    assert api.get(f"/carts/{cart_id}", token=bob).status_code == 404
    assert api.get(f"/carts/{cart_id}").status_code == 404


def test_guest_cart_is_adopted_after_sign_in(api):
    cart_id = api.cart({2: 1})
    token = api.customer()
    assert api.get(f"/carts/{cart_id}", token=token).status_code == 200
    assert api.get(f"/carts/{cart_id}").status_code == 404  # now owned


def test_reorder_skips_unavailable_items(api, db):
    token = api.customer()
    placed = api.order({1: 3, 6: 2, 11: 8}, token=token)
    db.execute(text("UPDATE products SET stock_quantity = 0 WHERE id = 6"))
    db.execute(text("UPDATE products SET stock_quantity = 1 WHERE id = 1"))
    db.commit()
    r = api.post(f"/account/orders/{placed['orderNumber']}/reorder", token=token)
    assert r.status_code == 201
    body = r.json()
    lines = {l["productId"]: l["quantity"] for l in body["cart"]["lines"]}
    assert lines == {1: 1}  # salmon sold out by the first order, cheddar now 0
    reasons = {s["productId"]: s["reason"] for s in body["skipped"]}
    assert reasons == {1: "Only 1 of 3 available", 6: "Out of stock", 11: "Out of stock"}
    # The new cart can be checked out normally.
    r = api.post("/orders", api.checkout_body(body["cart"]["cartId"]), token=token)
    assert r.status_code == 201


def test_customer_cancel_restocks(api, db):
    token = api.customer()
    placed = api.order({1: 5}, token=token)
    assert db.get(Product, 1).stock_quantity == 55
    r = api.post(f"/account/orders/{placed['orderNumber']}/cancel", {"reason": "Ordered by mistake"}, token=token)
    assert r.status_code == 200 and r.json()["status"] == "Cancelled"
    db.expire_all()
    assert db.get(Product, 1).stock_quantity == 60
    assert api.post(f"/account/orders/{placed['orderNumber']}/cancel", {}, token=token).status_code == 409


def test_roles_are_enforced(api):
    customer = api.customer()
    driver = api.staff("driver", "drv")
    assert api.get("/driver/tickets", token=customer).status_code == 403
    assert api.get("/dispatch/board", token=driver).status_code == 403
    assert api.get("/admin/users", token=driver).status_code == 403
    assert api.get("/account", token=driver).status_code == 403
    assert api.get("/dispatch/board").status_code == 401
    assert api.get("/dispatch/board", token="garbage").status_code == 401
