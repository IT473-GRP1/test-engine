"""Route planning, as pure functions with no database access.

1. Clustering (which driver): balanced k-means. Each driver starts from the middle of
   the stops they already have (or a far-apart stop), then stops are handed out
   closest-first, with no driver taking more than ceil(stops / drivers). The cluster
   centres are recomputed and the hand-out repeated until it stops changing. The result
   is that each driver gets addresses that are close together, with an even workload.
   Stops already on a truck (Picked Up / Out for Delivery) stay with their driver.

2. Sequencing (what order): stops are grouped by delivery window, earliest first, so
   customers get their delivery in the hour they chose. Within each window the order
   starts with nearest-neighbour from the previous stop, then 2-opt swaps remove
   crossings until no swap makes the route shorter.
"""

import math
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import time


@dataclass(frozen=True)
class Point:
    lat: float
    lng: float


@dataclass(frozen=True)
class Stop:
    key: int
    lat: float
    lng: float
    window_start: time
    driver_id: int | None = None
    locked: bool = False  # already on a truck: keep this driver


def haversine_km(a, b) -> float:
    r = 6371.0
    lat1, lat2 = math.radians(a.lat), math.radians(b.lat)
    dlat = lat2 - lat1
    dlng = math.radians(b.lng - a.lng)
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlng / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def centroid(points: Sequence) -> Point:
    return Point(sum(p.lat for p in points) / len(points), sum(p.lng for p in points) / len(points))


def route_km(ordered: Sequence, start) -> float:
    total, here = 0.0, start
    for stop in ordered:
        total += haversine_km(here, stop)
        here = stop
    return total


# ---------------------------------------------------------------- clustering


def _seed_centres(stops: list[Stop], driver_ids: list[int], warehouse: Point) -> dict[int, Point]:
    centres: dict[int, Point] = {}
    for d in driver_ids:
        mine = [s for s in stops if s.driver_id == d]
        if mine:
            centres[d] = centroid(mine)
    # Drivers with no stops yet: farthest-point seeding, so their clusters start apart.
    taken: set[int] = set()
    for d in driver_ids:
        if d in centres:
            continue
        anchors = list(centres.values()) or [warehouse]
        candidates = [s for s in stops if s.key not in taken]
        if not candidates:
            centres[d] = warehouse
            continue
        far = max(candidates, key=lambda s: (min(haversine_km(s, a) for a in anchors), -s.key))
        taken.add(far.key)
        centres[d] = Point(far.lat, far.lng)
    return centres


def cluster(stops: Sequence[Stop], driver_ids: Sequence[int], warehouse: Point, max_rounds: int = 25) -> dict[int, int]:
    """Return {stop key: driver id} for every stop. Empty if there are no drivers."""
    driver_ids = sorted(set(driver_ids))
    stops = list(stops)
    if not driver_ids or not stops:
        return {}
    locked = [s for s in stops if s.locked and s.driver_id in driver_ids]
    locked_keys = {s.key for s in locked}
    free = [s for s in stops if s.key not in locked_keys]
    cap = math.ceil(len(stops) / len(driver_ids))
    centres = _seed_centres(stops, driver_ids, warehouse)

    assignment: dict[int, int] = {}
    for _ in range(max_rounds):
        load = Counter(s.driver_id for s in locked)
        result = {s.key: s.driver_id for s in locked}
        pairs = sorted((haversine_km(s, centres[d]), s.key, d) for s in free for d in driver_ids)
        for _dist, key, d in pairs:
            if key not in result and load[d] < cap:
                result[key] = d
                load[d] += 1
        # Only possible when locked stops already exceed some drivers' share.
        for s in free:
            if s.key not in result:
                d = min(driver_ids, key=lambda x: (load[x], x))
                result[s.key] = d
                load[d] += 1
        if result == assignment:
            break
        assignment = result
        for d in driver_ids:
            mine = [s for s in stops if assignment[s.key] == d]
            if mine:
                centres[d] = centroid(mine)
    return assignment


def best_driver(new: Stop, driver_stops: dict[int, list[Stop]], warehouse: Point) -> int | None:
    """Pick a driver for one new stop without reshuffling anyone else's route: the driver
    whose current stops are closest (an empty route counts from the warehouse), among
    drivers still under their fair share."""
    if not driver_stops:
        return None
    total = sum(len(v) for v in driver_stops.values()) + 1
    cap = math.ceil(total / len(driver_stops))

    def cost(d: int) -> tuple:
        mine = driver_stops[d]
        anchor = centroid(mine) if mine else warehouse
        return (haversine_km(new, anchor), len(mine), d)

    eligible = [d for d, mine in driver_stops.items() if len(mine) < cap] or list(driver_stops)
    return min(eligible, key=cost)


# ---------------------------------------------------------------- sequencing


def _nearest_neighbour(stops: list[Stop], start) -> list[Stop]:
    remaining = sorted(stops, key=lambda s: s.key)
    ordered, here = [], start
    while remaining:
        nxt = min(remaining, key=lambda s: (haversine_km(here, s), s.key))
        remaining.remove(nxt)
        ordered.append(nxt)
        here = nxt
    return ordered


def _two_opt(path: list[Stop], start) -> list[Stop]:
    """Reverse segments while that shortens the open path start -> path[0] -> ... -> path[-1]."""
    best = path
    best_len = route_km(best, start)
    improved = True
    while improved and len(best) > 2:
        improved = False
        for i in range(len(best) - 1):
            for j in range(i + 1, len(best)):
                candidate = best[:i] + best[i : j + 1][::-1] + best[j + 1 :]
                length = route_km(candidate, start)
                if length < best_len - 1e-9:
                    best, best_len, improved = candidate, length, True
    return best


def sequence(stops: Sequence[Stop], start) -> list[Stop]:
    """Order one driver's stops: delivery windows earliest first, shortest path within each."""
    ordered: list[Stop] = []
    here = start
    for window in sorted({s.window_start for s in stops}):
        group = [s for s in stops if s.window_start == window]
        path = _two_opt(_nearest_neighbour(group, here), here)
        ordered.extend(path)
        here = path[-1]
    return ordered
