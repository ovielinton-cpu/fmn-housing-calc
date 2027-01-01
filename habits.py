"""What keeps you coming back: days in a row, the evening question, your week, savings challenges, and the worlds you
discover in your own galaxy. Nothing in here knows about the screen (my_galaxy.py and main.py show it), and nothing
leaves the phone."""
import calendar
import datetime
import math

import countries

DAY = datetime.timedelta(days=1)
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def _date(text):
    try:
        return datetime.date.fromisoformat(str(text or "")[:10])
    except ValueError:
        return None


def _number(value):
    try:
        value = float(value or 0)
    except (TypeError, ValueError):
        return 0.0
    return value if math.isfinite(value) else 0.0


def _money(value):
    return countries.write(value, 0) if abs(value - round(value)) < 0.005 else countries.write(value)


# ---------------------------------------------------------------------------
# DAYS IN A ROW
# ---------------------------------------------------------------------------
def recorded_days(books, quiet=()):
    """The days ('2026-12-26') with something written down in any of the books, or marked "nothing today".
    What the app adds by itself every month doesn't count: that day you may not have looked at your money at all."""
    days = {d for d in quiet if _date(d)}
    for book in books:
        for t in book or []:
            if isinstance(t, dict) and not t.get("repeat"):
                d = t.get("date")
                if isinstance(d, str) and len(d) == 10:
                    days.add(d)
    return days


def in_a_row(days, today):
    """{"now": days in a row up to today, "today": is today written down, "best": the longest row ever}.
    A day that is not over doesn't break the row, and yesterday can still be filled in."""
    done, d, now = today.isoformat() in days, today, 0
    if not done:
        d -= DAY
    while d.isoformat() in days:
        now, d = now + 1, d - DAY
    best = row = 0
    before, last = None, today.toordinal()
    for n in sorted(d.toordinal() for d in map(_date, days) if d):
        if n > last:
            break
        row = row + 1 if before is not None and n == before + 1 else 1
        best, before = max(best, row), n
    return {"now": now, "today": done, "best": max(best, now)}


def weeks_back(days, today, count=5):
    """The calendar in the window about the row: [[(date, "done" | "missed" | "today" | "later" | "before")]], Monday first.
    "before": earlier than the first day that was ever written down."""
    first = min((d for d in map(_date, days) if d), default=today)
    monday = today - today.weekday() * DAY - (count - 1) * 7 * DAY
    out = []
    for w in range(count):
        week = []
        for k in range(7):
            d = monday + (w * 7 + k) * DAY
            week.append((d, "done" if d.isoformat() in days and d <= today else "later" if d > today else "today" if d == today
                         else "before" if d < first else "missed"))
        out.append(week)
    return out


# ---------------------------------------------------------------------------
# THE EVENING QUESTION: one notification a day, never two
# ---------------------------------------------------------------------------
ASK_AHEAD = 5  # evenings. Whoever doesn't open the app for so long is left in peace.
PATIENCE = datetime.timedelta(minutes=70)  # so late can a phone be. Until then its question is left alone.
_ASK = (("What did you spend today?", "Transport, food, airtime? It takes ten seconds."),
        ("How was your money today?", "Write down what went out, while you still know it."),
        ("One minute for your money", "What did you spend today?"),
        ("Before you sleep", "Write down today's spending, and tomorrow starts clean."),
        ("Did money leave your pocket today?", "Tell the app, so it can tell you what is safe to spend."))


def from_a_bank(entry):
    """Was it written down by a bank alert? (It keeps its mark when you give it another name.)"""
    return bool(entry.get("alert")) or str(entry.get("note") or "").startswith("Auto:")


def said_yourself(books, quiet=()):
    """The days you have said something about yourself. A bank alert knows nothing of what you paid in cash, and what the
    app adds every month doesn't count either: see recorded_days()."""
    return recorded_days([[t for t in book or [] if isinstance(t, dict) and not from_a_bank(t)] for book in books], quiet)


def bank_alerts_on(books, day):
    """How many bank alerts wrote something down on this day."""
    return sum(1 for book in books for t in book or [] if isinstance(t, dict) and t.get("date") == day and from_a_bank(t))


