"""A member with an iPhone: the group's page in Safari on a simulated iPhone, with the real place. python iphone_page.py OUT"""
import datetime, json, os, re, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, "live"))
import live_ajo as L
from selenium import webdriver
OUT = sys.argv[1]; os.makedirs(OUT, exist_ok=True); t0 = time.time(); k = [0]


def say(*a): print(f"[{time.time() - t0:5.1f}s]", *a, flush=True)
def sh(*a, most=300): r = subprocess.run(a, capture_output=True, text=True, timeout=most); return (r.stdout + r.stderr).strip()


def until(label, f, most=60):
    began = time.time()
    while time.time() < began + most:
        try:
            v = f()
        except Exception as ex:
            v = None
        if v:
            say(label + ":", f"after {time.time() - began:.1f} s"); return v
        time.sleep(.3)
    say("NEVER:", label); return None


there = json.loads(subprocess.run(["xcrun", "simctl", "list", "devices", "available", "-j"], capture_output=True, text=True).stdout)["devices"]
version = lambda r: tuple(int(x) for x in re.findall(r"\d+", r.split("iOS")[-1]))
newest = max((r for r in there if "iOS" in r and any(d["name"].startswith("iPhone") for d in there[r])), key=version)
phone = next((d for d in there[newest] if re.fullmatch(r"iPhone \d+", d["name"])), None) or next(d for d in there[newest] if d["name"].startswith("iPhone"))
udid = phone["udid"]; say("iOS", ".".join(map(str, version(newest))), "on", phone["name"]); say("all systems here:", sorted(r.split(".")[-1] for r in there if there[r]))
sh("xcrun", "simctl", "boot", udid); say(sh("xcrun", "simctl", "bootstatus", udid, "-b", most=600)[-200:])


def shot(name):
    k[0] += 1; sh("xcrun", "simctl", "io", udid, "screenshot", "--type=jpeg", f"{OUT}/iphone_{k[0]:02d}_{name}.jpg")


post = L.Post(L.PLACE)
names = ["Chidi", "Ada", "Funmi", "Bola", "Emeka", "Sani"]; today = datetime.date.today()
day = lambda n: str(today + datetime.timedelta(days=n))
g = {"id": "1790000000077", "name": "Office Ajo", "members": sorted(names), "contribution_amount": 20000, "order": names, "every": "month", "due_day": 3, "current_round": 2, "round_dates": [day(-27), day(4), day(35), day(63), day(94), day(124)],
     "round_months": [], "payments": {"2": {"Chidi": True}}, "history": [{"round": 1, "collector": "Chidi", "amount": 120000, "date": day(-27), "skipped": False}], "rules": "Pay before the 28th.", "updated_at": datetime.datetime.now().isoformat(timespec="seconds"),
     "accounts": {"Ada": {"bank": "GTBank", "number": "0123456789", "name": "ADA TESTER"}}}
key, pen, (secret, door), n = L.new_key(), L.new_key(), L.new_door(), [100]


def lay(draw=None, **more):
    n[0] = L.next_number(n[0], post.now()); g.update(more); g["updated_at"] = datetime.datetime.now().isoformat(timespec="seconds")
    post.lay_down(key, pen, n[0], L.state(g, n[0], "NGN", draw, door, False, "\u20a6", "Ajo"))


