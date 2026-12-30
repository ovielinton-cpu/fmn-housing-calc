"""The app online inside Safari, for somebody who doesn't put it on the Home Screen: does Safari's own bar cover anything?
python iphone_look.py OUT [iOS version]. The site lies in ./site."""
import os, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
from iphone_tools import *
server = subprocess.Popen([sys.executable, os.path.join(HERE, "hub_serve.py"), "8600", "site"])
try:
    sh("xcrun", "simctl", "openurl", udid, "http://localhost:8600/hub/"); until("the page is there", lambda: find("Put it on your Home Screen") or find("Close", True), 90); no_tip(); shot("door")
    tap("Just look around", False, 2) or (pull(200, 600, 200, 300), tap("Just look around", False, 2)); shot("loading"); until("the app is open", lambda: find("I agree", True), 200); time.sleep(2); shot("terms")
    tap("I agree", True, 3); shot("country"); tap("Continue with", False, 3, 10); shot("tour"); tap("Skip", True, 3, 10); shot("name"); write("Ada"); tap("Save", True, 4, 5); shot("home"); texts("home")
    tap("Add income or expense", False, 3, 10); shot("sheet"); [tap(c, True, .3, 4) for c in "2500"]; tap("What for", False, 2, 5); shot("note"); write("Market"); shot("note_typed"); tap("Save expense", False, 4, 6); shot("saved"); tap("Go on", True, 3, 12); shot("home_2")
    pull(200, 640, 200, 200); shot("scrolled"); tap("Ajo", True, 3, 8); shot("ajo"); tap("Tools", True, 3, 8); shot("tools"); texts("tools")
except Exception:
    import traceback; traceback.print_exc(); shot("trouble"); texts("trouble")
finally:
    server.kill(); ask("end", most=5); finger.terminate()
print("done")