def evening_questions(row, now, hour=20, minute=0, extra="", said=None, alerts=0, after=None):
    """[{"key", "when", "title", "body", "page", "day", "nothing", "until"}] for the coming evenings. Today is left out when
    you have written something down yourself, except on Sunday: then the week is ready to look at. row: see in_a_row().
    extra: a word about a savings challenge, for today only. said: have you said something about today yourself? alerts: how
    many bank alerts are there today. after: from which moment on (the phone can still be late with the last one)."""
    said, after, out = row["today"] if said is None else said, after or now, []
    for k in range(-1, ASK_AHEAD):
        d = now.date() + k * DAY
        when = datetime.datetime.combine(d, datetime.time(hour, minute))
        if when <= after:
            continue
        done, cash, sunday = k == 0 and said, k == 0 and alerts > 0 and not said, d.weekday() == 6
        if done and not sunday and not extra:
            continue
        title, body, page = *_ASK[d.toordinal() % len(_ASK)], "Add"
        if sunday:
            title, page = "Your week in one picture is ready", "My Week"
            body = "See how it compares with the week before." if done else f"First: {'did you pay something in cash today' if cash else 'what did you spend today'}? Then see how it compares with the week before."
        elif done:
            title, body, page = "One more thing for today", "", "Challenges"
        elif cash:
            title = "Did you pay cash today?"
            body = f"Your {'bank alert is' if alerts == 1 else f'{alerts} bank alerts are'} in already. Only cash is missing."  # (a folded notification shows about 40 letters)
        elif k == 0 and row["now"] >= 2:
            title, body = f"{row['now']} days in a row", f"What did you spend today? Write it down and make it {row['now'] + 1}."
        if extra and k == 0:
            body = (body + " " + extra).strip()
        out.append({"key": f"evening:{d.isoformat()}", "when": when, "title": title, "body": body, "page": page, "day": "" if done else d.isoformat(),
                    "nothing": "No cash today" if cash else "Nothing today", "until": when + datetime.timedelta(hours=4)})
    return out


def last_evening(now, hour, minute, handed, came, waiting, written, since=""):
    """What became of the last question: (when it was due or came, what), or None when there was none.
    "asked"; "blocked": the phone doesn't show this app's notifications; "late": it can still come; "stopped": the phone
    never showed it; "had": the phone was to show it, more isn't known; "quiet": something was written down already.
    handed: {day: when the phone was to show it}. came: {day: (when it came, was it let through)}. waiting: the days whose
    question the phone still has. written: the days that were written down. since: from when on "came" is known."""
    due = datetime.datetime.combine(now.date(), datetime.time(hour, minute))
    if due > now:
        due -= DAY
    day = due.date().isoformat()
    if day in came:
        return came[day][0], "asked" if came[day][1] else "blocked"
    if day in handed and handed[day] <= now:
        if day in waiting and now - handed[day] < PATIENCE:
            return handed[day], "late"
        return handed[day], "stopped" if since and handed[day].isoformat() >= since else "had"
    return (due, "quiet") if day in written else None


# ---------------------------------------------------------------------------
# YOUR WEEK
# ---------------------------------------------------------------------------
def monday_of(day):
    return day - day.weekday() * DAY


def week_shown_first(today):
    """At the weekend this week, from Monday to Friday the one that is over."""
    return monday_of(today) if today.weekday() >= 5 else monday_of(today) - 7 * DAY


def week_sums(transactions, monday):
    """What went out and came in from Monday to Sunday."""
    names = {(monday + k * DAY).isoformat(): k for k in range(7)}
    days, came, cats, count = [0.0] * 7, 0.0, {}, 0
    for t in transactions or []:
        k = names.get(t.get("date")) if isinstance(t, dict) else None
        if k is None:
            continue
        count += 1
        amount, charge = _number(t.get("amount")), _number(t.get("charge"))
        days[k] += charge
        if t.get("type") == "income":
            came += amount
        else:
            days[k] += amount
            cat = t.get("category") or "Other"
            cats[cat] = cats.get(cat, 0.0) + amount
    return {"spent": sum(days), "came": came, "days": days, "cats": cats, "count": count}


