"""boto3 clients and Secrets Manager lookups. Credentials come from the instance role."""

import json
import threading
import time
from functools import lru_cache

import boto3

from app.config import get_settings


def _kwargs(service: str) -> dict:
    settings = get_settings()
    kwargs = {"region_name": settings.aws_region}
    if service == "dynamodb" and settings.dynamodb_endpoint_url:
        # A local stand-in (moto server); it accepts any credentials.
        kwargs.update(endpoint_url=settings.dynamodb_endpoint_url, aws_access_key_id="local", aws_secret_access_key="local")
    return kwargs


@lru_cache
def client(service: str):
    return boto3.client(service, **_kwargs(service))


@lru_cache
def dynamodb_table(name: str):
    return boto3.resource("dynamodb", **_kwargs("dynamodb")).Table(name)


def reset_clients() -> None:
    """Forget cached clients (tests switch AWS mocks between runs)."""
    client.cache_clear()
    dynamodb_table.cache_clear()
    _secret_cache.clear()


_secret_cache: dict[str, tuple[float, dict | str]] = {}
_secret_lock = threading.Lock()


def get_secret(arn: str, *, max_age_seconds: int = 300, refresh: bool = False) -> dict | str:
    """Return a secret's value (parsed as JSON when possible), cached for a few minutes.

    RDS rotates its managed master password, so callers pass refresh=True after an
    authentication failure to pick up the new value immediately.
    """
    with _secret_lock:
        cached = _secret_cache.get(arn)
        if cached and not refresh and time.monotonic() - cached[0] < max_age_seconds:
            return cached[1]
    raw = client("secretsmanager").get_secret_value(SecretId=arn)["SecretString"]
    try:
        value: dict | str = json.loads(raw)
    except ValueError:
        value = raw
    with _secret_lock:
        _secret_cache[arn] = (time.monotonic(), value)
    return value
