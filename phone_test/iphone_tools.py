"""A simulated iPhone, used like a person does it: pictures, real taps, typing (with an XCUITest, finger/)."""
import json, os, re, shutil, subprocess, sys, time
OUT, WANT = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else ""); os.makedirs(OUT, exist_ok=True); t0 = time.time(); k = [0]


def say(*a): print(f"[{time.time() - t0:5.1f}s]", *a, flush=True)


def sh(*a, most=120):
    try:
        r = subprocess.run(a, capture_output=True, text=True, timeout=most); return (r.stdout + r.stderr).strip()
    except Exception as ex:
        return f"{type(ex).__name__} {ex}"[:300]


there = json.loads(subprocess.run(["xcrun", "simctl", "list", "devices", "available", "-j"], capture_output=True, text=True).stdout)["devices"]
version = lambda r: tuple(int(x) for x in re.findall(r"\d+", r.split("iOS")[-1]))
fit = [r for r in there if "iOS" in r and any(d["name"].startswith("iPhone") for d in there[r]) and (not WANT or str(version(r)[0]) == WANT)]
newest = max(fit, key=version); phone = next((d for d in there[newest] if re.fullmatch(r"iPhone \d+", d["name"])), None) or next(d for d in there[newest] if d["name"].startswith("iPhone"))
udid = phone["udid"]; say("iOS", ".".join(map(str, version(newest))), "on", phone["name"])
sh("xcrun", "simctl", "boot", udid); say(sh("xcrun", "simctl", "bootstatus", udid, "-b", most=600)[-60:])


def shot(name):
    k[0] += 1; sh("xcrun", "simctl", "io", udid, "screenshot", "--type=jpeg", f"{OUT}/i{WANT or 0}_{k[0]:02d}_{name}.jpg")


# ---- the finger: an XCUITest that waits for orders (finger/)
BRIDGE = os.path.expanduser("~/hubbridge"); shutil.rmtree(BRIDGE, ignore_errors=True); os.makedirs(BRIDGE)
FINGER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "finger"); order_no = [0]; trouble = [None]
SAFARI, BOARD, WEBAPP = "com.apple.mobilesafari", "com.apple.springboard", "com.apple.webapp"; front = [SAFARI]
say(sh("xcodegen", "generate", "--spec", os.path.join(FINGER, "project.yml"), "--project", FINGER)[-200:])
finger = subprocess.Popen(["xcodebuild", "test", "-project", os.path.join(FINGER, "Finger.xcodeproj"), "-scheme", "Finger", "-destination", f"platform=iOS Simulator,id={udid}", "-derivedDataPath", "/tmp/fingerdata"], stdout=open(f"{OUT}/finger.log", "w"), stderr=subprocess.STDOUT)
for _ in range(900):
    if os.path.exists(BRIDGE + "/ready") or finger.poll() is not None:
        break
    time.sleep(1)
say("the finger is", "ready" if os.path.exists(BRIDGE + "/ready") else "NOT READY: " + open(f"{OUT}/finger.log").read()[-3000:])


def ask(what, most=120, **more):
    """One order for the finger, and its answer."""
    n = order_no[0]; order_no[0] += 1
    if finger.poll() is not None:
        raise RuntimeError("the finger is gone: " + open(f"{OUT}/finger.log").read()[-1500:])
    with open(f"{BRIDGE}/cmd_{n}.tmp", "w") as f:
        json.dump({"do": what, "app": front[0], **more}, f)
    os.rename(f"{BRIDGE}/cmd_{n}.tmp", f"{BRIDGE}/cmd_{n}.json"); end = time.time() + most
    while time.time() < end:
        if os.path.exists(f"{BRIDGE}/res_{n}.json"):
            got = json.load(open(f"{BRIDGE}/res_{n}.json"))
            if not got.get("ok") and str(got.get("why"))[-120:] != trouble[0]:
                trouble[0] = str(got.get("why"))[-120:]; say("the finger says:", what, str(got.get("why"))[:300])
            return got
        time.sleep(.05)
    say("no answer from the finger:", what); return {}


