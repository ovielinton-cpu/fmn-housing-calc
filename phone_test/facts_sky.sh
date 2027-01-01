#!/bin/bash
# What the forecast says about Lagos now, what else it tells (how sure it is), and what the airports of Nigeria measure.
mkdir -p out
python3 - <<'PY'
import json, time, urllib.request, collections, datetime
UA = {"User-Agent": "LintonFinanceHub/2.2.0 https://play.google.com/store/apps/details?id=com.linton.naira_finance_hub"}
def get(url, **h):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={**UA, **h}), timeout=40) as a: return a.status, a.read().decode("utf-8", "replace"), dict(a.headers)
    except Exception as ex: return getattr(ex, "code", 0), str(ex), {}
print("NOW", datetime.datetime.utcnow())
for name, lat, lon in (("Ajeromi-Ifelodun", 6.45, 3.33), ("Apapa", 6.45, 3.36), ("Amuwo-Odofin", 6.47, 3.28), ("Ikeja", 6.6, 3.34)):
    s, t, h = get(f"https://api.met.no/weatherapi/locationforecast/2.0/complete?lat={lat}&lon={lon}")
    d = json.loads(t)["properties"]; print("PLACE", name, s, "updated", d["meta"]["updated_at"], "units", list(d["meta"]["units"]) if name.startswith("Aj") else "")
    for x in d["timeseries"][:14]:
        i = x["data"]["instant"]["details"]; n = x["data"].get("next_1_hours") or {}; six = x["data"].get("next_6_hours") or {}
        print("  ", x["time"], i["air_temperature"], "cloud", i.get("cloud_area_fraction"), "low", i.get("cloud_area_fraction_low"), "mid", i.get("cloud_area_fraction_medium"), "high", i.get("cloud_area_fraction_high"), "|", n.get("summary"), n.get("details"), "| 6h:", six.get("summary"), six.get("details"))
    time.sleep(1)
ids = "DNMM,DNAA,DNKN,DNPO,DNEN,DNIB,DNIL,DNJO,DNKA,DNMA,DNSO,DNYO,DNCA,DNBE,DNIM,DNKT,DNZA,DNBI,DNBC,DNGO,DNAK,DNAS,DNSU,DNMN,DGAA,HKJK,FAOR,GOBD"
s, t, h = get(f"https://aviationweather.gov/api/data/metar?ids={ids}&format=json&hours=24")
print("METAR", s, len(t), {k: v for k, v in h.items() if k.lower() in ("access-control-allow-origin", "cache-control", "content-type", "x-ratelimit-limit")})
try:
    rows = json.loads(t); by = collections.defaultdict(list)
    for r in rows: by[r["icaoId"]].append(r)
    for k, v in sorted(by.items()):
        v.sort(key=lambda r: r["obsTime"]); print("STATION", k, v[-1].get("name"), v[-1]["lat"], v[-1]["lon"], "|", len(v), "in 24 h | last", datetime.datetime.utcfromtimestamp(v[-1]["obsTime"]), "|", v[-1]["rawOb"])
    for r in by.get("DNMM", [])[-14:]: print("LAGOS", r["rawOb"])
    print("KEYS", sorted(rows[0]))
except Exception as ex: print("bad", ex, t[:300])
s, t, h = get("https://aviationweather.gov/data/cache/metars.cache.csv.gz"); print("CACHE", s, len(t), h.get("Content-Type"))
s, t, h = get("https://tgftp.nws.noaa.gov/data/observations/metar/stations/DNMM.TXT"); print("TGFTP", s, t[:200].replace("\n", " | "), h.get("Access-Control-Allow-Origin"))
PY
