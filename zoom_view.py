"""An open file that gets larger and smaller with two fingers.

On a phone the phone does it by itself (build_tools/zoom_view.dart): two fingers always mean larger or smaller,
one finger always scrolls. The view keeps its own measures: at 200% it simply is half as wide and half as high,
and the phone shows it twice as large. So everything that is drawn or tapped in it works as before.
"""
from typing import Optional

import flet as ft


@ft.control("ZoomView")
class NativeZoom(ft.LayoutControl):
    content: Optional[ft.Control] = None
    zoom: ft.Number = 1.0
    least: ft.Number = 0.5
    most: ft.Number = 4.0
    wraps: bool = False
    on_zoom: Optional[ft.ControlEventHandler["NativeZoom"]] = None


class ZoomView:
    """view: put this on the page. told(seen): called when the size has changed, with {"zoom", "across", "down",
    "tall"}: how large it is, how far its lists are scrolled, and how much of the file is in view (in the
    measures of the file)."""

    def __init__(self, page, content, zoom=1.0, least=0.5, most=4.0, wraps=False, told=None):
        self.page, self.zoom, self.least, self.most, self.told = page, zoom, least, most, told
        self.native = not page.web
        if self.native:
            self.control = NativeZoom(content=content, zoom=zoom, least=least, most=most, wraps=wraps, on_zoom=self._seen)
            self.view = ft.Container(self.control, expand=True)
        else:  # in a browser (only for trying things out) Flet's own two-finger gesture has to do
            self.size, self.start = ((page.width or 400) - 16, (page.height or 800) - 190), 1.0
            self.control = ft.Container(content, left=0, top=0)
            self.view = ft.Container(ft.GestureDetector(ft.Stack([self.control], clip_behavior=ft.ClipBehavior.HARD_EDGE), on_scale_start=self._begin, on_scale_update=self._move, on_scale_end=self._end),
                                     expand=True, on_size_change=self._sized)
            self._lay()

    def set(self, zoom):
        """A button: larger or smaller around the middle of the screen."""
        self.zoom = max(self.least, min(self.most, zoom))
        if self.native:
            self.control.zoom = self.zoom
            self.control.update()
        else:
            self._lay()
            self.control.update()
            self._say()

    def _seen(self, e):
        seen = e.data if isinstance(e.data, dict) else {}
        if seen.get("zoom"):
            self.zoom = self.control.zoom = float(seen["zoom"])
            if self.told is not None:
                self.told(seen)

    # ---- the browser
    def _lay(self):
        wide, high = self.size
        self.control.width, self.control.height = wide / self.zoom, high / self.zoom
        self.control.scale = ft.Scale(scale=self.zoom, alignment=ft.Alignment(-1, -1))

    def _say(self):
        if self.told is not None:
            self.told({"zoom": self.zoom, "across": 0.0, "down": 0.0, "tall": self.size[1] / self.zoom})

    def _sized(self, e):
        if e.width and e.height and (abs(e.width - self.size[0]) > 1 or abs(e.height - self.size[1]) > 1):
            self.size = (e.width, e.height)
            self._lay()
            self.control.update()

    def _begin(self, e):
        self.start = self.zoom

    def _move(self, e):
        if (e.pointer_count or 1) > 1:
            self.zoom = max(self.least, min(self.most, self.start * (e.scale or 1)))
            self._lay()
            self.control.update()

    def _end(self, e):
        if abs(self.zoom - self.start) > 0.001:
            self.zoom = 1.0 if abs(self.zoom - 1) < 0.06 else self.zoom
            self._lay()
            self.control.update()
            self._say()
