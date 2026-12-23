"""
The money rules behind Naira Finance Hub: tax, bank fees, "safe to spend", the year review,
Ajo dates, debts and the Excel file. There is no screen code in here, so every rule can be
tested on its own.
"""
import calendar
import datetime
import io
import math
import re
import zipfile
from xml.sax.saxutils import escape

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


def safe_to_spend(net, planned, coming, today):
    """What is left this month after open to-dos and repeating bills, shared over the days left
    (today included). `per_day` is rounded down to the nearest ₦10."""
    last = calendar.monthrange(today.year, today.month)[1]
    days = last - today.day + 1
    free = net - planned - coming
    per_day = math.floor(max(free, 0.0) / days / 10.0) * 10.0
    return {"days": days, "free": free, "per_day": per_day, "planned": planned, "coming": coming,
            "until": datetime.date(today.year, today.month, last)}


# ---------------------------------------------------------------------------
# YEAR REVIEW
# ---------------------------------------------------------------------------
MONTH_NAMES = ("January", "February", "March", "April", "May", "June", "July", "August", "September",
               "October", "November", "December")


def year_review(transactions, year):
    """The figures for "My 2026": totals, months, categories and a few highlights."""
    income = [0.0] * 12
    spent = [0.0] * 12
    by_cat = {}
    charges = 0.0
    count = 0
    biggest = None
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
        if t.get("type") == "income":
            income[d.month - 1] += amount
            spent[d.month - 1] += charge
            continue
        spent[d.month - 1] += amount + charge
        cat = t.get("category") or "Other"
        by_cat[cat] = by_cat.get(cat, 0.0) + amount
        if biggest is None or amount > biggest["amount"]:
            biggest = {"amount": amount, "note": re.sub(r"^\s*Auto:\s*", "", t.get("note") or "") or cat,
                       "date": t["date"], "category": cat}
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
        "biggest": biggest,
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


def ajo_still_owing(group):
    """Members who had not paid when the admin moved on: [{round, member, collector, amount}]."""
    try:
        each = float(group.get("contribution_amount") or 0)
    except (TypeError, ValueError):
        each = 0.0
    out = []
    for h in group.get("history") or []:
        for name in (h.get("unpaid") or []):
            out.append({"round": h.get("round"), "member": name, "collector": h.get("collector", ""), "amount": each})
    return out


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
    """Open debts first, the nearest due date on top; settled ones last."""
    far = datetime.date.max
    return sorted(debts or [], key=lambda d: (debt_left(d) <= 0, debt_due(d) or far, str(d.get("created") or "")))


# ---------------------------------------------------------------------------
# REMINDERS THE PHONE RINGS BY ITSELF, ALSO WHILE THE APP IS CLOSED
# ---------------------------------------------------------------------------
def _some_names(people, show=2):
    """'Ada', 'Ada and Bola', 'Ada, Bola and Chidi', 'Ada, Bola and 3 more'."""
    people = [str(p) for p in people]
    if len(people) <= show + 1:
        return " and ".join([", ".join(people[:-1])] + people[-1:]) if len(people) > 1 else "".join(people)
    return f"{', '.join(people[:show])} and {len(people) - show} more"


def phone_reminders(todos, debts, groups, after, show_amounts=True, hour=9, limit=60):
    """Everything the phone should ring for after a moment, the soonest first:
    [{"key", "when", "title", "body", "page", "todo"}].

    To-dos ring at the time you chose. Debts ring the day before and on the day. An Ajo round rings
    three days before and on the day (the round now running, and the next one)."""
    out = []

    def money(value):
        return f"₦{value:,.0f}"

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
        name, admin = str(g.get("name") or "Ajo"), g.get("is_admin", True)
        for number in range(max(now_on, 1), min(now_on + 1, len(order)) + 1):
            due = ajo_due_date(g, number - 1)
            if due is None:
                continue
            collector = order[number - 1]
            paid = (g.get("payments") or {}).get(str(number)) or {}
            unpaid = [m for m in order if m != collector and not paid.get(m)]
            for days, word in ((3, "in 3 days"), (0, "today")):
                if not admin:
                    # A member's copy doesn't know who has paid by now.
                    body = f"Send your {money(each)}. " if show_amounts and each else "Time to send your money. "
                    body += f"{collector} collects this time."
                elif number > now_on:
                    body = f"{collector} collects. Time to remind everyone."
                elif unpaid:
                    body = f"Not paid yet: {_some_names(unpaid)}."
                elif days == 0:
                    pot = f"the {money(each * len(order))}" if show_amounts and each else "the money"
                    body = f"Everyone has paid. Give {collector} {pot} today."
                else:
                    continue
                add(f"ajo:{g.get('id')}:{number}:{days}", at(due - datetime.timedelta(days=days)),
                    f"{name}: round {number} is {word} ({short(due)})", body, "Ajo Groups")
    out.sort(key=lambda r: r["when"])
    return out[:limit]


# ---------------------------------------------------------------------------
# SEARCH
# ---------------------------------------------------------------------------
def search_transactions(transactions, words="", kind="", category="", limit=None):
    """Entries from every month that contain all the words (note, category, bank wording or amount),
    newest first. Returns [(index in the saved list, entry)]."""
    wanted = [w for w in (words or "").lower().replace(",", "").split() if w]
    hits = []
    for i, t in enumerate(transactions or []):
        if not isinstance(t, dict) or (kind and t.get("type") != kind) or (category and (t.get("category") or "Other") != category):
            continue
        if wanted:
            try:
                amount = f"{float(t.get('amount') or 0):.2f}"
            except (TypeError, ValueError):
                amount = ""
            text = " ".join(str(t.get(k) or "") for k in ("note", "category", "alert")).lower() + " " + amount
            if not all(w in text for w in wanted):
                continue
        hits.append((i, t))
    hits.sort(key=lambda p: (p[1].get("date", ""), 1 if p[1].get("time") else 0, p[1].get("time") or "", -p[0]), reverse=True)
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
    that stay in view, "filter": header row number or None}]. Returns the file as bytes."""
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
                       f'<sheetViews><sheetView workbookViewId="0"{" tabSelected=" + chr(34) + "1" + chr(34) if i == 1 else ""}>{pane}</sheetView></sheetViews>'
                       f'<cols>{cols}</cols><sheetData>{"".join(rows)}</sheetData>{flt}</worksheet>')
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
    summary = [[(title, "title")], [(f"Naira Finance Hub{' for ' + person if person else ''}. Amounts in naira.", "text")], [],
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
