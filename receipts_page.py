"""Photos of receipts on your entries: taking one, looking at it, and all of them on one page. How they are kept is in
phone_photos.py; main.py hands over what is needed of the app itself (kit)."""
import asyncio
import datetime
import io
import json
import re
import time

import flet as ft

import phone_photos as photos
from brand import APP_NAME

GOLD, INK, SOFT = "#FFD54F", "#2A0845", "#D9CFE6"
PURPLE, DARK = "#4B0082", "#222222"  # on the white windows; at night main.py turns them light
CENTRE, MIDDLE = ft.Alignment(0, 0), ft.CrossAxisAlignment.CENTER


def title_of(entry):
    return re.sub(r"^\s*Auto:\s*", "", str(entry.get("note") or "")).strip() or str(entry.get("category") or "Entry")


def amount_of(entry):
    try:
        return float(entry.get("amount") or 0)
    except (TypeError, ValueError):
        return 0.0


def months(entries):
    """[("2027-01", [entries with a photo, the newest first]), ...], the newest month first."""
    out = {}
    for t in entries or ():
        if isinstance(t, dict) and photos.sound(t.get("photo")):
            out.setdefault(str(t.get("date") or "")[:7], []).append(t)
    for rows in out.values():
        rows.sort(key=lambda t: (str(t.get("date") or ""), str(t.get("time") or "")), reverse=True)
    return sorted(out.items(), reverse=True)


def month_name(key):
    try:
        return datetime.date(int(key[:4]), int(key[5:7]), 1).strftime("%B %Y")
    except ValueError:
        return "No date"


