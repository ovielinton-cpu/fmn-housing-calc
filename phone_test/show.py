"""The new things on a real Android: two fingers in a file, the live draw with its music, group files and WhatsApp."""
import json, os, re, subprocess, sys, time
import phone as p
from phone import OUT, adb, back, find, front, logs, now_on_phone, say, saved, section, seed, sh, shot, start, swipe_up, tap, tap_again, tap_dp, texts, wait
from office import MIME, D, hand_over, media, notes, popup
from trouble import base
sys.path.insert(0, "..")
import finance_logic as logic

MIME["ajo"] = "application/octet-stream"
touch = {"device": None}


# ---- two fingers: written straight to the touch screen of the emulator
def screens():
    out, found, name = sh("getevent -pl", timeout=40), [], None
    for l in out.splitlines():
        m = re.match(r"add device \d+: (\S+)", l)
        if m:
            name = m[1]
        m = re.search(r"ABS_MT_POSITION_X\s*:.*max (\d+)", l)
        if m:
            found.append([name, int(m[1]), 0])
        m = re.search(r"ABS_MT_POSITION_Y\s*:.*max (\d+)", l)
        if m and found:
            found[-1][2] = int(m[1])
    return found


def fingers(a, b, a2, b2, steps=22, label="pinch", device=None):
    """Two fingers from a and b to a2 and b2 (all in dp)."""
    w, h, k = p.size()
    name, mx, my = device or touch["device"]
    X, Y = (lambda x: round(x * k / w * mx)), (lambda y: round(y * k / h * my))
    s = f"sendevent {name}"
    lines = []
    for n, (x, y) in enumerate((a, b)):
        lines += [f"{s} 3 47 {n}", f"{s} 3 57 {100 + n}", f"{s} 3 53 {X(x)}", f"{s} 3 54 {Y(y)}", f"{s} 3 58 1024"]
        if n == 0:
            lines += [f"{s} 1 330 1", f"{s} 0 0 0", "sleep 0.05"]
    lines += [f"{s} 0 0 0", "sleep 0.03"]
    for i in range(1, steps + 1):
        for n, (s0, s1) in enumerate(((a, a2), (b, b2))):
            lines += [f"{s} 3 47 {n}", f"{s} 3 53 {X(s0[0] + (s1[0] - s0[0]) * i / steps)}", f"{s} 3 54 {Y(s0[1] + (s1[1] - s0[1]) * i / steps)}"]
        lines.append(f"{s} 0 0 0")
    lines += ["sleep 0.05", f"{s} 3 47 0", f"{s} 3 57 4294967295", f"{s} 3 47 1", f"{s} 3 57 4294967295", f"{s} 1 330 0", f"{s} 0 0 0"]
    with open("/tmp/fingers.sh", "w") as f:
        f.write("\n".join(lines) + "\n")
    adb("push", "/tmp/fingers.sh", "/data/local/tmp/fingers.sh")
    t = time.time()
    out = sh("sh /data/local/tmp/fingers.sh", timeout=40)
    say(f"two fingers: {label}, {time.time() - t:.1f} s", out[:200])


def zoom_kept(pkg):
    try:
        return {e["name"]: e.get("zoom") for e in json.loads(saved(pkg, "office_files") or "[]")}
    except Exception as ex:
        return str(ex)


def frames(label, clear=True):
    """How smooth it was since the last look: from the notes of the test build in the phone's log."""
    raw = sh("logcat -d -s flutter:I | grep NFH-", timeout=60).splitlines()
    n = b = r = worst = 0
    stalls, seconds = [], 0
    for l in raw:
        m = re.search(r"NFH-FRAMES (\d+) build ([\d.]+) ([\d.]+) ([\d.]+) raster ([\d.]+)", l)
        if m:
            c = int(m[1]); n += c; b += c * float(m[2]); r += c * float(m[5]); worst = max(worst, float(m[4])); seconds += 1
        m = re.search(r"NFH-STALL (\d+)", l)
        if m:
            stalls.append(int(m[1]))
    say(f"SMOOTH {label}: {n} pictures, {n / max(seconds, 1):.1f} a second, making one {b / max(n, 1):.1f} ms (worst {worst}), painting {r / max(n, 1):.1f} ms, stood still {stalls[:12]}")
    if clear:
        adb("logcat", "-c")


