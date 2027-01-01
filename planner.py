"""Looking ahead, without a screen: the money calendar, how long your savings last, what you own minus what you owe, and loans.
The pages are in planner_page.py.

The calendar needs nothing new from you: repeating entries, to-dos, debts and the rounds of your groups all have a date."""
import calendar
import datetime
import json
import math
import re
import statistics

import finance_logic as logic

DAY = datetime.timedelta(days=1)


def _amount(x):
    try:
        x = float(x or 0)
    except (TypeError, ValueError):
        return 0.0
    return x if math.isfinite(x) else 0.0


def _day(text):
    try:
        return datetime.date.fromisoformat(str(text)[:10])
    except ValueError:
        return None


def _groups(groups):
    """The groups, each thing in them in the right form."""
    return [g for g in (logic.clean_ajo_group(x) for x in groups or ()) if g]


def who_am_i(groups, live, chosen, my_name):
    """{group: my own name in it}: from the live groups, chosen on a page here ("" - I only keep the list), or my name in the app."""
    out, chosen, me = dict(live or {}), chosen if isinstance(chosen, dict) else {}, " ".join(str(my_name or "").lower().split())
    for g in groups or ():
        gid, names = g.get("id"), g.get("order") or g.get("members") or []
        if gid in out:
            continue
        if chosen.get(gid) in names or chosen.get(gid) == "":
            out[gid] = chosen[gid]
        elif me:
            same = [n for n in names if str(n).lower() == me] or [n for n in names if str(n).lower().split()[:1] == me.split()[:1]]
            if len(same) == 1:
                out[gid] = same[0]
    return out


def month_end(year, month):
    return datetime.date(year, month, calendar.monthrange(year, month)[1])


def next_month(year, month, by=1):
    n = year * 12 + month - 1 + by
    return n // 12, n % 12 + 1


