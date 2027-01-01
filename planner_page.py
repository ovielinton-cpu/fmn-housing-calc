"""Four pages that look ahead: the money calendar, what you own (and how long it lasts), what a loan costs, and the plan to get
out of debt. The rules are in planner.py; main.py hands over what is needed of the app itself (kit).

Nothing has to be written down twice: repeating entries, to-dos, debts, savings goals and the groups are read where they are."""
import asyncio
import datetime
import json

import flet as ft

import countries
import finance_logic as logic
import planner
from brand import APP_NAME

GOLD, INK, SOFT, SKY = "#FFD54F", "#2A0845", "#D9CFE6", "#80D8FF"
GREEN, RED, ORANGE = "#5DE88C", "#FF8A80", "#FFB74D"
PURPLE, DARK = "#4B0082", "#222222"  # on the white windows; at night main.py turns them light
CENTRE, MIDDLE = ft.Alignment(0, 0), ft.CrossAxisAlignment.CENTER
FAR = 92  # the calendar looks so many days ahead at least
LOOK = {"bill": (ft.Icons.REPEAT_ROUNDED, "#4DD0E1"), "payday": (ft.Icons.PAYMENTS_ROUNDED, GREEN), "todo": (ft.Icons.CHECKLIST_ROUNDED, "#90CAF9"), "debt": (ft.Icons.HANDSHAKE_ROUNDED, "#CE93D8"), "ajo": (ft.Icons.GROUPS_ROUNDED, GOLD), "loan": (ft.Icons.ACCOUNT_BALANCE_ROUNDED, "#CE93D8")}
THINGS = {"cash": (ft.Icons.PAYMENTS_ROUNDED, "#81C784"), "bank": (ft.Icons.ACCOUNT_BALANCE_ROUNDED, "#64B5F6"), "savings": (ft.Icons.SAVINGS_ROUNDED, "#F48FB1"), "invest": (ft.Icons.TRENDING_UP_ROUNDED, "#80E8D0"), "land": (ft.Icons.HOME_WORK_ROUNDED, "#FFB74D"),
          "car": (ft.Icons.DIRECTIONS_CAR_ROUNDED, "#90CAF9"), "stock": (ft.Icons.INVENTORY_2_ROUNDED, "#CE93D8"), "other": (ft.Icons.DIAMOND_ROUNDED, "#B39DDB"), "goal": (ft.Icons.FLAG_ROUNDED, "#81C784"), "debt": (ft.Icons.HANDSHAKE_ROUNDED, "#CE93D8"), "ajo": (ft.Icons.GROUPS_ROUNDED, GOLD), "broker": (ft.Icons.CANDLESTICK_CHART_ROUNDED, "#80E8D0")}


def short(value):
    """245k, 1.4m, 8,500: what fits under a day."""
    v = abs(value)
    if v >= 999_500:
        return f"{v / 1e6:.1f}".rstrip("0").rstrip(".") + "m"
    if v >= 9_950:
        return f"{v / 1e3:.0f}k"
    if v >= 1_000:
        return f"{v / 1e3:.1f}".rstrip("0").rstrip(".") + "k"
    return f"{v:.0f}"


def about(value):
    """What is only worked out is written in whole naira: 150,471.67 a month would look more exact than it is."""
    return float(round(value)) if abs(value) >= 100 else value


def day_words(day, today):
    n = (day - today).days
    near = {0: "Today", 1: "Tomorrow", -1: "Yesterday"}.get(n)
    return (near + ", " if near else day.strftime("%A, ")) + f"{day.day} {day.strftime('%B')}"


