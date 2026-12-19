"""Alembic environment: uses the app's engine (local URL or RDS + Secrets Manager)."""

from alembic import context
from sqlalchemy import text

from app.db import get_engine
from app.models import Base

# Several instances can start at once during a rolling deploy. This lock makes
# them run migrations one at a time; later ones find nothing left to do.
MIGRATION_LOCK_ID = 74_730_001


def run_migrations_online() -> None:
    with get_engine().connect() as connection:
        connection.execute(text("SELECT pg_advisory_lock(:id)"), {"id": MIGRATION_LOCK_ID})
        connection.commit()
        try:
            context.configure(connection=connection, target_metadata=Base.metadata, compare_type=True)
            with context.begin_transaction():
                context.run_migrations()
        finally:
            connection.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": MIGRATION_LOCK_ID})
            connection.commit()


if context.is_offline_mode():
    raise SystemExit("Offline (--sql) migrations are not supported")
run_migrations_online()