# ---------------------------------------------------------------------------
# WHAT IS PLANNED: [{"day": date or None (some day in that month), "kind", "title", "sub", "amount": + comes in, - goes out,
#                    "page", "sure", "late"}, ...]
# ---------------------------------------------------------------------------
def planned(today, until, recurring=(), todos=(), debts=(), groups=(), me=None, code="NGN", entries=()):
    """Everything with a date from today to until (a date), the soonest first. me: {group: your own name in it}. code: your
    money; a group in another money has its place in the calendar, but it is not added up."""
    out, me = [], me or {}

    def add(day, kind, title, amount, sub="", page="Home", sure=True, late=False):
        if day is None or day <= until:
            out.append({"day": day, "kind": kind, "title": str(title)[:60], "sub": sub, "amount": round(amount, 2), "page": page, "sure": sure, "late": late})

    open_todos = [t for t in todos or () if isinstance(t, dict) and not t.get("done")]
    words = {}
    for t in open_todos:
        words.setdefault(str(t.get("month") or ""), []).append(logic._plan_words(str(t.get("text") or "")))
    y, m, salary = today.year, today.month, False
    for r in recurring or ():
        if not isinstance(r, dict):
            continue
        amount, comes_in = _amount(r.get("amount")), r.get("type") == "income"
        try:
            on = min(max(1, int(r.get("day", 1))), 31)
        except (TypeError, ValueError):
            continue
        if amount <= 0:
            continue
        salary = salary or comes_in and str(r.get("category")) == "Salary"
        name = str(r.get("note") or "").strip() or str(r.get("category") or "Entry")
        k = 0
        while True:
            yy, mm = next_month(y, m, k)
            k += 1
            day = min(datetime.date(yy, mm, 1) + (on - 1) * DAY, month_end(yy, mm))
            if day > until or k > 60:
                break
            key = f"{yy:04d}-{mm:02d}"
            if day < today or str(r.get("last_added") or "") >= key:
                continue
            mine = logic._plan_words(name)
            if not comes_in and mine and any(mine & w for w in words.get(key, ())):
                continue  # it is on the to-do list as well: the same money, once
            add(day, "payday" if comes_in else "bill", name, amount if comes_in else -amount, "Repeats every month", "Repeating")
    if not salary:
        for day, amount in usual_salary(entries, today, until):
            add(day, "payday", "Salary, as usual", amount, "From your last months", "Money Tracker", sure=False)
    for t in open_todos:
        amount, due = _amount(t.get("amount")), _day(t.get("due"))
        if due is None:
            try:
                yy, mm = (int(x) for x in str(t.get("month")).split("-"))
                ends = month_end(yy, mm)
            except (TypeError, ValueError):
                continue
            if today.replace(day=1) <= ends.replace(day=1) <= until:
                out.append({"day": None, "month": f"{yy:04d}-{mm:02d}", "kind": "todo", "title": str(t.get("text") or "To do")[:60], "sub": "Without a date", "amount": -round(amount, 2), "page": "Home", "sure": True, "late": False})
            continue
        add(max(due, today), "todo", t.get("text") or "To do", -amount, "To-do", "Home", late=due < today)
    for d in debts or ():
        left, due = logic.debt_left(d), logic.debt_due(d)
        if left <= 0 or due is None:
            continue
        who, theirs = str(d.get("person") or "").strip() or "Someone", d.get("kind") == "owed_to_me"
        if due < today and theirs:
            add(today, "debt", f"{who} pays you back", 0.0, f"Late since {due.day} {due.strftime('%B')}", "Debts", sure=False, late=True)  # (nobody knows when)
        else:
            add(max(due, today), "debt", f"{who} pays you back" if theirs else f"Pay {who} back", left if theirs else -left, str(d.get("note") or "") or "Debt", "Debts", sure=not theirs, late=due < today)
    for g in _groups(groups):
        order, number, each = g["order"], g["current_round"], logic.ajo_each(g)
        name, mine = str(g.get("name") or "Ajo")[:30], me.get(g.get("id"))
        same = str(g.get("currency") or code) == code
        for n in range(max(1, number), len(order) + 1):
            due = logic.ajo_due_date(g, n - 1)
            if due is None:
                continue
            collector, paid = order[n - 1], ((g.get("payments") or {}).get(str(n)) or {}).get(mine)
            sub, late = f"Round {n} of {len(order)}", due < today
            if mine not in order:
                add(max(due, today), "ajo", f"{name}: {collector} collects", 0.0, sub, "Ajo Groups", late=late)
            elif mine == collector:
                add(max(due, today), "ajo", f"{name}: you collect", each * (len(order) - 1) if same else 0.0, sub, "Ajo Groups", late=late)
            elif not paid:
                add(max(due, today), "ajo", f"{name}: you pay", -each if same else 0.0, f"{sub}, {collector} collects", "Ajo Groups", late=late)
    out.sort(key=lambda p: (p["day"] or datetime.date.max, p["amount"] < 0, p["title"]))
    return out


def usual_salary(entries, today, until):
    """[(day, amount), ...]: when the salary usually comes, read from the last months: the largest one of each month, on
    nearly the same day. Nothing when it doesn't come regularly."""
    months = {}
    for t in entries or ():
        if t.get("type") == "income" and str(t.get("category")) == "Salary":
            day = _day(t.get("date"))
            if day and day <= today:
                key, a = (day.year, day.month), _amount(t.get("amount"))
                if a > months.get(key, (0, None))[0]:
                    months[key] = (a, day)
    last = [months[k] for k in (next_month(today.year, today.month, -n) for n in (1, 2, 3)) if k in months]
    if len(last) < 2:
        return []

    def place(day):  # counted from the end for the last days of a month: the 30th of June and the 31st of July are the same
        left = (month_end(day.year, day.month) - day).days
        return -left if left <= 6 else day.day
    places = [place(d) for _a, d in last]
    ends = [p for p in places if p <= 0]
    if 0 < len(ends) < len(places):
        places = [d.day for _a, d in last]
    if max(places) - min(places) > 6:
        return []
    usual, amount, out = round(statistics.median(places)), statistics.median(a for a, _d in last), []
    for k in range(0, 60):
        y, m = next_month(today.year, today.month, k)
        day = month_end(y, m) + usual * DAY if usual <= 0 else datetime.date(y, m, min(usual, calendar.monthrange(y, m)[1]))
        if day > until:
            break
        if k == 0 and (y, m) in months:
            continue
        if day >= today:
            out.append((day, round(amount, 2)))
        elif k == 0 and (today - day).days <= 7:  # a few days late: any day now
            out.append((today, round(amount, 2)))
    return out


