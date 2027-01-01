"""My year: one picture to share, the figures month by month, and the whole year as a show, page after page (year_show.py).
main.py hands over what is needed of the app itself (kit)."""
import asyncio
import datetime
from types import SimpleNamespace

import flet as ft

import countries
import finance_logic as logic
import habits
from brand import APP_NAME

GOLD, INK, SOFT, GREEN, RED = "#FFD54F", "#2A0845", "#D9CFE6", "#5DE88C", "#FF8A80"
ENOUGH = 15  # entries, for a year that is worth looking back at


def celebrated(today):
    """The year to look back at: this one from 20 December on, and in January the one that is over."""
    return today.year if (today.month, today.day) >= (12, 20) else today.year - 1 if today.month == 1 else None


def whole_day(iso):
    """'Thursday, 24 December'"""
    d = datetime.date.fromisoformat(iso)
    return f"{habits.WEEKDAYS[d.weekday()]}, {d.day} {logic.MONTH_NAMES[d.month - 1]}"


class Year:
    def __init__(self, kit):
        self.kit = kit
        self.body = ft.Column([], spacing=12, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        self.year, self.amounts = self.suggested(), False
        self.show = None

    def suggested(self):
        """The year behind "My 2026" on the page Tools."""
        return celebrated(datetime.date.today()) or datetime.date.today().year

    async def open(self, year):
        self.year = year
        await self.kit.open_page("My Year")

    async def facts(self, year):
        """Everything that is known about a year."""
        kit, today = self.kit, datetime.date.today()
        f = SimpleNamespace(**logic.year_review(await kit.load_transactions(), year))
        f.over = today.year > year
        days = {d for d in await kit.all_days() if d[:4] == str(year)}
        f.written, f.streak = len(days), habits.in_a_row(days, min(today, datetime.date(year, 12, 31)))["best"]
        found = await kit.found()
        f.worlds = [k for k in habits.WORLDS if found.get(k, "")[:4] == str(year)]
        f.worlds_left = len(habits.WORLDS) - len(found)
        f.rounds = 0
        for g in await kit.load_ajo_groups():
            past = [h for c in g.get("past_cycles", []) for h in (c.get("history", []) if isinstance(c, dict) else c or [])]
            f.rounds += sum(1 for h in logic.ajo_rounds_over(g)[0] + past if str(h.get("date", ""))[:4] == str(year) and not h.get("skipped"))
        f.goals = sum(1 for g in await kit.load_goals() if kit.goal_numbers(g)[2] >= 100)
        return f

    # ==================================================================
    # THE PICTURE
    # ==================================================================
    def lines(self, f, amounts, most=7):
        """What the picture says: [(icon, text, value)], the most interesting first."""
        naira, out = self.kit.naira, []
        if f.most_at_once:
            d = datetime.date.fromisoformat(f.most_at_once["date"])
            out.append((ft.Icons.PAYMENTS_ROUNDED, "Big money came", f"{naira(f.most_at_once['amount'])}, {d.day} {d.strftime('%b')}" if amounts else f"{d.day} {logic.MONTH_NAMES[d.month - 1]}"))
        if f.best_month:
            out.append((ft.Icons.EMOJI_EVENTS_ROUNDED, "Best month", f.best_month))
        if f.streak >= 2:
            out.append((ft.Icons.LOCAL_FIRE_DEPARTMENT_ROUNDED, "Longest streak", f"{f.streak} days"))
        if f.worlds:
            out.append((ft.Icons.PUBLIC_ROUNDED, "Worlds discovered", str(len(f.worlds))))
        if f.rounds:
            out.append((ft.Icons.GROUPS_ROUNDED, f"{countries.circle()} rounds done", str(f.rounds)))
        if f.goals:
            out.append((ft.Icons.FLAG_ROUNDED, "Savings goals reached", str(f.goals)))
        if f.biggest:
            out.append((ft.Icons.SHOPPING_BAG_ROUNDED, "Biggest expense", f.biggest["note"][:22] + (f", {naira(f.biggest['amount'])}" if amounts else "")))
        out.append((ft.Icons.EDIT_NOTE_ROUNDED, "Entries recorded", f"{f.count:,}"))
        if f.top_spend_month:
            out.append((ft.Icons.TRENDING_DOWN_ROUNDED, "Spent most in", f.top_spend_month))
        return out[:most]

    @staticmethod
    def headline(f):
        if f.saved_pct is not None and f.saved_pct >= 1:
            return f"I kept {f.saved_pct:.0f}%", "of the money that came in"
        return f"{f.count:,} entries", f"recorded in {f.months} month{'s' if f.months != 1 else ''}"

    def card(self, f, amounts):
        kit, z = self.kit, self.kit.letters()  # (the same picture on a phone with large letters)
        big, small = self.headline(f)
        worlds = (f.worlds or ["first"])[:7]
        # the worlds of this year in an arc over a piece of sky, the first one large in the middle
        places = [(0, -4, 74), (-62, 12, 44), (62, 12, 44), (-106, 34, 36), (106, 34, 36), (-30, 58, 26), (34, 60, 26)]
        sky = ft.Stack([ft.Container(ft.Image(src=f"world_{k}.webp", width=size, height=size), left=132 + x - size / 2, top=8 + y) for k, (x, y, size) in zip(worlds, places)], width=264, height=88 if len(worlds) > 1 else 78)
        kids = [kit.brand_header(f"My {f.year}"), sky,
                ft.Column([ft.Text(big, size=34 / z, color=GOLD, weight=ft.FontWeight.W_900), ft.Text(small, size=14 / z, color="white")], spacing=0, tight=True)]
        if amounts:
            kids.append(ft.Column([kit.share_line("Money in", kit.naira(f.income), GREEN, 14 / z), kit.share_line("Money out", kit.naira(f.spent), RED, 14 / z), kit.share_line("Left", kit.naira(f.net), "white", 14 / z)], spacing=4, tight=True))
        kids.append(ft.Container(ft.Column([ft.Row([ft.Icon(icon, size=16, color=GOLD), ft.Text(label, size=12 / z, color=SOFT, expand=True), ft.Text(value, size=13 / z, color="white", weight=ft.FontWeight.BOLD)], spacing=6) for icon, label, value in self.lines(f, amounts)],
                                           spacing=6, tight=True), padding=12, border_radius=12, bgcolor=ft.Colors.with_opacity(0.14, ft.Colors.WHITE)))
        if f.categories:
            kids.append(ft.Text("Where it went", size=13 / z, color=SOFT, weight=ft.FontWeight.BOLD))
            for cat, amount, pct in f.categories[:4]:
                colour = kit.category_colour(cat)
                kids.append(ft.Row([ft.Icon(kit.category_icon(cat), size=18, color=colour),
                                    ft.Column([ft.Row([ft.Text(cat, size=13 / z, color="white", expand=True, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS), ft.Text(f"{pct:.0f}%" + (f", {kit.naira(amount)}" if amounts else ""), size=13 / z, color="white", weight=ft.FontWeight.BOLD)]),
                                               kit.progress_bar(pct, colour, 6)], spacing=3, tight=True, expand=True)], spacing=8))
        kids.append(ft.Text(f"Made with the {APP_NAME} app", size=10 / z, color=SOFT, text_align=ft.TextAlign.CENTER))
        return ft.Container(ft.Stack([
            ft.Container(ft.Image(src="night_sky.jpg", fit=ft.BoxFit.COVER), left=0, top=0, right=0, bottom=0),
            ft.Container(left=0, top=0, right=0, bottom=0, gradient=ft.LinearGradient(begin=ft.Alignment(-1, -1), end=ft.Alignment(1, 1), colors=["#8C5A17A0", "#CC160430"])),
            ft.Container(ft.Column(kids, spacing=10, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH), width=300, padding=18)]), width=300, clip_behavior=ft.ClipBehavior.HARD_EDGE)

    async def share(self, e=None):
        kit, f = self.kit, await self.facts(self.year)
        big, small = self.headline(f)

        def make(amounts):
            plain = [(f"{APP_NAME}", "brand"), (f"My {f.year}", "sub"), ("", "gap"), (big, "big"), (small, "text"), ("", "gap")]
            if amounts:
                plain += [("Money in", kit.fmt_money(f.income, 0), "good"), ("Money out", kit.fmt_money(f.spent, 0), "bad"), ("Left", kit.fmt_money(f.net, 0), "text"), ("", "gap")]
            plain += [(label, value, "soft") for _icon, label, value in self.lines(f, amounts)] + [("", "gap")]
            plain += [(cat, f"{pct:.0f}%", "text") for cat, _a, pct in f.categories[:4]] + [("", "gap"), (f"Made with the {APP_NAME} app", "soft")]
            return self.card(f, amounts), plain
        card, plain = make(self.amounts)
        kit.open_share_card(f"Share my {f.year}", card, f"My_{f.year}", share_text=f"My {f.year} in one picture. Made with {APP_NAME}.", plain_lines=plain, remake=(self.amounts, make))

    # ==================================================================
    # THE PAGE
    # ==================================================================
    async def refresh(self):
        kit, year, amounts = self.kit, self.year, self.amounts
        f, this = await self.facts(year), datetime.date.today().year

        def go(step):
            async def handler(e):
                self.year = min(max(year + step, 2020), this)
                await kit.refresh_open_page()
            return handler

        async def switch_amounts(e):
            self.amounts = bool(e.control.value)
            await kit.refresh_open_page()

        async def watch(e):
            await self.watch(year)
        head = kit.panel([ft.Row([
            ft.IconButton(ft.Icons.CHEVRON_LEFT_ROUNDED, icon_color="white", on_click=go(-1), tooltip="Year before"),
            ft.Text(str(year), size=18, color="white", weight=ft.FontWeight.W_800, expand=True, text_align=ft.TextAlign.CENTER),
            ft.IconButton(ft.Icons.CHEVRON_RIGHT_ROUNDED, icon_color="white" if year < this else ft.Colors.with_opacity(0.25, ft.Colors.WHITE), on_click=go(1) if year < this else None, tooltip="Year after")])], spacing=0)
        if not f.count:
            self.body.controls = [head, kit.panel([ft.Text(f"There are no entries for {year}.", color="white", size=14)])]
            return
        peak = max([1.0] + [max(a, b) for a, b in f.by_month])

        def month_line(i, a, b):
            async def open_month(e):
                await kit.open_month(year, i + 1)
            return ft.Container(ft.Row([
                ft.Text(logic.MONTH_NAMES[i][:3], size=13, color="white", weight=ft.FontWeight.BOLD, width=34),
                ft.Column([kit.progress_bar(a / peak * 100, GREEN, 6), kit.progress_bar(b / peak * 100, "#EF5350", 6)], spacing=3, tight=True, expand=True),
                ft.Text(kit.naira(a - b), size=13, color=GREEN if a >= b else RED, weight=ft.FontWeight.BOLD, width=104, text_align=ft.TextAlign.RIGHT)],
                spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER), on_click=open_month, ink=True, border_radius=8, padding=ft.Padding(left=2, right=2, top=5, bottom=5))
        self.body.controls = [
            head,
            *([kit.gold_button(f"Watch my {year}", ft.Icons.PLAY_CIRCLE_ROUNDED, watch)] if f.count >= ENOUGH else []),
            ft.Row([ft.Container(self.card(f, amounts), border_radius=20, clip_behavior=ft.ClipBehavior.ANTI_ALIAS)], alignment=ft.MainAxisAlignment.CENTER),
            kit.panel([ft.Row([ft.Column([ft.Text("Show amounts on the picture", size=14, color="white", weight=ft.FontWeight.BOLD), ft.Text("On: everybody can read them" if amounts else "Off: safe to post", size=12, color=SOFT)], spacing=0, tight=True, expand=True),
                               ft.Switch(value=amounts, on_change=switch_amounts, active_color="#43A047")]),
                       kit.wide_button("Share the picture", ft.Icons.IOS_SHARE_ROUNDED, "#2E8B57", self.share)], spacing=10),
            kit.panel([kit.panel_title("Month by month"), ft.Text("Green is money in, red is money out. The figure is what was left.", size=12, color=SOFT)]
                      + [month_line(i, a, b) for i, (a, b) in enumerate(f.by_month) if a or b], spacing=4)]

    async def banner(self, today, transactions):
        """On Home around New Year, until you have watched it or put it away."""
        kit, year = self.kit, celebrated(today)
        if not year or await kit.prefs.get(f"year_card_hidden_{year}") == "1" or sum(1 for t in transactions if str(t.get("date", ""))[:4] == str(year)) < ENOUGH:
            return None

        async def watch(e):
            await self.watch(year)

        async def hide(e):
            await kit.prefs.set(f"year_card_hidden_{year}", "1")
            await kit.refresh_open_page()
        return ft.Container(
            ft.Row([ft.Icon(ft.Icons.PLAY_CIRCLE_ROUNDED, color=INK, size=30),
                    ft.Column([ft.Text(f"Your {year} is ready. Watch it!", color=INK, size=15, weight=ft.FontWeight.W_800), ft.Text("Your best month, and the day big money came", color=INK, size=12)], spacing=0, tight=True, expand=True),
                    ft.IconButton(ft.Icons.CLOSE_ROUNDED, icon_color=INK, icon_size=18, on_click=hide, tooltip="Hide")], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            padding=ft.Padding(left=14, right=4, top=8, bottom=8), border_radius=20, on_click=watch, ink=True,
            gradient=ft.LinearGradient(begin=ft.Alignment(-1, 0), end=ft.Alignment(1, 0), colors=["#FFD54F", "#FFB74D"]))

    # ==================================================================
    # THE SHOW
    # ==================================================================
    async def watch(self, year):
        kit = self.kit
        if not kit.free():
            return
        if self.show is None:
            module = await asyncio.to_thread(__import__, "year_show")
            self.show = module.YearShow(kit.stage(), kit.box())
        f = await self.facts(year)
        f.name, f.hidden, f.naira = kit.name(), (await kit.prefs.get("hide_amounts")) == "1", kit.naira
        f.look = {c: (kit.category_icon(c), kit.category_colour(c)) for c, _a, _p in f.categories[:4]}
        kit.load_sounds((("storm_coin", 0.85),))
        kit.on_stage(self.show)
        try:
            answer = await self.show.watch(f)
        except Exception as ex:
            kit.problem("My year", ex)
            answer = ""
        await kit.off_stage()
        if answer:
            await kit.prefs.set(f"year_card_hidden_{year}", "1")  # seen to the end: now it is under Tools
        if answer in ("share", "year"):
            await self.open(year)
        else:
            await kit.refresh_open_page()
        if answer == "share":
            await asyncio.sleep(0.3)
            await self.share()