def write_pdf(new_pdf, title, who, rows, read):
    """Four receipts on a page, each with its day, what it was for and the amount. rows: [(the photo's name, first line,
    second line, amount)]. Runs beside the app."""
    pdf, font = new_pdf()
    pdf.set_auto_page_break(False)
    wide, high, gap = 90, 122, 8
    for n, (name, first, second, amount) in enumerate(rows):
        if n % 4 == 0:
            pdf.add_page()
            pdf.set_xy(11, 8)
            pdf.set_font(font, "B", 13)
            pdf.cell(120, 7, title)
            pdf.set_font(font, "", 9)
            pdf.cell(68, 7, who, align="R")
        x, y = 11 + (n % 2) * (wide + gap), 18 + (n % 4 // 2) * (high + gap + 4)
        pdf.set_draw_color(200, 200, 200)
        pdf.rect(x, y, wide, high)
        data = read(name)
        if data:
            pdf.image(io.BytesIO(data), x + 1.5, y + 1.5, wide - 3, high - 17, keep_aspect_ratio=True)
        else:
            pdf.set_font(font, "", 9)
            pdf.set_xy(x, y + 40)
            pdf.cell(wide, 6, "This photo is not on the phone.", align="C")
        pdf.set_xy(x + 2, y + high - 13)
        pdf.set_font(font, "B", 10)
        pdf.cell(wide - 36, 5.5, first[:40])
        pdf.cell(32, 5.5, amount, align="R")
        pdf.set_xy(x + 2, y + high - 7)
        pdf.set_font(font, "", 8.5)
        pdf.cell(wide - 4, 5, second[:60])
    return bytes(pdf.output())


class Receipts:
    def __init__(self, kit):
        self.kit, self.body = kit, kit.body
        self.camera = None    # the camera is open: {"then": what happens with its picture, "at": since when}
        self.tiny = {}        # the small pictures of the lists
        self.shown = 3        # so many months are on the page

    # ==================================================================
    # TAKING ONE
    # ==================================================================
    def small(self, name):
        if name not in self.tiny:
            while len(self.tiny) >= 240:
                self.tiny.pop(next(iter(self.tiny)))
            self.tiny[name] = photos.read(name, True)
        return self.tiny[name]

    async def choose(self, then, left=None, words=None, keep=None, pick=None):
        """From the camera, or from the phone? then(name) gets the kept photo. left: what has to be written down, in case the
        phone closes the app while the camera is open (see after_start). For something else than a receipt: words (a title, a
        line for the camera, a line for the phone), keep(what the camera or the phone gave) and pick()."""
        kit, words = self.kit, words or ("Photo of the receipt", "Put the receipt on a flat, bright place", "A photo, a screenshot or a PDF on your phone")
        keep, pick = keep or self._keep, pick or self._pick
        if not await asyncio.to_thread(photos.has_camera, kit.activity):
            await self._from_phone(then, keep, pick)
            return

        async def camera(e):
            kit.page.pop_dialog()
            await self._from_camera(then, left, keep)

        async def phone(e):
            kit.page.pop_dialog()
            await self._from_phone(then, keep, pick)
        kit.show_dialog(ft.AlertDialog(modal=True, scrollable=True, bgcolor="#FFFFFF", title=ft.Text(words[0], color=PURPLE, weight=ft.FontWeight.BOLD),
                                       content=ft.Container(ft.Column([kit.choice_row(ft.Icons.PHOTO_CAMERA_ROUNDED, "#1E88E5", "Take a photo", words[1], camera), kit.choice_row(ft.Icons.IMAGE_ROUNDED, "#8E24AA", "Choose one", words[2], phone)], spacing=10, tight=True), width=300),
                                       actions=[ft.TextButton("Cancel", on_click=lambda e: kit.page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE))], actions_alignment=ft.MainAxisAlignment.END))

    def _keep(self, data):
        return photos.keep(self.kit.make_small(data, photos.MOST))

    async def _pick(self):
        return await self.kit.pick_file("Choose the receipt")

    async def _kept(self, keep, data, sorry):
        """What keep(data) has made of it, or None: then it was said why not."""
        try:
            return await asyncio.to_thread(keep, data)
        except Exception as ex:
            self.kit.problem("Photo", ex)
            self.kit.snack(str(ex) if isinstance(ex, ValueError) and str(ex).endswith(".") else sorry, color="#C62828", seconds=6)
            return None

    async def _from_phone(self, then, keep, pick):
        data = await pick()
        if data is None:
            return
        kept = await self._kept(keep, data, "This file can't be used. Take a photo or a screenshot of it, and choose that.")
        if kept is not None:
            await then(kept)

    async def _from_camera(self, then, left, keep):
        kit = self.kit
        self.camera = {"then": then, "keep": keep, "at": time.monotonic()}
        await kit.prefs.set("photo_waiting", json.dumps({**(left or {}), "at": time.time()}))
        kit.goes_out(900)  # (the app lock doesn't come while you take the photo)
        try:
            photos.open_camera(kit.activity)
        except Exception as ex:
            self.camera = None
            await kit.prefs.set("photo_waiting", "")
            kit.problem("Camera", ex)
            kit.snack("The camera didn't open. Take the photo first, then choose it here.", color="#C62828", seconds=6)

    async def _picture(self, patience, keep):
        """What the camera has brought, kept. None: nobody took one."""
        data = await asyncio.to_thread(photos.taken, self.kit.activity, patience)
        return None if data is None else await self._kept(keep, data, "This photo can't be used. Please take it once more.")

    async def came_back(self):
        """You are back in the app: has the camera brought a picture?"""
        going, self.camera = self.camera, None
        if going is None:
            return
        name = await self._picture(1.5, going["keep"])
        if name is None:
            if time.monotonic() - going["at"] < 3 and self.camera is None:
                self.camera = going  # it was only about to open
                return
            await self.kit.prefs.set("photo_waiting", "")
            self.kit.goes_out(5)
            return
        await self.kit.prefs.set("photo_waiting", "")
        self.kit.goes_out(5)
        await going["then"](name)

    async def after_start(self, attach, new_entry, documents):
        """Did the phone close the app while the camera was open? Then go on where you were. attach(key, name) puts the photo on
        an entry; new_entry(name, what was typed) opens the window for a new one; documents() gets a photo that was meant for one
        of your documents. True: there was one."""
        kit = self.kit
        try:
            left = json.loads(await kit.prefs.get("photo_waiting") or "{}")
        except Exception:
            left = {}
        if not left:
            return False
        await kit.prefs.set("photo_waiting", "")
        if not 0 <= time.time() - float(left.get("at") or 0) < 3600:
            return False
        if "paper" in left:
            papers = await documents()
            kept = await self._picture(0.5, papers.take_in)
            if kept is None:
                return False
            await papers.after_start(kept, left)
            return True
        name = await self._picture(0.5, self._keep)
        if name is None:
            return False
        if left.get("entry"):
            await attach(left["entry"], name)
        else:
            await new_entry(name, left.get("draft"))
        return True

    # ==================================================================
    # LOOKING AT ONE
    # ==================================================================
    def show(self, name, title, sub="", remove=None, another=None, back=None):
        """One receipt, as large as the phone. Two fingers make it larger."""
        kit, page = self.kit, self.kit.page
        data = photos.read(name)
        wide, high = (page.width or 400) - 24, (page.height or 800) - 190

        def close(e=None):
            page.pop_dialog()
            if back:
                back()

        async def share(e):
            if not await kit.share_file(data, f"Receipt_{kit.safe_filename(title)}.jpg", "image/jpeg"):
                kit.snack("Your phone could not open its share list.", color="#C62828")

        async def do_remove(e):
            page.pop_dialog()
            await remove()

        async def do_another(e):
            page.pop_dialog()
            await another()
        picture = ft.InteractiveViewer(ft.Image(src=data, fit=ft.BoxFit.CONTAIN, width=wide, height=high, gapless_playback=True), min_scale=1, max_scale=6, boundary_margin=ft.Margin(left=0, right=0, top=0, bottom=0)) if data else \
            ft.Container(ft.Column([ft.Icon(ft.Icons.HIDE_IMAGE_ROUNDED, size=54, color=SOFT), ft.Text("This photo is not on this phone. Photos come along in a backup file when you leave “With my receipts” on.", size=14, color="white", text_align=ft.TextAlign.CENTER)], spacing=12, horizontal_alignment=MIDDLE, alignment=ft.MainAxisAlignment.CENTER), padding=20)

        def icon(i, tip, handler, colour="white"):
            return ft.IconButton(i, icon_color=colour, icon_size=25, tooltip=tip, on_click=handler)
        bar = ft.Row([icon(ft.Icons.ARROW_BACK_ROUNDED, "Close", close), ft.Column([ft.Text(title, size=16, color="white", weight=ft.FontWeight.W_800, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS), *([ft.Text(sub, size=12, color=SOFT, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)] if sub else [])], spacing=0, tight=True, expand=True),
                      *([icon(ft.Icons.IOS_SHARE_ROUNDED, "Share", share)] if data else []), *([icon(ft.Icons.CAMERASWITCH_ROUNDED, "Another photo", do_another)] if another else []), *([icon(ft.Icons.DELETE_ROUNDED, "Remove the photo", do_remove, "#FF8A80")] if remove else [])], spacing=0, vertical_alignment=MIDDLE)
        kit.show_dialog(ft.AlertDialog(modal=False, bgcolor="#0B0414", inset_padding=ft.Padding(left=12, right=12, top=24, bottom=24), content_padding=0, title_padding=0, actions_padding=0, shape=ft.RoundedRectangleBorder(radius=18),
                                       content=ft.Container(ft.Column([bar, ft.Container(picture, width=wide, height=high - 20, alignment=CENTRE, clip_behavior=ft.ClipBehavior.HARD_EDGE)], spacing=0, tight=True), width=wide)))

    # ==================================================================
    # ALL OF THEM
    # ==================================================================
    async def refresh(self):
        kit = self.kit
        entries = await kit.load_transactions()
        found = months(entries)
        hidden = (await kit.prefs.get("hide_amounts")) == "1"

        async def new(e):
            await self.choose(kit.new_entry_with, {})
        if not found:
            self.body.controls = [kit.both("Receipts"), kit.panel([ft.Row([ft.Icon(ft.Icons.RECEIPT_LONG_ROUNDED, size=48, color=GOLD)], alignment=ft.MainAxisAlignment.CENTER), ft.Text("Never look for a receipt again", size=18, color="white", weight=ft.FontWeight.W_800, text_align=ft.TextAlign.CENTER),
                                             ft.Text("Take a photo of it when you write an entry down: the little camera beside the bank charge. For things with a guarantee, school fees, or money that somebody pays back to you.", size=13, color=SOFT, text_align=ft.TextAlign.CENTER),
                                             kit.wide_button("Photo of a receipt", ft.Icons.PHOTO_CAMERA_ROUNDED, "#1E88E5", new)], spacing=12)]
            return
        n, rows = sum(len(r) for _k, r in found), [kit.both("Receipts")]
        rows.append(kit.panel([ft.Row([ft.Text(str(n), size=30, color=GOLD, weight=ft.FontWeight.W_900), ft.Text(f"receipt{'s' if n != 1 else ''} on your entries. They stay on this phone, and come along in your backup file.", size=13, color=SOFT, expand=True)], spacing=12), kit.wide_button("Photo of a receipt", ft.Icons.PHOTO_CAMERA_ROUNDED, "#1E88E5", new)], spacing=10))
        for key, those in found[:self.shown]:
            rows.append(self._month(key, those, hidden))
        if len(found) > self.shown:
            async def more(e):
                self.shown += 3
                await kit.refresh_open_page()
            rows.append(ft.Row([kit.link_button("Older ones", more)], alignment=ft.MainAxisAlignment.CENTER))
        self.body.controls = rows

    def _month(self, key, those, hidden):
        kit = self.kit
        total = sum(amount_of(t) for t in those if t.get("type") != "income")
        across = 3 if (kit.page.width or 400) < 560 else 5

        async def pdf(e):
            await self._share_pdf(key, those)

        def tile(t):
            data, day = self.small(t["photo"]), str(t.get("date") or "")
            try:
                d = datetime.date.fromisoformat(day[:10])
                when = f"{d.day} {d.strftime('%b')}"
            except ValueError:
                when = ""

            def look(e):
                self.show(t["photo"], title_of(t), ", ".join(x for x in (when, "" if hidden else kit.naira(amount_of(t))) if x))
            picture = ft.Image(src=data, fit=ft.BoxFit.COVER, expand=True, gapless_playback=True) if data else ft.Container(ft.Icon(ft.Icons.HIDE_IMAGE_ROUNDED, size=28, color=SOFT), alignment=CENTRE, expand=True)
            return ft.Container(ft.Column([ft.Container(ft.Row([picture], spacing=0, vertical_alignment=ft.CrossAxisAlignment.STRETCH), height=104, border_radius=12, clip_behavior=ft.ClipBehavior.ANTI_ALIAS, bgcolor=ft.Colors.with_opacity(0.10, "white")),
                                           ft.Text(title_of(t), size=12, color="white", weight=ft.FontWeight.BOLD, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS), ft.Text(when + ("" if hidden else f", {kit.naira(amount_of(t))}"), size=11, color=SOFT, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)], spacing=2, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
                                expand=True, on_click=look, ink=True, border_radius=12, padding=2)
        lines = []
        for i in range(0, len(those), across):
            part = [tile(t) for t in those[i:i + across]]
            lines.append(ft.Row(part + [ft.Container(expand=True) for _ in range(across - len(part))], spacing=6, vertical_alignment=ft.CrossAxisAlignment.START))
        head = ft.Row([ft.Column([ft.Text(month_name(key), size=16, color="white", weight=ft.FontWeight.W_800), ft.Text(f"{len(those)} receipt{'s' if len(those) != 1 else ''}" + (f", {kit.naira(total)}" if total and not hidden else ""), size=12, color=SOFT)], spacing=0, tight=True, expand=True),
                       kit.small_button("PDF", ft.Icons.IOS_SHARE_ROUNDED, "#8E24AA", pdf)], vertical_alignment=MIDDLE)
        return kit.panel([head, *lines], spacing=9)

    async def _share_pdf(self, key, those):
        """The receipts of a month in one file, for the office, a partner or the tax."""
        kit = self.kit
        rows = [(t["photo"], title_of(t), ", ".join(x for x in (kit.day_name(str(t.get("date") or "")), str(t.get("category") or "")) if x), kit.naira(amount_of(t)).replace("\u2009", "")) for t in reversed(those)]
        try:
            data = await asyncio.to_thread(write_pdf, kit.make_pdf, f"Receipts, {month_name(key)}", kit.my_name() or APP_NAME, rows, photos.read)
        except Exception as ex:
            kit.problem("Receipts as PDF", ex)
            kit.snack("The PDF could not be made. Please try again.", color="#C62828")
            return
        name = f"Receipts_{month_name(key).replace(' ', '_')}.pdf"
        if not await kit.share_file(data, name, "application/pdf"):
            await kit.save_file(dialog_title="Save the receipts", file_name=name, src_bytes=data)