def each_day(entries, year, month):
    """{date: [in, out]} of what was written down in that month."""
    key, out = f"{year:04d}-{month:02d}", {}
    for t in entries or ():
        if str(t.get("date")).startswith(key):
            day = _day(t.get("date"))
            if day:
                sums = out.setdefault(day, [0.0, 0.0])
                if t.get("type") == "income":
                    sums[0] += _amount(t.get("amount"))
                else:
                    sums[1] += _amount(t.get("amount")) + _amount(t.get("charge"))
    return out


def everyday(entries, today, weeks=8):
    """What you usually spend on an ordinary day: without what repeats, and without the few large things."""
    since, sums, first = today - 7 * weeks * DAY, {}, today
    low, high = since.isoformat(), today.isoformat()
    for t in entries or ():
        if t.get("type") == "income" or not low <= str(t.get("date") or "")[:10] < high:
            continue
        day = _day(t.get("date"))
        if day is None:
            continue
        first = min(first, day)
        if not t.get("repeat") and t.get("category") != "Housing":
            sums[day] = sums.get(day, 0.0) + _amount(t.get("amount")) + _amount(t.get("charge"))
    days = (today - first).days
    if days < 14:
        return 0.0
    spent = sorted([sums.get(first + n * DAY, 0.0) for n in range(days)])
    few = spent[:max(1, math.ceil(days * 0.9))]  # the largest tenth of the days is something special
    return sum(few) / len(few)


def ahead(today, until, left, plans, a_day=0.0):
    """Day by day from today: {date: what is left in the evening}, with the plans, and a_day for everything else. A plan
    without a day counts on the last day of its month."""
    moves = {}
    for p in plans:
        day = p["day"]
        if day is None:
            y, m = (int(x) for x in p["month"].split("-"))
            day = month_end(y, m)
        moves[day] = moves.get(day, 0.0) + p["amount"]
    out, day = {}, today
    while day <= until:
        left += moves.get(day, 0.0) - (a_day if day > today else 0.0)
        out[day] = round(left, 2)
        day += DAY
    return out


def tight(today, until, left, plans, a_day):
    """The first time when the money doesn't reach: {"from": the day, "to": the evening before more comes in (or the last day
    that was looked at), "short": how much is missing at most, "next": the income after it or None, "a_day": with so much a
    day it would reach}. None when it reaches."""
    line = ahead(today, until, left, plans, a_day)
    dry = next((d for d in sorted(line) if line[d] < -0.5), None)
    if dry is None:
        return None
    more = next((p for p in plans if p["day"] and p["day"] > dry and p["amount"] > 0 and p["kind"] == "payday"), None)
    end = more["day"] - DAY if more else until
    days = [d for d in line if dry <= d <= end]
    before = ahead(today, end, left, plans, 0.0)
    n = max(1, (end - today).days)
    return {"from": dry, "to": end, "short": -min(line[d] for d in days), "next": more, "a_day": max(0.0, min(before[d] / max(1, (d - today).days) for d in before if d > today) if n and len(before) > 1 else 0.0)}


# ---------------------------------------------------------------------------
# HOW LONG IT LASTS, AND WHAT THE FIXED BILLS TAKE
# ---------------------------------------------------------------------------
def usual_month(entries, today, most=3):
    """(what goes out, what comes in, of how many months) in an ordinary month: the last full ones that have entries."""
    sums = logic.months_in_and_out(entries)
    full = [sums[k] for k in (f"{y:04d}-{m:02d}" for y, m in (next_month(today.year, today.month, -n) for n in range(1, 7))) if k in sums and sums[k][1] > 0][:most]
    if not full:
        return 0.0, 0.0, 0
    return sum(o for _i, o in full) / len(full), sum(i for i, _o in full) / len(full), len(full)


def lasts(savings, cost):
    """For how many months your savings pay for everything."""
    return savings / cost if cost > 0 else 0.0