def zoom(pkg, name):
    section(f"{name}: two fingers in a sheet")
    seed(pkg, base({"theme_override": "dark"}))
    hand_over(pkg, "port v8 26.xlsx"); wait(14); popup(); shot(f"{name}_sheet"); texts("sheet")
    w, h, k = p.size()
    W, H = w / k, h / k
    mid = (W / 2, H * 0.45)
    out = ((mid[0] - 25, mid[1] - 40), (mid[0] + 25, mid[1] + 40), (mid[0] - 70, mid[1] - 130), (mid[0] + 70, mid[1] + 130))
    adb("logcat", "-c")
    for d in screens():
        fingers(*out, label=f"open, on {d[0]}", device=d); wait(2.5)
        z = zoom_kept(pkg)
        say("  size kept:", z)
        if isinstance(z, dict) and any(v and abs(v - 1) > 0.05 for v in z.values()):
            touch["device"] = d
            break
    if touch["device"] is None:
        say("NO TOUCH SCREEN TAKES TWO FINGERS"); shot(f"{name}_nofingers"); return
    shot(f"{name}_sheet_large"); frames(f"{name} larger")
    tap_dp(mid[0], mid[1], 2.5); shot(f"{name}_sheet_large_tap"); texts("a tap in the large sheet")
    tap("Close", exact=True)
    sh(f"input swipe {w // 2} {round(h * .6)} {w // 2} {round(h * .35)} 300"); wait(1.5); shot(f"{name}_sheet_large_scrolled")
    fingers(out[2], out[3], out[0], out[1], label="close"); wait(2); shot(f"{name}_sheet_back"); say("size:", zoom_kept(pkg))
    far = min(150, H * 0.15)  # both fingers have to be on the sheet, also on a small phone
    fingers((mid[0] - 110, mid[1] - far), (mid[0] + 110, mid[1] + far), (mid[0] - 30, mid[1] - 35), (mid[0] + 30, mid[1] + 35), label="close more"); wait(2.5); shot(f"{name}_sheet_small"); say("size:", zoom_kept(pkg))
    fingers((mid[0], mid[1] - 40), (mid[0], mid[1] + 40), (mid[0], mid[1] - 45), (mid[0], mid[1] + 190), steps=26, label="only the lower finger moves"); wait(2.5); shot(f"{name}_sheet_one_moves"); say("size:", zoom_kept(pkg))
    frames(f"{name} sheet")
    section(f"{name}: two fingers in a Word file")
    hand_over(pkg, "Tenancy Agreement.docx"); wait(6); shot(f"{name}_word")
    fingers(*out, label="open"); wait(2.5); shot(f"{name}_word_large"); say("size:", zoom_kept(pkg))
    tap_dp(mid[0] - 40, mid[1], 2.5); shot(f"{name}_word_large_tap"); texts("a tap in the large words"); tap("Close", exact=True)
    section(f"{name}: two fingers in a PDF")
    hand_over(pkg, "Tenancy Agreement.pdf"); wait(8); shot(f"{name}_pdf")
    fingers((mid[0] - 20, 200), (mid[0] + 20, 260), (mid[0] - 60, 120), (mid[0] + 60, 380), label="open"); wait(4); shot(f"{name}_pdf_large", scale=1); say("size:", zoom_kept(pkg))
    tap_dp(mid[0], 230, 3); shot(f"{name}_pdf_large_tap"); texts("a tap in the large page"); tap("Close", exact=True)
    tap("Larger", exact=True, after=3); shot(f"{name}_pdf_button"); say("size after the button:", zoom_kept(pkg))
    notes(pkg, f"{name} zoom")


# ---- the draw
def players(pkg, when):
    """What can be heard right now: the sounds that the phone is mixing."""
    out = sh("dumpsys media.audio_flinger")
    busy = [m for m in re.findall(r"(\d+) Tracks? of which (\d+) are active", out)]
    rows = [l.split() for l in out.splitlines() if re.search(r"\s(yes|A)\s", l) and re.search(r"0x[0-9a-fA-F]+", l) and "Thread" not in l]
    say(f"SOUND {when}: tracks (all, playing) {[b for b in busy if b != ('0', '0')]}", [" ".join(r[:6]) for r in rows][:6])


