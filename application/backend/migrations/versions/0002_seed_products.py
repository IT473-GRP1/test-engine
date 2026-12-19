"""Seed the catalog with the front end's 20 placeholder products and starting stock.

Ids are assigned by the database (identity column), in the order listed, so they
come out as 1-20. Large Shrimp starts out of stock to show how that looks.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-19
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

# name, category, emoji, unit, price, stock, description
PRODUCTS = [
    ("Roma Tomatoes", "Produce", "🍅", "25 lb case", "28.50", 60, "Firm, vine-ripened Roma tomatoes, ideal for sauces and slicing."),
    ("Yellow Onions", "Produce", "🧅", "50 lb sack", "24.00", 45, "All-purpose yellow onions with a long shelf life."),
    ("Baby Spinach", "Produce", "🥬", "4 lb tub", "16.75", 30, "Pre-washed baby spinach, ready to serve."),
    ("Russet Potatoes", "Produce", "🥔", "50 lb sack", "31.00", 40, "Large baking potatoes, perfect for fries and roasting."),
    ("Whole Milk", "Dairy", "🥛", "4 x 1 gal", "18.90", 50, "Fresh whole milk from regional dairies."),
    ("Cheddar Block", "Dairy", "🧀", "10 lb block", "42.00", 25, "Sharp cheddar cheese block, aged 9 months."),
    ("Large Eggs", "Dairy", "🥚", "15 dozen", "46.25", 35, "Grade A large white eggs."),
    ("Salted Butter", "Dairy", "🧈", "36 x 1 lb", "98.00", 12, "Creamy salted butter, individually wrapped pounds."),
    ("Chicken Breast", "Meat & Poultry", "🍗", "40 lb case", "112.00", 20, "Boneless, skinless chicken breast, fresh-packed."),
    ("Ground Beef 80/20", "Meat & Poultry", "🥩", "10 lb chub", "54.50", 30, "Fresh ground beef, 80% lean."),
    ("Atlantic Salmon Fillets", "Seafood", "🐟", "10 lb box", "129.00", 8, "Skin-on Atlantic salmon fillets, pin-bone out."),
    ("Large Shrimp 21/25", "Seafood", "🦐", "5 lb bag", "74.00", 0, "Peeled and deveined large shrimp, frozen."),
    ("Burger Buns", "Bakery", "🍞", "96 count", "32.00", 40, "Soft sesame-seed hamburger buns."),
    ("Sourdough Loaves", "Bakery", "🥖", "12 loaves", "38.00", 18, "Par-baked artisan sourdough loaves."),
    ("Long Grain Rice", "Dry Goods", "🍚", "50 lb bag", "39.50", 55, "Premium long grain white rice."),
    ("Penne Pasta", "Dry Goods", "🍝", "20 lb case", "27.00", 50, "Durum wheat penne rigate."),
    ("Olive Oil", "Dry Goods", "🫒", "3 L tin", "34.75", 24, "Extra virgin olive oil, cold pressed."),
    ("French Fries", "Frozen", "🍟", "6 x 5 lb", "44.00", 36, "Crinkle-cut frozen fries, oven or fryer ready."),
    ("Vanilla Ice Cream", "Frozen", "🍨", "3 gal tub", "36.50", 15, "Rich vanilla ice cream for scooping."),
    ("Orange Juice", "Beverages", "🍊", "12 x 64 oz", "41.00", 28, "100% not-from-concentrate orange juice."),
]


def upgrade() -> None:
    products = sa.table(
        "products",
        sa.column("name", sa.String),
        sa.column("category", sa.String),
        sa.column("emoji", sa.String),
        sa.column("unit", sa.String),
        sa.column("price", sa.Numeric),
        sa.column("stock_quantity", sa.Integer),
        sa.column("description", sa.String),
    )
    # One row at a time so the identity values follow the list order.
    for name, category, emoji, unit, price, stock, description in PRODUCTS:
        op.execute(
            products.insert().values(
                name=name, category=category, emoji=emoji, unit=unit,
                price=price, stock_quantity=stock, description=description,
            )
        )
    op.execute(
        sa.text(
            "INSERT INTO inventory_adjustments (product_id, delta, reason) "
            "SELECT id, stock_quantity, 'Initial stock' FROM products WHERE stock_quantity > 0"
        )
    )


def downgrade() -> None:
    names = [p[0] for p in PRODUCTS]
    op.execute(
        sa.text(
            "DELETE FROM inventory_adjustments WHERE product_id IN "
            "(SELECT id FROM products WHERE name = ANY(:names))"
        ).bindparams(names=names)
    )
    op.execute(sa.text("DELETE FROM products WHERE name = ANY(:names)").bindparams(names=names))
