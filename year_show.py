"""My year as a show: page after page, like a status on WhatsApp. A tap goes on, a tap on the left edge goes back. It is loaded
when somebody wants to see it (see year_page.py for the figures)."""
import asyncio
import datetime
import math
import time
from types import SimpleNamespace

import flet as ft

import countries
import finance_logic as logic
from draw_show import CURVE, GOLD, NIGHT, NOW, SOFT, DrawShow, fits, go
from year_page import whole_day

GREEN, RED = "#5DE88C", "#FF8A80"
STAY = 6.5  # seconds for a page
W8, W9 = ft.FontWeight.W_800, ft.FontWeight.W_900
MIDDLE = ft.TextAlign.CENTER


class YearShow(DrawShow):
    async def watch(self, f):
        """f: see Year.facts(). Returns "share", "year", "done", or "" (closed before the end)."""
        app, page = self.app, self.app.page
        self.close_quietly()
        self.alive, self.skip, self.fast, self.over, self.brief, self.guest, self.still = True, False, False, False, False, True, app.still()
        self.answer, self.step, self.f = asyncio.get_running_loop().create_future(), 0, f
        self.big = max(0.85, min(1.6, app.letter_size()))
        W, H = float(page.width or 400), float(page.height or 800)
        top, bottom = app.insets()
        g = self.g = SimpleNamespace(W=W, H=H, top=max(top, 8.0), bottom=bottom, room=min(W - 36, 560.0), lying=W > H * 1.1)
        g.tall = H - g.top - 66 - g.bottom - 24              # what a page has
        g.art = max(90.0, min(300.0, g.tall * 0.42, g.room)) * (1.0 if self.big < 1.25 else 0.8)
        cx, cy = W / 2, H * 0.42
        self.turn += 1
        self.sky = ft.Container(ft.Image(src="draw_sky.jpg", fit=ft.BoxFit.COVER), left=0, top=0, right=0, bottom=0, scale=1.05, rotate=0, animate_scale=go(60, CURVE.EASE_IN_OUT), animate_rotation=go(60, CURVE.EASE_IN_OUT))
        far = math.hypot(W, H) * 0.62
        self.flying = [self.at(cx, cy, far, far, self.picture("draw_stars.webp", far), scale=0.3, opacity=0, rotate=k * 1.3, animate_scale=NOW, animate_opacity=NOW) for k in (0, 1)]
        size = min(W * 1.5, H * 0.9)
        self.galaxy = self.at(cx, cy, size, size, self.picture("draw_galaxy.webp", size), rotate=0, scale=0.05, opacity=1, animate_rotation=NOW, animate_scale=go(2.2), animate_opacity=go(0.8))
        self.turned, self.turning = (0.0, time.monotonic()), 0.0
        wide = max(W * 1.04, 430.0)
        self.confetti = self.at(cx, wide * 0.694, wide, wide * 1.388, self.picture("draw_confetti_near.webp", wide, wide * 1.388), offset=ft.Offset(0, -1.05), animate_offset=NOW)
        self.reach = H / (wide * 1.388) + 0.05
        self.leaf = ft.Container(left=0, top=0, right=0, bottom=0)      # the page that is on
        pages = [self.opening, self.in_and_out] + [p for p, there in ((self.big_day, f.most_at_once), (self.where, f.categories), (self.best, f.best_month), (self.faithful, f.streak >= 2), (self.worlds, f.worlds), (self.also, self._more())) if there] + [self.farewell]

        def turn(step):
            def go_on(e):
                self.step, self.skip = step, True
            return go_on
        # (the words on them are for a screen reader: nobody sees them)
        self.taps = ft.Container(ft.Row([ft.Container(ft.Text(name, color=ft.Colors.TRANSPARENT), alignment=ft.Alignment(0, 0), expand=part, on_click=turn(step)) for name, step, part in (("Back", -1, 3), ("Next", 1, 7))], spacing=0, vertical_alignment=ft.CrossAxisAlignment.STRETCH), left=0, top=0, right=0, bottom=0)
        # how far it is: a line for each page
        long = (g.W - 24 - 4 * (len(pages) - 1)) / len(pages)
        self.marks = [ft.Container(width=long, height=3, border_radius=2, bgcolor=GOLD, offset=ft.Offset(-1, 0), animate_offset=NOW) for _ in pages]
        rails = ft.Container(ft.Row([ft.Container(ft.Stack([m], width=long, height=3), width=long, height=3, border_radius=2, bgcolor=ft.Colors.with_opacity(0.30, ft.Colors.WHITE), clip_behavior=ft.ClipBehavior.HARD_EDGE) for m in self.marks], spacing=4), left=12, top=g.top + 4, height=3)
        self.sound = app.round_button(ft.Icons.VOLUME_UP_ROUNDED if app.sound_on() else ft.Icons.VOLUME_OFF_ROUNDED, self.toggle_sound, "Sound on or off", GOLD)
        head = ft.Container(ft.Row([ft.Container(ft.Text(f"My {f.year}", size=16 / self.big, color="white", weight=W8, style=app.ON_SKY), expand=True), self.sound, app.round_button(ft.Icons.CLOSE_ROUNDED, lambda e: self.leave(), "Close")], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                            left=16, right=12, top=g.top + 12, height=44)
        self.root = ft.Stack([self.sky, *self.flying, self.galaxy, ft.Container(left=0, top=0, right=0, bottom=0, bgcolor=ft.Colors.with_opacity(0.34, NIGHT), ignore_interactions=True), self.leaf, self.confetti, self.taps, rails, head], expand=True, key=f"year{self.turn}")
        self.box.content, self.box.visible = self.root, True
        app.opened()
        await asyncio.sleep(0.3)
        if app.motion() and not self.still:
            self.later(self.fly())
            self.sky.scale, self.sky.rotate = 1.2, 0.06
        self.galaxy.scale = 1
        self.drift()
        self.show()
        self.later(app.start_music("draw_music"))
        k = 0
        while self.alive and not self.answer.done():
            self.skip, self.step, last = False, 0, k == len(pages) - 1
            for n, m in enumerate(self.marks):
                # (0.001 and not 0: a line that is still on its way to 0 would not notice that it has to hurry)
                m.animate_offset, m.offset = NOW, ft.Offset(0.001 if n < k or n == k and self.still else -1, 0)
            leaf = pages[k]()
            self.leaf.content, self.leaf.ignore_interactions = leaf.box, not last
            self.taps.visible = not last
            self.show()
            await asyncio.sleep(0.07)
            began = time.monotonic()
            if not self.still:
                self.marks[k].animate_offset, self.marks[k].offset = go(0.5 if last else STAY, CURVE.LINEAR), ft.Offset(0, 0)
            app.play("draw_place")
            for n, b in enumerate(leaf.parts):
                b.opacity, b.scale = 1, 1
                self.show(*([b, self.marks[k]] if n == 0 else [b]))
                await self.wait(0.16)
            if leaf.play:
                await leaf.play()
            if last:
                self.over = True
                return await self.answer
            while self.alive and not self.skip and not self.answer.done() and (self.still or time.monotonic() - began < STAY):
                await asyncio.sleep(0.07)
            if not self.alive or self.answer.done():
                break
            leaf.box.opacity = 0
            self.show(leaf.box)
            await asyncio.sleep(0.05 if self.still else 0.2)
            self.confetti.animate_offset, self.confetti.offset = NOW, ft.Offset(0, -1.05)
            k = max(0, k + (self.step or 1))
        return self.answer.result() if self.answer.done() else ""

    def leave(self):
        """The cross, and the phone's back key."""
        if not self.answer.done():
            self.answer.set_result("")
        self.skip = True

    # ---------------------------------------------------------------- pieces
    def sheet(self, *parts, play=None, spacing=10):
        """A page: its parts under each other in the middle. They come one after the other."""
        g = self.g
        boxes = [ft.Container(p, scale=0.75, opacity=0, animate_scale=go(0.5, CURVE.EASE_OUT_BACK), animate_opacity=go(0.3)) for p in parts if p is not None]
        column = ft.Column(boxes, spacing=spacing / self.big, alignment=ft.MainAxisAlignment.CENTER, horizontal_alignment=ft.CrossAxisAlignment.CENTER)
        return SimpleNamespace(parts=boxes, play=play, box=ft.Container(ft.Container(column, width=g.room), alignment=ft.Alignment(0, 0), padding=ft.Padding(left=0, right=0, top=g.top + 66, bottom=g.bottom + 24), opacity=1, animate_opacity=go(0.2)))

    def title(self, words):
        return ft.Text(words, size=18 / self.big, color=GOLD, weight=W8, text_align=MIDDLE, style=self.app.ON_SKY)

    def large(self, words, most=46, colour="white", longest=""):
        """The word of the page, as large as the width allows. longest: what stands there in the end, for a figure that runs."""
        return ft.Text(words, size=fits(longest or words, self.g.room * 0.96, most, 20, self.big), color=colour, weight=W9, text_align=MIDDLE, style=self.app.ON_SKY)

    def small(self, words, size=16, colour="#F1EAFB"):
        return ft.Text(words, size=size / self.big, color=colour, weight=ft.FontWeight.W_600, text_align=MIDDLE, style=self.app.ON_SKY)

    async def runs(self, text, value, write, seconds=1.3, begin=0.0):
        """A figure runs up to where it belongs."""
        steps = 1 if self.still else 22
        for k in range(1, steps + 1):
            if not self.alive:
                return
            share = 1 - (1 - (1 if self.skip else k / steps)) ** 3
            text.value = write(begin + (value - begin) * share)
            self.show(text)
            if share >= 1:
                return
            await self.wait(seconds / steps)

    def falls(self, seconds=5.5):
        """Confetti over the whole screen."""
        if self.still:
            return
        self.confetti.animate_offset, self.confetti.offset = go(seconds, CURVE.LINEAR), ft.Offset(0, self.reach)
        self.show(self.confetti)

    def whole(self, value):
        """A figure on its way, without decimals."""
        return countries.write(value, 0)

    # ---------------------------------------------------------------- the pages
    def opening(self):
        f = self.f
        who = f"{f.name}, this was your" if f.over and f.name else "This was my" if f.over else "So far in"
        year = self.large(str(f.year), 128, GOLD)
        began = datetime.date.fromisoformat(min(f.days)) if f.days else None
        since = f"You began on {began.day} {logic.MONTH_NAMES[began.month - 1]}." if began and (began.month, began.day) > (1, 31) else ""

        async def play():
            self.app.play("draw_hit_a")
            await self.runs(year, f.year, lambda v: str(round(v)), 1.0, f.year - 40)
        return self.sheet(self.small(who, 21), year, self.small(f"{f.count:,} entries, on {f.written} day{'s' if f.written != 1 else ''}", 18), self.small(since) if since else None, play=play, spacing=6)

    def in_and_out(self):
        """What came in and what went out, month by month."""
        f, g = self.f, self.g
        peak, high = max([1.0] + [max(a, b) for a, b in f.by_month]), g.art * 0.62
        each = min(44.0, (g.room - 16) / 12)
        bars, columns = [], []
        for k, (a, b) in enumerate(f.by_month):
            pair = []
            for value, colour in ((a, GREEN), (b, RED)):
                tall = max(3.0, high * value / peak) if value else 0
                inner = ft.Container(width=each * 0.30, height=tall, bgcolor=colour, border_radius=3, offset=ft.Offset(0, 1.02), animate_offset=go(0.5 + 0.06 * k))
                bars.append(inner)
                pair.append(ft.Container(inner, height=high, width=each * 0.30, alignment=ft.Alignment(0, 1), clip_behavior=ft.ClipBehavior.HARD_EDGE))
            columns.append(ft.Container(ft.Column([ft.Row(pair, spacing=2, alignment=ft.MainAxisAlignment.CENTER, vertical_alignment=ft.CrossAxisAlignment.END), ft.Text("JFMAMJJASOND"[k], size=12 / self.big, color="white" if a or b else SOFT, weight=ft.FontWeight.BOLD)], spacing=4, tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER), width=each))
        kept = f.saved_pct if f.saved_pct is not None else None
        came, went = self.large(self.whole(0), 34, GREEN, self.whole(f.income) + " in"), self.large(self.whole(0), 34, RED, self.whole(f.spent) + " out")
        if kept is not None and kept >= 1:
            end = self.small(f"You kept {kept:.0f}% of it.", 20, GOLD)
        elif f.income:
            end = self.small("More went out than came in." if f.net < 0 else "Nearly all of it went out again.", 17)
        else:
            end = None

        async def play():
            for b in bars:
                b.offset = ft.Offset(0, 0)
            self.show()
            if not f.hidden:
                await self.runs(came, f.income, lambda v: self.whole(v) + " in")
                await self.runs(went, f.spent, lambda v: self.whole(v) + " out")
        return self.sheet(self.title("What came in, and what went out"), ft.Row(columns, spacing=0, alignment=ft.MainAxisAlignment.CENTER), *([] if f.hidden else [came, went]), end, play=play)

    def big_day(self):
        """The day big money came."""
        f, g = self.f, self.g
        b, side = f.most_at_once, g.art * 0.86
        rays = self.at(side / 2, side / 2, side * 1.5, side * 1.5, self.picture("draw_rays.webp", side * 1.5), scale=0, rotate=0, animate_scale=go(0.6), animate_rotation=go(80, CURVE.LINEAR))
        burst = self.at(side / 2, side / 2, side * 1.6, side * 1.6, self.picture("draw_burst.webp", side * 1.6), scale=0.15, opacity=0, animate_scale=go(1.3, CURVE.EASE_OUT_CIRC), animate_opacity=go(0.15))
        coins = [self.at(side * (0.5 + x), side * (0.5 + y), side * s, side * s, self.picture("storm_coin.webp", side * s), offset=ft.Offset(0, -6), animate_offset=go(0.55 + 0.12 * k, CURVE.BOUNCE_OUT)) for k, (x, y, s) in enumerate(((-0.34, 0.22, 0.30), (0.34, 0.24, 0.30), (0, -0.02, 0.62)))]
        amount = self.large("+" + self.whole(0), 46, GREEN, "+" + f.naira(b["amount"]))

        async def play():
            rays.scale, rays.rotate = 1, 0 if self.still else 12
            for c in coins:
                c.offset = ft.Offset(0, 0)
            self.show()
            self.app.play("storm_coin", wait=0.3)
            self.app.play("storm_coin", wait=0.5)
            await self.wait(0.45)
            burst.opacity, burst.scale = 0 if self.still else 1, 1.1
            self.show(burst)
            self.app.play("draw_hit_b")
            self.app.buzz()
            self.falls()
            await self.wait(0.15)
            burst.animate_opacity, burst.opacity = go(1.3, CURVE.EASE_IN_CUBIC), 0
            self.show(burst)
            if not f.hidden:
                await self.runs(amount, b["amount"], lambda v: "+" + (f.naira(v) if v >= b["amount"] else self.whole(v)), 1.1)
        return self.sheet(ft.Stack([rays, *coins, burst], width=side, height=side, clip_behavior=ft.ClipBehavior.NONE), self.title("The day big money came"), self.large(whole_day(b["date"]), 32), None if f.hidden else amount, self.small(b["note"][:60], 15, SOFT), play=play, spacing=8)

    def where(self):
        """The categories as planets: the larger, the more went there."""
        f, g = self.f, self.g
        first, rest = f.categories[0], f.categories[1:4]
        kinds = (3, 7, 1, 9)

        def planet(k, cat, pct, size):
            icon, _colour = f.look[cat]
            return ft.Column([ft.Stack([self.picture(f"draw_planet_{kinds[k]:02d}.webp", size), ft.Container(ft.Icon(icon, size=size * 0.40, color="white"), width=size, height=size, alignment=ft.Alignment(0, 0))], width=size, height=size),
                              ft.Text(cat, size=14 / self.big, color="white", weight=W8, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS, style=self.app.ON_SKY), ft.Text(f"{pct:.0f}%", size=14 / self.big, color=GOLD, weight=W8, style=self.app.ON_SKY)], spacing=1, tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER)
        share = self.large("0%", 34 if g.lying else 52, GOLD, "100%")
        most, wide = g.art * 0.62, min(118.0, g.room / 3 - 6)
        row = [ft.Container(planet(k + 1, c, p, max(44.0, min(most * 0.82, wide - 10, most * math.sqrt(p / max(first[2], 1))))), width=wide, alignment=ft.Alignment(0, 1), offset=ft.Offset(0, 2.5), animate_offset=go(0.5 + 0.2 * k, CURVE.EASE_OUT_BACK), opacity=0, animate_opacity=go(0.4)) for k, (c, _a, p) in enumerate(rest)]
        icon, _colour = f.look[first[0]]
        head = ft.Stack([self.picture(f"draw_planet_{kinds[0]:02d}.webp", most), ft.Container(ft.Icon(icon, size=most * 0.42, color="white"), width=most, height=most, alignment=ft.Alignment(0, 0))], width=most, height=most)

        async def play():
            await self.runs(share, first[2], lambda v: f"{v:.0f}%", 0.9)
            for r in row:
                r.offset, r.opacity = ft.Offset(0, 0), 1
            self.show()
        return self.sheet(self.title("Most of your money went to"), head, self.large(first[0], 28 if g.lying else 38), share, None if f.hidden or g.lying else self.small(f"{f.naira(first[1])} in all", 15), ft.Row(row, spacing=6, alignment=ft.MainAxisAlignment.CENTER, vertical_alignment=ft.CrossAxisAlignment.END) if row else None, play=play, spacing=4)

    def best(self):
        """The month in which most was left, with the crown."""
        f, size = self.f, self.g.art * 0.62
        crown = self.at(size / 2, size * 0.06, size * 0.46, size * 0.52, self.picture("draw_crown_worn.webp", size * 0.46, size * 0.52), rotate=-0.10, offset=ft.Offset(0, -5), animate_offset=go(0.9, CURVE.BOUNCE_OUT))

        async def play():
            crown.offset = ft.Offset(0, 0)
            self.show(crown)
            await self.wait(0.35)
            self.app.play("draw_hit_b")
            self.app.buzz()
        return self.sheet(ft.Container(height=size * 0.16), ft.Stack([self.picture("world_kept.webp", size), crown], width=size, height=size, clip_behavior=ft.ClipBehavior.NONE), self.title("Your best month"), self.large(f.best_month, 52),
                          self.small("In no other month was so much left." if f.hidden else f"{f.naira(f.best_left)} was left at the end."), play=play)

    def faithful(self):
        """The longest row of days."""
        f, size = self.f, self.g.art * 0.5
        days = self.large("0 days", 52, GOLD, f"{f.streak} days")
        flame = ft.Container(ft.Icon(ft.Icons.LOCAL_FIRE_DEPARTMENT_ROUNDED, size=size * 0.62, color="#2B1200"), width=size, height=size, border_radius=size / 2, alignment=ft.Alignment(0, 0), gradient=ft.LinearGradient(begin=ft.Alignment(0, -1), end=ft.Alignment(0, 1), colors=["#FFE082", "#FF9D3C"]), shadow=ft.BoxShadow(blur_radius=46, color=ft.Colors.with_opacity(0.75, "#FF9D3C")))

        async def play():
            await self.runs(days, f.streak, lambda v: f"{v:.0f} days", 1.0)
        return self.sheet(flame, self.title("Your longest streak"), days, self.small(f"In a row, without missing one. You wrote something down on {f.written} days."), play=play, spacing=12)

    def worlds(self):
        """The worlds you discovered, around "First Light"."""
        f, side = self.f, self.g.art
        shown = (["first"] if "first" in f.worlds else []) + [w for w in f.worlds if w != "first"]
        middle, around = shown[0], shown[1:11]
        pics = [self.at(side / 2, side / 2, side * 0.36, side * 0.36, self.picture(f"world_{middle}.webp", side * 0.36), scale=0, animate_scale=go(0.5, CURVE.EASE_OUT_BACK))]
        for k, w in enumerate(around):
            a, far, size = 2 * math.pi * k / len(around) - math.pi / 2, side * (0.40 if k % 2 else 0.43), side * (0.20 if len(around) > 7 else 0.25)
            pics.append(self.at(side / 2 + far * math.cos(a), side / 2 + far * math.sin(a), size, size, self.picture(f"world_{w}.webp", size), scale=0, animate_scale=go(0.45, CURVE.EASE_OUT_BACK)))
        n, left = len(f.worlds), f.worlds_left

        async def play():
            for p in pics:
                p.scale = 1
                self.show(p)
                await self.wait(0.13)
        return self.sheet(ft.Stack(pics, width=side, height=side, clip_behavior=ft.ClipBehavior.NONE), self.title("In your own galaxy you discovered"), self.large(f"{n} world{'s' if n != 1 else ''}", 50), self.small(f"{left} more {'is' if left == 1 else 'are'} waiting for you.") if left else None, play=play)

    def _more(self):
        """What is also worth a line: [(icon, what, how much)]."""
        f, out = self.f, []
        if f.rounds:
            out.append((ft.Icons.GROUPS_ROUNDED, f"{countries.circle()} rounds done", str(f.rounds)))
        if f.goals:
            out.append((ft.Icons.FLAG_ROUNDED, "Savings goals reached", str(f.goals)))
        if f.biggest:
            out.append((ft.Icons.SHOPPING_BAG_ROUNDED, "Your biggest expense", f.biggest["note"][:30] + ("" if f.hidden else f", {f.naira(f.biggest['amount'])}")))
        if f.charges >= 1 and not f.hidden:
            out.append((ft.Icons.ACCOUNT_BALANCE_ROUNDED, "Your bank took in charges", f.naira(f.charges)))
        if f.top_spend_month:
            out.append((ft.Icons.TRENDING_DOWN_ROUNDED, "Most went out in", f.top_spend_month))
        return out

    def also(self):
        rows = [ft.Container(ft.Row([ft.Container(ft.Icon(icon, size=24, color=GOLD), width=46, height=46, border_radius=23, alignment=ft.Alignment(0, 0), bgcolor=ft.Colors.with_opacity(0.16, GOLD)),
                                     ft.Column([ft.Text(what, size=13 / self.big, color=SOFT, weight=ft.FontWeight.W_600), ft.Text(much, size=18 / self.big, color="white", weight=W8, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS)], spacing=0, tight=True, expand=True)], spacing=12),
                             width=min(self.g.room, 380), padding=ft.Padding(left=12, right=14, top=9, bottom=9), border_radius=18, bgcolor=ft.Colors.with_opacity(0.60, NIGHT), border=ft.Border.all(1, ft.Colors.with_opacity(0.45, "#8E6BFF"))) for icon, what, much in self._more()[:3 if self.g.lying else 5]]
        return self.sheet(self.title("And also this year" if not self.f.over else "And this was in it, too"), *rows, spacing=12)

    def farewell(self):
        f, app = self.f, self.app

        def pick(value):
            def go_on(e):
                if not self.answer.done():
                    self.answer.set_result(value)
            return go_on
        size = self.g.art * (0.4 if self.g.lying else 0.7)
        world = self.picture("world_newyear.webp", size)
        buttons = ft.Container(ft.Column([app.gold_button("Share it as a picture", ft.Icons.IOS_SHARE_ROUNDED, pick("share")),
                                          ft.Row([app.wide_button("All figures", ft.Icons.INSIGHTS_ROUNDED, "#8E24AA", pick("year"), expand=True), app.wide_button("Done", ft.Icons.CHECK_ROUNDED, "#2E8B57", pick("done"), expand=True)], spacing=10)], spacing=10, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH), width=min(self.g.room, 400), padding=ft.Padding(left=0, right=0, top=14, bottom=0))

        async def play():
            self.falls(6.5)
            app.buzz()
            self.later(app.start_music("draw_final"))
        return self.sheet(world, self.title(f"That was {f.year}" if f.over else f"That is {f.year} so far"), self.large(f"Welcome to {f.year + 1}!" if f.over else "There is more to come!", 40),
                          self.small("May it bring you many big days." if f.over else "Every day you write down makes it better."), buttons, play=play)
