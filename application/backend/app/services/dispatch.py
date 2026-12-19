"""Applies the routing algorithm (services/routing.py) to the orders in the database.

- A new order goes to the best driver for its day without moving anyone else's stops.
- When a stop is finished, only that driver's remaining stops are re-sequenced.
- "Re-optimize" (dispatcher) re-clusters a whole day across all active drivers.

A transaction-scoped advisory lock per delivery day keeps two requests from planning
the same day at once.
"""

from datetime import date

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.constants import ACTIVE_STATUSES, ASSIGNED, IN_TRANSIT_STATUSES, PENDING
from app.models import Order, OrderEvent, User
from app.services import routing

_LOCK_BASE = 74_731_000_000


def warehouse() -> routing.Point:
    s = get_settings()
    return routing.Point(s.warehouse_lat, s.warehouse_lng)


def warehouse_json() -> dict:
    s = get_settings()
    return {"name": s.warehouse_name, "lat": s.warehouse_lat, "lng": s.warehouse_lng}


def lock_day(db: Session, day: date) -> None:
    db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": _LOCK_BASE + day.toordinal()})


def set_status(db: Session, order: Order, status: str, user_id: int | None = None, note: str | None = None) -> None:
    if order.status == status:
        return
    db.add(OrderEvent(order_id=order.id, from_status=order.status, to_status=status, user_id=user_id, note=note))
    order.status = status


def active_drivers(db: Session) -> list[User]:
    return list(db.scalars(select(User).where(User.role == "driver", User.is_active).order_by(User.id)))


def day_orders(db: Session, day: date) -> list[Order]:
    return list(
        db.scalars(
            select(Order)
            .where(Order.delivery_date == day, Order.status.in_(ACTIVE_STATUSES))
            .order_by(Order.id)
            .with_for_update()
        )
    )


def _stop(order: Order) -> routing.Stop:
    return routing.Stop(
        key=order.id,
        lat=order.lat,
        lng=order.lng,
        window_start=order.window_start,
        driver_id=order.driver_id,
        locked=order.status in IN_TRANSIT_STATUSES,
    )


def _resequence(orders: list[Order], driver_id: int) -> None:
    mine = [o for o in orders if o.driver_id == driver_id]
    by_id = {o.id: o for o in mine}
    for position, stop in enumerate(routing.sequence([_stop(o) for o in mine], warehouse()), start=1):
        by_id[stop.key].route_position = position


def resequence_driver(db: Session, driver_id: int, day: date) -> None:
    lock_day(db, day)
    _resequence(day_orders(db, day), driver_id)


def assign_order(db: Session, order: Order, user_id: int | None = None) -> None:
    """Give one Pending order to the closest driver with room, and sequence that driver's day."""
    lock_day(db, order.delivery_date)
    drivers = active_drivers(db)
    if not drivers:
        order.driver_id, order.route_position = None, None
        set_status(db, order, PENDING, user_id)
        return
    orders = [o for o in day_orders(db, order.delivery_date) if o.id != order.id]
    per_driver = {d.id: [_stop(o) for o in orders if o.driver_id == d.id] for d in drivers}
    chosen = routing.best_driver(_stop(order), per_driver, warehouse())
    order.driver_id = chosen
    set_status(db, order, ASSIGNED, user_id, note="Assigned automatically")
    _resequence([*orders, order], chosen)


def reoptimize_day(db: Session, day: date, user_id: int | None = None) -> None:
    """Re-cluster every not-yet-picked-up order of the day across the active drivers."""
    lock_day(db, day)
    orders = day_orders(db, day)
    drivers = active_drivers(db)
    driver_ids = [d.id for d in drivers]
    if not driver_ids:
        for o in orders:
            if o.status not in IN_TRANSIT_STATUSES:
                o.driver_id, o.route_position = None, None
                set_status(db, o, PENDING, user_id)
        return
    assignment = routing.cluster([_stop(o) for o in orders], driver_ids, warehouse())
    for o in orders:
        if o.status in IN_TRANSIT_STATUSES and o.driver_id in driver_ids:
            continue
        o.driver_id = assignment[o.id]
        set_status(db, o, ASSIGNED, user_id, note="Assigned by route optimization")
    for d in driver_ids:
        _resequence(orders, d)


def route_summary(orders: list[Order], driver_id: int) -> dict:
    stops = sorted(
        (o for o in orders if o.driver_id == driver_id and o.status in ACTIVE_STATUSES and o.route_position),
        key=lambda o: o.route_position,
    )
    km = routing.route_km([routing.Point(o.lat, o.lng) for o in stops], warehouse())
    return {"stops": len(stops), "distanceKm": round(km, 1)}
