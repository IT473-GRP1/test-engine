"""Placeholder geocoder.

Real geocoding isn't in scope yet, so an address gets stable pseudo-random coordinates
within about 15 km of the warehouse, derived from a hash of the address. The same
address always maps to the same point, so routes are repeatable. Replace geocode()
with a real service (for example Amazon Location Service) when one is chosen.
"""

import hashlib

from app.config import get_settings

SPREAD_DEGREES = 0.28


def geocode(address: str) -> tuple[float, float]:
    s = get_settings()
    digest = hashlib.sha256(" ".join(address.lower().split()).encode()).digest()
    r1 = int.from_bytes(digest[:4]) / 2**32
    r2 = int.from_bytes(digest[4:8]) / 2**32
    lat = s.warehouse_lat + (r1 - 0.5) * SPREAD_DEGREES
    lng = s.warehouse_lng + (r2 - 0.5) * SPREAD_DEGREES
    return round(lat, 6), round(lng, 6)
