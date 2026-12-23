"""python3 run.py update|play  (on the computer that runs the emulator)"""
import datetime, json, os, sys, time
import phone as p
from phone import adb, back, find, front, guarded, key, logs, now_on_phone, say, saved, section, seed, sh, shot, start, swipe_up, tap, tap_dp, texts, wait
from seed import data
what = sys.argv[1]
p.state["name"] = what
PERSONAL, PLAY = "com.linton.naira_finance_hub.personal", "com.linton.naira_finance_hub"


def prepare():
    section("the phone")
    adb("wait-for-device", timeout=200)
    say(adb("root")); time.sleep(3); adb("wait-for-device")
    sh("settings put global window_animation_scale 0; settings put global transition_animation_scale 0; settings put global animator_duration_scale 1")
    sh("settings put system screen_off_timeout 1800000; svc power stayon true; input keyevent 82")
    sh("setprop persist.sys.timezone Africa/Lagos; cmd alarm set-timezone Africa/Lagos")
    adb("logcat", "-G", "16M")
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
    f = find("note") or find("What was it")
    if f:
        sh(f"input tap {f[1][0]} {f[1][1]}"); wait(2)
    sh("input text 'bus%sto%swork'"); wait(1.5)
    shot(f"{prefix}_keyboard")
    back(1.5); shot(f"{prefix}_keyboard_closed")
    tap("Save")
    wait(1); shot(f"{prefix}_saved")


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
    seed(PERSONAL, data(now_on_phone(), {"motion_effects": "off"}))
    start(PERSONAL, "old_home", (4, 9, 15))
    texts("old home")
    logs("old")
    section("the new one, installed over it")
    before = saved(PERSONAL, "money_transactions_1")
    sh(f"am force-stop {PERSONAL}")
    install(apk("new"), PERSONAL, grant=False)
    say("listener still allowed:", sh("cmd notification list_listeners 2>/dev/null; settings get secure enabled_notification_listeners")[-300:])
    start(PERSONAL, "new_first", (1, 2, 3, 4, 6, 9, 14))
    logs("new_first")
    after = saved(PERSONAL, "money_transactions_1")
    say("records kept:", before is not None and before == after, "|", len(json.loads(after or "[]")), "entries")
    texts("first screen")
    tap("Got it", after=2.5); shot("new_reminders"); texts("reminders"); tap("OK", exact=True); shot("new_home")
    say("asked the phone for:", saved(PERSONAL, "phone_alarms"))
    alarms(PERSONAL)
    guarded(lambda: look_round("new", PERSONAL))
    logs("new_pages")
    guarded(reminders)
    logs("reminders")
    guarded(bank_alert)
    logs("bank")
    guarded(speed)
    guarded(reboot)
    logs("reboot")


