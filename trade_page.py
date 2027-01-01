"""The pages for traders: how large a trade may be, the journal (it fills itself from MT5), EAs and strategies, the money
with a broker, the market clock and the big news, and the link to MT5. The rules are in forex.py and mt5_link.py; main.py
hands over what is needed of the app itself (kit).

Who doesn't trade can turn it off. Nothing here trades, and nothing gives advice."""
import asyncio
import datetime
import json
import time

import flet as ft

import countries
import forex
import live_ajo
import mt5_link
import rates

GOLD, INK, SOFT, SKY = "#FFD54F", "#2A0845", "#D9CFE6", "#80D8FF"
GREEN, RED, ORANGE = "#5DE88C", "#FF8A80", "#FFB74D"
PURPLE, DARK, GREY = "#4B0082", "#222222", "#666666"  # on the white windows; at night main.py turns them light
OK_GREEN, BLUE = "#2E8B57", "#1E88E5"
EDGE = "#8E7CC3"
CENTRE, MIDDLE = ft.Alignment(0, 0), ft.CrossAxisAlignment.CENTER
NAMES = ("Trading", "Lots", "Journal", "Modules", "Module", "Broker", "Market", "MT5")
PERIODS = (("day", "Today"), ("week", "Week"), ("month", "Month"), ("year", "Year"), ("all", "All"))
SPAN = {"day": "Today", "week": "This week", "month": "This month", "year": "This year", "all": "All together"}
ONLY_READS = "The helper in MT5 only reads. It can't trade, and it never asks for your password."
CLOSED_BY = {"sl": "Stop loss", "tp": "Target reached", "robot": "Closed by the EA", "hand": "Closed by hand", "out": "Stopped out: no margin left"}
CALC = {"symbol": "XAUUSD", "account": "USD", "balance": "", "risk": "1", "entry": "", "stop": "", "target": "", "leverage": 500}
LEVERAGES = (50, 100, 200, 500, 1000, 2000)
SHOWN = 25  # so many trades of the list at once
RISK = "The app never trades, and it gives no advice. Trading is risky: many people who trade currencies and gold lose money. Never use money that you need."


def short(value):
    v = abs(value)
    words = f"{v / 1e6:.1f}m" if v >= 999_500 else f"{v / 1e3:.0f}k" if v >= 9_950 else f"{v / 1e3:.1f}k" if v >= 1_000 else f"{v:.0f}" if v >= 10 else f"{v:.1f}".rstrip("0").rstrip(".")
    return ("−" if value < 0 and words != "0" else "") + words


def clock(seconds, day=False):
    t = datetime.datetime.fromtimestamp(seconds)
    words = t.strftime("%I:%M %p").lstrip("0").replace(":00 ", " ")
    if not day:
        return words
    away = (t.date() - datetime.date.today()).days
    return f"at {words}" if away == 0 else f"tomorrow at {words}" if away == 1 else f"on {t.strftime('%A')} at {words}"


def day_words(seconds):
    t, today = datetime.datetime.fromtimestamp(seconds), datetime.date.today()
    away = (today - t.date()).days
    name = "Today" if away == 0 else "Yesterday" if away == 1 else f"{t.day} {t.strftime('%b')}" + (f" {t.year}" if t.year != today.year else "")
    return f"{name}, {t.strftime('%I:%M %p').lstrip('0')}"


