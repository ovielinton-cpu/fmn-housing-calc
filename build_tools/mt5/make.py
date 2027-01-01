"""Puts the helper for MT5 (Linton_Link.mq5) into the app, as mt5_helper.py: so every version of the app has it, online too."""
import pathlib
here = pathlib.Path(__file__).resolve().parent
text = (here / "Linton_Link.mq5").read_text(encoding="utf-8")
assert "'''" not in text and not text.endswith("'")
(here.parent.parent / "mt5_helper.py").write_text('"""The helper that runs in MT5 and sends closed trades to the app. Made by build_tools/mt5/make.py from Linton_Link.mq5: change it there."""\n' + "SOURCE = r'''" + text + "'''\n", encoding="utf-8")
