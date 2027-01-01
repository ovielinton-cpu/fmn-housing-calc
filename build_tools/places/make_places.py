"""Makes places.py, the towns of the world for the weather, from the GeoNames collection (CC BY 4.0).
    pip install geonamescache tzdata
    python build_tools/places/make_places.py
Every town with more than 15,000 people, in Africa more than 5,000, and at least the 150 largest places of each country."""
import collections
import datetime
import json
import sys
import zoneinfo
from pathlib import Path

import geonamescache

HERE = Path(__file__).resolve()
APP = HERE.parents[2]
sys.path.insert(0, str(APP))
import countries  # noqa: E402

DATA = Path(geonamescache.__file__).parent / "data"
YEARS = (2026, 2038)
# What people also call them.
ALSO = {"Köln": "Cologne", "Sevilla": "Seville", "Torino": "Turin", "Napoli": "Naples", "Genova": "Genoa", "Firenze": "Florence", "Venezia": "Venice", "Milano": "Milan", "Roma": "Rome", "München": "Munich", "Wien": "Vienna",
        "Antwerpen": "Antwerp", "Gent": "Ghent", "Brugge": "Bruges", "Mumbai": "Bombay", "Kolkata": "Calcutta", "Chennai": "Madras", "Bengaluru": "Bangalore", "Ho Chi Minh City": "Saigon", "Kyiv": "Kiev", "Yangon": "Rangoon",
        "Ile-Ife": "Ife", "Ebute Ikorodu": "Ikorodu", "Praha": "Prague", "Warszawa": "Warsaw", "Lisboa": "Lisbon", "Den Haag": "The Hague", "Zürich": "Zurich", "Genève": "Geneva", "Makkah": "Mecca", "Al Madīnah": "Medina"}


def rule(zone):
    """[(the hour since 1970, minutes before Greenwich), ...] with a new line for every time the clocks change."""
    z, out = zoneinfo.ZoneInfo(zone), []
    hour, end = (int(datetime.datetime(y, 1, 1, tzinfo=datetime.timezone.utc).timestamp()) // 3600 for y in YEARS)

    def minutes(h):
        return round(datetime.datetime.fromtimestamp(h * 3600, z).utcoffset().total_seconds() / 60)
    out.append((0, minutes(hour)))
    while hour < end:
        later = min(hour + 24 * 7, end)
        if minutes(later) != out[-1][1] or minutes(hour) != out[-1][1]:
            a, b = hour, later
            while b - a > 1:
                mid = (a + b) // 2
                a, b = (mid, b) if minutes(mid) == out[-1][1] else (a, mid)
            out.append((b, minutes(b)))
            hour = b
            continue
        hour = later
    return ";".join(f"{h}:{m}" for h, m in out)


def main():
    large, middle, small = (json.loads((DATA / f"cities{n}.json").read_text(encoding="utf-8")) for n in (15000, 5000, 1000))
    africa = {c for c, v in json.loads((DATA / "countries.json").read_text(encoding="utf-8")).items() if v.get("continentcode") == "AF"}
    pick = dict(large)
    pick.update({k: v for k, v in middle.items() if v["countrycode"] in africa})
    by = collections.defaultdict(list)
    for k, v in small.items():
        by[v["countrycode"]].append((v["population"], k))
    for many in by.values():
        pick.update({k: small[k] for _p, k in sorted(many, reverse=True)[:150]})
    towns = collections.defaultdict(list)
    for v in pick.values():
        if v["countrycode"] in countries.COUNTRIES:
            towns[v["countrycode"]].append(v)
    rules = {}
    for v in pick.values():
        rules.setdefault(v["timezone"], None)
    rules = {z: rule(z) for z in sorted(rules)}
    lines = sorted(set(rules.values()), key=lambda r: (len(r), r))
    size = lambda p: min(9, max(0, sum(p >= 1000 * n for n in (5, 15, 50, 100, 250, 500, 1000, 3000, 8000))))
    out = []
    for c in sorted(towns):
        out.append("*" + c)
        for v in sorted(towns[c], key=lambda v: (-v["population"], v["name"])):
            name = v["name"].replace("|", " ").strip()
            out.append("|".join([name + (f"={ALSO[name]}" if name in ALSO else ""), f"{v['latitude']:.2f}", f"{v['longitude']:.2f}", str(lines.index(rules[v["timezone"]])), str(size(v["population"]))]))
    text = '"""The towns of the world, for the weather. Made by build_tools/places/make_places.py: don\'t change it by hand.\n\nThe towns: GeoNames (geonames.org), CC BY 4.0. How clocks change: the time zone database of IANA."""\n'
    text += "# the hour since 1970 from which a clock stands so many minutes before Greenwich\nCLOCKS = (\n" + "".join(f'    "{r}",\n' for r in lines) + ")\n"
    text += "# name=other name|north|east|which clock|how large (0 to 9), the largest first; * begins a country\nTOWNS = \"\"\"\\\n" + "\n".join(out) + "\n\"\"\"\n"
    (APP / "places.py").write_text(text, encoding="utf-8")
    print(len(pick), "towns", len(lines), "clocks", len(text), "characters")


if __name__ == "__main__":
    main()
