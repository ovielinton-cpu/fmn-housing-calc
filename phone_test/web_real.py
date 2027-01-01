"""A member without the app: the page on the real website, with the real place. python web_real.py OUTFOLDER"""
import datetime, os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "live"))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import live_ajo as L
from playwright.sync_api import sync_playwright
OUT = sys.argv[1]; os.makedirs(OUT, exist_ok=True)
post, t0 = L.Post(L.PLACE), time.time()
print("the place:", post.host, flush=True)


def say(*a): print(f"[{time.time() - t0:5.1f}s]", *a, flush=True)


def until(label, f, most=40):
    end, began = time.time() + most, time.time()
    while time.time() < end:
        try:
            v = f()
        except Exception as ex:
            v = None; why = ex
        if v:
            say(label + ":", f"after {time.time() - began:.1f} s"); return v
        time.sleep(.25)
    say("NEVER:", label); return None


names = ["Chidi", "Ada", "Funmi", "Bola", "Emeka", "Sani"]; today = datetime.date.today()
day = lambda n: str(today + datetime.timedelta(days=n))
g = {"id": "1790000000077", "name": "Website Ajo", "members": sorted(names), "contribution_amount": 20000, "order": names, "every": "month", "due_day": 3, "current_round": 2, "round_dates": [day(-27), day(4), day(35), day(63), day(94), day(124)],
     "round_months": [], "payments": {"2": {"Chidi": True}}, "history": [{"round": 1, "collector": "Chidi", "amount": 120000, "date": day(-27), "skipped": False}], "rules": "Pay before the 28th.", "updated_at": datetime.datetime.now().isoformat(timespec="seconds"),
     "accounts": {"Ada": {"bank": "GTBank", "number": "0123456789", "name": "ADA TESTER"}}}
key, pen, (secret, door), n = L.new_key(), L.new_key(), L.new_door(), [100]


def lay(draw=None, **more):
    n[0] = L.next_number(n[0], post.now()); g.update(more); g["updated_at"] = datetime.datetime.now().isoformat(timespec="seconds")
    post.lay_down(key, pen, n[0], L.state(g, n[0], "NGN", draw, door, False, "\u20a6", "Ajo"))


said = lambda: next(iter(post.listen(key).values()))
lay()
with sync_playwright() as p:
    if os.environ.get("ENGINE") == "webkit":  # what every browser on an iPhone is made of
        b = p.webkit.launch(); c = b.new_context(**p.devices[os.environ.get("DEVICE") or "iPhone 14"]); say("WebKit", b.version)
    else:
        b = p.chromium.launch(channel="chrome", args=["--no-sandbox"])
        c = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, user_agent="Mozilla/5.0 (Linux; Android 13; Pixel 6) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Mobile Safari/537.36")
    q = c.new_page(); q.on("console", lambda m: say("the page says:", m.text)); q.on("pageerror", lambda e: say("PAGE ERROR", e))
    k = [0]

    def shot(name):
        k[0] += 1; q.screenshot(path=f"{OUT}/web_{k[0]:02d}_{name}.jpg", type="jpeg", quality=84)
    try:
        q.goto(f"https://ovielinton-cpu.github.io/ajo/#{key}"); q.wait_for_selector(".ring", timeout=30000); say("the group is on the page"); time.sleep(1); shot("opened")
        say(" | ".join(x.strip() for x in q.inner_text("body").splitlines() if x.strip())[:900])
        q.click("text=Choose my name"); time.sleep(.5); shot("names"); q.click("dialog >> text=Emeka"); until("the admin sees Emeka", lambda: said()["me"] == "Emeka"); time.sleep(1); shot("emeka")
        lay(payments={"2": {"Chidi": True, "Funmi": True}}); until("a tick is on the page", lambda: "2 of 5" in q.inner_text("body")); shot("tick")
        q.click("text=I have paid"); time.sleep(.7); shot("paid_window")
        with q.expect_file_chooser() as fc:
            q.click("text=Add the receipt")
        fc.value.set_files(os.path.join(os.path.dirname(os.path.abspath(__file__)), "live", "receipt.jpg")); time.sleep(2); shot("receipt"); q.click('dialog >> text="Send"')
        until("the admin hears it", lambda: said()["paid"].get("2")); got = until("the receipt is there", lambda: L.open_receipt(secret, post.receipt(key, next(iter(post.listen(key)))))); say("the admin can open it:", bool(got) and L.safe_picture(got)); time.sleep(1); shot("sent")
        lay(payments={"2": {"Chidi": True, "Funmi": True, "Emeka": True}}); until("confirmed on the page", lambda: "You have paid" in q.inner_text("body")); shot("confirmed")
        h = dict(g, order=[], history=[], payments={}, current_round=1, pending_due_date=day(5)); [h.pop(x, None) for x in ("round_dates", "round_months", "due_day")]
        given = [3, 0, 5, 1, 4, 2]; members = sorted(names); key2, pen2 = L.new_key(), L.new_key()
        post.lay_down(key2, pen2, 5, L.state(h, 5, "NGN", L.planned_draw(members, post.now() + 25000), door, False, "\u20a6", "Ajo"))
        q.goto("about:blank"); q.goto(f"https://ovielinton-cpu.github.io/ajo/#{key2}"); time.sleep(6); shot("countdown"); say(" | ".join(x.strip() for x in q.inner_text("body").splitlines() if x.strip())[:500])
        draw = L.held_draw({"id": "drawdraw"}, names, given, post.now() + 7000, ["January 2027", "February 2027", "March 2027", "April 2027", "May 2027", "June 2027"], ["Jan 2027", "Feb 2027", "Mar 2027", "Apr 2027", "May 2027", "Jun 2027"], [0, 1, 2, 3, 4, 5], "\u20a6120,000", "30 Dec 2026, 1:00 PM", [(4.4 + 7 * k, 7.7 + 7 * k) for k in range(6)])
        post.lay_down(key2, pen2, 6, L.state(h, 6, "NGN", draw, door, False, "\u20a6", "Ajo")); began = draw["at"] / 1000; q.wait_for_selector("text=Get ready!", timeout=20000); say(f"the page knows about the draw {began - post.now() / 1000:.1f} s before it begins")
        for i in range(5):
            time.sleep(6.5); shot(f"draw_{i}"); say(f"picture {i}: {post.now() / 1000 - began:.1f} s after the beginning")
        time.sleep(20); shot("draw_result"); post.take_away(key2, pen2, 50)
    finally:
        post.take_away(key, pen, L.next_number(n[0], post.now()) + 1)
        try:
            until("the page says that it is over", lambda: "does not work" in q.inner_text("body") or "not live" in q.inner_text("body") or "over" in q.inner_text("body"), 10)
        except Exception:
            pass
        shot("end"); b.close()
print("done")
