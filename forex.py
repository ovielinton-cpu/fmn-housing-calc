"""Trading, without a screen: how large a trade may be, what the journal says, the money that lies with a broker, when the
markets are open, and the days of the big news. The pages are in trade_page.py, the link to MT5 in mt5_link.py.

Nothing here trades, and nothing here gives advice: it only counts."""
import calendar
import datetime
import json
import math
import re

import rates as money_rates

UTC = datetime.timezone.utc
DAY = 86400


def _num(x):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return 0.0
    return x if math.isfinite(x) else 0.0


def _words(x, most):
    return " ".join(str(x or "").split())[:most]


# ---------------------------------------------------------------------------
# WHAT IS TRADED
# ---------------------------------------------------------------------------
# symbol: (name, how much of it one lot is, in what). Brokers can differ in the last ones, so the number can be changed.
OTHERS = {"XAUUSD": ("Gold", 100, "ounces"), "XAGUSD": ("Silver", 5000, "ounces"), "BTCUSD": ("Bitcoin", 1, "bitcoin"), "ETHUSD": ("Ethereum", 1, "ether"), "US30": ("Dow Jones", 1, "index"), "USTEC": ("Nasdaq 100", 1, "index"),
          "US500": ("S&P 500", 1, "index"), "USOIL": ("Oil (WTI)", 1000, "barrels"), "UKOIL": ("Oil (Brent)", 1000, "barrels")}
PAIRS = ("EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD", "USDCHF", "NZDUSD", "GBPJPY", "EURJPY", "EURGBP", "AUDJPY", "CADJPY", "CHFJPY", "NZDJPY", "EURAUD", "EURCAD", "EURCHF", "EURNZD", "GBPAUD", "GBPCAD", "GBPCHF",
         "GBPNZD", "AUDCAD", "AUDCHF", "AUDNZD", "NZDCAD", "NZDCHF", "CADCHF", "USDZAR", "USDSGD", "USDTRY", "USDMXN", "USDCNH")
SYMBOLS = ("XAUUSD", *PAIRS[:5], "BTCUSD", "US30", "USTEC", "US500", "XAGUSD", "ETHUSD", "USOIL", "UKOIL", *PAIRS[5:])
ACCOUNTS = ("USD", "USC", "EUR", "GBP", "NGN", "ZAR", "KES", "GHS")  # (USC: a cent account)
STEP = 0.01  # the smallest lot


def known(symbol):
    return symbol in OTHERS or symbol in PAIRS


def name_of(symbol):
    return OTHERS[symbol][0] if symbol in OTHERS else f"{symbol[:3]}/{symbol[3:]}" if symbol in PAIRS else symbol


def lot_of(symbol, own=None):
    """How much one lot is: what you typed in for it, or what is usual."""
    mine = _num((own or {}).get(symbol))
    return mine if mine > 0 else float(OTHERS[symbol][1]) if symbol in OTHERS else 100_000.0


def quote_of(symbol):
    """The money in which the price is written."""
    return symbol[3:6] if symbol in PAIRS else "USD"


def pip_of(symbol):
    """Only for pairs of currencies. With gold every broker calls something else a pip, so there the price itself is used."""
    return None if symbol not in PAIRS else 0.01 if symbol.endswith("JPY") else 0.0001


def plain_money(account):
    """A cent account counts in cents of a dollar."""
    return "USD" if account == "USC" else account


def one_move(symbol, account, price, rates, own=None):
    """What a move of 1.0 in the price is worth for one lot, in the money of the account. None when a rate is missing.
    On a cent account one lot is a hundredth, and the money is counted in cents: so the number is the same."""
    quote, money = quote_of(symbol), plain_money(account)
    if quote == money:
        rate = 1.0
    elif symbol in PAIRS and symbol[:3] == money and price > 0:
        rate = 1 / price
    else:
        rate = money_rates.worth(rates or {}, quote, money)
    return lot_of(symbol, own) * rate if rate else None


