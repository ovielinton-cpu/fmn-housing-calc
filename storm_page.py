"""Bill Storm on the screen: the bills that fly at your worlds, your cannon, and the windows before and after a game.

The rules are in bill_storm.py. Python only says where something flies to and how long it takes; the phone makes every
movement by itself, and it also knows best where a bill is at the moment you tap it: every bill takes its own taps. So
the game runs smoothly on small phones too, and a tap hits what you saw.

Nothing new is built while you play. Every bill is there from the beginning. One that isn't needed waits beyond the edge
of the screen, at the place where its next flight begins.

main.py loads this only when somebody wants to play.
"""
import asyncio
import json
import math
import random
import time
from types import SimpleNamespace

import flet as ft

import bill_storm as rules
from brand import APP_NAME, HUB

GOLD, SOFT, CYAN, RED, NIGHT = "#FFD54F", "#D9CFE6", "#6FE3FF", "#FF5252", "#05030D"
CURVE = ft.AnimationCurve
NOW = ft.Animation(1)
BOLD, BLACK_BOLD = ft.FontWeight.BOLD, ft.FontWeight.W_900
#        pictures (one for each that can be in the sky at once), how large the rock is, its part of the picture, height to width, where its middle is
LOOKS = {"bill": (("bill_a", "bill_b", "bill_d", "bill_a", "bill_b", "bill_d", "bill_a", "bill_b", "bill_d", "bill_a"), 22.0, 0.30, 1.90),
         "fast": (("bill_c",) * 5, 20.0, 0.30, 1.90),
         "big": (("big_a", "big_b", "big_a", "big_b"), 33.0, 0.32, 1.80),
         "debt": (("debt",), 62.0, 0.32, 1.55),
         "coin": (("coin",), 31.0, 0.42, 1.0),
         "gift": (("gift",), 31.0, 0.42, 1.0),
         "bomb": (("bomb",) * 5, 36.0, 0.42, 1.0)}
TAPS = {"bill": 96, "fast": 100, "big": 116, "debt": 156, "coin": 100, "gift": 100, "bomb": 66}  # how large the place is that takes your tap (a bomb: no larger than you see it)
PASSES = ("coin", "gift", "bomb")  # what only passes by
BOOM = {"bomb": "a", "bill_a": "a", "bill_b": "a", "bill_c": "b", "bill_d": "c", "big_a": "a", "big_b": "c", "debt": "a", "coin": "a", "gift": "b"}
SOUNDS = (("storm_music", 0.40), ("storm_shot_a", 0.60), ("storm_shot_b", 0.60), ("storm_shot_c", 0.60), ("storm_miss", 0.38), ("storm_crack", 0.60), ("storm_land", 0.90), ("storm_coin", 0.85), ("storm_gift", 0.90),
          ("storm_month", 0.80), ("storm_paid", 0.95), ("storm_over", 0.90), ("storm_bomb", 0.95))


def go(seconds, curve=CURVE.EASE_OUT_CUBIC):
    return ft.Animation(max(1, round(seconds * 1000)), curve)


def number(n):
    return f"{int(n):,}"


