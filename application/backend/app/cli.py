"""Command-line tasks.

  python -m app.cli migrate                 apply database migrations
  python -m app.cli seed-demo               demo staff accounts and discount codes (password123)
  python -m app.cli create-user ROLE USERNAME EMAIL "Full Name"   (prompts for a password)
  python -m app.cli send-emails             send queued emails now
"""

import argparse
import getpass
import sys
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from pydantic import ValidationError
from sqlalchemy import func, select

from app.config import get_settings
from app.db import new_session
from app.models import DiscountCode, User
from app.schemas.requests import StaffCreate
from app.security import hash_password
from app.services import email

DEMO_PASSWORD = "password123"
DEMO_STAFF = [
    ("driver", "driver1", "Marcus Johnson", "404-555-0101"),
    ("driver", "driver2", "Priya Patel", "404-555-0102"),
    ("driver", "driver3", "Luis Ramirez", "404-555-0103"),
    ("dispatcher", "dispatcher", "Dana Whitfield", "404-555-0104"),
    ("admin", "admin", "Avery Brooks", "404-555-0105"),
]
DEMO_CODES = [
    ("WELCOME10", "10% off your order", "percent", Decimal("10"), Decimal("0")),
    ("SAVE5", "$5 off orders of $50 or more", "amount", Decimal("5"), Decimal("50")),
]


def migrate() -> None:
    from alembic import command
    from alembic.config import Config

    command.upgrade(Config(str(Path(__file__).resolve().parent.parent / "alembic.ini")), "head")


def seed_demo() -> None:
    with new_session() as db:
        for role, username, name, phone in DEMO_STAFF:
            exists = db.scalars(select(User.id).where(func.lower(User.username) == username)).first()
            if not exists:
                db.add(User(
                    role=role, username=username, email=f"{username}@foodfast.example", full_name=name,
                    phone=phone, password_hash=hash_password(DEMO_PASSWORD),
                ))
                print(f"created {role} {username}")
        for code, description, kind, value, minimum in DEMO_CODES:
            if not db.scalars(select(DiscountCode.id).where(DiscountCode.code == code)).first():
                db.add(DiscountCode(
                    code=code, description=description, kind=kind, value=value, min_subtotal=minimum,
                    expires_at=datetime.now(UTC) + timedelta(days=365),
                ))
                print(f"created discount code {code}")
        db.commit()


def create_user(role: str, username: str, email_address: str, full_name: str) -> None:
    password = getpass.getpass("Password: ")
    if password != getpass.getpass("Repeat password: "):
        sys.exit("Passwords don't match")
    try:
        data = StaffCreate(role=role, username=username, email=email_address, full_name=full_name, password=password)
    except ValidationError as exc:
        sys.exit(str(exc))
    from app.services.users import create_staff

    with new_session() as db:
        create_staff(db, **data.model_dump())
        db.commit()
    print(f"created {role} {username}")


def create_cart_table() -> None:
    """Create the cart table at DYNAMODB_ENDPOINT_URL (local development only; AWS uses cs-testapp-dynamodb.yaml)."""
    settings = get_settings()
    if not settings.dynamodb_endpoint_url:
        raise SystemExit("DYNAMODB_ENDPOINT_URL is not set; in AWS the table comes from cs-testapp-dynamodb.yaml.")
    from app.aws import client

    ddb = client("dynamodb")
    if settings.cart_table_name in ddb.list_tables()["TableNames"]:
        print(f"{settings.cart_table_name} already exists")
        return
    ddb.create_table(
        TableName=settings.cart_table_name,
        KeySchema=[{"AttributeName": "cartID", "KeyType": "HASH"}, {"AttributeName": "itemID", "KeyType": "RANGE"}],
        AttributeDefinitions=[{"AttributeName": "cartID", "AttributeType": "S"}, {"AttributeName": "itemID", "AttributeType": "S"}],
        BillingMode="PAY_PER_REQUEST",
    )
    ddb.update_time_to_live(TableName=settings.cart_table_name,
                            TimeToLiveSpecification={"Enabled": True, "AttributeName": "expiresAt"})
    print(f"created {settings.cart_table_name}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("migrate")
    sub.add_parser("seed-demo")
    sub.add_parser("send-emails")
    sub.add_parser("create-cart-table")
    cu = sub.add_parser("create-user")
    cu.add_argument("role", choices=["driver", "dispatcher", "admin"])
    cu.add_argument("username")
    cu.add_argument("email")
    cu.add_argument("full_name")
    args = parser.parse_args(argv)

    if args.command == "migrate":
        migrate()
    elif args.command == "seed-demo":
        seed_demo()
    elif args.command == "send-emails":
        print(f"sent {email.send_due(limit=100)}")
    elif args.command == "create-cart-table":
        create_cart_table()
    elif args.command == "create-user":
        create_user(args.role, args.username, args.email, args.full_name)


if __name__ == "__main__":
    main()
