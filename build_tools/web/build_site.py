"""The app online, for iPhones: puts together the website that runs the whole app inside the browser. Nothing of it runs on
a server; GitHub Pages only hands out the files.
    python build_site.py OUTFOLDER [--place http://127.0.0.1:8790/]
Needs Python 3.12 or newer, `pip install flet-web==FLET` (see below), and the wheels of msgpack and Pillow for the browser:
msgpack comes from PyPI, Pillow from Pyodide's own collection (--wheels FOLDER, or it is fetched)."""
import argparse
import ast
import gzip
import hashlib
import io
import json
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path

import flet_web
from PIL import Image

HERE = Path(__file__).resolve().parent
APP = HERE.parent.parent
FLET = "1.1.4"
BASE = "/hub/"
NIGHT = (10, 6, 22)
# The browser's Python brings everything along; these parts of it are never asked for here.
NOT_NEEDED = ("_pyrepl", "cProfile", "curses", "dbm", "doctest", "ensurepip", "ftplib", "idlelib", "imaplib", "lib2to3", "mailbox", "multiprocessing", "pdb", "poplib", "profile", "pstats", "pty", "pyclbr", "pydoc", "pydoc_data",
              "smtplib", "sqlite3", "test", "tkinter", "turtle", "turtledemo", "venv", "wsgiref", "xmlrpc", "zipapp")
FINE_WITHOUT = ("doctest", "ImageTk.py", "_tkinter_finder.py", "xmlrpc.py", "cli.py", "interpolatable.py")  # these ask for them only in corners that the app never enters
LATER = ("places.py",)  # the towns of the world: large, and asked for only when somebody chooses a town
# What only the Android app, the stores or the makers need.
NOT_ONLINE = {"icon.png", "icon_android.png", "splash_android.png", "background.png", "logo.png", "notify_icon.png", "draw_music_credits.txt"}

a = argparse.ArgumentParser()
a.add_argument("out")
a.add_argument("--place", default="")
a.add_argument("--wheels", default="")
a.add_argument("--read", action="store_true", help="only for tests: the words on the screen can be read by a program from the beginning")
a = a.parse_args()
site, web = Path(a.out).resolve(), Path(flet_web.__file__).parent / "web"
shutil.rmtree(site, ignore_errors=True)
site.mkdir(parents=True)


def pip(*words):
    subprocess.run([sys.executable, "-m", "pip", *words, "-q", "--disable-pip-version-check"], check=True)


def wheel(name, folder, *words):
    """One wheel, unpacked into folder."""
    with tempfile.TemporaryDirectory() as t:
        have = sorted(Path(a.wheels).glob(f"{name}-*.whl")) if a.wheels else []
        if not have:
            pip("download", "--no-deps", "--only-binary=:all:", "--python-version", "3.14", *words, "-d", t)
            have = sorted(Path(t).glob("*.whl"))
        with zipfile.ZipFile(have[-1]) as z:
            z.extractall(folder)


def nothing_missing(folder):
    """Stops when something in there asks for a part of Python that is left out (NOT_NEEDED)."""
    gaps = set()
    for f in Path(folder).rglob("*.py"):
        for node in ast.walk(ast.parse(f.read_bytes())):
            names = [x.name for x in node.names] if isinstance(node, ast.Import) else [node.module or ""] if isinstance(node, ast.ImportFrom) and not node.level else []
            for n in names:
                if n.split(".")[0] in NOT_NEEDED and n not in FINE_WITHOUT and f.name not in FINE_WITHOUT:
                    gaps.add(f"{f.relative_to(folder)} needs {n}")
    if gaps:
        raise SystemExit("take these out of NOT_NEEDED (or into FINE_WITHOUT): " + "; ".join(sorted(gaps)))


def archive(folder, to):
    """The same content gives the same file, so that an update brings only what is new."""
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.GNU_FORMAT) as tar:
        for f in sorted(p for p in Path(folder).rglob("*") if p.is_file() and "__pycache__" not in p.parts):
            i = tar.gettarinfo(f, arcname=str(f.relative_to(folder)))
            i.mtime, i.uid, i.gid, i.uname, i.gname, i.mode = 0, 0, 0, "", "", 0o644
            with open(f, "rb") as data:
                tar.addfile(i, data)
    to.write_bytes(gzip.compress(raw.getvalue(), 9, mtime=0))


# ---- Flutter: the drawing, without the ways to draw that this site doesn't use
for f in ("main.dart.js", "python.js", "python-worker.js", "version.json", "canvaskit/canvaskit.js", "canvaskit/canvaskit.wasm", "canvaskit/chromium/canvaskit.js", "canvaskit/chromium/canvaskit.wasm"):
    (site / f).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(web / f, site / f)
