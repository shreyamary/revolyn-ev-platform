"""Nearby vehicle stations and battery providers, from the same database."""
import math
from .db import connect
from .services import rows, serviced

def distance_km(lat1, lng1, lat2, lng2):
    """Straight-line (haversine) distance between two points on Earth."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lng2 - lng1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(a))

def nearby(latitude=None, longitude=None, pin_code=None, radius=10, category="all"):
    """Search around coordinates, or list everything in one PIN code."""
    if category not in ("all", "vehicles", "batteries"):
        raise ValueError("Unknown category.")
    c = connect()
    here = None
    if pin_code:
        if not serviced(c, pin_code):
            return {"error": "We do not serve that PIN code."}
    else:
        here, radius = (float(latitude), float(longitude)), float(radius)
        if not (-90 <= here[0] <= 90 and -180 <= here[1] <= 180 and 0 < radius <= 500):
            raise ValueError("Invalid location or radius.")
    places = []
    if category != "batteries":
        stations = {}  # vehicles parked at the same point form one station
        for v in rows(c, "SELECT * FROM vehicles WHERE status='available' AND latitude IS NOT NULL AND longitude IS NOT NULL"):
            key = (v["latitude"], v["longitude"], v["pin_code"])
            station = stations.setdefault(key, {"kind": "station", "name": f"EV station, PIN {v['pin_code']}", "latitude": key[0],
                                                "longitude": key[1], "pin_code": key[2], "vehicles": []})
            station["vehicles"].append({k: v[k] for k in ("id", "name", "type", "vehicle_number", "status")})
        places += stations.values()
    if category != "vehicles":
        for p in rows(c, "SELECT id, name, contact_number, address, pin_code, latitude, longitude FROM battery_providers "
                         "WHERE is_active=1 AND latitude IS NOT NULL AND longitude IS NOT NULL"):
            p["kind"] = "provider"
            p["batteries"] = rows(c, "SELECT id, name, capacity, capacity_unit, voltage, price, total_units units FROM batteries "
                                     "WHERE provider_id=? AND status='available' AND total_units>0", p["id"])
            places.append(p)
    if pin_code:
        return {"places": [p for p in places if p["pin_code"] == str(pin_code)]}
    for p in places:
        p["distance_km"] = round(distance_km(*here, p["latitude"], p["longitude"]), 2)
    return {"places": sorted((p for p in places if p["distance_km"] <= radius), key=lambda p: p["distance_km"])}
