"""A small town under the weather of the moment: the large picture on the weather page (weather_page.py). The sun and the
moon stand where they stand, clouds drift, it rains, snows and thunders.

As with everything that moves here, Python only says once where something goes and how long it takes; the phone does the
rest. The rain is one moving picture that begins again without a seam."""
import asyncio
import math
import random

import flet as ft

import weather

NOW, CURVE = ft.Animation(1), ft.AnimationCurve
TOWN, CLOUD = 1680 / 470, 1 / 0.62  # how wide the pictures are for their height
DAY = {"clear": ("#1A68D4", "#4FA8F2", "#BFE7FF"), "fair": ("#1A68D4", "#4FA8F2", "#BFE7FF"), "partly": ("#2A6FC6", "#72B2E8", "#CFE8FA"), "cloudy": ("#4A6585", "#829CB8", "#BFCDDB"), "fog": ("#74899D", "#A5B6C5", "#D8E1E8"),
       "showers": ("#2F6DB8", "#7BAAD0", "#CBDDE9"), "wet": ("#2C3E55", "#54708E", "#8BA2B8"), "thunder": ("#17172F", "#36365F", "#696795")}
LOW = {"clear": ("#33308A", "#C85C92", "#FFB468"), "cloudy": ("#3A3A66", "#8E6A8E", "#D9A07F")}  # when the sun rises or sets
NIGHT = {"clear": ("#04051A", "#15123C", "#3A2C74"), "cloudy": ("#080A1C", "#171A36", "#2E315A")}


def mood(here, place):
    """What the picture needs to know: {"time": day, low or night, "sky", "what", "much", "thunder", "high": how high the sun
    or the moon stands (0 to 1), "way": how far it is on its way}"""
    sky, what, much, showers, thunder = weather.meaning(here["code"])
    hour = here["hour"]
    day = weather.local(place, hour).date()
    rise, down = weather.sun(place, day)
    time, way = "night" if here["night"] else "day", 0.5
    if rise is not None:
        if min(abs(hour - rise), abs(hour - down)) < 0.6:
            time = "low"
        if not here["night"]:
            way = min(1, max(0, (hour - rise) / max(0.1, down - rise)))
        else:
            way = ((hour - down) % 24) / max(0.1, 24 - (down - rise))
    return {"time": time, "sky": sky, "what": what, "much": much, "thunder": thunder, "way": min(1, max(0, way)), "night": here["night"], "sunny": showers and much < 3 and not thunder}  # (sunny: between the showers the sun comes out)


def moon_of_tonight(hour, lat, size):
    """The moon with its real shape. Near the equator the young moon lies on its back, like a boat."""
    shines, grows, _name = weather.moon(hour)
    steps = (0.06, 0.16, 0.31, 0.5, 0.69, 0.85, 0.95, 1.0)
    which = min(range(8), key=lambda n: abs(steps[n] - shines))
    turn = math.radians(90 - lat) if which < 7 else 0
    picture = ft.Image(src=f"weather_moon_{which}.webp", width=size, height=size, gapless_playback=True)
    return ft.Container(picture if grows else ft.Container(picture, width=size, height=size, scale=ft.Scale(scale_x=-1, scale_y=1)), width=size, height=size, rotate=turn if grows else -turn)