def how_safe(months):
    """(a word, its colour, how many months would be the next step)"""
    if months < 1:
        return "Short", "#FFB74D", 1
    if months < 3:
        return "On the way", "#FFD54F", 3
    if months < 6:
        return "Safe", "#5DE88C", 6
    return "Very safe", "#5DE88C", None


def how_long(months):
    """In words that everybody can picture: 'About 4 weeks', 'About 3 and a half months'."""
    days = months * 365 / 12
    if days < 1:
        return "Not one day"
    if days < 12:
        return f"About {max(1, round(days))} day{'s' if round(days) > 1 else ''}"
    if months < 2:
        return f"About {round(days / 7)} weeks"
    if months < 12:
        whole, half = divmod(round(months * 2), 2)
        return f"About {whole}{' and a half' if half else ''} months"
    return f"About {in_words(round(months))}" if months < 120 else "More than 10 years"


def need_of(saved):
    """What you typed in yourself as your need for one month, or 0: then the app counts it."""
    need = _amount(saved)
    return need if 0 < need < 1e13 else 0.0


def fixed_bills(recurring, groups=(), me=None, loans=(), code="NGN"):
    """What goes out every month whatever happens: [{"title", "amount" a month, "day", "kind"}, ...], the largest first."""
    out = []
    for r in recurring or ():
        if isinstance(r, dict) and r.get("type") != "income" and _amount(r.get("amount")) > 0:
            try:
                day = min(max(1, int(r.get("day", 1))), 31)
            except (TypeError, ValueError):
                day = 1
            out.append({"title": str(r.get("note") or "").strip() or str(r.get("category") or "Bill"), "amount": _amount(r["amount"]), "day": day, "kind": "bill"})
    for g in _groups(groups):
        mine, order = (me or {}).get(g.get("id")), g.get("order") or []
        if mine in order and int(g.get("current_round") or 1) <= len(order) and str(g.get("currency") or code) == code:
            often = {"week": 52 / 12, "2weeks": 26 / 12}.get(g.get("every"), 1)
            out.append({"title": str(g.get("name") or "Ajo"), "amount": logic.ajo_each(g) * often * (len(order) - 1) / len(order), "day": None, "kind": "ajo"})
    for one in loans or ():
        if _amount(one.get("least")) > 0 and not any(logic._plan_words(str(one.get("name") or "")) & logic._plan_words(b["title"]) for b in out):
            out.append({"title": str(one.get("name") or "Loan"), "amount": _amount(one["least"]), "day": None, "kind": "loan"})
    return sorted(out, key=lambda b: -b["amount"])


# ---------------------------------------------------------------------------
# WHAT I OWN, MINUS WHAT I OWE
# ---------------------------------------------------------------------------
KINDS = (("cash", "Cash at home", True), ("bank", "Bank account", True), ("savings", "Savings", True), ("invest", "Shares or investments", False), ("land", "Land or house", False),
         ("car", "Car or machine", False), ("stock", "Goods of my business", False), ("other", "Something else", False))  # (the third: can it be spent at once?)


def sound_things(raw):
    """The list of what somebody owns, without anything that isn't in order."""
    out, kinds = [], {k for k, _n, _c in KINDS}
    for t in raw if isinstance(raw, list) else ():
        if isinstance(t, dict) and t.get("id") and _amount(t.get("amount")) >= 0:
            out.append({"id": str(t["id"]), "kind": str(t.get("kind")) if str(t.get("kind")) in kinds else "other", "name": " ".join(str(t.get("name") or "").split())[:40], "amount": _amount(t.get("amount")), "on": str(t.get("on") or "")[:10]})
    return out


def ajo_position(group, mine):
    """What a group owes you (+) or you owe the group (-): what you have put in so far, and whether you have collected."""
    order, number, each = group.get("order") or [], int(group.get("current_round") or 1), logic.ajo_each(group)
    if mine not in order or number > len(order) and not any(mine in (h.get("unpaid") or []) for h in logic.ajo_rounds_over(group)[0]):
        return 0.0
    at, put_in = order.index(mine) + 1, 0
    for h in logic.ajo_rounds_over(group)[0]:
        if h.get("collector") != mine and mine not in (h.get("unpaid") or []):
            put_in += 1
    if ((group.get("payments") or {}).get(str(number)) or {}).get(mine):
        put_in += 1
    over = logic.ajo_round_over(group, at)
    got = (len(order) - 1) if over and not logic.ajo_skipped(over, each) and at < number else 0
    return each * (put_in - got)


