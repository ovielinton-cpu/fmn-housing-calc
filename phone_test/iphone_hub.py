"""The app online on a simulated iPhone, like a person: Safari, the Home Screen, typing, closing, opening again without a server.
python iphone_hub.py OUT [iOS version, like 26 or 18]. The site (made with --read) lies in ./site and is served on this computer."""
import os, signal, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
from iphone_tools import *
URL = "http://localhost:8600/hub/"
server = subprocess.Popen([sys.executable, os.path.join(HERE, "hub_serve.py"), "8600", "site"])


def running(): return " ".join(x.split("UIKitApplication:")[-1].split("[")[0] for x in sh("xcrun", "simctl", "spawn", udid, "launchctl", "list").splitlines() if "UIKitApplication" in x)


def icon():
    """The app's own sign on the Home Screen, wherever it landed."""
    front[0] = BOARD
    for _ in range(4):
        n = find("Linton Hub")
        if n:
            return n
        pull(340, 450, 60, 450)
    return None


def in_the_app():
    front[0] = WEBAPP
    for _ in range(20):
        r = [x for x in running().split() if "webapp" in x.lower()]
        if r:
            front[0] = r[0]; return r[0]
        time.sleep(1)
    say("no web app among", running()); return None


try:
    say("--- Safari"); open_page(URL, "Put it on your Home Screen"); shot("door"); texts("the door")
    say("--- to the Home Screen"); tap("More", True, 2.5, 4) if find("More", True) else None; shot("menu"); texts("the menu"); tap("Share", True, 3, 8); shot("share"); texts("the share list")
    if not find("Add to Home Screen", True) and find("View More", True):
        tap("View More", True, 2, 4)
    for _ in range(5):
        n = rest("Add to Home Screen", True)
        if n and n[2] < 800:
            break
        pull(200, 700, 200, 330)
    shot("share_2"); press("Add to Home Screen"); shot("add"); texts("the question")
    asked = lambda: find("Add", True) or find("Open as Web App")
    for down in (62, 62, 40, 0):  # (the list can stand lower than the phone tells)
        if until("the question is there", asked, 20):
            break
        say("not yet, once more"); open_page(URL, "Put it on your Home Screen"); tap("More", True, 2.5, 4) if find("More", True) else None; tap("Share", True, 3, 8); press("View More", 2) if find("View More", True) else None
        n = rest("Add to Home Screen", True); say("it says", n); touch(n[1], n[2] + down, 6) if n else None; shot(f"add_{down}")
    for _ in range(6):  # (the button is grey until the phone has fetched the picture)
        n = find("Add", True)
        touch(*((n[1], n[2]) if n else (354, 110)), 5)
        if not asked():
            break
    shot("added"); ask("home"); time.sleep(3); shot("home_screen"); at = icon(); shot("icon"); say("the icon:", at)
    if not at:
        raise RuntimeError("no icon on the Home Screen")
    began = time.time()
    if at:
        touch(at[1], at[2], 1); say("running:", in_the_app())
        for s in range(4):
            shot(f"opening_{s}"); time.sleep(2)
    until("the app is open", lambda: find("I agree", True), 150); say(f"from the tap on the icon until the first page: {time.time() - began:.1f} s"); shot("terms"); texts("the first page")
    tap("I agree", True, 3); shot("country"); texts("the country"); wide = find("Where are you?", True); say("the title:", wide)
    tap("Search a country", False, 2.5, 6); shot("keyboard"); say("the title now (as wide as before? else Safari has zoomed in):", find("Where are you?", True)); write("Nigeria"); shot("typed"); texts("found")
    tap("Nigerian naira", False, 2, 8); shot("chosen"); texts("chosen"); tap("Continue with", False, 3, 10); shot("tour"); tap("Skip", True, 3, 10)
    texts("the name"); shot("name"); tap("Your name", False, 2, 4) if not find("space", True) else None; write("Ada"); shot("name_typed"); (tap("Save", True, 3, 4) or tap("Done", True, 3, 4)); shot("home"); texts("home")
    say("--- an expense"); tap("Add income or expense", False, 3, 10); shot("sheet")
    for c in "2500":
        tap(c, True, .3, 4)
    tap("Food", False, 1, 5); shot("sheet_filled"); tap("Save expense", False, 3, 5); shot("saved"); time.sleep(3); shot("world"); tap("Go on", True, 3, 15); shot("home_2"); texts("home, with the expense")
    say("--- the group"); tap("Ajo", True, 3, 10); shot("ajo"); tap("Create a group", False, 3, 8); tap("Group name", False, 1.5, 6); write("Office Ajo"); shot("group_name"); tap("Create", True, 3, 6); shot("group"); texts("the set-up")
    say("--- to WhatsApp and back: a link leaves the app"); tap("Tools", True, 2.5, 8); pull(200, 640, 200, 160); tap("Settings", False, 2.5, 8); pull(200, 640, 200, 160); tap("Share the app", False, 4, 8); shot("share_app"); texts("the phone's own list"); say("running:", running()); touch(200, 90, 2)
    home = os.path.expanduser(f"~/Library/Developer/CoreSimulator/Devices/{udid}/data")
    say("kept on the phone:", sh("bash", "-c", f"find {home} -type d \\( -name CacheStorage -o -name ServiceWorkers -o -name IndexedDB -o -name LocalStorage \\) -exec du -sh {{}} + 2>/dev/null | sed 's#{home}##' | tail -12"))
    ajo = find("Ajo", True) or ("Ajo", 268, 790); say("--- closed, and open again without a server"); server.send_signal(signal.SIGKILL); ask("home"); time.sleep(2); ask("close", most=60); time.sleep(2); shot("closed"); say("running:", running())
    at = icon(); began = time.time()
    if at:
        touch(at[1], at[2], .5); in_the_app()
    until("open again, without a server", lambda: find("Add income or expense"), 45); say(f"after {time.time() - began:.1f} s"); time.sleep(8); shot("again"); texts("the expense is still there")
    touch(ajo[1], ajo[2], 5); shot("again_ajo"); texts("and the group")
except Exception:
    import traceback; traceback.print_exc(); shot("trouble"); texts("trouble")
finally:
    server.kill(); ask("end", most=5); finger.terminate()
print("done")