def draw(pkg, name, members=8, motion="on", more=""):
    section(f"{name}: the live draw, {members} members, moving background {motion} {more}")
    today = str(now_on_phone().date())
    people = "Maro Tega Ovie Ese Blessing Emeka Chidinma Tunde Aisha Kunle Efe Ngozi Ibrahim Oghenerukevwe Yetunde Samuel Zainab Obinna Funke Musa".split()[:members]
    group = {"id": "1798016726342", "name": "Family Ajo", "members": people, "contribution_amount": 20000.0, "order": [], "current_round": 1, "payments": {}, "history": [], "rules": "", "is_admin": True,
             "updated_at": f"{today}T07:05:41", "every": "month", "pending_due_date": today}
    seed(pkg, dict(base(), ajo_groups=json.dumps([group]), active_ajo_group_id=group["id"], motion_effects=motion, theme_override="dark"))
    start(pkg, f"{name}_draw{members}_open", (8,)); popup()
    tap("Ajo", exact=True, after=2); swipe_up(900); swipe_up(900)
    tap("Draw the order live", after=2.5); shot(f"{name}_draw{members}_review")
    tap("Looks good, continue", after=1.5); shot(f"{name}_draw{members}_who"); tap("Only this phone", after=1.5)
    adb("logcat", "-c")
    film = f"/data/local/tmp/{name}{members}.mp4"
    cam = subprocess.Popen(["adb", "shell", f"screenrecord --size 540x1200 --bit-rate 3000000 --time-limit 75 {film}"])
    wait(1)
    tap("I'm ready, start the draw", after=0.2)
    t = time.time()
    for s in (1.5, 4, 6, 8, 10.5, 13, 16, 20, 25, 30, 36, 42):
        wait(max(0, t + s - time.time()))
        shot(f"{name}_draw{members}_{s}s") if s in (1.5, 4, 8, 13, 25) else None
        players(pkg, f"after {s} s")
        if s == 6:
            back(0.5); say("Back during the draw:", front())
        if s > 20 and find("Draw again"):
            break
    for _ in range(12):
        if find("Draw again"):
            break
        wait(3)
    shot(f"{name}_draw{members}_result", scale=0.8); texts("the result"); players(pkg, "with the result")
    frames(f"{name} draw of {members}, moving background {motion}")
    kept = json.loads(saved(pkg, "ajo_groups") or "[{}]")[0]
    say("order kept:", kept.get("order"), "| everybody is in it once:", sorted(kept.get("order") or []) == sorted(people))
    sh("pkill -2 screenrecord"); wait(4); cam.terminate(); adb("pull", film, f"{OUT}/{name}_draw{members}.mp4", timeout=120)
    if members == 20:  # a member's phone: a file is tapped while the result is still on the screen
        group_file("Street Ajo - round 1 of 4.ajo"); tapped_in_chat(pkg, "Street Ajo - round 1 of 4.ajo", f"{name}_file_over_result")
    if members == 8:
        tap("Share the order", after=4); shot(f"{name}_order_card"); tap("Share", exact=True, after=5); shot(f"{name}_order_sheet"); back(2); tap("Close", exact=True)
    back(3); shot(f"{name}_draw{members}_back"); texts("after Back"); players(pkg, "after the draw")
    notes(pkg, f"{name} draw"); logs(f"{name}_draw{members}")


def draw_moving(pkg, name):
    """The draw with the moving stars. Android can't read a screen that always moves, so the taps go where they
    went in the draw before."""
    section(f"{name}: the live draw with the moving background")
    today = str(now_on_phone().date())
    people = "Maro Tega Ovie Ese Blessing Emeka Chidinma Tunde".split()
    group = {"id": "1798016726342", "name": "Family Ajo", "members": people, "contribution_amount": 20000.0, "order": [], "current_round": 1, "payments": {}, "history": [], "rules": "", "is_admin": True,
             "updated_at": f"{today}T07:05:41", "every": "month", "pending_due_date": today}
    seed(pkg, dict(base(), ajo_groups=json.dumps([group]), active_ajo_group_id=group["id"], motion_effects="on", theme_override="dark"))
    start(pkg, f"{name}_moving_open", (9,))
    tap_again("Ajo", 2.5); swipe_up(900); swipe_up(900)
    tap_again("Draw the order live", 2.5); shot(f"{name}_moving_review")
    tap_again("Looks good, continue", 2); tap_again("Only this phone", 2); adb("logcat", "-c")
    film = f"/data/local/tmp/{name}moving.mp4"
    cam = subprocess.Popen(["adb", "shell", f"screenrecord --size 540x1200 --bit-rate 3000000 --time-limit 70 {film}"])
    wait(1); tap_again("I'm ready, start the draw", 0.2)
    t = time.time()
    for s in (3, 7, 12, 20, 30, 58):
        wait(max(0, t + s - time.time())); shot(f"{name}_moving_{s}s"); players(pkg, f"after {s} s")
    frames(f"{name} draw of 8, moving background on", clear=False)
    kept = json.loads(saved(pkg, "ajo_groups") or "[{}]")[0]
    say("order kept:", kept.get("order"), "| everybody is in it once:", sorted(kept.get("order") or []) == sorted(people))
    wait(max(0, t + 72 - time.time())); cam.terminate(); adb("pull", film, f"{OUT}/{name}_moving.mp4", timeout=120)
    back(3); shot(f"{name}_moving_back"); notes(pkg, f"{name} moving draw")