def nodes():
    """[(words, x, y, width, height)] of everything on the screen."""
    return [(" / ".join(dict.fromkeys(str(x).strip() for x in n[:2] if str(x).strip())), n[2], n[3], n[4], n[5]) for n in ask("tree").get("nodes", [])]


def texts(label, most=1500): say(label + ":", " | ".join(dict.fromkeys(n[0].replace("\n", " / ")[:140] for n in nodes()))[:most])


def find(words, exact=False):
    hits = [n for n in nodes() if (n[0] == words or n[0].split(" / ")[0] == words if exact else words.lower() in n[0].lower()) and n[3] > 0]
    return min(hits, key=lambda n: n[3] * n[4]) if hits else None


def touch(x, y, after=1.0): ask("tap", x=float(x), y=float(y)); time.sleep(after)


def press(words, after=3):
    """A line of the phone's own lists, found by the phone itself."""
    say("press", words); got = ask("press", text=words).get("ok"); time.sleep(after); return bool(got)


def rest(words, exact=False):
    """Where it stands when it has come to rest (lists slide in)."""
    n = find(words, exact)
    for _ in range(12):
        if n is None:
            return None
        time.sleep(.3); m = find(words, exact)
        if m and abs(m[1] - n[1]) < 2 and abs(m[2] - n[2]) < 2:
            return m
        n = m
    return n


def tap(words, exact=False, after=1.5, most=25):
    end = time.time() + most
    while True:
        n = rest(words, exact)
        if n:
            say(f"tap {words!r} ({n[1]:.0f}, {n[2]:.0f})"); touch(n[1], n[2], after); return True
        if time.time() > end:
            say("NOT THERE:", words); return False
        time.sleep(1)


def write(words):
    """On the phone's own keyboard, key by key (typeText waits a minute for a page that never stands still)."""
    began = time.time(); keys = {}
    for n in nodes():
        name = n[0].split(" / ")[0]
        if n[2] > 440 and 20 < n[4] < 80 and (len(name) == 1 or name in ("space", "shift", "Shift")):
            keys[name.lower()] = (n[1], n[2], name)
    if "e" not in keys:
        say("NO KEYBOARD for", words, "|", " ".join(keys)); return False
    capital = keys["e"][2] == "E"
    for c in words:
        k = keys.get("space" if c == " " else c.lower())
        if k is None:
            say("no key for", c); continue
        if c.isupper() and not capital and "shift" in keys:
            touch(*keys["shift"][:2], .25)
        touch(k[0], k[1], .12); capital = False
    time.sleep(1); say(f"typed {words!r} in {time.time() - began:.1f} s"); return True


def pull(x1, y1, x2, y2, s=0.5): ask("drag", x1=float(x1), y1=float(y1), x2=float(x2), y2=float(y2)); time.sleep(1.2)


def no_tip():
    """A new iPhone explains Safari in a small window over the page: away with it."""
    for k in range(4):
        n = find("Close", True)
        if not n or not find("View Bookmarks"):
            return
        touch(n[1], n[2], 2.5)


def open_page(url, words):
    """Opens the page in Safari and waits until it is really there: Safari's own windows on a new iPhone can swallow the first try."""
    for k in range(5):
        sh("xcrun", "simctl", "openurl", udid, url); end = time.time() + (60 if k else 40)
        while time.time() < end:
            if find("View Bookmarks"):
                no_tip()
            if find(words):
                time.sleep(2)
                if find(words) and not find("View Bookmarks"):
                    say(f"{words!r} is on the screen, try {k + 1}"); return True
            time.sleep(1)
    say("NEVER:", words); return False


def until(label, f, most=120):
    began = time.time()
    while time.time() < began + most:
        v = f()
        if v:
            say(label + ":", f"after {time.time() - began:.1f} s"); return v
        time.sleep(.5)
    say("NEVER:", label); return None
