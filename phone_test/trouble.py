"""The three things he reported: a hang after being minimized, an error in Bank alerts, and lag while scrolling."""
import datetime, json, os, re, threading, time
import phone as p
from phone import adb, back, find, key, now_on_phone, say, saved, section, seed, sh, shot, start, tap, texts, wait
from seed import data

ALERTS = ["Txn:DR\nAc:2XX..26X\nAmt:NGN {a}.00\nDes:POS Trf {w}\nDate:{d}\nBal:NGN 41,200.00\nDial *919#",
          "Txn: CR Ac:2XX..26X Amt:NGN {a}.00 Des:TRF FRM {w} Date:{d} Bal:NGN 141,200.00",
          "Acct: ****4021 Amt: NGN{a}.00 DR Desc: NIP/{w}/Transfer Avail Bal: NGN12,040.11 Date: {d}",
          "\U0001F389\U0001F525 Yello! Recharge \u20a6{a} and get 200% bonus \U0001F4F1 valid 7 days. Dial *312# now \U0001F60D\U0001F60D {w}",
          "Your OTP is {a}. Do not share it with anyone. It expires in 10 minutes.",
          "Dear {w}, your order of N{a} has been confirmed and will arrive on {d}. Track it at https://example.com/t/{a}",
          "Good morning my dear, how was the night? {w} said you should call him when you wake up."]
NAMES = ["ADA KITCHEN", "SPAR LEKKI", "CHIDI OKAFOR", "FMN PLC SALARY", "MTN NIGERIA", "MAMA PUT", "SHOPRITE IKEJA", "BOLT RIDE"]


def many_sms(n=1500):
    section(f"{n} SMS in the phone's inbox")
    now = now_on_phone()
    rows = []
    for i in range(n):
        when = now - datetime.timedelta(minutes=17 + i * 331)
        body = ALERTS[i % len(ALERTS)].format(a=f"{(i * 137) % 48 + 1},{(i * 50) % 1000:03d}", w=NAMES[i % len(NAMES)], d=when.strftime("%d-%b-%Y %H:%M"))
        ms = int((when - datetime.datetime(1970, 1, 1)).total_seconds() * 1000) - 3600_000  # Lagos time
        who = ["UBA", "UBA", "FCMB", "MTN", "GTBank", "Jumia", "+2348030000001"][i % 7]
        rows.append((who, body.replace("'", "''"), ms))
    with open("/tmp/sms.sql", "w", encoding="utf-8") as f:
        f.write("BEGIN;\n" + "\n".join(f"INSERT INTO sms (thread_id,address,body,date,date_sent,type,read,seen) VALUES (1,'{a}','{b}',{d},{d},1,1,1);" for a, b, d in rows) + "\nCOMMIT;\n")
    adb("push", "/tmp/sms.sql", "/data/local/tmp/sms.sql")
    db = sh("ls /data/user_de/0/com.android.providers.telephony/databases/mmssms.db /data/data/com.android.providers.telephony/databases/mmssms.db 2>/dev/null").splitlines()
    say("sms store", db, sh(f"which sqlite3; sqlite3 {db[0]} < /data/local/tmp/sms.sql")[:300] if db else "")
    sh("pkill -f com.android.providers.telephony; pkill -f android.process.acore"); wait(3)
    say("SMS in the inbox now:", sh("content query --uri content://sms/inbox --projection _id | wc -l"))


def app_notes(pkg, since=0.0):
    """What the test build wrote down: long Python work and errors."""
    out = [l for l in sh(f"cat /data/data/{pkg}/cache/console.log").splitlines()]
    return out