class Trading:
    def __init__(self, kit):
        self.kit = kit
        self.on, self.ready = False, False
        self.trades, self.link, self.moves, self.balances, self.days = [], None, [], [], None
        self.set = {}  # limits, chosen account, the last numbers in the calculator, names of strategies ...
        self.chosen, self.reach, self.month, self.day, self.many, self.only = None, "all", None, None, SHOWN, None  # (an EA is judged by all its trades, until you choose another time)
        self.post, self.looking, self.next_look, self.asked_days = None, asyncio.Lock(), 0.0, False
        self.rates, self.hidden, self.run = None, False, None
        self.waiting = None  # the small line "waiting for MT5" on the page of the link

    # ==================================================================
    # KEEPING
    # ==================================================================
    async def load(self):
        prefs = self.kit.prefs

        async def saved(key):
            try:
                return await prefs.get(key)
            except Exception:
                return None
        try:
            got = json.loads(await saved("trading") or "{}")
        except ValueError:
            got = {}
        self.set = got if isinstance(got, dict) else {}
        self.on = self.set.get("on", 1) != 0
        self.hidden = (await saved("hide_amounts")) == "1"
        self.rates = (rates.sound(await saved("rates_now")) or {}).get("rates")
        if not self.on:
            self.ready = True
            return
        text = await saved("trades")
        if text is not getattr(self, "text", 0):
            self.trades, self.text = forex.unpack(text), text
        self.link = mt5_link.sound_link(await saved("trade_link"))
        self.moves, self.balances = forex.sound_moves(await saved("broker_moves")), forex.sound_balances(await saved("broker_balances"))
        try:
            self.days = forex.sound_days({"days": json.loads(await saved("news_days") or "{}").get("days")})
        except (ValueError, AttributeError):
            self.days = None
        self.ready = True

    async def put(self, **more):
        self.set.update(more)
        await self.kit.prefs.set("trading", json.dumps(self.set, ensure_ascii=False, separators=(",", ":")))

    async def keep_trades(self):
        self.text = forex.pack(self.trades)
        await self.kit.prefs.set("trades", self.text)

    async def keep_link(self):
        if self.link:
            await self.kit.prefs.set("trade_link", json.dumps(self.link, ensure_ascii=False, separators=(",", ":")))
        else:
            await self.kit.prefs.remove("trade_link")

    async def turn(self, on):
        if on:
            await self.put(on=1)
        else:
            await self.put(on=0)
        await self.load()
        await self.kit.refresh_open_page()

    # ==================================================================
    # WHAT IS SHOWN
    # ==================================================================
    def accounts(self):
        """{account: (its name, its money, is it a demo?)}: those with trades, and those that MT5 told about."""
        out = {}
        for one in (self.link or {}).get("accounts", {}).values():
            out[one.get("acc")] = (("Demo " if one.get("demo") else f"{str(one.get('srv') or 'MT5').split('-')[0]} ") + f"…{one.get('acc')}", one.get("cur") or "USD", bool(one.get("demo")))
        for acc, cur in forex.accounts_in(self.trades):
            out.setdefault(acc, ("Typed in" if acc == "typed" else f"…{acc}", cur, False))
        return out

    def account(self):
        """(which one, its money)"""
        there = self.accounts()
        acc = self.set.get("acc")
        if acc not in there:
            newest = forex.accounts_in(self.trades)
            acc = newest[0][0] if newest else next(iter(there), "typed")
        return acc, there.get(acc, ("", self.calc()["account"], False))[1]

    @property
    def period(self):
        """The time you chose. Before that: this month, but on the first days of a month there is nothing in it yet."""
        return self.chosen or ("all" if not self.mine("month") and self.mine("all") else "month")

    @period.setter
    def period(self, value):
        self.chosen = value

    def limit_of(self, acc):
        """(the most you want to lose in a day, in a week) on this account; 0: no limit."""
        try:
            day, week = (max(0.0, float(v or 0)) for v in self.set["limits"][acc])
            return day, week
        except (KeyError, TypeError, ValueError):
            return 0.0, 0.0

    def told(self, acc):
        """What MT5 said last about this account."""
        return next((one for one in (self.link or {}).get("accounts", {}).values() if one.get("acc") == acc), None)

    def mine(self, period=None):
        acc, _cur = self.account()
        return forex.since([t for t in self.trades if t["acc"] == acc], forex.begin_of(period or self.period, datetime.date.today()))

    def money(self, value, cur, signed=False):
        if self.hidden:
            return "•••••"
        return forex.signed(value, cur) if signed else forex.written(value, cur)

    def in_own(self, value, cur, about=True):
        """About so much in your own money; "" when it is your own, or when there is no rate."""
        own = countries.money().code
        if self.hidden or forex.plain_money(cur) == own:
            return ""
        worth = forex.worth(value, cur, own, self.rates)
        return "" if worth is None else ("about " if about else "") + ("−" if worth < 0 else "") + self.kit.naira(abs(float(round(worth))))

    @staticmethod
    def tint(value):
        return GREEN if value > 0.004 else RED if value < -0.004 else "white"

    async def in_a_line(self):
        """For the list in Tools."""
        await self.load()
        if not self.on:
            return "Turned off"
        some = self.mine("month")
        return f"This month {self.money(sum(t['net'] for t in some), self.account()[1], True)}, {len(some)} trade{'s' if len(some) != 1 else ''}" if some else None

    # ---- small pieces
    def chips(self, options, chosen, then, small=False):
        """options: [(value, words), ...]"""
        def one(value, words):
            on = value == chosen

            async def go(e):
                await then(value)
            return ft.Container(ft.Text(words, size=12 if small else 13, color=INK if on else "white", weight=ft.FontWeight.BOLD), on_click=go, ink=True, border_radius=16, padding=ft.Padding(left=10 if small else 12, right=10 if small else 12, top=7, bottom=7),
                                bgcolor=GOLD if on else ft.Colors.with_opacity(0.42, "#1A1030"), border=ft.Border.all(1, GOLD if on else ft.Colors.with_opacity(0.28, ft.Colors.WHITE)))
        return ft.Row([one(v, w) for v, w in options], wrap=True, spacing=6 if small else 7, run_spacing=7)

    def which(self, time_of="period", accounts=True):
        """Which account, and which time ("period" on the first page, "reach" for the EAs, None: no choice of a time)."""
        there, rows = self.accounts(), []

        async def account(value):
            await self.put(acc=value)
            self.day = None
            await self.kit.refresh_open_page()

        async def period(value):
            self.day, self.many = None, SHOWN
            setattr(self, time_of, value)
            await self.kit.refresh_open_page()
        if accounts and len(there) > 1:
            rows.append(self.chips([(acc, name) for acc, (name, _c, _d) in there.items()], self.account()[0], account, small=True))
        if time_of and self.trades:
            rows.append(self.chips(PERIODS, getattr(self, time_of), period, small=True))
        return rows

    def small_print(self, words):
        return ft.Text(words, size=11, color=SOFT, text_align=ft.TextAlign.CENTER)

    def hill(self, points, high=54):
        """How it went up and down, as a row of thin bars."""
        low, top = min(0.0, *points), max(0.0, *points)
        span = max(top - low, 1e-9)

        def bar(v):
            tall = max(2, round(high * abs(v) / span))
            up = v >= 0
            return ft.Column([ft.Container(height=max(0, high * top / span - (tall if up else 0))), ft.Container(height=tall, border_radius=2, bgcolor=ft.Colors.with_opacity(0.85, GREEN if up else RED)), ft.Container(height=max(0, high * -low / span - (0 if up else tall)))], spacing=0, tight=True, expand=True)
        bars = [bar(v) for v in points]
        if len(bars) < 24:  # (a few trades don't make walls)
            for b in bars:
                b.expand, b.width = None, 11
        return ft.Row(bars, spacing=1 if len(bars) >= 24 else 3, height=high + 2, vertical_alignment=ft.CrossAxisAlignment.START)

    def figures(self, cells):
        """A few numbers side by side: [(value, name, colour), ...]. Two in a row where the letters are large."""
        tight = (self.kit.page.width or 400) / self.kit.letters() < 340
        n = 2 if tight else len(cells) if len(cells) <= 4 else 3

        wide = ((self.kit.page.width or 400) - 2 * self.kit.side() - 36) / n - 8

        def cell(value, name, colour):
            return ft.Container(ft.Column([ft.Text(value, size=self.kit.fit_size(value, wide, 16, 10), color=colour or "white", weight=ft.FontWeight.W_800, max_lines=1, no_wrap=True), ft.Text(name, size=11, color=SOFT, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)], spacing=0, tight=True), expand=True)
        rows = [cells[k:k + n] for k in range(0, len(cells), n)]
        return ft.Column([ft.Row([cell(*c) for c in row] + [ft.Container(expand=True)] * (n - len(row) if len(rows) > 1 else 0), spacing=8) for row in rows], spacing=9, tight=True)

    # ==================================================================
    # THE FIRST PAGE
    # ==================================================================
    async def refresh(self):
        await self.load()
        body = self.kit.bodies["Trading"]
        if not self.on:
            body.controls = [self._off()]
            return
        now = time.time()
        body.controls = [*self.which(), self._result(), self._ways(), *self._untold(), *self._open_now(), *self._limits(), self._market(now), self._foot()]
        self.start()

    def _off(self):
        kit = self.kit

        async def on(e):
            await self.turn(True)

        def line(icon, colour, words):
            return ft.Row([ft.Icon(icon, color=colour, size=20), ft.Text(words, size=13, color="white", expand=True)], spacing=10)
        return kit.panel([
            ft.Row([ft.Container(ft.Icon(ft.Icons.CANDLESTICK_CHART_ROUNDED, size=44, color=GREEN), width=84, height=84, border_radius=26, bgcolor=ft.Colors.with_opacity(0.16, GREEN), alignment=CENTRE)], alignment=ft.MainAxisAlignment.CENTER),
            ft.Text("Trading is turned off", size=20, color="white", weight=ft.FontWeight.W_800, text_align=ft.TextAlign.CENTER),
            line(ft.Icons.CALCULATE_ROUNDED, GOLD, "How large your trade may be, also for gold and cent accounts"),
            line(ft.Icons.MENU_BOOK_ROUNDED, GREEN, "A journal that fills itself from MT5: every trade with the name of its EA or strategy"),
            line(ft.Icons.SHIELD_ROUNDED, RED, "A limit for your losses, with a warning"),
            line(ft.Icons.ACCOUNT_BALANCE_WALLET_ROUNDED, SKY, "What your broker money cost you, and what it brought, in your own money"),
            line(ft.Icons.PUBLIC_ROUNDED, "#B39DDB", "When London and New York are open, and the days of the big news"),
            kit.wide_button("Turn it on again", ft.Icons.CHECK_ROUNDED, OK_GREEN, on),
            self.small_print(RISK)], spacing=12)

    def _result(self):
        kit = self.kit
        (acc, cur), trades = self.account(), self.mine()
        n, told = forex.numbers(trades), self.told(acc)
        words = self.money(n["net"], cur, signed=True)
        wide = (kit.page.width or 400) - 2 * kit.side() - 36

        def to(name):
            async def go(e):
                await kit.open_page(name)
            return go
        if not self.trades and not (self.link or {}).get("accounts"):
            return kit.panel([ft.Text("Your journal is empty", size=18, color="white", weight=ft.FontWeight.W_800), ft.Text("Why link your MT5? Your trades then come here by themselves, and you see:", size=13, color=SOFT), self._why(4, short=True),
                              ft.Row([kit.small_button("Link MT5", ft.Icons.LINK_ROUNDED, BLUE, to("MT5")), kit.small_button("Type a trade in", ft.Icons.ADD_ROUNDED, OK_GREEN, lambda e: self.trade_window())], spacing=8, run_spacing=8, wrap=True),
                              ft.Text(ONLY_READS, size=12, color=SOFT)], spacing=11)
        rows = [ft.Row([ft.Text(SPAN[self.period], size=13, color=SOFT, expand=True), *([ft.Text(f"Balance {self.money(told['bal'], cur)}", size=12, color=SOFT)] if told else [])]),
                ft.Text(words, size=kit.fit_size(words, wide, 38, 18), color=self.tint(n["net"]), weight=ft.FontWeight.W_800, max_lines=1)]
        own = self.in_own(n["net"], cur)
        if own and trades:
            rows.append(ft.Text(own, size=12, color=SOFT))
        if trades:
            rows += [self.hill(forex.curve(trades, 48)), self.figures([(f"{n['n']}", "Trades", None), (f"{n['rate']:.0f}%", "Won", None), (forex.factor_words(n), "Profit factor", None), *([(f"{n['r']:+.2f}R".replace("-", "−"), "Each trade", self.tint(n["r"]))] if n["r"] is not None and n["r_n"] * 2 >= n["n"] else [(self.money(n["each"], cur, True), "Each trade", self.tint(n["each"]))])])]
        else:
            rows.append(ft.Text("No closed trades in this time.", size=13, color=SOFT))
        return kit.panel(rows, spacing=8)

    def _why(self, most=9, short=False):
        """What it is good for to link MT5."""
        own = countries.money_name()
        own = "your own money" if "(" in own else own
        reasons = (
            (ft.Icons.SMART_TOY_ROUNDED, SKY, "Which EA earns, and which one loses", "MT5 has one long list for everything. Here every EA and every strategy gets its own profit, win rate and deepest fall. So you know which one to keep, and which one to stop.", "Each one with its own profit and win rate"),
            (ft.Icons.CALENDAR_MONTH_ROUNDED, GREEN, "Your good and your bad days", "A month in green and red. Tap a day or a trade, and write down what you learned from it.", "A month in green and red"),
            (ft.Icons.SHIELD_ROUNDED, RED, "When it is time to stop", "Set a limit for the day and for the week. When it is reached, the app tells you, and MT5 can send a message to your phone.", "A warning when your loss limit is reached"),
            (ft.Icons.ACCOUNT_BALANCE_WALLET_ROUNDED, "#80E8D0", "What trading really brings you", f"What you put in, what you took out and what is there now, also in {own}.", f"What you put in and took out, also in {own}"),
            (ft.Icons.BOLT_ROUNDED, GOLD, "Nothing to write down", "From your EAs, from your PC and from the MT5 app on your phone: a closed trade is here after a few seconds. So you can follow your VPS from anywhere.", ""))

        def line(icon, colour, title, words, few):
            return ft.Row([ft.Container(ft.Icon(icon, color=colour, size=19), width=36, height=36, border_radius=12, alignment=CENTRE, bgcolor=ft.Colors.with_opacity(0.16, colour)),
                           ft.Column([ft.Text(title, size=14, color="white", weight=ft.FontWeight.BOLD), ft.Text(few if short else words, size=12, color=SOFT)], spacing=1, tight=True, expand=True)], spacing=11, vertical_alignment=MIDDLE if short else ft.CrossAxisAlignment.START)
        return ft.Column([line(*r) for r in reasons[:most]], spacing=9 if short else 13, tight=True)

    def _untold(self):
        """Trades made by hand that nobody has given a strategy yet."""
        kit, acc = self.kit, self.account()[0]
        some = [t for t in self.trades if t["acc"] == acc and self.by_hand(t) and not t["own"]][:50]
        if not some:
            return []
        words = f"{len(some)} trades you made by hand have no strategy yet" if len(some) > 1 else "One trade you made by hand has no strategy yet"
        return [kit.panel([ft.Row([ft.Icon(ft.Icons.LABEL_ROUNDED, color=GOLD, size=22), ft.Text(words, size=14, color="white", weight=ft.FontWeight.BOLD, expand=True)], spacing=10),
                           ft.Row([kit.small_button("Choose the strategy", ft.Icons.TOUCH_APP_ROUNDED, BLUE, lambda e: self.ask_strategy([t["id"] for t in some]))])], spacing=8)]

    @staticmethod
    def by_hand(t):
        return t["how"] in ("pc", "phone", "web", "typed") and (not t["mod"] or t["mod"] == "By hand")

    def _limits(self):
        kit, (acc, cur) = self.kit, self.account()
        told = self.told(acc)
        open_now = sum(o["net"] for o in (told or {}).get("open") or ())
        now = forex.limits_now([t for t in self.trades if t["acc"] == acc], open_now, *self.limit_of(acc), datetime.date.today())
        if not now:
            return [kit.panel([kit.nav_row(ft.Icons.SHIELD_ROUNDED, RED, "Set a loss limit", "So much a day or a week, and no more", lambda e: self.limit_window())], spacing=0)]
        rows = []
        for name, (lost, limit) in now.items():
            part = min(1.0, lost / limit)
            colour = RED if part >= 1 else ORANGE if part >= 0.6 else GREEN
            rows += [ft.Row([ft.Text("Lost today" if name == "day" else "Lost this week", size=13, color=SOFT, expand=True), ft.Text(f"{self.money(lost, cur)} of {self.money(limit, cur)}", size=13, color="white", weight=ft.FontWeight.BOLD)]),
                     kit.progress_bar(part * 100, colour), ft.Text(forex.limit_words(name, lost, limit, cur) if not self.hidden or part >= 1 else "", size=13 if part >= 1 else 12, color=colour, weight=ft.FontWeight.BOLD if part >= 1 else None)]
        return [kit.panel([kit.panel_title("My loss limit"), *rows, ft.Row([kit.link_button("Change it", lambda e: self.limit_window())])], spacing=6)]

    def _open_now(self):
        acc, cur = self.account()
        there = (self.told(acc) or {}).get("open") or []
        if not there:
            return []
        total = sum(o["net"] for o in there)
        rows = [ft.Row([ft.Text(f"{len(there)} open trade{'s' if len(there) > 1 else ''}", size=15, color="white", weight=ft.FontWeight.BOLD, expand=True), ft.Text(self.money(total, cur, True), size=15, color=self.tint(total), weight=ft.FontWeight.W_800)])]
        rows += [ft.Row([ft.Icon(ft.Icons.ARROW_UPWARD_ROUNDED if o["side"] > 0 else ft.Icons.ARROW_DOWNWARD_ROUNDED, size=16, color=SKY if o["side"] > 0 else "#F48FB1"), ft.Text(f"{mt5_link.plain(o['sym'])} {o['lots']:g}", size=13, color="white", weight=ft.FontWeight.BOLD),
                         ft.Text(o.get("mod") or "", size=12, color=SOFT, expand=True, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS), ft.Text(self.money(o["net"], cur, True), size=13, color=self.tint(o["net"]), weight=ft.FontWeight.BOLD)], spacing=7) for o in sorted(there, key=lambda o: -abs(o["net"]))[:5]]
        told = self.told(acc)
        rows.append(ft.Text(f"MT5 said so {day_words(told['at']).replace('Today, ', 'at ')}", size=11, color=SOFT))
        return [self.kit.panel(rows, spacing=6)]

    def _market(self, now):
        kit = self.kit
        words, more = forex.market_words(now, clock)
        coming = forex.news(now, 1, self.days)
        there = {s["city"]: s["open"] for s in forex.sessions(now)}

        async def go(e):
            await kit.open_page("Market")

        def lamp(city):
            on = there.get(city)
            return ft.Row([ft.Container(width=9, height=9, border_radius=5, bgcolor=GREEN if on else ft.Colors.with_opacity(0.28, ft.Colors.WHITE)), ft.Text(city, size=12, color="white" if on else SOFT, weight=ft.FontWeight.BOLD if on else None)], spacing=5, tight=True)
        rows = [ft.Row([ft.Column([ft.Text(words, size=15, color="white", weight=ft.FontWeight.BOLD), *([ft.Text(more, size=12, color=SOFT)] if more else [])], spacing=1, tight=True, expand=True), ft.Icon(ft.Icons.CHEVRON_RIGHT_ROUNDED, color=SOFT, size=20)]),
                ft.Row([lamp(c) for c, _a, _b in forex.CITIES], wrap=True, spacing=14, run_spacing=4)]
        if coming:
            n = coming[0]
            near = n["at"] - now < 86400
            rows += [ft.Container(height=1, bgcolor=ft.Colors.with_opacity(0.16, ft.Colors.WHITE)),
                     ft.Row([ft.Icon(ft.Icons.CAMPAIGN_ROUNDED, color=ORANGE if near else GOLD, size=22), ft.Column([ft.Text(n["title"], size=14, color=ORANGE if near else "white", weight=ft.FontWeight.BOLD), ft.Text(f"{forex.short_moment(n['at'], now)}, {forex.soon(n['at'], now)}", size=12, color=SOFT)], spacing=0, tight=True, expand=True)], spacing=10)]
        return kit.card(ft.Column(rows, spacing=8, tight=True), on_click=go, ink=True, border_radius=20, padding=ft.Padding(left=16, right=12, top=13, bottom=13))

    def _ways(self):
        kit = self.kit

        def to(name):
            async def go(e):
                await kit.open_page(name)
            return go
        linked = (self.link or {}).get("accounts")
        small = max(1.0, kit.letters())

        def tile(icon, colour, words, name, mark=None):
            return ft.Container(ft.Column([ft.Container(ft.Icon(icon, color=colour, size=25), width=50, height=50, border_radius=17, alignment=CENTRE, bgcolor=ft.Colors.with_opacity(0.16, colour), border=ft.Border.all(1.5, mark) if mark else None),
                                           ft.Text(words, size=12 / small ** 0.6, color="white", weight=ft.FontWeight.BOLD, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS, text_align=ft.TextAlign.CENTER)], spacing=5, tight=True, horizontal_alignment=MIDDLE), expand=True, on_click=to(name), ink=True, border_radius=14, padding=ft.Padding(left=0, right=0, top=6, bottom=6))
        tiles = [tile(ft.Icons.CALCULATE_ROUNDED, GOLD, "Lot size", "Lots"), tile(ft.Icons.MENU_BOOK_ROUNDED, GREEN, "Journal", "Journal"), tile(ft.Icons.SMART_TOY_ROUNDED, "#90CAF9", "EAs", "Modules"),
                 tile(ft.Icons.ACCOUNT_BALANCE_WALLET_ROUNDED, "#80E8D0", "Broker", "Broker"), tile(ft.Icons.PUBLIC_ROUNDED, "#F48FB1", "Market", "Market"), tile(ft.Icons.LINK_ROUNDED, "#B39DDB", "MT5 linked" if linked else "Link MT5", "MT5", GREEN if linked else None)]
        return kit.card(ft.Column([ft.Row(tiles[:3], spacing=4), ft.Row(tiles[3:], spacing=4)], spacing=4, tight=True), border_radius=20, padding=ft.Padding(left=8, right=8, top=8, bottom=7))

    def _foot(self):
        def off(e):
            kit = self.kit

            async def yes(ev):
                kit.page.pop_dialog()
                await self.turn(False)
            kit.show_dialog(ft.AlertDialog(scrollable=True, bgcolor="#FFFFFF", title=ft.Text("Turn trading off?", color=PURPLE, weight=ft.FontWeight.BOLD), content=ft.Container(ft.Text("The pages for traders go away. Your trades stay on this phone, and come back when you turn it on again.", size=14, color=DARK), width=290),
                                           actions=[ft.TextButton("Keep it", on_click=lambda ev: kit.page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE)), ft.ElevatedButton("Turn it off", on_click=yes, style=ft.ButtonStyle(bgcolor="#C62828", color="white"))], actions_alignment=ft.MainAxisAlignment.END))
        return ft.Column([self.small_print(RISK), ft.Row([ft.TextButton("Turn trading off", on_click=off, style=ft.ButtonStyle(color=SOFT))], alignment=ft.MainAxisAlignment.CENTER)], spacing=0, tight=True)

    def limit_window(self):
        kit, (acc, cur) = self.kit, self.account()
        money, now, there = "cents (USC)" if cur == "USC" else cur, dict(zip(("day", "week"), self.limit_of(acc))), self.accounts()
        fields = {k: kit.dlg_field(label=words, value=f"{now[k]:g}" if now[k] else "", keyboard_type=ft.KeyboardType.NUMBER, max_length=12) for k, words in (("day", f"In one day, in {money}"), ("week", f"In one week, in {money}"))}

        async def save(e):
            pair = [round(kit.to_number(fields[k].value), 2) for k in ("day", "week")]
            others = {a: v for a, v in (self.set.get("limits") or {}).items() if a != acc} if isinstance(self.set.get("limits"), dict) else {}
            await self.put(limits={**others, **({acc: pair} if any(pair) else {})})
            kit.page.pop_dialog()
            await kit.refresh_open_page()
            await self.tell_limits()
        kit.show_dialog(ft.AlertDialog(scrollable=True, modal=True, bgcolor="#FFFFFF", title=ft.Text("My loss limit", color=PURPLE, weight=ft.FontWeight.BOLD), content=ft.Container(ft.Column([
            *([ft.Text("For the trades that you type in" if acc == "typed" else f"For the account {there[acc][0]}", size=14, color=PURPLE, weight=ft.FontWeight.BOLD)] if len(there) > 1 and acc in there else []),
            ft.Text("When it is reached, the app tells you to stop." + (" MT5 sends a message to your phone too, when push messages are set up there." if self.told(acc) else "") + " It can't stop a trade or an EA.", size=13, color=GREY), ft.Text("The most I want to lose:", size=14, color=DARK, weight=ft.FontWeight.BOLD), *fields.values(), ft.Text("Empty: no limit.", size=12, color=GREY)], spacing=11, tight=True), width=300),
            actions=[ft.TextButton("Cancel", on_click=lambda e: kit.page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE)), ft.ElevatedButton("Save", on_click=save, style=ft.ButtonStyle(bgcolor=OK_GREEN, color="white"))], actions_alignment=ft.MainAxisAlignment.END))

    # ==================================================================
    # HOW LARGE THE TRADE MAY BE
    # ==================================================================
    def calc(self):
        kept, begin = self.set.get("calc"), dict(CALC)
        if not isinstance(kept, dict):  # the first time: the account that is linked
            one = next((one for one in (self.link or {}).get("accounts", {}).values() if one.get("bal")), None)
            if one and one["cur"] in forex.ACCOUNTS:
                begin.update(account=one["cur"], balance=f"{one['bal']:g}")
        out = {**begin, **{k: v for k, v in (kept.items() if isinstance(kept, dict) else ()) if k in CALC and isinstance(v, type(CALC[k]))}}
        if not forex.known(out["symbol"]):
            out["symbol"] = "XAUUSD"
        if out["account"] not in forex.ACCOUNTS:
            out["account"] = "USD"
        return out

    async def refresh_lots(self):
        await self.load()
        kit, c = self.kit, self.calc()
        own = self.set.get("lots") if isinstance(self.set.get("lots"), dict) else {}
        answer = ft.Column([], spacing=12, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        later = {"task": None}

        def count():
            answer.controls = self._lot_answer(c, own)

        def keep_soon():
            async def go():
                await asyncio.sleep(0.8)
                await self.put(calc=dict(c))
            if later["task"] is None or later["task"].done():
                later["task"] = asyncio.create_task(go())

        def field(key, hint, most=12):
            def typed(e):
                c[key] = e.control.value or ""
                count()
                kit.refresh(answer)
                keep_soon()
            return kit.page_field(value=c[key], on_change=typed, keyboard_type=ft.KeyboardType.NUMBER, max_length=most, counter="", hint_text=hint)

        def change(key):
            async def go(value):
                c[key] = value
                if key == "symbol":
                    c.update(entry="", stop="", target="")
                await self.put(calc=dict(c))
                await kit.refresh_open_page()
            return go

        async def more(e):
            self.symbol_window(change("symbol"))

        async def lot(e):
            self.lot_window(c["symbol"], own)
        near = list(dict.fromkeys([c["symbol"], *(s for s in dict.fromkeys(mt5_link.plain(t["sym"]) for t in self.trades[:200]) if forex.known(s)), *forex.SYMBOLS]))[:5]
        symbols = self.chips([(s, forex.name_of(s)) for s in near], c["symbol"], change("symbol"))
        symbols.controls.append(ft.Container(ft.Text("More", size=13, color=GOLD, weight=ft.FontWeight.BOLD), on_click=more, ink=True, border_radius=16, padding=ft.Padding(left=12, right=12, top=7, bottom=7), border=ft.Border.all(1, ft.Colors.with_opacity(0.55, GOLD))))
        told = next((one for one in (self.link or {}).get("accounts", {}).values() if one.get("cur") == c["account"] and one.get("bal")), None)

        async def use(e):
            c["balance"] = f"{told['bal']:g}"
            await self.put(calc=dict(c))
            await kit.refresh_open_page()
        cent = c["account"] == "USC"
        words = {"USD": "US dollar", "USC": "Cent account", "EUR": "Euro", "GBP": "Pound", "NGN": "Naira", "ZAR": "Rand", "KES": "KES", "GHS": "GHS"}
        mine = [a for a in ("USD", "USC", "EUR", "GBP", countries.money().code) if a in forex.ACCOUNTS]
        count()
        kit.bodies["Lots"].controls = [
            kit.panel([kit.panel_title("What do you trade?"), symbols], spacing=10),
            kit.panel([kit.panel_title("Your account"), self.chips([(a, words.get(a, a)) for a in dict.fromkeys(mine)], c["account"], change("account")),
                       kit.field_with_caption("Balance in cents, as MT5 shows it" if cent else "Balance", field("balance", "e.g. 5000" if cent else "e.g. 100")), *([ft.Row([kit.link_button(f"Use {self.money(told['bal'], c['account'])} from MT5", use)])] if told and not self.hidden else []),
                       kit.field_with_caption("How many percent of it may be lost?", field("risk", "e.g. 1", 6)), self.chips([(x, f"{x}%") for x in ("0.5", "1", "2", "3")], c["risk"], change("risk"), small=True)], spacing=9),
            kit.panel([kit.panel_title("Your trade"), kit.field_with_caption("Price where you get in", field("entry", "e.g. 2650.50" if c["symbol"] == "XAUUSD" else "the price")), kit.field_with_caption("Stop loss", field("stop", "the price where you get out with a loss")),
                       kit.field_with_caption("Target (optional)", field("target", "the price where you take your profit"))], spacing=9),
            answer,
            kit.panel([kit.panel_title("Leverage"), self.chips([(x, f"1:{x}") for x in LEVERAGES] + [(0, "I don't know")], c["leverage"], change("leverage"), small=True),
                       ft.Text(f"One lot is counted as {forex.lot_of(c['symbol'], own):,.0f} {forex.OTHERS[c['symbol']][2] if c['symbol'] in forex.OTHERS else c['symbol'][:3]}" + (", and a cent lot is a hundredth of it" if cent else "") + ". A few brokers use another number.", size=12, color=SOFT), ft.Row([kit.link_button("Change it", lot)])], spacing=8)]

    @staticmethod
    def _figure(words, value, colour="white", more=""):
        """What it is, how much, and under it a small note. The note has the whole width: large letters need it."""
        return ft.Column([ft.Row([ft.Text(words, size=14, color=SOFT, expand=True), ft.Text(value, size=15, color=colour, weight=ft.FontWeight.W_800)], spacing=8), *([ft.Text(more, size=11, color=SOFT, text_align=ft.TextAlign.RIGHT)] if more else [])], spacing=0, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

    def _lot_answer(self, c, own):
        kit, cur = self.kit, c["account"]
        price = lambda key: forex.typed_price(c[key], c["symbol"])
        balance, percent = kit.to_number(c["balance"]), forex.typed_price(c["risk"])
        got = forex.size(c["symbol"], cur, balance * percent / 100, price("entry"), price("stop"), price("target"), c["leverage"], self.rates, own)
        missing = {"stop": "The stop is at the same price as the entry.", "rate": "For this one the app needs today's rates. Open Today's rates once, with internet."}
        if not isinstance(got, dict):
            wrong_way = "With this stop it is a buy: the target must be above the entry." if got == "target" and price("stop") < price("entry") else "With this stop it is a sell: the target must be below the entry."
            words = "Type your balance, the price where you get in and your stop: then you see how many lots." if got is None else wrong_way if got == "target" else missing[got]
            return [kit.panel([ft.Row([ft.Icon(ft.Icons.CALCULATE_ROUNDED, color=GOLD, size=26), ft.Text(words, size=13, color=SOFT if got is None else ORANGE, expand=True)], spacing=10)])]
        big = f"{got['lots']:.2f} lot" + ("s" if got["lots"] > 1 else "")

        line = self._figure
        share = got["loss"] / balance * 100 if balance > 0 else 0
        rows = [ft.Row([ft.Text(big, size=34, color=GOLD, weight=ft.FontWeight.W_800, expand=True), ft.Container(ft.Text("Buy" if got["buy"] else "Sell", size=13, color=INK, weight=ft.FontWeight.W_800), bgcolor=SKY if got["buy"] else "#F48FB1", border_radius=10, padding=ft.Padding(left=12, right=12, top=4, bottom=4))])]
        if got["small"]:
            rows.append(ft.Text(f"Careful: even the smallest lot would lose {forex.written(got['loss'], cur)}, that is {f'{share:.1f}% of your balance' if share <= 100 else 'more than your whole balance'}. Put the stop nearer, or let this trade go.", size=13, color=ORANGE, weight=ft.FontWeight.BOLD))
        rows.append(line("At your stop you lose", f"{forex.written(got['loss'], cur)}", RED, ", ".join(x for x in (f"{share:.1f}%" if share <= 100 else "", self.in_own(got["loss"], cur)) if x)))
        if got["win"] is not None:
            rows.append(line("At your target you win", forex.written(got["win"], cur), GREEN, ", ".join(x for x in (f"{got['times']:.1f} times the loss", self.in_own(got["win"], cur)) if x)))
        rows.append(line("One pip" if got["pips"] else "When the price moves by 1.00", forex.written(got["move"], cur), more=f"your stop is {got['pips']:.1f} pips away" if got["pips"] else ""))
        if got["margin"]:
            rows.append(line("Margin for it, about", forex.written(got["margin"], cur), RED if balance and got["margin"] > balance else "white", "more than your balance" if balance and got["margin"] > balance else ""))
        rows.append(ft.Text("Spread, commission and swap come on top. When the price jumps, a stop can lose more.", size=11, color=SOFT))
        return [kit.panel(rows, spacing=8)]

    def symbol_window(self, then):
        kit = self.kit

        def pick(symbol):
            async def go(e):
                kit.page.pop_dialog()
                await then(symbol)
            return go
        rows = [ft.Container(ft.Row([ft.Text(forex.name_of(s), size=15, color=DARK, weight=ft.FontWeight.W_600, expand=True), ft.Text(s if s in forex.OTHERS else "", size=12, color=GREY)]), on_click=pick(s), ink=True, border_radius=10, padding=ft.Padding(left=6, right=6, top=10, bottom=10)) for s in forex.SYMBOLS]
        kit.show_dialog(ft.AlertDialog(bgcolor="#FFFFFF", title=ft.Text("What do you trade?", color=PURPLE, weight=ft.FontWeight.BOLD), content=ft.Container(ft.ListView(rows, spacing=0, padding=0), width=290, height=min(420, (kit.page.height or 800) * 0.55)),
                                       actions=[ft.TextButton("Close", on_click=lambda e: kit.page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE))]))

    def lot_window(self, symbol, own):
        kit, unit = self.kit, forex.OTHERS[symbol][2] if symbol in forex.OTHERS else symbol[:3]
        field = kit.dlg_field(label=f"One lot, in {unit}", value=f"{forex.lot_of(symbol, own):g}", keyboard_type=ft.KeyboardType.NUMBER, max_length=12)

        async def save(e):
            value, lots = kit.to_number(field.value), dict(own)
            if value > 0 and value != forex.lot_of(symbol):
                lots[symbol] = value
            else:
                lots.pop(symbol, None)
            await self.put(lots=lots)
            kit.page.pop_dialog()
            await kit.refresh_open_page()
        kit.show_dialog(ft.AlertDialog(scrollable=True, modal=True, bgcolor="#FFFFFF", title=ft.Text(f"{forex.name_of(symbol)}: one lot", color=PURPLE, weight=ft.FontWeight.BOLD), content=ft.Container(ft.Column([ft.Text("In MT5: hold your finger on the symbol, then Details or Symbol properties, Contract size.", size=13, color=GREY), field], spacing=11, tight=True), width=300),
                                       actions=[ft.TextButton("Cancel", on_click=lambda e: kit.page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE)), ft.ElevatedButton("Save", on_click=save, style=ft.ButtonStyle(bgcolor=OK_GREEN, color="white"))], actions_alignment=ft.MainAxisAlignment.END))

    # ==================================================================
    # THE JOURNAL
    # ==================================================================
    async def refresh_journal(self):
        await self.load()
        kit, (acc, cur), today = self.kit, self.account(), datetime.date.today()
        mine = [t for t in self.trades if t["acc"] == acc]
        add = kit.wide_button("Type a trade in", ft.Icons.ADD_ROUNDED, OK_GREEN, lambda e: self.trade_window())
        if not mine:
            async def link(e):
                await kit.open_page("MT5")
            kit.bodies["Journal"].controls = [*self.which(None), kit.panel([ft.Text("No trades yet", size=18, color="white", weight=ft.FontWeight.W_800, text_align=ft.TextAlign.CENTER), ft.Text("Link your MT5 once, and they come by themselves. Then you see:", size=13, color=SOFT, text_align=ft.TextAlign.CENTER), self._why(4, short=True), kit.wide_button("Link MT5", ft.Icons.LINK_ROUNDED, BLUE, link), add], spacing=12)]
            return
        newest = forex.local_day(mine[0]["out"])
        y, m = self.month or (newest.year, newest.month)
        shown = [t for t in mine if (lambda d: d == self.day if self.day else (d.year, d.month) == (y, m))(forex.local_day(t["out"]))]
        title = f"{self.day.day} {self.day.strftime('%B')}" if self.day else datetime.date(y, m, 1).strftime("%B %Y")
        n = forex.numbers(shown)

        async def more(e):
            self.many += 50
            await kit.refresh_open_page()

        async def whole(e):
            self.day = None
            await kit.refresh_open_page()
        rows = [ft.Row([ft.Text(title, size=15, color="white", weight=ft.FontWeight.BOLD, expand=True), ft.Text(self.money(n["net"], cur, True), size=16, color=self.tint(n["net"]), weight=ft.FontWeight.W_800)]),
                ft.Text(f"{n['n']} trade{'s' if n['n'] != 1 else ''}, {n['won']} won, {n['lost']} lost" if shown else "No closed trades.", size=12, color=SOFT)]
        rows += [self.trade_row(t, cur) for t in shown[:self.many]]
        if len(shown) > self.many:
            rows.append(ft.Row([kit.link_button(f"Show more ({len(shown) - self.many})", more)], alignment=ft.MainAxisAlignment.CENTER))
        if self.day:
            rows.append(ft.Row([kit.link_button("The whole month", whole)], alignment=ft.MainAxisAlignment.CENTER))
        kit.bodies["Journal"].controls = [*self.which(None), self._month(mine, cur, y, m), *self._untold(), kit.panel(rows, spacing=6), *self._plan(mine, cur), add]
        self.start()

    def _month(self, mine, cur, y, m):
        """The month in green and red."""
        kit, today = self.kit, datetime.date.today()
        days = {d: v for d, v in forex.each_day(mine).items() if (d.year, d.month) == (y, m)}
        most = max((abs(v[0]) for v in days.values()), default=1) or 1

        def go(by):
            async def turn(e):
                k = y * 12 + m - 1 + by
                self.month, self.day, self.many = (k // 12, k % 12 + 1), None, SHOWN
                await kit.refresh_open_page()
            return turn

        def cell(d):
            if d is None:
                return ft.Container(expand=True, height=44)
            net, n = days.get(d, (0.0, 0))
            on, colour = d == self.day, GREEN if net > 0 else RED if net < 0 else SOFT

            async def pick(e):
                self.day, self.many = None if self.day == d else d, SHOWN
                await kit.refresh_open_page()
            return ft.Container(ft.Column([ft.Text(str(d.day), size=11, color="white" if n or d == today else SOFT, weight=ft.FontWeight.BOLD if d == today else None), ft.Text("•••" if self.hidden and n else short(net) if n else " ", size=10, color=colour, weight=ft.FontWeight.W_800, max_lines=1, no_wrap=True)], spacing=0, tight=True, horizontal_alignment=MIDDLE),
                                expand=True, height=44, border_radius=9, alignment=CENTRE, on_click=pick if n else None, ink=bool(n), bgcolor=ft.Colors.with_opacity(0.14 + 0.34 * min(1, abs(net) / most), colour) if n and net else ft.Colors.with_opacity(0.10 if n else 0.04, ft.Colors.WHITE),
                                border=ft.Border.all(1.5, GOLD) if on else ft.Border.all(1, ft.Colors.with_opacity(0.5, GOLD)) if d == today else None)
        total = sum(v[0] for v in days.values())
        head = ft.Row([ft.IconButton(ft.Icons.CHEVRON_LEFT_ROUNDED, icon_color=GOLD, on_click=go(-1), tooltip="The month before"), ft.Column([ft.Text(datetime.date(y, m, 1).strftime("%B %Y"), size=16, color="white", weight=ft.FontWeight.W_800, text_align=ft.TextAlign.CENTER), ft.Text(self.money(total, cur, True), size=13, color=self.tint(total), weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER)], spacing=0, tight=True, expand=True, horizontal_alignment=MIDDLE),
                       ft.IconButton(ft.Icons.CHEVRON_RIGHT_ROUNDED, icon_color=GOLD if (y, m) < (today.year, today.month) else ft.Colors.with_opacity(0.25, ft.Colors.WHITE), on_click=go(1) if (y, m) < (today.year, today.month) else None, tooltip="The month after")])
        return kit.panel([head, ft.Row([ft.Text(x, size=11, color=SOFT, expand=True, text_align=ft.TextAlign.CENTER) for x in "MTWTFSS"], spacing=4)] + [ft.Row([cell(d) for d in week], spacing=4) for week in forex.weeks_of(y, m)], spacing=4)

    def trade_row(self, t, cur):
        kit = self.kit
        buy = t["side"] > 0
        why = {"sl": "stop", "tp": "target"}.get(t["why"], "")

        def go(e):
            self.about_trade(t["id"])
        under = ", ".join(x for x in (day_words(t["out"]), why) if x)
        return ft.Container(ft.Row([
            kit.icon_tile(ft.Icons.ARROW_UPWARD_ROUNDED if buy else ft.Icons.ARROW_DOWNWARD_ROUNDED, SKY if buy else "#F48FB1", 36),
            ft.Column([ft.Text(f"{mt5_link.plain(t['sym'])}  {'Buy' if buy else 'Sell'}" + (f" {t['lots']:g}" if t["lots"] else ""), size=14, color="white", weight=ft.FontWeight.BOLD, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS), ft.Text(forex.module_of(t), size=12, color=GOLD, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS), ft.Text(under, size=11, color=SOFT, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)], spacing=0, tight=True, expand=True),
            *([ft.Icon(ft.Icons.NOTES_ROUNDED, size=15, color=SOFT)] if t["note"] else []),
            ft.Column([ft.Text(self.money(t["net"], cur, True), size=14, color=self.tint(t["net"]), weight=ft.FontWeight.W_800), *([ft.Text(f"{t['net'] / t['risk']:+.1f}R".replace("-", "−"), size=11, color=SOFT)] if t["risk"] > 0 else [])], spacing=0, tight=True, horizontal_alignment=ft.CrossAxisAlignment.END)], spacing=10), on_click=go, ink=True, border_radius=12, padding=ft.Padding(left=2, right=2, top=5, bottom=5))

    def _plan(self, mine, cur):
        says = forex.plan_says(mine)
        if not says:
            return []
        yes, no, n_yes, n_no = says
        return [self.kit.panel([self.kit.panel_title("Does it pay to keep to your plan?"), ft.Row([ft.Text(f"With the plan ({n_yes} trades)", size=13, color=SOFT, expand=True), ft.Text(f"{self.money(yes, cur, True)} each", size=14, color=self.tint(yes), weight=ft.FontWeight.W_800)]),
                                ft.Row([ft.Text(f"Without it ({n_no} trades)", size=13, color=SOFT, expand=True), ft.Text(f"{self.money(no, cur, True)} each", size=14, color=self.tint(no), weight=ft.FontWeight.W_800)])], spacing=6)]

    # ---- strategies: a name is typed once, after that it is one tap
    def strategies(self):
        """The names you have used, the newest first."""
        return list(dict.fromkeys([t["own"] for t in self.trades if t["own"]] + [str(x) for x in self.set.get("strategies") or () if x]))[:16]

    def _strategy_picker(self, state, symbol=""):
        """Chips with your strategies, and a box for a new one."""
        kit, row = self.kit, ft.Row([], wrap=True, spacing=6, run_spacing=6)
        field = kit.dlg_field(label="A new strategy", hint_text="e.g. Breakout, News, Trend", max_length=40, capitalization=ft.TextCapitalization.SENTENCES)

        def paint():
            def choose(name):
                def go(e):
                    state["own"] = "" if state.get("own") == name else name
                    field.value = ""
                    paint()
                    kit.redraw()
                return go
            row.controls = [self._white_chip(name, state.get("own") == name, choose(name)) for name in self.strategies()]
            row.visible = bool(row.controls)

        def typed(e):
            state["own"] = " ".join((e.control.value or "").split())
            paint()
            kit.redraw()
        field.on_change = typed
        paint()
        return ft.Column([row, field], spacing=8, tight=True)

    @staticmethod
    def _white_chip(words, on, go, colour=OK_GREEN):
        return ft.Container(ft.Text(words, size=13, color="white" if on else PURPLE, weight=ft.FontWeight.BOLD), on_click=go, ink=True, border_radius=15, padding=ft.Padding(left=12, right=12, top=7, bottom=7), bgcolor=colour if on else ft.Colors.with_opacity(0.08, PURPLE), border=ft.Border.all(1, colour if on else EDGE))

    def _choice(self, state, key, options):
        kit, row = self.kit, ft.Row([], wrap=True, spacing=6, run_spacing=6)

        def paint():
            def choose(value):
                def go(e):
                    state[key] = "" if state.get(key) == value else value
                    paint()
                    kit.redraw()
                return go
            row.controls = [self._white_chip(words, state.get(key) == value, choose(value), {"no": "#C62828"}.get(value, OK_GREEN)) for value, words in options]
        paint()
        return row

    async def _name(self, ids, own, usual=False):
        """These trades get the name of a strategy. usual: the next ones of the same symbol get it by themselves."""
        for t in self.trades:
            if t["id"] in ids:
                t["own"] = own
                if usual and own:
                    self.set.setdefault("usual", {})[mt5_link.plain(t["sym"])] = own
        names = [own] + [x for x in self.set.get("strategies") or () if x != own]
        await self.put(strategies=[x for x in names if x][:16])
        await self.keep_trades()

    def ask_strategy(self, ids):
        """One after the other: which strategy was it?"""
        kit, left = self.kit, [i for i in ids if any(t["id"] == i for t in self.trades)]
        if not left:
            return
        box = ft.Column([], spacing=10, tight=True)
        state = {"n": 0, "usual": False}

        def paint():
            t = next(x for x in self.trades if x["id"] == left[state["n"]])
            cur, symbol = t["cur"], mt5_link.plain(t["sym"])
            new = kit.dlg_field(label="A new strategy", hint_text="e.g. Breakout, News, Trend", max_length=40, capitalization=ft.TextCapitalization.SENTENCES)

            def take(name):
                async def go(e):
                    words = " ".join((new.value or "").split()) if name is None else name
                    if not words:
                        new.error = "Type a name first"
                        kit.refresh(new)
                        return
                    await self._name([t["id"]], words, state["usual"])
                    await following()
                return go

            def usual(e):
                state["usual"] = bool(e.control.value)
            box.controls = [ft.Text(f"Trade {state['n'] + 1} of {len(left)}", size=12, color=GREY), ft.Text(f"{symbol}, {'bought' if t['side'] > 0 else 'sold'}" + (f" {t['lots']:g}" if t["lots"] else ""), size=17, color=DARK, weight=ft.FontWeight.BOLD),
                            ft.Text(f"{day_words(t['out'])}: {self.money(t['net'], cur, True)}", size=14, color="#2E7D32" if t["net"] > 0 else "#C62828" if t["net"] < 0 else GREY, weight=ft.FontWeight.BOLD), ft.Text("Which strategy did you use?", size=14, color=PURPLE, weight=ft.FontWeight.BOLD),
                            ft.Row([self._white_chip(name, False, take(name)) for name in self.strategies()], wrap=True, spacing=6, run_spacing=6, visible=bool(self.strategies())), new, ft.Row([ft.ElevatedButton("Use this name", on_click=take(None), style=ft.ButtonStyle(bgcolor=OK_GREEN, color="white"))]),
                            ft.Checkbox(label=f"Also for my next {symbol} trades", value=state["usual"], on_change=usual, label_style=ft.TextStyle(size=13, color=DARK), active_color=OK_GREEN)]

        async def following(e=None):
            state["n"] += 1
            if state["n"] >= len(left):
                await done()
                return
            paint()
            kit.redraw()

        async def done(e=None):
            kit.page.pop_dialog()
            await kit.refresh_open_page()
        paint()
        kit.show_dialog(ft.AlertDialog(scrollable=True, modal=True, bgcolor="#FFFFFF", title=ft.Text("Your strategy", color=PURPLE, weight=ft.FontWeight.BOLD), content=ft.Container(box, width=300), actions=[ft.TextButton("Skip", on_click=following, style=ft.ButtonStyle(color=PURPLE)), ft.TextButton("Close", on_click=done, style=ft.ButtonStyle(color=PURPLE))]))

    # ---- one trade
    def about_trade(self, tid):
        kit, t = self.kit, next((x for x in self.trades if x["id"] == tid), None)
        if t is None:
            return
        if t["how"] == "typed":
            self.trade_window(t)
            return
        cur, state = t["cur"], {"own": t["own"], "plan": t["plan"], "feel": t["feel"]}
        note = kit.dlg_field(label="Note", value=t["note"], max_length=300, multiline=True, min_lines=1, max_lines=4)
        price = lambda v: f"{v:,.5f}".rstrip("0").rstrip(".") if v < 50 else f"{v:,.3f}".rstrip("0").rstrip(".")
        long = max(0, t["out"] - t["in"])
        words = f"{long // 86400} day{'s' if long >= 172800 else ''}" if long >= 86400 else f"{long // 3600} h {long % 3600 // 60} min" if long >= 3600 else f"{max(1, long // 60)} min"

        def line(a, b, colour=DARK):
            return ft.Row([ft.Text(a, size=13, color=GREY, width=86), ft.Text(b, size=14, color=colour, weight=ft.FontWeight.W_600, expand=True)], spacing=6, vertical_alignment=ft.CrossAxisAlignment.START)
        rows = [line("Result", self.money(t["net"], cur, True) + (f", {t['net'] / t['risk']:+.2f}R".replace("-", "−") if t["risk"] > 0 else ""), "#2E7D32" if t["net"] > 0 else "#C62828" if t["net"] < 0 else DARK),
                line("EA" if t["how"] == "robot" else "Made", t["mod"] + {"phone": " on your phone", "pc": " on a PC", "web": " in the browser"}.get(t["how"], "") if t["mod"] else "Without a name"),
                line("In", f"{price(t['a'])}, {day_words(t['in'])}"), line("Out", f"{price(t['b'])}, {day_words(t['out'])}"), line("Open for", words), line("End", CLOSED_BY.get(t["why"], "Closed"))]
        if t["risk"] > 0:
            rows.append(line("At risk", self.money(t["risk"], cur)))
        mine = [ft.Text("Your strategy", size=13, color=PURPLE, weight=ft.FontWeight.BOLD), self._strategy_picker(state)] if self.by_hand(t) else []
        mine += [ft.Text("Did you keep to your plan?", size=13, color=PURPLE, weight=ft.FontWeight.BOLD), self._choice(state, "plan", (("yes", "Yes"), ("no", "No"))), ft.Text("How did you feel?", size=13, color=PURPLE, weight=ft.FontWeight.BOLD), self._choice(state, "feel", forex.FEELINGS)] if t["how"] != "robot" else []

        async def save(e):
            t.update(own=state["own"], plan=state["plan"], feel=state["feel"], note=" ".join((note.value or "").split())[:300])
            if state["own"]:
                await self._name([t["id"]], state["own"])
            else:
                await self.keep_trades()
            kit.page.pop_dialog()
            await kit.refresh_open_page()
        kit.show_dialog(ft.AlertDialog(scrollable=True, bgcolor="#FFFFFF", title=ft.Text(f"{mt5_link.plain(t['sym'])}, {'bought' if t['side'] > 0 else 'sold'} {t['lots']:g}", color=PURPLE, weight=ft.FontWeight.BOLD), content=ft.Container(ft.Column([*rows, ft.Container(height=2), *mine, note], spacing=8, tight=True), width=310),
                                       actions=[ft.TextButton("Close", on_click=lambda e: kit.page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE)), ft.ElevatedButton("Save", on_click=save, style=ft.ButtonStyle(bgcolor=OK_GREEN, color="white"))], actions_alignment=ft.MainAxisAlignment.END))

    def trade_window(self, one=None):
        """A trade that you type in yourself."""
        kit, c = self.kit, self.calc()
        cur = one["cur"] if one else next((t["cur"] for t in self.trades if t["acc"] == "typed"), c["account"])
        state = {"side": "sell" if one and one["side"] < 0 else "buy", "won": "lost" if one and one["net"] < 0 else "won", "own": one["own"] if one else "", "plan": one["plan"] if one else "", "feel": one["feel"] if one else "", "day": forex.local_day(one["out"]) if one else datetime.date.today()}
        recent = list(dict.fromkeys(mt5_link.plain(t["sym"]) for t in self.trades))[:5] or ["XAUUSD", "EURUSD", "GBPUSD"]
        symbol = kit.dlg_field(label="What did you trade?", value=one["sym"] if one else recent[0], max_length=20, capitalization=ft.TextCapitalization.CHARACTERS)
        amount = kit.dlg_field(label=f"How much, in {'cents (USC)' if cur == 'USC' else cur}", value=f"{abs(one['net']):g}" if one else "", keyboard_type=ft.KeyboardType.NUMBER, max_length=12)
        lots = kit.dlg_field(label="Lot size (optional)", value=f"{one['lots']:g}" if one and one["lots"] else "", keyboard_type=ft.KeyboardType.NUMBER, max_length=8)
        note = kit.dlg_field(label="Note (optional)", value=one["note"] if one else "", max_length=300, multiline=True, min_lines=1, max_lines=4)
        wrong, days = ft.Text("", color="red", size=12, visible=False), ft.Row([], wrap=True, spacing=6, run_spacing=6)

        def two(key, options):
            row = ft.Row([], spacing=8)

            def paint():
                def choose(value):
                    def go(e):
                        state[key] = value
                        paint()
                        kit.redraw()
                    return go
                row.controls = [ft.Container(ft.Text(words, size=14, color="white" if state[key] == value else PURPLE, weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER), on_click=choose(value), ink=True, expand=True, height=40, border_radius=12, alignment=CENTRE, bgcolor=colour if state[key] == value else ft.Colors.with_opacity(0.08, PURPLE), border=ft.Border.all(1, colour if state[key] == value else EDGE)) for value, words, colour in options]
            paint()
            return row

        def paint_days():
            today = datetime.date.today()

            def choose(d):
                def go(e):
                    state["day"] = d
                    paint_days()
                    kit.redraw()
                return go
            near = [(today, "Today"), (today - datetime.timedelta(days=1), "Yesterday"), *((today - datetime.timedelta(days=k), (today - datetime.timedelta(days=k)).strftime("%a %d").replace(" 0", " ")) for k in range(2, 6))]
            if state["day"] not in [d for d, _w in near]:
                near.append((state["day"], f"{state['day'].day} {state['day'].strftime('%b')}"))
            days.controls = [self._white_chip(words, d == state["day"], choose(d)) for d, words in near]
        paint_days()

        def pick(name):
            def go(e):
                symbol.value = name
                kit.redraw()
            return go

        async def save(e):
            value, name = kit.to_number(amount.value), " ".join((symbol.value or "").split())
            if not name:
                wrong.value, wrong.visible = "Type what you traded.", True
                kit.redraw()
                return
            if value <= 0:
                wrong.value, wrong.visible = "Type how much you won or lost.", True
                kit.redraw()
                return
            now = datetime.datetime.now()
            at = one["out"] if one and forex.local_day(one["out"]) == state["day"] else int(datetime.datetime.combine(state["day"], now.time()).timestamp())
            new = forex.by_hand(one["id"][2:] if one else int(time.time() * 1000), name, 1 if state["side"] == "buy" else -1, -value if state["won"] == "lost" else value, at, cur, forex.typed_price(lots.value), module=state["own"], note=note.value, plan=state["plan"], feel=state["feel"])
            self.trades = sorted([t for t in self.trades if not one or t["id"] != one["id"]] + [new], key=lambda t: (-t["out"], t["id"]))[:forex.KEEP]
            if state["own"]:
                await self._name([new["id"]], new["own"])
            else:
                await self.keep_trades()
            await self.put(acc="typed")
            self.month = (state["day"].year, state["day"].month)
            kit.page.pop_dialog()
            kit.snack("It is in your journal.", color=OK_GREEN, seconds=3)
            await kit.refresh_open_page()

        async def drop(e):
            self.trades = [t for t in self.trades if t["id"] != one["id"]]
            await self.keep_trades()
            kit.page.pop_dialog()
            await kit.refresh_open_page()
        head = lambda words: ft.Text(words, size=13, color=PURPLE, weight=ft.FontWeight.BOLD)
        kit.show_dialog(ft.AlertDialog(scrollable=True, modal=True, bgcolor="#FFFFFF", title=ft.Text("Change the trade" if one else "A trade", color=PURPLE, weight=ft.FontWeight.BOLD), content=ft.Container(ft.Column([
            symbol, ft.Row([self._white_chip(x, False, pick(x)) for x in recent], wrap=True, spacing=6, run_spacing=6), two("side", (("buy", "Buy", BLUE), ("sell", "Sell", "#AD1457"))), two("won", (("won", "Won", OK_GREEN), ("lost", "Lost", "#C62828"))), amount, lots,
            head("When was it closed?"), days, head("Which strategy did you use?"), self._strategy_picker(state), head("Did you keep to your plan?"), self._choice(state, "plan", (("yes", "Yes"), ("no", "No"))), head("How did you feel?"), self._choice(state, "feel", forex.FEELINGS), note, wrong], spacing=9, tight=True), width=310),
            actions=([ft.TextButton("Delete", on_click=drop, style=ft.ButtonStyle(color="#C62828"))] if one else []) + [ft.TextButton("Cancel", on_click=lambda e: kit.page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE)), ft.ElevatedButton("Save", on_click=save, style=ft.ButtonStyle(bgcolor=OK_GREEN, color="white"))], actions_alignment=ft.MainAxisAlignment.END))

    # ==================================================================
    # EAS AND STRATEGIES
    # ==================================================================
    async def refresh_modules(self):
        await self.load()
        kit, (_acc, cur) = self.kit, self.account()
        mine = self.mine(self.reach)
        there = forex.modules(mine)
        body = [*self.which("reach")]
        if not there:
            body.append(kit.panel([ft.Text("No closed trades in this time.", size=14, color=SOFT)]))
            kit.bodies["Modules"].controls = body
            return
        earn, lose = sum(m[1]["net"] > 0 for m in there), sum(m[1]["net"] < 0 for m in there)
        most = max(abs(m[1]["net"]) for m in there) or 1

        def row(name, n):
            async def go(e):
                self.only, self.many = name, SHOWN
                await kit.open_page("Module")
            share = abs(n["net"]) / most
            return ft.Container(ft.Column([
                ft.Row([ft.Text(name, size=14, color="white", weight=ft.FontWeight.BOLD, expand=True, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS), ft.Text(self.money(n["net"], cur, True), size=15, color=self.tint(n["net"]), weight=ft.FontWeight.W_800)], spacing=8),
                ft.Row([ft.Container(expand=max(1, round(share * 100)), height=5, border_radius=3, bgcolor=GREEN if n["net"] >= 0 else RED), *([ft.Container(expand=max(1, round((1 - share) * 100)))] if share < 0.995 else [])], spacing=0),
                ft.Text(f"{n['n']} trade{'s' if n['n'] != 1 else ''}, {n['rate']:.0f}% won, {'no loss yet' if n['factor'] is None else 'factor ' + forex.factor_words(n)}" + (f", {n['r']:+.2f}R each".replace("-", "−") if n["r"] is not None and n["r_n"] * 2 >= n["n"] else ""), size=12, color=SOFT)], spacing=4, tight=True), on_click=go, ink=True, border_radius=12, padding=ft.Padding(left=2, right=2, top=6, bottom=6))
        total = forex.numbers(mine)
        body.append(kit.panel([ft.Text(f"{len(there)} EAs and strategies: {earn} earn, {lose} lose" if len(there) > 1 else "One EA or strategy", size=14, color="white", weight=ft.FontWeight.BOLD), self.figures([(self.money(total["net"], cur, True), "Together", self.tint(total["net"])), (f"{total['rate']:.0f}%", "Won", None), (forex.factor_words(total), "Profit factor", None), (self.money(total["down"], cur), "Deepest fall", RED if total["down"] else None)])], spacing=10))
        body.append(kit.panel([row(name, n) for name, n, _t in there], spacing=5))
        if any(m[1]["n"] < 20 for m in there):
            body.append(self.small_print("With fewer than 20 trades an EA can just have been lucky, or unlucky."))
        kit.bodies["Modules"].controls = body
        self.start()

    async def refresh_module(self):
        """One EA (or one module of it), or one strategy of your own, with its trades."""
        await self.load()
        kit, (_acc, cur) = self.kit, self.account()
        one = next((m for m in forex.modules(self.mine(self.reach)) if m[0] == self.only), None)
        body = kit.bodies["Module"]
        body.controls = self.which("reach", accounts=False)
        if one is None:
            body.controls.append(kit.panel([ft.Text(self.only or "", size=18, color="white", weight=ft.FontWeight.W_800), ft.Text("No closed trades in this time.", size=14, color=SOFT)]))
        else:
            body.controls += self._one_module(one, cur)
        self.start()

    def _one_module(self, one, cur):
        kit, (name, n, trades) = self.kit, one

        async def more(e):
            self.many += 50
            await kit.refresh_open_page()
        cells = [(f"{n['n']}", "Trades", None), (f"{n['rate']:.0f}%", "Won", None), (forex.factor_words(n), "Profit factor", None), (self.money(n["win"], cur), "Usual win", GREEN), (self.money(n["lose"], cur), "Usual loss", RED), (self.money(n["down"], cur), "Deepest fall", None), (self.money(n["best"], cur, True), "Best trade", None), (self.money(n["worst"], cur, True), "Worst trade", None), (str(n["lost_in_row"]), "Lost in a row", None)]
        if n["r"] is not None:
            cells += [(f"{n['r']:+.2f}R".replace("-", "−"), "Each trade", self.tint(n["r"])), (f"{n['r_sum']:+.1f}R".replace("-", "−"), "All together", self.tint(n["r_sum"]))]
        rows = [self.trade_row(t, cur) for t in trades[:self.many]] + ([ft.Row([kit.link_button(f"Show more ({len(trades) - self.many})", more)], alignment=ft.MainAxisAlignment.CENTER)] if len(trades) > self.many else [])
        return [kit.panel([ft.Text(name, size=18, color="white", weight=ft.FontWeight.W_800), ft.Text(self.money(n["net"], cur, True), size=30, color=self.tint(n["net"]), weight=ft.FontWeight.W_800), ft.Text(SPAN[self.reach], size=12, color=SOFT), self.hill(forex.curve(trades, 48)), self.figures(cells)], spacing=9), kit.panel(rows, spacing=5)]

    # ==================================================================
    # THE MONEY WITH A BROKER
    # ==================================================================
    def broker_now(self):
        """[(name, money, account, when), ...]"""
        return forex.lies_there(self.balances, (self.link or {}).get("accounts"))

    async def lines_for_owning(self):
        """What lies with the brokers, as lines for the page "What I own"."""
        if not self.ready:
            await self.load()
        own, out = countries.money().code, []
        for name, amount, cur, _on in self.broker_now() if self.on else ():
            worth = forex.worth(amount, cur, own, self.rates)
            if worth and worth >= 1:
                out.append({"id": "", "kind": "broker", "title": name, "amount": float(round(worth)), "page": "Broker"})
        return out

    async def refresh_broker(self):
        await self.load()
        kit, own = self.kit, countries.money()
        book, now = forex.ledger(self.moves), self.broker_now()
        money = lambda v: f"{own.sign}\u00a0•••••" if self.hidden else ("−" if v < 0 else "") + kit.naira(abs(float(round(v))))
        dollars = lambda v: "•••••" if self.hidden else forex.written(v, "USD")
        worth = [forex.worth(a, cur, own.code, self.rates) for _n, a, cur, _o in now]
        there = sum(w for w in worth if w)

        def line(words, value, more="", colour="white"):
            return self._figure(words, value, colour, more)
        rate = lambda r: f"1 dollar for {rates.written(r, own.code)}" if r and own.code != "USD" and not self.hidden else ""
        rows = [kit.panel_title("What trading brought you, in your own money")]
        if not self.moves and not now:
            rows.append(ft.Text(f"Write down what you put in and what you took out, in {own.code} and in dollars. Then you see what a dollar really cost you, and whether trading brought you anything.", size=13, color=SOFT))
        else:
            total = book["out"] + there - book["in"]
            rows += [line("I put in", money(book["in"]), ", ".join(x for x in (dollars(book["usd_in"]), rate(book["rate_in"])) if x)), line("I took out", money(book["out"]), ", ".join(x for x in (dollars(book["usd_out"]), rate(book["rate_out"])) if x)), line("It lies there now", money(there) if all(w is not None for w in worth) else "no rate today", "at today's rate" if now else "")]
            if self.moves and (now or book["out"]):
                rows += [ft.Container(height=1, bgcolor=ft.Colors.with_opacity(0.35, ft.Colors.WHITE)), line("All together", ("+" if total > 0.5 and not self.hidden else "") + money(total), "taken out, plus what is there, minus what you put in", self.tint(total))]
        rows.append(ft.Row([kit.small_button("I put money in", ft.Icons.SOUTH_WEST_ROUNDED, BLUE, lambda e: self.move_window("in")), kit.small_button("I took money out", ft.Icons.NORTH_EAST_ROUNDED, OK_GREEN, lambda e: self.move_window("out"))], wrap=True, spacing=8, run_spacing=8))
        body = [kit.panel(rows, spacing=9), *self._from_mt5()]

        def balance_row(b):
            def go(e):
                self.balance_window(b)
            return ft.Container(ft.Row([kit.icon_tile(ft.Icons.ACCOUNT_BALANCE_WALLET_ROUNDED, "#80E8D0", 36), ft.Column([ft.Text(b["who"], size=14, color="white", weight=ft.FontWeight.BOLD), ft.Text("Typed in by you", size=12, color=SOFT)], spacing=0, tight=True, expand=True), ft.Text(self.money(b["amount"], b["cur"]), size=14, color="white", weight=ft.FontWeight.BOLD)], spacing=10), on_click=go, ink=True, border_radius=12, padding=ft.Padding(left=2, right=2, top=4, bottom=4))
        linked = [ft.Row([kit.icon_tile(ft.Icons.LINK_ROUNDED, "#B39DDB", 36), ft.Column([ft.Text(name, size=14, color="white", weight=ft.FontWeight.BOLD), ft.Text(f"From MT5, {day_words(on)}", size=12, color=SOFT)], spacing=0, tight=True, expand=True), ft.Text(self.money(a, cur), size=14, color="white", weight=ft.FontWeight.BOLD)], spacing=10) for name, a, cur, on in now if not isinstance(on, str)]
        body.append(kit.panel([kit.panel_title("It lies there now"), *linked, *[balance_row(b) for b in self.balances], *([] if linked or self.balances else [ft.Text("Nothing is written down yet.", size=13, color=SOFT)]), ft.Row([kit.small_button("Add an account", ft.Icons.ADD_ROUNDED, OK_GREEN, lambda e: self.balance_window())]),
                               ft.Text("It also counts in \"What I own\". Demo accounts don't count.", size=12, color=SOFT)], spacing=7))
        if self.moves:
            def move_row(m):
                def go(e):
                    self.move_window(m["kind"], m)
                d = datetime.date.fromisoformat(m["on"])
                each = rates.written(m["mine"] / m["theirs"], own.code) if m["mine"] and own.code != "USD" and not self.hidden else ""
                return ft.Container(ft.Row([kit.icon_tile(ft.Icons.SOUTH_WEST_ROUNDED if m["kind"] == "in" else ft.Icons.NORTH_EAST_ROUNDED, "#64B5F6" if m["kind"] == "in" else GREEN, 36), ft.Column([ft.Text(f"{dollars(m['theirs'])} {'put in' if m['kind'] == 'in' else 'taken out'}", size=14, color="white", weight=ft.FontWeight.BOLD), ft.Text(", ".join(x for x in (f"{d.day} {d.strftime('%b')} {d.year}", m["who"]) if x), size=12, color=SOFT)], spacing=0, tight=True, expand=True),
                                            ft.Column([ft.Text(money(m["mine"]), size=14, color="white", weight=ft.FontWeight.BOLD), *([ft.Text(f"{each} each", size=11, color=SOFT)] if each else [])], spacing=0, tight=True, horizontal_alignment=ft.CrossAxisAlignment.END)], spacing=10), on_click=go, ink=True, border_radius=12, padding=ft.Padding(left=2, right=2, top=4, bottom=4))
            body.append(kit.panel([kit.panel_title("In and out")] + [move_row(m) for m in self.moves[:60]], spacing=5))
        kit.bodies["Broker"].controls = body

    def _from_mt5(self):
        """Money that MT5 saw coming or going, and for which nobody has typed in the own money yet."""
        kit, known, out = self.kit, {m["id"] for m in self.moves} | set(self.set.get("not_mine") or ()), []
        for one in (self.link or {}).get("accounts", {}).values():
            if one.get("demo"):
                continue
            for c in one.get("cash") or ():
                if c["id"] not in known and abs(c["amount"]) > 0:
                    usd = forex.worth(abs(c["amount"]), one["cur"], "USD", self.rates or {"USD": 1.0})
                    if usd and not forex.typed_already(self.moves, "in" if c["amount"] > 0 else "out", usd, c["at"]):
                        out.append({"id": c["id"], "kind": "in" if c["amount"] > 0 else "out", "mine": 0.0, "theirs": round(usd, 2), "on": datetime.date.fromtimestamp(c["at"]).isoformat(), "who": one["srv"].split("-")[0]})
        if not out:
            return []

        def row(m):
            def go(e):
                self.move_window(m["kind"], m, new=True)
            d = datetime.date.fromisoformat(m["on"])
            return ft.Container(ft.Row([ft.Icon(ft.Icons.EDIT_ROUNDED, color=GOLD, size=18), ft.Text(f"{forex.written(m['theirs'], 'USD')} {'put in' if m['kind'] == 'in' else 'taken out'} on {d.day} {d.strftime('%b')}", size=14, color="white", weight=ft.FontWeight.BOLD, expand=True), ft.Icon(ft.Icons.CHEVRON_RIGHT_ROUNDED, color=SOFT, size=20)], spacing=10), on_click=go, ink=True, border_radius=12, padding=ft.Padding(left=2, right=2, top=6, bottom=6))
        return [kit.panel([ft.Text(f"MT5 saw this. How much was it in {countries.money().code}?", size=14, color="white", weight=ft.FontWeight.BOLD)] + [row(m) for m in out[:6]], spacing=4)]

    def move_window(self, kind, one=None, new=False):
        kit, own, put_in = self.kit, countries.money(), kind == "in"
        state = {"on": one["on"] if one else datetime.date.today().isoformat()}
        mine = kit.dlg_field(label=f"{'I paid' if put_in else 'I got'}, in {own.code}", value=f"{one['mine']:g}" if one and one["mine"] else "", keyboard_type=ft.KeyboardType.NUMBER, max_length=15)
        theirs = kit.dlg_field(label=f"{'Came in' if put_in else 'Went out'} at the broker, in dollars", value=f"{one['theirs']:g}" if one else "", keyboard_type=ft.KeyboardType.NUMBER, max_length=12)
        who = kit.dlg_field(label="Broker (optional)", value=(one or {}).get("who") or next((m["who"] for m in self.moves if m["who"]), ""), max_length=30, capitalization=ft.TextCapitalization.WORDS)
        on = kit.dlg_field(label="Day (year-month-day)", value=state["on"], max_length=10)
        told, wrong = ft.Text("", size=13, color=PURPLE, weight=ft.FontWeight.BOLD), ft.Text("", color="red", size=12, visible=False)

        def count(e=None):
            a, b = kit.to_number(mine.value), forex.typed_price(theirs.value)
            told.value = ""
            if a > 0 and b > 0 and own.code != "USD":
                usual = rates.worth(self.rates or {}, "USD", own.code)
                told.value = f"One dollar for {rates.written(a / b, own.code)}." + (f" Today's bank rate is {rates.written(usual, own.code)}." if usual else "")
            if e is not None:
                kit.redraw()
        mine.on_change = theirs.on_change = count
        count()

        async def save(e):
            a, b = kit.to_number(mine.value), forex.typed_price(theirs.value)
            try:
                day = datetime.date.fromisoformat((on.value or "").strip())
            except ValueError:
                day = None
            problem = "Type how much it was in dollars." if b <= 0 else "Type the day like 2027-01-31." if day is None or day > datetime.date.today() else ""
            if problem:
                wrong.value, wrong.visible = problem, True
                kit.redraw()
                return
            m = {"id": one["id"] if one else f"m{int(time.time() * 1000)}", "kind": kind, "mine": a, "theirs": b, "on": day.isoformat(), "who": " ".join((who.value or "").split())}
            await self._keep_moves([x for x in self.moves if x["id"] != m["id"]] + [m])

        async def drop(e):
            if new:  # MT5 saw it, but it isn't your money (a bonus, for instance)
                await self.put(not_mine=[*(self.set.get("not_mine") or ()), one["id"]][-200:])
            await self._keep_moves([x for x in self.moves if x["id"] != one["id"]])
        kit.show_dialog(ft.AlertDialog(scrollable=True, modal=True, bgcolor="#FFFFFF", title=ft.Text("Money put in" if put_in else "Money taken out", color=PURPLE, weight=ft.FontWeight.BOLD), content=ft.Container(ft.Column([mine, theirs, told, who, on, wrong], spacing=10, tight=True), width=300),
                                       actions=([ft.TextButton("Not mine" if new else "Delete", on_click=drop, style=ft.ButtonStyle(color="#C62828"))] if one else []) + [ft.TextButton("Cancel", on_click=lambda e: kit.page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE)), ft.ElevatedButton("Save", on_click=save, style=ft.ButtonStyle(bgcolor=OK_GREEN, color="white"))], actions_alignment=ft.MainAxisAlignment.END))

    async def _keep_moves(self, moves):
        self.moves = forex.sound_moves(moves)
        await self.kit.prefs.set("broker_moves", json.dumps(self.moves, ensure_ascii=False, separators=(",", ":")))
        self.kit.page.pop_dialog()
        await self.kit.refresh_open_page()

    def balance_window(self, one=None):
        kit, state = self.kit, {"cur": one["cur"] if one else "USD"}
        who = kit.dlg_field(label="Name of the broker", value=one["who"] if one else "", max_length=30, capitalization=ft.TextCapitalization.WORDS)
        amount = kit.dlg_field(label="How much lies there?", value=f"{one['amount']:g}" if one else "", keyboard_type=ft.KeyboardType.NUMBER, max_length=12)
        row = ft.Row([], wrap=True, spacing=6, run_spacing=6)

        def paint():
            def choose(c):
                def go(e):
                    state["cur"] = c
                    paint()
                    kit.redraw()
                return go
            row.controls = [self._white_chip("Cents (USC)" if c == "USC" else c, state["cur"] == c, choose(c)) for c in dict.fromkeys(("USD", "USC", "EUR", "GBP", *([countries.money().code] if countries.money().code in forex.ACCOUNTS else [])))]
        paint()

        async def change(new):
            rest = [b for b in self.balances if not one or b["id"] != one["id"]]
            self.balances = rest + ([new] if new else [])
            await kit.prefs.set("broker_balances", json.dumps(self.balances, ensure_ascii=False, separators=(",", ":")))
            kit.page.pop_dialog()
            await kit.refresh_open_page()

        async def save(e):
            await change({"id": one["id"] if one else f"b{int(time.time() * 1000)}", "who": " ".join((who.value or "").split()) or "Broker", "cur": state["cur"], "amount": forex.typed_price(amount.value), "on": datetime.date.today().isoformat()})

        async def drop(e):
            await change(None)
        kit.show_dialog(ft.AlertDialog(scrollable=True, modal=True, bgcolor="#FFFFFF", title=ft.Text("My account there", color=PURPLE, weight=ft.FontWeight.BOLD), content=ft.Container(ft.Column([who, amount, row], spacing=11, tight=True), width=300),
                                       actions=([ft.TextButton("Delete", on_click=drop, style=ft.ButtonStyle(color="#C62828"))] if one else []) + [ft.TextButton("Cancel", on_click=lambda e: kit.page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE)), ft.ElevatedButton("Save", on_click=save, style=ft.ButtonStyle(bgcolor=OK_GREEN, color="white"))], actions_alignment=ft.MainAxisAlignment.END))

    # ==================================================================
    # THE CLOCK AND THE NEWS
    # ==================================================================
    async def refresh_market(self):
        await self.load()
        kit, now = self.kit, time.time()
        words, more = forex.market_words(now, clock)
        midnight = datetime.datetime.combine(datetime.date.today(), datetime.time()).timestamp()
        hour = int((now - midnight) // 3600)
        colours = {"Sydney": "#4DD0E1", "Tokyo": "#F48FB1", "London": "#90CAF9", "New York": "#81C784"}

        def busy(city, begin, end, h):
            at = midnight + h * 3600 + 1800
            there = datetime.datetime.fromtimestamp(at + forex.ahead(city, at) * 3600, forex.UTC).hour
            return begin <= there < end

        def track(city, begin, end):
            cells = [ft.Container(expand=True, height=18, bgcolor=ft.Colors.with_opacity(0.92 if h == hour else 0.72, colours[city]) if busy(city, begin, end, h) else ft.Colors.with_opacity(0.30 if h == hour else 0.08, ft.Colors.WHITE), border_radius=3) for h in range(24)]
            hours = next((s for s in forex.sessions(now) if s["city"] == city), None)
            return ft.Column([ft.Row([ft.Text(city, size=13, color="white", weight=ft.FontWeight.BOLD, expand=True), ft.Text(f"{clock(hours['from'])} to {clock(hours['to'])}" if hours else "", size=12, color=SOFT)]), ft.Row(cells, spacing=1)], spacing=3, tight=True)
        scale = ft.Row([ft.Text(x, size=10, color=SOFT, expand=True, text_align=a) for x, a in (("12 AM", ft.TextAlign.LEFT), ("6 AM", ft.TextAlign.LEFT), ("12 PM", ft.TextAlign.LEFT), ("6 PM", ft.TextAlign.LEFT))], spacing=0)
        both = [h for h in range(24) if busy("London", 8, 17, h) and busy("New York", 8, 17, h)]
        best = f"London and New York are open together from {clock(midnight + both[0] * 3600)} to {clock(midnight + (both[-1] + 1) * 3600)}. Then gold and the dollar move most, and spreads are small." if both and both[-1] - both[0] == len(both) - 1 else ""
        panel = kit.panel([ft.Text(words, size=18, color="white", weight=ft.FontWeight.W_800), *([ft.Text(more, size=13, color=SOFT)] if more else []), *[track(*c) for c in forex.CITIES], scale, *([ft.Text(best, size=12, color=SOFT)] if best else []), ft.Text("On your own clock. Bank holidays can change the hours. Bitcoin trades day and night.", size=11, color=SOFT)], spacing=9)

        def line(n):
            near = n["at"] - now < 86400
            return ft.Row([ft.Container(ft.Column([ft.Text(datetime.datetime.fromtimestamp(n["at"]).strftime("%d").lstrip("0"), size=17, color=ORANGE if near else GOLD, weight=ft.FontWeight.W_800), ft.Text(datetime.datetime.fromtimestamp(n["at"]).strftime("%b"), size=11, color=SOFT)], spacing=-2, tight=True, horizontal_alignment=MIDDLE), width=40),
                           ft.Column([ft.Text(n["title"], size=14, color="white", weight=ft.FontWeight.BOLD), ft.Text(f"{datetime.datetime.fromtimestamp(n['at']).strftime('%a')} {clock(n['at'])}, {forex.soon(n['at'], now)}. Moves {n['for']}", size=12, color=SOFT)], spacing=0, tight=True, expand=True)], spacing=10, tooltip=n["about"])

        async def bell(e):
            on = bool(e.control.value)
            await self.put(bell=1 if on else 0)
            if on:
                kit.ask_permission()
                kit.snack("Your phone tells you 30 minutes before.", color=OK_GREEN, seconds=4)
            kit.alarms_changed()
        news = forex.news(now, 8, self.days)
        tell = [ft.Row([ft.Column([ft.Text("Tell me 30 minutes before", size=14, color="white", weight=ft.FontWeight.BOLD), ft.Text("Then you can look at your open trades", size=12, color=SOFT)], spacing=0, tight=True, expand=True), ft.Switch(value=bool(self.set.get("bell")), on_change=bell, active_color="#43A047")])] if kit.can_ring() else []
        kit.bodies["Market"].controls = [panel, kit.panel([kit.panel_title("The big news"), *tell, *[line(n) for n in news],
                                                                ft.Text("Dates from the calendars of the US labour office, the Fed, the ECB and the Bank of England. They can change a date: then the app gets the new one, when it has internet.", size=11, color=SOFT)], spacing=9)]
        if not self.asked_days and now - float(self.set.get("days_at") or 0) > 7 * 86400:
            self.asked_days = True
            asyncio.create_task(self.newer_days())

    async def newer_days(self):
        """Once a week: did somebody change a date?"""
        try:
            text = await asyncio.to_thread(rates.ask, forex.OUR_DAYS)
            days = forex.sound_days(text)
        except Exception:
            return  # without internet the dates in the app are good enough
        if days:
            await self.kit.prefs.set("news_days", json.dumps({"days": days}, separators=(",", ":")))
            await self.put(days_at=int(time.time()))
            if days != self.days:
                self.days = days
                self.kit.alarms_changed()
                await self.kit.refresh_if_open("Market")

    async def coming_news(self, since):
        """The notices before the big news, for the phone's alarms."""
        if not self.ready:
            await self.load()
        if not self.on or not self.set.get("bell"):
            return []
        return [{"key": f"news:{int(at)}", "when": datetime.datetime.fromtimestamp(at), "title": title, "body": body, "page": "Market"} for at, title, body in forex.bells(since.timestamp(), days=self.days)]

    # ==================================================================
    # THE LINK TO MT5
    # ==================================================================
    async def refresh_link(self):
        await self.load()
        kit, link, body = self.kit, self.link, self.kit.bodies["MT5"]

        async def begin(e):
            await self.make_link()
        if link is None:
            body.controls = [kit.panel([
                ft.Row([ft.Icon(ft.Icons.LINK_ROUNDED, size=46, color="#B39DDB")], alignment=ft.MainAxisAlignment.CENTER), ft.Text("Why link your MT5?", size=19, color="white", weight=ft.FontWeight.W_800, text_align=ft.TextAlign.CENTER),
                self._why(),
                ft.Container(height=1, bgcolor=ft.Colors.with_opacity(0.16, ft.Colors.WHITE)),
                ft.Text("How it works", size=15, color="white", weight=ft.FontWeight.BOLD),
                ft.Text("A small helper runs in MT5 on your PC, laptop or VPS. When a trade is closed, it sends it to this phone, with the name of the EA that opened it. An EA with several modules shows each module by its own name.", size=13, color=SOFT),
                self._points((ft.Icons.BLOCK_ROUNDED, "It only reads. It can't trade, and it doesn't touch your EAs"), (ft.Icons.KEY_OFF_ROUNDED, "It never asks for your password"), (ft.Icons.LOCK_ROUNDED, "Your trades travel locked: only this phone can read them"), (ft.Icons.POWER_SETTINGS_NEW_ROUNDED, "MT5 doesn't have to run all day: the next time it is opened, everything comes along")),
                kit.wide_button("Begin", ft.Icons.ARROW_FORWARD_ROUNDED, OK_GREEN, begin), self.small_print("You need MT5 on a PC, laptop or VPS once. The MT5 app on a phone can't do this.")], spacing=12)]
            return
        body.controls = [*self._linked(link), *self._steps(link), self._end()]
        self.start()

    @staticmethod
    def _points(*points):
        return ft.Column([ft.Row([ft.Icon(icon, color=GREEN, size=19), ft.Text(words, size=13, color="white", expand=True)], spacing=10, vertical_alignment=ft.CrossAxisAlignment.START) for icon, words in points], spacing=8, tight=True)

    def _linked(self, link):
        kit, there = self.kit, link["accounts"]
        if not there:
            self.waiting = ft.Text("It looks every few seconds. You can also close this page.", size=12, color=SOFT)
            return [kit.panel([ft.Row([ft.ProgressRing(width=18, height=18, stroke_width=2.5, color=GOLD), ft.Text("Waiting for your MT5", size=16, color="white", weight=ft.FontWeight.BOLD, expand=True)], spacing=12), self.waiting], spacing=6)]

        def row(one):
            count = sum(t["acc"] == one["acc"] for t in self.trades)
            return ft.Row([kit.icon_tile(ft.Icons.CHECK_CIRCLE_ROUNDED, GREEN, 38), ft.Column([ft.Text(f"{one['srv']} …{one['acc']}", size=14, color="white", weight=ft.FontWeight.BOLD), ft.Text(f"{count} trades" + (", a demo account" if one.get("demo") else "") + f". Last message {day_words(one['at']).replace('Today, ', 'at ').replace('Yesterday', 'yesterday')}", size=12, color=SOFT)], spacing=0, tight=True, expand=True)], spacing=10)

        async def look(e):
            n = await self.look(True)
            if n is not None:
                kit.snack(f"{n} new trades." if n > 1 else "One new trade." if n == 1 else "Nothing new.", color=OK_GREEN, seconds=3)
            await kit.refresh_open_page()
        return [kit.panel([ft.Text("Linked", size=17, color=GREEN, weight=ft.FontWeight.W_800), *[row(one) for one in there.values()], ft.Row([kit.small_button("Look now", ft.Icons.REFRESH_ROUNDED, BLUE, look)])], spacing=9)]

    def _steps(self, link):
        kit, done = self.kit, bool(link["accounts"])

        async def send(e):
            if not await self.send_helper():
                kit.snack("Your phone could not open its share list. Use the code instead.", color="#C62828", seconds=6)

        async def copy_code(e):
            await kit.copy(link["key"])
            kit.snack("The code is copied.", color=OK_GREEN, seconds=3)

        async def copy_address(e):
            await kit.copy(mt5_link.ADDRESS)
            kit.snack("The address is copied.", color=OK_GREEN, seconds=3)

        def step(n, title, words, *more):
            return ft.Row([ft.Container(ft.Text(str(n), size=14, color=INK, weight=ft.FontWeight.W_900), width=28, height=28, border_radius=14, bgcolor=GOLD, alignment=CENTRE), ft.Column([ft.Text(title, size=14, color="white", weight=ft.FontWeight.BOLD), ft.Text(words, size=13, color=SOFT), *more], spacing=5, tight=True, expand=True)], spacing=12, vertical_alignment=ft.CrossAxisAlignment.START)
        code = ft.Container(ft.Text(link["key"], size=14, color=GOLD, weight=ft.FontWeight.BOLD, selectable=True, font_family="monospace"), bgcolor=ft.Colors.with_opacity(0.35, ft.Colors.BLACK), border_radius=8, padding=ft.Padding(left=10, right=10, top=6, bottom=6))
        return [kit.panel([
            kit.panel_title("For one more MT5: the same steps again" if done else "You do this once"),
            step(1, "Send the helper to your PC or VPS", "To yourself: by WhatsApp, Telegram, e-mail or Google Drive. Your code is in the file already.", ft.Row([kit.small_button("Send the helper", ft.Icons.IOS_SHARE_ROUNDED, "#8E24AA", send)])),
            step(2, "Put it into MT5", "On the PC, in MT5: File, Open Data Folder, then MQL5, then Experts. Copy the file in there. Open it with a double click, and press F7 (Compile)."),
            step(3, "Allow the address", "In MT5: Tools, Options, then the tab Expert Advisors (or Experts). Tick \"Allow WebRequest for listed URL\" and add this address:", ft.Text(mt5_link.ADDRESS, size=12, color=GOLD, selectable=True), ft.Row([kit.link_button("Copy the address", copy_address)])),
            step(4, "Put it on a chart of its own", "In MT5: File, New Chart. Then drag Linton_Link from the Navigator onto that chart, and press OK. It doesn't need Algo Trading."),
            step(5, "That's it", "After a few seconds your trades are here. The corner of the chart says \"Linked\"."),
            ft.Container(height=1, bgcolor=ft.Colors.with_opacity(0.16, ft.Colors.WHITE)),
            ft.Text("Your code, when a chart asks for it. Give it to nobody: with it somebody could read your trades.", size=12, color=SOFT), ft.Row([code, ft.IconButton(ft.Icons.COPY_ROUNDED, icon_color=GOLD, icon_size=20, on_click=copy_code, tooltip="Copy the code")], wrap=True, spacing=6)], spacing=14)]

    def _end(self):
        kit = self.kit

        def ask(e):
            async def yes(ev):
                kit.page.pop_dialog()
                await self.end_link()
            kit.show_dialog(ft.AlertDialog(scrollable=True, bgcolor="#FFFFFF", title=ft.Text("End the link?", color=PURPLE, weight=ft.FontWeight.BOLD), content=ft.Container(ft.Text("The code stops working, and what lies on the internet is deleted. The trades in your journal stay.", size=14, color=DARK), width=290),
                                           actions=[ft.TextButton("Keep it", on_click=lambda ev: kit.page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE)), ft.ElevatedButton("End it", on_click=yes, style=ft.ButtonStyle(bgcolor="#C62828", color="white"))], actions_alignment=ft.MainAxisAlignment.END))
        return ft.Row([ft.TextButton("End the link", on_click=ask, style=ft.ButtonStyle(color=SOFT))], alignment=ft.MainAxisAlignment.CENTER)

    async def _there(self, work, *args):
        """One visit to the place, beside the app."""
        if self.post is None:
            self.post = live_ajo.Post()
        return await asyncio.to_thread(work, self.post, *args)

    async def make_link(self):
        kit = self.kit
        kit.snack("One moment ...", color=PURPLE, seconds=2)
        try:
            self.link = {**await self._there(mt5_link.lay_down, mt5_link.new_link(datetime.datetime.now()), self._limits_for_mt5()), "laid": int(time.time())}
        except (live_ajo.Away, live_ajo.No):
            self.link = None
            kit.snack("That did not work. Is there internet?", color="#C62828", seconds=5)
            return
        await self.keep_link()
        await kit.refresh_open_page()

    def _limits_for_mt5(self):
        return {acc: self.limit_of(acc) for acc in (self.set.get("limits") or {}) if str(acc).isdigit()} if isinstance(self.set.get("limits"), dict) else {}

    async def tell_limits(self):
        """Your limits go to the helper, so that MT5 can warn you as well."""
        if not self.link:
            return
        try:
            self.link = {**await self._there(mt5_link.lay_down, self.link, self._limits_for_mt5()), "laid": int(time.time())}
            await self.keep_link()
        except (live_ajo.Away, live_ajo.No):
            self.link["laid"] = 0  # the next time it looks, it tells them

    async def end_link(self):
        link, self.link = self.link, None
        await self.keep_link()
        await self.kit.refresh_open_page()
        try:
            await self._there(mt5_link.take_away, link)
        except (live_ajo.Away, live_ajo.No) as ex:
            self.kit.problem("Link to MT5", ex)

    async def send_helper(self):
        import mt5_helper
        data = mt5_link.helper(mt5_helper.SOURCE, self.link["key"]).encode("utf-8")
        if await self.kit.share_file(data, mt5_link.FILE, "text/plain", "The helper for MT5. It sends my closed trades to my app. Put it into MQL5, Experts."):
            return True
        return bool(await self.kit.save_file(data, mt5_link.FILE))  # (a browser on a PC: there the file is at home already)

    async def look(self, now=False):
        """Fetches new trades. Returns how many came, or None when it did not work."""
        if not self.link or self.looking.locked():
            return None
        async with self.looking:
            self.next_look = time.monotonic() + 20
            try:
                if time.time() - self.link.get("laid", 0) > 25 * 86400:  # (a place that nobody touches for a year is cleaned away)
                    await self.tell_limits()
                new, seen = await self._there(mt5_link.look, self.link)
            except live_ajo.Away:
                if now:
                    self.kit.snack("No answer. Is there internet?", color="#C62828", seconds=4)
                return None
            except live_ajo.No as ex:
                self.kit.problem("Link to MT5", ex)
                return None
            if not new or not self.link:
                return 0
            came = []
            usual = self.set.get("usual") if isinstance(self.set.get("usual"), dict) else {}
            for slot, one in new.items():
                for t in one["trades"]:
                    if self.by_hand(t) and usual.get(mt5_link.plain(t["sym"])):
                        t["own"] = usual[mt5_link.plain(t["sym"])]
                self.trades, fresh = forex.merge(self.trades, one["trades"])
                came += fresh
                self.link["accounts"][slot] = mt5_link.about(one)
            self.link["seen"] = {**self.link["seen"], **seen}
            first = not self.set.get("linked")
            await self.keep_trades()
            await self.keep_link()
            if first:
                newest = max(new.values(), key=lambda one: max((t["out"] for t in one["trades"]), default=0))
                await self.put(linked=1, acc=newest["acc"])
            self._say(came, first)
            return len(came)

    def _say(self, came, first):
        """New trades, and a limit that is reached: a word about it, where you are in the app."""
        kit = self.kit
        if not came or not kit.in_front():
            return
        if first:
            kit.snack(f"MT5 is linked. {len(came)} trades are in your journal.", color=OK_GREEN, seconds=6)
            return
        acc, cur = came[0]["acc"], came[0]["cur"]
        some = [t for t in came if t["acc"] == acc]
        net = sum(t["net"] for t in some)
        limits = forex.limits_now([t for t in self.trades if t["acc"] == acc], sum(o["net"] for o in (self.told(acc) or {}).get("open") or ()), *self.limit_of(acc), datetime.date.today())
        over = next((name for name, (lost, limit) in limits.items() if lost >= limit), None)
        if over:
            kit.snack(forex.limit_words(over, *limits[over], cur), color="#C62828", seconds=8)
        else:
            kit.snack(f"{'A new trade' if len(some) == 1 else f'{len(some)} new trades'}: {self.money(net, cur, True)}" + (f" ({forex.module_of(some[0])})" if len(some) == 1 else ""), color=OK_GREEN if net >= 0 else "#8D4B00", seconds=5)

    # ---- in the background, while the app is open
    def start(self):
        if self.link and (self.run is None or self.run.done()):
            self.run = asyncio.create_task(self.loop())

    async def begin(self):
        """When the app starts: only somebody with a link needs anything."""
        await self.load()
        self.start()

    async def loop(self):
        kit = self.kit
        while kit.alive() and self.link and self.on:
            await asyncio.sleep(1 if kit.in_front() else 3)
            if not kit.in_front() or time.monotonic() < self.next_look:
                continue
            here, pause = next((name for name in NAMES if kit.is_open(name)), None), 0
            try:
                before = bool(self.link["accounts"])
                came = await self.look()
                if here and (came or (self.link and bool(self.link["accounts"]) != before)):
                    await kit.refresh_if_open(*NAMES)
            except Exception as ex:
                kit.problem("Link to MT5", ex)
                pause = 120
            self.next_look = time.monotonic() + max(pause, 6 if here == "MT5" and self.link and not self.link["accounts"] else 20 if here else 180)

    def wake(self):
        """The app is back on the screen."""
        self.next_look = min(self.next_look, time.monotonic() + 1)
