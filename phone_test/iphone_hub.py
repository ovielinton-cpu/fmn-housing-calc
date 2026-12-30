"""The app online on a simulated iPhone, like a person: Safari, the Home Screen, typing, closing, opening again without a server.
python iphone_hub.py OUT [iOS version, like 26 or 18]. The site (made with --read) lies in ./site and is served on this computer."""
import json, os, re, signal, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, "live"))
import live_ajo as L
OUT, WANT = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else ""); os.makedirs(OUT, exist_ok=True); t0 = time.time(); k = [0]
URL = "http://localhost:8600/hub/"


def say(*a): print(f"[{time.time() - t0:5.1f}s]", *a, flush=True)


def sh(*a, most=120):
    try:
        r = subprocess.run(a, capture_output=True, text=True, timeout=most); return (r.stdout + r.stderr).strip()
    except Exception as ex:
        return f"{type(ex).__name__} {ex}"[:300]


serve = lambda: subprocess.Popen([sys.executable, os.path.join(HERE, "hub_serve.py"), "8600", "site"])
server = serve()
there = json.loads(subprocess.run(["xcrun", "simctl", "list", "devices", "available", "-j"], capture_output=True, text=True).stdout)["devices"]
version = lambda r: tuple(int(x) for x in re.findall(r"\d+", r.split("iOS")[-1]))
fit = [r for r in there if "iOS" in r and any(d["name"].startswith("iPhone") for d in there[r]) and (not WANT or str(version(r)[0]) == WANT)]
newest = max(fit, key=version); phone = next((d for d in there[newest] if re.fullmatch(r"iPhone \d+", d["name"])), None) or next(d for d in there[newest] if d["name"].startswith("iPhone"))
udid = phone["udid"]; say("iOS", ".".join(map(str, version(newest))), "on", phone["name"])
sh("xcrun", "simctl", "boot", udid); say(sh("xcrun", "simctl", "bootstatus", udid, "-b", most=600)[-60:]); say("axe:", sh("axe", "--version"))


def shot(name):
    k[0] += 1; sh("xcrun", "simctl", "io", udid, "screenshot", "--type=jpeg", f"{OUT}/hub_{k[0]:02d}_{name}.jpg")


def nodes():
    """[(words, x, y, width, height)] of everything on the screen."""
    try:
        got = json.loads(subprocess.run(["axe", "describe-ui", "--udid", udid], capture_output=True, text=True, timeout=60).stdout)
    except Exception as ex:
        say("no list:", str(ex)[:120]); return []
    out = []

    def walk(n):
        f = n.get("frame") or {}; words = " / ".join(dict.fromkeys(str(n.get(x)).strip() for x in ("AXLabel", "AXValue", "title") if n.get(x)))
        if words and f:
            out.append((words, f.get("x", 0) + f.get("width", 0) / 2, f.get("y", 0) + f.get("height", 0) / 2, f.get("width", 0), f.get("height", 0)))
        for c in n.get("children") or []:
            walk(c)
    for n in got if isinstance(got, list) else [got]:
        walk(n)
    return out


def texts(label, most=1500): say(label + ":", " | ".join(dict.fromkeys(n[0].replace("\n", " / ")[:140] for n in nodes()))[:most])


def find(words, exact=False):
    hits = [n for n in nodes() if (n[0] == words or n[0].split(" / ")[0] == words if exact else words.lower() in n[0].lower()) and n[3] > 0]
    return min(hits, key=lambda n: n[3] * n[4]) if hits else None


def touch(x, y, after=1.0): sh("axe", "tap", "-x", str(round(x)), "-y", str(round(y)), "--udid", udid); time.sleep(after)


def tap(words, exact=False, after=1.5, most=25):
    end = time.time() + most
    while True:
        n = find(words, exact)
        if n:
            say(f"tap {words!r} ({n[1]:.0f}, {n[2]:.0f})"); touch(n[1], n[2], after); return True
        if time.time() > end:
            say("NOT THERE:", words); return False
        time.sleep(1)


