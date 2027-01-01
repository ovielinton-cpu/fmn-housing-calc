"""The page "Weather", its line on Home, and choosing your town. The rules are in weather.py, the large picture in
weather_sky.py, the towns in places.py; main.py hands over what is needed of the app itself (kit).

Nobody is asked where he is: you choose the town yourself, and only its place on the map goes to MET Norway."""
import asyncio
import datetime
import json
import time

import flet as ft

import countries
import towns
import weather
import weather_sky

GOLD, INK, SOFT, SKY, WATER = "#FFD54F", "#2A0845", "#D9CFE6", "#80D8FF", "#7CC4FF"
PURPLE, DARK = "#4B0082", "#222222"  # on the white windows; at night main.py turns them light
CENTRE = ft.Alignment(0, 0)
MORNING = (7, 0)  # when the phone tells about rain and great heat


def picture(name, size):
    return ft.Image(src=f"weather_{name}.webp", width=size, height=size, gapless_playback=True)


def day_name(day, today, short=False):
    away = (day - today).days
    return "Today" if away == 0 else "Tomorrow" if away == 1 and not short else day.strftime("%a" if short else "%A")


class Weather:
    def __init__(self, kit):
        self.kit = kit
        self.body = ft.Column([], spacing=12, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        self.place = self.kept = None
        self.unit, self.on_home, self.tell = "C", True, {"rain": False, "heat": False}  # tell: what the phone says in the morning
        self.asking, self.failed_at, self.scene, self.ready = False, 0.0, None, False

    # ==================================================================
    # KEEPING AND ASKING
    # ==================================================================
    async def load(self):
        prefs = self.kit.prefs

        async def saved(key):
            try:
                return await prefs.get(key)
            except Exception:  # damaged: the weather can be asked for again, the town chosen again
                await prefs.remove(key)
                return None
        self.place = weather.town(await saved("weather_town"))
        self.kept = weather.sound(await saved("weather_now")) if self.place else None
        if self.kept and self.kept.get("of") != self._spot():
            self.kept = None  # the forecast of another town (a backup was put back)
        self.unit = weather.unit_of(await saved("weather_unit"), self.place["country"] if self.place else countries.country())
        self.on_home = (await saved("weather_on_home")) != "off"
        self.tell = {"rain": (await saved("weather_morning")) == "on", "heat": (await saved("weather_hot")) == "on"}
        self.ready = True

    def _spot(self):
        return f"{self.place['lat']},{self.place['lon']}"

    async def look_for_new(self, at_once=False):
        """New weather, when there can be any: never before the time MET Norway names, and only while the app is open.
        at_once: somebody asked for it."""
        kit, now = self.kit, time.time()
        if self.asking or not self.place or not kit.in_front():
            return
        if not weather.due(self.kept, now):
            if at_once:
                kit.snack(f"This is the newest forecast. The next one comes at {weather.clock_words(datetime.datetime.fromtimestamp(self.kept['next']), True)}.", color="#2E8B57")
            return
        if not at_once and now - self.failed_at < 900:
            return
        self.asking, place = True, self.place
        try:
            try:
                what, text, later, made = await asyncio.to_thread(weather.ask, place["lat"], place["lon"], kit.version, (self.kept or {}).get("mod") or "")
            except Exception:
                what, text, later, made = "", "", 0, ""
            new, now = None, time.time()
            if what == "new":
                new = weather.read(text, now, later, made)
                new = new and weather.joined(self.kept, new)
            elif what == "same" and self.kept:
                new = {**self.kept, "asked": int(now), "next": int(weather.next_time(now, later))}
            elif what == "wait" and self.kept:
                new = {**self.kept, "next": int(now + 6 * weather.HOUR)}
            if place != self.place:
                return  # another town was chosen meanwhile
            if new is None:
                self.failed_at = time.time()
                if at_once:
                    kit.snack("No new weather just now. Is there internet?", color="#C62828")
                return
            self.kept, self.failed_at = {**new, "of": self._spot()}, 0.0
            await kit.prefs.set("weather_now", json.dumps(self.kept, separators=(",", ":")))
            if at_once:
                kit.snack("This is the newest weather.", color="#2E8B57")
        finally:
            self.asking = False
        await kit.refresh_if_open("Weather", "Home")

    async def set_town(self, chosen):
        """chosen: what towns.to_keep() gives, or None."""
        prefs = self.kit.prefs
        self.place, self.kept, self.failed_at = chosen, None, 0.0
        await prefs.remove("weather_now")
        if chosen is None:
            await prefs.remove("weather_town")
        else:
            await prefs.set("weather_town", json.dumps(chosen, separators=(",", ":"), ensure_ascii=False))
        await self.load()
        asyncio.create_task(self.look_for_new())

    # ==================================================================
    # ON HOME
    # ==================================================================
    async def strip(self):
        """The weather in one line. Without a town: an invitation, until you put it away."""
        await self.load()
        kit, now = self.kit, time.time()
        if not self.on_home:
            return None
        if self.place is None:
            return await self._invitation()
        here = weather.right_now(self.kept, self.place, now)

        async def there(e):
            await kit.open_page("Weather")
        if here is None:
            return kit.card(ft.Row([picture("partly_day", 38), ft.Column([ft.Text(self.place["name"], size=14, color="white", weight=ft.FontWeight.BOLD), ft.Text("The weather comes as soon as there is internet", size=12, color=SOFT)], spacing=0, tight=True, expand=True),
                                    ft.Icon(ft.Icons.CHEVRON_RIGHT_ROUNDED, color=SOFT, size=20)], spacing=10), on_click=there, ink=True, border_radius=20, padding=ft.Padding(left=12, right=8, top=8, bottom=8))
        told = weather.news(self.kept, self.place, now, self.unit)
        today = weather.days(self.kept, self.place, now, 1)
        under = self.place["name"] + (f", {weather.degrees(today[0]['high'], self.unit)} / {weather.degrees(today[0]['low'], self.unit)}" if today and today[0]["high"] is not None else "")
        tight = self._tight()
        return kit.card(ft.Row([picture(here["picture"], 36 if tight else 46), ft.Text(weather.degrees(here["temp"], self.unit), size=20 if tight else 27, color="white", weight=ft.FontWeight.W_800),
                                ft.Column([ft.Text(told[0], size=14, color=WATER if told[2] == "wet" else "white", weight=ft.FontWeight.BOLD, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS), ft.Text(under, size=12, color=SOFT, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)], spacing=0, tight=True, expand=True),
                                *([] if tight else [ft.Icon(ft.Icons.CHEVRON_RIGHT_ROUNDED, color=SOFT, size=20)])], spacing=8 if tight else 10), on_click=there, ink=True, border_radius=20, padding=ft.Padding(left=10 if tight else 12, right=8, top=7, bottom=7), tooltip=f"Weather: {here['words']}")

    def _tight(self):
        """A small phone with large letters?"""
        return (self.kit.page.width or 400) / self.kit.letters() < 300

    async def in_a_line(self):
        """For the list in Tools."""
        if not self.ready:
            await self.load()
        now = time.time()
        here = weather.right_now(self.kept, self.place, now) if self.place else None
        if here is None:
            return "When rain comes, hour by hour"
        return f"{weather.degrees(here['temp'], self.unit)} in {self.place['name']}. {weather.news(self.kept, self.place, now, self.unit)[0]}"

    async def _invitation(self):
        kit = self.kit
        if await kit.prefs.get("weather_invited") == "no":
            return None

        async def choose(e):
            await self.choose_town()

        async def away(e):
            await kit.prefs.set("weather_invited", "no")
            await kit.refresh_open_page()
            kit.snack("You find the weather in Tools.", color=PURPLE)
        return kit.card(ft.Row([picture("shower_day", 44), ft.Column([ft.Text("When will it rain?", size=15, color="white", weight=ft.FontWeight.BOLD), ft.Text("Choose your town, and see it here", size=12, color=SOFT)], spacing=0, tight=True, expand=True),
                                ft.IconButton(ft.Icons.CLOSE_ROUNDED, icon_color=SOFT, icon_size=18, on_click=away, tooltip="Not now")], spacing=10), on_click=choose, ink=True, border_radius=20, padding=ft.Padding(left=12, right=2, top=5, bottom=5))

    # ==================================================================
    # THE PAGE
    # ==================================================================
    async def refresh(self):
        await self.load()
        kit, now = self.kit, time.time()
        if self.scene is not None:
            self.scene.round += 1  # the picture of before stands still
            self.scene = None
        here = weather.right_now(self.kept, self.place, now)
        if self.place is None:
            self.body.controls = self._nowhere()
        elif here is None:
            self.body.controls = self._waiting()
        else:
            self.body.controls = [self._large(here), *self._telling(now), self._hours(now), self._days(now), self._more(here, now), self._settings(now)]
            asyncio.create_task(self.scene.live(lambda: kit.is_open("Weather") and kit.in_front()))
        if self.place and weather.due(self.kept, now):
            asyncio.create_task(self.look_for_new())

    def _nowhere(self):
        kit = self.kit

        async def choose(e):
            await self.choose_town()
        return [kit.panel([
            ft.Row([picture("shower_day", 120)], alignment=ft.MainAxisAlignment.CENTER),
            ft.Text("Which town are you in?", size=19, color="white", weight=ft.FontWeight.W_800, text_align=ft.TextAlign.CENTER),
            ft.Text("Then you see here when rain is coming, hour by hour, and how the next days will be. It also works without internet, with the last forecast.", size=13, color=SOFT, text_align=ft.TextAlign.CENTER),
            kit.wide_button("Choose your town", ft.Icons.LOCATION_CITY_ROUNDED, "#2E8B57", choose),
            ft.Text("The app never looks where you are. Only the town that you choose is sent, to MET Norway, Norway's weather service.", size=11, color=SOFT, text_align=ft.TextAlign.CENTER)], spacing=12)]

    def _waiting(self):
        kit = self.kit

        async def again(e):
            await self.look_for_new(at_once=True)

        async def change(e):
            await self.choose_town()
        return [kit.panel([
            ft.Row([picture("partly_day", 104)], alignment=ft.MainAxisAlignment.CENTER),
            ft.Text(f"The weather in {self.place['name']}", size=18, color="white", weight=ft.FontWeight.W_800, text_align=ft.TextAlign.CENTER),
            ft.Text("It comes as soon as your phone has internet. After that you see it without internet too, for more than two days.", size=13, color=SOFT, text_align=ft.TextAlign.CENTER),
            kit.wide_button("Look again", ft.Icons.REFRESH_ROUNDED, "#2E8B57", again),
            ft.TextButton("Another town", on_click=change, style=ft.ButtonStyle(color=GOLD))], spacing=12)]

    def _large(self, here):
        """The town under its weather, and the words in front of it."""
        kit, place = self.kit, self.place
        big = kit.letters()
        wide = min((kit.page.width or 400) - 2 * kit.side(), 640)
        high = min(max(wide * 0.86, 300), 380)
        self.scene = weather_sky.Scene(kit.refresh, still=not kit.motion())
        sky = self.scene.build(wide, high, here, place)
        shadow = ft.TextStyle(shadow=[ft.BoxShadow(blur_radius=8, color=ft.Colors.with_opacity(0.55, "#0A1430")), ft.BoxShadow(blur_radius=2, color=ft.Colors.with_opacity(0.45, "#0A1430"))])
        today = weather.days(self.kept, place, here["hour"] * weather.HOUR, 1)
        under = [f"Feels like {weather.degrees(here['feels'], self.unit)}"] if abs(here["feels"] - here["temp"]) >= 1.5 else []
        if today and today[0]["high"] is not None:
            under.append(f"{weather.degrees(today[0]['high'], self.unit)} / {weather.degrees(today[0]['low'], self.unit)}")

        async def change(e):
            await self.choose_town()

        def words(text, size, weight=ft.FontWeight.W_600, **more):
            return ft.Text(text, size=size / big, color="white", weight=weight, style=shadow, **more)
        text = ft.Column([
            ft.Container(ft.Row([ft.Icon(ft.Icons.LOCATION_ON_ROUNDED, color="white", size=18), words(place["name"], 17, ft.FontWeight.W_800, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS), ft.Icon(ft.Icons.ARROW_DROP_DOWN_ROUNDED, color="white", size=22)], spacing=3, tight=True),
                         on_click=change, ink=True, border_radius=10, tooltip="Another town", padding=ft.Padding(left=0, right=4, top=2, bottom=2)),
            words(weather.degrees(here["temp"], self.unit), 74, ft.FontWeight.W_700, height=86),
            words(here["words"], 18, ft.FontWeight.W_800), *([words("   ".join(under), 13)] if under else [])], spacing=0, tight=True)
        return ft.Container(ft.Stack([sky, ft.Container(text, left=16, top=13, width=wide * 0.72)], width=wide, height=high), width=wide, height=high, border_radius=24, clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
                            border=ft.Border.all(1, ft.Colors.with_opacity(0.35, ft.Colors.WHITE)))

    def _telling(self, now):
        """What matters most, and what to do about it."""
        told, tip = weather.news(self.kept, self.place, now, self.unit), weather.advice(self.kept, self.place, now, self.unit)
        coming = weather.coming_picture(self.kept, self.place, now) if told[2] == "wet" else weather.right_now(self.kept, self.place, now)["picture"] if told[2] == "dry" else None
        icon, colour = {"hot": (ft.Icons.THERMOSTAT_ROUNDED, "#FF8A65"), "cold": (ft.Icons.AC_UNIT_ROUNDED, "#B3E5FC"), "wind": (ft.Icons.AIR_ROUNDED, "#80CBC4"), "fog": (ft.Icons.CLOUD_ROUNDED, "#CFD8DC")}.get(told[2], (None, GOLD))
        return [self.kit.panel([ft.Row([picture(coming, 52) if coming else ft.Container(ft.Icon(icon, color=colour, size=26), width=46, height=46, border_radius=14, bgcolor=ft.Colors.with_opacity(0.16, colour), alignment=CENTRE),
                                        ft.Column([ft.Text(told[0], size=17, color="white", weight=ft.FontWeight.W_800)] + ([ft.Text(tip, size=13, color=SOFT)] if tip else []), spacing=1, tight=True, expand=True)], spacing=12)])]

    def _hours(self, now):
        kit, place = self.kit, self.place
        hours = weather.hours(self.kept, place, now, 26)
        first = hours[0]["hour"] if hours else 0
        marks = []
        for n in range(-1, 2):
            day = weather.local(place, first).date() + datetime.timedelta(days=n)
            marks += [(h, name, icon) for h, name, icon in zip(weather.sun(place, day), ("Sunrise", "Sunset"), ("clear_day", "clear_night")) if h is not None and now / weather.HOUR < h < first + len(hours)]
        rainy = any(h["mm"] >= 0.1 for h in hours)

        def one(top, name, middle, low, bold=False):
            return ft.Container(ft.Column([ft.Text(top, size=12, color="white" if bold else SOFT, weight=ft.FontWeight.BOLD if bold else ft.FontWeight.W_500), picture(name, 38), ft.Text(middle, size=14, color="white", weight=ft.FontWeight.W_800)]
                                          + ([ft.Text(low, size=11, color=WATER, weight=ft.FontWeight.BOLD)] if rainy else []), spacing=3, tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER), width=62, padding=ft.Padding(left=0, right=0, top=8, bottom=8), border_radius=16,
                                bgcolor=ft.Colors.with_opacity(0.16, ft.Colors.WHITE) if bold else None)
        row = []
        for n, h in enumerate(hours):
            when = weather.local(place, h["hour"])
            row.append(one("Now" if n == 0 else when.strftime("%a") if when.hour == 0 else weather.clock_words(when), h["picture"], weather.degrees(h["temp"], self.unit), f"{h['mm']:.1f} mm" if h["mm"] >= 0.1 else " ", n == 0))
            for at, name, icon in marks:
                if h["hour"] <= at < h["hour"] + 1:
                    row.append(one(weather.clock_words(weather.local(place, at), True).replace(" ", "\u00a0"), icon, name, " "))
        return kit.panel([kit.panel_title("Hour by hour"), ft.Row(row, spacing=2, scroll=ft.ScrollMode.HIDDEN, vertical_alignment=ft.CrossAxisAlignment.START)], spacing=6)

    def _days(self, now):
        kit, place = self.kit, self.place
        days, today = [d for d in weather.days(self.kept, place, now) if d["high"] is not None], weather.local(place, now / weather.HOUR).date()
        if not days:
            return ft.Container()
        low = min(d["low"] for d in days)
        high = max(max(d["high"] for d in days), low + 1)

        def line(d):
            top = d["high"]
            a, b = (d["low"] - low) / (high - low), (top - low) / (high - low)
            bar = [ft.Container(expand=max(1, round(a * 100)))] if a > 0.005 else []
            bar.append(ft.Container(expand=max(6, round((b - a) * 100)), height=6, border_radius=3, gradient=ft.LinearGradient(colors=["#4FC3F7", "#FFD54F", "#FF8A50"] if top > 30 else ["#4FC3F7", "#FFD54F"] if top > 18 else ["#7E8CF5", "#4FC3F7"])))
            if b < 0.995:
                bar.append(ft.Container(expand=max(1, round((1 - b) * 100))))
            wet = d["mm"] >= 0.1
            rain = weather.clock_words(weather.local(place, d["wet"])) if d["wet"] and (d["day"] - today).days < 2 else ""
            about = d["words"] + (f" from {rain}" if rain and d["day"] != today and not d["words"].endswith("night") else "")
            return ft.Row([
                ft.Column([ft.Text(day_name(d["day"], today), size=14, color="white", weight=ft.FontWeight.BOLD), ft.Text(about, size=11, color=WATER if wet else SOFT, max_lines=2)], spacing=0, tight=True, expand=5),
                ft.Column([picture(d["picture"], 34), *([ft.Text(f"{d['mm']:.0f} mm" if d["mm"] >= 1 else "< 1 mm", size=10, color=WATER, weight=ft.FontWeight.BOLD)] if wet else [])], spacing=0, tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                ft.Text(weather.degrees(d["low"], self.unit), size=14, color=SOFT, weight=ft.FontWeight.BOLD, width=36, text_align=ft.TextAlign.RIGHT),
                *([] if self._tight() else [ft.Container(ft.Row(bar, spacing=0), expand=4, height=6, border_radius=3, bgcolor=ft.Colors.with_opacity(0.16, ft.Colors.WHITE))]),
                ft.Text(weather.degrees(d["high"], self.unit), size=14, color="white", weight=ft.FontWeight.W_800, width=36)], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        return kit.panel([kit.panel_title("The next days")] + [line(d) for d in days], spacing=9)

    def _more(self, here, now):
        kit, place = self.kit, self.place
        day = weather.local(place, now / weather.HOUR).date()
        rise, down = weather.sun(place, day)
        clock = lambda hour: weather.clock_words(weather.local(place, hour), True)
        _shines, _grows, moon = weather.moon(now / weather.HOUR)

        def tile(icon, colour, value, name, lead=None):
            return ft.Container(ft.Row([lead or ft.Icon(icon, color=colour, size=24), ft.Column([ft.Text(value, size=14, color="white", weight=ft.FontWeight.W_800), ft.Text(name, size=11, color=SOFT)], spacing=0, tight=True, expand=True)], spacing=9), expand=True)
        rows = [[tile(ft.Icons.WATER_DROP_ROUNDED, WATER, f"{here['humid']}%", "Moist air"), tile(ft.Icons.AIR_ROUNDED, "#80CBC4", weather.speed(here["wind"], place["country"]), weather.wind_words(here["wind"]))]]
        if rise is not None:
            rows.append([tile(ft.Icons.WB_TWILIGHT_ROUNDED, "#FFB74D", clock(rise), "Sunrise"), tile(ft.Icons.NIGHTLIGHT_ROUND, "#B39DDB", clock(down), "Sunset")])
        rows.append([tile(None, None, moon, "The moon tonight", lead=weather_sky.moon_of_tonight(now / weather.HOUR, place["lat"], 30)), tile(ft.Icons.THERMOSTAT_ROUNDED, "#FF8A65", weather.degrees(here["feels"], self.unit), "Feels like")])
        return kit.panel([ft.Row(r, spacing=8) for r in rows], spacing=14)

    def _settings(self, now):
        kit = self.kit

        def switch(title, text, value, handler):
            async def changed(e):
                await handler(bool(e.control.value))
            return ft.Row([ft.Column([ft.Text(title, size=14, color="white", weight=ft.FontWeight.BOLD), ft.Text(text, size=12, color=SOFT)], spacing=0, tight=True, expand=True), ft.Switch(value=value, on_change=changed, active_color="#43A047")])

        def telling(what, key, words):
            async def change(on):
                self.tell[what] = on
                await kit.prefs.set(key, "on" if on else "off")
                if on:
                    kit.ask_permission()
                    kit.snack(f"{words} your phone tells you at 7 in the morning. Open the app every second day at least: only then it gets a new forecast.", color="#2E8B57", seconds=7)
            return change

        async def set_home(on):
            self.on_home = on
            await kit.prefs.set("weather_on_home", "on" if on else "off")

        async def set_unit(on):
            await kit.prefs.set("weather_unit", "F" if on else "C")
            await kit.refresh_open_page()

        async def source(e):
            await kit.open_link(weather.SOURCE[1])

        async def licence(e):
            await kit.open_link(weather.SOURCE[2])

        async def again(e):
            await self.look_for_new(at_once=True)
        small = ft.ButtonStyle(color=SKY, padding=ft.Padding(left=0, right=8, top=0, bottom=0))
        return kit.panel([
            *([switch("Tell me when it rains", "At 7 AM, on a day with rain", self.tell["rain"], telling("rain", "weather_morning", "On a day with rain")),
               switch("Tell me when it is very hot", f"At 7 AM, when it gets {weather.degrees(38, self.unit)} or feels like {weather.degrees(44, self.unit)}", self.tell["heat"], telling("heat", "weather_hot", "On a very hot day"))] if kit.can_ring() else []),
            switch("Show it on Home", "The weather in one line", self.on_home, set_home),
            switch("Fahrenheit", "Instead of Celsius", self.unit == "F", set_unit),
            ft.Row([ft.Text(f"The forecast of {weather.old_words(self.kept, now)}", size=12, color=SOFT, expand=True), *([ft.TextButton("Look for a newer one", on_click=again, style=ft.ButtonStyle(color=GOLD))] if weather.due(self.kept, now) else [])]),
            ft.Row([ft.TextButton(weather.SOURCE[0], on_click=source, style=small), ft.TextButton("Licence: CC BY 4.0", on_click=licence, style=small)], spacing=4, wrap=True, run_spacing=0)], spacing=10)

    # ==================================================================
    # CHOOSING THE TOWN
    # ==================================================================
    async def choose_town(self):
        kit = self.kit
        home = self.place["country"] if self.place else countries.country()
        try:
            await asyncio.to_thread(towns.of_country, home)  # (online the list only comes now)
        except Exception as ex:
            kit.problem("Towns", ex)
            kit.snack("The list of towns did not come. Is there internet?", color="#C62828")
            return
        rows = ft.ListView([], spacing=0, expand=True, padding=0)
        typed_now = {"words": "", "gone": False}

        def pick(town):
            async def go(e):
                typed_now["gone"] = True
                kit.page.pop_dialog()
                await self.set_town(towns.to_keep(town))
                await kit.refresh_open_page()
                if not kit.is_open("Weather"):
                    await kit.open_page("Weather")
            return go

        def fill():
            words = typed_now["words"]
            found = towns.find(words, home, 40)
            if not words and self.place is None:
                zone = kit.zone().rpartition("/")[2].replace("_", " ")  # the clock of the phone is often set to the town itself
                first = [t for t in found if t.name == zone]
                found = first + [t for t in found if t not in first]
            rows.controls = [ft.Container(ft.Row([ft.Text(countries.flag(t.country), size=20, width=30),
                                                  ft.Column([ft.Text(t.name + (f" ({t.also})" if t.also else ""), size=15, color=DARK, weight=ft.FontWeight.W_600, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                                                             *([ft.Text(", ".join(x for x in (countries.COUNTRIES[t.country][0] if t.country != home else "", towns.near(t)) if x), size=12, color="#666666")] if t.country != home or towns.near(t) else [])], spacing=0, tight=True, expand=True)], spacing=8),
                                          on_click=pick(t), ink=True, padding=ft.Padding(left=2, right=6, top=8, bottom=8)) for t in found] \
                or [ft.Text("No town with that name. Look at the spelling, or take a larger town near you: the weather is nearly the same there.", size=13, color=DARK)]

        def typed(e):
            typed_now["words"] = e.control.value or ""
            fill()
            kit.redraw()

        async def whole_world():
            """The towns of all countries, beside the app: a phone needs a second for them."""
            try:
                await asyncio.to_thread(towns.load_all)
            except Exception as ex:
                kit.problem("Towns", ex)
                return
            if not typed_now["gone"] and typed_now["words"]:
                fill()
                kit.redraw()

        async def none_at_all(e):
            typed_now["gone"] = True
            kit.page.pop_dialog()
            await self.set_town(None)
            await kit.refresh_open_page()

        def leave(e):
            typed_now["gone"] = True
            kit.page.pop_dialog()
        fill()
        kit.show_dialog(ft.AlertDialog(
            modal=True, bgcolor="#FFFFFF", title=ft.Text("Your town", color=PURPLE, weight=ft.FontWeight.BOLD),
            content=ft.Container(ft.Column([kit.dlg_field(hint_text="Type its name", on_change=typed, max_length=40, counter=""), ft.Container(rows, expand=True),
                                            ft.Text("Towns: GeoNames (CC BY 4.0). Only the town's place on the map goes to MET Norway.", size=10, color="#757575")], spacing=8), width=300, height=400),
            actions=[*([ft.TextButton("No weather", on_click=none_at_all, style=ft.ButtonStyle(color="#C62828"))] if self.place else []), ft.TextButton("Cancel", on_click=leave, style=ft.ButtonStyle(color=PURPLE))],
            actions_alignment=ft.MainAxisAlignment.SPACE_BETWEEN if self.place else ft.MainAxisAlignment.END))
        asyncio.create_task(whole_world())

    # ==================================================================
    # FOR THE WIDGET AND THE MORNING
    # ==================================================================
    async def for_the_widget(self):
        if not self.ready:
            await self.load()
        return weather.for_the_widget(self.kept, self.place, time.time(), self.unit) if self.kept and self.place else {}

    async def coming_rain(self, after):
        """For the phone's alarm clock: [{"key", "when", "title", "body", "page"}, ...]. Whatever happens here, the other
        reminders are not to suffer from it."""
        out = []
        try:
            if not self.ready:
                await self.load()
            if any(self.tell.values()) and self.kept and self.place:
                for when, title, body in weather.mornings(self.kept, self.place, after.timestamp(), *MORNING, self.unit, **self.tell):
                    at = datetime.datetime.fromtimestamp(round(weather.hour_of(self.place, when) * weather.HOUR))
                    out.append({"key": f"weather:{when.date().isoformat()}", "when": at, "title": title, "body": body, "page": "Weather", "until": at + datetime.timedelta(hours=6)})
        except Exception as ex:
            self.kit.problem("Weather", ex)
        return out