shutil.copytree(web / "assets", site / "assets")
fonts = [x for x in json.loads((web / "assets" / "FontManifest.json").read_text()) if x["family"] == "MaterialIcons"]
fonts.append({"family": "Roboto", "fonts": [{"asset": "fonts/roboto.woff2"}]})
(site / "assets" / "FontManifest.json").write_text(json.dumps(fonts))
start = (web / "flutter_bootstrap.js").read_text(encoding="utf-8")
start, n = re.subn(r"serviceWorkerSettings:\s*\{.*?\},", "", start, count=1, flags=re.S)  # this site has its own keeper, sw.js
assert n == 1, "flutter_bootstrap.js looks different now"
(site / "flutter_bootstrap.js").write_text(start, encoding="utf-8")

# ---- Python
(site / "pyodide").mkdir()
for f in ("pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm"):
    shutil.copy(web / "pyodide" / f, site / "pyodide" / f)
lock = json.loads((web / "pyodide" / "pyodide-lock.json").read_text())
(site / "pyodide" / "pyodide-lock.json").write_text(json.dumps({**lock, "packages": {}}))
with zipfile.ZipFile(web / "pyodide" / "python_stdlib.zip") as old, zipfile.ZipFile(site / "pyodide" / "python_stdlib.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=9) as new:
    for i in old.infolist():
        if i.filename.split("/")[0].removesuffix(".pyc").removesuffix(".py") not in NOT_NEEDED:
            new.writestr(zipfile.ZipInfo(i.filename, (2026, 1, 1, 0, 0, 0)), old.read(i), zipfile.ZIP_DEFLATED, 9)

# ---- the app
with tempfile.TemporaryDirectory() as t:
    app, parts = Path(t) / "app", Path(t) / "app" / "__pypackages__"
    app.mkdir()
    for f in APP.glob("*.py"):
        if not f.name.startswith(("office_", "papers", "pdf_", "phone_photos", "receipts_", "phone_test")) and f.name not in LATER:  # (the first: not offered online)
            shutil.copy(f, app / f.name)
    if a.place:  # (only for tests on one computer)
        p = app / "live_ajo.py"
        p.write_text(re.sub(r"(?m)^PLACE = .*$", f'PLACE = "{a.place}"', p.read_text(encoding="utf-8"), count=1), encoding="utf-8")
    pip("install", "--no-deps", "--no-compile", "--target", str(parts), f"flet=={FLET}", f"flet-ads=={FLET}", f"flet-audio=={FLET}", "oauthlib", "repath", "six")
    wheel("msgpack", parts, "--platform", f"pyemscripten_{lock['info']['abi_version']}_wasm32", "--implementation", "cp", "--abi", "cp314", "msgpack")
    for x in ("bin", "flutter"):  # the phone parts of the add-ons
        shutil.rmtree(parts / x, ignore_errors=True)
    (app / "assets").mkdir()
    shutil.copy(APP / "assets" / "backup_card.png", app / "assets")
    nothing_missing(app)
    archive(app, site / "app.tar.gz")
    # Later, beside the running app: what a receipt and a PDF need, and the list of towns (in_browser.py)
    more = Path(t) / "more"
    (more / "assets").mkdir(parents=True)
    for name in LATER:
        shutil.copy(APP / name, more / name)
    if not (a.wheels and list(Path(a.wheels).glob("pillow-*.whl"))):
        name = lock["packages"]["pillow"]["file_name"]
        a.wheels = t
        version = json.loads((web / "pyodide" / "package.json").read_text())["version"]
        urllib.request.urlretrieve(f"https://cdn.jsdelivr.net/pyodide/v{version}/full/{name}", Path(t) / name)
    wheel("pillow", more / "__pypackages__")
    a.wheels = ""
    for name in ("fpdf2", "fonttools", "defusedxml"):
        wheel(name, more / "__pypackages__", "--platform", "any", name)
    for x in ("PIL/_avif*", "PIL/_imagingtk*", "PIL/_imagingcms*", "fontTools/ufoLib", "fontTools/voltLib", "fontTools/mtiLib", "fontTools/diff", "*.data"):  # (a PDF needs nearly everything else)
        for f in (more / "__pypackages__").glob(x):
            shutil.rmtree(f) if f.is_dir() else f.unlink()
    for f in ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf"):
        shutil.copy(APP / "assets" / f, more / "assets")
    nothing_missing(more)
    archive(more, site / "more.tar.gz")

# ---- pictures and sounds
for f in sorted((APP / "assets").iterdir()):
    if f.is_file() and f.name not in NOT_ONLINE and f.suffix not in (".ogg", ".ttf") and f.name != "backup_card.png":
        shutil.copy(f, site / f.name)
for f in (HERE / "sounds").glob("*.m4a"):  # an iPhone doesn't know .ogg
    shutil.copy(f, site / f.name)
logo = Image.open(APP / "assets" / "icon_android.png").convert("RGB")
(site / "icons").mkdir()
for name, size in (("touch", 180), ("icon-192", 192), ("icon-512", 512)):
    logo.resize((size, size), Image.LANCZOS).save(site / "icons" / f"{name}.png", optimize=True)
json.dump({"id": BASE, "name": "Linton Finance Hub", "short_name": "Linton Hub", "description": "Money, budget, to-dos and live Ajo groups. Your figures stay on your own phone.", "start_url": BASE, "scope": BASE, "display": "standalone",
           "background_color": "#0a0616", "theme_color": "#0a0616", "orientation": "portrait", "prefer_related_applications": False,
           "icons": [{"src": f"icons/icon-{n}.png", "sizes": f"{n}x{n}", "type": "image/png", "purpose": p} for n in (192, 512) for p in ("any", "maskable")]}, open(site / "manifest.json", "w"))
for f in ("index.html", "hub.js", "sw.js"):
    shutil.copy(HERE / f, site / f)
if a.read:
    (site / "hub.js").write_text((HERE / "hub.js").read_text(encoding="utf-8").replace("/*READ*/", 'setTimeout(() => { const b = document.querySelector("flt-semantics-placeholder"); if (b) { const r = b.getBoundingClientRect(); for (const t of ["touchstart", "pointerdown", "click"]) b.dispatchEvent(new MouseEvent(t, { bubbles: true, clientX: r.x + r.width / 2, clientY: r.y + r.height / 2 })); } }, 900);'), encoding="utf-8")
(site / "version.json").write_text('{"app": "Linton Finance Hub"}')

# ---- the list for hub.js: every file with its fingerprint; and small copies of what can be made smaller
FIRST = ["index.html", "hub.js", "python.js", "python-worker.js", "flutter_bootstrap.js", "main.dart.js", "manifest.json", "app.tar.gz", "canvaskit/canvaskit.js", "canvaskit/canvaskit.wasm", "canvaskit/chromium/canvaskit.js", "canvaskit/chromium/canvaskit.wasm",
         "pyodide/pyodide.mjs", "pyodide/pyodide.asm.mjs", "pyodide/pyodide.asm.wasm", "pyodide/pyodide-lock.json", "pyodide/python_stdlib.zip", "assets/AssetManifest.bin", "assets/AssetManifest.bin.json", "assets/FontManifest.json",
         "assets/fonts/MaterialIcons-Regular.otf", "assets/fonts/roboto.woff2", "assets/shaders/ink_sparkle.frag", "assets/shaders/stretch_effect.frag", "icons/touch.png", "icons/icon-192.png",
         "night_sky.jpg", "background.jpg", "logo_small.jpg", "nova.png"] + sorted(f.name for f in site.glob("s*.png"))
later = sorted(f.name for f in site.iterdir() if f.suffix in (".webp", ".jpg", ".m4a") and f.name not in FIRST) + ["more.tar.gz"]
files = []
for path in FIRST + later:
    data = (site / path).read_bytes()
    one = {"path": path, "id": hashlib.sha256(data).hexdigest()[:16], "size": len(data)}
    small = gzip.compress(data, 9, mtime=0)
    if len(small) < len(data) * .92 and len(data) > 3000:
        (site / (path + ".gz")).write_bytes(small)
        one["gz"] = len(small)
    if path.startswith("canvaskit/"):
        one["for"] = "chromium" if "chromium" in path else "others"
    if path in later:
        one["later"] = True
    files.append(one)
version = hashlib.sha256("".join(f["path"] + f["id"] for f in files).encode()).hexdigest()[:12]
(site / "files.json").write_text(json.dumps({"version": version, "files": files}, separators=(",", ":")))
mb = lambda pick: round(sum(f.get("gz", f["size"]) for f in files if pick(f)) / 1e6, 1)
print("version", version, "| Python", lock["info"]["python"], "| to load at first on an iPhone:", mb(lambda f: not f.get("later") and f.get("for") != "chromium"), "MB, later", mb(lambda f: f.get("later")), "MB | the site:", round(sum(f.stat().st_size for f in site.rglob("*") if f.is_file()) / 1e6), "MB")
