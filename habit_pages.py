"""The pages and windows about habits: days in a row, the evening question, your week, savings challenges, and your own
galaxy with the worlds you discovered. The rules behind them are in habits.py; main.py hands over what is needed of
the app itself (kit)."""
import asyncio
import calendar
import datetime
import json
import math

import flet as ft

import countries
import habits
from brand import APP_NAME

GOLD, INK, SOFT, GREEN, RED, SKY = "#FFD54F", "#2A0845", "#D9CFE6", "#5DE88C", "#FF8A80", "#80D8FF"
PURPLE, DARK = "#4B0082", "#222222"  # on the white pop-ups; at night main.py turns them light
VIOLET = "#8E6BFF"
CENTRE = ft.Alignment(0, 0)
CURVE = ft.AnimationCurve
# where every world has its place: around "First Light", which everybody finds first
ORBITS = (("run7", "quiet", "backup", "goal"),
          ("run30", "kept", "budget", "free", "trust", "todos", "ajo"),
          ("run100", "drops", "kept3", "goal3", "days", "newyear", "run365", "weekend", "weeks", "many"))
# and behind the pages at night: parts of the screen's width and height, and how large
SPOTS = {"first": (0.84, 0.13, 78), "run7": (0.10, 0.30, 58), "quiet": (0.92, 0.40, 40), "backup": (0.16, 0.90, 46), "goal": (0.70, 0.62, 44), "run30": (0.05, 0.62, 60), "kept": (0.94, 0.72, 52),
         "budget": (0.40, 0.045, 34), "free": (0.30, 0.76, 50), "trust": (0.60, 0.88, 44), "todos": (0.52, 0.36, 34), "ajo": (0.86, 0.92, 54), "run100": (0.08, 0.10, 62), "drops": (0.76, 0.28, 38),
         "kept3": (0.28, 0.48, 46), "goal3": (0.62, 0.14, 50), "days": (0.44, 0.60, 36), "newyear": (0.24, 0.20, 72), "run365": (0.97, 0.55, 60), "weekend": (0.50, 0.98, 42), "weeks": (0.12, 0.46, 50), "many": (0.74, 0.47, 66)}


def world_pic(key, size, known=True, **more):
    """A world; the ones that are still to be found show only their outline."""
    return ft.Image(src=f"world_{key}.webp", width=size, height=size, gapless_playback=True,
                    **({} if known else {"color": ft.Colors.with_opacity(0.42, VIOLET), "color_blend_mode": ft.BlendMode.SRC_IN}), **more)


def day_name(d, today):
    if d == today:
        return "today"
    if d == today - habits.DAY:
        return "yesterday"
    return f"{habits.WEEKDAYS[d.weekday()]} {d.day} {calendar.month_name[d.month]}"


def short_day(d):
    return f"{d.day} {calendar.month_abbr[d.month]}" + (f" {d.year}" if d.year != datetime.date.today().year else "")


def clock(hour, minute):
    return f"{hour % 12 or 12}:{minute:02d} {'AM' if hour < 12 else 'PM'}"


def bar(share, colour, height=8):
    """A progress bar; share: 0 to 1."""
    full = round(max(0.0, min(1.0, share)) * 1000)
    parts = [ft.Container(expand=n, height=height, bgcolor=c, border_radius=height / 2) for n, c in ((full, colour), (1000 - full, None)) if n]
    return ft.Container(ft.Row(parts, spacing=0), height=height, border_radius=height / 2, bgcolor=ft.Colors.with_opacity(0.18, ft.Colors.WHITE))