def standing(things, goals=(), debts=(), groups=(), me=None, code="NGN", goals_inside=False, more=()):
    """{"own": [...], "owe": [...], "total": own minus owe, "liquid": what can be spent at once}. Each line: {"id" (only what you
    typed in), "kind", "title", "amount", "page": where it comes from}. Goals, debts and groups are counted by themselves.
    goals_inside: the money of the savings goals lies in the accounts that were typed in, so it is not added once more.
    more: lines of the same form from other pages (the money that lies with a broker)."""
    own, owe, liquid, names = [dict(r) for r in more], [], 0.0, {k: (n, c) for k, n, c in KINDS}
    for t in things or ():
        own.append({"id": t["id"], "kind": t["kind"], "title": t["name"] or names[t["kind"]][0], "amount": t["amount"], "page": "", "on": t.get("on", "")})
        liquid += t["amount"] if names[t["kind"]][1] else 0.0
    for g in goals or ():
        saved = _amount(g.get("saved"))
        if saved > 0:
            own.append({"id": "", "kind": "goal", "title": str(g.get("name") or "Savings goal"), "amount": saved, "page": "Home", "inside": goals_inside})
            liquid += 0.0 if goals_inside else saved
    for d in debts or ():
        left = logic.debt_left(d)
        if left > 0:
            theirs = d.get("kind") == "owed_to_me"
            (own if theirs else owe).append({"id": "", "kind": "debt", "title": f"{str(d.get('person') or '').strip() or 'Someone'}{' owes you' if theirs else ''}", "amount": left, "page": "Debts"})
    for g in _groups(groups):
        if str(g.get("currency") or code) == code:
            at = ajo_position(g, (me or {}).get(g.get("id")))
            if at:
                (own if at > 0 else owe).append({"id": "", "kind": "ajo", "title": str(g.get("name") or "Ajo") + (", paid in so far" if at > 0 else ", still to pay in"), "amount": abs(at), "page": "Ajo Groups"})
    for rows in (own, owe):
        rows.sort(key=lambda r: (bool(r.get("inside")), -r["amount"]))
    a, b = sum(r["amount"] for r in own if not r.get("inside")), sum(r["amount"] for r in owe)
    return {"own": own, "owe": owe, "sum_own": a, "sum_owe": b, "total": a - b, "liquid": liquid}


def remember(history, now, today, most=60):
    """{"2027-01": [own, owe]}, one for each month: the newest one counts."""
    out = {k: [_amount(v[0]), _amount(v[1])] for k, v in (history or {}).items() if re.fullmatch(r"\d{4}-\d\d", str(k)) and isinstance(v, (list, tuple)) and len(v) == 2} if isinstance(history, dict) else {}
    if today and (now["own"] or now["owe"] or out):
        out[f"{today:%Y-%m}"] = [round(now["sum_own"], 2), round(now["sum_owe"], 2)]
    return dict(sorted(out.items())[-most:])


def together(key, here, back):
    """What a backup adds to what this phone has already. Both are the saved text; where they differ this phone counts."""
    def read(text):
        try:
            return json.loads(text) if text else None
        except (TypeError, ValueError):
            return None
    here, back = read(here), read(back)
    if key == "my_things":
        mine = sound_things(here)
        new = mine + [t for t in sound_things(back) if t["id"] not in {m["id"] for m in mine}]
    else:
        here, back = here if isinstance(here, dict) else {}, back if isinstance(back, dict) else {}
        if key == "worth_months":
            new = remember({**back, **here}, {"own": [], "owe": [], "sum_own": 0, "sum_owe": 0}, None)
        elif key == "debt_plan":
            loans = {k: v for part in (back, here) for k, v in (part.get("loans") if isinstance(part.get("loans"), dict) else {}).items() if isinstance(v, dict)}
            new = {**back, **here, "loans": loans}
        else:
            new = {str(k): str(v) for k, v in {**back, **here}.items()}
    return json.dumps(new, ensure_ascii=False, separators=(",", ":")) if new and new != {"loans": {}} else ""


