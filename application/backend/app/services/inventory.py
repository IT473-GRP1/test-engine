"""Stock changes. Rows are locked (SELECT ... FOR UPDATE, in id order to avoid deadlocks)
so two orders can't both take the last case, and every change is logged."""

from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import conflict
from app.models import InventoryAdjustment, Product


def lock_products(db: Session, product_ids: Iterable[int]) -> dict[int, Product]:
    ids = sorted(set(product_ids))
    rows = db.scalars(select(Product).where(Product.id.in_(ids)).order_by(Product.id).with_for_update()).all()
    return {p.id: p for p in rows}


def shortage_message(product: Product | None, requested: int) -> str | None:
    """Why `requested` units can't be sold, or None if they can."""
    if product is None or not product.is_active:
        name = product.name if product else "An item in your cart"
        return f"{name} is no longer available."
    if product.stock_quantity <= 0:
        return f"{product.name} is out of stock."
    if requested > product.stock_quantity:
        return f"Only {product.stock_quantity} of {product.name} left in stock."
    return None


def adjust(
    db: Session,
    product: Product,
    delta: int,
    reason: str,
    *,
    order_id: int | None = None,
    user_id: int | None = None,
) -> None:
    """Change stock by delta (negative to remove). The product row must already be locked."""
    if delta == 0:
        return
    if product.stock_quantity + delta < 0:
        raise conflict(f"Only {product.stock_quantity} of {product.name} left in stock.")
    product.stock_quantity += delta
    db.add(InventoryAdjustment(product_id=product.id, delta=delta, reason=reason, order_id=order_id, user_id=user_id))
