"""The page "Today's rates", its small card on Home, and the picture to share. The rules are in rates.py; main.py hands
over what is needed of the app itself (kit)."""
import asyncio
import datetime
import json
import time

import flet as ft

import countries
import rates
from brand import APP_NAME

GOLD, INK, SOFT, SKY = "#FFD54F", "#2A0845", "#D9CFE6", "#80D8FF"
PURPLE, DARK = "#4B0082", "#222222"  # on the white pop-ups; at night main.py turns them light
UP, DOWN = "#FFB74D", "#5DE88C"
CENTRE = ft.Alignment(0, 0)


def flag_of(code, size=22):
    """The flag of the money's country; money of many countries (FCFA) has a coin."""
    land = code[:2]
    if land == "EU" or land in countries.COUNTRIES and countries.COUNTRIES[land][1] == code:
        return ft.Text(countries.flag(land), size=size)
    return ft.Icon(ft.Icons.PAID_ROUNDED, size=size, color=GOLD)


def arrow_of(moved, size):
    return ft.Icon(ft.Icons.ARROW_DROP_UP_ROUNDED if moved > 0 else ft.Icons.ARROW_DROP_DOWN_ROUNDED, size=size, color=UP if moved > 0 else DOWN)


def name_of(code):
    return countries.CURRENCIES[code][0]


