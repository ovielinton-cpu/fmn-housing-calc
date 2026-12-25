"""Office files on a real Android: handed over by another app, picked from the phone's list, changed, saved and sent.
And a debt that is paid by a bank alert, and the new night."""
import json, os, re, time
import phone as p
from phone import OUT, adb, back, find, front, key, nodes, now_on_phone, say, saved, section, seed, sh, shot, start, swipe_up, tap, tap_dp, texts, wait
from trouble import app_notes, base, screen_notes, scrolling

D = "/sdcard/Download"
DOC = "application/vnd.openxmlformats-officedocument."
MIME = {"xlsx": DOC + "spreadsheetml.sheet", "docx": DOC + "wordprocessingml.document", "pptx": DOC + "presentationml.presentation", "csv": "text/csv", "pdf": "application/pdf"}


def put_files():
    section("test files on the phone")
    sh(f"mkdir -p {D}")
    for f in sorted(os.listdir("files")):
        adb("push", f"files/{f}", f"{D}/{f}")
        sh(f"am broadcast -a android.intent.action.MEDIA_SCANNER_SCAN_FILE -d 'file://{D}/{f}'".replace("%", "%25"))  # Android 10
    say("scan", sh("content call --method scan_volume --uri content://media --arg external_primary")[:200])
    wait(4)
    for f in sorted(os.listdir("files")):
        say("known as", f, media(f))
    say(sh(f"ls -la {D}"))


def media(name):
    out = sh("content query --uri content://media/external/file --projection _id:_display_name")
    m = re.search(r"_id=(\d+), _display_name=" + re.escape(name) + r"\s*$", out, re.M)
    return f"content://media/external/file/{m[1]}" if m else None


def hand_over(pkg, name, action="VIEW"):
    uri, mime = media(name), MIME[name.rsplit(".", 1)[1]]
    what = f"-d {uri} -t {mime}" + ("" if action == "VIEW" else f" --eu android.intent.extra.STREAM {uri}")
    # as the shell: Android never lets root pass a file on
    say(action, name, uri, "->", sh(f"su shell am start -W -a android.intent.action.{action} {what} -n {pkg}/.OpenFileActivity --grant-read-uri-permission").replace("\n", " ")[:300])


def popup(word="OK"):
    """Closes a message that would hide the rest of the test."""
    if find(word, exact=True):
        say("a message was open:"); texts("message"); tap(word, exact=True, after=1.5)


def files_app(name, words, label):
    """The phone's own Files app: what a person does. A tap on a file opens it."""
    say("Files app", sh("am start -W -a android.intent.action.VIEW_DOWNLOADS").replace("\n", " ")[:200]); wait(4)
    if not find(words) and not find("Files in Downloads") and not find("Files on Downloads"):
        tap("Show roots") and wait(1) and tap("Downloads", after=3)
    for _ in range(3):
        if find(words):
            break
        swipe_up(300)
    shot(f"{label}_files_app")
    ok = tap(words, after=0.5)
    return ok


def folder(pkg):
    return sh(f"find /data/data/{pkg} -type d -name office_files | head -1")


def kept(pkg, label):
    """What is in the app's own copies of the files."""
    f = folder(pkg)
    say(label, "| copies:", sh(f"ls -la '{f}'").replace("\n", " | ")[-500:] if f else "none")
    return f


def look_in(remote, label):
    """Reads a file from the phone the way Excel or Word would."""
    local = f"{OUT}/{p.state['name']}_{label}" + remote[remote.rfind("."):]
    adb("pull", remote, local)
    try:
        if local.endswith("xlsx"):
            import openpyxl
            w = openpyxl.load_workbook(local); s = w.worksheets[0]
            say(f"READ {label}:", {c: s[c].value for c in ("A4", "B5", "C5", "D5", "F5", "A28", "B28", "D28", "F28", "F29")}, "rows", s.max_row)
        else:
            import docx
            say(f"READ {label}:", [x.text for x in docx.Document(local).paragraphs][:4])
    except Exception as ex:
        say(f"READ {label} FAILED", ex)


