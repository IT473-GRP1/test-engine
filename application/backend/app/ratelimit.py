"""Simple in-memory rate limiting per client IP.

Each uvicorn worker keeps its own counters, so the effective limit is the configured
value times the number of workers and instances. That's enough to slow down password
guessing and order-number scraping in this proof of concept; a shared store (for
example DynamoDB or ElastiCache) would be needed for exact limits.
"""

import threading
import time
from collections import defaultdict, deque

from fastapi import Request

from app.config import get_settings
from app.errors import ApiError

_hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)
_lock = threading.Lock()


def client_ip(request: Request) -> str:
    hops = get_settings().trusted_proxy_hops
    if hops > 0:
        forwarded = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()]
        # Each trusted proxy appends the address it received the request from.
        if len(forwarded) >= hops:
            return forwarded[-hops]
    return request.client.host if request.client else "unknown"


def check(request: Request, bucket: str, limit: int, window_seconds: int) -> None:
    if limit <= 0:
        return
    key = (bucket, client_ip(request))
    now = time.monotonic()
    with _lock:
        hits = _hits[key]
        while hits and now - hits[0] > window_seconds:
            hits.popleft()
        if len(hits) >= limit:
            retry = int(window_seconds - (now - hits[0])) + 1
            raise ApiError(429, "Too many attempts. Please wait a minute and try again.", headers={"Retry-After": str(retry)})
        hits.append(now)


def reset() -> None:
    with _lock:
        _hits.clear()