def week_story(transactions, monday, today, days=()):
    """Everything for the picture of one week. days: see recorded_days()."""
    this, before = week_sums(transactions, monday), week_sums(transactions, monday - 7 * DAY)
    over = min(7, (today - monday).days + 1)  # how much of the week is there already
    written = [(monday + k * DAY).isoformat() in days for k in range(7)]
    change = None
    if before["count"] and before["spent"] > 0 and (over >= 6 or this["spent"] > before["spent"]):
        change = (this["spent"] - before["spent"]) / before["spent"] * 100
    top = max(this["cats"].items(), key=lambda c: c[1], default=None)
    seen = [k for k in range(max(over, 0)) if written[k]]  # a day that nobody wrote down is not a quiet day
    quietest = min(seen, key=lambda k: this["days"][k]) if len(seen) >= 3 else None
    out = {"monday": monday, "sunday": monday + 6 * DAY, "over": over, "this": this, "before": before, "change": change, "written": written,
           "top": (top[0], top[1] / sum(this["cats"].values()) * 100) if top and top[1] > 0 else None,
           "quietest": None if quietest is None else (WEEKDAYS[quietest], this["days"][quietest])}
    out["head"], out["sub"], out["good"] = _week_words(out)
    return out


def _week_words(w):
    """The large line on the picture, the small one under it, and whether it is something to be proud of."""
    n, change = sum(w["written"]), w["change"]
    if not w["this"]["count"] and not n:
        return "A quiet week", "nothing was written down", False
    if change is not None and change <= -3:
        return f"{abs(change):.0f}% less", "spent than the week before", True
    if change is not None and change < 3:
        return "Steady", "I spent the same as the week before", True
    if n == 7:
        return "7 of 7 days", "written down, not one missed", True
    if change is not None and change <= 300:
        return f"{change:.0f}% more", "spent than the week before", False
    return f"{n} of {max(1, min(7, w['over']))} days", "written down this week", n >= 5


def week_name(monday):
    """'21 to 27 December', '28 December to 3 January'."""
    s = monday + 6 * DAY
    first = f"{monday.day} {calendar.month_name[monday.month]}" if monday.month != s.month else str(monday.day)
    return f"{first} to {s.day} {calendar.month_name[s.month]}"


# ---------------------------------------------------------------------------
# SAVINGS CHALLENGES
# ---------------------------------------------------------------------------
MAX_CHALLENGES = 4
KINDS = {
    "drops": ("A little every day", "Put the same small amount aside, day after day."),
    "weeks": ("52 weeks", "Every week you cross off one amount. The small ones and the big ones, in the order you like."),
    "days": ("A month on a daily amount", "Stay under your amount each day. The app looks at Money and counts the good days."),
    "weekend": ("A weekend without spending", "Saturday and Sunday, nothing leaves your pocket."),
}
GOOD_ENOUGH = 0.8  # of the days, for "a month on a daily amount"


def new_challenge(kind, today, amount=0, length=30, name=""):
    start = today
    if kind == "weekend":  # this weekend, or the next when this one has begun
        start = today + (5 - today.weekday()) % 7 * DAY
        length = 2
    elif kind == "weeks":
        length = 52
    return {"id": f"{kind}{int(datetime.datetime.now().timestamp() * 1000)}", "kind": kind, "amount": round(_number(amount), 2), "length": int(length),
            "start": start.isoformat(), "name": name or KINDS[kind][0], "ticks": [], "ended": "", "won": False}


def sound_challenge(c):
    """Is this a challenge the app can show? (After a restore, or an older version.)"""
    try:
        return c["kind"] in KINDS and bool(_date(c["start"])) and 1 <= int(c["length"]) <= 400 and isinstance(c["ticks"], list) and bool(c["id"])
    except (KeyError, TypeError, ValueError):
        return False


def week_amount(c, k):
    """52 weeks: the k-th amount (0 is the smallest)."""
    return round(c["amount"] * (k + 1), 2)


