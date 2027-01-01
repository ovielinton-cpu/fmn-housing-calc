"""Today's rates: what one country's money is worth in another's. The rules, without a screen (rates_page.py has that).

The rates come once a day from a free service. The last ones are kept, so the page works without internet too: it says
from which day they are."""
import datetime
import json
import math

import countries

# currency-api: free for every use, also for a picture that somebody shares (CC0), from two places. The other one is
# asked when neither answers; it wants its name, with a link, on every page that shows its rates.
FIRST = "https://latest.currency-api.pages.dev/v1/currencies/usd.json"
AGAIN = "https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@latest/v1/currencies/usd.json"
OTHER = "https://open.er-api.com/v6/latest/USD"
SOURCES = {1: ("Rates By Exchange Rate API", "https://www.exchangerate-api.com"), 2: ("Rates: currency-api", "https://github.com/fawazahmed0/exchange-api")}
NOT_SURE = {"SYP", "KPW"}  # the services don't agree about these at all
FAVOURITES = ("USD", "EUR", "GBP", "CNY", "AED", "CAD", "ZAR", "XOF", "GHS", "NGN", "KES")
# "$" stands for twenty kinds of money: these are the ones that may carry their sign alone.
WELL_KNOWN = {"$": "USD", "£": "GBP", "¥": "JPY", "₹": "INR", "kr": "SEK", "R$": "BRL", "FCFA": "XOF"}
KEEP_DAYS = 45


def read(text, now):
    """What a service answered, as {"day": the day of these rates, "next": when there are newer ones (seconds), "by":
    whose they are, "rates": {"NGN": how many naira one US dollar is, ...}}. None when it isn't that."""
    try:
        got = json.loads(text)
    except (TypeError, ValueError):
        return None
    if not isinstance(got, dict):
        return None
    if isinstance(got.get("rates"), dict) and got.get("base_code") == "USD":
        raw, by = got["rates"], 1
        at, later = got.get("time_last_update_unix"), got.get("time_next_update_unix")
        day = datetime.datetime.fromtimestamp(at, datetime.timezone.utc).date() if isinstance(at, (int, float)) and at > 1.6e9 else datetime.date.fromtimestamp(now)
        later = later if isinstance(later, (int, float)) and now < later < now + 3 * 86400 else now + 12 * 3600
    elif isinstance(got.get("usd"), dict):
        raw, by, today = {str(k).upper(): v for k, v in got["usd"].items()}, 2, datetime.datetime.fromtimestamp(now, datetime.timezone.utc).date()
        try:
            day = min(datetime.date.fromisoformat(str(got.get("date"))), today)
        except ValueError:
            day = today
        # tomorrow there are newer ones; when these are from yesterday, today's come in a few hours
        later = (datetime.datetime.combine(today + datetime.timedelta(days=1), datetime.time(1), datetime.timezone.utc).timestamp() if day == today else now + 5 * 3600)
    else:
        return None
    good = {c: float(v) for c, v in raw.items() if c in countries.CURRENCIES and c not in NOT_SURE and isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v > 0}
    good["USD"] = 1.0
    if len(good) < 50:
        return None
    return {"day": day.isoformat(), "next": int(later), "by": by, "rates": good}


def sound(saved):
    """The kept rates, or None when there are none that can be used."""
    try:
        d = json.loads(saved) if isinstance(saved, str) else saved
        datetime.date.fromisoformat(d["day"])
        rates = {c: float(v) for c, v in d["rates"].items() if c in countries.CURRENCIES and float(v) > 0}
        return {"day": d["day"], "next": int(d.get("next") or 0), "by": int(d.get("by") or 1), "rates": rates} if len(rates) > 1 else None
    except (TypeError, ValueError, KeyError, AttributeError):
        return None


def due(kept, now):
    """Is it time to ask for new ones?"""
    return kept is None or now >= kept["next"]


def worth(rates, a, b):
    """How much of b one a is. None when one of them has no rate."""
    return rates[b] / rates[a] if rates.get(a) and rates.get(b) else None


