"""FastAPI application. nginx forwards /api/* unchanged, so every route lives under /api.

Run locally:  uvicorn app.main:app --reload   (see README "Backend")
"""

import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from starlette.concurrency import run_in_threadpool

from app import errors
from app.config import get_settings
from app.routers import account, admin, auth, carts, dispatch, driver, orders, public
from app.services import email

log = logging.getLogger("foodfast")


async def _email_worker(interval: int) -> None:
    """Send queued emails every `interval` seconds (retries included)."""
    while True:
        try:
            await run_in_threadpool(email.send_due)
        except Exception:  # noqa: BLE001 - keep the worker alive; the next pass retries
            log.exception("Email worker pass failed")
        await asyncio.sleep(interval)


@asynccontextmanager
async def lifespan(app: FastAPI):
    interval = get_settings().email_worker_interval_seconds
    task = asyncio.create_task(_email_worker(interval)) if interval > 0 else None
    yield
    if task:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


def create_app() -> FastAPI:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    app = FastAPI(
        title="Food Fast API",
        version="1.0.0",
        lifespan=lifespan,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )
    errors.install(app)
    api = APIRouter(prefix="/api")
    for module in (public, auth, account, carts, orders, driver, dispatch, admin):
        api.include_router(module.router)
    app.include_router(api)
    return app


app = create_app()