def notes(pkg, label):
    bad = [l[:300] for l in app_notes(pkg) if "NFH-PROBLEM" in l or "Traceback" in l or "NFH-BUSY" in l]
    say(f"{label}: problems or long work written down: {len(bad)}")
    for l in bad[-8:]:
        say("    ", l)
    lines = app_notes(pkg)
    for n, l in enumerate(lines):
        if "NFH-PROBLEM" in l:
            say("THE PROBLEM IN FULL:")
            for x in lines[n:n + 45]:
                say("   |", x[:400])


def open_with(pkg, name):
    section(f"{name}: opened from the phone's Files app, with ours closed")
    sh(f"am force-stop {pkg}")
    opened = files_app(name, "Sales December", name)
    t = time.time()
    for s in (2, 4, 7, 10, 14):
        wait(max(0, t + s - time.time())); shot(f"{name}_with_{s}s")
    say("on the screen:", front())
    texts("sheet")
    if not opened or not find("Sales December.xlsx") or front() != pkg:
        popup(); section(f"{name}: handed over by hand")
        sh(f"am force-stop {pkg}"); hand_over(pkg, "Sales December.xlsx"); wait(12); shot(f"{name}_by_hand"); texts("sheet"); popup()
    kept(pkg, "after opening")
    section(f"{name}: change a cell")
    w, h, k = p.size()
    shot(f"{name}_sheet")
    top = find("Sales December.xlsx")
    say("title at", top and top[2])
    y0 = (top[2][3] / k if top else 60)
    # rows are 36 high; the letters 28; the names of the sheets take 46
    row5 = y0 + 8 + 46 + 28 + 4 * 36 + 18
    tap_dp(180, row5, 2); shot(f"{name}_cell"); texts("cell")
    tap_dp(180, row5, 2); shot(f"{name}_keyboard")
    sh("input text 'Zainab%sMusa'"); wait(1); shot(f"{name}_typed")
    key(66, 2); shot(f"{name}_next")
    tap("Save", exact=True, after=2) or back()
    back(1.5) if "mInputShown=true" in sh("dumpsys input_method | grep mInputShown") else None
    shot(f"{name}_after")
    wait(3)
    f = kept(pkg, "after the change")
    if f:
        for x in sh(f"ls {f}").splitlines():
            if "_first" not in x and x.endswith("xlsx"):
                look_in(f"{f}/{x}", f"{name}_changed")
    section(f"{name}: a new row")
    if tap("New row", after=2.5) or (tap("Close", exact=True) and tap("New row", after=2.5)):
        shot(f"{name}_newrow")
        for word in ("25/12/2026", "Blessing%sUche", "Rice", "3", "80000"):
            sh(f"input text '{word}'"); wait(0.6); key(66, 1.6)
        shot(f"{name}_newrow_filled")
        back(1.5); wait(3)
        for x in sh(f"ls {f}").splitlines():
            if "_first" not in x and x.endswith("xlsx"):
                look_in(f"{f}/{x}", f"{name}_newrow")
    section(f"{name}: typed, and the phone's home button at once")
    tap_dp(180, row5 + 72, 2); tap_dp(180, row5 + 72, 2); sh("input text 'KeptWithoutTick'"); wait(0.8); shot(f"{name}_unfinished"); key(3, 3)
    sh(f"am force-stop {pkg}"); wait(1)
    for x in sh(f"ls {f}").splitlines():
        if "_first" not in x and x.endswith("xlsx"):
            sh(f"cp {f}/{x} /data/local/tmp/kept.xlsx; chmod 666 /data/local/tmp/kept.xlsx"); adb("pull", "/data/local/tmp/kept.xlsx", f"{OUT}/{name}_kept.xlsx")
            import openpyxl
            say("typed without the tick is in the file:", any(c.value == "KeptWithoutTick" for r in openpyxl.load_workbook(f"{OUT}/{name}_kept.xlsx").worksheets[0].iter_rows() for c in r))
    start(pkg, f"{name}_again", (8,))
    notes(pkg, name)