def really(rates, a, b, gave, got):
    """You gave so much of a, and got so much of b: how good was that, against the rate of the day?
    {"way": which of the two is counted as 1, "each": what you got or paid for it, "today": what it is worth, "less": so much of b
    less than at the rate of the day, "percent": below 0 you got less}. None without both amounts, or without a rate."""
    now = worth(rates, a, b)
    if not now or gave <= 0 or got <= 0:
        return None
    fair, mine = gave * now, got / gave
    big = now >= 1  # 1 dollar for 1,360 naira says more than 1 naira for 0.00074 dollars
    return {"way": a if big else b, "in": b if big else a, "each": mine if big else 1 / mine, "today": now if big else 1 / now, "less": fair - got, "percent": (got / fair - 1) * 100}


def remember(history, new, codes):
    """{day: {currency: rate}}: a few currencies are enough, for "since yesterday" and the small picture of the weeks."""
    history = {d: r for d, r in (history or {}).items() if isinstance(d, str) and len(d) == 10 and isinstance(r, dict)}
    history[new["day"]] = {c: float(f"{new['rates'][c]:.7g}") for c in sorted(set(codes) | {"USD"}) if c in new["rates"]}
    return {d: history[d] for d in sorted(history)[-KEEP_DAYS:]}


def line(history, a, b):
    """[(day, how much of b one a was)], the oldest first."""
    return [(d, w) for d in sorted(history or {}) for w in [worth(history[d], a, b)] if w]


def change(history, day, a, b):
    """Against the last day before this one: (that day, the difference). None when there is none."""
    before = [(d, w) for d, w in line(history, a, b) if d < day]
    now = [w for d, w in line(history, a, b) if d == day]
    return (before[-1][0], now[0] - before[-1][1]) if before and now else None


def favourites(saved, own):
    """The currencies in your list, the way you chose them. At first the ones people ask for most."""
    try:
        mine = [c for c in (json.loads(saved) if saved else []) if c in countries.CURRENCIES and c != own]
    except (TypeError, ValueError):
        mine = []
    return list(dict.fromkeys(mine)) or [c for c in FAVOURITES if c != own][:7]


# ---- writing
def number(value):
    """1,366.02 and 8.65 and 0.00073: always enough figures to tell something."""
    v = abs(value)
    if v >= 1 or v == 0:
        return f"{value:,.2f}"
    places = min(9, 1 - math.floor(math.log10(v)))
    return f"{value:.{max(2, places)}f}"


def written(value, code):
    """₦1,366.02 or $36.60, but 1,860.40 CAD: "$" alone would be taken for US dollars."""
    sign = countries.CURRENCIES[code][1]
    alone = WELL_KNOWN.get(sign, code if sum(c[1] == sign for c in countries.CURRENCIES.values()) == 1 else "") == code
    decimals = countries.CURRENCIES[code][2]
    text = number(value) if decimals or abs(value) < 100 else f"{value:,.0f}"
    if not alone or sign == code:
        return f"{text} {code}"
    return f"{countries.Money(code).front}{text}"


def day_words(day, today):
    d = datetime.date.fromisoformat(day)
    return "today" if d == today else "yesterday" if d == today - datetime.timedelta(days=1) else f"{d.day} {d.strftime('%B')}"


# ---- asking
def ask(url, seconds=12):
    """Runs beside the app (in a thread of its own)."""
    import ssl
    import urllib.request
    try:
        import certifi
        safe = ssl.create_default_context(cafile=certifi.where())
    except Exception:
        safe = ssl.create_default_context()
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Linton Finance Hub", "Accept": "application/json"}), timeout=seconds, context=safe) as answer:
        return answer.read(900_000).decode("utf-8", "replace")


def newest(now, asking=ask):
    """New rates from the first service that has them, or None."""
    for url in (FIRST, AGAIN, OTHER):
        try:
            got = read(asking(url), now)
        except Exception:
            got = None
        if got is not None:
            return got
    return None
