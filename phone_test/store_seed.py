"""Tidy, invented records for the pictures on Google Play. No real people, banks or shops."""
import datetime, json, random


def add_months(d, n):
    y, m = divmod(d.year * 12 + d.month - 1 + n, 12)
    return datetime.date(y, m + 1, min(d.day, [31, 29 if y % 4 == 0 else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m]))


WORLDS = ("first", "run7", "quiet", "kept", "kept3", "budget", "goal", "ajo", "todos", "backup", "weekend", "newyear", "trust")


def store(now, night=True, motion="off", country="NG", scale=1.0, name="Amaka"):
    """scale: the same life in another money (a salary of 485,000 naira is not one of 485,000 dollars)."""
    rnd = random.Random(11)

    def fit(amount, step=None):  # a round amount in that money
        step = step or (100 if scale >= 0.2 else 1)
        return max(step, round(amount * scale / step) * step) if scale != 1.0 else amount
    today = now.date()
    tx = []

    def t(kind, cat, amount, note, d, hm, charge=0.0):
        tx.append({"type": kind, "category": cat, "amount": float(fit(amount)), "charge": float(charge), "note": note, "date": d.isoformat(), "time": hm})
    first = today.replace(day=1)
    # the last seven months: what came in, and what was spent on what
    months = [(485000, 65000, {"Food": 96500, "Transport": 48200, "Housing": 60000, "Utilities": 27400, "Airtime/Data": 14500, "Health": 11200, "Entertainment": 18900}),
              (485000, 41000, {"Food": 104300, "Transport": 52700, "Housing": 60000, "Utilities": 22100, "Airtime/Data": 13800, "Health": 34500, "Entertainment": 12400}),
              (485000, 72000, {"Food": 91200, "Transport": 45100, "Housing": 60000, "Utilities": 30900, "Airtime/Data": 12900, "Health": 6400, "Entertainment": 21500}),
              (460000, 38000, {"Food": 118400, "Transport": 57600, "Housing": 60000, "Utilities": 24600, "Airtime/Data": 15200, "Health": 52300, "Entertainment": 9800}),
              (460000, 54000, {"Food": 88700, "Transport": 43900, "Housing": 60000, "Utilities": 21300, "Airtime/Data": 11700, "Health": 8900, "Entertainment": 16300}),
              (460000, 29000, {"Food": 99800, "Transport": 49400, "Housing": 60000, "Utilities": 25800, "Airtime/Data": 12300, "Health": 14700, "Entertainment": 24800}),
              (460000, 47000, {"Food": 93600, "Transport": 46700, "Housing": 60000, "Utilities": 23500, "Airtime/Data": 13100, "Health": 5600, "Entertainment": 13900})]
    words = {"Food": ["Market", "Lunch at work", "Bread and eggs", "Rice, half bag", "Fruits"], "Transport": ["Fuel", "Bus fare", "Ride to work"], "Housing": ["Rent share"],
             "Utilities": ["Light, prepaid", "Water", "Gas refill"], "Airtime/Data": ["Monthly data", "Airtime"], "Health": ["Pharmacy"], "Entertainment": ["Cinema", "Birthday gift"]}
    parts = {"Food": 6, "Transport": 5, "Utilities": 2, "Airtime/Data": 2, "Entertainment": 2}
    for back, (salary, side, spent) in enumerate(months):
        start = add_months(first, -back)
        last = today.day if back == 0 else 27
        t("income", "Salary", salary, "Salary", start, "08:12")
        t("income", "Business", side, "Tailoring, 3 dresses", start.replace(day=min(12, last)), "16:40")
        for cat, amount in spent.items():
            n = parts.get(cat, 1); left = amount
            for k in range(n):
                a = left if k == n - 1 else round(left / (n - k) * rnd.uniform(0.7, 1.3) / 100) * 100
                left -= a
                d = start.replace(day=max(1, min(last, 2 if cat == "Housing" else round((k + 0.6) * last / n))))
                t("expense", cat, a, words[cat][k % len(words[cat])], d, f"{rnd.randint(7, 20):02d}:{rnd.randint(0, 59):02d}")
    tx.sort(key=lambda r: (r["date"], r["time"]), reverse=True)

    month = f"{today:%Y-%m}"
    day = lambda n: (today + datetime.timedelta(days=n)).isoformat()
    todo = lambda i, text, amount, done=False, due="": {"id": f"d{i}", "text": text, "amount": fit(amount), "done": done, "month": month, "created": f"{month}-01", "due": due, "notified": False}
    todos = [todo(1, "House rent", 60000, True), todo(2, "Send money to mum", 30000, due=day(1) + "T09:00"), todo(3, "School shoes", 18500), todo(4, "Service the generator", 12000)]

    # an Ajo of eight, in its fourth round
    names = ["Amaka", "Tunde", "Halima", "Emeka", "Ese", "Bola", "Zainab", "Femi"]
    due = [add_months(today + datetime.timedelta(days=3), k - 3) for k in range(8)]
    each = fit(50000)
    ajo = {"id": "1790000000021", "name": "Family Ajo", "members": sorted(names), "contribution_amount": each, "order": names, "every": "month", "due_day": due[3].day,
           "round_dates": [d.isoformat() for d in due], "round_months": [f"{d:%Y-%m}" for d in due], "current_round": 4,
           "payments": {"4": {"Amaka": True, "Tunde": True, "Halima": True, "Emeka": False, "Ese": True, "Bola": False, "Zainab": True, "Femi": True}},
           "history": [{"round": k + 1, "collector": names[k], "amount": each * 8, "date": due[k].isoformat()} for k in range(3)],
           "rules": "", "is_admin": True, "updated_at": f"{today}T07:05:41"}
    draw = {"id": "1790000000022", "name": "Friends Ajo", "members": sorted(["Ada", "Chidi", "Dayo", "Ifeoma", "Kemi", "Musa", "Sade", "Uche"]), "contribution_amount": float(fit(20000)), "order": [],
            "current_round": 1, "payments": {}, "history": [], "rules": "", "is_admin": True, "updated_at": f"{today}T07:05:41", "every": "month", "pending_due_date": day(5)}
    debt = lambda i, kind, who, amount, due_, note="", paid=0: {"id": f"x{i}", "kind": kind, "person": who, "amount": fit(amount), "note": note, "due": due_, "created": day(-20),
                                                               "payments": [{"amount": fit(paid), "date": day(-4)}] if paid else []}
    debts = [debt(1, "owed_to_me", "Kunle", 45000, day(4), "Phone repair", 15000), debt(2, "owed_to_me", "Ngozi", 20000, day(11), "Transport"), debt(5, "owed_to_me", "Aunty Joy", 35000, day(24), "Ankara, 6 yards"),
             debt(3, "owed_to_me", "Sani", 12500, day(-9), "", 12500), debt(4, "i_owe", "Mama Efe", 18000, day(6), "Provisions"), debt(6, "i_owe", "Uncle Ben", 60000, day(37), "School fees", 20000),
             debt(7, "i_owe", "Tailor", 9500, day(9), "Lining and zips")]
    # every day of the last 23 is written down: some had an entry, on the others nothing was spent
    have = {r["date"] for r in tx}
    quiet = [day(-n) for n in range(1, 23) if day(-n) not in have]
    ticked = [day(-n) for n in range(12, 0, -1)]
    challenges = [{"id": "c1", "kind": "drops", "amount": fit(1000), "length": 30, "name": "A little every day", "start": day(-12), "ticks": ticked, "ended": "", "won": False},
                  {"id": "c2", "kind": "weeks", "amount": fit(500), "length": 52, "name": "52 weeks", "start": day(-70), "ticks": [0, 1, 2, 4, 7, 9, 12, 18, 25, 30], "ended": "", "won": False}]
    return {"terms_accepted": True, "country": country, "quiet_days": json.dumps(quiet), "challenges": json.dumps(challenges), "evening_question": json.dumps({"on": True, "hour": 20, "minute": 0}),
            "worlds_found": json.dumps({k: day(-3 * n - 2) for n, k in enumerate(WORLDS)}), "week_seen": day(7), "user_name": name, "tutorial_seen": "1", "whats_new_seen": "2.1", "reminders_shown_on": str(today), "motion_effects": motion, "vibrate_on_tap": "off",
            "theme_override": "dark" if night else "light", "money_transactions_1": json.dumps(tx), "money_transactions_2": "[]",
            "category_budgets_1": json.dumps({"Food": fit(130000), "Transport": fit(70000), "Entertainment": fit(30000)}), f"year_card_hidden_{today.year}": "1", f"year_card_hidden_{today.year - 1}": "1",
            "profile_names": json.dumps({"1": "Personal", "2": "Shop", "3": "Family"}), "active_profile": "1",
            "ajo_groups": json.dumps([ajo, draw]), "active_ajo_group_id": ajo["id"], "month_todos": json.dumps(todos), "debts": json.dumps(debts),
            "savings_goals": json.dumps([{"id": "g1", "name": "New sewing machine", "target": fit(350000), "saved": fit(238000), "deadline": day(95), "created": day(-100)}]),
            "sm_basic": "210000", "sm_housing": "95000", "sm_transport": "60000", "sm_other": "35000", "sm_rent": "600000"}


if __name__ == "__main__":  # for the browser: one key=value a line
    import sys
    v = store(datetime.datetime.now(), "light" not in sys.argv)
    v.update(a.split("=", 1) for a in sys.argv[1:] if "=" in a)
    for k, x in v.items():
        if not isinstance(x, bool):
            print(f"{k}={x}")