def size(symbol, account, risk, entry, stop, target=0.0, leverage=0, rates=None, own=None):
    """How large the trade may be so that no more than risk is lost at the stop: {"lots", "small": even the smallest lot would
    lose more, "buy", "loss": what is lost at the stop with these lots, "win", "times": how many times the loss the target
    is, "pips", "move": what one pip (or a move of 1.0) is worth, "margin"}. None as long as something is missing; a word
    when it can't be: "stop", "target" or "rate"."""
    risk, entry, stop, target, leverage = (_num(x) for x in (risk, entry, stop, target, leverage))
    if min(risk, entry, stop) <= 0:
        return None
    if abs(entry - stop) < entry * 1e-7:
        return "stop"
    buy = stop < entry
    if target > 0 and (target <= entry if buy else target >= entry):
        return "target"
    one = one_move(symbol, account, entry, rates, own)
    if not one:
        return "rate"
    far = abs(entry - stop)
    exact = risk / (one * far)
    lots = math.floor(exact / STEP + 1e-6) * STEP
    small = lots < STEP / 2
    lots = round(STEP if small else min(lots, 10_000.0), 2)
    pip = pip_of(symbol)
    return {"lots": lots, "small": small, "buy": buy, "loss": lots * one * far, "win": lots * one * abs(target - entry) if target > 0 else None, "times": abs(target - entry) / far if target > 0 else None,
            "pips": far / pip if pip else None, "move": lots * one * (pip or 1.0), "margin": lots * one * entry / leverage if leverage > 0 else None}


def typed_price(text, symbol=""):
    """2,034.55 and 1.08550 and 2034,55"""
    text = str(text or "").strip().replace(" ", "")
    if re.fullmatch(r"\d+,\d{1,2}", text) or re.fullmatch(r"\d,\d{3,5}", text) and symbol in PAIRS:
        text = text.replace(",", ".")
    return max(0.0, _num(text.replace(",", "")))


def written(value, account):
    """-$4.20, or -420 USC on a cent account"""
    sign = "−" if value < -0.004 else ""
    if account == "USC":
        return f"{sign}{abs(value):,.0f} USC" if abs(value) >= 100 or abs(value - round(value)) < 0.05 else f"{sign}{abs(value):,.1f} USC"
    try:
        return sign + money_rates.written(abs(value), account)
    except KeyError:
        return f"{sign}{abs(value):,.2f} {account}"


def signed(value, account):
    return ("+" if value > 0.004 else "") + written(value, account)


def worth(value, account, own, rates):
    """That money in your own (None when there is no rate)."""
    rate = money_rates.worth(rates or {}, plain_money(account), own)
    return None if rate is None else value * rate / (100 if account == "USC" else 1)


# ---------------------------------------------------------------------------
# THE JOURNAL
# ---------------------------------------------------------------------------
KEEP = 3000
FIELDS = ("id", "sym", "side", "lots", "in", "out", "a", "b", "net", "mod", "magic", "why", "risk", "how", "cur", "acc", "own", "note", "plan", "feel")
NUMBERS = {"side": 1, "lots": 0.0, "in": 0, "out": 0, "a": 0.0, "b": 0.0, "net": 0.0, "magic": 0, "risk": 0.0}
MINE = ("own", "note", "plan", "feel")  # what you write yourself about a trade: nothing that comes from MT5 changes it
FEELINGS = (("calm", "Calm"), ("hurry", "In a hurry"), ("afraid", "Afraid"), ("greedy", "Greedy"), ("angry", "Angry after a loss"), ("tired", "Tired"))


def pack(trades):
    """As short as it can be: many trades have to fit."""
    def row(t):
        one = [t.get(f, NUMBERS.get(f, "")) for f in FIELDS]
        while one and one[-1] == "":
            one.pop()
        return one
    return json.dumps([row(t) for t in trades], ensure_ascii=False, separators=(",", ":"))


