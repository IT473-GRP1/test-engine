"""PostgreSQL tables. Every primary key is an integer identity column assigned by the database.

The schema itself is created by the Alembic migrations in migrations/versions/.
"""

from datetime import date, datetime, time
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Double,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    Time,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from app.constants import DISCOUNT_KINDS, ORDER_STATUSES, ROLES


def _in(column: str, values) -> str:
    quoted = ", ".join("'" + v.replace("'", "''") + "'" for v in values)
    return f"{column} IN ({quoted})"


Money = Numeric(10, 2)


class Base(DeclarativeBase):
    pass


def _pk() -> Mapped[int]:
    return mapped_column(BigInteger, Identity(always=True), primary_key=True)


def _created() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


def _updated() -> Mapped[datetime]:
    return mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(_in("role", ROLES), name="ck_users_role"),
        # Staff sign in with a username; customers sign in with their email.
        CheckConstraint("role = 'customer' OR username IS NOT NULL", name="ck_users_staff_username"),
        Index("uq_users_email_lower", text("lower(email)"), unique=True),
        Index("uq_users_username_lower", text("lower(username)"), unique=True),
    )

    id: Mapped[int] = _pk()
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    username: Mapped[str | None] = mapped_column(String(40))
    email: Mapped[str] = mapped_column(String(254), nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    full_name: Mapped[str] = mapped_column(String(100), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(20))
    # Customers' saved delivery address
    street: Mapped[str | None] = mapped_column(String(120))
    unit: Mapped[str | None] = mapped_column(String(40))
    city: Mapped[str | None] = mapped_column(String(60))
    state: Mapped[str | None] = mapped_column(String(2))
    zip: Mapped[str | None] = mapped_column(String(10))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    # Bumped on password change or deactivation; tokens carry it, so old tokens stop working.
    token_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _updated()


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("price > 0", name="ck_products_price_positive"),
        CheckConstraint("stock_quantity >= 0", name="ck_products_stock_nonnegative"),
        Index("uq_products_name_lower", text("lower(name)"), unique=True),
    )

    id: Mapped[int] = _pk()
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    description: Mapped[str] = mapped_column(String(500), nullable=False)
    unit: Mapped[str] = mapped_column(String(40), nullable=False)
    price: Mapped[Decimal] = mapped_column(Money, nullable=False)
    emoji: Mapped[str | None] = mapped_column(String(16))
    image_url: Mapped[str | None] = mapped_column(String(500))
    stock_quantity: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _updated()


class InventoryAdjustment(Base):
    """Audit log of every stock change: orders, cancellations, and manual adjustments."""

    __tablename__ = "inventory_adjustments"
    __table_args__ = (CheckConstraint("delta <> 0", name="ck_inventory_delta_nonzero"),)

    id: Mapped[int] = _pk()
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), nullable=False, index=True)
    delta: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String(200), nullable=False)
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id"))
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = _created()


