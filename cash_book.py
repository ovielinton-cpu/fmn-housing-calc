"""The rules of the Petty Cash Book, for poultry, livestock and any small business: what it spends, how much of the capital
is left, and what each bird (or goat, or bag) has cost so far. There is no screen in here: the pages are in cash_page.py.

    capital left = capital - everything spent so far
    cost of one  = everything spent so far / how many there are

Those that died no longer count, so the others cost more: 157,000 for 100 birds is 1,570 each, and 1,602 when two have
died. Those that were sold do count, because they carried their part of the costs."""
import datetime
import json
import math
import re
import uuid

import countries

MOST_BOOKS, MOST_ENTRIES = 60, 5000
KINDS = ("spent", "died", "sold", "income", "more", "capital")  # what can be written down (income: eggs, milk, anything but the animals themselves)
WITH_MONEY, WITH_COUNT, WITH_NAME = ("spent", "sold", "income", "capital"), ("died", "sold", "more"), ("spent", "income", "capital")

# What people count. The first ones are offered as one tap.
OFTEN = ("birds", "goats", "pigs", "cows", "fish", "bags", "pieces")
LIVING = {"birds", "goats", "pigs", "cows", "fish", "chickens", "broilers", "layers", "chicks", "cockerels", "cocks", "hens", "turkeys", "ducks", "geese", "guinea fowls", "quails", "pigeons", "ostriches", "sheep", "rams", "ewes",
          "lambs", "kids", "cattle", "bulls", "calves", "heifers", "oxen", "donkeys", "horses", "camels", "piglets", "catfish", "tilapia", "fingerlings", "juveniles", "rabbits", "grasscutters", "snails", "dogs", "puppies", "cats",
          "bees", "animals", "plants", "seedlings", "trees"}
_ONE = {"geese": "goose", "calves": "calf", "oxen": "ox", "cattle": "cow", "loaves": "loaf", "people": "person", "tomatoes": "tomato", "potatoes": "potato"}
_SAME = {"fish", "sheep", "catfish", "tilapia"}  # one of them has the same name


def new_id():
    return uuid.uuid4().hex[:12]


# ---------------------------------------------------------------------------
# WORDS AND NUMBERS
# ---------------------------------------------------------------------------
def _one_word(word):
    low = word.lower()
    if low in _SAME:
        return word
    if low in _ONE:
        return _ONE[low]
    if low.endswith("ies") and len(low) > 4:
        return word[:-3] + "y"
    if low.endswith(("xes", "ches", "shes", "sses", "zes")):
        return word[:-2]
    if low.endswith("s") and not low.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def one_of(what):
    """'birds' -> 'bird', 'bags of rice' -> 'bag of rice', '' -> ''"""
    words = str(what or "").split()
    if not words:
        return ""
    at = words.index("of") - 1 if "of" in words[1:] else len(words) - 1
    words[at] = _one_word(words[at])
    return " ".join(words)


def many_of(what):
    """Who types "bird" means birds. Only for the words that the app knows."""
    word = " ".join(str(what or "").split())[:24]
    for known in LIVING | set(OFTEN) | {"bottles", "cartons", "crates", "boxes", "baskets", "eggs", "litres", "plates", "tins", "packs", "sacks", "tubers", "units", "loaves"}:
        if word.lower() in (known, one_of(known)):
            return known
    return word


def living(book):
    """Can they die? A bag of rice gets lost."""
    words = str(book.get("what") or "").lower().split()
    return bool(words) and (" ".join(words) in LIVING or words[words.index("of") - 1 if "of" in words[1:] else -1] in LIVING)


def how_many(n, what):
    """'98 birds', '1 bird', '98'"""
    return f"{n:,} {one_of(what) if n == 1 else what}".strip()


def number(value, code=None, always=False):
    """138,000 or 1,250.50, as it stands in a book: without the sign of the money. always: 138,000.00 as well."""
    places = countries.CURRENCIES[code][2] if code in countries.CURRENCIES else countries.money().decimals
    value = round(float(value or 0), places or 0)
    text = f"{abs(value):,.{0 if value == int(value) and not always else places}f}"
    return ("-" if value < 0 else "") + text


def cost_of(value):
    """Nobody needs the last 4 kobo of 1,602.04. Of 2.35 dollars they count."""
    return float(round(value)) if abs(value) >= 100 else round(value, 2)


def day(iso):
    return datetime.date.fromisoformat(iso)


def written_day(iso, weekday=False):
    d = day(iso)
    return (f"{d.strftime('%a')} " if weekday else "") + f"{d.day} {d.strftime('%b %Y')}"


