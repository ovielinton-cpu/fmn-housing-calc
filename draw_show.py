"""The live draw of an Ajo group, and the step from one round to the next.

Every member is a planet on its way around a galaxy. The ring turns, slows down, and the planet that stops
under the crown is the next one to collect: its name comes forward, and it takes its place in the order.
Later, when a round is over, the crown goes from one planet to the next in the same way.

main.py loads this only when a draw or a next round is near. The phone makes every movement by itself: Python only says where
things go and how long it takes, so it stays smooth on small phones too. What was drawn is decided here, one
member at a time and by the phone's own random source, before the ring starts to turn.

When the group is live, everybody watches the same draw at the same moment, on all their phones: then the admin's phone
has drawn the order right before it, and "clock" tells how long the show has been on (see live_ajo.py).

On a phone whose animations are switched off every movement is one quick jump. There ("still") the ring goes from
planet to planet, in time with the clicks, and nothing else moves.
"""
import asyncio
import math
import random
import time
from types import SimpleNamespace

import flet as ft

PLANETS = 12                                   # pictures: draw_planet_00.webp and so on
GOLD, NIGHT, SOFT = "#FFD54F", "#05030D", "#CFC3E6"
#           seconds the ring turns, planets that pass (the clicks in the sound follow them), how long the name stays
PACE = {"a": (3.2, 24, 1.9), "b": (2.4, 20, 1.45), "c": (1.6, 14, 0.95)}
TITLES = {"mr", "mrs", "ms", "miss", "dr", "chief", "alhaji", "alhaja", "hajia", "engr", "pastor", "prof", "sir", "madam", "mama", "papa", "uncle", "aunty", "auntie", "bro", "sis", "oga", "elder", "deacon"}
CURVE = ft.AnimationCurve
NOW = ft.Animation(1)


def go(seconds, curve=CURVE.EASE_OUT_CUBIC):
    return ft.Animation(max(1, round(seconds * 1000)), curve)


