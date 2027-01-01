"""The page "Weather", its lines on Home, and choosing your towns: one, or several (home, work ...). The rules are in
weather.py, the large picture in weather_sky.py, the towns in places.py; main.py hands over what is needed of the app itself
(kit).

Nobody is asked where he is: you choose each town yourself, and only its place on the map goes to MET Norway."""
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
EDGE = "#8E7CC3"  # a thin line that can be seen on the white windows and on the dark ones
CENTRE = ft.Alignment(0, 0)
MORNING = (7, 0)  # when the phone tells about rain and great heat
ON_HOME = 3  # so many places stand on Home, and the first two of them on the widget
ICONS = {"home": ft.Icons.HOME_ROUNDED, "work": ft.Icons.WORK_ROUNDED, "shop": ft.Icons.STOREFRONT_ROUNDED, "farm": ft.Icons.AGRICULTURE_ROUNDED, "school": ft.Icons.SCHOOL_ROUNDED, "": ft.Icons.LOCATION_ON_ROUNDED}
ASKS = {"home": "Where do you live?", "work": "Where do you work?", "shop": "Where is your shop?", "farm": "Where is your farm?", "school": "Where is the school?", "": "Which place?"}


def picture(name, size):
    return ft.Image(src=f"weather_{name}.webp", width=size, height=size, gapless_playback=True)


def day_name(day, today, short=False):
    away = (day - today).days
    return "Today" if away == 0 else "Tomorrow" if away == 1 and not short else day.strftime("%a" if short else "%A")