def months(pkg, name):
    """Money, Charts: the months slide under the finger, and the page still scrolls up and down."""
    section(f"{name}: month by month")
    now = now_on_phone()
    tx = []
    for k in range(30):
        n = now.year * 12 + now.month - 1 - k
        y, m = n // 12, n % 12 + 1
        big = 9 if k == 14 else 1
        tx.append({"type": "income", "category": "Salary", "amount": (285000 + 7000 * k) * big, "charge": 0.0, "note": "Salary", "date": f"{y}-{m:02d}-01", "time": "08:10"})
        tx.append({"type": "expense", "category": "Food", "amount": (90000 + 31000 * (k % 5)) * big, "charge": 25.0, "note": "Market", "date": f"{y}-{m:02d}-02", "time": "12:40"})
    seed(pkg, dict(base(), money_transactions_1=json.dumps(tx), theme_override="dark", motion_effects="off"))
    start(pkg, f"{name}_months_open", (8,)); popup()
    tap("Money", exact=True, after=2); tap("Charts", exact=True, after=2)
    swipe_up(330, 1.5); shot(f"{name}_months"); texts("months")
    h = find("Month by month")
    if not h:
        say("NO CHART"); return
    w, _h, k = p.size()
    y = round(h[2][3] + 60 * k) if h[2][3] - h[2][1] < 60 * k else round((h[2][1] + h[2][3]) / 2)
    import calendar
    bar = find(calendar.month_abbr[(now.month - 3) % 12 + 1], exact=True)  # the month before last, as a thing of its own
    if bar:
        y = round((bar[2][1] + bar[2][3]) / 2)
    say("the chart is at", y, "bar", bar and bar[2])
    adb("logcat", "-c")
    sh(f"input swipe {round(w * .3)} {y} {round(w * .75)} {y} 400"); wait(1.5); shot(f"{name}_months_right"); texts("a slow push")
    sh(f"input swipe {round(w * .2)} {y} {round(w * .9)} {y} 90"); wait(2.5); shot(f"{name}_months_flung"); texts("a quick push")
    frames(f"{name} months")
    sh(f"input tap {round(w * .42)} {y}"); wait(2.5); shot(f"{name}_months_tapped"); texts("a month tapped")
    sh(f"input swipe {round(w * .5)} {y} {round(w * .5)} {y - round(260 * k)} 300"); wait(1.5); shot(f"{name}_months_page_up")
    sh(f"input swipe {round(w * .5)} {round(_h * .4)} {round(w * .5)} {round(_h * .75)} 200"); wait(1.5)
    tap("Home", exact=True, after=2); tap("Money", exact=True, after=2.5); swipe_up(330, 1.5); shot(f"{name}_months_again"); texts("after coming back")
    notes(pkg, f"{name} months")


def still(pkg, name):
    """The phone's own animations are switched off: the background stands still, and Settings says why."""
    section(f"{name}: a phone without animations")
    seed(pkg, dict(base(), motion_effects="on", theme_override="dark"))
    start(pkg, f"{name}_still_home", (8,)); popup()
    adb("logcat", "-c"); wait(10); frames(f"{name} Home, nothing touched for 10 seconds")
    tap("Settings", after=2.5); shot(f"{name}_still_settings"); texts("settings")


def agreed(pkg, name):
    """An order that the group agreed on."""
    section(f"{name}: the order is typed")
    today = str(now_on_phone().date())
    group = {"id": "1798016726342", "name": "Family Ajo", "members": ["Maro", "Tega", "Ovie"], "contribution_amount": 20000.0, "order": [], "current_round": 1, "payments": {}, "history": [], "rules": "", "is_admin": True,
             "updated_at": f"{today}T07:05:41", "every": "week", "pending_due_date": today}
    seed(pkg, dict(base(), ajo_groups=json.dumps([group]), active_ajo_group_id=group["id"], motion_effects="off", theme_override="light"))
    start(pkg, f"{name}_agreed_open", (8,)); popup()
    tap("Ajo", exact=True, after=2); swipe_up(900); swipe_up(900)
    tap("Set the order myself", after=2.5)
    for n in ("Ovie", "Maro", "Tega"):
        tap(n, exact=True, after=1)
    shot(f"{name}_agreed_dialog"); tap("Confirm order", after=2.2); shot(f"{name}_agreed_now"); wait(6); shot(f"{name}_agreed_result")
    say("order kept:", json.loads(saved(pkg, "ajo_groups"))[0].get("order"))
    tap("Done", exact=True, after=3); shot(f"{name}_agreed_done"); notes(pkg, f"{name} agreed")


# ---- the group file
def group_file(file, **more):
    g = {"id": "1790000000777", "name": "Street Ajo", "members": ["Ada", "Bola", "Chidi", "Dayo"], "contribution_amount": 5000, "order": ["Chidi", "Ada", "Dayo", "Bola"], "every": "month", "round_dates": ["2026-12-31", "2027-01-31", "2027-02-28", "2027-03-31"],
         "round_months": ["2026-12", "2027-01", "2027-02", "2027-03"], "due_day": 31, "current_round": 1, "payments": {"1": {"Ada": True, "Bola": False, "Dayo": False}}, "history": [], "rules": "Pay early.", "is_admin": True, "updated_at": "2026-12-24T10:00:00"}
    g.update(more)
    with open(f"/tmp/{file}", "wb") as f:
        f.write(logic.pack_ajo_group(g))
    adb("push", f"/tmp/{file}", f"{D}/{file}")
    sh(f"am broadcast -a android.intent.action.MEDIA_SCANNER_SCAN_FILE -d 'file://{D}/{file}'")
    sh("content call --method scan_volume --uri content://media --arg external_primary"); wait(3)
    say("file", file, media(file))


