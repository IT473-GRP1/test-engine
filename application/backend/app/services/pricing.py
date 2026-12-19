"""Invoice math: subtotal - discount = taxable; tax = 7% of taxable; total = taxable + tax + delivery fee.

The delivery fee is not taxed. All amounts are rounded half-up to the cent.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal

from app.config import get_settings
from app.errors import bad_request
from app.models import DiscountCode

CENT = Decimal("0.01")


def money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class Invoice:
    subtotal: Decimal
    discount_code: str | None
    discount_amount: Decimal
    taxable_amount: Decimal
    tax_rate: Decimal
    tax_amount: Decimal
    delivery_fee: Decimal
    total: Decimal


def check_discount(code: DiscountCode | None, subtotal: Decimal, now: datetime | None = None) -> None:
    """Raise a 400 explaining why a code can't be used on this order."""
    now = now or datetime.now(UTC)
    if code is None or not code.is_active:
        raise bad_request("That discount code isn't valid.")
    if code.starts_at and now < code.starts_at:
        raise bad_request("That discount code isn't active yet.")
    if code.expires_at and now >= code.expires_at:
        raise bad_request("That discount code has expired.")
    if code.max_uses is not None and code.times_used >= code.max_uses:
        raise bad_request("That discount code has been fully redeemed.")
    if subtotal < code.min_subtotal:
        raise bad_request(f"That discount code needs an order subtotal of at least ${code.min_subtotal:,.2f}.")


def discount_for(code: DiscountCode | None, subtotal: Decimal) -> Decimal:
    if code is None:
        return Decimal("0.00")
    if code.kind == "percent":
        amount = money(subtotal * code.value / Decimal(100))
    else:
        amount = money(code.value)
    return min(amount, subtotal)


def build_invoice(subtotal: Decimal, code: DiscountCode | None = None) -> Invoice:
    settings = get_settings()
    subtotal = money(subtotal)
    discount = discount_for(code, subtotal)
    taxable = subtotal - discount
    tax = money(taxable * settings.tax_rate)
    fee = money(settings.delivery_fee)
    return Invoice(
        subtotal=subtotal,
        discount_code=code.code if code else None,
        discount_amount=discount,
        taxable_amount=taxable,
        tax_rate=settings.tax_rate,
        tax_amount=tax,
        delivery_fee=fee,
        total=taxable + tax + fee,
    )
