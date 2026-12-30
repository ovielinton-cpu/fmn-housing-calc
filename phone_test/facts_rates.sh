#!/bin/bash
# Are the free services for the rates of the day reachable, how large are the answers, and do they agree?
mkdir -p out
{
date -u
for u in https://open.er-api.com/v6/latest/USD https://latest.currency-api.pages.dev/v1/currencies/usd.json https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@latest/v1/currencies/usd.json; do
  n=$(echo "$u" | md5sum | cut -c1-6)
  curl -sS -m 30 -o "/tmp/$n.json" -D "/tmp/$n.head" -w "$u: %{http_code}, %{size_download} bytes, %{time_total} s\n" "$u"
  curl -sS -m 30 -H 'Accept-Encoding: gzip' -o /dev/null -w "   packed: %{size_download} bytes\n" "$u"
  grep -i -E "^(cache-control|age|date|last-modified|access-control)" "/tmp/$n.head" | tr -d '\r'
  head -c 420 "/tmp/$n.json"; echo
done
pip install -q certifi
cat > /tmp/cmp.py <<'P'
import sys, json, hashlib, time
sys.path.insert(0, ".")
import countries
us = ["https://open.er-api.com/v6/latest/USD", "https://latest.currency-api.pages.dev/v1/currencies/usd.json", "https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@latest/v1/currencies/usd.json"]
d = [json.load(open("/tmp/" + hashlib.md5((u + "\n").encode()).hexdigest()[:6] + ".json")) for u in us]
a = d[0]["rates"]; b = {k.upper(): v for k, v in d[1]["usd"].items()}; c = {k.upper(): v for k, v in d[2]["usd"].items()}
print("first:", d[0].get("time_last_update_utc"), "next", d[0].get("time_next_update_utc"), "| second:", d[1]["date"], "| third:", d[2]["date"])
print("not there: first", [x for x in countries.CURRENCIES if x not in a], "second", [x for x in countries.CURRENCIES if x not in b])
rows = sorted(((abs(b[x] / a[x] - 1), x, a[x], b[x]) for x in countries.CURRENCIES if x in a and x in b), reverse=True)
print("largest differences:"); [print(f"  {x}: {p:.2f} against {q:.2f}, {100 * r:.2f} %") for r, x, p, q in rows[:16]]
for x in ("NGN", "GHS", "KES", "EUR", "GBP", "XOF", "ZAR", "CAD", "CNY", "AED", "ZWL", "ZWG", "SDG", "AOA"): print(x, a.get(x), b.get(x), c.get(x))
P
python3 /tmp/cmp.py
} 2>&1 | tee out/facts_rates.txt