def reminders():
    section("a reminder with the app closed")
    seed(PERSONAL, dict(data(now_on_phone(), {"motion_effects": "off", "whats_new_seen": "2.0", "reminders_shown_on": str(now_on_phone().date())}, todo_minutes=4)))
    start(PERSONAL, "rem_open", (6,))
    say("asked the phone for:", saved(PERSONAL, "phone_alarms"))
    alarms(PERSONAL)
    say("may ring on the minute:", sh(f"cmd appops get {PERSONAL} SCHEDULE_EXACT_ALARM"))
    key(3, 2)
    say("process", sh(f"pidof {PERSONAL}")); sh(f"am kill {PERSONAL}"); wait(1)
    say("process after the phone closed it:", sh(f"pidof {PERSONAL}") or "gone")
    due = json.loads(saved(PERSONAL, "phone_alarms") or "{}").get("todo:d3")
    say("due", due, "now", now_on_phone())
    end = time.time() + 900
    rang = None
    while time.time() < end:
        n = sh(f"dumpsys notification --noredact | grep -A25 'pkg={PERSONAL}' | grep -E 'android.title|android.text|icon=' | head -8")
        if "DSTV" in n:
            rang = now_on_phone(); say("RANG at", rang, "|", n.replace("\n", " ")[:500]); break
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
    say("to-do now:", [(x["text"], x["done"], x.get("notified")) for x in json.loads(saved(PERSONAL, "month_todos") or "[]")])
    section("a tap on a reminder opens the right page")
    tap("Tools"); tap("Settings"); swipe_up(500); shot("rem_settings"); texts("settings")
    if tap("Try a reminder", after=2):
        shot("rem_try")
        tap("OK", exact=True) or tap("Got it") or tap("Close")
        key(3, 1); sh(f"am kill {PERSONAL}")
        for _ in range(12):
            wait(10)
            if "It works" in sh(f"dumpsys notification --noredact | grep -A25 'pkg={PERSONAL}'"):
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
    say(adb("emu", "sms", "send", "GTBank", "Acct: ******1234 Amt: NGN5,000.00 DR Desc: MOBILE TRF TO ADA FOR LUNCH Avail Bal: NGN45,000.00 Date: " + now_on_phone().strftime("%d-%b-%Y %H:%M")))
    wait(8)
    say("notifications:", sh("dumpsys notification --noredact | grep -E 'android.title|android.text' | head -8"))
    say("inbox:", sh(f"cat /sdcard/Android/data/{PERSONAL}/files/notification_inbox.jsonl")[-600:])
    start(PERSONAL, "bank_after", (3, 9, 16))
    now_n = json.loads(saved(PERSONAL, "money_transactions_1") or "[]")
    say("entries before", count, "after", len(now_n), now_n[0] if now_n else "")


def speed(pkg=PERSONAL):
    section("how long the app takes to open")
    for i in range(3):
        sh(f"am force-stop {pkg}"); wait(2)
        adb("logcat", "-c")
        t = time.time()
        sh(f"am start -W -n {pkg}/.MainActivity")
        ready = None
        while time.time() - t < 40:
            if any("Tools" in x for x, _c, _b in p.nodes()):
                ready = time.time() - t; break
        say(f"opening {i + 1}: page readable after {ready and round(ready, 1)} s", sh("logcat -d | grep -E 'Displayed.*naira|Fully drawn'")[-200:])
    say("memory:", sh(f"dumpsys meminfo {pkg} | grep -E 'TOTAL PSS|TOTAL:'"))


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
    install(apk("play"), PLAY)
    section("a new user")
    start(PLAY, "play_first", (2, 4, 6, 9, 14, 20))
    texts("first")
    logs("play_first")
    seed(PLAY, data(now_on_phone(), {"motion_effects": "off"}))
    start(PLAY, "play_home", (3, 6, 10, 16))
    texts("home")
    tap("Got it", after=2.5); shot("play_reminders"); tap("OK", exact=True); shot("play_home")
    guarded(lambda: look_round("play", PLAY))
    logs("play_pages")
    guarded(closed_by_android)
    logs("play_closed")
    guarded(lambda: speed(PLAY))
    guarded(play_reminder)
    logs("play_end")


def closed_by_android():
    section("Android closes the screen but keeps the app in memory")
    start(PLAY, "keep_before", (5,))
    sh("settings put global always_finish_activities 1")
    key(3, 3)
    say("process:", sh(f"pidof {PLAY}"), "| screens:", sh(f"dumpsys activity activities | grep -c '{PLAY}/.MainActivity'"))
    start(PLAY, "keep_after", (3, 8, 15))
    texts("after")
    sh("settings put global always_finish_activities 0")
    sh(f"am force-stop {PLAY}")


def play_reminder():
    section("a to-do reminder while the app is in the background")
    seed(PLAY, data(now_on_phone(), {"motion_effects": "off", "whats_new_seen": "2.0", "reminders_shown_on": str(now_on_phone().date())}, todo_minutes=3))
    start(PLAY, "prem_open", (6,))
    back(2)
    say("on the screen:", front(), "| process", sh(f"pidof {PLAY}"))
    end = time.time() + 330
    while time.time() < end:
        if "DSTV" in sh(f"dumpsys notification --noredact | grep -A25 'pkg={PLAY}'"):
            say("RANG at", now_on_phone()); break
        wait(8)
    shade("prem_shade")
    sh("cmd statusbar collapse")


guarded({"update": update, "play": play}[what])
say("finished")
