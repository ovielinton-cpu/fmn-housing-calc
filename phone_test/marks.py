"""Test builds only: writes down when each step of opening the app is reached."""
import sys
p = sys.argv[1]
s = open(p, encoding="utf-8").read()
M = 'print("NFH-MARK {0}", __import__("time").time(), flush=True)'
s = M.format("python-reads-main") + "\n" + s


def after(anchor, name, indent):
    global s
    if s.count(anchor) == 1:
        s = s.replace(anchor, anchor + " " * indent + M.format(name) + "\n")
    else:
        print("no single place for", name, s.count(anchor))


after("async def main(page: ft.Page):\n", "main-starts", 4)
after("    await prefs.preload()\n", "saved-data-read", 4)
after("        page.add(view_container)\n", "home-sent", 8)
s = s.replace("NOTIF_PACKAGE_NAME = ", M.format("packages-loaded") + "\nNOTIF_PACKAGE_NAME = ", 1)
open(p, "w", encoding="utf-8").write(s)