class Planner:
    def __init__(self, kit):
        self.kit = kit
        self.calendar_body, self.standing_body, self.loan_body, self.plan_body = (kit.bodies[name] for name in ("Calendar", "Standing", "Loan", "Debt plan"))
        self.month = self.day = None
        self.typed = {"amount": "", "rate": "", "months": "", "fee": "", "per": "month", "way": "left"}  # the loan
        self.all_rows = False

    # ==================================================================
    # WHAT THE APP KNOWS ALREADY
    # ==================================================================
    async def mine(self, groups):
        return planner.who_am_i(groups, await self.kit.names_in_groups(), await self._kept("ajo_mine", {}), self.kit.my_name())

    async def _kept(self, key, empty):
        try:
            got = json.loads(await self.kit.prefs.get(key) or "null")
        except Exception:
            got = None
        return got if isinstance(got, type(empty)) else empty

    async def _keep(self, key, value):
        await self.kit.prefs.set(key, json.dumps(value, ensure_ascii=False, separators=(",", ":")))

    def _who(self, groups, me):
        """The question which member you are, for a group where the app can't know it."""
        kit = self.kit
        out = []
        for g in groups:
            names = g.get("order") or []
            if g.get("id") in me or int(g.get("current_round") or 1) > len(names):
                continue

            def pick(name, gid=g["id"]):
                async def go(e):
                    kept = await self._kept("ajo_mine", {})
                    kept[gid] = name
                    await self._keep("ajo_mine", kept)
                    await kit.refresh_open_page()
                return go

            def chip(words, name, quiet=False):
                return ft.Container(ft.Text(words, color=SOFT if quiet else "white", size=13, weight=ft.FontWeight.BOLD), on_click=pick(name), ink=True, border_radius=16, bgcolor=ft.Colors.with_opacity(0.14, ft.Colors.WHITE), padding=ft.Padding(left=12, right=12, top=7, bottom=7))
            out.append(kit.panel([ft.Text(f"Which one are you in {g.get('name')}?", color="white", size=15, weight=ft.FontWeight.BOLD), ft.Text("Then your payments and your turn are counted too.", color=SOFT, size=12),
                                  ft.Row([chip(n, n) for n in names[:24]] + [chip("I only keep the list", "", True)], wrap=True, spacing=7, run_spacing=7)], spacing=8))
        return out[:1]

    async def _plans(self, until):
        kit, today = self.kit, datetime.date.today()
        groups, entries = await kit.load_ajo_groups(), await kit.load_transactions()
        me = await self.mine(groups)
        return planner.planned(today, until, await kit.load_recurring(), await kit.load_todos(), await kit.load_debts(), groups, me, countries.money().code, entries), groups, me, entries

    # ==================================================================
    # THE MONEY CALENDAR
    # ==================================================================
    async def refresh_calendar(self):
        kit, today = self.kit, datetime.date.today()
        y, m = self.month or (today.year, today.month)
        ends = planner.month_end(y, m)
        until = max(ends, today + FAR * planner.DAY)
        plans, groups, me, entries = await self._plans(until)
        hidden = (await kit.prefs.get("hide_amounts")) == "1"
        money = (lambda v: f"{countries.money().sign}\u00a0•••••") if hidden else kit.naira
        this = kit.month_stats(entries, today.year, today.month)
        left, a_day = this["net"], planner.everyday(entries, today)
        pays = [p for p in plans if p["kind"] == "payday" and p["day"] and p["day"] > today]
        dry = None
        if this["count"]:
            far = min(until, max(planner.month_end(today.year, today.month), (pays[0]["day"] - planner.DAY) if pays else today))
            dry = planner.tight(today, far, left, plans, a_day)
        if self.day is None or (self.day.year, self.day.month) != (y, m):
            self.day = today if (y, m) == (today.year, today.month) else datetime.date(y, m, 1)
        done = planner.each_day(entries, y, m)
        self.calendar_body.controls = [*([self._dry_card(dry, a_day, money)] if dry and dry["from"] <= ends and ends >= today else []), self._grid(y, m, today, done, plans, dry, hidden), *self._the_day(today, done, plans, entries, money, mask=hidden), *self._some_day(y, m, plans, money),
                                       self._month_sum(y, m, today, done, plans, left, a_day, money), *self._who(groups, me), self._calendar_foot()]

    def _dry_card(self, dry, a_day, money):
        kit, a, b = self.kit, dry["from"], dry["to"]
        when = f"{a.day} {a.strftime('%B')}" if a == b else f"{a.day} to {b.day} {b.strftime('%B')}" if a.month == b.month else f"{a.day} {a.strftime('%B')} to {b.day} {b.strftime('%B')}"
        more = f" until {dry['next']['title'].replace(', as usual', '')} comes on {dry['next']['day'].day} {dry['next']['day'].strftime('%B')}" if dry["next"] else ""
        money, a_day = (lambda v, say=money: say(about(v))), countries.step_up(a_day)
        tip = f"With {money(countries.step_down(dry['a_day']))} a day it reaches{more}. You usually spend {money(a_day)}." if dry["a_day"] >= 1 and a_day else "Move something that can wait, or ask for your money earlier."
        return kit.panel([ft.Row([ft.Container(ft.Icon(ft.Icons.WARNING_ROUNDED, color=ORANGE, size=26), width=46, height=46, border_radius=14, bgcolor=ft.Colors.with_opacity(0.16, ORANGE), alignment=CENTRE),
                                  ft.Column([ft.Text(f"Tight: {when}", size=17, color=ORANGE, weight=ft.FontWeight.W_800), ft.Text(f"{money(dry['short'])} could be missing. {tip}", size=13, color=SOFT)], spacing=1, tight=True, expand=True)], spacing=12)])

    def _grid(self, y, m, today, done, plans, dry, hidden):
        kit, big = self.kit, self.kit.letters()

        def turn(by):
            async def go(e):
                self.month, self.day = planner.next_month(y, m, by), None
                await kit.refresh_open_page()
            return go

        async def now(e):
            self.month = self.day = None
            await kit.refresh_open_page()
        head = ft.Row([ft.IconButton(ft.Icons.CHEVRON_LEFT_ROUNDED, icon_color=GOLD, icon_size=28, on_click=turn(-1), tooltip="The month before"),
                       ft.Container(ft.Text(f"{logic.MONTH_NAMES[m - 1]} {y}", size=17, color="white", weight=ft.FontWeight.W_800, text_align=ft.TextAlign.CENTER), expand=True, on_click=now, ink=True, border_radius=10, tooltip="Back to this month", padding=ft.Padding(left=0, right=0, top=8, bottom=8)),
                       ft.IconButton(ft.Icons.CHEVRON_RIGHT_ROUNDED, icon_color=GOLD, icon_size=28, on_click=turn(1), tooltip="The next month")], spacing=0, vertical_alignment=MIDDLE)
        by_day = {}
        for p in plans:
            if p["day"]:
                by_day.setdefault(p["day"], []).append(p)
        first = datetime.date(y, m, 1)
        start = first - first.weekday() * planner.DAY
        rows = [ft.Row([ft.Text(n, size=11 / max(1, big * .85), color=SOFT, weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER, expand=True) for n in ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")], spacing=3)]

        def cell(day):
            if day.month != m:
                return ft.Container(expand=True, height=54)
            came, went = done.get(day, (0.0, 0.0))
            mine = by_day.get(day, [])
            came += sum(p["amount"] for p in mine if p["amount"] > 0)
            went += sum(-p["amount"] for p in mine if p["amount"] < 0)
            is_today, chosen, thin = day == today, day == self.day, dry and dry["from"] <= day <= dry["to"]
            small = 10 / max(1.0, big)
            under = []
            if came and not hidden:
                under.append(ft.Text("+" + short(came), size=small, color=GREEN, weight=ft.FontWeight.BOLD, max_lines=1))
            if went and not hidden:
                under.append(ft.Text("−" + short(went), size=small, color=RED, weight=ft.FontWeight.BOLD if mine else ft.FontWeight.W_500, max_lines=1))
            if not under and (came or went or mine):
                under = [ft.Container(width=6, height=6, border_radius=3, bgcolor=LOOK[mine[0]["kind"]][1] if mine else SOFT)]

            async def choose(e):
                self.day = day
                await kit.refresh_open_page()
            return ft.Container(ft.Column([ft.Text(str(day.day), size=14 / max(1.0, big * .85), color=INK if chosen else GOLD if is_today else "white" if day >= today else SOFT, weight=ft.FontWeight.W_800 if day >= today or chosen else ft.FontWeight.W_500),
                                           *(under if not chosen else [ft.Text(u.value, size=small, color="#1B5E20" if u.color == GREEN else "#B71C1C", weight=ft.FontWeight.BOLD, max_lines=1) if isinstance(u, ft.Text) else u for u in under])], spacing=0, tight=True, horizontal_alignment=MIDDLE),
                                expand=True, height=54, border_radius=12, alignment=ft.Alignment(0, -0.75), padding=ft.Padding(left=0, right=0, top=4, bottom=0), on_click=choose, ink=True,
                                bgcolor=GOLD if chosen else ft.Colors.with_opacity(0.24, "#FF7043") if thin else ft.Colors.with_opacity(0.10, ft.Colors.WHITE) if day >= today else ft.Colors.with_opacity(0.04, ft.Colors.WHITE),
                                border=ft.Border.all(1.5, GOLD) if is_today and not chosen else None)
        day = start
        while day <= planner.month_end(y, m):
            rows.append(ft.Row([cell(day + n * planner.DAY) for n in range(7)], spacing=3))
            day += 7 * planner.DAY
        return kit.panel([head, *rows], spacing=4)

    def _line(self, icon, colour, title, sub, amount, money, handler=None, unsure=False):
        kit = self.kit
        right = [ft.Text(("about " if unsure and amount else "") + (("+" if amount > 0 else "−") + money(abs(amount)) if amount else ""), size=14, color=GREEN if amount > 0 else RED, weight=ft.FontWeight.BOLD)] if amount else []
        return ft.Container(ft.Row([kit.icon_tile(icon, colour, 36), ft.Column([ft.Text(title, size=14, color="white", weight=ft.FontWeight.BOLD, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS), *([ft.Text(sub, size=12, color=SOFT, max_lines=2)] if sub else [])], spacing=0, tight=True, expand=True), *right], spacing=10, vertical_alignment=MIDDLE),
                            on_click=handler, ink=handler is not None, border_radius=12, padding=ft.Padding(left=2, right=2, top=4, bottom=4))

    def _goes_to(self, plan):
        async def go(e):
            if plan["page"] == "Repeating":
                await self.kit.open_repeating(e)
            else:
                await self.kit.open_page(plan["page"])
        return go

    def _the_day(self, today, done, plans, entries, money, mask):
        """What is on the chosen day."""
        kit, day = self.kit, self.day
        rows = []
        for p in plans:
            if p["day"] == day:
                icon, colour = LOOK[p["kind"]]
                rows.append(self._line(icon, colour, p["title"], p["sub"], p["amount"], money, self._goes_to(p), unsure=not p["sure"]))
        mine = [t for t in entries if str(t.get("date"))[:10] == day.isoformat()]
        for t in mine[:12]:
            comes, category = t.get("type") == "income", str(t.get("category") or "Other")
            note = str(t.get("note") or "").replace("Auto: ", "").strip()
            amount = (1 if comes else -1) * (planner._amount(t.get("amount")) + (0 if comes else planner._amount(t.get("charge"))))
            rows.append(self._line(kit.category_icon(category), kit.category_colour(category), note or category, category if note else "", amount, money))
        if len(mine) > 12:
            rows.append(ft.Text(f"and {len(mine) - 12} more entries", size=12, color=SOFT))

        async def entry(e):
            await kit.open_add_on(day)

        def todo(e):
            kit.plan_on(day)
        buttons = [kit.small_button("To-do for this day", ft.Icons.ADD_TASK_ROUNDED, "#1E88E5", todo)] if day >= today else []
        if day <= today:
            buttons.append(kit.small_button("Entry", ft.Icons.ADD_ROUNDED, "#2E8B57", entry))
        return [kit.panel([ft.Text(day_words(day, today), size=16, color=GOLD, weight=ft.FontWeight.W_800), *(rows or [ft.Text("Nothing is planned here." if day > today else "Nothing was written down.", size=13, color=SOFT)]), ft.Row(buttons, spacing=8, wrap=True)], spacing=6)]

    def _some_day(self, y, m, plans, money):
        rows = [p for p in plans if p["day"] is None and p["month"] == f"{y:04d}-{m:02d}" and p["amount"]]
        if not rows:
            return []
        return [self.kit.panel([self.kit.panel_title("Some day this month")] + [self._line(*LOOK["todo"], p["title"], "Without a date", p["amount"], money, self._goes_to(p)) for p in rows[:8]], spacing=5)]

    def _month_sum(self, y, m, today, done, plans, left, a_day, money):
        """What the month brings: for this month from today on, for a month that is over what was."""
        kit, ends, first = self.kit, planner.month_end(y, m), datetime.date(y, m, 1)
        came, went = sum(v[0] for v in done.values()), sum(v[1] for v in done.values())
        here = [p for p in plans if (p["day"] and first <= p["day"] <= ends) or p["day"] is None and p["month"] == f"{y:04d}-{m:02d}"]
        plus, minus = sum(p["amount"] for p in here if p["amount"] > 0), sum(-p["amount"] for p in here if p["amount"] < 0)

        def fact(label, value, colour="white", size=15):
            return ft.Row([ft.Text(label, size=13, color=SOFT, expand=True), ft.Text(value, size=size, color=colour, weight=ft.FontWeight.W_800)], spacing=10)
        if ends < today:
            return kit.panel([fact("Came in", money(came), GREEN), fact("Went out", money(went), RED), fact("Left", money(came - went), "white" if came >= went else RED)], spacing=6)
        if first > today:
            return kit.panel([fact("Planned to come in", money(plus), GREEN), fact("Planned to go out", money(minus), RED), *([ft.Text("Put your salary on the list of what repeats: then you see here whether a month will be tight.", size=12, color=SOFT)] if not plus else [])], spacing=6)
        if not done and not here:
            return kit.panel([ft.Text("Your calendar fills itself: with what you write down, your to-dos, debts and groups. Put your salary, rent and bills on the list of what repeats, and it can look ahead.", size=13, color=SOFT)])
        end, usual = left + plus - minus, a_day * (ends - today).days
        last = end - usual
        rows = [fact("Left this month, today", money(left)), fact("Still to come in", money(plus), GREEN), fact("Still to go out", money(minus), RED)]
        if usual > 0:
            rows.append(fact(f"Everyday things, as usual ({money(about(a_day))} a day)", money(about(usual)), RED))
            last = about(last)
        rows += [ft.Divider(height=1, color=ft.Colors.with_opacity(0.25, ft.Colors.WHITE)), fact(f"Left on {ends.day} {ends.strftime('%B')}", ("−" if last < 0 else "") + money(abs(last)), GOLD if last >= 0 else RED, 18)]
        if usual <= 0:
            rows.append(ft.Text("If you spend nothing else. After two weeks of writing down, your everyday spending is counted too.", size=12, color=SOFT))
        return kit.panel(rows, spacing=6)

    def _calendar_foot(self):
        kit = self.kit
        return kit.panel([kit.nav_row(ft.Icons.REPEAT_ROUNDED, "#4DD0E1", "What repeats", "Rent, salary and bills: they fill this calendar", kit.open_repeating)], spacing=0)

    # ==================================================================
    # WHAT I OWN, AND HOW LONG IT LASTS
    # ==================================================================
    async def refresh_standing(self):
        kit, today = self.kit, datetime.date.today()
        groups, entries, goals, debts, recurring = await kit.load_ajo_groups(), await kit.load_transactions(), await kit.load_goals(), await kit.load_debts(), await kit.load_recurring()
        me, things = await self.mine(groups), planner.sound_things(await self._kept("my_things", []))
        code, hidden = countries.money().code, (await kit.prefs.get("hide_amounts")) == "1"
        money = (lambda v: f"{countries.money().sign}\u00a0•••••") if hidden else (lambda v: kit.naira(about(v)))
        # Money for a goal mostly lies in one of the accounts that are typed in: it must not be counted twice. Until you say so, it isn't.
        both = any(t["kind"] in ("cash", "bank", "savings") for t in things) and any(planner._amount(g.get("saved")) > 0 for g in goals)
        said = await kit.prefs.get("goals_apart")
        now = planner.standing(things, goals, debts, groups, me, code, goals_inside=both and said != "yes", more=await kit.broker_money())
        history = planner.remember(await self._kept("worth_months", {}), now, today)
        if history != await self._kept("worth_months", {}):
            await self._keep("worth_months", history)
        cost, came, months = planner.usual_month(entries, today)
        plan = await self._kept("debt_plan", {})
        loans = [{"name": d.get("person"), "least": ((plan.get("loans") or {}).get(str(d.get("id"))) or {}).get("least")} for d in debts if d.get("kind") == "i_owe" and logic.debt_left(d) > 0]
        bills = planner.fixed_bills(recurring, groups, me, loans, code)
        need = planner.need_of(await kit.prefs.get("month_need"))
        self.standing_body.controls = [self._total(now, history, today, money, hidden), *([self._about_goals(goals, money)] if both and said not in ("yes", "no") else []), self._how_long(now, need, cost, months, goals, money), self._fixed(bills, came, recurring, money),
                                       self._list("What I have", now["own"], now["sum_own"], GREEN, money, said if both else None), self._list("What I owe", now["owe"], now["sum_owe"], RED, money), *self._who(groups, me)]

    def _at_hand(self, now):
        """Did you type in an account, savings or cash?"""
        return any(r["id"] and r["kind"] in ("cash", "bank", "savings") for r in now["own"])

    def _first_ones(self):
        """The two things everybody can type in at once."""
        kit = self.kit
        return ft.Row([kit.small_button("My bank account", ft.Icons.ACCOUNT_BALANCE_ROUNDED, "#1E88E5", lambda e: self.thing_window(kind="bank")), kit.small_button("My cash", ft.Icons.PAYMENTS_ROUNDED, "#2E8B57", lambda e: self.thing_window(kind="cash"))], spacing=8, run_spacing=8, wrap=True)

    def _total(self, now, history, today, money, hidden):
        """The sum as you would write it on paper: what you have, minus what you owe, is yours."""
        kit, known = self.kit, self._at_hand(now) or any(r["id"] for r in now["own"]) or now["total"] > 0.5
        words = ("−" if now["total"] < -0.5 else "") + money(abs(now["total"]))
        wide = (kit.page.width or 400) - 2 * kit.side() - 36

        def line(sign, name, value, colour):
            return ft.Row([ft.Text(sign, size=18, color=colour, weight=ft.FontWeight.W_800, width=18, text_align=ft.TextAlign.CENTER), ft.Text(name, size=14, color="white", expand=True), ft.Text(value, size=kit.fit_size(value, wide * 0.5, 16, 11), color=colour, weight=ft.FontWeight.W_800, max_lines=1)], spacing=8)
        rows = [ft.Text("If you sold all you have and paid all you owe, how much would be left?", size=15, color="white", weight=ft.FontWeight.BOLD),
                line("", "What I have", money(now["sum_own"]) if now["own"] else "?", GREEN), line("−", "What I owe", money(now["sum_owe"]), RED if now["owe"] else SOFT),
                ft.Container(height=1, bgcolor=ft.Colors.with_opacity(0.35, ft.Colors.WHITE))]
        if not known:  # a minus in large letters would only frighten: nobody has typed in yet what he has
            rows += [line("=", "Really mine", "?", GOLD),
                     ft.Text("The app knows what you owe, but not yet what you have. Begin with the money in your bank account." if now["owe"] else "Begin with the money in your bank account. Your debts, savings goals and groups come in by themselves.", size=13, color=SOFT), self._first_ones()]
            return kit.panel(rows, spacing=9)
        rows += [ft.Text("Really mine", size=13, color=SOFT), ft.Text(words, size=kit.fit_size(words, wide, 36, 18), color=GOLD if now["total"] >= 0 else RED, weight=ft.FontWeight.W_800, max_lines=1)]
        if not self._at_hand(now):
            rows += [ft.Text("Your bank account and your cash are not in it yet.", size=13, color=SOFT), self._first_ones()]
        elif now["total"] < 0:
            rows.append(ft.Text("You owe more than you have. With every debt that you pay off this number goes up.", size=13, color=SOFT))
        before = [(k, v[0] - v[1]) for k, v in history.items() if k < f"{today:%Y-%m}"]
        moved = now["total"] - before[-1][1] if before else None
        if moved is not None and not hidden and abs(moved) >= 1:
            name = logic.MONTH_NAMES[int(before[-1][0][5:]) - 1]
            rows.append(ft.Row([ft.Icon(ft.Icons.TRENDING_UP_ROUNDED if moved > 0 else ft.Icons.TRENDING_DOWN_ROUNDED, color=GREEN if moved > 0 else RED, size=20), ft.Text(f"{money(abs(moved))} {'more' if moved > 0 else 'less'} than in {name}", size=13, color=GREEN if moved > 0 else RED, weight=ft.FontWeight.BOLD, expand=True)], spacing=6))
        line_ = [(k, v[0] - v[1]) for k, v in history.items()][-12:]
        if len(line_) >= 2:
            low, high = min(0, min(v for _k, v in line_)), max(0, max(v for _k, v in line_))
            span = max(high - low, 1)

            def bar(k, v):
                tall = max(3, round(64 * abs(v) / span))
                return ft.Column([ft.Container(height=max(0, 64 * high / span - (tall if v >= 0 else 0))), ft.Container(height=tall if v >= 0 else 0, width=16, border_radius=4, bgcolor=GOLD if k == f"{today:%Y-%m}" else ft.Colors.with_opacity(0.45, GOLD)),
                                  ft.Container(height=tall if v < 0 else 0, width=16, border_radius=4, bgcolor=RED), ft.Container(height=max(0, 64 * -low / span - (tall if v < 0 else 0))), ft.Text(logic.MONTH_NAMES[int(k[5:]) - 1][:3], size=10, color=SOFT)], spacing=0, tight=True, horizontal_alignment=MIDDLE, expand=True)
            rows.append(ft.Row([bar(k, v) for k, v in line_], spacing=2, vertical_alignment=ft.CrossAxisAlignment.END))
        else:
            rows.append(ft.Text("Look again next month: then you see here whether it grows.", size=12, color=SOFT))
        return kit.panel(rows, spacing=8)

    def _how_long(self, now, need, counted, months, goals, money):
        """need: what you typed in as your need for one month. counted: what the app made of your last full months."""
        kit, cost = self.kit, need or counted
        title = kit.panel_title("If no salary came")

        def link(words):
            return ft.Row([kit.link_button(words, lambda e: self.need_window(need, counted, months))])
        if cost <= 0:
            return kit.panel([title, ft.Text("How long could you live from the money you have now? To work that out, the app must know how much you need in one month.", size=13, color=SOFT),
                              ft.Row([kit.small_button("Type what I need", ft.Icons.EDIT_ROUNDED, "#1E88E5", lambda e: self.need_window(need, counted, months))]), ft.Text("Or write down your spending for a full month: then it counts that for you.", size=12, color=SOFT)], spacing=8)
        whose = f"You need {money(cost)} for a month." if need else f"You need about {money(cost)} a month: so much went out in {'your last full month' if months == 1 else f'an ordinary one of your last {months} months'}."
        if now["liquid"] <= 0:
            return kit.panel([title, ft.Text("How long could you live from the money you have now? Type it in (the buttons above), and you see for how many weeks or months it is enough.", size=13, color=SOFT),
                              ft.Text(whose, size=13, color="white"), link("That is not right for me")], spacing=8)
        n = planner.lasts(now["liquid"], cost)
        word, colour, want = planner.how_safe(n)
        big = planner.how_long(n)
        parts = [ft.Container(expand=True, height=12, border_radius=6, bgcolor=colour if n >= k + 1 else ft.Colors.with_opacity(0.18, ft.Colors.WHITE), content=ft.Row([ft.Container(expand=max(1, round((n - k) * 100)), height=12, border_radius=6, bgcolor=colour), ft.Container(expand=max(1, round((1 - n + k) * 100)))], spacing=0) if k < n < k + 1 else None) for k in range(6)]
        rows = [title, ft.Row([ft.Text(big, size=kit.fit_size(big, (kit.page.width or 400) - 2 * kit.side() - 36 - (26 + 6.7 * len(word)) * kit.letters(), 25, 14), color=colour, weight=ft.FontWeight.W_800, expand=True, max_lines=1), ft.Container(ft.Text(word, size=12, color=INK, weight=ft.FontWeight.W_800), bgcolor=colour, border_radius=10, padding=ft.Padding(left=10, right=10, top=3, bottom=3))], spacing=8),
                ft.Column([ft.Row(parts, spacing=4), ft.Row([ft.Text(f"{k + 1}" + (" months" if k == 5 else ""), size=10, color=SOFT, expand=True, text_align=ft.TextAlign.RIGHT, max_lines=1, no_wrap=True) for k in range(6)], spacing=4)], spacing=2, tight=True),
                ft.Text(f"You have {money(now['liquid'])} at hand (bank, cash, savings). It would be enough for that long.", size=13, color="white"), ft.Text(whose, size=13, color=SOFT), link("That is not right for me" if not need else "Change what I need")]
        if want:
            there = next((g for g in goals if str(g.get("name") or "").lower().startswith("emergency")), None)

            async def goal(e):
                await kit.safety_goal(round(cost * want / 1000) * 1000 if cost * want >= 20_000 else round(cost * want))
            rows.append(ft.Text(f"Next step: {'one full month' if want == 1 else f'{want} months'}. {money(max(0, cost * want - now['liquid']))} more, and you are there.", size=13, color="white", weight=ft.FontWeight.BOLD))
            if there is None:
                rows.append(ft.Row([kit.small_button("Make it a savings goal", ft.Icons.FLAG_ROUNDED, "#2E8B57", goal)]))
        else:
            rows.append(ft.Text("Three to six months is what many people aim for. You are there.", size=13, color=SOFT))
        return kit.panel(rows, spacing=9)

    def need_window(self, need, counted, months):
        """What you need to live for one month: your own number, or the one that the app counted."""
        kit = self.kit
        field, wrong = kit.dlg_field(label="I need for one month", value=f"{need:.0f}" if need else "", keyboard_type=ft.KeyboardType.NUMBER, max_length=15), ft.Text("", color="red", size=12, visible=False)

        async def keep(value):
            await kit.prefs.set("month_need", str(value)) if value else await kit.prefs.remove("month_need")
            kit.page.pop_dialog()
            await kit.refresh_open_page()

        async def save(e):
            value = planner.need_of(kit.to_number(field.value))
            if not value:
                wrong.value, wrong.visible = "Type how much you need.", True
                kit.redraw()
                return
            await keep(value)

        async def back(e):
            await keep(0)
        words = [ft.Text("Food, rent, transport, light, data, school fees: what you cannot do without.", size=13, color="#666666")]
        if counted > 0:
            words.append(ft.Text(f"The app counted {kit.naira(about(counted))}: all that went out in {'your last full month' if months == 1 else f'the last {months} full months, divided by {months}'}. Money that you moved to your own accounts, or lent to somebody, is in it too.", size=13, color="#666666"))
        kit.show_dialog(ft.AlertDialog(scrollable=True, modal=True, bgcolor="#FFFFFF", title=ft.Text("What do you need?", color=PURPLE, weight=ft.FontWeight.BOLD), content=ft.Container(ft.Column([*words, field, wrong], spacing=11, tight=True), width=300),
                                       actions=([ft.TextButton("Let the app count", on_click=back, style=ft.ButtonStyle(color=PURPLE))] if need and counted > 0 else []) + [ft.TextButton("Cancel", on_click=lambda e: kit.page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE)), ft.ElevatedButton("Save", on_click=save, style=ft.ButtonStyle(bgcolor="#2E8B57", color="white"))], actions_alignment=ft.MainAxisAlignment.END))

    def _fixed(self, bills, came, recurring, money):
        kit = self.kit
        usual = came or sum(planner._amount(r.get("amount")) for r in recurring if r.get("type") == "income")
        total = sum(b["amount"] for b in bills)
        rows = [kit.panel_title("Fixed every month")]
        if not bills:
            rows.append(ft.Text("Rent, light, data, school fees: put them on the list of what repeats, and you see how much of your income is gone before you begin.", size=13, color=SOFT))
        else:
            if usual > 0:
                share = total / usual * 100
                colour = GREEN if share <= 50 else ORANGE if share <= 70 else RED
                rows += [ft.Row([ft.Text(f"{share:.0f}%", size=27, color=colour, weight=ft.FontWeight.W_800), ft.Text(f"of what comes in goes to fixed bills: {money(total)} of {money(usual)}", size=13, color=SOFT, expand=True)], spacing=10), kit.progress_bar(share, colour),
                         ft.Text("Up to half leaves you room." if share <= 50 else "More than half is fixed. A surprise would be hard to pay." if share <= 70 else "Very little is left for food and surprises. Is there something you can stop?", size=12, color=colour)]
            else:
                rows.append(ft.Text(f"{money(total)} a month", size=22, color="white", weight=ft.FontWeight.W_800))
            rows += [self._line(*LOOK[b["kind"]], b["title"], (f"On day {b['day']}" if b["day"] else "On average") + (f", {b['amount'] / usual * 100:.0f}% of your income" if usual > 0 else ""), -b["amount"], money) for b in bills[:8]]
        return kit.panel(rows + [ft.Row([kit.link_button("Change what repeats", kit.open_repeating)])], spacing=8)

    def _say_goals(self, answer):
        async def go(e):
            await self.kit.prefs.set("goals_apart", answer)
            await self.kit.refresh_open_page()
        return go

    def _about_goals(self, goals, money):
        kit, saved = self.kit, sum(planner._amount(g.get("saved")) for g in goals)
        return kit.panel([ft.Text(f"{money(saved)} is for your savings goals. Where is that money?", size=15, color="white", weight=ft.FontWeight.BOLD), ft.Text("So that nothing is counted twice.", size=12, color=SOFT),
                          ft.Row([kit.small_button("In my accounts here", ft.Icons.ACCOUNT_BALANCE_ROUNDED, "#1E88E5", self._say_goals("no")), kit.small_button("Somewhere else", ft.Icons.SAVINGS_ROUNDED, "#2E8B57", self._say_goals("yes"))], spacing=8, run_spacing=8, wrap=True)], spacing=8)

    def _list(self, title, lines, total, colour, money, goals_apart=None):
        kit, own = self.kit, title == "What I have"

        def one(r):
            icon, tint = THINGS[r["kind"]]
            sub = "" if r["id"] else {"goal": "Savings goal" + (", in your accounts already" if r.get("inside") else ""), "debt": "From Debts", "ajo": f"From {countries.circle()}", "broker": "From Trading"}[r["kind"]]
            if r["id"] and r.get("on"):
                on = planner._day(r["on"])
                sub = f"As of {on.day} {on.strftime('%B')}" + (f" {on.year}" if on.year != datetime.date.today().year else "") if on else ""

            async def go(e):
                if r["id"]:
                    await self.edit_thing(r["id"])
                else:
                    await kit.open_page(r["page"])
            return ft.Container(ft.Row([kit.icon_tile(icon, tint, 36), ft.Column([ft.Text(r["title"], size=14, color="white", weight=ft.FontWeight.BOLD, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS), *([ft.Text(sub, size=12, color=SOFT)] if sub else [])], spacing=0, tight=True, expand=True),
                                        ft.Text(f"({money(r['amount'])})" if r.get("inside") else money(r["amount"]), size=14, color=SOFT if r.get("inside") else colour, weight=ft.FontWeight.BOLD)], spacing=10, vertical_alignment=MIDDLE), on_click=go, ink=True, border_radius=12, padding=ft.Padding(left=2, right=2, top=4, bottom=4))

        async def debts(e):
            await kit.open_page("Debts")
        add = [ft.Row([kit.small_button("Add something", ft.Icons.ADD_ROUNDED, "#2E8B57", lambda e: self.thing_window())])] if own else [ft.Row([kit.link_button("Go to Debts", debts)])]
        if own and goals_apart in ("yes", "no"):
            add.append(ft.Row([kit.link_button("My goals' money is in these accounts" if goals_apart == "yes" else "My goals' money is somewhere else", self._say_goals("no" if goals_apart == "yes" else "yes"))]))
        empty = [ft.Text("Nothing is written down yet." if own else "You owe nobody anything.", size=13, color=SOFT)]
        return kit.panel([ft.Row([ft.Text(title, size=15, color="white", weight=ft.FontWeight.BOLD, expand=True), ft.Text(money(total), size=16, color=colour, weight=ft.FontWeight.W_800)])] + ([one(r) for r in lines] or empty) + add, spacing=5)

    async def edit_thing(self, tid):
        one = next((t for t in planner.sound_things(await self._kept("my_things", [])) if t["id"] == tid), None)
        if one:
            self.thing_window(one)

    def thing_window(self, one=None, kind="bank"):
        """Something that you own: what it is, and what it is worth."""
        kit, state = self.kit, {"kind": (one or {}).get("kind") or kind}
        words = {"cash": ("How much cash do you have?", "e.g. Box at home"), "bank": ("How much is in it?", "e.g. GTBank"), "savings": ("How much is in it?", "e.g. PiggyVest"), "invest": ("How much is it worth?", "e.g. Shares of MTN"),
                 "land": ("How much is it worth?", "e.g. Land at Ikorodu"), "car": ("How much is it worth?", "e.g. Toyota Camry"), "stock": ("How much is it worth?", "e.g. 40 bags of rice")}
        name = kit.dlg_field(label="Name (optional)", value=(one or {}).get("name", ""), max_length=40, capitalization=ft.TextCapitalization.WORDS)
        amount = kit.dlg_field(label="How much is it worth?", value=f"{one['amount']:.0f}" if one else "", keyboard_type=ft.KeyboardType.NUMBER, max_length=15)
        wrong, chips = ft.Text("", color="red", size=12, visible=False), ft.Row([], wrap=True, spacing=6, run_spacing=6)

        def paint():
            def choose(kind):
                def go(e):
                    state["kind"] = kind
                    paint()
                    kit.redraw()
                return go
            amount.label, name.hint_text = words.get(state["kind"], ("How much is it worth?", "e.g. Generator"))
            chips.controls = [ft.Container(ft.Row([ft.Icon(THINGS[k][0], size=16, color="white" if k == state["kind"] else PURPLE), ft.Text(n, size=12, color="white" if k == state["kind"] else PURPLE, weight=ft.FontWeight.BOLD)], spacing=5, tight=True), on_click=choose(k), ink=True, border_radius=14,
                                           bgcolor="#2E8B57" if k == state["kind"] else "#F3EEF8", padding=ft.Padding(left=10, right=11, top=7, bottom=7)) for k, n, _c in planner.KINDS]
        paint()

        async def change(new):
            things = [t for t in planner.sound_things(await self._kept("my_things", [])) if not one or t["id"] != one["id"]]
            if new:
                things.append(new)
            await self._keep("my_things", things[:60])
            kit.page.pop_dialog()
            await kit.refresh_open_page()

        async def save(e):
            value = kit.to_number(amount.value)
            if value <= 0:
                wrong.value, wrong.visible = "Type how much it is.", True
                kit.redraw()
                return
            await change({"id": one["id"] if one else f"t{int(datetime.datetime.now().timestamp() * 1000)}", "kind": state["kind"], "name": " ".join((name.value or "").split())[:40], "amount": value, "on": datetime.date.today().isoformat()})

        async def drop(e):
            await change(None)
        kit.show_dialog(ft.AlertDialog(scrollable=True, modal=True, bgcolor="#FFFFFF", title=ft.Text("What do you own?" if not one else "Change it", color=PURPLE, weight=ft.FontWeight.BOLD), content=ft.Container(ft.Column([chips, amount, name, wrong, ft.Text("Only on this phone. For land or a car, take the price you could get for it today.", size=12, color="#666666")], spacing=11, tight=True), width=300),
                                       actions=([ft.TextButton("Remove", on_click=drop, style=ft.ButtonStyle(color="#C62828"))] if one else []) + [ft.TextButton("Cancel", on_click=lambda e: kit.page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE)), ft.ElevatedButton("Save", on_click=save, style=ft.ButtonStyle(bgcolor="#2E8B57", color="white"))], actions_alignment=ft.MainAxisAlignment.END))

    # ==================================================================
    # WHAT A LOAN COSTS
    # ==================================================================
    async def refresh_loan(self):
        kit, t = self.kit, self.typed
        result = ft.Column([], spacing=12, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

        def count():
            x = planner.loan(kit.to_number(t["amount"]), kit.to_number(t["rate"]), t["per"], kit.to_number(t["months"]), t["way"], kit.to_number(t["fee"]))
            result.controls = self._loan_result(x) if x else [kit.panel([ft.Text("Type how much you want to borrow, the interest, and for how many months.", size=13, color=SOFT)])]

        def field(key, hint, most=15):
            def typed(e):
                t[key] = e.control.value or ""
                count()
                kit.refresh(result)
            return kit.page_field(value=t[key], on_change=typed, keyboard_type=ft.KeyboardType.NUMBER, max_length=most, counter="", hint_text=hint)

        def choice(key, options):
            row = ft.Row([], spacing=8)

            def paint():
                def choose(v):
                    def go(e):
                        t[key] = v
                        paint()
                        count()
                        kit.refresh(row, result)
                    return go
                row.controls = [ft.Container(ft.Text(n, size=13, color=INK if t[key] == v else "white", weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER), on_click=choose(v), ink=True, expand=True, border_radius=12, bgcolor=GOLD if t[key] == v else ft.Colors.with_opacity(0.12, ft.Colors.WHITE), alignment=CENTRE, padding=ft.Padding(left=6, right=6, top=11, bottom=11)) for v, n in options]
            paint()
            return row
        sign = countries.money().sign
        count()
        self.loan_body.controls = [kit.panel([
            kit.field_with_caption(f"How much do you borrow? ({sign})", field("amount", f"e.g. {countries.example(100_000)}")),
            ft.Row([ft.Container(kit.field_with_caption("Interest, %", field("rate", "e.g. 5", 6)), expand=True), ft.Container(kit.field_with_caption("For how many months?", field("months", "e.g. 6", 3)), expand=True)], spacing=10),
            choice("per", (("month", "% a month"), ("year", "% a year"))),
            kit.field_with_caption("How is the interest counted?", choice("way", (("left", "On what is left"), ("flat", "On all of it, always")))),
            kit.field_with_caption(f"Fee at the beginning, if there is one ({sign})", field("fee", "0"))], spacing=13), result]

    def _loan_result(self, x):
        kit, t = self.kit, self.typed
        money = lambda v: kit.naira(about(v))
        amount, n = kit.to_number(t["amount"]), len(x["rows"])
        per_100 = x["total"] / amount * 100
        whole, cost = max(1, round(amount / x["total"] * 1000)), max(0, 1000 - round(amount / x["total"] * 1000))

        def fact(a, b, colour="white"):
            return ft.Row([ft.Text(a, size=13, color=SOFT, expand=True), ft.Text(b, size=15, color=colour, weight=ft.FontWeight.W_800)], spacing=10)
        real = x["real"]
        colour = GREEN if real < 25 else ORANGE if real < 60 else RED

        def more(e):
            self.all_rows = not self.all_rows
            asyncio.create_task(kit.refresh_open_page())

        def after_typing(show):
            async def go(e):
                await kit.refresh_open_page()  # new boxes: else the keyboard jumps up again when the window closes
                show(x)
            return go
        rows = x["rows"] if self.all_rows else x["rows"][:3]
        table = [ft.Row([ft.Text(h, size=11, color=SOFT, weight=ft.FontWeight.BOLD, expand=True, text_align=ft.TextAlign.LEFT if k == 0 else ft.TextAlign.RIGHT) for k, h in enumerate(("Month", "You pay", "Interest", "Left"))], spacing=4)] \
            + [ft.Row([ft.Text(str(k), size=12, color="white", expand=True)] + [ft.Text(kit.fmt_money(v, 0), size=12, color="white", expand=True, text_align=ft.TextAlign.RIGHT, max_lines=1) for v in (pay, interest, left)], spacing=4) for k, pay, interest, left in rows]
        return [kit.panel([
            ft.Text("You pay every month", size=13, color=SOFT, text_align=ft.TextAlign.CENTER), ft.Text(money(x["pay"]), size=kit.fit_size(money(x["pay"]), (kit.page.width or 400) - 2 * kit.side() - 28, 36, 18), color=GOLD, weight=ft.FontWeight.W_900, text_align=ft.TextAlign.CENTER),
            ft.Row([ft.Container(height=14, expand=whole, bgcolor="#81C784", border_radius=ft.BorderRadius.only(top_left=7, bottom_left=7, top_right=0 if cost else 7, bottom_right=0 if cost else 7)), *([ft.Container(height=14, expand=cost, bgcolor="#EF5350", border_radius=ft.BorderRadius.only(top_right=7, bottom_right=7))] if cost else [])], spacing=0),
            fact("You borrow", money(amount), "#81C784"), fact("It costs you", money(x["cost"]), "#EF9A9A"), fact(f"In all, in {planner.in_words(n)}", money(x["total"])), fact("Real interest", f"{real:,.0f}% a year", colour),
            ft.Text(f"For every {money(100)} you get, you pay back {money(per_100)}." + (" The interest is counted on the whole amount until the end, also on what you have paid back already: that makes it much dearer than it sounds." if t["way"] == "flat" and real > 0 else ""), size=12, color=SOFT)], spacing=9),
            kit.panel([kit.panel_title("Month by month"), *table, *([ft.Row([kit.link_button("Show less" if self.all_rows else f"All {n} months", more)])] if n > 3 else [])], spacing=6),
            kit.panel([ft.Row([kit.wide_button("Share", ft.Icons.IOS_SHARE_ROUNDED, "#8E24AA", after_typing(self._share_loan), expand=True), kit.wide_button("I took this loan", ft.Icons.ADD_ROUNDED, "#2E8B57", after_typing(self._took_it), expand=True)], spacing=10)], spacing=0)]

    def _share_loan(self, x):
        kit, t = self.kit, self.typed
        money = lambda v: kit.naira(about(v))
        amount, n = kit.to_number(t["amount"]), len(x["rows"])
        terms = f"{t['rate'] or 0}% a {t['per']}, " + ("on what is left" if t["way"] == "left" else "on the whole amount") + (f", fee {money(kit.to_number(t['fee']))}" if kit.to_number(t["fee"]) else "")
        facts = [("Borrowed", money(amount)), ("For", planner.in_words(n)), ("Every month", money(x["pay"])), ("In all", money(x["total"])), ("The loan costs", money(x["cost"])), ("Real interest", f"{x['real']:,.0f}% a year")]
        card = kit.share_card_shell([kit.brand_header("What the loan costs"), *[kit.share_line(a, b, GOLD if a == "Every month" else "white", 15) for a, b in facts], ft.Text(terms, size=12, color="white"), ft.Text(f"Worked out with the {APP_NAME} app", size=10, color=SOFT)])
        plain = [(APP_NAME, "brand"), ("What the loan costs", "sub"), ("", "gap")] + [(a, b, "text") for a, b in facts] + [("", "gap"), (terms, "soft"), (f"Worked out with the {APP_NAME} app", "soft")]
        words = "\n".join(f"{a}: {b}" for a, b in facts) + f"\n{terms}"
        kit.open_share_card("Share the loan", card, "Loan", share_text=words.replace("\u2009", ""), copy_text=words.replace("\u2009", ""), plain_lines=plain)

    def _took_it(self, x):
        """The loan goes into Debts, with its interest: the plan out of debt knows it then."""
        kit, t = self.kit, self.typed
        who, wrong = kit.dlg_field(label="Who lends it to you?", hint_text="e.g. Cooperative", max_length=30, capitalization=ft.TextCapitalization.WORDS, autofocus=True), ft.Text("", size=12, color="red", visible=False)

        async def save(e):
            name = " ".join((who.value or "").split())
            if not name:
                wrong.value, wrong.visible = "Type a name.", True
                kit.redraw()
                return
            kit.page.pop_dialog()
            did = await kit.new_debt(name, kit.to_number(t["amount"]), f"Loan, {planner.in_words(len(x['rows']))}")
            plan = await self._kept("debt_plan", {})
            plan.setdefault("loans", {})[did] = {"rate": kit.to_number(t["rate"]), "per": t["per"], "least": round(x["pay"], 2), "way": t["way"], "months": len(x["rows"])}
            await self._keep("debt_plan", plan)
            await kit.open_page("Debts")
            kit.snack(f"{name} is in your debts. See “My plan out of debt” there.", color="#2E8B57", seconds=5)
        kit.show_dialog(ft.AlertDialog(modal=True, scrollable=True, bgcolor="#FFFFFF", title=ft.Text("Write the loan down", color=PURPLE, weight=ft.FontWeight.BOLD), content=ft.Container(ft.Column([ft.Text("It goes into your debts, with its interest and what you pay every month.", size=13, color=DARK), who, wrong], spacing=10, tight=True), width=300),
                                       actions=[ft.TextButton("Cancel", on_click=lambda e: kit.page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE)), ft.ElevatedButton("Save", on_click=save, style=ft.ButtonStyle(bgcolor="#2E8B57", color="white"))], actions_alignment=ft.MainAxisAlignment.END))

    # ==================================================================
    # THE PLAN OUT OF DEBT
    # ==================================================================
    async def _my_loans(self):
        """(the saved plan, [{"id", "name", "left", "rate" (a month, as a share), "least", "typed": what you typed}])"""
        plan = await self._kept("debt_plan", {})
        kept = plan.get("loans") if isinstance(plan.get("loans"), dict) else {}
        out = []
        for d in await self.kit.load_debts():
            left = logic.debt_left(d)
            if d.get("kind") == "i_owe" and left > 0:
                more = kept.get(str(d.get("id"))) if isinstance(kept.get(str(d.get("id"))), dict) else {}
                out.append({"id": str(d.get("id")), "name": str(d.get("person") or "Someone"), "left": left, "rate": planner.a_month(more.get("rate"), more.get("per") or "month"), "least": planner._amount(more.get("least")), "typed": more})
        return {**plan, "loans": kept}, out

    async def refresh_plan(self):
        kit, money = self.kit, (lambda v: self.kit.naira(about(v)))
        plan, loans = await self._my_loans()
        if not loans:
            async def loan(e):
                await kit.open_page("Loan")
            self.plan_body.controls = [kit.panel([ft.Row([ft.Icon(ft.Icons.CELEBRATION_ROUNDED, size=46, color=GOLD)], alignment=ft.MainAxisAlignment.CENTER), ft.Text("You owe nobody anything", size=18, color="white", weight=ft.FontWeight.W_800, text_align=ft.TextAlign.CENTER),
                                                  ft.Text("When you have debts of your own in the list, you see here which one to pay first, and when you are free.", size=13, color=SOFT, text_align=ft.TextAlign.CENTER), kit.wide_button("What does a loan cost?", ft.Icons.CALCULATE_ROUNDED, "#1E88E5", loan)], spacing=12)]
            return
        least = sum(x["least"] for x in loans)
        budget, way = planner._amount(plan.get("budget")) or max(least, sum(x["left"] for x in loans) / 12), plan.get("way") if plan.get("way") in ("dear", "small") else "dear"
        results = ft.Column([], spacing=12, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        state = {"budget": budget, "way": way}

        def count():
            results.controls = self._plan_result(loans, state, money, choose)

        def choose(v):
            async def go(e):
                state["way"] = v
                plan["way"] = v
                await self._keep("debt_plan", plan)
                count()
                kit.refresh(results)
            return go

        async def typed(e):
            state["budget"] = kit.to_number(e.control.value)
            count()
            kit.refresh(results)
            plan["budget"] = state["budget"]
            await self._keep("debt_plan", plan)

        def edit(one):
            return lambda e: self._loan_window(plan, one)
        rows = [ft.Container(ft.Row([kit.icon_tile(ft.Icons.HANDSHAKE_ROUNDED, "#CE93D8", 36), ft.Column([ft.Text(x["name"], size=14, color="white", weight=ft.FontWeight.BOLD, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                                                                                                        ft.Text(", ".join(w for w in ((f"{planner._amount(x['typed'].get('rate')):g}% a {x['typed'].get('per') or 'month'}" if x["rate"] else "no interest"), (f"at least {money(x['least'])} a month" if x["least"] else "")) if w), size=12, color=SOFT)], spacing=0, tight=True, expand=True),
                                    ft.Text(money(x["left"]), size=14, color=RED, weight=ft.FontWeight.BOLD), ft.Icon(ft.Icons.EDIT_ROUNDED, size=16, color=SOFT)], spacing=10, vertical_alignment=MIDDLE), on_click=edit(x), ink=True, border_radius=12, padding=ft.Padding(left=2, right=2, top=4, bottom=4)) for x in loans]
        count()
        self.plan_body.controls = [kit.panel([kit.panel_title("What you owe"), *rows, ft.Text("Tap one to write down its interest, and what you have to pay every month.", size=12, color=SOFT)], spacing=5),
                                   kit.panel([kit.field_with_caption(f"How much can you pay back every month? ({countries.money().sign})", kit.page_field(value=f"{budget:.0f}", on_change=typed, keyboard_type=ft.KeyboardType.NUMBER, max_length=15, counter=""))]), results]

    def _plan_result(self, loans, state, money, choose):
        kit, today = self.kit, datetime.date.today()
        both = {w: planner.pay_off(loans, state["budget"], w) for w in ("dear", "small")}
        if "needs" in both["dear"]:
            return [kit.panel([ft.Row([ft.Icon(ft.Icons.WARNING_ROUNDED, color=ORANGE, size=24), ft.Text(f"It takes at least {money(countries.step_up(both['dear']['needs']))} a month. With less, the interest grows faster than you pay.", size=14, color=ORANGE, weight=ft.FontWeight.BOLD, expand=True)], spacing=10)])]

        def free(months):
            y, m = planner.next_month(today.year, today.month, months)
            return f"{logic.MONTH_NAMES[m - 1]} {y}"
        cards, chosen = [], state["way"]
        for w, title, sub in (("dear", "Dearest first", "The highest interest goes first"), ("small", "Smallest first", "You see success sooner")):
            r, on = both[w], w == chosen
            cards.append(ft.Container(ft.Column([ft.Row([ft.Icon(ft.Icons.CHECK_CIRCLE_ROUNDED if on else ft.Icons.RADIO_BUTTON_UNCHECKED, size=18, color=GOLD if on else SOFT), ft.Text(title, size=14, color="white", weight=ft.FontWeight.W_800, expand=True)], spacing=6), ft.Text(sub, size=11, color=SOFT),
                                                 ft.Text(planner.in_words(r["months"]), size=17, color=GOLD, weight=ft.FontWeight.W_900), ft.Text(f"free in {free(r['months'])}", size=12, color="white"), ft.Text(f"Interest: {money(r['interest'])}", size=12, color=SOFT)], spacing=3, tight=True),
                                      expand=True, on_click=choose(w), ink=True, border_radius=16, padding=12, bgcolor=ft.Colors.with_opacity(0.16 if on else 0.07, ft.Colors.WHITE), border=ft.Border.all(1.5 if on else 1, GOLD if on else ft.Colors.with_opacity(0.2, ft.Colors.WHITE))))
        saved = both["small"]["interest"] - both["dear"]["interest"]
        names, r = {x["id"]: x["name"] for x in loans}, both[chosen]
        steps = [ft.Row([ft.Container(ft.Text(str(k + 1), size=13, color=INK, weight=ft.FontWeight.W_900), width=26, height=26, border_radius=13, bgcolor=GOLD, alignment=CENTRE), ft.Text(names[i], size=14, color="white", weight=ft.FontWeight.BOLD, expand=True, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS), ft.Text(f"gone in {free(m)}", size=12, color=SOFT)], spacing=10) for k, (i, m) in enumerate(r["done"])]
        first = names[r["done"][0][0]] if r["done"] else ""
        say = f"Dearest first saves you {money(saved)}." if saved >= 1 else "Both cost you the same. Take the smallest first: it feels better."
        if len(loans) < 2:  # with one debt there is nothing to choose
            one = both["dear"]
            return [kit.panel([ft.Text(f"Free in {free(one['months'])}", size=22, color=GOLD, weight=ft.FontWeight.W_900), ft.Text(f"{planner.in_words(one['months'])}, with {money(one['interest'])} interest." if one["interest"] >= 1 else f"{planner.in_words(one['months'])}.", size=13, color="white"),
                               ft.Text("Pay the same every month, and don't take a new one.", size=12, color=SOFT)], spacing=5)]
        return [kit.panel([kit.panel_title("Which one first?"), ft.Row(cards, spacing=10, vertical_alignment=ft.CrossAxisAlignment.STRETCH, intrinsic_height=True)], spacing=10), kit.panel([ft.Text(say, size=14, color=GREEN, weight=ft.FontWeight.BOLD), *steps,
                ft.Text(f"Every month: pay on each one what you have to, and everything else on {first}. When it is gone, its money goes to the next one.", size=12, color=SOFT)], spacing=9)]

    def _loan_window(self, plan, one):
        """The interest of a debt, and what has to be paid every month."""
        kit, t, state = self.kit, one["typed"], {"per": one["typed"].get("per") or "month"}
        rate = kit.dlg_field(label="Interest, % (0 when there is none)", value=f"{planner._amount(t.get('rate')):g}" if t.get("rate") else "", keyboard_type=ft.KeyboardType.NUMBER, max_length=6)
        least = kit.dlg_field(label="What you have to pay every month", value=f"{one['least']:.0f}" if one["least"] else "", keyboard_type=ft.KeyboardType.NUMBER, max_length=15)
        row = ft.Row([], spacing=8)

        def paint():
            def choose(v):
                def go(e):
                    state["per"] = v
                    paint()
                    kit.redraw()
                return go
            row.controls = [ft.Container(ft.Text(n, size=13, color="white" if state["per"] == v else PURPLE, weight=ft.FontWeight.BOLD), on_click=choose(v), ink=True, border_radius=12, bgcolor="#2E8B57" if state["per"] == v else "#F3EEF8", padding=ft.Padding(left=14, right=14, top=8, bottom=8)) for v, n in (("month", "a month"), ("year", "a year"))]
        paint()

        async def save(e):
            plan["loans"][one["id"]] = {**t, "rate": kit.to_number(rate.value), "per": state["per"], "least": kit.to_number(least.value)}
            await self._keep("debt_plan", plan)
            kit.page.pop_dialog()
            await kit.refresh_open_page()
        kit.show_dialog(ft.AlertDialog(modal=True, scrollable=True, bgcolor="#FFFFFF", title=ft.Text(one["name"], color=PURPLE, weight=ft.FontWeight.BOLD), content=ft.Container(ft.Column([rate, row, least], spacing=11, tight=True), width=300),
                                       actions=[ft.TextButton("Cancel", on_click=lambda e: kit.page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE)), ft.ElevatedButton("Save", on_click=save, style=ft.ButtonStyle(bgcolor="#2E8B57", color="white"))], actions_alignment=ft.MainAxisAlignment.END))
