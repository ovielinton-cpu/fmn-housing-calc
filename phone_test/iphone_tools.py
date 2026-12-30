"""A simulated iPhone, used like a person does it: pictures, real taps, typing (with AXe, https://github.com/cameroncooke/AXe)."""
import json, os, re, subprocess, sys, time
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
sh("xcrun", "simctl", "boot", udid); say(sh("xcrun", "simctl", "bootstatus", udid, "-b", most=600)[-60:]); say("axe:", sh("axe", "--version"))


def shot(name):
    k[0] += 1; sh("xcrun", "simctl", "io", udid, "screenshot", "--type=jpeg", f"{OUT}/i{WANT or 0}_{k[0]:02d}_{name}.jpg")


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