def tapped_in_chat(pkg, name, label):
    """What WhatsApp does when a file is tapped: "show this to somebody who can", without naming an app."""
    uri = media(name)
    say("VIEW", name, sh(f"su shell am start -W -a android.intent.action.VIEW -d {uri} -t application/octet-stream --grant-read-uri-permission").replace("\n", " ")[:300]); wait(3)
    say("on the screen:", front()); shot(f"{label}_asked")
    if "intentresolver" in front() or front() == "android" or find("Open with"):
        texts("apps that can open it")
        tap("Naira", after=2); tap("Just once", after=1) if find("Just once") else None
    wait(7); shot(f"{label}_opened"); texts(label)


def whatsapp(pkg, name):
    section(f"{name}: a group file without WhatsApp on the phone")
    seed(pkg, dict(base(), theme_override="dark"))
    start(pkg, f"{name}_ajo_open", (8,)); popup()
    tap("Ajo", exact=True, after=2); swipe_up(900); swipe_up(900); shot(f"{name}_ajo_row"); texts("ajo")
    tap("Send update", after=5) or tap("Send", exact=True, after=5); shot(f"{name}_send_sheet"); say("on the screen:", front()); texts("share list"); back(2); shot(f"{name}_after_sheet")
    section(f"{name}: a member taps the file")
    for f, more in (("Street Ajo - round 1 of 4.ajo", {}), ("Street Ajo - newer.ajo", {"updated_at": "2026-12-25T09:00:00", "payments": {"1": {"Ada": True, "Bola": True, "Dayo": False}}}), ("Street Ajo - older.ajo", {"updated_at": "2026-12-20T09:00:00"})):
        group_file(f, **more)
        tapped_in_chat(pkg, f, f"{name}_{f.split(' - ')[1].split('.')[0].split(' ')[0]}")
        gs = json.loads(saved(pkg, "ajo_groups") or "[]")
        say("groups now:", [(g["name"], g.get("is_admin"), g.get("updated_at"), (g.get("payments") or {}).get("1")) for g in gs])
    section(f"{name}: the admin taps the own file, with the app closed")
    own = json.loads(saved(pkg, "ajo_groups"))[0]
    group_file("Office Ajo - round 3 of 6.ajo", **{k: v for k, v in own.items() if k != "is_admin"})
    sh(f"am force-stop {pkg}"); tapped_in_chat(pkg, "Office Ajo - round 3 of 6.ajo", f"{name}_own"); wait(5); shot(f"{name}_own_later"); texts("own")
    section(f"{name}: a file that is something else")
    with open("/tmp/strange.bin", "wb") as f:
        f.write(os.urandom(3000))
    adb("push", "/tmp/strange.bin", f"{D}/strange.bin"); sh(f"am broadcast -a android.intent.action.MEDIA_SCANNER_SCAN_FILE -d 'file://{D}/strange.bin'")
    sh("content call --method scan_volume --uri content://media --arg external_primary"); wait(3)
    tapped_in_chat(pkg, "strange.bin", f"{name}_strange"); tap("OK", exact=True)
    if not os.path.exists("apks/whatsapp.apk"):
        say("no WhatsApp to try"); return
    section(f"{name}: with WhatsApp on the phone")
    say(adb("install", "-r", "apks/whatsapp.apk", timeout=400)[-200:])
    start(pkg, f"{name}_wa_open", (7,)); popup()
    tap("Ajo", exact=True, after=2); swipe_up(900); swipe_up(900)
    if find("Street Ajo"):
        texts("group on the screen")
    tap("Send again", after=6) or tap("Send update", after=6) or tap("Send", exact=True, after=6)
    say("on the screen:", front()); shot(f"{name}_wa_in_front"); texts("WhatsApp"); logs(f"{name}_whatsapp")
    back(2); back(2)
    start(pkg, f"{name}_wa_back", (5,)); popup(); tap("Ajo", exact=True, after=2); swipe_up(900); swipe_up(900); shot(f"{name}_wa_row"); texts("after WhatsApp")
    notes(pkg, f"{name} whatsapp")


# ---- from one round to the next
def a_group(first, names, each=50000, gid="1790000000001", name="Ovie", every="month", **more):
    import datetime
    dates = logic.ajo_round_dates(first, len(names), every)
    g = {"id": gid, "name": name, "members": sorted(names), "contribution_amount": each, "order": list(names), "every": every, "due_day": first.day, "round_dates": [d.isoformat() for d in dates],
         "round_months": [f"{d.year}-{d.month:02d}" for d in dates], "current_round": 1, "payments": {}, "history": [], "rules": "", "is_admin": True, "updated_at": f"{datetime.date.today()}T08:00:00"}
    logic.ajo_start_round(g)
    g.update(more)
    return g


def bring(label, after=2.5, exact=False, top=True):
    """Slides the page until this can be seen, and taps it."""
    w, h, k = p.size()
    if top:
        for _ in range(3):
            sh(f"input swipe {w // 2} {round(h * .3)} {w // 2} {round(h * .3 + 420 * k)} 150"); wait(0.5)
    for _ in range(9):
        f = find(label, exact=exact)
        if f and h * .12 < (f[2][1] + f[2][3]) / 2 < h * .80:
            return tap(label, exact=exact, after=after)
        swipe_up(260, 0.9)
    say("NOT FOUND ON THE PAGE:", label)
    return False