# ---------------------------------------------------------------------------
# WHAT IS SAVED
# ---------------------------------------------------------------------------
def _words(x, most=60):
    return " ".join(str(x).split())[:most] if isinstance(x, (str, int, float)) and not isinstance(x, bool) else ""


def _amount(x, most=1e13):
    try:
        x = float(x)
    except (TypeError, ValueError, OverflowError):
        return 0.0
    return x if math.isfinite(x) and 0 <= x <= most else 0.0


def _day(x):
    try:
        return datetime.date.fromisoformat(str(x)[:10]).isoformat()
    except ValueError:
        return ""


def clean(raw):
    """A book in the right form, or None. (A backup file can come from anywhere: a strange one must never stop the page.)"""
    if not isinstance(raw, dict) or not _words(raw.get("id"), 40) or not _words(raw.get("name"), 40):
        return None
    entries = []
    for e in raw["entries"][-MOST_ENTRIES:] if isinstance(raw.get("entries"), list) else []:
        if not isinstance(e, dict) or e.get("kind") not in KINDS or not _day(e.get("date")):
            continue
        one = {"id": _words(e.get("id"), 40) or new_id(), "date": _day(e["date"]), "kind": e["kind"]}
        if one["kind"] in WITH_MONEY:
            one["amount"] = _amount(e.get("amount"))
        if one["kind"] in WITH_COUNT:
            one["count"] = int(_amount(e.get("count"), 1e9))
        if one["kind"] in WITH_NAME:
            one["item"] = _words(e.get("item"), 40)
        if one.get("count") or one["kind"] not in WITH_COUNT and one["amount"]:
            entries.append(one)
    book = {"id": _words(raw["id"], 40), "name": _words(raw["name"], 40), "what": _words(raw.get("what"), 24), "count": int(_amount(raw.get("count"), 1e9)), "capital": _amount(raw.get("capital")),
            "start": _day(raw.get("start")) or min((e["date"] for e in entries), default=datetime.date.today().isoformat()), "entries": entries,
            "currency": raw["currency"] if isinstance(raw.get("currency"), str) and raw["currency"] in countries.CURRENCIES else countries.money().code}
    if _amount(raw.get("price")):
        book["price"] = _amount(raw["price"])
    for mark in ("example", "off_home"):
        if raw.get(mark) is True:
            book[mark] = True
    return book


def read(text):
    """The books, from what is saved on the phone."""
    raw = json.loads(text) if text else []
    return [b for b in map(clean, raw) if b] if isinstance(raw, list) else []


def write(books):
    return json.dumps(books[-MOST_BOOKS:], ensure_ascii=False, separators=(",", ":"))


def together(here, others):
    """The books of a backup beside the ones on this phone. The same book in both: the one in which more is written."""
    out = list(here)
    for b in others:
        at = next((i for i, x in enumerate(out) if x["id"] == b["id"]), None)
        if at is None:
            out.append(b)
        elif len(b["entries"]) > len(out[at]["entries"]):
            out[at] = b
    return out


def example():
    """The book that the rules were made from: 100 broilers."""
    n = countries.example
    start = datetime.date.today() - datetime.timedelta(days=4)

    def on(days, kind, **more):
        return {"id": new_id(), "date": (start + datetime.timedelta(days=days)).isoformat(), "kind": kind, **more}
    first = [("Food", 20_000), ("Birds", 100_000), ("Drugs", 10_000), ("Transport", 2_000), ("Wood", 6_000)]
    return clean({"id": new_id(), "name": "Example: broilers", "what": "birds", "count": 100, "capital": n(600_000), "start": start.isoformat(), "currency": countries.money().code, "example": True,
                  "entries": [on(0, "spent", item=i, amount=n(a)) for i, a in first] + [on(1, "spent", item="Food", amount=n(18_000)), on(1, "spent", item="Transport", amount=n(1_000)), on(4, "died", count=2)]})