def unpack(text):
    """The trades, the newest first, without anything that isn't in order."""
    try:
        rows = json.loads(text) if isinstance(text, str) else text
    except ValueError:
        return []
    out, ids = [], set()
    for r in rows if isinstance(rows, list) else ():
        if not isinstance(r, list) or len(r) < 9:
            continue
        t = {f: (r[k] if k < len(r) else NUMBERS.get(f, "")) for k, f in enumerate(FIELDS)}
        for f, empty in NUMBERS.items():
            t[f] = type(empty)(_num(t[f]))
        for f in FIELDS:
            if f not in NUMBERS:
                t[f] = str(t[f] if t[f] is not None else "")[:300 if f == "note" else 60]
        if not t["id"] or t["id"] in ids or not t["sym"] or t["out"] <= 0:
            continue
        t["side"] = 1 if t["side"] >= 0 else -1
        if t["mod"] == f"Robot {t['magic']}":  # so it was called in Build 83
            t["mod"] = f"EA {t['magic']}"
        ids.add(t["id"])
        out.append(t)
    return sorted(out, key=lambda t: (-t["out"], t["id"]))


def merge(have, new, most=KEEP):
    """New ones from MT5 come in, and what you wrote yourself about a trade stays. Returns (all, the ones that are new)."""
    known_ones = {t["id"]: t for t in have}
    fresh = []
    for t in new:
        old = known_ones.get(t["id"])
        if old is None:
            fresh.append(t)
        known_ones[t["id"]] = {**{k: "" for k in MINE}, **t, **{k: old[k] for k in MINE if old and old.get(k)}}
    return sorted(known_ones.values(), key=lambda t: (-t["out"], t["id"]))[:most], sorted((known_ones[t["id"]] for t in fresh), key=lambda t: -t["out"])


def by_hand(number, symbol, side, net, out, account="USD", lots=0.0, began=0, module="", note="", plan="", feel=""):
    """A trade that you type in yourself."""
    return {**{f: "" for f in FIELDS}, **NUMBERS, "id": f"h-{number}", "sym": _words(symbol, 20).upper().replace(" ", ""), "side": 1 if side >= 0 else -1, "lots": _num(lots), "in": int(began or out), "out": int(out), "net": round(_num(net), 2), "mod": "By hand",
            "how": "typed", "cur": account, "acc": "typed", "own": _words(module, 40), "note": _words(note, 300), "plan": plan, "feel": feel}


def module_of(t):
    """The name of the EA or of its module, as it stands on the order; for your own trades the strategy that you gave it."""
    return t.get("own") or t.get("mod") or "Without a name"


def local_day(seconds):
    return datetime.date.fromtimestamp(seconds)


def since(trades, first, last=None):
    """Closed from that day on (your own days, not the broker's)."""
    return [t for t in trades if first <= local_day(t["out"]) and (last is None or local_day(t["out"]) <= last)]


def begin_of(period, today):
    """The first day of this week, this month or this year; "all": the beginning of time."""
    return {"day": today, "week": today - datetime.timedelta(days=today.weekday()), "month": today.replace(day=1), "year": today.replace(month=1, day=1)}.get(period, datetime.date(1970, 1, 2))


def numbers(trades):
    """What they say together. rate: how many of 100 were won. factor: what was won for each dollar lost (None: nothing was
    lost). r: how much each trade brought, counted in what was at risk. down: the deepest fall from a high point."""
    won, lost = [t["net"] for t in trades if t["net"] > 0], [t["net"] for t in trades if t["net"] < 0]
    gain, loss = sum(won), -sum(lost)
    top = now = down = 0.0
    row = {"won": 0, "lost": 0}
    best_row = {"won": 0, "lost": 0}
    for t in sorted(trades, key=lambda t: (t["out"], t["id"])):
        now += t["net"]
        top = max(top, now)
        down = max(down, top - now)
        if t["net"]:
            kind, other = ("won", "lost") if t["net"] > 0 else ("lost", "won")
            row[kind], row[other] = row[kind] + 1, 0
            best_row[kind] = max(best_row[kind], row[kind])
    rs = [t["net"] / t["risk"] for t in trades if t["risk"] > 0]
    n = len(won) + len(lost)
    return {"n": len(trades), "won": len(won), "lost": len(lost), "net": gain - loss, "gain": gain, "loss": loss, "rate": 100 * len(won) / n if n else 0.0, "factor": gain / loss if loss > 0 else None, "each": (gain - loss) / len(trades) if trades else 0.0,
            "win": gain / len(won) if won else 0.0, "lose": loss / len(lost) if lost else 0.0, "best": max((t["net"] for t in trades), default=0.0), "worst": min((t["net"] for t in trades), default=0.0), "down": down,
            "r": sum(rs) / len(rs) if rs else None, "r_sum": sum(rs), "r_n": len(rs), "in_row": best_row["won"], "lost_in_row": best_row["lost"]}