def in_background(pkg, name):
    section(f"{name}: a Word file while the app is in the background")
    key(3, 2)
    pid = sh(f"pidof {pkg}")
    t = time.time()
    hand_over(pkg, "Tenancy Agreement.docx")
    for s in (2, 4, 8):
        wait(max(0, t + s - time.time())); shot(f"{name}_word_{s}s")
    say("same process:", pid, sh(f"pidof {pkg}"), "| on the screen:", front())
    texts("word"); popup()
    say("tasks:", sh(f"dumpsys activity activities | grep -E 'Task\\{{|Hist ' | grep {pkg.split('.')[2]}").replace("\n", " | ")[:500])
    section(f"{name}: sent to the app (Share)")
    key(3, 2)
    hand_over(pkg, "Ajo meeting.pptx", "SEND"); wait(7); shot(f"{name}_slides"); texts("slides"); popup()
    back(2); shot(f"{name}_slides_back"); say("on the screen after Back:", front())
    section(f"{name}: does the phone offer the app?")
    key(3, 1)
    uri = media("contacts.csv")
    say(sh(f"su shell am start -a android.intent.action.VIEW -d {uri} -t text/csv --grant-read-uri-permission")[:200]); wait(5); shot(f"{name}_offer"); texts("offer"); popup(); key(3, 1)
    say(sh(f"cmd package query-activities --brief -a android.intent.action.VIEW -t {MIME['docx']} -d content://x/y")[:400])


def picker(pkg, name):
    section(f"{name}: Open a file, from the phone's own list")
    no_files_app(); sh(f"am force-stop {pkg}"); start(pkg, f"{name}_picker_home", (9,))
    tap("Tools", exact=True); tap("Office and PDF", after=2.5) or (swipe_up(300) or tap("Office and PDF", after=2.5)); shot(f"{name}_list"); texts("list")
    if not tap("Open a file", after=5):
        return
    shot(f"{name}_picker"); texts("picker")
    for _ in range(5):
        if find("Long statement"):
            break
        swipe_up(300)
    else:
        tap("Show roots") and wait(1) and tap("Downloads", after=2)
    shot(f"{name}_picker2")
    t0 = time.time()
    tap("Long statement.xlsx", exact=True, after=3) or tap("Long statement", after=3); shot(f"{name}_long_3s"); wait(4); shot(f"{name}_long"); texts("long"); say("shown after", round(time.time() - t0))
    adb("logcat", "-c"); wait(0.3); t0 = time.time(); scrolling(12); wait(1)
    r = screen_notes(); say(f"SCROLL {name} a sheet of 1,200 rows: {r['frames'] / (time.time() - t0):.0f} pictures a second, making one {r['build']} ms (90% {r['build90']}, worst {r['worst']}), painting {r['raster']} ms, stood still {r['stalls'][:6]}")
    shot(f"{name}_long_scrolled")
    section(f"{name}: Save to my phone")
    tap("Save or send", after=2); shot(f"{name}_menu")
    if tap("Save to my phone", after=5):
        shot(f"{name}_save_dialog"); texts("save")
        (tap("SAVE", exact=True, after=4) or tap("Save", exact=True, after=4)); shot(f"{name}_saved")
        say(sh(f"ls -la {D}"))
    section(f"{name}: Send")
    tap("Save or send", after=2)
    if tap("Send (WhatsApp", after=5):
        shot(f"{name}_send"); texts("send"); say("on the screen:", front()); back(2)
    shot(f"{name}_after_send")
    section(f"{name}: on its side")
    sh("settings put system accelerometer_rotation 0; settings put system user_rotation 1"); wait(4); shot(f"{name}_side")
    sh("settings put system user_rotation 0"); wait(4); shot(f"{name}_upright")
    notes(pkg, name)


