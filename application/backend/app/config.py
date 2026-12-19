"""Settings, read from environment variables and, when present, backend/.env (see .env.example).

Environment variables win over .env. FOODFAST_ENV_FILE names another file; set it empty to skip.
"""

import os
from decimal import Decimal
from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    # ---- PostgreSQL ----
    # Either a full URL (local development and tests) ...
    database_url: str | None = None
    # ... or the RDS endpoint plus the Secrets Manager secret RDS manages for the master user.
    db_host: str | None = None
    db_port: int = 5432
    db_name: str = "cstestapp"
    db_secret_arn: str | None = None
    db_sslmode: str = "require"

    # ---- AWS ----
    aws_region: str = "us-east-2"
    cart_table_name: str = "cs-testapp-carts"
    dynamodb_endpoint_url: str | None = None
    photo_bucket: str | None = None
    photo_resize_function: str | None = None

    # ---- Auth ----
    jwt_secret: str | None = None
    jwt_secret_arn: str | None = None
    jwt_ttl_minutes: int = 120

    # ---- Email ----
    email_backend: Literal["log", "ses"] = "log"
    email_sender: str = "Food Fast <orders@foodfast.example>"
    email_worker_interval_seconds: int = 30
    email_max_attempts: int = 5
    app_base_url: str = "http://localhost:5173"

    # ---- Pricing ----
    tax_rate: Decimal = Decimal("0.07")
    delivery_fee: Decimal = Decimal("14.99")

    # ---- Delivery windows (local time) ----
    timezone: str = "America/New_York"
    delivery_day_start_hour: int = 9
    delivery_day_end_hour: int = 19
    delivery_lead_hours: int = 2
    delivery_days_ahead: int = 14

    # ---- Carts ----
    cart_ttl_days: int = 7
    max_line_quantity: int = 99

    # ---- Warehouse (route start) ----
    warehouse_name: str = "Food Fast Distribution Center"
    warehouse_lat: float = 33.749
    warehouse_lng: float = -84.388

    # ---- Abuse protection ----
    # Proxies in front of the app that append to X-Forwarded-For (ALB + nginx = 2).
    trusted_proxy_hops: int = 0
    rate_limit_login_per_minute: int = 10
    rate_limit_track_per_minute: int = 20
    rate_limit_signup_per_hour: int = 20
    max_photo_bytes: int = 10 * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    env_file = os.environ.get("FOODFAST_ENV_FILE", ".env")
    return Settings(_env_file=env_file or None)