class BillStorm:
    """app: the parts of main.py this needs; box: the layer over the whole screen where it happens."""

    def __init__(self, app, box):
        self.app, self.box = app, box
        self.game = None
        self.alive = False       # the page of the game is open
        self.on = False          # a game is going on
        self.paused = False
        self.tasks = []
        self.build = 0
        self.closing = None
        self.to_share = None     # the result, when you want to share it
        self.window_now = ""     # which window is open: "first", "break" or "result"
        self.r = random.Random()

    # ---------------------------------------------------------------- small helpers
    def show(self, *controls):
        self.app.refresh(*controls)

    def later(self, work):
        self.tasks = [t for t in self.tasks if not t.done()]
        self.tasks.append(asyncio.create_task(work))

    @staticmethod
    def at(x, y, wide, high, content=None, **more):
        return ft.Container(content, left=x - wide / 2, top=y - high / 2, width=wide, height=high, ignore_interactions=True, **more)

    @staticmethod
    def picture(name, wide, high=None, **more):
        return ft.Image(src=f"storm_{name}.webp", width=wide, height=high or wide, fit=ft.BoxFit.FILL, gapless_playback=True, **more)

    def text(self, words, size, colour="white", weight=ft.FontWeight.W_800, **more):
        return ft.Text(words, size=size / self.big, color=colour, weight=weight, text_align=ft.TextAlign.CENTER, style=self.app.ON_SKY, **more)

    def clock(self):
        """The time of the game: it stands still in a pause."""
        return (self.stopped if self.paused else time.monotonic()) - self.lost_time

    # ---------------------------------------------------------------- the stage
    def lay_out(self):
        """Everything that is needed for a game, for this screen."""
        app, page = self.app, self.app.page
        W, H = float(page.width or 400), float(page.height or 800)
        top, bottom = app.insets()
        top = max(float(top), 8.0)
        self.big = max(0.85, min(1.7, app.letters()))
        k = self.k = max(0.82, min(1.35, min(W, H * 0.62, 540) / 400))
        tall = min(W * 0.25, H * 0.20) + bottom * 0.8
        self.g = SimpleNamespace(W=W, H=H, top=top, bottom=float(bottom), tall=tall, ground=rules.ground(W / 2, W, H, tall))
        self.pivot = (W / 2, self.g.ground - 20 * k)      # the barrel turns around this
        self.muzzle = 0.43 * 118 * k
        self.targets = [(x, y, r, key) for x, y, r, key in app.worlds() if y < self.g.ground - 40]
        self.pool = {kind: [self._flier(kind, name) for name in LOOKS[kind][0]] for kind in LOOKS}
        self.fliers = [f for kind in self.pool.values() for f in kind]
        # shots and what they do
        self.beams = [ft.Container(left=0, top=0, width=17 * k, height=10, opacity=0, ignore_interactions=True, border_radius=7 * k, animate_opacity=NOW, rotate=0,
                                   gradient=ft.LinearGradient(colors=["#0000C8FF", "#6018B4FF", "#F040E0FF", "#FFFFFFFF", "#F040E0FF", "#6018B4FF", "#0000C8FF"], stops=[0, 0.24, 0.38, 0.5, 0.62, 0.76, 1], begin=ft.Alignment(-1, 0), end=ft.Alignment(1, 0))) for _ in range(3)]
        self.bursts = {c: [self._burst(c) for _ in range(4)] for c in "abc"}
        self.turn = {"beam": 0, "a": 0, "b": 0, "c": 0, "shot": 0}
        self.sparks = [ft.Container(ft.Image(src="sparkle_cyan.png", width=54 * k, height=54 * k), left=-200, top=0, width=54 * k, height=54 * k, scale=0, animate_scale=NOW, ignore_interactions=True) for _ in range(2)]
        # your own planet, and the cannon on it
        side, foot = 118 * k, 112 * k
        self.barrel = self.at(*self.pivot, side, side, self.picture("barrel", side), rotate=0, animate_rotation=ft.Animation(70, CURVE.EASE_OUT))
        self.flash = self.at(*self.pivot, 60 * k, 60 * k, ft.Image(src="sparkle_cyan.png", width=60 * k, height=60 * k), scale=0, animate_scale=NOW)
        home = [ft.Container(self.picture("home", W, tall), left=0, top=H - tall, width=W, height=tall, ignore_interactions=True), self.barrel,
                self.at(W / 2, self.g.ground - 8 * k, foot, foot * 0.589, self.picture("base", foot, foot * 0.589)),
                self.at(W / 2, self.g.ground - 14 * k, 22 * k, 22 * k, ft.Image(src="logo_small.jpg", width=22 * k, height=22 * k, fit=ft.BoxFit.COVER, border_radius=6 * k)), self.flash]
        self.alarm = ft.Container(left=0, top=0, right=0, bottom=0, ignore_interactions=True, opacity=0, animate_opacity=NOW,
                                  gradient=ft.RadialGradient(colors=["#00FF1744", "#00FF1744", "#78FF1744"], stops=[0, 0.70, 1], center=ft.Alignment(0, 0), radius=1.15))
        self.alarmed = -9.0
        # what you read while you play
        self.shield_number = ft.Text("", size=18 / self.big, color="white", weight=BLACK_BOLD)
        self.shield_sign = ft.Icon(ft.Icons.SHIELD_ROUNDED, color=CYAN, size=21)
        self.shield_box = ft.Container(ft.Row([self.shield_sign, self.shield_number], spacing=5, tight=True), height=40, border_radius=20, padding=ft.Padding(left=11, right=14, top=0, bottom=0), bgcolor=ft.Colors.with_opacity(0.45, ft.Colors.BLACK),
                                       scale=1, animate_scale=ft.Animation(160, CURVE.EASE_OUT), ignore_interactions=True)
        self.points = self.text("0", 25, weight=BLACK_BOLD)
        self.month_line = self.text("", 12.5, GOLD, BOLD)
        numbers = ft.Container(ft.Column([self.points, self.month_line], spacing=-2, tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER), border_radius=20, padding=ft.Padding(left=17, right=17, top=1, bottom=5),
                               bgcolor=ft.Colors.with_opacity(0.45, ft.Colors.BLACK))  # (a world can stand behind them)
        pause = app.round_button(ft.Icons.PAUSE_ROUNDED, self.tap_pause, "Pause")
        self.head = ft.Container(ft.Row([ft.Container(ft.Row([self.shield_box], tight=True), width=96, alignment=ft.Alignment(-1, 0)), ft.Container(numbers, expand=True, ignore_interactions=True, alignment=ft.Alignment(0, -1)),
                                         ft.Container(ft.Row([pause], alignment=ft.MainAxisAlignment.END), width=96)], vertical_alignment=ft.CrossAxisAlignment.START),
                                 left=14, right=14, top=top + 6, opacity=0, animate_opacity=ft.Animation(400))
        self.sign, self.sub = self.text("", 34, weight=BLACK_BOLD), self.text("", 15, GOLD, BOLD)
        self.banner = ft.Container(ft.Column([self.sign, self.sub], spacing=0, tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER), left=10, right=10, top=H * 0.30, opacity=0, scale=0.8, ignore_interactions=True,
                                   animate_opacity=ft.Animation(260), animate_scale=ft.Animation(420, CURVE.EASE_OUT_BACK), alignment=ft.Alignment(0, 0))
        self.panel = ft.Container(left=0, top=0, right=0, bottom=0, visible=False, bgcolor=ft.Colors.with_opacity(0.55, NIGHT), alignment=ft.Alignment(0, 0), on_click=self.nothing)
        # (the things that fly have a sheet of their own: the rest isn't painted again with every step of theirs)
        field = ft.Screenshot(ft.Stack(self.fliers_first() + self.beams + [b.box for c in "abc" for b in self.bursts[c]] + self.sparks, width=W, height=H, clip_behavior=ft.ClipBehavior.HARD_EDGE))
        catcher = ft.GestureDetector(ft.Container(bgcolor=ft.Colors.with_opacity(0.004, ft.Colors.BLACK), width=W, height=H), left=0, top=0, width=W, height=H, on_tap_down=self.missed)
        self.build += 1
        # (The bills fly over the numbers and over the pause: a tap there is meant for them. No Container around them: it
        # would keep every tap for itself, also where there is no bill.)
        self.root = ft.Stack([catcher, self.head, field, *home, self.alarm, self.banner, self.panel], expand=True, key=f"storm{self.build}")

    def fliers_first(self):
        order = ["debt", "bomb", "big", "bill", "fast", "coin", "gift"]  # (a bill in front of a bomb takes the tap, but a debt behind it doesn't)
        return [f.box for kind in order for f in self.pool[kind]]

    async def nothing(self, e):
        """A tap beside the window does nothing (and hits nothing)."""

    def _flier(self, kind, name):
        """Something that can fly: its picture turns with the way it flies, the word under it doesn't."""
        _names, rock, part, high = LOOKS[kind]
        R, room = rock * self.k, TAPS[kind] * self.k
        wide = R / part if high > 1 else 2 * R
        tall = wide * high
        middle = 1 - 0.52 / high if high > 1 else 0.5
        f = SimpleNamespace(kind=kind, name=name, room=room, R=R, flies=False, left=1, way=None, to=None, sent=0.0, takes=1.0, start=None, goal=None, turn=0.0)
        f.pic = ft.Container(self.picture(name, wide, tall), left=room / 2 - wide / 2, top=room / 2 - tall * middle, width=wide, height=tall, ignore_interactions=True,
                             rotate=ft.Rotate(angle=0, alignment=ft.Alignment(0, 2 * middle - 1)), scale=1, animate_scale=ft.Animation(90, CURVE.EASE_OUT))
        f.word = ft.Text("", size=(15 if kind == "debt" else 12) / max(1.0, self.big / 1.15), color="white", weight=BOLD, max_lines=1, no_wrap=True, text_align=ft.TextAlign.CENTER)
        label = ft.Container(ft.Row([ft.Container(f.word, bgcolor=ft.Colors.with_opacity(0.62, ft.Colors.BLACK), border_radius=9, padding=ft.Padding(left=7, right=7, top=1, bottom=1))], alignment=ft.MainAxisAlignment.CENTER),
                             left=room / 2 - 90, width=180, top=room / 2 + R + (4 if high > 1 else 0) * self.k, ignore_interactions=True)
        parts = [f.pic]
        if kind == "coin":
            parts.append(ft.Container(ft.Text(self.app.sign(), size=25 * self.k / self.big / (1 + 0.36 * (len(self.app.sign()) - 1)), color="#6B3D00", weight=BLACK_BOLD, text_align=ft.TextAlign.CENTER, no_wrap=True), left=0, top=0, width=room, height=room, alignment=ft.Alignment(0, 0), ignore_interactions=True))
        hand = ft.GestureDetector(ft.Container(width=room, height=room, border_radius=room / 2, bgcolor=ft.Colors.with_opacity(0.004, ft.Colors.BLACK)), left=0, top=0, width=room, height=room, on_tap_down=self.hand(f))
        f.box = ft.Container(ft.Stack([*parts, label, hand], width=room, height=room, clip_behavior=ft.ClipBehavior.NONE), left=-900, top=-900, width=room, height=room, animate_position=NOW, on_animation_end=self.ended(f))
        self.park(f, first=True)
        return f

    def _burst(self, colour):
        """Fire, and over it the points, which rise out of it."""
        size, high = 150 * self.k, 30 * self.k
        b = SimpleNamespace(size=size, turn=0, words=self.text("", 18, GOLD, BLACK_BOLD, no_wrap=True))
        b.fire = ft.Container(self.picture(f"boom_{colour}", size), left=0, top=0, width=size, height=size, scale=0.2, opacity=0, animate_scale=NOW, animate_opacity=NOW)
        b.told = ft.Container(b.words, left=0, top=size / 2 - high / 2, width=size, height=high, alignment=ft.Alignment(0, 0), offset=ft.Offset(0, 0), opacity=0, animate_offset=NOW, animate_opacity=NOW)
        b.box = ft.Container(ft.Stack([b.fire, b.told], width=size, height=size, clip_behavior=ft.ClipBehavior.NONE), left=-900, top=0, width=size, height=size, ignore_interactions=True)
        return b

    # ---------------------------------------------------------------- flying
    def park(self, f, first=False):
        """It waits beyond the edge, where its next flight begins, and looks the right way already."""
        g = self.g
        f.flies, f.left = False, 1
        if f.kind in PASSES:
            f.start, f.to = rules.across(self.r, g.W, g.H, 0.15, 0.68) if f.kind == "bomb" else rules.across(self.r, g.W, g.H)
            f.goal = None
        else:
            x, y, goal = rules.way(self.r, self.targets, g.W, g.H, g.tall, f.kind)
            f.start, f.to, f.goal = (x, y), goal[:2], goal
            f.turn = math.atan2(f.to[1] - y, f.to[0] - x) - math.pi / 2
            if f.kind != "debt":  # (it looks at you all the time)
                f.pic.rotate = ft.Rotate(angle=f.turn, alignment=f.pic.rotate.alignment)
        f.pic.scale = 1
        f.box.animate_position = NOW
        f.box.left, f.box.top = f.start[0] - f.room / 2, f.start[1] - f.room / 2
        if not first:
            self.show(f.box)

    def launch(self, kind, word):
        """The next one comes. False: all of this kind are in the sky."""
        f = next((f for f in self.pool[kind] if not f.flies and self.clock() - f.sent > 0.4), None)
        if f is None:
            return False
        f.flies, f.left = True, self.game.shots(kind)
        far = math.hypot(f.to[0] - f.start[0], f.to[1] - f.start[1])
        f.takes = max(1.1, far / (self.game.speed(kind) * self.g.H) * self.r.uniform(0.93, 1.07))
        f.sent = self.clock()
        if kind == "debt":
            f.step = self.app.debt_step(self.game.month)
            word = self.app.money(f.step * f.left)
        f.word.value = word
        f.box.animate_position = ft.Animation(round(f.takes * 1000), CURVE.LINEAR)
        f.box.left, f.box.top = f.to[0] - f.room / 2, f.to[1] - f.room / 2
        self.show(f.box)
        return True

    def where(self, f):
        """About where it is now."""
        part = max(0.0, min(1.0, (self.clock() - f.sent) / f.takes))
        return f.start[0] + (f.to[0] - f.start[0]) * part, f.start[1] + (f.to[1] - f.start[1]) * part

    def ended(self, f):
        def on(e):
            ft.context.mark_update_called()
            # (its way back to the edge has an end too, and a pause)
            if f.flies and self.on and not self.paused and self.clock() - f.sent > f.takes * 0.75:
                self.arrived(f)
        return on

    def arrived(self, f):
        """It has landed: on one of your worlds, or on your planet."""
        x, y = f.to
        self.park(f)
        if f.kind in PASSES:
            return
        game = self.game
        lost = game.landed(f.kind)
        self.boom(x, y - (10 if f.goal[3] == "home" else 0) * self.k, "a", f"-{lost}" if lost else "", 1.9 if f.kind == "debt" else 1.15, RED)
        self.app.play("storm_land")
        self.app.buzz()
        self.shield_box.scale = 1.25
        self._red_edge()
        self.head_line()
        self.show(self.alarm, self.shield_box)
        self.later(self._calm_down())

    def _red_edge(self):
        if self.clock() - self.alarmed > 0.9:  # (never several times a second: flashes are bad for some eyes)
            self.alarmed = self.clock()
            self.alarm.animate_opacity, self.alarm.opacity = NOW, 1
            self.show(self.alarm)

    async def _calm_down(self):
        await asyncio.sleep(0.12)
        self.shield_box.scale = 1
        self.alarm.animate_opacity, self.alarm.opacity = go(0.55), 0
        self.show(self.alarm, self.shield_box)

    # ---------------------------------------------------------------- shooting
    def hand(self, f):
        def on(e):
            ft.context.mark_update_called()
            if not self.on or self.paused or not f.flies:
                return
            try:  # its middle, as you saw it when you tapped
                x, y = e.global_position.x - e.local_position.x + f.room / 2, e.global_position.y - e.local_position.y + f.room / 2
            except Exception:
                x, y = self.where(f)
            self.struck(f, x, y)
        return on

    def struck(self, f, x, y):
        game = self.game
        self.shoot(x, y)
        if f.kind == "coin":
            more = game.coin()
            self.app.play("storm_coin")
            self.boom(x, y, "a", "+1 shield" if more else "+25", 1.0, GOLD)
            self.park(f)
            if more:
                self.shield_box.scale = 1.25
                self.later(self._calm_down())
        elif f.kind == "bomb":
            lost = game.bomb()
            self.park(f)
            self.boom(x, y, "a", f"−{number(lost)}" if lost else "Boom!", 2.4, RED)
            self.app.play("storm_bomb")
            self.app.buzz()
            self._red_edge()
            self.later(self._calm_down())
            if game.bombs == 1:
                self.later(self.say("Boom!", "Never touch a bomb", 1.3))
        elif f.kind == "gift":
            self.park(f)
            self.boom(x, y, "b", "Bonus!", 1.2)
            self.app.play("storm_gift")
            self.later(self._pay_all())
        else:
            f.left -= 1
            points = game.hit(f.kind, f.left)
            if f.left > 0:  # a large one: a piece of it is gone
                if f.kind == "debt":
                    f.word.value = self.app.money(f.step * f.left)
                self.boom(x + self.r.uniform(-0.4, 0.4) * f.R, y + self.r.uniform(-0.4, 0.4) * f.R, "a", "", 0.55)
                self.app.play("storm_crack")
                self.later(self._shake(f))
            else:
                debt = f.kind == "debt"
                self.boom(x, y, BOOM[f.name], f"+{points}", {"bill": 1.0, "fast": 0.95, "big": 1.35, "debt": 2.3}[f.kind])
                self.park(f)
                if debt:
                    self.app.play("storm_paid")
                    self.app.buzz()
                    self.later(self.say("Debt paid!", f"+{points}", 1.6))
                else:
                    self.app.play("storm_shot_" + "abc"[self.turn["shot"] % 3])
                    self.turn["shot"] += 1
        self.head_line()

    async def _shake(self, f):
        f.pic.scale = 0.90
        self.show(f.box)
        await asyncio.sleep(0.09)
        f.pic.scale = 1
        self.show(f.pic)

    async def _pay_all(self):
        """The bonus pays every bill in the sky, one after the other."""
        out = [f for f in self.fliers if f.flies and f.kind in ("bill", "fast", "big")]
        self.game.gift([f.kind for f in out])
        self.game.taps -= 1  # (that tap has been counted)
        for f in out:
            if not self.alive or not f.flies:
                continue
            x, y = self.where(f)
            self.boom(x, y, BOOM[f.name], f"+{rules.POINTS[f.kind]}", 1.0)
            self.park(f)
            await asyncio.sleep(0.07)
        self.head_line()

    def missed(self, e):
        ft.context.mark_update_called()
        if not self.on or self.paused:
            return
        x, y = e.local_position.x, e.local_position.y
        if y > self.g.ground - 6:
            return  # (nobody shoots at the own planet)
        self.miss(x, y)

    def miss(self, x, y):
        self.game.missed()
        self.shoot(x, y)
        self.app.play("storm_miss")
        self.head_line()

    def shoot(self, x, y):
        """The cannon turns, and a ray of light goes there."""
        px, py = self.pivot
        angle = max(-1.45, min(1.45, math.atan2(x - px, max(1.0, py - y))))
        mx, my = px + math.sin(angle) * self.muzzle, py - math.cos(angle) * self.muzzle
        self.barrel.rotate = angle
        beam = self.beams[self.turn["beam"] % len(self.beams)]
        spark = self.sparks[self.turn["beam"] % len(self.sparks)]
        self.turn["beam"] += 1
        far = max(4.0, math.hypot(x - mx, y - my))
        beam.height, beam.left, beam.top = far, (mx + x) / 2 - beam.width / 2, (my + y) / 2 - far / 2
        beam.rotate = math.atan2(x - mx, my - y)
        beam.animate_opacity, beam.opacity = NOW, 1
        self.flash.left, self.flash.top = mx - self.flash.width / 2, my - self.flash.height / 2
        self.flash.animate_scale, self.flash.scale = NOW, 1
        spark.left, spark.top = x - spark.width / 2, y - spark.height / 2
        spark.animate_scale, spark.scale = NOW, 1
        self.show(self.barrel, beam, self.flash, spark)
        self.later(self._fade(beam, spark))

    async def _fade(self, beam, spark):
        await asyncio.sleep(0.07)
        beam.animate_opacity, beam.opacity = go(0.24, CURVE.EASE_IN_CUBIC), 0
        self.flash.animate_scale, self.flash.scale = go(0.18), 0
        spark.animate_scale, spark.scale = go(0.25), 0
        self.show(beam, self.flash, spark)

    def boom(self, x, y, colour, words="", large=1.0, ink=GOLD):
        b = self.bursts[colour][self.turn[colour] % len(self.bursts[colour])]
        self.turn[colour] += 1
        b.turn += 1
        b.words.value, b.words.color, b.words.size = words, ink, 18 * min(1.7, max(1.0, large ** 0.6)) / self.big
        b.box.left, b.box.top = x - b.size / 2, y - b.size / 2
        edge = 40 + 5.5 * len(words)
        b.told.left = min(max(x, edge), self.g.W - edge) - x  # (the points can be read at the edge of the screen too)
        b.fire.animate_scale, b.fire.scale, b.fire.animate_opacity, b.fire.opacity = NOW, 0.32 * large, NOW, 1
        b.told.animate_offset, b.told.offset, b.told.animate_opacity, b.told.opacity = NOW, ft.Offset(0, 0), NOW, 1 if words else 0
        self.show(b.box)
        self.later(self._burn_out(b, b.turn, large, bool(words)))

    async def _burn_out(self, b, turn, large, told):
        await asyncio.sleep(0.05)
        if b.turn == turn:
            b.fire.animate_scale, b.fire.scale = go(0.42, CURVE.EASE_OUT_CIRC), 1.12 * large
            b.told.animate_offset, b.told.offset = go(0.75), ft.Offset(0, -1.7)
            self.show(b.box)
        await asyncio.sleep(0.24)
        if b.turn == turn:
            b.fire.animate_opacity, b.fire.opacity = go(0.30), 0
            if told:
                b.told.animate_opacity, b.told.opacity = go(0.55, CURVE.EASE_IN_CUBIC), 0
            self.show(b.box)

    def head_line(self):
        """The numbers at the top."""
        game = self.game
        self.shield_number.value = str(game.shield)
        self.shield_sign.color = RED if game.shield <= 2 else CYAN
        self.points.value = number(game.score)
        self.month_line.value = rules.month_name(max(1, game.month)) + (f"  ×{game.times}" if game.times > 1 else "")
        self.show(self.head)

    async def say(self, words, below="", seconds=1.5):
        """Large words in the sky, for a moment."""
        self.said = getattr(self, "said", 0) + 1
        mine = self.said
        self.sign.value, self.sub.value = words, below
        self.sign.size = min(34.0, (self.g.W - 40) / max(1, len(words)) / 0.60) / self.big
        self.banner.opacity, self.banner.scale = 1, 1
        self.show(self.banner)
        await asyncio.sleep(seconds)
        if self.said == mine:
            self.banner.opacity, self.banner.scale = 0, 0.8
            self.show(self.banner)

    # ---------------------------------------------------------------- a game
    async def run(self):
        """From January on, month by month, until the shield is gone."""
        game = self.game
        try:
            while self.alive and not game.over:
                self.coming = game.next_month()
                self.head_line()
                self.app.play("storm_month")
                await self.say(rules.month_name(game.month), rules.month_words(game.month), 1.7)
                begun, saw = self.clock(), 0
                while self.alive and not game.over:
                    await asyncio.sleep(0.04)
                    if self.paused:
                        continue
                    now = self.clock()
                    while self.coming and self.coming[0][0] <= now - begun:
                        _at, kind, word = self.coming[0]
                        if not self.launch(kind, word):
                            self.coming[0] = (now - begun + 0.15, kind, word)
                            break
                        self.coming.pop(0)
                    for f in self.fliers:  # (the phone tells when one lands; this is for the case that it doesn't)
                        if f.flies and now - f.sent > f.takes + 1.5:
                            self.arrived(f)
                    if not self.coming and not any(f.flies and f.kind not in PASSES for f in self.fliers):
                        saw += 1
                        if saw > 12:
                            break
                    else:
                        saw = 0
                if not self.alive or game.over:
                    break
                while self.paused:
                    await asyncio.sleep(0.1)
                points = game.month_over()
                self.head_line()
                await self.say(f"{rules.month_name(game.month)} is over", f"+{points} for your shield", 1.6)
                await asyncio.sleep(0.35)
                while self.paused:  # (a break between two months: the next one waits as well)
                    await asyncio.sleep(0.1)
            if self.alive:
                await self.finish()
        except asyncio.CancelledError:
            raise
        except Exception as ex:
            self.app.problem("Bill Storm", ex)
            self.leave()

    async def begin(self, e=None):
        """A new game."""
        if self.on:
            return
        self.on, self.paused, self.lost_time, self.stopped = True, False, 0.0, 0.0
        self.game = rules.Storm(self.app.count(), self.own, seed=self.r.randrange(1 << 30))
        for f in self.fliers:
            f.sent = -9.0
            self.park(f)
        self.panel.visible, self.panel.content, self.window_now = False, None, ""
        self.head.opacity = 1
        self.barrel.rotate = 0
        self.head_line()
        self.show(self.root)
        await self.app.start_music("storm_music")
        self.later(self.run())

    async def finish(self):
        """The shield is gone."""
        self.on = False
        for f in self.fliers:
            if f.flies:
                x, y = self.where(f)
                self.boom(x, y, BOOM[f.name], "", 0.8)
                self.park(f)
                await asyncio.sleep(0.05)
        await self.app.stop_music()
        self.app.play("storm_over")
        self.app.buzz()
        new, best = self.game.result(), await self.best()
        record = rules.better(new, best)
        if record:
            await self.app.prefs.set("storm_best", json.dumps(new))
        await self.say("The bills got through", f"in {rules.month_name(new['month'])}", 1.7)
        if self.alive:
            self.result(new, new if record else best, record)

    async def best(self):
        try:
            return rules.sound_best(json.loads(await self.app.prefs.get("storm_best") or "null"))
        except Exception:
            return None

    # ---------------------------------------------------------------- a break
    async def tap_pause(self, e=None):
        """The pause at the top right. When a bill flies by right there, your finger meant the bill."""
        ft.context.mark_update_called()
        if self.on and not self.paused:
            x, y = self.g.W - 34, self.g.top + 26
            near = [(math.dist(self.where(f), (x, y)) - f.room / 2, n) for n, f in enumerate(self.fliers) if f.flies and f.kind != "bomb"]
            beside, n = min(near, default=(999, 0))
            if beside < 14:
                self.struck(self.fliers[n], *self.where(self.fliers[n]))
                return
            if beside < 40:
                self.miss(x, y)
                return
        self.rest()

    def rest(self):
        """The game stands still: you tapped on the pause, or the app is out of sight."""
        if not self.on or self.paused:
            return
        self.stopped = time.monotonic()
        self.paused = True
        for f in self.fliers:
            if f.flies:
                f.hold = (self.clock() - f.sent) / f.takes
                x, y = self.where(f)
                f.box.animate_position = NOW
                f.box.left, f.box.top = x - f.room / 2, y - f.room / 2
                self.show(f.box)
        self.later(self.app.stop_music())
        self.window("break", [ft.Text("A short break", size=22 / self.big, color="white", weight=BLACK_BOLD, text_align=ft.TextAlign.CENTER),
                     ft.Text(f"{rules.month_name(self.game.month)}, {number(self.game.score)} points", size=14 / self.big, color=GOLD, weight=BOLD, text_align=ft.TextAlign.CENTER)],
                    [self.app.gold_button("Go on", ft.Icons.PLAY_ARROW_ROUNDED, self.go_on), self.sound_button(), self.quiet_button("End the game", self.stop)])

    async def go_on(self, e=None):
        if not self.on or not self.paused:
            return
        if self.turned():  # another shape of the screen: what was in the sky begins its flight again
            again = [(0.0, f.kind, f.word.value) for f in self.fliers if f.flies and f.kind != "debt"] + [(0.0, "debt", "") for f in self.fliers if f.flies and f.kind == "debt"]
            self.set_stage()
            self.head.opacity = 1
            self.coming = [(n * 0.7, kind, word) for n, (_t, kind, word) in enumerate(again)] + [(t + 0.7 * len(again), kind, word) for t, kind, word in self.coming]
            self.coming.sort(key=lambda c: c[0])
        self.panel.visible, self.panel.content, self.window_now = False, None, ""
        self.lost_time += time.monotonic() - self.stopped
        self.paused = False
        for f in self.fliers:
            if f.flies:
                rest = max(0.15, f.takes * (1 - f.hold))
                f.box.animate_position = ft.Animation(round(rest * 1000), CURVE.LINEAR)
                f.box.left, f.box.top = f.to[0] - f.room / 2, f.to[1] - f.room / 2
                self.show(f.box)
        self.head_line()
        self.show(self.panel)
        await self.app.start_music()

    async def reshape(self):
        """The phone was turned: a game takes a break, the window before it is made anew."""
        if self.on:
            self.rest()
        elif self.alive and self.window_now == "first" and self.turned():
            self.set_stage()
            await self.first()

    def turned(self):
        page = self.app.page
        return abs(float(page.width or 0) - self.g.W) > 40

    async def stop(self, e=None):
        """You have had enough of this game: it counts as it is."""
        if self.on:
            self.on = False
            for t in self.tasks:
                if t is not asyncio.current_task():
                    t.cancel()
            self.tasks = []
            for f in self.fliers:
                if f.flies:
                    self.park(f)
            self.paused = False
            if self.game.score <= 0:
                await self.first()
                return
            new, best = self.game.result(), await self.best()
            record = rules.better(new, best)
            if record:
                await self.app.prefs.set("storm_best", json.dumps(new))
            self.result(new, new if record else best, record)

    # ---------------------------------------------------------------- the windows
    def window(self, which, kids, buttons, wide=320):
        """On a short screen the words scroll, and the buttons under them are always in view."""
        g, self.window_now = self.g, which
        look = dict(horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        room = g.H - g.top - g.bottom - 52 - 16
        if g.H < 700:
            inside = ft.Column([ft.Container(ft.Column(kids, spacing=9, scroll=ft.ScrollMode.AUTO, **look), expand=True), *buttons], spacing=9, **look)
        else:
            inside = ft.Column(kids + buttons, spacing=12, tight=True, **look)
        high = None
        if g.H < 700:  # (as much as the words need, where that is known; else they scroll)
            need = {"first": (546 if g.W >= 355 and self.big <= 1.1 else 618) + 26 * (len(kids) > 6), "result": 400}.get(which, 280)
            high = min(room, 560 if room < 400 else need)
        self.panel.content = ft.Container(inside, width=min(wide, g.W - 36), height=high, padding=20 if g.H >= 700 else 16, border_radius=24,
                                          bgcolor=ft.Colors.with_opacity(0.90, "#0B0616"), border=ft.Border.all(1.2, ft.Colors.with_opacity(0.75, "#8E6BFF")), margin=ft.Margin(left=0, right=0, top=g.top + 52, bottom=g.bottom + 16))
        self.panel.visible = True
        self.show(self.panel)

    def quiet_button(self, words, then, icon=None):
        return ft.Container(ft.Row(([ft.Icon(icon, color="white", size=18)] if icon else []) + [ft.Text(words, color="white", size=14, weight=BOLD)], alignment=ft.MainAxisAlignment.CENTER, spacing=7), height=44, border_radius=22, on_click=then, ink=True,
                            bgcolor=ft.Colors.with_opacity(0.10, ft.Colors.WHITE), border=ft.Border.all(1, ft.Colors.with_opacity(0.35, ft.Colors.WHITE)))

    def sound_button(self):
        app = self.app

        def look():
            on = app.sound_on()
            return ft.Icons.VOLUME_UP_ROUNDED if on else ft.Icons.VOLUME_OFF_ROUNDED, "Sound is on" if on else "Sound is off"

        async def change(e):
            app.set_sound(not app.sound_on())
            button.content.controls[0].icon, button.content.controls[1].value = look()
            self.show(button)
        icon, words = look()
        button = self.quiet_button(words, change, icon)
        return button

    async def first(self):
        """What this is about, before the first bill comes."""
        app, big, best = self.app, self.big, await self.best()
        n = app.count()
        self.head.opacity = 0

        def row(picture, title, words):
            return ft.Row([ft.Container(picture, width=46, height=46, alignment=ft.Alignment(0, 0)), ft.Column([ft.Text(title, size=14 / max(1, big / 1.15), color="white", weight=BOLD), ft.Text(words, size=12 / max(1, big / 1.15), color=SOFT)], spacing=0, tight=True, expand=True)], spacing=12)
        strong = f"{rules.BEGIN}, and 1 more for " + ("the world" if n == 1 else f"each of the {n} worlds") + " you have discovered" if n else "It gets stronger with every world you discover"
        kids = [ft.Row([ft.Container(self.picture("debt", 58, 90), height=74, clip_behavior=ft.ClipBehavior.NONE), ft.Column([ft.Text("Bill Storm", size=28 / big, color="white", weight=BLACK_BOLD), ft.Text("Guard your galaxy", size=14 / big, color=GOLD, weight=BOLD)], spacing=0, tight=True)], alignment=ft.MainAxisAlignment.CENTER, spacing=14),
                row(ft.Container(self.picture("bill_a", 26, 49.4), rotate=0.5), "The bills are coming!", "Tap them before they land on your worlds. Large ones take more than one shot."),
                row(ft.Stack([self.picture("coin", 42), ft.Container(ft.Text(app.sign(), size=17 / big / (1 + 0.36 * (len(app.sign()) - 1)), color="#6B3D00", weight=BLACK_BOLD, no_wrap=True), width=42, height=42, alignment=ft.Alignment(0, 0))], width=42, height=42), "Catch your salary", "It passes by once a month and makes your shield stronger."),
                row(self.picture("gift", 42), "A bonus pays them all", "Tap it, and every bill in the sky is gone."),
                row(self.picture("bomb", 50), "Never touch a bomb", "It explodes and takes a tenth of your points, whatever it promises."),
                row(ft.Icon(ft.Icons.SHIELD_ROUNDED, color=CYAN, size=34), f"Your shield: {rules.shield_for(n)}", strong)]
        if best:
            kids.append(ft.Text(f"Your best: {number(best['score'])} points, {rules.month_name(best['month'])}", size=13 / big, color=GOLD, weight=BOLD, text_align=ft.TextAlign.CENTER))
        self.window("first", kids, [app.gold_button("Play", ft.Icons.PLAY_ARROW_ROUNDED, self.begin), ft.Row([ft.Container(self.sound_button(), expand=3), ft.Container(self.quiet_button("Not now", self.leave_by_button), expand=2)], spacing=10)], 340)
        self.show(self.head)

    def result(self, new, best, record):
        app, big = self.app, self.big
        self.head.opacity = 0

        def line(words, value):
            return ft.Row([ft.Text(words, size=14 / max(1, big / 1.15), color=SOFT, expand=True), ft.Text(value, size=14 / max(1, big / 1.15), color="white", weight=BOLD)], spacing=10)

        async def share(e):
            self.to_share = new
            self.leave()
        kids = [ft.Text("A new record!" if record else f"You made it to {rules.month_name(new['month'])}", size=20 / big, color="white", weight=BLACK_BOLD, text_align=ft.TextAlign.CENTER),
                ft.Text(number(new["score"]), size=46 / big, color=GOLD, weight=BLACK_BOLD, text_align=ft.TextAlign.CENTER),
                line("You got as far as", rules.month_name(new["month"])), line("Bills shot down", number(new["shot"]))]
        if new["debts"]:
            kids.append(line("Debts paid off", number(new["debts"])))
        kids.append(line("Hits in a row", number(new["streak"])))
        if new["bombs"]:
            kids.append(line("Bombs touched", number(new["bombs"])))
        if best and not record:
            kids.append(line("Your best", f"{number(best['score'])}, {rules.month_name(best['month'])}"))
        self.window("result", kids, [app.gold_button("Play again", ft.Icons.REPLAY_ROUNDED, self.begin)] + ([app.wide_button("Share my score", ft.Icons.IOS_SHARE_ROUNDED, "#8E24AA", share)] if new["score"] > 0 else []) + [self.quiet_button("Done", self.leave_by_button)])
        self.show(self.head)

    # ---------------------------------------------------------------- in and out
    def set_stage(self):
        self.lay_out()
        self.box.content, self.box.visible = self.root, True
        self.app.opened()

    async def open(self):
        """Comes over the page, and is back when it is closed."""
        self.alive, self.on, self.paused, self.lost_time, self.stopped, self.to_share = True, False, False, 0.0, 0.0, None
        self.closing = asyncio.get_running_loop().create_future()
        self.own = await self.app.own()
        self.set_stage()
        await self.first()
        await self.closing

    def back(self):
        """The phone's back key. While you play it is a break first. True: the game can be closed."""
        if self.on and not self.paused:
            self.rest()
            return False
        return True

    def leave(self):
        if self.closing is not None and not self.closing.done():
            self.closing.set_result(None)

    async def leave_by_button(self, e=None):
        self.leave()

    async def close(self):
        if self.on and self.game is not None and self.game.score > 0:  # you left in the middle of it: a record counts all the same
            new = self.game.result()
            if rules.better(new, await self.best()):
                await self.app.prefs.set("storm_best", json.dumps(new))
        self.alive = self.on = self.paused = False
        for t in self.tasks:
            t.cancel()
        self.tasks = []
        self.box.visible, self.box.content = False, None
        await self.app.stop_music()


def share_words(result):
    """What goes along with the picture of your score."""
    debts = f" and paid off {result['debts']} debt{'s' if result['debts'] != 1 else ''}" if result.get("debts") else ""
    return (f"I shot down {number(result['shot'])} bills{debts} in Bill Storm and made it to {rules.month_name(result['month'])}: {number(result['score'])} points. How far do you get?\n\n"
            f"Play it in {APP_NAME}: {HUB}")
