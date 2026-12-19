"""SQLAlchemy engine and sessions.

Locally the app uses DATABASE_URL. On AWS it connects to RDS with the master
credentials RDS keeps in Secrets Manager. RDS rotates that password, so the
credentials are looked up for every new connection (cached for 5 minutes) and
refreshed once if PostgreSQL rejects them.
"""

from collections.abc import Iterator
from functools import lru_cache

import psycopg
from sqlalchemy import URL, Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.aws import get_secret
from app.config import get_settings


def _rds_url() -> URL:
    s = get_settings()
    return URL.create("postgresql+psycopg", host=s.db_host, port=s.db_port, database=s.db_name)


@lru_cache
def get_engine() -> Engine:
    s = get_settings()
    if s.database_url:
        return create_engine(s.database_url, pool_pre_ping=True)

    if not (s.db_host and s.db_secret_arn):
        raise RuntimeError("Set DATABASE_URL, or DB_HOST and DB_SECRET_ARN")

    engine = create_engine(
        _rds_url(),
        pool_pre_ping=True,
        pool_recycle=1800,
        connect_args={"sslmode": s.db_sslmode, "connect_timeout": 10},
    )

    @event.listens_for(engine, "do_connect")
    def _connect_with_secret(dialect, conn_rec, cargs, cparams):
        for refresh in (False, True):
            creds = get_secret(s.db_secret_arn, refresh=refresh)
            cparams["user"] = creds["username"]
            cparams["password"] = creds["password"]
            try:
                return dialect.connect(*cargs, **cparams)
            except psycopg.OperationalError as exc:
                if refresh or "password authentication failed" not in str(exc):
                    raise
        return None  # unreachable

    return engine


@lru_cache
def _session_factory() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), expire_on_commit=False, autoflush=False)


def new_session() -> Session:
    return _session_factory()()


def get_db() -> Iterator[Session]:
    """FastAPI dependency: one session per request. Routes commit explicitly."""
    session = new_session()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