def challenge_state(c, transactions, days, quiet, today):
    """How it stands. {"cells": one word for each part, "done", "of", "saved", "target", "now": what to do today,
    "tap": can something be ticked today, "over", "won"}. days, quiet: see recorded_days()."""
    kind, n, start = c["kind"], int(c["length"]), _date(c["start"])
    ticks = [t for t in c["ticks"] if isinstance(t, (str, int)) and not isinstance(t, bool)]
    out = {"cells": [], "done": 0, "of": n, "saved": 0.0, "target": 0.0, "now": "", "tap": False, "over": False, "won": False}
    if kind == "drops":
        done = min(len(ticks), n)
        out.update(done=done, saved=c["amount"] * done, target=c["amount"] * n, cells=["good"] * done + ["open"] * (n - done))
        out["over"] = out["won"] = done >= n
        behind = min(n, (today - start).days + 1) - done
        out["tap"] = behind > 0 and not out["over"]
        if out["over"]:
            out["now"] = f"All {n} days, {_money(out['target'])} put aside"
        elif behind > 1:
            out["now"] = f"{behind} days to tick"
        else:
            out["now"] = f"Day {done + 1} of {n}: put {_money(c['amount'])} aside" if behind == 1 else f"Done for today, {n - done} to go"
    elif kind == "weeks":
        crossed = {t for t in ticks if isinstance(t, int) and 0 <= t < n}
        out.update(done=len(crossed), saved=sum(week_amount(c, k) for k in crossed), target=sum(week_amount(c, k) for k in range(n)),
                   cells=["good" if k in crossed else "open" for k in range(n)])
        out["over"] = out["won"] = len(crossed) >= n
        week = min(n, (today - start).days // 7 + 1)
        out["tap"] = len(crossed) < week and not out["over"]
        out["now"] = f"All 52 amounts, {_money(out['target'])} put aside" if out["over"] else \
            f"Week {week}: cross off an amount" if out["tap"] else f"Done for this week, {n - len(crossed)} to go"
    else:
        spent = {}
        for t in transactions or []:
            if isinstance(t, dict) and isinstance(t.get("date"), str) and t["date"] >= c["start"]:
                out_of = (0 if t.get("type") == "income" else _number(t.get("amount"))) + _number(t.get("charge"))
                spent[t["date"]] = spent.get(t["date"], 0.0) + out_of
        for k in range(n):
            d = start + k * DAY
            s, gone = d.isoformat(), spent.get(d.isoformat(), 0.0)
            if kind == "weekend":
                word = "bad" if gone > 0 else "good" if s in quiet else "open" if d >= today else "ask"
            else:
                word = "bad" if gone > c["amount"] + 0.005 else "later" if d > today else "open" if d == today else "good" if s in days else "ask"
            out["cells"].append(word)
        good, last = out["cells"].count("good"), start + (n - 1) * DAY
        out["done"] = good
        if kind == "weekend":
            out["over"], out["won"] = "bad" in out["cells"] or good == n, good == n
            words = {k: f"{WEEKDAYS[(start + k * DAY).weekday()]}" for k in range(n)}
            ask = [k for k in range(n) if out["cells"][k] in ("ask", "open") and start + k * DAY <= today]
            out["tap"] = bool(ask) and not out["over"]
            if out["won"]:
                out["now"] = "Nothing spent, the whole weekend"
            elif out["over"]:
                out["now"] = "Not this time. The next weekend is a new one"
            elif today < start:
                left = (start - today).days
                out["now"] = "Starts tomorrow" if left == 1 else f"Starts on Saturday, in {left} days"
            elif ask:
                out["now"] = f"Did you spend nothing on {words[ask[0]]}?"
            else:
                out["now"] = "So far nothing spent. Keep going"
        else:
            out["over"] = today > last
            out["won"] = out["over"] and good >= math.ceil(n * GOOD_ENOUGH)
            here = spent.get(today.isoformat(), 0.0)
            missing = [start + k * DAY for k in range(n) if out["cells"][k] == "ask"]
            if out["over"]:
                out["now"] = f"{good} of {n} days under {_money(c['amount'])}"
            elif today < start:
                out["now"] = f"Starts on {start.day} {calendar.month_name[start.month]}"
            elif here > c["amount"] + 0.005:
                out["now"] = f"Today went over by {_money(here - c['amount'])}. Tomorrow is a new day"
            else:
                out["now"] = f"{_money(c['amount'] - here)} left for today" + (f". {len(missing)} day{'s' if len(missing) > 1 else ''} not written down" if missing else "")
    return out


def tick(c, today, k=None):
    """Drops: one more. 52 weeks: cross off (or take back) amount k."""
    if c["kind"] == "drops" and len(c["ticks"]) < c["length"]:
        c["ticks"].append(today.isoformat())
    elif c["kind"] == "weeks" and k is not None:
        if k in c["ticks"]:
            c["ticks"].remove(k)
        else:
            c["ticks"].append(k)


def challenge_word(challenges, states, show_amounts=True):
    """For the evening question: what is still to do today."""
    for c in challenges:
        s = states.get(c["id"])
        if not s or s["over"] or not s["tap"]:
            continue
        if c["kind"] == "drops":
            return f"And put {_money(c['amount']) if show_amounts else 'your amount'} aside: day {s['done'] + 1} of {s['of']}."
    return ""


# ---------------------------------------------------------------------------
# YOUR OWN GALAXY: every success is a world you discover
# ---------------------------------------------------------------------------
# key: (its name, what you did, how to get there)
WORLDS = {
    "first": ("First Light", "You wrote down your first entry", "Write down your first entry"),
    "run7": ("Seven Moons", "7 days in a row", "Write something down 7 days in a row"),
    "run30": ("Everbright", "30 days in a row", "30 days in a row"),
    "run100": ("The Hundred Rings", "100 days in a row", "100 days in a row"),
    "run365": ("Around the Sun", "A whole year, day after day", "365 days in a row"),
    "quiet": ("Still Moon", "A day without spending anything", "Mark a day with \"Nothing today\""),
    "kept": ("Green Haven", "A whole month with money left over", "End a month with money left over"),
    "kept3": ("Evergreen", "Three months in a row with money left over", "Three months in a row with money left over"),
    "budget": ("Even Keel", "A whole month within every budget", "Stay within all your budgets for a whole month"),
    "goal": ("Goldreach", "Your first savings goal is full", "Fill a savings goal"),
    "goal3": ("Treasure Belt", "Three savings goals are full", "Fill three savings goals"),
    "free": ("Free World", "You paid back everything you owed", "Pay back everything you owe"),
    "trust": ("Trust", "Somebody paid you back in full", "Get back everything somebody owes you"),
    "ajo": ("Circle of Friends", "A savings group went all the way round", "Finish all rounds of a savings group"),
    "todos": ("All Done", "Everything on the list of a month is ticked", "Tick everything on the list of a month, three or more"),
    "backup": ("Safe Harbour", "You made a backup of your records", "Make a backup of your records"),
    "drops": ("Ocean of Drops", "Challenge won: a little every day", "Win the challenge \"A little every day\""),
    "days": ("Long January", "Challenge won: a month on a daily amount", "Win the challenge \"A month on a daily amount\""),
    "weekend": ("Quiet Twins", "Challenge won: a weekend without spending", "Win the challenge \"A weekend without spending\""),
    "weeks": ("The Long Orbit", "Challenge won: 52 weeks", "Win the challenge \"52 weeks\""),
    "newyear": ("New Year Comet", "You wrote something down on 1 January", "Write something down on 1 January"),
    "many": ("A Thousand Stars", "1,000 entries written down", "Write down 1,000 entries"),
}


def _month_ends(books_active, today, back=14):
    """[(year, month, came in, went out, entries, by category)] for the months that are over, the newest first."""
    keys, y, m = [], today.year, today.month
    for _ in range(back):
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
        keys.append(f"{y:04d}-{m:02d}")
    sums = {k: [0.0, 0.0, 0, {}] for k in keys}
    for t in books_active or []:
        s = sums.get(str(t.get("date"))[:7]) if isinstance(t, dict) else None
        if s is None:
            continue
        amount = _number(t.get("amount"))
        s[2] += 1
        s[1] += _number(t.get("charge"))
        if t.get("type") == "income":
            s[0] += amount
        else:
            s[1] += amount
            cat = t.get("category") or "Other"
            s[3][cat] = s[3].get(cat, 0.0) + amount
    return [(k, *sums[k]) for k in keys]


ENOUGH = 10  # entries: a month with fewer says nothing about how it went


def progress(today, books, active, quiet, row, budgets, goals, debts, groups, todos, backed_up, challenges, ajo_done):
    """{world: (so far, needed)}. active: the entries of the open profile. ajo_done(group) -> has it gone all the way round?"""
    count = sum(1 for book in books for t in book or [] if isinstance(t, dict) and not t.get("repeat"))
    best = max(row["best"], row["now"])
    ends = _month_ends(active, today)
    kept = [e[3] >= ENOUGH and e[1] > 0 and e[1] - e[2] > 0 for e in ends]
    in_row = longest = 0
    for good in kept:
        in_row = in_row + 1 if good else 0
        longest = max(longest, in_row)
    limits = {c: _number(v) for c, v in (budgets or {}).items() if _number(v) > 0}
    last = ends[0]
    within = bool(limits) and last[3] >= ENOUGH and all(last[4].get(c, 0.0) <= v for c, v in limits.items())
    full = sum(1 for g in goals or [] if isinstance(g, dict) and _number(g.get("target")) > 0 and _number(g.get("saved")) >= _number(g.get("target")))

    def settled(kind):
        mine = [d for d in debts or [] if isinstance(d, dict) and d.get("kind") == kind and _number(d.get("amount")) > 0]
        paid = [d for d in mine if sum(_number(p.get("amount")) for p in d.get("payments") or [] if isinstance(p, dict)) >= _number(d["amount"]) - 0.005]
        return len(paid), len(mine)
    back, theirs = settled("owed_to_me")
    gone, own = settled("i_owe")
    lists = {}
    for t in todos or []:
        if isinstance(t, dict) and t.get("month"):
            lists.setdefault(t["month"], []).append(bool(t.get("done")))
    ticked = max((sum(v) for v in lists.values() if len(v) >= 3 and all(v)), default=0)
    now_list = lists.get(f"{today:%Y-%m}", [])
    won = {c["kind"] for c in challenges or [] if isinstance(c, dict) and c.get("won")}
    spent_on = {t.get("date") for book in books for t in book or [] if isinstance(t, dict) and t.get("type") != "income"}
    new_year = any(isinstance(t, dict) and str(t.get("date"))[4:] == "-01-01" and not t.get("repeat") and str(t.get("date")) <= today.isoformat() for book in books for t in book or [])
    return {
        "first": (min(count, 1), 1), "run7": (min(best, 7), 7), "run30": (min(best, 30), 30), "run100": (min(best, 100), 100), "run365": (min(best, 365), 365),
        "quiet": (int(any(d not in spent_on for d in quiet)), 1),
        "kept": (int(any(kept)), 1), "kept3": (min(longest, 3), 3), "budget": (int(within), 1),
        "goal": (min(full, 1), 1), "goal3": (min(full, 3), 3),
        "free": (gone if own else 0, max(own, 1)), "trust": (min(back, 1), 1),
        "ajo": (int(any(ajo_done(g) for g in groups or [])), 1),
        "todos": (ticked, ticked) if ticked else (sum(now_list), max(3, len(now_list))),
        "backup": (int(bool(backed_up)), 1), "newyear": (int(new_year), 1), "many": (min(count, 1000), 1000),
        **{k: (int(k in won), 1) for k in ("drops", "days", "weekend", "weeks")},
    }


def discovered(found, so_far, today):
    """found: {world: day}, as it is saved. Adds what is new and returns those keys, in the order of WORLDS."""
    new = [k for k in WORLDS if k not in found and k in so_far and so_far[k][0] >= so_far[k][1]]
    for k in new:
        found[k] = today.isoformat()
    return new


def still_to_find(found, so_far):
    """The nearest ones first: [(world, so far, needed)]."""
    left = [(k, *so_far.get(k, (0, 1))) for k in WORLDS if k not in found]
    order = {k: n for n, k in enumerate(WORLDS)}
    return sorted(left, key=lambda w: (-(w[1] / w[2]), order[w[0]]))
