"""The app online on a simulated iPhone, like a person: Safari, the Home Screen, typing, closing, opening again without a server.
python iphone_hub.py OUT [iOS version, like 26 or 18]. The site (made with --read) lies in ./site and is served on this computer."""
import os, signal, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
from iphone_tools import *
URL = "http://localhost:8600/hub/"
server = subprocess.Popen([sys.executable, os.path.join(HERE, "hub_serve.py"), "8600", "site"])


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