class Scene:
    """refresh: draws one thing anew. still: nothing moves."""
    def __init__(self, refresh, still):
        self.refresh, self.still, self.r = refresh, still, random.Random(8)
        self.drifting, self.flash, self.bolt, self.rays = [], None, None, None
        self.round, self.wide = 0, 0

    def build(self, wide, high, here, place):
        """The picture, wide x high, without words."""
        self.wide = wide
        m = mood(here, place)
        wet, grey = bool(m["what"]), m["sky"] == "cloudy" or bool(m["what"]) and not m["sunny"]
        if m["time"] == "day":
            colours = DAY["thunder" if m["thunder"] else "showers" if m["sunny"] else "wet" if wet else m["sky"]]
        else:
            colours = (LOW if m["time"] == "low" else NIGHT)["cloudy" if grey or m["sky"] == "fog" else "clear"]
        layers = [ft.Container(left=0, top=0, width=wide, height=high, gradient=ft.LinearGradient(begin=ft.Alignment(0, -1), end=ft.Alignment(0, 1), colors=list(colours), stops=[0, 0.55, 1]))]
        if m["time"] != "day":
            seen = {"clear": 0.95, "fair": 0.85, "partly": 0.6}.get(m["sky"], 0.14) * (0.45 if m["time"] == "low" else 1) * (0.4 if wet else 1)
            layers.append(ft.Container(ft.Image(src="night_sky.jpg", width=wide, height=high, fit=ft.BoxFit.COVER), left=0, top=0, width=wide, height=high, opacity=round(seen * 0.7, 2)))
        layers += self._light(wide, high, m, here, place)
        layers += self._clouds(wide, high, m)
        town_wide = max(wide * 1.3, 430)
        dark = m["night"] or m["time"] == "low" and m["way"] > 0.5
        tint = None if not (m["time"] == "day" and grey) else "#8F98B8" if m["thunder"] else "#B3BED0" if wet else "#D5DCE8"
        layers.append(ft.Container(ft.Image(src="weather_town_night.webp" if dark else "weather_town_day.webp", width=town_wide, height=town_wide / TOWN, gapless_playback=True, color=tint, color_blend_mode=ft.BlendMode.MODULATE if tint else None),
                                   left=-(town_wide - wide) * 0.42, top=high - town_wide / TOWN + 1, width=town_wide, height=town_wide / TOWN))
        if wet:
            layers += self._falling(wide, high, m)
        if m["sky"] == "fog":
            for n, (at, tall, strong) in enumerate(((0.30, 0.20, .28), (0.52, 0.24, .42), (0.74, 0.26, .5))):
                mist = ft.Container(left=-wide * 0.3, top=high * at, width=wide * 1.6, height=high * tall, animate_offset=NOW, offset=ft.Offset(0, 0), gradient=ft.LinearGradient(
                    begin=ft.Alignment(0, -1), end=ft.Alignment(0, 1), colors=[ft.Colors.with_opacity(0, "#FFFFFF"), ft.Colors.with_opacity(strong, "#E6ECF2"), ft.Colors.with_opacity(0, "#FFFFFF")]))
                self.drifting.append((mist, 0.14 * (-1) ** n, 15 + 3 * n))
                layers.append(mist)
        if m["thunder"]:
            self.flash = ft.Container(left=0, top=0, width=wide, height=high, bgcolor="#DAD2FF", opacity=0, animate_opacity=NOW)
            self.bolt = ft.Container(ft.Image(src="weather_bolt.webp", width=high * 0.24, height=high * 0.36), left=wide * 0.66, top=high * 0.24, opacity=0.95 if self.still else 0, animate_opacity=NOW)
            layers += [self.bolt, self.flash]
        return ft.Stack(layers, width=wide, height=high, clip_behavior=ft.ClipBehavior.HARD_EDGE)

    def _light(self, wide, high, m, here, place):
        """The sun or the moon, in the right half (the words are on the left), where it stands now."""
        if m["what"] and m["much"] > 1 and not m["sunny"] or m["sky"] in ("cloudy", "fog") and m["time"] == "day":
            return []
        x, y = wide * (0.58 + 0.28 * m["way"]), high * (0.46 - 0.24 * math.sin(math.pi * m["way"]))
        if m["night"]:
            if weather.moon(here["hour"])[0] < 0.02:
                return []
            size = high * 0.20
            halo = ft.Container(left=x - size, top=y - size, width=2 * size, height=2 * size, gradient=ft.RadialGradient(colors=[ft.Colors.with_opacity(0.34 * weather.moon(here["hour"])[0], "#DDE6FF"), ft.Colors.with_opacity(0, "#DDE6FF")], radius=0.5))
            moon = moon_of_tonight(here["hour"], place["lat"], size)
            return [halo, ft.Container(moon, left=x - size / 2, top=y - size / 2, width=size, height=size, opacity=0.5 if m["sky"] == "cloudy" else 1)]
        size = high * 0.30
        warm = "#FFB15A" if m["time"] == "low" else "#FFF2B8"
        halo = ft.Container(left=x - size * 1.5, top=y - size * 1.5, width=3 * size, height=3 * size, gradient=ft.RadialGradient(colors=[ft.Colors.with_opacity(0.85, warm), ft.Colors.with_opacity(0.28, warm), ft.Colors.with_opacity(0, warm)], stops=[0.12, 0.45, 1], radius=0.5))
        self.rays = ft.Container(ft.Image(src="draw_rays.webp", width=size * 3.2, height=size * 3.2, gapless_playback=True), left=x - size * 1.6, top=y - size * 1.6, width=size * 3.2, height=size * 3.2, opacity=0.42, rotate=0, animate_rotation=NOW)
        return [halo, self.rays, ft.Container(ft.Image(src="weather_sun.webp", width=size, height=size, gapless_playback=True), left=x - size / 2, top=y - size / 2, width=size, height=size)]

    def _clouds(self, wide, high, m):
        """(where, how wide, which one, how far it drifts, for how many seconds)"""
        many = {"clear": [], "fair": [(0.66, 0.30, 0.36, "c", 0.16, 15)], "partly": [(0.44, 0.10, 0.40, "b", 0.13, 19), (0.62, 0.30, 0.50, "a", -0.12, 15)], "fog": [(0.30, 0.08, 0.5, "b", 0.1, 21), (0.66, 0.16, 0.5, "a", -0.1, 18)],
                "cloudy": [(-0.10, -0.10, 0.58, "b", 0.10, 22), (0.56, -0.12, 0.62, "b", -0.10, 24), (0.26, -0.06, 0.60, "a", 0.09, 19), (0.62, 0.12, 0.56, "a", -0.11, 16)]}["cloudy" if m["what"] and m["sky"] == "cloudy" else m["sky"]]
        if m["what"] and m["sky"] == "partly":
            many = [(0.18, -0.04, 0.46, "b", 0.10, 21), (0.40, 0.04, 0.50, "b", -0.09, 19), (0.60, 0.16, 0.54, "a", 0.10, 16)]
        grey = m["sky"] == "cloudy" or bool(m["what"])
        if m["sunny"]:
            many = [(0.24, -0.02, 0.44, "b", 0.10, 21), (0.50, 0.24, 0.56, "a", -0.09, 16)]
        if m["time"] == "day":
            tint = "#6C6A92" if m["thunder"] else "#CDD6E4" if m["sunny"] else "#93A2BC" if m["what"] and m["much"] > 1 else "#B9C4D6" if grey else "#DDE5EE" if m["sky"] == "fog" else None
        elif m["time"] == "low":
            tint = "#A78BB0" if grey else "#FFD2C0"
        else:
            tint = "#4C5078" if grey else "#7E84B4"
        out = []
        for n, (x, y, size, which, far, seconds) in enumerate(many):
            w = wide * size
            one = ft.Container(ft.Image(src=f"weather_cloud_{which}.webp", width=w, height=w / CLOUD, gapless_playback=True, color=tint, color_blend_mode=ft.BlendMode.MODULATE if tint else None), left=wide * x, top=high * y, width=w, height=w / CLOUD,
                               offset=ft.Offset(0, 0), animate_offset=NOW, opacity=0.92 if grey and n < 2 else 1)
            self.drifting.append((one, far, seconds))
            out.append(one)
        return out

    def _falling(self, wide, high, m):
        snow = m["what"] != "rain"
        name = ("weather_snows" if snow else "weather_falls") + ("_still" if self.still else "") + ".webp"
        out = [ft.Container(ft.Image(src=name, width=wide, height=high, fit=ft.BoxFit.COVER, gapless_playback=True), left=0, top=0, width=wide, height=high, opacity={1: 0.55, 2: 0.85, 3: 1}[m["much"]])]
        if m["much"] == 3 or m["what"] == "sleet":
            out.append(ft.Container(ft.Image(src=name if m["what"] != "sleet" else name.replace("snows", "falls"), width=wide * 1.5, height=high * 1.5, fit=ft.BoxFit.COVER, gapless_playback=True), left=-wide * 0.22, top=-high * 0.2, width=wide * 1.5, height=high * 1.5, opacity=0.7))
        return out

    async def live(self, goes_on):
        """Everything moves as long as goes_on() says so."""
        if self.still:
            return
        self.round += 1
        mine, here = self.round, lambda: self.round == mine and goes_on()
        await asyncio.sleep(0.3)
        if self.rays is not None and here():
            self.rays.animate_rotation, self.rays.rotate = ft.Animation(240_000, CURVE.LINEAR), 6.2832
            self.refresh(self.rays)
        jobs = [self._drift(box, far, seconds, here) for box, far, seconds in self.drifting]
        if self.flash is not None:
            jobs.append(self._thunder(here))
        await asyncio.gather(*jobs)

    async def _drift(self, box, far, seconds, here):
        side = 1
        while here():
            box.animate_offset, box.offset = ft.Animation(round(seconds * 1000), CURVE.EASE_IN_OUT), ft.Offset(far * side, 0)
            self.refresh(box)
            side = -side
            for _ in range(round(seconds * 2)):  # (in small steps, so that it is over soon when somebody goes to another page)
                await asyncio.sleep(0.5)
                if not here():
                    return

    async def _thunder(self, here):
        async def show(box, strength, ms):
            box.animate_opacity, box.opacity = ft.Animation(ms, CURVE.EASE_OUT), strength
            self.refresh(box)
        while here():
            await asyncio.sleep(self.r.uniform(2.2, 5.5))
            if not here():
                return
            self.bolt.left = self.wide * self.r.uniform(0.48, 0.80)
            await show(self.flash, 0.55, 50)
            await show(self.bolt, 1, 40)
            await asyncio.sleep(0.10)
            await show(self.flash, 0.05, 90)
            await asyncio.sleep(0.12)
            await show(self.flash, 0.34, 50)
            await asyncio.sleep(0.10)
            await show(self.flash, 0, 420)
            await show(self.bolt, 0, 520)