class Habits:
    def __init__(self, kit):
        self.kit = kit
        self.week_body = ft.Column([], spacing=12, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        self.challenge_body = ft.Column([], spacing=12, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        self.galaxy_body = ft.Column([], spacing=12, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        self.week_view = {"monday": None, "amounts": False}
        self.show = None
        self.looking = False
        self.known = {}      # the worlds, as they were read last (for the sky behind the pages)
        self.places = {"size": None, "at": {}}  # where you have put them yourself
        self.sky = None      # where they stand in it
        self.may_ask = False  # the evening question, at the next quiet moment (after "what is new")

    # ==================================================================
    # WHAT IS SAVED
    # ==================================================================
    async def _saved(self, key, kind, default):
        try:
            raw = await self.kit.prefs.get(key)
            value = json.loads(raw) if raw else default
            return value if isinstance(value, kind) else default
        except Exception:
            return default

    async def quiet(self):
        """The days you marked as "nothing today"."""
        return [d for d in await self._saved("quiet_days", list, []) if isinstance(d, str)]

    async def mark_quiet(self, day, on=True):
        days = set(await self.quiet())
        (days.add if on else days.discard)(day)
        await self.kit.prefs.set("quiet_days", json.dumps(sorted(days)[-800:]))

    async def challenges(self):
        return [c for c in await self._saved("challenges", list, []) if habits.sound_challenge(c)]

    async def save_challenges(self, items):
        await self.kit.prefs.set("challenges", json.dumps(items[-40:]))

    async def found(self):
        """{world: the day you discovered it}"""
        self.known = {k: v for k, v in (await self._saved("worlds_found", dict, {})).items() if k in habits.WORLDS and isinstance(v, str)}
        self.places = sound_places(await self._saved("sky_places", dict, {}))
        return dict(self.known)

    async def evening(self):
        """{"on": None (not asked yet), True or False, "hour", "minute"}"""
        e = await self._saved("evening_question", dict, {})
        hour, minute = e.get("hour"), e.get("minute")
        good = isinstance(hour, int) and isinstance(minute, int) and 0 <= hour < 24 and 0 <= minute < 60
        return {"on": e.get("on") if isinstance(e.get("on"), bool) else None, "hour": hour if good else 20, "minute": minute if good else 0}

    async def set_evening(self, **change):
        await self.kit.prefs.set("evening_question", json.dumps({**await self.evening(), **change}))

    async def row(self, today=None):
        today = today or datetime.date.today()
        return habits.in_a_row(await self.kit.all_days(), today)

    async def states(self, items, today):
        entries, days, quiet = await self.kit.load_transactions(), await self.kit.all_days(), set(await self.quiet())
        return {c["id"]: habits.challenge_state(c, entries, days, quiet, today) for c in items}

    # ==================================================================
    # HOME: THE ROW OF DAYS
    # ==================================================================
    async def strip(self, today):
        """The card on Home. None before the first entry."""
        kit, days, found = self.kit, await self.kit.all_days(), await self.found()
        if not days:
            return None
        row = habits.in_a_row(days, today)
        n, done = row["now"], row["today"]
        if n >= 2:
            title = f"{n} days in a row"
        elif n == 1:
            title = "Day 1 of a new streak" if row["best"] > 1 else "Your streak begins"
        else:
            title = "Start a new streak today"
        if done:
            sub = "Today is written down" + (". Your longest streak so far" if n >= 3 and n == row["best"] else "")
        elif n:
            sub = f"Write down today and make it {n + 1}"
        else:
            sub = f"Your longest streak: {row['best']} day{'s' if row['best'] != 1 else ''}"
        flame = ft.Container(ft.Icon(ft.Icons.LOCAL_FIRE_DEPARTMENT_ROUNDED, size=25, color=INK if done else "#FFB74D"), width=44, height=44, border_radius=22, alignment=CENTRE,
                             gradient=ft.LinearGradient(begin=ft.Alignment(0, -1), end=ft.Alignment(0, 1), colors=["#FFE082", "#FF9D3C"]) if done else None,
                             bgcolor=None if done else ft.Colors.with_opacity(0.14, "#FFB74D"))

        async def to_galaxy(e):
            await kit.open_page("My Galaxy")

        async def explain(e):
            await self.open_row()
        newest = max(found, key=lambda k: (found[k], list(habits.WORLDS).index(k)), default="first")
        world = ft.Container(ft.Column([world_pic(newest, 34, newest in found), ft.Text(f"{len(found)} of {len(habits.WORLDS)}", size=10, color=GOLD, weight=ft.FontWeight.BOLD)],
                                       spacing=0, tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER), on_click=to_galaxy, ink=True, border_radius=12, padding=ft.Padding(left=8, right=6, top=2, bottom=2), tooltip="My galaxy")
        kids = [ft.Row([ft.Container(ft.Row([flame, ft.Column([ft.Text(title, size=16, color="white", weight=ft.FontWeight.W_800), ft.Text(sub, size=12, color=SOFT)], spacing=0, tight=True, expand=True)], spacing=12),
                                     expand=True, on_click=explain, ink=True, border_radius=12), world], spacing=4),
                ft.Container(ft.Row([self._day_dot(d, how, "MTWTFSS"[k]) for k, (d, how) in enumerate(habits.weeks_back(days, today, 1)[0])], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                             on_click=explain, border_radius=12, padding=ft.Padding(left=4, right=4, top=0, bottom=0))]
        if not done:
            async def nothing(e):
                await self.nothing_on(today)
            kids.append(ft.Row([self._pill("Write it down", ft.Icons.EDIT_ROUNDED, kit.open_add, True), self._pill("Nothing today", ft.Icons.NIGHTLIGHT_ROUNDED, nothing)], spacing=10))
        return kit.panel(kids, spacing=10)

    def _pill(self, words, icon, handler, gold=False):
        colour = INK if gold else "white"
        return ft.Container(ft.Row([ft.Icon(icon, size=16, color=colour), ft.Text(words, size=13, color=colour, weight=ft.FontWeight.BOLD, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)], spacing=6, alignment=ft.MainAxisAlignment.CENTER),
                            height=38, border_radius=19, expand=True, on_click=handler, ink=True, bgcolor=GOLD if gold else ft.Colors.with_opacity(0.10, ft.Colors.WHITE),
                            border=None if gold else ft.Border.all(1, ft.Colors.with_opacity(0.35, ft.Colors.WHITE)))

    @staticmethod
    def _day_dot(d, how, letter):
        size = 27
        look = {"done": dict(bgcolor=GOLD), "today": dict(border=ft.Border.all(2, GOLD)), "missed": dict(bgcolor=ft.Colors.with_opacity(0.13, ft.Colors.WHITE))}.get(how, dict(border=ft.Border.all(1, ft.Colors.with_opacity(0.22, ft.Colors.WHITE))))
        inside = ft.Icon(ft.Icons.CHECK_ROUNDED, size=17, color=INK) if how == "done" else ft.Text("–", size=13, color=SOFT) if how == "missed" else None
        return ft.Column([ft.Text(letter, size=10, color=GOLD if how == "today" else SOFT, weight=ft.FontWeight.BOLD), ft.Container(inside, width=size, height=size, border_radius=size / 2, alignment=CENTRE, **look)],
                         spacing=3, tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER)

    async def nothing_on(self, day):
        """"Nothing today" (or on a day that was missed)."""
        kit, today = self.kit, datetime.date.today()
        await self.mark_quiet(day.isoformat())
        row = await self.row(today)
        kit.snack(f"Nothing spent {day_name(day, today) if day >= today - habits.DAY else 'on ' + day_name(day, today)}. " + (f"{row['now']} days in a row." if row["now"] >= 2 else "Written down."), color="#2E8B57")
        await kit.refresh_open_page()

    # ------------------------------------------------------------------ the window about the row
    async def open_row(self):
        kit, today = self.kit, datetime.date.today()
        days = await kit.all_days()
        row, evening = habits.in_a_row(days, today), await self.evening()
        n = row["now"]

        def fill_in(d):
            async def go_on(e):
                kit.page.pop_dialog()
                await self.ask_about(d)
            return go_on

        def cell(d, how):
            open_day = how in ("missed", "today", "before") and d >= today - 60 * habits.DAY
            look = {"done": dict(bgcolor=GOLD), "today": dict(border=ft.Border.all(2, "#EF6C00")), "missed": dict(border=ft.Border.all(1, "#C62828")), "before": dict(border=ft.Border.all(1, "#DDDDDD"))}.get(how, {})
            return ft.Container(ft.Text(str(d.day), size=12, color="#2B1200" if how == "done" else "#757575" if how in ("later", "before") else DARK, weight=ft.FontWeight.BOLD), width=33, height=33, border_radius=17, alignment=CENTRE,
                                on_click=fill_in(d) if open_day else None, ink=open_day, **look)
        weeks = habits.weeks_back(days, today)
        grid = ft.Column([ft.Row([ft.Container(ft.Text(c, size=11, color="#757575", weight=ft.FontWeight.BOLD), width=33, alignment=CENTRE) for c in "MTWTFSS"], alignment=ft.MainAxisAlignment.SPACE_BETWEEN)]
                         + [ft.Row([cell(d, how) for d, how in week], alignment=ft.MainAxisAlignment.SPACE_BETWEEN) for week in weeks], spacing=5, tight=True)
        missed = any(how == "missed" for week in weeks for _d, how in week)

        async def change_evening(e):
            kit.page.pop_dialog()
            await self.open_evening()
        when = f"Every evening at {clock(evening['hour'], evening['minute'])}" if evening["on"] else "Off"
        kit.show_dialog(ft.AlertDialog(
            scrollable=True, modal=True, bgcolor="#FFFFFF",
            title=ft.Text(f"{n} day{'s' if n != 1 else ''} in a row" if n else "Your streak", color=PURPLE, weight=ft.FontWeight.BOLD),
            content=ft.Container(ft.Column([
                ft.Text("A day counts when you write something down, or say that you spent nothing.", color=DARK, size=13),
                grid,
                ft.Text(("Tap a day with a red ring to fill it in. " if missed else "") + f"Your longest streak: {row['best']} day{'s' if row['best'] != 1 else ''}.", color="#666666", size=12),
                *([ft.Container(ft.Row([ft.Icon(ft.Icons.NOTIFICATIONS_ACTIVE_ROUNDED, color="#EF6C00", size=22), ft.Column([ft.Text("Evening question", size=14, color=PURPLE, weight=ft.FontWeight.BOLD), ft.Text(when, size=12, color=DARK)], spacing=0, tight=True, expand=True),
                                        ft.Icon(ft.Icons.CHEVRON_RIGHT_ROUNDED, color="#757575", size=20)], spacing=10), on_click=change_evening, ink=True, border_radius=12, bgcolor="#F3E9FF", padding=10)] if kit.can_ring() else [])],
                spacing=12, tight=True), width=300),
            actions=[ft.TextButton("Close", on_click=lambda e: kit.page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE))], actions_alignment=ft.MainAxisAlignment.END))

    async def ask_about(self, d):
        """A day without a record: what happened?"""
        kit, today = self.kit, datetime.date.today()

        async def nothing(e):
            kit.page.pop_dialog()
            await self.nothing_on(d)

        async def write(e):
            kit.page.pop_dialog()
            await kit.open_add_on(d)
        words = day_name(d, today)
        kit.show_dialog(ft.AlertDialog(
            scrollable=True, modal=True, bgcolor="#FFFFFF", title=ft.Text(words[:1].upper() + words[1:], color=PURPLE, weight=ft.FontWeight.BOLD),
            content=ft.Container(ft.Column([ft.Text("Did you spend something that day?", color=DARK, size=14),
                                            self._choice(ft.Icons.EDIT_ROUNDED, "#EF6C00", "Yes, write it down", "The window opens on that day", write),
                                            self._choice(ft.Icons.NIGHTLIGHT_ROUNDED, "#1E88E5", "No, nothing", "The day counts in your streak", nothing)], spacing=10, tight=True), width=300),
            actions=[ft.TextButton("Cancel", on_click=lambda e: kit.page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE))], actions_alignment=ft.MainAxisAlignment.END))

    @staticmethod
    def _choice(icon, colour, title, sub, handler):
        return ft.Container(ft.Row([ft.Icon(icon, color=colour, size=24), ft.Column([ft.Text(title, size=14, color=PURPLE, weight=ft.FontWeight.BOLD), ft.Text(sub, size=12, color=DARK)], spacing=0, tight=True, expand=True)], spacing=12),
                            on_click=handler, ink=True, border_radius=12, bgcolor="#F3E9FF", padding=12)

    # ==================================================================
    # THE EVENING QUESTION
    # ==================================================================
    async def open_evening(self):
        """On or off, at what time, and what became of the last question."""
        kit, at = self.kit, dict(await self.evening())
        switch = ft.Switch(value=bool(at["on"]), active_color="#2E8B57")
        time_text = ft.Text(clock(at["hour"], at["minute"]), color="#2A0845", weight=ft.FontWeight.BOLD)

        def picked(e):
            t = e.control.value
            if isinstance(t, datetime.time):
                at.update(hour=t.hour, minute=t.minute)
                time_text.value, switch.value = clock(t.hour, t.minute), True
                kit.redraw()
        picker = ft.TimePicker(value=datetime.time(at["hour"], at["minute"]), on_change=picked, help_text="Ask me at")

        async def save(e):
            kit.page.pop_dialog()
            await self.set_evening(on=bool(switch.value), hour=at["hour"], minute=at["minute"])
            if switch.value:
                kit.ask_permission()
            kit.snack(f"I will ask you every evening at {clock(at['hour'], at['minute'])}." if switch.value else "The evening question is off.", color="#2E8B57" if switch.value else PURPLE)
            await kit.refresh_open_page()
        kit.show_dialog(ft.AlertDialog(
            scrollable=True, modal=True, bgcolor="#FFFFFF", title=ft.Text("Evening question", color=PURPLE, weight=ft.FontWeight.BOLD),
            content=ft.Container(ft.Column([
                ft.Text("Once a day your phone asks what you spent. You can answer right there, in the notification. It stays quiet when you have written something down yourself that day.", color=DARK, size=13),
                ft.Row([ft.Text("Ask me every evening", color=DARK, size=14, weight=ft.FontWeight.BOLD, expand=True), switch]),
                ft.Row([ft.Text("At", color=DARK, size=14, weight=ft.FontWeight.BOLD, expand=True), ft.ElevatedButton(content=time_text, on_click=lambda e: kit.show_dialog(picker), style=ft.ButtonStyle(bgcolor="#FFD700"))]),
                *(await self._evening_news() if at["on"] else [])], spacing=12, tight=True), width=300),
            actions=[ft.TextButton("Cancel", on_click=lambda e: kit.page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE)), ft.ElevatedButton("Save", on_click=save, style=ft.ButtonStyle(bgcolor="#2E8B57", color="white"))],
            actions_alignment=ft.MainAxisAlignment.END))

    async def _evening_news(self):
        """What became of the last question, and when the next one comes."""
        kit, now = self.kit, datetime.datetime.now()
        try:
            last, coming = await kit.evening_news(now)
        except Exception as ex:
            kit.problem("Evening question", ex)
            return []

        def name(moment):
            return {0: "today", 1: "yesterday", -1: "tomorrow"}.get((now.date() - moment.date()).days) or f"on {moment.day} {moment.strftime('%B')}"

        def line(icon, colour, words, handler=None):
            return ft.Container(ft.Row([ft.Icon(icon, color=colour, size=20), ft.Text(words, size=12, color=DARK, expand=True)] + ([ft.Icon(ft.Icons.CHEVRON_RIGHT_ROUNDED, color="#757575", size=18)] if handler else []), spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                                on_click=handler, ink=handler is not None)

        async def to_battery(e):
            kit.page.pop_dialog()
            await kit.app_page()

        async def to_notifications(e):
            kit.page.pop_dialog()
            await kit.notification_page()
        out = []
        if last:
            moment, how = last
            day, hour = name(moment), clock(moment.hour, moment.minute)
            tip = "Tap here, then Battery, and choose \"No restrictions\"."
            out.append({"asked": lambda: line(ft.Icons.CHECK_CIRCLE_ROUNDED, "#2E8B57", f"Your phone asked you {day} at {hour}."),
                        "blocked": lambda: line(ft.Icons.NOTIFICATIONS_OFF_ROUNDED, "#C62828", f"Your phone kept it back {day}: notifications are off for this app. Tap here and allow them.", to_notifications),
                        "late": lambda: line(ft.Icons.SCHEDULE_ROUNDED, "#EF6C00", "Your phone is a little late today. The question still comes."),
                        "stopped": lambda: line(ft.Icons.BATTERY_ALERT_ROUNDED, "#C62828", f"Your phone stopped the question {day}, probably to save battery. {tip}", to_battery),
                        "had": lambda: line(ft.Icons.BATTERY_ALERT_ROUNDED, "#EF6C00", f"Your phone had the question for {day} at {hour}. You saw nothing? {tip}", to_battery),
                        "quiet": lambda: line(ft.Icons.NIGHTLIGHT_ROUNDED, "#1E88E5", f"It stayed quiet {day}, because something was already written down.")}[how]())
        if coming:
            out.append(line(ft.Icons.NOTIFICATIONS_ACTIVE_ROUNDED, "#EF6C00", f"The next question comes {name(coming)} at {clock(coming.hour, coming.minute)}."))
        return [ft.Container(ft.Column(out, spacing=8, tight=True), bgcolor="#F3E9FF", border_radius=12, padding=10)] if out else []

    async def offer_evening(self):
        """Asked once, after there is something to be proud of. Returns True when the window is there."""
        kit = self.kit
        if not kit.can_ring() or (await self.evening())["on"] is not None:
            return False

        def answer(on):
            async def go_on(e):
                kit.page.pop_dialog()
                await self.set_evening(on=on)
                if on:
                    kit.ask_permission()
                    kit.snack("I will ask you every evening at 8:00 PM. You can change the time in Settings.", color="#2E8B57", seconds=5)
                await kit.refresh_open_page()
            return go_on
        kit.show_dialog(ft.AlertDialog(
            scrollable=True, modal=True, bgcolor="#FFFFFF",
            content=ft.Container(ft.Column([
                ft.Row([ft.Container(ft.Icon(ft.Icons.LOCAL_FIRE_DEPARTMENT_ROUNDED, size=40, color="#FF9D3C"), width=72, height=72, border_radius=36, alignment=CENTRE, bgcolor=ft.Colors.with_opacity(0.15, "#FF9D3C"))], alignment=ft.MainAxisAlignment.CENTER),
                ft.Text("Shall I ask you every evening?", size=19, color=PURPLE, weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER),
                ft.Text("At 8 PM your phone asks: what did you spend today? Answer right there, in the notification, and your streak grows. One question a day, never more.", color=DARK, size=13, text_align=ft.TextAlign.CENTER)],
                spacing=12, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH), width=300),
            actions=[ft.TextButton("No, thanks", on_click=answer(False), style=ft.ButtonStyle(color=PURPLE)), ft.ElevatedButton("Yes, ask me", on_click=answer(True), style=ft.ButtonStyle(bgcolor="#2E8B57", color="white"))],
            actions_alignment=ft.MainAxisAlignment.END))
        return True

    async def coming_questions(self, now, show_amounts=True, after=None):
        """For the phone's alarm clock (see habits.evening_questions). after: the phone can still be late with the last one."""
        evening = await self.evening()
        if not evening["on"]:
            return []
        items = [c for c in await self.challenges() if not c["ended"]]
        extra = habits.challenge_word(items, await self.states(items, now.date()), show_amounts) if items else ""
        return habits.evening_questions(await self.row(now.date()), now, evening["hour"], evening["minute"], extra, said=now.date().isoformat() in await self.kit.own_days(),
                                        alerts=await self.kit.today_by_bank(), after=after)

    # ==================================================================
    # MY WEEK
    # ==================================================================
    async def week_banner(self, today):
        """On Home from Saturday evening until Tuesday, until you have looked or put it away."""
        kit = self.kit
        if today.weekday() == 6 or today.weekday() == 5 and datetime.datetime.now().hour >= 18:
            monday = habits.monday_of(today)
        elif today.weekday() <= 1:
            monday = habits.monday_of(today) - 7 * habits.DAY
        else:
            return None
        if await kit.prefs.get("week_seen") == monday.isoformat():
            return None
        story = habits.week_story(await kit.load_transactions(), monday, today, await kit.all_days())
        if story["this"]["count"] < 3:
            return None

        async def look(e):
            self.week_view["monday"] = monday
            await kit.open_page("My Week")

        async def away(e):
            await kit.prefs.set("week_seen", monday.isoformat())
            await kit.refresh_open_page()
        return ft.Container(
            ft.Row([ft.Icon(ft.Icons.INSIGHTS_ROUNDED, color=INK, size=24),
                    ft.Column([ft.Text("Your week in one picture", color=INK, size=15, weight=ft.FontWeight.W_800), ft.Text(f"{story['head']} {story['sub']}", color=INK, size=12, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS)], spacing=0, tight=True, expand=True),
                    ft.IconButton(ft.Icons.CLOSE_ROUNDED, icon_color=INK, icon_size=18, on_click=away, tooltip="Hide")], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            padding=ft.Padding(left=14, right=4, top=8, bottom=8), border_radius=20, on_click=look, ink=True,
            gradient=ft.LinearGradient(begin=ft.Alignment(-1, 0), end=ft.Alignment(1, 0), colors=["#80E8D0", "#7FC8FF"]))

    def _week_facts(self, w, row, amounts):
        """[(icon, words, value)] for the picture."""
        naira, out = self.kit.naira, []
        if w["top"]:
            out.append((ft.Icons.SHOPPING_BAG_ROUNDED, "Most went to", f"{w['top'][0]}, {w['top'][1]:.0f}%"))
        if w["quietest"]:
            out.append((ft.Icons.NIGHTLIGHT_ROUNDED, "Quietest day", w["quietest"][0] + (f", {naira(w['quietest'][1])}" if amounts else "")))
        out.append((ft.Icons.EDIT_NOTE_ROUNDED, "Written down", f"{sum(w['written'])} of {max(1, min(7, w['over']))} days"))
        if row["now"] >= 2:
            out.append((ft.Icons.LOCAL_FIRE_DEPARTMENT_ROUNDED, "In a row", f"{row['now']} days"))
        return out

    def _week_card(self, w, row, amounts):
        kit = self.kit
        most = max(w["this"]["days"] + [1.0])
        bars = []
        for k, spent in enumerate(w["this"]["days"]):
            here, high = k < w["over"], 58 * spent / most
            colour = GOLD if spent == most and spent > 1 else VIOLET
            bars.append(ft.Column([ft.Container(ft.Container(height=max(4, high), width=22, border_radius=6, bgcolor=colour if here and spent > 0 else ft.Colors.with_opacity(0.22, ft.Colors.WHITE)), height=60, alignment=ft.Alignment(0, 1)),
                                   ft.Text("MTWTFSS"[k], size=11, color=SOFT, weight=ft.FontWeight.BOLD)], spacing=4, tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER))
        kids = [kit.brand_header("My week"), ft.Text(habits.week_name(w["monday"]), size=13, color=SOFT, weight=ft.FontWeight.BOLD),
                ft.Column([ft.Text(w["head"], size=34, color=GOLD, weight=ft.FontWeight.W_900), ft.Text(w["sub"], size=14, color="white")], spacing=0, tight=True)]
        if amounts:
            kids.append(ft.Column([kit.share_line("Money out", kit.naira(w["this"]["spent"]), RED, 14), kit.share_line("The week before", kit.naira(w["before"]["spent"]), SOFT, 14)] +
                                  ([kit.share_line("Money in", kit.naira(w["this"]["came"]), GREEN, 14)] if w["this"]["came"] else []), spacing=4, tight=True))
        kids += [ft.Container(ft.Row(bars, alignment=ft.MainAxisAlignment.SPACE_BETWEEN), padding=ft.Padding(left=12, right=12, top=10, bottom=6), border_radius=12, bgcolor=ft.Colors.with_opacity(0.10, ft.Colors.WHITE)),
                 ft.Container(ft.Column([ft.Row([ft.Icon(i, size=16, color=GOLD), ft.Text(t, size=12, color=SOFT, expand=True), ft.Text(v, size=13, color="white", weight=ft.FontWeight.BOLD)], spacing=6) for i, t, v in self._week_facts(w, row, amounts)], spacing=6, tight=True),
                              padding=12, border_radius=12, bgcolor=ft.Colors.with_opacity(0.12, ft.Colors.WHITE)),
                 ft.Text(f"Made with the {APP_NAME} app", size=10, color=SOFT, text_align=ft.TextAlign.CENTER)]
        return kit.share_card_shell(kids)

    async def refresh_week(self):
        kit, today = self.kit, datetime.date.today()
        first = habits.week_shown_first(today)
        monday = self.week_view["monday"] = min(self.week_view["monday"] or first, habits.monday_of(today))
        entries, days = await kit.load_transactions(), await kit.all_days()
        w, row, amounts = habits.week_story(entries, monday, today, days), habits.in_a_row(days, today), self.week_view["amounts"]
        await kit.prefs.set("week_seen", max(await kit.prefs.get("week_seen") or "", monday.isoformat()))

        def step(weeks):
            async def go_on(e):
                self.week_view["monday"] = monday + weeks * 7 * habits.DAY
                await kit.refresh_open_page()
            return go_on

        async def switch(e):
            self.week_view["amounts"] = bool(e.control.value)
            await kit.refresh_open_page()

        async def share(e):
            facts = self._week_facts(w, row, amounts)
            plain = [(f"{APP_NAME}", "brand"), ("My week, " + habits.week_name(monday), "sub"), ("", "gap"), (w["head"], "big"), (w["sub"], "text"), ("", "gap")]
            if amounts:
                plain += [("Money out", kit.fmt_money(w["this"]["spent"], 0), "bad"), ("The week before", kit.fmt_money(w["before"]["spent"], 0), "text"), ("", "gap")]
            plain += [(t, v, "soft") for _i, t, v in facts] + [("", "gap"), (f"Made with the {APP_NAME} app", "soft")]
            kit.open_share_card("Share my week", self._week_card(w, row, amounts), f"My_week_{monday.isoformat()}", share_text=f"My week in one picture. Made with {APP_NAME}.", plain_lines=plain)
        newest = monday >= habits.monday_of(today)
        head = kit.panel([ft.Row([
            ft.IconButton(ft.Icons.CHEVRON_LEFT_ROUNDED, icon_color="white", on_click=step(-1), tooltip="Week before"),
            ft.Text(habits.week_name(monday), size=15, color="white", weight=ft.FontWeight.W_800, expand=True, text_align=ft.TextAlign.CENTER, max_lines=2),
            ft.IconButton(ft.Icons.CHEVRON_RIGHT_ROUNDED, icon_color="white" if not newest else ft.Colors.with_opacity(0.25, ft.Colors.WHITE), on_click=None if newest else step(1), tooltip="Week after")])], spacing=0)
        body = [head]
        if today.isoformat() not in days and newest:  # the notification on Sunday leads here
            body.append(kit.panel([kit.nav_row(ft.Icons.EDIT_ROUNDED, GOLD, "First: what did you spend today?", "Then this week is complete", kit.open_add)], spacing=0))
        if not w["this"]["count"] and not any(w["written"]):
            self.week_body.controls = body + [kit.panel([ft.Text("Nothing was written down in this week.", color="white", size=14)])]
            return
        most = max(w["this"]["spent"], w["before"]["spent"], 1.0)
        compare = [ft.Column([ft.Row([ft.Text(t, size=13, color="white", expand=True), ft.Text(kit.naira(v), size=14, color=c, weight=ft.FontWeight.BOLD)]), bar(v / most, c)], spacing=4, tight=True)
                   for t, v, c in (("This week" if newest else "That week", w["this"]["spent"], GOLD), ("The week before", w["before"]["spent"], VIOLET))]
        self.week_body.controls = body + [
            ft.Row([ft.Container(self._week_card(w, row, amounts), border_radius=20, clip_behavior=ft.ClipBehavior.ANTI_ALIAS)], alignment=ft.MainAxisAlignment.CENTER),
            kit.panel([ft.Row([ft.Column([ft.Text("Show amounts on the picture", size=14, color="white", weight=ft.FontWeight.BOLD), ft.Text("On: everybody can read them" if amounts else "Off: safe to post", size=12, color=SOFT)], spacing=0, tight=True, expand=True),
                               ft.Switch(value=amounts, on_change=switch, active_color="#43A047")]),
                       kit.wide_button("Share the picture", ft.Icons.IOS_SHARE_ROUNDED, "#2E8B57", share)], spacing=10),
            kit.panel([ft.Text("What went out", size=15, color="white", weight=ft.FontWeight.BOLD)] + compare, spacing=10)]

    # ==================================================================
    # SAVINGS CHALLENGES
    # ==================================================================
    async def challenge_changed(self, items):
        """After a tick: is one over now? Then there is a party."""
        kit, today = self.kit, datetime.date.today()
        states, over = await self.states(items, today), None
        for c in items:
            s = states[c["id"]]
            if s["over"] and not c["ended"]:
                c["ended"], c["won"] = today.isoformat(), s["won"]
                over = over or (c, s)
        await self.save_challenges(items)
        await kit.refresh_open_page()
        if over and over[1]["won"]:
            await asyncio.sleep(0.4)
            await self.look(over)
        elif over:
            kit.snack(over[1]["now"] + ".", seconds=5)

    async def close_finished(self):
        """A challenge can also end because the days are over."""
        items = await self.challenges()
        if any(not c["ended"] for c in items):
            states = await self.states(items, datetime.date.today())
            if any(states[c["id"]]["over"] and not c["ended"] for c in items):
                await self.challenge_changed(items)
                return True
        return False

    def _challenge_card(self, c, s, items, home=False, hidden=False):
        """One challenge that is running. home: the short card."""
        kit, today = self.kit, datetime.date.today()
        world = {"drops": "drops", "weeks": "weeks", "days": "days", "weekend": "weekend"}[c["kind"]]
        mask = kit.mask if hidden else (lambda t: t)

        async def tick(e):
            if c["kind"] == "weekend":
                start = habits._date(c["start"])
                for k, word in enumerate(s["cells"]):
                    d = start + k * habits.DAY
                    if word in ("ask", "open") and d <= today:
                        await self.mark_quiet(d.isoformat())
                        break
            else:
                habits.tick(c, today)
            await self.challenge_changed(items)

        async def to_page(e):
            await kit.open_page("Challenges")
        numbers = f"{s['done']} of {s['of']}" + {"weeks": " amounts", "weekend": " days"}.get(c["kind"], " days" if c["kind"] == "drops" else " good days")
        head = ft.Row([world_pic(world, 46), ft.Column([ft.Text(c["name"], size=15, color="white", weight=ft.FontWeight.W_800, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS), ft.Text(mask(s["now"]), size=12, color=GOLD if s["tap"] else SOFT)], spacing=0, tight=True, expand=True)]
                      + ([] if home else [ft.IconButton(ft.Icons.DELETE_OUTLINE_ROUNDED, icon_color=SOFT, icon_size=20, tooltip="Stop this challenge", on_click=lambda e: self.ask_stop(c, items))]), spacing=10)
        kids = [head, bar(s["done"] / max(1, s["of"]), GOLD),
                ft.Row([ft.Text(numbers, size=12, color="white", weight=ft.FontWeight.BOLD, expand=True)] + ([ft.Text(mask(f"{kit.naira(s['saved'])} of {kit.naira(s['target'])}"), size=12, color=GREEN, weight=ft.FontWeight.BOLD)] if s["target"] else []))]
        if not home and c["kind"] != "weeks":
            kids.append(self._cells(c, s))
        if s["tap"] and c["kind"] == "drops":
            kids.append(self._pill(mask(f"I put {kit.naira(c['amount'])} aside"), ft.Icons.CHECK_ROUNDED, tick, True))
        elif s["tap"] and c["kind"] == "weekend":
            kids.append(self._pill("Yes, nothing spent", ft.Icons.CHECK_ROUNDED, tick, True))
        elif c["kind"] == "weeks" and not home:
            kids.append(self._amount_grid(c, items))
        elif c["kind"] == "weeks" and s["tap"]:
            kids.append(self._pill("Cross off an amount", ft.Icons.GRID_VIEW_ROUNDED, to_page, True))
        # (a pill fills its row, so it needs one)
        kids = [ft.Row([k]) if isinstance(k, ft.Container) and k.expand is True else k for k in kids]
        return kit.panel(kids, spacing=10, **({"on_click": to_page, "ink": True} if home else {}))

    def _cells(self, c, s):
        """One dot for each day. A day that nobody wrote down can be filled in with a tap."""
        def fill_in(k):
            async def go_on(e):
                await self.ask_about(habits._date(c["start"]) + k * habits.DAY)
            return go_on
        size = 34 if s["of"] <= 7 else 22 if s["of"] <= 35 else 15
        look = {"good": (GOLD, None), "bad": (ft.Colors.with_opacity(0.85, "#E5533D"), None), "ask": (None, "#FFB74D"), "open": (None, GOLD if c["kind"] != "drops" else ft.Colors.with_opacity(0.30, ft.Colors.WHITE)), "later": (None, ft.Colors.with_opacity(0.25, ft.Colors.WHITE))}
        dots = []
        for k, word in enumerate(s["cells"]):
            fill, edge = look[word]
            inside = ft.Icon(ft.Icons.CHECK_ROUNDED if word == "good" else ft.Icons.CLOSE_ROUNDED, size=size * 0.62, color=INK if word == "good" else "white") if word in ("good", "bad") else ft.Text("?", size=size * 0.5, color="#FFB74D", weight=ft.FontWeight.BOLD) if word == "ask" else None
            dots.append(ft.Container(inside, width=size, height=size, border_radius=size / 2, bgcolor=fill, border=ft.Border.all(1.4, edge) if edge else None, alignment=CENTRE,
                                     **({"on_click": fill_in(k), "ink": True} if word == "ask" and c["kind"] == "days" else {})))
        return ft.Row(dots, wrap=True, spacing=5, run_spacing=5)

    def _amount_grid(self, c, items):
        """52 weeks: all the amounts, to be crossed off in any order."""
        def cross(k):
            async def go_on(e):
                habits.tick(c, datetime.date.today(), k)
                await self.challenge_changed(items)
            return go_on
        cells = []
        for k in range(int(c["length"])):
            on = k in c["ticks"]
            cells.append(ft.Container(ft.Text(countries.short(habits.week_amount(c, k)), size=11, color=INK if on else "white", weight=ft.FontWeight.BOLD, max_lines=1, style=ft.TextStyle(decoration=ft.TextDecoration.LINE_THROUGH) if on else None),
                                      width=62, height=32, border_radius=10, alignment=CENTRE, bgcolor=GOLD if on else ft.Colors.with_opacity(0.10, ft.Colors.WHITE), on_click=cross(k), ink=True))
        return ft.Row(cells, wrap=True, spacing=6, run_spacing=6, alignment=ft.MainAxisAlignment.CENTER)

    async def home_challenges(self, today, hidden):
        """The cards on Home."""
        items = await self.challenges()
        states = await self.states(items, today) if any(not c["ended"] for c in items) else {}
        return [self._challenge_card(c, states[c["id"]], items, True, hidden) for c in items if not c["ended"]]

    def ask_stop(self, c, items):
        kit = self.kit

        async def stop(e):
            kit.page.pop_dialog()
            await self.save_challenges([x for x in items if x["id"] != c["id"]])
            await kit.refresh_open_page()
        kit.show_dialog(ft.AlertDialog(
            scrollable=True, modal=True, bgcolor="#FFFFFF", title=ft.Text("Stop this challenge?", color=PURPLE, weight=ft.FontWeight.BOLD),
            content=ft.Text(f"\"{c['name']}\" and what you ticked in it goes away. Your entries in Money stay.", color=DARK, size=14),
            actions=[ft.TextButton("Keep it", on_click=lambda e: kit.page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE)), ft.TextButton("Stop it", on_click=stop, style=ft.ButtonStyle(color="#C62828"))], actions_alignment=ft.MainAxisAlignment.END))

    async def refresh_challenges(self):
        kit, today = self.kit, datetime.date.today()
        items = await self.challenges()
        states = await self.states(items, today)
        running = [c for c in items if not c["ended"]]
        body = [self._challenge_card(c, states[c["id"]], items) for c in running]

        def starter(kind):
            title, words = habits.KINDS[kind]

            async def begin(e):
                await self.open_start(kind, items)
            return ft.Container(ft.Row([world_pic(kind, 58), ft.Column([ft.Text(title, size=15, color="white", weight=ft.FontWeight.W_800), ft.Text(words, size=12, color=SOFT)], spacing=1, tight=True, expand=True), ft.Icon(ft.Icons.ADD_CIRCLE_ROUNDED, color=GOLD, size=26)], spacing=12),
                                on_click=begin, ink=True, border_radius=14, padding=ft.Padding(left=4, right=4, top=6, bottom=6))
        if len(running) < len(habits.KINDS):
            body.append(kit.panel([ft.Text("Start a challenge" if not running else "Start another one", size=16, color="white", weight=ft.FontWeight.W_800),
                               ft.Text("Win it, and its world becomes yours.", size=12, color=SOFT)] + [starter(k) for k in habits.KINDS if k not in [c["kind"] for c in running]], spacing=6))
        ended = [c for c in items if c["ended"]][::-1]
        if ended:
            def line(c):
                async def away(e):
                    await self.save_challenges([x for x in items if x["id"] != c["id"]])
                    await kit.refresh_open_page()
                d = habits._date(c["ended"])
                return ft.Row([ft.Icon(ft.Icons.EMOJI_EVENTS_ROUNDED if c["won"] else ft.Icons.REPLAY_ROUNDED, color=GOLD if c["won"] else SOFT, size=22),
                               ft.Column([ft.Text(c["name"], size=14, color="white", weight=ft.FontWeight.BOLD), ft.Text((states[c["id"]]["now"]) + (f", {short_day(d)}" if d else ""), size=12, color=SOFT)], spacing=0, tight=True, expand=True),
                               ft.IconButton(ft.Icons.CLOSE_ROUNDED, icon_color=SOFT, icon_size=16, on_click=away, tooltip="Take it off the list")], spacing=10)
            body.append(kit.panel([ft.Text("Finished", size=15, color="white", weight=ft.FontWeight.BOLD)] + [line(c) for c in ended[:12]], spacing=6))
        self.challenge_body.controls = body

    async def open_start(self, kind, items):
        """How much, and for how long."""
        kit, today = self.kit, datetime.date.today()
        if sum(1 for c in items if not c["ended"]) >= habits.MAX_CHALLENGES:
            kit.snack(f"You have {habits.MAX_CHALLENGES} challenges running. Finish one first.", seconds=4)
            return
        if any(c["kind"] == kind and not c["ended"] for c in items):
            kit.snack("This challenge is running already.", seconds=3)
            return
        title, words = habits.KINDS[kind]
        length = {"n": 30}
        last = datetime.date(today.year, today.month, calendar.monthrange(today.year, today.month)[1])
        amount = kit.dlg_field(value=str(countries.example({"drops": 500, "weeks": 100, "days": 5000}.get(kind, 0))) if kind != "weekend" else "", keyboard_type=ft.KeyboardType.NUMBER, max_length=12)
        if kind == "days":
            safe = await kit.safe_a_day()
            if safe:
                amount.value = f"{safe:.0f}"
        told, wrong = ft.Text("", size=13, color=DARK), ft.Text("", size=12, color="red")
        chips = ft.Row([], spacing=8, wrap=True)

        def how_much():
            try:
                return max(0.0, kit.to_number(amount.value, required=True))
            except (ValueError, TypeError):
                return 0.0

        def tell():
            much, n = how_much(), length["n"]
            if kind == "drops":
                told.value = f"After {n} days you have {kit.naira(much * n)}." if much else ""
            elif kind == "weeks":
                told.value = f"From {kit.naira(much)} up to {kit.naira(much * 52)}. Together {kit.naira(much * 1378)}." if much else ""
            elif kind == "days":
                told.value = f"Until {short_day(today + (n - 1) * habits.DAY)}. A day is good when you wrote it down and stayed under {kit.naira(much)}. You win with {math.ceil(n * habits.GOOD_ENOUGH)} of {n} good days." if much else ""
            else:
                start = habits._date(habits.new_challenge(kind, today)["start"])
                told.value = f"Saturday {short_day(start)} and Sunday {short_day(start + habits.DAY)}. On both days you tell the app that you spent nothing."

        def choose(n):
            def go_on(e):
                length["n"] = n
                paint()
                kit.redraw()
            return go_on

        def paint():
            options = {"drops": ((7, "7 days"), (30, "30 days"), (100, "100 days")), "days": (((last - today).days + 1, f"Until {short_day(last)}"), (30, "30 days"))}.get(kind, ())
            chips.controls = [ft.Container(ft.Text(t, size=13, color="white" if n == length["n"] else PURPLE, weight=ft.FontWeight.BOLD), bgcolor="#2E8B57" if n == length["n"] else "#F3E9FF", border_radius=16, padding=ft.Padding(left=14, right=14, top=7, bottom=7), on_click=choose(n), ink=True)
                              for n, t in dict(options).items() if n >= 7]
            tell()

        def typed(e):
            wrong.value = ""
            tell()
            kit.redraw()
        amount.on_change = typed

        async def begin(e):
            much = how_much()
            if kind != "weekend" and much <= 0:
                wrong.value = "Enter an amount."
                kit.redraw()
                return
            kit.page.pop_dialog()
            items.append(habits.new_challenge(kind, today, much, length["n"]))
            await self.save_challenges(items)
            kit.snack("The challenge has begun. Good luck!", color="#2E8B57")
            await kit.refresh_open_page()
        paint()
        ask = {"drops": "How much a day?", "weeks": "The smallest amount", "days": "At most a day"}.get(kind)
        kit.show_dialog(ft.AlertDialog(
            scrollable=True, modal=True, bgcolor="#FFFFFF", title=ft.Text(title, color=PURPLE, weight=ft.FontWeight.BOLD),
            content=ft.Container(ft.Column([ft.Text(words, color=DARK, size=13), *([kit.field_with_caption(f"{ask} ({countries.money().sign})", amount, on_white=True)] if ask else []), *([chips] if chips.controls else []), told, wrong], spacing=12, tight=True), width=300),
            actions=[ft.TextButton("Cancel", on_click=lambda e: kit.page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE)), ft.ElevatedButton("Start", on_click=begin, style=ft.ButtonStyle(bgcolor="#2E8B57", color="white"))],
            actions_alignment=ft.MainAxisAlignment.END))

    # ==================================================================
    # MY GALAXY
    # ==================================================================
    async def progress(self):
        kit, today = self.kit, datetime.date.today()
        facts = await kit.facts()
        return habits.progress(today, quiet=await self.quiet(), row=await self.row(today), challenges=await self.challenges(), **facts)

    async def look(self, party=None):
        """Is there a new world? party: a challenge that was won just now."""
        kit = self.kit
        if self.looking:
            return
        self.looking = True
        try:
            if not kit.free():
                return
            found = await self.found()
            before, new = len(found), habits.discovered(found, await self.progress(), datetime.date.today())
            if not new and not party:
                if self.may_ask:
                    self.may_ask = False
                    await self.offer_evening()
                return
            if new:
                await kit.prefs.set("worlds_found", json.dumps(found))
                await self.found()
                kit.new_sky()
            if not before and len(new) > 1:  # records from before there were worlds: all at once, not one party after the other
                self.tell_found(new)
            else:
                await self.celebrate(new, len(found), party)
            await kit.refresh_if_open("Home", "My Galaxy", "Challenges")
        except Exception as ex:
            kit.problem("Worlds", ex)
        finally:
            self.looking = False

    async def already(self):
        """The first time after the update: what you did so far counts, without a show. All worlds that are yours."""
        found = await self.found()
        if habits.discovered(found, await self.progress(), datetime.date.today()):
            await self.kit.prefs.set("worlds_found", json.dumps(found))
            await self.found()
            self.kit.new_sky()
        return [k for k in habits.WORLDS if k in found]

    @staticmethod
    def worlds_strip(keys):
        """A piece of night sky with these worlds in it."""
        shown = keys[:6]
        return ft.Container(ft.Column([
            ft.Row([ft.Column([world_pic(k, 64), ft.Text(habits.WORLDS[k][0], size=11, color="white", weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER, width=80, max_lines=2)], spacing=2, tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER) for k in shown],
                   wrap=True, spacing=6, run_spacing=10, alignment=ft.MainAxisAlignment.CENTER),
            *([ft.Text(f"and {len(keys) - len(shown)} more", size=12, color=SOFT)] if len(keys) > len(shown) else [])], spacing=8, tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER), bgcolor="#0B0616", border_radius=16, padding=10)

    def tell_found(self, new):
        """The same, when the window "New name, new worlds" was not there (the app was opened by a file)."""
        kit = self.kit

        async def go_on(e, page=""):
            kit.page.pop_dialog()
            if page:
                await kit.open_page(page)
            else:
                await asyncio.sleep(0.4)
                await self.offer_evening()

        async def look(e):
            await go_on(e, "My Galaxy")
        kit.show_dialog(ft.AlertDialog(
            scrollable=True, modal=True, bgcolor="#FFFFFF", title=ft.Text(f"You own {len(new)} worlds already", color=PURPLE, weight=ft.FontWeight.BOLD),
            content=ft.Container(ft.Column([
                ft.Text("New: every success adds a world to your own galaxy. For what you did so far you get these.", color=DARK, size=13),
                self.worlds_strip([k for k in habits.WORLDS if k in new])], spacing=12, tight=True), width=300),
            actions=[ft.TextButton("Later", on_click=go_on, style=ft.ButtonStyle(color=PURPLE)), ft.ElevatedButton("My galaxy", on_click=look, style=ft.ButtonStyle(bgcolor="#2E8B57", color="white"))], actions_alignment=ft.MainAxisAlignment.END))

    async def celebrate(self, new, count, party=None):
        """The show, one world after the other."""
        kit = self.kit
        shows = [(k, habits.WORLDS[k][0], habits.WORLDS[k][1]) for k in new]
        if party and party[0]["kind"] not in new:  # won before: the world is known, the party is not smaller
            shows.insert(0, (party[0]["kind"], "Challenge won", party[1]["now"]))
        for at, (key, name, what) in enumerate(shows[:3]):
            if not kit.free():
                return
            if self.show is None:
                module = await asyncio.to_thread(__import__, "world_show")
                self.show = module.WorldShow(kit.stage(), kit.box())
            kit.on_stage(self.show)
            known = key not in new
            answer = await self.show.discovered(key, name, party[1]["now"] if party and party[0]["kind"] == key else what, "" if known else f"World {count - len(new) + 1 + new.index(key)} of {len(habits.WORLDS)}",
                                                "Well done" if known else "You discovered a new world", big=bool(party) or key in ("run100", "run365", "weeks", "goal3", "kept3"), more=at + 1 < min(3, len(shows)), crowned=bool(party) and party[0]["kind"] == key)
            await kit.off_stage()
            if answer == "galaxy":
                await kit.open_page("My Galaxy")
                return
            if answer == "share":
                self.share_world(key, datetime.date.today().isoformat())
                return
            if answer != "next":
                break
        await asyncio.sleep(0.5)
        await self.offer_evening()

    def scene(self, wide, found, alive):
        """The galaxy with the worlds on their way around "First Light"."""
        size = min(wide, 400.0)
        mid = size / 2

        def turning(content, side, seconds, back=False, **more):
            """One turn after the other, for an hour; the phone does it by itself."""
            box = ft.Container(content, width=side, height=side, rotate=0, animate_rotation=ft.Animation(int(seconds * 12000), CURVE.LINEAR), **more)
            box.data = -2 * math.pi * 12 if back else 2 * math.pi * 12
            self._turn.append(box)
            return box

        def world(key, x, y, side, seconds):
            known = key in found
            pic = world_pic(key, side) if known else ft.Container(ft.Text("?", size=11, color=SOFT, weight=ft.FontWeight.BOLD), width=22, height=22, border_radius=11, alignment=CENTRE, border=ft.Border.all(1.2, ft.Colors.with_opacity(0.55, SOFT)), bgcolor=ft.Colors.with_opacity(0.45, "#0A0616"))
            spot = ft.Container(pic, alignment=CENTRE, on_click=self.opener(key, found))
            box = turning(spot, side, seconds, True) if alive else ft.Container(spot, width=side, height=side)
            box.left, box.top = x - side / 2, y - side / 2
            return box
        self._turn = []
        rings = []
        for radius, side, seconds, keys in ((0.170, 0.135, 150, ORBITS[0]), (0.300, 0.140, 230, ORBITS[1]), (0.433, 0.145, 340, ORBITS[2])):
            r, start = radius * size, radius * 9
            line = ft.Container(left=mid - r, top=mid - r, width=2 * r, height=2 * r, border_radius=r, border=ft.Border.all(1, ft.Colors.with_opacity(0.30, GOLD)), ignore_interactions=True)
            spots = [world(k, mid + r * math.cos(start + n * 2 * math.pi / len(keys)), mid + r * math.sin(start + n * 2 * math.pi / len(keys)), side * size, seconds) for n, k in enumerate(keys)]
            stack = ft.Stack([line] + spots, width=size, height=size)
            rings.append(turning(stack, size, seconds) if alive else stack)
        middle = 0.20 * size
        # (every ring takes only the taps on its worlds: what lies between them goes to the ring below)
        return ft.Container(ft.Stack([ft.Container(ft.Image(src="draw_galaxy.webp", width=size * 1.02, height=size * 1.02, opacity=0.85), left=-size * 0.01, top=-size * 0.01, ignore_interactions=True)] + rings[::-1] +
                                     [ft.Container(world_pic("first", middle, "first" in found), left=mid - middle / 2, top=mid - middle / 2, on_click=self.opener("first", found))], width=size, height=size),
                            alignment=CENTRE, height=size + 16, border_radius=20, clip_behavior=ft.ClipBehavior.ANTI_ALIAS, image=ft.DecorationImage(src="draw_sky.jpg", fit=ft.BoxFit.COVER), bgcolor="#05030D")

    def opener(self, key, found):
        async def go_on(e):
            await self.open_world(key, found.get(key))
        return go_on

    async def open_world(self, key, since):
        """The card of one world: yours, or how to get there."""
        kit = self.kit
        name, what, how = habits.WORLDS[key]
        kids = [ft.Container(world_pic(key, 190, bool(since)), alignment=CENTRE, bgcolor="#0B0616", border_radius=18, padding=8)]
        actions = [ft.TextButton("Close", on_click=lambda e: kit.page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE))]
        if since:
            d = habits._date(since)
            kids += [ft.Text(what, color=DARK, size=15, weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER), ft.Text(f"Yours since {d.day} {calendar.month_name[d.month]} {d.year}" if d else "Yours", color="#666666", size=12, text_align=ft.TextAlign.CENTER)]

            def share(e):
                kit.page.pop_dialog()
                self.share_world(key, since)
            actions.append(ft.ElevatedButton("Share", icon=ft.Icons.IOS_SHARE_ROUNDED, on_click=share, style=ft.ButtonStyle(bgcolor="#2E8B57", color="white")))
        else:
            so_far, needed = (await self.progress()).get(key, (0, 1))
            kids += [ft.Text(how, color=DARK, size=15, weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER)]
            if needed > 1:
                full = round(so_far / needed * 1000)
                kids += [ft.Container(ft.Row([ft.Container(expand=n, height=9, border_radius=5, bgcolor=c) for n, c in ((full, "#EF6C00"), (1000 - full, None)) if n], spacing=0), height=9, border_radius=5, bgcolor="#DDDDDD"),
                         ft.Text(f"{so_far:,} of {needed:,}", color="#666666", size=13, text_align=ft.TextAlign.CENTER)]
        kit.show_dialog(ft.AlertDialog(scrollable=True, modal=True, bgcolor="#FFFFFF", title=ft.Text(name if since else "Still to be discovered", color=PURPLE, weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER),
                                       content=ft.Container(ft.Column(kids, spacing=10, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH), width=280), actions=actions, actions_alignment=ft.MainAxisAlignment.END))

    def share_world(self, key, since):
        kit, big = self.kit, self.kit.letters()
        name, what, _how = habits.WORLDS[key]
        middle = dict(text_align=ft.TextAlign.CENTER, color="white")
        card = kit.share_card_shell([
            kit.brand_header("My galaxy"),
            ft.Row([ft.Stack([ft.Container(ft.Image(src="draw_rays.webp", width=264, height=264, opacity=0.65), left=0, top=0), ft.Container(world_pic(key, 200), left=32, top=32)], width=264, height=264)], alignment=ft.MainAxisAlignment.CENTER),
            ft.Text("I discovered", size=14 / big, **middle), ft.Text(name, size=28 / big, weight=ft.FontWeight.W_900, color=GOLD, text_align=ft.TextAlign.CENTER), ft.Text(what, size=15 / big, weight=ft.FontWeight.BOLD, **middle),
            ft.Text(f"From the {APP_NAME} app", size=10, color=SOFT, text_align=ft.TextAlign.CENTER)])
        plain = [(f"{APP_NAME}", "brand"), ("My galaxy", "sub"), ("", "gap"), ("I discovered", "text"), (name, "big"), (what, "text"), ("", "gap"), (f"From the {APP_NAME} app", "soft")]
        kit.open_share_card(name, card, f"My_galaxy_{key}", share_text=f"I discovered {name}: {what[:1].lower() + what[1:]}. From the {APP_NAME} app.", plain_lines=plain)

    def share_galaxy(self, found, row):
        kit = self.kit
        body = self.scene(264, found, False)
        body.height = 276
        first = [(f"{APP_NAME}", "brand"), ("My galaxy", "sub"), ("", "gap"), (f"{len(found)} worlds discovered", "title")]
        words = f"{row['now']} days in a row" if row["now"] >= 2 else ""
        card = kit.share_card_shell([kit.brand_header("My galaxy"), body, ft.Text(f"{len(found)} of {len(habits.WORLDS)} worlds discovered", size=19 / kit.letters(), color=GOLD, weight=ft.FontWeight.W_900, text_align=ft.TextAlign.CENTER),
                                     *([ft.Text(words, size=14, color="white", weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER)] if words else []), ft.Text(f"Made with the {APP_NAME} app", size=10, color=SOFT, text_align=ft.TextAlign.CENTER)])
        kit.open_share_card("Share my galaxy", card, "My_galaxy", share_text=f"My galaxy: {len(found)} worlds discovered. Made with {APP_NAME}.",
                            plain_lines=first + ([(words, "text")] if words else []) + [(habits.WORLDS[k][0], "text") for k in found] + [("", "gap"), (f"Made with the {APP_NAME} app", "soft")])

    async def refresh_galaxy(self):
        kit, found, so_far = self.kit, await self.found(), await self.progress()
        row = await self.row()
        wide = min(float(kit.page.width or 400), 560.0) - 2 * kit.side()

        def line(key, known):
            name, what, how = habits.WORLDS[key]
            a, b = so_far.get(key, (0, 1))
            d = habits._date(found.get(key))
            words = [ft.Text(name if known else how, size=14, color="white", weight=ft.FontWeight.BOLD if known else ft.FontWeight.W_600)]
            if known:
                words.append(ft.Text(what, size=12, color=SOFT))
            elif b > 1:
                words.append(bar(a / b, GOLD, 6))
            tail = ft.Text(short_day(d) if known and d else "" if known or b == 1 else f"{a:,} / {b:,}", size=12, color=GOLD if known else SOFT, weight=ft.FontWeight.BOLD)
            return ft.Container(ft.Row([world_pic(key, 50, known), ft.Column(words, spacing=4 if not known else 0, tight=True, expand=True), tail], spacing=12), on_click=self.opener(key, found), ink=True, border_radius=12, padding=ft.Padding(left=0, right=4, top=3, bottom=3))
        scene = self.scene(wide, found, kit.motion())
        left = habits.still_to_find(found, so_far)

        async def share(e):
            self.share_galaxy(found, row)
        body = [scene,
                kit.panel([ft.Row([ft.Column([ft.Text(f"{len(found)} of {len(habits.WORLDS)} worlds", size=20, color="white", weight=ft.FontWeight.W_900), ft.Text("Every success adds one. Tap a world to see what it stands for.", size=12, color=SOFT)], spacing=0, tight=True, expand=True),
                                   ft.IconButton(ft.Icons.IOS_SHARE_ROUNDED, icon_color=GOLD, on_click=share, tooltip="Share my galaxy")], spacing=8), bar(len(found) / len(habits.WORLDS), GOLD)], spacing=10)]
        body.append(kit.panel([kit.nav_row(ft.Icons.ROCKET_LAUNCH_ROUNDED, "#FF8A65", "Bill Storm", await kit.play_words(), kit.play)]))
        if found and kit.night():
            body.append(kit.wide_button("See and move them in the sky", ft.Icons.FULLSCREEN_ROUNDED, "#5E35B1", kit.clear_screen))
            if self.places["at"]:
                body.append(ft.Row([ft.TextButton("Put them back in their own places", on_click=self.sky_as_before, style=ft.ButtonStyle(color=GOLD))], alignment=ft.MainAxisAlignment.CENTER))
        if left:
            body.append(kit.panel([ft.Text("Next to discover", size=15, color="white", weight=ft.FontWeight.BOLD)] + [line(k, False) for k, _a, _b in left[:3]], spacing=6))
        if found:
            body.append(kit.panel([ft.Text("Discovered", size=15, color="white", weight=ft.FontWeight.BOLD)] + [line(k, True) for k in sorted(found, key=lambda k: found[k], reverse=True)], spacing=6))
        if len(left) > 3:
            body.append(kit.panel([ft.Text("Still out there", size=15, color="white", weight=ft.FontWeight.BOLD)] + [line(k, False) for k, _a, _b in left[3:]], spacing=6))
        self.galaxy_body.controls = body
        turn = self._turn
        if turn:
            asyncio.create_task(self._start_turning(turn))

    async def _start_turning(self, turn):
        """The rings have to be on the screen before they can turn."""
        await asyncio.sleep(0.5)
        if turn is self._turn:
            for box in turn:
                box.rotate = box.data
            self.kit.refresh(self.galaxy_body)

    # ---- behind the pages, at night
    def sky_layer(self, wide, high, near=False, moving=True):
        """The worlds you discovered, far away in the night sky. None when there are none. near: the screen is clear, there
        is nothing but the sky (clear_screen in main.py)."""
        self.sky = None
        keys = [key for key in SPOTS if key in self.known]
        if not keys:
            return None
        k, big = max(0.8, min(1.5, min(wide, high) / 400)), self.kit.letters()
        slow, letters = ft.Animation(1500, CURVE.EASE_IN_OUT_CUBIC) if moving else None, 12 / max(1.0, big / 1.2)
        worlds, far = {}, {}
        for key in keys:
            x, y, pinched = self.places["at"].get(key) or (*SPOTS[key][:2], 1.0)
            size = SPOTS[key][2] * k
            far[key] = [x * wide, y * high, size, pinched]
            name = ft.Text(habits.WORLDS[key][0], size=letters, color="white", weight=ft.FontWeight.BOLD, max_lines=1, no_wrap=True)
            worlds[key] = (ft.Container(world_pic(key, size), width=size, height=size, animate_position=slow, animate_scale=slow),
                           ft.Container(ft.Row([ft.Container(name, bgcolor=ft.Colors.with_opacity(0.5, ft.Colors.BLACK), border_radius=9, padding=ft.Padding(left=7, right=7, top=1, bottom=1))], alignment=ft.MainAxisAlignment.CENTER),
                                        width=NAME_BOX, opacity=0, animate_opacity=ft.Animation(700) if moving else None))
        layer = ft.Container(ft.Stack([w[0] for w in worlds.values()] + [w[1] for w in worlds.values()], width=wide, height=high), left=0, top=0, width=wide, height=high, ignore_interactions=True)
        self.sky = {"worlds": worlds, "far": far, "near": None, "names": False, "held": None, "size": (wide, high), "layer": layer, "letters": letters * big, "slow": slow}
        self.sky_near(near)
        return layer

    def sky_near(self, near, names=False):
        """Far: small, at the edges, where they shine out between the cards. Near: larger, and all of them in full view."""
        sky = self.sky
        if not sky:
            return
        if near and sky["near"] is None:
            sky["near"] = near_spots(sky["far"], *sky["size"], self.places["at"], self.places["size"])
            self._name_them()
        sky["names"] = near and names
        for key, (box, name) in sky["worlds"].items():
            x, y, size, pinched = sky["far"][key]
            larger = min(pinched, 1.6)  # (a very large one would shine through the cards)
            if near:
                x, y, larger = sky["near"][key]
            box.animate_position, box.animate_scale = sky["slow"], sky["slow"]
            box.left, box.top, box.scale = x - size / 2, y - size / 2, larger
            name.opacity = 1 if near and names else 0

    def _name_them(self):
        sky, tall = self.sky, self.sky["letters"] * 1.25 + 2
        places = name_places({key: (x, y, sky["far"][key][2] * larger / 2) for key, (x, y, larger) in sky["near"].items()},
                             {key: len(habits.WORLDS[key][0]) * sky["letters"] * 0.56 + 14 for key in sky["near"]}, tall, *sky["size"])
        for key, (middle, top) in places.items():
            sky["worlds"][key][1].left, sky["worlds"][key][1].top = middle - NAME_BOX / 2, top

    # ---- arranging them, while the screen is clear: one finger moves a world, two fingers make it larger or smaller
    def sky_take(self, x, y, fingers=1):
        """Fingers begin to move here. Which world do they take along?"""
        sky = self.sky
        if not sky or not sky["near"]:
            return
        nearest, key = min((math.hypot(at[0] - x, at[1] - y) - sky["far"][k][2] * at[2] / 2, k) for k, at in sky["near"].items())
        if nearest > (30 if fingers < 2 else 90):
            sky["held"] = None
            return
        sky["held"] = {"key": key, "from": (x, y), "was": tuple(sky["near"][key]), "to": None, "busy": False}

    def sky_move(self, x, y, pinch=1.0):
        held = self.sky and self.sky["held"]
        if held:
            held["to"] = (x, y, pinch)
            if not held["busy"]:
                held["busy"] = True
                asyncio.create_task(self._follow(held))

    async def _follow(self, held):
        """The world goes where the finger is, thirty times a second at most: a phone reports every small step."""
        sky, key = self.sky, held["key"]
        (box, name), (wide, high), size = sky["worlds"][key], sky["size"], sky["far"][key][2]
        try:
            while held["to"] is not None:
                (x, y, pinch), held["to"] = held["to"], None
                x0, y0, larger = held["was"]
                x, y = max(10.0, min(wide - 10, x0 + x - held["from"][0])), max(24.0, min(high - 24, y0 + y - held["from"][1]))
                larger = max(26 / size, min(min(wide, high) * 0.8 / size, larger * pinch))
                sky["near"][key] = (x, y, larger)
                if sky["slow"]:
                    box.animate_position, box.animate_scale = ft.Animation(60), ft.Animation(60)
                box.left, box.top, box.scale = x - size / 2, y - size / 2, larger
                name.left, name.top, name.opacity = x - NAME_BOX / 2, y + size * larger / 2 + 1, 1
                self.kit.refresh(box, name)
                await asyncio.sleep(0.033)
        finally:
            held["busy"] = False

    async def sky_drop(self):
        """The finger has gone: the worlds stay as they are now, behind the pages too."""
        sky, held = self.sky, self.sky and self.sky["held"]
        if not held:
            return
        while held["busy"]:
            await asyncio.sleep(0.03)
        if sky["held"] is held:  # (a second finger may have come: then it goes on)
            sky["held"] = None
        if tuple(sky["near"][held["key"]]) == held["was"] or self.sky is not sky:
            return
        (wide, high), usual = sky["size"], self.places["size"] or max(at[2] / sky["far"][k][3] for k, at in sky["near"].items() if k != held["key"] or len(sky["near"]) == 1)
        self.places = {"size": round(usual, 3), "at": {**self.places["at"], **{k: [round(at[0] / wide, 4), round(at[1] / high, 4), round(at[2] / usual, 3)] for k, at in sky["near"].items()}}}
        for k, (x, y, pinched) in self.places["at"].items():
            if k in sky["far"]:
                sky["far"][k] = [x * wide, y * high, sky["far"][k][2], pinched]
        await self.kit.prefs.set("sky_places", json.dumps(self.places))
        if sky["held"] is None:
            await asyncio.sleep(1.2)
            if self.sky is sky and sky["held"] is None:
                self._name_them()
                sky["worlds"][held["key"]][1].opacity = 1 if sky["names"] else 0
                self.kit.refresh(sky["layer"])

    async def sky_as_before(self, e=None):
        """All worlds back to their own places."""
        await self.kit.prefs.remove("sky_places")
        await self.found()
        self.kit.new_sky()
        self.kit.snack("Your worlds are back in their own places.", color="#2E8B57")
        await self.kit.refresh_open_page()


