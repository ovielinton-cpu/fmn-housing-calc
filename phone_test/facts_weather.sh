#!/bin/bash
# The real service, asked with the app's own code (weather.py), as the app on a phone asks it.
pip install -q certifi; mkdir -p out
python3 - <<'PY'
import sys, time
sys.path.insert(0, ".")
import towns, weather
now = time.time()
for name, country in (("Festac", "NG"), ("Kano", "NG"), ("Accra", "GH"), ("Oslo", "NO")):
    place = weather.town(towns.to_keep(towns.find(name, country)[0]))
    what, text, later, made = weather.ask(place["lat"], place["lon"], "2.2.0")
    kept = weather.read(text, now, later, made) if what == "new" else None
    print("REAL", name, what, len(text), "bytes", "| made", made, "| next question in", round((weather.next_time(now, later) - now) / 3600, 2), "h")
    if kept:
        here = weather.right_now(kept, place, now)
        print("REAL   now:", here, "|", weather.news(kept, place, now), "|", weather.advice(kept, place, now))
        print("REAL   days:", [(str(d["day"])[:10], d["words"], d.get("high"), d.get("low")) if isinstance(d, dict) else d for d in weather.days(kept, place, now)][:4])
        print("REAL   asked again with the date:", weather.ask(place["lat"], place["lon"], "2.2.0", made)[0])
    time.sleep(1)
PY
