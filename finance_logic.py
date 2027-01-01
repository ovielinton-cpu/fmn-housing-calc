"""
The money rules behind the app: tax, bank fees, "safe to spend", the year review,
Ajo dates, debts and the Excel file. There is no screen code in here, so every rule can be
tested on its own.
"""
import calendar
import datetime
import hashlib
import io
import json
import math
import re
import zipfile
import zlib
from xml.sax.saxutils import escape

import countries
from brand import APP_NAME

# ---------------------------------------------------------------------------
# SALARY: PAYE under the Nigeria Tax Act 2025 (in force since January 2026)
# ---------------------------------------------------------------------------
PAYE_BANDS = (
    (800_000, 0.00),
    (3_000_000, 0.15),
    (12_000_000, 0.18),
    (25_000_000, 0.21),
    (50_000_000, 0.23),
    (float("inf"), 0.25),
)
MINIMUM_WAGE_MONTHLY = 70_000.0  # pay at or below the national minimum wage is not taxed
RENT_RELIEF_CAP = 500_000.0


def paye_annual(taxable):
    """Tax on a year's taxable income, band by band."""
    tax = 0.0
    lower = 0.0
    remaining = max(float(taxable), 0.0)
    for upper, rate in PAYE_BANDS:
        if remaining <= 0:
            break
        in_band = min(remaining, upper - lower)
        tax += in_band * rate
        remaining -= in_band
        lower = upper
    return tax


def payslip(basic, housing=0.0, transport=0.0, other=0.0, annual_rent=0.0, pension_on=True, nhf_on=True):
    """Monthly payslip figures. Pension is 8% of basic + housing + transport, NHF 2.5% of basic.
    NHF is optional for staff of private companies, so both can be switched off."""
    gross = basic + housing + transport + other
    pension = (basic + housing + transport) * 0.08 if pension_on else 0.0
    nhf = basic * 0.025 if nhf_on else 0.0
    relief = min(annual_rent * 0.20, RENT_RELIEF_CAP) if annual_rent > 0 else 0.0
    if gross <= MINIMUM_WAGE_MONTHLY:
        paye = 0.0
    else:
        paye = paye_annual(max((gross - pension - nhf) * 12.0 - relief, 0.0)) / 12.0
    return {"basic": basic, "housing": housing, "transport": transport, "other": other,
            "gross_monthly": gross, "pension_monthly": pension, "nhf_monthly": nhf,
            "paye_monthly": paye, "net_monthly": gross - pension - nhf - paye,
            "pension_on": bool(pension_on), "nhf_on": bool(nhf_on)}


# ---------------------------------------------------------------------------
# BANK TRANSFER FEES
# ---------------------------------------------------------------------------
# Transfer (NIP) fees, VAT included: ₦10 / ₦25 / ₦50 + 7.5% VAT.
NIP_FEE_BANDS = ((5_000.0, 10.75), (50_000.0, 26.88), (float("inf"), 53.75))
# Since 1 January 2026 the sender pays the ₦50 stamp duty on transfers of ₦10,000 and above.
STAMP_DUTY = 50.0
STAMP_DUTY_FROM = 10_000.0
_TRANSFER_WORDS = ("TRF", "TRANSFER", "MOB/", "NIP", "FT/", "NEFT", "USSD", "MOBILE", "TO ")


def _roundness(amount):
    """How many zeros an amount ends with: 20,000 -> 4, 20,050 -> 1."""
    n = int(round(amount))
    zeros = 0
    while n and n % 10 == 0:
        n //= 10
        zeros += 1
    return zeros


def split_transfer_fee(amount, text):
    """A transfer alert often shows price + fee as one debit, e.g. ₦6,026.88 = ₦6,000 + ₦26.88.
    Splits it only when it is clearly a transfer AND the leftover is exactly the official fee for
    that amount (with or without the ₦50 stamp duty), so ordinary purchases like ₦1,226.88 are
    left alone. Returns (amount_without_fee, fee)."""
    try:
        amount = float(amount)
    except (TypeError, ValueError):
        return amount, 0.0
    upper = f" {(text or '').upper()} "
    if not any(w in upper for w in _TRANSFER_WORDS):
        return amount, 0.0
    options = []
    for _limit, fee in NIP_FEE_BANDS:
        for duty in (0.0, STAMP_DUTY):
            base = round(amount - fee - duty, 2)
            if base <= 0 or abs(base - round(base)) >= 0.005 or (duty and base < STAMP_DUTY_FROM):
                continue
            if next(f for lim, f in NIP_FEE_BANDS if base <= lim) == fee:
                options.append((float(round(base)), round(fee + duty, 2)))
    if not options:
        return amount, 0.0
    # ₦20,076.88 is ₦20,050 + ₦26.88 or ₦20,000 + ₦76.88: people send round amounts.
    return max(options, key=lambda o: (_roundness(o[0]), -o[1]))


# ---------------------------------------------------------------------------
# SAFE TO SPEND
# ---------------------------------------------------------------------------
_PLAN_STOP_WORDS = {
    "pay", "paid", "payment", "send", "sent", "money", "buy", "bought", "the", "for", "and", "with", "from",
    "month", "monthly", "this", "that", "my", "our", "your", "new", "own",
}


def _plan_words(text):
    return {w for w in re.findall(r"[a-z0-9]+", (text or "").lower())
            if len(w) >= 3 and w not in _PLAN_STOP_WORDS and not w.isdigit()}


def coming_repeats(rules, todo_texts, today):
    """Repeating expenses still to come this month. One that is also on the to-do list (e.g. "Rent"
    and "Pay rent") is left out, so the same money is never set aside twice."""
    last = calendar.monthrange(today.year, today.month)[1]
    this_key = f"{today.year:04d}-{today.month:02d}"
    planned = [_plan_words(t) for t in todo_texts]
    total = 0.0
    for r in rules or []:
        try:
            if r.get("type") == "income" or str(r.get("last_added") or "") >= this_key:
                continue
            amount = float(r.get("amount") or 0)
            due = min(max(1, int(r.get("day", 1))), last)
        except (TypeError, ValueError, AttributeError):
            continue
        if amount <= 0 or due <= today.day:
            continue
        words = _plan_words(r.get("note") or r.get("category") or "")
        if words and any(words & p for p in planned):
            continue
        total += amount
    return total


def safe_to_spend(net, planned, coming, today, step=10):
    """What is left this month after open to-dos and repeating bills, shared over the days left
    (today included). `per_day` is rounded down to the nearest ₦10, or to 1 where money has larger notes (step=1)."""
    last, given = calendar.monthrange(today.year, today.month)[1], step
    days = last - today.day + 1
    free = net - planned - coming
    per_day = max(free, 0.0) / days
    if step == 1 and per_day < 10:  # $8.43 a day: the cents count
        step = 0.1
    per_day = round(math.floor(per_day / step + 1e-9) * step, 2)
    return {"days": days, "free": free, "per_day": per_day, "planned": planned, "coming": coming, "step": given,
            "until": datetime.date(today.year, today.month, last)}


# ---------------------------------------------------------------------------
# YEAR REVIEW
# ---------------------------------------------------------------------------
MONTH_NAMES = ("January", "February", "March", "April", "May", "June", "July", "August", "September",
               "October", "November", "December")


