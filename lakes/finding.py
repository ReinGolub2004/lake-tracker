"""Find the right lake when many share a name.

Michigan alone has more than 200 lakes called Mud Lake, so a name and a state
are not enough. These use the location too.
"""
from math import asin, cos, radians, sin, sqrt

from lakes.models import Lake

# Two points this far apart can still be the same lake: big ones are long,
# and a gauge is often at the dam, at one end
SAME_LAKE_KM = 30


def distance_km(lat1, lon1, lat2, lon2):
    """Distance between two points on the Earth (the haversine formula)."""
    lat1, lon1, lat2, lon2 = map(radians, (lat1, lon1, lat2, lon2))
    a = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 12742 * asin(sqrt(a))


def find_lake(name, state, latitude, longitude):
    """The closest lake with this name and state, or None if there isn't one nearby."""
    if latitude is None or longitude is None:
        return None

    closest = None
    shortest = SAME_LAKE_KM
    for lake in Lake.objects.filter(name=name, state=state).exclude(latitude=None):
        distance = distance_km(latitude, longitude, lake.latitude, lake.longitude)
        if distance < shortest:
            closest = lake
            shortest = distance
    return closest
