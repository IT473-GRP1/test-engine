import io
import json

import boto3
from PIL import Image
from sqlalchemy import select

from app.models import EmailOutbox, Order, Product


def jpeg(size=(2000, 1500)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, (200, 120, 40)).save(buf, "JPEG")
    return buf.getvalue()


def setup_team(api, drivers=2):
    tokens = {f"driver{i}": api.staff("driver", f"driver{i}", f"Driver {i}") for i in range(1, drivers + 1)}
    tokens["dispatcher"] = api.staff("dispatcher", "dispatcher", "Dana Whitfield")
    return tokens


def board(api, token, day):
    return api.get("/dispatch/board", token=token, params={"day": day}).json()


def test_orders_wait_as_pending_without_drivers(api):
    placed = api.order({1: 1})
    assert placed["status"] == "Pending"


def test_new_orders_are_assigned_and_balanced(api):
    t = setup_team(api)
    day, start = api.first_window()
    numbers = [api.order({1: 1}, street=f"{100 + i} Oak St", day=day, start=start)["orderNumber"] for i in range(4)]
    b = board(api, t["dispatcher"], day)
    assert b["counts"]["Assigned"] == 4
    assert sorted(d["activeStops"] for d in b["drivers"]) == [2, 2]
    for d in b["drivers"]:
        positions = sorted(o["routePosition"] for o in b["orders"] if o["driverId"] == d["id"])
        assert positions == [1, 2]
    assert {o["orderNumber"] for o in b["orders"]} == set(numbers)


def test_driver_flow_and_rules(api, db):
    t = setup_team(api, drivers=1)
    day, start = api.first_window()
    number = api.order({1: 1}, day=day, start=start)["orderNumber"]
    tickets = api.get("/driver/tickets", token=t["driver1"], params={"day": day}).json()
    assert tickets["tickets"][0]["orderNumber"] == number and tickets["summary"]["stops"] == 1

    skip = api.patch(f"/orders/{number}/status", {"status": "Delivered"}, token=t["driver1"])
    assert skip.status_code == 400 and skip.json()["detail"] == "The next step for this order is Picked Up."
    for status in ("Picked Up", "Out for Delivery", "Delivered"):
        r = api.patch(f"/orders/{number}/status", {"status": status}, token=t["driver1"])
        assert r.status_code == 200 and r.json()["status"] == status
    assert db.scalars(select(Order)).one().delivered_at is not None

    bogus = api.patch(f"/orders/{number}/status", {"status": "Teleported"}, token=t["driver1"])
    assert bogus.status_code == 422


def test_driver_cannot_touch_someone_elses_order(api):
    t = setup_team(api, drivers=1)
    other = api.staff("driver", "other")
    number = api.order({1: 1})["orderNumber"]
    assert api.patch(f"/orders/{number}/status", {"status": "Picked Up"}, token=other).status_code == 403


def test_not_delivered_with_reason(api, db):
    t = setup_team(api, drivers=1)
    number = api.order({1: 1})["orderNumber"]
    too_early = api.post(f"/orders/{number}/not-delivered", {"reason": "refused"}, token=t["driver1"])
    assert too_early.status_code == 409
    api.patch(f"/orders/{number}/status", {"status": "Picked Up"}, token=t["driver1"])
    assert api.post(f"/orders/{number}/not-delivered", {"reason": "other"}, token=t["driver1"]).status_code == 400
    assert api.post(f"/orders/{number}/not-delivered", {"reason": "lost"}, token=t["driver1"]).status_code == 422
    r = api.post(f"/orders/{number}/not-delivered", {"reason": "business_closed", "note": "Gate locked at 2pm"}, token=t["driver1"])
    assert r.status_code == 200
    assert r.json()["status"] == "Not Delivered"
    assert r.json()["notDelivered"] == {"reason": "business_closed", "reasonLabel": "Business closed", "note": "Gate locked at 2pm"}
    kinds = [m.kind for m in db.scalars(select(EmailOutbox).order_by(EmailOutbox.id))]
    assert kinds == ["order_confirmation", "not_delivered"]
    track = api.get("/orders/track", params={"order_number": number, "email": "jane@example.com"}).json()
    assert track["notDelivered"]["reasonLabel"] == "Business closed"