def in_front(pkg, name):
    """The phone's file list on top of the app: left with the home button, and its small preview button."""
    section(f"{name}: the phone's file list on top of the app")

    def screens():
        return sh(f"dumpsys activity activities | grep -E 'Hist ' | grep -c '{pkg}/.*MainActivity'")

    def list_page():
        tap("Tools", exact=True, after=2); find("Open a file") or tap("Office and PDF", after=2.5)
        return tap("Open a file", after=5)
    no_files_app(); sh(f"am force-stop {pkg}"); start(pkg, f"{name}_front_home", (9,))
    if list_page():
        key(3, 2)
        say(sh(f"monkey -p {pkg} -c android.intent.category.LAUNCHER 1")[-80:]); wait(5)
        shot(f"{name}_front_by_icon"); texts("back by the icon"); say("on the screen:", front(), "| our screens:", screens(), "| process", sh(f"pidof {pkg}"))
        for _ in range(3):
            if find("Tools", exact=True):
                break
            back(2)
        shot(f"{name}_front_after_icon")
    if list_page():
        if find("Preview the file Sales December.xlsx"):
            tap("Preview the file Sales December.xlsx", after=4); shot(f"{name}_front_preview_1"); texts("preview")
            if find("Just once") or find("Open with"):
                tap("Naira", after=1.5); find("Just once") and tap("Just once", after=3)
            wait(6); shot(f"{name}_front_preview_2"); texts("after the preview"); say("on the screen:", front(), "| our screens:", screens())
        else:
            say("no preview button here"); texts("the list")
    # another app hands a file over while the phone's file list is on top of ours
    if find("Tools", exact=True) and list_page():
        hand_over(pkg, "Tenancy Agreement.docx"); wait(7); shot(f"{name}_front_handed"); texts("handed over"); say("on the screen:", front(), "| our screens:", screens())
    notes(pkg, name)


def no_files_app():
    """The phone's own file list would stay in front of everything that comes after."""
    sh("am force-stop com.android.documentsui; am force-stop com.google.android.documentsui"); wait(0.5)


def debts(pkg, name):
    no_files_app()
    section(f"{name}: a debt that a bank alert pays")
    now = now_on_phone(); day = str(now.date())
    owed = [{"id": "a1", "kind": "owed_to_me", "person": "Tunde", "amount": 20000, "note": "school fees", "due": "", "created": day, "payments": []},
            {"id": "a2", "kind": "owed_to_me", "person": "Musa", "amount": 7500, "note": "", "due": "", "created": day, "payments": []}]
    seed(pkg, base({"debts": json.dumps(owed), "theme_override": "dark", "motion_effects": "on"}))
    start(pkg, f"{name}_debt_before", (10,))
    key(3, 2)
    for a, d in (("20,000", "TRF FRM TUNDE BELLO"), ("7,500", "NIP/OPAY/ABDUL KAREEM")):
        adb("emu", "sms", "send", "UBA", f"Txn:CR Ac:2XX..26X Amt:NGN {a}.00 Des:{d} Date:" + now_on_phone().strftime("%d-%m-%Y %H:%M") + " Bal:NGN 141,200.00"); wait(2)
    wait(6)
    start(pkg, f"{name}_debt_after", (3, 6, 12))
    for d in json.loads(saved(pkg, "debts") or "[]"):
        say("debt", d["person"], d["amount"], d["payments"])
    say("notifications:", sh("dumpsys notification --noredact | grep -E 'android.title|android.text=' | head -12"))
    tap("Tools", exact=True); tap("Debts", after=2.5); shot(f"{name}_debts"); texts("debts")
    notes(pkg, name)


def night_speed(pkg, name):
    """The same small screen for the version before and this one."""
    no_files_app()
    section(f"{name}: how smooth the night is on a small screen")
    sh("wm size 540x1200; wm density 210"); wait(3)
    seed(pkg, base({"theme_override": "dark", "motion_effects": "on"})); start(pkg, f"{name}_small_night", (12,))
    for page in ("Home", "Money", "Tools"):
        if page != "Home":
            tap(page, exact=True, after=2.5)
        for turn in (1, 2):
            adb("logcat", "-c"); wait(0.3); t0 = time.time(); scrolling(14); wait(1)
            r = screen_notes(); say(f"NIGHT {name} {page} {turn}: {r['frames'] / (time.time() - t0):.0f} pictures a second, making one {r['build']} ms (90% {r['build90']}, worst {r['worst']}), painting {r['raster']} ms (90% {r['raster90']}), stood still {r['stalls'][:6]}")
    adb("logcat", "-c"); wait(10); r = screen_notes(); say(f"NIGHT {name}, nothing touched for 10 seconds: {r['frames'] / 10:.0f} pictures a second, painting {r['raster']} ms")
    sh("wm size reset; wm density reset"); wait(3)


