"""PDF files on the "Office files" pages: the pages as pictures, words you tap to change, boxes to fill in.

The pages are drawn by the phone itself (Android's PdfRenderer), so they look exactly as in any other PDF
reader. pdf_files.py reads and changes what is in the file; it is loaded a moment later, so a file is on the
screen at once."""
import asyncio
import io
import os
import shutil
import tempfile
import threading

import flet as ft

from office_files import NeedsPassword, OfficeError

HEAD, GAP = 30, 10       # the line above every page, and the room under it
MANY = 120               # pages put on the screen at a time
BLACK, BLUE, RED = b"0 g", b"0.05 0.2 0.65 rg", b"0.8 0.1 0.1 rg"


class Drawer:
    """Draws pages: with Android's own PDF drawing on a phone, with pypdfium2 on a computer (for tests)."""
    in_use = set()

    def __init__(self):
        base = os.getenv("FLET_APP_STORAGE_TEMP") or ""
        if os.path.isdir(base):  # what is left of files that were open when the phone closed the app
            for name in os.listdir(base):
                if name.startswith("pdf_") and os.path.join(base, name) not in self.in_use:
                    shutil.rmtree(os.path.join(base, name), ignore_errors=True)
        self.folder = tempfile.mkdtemp(prefix="pdf_", dir=base if os.path.isdir(base) else None)
        self.in_use.add(self.folder)
        self.lock = threading.Lock()  # Android's drawing does one thing at a time
        self.path = self.open = None

    def _pages_of(self, path):
        """The opened file, kept for the next page."""
        if self.path == path:
            return self.open
        self._close()
        if os.getenv("ANDROID_ARGUMENT") or os.path.isdir("/system/framework"):
            from jnius import autoclass
            holder = autoclass("android.os.ParcelFileDescriptor").open(autoclass("java.io.File")(path), 0x10000000)  # read only
            try:
                self.open = ("phone", autoclass("android.graphics.pdf.PdfRenderer")(holder), holder)
            except Exception:
                holder.close()
                raise
        else:
            import pypdfium2
            self.open = ("computer", pypdfium2.PdfDocument(path), None)
        self.path = path
        return self.open

    def _close(self):
        if self.open:
            _kind, file, holder = self.open
            try:
                file.close()
                if holder is not None:
                    holder.close()
            except Exception:
                pass
        self.path = self.open = None

    def close(self):
        with self.lock:
            self._close()
            shutil.rmtree(self.folder, ignore_errors=True)
            self.in_use.discard(self.folder)

    def write(self, name, data):
        path = os.path.join(self.folder, name)
        with self.lock:
            if self.path == path:
                self._close()
            with open(path, "wb") as f:
                f.write(data)
        return path

    def sizes(self, path, most=40):
        """[(width, height)] of the pages in points; the pages after the first 40 count as large as the first."""
        with self.lock:
            kind, file, _holder = self._pages_of(path)
            out = []
            if kind == "computer":
                return [file[i].get_size() for i in range(len(file))]
            n = file.getPageCount()
            for i in range(min(n, most)):
                page = file.openPage(i)
                out.append((float(page.getWidth()), float(page.getHeight())))
                page.close()
            return out + [out[0]] * (n - len(out))

    def draw(self, path, i, wide):
        """(picture, width, height) of a page."""
        with self.lock:
            kind, file, _holder = self._pages_of(path)
            if kind == "computer":
                page = file[i]
                w, h = page.get_size()
                scale = min(wide / w, (9_000_000 / (w * h)) ** 0.5)
                out = io.BytesIO()
                picture = page.render(scale=scale, draw_annots=False, may_draw_forms=False).to_pil().convert("RGB")
                picture.save(out, "JPEG", quality=90)
                return out.getvalue(), w, h
            from jnius import autoclass
            page = file.openPage(i)
            try:
                w, h = float(page.getWidth()), float(page.getHeight())
                scale = min(wide / w, (9_000_000 / (w * h)) ** 0.5)  # never more than a phone's memory can hold
                Bitmap = autoclass("android.graphics.Bitmap")
                picture = Bitmap.createBitmap(max(1, round(w * scale)), max(1, round(h * scale)), autoclass("android.graphics.Bitmap$Config").ARGB_8888)
                # White paper. (Not eraseColor: newer phones have it twice, for two kinds of numbers, and the wrong one gets chosen.)
                autoclass("android.graphics.Canvas")(picture).drawRGB(255, 255, 255)
                page.render(picture, None, None, 1)
            finally:
                page.close()
            path = os.path.join(self.folder, "page.jpg")
            stream = autoclass("java.io.FileOutputStream")(path)
            try:
                picture.compress(autoclass("android.graphics.Bitmap$CompressFormat").JPEG, 92, stream)
            finally:
                stream.close()
                picture.recycle()
            with open(path, "rb") as f:
                return f.read(), w, h


class PdfFile:
    """An open PDF: what the screen shows of it, and (a moment later) what can be changed in it."""
    kind, slides = "pdf", False

    def __init__(self, data, password="", fonts=None):
        self.data, self.model, self.trouble, self.fonts = data, None, "", fonts
        self.reading = threading.Lock()
        self.unlocked = False
        self.drawer = Drawer()
        try:
            self.path = self.drawer.write("all.pdf", data)
            sizes = None
            if not password:
                try:
                    sizes = self.drawer.sizes(self.path)
                except Exception:  # locked, or damaged: perhaps the other way in works
                    sizes = None
            if not sizes:
                self.load(password)
                if self.model is None:
                    raise OfficeError("This PDF is damaged and can't be opened.")
                self.data, self.unlocked = self.model.save(), bool(password)
                self.path = self.drawer.write("all.pdf", self.data)
                try:
                    sizes = self.drawer.sizes(self.path)
                except Exception as ex:
                    raise OfficeError("This PDF is damaged and can't be shown.") from ex
            self.first_sizes = sizes
        except BaseException:
            self.drawer.close()
            raise

    def load(self, password=""):
        """Gets everything ready for changes. Waits when that is already going on."""
        with self.reading:
            if self.model is None and not self.trouble:
                import pdf_files
                pdf_files.OwnFont.folder = self.fonts
                try:
                    model = pdf_files.Pdf(self.data, password)
                    for n, page in enumerate(model.pages):
                        page.origin, page.fresh = n, page.version
                    self.notes = model.has_notes
                    self.model = model
                except NeedsPassword:
                    raise
                except OfficeError as ex:
                    self.trouble = str(ex)
                    if password:
                        raise
                except (RecursionError, MemoryError):
                    self.trouble = "This PDF is too much for this phone to change. You can read it here."
        return self.model

    @property
    def sizes(self):
        return [p.size for p in self.model.pages] if self.model is not None else self.first_sizes

    def look_of(self, i):
        """What a picture of page i was made from; another answer means it has to be drawn again."""
        if self.model is None:
            return ("file", i)
        page = self.model.pages[i]
        if page.version == page.fresh and not self.notes[page.origin]:
            return ("file", page.origin)
        return ("page", page.origin, page.version)

    def draw(self, i, wide):
        look = self.look_of(i)
        if look[0] == "file":
            return self.drawer.draw(self.path, look[1], wide)
        return self.drawer.draw(self.drawer.write(f"page{look[1]}.pdf", self.model.alone(i)), 0, wide)

    @property
    def can_undo(self):
        return self.model is not None and self.model.can_undo

    def undo(self):
        return self.model.undo()

    def find(self, words, most=60):
        return self.model.find(words, most) if self.model is not None else []

    def save(self):
        return self.model.save() if self.model is not None else self.data

    def close(self):
        self.drawer.close()


