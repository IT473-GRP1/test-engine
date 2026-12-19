"""Public endpoints: health, settings the UI needs, catalog, delivery windows."""

from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import func, or_, select, text

from app.config import get_settings
from app.constants import NOT_DELIVERED_REASONS
from app.errors import not_found
from app.models import Product
from app.security import DB
from app.serializers import product_json
from app.services.slots import available_windows, window_end, window_label

router = APIRouter(tags=["public"])


@router.get("/health")
def health(db: DB) -> dict:
    db.execute(text("SELECT 1"))
    return {"ok": True}


@router.get("/config")
def config() -> dict:
    s = get_settings()
    return {
        "taxRate": float(s.tax_rate),
        "deliveryFee": float(s.delivery_fee),
        "timezone": s.timezone,
        "maxLineQuantity": s.max_line_quantity,
        "maxPhotoBytes": s.max_photo_bytes,
        "notDeliveredReasons": [{"value": k, "label": v} for k, v in NOT_DELIVERED_REASONS.items()],
    }


@router.get("/products")
def list_products(
    db: DB,
    category: Annotated[str | None, Query(max_length=40)] = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
) -> list[dict]:
    query = select(Product).where(Product.is_active).order_by(Product.id)
    if category:
        query = query.where(func.lower(Product.category) == category.strip().lower())
    if q and q.strip():
        like = "%" + q.strip().lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        query = query.where(or_(func.lower(Product.name).like(like), func.lower(Product.description).like(like)))
    return [product_json(p) for p in db.scalars(query)]


@router.get("/products/{product_id}")
def get_product(product_id: int, db: DB) -> dict:
    product = db.get(Product, product_id)
    if product is None or not product.is_active:
        raise not_found("Product not found.")
    return product_json(product)


@router.get("/delivery-windows")
def delivery_windows() -> list[dict]:
    """Bookable delivery windows, grouped by day (local time)."""
    return [
        {
            "date": day.isoformat(),
            "label": f"{day:%a %b} {day.day}",
            "windows": [
                {"start": s.strftime("%H:%M"), "end": window_end(s).strftime("%H:%M"), "label": window_label(s, window_end(s))}
                for s in starts
            ],
        }
        for day, starts in available_windows()
    ]
