"""Your documents: NIN slip, voter's card, driver's licence, passport and what else one is asked for. A photo of each side (or
the PDF), the number, and until when it is valid.

Everything stays in the app's own folder on this phone. It is not in the phone's nightly copy to Google, and it goes into a
backup file only under a lock, with a word that you choose yourself. The page is in papers_page.py."""
import datetime
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import time
import zipfile

KINDS = {
    # key: (name, what its number is called, does it run out one day, has it a back side)
    "id": ("National ID card", "ID number", True, True),
    "voter": ("Voter's card", "Voter number", False, True),
    "licence": ("Driver's licence", "Licence number", True, True),
    "passport": ("Passport", "Passport number", True, False),
    "birth": ("Birth certificate", "Certificate number", False, False),
    "school": ("School certificate", "Certificate number", False, False),
    "work": ("Work or school ID", "Staff or student number", True, True),
    "health": ("Health insurance card", "Member number", True, True),
    "car": ("Car papers", "Plate number", True, False),
    "house": ("House or land papers", "File number", False, False),
    "marriage": ("Marriage certificate", "Certificate number", False, False),
    "other": ("Another document", "Number", True, True),
}
HERE = {  # what people call it there
    "id": {"NG": "NIN slip", "GH": "Ghana Card", "IN": "Aadhaar card", "US": "State ID", "GB": "ID card", "IE": "ID card", "CA": "ID card", "AU": "ID card", "NZ": "ID card"},
    "licence": {"US": "Driver's license", **dict.fromkeys(("GB", "IE", "IN", "KE", "UG", "TZ", "MY", "SG"), "Driving licence")},
    "passport": {"NG": "International passport"},
}
NUMBER_HERE = {"id": {"NG": "NIN", "GH": "Ghana Card number", "IN": "Aadhaar number"}, "voter": {"NG": "VIN"}}
NEVER_OUT = {("id", "NG"), ("id", "IN")}  # these never run out
WARN = {"passport": (183, 60, 14)}        # so many days before, the phone tells you. Many countries want half a year on a passport
OFTEN = (30, 7)

LONGEST, MOST = 2000, 700_000             # a picture of one side: pixels, bytes
SIDE = 360                                # the small one for the list
PAGES = 12                                # so many pages of a PDF are shown
LARGEST_FILE = 12_000_000
IN_BACKUP = 30_000_000
NAME = re.compile(r"\d{8}-[0-9a-f]{8}\.(jpg|pdf)")
CARD, SHEET = 85.6 / 53.98, 297 / 210     # the shape of every bank card, licence and ID card; a sheet of A4


# ---------------------------------------------------------------------------
# WHAT IT IS CALLED, AND HOW LONG IT IS GOOD FOR
# ---------------------------------------------------------------------------
def name_of(kind, land=""):
    return HERE.get(kind, {}).get(land) or KINDS.get(kind, KINDS["other"])[0]


def number_word(kind, land=""):
    return NUMBER_HERE.get(kind, {}).get(land) or KINDS.get(kind, KINDS["other"])[1]


def runs_out(kind, land=""):
    return KINDS.get(kind, KINDS["other"])[2] and (kind, land) not in NEVER_OUT


def title_of(paper, land=""):
    return paper.get("name") or ("Document" if paper.get("kind") == "other" else name_of(paper.get("kind"), land))


def in_words(title):
    """A name in the middle of a sentence: "driver's licence", but "NIN slip"."""
    return title if title[:2].isupper() or title.split(" ")[0] in ("Ghana", "Aadhaar") else title[:1].lower() + title[1:]


def side_name(paper, n):
    pages = len(paper.get("pages") or ())
    if paper.get("file") or pages > 2 or not KINDS[paper["kind"]][3]:
        return f"Page {n + 1}"
    return ("Front", "Back")[n]


