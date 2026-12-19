"""Base models and validated field types shared by every request and response.

Requests reject unknown fields, trim whitespace, and validate every field. Responses
use camelCase names (the front end's convention).
"""

import re
from datetime import time
from decimal import Decimal
from typing import Annotated

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, EmailStr, Field, PlainSerializer
from pydantic.alias_generators import to_camel

from app.constants import US_STATES


class RequestModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="forbid",
        str_strip_whitespace=True,
    )


class ResponseModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, from_attributes=True)


# Money goes out as a JSON number with two decimals (e.g. 28.5 -> 28.5, 14.99 -> 14.99).
MoneyOut = Annotated[Decimal, PlainSerializer(lambda v: float(round(v, 2)), return_type=float)]

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_ANGLE = re.compile(r"[<>]")


def _plain_text(max_len: int, *, allow_newlines: bool = False, min_len: int = 1):
    def check(value: str) -> str:
        if _CONTROL.search(value) or (not allow_newlines and ("\n" in value or "\r" in value)):
            raise ValueError("contains characters that aren't allowed")
        if _ANGLE.search(value):
            raise ValueError("can't contain < or >")
        if len(value) < min_len:
            raise ValueError(f"must be at least {min_len} characters")
        if len(value) > max_len:
            raise ValueError(f"must be at most {max_len} characters")
        return value

    return AfterValidator(check)


def _require_letter(value: str) -> str:
    if not re.search(r"[A-Za-z]", value):
        raise ValueError("must contain a letter")
    return value


def _normalize_phone(value: str) -> str:
    if not isinstance(value, str):
        raise ValueError("must be a phone number")
    if not re.fullmatch(r"[0-9()+.\- ]{10,20}", value.strip()):
        raise ValueError("must be a 10-digit US phone number, like 404-555-0100")
    digits = re.sub(r"\D", "", value)
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    if len(digits) != 10 or digits[0] in "01" or digits[3] in "01":
        raise ValueError("must be a 10-digit US phone number, like 404-555-0100")
    return f"{digits[:3]}-{digits[3:6]}-{digits[6:]}"


def _street(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9 .,#'/\-]{3,120}", value):
        raise ValueError("may only contain letters, numbers, spaces and . , # ' / -")
    if not (re.search(r"\d", value) and re.search(r"[A-Za-z]", value)):
        raise ValueError("must include a street number and name, like 123 Main St")
    return value


def _unit(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9 .,#'/\-]{1,40}", value):
        raise ValueError("may only contain letters, numbers, spaces and . , # ' / -")
    return value


def _city(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z][A-Za-z .'\-]{1,59}", value):
        raise ValueError("must be 2-60 letters (spaces, periods, apostrophes and hyphens allowed)")
    return value


def _state(value: str) -> str:
    value = value.upper()
    if value not in US_STATES:
        raise ValueError("must be a two-letter US state code, like GA")
    return value


def _password(value: str) -> str:
    if not 8 <= len(value) <= 128:
        raise ValueError("must be 8-128 characters")
    if not (re.search(r"[A-Za-z]", value) and re.search(r"\d", value)):
        raise ValueError("must contain at least one letter and one number")
    return value


def _discount_code(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9\-]{3,32}", value):
        raise ValueError("must be 3-32 letters, numbers or hyphens")
    return value.upper()


def _window_start(value) -> time:
    if isinstance(value, time):
        parsed = value
    elif isinstance(value, str) and re.fullmatch(r"\d{2}:\d{2}", value):
        parsed = time(int(value[:2]), int(value[3:]))
    else:
        raise ValueError("must be a time like 09:00")
    if parsed.minute or parsed.second:
        raise ValueError("must start on the hour, like 09:00")
    return parsed


def _strip_str(value):
    return value.strip() if isinstance(value, str) else value


PersonName = Annotated[str, _plain_text(100, min_len=2), AfterValidator(_require_letter)]
Phone = Annotated[str, BeforeValidator(_normalize_phone)]
Email = Annotated[EmailStr, Field(max_length=254), AfterValidator(lambda v: v.lower())]
Street = Annotated[str, AfterValidator(_street)]
Unit = Annotated[str, AfterValidator(_unit)]
City = Annotated[str, AfterValidator(_city)]
State = Annotated[str, AfterValidator(_state)]
Zip = Annotated[str, Field(pattern=r"^\d{5}(-\d{4})?$")]
Notes = Annotated[str, _plain_text(500, allow_newlines=True, min_len=0)]
Password = Annotated[str, AfterValidator(_password)]
Username = Annotated[str, Field(pattern=r"^[A-Za-z0-9_.\-]{3,40}$")]
DiscountCodeStr = Annotated[str, BeforeValidator(_strip_str), AfterValidator(_discount_code)]
WindowStart = Annotated[time, BeforeValidator(_window_start)]
Quantity = Annotated[int, Field(strict=True, ge=0, le=99)]
CART_ID_PATTERN = r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
CartId = Annotated[str, Field(pattern=CART_ID_PATTERN)]
OrderNumber = Annotated[str, BeforeValidator(_strip_str), Field(pattern=r"^[Ff][Ff]-\d{5,10}$"), AfterValidator(str.upper)]
ShortText = Annotated[str, _plain_text(200)]


class Address(RequestModel):
    street: Street
    unit: Unit | None = None
    city: City
    state: State
    zip: Zip


class AddressOut(ResponseModel):
    street: str
    unit: str | None
    city: str
    state: str
    zip: str


class Ok(ResponseModel):
    ok: bool = True
