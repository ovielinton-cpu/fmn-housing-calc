"""The balance on Home comes in number by number, again and again, and the regulator that says how often.

The phone makes every movement by itself; Python only says when the next number starts. The amount has a layer
of its own, so while it moves the phone paints these few letters and nothing else of the page.
"""
import asyncio
import math

import flet as ft

EVERY = (0, 3, 5, 7, 10, 15, 20, 30, 45, 60)   # the places of the regulator: seconds from one time to the next, 0 is off
SPEEDS = (0.36, 0.24, 0.16, 0.10, 0.06)        # seconds from one number to the next
USUAL_SPEED = 2
GOLD, SOFT = "#FFD54F", "#CFC3E6"
CURVE = ft.AnimationCurve
NOW = ft.Animation(1)


def go(seconds, curve):
    return ft.Animation(max(1, round(seconds * 1000)), curve)


def beats(text):
    """What comes in at once: one number, with the comma or the dot behind it. All before the first number is one
    thing: ₦, KSh, or a minus with its sign."""
    parts, front = [], True
    for c in text:
        if parts and (c in ",." or front and not c.isdigit()):
            parts[-1] += c
        else:
            parts.append(c)
        front = front and not c.isdigit()
    return parts


def every_words(seconds):
    return "Off: the balance stands still" if not seconds else f"Comes in again every {seconds} seconds"


class MovingAmount:
    """One amount. It stands there complete, and play() lets its numbers drop in one after the other."""

    def __init__(self, refresh):
        self.refresh = refresh
        self.turn = 0                          # goes up whenever something new begins: what ran before it stops
        self.text, self.cells, self.row = "", [], None

    def clear(self):
        """Another amount comes: the old one stands complete until it is gone."""
        self.stand()
        self.text, self.cells, self.row = "", [], None

    def paint(self, text, size, colour="white"):
        """The control for this amount, standing complete."""
        self.clear()
        self.text = text
        # (A line height of its own: then a ₦ from another font of the phone stands level with the numbers.
        # A screen reader gets the whole amount from the first part, and nothing from the others.)
        self.cells = [ft.Container(ft.Text(part, size=size, color=colour, weight=ft.FontWeight.W_800, no_wrap=True, style=ft.TextStyle(height=1.2), semantics_label="" if k else text),
                                   offset=ft.Offset(0, 0), animate_offset=NOW) for k, part in enumerate(beats(text))]
        self.row = ft.Container(ft.Row(self.cells, spacing=0, tight=True), clip_behavior=ft.ClipBehavior.HARD_EDGE, bgcolor=ft.Colors.TRANSPARENT)
        return ft.Row([ft.Screenshot(self.row)], spacing=0, tight=True)

    async def play(self, step):
        """All of it falls out of sight, then the numbers drop in, one every `step` seconds."""
        self.turn += 1
        turn, cells, row = self.turn, self.cells, self.row
        if not cells:
            return
        drop = max(0.24, min(0.55, step * 3.2))
        try:
            for c in cells:
                c.animate_offset, c.offset = go(0.2, CURVE.EASE_IN_CUBIC), ft.Offset(0, 1.1)
            self.refresh(row)
            await asyncio.sleep(0.24)
            if turn != self.turn:
                return
            for c in cells:
                c.animate_offset, c.offset = NOW, ft.Offset(0, -1.1)
            self.refresh(row)
            await asyncio.sleep(0.08)
            for c in cells:
                if turn != self.turn:
                    return
                c.animate_offset, c.offset = go(drop, CURVE.EASE_OUT_BACK), ft.Offset(0, 0)
                self.refresh(c)
                await asyncio.sleep(step)
            await asyncio.sleep(max(0.0, drop - step))
        finally:
            if turn == self.turn:
                self.stand()

    def stand(self):
        """Complete, at once."""
        self.turn += 1
        missing = [c for c in self.cells if c.offset.y]
        for c in missing:
            c.animate_offset, c.offset = NOW, ft.Offset(0, 0)
        if missing:
            self.refresh(self.row)