def nth(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def short_name(name, most=9):
    """What fits on a planet: the first name, or as much of it as there is room for."""
    words = [w for w in str(name).replace(".", " ").split() if w]
    first = next((w for w in words if w.lower() not in TITLES), words[0] if words else "?")
    again = words[-1] if len(words) > 1 and words[-1].startswith("(") else ""  # "Maro (2)": the same person twice
    first = first if len(first) + len(again) <= most else first[:max(2, most - 1 - len(again))] + "."
    return first + (" " + again.strip("()") if again else "")


def letters(name):
    words = [w for w in str(name).split() if w[0].isalnum() and w.lower().strip(".") not in TITLES] or [str(name) or "?"]
    return (words[0][:1] + (words[1][:1] if len(words) > 1 else words[0][1:2])).upper()


def width_of(text):
    """About how wide these words are, in letters of size 1."""
    return 1.06 * sum(0.30 if c in "ilI.,'| " else 0.92 if c in "mwMW" else 0.70 if c.isupper() else 0.58 for c in text)


def fits(text, room, most, least=11.0, big=1.0):
    """The size of the letters with which these words fit into this much room."""
    return max(least, min(most, room / (width_of(text) or 1))) / big


def spin_plan(n, steps_to_winner, pace):
    """(planets that pass the crown, seconds): the number of passes nearest to what the sound expects, and
    the time that keeps its clicks on the planets. The ring slows down evenly, like a real wheel, so a planet
    that still has k places to go passes at T * (1 - sqrt(k / passes))."""
    seconds, planned, _hold = PACE[pace]
    passes = planned + (steps_to_winner - planned) % n
    if passes - planned > planned - (passes - n) and passes - n >= max(5, planned * 0.6):
        passes -= n
    return passes, seconds * math.sqrt(passes / planned)


def timetable(names, given):
    """When each place is drawn, in seconds since the beginning, when everybody watches together. Every phone works out
    the same: the ring stands the same everywhere. (With some air in it, for phones that are slow.) The last one: the end."""
    return [begins for begins, _told in moments(names, given)]


def moments(names, given):
    """[(a place begins, its name is there), ...] and the end: the page for phones without the app needs both."""
    ring, at, out = list(range(len(names))), OPENING, []
    for place, who in enumerate(given):
        pace, turning = pace_of(place, len(names)), 0.0
        if len(ring) > 1:
            steps = ring.index(who)
            turning = spin_plan(len(ring), steps, pace)[1] + 0.1
            ring = ring[steps + 1:] + ring[:steps]
        out.append((at, at + turning))
        at += turning + (PACE[pace][2] + 1.35 if ring else 2.85)
    return out + [(at, at)]


def pace_of(place, count):
    return "a" if place == 0 else "b" if place <= (5 if count <= 7 else 3 if count <= 12 else 1) else "c"


OPENING = 4.4        # the planets come out, 3, 2, 1


class DrawShow:
    def __init__(self, app, box):
        """app: the parts of main.py this needs; box: the layer over the whole screen where it happens."""
        self.app, self.box = app, box
        self.alive = self.skip = self.fast = self.still = False
        self.over = False                        # the result is on the screen
        self.brief = False                       # a next round: nothing is lost when somebody is in a hurry
        self.guest = False                       # somebody who looks on may leave at any time
        self.turn = self.strips = 0
        self.tasks = []

    # ---------------------------------------------------------------- small helpers
    def show(self, *controls):
        self.app.refresh(*(controls or (self.root,)))

    async def wait(self, seconds):
        """Waits, but not longer than you want to."""
        end = time.monotonic() + seconds
        while self.alive and not self.skip:
            left = end - time.monotonic()
            if left <= 0:
                return
            await asyncio.sleep(min(left, 0.07))

    def later(self, work):
        self.tasks.append(asyncio.create_task(work))

    def picture(self, name, wide, high=None, **more):
        return ft.Image(src=name, width=wide, height=high or wide, fit=ft.BoxFit.FILL, gapless_playback=True, **more)

    @staticmethod
    def at(x, y, wide, high, content=None, **more):
        """Something in the middle of (x, y), only to look at: a tap goes through it to what lies under it."""
        return ft.Container(content, left=x - wide / 2, top=y - high / 2, width=wide, height=high, ignore_interactions=True, **more)

    def text(self, words, size, colour="white", weight=ft.FontWeight.W_800, **more):
        return ft.Text(words, size=size / self.big, color=colour, weight=weight, max_lines=1, no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS, style=self.app.ON_SKY, **more)

    @staticmethod
    def warm_up():
        """All the pictures, out of sight: the phone gets them ready while you still read the list of names."""
        names = ["draw_sky.jpg", "draw_galaxy.webp", "draw_stars.webp", "draw_rays.webp", "draw_burst.webp", "draw_crown.webp", "draw_crown_worn.webp"] + [f"draw_planet_{k:02d}.webp" for k in range(PLANETS)]
        return ft.Container(ft.Stack([ft.Image(src=n, width=1, height=1, left=k % 4, top=0) for k, n in enumerate(names)], width=4, height=1), width=4, height=1, opacity=0.02)

    # ---------------------------------------------------------------- where everything stands
    def measure(self, n, foot=36):
        """The places on this screen, for this many members. foot: the room at the bottom for the buttons."""
        page = self.app.page
        W, H = float(page.width or 400), float(page.height or 800)
        top, bottom = self.app.insets()
        top, bottom = max(top, 8.0), bottom + 10.0
        g = self.g = SimpleNamespace(W=W, H=H, lying=W > H * 1.1, n=n)
        g.cols = 2 if n <= 12 else 3
        rows = math.ceil(n / g.cols)
        g.row = 36.0
        crown = 42.0
        if g.lying:
            ring_high = H - top - bottom - crown - 6
            g.R = max(70.0, min(ring_high / 2.42, W * 0.24))
            g.ball = self._ball(g.R, n)
            g.cx = max(20.0, W * 0.03) + g.R + g.ball / 2 + 8
            g.cy = top + crown + (ring_high - 2 * g.R) / 2 + g.R
            g.hx = g.cx + g.R + g.ball / 2 + 26
            g.hw = min(520.0, W - g.hx - 18)
            g.head, g.ask = top + 2, top + 50
            g.skip = H - bottom - foot
            g.list_top = g.ask + 58
            g.shown = max(1, min(rows, int((g.skip - 8 - g.list_top - 16) // g.row)))
        else:
            g.hx, g.hw = 18.0, W - 36
            g.head, g.ask = top + 4, top + 58
            g.skip = H - bottom - foot
            for shown in range(min(rows, 7), 0, -1):  # fewer rows of the order when the ring would get too small
                room = (g.skip - 10 - shown * g.row - 16 - 14) - (g.ask + 60) - crown
                g.R = min(W / 2 - 40, room / 2.40)
                if g.R >= min(126.0, W * 0.31):
                    break
            g.shown = shown
            g.R = max(64.0, min(g.R, 250.0))
            g.ball = self._ball(g.R, n)
            g.cx = W / 2
            g.list_top = g.skip - 10 - g.shown * g.row - 16
            free = g.list_top - 14 - (g.ask + 60) - crown - 2 * g.R - g.ball
            g.cy = g.ask + 60 + crown + g.ball / 2 + g.R + max(0.0, free) / 2
        g.lw = min(g.hw, 560.0) if g.lying else min(W - 24, 560.0)
        g.lx = g.hx if g.lying else (W - g.lw) / 2
        g.cell = (g.lw - 16 - (g.cols - 1) * 6) / g.cols
        g.disc = g.R - g.ball / 2 - 5                    # the dark middle, where the names run
        g.name_row = max(28.0, min(52.0, g.disc * 0.44))
        g.big = max(84.0, min(150.0, g.R * 0.96))         # the planet that comes forward
        g.by = g.cy - g.R * 0.24
        g.foot = foot
        return g

    @staticmethod
    def _ball(R, n):
        return min(62.0, R * 0.42, max(20.0, 2 * math.pi * R / max(n, 1) * 0.86))

    # ---------------------------------------------------------------- the stage
    def build(self, title, line, names, shorts, kinds, start=0, foot=36):
        """kinds: which planet everybody has; start: who is under the crown when it begins."""
        app = self.app
        self.turn += 1                           # a new key: nothing on the phone goes on from an earlier draw
        self.big = max(0.85, min(1.6, app.letter_size()))
        g = self.measure(len(names), foot)
        self.sky = ft.Container(ft.Image(src="draw_sky.jpg", fit=ft.BoxFit.COVER), left=0, top=0, right=0, bottom=0, scale=1.05, rotate=0,
                                animate_scale=go(26, CURVE.EASE_IN_OUT), animate_rotation=go(26, CURVE.EASE_IN_OUT))
        far = max(math.hypot(g.cx, g.H - g.cy), math.hypot(g.W - g.cx, g.cy)) * 1.1
        self.flying = [self.at(g.cx, g.cy, far, far, self.picture("draw_stars.webp", far), scale=0.3, opacity=0, rotate=k * 1.3, animate_scale=NOW, animate_opacity=NOW) for k in (0, 1)]
        size = g.R * 2.95
        self.galaxy = self.at(g.cx, g.cy, size, size, self.picture("draw_galaxy.webp", size), rotate=0, scale=0.05, animate_rotation=NOW, animate_scale=go(1.5))
        self.turned, self.turning = (0.0, time.monotonic()), 0.0
        ring = 2 * g.R
        self.orbit = self.at(g.cx, g.cy, ring, ring, border=ft.Border.all(1.4, ft.Colors.with_opacity(0.45, GOLD)), border_radius=g.R, scale=0, animate_scale=go(1.2))
        self.planets = [self._planet(name, kinds[k], -2 * math.pi * (k - start) / len(names)) for k, name in enumerate(names)]
        self.ring = self.planets[start:] + self.planets[:start]  # from the crown on, in the order in which they pass it
        self.arms = ft.Stack([p.arm for p in self.planets], left=g.cx - g.R - g.ball / 2, top=g.cy - g.R - g.ball / 2, width=ring + g.ball, height=ring + g.ball)
        self.disc = self.at(g.cx, g.cy, 2 * g.disc, 2 * g.disc, border_radius=g.disc, scale=0, animate_scale=go(0.5, CURVE.EASE_OUT_BACK),
                            gradient=ft.RadialGradient(colors=["#F20A0616", "#EB0A0616", "#8C0A0616", "#000A0616"], stops=[0, 0.62, 0.86, 1.0], center=ft.Alignment(0, 0), radius=0.5))
        # a window with a gold frame: the names run through it, and the one in the middle is under the crown
        g.wide = 2 * g.disc * 0.92
        self.window = ft.Stack([], width=g.wide, height=2 * g.name_row, clip_behavior=ft.ClipBehavior.HARD_EDGE)
        shade = [ft.Container(left=0, right=0, top=top, height=g.name_row * 0.55, gradient=ft.LinearGradient(colors=["#F20A0616", "#000A0616"], begin=ft.Alignment(0, a), end=ft.Alignment(0, -a)))
                 for top, a in ((0, -1), (g.name_row * 1.45, 1))]
        band = ft.Container(left=0, right=0, top=g.name_row * 0.5, height=g.name_row, bgcolor=ft.Colors.with_opacity(0.13, GOLD),
                            border=ft.Border(top=ft.BorderSide(1.2, ft.Colors.with_opacity(0.8, GOLD)), bottom=ft.BorderSide(1.2, ft.Colors.with_opacity(0.8, GOLD))))
        self.reel = self.at(g.cx, g.cy, g.wide + 5, 2 * g.name_row + 5, ft.Stack([band, self.window] + shade), scale=0, animate_scale=go(0.35, CURVE.EASE_OUT_BACK), border_radius=18, clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
                            bgcolor=ft.Colors.with_opacity(0.90, "#0A0616"), border=ft.Border.all(2.5, GOLD))
        self.count = self.at(g.cx, g.cy, 160, 120, ft.Row([self.text("", min(92, g.disc * 0.95), GOLD, ft.FontWeight.W_900)], alignment=ft.MainAxisAlignment.CENTER), scale=0, animate_scale=NOW)
        self.mark = self.at(g.cx, g.cy - g.R, g.ball + 12, g.ball + 12, border=ft.Border.all(2.4, GOLD), border_radius=(g.ball + 12) / 2, scale=0, animate_scale=go(0.4, CURVE.EASE_OUT_BACK))
        self.crown = self.at(g.cx, g.cy - g.R - g.ball / 2 - 24, 42, 47.7, self.picture("draw_crown.webp", 42, 47.7), offset=ft.Offset(0, -3), animate_offset=go(0.7, CURVE.BOUNCE_OUT), scale=0, animate_scale=go(0.25))
        # over everything: the one that was drawn
        self.shade = ft.Container(left=0, top=0, right=0, bottom=0, bgcolor=ft.Colors.with_opacity(0.62, NIGHT), opacity=0, animate_opacity=go(0.25), visible=True, ignore_interactions=True)
        self.rays = self.at(g.cx, g.by, g.R * 2.9, g.R * 2.9, self.picture("draw_rays.webp", g.R * 2.9), scale=0, rotate=0, animate_scale=go(0.35), animate_rotation=NOW)
        self.burst = self.at(g.cx, g.by, g.R * 3.1, g.R * 3.1, self.picture("draw_burst.webp", g.R * 3.1), scale=0, opacity=0, animate_scale=NOW, animate_opacity=NOW)
        self.star = self.at(g.cx, g.by, g.big, g.big, None, scale=0, offset=ft.Offset(0, 0), animate_scale=NOW, animate_offset=NOW)
        self.said = [self.text("", 34, weight=ft.FontWeight.W_900, text_align=ft.TextAlign.CENTER), self.text("", 17, GOLD, text_align=ft.TextAlign.CENTER), self.text("", 14, "#F1EAFB", ft.FontWeight.W_600, text_align=ft.TextAlign.CENTER)]
        said = min(2 * g.cx - 8, max(300.0, g.R * 2.7))
        self.words = ft.Container(ft.Column(self.said, spacing=1, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH), left=g.cx - said / 2, width=said,
                                  top=g.by + g.big / 2 + 6, scale=0, animate_scale=go(0.4, CURVE.EASE_OUT_BACK), ignore_interactions=True)
        # the words at the top
        self.ask = [self.text(f"{len(names)} names are in", 20, text_align=ft.TextAlign.CENTER), self.text("", 14, GOLD, ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER)]
        self.sound = app.round_button(ft.Icons.VOLUME_UP_ROUNDED if app.sound_on() else ft.Icons.VOLUME_OFF_ROUNDED, self.toggle_sound, "Sound on or off", GOLD)
        head = ft.Container(ft.Row([ft.Column([self.text(line, 12, GOLD, ft.FontWeight.W_600), self.text(title, 20)], spacing=0, tight=True, expand=True), self.sound], spacing=10),
                            left=g.hx, top=g.head, width=g.hw)
        ask = ft.Container(ft.Column(self.ask, spacing=0, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH), left=g.hx, top=g.ask, width=g.hw)
        self.skipper = ft.Container(ft.Row([ft.Icon(ft.Icons.FAST_FORWARD_ROUNDED, size=16, color=SOFT), ft.Text("Skip to the result", size=13 / self.big, color=SOFT, weight=ft.FontWeight.BOLD)], spacing=6, alignment=ft.MainAxisAlignment.CENTER),
                                    left=g.lx + g.lw / 2 - 95, top=g.skip + (foot - 36) / 2, width=190, height=34, border_radius=17, bgcolor=ft.Colors.with_opacity(0.35, ft.Colors.BLACK), on_click=self.on_skip, ink=True)
        self.asked = ask
        self.root = ft.Stack([
            self.sky, *self.flying, self.galaxy, self.orbit, self.arms, self.disc, self.reel, self.count, self.mark, self.crown,
            self._list(names, shorts), head, ask, self.shade, self.rays, self.star, self.burst, self.words, self.skipper], expand=True, key=f"draw{self.turn}")
        return self.root

    def _planet(self, name, kind, angle):
        """A planet at the end of an arm that turns around the middle. The name on it turns back, so it stays upright."""
        g = self.g
        size = g.ball
        words = short_name(name) if size >= 50 else letters(name)
        label = ft.Container(ft.Text(words, size=fits(words, size * 0.80, 13.5 if size >= 50 else size * 0.36, 7.5, self.big), color="white", weight=ft.FontWeight.W_900, no_wrap=True, text_align=ft.TextAlign.CENTER),
                             bgcolor=ft.Colors.with_opacity(0.50, "#0A0616"), border_radius=9, padding=ft.Padding(left=4, right=4, top=0, bottom=1))
        ball = ft.Container(ft.Stack([self.picture(f"draw_planet_{kind:02d}.webp", size), ft.Container(label, width=size, height=size, alignment=ft.Alignment(0, 0))], width=size, height=size),
                            left=g.R, top=0, width=size, height=size, rotate=-angle, animate_rotation=NOW, scale=0, animate_scale=go(0.6, CURVE.EASE_OUT_BACK),
                            offset=ft.Offset(0, g.R / size), animate_offset=NOW, opacity=1, animate_opacity=go(0.3))
        arm = ft.Container(ft.Stack([ball]), left=0, top=0, width=2 * g.R + size, height=2 * g.R + size, rotate=angle, animate_rotation=NOW)
        return SimpleNamespace(name=name, kind=kind, angle=angle, ball=ball, arm=arm)

    def _list(self, names, shorts):
        """The order, with an empty place for everybody."""
        g = self.g
        self.slots = []
        two = g.cols == 2
        g.small = 26 if two else 21
        badge, gap = 22 if two else 19, 5 if two else 4
        for k in range(len(names)):
            col, row = k % g.cols, k // g.cols
            x, y = 8 + col * (g.cell + 6), 8 + row * g.row
            planet = ft.Container(width=g.small, height=g.small)
            name = ft.Text("", size=(13 if two else 11.5) / self.big, color="white", weight=ft.FontWeight.BOLD, expand=True, max_lines=1, no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS)
            tail = ft.Container(ft.Text(shorts[k], size=10.5 / self.big, color=SOFT, no_wrap=True) if two and shorts[k] else None)
            box = ft.Container(ft.Row([
                ft.Container(ft.Text(str(k + 1), size=(11 if two else 9.5) / self.big, color=GOLD, weight=ft.FontWeight.W_800), width=badge, height=badge, border_radius=badge / 2, alignment=ft.Alignment(0, 0), border=ft.Border.all(1.2, ft.Colors.with_opacity(0.7, GOLD))),
                planet, name, tail], spacing=gap),
                left=x, top=y, width=g.cell, height=g.row - 5, border_radius=10, padding=ft.Padding(left=gap, right=gap + 1, top=0, bottom=0), bgcolor=ft.Colors.with_opacity(0.07, ft.Colors.WHITE), scale=1, animate_scale=go(0.3, CURVE.EASE_OUT_BACK))
            self.slots.append(SimpleNamespace(box=box, planet=planet, name=name, tail=tail, x=g.lx + x + badge + 2 * gap + g.small / 2, y=y + (g.row - 5) / 2, row=row))
        high = g.shown * g.row + 11
        rows = math.ceil(len(names) / g.cols)
        self.sheet = ft.Container(ft.Stack([s.box for s in self.slots], width=g.lw, height=rows * g.row + 16), left=0, top=0, width=g.lw, height=rows * g.row + 16, offset=ft.Offset(0, 0), animate_offset=go(0.4))
        self.scrolled = 0
        self.panel = ft.Container(ft.Stack([self.sheet], clip_behavior=ft.ClipBehavior.HARD_EDGE), left=g.lx, top=g.list_top, width=g.lw, height=high, border_radius=16, clip_behavior=ft.ClipBehavior.HARD_EDGE,
                                  bgcolor=ft.Colors.with_opacity(0.66, NIGHT), border=ft.Border.all(1, ft.Colors.with_opacity(0.45, "#8E6BFF")))
        return self.panel

    # ---------------------------------------------------------------- the sky moves
    async def fly(self):
        """Stars that come towards you; faster while the ring turns."""
        k = 0
        try:
            while self.alive:
                layer, fast = self.flying[k % 2], self.fast
                seconds = 1.5 if fast else 5.0
                layer.animate_scale = layer.animate_opacity = NOW
                layer.scale, layer.opacity = 0.30, 0
                self.show(layer)
                await asyncio.sleep(0.06)
                layer.animate_scale, layer.scale = go(seconds, CURVE.EASE_IN), 2.3
                layer.animate_opacity, layer.opacity = go(seconds * 0.35), 1
                self.show(layer)
                k += 1
                end = time.monotonic() + seconds * 0.55
                while self.alive and time.monotonic() < end and self.fast == fast:
                    await asyncio.sleep(0.1)
        except Exception:
            pass

    def turn_galaxy(self, more, seconds, curve=CURVE.DECELERATE):
        """Turns it on from where it is now."""
        if self.still:
            return
        angle, since = self.turned
        now = time.monotonic()
        angle += self.turning * (now - since)
        self.galaxy.animate_rotation, self.galaxy.rotate = go(seconds, curve), angle + more
        self.turned, self.turning = (angle, now), more / seconds if curve == CURVE.LINEAR else 0.0
        if curve != CURVE.LINEAR:
            self.turned = (angle + more, now + seconds)

    def drift(self):
        if self.app.motion():
            self.turn_galaxy(0.075 * 90, 90, CURVE.LINEAR)

    # ---------------------------------------------------------------- it begins
    async def open(self, title, line, names, shorts, kinds, count):
        """The planets come out of the galaxy, 3, 2, 1. count None: the planets only, and quickly."""
        self.close_quietly()
        self.alive, self.skip, self.fast, self.over, self.brief, self.guest, self.still = True, False, False, False, False, False, self.app.still()
        self.box.content = self.build(title, line, names, shorts, kinds)
        self.box.visible = True
        self.app.opened()
        await asyncio.sleep(0.30)
        if self.app.motion() and not self.still:
            self.later(self.fly())
            self.sky.scale, self.sky.rotate = 1.12, 0.03
        self.app.play("draw_count" if count else "draw_place")
        self.galaxy.scale, self.orbit.scale = 1, 1
        self.drift()
        n = len(self.planets)
        for k, p in enumerate(self.planets):  # one after the other; the phone does the waiting
            late = (1.55 if count else 0.8) * k / max(1, n - 1)
            p.ball.animate_scale, p.ball.scale = go(0.55 + late, CURVE.EASE_IN_OUT_CUBIC), 1
            p.ball.animate_offset, p.ball.offset = go(0.55 + late, CURVE.EASE_IN_OUT_BACK), ft.Offset(0, 0)
        if count:
            for number in "321":
                self.count.content.controls[0].value = number
                self.count.animate_scale, self.count.scale = NOW, 1.7
                self.show()
                await asyncio.sleep(0.06)
                self.count.animate_scale, self.count.scale = go(0.55), 0.9
                self.show(self.count)
                await self.wait(0.64)
            self.count.animate_scale, self.count.scale = go(0.15), 0
        else:
            self.show()
            await self.wait(1.3 if count is not None else 0.9)
        self.show()

    # ---------------------------------------------------------------- the draw
    async def live(self, title, line, names, labels, shorts, kinds, amount, given=None, clock=None, guest=False):
        """Draws the order in front of everybody. Returns the names in their order, or None when it was closed.
        given: the order is drawn already (numbers in names). clock: seconds since the show began, the same on all phones.
        guest: somebody who only looks on."""
        rng = random.SystemRandom()  # the phone's own source of chance: nobody can know or steer it
        n = len(names)
        pool = list(range(n))        # by number, because two members may have the same name
        order = []
        begins = timetable(names, given) if clock else None
        if clock:
            await self.gather(title, line, names, shorts, kinds, clock, guest)
        if not clock or self.alive and clock() < OPENING - 2.2:
            await self.open(title, line, names, shorts, kinds, True)
        elif self.alive:             # too late for 3, 2, 1
            await self.open(title, line, names, shorts, kinds, None)
        self.guest = guest
        if not self.alive:
            return None
        await self.app.start_music("draw_music")
        self.disc.scale, self.reel.scale, self.mark.scale = 1, 1, 1
        self.crown.offset, self.crown.scale = ft.Offset(0, 0), 1
        self._names([self.ring[0].name], self.ring[-1].name, self.ring[1 % n].name)
        self.show()
        if not clock:
            await self.wait(0.75)
        while pool and self.alive:
            place = len(order)
            who = given[place] if given else pool[0] if len(pool) == 1 else rng.choice(pool)   # decided now, from everybody who is still in
            if clock and not self.skip:
                await self.wait(begins[place] - clock())
            pool.remove(who)
            order.append(who)
            if self.skip:
                continue
            planet = self.planets[who]
            if clock and clock() > begins[place + 1] - 1.6:  # it was drawn before this phone came to it: at once to its place
                self.put_down(planet, place)
                continue
            pace = pace_of(place, n)
            self.ask[0].value = f"Who collects {nth(place + 1)}?" if pool else f"And {nth(place + 1)}, the last one"
            self.ask[1].value = labels[place]
            if pool:
                await self.spin(planet, pace)
            await self.come_forward(planet, place, labels[place], amount, big=place == 0 or not pool, hold=PACE[pace][2] if pool else 1.5)
            await self.take_place(planet, place)
        return [names[k] for k in order] if self.alive else None

    async def gather(self, title, line, names, shorts, kinds, clock, guest):
        """A few seconds before it begins: everybody is there, and counts along."""
        if clock() > -1.2:
            return
        self.close_quietly()
        self.alive, self.skip, self.still, self.guest = True, False, self.app.still(), guest
        self.box.content = self.build(title, line, names, shorts, kinds)
        self.box.visible = True
        self.app.opened()
        self.ask[0].value, self.ask[1].value = "Get ready!", "Everybody sees the same draw"
        self.skipper.visible = False
        self.show()
        await asyncio.sleep(0.2)
        self.galaxy.scale, self.orbit.scale = 1, 1
        self.drift()
        self.show()
        while self.alive and clock() < -0.35:
            await asyncio.sleep(0.08)

    def put_down(self, planet, place):
        """This place was drawn already: the planet stands there without a show."""
        self._fill(self.slots[place], planet)
        if planet in self.ring:
            steps = self.ring.index(planet)
            self.ring = self.ring[steps:] + self.ring[:steps]
            for k, p in enumerate(self.ring):
                p.angle = 2 * math.pi * k / len(self.ring)
            self.ring.remove(planet)
            self.arms.controls.remove(planet.arm)
            self._close_gap()
        self.show()

    def _names(self, passing, before, after):
        """The strip of names in the middle: it shows who is under the crown. passing: from the one that is there
        now to the one that stops there. Returns where the strip has to go."""
        g = self.g
        rows = [after] + passing[::-1] + [before]
        high, wide = g.name_row, g.wide
        strip = ft.Column([ft.Container(ft.Text(name, size=fits(name, wide * 0.88, high * 0.62, 12, self.big), color="white", weight=ft.FontWeight.W_900, max_lines=1, no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS),
                                        width=wide, height=high, alignment=ft.Alignment(0, 0), padding=ft.Padding(left=8, right=8, top=0, bottom=0)) for name in rows], spacing=0)
        start, end = ((-(r * high) + high / 2) / (len(rows) * high) for r in (len(rows) - 2, 1))
        self.strips += 1        # a key of its own: otherwise the phone shows it for a moment where the last one stood
        self.strip = ft.Container(ft.Screenshot(strip), left=0, top=0, width=wide, height=len(rows) * high, offset=ft.Offset(0, start), animate_offset=NOW, key=f"names{self.strips}")
        self.window.controls = [self.strip]
        return end

    async def spin(self, planet, pace):
        """The ring turns and stops with this planet under the crown."""
        n = len(self.ring)
        steps = next(k for k, p in enumerate(self.ring) if p is planet)
        passes, seconds = spin_plan(n, steps, pace)
        end = self._names([self.ring[k % n].name for k in range(passes + 1)], self.ring[-1].name, self.ring[(passes + 1) % n].name)
        self.fast = True
        self.show(self.window, *self.ask)
        await asyncio.sleep(0.09)   # the strip has to be there before it can move
        early = seconds - PACE[pace][0]     # the sound is as long as a usual turn; its end has to meet the end of this one
        self.app.play(f"draw_spin_{pace}", wait=max(0.0, early), start=max(0.0, -early))
        if self.still:
            await self.step(passes, seconds, end)
        else:
            turn, wheel = 2 * math.pi * passes / n, go(seconds, CURVE.DECELERATE)
            for p in self.ring:
                p.angle += turn
                p.arm.animate_rotation, p.arm.rotate = wheel, p.angle
                p.ball.animate_rotation, p.ball.rotate = wheel, -p.angle
            self.strip.animate_offset, self.strip.offset = wheel, ft.Offset(0, end)
            self.turn_galaxy(4.2, seconds)
            self.show()
            await self.wait(seconds - 0.45)
            self.fast = False
            await self.wait(0.43)
        self.fast = False
        self.ring = self.ring[steps:] + self.ring[:steps]

    async def step(self, passes, seconds, end):
        """The same turn for a phone without animations: one planet further at every click."""
        n, began, done = len(self.ring), time.monotonic(), 0
        start, angles = self.strip.offset.y, [p.angle for p in self.ring]
        while done < passes and self.alive:
            left = 0.0 if self.skip else max(0.0, 1 - (time.monotonic() - began) / seconds)
            now = passes if left < 0.004 else int(passes * (1 - left * left) + 1e-6)
            if now != done:
                done = now
                for p, angle in zip(self.ring, angles):
                    p.angle = angle + 2 * math.pi * done / n
                    p.arm.animate_rotation = p.ball.animate_rotation = NOW
                    p.arm.rotate, p.ball.rotate = p.angle, -p.angle
                self.strip.offset = ft.Offset(0, start + (end - start) * done / passes)
                self.show(self.arms, self.strip)
            await asyncio.sleep(0.03)

    async def come_forward(self, planet, place, label, amount, big, hold):
        """This one it is: the planet comes to the front, with the name, light and confetti."""
        if not self.skip and self.alive:
            await self.forward(planet, [planet.name, f"collects {nth(place + 1)}", label + (f"  ·  {amount}" if amount else "")], "draw_hit_a" if big else "draw_hit_b")
            await self.wait(hold)

    async def forward(self, planet, words, sound, glory=True, crowned=False, first=False):
        """A planet comes to the front, out of the ring (first: out of the galaxy). glory: with light and confetti;
        crowned: the crown lands on it."""
        g = self.g
        size = g.big
        self.drift()
        self.app.play(sound)
        self.app.buzz()
        self.star.content = self.picture(f"draw_planet_{planet.kind:02d}.webp", size)
        self.star.animate_scale = self.star.animate_offset = NOW
        self.star.scale, self.star.offset, self.star.opacity = (0.05, ft.Offset(0, 0), 1) if first else (g.ball / size, ft.Offset(0, (g.cy - g.R - g.by) / size), 1)
        planet.ball.animate_scale, planet.ball.scale = NOW, 0
        if glory and not crowned:
            self.crown.scale = 1.35
        self.burst.animate_scale = self.burst.animate_opacity = self.rays.animate_rotation = NOW
        self.burst.scale, self.burst.opacity, self.rays.rotate = 0.15, 0 if self.still or not glory else 1, 0
        for text, line, most, least in zip(self.said, words, (38, 17, 14), (15, 11, 10)):
            text.value, text.size = line, fits(line, (self.words.width or 300) * 0.92, most, least, self.big)
        self.show()
        await asyncio.sleep(0.07)
        self.star.animate_scale, self.star.scale = go(0.45, CURVE.EASE_OUT_BACK), 1
        self.star.animate_offset, self.star.offset = go(0.40), ft.Offset(0, 0)
        self.shade.opacity, self.rays.scale, self.words.scale, self.reel.scale = 1, 1 if glory else 0, 1, 0
        if self.still:
            self.burst.scale, self.burst.opacity = 1, 1 if glory else 0
        else:
            self.rays.animate_rotation, self.rays.rotate = go(7, CURVE.LINEAR), 1.1
            self.burst.animate_scale, self.burst.scale = go(1.3, CURVE.EASE_OUT_CIRC), 1.15
            self.burst.animate_opacity, self.burst.opacity = go(1.5, CURVE.EASE_IN_CUBIC), 0
        if crowned:
            self.wear_crown()
        else:
            self.crown.scale = 1
        self.behind_words(True)
        self.show()
        await self.wait(0.35)

    def behind_words(self, words_are_there):
        """The planets of the ring that would stand right behind the words step back while the words are there."""
        g, y, lines = self.g, self.words.top, []
        for text in self.said:
            size = text.size * self.big
            if text.value:
                lines.append((width_of(text.value) * size / 2, y, y + size * 1.2))
                y += size * 1.2 + 1
        for p in self.planets:
            x, down, r = abs(g.R * math.sin(p.angle)), g.cy - g.R * math.cos(p.angle), g.ball / 2 * (p.ball.scale or 1)
            p.ball.opacity = 0.0 if words_are_there and any(x - r < half and top - r < down < bottom + r for half, top, bottom in lines) else 1

    async def take_place(self, planet, place):
        """The planet goes to its place in the order; the others close the gap."""
        slot = self.slots[place]
        self._fill(slot, planet)
        if self.skip or not self.alive:
            return
        g = self.g
        first = max(0, min(slot.row - g.shown + 1, math.ceil(g.n / g.cols) - g.shown))
        if first > self.scrolled:
            self.scrolled = first
            self.sheet.offset = ft.Offset(0, -first * g.row / self.sheet.height)
        x, y = slot.x, g.list_top + slot.y - self.scrolled * g.row
        self.star.animate_scale, self.star.scale = go(0.36, CURVE.EASE_IN_OUT), g.small / g.big
        self.star.animate_offset, self.star.offset = go(0.36, CURVE.EASE_IN_CUBIC), ft.Offset((x - g.cx) / g.big, (y - g.by) / g.big)
        self.shade.opacity, self.rays.scale, self.words.scale = 0, 0, 0
        self.behind_words(False)
        if self.still:
            self.burst.opacity = 0
        slot.planet.content, picture = None, slot.planet.content
        slot.box.scale = 1.06
        if planet in self.ring:
            self.ring.remove(planet)
            self.arms.controls.remove(planet.arm)
            self._close_gap()
        self.reel.scale = 1 if self.ring else 0
        self.show()
        await self.wait(0.34)
        slot.planet.content, slot.box.scale = picture, 1
        self.star.animate_scale, self.star.scale = NOW, 0
        self.app.play("draw_place")
        self.show()
        await self.wait(0.22)

    def _fill(self, slot, planet):
        slot.name.value = planet.name if self.g.cols == 2 else short_name(planet.name)
        slot.planet.content = self.picture(f"draw_planet_{planet.kind:02d}.webp", self.g.small)
        slot.box.bgcolor = ft.Colors.with_opacity(0.20, GOLD)

    def _close_gap(self):
        """The next planet moves up under the crown, and all of them stand evenly again (and larger, when there is room)."""
        n, g = len(self.ring), self.g
        if not n:
            return
        larger = self._ball(g.R, n) / g.ball
        for k, p in enumerate(self.ring):
            p.angle += (k + 1) * 2 * math.pi / (n + 1) - k * 2 * math.pi / n
            p.arm.animate_rotation, p.arm.rotate = go(0.5, CURVE.EASE_IN_OUT_CUBIC), p.angle
            p.ball.animate_rotation, p.ball.rotate = go(0.5, CURVE.EASE_IN_OUT_CUBIC), -p.angle
            p.ball.animate_scale, p.ball.scale = go(0.5), larger
        self.mark.scale = larger
        self._names([self.ring[0].name], self.ring[-1].name, self.ring[1 % n].name)

    async def agreed(self, title, line, names, labels, shorts, kinds):
        """The admin typed the order: the planets go to their places one after the other."""
        await self.open(title, line, names, shorts, kinds, False)
        await self.app.start_music("draw_music")
        self.ask[0].value = "The order you agreed"
        quick = min(0.55, 7.0 / max(1, len(names)))
        for place, planet in enumerate(list(self.planets)):
            if self.skip or not self.alive:
                self._fill(self.slots[place], planet)
                continue
            self.ask[1].value = f"{nth(place + 1)}: {planet.name}, {labels[place]}" if labels[place] else f"{nth(place + 1)}: {planet.name}"
            g = self.g
            self.star.content = self.picture(f"draw_planet_{planet.kind:02d}.webp", g.big)
            self.star.animate_scale = self.star.animate_offset = NOW
            self.star.scale, self.star.offset = g.ball / g.big, ft.Offset(0, (g.cy - g.R - g.by) / g.big)
            planet.ball.animate_scale, planet.ball.scale = NOW, 0
            self.show()
            await asyncio.sleep(0.06)
            await self.take_place(planet, place)
            await self.wait(max(0.0, quick - 0.3))
        await self.wait(0.5)

    # ---------------------------------------------------------------- from one round to the next
    def wear_crown(self):
        """The crown comes down from above the ring and lands on the planet that stands in front."""
        g = self.g
        self.crown.content.src = "draw_crown_worn.webp"  # without its tip
        self.crown.animate_offset, self.crown.offset = go(0.8, CURVE.BOUNCE_OUT), ft.Offset(0, ((g.by - 0.459 * g.big) - (g.cy - g.R - g.ball / 2 - 24)) / 47.7)
        self.crown.scale = 0.56 * g.big / 42

    def light(self, place, mark=None, now=False):
        """How a round stands in the list: over ("ok"), skipped ("skip"), running now, or still to come."""
        box, tail = self.slots[place].box, self.slots[place].tail
        if mark:
            tail.content = ft.Icon(ft.Icons.CHECK_CIRCLE_ROUNDED if mark == "ok" else ft.Icons.SKIP_NEXT_ROUNDED, size=15, color="#5DE88C" if mark == "ok" else SOFT)
        box.bgcolor = ft.Colors.with_opacity(0.34, GOLD) if now else ft.Colors.with_opacity(0.09, ft.Colors.WHITE)
        box.border = ft.Border.all(1.4, GOLD if now else ft.Colors.TRANSPARENT)

    async def next_round(self, title, line, names, kinds, shorts, marks, now, was, then, asks, share=None, done=None, wait=0.3):
        """A round is over. Its planet goes back into the ring, the ring turns, and the crown lands on the next one.
        now: the place of the round that is over; marks: how every round stands (see light); was: the three lines
        about this one; then: the ones about the next, None after the last round; asks: two lines at the top for each."""
        self.close_quietly()
        self.alive, self.skip, self.fast, self.over, self.brief, self.still = True, False, False, False, True, self.app.still()
        self.box.content = self.build(title, line, names, shorts, kinds, now, foot=56)
        g, here, root, ok = self.g, self.planets[now], self.root.controls, marks[now] == "ok"
        for thing in (self.crown, self.asked):  # these two stay in front of the shade
            root.remove(thing)
            root.insert(root.index(self.burst), thing)
        for k, planet in enumerate(self.planets):
            self._fill(self.slots[k], planet)
            self.light(k, marks[k], k == now)
        self.scrolled = max(0, min(now // g.cols, math.ceil(g.n / g.cols) - g.shown))
        self.sheet.offset = ft.Offset(0, -self.scrolled * g.row / self.sheet.height)
        self.ask[0].value, self.ask[1].value = asks[0]
        self.skipper.content.controls[1].value = "Skip"
        self.box.visible = True
        self.app.opened()
        await asyncio.sleep(wait)                    # the phone gets the pictures ready
        if self.app.motion() and not self.still:
            self.later(self.fly())
            self.sky.scale, self.sky.rotate = 1.12, 0.03
        self.galaxy.scale, self.orbit.scale, self.disc.scale, self.crown.scale = 1, 1, 1, 1
        for p in self.planets:
            p.ball.animate_scale, p.ball.scale = go(0.8, CURVE.EASE_OUT_BACK), 1
            p.ball.animate_offset, p.ball.offset = go(0.8, CURVE.EASE_OUT_CUBIC), ft.Offset(0, 0)
        if not ok:
            self.crown.offset = ft.Offset(0, 0)
        await self.app.start_music("draw_music")
        await self.forward(here, was, "draw_hit_b" if ok else "draw_place", glory=ok, crowned=ok, first=True)
        await self.wait(1.7)
        if not self.alive:
            return
        # back into the ring
        self.star.animate_scale, self.star.scale = go(0.42, CURVE.EASE_IN_OUT), g.ball / g.big
        self.star.animate_offset, self.star.offset = go(0.42, CURVE.EASE_IN_OUT_CUBIC), ft.Offset(0, (g.cy - g.R - g.by) / g.big)
        self.crown.content.src = "draw_crown.webp"
        self.crown.animate_offset, self.crown.offset, self.crown.scale = go(0.5, CURVE.EASE_IN_OUT_CUBIC), ft.Offset(0, 0), 1
        self.shade.opacity, self.rays.scale, self.words.scale, self.burst.opacity = 0, 0, 0, 0
        self.behind_words(False)
        self.reel.scale = self.mark.scale = 1
        self.light(now, marks[now])
        self.ask[0].value, self.ask[1].value = asks[1]
        next_one = self.ring[1 if then else 0]
        self._names([here.name], self.ring[-1].name, self.ring[1 % g.n].name)
        self.show()
        await self.wait(0.42)
        here.ball.animate_scale, here.ball.scale = NOW, 1
        self.star.animate_scale, self.star.scale = NOW, 0
        self.show(self.arms, self.star)
        await self.wait(0.12)
        if not self.alive:
            return
        if not self.skip:
            await self.spin(next_one, "b")
        elif then:                                   # in a hurry: one place further, and that's it
            for p in self.ring:
                p.angle += 2 * math.pi / g.n
                p.arm.animate_rotation = p.ball.animate_rotation = go(0.4, CURVE.EASE_IN_OUT_CUBIC)
                p.arm.rotate, p.ball.rotate = p.angle, -p.angle
            self.ring = self.ring[1:] + self.ring[:1]
        if not self.alive or not then:
            return
        # the next one
        self.skip = self.fast = False
        self.ask[0].value, self.ask[1].value = asks[2]
        self.light(now + 1, None, True)
        self.mark.scale = 0
        await self.forward(next_one, then, "draw_hit_a", crowned=True)
        if not self.alive:
            return
        buttons = [(t, i, f, c) for t, i, f, c in (("Share picture", ft.Icons.IOS_SHARE_ROUNDED, share, "#8E24AA"), ("Done", ft.Icons.CHECK_ROUNDED, done, "#2E8B57")) if f]
        feet = ft.Container(ft.Row([self.app.wide_button(t, i, c, f, expand=True) for t, i, f, c in buttons], spacing=10), left=g.lx, top=g.skip, width=g.lw, height=52, opacity=0, animate_opacity=go(0.4))
        root[root.index(self.skipper)] = feet
        self.over = True
        self.shade.opacity = 0.5                     # the list with all the rounds can be read again
        if not self.still:
            self.rays.animate_rotation, self.rays.rotate = go(90, CURVE.LINEAR), 14
        self.show()
        await asyncio.sleep(0.07)
        feet.opacity = 1
        self.show(feet)
        if self.still:
            self.later(self._settle())

    async def _settle(self):
        """Confetti that cannot fall would stay in front of the words."""
        await asyncio.sleep(1.2)
        if self.alive:
            self.burst.opacity = 0
            self.show(self.burst)

    # ---------------------------------------------------------------- the result
    async def result(self, title, line, names, labels, shorts, amount, share=None, again=None, done=None, heading="The order is set", marks=None):
        """The whole order on one page, with a party around it. marks: how every round stands, when the cycle is over."""
        if not self.alive:
            return
        app, g = self.app, self.g
        self.skip = self.fast = False
        kinds = {}
        for p in self.planets:
            kinds.setdefault(p.name, []).append(p.kind)
        W, H = g.W, g.H
        top, bottom = app.insets()
        top = max(top, 8.0)
        wide = min(W - 24, 560.0)
        if self.big > 1.12 or wide < 325:                # large letters or a small phone: the names need the room
            labels = shorts
        rows = []
        medals = {0: ("#FFD54F", "#4A2B00"), 1: ("#DDE3EC", "#2B3340"), 2: ("#E6A15C", "#3F2204")}
        for k, name in enumerate(names):
            disc, ink = medals.get(k, ("#33244F", "#E9DDFB"))
            kind = kinds[name].pop(0) if kinds.get(name) else k % PLANETS
            badge = ft.Container(ft.Text(str(k + 1), size=14 / self.big, color=ink, weight=ft.FontWeight.W_900), width=32, height=32, border_radius=16, alignment=ft.Alignment(0, 0), bgcolor=disc)
            if marks:
                badge = ft.Icon(ft.Icons.CHECK_CIRCLE_ROUNDED, color="#5DE88C", size=30) if marks[k] == "ok" else ft.Icon(ft.Icons.SKIP_NEXT_ROUNDED, color=SOFT, size=30)
            rows.append(ft.Container(ft.Row([
                badge,
                self.picture(f"draw_planet_{kind:02d}.webp", 34),
                ft.Text(name, size=16 * min(1.0, 1.2 / self.big), color="white", weight=ft.FontWeight.W_800, expand=True, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                ft.Text(labels[k], size=13 * min(1.0, 1.15 / self.big), color=GOLD if (k == 0 if marks is None else marks[k] == "ok") else SOFT, weight=ft.FontWeight.BOLD)], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                height=50, padding=ft.Padding(left=10, right=14, top=0, bottom=0), border_radius=14, bgcolor=ft.Colors.with_opacity(0.16, GOLD) if k == 0 and marks is None else None,
                offset=ft.Offset(1.1, 0), animate_offset=go(0.45 + 0.09 * min(k, 11), CURVE.EASE_OUT_CUBIC)))
        buttons = []
        if share:
            buttons.append(app.gold_button("Share the order" if marks is None else "Share it with the group", ft.Icons.IOS_SHARE_ROUNDED, share))
        quiet = [(t, i, f) for t, i, f in (("Draw again", ft.Icons.REPLAY_ROUNDED, again), ("Done", ft.Icons.CHECK_ROUNDED, done)) if f]
        buttons.append(ft.Row([ft.Container(ft.Row([ft.Icon(i, size=18, color="white"), ft.Text(t, size=14, color="white", weight=ft.FontWeight.BOLD)], spacing=6, alignment=ft.MainAxisAlignment.CENTER),
                                            height=46, border_radius=23, expand=True, on_click=f, ink=True, bgcolor="#2E8B57" if t == "Done" else ft.Colors.with_opacity(0.55, "#5B2A9A"),
                                            border=ft.Border.all(1, ft.Colors.with_opacity(0.45, ft.Colors.WHITE))) for t, i, f in quiet], spacing=10))
        crown = ft.Container(self.picture("draw_crown_worn.webp", 62, 70.4), scale=0, animate_scale=go(0.9, CURVE.ELASTIC_OUT))
        rays = self.at(31, 33, 420, 420, self.picture("draw_rays.webp", 420), scale=0, rotate=0, animate_scale=go(0.8), animate_rotation=go(60, CURVE.LINEAR))
        top_piece = ft.Stack([rays, crown], width=62, height=58, clip_behavior=ft.ClipBehavior.NONE)
        heading = [ft.Text(heading, size=fits(heading, wide * 0.9, 27, 18, self.big), color="white", weight=ft.FontWeight.W_900, text_align=ft.TextAlign.CENTER, style=app.ON_SKY),
                   ft.Text(title, size=16 / self.big, color=GOLD, weight=ft.FontWeight.W_800, text_align=ft.TextAlign.CENTER, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS, style=app.ON_SKY),
                   ft.Text(line + (f"\nEach one collects {amount}" if amount else ""), size=12.5 / self.big, color="#F1EAFB", text_align=ft.TextAlign.CENTER, style=app.ON_SKY)]
        card = ft.Container(ft.ListView(rows, spacing=2, padding=8, expand=True), expand=True, border_radius=20, clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
                            bgcolor=ft.Colors.with_opacity(0.74, NIGHT), border=ft.Border.all(1, ft.Colors.with_opacity(0.55, "#8E6BFF")))
        if g.lying:
            left = ft.Column([top_piece] + heading + [ft.Container(height=8)] + buttons, spacing=4, horizontal_alignment=ft.CrossAxisAlignment.CENTER, alignment=ft.MainAxisAlignment.CENTER, expand=2, scroll=ft.ScrollMode.HIDDEN)
            page = ft.Row([left, ft.Container(card, expand=3)], spacing=18, vertical_alignment=ft.CrossAxisAlignment.STRETCH)
        else:
            tall = min(len(rows) * 52 + 16, H)           # a short list needs no long card
            page = ft.Column([ft.Container(ft.Column([top_piece] + heading, spacing=2, tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER), alignment=ft.Alignment(0, 0)),
                              ft.Container(card, height=tall) if tall < H - top - bottom - 330 else card] + buttons, spacing=12, horizontal_alignment=ft.CrossAxisAlignment.STRETCH, alignment=ft.MainAxisAlignment.CENTER)
        front = ft.Container(page, left=(W - (W - 24 if g.lying else wide)) / 2, width=W - 24 if g.lying else wide, top=top + 6, bottom=bottom + 14)
        wide_c = max(W * 1.04, 430.0)
        fall = [ft.Container(self.picture(f"draw_confetti_{n}.webp", wide_c, wide_c * 1194 / 860), left=(W - wide_c) / 2, top=0, width=wide_c, height=wide_c * 1194 / 860, offset=ft.Offset(0, -1.02), animate_offset=NOW, ignore_interactions=True)  # the buttons answer while it falls
                for n in ("far", "near")]
        self.galaxy.animate_scale, self.galaxy.scale = go(1.6, CURVE.EASE_IN_OUT), 1.5
        # (the same Stack as before, so that the sky and the galaxy just go on)
        self.over = True
        self.root.controls = [self.sky, *self.flying, self.galaxy, ft.Container(left=0, top=0, right=0, bottom=0, bgcolor=ft.Colors.with_opacity(0.45, NIGHT)), fall[0], front, fall[1]]
        self.show()
        await asyncio.sleep(0.12)
        if not self.alive:
            return
        for r in rows:
            r.offset = ft.Offset(0, 0)
        crown.scale, rays.scale, rays.rotate = 1, 1, 9
        reach = max(1.0, H / (wide_c * 1194 / 860)) + 0.05
        if self.still:
            fall[0].offset = ft.Offset(0, 0)        # confetti that hangs in the air
        else:
            for layer, seconds in zip(fall, (6.5, 4.6)):
                layer.animate_offset, layer.offset = go(seconds, CURVE.LINEAR), ft.Offset(0, reach)
            self.later(self._party(fall[0], reach))
        self.show()
        app.buzz()
        await app.start_music("draw_final")

    async def _party(self, behind, reach):
        """The confetti behind the list falls a few times more, not for ever."""
        try:
            for _round in range(4):
                await asyncio.sleep(6.8)
                if not self.alive:
                    return
                behind.animate_offset, behind.offset = NOW, ft.Offset(0, -1.02)
                self.show(behind)
                await asyncio.sleep(0.1)
                behind.animate_offset, behind.offset = go(6.5, CURVE.LINEAR), ft.Offset(0, reach)
                self.show(behind)
        except Exception:
            pass

    # ---------------------------------------------------------------- buttons, and the end
    def on_skip(self, e=None):
        self.skip = True

    def back(self):
        """The phone's back key. True: the show can be closed. A live draw always goes on to its end."""
        if self.brief:
            self.skip = True
        return self.over or self.guest

    async def toggle_sound(self, e=None):
        on = await self.app.toggle_sound()
        self.sound.content.icon = ft.Icons.VOLUME_UP_ROUNDED if on else ft.Icons.VOLUME_OFF_ROUNDED
        self.show(self.sound)

    def close_quietly(self):
        self.alive = False
        for t in self.tasks:
            t.cancel()
        self.tasks = []

    async def close(self):
        self.close_quietly()
        self.over = False
        self.box.visible, self.box.content = False, None
        await self.app.stop_music()