def write(words): say("type", words, sh("axe", "type", words, "--udid", udid)[-80:]); time.sleep(1)
def pull(x1, y1, x2, y2, s=0.5): sh("axe", "swipe", "--start-x", str(x1), "--start-y", str(y1), "--end-x", str(x2), "--end-y", str(y2), "--duration", str(s), "--udid", udid); time.sleep(1.2)


def until(label, f, most=120):
    began = time.time()
    while time.time() < began + most:
        v = f()
        if v:
            say(label + ":", f"after {time.time() - began:.1f} s"); return v
        time.sleep(.5)
    say("NEVER:", label); return None


try:
    say("--- Safari"); sh("xcrun", "simctl", "openurl", udid, URL); time.sleep(12); shot("door"); texts("the door")
    for w in ("Close", "Not Now", "Continue"):  # what a new iPhone says about itself
        if find(w, True):
            tap(w, True, most=2)
    shot("door2"); pull(200, 640, 200, 300); shot("door_end")
    say("--- to the Home Screen"); (tap("More", True, 2.5, 6) or tap("Page Menu", False, 2.5, 4) or tap("...", False, 2, 3)); shot("menu"); texts("the menu"); tap("Share", True, 3, 8) or tap("Share", False, 3, 5); shot("share"); texts("the share list")
    for _ in range(4):
        if find("Add to Home Screen"):
            break
        pull(200, 700, 200, 350)
    shot("share_2"); tap("Add to Home Screen", False, 3, 6); shot("add"); texts("the question"); tap("Add", True, 4, 8); shot("home_screen"); texts("the Home Screen")
    icon = None
    for _ in range(4):
        icon = find("Linton Hub")
        if icon:
            break
        pull(340, 450, 60, 450, 0.3)
    shot("icon"); say("the icon:", icon)
    began = time.time()
    if icon:
        touch(icon[1], icon[2], 1.5)
        for s in range(4):
            shot(f"opening_{s}"); time.sleep(2)
    until("the app is open", lambda: find("I agree"), 150); say(f"from the tap on the icon until the first page: {time.time() - began:.1f} s"); shot("terms"); texts("the first page")
    tap("I agree", True, 3); shot("country"); texts("the country"); tap("Search a country", False, 2, 6); shot("keyboard"); write("Nigeria"); shot("typed"); texts("found"); tap("Nigerian naira", False, 2, 8); shot("chosen"); tap("Continue with", False, 3, 10); shot("tour"); tap("Skip", True, 3, 10)
    texts("the name"); shot("name"); n = find("Not now"); write("Ada"); shot("name_typed"); tap("Save", True, 3, 8); shot("home"); texts("home")
    say("--- an expense"); tap("Add income or expense", False, 3, 10); shot("sheet")
    for c in "2500":
        tap(c, True, .3, 4)
    tap("Food", False, 1, 5); shot("sheet_filled"); tap("Save expense", False, 3, 5); shot("saved"); time.sleep(3); shot("world"); tap("Go on", True, 3, 10); shot("home_2"); texts("home, with the expense")
    say("--- the group"); tap("Ajo", True, 3, 10); shot("ajo"); tap("Create a group", False, 3, 8); tap("Group name", False, 1.5, 6); write("Office Ajo"); shot("group_name"); tap("Create", True, 3, 6); shot("group"); texts("the set-up")
    say("--- closed, and open again without a server"); server.send_signal(signal.SIGKILL); sh("axe", "button", "home", "--udid", udid); time.sleep(2)
    say(sh("xcrun", "simctl", "spawn", udid, "launchctl", "list")[:0]); say("closed:", sh("xcrun", "simctl", "terminate", udid, "com.apple.webapp")[-120:]); time.sleep(2); shot("closed")
    icon = find("Linton Hub"); began = time.time()
    if icon:
        touch(icon[1], icon[2], .5)
    until("open again, without a server", lambda: find("Add income or expense"), 90); say(f"after {time.time() - began:.1f} s"); time.sleep(1); shot("again"); texts("the expense is still there"); tap("Ajo", True, 3, 8); shot("again_ajo"); texts("and the group")
except Exception:
    import traceback; traceback.print_exc(); shot("trouble"); texts("trouble")
finally:
    server.kill()
print("done")
