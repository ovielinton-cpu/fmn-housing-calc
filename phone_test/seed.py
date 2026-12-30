"""Invented records for the phone test, written the way the app saves them on a phone."""
import datetime, json, os, random, sys
from xml.sax.saxutils import escape


def data(now, extra=None, todo_minutes=None):
    random.seed(7)
    today = now.date()
    tx = []

    def t(kind, cat, amt, note, d, hm="", charge=0.0):
        r = {"type": kind, "category": cat, "amount": float(amt), "charge": float(charge), "note": note, "date": d.isoformat()}
        if hm:
            r["time"] = hm
        tx.append(r)
    items = [("Food", 3500, 18000, "Market"), ("Transport", 700, 4500, "Bus fare"), ("Airtime/Data", 500, 3500, "MTN data"), ("Food", 1200, 4000, "Lunch at work"),
             ("Utilities", 5000, 15000, "NEPA prepaid"), ("Health", 2500, 9000, "Pharmacy"), ("Entertainment", 2500, 7000, "Showmax"), ("Transport", 5000, 14000, "Fuel")]
    y, m = today.year, today.month
    for back in range(4):
        last = today.day if back == 0 else 28
        t("income", "Salary", 285000, "Auto: SALARY PAYMENT FMN", datetime.date(y, m, 1), "08:12")
        for _ in range(24):
            c, lo, hi, note = random.choice(items)
            t("expense", c, random.randint(lo // 100, hi // 100) * 100, note, datetime.date(y, m, random.randint(1, last)),
              f"{random.randint(7, 21):02d}:{random.randint(0, 59):02d}", random.choice([0, 0, 10, 25, 50]))
        t("expense", "Housing", 45000, "Rent share", datetime.date(y, m, min(3, last)), "10:05", 25)
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    tx.sort(key=lambda r: (r["date"], r.get("time", "")), reverse=True)
    month = f"{today:%Y-%m}"
    todos = [{"id": "d1", "text": "Pay rent", "amount": 45000, "done": True, "month": month, "created": f"{month}-01", "due": "", "notified": False},
             {"id": "d2", "text": "Send money to mum", "amount": 30000, "done": False, "month": month, "created": f"{month}-01",
              "due": f"{today + datetime.timedelta(days=1)}T09:00", "notified": False}]
    if todo_minutes is not None:
        due = (now + datetime.timedelta(minutes=todo_minutes)).replace(second=0, microsecond=0)
        todos.append({"id": "d3", "text": "DSTV subscription", "amount": 12500, "done": False, "month": month, "created": f"{month}-01",
                      "due": due.isoformat(timespec="minutes"), "notified": False})
    order = ["Chidi", "Ada", "Funmi", "Bola", "Efe", "Dayo"]
    groups = [{"id": "1790000000001", "name": "Office Ajo", "members": sorted(order), "contribution_amount": 50000, "order": order,
               "round_months": ["2026-10", "2026-11", "2026-12", "2027-01", "2027-02", "2027-03"], "due_day": 28, "current_round": 3,
               "payments": {"3": {"Chidi": True, "Ada": True, "Bola": False, "Efe": True, "Dayo": False}},
               "history": [{"round": 1, "collector": "Chidi", "amount": 300000, "date": "2026-10-28"}, {"round": 2, "collector": "Ada", "amount": 300000, "date": "2026-11-27"}],
               "rules": "Pay before the 28th.", "is_admin": True, "updated_at": "2026-12-20T10:00:00", "last_shared_at": "2026-12-01T10:00:00"}]
    out = {"terms_accepted": True, "country": "NG", "user_name": "Tester", "tutorial_seen": "1", "money_transactions_1": json.dumps(tx), "money_transactions_2": "[]",
           "category_budgets_1": json.dumps({"Food": 120000, "Transport": 60000, "Airtime/Data": 15000}),
           "quick_add_shortcuts_1": json.dumps([{"label": "Home Lunch", "type": "expense", "category": "Food", "amount": 1500, "note": ""}]),
           "profile_names": json.dumps({"1": "Personal", "2": "Shop", "3": "Profile 3"}), "active_profile": "1", "ajo_groups": json.dumps(groups),
           "active_ajo_group_id": "1790000000001", "month_todos": json.dumps(todos),
           "savings_goals": json.dumps([{"id": "g1", "name": "House Rent", "target": 500000, "saved": 320000, "deadline": "2027-03-31", "created": "2026-09-01"}])}
    # All worlds are known and the evening question is answered: nothing jumps on top of the page that is tested.
    sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    import habits
    out.update(worlds_found=json.dumps({k: "2026-12-01" for k in habits.WORLDS}), evening_question=json.dumps({"on": False}))
    out.update(extra or {})
    return out


def as_xml(values):
    rows = []
    for k, v in values.items():
        k = escape("flutter." + k, {'"': "&quot;"})
        rows.append(f'    <boolean name="{k}" value="{str(v).lower()}" />' if isinstance(v, bool)
                    else f'    <string name="{k}">{escape(str(v))}</string>')
    return "<?xml version='1.0' encoding='utf-8' standalone='yes' ?>\n<map>\n" + "\n".join(rows) + "\n</map>\n"