def months_in_and_out(transactions):
    """{"2026-12": (money in, money out with the bank charges)} for every month that has entries."""
    sums = {}
    for t in transactions or []:
        try:
            key, amount = t["date"][:7], float(t.get("amount", 0) or 0)
            both = sums.get(key)
            if both is None:
                both = sums[key] = [0.0, 0.0]
            both[0 if t.get("type") == "income" else 1] += amount
            if t.get("charge"):
                both[1] += float(t["charge"])
        except (AttributeError, KeyError, TypeError, ValueError):
            continue
    sums = {k: v for k, v in sums.items() if re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", k)}
    return {k: tuple(v) for k, v in sums.items()}


def months_to_show(sums, open_month, this_month, least=12, most=120):
    """The months of the chart, the newest first: from the first entry on (but at least a whole year), until
    this month, or later when there are entries for later. open_month is always one of them."""
    def number(y, m):
        return y * 12 + m - 1
    here, now = number(*open_month), number(*this_month)
    known = [number(int(k[:4]), int(k[5:])) for k, v in sums.items() if any(v)]
    newest = max([now, here] + [n for n in known if n <= now + 24])
    oldest = min([now - least + 1, here] + [n for n in known if n > now - most])
    oldest = max(oldest, min(here, newest - most + 1))
    return [(n // 12, n % 12 + 1) for n in range(newest, oldest - 1, -1)]


def year_review(transactions, year):
    """The figures for "My 2026": totals, months, categories and a few highlights."""
    income = [0.0] * 12
    spent = [0.0] * 12
    by_cat = {}
    charges = 0.0
    count = 0
    biggest = most_at_once = None
    days = set()

    def remembered(t, amount, cat):
        return {"amount": amount, "note": re.sub(r"^\s*Auto:\s*", "", t.get("note") or "").strip() or cat, "date": t["date"], "category": cat}
    for t in transactions or []:
        try:
            d = datetime.date.fromisoformat(t["date"])
            if d.year != year:
                continue
            amount = float(t.get("amount") or 0)
            charge = float(t.get("charge") or 0)
        except (KeyError, TypeError, ValueError):
            continue
        count += 1
        charges += charge
        cat = t.get("category") or "Other"
        if not t.get("repeat"):
            days.add(t["date"])
        if t.get("type") == "income":
            income[d.month - 1] += amount
            spent[d.month - 1] += charge
            if amount > (most_at_once["amount"] if most_at_once else 0):
                most_at_once = remembered(t, amount, cat)
            continue
        spent[d.month - 1] += amount + charge
        by_cat[cat] = by_cat.get(cat, 0.0) + amount
        if amount > (biggest["amount"] if biggest else 0):
            biggest = remembered(t, amount, cat)
    total_in, total_out = sum(income), sum(spent)
    active = [i for i in range(12) if income[i] or spent[i]]
    cats = sorted(by_cat.items(), key=lambda kv: kv[1], reverse=True)
    cat_total = sum(by_cat.values())
    top_spend = max(active, key=lambda i: spent[i]) if active else None
    best = max(active, key=lambda i: income[i] - spent[i]) if active else None
    return {
        "year": year, "count": count, "income": total_in, "spent": total_out, "net": total_in - total_out,
        "charges": charges, "months": len(active), "by_month": list(zip(income, spent)),
        "categories": [(c, a, (a / cat_total * 100.0) if cat_total else 0.0) for c, a in cats],
        "avg_spent": total_out / len(active) if active else 0.0,
        "saved_pct": ((total_in - total_out) / total_in * 100.0) if total_in > 0 else None,
        "top_spend_month": MONTH_NAMES[top_spend] if top_spend is not None and spent[top_spend] > 0 else None,
        "best_month": MONTH_NAMES[best] if best is not None and income[best] - spent[best] > 0 else None,
        "best_left": income[best] - spent[best] if best is not None else 0.0,
        "biggest": biggest, "most_at_once": most_at_once,  # the largest amount that went out, and the largest that came in
        "days": days,
    }


# ---------------------------------------------------------------------------
# AJO: dates of the rounds (monthly, every 2 weeks or weekly)
# ---------------------------------------------------------------------------
AJO_EVERY = {"month": "Monthly", "2weeks": "Every 2 weeks", "week": "Weekly"}


def ajo_round_dates(first_due, rounds, every="month"):
    """The due date of every round. Monthly keeps the same day (the 31st becomes the last day of a
    shorter month); weekly and two-weekly simply add 7 or 14 days."""
    if every in ("week", "2weeks"):
        step = 7 if every == "week" else 14
        return [first_due + datetime.timedelta(days=step * i) for i in range(rounds)]
    out = []
    for i in range(rounds):
        total = (first_due.month - 1) + i
        y, m = first_due.year + total // 12, total % 12 + 1
        out.append(datetime.date(y, m, min(first_due.day, calendar.monthrange(y, m)[1])))
    return out


def ajo_due_date(group, index):
    """When round number `index` (0 = first) is due, or None if the group has no dates."""
    dates = group.get("round_dates") or []
    if index < len(dates):
        try:
            return datetime.date.fromisoformat(str(dates[index]))
        except ValueError:
            pass
    months = group.get("round_months") or []
    if index < len(months) and group.get("due_day"):
        try:
            y, m = (int(x) for x in str(months[index]).split("-")[:2])
            return datetime.date(y, m, min(int(group["due_day"]), calendar.monthrange(y, m)[1]))
        except (TypeError, ValueError):
            pass
    return None


def ajo_round_label(group, index, short=False):
    """'December 2026' for monthly groups, '28 Dec 2026' for weekly ones."""
    if group.get("every") in ("week", "2weeks"):
        due = ajo_due_date(group, index)
        if due:
            return f"{due.day} {due.strftime('%b' if short else '%b %Y')}"
    months = group.get("round_months") or []
    if index < len(months):
        try:
            y, m = (int(x) for x in str(months[index]).split("-")[:2])
            return f"{MONTH_NAMES[m - 1][:3] if short else MONTH_NAMES[m - 1]} {y}"
        except (TypeError, ValueError, IndexError):
            pass
    return ""


def ajo_each(group):
    """What every member pays in a round."""
    try:
        return float(group.get("contribution_amount") or 0)
    except (TypeError, ValueError):
        return 0.0


def ajo_skipped(entry, each):
    """Did this round go by without anybody collecting? What the admin said counts. Where nothing was said (rounds
    from before the app asked) it was skipped when not one member had paid."""
    if "skipped" in entry:
        return bool(entry["skipped"])
    if entry.get("amount") is None or not entry.get("unpaid") or entry.get("paid_late"):
        return False
    try:
        return float(entry["amount"]) <= each + 0.005  # only what the member would have put in
    except (TypeError, ValueError):
        return False


def ajo_rounds_over(group):
    """(rounds in which somebody collected, rounds that were skipped)."""
    each, done, skipped = ajo_each(group), [], []
    for h in group.get("history") or []:
        (skipped if ajo_skipped(h, each) else done).append(h)
    return done, skipped


def ajo_still_owing(group):
    """Members who had not paid when somebody collected: [{round, member, collector, amount}]."""
    each = ajo_each(group)
    return [{"round": h.get("round"), "member": name, "collector": h.get("collector", ""), "amount": each}
            for h in ajo_rounds_over(group)[0] for name in (h.get("unpaid") or [])]


def ajo_debtors(group):
    """The same, one line for each member: [{member, amount, rounds: [...]}], in the order of the group."""
    people = {}
    for o in ajo_still_owing(group):
        p = people.setdefault(o["member"], {"member": o["member"], "amount": 0.0, "rounds": []})
        p["amount"] += o["amount"]
        p["rounds"].append(o)
    place = {name: i for i, name in enumerate(group.get("order") or [])}
    return sorted(people.values(), key=lambda p: place.get(p["member"], len(place)))


# ---- from round to round. "paid_ahead" remembers who has paid already for a round that comes later: {who collects: [who paid]}
def ajo_start_round(group):
    """The list of who has paid, for the round that starts now."""
    group.pop("round_since", None)              # money counts from now on: see ajo_follow_money
    order, number = group.get("order") or [], group.get("current_round", 1)
    if 1 <= number <= len(order):
        who, ahead = order[number - 1], group.get("paid_ahead") or {}
        paid = ahead.pop(who, [])
        if not ahead:
            group.pop("paid_ahead", None)
        group.setdefault("payments", {})[str(number)] = {m: m in paid for m in order if m != who}


def ajo_close_round(group, day, skipped=False, all_paid=False):
    """The running round is over: its member has collected, or it was skipped. Then the next one starts.
    Whoever hasn't paid stays on the list of those who owe, unless the round was skipped."""
    order, number = group["order"], group.get("current_round", 1)
    who = order[number - 1]
    others = [m for m in order if m != who]
    ticks = group.setdefault("payments", {}).setdefault(str(number), {})
    if all_paid:
        ticks.update({m: True for m in others})
    missing = [m for m in others if not ticks.get(m)]
    entry = {"round": number, "collector": who, "amount": ajo_each(group) * (1 + len(others) - len(missing)), "date": day.isoformat(), "skipped": bool(skipped)}
    if missing:
        entry["unpaid"] = missing
    group.setdefault("history", []).append(entry)
    group["current_round"] = number + 1
    ajo_start_round(group)
    return entry


def ajo_reopen(group):
    """Back to the round that was closed last, with everybody's payments. False: there is none."""
    history, order, now = group.get("history") or [], group.get("order") or [], group.get("current_round", 1)
    if not history or history[-1].get("round") != now - 1 or not 1 <= now - 1 <= len(order) or history[-1].get("collector") != order[now - 2]:
        return False
    entry, payments = history.pop(), group.setdefault("payments", {})
    begun = payments.pop(str(now), {})
    paid = [m for m in order if begun.get(m)]
    if paid and now <= len(order):
        group.setdefault("paid_ahead", {})[order[now - 1]] = paid
    missing = entry.get("unpaid") or []
    payments[str(now - 1)] = {m: m not in missing for m in order if m != entry["collector"]}
    group["current_round"] = now - 1
    return True


def ajo_round_over(group, number):
    """What was written down about round number `number`, or None."""
    return next((h for h in group.get("history") or [] if h.get("round") == number), None)


def _ajo_date_after(group):
    """The day and the month of one more round after the last one ('' where the group has no dates)."""
    dates, months, every = group.get("round_dates") or [], group.get("round_months") or [], group.get("every") or "month"
    last = ajo_due_date(group, len(dates) - 1) if dates else None
    if last and every in ("week", "2weeks"):
        day = last + datetime.timedelta(days=7 if every == "week" else 14)
    elif last or months:
        try:
            y, m = (last.year, last.month) if last else (int(x) for x in str(months[-1]).split("-")[:2])
            y, m = (y + 1, 1) if m == 12 else (y, m + 1)
            if not last:
                return "", f"{y}-{m:02d}"
            day = datetime.date(y, m, min(int(group.get("due_day") or last.day), calendar.monthrange(y, m)[1]))
        except (TypeError, ValueError):
            return "", ""
    else:
        return "", ""
    return day.isoformat(), f"{day.year}-{day.month:02d}"


def _ajo_take_out(group, number):
    """Takes a round that is over out of the group, with its date. The later ones move up."""
    k = number - 1
    group["order"].pop(k)
    for key in ("round_dates", "round_months"):
        if len(group.get(key) or []) > k:
            group[key].pop(k)
    group["history"] = [h for h in group["history"] if h.get("round") != number]
    for h in group["history"]:
        if h.get("round", 0) > number:
            h["round"] -= 1
    for key in ("payments", "paid_on"):
        if key == "payments" or group.get(key):
            group[key] = {str(int(n) - (int(n) > number)): ticks for n, ticks in (group.get(key) or {}).items() if str(n).isdigit() and int(n) != number}
    for r in group.get("by_money") or []:
        r["who"] = [[n - (n > number), m] for n, m in r.get("who") or [] if n != number]
    group["current_round"] = group.get("current_round", 1) - 1


def _ajo_skipped_one(group, number):
    """The member whose round `number` was skipped, or None."""
    h, order = ajo_round_over(group, number), group.get("order") or []
    ok = h and 1 <= number <= len(order) and number < group.get("current_round", 1) and order[number - 1] == h.get("collector") and ajo_skipped(h, ajo_each(group))
    return h if ok else None


def ajo_collect_later(group, number):
    """A member whose round was skipped gets a new one, after everybody else. All the others keep their dates, and
    whoever had paid for the skipped round has paid for the new one. False: not possible."""
    entry = _ajo_skipped_one(group, number)
    if entry is None:
        return False
    who, order = entry["collector"], group["order"]
    day, month = _ajo_date_after(group)
    paid = [m for m in order if m != who and m not in (entry.get("unpaid") or [])]
    _ajo_take_out(group, number)
    order.append(who)
    if day and group.get("round_dates") is not None:
        group["round_dates"].append(day)
    if month and group.get("round_months") is not None:
        group["round_months"].append(month)
    if paid:
        group.setdefault("paid_ahead", {})[who] = paid
    if group["current_round"] == len(order):  # everybody else is done: this round starts at once
        ajo_start_round(group)
    return True


def ajo_member_leaves(group, number):
    """A member whose round was skipped leaves the group. What he or she owes from before stays on the list. False: not possible."""
    entry = _ajo_skipped_one(group, number)
    if entry is None or len(group["order"]) <= 2:
        return False
    who = entry["collector"]
    _ajo_take_out(group, number)
    if who not in group["order"]:
        group["members"] = [m for m in group.get("members") or [] if m != who]
        (group.get("accounts") or {}).pop(who, None)
        for n, ticks in group["payments"].items():
            if int(n) >= group["current_round"]:
                ticks.pop(who, None)
        ahead = {k: [m for m in names if m != who] for k, names in (group.pop("paid_ahead", None) or {}).items()}
        if any(ahead.values()):
            group["paid_ahead"] = {k: names for k, names in ahead.items() if names}
    return True


def ajo_member(group, name):
    """What there is to say about a member: {round, state ("now", "later", "collected", "skipped"), amount, date,
    paid, of (earlier rounds paid, and how many there were), late (of them, after the round), owes, owes_for,
    now (paid for the running round? None for the one who collects)}."""
    order, current = group.get("order") or [], group.get("current_round", 1)
    number = order.index(name) + 1 if name in order else 0
    over = ajo_round_over(group, number) if number and number < current else None
    out = {"round": number, "state": "later" if number > current else "now", "amount": ajo_each(group) * len(order), "date": "", "paid": 0, "of": 0, "late": 0, "owes": 0.0, "owes_for": [], "now": None}
    if number < current:
        skipped = over is None or ajo_skipped(over, ajo_each(group))
        out.update(state="skipped" if skipped else "collected", date=(over or {}).get("date", ""))
        if not skipped:
            out["amount"] = float(over.get("amount") or 0)
    for h in ajo_rounds_over(group)[0]:
        if h.get("collector") != name:
            out["of"] += 1
            if name in (h.get("unpaid") or []):
                out["owes"] += ajo_each(group)
                out["owes_for"].append(h.get("round"))
            else:
                out["paid"] += 1
                out["late"] += any(q.get("member") == name for q in h.get("paid_late") or [])
    if number and current <= len(order) and number != current:
        out["now"] = bool((group.get("payments") or {}).get(str(current), {}).get(name))
    return out


def ajo_rename(group, old, new):
    """Another name for a member, everywhere in the group. False when somebody has that name already."""
    new = " ".join(str(new).split())
    everybody = set(group.get("members") or []) | set(group.get("order") or [])
    if not new or old not in everybody or any(m != old and m.lower() == new.lower() for m in everybody):
        return False

    def name(m):
        return new if m == old else m

    def rounds(history):
        for h in history or []:
            if isinstance(h, dict):
                h["collector"] = name(h.get("collector"))
                if h.get("unpaid"):
                    h["unpaid"] = [name(m) for m in h["unpaid"]]
                for q in h.get("paid_late") or []:
                    q["member"] = name(q.get("member"))
    for part in [group] + [c for c in group.get("past_cycles") or [] if isinstance(c, dict)]:
        for key in ("members", "order"):
            if part.get(key):
                part[key] = [name(m) for m in part[key]]
        rounds(part.get("history"))
    for key in ("payments", "paid_on"):
        if key == "payments" or group.get(key):
            group[key] = {n: {name(m): v for m, v in ticks.items()} for n, ticks in (group.get(key) or {}).items()}
    if group.get("paid_ahead"):
        group["paid_ahead"] = {name(k): [name(m) for m in who] for k, who in group["paid_ahead"].items()}
    for key in ("planets", "accounts"):
        if group.get(key):
            group[key] = {name(m): k for m, k in group[key].items()}
    for r in group.get("by_money") or []:
        r["who"] = [[n, name(m)] for n, m in r.get("who") or []]
    return True


# ---- the proof of a payment: when the admin ticked it, and the receipt for it
def ajo_stamp_payments(before, group, now):
    """Writes down when each payment of this cycle was ticked: group["paid_on"] = {"4": {"Ada": "2027-01-01T10:15"}}.
    before: the group as it was saved the last time (None: a new one, or one from a backup: nobody knows when)."""
    kept, was, out = group.get("paid_on") if isinstance(group.get("paid_on"), dict) else {}, (before or {}).get("payments") or {}, {}
    for number, ticks in (group.get("payments") or {}).items():
        for member, paid in ticks.items() if isinstance(ticks, dict) else ():
            on = (kept.get(number) or {}).get(member) or (now if before is not None and not (was.get(number) or {}).get(member) else "")
            if paid and on:
                out.setdefault(number, {})[member] = on
    group["paid_on"] = out
    if not out:
        group.pop("paid_on")


def ajo_receipt(group, member, number):
    """What stands on the receipt for a payment: {"round", "of", "collector", "amount", "label", "on" ("2027-01-01T10:15", only a
    day, or ""), "late", "code"}. None: this payment is not confirmed, or it is the round in which the member collects."""
    order, current, each = group.get("order") or [], int(group.get("current_round") or 1), ajo_each(group)
    if member not in order or not 1 <= number <= min(len(order), current):
        return None
    collector, on, late = order[number - 1], ((group.get("paid_on") or {}).get(str(number)) or {}).get(member, ""), False
    if number < current:
        over = ajo_round_over(group, number)
        if over is None or ajo_skipped(over, each) or member in (over.get("unpaid") or []):
            return None
        collector = over.get("collector") or collector
        later = next((q for q in over.get("paid_late") or [] if q.get("member") == member), None)
        if later:
            on, late = str(later.get("date") or ""), True
    elif not ((group.get("payments") or {}).get(str(number)) or {}).get(member):
        return None
    if collector == member:
        return None
    sign = hashlib.sha256(f"{group.get('id')}|{number}|{member}|{collector}|{on}|{round(each * 100)}".encode("utf-8")).hexdigest()[:8].upper()
    return {"round": number, "of": len(order), "collector": collector, "amount": each, "label": ajo_round_label(group, number - 1), "on": on, "late": late, "code": f"{sign[:4]}-{sign[4:]}"}


def ajo_receipts(group, member):
    """All the receipts of a member in this cycle, the newest first."""
    every = (ajo_receipt(group, member, n) for n in range(int(group.get("current_round") or 1), 0, -1))
    return [r for r in every if r]


# ---- where the money goes: the bank account of every member
BANKS = ("Access Bank", "ALAT by Wema", "Carbon", "Citibank", "Ecobank", "FairMoney", "FCMB", "Fidelity Bank", "First Bank", "Globus Bank", "GTBank", "Jaiz Bank", "Keystone Bank", "Kuda",
         "Lotus Bank", "Moniepoint", "OPay", "Optimus Bank", "PalmPay", "Parallex Bank", "Polaris Bank", "PremiumTrust Bank", "Providus Bank", "Signature Bank", "Stanbic IBTC",
         "Standard Chartered", "Sterling Bank", "SunTrust Bank", "TAJBank", "Titan Trust Bank", "UBA", "Union Bank", "Unity Bank", "VBank", "Wema Bank", "Zenith Bank")


def banks_like(typed, most=5):
    """Nigerian banks for what was typed so far: first the ones that begin with it."""
    typed = " ".join(str(typed or "").lower().split())
    if not typed or any(typed == b.lower() for b in BANKS):
        return []
    return ([b for b in BANKS if b.lower().startswith(typed)] + [b for b in BANKS if typed in b.lower() and not b.lower().startswith(typed)])[:most]


def ajo_account(group, name):
    """{"bank", "number", "name"} of a member, or None. A second hand ("Ada (2)") has the account of the first."""
    kept = group.get("accounts") if isinstance(group.get("accounts"), dict) else {}
    for who in (name, re.sub(r" \(\d+\)$", "", str(name))):
        a = kept.get(who)
        if isinstance(a, dict) and a.get("number"):
            return {"bank": str(a.get("bank") or ""), "number": str(a["number"]), "name": str(a.get("name") or "")}
    return None


def account_number(typed, code="NGN"):
    """The number as it is copied: (number, "") or ("", what is wrong with it). In Nigeria it has ten digits."""
    number = re.sub(r"[\s.\-]+", "", str(typed or "")).upper()
    if code == "NGN":
        return (number, "") if re.fullmatch(r"[0-9]{10}", number) else ("", "A Nigerian account number has 10 digits." if number else "Type the account number.")
    return (number, "") if re.fullmatch(r"\+?[A-Z0-9]{4,34}", number) else ("", "This number does not look right." if number else "Type the account number.")


def ajo_set_account(group, name, bank="", number="", holder=""):
    """Writes down where a member wants the money. Without a number it is taken away. False: nothing has changed."""
    before = ajo_account(group, name)
    kept = dict(group.get("accounts") or {})
    if number:
        kept[name] = {"bank": " ".join(str(bank).split())[:40], "number": str(number)[:40], "name": " ".join(str(holder).split())[:60]}
    else:
        kept.pop(name, None)
    group["accounts"] = kept
    if not kept:
        group.pop("accounts")
    return ajo_account(group, name) != before


def account_words(a):
    """'0123456789, GTBank, ADA OBI'"""
    return ", ".join(x for x in (a["number"], a["bank"], a["name"]) if x)


def ajo_new_cycle(group):
    """The cycle that is over moves to the past ones, and the group is ready for new names and a new order."""
    group.setdefault("past_cycles", []).append({"history": list(group.get("history") or []), "order": list(group.get("order") or []), "contribution_amount": group.get("contribution_amount", 0)})
    group.update(members=[], order=[], round_months=[], current_round=1, payments={}, history=[], contribution_amount=0)
    for key in ("due_day", "pending_due_date", "round_dates", "paid_ahead", "round_since", "paid_on"):
        group.pop(key, None)
    ajo_forget_money(group)


def ajo_forget_money(group):
    """New rounds: the entries of the old ones still count as seen, but they belong to no round any more."""
    for r in group.get("by_money") or []:
        r["who"] = []


# ---- the planets: every member has one, in the list of names, in the live draw and in the pictures
AJO_PLANETS = 12                                # draw_planet_00.webp and so on
AJO_SIGNS = "🟡🔵🔴🌍🟣🔥🟢🪐🌸🌏🟠🌀"                # the same planets in a WhatsApp message


def ajo_planets(group, names=None):
    """{name: number of the planet}. Whoever has a planet keeps it. The others get the one that is used least, and
    always the same one for the same group: so all the phones of a group show the same planets."""
    names = list((group.get("order") or group.get("members") or []) if names is None else names)
    given = group.get("planets") if isinstance(group.get("planets"), dict) else {}
    out, used = {}, [0] * AJO_PLANETS
    for name in names:
        k = given.get(name)
        if name not in out and isinstance(k, int) and not isinstance(k, bool) and 0 <= k < AJO_PLANETS:
            out[name] = k
            used[k] += 1
    mix = sorted(range(AJO_PLANETS), key=lambda k: hashlib.sha256(f"{group.get('id')}/{k}".encode()).digest())
    for name in names:
        if name not in out:
            k = min(mix, key=lambda p: used[p])
            out[name] = k
            used[k] += 1
    return out


def ajo_keep_planets(group):
    """Writes the planets into the group. The members of its past cycles keep theirs for the next time."""
    before = {m for c in group.get("past_cycles") or [] if isinstance(c, dict) for m in c.get("order") or []}
    given = group.get("planets") if isinstance(group.get("planets"), dict) else {}
    group["planets"] = {**{m: k for m, k in given.items() if m in before}, **ajo_planets(group)}


# ---- the file with a group: the admin sends it, the members tap it in WhatsApp and the app opens it
GROUP_MARK = b"NFHAJO1\n"


def pack_ajo_group(group, key=None):
    """The group as a small file for its members. Their copy is always one to look at, not to change.
    key: the group is live, and with this they follow it (see live_ajo.py)."""
    copy = {k: v for k, v in group.items() if k not in ("last_shared_at", "last_sent_on", "by_money", "round_since", "live")}
    copy["is_admin"] = False
    if key:
        copy["live"] = {"key": key}
    copy["currency"] = group.get("currency") or countries.money().code  # a member can live in another country
    return GROUP_MARK + zlib.compress(json.dumps(copy, ensure_ascii=False).encode("utf-8"), 9)


def unpack(data, most=8_000_000):
    """Compressed data, opened. Never more than this much: a tiny file can hide a gigantic one."""
    opener = zlib.decompressobj()
    out = opener.decompress(data, most)
    if opener.unconsumed_tail:
        raise ValueError("too big")
    return out


def clean_ajo_group(raw):
    """A group from somebody else's file, or None when it isn't one. Anybody can make a file, so only what the
    app knows is taken over, each thing in the right form: a strange file must never stop the Ajo page."""
    def words(x, most=60):
        return " ".join(str(x).split())[:most] if isinstance(x, (str, int, float)) and not isinstance(x, bool) else ""

    def number(x, most=1e12):
        try:
            x = float(x)
        except (TypeError, ValueError, OverflowError):
            return 0.0
        return x if math.isfinite(x) and 0 <= x <= most else 0.0

    def listed(x, most=200):
        return x[:most] if isinstance(x, list) else []

    def names(x):
        return [n for n in (words(m) for m in listed(x)) if n]

    def day(x):
        try:
            return datetime.date.fromisoformat(str(x)[:10]).isoformat()
        except ValueError:
            return ""

    def rounds(x):
        out = []
        for h in listed(x):
            if isinstance(h, dict):
                done = {"round": int(number(h.get("round"), 1000)), "collector": words(h.get("collector")), "amount": number(h.get("amount")), "date": day(h.get("date"))}
                if names(h.get("unpaid")):
                    done["unpaid"] = names(h.get("unpaid"))
                late = [{"member": words(q.get("member")), "date": day(q.get("date"))} for q in listed(h.get("paid_late")) if isinstance(q, dict) and words(q.get("member"))]
                if late:
                    done["paid_late"] = late
                if isinstance(h.get("skipped"), bool):
                    done["skipped"] = h["skipped"]
                out.append(done)
        return out

    if not isinstance(raw, dict) or not isinstance(raw.get("id"), str) or not words(raw["id"], 40) or not words(raw.get("name")) or not isinstance(raw.get("members", []), list):
        return None
    order = names(raw.get("order"))
    group = {"id": words(raw["id"], 40), "name": words(raw["name"]), "members": names(raw.get("members")), "contribution_amount": number(raw.get("contribution_amount")), "order": order,
             "current_round": max(1, min(int(number(raw.get("current_round"), 1000)), len(order) + 1)), "history": rounds(raw.get("history")),
             "rules": str(raw.get("rules") or "")[:2000] if isinstance(raw.get("rules"), str) else "", "is_admin": False}
    paid = raw.get("payments") if isinstance(raw.get("payments"), dict) else {}
    group["payments"] = {words(k, 6): {words(m): bool(v) for m, v in list(who.items())[:200] if words(m)} for k, who in list(paid.items())[:200] if isinstance(who, dict)}
    stamped = raw.get("paid_on") if isinstance(raw.get("paid_on"), dict) else {}
    stamped = {words(k, 6): {words(m): str(v)[:16] for m, v in list(who.items())[:200] if words(m) and re.fullmatch(r"20\d\d-[01]\d-[0-3]\dT[0-2]\d:[0-5]\d(:\d\d)?", str(v)[:19])} for k, who in list(stamped.items())[:200] if isinstance(who, dict)}
    if any(stamped.values()):
        group["paid_on"] = {k: who for k, who in stamped.items() if who}
    ahead = raw.get("paid_ahead") if isinstance(raw.get("paid_ahead"), dict) else {}
    ahead = {words(k): names(v) for k, v in list(ahead.items())[:200] if words(k) and names(v)}
    if isinstance(raw.get("currency"), str) and raw["currency"] in countries.CURRENCIES:
        group["currency"] = raw["currency"]
    if ahead:
        group["paid_ahead"] = ahead
    given = raw.get("planets") if isinstance(raw.get("planets"), dict) else {}
    given = {words(k): v for k, v in list(given.items())[:400] if words(k) and isinstance(v, int) and not isinstance(v, bool) and 0 <= v < AJO_PLANETS}
    if given:
        group["planets"] = given
    accounts = raw.get("accounts") if isinstance(raw.get("accounts"), dict) else {}
    accounts = {words(k): {"bank": words(a.get("bank"), 40), "number": words(a.get("number"), 40), "name": words(a.get("name"))} for k, a in list(accounts.items())[:400] if words(k) and isinstance(a, dict) and words(a.get("number"), 40)}
    if accounts:
        group["accounts"] = accounts
    if raw.get("every") in ("week", "2weeks", "month"):
        group["every"] = raw["every"]
    dates = [day(d) for d in listed(raw.get("round_dates"))]
    if dates and all(dates):
        group["round_dates"] = dates
    months = [m for m in listed(raw.get("round_months")) if isinstance(m, str) and re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", m)]
    if months:
        group["round_months"] = months
    if 1 <= number(raw.get("due_day"), 31) <= 31:
        group["due_day"] = int(raw["due_day"])
    if day(raw.get("pending_due_date")):
        group["pending_due_date"] = day(raw["pending_due_date"])
    try:
        group["updated_at"] = datetime.datetime.fromisoformat(str(raw.get("updated_at"))).isoformat(timespec="seconds")
    except ValueError:
        pass
    past = [{"history": rounds(c.get("history")), "order": names(c.get("order")), "contribution_amount": number(c.get("contribution_amount"))} for c in listed(raw.get("past_cycles")) if isinstance(c, dict)]
    if past:
        group["past_cycles"] = past
    return group


# ---------------------------------------------------------------------------
# DEBTS: who owes you, and who you owe
# ---------------------------------------------------------------------------
def debt_left(debt):
    """How much of a debt is still open."""
    try:
        total = float(debt.get("amount") or 0)
        paid = sum(float(p.get("amount") or 0) for p in debt.get("payments") or [])
    except (TypeError, ValueError):
        return 0.0
    return max(round(total - paid, 2), 0.0)


def debt_totals(debts):
    """(owed to me, I owe), counting only what is still open."""
    mine = sum(debt_left(d) for d in debts or [] if d.get("kind") == "owed_to_me")
    theirs = sum(debt_left(d) for d in debts or [] if d.get("kind") == "i_owe")
    return mine, theirs


def debt_due(debt):
    try:
        return datetime.date.fromisoformat(str(debt.get("due") or ""))
    except ValueError:
        return None


def debts_in_order(debts):
    """Open debts first, the nearest due date on top; paid ones last."""
    far = datetime.date.max
    return sorted(debts or [], key=lambda d: (debt_left(d) <= 0, debt_due(d) or far, str(d.get("created") or "")))


# Words that say nothing about who paid or what for
_PLAIN_WORDS = {
    "pay", "paid", "payment", "send", "sent", "money", "the", "for", "and", "with", "from", "this", "that", "his", "her", "their", "your",
    "transfer", "trf", "frm", "nip", "naira", "ngn", "debit", "credit", "alert", "account", "acct", "bank", "amount", "balance", "date", "time",
    "via", "ref", "txn", "transaction", "plus", "own", "back", "owe", "owes", "owed", "lent", "borrowed", "borrow", "auto",
    "mrs", "miss", "alhaji", "alhaja", "chief", "engr", "pastor", "mummy", "mama", "daddy", "papa", "baba", "uncle", "aunty", "auntie",
    "brother", "sister", "bro", "sis", "oga", "boss", "madam", "friend"}


def _words(text):
    return {w for w in re.findall(r"[^\W_]+", str(text or "").lower()) if len(w) >= 3 and not w.isdigit() and w not in _PLAIN_WORDS}


def entry_key(entry):
    """What an entry in Money is known by. Its note and category may be changed later, so they are not in it."""
    try:
        amount = float(entry.get("amount") or 0)
    except (TypeError, ValueError):
        amount = 0.0
    return f"{entry.get('date', '')}|{entry.get('time', '')}|{amount:.2f}|{entry.get('type', '')}"


def _from_debts_page(entry, person):
    """True for entries the Debts page wrote itself: they are already counted there."""
    if entry.get("debt"):
        return True
    note = str(entry.get("note") or "")
    return entry.get("category") in ("Borrowed", "Other") and note in (f"{person} paid back", f"Lent to {person}", f"Paid back {person}", f"Borrowed from {person}")


def match_debts(debts, entries, details=None):
    """Looks in Money for what settles a debt. Returns (paid, maybe).

    paid: [(debt, entry)]: the same amount, and the name or the note you wrote with the debt is in the
    entry. maybe: {debt id: entry}: only the amount or only the name is the same, so the app asks.
    details: {entry_key: the full text of a bank alert}, for entries that came in just now.
    Money that was there before the debt was written down never counts, and nothing counts twice."""
    details = details or {}
    used = {p.get("entry") for d in debts for p in d.get("payments") or [] if p.get("entry")}
    paid, maybe = [], {}
    for debt in debts_in_order(debts):
        left = debt_left(debt)
        if left <= 0:
            continue
        kind = "income" if debt.get("kind") == "owed_to_me" else "expense"
        since, person = str(debt.get("created") or ""), str(debt.get("person") or "").strip()
        names, notes = _words(person), _words(debt.get("note"))
        no = set(debt.get("not_entries") or [])
        best = None
        for entry in entries or []:
            if not isinstance(entry, dict) or entry.get("type") != kind or str(entry.get("date") or "") < since:
                continue
            key = entry_key(entry)
            if key in used or key in no or _from_debts_page(entry, person):
                continue
            try:
                same = abs(float(entry.get("amount") or 0) - left) < 1
            except (TypeError, ValueError):
                continue
            text = f"{entry.get('note') or ''} {entry.get('alert') or ''} {details.get(key, '')}".lower()
            words = _words(text)

            def said(wanted):  # banks often write names without a space between them
                return sum(1 for w in wanted if w in words or (len(w) >= 4 and w in text))
            name, note = said(names), said(notes)
            if same and (name or note):
                score = 100 + 10 * name + note
            elif same:
                score = 20
            elif name:
                score = 10 + name
            else:
                continue
            place = (score, str(entry.get("date") or ""), str(entry.get("time") or ""))
            # The first payment that fits settles it; of the uncertain ones the newest is asked about.
            if best is None or place[0] > best[0][0] or (place[0] == best[0][0] and (place[1:] < best[0][1:]) == (score >= 100)):
                best = (place, entry, key)
        if best and best[0][0] >= 100:
            paid.append((debt, best[1]))
            used.add(best[2])
        elif best:
            maybe[debt["id"]] = best[1]
    maybe = {k: e for k, e in maybe.items() if entry_key(e) not in used}
    return paid, maybe


def pay_debt(debt, entry, sure=True):
    """Writes money from Money down as a payment of this debt."""
    amount = min(float(entry.get("amount") or 0), debt_left(debt))
    if sure:
        amount = debt_left(debt)  # the same amount, give or take a kobo
    debt["payments"] = (debt.get("payments") or []) + [{
        "date": str(entry.get("date") or "")[:10], "amount": round(amount, 2), "entry": entry_key(entry),
        "from": re.sub(r"^\s*Auto:\s*", "", str(entry.get("alert") or entry.get("note") or ""))[:80],
        "alert": bool(entry.get("alert") or str(entry.get("note") or "").startswith("Auto:"))}]


def debts_follow_money(debts, entries, book, today):
    """Takes payments out again whose entry was deleted or changed in Money. book: the profile that
    is open (only its entries are here). Returns how many debts changed."""
    keys, changed = {entry_key(e) for e in entries or [] if isinstance(e, dict)}, 0
    fresh = (today - datetime.timedelta(days=60)).isoformat()
    for debt in debts:
        keep = [p for p in debt.get("payments") or []
                if not p.get("entry") or p["entry"] in keys or str(p.get("book") or "") != str(book) or str(p.get("date") or "") < fresh]
        if len(keep) != len(debt.get("payments") or []):
            debt["payments"], changed = keep, changed + 1
    return changed


# ---- money from the members of an Ajo group: whoever has paid is ticked by itself
def _hands(name):
    """'Maro (2)' is the second hand of Maro: the same person."""
    return re.sub(r"\s*\(\d+\)$", "", str(name)).strip()


def _entry_time(entry):
    return f"{str(entry.get('date') or '')[:10]}T{str(entry.get('time') or '00:00')[:5]}"


def ajo_follow_money(groups, entries, now, details=None, taken=(), me=""):
    """Looks in Money for what members paid into the groups you run, and ticks them. An entry counts when it came in
    after the round began, is one contribution (or several, for somebody who owes for more than one), and has the
    member's name in it. Every entry counts once, and the group remembers which ones: somebody you untick again
    stays unticked. taken: entries that paid a debt already; me: your own name, which banks often put in as well.
    now: 'YYYY-MM-DDTHH:MM'. Returns ([{group, id, member, amount, rounds}], did anything change)."""
    details, done, changed = details or {}, [], False
    mine = [g for g in groups if g.get("is_admin", True) and g.get("order") and ajo_each(g) >= 1]
    for g in mine:
        if not g.get("round_since"):  # a round that began before the app looked at this: only new money counts
            g["round_since"], changed = now, True
    if not mine:
        return done, changed
    since = min(str(g["round_since"]) for g in mine)
    seen = set(taken) | {r.get("entry") for g in mine for r in g.get("by_money") or []}
    fresh = [e for e in entries or [] if isinstance(e, dict) and e.get("type") == "income" and str(e.get("date") or "") >= since[:10] and _entry_time(e) >= since and entry_key(e) not in seen]
    mine_too = _words(me)

    def candidates(entry, text, amount):
        """[(how well the name fits, how near the day is, group, what is paid with it)], the best one first."""
        words, out, when = _words(text), [], _entry_time(entry)
        for g in mine:
            parts = round(amount / ajo_each(g))
            if parts < 1 or abs(amount - parts * ajo_each(g)) >= 1 or when < str(g["round_since"]):
                continue
            due = ajo_due_date(g, g.get("current_round", 1) - 1)
            try:
                away = abs((due - datetime.date.fromisoformat(when[:10])).days) if due else 9999
            except ValueError:
                away = 9999
            for person in dict.fromkeys(_hands(m) for m in g["order"]):
                name = _words(person)
                if not name - mine_too:
                    continue
                # A short name has to stand there as a word: "Love" is not in "Loveth". Long ones the banks write together at times.
                score = sum(10 if w in words else 4 if len(w) >= 6 and w in text else 0 for w in name - mine_too)
                slots = _ajo_open(g, person) if score else []
                if len(slots) >= parts:
                    out.append((-score, away, len(out), g, person, slots[:parts]))
        return sorted(out)

    for entry in sorted(fresh, key=_entry_time):
        key = entry_key(entry)
        try:
            amount = float(entry.get("amount") or 0)
        except (TypeError, ValueError):
            continue
        if key in seen or amount < 1:
            continue
        text = f"{entry.get('note') or ''} {entry.get('alert') or ''} {details.get(key, '')}".lower()
        best = candidates(entry, text, amount)
        if len(best) > 1 and best[0][0] == best[1][0] and best[0][4] != best[1][4]:  # two names: "from Ese to Linton"
            best = candidates(entry, re.split(r"\bto\b", text)[0], amount)
        if not best or len(best) > 1 and best[0][0] == best[1][0] and best[0][4] != best[1][4]:
            continue
        *_, g, person, slots = best[0]
        day = str(entry.get("date") or "")[:10]
        for number, member in slots:
            if number == g.get("current_round", 1):
                g["payments"][str(number)][member] = True
            else:
                h = ajo_round_over(g, number)
                h["unpaid"].remove(member)
                h["amount"] = float(h.get("amount") or 0) + ajo_each(g)
                h.setdefault("paid_late", []).append({"member": member, "date": day})
                if not h["unpaid"]:
                    h.pop("unpaid")
        g["by_money"] = ((g.get("by_money") or []) + [{"entry": key, "who": [[n, m] for n, m in slots], "date": day}])[-300:]
        seen.add(key)
        done.append({"group": g.get("name", countries.circle()), "id": g.get("id"), "member": person, "amount": amount, "rounds": [n for n, _m in slots]})
        changed = True
    return done, changed


def _ajo_open(group, person):
    """What this person still has to pay: [(round, name in the group)]. The running round first, then the oldest."""
    number, order, out = group.get("current_round", 1), group.get("order") or [], []
    if 1 <= number <= len(order):
        ticks = group.setdefault("payments", {}).setdefault(str(number), {m: False for m in order if m != order[number - 1]})
        out += [(number, m) for m in order if m != order[number - 1] and _hands(m) == person and not ticks.get(m)]
    owing = [(o["round"], o["member"]) for o in ajo_still_owing(group) if _hands(o["member"]) == person]
    return out + sorted(owing, key=lambda o: o[0] or 0)


def ajo_seen_in_money(group, number):
    """{member: the day} of the payments for a round that the app found in Money by itself."""
    return {m: r.get("date") for r in group.get("by_money") or [] for n, m in r.get("who") or [] if n == number}


def debt_paid_on(debt):
    """The day the last payment was made (for a debt that is paid), or None."""
    try:
        return max(datetime.date.fromisoformat(str(p.get("date") or "")) for p in debt.get("payments") or [])
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# REMINDERS THE PHONE RINGS BY ITSELF, ALSO WHILE THE APP IS CLOSED
# ---------------------------------------------------------------------------
def _some_names(people, show=2):
    """'Ada', 'Ada and Bola', 'Ada, Bola and Chidi', 'Ada, Bola and 3 more'."""
    people = [str(p) for p in people]
    if len(people) <= show + 1:
        return " and ".join([", ".join(people[:-1])] + people[-1:]) if len(people) > 1 else "".join(people)
    return f"{', '.join(people[:show])} and {len(people) - show} more"


def phone_reminders(todos, debts, groups, after, show_amounts=True, hour=9, limit=60, me=None):
    """Everything the phone should ring for after a moment, the soonest first:
    [{"key", "when", "title", "body", "page", "todo"}].

    To-dos ring at the time you chose. Debts ring the day before and on the day. An Ajo round rings
    three days before and on the day (the round now running, and the next one). me: {group: your own name}, in the
    groups you follow live: then it doesn't ring for a payment that is confirmed already."""
    out = []

    def money(value, code=None):
        with countries.using(code):
            return countries.write(value, 0)

    def add(key, when, title, body, page, todo=""):
        if when > after:
            out.append({"key": key, "when": when, "title": title, "body": body, "page": page, "todo": todo})

    def at(day):
        return datetime.datetime.combine(day, datetime.time(hour, 0))

    def short(day):  # the date is always in the text: a phone that was off can ring a day late
        return f"{day.day} {day.strftime('%b')}"

    for t in todos or []:
        try:
            when = datetime.datetime.fromisoformat(str(t.get("due") or "")).replace(tzinfo=None)
        except ValueError:
            continue
        try:
            amount = max(float(t.get("amount") or 0), 0.0)
        except (TypeError, ValueError):
            amount = 0.0
        add(f"todo:{t.get('id')}", when, "To-do reminder",
            str(t.get("text") or "") + (f" ({money(amount)})" if amount and show_amounts else ""), "Home", str(t.get("id")))

    for d in debts or []:
        due, left = debt_due(d), debt_left(d)
        if due is None or left <= 0:
            continue
        who = str(d.get("person") or "").strip() or "Someone"
        note = f" ({d['note']})" if d.get("note") else ""
        for days, word in ((1, "tomorrow"), (0, "today")):
            title = f"{who} should pay you back {word}" if d.get("kind") == "owed_to_me" else f"Pay {who} back {word}"
            body = (f"{money(left)} is due" if show_amounts else "The date you agreed is") + f" {word}, {short(due)}{note}."
            add(f"debt:{d.get('id')}:{days}", at(due - datetime.timedelta(days=days)), title, body, "Debts")

    for g in groups or []:
        try:
            order = list(g.get("order") or [])
            now_on = int(g.get("current_round") or 1)
            each = float(g.get("contribution_amount") or 0)
        except (TypeError, ValueError):
            continue
        name, admin, code = str(g.get("name") or countries.circle()), g.get("is_admin", True), g.get("currency")
        for number in range(max(now_on, 1), min(now_on + 1, len(order)) + 1):
            due = ajo_due_date(g, number - 1)
            if due is None:
                continue
            collector = order[number - 1]
            paid = (g.get("payments") or {}).get(str(number)) or {}
            unpaid = [m for m in order if m != collector and not paid.get(m)]
            for days, word in ((3, "in 3 days"), (0, "today")):
                mine = (me or {}).get(g.get("id")) if not admin else None
                if mine and mine == collector:
                    body = f"It is your turn: you collect {money(each * len(order), code)}." if show_amounts and each else "It is your turn: you collect."
                elif mine and paid.get(mine):
                    continue
                elif not admin:
                    # A member's copy doesn't know who has paid by now.
                    body = f"Send your {money(each, code)}. " if show_amounts and each else "Time to send your money. "
                    body += f"{collector} collects this time."
                elif number > now_on:
                    body = f"{collector} collects. Time to remind everyone."
                elif unpaid:
                    body = f"Not paid yet: {_some_names(unpaid)}."
                elif days == 0:
                    pot = f"the {money(each * len(order), code)}" if show_amounts and each else "the money"
                    body = f"Everyone has paid. Give {collector} {pot} today."
                else:
                    continue
                add(f"ajo:{g.get('id')}:{number}:{days}", at(due - datetime.timedelta(days=days)),
                    f"{name}: round {number} is {word} ({short(due)})", body, "Ajo Groups")
    out.sort(key=lambda r: r["when"])
    return out[:limit]


def draw_reminders(groups, live, after, fast=0, ahead=10):
    """A live group has planned its draw: the phones ring ten minutes before, so that everybody can witness it. The same
    kind of list as above. live: {group: what this phone keeps about it, see live_ajo.py}; fast: how many milliseconds
    the clock of this phone is ahead of the one that counts for all."""
    out = []
    for g in groups or []:
        known = (live or {}).get(g.get("id")) or {}
        draw = known.get("draw") or {}
        if "given" in draw or known.get("over"):
            continue
        try:
            at = datetime.datetime.fromtimestamp((float(draw["at"]) + fast) / 1000)
        except (KeyError, TypeError, ValueError, OSError, OverflowError):
            continue
        when = at.replace(second=0, microsecond=0) - datetime.timedelta(minutes=ahead)
        if when > after:
            hour = at.strftime("%I:%M %p").lstrip("0")
            out.append({"key": f"draw:{draw.get('id')}", "when": when, "title": f"{g.get('name') or countries.circle()}: draw at {hour}",
                        "body": "Your members will be waiting. Open the app and stay on the page of the group." if "pen" in known
                        else "Open the app and watch who collects first, together with everybody.",
                        "page": f"Ajo Groups:{g.get('id')}", "todo": ""})
    return out


# ---------------------------------------------------------------------------
# SEARCH
# ---------------------------------------------------------------------------
_TYPED_AMOUNT = re.compile(r"(?<![\w.,])(?:ngn\s*|[^\w\s.,<>=()\[\]/+-]{1,3}\s*|n(?=\d))?(\d{1,3}(?: \d{3})+(?![\d,])|\d[\d,]*(?:\.\d+)?)\s?(k|thousand|m|million|b|bn|billion)?(?![\w.]*\w)")
_TIMES = {"k": 1e3, "thousand": 1e3, "m": 1e6, "million": 1e6, "b": 1e9, "bn": 1e9, "billion": 1e9}


def amount_wish(words):
    """An amount in what somebody types into the search: "400000", "₦400,000", "400k", "above 5000", "food below 2k",
    "1000 to 5000". Returns (the other words, the amount, a second one, how). how: "above", "below" or "between" when that was
    typed too, else "". The amount is None when there is none, or when there are some that don't belong together."""
    text, numbers = " ".join(str(words or "").lower().split()), []

    def mark(m):
        numbers.append((float(m[1].replace(",", "").replace(" ", "")) * _TIMES.get(m[2], 1), m[0]))
        return f"{{{len(numbers) - 1}}}"

    def back(rest):  # what is no amount is a word like the others
        return " ".join(re.sub(r"\{(\d+)\}", lambda m: numbers[int(m[1])][1], rest).split())
    marked = re.sub(r"(?<=\d)\s*[–—]\s*(?=\S*\d)", "-", text)
    if re.fullmatch(r"\D*\d[\d,.]*\s?[kmb]?-\D?\d[\d,.]*\s?[kmb]?\D*", marked):  # two amounts with a dash: no date and no phone number
        a, b = (re.sub(r"\D", "", x) for x in marked.split("-", 1))
        if len(b) > 2 and a[:1] != "0" and b[:1] != "0":
            marked = marked.replace("-", " to ")
    marked = _TYPED_AMOUNT.sub(mark, marked)
    for how, pattern in (("between", r"(?:between|from)?\s*\{(\d+)\}\s*to\s*\{(\d+)\}"), ("between", r"between\s*\{(\d+)\}\s*and\s*\{(\d+)\}"),
                         ("below", r"(?:\bbelow|\bunder|\bless than|\bnot more than|\bat most|\bup to|<=?)\s*\{(\d+)\}"), ("above", r"(?:\babove|\bover|\bmore than|\bat least|\bfrom|>=?)\s*\{(\d+)\}"),
                         ("above", r"\{(\d+)\}\s*(?:(?:and|or) (?:above|more|over|up)\b|upwards?\b|\+)"), ("below", r"\{(\d+)\}\s*(?:and|or) (?:below|less|under)\b")):
        m = re.search(pattern, marked)
        if m:
            found = sorted(numbers[int(g)][0] for g in m.groups())
            return back(marked[:m.start()] + " " + marked[m.end():]), found[0], found[1] if len(found) > 1 else None, how
    if len(numbers) != 1:
        return back(marked), None, None, ""
    return back(marked.replace("{0}", " ")), numbers[0][0], None, ""


def amount_of(entry):
    try:
        return float(entry.get("amount") or 0)
    except (TypeError, ValueError, AttributeError):
        return 0.0


def same_amount(value, typed):
    """400,000.50 is found with 400000 too: the kobo only count when you type them."""
    return abs(value - typed) < 0.005 or (typed == int(typed) and int(value) == int(typed))


def search_transactions(transactions, words="", kind="", category="", limit=None, low=None, high=None, equal=None, largest=False):
    """Entries from every month that contain all the words (note, category, bank wording or amount), newest first, or the
    largest first. low, high: only amounts from here, up to here. equal: exactly this amount, or this number in the words of an
    entry (a reference, a house number). Returns [(index in the saved list, entry)]."""
    wanted = [w for w in (words or "").lower().replace(",", "").split() if w]
    digits = f"{equal:.0f}" if equal is not None and equal == int(equal) else None
    hits = []
    for i, t in enumerate(transactions or []):
        if not isinstance(t, dict) or (kind and t.get("type") != kind) or (category and (t.get("category") or "Other") != category):
            continue
        value = amount_of(t)
        if (low is not None and value < low - 0.004) or (high is not None and value > high + 0.004):
            continue
        if equal is not None and not same_amount(value, equal):
            # (A balance in the words of a bank, "400,000.00", is not meant: that is another amount.)
            if not digits or not any(digits in n and not re.search(r",\d{3}|\.\d", n) for k in ("note", "category", "alert") for n in re.findall(r"\d[\d,.]*\d|\d", str(t.get(k) or ""))):
                continue
        if wanted:
            text = " ".join(str(t.get(k) or "") for k in ("note", "category", "alert")).lower() + f" {value:.2f}"
            if not all(w in text for w in wanted):
                continue
        hits.append((i, t))
    hits.sort(key=lambda p: (str(p[1].get("date") or ""), 1 if p[1].get("time") else 0, str(p[1].get("time") or ""), -p[0]), reverse=True)
    if largest:
        hits.sort(key=lambda p: -amount_of(p[1]))
    return hits[:limit] if limit else hits


# ---------------------------------------------------------------------------
# EXCEL FILE (.xlsx is a zip of small XML files, so no extra package is needed)
# ---------------------------------------------------------------------------
_BAD_XML = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")
_STYLE = {"text": 0, "head": 1, "money": 2, "date": 3, "title": 4, "money_bold": 5, "bold": 6, "head_r": 7}


def _col_name(n):
    name = ""
    while n:
        n, r = divmod(n - 1, 26)
        name = chr(65 + r) + name
    return name


def _cell(ref, value, kind):
    style = _STYLE.get(kind, 0)
    if value is None or value == "":
        return f'<c r="{ref}" s="{style}"/>' if style else ""
    if isinstance(value, datetime.date):
        value = (value - datetime.date(1899, 12, 30)).days
        return f'<c r="{ref}" s="{_STYLE["date"]}"><v>{value}</v></c>'
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return f'<c r="{ref}" s="{style}"><v>{round(float(value), 2):.10g}</v></c>'
    text = escape(_BAD_XML.sub("", str(value)))
    return f'<c r="{ref}" s="{style}" t="inlineStr"><is><t xml:space="preserve">{text}</t></is></c>'


def build_xlsx(sheets):
    """sheets: [{"name", "widths": [..], "rows": [[(value, kind), ...], ...], "freeze": rows on top
    that stay in view, "filter": header row number or None, "one_wide": printed on paper, all columns stand beside each
    other}]. Returns the file as bytes."""
    used = set()
    names = []
    for s in sheets:
        base = re.sub(r"[\[\]:*?/\\']", " ", s["name"]).strip()[:31] or "Sheet"
        name, n = base, 2
        while name.lower() in used:
            name, n = f"{base[:27]} {n}", n + 1
        used.add(name.lower())
        names.append(name)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                   '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
                   + "".join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                             for i in range(1, len(sheets) + 1)) + "</Types>")
        z.writestr("_rels/.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
                   "</Relationships>")
        filters = "".join(
            f'<definedName name="_xlnm._FilterDatabase" localSheetId="{i}" hidden="1">'
            f"'{escape(names[i])}'!$A${s['filter']}:${_col_name(len(s['widths']))}${max(len(s['rows']), s['filter'])}</definedName>"
            for i, s in enumerate(sheets) if s.get("filter"))
        z.writestr("xl/workbook.xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                   'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
                   + "".join(f'<sheet name="{escape(n, {chr(34): "&quot;"})}" sheetId="{i}" r:id="rId{i}"/>' for i, n in enumerate(names, 1))
                   + "</sheets>" + (f"<definedNames>{filters}</definedNames>" if filters else "") + "</workbook>")
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   + "".join(f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>'
                             for i in range(1, len(sheets) + 1))
                   + f'<Relationship Id="rId{len(sheets) + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
                   "</Relationships>")
        z.writestr("xl/styles.xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                   '<numFmts count="2"><numFmt numFmtId="164" formatCode="dd\\ mmm\\ yyyy"/>'
                   '<numFmt numFmtId="165" formatCode="#,##0.00;[Red]\\-#,##0.00"/></numFmts>'
                   '<fonts count="4"><font><sz val="11"/><name val="Calibri"/></font>'
                   '<font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font>'
                   '<font><b/><sz val="16"/><color rgb="FF4B0082"/><name val="Calibri"/></font>'
                   '<font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
                   '<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>'
                   '<fill><patternFill patternType="solid"><fgColor rgb="FF4B0082"/><bgColor indexed="64"/></patternFill></fill></fills>'
                   '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
                   '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
                   '<cellXfs count="8">'
                   '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
                   '<xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1"/>'
                   '<xf numFmtId="165" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'
                   '<xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1" applyAlignment="1"><alignment horizontal="left"/></xf>'
                   '<xf numFmtId="0" fontId="2" fillId="0" borderId="0" xfId="0" applyFont="1"/>'
                   '<xf numFmtId="165" fontId="3" fillId="0" borderId="0" xfId="0" applyNumberFormat="1" applyFont="1"/>'
                   '<xf numFmtId="0" fontId="3" fillId="0" borderId="0" xfId="0" applyFont="1"/>'
                   '<xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1" applyAlignment="1"><alignment horizontal="right"/></xf>'
                   '</cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>')
        for i, s in enumerate(sheets, 1):
            rows = []
            for r, row in enumerate(s["rows"], 1):
                cells = "".join(_cell(f"{_col_name(c)}{r}", v, k) for c, (v, k) in enumerate(row, 1))
                rows.append(f'<row r="{r}">{cells}</row>')
            freeze = int(s.get("freeze") or 0)
            pane = (f'<pane ySplit="{freeze}" topLeftCell="A{freeze + 1}" activePane="bottomLeft" state="frozen"/>' if freeze else "")
            cols = "".join(f'<col min="{c}" max="{c}" width="{w}" customWidth="1"/>' for c, w in enumerate(s["widths"], 1))
            flt = (f'<autoFilter ref="A{s["filter"]}:{_col_name(len(s["widths"]))}{max(len(rows), s["filter"])}"/>' if s.get("filter") else "")
            z.writestr(f"xl/worksheets/sheet{i}.xml",
                       '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                       '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                       f'{"<sheetPr><pageSetUpPr fitToPage=" + chr(34) + "1" + chr(34) + "/></sheetPr>" if s.get("one_wide") else ""}'
                       f'<sheetViews><sheetView workbookViewId="0"{" tabSelected=" + chr(34) + "1" + chr(34) if i == 1 else ""}>{pane}</sheetView></sheetViews>'
                       f'<cols>{cols}</cols><sheetData>{"".join(rows)}</sheetData>{flt}'
                       + ('<pageSetup paperSize="9" orientation="portrait" fitToWidth="1" fitToHeight="0"/>' if s.get("one_wide") else "") + "</worksheet>")
    return out.getvalue()


def transactions_workbook(transactions, title, person=""):
    """The user's entries as an Excel file: every entry, then the totals by month and by category."""
    entries = []
    for t in transactions or []:
        try:
            d = datetime.date.fromisoformat(t["date"])
            amount, charge = float(t.get("amount") or 0), float(t.get("charge") or 0)
        except (KeyError, TypeError, ValueError):
            continue
        entries.append((d, t.get("time") or "", t, amount, charge))
    entries.sort(key=lambda e: (e[0], e[1]))
    head = [("Date", "head"), ("Time", "head"), ("Type", "head"), ("Category", "head"), ("Description", "head"),
            ("Money in", "head_r"), ("Money out", "head_r"), ("Bank charge", "head_r")]
    rows = [head]
    months, cats = {}, {}
    for d, hm, t, amount, charge in entries:
        is_in = t.get("type") == "income"
        note = re.sub(r"^\s*Auto:\s*", "", t.get("note") or "")
        cat = t.get("category") or "Other"
        rows.append([(d, "date"), (hm, "text"), ("Income" if is_in else "Expense", "text"), (cat, "text"), (note, "text"),
                     (amount if is_in else None, "money"), (None if is_in else amount, "money"), (charge or None, "money")])
        m = months.setdefault((d.year, d.month), [0.0, 0.0, 0.0])
        m[0 if is_in else 1] += amount
        m[2] += charge
        c = cats.setdefault(cat, [0.0, 0.0])
        c[0 if is_in else 1] += amount
    total_in = sum(m[0] for m in months.values())
    total_out = sum(m[1] for m in months.values())
    total_fee = sum(m[2] for m in months.values())
    summary = [[(title, "title")], [(f"{APP_NAME}{' for ' + person if person else ''}. Amounts in {countries.money_name()}.", "text")], [],
               [("Month", "head"), ("Money in", "head_r"), ("Money out", "head_r"), ("Bank charges", "head_r"), ("Left", "head_r")]]
    for (y, mo), (a, b, c) in sorted(months.items()):
        summary.append([(f"{MONTH_NAMES[mo - 1]} {y}", "text"), (a, "money"), (b, "money"), (c, "money"), (a - b - c, "money")])
    summary.append([("Total", "bold"), (total_in, "money_bold"), (total_out, "money_bold"), (total_fee, "money_bold"),
                    (total_in - total_out - total_fee, "money_bold")])
    summary += [[], [("Category", "head"), ("Money in", "head_r"), ("Money out", "head_r")]]
    for cat, (a, b) in sorted(cats.items(), key=lambda kv: kv[1][1] + kv[1][0], reverse=True):
        summary.append([(cat, "text"), (a or None, "money"), (b or None, "money")])
    return build_xlsx([
        {"name": "Summary", "widths": [24, 16, 16, 16, 16], "rows": summary, "freeze": 0},
        {"name": "Entries", "widths": [13, 8, 10, 18, 42, 15, 15, 13], "rows": rows, "freeze": 1, "filter": 1},
    ])
