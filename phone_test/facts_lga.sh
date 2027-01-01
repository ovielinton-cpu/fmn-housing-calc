#!/bin/bash
# The states and local governments of Nigeria, from GeoNames (CC BY 4.0), and the town where each government sits.
mkdir -p out; curl -sSL -o NG.zip https://download.geonames.org/export/dump/NG.zip; unzip -o -q NG.zip NG.txt; ls -la NG.txt
python3 - <<'PY'
import collections
rows = [l.rstrip("\n").split("\t") for l in open("NG.txt", encoding="utf-8")]
K = "id name ascii also lat lon cls code country cc2 a1 a2 a3 a4 pop elev dem zone mod".split()
rows = [dict(zip(K, r)) for r in rows]
print("rows", len(rows), collections.Counter(r["cls"] + "." + r["code"] for r in rows if r["cls"] in "AP").most_common(25))
for r in rows:
    if r["cls"] == "A" and r["code"] == "ADM1": print("ADM1", r["a1"], r["name"], r["lat"], r["lon"], sep="|")
towns = collections.defaultdict(list)
for r in rows:
    if r["cls"] == "P" and r["a2"]: towns[r["a1"], r["a2"]].append(r)
for r in rows:
    if r["cls"] == "A" and r["code"] == "ADM2":
        t = towns.get((r["a1"], r["a2"]), [])
        seat = [x for x in t if x["code"] in ("PPLA2", "PPLA", "PPLC")]
        big = sorted(t, key=lambda x: -int(x["pop"] or 0))[:2]
        say = lambda x: f"{x['name']}:{x['code']}:{x['pop']}:{x['lat']}:{x['lon']}"
        print("ADM2", r["a1"], r["a2"], r["id"], r["name"], r["also"][:70], r["lat"], r["lon"], r["pop"], ";".join(map(say, seat[:2])), ";".join(map(say, big)), len(t), sep="|")
PY
