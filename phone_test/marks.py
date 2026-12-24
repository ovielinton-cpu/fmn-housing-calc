"""Test builds only: writes down when each step of opening the app is reached."""
import re, sys
p = sys.argv[1]
s = open(p, encoding="utf-8").read()
M = 'print("NFH-MARK {0}", __import__("time").time(), flush=True)'
WATCH = '''
def _nfh_watch():
    """Writes down when the app's own Python was busy for longer than 0.2 s, and with what."""
    import asyncio, collections, sys, threading, time, traceback
    if globals().get("_nfh_heart"):
        return
    me, beat = threading.get_ident(), [time.monotonic()]
    async def heart():
        while True:
            beat[0] = time.monotonic()
            await asyncio.sleep(0.05)
    globals()["_nfh_heart"] = asyncio.get_running_loop().create_task(heart())
    def look():
        import ctypes, os
        hold = os.path.join(os.path.dirname(os.environ.get("FLET_APP_CONSOLE") or "/tmp/x"), "nfh_hold")
        seen, began, turn = None, 0, 0
        while True:
            time.sleep(0.04)
            turn += 1
            if turn % 12 == 0 and os.path.exists(hold):  # the test asks: keep Python to yourself for 9 seconds
                os.remove(hold)
                print("NFH-HOLD starts", time.time(), flush=True)
                ctypes.PyDLL("libc.so").sleep(9)
                print("NFH-HOLD ends", time.time(), flush=True)
            if time.monotonic() - beat[0] > 0.2:
                if seen is None:
                    seen, began = collections.Counter(), beat[0]
                f = sys._current_frames().get(me)
                if f is not None:
                    seen[" < ".join(f"{x.name}:{x.lineno}" for x in reversed(traceback.extract_stack(f)[-6:]))] += 1
            elif seen is not None:
                print("NFH-BUSY", time.time(), round((beat[0] - began) * 1000), "ms", seen.most_common(2), flush=True)
                seen = None
    threading.Thread(target=look, daemon=True).start()
'''
s = M.format("python-reads-main") + "\n" + WATCH + s


def after(anchor, name, indent):
    global s
    if s.count(anchor) == 1:
        s = s.replace(anchor, anchor + " " * indent + M.format(name) + "\n")
    else:
        print("no single place for", name, s.count(anchor))


after("async def main(page: ft.Page):\n", "main-starts", 4)
s = s.replace("async def main(page: ft.Page):\n", "async def main(page: ft.Page):\n    _nfh_watch()\n", 1)
s = re.sub(r"^( *)del problem_log\[5:\]\n", r"\1print('NFH-PROBLEM', problem_log[0], flush=True)\n\1del problem_log[5:]\n", s, flags=re.M)  # what went wrong, in full
after("    await prefs.preload()\n", "saved-data-read", 4)
after("        page.add(view_container)\n", "home-sent", 8)
after("            def on_ad_load(e):\n" if s.count("            def on_ad_load(e):\n") == 1 else "                def on_ad_load(e):\n", "advert-loaded", 16 if s.count("                def on_ad_load(e):\n") == 0 else 20)
after("            def on_ad_error(e):\n" if s.count("                def on_ad_error(e):\n") == 0 else "                def on_ad_error(e):\n", "advert-error", 16 if s.count("                def on_ad_error(e):\n") == 0 else 20)
s = s.replace("banner_ad_slot.content = fta.BannerAd(", M.format("advert-wanted") + "; banner_ad_slot.content = fta.BannerAd(", 1)
s = s.replace("NOTIF_PACKAGE_NAME = ", M.format("packages-loaded") + "\nNOTIF_PACKAGE_NAME = ", 1)
open(p, "w", encoding="utf-8").write(s)

import os
q = os.path.join(os.path.dirname(os.path.abspath(p)), "pdf_page.py")
if os.path.exists(q):  # how long the phone needs for PDF files
    with open(q, "a", encoding="utf-8") as f:
        f.write('''

def _nfh_timed(cls, name):
    import time
    old = getattr(cls, name)

    def new(self, *a, **k):
        t0 = time.time()
        try:
            return old(self, *a, **k)
        finally:
            print("NFH-PDF", name, a[1:] if name == "draw" else "", round((time.time() - t0) * 1000), "ms", flush=True)
    setattr(cls, name, new)


for _c, _n in ((Drawer, "draw"), (Drawer, "sizes"), (PdfFile, "load"), (PdfFile, "save")):
    _nfh_timed(_c, _n)
''')