# ---------------------------------------------------------------------------
# THE BOOK, ADDED UP
# ---------------------------------------------------------------------------
def add_up(book):
    """Everything there is to say about a book. "days" is the book itself, day by day: the rows as they were written, and
    how things stood in the evening."""
    entries = sorted(book["entries"], key=lambda e: e["date"])  # (within a day: in the order of writing)
    first = min([book["start"]] + [e["date"] for e in entries[:1]])
    by_day = {first: []}
    for e in entries:
        by_day.setdefault(e["date"], []).append(e)
    counts = bool(book["count"] or any(e["kind"] in WITH_COUNT for e in entries))
    f = {"spent": 0.0, "capital": book["capital"], "came_in": 0.0, "died": 0, "sold": 0, "more": 0, "here": book["count"], "days": []}
    for date, written in by_day.items():
        rows = [{"kind": "start", "item": book["name"], "count": book["count"], "capital": book["capital"]}] if date == first else []
        for e in written:
            kind, n, money = e["kind"], e.get("count") or 0, e.get("amount") or 0.0
            if kind == "spent":
                f["spent"] += money
            elif kind == "capital":
                f["capital"] += money
            elif kind == "income":
                f["came_in"] += money
            else:
                if kind != "more":
                    n = min(n, f["here"])  # (more than there are can't die or be sold)
                f[kind] += n
                f["here"] += n if kind == "more" else -n
                f["came_in"] += money
            rows.append({**e, "here": f["here"], **({"count": n} if kind in WITH_COUNT else {})})
        f["days"].append({"date": date, "rows": rows, "spent": round(f["spent"], 3), "left": round(f["capital"] - f["spent"], 3), "here": f["here"],
                          "cost": _cost(f, book) if counts else None})
    f["began"] = book["count"] + f["more"]
    f["carry"] = f["began"] - f["died"]  # how many share the costs
    f["left"], f["cost"] = round(f["capital"] - f["spent"], 3), _cost(f, book) if counts else None
    f["counts"], f["has_capital"] = counts, bool(f["capital"])
    f["in_hand"], f["profit"] = round(f["left"] + f["came_in"], 3), round(f["came_in"] - f["spent"], 3)  # (what has to be in the cash box now)
    return f


def _cost(f, book):
    share = book["count"] + f["more"] - f["died"]
    return f["spent"] / share if share > 0 else None


def earned(f, price):
    """(what comes in when the rest is sold at this price, what is kept of it after all costs)"""
    comes_in = f["came_in"] + price * f["here"]
    return comes_in, comes_in - f["spent"]


def by_item(book):
    """[(what it was spent on, how much)], the largest first. "Food" and "food" are the same."""
    sums = {}
    for e in book["entries"]:
        if e["kind"] == "spent":
            key = e["item"].casefold()
            name, so_far = sums.get(key, (e["item"], 0.0))
            sums[key] = (name, so_far + e["amount"])
    return sorted(sums.values(), key=lambda x: -x[1])


def items_for(book, most=10):
    """What is offered as one tap: what was bought most often in this book, then what most people buy."""
    used = {}
    for n, e in enumerate(book["entries"]):
        if e["kind"] == "spent" and e["item"]:
            key = e["item"].casefold()
            used[key] = (used.get(key, (0,))[0] + 1, n, e["item"])
    mine = [name for _times, _last, name in sorted(used.values(), key=lambda x: (-x[0], -x[1]))]
    what = (book["what"] or "goods").capitalize()
    usual = ["Food", what, "Drugs", "Transport", "Wood", "Water", "Workers", "Light", "Fuel", "Rent"] if living(book) else [what, "Transport", "Workers", "Rent", "Light", "Fuel", "Repairs", "Food"]
    out = []
    for name in mine + usual:
        if name.casefold() not in [x.casefold() for x in out]:
            out.append(name)
    return out[:most]


def row_words(row, book, money=None):
    """What stands under "Items": the name of what was bought, or what happened. money: how an amount is written."""
    kind, n, amount = row["kind"], row.get("count") or 0, row.get("amount") or 0
    amount = money(amount) if money else number(amount, book["currency"])
    if kind in ("start", "spent"):
        return row["item"] or "Expense"
    if kind == "income":
        return f"{row['item'] or 'Money in'}: {amount} came in"
    if kind == "capital":
        return "More capital" + (f", {row['item']}" if row.get("item") else "")
    said = f"{n:,} " + {"died": "died" if living(book) else "lost", "sold": "sold", "more": "more"}[kind]
    return said + (f" for {amount}" if kind == "sold" and row.get("amount") else "")


def lines(book, f=None, money=None):
    """The whole book as lines for a picture, a PDF or an Excel file, with the six columns of the paper it comes from:
    {"style": "start", "row" or "total", "date", "item", "count", "capital", "amount", "cost", "came_in"}. None: an empty box."""
    f, out = f or add_up(book), []
    for d in f["days"]:
        for n, r in enumerate(d["rows"]):
            kind = r["kind"]
            out.append({"style": "start" if kind == "start" else "row", "date": d["date"], "first": n == 0, "item": row_words(r, book, money),
                        "count": (r["count"] or None) if kind == "start" else r["here"] if kind in WITH_COUNT else None,
                        "capital": (r["capital"] or None) if kind == "start" else r["amount"] if kind == "capital" else None,
                        "amount": r["amount"] if kind == "spent" else None, "cost": None, "came_in": r["amount"] or None if kind in ("sold", "income") else None})
        if any(r["kind"] != "start" for r in d["rows"]):
            out.append({"style": "total", "date": d["date"], "first": False, "item": "Total so far", "count": d["here"] if f["counts"] else None, "capital": d["left"] if f["has_capital"] else None,
                        "amount": d["spent"], "cost": d["cost"], "came_in": None})
    return out


