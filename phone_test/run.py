"""python3 run.py update|play  (on the computer that runs the emulator)"""
import json, os, re, subprocess, sys, time
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))  # the app's own rules (live_ajo.py, weather.py ...)
import phone as p
from phone import adb, back, find, front, guarded, key, logs, now_on_phone, say, saved, section, seed, sh, shot, start, swipe_up, hide, scroll_to, tap, tap_again, tap_dp, texts, type_into, boxes, wait
from seed import data
what = sys.argv[1]
p.state["name"] = what
PERSONAL, PLAY = "com.linton.naira_finance_hub.personal", "com.linton.naira_finance_hub"
BEFORE = {"worlds_found": "", "evening_question": ""}  # somebody who still has version 2.0.1
PIN_HASH = "6d271c9130a075d5fc7ee0e5f5d160c8d88b84dd89899192f96e21c1b383985f"  # 2580, an invented one


def prepare():
    section("the phone")
    adb("wait-for-device", timeout=200)
    say(adb("root")); time.sleep(3); adb("wait-for-device")
    sh("settings put global window_animation_scale 0; settings put global transition_animation_scale 1; settings put global animator_duration_scale 1")  # (transition 0 switches Flutter's animations off)
    sh("settings put system screen_off_timeout 1800000; svc power stayon true; input keyevent 82")
    sh("settings put global hide_error_dialogs 1; settings put global auto_time_zone 0; settings put global auto_time 0")
    sh("setprop persist.sys.timezone Africa/Lagos; cmd alarm set-timezone Africa/Lagos")
    adb("logcat", "-G", "16M")
    for _ in range(20):  # let the phone settle first
        load = sh("cat /proc/loadavg")
        if float((load.split() or ["9"])[0]) < 4:
            break
        wait(6)
    say("load", load)
    say("Android", sh("getprop ro.build.version.release"), "| size", p.size(), "| time", now_on_phone(), "| insets", sh("dumpsys window displays | grep -m3 -E 'mStable|statusBars|navigationBars'")[:300])


def install(apk, pkg, grant=True):
    say("install", os.path.basename(apk), f"{os.path.getsize(apk) / 1e6:.0f} MB", adb("install", "-r", "-t", apk, timeout=300)[-200:])
    if grant:
        sh(f"pm grant {pkg} android.permission.POST_NOTIFICATIONS")
    say(sh(f"dumpsys package {pkg} | grep -E 'versionCode|versionName|lastUpdateTime' | head -3").replace("\n", " "))


def apk(name):
    folder = f"apks/apk-{name}"
    return next(os.path.join(folder, f) for f in sorted(os.listdir(folder)) if f.endswith(".apk"))


def look_round(prefix, pkg):
    """Every main page, the add window with the keyboard, and the back button."""
    section("pages")
    texts("home")
    for name in ("Money", "Ajo", "Tools"):
        tap(name, exact=True) or tap(name)
        shot(f"{prefix}_{name.lower()}")
    texts("tools")
    tap("Settings")
    shot(f"{prefix}_settings")
    swipe_up(500)
    shot(f"{prefix}_settings2")
    texts("settings")
    section("back button: Settings, Tools, Home, out")
    back(); shot(f"{prefix}_back1")
    back(); shot(f"{prefix}_back2")
    pid = sh(f"pidof {pkg}")
    back(2); shot(f"{prefix}_back3_out")
    say("on the screen after Back on Home:", front(), "| process before", pid, "after", sh(f"pidof {pkg}"))
    start(pkg, f"{prefix}_again", (1, 3, 8))
    section("the add window and the keyboard")
    _w, h, k = p.size()
    tap("Money")
    if not tap("Add income or expense") and not tap("Add", exact=True):
        tap_dp(206, 97, from_bottom=True)
    shot(f"{prefix}_add")
    texts("add")
    for d in "2500":
        tap(d, exact=True, after=0.4)
    shot(f"{prefix}_add_2500")
    type_note(prefix)
    section("swiped away in the list of open apps, then opened again")
    pid = sh(f"pidof {pkg}")
    key(187, 3); shot(f"{prefix}_recents")
    w, hh, _k = p.size()
    sh(f"input swipe {w // 2} {round(hh * 0.62)} {w // 2} {round(hh * 0.01)} 90"); wait(3)
    say("process before", pid, "after the swipe", sh(f"pidof {pkg}") or "gone")
    shot(f"{prefix}_swiped")
    start(pkg, f"{prefix}_after_swipe", (0.5, 1, 1.5, 2, 3, 4, 6, 9))


def alarms(pkg):
    out = sh(f"dumpsys alarm | grep -A4 '{pkg}' | grep -E 'RTC|origWhen|window|{pkg}/' | head -30")
    say("alarms:\n" + out[:2500])


def shade(name):
    sh("cmd statusbar expand-notifications"); wait(2)
    shot(name)
    t = texts("shade")
    return t


def update():
    prepare()
    section("the app you have now (Flet 0.83)")
    install(apk("old"), PERSONAL)
    sh(f"cmd notification allow_listener {PERSONAL}/{PERSONAL}.NotificationCaptureService")
    sh(f"pm grant {PERSONAL} android.permission.READ_SMS")
    start(PERSONAL, "old_first", (5, 12))
    seed(PERSONAL, data(now_on_phone(), dict(BEFORE, motion_effects="off")))
    start(PERSONAL, "old_home", (4, 9, 15))
    texts("old home")
    logs("old")
    guarded(lambda: speed(PERSONAL, "old"))
    guarded(lambda: advert(PERSONAL, "old"))
    say("space used:", sh(f"du -sk /data/data/{PERSONAL}/files /data/data/{PERSONAL}/files/flet/* /data/data/{PERSONAL}/app_flutter").replace("\n", " | "))
    section("the new one, installed over it")
    before = saved(PERSONAL, "money_transactions_1")
    sh(f"am force-stop {PERSONAL}")
    install(apk("new"), PERSONAL, grant=False)
    say("listener still allowed:", sh("cmd notification list_listeners 2>/dev/null; settings get secure enabled_notification_listeners")[-300:])
    start(PERSONAL, "new_first", (0.5, 1, 1.5, 2, 3, 4, 5, 6, 9, 14))
    logs("new_first")
    after = saved(PERSONAL, "money_transactions_1")
    say("records kept:", before is not None and before == after, "|", len(json.loads(after or "[]")), "entries")
    texts("first screen")
    tap("Got it", after=2.5); shot("new_reminders"); texts("reminders"); tap("OK", exact=True, after=3); shot("new_ask"); tap("Yes, ask me", after=3); shot("new_home")
    say("asked the phone for:", saved(PERSONAL, "phone_alarms"))
    alarms(PERSONAL)
    guarded(lambda: look_round("new", PERSONAL))
    logs("new_pages")
    guarded(reminders)
    logs("reminders")
    guarded(bank_alert)
    logs("bank")
    guarded(lambda: speed(PERSONAL, "new"))
    say("space used:", sh(f"du -sk /data/data/{PERSONAL}/files /data/data/{PERSONAL}/files/flet/* /data/data/{PERSONAL}/app_flutter").replace("\n", " | "))
    guarded(lambda: advert(PERSONAL, "new"))
    guarded(lambda: rebuilt(PERSONAL, "new"))
    guarded(lambda: other_app("play", PLAY))
    guarded(lambda: advert(PLAY, "play"))
    guarded(lambda: rebuilt(PLAY, "play"))
    guarded(shapes)
    guarded(finger)
    logs("finger")
    guarded(dark)
    guarded(lambda: draw(PERSONAL, "new"))
    guarded(reboot)
    logs("reboot")
    guarded(lambda: new_user(PERSONAL))