def screen_notes():
    """(frames, build ms, raster ms, 90% build, 90% raster, worst build, stalls) since the last clear."""
    raw = adb("logcat", "-d", "-v", "epoch", timeout=60)
    n = bt = rt = 0
    b9, r9, worst, stalls = [], [], 0, []
    for l in raw.splitlines():
        m = re.search(r"NFH-FRAMES (\d+) build ([\d.]+) ([\d.]+) ([\d.]+) raster ([\d.]+) ([\d.]+) ([\d.]+)", l)
        if m:
            c = int(m[1]); n += c; bt += c * float(m[2]); rt += c * float(m[5])
            b9.append(float(m[3])); r9.append(float(m[6])); worst = max(worst, float(m[4]))
        m = re.search(r"NFH-STALL (\d+)", l)
        if m:
            stalls.append(int(m[1]))
    anr = [l[-220:] for l in raw.splitlines() if "ANR in" in l]
    return {"frames": n, "build": round(bt / n, 1) if n else 0, "raster": round(rt / n, 1) if n else 0,
            "build90": sorted(b9)[len(b9) // 2] if b9 else 0, "raster90": sorted(r9)[len(r9) // 2] if r9 else 0, "worst": worst, "stalls": stalls, "ANR": anr}


def hand(stop):
    """A phone held in a hand is never still."""
    import math
    i = 0
    while not stop.is_set():
        i += 1
        adb("emu", "sensor", "set", "acceleration", f"{2 * math.sin(i / 3):.2f}:{7 + math.cos(i / 4):.2f}:{4 + math.sin(i / 5):.2f}", timeout=5)
        time.sleep(0.1)


def scrolling(n=8):
    w, h, _k = p.size()
    for i in range(n):
        a, b = (0.72, 0.28) if i % 2 == 0 else (0.28, 0.72)
        sh(f"input swipe {w // 2} {round(h * a)} {w // 2} {round(h * b)} 130")
        time.sleep(0.55)


def threads(pkg, label):
    pid = sh(f"pidof {pkg}").split()
    if not pid:
        return
    t = sh(f"top -H -b -n 2 -d 4 -p {pid[0]} -o TID,%CPU,CMD | tail -n 60", timeout=40)
    part = t.split("TID")[-1].splitlines()[1:]
    use = []
    for l in part:
        m = re.match(r"\s*(\d+)\s+([\d.]+)\s+(.*)", l)
        if m and float(m[2]) >= 1:
            use.append(f"{m[3].strip()[:18]} {m[2]}%")
    say(f"{label}: work while nothing is touched:", ", ".join(use[:9]) or "none")


def base(extra=None):
    now = now_on_phone()
    d = data(now, {"whats_new_seen": "2.0", "reminders_shown_on": str(now.date()), "motion_effects": "off", **(extra or {})})
    tx = json.loads(d["money_transactions_1"])
    more = []
    for k in range(3):  # about 400 entries, like someone who writes everything down
        for t in tx:
            more.append(dict(t, note=f"{t['note']} {k}", amount=t["amount"] + k * 50))
    d["money_transactions_1"] = json.dumps(sorted(tx + more, key=lambda t: (t["date"], t.get("time", "")), reverse=True))
    return d


def smooth(pkg, name):
    section(f"scrolling: {name}")
    spots = {}
    seed(pkg, base()); start(pkg, f"{name}_still", (10,))
    tap("Got it", after=1.5) if find("Got it") else None
    for label in ("Home", "Money", "Ajo", "Tools"):
        h = find(label, exact=True)
        if h:
            spots[label] = h[1]
    say("places", spots)
    for look, extra in (("galaxy, still", {"theme_override": "dark"}), ("galaxy, moving", {"theme_override": "dark", "motion_effects": "on"})):
        seed(pkg, base(extra)); start(pkg, f"{name}_{look.replace(', ', '_')}", (12,))
        moving = "moving" in look
        threads(pkg, f"{name} {look}")
        stop = threading.Event()
        if moving:
            threading.Thread(target=hand, args=(stop,), daemon=True).start()
        for page in ("Home", "Money", "Tools"):
            if page != "Home":
                if page not in spots:
                    continue
                sh(f"input tap {spots[page][0]} {spots[page][1]}"); wait(2)
            adb("logcat", "-c"); wait(0.3)
            t = time.time(); scrolling(14); wait(1.1)
            r = screen_notes(); secs = time.time() - t
            say(f"SCROLL {name} | {look} | {page}: {r['frames'] / secs:.0f} pictures a second, making one: {r['build']} ms (90%: {r['build90']}, worst {r['worst']}), painting {r['raster']} ms (90%: {r['raster90']}), stood still {r['stalls'][:6]}")
        stop.set()
        busy = [l[:420] for l in app_notes(pkg) if "NFH-BUSY" in l or "NFH-PROBLEM" in l]
        say(f"{name} {look}: long Python work {len(busy)} times", *busy[-3:], sep="\n     ") if False else say(f"{name} {look}: long Python work {len(busy)} times | " + "\n     ".join(busy[-3:]))


def bank_window(pkg, name):
    section(f"Bank alerts: {name}")
    for look, extra in (("light", {}), ("galaxy", {"theme_override": "dark"})):
        seed(pkg, base(extra)); start(pkg, f"{name}_bank_open_{look}", (9, 22))
        n = len(json.loads(saved(pkg, "money_transactions_1") or "[]"))
        say("entries now", n, "| SMS read up to", saved(pkg, "sms_import_cursor_ms"))
        tap("Tools", exact=True) or tap("Tools")
        if not tap("Bank alerts", after=4):
            p.swipe_up(300); tap("Bank alerts", after=4)
        shot(f"{name}_bank_{look}"); texts("bank window")
        for l in app_notes(pkg):
            if "NFH-PROBLEM" in l or "Traceback" in l or "Error" in l:
                say("   PROBLEM:", l[:400])
        out = app_notes(pkg)
        for i, l in enumerate(out):
            if "NFH-PROBLEM" in l:
                say("\n".join(out[i:i + 60])[:4000]); break
        back(1)
    say("the listener's files:", sh(f"ls -la /sdcard/Android/data/{pkg}/files/"))


def python_busy(pkg, name):
    """Python is busy for 9 seconds without a pause: does the screen still answer?"""
    section(f"Python busy: {name}")
    seed(pkg, base({"theme_override": "dark"})); start(pkg, f"{name}_busy_open", (14,))
    uid = sh(f"stat -c %u /data/data/{pkg}")
    sh("rm -rf /data/anr/*"); adb("logcat", "-c")
    sh(f"touch /data/data/{pkg}/cache/nfh_hold; chown {uid}:{uid} /data/data/{pkg}/cache/nfh_hold")
    wait(1.5)
    w, h, k = p.size()
    t0 = time.time()
    sh(f"input tap {round(135 * k)} {round(h - 97 * k)}")
    scrolling(9)
    shot(f"{name}_busy_now")
    wait(max(0, 11 - (time.time() - t0)))
    r = screen_notes()
    say(f"BUSY {name}: stood still {r['stalls'][:8]} ms, pictures {r['frames']}, ANR {r['ANR']}")
    wait(3); shot(f"{name}_busy_after")
    say([l for l in app_notes(pkg) if "NFH-HOLD" in l])
    say("process", sh(f"pidof {pkg}") or "gone")
    start(pkg, f"{name}_busy_again", (12,))
    tap("Settings"); p.swipe_up(700); texts("settings after the busy moment"); shot(f"{name}_busy_settings")
    for l in app_notes(pkg):
        if "NFH-PROBLEM" in l:
            say("   ", l[:300])


def stacks(pid, label, times=9, gap=0.22):
    """What the screen's own thread is doing, several times in the first seconds."""
    sh("rm -f /data/anr/trace_*")
    return lambda: sh(f"for i in {' '.join(str(i) for i in range(times))}; do kill -3 {pid}; sleep {gap}; done", timeout=40)


def read_stacks(name, label):
    files = [f for f in sh("ls -tr /data/anr").split() if f.startswith("trace")]
    say(f"{label}: {len(files)} looks at the screen's thread")
    for f in files:
        raw = adb("exec-out", "cat", f"/data/anr/{f}", binary=True, timeout=60).decode("utf-8", "replace")
        when = re.search(r"----- pid \d+ at [\d-]+ ([\d:.]+)", raw)
        m = re.search(r'^"main" prio.*?\n(.*?)\n\n', raw, re.S | re.M)
        rows = [re.sub(r"^\s*(native: )?(#\d+ pc [0-9a-f]+\s+)?", "", l)[:120] for l in (m[1].splitlines() if m else []) if "native:" in l or l.strip().startswith("at ")]
        say(f"   {when[1] if when else '?'} | " + " < ".join(rows[:16]))
        with open(f"{p.OUT}/{p.state['name']}_stack_{name}_{label}_{f}.txt", "w") as g:
            g.write(raw[:400_000])


def away(pkg, name, rounds=5):
    """Minimized, squeezed out of the memory and frozen, as a real phone does after a while; then opened again."""
    section(f"minimized, then opened again: {name}")
    seed(pkg, base({"theme_override": "dark", "motion_effects": "on"})); start(pkg, f"{name}_away_open", (20,))
    stop = threading.Event(); threading.Thread(target=hand, args=(stop,), daemon=True).start()
    sh("rm -f /data/anr/*")
    still = []
    for i in range(rounds):
        pid = sh(f"pidof {pkg}")
        key(3, 2)
        sh("am start -n com.android.settings/.Settings"); wait(3); key(3, 1); wait(8)
        say("squeeze:", sh(f"am compact full {pkg} 0 2>&1 | tail -1; am freeze --sticky {pkg} 2>&1 | tail -1")[:160]); wait(18)
        adb("logcat", "-c")
        look = i in (1, 3)
        t = threading.Thread(target=stacks(pid, f"{name}{i}"), daemon=True)
        sh(f"am unfreeze --sticky {pkg}")
        t0 = time.time()
        if look:
            t.start()
        sh(f"am start -n {pkg}/.MainActivity")
        for k in range(5):
            scrolling(1)
        if i == 0:
            shot(f"{name}_back")
        wait(6)
        r = screen_notes()
        first = [x for x in r["stalls"] if x < 20000]
        if not look:
            still.append(sum(first))
        busy = [l[:420] for l in app_notes(pkg) if "NFH-BUSY" in l and float(l.split()[1]) > t0 - 3]
        say(f"BACK {name} round {i + 1}{' (looked at)' if look else ''}: process {pid} -> {sh(f'pidof {pkg}') or 'gone'}, stood still {first} ms, ANR {r['ANR']}, pictures {r['frames']}, making one {r['build']} ms (worst {r['worst']}); Python busy {len(busy)}x " + " / ".join(busy[:3]))
        if look:
            read_stacks(name, f"round{i + 1}")
    stop.set()
    say(f"RETURN {name}: the screen stood still in total {still} ms")
    p.logs(f"{name}_away")


def odd_alerts(pkg, name):
    """Messages as real phones have them: a half emoji, an impossible time, empty ones, a half line."""
    section(f"Bank alerts with odd messages: {name}")
    d = f"/sdcard/Android/data/{pkg}/files"
    sh(f"am force-stop {pkg}")
    ms = int((now_on_phone() - datetime.datetime(1970, 1, 1)).total_seconds() * 1000) - 3600_000
    lines = [{"package": "com.some.app", "title": "Odd app", "text": "hello", "posted_at": 9223372036854775807},
             {"package": "com.hihonor.mms", "title": "\ud83d", "text": "half an emoji \ud83d", "posted_at": ms - 9000},
             {"package": "com.hihonor.mms", "title": "", "text": "", "posted_at": 0},
             {"package": "com.whatsapp", "title": "Mama \U0001F970", "text": "hi \u202a \u200d", "posted_at": 9223372036854775},
             {"package": "com.hihonor.mms", "title": "UBA", "text": "Txn:DR\nAc:2XX..26X\nAmt:NGN 7,350.00\nDes:POS Trf ODD TEST\nDate:23-12-2026 12:40\nBal:NGN 41,200.00", "posted_at": ms - 5000}]
    with open("/tmp/inbox.jsonl", "w") as f:
        f.write("\n".join(json.dumps(x) for x in lines) + '\n{"half a line\n')
    owner = sh(f"stat -c %U:%G {d}")
    adb("push", "/tmp/inbox.jsonl", f"{d}/notification_inbox.jsonl"); sh(f"chown {owner} {d}/notification_inbox.jsonl; chmod 660 {d}/notification_inbox.jsonl")
    seed(pkg, base({"theme_override": "dark"})); start(pkg, f"{name}_odd_open", (12,))
    for turn in (1, 2):
        tap("Tools", exact=True); tap("Bank alerts", after=5); shot(f"{name}_odd_{turn}"); texts(f"window {turn}")
        tap("Close", exact=True) or back(1)
    say("entries with ODD TEST:", (saved(pkg, "money_transactions_1") or "").count("ODD TEST"), "| files:", sh(f"cat {d}/seen_packages.json")[:300])
    for l in app_notes(pkg):
        if "NFH-PROBLEM" in l:
            say("   PROBLEM", l[:300])


def look_back(pkg, name):
    """The app was closed because something was wrong: does it find the reason by itself?"""
    section(f"the reason why the app was closed: {name}")
    seed(pkg, base({"theme_override": "dark"})); start(pkg, f"{name}_look_first", (22,))
    say("first opening:", saved(pkg, "exit_notes_seen"), "| problems kept:", (saved(pkg, "problem_log") or "none")[:200])
    say(sh(f"am crash {pkg}")[:200]); wait(4)
    say("process after the crash:", sh(f"pidof {pkg}") or "gone")
    start(pkg, f"{name}_after_crash", (14, 17))
    say("problems kept:", (saved(pkg, "problem_log") or "none")[:700])
    pid = sh(f"pidof {pkg}"); adb("logcat", "-c")
    sh(f"kill -STOP {pid}"); w, h, k = p.size()
    for _ in range(4):
        sh(f"input tap {w // 2} {h // 2}"); wait(3)
    wait(12)
    say("not responding:", [l[-160:] for l in adb("logcat", "-d", timeout=60).splitlines() if "ANR in" in l][:2], "| process", sh(f"pidof {pkg}") or "gone")
    sh(f"kill -CONT {pid}; am kill {pkg}"); wait(2)
    say("the phone's notes:", sh(f"dumpsys activity exit-info {pkg} | grep -E 'reason=|timestamp=' | head -8").replace("\n", " / ")[:900])
    start(pkg, f"{name}_after_anr", (14, 17))
    say("problems kept:", (saved(pkg, "problem_log") or "none")[:1500])
    tap("Settings"); p.swipe_up(700); shot(f"{name}_look_settings"); texts("settings")
    say("memory list of the app:", sh(f"wc -l < /proc/$(pidof {pkg})/maps"), "lines")