def written(number):
    """A NIN stands as 1234 567 8901 on the slip."""
    plain = re.sub(r"\s", "", str(number or ""))
    return f"{plain[:4]} {plain[4:7]} {plain[7:]}" if len(plain) == 11 and plain.isdigit() else str(number or "").strip()


def masked(number):
    plain = re.sub(r"\s", "", str(number or ""))
    return "" if not plain else "•••• " + plain[-4:] if len(plain) > 6 else "••••"


def doubt(kind, number, land=""):
    """What looks wrong about a number, or nothing. It is only said, never in the way."""
    plain = re.sub(r"[\s-]", "", str(number or ""))
    if kind == "id" and land == "NG" and plain and not (plain.isdigit() and len(plain) == 11):
        return f"A NIN has 11 digits. This one has {len(plain)}." if plain.isdigit() else "A NIN has 11 digits and no letters."
    return ""


def day(text):
    try:
        return datetime.date.fromisoformat(str(text or "")[:10])
    except ValueError:
        return None


def written_day(d):
    return f"{d.day} {d:%B %Y}"


def _long(days):
    """184 -> "6 months"."""
    if days < 60:
        return f"{days} day{'s' if days != 1 else ''}"
    months = round(days / 30.44)
    years, rest = divmod(months, 12)
    if not years:
        return f"{months} months"
    return f"{years} year{'s' if years != 1 else ''}" + (f" and {rest} month{'s' if rest != 1 else ''}" if rest and years < 5 else "")


def left(paper, today=None):
    """(words, "good"/"soon"/"over") about the day until when it is valid. None when there is no such day."""
    until, today = day(paper.get("until")), today or datetime.date.today()
    if until is None:
        return None
    n = (until - today).days
    if n < 0:
        return ("Ran out yesterday" if n == -1 else f"Ran out {-n} days ago" if n > -60 else f"Ran out on {written_day(until)}"), "over"
    if n <= 1:
        return ("Runs out tomorrow" if n else "Runs out today"), "soon"
    return f"{_long(n)} left", "soon" if n <= WARN.get(paper.get("kind"), OFTEN)[0] else "good"


def whose(paper, land=""):
    """Your driver's licence; Ese's international passport."""
    what = in_words(title_of(paper, land))
    return f"{paper['whose']}'s {what}" if paper.get("whose") else f"Your {what}"


def news(papers, today, land=""):
    """[(words, the day, has it run out)]: what the list of reminders in the app says, on a few days only."""
    out = []
    for p in papers:
        until = day(p.get("until"))
        n = (until - today).days if until else None
        if n in (30, 7, 3, 1, 0, -1):
            out.append((f"{whose(p, land)} " + ("ran out yesterday" if n < 0 else "runs out today" if not n else "runs out tomorrow" if n == 1 else f"runs out in {n} days"), written_day(until), n < 0))
    return out


def coming(papers, now, land=""):
    """The reminders before a document runs out, for the phone's alarms."""
    out = []
    for p in papers:
        until = day(p.get("until"))
        if until is None:
            continue
        who = whose(p, land)
        for before in WARN.get(p["kind"], OFTEN):
            when = datetime.datetime.combine(until - datetime.timedelta(days=before), datetime.time(9, 0))
            if now < when < now + datetime.timedelta(days=400):
                more = "Many countries only let you in when it is valid for 6 more months." if before == 183 else "Start early: a new one can take some weeks." if before >= 30 else "Have you asked for a new one?"
                out.append({"key": f"paper:{p['id']}:{until.isoformat()}:{before}", "when": when, "title": f"{who} runs out in {_long(before)}", "body": f"On {written_day(until)}. {more}", "page": f"Document:{p['id']}"})
    return out


# ---------------------------------------------------------------------------
# HOW THEY ARE KEPT
# ---------------------------------------------------------------------------
def folder():
    base = os.getenv("FLET_APP_STORAGE_DATA")
    return os.path.join(base, "papers") if base else None


def sound(name):
    return name if isinstance(name, str) and NAME.fullmatch(name) else None


