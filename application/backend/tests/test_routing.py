import random
from datetime import time

from app.services.routing import Point, Stop, best_driver, cluster, haversine_km, route_km, sequence, _nearest_neighbour

WAREHOUSE = Point(33.749, -84.388)
NINE, TEN = time(9), time(10)


def blob(start_key, lat, lng, n, window=NINE, spread=0.01, seed=1):
    rng = random.Random(seed)
    return [Stop(start_key + i, lat + rng.uniform(-spread, spread), lng + rng.uniform(-spread, spread), window) for i in range(n)]


def test_each_driver_gets_one_neighbourhood():
    north = blob(0, 33.90, -84.38, 5)
    south = blob(100, 33.60, -84.40, 5, seed=2)
    east = blob(200, 33.75, -84.20, 5, seed=3)
    result = cluster(north + south + east, [1, 2, 3], WAREHOUSE)
    for group in (north, south, east):
        assert len({result[s.key] for s in group}) == 1  # whole neighbourhood on one truck
    assert len({result[g[0].key] for g in (north, south, east)}) == 3  # different trucks


def test_workload_is_balanced():
    stops = blob(0, 33.90, -84.38, 9) + blob(100, 33.60, -84.40, 1, seed=2)
    result = cluster(stops, [1, 2], WAREHOUSE)
    counts = sorted(list(result.values()).count(d) for d in (1, 2))
    assert counts == [5, 5]


def test_stops_on_a_truck_stay_with_their_driver():
    stops = blob(0, 33.90, -84.38, 4)
    stops[0] = Stop(0, 33.60, -84.40, NINE, driver_id=2, locked=True)  # far away, but already loaded
    result = cluster(stops, [1, 2], WAREHOUSE)
    assert result[0] == 2


def test_no_drivers_means_no_assignment():
    assert cluster(blob(0, 33.9, -84.3, 3), [], WAREHOUSE) == {}


def test_sequence_respects_delivery_windows():
    late_close = Stop(1, 33.751, -84.389, TEN)
    early_far = Stop(2, 33.95, -84.20, NINE)
    assert [s.key for s in sequence([late_close, early_far], WAREHOUSE)] == [2, 1]


def test_two_opt_is_never_worse_than_nearest_neighbour():
    rng = random.Random(7)
    stops = [Stop(i, 33.749 + rng.uniform(-0.12, 0.12), -84.388 + rng.uniform(-0.12, 0.12), NINE) for i in range(12)]
    optimized = sequence(stops, WAREHOUSE)
    assert sorted(s.key for s in optimized) == list(range(12))
    assert route_km(optimized, WAREHOUSE) <= route_km(_nearest_neighbour(stops, WAREHOUSE), WAREHOUSE) + 1e-9


def test_best_driver_prefers_nearby_route_with_room():
    near = [Stop(1, 33.90, -84.38, NINE)]
    far = [Stop(2, 33.60, -84.40, NINE)]
    new = Stop(3, 33.905, -84.381, NINE)
    assert best_driver(new, {10: near, 20: far}, WAREHOUSE) == 10
    # Driver 10 already has more than a fair share, so the empty driver gets it.
    assert best_driver(new, {10: near * 3, 20: []}, WAREHOUSE) == 20


def test_haversine():
    assert abs(haversine_km(Point(33.749, -84.388), Point(33.749, -84.288)) - 9.25) < 0.1