# ---------------------------------------------------------------------------
# LOANS
# ---------------------------------------------------------------------------
def a_month(rate, per):
    """5 (percent) a month, or 60 a year, as a share for each month."""
    return max(0.0, _amount(rate)) / 100 / (12 if per == "year" else 1)


def loan(amount, rate, per, months, way="left", fee=0.0):
    """What a loan costs. way: "left" - interest on what you still owe; "flat" - on the whole amount, every month until the
    end. fee: what is taken off at the beginning. {"pay": each month, "total", "cost", "real": percent a year that it really
    is, "rows": [(month, pay, interest, still to pay), ...]}, or None."""
    amount, months, fee, r = _amount(amount), int(_amount(months)), max(0.0, _amount(fee)), a_month(rate, per)
    if amount <= 0 or not 1 <= months <= 600 or r > 5 or fee >= amount:
        return None
    pay = (amount / months + amount * r) if way == "flat" else amount * r / (1 - (1 + r) ** -months) if r > 0 else amount / months
    rows, left = [], amount
    for n in range(1, months + 1):
        interest = amount * r if way == "flat" else left * r
        left = max(0.0, left - (pay - interest))
        rows.append((n, round(pay, 2), round(interest, 2), round(left if n < months else 0.0, 2)))
    total = pay * months + fee
    return {"pay": pay, "total": total, "cost": total - amount, "real": real_rate(amount - fee, pay, months), "rows": rows}


def real_rate(got, pay, months):
    """The percent a year that turn `got` today into `months` payments: what one loan can be compared with another by."""
    if pay * months <= got + 0.005:
        return 0.0
    low, high = 0.0, 10.0
    for _ in range(200):
        mid = (low + high) / 2
        worth = pay * months if mid == 0 else pay * (1 - (1 + mid) ** -months) / mid
        low, high = (mid, high) if worth > got else (low, mid)
    return ((1 + low) ** 12 - 1) * 100


def pay_off(loans, budget, way="dear"):
    """Out of debt with `budget` a month. loans: [{"id", "name", "left", "rate" (a month, as a share), "least" (the payment that
    has to be made)}]. way: "dear" - the highest interest first; "small" - the smallest one first. {"months", "interest", "done":
    [(id, in which month), ...]}, or {"needs": at least so much a month} when it never ends."""
    open_ = [dict(one, left=_amount(one.get("left")), rate=_amount(one.get("rate")), least=_amount(one.get("least"))) for one in loans if _amount(one.get("left")) > 0]
    if not open_:
        return {"months": 0, "interest": 0.0, "done": []}
    first = max(sum(min(o["least"], o["left"] * (1 + o["rate"])) for o in open_), sum(o["left"] * o["rate"] for o in open_) * 1.02 + 1)
    if budget + 0.005 < first:
        return {"needs": first}
    month, interest, done = 0, 0.0, []
    while open_ and month < 600:
        month += 1
        for o in open_:
            more = o["left"] * o["rate"]
            o["left"] += more
            interest += more
        money = budget
        for o in open_:
            part = min(o["least"], o["left"], money)
            o["left"] -= part
            money -= part
        for o in sorted(open_, key=(lambda o: (-o["rate"], o["left"])) if way == "dear" else (lambda o: (o["left"], -o["rate"]))):
            part = min(o["left"], money)
            o["left"] -= part
            money -= part
        for o in [o for o in open_ if o["left"] < 0.01]:
            done.append((o["id"], month))
            open_.remove(o)
    return {"months": month, "interest": round(interest, 2), "done": done} if not open_ else {"needs": first * 1.2}


def in_words(months):
    """'1 year and 2 months'"""
    y, m = divmod(int(months), 12)
    parts = ([f"{y} year{'s' if y > 1 else ''}"] if y else []) + ([f"{m} month{'s' if m > 1 else ''}"] if m or not y else [])
    return " and ".join(parts)