def _path(name):
    there = folder()
    if not there:
        raise OSError("no folder")
    return os.path.join(there, name)


def _write(name, data):
    path = _path(name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".part", "wb") as f:
        f.write(data)
    os.replace(path + ".part", path)


def _text(value, most):
    return " ".join(str(value or "").split())[:most]


def clean(one):
    """A document as it has to be, or None."""
    if not isinstance(one, dict) or not re.fullmatch(r"[0-9a-f]{12}", str(one.get("id") or "")):
        return None
    until = day(one.get("until"))
    return {"id": one["id"], "kind": one.get("kind") if one.get("kind") in KINDS else "other", "name": _text(one.get("name"), 40), "whose": _text(one.get("whose"), 30), "number": _text(one.get("number"), 40),
            "until": until.isoformat() if until else "", "note": _text(one.get("note"), 200), "added": str(one.get("added") or "")[:10],
            "pages": [n for n in one.get("pages") or () if sound(n) and n.endswith(".jpg")], "file": one.get("file") if sound(one.get("file")) and one["file"].endswith(".pdf") else "", "of": int(one.get("of") or 0) if str(one.get("of") or 0).isdigit() else 0}


def load():
    """Every document, the newest first. Raises when the list is there but can't be read (then nothing is written over it)."""
    if not folder() or not os.path.exists(_path("papers.json")):
        return []
    try:
        with open(_path("papers.json"), encoding="utf-8") as f:
            found = json.load(f)["papers"]
    except (ValueError, KeyError, TypeError):  # damaged: the list as it was before the last change
        with open(_path("papers.before.json"), encoding="utf-8") as f:
            found = json.load(f)["papers"]
    return [p for p in map(clean, found) if p]


def save(papers):
    if os.path.exists(_path("papers.json")):
        os.replace(_path("papers.json"), _path("papers.before.json"))
    _write("papers.json", json.dumps({"v": 1, "papers": papers}).encode())


def new_id():
    return secrets.token_hex(6)


def keep(data, ending="jpg"):
    """Keeps this picture or PDF. Returns its name."""
    name = f"{datetime.date.today():%Y%m%d}-{secrets.token_hex(4)}.{ending}"
    _write(name, data)
    return name


def read(name, tiny=False):
    """The picture, the small one for the list, or the PDF. None when it isn't on this phone."""
    if not sound(name):
        return None
    try:
        with open(_path(("s-" if tiny else "") + name), "rb") as f:
            return f.read()
    except OSError:
        pass
    whole = read(name) if tiny else None
    if whole:
        try:
            small = _tiny(whole)
            _write("s-" + name, small)
            return small
        except Exception:
            return whole
    return None


def tidy(papers, now=None):
    """What belongs to no document any more goes, an hour later (until then a tap on Undo can bring it back)."""
    there, now = folder(), now or time.time()
    if not there or not os.path.isdir(there):
        return 0
    used, gone = {n for p in papers for n in (*p["pages"], p["file"])}, 0
    for name in os.listdir(there):
        if sound(name.removeprefix("s-").removesuffix(".part")) and name.removeprefix("s-") not in used and now - os.path.getmtime(os.path.join(there, name)) > 3600:
            os.remove(os.path.join(there, name))
            gone += 1
    return gone


def forget(paper, papers):
    """A deleted document leaves nothing behind, not even in the list as it was before. papers: those that are left."""
    _write("papers.before.json", json.dumps({"v": 1, "papers": papers}).encode())
    for name in (*paper["pages"], paper["file"]):
        for one in (name, "s-" + name):
            try:
                os.remove(_path(one))
            except OSError:
                pass