EIGHT = ["Joy", "Maro", "Ayo", "Ese", "Tega", "Linton", "Loveth", "Tony"]


def the_group(pkg):
    g = (json.loads(saved(pkg, "ajo_groups") or "[]") or [{}])[0]
    say("KEPT:", {"round": g.get("current_round"), "order": g.get("order"), "history": [(h["round"], h["collector"], h["amount"], "skipped" if h.get("skipped") else "", len(h.get("unpaid") or [])) for h in g.get("history") or []], "planets": g.get("planets")})
    return g


def filmed(pkg, label, last_tap, seconds, looks=(1.2, 2.2, 3.6, 5, 7, 9)):
    """A show from the tap that starts it."""
    film = f"/data/local/tmp/{label}.mp4"
    cam = subprocess.Popen(["adb", "shell", f"screenrecord --size 540x1200 --bit-rate 4000000 --time-limit {seconds} {film}"])
    wait(1); adb("logcat", "-c")
    ok = last_tap(); t = time.time()
    for s in looks:
        wait(max(0, t + s - time.time())); shot(f"{label}_{s}s")
        if s in (looks[1], looks[-1]):
            players(pkg, f"after {s} s")
    frames(label, clear=False)
    wait(max(0, t + seconds + 1 - time.time())); cam.terminate(); adb("pull", film, f"{OUT}/{label}.mp4", timeout=120)
    return ok


def rounds(pkg, name):
    import datetime
    today = now_on_phone().date()
    section(f"{name}: three rounds went by and nobody had paid")
    g = a_group(today + datetime.timedelta(days=7), EIGHT)
    for r in (1, 2, 3):  # as the last version of the app wrote it
        who = g["order"][r - 1]
        g["history"].append({"round": r, "collector": who, "amount": 50000.0, "date": str(today), "unpaid": [m for m in EIGHT if m != who]})
        g["current_round"] = r + 1; logic.ajo_start_round(g)
    seed(pkg, dict(base(), ajo_groups=json.dumps([g]), active_ajo_group_id=g["id"], motion_effects="off", theme_override="dark"))
    start(pkg, f"{name}_rounds_open", (8,)); popup()
    tap("Ajo", exact=True, after=2); shot(f"{name}_rounds_top", scale=0.8); texts("the page")
    swipe_up(900); swipe_up(900); shot(f"{name}_rounds_end"); texts("its end")
    f = find("Loveth")
    if f:  # the planet stands left of the name
        w, h, k = p.size()
        if f[2][2] - f[2][0] > 150 * k:
            sh(f"input tap {round(f[2][0] + 62 * k)} {round((f[2][1] + f[2][3]) / 2)}")
        else:
            sh(f"input tap {round(f[2][0] - 24 * k)} {round((f[2][1] + f[2][3]) / 2)}")
        wait(2); shot(f"{name}_member_card", scale=0.8); texts("a member")
        if tap("Share this card", after=3.5):
            shot(f"{name}_member_picture"); tap("Share", exact=True, after=5); shot(f"{name}_member_sheet"); back(2); tap("Close", exact=True, after=1.5)
        else:
            tap("Close", exact=True, after=1)
    bring("Collect later", after=2, top=False); shot(f"{name}_rounds_later"); the_group(pkg)
    section(f"{name}: the next round")
    bring("Advance to the next round"); shot(f"{name}_ask", scale=0.8); texts("the question")
    filmed(pkg, f"{name}_next", lambda: tap("Yes, and everyone has paid", after=0.1), 13)
    texts("the end of the show"); the_group(pkg)
    tap("Share picture", after=4); shot(f"{name}_next_share"); tap("Close", exact=True, after=1.5)
    tap("Done", exact=True, after=1.2); shot(f"{name}_next_done"); tap("Undo", after=3); shot(f"{name}_next_undone"); the_group(pkg)
    section(f"{name}: skipped, in a hurry, with the back key")
    bring("Advance to the next round"); tap("No, skip this round", after=0.8)
    back(0.4); wait(2.5); shot(f"{name}_skip_hurry"); say("on the screen:", front()); back(2.5); shot(f"{name}_skip_back"); texts("after the second Back"); the_group(pkg)
    section(f"{name}: delete, and Undo")
    bring("Delete this group", after=2); shot(f"{name}_delete"); tap("Delete", exact=True, after=1.5); shot(f"{name}_deleted")
    say("groups left:", len(json.loads(saved(pkg, "ajo_groups") or "[]"))); tap("Undo", after=3); shot(f"{name}_delete_undone"); the_group(pkg)
    notes(pkg, f"{name} rounds"); logs(f"{name}_rounds")

    section(f"{name}: the last round of a cycle")
    g = a_group(today - datetime.timedelta(days=200), EIGHT[:5], 25000, name="Linton")
    for r in range(4):
        logic.ajo_close_round(g, today, all_paid=True)
    g["payments"]["5"] = {m: True for m in g["payments"]["5"]}
    seed(pkg, dict(base(), ajo_groups=json.dumps([g]), active_ajo_group_id=g["id"], motion_effects="off", theme_override="light"))
    start(pkg, f"{name}_last_open", (8,)); popup()
    tap("Ajo", exact=True, after=2); bring("Finish the last round"); shot(f"{name}_last_ask")
    filmed(pkg, f"{name}_last", lambda: tap("Yes, finish", after=0.1), 16, (1.5, 3, 5, 7.5, 9, 12))
    texts("the result"); tap("Share it with the group", after=4); shot(f"{name}_last_share", scale=0.8); tap("Share", exact=True, after=5); shot(f"{name}_last_sheet"); back(2); tap("Close", exact=True, after=1.5)
    tap("Done", exact=True, after=2.5); shot(f"{name}_last_done"); texts("the page after it"); the_group(pkg); notes(pkg, f"{name} last round"); logs(f"{name}_last")


