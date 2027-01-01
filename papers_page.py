"""My documents: the page with your NIN slip, driver's licence, passport and the rest, the page of one of them, cutting a card
out of its photo, and a copy for somebody with "Only for ..." across it. How they are kept is in papers.py; main.py hands over
what is needed of the app itself (kit)."""
import asyncio
import datetime
import json

import flet as ft
import flet.canvas as cv

import papers

GOLD, INK, SOFT = "#FFD54F", "#2A0845", "#D9CFE6"
PURPLE, DARK, QUIET = "#4B0082", "#222222", "#666666"  # on the white windows; at night main.py turns them light
CENTRE, MIDDLE, STRETCH = ft.Alignment(0, 0), ft.CrossAxisAlignment.CENTER, ft.CrossAxisAlignment.STRETCH
BOLD, HEAVY = ft.FontWeight.BOLD, ft.FontWeight.W_800
COLOURS = {"good": "#5DE88C", "soon": "#FFB74D", "over": "#FF8A80"}
I = ft.Icons
LOOKS = {"id": (I.FINGERPRINT_ROUNDED, "#80CBC4"), "voter": (I.HOW_TO_VOTE_ROUNDED, "#AED581"), "licence": (I.DRIVE_ETA_ROUNDED, "#FFB74D"), "passport": (I.TRAVEL_EXPLORE_ROUNDED, "#64B5F6"),
         "birth": (I.CHILD_CARE_ROUNDED, "#F48FB1"), "school": (I.SCHOOL_ROUNDED, "#CE93D8"), "work": (I.BADGE_ROUNDED, "#90CAF9"), "health": (I.HEALTH_AND_SAFETY_ROUNDED, "#EF9A9A"),
         "car": (I.CAR_RENTAL_ROUNDED, "#FFCC80"), "house": (I.HOME_WORK_ROUNDED, "#BCAAA4"), "marriage": (I.FAVORITE_ROUNDED, "#F06292"), "other": (I.DESCRIPTION_ROUNDED, "#B0BEC5")}


class Corners:
    """A photo with four corners to pull. What lies between them is kept, the rest is dark."""
    EDGE = 17

    def __init__(self, data, room, corners):
        self.data, self.at = data, [tuple(c) for c in corners]
        w, h = papers.size_of(data)
        scale = min((room[0] - 2 * self.EDGE) / w, (room[1] - 2 * self.EDGE) / h)
        self.wide, self.high, self.held = w * scale, h * scale, None
        self.dark = cv.Canvas([], width=self.wide, height=self.high)
        self.knobs = [ft.Container(width=30, height=30, border_radius=15, border=ft.Border.all(3, GOLD), bgcolor=ft.Colors.with_opacity(0.35, ft.Colors.BLACK)) for _ in range(4)]
        self.stack = ft.Stack([ft.Container(ft.Image(src=data, width=self.wide, height=self.high, fit=ft.BoxFit.FILL, gapless_playback=True), left=self.EDGE, top=self.EDGE),
                               ft.Container(self.dark, left=self.EDGE, top=self.EDGE), *self.knobs], width=self.wide + 2 * self.EDGE, height=self.high + 2 * self.EDGE)
        self.control = ft.GestureDetector(self.stack, on_pan_down=self._down, on_pan_start=self._down, on_pan_update=self._move, drag_interval=25)
        self.paint()

    def paint(self):
        spots, (w, h) = [(x * self.wide, y * self.high) for x, y in self.at], (self.wide, self.high)
        rim = [(0, 0), (w, 0), (w, h), (0, h)]
        shade, line = ft.Paint(color=ft.Colors.with_opacity(0.6, ft.Colors.BLACK), style=ft.PaintingStyle.FILL, anti_alias=False), ft.Paint(color=GOLD, stroke_width=2, style=ft.PaintingStyle.STROKE)

        def path(points, paint):
            return cv.Path([cv.Path.MoveTo(*points[0]), *(cv.Path.LineTo(*p) for p in points[1:]), cv.Path.Close()], paint=paint)
        self.dark.shapes = [path([rim[i], rim[(i + 1) % 4], spots[(i + 1) % 4], spots[i]], shade) for i in range(4)] + [path(spots, line)]
        for knob, (x, y) in zip(self.knobs, spots):
            knob.left, knob.top = x + self.EDGE - 15, y + self.EDGE - 15

    def _down(self, e):
        """The nearest corner goes along with the finger, wherever it touches the photo."""
        x, y = e.local_position.x - self.EDGE, e.local_position.y - self.EDGE
        n = min(range(4), key=lambda i: (self.at[i][0] * self.wide - x) ** 2 + (self.at[i][1] * self.high - y) ** 2)
        self.held = (n, self.at[n][0] * self.wide - x, self.at[n][1] * self.high - y)

    def _move(self, e):
        if self.held is None:
            self._down(e)
        n, dx, dy = self.held
        was = self.at[n]
        self.at[n] = (min(1.0, max(0.0, (e.local_position.x - self.EDGE + dx) / self.wide)), min(1.0, max(0.0, (e.local_position.y - self.EDGE + dy) / self.high)))
        if not papers.may_cut(self._true()):
            self.at[n] = was  # no corner over another one
            return
        self.paint()
        self.stack.update()

    def _true(self):
        """The corners in the real shape of the photo."""
        most = max(self.wide, self.high)
        return [(x * self.wide / most, y * self.high / most) for x, y in self.at]


