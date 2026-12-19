"""Error responses. Every error body is {"detail": "Human readable message"} (the front end
shows detail as-is). Validation errors add "errors": [{"field", "message"}] per field."""

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


class ApiError(HTTPException):
    def __init__(self, status_code: int, detail: str, headers: dict | None = None):
        super().__init__(status_code=status_code, detail=detail, headers=headers)


def not_found(what: str = "Not found") -> ApiError:
    return ApiError(404, what)


def conflict(message: str) -> ApiError:
    return ApiError(409, message)


def bad_request(message: str) -> ApiError:
    return ApiError(400, message)


def forbidden(message: str = "You don't have permission to do that") -> ApiError:
    return ApiError(403, message)


_FIELD_LABELS = {
    "zip": "ZIP code",
    "cartId": "Cart",
    "windowStart": "Delivery window",
    "deliveryDate": "Delivery date",
    "discountCode": "Discount code",
    "fullName": "Name",
    "newPassword": "New password",
    "currentPassword": "Current password",
}


def _label(field: str) -> str:
    last = field.split(".")[-1]
    if last in _FIELD_LABELS:
        return _FIELD_LABELS[last]
    words = "".join(" " + c.lower() if c.isupper() else c for c in last).strip()
    return words[:1].upper() + words[1:]


def _clean(msg: str) -> str:
    for prefix in ("Value error, ", "Assertion failed, "):
        if msg.startswith(prefix):
            msg = msg[len(prefix):]
    if msg.startswith("String should match pattern"):
        return "has an invalid format"
    if msg.startswith("value is not a valid email address"):
        return "must be a valid email address"
    return msg[:1].lower() + msg[1:]


async def _validation_handler(request: Request, exc: RequestValidationError):
    errors = []
    for err in exc.errors():
        loc = [str(p) for p in err.get("loc", ()) if p not in ("body", "query", "path", "header", "form")]
        field = ".".join(loc) or "request"
        message = "is required" if err.get("type") == "missing" else _clean(err.get("msg", "is invalid"))
        if err.get("type") == "extra_forbidden":
            message = "is not an allowed field"
        errors.append({"field": field, "message": message})
    first = errors[0] if errors else {"field": "request", "message": "is invalid"}
    detail = f"{_label(first['field'])} {first['message']}"
    if len(errors) > 1:
        detail += f" (and {len(errors) - 1} more problem{'s' if len(errors) > 2 else ''})"
    return JSONResponse(status_code=422, content={"detail": detail, "errors": errors})


async def _http_handler(request: Request, exc: StarletteHTTPException):
    detail = exc.detail if isinstance(exc.detail, str) else "Request failed"
    return JSONResponse(status_code=exc.status_code, content={"detail": detail}, headers=getattr(exc, "headers", None))


def install(app: FastAPI) -> None:
    app.add_exception_handler(RequestValidationError, _validation_handler)
    app.add_exception_handler(StarletteHTTPException, _http_handler)