def next_file(pkg, name):
    """A member taps the new file: the round that began since the last one comes as a show."""
    import datetime
    section(f"{name}: a member gets the file with the next round")
    today = now_on_phone().date()
    g = a_group(today + datetime.timedelta(days=3), EIGHT[:6], 20000, gid="1790000000778", name="Street Ajo", updated_at=f"{today}T08:00:00")
    logic.ajo_keep_planets(g)
    seed(pkg, dict(base(), motion_effects="off", theme_override="dark", ajo_groups="[]")); start(pkg, f"{name}_member_open", (8,)); popup()
    group_file("Street Ajo - round 1 of 6.ajo", **g); tapped_in_chat(pkg, "Street Ajo - round 1 of 6.ajo", f"{name}_member_first")
    logic.ajo_close_round(g, today, skipped=False); g["updated_at"] = f"{today}T09:00:00"
    group_file("Street Ajo - round 2 of 6.ajo", **g)
    film = f"/data/local/tmp/{name}_member.mp4"
    cam = subprocess.Popen(["adb", "shell", f"screenrecord --size 540x1200 --bit-rate 4000000 --time-limit 24 {film}"])
    tapped_in_chat(pkg, "Street Ajo - round 2 of 6.ajo", f"{name}_member_next"); wait(9); shot(f"{name}_member_end"); texts("at its end")
    cam.terminate(); wait(6); adb("pull", film, f"{OUT}/{name}_member.mp4", timeout=120)
    tap("Done", exact=True, after=2); shot(f"{name}_member_done"); the_group(pkg)
    logic.ajo_close_round(g, today, skipped=True); g["updated_at"] = f"{today}T10:00:00"
    section(f"{name}: the same with the app closed")
    group_file("Street Ajo - round 3 of 6.ajo", **g); sh(f"am force-stop {pkg}")
    tapped_in_chat(pkg, "Street Ajo - round 3 of 6.ajo", f"{name}_member_cold"); wait(10); shot(f"{name}_member_cold_end"); texts("at its end"); notes(pkg, f"{name} member"); logs(f"{name}_member")


def rounds_still(pkg, name):
    """The next round on a phone whose animations are switched off."""
    import datetime
    section(f"{name}: the next round without animations")
    today = now_on_phone().date()
    g = a_group(today + datetime.timedelta(days=7), EIGHT)
    seed(pkg, dict(base(), ajo_groups=json.dumps([g]), active_ajo_group_id=g["id"], motion_effects="on", theme_override="dark"))
    start(pkg, f"{name}_rstill_open", (8,)); popup()
    adb("logcat", "-c"); wait(11); frames(f"{name} Home without animations, nothing touched for 11 seconds")
    tap("Ajo", exact=True, after=2); bring("Advance to the next round")
    filmed(pkg, f"{name}_rstill", lambda: tap("Yes, but 7 still owe", after=0.1), 13)
    tap("Done", exact=True, after=2.5); shot(f"{name}_rstill_done"); notes(pkg, f"{name} rounds still"); logs(f"{name}_rstill")


