"""The "Office files" pages: your Excel, Word, PowerPoint and PDF files, and one open file to read and change.

main.py loads this only when the page is opened for the first time, so the app itself opens as fast
as before. The app works on its own copy of a file: every change is kept there at once, and the file
goes back to the phone, or to somebody else, when you say so.
"""
import asyncio
import colorsys
import datetime
import io
import json
import os
import shutil
import tempfile
import uuid

import flet as ft
import flet.canvas as cv

import office_files as office
from pdf_page import PdfFile, PdfPart
from zoom_view import ZoomView

BLOCK = 10                                     # rows of a sheet that are drawn together
WINDOW = 60                                    # rows or paragraphs put on the screen at a time
KEEP = 20                                      # unchanged copies kept in the app
LOOKS = {"excel": ("Excel", ft.Icons.TABLE_CHART_ROUNDED, "#66BB6A"), "word": ("Word", ft.Icons.DESCRIPTION_ROUNDED, "#64B5F6"),
         "slides": ("PowerPoint", ft.Icons.SLIDESHOW_ROUNDED, "#FF8A65"), "pdf": ("PDF", ft.Icons.PICTURE_AS_PDF_ROUNDED, "#EF5350")}
_DOC = "application/vnd.openxmlformats-officedocument."
MIME = {"xlsx": _DOC + "spreadsheetml.sheet", "docx": _DOC + "wordprocessingml.document", "pptx": _DOC + "presentationml.presentation",
        "csv": "text/csv", "tsv": "text/tab-separated-values", "pdf": "application/pdf"}
EXTENSIONS = ["pdf", "xlsx", "xlsm", "xls", "csv", "docx", "docm", "doc", "pptx", "pptm", "ppt"]


# ---- colours that can be read, on white paper and on night paper
def _light(colour):
    parts = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in parts)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(a, b):
    low, high = sorted((_light(a), _light(b)))
    return (high + 0.05) / (low + 0.05)


def _mix(a, b, part):
    return "#" + "".join(f"{round(int(a[i:i + 2], 16) * (1 - part) + int(b[i:i + 2], 16) * part):02X}" for i in (1, 3, 5))


def _grey(colour):
    parts = [int(colour[i:i + 2], 16) for i in (1, 3, 5)]
    return max(parts) - min(parts) < 24


def readable(ink, paper, usual):
    """The colour a file asks for, made lighter or darker when it can't be read on this paper."""
    if not ink or _grey(ink) and _contrast(ink, paper) < 4:
        return usual if _contrast(usual, paper) >= 4 else ("#000000" if _light(paper) > 0.3 else "#FFFFFF")
    for _n in range(6):
        if _contrast(ink, paper) >= 3.6:
            break
        ink = _mix(ink, "#000000" if _light(paper) > 0.3 else "#FFFFFF", 0.25)
    return ink


def night_fill(colour, paper):
    """The colour of a cell, for the night: white paper becomes night paper, light colours become deep ones. Dark
    and strong colours stay as they are. (Before, a file with white cells was half white and half dark at night.)"""
    r, g, b = (int(colour[i:i + 2], 16) for i in (1, 3, 5))
    hue, light, strong = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
    if max(r, g, b) - min(r, g, b) < 14:                       # white and the greys
        return paper if light > 0.97 else _mix(paper, "#FFFFFF", 0.05 + (1 - light) * 0.8) if light > 0.6 else colour
    if light <= 0.6 and _light(colour) <= 0.5:
        return colour
    light = 0.30 if light <= 0.6 else 0.52 - 0.36 * light      # the lighter the paper by day, the deeper at night
    return "#" + "".join(f"{round(c * 255):02X}" for c in colorsys.hls_to_rgb(hue, light, min(0.70, strong * 0.75 + 0.05)))


def text_width(text, bold=False):
    """About how wide a line of text is in the sheet."""
    wide = sum(4.0 if ch in "il.,:;|'!()[] " else 8.7 if ch.isupper() or ch in "₦mwMW%@" else 7.4 for ch in text)
    return wide * (1.05 if bold else 1.0)


def file_size(n):
    return f"{n / 1048576:.1f} MB" if n >= 1048576 else f"{max(1, round(n / 1024))} KB"