def night(pkg, name):
    no_files_app()
    section(f"{name}: the night")
    seed(pkg, base({"theme_override": "dark", "motion_effects": "on"})); start(pkg, f"{name}_night", (9,))
    for i in range(6):
        wait(1.3); shot(f"{name}_night{i}")
    for page in ("Home", "Money"):
        if page != "Home":
            tap(page, exact=True)
        adb("logcat", "-c"); wait(0.3); t0 = time.time(); scrolling(14); wait(1)
        r = screen_notes(); say(f"SCROLL {name} night {page}: {r['frames'] / (time.time() - t0):.0f} pictures a second, making one {r['build']} ms (90% {r['build90']}, worst {r['worst']}), painting {r['raster']} ms (90% {r['raster90']}), stood still {r['stalls'][:6]}")
    seed(pkg, base({"theme_override": "light", "motion_effects": "on"})); start(pkg, f"{name}_day", (9,)); shot(f"{name}_day_home")


# ---------------------------------------------------------------- PDF files
def page_top(n=1):
    """Where a page of the PDF begins on the screen, in dp."""
    k = p.size()[2]
    for _text, _centre, b in nodes():
        if _text.split(" / ")[0].split("\n")[0].strip() == f"Page {n}":  # the line with the number, or line and page as one
            return b[1] / k + 30 if (b[3] - b[1]) / k > 60 else (b[1] + b[3]) / 2 / k + 15
    say("no page on the screen?"); return 125.0


def pdf_reads(pkg, label, want, password=""):
    """What another PDF program finds in the app's copy of the file that was changed last."""
    f = folder(pkg)
    for x in sh(f"ls -t '{f}'").splitlines():
        if x.endswith(".pdf") and "_first" not in x:
            sh(f"cp '{f}/{x}' /data/local/tmp/kept.pdf; chmod 666 /data/local/tmp/kept.pdf")
            local = f"{OUT}/{p.state['name']}_{label}.pdf"; adb("pull", "/data/local/tmp/kept.pdf", local)
            try:
                from pypdf import PdfReader
                r = PdfReader(local)
                if r.is_encrypted:
                    say("still locked:", r.decrypt(password))
                text = re.sub(r"\s+", " ", " ".join(page.extract_text() for page in r.pages[:3]))
                boxes = {k: v for k, v in (r.get_form_text_fields() or {}).items() if v}
                say(f"READ {label}: {x}, {len(r.pages)} pages, {os.path.getsize(local)} bytes |", {w: w in text or w in boxes.values() for w in want})
            except Exception as ex:
                say(f"READ {label} FAILED", type(ex).__name__, ex)
            return


def pdf_times(pkg, label):
    times = [l[l.find("NFH-PDF") + 8:][:80] for l in app_notes(pkg) if "NFH-PDF" in l]
    say(f"TIMES {label}:", " | ".join(times[-40:]))


def ready(name, words, tries=12):
    """Waits until something is on the screen. Returns the seconds."""
    t0 = time.time()
    for _ in range(tries):
        if find(words):
            return round(time.time() - t0, 1)
        wait(0.4)
    say("NOT SEEN:", words)
    return None


def keyboard_open():
    return "mInputShown=true" in sh("dumpsys input_method | grep mInputShown")


def tick():
    """The gold tick, and the keyboard away."""
    tap("Save", exact=True, after=2.5)
    if keyboard_open():
        back(1.5)