# ---------------------------------------------------------------------------
# PICTURES
# ---------------------------------------------------------------------------
def _opened(data, longest=LONGEST):
    """A picture that stands upright, in plain colours."""
    from PIL import Image, ImageOps
    im = Image.open(io.BytesIO(data))
    if im.size[0] * im.size[1] > 120_000_000:
        raise ValueError("too large")
    im.draft("RGB", (longest, longest))
    im = ImageOps.exif_transpose(im)
    if im.mode != "RGB":  # what is see-through becomes white paper
        im = im.convert("RGBA")
        paper = Image.new("RGB", im.size, "white")
        paper.paste(im, mask=im.getchannel("A"))
        im = paper
    return im


def _jpeg(im, most=MOST):
    for quality in (88, 80, 70, 58, 45):
        out = io.BytesIO()
        im.save(out, "JPEG", quality=quality, optimize=True)
        if out.tell() <= most:
            break
    return out.getvalue()


def _tiny(data):
    im = _opened(data, SIDE * 2)
    im.thumbnail((SIDE, SIDE))
    out = io.BytesIO()
    im.save(out, "JPEG", quality=74)
    return out.getvalue()


def picture(data):
    """A photo or a screenshot, sharp enough for the smallest print on a card. Raises when it is no picture."""
    im = _opened(data)
    im.thumbnail((LONGEST, LONGEST))
    return _jpeg(im)


def size_of(data):
    from PIL import Image
    return Image.open(io.BytesIO(data)).size


def turned(data):
    """A quarter to the right."""
    from PIL import Image
    return _jpeg(_opened(data).transpose(Image.Transpose.ROTATE_270))