def factor_words(n):
    return "–" if not n["won"] and not n["lost"] else "No loss" if n["factor"] is None else f"{n['factor']:.2f}"


def modules(trades):
    """[(name, its numbers, its trades), ...], the one that earned most first."""
    there = {}
    for t in trades:
        there.setdefault(module_of(t), []).append(t)
    return sorted(((name, numbers(some), some) for name, some in there.items()), key=lambda m: (-m[1]["net"], m[0]))


def each_day(trades):
    """{day: [won or lost, how many trades]}"""
    out = {}
    for t in trades:
        one = out.setdefault(local_day(t["out"]), [0.0, 0])
        one[0] += t["net"]
        one[1] += 1
    return out


def curve(trades, most=60):
    """How the account grew, as at most so many points: [0, 5.0, 3.2, ...]"""
    line, now = [0.0], 0.0
    for t in sorted(trades, key=lambda t: (t["out"], t["id"])):
        now += t["net"]
        line.append(now)
    if len(line) <= most:
        return line
    return [line[round(k * (len(line) - 1) / (most - 1))] for k in range(most)]


def weeks_of(year, month):
    """The days of a month in weeks that begin on a Monday; None: another month."""
    return [[d if d.month == month else None for d in week] for week in calendar.Calendar(0).monthdatescalendar(year, month)]


def plan_says(trades, least=5):
    """Does it pay to keep to the plan? (each with the plan, each without it), or None as long as there are too few."""
    yes, no = [t["net"] for t in trades if t["plan"] == "yes"], [t["net"] for t in trades if t["plan"] == "no"]
    return (sum(yes) / len(yes), sum(no) / len(no), len(yes), len(no)) if len(yes) >= least and len(no) >= least else None


def accounts_in(trades):
    """The accounts that have trades, the one with the newest trade first: [(acc, cur), ...]"""
    return list(dict.fromkeys((t["acc"], t["cur"]) for t in trades))


def together(key, here, back):
    """What a backup adds to what this phone has. Both are the saved text; "" when there is nothing to change."""
    if not back:
        return ""
    if not here:
        return back
    if key == "trades":
        mine = unpack(here)
        known_ones = {t["id"] for t in mine}
        both, new = merge(mine, [t for t in unpack(back) if t["id"] not in known_ones])
        return pack(both) if new else ""
    if key in ("broker_moves", "broker_balances"):
        sound = sound_moves if key == "broker_moves" else sound_balances
        mine = sound(here)
        known_ones = {m["id"] for m in mine}
        new = [m for m in sound(back) if m["id"] not in known_ones]
        return json.dumps(mine + new, ensure_ascii=False, separators=(",", ":")) if new else ""
    return ""  # (settings and the link: what this phone has counts)


# ---------------------------------------------------------------------------
# THE LOSS LIMIT
# ---------------------------------------------------------------------------
def limits_now(trades, open_now, day, week, today):
    """What is gone of your limits: {"day": (lost, limit), "week": (lost, limit)}. Only for the limits that are set."""
    out = {}
    for name, limit in (("day", day), ("week", week)):
        if _num(limit) > 0:
            out[name] = (max(0.0, -(sum(t["net"] for t in since(trades, begin_of(name, today))) + _num(open_now))), _num(limit))
    return out


def limit_words(name, lost, limit, account):
    if lost >= limit:
        return f"Your limit for {'today' if name == 'day' else 'this week'} is reached. {'Come back tomorrow' if name == 'day' else 'Come back on Monday'}."
    return f"{written(limit - lost, account)} left {'today' if name == 'day' else 'this week'}"


