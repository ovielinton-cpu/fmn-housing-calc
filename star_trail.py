"""Shining stars that follow your finger over the galaxy, when the screen is clear (clear_screen in main.py).

A bright star stays under the finger. On its way it leaves puffs of stardust behind, which grow, sink a little and fade.
As with everything that moves here, Python only says once where a puff is and how it goes out; the phone does the rest.
All of them are there as soon as the screen is clear, out of sight, and each is used again and again.
"""
import asyncio
import math
import random
import time

import flet as ft

MANY, KINDS = 36, 4                   # puffs, and pictures of them: trail_0.webp and so on
PUFF, HEAD = 84.0, 128.0              # how large they are
STEP, PAUSE = 15.0, 0.028             # so far apart they are at least; seconds from one look at the finger to the next (it reports far more often)
NOW, CURVE = ft.Animation(1), ft.AnimationCurve


class StarTrail:
    def __init__(self, refresh):
        self.refresh, self.r = refresh, random.Random()
        self.puffs, self.head, self.layer = [], None, ft.Stack([], left=0, top=0, right=0, bottom=0)
        self.next = 0
        self.finger = self.last = None  # where the finger is, and where the last puff was left
        self.busy = self.sweeping = False

    def ready(self):
        """The stars are made when the screen is cleared for the first time: the app opens without them."""
        if self.puffs:
            return
        for n in range(MANY):
            puff = ft.Container(ft.Image(src=f"trail_{n % KINDS}.webp", width=PUFF, height=PUFF, gapless_playback=True), left=-400, top=0, width=PUFF, height=PUFF, ignore_interactions=True,
                                scale=0.7, offset=ft.Offset(0, 0), opacity=1, rotate=self.r.uniform(0, 6.28), animate_scale=NOW, animate_offset=NOW, animate_opacity=NOW)
            puff.data = 0.0           # when it has gone out; 0: ready to be used
            self.puffs.append(puff)
        self.head = ft.Container(ft.Image(src="trail_head.webp", width=HEAD, height=HEAD, gapless_playback=True), left=-400, top=0, width=HEAD, height=HEAD, ignore_interactions=True, scale=0, rotate=0,
                                 animate_scale=NOW, animate_position=NOW, animate_rotation=NOW)
        self.layer.controls = self.puffs + [self.head]

    # ---- the finger
    def begin(self, x, y):
        self.finger = self.last = (x, y)
        head = self.head
        head.animate_position, head.left, head.top = NOW, x - HEAD / 2, y - HEAD / 2
        head.animate_scale, head.scale = ft.Animation(220, CURVE.EASE_OUT_BACK), 1
        head.animate_rotation, head.rotate = ft.Animation(9000, CURVE.LINEAR), (head.rotate or 0) + 6.28
        self.refresh(head)
        self.leave(x, y)

    def move(self, x, y):
        self.finger = (x, y)
        if not self.busy:
            self.busy = True
            asyncio.create_task(self._follow())

    def end(self):
        self.finger = None
        self.head.animate_scale, self.head.scale = ft.Animation(380, CURVE.EASE_IN), 0
        self.refresh(self.head)

    async def _follow(self):
        """Where the finger goes, thirty times a second at most."""
        seen = None
        try:
            while self.finger is not None and self.finger != seen:
                seen = x, y = self.finger
                self.head.animate_position = ft.Animation(60)
                self.head.left, self.head.top = x - HEAD / 2, y - HEAD / 2
                self.refresh(self.head)
                x0, y0 = self.last or seen
                if math.hypot(x - x0, y - y0) >= STEP:
                    self.last = seen
                    self.leave((x + x0) / 2, (y + y0) / 2)
                await asyncio.sleep(PAUSE)
        finally:
            self.busy = False

    # ---- the stars
    def leave(self, x, y):
        """A puff of stars stays here, and goes out."""
        for k in range(MANY):
            puff = self.puffs[(self.next + k) % MANY]
            if puff.data == 0.0:
                break
        else:
            return  # all of them shine
        self.next = (self.next + k + 1) % MANY
        r, long = self.r, self.r.uniform(0.85, 1.35)
        puff.left, puff.top = x - PUFF / 2 + r.gauss(0, 5), y - PUFF / 2 + r.gauss(0, 5)
        puff.animate_opacity, puff.opacity = ft.Animation(round(long * 1000), CURVE.EASE_IN), 0
        puff.animate_scale, puff.scale = ft.Animation(round(long * 1000), CURVE.EASE_OUT), r.uniform(1.1, 1.5)
        puff.animate_offset, puff.offset = ft.Animation(round(long * 1000), CURVE.EASE_OUT), ft.Offset(r.uniform(-0.18, 0.18), r.uniform(0.10, 0.45))
        puff.data = time.monotonic() + long + 0.12
        self.refresh(puff)
        if not self.sweeping:
            self.sweeping = True
            asyncio.create_task(self._sweep())

    async def _sweep(self):
        """The ones that have gone out are made ready again, out of sight; several at a time."""
        try:
            while any(p.data for p in self.puffs):
                await asyncio.sleep(0.2)
                now, some = time.monotonic(), False
                for p in self.puffs:
                    if p.data and now >= p.data:
                        p.left, p.data, some = -400, 0.0, True
                        p.animate_opacity, p.opacity, p.animate_scale, p.scale, p.animate_offset, p.offset = NOW, 1, NOW, self.r.uniform(0.55, 0.8), NOW, ft.Offset(0, 0)
                if some:
                    self.refresh(self.layer)
        finally:
            self.sweeping = False