def ink(name):
    """How much of the middle of the screen is dark: is there anything on the page?"""
    im = shot(name)
    if im is not None:
        w, h = im.size
        part = im.crop((w // 12, h // 6, w * 11 // 12, h // 2)).convert("L").resize((200, 200))
        dots = list(part.getdata())
        say(f"INK {name}: {sum(z < 110 for z in dots) / 400:.1f}% dark, {sum(z > 200 for z in dots) / 400:.0f}% white")


def typed(words):
    sh("input text '" + words.replace(" ", "%s") + "'"); wait(1.2)


def pdf(pkg, name):
    section(f"{name}: a PDF from the phone's Files app")
    no_files_app(); sh(f"am force-stop {pkg}"); adb("logcat", "-c")
    say("Files app", sh("am start -W -a android.intent.action.VIEW_DOWNLOADS").replace("\n", " ")[:120]); wait(4)
    for _ in range(4):
        if find("Tenancy Agreement.pdf"):
            break
        swipe_up(300)
    t0 = time.time(); ok = tap("Tenancy Agreement.pdf", after=1.5); shot(f"{name}_pdf_1s")
    if find("Naira", exact=False) and front() != pkg:  # the phone asks which app
        texts("which app"); tap("Naira", after=1.5); shot(f"{name}_pdf_which"); tap("Just once", after=1.5) or tap("Always", after=1.5)
    for s in (4, 8, 12):
        wait(max(0, t0 + s - time.time())); shot(f"{name}_pdf_{s}s")
    say("on the screen:", front())
    if not ok or front() != pkg or not find("Tenancy Agreement.pdf"):
        section(f"{name}: the PDF handed over by hand"); sh(f"am force-stop {pkg}"); hand_over(pkg, "Tenancy Agreement.pdf"); wait(12); shot(f"{name}_pdf_by_hand")
    texts("pdf"); popup(); ink(f"{name}_pdf_open"); pdf_times(pkg, "first")
    section(f"{name}: change words of the PDF")
    top = page_top(); say("the page begins at", top)
    tap_dp(140, top + 132, 2.5); shot(f"{name}_pdf_tapped"); texts("tapped")
    tap_dp(140, top + 132, 2.5); shot(f"{name}_pdf_keyboard")
    typed("The rent is N1,350,000 a year, paid in two parts"); shot(f"{name}_pdf_typed"); tick(); wait(1); shot(f"{name}_pdf_changed")
    section(f"{name}: write on the PDF")
    tap("Close", exact=True, after=1)
    if tap("Write", after=1.5):
        shot(f"{name}_pdf_write"); top = page_top(); tap_dp(80, top + 333, 2.5); typed("Witness: Musa Ibrahim"); shot(f"{name}_pdf_writing"); tick()
        shot(f"{name}_pdf_written")
        if tap("More", exact=True, after=2):
            shot(f"{name}_pdf_menu"); tap("Blue", after=2.5); shot(f"{name}_pdf_blue")
        if tap("More", exact=True, after=2) and tap("Move", exact=True, after=1.5):
            for _ in range(3):
                tap("Right", exact=True, after=0.8)
            tap("Down", exact=True, after=1.5); shot(f"{name}_pdf_moved"); tap("Done", exact=True, after=1)
        tap("Close", exact=True, after=1)
    pdf_reads(pkg, f"{name}_changed", ["paid in two parts", "Witness: Musa Ibrahim", "₦1,200,000 a year"])
    section(f"{name}: larger, and sideways")
    w, h, k = p.size()
    if tap("Larger", exact=True, after=3):
        shot(f"{name}_pdf_larger"); sh(f"input swipe {round(w * 0.8)} {h // 2} {round(w * 0.2)} {h // 2} 300"); wait(2); shot(f"{name}_pdf_sideways")
        tap("Larger", exact=True, after=3); shot(f"{name}_pdf_largest"); tap("Larger", exact=True, after=3); shot(f"{name}_pdf_whole")
    section(f"{name}: turn a page, and undo")
    if tap("This page", after=2):
        shot(f"{name}_pdf_page_menu"); tap("Turn it", after=3); shot(f"{name}_pdf_turned"); tap("Undo", exact=True, after=3); shot(f"{name}_pdf_undone")
    pdf_times(pkg, "changes")
    section(f"{name}: save and send the PDF")
    if tap("Save or send", after=2) and tap("Save to my phone", after=5):
        shot(f"{name}_pdf_save"); (tap("SAVE", exact=True, after=4) or tap("Save", exact=True, after=4)); shot(f"{name}_pdf_saved"); say(sh(f"ls -la {D} | grep -i pdf"))
    if tap("Save or send", after=2) and tap("Send (WhatsApp", after=5):
        shot(f"{name}_pdf_send"); back(2)
    notes(pkg, name + " pdf")

    section(f"{name}: a PDF with a password")
    key(3, 1); hand_over(pkg, "Statement locked.pdf"); wait(4); shot(f"{name}_locked"); texts("locked")
    typed("1234"); shot(f"{name}_locked_typed"); t0 = time.time()
    (tap("Open", exact=True, after=0.5) or key(66)); say("open after", ready(name, "Tap words"), "s"); shot(f"{name}_unlocked"); wait(3); shot(f"{name}_unlocked2"); pdf_times(pkg, "locked")
    top = page_top(); tap_dp(140, top + 132, 3); shot(f"{name}_unlocked_tapped"); tap("Close", exact=True, after=1)

    section(f"{name}: a form")
    key(3, 1); hand_over(pkg, "Form 160F.pdf"); wait(8); shot(f"{name}_form"); top = page_top()
    tap_dp(215, top + 63, 3); shot(f"{name}_form_box"); typed("Bello"); key(66, 3); shot(f"{name}_form_next"); typed("Tunde"); tick()
    shot(f"{name}_form_filled"); pdf_reads(pkg, f"{name}_form", ["Bello", "Tunde"]); tap("Close", exact=True, after=1)

    section(f"{name}: a scanned page")
    key(3, 1); hand_over(pkg, "Scanned receipt.pdf"); wait(7); top = page_top()
    tap_dp(140, top + 112, 2); shot(f"{name}_scan_tapped")
    if tap("Write", after=1.5):
        tap_dp(134, top + 111, 2.5); typed("Musa Ibrahim"); shot(f"{name}_scan_writing"); tick()
        shot(f"{name}_scan_written"); tap("Hide the print", after=3); shot(f"{name}_scan_hidden"); tap("Close", exact=True, after=1)
        if tap("Write", after=1.5):
            tap_dp(120, page_top() + 221, 2.5); typed("Ada Obi"); tick()
            shot(f"{name}_scan_signed")

    section(f"{name}: 60 pages")
    key(3, 1); hand_over(pkg, "Bank statement 60 pages.pdf"); wait(8); shot(f"{name}_long_pdf")
    adb("logcat", "-c"); wait(0.3); t0 = time.time(); scrolling(14); wait(1)
    r = screen_notes(); say(f"SCROLL {name} a PDF of 60 pages: {r['frames'] / (time.time() - t0):.0f} pictures a second, making one {r['build']} ms (90% {r['build90']}, worst {r['worst']}), painting {r['raster']} ms (90% {r['raster90']}), stood still {r['stalls'][:6]}")
    shot(f"{name}_long_pdf_scrolled"); wait(3); shot(f"{name}_long_pdf_settled"); pdf_times(pkg, "long")
    if tap("Find", exact=True, after=2):
        typed("school fees"); key(66, 4); shot(f"{name}_long_pdf_found"); texts("found"); tap("page 2", after=3) or tap("page", after=3); ink(f"{name}_long_pdf_shown"); tap("Close", exact=True, after=1)
    section(f"{name}: a PDF on its side")
    sh("settings put system accelerometer_rotation 0; settings put system user_rotation 1"); wait(4); shot(f"{name}_pdf_side")
    sh("settings put system user_rotation 0"); wait(4); shot(f"{name}_pdf_upright")
    section(f"{name}: the files again after closing the app")
    sh(f"am force-stop {pkg}"); start(pkg, f"{name}_pdf_again", (8,)); tap("Tools", exact=True); tap("Office and PDF", after=2.5) or (swipe_up(300) or tap("Office and PDF", after=2.5)); shot(f"{name}_pdf_list"); texts("list")
    if not find("Tenancy Agreement.pdf"):
        swipe_up(300)
    if tap("Tenancy Agreement.pdf", after=5):
        ink(f"{name}_pdf_reopened")
    notes(pkg, name + " pdf end")


def keys(pkg, name):
    """Enter from cell to cell: is the box you type in always in view, above the keyboard?"""
    section(f"{name}: Enter from cell to cell")
    no_files_app(); sh(f"am force-stop {pkg}"); hand_over(pkg, "Sales December.xlsx"); wait(13)
    w, h, k = p.size()
    top = find("Sales December.xlsx")
    row5 = (top[2][3] / k if top else 60) + 8 + 46 + 28 + 4 * 36 + 18

    def look(label):
        shot(f"{name}_{label}_now"); wait(1.2); shot(f"{name}_{label}_1s"); wait(2.5); shot(f"{name}_{label}_4s")
        b = find("Save", exact=True)
        say(f"KEYS {name} {label}: keyboard open {keyboard_open()}, the gold tick at", b and b[2], "of", h)
    tap_dp(180, row5, 1.5); tap_dp(180, row5, 2.5); look("opened")
    typed("Zainab"); key(66, 0.5); look("enter1")
    typed("Garri"); key(66, 0.5); look("enter2")
    typed("7"); key(66, 0.2); typed("900"); key(66, 0.2); look("quick")
    back(1.5); look("closed")
    tap("Close", exact=True, after=1); tap_dp(180, row5 + 36, 1.5); tap_dp(180, row5 + 36, 0.4); look("again")
    back(1); wait(2); notes(pkg, name + " keys")
    section(f"{name}: Enter from box to box in a form")
    key(3, 1); hand_over(pkg, "Form 160F.pdf"); wait(9); t = page_top()
    tap_dp(215, t + 63, 2.5)
    for word in ("Bello", "Tunde", "12", "Allen"):
        typed(word); key(66, 0.6)
    look("form"); back(1.5); wait(2)
    pdf_reads(pkg, f"{name}_keys_form", ["Bello", "Tunde", "12", "Allen"])
    notes(pkg, name + " form keys")


def forgetful(pkg, name, kill=True):
    """A phone with little memory closes the app's screen while the phone's file list is in front."""
    section(f"{name}: the phone closes the screen while the file list is open")
    no_files_app(); sh("settings put global always_finish_activities 1; am always-finish-activities 1"); say("setting", sh("settings get global always_finish_activities"))
    sh(f"am force-stop {pkg}"); start(pkg, f"{name}_forget_home", (9,))
    say("process", sh(f"pidof {pkg}"))
    tap("Tools", exact=True); tap("Office and PDF", after=2.5) or (swipe_up(300) or tap("Office and PDF", after=2.5))
    adb("logcat", "-c")
    tap("Open a file", after=9); shot(f"{name}_forget_picker")
    if kill:  # what a phone does that has no memory left
        say("killed:", sh(f"kill -9 $(pidof {pkg})"), "now", sh(f"pidof {pkg}")); wait(2); shot(f"{name}_forget_killed")
    for _ in range(5):
        if find("Sales December"):
            break
        swipe_up(300)
    t0 = time.time(); tap("Sales December", after=0.6)
    for s in (1, 3, 6, 10, 15):
        wait(max(0, t0 + s - time.time())); shot(f"{name}_forget_{s}s")
    say("process", sh(f"pidof {pkg}"), "| on the screen:", front()); texts("after choosing")
    raw = adb("logcat", "-d", "-v", "time", timeout=60)
    with open(f"{OUT}/{name}_forget_logcat.txt", "w") as f:
        f.write("\n".join(l[:400] for l in raw.splitlines() if re.search(r"naira|flutter|flet|python|picker|documentsui|ActivityTaskManager|ActivityManager", l, re.I)))
    notes(pkg, name + " forget")
    say("what the chooser kept:", sh(f"cat /data/data/{pkg}/shared_prefs/flutter_file_picker_lost_data.xml")[:600])
    say("start of the notes:", " | ".join(l[:160] for l in app_notes(pkg)[:25]))
    popup(); shot(f"{name}_forget_after_message")
    if not find("Save or send"):
        hand_over(pkg, "Sales December.xlsx"); wait(12)
    section(f"{name}: and while saving")
    if tap("Save or send", after=2) and tap("Save to my phone", after=6):
        if kill:
            say("killed:", sh(f"kill -9 $(pidof {pkg})")); wait(2)
        (tap("SAVE", exact=True, after=4) or tap("Save", exact=True, after=4)); shot(f"{name}_forget_saved"); wait(8); shot(f"{name}_forget_saved_8s"); texts("after saving"); say(sh(f"ls -la {D} | grep -i december"))
    notes(pkg, name + " forget saving")
    sh("settings put global always_finish_activities 0; am always-finish-activities 0"); no_files_app()