class OfficePages(PdfPart):
    def __init__(self, app):
        self.app = app                       # the parts of main.py this page needs
        self.list_body, self.file_body = app.list_body, app.file_body
        self.doc = self.entry = self.kind = None
        self.lock = asyncio.Lock()
        self.unsaved, self.saver, self.trouble, self.painter = False, None, False, None
        self.sel = None                      # (row, column) of the cell, or the paragraph, being looked at
        self.before = ""                     # what stood there before you typed
        self.first, self.count = 0, WINDOW   # what part of the file is on the screen
        self.blocks, self.views, self.paper = [], {}, None
        self.pics, self.waiting, self.rooms = {}, [], {}   # pictures ready for the screen, places that wait for one, how wide each paragraph is
        self.big, self.was_low = 1.0, False   # how large the phone's letters are set (1 is normal); lying on its side
        self.zoom, self.zoomer, self.holders = 1.0, None, []   # how large you made the file with two fingers; the places of its pictures
        self._make_bar()

    # ---- the size of the letters on this phone decides how wide and high a cell must be
    @property
    def row_h(self):
        return round(36 * (0.45 + 0.55 * self.big))

    @property
    def num_w(self):
        return round(38 * self.big)

    @property
    def head_h(self):
        return round(28 * (0.45 + 0.55 * self.big))

    def _probe(self):
        """Ten digits that nobody sees: their width tells how large the letters are."""
        def measured(e):
            big = max(0.8, min(2.2, e.width / 73))
            if e.width and abs(big - self.big) > 0.04:
                self.big = big
                if self.doc is not None and self.kind == "table" and self.app.page_name() == "Office file":
                    self.build()
                    self.app.refresh(self.file_body)
        return ft.Row([ft.Container(ft.Text("0000000000", size=13, no_wrap=True, color=ft.Colors.TRANSPARENT), on_size_change=measured)], height=1)

    # ---------------------------------------------------------------- the files kept in the app
    def folder(self):
        base = os.getenv("FLET_APP_STORAGE_DATA") or os.path.join(tempfile.gettempdir(), "nfh_data")
        path = os.path.join(base, "office_files")
        os.makedirs(path, exist_ok=True)
        return path

    def path(self, entry, first=False):
        return os.path.join(self.folder(), entry["id"] + ("_first" if first else "") + "." + (office.ending(entry["name"]) or "bin"))

    async def load(self):
        try:
            entries = json.loads(await self.app.prefs.get("office_files") or "[]")
            return [e for e in entries if isinstance(e, dict) and e.get("id") and e.get("name")]
        except Exception:
            return []

    async def store(self, entries):
        await self.app.prefs.set("office_files", json.dumps(entries))

    async def update_entry(self, entry):
        entries = await self.load()
        await self.store([entry if e["id"] == entry["id"] else e for e in entries])

    async def forget(self, entry):
        for first in (False, True):
            try:
                os.remove(self.path(entry, first))
            except OSError:
                pass
        await self.store([e for e in await self.load() if e["id"] != entry["id"]])

    # ---------------------------------------------------------------- page one: your files
    async def refresh_list(self):
        app = self.app
        entries = [e for e in await self.load() if os.path.exists(self.path(e))]
        rows = []
        for entry in entries:
            name, icon, colour = LOOKS.get(entry.get("kind"), LOOKS["excel"])
            when = self._when(entry.get("changed") or entry.get("opened"))
            about = ("Changed " if entry.get("changed") else "Opened ") + when + " · " + file_size(entry.get("size") or 0)

            def opener(entry=entry):
                async def go(e):
                    await self.open_entry(entry)
                return go

            def more(entry=entry):
                return lambda e: self.entry_menu(entry)
            rows.append(app.nav_row(icon, colour, entry["name"], about, opener(),
                                    ft.IconButton(icon=ft.Icons.MORE_VERT_ROUNDED, icon_color=app.SOFT_TEXT, icon_size=20, tooltip="More for this file", on_click=more())))
        self.list_body.controls = [
            app.panel([
                app.panel_title("Read and change your files"),
                ft.Text("PDF, Word, Excel, PowerPoint and .csv files from your phone, WhatsApp or Google Drive.", size=13, color=app.SOFT_TEXT),
                app.gold_button("Open a file", ft.Icons.FOLDER_OPEN_ROUNDED, self.pick),
                ft.Row([self._quiet_button("New Excel sheet", ft.Icons.TABLE_CHART_ROUNDED, "#66BB6A", self.maker("excel")),
                        self._quiet_button("New Word file", ft.Icons.DESCRIPTION_ROUNDED, "#64B5F6", self.maker("word"))], spacing=8),
            ], spacing=10),
            app.panel([app.panel_title("Your files")] + (rows or [ft.Text("The files you open are kept here, with your changes.", size=13, color=app.SOFT_TEXT)]), spacing=6),
            ft.Text("The app works on a copy. Your own file changes only when you save it back to your phone.", size=12, color="#F1EAFB", text_align=ft.TextAlign.CENTER, style=app.ON_SKY),
            self._probe(),
        ]

    def _quiet_button(self, text, icon, colour, handler):
        return ft.Container(ft.Row([ft.Icon(icon, color=colour, size=18), ft.Text(text, color="white", size=13, weight=ft.FontWeight.BOLD)],
                                   spacing=6, alignment=ft.MainAxisAlignment.CENTER, tight=True),
                            expand=True, height=44, border_radius=12, alignment=ft.Alignment(0, 0), ink=True, on_click=handler,
                            bgcolor=ft.Colors.with_opacity(0.10, ft.Colors.WHITE), padding=ft.Padding(left=6, right=6, top=0, bottom=0))

    def _when(self, iso):
        try:
            t = datetime.datetime.fromisoformat(iso)
        except (TypeError, ValueError):
            return ""
        if t.date() == datetime.date.today():
            return "today, " + t.strftime("%H:%M")
        return f"{t.day} {t.strftime('%b')}" + (f" {t.year}" if t.year != datetime.date.today().year else "")

    def entry_menu(self, entry):
        app = self.app

        async def share(e):
            await self.send(entry)

        async def save(e):
            await self.save_to_phone(entry)
        app.show_menu_dialog(entry["name"], [
            app.make_option_row(ft.Icons.SEND_ROUNDED, "Send (WhatsApp, email...)", "#2E8B57", share),
            app.make_option_row(ft.Icons.DOWNLOAD_ROUNDED, "Save to my phone", "#1E88E5", save),
            app.make_option_row(ft.Icons.EDIT_ROUNDED, "Change the name", "#8E24AA", lambda e: self.rename(entry)),
            app.make_option_row(ft.Icons.DELETE_OUTLINE_ROUNDED, "Remove from the app", "#C62828", lambda e: self.ask_remove(entry)),
        ])

    def ask_remove(self, entry):
        app = self.app

        async def yes(e):
            app.page.pop_dialog()
            await self.forget(entry)
            await self.refresh_list()
            app.redraw()
        app.show_dialog(ft.AlertDialog(
            modal=True, bgcolor="#FFFFFF", title=ft.Text("Remove this file?", color=app.PURPLE_TEXT, weight=ft.FontWeight.BOLD),
            content=ft.Text(f"{entry['name']} goes out of the app, with the changes you made here. A file you saved to your phone or sent stays where it is.", color=app.DARK_TEXT),
            actions=[ft.TextButton("Keep it", on_click=lambda e: app.page.pop_dialog(), style=ft.ButtonStyle(color=app.PURPLE_TEXT)),
                     ft.TextButton("Remove", on_click=yes, style=ft.ButtonStyle(color="#C62828"))]))
        app.redraw()

    def rename(self, entry):
        app, ext = self.app, office.ending(entry["name"])
        stem = entry["name"][:-len(ext) - 1] if ext else entry["name"]
        field = app.dlg_field(value=stem, label="Name", max_length=60, autofocus=True)

        async def keep(e):
            new = self._clean_name(field.value)
            if not new or field.disabled:
                return
            field.disabled = True  # Enter and the button at once count as one
            app.page.pop_dialog()
            old = self.path(entry), self.path(entry, True)
            entry["name"] = new + ("." + ext if ext else "")
            for a, b in zip(old, (self.path(entry), self.path(entry, True))):
                if a != b and os.path.exists(a):
                    os.replace(a, b)
            await self.update_entry(entry)
            await app.refresh_open_page()
            app.paint_top_bar()
            app.redraw()
        field.on_submit = keep
        app.show_dialog(ft.AlertDialog(modal=True, bgcolor="#FFFFFF", title=ft.Text("Name of the file", color=app.PURPLE_TEXT, weight=ft.FontWeight.BOLD), content=field,
                                       actions=[ft.TextButton("Cancel", on_click=lambda e: app.page.pop_dialog(), style=ft.ButtonStyle(color=app.PURPLE_TEXT)),
                                                ft.TextButton("Keep", on_click=keep, style=ft.ButtonStyle(color=app.PURPLE_TEXT))]))
        app.redraw()

    @staticmethod
    def _clean_name(text):
        return "".join(" " if ch in '\\/:*?"<>|\n\r\t' else ch for ch in (text or "")).strip(" .")[:60]

    def maker(self, kind):
        """The button for a new, empty file."""
        app = self.app

        async def ask(e):
            field = app.dlg_field(value="", label="Name", hint_text="Stock list" if kind == "excel" else "Letter", max_length=60, autofocus=True)

            async def make(ev):
                name = self._clean_name(field.value) or (field.hint_text if not field.value else "")
                if not name or field.disabled:
                    return
                field.disabled = True  # Enter and the button at once count as one
                app.page.pop_dialog()
                app.redraw()
                data = office.new_excel() if kind == "excel" else office.new_word()
                await self.take_in(data, name + (".xlsx" if kind == "excel" else ".docx"), new=True)
            field.on_submit = make
            app.show_dialog(ft.AlertDialog(modal=True, bgcolor="#FFFFFF", title=ft.Text("New Excel sheet" if kind == "excel" else "New Word file", color=app.PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                                           content=field, actions=[ft.TextButton("Cancel", on_click=lambda ev: app.page.pop_dialog(), style=ft.ButtonStyle(color=app.PURPLE_TEXT)),
                                                                   ft.TextButton("Make it", on_click=make, style=ft.ButtonStyle(color=app.PURPLE_TEXT))]))
            app.redraw()
        return ask

    async def pick(self, e=None, everything=False):
        """The phone's own file chooser."""
        app = self.app
        kinds = {} if everything else {"file_type": ft.FilePickerFileType.CUSTOM, "allowed_extensions": EXTENSIONS}
        try:
            result = await app.pick_files(dialog_title="Open a file", allow_multiple=False, with_data=bool(app.page.web), **kinds)
        except Exception as ex:
            if "closed" not in str(ex).lower():  # the phone closed the screen meanwhile: the new one opens the file
                app.remember_problem("Office file chooser", ex)
                app.snack("The phone's file list did not open. Please try again.", color="#C62828")
            return
        files = getattr(result, "files", result)
        if not files:
            return
        picked = files[0]
        if (picked.size or 0) > office.MAX_FILE:
            self.explain("This file is too big", "Files up to 30 MB can be opened on a phone.")
            return
        data = getattr(picked, "bytes", None)
        if not data and picked.path:
            try:
                data = await asyncio.to_thread(self._read_file, picked.path)
            except OSError as ex:
                app.remember_problem("Office file reading", ex)
        if not data:
            self.explain("This file could not be read", "Copy it to your phone's Downloads folder first, then open it from there.")
            return
        await self.take_in(bytes(data), picked.name or os.path.basename(picked.path or "File"))

    @staticmethod
    def _read_file(path):
        with open(path, "rb") as f:
            return f.read()

    @staticmethod
    def _write_file(path, data):
        with open(path + ".new", "wb") as f:
            f.write(data)
        os.replace(path + ".new", path)

    def explain(self, title, text):
        app = self.app
        app.show_dialog(ft.AlertDialog(modal=True, bgcolor="#FFFFFF", title=ft.Text(title, color=app.PURPLE_TEXT, weight=ft.FontWeight.BOLD), content=ft.Text(text, color=app.DARK_TEXT),
                                       actions=[ft.TextButton("OK", on_click=lambda e: app.page.pop_dialog(), style=ft.ButtonStyle(color=app.PURPLE_TEXT))]))
        app.redraw()

    def ask_password(self, data, name, why):
        """A PDF that is locked: the password opens it."""
        app = self.app
        field = app.dlg_field(label="Password", password=True, can_reveal_password=True, autofocus=True)

        async def go(e):
            if not field.value or field.disabled:
                return
            field.disabled = True
            app.page.pop_dialog()
            app.redraw()
            await self.take_in(data, name, password=field.value)
        field.on_submit = go
        app.show_dialog(ft.AlertDialog(modal=True, bgcolor="#FFFFFF", title=ft.Text("This PDF is locked", color=app.PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                                       content=ft.Column([ft.Text(why, color=app.DARK_TEXT), field, ft.Text("The app keeps an open copy, so you type it only once.", size=12, color="#666666")], tight=True, spacing=10),
                                       actions=[ft.TextButton("Cancel", on_click=lambda e: app.page.pop_dialog(), style=ft.ButtonStyle(color=app.PURPLE_TEXT)),
                                                ft.TextButton("Open", on_click=go, style=ft.ButtonStyle(color=app.PURPLE_TEXT))]))
        app.redraw()

    async def take_in(self, data, name, new=False, password=""):
        """A file from the phone: the app keeps its own copy and opens it."""
        app = self.app
        app.snack(f"Opening {name}...", seconds=2) if len(data) > 400_000 or password else None
        try:
            doc = await asyncio.to_thread(self._open, data, name, password)
        except office.NeedsPassword as ex:
            self.ask_password(data, name, "Type its password to open it." if not password else str(ex))
            return
        except office.OfficeError as ex:
            self.explain("This file can't be opened", str(ex))
            return
        except Exception as ex:
            app.remember_problem("Office file", ex, name)
            self.explain("This file can't be opened", "Something in it is not understood by the app. It is not changed.")
            return
        if doc.kind == "pdf":
            data = doc.data  # without the password, or repaired
        entries = await self.load()
        for e in entries:  # the same file again: go on with the copy that is here
            if e["name"] == name and not e.get("changed") and e.get("size") == len(data) and os.path.exists(self.path(e)) and await asyncio.to_thread(self._read_file, self.path(e)) == data:
                await self.open_entry(e, doc)
                return
        entry = {"id": uuid.uuid4().hex[:12], "name": name, "kind": office.KINDS.get(office.ending(name)) or ("pdf" if doc.kind == "pdf" else "slides" if getattr(doc, "slides", False) else "word" if doc.kind == "paper" else "excel"),
                 "size": len(data), "opened": datetime.datetime.now().isoformat(timespec="seconds"), "changed": ""}
        try:
            await asyncio.to_thread(self._write_file, self.path(entry), data)
        except OSError as ex:
            app.remember_problem("Office file copy", ex)
            self.explain("This file could not be kept", "Your phone may be full. Free some space and try again.")
            return
        entries = [entry] + [e for e in entries if e["id"] != entry["id"]]
        for old in [e for e in entries if not e.get("changed")][KEEP:]:
            await self.forget(old)
            entries.remove(old)
        await self.store(entries)
        await self.open_entry(entry, doc)
        if new:  # ready to type
            await (self.select(1, 1) if doc.kind == "table" else self.select_para(doc.paras[doc.body][0]))
            await self._focus()

    def _open(self, data, name, password=""):
        if b"%PDF-" in data[:1024]:
            return PdfFile(data, password, self.app.pdf_fonts)
        doc = office.open_file(data, name)
        if doc.kind == "table":
            doc.open_sheet()
        return doc

    async def open_entry(self, entry, doc=None):
        app = self.app
        if doc is None:
            try:
                doc = await asyncio.to_thread(lambda: self._open(self._read_file(self.path(entry)), entry["name"]))
            except Exception as ex:
                if not isinstance(ex, office.OfficeError):
                    app.remember_problem("Office file", ex, entry["name"])
                self.explain("This file can't be opened", str(ex) if isinstance(ex, office.OfficeError) else "The copy in the app could not be read. Open the file from your phone again.")
                return
        await self.leave()
        entry["opened"] = datetime.datetime.now().isoformat(timespec="seconds")
        await self.update_entry(entry)
        if self.kind == "pdf" and self.doc is not None and self.doc is not doc:
            asyncio.get_running_loop().run_in_executor(None, self.doc.close)
        self.doc, self.entry, self.kind = doc, entry, doc.kind
        self.lock = asyncio.Lock()  # a page of the file before, still being drawn, doesn't hold this one up
        self.pics, self.waiting = {}, []
        if self.kind == "pdf":
            self._pdf_start()
        self.sel, self.before, self.first, self.count, self.unsaved = None, "", 0, WINDOW, False
        self.zoom = max(0.4, min(4.0, float(entry.get("zoom") or 1)))  # every file remembers how large you had it
        self.field.value = ""
        await app.open_page("Office file")
        self._changed_look()  # the name at the top, when another file was open
        if self.kind == "pdf":
            asyncio.create_task(self.pdf_get_ready())

    # ---------------------------------------------------------------- page two: the open file
    async def refresh_file(self):
        """Draws the open file (again): when it is opened, and when day turns into night."""
        if self.doc is None:
            self.file_body.controls = [self.app.panel([ft.Text("Open a file first.", color="white", size=14)])]
            return
        self.night = self.app.is_dark()
        self.sheet = {"paper": "#0D0915", "ink": "#EFE9F8", "line": "#2B223C", "head": "#1D152B", "head_ink": "#BFB0D6", "mark": "#4A3B12"} if self.night else {
            "paper": "#FFFFFF", "ink": "#1F1B24", "line": "#DDD6E6", "head": "#EDE5F6", "head_ink": "#5B4A73", "mark": "#FFF3C4"}
        self.build()

    def build(self):
        """The whole view: the sheets, the paper and the bar for typing."""
        self.was_low = self.low
        view = self._table_view() if self.kind == "table" else self._pdf_view() if self.kind == "pdf" else self._paper_view()
        self.paint_bar()
        tabs = [self.tabs] if self.kind == "table" and len(self.doc.shown) > 1 and not self.low and self._paint_tabs() else []
        self.file_body.controls = tabs + [view, self.bar] + ([self.file_probe] if self.kind == "table" else [])

    # ---- larger and smaller, with two fingers
    def _zoomed(self, view, least, most, wraps=False):
        self.zoomer = ZoomView(self.app.page, view, self.zoom, least, most, wraps, self._zoom_told)
        return self.zoomer.view

    def _zoom_told(self, seen):
        """The fingers left the screen: this is how large the file is now."""
        entry, before = self.entry, self.zoom
        self.zoom = float(seen["zoom"])
        if self.kind == "pdf":
            self.pdf_zoomed(seen)
        elif self.kind == "paper" and self.holders:
            for holder, image, room in self.holders:
                self._size(holder, image, room * self._narrow())
            self.app.refresh(self.rows_list)
        if entry is not None and abs(self.zoom - before) > 0.001:
            entry["zoom"] = round(self.zoom, 3)
            self.tasks = {t for t in getattr(self, "tasks", ()) if not t.done()} | {asyncio.create_task(self.update_entry(entry))}

    def _narrow(self):
        """Large letters leave less room on a line, also for the pictures between them."""
        wide = (self.app.page.width or 400) - 16
        return max(0.15, (wide / self.zoom - 28) / (wide - 28))

    def paint_top(self, title, sub, actions):
        """The line at the top of the app while a file is open (called by main.py)."""
        app = self.app
        if self.entry is None:
            return
        title.value = self.entry["name"]
        kind = "Table" if office.ending(self.entry["name"]) in ("csv", "tsv") else LOOKS.get(self.entry.get("kind"), LOOKS["excel"])[0]
        sub.value = (kind if kind != "PowerPoint" else "Slides") + ", saved in the app" if self.entry.get("changed") else kind
        actions.controls = [app.round_button(ft.Icons.UNDO_ROUNDED, self.undo, "Undo")] if self.doc.can_undo else []
        actions.controls.append(app.round_button(ft.Icons.SEND_ROUNDED, self.file_menu, "Save or send", app.GOLD))

    def _changed_look(self):
        """After a change: the undo button and the small line in the top bar."""
        self.app.paint_top_bar()
        self.app.refresh(self.app.top_bar)

    # ---- the bar under the file: what stands in the cell, and the buttons
    def _make_bar(self):
        app = self.app
        self.where = ft.Text("", size=12, color=app.SOFT_TEXT, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS, expand=True)
        self.field = app.page_field(expand=True, dense=True, text_size=15, on_submit=self.on_enter, autocorrect=False,
                                    content_padding=ft.Padding(left=12, right=12, top=11, bottom=11))
        round_button = app.round_button
        self.next_button = round_button(ft.Icons.ARROW_FORWARD_ROUNDED, self.save_and_next, "Save and go to the next one")
        self.ok_button = ft.Container(ft.Icon(ft.Icons.CHECK_ROUNDED, color=app.INK, size=22), width=42, height=42, border_radius=21, bgcolor=app.GOLD,
                                      alignment=ft.Alignment(0, 0), on_click=self.save_here, ink=True, tooltip="Save")
        self.more_button = ft.IconButton(icon=ft.Icons.MORE_HORIZ_ROUNDED, icon_color=app.SOFT_TEXT, icon_size=20, tooltip="More", on_click=self.cell_menu, width=34, height=28, padding=0)
        self.close_button = ft.IconButton(icon=ft.Icons.CLOSE_ROUNDED, icon_color=app.SOFT_TEXT, icon_size=18, tooltip="Close", on_click=self.unselect, width=34, height=28, padding=0)
        self.quiet_row = ft.Row([], spacing=4, alignment=ft.MainAxisAlignment.SPACE_BETWEEN, height=40)
        self.bar = app.card(self.quiet_row, border_radius=16, padding=ft.Padding(left=10, right=8, top=5, bottom=7))
        self.tabs = ft.Row([], spacing=6, scroll=ft.ScrollMode.HIDDEN, height=38)
        self.file_probe = self._probe()

    @property
    def low(self):
        """The phone lies on its side: little height, so the bar and the names of the sheets share one line."""
        return (self.app.page.height or 800) < 500

    def on_turn(self):
        """The phone was turned: lay the page out again for its new shape."""
        if self.doc is not None and (self.low != self.was_low or self.kind == "pdf"):
            self.build()
            self.app.refresh(self.file_body)

    def _typing_row(self):
        self.where.expand = not self.low
        extra = self.pdf_extra() if self.kind == "pdf" else []
        if self.low:
            return ft.Row([*(extra or [ft.Container(self.where, width=150)]), self.field, self.next_button, self.ok_button, self.more_button, self.close_button], spacing=6,
                          vertical_alignment=ft.CrossAxisAlignment.CENTER)
        return ft.Column([ft.Row([self.where, *extra, self.more_button, self.close_button], spacing=2, height=28),
                          ft.Row([self.field, self.next_button, self.ok_button], spacing=8, vertical_alignment=ft.CrossAxisAlignment.END)], spacing=2, tight=True)

    def paint_bar(self):
        app, doc = self.app, self.doc
        if self.sel is None:
            def small(icon, text, handler):
                return ft.TextButton(content=ft.Row([ft.Icon(icon, color=app.GOLD, size=18), ft.Text(text, color=app.GOLD, size=13, weight=ft.FontWeight.BOLD)], spacing=5, tight=True),
                                     on_click=handler, style=ft.ButtonStyle(padding=ft.Padding(left=8, right=8, top=0, bottom=0)))
            hint = "Tap a cell to read or change it" if self.kind == "table" else "Tap the words you want to change"
            if self.kind == "pdf":
                self.quiet_row.controls = self.pdf_bar(small)
                self.bar.content = self.quiet_row
                return
            tabs = self.low and self.kind == "table" and len(doc.shown) > 1
            if tabs:
                self._paint_tabs()
            self.quiet_row.controls = [ft.Container(self.tabs, expand=True) if tabs else ft.Text(hint, size=12, color=app.SOFT_TEXT, expand=True, max_lines=2)] + (
                [small(ft.Icons.ADD_ROUNDED, "New row", self.new_row)] if self.kind == "table" else []) + [small(ft.Icons.SEARCH_ROUNDED, "Find", self.find)]
            self.bar.content = self.quiet_row
            return
        if self.kind == "table":
            r, c = self.sel
            words = [office.cell_name(r, c)]
            head = doc.text(self.heading, c).strip() if self.heading and self.heading != r else ""
            name = next((doc.text(r, k).strip() for k in self.cols if k < c and doc.text(r, k).strip()), "")
            if head:
                words.append(head)
            if name and name != head:
                words.append(name)
            cell = doc.grid().cell(r, c)
            if cell is not None and cell.formula:
                words[0] += " = " + (doc.text(r, c) or "nothing")
            self.where.value = "  ·  ".join(words)
            long = "\n" in self.before or len(self.before) > 34
        elif self.kind == "pdf":
            if self.moving:
                self.bar.content = self._pdf_move_row()
                return
            self.where.value, long = self.pdf_where(), not self.pdf_one_line()
        else:
            self.where.value = "Enter starts a new line" if not self.before else "Your changes keep the look of the words"
            long = True
        self.next_button.visible = self.kind != "pdf" or self.sel[0] == "box"
        self.next_button.content.icon = ft.Icons.KEYBOARD_RETURN_ROUNDED if self.kind == "paper" else ft.Icons.ARROW_FORWARD_ROUNDED
        if hasattr(ft, "TextInputAction"):  # newer Flet: Enter goes to the next cell and the keyboard stays open
            self.field.text_input_action = None if long else ft.TextInputAction.UNSPECIFIED
        self.field.multiline, self.field.min_lines, self.field.max_lines = long, 1, (3 if self.low else 7 if self.kind == "paper" else 5 if self.kind == "pdf" else 4) if long else 1
        self.bar.content = self._typing_row()

    async def unselect(self, e=None):
        """Closes the box; what was typed is kept."""
        if not await self.commit():
            return
        old, self.sel = self.sel, None
        self._show_choice(old)
        self.paint_bar()
        self.app.refresh(self.bar)

    async def on_enter(self, e):
        await (self.save_and_next(e) if self.kind == "table" or self.kind == "pdf" and self.pdf_one_line() else self.save_here(e))

    async def save_here(self, e=None):
        if await self.commit():
            self.paint_bar()
            self.app.refresh(self.bar)

    async def save_and_next(self, e=None):
        """Keeps what was typed and goes to the next cell you can fill in: to the right, then to the next row."""
        if self.kind == "pdf" and self.sel is not None:
            await self.pdf_next_box()
            return
        if self.sel is None or not await self.commit():
            return
        if self.kind == "paper":
            await self.next_line()
            return
        r, c = self.sel
        doc, g = self.doc, self.doc.grid()
        area = self.merge_at.get((r, c)) or (r, c, r, c)
        used = max([k for row in (r, self.heading) if row for k in g.rows.get(row, {})] + [c if self.heading else c + 1])

        def free(rr, k):  # a sum is not something to type over
            cell = g.cell(rr, k)
            return not (cell and cell.formula) and self.merge_at.get((rr, k), (rr, k))[:2] == (rr, k)
        spot = next(((r, k) for k in self.cols if area[3] < k <= used and free(r, k)), None)
        if spot is None:
            under = next((rr for rr in self.all_rows if rr > area[2]), 0)
            if self.heading and (not under or under == doc.total_row() or not g.rows.get(under)):
                await self.unselect()  # the end of the list
                return
            first = min(g.rows.get(self.heading, {self.cols[0]: 0})) if self.heading else self.cols[0]
            spot = (under, next((k for k in self.cols if k >= first and free(under, k)), self.cols[0]))
        await self.select(*spot, focus=True)
        j = self.cols.index(spot[1])
        room = ((self.app.page.width or 400) - 16) / self.zoom
        try:
            await self.sideways.scroll_to(offset=0 if self.x[j] + self.w[j] <= room else self.x[j] + self.w[j] - room + min(60, self.w[j]), duration=200)
        except Exception:
            pass

    async def next_line(self, at=None):
        """A new line under the words you are at (or an empty one that is there already)."""
        doc = self.doc
        part, n = at or self.sel
        paras, spot = doc.paras[part], {}
        if n + 1 < len(paras) and not paras[n + 1].text and not paras[n + 1].pictures and paras[n + 1].home == paras[n].home:
            spot["at"] = paras[n + 1]
        else:
            def work():
                spot["at"] = doc.add_below(doc.paras[part][n], "")
            if await self.change(work) is None:
                return
        self.sel = (spot["at"].part, spot["at"].n)
        self.before = self.field.value = spot["at"].text
        self.build()
        self._changed_look()
        self.app.redraw()
        await self._focus()

    async def write_on(self, e=None):
        """The button under a document: a new line at its end."""
        if await self.commit():
            paras = self.doc.paras[self.doc.body]
            home = paras[0].home if paras else None
            last = next((p for p in reversed(paras) if not p.nested and p.home == home), None)
            if last is not None:
                await self.next_line((last.part, last.n - 1) if not last.text and not last.pictures and last.n else (last.part, last.n))

    async def commit(self):
        """Puts what was typed into the file. False when it could not be done."""
        if self.kind == "pdf":
            return await self.pdf_commit()
        if self.sel is None or (self.field.value or "") == self.before:
            return True
        text = self.field.value or ""
        if self.kind == "table":
            r, c = self.sel
            done = await self.change(lambda: self.doc.put(r, c, text))
        else:
            (part, n), count, goes_on = self.sel, len(self.doc.paras[self.sel[0]]), {}

            def write():
                goes_on["at"] = self.doc.write(self.doc.paras[part][n], text)
            done = await self.change(write)
        if done is None:
            return False
        if self.kind == "table":
            self.before = self.field.value = self.doc.typed(*self.sel)
            self.repaint({r for s, r, _c in self.doc.log if s == self.doc.current} | {self.sel[0]})
        elif len(self.doc.paras[part]) != count:  # new lines became paragraphs
            self.sel = (part, goes_on["at"].n)
            self.before = self.field.value = goes_on["at"].text
            self.build()
            self.app.refresh(self.file_body)
        else:
            self.before = self.field.value = goes_on["at"].text
            self._paint_para(self.sel)
        self._changed_look()
        if done:
            self.app.snack(done, seconds=5)
        return True

    async def change(self, work):
        """Runs one change of the file. None when it failed (the person is told why)."""
        app = self.app
        async with self.lock:
            try:
                out = await asyncio.to_thread(work)
            except office.OfficeError as ex:
                app.snack(str(ex), color="#C62828", seconds=6)
                return None
            except Exception as ex:
                app.remember_problem("Office file change", ex, self.entry["name"])
                app.snack("This change could not be made. The file is as it was.", color="#C62828", seconds=5)
                return None
        self.unsaved = True
        self.entry["changed"] = datetime.datetime.now().isoformat(timespec="seconds")
        if self.saver is None or self.saver.done():
            self.saver = asyncio.create_task(self._save_soon())
        return out if out is not None else ""

    async def leave(self):
        """Another page is opened, or the app goes out of sight: what was typed is kept, also without the ✓."""
        if self.doc is not None:
            await self.commit()
            await self.flush()

    async def _save_soon(self):
        await asyncio.sleep(1.5)
        await self.flush()

    async def flush(self):
        """Writes the changes into the app's copy of the file."""
        if not self.unsaved or self.doc is None:
            return
        doc, entry = self.doc, self.entry

        def write():
            data, path = doc.save(), self.path(entry)
            if not os.path.exists(self.path(entry, True)) and os.path.exists(path):
                shutil.copyfile(path, self.path(entry, True))  # how it was before your first change
            self._write_file(path, data)
            return len(data)
        async with self.lock:
            self.unsaved = False
            try:
                entry["size"] = await asyncio.to_thread(write)
                self.trouble = False
            except Exception as ex:
                self.unsaved = True
                if not self.trouble:
                    self.trouble = True
                    self.app.remember_problem("Office file saving", ex, entry["name"])
                    self.app.snack("Your last change could not be kept. Your phone may be full.", color="#C62828", seconds=6)
                return
        await self.update_entry(entry)

    async def undo(self, e=None):
        if self.doc is None or not self.doc.can_undo:
            return
        self.field.value = self.before
        if self.kind == "pdf":
            page = {}

            def work():
                page["n"] = self.doc.undo()
            if await self.change(work) is not None:
                await self.pdf_undone(page["n"])
            return
        sheet = self.doc.current if self.kind == "table" else None
        back = await self.change(self.doc.undo)
        if back is None:
            return
        if self.kind == "table":
            if isinstance(back, int) and back != sheet:
                self.doc.open_sheet(back)
                self.sel = None
            if self.sel:
                self.before = self.field.value = self.doc.typed(*self.sel)
        elif self.sel and self.sel[1] < len(self.doc.paras[self.sel[0]]):
            self.before = self.field.value = self.doc.paras[self.sel[0]][self.sel[1]].text
        else:
            self.sel = None
        self.build()
        self._changed_look()
        self.app.redraw()

    # ---------------------------------------------------------------- sheets
    def _paint_tabs(self):
        app, doc = self.app, self.doc

        def opener(i):
            async def go(e):
                if i == doc.current or not await self.commit():
                    return
                async with self.lock:
                    await asyncio.to_thread(doc.open_sheet, i)
                self.sel, self.first, self.count = None, 0, WINDOW
                self.build()
                app.redraw()
            return go
        self.tabs.controls = [
            ft.Container(ft.Text(doc.sheets[i], size=13, weight=ft.FontWeight.BOLD, color=app.INK if i == doc.current else "white", max_lines=1),
                         padding=ft.Padding(left=14, right=14, top=0, bottom=0), height=34, border_radius=17, alignment=ft.Alignment(0, 0), ink=True, on_click=opener(i),
                         bgcolor=app.GOLD if i == doc.current else app.card_colour()) for i in doc.shown]
        return True

    def _table_view(self):
        """The sheet: letters on top, numbers at the side, and the rows. It scrolls both ways."""
        doc, app = self.doc, self.app
        g = self.grid = doc.grid()
        last_r, last_c = g.last_row(), g.last_col()
        self.all_rows = [r for r in range(1, max(last_r + 6, 22) + 1) if r not in g.hidden_rows]
        frozen = [r for r in range(1, min(g.frozen[0], 5) + 1) if r in self.all_rows]
        body = [r for r in self.all_rows if r not in frozen]
        self.first = max(0, min(self.first, max(0, len(body) - 5)))
        rows = body[self.first:self.first + self.count]
        most = getattr(self, "wide", 0) or 24
        columns = [c for c in range(1, max(last_c + 1, 5) + 1) if c not in g.hidden_cols]
        self.cols, more_cols = columns[:most], len(columns) - most
        self.heading = self._find_heading(g, frozen)
        self.merge_at = {}
        for m in g.merges:
            if (m[2] - m[0] + 1) * (m[3] - m[1] + 1) <= 4000:
                for r in range(m[0], m[2] + 1):
                    for c in range(m[1], m[3] + 1):
                        self.merge_at[r, c] = m
        self._measure(frozen + rows)
        self.blocks = []
        letters = ft.GestureDetector(ft.Stack(
            [ft.Container(left=0, top=0, width=self.total, height=self.head_h, bgcolor=self.sheet["head"])]
            + [ft.Text(office.col_name(c), left=x, top=(self.head_h - 17 * self.big) / 2, width=w, text_align=ft.TextAlign.CENTER, size=12, color=self.sheet["head_ink"], weight=ft.FontWeight.BOLD)
               for c, x, w in zip(self.cols, self.x, self.w)], width=self.total, height=self.head_h), on_tap_up=self._tap_letter)
        items = [self._new_block(rows[i:i + BLOCK]) for i in range(0, len(rows), BLOCK)]
        if self.first:
            items.insert(0, self._more_rows("Show the rows above", self._earlier))
        left = len(body) - self.first - len(rows)
        if left > 0:
            items.append(self._more_rows(f"Show more rows ({left:,} left)", self._later))
        note = self._left_out()
        if note and left <= 0:
            items.append(ft.Container(ft.Text(note, size=12, color=self.sheet["head_ink"]), padding=12))
        self.rows_list = ft.ListView(items, expand=True, spacing=0, padding=0)
        top = [letters] + ([self._new_block(frozen)] if frozen else [])
        if more_cols > 0:
            def wider(e):
                self.wide = most + 24
                self.build()
                app.redraw()
            top[0] = ft.Row([letters, ft.TextButton(content=ft.Text(f"{more_cols} more", size=12, color=self.sheet["head_ink"]), on_click=wider, height=self.head_h)], spacing=0, tight=True)
        width = self.total + (90 if more_cols > 0 else 0)
        self.sideways = ft.Row([ft.Container(ft.Column(top + [self.rows_list], spacing=0, expand=True), width=width)], scroll=ft.ScrollMode.AUTO, expand=True,
                               vertical_alignment=ft.CrossAxisAlignment.STRETCH, spacing=0)
        return ft.Container(self._zoomed(self.sideways, 0.4, 3.0), expand=True, bgcolor=self.sheet["paper"], border_radius=14, clip_behavior=ft.ClipBehavior.ANTI_ALIAS)

    def _find_heading(self, g, frozen):
        """The row with the names of the columns."""
        if frozen:
            return frozen[-1]
        for r in sorted(g.rows)[:12]:
            words = [x for x in g.rows[r].values() if x.value is not None]
            if len(words) >= 2 and all(isinstance(x.value, str) and not x.formula for x in words):
                return r
        return 0

    def _measure(self, rows):
        """How wide every column is on the screen: as in the file, but wide enough for its numbers."""
        doc, g = self.doc, self.grid
        need = {}
        for r in rows:
            for c, cell in g.rows.get(r, {}).items():
                if cell.value is None and not cell.stale or (r, c) in self.merge_at:
                    continue
                is_text = isinstance(cell.value, str) and not doc.is_number(r, c)
                if is_text and c in g.widths:
                    continue
                size = text_width(doc.text(r, c)[:60], doc.look(r, c).bold) * self.big + 16
                need[c] = max(need.get(c, 0), min(size, (170 if is_text else 230) * self.big))
        self.w = [round(min(max((g.widths.get(c, 0) * 7 + 6) * self.big, need.get(c, 0), 58 if c in g.widths or c in need else 72), 250 * self.big)) for c in self.cols]
        self.x, at = [], self.num_w
        for w in self.w:
            self.x.append(at)
            at += w
        self.total = at

    def _new_block(self, rows):
        block = {"rows": rows}
        block["stack"] = ft.Stack(self._draw(rows), width=self.total, height=len(rows) * self.row_h)

        async def tapped(e):
            await self._tap(block, e)
        block["view"] = ft.GestureDetector(block["stack"], on_tap_up=tapped)
        self.blocks.append(block)
        return block["view"]

    def _more_rows(self, text, handler):
        return ft.Container(ft.TextButton(content=ft.Text(text, color=self.sheet["head_ink"], weight=ft.FontWeight.BOLD, size=13), on_click=handler), padding=6, alignment=ft.Alignment(-1, 0))

    async def _later(self, e):
        self.count += WINDOW * 2
        self.build()
        self.app.refresh(self.file_body)

    async def _earlier(self, e):
        step = min(self.first, WINDOW)
        self.first, self.count = self.first - step, self.count + step
        self.build()
        self.app.refresh(self.file_body)

    def _draw(self, rows):
        """Everything in a few rows of the sheet: lines, colours, words, and the gold frame."""
        doc, g, look = self.doc, self.grid, self.sheet
        height, line = len(rows) * self.row_h, ft.Paint(color=look["line"], stroke_width=1, style=ft.PaintingStyle.STROKE)
        path = []
        for x, w in zip(self.x, self.w):
            path += [cv.Path.MoveTo(x + w - 0.5, 0), cv.Path.LineTo(x + w - 0.5, height)]
        for k in range(1, len(rows) + 1):
            path += [cv.Path.MoveTo(self.num_w, k * self.row_h - 0.5), cv.Path.LineTo(self.total, k * self.row_h - 0.5)]
        kids = [ft.Container(left=0, top=0, width=self.num_w, height=height, bgcolor=look["head"]), cv.Canvas([cv.Path(path, line)], left=0, top=0, width=self.total, height=height)]
        done = set()
        for k, r in enumerate(rows):
            y = k * self.row_h
            kids.append(ft.Text(str(r), left=0, top=y + (self.row_h - 15 * self.big) / 2, width=self.num_w - 6, text_align=ft.TextAlign.RIGHT, size=11, color=look["head_ink"]))
            row = g.rows.get(r, {})
            for j, c in enumerate(self.cols):
                x, w, tall = self.x[j], self.w[j], self.row_h
                area = self.merge_at.get((r, c))
                if area:
                    if area in done:
                        continue
                    done.add(area)
                    r0, c0 = area[:2]
                    w = sum(self.w[i] for i, cc in enumerate(self.cols) if c <= cc <= area[3])
                    tall = self.row_h * sum(1 for rr in rows[k:] if rr <= area[2])
                    cell = g.cell(r0, c0) if r == r0 or k == 0 else None
                    r1, c1 = r0, c0
                else:
                    cell, r1, c1 = row.get(c), r, c
                style = doc.look(r1, c1) if cell or area else None
                paper = (night_fill(style.fill, look["paper"]) if self.night else style.fill) if style and style.fill else look["paper"]
                if area or paper != look["paper"]:
                    kids.append(ft.Container(left=x, top=y, width=w - 1, height=tall - 1, bgcolor=paper))
                if cell is None:
                    continue
                words = doc.text(r1, c1)
                if not words:
                    continue
                words = words.replace("\n", " ")
                number = type(cell.value) is float or doc.is_number(r1, c1)
                side = style.align if style.align in ("left", "center", "right") else ("right" if number else "center" if isinstance(cell.value, (bool, office.Err)) else "left")
                ink = None if paper != (style.fill or paper) and style.ink and _grey(style.ink) else style.ink  # the night made this cell dark: black letters become light ones
                if side == "left" and not area and not number:  # long words run on over empty cells, as in Excel
                    need, i = text_width(words, style.bold) * self.big + 14, j + 1
                    while w < need and i < len(self.cols):
                        beside = row.get(self.cols[i])
                        if (r, self.cols[i]) in self.merge_at or beside is not None and (beside.value is not None or beside.formula or doc.look(r, self.cols[i]).fill):
                            break
                        w += self.w[i]
                        i += 1
                kids.append(ft.Text(words, left=x + 6, top=y + (tall - 18 * self.big) / 2, width=max(10, w - 12), size=13, max_lines=1, no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS,
                                    weight=ft.FontWeight.BOLD if style.bold else None, italic=style.italic or None,
                                    style=ft.TextStyle(decoration=ft.TextDecoration.LINE_THROUGH) if style.strike else None,
                                    color=readable(ink, paper, look["ink"]), text_align={"left": ft.TextAlign.LEFT, "right": ft.TextAlign.RIGHT, "center": ft.TextAlign.CENTER}[side]))
        if self.sel and self.kind == "table":
            r, c = self.sel
            area = self.merge_at.get((r, c)) or (r, c, r, c)
            spots = [k for k, rr in enumerate(rows) if area[0] <= rr <= area[2]]
            sides = [j for j, cc in enumerate(self.cols) if area[1] <= cc <= area[3]]
            if spots and sides:
                kids.append(ft.Container(left=self.x[sides[0]] - 1, top=spots[0] * self.row_h - 1, width=sum(self.w[j] for j in sides) + 1, height=len(spots) * self.row_h + 1,
                                         border=ft.Border.all(2.5, "#E0A800" if not self.night else self.app.GOLD), border_radius=3))
        return kids

    def repaint(self, rows):
        """Draws the blocks with these rows again (all of them when a number no longer fits)."""
        old = list(self.w)
        self._measure([r for b in self.blocks for r in b["rows"]])
        g = self.grid = self.doc.grid()
        if old != self.w or max((r for r in rows), default=0) > max(self.all_rows, default=0) or g.last_col() + 1 > self.cols[-1] and len(self.cols) < 24:
            self.build()
            self.app.refresh(self.file_body)
            return
        for b in self.blocks:
            if rows & set(b["rows"]):
                b["stack"].controls = self._draw(b["rows"])
                self.app.refresh(b["stack"])

    def _show_choice(self, *spots):
        """Moves the gold frame: only the blocks it leaves and enters are drawn again."""
        if self.kind == "table":
            rows = {s[0] for s in spots if s}
            for m in {self.merge_at.get(s) for s in spots if s} - {None}:
                rows |= set(range(m[0], m[2] + 1))
            for b in self.blocks:
                if rows & set(b["rows"]):
                    b["stack"].controls = self._draw(b["rows"])
                    self.app.refresh(b["stack"])
        elif self.kind == "pdf":
            self._pdf_frames()
        else:
            for s in spots:
                if s:
                    self._paint_para(s)

    def _column_at(self, x):
        return next((c for c, a, w in zip(self.cols, self.x, self.w) if a <= x < a + w), None)

    async def _tap(self, block, e):
        x, y = e.local_position.x, e.local_position.y
        r = block["rows"][max(0, min(int(y // self.row_h), len(block["rows"]) - 1))]
        if x < self.num_w:
            self.row_menu(r)
            return
        c = self._column_at(x)
        if c is None:
            return
        area = self.merge_at.get((r, c))
        spot = (area[0], area[1]) if area else (r, c)
        await self.select(*spot, focus=spot == self.sel)

    async def select(self, r, c, focus=False):
        """Shows a cell in the bar. Tapping it a second time opens the keyboard."""
        old = self.sel
        if old != (r, c) and not await self.commit():
            return
        self.sel = (r, c)
        if old != self.sel:
            self.before = self.field.value = self.doc.typed(r, c)
            on_screen = any(r in b["rows"] for b in self.blocks) and c in self.cols
            if not on_screen:
                self._bring(r, c)
            else:
                self._show_choice(old, self.sel)
            self.paint_bar()
            self.app.refresh(self.bar)
        if focus:
            await self._focus()

    async def _focus(self):
        try:
            await self.field.focus()
            if (self.kind == "table" or self.kind == "pdf" and self.pdf_one_line()) and self.field.value:
                self.field.selection = ft.TextSelection(base_offset=0, extent_offset=len(self.field.value))
                self.app.refresh(self.field)
        except Exception:
            pass

    def _bring(self, r, c):
        """Draws the part of the sheet where this cell is."""
        g = self.doc.grid()
        frozen = min(g.frozen[0], 5)
        place = sum(1 for k in range(frozen + 1, r) if k not in g.hidden_rows)
        if not self.first <= place < self.first + self.count - 2:
            self.first, self.count = max(0, place - 4), WINDOW
        if c not in self.cols:
            self.wide = max(24, c + 4)
        self.build()
        self.app.refresh(self.file_body)
        asyncio.create_task(self._scroll_to(place - self.first, c))

    async def _scroll_to(self, k, c):
        try:
            await asyncio.sleep(0.05)
            await self.rows_list.scroll_to(offset=max(0, (k - 2) * self.row_h), duration=0)
            j = self.cols.index(c)
            if self.x[j] + self.w[j] > ((self.app.page.width or 400) - 30) / self.zoom:
                await self.sideways.scroll_to(offset=max(0, self.x[j] - 90), duration=0)
        except Exception:
            pass

    def on_keyboard(self, open_now):
        """The keyboard takes half of the screen: bring the cell you type in back into view."""
        if open_now and self.kind == "pdf":
            self.pdf_keyboard()
        if open_now and self.kind == "table" and self.sel and self.doc:
            r, c = self.sel
            k = next((i for i, rr in enumerate(rr for b in self.blocks for rr in b["rows"] if rr > min(self.grid.frozen[0], 5)) if rr == r), None)
            if k is not None and k > 3:
                asyncio.create_task(self._scroll_to(k, c))

    async def _tap_letter(self, e):
        """A tap on a letter: what the numbers in that column add up to."""
        c = self._column_at(e.local_position.x)
        if c is None:
            return
        app, doc, g = self.app, self.doc, self.grid
        total = doc.total_row()
        numbers, code = [], None
        for r in sorted(g.rows):
            cell = g.rows[r].get(c)
            if cell and doc.is_number(r, c) and r != total and (not total or r < total) and r not in g.hidden_rows:
                value = cell.value if type(cell.value) is float else office.read_typed(cell.value)[0]
                if type(value) is float and not office.is_date_format(doc.look(r, c).code):
                    numbers.append(value)
                    code = code or doc.look(r, c).code
        head = (doc.text(self.heading, c).strip() if self.heading else "") or f"Column {office.col_name(c)}"
        if not numbers:
            app.snack(f"{head}: there are no numbers to add up.", seconds=3)
            return

        def show(v):
            return office.format_value(v, code) if code not in (None, "General") else f"{v:,.2f}".removesuffix(".00")

        def line(label, value):
            return ft.Row([ft.Text(label, color=app.DARK_TEXT, size=14, expand=True), ft.Text(value, color=app.PURPLE_TEXT, size=15, weight=ft.FontWeight.BOLD)])
        app.show_dialog(ft.AlertDialog(
            bgcolor="#FFFFFF", title=ft.Text(head, color=app.PURPLE_TEXT, weight=ft.FontWeight.BOLD),
            content=ft.Column([line("Total", show(sum(numbers))), line("Numbers", f"{len(numbers):,}"), line("Average", show(sum(numbers) / len(numbers))),
                               line("Highest", show(max(numbers))), line("Lowest", show(min(numbers)))], tight=True, spacing=8, width=260),
            actions=[ft.TextButton("Close", on_click=lambda ev: app.page.pop_dialog(), style=ft.ButtonStyle(color=app.PURPLE_TEXT))]))
        app.redraw()

    async def new_row(self, e=None):
        """A new line of the list: above the total when there is one, with the same sums as the line before."""
        if not await self.commit():
            return
        spot = {}

        def work():
            spot["r"] = self.doc.new_entry()
        if await self.change(work) is None:
            return
        r = spot["r"]
        self.sel = None
        g = self.doc.grid()
        columns = sorted(g.rows.get(self.heading or 0, {})) or self.cols
        first = next((c for c in columns if not (g.cell(r, c) and g.cell(r, c).formula)), 1)
        self._changed_look()
        self.sel = (r, first)
        self.before = self.field.value = self.doc.typed(r, first)
        self._bring(r, first)
        await self._focus()

    def row_menu(self, r):
        app, doc = self.app, self.doc

        def act(work, done, after=None):
            async def go(e):
                if not await self.commit():
                    return
                if await self.change(work) is None:
                    return
                self.sel = None
                self.build()
                self._changed_look()
                app.snack(done, color="#2E8B57", seconds=3)
            return go
        rows = [app.make_option_row(ft.Icons.VERTICAL_ALIGN_TOP_ROUNDED, "Put an empty row above it", "#2E8B57", act(lambda: doc.insert_row(r), f"Row {r} is new.")),
                app.make_option_row(ft.Icons.VERTICAL_ALIGN_BOTTOM_ROUNDED, "Put an empty row under it", "#2E8B57", act(lambda: doc.insert_row(r + 1), f"Row {r + 1} is new.")),
                app.make_option_row(ft.Icons.DELETE_OUTLINE_ROUNDED, "Take this row out", "#C62828", act(lambda: doc.delete_row(r), f"Row {r} is gone. Undo brings it back."))]
        app.show_menu_dialog(f"Row {r}", rows)

    # ---------------------------------------------------------------- documents and slides
    def _paper_view(self):
        """The paper: paragraphs and tables one under the other; a presentation gets a card for every slide."""
        doc = self.doc
        self.views = {}
        shown = doc.show()
        groups = []
        for b in shown:
            if b.kind == "head":
                groups.append([b])
            elif doc.slides and groups:
                groups[-1].append(b)
            else:
                groups.append([b])
        self.groups = groups
        size = 12 if doc.slides else WINDOW
        count = self.count if not doc.slides else max(size, self.count // 5)
        self.first = max(0, min(self.first, len(groups) - 1))
        part = groups[self.first:self.first + count]
        self.waiting, self.holders, room, items = [], [], (self.app.page.width or 400) - 44, []
        if self.first:
            items.append(self._paper_more("Show what comes before", self._earlier))
        for i, group in enumerate(part):
            if doc.slides:
                kids = [ft.Text(group[0].title, size=12, color=self.sheet["head_ink"], weight=ft.FontWeight.BOLD)] + [self._block_view(b, room) for b in group[1:]]
                if len(kids) == 1:
                    kids.append(ft.Text("No words on this slide.", size=13, color=self.sheet["head_ink"], italic=True))
                items.append(ft.Container(ft.Column(kids, spacing=0, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH), bgcolor=self.sheet["paper"], border_radius=14,
                                          padding=ft.Padding(left=14, right=14, top=10, bottom=14), margin=ft.Margin(left=0, right=0, top=0, bottom=10)))
            else:
                items.append(ft.Container(self._block_view(group[0], room), bgcolor=self.sheet["paper"],
                                          padding=ft.Padding(left=14, right=14, top=14 if i == 0 else 0, bottom=0)))
        left = len(groups) - self.first - len(part)
        if left <= 0 and not doc.slides:
            items.append(self._paper_more("+ New line at the end", self.write_on))
        if left > 0:
            items.append(self._paper_more(f"Show more ({left:,} left)", self._later))
        elif self._left_out():
            items.append(ft.Container(ft.Text(self._left_out(), size=12, color=self.sheet["head_ink"] if not doc.slides else self.app.SOFT_TEXT),
                                      bgcolor=None if doc.slides else self.sheet["paper"], padding=ft.Padding(left=14, right=14, top=14, bottom=14)))
        self.rows_list = ft.ListView(items, expand=True, spacing=0, padding=0)
        self._start_pictures()
        return ft.Container(self._zoomed(self.rows_list, 0.6, 3.0, wraps=True), expand=True, bgcolor=None if doc.slides else self.sheet["paper"], border_radius=14, clip_behavior=ft.ClipBehavior.ANTI_ALIAS)

    def _paper_more(self, text, handler):
        return ft.Container(ft.TextButton(content=ft.Text(text, color=self.app.GOLD if self.doc.slides else self.sheet["head_ink"], weight=ft.FontWeight.BOLD, size=13), on_click=handler), padding=8)

    # ---- the pictures between the words
    @staticmethod
    def _made_ready(doc, part):
        """A picture from the file, small enough for a phone: (bytes, width, height, see-through). None: it can't be shown."""
        try:
            from PIL import Image, ImageOps
            data = doc.package.read(part)
            with Image.open(io.BytesIO(data)) as im:
                w, h = im.size
                if w * h > 80_000_000:
                    return None
                clear = im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info
                if len(data) < 250_000 and max(w, h) <= 1600 and im.format in ("PNG", "JPEG", "GIF", "WEBP", "BMP"):
                    return (data, h, w, clear) if im.getexif().get(274, 1) in (5, 6, 7, 8) else (data, w, h, clear)
                im.draft("RGB", (1100, 1100))
                small = ImageOps.exif_transpose(im)
                small.thumbnail((1100, 1500))
                out = io.BytesIO()
                small.convert("RGBA" if clear else "RGB").save(out, "PNG" if clear else "JPEG", quality=86)
                return out.getvalue(), *small.size, clear
        except Exception:  # a kind of picture that only Windows can draw
            return None

    def _picture(self, image, room):
        """The place of a picture. The picture comes a moment after the words, so a file opens at once.
        room: how wide it may be when the file is shown at its usual size."""
        holder = ft.Container(bgcolor=self.sheet["head"], border_radius=3, clip_behavior=ft.ClipBehavior.HARD_EDGE)
        self.holders.append((holder, image, room))
        self._size(holder, image, room * self._narrow())
        if image[0] not in self.pics:
            self.waiting.append((holder, image, room))
        return ft.Row([holder], alignment=ft.MainAxisAlignment.START)

    def _size(self, holder, image, room):
        """The measures of the place, and the picture in it when it is there already."""
        part, cx, cy = image
        wide = (room * min(1, cx / self.doc.wide * 1.6) if self.doc.slides else min(room, cx / 9525)) if cx else 0
        if part in self.pics:
            self._fill(holder, image, room, max(8, wide))
            return
        holder.width, holder.height = max(8, wide or room * 0.6), min(560, max(1, (wide or room * 0.6) * (cy / cx if cx and cy else 0.6)))

    def _fill(self, holder, image, room, wide):
        ready = self.pics.get(image[0])
        if ready is None:
            holder.content, holder.bgcolor, holder.height, holder.width = self._picture_words("A picture stands here"), None, None, min(room, 220)
            return
        data, w, h, clear = ready
        _part, cx, cy = image
        wide = wide if cx else max(8, min(room, w))
        shape = h / max(1, w)
        if cx and cy and not 1 / 8 < (cy / cx) / shape < 8:
            shape = cy / cx  # a dot that is stretched into a line
        high = max(1, wide * shape)
        if high > 560:
            wide, high = wide * 560 / high, 560
        holder.width, holder.height, holder.bgcolor = wide, high, "#F6F3FA" if clear and self.night else None
        holder.content = ft.Image(src=data, width=wide, height=high, fit=ft.BoxFit.FILL, cache_width=round(min(1400, max(16, wide * 3))) if w > wide * 3 else None)

    def _picture_words(self, text):
        return ft.Row([ft.Icon(ft.Icons.IMAGE_OUTLINED, size=16, color=self.sheet["head_ink"]), ft.Text(text, size=12, color=self.sheet["head_ink"], italic=True)], spacing=6, tight=True)

    def _start_pictures(self):
        if self.waiting and (self.painter is None or self.painter.done()):
            self.painter = asyncio.create_task(self._bring_pictures())

    async def _bring_pictures(self):
        while self.waiting:
            doc, (holder, image, room) = self.doc, self.waiting.pop(0)
            if image[0] not in self.pics:
                async with self.lock:
                    ready = await asyncio.to_thread(self._made_ready, doc, image[0])
                if self.doc is not doc:
                    continue
                while len(self.pics) > 50:
                    self.pics.pop(next(iter(self.pics)))
                self.pics[image[0]] = ready
            self._size(holder, image, room * self._narrow())
            self.app.refresh(holder)

    def _block_view(self, block, room):
        if block.kind == "head":
            return ft.Container(ft.Row([ft.Text(block.title, size=12, color=self.sheet["head_ink"], weight=ft.FontWeight.BOLD), ft.Container(height=1, bgcolor=self.sheet["line"], expand=True)],
                                       spacing=8), padding=ft.Padding(left=0, right=0, top=10, bottom=6))
        if block.kind == "text":
            return self._para_view(block.para, room)
        if block.kind == "picture":
            return ft.Container(self._picture(block.image, room), padding=ft.Padding(left=4, right=4, top=6, bottom=4))
        wide = max((len(row) for row in block.rows), default=1)
        across = wide * 104 if wide > 4 else room
        lines = []
        for row in block.rows:
            weights = block.widths if len(block.widths) == len(row) and min(block.widths, default=0) > 0 else [1] * len(row)
            top = max(weights)
            lines.append(ft.Row([ft.Container(ft.Column([self._para_view(p, max(24, across * w / max(1, sum(weights)) - 21)) for p in cell], spacing=0, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
                                              padding=ft.Padding(left=6, right=6, top=4, bottom=4), expand=max(1, round(w * 100 / top)), border=ft.Border.all(0.6, self.sheet["line"]))
                                 for cell, w in zip(row, weights)], spacing=0, vertical_alignment=ft.CrossAxisAlignment.STRETCH, intrinsic_height=True))
        table = ft.Column(lines, spacing=0, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        if wide > 4:  # too narrow for a phone: slide it sideways
            table = ft.Row([ft.Container(table, width=across)], scroll=ft.ScrollMode.AUTO)
        return ft.Container(table, padding=ft.Padding(left=0, right=0, top=6, bottom=8))

    def _para_view(self, para, room):
        key = (para.part, para.n)
        self.rooms[key] = room

        async def tap(e):
            await self.select_para(self.doc.paras[key[0]][key[1]], focus=self.sel == key)
        view = ft.Container(self._para_words(para), on_click=tap, border_radius=6, padding=ft.Padding(left=4, right=4, top=3, bottom=4),
                            bgcolor=self.sheet["mark"] if self.sel == key else None)
        self.views[key] = view
        return view

    def _para_words(self, para):
        doc, look = self.doc, self.sheet
        paper = look["mark"] if self.sel == (para.part, para.n) else look["paper"]
        spans = []
        for words, run in doc.runs(para):
            if doc.slides:
                size = 19 if para.title else max(13, min(18, (run.size or 18) * 0.8))
                bold = run.bold or para.title
            else:
                size, bold = max(11.5, min(27, (run.size or 11) * 1.32)), run.bold
            lines = [d for d, on in ((ft.TextDecoration.UNDERLINE, run.under), (ft.TextDecoration.LINE_THROUGH, run.strike)) if on]
            spans.append(ft.TextSpan(words, ft.TextStyle(size=size, weight=ft.FontWeight.BOLD if bold else None, italic=bool(run.italic) or None, bgcolor=run.mark,
                                                         decoration=lines[0] if lines else None, color=readable(run.ink, run.mark or paper, look["ink"]))))
        extra = []
        for image in para.images:
            extra.append(self._picture(image, self.rooms.get((para.part, para.n), 300) - 8))
            extra[-1].alignment = {"center": ft.MainAxisAlignment.CENTER, "right": ft.MainAxisAlignment.END, "end": ft.MainAxisAlignment.END}.get(para.align, ft.MainAxisAlignment.START)
        rest = para.pictures - len(para.images)
        if rest > 0:
            extra.append(self._picture_words("A picture or chart stands here" if rest == 1 else f"{rest} pictures or charts stand here"))
        side = {"center": ft.TextAlign.CENTER, "right": ft.TextAlign.RIGHT, "end": ft.TextAlign.RIGHT, "both": ft.TextAlign.LEFT}.get(para.align, ft.TextAlign.LEFT)
        text = ft.Text(spans=spans, size=14.5, color=look["ink"], text_align=side, style=ft.TextStyle(height=1.35)) if spans else (ft.Container(height=0 if extra else 18))
        label = para.label or ("•" if para.bullet and spans and not para.title else "")
        depth = int(para.num[1] or 0) if para.label and para.num else para.level if doc.slides else 0
        if label:
            text = ft.Row([ft.Text(label, size=14.5, color=look["ink"], style=ft.TextStyle(height=1.35)), ft.Container(text, expand=True)], spacing=8, vertical_alignment=ft.CrossAxisAlignment.START)
        if depth:
            text = ft.Container(text, padding=ft.Padding(left=16 * min(depth, 5), right=0, top=0, bottom=0))
        parts = [text] + extra
        if para.page_break:
            parts.append(ft.Row([ft.Text("Next page", size=11, color=look["head_ink"]), ft.Container(height=1, bgcolor=look["line"], expand=True)], spacing=8))
        return parts[0] if len(parts) == 1 else ft.Column(parts, spacing=4, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

    def _paint_para(self, key):
        view, paras = self.views.get(key), self.doc.paras.get(key[0], [])
        if view is not None and key[1] < len(paras):
            view.content = self._para_words(paras[key[1]])
            view.bgcolor = self.sheet["mark"] if self.sel == key else None
            self.app.refresh(view)
            self._start_pictures()

    async def select_para(self, para, focus=False):
        key, old = (para.part, para.n), self.sel
        if old != key:
            count = len(self.doc.paras[key[0]])
            if not await self.commit():
                return
            if old and old[0] == key[0] and old[1] < key[1]:
                key = (key[0], key[1] + len(self.doc.paras[key[0]]) - count)  # new lines were typed above it
            old, self.sel = self.sel, key
            self.before = self.field.value = self.doc.paras[key[0]][key[1]].text
            self._show_choice(old, key)
            self.paint_bar()
            self.app.refresh(self.bar)
        if focus:
            await self._focus()

    # ---------------------------------------------------------------- menus
    async def cell_menu(self, e=None):
        """More for the cell, or for the paragraph."""
        app, doc = self.app, self.doc
        if self.sel is None:
            return
        if self.kind == "pdf":
            await self.pdf_menu()
            return

        async def copy(ev):
            await app.copy_to_clipboard(self.field.value or "")
            app.snack("Copied.", color="#2E8B57", seconds=2)

        async def empty(ev):
            self.field.value = ""
            await self.save_here()

        async def paste(ev):
            text = await app.read_clipboard()
            if text:
                self.field.value = text
                app.refresh(self.field)
        rows = [app.make_option_row(ft.Icons.COPY_ROUNDED, "Copy what stands here", "#1E88E5", copy),
                app.make_option_row(ft.Icons.PASTE_ROUNDED, "Paste in its place", "#1E88E5", paste),
                app.make_option_row(ft.Icons.BACKSPACE_OUTLINED, "Make it empty", "#EF6C00", empty)]
        if self.kind == "table":
            r = self.sel[0]
            rows.append(app.make_option_row(ft.Icons.TABLE_ROWS_ROUNDED, f"Row {r}: add or take out", "#2E8B57", lambda ev: self.row_menu(r)))
            app.show_menu_dialog(office.cell_name(*self.sel), rows)
            return
        part, n = self.sel
        para = doc.paras[part][n]

        async def below(ev):
            if await self.commit():
                await self.next_line()

        async def remove(ev):
            self.field.value = self.before
            if await self.change(lambda: doc.remove(doc.paras[part][n])) is None:
                return
            self.sel = None
            self.build()
            self._changed_look()
            app.snack("Taken out. Undo brings it back.", color="#2E8B57", seconds=3)
        rows.append(app.make_option_row(ft.Icons.ADD_ROUNDED, "New line under it", "#2E8B57", below))
        rows.append(app.make_option_row(ft.Icons.DELETE_OUTLINE_ROUNDED, "Take it out" + (", with its picture" if para.pictures else ""), "#C62828", remove))
        app.show_menu_dialog("These words", rows)

    async def file_menu(self, e=None):
        """Save, send, and the rest for the open file."""
        app, entry = self.app, self.entry
        if not await self.commit():
            return
        self.paint_bar()

        async def share(ev):
            await self.send(entry)

        async def save(ev):
            await self.save_to_phone(entry)

        async def search(ev):
            await self.find()
        rows = [app.make_option_row(ft.Icons.SEND_ROUNDED, "Send (WhatsApp, email...)", "#2E8B57", share),
                app.make_option_row(ft.Icons.DOWNLOAD_ROUNDED, "Save to my phone", "#1E88E5", save),
                app.make_option_row(ft.Icons.SEARCH_ROUNDED, "Find words" + (" and change them" if self.kind == "paper" else ""), "#8E24AA", search),
                app.make_option_row(ft.Icons.EDIT_ROUNDED, "Change the name", "#8E24AA", lambda ev: self.rename(entry))]
        if os.path.exists(self.path(entry, True)) or self.doc.can_undo:
            rows.append(app.make_option_row(ft.Icons.RESTORE_ROUNDED, "Undo all my changes", "#C62828", lambda ev: self.ask_start_over()))
        app.show_menu_dialog(entry["name"], rows)

    def ask_start_over(self):
        app, entry = self.app, self.entry

        async def yes(e):
            app.page.pop_dialog()
            await self.flush()
            first = self.path(entry, True)
            if os.path.exists(first):
                os.replace(first, self.path(entry))
            entry["changed"] = ""
            entry["size"] = os.path.getsize(self.path(entry))
            await self.update_entry(entry)
            self.unsaved, self.sel = False, None
            await self.open_entry(entry)
            self._changed_look()
            app.redraw()
        app.show_dialog(ft.AlertDialog(modal=True, bgcolor="#FFFFFF", title=ft.Text("Undo all your changes?", color=app.PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                                       content=ft.Text("The file goes back to how it was when you opened it for the first time.", color=app.DARK_TEXT),
                                       actions=[ft.TextButton("Keep my changes", on_click=lambda e: app.page.pop_dialog(), style=ft.ButtonStyle(color=app.PURPLE_TEXT)),
                                                ft.TextButton("Undo all", on_click=yes, style=ft.ButtonStyle(color="#C62828"))]))
        app.redraw()

    async def _bytes(self, entry):
        if self.entry is not None and entry["id"] == self.entry["id"]:
            await self.commit()
            await self.flush()
        return await asyncio.to_thread(self._read_file, self.path(entry))

    async def send(self, entry):
        app = self.app
        try:
            data = await self._bytes(entry)
        except OSError as ex:
            app.remember_problem("Office file sending", ex)
            app.snack("The file could not be read. Please try again.", color="#C62828")
            return
        if not await app.share_file(data, entry["name"], MIME.get(office.ending(entry["name"]), "application/octet-stream")):
            await self.save_to_phone(entry)

    async def save_to_phone(self, entry):
        app, ext = self.app, office.ending(entry["name"])
        try:
            data = await self._bytes(entry)
            path = await app.save_file(dialog_title="Save the file", file_name=entry["name"], file_type=ft.FilePickerFileType.CUSTOM, allowed_extensions=[ext], src_bytes=data)
        except Exception as ex:
            app.remember_problem("Office file saving to the phone", ex)
            app.snack("The file could not be saved. Please try again.", color="#C62828")
            return
        done = path or (app.page.web and path is None)
        app.snack("Saved to your phone." if done else "Not saved.", color="#2E8B57" if done else app.PURPLE_TEXT)

    async def find(self, e=None):
        """Looks for words; in a document they can be changed everywhere at once."""
        app, doc = self.app, self.doc
        if self.kind == "pdf" and not await self._pdf_ready() or not await self.commit():
            return
        words = app.dlg_field(label="Find", autofocus=True, max_length=60)
        new = app.dlg_field(label="Change it to", max_length=200)
        found = ft.Column([], spacing=0, tight=True, scroll=ft.ScrollMode.AUTO, height=0)
        message = ft.Text("", size=12, color="#666666", visible=False)

        async def look(ev=None):
            text = (words.value or "").strip()
            if not text:
                return
            if self.kind == "pdf" and len(doc.sizes) > 8:
                message.visible, message.value = True, "Looking..."
                app.redraw()
            async with self.lock:
                hits = await asyncio.to_thread(doc.find, text, 60)
            message.visible = True
            message.value = "Nothing found." if not hits else f"{'60 or more' if len(hits) >= 60 else len(hits)} found. Tap one to go there."
            found.controls = [self._hit(h, text) for h in hits]
            found.height = min(230, 46 * len(hits))
            app.redraw()

        async def change_all(ev):
            old = (words.value or "").strip()
            if not old:
                return
            count = {}

            def work():
                count["n"] = doc.replace_all(old, new.value or "")
            app.page.pop_dialog()
            if await self.change(work) is None:
                return
            n = count["n"]
            if n:
                self.sel = None
                self.build()
                self._changed_look()
            app.snack(f"Changed in {n} place{'s' if n != 1 else ''}. Undo takes it back." if n else f"\"{old}\" is not in this file.", color="#2E8B57" if n else app.PURPLE_TEXT, seconds=4)
        words.on_submit = look
        paper = self.kind == "paper"
        app.show_dialog(ft.AlertDialog(
            bgcolor="#FFFFFF", scrollable=True, title=ft.Text("Find and change" if paper else "Find", color=app.PURPLE_TEXT, weight=ft.FontWeight.BOLD),
            content=ft.Container(ft.Column([words] + ([new] if paper else []) + [message, found], spacing=10, tight=True), width=290),
            actions=[ft.TextButton("Close", on_click=lambda ev: app.page.pop_dialog(), style=ft.ButtonStyle(color=app.PURPLE_TEXT))]
            + ([ft.TextButton("Change all", on_click=change_all, style=ft.ButtonStyle(color=app.PURPLE_TEXT))] if paper else [])
            + [ft.TextButton("Find", on_click=look, style=ft.ButtonStyle(color=app.PURPLE_TEXT))]))
        app.redraw()

    def _hit(self, hit, words):
        """One line in the list of places where the words were found."""
        app, doc = self.app, self.doc
        if self.kind == "table":
            s, r, c = hit
            head, line = office.cell_name(r, c) + (f", {doc.sheets[s]}" if len(doc.shown) > 1 else ""), doc.text(r, c, s)
        else:
            if self.kind == "pdf":
                page, hit = hit
            text = hit.text.replace("\n", " ").replace("\t", " ")
            at = max(0, text.lower().find(words.lower()) - 14)
            head, line = f"Page {page + 1}" if self.kind == "pdf" else doc.titles[hit.part] or "", ("..." if at else "") + text[at:at + 70]

        async def go(e):
            app.page.pop_dialog()
            if self.kind == "pdf":
                await self.pdf_show(page, hit)
                return
            if self.kind == "table":
                if s != doc.current:
                    async with self.lock:
                        await asyncio.to_thread(doc.open_sheet, s)
                self.sel = (r, c)
                self.before = self.field.value = doc.typed(r, c)
                self._bring(r, c)
            else:
                self.sel = (hit.part, hit.n)
                self.before = self.field.value = doc.paras[hit.part][hit.n].text
                place = next((i for i, group in enumerate(self.groups) for b in group
                              if b.para is not None and (b.para.part, b.para.n) == self.sel or b.rows and any((p.part, p.n) == self.sel for row in b.rows for cell in row for p in cell)), 0)
                self.first = max(0, place - (0 if doc.slides else 2))
                self.build()
            app.redraw()
        return ft.Container(ft.Column(([ft.Text(head, size=11, color="#757575")] if head else []) + [ft.Text(line, size=14, color=app.PURPLE_TEXT, weight=ft.FontWeight.BOLD, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)],
                                      spacing=0, tight=True), padding=ft.Padding(left=4, right=4, top=5, bottom=5), height=46, on_click=go, ink=True, border_radius=8)

    def _left_out(self):
        """What is in the file but not on the screen."""
        package = getattr(self.doc, "package", None)
        if package is None:
            return ""
        names = list(package.names)
        shown = self.doc.images() if self.kind == "paper" else set()
        pictures = sum(1 for n in names if "/media/" in n and n not in shown)
        charts = sum(1 for n in names if "/charts/chart" in n and n.endswith(".xml"))
        words = [f"{n} {one if n == 1 else one + 's'}" for n, one in ((pictures, "picture"), (charts, "chart")) if n]
        if not words:
            return ""
        one = pictures + charts == 1
        return f"This file also has {' and '.join(words)}. {'It is' if one else 'They are'} not shown here, but {'it stays' if one else 'they stay'} in the file."
