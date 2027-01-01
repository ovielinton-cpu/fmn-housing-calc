"""Drives the emulator and keeps a picture of every step."""
import datetime, io, os, re, subprocess, time
import xml.etree.ElementTree as ET
from PIL import Image
OUT = "out"
os.makedirs(OUT, exist_ok=True)
T0 = time.time()
state = {"n": 0, "name": "run"}


def say(*a):
    line = f"[{time.time() - T0:6.1f}s] " + " ".join(str(x) for x in a)
    print(line, flush=True)
    with open(f"{OUT}/{state['name']}_log.txt", "a") as f:
        f.write(line + "\n")


def adb(*args, timeout=60, binary=False, quiet=True):
    try:
        r = subprocess.run(["adb", *args], capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        say("TIMEOUT adb", *args)
        return b"" if binary else ""
    if binary:
        return r.stdout
    text = (r.stdout + r.stderr).decode("utf-8", "replace").strip()
    if not quiet:
        say("adb", *args, "->", text[:600])
    return text


def sh(cmd, timeout=60, quiet=True):
    return adb("shell", cmd, timeout=timeout, quiet=quiet)


def shot(name, scale=0.5):
    state["n"] += 1
    raw = adb("exec-out", "screencap", "-p", binary=True, timeout=40)
    try:
        im = Image.open(io.BytesIO(raw)).convert("RGB")
    except Exception as ex:
        say("no picture", name, ex)
        return None
    im.resize((round(im.width * scale), round(im.height * scale)), Image.LANCZOS).save(f"{OUT}/{state['name']}_{state['n']:02d}_{name}.jpg", quality=80)
    say("shot", f"{state['n']:02d}", name)
    return im


def wait(s):
    time.sleep(s)


def nodes():
    """Everything readable on the screen: [(text, (x, y), (left, top, right, bottom))]."""
    for _ in range(3):
        msg = sh("uiautomator dump /sdcard/u.xml", timeout=40)
        if "dumped" in msg:
            break
        time.sleep(1)
    else:
        say("no dump:", msg[:200])
        return []
    xml = adb("exec-out", "cat", "/sdcard/u.xml", binary=True).decode("utf-8", "replace")
    out = []
    try:
        for e in ET.fromstring(xml).iter("node"):
            t = " ".join(x for x in (e.get("text"), e.get("content-desc"), e.get("hint")) if x).strip()
            m = re.findall(r"\d+", e.get("bounds", ""))
            if t and len(m) == 4:
                l, tp, r, b = map(int, m)
                out.append((t, ((l + r) // 2, (tp + b) // 2), (l, tp, r, b)))
    except ET.ParseError as ex:
        say("bad dump", ex)
    stuck = next((t for t, _c, _b in out if "isn't responding" in t), None)
    if stuck and not state.get("in_popup"):  # the phone's own message (on a slow emulator mostly about the launcher) hides everything
        say("MESSAGE ON THE SCREEN:", stuck)
        spot = next((c for t, c, _b in out if t == "Wait"), None) or next((c for t, c, _b in out if t == "Close app"), None)
        if spot:
            sh(f"input tap {spot[0]} {spot[1]}"); time.sleep(2.5)
            state["in_popup"] = True
            try:
                return nodes()
            finally:
                state["in_popup"] = False
    return out


def boxes():
    """The text boxes on the screen from top to bottom: [(what stands in it, (x, y))]. (Android 10 doesn't tell their labels.)"""
    sh("uiautomator dump /sdcard/u.xml", timeout=40)
    out = []
    try:
        for e in ET.fromstring(adb("exec-out", "cat", "/sdcard/u.xml", binary=True).decode("utf-8", "replace")).iter("node"):
            m = re.findall(r"\d+", e.get("bounds", ""))
            if e.get("class", "").endswith("EditText") and len(m) == 4:
                l, tp, r, b = map(int, m)
                out.append((e.get("text") or "", ((l + r) // 2, (tp + b) // 2)))
    except ET.ParseError as ex:
        say("bad dump", ex)
    return sorted(out, key=lambda b: b[1][1])


def type_into(n, words, after=1.0):
    """Types into the n-th text box. (After each one the page may have moved, so they are looked up again.)"""
    there = boxes()
    if n >= len(there):
        say("NO BOX", n, "of", len(there))
        return False
    x, y = there[n][1]
    sh(f"input tap {x} {y}"); time.sleep(1.2)
    sh(f"input text {str(words).replace(' ', '%s')}"); time.sleep(after)
    return True


def texts(label="texts"):
    seen = [t.replace("\n", " / ") for t, _c, _b in nodes()]
    say(label + ":", " | ".join(seen)[:3000])
    return seen


def find(label, exact=False):
    low = label.lower()
    hits = [(t, c, b) for t, c, b in nodes() if (t.lower() == low if exact else low in t.lower())]
    hits.sort(key=lambda h: (h[2][2] - h[2][0]) * (h[2][3] - h[2][1]))
    return hits[0] if hits else None


def tap(label, exact=False, after=1.5, tries=2):
    for _ in range(tries):
        h = find(label, exact)
        if h:
            say("tap", repr(label), h[1])
            state.setdefault("spots", {})[label] = h[1]
            sh(f"input tap {h[1][0]} {h[1][1]}")
            time.sleep(after)
            return True
        time.sleep(1.5)
    say("NOT FOUND:", label)
    return False


def tap_again(label, after=1.5):
    """Where this was tapped before. (While something moves on the screen, Android can't say what is on it.)"""
    x, y = state["spots"][label]
    say("tap again", repr(label), (x, y))
    sh(f"input tap {x} {y}")
    time.sleep(after)


def size():
    m = re.findall(r"(\d+)x(\d+)", sh("wm size"))
    d = re.findall(r"density: (\d+)", sh("wm density"))
    return int(m[-1][0]), int(m[-1][1]), int(d[-1]) / 160


def tap_dp(x, y, after=1.5, from_bottom=False):
    w, h, k = size()
    px, py = round(x * k), round(h - y * k) if from_bottom else round(y * k)
    say("tap at", px, py)
    sh(f"input tap {px} {py}")
    time.sleep(after)


def swipe_up(dp=400, after=1.0):
    w, h, k = size()
    sh(f"input swipe {w // 2} {round(h * 0.7)} {w // 2} {round(h * 0.7 - dp * k)} 400")
    time.sleep(after)


def key(code, after=1.0):
    sh(f"input keyevent {code}")
    time.sleep(after)


def back(after=1.2):
    key(4, after)


def hide(after=1.2):
    """The keyboard away, when it is there. (Escape closes the window behind it instead.)"""
    if re.search(r"InputShown=true|InputViewShown=true", sh("dumpsys input_method | grep -E 'InputShown|InputViewShown'")):
        key(4, after)


def scroll_to(label, exact=False, dp=300, most=14):
    """Down the page, or down a list in a window, until this can be seen."""
    for _ in range(most):
        h = find(label, exact)
        if h and h[1][1] < size()[1] * 0.80:
            return True
        swipe_up(dp, 1.0)
    say("NEVER SEEN:", label)
    return False


def front():
    """The app that is on the screen now."""
    t = sh("dumpsys activity activities | grep -E 'topResumedActivity|mResumedActivity|ResumedActivity' | head -3")
    m = re.findall(r"u0 ([\w.]+)/", t)
    return m[0] if m else t[:120]


def seed(pkg, values):
    from seed import as_xml
    sh(f"am force-stop {pkg}")
    with open("/tmp/prefs.xml", "w", encoding="utf-8") as f:
        f.write(as_xml(values))
    adb("push", "/tmp/prefs.xml", "/data/local/tmp/prefs.xml")
    d = f"/data/data/{pkg}"
    owner = sh(f"stat -c %u {d}")
    say("seed", sh(f"mkdir -p {d}/shared_prefs && cp /data/local/tmp/prefs.xml {d}/shared_prefs/FlutterSharedPreferences.xml && "
                   f"chown -R {owner}:{owner} {d}/shared_prefs && chmod 771 {d}/shared_prefs && chmod 660 {d}/shared_prefs/*.xml && restorecon -R {d}/shared_prefs && ls -la {d}/shared_prefs"))


def saved(pkg, name):
    import html
    x = sh(f"cat /data/data/{pkg}/shared_prefs/FlutterSharedPreferences.xml")
    m = re.search(rf'<string name="flutter\.{re.escape(name)}">(.*?)</string>', x, re.S)
    return html.unescape(m.group(1)) if m else None


def logs(tag):
    raw = adb("logcat", "-d", "-v", "time", binary=True, timeout=60).decode("utf-8", "replace")
    keep = [l for l in raw.splitlines() if re.search(r"flet|flutter|python|AndroidRuntime|DEBUG  |FATAL|naira|ActivityManager: Kill|libc  ", l, re.I)]
    with open(f"{OUT}/{state['name']}_logcat_{tag}.txt", "w") as f:
        f.write("\n".join(keep[-4000:]))
    bad = [l for l in keep if re.search(r"Traceback|Exception|Error|FATAL|SIGSEGV|SIGABRT", l)]
    say(f"logcat {tag}: {len(keep)} lines, {len(bad)} with trouble")
    for l in bad[:25]:
        say("   ", l[:260])
    adb("logcat", "-c")


def now_on_phone():
    return datetime.datetime.strptime(sh("date '+%Y-%m-%d %H:%M:%S'"), "%Y-%m-%d %H:%M:%S")


def start(pkg, label, seconds=(2, 4, 7, 12)):
    """Opens the app and takes a picture after each of these waits."""
    t = time.time()
    say(label, sh(f"am start -W -n {pkg}/.MainActivity | grep -E 'Status|TotalTime|LaunchState'").replace("\n", " "))
    for s in seconds:
        time.sleep(max(0, t + s - time.time()))
        shot(f"{label}_{s}s")


def section(title):
    say("=" * 10, title)


def guarded(fn, name=""):
    """One broken step never hides the others."""
    import traceback
    name = name or re.sub(r"\W", "", fn.__name__)
    try:
        fn()
    except Exception:
        say("STEP FAILED", name, traceback.format_exc()[-1500:])
        shot("failed_" + name)
