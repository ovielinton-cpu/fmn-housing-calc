"""A member with an iPhone: the group's page in Safari on a simulated iPhone, with the real place. python iphone_page.py OUT [iOS version]"""
import datetime, os, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, "live"))
import live_ajo as L
from iphone_tools import *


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
    page = lambda key: sh("xcrun", "simctl", "openurl", udid, f"https://ovielinton-cpu.github.io/ajo/#{key}")
    page(key); until("the group is on the page", lambda: find("Choose my name"), 90); shot("group"); texts("the group", 900)
    for w in ("Close", "Not Now", "Continue"):  # what a new iPhone says about itself
        if find(w, True):
            tap(w, True, most=2)
    tap("Choose my name"); shot("names"); texts("who are you", 500); tap("Emeka", True, 2); until("the admin sees Emeka", lambda: said()["me"] == "Emeka"); shot("emeka"); texts("my page", 700)
    lay(payments={"2": {"Chidi": True, "Funmi": True}}); until("a tick is on the page", lambda: find("2 of 5"))
    tap("I have paid", False, 2); shot("paid_window"); texts("the window", 500); tap("Without", False, 2, 5) or tap("Send", False, 2, 5); until("the admin hears it", lambda: said()["paid"].get("2")); shot("said")
    lay(payments={"2": {"Chidi": True, "Funmi": True, "Emeka": True}}); until("confirmed on the page", lambda: find("You have paid")); time.sleep(1); shot("confirmed"); pull(200, 640, 200, 160); pull(200, 640, 200, 160); shot("bottom")
    h = dict(g, order=[], history=[], payments={}, current_round=1, pending_due_date=day(5)); [h.pop(x, None) for x in ("round_dates", "round_months", "due_day")]
    given = [3, 0, 5, 1, 4, 2]; members = sorted(names); key2, pen2 = L.new_key(), L.new_key()
    post.lay_down(key2, pen2, 5, L.state(h, 5, "NGN", L.planned_draw(members, post.now() + 45000), door, False, "\u20a6", "Ajo")); page(key2); time.sleep(8); shot("countdown"); texts("the countdown", 500)
    draw = L.held_draw({"id": "drawdraw"}, names, given, post.now() + 9000, ["January 2027", "February 2027", "March 2027", "April 2027", "May 2027", "June 2027"], ["Jan 2027", "Feb 2027", "Mar 2027", "Apr 2027", "May 2027", "Jun 2027"], [0, 1, 2, 3, 4, 5], "\u20a6120,000", "30 Dec 2026, 1:00 PM", [(4.4 + 7 * j, 7.7 + 7 * j) for j in range(6)])
    post.lay_down(key2, pen2, 6, L.state(h, 6, "NGN", draw, door, False, "\u20a6", "Ajo")); began = draw["at"] / 1000
    for i in range(6):
        time.sleep(6); shot(f"draw_{i}"); say(f"picture {i}: {post.now() / 1000 - began:.1f} s after the beginning")
    post.take_away(key2, pen2, 50)
except Exception:
    import traceback; traceback.print_exc(); shot("trouble")
finally:
    post.take_away(key, pen, L.next_number(n[0], post.now()) + 1)
print("done")
