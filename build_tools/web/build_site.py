"""The app online: puts together the website that runs the whole app inside the browser. Nothing of it runs on a server.
    python build_site.py OUTFOLDER [--base hub] [--place http://127.0.0.1:8790/]
Needs flet-web and flet-cli in the version named below (pip install flet-web==... ), and pip for the few pure Python parts."""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

import flet_web
from flet.controls.types import RouteUrlStrategy, WebRenderer
from flet_web.patch_index import patch_font_manifest_json, patch_index_html, patch_manifest_json

HERE = Path(__file__).resolve().parent
APP = HERE.parent.parent
FLET = flet_web.version.version if hasattr(flet_web, "version") else "1.1.4"
NAME, SHORT = "Linton Finance Hub", "Linton Hub"
ABOUT = "Money, budget, to-dos and live Ajo groups. Everything stays on your own phone."
NIGHT = "#0a0616"

a = argparse.ArgumentParser()
a.add_argument("out")
a.add_argument("--base", default="hub")
a.add_argument("--place", default="")
a = a.parse_args()
site = Path(a.out).resolve()
shutil.rmtree(site, ignore_errors=True)
shutil.copytree(Path(flet_web.__file__).parent / "web", site)
shutil.copytree(APP / "assets", site, dirs_exist_ok=True)

# ---- the app itself, with the parts of Flet that it needs, so that nothing is fetched from somewhere else
with tempfile.TemporaryDirectory() as t:
    t = Path(t)
    for f in APP.glob("*.py"):
        shutil.copy(f, t / f.name)
    if a.place:  # (only for tests on one computer)
        p = t / "live_ajo.py"
        p.write_text(re.sub(r'(?m)^PLACE = .*$', f'PLACE = "{a.place}"', p.read_text(encoding="utf-8"), count=1), encoding="utf-8")
    parts = t / "__pypackages__"
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--no-deps", "--no-compile", "--target", str(parts), f"flet=={FLET}", f"flet-ads=={FLET}", f"flet-audio=={FLET}", "oauthlib", "repath", "six"], check=True)
    subprocess.run([sys.executable, "-m", "pip", "download", "-q", "--no-deps", "--no-binary", "msgpack", "msgpack", "-d", str(t / "m")], check=True)
    with tarfile.open(next((t / "m").glob("msgpack-*.tar.gz"))) as tar:
        tar.extractall(t / "m", filter="data")
    shutil.copytree(next((t / "m").glob("msgpack-*/msgpack")), parts / "msgpack", ignore=shutil.ignore_patterns("*.pyx", "*.c", "*.h", "*.cpp"))
    shutil.rmtree(t / "m")
    for x in ("bin", "flutter"):  # the phone parts of the add-ons
        shutil.rmtree(parts / x, ignore_errors=True)
    with tarfile.open(site / "app.tar.gz", "w:gz", format=tarfile.GNU_FORMAT) as tar:
        tar.add(t, arcname="/", filter=lambda i: None if "__pycache__" in i.name else i)

base = f"/{a.base.strip('/')}/"
patch_index_html(index_path=str(site / "index.html"), base_href=a.base, app_name=NAME, app_description=ABOUT, pyodide=True, pyodide_script_path="main.py", pyodide_version="own",
                 app_package_url="app.tar.gz", web_renderer=WebRenderer.CANVAS_KIT, route_url_strategy=RouteUrlStrategy.HASH, no_cdn=True)
patch_manifest_json(manifest_path=str(site / "manifest.json"), app_name=NAME, app_short_name=SHORT, app_description=ABOUT, background_color=NIGHT, theme_color=NIGHT)
patch_font_manifest_json(manifest_path=str(site / "assets" / "FontManifest.json"))
page = (site / "index.html").read_text(encoding="utf-8")
page = page.replace('flet.pyodideUrl="pyodide/pyodide.mjs"', f'flet.pyodideUrl="{base}pyodide/pyodide.mjs"')
(site / "index.html").write_text(page, encoding="utf-8")
print("Python", json.loads((site / "pyodide" / "pyodide-lock.json").read_text())["info"]["python"], "| the app", os.path.getsize(site / "app.tar.gz") // 1000, "kB | all", sum(f.stat().st_size for f in site.rglob("*") if f.is_file()) // 1_000_000, "MB")