def moving_up():
    """From the last build to the next one: the weather of a town stays, a second place can be added, and what somebody owns is still there."""
    import datetime
    here = os.path.dirname(os.path.abspath(__file__)); sys.path.append(os.path.join(here, "live"))
    import fake_weather, towns, weather
    prepare(); pkg = PERSONAL; section("the last build, with the weather of one town"); install(apk("old"), pkg); now = now_on_phone().replace(tzinfo=datetime.timezone(datetime.timedelta(hours=1))).timestamp()
    place = towns.to_keep(towns.find("festac", "NG")[0]); real = weather.town(place); k = weather.read(fake_weather.made_up(now, rule=lambda h: ("fair", 0.0) if h - now // 3600 < 5 else ("rain", 1.5), humid=60.0), now); k.update(next=int(now + 500 * 3600), of=f"{real['lat']},{real['lon']}")
    seed(pkg, data(now_on_phone(), dict(motion_effects="off", whats_new_seen="2.2", reminders_shown_on=str(now_on_phone().date()), notify_asked="1", weather_town=json.dumps(place), weather_now=json.dumps(k), weather_morning="on", weather_hot="on", debts=json.dumps([{"id": "b2", "kind": "i_owe", "person": "Cooperative", "amount": 150000, "note": "", "due": "", "payments": [], "created": "2026-12-01"}]), savings_goals="[]")))
    start(pkg, "old", (10,)); scroll_to("Festac", dp=220); shot("old_strip"); texts("the last build"); entries = saved(pkg, "money_transactions_1"); was = json.loads(saved(pkg, "weather_now") or "{}").get("asked"); sh(f"am force-stop {pkg}")
    section("the new one, installed over it"); install(apk("new"), pkg, grant=False); start(pkg, "new", (12,)); say("records kept:", entries is not None and entries == saved(pkg, "money_transactions_1")); scroll_to("Festac", dp=220); shot("new_strip"); texts("the new one")
    tap("Festac", after=5); shot("page"); texts("its page"); tap("Add a place", after=2.5); tap("Work", exact=True, after=2.5); shot("lga"); tap("Apapa", exact=True, after=7); shot("work"); texts("work")
    kept = json.loads(saved(pkg, "weather_now") or "{}"); say("places:", [(x["name"], x.get("state"), x["tag"]) for x in json.loads(saved(pkg, "weather_town") or "[]")], "| forecasts:", list(kept), "| the old forecast is still used:", kept.get(f"{real['lat']},{real['lon']}", {}).get("asked") == was)
    say("the notices of the morning:", {a: b for a, b in json.loads(saved(pkg, "phone_alarms") or "{}").items() if a.startswith("weather")}); tap("Home", exact=True, after=3); scroll_to("Work, Apapa", dp=220); shot("both"); texts("Home"); logs("moving_up")
    section("what I own, and trading, for somebody who comes from the last build"); tap("Tools", exact=True, after=2.5); tap("What I own", after=4); shot("own"); texts("what I own"); tap("Bank account", after=2.5) or tap("bank", after=2.5); shot("own_bank"); type_into(0, "1000000"); hide(); shot("own_typed"); tap("Save", exact=True, after=3); shot("own_sum"); texts("the sum")
    swipe_up(500); shot("own_low"); texts("below it"); tap("Type what I need", after=2.5) or tap("That is not right for me", after=2.5); shot("need"); type_into(0, "190000"); hide(); tap("Save", exact=True, after=3); shot("need_saved"); texts("with my own number"); tap("Tools", exact=True, after=2.5); scroll_to("Forex trading"); tap("Forex trading", after=3.5); shot("trading"); texts("trading"); logs("own")


def reminders():
    section("a reminder with the app closed")
    seed(PERSONAL, dict(data(now_on_phone(), {"motion_effects": "off", "whats_new_seen": "2.2", "reminders_shown_on": str(now_on_phone().date())}, todo_minutes=4)))
    start(PERSONAL, "rem_open", (6,))
    say("asked the phone for:", saved(PERSONAL, "phone_alarms"))
    alarms(PERSONAL)
    sh(f"cmd appops set {PERSONAL} SCHEDULE_EXACT_ALARM allow")
    say("may ring on the minute:", sh(f"cmd appops get {PERSONAL} SCHEDULE_EXACT_ALARM"))
    sh(f"am force-stop {PERSONAL}"); start(PERSONAL, "rem_open_exact", (12,))
    key(3, 2)
    say("process", sh(f"pidof {PERSONAL}")); sh(f"am kill {PERSONAL}"); wait(1)
    say("process after the phone closed it:", sh(f"pidof {PERSONAL}") or "gone")
    due = json.loads(saved(PERSONAL, "phone_alarms") or "{}").get("todo:d3")
    say("due", due, "now", now_on_phone())
    end = time.time() + 900
    rang = None
    while time.time() < end:
        if "DSTV" in sh("dumpsys notification --noredact | grep -E 'android.text='"):
            rang = now_on_phone(); say("RANG at", rang); break
        wait(10)
    if not rang:
        say("did not ring within 15 minutes")
    shot("rem_status_bar")
    t = shade("rem_shade")
    say("process now:", sh(f"pidof {PERSONAL}") or "gone")
    if any("Done" in x for x in t) or rang:
        tap("Done", exact=True, after=3) or tap("Done", after=3)
    shot("rem_after_done")
    sh("cmd statusbar collapse")
    start(PERSONAL, "rem_reopened", (3, 8))
    for _ in range(10):
        if '"id": "d3", "text": "DSTV subscription", "amount": 12500, "done": true' in (saved(PERSONAL, "month_todos") or ""):
            break
        wait(2)
    say("to-do now:", [(x["text"], x["done"], x.get("notified")) for x in json.loads(saved(PERSONAL, "month_todos") or "[]")])
    section("a tap on a reminder opens the right page")
    tap("Tools"); tap("Settings"); swipe_up(500); shot("rem_settings"); texts("settings")
    if tap("Try a reminder", after=2):
        shot("rem_try")
        tap("OK", exact=True) or tap("Got it") or tap("Close")
        key(3, 1); sh(f"am kill {PERSONAL}")
        for _ in range(12):
            wait(10)
            if "It works" in sh("dumpsys notification --noredact | grep -E 'android.title='"):
                break
        shade("rem_try_shade")
        tap("It works", after=8)
        shot("rem_try_opened")
        say("on the screen:", front())


def bank_alert():
    section("a bank alert")
    sh(f"am kill {PERSONAL}")
    sh("cmd statusbar collapse")
    start(PERSONAL, "bank_before", (6,))
    count = len(json.loads(saved(PERSONAL, "money_transactions_1") or "[]"))
    say("in the background; listener process:", sh("ps -A | grep naira"))
    key(3)
    say(adb("emu", "sms", "send", "UBA", "Txn:DR Ac:2XX..26X Amt:NGN 5,000.00 Des:POS Trf ADA KITCHEN Date:" + now_on_phone().strftime("%d-%m-%Y %H:%M") + " Bal:NGN 41,200.00"))
    wait(8)
    say("notifications:", sh("dumpsys notification --noredact | grep -E 'android.title|android.text' | head -8"))
    say("inbox:", sh(f"cat /sdcard/Android/data/{PERSONAL}/files/notification_inbox.jsonl")[-600:])
    start(PERSONAL, "bank_after", (3, 9, 16))
    now_n = json.loads(saved(PERSONAL, "money_transactions_1") or "[]")
    say("entries before", count, "after", len(now_n), now_n[0] if now_n else "")


def finger():
    section("fingerprint")
    say(sh("locksettings set-pin 1111"))
    sh("am start -a android.settings.FINGERPRINT_ENROLL"); wait(4)
    for _ in range(14):
        t = " ".join(texts("enrol")).lower()
        shot("enrol")
        if "pin" in t and ("enter" in t or "re-enter" in t or "confirm" in t):
            sh("input text 1111"); key(66, 3)
        elif find("I agree"):
            tap("I agree", after=3)
        elif find("More"):
            tap("More", after=2)
        elif find("Next", exact=True):
            tap("Next", exact=True, after=2)
        elif "touch the sensor" in t or "lift" in t or "sensor" in t or "keep" in t:
            for _i in range(3):
                adb("emu", "finger", "touch", "1"); wait(0.8); adb("emu", "finger", "remove"); wait(0.6)
        elif find("Done", exact=True):
            tap("Done", exact=True); break
        else:
            wait(2)
    say("fingers on the phone:", sh("dumpsys fingerprint | grep -E 'count|enroll' | head -5"))
    seed(PERSONAL, data(now_on_phone(), {"motion_effects": "off", "whats_new_seen": "2.2", "reminders_shown_on": str(now_on_phone().date()),
                                         "app_pin_hash": "9c9e79dd0195bf47d74212e8d8edd1b8c847236e8a5df009f390f05ee5cc1c4f", "app_pin_salt": "abcd", "app_pin_recovery": "70adbc25d0a484eca45648a7855a946c993c2ec4729a68dda6c35cd1695569e9", "fingerprint_unlock": "on"}))
    start(PERSONAL, "lock", (4, 7, 10))
    texts("locked")
    adb("emu", "finger", "touch", "1"); wait(1); adb("emu", "finger", "remove"); wait(3)
    shot("lock_after_finger"); texts("after the finger")
    sh("locksettings clear --old 1111")


def other_app(name, pkg):
    """The other build on the same phone, to compare fairly."""
    install(apk(name), pkg)
    start(pkg, f"{name}_other", (9,))
    seed(pkg, data(now_on_phone(), {"motion_effects": "off", "whats_new_seen": "2.2", "reminders_shown_on": str(now_on_phone().date())}))
    speed(pkg, name)
    key(3, 1)
    w, h, _k = p.size()
    sh(f"input swipe {w // 2} {round(h * .75)} {w // 2} {round(h * .15)} 250"); wait(2)
    shot(f"{name}_icons")
    key(3, 1)


def shapes():
    section("three phone buttons, then on its side")
    sh("cmd overlay enable com.android.internal.systemui.navbar.threebutton"); wait(4)
    start(PERSONAL, "three_buttons", (9,))
    tap("Add income or expense"); shot("three_buttons_add")
    type_note("three_buttons")
    back(); back()
    sh("cmd overlay enable com.android.internal.systemui.navbar.gestural"); wait(4)
    sh("settings put system accelerometer_rotation 0; settings put system user_rotation 1"); wait(4)
    shot("side_home"); tap("Add income or expense"); shot("side_add"); back()
    sh("settings put system user_rotation 0"); wait(3); shot("upright_again")


def gestures_on():
    """True when the phone has the thin line at the bottom, False with three buttons."""
    import re
    t = sh("dumpsys window displays")
    _w, h, k = p.size()
    m = re.findall(r"type=navigationBars frame=\[\d+,(\d+)\]\[\d+,(\d+)\]", t)
    if m:
        return (int(m[0][1]) - int(m[0][0])) / k < 40
    m = re.findall(r"mStable=\[\d+,\d+\]\[\d+,(\d+)\]", t)
    return bool(m) and (h - int(m[0])) / k < 40


def rebuilt(pkg, name):
    """Changing the way of navigating (like a new wallpaper on newer phones) makes Android build the app's screen anew."""
    section(f"Android builds the screen anew: {name}")
    other, usual = ("threebutton", "gestural") if gestures_on() else ("gestural", "threebutton")
    start(pkg, f"{name}_rebuild_before", (9,))
    pid = sh(f"pidof {pkg}")
    sh(f"cmd overlay enable com.android.internal.systemui.navbar.{other}")
    t = time.time()
    for s in (2, 5, 8, 14):
        time.sleep(max(0, t + s - time.time())); shot(f"{name}_rebuilt_{s}s")
    say("process before", pid, "after", sh(f"pidof {pkg}") or "gone", "| on the screen:", front())
    tap("Money", exact=True); shot(f"{name}_rebuilt_money")
    key(3, 2)
    sh(f"cmd overlay enable com.android.internal.systemui.navbar.{usual}"); wait(4)
    start(pkg, f"{name}_rebuilt_behind", (3, 6, 10))
    say("process", sh(f"pidof {pkg}") or "gone", "| on the screen:", front())
    say(sh("dumpsys activity recents | grep -E 'Recent #' | grep -c naira"), "entry in the list of open apps")
    logs(f"{name}_rebuilt")


def small_phone():
    section("a small phone")
    sh("wm size 720x1280; wm density 320"); wait(4)
    start(PLAY, "small", (9,))
    tap("Money", exact=True); shot("small_money")
    tap("Add income or expense"); shot("small_add")
    type_note("small")
    sh("wm size reset; wm density reset"); wait(3)


def type_note(prefix):
    """The note box is the row under the category buttons."""
    f = find("Food", True) or find("Food")
    if f:
        _w, _h, k = p.size()
        sh(f"input tap {round(200 * k)} {round(f[1][1] + 50 * k)}"); wait(2.5)
    sh("input text 'bus%sto%swork'"); wait(1.5)
    shot(f"{prefix}_keyboard")
    back(1.5); shot(f"{prefix}_keyboard_closed")
    tap("Save expense"); wait(1); shot(f"{prefix}_saved")


def dark():
    section("galaxy mode")
    seed(PERSONAL, data(now_on_phone(), {"motion_effects": "on", "theme_override": "dark", "whats_new_seen": "2.2", "reminders_shown_on": str(now_on_phone().date())}))
    start(PERSONAL, "galaxy", (6, 9))
    tap("Money"); shot("galaxy_money")


def is_home(im, name):
    """Home shows the round gold + in the middle of the bottom bar."""
    w, h = im.size
    part = im.crop((round(w * .42), round(h * .72), round(w * .58), round(h * .93))).resize((60, 60))
    return sum(abs(x - 255) < 20 and abs(y - 213) < 20 and abs(z - 79) < 26 for x, y, z in part.getdata()) > 150


def phone_clock():
    """Seconds on the phone's own clock (Android 8 doesn't know the parts of a second)."""
    return float(sh("date +%s.%N").replace("N", "0"))


def speed(pkg=PERSONAL, name="", times=6):
    section(f"how long the app takes to open: {name}")
    import io
    from PIL import Image
    seen, sent = [], []
    for i in range(times):
        key(3, 1); sh(f"am force-stop {pkg}"); wait(4)  # (the home screen first: another app could look like ours)
        sh(f"rm -f /data/data/{pkg}/cache/console.log")
        t0 = phone_clock(); t = time.time()
        sh(f"am start -n {pkg}/.MainActivity")
        ready = None
        while time.time() - t < 40:
            try:
                im = Image.open(io.BytesIO(adb("exec-out", "screencap", "-p", binary=True, timeout=40))).convert("RGB")
            except Exception:
                continue
            if is_home(im, name):
                ready = time.time() - t
                if i == 0:
                    p.state["n"] += 1; im.resize((im.width // 3, im.height // 3)).save(f"{p.OUT}/{p.state['name']}_{p.state['n']:02d}_speed_{name}.jpg")
                break
        wait(1)
        marks = [l.split() for l in sh(f"cat /data/data/{pkg}/cache/console.log").splitlines() if l.startswith("NFH-MARK")]
        say(f"{name} opening {i + 1}: Home on the screen after {ready and round(ready, 1)} s |", ", ".join(f"{m[1]} {float(m[2]) - t0:.1f}" for m in marks))
        seen.append(ready or 40)
        sent += [float(m[2]) - t0 for m in marks if m[1] == "home-sent"]
    say(f"{name}: typical {sorted(seen)[len(seen) // 2]:.1f} s on the screen, {sorted(sent)[len(sent) // 2] if sent else 0:.1f} s sent |", sh(f"dumpsys meminfo {pkg} | grep -E 'TOTAL PSS|TOTAL:'"))


def reboot():
    section("after a restart of the phone")
    adb("reboot"); wait(20); adb("wait-for-device", timeout=240)
    for _ in range(60):
        if sh("getprop sys.boot_completed") == "1":
            break
        wait(3)
    adb("root"); wait(3); adb("wait-for-device"); wait(25)
    alarms(PERSONAL)
    sh("input keyevent 82")
    start(PERSONAL, "boot_open", (6, 12))


def play():
    prepare()
    section("the app that is on Google Play now")
    install(apk("oldplay"), PLAY)
    start(PLAY, "oldplay_first", (12,))
    seed(PLAY, data(now_on_phone(), dict(BEFORE, motion_effects="off")))
    start(PLAY, "oldplay_home", (12,))
    guarded(lambda: speed(PLAY, "oldplay"))
    guarded(lambda: advert(PLAY, "oldplay"))
    section("the update, installed over it")
    before = saved(PLAY, "money_transactions_1")
    sh(f"am force-stop {PLAY}")
    install(apk("play"), PLAY, grant=False)
    start(PLAY, "play_home", (0.5, 1, 1.5, 2, 3, 4, 5, 6, 10, 14))
    after = saved(PLAY, "money_transactions_1")
    say("records kept:", before is not None and before == after, "|", len(json.loads(after or "[]")), "entries")
    logs("play_first")
    texts("home")
    tap("Got it", after=2.5); shot("play_reminders"); tap("OK", exact=True, after=3); shot("play_ask"); tap("Yes, ask me", after=3); shot("play_home")
    guarded(lambda: look_round("play", PLAY))
    logs("play_pages")
    guarded(lambda: speed(PLAY, "play"))
    guarded(lambda: advert(PLAY, "play"))
    guarded(lambda: rebuilt(PLAY, "play"))
    if os.path.isdir("apks/apk-new"):
        guarded(lambda: other_app("new", PERSONAL))
    guarded(small_phone)
    guarded(share)
    guarded(version_line)
    guarded(lambda: draw(PLAY, "play"))
    guarded(play_reminder)
    logs("play_end")
    guarded(new_user)


def version_line():
    section("press and hold the version in Settings")
    start(PLAY, "version_open", (14,))
    tap("Tools", exact=True, after=2); swipe_up(900); tap("Settings", after=2.5); swipe_up(1400); swipe_up(1400); wait(1)
    at = find("Privacy policy"); say("privacy row", at and at[1:]); shot("version_line")
    x, y = (at[1][0], at[2][3]) if at else (540, 1800)
    for more in (40, 90, 140):
        sh(f"input swipe 540 {y + more} 540 {y + more} 900"); wait(0.8)
        if find("Adverts"):
            break
    shot("version_held"); say("told:", [t for t in texts("version") if "dvert" in t])


def advert(pkg, name, times=4):
    """When is the advert asked for, and when is it there?"""
    section(f"adverts: {name}")
    waits = []
    for i in range(times):
        key(3, 1); sh(f"am force-stop {pkg}"); wait(3); sh(f"rm -f /data/data/{pkg}/cache/console.log")
        t0 = phone_clock(); t = time.time()
        sh(f"am start -n {pkg}/.MainActivity")
        while time.time() - t < 60:
            wait(2)
            marks = {l.split()[1]: float(l.split()[2]) - t0 for l in sh(f"cat /data/data/{pkg}/cache/console.log").splitlines() if l.startswith("NFH-MARK")}
            if "advert-loaded" in marks or "advert-error" in marks:
                break
        say(f"{name} advert {i + 1}:", ", ".join(f"{k} {v:.1f}" for k, v in marks.items() if k in ("home-sent", "advert-wanted", "advert-loaded", "advert-error")) or "nothing")
        if "advert-loaded" in marks:
            waits.append(marks["advert-loaded"] - marks["advert-wanted"])
        if i == 0:
            wait(1); shot(f"{name}_advert")
    say(f"{name}: {len(waits)} of {times} adverts came, waiting", " ".join(f"{w:.1f}" for w in waits), "s")


def agree(country="", after=2.5):
    """The terms, then the country (the emulator's network is American)."""
    for _ in range(12):
        if find("I agree", exact=True):
            break
        wait(1.5)
    tap("I agree", exact=True, after=2)
    if country:
        tap("Search a country", after=1.2); sh(f"input text '{country}'"); wait(1.5); back(1.2)
    tap("Continue with", after=after)


def new_user(pkg=PLAY):
    section("a new user")
    sh(f"pm clear {pkg}")
    start(pkg, "first", (0.5, 1, 2, 3, 4, 5, 6, 8, 12))
    texts("first")
    agree(); shot("first_tour")
    tap("Next", exact=True); shot("first_tour2")
    tap("Skip", exact=True, after=4); shot("first_home"); texts("first home")
    sh("input text 'Ada'"); wait(1); shot("first_name")
    tap("Save", exact=True, after=2); shot("first_named")
    logs("first")


def draw(pkg, prefix):
    """The live Ajo draw, with its sounds (they are loaded only when a draw is near)."""
    section(f"a live Ajo draw: {prefix}")
    today = str(now_on_phone().date())
    group = {"id": "1798016726342", "name": "Street Ajo", "members": ["Ada", "Bola", "Chidi", "Dayo"], "contribution_amount": 5000.0, "order": [], "current_round": 1,
             "payments": {}, "history": [], "rules": "", "is_admin": True, "updated_at": f"{today}T07:05:41", "every": "week", "pending_due_date": today}
    seed(pkg, data(now_on_phone(), {"motion_effects": "off", "whats_new_seen": "2.2", "reminders_shown_on": today, "ajo_groups": json.dumps([group]), "active_ajo_group_id": group["id"]}))
    start(pkg, f"{prefix}_draw_open", (8,))
    uid = sh(f"stat -c %u /data/data/{pkg}")

    def sounds(when):
        own = [l.strip()[:150] for l in sh("dumpsys audio | grep 'AudioPlaybackConfiguration'").splitlines() if f"/{uid} " in l or f"u/pid:{uid}" in l]
        say(f"players {when}: {len(own)}, playing {sum('state:started' in l for l in own)}", own[:2])
    sounds("at Home")
    tap("Ajo", exact=True); swipe_up(500)
    tap("Draw the order live", after=2); shot(f"{prefix}_draw_review")
    tap("Looks good, continue", after=1.5); shot(f"{prefix}_draw_who"); tap("Only this phone", after=1.5)
    tap("I'm ready, start the draw", after=3)
    sounds("during the draw"); shot(f"{prefix}_draw_now")
    for _ in range(12):
        wait(4)
        if find("Done", exact=True):
            break
    shot(f"{prefix}_draw_end"); sounds("at the end")
    tap("Done", exact=True, after=2); shot(f"{prefix}_draw_done"); texts("after the draw")
    logs(f"{prefix}_draw")


def share():
    section("sharing a picture")
    seed(PLAY, data(now_on_phone(), {"motion_effects": "off", "whats_new_seen": "2.2", "reminders_shown_on": str(now_on_phone().date())}))
    start(PLAY, "share_open", (6,))
    tap("Tools"); tap("My 2026", after=3); shot("year")
    swipe_up(500); tap("Share the picture", after=3); shot("year_share")
    tap("Share", exact=True, after=5); shot("year_sheet"); texts("sheet")
    back(1); back(1); back(1)
    tap("Tools"); tap("Export to Excel", after=5); shot("excel"); texts("excel")
    back(1)


def play_reminder():
    section("a to-do reminder while the app is in the background")
    seed(PLAY, data(now_on_phone(), {"motion_effects": "off", "whats_new_seen": "2.2", "reminders_shown_on": str(now_on_phone().date())}, todo_minutes=3))
    start(PLAY, "prem_open", (6,))
    back(2)
    say("on the screen:", front(), "| process", sh(f"pidof {PLAY}"))
    end = time.time() + 330
    while time.time() < end:
        if "DSTV" in sh("dumpsys notification --noredact | grep -E 'android.text='"):
            say("RANG at", now_on_phone()); break
        wait(8)
    shade("prem_shade")
    sh("cmd statusbar collapse")


def trouble_run():
    """The hang after being minimized, the Bank alerts error and the lag while scrolling: before and after."""
    import trouble as t
    prepare()
    sh("wm size 540x1200; wm density 210"); wait(3)
    guarded(t.many_sms)
    here = [n for n in ("new", "fixed", "play", "fixedplay", "fixedlist") if os.path.isdir(f"apks/apk-{n}")]
    say("builds", here)
    for name in here:
        pkg = PLAY if "play" in name else PERSONAL
        section(f"######## {name}")
        sh(f"pm uninstall {PERSONAL}; pm uninstall {PLAY}")
        install(apk(name), pkg)
        if pkg == PERSONAL:
            sh(f"pm grant {pkg} android.permission.READ_SMS; cmd notification allow_listener {pkg}/{pkg}.NotificationCaptureService")
        start(pkg, f"{name}_first", (12,))
        guarded(lambda: t.smooth(pkg, name))
        if name == "fixedlist":
            continue
        guarded(lambda: t.away(pkg, name))
        if pkg == PERSONAL:
            guarded(lambda: t.odd_alerts(pkg, name))
        guarded(lambda: t.python_busy(pkg, name))
        guarded(lambda: t.look_back(pkg, name))
        logs(f"{name}_end")


def office_run():
    import office as o
    prepare()
    guarded(o.put_files)
    for name, pkg in (("old", PERSONAL), ("new", PERSONAL), ("play", PLAY)):
        if not os.path.isdir(f"apks/apk-{name}") or (what == "office_play") != (name == "play"):
            continue
        install(apk(name), pkg)
        if name == "old":
            sh(f"pm grant {pkg} android.permission.READ_SMS"); start(pkg, "old_first", (12,))
            guarded(lambda: o.night_speed(pkg, name), "old_night_speed")
            continue
        if pkg == PERSONAL:
            sh(f"pm grant {pkg} android.permission.READ_SMS; cmd notification allow_listener {pkg}/{pkg}.NotificationCaptureService")
        start(pkg, f"{name}_first", (12,))
        seed(pkg, o.base())
        start(pkg, f"{name}_home", (8,))
        guarded(lambda: o.open_with(pkg, name), "open_with"); logs(f"{name}_open")
        guarded(lambda: o.in_background(pkg, name), "in_background"); logs(f"{name}_background")
        guarded(lambda: o.pdf(pkg, name), "pdf"); logs(f"{name}_pdf")
        guarded(lambda: o.picker(pkg, name), "picker"); logs(f"{name}_picker")
        guarded(lambda: o.in_front(pkg, name), "in_front"); logs(f"{name}_front")
        if pkg == PERSONAL:
            guarded(lambda: o.debts(pkg, name), "debts"); logs(f"{name}_debts")
        guarded(lambda: o.night(pkg, name), "night"); logs(f"{name}_night")
        guarded(lambda: o.night_speed(pkg, name), "night_speed"); logs(f"{name}_speed")


def picker_run():
    """Only typing with Enter, and the phone's own file chooser."""
    import office as o
    prepare()
    guarded(o.put_files)
    for name, pkg in (("new", PERSONAL), ("play", PLAY)):
        if not os.path.isdir(f"apks/apk-{name}"):
            continue
        install(apk(name), pkg)
        start(pkg, f"{name}_first", (12,))
        seed(pkg, o.base())
        start(pkg, f"{name}_home", (8,))
        guarded(lambda: o.forgetful(pkg, name), "forgetful"); logs(f"{name}_forgetful")


def show_run():
    """Two fingers in files, the new live draw, group files and WhatsApp."""
    import office as o
    import show as v
    prepare()
    guarded(o.put_files)
    name, pkg = ("play", PLAY) if what == "show_play" else ("new", PERSONAL)
    install(apk(name), pkg)
    if pkg == PERSONAL:
        sh(f"pm grant {pkg} android.permission.READ_SMS; cmd notification allow_listener {pkg}/{pkg}.NotificationCaptureService")
    start(pkg, f"{name}_first", (12,))
    guarded(lambda: v.months(pkg, name), "months"); logs(f"{name}_months")
    guarded(lambda: v.zoom(pkg, name), "zoom"); logs(f"{name}_zoom")
    guarded(lambda: v.draw(pkg, name, 8, "off"), "draw8")
    guarded(lambda: v.draw_moving(pkg, name), "moving"); logs(f"{name}_moving")
    guarded(lambda: v.draw(pkg, name, 20, "off"), "draw20")
    guarded(lambda: v.agreed(pkg, name), "agreed"); logs(f"{name}_agreed")
    sh("settings put global transition_animation_scale 0")
    guarded(lambda: v.draw(pkg, name, 5, "on", "still"), "draw5"); guarded(lambda: v.still(pkg, name), "still"); logs(f"{name}_still")
    sh("settings put global transition_animation_scale 1")
    guarded(lambda: v.whatsapp(pkg, name), "whatsapp"); logs(f"{name}_whatsapp_end")


def rounds_run():
    """The step from round to round, a member who gets the new file, and the draw as before."""
    import show as v
    prepare()
    name, pkg = ("play", PLAY) if what == "rounds_play" else ("new", PERSONAL)
    install(apk(name), pkg)
    if pkg == PERSONAL:
        sh(f"pm grant {pkg} android.permission.READ_SMS; cmd notification allow_listener {pkg}/{pkg}.NotificationCaptureService")
    start(pkg, f"{name}_first", (12,))
    guarded(lambda: v.rounds(pkg, name), "rounds")
    guarded(lambda: v.next_file(pkg, name), "next_file")
    if pkg == PERSONAL:
        guarded(lambda: v.ajo_alert(pkg, name), "ajo_alert")
    guarded(lambda: v.draw(pkg, name, 8, "off"), "draw8"); logs(f"{name}_draw8_end")
    sh("settings put global transition_animation_scale 0")
    guarded(lambda: v.rounds_still(pkg, name), "rounds_still")
    sh("settings put global transition_animation_scale 1")
    if name == "play":
        guarded(lambda: v.months(pkg, name), "months"); logs(f"{name}_months")


def balance_run():
    """The balance that moves, and its regulator."""
    import show as v
    prepare()
    name, pkg = ("play", PLAY) if what == "balance_play" else ("new", PERSONAL)
    install(apk(name), pkg)
    start(pkg, f"{name}_first", (12,))
    guarded(lambda: v.balance(pkg, name), "balance")


def old_run():
    """Does the app open at all on an old phone?"""
    prepare()
    install(apk("play"), PLAY)
    adb("logcat", "-c")
    sh(f"am start -n {PLAY}/.MainActivity")
    for k in range(8):
        wait(4); shot(f"old_{k * 4 + 4}s"); say("process", sh(f"pidof {PLAY} || ps | grep {PLAY}"), "| on the screen:", front())
    guarded(lambda: texts("first"))
    raw = adb("logcat", "-d", "-v", "time")
    with open(f"{p.OUT}/old_logcat.txt", "w") as f:
        f.write("\n".join(l[:500] for l in raw.splitlines() if any(w in l for w in ("naira", "flutter", "flet", "python", "Python", "AndroidRuntime", "FATAL", "DEBUG", "linker", "art", "zygote"))))
    seed(PLAY, data(now_on_phone(), {"motion_effects": "off"}))
    sh(f"am force-stop {PLAY}"); sh(f"am start -n {PLAY}/.MainActivity"); wait(12); shot("old_home")
    guarded(lambda: look_round("old", PLAY))
    logs("old_end")


def play_alarms():
    """The Google Play version hands its reminders to the phone: they ring with the app closed."""
    import datetime
    prepare()
    install(apk("play"), PLAY)

    def ring_wait(word, due, seconds, part="text"):
        end = time.time() + seconds
        while time.time() < end:
            if word in sh(f"dumpsys notification --noredact | grep -E 'android.{part}='"):
                say(f"RANG: {word!r}, {(now_on_phone() - due).total_seconds():.0f} s after its time; process", sh(f"pidof {PLAY}") or "gone")
                return True
            wait(4)
        say(f"DID NOT RING: {word!r} within {seconds} s")
        return False

    def own_list():
        import html
        x = html.unescape(sh(f"cat /data/data/{PLAY}/shared_prefs/nfh_reminders.xml"))
        found = json.loads(x[x.index("{"):x.rindex("}") + 1]) if "{" in x else {}
        say("the phone's list:", [(datetime.datetime.fromtimestamp(v["when"] / 1000, datetime.timezone(datetime.timedelta(hours=1))).strftime("%d %b %H:%M"), v["title"], v["body"]) for v in sorted(found.values(), key=lambda v: v["when"])])
        return found

    def clocks():
        say("alarm clock:", sh(f"dumpsys alarm | grep -E '^ *(RTC_WAKEUP|RTC).*{PLAY}' | head -14"))

    def with_todos(*rows):
        now = now_on_phone()
        d = data(now, {"motion_effects": "off", "whats_new_seen": "2.2", "reminders_shown_on": str(now.date())})
        todos, times = json.loads(d["month_todos"]), {}
        for text, minutes in rows:
            due = (now + datetime.timedelta(minutes=minutes)).replace(second=0, microsecond=0)
            times[text] = due
            todos.append({"id": "t" + str(len(todos)), "text": text, "amount": 12500, "done": False, "month": f"{now:%Y-%m}", "created": f"{now:%Y-%m}-01", "due": due.isoformat(timespec="minutes"), "notified": False})
        d["month_todos"] = json.dumps(todos)
        seed(PLAY, d)
        return times

    def first():
        section("in the background, and with the app closed")
        due = with_todos(("DSTV subscription", 5), ("Airtime for Bola", 11), ("Buy diesel", 20))
        start(PLAY, "al_open", (6, 14))
        own_list(); clocks()
        tap("Tools"); tap("Settings", after=2.5); swipe_up(500); shot("al_settings"); texts("settings")
        if tap("Try a reminder", after=2):
            t = now_on_phone(); shot("al_try"); tap("OK", exact=True)
            key(3, 1)
            ring_wait("It works", t + datetime.timedelta(seconds=20), 200, "title")
            shade("al_try_shade"); sh("cmd statusbar collapse")
        key(3, 2)
        ring_wait("DSTV", due["DSTV subscription"], 700)
        shade("al_background_shade"); sh("cmd statusbar collapse")
        sh(f"am kill {PLAY}"); wait(2)
        say("process after the phone closed it:", sh(f"pidof {PLAY}") or "gone")
        if ring_wait("Airtime for Bola", due["Airtime for Bola"], 1100):
            shade("al_closed_shade")
            tap("Airtime for Bola", after=9); shot("al_tapped")
            say("on the screen after a tap on it:", front())
        sh("cmd statusbar collapse"); key(3, 1)
        own_list(); clocks()
        say("the screen goes off")
        sh("svc power stayon false; dumpsys battery unplug"); key(223, 1)
        ring_wait("Buy diesel", due["Buy diesel"], 1500)
        sh("dumpsys battery reset; svc power stayon true"); key(224, 1); sh("input keyevent 82"); shade("al_screen_off_shade"); sh("cmd statusbar collapse")

    def second():
        section("ticked, deleted: no reminder")
        due = with_todos(("Never mind this one", 4), ("Generator service", 5))
        start(PLAY, "al2_open", (8,)); own_list()
        tap("Never mind this one", after=3); shot("al2_ticked")
        have = own_list()
        say("the ticked one is off the list:", not any("Never mind" in v["body"] for v in have.values()))
        key(3, 1)
        ring_wait("Generator service", due["Generator service"], 700)
        say("the ticked one stayed silent:", "Never mind this one" not in sh("dumpsys notification --noredact | grep -E 'android.text='"))
        section("the app is opened after its time: once only")
        start(PLAY, "al2_again", (9,))
        shade("al2_shade"); sh("cmd statusbar collapse")
        say("to-dos:", [(x["text"], x["done"], x.get("notified")) for x in json.loads(saved(PLAY, "month_todos") or "[]")])

    def third():
        section("after a restart of the phone")
        due = with_todos(("Pay the landlord", 3), ("Collect the shoes", 12))
        start(PLAY, "al3_open", (10,)); own_list(); key(3, 1); clocks()
        adb("reboot"); wait(20); adb("wait-for-device", timeout=240)
        for _ in range(90):
            if sh("getprop sys.boot_completed") == "1":
                break
            wait(3)
        adb("root"); wait(3); adb("wait-for-device"); wait(20)
        sh("input keyevent 82"); say("the phone is on again at", now_on_phone(), "| process", sh(f"pidof {PLAY}") or "none")
        clocks()
        ring_wait("Pay the landlord", due["Pay the landlord"], 800)
        ring_wait("Collect the shoes", due["Collect the shoes"], 1100)
        shade("al3_shade"); sh("cmd statusbar collapse")
        start(PLAY, "al3_again", (4, 12)); say("on the screen:", front())

    guarded(first, "first"); logs("alarms1")
    guarded(second, "second"); logs("alarms2")
    guarded(third, "third"); logs("alarms3")


def ads_run():
    """Adverts: how often the app asks, and what happens when the first one doesn't come."""
    import re
    prepare()

    def asked(what):
        raw = adb("logcat", "-d", "-v", "time", binary=True, timeout=60).decode("utf-8", "replace")
        lines = [l for l in raw.splitlines() if re.search(r"[IWED]/Ads |BannerAd|FlutterAd|onAdFailed", l)]
        say(f"{what}: {sum('test device' in l for l in lines)} requests to Google, {sum('failed to load' in l.lower() for l in lines)} failed")
        for l in lines[:30]:
            say("   ", l[6:210])
        adb("logcat", "-c")

    def marks(since):
        return [(l.split()[1], round(float(l.split()[2]) - since, 1)) for l in sh(f"cat /data/data/{PLAY}/cache/console.log").splitlines()
                if l.startswith("NFH-MARK advert") and float(l.split()[2]) >= since]

    def net(on):
        w = "enable" if on else "disable"
        sh(f"svc wifi {w}; svc data {w}"); wait(3)
        say("internet:", "on" if on else "off", "|", sh("ping -c 1 -W 2 8.8.8.8 | tail -2 | head -1"))

    for name in ("play", "fixedplay"):
        if not os.path.isdir(f"apks/apk-{name}"):
            continue
        section(f"adverts, {name}")
        sh(f"pm uninstall {PLAY}"); install(apk(name), PLAY)
        start(PLAY, f"{name}_first", (4,))
        now = now_on_phone()
        seed(PLAY, data(now, {"motion_effects": "off", "whats_new_seen": "2.2", "reminders_shown_on": str(now.date())}))

        def online():
            adb("logcat", "-c"); t = phone_clock()
            start(PLAY, f"{name}_online", (12, 16))
            for p_ in ("Money", "Ajo", "Tools", "Home"):
                tap(p_, exact=True, after=1.5)
            wait(4); say("marks", marks(t)); asked("with internet, four pages")

        def offline_first():
            sh(f"am force-stop {PLAY}"); net(False)
            adb("logcat", "-c"); t = phone_clock()
            start(PLAY, f"{name}_offline", (12, 20)); say("marks", marks(t)); asked("without internet")
            net(True); t2 = phone_clock()
            for _ in range(20):
                wait(6)
                if any(k == "advert-loaded" for k, _v in marks(t2)):
                    break
            say("internet is back, nobody touches the phone; marks", marks(t2)); shot(f"{name}_back_online"); asked("internet back")
            if not any(k == "advert-loaded" for k, _v in marks(t2)):
                t3 = phone_clock()
                for p_ in ("Money", "Home"):
                    tap(p_, exact=True, after=2)
                wait(12); say("after opening another page; marks", marks(t3)); shot(f"{name}_other_page"); asked("another page")

        def stays():
            t = phone_clock(); shot(f"{name}_there"); net(False); wait(230); shot(f"{name}_no_newer"); say("four minutes without internet, with an advert on the screen; marks", marks(t)); asked("no newer advert")
            net(True); wait(5)

        def background():
            sh(f"am force-stop {PLAY}"); net(False); start(PLAY, f"{name}_bg", (14,)); key(3, 1); adb("logcat", "-c"); net(True); t = phone_clock(); wait(75)
            asked("75 s in the background with internet"); say("marks", marks(t))
            sh(f"am start -n {PLAY}/.MainActivity"); wait(14); say("back in the app; marks", marks(t)); shot(f"{name}_bg_back"); asked("back in the app")

        def held():
            tap("Tools", exact=True); tap("Settings", after=2.5); swipe_up(900); swipe_up(900); at = find("Naira Finance Hub 2.0")
            say("version line:", at)
            if at:
                x, y = at[1]
                sh(f"input swipe {x} {y} {x} {y} 900"); wait(1.2); shot(f"{name}_held"); texts("held")
        for step in (online, offline_first, stays, background, held):
            guarded(step, step.__name__)
        logs(f"{name}_end")


def tap_run():
    """The personal app: a tap on a reminder, with the app closed, in the background and with another app's page on top."""
    prepare()
    install(apk("new"), PERSONAL)
    start(PERSONAL, "first", (12,))
    now = now_on_phone()
    seed(PERSONAL, data(now, {"motion_effects": "off", "whats_new_seen": "2.2", "reminders_shown_on": str(now.date())}))
    sh(f"cmd appops set {PERSONAL} SCHEDULE_EXACT_ALARM allow")

    def screens():
        return sh(f"dumpsys activity activities | grep -E 'Hist ' | grep -c '{PERSONAL}/.*MainActivity'")

    def ask():
        tap("Tools", exact=True, after=2)
        for _ in range(4):
            if find("Settings", exact=False):
                break
            swipe_up(500)
        tap("Settings", after=2.5)
        for _ in range(4):
            if find("Try a reminder"):
                break
            swipe_up(500)
        ok = tap("Try a reminder", after=2)
        tap("OK", exact=True)
        return ok

    def rings_then_tap(name):
        for _ in range(20):
            wait(5)
            if "It works" in sh("dumpsys notification --noredact | grep -E 'android.title='"):
                break
        else:
            say(name, "did not ring"); return
        shade(f"{name}_shade"); tap("It works", after=9); shot(f"{name}_opened")
        say(f"{name}: on the screen", front(), "| our screens", screens(), "| process", sh(f"pidof {PERSONAL}")); texts(name)
        sh("cmd statusbar collapse")

    def closed():
        start(PERSONAL, "closed", (9,))
        if ask():
            key(3, 1); sh(f"am kill {PERSONAL}"); wait(1); say("process:", sh(f"pidof {PERSONAL}") or "gone"); rings_then_tap("closed")

    def background():
        start(PERSONAL, "background", (9,))
        if ask():
            key(3, 1); rings_then_tap("background")

    def list_on_top():
        import office as o
        guarded(o.put_files)
        start(PERSONAL, "ontop", (9,))
        if ask():
            tap("Tools", exact=True, after=2); find("Open a file") or tap("Office and PDF", after=2.5); tap("Open a file", after=4); shot("ontop_list"); say("on the screen:", front())
            rings_then_tap("ontop")
    for step in (closed, background, list_on_top):
        section(step.__name__); guarded(step, step.__name__); logs(step.__name__)


def newcomer_run():
    """A new user types a name: does the menu come back when the keyboard goes?"""
    prepare()
    install(apk("play"), PLAY)
    bad = 0
    for n, how in enumerate(("Save", "Save", "Not now", "Save", "Save", "Save")):
        section(f"new user {n + 1}, {how}")
        sh(f"pm clear {PLAY}"); sh(f"pm grant {PLAY} android.permission.POST_NOTIFICATIONS")
        sh(f"am start -n {PLAY}/.MainActivity"); wait(9)
        agree(after=1.2); tap("Skip", exact=True, after=2.5)
        if how == "Save":
            sh("input text 'Ada'"); wait(0.6)
        tap(how, exact=True, after=0.1)
        t = time.time(); seen = None
        while time.time() - t < 14:
            if find("Tools", exact=True):
                seen = round(time.time() - t, 1); break
            wait(0.4)
        shot(f"new{n + 1}_{seen or 'NO_MENU'}")
        say("the menu is there after", seen, "s" if seen else "- IT DID NOT COME BACK")
        bad += seen is None
        wait(6); shot(f"new{n + 1}_later")
        if seen is None:
            texts("what is there"); logs(f"new{n + 1}")
    say("without a menu:", bad, "of 6")


def row_run():
    """Tools > Update app and Settings > Rate the app. Works without root too (a phone with the real Play Store has none)."""
    prepare()
    say("Play Store on this phone:", sh("dumpsys package com.android.vending | grep -m1 versionName") or "none")
    for name, pkg in (("play", PLAY), ("new", PERSONAL)):
        if not os.path.isdir(f"apks/apk-{name}"):
            continue
        section(f"Update app: {name}")
        install(apk(name), pkg)
        sh(f"am start -n {pkg}/.MainActivity"); wait(12)
        agree(); tap("Skip", exact=True, after=3); tap("Not now", exact=True, after=2)
        adb("logcat", "-c")

        def row(page, label, tag):
            tap("Tools", exact=True, after=2)
            if page == "Settings":
                for _ in range(4):
                    if find("Settings") and find("Settings")[1][1] < p.size()[1] * .8:
                        break
                    swipe_up(500)
                tap("Settings", after=2.5)
            for _ in range(5):
                at = find(label)
                if at and at[1][1] < p.size()[1] * .82:
                    break
                swipe_up(500)
            shot(f"{name}_{tag}_row"); say("the row:", at and at[0].replace("\n", " / "))
            tap(label, after=7); shot(f"{name}_{tag}_opened"); say(f"{label}: on the screen now", front()); texts("there")
            back(3); say("after Back:", front()); shot(f"{name}_{tag}_back")
        guarded(lambda: row("Tools", "Update app", "update"), "update row")
        guarded(lambda: row("Settings", "Rate the app", "rate"), "rate row")
        logs(f"{name}_rows")
        sh(f"am force-stop {pkg}")


def frames(pkg, seconds, label):
    """How smooth the app is while nothing (or something) happens: the pictures of the screen per second."""
    notes_ = lambda: [l.split("NFH-", 1)[1] for l in sh("logcat -d -s flutter:I | grep NFH-", timeout=60).splitlines() if "NFH-" in l]
    have = len(notes_()); wait(seconds); lines = notes_()[have:]
    rows = [l.split() for l in lines if l.startswith("FRAMES")]
    stalls = [int(l.split()[1]) for l in lines if l.startswith("STALL")]
    middle = sorted(rows, key=lambda r: float(r[7]) if len(r) > 7 else 0)[len(rows) // 2] if rows else []
    say(f"{label}: {sum(int(r[1]) for r in rows) / max(1, seconds):.0f} pictures a second | one takes (ms, middle / 90 % / longest): build", "/".join(middle[3:6]), "paint", "/".join(middle[7:10]), "| stood still (ms):", stalls[:8])
    say(f"{label}: processor", sh(f"top -b -n 1 -d 1 | grep {pkg[:12]} | grep -v grep | head -2").replace("\n", " | ")[:200])


def habits_run():
    """The new name, the streak, the worlds, and the evening question with the app closed: a tap, and its button."""
    import datetime
    name, pkg = ("new", PERSONAL) if what == "habits_new" else ("play", PLAY)
    prepare()
    install(apk(name), pkg)
    if name == "new":
        sh(f"cmd appops set {pkg} SCHEDULE_EXACT_ALARM allow")

    def people(**more):
        return data(now_on_phone(), dict({"motion_effects": "off", "whats_new_seen": "2.2", "reminders_shown_on": str(now_on_phone().date())}, **more))

    def in_minutes(n):
        at = now_on_phone() + datetime.timedelta(minutes=n)
        return {"evening_question": json.dumps({"on": True, "hour": at.hour, "minute": at.minute})}, at.replace(second=0, microsecond=0)

    def alarm_list():
        say("handed to the phone:", (saved(pkg, "phone_alarms") or "")[:900])
        if name == "play":
            import html
            x = html.unescape(sh(f"cat /data/data/{PLAY}/shared_prefs/nfh_reminders.xml"))
            found = json.loads(x[x.index("{"):x.rindex("}") + 1]) if "{" in x else {}
            say("the phone's list:", [(k, v.get("title"), v.get("opens"), v.get("button")) for k, v in found.items()][:12])

    def rings(word, due, seconds=900):
        end = time.time() + seconds
        while time.time() < end:
            if word in sh("dumpsys notification --noredact | grep -E 'android.(title|text)='"):
                say(f"RANG: {word!r}, {(now_on_phone() - due).total_seconds():.0f} s after its time; process", sh(f"pidof {pkg}") or "gone")
                return True
            wait(4)
        say(f"DID NOT RING: {word!r} within {seconds} s"); return False

    def go_on_after_the_show():
        for n in range(9):
            shot(f"show_{n}"); wait(0.5)
        if not tap("Go on", exact=True, after=3, tries=3):
            w, h, k = p.size(); sh(f"input tap {round(w * .72)} {round(h - 66 * k)}"); wait(3)

    def update_window():
        section("after the update: what is new")
        seed(pkg, data(now_on_phone(), dict(BEFORE, whats_new_seen="2.0", reminders_shown_on=str(now_on_phone().date()))))
        start(pkg, "news", (5, 8, 12)); texts("news")
        tap("Got it", after=3) or tap_dp(290, 60, from_bottom=True); shot("ask"); texts("ask")
        tap("Yes, ask me", after=3); shot("home"); texts("home")
        say("saved: evening", saved(pkg, "evening_question"), "| worlds", saved(pkg, "worlds_found"))
        alarm_list(); alarms(pkg)
        frames(pkg, 10, "standard look, Home at rest")
        logs("news")

    def first_world():
        section("the first entry: the show")
        d = people(); d.update(money_transactions_1="[]", month_todos="[]", savings_goals="[]", ajo_groups="[]", category_budgets_1="{}", worlds_found="", evening_question="")
        seed(pkg, d); start(pkg, "empty", (9,)); texts("empty")
        tap("Add income or expense", after=2.5)
        for c in "2500":
            tap(c, exact=True, after=0.3)
        tap("Food", after=1); tap("Save expense", after=3.2)
        frames(pkg, 5, "the show")
        go_on_after_the_show(); shot("ask_first"); tap("Yes, ask me", after=3); shot("streak"); texts("streak")
        tap("Tools", exact=True, after=2); swipe_up(500); tap("My galaxy", after=4); shot("galaxy"); texts("galaxy"); frames(pkg, 6, "My galaxy")
        logs("show")

    def button_while_closed():
        section("the evening question with the app closed: its button")
        more, due = in_minutes(4)
        d = people(**more); d["money_transactions_1"] = json.dumps([t for t in json.loads(d["money_transactions_1"]) if t["date"] != str(now_on_phone().date())])
        seed(pkg, d); start(pkg, "evening", (9,)); alarm_list(); shot("evening_home")
        key(3, 2); sh(f"am kill {pkg}"); wait(1); say("process:", sh(f"pidof {pkg}") or "gone")
        if rings("Nothing today", due) or rings("spend", due, 5) or True:
            t = shade("evening_shade"); say("on the shade:", [x for x in t if "today" in x.lower() or "spen" in x.lower()])
            tap("Nothing today", after=4) or tap("Expand", after=2) and tap("Nothing today", after=4)
            shot("evening_after_button"); say("on the screen after the button:", front(), "| process", sh(f"pidof {pkg}") or "gone")
        sh("cmd statusbar collapse"); start(pkg, "evening_again", (4, 9)); wait(4)
        say("quiet days saved:", saved(pkg, "quiet_days")); texts("home after the button"); logs("evening_button")

    def tap_while_closed(kill=True):
        section("a tap on the evening question, " + ("app closed" if kill else "app in the background"))
        more, due = in_minutes(4)
        d = people(**more); d["money_transactions_1"] = json.dumps([t for t in json.loads(d["money_transactions_1"]) if t["date"] != str(now_on_phone().date())])
        seed(pkg, d); start(pkg, "tap", (9,)); key(3, 2)
        if kill:
            sh(f"am kill {pkg}"); wait(1); say("process:", sh(f"pidof {pkg}") or "gone")
        end = time.time() + 900
        while time.time() < end:
            now = sh(f"dumpsys notification --noredact | grep -A60 'pkg={pkg}' | grep -E 'android.title='")
            if now:
                say("RANG", now[:200].replace("\n", " | "), f"{(now_on_phone() - due).total_seconds():.0f} s after its time"); break
            wait(4)
        title = (re.findall(r"android.title=\w*\s*\(?([^)\n]*)", now) or ["?"])[0] if now else "?"
        shade(f"tap_shade_{'closed' if kill else 'background'}")
        tap(title[:24], after=9); shot(f"tap_opened_{'closed' if kill else 'background'}"); t = texts("after the tap")
        say("the + window is open:", any("Save expense" in x for x in t), "| on the screen", front()); logs("evening_tap")

    def done_while_closed():
        section("Done on a to-do, with the app closed")
        seed(pkg, dict(data(now_on_phone(), {"motion_effects": "off", "whats_new_seen": "2.2", "reminders_shown_on": str(now_on_phone().date())}, todo_minutes=4)))
        start(pkg, "todo", (9,)); key(3, 2); sh(f"am kill {pkg}"); wait(1)
        if rings("DSTV", now_on_phone()):
            shade("todo_shade"); tap("Done", exact=True, after=4) or tap("Done", after=4); shot("todo_after"); say("on the screen after Done:", front())
        sh("cmd statusbar collapse"); start(pkg, "todo_again", (4, 9)); wait(4)
        say("to-do now:", [(x["text"], x["done"]) for x in json.loads(saved(pkg, "month_todos") or "[]")]); logs("todo_done")

    def opening():
        for label, more in (("bright, nothing moves", {"theme_override": "light", "motion_effects": "off"}), ("standard look, all moves", {"motion_effects": ""})):
            seed(pkg, people(**more)); start(pkg, "look", (9,)); frames(pkg, 8, f"{label}: Home at rest"); speed(pkg, label)
    for step in (update_window, first_world, button_while_closed, tap_while_closed, lambda: tap_while_closed(False), done_while_closed, opening):
        guarded(step, getattr(step, "__name__", "step").strip("<>"))


def widget_run():
    """The widget on the phone's own screen: put there from the app, the right words, a tap on it and on its +, and a new day."""
    import datetime
    name, pkg = ("new", PERSONAL) if what == "widget_new" else ("play", PLAY)
    prepare()
    install(apk(name), pkg)

    def rates_of_today():
        now = now_on_phone(); day, before = str(now.date()), str(now.date() - datetime.timedelta(days=1))
        today = {"USD": 1, "NGN": 1393.86, "EUR": 0.9376, "GBP": 0.7833, "XOF": 615.03, "CNY": 7.01, "AED": 3.6725, "CAD": 1.392, "ZAR": 18.4, "GHS": 11.5, "KES": 129.2}
        return {"rates_now": json.dumps({"day": day, "next": int(now.timestamp()) + 86400, "by": 2, "rates": today}), "rates_days": json.dumps({before: {"USD": 1, "NGN": 1390.94, "EUR": 0.9350, "GBP": 0.7817, "XOF": 612}, day: today})}

    def people(**more):
        return data(now_on_phone(), dict({"motion_effects": "off", "whats_new_seen": "2.2", "reminders_shown_on": str(now_on_phone().date()), **rates_of_today()}, **more))

    def richer(d, amount=250000):  # so that something is left this month
        t = json.loads(d["money_transactions_1"]); today = str(now_on_phone().date())
        t.insert(0, {"type": "income", "category": "Business", "amount": float(amount), "charge": 0.0, "note": "Sales", "date": today, "time": "00:01"})
        return dict(d, money_transactions_1=json.dumps(t))

    def words(label):
        seen = texts(label)
        say(label, "| the widget says:", [t for t in seen if any(w in t for w in ("Safe to spend", "in a row", "streak", "month", "plans", "came in", "₦", "Tap +", "written down", "Open the app", "left", "USD", "EUR", "%", "no change", "collects", "in ", "tomorrow", "worlds", "owes", "back", "payment", "reminder", "due"))])
        return seen

    def note():
        import html
        x = html.unescape(sh(f"cat /data/data/{pkg}/shared_prefs/nfh_widget.xml")); say("its note:", x[x.find("{"):x.rfind("}") + 1])

    second = {"page": False}

    def pin():
        section("put on the screen from the app")
        seed(pkg, richer(people())); start(pkg, "w_app", (10,)); note(); shot("w_home")
        tap("Tools", exact=True, after=2)
        for _ in range(4):
            at = find("on your phone's own screen")
            if at and at[1][1] < p.size()[1] * .8:
                break
            swipe_up(400)
        shot("w_row"); tap("on your phone's own screen", after=4); shot("w_asked"); texts("the phone asks")
        for label in ("ADD AUTOMATICALLY", "Add automatically", "Add to home screen", "Add to Home screen", "Add"):  # (on Android 9 "Add to home screen" is the title)
            if find(label, exact=True):
                tap(label, exact=True, after=3); break
        shot("w_added"); key(3, 3); shot("w_screen"); words("on the phone's screen")

        say("widgets:", sh(f"dumpsys appwidget | grep -A3 'MoneyWidget' | head -14"))
        if not find("Safe to spend"):
            second["page"] = True
            w, h, _k = p.size(); sh(f"input swipe {round(w * .9)} {h // 2} {round(w * .1)} {h // 2} 250"); wait(2); shot("w_screen2"); words("on the next page")

    def there():
        """Back to the page of the launcher that has the widget."""
        key(3, 2)
        if not find("Add income or expense"):
            w, h, _k = p.size(); sh(f"input swipe {round(w * .9)} {h // 2} {round(w * .1)} {h // 2} 250"); wait(2)

    def taps():
        section("a tap on the +, with the app closed")
        sh(f"am kill {pkg}"); there(); say("process:", sh(f"pidof {pkg}") or "gone")
        tap("Add income or expense", after=11); shot("w_plus"); t = texts("after the +")
        say("the + window is open:", any("Save expense" in x for x in t), "| on the screen", front())
        for d in "7000":
            tap(d, exact=True, after=0.3)
        tap("Food", after=0.8); tap("Save expense", after=4); note(); there(); shot("w_after_entry"); words("after an entry of 7,000")
        section("a tap on the widget, with the app in the background on another page")
        start(pkg, "w_other", (6,)); tap("Money", exact=True, after=2); there(); tap("Safe to spend", after=5); shot("w_tapped"); texts("after the tap")
        section("a tap on the rates, on the Ajo, and on the worlds")
        for words_there, sign in (("1 USD", "rates"), ("collects", "ajo"), ("of 22 worlds", "worlds")):
            there()
            if find(words_there):
                tap(words_there, after=5); shot("w_tap_" + sign); texts("after a tap on " + sign)
            else:
                say("NOT on the widget:", words_there)
        section("the + while the app is in the background")
        there(); tap("Add income or expense", after=4); shot("w_plus2"); t = texts("after the +"); say("the + window is open:", any("Save expense" in x for x in t)); back(1.5)

    def changes():
        section("hidden amounts, no entries, a new day, a new month")
        for label, d in (("hidden", dict(richer(people()), hide_amounts="1")), ("locked", dict(richer(people()), app_pin_hash="x")), ("over", people()), ("nothing yet", dict(people(), money_transactions_1="[]", quiet_days="[]")), ("euro", dict(richer(people()), country="DE")), ("cfa", dict(richer(people(), 98765432), country="CM"))):
            seed(pkg, d); start(pkg, "w_state", (9,)); wait(3); there(); shot("w_" + label.replace(" ", "_")); words(label)
        seed(pkg, richer(people())); start(pkg, "w_day", (9,)); wait(3); there(); words("today"); note()
        now = now_on_phone()
        sh((now.replace(hour=23, minute=59, second=30)).strftime("date %m%d%H%M%Y.%S")); wait(3); say("its alarm:", sh(f"dumpsys alarm | grep -A3 'nfh.NEW_DAY' | head -8").replace("\n", " | ")[:400]); wait(75); say("the phone's time:", now_on_phone()); words("the next day"); shot("w_next_day")
        sh("date 010200052027.00"); wait(6); words("the next month, after the clock was set"); sh(f"am broadcast -a nfh.NEW_DAY -n {pkg}/{pkg}.MoneyWidget"); wait(4); words("the next month"); shot("w_next_month")
        sh(now.strftime("date %m%d%H%M%Y.%S"))

    def moving():
        section("the galaxy moves"); seed(pkg, dict(richer(people()), motion_effects="on")); start(pkg, "w_moving_app", (12,)); key(3, 2); w, h, _k = p.size()
        if second["page"]:
            sh(f"input swipe {round(w * .9)} {h // 2} {round(w * .1)} {h // 2} 250"); wait(1.5)
        for k in range(5):
            shot(f"w_moves_{k}"); wait(1.7)
        say(sh("top -b -n 3 -d 2 | grep -E 'launcher|surfaceflinger|system_server' | head -9"))

    def larger():
        section("on a phone with large letters")
        sh("settings put system font_scale 1.5"); wait(6); there(); shot("w_large_letters"); words("large letters")
        sh(f"am broadcast -a nfh.NEW_DAY -n {pkg}/{pkg}.MoneyWidget"); wait(5); shot("w_large_painted"); words("large letters, painted again"); sh("settings put system font_scale 1.0"); wait(3)
    def small():
        """The widget in one row (as from an older version): the app says so, and offers the large one."""
        import re as _re
        section("the small size"); seed(pkg, richer(people())); start(pkg, "w_still", (8,)); there(); at = find("Safe to spend"); w, h, k = p.size()
        box = next((b for t, _c, b in p.nodes() if t == "Safe to spend"), None) or (at[2] if at else None); say("the widget stands at", box)
        if not box:
            return
        x, y = (box[0] + box[2]) // 2, (box[1] + box[3]) // 2; sh(f"input swipe {x} {y} {x} {y} 1100"); wait(1.5); shot("w_frame")
        sh(f"input swipe {x} {box[3]} {x} {box[1] + round(70 * k)} 1200"); wait(1.5); shot("w_pulled")  # the round handle in the middle of the lower edge
        sh(f"input tap {w // 2} {round(h * .72)}"); wait(2); there(); shot("w_small"); words("the small size"); say("sizes:", _re.findall(r"appWidgetMaxHeight=\d+", sh("dumpsys appwidget | grep -A12 MoneyWidget | grep -i options"))[:4])
        sh(f"am force-stop {pkg}"); start(pkg, "w_told", (14,)); shot("w_told"); texts("the app says"); tap("Large one", after=4); shot("w_large_asked"); texts("the phone asks")
        back(2); tap("Tools", exact=True, after=2); swipe_up(500); swipe_up(500); texts("tools"); shot("w_tools_small")

    def skies():
        """The colour of the sky changes on time, while the app is closed and nobody touches the phone."""
        import datetime
        import numpy as np
        section("the sky follows the clock"); seed(pkg, richer(people())); start(pkg, "w_sky", (9,)); wait(3); there(); sh(f"am kill {pkg}"); now = now_on_phone()

        def colour(box):
            import io
            from PIL import Image
            im = Image.open(io.BytesIO(adb("exec-out", "screencap", "-p", binary=True, timeout=40))).convert("RGB")
            a = np.asarray(im.crop((box[0], box[1] + 10, box[0] + 900, box[1] + 760))).reshape(-1, 3).astype(float); dark = a[a.sum(1) < np.percentile(a.sum(1), 60)]
            return dark.mean(0)
        for hour in (5, 10, 17, 20):
            sh((now.replace(hour=hour, minute=0, second=0) - datetime.timedelta(seconds=40)).strftime("date %m%d%H%M%Y.%S")); wait(8); at = find("Safe to spend")
            if not at:
                say("NO WIDGET on the screen"); continue
            before = colour(at[2]); shot(f"w_sky_{hour:02d}_before"); say(f"before {hour}:", now_on_phone().strftime("%H:%M:%S"), "colour", [round(v) for v in before]); after = before
            for _ in range(36):  # (the phone may take up to ten minutes over it)
                wait(20); after = colour(at[2])
                if np.abs(after - before).max() > 9:
                    break
            say(f"after {hour}:", now_on_phone().strftime("%H:%M:%S"), "colour", [round(v) for v in after], "| CHANGED" if np.abs(after - before).max() > 9 else "| STILL THE SAME"); shot(f"w_sky_{hour:02d}_after")
        sh(now.strftime("date %m%d%H%M%Y.%S"))

    def letters():
        """Ten days in a row until yesterday, and nothing yet today: does the last line fit, with usual and with large letters?"""
        section("the last line"); now = now_on_phone().date(); d = people(quiet_days=json.dumps([str(now - datetime.timedelta(days=n)) for n in range(1, 11)]))
        d["money_transactions_1"] = json.dumps([t for t in json.loads(d["money_transactions_1"]) if t["date"] < str(now)])
        seed(pkg, d); start(pkg, "w_letters", (9,)); wait(3); there(); shot("w_line_usual"); words("usual letters")
        for scale in ("1.15", "1.3", "1.5"):
            sh(f"settings put system font_scale {scale}"); wait(5); there(); sh(f"am broadcast -a nfh.NEW_DAY -n {pkg}/{pkg}.MoneyWidget"); wait(4); shot("w_line_" + scale); words("letters " + scale)
        sh("settings put system font_scale 1.0"); wait(3)

    for step in (pin, letters, changes):
        guarded(step); logs(step.__name__)


def online_run():
    """Today's rates from the real service, and the phone's own backup: away with the app, and back again."""
    name, pkg = ("new", PERSONAL) if what == "online_new" else ("play", PLAY)
    prepare()
    install(apk(name), pkg)

    def people(**more):
        return data(now_on_phone(), dict({"motion_effects": "off", "whats_new_seen": "2.2", "reminders_shown_on": str(now_on_phone().date())}, **more))

    def tool(label, down=0):
        tap("Tools", exact=True, after=2)
        for _ in range(4):
            at = find(label)
            if at and at[1][1] < p.size()[1] * .8:
                break
            swipe_up(400)
        tap(label, after=4)

    def todays_rates():
        section("today's rates")
        say("the phone's clock:", now_on_phone(), "| internet:", sh("ping -c 1 -W 3 8.8.8.8 | tail -2").replace("\n", " ")[:160])
        seed(pkg, people()); start(pkg, "rates_home", (12,))
        for _ in range(14):
            if saved(pkg, "rates_now"):
                break
            wait(3)
        say("kept:", (saved(pkg, "rates_now") or "nothing")[:160], "|", (saved(pkg, "rates_days") or "")[:260]); wait(2); shot("rates_on_home"); texts("Home")
        tool("Today's rates"); shot("rates_page"); texts("the page"); swipe_up(500); shot("rates_page2"); texts("further down")
        tap("Share today's rates", after=3); shot("rates_share"); tap("Close", after=1.5)
        logs("rates")
        section("without internet")
        say(sh("cmd connectivity airplane-mode enable")); wait(4)
        sh(f"am force-stop {pkg}"); start(pkg, "rates_offline", (10,)); tool("Today's rates"); shot("rates_offline_page"); swipe_up(500); tap("Look for newer ones", after=6); shot("rates_offline_asked"); texts("asked without internet")
        seed(pkg, people()); start(pkg, "rates_never", (10,)); tool("Today's rates"); shot("rates_never_page"); texts("never had any"); tap("Get them now", after=9); texts("asked"); shot("rates_never_asked")
        say(sh("cmd connectivity airplane-mode disable")); wait(12); tap("Get them now", after=9); shot("rates_there"); texts("with internet again")
        logs("rates_offline")

    def note():
        x = sh(f"cat /data/data/{pkg}/shared_prefs/nfh_copy.xml"); say("the small part wrote:", x.replace("\n", " ")[-260:])

    def own_copy():
        section("the phone's own backup")
        say("backup is", sh("bmgr enabled"), "| places:", sh("bmgr list transports").replace("\n", " | ")[:300]); sh("bmgr enable true")
        local = next((t.strip(" *") for t in sh("bmgr list transports").splitlines() if "LocalTransport" in t), "com.android.localtransport/.LocalTransport")  # (named differently on Android 9)
        say(sh(f"bmgr transport {local}")); sh("settings put secure backup_local_transport_parameters 'is_encrypted=true'")
        seed(pkg, people(app_pin_hash="", quiet_days=json.dumps(["2026-12-05"]))); start(pkg, "copy_before", (9,))
        tool("Backup & restore"); shot("copy_none_yet"); texts("before the first copy"); key(3, 2)
        before = saved(pkg, "money_transactions_1")
        say(sh(f"bmgr backupnow {pkg}", timeout=240)[-600:]); note()
        start(pkg, "copy_made", (9,)); tool("Backup & restore"); shot("copy_made_window"); texts("after the copy"); logs("copy")
        section("the app is deleted, and installed again")
        say(adb("uninstall", pkg)); wait(3); install(apk(name), pkg, grant=False); wait(8)
        after = saved(pkg, "money_transactions_1")
        say("the records came back by themselves:", bool(before) and before == after)
        if not after:
            say(sh("bmgr list sets")); say(sh(f"bmgr restore 1 {pkg}", timeout=120)); wait(4); after = saved(pkg, "money_transactions_1"); say("after asking for it:", bool(before) and before == after)
        note(); say("what is there:", sh(f"ls -la /data/data/{pkg} /data/data/{pkg}/shared_prefs").replace("\n", " | ")[:700])
        start(pkg, "copy_back", (6, 12)); texts("welcome back"); tap("Good", exact=True, after=3); shot("copy_back_asked"); texts("after Good")
        may = lambda: sh(f"dumpsys package {pkg} | grep 'POST_NOTIFICATIONS: granted' | head -1")
        say("may reminders come through:", may() or "(an older phone: no question)")
        if find("Allow", exact=True):
            tap("Allow", exact=True, after=2.5); say("and now:", may())
        shot("copy_back_home"); texts("Home")
        sh(f"am force-stop {pkg}"); start(pkg, "copy_back_again", (9,)); texts("once more"); logs("copy_back")
    guarded(todays_rates); guarded(own_copy)


def abroad_run():
    """Version 2.1: the app asks for the country. A new user, somebody who used it before in another country, Settings,
    pictures and reminders with another money sign, the app lock on top of the country page, and the new standard look."""
    name, pkg = ("new", PERSONAL) if what == "abroad_new" else ("play", PLAY)
    prepare()
    say(sh("grep MemTotal /proc/meminfo"))
    install(apk(name), pkg)
    today = str(now_on_phone().date())
    quiet = {"motion_effects": "off", "whats_new_seen": "2.2", "reminders_shown_on": today}

    def newcomer():
        section("a new user in Ghana")
        sh(f"pm clear {pkg}"); sh(f"pm grant {pkg} android.permission.POST_NOTIFICATIONS")
        start(pkg, "first", (12,))
        for _ in range(12):
            if find("I agree", exact=True):
                break
            wait(1.5)
        tap("I agree", exact=True, after=2.5); shot("country"); texts("country")
        swipe_up(900); swipe_up(900); shot("country_further"); swipe_up(900); swipe_up(900); swipe_up(900); shot("country_further2")
        tap("Search a country", after=1.5); shot("country_keyboard"); sh("input text 'ghan'"); wait(1.5); shot("country_typed"); texts("typed"); back(1.5)
        tap("Continue with", after=2.5); shot("tour")
        for _ in range(4):
            tap("Next", exact=True, after=1.0)
        shot("tour_ajo"); tap("Skip", exact=True, after=5); shot("welcome"); tap("Not now", exact=True, after=2.5)
        shot("home_ghana"); texts("home")
        say("saved: country", saved(pkg, "country"), "currency", repr(saved(pkg, "currency")), "look", saved(pkg, "theme_override"), "motion", saved(pkg, "motion_effects"), "told", saved(pkg, "look_told"))
        for n in range(4):
            wait(1.6); shot(f"alive_{n}")
        frames(pkg, 12, "new standard look, Home at rest")
        tap("Tools", exact=True, after=2.5); shot("tools_ghana"); texts("tools")
        tap("Money", exact=True, after=2); shot("money_ghana")
        logs("first")

    def before():
        section("somebody who used the app before, in another country")
        old = data(now_on_phone(), quiet); old.pop("country")
        seed(pkg, old); start(pkg, "before", (10,)); texts("asked")
        tap("Kenya", after=1.2); shot("kenya"); tap("Continue with", after=8); shot("home_kenya"); texts("home")
        for page in ("Money", "Ajo", "Tools"):
            tap(page, exact=True, after=2.5); shot(f"{page.lower()}_kenya"); texts(page)
        tap("Money", exact=True, after=2); tap("Charts", exact=True, after=3); shot("charts_kenya")
        tap("Add income or expense", after=2.5)
        for d in "987654321":
            tap_again(d) if d in p.state.get("spots", {}) else tap(d, exact=True, after=0.3)
        shot("add_kenya"); back(1.5)
        sh(f"am force-stop {pkg}"); start(pkg, "kenya_again", (12,)); texts("opened again")
        logs("before")

    def in_settings():
        section("Settings: country and currency")
        seed(pkg, data(now_on_phone(), dict(quiet, country="GH", currency="")))
        start(pkg, "ghana", (10,)); texts("home")
        def there():
            tap("Tools", exact=True, after=2)
            for _ in range(3):
                at = find("Settings")
                if at and at[1][1] < p.size()[1] * .8:
                    break
                swipe_up(500)
            tap("Settings", after=2.5)
        there(); shot("settings_ghana"); tap("Country and currency", after=2.5); shot("settings_country")
        back(5); shot("settings_back"); texts("after the phone's back button")
        tap("Country and currency", after=2.5); tap("I use another currency", after=2); shot("settings_money"); back(2); texts("one step back")
        tap("I use another currency", after=2); tap("Search a currency", after=1.2); sh("input text 'euro'"); wait(1.5); back(1.2)
        tap("Continue with", after=8); shot("home_euro"); texts("home in euro")
        there(); tap("How to use the app", after=2.5); tap("Next", exact=True, after=1.2); shot("tour_settings"); back(1.5); shot("tour_back"); back(6); shot("tour_left"); texts("after the tour")
        logs("settings")

    def pictures():
        section("a picture and a reminder in GH₵")
        seed(pkg, data(now_on_phone(), dict(quiet, country="GH", currency=""), todo_minutes=3))
        start(pkg, "pictures", (9,))
        tap("Ajo", exact=True, after=2.5); swipe_up(700); tap("Share picture", after=3); shot("round_card")
        tap("Share", exact=True, after=5); shot("round_sheet"); back(1.5); back(1.5)
        found = sh(f"find /data/data/{pkg} -name '*.png' -path '*share*' | head -3").split()
        say("pictures made:", found)
        for n, f in enumerate(found[:2]):
            raw = adb("exec-out", "cat", f, binary=True)
            open(f"{p.OUT}/r_{what}_made_{n}.png", "wb").write(raw)
        key(3, 2)
        end = time.time() + 900
        while time.time() < end:
            got = sh("dumpsys notification --noredact | grep -E 'android.text='")
            if "DSTV" in got:
                say("RANG at", now_on_phone(), "|", [l.strip() for l in got.splitlines() if "DSTV" in l][:2]); break
            wait(8)
        shade("reminder_ghana"); sh("cmd statusbar collapse")

    def locked():
        section("the country page and the app lock")
        seed(pkg, data(now_on_phone(), dict(quiet, app_pin_hash=PIN_HASH, app_pin_salt="abcd", app_pin_recovery="70adbc25d0a484eca45648a7855a946c993c2ec4729a68dda6c35cd1695569e9")))
        start(pkg, "locked", (9,)); texts("while it is locked")
        for d in "2580":
            tap(d, exact=True, after=0.5)
        wait(3); shot("unlocked"); texts("unlocked")
        tap("Money", exact=True, after=2); swipe_up(500); shot("scrolled")
        key(3, 66); start(pkg, "came_back", (3,)); texts("a minute later")
        for d in "2580":
            tap(d, exact=True, after=0.5)
        wait(2); shot("scrolled_still")
        tap("Tools", exact=True, after=2); swipe_up(500); tap("Settings", after=2.5); tap("Country and currency", after=2.5); shot("country_open")
        key(3, 66); start(pkg, "came_back_there", (3, 7)); texts("a minute later, from the country page")
        logs("locked")

    def smooth():
        section("the new standard look and the old one")
        for label, more in (("bright, nothing moves", {"theme_override": "light", "motion_effects": "off"}), ("galaxy, all moves", {})):
            seed(pkg, data(now_on_phone(), dict({k: v for k, v in quiet.items() if k != "motion_effects"}, **more)))
            start(pkg, "look", (9,))
            frames(pkg, 10, f"{label}: Home at rest")
            speed(pkg, label)
            sh(f"rm -f /data/data/{pkg}/cache/console.log")
            tap("Money", exact=True, after=2)
            for _ in range(4):
                swipe_up(500, after=0.6)
            rows = [l.split() for l in sh(f"cat /data/data/{pkg}/cache/console.log").splitlines() if l.startswith("NFH-FRAMES")]
            say(f"{label}: while scrolling", [(r[1], "/".join(r[3:6]), "/".join(r[7:10])) for r in rows][-6:])
    guarded(newcomer); guarded(before); guarded(in_settings); guarded(pictures); guarded(locked); guarded(smooth)


def store_run():
    """Pictures for Google Play: every page with tidy, invented records, on a phone and on a tablet."""
    import io
    import office as o
    from PIL import Image
    from store_seed import store
    prepare()
    guarded(o.put_files)
    pkg = PLAY
    sh("date 122509302026.00")
    install(apk("play"), pkg)
    start(pkg, "store_first", (12,))
    demo = "am broadcast -a com.android.systemui.demo -e command "

    def tidy_top():  # the top line of a phone nobody is calling
        sh("settings put global sysui_demo_allowed 1")
        for c in ("enter", "clock -e hhmm 0930", "battery -e level 100 -e plugged false", "network -e wifi show -e level 4 -e fully true", "network -e mobile show -e level 4 -e datatype none -e fully true", "notifications -e visible false"):
            sh(demo + c)

    def grab(name):
        raw = adb("exec-out", "screencap", "-p", binary=True, timeout=40)
        im = Image.open(io.BytesIO(raw)).convert("RGB"); im.save(f"{p.OUT}/r_{name}.jpg", quality=95, subsampling=0)
        say("grabbed", name, im.size)

    def opened(tag, night, **more):
        seed(pkg, dict(store(now_on_phone(), night), balance_every="0", **more))
        start(pkg, f"store_{tag}", (9,)); o.popup(); wait(1)

    def pages(tag, night, all_of_them=True):
        opened(tag, night); grab(f"{tag}home")
        tap("Money", exact=True, after=2.5); tap("Charts", exact=True, after=3); grab(f"{tag}money")
        swipe_up(170, after=2); grab(f"{tag}money2")
        tap("Ajo", exact=True, after=3); grab(f"{tag}ajo")
        tap("Tools", exact=True, after=2); tap("Salary and PAYE", after=3); grab(f"{tag}salary")
        tap("Tools", exact=True, after=2); tap("Debts", after=3); grab(f"{tag}debts")
        if all_of_them:
            tap("Tools", exact=True, after=2); tap("My 2026", after=3); grab(f"{tag}year")

    def file(tag, night):
        opened(tag, night)
        o.hand_over(pkg, "Shop sales.xlsx"); wait(8); grab(f"{tag}file")
        if tap("School uniform", after=2.5):
            grab(f"{tag}file_cell")

    def draw_show(tag):
        opened(tag, True, active_ajo_group_id="1790000000022")
        tap("Ajo", exact=True, after=2.5); swipe_up(600); swipe_up(600)
        tap("Draw the order live", after=2); tap("Looks good, continue", after=1.5); tap("Only this phone", after=1.5); tap("I'm ready, start the draw", after=4)
        for k in range(26):
            grab(f"{tag}draw{k:02d}")

    def menu(label, after=2.5):  # the button in the menu at the bottom, not the small word at the top of a page
        spots = [c for t, c, _b in p.nodes() if t == label]
        x, y = max(spots, key=lambda c: c[1]); sh(f"input tap {x} {y}"); wait(after)

    def second_round():
        """What the first run missed: Debts, and the charts a little further down."""
        for tag, night in (("", True), ("d", False)):
            opened(tag, night)
            menu("Money"); tap("Charts", exact=True, after=3)
            for n, dp in enumerate((150, 12, 12, 12)):
                w, h, k = p.size(); y = round(h * 0.62)
                sh(f"input swipe {w // 2} {y} {w // 2} {round(y - (dp + 18) * k)} 900"); wait(1.8); grab(f"{tag}money_{n}")
            menu("Tools"); tap("Debts", after=3); grab(f"{tag}debts")
            menu("Tools"); tap("My 2026", after=3); grab(f"{tag}year")
            menu("Tools"); grab(f"{tag}tools")

    def third_round():
        """Version 2.1: the streak, the worlds, the challenges, the week, the country, and other money signs."""
        import datetime
        sh("date 011409302027.00"); tidy_top()

        def real_rates():
            """Real rates for the picture of that page, told as if they were yesterday's (the phone's clock is set ahead)."""
            import urllib.request
            now, days = now_on_phone(), {}
            for back, real in ((1, datetime.date.today() - datetime.timedelta(days=1)), (2, datetime.date.today() - datetime.timedelta(days=2))):
                try:
                    got = json.loads(urllib.request.urlopen(f"https://{real}.currency-api.pages.dev/v1/currencies/usd.json", timeout=30).read())["usd"]
                    days[str(now.date() - datetime.timedelta(days=back))] = {k.upper(): v for k, v in got.items() if len(k) == 3 and isinstance(v, (int, float)) and v > 0}
                except Exception as x:
                    say("no rates of", real, x)
            if not days:
                return {}
            day = max(days); few = ("USD", "EUR", "GBP", "CNY", "AED", "CAD", "ZAR", "XOF", "GHS", "NGN", "KES")
            say("rates for the pictures:", {d: {c: r.get(c) for c in ("NGN", "GHS", "KES", "EUR", "GBP")} for d, r in days.items()})
            return {"rates_now": json.dumps({"day": day, "next": int(now.timestamp()) + 86400, "by": 2, "rates": days[day]}), "rates_days": json.dumps({d: {c: r[c] for c in few if c in r} for d, r in days.items()})}
        rates_too = real_rates()

        def put(tag, night=True, **more):
            seed(pkg, dict(store(now_on_phone(), night, **{k: more.pop(k) for k in ("country", "scale", "name") if k in more}), balance_every="0", **rates_too, **more))
            start(pkg, f"store_{tag}", (10,)); o.popup(); wait(1)

        def tool(name, down=0):
            menu("Tools")
            if down:
                swipe_up(down, after=1.5)
            tap(name, after=4)

        def rounds(tag):
            put(tag); grab(f"{tag}home"); swipe_up(230, after=2); grab(f"{tag}home_b")
            menu("Money"); tap("Charts", exact=True, after=3)
            for n, dp in enumerate((150, 12, 12, 12)):
                w, h, k = p.size(); y = round(h * 0.62)
                sh(f"input swipe {w // 2} {y} {w // 2} {round(y - (dp + 18) * k)} 900"); wait(1.8); grab(f"{tag}money_{n}")
            menu("Ajo", 3); grab(f"{tag}ajo")
            tool("My galaxy", 300); grab(f"{tag}galaxy")
            tool("Savings challenges", 300); grab(f"{tag}challenges")

        def more_pages():
            swipe_up(200, after=2); grab("challenges_b")
            tool("My week", 300); grab("week"); swipe_up(200, after=2); grab("week_b")
            tool("Debts"); grab("debts")
            tool("My galaxy", 300); swipe_up(260, after=2); grab("galaxy_b")
            tool("Today's rates"); grab("rates")
            put("d", night=False); grab("dhome"); menu("Money"); tap("Charts", exact=True, after=3); swipe_up(170, after=2); grab("dmoney")

        def other_money():
            for code, tag, scale, who in (("US", "usd", 0.01, "Emily"), ("GH", "ghs", 0.02, "Akosua"), ("KE", "kes", 0.25, "Wanjiru"), ("GB", "gbp", 0.008, "Oliver")):
                put(tag, country=code, scale=scale, name=who); grab(f"home_{tag}")

        def win(tag):
            v = store(now_on_phone(), True); ch = json.loads(v["challenges"])[:1]; today = now_on_phone().date()
            ch[0].update(length=7, start=str(today - datetime.timedelta(days=6)), ticks=[str(today - datetime.timedelta(days=n)) for n in range(6, 0, -1)])
            put("win", challenges=json.dumps(ch)); tool("Savings challenges", 300); grab(f"{tag}win_before")
            tap("aside", after=0.2)
            for k in range(16):
                grab(f"{tag}win{k:02d}")

        def country():
            sh(f"pm clear {pkg}"); sh(f"pm grant {pkg} android.permission.POST_NOTIFICATIONS"); start(pkg, "country", (12,))
            for _ in range(12):
                if find("I agree", exact=True):
                    break
                wait(1.5)
            tap("I agree", exact=True, after=3); grab("country")
        for step in (lambda: rounds(""), more_pages, other_money, lambda: win(""), country, lambda: draw_show("")):
            guarded(step, "part")
        logs("store3")
        section("a tablet")
        sh("wm size 1600x2560; wm density 320"); wait(6); tidy_top()
        guarded(lambda: rounds("t"), "tablet"); guarded(lambda: win("t"), "tablet win"); guarded(lambda: draw_show("t"), "tablet draw"); logs("store3_tablet")

    def fourth_round():
        """The live group on the admin's phone and on a member's, and the widget."""
        import datetime, subprocess
        here = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(here, "live"))
        import live_ajo as L
        place = subprocess.Popen([sys.executable, os.path.join(here, "live", "fake_place.py"), "8790", "/tmp/place.json"]); time.sleep(1)
        post = L.Post("http://127.0.0.1:8790/"); sh("date 011409302027.00"); tidy_top()
        day, before = "2027-01-14", "2027-01-13"
        few = {"USD": 1, "NGN": 1393.86, "EUR": 0.9376, "GBP": 0.7829, "XOF": 615.03, "CNY": 7.01, "AED": 3.6725, "CAD": 1.392, "ZAR": 18.4, "GHS": 11.5, "KES": 129.2}
        rates_too = {"rates_now": json.dumps({"day": day, "next": int(now_on_phone().timestamp()) + 864000, "by": 2, "rates": few}), "rates_days": json.dumps({before: dict(few, NGN=1390.94, EUR=0.9350, GBP=0.7817), day: few})}
        v = store(now_on_phone(), True); groups = json.loads(v["ajo_groups"]); family = groups[0]
        family["accounts"] = {"Emeka": {"bank": "Sunrise Bank", "number": "0123456789", "name": "EMEKA OKORO"}}
        v["ajo_groups"] = json.dumps(groups)

        def book():
            return json.loads(saved(pkg, "ajo_live") or "{}")

        def admin():
            seed(pkg, dict(v, balance_every="0", live_notes="on", **rates_too)); start(pkg, "store_live", (10,)); o.popup(); menu("Ajo", 3); grab("live_before")
            for _ in range(6):
                at = find("Go live", exact=True)
                if at and at[1][1] < p.size()[1] * .78:
                    break
                swipe_up(380)
            tap("Go live", exact=True, after=2); tap("Go live", exact=True, after=6); tap("Close", exact=True, after=4)
            entry = next(iter(book().values())); dev = L.new_key(12)
            for who in ("Tunde", "Halima", "Ese", "Zainab", "Femi"):
                post.say(entry["key"], L.new_key(12), {"me": who, "paid": {}, "app": "2.1"})
            post.say(entry["key"], dev, {"me": "Bola", "paid": {"4": "2027-01-14T09:12"}, "slip": {"4": "2027-01-14T09:12:01"}, "app": "2.1"})
            wait(16); w, h, _k = p.size()
            for _ in range(5):
                sh(f"input swipe {w // 2} {round(h * .3)} {w // 2} {round(h * .74)} 180")
            wait(4); grab("live_admin"); swipe_up(1400); swipe_up(1400); wait(2); grab("live_card")

        def member():
            key, pen, (_secret, door) = L.new_key(), L.new_key(), L.new_door()
            post.lay_down(key, pen, 5, L.state({k: x for k, x in family.items() if k != "is_admin"}, 5, "NGN", None, door, False, "₦", "Ajo"))
            seed(pkg, dict(v, balance_every="0", live_notes="on", user_name="Bola", ajo_groups="[]", active_ajo_group_id="", **rates_too)); sh(f"am force-stop {pkg}")
            sh(f"am start -W -a android.intent.action.VIEW -d 'lintonhub://ajo/{key}' {pkg}"); wait(15); tap("Bola", exact=True, after=9); grab("live_member")
            tap("I have paid", after=2.5); grab("live_paid"); tap("Cancel", exact=True, after=1.5)

        def widget():
            seed(pkg, dict(v, balance_every="0", **rates_too)); start(pkg, "store_widget", (10,)); o.popup(); menu("Tools")
            for _ in range(4):
                at = find("on your phone's own screen")
                if at and at[1][1] < p.size()[1] * .8:
                    break
                swipe_up(400)
            tap("on your phone's own screen", after=4)
            for label in ("Add automatically", "Add to home screen", "Add"):
                if find(label, exact=True):
                    tap(label, exact=True, after=3); break
            p.key(3, 3)
            w, h, _k = p.size()
            if not find("Safe to spend"):
                sh(f"input swipe {round(w * .9)} {h // 2} {round(w * .1)} {h // 2} 250"); wait(2)
            for hour in ("0930", "1330", "1830", "2130"):
                sh(f"date 0114{hour}2027.00"); sh(f"am broadcast -a nfh.NEW_DAY -n {pkg}/{pkg}.MoneyWidget"); wait(4)
                for k in range(3):
                    grab(f"widget_{hour}_{k}"); wait(1.1)
        for step in (admin, member, widget):
            guarded(step, "part"); logs("store4_" + step.__name__)
        place.kill()  # (otherwise the computer waits for it for ever)

    tidy_top()
    def fifth_round():
        """Version 2.2: the cash book, the clear sky with a finger that draws, and the game."""
        import math, threading
        sh("date 123109302026.00"); tidy_top(); k = p.size()[2]; at = lambda x, y: f"{round(x * k)} {round(y * k)}"

        def small(name):
            raw = adb("exec-out", "screencap", "-p", binary=True, timeout=40); Image.open(io.BytesIO(raw)).convert("RGB").save(f"{p.OUT}/r_{name}.jpg", quality=92)

        def book():
            import datetime
            day = lambda n: str(now_on_phone().date() + datetime.timedelta(days=n)); e = lambda n, kind, **more: dict({"id": f"e{n}{len(rows)}", "date": day(n), "kind": kind}, **more); rows = []
            for n, item, amount in ((-9, "Chicks", 190000), (-9, "Feed", 84000), (-9, "Drugs", 14500), (-9, "Wood shavings", 6000), (-9, "Transport", 5500), (-3, "Feed", 42000), (-3, "Vaccine", 8000)):
                rows.append(e(n, "spent", item=item, amount=amount))
            rows.append(e(-1, "died", count=3))
            opened("s5", True, cash_books=json.dumps([{"id": "s5", "name": "Broilers", "what": "birds", "count": 200, "capital": 1200000, "start": day(-9), "currency": "NGN", "entries": rows}])); tap("Tools", exact=True, after=2.5); tap("Petty Cash Book", after=3.5); wait(5); grab("cash"); texts("the book")
            for n, dp in enumerate((60, 60, 60)):
                w, h, _k = p.size(); y = round(h * 0.62); sh(f"input swipe {w // 2} {y} {w // 2} {round(y - (dp + 18) * k)} 900"); wait(1.8); grab(f"cash_{n}")

        def sky():
            opened("s5", True, motion_effects="off"); tap("Clear the screen", exact=True, after=3); grab("sky_names"); wait(6)
            heart = [(206 + 9.4 * 16 * math.sin(t) ** 3, 480 - 9.4 * (13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))) for t in (2 * math.pi * i / 46 for i in range(47))]
            for n in range(5):
                hand = subprocess.Popen(["adb", "shell", "; ".join(f"input motionevent {'DOWN' if i == 0 else 'MOVE'} {at(*q)}" for i, q in enumerate(heart)) + f"; input motionevent UP {at(*heart[-1])}"])
                wait(1 + 0.35 * n); small(f"heart{n}"); hand.wait(timeout=60); wait(1.5)
            sh(f"input tap {at(300, 420)}"); wait(2)

        def game():
            opened("s5", True, motion_effects="off"); tap("Tools", exact=True, after=2.5); swipe_up(420); tap("Bill Storm", after=5); grab("storm_first"); tap("Play", exact=True, after=0.5)
            player = Player(pkg); player.play(75, pace=0.25); player.told("before the film")  # (a few months first: later there is more in the sky)
            path, many = "/data/local/tmp/storm_full.mp4", 100
            cam = subprocess.Popen(["adb", "shell", f"screenrecord --bit-rate 24000000 --time-limit {many} {path}"]); wait(1.5)
            hand = threading.Thread(target=player.play, args=(many,), kwargs={"pace": 1.0}); hand.start(); cam.wait(timeout=many + 60); player.stop = True; hand.join(); player.told("for the pictures")
            adb("pull", path, "/tmp/storm_full.mp4", timeout=300); say("the film:", os.path.getsize("/tmp/storm_full.mp4") // 1000, "kB")
            say(subprocess.run([sys.executable, "-m", "pip", "install", "-q", "opencv-python-headless", "numpy"], capture_output=True, text=True).stderr[-300:])
            import cv2, numpy as np
            film_, rows = cv2.VideoCapture("/tmp/storm_full.mp4"), []
            while True:
                ok, f = film_.read()
                if not ok:
                    break
                rows.append((film_.get(cv2.CAP_PROP_POS_MSEC) / 1000, cv2.resize(f, (108, 240)).astype(np.int16)))
            say(len(rows), "pictures in the film")
            still = np.median(np.stack([r[1] for r in rows[::max(1, len(rows) // 150)]]), axis=0)
            marks = [(float((np.abs(r[1] - still).max(axis=2) > 60).mean()), n) for n, r in enumerate(rows)]; taken = []
            for mark, n in sorted(marks, reverse=True):  # the ones in which most is going on
                if all(abs(rows[n][0] - rows[m][0]) > 0.45 for m in taken):
                    taken.append(n)
                if len(taken) >= 45:
                    break
            film_, n = cv2.VideoCapture("/tmp/storm_full.mp4"), 0
            while True:
                ok, f = film_.read()
                if not ok:
                    break
                if n in taken:
                    cv2.imwrite(f"{p.OUT}/r_film{sorted(taken).index(n):02d}.jpg", f, [cv2.IMWRITE_JPEG_QUALITY, 90])
                n += 1

        for step in (game, book, sky):
            guarded(step, "part"); logs("store5_" + step.__name__)

    def sixth_round():
        """Version 2.2: Home with the favourites and the weather, the calendar, and the widget with home and work."""
        import datetime
        here = os.path.dirname(os.path.abspath(__file__)); sys.path.append(os.path.join(here, "live"))
        import fake_weather, towns, weather
        sh("date 011409302027.00"); tidy_top(); day, before = "2027-01-14", "2027-01-13"
        few = {"USD": 1, "NGN": 1393.86, "EUR": 0.9376, "GBP": 0.7829, "XOF": 615.03, "CNY": 7.01, "AED": 3.6725, "CAD": 1.392, "ZAR": 18.4, "GHS": 11.5, "KES": 129.2}
        rates_too = {"rates_now": json.dumps({"day": day, "next": int(now_on_phone().timestamp()) + 864000, "by": 2, "rates": few}), "rates_days": json.dumps({before: dict(few, NGN=1390.94, EUR=0.9350, GBP=0.7817), day: few})}
        now = now_on_phone().replace(tzinfo=datetime.timezone(datetime.timedelta(hours=1))).timestamp(); first = int(now // 3600); places, known = [], {}
        for name, tag, rule, more in (("Surulere", "home", lambda n: ("partlycloudy", 0.0) if n < 7 else ("rainshowers", 1.6) if n < 10 else ("fair", 0.0), dict(mean=28.0, swing=4.0, cloud=40.0)), ("Ikeja", "work", lambda n: ("fair", 0.0) if n < 5 else ("heavyrainshowersandthunder", 7.0) if n < 7 else ("partlycloudy", 0.0), dict(mean=28.6, swing=4.4, cloud=30.0))):
            place = {**towns.to_keep(next(t for t in towns.states("NG")["Lagos State"] if t.name == name)), "tag": tag}; real = weather.town(place)
            k = weather.read(fake_weather.made_up(now, rule=lambda h, r=rule: r(h - first), humid=62.0, **more), now); k.update(next=int(now + 500 * 3600), of=weather.spot(real)); places.append(place); known[weather.spot(real)] = k
        rules = [{"id": "r1", "type": "expense", "category": "Utilities", "amount": 9500, "note": "Internet", "day": 20, "last_added": ""}, {"id": "r2", "type": "expense", "category": "Entertainment", "amount": 6500, "note": "Films", "day": 23, "last_added": ""},
                 {"id": "r3", "type": "expense", "category": "Transport", "amount": 15000, "note": "School bus", "day": 18, "last_added": ""}, {"id": "r4", "type": "income", "category": "Business", "amount": 65000, "note": "Tailoring, uniforms", "day": 27, "last_added": ""}]
        v = dict(store(now_on_phone(), True), balance_every="0", weather_town=json.dumps(places), weather_now=json.dumps(known), recurring_rules_1=json.dumps(rules), ajo_mine=json.dumps({"1790000000021": "Amaka"}), goals_apart="yes", year_card_hidden_2026="1", **rates_too)

        def opened6():
            seed(pkg, v); start(pkg, "store6", (10,)); o.popup(); wait(1)

        def at_home():
            opened6(); grab("home"); texts("Home")
            for n, dp in enumerate((40, 60, 80)):
                w, h, k = p.size(); y = round(h * 0.62); sh(f"input swipe {w // 2} {y} {w // 2} {round(y - (dp + 18) * k)} 900"); wait(1.8); grab(f"home_{n}")

        def month():
            opened6(); tap("Calendar", exact=True, after=4); grab("calendar"); texts("the calendar"); swipe_up(160, after=2); grab("calendar_b")

        def sky():
            for n, tag in enumerate(("Home, Surulere", "Work, Ikeja")):
                opened6(); scroll_to(tag, dp=160); tap(tag, after=6); grab(f"weather_{n}")

        def widget():
            opened6(); menu("Tools")
            for _ in range(5):
                at = find("on your phone's own screen")
                if at and at[1][1] < p.size()[1] * .8:
                    break
                swipe_up(400)
            tap("on your phone's own screen", after=4)
            for label in ("Add automatically", "Add to home screen", "Add"):
                if find(label, exact=True):
                    tap(label, exact=True, after=3); break
            p.key(3, 3); w, h, _k = p.size()
            if not find("Safe to spend"):
                sh(f"input swipe {round(w * .9)} {h // 2} {round(w * .1)} {h // 2} 250"); wait(2)
            texts("the widget")
            for hour in ("0930", "1130", "1830", "2130"):
                sh(f"date 0114{hour}2027.00"); sh(f"am broadcast -a nfh.NEW_DAY -n {pkg}/{pkg}.MoneyWidget"); wait(4)
                for k in range(3):
                    grab(f"widget_{hour}_{k}"); wait(1.1)
        for step in (at_home, month, sky, widget):
            guarded(step, "part"); logs("store6_" + step.__name__)

    if what == "store6":
        sixth_round(); return
    if what == "store5":
        fifth_round(); return
    if what == "store4":
        fourth_round(); return
    if what == "store3":
        third_round(); return
    if what == "store2":
        guarded(second_round, "second"); logs("store2"); return
    guarded(lambda: pages("", True), "night"); guarded(lambda: file("", True), "file"); guarded(lambda: draw_show(""), "draw"); guarded(lambda: pages("d", False), "day")
    logs("store_phone")
    section("a tablet")
    sh("wm size 1600x2560; wm density 320"); wait(6); tidy_top()
    guarded(lambda: pages("t", True, False), "tablet"); guarded(lambda: file("t", True), "tablet_file"); guarded(lambda: draw_show("t"), "tablet_draw"); guarded(lambda: pages("td", False, False), "tablet_day")
    logs("store_tablet")


def live_run():
    """Live Ajo on a phone: the app as the admin, and as a member. The other side is played here, and the online place is a stand-in on this computer."""
    import datetime, subprocess
    here = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(here, "live"))
    import live_ajo as L
    real = what.endswith("_new")  # the personal build talks with the real place
    name, pkg = ("new", PERSONAL) if real else ("play", PLAY)
    place = subprocess.Popen([sys.executable, os.path.join(here, "live", "fake_place.py"), "8790", "/tmp/place.json"]); time.sleep(1)
    post, made = L.Post(L.PLACE if real else "http://127.0.0.1:8790/"), []
    say("the place:", post.host)
    prepare(); install(apk(name), pkg)
    names = ["Ada", "Bola", "Chidi", "Emeka", "Funmi", "Sani"]
    receipt = open(os.path.join(here, "live", "receipt.jpg"), "rb").read()
    adb("push", os.path.join(here, "live", "receipt.jpg"), "/sdcard/Download/receipt.jpg"); sh("am broadcast -a android.intent.action.MEDIA_SCANNER_SCAN_FILE -d file:///sdcard/Download/receipt.jpg")
    from PIL import Image
    Image.open(os.path.join(here, "live", "receipt.jpg")).convert("RGB").save("/tmp/receipt.pdf", resolution=110)
    adb("push", "/tmp/receipt.pdf", "/sdcard/Download/receipt.pdf"); sh("am broadcast -a android.intent.action.MEDIA_SCANNER_SCAN_FILE -d file:///sdcard/Download/receipt.pdf")

    def group(n, title, order=True, **more):
        today = now_on_phone().date(); day = lambda k: str(today + datetime.timedelta(days=k))
        g = {"id": f"179000000000{n}", "name": title, "members": names, "contribution_amount": 20000, "order": [], "current_round": 1, "payments": {}, "history": [], "rules": "Pay before the 28th.", "is_admin": True, "every": "month", "currency": "NGN", "pending_due_date": day(5)}
        if order:
            g.update(order=["Chidi", "Ada", "Funmi", "Bola", "Emeka", "Sani"], round_dates=[day(-27), day(4), day(34), day(64), day(94), day(124)], round_months=[day(k)[:7] for k in (-27, 4, 34, 64, 94, 124)], current_round=2,
                     payments={"2": {"Chidi": True}}, history=[{"round": 1, "collector": "Chidi", "amount": 120000, "date": day(-27), "skipped": False}]); g.pop("pending_due_date")
        return {**g, **more}

    def people(groups, **more):
        return data(now_on_phone(), dict({"motion_effects": "off", "whats_new_seen": "2.2", "country": "NG", "reminders_shown_on": str(now_on_phone().date()), "ajo_groups": json.dumps(groups), "active_ajo_group_id": groups[0]["id"] if groups else "", "ajo_live": "{}"}, **more))

    def until(label, test, most=40):
        began = time.time()
        while time.time() - began < most:
            try:
                got = test()
            except Exception as ex:
                got = None
            if got:
                say(f"{label}: after {time.time() - began:.1f} s", "" if got is True else str(got)[:300]); return got
            time.sleep(0.4)
        say(f"NEVER: {label}"); return None

    def to_top():
        w, h, _k = p.size()
        for _ in range(4):
            sh(f"input swipe {w // 2} {round(h * .3)} {w // 2} {round(h * .85)} 160"); time.sleep(0.25)
        wait(0.8)

    def to_end():
        for _ in range(4):
            swipe_up(450, 0.3)
        wait(0.8)

    mine = lambda: json.loads(saved(pkg, "ajo_groups") or "[]")
    book = lambda: json.loads(saved(pkg, "ajo_live") or "{}")
    stamp = lambda: now_on_phone().isoformat(timespec="minutes")

    def notices(label):
        """What the phone shows about live groups."""
        x = sh("dumpsys notification --noredact"); seen = re.findall(r"android\.(title|text)=(?:String|SpannableString) \((.*?)\)\n", x.split("Archive")[0]); say(label, "| notices:", [t for _k, t in seen if "Ajo" in t or "round" in t.lower() or "paid" in t.lower() or "draw" in t.lower() or "bank" in t.lower()][:12])

    def look_now(label):
        say(sh(f"cmd jobscheduler run -f {pkg} 7407").strip()[:160]); wait(9); notices(label)

    def closed():
        section("notices while the app is closed: a member")
        key, pen, (secret, door), n = L.new_key(), L.new_key(), L.new_door(), [100]; made.append((key, pen))
        g = group(5, "Quiet Ajo", updated_at=now_on_phone().isoformat(timespec="seconds"), accounts={"Ada": {"bank": "GTBank", "number": "0123456789", "name": "ADA TESTER"}})

        def lay(draw=None, **more):
            n[0] = L.next_number(n[0], post.now()); g["updated_at"] = now_on_phone().isoformat(timespec="seconds"); g.update(more)
            post.lay_down(key, pen, n[0], L.state(g, n[0], "NGN", draw, door, False, "₦", "Ajo"))
        lay(); seed(pkg, people([])); sh(f"am force-stop {pkg}"); sh(f"am start -W -a android.intent.action.VIEW -d 'lintonhub://ajo/{key}' {pkg}"); until("joined", lambda: any(x["name"] == "Quiet Ajo" for x in mine()), 60); wait(2)
        tap("Bola", exact=True, after=3); shot("q_asked"); texts("shall the phone tell you"); tap("Yes, tell me", after=4); shot("q_yes")
        say("handed over:", sh(f"cat /data/data/{pkg}/shared_prefs/nfh_live.xml")[-700:]); say("the job:", sh("dumpsys jobscheduler | grep -A12 '7407' | head -16"))
        __import__("phone").key(3, 2); sh(f"am kill {pkg}"); wait(2); say("the app is", sh(f"pidof {pkg}") or "closed")
        lay(payments={"2": {"Chidi": True, "Funmi": True}}); look_now("somebody else paid (nothing to say)")
        lay(payments={"2": {"Chidi": True, "Funmi": True, "Bola": True}}); look_now("my payment is confirmed")
        lay(current_round=3, payments={"3": {}}, history=g["history"] + [{"round": 2, "collector": "Ada", "amount": 120000, "date": str(now_on_phone().date()), "skipped": False}]); look_now("the next round")
        lay(current_round=4, payments={"4": {}}, history=g["history"] + [{"round": 3, "collector": "Funmi", "amount": 120000, "date": str(now_on_phone().date()), "skipped": False}]); look_now("my turn")
        sh("cmd statusbar expand-notifications"); wait(2); shot("q_shade"); texts("the shade"); tap("your turn to collect", after=8); shot("q_opened"); texts("after a tap on the notice")
        wait(3); notices("the app is open"); say("handed over:", sh(f"cat /data/data/{pkg}/shared_prefs/nfh_live.xml")[-500:])

    def closed_admin():
        section("notices while the app is closed: the admin")
        seed(pkg, people([group(6, "Office Ajo")], live_notes="on")); start(pkg, "q_admin", (9,)); tap("Ajo", exact=True, after=3)
        for _ in range(5):
            if find("Go live", exact=True):
                break
            swipe_up(420)
        tap("Go live", exact=True, after=2); tap("Go live", exact=True, after=6); entry = until("live", lambda: next(iter(book().values()), None))
        if not entry:
            return
        made.append((entry["key"], entry["pen"])); tap("Close", exact=True, after=4); say("handed over:", sh(f"cat /data/data/{pkg}/shared_prefs/nfh_live.xml")[-500:])
        __import__("phone").key(3, 2); sh(f"am kill {pkg}"); wait(2); say("the app is", sh(f"pidof {pkg}") or "closed")
        look_now("nothing yet"); dev = L.new_key(12); post.say(entry["key"], dev, {"me": "Bola", "paid": {}, "app": "2.1"}); look_now("Bola came in (nothing to say)")
        post.say(entry["key"], dev, {"me": "Bola", "paid": {"2": stamp()}, "slip": {"2": stamp() + ":01"}, "app": "2.1"}); look_now("Bola says so, with a receipt"); look_now("not twice")
        sh("cmd statusbar expand-notifications"); wait(2); shot("q_admin_shade"); tap("I have paid", after=9); shot("q_admin_opened"); texts("after a tap")

    def as_admin():
        section("the app is the admin's phone")
        seed(pkg, people([group(1, "Office Ajo")])); start(pkg, "l_app", (9,)); tap("Ajo", exact=True, after=3); shot("l_ajo")
        for _ in range(5):
            if find("Go live", exact=True):
                break
            swipe_up(420)
        shot("l_not_live"); tap("Go live", exact=True, after=2); shot("l_question"); texts("the question"); tap("Go live", exact=True, after=4); shot("l_is_live"); texts("live")
        entry = until("the group has its place", lambda: next(iter(book().values()), None))
        if not entry:
            return
        key = entry["key"]; made.append((key, entry["pen"])); got = post.fetch(key); say("what lies there:", got["group"]["name"], got["group"]["order"], "| door", bool(got.get("door")), "| front", got.get("front"), "| the pen is not in it:", entry["pen"] not in json.dumps(got))
        tap("Copy the link", after=2); shot("l_copied")
        dev = L.new_key(12); post.give(key, dev, L.lock_receipt(got["door"], receipt)); post.say(key, dev, {"me": "Bola", "paid": {"2": stamp()}, "slip": {"2": stamp() + ":01"}, "app": "2.1"})
        began = time.time(); to_top()
        while time.time() - began < 30 and not find("See the receipt"):
            wait(1)
        say(f"the admin sees it after {time.time() - began:.0f} s"); shot("l_claim"); texts("Bola has paid"); tap("See the receipt", after=3); shot("l_receipt"); texts("the receipt"); tap("Confirm", exact=True, after=0.2)
        until("Bola is ticked in the place", lambda: post.fetch(key)["group"]["payments"]["2"].get("Bola")); until("the receipt is deleted", lambda: post.receipt(key, dev) is None, 60); shot("l_confirmed")
        section("without internet, and back"); say(sh("cmd connectivity airplane-mode enable")); wait(4)
        swipe_up(300); at = [n for n in p.nodes() if str(n[0]).startswith("Funmi")]; say("Funmi stands at", at)
        if at:
            x, y = max((n[1] for n in at), key=lambda c: c[1]); sh(f"input tap {x} {y}"); wait(3)
        shot("l_offline_tick"); to_end(); wait(6); shot("l_offline"); texts("offline"); say(sh("cmd connectivity airplane-mode disable")); until("what was done without internet goes out", lambda: len([m for m, x in post.fetch(key)["group"]["payments"]["2"].items() if x]) > 2, 90); shot("l_online_again")
        say("the app's memory:", sh(f"dumpsys meminfo {pkg} | grep 'TOTAL PSS'"))

    def as_member():
        section("the app is a member's phone: a tap on the link")
        key, pen, (secret, door), n = L.new_key(), L.new_key(), L.new_door(), [100]; made.append((key, pen))
        g = group(2, "Family Ajo", updated_at=now_on_phone().isoformat(timespec="seconds"))

        def lay(**more):
            n[0] += 1; g["updated_at"] = now_on_phone().isoformat(timespec="seconds"); draw = more.pop("draw", None); g.update(more)
            post.lay_down(key, pen, n[0], L.state(g, n[0], "NGN", draw, door, False, "₦", "Ajo"))
        g["accounts"] = {"Ada": {"bank": "GTBank", "number": "0123456789", "name": "ADA TESTER"}, "Funmi": {"bank": "OPay", "number": "8012345678", "name": "FUNMI TESTER"}}
        lay(); seed(pkg, people([])); sh(f"am force-stop {pkg}")
        say(sh(f"am start -W -a android.intent.action.VIEW -d 'lintonhub://ajo/{key}' {pkg}").replace("\n", " ")[:300]); until("the app has joined", lambda: any(x["name"] == "Family Ajo" for x in mine()), 60); wait(3); shot("m_joined"); texts("who am I")
        tap("Emeka", exact=True, after=3); shot("m_shall_it_tell"); texts("shall it tell"); tap("Not now", exact=True, after=1.5); shot("m_emeka"); texts("my page"); until("the admin sees Emeka", lambda: [s["me"] for s in post.listen(key).values()] == ["Emeka"])
        section("changes come by themselves")
        lay(payments={"2": {"Chidi": True, "Funmi": True}}); until("Funmi's tick is on the phone", lambda: mine()[0]["payments"]["2"].get("Funmi")); wait(1); shot("m_tick")
        section("I have paid"); to_top(); tap("I have paid", after=2); shot("m_paid_window"); texts("the window"); tap("Without a receipt", after=2); until("the admin hears it", lambda: next(iter(post.listen(key).values()))["paid"]); shot("m_waiting"); texts("waiting")
        tap("I have not paid yet", after=2); until("taken back", lambda: not next(iter(post.listen(key).values()))["paid"])
        tap("I have paid", after=2); tap("Add the receipt", after=5); shot("m_chooser"); texts("the phone's chooser")
        if not find("receipt.jpg"):
            for way in ("Show roots", "Downloads"):
                if find(way):
                    tap(way, after=2.5)
            shot("m_chooser2"); texts("Downloads")
        tap("receipt.jpg", after=5); shot("m_preview"); texts("send it?"); tap("Send", exact=True, after=2)
        got = until("the receipt has arrived", lambda: L.open_receipt(secret, post.receipt(key, next(iter(post.listen(key))))), 60); say("and the admin can open it:", bool(got) and L.safe_picture(got)); wait(1); shot("m_sent"); texts("sent")
        lay(payments={"2": {"Chidi": True, "Funmi": True, "Emeka": True}}); until("confirmed", lambda: mine()[0]["payments"]["2"].get("Emeka")); wait(1); shot("m_confirmed"); texts("confirmed")
        section("the bank account"); to_top(); shot("m_account"); tap("Copy", exact=True, after=2); shot("m_copied"); texts("copied")
        lay(accounts={**g["accounts"], "Ada": {"bank": "GTBank", "number": "0123456780", "name": "ADA TESTER"}}); until("the new number is on the phone", lambda: mine()[0]["accounts"]["Ada"]["number"] == "0123456780"); wait(1); shot("m_account_changed"); texts("changed")
        section("the next round begins by itself")
        lay(current_round=3, payments={"2": {m: True for m in names if m != "Ada"}, "3": {}}, history=g["history"] + [{"round": 2, "collector": "Ada", "amount": 120000, "date": str(now_on_phone().date()), "skipped": False}])
        until("round 3 is on the phone", lambda: mine()[0]["current_round"] == 3)
        for k in range(5):
            wait(1.6); shot(f"m_round_{k}")
        wait(4); tap("Done", exact=True, after=2); shot("m_round_3"); texts("round 3")
        section("a draw that everybody watches")
        h = group(3, "Draw Ajo", order=False, updated_at=now_on_phone().isoformat(timespec="seconds")); key2, pen2 = L.new_key(), L.new_key(); made.append((key2, pen2))
        post.lay_down(key2, pen2, 5, L.state(h, 5, "NGN", L.planned_draw(names, post.now() + 40000), door)); say(sh(f"am start -W -a android.intent.action.VIEW -d 'https://ovielinton-cpu.github.io/ajo/#{key2}' -n {pkg}/{pkg}.OpenFileActivity").replace("\n", " ")[:300]); until("joined by the https link", lambda: any(x["name"] == "Draw Ajo" for x in mine())); wait(3); tap("I only look on", after=2); shot("m_countdown"); texts("the countdown")
        given = [3, 0, 5, 1, 4, 2]; draw = L.held_draw({"id": "drawdraw"}, names, given, post.now() + 7000, ["January 2027", "February 2027", "March 2027", "April 2027", "May 2027", "June 2027"], ["Jan 2027", "Feb 2027", "Mar 2027", "Apr 2027", "May 2027", "Jun 2027"], [0, 1, 2, 3, 4, 5], "₦120,000", "30 Dec 2026, 1:00 PM", [(4.4 + 7 * k, 7.7 + 7 * k) for k in range(6)])
        post.lay_down(key2, pen2, 6, L.state(h, 6, "NGN", draw, door)); began = draw["at"] / 1000
        for k in range(13):
            wait(1.9); shot(f"m_draw_{k:02d}"); say(f"picture {k}: {post.now() / 1000 - began:.1f} s after the beginning")
        post.lay_down(key2, pen2, 7, L.state({**h, "order": [names[k] for k in given], "updated_at": now_on_phone().isoformat(timespec="seconds")}, 7, "NGN", draw, door)); wait(16); shot("m_draw_result"); texts("the result"); tap("Done", exact=True, after=5); shot("m_draw_after"); texts("after the draw")
        until("the order is on the phone", lambda: next(x for x in mine() if x["name"] == "Draw Ajo")["order"])
        section("the admin stops"); post.take_away(key2, pen2, 9); wait(16); to_end(); shot("m_stopped"); texts("stopped")
        section("a link that is wrong, and one without internet")
        say(sh(f"am start -W -a android.intent.action.VIEW -d 'lintonhub://ajo/{L.new_key()}' {pkg}").replace("\n", " ")[:200]); wait(4); shot("m_wrong_link")
        say(sh("cmd connectivity airplane-mode enable")); wait(3); sh(f"am force-stop {pkg}"); key3, pen3 = L.new_key(), L.new_key(); made.append((key3, pen3)); post.lay_down(key3, pen3, 1, L.state(group(4, "Later Ajo"), 1, "NGN", None, door))
        sh(f"am start -W -a android.intent.action.VIEW -d 'lintonhub://ajo/{key3}' {pkg}"); wait(14); shot("m_link_offline"); texts("offline"); say(sh("cmd connectivity airplane-mode disable")); until("it opens as soon as there is internet", lambda: any(x["name"] == "Later Ajo" for x in mine()), 90); wait(2); shot("m_link_later")

    def receipts():
        """What people really have: a screenshot, a PDF from the bank, a photo of an iPhone (HEIC), and a large photo that was taken sideways."""
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pillow-heif", "fpdf2"])
        import pillow_heif
        from fpdf import FPDF
        pillow_heif.register_heif_opener(); paper = Image.open(os.path.join(here, "live", "receipt.jpg")).convert("RGB")
        paper.resize((1080, 2160)).save("/tmp/screenshot.png")
        doc = FPDF(); doc.add_page(); doc.set_font("Helvetica", "B", 22); doc.cell(0, 16, "Transaction Receipt", new_x="LMARGIN", new_y="NEXT"); doc.set_font("Helvetica", "", 14)
        for line in ("Amount: NGN 20,000.00", "Sender: EMEKA TESTER", "Beneficiary: ADA TESTER", "Bank: Example Bank", "Status: Successful", "Reference: 000013261230104122"):
            doc.cell(0, 11, line, new_x="LMARGIN", new_y="NEXT")
        doc.add_page(); doc.cell(0, 11, "Page two: conditions"); doc.output("/tmp/bank.pdf")
        table = Image.effect_noise((4032, 3024), 60).convert("RGB"); small = paper.resize((1300, 2600)).rotate(90, expand=True); table.paste(small, (700, 860))  # the phone was held upright: turned by its EXIF note
        table.save("/tmp/photo.heic", quality=70)
        import pillow_heif.as_plugin as ap
        ap._get_orientation_for_encoder = lambda info: 6; table.save("/tmp/turned.heic", quality=70); say("the turned HEIC:", Image.open("/tmp/turned.heic").size, open("/tmp/turned.heic", "rb").read().count(b"irot")); e = Image.Exif(); e[0x0112] = 6; table.save("/tmp/sideways.jpg", quality=92, exif=e)
        files = ("photo.heic", "turned.heic", "sideways.jpg", "bank.pdf")
        for f in files:
            say(f, os.path.getsize("/tmp/" + f) // 1000, "kB"); adb("push", "/tmp/" + f, "/sdcard/Download/" + f); sh(f"am broadcast -a android.intent.action.MEDIA_SCANNER_SCAN_FILE -d file:///sdcard/Download/{f}")
        key, pen, (secret, door), n = L.new_key(), L.new_key(), L.new_door(), 100; made.append((key, pen))
        g = group(2, "Family Ajo", updated_at=now_on_phone().isoformat(timespec="seconds")); post.lay_down(key, pen, L.next_number(n, post.now()), L.state(g, L.next_number(n, post.now()), "NGN", None, door, False, "₦", "Ajo"))
        seed(pkg, people([], live_notes="off")); sh(f"am force-stop {pkg}"); sh(f"am start -W -a android.intent.action.VIEW -d 'lintonhub://ajo/{key}' {pkg}"); until("joined", lambda: mine(), 60); wait(3); tap("Emeka", exact=True, after=4)
        for f in files:
            section(f); to_top(); tap("I have paid", after=2); tap("Add the receipt", after=5); shot("r_chooser_" + f.split(".")[0])
            if not find(f):
                for way in ("Show roots", "Downloads"):
                    tap(way, after=2.5)
            began = time.time(); tap(f, after=1); until("the preview", lambda: find("Send", exact=True), 40); wait(1); shot("r_preview_" + f.split(".")[0]); texts("preview")
            had = (next(iter(post.listen(key).values()), None) or {}).get("slip", {}).get("2"); tap("Send", exact=True, after=1)
            got = until("it has arrived", lambda: (next(iter(post.listen(key).values())).get("slip", {}).get("2") or had) != had and L.open_receipt(secret, post.receipt(key, next(iter(post.listen(key))))), 60)
            if got:
                say("the admin sees", L.safe_picture(got), len(got) // 1000, "kB"); open(os.path.join(p.OUT, "got_" + f.split(".")[0] + ".jpg"), "wb").write(got)
            say("the app's memory:", sh(f"dumpsys meminfo {pkg} | grep 'TOTAL PSS'")); wait(2); to_top(); tap("I have not paid yet", after=3)

    def bells(label):
        """Has the phone been asked to ring for a draw?"""
        kept = re.sub(r"&quot;", '"', sh(f"cat /data/data/{pkg}/shared_prefs/nfh_reminders.xml 2>/dev/null; grep -l 'the draw is at' /data/data/{pkg}/shared_prefs/*.xml /data/data/{pkg}/databases/* /data/data/{pkg}/files/* 2>/dev/null"))
        say(label, "| alarms of the app:", len(re.findall(r"tag=.*" + re.escape(pkg), sh("dumpsys alarm"))), "|", re.findall(r'"title":"[^"]*draw[^"]*"', kept)[:3] or kept[-300:])

    def witness():
        section("the admin: from the names to the link")
        seed(pkg, people([group(7, "Office Ajo", order=False)])); start(pkg, "w_app", (9,)); tap("Ajo", exact=True, after=3); to_end(); shot("w_page"); bells("before")
        tap("Draw the order live", after=2); shot("w_review"); tap("Looks good, continue", after=1.5); shot("w_who"); texts("who shall watch")
        tap("All members, on their own phones", after=1.5); shot("w_live"); tap("Go live", exact=True, after=6); shot("w_when"); texts("when")
        entry = until("live", lambda: next(iter(book().values()), None))
        if not entry:
            return
        key = entry["key"]; made.append((key, entry["pen"])); tap("In 15 minutes", after=3.5); shot("w_tell"); texts("tell them"); plan = post.fetch(key).get("draw"); say(f"planned for in {(plan['at'] - post.now()) / 60000:.1f} min, drawn already:", "given" in plan)
        tap("Another app", after=5); shot("w_sheet"); texts("the phone's sheet"); back(2); wait(2); shot("w_countdown"); texts("the countdown"); bells("planned")
        tap("Start the draw now", after=2); shot("w_nobody"); texts("nobody is in"); say("not drawn:", "given" not in post.fetch(key)["draw"]); tap("In 5 minutes", after=3.5); shot("w_again"); plan = post.fetch(key)["draw"]; say(f"planned for in {(plan['at'] - post.now()) / 60000:.1f} min"); tap("Close", exact=True, after=1.5); bells("in 5 minutes: nobody is reminded")
        dev = L.new_key(12); post.say(key, dev, {"me": "Bola", "paid": {}, "app": "2.1"}); until("the admin sees that Bola is in", lambda: find("1 of 6 members are in")); shot("w_bola")
        tap("Start the draw now", after=0.2); drawn = until("every phone has the draw", lambda: (lambda d: d if "given" in d else None)(post.fetch(key)["draw"]))
        if drawn:
            say(f"that is {(drawn['at'] - post.now()) / 1000:.1f} s before it begins"); began = drawn["at"] / 1000
            for k in range(6):
                wait(4); shot(f"w_draw_{k}"); say(f"picture {k}: {post.now() / 1000 - began:.1f} s after the beginning")
            for _ in range(12):
                if find("Done", exact=True):
                    break
                wait(3)
            shot("w_result"); texts("the result"); want = [names[k] for k in drawn["given"]]; say("the same order here and for everybody:", next(iter(mine()))["order"] == want == post.fetch(key)["group"]["order"], want); tap("Done", exact=True, after=3); shot("w_after"); bells("after the draw")
        section("a member with the app closed: reminded ten minutes before")
        h = group(8, "Evening Ajo", order=False, updated_at=now_on_phone().isoformat(timespec="seconds")); key2, pen2 = L.new_key(), L.new_key(); made.append((key2, pen2)); at = post.now() + 11.6 * 60000
        post.lay_down(key2, pen2, 5, L.state(h, 5, "NGN", L.planned_draw(names, at), L.new_door()[1], False, "₦", "Ajo")); seed(pkg, people([], live_notes="off")); sh(f"am force-stop {pkg}")
        sh(f"am start -W -a android.intent.action.VIEW -d 'lintonhub://ajo/{key2}' {pkg}"); until("joined", lambda: mine(), 60); wait(3); tap("Emeka", exact=True, after=4); shot("w_member"); texts("a member sees"); bells("planned")
        __import__("phone").key(3, 2); sh(f"am kill {pkg}"); wait(2); say("the app is", sh(f"pidof {pkg}") or "closed")
        got = until("the phone rings", lambda: re.search(r"[^\n]*draw at[^\n]*", sh("dumpsys notification --noredact")), 720); say(f"{(at - post.now()) / 60000:.1f} min before the draw:", got and got.group(0).strip()[:160]); notices("the shade")
        sh("cmd statusbar expand-notifications"); wait(2); shot("w_shade"); texts("the shade"); tap("draw at", after=9); shot("w_opened"); texts("after a tap")
        post.lay_down(key2, pen2, 6, L.state(h, 6, "NGN", None, L.new_door()[1], False, "₦", "Ajo")); until("called off, on the phone too", lambda: not next(iter(book().values())).get("draw")); wait(2); shot("w_off"); bells("called off")

    def go_live(title, n, **more):
        """A group of this phone goes live. Its key and its pen."""
        seed(pkg, people([group(n, title)], live_notes="on", **more)); start(pkg, "t_app", (9,)); tap("Ajo", exact=True, after=3)
        for _ in range(5):
            if find("Go live", exact=True):
                break
            swipe_up(420)
        tap("Go live", exact=True, after=2); tap("Go live", exact=True, after=6); entry = until("live", lambda: next(iter(book().values()), None))
        if entry:
            made.append((entry["key"], entry["pen"])); tap("Close", exact=True, after=3)
        return entry

    def team_admin():
        section("somebody joins: the admin's phone says welcome, and the members' phones get to know it")
        entry = go_live("Office Ajo", 6)
        if not entry:
            return
        key, acct = entry["key"], lambda number, **more: {"bank": "OPay", "number": number, "name": "BOLA TESTER", "at": now_on_phone().isoformat(timespec="seconds"), **more}
        dev = L.new_key(12); post.say(key, dev, {"me": "Bola", "paid": {}, "app": "2.2"}); to_top(); until("welcome", lambda: find("Welcome, Bola"), 60); shot("t_welcome"); texts("the admin's page"); say("who joined, for everybody:", until("in the place", lambda: post.fetch(key).get("joined")))
        section("a bank account that the member typed in"); post.say(key, dev, {"me": "Bola", "paid": {}, "acct": acct("8011111111"), "app": "2.2"}); until("it waits for the admin", lambda: find("8011111111"), 60); shot("t_account"); texts("it waits"); say("not in the group yet:", post.fetch(key)["group"].get("accounts"))
        tap("Not right", exact=True, after=2); shot("t_not_right"); until("refused", lambda: post.fetch(key).get("refused")); wait(3); say("gone from the page:", not find("8011111111"))
        wait(2); post.say(key, dev, {"me": "Bola", "paid": {}, "acct": acct("8012345678"), "app": "2.2"}); until("typed again", lambda: find("8012345678"), 60)
        other = L.new_key(12); post.say(key, other, {"me": "Bola", "paid": {}, "acct": acct("9999999999", at="2030-01-01T00:00:00"), "app": "2.2"}); until("a second phone says to be Bola", lambda: find("2 phones say"), 60); shot("t_two_phones"); texts("two phones"); post.say_goodbye(key, other); until("the right one again", lambda: find("8012345678"), 60)
        tap("Approve", exact=True, after=2); until("approved, for everybody", lambda: (post.fetch(key)["group"].get("accounts") or {}).get("Bola")); shot("t_approved")
        section("a payment, and its proof"); post.say(key, dev, {"me": "Bola", "paid": {"2": stamp()}, "app": "2.2"}); to_top(); until("Bola says so", lambda: find("Confirm", exact=True), 60); tap("Confirm", exact=True, after=2); got = until("the time is written down", lambda: post.fetch(key)["group"].get("paid_on")); say("paid on:", got)
        import finance_logic
        say("the receipt:", finance_logic.ajo_receipt(finance_logic.clean_ajo_group(post.fetch(key)["group"]), "Bola", 2))
        for _ in range(3):
            swipe_up(300)
        shot("t_list"); hit = [c for t, c, _b in p.nodes() if t.startswith("Bola")]; say("Bola stands at", hit)
        to_top(); swipe_up(250); hit = [c for t, c, _b in p.nodes() if t == "Bola" or t.startswith("Bola\n")]
        if hit:
            sh(f"input tap {hit[0][0]} {hit[0][1]}"); wait(2); shot("t_member"); texts("the member's window"); tap("Payment receipt", after=3); shot("t_receipt"); texts("the receipt"); tap("Share", exact=True, after=6); shot("t_shared"); say("in front:", front()); key_back = __import__("phone").key; key_back(4, 2); tap("Close", exact=True, after=1.5)
        section("the same with the app closed"); wait(2); say("handed over:", sh(f"cat /data/data/{pkg}/shared_prefs/nfh_live.xml")[-500:]); __import__("phone").key(3, 2); sh(f"am kill {pkg}"); wait(2); say("the app is", sh(f"pidof {pkg}") or "closed"); look_now("nothing new")
        third = L.new_key(12); post.say(key, third, {"me": "Emeka", "paid": {}, "app": "web"}); look_now("Emeka has joined"); look_now("not twice"); post.say(key, third, {"me": "Emeka", "paid": {"2": stamp()}, "acct": {**acct("7011111111"), "name": "EMEKA T"}, "app": "web"}); look_now("Emeka typed in an account, and has paid")
        sh("cmd statusbar expand-notifications"); wait(2); shot("t_shade"); texts("the shade"); tap("Tap to confirm it", after=9) or tap("Office Ajo", after=9); shot("t_opened"); texts("after a tap")

    def team_member():
        section("joining: the welcome, and my own bank account")
        key, pen, (secret, door), n, more = L.new_key(), L.new_key(), L.new_door(), [100], {}; made.append((key, pen))
        g = group(5, "Family Ajo", updated_at=now_on_phone().isoformat(timespec="seconds"), accounts={"Ada": {"bank": "GTBank", "number": "0123456789", "name": "ADA TESTER"}})

        def lay(**change):
            n[0] = L.next_number(n[0], post.now()); g["updated_at"] = now_on_phone().isoformat(timespec="seconds")
            for k in ("joined", "refused"):
                if k in change:
                    more[k] = change.pop(k)
            g.update(change); post.lay_down(key, pen, n[0], L.state(g, n[0], "NGN", None, door, False, "₦", "Ajo", **more))
        lay(); seed(pkg, people([])); sh(f"am force-stop {pkg}"); sh(f"am start -W -a android.intent.action.VIEW -d 'lintonhub://ajo/{key}' {pkg}"); until("joined", lambda: mine(), 60); wait(3); shot("u_who"); texts("who am I")
        tap("Emeka", exact=True, after=.3)
        for k in range(4):
            shot(f"u_welcome_{k}"); wait(.5)
        texts("the welcome"); tap("Type your bank account", after=2); shot("u_form"); texts("the form"); said = lambda: next(iter(post.listen(key).values()), {})
        type_into(0, "7011111111"); type_into(1, "opa", 1.5); shot("u_form_bank"); texts("the banks"); tap("OPay", exact=True, after=1); type_into(2, "EMEKA%sTESTER"); shot("u_form_filled"); say("typed:", boxes()); back(1.5) if not find("Save", exact=True) else None
        tap("Save", exact=True, after=2); say("the admin gets:", until("sent", lambda: said().get("acct"))); shot("u_sent"); texts("sent"); tap("Yes, tell me", after=3); shot("u_waits"); texts("it waits")
        lay(refused={"Emeka": (said().get("acct") or {}).get("at", "")}); until("refused", lambda: find("did not approve"), 60); shot("u_refused"); texts("not approved"); tap("Change", exact=True, after=2); tap("Save", exact=True, after=2); until("typed again", lambda: not find("did not approve"), 30)
        lay(accounts={**g["accounts"], "Emeka": {"bank": "OPay", "number": "7011111111", "name": "EMEKA TESTER"}}); until("approved", lambda: not next(iter(book().values())).get("acct"), 60); wait(.5); shot("u_approved"); texts("approved")
        section("somebody else joins"); lay(joined={"Sani": stamp(), "Emeka": stamp()}); until("welcome, Sani", lambda: find("Welcome, Sani"), 60); shot("u_sani"); texts("welcome, Sani")
        section("paid, the bank's receipt afterwards, and the proof"); to_top(); tap("I have paid", after=2); tap("Without a receipt", after=2.5); until("the admin hears it", lambda: said().get("paid")); shot("u_paid"); tap("Add the receipt", after=5); shot("u_chooser")
        if not find("receipt.jpg"):
            for way in ("Show roots", "Downloads"):
                if find(way):
                    tap(way, after=2.5)
        tap("receipt.jpg", after=5); shot("u_preview"); tap("Send", exact=True, after=2); say("the admin can open it:", L.safe_picture(until("the receipt has arrived", lambda: L.open_receipt(secret, post.receipt(key, next(iter(post.listen(key))))), 60) or b"")); wait(2); shot("u_slip"); texts("with the receipt")
        lay(payments={"2": {"Chidi": True, "Emeka": True}}, paid_on={"2": {"Emeka": stamp()}}); until("confirmed", lambda: mine()[0]["payments"]["2"].get("Emeka"), 60); wait(1); shot("u_confirmed"); tap("My receipt", after=3); shot("u_proof"); texts("the proof"); tap("Share", exact=True, after=6); shot("u_proof_shared"); say("in front:", front()); __import__("phone").key(4, 2); tap("Close", exact=True, after=1.5)
        to_end(); shot("u_low"); texts("the lower card")
        section("the app is closed"); wait(2); say("handed over:", sh(f"cat /data/data/{pkg}/shared_prefs/nfh_live.xml")[-500:]); __import__("phone").key(3, 2); sh(f"am kill {pkg}"); wait(2); say("the app is", sh(f"pidof {pkg}") or "closed")
        lay(joined={"Sani": stamp(), "Emeka": stamp()}); look_now("nothing new"); lay(joined={"Sani": stamp(), "Emeka": stamp(), "Bola": stamp(), "Funmi": stamp()}); look_now("Bola and Funmi have joined"); look_now("not twice"); sh("cmd statusbar expand-notifications"); wait(2); shot("u_shade"); tap("have joined", after=9); shot("u_opened"); texts("after a tap")

    for step in (receipts,) if what.startswith("receipts") else (witness,) if what.startswith("witness") else (team_member,) if what.startswith("member") else (team_admin, team_member) if what.startswith("team") else (as_admin, as_member, closed, closed_admin):
        guarded(step); logs(step.__name__)
    for key, pen in made:  # nothing stays online
        try:
            post.take_away(key, pen, L.next_number(0, post.now()) + 5)
        except Exception as ex:
            say("could not clear", ex)
    place.kill()


def weather_run():
    """The weather: first with the real service, then a made-up forecast for the notices at 7 in the morning and for the widget."""
    import datetime
    here = os.path.dirname(os.path.abspath(__file__)); sys.path.append(os.path.join(here, "live"))
    import fake_weather, towns, weather
    name, pkg = ("new", PERSONAL) if what.endswith("_new") else ("play", PLAY)
    prepare(); install(apk(name), pkg); now0 = now_on_phone()

    def people(**more):
        return data(now_on_phone(), dict({"motion_effects": "off", "whats_new_seen": "2.2", "reminders_shown_on": str(now_on_phone().date()), "alarms_since": "2026-12-01T00:00:00", "notify_asked": "1", "ajo_groups": "[]", "home_tools": json.dumps(["weather", "calendar", "debts", "search"])}, **more))

    def until(label, test, most=40):
        began = time.time()
        while time.time() - began < most:
            try:
                got = test()
            except Exception:
                got = None
            if got:
                say(f"{label}: after {time.time() - began:.1f} s"); return got
            time.sleep(0.5)
        say(f"NEVER: {label}"); return None
    kept = lambda: json.loads(saved(pkg, "weather_now") or "{}")
    clock = lambda: now_on_phone().replace(tzinfo=datetime.timezone(datetime.timedelta(hours=1))).timestamp()  # (the phone is in Lagos)

    def made_up(rule=None, hot=None, old=0, work=None, **more):
        """Seeds: home in Amuwo-Odofin, and work in Apapa when there is a rule for it; with forecasts that were asked for so many hours ago. hot: the day
        (1: tomorrow) that is very hot at home and at work."""
        of = {t.name: t for t in towns.states("NG")["Lagos State"]}; places, known = [], {}
        for name, tag, rule in (("Amuwo-Odofin", "home", rule), ("Apapa", "work", work)):
            if tag == "work" and work is None:
                continue
            place = {**towns.to_keep(of[name]), "tag": tag if work else ""}; real = weather.town(place); now = clock()
            asked = now - old * 3600; first = int(asked // 3600); k = weather.read(fake_weather.made_up(asked, rule=(lambda h, r=rule: r(h - first)) if rule else None, humid=50.0, **more), asked); k.update(next=int(now + 500 * 3600), of=weather.spot(real))
            if hot is not None:
                day = now_on_phone().date() + datetime.timedelta(days=hot)
                for s in k["steps"]:
                    if weather.local(real, s[0]).date() == day and 10 <= weather.local(real, s[0]).hour <= 17:
                        s[1], s[2] = 38.5, 52
            places.append(place); known[weather.spot(real)] = k
        return {"weather_town": json.dumps(places), "weather_now": json.dumps(known)}

    def the_real_one():
        section("the real weather: home and work, by state and local government")
        seed(pkg, people()); start(pkg, "r_home", (9,)); scroll_to("When will it rain?", dp=220); shot("r_invitation"); tap("When will it rain?", after=3); shot("r_states"); texts("the states"); scroll_to("Lagos State", exact=True); shot("r_states2"); tap("Lagos State", exact=True, after=2)
        shot("r_lga"); texts("the local governments"); tap("Amuwo-Odofin", after=.5); until("the forecast for home is there", lambda: len(kept()) == 1, 60); wait(2); shot("r_page"); texts("the page")
        tap("Add a place", after=2); shot("r_add"); tap("Work", exact=True, after=2.5); shot("r_work_lga"); tap("Apapa", exact=True, after=.5); k = until("both forecasts are there", lambda: len(kept()) == 2 and kept(), 60) or kept(); wait(2); shot("r_work"); texts("the page of the work place")
        for spot, x in k.items():
            say(spot, f"asked {clock() - x['asked']:.0f} s ago, the next one in {(x['next'] - x['asked']) / 3600:.2f} h, made {x['mod']}, {len(x['steps'])} steps, {sum(1 for s in x['steps'] if s[7] == 1)} of them hour by hour; the first:", x["steps"][:2], "the last:", x["steps"][-1])
        say("the places:", [(p.get("name"), p.get("state"), p.get("tag")) for p in json.loads(saved(pkg, "weather_town") or "[]")])
        for n in range(3):
            shot(f"r_moves_{n}"); wait(1.1)
        say("memory:", sh(f"dumpsys meminfo {pkg} | grep 'TOTAL PSS'")); swipe_up(430); shot("r_hours"); swipe_up(430); shot("r_days"); swipe_up(600); swipe_up(600); shot("r_low"); texts("the lowest part")
        tap("Home", exact=True, after=3); scroll_to("Work, Apapa", dp=220); shot("r_strip"); texts("Home"); tap("Home, Amuwo", after=4); shot("r_home_page"); logs("real")
        section("opened again, without internet: nothing is asked for before the time"); asked = lambda: sorted((a, x["asked"]) for a, x in kept().items()); was = asked(); say(sh("cmd connectivity airplane-mode enable")); wait(2); sh(f"am force-stop {pkg}"); start(pkg, "r_offline", (10,)); swipe_up(200); shot("r_offline_home"); say("the same forecasts:", was and asked() == was); say(sh("cmd connectivity airplane-mode disable")); wait(6)
        sh(f"am force-stop {pkg}"); start(pkg, "r_again", (14,)); say("still the same, with internet:", was and asked() == was)
        section("other kinds of weather, with a made-up forecast"); seed(pkg, people(**made_up(rule=lambda n: ("clearsky", 0.0), cloud=2.0))); start(pkg, "s_still", (9,)); tap("Weather", exact=True, after=4); shot("s_still")  # (while the sky moves, Android can't say where things are)
        for tag, rule, more in (("thunder", lambda n: ("heavyrainshowersandthunder", 9.0) if n < 3 else ("cloudy", 0.0), dict(cloud=97.0, mean=25, swing=2)), ("rain", lambda n: ("rain", 2.0), dict(cloud=97.0, mean=25, swing=2)), ("clear", lambda n: ("clearsky", 0.0), dict(cloud=2.0))):
            seed(pkg, people(motion_effects="on", **made_up(rule=rule, **more))); start(pkg, "s_" + tag, (9,)); tap_again("Weather", after=4)
            for n in range(6):
                shot(f"s_{tag}_{n}"); wait(.35)
            frames(pkg, 4, tag)
        logs("scenes")

    def mornings():
        section("at 7 in the morning: rain tomorrow at work, and the day after is very hot at both")
        d = people(weather_morning="on", weather_hot="on", **made_up(rule=lambda n: ("fair", 0.0), work=lambda n: ("rain", 2.2) if 15 <= weather.local(weather.town(towns.to_keep(towns.of_country("NG")[0])), int(clock() // 3600) + n).hour < 18 and 8 < n < 33 else ("fair", 0.0), hot=2))
        seed(pkg, d)
        if name == "new":
            sh(f"cmd appops set {pkg} SCHEDULE_EXACT_ALARM allow")
        start(pkg, "m_app", (12,)); handed = json.loads(saved(pkg, "phone_alarms") or "{}"); say("handed over:", {k: v for k, v in handed.items() if k.startswith("weather")}); tap("Weather", exact=True, after=4); swipe_up(900); swipe_up(900); swipe_up(900); shot("m_switches"); texts("the switches")
        key(3, 2); sh(f"am kill {pkg}")
        for days in (1, 2):
            at = (now0 + datetime.timedelta(days=days)).replace(hour=6, minute=58, second=40); sh(at.strftime("date %m%d%H%M%Y.%S")); wait(3); say("the phone's time:", now_on_phone()); end = time.time() + 900; came = None
            while time.time() < end and not came:
                wait(4); x = sh("dumpsys notification --noredact"); came = [t for _k, t in re.findall(r"android\.(title|text)=(?:String|SpannableString) \((.*?)\)\n", x.split("Archive")[0]) if any(w in t for w in ("rain", "Rain", "hot", "umbrella", "water"))]
            say(f"day {days}:", came or "NOTHING CAME", "at", now_on_phone(), "| process", sh(f"pidof {pkg}") or "closed"); sh("cmd statusbar expand-notifications"); wait(2); shot(f"m_shade_{days}")
            if days == 1:
                tap("At work", after=10); shot("m_opened"); texts("after a tap"); key(3, 2); sh(f"am kill {pkg}")
            sh("cmd statusbar collapse; service call notification 1")
        sh(now0.strftime("date %m%d%H%M%Y.%S")); wait(3); logs("mornings")

    def on_the_widget():
        section("the widget, with home and work on it")
        later = lambda n: ("heavyrainshowersandthunder", 7.0) if 4 <= n < 7 else ("fair", 0.0) if n < 2 else ("partlycloudy", 0.0); dry = lambda n: ("fair", 0.0) if n < 2 else ("partlycloudy", 0.0)
        seed(pkg, people(**made_up(rule=dry, work=later))); start(pkg, "w_app", (10,)); tap("Tools", exact=True, after=2)
        for _ in range(5):
            at = find("on your phone's own screen")
            if at and at[1][1] < p.size()[1] * .8:
                break
            swipe_up(400)
        tap("on your phone's own screen", after=4); shot("w_asked")
        for label in ("ADD AUTOMATICALLY", "Add automatically", "Add to home screen", "Add to Home screen", "Add"):
            if find(label, exact=True):
                tap(label, exact=True, after=3); break

        def look(tag):
            key(3, 2)
            if not find("Add income or expense"):
                w, h, _k = p.size(); sh(f"input swipe {round(w * .9)} {h // 2} {round(w * .1)} {h // 2} 250"); wait(2)
            shot("w_" + tag); texts("the widget, " + tag)
        look("now"); sh(f"am kill {pkg}"); now = now_on_phone()
        sh((now + datetime.timedelta(hours=1)).replace(minute=59, second=20).strftime("date %m%d%H%M%Y.%S")); wait(4); look("before_the_hour"); before = [t for t in texts("before") if "°" in t]
        wakes = lambda: re.findall(r"when=(\S+ \S+|\+?\S+)|origWhen[ =](\S+ \S+)", sh(f"dumpsys alarm | grep -A6 'tag=.*MoneyWidget' | grep -i when"))[:3]; first = wakes(); say("the widget wakes up:", first)
        for _ in range(14):
            wait(18); after = [t for t, _c, _b in __import__("phone").nodes() if "°" in t]
            if after != before or wakes() != first:
                break
        say("painted again by itself:", after != before, "| woken up:", wakes() != first, wakes(), "at", now_on_phone()); look("an_hour_later"); tap("Work", exact=True, after=8) or tap("Work", after=8); shot("w_tapped"); texts("after a tap on the weather of the work place"); key(3, 2); tap("Home", exact=True, after=6); shot("w_tapped_home"); texts("after a tap on home")
        key(3, 2); sh((now + datetime.timedelta(days=4)).strftime("date %m%d%H%M%Y.%S")); wait(5); look("run_out"); sh(now.strftime("date %m%d%H%M%Y.%S")); wait(3)
        section("nothing written down yet, and large letters")
        seed(pkg, people(money_transactions_1="[]", quiet_days="[]", **made_up(rule=dry, work=later))); start(pkg, "w_none", (9,)); wait(3); look("nothing_yet")
        for scale in ("1.15", "1.3"):
            sh(f"settings put system font_scale {scale}"); wait(5); sh(f"am broadcast -a nfh.NEW_DAY -n {pkg}/{pkg}.MoneyWidget"); wait(4); look("letters_" + scale)
        sh("settings put system font_scale 1.0"); wait(3); seed(pkg, people(**made_up(rule=later))); start(pkg, "w_one", (9,)); wait(3); look("one_place"); logs("widget")
    for step in (the_real_one, mornings, on_the_widget):
        guarded(step)


def mini_run():
    """The widget alone (phone_test/mini): how it looks in several sizes, and whether it moves."""
    import datetime
    prepare(); pkg = "com.linton.mini"; install(apk("mini"), pkg)
    today = now_on_phone().date(); later = lambda n: str(today + datetime.timedelta(days=n))
    news = {"state": "ok", "net": 273300.0, "free": 212760.0, "until": str((today.replace(day=28) + datetime.timedelta(days=4)).replace(day=1) - datetime.timedelta(days=1)), "step": 10.0, "front": "₦", "hide": False, "streak": 10, "last": str(today), "used": 50,
            "rates": {"day": later(-1), "own": "NGN", "list": [["USD", "🇺🇸", 1393.86, 0.0021], ["EUR", "🇪🇺", 1486.66, -0.0008], ["GBP", "🇬🇧", 1780.36, 0.0]]}, "worlds": "13 of 22 worlds", "still": False,
            "lines": [["👑", "Family Ajo: Emeka collects", later(3), "", "Ajo Groups"], ["⏰", "Send money to mum", later(1), "9:00 AM", "Home"], ["🤝", "Sani owes you ₦12,500", later(-2), "", "Debts"], ["⏰", "Service the generator", later(6), "", "Home"]]}
    def look(tag, sizes, n=1, **more):
        words = json.dumps({**news, **more}, ensure_ascii=False)
        sh(f"am force-stop {pkg}"); adb("shell", f"am start -W -n {pkg}/.Look --es sizes '{sizes}' --es news '{words}'"); wait(3)
        for k in range(n):
            shot(f"{tag}_{k}" if n > 1 else tag); wait(1.5)
    section("sizes"); look("sizes_big", "370x300,370x255"); look("sizes_more", "370x212,370x180,370x118,370x92,200x92"); look("small", "316x83,316x95,361x95,361x83,280x83,240x83,316x68"); look("small_hidden", "316x83,361x95", hide=True, net=0, free=0, used=-1); look("small_empty", "316x83,361x95", state="none", net=0, free=0, lines=[], used=-1, streak=0, last="", rates={}); look("moves", "370x300", 7)
    section("hidden, nothing yet, plans, over"); look("hidden", "370x300,370x255", hide=True, net=0, free=0, used=-1); look("nothing", "370x300", state="none", net=0, free=0, lines=[], used=-1, streak=0, last=""); look("still", "370x300,370x90", still=True)
    section("times of the day")
    for hour in ("0730", "1830", "2230"):
        sh(f"date {now_on_phone().strftime('%m%d')}{hour}"); look(f"at_{hour}", "370x300,370x90")
    section("large letters"); sh("settings put system font_scale 1.3"); wait(3); look("letters", "370x300,370x90"); look("letters_small", "316x83,316x95,361x110"); sh("settings put system font_scale 1.0")
    section("the preview"); sh(f"am force-stop {pkg}"); sh(f"am start -W -n {pkg}/.Look --es sizes 370x300"); wait(3); shot("preview")
    section("cost"); look("cost", "370x300"); say(sh(f"dumpsys gfxinfo {pkg} | grep -E 'Total frames|Janky frames|percentile' | head -8")); say(sh(f"top -b -n 3 -d 2 | grep -E 'linton|surfaceflinger' | head -8"));
    say(sh("logcat -d -t 400 | grep -iE 'RemoteViews|AndroidRuntime|nfh_|VectorDrawable|ProgressBar' | tail -15"))


def mini_rain_run():
    """The widget alone, with the weather of one place and of two, in several sizes."""
    import datetime
    prepare(); pkg = "com.linton.mini"; install(apk("mini"), pkg)
    now = now_on_phone(); today = now.date(); later = lambda n: str(today + datetime.timedelta(days=n)); hour = int(now.replace(tzinfo=datetime.timezone(datetime.timedelta(hours=1))).timestamp() // 3600)
    hours = lambda *x: [[hour + n, *x] for n in range(-2, 4)]
    place = lambda name, town, at, *x: {"name": name, "town": town, "at": at, "hours": hours(*x)}
    HOME = place("Home", "Amuwo-Odofin", "6.47,3.28", "fair_day", "33\u00b0", "No rain today", "34\u00b0 / 26\u00b0", 0, "No rain"); WORK = place("Work", "Apapa", "6.45,3.36", "thunder", "31\u00b0", "Thunderstorm from 4 PM", "32\u00b0 / 25\u00b0", 1, "Thunder at 4 PM")
    PH = place("Port Harcourt", "Port Harcourt", "4.78,7.01", "pour", "26\u00b0", "Heavy rain till 6 PM", "27\u00b0 / 23\u00b0", 1, "Rain till 6 PM"); ABUJA = place("Abuja", "Abuja", "9.06,7.49", "clear_day", "40\u00b0", "Feels like 44\u00b0", "41\u00b0 / 29\u00b0", 0, "Feels 44\u00b0")
    OLD = {**WORK, "hours": []}
    news = {"state": "ok", "net": 273300.0, "free": 212760.0, "until": str((today.replace(day=28) + datetime.timedelta(days=4)).replace(day=1) - datetime.timedelta(days=1)), "step": 10.0, "front": "₦", "hide": False, "streak": 10, "last": str(today), "used": 50,
            "rates": {"day": later(-1), "own": "NGN", "list": [["USD", "🇺🇸", 1393.86, 0.0021], ["EUR", "🇪🇺", 1486.66, -0.0008], ["GBP", "🇬🇧", 1780.36, 0.0]]}, "worlds": "13 of 22 worlds", "still": False,
            "lines": [["👑", "Family Ajo: Emeka collects", later(3), "", "Ajo Groups"], ["⏰", "Send money to mum", later(1), "9:00 AM", "Home"]]}

    def look(tag, sizes, *places):
        words = json.dumps({**news, "weather": {"places": list(places)}}, ensure_ascii=False)
        sh(f"am force-stop {pkg}"); adb("shell", f"am start -W -n {pkg}/.Look --es sizes '{sizes}' --es news '{words}'"); wait(3); shot(tag)
    section("home and work"); look("two_big", "370x300,370x255", HOME, WORK); look("two_mid", "340x300,316x300", HOME, WORK); look("two_narrow", "290x300,250x300", HOME, WORK); look("two_low", "370x212,370x180,316x95,361x95,240x83", HOME, WORK); look("two_long", "370x300,316x300", PH, ABUJA); look("one", "370x300,316x300", WORK); look("one_gone", "370x300,316x300", OLD); look("half_gone", "370x300,316x300", OLD, HOME)
    section("large letters"); sh("settings put system font_scale 1.3"); wait(3); look("letters", "370x300,316x300", HOME, WORK); look("letters_long", "370x300,316x300", PH, ABUJA); sh("settings put system font_scale 1.0")
    say(sh("logcat -d -t 400 | grep -iE 'RemoteViews|AndroidRuntime|nfh_|VectorDrawable' | tail -15"))


def cash_run():
    """The Petty Cash Book on a phone: the update from the version people have, the window "New", the whole sheet of the man with
    the poultry written down by finger and keyboard, sent to partners, and still there after the app was closed."""
    name, pkg = ("new", PERSONAL) if what == "cash_new" else ("play", PLAY)
    prepare(); say("the phone is on for", sh("cat /proc/uptime").split(".")[0], "s")
    now = now_on_phone(); today = now.date(); day = lambda n: str(today - __import__("datetime").timedelta(days=n))
    people = lambda **more: data(now, dict({"motion_effects": "off", "whats_new_seen": "2.1", "reminders_shown_on": str(today), "month_todos": "[]"}, **more))
    books = lambda: json.loads(saved(pkg, "cash_books") or "[]")
    sh("settings put secure show_ime_with_hard_keyboard 1")

    def field(caption, words, keep_open=""):
        """Taps the box under its caption, and types."""
        at = find(caption)
        if not at:
            return say("NO FIELD", caption)
        _w, _h, k = p.size(); x, y = at[2][0] + 60 * k, at[2][3] + 26 * k
        if at[2][3] - at[2][1] > 40 * k:  # the caption and its box are one
            y = at[2][3] - 24 * k
        sh(f"input tap {round(x)} {round(y)}"); wait(1.6); sh(f"input text '{words}'"); wait(0.8)
        if keep_open:
            shot(keep_open)
        key(111, 0.8)  # Escape: the keyboard goes

    def open_tool():
        tap("Tools", exact=True, after=2.5); shot("tools"); tap("Petty Cash Book", after=4)

    def the_update():
        section("the version people have now, then the new one over it")
        install(apk("oldplay" if name == "play" else "old"), pkg); seed(pkg, people()); start(pkg, "old", (10,)); before = saved(pkg, "money_transactions_1"); sh(f"am force-stop {pkg}")
        install(apk(name), pkg); start(pkg, "updated", (5, 10)); say("all entries are kept:", bool(before) and before == saved(pkg, "money_transactions_1"), len(json.loads(before or "[]")))
        texts("what is new"); tap("Cash book", exact=True, after=4); shot("first"); texts("the empty page"); logs("update")

    def the_sheet():
        section("the sheet, written down by hand")
        at, (_w, _h, k) = find("Look at an example first"), p.size()
        sh(f"input tap {at[1][0]} {round(at[1][1] - 55 * k)}"); wait(2.5); shot("form"); texts("a new book")
        field("What is it for?", "Broilers", "form_keyboard"); field("Your capital", "600000"); field("How many?", "100", "form_keyboard2"); tap("birds", exact=True, after=1); shot("form_full"); tap("Start", exact=True, after=3); shot("started"); texts("the new book"); say(books())
        for item, amount in (("Food", 20000), ("Birds", 100000), ("Drugs", 10000), ("Transport", 2000), ("Wood", 6000)):
            if item == "Food":
                tap("Expense", exact=True, after=2); shot("expense")
            tap(item, exact=True, after=1.6)
            if item == "Food":
                shot("expense_keyboard")
            sh(f"input text '{amount}'"); wait(0.8)
            if item in ("Food", "Wood"):
                shot(f"typed_{item}")
            key(111, 0.8); tap("Save, and write the next one" if item != "Wood" else "Save", exact=item == "Wood", after=2.5)
        shot("first_day"); texts("the first day"); say([(e.get("item"), e.get("amount")) for e in books()[0]["entries"]])
        tap("Died or sold", after=2); shot("other"); tap("Some died", after=2); field("How many died?", "2", "died_keyboard"); tap("Save", exact=True, after=2.5); shot("died"); texts("after 2 died")
        swipe_up(520); shot("table"); swipe_up(700); swipe_up(500); shot("lower"); texts("the lower part"); logs("sheet")

    def to_partners():
        section("to the partners")
        for how, tag in (("As a PDF", "pdf"), ("As an Excel file", "excel")):
            tap("Share this book", after=2.5); shot(f"share_{tag}_menu"); t = time.time(); tap(how, after=0.5)
            for _ in range(25):
                if find("Your file is ready"):
                    break
                wait(0.7)
            say(f"{tag}: made after about {time.time() - t:.1f} s"); shot(f"share_{tag}_ready"); texts(tag); tap("Share", exact=True, after=5); say("on the screen now:", front()); shot(f"share_{tag}_sheet"); texts("the phone's list"); back(2.5)
            tap("Save", exact=True, after=5); say("on the screen now:", front()); shot(f"share_{tag}_save"); texts("where to"); tap("SAVE" if find("SAVE", exact=True) else "Save", exact=True, after=4); shot(f"share_{tag}_saved"); texts("afterwards"); tap("Close", exact=True, after=2)
        say("in Downloads:", sh("ls -la /sdcard/Download").replace("\n", " | ")[:400])
        tap("Share this book", after=2.5); tap("As a picture", after=4); shot("share_picture"); tap("Share", exact=True, after=6); say("on the screen now:", front()); shot("share_picture_sheet"); back(2.5); tap("Close", exact=True, after=2); logs("partners")

    def again():
        section("closed, and opened again")
        before = books(); sh(f"am force-stop {pkg}"); start(pkg, "again", (10,)); say("the book is the same:", before == books()); texts("Home"); swipe_up(300); shot("again_home")
        tap("Broilers", after=4); shot("again_page"); texts("the page"); back(2.5); say("after Back:", front()); shot("again_back")

    def a_long_one():
        section("a long book")
        many = [{"id": f"e{n}", "date": day(150 - n // 3), "kind": "died" if n % 41 == 7 else "spent", **({"count": 1} if n % 41 == 7 else {"item": ("Food", "Water", "Transport", "Layers mash, 25 kg")[n % 4], "amount": 1500.0 + 730 * (n % 9)})} for n in range(450)]
        seed(pkg, people(whats_new_seen="2.2", cash_books=json.dumps([{"id": "long", "name": "Layers", "what": "layers", "count": 1200, "capital": 9000000, "start": day(150), "currency": "NGN", "entries": many}]))); start(pkg, "long_home", (10,))
        tap("Tools", exact=True, after=2.5); at = find("Petty Cash Book"); t = time.time(); sh(f"input tap {at[1][0]} {at[1][1]}")
        for _ in range(20):
            if find("Cost of one layer"):
                break
        say(f"the long book is open after {time.time() - t:.1f} s (one look at the screen takes about 2)"); shot("long_page"); texts("long")
        for _ in range(3):
            swipe_up(500, 0.7)
        shot("long_table"); tap("Expense", exact=True, after=2); shot("long_expense"); back(2); shot("long_back"); logs("long")
    for step in (the_update, the_sheet, to_partners, again, a_long_one):
        guarded(step)


class Player:
    """Plays Bill Storm on the phone: reads what the test build writes down (stormwatch.py), and taps with the phone's own finger."""
    def __init__(self, pkg):
        self.pkg, self.k, self.file, self.taps, self.stop = pkg, p.size()[2], None, 0, False

    def look(self):
        """(the phone's clock, what is in the sky)"""
        if not self.file:
            self.file = (sh(f"find /data/data/{self.pkg} -name storm_now.json 2>/dev/null").split() or [None])[0]
            if not self.file:
                return 0, {}
        raw = sh(f"cat /proc/uptime; cat {self.file}").split("\n", 1)
        try:
            st = json.loads(raw[1]); return float(raw[0].split()[0]) - st.get("off", 0), st
        except Exception:
            return 0, {}

    def touch_a_bomb(self, seconds):
        """Waits for a bomb and taps it. (what was in the sky, the points before and after)"""
        end = time.time() + seconds
        while time.time() < end:
            read = time.time(); now, st = self.look()
            for f in (st or {}).get("sky", []) if (st or {}).get("on") else []:
                t = now + (time.time() - read) / 2 + 0.12; part = (t - f["sent"]) / f["takes"]
                if f["kind"] == "bomb" and 0.15 < part < 0.85:
                    x, y = (f["from"][i] + (f["to"][i] - f["from"][i]) * part for i in (0, 1)); sh(f"input tap {round(x * self.k)} {round(y * self.k)}"); self.taps += 1
                    return f, st["score"]
            wait(0.1)
        return None, None

    def play(self, seconds, pace=0.35, lag=0.12, until_over=False):
        end, blind = time.time() + seconds, 0
        while time.time() < end and not self.stop:
            read = time.time(); now, st = self.look()
            if not st or not st.get("on") or st.get("paused"):
                blind += 1
                if until_over and st and st.get("over"):
                    return True
                wait(0.3); continue
            best = None
            for f in st["sky"]:
                t = now + (time.time() - read) / 2 + lag; part = (t - f["sent"]) / f["takes"]
                if not 0 <= part < 0.97:
                    continue
                x, y = (f["from"][i] + (f["to"][i] - f["from"][i]) * part for i in (0, 1))
                if f["kind"] != "bomb" and 8 < x < st["W"] - 8 and 30 < y < st["ground"] - 8 and (best is None or (1 - part) * f["takes"] + (1.5 if f["kind"] == "debt" else 0) < best[0]):
                    best = ((1 - part) * f["takes"] + (1.5 if f["kind"] == "debt" else 0), x, y, f)
            if best:
                sh(f"input tap {round(best[1] * self.k)} {round(best[2] * self.k)}"); self.taps += 1
                wait(pace * (0.5 if best[3]["left"] > 1 else 1))
            else:
                wait(0.1)
        return False

    def told(self, label):
        now, st = self.look(); st = {k: v for k, v in st.items() if k not in ("sky", "ground", "W", "H", "off")}
        say(f"the game {label}:", st, "| taps of the finger:", self.taps)
        log = sh(f"cat {self.file.replace('storm_now.json', 'storm_log.txt')}").splitlines() if self.file else []
        off = [((float(m[1]) - float(m[3])) ** 2 + (float(m[2]) - float(m[4])) ** 2) ** .5 for m in (re.search(r"seen (-?\d+),(-?\d+) reckoned (-?\d+),(-?\d+)", l) for l in log) if m]
        say(f"   hits {sum(' struck ' in l for l in log)}, beside {sum(' missed ' in l for l in log)}, landed {sum(' landed ' in l for l in log)}; seen and reckoned lie apart (dp): middle {sorted(off)[len(off) // 2] if off else 0:.0f}, most {max(off or [0]):.0f}")
        return st


def storm_run():
    """The clear sky (a finger that draws with stars, a world that is moved), and the game Bill Storm: played, put aside,
    left with the back key, played until the shield is gone, and shared. storm_new: with everything that moves in the background;
    Android can't say then what is on the screen, so the places are learned first, while it stands still."""
    import math
    name, pkg = ("new", PERSONAL) if what == "storm_new" else ("play", PLAY)
    alive = name == "new"
    prepare(); now = now_on_phone(); today = now.date()
    found = {k: "2026-12-01" for k in ("first", "todos", "newyear", "trust", "backup", "run7", "kept", "kept3", "budget")}
    people = lambda **more: data(now, dict({"motion_effects": "off", "whats_new_seen": "2.1", "reminders_shown_on": str(today), "month_todos": "[]", "worlds_found": json.dumps(found)}, **more))
    w, h, k = p.size()
    at = lambda x, y: f"{round(x * k)} {round(y * k)}"
    player = Player(pkg)

    def press(label, after=1.5, exact=True):
        if alive and label in p.state.get("spots", {}):
            return tap_again(label, after) or True
        return tap(label, exact=exact, after=after)

    def read(label):
        return None if alive else texts(label)

    def film(label, seconds):
        path = f"/data/local/tmp/{label}.mp4"
        cam = subprocess.Popen(["adb", "shell", f"screenrecord --size 540x1200 --bit-rate 6000000 --time-limit {seconds} {path}"]); wait(1.2)
        return lambda: (cam.wait(timeout=seconds + 30), adb("pull", path, f"{p.OUT}/{what}_{label}.mp4", timeout=120))

    def to_the_storm():
        """Down the page Tools until Bill Storm can be seen; later the same way again (while something moves, Android can't say where things are)."""
        n = p.state.get("storm_way")
        if n is None:
            n = 0
            while n < 12:
                at_ = find("Bill Storm")
                if at_ and at_[1][1] < h * 0.78:
                    break
                swipe_up(420); n += 1
            p.state["storm_way"] = n
        else:
            for _ in range(n):
                swipe_up(420)

    def memory(label):
        say(f"memory {label}:", " ".join(sh(f"dumpsys meminfo {pkg} | grep -E 'TOTAL PSS|TOTAL:'").split())[:120])

    def the_update():
        section("the version people have now, then the new one over it")
        install(apk("oldplay" if name == "play" else "old"), pkg); seed(pkg, people()); start(pkg, "old", (10,)); before = saved(pkg, "money_transactions_1"); sh(f"am force-stop {pkg}")
        install(apk(name), pkg); start(pkg, "updated", (10,)); say("all entries are kept:", bool(before) and before == saved(pkg, "money_transactions_1")); seed(pkg, people()); start(pkg, "new_window", (10,)); texts("what is new"); tap("Play", exact=True, after=5); shot("play_at_once"); texts("the game, from there")
        tap("Play", exact=True, after=3); key(4, 2.5); shot("first_break"); texts("a break"); tap("Go on", exact=True, after=1); key(4, 2.5); tap("End the game", exact=True, after=2.5); shot("first_end"); texts("nothing was hit: the first window again"); tap("Not now", exact=True, after=2.5); shot("home"); texts("Home again")
        tap("Tools", exact=True, after=2.5); to_the_storm(); shot("tools"); tap("Bill Storm", after=4.5); tap("Not now", exact=True, after=2); tap("Home", exact=True, after=2.5); find("Clear the screen", exact=True) and p.state["spots"].update({"Clear the screen": find("Clear the screen", exact=True)[1]}); logs("update"); memory("on Home")
        if alive:
            sh(f"am force-stop {pkg}"); seed(pkg, people(motion_effects="on", whats_new_seen="2.2")); start(pkg, "alive", (10,))
        frames(pkg, 10, "Home, nothing touched")

    def clear_sky():
        section("the clear sky")
        press("Clear the screen", after=0.4); shot("sky_1"); wait(1); shot("sky_2"); read("what stands there"); wait(5); shot("sky_3")
        done = film("draw", 34)
        for n, (a, b, ms) in enumerate((((60, 560), (350, 520), 1500), ((350, 500), (90, 620), 900), ((90, 640), (330, 380), 500), ((206, 860), (206, 420), 1800))):
            hand = subprocess.Popen(["adb", "shell", f"input swipe {at(*a)} {at(*b)} {ms}"]); wait(ms / 1000 * 0.75 + 0.2); shot(f"draw_{n}"); hand.wait(timeout=20); wait(1.2)
        heart = [(206 + 9 * 16 * math.sin(t) ** 3, 470 - 9 * (13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))) for t in (2 * math.pi * i / 46 for i in range(47))]
        hand = subprocess.Popen(["adb", "shell", "; ".join(f"input motionevent {'DOWN' if i == 0 else 'MOVE'} {at(*q)}" for i, q in enumerate(heart)) + f"; input motionevent UP {at(*heart[-1])}"])
        wait(1.5); shot("heart_1"); wait(1); shot("heart_2"); hand.wait(timeout=60); shot("heart_3"); wait(1.5)
        frames(pkg, 4, "after drawing"); done()
        section("a world is moved"); sh(f"input swipe {at(339, 119)} {at(206, 560)} 1200"); wait(6); shot("moved"); say("saved:", (saved(pkg, "sky_places") or "")[:400])
        sh(f"input tap {at(300, 420)}"); wait(2); shot("back_home"); read("a tap: everything is back")
        press("Clear the screen", after=3); back(2); shot("back_key"); say("after the back key:", front(), "|", alive or bool(find("Clear the screen", exact=True)))
        press("Clear the screen", after=3); shot("moved_again"); key(3, 3); say("Home key:", front()); start(pkg, "sky_return", (4,)); say("the app is back, with its page:", alive or bool(find("Clear the screen", exact=True))); logs("sky")

    def open_game():
        press("Tools", after=2.5); to_the_storm(); press("Bill Storm", after=5, exact=False)

    def the_game():
        import threading
        section("the game")
        open_game(); shot("first"); read("the window before it"); memory("before the game")
        done = film("game", 40); press("Play", after=1.5); hand = threading.Thread(target=player.play, args=(35,)); hand.start()
        frames(pkg, 8, "in the game")
        for n in range(4):
            wait(4); shot(f"game_{n}")
        hand.join(); done(); player.told("after 35 seconds"); memory("in the game"); logs("game")
        section("a bomb is touched")
        for n in range(3):
            player.play(6); f, had = player.touch_a_bomb(25)
            if f:
                shot(f"bomb_{n}_a"); wait(.3); shot(f"bomb_{n}_b"); wait(.5); shot(f"bomb_{n}_c"); _t, st = player.look(); say(f"bomb {n}: {had} points before, {st.get('score')} after"); break
        else:
            say("NO BOMB CAME, or none was hit")
        section("put aside"); key(3, 3); say("Home key:", front()); a = player.told("put aside"); start(pkg, "break", (3, 6)); read("a break"); b = player.told("still put aside"); say("nothing happened meanwhile:", a == b); press("Go on", after=2.5); shot("goes_on"); player.play(8); player.told("goes on")
        back(2); shot("break_by_key"); read("the back key: a break"); back(3); shot("left"); say("the back key again:", front()); read("the game is closed"); say("the best game:", saved(pkg, "storm_best"))

    def to_the_end():
        section("until the shield is gone: a player who is too slow")
        open_game() if alive or not find("Bill Storm") else press("Bill Storm", after=5, exact=False)
        shot("again"); press("Play", after=1); t = time.time(); player.taps = 0; over = player.play(240, pace=1.6, until_over=True); say("over:", over, f"after {time.time() - t:.0f} s"); wait(4.5); shot("over"); read("the result"); player.told("at the end"); say("the best game:", saved(pkg, "storm_best"))
        if alive:
            at_ = p.state["spots"].get("Play again") or (w // 2, round(h * 0.62)); say("(the picture shows where the buttons are)", at_)
        else:
            if tap("Share my score", exact=True, after=4):
                shot("share"); texts("the picture"); tap("Share", exact=True, after=6); say("on the screen now:", front()); shot("share_list"); back(2.5); tap("Close", exact=True, after=2)
            shot("after_all"); texts("after it")
        memory("at the end"); logs("end")
    for step in (the_update, clear_sky, the_game, to_the_end):
        guarded(step)


def bell_run():
    """Reminders in one way for both apps: an update from Build 79, a day with a bank alert, an answer typed in the notification, the ring of 20 seconds, a question the phone threw away."""
    import datetime, html
    new = what.endswith("_new")
    name, older, pkg = ("new", "old", PERSONAL) if new else ("play", "oldplay", PLAY)
    prepare()

    def person(**more):
        now = now_on_phone()
        d = data(now, dict({"motion_effects": "off", "whats_new_seen": "2.2", "reminders_shown_on": str(now.date()), "alarms_since": "2026-12-01T00:00:00", "notify_asked": "1"}, **more))
        rows = [t for t in json.loads(d["money_transactions_1"]) if t["date"] != str(now.date())]
        if d.pop("bank_today", None):
            rows.insert(0, {"type": "expense", "category": "Food", "amount": 6500.0, "charge": 0.0, "note": "Auto: MOB/UTU/OGAGA", "alert": "Auto: MOB/UTU/OGAGA", "date": str(now.date()), "time": "00:02"})
        d["money_transactions_1"], d["ajo_groups"], d["month_todos"] = json.dumps(rows), "[]", "[]"
        return d

    def in_minutes(n):
        at = (now_on_phone() + datetime.timedelta(minutes=n)).replace(second=0, microsecond=0)
        return {"evening_question": json.dumps({"on": True, "hour": at.hour, "minute": at.minute})}, at

    def kept(key):
        x = html.unescape(sh(f"cat /data/data/{pkg}/shared_prefs/nfh_reminders.xml"))
        m = re.search(rf'<string name="{key}">(.*?)</string>', x, re.S)
        return json.loads(m.group(1)) if m else None

    def phone_list(label):
        found = kept("all") or {}
        say(label, [(v.get("title"), str(datetime.datetime.fromtimestamp(v["when"] / 1000)), v.get("opens"), (v.get("button") or {}).get("text"), (v.get("answer") or {}).get("hint"), "ring" if v.get("ring") else "short") for v in sorted(found.values(), key=lambda v: v["when"])][:4], f"({len(found)} in all)")

    def there():
        out = sh("dumpsys notification --noredact", timeout=90)
        blocks = [b for b in out.split("NotificationRecord(")[1:] if f"pkg={pkg}" in b[:300]]
        return [(re.search(r"android.title=\w* ?\(?(.*?)\)?\n", b + "\n") or [None, "?"])[1] for b in blocks], blocks

    def wait_for(due, seconds=900):
        end = time.time() + seconds
        while time.time() < end:
            titles, blocks = there()
            if titles:
                say(f"CAME: {titles}, {(now_on_phone() - due).total_seconds():.0f} s after its time; process", sh(f"pidof {pkg}") or "gone")
                say("   channel:", (re.search(r"channel=(\S+)", blocks[0]) or [None, "?"])[1], "| actions:", re.findall(r'\[\d\] \"(.*?)\"', blocks[0])[:4])
                return True
            wait(3)
        say(f"DID NOT COME within {seconds} s"); phone_list("still in the list:"); alarms(pkg)
        return False

    def sounds(label):
        x = sh("dumpsys audio | grep -E 'piid:[0-9]+' | grep -vE 'AudioFocus' | tail -14")
        say(label + "\n" + "\n".join(l.strip()[:230] for l in x.splitlines()))
        when = lambda l: (lambda m: int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3].replace(":", ".")) if m else None)(re.search(r"(\d\d):(\d\d):(\d\d[:.]\d+)", l))
        for l in x.splitlines():
            g = re.search(r"player piid:(\d+).*event:started", l)
            if g:
                end = [when(m) for m in x.splitlines() if re.search(rf"(releasing player piid:{g[1]}\b|player piid:{g[1]} .*event:(stopped|paused|released))", m)]
                say(f"   player {g[1]} played", f"{end[0] - when(l):.1f} s" if end and end[0] is not None and when(l) is not None else "(still)")

    def closed():
        key(3, 2); sh(f"am kill {pkg}"); wait(1); say("process:", sh(f"pidof {pkg}") or "gone")

    def press(label, after=2.0):
        """A button of a notification: Android gives its text and its description, the same word twice."""
        for _ in range(2):
            hit = next((c for t, c, _b in p.nodes() if t in (label, f"{label} {label}", label.upper(), f"{label.upper()} {label}")), None)
            if hit:
                say("press", repr(label), hit); sh(f"input tap {hit[0]} {hit[1]}"); wait(after); return True
            wait(1)
        say("NO BUTTON:", label); return False

    def unfold(title):
        """Open the notification with this title, if the phone shows it folded."""
        seen = p.nodes(); mine = next((c for t, c, _b in seen if title in t), None)
        near = sorted((c for t, c, _b in seen if t.startswith("Expand")), key=lambda c: abs(c[1] - (mine or c)[1]))
        if mine and near and abs(near[0][1] - mine[1]) < 260:
            say("unfold", title, near[0]); sh(f"input tap {near[0][0]} {near[0][1]}"); wait(1.5); return True
        return False

    def clean():
        sh("cmd statusbar collapse; service call notification 1"); wait(1)

    def channels():
        x = sh("dumpsys notification | grep -E \"mId='(reminders|live|todo)\"")
        say("channels:\n" + "\n".join(l.strip()[:420] for l in sorted(set(x.splitlines()))[:6]))

    def exact():
        if new:
            sh(f"cmd appops set {pkg} SCHEDULE_EXACT_ALARM allow")

    def the_update():
        section("from Build 79 to this one, with a question on the way")
        install(apk(older), pkg); exact()
        more, due = in_minutes(7)
        seed(pkg, person(**more)); start(pkg, "older", (12,)); say("the older app handed over:", (saved(pkg, "phone_alarms") or "")[:300]); alarms(pkg); closed()
        install(apk(name), pkg); exact(); start(pkg, "updated", (4, 12)); phone_list("the phone's list now:"); alarms(pkg); logs("update"); closed()
        if wait_for(due):
            wait(70); say("only one:", there()[0]); shade("update_shade")
        sh("cmd statusbar collapse; service call notification 1"); channels()

    def bank_day():
        section("a bank alert is there already: the question comes all the same, and is answered in the notification")
        install(apk(name), pkg); exact()
        more, due = in_minutes(4)
        seed(pkg, person(bank_today=True, **more)); start(pkg, "bank", (12,)); phone_list("the phone's list:"); texts("home before"); closed()
        sh("logcat -c")
        if not wait_for(due):
            return
        sounds("short sound:"); shade("bank_shade")
        if not press("Answer"):
            unfold("Did you pay cash"); shot("bank_unfolded"); press("Answer")
        shot("bank_field"); texts("the field"); sh("input text 'lunch%s1500,%sbus%s300%sand%sshoes'"); wait(1.5); shot("bank_typed")
        press("Send", 1.2) or key(66, 1.2); shot("bank_sent"); say("there:", there()[0]); texts("thanks"); wait(9); say("nine seconds later:", there()[0]); say("kept for the app:", kept("said"))
        sh("cmd statusbar collapse"); start(pkg, "bank_opened", (6, 12)); texts("the window"); tap("OK", exact=True, after=2); shot("bank_home"); texts("home after")
        say("written down:", [(t["note"], t["category"], t["amount"], t["date"], t.get("time")) for t in json.loads(saved(pkg, "money_transactions_1"))[:4]]); phone_list("the next one:"); logs("bank")

    def news():
        section("what the app says about it")
        tap("Tools", exact=True, after=2)
        for _ in range(5):
            if find("Settings"):
                break
            swipe_up(500)
        tap("Settings", after=2.5)
        for _ in range(4):
            if find("Try a reminder"):
                break
            swipe_up(450)
        shot("settings"); tap("Evening question", after=2); shot("evening"); texts("the evening window"); tap("Cancel", exact=True, after=1.5)

    def the_ring():
        section("they ring: chosen in Settings, tried with the app closed")
        clean(); say("louder or not:", " | ".join(sh("dumpsys audio | grep -iE 'ringer mode|STREAM_RING|STREAM_NOTIFICATION' -A3 | grep -E 'ringer|STREAM|Muted|Current|streamVolume'").split("\n"))[:700])
        sh("logcat -c; logcat -b events -c"); tap("Sound", after=2); shot("sound"); texts("the choice"); tap("Listen", after=3); sounds("in the app:"); tap("They ring", after=2.5); shot("ring_chosen"); say("saved:", saved(pkg, "reminder_ring"))
        tap("Try a reminder", after=1.5); due = now_on_phone() + datetime.timedelta(seconds=18); shot("try"); texts("the window"); closed()
        if wait_for(due, 240):
            wait(1); shot("ring_heads_up"); began = time.time()
            for _ in range(9):  # how long a sound is on
                say(f"{time.time() - began:4.1f} s on:", sh("dumpsys media.audio_flinger | grep -cE '^ *[A-Z]* *[0-9]+ +(yes|A) |Active Track'"), "|", sh("dumpsys media.player | grep -ciE 'AudioOutput|stream type'"), "|", " ".join(sh("dumpsys audio | grep -E 'state:started' | grep -E 'NOTIFICATION'").split())[:160]); wait(2)
            sounds("the ring:"); channels()
            say("the phone wrote down:\n" + sh("logcat -b events -d | grep -E 'notification_alert' | tail -4")[:900], "\n" + sh("dumpsys notification | grep -E 'mSoundNotificationKey|mVibrateNotificationKey|mDisableNotificationEffects'")[:400]); shade("ring_shade"); clean()
        section("once more: pulling down the list stops it")
        start(pkg, "ring_again", (6,)); tap("OK", exact=True, after=1, tries=1); tap("Try a reminder", after=1.5) or (news(), tap("Try a reminder", after=1.5)); closed(); due = now_on_phone()
        if wait_for(due, 240):
            wait(3); sh("cmd statusbar expand-notifications"); wait(4); sounds("stopped:"); clean()
        logs("ring")

    def thrown_away():
        section("the phone throws the alarm away (force stop): the app brings the question back")
        more, due = in_minutes(3)
        seed(pkg, person(**more)); start(pkg, "stopped", (12,)); phone_list("before:"); key(3, 1); sh(f"am force-stop {pkg}"); alarms(pkg)
        while now_on_phone() < due + datetime.timedelta(seconds=100 if new else 800):
            wait(10)
        say("there:", there()[0], "| time", now_on_phone()); start(pkg, "stopped_again", (12,)); phone_list("after opening it again:"); news(); logs("stopped")

    def other_answers():
        section("two more answers: nothing today, and only a word")
        more, due = in_minutes(3)
        seed(pkg, person(**more)); start(pkg, "nothing", (9,)); closed()
        if wait_for(due):
            shade("nothing_shade"); press("Nothing today", 1.5) or (unfold("") or press("Nothing today", 1.5)); shot("nothing_said"); say("there:", there()[0]); wait(8); say("later:", there()[0], "| kept:", kept("said"))
            sh("cmd statusbar collapse"); start(pkg, "nothing_opened", (9,)); texts("home"); say("quiet days:", saved(pkg, "quiet_days"), "| the next:", phone_list(""))

    def the_year():
        section("My 2026: the banner, the show, the day big money came, the picture to share")
        import random
        r, rows = random.Random(3), []
        for m in range(3, 13):
            rows.append({"type": "income", "category": "Salary", "amount": 285000.0, "charge": 0.0, "note": "Auto: SALARY PAYMENT FMN", "alert": "Auto: SALARY PAYMENT FMN", "date": f"2026-{m:02d}-25", "time": "08:12"})
            for _ in range(22):
                c, a, n = r.choice([("Food", 6500, "Market"), ("Transport", 1200, "Bus fare"), ("Utilities", 9000, "NEPA prepaid"), ("Airtime/Data", 2000, "MTN data"), ("Health", 5200, "Pharmacy")])
                rows.append({"type": "expense", "category": c, "amount": float(round(a * r.uniform(0.5, 2)) // 100 * 100), "charge": 0.0, "note": n, "date": f"2026-{m:02d}-{r.randint(1, 28):02d}", "time": f"{r.randint(7, 21):02d}:{r.randint(0, 59):02d}"})
        rows.append({"type": "income", "category": "Gift", "amount": 1450000.0, "charge": 0.0, "note": "Auto: TRF FROM CHUKWUEMEKA OBI", "alert": "Auto: TRF FROM CHUKWUEMEKA OBI", "date": "2026-08-14", "time": "16:42"})
        rows.sort(key=lambda t: (t["date"], t["time"]), reverse=True)
        w, h, _k = p.size()
        for still in (True, False):  # first without moving pictures: only then can Android say what is on the screen, and where
            tag = "still" if still else "year"; say("--- pictures", "stand still" if still else "move")
            seed(pkg, person(motion_effects="off" if still else "") | {"money_transactions_1": json.dumps(rows)}); sh("logcat -c"); start(pkg, tag + "_home", (12,))
            tap("Watch it", after=3) if still else tap_again("Watch it", 3)
            for n in range(1, 9):
                shot(f"{tag}_{n}"); still or frames(pkg, 3, f"page {n}"); sh(f"input tap {round(w * 0.75)} {round(h * 0.5)}"); wait(2.2)
            wait(4); shot(tag + "_end")
            if still:
                texts("the end"); tap("Share it as a picture", after=4); shot("still_window"); texts("the window"); tap("Show amounts", after=.5); hit = find("Show amounts"); sh(f"input tap {round(w * 0.80)} {hit[1][1] + 12 if hit else round(h * 0.13)}"); wait(2); shot("still_amounts"); texts("with amounts")
                tap("Share", exact=True, after=6); shot("still_shared"); say("in front:", front()); texts("the phone's own list"); key(4, 2); shot("still_after"); tap("Close", exact=True, after=1.5)
            else:
                tap_again("Share it as a picture", 5); shot("year_window"); key(4, 2)
            logs(tag)
    for step in (bank_day, other_answers, news, the_ring, the_year) if what.startswith("bell2") else (the_update, bank_day, other_answers, news, the_ring, thrown_away, the_year):
        guarded(step)


def ahead_run():
    """Build 82 on a phone: a receipt with the phone's own camera (also when the phone closes the app meanwhile), the calendar, what I own,
    a loan, the plan out of debt, the favourites, and a backup with the photos in it."""
    import datetime
    name, pkg = ("new", PERSONAL) if what.endswith("_new") else ("play", PLAY)
    prepare(); install(apk(name), pkg); now0 = now_on_phone(); today = now0.date(); month = f"{today:%Y-%m}"
    day = lambda n: str(today + datetime.timedelta(days=n))
    rules = [{"id": "r1", "type": "expense", "category": "Utilities", "amount": 12500, "note": "DSTV", "day": min(28, today.day + 9), "last_added": ""}, {"id": "r2", "type": "income", "category": "Salary", "amount": 285000, "note": "Salary", "day": 25, "last_added": month if today.day >= 25 else ""}]
    debts = [{"id": "b1", "kind": "owed_to_me", "person": "Tunde", "amount": 50000, "note": "for his bike", "due": day(8), "payments": [], "created": day(0)}, {"id": "b2", "kind": "i_owe", "person": "Cooperative", "amount": 400000, "note": "", "due": "", "payments": [], "created": day(0)},
             {"id": "b3", "kind": "i_owe", "person": "Ngozi", "amount": 25000, "note": "fridge", "due": day(5), "payments": [], "created": day(0)}]
    things = [{"id": "t1", "kind": "bank", "name": "GTBank", "amount": 215000, "on": day(0)}, {"id": "t2", "kind": "land", "name": "Land at Ikorodu", "amount": 2400000, "on": day(-50)}]

    def people(**more):
        return data(now_on_phone(), dict({"motion_effects": "off", "whats_new_seen": "2.2", "reminders_shown_on": str(now_on_phone().date()), "alarms_since": "2026-12-01T00:00:00", "notify_asked": "1", "recurring_rules_1": json.dumps(rules), "debts": json.dumps(debts),
                                          "my_things": json.dumps(things), "debt_plan": json.dumps({"budget": 60000, "way": "dear", "loans": {"b2": {"rate": 5, "per": "month", "least": 30000}}})}, **more))
    entries = lambda: json.loads(saved(pkg, "money_transactions_1") or "[]")
    photos = lambda: [e["photo"] for e in entries() if e.get("photo")]
    kept = lambda: sh(f"find /data/data/{pkg} -path '*receipt_photos*' -name '*.jpg' | xargs ls -la").replace("\n", " ; ")

    def plus(amount):
        tap("Add income or expense", after=2.5); _w, _h, k = p.size()
        for c in amount:
            tap(c, exact=True, after=.3)

    def camera_app(tag):
        """Whatever this camera asks for the first time, then the picture."""
        for _ in range(8):
            f = front()
            if "camera" not in f.lower() and "permission" not in f.lower():
                say("not the camera:", f); return False
            for words in ("While using the app", "Allow only while using the app", "Only this time", "ALLOW", "Allow", "NEXT", "Next", "Got it", "OK", "No thanks", "Dismiss"):
                if find(words, exact=True):
                    tap(words, exact=True, after=2); break
            else:
                break
        wait(3); shot(tag + "_camera"); texts("the camera")
        if not (tap("Shutter", after=4) if find("Shutter") else False):
            key(27, 4)  # the camera key
        shot(tag + "_taken"); texts("taken"); tap("Done", after=3) or tap("OK", exact=True, after=3)
        return True

    def with_the_camera():
        section("a receipt with the phone's camera"); seed(pkg, people()); start(pkg, "app", (9,)); texts("Home"); plus("4500"); shot("sheet"); texts("the sheet"); say("there is a camera:", sh("pm list features | grep camera").replace("\n", " "))
        tap("Photo of the receipt", after=2.5); shot("choice"); texts("camera or phone"); tap("Take a photo", after=6); say("in front:", front()); camera_app("one"); wait(3); say("back in:", front()); shot("sheet_photo"); texts("the sheet, with the photo")
        tap("Save expense", after=3); shot("saved"); say("photos on entries:", photos()); say("kept:", kept())
        tap("Money", exact=True, after=3); shot("list"); logs("camera")

    def closed_meanwhile():
        section("the phone closes the app while its camera is open"); n = len(photos()); plus("7200"); type_into(0, "iron"); hide(); shot("typed"); tap("Photo of the receipt", after=2.5); tap("Take a photo", after=6); say("in front:", front()); before = sh(f"pidof {pkg}"); sh(f"am kill {pkg}"); wait(2)
        gone = not sh(f"pidof {pkg}"); say("the app is closed:", gone, before)
        if not gone:
            sh(f"kill -9 {before}"); wait(2); say("now it is:", not sh(f"pidof {pkg}"))
        camera_app("two"); wait(10); say("in front:", front()); shot("after_kill"); texts("the app again"); wait(6); shot("after_kill2"); texts("a little later")
        tap("Save expense", after=3); say("one more photo:", len(photos()) - n, [(e["amount"], e["note"]) for e in entries()[:2]]); logs("closed")

    def nobody_pressed():
        section("the camera, but no photo"); n = len(photos()); plus("100"); tap("Photo of the receipt", after=2.5); tap("Take a photo", after=6); back(3); say("in front:", front()); wait(3); shot("no_photo"); texts("the sheet"); back(2); say("no new photo:", len(photos()) == n); sh(f"am force-stop {pkg}")

    def from_the_phone():
        section("a picture from the phone, on an entry that is there already"); adb("push", os.path.join(os.path.dirname(os.path.abspath(__file__)), "receipt.jpg"), "/sdcard/Download/receipt.jpg"); sh("am broadcast -a android.intent.action.MEDIA_SCANNER_SCAN_FILE -d file:///sdcard/Download/receipt.jpg"); start(pkg, "phone_app", (9,)); tap("Money", exact=True, after=3); tap("Market", after=2.5)
        shot("entry"); texts("the entry"); tap("Add a photo of the receipt", after=2.5); tap("Choose one", after=5); shot("files"); texts("the files")
        if not find("receipt.jpg"):
            for way in ("Show roots", "Downloads"):
                if find(way):
                    tap(way, after=2.5)
        tap("receipt.jpg", after=6); shot("entry_photo"); texts("the entry, with it"); tap("The receipt. Tap it to look at it", after=3); shot("looking"); texts("looking at it"); tap("Close", after=2); tap("Cancel", exact=True, after=2); say("photos:", len(photos()))
        tap("Tools", exact=True, after=2.5); shot("tools"); texts("Tools"); scroll_to("My receipts"); tap("My receipts", after=4); shot("receipts"); texts("all receipts"); tap("PDF", exact=True, after=7); shot("pdf_shared"); say("in front:", front()); key(4, 2)

    def pages():
        section("the other new pages"); sh(f"am force-stop {pkg}"); start(pkg, "pages_app", (9,)); tap("Calendar", exact=True, after=4); shot("calendar"); texts("the calendar"); swipe_up(560); shot("calendar2"); swipe_up(700); shot("calendar3"); texts("below it")
        tap("Home", exact=True, after=2.5); tap("I own", exact=True, after=4); shot("own"); texts("what I own"); swipe_up(600); shot("own2"); swipe_up(700); shot("own3"); tap("Add something", after=2.5); shot("own_window"); tap("Cancel", exact=True, after=1.5)
        tap("Home", exact=True, after=2.5); tap("Debts", exact=True, after=4); swipe_up(500); shot("debts"); tap("My plan out of debt", after=4); shot("plan"); texts("the plan"); tap("Smallest first", after=2); shot("plan_small"); back(2.5); swipe_up(500); tap("What does a loan cost?", after=4)
        type_into(0, "200000"); type_into(1, "5"); type_into(2, "6"); hide(); shot("loan"); texts("the loan"); scroll_to("Share", exact=True); shot("loan2"); tap("Share", exact=True, after=4); shot("loan_share"); tap("Close", exact=True, after=1.5) or back()
        tap("Home", exact=True, after=2.5); tap("Change", exact=True, after=2.5); shot("favourites"); texts("favourites"); tap("Search", after=1); scroll_to("Weather"); tap("Weather", after=1); tap("Save", exact=True, after=3); shot("home_after"); say("favourites:", saved(pkg, "home_tools")); logs("pages")

    def backup():
        section("a backup with the photos, and back again"); had = photos(); tap("Tools", exact=True, after=2.5); scroll_to("Backup & restore", dp=500); tap("Backup & restore", after=3); shot("backup"); texts("backup"); tap("Save a backup file", after=7); shot("backup_where"); texts("where"); tap("SAVE", after=6) or tap("Save", exact=True, after=6); shot("backup_saved"); texts("saved")
        say("the file:", sh("ls -la /sdcard/Download | tail -4").replace("\n", " ; ")); sh(f"am force-stop {pkg}"); sh(f"pm clear {pkg}"); wait(2); seed(pkg, people(money_transactions_1="[]")); start(pkg, "fresh", (9,)); say("before:", kept()); tap("Tools", exact=True, after=2.5); scroll_to("Backup & restore", dp=500); tap("Backup & restore", after=3); tap("Restore from a file", after=6); shot("backup_files"); texts("the files")
        if not find("Backup_"):
            for way in ("Show roots", "Downloads"):
                if find(way):
                    tap(way, after=2.5)
        tap("Backup_", after=5); shot("backup_ask"); texts("restore?"); tap("Restore", exact=True, after=12); shot("backup_back"); say("the photos are back:", had and photos() == had, len(photos())); say("kept:", kept()); logs("backup")

    for step in (with_the_camera, closed_meanwhile, nobody_pressed, from_the_phone, pages, backup):
        guarded(step)


def trade_run():
    """Build 83 on a phone: how large a trade may be, a trade typed in, the loss limit, money with a broker, the word before big news, and the link
    to MT5. The part of MT5 is played here: it speaks exactly as the helper does (that one was tried in a real MT5)."""
    import datetime
    here = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(here, "live"))
    import forex as F, live_ajo as L, mt5_link as M
    real = what.endswith("_new"); name, pkg = ("new", PERSONAL) if real else ("play", PLAY)
    place = subprocess.Popen([sys.executable, os.path.join(here, "live", "fake_place.py"), "8790", "/tmp/place.json"]); time.sleep(1)
    post = L.Post(L.PLACE if real else "http://127.0.0.1:8790/"); say("the place:", post.host)
    prepare(); install(apk(name), pkg); now0 = now_on_phone()
    people = lambda **more: data(now_on_phone(), dict({"motion_effects": "off", "whats_new_seen": "2.2", "reminders_shown_on": str(now_on_phone().date()), "alarms_since": "2026-12-01T00:00:00", "notify_asked": "1", "ajo_groups": "[]"}, **more))
    trades = lambda: F.unpack(saved(pkg, "trades") or "[]"); links = []

    def until(label, test, most=40):
        began = time.time()
        while time.time() - began < most:
            try:
                got = test()
            except Exception:
                got = None
            if got:
                say(f"{label}: after {time.time() - began:.1f} s"); return got
            time.sleep(0.4)
        say(f"NEVER: {label}"); return None

    def below(label, words):
        """Types into the first box under this text."""
        at = find(label); there = boxes()
        n = next((n for n, (_t, (_x, y)) in enumerate(there) if at and y > at[1][1]), None)
        if n is None:
            return say("NO BOX BELOW", label, "| boxes:", len(there))
        type_into(n, words); hide()

    def go_home():
        tap("Home", exact=True, after=2.5)

    def to_top():
        w, h, _k = p.size()
        for _ in range(4):
            sh(f"input swipe {w // 2} {round(h * .3)} {w // 2} {round(h * .85)} 160"); time.sleep(0.25)
        wait(0.8)

    def open_trading():
        tap("Tools", exact=True, after=2.5); scroll_to("Forex trading"); tap("Forex trading", after=3.5)

    def switches():
        """Where the switches on the screen are."""
        import xml.etree.ElementTree as ET
        sh("uiautomator dump /sdcard/u.xml", timeout=40); out = []
        for e in ET.fromstring(adb("exec-out", "cat", "/sdcard/u.xml", binary=True).decode("utf-8", "replace")).iter("node"):
            m = re.findall(r"\d+", e.get("bounds", ""))
            if e.get("class", "").endswith("Switch") and len(m) == 4:
                l, tp, r, b = map(int, m); out.append((l, tp, r, b, e.get("checked")))
        return out

    def lots():
        section("how large the trade may be"); seed(pkg, people()); start(pkg, "app", (9,)); tap("Tools", exact=True, after=2.5); scroll_to("Forex trading"); shot("tools"); tap("Forex trading", after=3.5); shot("empty"); texts("trading, still empty")
        tap("Lot size", exact=True, after=3); shot("lots"); tap("Cent account", exact=True, after=1.5); type_into(0, "10000"); hide(); shot("balance"); swipe_up(300); done_ = {"10000", "1", "2650", "2645", "2665"}
        for words in ("2650", "2645", "2665"):
            for _ in range(5):  # the next box that is still empty
                free = [n for n, (t, _at) in enumerate(boxes()) if t.strip() not in done_]
                if free:
                    break
                swipe_up(200)
            say("boxes:", [t for t, _at in boxes()], "| the next empty one:", free[:1]); type_into(free[0] if free else 99, words); hide()
        shot("typed"); swipe_up(380); shot("answer"); t = " ".join(texts("the answer"))
        right = F.size("XAUUSD", "USC", 100, 2650, 2645, 2665, 500); say("IT IS RIGHT:" if f"{right['lots']:.2f} lot" in t else "WRONG, it should be", f"{right['lots']:.2f} lots", right); swipe_up(500); shot("lots_low"); back(2.5); say("one page back:", bool(find("Journal", exact=True))); logs("lots")

    def typed():
        section("a trade typed in, with a strategy of its own"); tap("Journal", exact=True, after=3); shot("no_trades"); texts("no trades yet"); scroll_to("Type a trade in"); tap("Type a trade in", after=3); shot("window"); texts("the window"); tap("Lost", exact=True, after=1); type_into(1, "12.5"); hide(); scroll_to("Did you keep to your plan?", dp=260); below("Which strategy did you use?", "Breakout"); shot("window2"); scroll_to("Calm", dp=260); tap("Calm", exact=True, after=.8); shot("window3"); tap("Save", exact=True, after=3); shot("journal"); texts("the journal")
        say("kept:", [(t["sym"], t["net"], t["own"], t["feel"], t["cur"]) for t in trades()]); swipe_up(500); tap("Breakout", after=2.5); shot("again"); texts("opened again"); tap("Cancel", exact=True, after=2); back(2.5)

    def limits():
        section("the loss limit"); to_top(); scroll_to("Set a loss limit"); tap("Set a loss limit", after=2.5); type_into(0, "10"); hide(); type_into(1, "50"); hide(); shot("limit"); tap("Save", exact=True, after=3); shot("limit_set"); t = texts("the limit"); say("it says stop:", any("is reached" in x for x in t)); logs("limits")

    def broker():
        section("money with a broker, and what I own"); to_top(); swipe_up(160); tap("Broker", exact=True, after=3); shot("broker_empty"); tap("I put money in", after=2.5); type_into(0, "74500"); hide(); type_into(1, "50"); hide(); shot("put_in"); texts("the window"); tap("Save", exact=True, after=3); tap("Add an account", after=2.5); type_into(0, "Exness"); hide(); type_into(1, "62"); hide(); shot("account"); tap("Save", exact=True, after=3); shot("broker"); texts("the broker page")
        tap("Tools", exact=True, after=2.5); tap("What I own", after=4); shot("own"); texts("what I own"); swipe_up(600); shot("own2"); texts("its lower part"); logs("broker")

    def rate():
        section("the rate you really got"); go_home(); tap("Tools", exact=True, after=2.5); scroll_to("Today's rates"); tap("Today's rates", after=5); shot("rates"); got = until("there are rates", lambda: bool(saved(pkg, "rates_now")), 40); wait(2); tap("The rate you really got", after=2.5); shot("really"); there = boxes(); say("boxes:", len(there))
        if got and len(there) >= 3:
            type_into(1, "50"); hide(); type_into(2, "66800"); hide(); shot("really_typed"); texts("the rate")

    def before_news():
        section("half an hour before big news"); day = datetime.datetime(2027, 1, 8, 12, 50, 0); sh(day.strftime("date %m%d%H%M%Y.%S")); wait(3); seed(pkg, people())
        if real:
            sh(f"cmd appops set {pkg} SCHEDULE_EXACT_ALARM allow")
        start(pkg, "news_app", (10,)); open_trading(); to_top(); swipe_up(160); tap("Market", exact=True, after=3.5); shot("market"); texts("the market"); 
        _w, _h, k = p.size(); there = next((x for x in switches() if x[1] < _h * .7), None); say("the panel with the switch:", there)  # (for Android the words and the switch of a panel are one thing)
        if there:
            sh(f"input tap {round(there[2] - 44 * k)} {round(there[1] + 64 * k)}"); wait(2.5)
        works = '"bell":1' in (saved(pkg, "trading") or ""); say("THE SWITCH WORKS:" if works else "the switch was not hit", saved(pkg, "trading"))
        if not works:
            seed(pkg, people(trading='{"bell":1}')); start(pkg, "news_again", (12,))
        shot("bell"); texts("the switch"); wait(4); handed = json.loads(saved(pkg, "phone_alarms") or "{}"); say("handed over:", {a: b for a, b in handed.items() if a.startswith("news")} or "NOTHING"); say("settings:", saved(pkg, "trading")); key(3, 2); sh(f"am kill {pkg}")
        sh(day.replace(hour=13, minute=59, second=15).strftime("date %m%d%H%M%Y.%S")); wait(3); end, came = time.time() + 600, None
        while time.time() < end and not came:
            wait(3); x = sh("dumpsys notification --noredact"); came = [t for _k, t in re.findall(r"android\.(title|text)=(?:String|SpannableString) \((.*?)\)\n", x.split("Archive")[0]) if "NFP" in t or "spreads" in t]
        say("IT CAME:" if came else "NOTHING CAME", came, "at", now_on_phone(), "| process", sh(f"pidof {pkg}") or "closed"); sh("cmd statusbar expand-notifications"); wait(2); shot("shade"); tap("NFP", after=10); shot("news_opened"); texts("after a tap"); sh("cmd statusbar collapse"); sh(now0.strftime("date %m%d%H%M%Y.%S")); wait(3); logs("news")

    def mt5_says(key_, many, mine=3):
        now, off = int(time.time()), 7200; rows = []
        for n in range(many):
            at, win, who = now - (many - n) * 4 * 3600, n % 5 in (0, 2), 1 if n % (many // mine) == 1 else 3; nm, magic = (("SMC 5-step", 102430), ("Channel H1", 102030), ("LR break", 109200))[n % 3] if who == 3 else ("", 0)
            rows.append([1000 + n, "XAUUSDc", 1 if n % 2 else -1, .02, at - 5400 + off, at + off, 2650.1, 2655.2, 96.5 if win else -41.0, magic, nm, 5 if win else 4, 41.0 if who == 3 else 0, who])
        raw = {"v": 1, "acc": "3255", "srv": "Exness-MT5Real21", "cur": "USC", "demo": 0, "lev": 2000, "bal": 5384.0, "eq": 5425.5, "off": off, "at": now, "open": [[9001, "XAUUSDc", 1, .03, now - 3600 + off, 2641.2, 41.5, 102430, "SMC 5-step"]], "cash": [[7, now - 50 * 86400 + off, 5000.0]], "trades": rows}
        post.ask("PUT", f"r/{L.place(key_)}/phonetest123", {"t": {".sv": "timestamp"}, "d": M.lock(key_, "t", raw)}, "print=silent")

    def link():
        section("the link to MT5"); seed(pkg, people()); start(pkg, "link_app", (9,)); open_trading(); tap("Link MT5", exact=True, after=3) or tap("Link MT5", after=3); shot("link"); texts("before it"); scroll_to("Begin", exact=True); tap("Begin", exact=True, after=2); kept = until("the place is made", lambda: json.loads(saved(pkg, "trade_link") or "null"), 40)
        if not kept:
            shot("no_link"); texts("no link"); logs("link"); return
        links.append(kept); k = kept["key"]; wait(2); shot("waiting"); texts("the steps"); say("the place is there:", bool(post.ask("GET", f"a/{L.place(k)}/v")))
        tap("Send the helper", after=6); say("in front:", front()); shot("share"); texts("the share list"); f = sh(f"find /data/data/{pkg} -name 'Linton_Link*' | head -1"); say("the file:", f, sh(f"wc -c < {f}") if f else "", "| the code is in it:", sh(f"grep -c {k} {f}") if f else ""); back(2.5); say("back in:", front())
        sent = time.time(); mt5_says(k, 300); until("300 trades are in the journal", lambda: len(trades()) == 300, 60); wait(2); shot("linked"); texts("linked"); back(2.5); shot("full"); texts("trading"); swipe_up(500); shot("full2"); to_top(); swipe_up(160)
        tap("EAs", exact=True, after=3.5); shot("modules"); texts("modules"); tap("Channel H1", after=3); shot("module"); texts("one module"); back(2.5); say("back to all modules:", bool(find("SMC 5-step"))); back(2.5); swipe_up(160); tap("Journal", exact=True, after=3.5); shot("journal_full"); scroll_to("Choose the strategy"); tap("Choose the strategy", after=3); shot("strategy"); texts("which strategy"); below("Which strategy did you use?", "Breakout"); shot("strategy2"); tap("Use this name", after=2.5); shot("strategy3"); texts("the next one")
        tap("Also for my next", after=1); tap("Breakout", exact=True, after=2.5); shot("strategy4"); texts("the one after it"); tap("Close", exact=True, after=2.5); shot("journal_named"); say("settings:", saved(pkg, "trading")); say("strategies:", [(t["own"], t["net"]) for t in trades() if t["own"]], "| still without one:", sum(1 for t in trades() if t["how"] == "phone" and not t["own"]))
        section("the app is closed, and one more trade is closed in MT5"); key(3, 2); sh(f"am kill {pkg}"); mt5_says(k, 301); start(pkg, "again", (5, 7, 9)); until("the new one is there", lambda: len(trades()) == 301, 40); shot("again_home"); texts("Home"); say("your strategies are still there:", sum(1 for t in trades() if t["own"]))
        section("the loss limit goes to MT5"); open_trading(); scroll_to("Set a loss limit"); tap("Set a loss limit", after=2.5); type_into(0, "30"); hide(); tap("Save", exact=True, after=4); say("MT5 reads:", M.unlock(k, "s", post.ask("GET", f"a/{L.place(k)}/d"))); shot("limit_mt5")
        section("the end of the link"); to_top(); swipe_up(160); tap("MT5 linked", after=3.5); tap("Look now", after=4); shot("looked"); texts("looked"); scroll_to("End the link"); tap("End the link", after=2); shot("end_ask"); tap("End it", exact=True, after=4); shot("ended"); until("nothing is left online", lambda: post.ask("GET", f"r/{L.place(k)}") is None and post.ask("GET", f"a/{L.place(k)}") is None, 30); say("the journal is still there:", len(trades())); logs("link")

    def many():
        section("3000 trades"); now = int(now_on_phone().replace(tzinfo=datetime.timezone(datetime.timedelta(hours=1))).timestamp()); blank = {f: "" for f in F.FIELDS}
        lots_ = [{**blank, "id": f"3255-{n}", "sym": "XAUUSDc", "side": 1 if n % 2 else -1, "lots": .02, "in": now - n * 9000 - 4000, "out": now - n * 9000, "a": 2650.1, "b": 2655.2, "net": 96.5 if n % 5 in (0, 2) else -41.0, "mod": ("SMC 5-step", "Channel H1", "LR break", "GoldTrafficLight", "News straddle")[n % 5], "magic": 7, "why": "sl", "risk": 41.0, "how": "robot", "cur": "USC", "acc": "3255"} for n in range(3000)]
        seed(pkg, people(trades=F.pack(lots_))); start(pkg, "many", (3, 6, 9)); tap("Tools", exact=True, after=2.5); scroll_to("Forex trading"); at = find("Forex trading")
        t = time.time(); sh(f"input tap {at[1][0]} {at[1][1]}"); until("the page is open", lambda: find("Lot size", exact=True), 30); shot("many"); swipe_up(160); tap("EAs", exact=True, after=3); shot("many_modules"); back(2.5); swipe_up(160); tap("Journal", exact=True, after=3); shot("many_journal"); guarded(lambda: speed(pkg, "the journal")); say("memory:", sh(f"dumpsys meminfo {pkg} | grep 'TOTAL PSS'")); logs("many")

    def off():
        section("turned off, and on again"); seed(pkg, people()); start(pkg, "off_app", (9,)); open_trading()
        scroll_to("Turn trading off", dp=420)
        tap("Turn trading off", after=2); shot("off_ask"); tap("Turn it off", exact=True, after=3); shot("off"); texts("turned off"); back(2.5); scroll_to("Forex trading"); texts("Tools"); tap("Forex trading", after=3); tap("Turn it on again", after=3); shot("on_again"); say("it is back:", bool(find("Lot size", exact=True))); logs("off")
    for step in (before_news, link, many, off) if what.startswith("link") else (before_news,) if what.startswith("news") else (lots, typed, limits, broker, rate):
        guarded(step)
    for one in links:
        try:
            M.take_away(post, one)
        except Exception as ex:
            say("cleaning:", type(ex).__name__)
    place.kill()


def papers_run():
    """Build 84 on a phone: a document with the phone's own camera (also when the phone closes the app meanwhile), cut out of a photo that is there
    already, a PDF, a copy for a bank, the PIN, the word before one runs out, the documents in the backup under a word, and the search by amount."""
    import datetime, hashlib
    here = os.path.dirname(os.path.abspath(__file__)); name, pkg = ("new", PERSONAL) if what.endswith("_new") else ("play", PLAY)
    prepare(); install(apk(name), pkg); now0 = now_on_phone()

    def people(**more):
        return data(now_on_phone(), dict({"motion_effects": "off", "whats_new_seen": "2.2", "reminders_shown_on": str(now_on_phone().date()), "alarms_since": "2026-12-01T00:00:00", "notify_asked": "1"}, **more))

    def folder():
        return sh(f"find /data/data/{pkg} -type d -name papers | head -1")

    def retype(n, words):
        """In place of what stands in this box."""
        at = boxes()
        if n < len(at):
            sh(f"input tap {at[n][1][0]} {at[n][1][1]}"); wait(1); sh("input keyevent KEYCODE_MOVE_END"); sh("input keyevent " + " ".join(["KEYCODE_DEL"] * 40))
        type_into(n, words); hide()

    def kept():
        try:
            return json.loads(sh(f"cat {folder()}/papers.json"))["papers"] if folder() else []
        except Exception:
            return []
    short = lambda: [(d["kind"], d["number"], d["until"], d["whose"], len(d["pages"]), bool(d["file"])) for d in kept()]

    def until(label, test, most=40, every=0.3):
        began = time.time()
        while time.time() - began < most:
            try:
                got = test()
            except Exception:
                got = None
            if got:
                say(f"{label}: after {time.time() - began:.1f} s"); return got
            time.sleep(every)
        say(f"NEVER: {label}"); return None

    def camera_app(tag):
        """Whatever this camera asks for the first time, then the picture."""
        for _ in range(8):
            f = front()
            if "camera" not in f.lower() and "permission" not in f.lower():
                say("not the camera:", f); return False
            for words in ("While using the app", "Allow only while using the app", "Only this time", "ALLOW", "Allow", "NEXT", "Next", "Got it", "OK", "No thanks", "Dismiss"):
                if find(words, exact=True):
                    tap(words, exact=True, after=2); break
            else:
                break
        wait(3); shot(tag + "_camera")
        if not (tap("Shutter", after=4) if find("Shutter") else False):
            key(27, 4)
        tap("Done", after=.5) or tap("OK", exact=True, after=.5)
        return True

    def open_documents():
        if pkg not in front():
            start(pkg, "app_again", (9,))
        tap("Home", exact=True, after=2); tap("Tools", exact=True, after=2.5); scroll_to("My documents"); tap("My documents", after=3)

    def file_named(words):
        """In the phone's own list of files."""
        if not find(words):
            for way in ("Show roots", "Downloads"):
                if find(way):
                    tap(way, after=2.5)
        at = find(words); _w, high, k = p.size()
        if at and at[1][1] > high - 130 * k:  # its name is behind the phone's own buttons
            swipe_up(300); at = find(words)
        if not at:
            say("NO FILE", words); texts("the files"); return False
        sh(f"input tap {at[1][0]} {at[1][1]}"); wait(3)
        if "documentsui" in front():  # the tap went by
            say("once more:", words); shot("files_again"); at = find(words)
            if at:
                sh(f"input tap {at[1][0]} {at[1][1]}")
        return True

    def with_the_camera():
        section("a document with the phone's camera"); seed(pkg, people()); start(pkg, "app", (9,)); tap("Tools", exact=True, after=2.5); scroll_to("My documents"); shot("tools"); tap("My documents", after=3.5); shot("empty"); texts("no documents yet")
        scroll_to("Driver's licence"); tap("Driver's licence", after=2.5); shot("choice"); texts("camera or phone"); tap("Take a photo", after=6); say("in front:", front()); camera_app("one"); until("the document is kept", lambda: len(kept()) == 1, 40); wait(4); say("back in:", front()); shot("cut"); texts("cutting")
        n = kept()[0]["pages"] if kept() else []; tap("Cut out", after=.2); until("it is cut out", lambda: kept()[0]["pages"] != n, 30); wait(2); shot("page"); texts("its page"); logs("camera")
        tap("Add the back", after=2.5); tap("Take a photo", after=6); camera_app("two"); until("two sides", lambda: len(kept()[0]["pages"]) == 2, 40); wait(4); tap("Turn", exact=True, after=3); shot("turned"); tap("As it is", after=3); shot("back_side"); texts("with its back"); say("kept:", short(), sh(f"ls -la {folder()}").replace("\n", " ; "))

    def details():
        section("its number, and until when it is valid"); tap("Add the details", after=2.5); shot("details"); type_into(0, "ABC12345AA01"); hide(); tap("Choose the day", after=3); shot("calendar"); texts("the calendar"); tap("OK", exact=True, after=2); type_into(1, "Ese"); hide(); shot("details_typed"); tap("Save", exact=True, after=3); shot("page_details"); texts("the page"); say("kept:", short())
        back(2.5); shot("list"); texts("the list"); logs("details")

    def closed_meanwhile():
        section("the phone closes the app while its camera is open"); n = len(kept()); tap("Add a document", after=2.5); shot("kinds"); tap("Voter's card", after=2.5); tap("Take a photo", after=6); before = sh(f"pidof {pkg}"); sh(f"am kill {pkg}"); wait(2)
        if sh(f"pidof {pkg}"):
            sh(f"kill -9 {before}"); wait(2)
        say("the app is closed:", not sh(f"pidof {pkg}")); camera_app("three"); until("the photo is a document", lambda: len(kept()) == n + 1, 50); wait(6); shot("after_kill"); texts("the app again"); tap("As it is", after=3); shot("after_kill2"); say("kept:", short()); logs("closed")

    def from_the_phone():
        section("a photo that is on the phone already")
        for f in ("licence.jpg", "licence_back.jpg", "papers.pdf"):
            adb("push", os.path.join(here, f), f"/sdcard/Download/{f}"); sh(f"am broadcast -a android.intent.action.MEDIA_SCANNER_SCAN_FILE -d file:///sdcard/Download/{f}")
        if not old_camera:
            open_documents()
        else:
            seed(pkg, people()); start(pkg, "app", (9,)); open_documents()
        n = len(kept()); tap("Add a document", after=2.5) if n else scroll_to("NIN slip"); tap("NIN slip", after=2.5); tap("Choose one", after=5); shot("files")
        if file_named("licence.jpg"):
            until("kept", lambda: len(kept()) == n + 1, 40); until("the line around it", lambda: find("line around it"), 30, 0.1); shot("found"); texts("found"); had = kept()[0]["pages"]; tap("Cut out", after=.1); until("cut out", lambda: kept()[0]["pages"] != had, 30); wait(2); shot("straight"); texts("its page")
            f = kept()[0]["pages"][0]; adb("shell", f"cp {folder()}/{f} /sdcard/Download/cut_{pkg[-4:]}.jpg"); adb("pull", f"/sdcard/Download/cut_{pkg[-4:]}.jpg", f"{p.OUT}/r_{what}_cut_out.jpg"); say("the picture:", sh(f"ls -la {folder()}/{f}"))
        logs("found")
        tap("More", exact=True, after=2); shot("more"); texts("more"); tap("Close", exact=True, after=1.5); w, _h, k = p.size(); sh(f"input tap {w // 2} {round(200 * k)}"); wait(3); shot("large"); texts("large"); back(2)

    def a_copy():
        section("a copy for a bank"); scroll_to("Send a copy"); tap("Send a copy", after=2.5); type_into(0, "GTBank"); hide(); shot("send"); texts("the window"); mine = front(); tap("As a PDF", after=.1); until("the share list", lambda: front() != mine, 40); wait(3); shot("shared"); say("in front:", front()); texts("the share list")
        f = sh(f"find /data/data/{pkg}/cache -name 'NIN_slip*' | head -1"); say("the file:", f, sh(f"ls -la '{f}'") if f else ""); back(2.5); say("back in:", front())
        if f:
            sh(f"cp '{f}' /sdcard/Download/copy.pdf"); adb("pull", "/sdcard/Download/copy.pdf", f"{p.OUT}/r_{what}_copy.pdf")
        scroll_to("Send a copy"); tap("Send a copy", after=2.5); type_into(0, "Landlord"); hide(); tap("As a picture", after=.1); until("the share list", lambda: front() != mine, 40); wait(3); shot("shared2"); back(2.5); logs("copy")

    def a_pdf():
        section("a PDF with 15 pages"); open_documents(); n = len(kept()); tap("Add a document", after=2.5); scroll_to("Another document"); tap("Another document", after=2.5); tap("Choose one", after=5)
        if file_named("papers.pdf"):
            until("kept", lambda: len(kept()) == n + 1, 90); wait(3); shot("pdf"); texts("the PDF"); tap("12", exact=True, after=2.5); shot("pdf12"); tap("Give it a name", after=2.5); type_into(0, "Tenancy agreement"); hide(); tap("Save", exact=True, after=3); shot("pdf_named"); say("kept:", short())
        logs("pdf"); back(2.5); shot("list_full"); texts("the list"); guarded(lambda: speed(pkg, "documents"))

    def backup():
        section("a backup with the documents under a word, and back again"); had = short(); n = len(had); tap("Home", exact=True, after=2); tap("Tools", exact=True, after=2.5); scroll_to("Backup & restore", dp=500); tap("Backup & restore", after=3); shot("backup"); texts("backup"); type_into(0, "ese lagos 2027"); hide(); tap("Save a backup file", exact=True, after=8); shot("backup_where"); tap("SAVE", after=7) or tap("Save", exact=True, after=7); shot("backup_saved"); texts("saved")
        say("the file:", sh("ls -la /sdcard/Download | tail -5").replace("\n", " ; ")); sh(f"am force-stop {pkg}"); sh(f"pm clear {pkg}"); wait(2); seed(pkg, people(money_transactions_1="[]")); start(pkg, "fresh", (9,)); say("before:", short()); tap("Tools", exact=True, after=2.5); scroll_to("Backup & restore", dp=500); tap("Backup & restore", after=3); tap("Restore from a file", after=6)
        if file_named("Backup_"):
            wait(6); shot("restore_ask"); tap("Restore", exact=True, after=3); shot("word"); texts("the word"); type_into(0, "wrong word"); hide(); tap("Open", exact=True, after=4); shot("wrong_word"); texts("a wrong word"); retype(0, "ese  lagos 2027"); tap("Open", exact=True, after=.1); until("they are back", lambda: len(kept()) == n, 40); wait(8); shot("restored"); texts("restored"); say("THE SAME AS BEFORE:" if short() == had else "NOT THE SAME", had, short())
        open_documents(); shot("list_back"); logs("backup")

    def search():
        section("the search by amount"); rows = [{"type": "expense", "category": "Housing", "amount": 400000, "note": "Rent", "date": str(now0.date())}, {"type": "income", "category": "Salary", "amount": 650000, "note": "December pay", "date": str(now0.date())}, {"type": "expense", "category": "Food", "amount": 15000, "note": "Market", "date": str(now0.date())}, {"type": "expense", "category": "Transport", "amount": 2500, "note": "Bus", "date": str(now0.date())}]
        seed(pkg, people(money_transactions_1=json.dumps(rows))); start(pkg, "search_app", (9,)); tap("Search", exact=True, after=3); shot("search"); type_into(0, "100000"); hide(); shot("search_exact"); texts("exactly"); tap("Above", after=2); shot("search_above"); t = " ".join(texts("above")); say("above is right:", "Rent" in t and "December pay" in t and "Market" not in t)
        tap("Below", after=2); t = " ".join(texts("below")); shot("search_below"); say("below is right:", "Market" in t and "Bus" in t and "Rent" not in t); tap("Between", after=2); type_into(1, "500000"); hide(); shot("search_between"); t = " ".join(texts("between")); say("between is right:", "Rent" in t and "December pay" not in t); logs("search")

    def before_it_runs_out():
        section("the word before one runs out"); sh(f"pm grant {pkg} android.permission.POST_NOTIFICATIONS"); day = now0.replace(hour=8, minute=40, second=0, microsecond=0) + datetime.timedelta(days=1); end_ = (day.date() + datetime.timedelta(days=30)).isoformat(); sh(day.strftime("date %m%d%H%M%Y.%S")); wait(3); seed(pkg, people())
        if what.endswith("_new"):
            sh(f"cmd appops set {pkg} SCHEDULE_EXACT_ALARM allow")
        f = folder(); docs = kept(); docs = docs or [{"id": "0123456789ab", "kind": "licence", "name": "", "whose": "", "number": "", "until": "", "note": "", "added": "2027-01-01", "pages": [], "file": "", "of": 0}]; docs[0].update(kind="licence", until=end_, whose="", number="ABC12345AA01", name="")
        if not f:  # a phone without documents
            start(pkg, "first", (10,)); sh(f"am force-stop {pkg}"); base = sh(f"ls -d /data/data/{pkg}/files/data 2>/dev/null || ls -d /data/data/{pkg}/app_flutter").split()[0]; f = base + "/papers"; sh(f"mkdir -p {f}; chown $(stat -c %u:%g {base}) {f}; restorecon {f}"); say("made:", f)
        own = sh(f"stat -c %u:%g {f}"); open("/tmp/papers.json", "w").write(json.dumps({"v": 1, "papers": docs})); adb("push", "/tmp/papers.json", "/data/local/tmp/papers.json"); sh(f"cp /data/local/tmp/papers.json {f}/papers.json; chown {own} {f}/papers.json; restorecon {f}/papers.json"); start(pkg, "ring_app", (14,))
        say("handed over:", {a: b for a, b in json.loads(saved(pkg, "phone_alarms") or "{}").items() if a.startswith("paper")} or "NOTHING"); key(3, 2); sh(f"am kill {pkg}"); sh(day.replace(hour=8, minute=59, second=20).strftime("date %m%d%H%M%Y.%S")); wait(3); end, came = time.time() + 900, None
        while time.time() < end and not came:
            wait(4); came = [t for _k, t in re.findall(r"android\.(title|text)=(?:String|SpannableString) \((.*?)\)\n", sh("dumpsys notification --noredact").split("Archive")[0]) if "runs out" in t]
        say("IT CAME:" if came else "NOTHING CAME", came, "at", now_on_phone(), "| process", sh(f"pidof {pkg}") or "closed"); sh("cmd statusbar expand-notifications"); wait(2); shot("shade"); tap("runs out", after=12); shot("opened"); texts("after a tap"); sh("cmd statusbar collapse"); sh(now0.strftime("date %m%d%H%M%Y.%S")); wait(3); logs("ring")

    def with_a_pin():
        section("with a PIN"); salt = "00112233aabbccdd"; seed(pkg, people(app_pin_salt=salt, app_pin_hash=hashlib.sha256(f"{salt}|1234".encode()).hexdigest(), app_pin_recovery=hashlib.sha256(f"{salt}|lagos".encode()).hexdigest())); start(pkg, "pin_app", (9,))

        def pin():
            for c in "1234":
                tap(c, exact=True, after=.3)
            wait(4)
        pin(); open_documents(); shot("pin_fresh"); say("just after the PIN they open:", bool(find("Add a document") or find("What do you want to keep"))); tap("Home", exact=True, after=2); say("now five minutes of waiting"); wait(303); open_documents(); shot("pin_asked"); texts("asked again"); pin(); shot("pin_open"); say("after the PIN:", bool(find("Add a document") or find("What do you want to keep"))); logs("pin")

    steps = (with_the_camera, details, closed_meanwhile, from_the_phone, a_copy, a_pdf, backup, search, before_it_runs_out, with_a_pin)
    old_camera = int(sh("getprop ro.build.version.sdk") or 34) < 30 or "back" in what  # (the camera app of these old test phones falls over by itself)
    if "back" in what:
        steps = (None, None, None, before_it_runs_out) if "ring" in what else (None, None, None, from_the_phone, a_pdf, backup, before_it_runs_out)
    for step in steps[3:] if old_camera else steps:
        guarded(step)


guarded({"papers": papers_run, "papers_new": papers_run, "papers_back": papers_run, "papers_ringback": papers_run, "papers_ringback_new": papers_run, "papers_back_new": papers_run, "trade": trade_run, "trade_new": trade_run, "link": trade_run, "link_new": trade_run, "news": trade_run, "news_new": trade_run, "ahead": ahead_run, "ahead_new": ahead_run, "team": live_run, "team_new": live_run, "member": live_run, "member_new": live_run, "weather": weather_run, "weather_new": weather_run, "bell": bell_run, "bell_new": bell_run, "bell2": bell_run, "bell2_new": bell_run, "storm_play": storm_run, "storm_new": storm_run, "cash_play": cash_run, "cash_new": cash_run, "live": live_run, "live_new": live_run, "witness": live_run, "witness_new": live_run, "receipts": live_run, "receipts_new": live_run, "moving_up": moving_up, "mini": mini_run, "mini_rain": mini_rain_run, "online": online_run, "online_new": online_run, "widget": widget_run, "widget_new": widget_run, "habits": habits_run, "habits_new": habits_run, "abroad": abroad_run, "abroad_new": abroad_run, "row": row_run, "newcomer": newcomer_run, "tap": tap_run, "ads": ads_run, "alarms_play": play_alarms, "old": old_run, "store": store_run, "store2": store_run, "store3": store_run, "store4": store_run, "store5": store_run, "store6": store_run, "balance": balance_run, "balance_play": balance_run, "rounds": rounds_run, "rounds_play": rounds_run, "show": show_run, "show_play": show_run, "picker": picker_run, "update": update, "play": play, "trouble": trouble_run, "office": office_run, "office_play": office_run}[what])
say("finished")