said = lambda: next(iter(post.listen(key).values()))
lay()
try:
    sh("xcrun", "simctl", "openurl", udid, f"https://ovielinton-cpu.github.io/ajo/#{key}"); time.sleep(25); shot("as_from_whatsapp")
    o = webdriver.SafariOptions()
    for a, b in {"platformName": "iOS", "safari:useSimulator": True, "safari:deviceUDID": udid}.items():
        o.set_capability(a, b)
    d = webdriver.Safari(options=o); say("Safari", d.capabilities.get("browserVersion"), d.capabilities.get("platformVersion"))
    text = lambda: d.execute_script("return document.body.innerText")
    d.get(f"https://ovielinton-cpu.github.io/ajo/#{key}"); d.execute_script("window.wrong = []; addEventListener('error', e => wrong.push(String(e.message))); addEventListener('unhandledrejection', e => wrong.push(String(e.reason)));")

    def tap(words, inside=""):
        """A real tap on the last button with these words."""
        e = d.execute_script("const all = [...document.querySelectorAll(arguments[1] + ' button, ' + arguments[1] + ' a, ' + arguments[1] + ' label')].filter(b => b.innerText.includes(arguments[0])); return all[all.length - 1] || null", words, inside)
        if e is None:
            say("NO BUTTON:", words); return False
        d.execute_script("arguments[0].scrollIntoView({block: 'center'})", e); time.sleep(.4); e.click(); return True

    until("the group is on the page", lambda: d.execute_script("return !!document.querySelector('.ring')")); time.sleep(2); shot("group")
    say(" | ".join(x.strip() for x in text().splitlines() if x.strip())[:900])
    tap("Choose my name"); time.sleep(1); shot("names"); tap("Emeka", "dialog"); until("the admin sees Emeka", lambda: said()["me"] == "Emeka"); time.sleep(1); shot("emeka")
    lay(payments={"2": {"Chidi": True, "Funmi": True}}); until("a tick is on the page", lambda: "2 of 5" in text())
    tap("I have paid"); time.sleep(1.2); shot("paid_window"); tap("Without") or tap("Send"); time.sleep(1.5); until("the admin hears it", lambda: said()["paid"].get("2")); shot("said")
    lay(payments={"2": {"Chidi": True, "Funmi": True, "Emeka": True}}); until("confirmed on the page", lambda: "You have paid" in text()); time.sleep(1); shot("confirmed")
    d.execute_script("scrollTo(0, document.body.scrollHeight)"); time.sleep(1); shot("bottom")
    h = dict(g, order=[], history=[], payments={}, current_round=1, pending_due_date=day(5)); [h.pop(x, None) for x in ("round_dates", "round_months", "due_day")]
    given = [3, 0, 5, 1, 4, 2]; members = sorted(names); key2, pen2 = L.new_key(), L.new_key()
    post.lay_down(key2, pen2, 5, L.state(h, 5, "NGN", L.planned_draw(members, post.now() + 40000), door, False, "\u20a6", "Ajo"))
    d.get("about:blank"); d.get(f"https://ovielinton-cpu.github.io/ajo/#{key2}"); d.execute_script("window.wrong = []; addEventListener('error', e => wrong.push(String(e.message))); addEventListener('unhandledrejection', e => wrong.push(String(e.reason)));"); time.sleep(5); shot("countdown")
    say(" | ".join(x.strip() for x in text().splitlines() if x.strip())[:500])
    draw = L.held_draw({"id": "drawdraw"}, names, given, post.now() + 9000, ["January 2027", "February 2027", "March 2027", "April 2027", "May 2027", "June 2027"], ["Jan 2027", "Feb 2027", "Mar 2027", "Apr 2027", "May 2027", "Jun 2027"], [0, 1, 2, 3, 4, 5], "\u20a6120,000", "30 Dec 2026, 1:00 PM", [(4.4 + 7 * j, 7.7 + 7 * j) for j in range(6)])
    post.lay_down(key2, pen2, 6, L.state(h, 6, "NGN", draw, door, False, "\u20a6", "Ajo")); began = draw["at"] / 1000
    until("the page knows about the draw", lambda: "Get ready" in text(), 20); say(f"that is {began - post.now() / 1000:.1f} s before it begins")
    d.execute_script("window.frames_seen = 0; const f = () => { frames_seen++; requestAnimationFrame(f); }; f();")
    for i in range(5):
        time.sleep(6); a = d.execute_script("return frames_seen"); shot(f"draw_{i}"); say(f"picture {i}: {post.now() / 1000 - began:.1f} s after the beginning, {a} frames so far")
    time.sleep(22); shot("draw_result"); say("wrong on the page:", d.execute_script("return wrong")); post.take_away(key2, pen2, 50); d.quit()
except Exception as ex:
    import traceback; traceback.print_exc(); shot("trouble")
finally:
    post.take_away(key, pen, L.next_number(n[0], post.now()) + 1)
print("done")