def summary(book, f=None):
    """[(what it is, how much, is it money?)], for the top of a PDF and an Excel file."""
    f, out = f or add_up(book), []
    if f["has_capital"]:
        out += [("Capital", f["capital"], True), ("Spent so far", f["spent"], True), ("Capital left", f["left"], True)]
    else:
        out.append(("Spent so far", f["spent"], True))
    if f["counts"]:
        gone = [f"{n:,} {word}" for n, word in ((f["died"], "died" if living(book) else "lost"), (f["sold"], "sold")) if n]
        out.append(((book["what"] or "Number").capitalize(), f"{f['here']:,} of {f['began']:,}" + (f" ({', '.join(gone)})" if gone else ""), False))
        if f["cost"] is not None:
            out.append((f"Cost of one {one_of(book['what'])}".strip(), cost_of(f["cost"]), True))
    if f["came_in"]:
        out += [("Money that came in", f["came_in"], True)] + ([("In hand now", f["in_hand"], True)] if f["has_capital"] else [])
        out.append(("Profit so far" if f["profit"] >= 0 else "Still to come in before there is a profit", abs(f["profit"]), True))
    return out


def file_name(book, ending):
    name = re.sub(r"[^A-Za-z0-9_-]+", "_", book["name"]).strip("_") or "Book"
    return f"{name}_Cash_Book_{datetime.date.today().isoformat()}.{ending}"


# ---------------------------------------------------------------------------
# THE BOOK AS A FILE
# ---------------------------------------------------------------------------
def workbook(book, app_name):
    """The whole book as an Excel file, and what the money was spent on."""
    import finance_logic
    f = add_up(book)
    code, came_in = book["currency"], bool(f["came_in"])
    money_name = countries.CURRENCIES[code][0]
    top = [[(book["name"], "title")], [(f"Petty Cash Book from {app_name}. Amounts in {money_name}. As at {written_day(datetime.date.today().isoformat())}.", "text")], []]
    top += [[(label, "bold"), (value, "money_bold" if is_money else "text")] for label, value, is_money in summary(book, f)] + [[]]
    head = [("Date", "head"), ("Items", "head"), ("Quantity", "head_r"), ("Capital", "head_r"), ("Expenses", "head_r"), ("Cost of one", "head_r")] + ([("Money in", "head_r")] if came_in else [])
    rows = []
    for n in lines(book, f):
        total = n["style"] == "total"
        money, words = ("money_bold", "bold") if total else ("money", "text")
        rows.append([(day(n["date"]), "date"), (n["item"], words), (n["count"], "bold" if total else "text"), (n["capital"], money), (n["amount"], money), (n["cost"] and cost_of(n["cost"]), money)] + ([(n["came_in"], money)] if came_in else []))
    spent = by_item(book)
    by = [[("Spent on", "head"), ("Amount", "head_r")]] + [[(name, "text"), (total, "money")] for name, total in spent] + [[("Total", "bold"), (f["spent"], "money_bold")]]
    return finance_logic.build_xlsx([
        {"name": "Cash book", "widths": [19, 28, 11, 16, 16, 13] + ([14] if came_in else []), "rows": top + [head] + rows, "freeze": 0, "one_wide": True},
        {"name": "Spent on", "widths": [30, 18], "rows": by, "freeze": 1, "one_wide": True}])