def sound_places(saved):
    """{"size": how large they are near by, "at": {world: [x, y, how much larger you made it]}}, x and y as parts of the screen."""
    try:
        size, at = float(saved.get("size") or 0), {}
        for key, place in (saved.get("at") or {}).items():
            x, y, pinched = (float(v) for v in place)
            if key in SPOTS and 0 <= x <= 1 and 0 <= y <= 1 and 0.05 <= pinched <= 40:
                at[key] = (x, y, pinched)
        return {"size": size, "at": at} if at and 0.3 <= size <= 2 else {"size": None, "at": {}}
    except Exception:
        return {"size": None, "at": {}}


NAME_BOX = 220


def in_view(wide, high):
    """(left, top, right, bottom) of the part of the sky in which the worlds stand when the screen is clear: at the top there
    is the phone's clock, at the bottom the hint."""
    return 8, 46, wide - 8, high - 128


def name_places(worlds, words, tall, wide, high):
    """Where the names stand: each under its world, or over it or a little to the side where that place is taken.
    worlds: {key: (x, y, half its size)}, words: {key: how wide the name is}. Returns {key: (its middle, its top)}."""
    left, top_edge, right, bottom = in_view(wide, high)
    balls = {key: (x - r * 0.8, y - r * 0.8, x + r * 0.8, y + r * 0.8) for key, (x, y, r) in worlds.items()}
    boxes = {}

    def common(a, b):
        w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
        return w * h if w > 0 and h > 0 else 0.0
    for _ in range(3):
        crowded = False
        for key in sorted(worlds, key=lambda k: -worlds[k][1]):  # from the bottom, where there is the least room
            (x, y, r), w = worlds[key], words[key]
            under, over, best = y + r + 1, y - r - tall - 1, None
            for n, (aside, top) in enumerate([(0, under), (0, over), (-0.3, under), (0.3, under), (-0.3, over), (0.3, over), (-0.55, under), (0.55, under), (-0.55, over), (0.55, over), (0, under + tall * 0.8), (0, y - tall / 2)]):
                if top < top_edge or top + tall > bottom:
                    continue
                middle = max(left + w / 2, min(right - w / 2, x + aside * w))
                box = (middle - w / 2, top, middle + w / 2, top + tall)
                covered = sum(common(box, b) for k, b in boxes.items() if k != key) * 3
                bad = covered + sum(common(box, b) for b in balls.values()) + n * 9
                if best is None or bad < best[0]:
                    best = (bad, box, covered)
            boxes[key] = best[1] if best else (x - w / 2, y - tall / 2, x + w / 2, y + tall / 2)
            crowded = crowded or bool(best and best[2])
        if not crowded:
            break
    return {key: ((box[0] + box[2]) / 2, box[1]) for key, box in boxes.items()}


