"""JSON shapes for users and products (orders are in services/orders.py)."""

from app.models import Product, User


def user_json(user: User) -> dict:
    return {
        "id": user.id,
        "username": user.username,
        "name": user.full_name,
        "email": user.email,
        "phone": user.phone,
        "role": user.role,
        "isActive": user.is_active,
    }


def account_json(user: User) -> dict:
    address = None
    if user.street:
        address = {"street": user.street, "unit": user.unit, "city": user.city, "state": user.state, "zip": user.zip}
    return {**user_json(user), "address": address, "createdAt": user.created_at}


def product_json(product: Product, *, admin: bool = False) -> dict:
    data = {
        "id": product.id,
        "name": product.name,
        "category": product.category,
        "description": product.description,
        "unit": product.unit,
        "price": float(product.price),
        "emoji": product.emoji,
        "image": product.image_url,
        "inStock": product.is_active and product.stock_quantity > 0,
        "available": product.stock_quantity if product.is_active else 0,
    }
    if admin:
        data.update(stockQuantity=product.stock_quantity, isActive=product.is_active, updatedAt=product.updated_at)
    return data