class Documents:
    def __init__(self, kit):
        self.kit = kit
        self.papers, self.trouble = [], False
        self.open, self.side = "", 0       # the document on the page "Document", and which side of it
        self.tiny, self.to_cut = {}, None  # to_cut: (the document, which side, from the camera?): its photo still has the table around it

    async def load(self):
        try:
            self.papers, self.trouble = await asyncio.to_thread(papers.load), False
            await asyncio.to_thread(papers.tidy, self.papers)
        except Exception as ex:
            self.trouble = True
            self.kit.problem("Documents", ex)

    async def save(self):
        await asyncio.to_thread(papers.save, self.papers)
        self.kit.alarms_changed()

    def of(self, pid):
        return next((p for p in self.papers if p["id"] == pid), None)

    def small(self, name):
        if name not in self.tiny:
            while len(self.tiny) >= 60:
                self.tiny.pop(next(iter(self.tiny)))
            self.tiny[name] = papers.read(name, True)
        return self.tiny[name]

    async def coming(self, now):
        """The reminders before one of them runs out, for the phone's alarms."""
        return papers.coming(await asyncio.to_thread(papers.load), now, self.kit.land())

    # ==================================================================
    # ALL OF THEM
    # ==================================================================
    async def refresh(self):
        kit = self.kit
        await self.load()
        rows = [kit.both("Documents")]
        if self.trouble:
            rows.append(kit.panel([ft.Text("Your documents could not be read just now. Nothing is lost: close the app fully and open it again.", size=14, color=COLOURS["over"])]))
        elif not self.papers:
            rows.append(kit.panel([
                ft.Row([ft.Icon(I.WALLET_ROUNDED, size=48, color=GOLD)], alignment=ft.MainAxisAlignment.CENTER),
                ft.Text("With you, even when your wallet is at home", size=18, color="white", weight=HEAVY, text_align=ft.TextAlign.CENTER),
                ft.Text("Take a photo of both sides, or choose a PDF. When a bank or an office asks, you have it at once, and the app tells you before one runs out.", size=13, color=SOFT, text_align=ft.TextAlign.CENTER)], spacing=10))
            rows.append(kit.panel([ft.Text("What do you want to keep?", size=15, color="white", weight=BOLD), *self._kinds()], spacing=9))
        else:
            async def add(e):
                self.add_window()
            rows.append(kit.wide_button("Add a document", I.ADD_A_PHOTO_ROUNDED, "#1E88E5", add))
            # What has run out, or soon will, stands first.
            order = {"over": 0, "soon": 1}
            rows += [self._row(p) for p in sorted(self.papers, key=lambda p: order.get((papers.left(p) or ("", ""))[1], 2))]
        rows.append(await self._where_they_are())
        kit.bodies["Documents"].controls = rows

    def _kinds(self, on_white=False):
        """A tile for each kind of document, two in a line (one with very large letters)."""
        kit, land, tiles = self.kit, self.kit.land(), []

        def tile(kind):
            icon, colour = LOOKS[kind]

            async def go(e):
                if on_white:
                    kit.page.pop_dialog()
                await self.take(kind)
            return ft.Container(ft.Row([ft.Icon(icon, size=20, color=PURPLE if on_white else colour), ft.Text(papers.name_of(kind, land), size=13, color=PURPLE if on_white else "white", weight=BOLD, max_lines=2, expand=True)], spacing=9, vertical_alignment=MIDDLE),
                                on_click=go, ink=True, border_radius=14, height=max(52, 16 + 32 * kit.letters()), expand=True, padding=ft.Padding(left=11, right=8, top=4, bottom=4), bgcolor="#F3EEF8" if on_white else ft.Colors.with_opacity(0.13, colour))
        tiles = [tile(k) for k in papers.KINDS]
        if kit.letters() > 1.2 and (kit.page.width or 400) < 400:
            return [ft.Row([t]) for t in tiles]
        return [ft.Row(tiles[i:i + 2], spacing=8) for i in range(0, len(tiles), 2)]

    def add_window(self):
        kit = self.kit
        kit.show_dialog(ft.AlertDialog(scrollable=True, modal=True, bgcolor="#FFFFFF", title=ft.Text("Which document?", color=PURPLE, weight=BOLD), content=ft.Container(ft.Column(self._kinds(True), spacing=8, tight=True), width=320),
                                       actions=[ft.TextButton("Cancel", on_click=lambda e: kit.page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE))], actions_alignment=ft.MainAxisAlignment.END))

    def _row(self, p):
        kit, land, (icon, colour) = self.kit, self.kit.land(), LOOKS[p["kind"]]
        data, good = self.small(p["pages"][0]) if p["pages"] else None, papers.left(p)
        under = ", ".join(x for x in (p["whose"], p["number"] if p["kind"] == "car" else papers.masked(p["number"])) if x)

        async def go(e):
            await self.show(p["id"])
        return kit.card(ft.Row([
            ft.Container(ft.Image(src=data, width=92, height=60, fit=ft.BoxFit.COVER, gapless_playback=True) if data else ft.Icon(icon, size=26, color=colour), width=92, height=60, border_radius=10, alignment=CENTRE, clip_behavior=ft.ClipBehavior.ANTI_ALIAS, bgcolor=ft.Colors.with_opacity(0.14, colour)),
            ft.Column([ft.Text(papers.title_of(p, land), size=15, color="white", weight=HEAVY, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS), *([ft.Text(under, size=12, color=SOFT, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)] if under else []),
                       *([ft.Text(good[0], size=12, color=COLOURS[good[1]], weight=BOLD)] if good else [])], spacing=1, tight=True, expand=True),
            ft.Icon(I.CHEVRON_RIGHT_ROUNDED, size=22, color=SOFT)], spacing=12, vertical_alignment=MIDDLE), padding=10, border_radius=18, on_click=go, ink=True)

    async def _where_they_are(self):
        """Only on this phone: what that means, the lock, and the backup file."""
        kit, lines = self.kit, [ft.Row([ft.Icon(I.PHONELINK_LOCK_ROUNDED, size=22, color=COLOURS["good"]), ft.Text("They stay on this phone. Nobody else gets them, and we can't see them either.", size=13, color=SOFT, expand=True)], spacing=10, vertical_alignment=MIDDLE)]

        def line(icon, colour, title, sub, handler):
            return ft.Container(ft.Row([ft.Icon(icon, size=22, color=colour), ft.Column([ft.Text(title, size=14, color="white", weight=BOLD), ft.Text(sub, size=12, color=SOFT)], spacing=0, tight=True, expand=True), ft.Icon(I.CHEVRON_RIGHT_ROUNDED, size=20, color=SOFT)], spacing=10, vertical_alignment=MIDDLE),
                                on_click=handler, ink=True, border_radius=12, padding=ft.Padding(left=0, right=0, top=5, bottom=5))
        if not kit.has_pin():
            lines.append(line(I.LOCK_OPEN_ROUNDED, COLOURS["soon"], "Set a PIN", "So that whoever borrows your phone can't open them", lambda e: kit.set_pin()))
        if self.papers:
            try:
                last = json.loads(await kit.prefs.get("papers_backup") or "{}")
                when = datetime.date.fromisoformat(last["on"])
            except Exception:
                last, when = {}, None
            missing = len({p["id"] for p in self.papers} - set(last.get("ids") or ()))
            words = "Not yet. Without one they are gone when the phone is lost" if when is None else f"{missing} of them {'is' if missing == 1 else 'are'} not in your last one" if missing else f"Last on {papers.written_day(when)}, locked with your word"
            lines.append(line(I.BACKUP_ROUNDED, COLOURS["soon"] if when is None or missing else COLOURS["good"], "In your backup file", words, kit.open_backup))
        return kit.panel(lines, spacing=8)

    # ==================================================================
    # TAKING ONE IN
    # ==================================================================
    async def take(self, kind, paper=None, instead=None):
        """Another side, from the camera or the phone. paper: what it belongs to (None: a new document). instead: the number of
        the side that it replaces."""
        kit, what, picked = self.kit, papers.in_words(papers.name_of(kind, self.kit.land())), {"it": False}

        async def then(got):
            await self.got(got, kind, paper["id"] if paper else "", instead, not picked["it"])

        async def pick():
            picked["it"] = True
            data = await kit.pick_document()
            if data and papers.is_pdf(data):
                kit.snack("Reading the PDF…", seconds=4)
            return data
        title = papers.name_of(kind, kit.land()) if paper is None else f"The back of your {what}" if instead is None and len(paper["pages"]) == 1 and papers.KINDS[kind][3] else "Another page" if instead is None else "This side again"
        await kit.photo(then, {"paper": paper["id"] if paper else "", "kind": kind, "instead": instead}, (title, "Lay it flat on a plain table, in good light", "A photo, a screenshot or a PDF on your phone"), self.take_in, pick)

    def take_in(self, data):
        """(Runs beside the app.)"""
        return papers.take_in(data, self.kit.phone_reads)

    async def got(self, got, kind, pid, instead, by_camera):
        """A picture or a PDF has come: it is kept at once, everything else can wait."""
        kit = self.kit
        await self.load()
        if self.trouble:
            kit.snack("Your documents could not be read just now. Please open the app again.", color="#C62828", seconds=6)
            return
        one = self.of(pid)
        if one is None:
            one = papers.clean({"id": papers.new_id(), "kind": kind, "added": datetime.date.today().isoformat(), **got})
            self.papers.insert(0, one)
            self.side = 0
        elif instead is not None and instead < len(one["pages"]):
            one["pages"][instead:instead + 1] = got["pages"]
            self.side = instead
        else:
            self.side = len(one["pages"])
            one["pages"] += got["pages"]
        self.open = one["id"]
        await self.save()
        self.to_cut = None if got["file"] else (one["id"], self.side, by_camera)
        await kit.open_page("Document")
        await self.go_on()
        if got["of"] > len(got["pages"]):
            kit.snack(f"The first {len(got['pages'])} of {got['of']} pages are shown. The whole PDF is kept.", seconds=6)

    async def go_on(self):
        """The window for cutting, once the page can be seen (the app may ask for the PIN first)."""
        if self.to_cut is not None and not self.kit.locked():
            (pid, side, by_camera), self.to_cut = self.to_cut, None
            one = self.of(pid)
            if one is not None and self.open == pid and side < len(one["pages"]):
                await self.cut_window(one, side, by_camera)

    async def after_start(self, got, left):
        """The phone had closed the app while the camera was open."""
        await self.got(got, left.get("kind") if left.get("kind") in papers.KINDS else "other", str(left.get("paper") or ""), left.get("instead") if isinstance(left.get("instead"), int) else None, True)

    async def cut_window(self, paper, side, by_camera=True, asked=False):
        """Cutting the card out of its photo. Nothing is asked when the picture has no table around it."""
        kit, page, name = self.kit, self.kit.page, paper["pages"][side]
        data = await asyncio.to_thread(papers.read, name)
        if data is None:
            return
        seen = await asyncio.to_thread(papers.find_corners, data)
        if seen is None and not by_camera and not asked:
            return
        room = ((page.width or 400) - 24, max(240, (page.height or 800) - 150 - 110 * kit.letters()))
        state = {"cut": None, "busy": False}
        spot, words = ft.Container(alignment=CENTRE), ft.Text("", size=13, color=SOFT, text_align=ft.TextAlign.CENTER)

        def put(picture, corners):
            state["cut"] = Corners(picture, room, corners)
            spot.content = state["cut"].control
        put(data, seen or ([(0.06, 0.06), (0.94, 0.06), (0.94, 0.94), (0.06, 0.94)] if by_camera and not asked else [(0, 0), (1, 0), (1, 1), (0, 1)]))
        words.value = "Is the line around it right? If not, pull the corners." if seen else "Pull the corners to the edges of the document."

        async def turn(e):
            if state["busy"]:
                return
            state["busy"] = True
            now = state["cut"]
            put(await asyncio.to_thread(papers.turned, now.data), [(1 - y, x) for x, y in (now.at[3], now.at[0], now.at[1], now.at[2])])
            state["busy"] = False
            kit.redraw()

        async def keep(picture, says):
            """The new picture of this side. The one before it stays for a while, in case of Undo."""
            new = await asyncio.to_thread(papers.keep, picture)
            one = self.of(paper["id"])
            page.pop_dialog()
            if one is None or side >= len(one["pages"]) or one["pages"][side] != name:
                return
            one["pages"][side] = new
            await self.save()
            await kit.refresh_open_page()

            async def undo():
                now = self.of(paper["id"])
                if now is not None and side < len(now["pages"]) and now["pages"][side] == new:
                    now["pages"][side] = name
                    await self.save()
                    await kit.refresh_open_page()
            kit.undo_snack(says, undo)

        async def cut(e):
            if state["busy"]:
                return
            state["busy"] = True
            words.value = "One moment…"
            kit.redraw()
            try:
                await keep(await asyncio.to_thread(papers.cut, state["cut"].data, state["cut"].at), "Cut out and straight.")
            except Exception as ex:
                kit.problem("Cutting a document", ex)
                state["busy"], words.value = False, "That did not work. Please pull the corners a little."
                kit.redraw()

        async def as_it_is(e):
            if state["cut"].data is not data:  # it was only turned
                await keep(state["cut"].data, "Turned.")
            else:
                page.pop_dialog()

        def button(words, icon, handler, colour=None):
            return ft.Container(ft.Row([ft.Icon(icon, size=18, color=INK if colour else "white"), ft.Text(words, size=14, color=INK if colour else "white", weight=BOLD)], spacing=6, tight=True), on_click=handler, ink=True, border_radius=22, bgcolor=colour or ft.Colors.with_opacity(0.14, "white"), padding=ft.Padding(left=14, right=16, top=11, bottom=11))
        kit.show_dialog(ft.AlertDialog(modal=True, bgcolor="#0B0414", inset_padding=ft.Padding(left=6, right=6, top=18, bottom=18), content_padding=ft.Padding(left=6, right=6, top=12, bottom=12), shape=ft.RoundedRectangleBorder(radius=18),
                                       content=ft.Container(ft.Column([words, spot, ft.Row([button("Turn", I.ROTATE_RIGHT_ROUNDED, turn), button("As it is", I.IMAGE_ROUNDED, as_it_is), button("Cut out", I.CROP_ROUNDED, cut, GOLD)], spacing=8, run_spacing=8, wrap=True, alignment=ft.MainAxisAlignment.CENTER)],
                                                                      spacing=10, tight=True, horizontal_alignment=MIDDLE), width=room[0])))
        kit.redraw()

    # ==================================================================
    # ONE OF THEM
    # ==================================================================
    async def show(self, pid, side=0):
        self.open, self.side = pid, side
        await self.kit.open_page("Document")

    def paint_top(self, title, actions):
        one = self.of(self.open)
        if one is not None:
            title.value = papers.title_of(one, self.kit.land())
            actions.controls = [self.kit.round_button(I.EDIT_ROUNDED, lambda e: self.details_window(one), "Change the details"), self.kit.round_button(I.MORE_VERT_ROUNDED, lambda e: self.more_window(one), "More", GOLD)]

    async def refresh_one(self):
        kit, body, land = self.kit, self.kit.bodies["Document"], self.kit.land()
        await self.load()
        one = self.of(self.open)
        if one is None:
            body.controls = [kit.panel([ft.Text("This document is not on this phone any more.", size=14, color=SOFT)])]
            return
        self.side = max(0, min(self.side, len(one["pages"]) - 1))
        data = await asyncio.to_thread(papers.read, one["pages"][self.side]) if one["pages"] else None
        wide = (kit.page.width or 400) - 2 * kit.side() - 20
        if data:
            w, h = papers.size_of(data)
            picture = ft.Image(src=data, width=wide, height=min(wide * h / w, wide * 1.25), fit=ft.BoxFit.CONTAIN, border_radius=12, gapless_playback=True)
        else:
            picture = ft.Container(ft.Text("This picture is not on this phone. Documents come along in a backup file when you lock them with your word.", size=13, color=SOFT, text_align=ft.TextAlign.CENTER), padding=30)

        def chip(words, on, handler, icon=None):
            return ft.Container(ft.Row([*([ft.Icon(icon, size=16, color=INK if on else "white")] if icon else []), ft.Text(words, size=13, color=INK if on else "white", weight=BOLD)], spacing=5, tight=True), on_click=handler, ink=True, border_radius=18,
                                bgcolor=GOLD if on else ft.Colors.with_opacity(0.12, "white"), padding=ft.Padding(left=13, right=14, top=8, bottom=8))

        def go_to(n):
            async def go(e):
                self.side = n
                await kit.refresh_open_page()
            return go

        async def another(e):
            await self.take(one["kind"], one)
        chips, back = [chip(papers.side_name(one, n) if len(one["pages"]) < 5 else str(n + 1), n == self.side, go_to(n)) for n in range(len(one["pages"]))] if len(one["pages"]) > 1 else [], papers.KINDS[one["kind"]][3]
        if not one["file"] and len(one["pages"]) < (2 if back else papers.PAGES):  # (a third page of a card: in the menu)
            chips.append(chip("Add the back" if back and one["pages"] else "Front" if back else "Another page", False, another, I.ADD_A_PHOTO_ROUNDED))
        body.controls = [kit.card(ft.Column([ft.Container(picture, on_click=lambda e: self.look(one), ink=True, border_radius=12, alignment=CENTRE, tooltip="Make it large"), *([ft.Row(chips, spacing=7, run_spacing=7, wrap=True, alignment=ft.MainAxisAlignment.CENTER)] if chips else [])], spacing=10, tight=True, horizontal_alignment=STRETCH),
                                  padding=10, border_radius=20), self._details(one, land)]

        async def send(e):
            self.send_window(one)
        if data:
            body.controls.append(kit.gold_button("Send a copy", I.IOS_SHARE_ROUNDED, send))

    def _details(self, one, land):
        kit, rows, good = self.kit, [], papers.left(one)

        def line(name, value, trailing=None, colour="white"):
            return ft.Row([ft.Column([ft.Text(name, size=12, color=SOFT), ft.Text(value, size=16, color=colour, weight=BOLD, selectable=True)], spacing=0, tight=True, expand=True), *([trailing] if trailing else [])], vertical_alignment=MIDDLE)

        async def copy(e):
            await kit.copy(papers.written(one["number"]).replace(" ", "") if one["kind"] == "id" else one["number"])
            kit.snack("The number is copied.", color="#2E8B57", seconds=2)
        if one["number"]:
            rows.append(line(papers.number_word(one["kind"], land), papers.written(one["number"]), ft.IconButton(I.CONTENT_COPY_ROUNDED, icon_color=GOLD, icon_size=21, tooltip="Copy the number", on_click=copy)))
        if good:
            rows.append(line("Valid until", papers.written_day(papers.day(one["until"])), ft.Text(good[0], size=13, color=COLOURS[good[1]], weight=BOLD)))
        if one["whose"]:
            rows.append(line("Belongs to", one["whose"]))
        if one["note"]:
            rows.append(line("Note", one["note"]))
        if one["kind"] == "other" and not one["name"]:
            rows.append(ft.Text("Give it a name, like “Tenancy agreement”, so that you find it again.", size=13, color=SOFT))
            rows.append(kit.wide_button("Give it a name", I.EDIT_ROUNDED, "#8E24AA", lambda e: self.details_window(one)))
            return kit.panel(rows, spacing=10)
        ask = [w for w, there in (("its number", one["number"]), ("the day it runs out", one["until"] or not papers.runs_out(one["kind"], land))) if not there]
        if ask:
            rows.append(ft.Text(f"Add {' and '.join(ask)}" + (": then the app tells you in time." if "the day it runs out" in ask else ", to copy it with one tap."), size=13, color=SOFT))
            rows.append(kit.wide_button("Add the details", I.EDIT_ROUNDED, "#8E24AA", lambda e: self.details_window(one)))
        return kit.panel(rows, spacing=10)

    def look(self, one):
        """A side as large as the phone. Two fingers make it larger."""
        kit, page, state = self.kit, self.kit.page, {"n": self.side}
        wide, high = (page.width or 400) - 16, (page.height or 800) - 190
        spot, name = ft.Container(width=wide, height=high - 20, alignment=CENTRE, clip_behavior=ft.ClipBehavior.HARD_EDGE), ft.Text("", size=13, color=SOFT)

        def put(n):
            state["n"] = n % len(one["pages"])
            data = papers.read(one["pages"][state["n"]])
            spot.content = ft.InteractiveViewer(ft.Image(src=data, fit=ft.BoxFit.CONTAIN, width=wide, height=high, gapless_playback=True), min_scale=1, max_scale=7) if data else ft.Text("Not on this phone", color="white")
            name.value = papers.side_name(one, state["n"]) if len(one["pages"]) > 1 else ""
        if not one["pages"]:
            return
        put(state["n"])

        def turn(by):
            def go(e):
                put(state["n"] + by)
                kit.redraw()
            return go

        def icon(i, tip, handler):
            return ft.IconButton(i, icon_color="white", icon_size=26, tooltip=tip, on_click=handler)
        more = len(one["pages"]) > 1
        bar = ft.Row([icon(I.ARROW_BACK_ROUNDED, "Close", lambda e: page.pop_dialog()), ft.Column([ft.Text(papers.title_of(one, kit.land()), size=16, color="white", weight=HEAVY, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS), *([name] if more else [])], spacing=0, tight=True, expand=True),
                      *([icon(I.CHEVRON_LEFT_ROUNDED, "Back", turn(-1)), icon(I.CHEVRON_RIGHT_ROUNDED, "Next", turn(1))] if more else [])], spacing=0, vertical_alignment=MIDDLE)
        kit.show_dialog(ft.AlertDialog(modal=False, bgcolor="#0B0414", inset_padding=ft.Padding(left=8, right=8, top=24, bottom=24), content_padding=0, title_padding=0, actions_padding=0, shape=ft.RoundedRectangleBorder(radius=18), content=ft.Container(ft.Column([bar, spot], spacing=0, tight=True), width=wide)))

    def more_window(self, one):
        kit, side = self.kit, self.side
        name = papers.side_name(one, side) if len(one["pages"]) > 1 else "picture"

        async def cut(e):
            await self.cut_window(one, side, asked=True)

        async def again(e):
            await self.take(one["kind"], one, side)

        async def away(e):
            here = self.of(one["id"])
            if here is None or side >= len(here["pages"]):
                return
            gone = here["pages"].pop(side)
            await self.save()
            await kit.refresh_open_page()

            async def undo():
                now = self.of(one["id"])
                if now is not None:
                    now["pages"].insert(min(side, len(now["pages"])), gone)
                    await self.save()
                    await kit.refresh_open_page()
            kit.undo_snack(f"{name} is taken out.", undo)
        rows = [kit.make_option_row(I.EDIT_ROUNDED, "Change the details", "#8E24AA", lambda e: self.details_window(one))]
        if one["pages"] and not one["file"]:
            rows += [kit.make_option_row(I.CROP_ROTATE_ROUNDED, f"Cut or turn: {name.lower()}", "#1E88E5", cut), kit.make_option_row(I.CAMERASWITCH_ROUNDED, f"Take it again: {name.lower()}", "#1E88E5", again)]
            if papers.KINDS[one["kind"]][3] and 1 < len(one["pages"]) < papers.PAGES:
                async def another(e):
                    await self.take(one["kind"], one)
                rows.append(kit.make_option_row(I.ADD_A_PHOTO_ROUNDED, "Another page", "#1E88E5", another))
            if len(one["pages"]) > 1:
                rows.append(kit.make_option_row(I.REMOVE_CIRCLE_ROUNDED, f"Take out: {name.lower()}", "#EF6C00", away))
        rows.append(kit.make_option_row(I.DELETE_ROUNDED, "Delete this document", "#C62828", lambda e: self.delete_window(one)))
        kit.show_menu_dialog(papers.title_of(one, kit.land()), rows)

    def delete_window(self, one):
        kit = self.kit

        async def yes(e):
            gone = self.of(one["id"]) or one
            self.papers = [p for p in self.papers if p["id"] != one["id"]]
            await self.save()
            await asyncio.to_thread(papers.forget, gone, self.papers)
            kit.page.pop_dialog()
            await kit.go_back()
            kit.snack("The document is deleted.", seconds=3)
        kit.show_dialog(ft.AlertDialog(scrollable=True, modal=True, bgcolor="#FFFFFF", title=ft.Text("Delete this document?", color=PURPLE, weight=BOLD), content=ft.Text("Its pictures and its number leave this phone at once. This can't be undone.", color=DARK, size=13),
                                       actions=[ft.TextButton("Cancel", on_click=lambda e: kit.page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE)), ft.ElevatedButton("Delete", on_click=yes, style=ft.ButtonStyle(bgcolor="#C62828", color="white"))], actions_alignment=ft.MainAxisAlignment.END))

    def details_window(self, one):
        """Its number, until when it is valid, and whose it is."""
        kit, land, until = self.kit, self.kit.land(), {"day": papers.day(one["until"])}
        number = kit.dlg_field(value=papers.written(one["number"]), max_length=40, capitalization=ft.TextCapitalization.CHARACTERS, keyboard_type=ft.KeyboardType.NUMBER if (one["kind"], land) == ("id", "NG") else ft.KeyboardType.TEXT)
        name = kit.dlg_field(value=one["name"], hint_text=papers.name_of(one["kind"], land), max_length=40, capitalization=ft.TextCapitalization.SENTENCES)
        whose, note = kit.dlg_field(value=one["whose"], hint_text="You", max_length=30, capitalization=ft.TextCapitalization.WORDS), kit.dlg_field(value=one["note"], max_length=200, capitalization=ft.TextCapitalization.SENTENCES)
        odd, chosen, no_day = ft.Text("", size=12, color="#EF6C00", visible=False), ft.Text("", size=14, color=INK, weight=BOLD), ft.TextButton("No date", visible=False, style=ft.ButtonStyle(color=QUIET))

        def check(e=None):
            odd.value = papers.doubt(one["kind"], number.value, land)
            odd.visible = bool(odd.value)
            if e is not None:
                kit.redraw()
        number.on_blur = check

        def paint():
            chosen.value, no_day.visible = papers.written_day(until["day"]) if until["day"] else "Choose the day", until["day"] is not None
        paint()

        def picked(e):
            if e.control.value:
                until["day"] = kit.picked_to_date(e.control.value)
                paint()
                kit.redraw()

        def calendar(e):
            d = until["day"] or datetime.date.today()
            kit.show_dialog(ft.DatePicker(first_date=datetime.datetime(2000, 1, 1), last_date=datetime.datetime(datetime.date.today().year + 40, 12, 31), current_date=datetime.datetime.now(), value=datetime.datetime(d.year, d.month, d.day), on_change=picked, help_text="Valid until"))

        def none(e):
            until["day"] = None
            paint()
            kit.redraw()
        no_day.on_click = none

        async def save(e):
            now = self.of(one["id"])
            if now is not None:
                first = until["day"] is not None and now["until"] != until["day"].isoformat()
                now.update(papers.clean({**now, "number": number.value, "name": name.value, "whose": whose.value, "note": note.value, "until": until["day"].isoformat() if until["day"] else ""}))
                await self.save()
                if first and papers.coming([now], datetime.datetime.now(), land):
                    kit.ask_permission()
            kit.page.pop_dialog()
            await kit.refresh_open_page()
        box = lambda caption, field: kit.field_with_caption(caption, field, on_white=True)
        dated = papers.runs_out(one["kind"], land) or until["day"]
        fields = [*([box("What is it?", name)] if one["kind"] == "other" else []), box(papers.number_word(one["kind"], land), number), odd]
        if dated:
            fields.append(box("Valid until", ft.Row([ft.ElevatedButton(content=ft.Row([ft.Icon(I.EVENT_ROUNDED, size=18, color=INK), chosen], spacing=8, tight=True), on_click=calendar, style=ft.ButtonStyle(bgcolor="#FFD700")), no_day], wrap=True, spacing=6)))
        fields += [box("Whose is it?", whose), *([box("Your own name for it", name)] if one["kind"] != "other" else []), box("Note", note)]
        check()
        kit.show_dialog(ft.AlertDialog(scrollable=True, modal=True, bgcolor="#FFFFFF", title=ft.Text(papers.title_of(one, land), color=PURPLE, weight=BOLD), content=ft.Container(ft.Column(fields, spacing=11, tight=True), width=300),
                                       actions=[ft.TextButton("Cancel", on_click=lambda e: kit.page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE)), ft.ElevatedButton("Save", on_click=save, style=ft.ButtonStyle(bgcolor="#2E8B57", color="white"))], actions_alignment=ft.MainAxisAlignment.END))

    # ==================================================================
    # A COPY FOR SOMEBODY
    # ==================================================================
    def send_window(self, one):
        kit, page, busy = self.kit, self.kit.page, {"it": False}
        who = kit.dlg_field(hint_text="e.g. GTBank", max_length=40, capitalization=ft.TextCapitalization.WORDS)
        says, wait = ft.Text("", size=12, color=QUIET), ft.Text("", size=13, color=PURPLE, weight=BOLD, visible=False)
        chosen, chips = set(range(len(one["pages"]))), ft.Row([], wrap=True, spacing=6, run_spacing=6)

        def paint():
            """Which sides go along: a tap takes one out, or puts it back."""
            def tapped(n):
                def go(e):
                    chosen.symmetric_difference_update({n})
                    paint()
                    kit.redraw()
                return go
            chips.controls = [ft.Container(ft.Row([ft.Icon(I.CHECK_ROUNDED if n in chosen else I.CLOSE_ROUNDED, size=15, color="white" if n in chosen else PURPLE), ft.Text(papers.side_name(one, n) if len(one["pages"]) < 5 else str(n + 1), size=13, color="white" if n in chosen else PURPLE, weight=BOLD)], spacing=4, tight=True),
                                           on_click=tapped(n), ink=True, border_radius=16, bgcolor="#2E8B57" if n in chosen else "#F3EEF8", padding=ft.Padding(left=9, right=12, top=7, bottom=7)) for n in range(len(one["pages"]))]
        paint()

        def typed(e=None):
            words = papers.across(who.value or "")
            says.value = f"“{words}” will stand across the copy, so it is no use to anybody else." if words else "Left empty, the copy is as clean as the original. Somebody else could use it too."
            if e is not None:
                says.update()
        typed()
        who.on_change = typed

        def make(as_pdf):
            async def go(e):
                sides = [n for i, n in enumerate(one["pages"]) if i in chosen]
                if busy["it"]:
                    return
                if not sides:
                    wait.value, wait.visible = "Choose at least one side.", True
                    kit.redraw()
                    return
                busy["it"], words = True, papers.across(who.value or "")
                wait.value, wait.visible = "One moment…", True
                kit.redraw()
                name = kit.safe_filename(papers.title_of(one, kit.land()) + (f" {one['whose']}" if one["whose"] else ""))
                try:
                    whole = papers.read(one["file"]) if as_pdf and not words and one["file"] and len(sides) == len(one["pages"]) else None
                    if as_pdf:
                        made = [(whole or await asyncio.to_thread(papers.copy_as_pdf, kit.make_pdf, one, sides, words), f"{name}.pdf", "application/pdf")]
                    else:
                        made = [(d, f"{name}{'_' + str(i + 1) if i else ''}.jpg", "image/jpeg") for i, d in enumerate(await asyncio.to_thread(papers.copy_as_pictures, kit.make_pdf, sides, words))]
                except Exception as ex:
                    kit.problem("Copy of a document", ex)
                    busy["it"], wait.value = False, "The copy could not be made. Please try again."
                    kit.redraw()
                    return
                page.pop_dialog()
                if not await kit.share_files(made):
                    kit.snack("Your phone could not open its share list.", color="#C62828", seconds=4)
            return go
        kit.show_dialog(ft.AlertDialog(scrollable=True, modal=True, bgcolor="#FFFFFF", title=ft.Text("Send a copy", color=PURPLE, weight=BOLD), content=ft.Container(ft.Column([
            kit.field_with_caption("Who is it for?", who, on_white=True), says, *([chips] if len(one["pages"]) > 1 else []),
            kit.choice_row(I.PICTURE_AS_PDF_ROUNDED, "#C62828", "As a PDF", "To print it, or to email it", make(True)), kit.choice_row(I.IMAGE_ROUNDED, "#8E24AA", "As a picture", "For WhatsApp", make(False)), wait], spacing=10, tight=True), width=300),
            actions=[ft.TextButton("Close", on_click=lambda e: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE))], actions_alignment=ft.MainAxisAlignment.END))