def paper_colour(picture, box, scale):
    """The colour of the paper around some words, taken from the picture of the page: (r, g, b) from 0 to 1."""
    try:
        from PIL import Image
        with Image.open(io.BytesIO(picture)) as im:
            left, top, right, bottom = (int(x * scale) for x in box)
            left, top, right, bottom = max(0, left - 6), max(0, top - 6), min(im.width, right + 7), min(im.height, bottom + 7)
            part = im.crop((left, top, right, bottom)).convert("RGB")
            w, h = part.size
            edge = [part.getpixel((x, y)) for x in range(0, w, max(1, w // 40)) for y in (0, 1, h - 2, h - 1)] + [part.getpixel((x, y)) for y in range(h) for x in (0, 1, w - 2, w - 1)]
            edge.sort(key=sum)
            r, g, b = edge[len(edge) * 3 // 5]
            return r / 255, g / 255, b / 255
    except Exception:
        return 1.0, 1.0, 1.0


def _dark_rows(picture, x, y, x2, y2, scale):
    """(how dark every row of a piece of the picture is, from 0 to 1; the height where it begins, in dots)"""
    from PIL import Image
    with Image.open(io.BytesIO(picture)) as im:
        left, top = max(0, int(x * scale)), max(0, int(y * scale))
        part = im.crop((left, top, min(im.width, int(x2 * scale)), min(im.height, int(y2 * scale)))).convert("L")
    dots = sorted(part.resize((max(1, part.width // 4), max(1, part.height // 4))).getdata())
    white = dots[len(dots) * 3 // 4]
    rows = part.point(lambda z: 255 if abs(z - white) > 45 else 0).convert("F").resize((1, part.height), Image.BOX).getdata()
    return [z / 255 for z in rows], top


def _runs(rows, least):
    """[(first, end)] of the rows that are darker than this."""
    out, start = [], None
    for k, dark in enumerate([*rows, 0]):
        if dark > least and start is None:
            start = k
        elif dark <= least and start is not None:
            out.append((start, k))
            start = None
    return out


def ruled_line(picture, x, y, scale):
    """The height of a line to write on (________ or ........) close to this place, or None."""
    try:
        rows, top = _dark_rows(picture, x - 3, y - 13, x + 45, y + 9, scale)
        here = y * scale - top
        room = max(3, int(3 * scale))
        thin = [(a, b) for a, b in _runs(rows, 0.12) if b - a <= max(2, 2.2 * scale) and max(rows[a:b]) > 0.2 and a > 1
                and max(rows[max(0, a - room):a - 1] + rows[b + 1:b + room], default=0) < 0.06]  # nothing above or under it: not a letter
        return (top + min(thin, key=lambda z: abs(z[0] - here))[0]) / scale if thin else None
    except Exception:
        return None


def print_line(picture, x, y, scale):
    """(size of the letters, height of the middle) of the printed line at this place of a photo, or None."""
    try:
        rows, top = _dark_rows(picture, x - 50, y - 30, x + 90, y + 30, scale)
        lines = _runs(rows, 0.012)
        here = y * scale - top
        good = [(a, b) for a, b in lines if a > 0 and b < len(rows) and 4.5 * scale <= b - a <= 34 * scale]
        a, b = min(good, key=lambda z: max(z[0] - here, here - z[1], 0))
        if max(a - here, here - b, 0) > 16 * scale:
            return None
        return max(7.0, min(36.0, (b - a) / scale / 0.92)), (top + (a + b) / 2) / scale if a - 3 <= here <= b + 3 else None
    except Exception:
        return None


def ink_boxes(picture, lines, others, scale, paper, far):
    """Where the ink of these lines really ends. The unseen words over a photo often stand a little beside the
    printed ones, so a patch as large as those would leave bits of letters behind. lines: [(box, size of the
    letters)], others: the boxes of the other words; everything in points, as you see the page. far: how far
    to look to the left and the right, in letters."""
    try:
        from PIL import Image
        with Image.open(io.BytesIO(picture)) as im:
            grey = im.convert("L")
    except Exception:
        return [None] * len(lines)
    white, out = (0.299 * paper[0] + 0.587 * paper[1] + 0.114 * paper[2]) * 255, []

    def grow(at, end, step, gap, has):
        """Goes on from an edge until there is no more ink. Stays when the ink goes on for ever: that is a line, not a letter."""
        last, empty, k = at, 0, at
        while k != end:
            if has(k if step > 0 else k - 1):
                last, empty = k + step, 0
            else:
                empty += 1
                if empty >= gap:
                    return last
            k += step
        return last if empty else at
    for (left, top, right, bottom), size in lines:
        beside = [o for o in others if o[1] < bottom - 0.3 * size and o[3] > top + 0.3 * size]
        above = [o for o in others if o[0] < right and o[2] > left]
        limit = (max([left - far * size, 0] + [o[2] for o in beside if o[2] <= left + 0.3 * size]), max([top - 0.4 * size, 0] + [o[3] for o in above if o[3] <= top + 0.3 * size]),
                 min([right + far * size, grey.width / scale] + [o[0] for o in beside if o[0] >= right - 0.3 * size]), min([bottom + 0.3 * size, grey.height / scale] + [o[1] for o in above if o[1] >= bottom - 0.3 * size]))
        limit = min(limit[0], left), min(limit[1], top), max(limit[2], right), max(limit[3], bottom)
        x0, y0, x1, y1 = (int(z * scale) for z in limit)
        ink = grey.crop((x0, y0, x1, y1)).point(lambda z: 255 if abs(z - white) > 45 else 0)
        l, t, r, b = max(0, int(left * scale) - x0), max(0, int(top * scale) - y0), min(ink.width, int(right * scale) - x0), min(ink.height, int(bottom * scale) - y0)
        if r - l < 2 or b - t < 2:
            out.append(None)
            continue
        gap = max(2, round(0.26 * size * scale))
        r = grow(r, ink.width, 1, gap, lambda k: ink.crop((k, t, k + 1, b)).getbbox())
        l = grow(l, 0, -1, gap, lambda k: ink.crop((k, t, k + 1, b)).getbbox())
        t = grow(t, 0, -1, 1, lambda k: ink.crop((l, k, r, k + 1)).getbbox())
        b = grow(b, ink.height, 1, 1, lambda k: ink.crop((l, k, r, k + 1)).getbbox())
        out.append(((x0 + l - 1) / scale, (y0 + t - 1) / scale, (x0 + r + 1) / scale, (y0 + b + 1) / scale))
    return out


class PdfPart:
    """What OfficePages does when the open file is a PDF."""

    def _pdf_start(self):
        """A PDF was opened."""
        self.zoom, self.offset, self.aside, self.seen_page = 1.0, 0.0, 0.0, 0
        self.sheets, self.first, self.writing, self.moving, self.over_print, self.on_rule = [], 0, False, False, None, False
        self.pencil = {"size": None, "fill": BLACK, "bold": False}
        self.pdf_task = None

    # ---------------------------------------------------------------- the pages
    def _pdf_wide(self):
        return ((self.app.page.width or 400) - 16) * self.zoom

    def _pdf_view(self):
        doc, wide = self.doc, self._pdf_wide()
        sizes = doc.sizes
        self.first = max(0, min(self.first, (len(sizes) - 1) // MANY * MANY))
        self.sheets = []
        items, y = [], 0
        if self.first:
            items.append(self._pdf_more(f"Pages {max(1, self.first - MANY + 1)} to {self.first}", -MANY))
            y += 46
        for i in range(self.first, min(len(sizes), self.first + MANY)):
            w, h = sizes[i]
            high = max(20, wide * h / max(1, w))
            items.append(self._pdf_page(i, wide, high))
            self.sheets[-1]["y"] = y
            y += HEAD + high + GAP
        if self.first + MANY < len(sizes):
            items.append(self._pdf_more(f"Pages {self.first + MANY + 1} to {min(len(sizes), self.first + 2 * MANY)}", MANY))
        self.rows_list = ft.ListView(items, expand=True, spacing=0, padding=0, on_scroll=self._pdf_scrolled, scroll_interval=200)
        inside = self.rows_list
        self.sideways = None
        if self.zoom > 1.01:
            self.sideways = ft.Row([ft.Container(self.rows_list, width=wide)], scroll=ft.ScrollMode.AUTO, expand=True, vertical_alignment=ft.CrossAxisAlignment.STRETCH,
                                   spacing=0, on_scroll=self._pdf_scrolled_aside, scroll_interval=200)
            inside = self.sideways
        self.pinch_box = ft.Container(inside, expand=True, scale=1)
        view = ft.GestureDetector(self.pinch_box, expand=True, on_scale_start=self._pinch_start, on_scale_update=self._pinch_move, on_scale_end=self._pinch_end)
        self._pdf_want()
        return ft.Container(view, expand=True, border_radius=8, clip_behavior=ft.ClipBehavior.ANTI_ALIAS)

    def _pdf_more(self, text, step):
        async def go(e):
            if not await self.commit():
                return
            self.first, self.sel, self.offset = self.first + step, None, 0.0
            self.build()
            self.app.redraw()
        return ft.Container(ft.TextButton(content=ft.Text(text, color=self.app.GOLD, weight=ft.FontWeight.BOLD, size=13), on_click=go), height=46, alignment=ft.Alignment(0, 0))

    def _pdf_page(self, i, wide, high):
        """One page: a line with its number, and the picture with room for frames over it."""
        app = self.app
        paper = "#E4DEEC" if self.night else "#FFFFFF"
        sheet = {"n": i, "wide": wide, "high": high, "look": None, "picture": None, "scale": 1.0, "boxes": None}
        sheet["paper"] = ft.Container(width=wide, height=high, bgcolor=paper, alignment=ft.Alignment(0, 0),
                                      content=ft.Text(f"Page {i + 1}", size=13, color="#8A8194"))
        sheet["frame"] = ft.Container(visible=False, left=0, top=0, width=1, height=1, border=ft.Border.all(2, "#E0A800"), border_radius=4, bgcolor=ft.Colors.with_opacity(0.10, "#FFC400"))
        sheet["stack"] = ft.Stack([sheet["paper"], sheet["frame"]], width=wide, height=high)

        async def tapped(e):
            await self._pdf_tap(sheet, e.local_position.x, e.local_position.y)

        async def menu(e):
            await self.pdf_page_menu(sheet["n"])
        sheet["label"] = ft.Text(f"Page {i + 1}", size=12, color="#F1EAFB", weight=ft.FontWeight.BOLD, style=app.ON_SKY)
        self.sheets.append(sheet)
        self._pdf_frame(sheet)
        return ft.Container(ft.Column([
            ft.Container(ft.Row([sheet["label"], ft.IconButton(icon=ft.Icons.MORE_HORIZ_ROUNDED, icon_color="#F1EAFB", icon_size=20, tooltip="This page", on_click=menu, width=40, height=HEAD, padding=0)],
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN, spacing=0), height=HEAD, width=min(wide, (app.page.width or 400) - 16), padding=ft.Padding(left=6, right=0, top=0, bottom=0)),
            ft.GestureDetector(sheet["stack"], on_tap_up=tapped)], spacing=0, tight=True), height=HEAD + high + GAP)

    def _pdf_scrolled(self, e):
        self.offset, self.tall = e.pixels, e.viewport_dimension
        self._pdf_want()

    def _pdf_scrolled_aside(self, e):
        self.aside = e.pixels

    def _pdf_in_view(self):
        """The pages you can see now, and the ones next to them."""
        tall = getattr(self, "tall", 0) or (self.app.page.height or 800)
        a, b = self.offset, self.offset + tall
        hits = [k for k, s in enumerate(self.sheets) if s["y"] < b and s["y"] + HEAD + s["high"] > a]
        if not hits:
            return []
        middle = min(hits, key=lambda k: abs(self.sheets[k]["y"] + self.sheets[k]["high"] / 2 - (a + b) / 2))
        near = [k for k in (hits[-1] + 1, hits[0] - 1) if 0 <= k < len(self.sheets)]
        page = self.sheets[middle]["n"]
        if page != self.seen_page:
            self.seen_page = page
            if self.sel is None and getattr(self, "page_hint", None) is not None:
                self.page_hint.value = self._pdf_hint()
                self.app.refresh(self.page_hint)
        return sorted(hits, key=lambda k: abs(k - middle)) + near

    def _pdf_want(self):
        """Makes sure the pages in view get drawn."""
        if self.pdf_task is None or self.pdf_task.done():
            self.pdf_task = asyncio.create_task(self._pdf_paint())

    def _pdf_dots(self, wide):
        """How sharp a picture has to be for this screen."""
        try:
            ratio = float(self.app.page.media.device_pixel_ratio or 0) or 2.6
        except Exception:
            ratio = 2.6
        return int(min(2200, max(700, wide * min(ratio, 3.2))))

    async def _pdf_paint(self):
        doc = self.doc
        await asyncio.sleep(0.02)
        while self.doc is doc:
            sheets, todo = self.sheets, None
            for k in self._pdf_in_view():
                sheet = sheets[k]
                if sheet["look"] != doc.look_of(sheet["n"]):
                    todo = sheet
                    break
            if todo is None:
                break
            look = doc.look_of(todo["n"])
            try:
                async with self.lock:
                    data, w, h = await asyncio.to_thread(doc.draw, todo["n"], self._pdf_dots(todo["wide"]))
            except Exception as ex:
                self.app.remember_problem("PDF page", ex, self.entry["name"] if self.entry else "")
                todo["look"] = look
                todo["paper"].content = ft.Text("This page can't be drawn.", size=13, color="#8A8194")
                self.app.refresh(todo["paper"])
                continue
            if self.doc is not doc:
                return
            if self.sheets is not sheets:
                continue
            todo["look"], todo["picture"] = look, data
            todo["scale"] = self._pdf_dots(todo["wide"]) / max(1, w)
            high = todo["wide"] * h / max(1, w)
            if abs(high - todo["high"]) > 1.5:  # another shape than the first page
                self._pdf_reshape(todo, high)
            # At night the paper is a little darker than white, so it doesn't blind you.
            todo["paper"].content = ft.Image(src=data, width=todo["wide"], height=todo["high"], fit=ft.BoxFit.FILL, gapless_playback=True,
                                             color="#E4DEEC" if self.night else None, color_blend_mode=ft.BlendMode.MODULATE if self.night else None)
            await self._pdf_boxes(todo)
            self.app.refresh(todo["stack"])
            self._pdf_forget_far()

    def _pdf_reshape(self, sheet, high):
        more = high - sheet["high"]
        sheet["high"] = high
        for thing in (sheet["paper"], sheet["stack"]):
            thing.height = high
        k = self.sheets.index(sheet)
        for s in self.sheets[k + 1:]:
            s["y"] += more
        holder = self.rows_list.controls[k + (1 if self.first else 0)]
        holder.height = HEAD + high + GAP
        self.app.refresh(holder)

    def _pdf_forget_far(self):
        """Pictures of pages far away are let go; they are drawn again when you come back."""
        near = self._pdf_in_view()
        if near:
            a, b = min(near) - 5, max(near) + 5
            for k, s in enumerate(self.sheets):
                if s["picture"] is not None and not a <= k <= b:
                    s["look"] = s["picture"] = None
                    s["paper"].content = ft.Text(f"Page {s['n'] + 1}", size=13, color="#8A8194")
                    self.app.refresh(s["paper"])

    async def _pdf_boxes(self, sheet):
        """Shows where a form can be filled in."""
        model = self.doc.model
        if model is None or model.form is None or model.read_only:
            return
        async with self.lock:
            boxes = await asyncio.to_thread(model.boxes, sheet["n"])
        page, k = model.pages[sheet["n"]], sheet["wide"] / model.pages[sheet["n"]].size[0]
        sheet["boxes"], marks = [], []
        for box in boxes:
            a, b, c, d = (x * k for x in page.seen_box(box.rect))
            sheet["boxes"].append((a, b, c, d, box))
            marks.append(ft.Container(left=a, top=b, width=max(4, c - a), height=max(4, d - b), bgcolor=ft.Colors.with_opacity(0.13, "#1E88E5"), border_radius=2))
        sheet["stack"].controls = [sheet["paper"], *marks, sheet["frame"]]

    async def _pdf_ready(self):
        """Waits until the file can be changed; tells you why when it can't."""
        doc = self.doc
        if doc.model is None and not doc.trouble:
            slow = asyncio.create_task(self._pdf_patience(doc))
            try:
                await asyncio.to_thread(doc.load)
            except Exception as ex:
                if not isinstance(ex, OfficeError):
                    self.app.remember_problem("PDF file", ex, self.entry["name"])
                doc.trouble = doc.trouble or (str(ex) if isinstance(ex, OfficeError) else "Something in this PDF is not understood by the app, so it can't be changed here.")
            slow.cancel()
        if doc is not self.doc:
            return False
        if doc.model is None:
            self.app.snack(doc.trouble, color="#C62828", seconds=5)
            return False
        return True

    async def _pdf_patience(self, doc):
        await asyncio.sleep(1.0)
        if doc is self.doc:
            self.app.snack("Reading the words of this PDF...", seconds=3)

    async def pdf_get_ready(self):
        """After the pages are on the screen: gets the words, so the first tap is quick."""
        doc = self.doc
        await asyncio.sleep(0.8)
        try:
            await asyncio.to_thread(doc.load)
        except Exception as ex:
            if not isinstance(ex, OfficeError):
                self.app.remember_problem("PDF file", ex, self.entry["name"] if self.entry else "")
            doc.trouble = doc.trouble or (str(ex) if isinstance(ex, OfficeError) else "Something in this PDF is not understood by the app, so it can't be changed here.")
        if doc is self.doc and doc.model is not None:
            self._pdf_want()  # pages with boxes and notes look different now
            page = self.seen_page
            async with self.lock:
                await asyncio.to_thread(doc.model.words, min(page, len(doc.model.pages) - 1))

    # ---------------------------------------------------------------- larger and smaller
    def _pinch_start(self, e):
        self.pinch = {"scale": 1.0, "x": e.local_focal_point.x, "y": e.local_focal_point.y, "two": False, "shown": 1.0}

    def _pinch_move(self, e):
        now = getattr(self, "pinch", None)
        if now is None or (e.pointer_count or 1) < 2:
            return
        now["two"], now["scale"] = True, e.scale or 1.0
        if abs(now["scale"] - now["shown"]) > 0.03:
            now["shown"] = now["scale"]
            wide, tall = self.app.page.width or 400, getattr(self, "tall", 0) or 600
            self.pinch_box.scale = ft.Scale(max(0.6, min(3.0, now["scale"])), alignment=ft.Alignment(max(-1, min(1, now["x"] / wide * 2 - 1)), max(-1, min(1, now["y"] / tall * 2 - 1))))
            self.app.refresh(self.pinch_box)

    async def _pinch_end(self, e):
        now, self.pinch = getattr(self, "pinch", None), None
        if now is None or not now["two"]:
            return
        self.pinch_box.scale = 1
        if abs(now["scale"] - 1) > 0.08:
            await self.pdf_zoom(self.zoom * now["scale"], now["x"], now["y"])
        else:
            self.app.refresh(self.pinch_box)

    async def pdf_zoom(self, zoom, x=None, y=None):
        """Draws the pages larger or smaller; the place under your fingers stays where it is."""
        zoom = max(1.0, min(4.0, zoom))
        if zoom < 1.08:
            zoom = 1.0
        if abs(zoom - self.zoom) < 0.02:
            self.app.refresh(self.pinch_box)
            return
        tall = getattr(self, "tall", 0) or 600
        x, y = (self.app.page.width or 400) / 2 if x is None else x, tall / 2 if y is None else y
        k = zoom / self.zoom
        sheet = next((s for s in reversed(self.sheets) if s["y"] <= self.offset + y), None)
        inside = (self.offset + y - sheet["y"] - HEAD) * k if sheet else 0
        aside = (self.aside + x) * k - x
        self.zoom = zoom
        place = self.sheets.index(sheet) if sheet else 0
        self.build()
        top = max(0.0, self.sheets[place]["y"] + HEAD + inside - y) if self.sheets else 0.0
        self.offset, self.aside = top, max(0.0, aside)
        self.app.refresh(self.file_body)
        await self._pdf_go(top, max(0.0, aside))
        self._pdf_want()

    async def pdf_larger(self, e=None):
        steps = (1.0, 1.6, 2.4)
        await self.pdf_zoom(next((s for s in steps if s > self.zoom + 0.1), 1.0))

    async def _pdf_go(self, top, aside=None):
        for wait in (0.05, 0.25):  # the second time for slow phones
            await asyncio.sleep(wait)
            try:
                await self.rows_list.scroll_to(offset=top, duration=0)
                if aside is not None and self.sideways is not None:
                    await self.sideways.scroll_to(offset=aside, duration=0)
            except Exception:
                pass

    # ---------------------------------------------------------------- tapping
    async def _pdf_tap(self, sheet, x, y):
        if not await self._pdf_ready():
            return
        model, i = self.doc.model, sheet["n"]
        page = model.pages[i]
        k = sheet["wide"] / page.size[0]
        if self.moving:
            return
        box = next((b for a, t, r, d, b in sheet["boxes"] or [] if a - 4 <= x <= r + 4 and t - 4 <= y <= d + 4), None)
        place = page.place(x / k, y / k)
        if box is not None and not self.writing:
            await self._pdf_box(i, box)
            return
        async with self.lock:
            await asyncio.to_thread(model.words, i)
        if self.writing:
            await self._pdf_new(i, place)
            return
        words = page.at(*place, reach=9 / k)
        if words is None:
            if self.sel is not None:
                await self.unselect()
            elif not page.found:
                self.app.snack("This page is a photo. Its words can't be changed, but you can write on it: tap Write.", seconds=4)
            return
        if model.read_only:
            self.app.snack(model.read_only, color=self.app.PURPLE_TEXT, seconds=4)
        await self._pdf_select(("words", i, words), focus=self.sel is not None and self.sel[0] == "words" and self.sel[1] == i and self.sel[2] is words and not model.read_only)

    async def _pdf_select(self, sel, focus=False):
        same = self.sel is not None and self.sel[:2] == sel[:2] and self.sel[2] is sel[2]
        if not same:
            before = self.sel
            if not await self.commit():
                return
            if before is not None and sel[0] == "words" and sel[1] == before[1]:  # the page was read again after the change
                page = self.doc.model.pages[sel[1]]
                old = sel[2]
                if old not in page.read():
                    found = [w for w in page.read() if w.text == old.text]
                    if not found:
                        return
                    a, b = old.box()[:2]
                    sel = ("words", sel[1], min(found, key=lambda w: abs(w.box()[0] - a) + abs(w.box()[1] - b)))
            self.sel, self.writing, self.moving = sel, False, False
            self.before = self.field.value = sel[2].text if sel[0] == "words" else sel[2].value if sel[0] == "box" else ""
            self._pdf_frames()
            self.paint_bar()
            self.app.refresh(self.bar)
        if focus:
            await self._focus()

    async def _pdf_new(self, i, place):
        """New words will stand here."""
        if not await self.commit():
            return
        page = self.doc.model.pages[i]
        sheet = next((s for s in self.sheets if s["n"] == i), None)
        picture = sheet["picture"] if sheet is not None else None
        found = print_line(picture, *page.seen(*place), sheet["scale"]) if picture and page.photo > 0.4 else None
        if found:  # as large as the print there, and on the same line
            size, middle = found
            self.pencil["size"] = round(size, 1)
            if middle is not None:
                place = page.place(page.seen(*place)[0], middle + 0.33 * size)
        elif self.pencil["size"] is None:
            near = sorted((abs(w.lines[0].v - place[1]) + 0.1 * abs(w.lines[0].u - place[0]), w.size) for w in page.read() if w.lines[0].angle == 0)
            self.pencil["size"] = max(8.0, min(20.0, near[0][1])) if near else 12.0
        line = ruled_line(picture, *page.seen(*place), sheet["scale"]) if picture and not (found and found[1]) else None
        self.on_rule = line is not None
        if line is not None:  # on the line, not through it
            place = page.place(page.seen(*place)[0], line - 0.14 * self.pencil["size"])
        self.sel, self.writing = ("new", i, place), False
        self.before = self.field.value = ""
        self._pdf_frames()
        self.paint_bar()
        self.app.refresh(self.bar)
        await self._focus()

    async def _pdf_box(self, i, box):
        """A box of a form: a tick changes at once, words are typed in the bar."""
        if not await self.commit():
            return
        if box.kind == "tick":
            import pdf_files
            if await self.change(lambda: pdf_files.fill_box(self.doc.model, box, not box.value)) is None:
                return
            self.sel = None
            self._pdf_frames()
            self.paint_bar()
            self.app.refresh(self.bar)
            self._changed_look()
            self._pdf_want()
            return
        await self._pdf_select(("box", i, box), focus=True)

    def pdf_one_line(self):
        """True for a box of a form that takes one line: Enter goes to the next box there."""
        return self.sel is not None and self.sel[0] == "box" and not self.sel[2].flags & 4096

    async def pdf_next_box(self):
        """Keeps what was typed and goes to the next box of the form."""
        what, i, box = self.sel
        if not await self.commit():
            return
        sheet = next((s for s in self.sheets if s["n"] == i), None)
        boxes = [b for *_place, b in (sheet or {}).get("boxes") or [] if b.kind != "tick"] if what == "box" else []
        page = self.doc.model.pages[i]
        rows = {id(b): page.seen_box(b.rect) for b in boxes}
        here = page.seen_box(box.rect)

        def after(a):  # the rest of this line, then the lines below
            same = min(a[3], here[3]) - max(a[1], here[1]) > 0.5 * min(a[3] - a[1], here[3] - here[1])
            return (0, a[0]) if same and a[0] > here[0] + 1 else (1, round(a[1] / 5), a[0]) if not same and a[1] > here[1] else None
        coming = sorted(((after(rows[id(b)]), n) for n, b in enumerate(boxes) if after(rows[id(b)])))
        if not coming:
            await self.unselect()
            return
        await self._pdf_select(("box", i, boxes[coming[0][1]]), focus=True)
        await self._pdf_bring()

    # ---- the gold frame
    def _pdf_frames(self):
        for sheet in self.sheets:
            if sheet["frame"].visible or self.sel is not None and self.sel[1] == sheet["n"]:
                self._pdf_frame(sheet)
                self.app.refresh(sheet["frame"])

    def _pdf_frame(self, sheet):
        frame = sheet["frame"]
        frame.visible = self.sel is not None and self.sel[1] == sheet["n"] and self.doc.model is not None
        if not frame.visible:
            return
        what, i, thing = self.sel
        page = self.doc.model.pages[i]
        k = sheet["wide"] / page.size[0]
        if what == "new":
            size = self.pencil["size"] or 12.0
            x, y = page.seen(*thing)
            box = (x, y - 0.8 * size, x + 4 * size, y + 0.25 * size)
        else:
            box = page.seen_box(thing.rect if what == "box" else thing.box())
        frame.left, frame.top = box[0] * k - 4, box[1] * k - 4
        frame.width, frame.height = max(12, (box[2] - box[0]) * k + 8), max(12, (box[3] - box[1]) * k + 8)

    def pdf_keyboard(self):
        """The keyboard is open: bring the words you change back into view."""
        if self.sel is not None:
            asyncio.create_task(self._pdf_bring())

    async def _pdf_bring(self, high=None):
        what, i, thing = self.sel
        sheet = next((s for s in self.sheets if s["n"] == i), None)
        if sheet is None:
            return
        page = self.doc.model.pages[i]
        k = sheet["wide"] / page.size[0]
        box = page.seen_box(thing.rect if what == "box" else thing.box()) if what != "new" else (*page.seen(*thing), *page.seen(*thing))
        top, bottom = sheet["y"] + HEAD + box[1] * k, sheet["y"] + HEAD + box[3] * k
        await asyncio.sleep(0.35)  # until the keyboard stands still
        tall = high or getattr(self, "tall", 0) or 300
        if top < self.offset + 10 or bottom > self.offset + tall - 20:
            await self._pdf_go(max(0.0, top - tall * 0.35), None if self.sideways is None else max(0.0, min(self.aside, box[0] * k - 20) if box[0] * k < self.aside else self.aside))

    # ---------------------------------------------------------------- the bar
    def _pdf_hint(self):
        n = len(self.doc.sizes)
        page = f"Page {self.seen_page + 1} of {n}. " if n > 1 else ""
        if self.writing:
            return "Tap the place where you want to write"
        return page + "Tap words to change them"

    def pdf_bar(self, small):
        """The bar while nothing is chosen."""
        app = self.app
        self.page_hint = ft.Text(self._pdf_hint(), size=12, color=app.GOLD if self.writing else app.SOFT_TEXT, expand=True, max_lines=2, weight=ft.FontWeight.BOLD if self.writing else None)

        async def write(e):
            if self.writing:
                self.writing = False
            elif await self._pdf_ready():
                if self.doc.model.read_only:
                    app.snack(self.doc.model.read_only, color=app.PURPLE_TEXT, seconds=4)
                    return
                self.writing = True
            self.paint_bar()
            app.refresh(self.bar)
        return [self.page_hint,
                ft.IconButton(icon=ft.Icons.ZOOM_OUT_ROUNDED if self.zoom > 2.2 else ft.Icons.ZOOM_IN_ROUNDED, icon_color=app.GOLD, icon_size=20, tooltip="Larger", on_click=self.pdf_larger, width=36, height=36, padding=0),
                small(ft.Icons.CLOSE_ROUNDED if self.writing else ft.Icons.EDIT_ROUNDED, "Stop" if self.writing else "Write", write),
                small(ft.Icons.SEARCH_ROUNDED, "Find", self.find)]

    def pdf_where(self):
        """What stands above the box you type in."""
        what, i, thing = self.sel
        page = f"Page {i + 1}" if len(self.doc.sizes) > 1 else ""
        if self.doc.model.read_only:
            return " · ".join(x for x in (page, "Locked: you can only read this PDF") if x)
        if what == "new":
            return " · ".join(x for x in (page, "New words") if x)
        if what == "box":
            return thing.name or "Fill in"
        if thing is self.over_print:
            return page
        return " · ".join(x for x in (page, "Your changes keep the look") if x)

    def pdf_extra(self):
        """After writing over the print of a photo: one tap hides the old print."""
        if self.sel is None or self.sel[0] != "words" or self.sel[2] is not self.over_print:
            return []

        async def hide(e):
            await self._pdf_restyle(under=True)
        return [ft.TextButton(content=ft.Text("Hide the print under it", color=self.app.GOLD, size=13, weight=ft.FontWeight.BOLD), on_click=hide, height=28,
                              style=ft.ButtonStyle(padding=ft.Padding(left=8, right=8, top=0, bottom=0)))]

    def _pdf_move_row(self):
        """Arrows to push the chosen words around."""
        app = self.app

        def push(icon, x, y, tip):
            async def go(e):
                await self._pdf_restyle(move=(x, y))
            return ft.IconButton(icon=icon, icon_color=app.GOLD, icon_size=24, tooltip=tip, on_click=go, width=46, height=42, padding=0)

        async def done(e):
            self.moving = False
            self.paint_bar()
            app.refresh(self.bar)
        return ft.Row([ft.Text("Move", size=13, color=app.SOFT_TEXT, expand=True), push(ft.Icons.ARROW_BACK_ROUNDED, -4, 0, "Left"), push(ft.Icons.ARROW_UPWARD_ROUNDED, 0, -4, "Up"),
                       push(ft.Icons.ARROW_DOWNWARD_ROUNDED, 0, 4, "Down"), push(ft.Icons.ARROW_FORWARD_ROUNDED, 4, 0, "Right"),
                       ft.Container(ft.Icon(ft.Icons.CHECK_ROUNDED, color=app.INK, size=22), width=42, height=42, border_radius=21, bgcolor=app.GOLD, alignment=ft.Alignment(0, 0), on_click=done, ink=True, tooltip="Done")],
                      spacing=4, vertical_alignment=ft.CrossAxisAlignment.CENTER)

    # ---------------------------------------------------------------- changing
    def _pdf_paper(self, i, words, under=False):
        """For words of a scanned page (or words you wrote over it): the colour of the paper behind them, and
        where the printed letters are."""
        if words is None or not (words.lines[0].ghost or under):
            return {}
        sheet = next((s for s in self.sheets if s["n"] == i), None)
        if sheet is None or sheet["picture"] is None:
            return {}
        page = self.doc.model.pages[i]
        paper = paper_colour(sheet["picture"], page.seen_box(words.box()), sheet["scale"])

        def seen(line, *room):
            corners = line.corners(*room)
            return page.seen_box((min(p[0] for p in corners), min(p[1] for p in corners), max(p[0] for p in corners), max(p[1] for p in corners)))
        straight = [abs((line.angle - page.turn + 180) % 360 - 180) < 1 for line in words.lines]
        others = [seen(line) for w in page.read() if w is not words for line in w.lines]
        found = ink_boxes(sheet["picture"], [(seen(line, 0.12, 0.27, 0.86), line.size) for line in words.lines], others, sheet["scale"], paper, 6 if under else 1.4)
        boxes = []
        for ok, box in zip(straight, found):
            if ok and box:
                (x, y), (x2, y2) = page.place(box[0], box[1]), page.place(box[2], box[3])
                boxes.append((min(x, x2), min(y, y2), max(x, x2), max(y, y2)))
            else:
                boxes.append(None)
        return {"paper": paper, "boxes": boxes}

    async def pdf_commit(self):
        """Puts what was typed on the page. False when it could not be done."""
        text = self.field.value or ""
        if self.sel is None or text == self.before:
            return True
        what, i, thing = self.sel
        model, out = self.doc.model, {}
        if what == "box":
            import pdf_files

            def work():
                pdf_files.fill_box(model, thing, text)
                out["w"] = thing
                thing.value = text
        elif what == "new":
            pencil = dict(self.pencil)

            def work():
                out["w"] = model.write(i, *thing, text, size=pencil["size"] or 12.0, fill=pencil["fill"], bold=pencil["bold"])
        else:
            paper = self._pdf_paper(i, thing)

            def work():
                out["w"] = model.change(i, thing, text, **paper)
        if model.signed and not model.can_undo:
            self.app.snack("This PDF has a digital signature. After a change it no longer counts.", seconds=5)
        if await self.change(work) is None:
            return False
        if what == "new" and model.pages[i].photo > 0.4 and out.get("w") is not None and not self.on_rule and self._pdf_over_print(i, out["w"]):
            self.over_print = out["w"]  # the bar offers to hide the old print
        self._pdf_took(i, what, out.get("w"))
        return True

    def _pdf_over_print(self, i, words):
        """True when there is print under new words on a photo. (The picture is still the one without them.)"""
        sheet = next((s for s in self.sheets if s["n"] == i), None)
        try:
            from PIL import Image
            box = self.doc.model.pages[i].seen_box(words.box())
            paper = paper_colour(sheet["picture"], box, sheet["scale"])
            with Image.open(io.BytesIO(sheet["picture"])) as im:
                part = im.crop(tuple(int(z * sheet["scale"]) for z in box)).convert("L")
            dark = sum(part.point(lambda z: 1 if abs(z - (0.299 * paper[0] + 0.587 * paper[1] + 0.114 * paper[2]) * 255) > 60 else 0).getdata())
            return dark > 0.02 * part.width * part.height
        except Exception:
            return False

    def _pdf_took(self, i, what, thing):
        """After a change: the frame around the new words, and the page drawn again."""
        self.sel = None if thing is None else ("box" if what == "box" else "words", i, thing)
        self.before = self.field.value = "" if thing is None else thing.value if what == "box" else thing.text
        self._pdf_frames()
        self._changed_look()
        self._pdf_want()

    async def _pdf_restyle(self, **how):
        """Bigger, smaller, bold, another colour, or moved."""
        if self.sel is None or self.sel[0] != "words" or not await self.commit() or self.sel is None:
            return
        _what, i, words = self.sel
        model, out, page = self.doc.model, {}, self.doc.model.pages[i]
        if "move" in how:  # as you see it: a turned page has its own up and down
            x, y = page.seen(0.0, 0.0)
            a, b = page.place(x + how["move"][0], y + how["move"][1])
            how["move"] = (a, b)
        paper = self._pdf_paper(i, words, how.get("under", False))

        def work():
            out["w"] = model.change(i, words, words.text, **how, **paper)
        if await self.change(work) is None:
            return
        self._pdf_took(i, "words", out.get("w"))
        self.paint_bar()
        self.app.refresh(self.bar)

    async def pdf_menu(self):
        """More for the chosen words."""
        app = self.app
        what, i, thing = self.sel
        rows = []

        def row(icon, text, colour, handler):
            rows.append(app.make_option_row(icon, text, colour, handler))

        async def copy(e):
            await app.copy_to_clipboard(self.field.value or "")
            app.snack("Copied.", color="#2E8B57", seconds=2)

        async def paste(e):
            text = await app.read_clipboard()
            if text:
                self.field.value = text
                app.refresh(self.field)
        if self.field.value:
            row(ft.Icons.COPY_ROUNDED, "Copy", "#1E88E5", copy)
        row(ft.Icons.PASTE_ROUNDED, "Paste", "#1E88E5", paste)
        if what == "new":
            def pencil(**new):
                async def go(e):
                    self.pencil.update(new)
                    self._pdf_frames()
                return go
            size = self.pencil["size"] or 12.0
            row(ft.Icons.TEXT_INCREASE_ROUNDED, "Bigger letters", "#8E24AA", pencil(size=min(60.0, size * 1.2)))
            row(ft.Icons.TEXT_DECREASE_ROUNDED, "Smaller letters", "#8E24AA", pencil(size=max(5.0, size / 1.2)))
            row(ft.Icons.FORMAT_BOLD_ROUNDED, "Not bold" if self.pencil["bold"] else "Bold", "#8E24AA", pencil(bold=not self.pencil["bold"]))
            for text, fill, colour in (("Black", BLACK, "#222222"), ("Blue", BLUE, "#0D47A1"), ("Red", RED, "#C62828")):
                if fill != self.pencil["fill"]:
                    row(ft.Icons.PALETTE_ROUNDED, text, colour, pencil(fill=fill))
        elif what == "words" and not self.doc.model.read_only:
            bold = thing.lines[0].glyphs[0].look.font.bold

            def style(**how):
                async def go(e):
                    await self._pdf_restyle(**how)
                return go

            async def move(e):
                if await self.commit() and self.sel is not None:
                    self.moving = True
                    self.paint_bar()
                    app.refresh(self.bar)

            async def out(e):
                self.field.value = ""
                await self.save_here()
            row(ft.Icons.TEXT_INCREASE_ROUNDED, "Bigger letters", "#8E24AA", style(grow=1.12))
            row(ft.Icons.TEXT_DECREASE_ROUNDED, "Smaller letters", "#8E24AA", style(grow=1 / 1.12))
            row(ft.Icons.FORMAT_BOLD_ROUNDED, "Not bold" if bold else "Bold", "#8E24AA", style(bold=not bold))
            for text, fill, colour in (("Black", BLACK, "#222222"), ("Blue", BLUE, "#0D47A1"), ("Red", RED, "#C62828")):
                row(ft.Icons.PALETTE_ROUNDED, text, colour, style(fill=fill))
            if self.doc.model.pages[i].photo > 0.4 and not thing.lines[0].ghost:
                row(ft.Icons.LAYERS_CLEAR_ROUNDED, "Hide the print under it", "#2E8B57", style(under=True))
            row(ft.Icons.OPEN_WITH_ROUNDED, "Move", "#2E8B57", move)
            row(ft.Icons.DELETE_OUTLINE_ROUNDED, "Take it out", "#C62828", out)
        elif what == "box" and thing.options:
            def choose(option):
                async def go(e):
                    self.field.value = option
                    await self.save_here()
                return go
            for option in thing.options[:30]:
                row(ft.Icons.RADIO_BUTTON_CHECKED_ROUNDED if option == thing.value else ft.Icons.RADIO_BUTTON_OFF_ROUNDED, option or "Nothing", "#2E8B57", choose(option))
        app.show_menu_dialog("Fill in" if what == "box" else "These words", rows)

    async def pdf_page_menu(self, i):
        """What can be done with a whole page."""
        app = self.app
        if not await self._pdf_ready() or not await self.commit():
            return
        model = self.doc.model
        if model.read_only:
            app.snack(model.read_only, color=app.PURPLE_TEXT, seconds=4)
            return

        def act(work, done, go_to=None):
            async def go(e):
                if await self.change(work) is None:
                    return
                self.sel, self.moving = None, False
                self._changed_look()
                self.build()
                app.redraw()
                if go_to is not None and self.sheets:
                    sheet = next((s for s in self.sheets if s["n"] == go_to), None)
                    if sheet is not None:
                        await self._pdf_go(sheet["y"])
                app.snack(done, color="#2E8B57", seconds=3)
            return go
        rows = [app.make_option_row(ft.Icons.ROTATE_RIGHT_ROUNDED, "Turn it", "#8E24AA", act(lambda: model.turn_page(i), f"Page {i + 1} is turned.", i))]
        if i:
            rows.append(app.make_option_row(ft.Icons.ARROW_UPWARD_ROUNDED, "Move it up", "#1E88E5", act(lambda: model.move_page(i, i - 1), f"It is page {i} now.", i - 1)))
        if i < len(model.pages) - 1:
            rows.append(app.make_option_row(ft.Icons.ARROW_DOWNWARD_ROUNDED, "Move it down", "#1E88E5", act(lambda: model.move_page(i, i + 1), f"It is page {i + 2} now.", i + 1)))
        if len(model.pages) > 1:
            rows.append(app.make_option_row(ft.Icons.DELETE_OUTLINE_ROUNDED, "Take this page out", "#C62828", act(lambda: model.take_page(i), f"Page {i + 1} is gone. Undo brings it back.", max(0, i - 1))))
        app.show_menu_dialog(f"Page {i + 1}", rows)

    async def pdf_undone(self, back):
        """After undo: page numbers may have changed, or one page looks as before."""
        self.sel, self.before, self.field.value, self.moving = None, "", "", False
        if back is None or len(self.sheets) != min(MANY, len(self.doc.sizes) - self.first):
            top = self.offset
            self.build()
            self._changed_look()
            self.app.redraw()
            await self._pdf_go(top)
            return
        sheet = next((s for s in self.sheets if s["n"] == back), None)
        size = self.doc.sizes[back]
        if sheet is not None and abs(sheet["wide"] * size[1] / size[0] - sheet["high"]) > 1.5:  # it was turned
            self.build()
        self._pdf_frames()
        self.paint_bar()
        self._changed_look()
        self.app.redraw()
        self._pdf_want()

    async def pdf_show(self, i, words):
        """Goes to a page and chooses these words (from the list of places where something was found)."""
        first = i // MANY * MANY
        if first != self.first:
            self.first, self.offset = first, 0.0
        self.sel = ("words", i, words)
        self.before = self.field.value = words.text
        self.build()
        self.app.redraw()
        sheet = next((s for s in self.sheets if s["n"] == i), None)
        if sheet is not None:
            page = self.doc.model.pages[i]
            top = page.seen_box(words.box())[1] * sheet["wide"] / page.size[0]
            self.offset = max(0.0, sheet["y"] + HEAD + top - 120)
            await self._pdf_go(self.offset)
            self._pdf_want()
