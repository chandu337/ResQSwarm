"""Deterministic geographic distance helpers."""

import math
from decimal import ROUND_HALF_UP, Decimal

from app.models import GeographicLocation

EARTH_RADIUS_KM = 6371.0088


def haversine_km(origin: GeographicLocation, destination: GeographicLocation) -> Decimal:
    """Compute great-circle distance in kilometers between two coordinates."""
    lat1 = math.radians(origin.latitude)
    lon1 = math.radians(origin.longitude)
    lat2 = math.radians(destination.latitude)
    lon2 = math.radians(destination.longitude)

    dlat = lat2 - lat1
    dlon = lon2 - lon1

    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    distance = Decimal(str(EARTH_RADIUS_KM * c))
    return distance.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
