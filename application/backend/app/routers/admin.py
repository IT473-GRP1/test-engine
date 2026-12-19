"""Admin tools: staff accounts, products and inventory, discount codes."""

from typing import Annotated, Literal

from fastapi import APIRouter, Query
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError

from app.errors import conflict, not_found
from app.models import DiscountCode, InventoryAdjustment, Product, User
from app.schemas.requests import DiscountCreate, DiscountUpdate, ProductCreate, ProductUpdate, StaffCreate, StaffUpdate, StockAdjust
from app.security import DB, Admin
from app.serializers import product_json, user_json
from app.services import inventory, users

router = APIRouter(prefix="/admin", tags=["admin"])


# ---------------------------------------------------------------- users


@router.get("/users")
def list_users(
    db: DB,
    user: Admin,
    role: Literal["customer", "driver", "dispatcher", "admin"] | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
) -> list[dict]:
    query = select(User).order_by(User.role, User.full_name).limit(500)
    if role:
        query = query.where(User.role == role)
    if q and q.strip():
        like = "%" + q.strip().lower().replace("%", "\\%").replace("_", "\\_") + "%"
        query = query.where(or_(func.lower(User.full_name).like(like), func.lower(User.email).like(like), func.lower(User.username).like(like)))
    return [user_json(u) for u in db.scalars(query)]


@router.post("/users", status_code=201)
def create_user(body: StaffCreate, db: DB, user: Admin) -> dict:
    created = users.create_staff(db, **body.model_dump())
    db.commit()
    return user_json(created)


@router.patch("/users/{user_id}")
def update_user(user_id: int, body: StaffUpdate, db: DB, user: Admin) -> dict:
    target = db.get(User, user_id)
    if target is None:
        raise not_found("User not found.")
    users.update_staff(db, target, user, body.model_dump(exclude_unset=True))
    db.commit()
    return user_json(target)


# ---------------------------------------------------------------- products and inventory


@router.get("/products")
def list_products(db: DB, user: Admin) -> list[dict]:
    return [product_json(p, admin=True) for p in db.scalars(select(Product).order_by(Product.id))]


def _name_taken(db, name: str, exclude_id: int | None = None) -> bool:
    query = select(Product.id).where(func.lower(Product.name) == name.lower())
    if exclude_id:
        query = query.where(Product.id != exclude_id)
    return db.scalars(query).first() is not None


@router.post("/products", status_code=201)
def create_product(body: ProductCreate, db: DB, user: Admin) -> dict:
    if _name_taken(db, body.name):
        raise conflict("A product with that name already exists.")
    data = body.model_dump()
    stock = data.pop("stock_quantity")
    data["image_url"] = str(data["image_url"]) if data["image_url"] else None
    product = Product(**data, stock_quantity=0)
    db.add(product)
    db.flush()
    if stock:
        inventory.adjust(db, product, stock, "Initial stock", user_id=user.id)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise conflict("A product with that name already exists.") from None
    return product_json(product, admin=True)


@router.patch("/products/{product_id}")
def update_product(product_id: int, body: ProductUpdate, db: DB, user: Admin) -> dict:
    product = db.get(Product, product_id, with_for_update=True)
    if product is None:
        raise not_found("Product not found.")
    changes = body.model_dump(exclude_unset=True)
    if "name" in changes and _name_taken(db, changes["name"], product.id):
        raise conflict("A product with that name already exists.")
    if "image_url" in changes:
        changes["image_url"] = str(changes["image_url"]) if changes["image_url"] else None
    for field, value in changes.items():
        if value is not None or field in ("emoji", "image_url"):
            setattr(product, field, value)
    db.commit()
    return product_json(product, admin=True)


@router.post("/products/{product_id}/stock")
def adjust_stock(product_id: int, body: StockAdjust, db: DB, user: Admin) -> dict:
    """Add (positive) or remove (negative) stock, e.g. a delivery from a supplier or a count correction."""
    product = inventory.lock_products(db, [product_id]).get(product_id)
    if product is None:
        raise not_found("Product not found.")
    inventory.adjust(db, product, body.delta, body.reason, user_id=user.id)
    db.commit()
    return product_json(product, admin=True)


@router.get("/products/{product_id}/adjustments")
def stock_history(product_id: int, db: DB, user: Admin) -> list[dict]:
    rows = db.scalars(
        select(InventoryAdjustment).where(InventoryAdjustment.product_id == product_id).order_by(InventoryAdjustment.id.desc()).limit(200)
    )
    return [
        {"id": a.id, "delta": a.delta, "reason": a.reason, "orderId": a.order_id, "userId": a.user_id, "at": a.created_at}
        for a in rows
    ]


# ---------------------------------------------------------------- discount codes


def _discount_json(code: DiscountCode) -> dict:
    return {
        "id": code.id,
        "code": code.code,
        "description": code.description,
        "kind": code.kind,
        "value": float(code.value),
        "minSubtotal": float(code.min_subtotal),
        "startsAt": code.starts_at,
        "expiresAt": code.expires_at,
        "maxUses": code.max_uses,
        "timesUsed": code.times_used,
        "isActive": code.is_active,
    }


@router.get("/discount-codes")
def list_discounts(db: DB, user: Admin) -> list[dict]:
    return [_discount_json(c) for c in db.scalars(select(DiscountCode).order_by(DiscountCode.code))]


@router.post("/discount-codes", status_code=201)
def create_discount(body: DiscountCreate, db: DB, user: Admin) -> dict:
    if db.scalars(select(DiscountCode.id).where(DiscountCode.code == body.code)).first():
        raise conflict("That discount code already exists.")
    code = DiscountCode(**body.model_dump())
    db.add(code)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise conflict("That discount code already exists.") from None
    return _discount_json(code)


@router.patch("/discount-codes/{code_id}")
def update_discount(code_id: int, body: DiscountUpdate, db: DB, user: Admin) -> dict:
    code = db.get(DiscountCode, code_id, with_for_update=True)
    if code is None:
        raise not_found("Discount code not found.")
    changes = body.model_dump(exclude_unset=True)
    for field, value in changes.items():
        if value is not None or field in ("starts_at", "expires_at", "max_uses"):
            setattr(code, field, value)
    if code.kind == "percent" and code.value > 100:
        db.rollback()
        raise conflict("A percent discount can't be more than 100.")
    if code.starts_at and code.expires_at and code.expires_at <= code.starts_at:
        db.rollback()
        raise conflict("expiresAt must be after startsAt.")
    db.commit()
    return _discount_json(code)