class Regulator:
    """A round knob like the one of a ceiling fan: turn it, or tap a number around it."""
    ROOM, KNOB, SWEEP = 228, 112, 284          # the size of all of it and of the knob, and how far it turns (degrees)

    def __init__(self, index, refresh, changed, big=1.0):
        """changed: called with the new place. big: how much larger than usual the phone shows its letters."""
        self.index, self.refresh, self.changed, self.big = index, refresh, changed, max(1.0, big)
        middle = self.ROOM / 2
        self.dots, self.words, parts = [], [], []
        for k, seconds in enumerate(EVERY):
            a = math.radians(self.angle(k))
            x, y = math.sin(a), -math.cos(a)
            self.dots.append(ft.Container(width=8, height=8, border_radius=4, left=middle + 73 * x - 4, top=middle + 73 * y - 4))
            self.words.append(ft.Text(str(seconds) if seconds else "Off", no_wrap=True, text_align=ft.TextAlign.CENTER))
            parts += [self.dots[-1], ft.Container(self.words[-1], left=middle + 97 * x - 20, top=middle + 97 * y - 17, width=40, height=34, alignment=ft.Alignment(0, 0), on_click=self.go_to(k))]
        size = self.KNOB
        self.pointer = ft.Container(ft.Stack([ft.Container(width=7, height=19, border_radius=4, bgcolor=GOLD, left=size / 2 - 3.5, top=6)], width=size, height=size),
                                    width=size, height=size, rotate=0, animate_rotation=go(0.28, CURVE.EASE_OUT_BACK))
        self.number = ft.Text("", weight=ft.FontWeight.W_900, color="white", text_align=ft.TextAlign.CENTER, no_wrap=True)
        self.unit = ft.Text("seconds", size=11 / self.big, color=SOFT, text_align=ft.TextAlign.CENTER, no_wrap=True)
        self.middle = ft.Container(ft.Column([self.number, self.unit], spacing=0, tight=True, alignment=ft.MainAxisAlignment.CENTER, horizontal_alignment=ft.CrossAxisAlignment.CENTER), width=size, height=size)
        knob = ft.Container(
            ft.Stack([self.pointer, self.middle], width=size, height=size),
            width=size, height=size, left=middle - size / 2, top=middle - size / 2, border_radius=size / 2, border=ft.Border.all(2, ft.Colors.with_opacity(0.85, GOLD)),
            gradient=ft.RadialGradient(colors=["#8A56DD", "#4C1F97", "#1E0A45"], stops=[0, 0.55, 1.0], center=ft.Alignment(-0.35, -0.5), radius=1.0),
            shadow=ft.BoxShadow(blur_radius=18, color=ft.Colors.with_opacity(0.55, ft.Colors.BLACK), offset=ft.Offset(0, 6)))
        self.face = ft.Stack([*parts, knob], width=self.ROOM, height=self.ROOM)
        self.control = ft.GestureDetector(self.face, on_tap_down=self.touched, on_pan_update=self.turned, drag_interval=30)
        self.look()

    def angle(self, index):
        """Where this place is, in degrees from the top."""
        return -self.SWEEP / 2 + index * self.SWEEP / (len(EVERY) - 1)

    def place_at(self, x, y):
        """The place nearest to a point on the regulator, or None right in the middle."""
        dx, dy = x - self.ROOM / 2, y - self.ROOM / 2
        if math.hypot(dx, dy) < 16:
            return None
        k = round((math.degrees(math.atan2(dx, -dy)) + self.SWEEP / 2) / (self.SWEEP / (len(EVERY) - 1)))
        return max(0, min(len(EVERY) - 1, k))

    def look(self):
        seconds = EVERY[self.index]
        for k, (dot, word) in enumerate(zip(self.dots, self.words)):
            here = k == self.index
            dot.bgcolor = GOLD if 0 < k <= self.index else ft.Colors.with_opacity(0.55 if here else 0.22, ft.Colors.WHITE)
            word.size, word.weight, word.color = (17 if here else 14) / self.big, ft.FontWeight.W_900 if here else ft.FontWeight.W_600, GOLD if here and k else "white" if here else SOFT
        self.pointer.rotate = math.radians(self.angle(self.index))
        self.number.value, self.number.size = (str(seconds), 36 / self.big) if seconds else ("Off", 24 / self.big)
        self.unit.visible, self.middle.alignment = bool(seconds), ft.Alignment(0, 0.25 if seconds else 0)

    def put(self, index):
        if index is None or index == self.index:
            ft.context.mark_update_called()    # nothing to show: Flet would go through the whole page to find that out
            return
        self.index = index
        self.look()
        self.refresh(self.control)
        self.changed(index)

    def touched(self, e):
        self.put(self.place_at(e.local_position.x, e.local_position.y))

    def turned(self, e):
        index = self.place_at(e.local_position.x, e.local_position.y)
        if index is not None and abs(index - self.index) > 3:
            index = None                       # past the end, through the gap at the bottom: a knob stops there
        self.put(index)

    def go_to(self, index):
        def tapped(e):
            self.put(index)
        return tapped