def test_dispatcher_reschedules_and_cancels(api, db):
    t = setup_team(api, drivers=1)
    number = api.order({1: 4})["orderNumber"]
    api.patch(f"/orders/{number}/status", {"status": "Picked Up"}, token=t["driver1"])
    api.post(f"/orders/{number}/not-delivered", {"reason": "customer_unavailable"}, token=t["driver1"])
    new_day, new_start = api.first_window(index=1)
    r = api.post(f"/dispatch/orders/{number}/reschedule", {"deliveryDate": new_day, "windowStart": new_start}, token=t["dispatcher"])
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "Assigned" and r.json()["delivery"]["date"] == new_day and r.json()["notDelivered"] is None
    sunday_or_bad = api.post(f"/dispatch/orders/{number}/reschedule", {"deliveryDate": "2020-01-01", "windowStart": "10:00"}, token=t["dispatcher"])
    assert sunday_or_bad.status_code == 400
    r = api.post(f"/dispatch/orders/{number}/cancel", {"reason": "Customer asked"}, token=t["dispatcher"])
    assert r.json()["status"] == "Cancelled"
    assert db.get(Product, 1).stock_quantity == 60
    history = api.get(f"/dispatch/orders/{number}", token=t["dispatcher"]).json()["history"]
    assert [h["to"] for h in history] == ["Pending", "Assigned", "Picked Up", "Not Delivered", "Pending", "Assigned", "Cancelled"]


def test_manual_assignment_and_reoptimize(api):
    t = setup_team(api)
    day, start = api.first_window()
    numbers = [api.order({1: 1}, street=f"{i} Elm St", day=day, start=start)["orderNumber"] for i in range(1, 5)]
    drivers = {d["name"]: d["id"] for d in api.get("/dispatch/drivers", token=t["dispatcher"]).json()}
    for n in numbers:
        api.post(f"/dispatch/orders/{n}/assign", {"driverId": drivers["Driver 1"]}, token=t["dispatcher"])
    b = board(api, t["dispatcher"], day)
    assert {d["name"]: d["activeStops"] for d in b["drivers"]} == {"Driver 1": 4, "Driver 2": 0}
    assert api.post("/dispatch/reoptimize", token=t["dispatcher"], params={"day": day}).json() == {"ok": True}
    b = board(api, t["dispatcher"], day)
    assert sorted(d["activeStops"] for d in b["drivers"]) == [2, 2]


def test_deactivating_a_driver_hands_over_their_stops(api):
    t = setup_team(api)
    day, start = api.first_window()
    for i in range(4):
        api.order({1: 1}, street=f"{i + 1} Pine St", day=day, start=start)
    drivers = {d["name"]: d["id"] for d in api.get("/dispatch/drivers", token=t["dispatcher"]).json()}
    r = api.patch(f"/dispatch/drivers/{drivers['Driver 2']}", {"isActive": False}, token=t["dispatcher"])
    assert r.status_code == 200 and r.json()["isActive"] is False
    b = board(api, t["dispatcher"], day)
    assert {o["driverName"] for o in b["orders"]} == {"Driver 1"}
    assert api.get("/driver/tickets", token=t["driver2"]).status_code == 401  # signed out


def test_dispatcher_creates_driver(api):
    t = setup_team(api, drivers=0)
    body = {"username": "newbie", "email": "newbie@example.com", "fullName": "New Driver", "phone": "678-555-0111", "password": "drive1234"}
    assert api.post("/dispatch/drivers", body, token=t["dispatcher"]).status_code == 201
    assert api.post("/dispatch/drivers", body, token=t["dispatcher"]).status_code == 409
    assert api.post("/auth/login", {"username": "newbie", "password": "drive1234"}).json()["user"]["role"] == "driver"