class Weather:
    def __init__(self, kit):
        self.kit = kit
        self.body = ft.Column([], spacing=12, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        self.mine, self.known, self.n = [], {}, 0  # your places, what is known about each (by its spot), and which one the page shows
        self.unit, self.on_home, self.tell = "C", True, {"rain": False, "heat": False}  # tell: what the phone says in the morning
        self.seen = {}  # what you said yourself about the sky of a place (by its spot)
        self.asking, self.failed, self.scene, self.ready = False, {}, None, False

    @property
    def place(self):
        return self.mine[min(self.n, len(self.mine) - 1)] if self.mine else None

    @property
    def kept(self):
        return self._kept(self.place)

    def _raw(self, place):
        """The forecast as it came."""
        return self.known.get(weather.spot(place)) if place else None

    def _kept(self, place):
        """The forecast, with what you see yourself."""
        return weather.corrected(self._raw(place), weather.sound_seen(self.seen, time.time()).get(weather.spot(place))) if place else None

    def _several(self, places):
        """[(what is kept, the place), ...], for the rules. Places without a forecast are left out."""
        return [(self._kept(p), p) for p in places if self._kept(p)]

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
        mine = weather.places(await saved("weather_town"))
        known = weather.forecasts(await saved("weather_now"), mine) if mine else {}
        for at, kept in self.known.items():  # one that has just come isn't always saved yet
            if any(weather.spot(p) == at for p in mine) and kept["asked"] > known.get(at, {"asked": 0})["asked"]:
                known[at] = kept
        self.mine, self.known, self.n = mine, known, self.n if self.n < len(mine) else 0
        self.unit = weather.unit_of(await saved("weather_unit"), mine[0]["country"] if mine else countries.country())
        self.on_home = (await saved("weather_on_home")) != "off"
        self.tell = {"rain": (await saved("weather_morning")) == "on", "heat": (await saved("weather_hot")) == "on"}
        try:
            self.seen = weather.sound_seen(json.loads(await saved("weather_seen") or "{}"), time.time())
        except ValueError:
            self.seen = {}
        self.ready = True

    async def _save(self, places=True):
        """Your places, and what is known about them."""
        prefs, spots = self.kit.prefs, {weather.spot(p) for p in self.mine}
        self.known = {at: kept for at, kept in self.known.items() if at in spots}
        if places and self.mine:
            await prefs.set("weather_town", json.dumps(self.mine, separators=(",", ":"), ensure_ascii=False))
        elif places:
            await prefs.remove("weather_town")
        if self.known:
            await prefs.set("weather_now", json.dumps(self.known, separators=(",", ":")))
        else:
            await prefs.remove("weather_now")

    async def look_for_new(self, at_once=False):
        """New weather, for each place that can have some: never before the time MET Norway names, and only while the app is
        open. at_once: somebody asked for it."""
        kit, asked, came = self.kit, set(), 0
        if self.asking or not self.mine or not kit.in_front():
            return
        if at_once and not weather.due(self.kept, time.time()):
            kit.snack(f"This is the newest forecast. The next one comes at {weather.clock_words(datetime.datetime.fromtimestamp(self.kept['next']), True)}.", color="#2E8B57")
            return
        self.asking = True
        try:
            while kit.in_front():
                now = time.time()
                place = next((p for p in (self.place, *self.mine) if p and weather.spot(p) not in asked and weather.due(self._kept(p), now) and (at_once or now - self.failed.get(weather.spot(p), 0.0) >= 900)), None)
                if place is None:
                    break
                asked.add(weather.spot(place))
                if not await self._ask(place):
                    if self._kept(place) is None:
                        await kit.refresh_if_open("Weather")  # now it says that there is no internet
                else:
                    came += 1
                    if self.place and weather.spot(place) == weather.spot(self.place) and len(self.mine) > 1:
                        await kit.refresh_if_open("Weather")  # the others may take a moment
        finally:
            self.asking = False
        if at_once:
            kit.snack("This is the newest weather." if came else "No new weather just now. Is there internet?", color="#2E8B57" if came else "#C62828")
        if came:
            await kit.refresh_if_open("Weather", "Home")

    async def _ask(self, place):
        """One question, for one place. Did it help?"""
        at, before = weather.spot(place), self._raw(place)
        try:
            what, text, later, made = await asyncio.to_thread(weather.ask, place["lat"], place["lon"], self.kit.version, (before or {}).get("mod") or "")
        except Exception:
            what, text, later, made = "", "", 0, ""
        new, now = None, time.time()
        if what == "new":
            new = weather.read(text, now, later, made)
            new = new and weather.joined(before, new)
        elif what == "same" and before:
            new = {**before, "asked": int(now), "next": int(weather.next_time(now, later))}
        elif what == "wait" and before:
            new = {**before, "next": int(now + 6 * weather.HOUR)}
        if new is None:
            self.failed[at] = now
            return False
        self.failed.pop(at, None)
        if all(weather.spot(p) != at for p in self.mine):
            return False  # it was taken out meanwhile
        self.known[at] = {**new, "of": at}
        await self._save(places=False)
        return True

    async def say(self, wet):
        """You see it yourself: rain (True), no rain (False), or the forecast again (None). Home, the widget and the page follow
        it for an hour or two."""
        kit, now, at = self.kit, time.time(), weather.spot(self.place)
        if wet is None:
            self.seen.pop(at, None)
        else:
            self.seen = {**weather.sound_seen(self.seen, now), at: weather.seen(now, wet)}
        await kit.prefs.set("weather_seen", json.dumps(self.seen, separators=(",", ":")))
        await kit.refresh_open_page()

    # ==================================================================
    # YOUR PLACES
    # ==================================================================
    async def show(self, at):
        """Which of them the page shows. at: its spot (Home, the widget and the notices say it)."""
        if not self.ready:
            await self.load()
        self.n = next((n for n, p in enumerate(self.mine) if weather.spot(p) == at), self.n)

    async def _changed(self, shown, words=""):
        """shown: the place that the page shows now."""
        self.mine = weather.places(self.mine)
        self.n = next((n for n, p in enumerate(self.mine) if shown and weather.spot(p) == weather.spot(shown) and p["tag"] == shown["tag"]), 0)
        await self._save()
        asyncio.create_task(self.look_for_new())
        if words:
            self.kit.snack(words, color="#2E8B57", seconds=7)
        await self.kit.refresh_open_page()

    async def put(self, chosen, tag="", instead=None):
        """chosen: what towns.to_keep() gives. instead: the place that gets another town; None: one more place."""
        place, said, mine = {**weather.town(chosen), "tag": instead["tag"] if instead else tag}, [], self.mine
        same = next((p for p in mine if p is not instead and not p["tag"] and weather.spot(p) == weather.spot(place)), None)
        if instead in mine:
            mine[mine.index(instead)] = place
        elif same:
            same["tag"] = tag  # the town is there already: now it has a name
        else:
            mine.append(place)
        if len(mine) == 2 and place["tag"] not in ("", "home") and mine[0] is not place and not mine[0]["tag"]:
            mine[0]["tag"] = "home"
            said.append(f"{mine[0]['name']} is your Home now. Tap its name to change that.")
        near = next((p for p in mine if p is not place and p is not same and weather.apart(p, place) < 15), None)
        if near and not same:
            said.append(f"{place['name']} and {near['name']} are close together, so the weather is nearly the same." if weather.spot(near) != weather.spot(place) else "Both are in the same town, so the weather is the same.")
        await self._changed(same or place, " ".join(said))

    async def add_place(self):
        """First what it is, then where."""
        kit, used = self.kit, {p["tag"] for p in self.mine}

        def row(tag, words):
            async def go(e):
                kit.page.pop_dialog()
                await self.choose_town(tag=tag)
            return ft.Container(ft.Row([ft.Container(ft.Icon(ICONS[tag], size=21, color=PURPLE), width=38, height=38, border_radius=12, bgcolor=ft.Colors.with_opacity(0.10, PURPLE), alignment=CENTRE), ft.Text(words, size=16, color=DARK, weight=ft.FontWeight.W_600, expand=True)], spacing=12),
                                on_click=go, ink=True, border_radius=12, padding=ft.Padding(left=4, right=4, top=6, bottom=6))

        def leave(e):
            kit.page.pop_dialog()
        kit.show_dialog(ft.AlertDialog(
            scrollable=True, bgcolor="#FFFFFF", title=ft.Text("Add a place", color=PURPLE, weight=ft.FontWeight.BOLD),
            content=ft.Container(ft.Column([row(tag, weather.TAGS[tag][0]) for tag in weather.TAGS if tag not in used] + [row("", "Another place")], spacing=2, tight=True), width=280),
            actions=[ft.TextButton("Cancel", on_click=leave, style=ft.ButtonStyle(color=PURPLE))]))

    async def about_place(self):
        """What the place on the page is for you, another town for it, or away with it."""
        kit, place = self.kit, self.place
        if place is None:
            return

        def then(do):
            async def go(e):
                kit.page.pop_dialog()
                if place in self.mine:
                    await do()
            return go

        def named(tag):
            async def do():
                other = next((p for p in self.mine if tag and p["tag"] == tag and p != place), None)
                mine = self.mine[self.mine.index(place)]
                if other:
                    other["tag"] = mine["tag"]  # the two change their names
                mine["tag"] = tag
                await self._changed(mine)
            return do

        async def another():
            await self.choose_town(instead=self.mine[self.mine.index(place)])

        async def first():
            self.mine.insert(0, self.mine.pop(self.mine.index(place)))
            await self._changed(place)

        async def away():
            self.mine.remove(place)
            await self._changed(None, "" if self.mine else "The weather is off. You find it in Tools.")

        def chip(tag, words):
            on = place["tag"] == tag
            return ft.Container(ft.Row([ft.Icon(ICONS[tag], size=17, color="white" if on else PURPLE), ft.Text(words, size=14, color="white" if on else PURPLE, weight=ft.FontWeight.BOLD)], spacing=6, tight=True),
                                on_click=then(named(tag)), ink=True, border_radius=18, padding=ft.Padding(left=11, right=13, top=8, bottom=8), bgcolor="#2E8B57" if on else ft.Colors.with_opacity(0.08, PURPLE), border=ft.Border.all(1, "#2E8B57" if on else EDGE))

        def line(icon, words, do, colour=PURPLE):
            return ft.Container(ft.Row([ft.Icon(icon, size=20, color=colour), ft.Text(words, size=15, color=colour if colour != PURPLE else DARK, weight=ft.FontWeight.W_600, expand=True)], spacing=12), on_click=then(do), ink=True, border_radius=10, padding=ft.Padding(left=4, right=4, top=10, bottom=10))

        def leave(e):
            kit.page.pop_dialog()
        kit.show_dialog(ft.AlertDialog(
            scrollable=True, bgcolor="#FFFFFF", title=ft.Column([ft.Text(place["name"], color=PURPLE, weight=ft.FontWeight.BOLD), *([ft.Text(place["state"], size=14, color="#666666")] if place.get("state") else [])], spacing=0, tight=True),
            content=ft.Container(ft.Column([
                ft.Text("What is this place for you?", size=13, color="#666666"),
                ft.Row([chip(tag, words) for tag, (words, _at) in weather.TAGS.items()] + [chip("", "Only its name")], wrap=True, spacing=8, run_spacing=8),
                ft.Container(height=4), line(ft.Icons.LOCATION_CITY_ROUNDED, "Choose another place", another),
                *([line(ft.Icons.ARROW_UPWARD_ROUNDED, "Put it first", first)] if self.mine.index(place) else []),
                line(ft.Icons.DELETE_OUTLINE_ROUNDED, "Take it out", away, "#C62828")], spacing=4, tight=True), width=300),
            actions=[ft.TextButton("Close", on_click=leave, style=ft.ButtonStyle(color=PURPLE))]))

    # ==================================================================
    # ON HOME
    # ==================================================================
    async def strip(self):
        """The weather in one line, or in one line for each of your places. Without a town: an invitation, until you put it
        away."""
        await self.load()
        kit, now = self.kit, time.time()
        if not self.on_home:
            return None
        if not self.mine:
            return await self._invitation()
        if len(self.mine) > 1:
            return self._lines(now)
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

    def _lines(self, now):
        """Home and work, one above the other."""
        kit, tight, rows = self.kit, self._tight(), []
        for place in self.mine[:ON_HOME]:
            kept, name = self._kept(place), weather.name_of(place)
            here = weather.right_now(kept, place, now)
            told = weather.news(kept, place, now, self.unit) if here else None
            today = weather.days(kept, place, now, 1) if here else []

            def open_it(at=weather.spot(place)):
                async def go(e):
                    await self.show(at)
                    await kit.open_page("Weather")
                return go
            under = [name] + ([place["name"]] if place["tag"] and not tight else []) + ([f"{weather.degrees(today[0]['high'], self.unit)} / {weather.degrees(today[0]['low'], self.unit)}"] if today and today[0]["high"] is not None else [])
            rows.append(ft.Container(ft.Row([
                picture(here["picture"] if here else "partly_day", 32 if tight else 38),
                *([ft.Text(weather.degrees(here["temp"], self.unit), size=18 if tight else 22, color="white", weight=ft.FontWeight.W_800, width=(40 if tight else 48) * kit.letters(), max_lines=1)] if here else []),
                ft.Column([ft.Text((told[1] if tight else told[0]) if told else "Comes as soon as there is internet", size=14, color=WATER if told and told[2] == "wet" else "white", weight=ft.FontWeight.BOLD, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS),
                           ft.Row([ft.Icon(ICONS[place["tag"]], size=13, color=SOFT), ft.Text(", ".join(under), size=12, color=SOFT, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS, expand=True)], spacing=4)], spacing=0, tight=True, expand=True),
                *([] if tight else [ft.Icon(ft.Icons.CHEVRON_RIGHT_ROUNDED, color=SOFT, size=20)])], spacing=8 if tight else 10), on_click=open_it(), ink=True, border_radius=14, padding=ft.Padding(left=10 if tight else 12, right=8, top=6, bottom=6), tooltip=f"Weather: {name}"))
        return kit.card(ft.Column(rows, spacing=0, tight=True), border_radius=20, padding=ft.Padding(left=0, right=0, top=3, bottom=3))

    def _tight(self):
        """A small phone with large letters?"""
        return (self.kit.page.width or 400) / self.kit.letters() < 300

    async def in_a_line(self):
        """For the list in Tools."""
        if not self.ready:
            await self.load()
        now, known = time.time(), []
        for kept, place in self._several(self.mine):
            here = weather.right_now(kept, place, now)
            if here:
                known.append((place, weather.degrees(here["temp"], self.unit), weather.news(kept, place, now, self.unit)))
        if not known:
            return "When rain comes, hour by hour"
        place, warm, told = known[0]
        if len(known) == 1:
            return f"{warm} {weather.where(place)}. {told[0]}"
        wet = next((x for x in known if x[2][2] == "wet"), None)
        return ", ".join(f"{weather.name_of(p)} {t}" for p, t, _told in known[:2]) + ". " + (f"{wet[2][1]} {weather.where(wet[0])}" if wet else told[1])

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
            self.body.controls = [self._which(now), *self._waiting()]
        else:
            self.body.controls = [self._which(now), self._large(here), *self._telling(now), self._hours(now), self._days(now), self._more(here, now), self._settings(now)]
            asyncio.create_task(self.scene.live(lambda: kit.is_open("Weather") and kit.in_front()))
        if any(weather.due(self._kept(p), now) for p in self.mine):
            asyncio.create_task(self.look_for_new())

    def _which(self, now):
        """Your places, to go from one to the other, and a way to add one."""
        kit = self.kit

        def chip(n, place):
            on, kept = n == self.n, self._kept(place)
            here = weather.right_now(kept, place, now)
            wet = here and weather.news(kept, place, now, self.unit)[2] == "wet"
            ink = INK if on else "white"

            async def go(e):
                if n != self.n:
                    self.n = n
                    await kit.refresh_open_page()
            return ft.Container(ft.Row([ft.Icon(ICONS[place["tag"]], size=17, color=ink), ft.Text(weather.name_of(place), size=14, color=ink, weight=ft.FontWeight.W_800), *([ft.Text(weather.degrees(here["temp"], self.unit), size=14, color=ink, weight=ft.FontWeight.W_600)] if here else []),
                                        *([ft.Icon(ft.Icons.WATER_DROP_ROUNDED, size=13, color="#0277BD" if on else WATER)] if wet else [])], spacing=5, tight=True), on_click=go, ink=True, border_radius=18, padding=ft.Padding(left=11, right=13, top=8, bottom=8),
                                bgcolor=GOLD if on else ft.Colors.with_opacity(0.42, "#1A1030"), border=ft.Border.all(1, GOLD if on else ft.Colors.with_opacity(0.30, ft.Colors.WHITE)))

        async def more(e):
            await self.add_place()
        add = ft.Container(ft.Row([ft.Icon(ft.Icons.ADD_ROUNDED, size=17, color=GOLD), ft.Text("Add a place" if len(self.mine) == 1 else "Add", size=14, color=GOLD, weight=ft.FontWeight.BOLD)], spacing=4, tight=True), on_click=more, ink=True, border_radius=18, padding=ft.Padding(left=9, right=13, top=8, bottom=8), tooltip="Add a place",
                           bgcolor=ft.Colors.with_opacity(0.42, "#1A1030"), border=ft.Border.all(1, ft.Colors.with_opacity(0.55, GOLD)))
        return ft.Row([chip(n, p) for n, p in enumerate(self.mine)] + ([add] if len(self.mine) < weather.MOST else []), wrap=True, spacing=8, run_spacing=8)

    def _nowhere(self):
        kit = self.kit

        async def choose(e):
            await self.choose_town()
        return [kit.panel([
            ft.Row([picture("shower_day", 120)], alignment=ft.MainAxisAlignment.CENTER),
            ft.Text("Where are you?", size=19, color="white", weight=ft.FontWeight.W_800, text_align=ft.TextAlign.CENTER),
            ft.Text("Then you see here when rain is coming, hour by hour, and how the next days will be. After that you can add more places, like the one where you work. It also works without internet, with the last forecast.", size=13, color=SOFT, text_align=ft.TextAlign.CENTER),
            kit.wide_button("Choose your state and LGA" if countries.country() == "NG" else "Choose your town", ft.Icons.LOCATION_CITY_ROUNDED, "#2E8B57", choose),
            ft.Text("The app never looks where you are. Only the town that you choose is sent, to MET Norway, Norway's weather service.", size=11, color=SOFT, text_align=ft.TextAlign.CENTER)], spacing=12)]

    def _waiting(self):
        kit = self.kit

        async def again(e):
            await self.look_for_new(at_once=True)

        async def change(e):
            await self.about_place()
        return [kit.panel([
            ft.Row([picture("partly_day", 104)], alignment=ft.MainAxisAlignment.CENTER),
            ft.Text(f"The weather in {self.place['name']}" + (f", {self.place['state']}" if self.place.get("state") else ""), size=18, color="white", weight=ft.FontWeight.W_800, text_align=ft.TextAlign.CENTER),
            *([ft.Text("It comes as soon as your phone has internet. After that you see it without internet too, for more than two days.", size=13, color=SOFT, text_align=ft.TextAlign.CENTER),
               kit.wide_button("Look again", ft.Icons.REFRESH_ROUNDED, "#2E8B57", again)] if weather.spot(self.place) in self.failed else [
                   ft.Row([ft.ProgressRing(width=16, height=16, stroke_width=2, color=GOLD), ft.Text("One moment, it is on its way", size=13, color=SOFT)], spacing=10, alignment=ft.MainAxisAlignment.CENTER)]),
            ft.TextButton("Change this place", on_click=change, style=ft.ButtonStyle(color=GOLD))], spacing=12)]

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
            await self.about_place()

        def words(text, size, weight=ft.FontWeight.W_600, **more):
            return ft.Text(text, size=size / big, color="white", weight=weight, style=shadow, **more)
        text = ft.Column([
            ft.Container(ft.Row([ft.Icon(ICONS[place["tag"]], color="white", size=18), words(place["name"] + (f", {place['state']}" if place.get("state") else ""), 17 if not place.get("state") else 15, ft.FontWeight.W_800, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS), ft.Icon(ft.Icons.ARROW_DROP_DOWN_ROUNDED, color="white", size=22)], spacing=3, tight=True),
                         on_click=change, ink=True, border_radius=10, tooltip="Change this place", padding=ft.Padding(left=0, right=4, top=2, bottom=2)),
            words(weather.degrees(here["temp"], self.unit), 74, ft.FontWeight.W_700, height=86),
            words(here["words"], 18, ft.FontWeight.W_800), *([words("   ".join(under), 13)] if under else [])], spacing=0, tight=True)
        return ft.Container(ft.Stack([sky, ft.Container(text, left=16, top=13, width=wide * 0.72)], width=wide, height=high), width=wide, height=high, border_radius=24, clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
                            border=ft.Border.all(1, ft.Colors.with_opacity(0.35, ft.Colors.WHITE)))

    def _telling(self, now):
        """What matters most, and what to do about it."""
        kit, here = self.kit, weather.right_now(self.kept, self.place, now)
        told, tip = weather.news(self.kept, self.place, now, self.unit), weather.advice(self.kept, self.place, now, self.unit)
        coming = weather.coming_picture(self.kept, self.place, now) if told[2] == "wet" else "shower_night" if told[2] == "maybe" and here["night"] else "shower_day" if told[2] == "maybe" else here["picture"] if told[2] == "dry" else None
        icon, colour = {"hot": (ft.Icons.THERMOSTAT_ROUNDED, "#FF8A65"), "cold": (ft.Icons.AC_UNIT_ROUNDED, "#B3E5FC"), "wind": (ft.Icons.AIR_ROUNDED, "#80CBC4"), "fog": (ft.Icons.CLOUD_ROUNDED, "#CFD8DC")}.get(told[2], (None, GOLD))
        row = ft.Row([picture(coming, 52) if coming else ft.Container(ft.Icon(icon, color=colour, size=26), width=46, height=46, border_radius=14, bgcolor=ft.Colors.with_opacity(0.16, colour), alignment=CENTRE),
                      ft.Column([ft.Text(told[0], size=17, color="white", weight=ft.FontWeight.W_800)] + ([ft.Text(tip, size=13, color=SOFT)] if tip else []), spacing=1, tight=True, expand=True)], spacing=12)
        return [kit.panel([row, ft.Container(height=1, bgcolor=ft.Colors.with_opacity(0.16, ft.Colors.WHITE)), self._with_own_eyes(here, now)], spacing=10)]

    def _with_own_eyes(self, here, now):
        """A forecast speaks for a whole area. You stand there, so your word counts more."""
        kit, said, raining = self.kit, weather.sound_seen(self.seen, now).get(weather.spot(self.place)), bool(weather.meaning(here["code"])[1])

        def say(wet):
            async def go(e):
                await self.say(wet)
            return go

        def chip(name, words, wet):
            return ft.Container(ft.Row([picture(name, 24), ft.Text(words, size=13, color="white", weight=ft.FontWeight.BOLD)], spacing=6, tight=True), on_click=say(wet), ink=True, border_radius=17, padding=ft.Padding(left=8, right=13, top=5, bottom=5),
                                bgcolor=ft.Colors.with_opacity(0.14, ft.Colors.WHITE), border=ft.Border.all(1, ft.Colors.with_opacity(0.40, ft.Colors.WHITE)))
        if said:
            until = weather.clock_words(weather.local(self.place, said[1]))
            return ft.Row([ft.Icon(ft.Icons.VISIBILITY_ROUNDED, size=18, color=GOLD), ft.Text(f"{'It rains there' if said[2] else 'No rain there'}: you said so. Until {until} the app shows that.", size=12, color=SOFT, expand=True),
                           ft.TextButton("Undo", on_click=say(None), style=ft.ButtonStyle(color=GOLD))], spacing=8)
        return ft.Row([ft.Text("You see something else?", size=12, color=SOFT), chip("clear_night" if here["night"] else "clear_day", "No rain here", False) if raining else chip("rain", "It rains here", True)], spacing=10, run_spacing=6, wrap=True, vertical_alignment=ft.CrossAxisAlignment.CENTER)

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
            row.append(one("Now" if n == 0 else when.strftime("%a") if when.hour == 0 else weather.clock_words(when), h["picture"], weather.degrees(h["temp"], self.unit), "maybe" if h["maybe"] else f"{h['mm']:.1f} mm" if h["mm"] >= 0.1 else " ", n == 0))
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
                ft.Column([ft.Text(day_name(d["day"], today), size=14, color="white", weight=ft.FontWeight.BOLD), ft.Text(about, size=11, color=WATER if wet or d["maybe"] else SOFT, max_lines=2)], spacing=0, tight=True, expand=5),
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
        kit, yours = self.kit, weather.yours(self.mine)
        there = f" {weather.listed([weather.where(p) for p in yours]).replace(' and ', ' or ')}" if len(self.mine) > 1 else ""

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
            *([switch("Tell me when it rains", f"At 7 AM, on a day with rain{there}", self.tell["rain"], telling("rain", "weather_morning", "On a day with rain")),
               switch("Tell me when it is very hot", f"At 7 AM, when it gets {weather.degrees(38, self.unit)} or feels like {weather.degrees(44, self.unit)}{there}", self.tell["heat"], telling("heat", "weather_hot", "On a very hot day"))] if kit.can_ring() else []),
            switch("Show it on Home", "The weather in one line" if len(self.mine) == 1 else "A line for each place" if len(self.mine) <= ON_HOME else f"A line for each of the first {ON_HOME} places", self.on_home, set_home),
            switch("Fahrenheit", "Instead of Celsius", self.unit == "F", set_unit),
            ft.Row([ft.Text(f"The forecast of {weather.old_words(self.kept, now)}", size=12, color=SOFT, expand=True), *([ft.TextButton("Look for a newer one", on_click=again, style=ft.ButtonStyle(color=GOLD))] if weather.due(self.kept, now) else [])]),
            ft.Row([ft.TextButton(weather.SOURCE[0], on_click=source, style=small), ft.TextButton("Licence: CC BY 4.0", on_click=licence, style=small)], spacing=4, wrap=True, run_spacing=0)], spacing=10)

    # ==================================================================
    # CHOOSING THE TOWN
    # ==================================================================
    async def choose_town(self, tag="", instead=None):
        """For one more place (tag: what it is), or for one that you have: instead. In Nigeria there are two ways: the state
        and its local government, or the name of a town."""
        kit = self.kit
        before = instead or self.place or {}
        home = before.get("country") or countries.country()
        try:
            await asyncio.to_thread(towns.of_country, home)  # (online the list only comes now)
            states = await asyncio.to_thread(towns.states, home)
        except Exception as ex:
            kit.problem("Towns", ex)
            kit.snack("The list of towns did not come. Is there internet?", color="#C62828")
            return
        now = {"words": "", "gone": False, "state": towns.state_of(before) if before and states else "", "way": "state" if states else "name"}
        rows, top, tight = ft.Container(expand=True), ft.Column([], spacing=8, tight=True), self._tight()
        field = kit.dlg_field(hint_text="Type its name", on_change=lambda e: typed(e), max_length=40, counter="")

        def pick(town):
            async def go(e):
                now["gone"] = True
                kit.page.pop_dialog()
                await self.put(towns.to_keep(town), tag, instead)
                if not kit.is_open("Weather"):
                    await kit.open_page("Weather")
            return go

        def line(name, under, on_click, lead=None, more=False, on=False):
            return ft.Container(ft.Row([*([lead] if lead else []),
                                        ft.Column([ft.Text(name, size=15, color=PURPLE if on else DARK, weight=ft.FontWeight.W_800 if on else ft.FontWeight.W_600, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS), *([ft.Text(under, size=12, color="#666666")] if under else [])], spacing=0, tight=True, expand=True),
                                        *([ft.Icon(ft.Icons.CHEVRON_RIGHT_ROUNDED if more else ft.Icons.CHECK_ROUNDED, size=20, color=PURPLE)] if more or on else [])], spacing=8), on_click=on_click, ink=True, border_radius=10, padding=ft.Padding(left=4, right=6, top=9, bottom=9))

        def way(name, words):
            on = now["way"] == name

            def go(e):
                now["way"] = name
                fill()
                kit.redraw()
            return ft.Container(ft.Text(words, size=13, color="white" if on else PURPLE, weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER), on_click=go, ink=True, expand=True, border_radius=12, padding=ft.Padding(left=4, right=4, top=8, bottom=8),
                                bgcolor="#2E8B57" if on else ft.Colors.with_opacity(0.08, PURPLE), border=ft.Border.all(1, "#2E8B57" if on else EDGE), alignment=CENTRE)

        def box(label, value, on, on_click):
            return ft.Container(ft.Row([ft.Column([ft.Text(label, size=11, color="#666666"), ft.Text(value, size=15, color=DARK, weight=ft.FontWeight.BOLD, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)], spacing=0, tight=True, expand=True), ft.Icon(ft.Icons.ARROW_DROP_DOWN_ROUNDED, size=24, color=PURPLE)], spacing=4),
                                on_click=on_click, ink=on_click is not None, border_radius=12, padding=ft.Padding(left=12, right=6, top=5, bottom=6), border=ft.Border.all(2 if on else 1, PURPLE if on else EDGE))

        def open_state(state):
            def go(e):
                now.update(state=state, way="state")
                fill()
                kit.redraw()
            return go

        def listed(lines):
            rows.content = ft.ListView([*lines, ft.Container(ft.Text("Places: GeoNames (CC BY 4.0). Only the place on the map goes to MET Norway.", size=10, color="#757575"), padding=ft.Padding(left=4, right=4, top=8, bottom=4))], spacing=0, expand=True, padding=0)  # (a new one begins at its top)

        def fill():
            ways = [ft.Row([way("state", "State, LGA" if tight else "State and LGA"), way("name", "Type it" if tight else "Type a town")], spacing=8)] if states else []
            if now["way"] == "state":
                state = now["state"]
                top.controls = [*ways, box("State", state or "Choose your state", not state, open_state("") if state else None), *([] if tight else [box("Local government", "Now choose it below" if state else "Comes after the state", bool(state), None)])]
                chosen = (instead or {}).get("name") if (instead or {}).get("state") == state else None
                listed([line(t.name + (f" ({t.also})" if t.also else ""), "", pick(t), on=t.name == chosen) for t in states[state]] if state else [line(s, "", open_state(s), more=True) for s in states])
                return
            top.controls = [*ways, field]
            words = now["words"]
            found = towns.find(words, home, 40)
            if not words and not self.mine:
                zone = kit.zone().rpartition("/")[2].replace("_", " ")  # the clock of the phone is often set to the town itself
                first = [t for t in found if t.name == zone]
                found = first + [t for t in found if t not in first]

            def flag(country):
                return ft.Text(countries.flag(country), size=20, width=30)
            lines = [line(t.name + (f" ({t.also})" if t.also else ""), ", ".join(x for x in (countries.COUNTRIES[t.country][0] if t.country != home else "", towns.near(t)) if x), pick(t), flag(t.country)) for t in found]
            lines[1:1] = [line(s, "Choose the local government", open_state(s), flag(home), more=True) for s in towns.states_called(words, home)]
            listed(lines or [ft.Text("No town with that name. Look at the spelling, or take a larger town near you: the weather is nearly the same there.", size=13, color=DARK)])

        def typed(e):
            now["words"] = e.control.value or ""
            fill()
            kit.redraw()

        async def whole_world():
            """The towns of all countries, beside the app: a phone needs a second for them."""
            try:
                await asyncio.to_thread(towns.load_all)
            except Exception as ex:
                kit.problem("Towns", ex)
                return
            if not now["gone"] and now["words"] and now["way"] == "name":
                fill()
                kit.redraw()

        def leave(e):
            now["gone"] = True
            kit.page.pop_dialog()
        fill()
        kit.show_dialog(ft.AlertDialog(
            modal=True, bgcolor="#FFFFFF", title=ft.Text(ASKS[instead["tag"] if instead else tag] if self.mine else "Where are you?" if states else "Your town", color=PURPLE, weight=ft.FontWeight.BOLD),
            content=ft.Container(ft.Column([top, rows], spacing=8), width=300, height=min(480, max(400, (kit.page.height or 700) * 0.58))),
            actions=[ft.TextButton("Cancel", on_click=leave, style=ft.ButtonStyle(color=PURPLE))]))
        asyncio.create_task(whole_world())

    # ==================================================================
    # FOR THE WIDGET AND THE MORNING
    # ==================================================================
    async def for_the_widget(self):
        if not self.ready:
            await self.load()
        now = time.time()
        known = [x for x in (weather.for_the_widget(kept, place, now, self.unit) for kept, place in self._several(self.mine)) if x]
        return {"places": known[:2]} if known else {}

    async def coming_rain(self, after):
        """For the phone's alarm clock: [{"key", "when", "title", "body", "page"}, ...]. Whatever happens here, the other
        reminders are not to suffer from it."""
        out = []
        try:
            if not self.ready:
                await self.load()
            if any(self.tell.values()):
                several = self._several(weather.yours(self.mine))
                for hour, day, title, body, spot in weather.all_mornings(several, after.timestamp(), *MORNING, self.unit, **self.tell, named=len(self.mine) > 1):
                    at = datetime.datetime.fromtimestamp(round(hour * weather.HOUR))
                    out.append({"key": f"weather:{day.isoformat()}", "when": at, "title": title, "body": body, "page": f"Weather:{spot}", "until": at + datetime.timedelta(hours=6)})
        except Exception as ex:
            self.kit.problem("Weather", ex)
        return out
