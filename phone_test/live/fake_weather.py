"""A forecast in the form that MET Norway documents, made up: for the tests, so that nobody asks the real service."""
import json
import math
import time

HOUR = 3600


def made_up(now, days_=9, **more):
    """A forecast in the form of MET Norway, for tests only: a rule gives the code and the rain of each hour."""
    rule = more.get("rule") or (lambda hour: ("partlycloudy", 0.0))
    first, out = int(now // HOUR), []
    for n in range(0, days_ * 24):
        hour = first + n
        if n > 58 and hour % 6:
            continue
        long = 1 if n < 58 else 6
        t = more.get("mean", 29) + more.get("swing", 5) * math.sin((hour % 24 - 8) / 24 * 2 * math.pi)
        code, mm = rule(hour)
        one = {"instant": {"details": {"air_pressure_at_sea_level": 1011.0, "air_temperature": round(t, 1), "cloud_area_fraction": more.get("cloud", 50.0), "relative_humidity": more.get("humid", 75.0), "wind_from_direction": 210.0, "wind_speed": more.get("wind", 2.4)}}}
        name = code + ("_day" if 5 <= hour % 24 < 17 else "_night") if code in ("clearsky", "fair", "partlycloudy") or "showers" in code else code
        one[f"next_{long}_hours"] = {"summary": {"symbol_code": name}, "details": {"precipitation_amount": mm}}
        out.append({"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(hour * HOUR)), "data": one})
    return json.dumps({"type": "Feature", "geometry": {"type": "Point", "coordinates": [3.39, 6.45, 6]}, "properties": {"meta": {"updated_at": "2027-01-01T06:40:21Z", "units": {}}, "timeseries": out}})