def find_corners(data):
    """Where the card or sheet lies on the table: its corners (top left, top right, bottom right, bottom left) as parts of the
    width and height. None when that can't be seen clearly."""
    from PIL import Image, ImageChops, ImageFilter
    large = _opened(data, 1000)
    large.thumbnail((1000, 1000))
    im = large.copy()
    im.thumbnail((240, 240))
    w, h = im.size
    if min(w, h) < 40:
        return None
    im = im.filter(ImageFilter.GaussianBlur(1.6))
    rim = [im.getpixel((x, y)) for x in range(0, w, 2) for y in (1, h - 2)] + [im.getpixel((x, y)) for y in range(0, h, 2) for x in (1, w - 2)]
    table = tuple(sorted(c)[len(c) // 2] for c in zip(*rim))
    rough = sorted(max(abs(a - b) for a, b in zip(p, table)) for p in rim)[int(len(rim) * 0.85)]
    if rough > 42:  # a table with flowers on it
        return None

    def unlike_table(picture):
        r, g, b = ImageChops.difference(picture, Image.new("RGB", picture.size, table)).split()
        return ImageChops.lighter(ImageChops.lighter(r, g), b)
    other, limit, seen, best = unlike_table(im).tobytes(), max(24, rough * 1.7), bytearray(w * h), []
    for start in range(0, w * h, 3):
        if seen[start] or other[start] < limit:
            continue
        seen[start], heap, those = 1, [start], []
        while heap:
            at = heap.pop()
            those.append(at)
            x = at % w
            for to in (at - 1 if x else -1, at + 1 if x < w - 1 else -1, at - w, at + w):
                if 0 <= to < w * h and not seen[to] and other[to] >= limit:
                    seen[to] = 1
                    heap.append(to)
        if len(those) > len(best):
            best = those
    if len(best) < 0.1 * w * h:
        return None
    spots = [(at % w, at // w) for at in best]
    found = [min(spots, key=lambda p: p[0] + p[1]), max(spots, key=lambda p: p[0] - p[1]), max(spots, key=lambda p: p[0] + p[1]), min(spots, key=lambda p: p[0] - p[1])]
    area = abs(sum(found[i][0] * found[(i + 1) % 4][1] - found[(i + 1) % 4][0] * found[i][1] for i in range(4))) / 2
    if not 0.12 * w * h < area < 0.94 * w * h or len(best) < 0.5 * area or not _fair(found):
        return None
    wide, high = large.size
    sharp = _along_the_sides(unlike_table(large.filter(ImageFilter.GaussianBlur(1.2))), [((x + 0.5) * wide / w, (y + 0.5) * high / h) for x, y in found], limit)
    return [(min(1.0, max(0.0, x / wide)), min(1.0, max(0.0, y / high))) for x, y in sharp]


def _along_the_sides(other, four, limit):
    """The corners, more exactly: each side becomes a straight line through the places where the table ends, and the corners
    are where these lines meet. So the round corners of a card do no harm. other: how unlike the table each dot is."""
    (w, h), dot, lines, reach = other.size, other.load(), [], 16
    for i in range(4):
        (ax, ay), (bx, by) = four[i], four[(i + 1) % 4]
        long = ((bx - ax) ** 2 + (by - ay) ** 2) ** 0.5
        ox, oy, ends = (by - ay) / long, (ax - bx) / long, []  # outwards
        for k in range(25):
            t = 0.12 + 0.76 * k / 24
            for step in range(reach, -reach, -1):
                here = [(round(ax + t * (bx - ax) + ox * n), round(ay + t * (by - ay) + oy * n)) for n in (step, step - 2, step - 4)]
                if all(0 <= x < w and 0 <= y < h and dot[x, y] >= limit for x, y in here):
                    if step < reach:
                        ends.append((t, step))
                    break
        if len(ends) < 12:  # not clear enough: this side stays as it was
            lean = shift = 0.0
        else:
            leans = sorted((b[1] - a[1]) / (b[0] - a[0]) for n, a in enumerate(ends) for b in ends[n + 1:])
            lean = leans[len(leans) // 2]
            shift = sorted(s - lean * t for t, s in ends)[len(ends) // 2] - 1.0  # (a hair inside, so that nothing of the table is left)
        lines.append(((ax + ox * shift, ay + oy * shift), (bx + ox * (shift + lean), by + oy * (shift + lean))))
    out = []
    for i in range(4):
        ((ax, ay), (bx, by)), ((cx, cy), (dx, dy)) = lines[i - 1], lines[i]
        under = (ax - bx) * (cy - dy) - (ay - by) * (cx - dx)
        if abs(under) < 1e-6:
            return four
        p, q = ax * by - ay * bx, cx * dy - cy * dx
        out.append(((p * (cx - dx) - (ax - bx) * q) / under, (p * (cy - dy) - (ay - by) * q) / under))
    return out if _fair(out) and all((x - a) ** 2 + (y - b) ** 2 < (3 * reach) ** 2 for (x, y), (a, b) in zip(out, four)) else four


def _fair(four):
    """Four corners that could be those of a card: none of them sharper than 50 degrees, none flatter than 130."""
    for i in range(4):
        (ax, ay), (bx, by), (cx, cy) = four[i - 1], four[i], four[(i + 1) % 4]
        ux, uy, vx, vy = ax - bx, ay - by, cx - bx, cy - by
        long = ((ux * ux + uy * uy) * (vx * vx + vy * vy)) ** 0.5
        if not long or abs((ux * vx + uy * vy) / long) > 0.643 or ux * vy - uy * vx > 0:
            return False
    return True


def may_cut(corners):
    return _fair([(x * 1000, y * 1000) for x, y in corners])


def cut(data, corners):
    """What lies between these corners, straight, as if it came from a scanner."""
    from PIL import Image
    im = _opened(data)
    w, h = im.size
    four = [(x * w, y * h) for x, y in corners]

    def far(a, b):
        return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5
    wide, high = (far(four[0], four[1]) + far(four[3], four[2])) / 2, (far(four[0], four[3]) + far(four[1], four[2])) / 2
    shapes = _true_shapes([(x - w / 2, y - h / 2) for x, y in four], max(w, h)) or [wide / max(1.0, high)]
    shape = shapes[0]
    for one in shapes:
        far_off, known = min((abs(k - max(one, 1 / one)), k) for k in (CARD, SHEET))
        if far_off < (0.13 if known == CARD else 0.085):
            shape = known if one > 1 else 1 / known
            break
    wide, high = max(wide, high * shape), max(high, wide / shape)
    grow = min(1.0, LONGEST / max(wide, high))
    wide, high = max(40, round(wide * grow)), max(40, round(high * grow))
    return _jpeg(im.transform((wide, high), Image.Transform.PERSPECTIVE, _slant([(0, 0), (wide, 0), (wide, high), (0, high)], four), Image.Resampling.BICUBIC))


def _true_shapes(four, long):
    """Width by height of what was photographed slantwise (after Zhang and He, "Whiteboard scanning"): first as it would be with
    the lens that nearly every phone has, then with the lens that the corners themselves speak of, when that makes sense. The
    corners are counted from the middle of the photo."""
    def cross(a, b):
        return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]

    def dot(a, b):
        return sum(x * y for x, y in zip(a, b))
    a, b, d, c = ((x, y, 1.0) for x, y in four)
    down, over = dot(cross(b, d), c), dot(cross(c, d), b)
    if abs(down) < 1e-6 or abs(over) < 1e-6:
        return []
    k, m = dot(cross(a, d), c) / down, dot(cross(a, d), b) / over
    across, along = [k * x - y for x, y in zip(b, a)], [m * x - y for x, y in zip(c, a)]
    lenses, out = [(0.78 * long) ** 2], []
    if abs(across[2] * along[2]) > 1e-3:
        seen = -(across[0] * along[0] + across[1] * along[1]) / (across[2] * along[2])
        if (0.6 * long) ** 2 < seen < (2.5 * long) ** 2:
            lenses.append(seen)
    for lens in lenses:
        top, side = (across[0] ** 2 + across[1] ** 2) / lens + across[2] ** 2, (along[0] ** 2 + along[1] ** 2) / lens + along[2] ** 2
        if side > 0 and 0.04 < top / side < 25:
            out.append((top / side) ** 0.5)
    return out


def _slant(to, come_from):
    """The eight numbers that Pillow wants: where each point of the new picture is found in the old one."""
    rows = []
    for (x, y), (u, v) in zip(to, come_from):
        rows.append([x, y, 1, 0, 0, 0, -u * x, -u * y, u])
        rows.append([0, 0, 0, x, y, 1, -v * x, -v * y, v])
    for i in range(8):
        best = max(range(i, 8), key=lambda r: abs(rows[r][i]))
        rows[i], rows[best] = rows[best], rows[i]
        rows[i] = [value / rows[i][i] for value in rows[i]]
        for r in range(8):
            if r != i and rows[r][i]:
                much = rows[r][i]
                rows[r] = [a - much * b for a, b in zip(rows[r], rows[i])]
    return [row[8] for row in rows]


def is_pdf(data):
    return data[:1024].lstrip()[:5] == b"%PDF-"


def take_in(data, reads=None):
    """What was chosen on the phone or photographed, kept: {"pages": [names], "file": name of the PDF, "of": its pages}. reads:
    the phone's own way to read a picture that Pillow doesn't know. Raises ValueError with words for the reader, or another error
    when it is no picture."""
    if not is_pdf(data):
        try:
            small = picture(data)
        except Exception:
            if reads is None:
                raise
            small = picture(reads(data))
        return {"pages": [keep(small)], "file": "", "of": 0}
    if len(data) > LARGEST_FILE:
        raise ValueError("This PDF is larger than 12 MB. Please choose a smaller one.")
    import pdf_page
    drawer = pdf_page.Drawer()
    try:
        path = drawer.write("paper.pdf", data)
        try:
            n = len(drawer.sizes(path))
            pictures = [picture(drawer.draw(path, i, 1500)[0]) for i in range(min(n, PAGES))]
        except Exception as ex:
            raise ValueError("This PDF can't be opened. Perhaps it has a password: then take it off first.") from ex
    finally:
        drawer.close()
    return {"pages": [keep(p) for p in pictures], "file": keep(data, "pdf"), "of": n}


# ---------------------------------------------------------------------------
# A COPY FOR SOMEBODY
# ---------------------------------------------------------------------------
def across(who, today=None):
    """What stands across a copy, so that it is of no use to anybody else."""
    who = _text(who, 40)
    return f"Only for {who}, {written_day(today or datetime.date.today())}" if who else ""


def _pages_with(new_pdf, pictures, words, tight):
    """A PDF with the sides on white paper. Two cards fit on one sheet, the front above the back. tight: paper that is only as
    large as needed, for a picture."""
    pdf, font = new_pdf()
    pdf.set_auto_page_break(False)
    pdf.set_margin(0)
    sizes, sheets = [size_of(p) for p in pictures], []
    for p, (w, h) in zip(pictures, sizes):
        card = w / h > 1.25
        if sheets and card and sheets[-1][0] and len(sheets[-1][1]) < (len(pictures) if tight else 2):
            sheets[-1][1].append((p, w, h))
        else:
            sheets.append((card, [(p, w, h)]))
    for card, those in sheets:
        if card:
            wide, gap = 130.0, 10.0
            highs = [wide * h / w for _p, w, h in those]
            if tight:
                paper = (wide + 2 * gap, sum(highs) + gap * (len(highs) + 1))
                x, y = gap, gap
            else:
                paper = (210.0, 297.0)
                x, y = (210 - wide) / 2, 28.0
            pdf.add_page(format=paper)
            places = []
            for (p, _w, _h), high in zip(those, highs):
                places.append((p, x, y, wide, high))
                y += high + (gap if tight else 18.0)
        else:
            (p, w, h), paper = those[0], (210.0, 297.0)
            room_w, room_h = 196.0, 283.0
            scale = min(room_w / w, room_h / h)
            if tight:
                paper, places = (w * scale + 4, h * scale + 4), [(p, 2.0, 2.0, w * scale, h * scale)]
            else:
                places = [(p, (210 - w * scale) / 2, (297 - h * scale) / 2, w * scale, h * scale)]
            pdf.add_page(format=paper)
        for p, x, y, wide, high in places:
            pdf.image(io.BytesIO(p), x, y, wide, high)
            if words:
                _words_over(pdf, font, words, x, y, wide, high)
    return bytes(pdf.output())


def _words_over(pdf, font, words, x, y, wide, high):
    """The words, slanting, line under line, so that none of it can be cut away."""
    slant = 20
    points = 20.0
    pdf.set_font(font, "B", points)
    long = (wide ** 2 + high ** 2) ** 0.5
    points = max(8.0, min(24.0, points * long * 0.62 / max(1.0, pdf.get_string_width(words))))
    pdf.set_font(font, "B", points)
    step, across_all = points * 0.3528 * 3.1, pdf.get_string_width(words)
    with pdf.rect_clip(x, y, wide, high), pdf.local_context(fill_opacity=0.34):
        pdf.set_text_color(140, 20, 30)
        with pdf.rotation(slant, x + wide / 2, y + high / 2):
            lines = int(long / step) // 2 + 1
            for n in range(-lines, lines + 1):
                left_end = x + wide / 2 - across_all / 2 + (n % 2) * across_all * 0.35
                for more in (-1, 0, 1):
                    pdf.text(left_end + more * (across_all + 12), y + high / 2 + n * step, words)


def copy_as_pdf(new_pdf, paper, sides, words):
    """A PDF with these sides. With words across it every page becomes one picture, so nobody can take the words off again."""
    import pdf_page
    pictures = [data for data in map(read, sides) if data]
    first = _pages_with(new_pdf, pictures, words, False)
    if not words:
        return first
    drawer = pdf_page.Drawer()
    try:
        path = drawer.write("copy.pdf", first)
        pdf, _font = new_pdf()
        pdf.set_auto_page_break(False)
        pdf.set_margin(0)
        for n in range(len(drawer.sizes(path))):
            pdf.add_page(format=(210.0, 297.0))
            pdf.image(io.BytesIO(_jpeg(_opened(drawer.draw(path, n, 1500)[0], 4000), 900_000)), 0, 0, 210, 297)
        return bytes(pdf.output())
    finally:
        drawer.close()


def copy_as_pictures(new_pdf, sides, words):
    """The same as pictures: both sides of a card in one."""
    import pdf_page
    drawer = pdf_page.Drawer()
    try:
        path = drawer.write("copy.pdf", _pages_with(new_pdf, [data for data in map(read, sides) if data], words, True))
        return [_jpeg(_opened(drawer.draw(path, n, 1500)[0], 4000), 900_000) for n in range(len(drawer.sizes(path)))]
    finally:
        drawer.close()


# ---------------------------------------------------------------------------
# IN THE BACKUP FILE, UNDER YOUR OWN WORD
# ---------------------------------------------------------------------------
MARK, TURNS = b"NFD1", 240_000


def _keys(word, salt, turns):
    both = hashlib.pbkdf2_hmac("sha256", " ".join(word.lower().split()).encode("utf-8"), salt, turns, 64)
    return both[:32], both[32:]


def _stream(data, key, nonce):
    """The same way in and out: each byte is mixed with one that only the key can make."""
    other = hashlib.shake_256(b"papers" + key + nonce).digest(len(data))
    return (int.from_bytes(data, "little") ^ int.from_bytes(other, "little")).to_bytes(len(data), "little")


def lock_up(papers, word, most=IN_BACKUP):
    """(everything in one locked parcel, how many documents are in it, how many were too much). The newest ones go first."""
    out, room, those, too_many = io.BytesIO(), most, [], 0
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:
        for p in papers:
            parts = {n: read(n) for n in (*p["pages"], p["file"]) if n}
            size = sum(len(d) for d in parts.values() if d)
            if size > room:
                too_many += 1
                continue
            for name, data in parts.items():
                if data:
                    z.writestr(name, data)
            room -= size
            those.append(p)
        z.writestr("papers.json", json.dumps({"v": 1, "papers": those}))
    if not those:
        return b"", 0, too_many
    salt, nonce = os.urandom(16), os.urandom(16)
    key, seal = _keys(word, salt, TURNS)
    head = MARK + TURNS.to_bytes(4, "big") + salt + nonce
    hidden = _stream(out.getvalue(), key, nonce)
    return head + hidden + hmac.new(seal, head + hidden, hashlib.sha256).digest(), len(those), too_many


class WrongWord(ValueError):
    pass


def open_up(parcel, word):
    """Puts the documents of a backup back, those that are not here. Returns how many. Raises WrongWord."""
    turns = int.from_bytes(parcel[4:8], "big")
    if parcel[:4] != MARK or len(parcel) < 72 or not 1000 <= turns <= 5_000_000:
        raise ValueError("no parcel")
    head, hidden, seal_there = parcel[:40], parcel[40:-32], parcel[-32:]
    key, seal = _keys(word, head[8:24], turns)
    if not hmac.compare_digest(hmac.new(seal, head + hidden, hashlib.sha256).digest(), seal_there):
        raise WrongWord()
    mine = load()
    have = {p["id"] for p in mine}
    with zipfile.ZipFile(io.BytesIO(_stream(hidden, key, head[24:40]))) as z:
        new = [p for p in map(clean, json.loads(z.read("papers.json"))["papers"]) if p and p["id"] not in have]
        inside = {one.filename: one for one in z.infolist()}
        for p in new:
            for name in (*p["pages"], p["file"]):
                if name in inside and inside[name].file_size <= LARGEST_FILE and not os.path.exists(_path(name)):
                    _write(name, z.read(name))
    if new:
        save(new + mine)
    return len(new)
