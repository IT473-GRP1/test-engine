from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal

import pytest

from app.errors import ApiError
from app.models import DiscountCode
from app.services.pricing import build_invoice, check_discount
from app.services.slots import available_windows, validate_window

D = Decimal


def code(kind="percent", value="10", **kw):
    return DiscountCode(code="TEST", kind=kind, value=D(value), min_subtotal=D(kw.pop("min_subtotal", "0")),
                        times_used=kw.pop("times_used", 0), is_active=kw.pop("is_active", True), **kw)


def test_invoice_without_discount():
    inv = build_invoice(D("100.00"))
    assert (inv.subtotal, inv.discount_amount, inv.tax_amount, inv.delivery_fee, inv.total) == (
        D("100.00"), D("0.00"), D("7.00"), D("14.99"), D("121.99"))


def test_discount_is_taken_before_tax_and_fee_is_not_taxed():
    inv = build_invoice(D("200.00"), code("percent", "10"))
    assert inv.discount_amount == D("20.00")
    assert inv.taxable_amount == D("180.00")
    assert inv.tax_amount == D("12.60")
    assert inv.total == D("180.00") + D("12.60") + D("14.99")


def test_amount_discount_never_exceeds_subtotal():
    inv = build_invoice(D("3.00"), code("amount", "5"))
    assert inv.discount_amount == D("3.00")
    assert inv.tax_amount == D("0.00")
    assert inv.total == D("14.99")


def test_tax_rounds_half_up():
    assert build_invoice(D("0.50")).tax_amount == D("0.04")  # 0.035 -> 0.04


@pytest.mark.parametrize(
    ("discount", "message"),
    [
        (code(is_active=False), "isn't valid"),
        (code(expires_at=datetime.now(UTC) - timedelta(days=1)), "expired"),
        (code(starts_at=datetime.now(UTC) + timedelta(days=1)), "isn't active yet"),
        (code(max_uses=1, times_used=1), "fully redeemed"),
        (code(min_subtotal="500"), "at least $500.00"),
    ],
)
def test_discount_rules(discount, message):
    with pytest.raises(ApiError) as err:
        check_discount(discount, D("100"))
    assert message in err.value.detail


# A Wednesday morning in New York (EST, UTC-5).
WED_8AM = datetime(2026, 12, 16, 13, 0, tzinfo=UTC)


def test_windows_start_two_hours_out_and_skip_sundays():
    days = dict(available_windows(WED_8AM))
    assert days[date(2026, 12, 16)][0] == time(10)  # 8:00 + 2h
    assert days[date(2026, 12, 16)][-1] == time(18)
    assert date(2026, 12, 20) not in days  # Sunday
    assert max(days) == date(2026, 12, 30)  # 14 days out


@pytest.mark.parametrize(
    ("day", "start", "message"),
    [
        (date(2026, 12, 20), time(10), "Monday through Saturday"),
        (date(2026, 12, 17), time(8), "between 9:00 AM and 6:00 PM"),
        (date(2026, 12, 17), time(19), "between 9:00 AM and 6:00 PM"),
        (date(2026, 12, 16), time(9), "too soon"),
        (date(2026, 12, 31), time(10), "within the next 14 days"),
    ],
)
def test_invalid_windows(day, start, message):
    with pytest.raises(ApiError) as err:
        validate_window(day, start, WED_8AM)
    assert message in err.value.detail


def test_valid_window_is_one_hour():
    assert validate_window(date(2026, 12, 19), time(18), WED_8AM) == (time(18), time(19))  # Saturday 6-7 PM
