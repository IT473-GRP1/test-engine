"""Test setup: a throwaway PostgreSQL (pgserver binaries), the real Alembic migrations,
and moto in place of DynamoDB, S3 and SES. Each test starts from a clean database
containing only the 20 seeded products."""

import os
import shutil
import socket
import subprocess
import tempfile
from datetime import date
from pathlib import Path

import boto3
import pytest

ROOT = Path(__file__).resolve().parent.parent
JWT = "test-secret-" + "x" * 40


def _pg_bin() -> Path:
    found = sorted(ROOT.glob(".tools/pg/lib/python3*/site-packages/pgserver/pginstall/bin"))
    if not found:
        pytest.exit("Postgres binaries not found: run scripts/setup-dev.sh", returncode=2)
    return found[0]


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="session", autouse=True)
def postgres():
    bin_dir = _pg_bin()
    data = Path(tempfile.mkdtemp(prefix="foodfast-pg-"))
    port = _free_port()
    subprocess.run([bin_dir / "initdb", "-D", data, "-U", "postgres", "-A", "trust", "-E", "UTF8"], check=True, capture_output=True)
    subprocess.run(
        [bin_dir / "pg_ctl", "-D", data, "-o", f"-p {port} -k {data} -c listen_addresses=localhost -c fsync=off",
         "-l", data / "log", "-w", "start"],
        check=True, capture_output=True,
    )
    subprocess.run([bin_dir / "createdb", "-h", "localhost", "-p", str(port), "-U", "postgres", "foodfast_test"], check=True)
    os.environ.update(
        FOODFAST_ENV_FILE="",
        DATABASE_URL=f"postgresql+psycopg://postgres@localhost:{port}/foodfast_test",
        JWT_SECRET=JWT,
        EMAIL_BACKEND="log",
        EMAIL_WORKER_INTERVAL_SECONDS="0",
        AWS_ACCESS_KEY_ID="testing",
        AWS_SECRET_ACCESS_KEY="testing",
        AWS_SESSION_TOKEN="testing",
        AWS_DEFAULT_REGION="us-east-2",
        CART_TABLE_NAME="test-carts",
        APP_BASE_URL="https://shop.example",
        PHOTO_LOCAL_DIR=str(data / "photos"),
    )
    for key in ("PHOTO_BUCKET", "PHOTO_RESIZE_FUNCTION", "DYNAMODB_ENDPOINT_URL", "DB_HOST", "DB_SECRET_ARN", "JWT_SECRET_ARN"):
        os.environ.pop(key, None)
    from app.cli import migrate

    migrate()
    yield
    from app.db import get_engine

    get_engine().dispose()
    subprocess.run([bin_dir / "pg_ctl", "-D", data, "stop", "-m", "immediate"], capture_output=True)
    shutil.rmtree(data, ignore_errors=True)


@pytest.fixture(autouse=True)
def aws():
    from moto import mock_aws

    from app import aws as aws_module

    with mock_aws():
        aws_module.reset_clients()
        boto3.client("dynamodb", region_name="us-east-2").create_table(
            TableName="test-carts",
            KeySchema=[{"AttributeName": "cartID", "KeyType": "HASH"}, {"AttributeName": "itemID", "KeyType": "RANGE"}],
            AttributeDefinitions=[{"AttributeName": "cartID", "AttributeType": "S"}, {"AttributeName": "itemID", "AttributeType": "S"}],
            BillingMode="PAY_PER_REQUEST",
        )
        yield
        aws_module.reset_clients()