# ---------------------------------------------------------------------------
# THE MONEY THAT LIES WITH A BROKER
# ---------------------------------------------------------------------------
def sound_moves(raw):
    """Money put in and taken out: [{"id", "kind": in or out, "mine": in your own money, "theirs": in dollars, "on", "who"}], the newest first."""
    try:
        raw = json.loads(raw) if isinstance(raw, str) else raw
    except ValueError:
        return []
    out = []
    for m in raw if isinstance(raw, list) else ():
        if isinstance(m, dict) and m.get("id") and m.get("kind") in ("in", "out") and _num(m.get("mine")) >= 0 and _num(m.get("theirs")) > 0 and re.fullmatch(r"\d{4}-\d\d-\d\d", str(m.get("on"))):
            out.append({"id": str(m["id"])[:40], "kind": m["kind"], "mine": _num(m["mine"]), "theirs": _num(m["theirs"]), "on": str(m["on"]), "who": _words(m.get("who"), 30)})
    return sorted(out, key=lambda m: (m["on"], m["id"]), reverse=True)


def typed_already(moves, kind, usd, at):
    """Did you write that down yourself, a few days before or after MT5 saw it?"""
    day = local_day(at)
    return any(m["kind"] == kind and abs(m["theirs"] - usd) <= 0.03 * usd and abs((datetime.date.fromisoformat(m["on"]) - day).days) <= 4 for m in moves)


def ledger(moves):
    """{"in", "out": in your own money, "usd_in", "usd_out", "rate_in", "rate_out": what a dollar cost you and brought you}"""
    a = {k: [sum(m[f] for m in moves if m["kind"] == k) for f in ("mine", "theirs")] for k in ("in", "out")}
    priced = {k: [sum(m[f] for m in moves if m["kind"] == k and m["mine"] > 0) for f in ("mine", "theirs")] for k in ("in", "out")}
    return {"in": a["in"][0], "out": a["out"][0], "usd_in": a["in"][1], "usd_out": a["out"][1], "rate_in": priced["in"][0] / priced["in"][1] if priced["in"][1] else None, "rate_out": priced["out"][0] / priced["out"][1] if priced["out"][1] else None}


def sound_balances(raw):
    """What lies there now, as you typed it in: [{"id", "who", "cur", "amount", "on"}]"""
    try:
        raw = json.loads(raw) if isinstance(raw, str) else raw
    except ValueError:
        return []
    return [{"id": str(b["id"])[:40], "who": _words(b.get("who"), 30) or "Broker", "cur": str(b.get("cur")) if str(b.get("cur")) in ACCOUNTS else "USD", "amount": _num(b.get("amount")), "on": str(b.get("on") or "")[:10]}
            for b in (raw if isinstance(raw, list) else ()) if isinstance(b, dict) and b.get("id") and _num(b.get("amount")) >= 0]


def lies_there(balances, linked):
    """What lies with the brokers: [(name, money, account, when), ...]. An account that is linked says it by itself; a demo is
    no money."""
    out = [(f"{one['srv'].split('-')[0] or 'Broker'} ({one['acc']})", one["eq"] or one["bal"], one["cur"], one["at"]) for one in (linked or {}).values() if not one.get("demo") and (one.get("eq") or one.get("bal"))]
    return out + [(b["who"], b["amount"], b["cur"], b["on"]) for b in balances]


# ---------------------------------------------------------------------------
# WHEN THE MARKETS ARE OPEN
# ---------------------------------------------------------------------------
def _sunday(year, month, which):
    """The day of the month: the first (1), second (2) or last (-1) Sunday."""
    days = [d for d in range(1, calendar.monthrange(year, month)[1] + 1) if datetime.date(year, month, d).weekday() == 6]
    return days[which - 1 if which > 0 else -1]


def _stamp(year, month, day, hour, minute=0):
    return datetime.datetime(year, month, day, hour, minute, tzinfo=UTC).timestamp()


def ahead(city, seconds):
    """How many hours the clocks of that city are ahead of UTC (summer time counted)."""
    y = datetime.datetime.fromtimestamp(seconds, UTC).year
    if city == "New York":
        return -4 if _stamp(y, 3, _sunday(y, 3, 2), 7) <= seconds < _stamp(y, 11, _sunday(y, 11, 1), 6) else -5
    if city in ("London", "Frankfurt"):
        summer = _stamp(y, 3, _sunday(y, 3, -1), 1) <= seconds < _stamp(y, 10, _sunday(y, 10, -1), 1)
        return (0 if city == "London" else 1) + summer
    if city == "Sydney":  # (there the summer is when it is winter here)
        return 10 if _stamp(y, 4, _sunday(y, 4, 1), 16) - DAY <= seconds < _stamp(y, 10, _sunday(y, 10, 1), 16) - DAY else 11
    return 9  # Tokyo