class Rates:
    def __init__(self, kit):
        self.kit = kit
        self.body = ft.Column([], spacing=12, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        self.kept, self.history, self.mine, self.on_home = None, {}, [], True
        self.pair, self.amount = None, "1"
        self.editing, self.asking, self.failed_at = False, False, 0.0
        self.real, self.gave, self.got = False, "", ""  # the rate you really got: open?, and its two amounts
        self.real_each = ft.Text("", size=19, color="white", weight=ft.FontWeight.W_800, text_align=ft.TextAlign.CENTER)
        self.real_words = ft.Text("", size=14, color=SOFT, weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER)
        self.real_note = ft.Text("", size=12, color=SOFT, text_align=ft.TextAlign.CENTER)
        self.answer = ft.Text("", size=30, color=GOLD, weight=ft.FontWeight.W_900, text_align=ft.TextAlign.CENTER)
        self.answer_top = ft.Text("", size=13, color=SOFT, text_align=ft.TextAlign.CENTER)
        self.answer_low = ft.Text("", size=12, color=SOFT, text_align=ft.TextAlign.CENTER)

    # ==================================================================
    # KEEPING AND ASKING
    # ==================================================================
    async def load(self):
        prefs, own = self.kit.prefs, countries.money().code
        self.kept = rates.sound(await prefs.get("rates_now"))
        try:
            self.history = json.loads(await prefs.get("rates_days") or "{}")
        except (TypeError, ValueError):
            self.history = {}
        if not isinstance(self.history, dict):
            self.history = {}
        self.mine = rates.favourites(await prefs.get("rates_mine"), own)
        # At home in dollars, euros or pounds hardly anybody asks for the rate of the day.
        self.on_home = {"on": True, "off": False}.get(await prefs.get("rates_on_home"), own not in ("USD", "EUR", "GBP"))
        if self.pair is None or own not in self.pair:
            self.pair = (self.mine[0], own)

    async def look_for_new(self, at_once=False):
        """Once a day, when there is internet. at_once: somebody asked for it."""
        now = time.time()
        if self.asking or not at_once and (not rates.due(self.kept, now) or now - self.failed_at < 900):
            return
        self.asking = True
        try:
            got = await asyncio.to_thread(rates.newest, now)
            if got is None:
                self.failed_at = time.time()
                if at_once:
                    self.kit.snack("No new rates just now. Is there internet?", color="#C62828")
                return
            self.kept = got
            self.history = rates.remember(self.history, got, set(self.mine) | set(rates.FAVOURITES) | {countries.money().code})
            await self.kit.prefs.set("rates_now", json.dumps({**got, "rates": {c: float(f"{v:.8g}") for c, v in got["rates"].items()}}, separators=(",", ":")))
            await self.kit.prefs.set("rates_days", json.dumps(self.history, separators=(",", ":")))
            if at_once:
                self.kit.snack("These are the newest rates.", color="#2E8B57")
        finally:
            self.asking = False
        await self.kit.refresh_if_open("Rates", "Home")

    async def save_list(self):
        await self.kit.prefs.set("rates_mine", json.dumps(self.mine))
        await self.kit.refresh_open_page()

    # ==================================================================
    # ON HOME
    # ==================================================================
    async def strip(self):
        """Three rates in one line. None when they are not wanted, or not there yet."""
        await self.load()
        own = countries.money().code
        if not self.on_home or self.kept is None or own not in self.kept["rates"]:
            return None

        async def there(e):
            await self.kit.open_page("Rates")

        def one(code):
            worth, moved = rates.worth(self.kept["rates"], code, own), rates.change(self.history, self.kept["day"], code, own)
            arrow = [] if not moved or abs(moved[1]) < worth * 0.0005 else [arrow_of(moved[1], 16)]
            return ft.Column([ft.Row([flag_of(code, 13), ft.Text(f"1 {code}", size=11, color=SOFT, weight=ft.FontWeight.BOLD)], spacing=4, tight=True, alignment=ft.MainAxisAlignment.CENTER),
                              ft.Row([ft.Text(rates.number(worth), size=15, color="white", weight=ft.FontWeight.W_800, max_lines=1)] + arrow, spacing=0, tight=True, alignment=ft.MainAxisAlignment.CENTER)],
                             spacing=0, tight=True, expand=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER)
        shown = [c for c in self.mine if c in self.kept["rates"]][:3]
        if not shown:
            return None
        return self.kit.card(ft.Row([one(c) for c in shown] + [ft.Icon(ft.Icons.CHEVRON_RIGHT_ROUNDED, color=SOFT, size=20)], spacing=2), on_click=there, ink=True, border_radius=20,
                             padding=ft.Padding(left=8, right=8, top=9, bottom=9), tooltip="Today's rates")

    # ==================================================================
    # THE PAGE
    # ==================================================================
    async def refresh(self):
        await self.load()
        kit, own, today = self.kit, countries.money().code, datetime.date.today()
        if self.kept is None:
            self.body.controls = [kit.panel([
                ft.Row([ft.Icon(ft.Icons.CURRENCY_EXCHANGE_ROUNDED, size=46, color=GOLD)], alignment=ft.MainAxisAlignment.CENTER),
                ft.Text("No rates yet", size=18, color="white", weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER),
                ft.Text("They come once a day, when your phone has internet. After that the page works without internet too.", size=13, color=SOFT, text_align=ft.TextAlign.CENTER),
                kit.wide_button("Get them now", ft.Icons.REFRESH_ROUNDED, "#2E8B57", self._now)], spacing=12)]
            asyncio.create_task(self.look_for_new())
            return
        self.body.controls = [self._converter(own), self._really(), self._list(own, today), self._foot(today)]
        self._count()
        self._count_really()
        if rates.due(self.kept, time.time()):
            asyncio.create_task(self.look_for_new())

    async def _now(self, e):
        await self.look_for_new(at_once=True)

    def _count(self):
        """The answer of the converter."""
        a, b = self.pair
        amount, worth = self.kit.to_number(self.amount), rates.worth(self.kept["rates"], a, b)
        if worth is None:
            missing = a if a not in self.kept["rates"] else b
            self.answer_top.value, self.answer.value, self.answer_low.value = "", "–", f"There is no rate for the {name_of(missing)} today."
            return
        self.answer_top.value = f"{rates.written(amount, a) if amount != int(amount) or countries.CURRENCIES[a][2] == 0 else rates.written(amount, a).replace('.00', '')} is"
        self.answer.value = rates.written(amount * worth, b)
        self.answer.size = 30 if len(self.answer.value) < 15 else 22 if len(self.answer.value) < 21 else 17
        low = a if worth >= 1 else b  # 1 US dollar = 1,366.02 tells more than 1 naira = 0.00073
        self.answer_low.value = f"1 {name_of(low)} = {rates.written(rates.worth(self.kept['rates'], low, b if low == a else a), b if low == a else a)}"

    def _converter(self, own):
        kit = self.kit

        def typed(e):
            self.amount = e.control.value or "0"
            self._count()
            kit.redraw()

        async def turn(e):
            self.pair = self.pair[::-1]
            await kit.refresh_open_page()

        def chip(which):
            code = self.pair[which]

            def choose(e):
                self._choose("From" if which == 0 else "To", lambda c: self._set(which, c))
            return ft.Container(ft.Row([flag_of(code, 20), ft.Text(code, size=15, color="white", weight=ft.FontWeight.W_800), ft.Icon(ft.Icons.ARROW_DROP_DOWN_ROUNDED, color=GOLD, size=22)], spacing=5, tight=True, alignment=ft.MainAxisAlignment.CENTER),
                                expand=True, height=46, border_radius=14, on_click=choose, ink=True, bgcolor=ft.Colors.with_opacity(0.12, ft.Colors.WHITE), alignment=CENTRE, tooltip=name_of(code))
        field = kit.page_field(value=self.amount, on_change=typed, keyboard_type=ft.KeyboardType.NUMBER, text_align=ft.TextAlign.CENTER, max_length=15, counter="", hint_text="Amount")
        return kit.panel([
            field,
            ft.Row([chip(0), ft.IconButton(ft.Icons.SWAP_HORIZ_ROUNDED, icon_color=GOLD, icon_size=26, on_click=turn, tooltip="Turn around"), chip(1)], spacing=6),
            ft.Column([self.answer_top, self.answer, self.answer_low], spacing=1, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)], spacing=12)

    # ------------------------------------------------------------------ the rate you really got
    def _really(self):
        """Changed money, or got some from abroad: what was the rate, and how much did it cost?"""
        kit, (a, b) = self.kit, self.pair

        async def turn(e):
            self.real = not self.real
            await kit.refresh_open_page()
        head = kit.nav_row(ft.Icons.FACT_CHECK_ROUNDED, "#B39DDB", "The rate you really got", "" if self.real else "You changed money, or got some from abroad?", turn, ft.Icon(ft.Icons.EXPAND_LESS_ROUNDED if self.real else ft.Icons.EXPAND_MORE_ROUNDED, color=SOFT, size=24))
        if not self.real:
            return kit.panel([head], spacing=0)

        def box(words, which):
            def typed(e):
                setattr(self, which, e.control.value or "")
                self._count_really()
                kit.redraw()
            return ft.Column([ft.Text(words, size=13, color=GOLD, weight=ft.FontWeight.BOLD), kit.page_field(value=getattr(self, which), on_change=typed, keyboard_type=ft.KeyboardType.NUMBER, max_length=15, counter="", hint_text="0")], spacing=5, tight=True, expand=True)
        return kit.panel([head, ft.Row([box(f"I gave, in {a}", "gave"), box(f"I got, in {b}", "got")], spacing=10),
                          ft.Column([self.real_each, self.real_words, self.real_note], spacing=3, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)], spacing=10)

    def _count_really(self):
        a, b = self.pair
        gave, got = self.kit.to_number(self.gave), self.kit.to_number(self.got)
        r = rates.really(self.kept["rates"], a, b, gave, got)
        self.real_each.value, self.real_words.value, self.real_words.color = "", "", SOFT
        self.real_each.visible = self.real_words.visible = r is not None
        if r is None:
            self.real_note.value = "There is no rate for these two today." if rates.worth(self.kept["rates"], a, b) is None else "Type both amounts. Other currencies: choose them at the top."
            return
        each = lambda v: rates.written(v, r["in"])
        self.real_each.value = f"{each(r['each'])} for 1 {name_of(r['way'])}"
        self.real_note.value = f"The official middle rate is {each(r['today'])}."
        if abs(r["percent"]) >= 60:
            self.real_words.value, self.real_words.color = "That is far from the rate. Is each amount in the right box?", UP
        elif abs(r["percent"]) < 0.25:
            self.real_words.value, self.real_words.color = "That is the rate of the day. Well done!", DOWN
        elif r["percent"] < 0:
            self.real_words.value, self.real_words.color = f"{rates.written(r['less'], b)} less than at the official rate: {-r['percent']:.1f}%", SOFT if r["percent"] > -2 else UP
        else:
            self.real_words.value, self.real_words.color = f"{rates.written(-r['less'], b)} more than at the official rate: {r['percent']:.1f}%", DOWN

    async def _set(self, which, code):
        a, b = self.pair
        if code == (b if which == 0 else a):
            self.pair = (b, a)
        else:
            self.pair = (code, b) if which == 0 else (a, code)
        await self.kit.refresh_open_page()

    def _list(self, own, today):
        kit = self.kit

        def row(code):
            worth, moved = rates.worth(self.kept["rates"], code, own), rates.change(self.history, self.kept["day"], code, own)
            low = worth is not None and worth < 1  # 1 FCFA is 2.34 naira, but 1 naira is 0.43 FCFA: always the readable way round
            words, turned = (name_of(code), False) if not low else (name_of(code), True)
            if worth is None:
                value, under = "–", "no rate today"
            elif turned:
                value, under = rates.written(1 / worth, code), f"for 1 {name_of(own)}"
            else:
                value, under = rates.written(worth, own), f"for 1 {code}"
            note = None
            if moved and worth and not turned and abs(moved[1]) >= worth * 0.0005:
                note = ft.Row([arrow_of(moved[1], 17), ft.Text(f"{rates.number(abs(moved[1]))} since {rates.day_words(moved[0], today)}", size=11, color=UP if moved[1] > 0 else DOWN)], spacing=0, tight=True)

            async def use(e):
                self.pair = (code, own)
                await kit.refresh_open_page()

            async def drop(e):
                self.mine = [c for c in self.mine if c != code]
                await self.save_list()
            end = ft.IconButton(ft.Icons.REMOVE_CIRCLE_ROUNDED, icon_color="#FF8A80", icon_size=22, on_click=drop, tooltip=f"Take {code} off the list") if self.editing else None
            return ft.Container(ft.Row([ft.Container(flag_of(code, 24), width=34, alignment=CENTRE),
                                        ft.Column([ft.Text(words[:1].upper() + words[1:], size=15, color="white", weight=ft.FontWeight.BOLD), ft.Text(under, size=12, color=SOFT)], spacing=0, tight=True, expand=True),
                                        ft.Column([ft.Text(value, size=16, color=GOLD, weight=ft.FontWeight.W_800)] + ([note] if note else []), spacing=0, tight=True, horizontal_alignment=ft.CrossAxisAlignment.END)]
                                       + ([end] if end else []), spacing=10), on_click=None if self.editing else use, ink=not self.editing, border_radius=12, padding=ft.Padding(left=2, right=2, top=6, bottom=6))

        async def edit(e):
            self.editing = not self.editing
            await kit.refresh_open_page()

        def add(e):
            async def put(code):
                if code != own and code not in self.mine:
                    self.mine.append(code)
                    await self.save_list()
            self._choose("Add to your list", put, without=set(self.mine) | {own})
        head = ft.Row([ft.Text(f"In {name_of(own)}", size=16, color="white", weight=ft.FontWeight.W_800, expand=True),
                       ft.TextButton("Done" if self.editing else "Change", on_click=edit, style=ft.ButtonStyle(color=GOLD))], vertical_alignment=ft.CrossAxisAlignment.CENTER)
        return kit.panel([head] + [row(c) for c in self.mine] + [ft.TextButton(content=ft.Row([ft.Icon(ft.Icons.ADD_ROUNDED, color=GOLD, size=20), ft.Text("Add a currency", color=GOLD, weight=ft.FontWeight.BOLD)], tight=True, spacing=6), on_click=add)], spacing=4)

    def _foot(self, today):
        kit = self.kit

        async def on_home(e):
            self.on_home = bool(e.control.value)
            await kit.prefs.set("rates_on_home", "on" if self.on_home else "off")

        async def share(e):
            self._share(today)
        source, address = rates.SOURCES.get(self.kept["by"], rates.SOURCES[2])

        async def source_page(e):
            await kit.open_link(address)
        about = f"The rates of {rates.day_words(self.kept['day'], today)}. These are the official middle rates: a bank or somebody on the street gives another price."
        return kit.panel([
            kit.wide_button("Share today's rates", ft.Icons.IOS_SHARE_ROUNDED, "#8E24AA", share),
            ft.Row([ft.Column([ft.Text("Show them on Home", size=14, color="white", weight=ft.FontWeight.BOLD), ft.Text("Three rates in one line", size=12, color=SOFT)], spacing=0, tight=True, expand=True), ft.Switch(value=self.on_home, on_change=on_home, active_color="#43A047")]),
            ft.Text(about, size=12, color=SOFT),
            ft.Row([ft.TextButton(source, on_click=source_page, style=ft.ButtonStyle(color=SKY)),
                    ft.TextButton("Look for newer ones", on_click=self._now, style=ft.ButtonStyle(color=GOLD))], alignment=ft.MainAxisAlignment.SPACE_BETWEEN, wrap=True)], spacing=10)

    def _share(self, today):
        kit, own = self.kit, countries.money().code
        shown = [c for c in self.mine if rates.worth(self.kept["rates"], c, own)][:7]
        day = datetime.date.fromisoformat(self.kept["day"])
        when = f"{day.day} {day.strftime('%B %Y')}"

        def pair(c):
            worth = rates.worth(self.kept["rates"], c, own)
            return (f"1 {name_of(c)}", rates.written(worth, own)) if worth >= 1 else (f"1 {name_of(own)}", rates.written(1 / worth, c))
        lines = [pair(c) for c in shown]
        about = f"Official middle rates of {when}." + (f" {rates.SOURCES[1][0]}." if self.kept["by"] == 1 else "")
        card = kit.share_card_shell([kit.brand_header("Today's rates"), ft.Text(when, size=13, color=GOLD, weight=ft.FontWeight.BOLD)]
                                    + [kit.share_line(a, b, "white", 15) for a, b in lines] + [ft.Text(f"{about} From the {APP_NAME} app.", size=10, color=SOFT)])
        plain = [(APP_NAME, "brand"), ("Today's rates", "sub"), ("", "gap"), (when, "gold")] + [(a, b, "text") for a, b in lines] + [("", "gap"), (about, "soft"), (f"From the {APP_NAME} app", "soft")]
        words = f"Today's rates, {when}\n" + "\n".join(f"{a} = {b}" for a, b in lines)
        kit.open_share_card("Share today's rates", card, f"Rates_{self.kept['day']}", share_text=words.replace("\u00a0", " "), copy_text=words.replace("\u00a0", " "), plain_lines=plain)

    # ------------------------------------------------------------------ choosing a currency
    def _choose(self, title, then, without=()):
        """All currencies in a list; typing makes it shorter."""
        kit = self.kit
        rows = ft.ListView([], spacing=0, expand=True, padding=0)

        def pick(code):
            async def go(e):
                kit.page.pop_dialog()
                await then(code)
            return go

        def fill(words=""):
            found = [c for c in countries.find_currencies(words) if c not in without and (self.kept is None or c in self.kept["rates"])]
            if not words:
                first = [c for c in ("USD", "EUR", "GBP", countries.money().code, *rates.FAVOURITES) if c in found]
                found = list(dict.fromkeys(first + found))
            rows.controls = [ft.Container(ft.Row([ft.Container(flag_of(c, 20), width=30, alignment=CENTRE), ft.Text(name_of(c)[:1].upper() + name_of(c)[1:], size=14, color=DARK, expand=True, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                                                  ft.Text(c, size=13, color=PURPLE, weight=ft.FontWeight.BOLD)], spacing=8), on_click=pick(c), ink=True, padding=ft.Padding(left=2, right=6, top=9, bottom=9)) for c in found[:170]] \
                or [ft.Text("No currency with that name.", size=13, color=DARK)]

        def typed(e):
            fill(e.control.value or "")
            kit.redraw()
        fill()
        kit.show_dialog(ft.AlertDialog(
            modal=True, bgcolor="#FFFFFF", title=ft.Text(title, color=PURPLE, weight=ft.FontWeight.BOLD),
            content=ft.Container(ft.Column([kit.dlg_field(hint_text="Search", on_change=typed, max_length=30, counter=""), ft.Container(rows, expand=True)], spacing=8), width=300, height=360),
            actions=[ft.TextButton("Cancel", on_click=lambda e: kit.page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE))], actions_alignment=ft.MainAxisAlignment.END))
