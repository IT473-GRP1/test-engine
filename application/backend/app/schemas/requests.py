"""Request bodies. Field names arrive in camelCase (e.g. fullName), and every field is validated."""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import AfterValidator, AnyHttpUrl, Field, model_validator

from app.constants import NOT_DELIVERED_REASONS, ORDER_STATUSES
from app.schemas.common import (
    Address,
    CartId,
    DiscountCodeStr,
    Email,
    Notes,
    Password,
    PersonName,
    Phone,
    Quantity,
    RequestModel,
    ShortText,
    Username,
    WindowStart,
    _plain_text,
)

ProductId = Annotated[int, Field(strict=True, ge=1, le=2**53)]
UserId = Annotated[int, Field(strict=True, ge=1, le=2**53)]
Price = Annotated[Decimal, Field(gt=0, le=100000, max_digits=8, decimal_places=2)]
NonNegativeMoney = Annotated[Decimal, Field(ge=0, le=100000, max_digits=8, decimal_places=2)]
SecretInput = Annotated[str, Field(min_length=1, max_length=128)]


def _aware(value: datetime | None) -> datetime | None:
    if value is not None and value.tzinfo is None:
        raise ValueError("must include a time zone, like 2026-12-31T23:59:00-05:00")
    return value


AwareDatetime = Annotated[datetime, AfterValidator(_aware)]


# ---------------------------------------------------------------- auth and account


class SignupRequest(RequestModel):
    full_name: PersonName
    email: Email
    phone: Phone
    password: Password


class LoginRequest(RequestModel):
    username: Annotated[str, Field(min_length=3, max_length=254)]  # username (staff) or email (customers)
    password: SecretInput


class AccountUpdate(RequestModel):
    full_name: PersonName | None = None
    email: Email | None = None
    phone: Phone | None = None
    address: Address | None = None  # send null to remove the saved address


class PasswordChange(RequestModel):
    current_password: SecretInput
    new_password: Password


class PasswordConfirm(RequestModel):
    password: SecretInput


# ---------------------------------------------------------------- carts and checkout


class CartItemAdd(RequestModel):
    product_id: ProductId
    quantity: Annotated[Quantity, Field(ge=1)] = 1


class CartItemSet(RequestModel):
    quantity: Quantity  # 0 removes the item


class QuoteRequest(RequestModel):
    cart_id: CartId
    discount_code: DiscountCodeStr | None = None


class CustomerInfo(RequestModel):
    name: PersonName
    email: Email
    phone: Phone


class CheckoutRequestBody(RequestModel):
    cart_id: CartId
    customer: CustomerInfo
    address: Address
    notes: Notes = ""
    delivery_date: date
    window_start: WindowStart
    discount_code: DiscountCodeStr | None = None


# ---------------------------------------------------------------- deliveries


def _known_status(value: str) -> str:
    if value not in ORDER_STATUSES:
        raise ValueError("must be one of: " + ", ".join(ORDER_STATUSES))
    return value


class StatusUpdate(RequestModel):
    status: Annotated[str, AfterValidator(_known_status)]


class NotDeliveredRequest(RequestModel):
    reason: Literal[tuple(NOT_DELIVERED_REASONS)]  # type: ignore[valid-type]
    note: Annotated[str, _plain_text(500, allow_newlines=True)] | None = None


class RescheduleRequest(RequestModel):
    delivery_date: date
    window_start: WindowStart


class CancelRequest(RequestModel):
    reason: ShortText = "Cancelled"


class AssignRequest(RequestModel):
    driver_id: UserId | None


# ---------------------------------------------------------------- staff


class StaffCreate(RequestModel):
    role: Literal["driver", "dispatcher", "admin"]
    username: Username
    email: Email
    full_name: PersonName
    phone: Phone | None = None
    password: Password


class DriverCreate(RequestModel):
    username: Username
    email: Email
    full_name: PersonName
    phone: Phone | None = None
    password: Password


class StaffUpdate(RequestModel):
    full_name: PersonName | None = None
    email: Email | None = None
    phone: Phone | None = None
    is_active: bool | None = None
    password: Password | None = None


# ---------------------------------------------------------------- products and inventory

Category = Annotated[str, Field(pattern=r"^[A-Za-z][A-Za-z &\-]{1,39}$")]
Unit = Annotated[str, _plain_text(40)]
Description = Annotated[str, _plain_text(500)]
ProductName = Annotated[str, _plain_text(100, min_len=2)]
Emoji = Annotated[str, Field(min_length=1, max_length=16)]


class ProductCreate(RequestModel):
    name: ProductName
    category: Category
    description: Description
    unit: Unit
    price: Price
    emoji: Emoji | None = None
    image_url: AnyHttpUrl | None = None
    stock_quantity: Annotated[int, Field(strict=True, ge=0, le=1_000_000)] = 0
    is_active: bool = True


class ProductUpdate(RequestModel):
    name: ProductName | None = None
    category: Category | None = None
    description: Description | None = None
    unit: Unit | None = None
    price: Price | None = None
    emoji: Emoji | None = None
    image_url: AnyHttpUrl | None = None
    is_active: bool | None = None


class StockAdjust(RequestModel):
    delta: Annotated[int, Field(strict=True, ge=-1_000_000, le=1_000_000)]
    reason: ShortText

    @model_validator(mode="after")
    def _nonzero(self) -> Self:
        if self.delta == 0:
            raise ValueError("delta can't be 0")
        return self


# ---------------------------------------------------------------- discount codes


class _DiscountRules(RequestModel):
    @model_validator(mode="after")
    def _check(self) -> Self:
        kind, value = getattr(self, "kind", None), getattr(self, "value", None)
        if kind == "percent" and value is not None and value > 100:
            raise ValueError("a percent discount can't be more than 100")
        starts, expires = getattr(self, "starts_at", None), getattr(self, "expires_at", None)
        if starts and expires and expires <= starts:
            raise ValueError("expiresAt must be after startsAt")
        return self


class DiscountCreate(_DiscountRules):
    code: DiscountCodeStr
    description: Annotated[str, _plain_text(200, min_len=0)] = ""
    kind: Literal["percent", "amount"]
    value: Price
    min_subtotal: NonNegativeMoney = Decimal("0")
    starts_at: AwareDatetime | None = None
    expires_at: AwareDatetime | None = None
    max_uses: Annotated[int, Field(strict=True, ge=1, le=1_000_000)] | None = None
    is_active: bool = True


class DiscountUpdate(_DiscountRules):
    description: Annotated[str, _plain_text(200, min_len=0)] | None = None
    kind: Literal["percent", "amount"] | None = None
    value: Price | None = None
    min_subtotal: NonNegativeMoney | None = None
    starts_at: AwareDatetime | None = None
    expires_at: AwareDatetime | None = None
    max_uses: Annotated[int, Field(strict=True, ge=1, le=1_000_000)] | None = None
    is_active: bool | None = None