class DiscountCode(Base):
    __tablename__ = "discount_codes"
    __table_args__ = (
        CheckConstraint(_in("kind", DISCOUNT_KINDS), name="ck_discount_kind"),
        CheckConstraint("value > 0", name="ck_discount_value_positive"),
        CheckConstraint("kind <> 'percent' OR value <= 100", name="ck_discount_percent_max"),
        CheckConstraint("min_subtotal >= 0", name="ck_discount_min_subtotal"),
        CheckConstraint("max_uses IS NULL OR max_uses > 0", name="ck_discount_max_uses"),
        CheckConstraint("times_used >= 0", name="ck_discount_times_used"),
        UniqueConstraint("code", name="uq_discount_codes_code"),
    )

    id: Mapped[int] = _pk()
    code: Mapped[str] = mapped_column(String(32), nullable=False)  # stored upper-case
    description: Mapped[str] = mapped_column(String(200), nullable=False, server_default="")
    kind: Mapped[str] = mapped_column(String(10), nullable=False)
    value: Mapped[Decimal] = mapped_column(Money, nullable=False)
    min_subtotal: Mapped[Decimal] = mapped_column(Money, nullable=False, server_default=text("0"))
    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    max_uses: Mapped[int | None] = mapped_column(Integer)
    times_used: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _updated()


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint(_in("status", ORDER_STATUSES), name="ck_orders_status"),
        # One order per cart: a cart can never become two completed orders.
        UniqueConstraint("cart_id", name="uq_orders_cart_id"),
        UniqueConstraint("order_number", name="uq_orders_order_number"),
        CheckConstraint("subtotal >= 0 AND discount_amount >= 0 AND tax_amount >= 0", name="ck_orders_amounts"),
        CheckConstraint("total = subtotal - discount_amount + tax_amount + delivery_fee", name="ck_orders_total"),
        CheckConstraint("window_end > window_start", name="ck_orders_window"),
        Index("ix_orders_delivery_date_status", "delivery_date", "status"),
        Index("ix_orders_driver_status", "driver_id", "status"),
        Index("ix_orders_email_lower", text("lower(customer_email)")),
    )

    id: Mapped[int] = _pk()
    # FF-01006: derived from the id after insert, so it is never reused.
    order_number: Mapped[str | None] = mapped_column(String(20))
    cart_id: Mapped[str] = mapped_column(String(36), nullable=False)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)  # null = guest
    customer_name: Mapped[str] = mapped_column(String(100), nullable=False)
    customer_email: Mapped[str] = mapped_column(String(254), nullable=False)
    customer_phone: Mapped[str] = mapped_column(String(20), nullable=False)
    street: Mapped[str] = mapped_column(String(120), nullable=False)
    unit: Mapped[str | None] = mapped_column(String(40))
    city: Mapped[str] = mapped_column(String(60), nullable=False)
    state: Mapped[str] = mapped_column(String(2), nullable=False)
    zip: Mapped[str] = mapped_column(String(10), nullable=False)
    notes: Mapped[str] = mapped_column(String(500), nullable=False, server_default="")
    lat: Mapped[float] = mapped_column(Double, nullable=False)
    lng: Mapped[float] = mapped_column(Double, nullable=False)
    delivery_date: Mapped[date] = mapped_column(Date, nullable=False)
    window_start: Mapped[time] = mapped_column(Time, nullable=False)
    window_end: Mapped[time] = mapped_column(Time, nullable=False)
    subtotal: Mapped[Decimal] = mapped_column(Money, nullable=False)
    discount_code_id: Mapped[int | None] = mapped_column(ForeignKey("discount_codes.id"))
    discount_code: Mapped[str | None] = mapped_column(String(32))
    discount_amount: Mapped[Decimal] = mapped_column(Money, nullable=False, server_default=text("0"))
    tax_rate: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False)
    tax_amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    delivery_fee: Mapped[Decimal] = mapped_column(Money, nullable=False)
    total: Mapped[Decimal] = mapped_column(Money, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="Pending")
    driver_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    route_position: Mapped[int | None] = mapped_column(Integer)
    not_delivered_reason: Mapped[str | None] = mapped_column(String(40))
    not_delivered_note: Mapped[str | None] = mapped_column(String(500))
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _updated()

    lines: Mapped[list["OrderLine"]] = relationship(
        back_populates="order", order_by="OrderLine.id", cascade="all, delete-orphan"
    )
    driver: Mapped[User | None] = relationship(foreign_keys=[driver_id])
    photos: Mapped[list["DeliveryPhoto"]] = relationship(order_by="DeliveryPhoto.id")

    @property
    def address(self) -> str:
        street = f"{self.street}, {self.unit}" if self.unit else self.street
        return f"{street}, {self.city}, {self.state} {self.zip}"


class OrderLine(Base):
    __tablename__ = "order_lines"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_order_lines_quantity"),
        CheckConstraint("unit_price > 0", name="ck_order_lines_price"),
        UniqueConstraint("order_id", "product_id", name="uq_order_lines_product"),
    )

    id: Mapped[int] = _pk()
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), nullable=False)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), nullable=False)
    # Copied from the product at order time, so later price or name changes don't alter invoices.
    product_name: Mapped[str] = mapped_column(String(100), nullable=False)
    unit: Mapped[str] = mapped_column(String(40), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Money, nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Money, nullable=False)

    order: Mapped[Order] = relationship(back_populates="lines")


class OrderEvent(Base):
    """Status history: who changed an order, when, and why."""

    __tablename__ = "order_events"

    id: Mapped[int] = _pk()
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True)
    from_status: Mapped[str | None] = mapped_column(String(20))
    to_status: Mapped[str] = mapped_column(String(20), nullable=False)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    note: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = _created()


class DeliveryPhoto(Base):
    """Proof-of-delivery photo. The original is resized by the photo-resize Lambda function."""

    __tablename__ = "delivery_photos"
    __table_args__ = (
        CheckConstraint(_in("status", ("processing", "ready", "failed")), name="ck_delivery_photos_status"),
    )

    id: Mapped[int] = _pk()
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True)
    uploaded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    original_key: Mapped[str] = mapped_column(String(300), nullable=False)
    resized_key: Mapped[str] = mapped_column(String(300), nullable=False)
    content_type: Mapped[str] = mapped_column(String(40), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="processing")
    created_at: Mapped[datetime] = _created()
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class EmailOutbox(Base):
    """Emails waiting to be sent. Written in the same transaction as the order, then sent
    by a background worker, so a mail outage never loses or blocks an order."""

    __tablename__ = "email_outbox"
    __table_args__ = (
        CheckConstraint(_in("status", ("pending", "sent", "failed")), name="ck_email_outbox_status"),
        Index("ix_email_outbox_pending", "status", "next_attempt_at"),
    )

    id: Mapped[int] = _pk()
    kind: Mapped[str] = mapped_column(String(40), nullable=False)
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id", ondelete="SET NULL"))
    to_address: Mapped[str] = mapped_column(String(254), nullable=False)
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    body_text: Mapped[str] = mapped_column(Text, nullable=False)
    body_html: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="pending")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    last_error: Mapped[str | None] = mapped_column(Text)
    provider_message_id: Mapped[str | None] = mapped_column(String(200))
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    created_at: Mapped[datetime] = _created()
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
