"""The signed-in driver's delivery tickets for a day."""

from datetime import date

from fastapi import APIRouter
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.constants import ACTIVE_STATUSES, DELIVERED, NOT_DELIVERED
from app.models import Order
from app.security import DB, Driver
from app.services import dispatch, orders
from app.services.slots import local_today

router = APIRouter(prefix="/driver", tags=["driver"])


def _sort_key(order: Order) -> tuple:
    group = 0 if order.status in ACTIVE_STATUSES else 1 if order.status == NOT_DELIVERED else 2
    return (group, order.route_position or 10**6, order.window_start, order.id)


@router.get("/tickets")
def my_tickets(db: DB, user: Driver, day: date | None = None) -> dict:
    """Active stops in route order, then stops marked not delivered, then delivered ones."""
    day = day or local_today()
    mine = db.scalars(
        select(Order)
        .where(Order.driver_id == user.id, Order.delivery_date == day, Order.status.in_((*ACTIVE_STATUSES, NOT_DELIVERED, DELIVERED)))
        .options(selectinload(Order.lines), selectinload(Order.photos))
    ).all()
    mine = sorted(mine, key=_sort_key)
    result = {
        "date": day.isoformat(),
        "warehouse": dispatch.warehouse_json(),
        "summary": dispatch.route_summary(list(mine), user.id),
        "tickets": [orders.ticket_json(o) for o in mine],
    }
    db.commit()  # photo status may have been refreshed
    return result