@pytest.fixture(autouse=True)
def clean_db(postgres):
    """Empty every table, then reload the seeded products with ids 1-20."""
    from sqlalchemy import text

    from app import ratelimit
    from app.config import get_settings
    from app.db import get_engine

    get_settings.cache_clear()
    ratelimit.reset()
    seed = _seed_module()
    with get_engine().begin() as conn:
        conn.execute(text(
            "TRUNCATE email_outbox, delivery_photos, order_events, order_lines, inventory_adjustments, "
            "orders, discount_codes, users, products RESTART IDENTITY CASCADE"
        ))
        for name, category, emoji, unit, price, stock, description in seed.PRODUCTS:
            conn.execute(
                text("INSERT INTO products (name, category, emoji, unit, price, stock_quantity, description) "
                     "VALUES (:n, :c, :e, :u, :p, :s, :d)"),
                {"n": name, "c": category, "e": emoji, "u": unit, "p": price, "s": stock, "d": description},
            )
    yield
    get_settings.cache_clear()


def _seed_module():
    import importlib.util

    path = ROOT / "migrations" / "versions" / "0002_seed_products.py"
    spec = importlib.util.spec_from_file_location("seed_products", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def client():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture
def db():
    from app.db import new_session

    with new_session() as session:
        yield session


# ---------------------------------------------------------------- helpers


class Api:
    """Small wrapper so tests read like the front end's calls."""

    def __init__(self, client):
        self.c = client

    def headers(self, token):
        return {"Authorization": f"Bearer {token}"} if token else {}

    def get(self, path, token=None, **kw):
        return self.c.get("/api" + path, headers=self.headers(token), **kw)

    def post(self, path, json=None, token=None, **kw):
        return self.c.post("/api" + path, json=json, headers=self.headers(token), **kw)

    def put(self, path, json=None, token=None):
        return self.c.put("/api" + path, json=json, headers=self.headers(token))

    def patch(self, path, json=None, token=None):
        return self.c.patch("/api" + path, json=json, headers=self.headers(token))

    def delete(self, path, json=None, token=None):
        return self.c.request("DELETE", "/api" + path, json=json, headers=self.headers(token))

    # -- users
    def staff(self, role, username, name="Test Person"):
        from app.db import new_session
        from app.services.users import create_staff

        with new_session() as s:
            create_staff(s, role=role, username=username, email=f"{username}@example.com", full_name=name, phone=None, password="password123")
            s.commit()
        return self.login(username)

    def login(self, username, password="password123"):
        r = self.post("/auth/login", {"username": username, "password": password})
        assert r.status_code == 200, r.text
        return r.json()["token"]

    def customer(self, email="cook@example.com"):
        r = self.post("/auth/signup", {"fullName": "Casey Cook", "email": email, "phone": "404-555-0199", "password": "secret123"})
        assert r.status_code == 201, r.text
        return r.json()["token"]

    # -- shopping
    def cart(self, items, token=None):
        r = self.post("/carts", token=token)
        assert r.status_code == 201, r.text
        cart_id = r.json()["cartId"]
        for product_id, qty in items.items():
            r = self.post(f"/carts/{cart_id}/items", {"productId": product_id, "quantity": qty}, token=token)
            assert r.status_code == 200, r.text
        return cart_id

    def first_window(self, index=0):
        days = self.get("/delivery-windows").json()
        day = days[index]
        return day["date"], day["windows"][0]["start"]

    def checkout_body(self, cart_id, *, email="jane@example.com", street="123 Main St", discount=None, day=None, start=None):
        if day is None:
            day, start = self.first_window()
        body = {
            "cartId": cart_id,
            "customer": {"name": "Jane Chef", "email": email, "phone": "(404) 555-0100"},
            "address": {"street": street, "city": "Atlanta", "state": "GA", "zip": "30303"},
            "notes": "Rear loading dock",
            "deliveryDate": day,
            "windowStart": start,
        }
        if discount:
            body["discountCode"] = discount
        return body

    def order(self, items=None, token=None, **kw):
        cart_id = self.cart(items or {1: 2}, token=token)
        r = self.post("/orders", self.checkout_body(cart_id, **kw), token=token)
        assert r.status_code == 201, r.text
        return r.json()


@pytest.fixture
def api(client):
    return Api(client)


def iso(d: date) -> str:
    return d.isoformat()
