"""Photos of receipts. They stay in the app's own folder on this phone: an entry only knows the name of its photo.

A photo is made small (100 to 200 kB, the print on it can still be read), and a tiny one goes into the lists. What no entry
needs any more is thrown away after nine days: by then the daily copies, which could bring the entry back, are gone as well."""
import datetime
import importlib
import io
import json
import os
import re
import secrets
import time
import zipfile

MOST = 190_000          # bytes of one photo
SIDE = 200              # the tiny one is a square
KEEP_DAYS = 9
IN_BACKUP = 40_000_000  # so much fits into a backup file, the newest first
NAME = re.compile(r"\d{8}-[0-9a-f]{8}\.jpg")
NEW = "receipt.jpg"     # what the camera writes


def folder():
    base = os.getenv("FLET_APP_STORAGE_DATA")
    return os.path.join(base, "receipt_photos") if base else None


def sound(name):
    return name if isinstance(name, str) and NAME.fullmatch(name) else None


def _path(name, tiny=False):
    name, there = sound(name), folder()
    return os.path.join(there, ("s-" if tiny else "") + name) if name and there else None


def _write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".part", "wb") as f:
        f.write(data)
    os.replace(path + ".part", path)


def _tiny(data):
    from PIL import Image, ImageOps
    im = Image.open(io.BytesIO(data))
    im.draft("RGB", (SIDE * 2, SIDE * 2))
    out = io.BytesIO()
    ImageOps.fit(im.convert("RGB"), (SIDE, SIDE), centering=(0.5, 0.2)).save(out, "JPEG", quality=62)
    return out.getvalue()


def keep(data, today=None):
    """Keeps this small JPEG. Returns its name."""
    name = f"{today or datetime.date.today():%Y%m%d}-{secrets.token_hex(4)}.jpg"
    _write(_path(name), data)
    _write(_path(name, True), _tiny(data))
    return name


def read(name, tiny=False):
    """The photo, or the tiny one. None when it isn't on this phone."""
    path = _path(name, tiny)
    try:
        with open(path, "rb") as f:
            return f.read()
    except (OSError, TypeError):
        pass
    if tiny:
        whole = read(name)
        if whole:
            try:
                small = _tiny(whole)
                _write(path, small)
                return small
            except Exception:
                return whole
    return None


def names_of(entries):
    return [t["photo"] for t in entries or () if isinstance(t, dict) and sound(t.get("photo"))]


def tidy(needed, now=None):
    """Throws away what no entry has needed for nine days. Since when that is so is written down beside the photos. Returns how
    many went."""
    there, now, gone = folder(), now or time.time(), 0
    try:
        found = {n for n in os.listdir(there) if NAME.fullmatch(n)}
    except (OSError, TypeError):
        return 0
    notes = os.path.join(there, "not_needed.json")
    try:
        with open(notes, encoding="utf-8") as f:
            before = json.load(f)
        since = {n: float(before[n]) for n in found if n not in needed and isinstance(before.get(n), (int, float))}
    except (OSError, ValueError, AttributeError):
        before, since = {}, {}
    for n in found - set(needed):
        if now - since.setdefault(n, now) > KEEP_DAYS * 86400:
            for path in (_path(n), _path(n, True)):
                try:
                    os.remove(path)
                except OSError:
                    pass
            del since[n]
            gone += 1
    if since != before:
        _write(notes, json.dumps(since).encode())
    return gone


# ---------------------------------------------------------------------------
# IN THE BACKUP FILE
# ---------------------------------------------------------------------------
def pack(needed, most=IN_BACKUP):
    """(the photos as one zip, how many are in it, how many were too much). The newest ones go first."""
    out, room, n, left = io.BytesIO(), most, 0, 0
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:
        for name in sorted(set(filter(sound, needed)), reverse=True):
            data = read(name)
            if data is None:
                continue
            if len(data) > room:
                left += 1
                continue
            z.writestr(name, data)
            room -= len(data)
            n += 1
    return (out.getvalue() if n else b""), n, left


def unpack(data):
    """Puts the photos of a backup back, those that are not here. Returns how many. What isn't a photo is left out."""
    n = 0
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for one in z.infolist():
            if sound(one.filename) and one.file_size <= 4 * MOST and not os.path.exists(_path(one.filename)):
                photo = z.read(one)
                if photo[:3] == b"\xff\xd8\xff":
                    _write(_path(one.filename), photo)
                    n += 1
    return n


# ---------------------------------------------------------------------------
# THE PHONE'S CAMERA
# ---------------------------------------------------------------------------
def _new_one(phone):
    return os.path.join(str(phone.getCacheDir().getAbsolutePath()), "nfh_photos", NEW)


def has_camera(activity):
    """Is there a camera app, and can it hand its picture over? (Builds before 82 can't take one.)"""
    try:
        phone = activity()
        if phone is None or phone.getPackageManager().resolveContentProvider(phone.getPackageName() + ".photos", 0) is None:
            return False
        return bool(phone.getPackageManager().hasSystemFeature("android.hardware.camera.any"))
    except Exception:
        return False


def open_camera(activity):
    """Opens the phone's camera app. Its picture comes into the app's own folder (see taken). Raises when there is none."""
    jnius = importlib.import_module("jnius")
    autoclass, cast = jnius.autoclass, jnius.cast
    phone = activity()
    there = _new_one(phone)
    os.makedirs(os.path.dirname(there), exist_ok=True)
    if os.path.exists(there):
        os.remove(there)
    place = autoclass("android.net.Uri").parse(f"content://{phone.getPackageName()}.photos/new/{NEW}")
    intent = autoclass("android.content.Intent")("android.media.action.IMAGE_CAPTURE")
    intent.putExtra("output", cast("android.os.Parcelable", place))
    label = cast("java.lang.CharSequence", autoclass("java.lang.String")("receipt"))
    intent.setClipData(autoclass("android.content.ClipData").newRawUri(label, place))
    intent.addFlags(1 | 2)  # that app may read and write this one file
    phone.startActivityForResult(intent, 4747)


def taken(activity, patience=2.0):
    """The picture that the camera has put there, and then it is gone from there. None: nobody pressed the button. Runs beside
    the app: it waits until the camera has finished writing."""
    try:
        there = _new_one(activity())
    except Exception:
        return None
    until, before = time.monotonic() + patience, -1
    while True:
        size = os.path.getsize(there) if os.path.exists(there) else 0
        if size and size == before:
            break
        if not size and time.monotonic() > until:
            return None
        before = size
        time.sleep(0.25)
    with open(there, "rb") as f:
        data = f.read()
    try:
        os.remove(there)
    except OSError:
        pass
    return data