def ajo_alert(pkg, name):
    """A member's money comes in while the app is in the background: the bank's message ticks the name."""
    import datetime
    from phone import key
    section(f"{name}: a bank alert pays a round")
    today = now_on_phone().date()
    g = a_group(today + datetime.timedelta(days=7), EIGHT)
    seed(pkg, dict(base(), ajo_groups=json.dumps([g]), active_ajo_group_id=g["id"], motion_effects="off", theme_override="dark", user_name="Ovie"))
    start(pkg, f"{name}_alert_before", (10,)); the_group(pkg); key(3, 65)
    for a, d in (("50,000", "TRF FRM TEGA AKPOVI TO OVIE LINTON"), ("50,000", "NIP/OPAY/LOVE JOHNSON"), ("20,000", "TRF FRM TONY OKEKE")):
        adb("emu", "sms", "send", "UBA", f"Txn:CR Ac:2XX..26X Amt:NGN {a}.00 Des:{d} Date:" + now_on_phone().strftime("%d-%m-%Y %H:%M") + " Bal:NGN 141,200.00"); wait(2)
    wait(6); start(pkg, f"{name}_alert_after", (3, 6, 12))
    g = the_group(pkg); say("ticked:", [m for m, v in g["payments"]["1"].items() if v], "| seen:", g.get("by_money"))
    say("notifications:", sh("dumpsys notification --noredact | grep -E 'android.title|android.text=' | head -12"))
    tap("Ajo", exact=True, after=2.5); swipe_up(420); shot(f"{name}_alert_ajo"); texts("the group"); notes(pkg, f"{name} ajo alert"); logs(f"{name}_alert")


def balance(pkg, name):
    """The balance on Home comes in number by number; the regulator says how often."""
    import math
    section(f"{name}: the moving balance")
    now = now_on_phone()
    first = f"{now.year}-{now.month:02d}-01"
    tx = [{"type": "income", "category": "Salary", "amount": 1017016.11, "charge": 0.0, "note": "Salary", "date": first, "time": "08:10"},
          {"type": "expense", "category": "Food", "amount": 808570.12, "charge": 0.0, "note": "Market", "date": first, "time": "12:40"}]
    for every in ("0", "5"):
        seed(pkg, dict(base(), money_transactions_1=json.dumps(tx), motion_effects="off", balance_every=every, theme_override="dark", ajo_groups="[]"))
        start(pkg, f"{name}_bal_{every}", (8,)); popup(); wait(8)
        adb("logcat", "-c"); wait(10); frames(f"{name} Home for 10 seconds, the balance every {every} seconds")
        w, h, k = p.size()
        for _ in range(4):  # up and down, as a person looks through the page
            sh(f"input swipe {w // 2} {round(h * .7)} {w // 2} {round(h * .3)} 220"); wait(0.5); sh(f"input swipe {w // 2} {round(h * .3)} {w // 2} {round(h * .7)} 220"); wait(0.5)
        frames(f"{name} scrolling Home, the balance every {every} seconds")
    film = f"/data/local/tmp/{name}_balance.mp4"
    start(pkg, f"{name}_bal_open", (8,)); popup()
    cam = subprocess.Popen(["adb", "shell", f"screenrecord --size 540x1200 --bit-rate 6000000 --time-limit 16 {film}"])
    wait(18); cam.terminate(); adb("pull", film, f"{OUT}/{name}_balance.mp4", timeout=120)
    texts("Home")
    if not tap("208,445.99", after=3):
        say("THE BALANCE CANNOT BE TAPPED"); shot(f"{name}_bal_none"); return
    shot(f"{name}_bal_window", scale=0.8); texts("the regulator")
    a, b = find("Off", exact=True), find("60", exact=True)
    if not (a and b):
        say("NO REGULATOR"); return
    mx, my = (a[2][0] + a[2][2] + b[2][0] + b[2][2]) / 4, (a[2][1] + a[2][3]) / 2 - 97 * k * abs(math.cos(math.radians(142)))
    at = lambda place, far: (round(mx + far * k * math.sin(math.radians(-142 + place * 284 / 9))), round(my - far * k * math.cos(math.radians(-142 + place * 284 / 9))))
    tap("10", exact=True, after=1.5); shot(f"{name}_bal_ten"); say("after 10:", [t for t in _words() if "every" in t or "Off:" in t])
    (x1, y1), (x2, y2) = at(4, 50), at(6, 50)
    sh(f"input swipe {x1} {y1} {x2} {y2} 500"); wait(1.5); shot(f"{name}_bal_turned"); say("turned from 10 to 20:", [t for t in _words() if "every" in t or "Off:" in t])
    x, y = at(0, 97); sh(f"input tap {x} {y}"); wait(2); shot(f"{name}_bal_off"); say("off:", [t for t in _words() if "every" in t or "Off:" in t])
    say("kept:", saved(pkg, "balance_every"), saved(pkg, "balance_speed"))
    tap("Done", exact=True, after=2); adb("logcat", "-c"); wait(10); frames(f"{name} Home for 10 seconds, the regulator is off")
    tap("208,445.99", after=2.5); tap("7", exact=True, after=1.5); tap("Done", exact=True, after=1); shot(f"{name}_bal_seven"); say("kept:", saved(pkg, "balance_every"))
    tap("Settings", after=2.5); shot(f"{name}_bal_settings"); texts("settings"); tap("Moving balance", after=2.5); shot(f"{name}_bal_from_settings"); back(2)
    notes(pkg, f"{name} balance"); logs(f"{name}_balance")


def _words():
    out = []
    for n in p.nodes() if hasattr(p, "nodes") else []:
        out += [t for t in str(n[0]).split("\n") if t]
    return out