def pdf(book, make_pdf, pdf_text, app_name, now=None):
    """The whole book as a PDF, with lines like the book on paper."""
    f, code, now = add_up(book), book["currency"], now or datetime.datetime.now()
    small = any(e.get("amount", 0) != int(e.get("amount", 0)) for e in book["entries"])  # then all of them get their decimals
    sheet, font = make_pdf()
    violet, soft, line = (75, 0, 130), (243, 238, 248), (190, 178, 205)

    def words(text):
        return pdf_text(str(text), font)

    def fit(text, width):
        text = words(text)
        if sheet.get_string_width(text) <= width - 2:
            return text
        while text and sheet.get_string_width(text + "...") > width - 2:
            text = text[:-1]
        return text.rstrip() + "..."

    def foot():
        sheet.set_y(-13)
        sheet.set_font(font, "", 8)
        sheet.set_text_color(120, 110, 135)
        clock = f"{now.hour % 12 or 12}:{now.minute:02d} {'AM' if now.hour < 12 else 'PM'}"
        sheet.cell(130, 6, words(f"As at {written_day(now.date().isoformat())}, {clock}. From the {app_name} app."))
        sheet.cell(0, 6, f"Page {sheet.page_no()} of {{nb}}", align="R")
        sheet.set_text_color(0, 0, 0)
    sheet.footer = foot
    sheet.set_margins(12, 12, 12)
    sheet.set_auto_page_break(False)
    sheet.add_page()
    sheet.set_fill_color(*violet)
    sheet.rect(0, 0, 210, 30, style="F")
    sheet.set_text_color(255, 255, 255)
    sheet.set_xy(12, 6)
    sheet.set_font(font, "B", 18)
    sheet.cell(0, 10, fit(book["name"], 186))
    sheet.set_xy(12, 16)
    sheet.set_font(font, "", 10)
    sheet.cell(0, 7, words(f"Petty Cash Book, {written_day(f['days'][0]['date'])} to {written_day(f['days'][-1]['date'])}. Amounts in {countries.CURRENCIES[code][0]} ({code})."))
    sheet.set_text_color(0, 0, 0)
    sheet.set_xy(12, 36)
    for label, value, is_money in summary(book, f):
        sheet.set_x(12)
        sheet.set_font(font, "", 10.5)
        sheet.cell(78, 7, words(label))
        sheet.set_font(font, "B", 10.5)
        sheet.cell(60, 7, words(f"{code} {number(value, code, small and not label.startswith('Cost'))}" if is_money else value))
        sheet.ln(7)
    sheet.ln(4)
    columns = [("Date", 25, "L"), ("Items", 58, "L")] + ([("Quantity", 20, "R")] if f["counts"] else []) + ([("Capital", 29, "R")] if f["has_capital"] else []) + [("Expenses", 29, "R")] + ([("Cost of one", 25, "R")] if f["counts"] else [])
    spare = 186 - sum(w for _n, w, _a in columns)
    columns[1] = ("Items", 58 + spare, "L")

    def head():
        sheet.set_x(12)
        sheet.set_font(font, "B", 9)
        sheet.set_fill_color(*violet)
        sheet.set_draw_color(*violet)
        sheet.set_text_color(255, 255, 255)
        for name, w, align in columns:
            sheet.cell(w, 8, name, border=1, fill=True, align=align)
        sheet.ln(8)
        sheet.set_text_color(0, 0, 0)
        sheet.set_draw_color(*line)
    head()
    for n in lines(book, f):
        new_page = sheet.get_y() > 272
        if new_page:
            sheet.add_page()
            sheet.set_y(12)
            head()
        total = n["style"] == "total"
        sheet.set_x(12)
        sheet.set_font(font, "B" if total or n["style"] == "start" else "", 9)
        sheet.set_fill_color(*soft)
        boxes = {"Date": written_day(n["date"]) if n["first"] or new_page else "", "Items": n["item"], "Quantity": "" if n["count"] is None else f"{n['count']:,}",
                 "Capital": "" if n["capital"] is None else number(n["capital"], code, small), "Expenses": "" if n["amount"] is None else number(n["amount"], code, small), "Cost of one": "" if n["cost"] is None else number(cost_of(n["cost"]), code)}
        for name, w, align in columns:
            sheet.cell(w, 7, fit(boxes[name], w), border=1, fill=total, align=align)
        sheet.ln(7)
    spent = by_item(book)
    if len(spent) > 1:
        if sheet.get_y() > 272 - 7 * min(len(spent), 12) - 14:
            sheet.add_page()
            sheet.set_y(12)
        sheet.ln(6)
        sheet.set_x(12)
        sheet.set_font(font, "B", 11)
        sheet.cell(0, 8, "What it was spent on")
        sheet.ln(9)
        for name, total in spent:
            if sheet.get_y() > 272:
                sheet.add_page()
                sheet.set_y(12)
            sheet.set_x(12)
            sheet.set_font(font, "", 9.5)
            sheet.cell(70, 6.5, fit(name, 70))
            sheet.cell(35, 6.5, number(total, code, small), align="R")
            sheet.cell(20, 6.5, f"{total / f['spent'] * 100:.0f}%", align="R")
            sheet.set_fill_color(142, 36, 170)
            sheet.rect(140, sheet.get_y() + 1.8, max(0.6, 58 * total / spent[0][1]), 3, style="F")
            sheet.ln(6.5)
    return bytes(sheet.output())
