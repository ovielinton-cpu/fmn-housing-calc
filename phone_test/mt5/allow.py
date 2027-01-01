"""Does by hand what a person does once: Tools, Options, Expert Advisors, allow the address."""
import sys, time
from pywinauto import Application, Desktop, keyboard
URL = sys.argv[1]
app = None
for _ in range(30):
    try:
        app = Application(backend="win32").connect(path="terminal64.exe"); break
    except Exception:
        time.sleep(2)
time.sleep(6)


def windows():
    return [(w.class_name(), w.window_text()[:60], w.is_visible()) for w in app.windows()]


print("WINDOWS", [w for w in windows() if w[2]])
for _ in range(4):  # what greets you at the first start
    for w in app.windows():
        if w.class_name() == "#32770" and w.is_visible():
            print("CLOSE", w.window_text()); w.close(); time.sleep(1)
main = next(w for w in app.windows() if w.class_name().startswith("MetaQuotes::MetaTrader"))
main.set_focus(); time.sleep(1)
keyboard.send_keys("^o"); time.sleep(3)
print("WINDOWS", [w for w in windows() if w[2]])
dlg = app.window(title_re="Options.*")
dlg.wait("visible", timeout=15)
for c in dlg.descendants():
    if c.class_name() == "SysTabControl32":
        names = [c.get_tab_text(i) for i in range(c.tab_count())]; print("TABS", names)
        c.select(next(i for i, n in enumerate(names) if n.startswith("Expert"))); break
time.sleep(1.5)
for c in dlg.descendants():
    if c.is_visible(): print("  ", c.class_name(), "|", c.window_text()[:70])
box = next(c for c in dlg.descendants() if c.class_name() == "Button" and "WebRequest" in c.window_text())
box.click(); time.sleep(.7); print("TICKED", box.get_check_state())
views = [c for c in dlg.descendants() if c.class_name() == "SysListView32" and c.is_visible()]
v = views[-1]; print("LIST", v.item_count(), [v.item(i).text() for i in range(v.item_count())])
r = v.item(0).rectangle(); v.double_click_input(coords=(r.left + 40, (r.top + r.bottom) // 2)); time.sleep(1)
print("BOXES", [(c.class_name(), c.window_text()[:50]) for c in dlg.descendants() if c.class_name() == "Edit" and c.is_visible()])
keyboard.send_keys("^a" + URL.replace("(", "{(}") + "{ENTER}", with_spaces=True, pause=.02); time.sleep(1)
from PIL import ImageGrab
ImageGrab.grab().save("out/options.png")
print("LIST", [v.item(i).text() for i in range(v.item_count())])
next(c for c in dlg.descendants() if c.class_name() == "Button" and c.window_text() == "OK").click(); time.sleep(2)
print("ALLOWED")