def test_photo_upload_locally(api):
    t = setup_team(api, drivers=1)
    number = api.order({1: 1})["orderNumber"]
    for status in ("Picked Up", "Out for Delivery"):
        api.patch(f"/orders/{number}/status", {"status": status}, token=t["driver1"])
    bad = api.c.post(f"/api/orders/{number}/photos", files={"photo": ("x.jpg", b"not an image", "image/jpeg")}, headers=api.headers(t["driver1"]))
    assert bad.status_code == 400 and "JPEG, PNG or WebP" in bad.json()["detail"]
    r = api.c.post(f"/api/orders/{number}/photos", files={"photo": ("door.jpg", jpeg(), "image/jpeg")}, headers=api.headers(t["driver1"]))
    assert r.status_code == 201, r.text
    assert r.json()["status"] == "ready" and r.json()["url"].startswith("data:image/jpeg;base64,")
    api.patch(f"/orders/{number}/status", {"status": "Delivered"}, token=t["driver1"])
    track = api.get("/orders/track", params={"order_number": number, "email": "jane@example.com"}).json()
    assert track["photoUrl"].startswith("data:image/jpeg")


def test_photo_upload_to_s3_invokes_resize_lambda(api, monkeypatch):
    s3 = boto3.client("s3", region_name="us-east-2")
    s3.create_bucket(Bucket="delivery-bucket", CreateBucketConfiguration={"LocationConstraint": "us-east-2"})
    monkeypatch.setenv("PHOTO_BUCKET", "delivery-bucket")
    monkeypatch.setenv("PHOTO_RESIZE_FUNCTION", "photo-resize")
    from app import aws
    from app.config import get_settings

    get_settings.cache_clear()
    invocations = []

    class FakeLambda:
        def invoke(self, **kwargs):
            invocations.append(kwargs)
            return {"StatusCode": 202}

    real_client = aws.client
    monkeypatch.setattr("app.services.photos.client", lambda name: FakeLambda() if name == "lambda" else real_client(name))

    t = setup_team(api, drivers=1)
    number = api.order({1: 1})["orderNumber"]
    for status in ("Picked Up", "Out for Delivery"):
        api.patch(f"/orders/{number}/status", {"status": status}, token=t["driver1"])
    r = api.c.post(f"/api/orders/{number}/photos", files={"photo": ("door.png", jpeg(), "image/png")}, headers=api.headers(t["driver1"]))
    assert r.status_code == 201 and r.json()["status"] == "processing" and r.json()["url"] is None

    (call,) = invocations
    assert call["InvocationType"] == "Event"
    payload = json.loads(call["Payload"])
    assert payload["sourceKey"].startswith(f"tmp/proof-photos/{number}/") and payload["sourceKey"].endswith(".jpg")
    assert s3.get_object(Bucket="delivery-bucket", Key=payload["sourceKey"])["ContentType"] == "image/jpeg"

    # The Lambda writes the resized copy; the API then reports the photo as ready.
    s3.put_object(Bucket="delivery-bucket", Key=payload["destinationKey"], Body=b"resized")
    photos = api.get(f"/orders/{number}/photos", token=t["driver1"]).json()
    assert photos[0]["status"] == "ready" and "delivery-bucket" in photos[0]["url"]


def test_only_the_assigned_driver_uploads(api):
    t = setup_team(api, drivers=1)
    number = api.order({1: 1})["orderNumber"]
    r = api.c.post(f"/api/orders/{number}/photos", files={"photo": ("a.jpg", jpeg(), "image/jpeg")}, headers=api.headers(t["dispatcher"]))
    assert r.status_code == 403
    r = api.c.post(f"/api/orders/{number}/photos", files={"photo": ("a.jpg", jpeg(), "image/jpeg")}, headers=api.headers(t["driver1"]))
    assert r.status_code == 409  # not out for delivery yet