def moment(city, day, hour, minute=0):
    """When it is that time there, in seconds since 1970."""
    flat = _stamp(day.year, day.month, day.day, hour, minute)
    at = flat - ahead(city, flat) * 3600
    return flat - ahead(city, at) * 3600


CITIES = (("Sydney", 7, 16), ("Tokyo", 9, 18), ("London", 8, 17), ("New York", 8, 17))  # when people trade there, on their own clocks
HOLIDAYS = ((1, 1), (12, 25))  # the whole world is closed


def _closed_day(day):
    return (day.month, day.day) in HOLIDAYS


def market_open(seconds):
    """Can currencies and gold be traded? From Sunday to Friday, 5 PM in New York, without New Year and Christmas."""
    there = datetime.datetime.fromtimestamp(seconds + ahead("New York", seconds) * 3600, UTC)
    trading = (there + datetime.timedelta(hours=7)).date()  # the day of trading begins at 5 PM the evening before
    return trading.weekday() < 5 and not _closed_day(trading)


def next_change(seconds):
    """When the market opens, or closes, the next time."""
    now = market_open(seconds)
    at = math.floor(seconds / 3600) * 3600
    for _ in range(24 * 12):
        at += 3600
        if market_open(at) != now:
            return at
    return None


def sessions(seconds):
    """[{"city", "open": now?, "from", "to": this time or the next one}]"""
    out = []
    for city, begin, end in CITIES:
        today = datetime.datetime.fromtimestamp(seconds + ahead(city, seconds) * 3600, UTC).date()
        for k in range(-1, 9):
            day = today + datetime.timedelta(days=k)
            a, b = moment(city, day, begin), moment(city, day, end)
            if b > seconds and any(market_open(a + 60 + n * 3600) for n in range(end - begin)):
                out.append({"city": city, "open": a <= seconds and market_open(seconds), "from": a, "to": b})
                break
    return out


def market_words(seconds, clock):
    """(a few words about now, and what comes next). clock: seconds -> "2 PM" on your own clock."""
    there = [s for s in sessions(seconds) if s["open"]]
    if not market_open(seconds):
        when = next_change(seconds)
        return "The market is closed", f"It opens {clock(when, True)}" if when else ""
    names = [s["city"] for s in there]
    if "London" in names and "New York" in names:
        until = min(s["to"] for s in there if s["city"] in ("London", "New York"))
        return "London and New York are open", f"The busiest hours of the day, until {clock(until)}"
    if not names:
        following = min(sessions(seconds), key=lambda s: s["from"])
        return "Open, but very quiet", f"{following['city']} opens at {clock(following['from'])}"
    words = " and ".join(names) + (" is open" if len(names) == 1 else " are open")
    coming = min((s for s in sessions(seconds) if not s["open"]), key=lambda s: s["from"], default=None)
    return words, f"{coming['city']} opens at {clock(coming['from'])}" if coming and coming["from"] - seconds < 20 * 3600 else ""


# ---------------------------------------------------------------------------
# THE DAYS OF THE BIG NEWS
# ---------------------------------------------------------------------------
# what: (title, whose money jumps, where and at what time it is told, what it is)
NEWS = {"jobs": ("US jobs report (NFP)", "USD and gold", ("New York", 8, 30), "How many people found work in America last month."),
        "cpi": ("US inflation (CPI)", "USD and gold", ("New York", 8, 30), "How much prices in America went up."),
        "fed": ("Fed interest rate", "USD, gold, shares", ("New York", 14, 0), "The American central bank sets its rate. Half an hour later its chair speaks."),
        "ecb": ("ECB interest rate", "EUR", ("Frankfurt", 14, 15), "The European Central Bank sets its rate. Half an hour later its president speaks."),
        "boe": ("Bank of England rate", "GBP", ("London", 12, 0), "The Bank of England sets its rate.")}
