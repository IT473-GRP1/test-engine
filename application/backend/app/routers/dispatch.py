"""Dispatcher tools: the day's board, route optimization, manual assignment, rescheduling,
cancellation, and managing drivers. Admins can use these too."""

from datetime import date

from fastapi import APIRouter
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.constants import ACTIVE_STATUSES, DELIVERED, ORDER_STATUSES
from app.errors import bad_request, not_found
from app.models import Order, OrderEvent, User
from app.schemas.requests import AssignRequest, CancelRequest, DriverCreate, RescheduleRequest, StaffUpdate
from app.security import DB, Dispatcher
from app.serializers import user_json
from app.services import dispatch, orders, users
from app.services.slots import local_today

router = APIRouter(prefix="/dispatch", tags=["dispatch"])


@router.get("/board")
def board(db: DB, user: Dispatcher, day: date | None = None) -> dict:
    day = day or local_today()
    day_orders = db.scalars(
        select(Order)
        .where(Order.delivery_date == day)
        .options(selectinload(Order.lines), selectinload(Order.photos), selectinload(Order.driver))
        .order_by(Order.window_start, Order.id)
    ).all()
    drivers = {d.id: d for d in dispatch.active_drivers(db)}
    for o in day_orders:
        if o.driver is not None:
            drivers.setdefault(o.driver.id, o.driver)
    result = {
        "date": day.isoformat(),
        "warehouse": dispatch.warehouse_json(),
        "counts": {s: sum(o.status == s for o in day_orders) for s in ORDER_STATUSES},
        "drivers": [
            {
                "id": d.id,
                "name": d.full_name,
                "isActive": d.is_active,
                "activeStops": sum(o.driver_id == d.id and o.status in ACTIVE_STATUSES for o in day_orders),
                "delivered": sum(o.driver_id == d.id and o.status == DELIVERED for o in day_orders),
                "route": dispatch.route_summary(list(day_orders), d.id),
            }
            for d in sorted(drivers.values(), key=lambda d: d.id)
        ],
        "orders": [orders.board_order_json(o) for o in day_orders],
    }
    db.commit()
    return result


@router.post("/reoptimize")
def reoptimize(db: DB, user: Dispatcher, day: date | None = None) -> dict:
    """Rebalance the day's not-yet-picked-up orders across drivers and recompute routes."""
    dispatch.reoptimize_day(db, day or local_today(), user.id)
    db.commit()
    return {"ok": True}


@router.get("/orders/{order_number}")
def order_detail(order_number: str, db: DB, user: Dispatcher) -> dict:
    order = orders.get_by_number(db, order_number)
    events = db.scalars(select(OrderEvent).where(OrderEvent.order_id == order.id).order_by(OrderEvent.id)).all()
    names = {u.id: u.full_name for u in db.scalars(select(User).where(User.id.in_({e.user_id for e in events if e.user_id})))}
    result = {
        **orders.board_order_json(order),
        "invoice": orders.invoice_json(order),
        "history": [
            {"at": e.created_at, "from": e.from_status, "to": e.to_status, "by": names.get(e.user_id), "note": e.note}
            for e in events
        ],
    }
    db.commit()
    return result


@router.post("/orders/{order_number}/assign")
def assign(order_number: str, body: AssignRequest, db: DB, user: Dispatcher) -> dict:
    order = orders.get_by_number(db, order_number, lock=True)
    driver = None
    if body.driver_id is not None:
        driver = db.get(User, body.driver_id)
        if driver is None or driver.role != "driver" or not driver.is_active:
            raise bad_request("Choose an active driver.")
    orders.assign_manually(db, order, user, driver)
    db.commit()
    return orders.board_order_json(order)


@router.post("/orders/{order_number}/reschedule")
def reschedule(order_number: str, body: RescheduleRequest, db: DB, user: Dispatcher) -> dict:
    order = orders.get_by_number(db, order_number, lock=True)
    orders.reschedule(db, order, user, body.delivery_date, body.window_start)
    db.commit()
    return orders.board_order_json(order)


@router.post("/orders/{order_number}/cancel")
def cancel(order_number: str, body: CancelRequest, db: DB, user: Dispatcher) -> dict:
    order = orders.get_by_number(db, order_number, lock=True)
    orders.cancel(db, order, user, body.reason)
    db.commit()
    return orders.board_order_json(order)


# ---------------------------------------------------------------- drivers


@router.get("/drivers")
def list_drivers(db: DB, user: Dispatcher) -> list[dict]:
    return [user_json(d) for d in db.scalars(select(User).where(User.role == "driver").order_by(User.full_name))]


@router.post("/drivers", status_code=201)
def create_driver(body: DriverCreate, db: DB, user: Dispatcher) -> dict:
    driver = users.create_staff(db, role="driver", **body.model_dump())
    db.commit()
    return user_json(driver)


@router.patch("/drivers/{driver_id}")
def update_driver(driver_id: int, body: StaffUpdate, db: DB, user: Dispatcher) -> dict:
    driver = db.get(User, driver_id)
    if driver is None or driver.role != "driver":
        raise not_found("Driver not found.")
    users.update_staff(db, driver, user, body.model_dump(exclude_unset=True))
    db.commit()
    return user_json(driver)