def test_admin_products_inventory_and_codes(api, db):
    admin = api.staff("admin", "boss")
    r = api.post("/admin/products", {"name": "Fresh Basil", "category": "Produce", "description": "Sweet basil bunches.", "unit": "1 lb case", "price": "12.50", "stockQuantity": 10}, token=admin)
    assert r.status_code == 201 and r.json()["id"] == 21 and r.json()["stockQuantity"] == 10
    assert api.post("/admin/products", {"name": "fresh basil", "category": "Produce", "description": "x", "unit": "1", "price": 1}, token=admin).status_code == 409
    assert api.post("/admin/products", {"name": "Bad", "category": "Produce", "description": "x", "unit": "1", "price": -1}, token=admin).status_code == 422
    r = api.post("/admin/products/12/stock", {"delta": 30, "reason": "Supplier delivery"}, token=admin)
    assert r.json()["stockQuantity"] == 30 and r.json()["inStock"] is True
    assert api.post("/admin/products/12/stock", {"delta": -31, "reason": "Count"}, token=admin).status_code == 409
    history = api.get("/admin/products/12/adjustments", token=admin).json()
    assert history[0]["delta"] == 30 and history[0]["reason"] == "Supplier delivery"
    api.patch("/admin/products/1", {"isActive": False}, token=admin)
    assert 1 not in [p["id"] for p in api.get("/products").json()]

    assert api.post("/admin/discount-codes", {"code": "BIG", "kind": "percent", "value": 150}, token=admin).status_code == 422
    assert api.post("/admin/discount-codes", {"code": "OK", "kind": "amount", "value": 5}, token=admin).status_code == 422  # too short
    r = api.post("/admin/discount-codes", {"code": "spring-sale", "kind": "percent", "value": 15, "minSubtotal": 100,
                                           "expiresAt": "2030-01-01T00:00:00Z"}, token=admin)
    assert r.status_code == 201 and r.json()["code"] == "SPRING-SALE"
    code_id = r.json()["id"]
    assert api.patch(f"/admin/discount-codes/{code_id}", {"isActive": False}, token=admin).json()["isActive"] is False


def test_admin_manages_staff(api):
    admin = api.staff("admin", "boss")
    r = api.post("/admin/users", {"role": "dispatcher", "username": "disp2", "email": "d2@example.com", "fullName": "Second Dispatcher", "password": "dispatch99"}, token=admin)
    assert r.status_code == 201
    assert api.post("/admin/users", {"role": "customer", "username": "c", "email": "c@example.com", "fullName": "Cust", "password": "secret123"}, token=admin).status_code == 422
    me = api.get("/auth/me", token=admin).json()
    assert api.patch(f"/admin/users/{me['id']}", {"isActive": False}, token=admin).status_code == 400
    assert api.patch(f"/admin/users/{r.json()['id']}", {"isActive": False}, token=admin).json()["isActive"] is False
    assert [u["username"] for u in api.get("/admin/users", params={"role": "dispatcher"}, token=admin).json()] == ["disp2"]


def test_photo_upload_reports_unavailable_when_resize_cannot_start(api, monkeypatch):
    from botocore.exceptions import ClientError

    from app.config import get_settings

    boto3.client("s3", region_name="us-east-2").create_bucket(
        Bucket="delivery-bucket", CreateBucketConfiguration={"LocationConstraint": "us-east-2"})
    monkeypatch.setenv("PHOTO_BUCKET", "delivery-bucket")
    monkeypatch.setenv("PHOTO_RESIZE_FUNCTION", "missing-function")
    get_settings.cache_clear()
    t = setup_team(api, drivers=1)
    number = api.order({1: 1})["orderNumber"]
    for status in ("Picked Up", "Out for Delivery"):
        api.patch(f"/orders/{number}/status", {"status": status}, token=t["driver1"])

    class BrokenLambda:
        def invoke(self, **kwargs):
            raise ClientError({"Error": {"Code": "ResourceNotFoundException", "Message": "no such function"}}, "Invoke")

    from app import aws
    real_client = aws.client
    monkeypatch.setattr("app.services.photos.client", lambda name: BrokenLambda() if name == "lambda" else real_client(name))
    r = api.c.post(f"/api/orders/{number}/photos", files={"photo": ("a.jpg", jpeg(), "image/jpeg")}, headers=api.headers(t["driver1"]))
    assert r.status_code == 503 and "try again" in r.json()["detail"]
    assert api.get(f"/orders/{number}/photos", token=t["driver1"]).json() == []
