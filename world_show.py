"""A new world comes out of the depth of space (see "Your own galaxy" in habits.py). It is loaded when there is one."""
import asyncio
import math

import flet as ft

from draw_show import CURVE, NOW, DrawShow, fits, go

GOLD, SOFT = "#FFD54F", "#D9CFE6"


class WorldShow(DrawShow):
    """A new world comes out of the depth of space, with light and confetti."""

    async def discovered(self, key, name, what, count, title, big=False, more=False, crowned=False):
        """big: with music and confetti all over the screen; crowned: a challenge was won. Returns "galaxy", "share", "next" or "" (closed)."""
        app = self.app
        self.close_quietly()
        self.alive, self.skip, self.fast, self.over, self.brief, self.still = True, False, True, False, True, app.still()
        self.answer = asyncio.get_running_loop().create_future()
        self.big = max(0.85, min(1.6, app.letter_size()))
        page = app.page
        W, H = float(page.width or 400), float(page.height or 800)
        top, bottom = app.insets()
        lying = W > H * 1.1
        size = min(W * 0.66, H * 0.36, 320.0) if not lying else min(H * 0.56, W * 0.34)
        cx, cy = (W / 2, max(top, 8) + H * 0.33) if not lying else (W * 0.27, H * 0.50)
        self.turn += 1
        self.sky = ft.Container(ft.Image(src="draw_sky.jpg", fit=ft.BoxFit.COVER), left=0, top=0, right=0, bottom=0, scale=1.05, rotate=0, animate_scale=go(26, CURVE.EASE_IN_OUT), animate_rotation=go(26, CURVE.EASE_IN_OUT))
        far = max(math.hypot(cx, H - cy), math.hypot(W - cx, cy)) * 1.1
        self.flying = [self.at(cx, cy, far, far, self.picture("draw_stars.webp", far), scale=0.3, opacity=0, rotate=k * 1.3, animate_scale=NOW, animate_opacity=NOW) for k in (0, 1)]
        rays = self.at(cx, cy, size * 1.75, size * 1.75, self.picture("draw_rays.webp", size * 1.75), scale=0, rotate=0, animate_scale=go(0.5), animate_rotation=NOW)
        burst = self.at(cx, cy, size * 1.9, size * 1.9, self.picture("draw_burst.webp", size * 1.9), scale=0.15, opacity=0, animate_scale=NOW, animate_opacity=NOW)
        world = self.at(cx, cy, size, size, self.picture(f"world_{key}.webp", size), scale=0.02, opacity=0, animate_scale=NOW, animate_opacity=go(0.25))
        wide = size * 0.36
        crown = self.at(cx - size * 0.02, cy - size * 0.30 - wide * 0.28, wide, wide * 1.136, self.picture("draw_crown_worn.webp", wide, wide * 1.136), rotate=-0.10, offset=ft.Offset(0, -(cy + wide) / (wide * 1.136)), animate_offset=go(0.9, CURVE.BOUNCE_OUT))
        room = min(W - 36, 520.0) if not lying else W * 0.50
        said = [self.text(title, 15, GOLD, ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER), ft.Text(name, size=fits(name, room * 0.96, 38, 18, self.big), color="white", weight=ft.FontWeight.W_900, text_align=ft.TextAlign.CENTER, style=app.ON_SKY),
                ft.Text(what, size=17 / self.big, color="white", weight=ft.FontWeight.W_600, text_align=ft.TextAlign.CENTER, style=app.ON_SKY)] + ([self.text(count, 13, SOFT, ft.FontWeight.W_600, text_align=ft.TextAlign.CENTER)] if count else [])
        wx = (W - room) / 2 if not lying else W * 0.47
        words = ft.Container(ft.Column(said, spacing=3, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH), left=wx, width=room, top=cy + size / 2 + 12 if not lying else max(top, 8) + H * 0.14, scale=0, animate_scale=go(0.45, CURVE.EASE_OUT_BACK), ignore_interactions=True)

        def pick(value):
            def go_on(e):
                if not self.answer.done():
                    self.answer.set_result(value)
            return go_on
        buttons = [app.gold_button("My galaxy", ft.Icons.PUBLIC_ROUNDED, pick("galaxy")),
                   ft.Row([app.wide_button("Share", ft.Icons.IOS_SHARE_ROUNDED, "#8E24AA", pick("share"), expand=True), app.wide_button("Next" if more else "Go on", ft.Icons.ARROW_FORWARD_ROUNDED if more else ft.Icons.CHECK_ROUNDED, "#2E8B57", pick("next"), expand=True)], spacing=10)]
        feet = ft.Container(ft.Column(buttons, spacing=10, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH), left=wx, width=room, bottom=bottom + 22, opacity=0, animate_opacity=go(0.4))
        self.sound = app.round_button(ft.Icons.VOLUME_UP_ROUNDED if app.sound_on() else ft.Icons.VOLUME_OFF_ROUNDED, self.toggle_sound, "Sound on or off", GOLD)
        fall_wide = max(W * 1.04, 430.0)
        fall = self.at(W / 2, fall_wide * 0.694, fall_wide, fall_wide * 1.388, self.picture("draw_confetti_near.webp", fall_wide, fall_wide * 1.388), offset=ft.Offset(0, -1.05), animate_offset=NOW)
        tap = ft.Container(left=0, top=0, right=0, bottom=0, on_click=self.on_skip)
        self.root = ft.Stack([self.sky, *self.flying, rays, world, *([crown] if crowned else []), burst, words, fall, tap, feet, ft.Container(self.sound, right=16, top=max(top, 8) + 6)], expand=True, key=f"world{self.turn}")
        self.box.content, self.box.visible = self.root, True
        app.opened()
        await asyncio.sleep(0.25)
        if app.motion() and not self.still:
            self.later(self.fly())
            self.sky.scale, self.sky.rotate = 1.12, 0.03
            self.show()
            app.play("draw_spin_c")
            await self.wait(1.25)
        self.fast = False
        world.opacity = 1
        world.animate_scale, world.scale = go(0.9, CURVE.EASE_OUT_BACK), 1
        app.play("draw_hit_a", wait=0.18)
        self.show()
        await self.wait(0.38)
        crown.offset = ft.Offset(0, 0)
        app.buzz()
        rays.scale, words.scale = 1, 1
        if self.still:
            burst.scale = 1
        else:
            rays.animate_rotation, rays.rotate = go(90, CURVE.LINEAR), 14
            burst.opacity = 1
            burst.animate_scale, burst.scale = go(1.3, CURVE.EASE_OUT_CIRC), 1.15
        self.show()
        if not self.still:
            await asyncio.sleep(0.07)
            burst.animate_opacity, burst.opacity = go(1.5, CURVE.EASE_IN_CUBIC), 0
            self.show(burst)
        if big:
            if not self.still:
                fall.animate_offset, fall.offset = go(5.5, CURVE.LINEAR), ft.Offset(0, H / (fall_wide * 1.388) + 0.05)
                self.show(fall)
            await app.start_music("draw_final")
        await self.wait(0.9)
        self.over, self.skip = True, False
        self.root.controls.remove(tap)
        feet.opacity = 1
        self.show()
        answer = await self.answer
        return answer

    def leave(self):
        """The phone's back key, when the world is there."""
        if not self.answer.done():
            self.answer.set_result("")