def near_spots(worlds, wide, high, placed=(), size=None):
    """worlds: {key: (x, y, size, how much larger you made it)}. Returns {key: (x, y, how much larger)}: as large as there is
    room for all of them, nobody over the edge or behind somebody else. placed: these stay where you have put them (at this size)."""
    for larger in [n for n in (size, 1.6, 1.4, 1.2, 1.05, 0.9, 0.75, 0.6) if n and n <= (size or 9)]:
        at, room = _apart(worlds, wide, high, larger, placed, size or larger)
        if room:
            break
    return {key: (x, y, (size or larger) * worlds[key][3] if key in placed else larger) for key, (x, y, _r) in at.items()}


def _apart(worlds, wide, high, larger, placed, size):
    """({key: [x, y, half its size]}, is there room for all?). Who stands too close to another one steps aside."""
    at, (left, top, right, bottom) = {}, in_view(wide, high)

    def inside(key):
        if key not in placed:
            x, y, r = at[key]
            at[key] = [max(left + r, min(right - r, x)), max(top + r, min(bottom - 22 - r, y)), r]
    for key, (x, y, w, pinched) in worlds.items():
        at[key] = [x, y, w * (size * pinched if key in placed else larger) / 2]
        inside(key)
    keys, closest = list(at), 999
    for _ in range(70):
        closest = 999
        for i, a in enumerate(keys):
            for b in keys[i + 1:]:
                free = (a not in placed) + (b not in placed)
                if not free:
                    continue
                dx, dy = at[b][0] - at[a][0], at[b][1] - at[a][1]
                far, need = math.hypot(dx, dy), at[a][2] + at[b][2] + 20
                closest = min(closest, far - need)
                if far < need:
                    if far < 1:
                        dx, dy, far = 0.6, 0.8, 1.0
                    step = (need - far) / free + 0.5
                    for key, way in ((a, -step), (b, step)):
                        if key not in placed:
                            at[key][0], at[key][1] = at[key][0] + dx / far * way, at[key][1] + dy / far * way
                            inside(key)
        if closest >= 0:
            break
    return at, closest > -6