# From the calendars of the Bureau of Labor Statistics, the Federal Reserve, the ECB and the Bank of England, read on 1 January 2027.
# They can change their dates: newer ones come from OUR_DAYS.
DAYS = {"jobs": "2027-01-08 2027-02-05 2027-03-05 2027-04-02 2027-05-07 2027-06-04 2027-07-02 2027-08-06 2027-09-03 2027-10-08 2027-11-05 2027-12-03",
        "cpi": "2027-01-13 2027-02-11 2027-03-10 2027-04-13 2027-05-12 2027-06-10 2027-07-14 2027-08-11 2027-09-14 2027-10-14 2027-11-10 2027-12-10",
        "fed": "2027-01-27 2027-03-17 2027-04-28 2027-06-09 2027-07-28 2027-09-15 2027-11-17 2028-01-26",
        "ecb": "2027-02-04 2027-03-18 2027-04-29 2027-06-10 2027-07-22 2027-09-09 2027-10-28 2027-12-16 2028-02-03 2028-03-23",
        "boe": "2027-02-04 2027-03-18 2027-04-29 2027-06-17 2027-07-29 2027-09-16 2027-11-04 2027-12-16 2028-02-03 2028-03-09 2028-04-27"}
OUR_DAYS = "https://ovielinton-cpu.github.io/fmn-housing-calc/news_days.json"


def sound_days(raw):
    """{"jobs": "2027-01-08 ...", ...} from our page, or None when it isn't that."""
    try:
        raw = json.loads(raw) if isinstance(raw, str) else raw
        days = raw["days"]
        out = {k: " ".join(sorted({d for d in str(days[k]).split() if datetime.date.fromisoformat(d)})) for k in NEWS if isinstance(days.get(k), str)}
    except (KeyError, TypeError, ValueError, AttributeError):
        return None
    return out if out else None


def news(seconds, most=12, days=None):
    """What comes next: [{"what", "title", "for", "about", "at"}, ...]. What was told less than an hour ago is still there."""
    out = []
    for what, (title, whose, (city, hour, minute), about) in NEWS.items():
        for d in ({**DAYS, **(days or {})}).get(what, "").split():
            at = moment(city, datetime.date.fromisoformat(d), hour, minute)
            if at > seconds - 3600:
                out.append({"what": what, "title": title, "for": whose, "about": about, "at": at})
    return sorted(out, key=lambda n: (n["at"], n["what"]))[:most]


def soon(at, seconds):
    """in 25 minutes, in 3 hours, tomorrow ..."""
    left = at - seconds
    if left <= 0:
        return "now"
    if left < 5400:
        return f"in {max(1, round(left / 60))} minutes"
    days = (local_day(at) - local_day(seconds)).days
    if days == 0:
        return f"in {round(left / 3600)} hours"
    return "tomorrow" if days == 1 else f"in {days} days"


def short_moment(at, seconds):
    """Today 2:30 PM, or Fri 8 Jan, 2:30 PM: on your own clock."""
    t = datetime.datetime.fromtimestamp(at)
    clock = t.strftime("%I:%M %p").lstrip("0").replace(":00 ", " ")
    days = (t.date() - local_day(seconds)).days
    return f"{'Today' if days == 0 else 'Tomorrow' if days == 1 else t.strftime('%a') + f' {t.day} ' + t.strftime('%b')}, {clock}"


def bells(seconds, before=30, most=12, days=None):
    """When the phone says that big news is near: [(when, a title, a sentence), ...]"""
    out = []
    for n in news(seconds, 40, days):
        at = n["at"] - before * 60
        if at > seconds:
            same = [x for x in out if x[0] == at]
            clock = datetime.datetime.fromtimestamp(n["at"]).strftime("%I:%M %p").lstrip("0")
            if same:  # (the ECB and the Bank of England often speak on one day, but not at the same minute)
                continue
            out.append((at, f"{n['title']} at {clock}", f"{n['for']} can jump, and spreads get wide. Look at your open trades."))
    return out[:most]
