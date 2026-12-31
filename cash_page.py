"""The Petty Cash Book: its page, its windows, the line on Home, and what can be sent to business partners. The rules are
in cash_book.py; main.py hands over what is needed of the app itself (kit), and loads this file when it is wanted."""
import asyncio
import datetime
import time

import flet as ft

import cash_book as rules
import countries
from brand import APP_NAME

GOLD, INK, SOFT, GREEN, RED, SKY = "#FFD54F", "#2A0845", "#D9CFE6", "#5DE88C", "#FF8A80", "#80D8FF"
PURPLE, DARK = "#4B0082", "#222222"  # on the white windows; at night main.py turns them light
CENTRE, BOLD, HEAVY = ft.Alignment(0, 0), ft.FontWeight.BOLD, ft.FontWeight.W_800
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
MOST_ROWS, MORE_ROWS = 45, 160  # so many lines of a long book are on the page at once, and with each tap on "Show ..." so many more


def faint(share, colour=ft.Colors.WHITE):
    return ft.Colors.with_opacity(share, colour)


def said(value):
    """₦157,000 (in the money of the book)"""
    return countries.exact(value)


def said_cost(value):
    return countries.exact(rules.cost_of(value))


class CashBooks:
    def __init__(self, kit):
        self.kit, self.body = kit, kit.body
        self.books, self.open_id = [], None
        self.wanted = {}  # {book: how many lines of it}, for the long ones
        self.lock = asyncio.Lock()
        self.day_used = ("", 0.0)  # who copies an old book writes several lines of one day
        self.price_box = kit.page_field(hint_text="Price", keyboard_type=ft.KeyboardType.NUMBER, max_length=15, on_change=self._price_typed, text_align=ft.TextAlign.CENTER)
        self.price_of, self.price_turn = None, 0  # the book whose price stands in the box
        self.earn_big, self.earn_low = ft.Text("", size=20, weight=HEAVY), ft.Text("", size=12, color=SOFT)

    # ==================================================================
    # WHAT IS SAVED
    # ==================================================================
    async def load(self):
        prefs = self.kit.prefs
        self.books = rules.read(await prefs.get("cash_books"))
        wanted = await prefs.get("active_cash_book")
        self.open_id = wanted if any(b["id"] == wanted for b in self.books) else self.books[-1]["id"] if self.books else None

    @property
    def book(self):
        return next((b for b in self.books if b["id"] == self.open_id), None)

    async def open_book(self, book_id):
        self.open_id = book_id
        await self.kit.prefs.set("active_cash_book", book_id or "")

    async def change_list(self, how):
        """how(books) changes the list of books. Always on top of what is saved now, one change after the other. False when
        it could not be saved."""
        async with self.lock:
            try:
                await self.load()
                how(self.books)
                if await self.kit.prefs.set("cash_books", rules.write(self.books)) is False:
                    raise OSError("not saved")
                return True
            except Exception as ex:
                self.kit.problem("Petty Cash Book", ex)
                self.kit.snack("That could not be saved. Please try it once more.", color="#C62828", seconds=4)
                return False

    async def change(self, how, book_id):
        """The same for one book: how(book)."""
        there = []

        def one(books):
            there.extend(b for b in books if b["id"] == book_id)
            for b in there:
                how(b)
        return await self.change_list(one) and bool(there)

    # ==================================================================
    # THE PAGE
    # ==================================================================
    async def refresh(self):
        try:
            await self.load()
        except Exception as ex:
            self.kit.problem("Petty Cash Book", ex)
            self.body.controls = [self.kit.panel([ft.Text("Your cash books couldn't be read just now. Nothing is lost: close the app fully and open it again.", color=RED, size=14)])]
            return
        book = self.book
        if book is None:
            self.body.controls = [self._first()]
            return
        with countries.using(book["currency"]):
            f = rules.add_up(book)
            self.body.controls = [self._top(book, f), self._buttons(book, f), self._table(book, f)] + [p for p in (self._price(book, f), self._spent_on(book, f)) if p] \
                + [self.kit.wide_button("Share this book", ft.Icons.IOS_SHARE_ROUNDED, "#8E24AA", self.open_share)]

    def paint_top(self, small, arrow, box, actions):
        """The bar at the top: the open book (tap it for the others), and the two buttons."""
        book = self.book
        small.value, arrow.visible = book["name"] if book else "Tools", book is not None
        if book:
            small.color = GOLD
            box.on_click, box.ink = self.choose_book, True
            actions.controls = [self.kit.round_button(ft.Icons.IOS_SHARE_ROUNDED, self.open_share, "Share this book"),
                                self.kit.round_button(ft.Icons.TUNE_ROUNDED, self.open_options, "Book options", GOLD)]

    def _first(self):
        kit = self.kit

        async def look(e):
            await self.add_book(rules.example())
        return kit.panel([
            ft.Row([ft.Container(ft.Icon(ft.Icons.MENU_BOOK_ROUNDED, size=44, color=GOLD), width=84, height=84, border_radius=26, bgcolor=faint(0.16, GOLD), alignment=CENTRE)], alignment=ft.MainAxisAlignment.CENTER),
            ft.Text("What does one bird cost you?", size=19, color="white", weight=HEAVY, text_align=ft.TextAlign.CENTER),
            ft.Text("For poultry, livestock and any small business. Write down what you buy, and the app keeps count: how much of your capital is left, and what each bird, goat or bag has cost you so far.",
                    size=14, color=SOFT, text_align=ft.TextAlign.CENTER),
            kit.gold_button("Start a book", ft.Icons.ADD_ROUNDED, lambda e: self.open_form()),
            ft.TextButton(content=ft.Text("Look at an example first", color=GOLD, weight=BOLD, size=14), on_click=look)], spacing=14)

    # ------------------------------------------------------------------ how things stand
    def _top(self, book, f):
        kit, one, big = self.kit, rules.one_of(book["what"]), self.kit.letters()
        if f["cost"] is not None:
            title, value = f"Cost of one {one}".strip(), said_cost(f["cost"])
            share = f"{f['carry']:,} {book['what']}".strip()
            sub = f"{said(f['spent'])} spent, shared by {share}" if f["spent"] else "Nothing is written down yet"
        else:
            title, value, sub = "Spent so far", said(f["spent"]), f"Since {rules.written_day(f['days'][0]['date'])}"
        size = (38 if len(value) < 10 else 32 if len(value) < 13 else 25) / max(1.0, big / 1.2)
        kids = [ft.Row([ft.Column([ft.Text(title, size=13, color=SOFT), ft.Text(value, size=size, color=GOLD, weight=ft.FontWeight.W_900, max_lines=1), ft.Text(sub, size=12, color=SOFT)], spacing=0, tight=True, expand=True),
                        ft.Container(ft.Icon(ft.Icons.MENU_BOOK_ROUNDED, size=28, color=GOLD), width=54, height=54, border_radius=17, bgcolor=faint(0.16, GOLD), alignment=CENTRE)],
                       vertical_alignment=ft.CrossAxisAlignment.START)]

        def box(label, words, low, colour="white", bar=None):
            return ft.Container(ft.Column([ft.Text(label, size=12, color=SOFT), ft.Text(words, size=17 / max(1.0, big / 1.2), color=colour, weight=HEAVY, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)] + ([bar] if bar else [])
                                          + [ft.Text(low, size=11, color=SOFT)], spacing=3, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH), expand=True, bgcolor=faint(0.08), border_radius=14, padding=11)
        boxes = []
        if f["has_capital"]:
            used, over = f["spent"] / f["capital"], f["left"] < 0
            full = round(max(0.0, min(1.0, 1 - used)) * 1000)
            bar = ft.Container(ft.Row([ft.Container(expand=n, height=7, bgcolor=c, border_radius=4) for n, c in ((full, GREEN if used < 0.8 else "#FFB74D"), (1000 - full, None)) if n], spacing=0), height=7, border_radius=4, bgcolor=faint(0.18))
            boxes.append(box("Over your capital" if over else "Capital left", said(abs(f["left"])), f"of {said(f['capital'])}", RED if over else GREEN, bar))
        if f["counts"]:
            gone = [f"{n:,} {word}" for n, word in ((f["died"], "died" if rules.living(book) else "lost"), (f["sold"], "sold")) if n]
            boxes.append(box((book["what"] or "Number").capitalize(), f"{f['here']:,}", f"of {f['began']:,}" + (f", {' and '.join(gone)}" if gone else "")))
        if boxes:
            kids.append(ft.Row(boxes, spacing=10, intrinsic_height=True, vertical_alignment=ft.CrossAxisAlignment.STRETCH))
        if f["came_in"]:
            more = f["profit"]
            words = f"Profit so far: {said(more)}" if more >= 0 else f"{said(-more)} more, and you make a profit"
            kids.append(ft.Row([ft.Icon(ft.Icons.PAYMENTS_ROUNDED, size=20, color=GREEN if more >= 0 else "#FFB74D"),
                                ft.Column([ft.Text(f"{said(f['came_in'])} came in so far", size=13, color="white", weight=BOLD), ft.Text(words, size=12, color=GREEN if more >= 0 else SOFT)]
                                          + ([ft.Text(f"In hand now, with your capital: {said(f['in_hand'])}", size=12, color=SOFT)] if f["has_capital"] else []), spacing=0, tight=True, expand=True)], spacing=10))
        if book.get("example"):
            async def away(e):
                await self.delete_book(book)
            kids.insert(0, ft.Row([ft.Text("Only an example. Try everything out.", size=12, color=SKY, expand=True), ft.TextButton(content=ft.Text("Delete it", color=GOLD, weight=BOLD, size=13), on_click=away)]))
        return kit.panel(kids, spacing=12)

    def _buttons(self, book, f):
        def pill(words, icon, handler):
            return ft.Container(ft.Row([ft.Icon(icon, size=19, color="white"), ft.Text(words, size=14 / max(1.0, self.kit.letters() / 1.12), color="white", weight=BOLD, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)], spacing=7, alignment=ft.MainAxisAlignment.CENTER),
                                height=48, border_radius=24, expand=True, on_click=handler, ink=True, bgcolor=faint(0.42, ft.Colors.BLACK), border=ft.Border.all(1, faint(0.35)), padding=ft.Padding(left=8, right=8, top=0, bottom=0))
        other = pill(("Died or sold" if rules.living(book) else "Lost or sold") if f["counts"] else "Money in", ft.Icons.SYNC_ALT_ROUNDED, self.open_other)
        return ft.Row([ft.Container(self.kit.gold_button("Expense", ft.Icons.ADD_ROUNDED, lambda e: self.open_expense()), expand=True), other], spacing=10)

    # ------------------------------------------------------------------ the book itself
    def _fit(self, rows, heads, room):
        """(size of the letters, how wide each column of figures is, is there no room for words beside them?): the table fits
        this screen, also with large sums and on a phone with large letters."""
        big = self.kit.letters()

        def wide(text, size):
            return sum(0.29 if c in ",. " else 0.35 if c == "-" else 0.59 for c in text) * size
        for tight in (False, True):
            for size in (13, 12, 11, 10) if not tight else (13, 12, 11, 10, 9, 8, 7):
                real = size * max(0.9, min(big, 1.25))
                widths = [max([wide(h, real - 1.5) * 1.04] + [wide(r[n], real) for r in rows]) + 3 for n, h in enumerate(heads)]
                if room - sum(widths) - 6 * len(heads) >= (0 if tight else 6.7 * real):
                    return real / big, widths, tight
        return real / big, widths, True

    def _table(self, book, f):
        kit, code, today = self.kit, book["currency"], datetime.date.today().isoformat()
        days, rows, hidden = f["days"], 0, 0
        for n in range(len(days) - 1, -1, -1):  # of a long book the last days
            rows += len(days[n]["rows"]) + 2
            if rows > self.wanted.get(book["id"], MOST_ROWS) and n < len(days) - 1:
                days, hidden = days[n + 1:], n + 1
                break
        heads = (["Qty"] if f["counts"] else []) + (["Capital"] if f["has_capital"] else []) + ["Expenses"] + (["Cost"] if f["counts"] else [])

        def figures(count="", capital="", amount="", cost=""):
            return ([count] if f["counts"] else []) + ([capital] if f["has_capital"] else []) + [amount] + ([cost] if f["counts"] else [])

        def plain(value):
            return rules.number(value, code) if value is not None else ""
        shown = []  # (kind of line, words, figures, the entry)
        for d in days:
            shown.append(("day", rules.written_day(d["date"], weekday=True) + (" (today)" if d["date"] == today else ""), None, None))
            for r in d["rows"]:
                kind = r["kind"]
                if kind == "start":
                    cells = figures(f"{r['count']:,}" if r["count"] else "", plain(r["capital"] or None))
                elif kind == "spent":
                    cells = figures(amount=plain(r["amount"]))
                elif kind == "capital":
                    cells = figures(capital="+" + plain(r["amount"]))
                elif kind == "income":
                    cells = figures()
                else:
                    cells = figures(f"{r['here']:,}")
                shown.append((kind, rules.row_words(r, book, said), cells, r))
            if any(r["kind"] != "start" for r in d["rows"]):
                shown.append(("total", "Total so far", figures(f"{d['here']:,}", plain(d["left"]), plain(d["spent"]), plain(rules.cost_of(d["cost"])) if d["cost"] is not None else "–"), None))
        room = (kit.page.width or 360) - 2 * kit.side() - 28 - 12
        size, widths, tight = self._fit([s[2] for s in shown if s[2]], heads, room)

        def line(words, cells, first=None, colour="white", weight=None, last=None, letters=size):
            """The words, and the figures under their heads. A long name reaches over the empty boxes beside it."""
            full = next((n for n, c in enumerate(cells) if c), len(cells))
            boxes = [ft.Container(ft.Text(c, size=letters, color=last if last and n == len(cells) - 1 else colour, weight=weight, text_align=ft.TextAlign.RIGHT, max_lines=1), width=widths[n], alignment=ft.Alignment(1, 0))
                     for n, c in enumerate(cells) if n >= full]
            name = ft.Text(words, size=letters, color=first or colour, weight=weight, expand=not tight or full > 1, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS)
            if tight and full <= 1:
                return ft.Column([name, ft.Row(boxes, spacing=6, alignment=ft.MainAxisAlignment.END)], spacing=1, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
            return ft.Row([name] + boxes, spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER)

        def opener(entry):
            def go(e):
                if entry["kind"] == "start":
                    self.open_form(self.book)
                elif entry["kind"] == "spent":
                    self.open_expense(entry)
                else:
                    self.open_event(entry["kind"], entry)
            return go
        side = ft.Padding(left=6, right=6, top=6, bottom=6)
        out = [ft.Container(line("Items", heads, colour=SOFT, weight=BOLD, letters=size - 1.5 / kit.letters()), bgcolor=faint(0.08), border_radius=9, padding=side)]
        for kind, words, cells, entry in shown:
            if kind == "day":
                out.append(ft.Container(ft.Text(words, size=size, color=GOLD, weight=BOLD), padding=ft.Padding(left=6, right=6, top=9, bottom=1)))
            elif kind == "total":
                out.append(ft.Container(line(words, cells, colour="white", weight=HEAVY, last=GOLD if f["counts"] else None), bgcolor=faint(0.09), border_radius=9, padding=side))
            else:
                look = {"start": dict(weight=BOLD), "died": dict(first=RED), "sold": dict(first=GREEN), "income": dict(first=GREEN), "more": dict(first=SKY), "capital": dict(first=SKY)}.get(kind, {})
                out.append(ft.Container(line(words, cells, **look), on_click=opener(entry), ink=True, border_radius=9, padding=side))
        if hidden:
            async def show_more(e):
                self.wanted[book["id"]] = self.wanted.get(book["id"], MOST_ROWS) + MORE_ROWS
                await kit.refresh_open_page()
            out.insert(1, ft.TextButton(content=ft.Text(f"{hidden} earlier day{'s' if hidden != 1 else ''}: show more", color=GOLD, weight=BOLD, size=13), on_click=show_more))
        if not book["entries"]:
            out.append(ft.Text("Tap Expense, and begin with what you bought first.", size=13, color=SOFT))
        else:
            out.append(ft.Text("Tap a line to change or delete it.", size=11, color=SOFT, text_align=ft.TextAlign.CENTER))
        return kit.panel([kit.panel_title("The book")] + out, spacing=1)

    # ------------------------------------------------------------------ what would you earn?
    def _price(self, book, f):
        if not f["counts"] or not f["here"] or not f["spent"]:
            return None
        if self.price_of != book["id"]:
            self.price_of, self.price_box.value = book["id"], self.kit.plain_number(book.get("price"))
        self._count_price(book, f)
        one = rules.one_of(book["what"])
        return self.kit.panel([self.kit.panel_title("What would you earn?"),
                               ft.Row([ft.Text(f"If you sell each {one} for" if one else "If you sell each one for", size=14, color="white", expand=True), ft.Container(self.price_box, width=140)], spacing=10),
                               ft.Column([self.earn_big, self.earn_low], spacing=1, tight=True)], spacing=10)

    def _count_price(self, book, f):
        try:
            price = self.kit.to_number(self.price_box.value)
        except ValueError:
            price = 0.0
        rest = "" if not f["came_in"] else f", with the {said(f['came_in'])} that came in"
        if not price:
            least = (f["spent"] - f["came_in"]) / f["here"]
            self.earn_big.value = ""
            self.earn_low.value = f"Above {said_cost(least)} for each{' of the others' if f['sold'] else ''}, you make a profit." if least > 0 else "All your costs are back already: whatever you get now is profit."
        else:
            comes_in, kept = rules.earned(f, price)
            self.earn_big.value = f"You keep {said(kept)}" if kept >= 0 else f"You lose {said(-kept)}"
            self.earn_big.color = GREEN if kept >= 0 else RED
            self.earn_low.value = f"{f['here']:,} × {said(price)} = {said(price * f['here'])}{rest}, less the {said(f['spent'])} you spent."
        self.earn_big.visible = bool(self.earn_big.value)

    async def _price_typed(self, e):
        book = self.book
        if book is None:
            return
        with countries.using(book["currency"]):
            self._count_price(book, rules.add_up(book))
        self.kit.redraw()
        self.price_turn += 1
        turn = self.price_turn
        await asyncio.sleep(0.8)  # wait for a pause in the typing
        if turn == self.price_turn:
            try:
                price = self.kit.to_number(self.price_box.value)
            except ValueError:
                return

            def keep(b):
                b["price"] = price
            await self.change(keep, book["id"])

    def _spent_on(self, book, f):
        spent = rules.by_item(book)
        if len(spent) < 2:
            return None
        rows, rest = spent[:7], sum(amount for _name, amount in spent[7:])
        if rest:
            rows.append((f"{len(spent) - 7} other{'s' if len(spent) > 8 else ''}", rest))
        most = max(amount for _name, amount in rows)

        def row(name, amount):
            part = max(4, round(amount / most * 1000))
            return ft.Column([ft.Row([ft.Text(name, size=13, color="white", expand=True, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS), ft.Text(said(amount), size=13, color="white", weight=BOLD),
                                      ft.Container(ft.Text(f"{amount / f['spent'] * 100:.0f}%", size=12, color=SOFT, text_align=ft.TextAlign.RIGHT), width=38 * max(1.0, self.kit.letters()), alignment=ft.Alignment(1, 0))], spacing=6),
                              ft.Row([ft.Container(expand=n, height=6, bgcolor=c, border_radius=3) for n, c in ((part, "#CE93D8"), (1000 - part, None)) if n], spacing=0)], spacing=3, tight=True)
        return self.kit.panel([self.kit.panel_title("What it was spent on")] + [row(*r) for r in rows], spacing=9)

    # ==================================================================
    # WRITING SOMETHING DOWN
    # ==================================================================
    def _window(self, title, kids, save, delete=None, word="Save", leave=None, below=()):
        """A white window with Cancel and Save (and Delete, for something that is there already). leave: the word Cancel, for
        who wants to change it later. below: what stands right over the buttons. That is always in view; the rest scrolls, and
        with the keyboard open there is little room for it."""
        kit, leave = self.kit, leave or ft.Text("Cancel")
        first = [ft.TextButton("Delete", on_click=delete, style=ft.ButtonStyle(color="#C62828"))] if delete else []
        buttons = first + [ft.TextButton(content=leave, on_click=lambda e: kit.page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE)), ft.ElevatedButton(word, on_click=save, style=ft.ButtonStyle(bgcolor="#2E8B57", color="white"))]
        foot = ft.Column([*below, ft.Row(buttons, alignment=ft.MainAxisAlignment.END, wrap=True, spacing=8, run_spacing=0)], spacing=2, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        kit.show_dialog(ft.AlertDialog(
            scrollable=True, modal=True, bgcolor="#FFFFFF", title=ft.Text(title, color=PURPLE, weight=BOLD), content=ft.Container(ft.Column(kids, spacing=12, tight=True), width=300),
            actions=[foot]))
        kit.redraw()

    def _chips(self, names, then):
        def chip(name):
            async def go(e):
                await then(name)
            return ft.Container(ft.Text(name if len(name) < 21 else name[:19].rstrip(" ,") + "…", size=13, color=PURPLE, weight=BOLD), bgcolor="#F3E9FF", border_radius=16, padding=ft.Padding(left=12, right=12, top=7, bottom=7), on_click=go, ink=True)
        return ft.Row([chip(n) for n in names], wrap=True, spacing=6, run_spacing=6)

    def _likely_day(self, book):
        """The day that stands in the window at first: the one you used a moment ago, in an empty book its first day, else today."""
        used, at = self.day_used
        return used if used and time.monotonic() - at < 600 else book["start"] if not book["entries"] else datetime.date.today().isoformat()

    def _day_button(self, state):
        """The day, with the calendar behind it. state["date"]: 2026-12-31"""
        kit, words = self.kit, ft.Text("", color=INK, size=13, weight=BOLD)

        def show():
            today = state["date"] == datetime.date.today().isoformat()
            words.value = ("Today, " if today else "") + rules.written_day(state["date"], weekday=not today)

        def picked(e):
            if e.control.value:
                state["date"] = min(kit.picked_to_date(e.control.value), datetime.date.today()).isoformat()
                show()
                kit.redraw()

        def calendar(e):
            d = rules.day(state["date"])
            kit.show_dialog(ft.DatePicker(first_date=datetime.datetime(2015, 1, 1), last_date=datetime.datetime.now(), current_date=datetime.datetime(d.year, d.month, d.day), on_change=picked))
        show()
        return ft.ElevatedButton(content=ft.Row([ft.Icon(ft.Icons.CALENDAR_MONTH_ROUNDED, size=17, color=INK), words], spacing=7, tight=True), on_click=calendar, style=ft.ButtonStyle(bgcolor="#FFD700"))

    def _number_in(self, box, whole=False):
        """What was typed, or None when it is no number."""
        try:
            value = self.kit.to_number(box.value, required=True)
        except (ValueError, TypeError):
            return None
        return None if value <= 0 or value > 1e12 or whole and value != int(value) else int(value) if whole else value

    def _why(self, box, words):
        """What to say when _number_in found nothing in this box."""
        try:
            return "That is too much. Please check the number." if self.kit.to_number(box.value, required=True) > 1e12 else words
        except (ValueError, TypeError):
            return words

    async def _done(self, words, close=True):
        if close:
            self.kit.page.pop_dialog()
        await self.kit.refresh_open_page()
        if words:
            self.kit.snack(words, color="#2E8B57")

    async def _take_out(self, entry):
        """Deletes a line, with a way back."""
        kit, book_id, where = self.kit, self.open_id, {}

        def out(book):
            where["at"] = next((n for n, e in enumerate(book["entries"]) if e["id"] == entry["id"]), None)
            if where["at"] is not None:
                where["it"] = book["entries"].pop(where["at"])
        kit.page.pop_dialog()
        if not await self.change(out, book_id) or "it" not in where:
            return
        await kit.refresh_open_page()

        async def undo():
            if await self.change(lambda book: book["entries"].insert(min(where["at"], len(book["entries"])), where["it"]), book_id):
                await kit.refresh_if_open("Cash Book")
        with countries.using(self.book["currency"]):
            kit.undo_snack(f"{rules.row_words(where['it'], self.book, said)} is deleted.", undo)

    def open_expense(self, entry=None):
        """Something was bought. entry: one that is there already, to change it."""
        kit, book = self.kit, self.book
        if book is None:
            return
        item = kit.dlg_field(value=(entry or {}).get("item", ""), hint_text="e.g. Food", max_length=40, capitalization=ft.TextCapitalization.SENTENCES)
        with countries.using(book["currency"]):
            sign, sample = countries.money().front.strip("\u00a0"), countries.example(20_000)
        amount = kit.dlg_field(value=kit.plain_number((entry or {}).get("amount")), hint_text=f"e.g. {sample:,}", keyboard_type=ft.KeyboardType.NUMBER, max_length=15)
        state, busy = {"date": (entry or {}).get("date") or self._likely_day(book)}, {"v": False}
        wrong, leave = ft.Text("", color="red", size=13, visible=False), ft.Text("Cancel")
        last = ft.Text("", color="#2E7D32", size=13, weight=BOLD, expand=True)
        written = ft.Row([ft.Icon(ft.Icons.CHECK_CIRCLE_ROUNDED, color="#2E7D32", size=18), last], spacing=6, visible=False)

        async def use(name):
            item.value, wrong.visible = name, False
            kit.redraw()
            try:
                await amount.focus()
            except Exception:
                pass

        async def keep(e, go_on=False):
            if busy["v"]:
                return
            name, value = " ".join((item.value or "").split()), self._number_in(amount)
            if not name or value is None:
                wrong.value, wrong.visible = "What did you buy?" if not name else self._why(amount, "Enter what it cost."), True
                kit.redraw()
                return
            busy["v"] = True
            new = {"id": entry["id"] if entry else rules.new_id(), "date": state["date"], "kind": "spent", "item": name, "amount": value}

            def put(b):
                at = next((n for n, x in enumerate(b["entries"]) if x["id"] == new["id"]), None)
                if at is None or b["entries"][at]["date"] != new["date"]:  # (on another day it comes last)
                    b["entries"][:] = [x for x in b["entries"] if x["id"] != new["id"]] + [new]
                else:
                    b["entries"][at] = new
            try:
                if not await self.change(put, book["id"]):
                    return
                self.day_used = (state["date"], time.monotonic())
                with countries.using(book["currency"]):
                    words = f"{name}, {said(value)}"
                if not go_on:
                    await self._done("Saved." if entry else f"{words} is written down.")
                    return
                item.value, amount.value, wrong.visible = "", "", False
                last.value, written.visible, leave.value = words, True, "Done"
                await self._done("", close=False)
            finally:
                busy["v"] = False

        async def and_next(e):
            await keep(e, go_on=True)
        kids = [self._chips(rules.items_for(book, 10 if (kit.page.height or 800) > 680 else 5), use), kit.field_with_caption("What did you buy?", item, on_white=True), kit.field_with_caption(f"What did it cost? ({sign})", amount, on_white=True),
                kit.field_with_caption("When?", self._day_button(state), on_white=True)]
        below = [wrong, written] + ([ft.Row([ft.TextButton(content=ft.Text("Save, and write the next one", color=PURPLE, weight=BOLD, size=13), on_click=and_next)])] if entry is None else [])

        async def delete(e):
            await self._take_out(entry)
        self._window("Change this expense" if entry else "Expense", kids, keep, delete if entry else None, leave=leave, below=below)

    def open_other(self, e=None):
        """Something other than an expense."""
        kit, book = self.kit, self.book
        if book is None:
            return
        alive, what, counts = rules.living(book), book["what"] or "them", bool(book["count"] or any(e["kind"] in rules.WITH_COUNT for e in book["entries"]))

        def go(kind):
            def on(e):
                kit.page.pop_dialog()
                self.open_event(kind)
            return on
        rows = [kit.choice_row(ft.Icons.HEART_BROKEN_ROUNDED if alive else ft.Icons.REPORT_ROUNDED, "#C62828", "Some died" if alive else "Some were lost", "The others then cost more each", go("died")),
                kit.choice_row(ft.Icons.SELL_ROUNDED, "#2E8B57", "Some were sold", "With the money you got for them", go("sold")),
                kit.choice_row(ft.Icons.ADD_CIRCLE_ROUNDED, "#1E88E5", f"More {what}" if book["what"] else "More were added", "Bought, or born" if alive else "Bought or made", go("more"))] if counts else []
        rows.insert(2, kit.choice_row(ft.Icons.PAYMENTS_ROUNDED, "#2E8B57", "Other money came in" if counts else "Money came in", "For eggs, milk or anything else" if alive else "What you sold, or were paid", go("income")))
        rows.append(kit.choice_row(ft.Icons.SAVINGS_ROUNDED, "#EF6C00", "More capital", "You or a partner put money in", go("capital")))
        kit.show_dialog(ft.AlertDialog(scrollable=True, modal=True, bgcolor="#FFFFFF", title=ft.Text("What happened?", color=PURPLE, weight=BOLD), content=ft.Container(ft.Column(rows, spacing=10, tight=True), width=300),
                                       actions=[ft.TextButton("Cancel", on_click=lambda e: kit.page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE))], actions_alignment=ft.MainAxisAlignment.END))
        kit.redraw()

    def open_event(self, kind, entry=None):
        """Some died, were sold or came in addition; other money came in; or there is more capital."""
        kit, book, old = self.kit, self.book, entry or {}
        if book is None:
            return
        alive, what = rules.living(book), book["what"]
        with countries.using(book["currency"]):
            sign, f = countries.money().front.strip("\u00a0"), rules.add_up(book)
            sample = countries.example(200_000)
        here = f["here"] + (old.get("count") or 0 if kind in ("died", "sold") else 0)
        title = {"died": "Some died" if alive else "Some were lost", "sold": "Some were sold", "more": f"More {what}" if what else "More were added", "income": "Money came in", "capital": "More capital"}[kind]
        count = kit.dlg_field(value=str(old["count"]) if old.get("count") else "", hint_text="e.g. 2" if kind == "died" else "e.g. 20", keyboard_type=ft.KeyboardType.NUMBER, max_length=9)
        money = kit.dlg_field(value=kit.plain_number(old.get("amount")), hint_text=f"e.g. {sample:,}", keyboard_type=ft.KeyboardType.NUMBER, max_length=15)
        who = kit.dlg_field(value=old.get("item", ""), hint_text="e.g. Emeka" if kind == "capital" else "e.g. Eggs" if alive else "e.g. Sales", max_length=40, capitalization=ft.TextCapitalization.WORDS if kind == "capital" else ft.TextCapitalization.SENTENCES)
        state, busy, wrong = {"date": old.get("date") or self._likely_day(book)}, {"v": False}, ft.Text("", color="red", size=13, visible=False)
        ask = {"died": "How many died?" if alive else "How many were lost?", "sold": "How many were sold?", "more": "How many more?"}.get(kind)
        kids = []
        if ask:
            kids.append(kit.field_with_caption(ask, count, on_white=True))
        if kind == "sold":
            kids.append(kit.field_with_caption(f"What did you get for all of them? ({sign})", money, on_white=True))
        elif kind == "more" and entry is None:
            kids.append(kit.field_with_caption(f"What did they cost? ({sign}, empty if nothing)", money, on_white=True))
        elif kind == "income":
            kids += [kit.field_with_caption("What for?", who, on_white=True), kit.field_with_caption(f"How much? ({sign})", money, on_white=True)]
        elif kind == "capital":
            kids += [kit.field_with_caption(f"How much? ({sign})", money, on_white=True), kit.field_with_caption("From whom? (optional)", who, on_white=True)]
        kids += [kit.field_with_caption("When?", self._day_button(state), on_white=True)]

        def complain(words):
            wrong.value, wrong.visible = words, True
            kit.redraw()

        async def keep(e):
            if busy["v"]:
                return
            n, value = self._number_in(count, whole=True), self._number_in(money)
            if ask and n is None:
                return complain(self._why(count, "Enter how many, as a whole number."))
            if kind in ("died", "sold") and n > here:
                return complain(f"There {'is' if here == 1 else 'are'} only {rules.how_many(here, what)}.")
            if kind == "income" and not (who.value or "").strip():
                return complain("What did it come in for?")
            if kind in ("income", "capital") and value is None:
                return complain(self._why(money, "Enter the amount."))
            if (money.value or "").strip() and value is None:
                return complain(self._why(money, "Enter the amount as a number."))
            busy["v"] = True
            new = {"id": old.get("id") or rules.new_id(), "date": state["date"], "kind": kind}
            if ask:
                new["count"] = n
            if kind in ("sold", "income", "capital"):
                new["amount"] = value or 0.0
            if kind in ("income", "capital"):
                new["item"] = " ".join((who.value or "").split())

            def put(b):
                at = next((k for k, x in enumerate(b["entries"]) if x["id"] == new["id"]), None)
                if at is None or b["entries"][at]["date"] != new["date"]:
                    b["entries"][:] = [x for x in b["entries"] if x["id"] != new["id"]] + [new]
                else:
                    b["entries"][at] = new
                if kind == "more" and entry is None and value:  # what they cost is an expense like any other
                    b["entries"].append({"id": rules.new_id(), "date": state["date"], "kind": "spent", "item": (what or "Goods").capitalize(), "amount": value})
            try:
                if await self.change(put, book["id"]):
                    self.day_used = (state["date"], time.monotonic())
                    await self._done("Saved.")
            finally:
                busy["v"] = False

        async def delete(e):
            await self._take_out(entry)
        self._window(title, kids, keep, delete if entry else None, below=[wrong])

    # ==================================================================
    # THE BOOKS: A NEW ONE, CHANGE ONE, CHOOSE ONE, DELETE ONE
    # ==================================================================
    def open_form(self, book=None):
        kit, old = self.kit, book or {}
        with countries.using(old.get("currency") or countries.money().code):
            sign, sample = countries.money().front.strip("\u00a0"), countries.example(600_000)
        name = kit.dlg_field(value=old.get("name", ""), hint_text="e.g. Broilers", max_length=40, capitalization=ft.TextCapitalization.SENTENCES)
        capital = kit.dlg_field(value=kit.plain_number(old.get("capital")), hint_text=f"e.g. {sample:,}", keyboard_type=ft.KeyboardType.NUMBER, max_length=15)
        count = kit.dlg_field(value=str(old["count"]) if old.get("count") else "", hint_text="e.g. 100", keyboard_type=ft.KeyboardType.NUMBER, max_length=9)
        what = kit.dlg_field(value=old.get("what", ""), hint_text="e.g. birds", max_length=24)
        state, busy, wrong = {"date": old.get("start") or datetime.date.today().isoformat()}, {"v": False}, ft.Text("", color="red", size=13, visible=False)

        async def use(word):
            what.value = word
            kit.redraw()

        def complain(words):
            wrong.value, wrong.visible = words, True
            kit.redraw()

        async def keep(e):
            if busy["v"]:
                return
            title, n, value = " ".join((name.value or "").split()), self._number_in(count, whole=True), self._number_in(capital)
            if not title:
                return complain("Give the book a name.")
            if (capital.value or "").strip(" 0") and value is None:
                return complain(self._why(capital, "Enter the capital as a number."))
            if (count.value or "").strip(" 0") and n is None:
                return complain(self._why(count, "Enter how many you begin with, as a whole number."))
            word = rules.many_of(what.value)
            if n and not word:
                return complain("Of what? For example birds, or bags.")
            busy["v"] = True
            fields = {"name": title, "capital": value or 0.0, "count": n or 0, "what": word, "start": state["date"]}
            try:
                if book is None:
                    kit.page.pop_dialog()
                    await self.add_book(rules.clean({"id": rules.new_id(), "entries": [], "currency": countries.money().code, **fields}))
                    return

                def put(b):
                    b.update(fields)
                    b.pop("example", None)  # changed: it is yours now
                if await self.change(put, book["id"]):
                    await self._done("Saved.")
            finally:
                busy["v"] = False
        self._window("Change this book" if book else "A new book", [
            kit.field_with_caption("What is it for?", name, on_white=True),
            kit.field_with_caption(f"Your capital, or target ({sign})", capital, on_white=True),
            ft.Row([ft.Container(kit.field_with_caption("How many?", count, on_white=True), expand=4), ft.Container(kit.field_with_caption("Of what?", what, on_white=True), expand=5)], spacing=10),
            self._chips(rules.OFTEN, use),
            kit.field_with_caption("When did you begin?", self._day_button(state), on_white=True),
            ft.Text("No capital, or nothing to count? Leave it empty.", size=12, color="#666666")], keep, word="Save" if book else "Start", below=[wrong])

    async def add_book(self, book):
        if await self.change_list(lambda books: books.append(book)):
            await self.open_book(book["id"])
            await self.kit.refresh_open_page()

    def choose_book(self, e=None):
        kit = self.kit

        def opener(book):
            async def go(e):
                await self.open_book(book["id"])
                await kit.refresh_open_page()
            return go
        rows = [kit.make_option_row(ft.Icons.CHECK_CIRCLE_ROUNDED if b["id"] == self.open_id else ft.Icons.MENU_BOOK_ROUNDED, b["name"], "#2E8B57" if b["id"] == self.open_id else "#8E24AA", opener(b)) for b in reversed(self.books)]
        kit.show_menu_dialog("Your cash books", rows + [kit.make_option_row(ft.Icons.ADD_CIRCLE_ROUNDED, "New book", "#1E88E5", lambda e: self.open_form())])
        kit.redraw()

    def open_options(self, e=None):
        kit, book = self.kit, self.book
        if book is None:
            return

        async def home(e):
            def turn(b):
                b["off_home"] = not b.get("off_home")
            if await self.change(turn, book["id"]):
                await kit.refresh_open_page()
                kit.snack("Home no longer shows this book." if self.book.get("off_home") else "Home shows this book.")
        kit.show_menu_dialog(book["name"], [
            kit.make_option_row(ft.Icons.EDIT_ROUNDED, "Change this book", "#1E88E5", lambda e: self.open_form(self.book)),
            kit.make_option_row(ft.Icons.IOS_SHARE_ROUNDED, "Share this book", "#8E24AA", self.open_share),
            *([] if book.get("example") else [kit.make_option_row(ft.Icons.HOME_ROUNDED, "Show it on Home" if book.get("off_home") else "Take it off Home", "#EF6C00", home)]),
            kit.make_option_row(ft.Icons.ADD_CIRCLE_ROUNDED, "New book", "#2E8B57", lambda e: self.open_form()),
            kit.make_option_row(ft.Icons.DELETE_ROUNDED, "Delete this book", "#C62828", lambda e: self.ask_delete(self.book))])
        kit.redraw()

    def ask_delete(self, book):
        kit, n = self.kit, len(book["entries"])

        async def yes(e):
            kit.page.pop_dialog()
            await self.delete_book(book)
        kit.show_dialog(ft.AlertDialog(
            modal=True, bgcolor="#FFFFFF", title=ft.Text("Delete this book?", color=PURPLE, weight=BOLD),
            content=ft.Text(f"“{book['name']}” with its {n} line{'s' if n != 1 else ''}.", color=DARK, size=14),
            actions=[ft.TextButton("Cancel", on_click=lambda e: kit.page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE)), ft.ElevatedButton("Delete", on_click=yes, style=ft.ButtonStyle(bgcolor="#C62828", color="white"))],
            actions_alignment=ft.MainAxisAlignment.END))
        kit.redraw()

    async def delete_book(self, book):
        kit, where = self.kit, {}

        def out(books):
            where["at"] = next((n for n, b in enumerate(books) if b["id"] == book["id"]), None)
            if where["at"] is not None:
                where["it"] = books.pop(where["at"])
        if not await self.change_list(out) or "it" not in where:
            return
        await self.open_book(self.books[-1]["id"] if self.books else None)
        await kit.refresh_open_page()
        if where["it"].get("example"):
            return

        async def undo():
            if await self.change_list(lambda books: books.insert(min(where["at"], len(books)), where["it"])):
                await self.open_book(where["it"]["id"])
                await kit.refresh_if_open("Cash Book")
        kit.undo_snack(f"“{book['name']}” is deleted.", undo, seconds=8)

    # ==================================================================
    # ON HOME
    # ==================================================================
    async def strip(self, mask):
        """One line for the book that is open. None when there is none, or when it is not wanted there."""
        await self.load()
        kit, book = self.kit, self.book
        if book is None or book.get("example") or book.get("off_home"):
            return None
        with countries.using(book["currency"]):
            f = rules.add_up(book)
            one = rules.one_of(book["what"]) or "one"
            words = [f"{said_cost(f['cost'])} for one {one}".replace("one one", "one") if f["cost"] else f"{said(f['spent'])} spent"] + ([f"{said(f['left'])} left" if f["left"] >= 0 else f"{said(-f['left'])} over your capital"] if f["has_capital"] else [])
            low = mask(", ".join(words))

        async def there(e):
            await kit.open_page("Cash Book")

        async def add(e):
            await kit.open_page("Cash Book")
            self.open_expense()
        return kit.card(ft.Row([ft.Container(ft.Icon(ft.Icons.MENU_BOOK_ROUNDED, size=20, color=GOLD), width=40, height=40, border_radius=12, bgcolor=faint(0.16, GOLD), alignment=CENTRE),
                                ft.Column([ft.Text(book["name"], size=15, color="white", weight=BOLD, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS), ft.Text(low, size=12, color=SOFT)], spacing=0, tight=True, expand=True),
                                ft.IconButton(ft.Icons.ADD_CIRCLE_ROUNDED, icon_color=GOLD, icon_size=30, on_click=add, tooltip="Add an expense to the cash book")], spacing=10),
                        on_click=there, ink=True, border_radius=20, padding=ft.Padding(left=12, right=4, top=7, bottom=7), tooltip="Petty Cash Book")

    # ==================================================================
    # FOR BUSINESS PARTNERS: A PICTURE, A PDF, AN EXCEL FILE
    # ==================================================================
    def open_share(self, e=None):
        kit, book = self.kit, self.book
        if book is None:
            return

        def then(what):
            async def go(e):
                kit.page.pop_dialog()
                await what()
            return go
        kit.show_dialog(ft.AlertDialog(scrollable=True, modal=True, bgcolor="#FFFFFF", title=ft.Text("Share this book", color=PURPLE, weight=BOLD), content=ft.Container(ft.Column([
            kit.choice_row(ft.Icons.IMAGE_ROUNDED, "#8E24AA", "As a picture", "For WhatsApp: how things stand", then(self.share_picture)),
            kit.choice_row(ft.Icons.PICTURE_AS_PDF_ROUNDED, "#C62828", "As a PDF", "Every line, ready to print", then(self.share_pdf)),
            kit.choice_row(ft.Icons.TABLE_CHART_ROUNDED, "#2E8B57", "As an Excel file", "Every line, to go on working with", then(self.share_excel))], spacing=10, tight=True), width=300),
            actions=[ft.TextButton("Cancel", on_click=lambda e: kit.page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE))], actions_alignment=ft.MainAxisAlignment.END))
        kit.redraw()

    async def share_pdf(self):
        kit, book = self.kit, self.book
        try:
            await kit.pdf_ready()
            data = await asyncio.to_thread(rules.pdf, book, kit.make_pdf, kit.pdf_text, APP_NAME)
        except Exception as ex:
            kit.problem("Cash book as a PDF", ex)
            kit.snack("The PDF could not be made. Please try it once more.", color="#C62828", seconds=4)
            return
        self._file_ready(data, rules.file_name(book, "pdf"), "application/pdf", ft.Icons.PICTURE_AS_PDF_ROUNDED, "#C62828")

    async def share_excel(self):
        kit, book = self.kit, self.book
        try:
            data = await asyncio.to_thread(rules.workbook, book, APP_NAME)
        except Exception as ex:
            kit.problem("Cash book as an Excel file", ex)
            kit.snack("The Excel file could not be made. Please try it once more.", color="#C62828", seconds=4)
            return
        self._file_ready(data, rules.file_name(book, "xlsx"), XLSX, ft.Icons.TABLE_CHART_ROUNDED, "#2E8B57")

    def _file_ready(self, data, name, mime, icon, colour):
        """The file is made: send it, or keep it on this phone. (A browser only opens its share list right after a tap, so the
        file has to be there before.)"""
        kit, note = self.kit, ft.Text("", size=12, color=DARK)

        async def save(e=None):
            try:
                path = await kit.save_file(dialog_title="Save the file", file_name=name, file_type=ft.FilePickerFileType.CUSTOM, allowed_extensions=[name.rsplit(".", 1)[-1]], src_bytes=data)
                note.value = "Saved on this phone." if path or kit.page.web and path is None else "Not saved."
            except Exception as ex:
                kit.problem("Saving the cash book", ex)
                note.value = "It could not be saved. Please try it once more."
            kit.redraw()

        async def share(e):
            if not await kit.share_file(data, name, mime):
                await save()  # no share list on this device
        kit.show_dialog(ft.AlertDialog(
            modal=True, bgcolor="#FFFFFF", title=ft.Text("Your file is ready", color=PURPLE, weight=BOLD),
            content=ft.Container(ft.Column([ft.Row([ft.Icon(icon, color=colour, size=30), ft.Text(name, size=14, color=PURPLE, weight=BOLD, expand=True)], spacing=10), note], spacing=8, tight=True), width=300),
            actions=[ft.TextButton("Close", on_click=lambda e: kit.page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE)), ft.TextButton("Save", on_click=save, style=ft.ButtonStyle(color=PURPLE)),
                     ft.ElevatedButton(content=ft.Row([ft.Icon(ft.Icons.IOS_SHARE_ROUNDED, color="white", size=16), ft.Text("Share", color="white", weight=BOLD)], spacing=6, tight=True), on_click=share, style=ft.ButtonStyle(bgcolor="#2E8B57"))],
            actions_alignment=ft.MainAxisAlignment.END))
        kit.redraw()

    async def share_picture(self):
        """How things stand, and the book under it: every line of a short one, one line for each day of a long one."""
        kit, book = self.kit, self.book
        code, big, today = book["currency"], kit.letters(), rules.written_day(datetime.date.today().isoformat())
        with countries.using(code):
            f = rules.add_up(book)
            every = rules.lines(book, f, said)
            short = len(every) + len(f["days"]) <= 30
            if not short:
                every = [n for n in every if n["style"] == "total"]
                every, left_out = every[-14:], len(every) - 14
            heads = (["Qty"] if f["counts"] else []) + (["Capital"] if f["has_capital"] else []) + ["Expenses"] + (["Cost"] if f["counts"] else [])

            def cells(n):
                return (["" if n["count"] is None else f"{n['count']:,}"] if f["counts"] else []) + (["" if n["capital"] is None else rules.number(n["capital"], code)] if f["has_capital"] else []) \
                    + ["" if n["amount"] is None else rules.number(n["amount"], code)] + (["" if n["cost"] is None else rules.number(rules.cost_of(n["cost"]), code)] if f["counts"] else [])
            table = [cells(n) for n in every]
            size, widths = self._fit_picture(table, heads, 264 - 14)

            def line(words, figures, colour="white", weight=None, last=None):
                return ft.Row([ft.Text(words, size=size / big, color=colour, weight=weight, expand=True, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS)]
                              + [ft.Container(ft.Text(c, size=size / big, color=last if last and k == len(figures) - 1 else colour, weight=weight, max_lines=1, text_align=ft.TextAlign.RIGHT), width=widths[k], alignment=ft.Alignment(1, 0)) for k, c in enumerate(figures)], spacing=5)
            rows = [ft.Container(line("Items" if short else "Day", heads, SOFT, BOLD), padding=ft.Padding(left=3, right=3, top=0, bottom=0))]
            if not short and left_out > 0:
                rows.append(ft.Container(ft.Text(f"The last {len(every)} days", size=(size - 1) / big, color=SOFT), padding=ft.Padding(left=3, right=3, top=0, bottom=0)))
            for n, figures in zip(every, table):
                if short and n["first"]:
                    rows.append(ft.Text(rules.written_day(n["date"]), size=size / big, color=GOLD, weight=BOLD))
                if n["style"] == "total":
                    d = rules.day(n["date"])
                    rows.append(ft.Container(line("Total so far" if short else f"{d.day} {d.strftime('%b')}", figures, weight=BOLD, last=GOLD if f["counts"] else None), bgcolor=faint(0.12), border_radius=5, padding=ft.Padding(left=3, right=3, top=2, bottom=2)))
                else:
                    rows.append(ft.Container(line(n["item"], figures, weight=BOLD if n["style"] == "start" else None), padding=ft.Padding(left=3, right=3, top=0, bottom=0)))
            facts = [(label, said(value) if is_money else value) for label, value, is_money in rules.summary(book, f)]
            head = facts.pop(next((k for k, (label, _v) in enumerate(facts) if label.startswith("Cost of one")), 0))
            children = [kit.brand_header("Petty Cash Book"), ft.Text(book["name"], color="white", size=20 / big, weight=BOLD, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS),
                        ft.Column([ft.Text(head[0], color=SOFT, size=12 / big), ft.Text(head[1], color=GOLD, size=28 / big, weight=BOLD)], spacing=0, tight=True)] \
                + [ft.Row([ft.Text(a, color=SOFT, size=12.5 / big, expand=True), ft.Text(b, color="white", size=12.5 / big, weight=BOLD)], spacing=8) for a, b in facts] \
                + [ft.Container(ft.Column(rows, spacing=3, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH), padding=7, border_radius=12, bgcolor=faint(0.14)), ft.Text(f"{today}, from the {APP_NAME} app", color=SOFT, size=10 / big)]
            plain = [(APP_NAME, "brand"), ("Petty Cash Book", "sub"), ("", "gap"), (book["name"], "title"), (head[0], "soft"), (head[1], "big"), ("", "gap")] + [(a, b, "text") for a, b in facts] + [("", "gap")]
            for d in f["days"][-14:]:
                plain.append((rules.written_day(d["date"]), said(d["spent"]) + (f", {said_cost(d['cost'])} each" if d["cost"] is not None else ""), "text"))
            plain += [("", "gap"), (f"{today}, from the {APP_NAME} app", "soft")]
            words = f"{book['name']}, {today}\n" + "\n".join(f"{a}: {b}" for a, b in [head] + facts)
        kit.open_share_card("Share this book", kit.share_card_shell(children), rules.file_name(book, "x")[:-2], share_text=words, copy_text=words, plain_lines=plain)

    def _fit_picture(self, rows, heads, room):
        def wide(text, size):
            return sum(0.29 if c in ",. " else 0.35 if c == "-" else 0.59 for c in text) * size
        for size in (11, 10, 9, 8, 7):
            widths = [max([wide(h, size) * 1.04] + [wide(r[n], size) for r in rows]) + 2 for n, h in enumerate(heads)]
            if room - sum(widths) - 5 * len(heads) >= 6.2 * size:
                break
        return size, widths
