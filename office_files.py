"""Reads and changes Office files: Excel (.xlsx), Word (.docx), PowerPoint (.pptx) and .csv tables.

Nothing but Python's own library is needed, so the app stays small. An Office file is a zip of small
XML files. Only the words or numbers you change are written anew, right inside the file's own text;
everything else (pictures, charts, colours, fonts) stays exactly as it was.

open_file(data, name) gives a Table (rows and columns) or a Paper (paragraphs). Both have save(),
undo() and can_undo. Everything that goes wrong is an OfficeError with words a person understands.
"""
import csv
import datetime
import functools
import io
import math
import posixpath
import re
import time
import zipfile
from xml.parsers import expat
from xml.sax.saxutils import escape

import countries
from brand import APP_NAME

MAX_FILE = 30 * 1024 * 1024      # what a phone can still handle
MAX_PART = 60 * 1024 * 1024      # one sheet or document, unpacked
PATIENCE = 12                    # seconds for working out what follows from one change


class OfficeError(Exception):
    """The message is meant for the person using the app."""


class NeedsPassword(OfficeError):
    """The file opens only with a password (or the one that was typed is wrong)."""


_BAD_XML = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


def _xml_text(text):
    return escape(_BAD_XML.sub("", text))


def _local(tag):
    return tag.rsplit(":", 1)[-1]


# ---------------------------------------------------------------------------
# THE ZIP AROUND IT ALL
# ---------------------------------------------------------------------------
class Package:
    """The parts of a .xlsx, .docx or .pptx file."""

    def __init__(self, data):
        try:
            self.zip = zipfile.ZipFile(io.BytesIO(data))
            self.names = {i.filename.replace("\\", "/"): i for i in self.zip.infolist()}
        except (zipfile.BadZipFile, ValueError, OSError) as ex:
            raise OfficeError("This file is damaged and can't be opened.") from ex
        self.changed = {}
        self.lower = {n.lower(): n for n in self.names}  # capitals make no difference in these names

    def info(self, name):
        return self.names.get(name) or self.names.get(self.lower.get(name.lower()))

    def has(self, name):
        return bool(name) and (name in self.changed or self.info(name) is not None)

    def read(self, name):
        if name in self.changed:
            return self.changed[name]
        info = self.info(name)
        if info is None:
            raise OfficeError("A part of this file is missing, so it can't be opened.")
        if info.file_size > MAX_PART:
            raise OfficeError("This file is too big for a phone.")
        try:
            data = self.zip.read(info)
        except (zipfile.BadZipFile, RuntimeError, OSError, EOFError, ValueError, NotImplementedError) as ex:
            raise OfficeError("This file is damaged or locked with a password.") from ex
        if data[:2] in (b"\xff\xfe", b"\xfe\xff"):  # rare: UTF-16 inside
            data = re.sub(r'encoding="[^"]*"', 'encoding="UTF-8"', data.decode("utf-16"), count=1).encode("utf-8")
        return data

    def relations(self, name):
        """{id: (kind, part)} of the parts that belong to this one."""
        folder, base = posixpath.split(name)
        path = posixpath.join(folder, "_rels", base + ".rels")
        out = {}
        if self.has(path):
            def start(tag, attrs):
                if _local(tag) == "Relationship" and attrs.get("TargetMode") != "External":
                    target = attrs.get("Target", "")
                    full = target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join(folder, target))
                    out[attrs.get("Id")] = (attrs.get("Type", "").rsplit("/", 1)[-1], full)
            _parse(self.read(path), start)
        return out

    def related(self, name, kind):
        return next((part for k, part in self.relations(name).values() if k == kind and self.has(part)), None)

    def save(self):
        out, changed = io.BytesIO(), {n.lower(): data for n, data in self.changed.items()}
        details = next((n for n in self.names if n.lower() == "docprops/core.xml"), None)
        if changed and details and details.lower() not in changed:
            changed[details.lower()] = _changed_now(self._as_it_is(self.names[details]))
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            for name, info in self.names.items():
                data = changed[name.lower()] if name.lower() in changed else self._as_it_is(info)
                if data is None:
                    continue  # taken out
                new = zipfile.ZipInfo(name, date_time=info.date_time)
                new.compress_type = zipfile.ZIP_STORED if info.compress_type == zipfile.ZIP_STORED else zipfile.ZIP_DEFLATED
                new.external_attr = info.external_attr
                z.writestr(new, data)
        return out.getvalue()

    def _as_it_is(self, info):
        """A part nobody touched. A small damage in it (a picture, say) is no reason to lose the changes in the rest."""
        try:
            return self.zip.read(info)
        except Exception:
            try:
                with self.zip.open(info) as f:
                    f._expected_crc = None  # what the part should add up to: not checked this time
                    return f.read()
            except Exception as ex:
                raise OfficeError("A part of this file is damaged, so it can't be saved again. Your changes are not in it.") from ex


def _changed_now(data):
    """The file's own details, with the time of the last change and the program that made it, as Word and Excel do."""
    day = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ").encode("ascii")
    data = re.sub(rb"(<(?:\w+:)?modified\b[^>]*[^>/]>)[^<]*(</)", lambda m: m[1] + day + m[2], data)
    return re.sub(rb"<((?:\w+:)?)lastModifiedBy\b([^>/]*)(?:/>|>[^<]*</\1lastModifiedBy\s*>)",
                  lambda m: b"<" + m[1] + b"lastModifiedBy" + m[2] + b">" + APP_NAME.encode("utf-8") + b"</" + m[1] + b"lastModifiedBy>", data)


def _parse(data, start=None, end=None, text=None):
    """Walks through XML. The parser is handed on, for its CurrentByteIndex (where in data we are)."""
    p = expat.ParserCreate()
    p.buffer_text = True
    p.SetParamEntityParsing(expat.XML_PARAM_ENTITY_PARSING_NEVER)
    if start:
        p.StartElementHandler = start
    if end:
        p.EndElementHandler = end
    if text:
        p.CharacterDataHandler = text

    def no_entities(*_a):
        raise OfficeError("This file has something in it that the app doesn't trust.")
    p.EntityDeclHandler = no_entities
    try:
        p.Parse(data, True)
    except expat.ExpatError as ex:
        raise OfficeError("This file is damaged and can't be opened.") from ex


_TAG = re.compile(rb"<[^\s/>]+(?:\s+[^\s=>]+\s*=\s*(?:\"[^\"]*\"|'[^']*'))*\s*/?>")


class _Walker:
    """Walks through XML and knows where each element begins and ends in the bytes.
    start(tag, attrs, pos) and end(tag, pos, inner_end, finish) are called for every element;
    text(words) for the text in between."""

    def __init__(self, data):
        self.data = data

    def tag_end(self, pos):
        """Where the start tag at pos ends, just after its '>'."""
        return _TAG.match(self.data, pos).end()

    def run(self, start, end, text=None):
        data, open_tags = self.data, []
        p = expat.ParserCreate()
        p.buffer_text = True

        def on_start(tag, attrs):
            pos = p.CurrentByteIndex
            open_tags.append(pos)
            start(tag, attrs, pos)

        def on_end(tag):
            pos, here = open_tags.pop(), p.CurrentByteIndex
            if data[here - 2:here] == b"/>" and self.tag_end(pos) == here:  # <c/>: nothing inside
                end(tag, pos, here, here)
            else:
                end(tag, pos, here, data.index(b">", here) + 1)

        def no_entities(*_a):
            raise OfficeError("This file has something in it that the app doesn't trust.")
        p.StartElementHandler, p.EndElementHandler, p.EntityDeclHandler = on_start, on_end, no_entities
        if text:
            p.CharacterDataHandler = text
        try:
            p.Parse(data, True)
        except expat.ExpatError as ex:
            raise OfficeError("This file is damaged and can't be opened.") from ex


def _splice(data, changes):
    """data with every (start, end, new bytes) put in place."""
    out, at = [], 0
    for start, end, new in sorted(changes, key=lambda c: (c[0], c[1])):
        out += [data[at:start], new]
        at = end
    out.append(data[at:])
    return b"".join(out)


# ---------------------------------------------------------------------------
# NUMBERS AS EXCEL SHOWS THEM
# ---------------------------------------------------------------------------
_BUILTIN = {
    0: "General", 1: "0", 2: "0.00", 3: "#,##0", 4: "#,##0.00", 5: "$#,##0;($#,##0)", 6: "$#,##0;($#,##0)", 7: "$#,##0.00;($#,##0.00)",
    8: "$#,##0.00;($#,##0.00)", 9: "0%", 10: "0.00%", 11: "0.00E+00", 12: "# ?/?", 13: "# ??/??", 14: "dd/mm/yyyy", 15: "d-mmm-yy",
    16: "d-mmm", 17: "mmm-yy", 18: "h:mm AM/PM", 19: "h:mm:ss AM/PM", 20: "h:mm", 21: "h:mm:ss", 22: "dd/mm/yyyy h:mm",
    37: "#,##0;(#,##0)", 38: "#,##0;(#,##0)", 39: "#,##0.00;(#,##0.00)", 40: "#,##0.00;(#,##0.00)", 41: "#,##0;(#,##0);-;@",
    42: "$#,##0;($#,##0);-;@", 43: "#,##0.00;(#,##0.00);-;@", 44: "$#,##0.00;($#,##0.00);-;@", 45: "mm:ss", 46: "[h]:mm:ss", 47: "mm:ss.0",
    48: "##0.0E+0", 49: "@"}
_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
_DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
_FORMAT_PART = re.compile(
    r'"([^"]*)"|\\(.)|_(.)|\*(.)|\[\$([^\]-]*)(?:-[^\]]*)?\]|\[([hH]+\]|[mM]+\]|[sS]+\](?:\.0+)?)|\[([<>=]=?|<>)\s*(-?[\d.]+)\]|\[[^\]]*\]'
    r'|(AM/PM|am/pm|A/P|a/p)|(General)|([yY]+|[mM]+|[dD]+|[hH]+|[sS]+(?:\.0+)?)|([eE][+-][0#?]+)|([0#?]+)|(\.)|(,)|(%)|(@)|(/)|(.)', re.S)


def _format_sections(code):
    """The parts of a number format, each a list of (kind, value)."""
    sections, now = [], []
    i = 0
    while i < len(code):
        if code[i] == ";":
            sections.append(now)
            now, i = [], i + 1
            continue
        m = _FORMAT_PART.match(code, i)
        i = m.end()
        lit, esc, pad, _fill, money, elapsed, cond, cond_n, ampm, general, date, sci, digits, dot, comma, pct, at, slash, other = m.groups()
        if lit is not None or esc is not None:
            now.append(("text", lit if lit is not None else esc))
        elif pad is not None:
            now.append(("text", " "))
        elif money is not None:
            now.append(("text", money))
        elif elapsed:
            now.append(("elapsed", elapsed.lower().replace("]", "")))
        elif cond:
            now.append(("if", (cond, float(cond_n))))
        elif ampm:
            now.append(("ampm", ampm))
        elif general:
            now.append(("general", ""))
        elif date:
            now.append(("date", date.lower()))
        elif sci:
            now.append(("sci", sci))
        elif digits:
            now.append(("digits", digits))
        elif dot:
            now.append(("dot", "."))
        elif comma:
            now.append(("comma", ","))
        elif pct:
            now.append(("pct", "%"))
        elif at:
            now.append(("at", "@"))
        elif slash:
            now.append(("slash", "/"))
        elif other is not None:
            now.append(("text", other))
    sections.append(now)
    return sections


_SECTIONS = {}


def _sections(code):
    if code not in _SECTIONS:
        _SECTIONS[code] = _format_sections(code)
    return _SECTIONS[code]


def is_date_format(code):
    first = _sections(code or "General")[0]
    return any(k in ("date", "elapsed", "ampm") for k, _v in first)


def serial_to_datetime(serial, date1904=False):
    base = datetime.datetime(1904, 1, 1) if date1904 else (datetime.datetime(1899, 12, 30) if serial >= 60 else datetime.datetime(1899, 12, 31))
    return base + datetime.timedelta(milliseconds=round(serial * 86_400_000, 1))


def date_to_serial(d, date1904=False):
    whole = d if isinstance(d, datetime.datetime) else datetime.datetime(d.year, d.month, d.day)
    delta = whole - (datetime.datetime(1904, 1, 1) if date1904 else datetime.datetime(1899, 12, 30))
    days = delta.days + delta.seconds / 86400
    return days - 1 if not date1904 and days <= 60 else days  # for Excel 1900 was a leap year


def general(value, short=False):
    """A number without a format. short: exactly as Excel writes it (11 signs at most); otherwise long
    numbers, such as phone numbers, keep all their digits."""
    if value == int(value) and abs(value) < (1e11 if short else 1e15):
        return str(int(value))
    text = f"{value:.6g}" if short and abs(value) >= 1e11 else f"{value:.10g}"
    if "e-" in text and abs(value) >= 1e-9:
        return f"{value:.10f}".rstrip("0") if len(text.split("e")[0].replace(".", "").lstrip("-")) + abs(int(text.split("e")[1])) <= 10 else f"{value:.6g}".replace("e", "E")
    return (f"{value:.6g}" if short and "e" in text else text).replace("e", "E")


def _format_date(parts, serial, date1904):
    try:
        when = serial_to_datetime(serial, date1904)
    except (OverflowError, ValueError):
        return general(serial)
    places = max((len(v.partition(".")[2]) for k, v in parts if k in ("date", "elapsed") and v.startswith("s")), default=0)
    step = 10 ** (6 - min(places, 6))  # the seconds are rounded to what is shown
    when = when.replace(microsecond=0) + datetime.timedelta(microseconds=(when.microsecond + step // 2) // step * step)
    twelve = any(k == "ampm" for k, _v in parts)
    out, last = [], ""
    dates = [(i, v) for i, (k, v) in enumerate(parts) if k in ("date", "elapsed")]
    for i, (kind, v) in enumerate(parts):
        if kind == "elapsed":
            total, whole, part = serial * {"h": 24, "m": 1440, "s": 86400}[v[0]], v.partition(".")[0], v.partition(".")[2]
            out.append(f"{total:0{len(whole) + 1 + len(part)}.{len(part)}f}" if part else f"{int(total + 1e-9):0{len(whole)}d}")
            last = v[0]
        elif kind == "date":
            c, n = v[0], len(v)
            if c == "m":
                following = next((w for j, w in dates if j > i), "")
                if last in ("h", "s") or following.startswith("s"):  # minutes, not months
                    out.append(f"{when.minute:02d}" if n > 1 else str(when.minute))
                    last = "m"
                    continue
                out.append(_MONTHS[when.month - 1] if n == 4 else _MONTHS[when.month - 1][:3] if n == 3 else _MONTHS[when.month - 1][0] if n >= 5
                           else f"{when.month:02d}" if n == 2 else str(when.month))
            elif c == "y":
                out.append(f"{when.year:04d}" if n > 2 else f"{when.year % 100:02d}")
            elif c == "d":
                out.append(_DAYS[when.weekday()] if n >= 4 else _DAYS[when.weekday()][:3] if n == 3 else f"{when.day:02d}" if n == 2 else str(when.day))
            elif c == "h":
                hour = (when.hour % 12 or 12) if twelve else when.hour
                out.append(f"{hour:02d}" if n > 1 else str(hour))
            elif c == "s":
                whole = v.split(".")[0]
                out.append(f"{when.second:02d}" if len(whole) > 1 else str(when.second))
                if "." in v:
                    out.append("." + f"{when.microsecond:06d}"[:len(v.split('.')[1])])
            last = c
        elif kind == "ampm":
            mark = "AM" if when.hour < 12 else "PM"
            out.append(mark if len(v) > 3 else mark[0].lower() if v.islower() else mark[0])
        elif kind in ("text", "dot", "comma", "slash"):
            out.append(v)
        elif kind == "digits":  # the .000 of seconds, or a stray 0
            out.append("0" * len(v))
    return "".join(out)


def _format_plain(parts, value):
    """A positive number through one section of a format."""
    kinds = [k for k, _v in parts]
    if "general" in kinds:
        return "".join(v if k == "text" else general(value) if k == "general" else "" for k, v in parts)
    if "digits" not in kinds:
        return "".join(v for k, v in parts if k in ("text", "dot", "comma", "slash", "pct"))
    value *= 100 ** kinds.count("pct")
    first = kinds.index("digits")
    last = len(kinds) - 1 - kinds[::-1].index("digits")
    dot = kinds.index("dot") if "dot" in kinds else None
    if "slash" in kinds and first < kinds.index("slash") <= last:
        return _format_fraction(parts, value, kinds)
    end_int = dot if dot is not None else last + 1
    if dot is None and "sci" in kinds:
        end_int = kinds.index("sci")
    # commas between digits: thousands; commas after the last digit: each divides by a thousand
    grouping, scale = False, 0
    for i, (k, _v) in enumerate(parts):
        if k == "comma":
            if first < i < end_int and any(kk == "digits" for kk in kinds[i + 1:end_int]):
                grouping = True
            elif i > first and (i > last or (dot is not None and i < dot and not any(kk == "digits" for kk in kinds[i + 1:dot]))):
                scale += 1
    value /= 1000 ** scale
    decimals = sum(len(v) for k, v in parts[dot + 1:kinds.index("sci") if "sci" in kinds else None] if k == "digits") if dot is not None else 0
    must = "".join(v for k, v in parts[dot + 1:] if k == "digits")[:decimals] if dot is not None else ""
    exponent = ""
    if "sci" in kinds:
        sign_digits = parts[kinds.index("sci")][1]
        power = int(math.floor(math.log10(value))) if value else 0
        if value and round(value / 10 ** power, decimals) >= 10:
            power += 1
        value = value / 10 ** power if value else 0.0
        exponent = "E" + ("-" if power < 0 else "+" if "+" in sign_digits else "") + str(abs(power)).zfill(len(sign_digits) - 2)
    text = f"{value:.{min(decimals, 15)}f}"
    whole, _x, frac = text.partition(".")
    while frac and must[len(frac) - 1:len(frac)] in ("#", "?") and frac.endswith("0"):
        frac = frac[:-1]
    slots = "".join(v for k, v in parts[:end_int] if k == "digits")
    if whole == "0" and not slots.endswith("0"):
        whole = ""
    out, left = [], whole
    if grouping:
        zeros = len(slots) - len(slots.lstrip("#?"))
        whole = whole.zfill(len(slots) - zeros) if whole or "0" in slots else ""
        left = f"{int(whole):,}" if whole and not whole.startswith("0") else ",".join([whole[max(0, i - 3):i] for i in range(len(whole), 0, -3)][::-1])
        placed = False
        for k, v in parts[:end_int]:
            if k == "digits":
                if not placed:
                    out.append(left)
                    placed = True
            elif k == "text":
                out.append(v)
    else:  # from the right, so that 000-000 puts its dash in the right place
        for n, (k, v) in enumerate(reversed(parts[:end_int])):
            if k == "digits":
                more = any(kk == "digits" for kk, _vv in list(reversed(parts[:end_int]))[n + 1:])
                for ch in reversed(v):
                    if left:
                        out.append(left[-1])
                        left = left[:-1]
                    elif ch == "0":
                        out.append("0")
                    elif ch == "?":
                        out.append(" ")
                if not more:
                    out.append(left[::-1])
                    left = ""
            elif k == "text":
                out.append(v[::-1])
        out = ["".join(out)[::-1]]
    if dot is not None and (frac or "0" in must):
        out.append("." + frac)
    out.append(exponent)
    done = False
    for i, (k, v) in enumerate(parts):
        if i >= end_int:
            if k == "text" or k == "pct":
                out.append(v)
            done = done or k == "digits"
    return "".join(out)


def _format_fraction(parts, value, kinds):
    from fractions import Fraction
    slash = kinds.index("slash")
    below = next((v for k, v in parts[slash + 1:] if k == "digits"), "?")
    before = [v for k, v in parts[:slash] if k == "digits"]
    whole = int(value) if len(before) > 1 else 0
    f = Fraction(value - whole).limit_denominator(10 ** len(below) - 1)
    if f == 1 and len(before) > 1:
        whole, f = whole + 1, Fraction(0)
    if len(before) > 1:
        return f"{whole} {f.numerator}/{f.denominator}" if f.numerator and whole else (f"{f.numerator}/{f.denominator}" if f.numerator else str(whole))
    return f"{f.numerator}/{f.denominator}"


def format_value(value, code="General", date1904=False):
    """What Excel shows in the cell."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    sections = _sections(code or "General")
    if isinstance(value, str):
        if len(sections) >= 4:
            return "".join(value if k == "at" else v if k == "text" else "" for k, v in sections[3]) if any(k == "at" for k, _v in sections[3]) else value
        if len(sections) == 1 and any(k == "at" for k, _v in sections[0]):
            return "".join(value if k == "at" else v if k == "text" else "" for k, v in sections[0])
        return value
    try:
        value = float(value)
        if value != value or value in (float("inf"), float("-inf")):
            return "#NUM!"
        minus = ""
        conditions = [next((v for k, v in s if k == "if"), None) for s in sections]
        if any(conditions):
            tests = {"<": lambda a, b: a < b, ">": lambda a, b: a > b, "<=": lambda a, b: a <= b, ">=": lambda a, b: a >= b, "=": lambda a, b: a == b, "<>": lambda a, b: a != b}
            pick = next((i for i, c in enumerate(conditions) if c and tests.get(c[0], tests["="])(value, c[1])), None)
            if pick is None:
                pick = next((i for i, c in enumerate(conditions) if not c), None)
            part = sections[pick] if pick is not None else [("general", "")]
            minus = "-" if value < 0 else ""
        elif value < 0 and len(sections) > 1 and sections[1]:
            part = sections[1]
        elif value == 0 and len(sections) > 2:
            part = sections[2]
        else:
            part = sections[0]
            minus = "-" if value < 0 else ""
        if any(k in ("date", "elapsed", "ampm") for k, _v in part):
            if value < 0:
                return "-" + _format_date(part, -value, date1904) if any(k == "elapsed" for k, _v in part) else general(value)
            return _format_date(part, value, date1904)
        if part and all(k == "at" for k, _v in part):
            return general(value)
        text = _format_plain(part, abs(value))
        if minus and not re.search(r"[1-9]", text):
            minus = ""  # -0.00 is shown as 0.00
        return minus + text
    except (OverflowError, ValueError, ZeroDivisionError, IndexError):
        return general(float(value)) if abs(float(value)) < 1e300 else "#NUM!"


# ---------------------------------------------------------------------------
# WHAT YOU TYPE IN A CELL
# ---------------------------------------------------------------------------
_MONTH_NUMBER = {m[:3].lower(): i for i, m in enumerate(_MONTHS, 1)}


@functools.lru_cache(maxsize=4)
def _number_typed(sign, code):
    """A number as people type it, also with a money sign in front: ₦5,000, and KSh 5,000 or KES 5,000 in Kenya."""
    marks = "|".join(re.escape(m) for m in sorted({"₦", "NGN", "N", "$", "£", "€", sign, code}, key=len, reverse=True))
    return re.compile(rf"\(?\s*([-+]?)\s*({marks})?\s*([-+]?)\s*(\d[\d,]*\.?\d*|\.\d+)([eE][-+]?\d+)?\s*(%?)\s*\)?$", re.I)


def read_date(text, this_year=None):
    """24/12/2026, 24 Dec 2026, 2026-12-24, December 24 2026: the day comes first, as in Nigeria."""
    text = re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", text.strip(), flags=re.I)
    m = re.match(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})$", text)
    if m:
        y, mo, d = map(int, m.groups())
    elif m := re.match(r"(\d{1,2})[-/. ](\d{1,2})[-/. ](\d{4}|\d{2})$", text):
        d, mo, y = map(int, m.groups())
        if mo > 12 >= d:
            d, mo = mo, d
    elif this_year and (m := re.match(r"(\d{1,2})[-/.](\d{1,2})$", text)):
        d, mo, y = int(m.group(1)), int(m.group(2)), this_year
    elif m := re.match(r"(\d{1,2})[-/ ]*([A-Za-z]{3,9})\.?,?[-/ ]*(\d{4}|\d{2})?$", text):
        d, mo, y = int(m.group(1)), _month(m.group(2)), int(m.group(3)) if m.group(3) else (this_year or datetime.date.today().year)
    elif m := re.match(r"([A-Za-z]{3,9})\.?[-/ ]*(\d{1,2}),?[-/ ]+(\d{4})$", text):
        d, mo, y = int(m.group(2)), _month(m.group(1)), int(m.group(3))
    else:
        return None
    if y < 100:
        y += 2000 if y < 70 else 1900
    try:
        return datetime.date(y, mo, d) if y >= 1900 else None
    except (ValueError, TypeError):
        return None


def _month(word):
    n = _MONTH_NUMBER.get(word[:3].lower())
    return n if n and _MONTHS[n - 1].lower().startswith(word.lower().rstrip(".")) or n == 9 and word.lower() == "sept" else 0


def _read_time(text):
    m = re.match(r"(\d{1,2}):(\d{2})(?::(\d{2}))?\s*([ap]\.?m\.?)?$", text.strip(), re.I)
    if not m:
        return None
    h, mi, s, half = int(m.group(1)), int(m.group(2)), int(m.group(3) or 0), (m.group(4) or "").lower()
    if half and 1 <= h <= 12:
        h = h % 12 + (12 if half.startswith("p") else 0)
    return (h * 3600 + mi * 60 + s) / 86400 if h < 24 and mi < 60 and s < 60 else None


def read_typed(text, code="General"):
    """(value, the format it asks for or None) for something typed in a cell; formulas are not handled here."""
    plain = text.strip()
    if not plain:
        return None, None
    if text.startswith("'"):
        return text[1:], None
    if code == "@":
        return text, None
    if plain.upper() in ("TRUE", "FALSE"):
        return plain.upper() == "TRUE", None
    digits = re.sub(r"\D", "", plain)
    own = countries.money()
    m = _number_typed(own.sign, own.code).match(plain)
    # Phone and account numbers keep their first 0, and long ones keep every digit.
    if m and not (re.match(r"0\d", plain) and "." not in plain and "%" not in plain) and len(digits) <= 15:
        sign, money, sign2, number, power, percent = m.groups()
        whole = number.split(".")[0]
        if len(money or "") == 1 and money.isalpha() and "," not in number and len(whole) < 4:
            return text, None  # N95 is a name, N5,000 is money
        if ("," not in number or re.match(r"\d{1,3}(,\d{3})+$", whole)) and plain.count("(") == plain.count(")"):
            value = float(number.replace(",", "") + (power or ""))
            if "-" in (sign, sign2) or plain.startswith("("):
                value = -value
            if percent:
                return value / 100, "0.00%" if "." in number else "0%"
            tail = "#,##0.00" if "." in number else "#,##0"
            if money:
                mark = own.front if money.upper() in (own.sign.upper(), own.code) else {"N": "₦", "NGN": "₦"}.get(money.upper(), money)
                return value, f'"{mark}"{tail}'
            return value, tail if "," in number else None
    is_date = is_date_format(code)
    day = read_date(plain, datetime.date.today().year if is_date else None)
    if day:
        return float(date_to_serial(day)), "dd/mm/yyyy"
    part = plain.rsplit(" ", 1)
    clock = _read_time(plain)
    if clock is not None:
        return clock, "h:mm"
    for cut in (1, 2):  # 24/12/2026 14:30 or 24/12/2026 2:30 pm
        part = plain.rsplit(" ", cut)
        if len(part) == cut + 1:
            day, clock = read_date(part[0]), _read_time(" ".join(part[1:]))
            if day and clock is not None:
                return date_to_serial(day) + clock, "dd/mm/yyyy h:mm"
    return text, None


# ---------------------------------------------------------------------------
# FORMULAS
# ---------------------------------------------------------------------------
class Err(str):
    """A mistake shown in a cell, such as #DIV/0!"""


class _Stop(Exception):
    def __init__(self, err):
        super().__init__(err)
        self.err = Err(err)


class CantWorkOut(Exception):
    """The formula uses something this small engine doesn't know. Excel fills it in later."""


_REF = r"\$?[A-Za-z]{1,3}\$?[1-9]\d{0,6}"
_TOKEN = re.compile(r"""
  (?P<space>\s+)
 |(?P<str>"(?:[^"]|"")*")
 |(?P<err>\#(?:N/A|DIV/0!|REF!|NAME\?|NULL!|NUM!|VALUE!|SPILL!|CALC!))
 |(?P<outside>'?\[[^\]]*\][^'!]*'?!%(ref)s(?::%(ref)s)?)
 |(?P<ref>(?P<sheet>(?:'(?:[^']|'')+'|[^\W\d][\w.]*|\d+[^\W\d][\w.]*)!)?
     (?P<area>%(ref)s:%(ref)s(?![\w(.\[!])|%(ref)s(?![\w(.\[!])
      |\$?[A-Za-z]{1,3}:\$?[A-Za-z]{1,3}(?![\w(.\[!])|\$?\d{1,7}:\$?\d{1,7}(?![\w.])))
 |(?P<num>(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)
 |(?P<func>[A-Za-z_][\w.]*)\(
 |(?P<name>[^\W\d][\w.?]*|\\[\w.?]+)(?P<cols>\[(?:[^\[\]']|'.|\[(?:[^\[\]']|'.)*\])*\])?
 |(?P<own>\[(?:[^\[\]']|'.|\[(?:[^\[\]']|'.)*\])*\])
 |(?P<op><=|>=|<>|[-+*/^&=<>%%(),;:{}@])
""" % {"ref": _REF}, re.X)
_ONE_REF = re.compile(r"(\$?)([A-Za-z]{1,3})?(\$?)(\d{1,7})?$")
MAX_ROW, MAX_COL = 1048576, 16384
# Newer functions carry this mark inside the file; without it older Excel shows #NAME?
_NEW_FUNCTIONS = {"CONCAT", "DAYS", "IFNA", "IFS", "MAXIFS", "MINIFS", "NUMBERVALUE", "SWITCH", "TEXTJOIN", "XLOOKUP", "XMATCH", "XOR",
                  "STDEV.S", "STDEV.P", "VAR.S", "VAR.P", "RANK.EQ", "MODE.SNGL", "CEILING.MATH", "FLOOR.MATH", "ISFORMULA"}


def col_name(n):
    out = ""
    while n:
        n, rest = divmod(n - 1, 26)
        out = chr(65 + rest) + out
    return out


def col_number(letters):
    n = 0
    for ch in letters.upper():
        n = n * 26 + ord(ch) - 64
    return n


def cell_name(r, c):
    return f"{col_name(c)}{r}"


def _split_ref(text):
    """$B$5 -> (row, column, row is fixed, column is fixed); None for the part that isn't there."""
    a, letters, b, digits = _ONE_REF.match(text).groups()
    if letters is None:  # a whole row: $5
        return int(digits), None, bool(a or b), False
    return int(digits) if digits else None, col_number(letters), bool(b), bool(a)


def _area(text):
    """'B2:C9', 'B2', 'B:B' or '2:5' -> (r1, c1, r2, c2)"""
    first, _x, last = text.partition(":")
    r1, c1, _a, _b = _split_ref(first)
    r2, c2, _a, _b = _split_ref(last or first)
    r1, r2 = (1, MAX_ROW) if r1 is None else (min(r1, r2), max(r1, r2))
    c1, c2 = (1, MAX_COL) if c1 is None else (min(c1, c2), max(c1, c2))
    return r1, c1, r2, c2


def _sheet_of(text):
    """The sheet name in front of a reference, without its quotes."""
    if not text:
        return None
    text = text[:-1]
    return text[1:-1].replace("''", "'") if text.startswith("'") else text


def _change_refs(formula, change):
    """The formula with every reference replaced by change(sheet or None, text of the area)."""
    def one(m):
        if m.group("ref") is None:
            return m.group(0)
        new = change(_sheet_of(m.group("sheet")), m.group("area"))
        return "#REF!" if new is None else (m.group("sheet") or "") + new
    return _TOKEN.sub(one, formula)


def move_formula(formula, down, right):
    """The formula as it reads after copying it to another cell ($ stays where it is)."""
    def change(_sheet, area):
        out = []
        for part in area.split(":"):
            r, c, fixed_r, fixed_c = _split_ref(part)
            if r is not None and not fixed_r:
                r += down
            if c is not None and not fixed_c:
                c += right
            if (r is not None and not 1 <= r <= MAX_ROW) or (c is not None and not 1 <= c <= MAX_COL):
                return None
            out.append(("$" if fixed_c else "") + (col_name(c) if c else "") + ("$" if fixed_r else "") + (str(r) if r else ""))
        return ":".join(out)
    return _change_refs(formula, change)


def shift_area(area, at, by, grow_from=None):
    """The area after rows were put in (by > 0) or taken out (by < 0) at row `at`.
    grow_from: a range that ends just above the new row takes it in as well."""
    parts = [_split_ref(p) for p in area.split(":")]
    if parts[0][0] is None:
        return area  # whole columns
    rows = [p[0] for p in parts]
    if by > 0:
        new = [r + by if r >= at else r for r in rows]
        if grow_from and len(rows) == 2 and rows[1] == at - 1 and rows[0] < rows[1]:
            new[1] = rows[1] + by
    else:
        gone = -by
        if len(rows) == 1:
            if at <= rows[0] < at + gone:
                return None
            new = [rows[0] - gone if rows[0] >= at + gone else rows[0]]
        else:
            a, b = rows
            if at <= a and b < at + gone:
                return None
            new = [a if a < at else max(at, a - gone), b if b < at else max(at - 1, b - gone)]
    if max(new) > MAX_ROW:
        return None
    return ":".join(("$" if fc else "") + (col_name(c) if c else "") + ("$" if fr else "") + str(n) for n, (_r, c, fr, fc) in zip(new, parts))


# ---- from text to a tree
_LEVELS = (("=", "<>", "<", ">", "<=", ">="), ("&",), ("+", "-"), ("*", "/"), ("^",))


class _Parser:
    def __init__(self, text):
        self.tokens, i = [], 0
        while i < len(text):
            m = _TOKEN.match(text, i)
            if not m or m.end() == i:
                raise CantWorkOut("odd sign")
            i = m.end()
            kind = m.lastgroup
            if m.group("space"):
                continue
            for kind in ("str", "err", "outside", "ref", "num", "func", "name", "own", "op"):
                if m.group(kind) is not None:
                    self.tokens.append((kind, m))
                    break
        self.i = 0

    def peek(self):
        if self.i < len(self.tokens) and self.tokens[self.i][0] == "op":
            return self.tokens[self.i][1].group("op")
        return None

    def take(self, sign):
        if self.peek() != sign:
            raise CantWorkOut("incomplete")
        self.i += 1

    def whole(self):
        tree = self.level(0)
        if self.i != len(self.tokens):
            raise CantWorkOut("incomplete")
        return tree

    def level(self, n):
        if n == len(_LEVELS):
            return self.sign()
        left = self.level(n + 1)
        while self.peek() in _LEVELS[n]:
            op = self.peek()
            self.i += 1
            left = ("bin", op, left, self.level(n + 1))
        return left

    def sign(self):
        if self.peek() in ("-", "+", "@"):
            op = self.peek()
            self.i += 1
            inner = self.sign()
            return ("neg", inner) if op == "-" else inner
        out = self.atom()
        while self.peek() == "%":
            self.i += 1
            out = ("pct", out)
        return out

    def atom(self):
        if self.i >= len(self.tokens):
            raise CantWorkOut("incomplete")
        kind, m = self.tokens[self.i]
        self.i += 1
        if kind == "num":
            return ("val", float(m.group("num")))
        if kind == "str":
            return ("val", m.group("str")[1:-1].replace('""', '"'))
        if kind == "err":
            return ("val", Err(m.group("err")))
        if kind == "ref":
            return ("ref", _sheet_of(m.group("sheet")), _area(m.group("area")))
        if kind == "name":
            word = m.group("name").upper()
            if word in ("TRUE", "FALSE") and not m.group("cols"):
                return ("val", word == "TRUE")
            return ("name", m.group("name"), m.group("cols"))
        if kind == "own":  # [Amount]: a column of the table this formula stands in
            return ("name", "", m.group("own"))
        if kind == "func":
            args = []
            if self.peek() == ")":
                self.i += 1
            else:
                while True:
                    args.append(("val", None) if self.peek() in (",", ")") else self.level(0))
                    if self.peek() == ",":
                        self.i += 1
                        continue
                    self.take(")")
                    break
            name = m.group("func").upper()
            for mark in ("_XLFN.", "_XLWS."):
                name = name.removeprefix(mark)
            return ("call", name, args)
        sign = m.group("op") if kind == "op" else ""
        if sign == "(":
            inner = self.level(0)
            self.take(")")
            return inner
        if sign == "{":
            rows = [[]]
            while True:
                item = self.sign()
                if item[0] == "neg" and item[1][0] == "val":
                    item = ("val", -item[1][1])
                if item[0] != "val":
                    raise CantWorkOut("array")
                rows[-1].append(item[1])
                sign = self.peek()
                self.i += 1
                if sign == ";":
                    rows.append([])
                elif sign == "}":
                    return ("array", rows)
                elif sign != ",":
                    raise CantWorkOut("incomplete")
        raise CantWorkOut("incomplete")


# ---- values
class _Range:
    """A block of cells a formula looks at. Only cells that are really used are walked through."""
    __slots__ = ("grid", "r1", "c1", "r2", "c2")

    def __init__(self, grid, area):
        self.grid = grid
        self.r1, self.c1, self.r2, self.c2 = area

    @property
    def one(self):
        return self.r1 == self.r2 and self.c1 == self.c2

    def at(self, r, c):
        """The value r rows down and c columns to the right of the first cell."""
        return self.grid.look_up(self.r1 + r, self.c1 + c)

    def height(self):
        return min(self.r2, max(self.grid.max_row, self.r1)) - self.r1 + 1

    def width(self):
        return min(self.c2, max(self.grid.max_col, self.c1)) - self.c1 + 1

    def rows(self):
        return [[self.at(r, c) for c in range(self.width())] for r in range(self.height())]

    def used(self):
        """(row, column, cell) of the cells with something in them."""
        rows = self.grid.rows
        numbers = range(self.r1, min(self.r2, self.grid.max_row) + 1)
        for r in numbers if len(numbers) < len(rows) * 4 else sorted(k for k in rows if self.r1 <= k <= self.r2):
            row = rows.get(r)
            if row:
                if self.c1 == self.c2:
                    cell = row.get(self.c1)
                    if cell is not None:
                        yield r, self.c1, cell
                else:
                    for c in sorted(row) if len(row) > 1 else row:
                        if self.c1 <= c <= self.c2:
                            yield r, c, row[c]


def _values(a):
    """Every value in a range or list (empty cells left out)."""
    if isinstance(a, _Range):
        for _r, _c, cell in a.used():
            if cell.stale:
                raise CantWorkOut("waits for another cell")
            if cell.value is not None:
                yield cell.value
    elif isinstance(a, list):
        for row in a:
            for v in row:
                if v is not None:
                    yield v
    else:
        yield a


def _one(v):
    if isinstance(v, _Range):
        if not v.one:
            raise CantWorkOut("more than one cell")
        v = v.at(0, 0)
    elif isinstance(v, list):
        if len(v) != 1 or len(v[0]) != 1:
            raise CantWorkOut("more than one value")
        v = v[0][0]
    if isinstance(v, Err):
        raise _Stop(v)
    return v


def _num(v):
    v = _one(v)
    if type(v) is float:
        return v
    if v is None:
        return 0.0
    if isinstance(v, bool):
        return 1.0 if v else 0.0
    n = _text_number(v)
    if n is None:
        raise _Stop("#VALUE!")
    return n


def _text_number(text):
    if not text.strip():
        return None
    value, _format = read_typed(text.strip().lstrip("'"))
    if type(value) is float:
        return value
    try:
        return float(text.replace(",", ""))
    except ValueError:
        return None


def _int(v):
    n = _num(v)
    return int(n + (1e-9 if n >= 0 else -1e-9))


def _least(v, least=0):
    """A count or a place in a text: never less than this."""
    n = _int(v)
    if n < least:
        raise _Stop("#VALUE!")
    return n


def _str(v):
    v = _one(v)
    if v is None:
        return ""
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    return v if isinstance(v, str) else general(v) if abs(v) < 1e15 else general(v, True)


def _yes(v):
    v = _one(v)
    if isinstance(v, str):
        if v.upper() in ("TRUE", "FALSE"):
            return v.upper() == "TRUE"
        raise _Stop("#VALUE!")
    return bool(v)


def _numbers(args):
    """The numbers in the arguments. Inside ranges, words and empty cells don't count."""
    out = []
    for a in args:
        if isinstance(a, (_Range, list)):
            for v in _values(a):
                if isinstance(v, Err):
                    raise _Stop(v)
                if type(v) is float:
                    out.append(v)
        else:
            out.append(_num(a))
    return out


def _rank(v):  # numbers come before words, words before TRUE/FALSE
    return 2 if isinstance(v, bool) else 1 if isinstance(v, str) else 0


def _compare(a, b):
    """-1, 0 or 1, the way Excel compares."""
    if a is None and b is None:
        return 0
    if a is None:
        a = "" if isinstance(b, str) else False if isinstance(b, bool) else 0.0
    if b is None:
        b = "" if isinstance(a, str) else False if isinstance(a, bool) else 0.0
    ka, kb = _rank(a), _rank(b)
    if ka != kb:
        return -1 if ka < kb else 1
    if ka == 1:
        a, b = a.lower(), b.lower()
    elif ka == 0 and a != b and abs(a - b) <= 1e-15 * max(abs(a), abs(b)):
        return 0
    return (a > b) - (a < b)


def _wild(text):
    """Excel's * and ? as a pattern."""
    out, i = "", 0
    while i < len(text):
        if text[i] == "~" and i + 1 < len(text) and text[i + 1] in "*?~":
            out += re.escape(text[i + 1])
            i += 1
        else:
            out += ".*" if text[i] == "*" else "." if text[i] == "?" else re.escape(text[i])
        i += 1
    return re.compile(out, re.I | re.S)


def _test(want):
    """The check behind SUMIF, COUNTIF and friends: 'word', '>=5', '<>', 'a*'."""
    want = _one(want)
    if not isinstance(want, str):
        want = 0.0 if want is None else want
        return lambda v: v is not None and _rank(v) == _rank(want) and v == want
    op, rest = re.match(r"(<=|>=|<>|=|<|>)?(.*)", want, re.S).groups()
    n = _text_number(rest)
    if n is not None:
        def number(v):
            if isinstance(v, str) and not isinstance(v, Err) and (op or "=") in ("=", "<>"):
                w = _text_number(v)
                return w if w is not None else v
            return v
        if op == "<>":
            return lambda v: number(v) != n
        checks = {"<": lambda v: v < n, ">": lambda v: v > n, "<=": lambda v: v <= n, ">=": lambda v: v >= n}
        check = checks.get(op, lambda v: v == n)
        return lambda v: type(number(v)) is float and check(number(v))
    if op in ("<", ">", "<=", ">="):
        ok = {"<": (-1,), ">": (1,), "<=": (-1, 0), ">=": (0, 1)}[op]
        return lambda v: isinstance(v, str) and not isinstance(v, Err) and _compare(v, rest) in ok
    if not rest:
        return (lambda v: v not in (None, "")) if op == "<>" else (lambda v: v is None) if op else (lambda v: v in (None, ""))
    pattern = _wild(rest)
    if op == "<>":
        return lambda v: not (isinstance(v, str) and pattern.fullmatch(v))
    return lambda v: isinstance(v, str) and bool(pattern.fullmatch(v))


def _picked(target, pairs):
    """The values of target where every (range, wish) pair agrees."""
    if not isinstance(target, _Range) or any(not isinstance(rng, _Range) for rng, _w in pairs):
        raise CantWorkOut("needs ranges")
    tests = [(rng, _test(w)) for rng, w in pairs]
    first = tests[0][0]
    out = []
    for r in range(max(rng.height() for rng, _t in tests)):
        for c in range(first.width() if first.c2 - first.c1 < 200 else max(rng.width() for rng, _t in tests)):
            if all(t(rng.at(r, c)) for rng, t in tests):
                out.append(target.at(r, c))
    return out


def _add_if(rng, want, target=None):
    target = rng if target is None else target
    if isinstance(target, _Range) and isinstance(rng, _Range):  # SUMIF takes the size of the first range
        target = _Range(target.grid, (target.r1, target.c1, target.r1 + rng.r2 - rng.r1, target.c1 + rng.c2 - rng.c1))
    return _only_numbers(_picked(target, [(rng, want)]))


def _only_numbers(values):
    for v in values:
        if isinstance(v, Err):
            raise _Stop(v)
    return [v for v in values if type(v) is float]


def _pairs(args):
    if len(args) % 2:
        raise CantWorkOut("incomplete")
    return [(args[i], args[i + 1]) for i in range(0, len(args), 2)]


def _count_if(pairs):
    size = pairs[0][0]
    if not isinstance(size, _Range):
        raise CantWorkOut("needs ranges")
    if size.r2 > size.grid.max_row + 1 and any(t(None) for t in (_test(w) for _r, w in pairs)):
        raise CantWorkOut("counts empty cells of a whole column")
    return float(len(_picked(size, pairs)))


def _average(numbers):
    if not numbers:
        raise _Stop("#DIV/0!")
    return math.fsum(numbers) / len(numbers)


def _spread(numbers, whole=False):
    n = len(numbers) - (0 if whole else 1)
    if n <= 0:
        raise _Stop("#DIV/0!")
    mean = math.fsum(numbers) / len(numbers)
    return math.fsum((x - mean) ** 2 for x in numbers) / n


def _divide(a, b):
    if b == 0:
        raise _Stop("#DIV/0!")
    return a / b


def _power(a, b):
    try:
        if a == 0 and b == 0:
            raise _Stop("#NUM!")
        out = a ** b
        if isinstance(out, complex):
            raise _Stop("#NUM!")
        return float(out)
    except ZeroDivisionError:
        raise _Stop("#DIV/0!") from None
    except OverflowError:
        raise _Stop("#NUM!") from None


def _round(x, digits=0.0, way="near"):
    """Rounds the way people do: 2.5 becomes 3."""
    f = 10.0 ** _int(digits)
    y = abs(x) * f
    if way == "near":
        y = math.floor(float(f"{y:.15g}") + 0.5)
    elif way == "up":
        y = math.ceil(float(f"{y:.15g}"))
    else:
        y = math.floor(float(f"{y:.15g}"))
    out = y / f if f >= 1 else y * 10.0 ** -_int(digits)
    return math.copysign(out, x) if out else 0.0


def _multiple(x, step, way):
    if step == 0:
        return 0.0
    n = x / step
    n = float(f"{n:.13g}")
    return (math.ceil(n) if way == "up" else math.floor(n)) * step


_CALENDAR = {"1904": False}  # of the file that is being worked out


def _day(v):
    n = _num(v)
    if n < 0 or n > 2958465.99999:
        raise _Stop("#NUM!")
    return serial_to_datetime(n, _CALENDAR["1904"])


def _serial(day):
    return float(date_to_serial(day, _CALENDAR["1904"]))


def _part(v, name):
    """The year, month or day of a date; day 0 counts as 0 January 1900."""
    if 0 <= _num(v) < 1 and not _CALENDAR["1904"]:
        return {"year": 1900.0, "month": 1.0, "day": 0.0}[name]
    return float(getattr(_day(v), name))


def _date(y, m, d):
    y = _int(y) + (1900 if _int(y) < 1900 else 0)
    months = y * 12 + _int(m) - 1
    try:
        first = datetime.date(months // 12, months % 12 + 1, 1)
        return _serial(first + datetime.timedelta(days=_int(d) - 1))
    except (ValueError, OverflowError):
        raise _Stop("#NUM!") from None


def _months_on(v, months, end=False):
    d = _day(v)
    if _num(v) < 1 and not _int(months) and not end:
        return 0.0
    total = d.year * 12 + d.month - 1 + _int(months)
    y, m = total // 12, total % 12 + 1
    last = (datetime.date(y + (m == 12), m % 12 + 1, 1) - datetime.timedelta(days=1)).day
    return _serial(datetime.date(y, m, last if end else min(d.day, last)))


def _between(a, b, unit):
    a, b, unit = _day(a).date(), _day(b).date(), _str(unit).upper()
    if a > b:
        raise _Stop("#NUM!")
    months = (b.year - a.year) * 12 + b.month - a.month - (b.day < a.day)
    if unit == "D":
        return float((b - a).days)
    if unit == "M":
        return float(months)
    if unit == "Y":
        return float(months // 12)
    if unit == "YM":
        return float(months % 12)
    raise CantWorkOut("DATEDIF " + unit)


def _workdays(a, b, off=None):
    a, b = _day(a).date(), _day(b).date()
    sign = 1 if a <= b else -1
    a, b = min(a, b), max(a, b)
    free = {_day(v).date() for v in _numbers([off])} if off is not None else set()
    n = sum(1 for i in range((b - a).days + 1) if (d := a + datetime.timedelta(days=i)).weekday() < 5 and d not in free)
    return float(n * sign)


def _payment(rate, periods, now, later=0.0, start=0.0):
    rate, periods, now, later, start = _num(rate), _num(periods), _num(now), _num(later), _num(start)
    if periods == 0:
        raise _Stop("#NUM!")
    if rate == 0:
        return -(now + later) / periods
    grow = _power(1 + rate, periods)
    return -(now * grow + later) * rate / ((1 + rate * (1 if start else 0)) * (grow - 1))


def _worth(rate, periods, pay, other=0.0, start=0.0, future=True):
    rate, periods, pay, other, start = _num(rate), _num(periods), _num(pay), _num(other), _num(start)
    grow = _power(1 + rate, periods)
    paid = pay * periods if rate == 0 else pay * (1 + rate * (1 if start else 0)) * (grow - 1) / rate
    return -(other * grow + paid) if future else -(other + paid) / grow


def _find_keys(v, near=False):
    """What a value is known by in the list of a long column (near: also a last digit up or down)."""
    if isinstance(v, bool):
        return (("yes", v),)
    if isinstance(v, str):
        return (v.lower(),)
    return tuple({("number", f"{x:.13e}") for x in ((v * (1 - 2e-15), v * (1 + 2e-15)) if near else (v,))})


def _find_row(want, area, kind, down=True, backwards=False):
    """Position (from 0) of want in one row or column. kind: 0 exact, 1 the last one not above it, -1 the first not below."""
    want = _one(want)
    count = area.height() if down else area.width()
    pattern = _wild(want) if kind == 0 and isinstance(want, str) and re.search(r"[*?~]", want) else None
    best = None
    if kind == 0 and pattern is None and not backwards and count > 24:
        return area.grid.first_like(want, area, down, count)
    order = range(count - 1, -1, -1) if backwards else range(count)
    for i in order:
        v = area.at(i, 0) if down else area.at(0, i)
        if v is None or isinstance(v, Err):
            continue
        if pattern is not None:
            if isinstance(v, str) and pattern.fullmatch(v):
                return i
        elif _rank(v) == _rank(want):
            side = _compare(v, want)
            if side == 0 and kind == 0:
                return i
            if kind == 1 and side <= 0:
                best = i
            elif kind == 1:
                break
            elif kind == -1 and side >= 0:
                best = i
            elif kind == -1:
                break
    if best is None:
        raise _Stop("#N/A")
    return best


def _need_range(a):
    if isinstance(a, _Range):
        return a
    raise CantWorkOut("needs a range")


def _table_look_up(want, area, n, near=True, down=True):
    area, n = _need_range(area), _int(n)
    if n < 1:
        raise _Stop("#VALUE!")
    if n > (area.c2 - area.c1 if down else area.r2 - area.r1) + 1:
        raise _Stop("#REF!")
    first = _Range(area.grid, (area.r1, area.c1, area.r2, area.c1) if down else (area.r1, area.c1, area.r1, area.c2))
    i = _find_row(want, first, 1 if near is None or _yes(near) else 0, down)
    return area.at(i, n - 1) if down else area.at(n - 1, i)


def _is_column(area):
    return area.c1 == area.c2


def _xlookup(want, where, back, missing=None, kind=0.0, way=1.0):
    where, back = _need_range(where), _need_range(back)
    kind = _int(kind) if kind is not None else 0
    if kind not in (0, 2) or (way is not None and _int(way) not in (1, -1)):
        raise CantWorkOut("XLOOKUP kind")
    if not (_is_column(where) and _is_column(back)) and not (where.r1 == where.r2 and back.r1 == back.r2):
        raise CantWorkOut("XLOOKUP gives several cells")
    down = _is_column(where)
    try:
        i = _find_row(want, where, 0, down, way is not None and _int(way) == -1)
    except _Stop as ex:
        if ex.err == "#N/A" and missing is not None:
            return missing
        raise
    return back.at(i, 0) if down else back.at(0, i)


def _index(area, r=None, c=None):
    if isinstance(area, list):
        raise CantWorkOut("INDEX of a list")
    area = _need_range(area)
    r, c = (_int(r) if r is not None else 0), (_int(c) if c is not None else None)
    if c is None:
        r, c = (1, r) if area.r1 == area.r2 and area.c1 != area.c2 else (r, 1 if _is_column(area) else 0)
    if r == 0 and area.r1 == area.r2:
        r = 1
    if c == 0 and _is_column(area):
        c = 1
    if r < 0 or c < 0 or r > area.r2 - area.r1 + 1 or c > area.c2 - area.c1 + 1:
        raise _Stop("#REF!")
    return _Range(area.grid, (area.r1 + (r - 1 if r else 0), area.c1 + (c - 1 if c else 0), area.r1 + r - 1 if r else area.r2, area.c1 + c - 1 if c else area.c2))


def _match(want, area, kind=1.0):
    area = _need_range(area)
    return float(_find_row(want, area, max(-1, min(1, _int(kind) if kind is not None else 1)), _is_column(area)) + 1)


def _subtotal(kind, *areas):
    visible, kind = _int(kind) > 100, _int(kind) % 100
    values = []
    for a in areas:
        for r, _c, cell in _need_range(a).used():
            if r in a.grid.hidden_rows and (visible or a.grid.filtered):
                continue
            if cell.stale:
                raise CantWorkOut("waits for another cell")
            if cell.value is not None and not (cell.formula and "SUBTOTAL(" in cell.formula.upper()):
                values.append(cell.value)
    if kind == 3:
        return float(len(values))
    name = {1: "AVERAGE", 2: "COUNT", 4: "MAX", 5: "MIN", 6: "PRODUCT", 7: "STDEV", 9: "SUM"}.get(kind)
    if not name:
        raise CantWorkOut("SUBTOTAL kind")
    return _FUNCTIONS[name][0]([[v] for v in values])


def _sort_pick(area, n, large):
    values = sorted(_numbers([area]), reverse=large)
    n = _int(n)
    if not 1 <= n <= len(values):
        raise _Stop("#NUM!")
    return values[n - 1]


def _place(x, area, up=None):
    x, values = _num(x), _numbers([area])
    if x not in values:
        raise _Stop("#N/A")
    return float(1 + sum(1 for v in values if (v < x if up is not None and _yes(up) else v > x)))


def _median(values):
    if not values:
        raise _Stop("#NUM!")
    values = sorted(values)
    n = len(values)
    return values[n // 2] if n % 2 else (values[n // 2 - 1] + values[n // 2]) / 2


def _mode(values):
    counts = {}
    for v in values:
        counts[v] = counts.get(v, 0) + 1
    best = max(counts.values(), default=0)
    if best < 2:
        raise _Stop("#N/A")
    return next(v for v in values if counts[v] == best)


def _grid_of(a):
    return a.rows() if isinstance(a, _Range) else a if isinstance(a, list) else [[a]]


def _sum_product(*areas):
    grids = [_grid_of(a) for a in areas]
    shape = {(len(g), len(g[0]) if g else 0) for g in grids}
    if len({(a.r2 - a.r1, a.c2 - a.c1) if isinstance(a, _Range) else (len(g) - 1, len(g[0]) - 1) for a, g in zip(areas, grids)}) != 1:
        raise _Stop("#VALUE!")
    if len(shape) != 1:
        height = min(len(g) for g in grids)
        grids = [g[:height] for g in grids]
    total = []
    for rows in zip(*grids):
        for values in zip(*rows):
            one = 1.0
            for v in values:
                if isinstance(v, Err):
                    raise _Stop(v)
                one *= v if type(v) is float else 0.0
            total.append(one)
    return math.fsum(total)


def _find_text(want, inside, start=1.0, exact=True):
    want, inside, start = _str(want), _str(inside), _int(start)
    if start < 1:
        raise _Stop("#VALUE!")
    if exact:
        i = inside.find(want, start - 1)
    else:
        m = _wild(want).search(inside, start - 1)
        i = m.start() if m else -1
    if i < 0:
        raise _Stop("#VALUE!")
    return float(i + 1)


def _swap(text, old, new, which=None):
    text, old, new = _str(text), _str(old), _str(new)
    if not old:
        return text
    if which is None:
        return text.replace(old, new)
    i = -1
    for _n in range(_least(which, 1)):
        i = text.find(old, i + 1)
        if i < 0:
            return text
    return text[:i] + new + text[i + len(old):]


def _as_text(v, code):
    v, code = _one(v), _str(code)
    if not code:
        return ""
    if code.lower() == "general" and type(v) is float:
        return general(v, True)
    return format_value(0.0 if v is None else v, code, _CALENDAR["1904"])


def _join(between, skip_empty, *parts):
    words = []
    for p in parts:
        for v in ([p.at(r, c) for r in range(p.height()) for c in range(p.width())] if isinstance(p, _Range) else _values(p)):
            word = _str(v)
            if word or not _yes(skip_empty):
                words.append(word)
    return _str(between).join(words)


def _count(args, everything=False):
    n = 0
    for a in args:
        if isinstance(a, (_Range, list)):
            n += sum(1 for v in _values(a) if everything or type(v) is float)
        elif everything:
            n += 1
        elif a is not None and not isinstance(a, Err) and (not isinstance(a, str) or _text_number(a) is not None):
            n += 1
    return float(n)


def _blank_count(a):
    a = _need_range(a)
    size = (a.r2 - a.r1 + 1) * (a.c2 - a.c1 + 1)
    return float(size - sum(1 for v in _values(a) if v != ""))


def _truths(args):
    out = []
    for a in args:
        if isinstance(a, (_Range, list)):
            for v in _values(a):
                if isinstance(v, Err):
                    raise _Stop(v)
                if not isinstance(v, str):
                    out.append(bool(v))
        elif a is not None:
            out.append(_yes(a))
    if not out:
        raise _Stop("#VALUE!")
    return out


def _log(x, base=10.0):
    x, base = _num(x), _num(base)
    if x <= 0 or base <= 0 or base == 1:
        raise _Stop("#NUM!")
    return math.log10(x) if base == 10 else math.log(x) / math.log(base)


def _root(x):
    x = _num(x)
    if x < 0:
        raise _Stop("#NUM!")
    return math.sqrt(x)


def _weekday(d, kind=1.0):
    n, day = _int(kind), _day(d).weekday()  # Monday is 0
    if n == 1:
        return float((day + 1) % 7 + 1)
    if n == 2:
        return float(day + 1)
    if n == 3:
        return float(day)
    raise CantWorkOut("WEEKDAY kind")


def _plain(v):
    """A single value, errors included."""
    if isinstance(v, _Range) and v.one:
        return v.at(0, 0)
    if isinstance(v, (_Range, list)):
        raise CantWorkOut("more than one cell")
    return v


# name: (what it does, fewest arguments, most arguments)
_FUNCTIONS = {
    "SUM": (lambda *a: math.fsum(_numbers(a)), 1, 255), "AVERAGE": (lambda *a: _average(_numbers(a)), 1, 255),
    "MIN": (lambda *a: min(_numbers(a), default=0.0), 1, 255), "MAX": (lambda *a: max(_numbers(a), default=0.0), 1, 255),
    "COUNT": (lambda *a: _count(a), 1, 255), "COUNTA": (lambda *a: _count(a, True), 1, 255), "COUNTBLANK": (_blank_count, 1, 1),
    "PRODUCT": (lambda *a: float(math.prod(_numbers(a))) if _numbers(a) else 0.0, 1, 255), "SUMPRODUCT": (_sum_product, 1, 255),
    "SUMSQ": (lambda *a: math.fsum(x * x for x in _numbers(a)), 1, 255), "MEDIAN": (lambda *a: _median(_numbers(a)), 1, 255),
    "MODE": (lambda *a: _mode(_numbers(a)), 1, 255), "MODE.SNGL": (lambda *a: _mode(_numbers(a)), 1, 255),
    "STDEV": (lambda *a: math.sqrt(_spread(_numbers(a))), 1, 255), "STDEV.S": (lambda *a: math.sqrt(_spread(_numbers(a))), 1, 255),
    "STDEVP": (lambda *a: math.sqrt(_spread(_numbers(a), True)), 1, 255), "STDEV.P": (lambda *a: math.sqrt(_spread(_numbers(a), True)), 1, 255),
    "VAR": (lambda *a: _spread(_numbers(a)), 1, 255), "VAR.S": (lambda *a: _spread(_numbers(a)), 1, 255),
    "VARP": (lambda *a: _spread(_numbers(a), True), 1, 255), "VAR.P": (lambda *a: _spread(_numbers(a), True), 1, 255),
    "LARGE": (lambda a, n: _sort_pick(a, n, True), 2, 2), "SMALL": (lambda a, n: _sort_pick(a, n, False), 2, 2),
    "RANK": (_place, 2, 3), "RANK.EQ": (_place, 2, 3), "SUBTOTAL": (_subtotal, 2, 255),
    "SUMIF": (lambda r, w, t=None: math.fsum(_add_if(r, w, t)), 2, 3), "COUNTIF": (lambda r, w: _count_if([(r, w)]), 2, 2),
    "AVERAGEIF": (lambda r, w, t=None: _average(_add_if(r, w, t)), 2, 3),
    "SUMIFS": (lambda t, *a: math.fsum(_only_numbers(_picked(t, _pairs(a)))), 3, 255), "COUNTIFS": (lambda *a: _count_if(_pairs(a)), 2, 255),
    "AVERAGEIFS": (lambda t, *a: _average(_only_numbers(_picked(t, _pairs(a)))), 3, 255),
    "MAXIFS": (lambda t, *a: max(_only_numbers(_picked(t, _pairs(a))), default=0.0), 3, 255),
    "MINIFS": (lambda t, *a: min(_only_numbers(_picked(t, _pairs(a))), default=0.0), 3, 255),
    "ROUND": (lambda x, n=0.0: _round(_num(x), n), 1, 2), "ROUNDUP": (lambda x, n=0.0: _round(_num(x), n, "up"), 1, 2),
    "ROUNDDOWN": (lambda x, n=0.0: _round(_num(x), n, "down"), 1, 2), "TRUNC": (lambda x, n=0.0: _round(_num(x), n, "down"), 1, 2),
    "INT": (lambda x: float(math.floor(_num(x))), 1, 1), "ABS": (lambda x: abs(_num(x)), 1, 1), "SIGN": (lambda x: float((_num(x) > 0) - (_num(x) < 0)), 1, 1),
    "MOD": (lambda a, b: _divide(_num(a), _num(b)) and _num(a) - _num(b) * math.floor(_num(a) / _num(b)), 2, 2),
    "QUOTIENT": (lambda a, b: float(math.trunc(_divide(_num(a), _num(b)))), 2, 2), "POWER": (lambda a, b: _power(_num(a), _num(b)), 2, 2),
    "SQRT": (_root, 1, 1), "EXP": (lambda x: math.exp(_num(x)), 1, 1), "LN": (lambda x: _log(x, math.e), 1, 1), "LOG": (_log, 1, 2),
    "LOG10": (lambda x: _log(x), 1, 1), "PI": (lambda: math.pi, 0, 0), "SIN": (lambda x: math.sin(_num(x)), 1, 1), "COS": (lambda x: math.cos(_num(x)), 1, 1),
    "TAN": (lambda x: math.tan(_num(x)), 1, 1), "ATAN": (lambda x: math.atan(_num(x)), 1, 1), "RADIANS": (lambda x: math.radians(_num(x)), 1, 1),
    "DEGREES": (lambda x: math.degrees(_num(x)), 1, 1), "FACT": (lambda x: float(math.factorial(_int(x))), 1, 1), "COMBIN": (lambda n, k: float(math.comb(_int(n), _int(k))) if 0 <= _int(k) <= _int(n) else _one(Err("#NUM!")), 2, 2),
    "GCD": (lambda *a: float(math.gcd(*(int(x) for x in _numbers(a)))), 1, 255), "LCM": (lambda *a: float(math.lcm(*(int(x) for x in _numbers(a)))), 1, 255),
    "CEILING": (lambda x, s=1.0: _multiple(_num(x), _num(s), "up"), 1, 2), "FLOOR": (lambda x, s=1.0: _multiple(_num(x), _num(s), "down") if _num(s) or not _num(x) else _divide(1, 0), 1, 2),
    "MROUND": (lambda x, s: _round(_num(x) / _num(s)) * _num(s) if _num(s) else 0.0, 2, 2),
    "EVEN": (lambda x: math.copysign(math.ceil(abs(_num(x)) / 2) * 2, _num(x)), 1, 1), "ODD": (lambda x: math.copysign(math.ceil((abs(_num(x)) + 1) / 2) * 2 - 1, _num(x) or 1), 1, 1),
    "AND": (lambda *a: all(_truths(a)), 1, 255), "OR": (lambda *a: any(_truths(a)), 1, 255), "XOR": (lambda *a: sum(_truths(a)) % 2 == 1, 1, 255),
    "NOT": (lambda a: not _yes(a), 1, 1), "TRUE": (lambda: True, 0, 0), "FALSE": (lambda: False, 0, 0),
    "VLOOKUP": (_table_look_up, 3, 4), "HLOOKUP": (lambda w, a, n, near=True: _table_look_up(w, a, n, near, False), 3, 4),
    "XLOOKUP": (_xlookup, 3, 6), "INDEX": (_index, 2, 3), "MATCH": (_match, 2, 3),
    "LEFT": (lambda t, n=1.0: _str(t)[:_least(n)], 1, 2), "RIGHT": (lambda t, n=1.0: _str(t)[-_int(n):] if _least(n) else "", 1, 2),
    "MID": (lambda t, s, n: _str(t)[_least(s, 1) - 1:_int(s) - 1 + _least(n)], 3, 3), "LEN": (lambda t: float(len(_str(t))), 1, 1),
    "TRIM": (lambda t: re.sub(" +", " ", _str(t).strip(" ")), 1, 1), "UPPER": (lambda t: _str(t).upper(), 1, 1), "LOWER": (lambda t: _str(t).lower(), 1, 1),
    "PROPER": (lambda t: re.sub(r"[^\W\d_]+", lambda m: m.group(0).capitalize(), _str(t)), 1, 1), "REPT": (lambda t, n: _str(t) * _least(n), 2, 2),
    "CONCATENATE": (lambda *a: "".join(_str(v) for v in a), 1, 255), "CONCAT": (lambda *a: "".join(_str(v) for x in a for v in _values(x)), 1, 255),
    "TEXTJOIN": (_join, 3, 255), "TEXT": (_as_text, 2, 2),
    "VALUE": (lambda t: _num(t), 1, 1), "EXACT": (lambda a, b: _str(a) == _str(b), 2, 2), "FIND": (_find_text, 2, 3),
    "SEARCH": (lambda w, t, s=1.0: _find_text(w, t, s, False), 2, 3), "SUBSTITUTE": (_swap, 3, 4),
    "REPLACE": (lambda t, s, n, new: _str(t)[:_least(s, 1) - 1] + _str(new) + _str(t)[_int(s) - 1 + _least(n):], 4, 4),
    "CHAR": (lambda n: bytes([_int(n)]).decode("cp1252", "replace") if 0 < _int(n) < 256 else _one(Err("#VALUE!")), 1, 1), "T": (lambda v: _one(v) if isinstance(_one(v), str) else "", 1, 1),
    "N": (lambda v: 0.0 if isinstance(_one(v), str) else _num(v), 1, 1),
    "TODAY": (lambda: _serial(datetime.date.today()), 0, 0), "NOW": (lambda: _serial(datetime.datetime.now()), 0, 0),
    "DATE": (_date, 3, 3), "DATEVALUE": (lambda t: float(math.floor(_num(t))), 1, 1), "YEAR": (lambda d: _part(d, "year"), 1, 1), "MONTH": (lambda d: _part(d, "month"), 1, 1),
    "DAY": (lambda d: _part(d, "day"), 1, 1), "HOUR": (lambda d: float(_day(d).hour), 1, 1), "MINUTE": (lambda d: float(_day(d).minute), 1, 1),
    "SECOND": (lambda d: float(_day(d).second), 1, 1), "TIME": (lambda h, m, s: (_num(h) * 3600 + _num(m) * 60 + _num(s)) / 86400 % 1, 3, 3),
    "WEEKDAY": (_weekday, 1, 2), "EDATE": (_months_on, 2, 2), "EOMONTH": (lambda d, m: _months_on(d, m, True), 2, 2),
    "DAYS": (lambda b, a: float(_int(b) - _int(a)), 2, 2), "DATEDIF": (_between, 3, 3), "NETWORKDAYS": (_workdays, 2, 3),
    "PMT": (_payment, 3, 5), "FV": (_worth, 3, 5), "PV": (lambda r, n, p, f=0.0, s=0.0: _worth(r, n, p, f, s, False), 3, 5),
    "NPV": (lambda r, *a: math.fsum(v / _power(1 + _num(r), i) for i, v in enumerate(_numbers(a), 1)), 2, 255),
    "ISBLANK": (lambda v: _plain(v) is None, 1, 1), "ISNUMBER": (lambda v: type(_plain(v)) is float, 1, 1),
    "ISTEXT": (lambda v: isinstance(_plain(v), str) and not isinstance(_plain(v), Err), 1, 1), "ISLOGICAL": (lambda v: isinstance(_plain(v), bool), 1, 1),
    "ISERROR": (lambda v: isinstance(_plain(v), Err), 1, 1), "ISERR": (lambda v: isinstance(_plain(v), Err) and _plain(v) != "#N/A", 1, 1),
    "ISNA": (lambda v: _plain(v) == "#N/A" and isinstance(_plain(v), Err), 1, 1), "ISEVEN": (lambda v: math.trunc(_num(v)) % 2 == 0, 1, 1),
    "ISODD": (lambda v: math.trunc(_num(v)) % 2 == 1, 1, 1), "NA": (lambda: Err("#N/A"), 0, 0),
    "ROWS": (lambda a: float(_need_range(a).r2 - a.r1 + 1), 1, 1), "COLUMNS": (lambda a: float(_need_range(a).c2 - a.c1 + 1), 1, 1),
}
# These get their arguments one by one (only what is needed is worked out), or need to know where they stand.
_SPECIAL = {"IF", "IFERROR", "IFNA", "IFS", "SWITCH", "CHOOSE", "ROW", "COLUMN", "INDIRECT", "OFFSET"}
_OPERATORS = {"+": lambda a, b: _num(a) + _num(b), "-": lambda a, b: _num(a) - _num(b), "*": lambda a, b: _num(a) * _num(b),
              "/": lambda a, b: _divide(_num(a), _num(b)), "^": lambda a, b: _power(_num(a), _num(b)), "&": lambda a, b: _str(a) + _str(b),
              "=": lambda a, b: _compare(_one(a), _one(b)) == 0, "<>": lambda a, b: _compare(_one(a), _one(b)) != 0,
              "<": lambda a, b: _compare(_one(a), _one(b)) < 0, ">": lambda a, b: _compare(_one(a), _one(b)) > 0,
              "<=": lambda a, b: _compare(_one(a), _one(b)) <= 0, ">=": lambda a, b: _compare(_one(a), _one(b)) >= 0}


def _several(v):
    return isinstance(v, list) or (isinstance(v, _Range) and not v.one)


def _each(op, a, b):
    """The same sum for every cell of a block, as in SUMPRODUCT((A1:A9="Fuel")*B1:B9)"""
    ga, gb = _grid_of(a), _grid_of(b)
    height, width = max(len(ga), len(gb)), max(len(ga[0]), len(gb[0]))
    out = []
    for r in range(height):
        row = []
        for c in range(width):
            x = ga[r if len(ga) > 1 else 0][c if len(ga[0]) > 1 else 0] if r < len(ga) or len(ga) == 1 else None
            y = gb[r if len(gb) > 1 else 0][c if len(gb[0]) > 1 else 0] if r < len(gb) or len(gb) == 1 else None
            try:
                row.append(op(x, y))
            except _Stop as ex:
                row.append(ex.err)
        out.append(row)
    return out


class _Work:
    """Works out one formula. `book` gives the sheets, names and tables; (row, col) is where the formula stands."""

    def __init__(self, book, sheet, row, col):
        self.book, self.sheet, self.row, self.col, self.deep = book, sheet, row, col, 0

    def answer(self, formula):
        _CALENDAR["1904"] = self.book.date1904
        try:
            v = self.go(_Parser(formula).whole())
            if _several(v):
                raise CantWorkOut("gives several cells")
            v = _one(v)
            if v is None:
                return 0.0
            if type(v) is float and (v != v or v in (math.inf, -math.inf)):
                return Err("#NUM!")
            return v
        except _Stop as ex:
            return ex.err
        except RecursionError as ex:
            raise CantWorkOut("too deep") from ex
        except (OverflowError, ValueError, ZeroDivisionError, TypeError, IndexError, AttributeError) as ex:
            raise CantWorkOut(str(ex)) from ex

    def go(self, node):
        kind = node[0]
        if kind == "val":
            return node[1]
        if kind == "ref":
            return _Range(self.book.grid_named(node[1], self.sheet), node[2])
        if kind == "bin":
            a, b = self.go(node[2]), self.go(node[3])
            op = _OPERATORS[node[1]]
            return _each(op, a, b) if _several(a) or _several(b) else op(a, b)
        if kind == "neg":
            a = self.go(node[1])
            return _each(_OPERATORS["-"], 0.0, a) if _several(a) else -_num(a)
        if kind == "pct":
            return _num(self.go(node[1])) / 100
        if kind == "array":
            return node[1]
        if kind == "name":
            area = self.book.table_area(node[1], node[2], self.sheet, self.row, self.col)
            if area:
                return _Range(self.book.grid(area[0]), area[1])
            text = self.book.names.get(node[1].lower())
            if text is None or self.deep > 20:
                raise CantWorkOut(node[1])
            self.deep += 1
            try:
                return self.go(_Parser(text).whole())
            finally:
                self.deep -= 1
        name, args = node[1], node[2]
        if name in _SPECIAL:
            return self.special(name, args)
        if name not in _FUNCTIONS:
            raise CantWorkOut(name)
        work, least, most = _FUNCTIONS[name]
        if not least <= len(args) <= most:
            raise CantWorkOut("incomplete")
        values = [self.safe(a) if name.startswith("IS") or name in ("COUNT", "COUNTA") else self.go(a) for a in args]
        return work(*values)

    def safe(self, node):
        """The value, or the error as a value."""
        try:
            return self.go(node)
        except _Stop as ex:
            return ex.err

    def special(self, name, args):
        if name in ("ROW", "COLUMN"):
            if not args:
                return float(self.row if name == "ROW" else self.col)
            area = _need_range(self.go(args[0]))
            if not area.one:
                raise CantWorkOut("ROW of several cells")
            return float(area.r1 if name == "ROW" else area.c1)
        if not args:
            raise CantWorkOut("incomplete")
        if name == "IF":
            if not 2 <= len(args) <= 3:
                raise CantWorkOut("incomplete")
            test = self.go(args[0])
            if _several(test):
                raise CantWorkOut("IF on several cells")
            if _yes(test):
                return self.go(args[1])
            return self.go(args[2]) if len(args) > 2 else False
        if name in ("IFERROR", "IFNA"):
            if len(args) != 2:
                raise CantWorkOut("incomplete")
            try:
                v = self.go(args[0])
                if _several(v):
                    raise CantWorkOut("more than one cell")
                v = _one(v)
                return 0.0 if v is None else v
            except _Stop as ex:
                if name == "IFNA" and ex.err != "#N/A":
                    raise
                return self.go(args[1])
        if name == "IFS":
            for i in range(0, len(args) - 1, 2):
                if _yes(self.go(args[i])):
                    return self.go(args[i + 1])
            raise _Stop("#N/A")
        if name == "SWITCH":
            v = _one(self.go(args[0]))
            for i in range(1, len(args) - 1, 2):
                if _compare(v, _one(self.go(args[i]))) == 0:
                    return self.go(args[i + 1])
            if len(args) % 2 == 0:
                return self.go(args[-1])
            raise _Stop("#N/A")
        if name == "INDIRECT":
            tokens = _Parser(_str(self.go(args[0]))).tokens
            if len(args) > 1 or len(tokens) != 1 or tokens[0][0] != "ref":
                raise CantWorkOut("INDIRECT")
            return self.go(_Parser(tokens[0][1].group(0)).whole())
        if name == "OFFSET":
            if not 3 <= len(args) <= 5:
                raise CantWorkOut("incomplete")
            a = _need_range(self.go(args[0]))
            down, right = _int(self.go(args[1])), _int(self.go(args[2]))
            high, wide = [(_int(self.go(args[i])) if len(args) > i and args[i] != ("val", None) else size) for i, size in ((3, a.r2 - a.r1 + 1), (4, a.c2 - a.c1 + 1))]
            r, c = a.r1 + down, a.c1 + right
            if high < 1 or wide < 1 or r < 1 or c < 1 or r + high - 1 > MAX_ROW or c + wide - 1 > MAX_COL:
                raise _Stop("#REF!")
            return _Range(a.grid, (r, c, r + high - 1, c + wide - 1))
        n = _int(self.go(args[0]))  # CHOOSE
        if not 1 <= n < len(args):
            raise _Stop("#VALUE!")
        return self.go(args[n])


# ---------------------------------------------------------------------------
# TABLES: EXCEL
# ---------------------------------------------------------------------------
_CELL_NAME = re.compile(r"\$?([A-Za-z]{1,3})\$?(\d+)$")
_CODED = re.compile(r"_x([0-9A-Fa-f]{4})_")


def _unescape(text):
    """Excel writes some signs as _x000D_ inside the file."""
    return _CODED.sub(lambda m: chr(int(m.group(1), 16)), text) if "_x" in text else text


class Cell:
    __slots__ = ("value", "formula", "style", "stale")

    def __init__(self, value=None, formula=None, style=0, stale=False):
        self.value, self.formula, self.style, self.stale = value, formula, style, stale


class Look:
    """How a cell looks: its number format, bold, colours and so on."""
    __slots__ = ("code", "bold", "italic", "strike", "ink", "fill", "align", "locked")

    def __init__(self, code="General", bold=False, italic=False, strike=False, ink=None, fill=None, align=None, locked=True):
        self.code, self.bold, self.italic, self.strike, self.ink, self.fill, self.align, self.locked = code, bold, italic, strike, ink, fill, align, locked


class Grid:
    """One sheet. Rows and columns count from 1."""

    def __init__(self, name="Sheet1"):
        self.name = name
        self.rows = {}              # row -> {column: Cell}
        self.max_row = self.max_col = 0
        self.widths = {}            # column -> width in letters
        self.default_width = 8.43
        self.merges = []            # (r1, c1, r2, c2)
        self.hidden_rows, self.hidden_cols = set(), set()
        self.shared = {}            # shared formulas: number -> [first cell, all cells]
        self.arrays = {}            # first cell -> the area an array formula fills
        self.protected = self.filtered = False
        self.frozen = (0, 0)        # rows and columns that stay in view
        self.tables = []            # relation ids of tables on this sheet
        self.finds = {}             # lists for quick look-ups in a column or row, until something changes there

    def cell(self, r, c):
        row = self.rows.get(r)
        return row.get(c) if row else None

    def look_up(self, r, c):
        """The value a formula sees here."""
        row = self.rows.get(r)
        cell = row.get(c) if row else None
        if cell is None:
            return None
        if cell.stale:
            raise CantWorkOut("waits for another cell")
        return cell.value

    def first_like(self, want, area, down, count):
        """Where a value stands in a long column or row (from 0): the list of its values is made only once."""
        line, start = (True, area.c1) if down else (False, area.r1), area.r1 if down else area.c1

        def cell_at(i):
            return self.cell(start + i, area.c1) if down else self.cell(area.r1, start + i)
        lists = self.finds.setdefault(line, {})
        if (start, count) not in lists:
            places, waits = {}, count
            for i in range(count):
                cell = cell_at(i)
                if cell is None or cell.value is None and not cell.stale or isinstance(cell.value, Err) and not cell.stale:
                    continue
                if cell.stale:
                    waits = min(waits, i)
                else:
                    places.setdefault(_find_keys(cell.value)[0], []).append(i)
            lists[(start, count)] = (places, waits)
        places, waits = lists[(start, count)]
        want = 0.0 if want is None else want
        spots = [next((i for i in places.get(k, ()) if _compare(cell_at(i).value, want) == 0), count) for k in _find_keys(want, True)]
        if min(spots) > waits:
            raise CantWorkOut("waits for another cell")
        if min(spots) == count:
            raise _Stop("#N/A")
        return min(spots)

    def place(self, r, c, cell):
        if self.finds:
            self.finds.pop((True, c), None)
            self.finds.pop((False, r), None)
        if cell is None:
            if r in self.rows:
                self.rows[r].pop(c, None)
                if not self.rows[r]:
                    del self.rows[r]
            return
        self.rows.setdefault(r, {})[c] = cell
        if r > self.max_row:
            self.max_row = r
        if c > self.max_col:
            self.max_col = c

    def last_row(self):
        """The last row with something in it (cells that only have a colour don't count)."""
        return max((r for r, row in self.rows.items() if any(x.value is not None or x.formula for x in row.values())), default=0)

    def last_col(self):
        return max((c for row in self.rows.values() for c, x in row.items() if x.value is not None or x.formula), default=0)

    def array_at(self, r, c):
        return next((first for first, (r1, c1, r2, c2) in self.arrays.items() if r1 <= r <= r2 and c1 <= c <= c2), None)


# The old fixed palette (colours 8 to 63)
_PALETTE = ("000000FFFFFFFF000000FF000000FFFFFF00FF00FF00FFFF800000008000000080808000800080008080C0C0C08080809999FF993366FFFFCCCCFFFF660066FF80800066CCCCCCFF"
            "000080FF00FFFFFF0000FFFF8000808000000080800000FF00CCFFCCFFFFCCFFCCFFFF9999CCFFFF99CCCC99FFFFCC993366FF33CCCC99CC00FFCC00FF9900FF6600666699969696"
            "003366339966003300333300993300993366333399333333")


def _tinted(rgb, tint):
    """Excel's lighter (tint above 0) and darker (below 0) shades."""
    import colorsys
    h, lum, sat = colorsys.rgb_to_hls(*(int(rgb[i:i + 2], 16) / 255 for i in (0, 2, 4)))
    lum = lum * (1 + tint) if tint < 0 else lum * (1 - tint) + tint
    return "".join(f"{round(max(0, min(1, x)) * 255):02X}" for x in colorsys.hls_to_rgb(h, lum, sat))


class _Styles:
    """What the style numbers in the cells mean, and new styles when a date or % is typed."""

    def __init__(self, package, part, theme_part):
        self.package, self.part = package, part
        self.formats, self.looks, self.spots, self.locked = dict(_BUILTIN), [], [], []
        self.theme = self._theme(theme_part)
        self.added = {}
        if part is None:
            self.looks = [Look()]
            return
        fonts, fills = [], []
        state = {"in": None, "font": None, "fill": None, "xf": None, "formats": None, "xfs": None}
        data = package.read(part)
        walker = _Walker(data)

        def start(tag, attrs, pos):
            tag = _local(tag)
            if tag in ("fonts", "fills", "cellXfs", "numFmts", "cellStyleXfs", "dxfs"):
                state["in"] = tag
            elif tag == "numFmt" and state["in"] == "numFmts":
                self.formats[int(attrs.get("numFmtId", 0))] = attrs.get("formatCode", "General")
            elif tag == "font" and state["in"] == "fonts":
                fonts.append({})
            elif state["in"] == "fonts" and fonts and tag in ("b", "i", "strike"):
                fonts[-1][tag] = attrs.get("val", "1") not in ("0", "false")
            elif state["in"] == "fonts" and fonts and tag == "color":
                fonts[-1]["color"] = self._colour(attrs)
            elif tag == "fill" and state["in"] == "fills":
                fills.append(None)
            elif state["in"] == "fills" and fills and tag == "patternFill":
                state["fill"] = attrs.get("patternType", "none")
            elif state["in"] == "fills" and fills and tag == "fgColor" and state["fill"] == "solid":
                fills[-1] = self._colour(attrs)
            elif state["in"] == "cellXfs" and tag == "xf":
                font = fonts[int(attrs.get("fontId", 0))] if int(attrs.get("fontId", 0)) < len(fonts) else {}
                fill = fills[int(attrs.get("fillId", 0))] if int(attrs.get("fillId", 0)) < len(fills) else None
                self.looks.append(Look(self.formats.get(int(attrs.get("numFmtId", 0)), "General"), font.get("b", False), font.get("i", False),
                                       font.get("strike", False), font.get("color"), fill))
                state["xf"] = pos
            elif state["in"] == "cellXfs" and tag == "alignment" and self.looks:
                self.looks[-1].align = attrs.get("horizontal")
            elif state["in"] == "cellXfs" and tag == "protection" and self.looks:
                self.looks[-1].locked = attrs.get("locked", "1") not in ("0", "false")

        def end(tag, pos, inner, finish):
            tag = _local(tag)
            if tag == "xf" and state["in"] == "cellXfs":
                self.spots.append((pos, finish))
            elif tag == "cellXfs":
                state["xfs"] = inner
            elif tag == "numFmts":
                state["formats"] = (pos, inner, finish)
            if tag in ("fonts", "fills", "cellXfs", "numFmts", "cellStyleXfs", "dxfs"):
                state["in"] = None
        walker.run(start, end)
        self.xfs_end, self.formats_spot = state["xfs"], state["formats"]
        self.looks = self.looks or [Look()]

    def _theme(self, part):
        colours, now = [], []
        if part and self.package.has(part):
            def start(tag, attrs):
                tag = _local(tag)
                if tag == "clrScheme":
                    now.append(tag)
                elif now and tag in ("sysClr", "srgbClr") and len(colours) < 12:
                    colours.append((attrs.get("lastClr") or attrs.get("val") or "000000")[-6:].upper())

            def end(tag):
                if _local(tag) == "clrScheme":
                    now.clear()
            try:
                _parse(self.package.read(part), start, end)
            except OfficeError:
                colours.clear()
        if len(colours) < 10:
            colours = ["000000", "FFFFFF", "1F497D", "EEECE1", "4F81BD", "C0504D", "9BBB59", "8064A2", "4BACC6", "F79646", "0000FF", "800080"]
        return [colours[1], colours[0], colours[3], colours[2]] + colours[4:]

    def _colour(self, attrs):
        try:
            if "rgb" in attrs:
                rgb = attrs["rgb"][-6:].upper()
                int(rgb, 16)
            elif "theme" in attrs:
                rgb = self.theme[int(attrs["theme"])]
            elif "indexed" in attrs:
                n = int(attrs["indexed"])
                n = n + 8 if n < 8 else n
                if n > 63:
                    return None  # 64 and 65: the computer's own text and paper colour
                rgb = _PALETTE[(n - 8) * 6:(n - 8) * 6 + 6]
            else:
                return None
            if not re.fullmatch("[0-9A-Fa-f]{6}", rgb):
                return None
            tint = float(attrs.get("tint", 0))
            return "#" + (_tinted(rgb, tint) if tint else rgb)
        except (ValueError, IndexError):
            return None

    def look(self, n):
        return self.looks[n] if 0 <= n < len(self.looks) else self.looks[0]

    def with_format(self, n, code):
        """The number of a style like n, but with another number format."""
        if self.part is None or not self.spots:
            return n
        if (n, code) not in self.added:
            old = self.look(n)
            self.looks.append(Look(code, old.bold, old.italic, old.strike, old.ink, old.fill, old.align, old.locked))
            self.added[n, code] = len(self.looks) - 1
        return self.added[n, code]

    def write(self):
        """Puts the new styles into the file."""
        if not self.added:
            return
        data = self.package.read(self.part)
        ids = {code: i for i, code in reversed(list(self.formats.items()))}
        new_formats, new_xfs = [], []
        prefix = re.match(rb"<((?:\w+:)?)", data[self.spots[0][0]:]).group(1)
        for (n, code), _number in sorted(self.added.items(), key=lambda x: x[1]):
            if code not in ids:
                ids[code] = max([163] + list(self.formats) + list(ids.values())) + 1
                new_formats.append(b'<%snumFmt numFmtId="%d" formatCode="%s"/>' % (prefix, ids[code], escape(code, {'"': "&quot;"}).encode("utf-8")))
            # a style made from one that was itself added: go back to the one in the file
            while n >= len(self.spots):
                n = next(k[0] for k, v in self.added.items() if v == n)
            a, b = self.spots[n]
            head = _TAG.match(data, a).group(0)
            tag = re.sub(rb'\s(?:numFmtId|applyNumberFormat)\s*=\s*(?:"[^"]*"|\'[^\']*\')', b"", head)
            tag = re.sub(rb"^(<[^\s/>]+)", lambda m: m.group(1) + b' numFmtId="%d" applyNumberFormat="1"' % ids[code], tag)
            new_xfs.append(tag + data[a + len(head):b])
        changes = [(self.xfs_end, self.xfs_end, b"".join(new_xfs))]
        if new_formats:
            if self.formats_spot and self.formats_spot[1] != self.formats_spot[2]:
                changes.append((self.formats_spot[1], self.formats_spot[1], b"".join(new_formats)))
            else:
                root = re.search(rb"<(?:\w+:)?styleSheet\b", data).start()
                at = _TAG.match(data, root).end()
                changes.append((self.formats_spot[0], self.formats_spot[2], b"") if self.formats_spot else (at, at, b""))
                changes.append((at, at, b"<%snumFmts>" % prefix + b"".join(new_formats) + b"</%snumFmts>" % prefix))
        data = _splice(data, changes)
        for name in (b"cellXfs", b"numFmts"):  # the counts are optional; a wrong one is worse than none
            data = re.sub(rb"(<(?:\w+:)?" + name + rb"\b[^>]*?)\s+count\s*=\s*(?:\"\d*\"|'\d*')", rb"\1", data, count=1)
        self.package.changed[self.part] = data
        # read the new places, so that a later change starts from the file as it is now
        again = _Styles(self.package, self.part, None)
        self.spots, self.xfs_end, self.formats_spot, self.formats, self.added = again.spots, again.xfs_end, again.formats_spot, again.formats, {}


def _attrs_text(attrs):
    return "".join(f' {k}="{escape(v, {chr(34): "&quot;"})}"' for k, v in attrs.items())


class Table:
    """An Excel file. Rows and columns count from 1."""
    kind = "table"
    MOST_CELLS = 400_000  # more than this is too much for a phone

    def __init__(self, data):
        self.package = Package(data)
        root = dict(self.package.relations("").values())
        self.main = root.get("officeDocument") or "xl/workbook.xml"
        if not self.package.has(self.main):
            raise OfficeError("This doesn't look like an Excel file.")
        self.sheets, self.parts, self.names, self.date1904, self.tables = [], [], {}, False, None
        links = self.package.relations(self.main)
        words, active = [], [0]
        sheet_ids = []

        def start(tag, attrs):
            tag = _local(tag)
            if tag == "sheet":
                rid = next((v for k, v in attrs.items() if _local(k) == "id" and ":" in k), None)
                kind, part = links.get(rid, ("", ""))
                sheet_ids.append(attrs.get("name", ""))
                if kind == "worksheet" and self.package.has(part):
                    self.sheets.append(attrs.get("name", f"Sheet{len(self.sheets) + 1}"))
                    self.parts.append((part, attrs.get("state", "visible") == "visible"))
            elif tag == "workbookPr":
                self.date1904 = attrs.get("date1904", "0") in ("1", "true")
            elif tag == "workbookView":
                active[0] = int(attrs.get("activeTab", 0) or 0)
            elif tag == "definedName":
                words.append([attrs.get("name", "").lower(), attrs.get("localSheetId"), ""])

        def text(t):
            if words and words[-1] is not None and len(words[-1]) == 3:
                words[-1][2] += t

        def end(tag):
            if _local(tag) == "definedName":
                name, local, value = words.pop()
                if value and (local is None or name not in self.names):
                    self.names[name] = value
        _parse(self.package.read(self.main), start, end, text)
        if not self.sheets:
            raise OfficeError("There is no sheet in this Excel file that the app can show.")
        kinds = {k: p for k, p in links.values()}
        self.strings_part = kinds.get("sharedStrings") if self.package.has(kinds.get("sharedStrings", "")) else None
        self.strings = self._read_strings()
        self.new_strings = {}
        self.styles = _Styles(self.package, kinds.get("styles") if self.package.has(kinds.get("styles", "")) else None, kinds.get("theme"))
        self.grids = {}
        self.waiting = set()    # cells to write into the file: (sheet, row, column)
        self.history = []       # for undo
        self.links = None       # which formulas look at which cells
        self.unfinished, self.log = set(), {}
        shown = [i for i, (_p, visible) in enumerate(self.parts) if visible] or [0]
        first = self.sheets.index(sheet_ids[active[0]]) if active[0] < len(sheet_ids) and sheet_ids[active[0]] in self.sheets else shown[0]
        self.current = first if first in shown else shown[0]
        self.shown = shown

    # ---- reading
    def _read_strings(self):
        out, state = [], {"t": False, "skip": 0}
        if not self.strings_part:
            return out

        def start(tag, _attrs):
            tag = _local(tag)
            if tag == "si":
                out.append("")
            elif tag == "rPh":  # how to say it, in Japanese files
                state["skip"] += 1
            elif tag == "t":
                state["t"] = not state["skip"]

        def end(tag):
            tag = _local(tag)
            if tag == "t":
                state["t"] = False
            elif tag == "rPh":
                state["skip"] -= 1

        def text(t):
            if state["t"] and out:
                out[-1] += t
        _parse(self.package.read(self.strings_part), start, end, text)
        return [_unescape(t) for t in out]

    def grid(self, i=None):
        """The sheet with number i (the open one if left out), read when it is first needed."""
        i = self.current if i is None else i
        if i not in self.grids:
            self.grids[i] = g = self._read_sheet(i)
            # Formulas that came without an answer (some programs don't write it) and today's date
            self.unfinished |= {(i, r, c) for r, row in g.rows.items() for c, cell in row.items()
                                if cell.formula and (cell.value is None or "TODAY(" in cell.formula.upper() or "NOW(" in cell.formula.upper())}
        return self.grids[i]

    def open_sheet(self, i=None):
        """The sheet for the screen, with every sum in it worked out."""
        if i is not None:
            self.current = i
        g = self.grid()
        if self.unfinished:
            self.log = {}
            self._work_out((), changed=False)
            self.waiting |= set(self.log)
        return g

    def grid_named(self, name, here):
        if name is None:
            return self.grid(here)
        i = next((i for i, n in enumerate(self.sheets) if n.lower() == name.lower()), None)
        if i is None:
            raise CantWorkOut("another sheet")
        return self.grid(i)

    def _read_sheet(self, i):
        g = Grid(self.sheets[i])
        now = {"r": 0, "c": 0, "cell": None, "v": None, "f": None, "where": None, "si": None}
        strings, rows, count = self.strings, g.rows, 0

        def start(tag, attrs):
            nonlocal count
            tag = _local(tag)
            if tag == "c":
                ref = attrs.get("r")
                if ref:
                    m = _CELL_NAME.match(ref)
                    if not m or not 1 <= int(m.group(2)) <= MAX_ROW:
                        raise OfficeError("This file is damaged and can't be opened.")
                    now["c"], now["r"] = col_number(m.group(1)), int(m.group(2))
                else:
                    now["c"] += 1
                now["cell"], now["v"], now["f"], now["si"], now["t"], now["where"] = Cell(style=int(attrs.get("s", 0))), None, None, None, attrs.get("t", "n"), None
                count += 1
                if count > self.MOST_CELLS:
                    raise OfficeError("This sheet is too big for a phone.")
            elif tag == "row":
                now["r"], now["c"] = int(attrs["r"]) if "r" in attrs else now["r"] + 1, 0
                if attrs.get("hidden") in ("1", "true"):
                    g.hidden_rows.add(now["r"])
            elif now["cell"] is not None:
                if tag == "v" or tag == "t":
                    now["where"] = "v"
                    now["v"] = now["v"] or ""
                elif tag == "f":
                    now["where"], now["f"] = "f", ""
                    kind = attrs.get("t")
                    if kind == "shared":
                        now["si"] = (attrs.get("si"), "ref" in attrs)
                    elif kind == "array" and "ref" in attrs:
                        g.arrays[now["r"], now["c"]] = _area(attrs["ref"])
                    elif kind == "dataTable" and "ref" in attrs:
                        g.arrays[now["r"], now["c"]] = _area(attrs["ref"])
                elif tag == "rPh":
                    now["where"] = "skip"
            elif tag == "col":
                a, b = int(attrs.get("min", 1)), int(attrs.get("max", 1))
                for c in range(a, min(b, a + 300) + 1):
                    if "width" in attrs:
                        g.widths[c] = float(attrs["width"])
                    if attrs.get("hidden") in ("1", "true"):
                        g.hidden_cols.add(c)
            elif tag == "sheetFormatPr":
                g.default_width = float(attrs.get("defaultColWidth") or attrs.get("baseColWidth") or 8.43)
            elif tag == "mergeCell":
                g.merges.append(_area(attrs.get("ref", "A1")))
            elif tag == "filterColumn":
                g.filtered = True
            elif tag == "sheetProtection":
                g.protected = attrs.get("sheet", "0") in ("1", "true")
            elif tag == "pane" and attrs.get("state") in ("frozen", "frozenSplit"):
                g.frozen = (int(float(attrs.get("ySplit", 0))), int(float(attrs.get("xSplit", 0))))
            elif tag == "tablePart":
                g.tables.append(next((v for k, v in attrs.items() if _local(k) == "id"), None))

        def end(tag):
            tag = _local(tag)
            if tag != "c":
                if tag in ("v", "t", "f", "rPh"):
                    now["where"] = None
                return
            cell, v, kind = now["cell"], now["v"], now["t"]
            now["cell"] = None
            if v is not None:
                if kind == "s":
                    n = int(v) if v.strip().isdigit() else -1
                    cell.value = strings[n] if 0 <= n < len(strings) else ""
                elif kind in ("str", "inlineStr"):
                    cell.value = _unescape(v)
                elif kind == "b":
                    cell.value = v.strip() in ("1", "true")
                elif kind == "e":
                    cell.value = Err(v)
                elif kind == "d":
                    try:
                        cell.value = float(date_to_serial(datetime.datetime.fromisoformat(v.replace("Z", "")), self.date1904))
                    except ValueError:
                        cell.value = v
                elif v.strip():
                    try:
                        cell.value = float(v)
                    except ValueError:
                        cell.value = v
            at = (now["r"], now["c"])
            if now["f"] is not None:
                cell.formula = now["f"]
                if now["si"]:
                    n, first = now["si"]
                    if first and now["f"]:
                        g.shared[n] = [at, [at]]
                    elif n in g.shared:
                        (r0, c0), cells = g.shared[n]
                        cells.append(at)
                        cell.formula = move_formula(g.rows[r0][c0].formula, at[0] - r0, at[1] - c0)
                if not cell.formula:
                    cell.formula = None
            rows.setdefault(at[0], {})[at[1]] = cell
            if at[0] > g.max_row:
                g.max_row = at[0]
            if at[1] > g.max_col:
                g.max_col = at[1]

        def text(t):
            if now["where"] == "v":
                now["v"] += t
            elif now["where"] == "f":
                now["f"] += t
        part = self.parts[i][0]
        _parse(self.package.read(part), start, end, text)
        if g.tables and not g.filtered:  # a filter on an Excel table is kept with the table
            g.filtered = any(b"filterColumn" in self.package.read(p) for k, p in self.package.relations(part).values() if k == "table" and self.package.has(p))
        return g

    def _read_tables(self):
        """Excel's named tables: name -> (sheet, area, heading rows, total rows, column names)"""
        self.tables = {}
        for i, (part, _v) in enumerate(self.parts):
            for kind, path in self.package.relations(part).values():
                if kind != "table" or not self.package.has(path):
                    continue
                t = {"cols": []}

                def start(tag, attrs, t=t):
                    if _local(tag) == "table":
                        t.update(attrs)
                    elif _local(tag) == "tableColumn":
                        t["cols"].append(_unescape(attrs.get("name", "")))
                _parse(self.package.read(path), start)
                if t.get("ref"):
                    self.tables[(t.get("displayName") or t.get("name") or "").lower()] = (i, _area(t["ref"]), int(t.get("headerRowCount", 1)), int(t.get("totalsRowCount", 0) or 0), t["cols"])

    def table_area(self, name, spec, sheet, row, col):
        """Sales[Amount] -> (sheet, area); None if there is no such table."""
        if self.tables is None:
            self._read_tables()
        t = self.tables.get(name.lower()) if name else next((t for t in self.tables.values() if t[0] == sheet and t[1][0] <= row <= t[1][2] and t[1][1] <= col <= t[1][3]), None)
        if not t:
            return None
        i, (r1, c1, r2, c2), heads, totals, cols = t
        first, last = r1 + heads, r2 - totals
        if spec:
            inner = spec[1:-1]
            parts = re.findall(r"\[((?:[^\[\]']|'.)*)\]", inner) if "[" in inner else [inner]
            picked = []
            for p in parts:
                p = re.sub(r"'(.)", r"\1", p)
                if p.startswith("@"):
                    p, first, last = p[1:], row, row
                key = p.lower()
                if key == "#this row":
                    first, last = row, row
                elif key == "#all":
                    first, last = r1, r2
                elif key == "#data":
                    pass
                elif key == "#headers":
                    first, last = r1, r1
                elif key == "#totals":
                    first, last = r2, r2
                elif p:
                    n = next((k for k, col in enumerate(cols) if col.lower() == key), None)
                    if n is None:
                        raise _Stop("#REF!")
                    picked.append(n)
            if "@" in inner.split("[")[0]:
                first, last = row, row
            if picked:
                c1, c2 = c1 + min(picked), c1 + max(picked)
        return i, (first, c1, last, c2)

    # ---- working out formulas
    def _areas_of(self, formula, sheet, row, col, deep=0):
        """Every block of cells a formula looks at; None if that can't be told."""
        out = []
        for m in _TOKEN.finditer(formula):
            if m.group("ref"):
                name = _sheet_of(m.group("sheet"))
                i = sheet if name is None else next((i for i, n in enumerate(self.sheets) if n.lower() == name.lower()), None)
                if i is None:
                    return None
                out.append((i, _area(m.group("area"))))
            elif m.group("func") and m.group("func").upper() in ("INDIRECT", "OFFSET"):
                return None  # (another file, on the other hand, doesn't change with this one)
            elif m.group("name") or m.group("own"):
                word = m.group("name") or ""
                if word.upper() in ("TRUE", "FALSE"):
                    continue
                try:
                    area = self.table_area(word, m.group("cols") or m.group("own"), sheet, row, col)
                except _Stop:
                    return None
                if area:
                    out.append(area)
                elif word.lower() in self.names and deep < 5:
                    more = self._areas_of(self.names[word.lower()], sheet, row, col, deep + 1)
                    if more is None:
                        return None
                    out += more
        return out

    def _make_links(self):
        """For every cell: the formulas that look at it."""
        for i in range(len(self.sheets)):
            self.grid(i)
        single, column, wide, unsure = {}, {}, [], []
        for i, g in self.grids.items():
            for r, row in g.rows.items():
                for c, cell in row.items():
                    if not cell.formula:
                        continue
                    me = (i, r, c)
                    areas = self._areas_of(cell.formula, i, r, c)
                    if areas is None:
                        unsure.append(me)
                        continue
                    for s, (r1, c1, r2, c2) in areas:
                        if r1 == r2 and c1 == c2:
                            single.setdefault((s, r1, c1), []).append(me)
                        elif c2 - c1 < 60:
                            for col in range(c1, c2 + 1):
                                column.setdefault((s, col), []).append((r1, r2, me))
                        else:
                            wide.append((s, r1, c1, r2, c2, me))
        self.links = (single, column, wide, unsure)

    def _users_of(self, at):
        single, column, wide, _unsure = self.links
        s, r, c = at
        out = list(single.get(at, ()))
        out += [me for r1, r2, me in column.get((s, c), ()) if r1 <= r <= r2]
        out += [me for s2, r1, c1, r2, c2, me in wide if s2 == s and r1 <= r <= r2 and c1 <= c <= c2]
        return out

    def _set(self, at, cell):
        """Changes a cell and remembers how it was."""
        s, r, c = at
        g = self.grid(s)
        self.log.setdefault(at, g.cell(r, c))
        g.place(r, c, cell)

    def _work_out(self, starts, changed=True):
        """Works out the formulas in `starts` and all that follow from those cells, each after the
        ones it needs. Returns how many have to wait for Excel."""
        while self.links is None or self.unfinished:
            if self.links is None:
                self._make_links()
            starts, self.unfinished = set(starts) | self.unfinished, set()
        self.patience = time.monotonic() + PATIENCE
        waiting = self._one_round(set(starts))
        unsure = set(self.links[3])
        for _n in range(4 if changed and unsure else 0):  # INDIRECT and OFFSET can point anywhere: last, and until they rest
            before = {at: self.grids[at[0]].cell(*at[1:]).value for at in unsure}
            waiting = max(waiting, self._one_round(unsure))
            if before == {at: self.grids[at[0]].cell(*at[1:]).value for at in unsure}:
                break
        return waiting

    def _one_round(self, starts):
        needs, after, todo, seen = {}, {}, list(starts), set(starts)
        while todo:
            at = todo.pop()
            after[at] = users = self._users_of(at)
            for u in users:
                needs[u] = needs.get(u, 0) + 1
                if u not in seen:
                    seen.add(u)
                    todo.append(u)
        ready, waiting = [at for at in seen if not needs.get(at)], 0
        while ready:
            at = ready.pop()
            waiting += self._answer(at, circle=time.monotonic() > self.patience)  # too much for a phone: the rest is left to Excel
            for u in after[at]:
                needs[u] -= 1
                if not needs[u]:
                    ready.append(u)
        for at in seen:  # formulas that go round in a circle
            if needs.get(at):
                waiting += self._answer(at, circle=True)
        return waiting

    def _answer(self, at, circle=False):
        s, r, c = at
        g = self.grids[s]
        cell = g.cell(r, c)
        if cell is None or not cell.formula:
            return 0
        first = g.array_at(r, c)
        try:
            if circle or (first and g.arrays[first] != (r, c, r, c)):
                raise CantWorkOut("circle")
            value, stale = _Work(self, s, r, c).answer(cell.formula), False
        except CantWorkOut:
            value, stale = cell.value, True
        if value != cell.value or type(value) is not type(cell.value) or stale != cell.stale:
            self._set(at, Cell(value, cell.formula, cell.style, stale))
        return int(stale)

    # ---- what the screen asks for
    def look(self, r, c):
        cell = self.grid().cell(r, c)
        return self.styles.look(cell.style if cell else 0)

    def text(self, r, c, sheet=None):
        """What Excel shows in the cell."""
        cell = self.grid(sheet).cell(r, c)
        if cell is None:
            return ""
        if cell.stale:
            return "…"
        return format_value(cell.value, self.styles.look(cell.style).code, self.date1904)

    def typed(self, r, c):
        """What stands in the box when you tap the cell."""
        cell = self.grid().cell(r, c)
        if cell is None:
            return ""
        if cell.formula:
            return "=" + re.sub(r"_xl(?:fn|ws|udf|pm)\.", "", cell.formula)
        v, code = cell.value, self.styles.look(cell.style).code
        if type(v) is float:
            if is_date_format(code) and 0 <= v < 2958466:
                when = serial_to_datetime(v, self.date1904)
                clock = when.strftime("%H:%M" if when.second == 0 else "%H:%M:%S") if v % 1 else ""
                return clock if v < 1 else (when.strftime("%d/%m/%Y ") + clock).strip()
            if "%" in re.sub(r'"[^"]*"|\\.', "", code):
                return general(float(f"{v * 100:.12g}")) + "%"
            return general(v) if abs(v) < 1e15 and len(repr(v)) < 12 else repr(v).removesuffix(".0")
        return format_value(v)

    def is_number(self, r, c):
        cell = self.grid().cell(r, c)
        return cell is not None and type(cell.value) is float

    def waits(self, r, c):
        cell = self.grid().cell(r, c)
        return bool(cell and cell.stale)

    def merged(self, r, c):
        """The merged block this cell belongs to, if any."""
        return next((m for m in self.grid().merges if m[0] <= r <= m[2] and m[1] <= c <= m[3]), None)

    def find(self, words, most=200):
        """[(sheet, row, column)] of the cells that show these words."""
        words, out = words.strip().lower(), []
        plain = words.replace(",", "")
        for i in self.shown:
            g = self.grid(i)
            for r in sorted(g.rows):
                for c in sorted(g.rows[r]):
                    cell = g.rows[r][c]
                    if cell.value is None or cell.stale:
                        continue
                    shown = self.text(r, c, i).lower()
                    if words in shown or (plain and plain in shown.replace(",", "")):
                        out.append((i, r, c))
                        if len(out) >= most:
                            return out
        return out

    # ---- changing
    def _check(self, g, r, c):
        cell = g.cell(r, c)
        if g.protected and self.styles.look(cell.style if cell else 0).locked:
            raise OfficeError("This sheet is locked in Excel. Take the protection off there first.")
        if g.array_at(r, c):
            raise OfficeError("This cell belongs to a formula that fills several cells. Change it in Excel.")
        if r > MAX_ROW or c > MAX_COL:
            raise OfficeError("Excel has no cell there.")

    def _read_formula(self, text):
        """The formula as it is kept in the file, checked for mistakes."""
        text = text.strip()[1:].strip()
        if text.count('"') % 2:
            raise OfficeError("This formula misses a quotation mark (\").")
        words = re.split(r'("(?:[^"]|"")*")', text)
        depth = 0
        for ch in "".join(words[::2]):
            depth += (ch == "(") - (ch == ")")
        if depth > 0:
            text += ")" * depth  # Excel closes them for you as well
        words = re.split(r'("(?:[^"]|"")*")', text)
        if "{" not in text:
            words[::2] = [w.replace(";", ",") for w in words[::2]]
        words[::2] = [w.replace("×", "*").replace("÷", "/").replace("−", "-") for w in words[::2]]
        text = "".join(words)

        def one(m):
            if m.group("func"):
                name = m.group("func").upper()
                return ("_xlfn." if name in _NEW_FUNCTIONS else "") + name + "("
            return m.group(0).upper() if m.group("ref") and not m.group("sheet") else m.group(0)
        text = _TOKEN.sub(one, text)
        try:
            _Parser(text).whole()
        except (CantWorkOut, RecursionError) as ex:
            raise OfficeError("This formula is not complete. Check the brackets and commas.") from ex
        return text

    def put(self, r, c, typed, sheet=None):
        """Writes what was typed into the cell. Returns a note when Excel has to finish some sums, else ''."""
        s = self.current if sheet is None else sheet
        g = self.grid(s)
        for m in g.merges:
            if m[0] <= r <= m[2] and m[1] <= c <= m[3]:
                r, c = m[0], m[1]
        self._check(g, r, c)
        if self._in_table_frame(s, r, c):
            raise OfficeError("This is the heading or total of a table that Excel keeps an eye on. Change it in Excel.")
        old = g.cell(r, c)
        style = old.style if old else self._style_nearby(g, r, c)
        if typed.lstrip().startswith("=") and len(typed.strip()) > 1:
            formula = self._read_formula(typed)
            if old and old.formula and formula == old.formula:
                return ""
            new = Cell(None, formula, style)
        else:
            if len(typed) > 32767:
                raise OfficeError("Excel can't keep more than 32,767 letters in one cell.")
            value, code = read_typed(typed.replace("\r\n", "\n"), self.styles.look(style).code)
            if old and not old.formula and type(value) is type(old.value) and value == old.value:
                return ""
            if old and isinstance(old.value, str) and not old.formula and typed == old.value:
                return ""
            now = self.styles.look(style).code
            if type(value) is float and self.date1904 and code and is_date_format(code):
                value -= 1462
            if code and (now == "General" or is_date_format(code) != is_date_format(now)):
                style = self.styles.with_format(style, code)
            new = Cell(value, None, style)
            if value is None and not style:
                new = None
        self.log = {}
        if (old and old.formula) or (new and new.formula):
            self.links = None
        self._set((s, r, c), new)
        try:
            wait = self._work_out({(s, r, c)})
        except BaseException:
            self._go_back(self.log)
            raise
        self._remember({"cells": self.log})
        if new and new.formula and g.cell(r, c).stale:
            unknown = next((m.group("func") for m in _TOKEN.finditer(formula) if m.group("func") and m.group("func").upper().removeprefix("_XLFN.") not in _FUNCTIONS
                            and m.group("func").upper() not in _SPECIAL), None)
            if unknown:
                return f"The app doesn't know {unknown}. If the name is right, Excel will work it out when you open the file there."
        return "Excel will finish the sums marked … when you open the file there." if wait else ""

    def _style_nearby(self, g, r, c):
        """A new cell looks like the one above it, when that one is part of the same list."""
        above, over = g.cell(r - 1, c), g.cell(r - 2, c)
        if above and over and above.style == over.style and (above.value is not None or above.formula):
            return above.style
        return 0

    def _remember(self, step):
        self.waiting |= set(step["cells"])
        self.history.append(step)
        del self.history[:-60]

    def _go_back(self, cells):
        for (s, r, c), cell in cells.items():
            self.grid(s).place(r, c, cell)
        self.links = None

    @property
    def can_undo(self):
        return bool(self.history)

    def undo(self):
        """Takes the last change back. Returns the sheet it was on."""
        if not self.history:
            return None
        step = self.history.pop()
        if "cells" in step:
            self._go_back(step["cells"])
            self.waiting |= set(step["cells"])
            return min(step["cells"])[0] if step["cells"] else self.current
        self.package.changed = step["parts"]
        self.waiting = set()
        self._forget()
        return step["sheet"]

    def _forget(self):
        """Read everything again from the file as it is now."""
        self.grids, self.links, self.tables, self.new_strings, self.unfinished = {}, None, None, {}, set()
        self.strings = self._read_strings()
        links = {k: p for k, p in self.package.relations(self.main).values()}
        self.styles = _Styles(self.package, self.styles.part, links.get("theme"))
        words = []

        def start(tag, attrs):
            if _local(tag) == "definedName":
                words.append([attrs.get("name", "").lower(), ""])

        def text(t):
            if words:
                words[-1][1] += t

        def end(tag):
            if _local(tag) == "definedName":
                name, value = words.pop()
                self.names[name] = value
        _parse(self.package.read(self.main), start, end, text)

    # ---- rows
    def new_entry(self):
        """Where the next line of the list goes: under the last one, and above the total if there is one.
        Room is made when needed. Returns the row."""
        total = self.total_row()
        if not total:
            return self.add_row()
        g = self.grid()
        areas = [a for c, cell in g.rows[total].items() if cell.formula for s, a in self._areas_of(cell.formula, self.current, total, c) or () if s == self.current and a[0] < a[2] < total]
        first, last = min(a[0] for a in areas), max(a[2] for a in areas)
        filled = max((r for r in range(first, last + 1) if any(x.value is not None and not x.formula for x in g.rows.get(r, {}).values())), default=first - 1)
        if filled < last:
            return filled + 1  # there is still an empty line in the list
        self.insert_row(last + 1, True)
        return last + 1

    def add_row(self):
        """A new row under the last one, with the same look and the same kind of sums. Returns its number."""
        g = self.grid()
        last = g.last_row()
        if last == 0:
            return 1
        r = last + 1
        above = g.rows[last]
        self._check(g, r, min(above))
        grown = self._grow_table(last)
        self.log, g = {}, self.grid()
        fresh = set()
        for c, cell in sorted(g.rows[last].items()):
            if g.array_at(r, c) or g.array_at(last, c):
                continue
            formula = move_formula(cell.formula, 1, 0) if cell.formula and self._leans_on_row(cell.formula, last) else None
            there = g.cell(r, c)
            style = there.style if there and there.style else cell.style
            if formula or style and not there:
                self._set((self.current, r, c), Cell(None, formula, style))
                if formula:
                    fresh.add((self.current, r, c))
        if fresh:
            self.links = None
            self._work_out(fresh)
        if grown is not None:
            self.waiting |= set(self.log)
            self.history.append({"parts": grown, "sheet": self.current})
        elif self.log:
            self._remember({"cells": self.log})
        return r

    def _grow_table(self, last):
        """When the last row closes an Excel table, the new row belongs to the table too. Returns how the file was before."""
        part = self.parts[self.current][0]
        for kind, path in self.package.relations(part).values():
            if kind != "table" or not self.package.has(path):
                continue
            data = self.package.read(path)
            root = re.search(rb"<(?:\w+:)?table\b[^>]*>", data).group(0)
            r1, c1, r2, c2 = _area(re.search(rb'\sref="([^"]+)"', root).group(1).decode())
            if r2 == last and not re.search(rb'\stotalsRowCount="[1-9]', root):
                self._write()
                before = dict(self.package.changed)
                old, new = f"{cell_name(r1, c1)}:{cell_name(r2, c2)}".encode(), f"{cell_name(r1, c1)}:{cell_name(r2 + 1, c2)}".encode()
                self.package.changed[path] = data.replace(b'ref="' + old + b'"', b'ref="' + new + b'"')
                self._forget()
                return before
        return None

    def _in_table_frame(self, s, r, c):
        """Headings and total rows of Excel's own tables: Excel wants to change those itself."""
        if self.tables is None:
            self._read_tables()
        return any(i == s and c1 <= c <= c2 and (r1 <= r < r1 + heads or r2 - totals < r <= r2)
                   for i, (r1, c1, r2, c2), heads, totals, _cols in self.tables.values())

    def _leans_on_row(self, formula, r):
        """=B7*C7 in row 7 goes along to the next row; =SUM(B2:B6) is a total and doesn't."""
        rows = [_area(m.group("area")) for m in _TOKEN.finditer(formula) if m.group("ref") and not m.group("sheet")]
        return any(r1 == r2 == r for r1, _c, r2, _d in rows)

    def total_row(self):
        """The number of the first row that adds up the list above it, or 0. (With several lists: the last one.)"""
        g, best = self.grid(), (0, 0)
        for r in sorted(g.rows, reverse=True):
            for c, cell in g.rows[r].items():
                if cell.formula and not self._leans_on_row(cell.formula, r):
                    for s, a in self._areas_of(cell.formula, self.current, r, c) or ():
                        if s == self.current and a[1] <= c + 1 and a[0] < a[2] and r - 4 <= a[2] < r and (a[2], -r) > (best[0], -best[1]):
                            best = (a[2], r)
        return best[1]

    def why_not_rows(self):
        """Why rows can't be put in or taken out on this sheet; '' when they can."""
        g = self.grid()
        kinds = {k for k, _p in self.package.relations(self.parts[self.current][0]).values()}
        if g.protected:
            return "This sheet is locked in Excel. Take the protection off there first."
        if kinds & {"pivotTable", "slicer", "queryTable", "timeline", "threadedComment"} or g.arrays:
            return "This sheet has parts that only Excel can move. Put the row in with Excel."
        return ""

    def insert_row(self, at, entry=None):
        """Puts an empty row in at `at`; everything from there on moves down one.
        entry: it is a new line of the list above, so all that covers the list covers this line too."""
        self._move_rows(at, 1, at == self.total_row() if entry is None else entry)

    def delete_row(self, at):
        self._move_rows(at, -1)

    def _move_rows(self, at, by, entry=False):
        why = self.why_not_rows()
        if why:
            raise OfficeError(why)
        s = self.current
        for i in range(len(self.sheets)):
            self.grid(i)
        if self.grid().max_row + by > MAX_ROW:
            raise OfficeError("This sheet is full.")
        self._write()
        before = dict(self.package.changed)
        pattern = self._pattern_for(at) if by > 0 else {}
        try:
            self._shift_everything(s, at, by, pattern, entry)
            self._forget()
            self.log = {}
            for i in range(len(self.sheets)):
                self.grid(i)
            again = set()
            for c, cell in pattern.items():
                if cell.formula:  # =B7*C7 goes along into the new row
                    self._set((s, at, c), Cell(None, cell.formula, cell.style))
                    again.add((s, at, c))
            for i, grid in self.grids.items():  # sums that lost a row or took one in
                for r, row in grid.rows.items():
                    for c, cell in row.items():
                        if cell.formula and any(k == s and a[0] <= at <= a[2] for k, a in self._areas_of(cell.formula, i, r, c) or ()):
                            again.add((i, r, c))
            self._work_out(again)
            self.waiting |= set(self.log)
        except BaseException:
            self.package.changed = before
            self._forget()
            self.waiting = set()
            raise
        self.history.append({"parts": before, "sheet": s})
        del self.history[:-60]

    def _pattern_for(self, at):
        """What a new row at `at` takes over: {column: Cell} with the looks, and sums like =B7*C7."""
        g = self.grid()
        above, under = g.rows.get(at - 1, {}), g.rows.get(at, {})

        def heading(row):
            return any(self.styles.look(x.style).bold for x in row.values() if x.value is not None)
        source, r = (under, at) if under and (not above or heading(above) and not heading(under)) else (above, at - 1)
        out = {}
        for c, cell in source.items():
            formula = move_formula(cell.formula, at - r, 0) if cell.formula and self._leans_on_row(cell.formula, r) else None
            if formula or cell.style:
                out[c] = Cell(None, formula, cell.style)
        return out

    def _shift_everything(self, s, at, by, pattern, entry):
        """Moves all that points at rows of this sheet: cells, sums on every sheet, merged cells, tables, charts, names."""
        package, name = self.package, self.sheets[s]

        def shifted(formula, on_sheet, row=0):
            def change(sheet, area):
                if (sheet if sheet is not None else on_sheet).lower() != name.lower():
                    return area
                # A total under the list takes the new row in.
                return shift_area(area, at, by, entry or by > 0 and row >= at and on_sheet == name)
            return _change_refs(formula, change)

        def shifted_list(text, merged=False):
            areas = [shift_area(a, at, by, entry and not merged) for a in text.split()]
            return " ".join(a for a in areas if a and not (merged and _area(a)[:2] == _area(a)[2:]))
        inside = _xml_text(name.replace("'", "''")).encode().lower()
        for i, (part, _visible) in enumerate(self.parts):
            data = package.read(part)
            if i == s or inside in data.lower():
                new = self._shift_sheet(data, self.grids[i], i == s, at, by, pattern, shifted, shifted_list)
                if new != data:
                    package.changed[part] = new
        self._shift_neighbours(self.parts[s][0], at, by)
        # names such as the print area, and charts anywhere in the file
        for path, tag in [(self.main, b"definedName")] + [(n, b"f") for n in package.names if re.search(r"/charts?/[^/]*\.xml$", n)]:
            data = package.read(path)
            new = re.sub(rb"(<((?:\w+:)?)" + tag + rb"\b[^>/]*>)([^<]*)(</\2" + tag + rb">)",
                         lambda m: m.group(1) + _xml_text(shifted(_plain_xml(m.group(3)), "")).encode() + m.group(4), data)
            if new != data:
                package.changed[path] = new

    def _shift_sheet(self, data, grid, mine, at, by, pattern, shifted, shifted_list):
        changes, walker = [], _Walker(data)
        now = {"row": 0, "col": 0, "data": False, "drop": False, "formula": None, "text": "", "placed": by < 0 or not mine, "gone": set()}

        def new_row(prefix):
            cells = "".join(f'<{prefix}c r="{cell_name(at, c)}" s="{cell.style}"/>' for c, cell in sorted(pattern.items()) if cell.style)
            now["placed"] = True
            return f'<{prefix}row r="{at}">{cells}</{prefix}row>'.encode()

        def new_tag(pos, name, attrs):
            changes.append((pos, walker.tag_end(pos), self._tag(data, pos, name, attrs)))

        def start(name, attrs, pos):
            tag = _local(name)
            prefix = name[:-len(tag)]
            if tag == "sheetData":
                now["data"] = True
            elif now["data"]:
                if tag == "row":
                    now["row"], now["col"] = int(attrs["r"]) if "r" in attrs else now["row"] + 1, 0
                    if not mine or now["row"] < at:
                        return
                    now["drop"] = by < 0 and now["row"] < at - by
                    if not now["drop"]:
                        if not now["placed"]:
                            changes.append((pos, pos, new_row(prefix)))
                        attrs["r"] = str(now["row"] + by)
                        new_tag(pos, name, attrs)
                elif tag == "c":
                    now["col"] = col_number(_CELL_NAME.match(attrs["r"]).group(1)) if "r" in attrs else now["col"] + 1
                    if mine and "r" in attrs and now["row"] >= at and not now["drop"]:
                        attrs["r"] = cell_name(now["row"] + by, now["col"])
                        new_tag(pos, name, attrs)
                elif tag == "f":
                    now["formula"] = attrs
            elif tag in ("formula", "formula1", "formula2", "f", "sqref"):
                now["formula"], now["text"] = attrs, ""
            elif mine:
                for key in ("ref", "sqref"):
                    if attrs.get(key):
                        new = shifted_list(attrs[key], tag == "mergeCell")
                        if not new:
                            now["gone"].add(pos)
                        elif new != attrs[key]:
                            attrs[key] = new
                            new_tag(pos, name, attrs)
                if tag == "brk" and attrs.get("id", "").isdigit() and int(attrs["id"]) >= at and attrs.get("max") == "16383":
                    attrs["id"] = str(int(attrs["id"]) + by)
                    new_tag(pos, name, attrs)

        def end(name, pos, inner, finish):
            tag = _local(name)
            prefix = name[:-len(tag)]
            if tag == "sheetData":
                now["data"] = False
            elif now["data"]:
                if tag == "row" and now["drop"]:
                    now["drop"] = False
                    now["gone"].add(pos)
                if tag == "f" and now["formula"] is not None:
                    attrs, now["formula"] = now["formula"], None
                    cell = grid.cell(now["row"], now["col"])
                    if cell is None or not cell.formula or attrs.get("t") in ("array", "dataTable"):
                        return
                    new = shifted(cell.formula, grid.name, now["row"])
                    if new != cell.formula or attrs.get("t") == "shared":  # formulas that were shared stand on their own from now on
                        changes.append((pos, finish, f"<{prefix}f>{_xml_text(new)}</{prefix}f>".encode()))
            elif tag in ("formula", "formula1", "formula2", "f", "sqref") and now["formula"] is not None:
                old, now["formula"] = now["text"], None
                new = (shifted_list(old) if mine else old) if tag == "sqref" else shifted(old, grid.name)
                if new != old and new:
                    changes.append((walker.tag_end(pos), inner, _xml_text(new).encode()))
            if pos in now["gone"]:
                now["gone"].discard(pos)
                changes[:] = [ch for ch in changes if not (pos <= ch[0] and ch[1] <= finish)]
                changes.append((pos, finish, b""))

        def text(t):
            if now["formula"] is not None and not now["data"]:
                now["text"] += t
        walker.run(start, end, text)
        data = _splice(data, changes)
        for box in (b"mergeCells", b"hyperlinks", b"dataValidations"):  # Excel doesn't accept these empty, or with a wrong count
            data = re.sub(rb"<((?:\w+:)?)" + box + rb"\b[^>]*>\s*</\1" + box + rb">", b"", data)
            data = re.sub(rb"(<(?:\w+:)?" + box + rb"\b[^>]*?)\s+count\s*=\s*\"\d*\"", rb"\1", data, count=1)
        return data

    def _shift_neighbours(self, part, at, by):
        """Tables, notes and pictures that belong to the sheet."""
        def move(n):  # rows of pictures and notes count from 0
            return max(at - 1, n + by) if n >= at - 1 else n
        for kind, path in self.package.relations(part).values():
            if not self.package.has(path):
                continue
            data = new = self.package.read(path)
            if kind == "table":
                root = re.search(rb"<(?:\w+:)?table\b[^>]*>", data).group(0)
                r1, _c, r2, _d = _area(re.search(rb'\sref="([^"]+)"', root).group(1).decode())
                totals = re.search(rb'\stotalsRowCount="[1-9]', root) is not None
                if by < 0 and r1 <= at <= r2 and (at == r1 or r2 - r1 < 2 + totals or totals and at == r2):
                    raise OfficeError("This row belongs to a table that Excel keeps an eye on. Take it out with Excel.")

                def one(m):
                    grow = by > 0 and totals and m.group(1).endswith(b"autoFilter")
                    return m.group(1) + m.group(2) + shift_area(m.group(3).decode(), at, by, grow).encode() + b'"'
                new = re.sub(rb'(<(?:\w+:)?(?:table|autoFilter|sortState|sortCondition))(\b[^>]*?\sref=")([^"]+)"', one, data)
            elif kind == "comments":
                if by < 0 and re.search(rb'\sref="[A-Z]+%d"' % at, data):
                    raise OfficeError("This row has a note on it. Take the row out with Excel.")
                new = re.sub(rb'(<(?:\w+:)?comment\b[^>]*?\sref=")([^"]+)"', lambda m: m.group(1) + (shift_area(m.group(2).decode(), at, by) or m.group(2).decode()).encode() + b'"', data)
            elif kind == "vmlDrawing":
                new = re.sub(rb"(<x:Row>)(\d+)(</x:Row>)", lambda m: m.group(1) + str(move(int(m.group(2)))).encode() + m.group(3), data)
            elif kind == "drawing":
                new = re.sub(rb"(<((?:\w+:)?)row>)(\d+)(</\2row>)", lambda m: m.group(1) + str(move(int(m.group(3)))).encode() + m.group(4), data)
            if new != data:
                self.package.changed[path] = new

    def _tag(self, data, pos, tag, attrs):
        closed = _TAG.match(data, pos).group(0).endswith(b"/>")
        return f"<{tag}{_attrs_text(attrs)}{'/' if closed else ''}>".encode("utf-8")

    # ---- writing
    def _cell_xml(self, prefix, r, c, cell, old_attrs, g):
        if cell is None:
            return b""
        attrs = {"r": cell_name(r, c)}
        if cell.style:
            attrs["s"] = str(cell.style)
        v, kind, inside = cell.value, None, ""
        if isinstance(v, bool):
            kind, v = "b", "1" if v else "0"
        elif isinstance(v, Err):
            kind, v = "e", str(v)
        elif type(v) is float:
            v = str(int(v)) if v == int(v) and abs(v) < 1e15 else repr(v)
        elif isinstance(v, str):
            text = _BAD_XML.sub(lambda m: f"_x{ord(m.group(0)):04X}_", _CODED.sub(lambda m: "_x005F" + m.group(0), v))
            if cell.formula:
                kind, v = "str", text
            elif self.strings_part:
                if text not in self.new_strings:
                    self.new_strings[text] = len(self.strings) + len(self.new_strings)
                kind, v = "s", str(self.new_strings[text])
            else:
                kind, v = "inlineStr", None
                inside = f'<{prefix}is><{prefix}t xml:space="preserve">{_xml_text(text)}</{prefix}t></{prefix}is>'
        if cell.formula:
            area = g.arrays.get((r, c))
            if area:
                for key in ("cm", "vm"):
                    if key in old_attrs:
                        attrs[key] = old_attrs[key]
                ref = cell_name(area[0], area[1]) + (":" + cell_name(area[2], area[3]) if area[:2] != area[2:] else "")
                inside = f'<{prefix}f t="array" ref="{ref}">{_xml_text(cell.formula)}</{prefix}f>'
            else:
                inside = f"<{prefix}f>{_xml_text(cell.formula)}</{prefix}f>"
            if cell.stale:
                kind, v = None, None
        if kind:
            attrs["t"] = kind
        if v is not None:
            inside += f"<{prefix}v>{_xml_text(v)}</{prefix}v>"
        head = f"<{prefix}c{_attrs_text(attrs)}"
        return (head + ("/>" if not inside else f">{inside}</{prefix}c>")).encode("utf-8")

    def _write_sheet(self, i, spots):
        """Puts the changed cells of one sheet into its XML."""
        g, part = self.grids[i], self.parts[i][0]
        for (r0, c0), cells in g.shared.values():
            if (r0, c0) in spots:  # the others in this group leaned on it
                spots |= {at for at in cells if g.cell(*at) is not None}
        by_row = {}
        for r, c in spots:
            by_row.setdefault(r, []).append(c)
        data = self.package.read(part)
        walker, changes = _Walker(data), []
        left = sorted(by_row)
        state = {"row": 0, "col": 0, "todo": None, "prefix": "", "attrs": None}

        def cells_xml(r, columns):
            return b"".join(self._cell_xml(state["prefix"], r, c, g.cell(r, c), {}, g) for c in columns)

        def rows_before(limit):
            out = b""
            while left and (limit is None or left[0] < limit):
                r = left.pop(0)
                inside = cells_xml(r, sorted(by_row[r]))
                if inside:
                    out += f'<{state["prefix"]}row r="{r}">'.encode() + inside + f'</{state["prefix"]}row>'.encode()
            return out

        def start(tag, attrs, pos):
            prefix, tag = tag[:-len(_local(tag))], _local(tag)
            if tag == "row":
                state["prefix"] = prefix
                state["row"], state["col"] = int(attrs["r"]) if "r" in attrs else state["row"] + 1, 0
                r = state["row"]
                if left and left[0] < r:
                    changes.append((pos, pos, rows_before(r)))
                state["todo"] = None
                if left and left[0] == r:
                    state["todo"] = sorted(by_row[left.pop(0)])
                    if "spans" in attrs:
                        attrs.pop("spans")
                        changes.append((pos, walker.tag_end(pos), self._tag(data, pos, prefix + tag, attrs)))
            elif tag == "c" and state["row"]:
                state["col"] = col_number(_CELL_NAME.match(attrs["r"]).group(1)) if "r" in attrs else state["col"] + 1
                if state["todo"]:
                    first = [c for c in state["todo"] if c < state["col"]]
                    if first:
                        changes.append((pos, pos, cells_xml(state["row"], first)))
                        state["todo"] = [c for c in state["todo"] if c >= state["col"]]
                state["attrs"] = attrs
            elif tag == "sheetData":
                state["prefix"] = prefix

        def end(tag, pos, inner, finish):
            name, tag = tag, _local(tag)
            if tag == "c" and state["todo"] and state["todo"][0] == state["col"]:
                state["todo"].pop(0)
                r, c = state["row"], state["col"]
                changes.append((pos, finish, self._cell_xml(state["prefix"], r, c, g.cell(r, c), state["attrs"], g)))
            elif tag == "row" and state["todo"]:
                new = cells_xml(state["row"], state["todo"])
                state["todo"] = None
                if inner == finish:  # <row .../> becomes <row ...>cells</row>
                    changes[:] = [ch for ch in changes if ch[0] != pos or ch[1] == pos]
                    head = re.sub(rb"\s+spans=\"[^\"]*\"", b"", data[pos:finish])[:-2].rstrip()
                    changes.append((pos, finish, head + b">" + new + f"</{name}>".encode()))
                else:
                    changes.append((inner, inner, new))
            elif tag == "sheetData" and left:
                new = rows_before(None)
                if inner == finish:
                    changes.append((pos, finish, f"<{name}>".encode() + new + f"</{name}>".encode()))
                else:
                    changes.append((inner, inner, new))
        walker.run(start, end)
        data = _splice(data, changes)
        used_r, used_c = max(g.last_row(), 1), max(g.last_col(), 1)

        def wider(m):
            r1, c1, r2, c2 = _area(m.group(2).decode())
            new = (min(r1, *by_row), min(c1, *(c for cs in by_row.values() for c in cs)), max(r2, used_r), max(c2, used_c))
            ref = cell_name(new[0], new[1]) + (":" + cell_name(new[2], new[3]) if new[:2] != new[2:] else "")
            return m.group(1) + ref.encode() + m.group(3)
        data = re.sub(rb'(<(?:\w+:)?dimension\b[^>]*?\sref=")([A-Za-z]+\d+(?::[A-Za-z]+\d+)?)(")', wider, data, count=1)
        self.package.changed[part] = data
        for spot in list(g.shared):
            if tuple(g.shared[spot][0]) in spots:
                del g.shared[spot]

    def _write(self):
        """Everything that was changed goes into the parts of the file."""
        if not self.waiting:
            return
        self.styles.write()
        by_sheet = {}
        for s, r, c in self.waiting:
            by_sheet.setdefault(s, set()).add((r, c))
        for i, spots in by_sheet.items():
            self._write_sheet(i, spots)
        self.waiting = set()
        if self.new_strings:
            data = self.package.read(self.strings_part)
            root = re.search(rb"<((?:\w+:)?)sst\b[^>]*>", data)
            prefix = root.group(1).decode()
            new = "".join(f'<{prefix}si><{prefix}t xml:space="preserve">{_xml_text(t)}</{prefix}t></{prefix}si>' for t in self.new_strings).encode("utf-8")
            if root.group(0).endswith(b"/>"):  # <sst .../>: not a single word in it yet
                data = data[:root.start()] + root.group(0)[:-2].rstrip() + b">" + new + f"</{prefix}sst>".encode()
            else:
                end = data.rindex(f"</{prefix}sst".encode())
                data = data[:end] + new + data[end:]
            data = re.sub(rb"(<(?:\w+:)?sst\b[^>]*?)\s+(?:uniqueCount|count)\s*=\s*\"\d*\"", rb"\1", data, count=1)
            data = re.sub(rb"(<(?:\w+:)?sst\b[^>]*?)\s+(?:uniqueCount|count)\s*=\s*\"\d*\"", rb"\1", data, count=1)
            self.package.changed[self.strings_part] = data
            self.strings += [_unescape(t) for t in self.new_strings]
            self.new_strings = {}

    def save(self):
        """The whole file with your changes, ready to be written or shared."""
        self._write()
        if self.package.changed:
            self._let_excel_check()
        return self.package.save()

    def _let_excel_check(self):
        """Excel keeps a list of the formulas (calcChain); it makes a new one when it is not there."""
        package = self.package
        links = package.relations(self.main)
        chain = next((part for kind, part in links.values() if kind == "calcChain"), None)
        if chain:
            folder, base = posixpath.split(self.main)
            rels = posixpath.join(folder, "_rels", base + ".rels")
            package.changed[rels] = re.sub(rb"<(?:\w+:)?Relationship\b[^>]*?/calcChain\"[^>]*?/>", b"", package.read(rels))
            package.changed["[Content_Types].xml"] = re.sub(rb"<(?:\w+:)?Override\b[^>]*?PartName=\"/?" + re.escape(chain.encode()) + rb"\"[^>]*?/>", b"", package.read("[Content_Types].xml"))
            package.changed[chain] = None
        if not any(cell.formula for g in self.grids.values() for row in g.rows.values() for cell in row.values()):
            return
        data = package.read(self.main)
        m = re.search(rb"<((?:\w+:)?)calcPr\b[^>]*>", data)
        if m:
            tag = re.sub(rb"\s+fullCalcOnLoad\s*=\s*\"[^\"]*\"", b"", m.group(0))
            cut = -2 if tag.endswith(b"/>") else -1
            data = data[:m.start()] + tag[:cut].rstrip() + b' fullCalcOnLoad="1"' + tag[cut:] + data[m.end():]
        else:
            after = max((x.end() for name in (rb"sheets", rb"functionGroups", rb"externalReferences", rb"definedNames")
                         for x in re.finditer(rb"</(?:\w+:)?" + name + rb"\s*>", data)), default=0)
            if after:
                prefix = re.search(rb"<((?:\w+:)?)sheets\b", data).group(1)
                data = data[:after] + b"<" + prefix + b'calcPr calcId="0" fullCalcOnLoad="1"/>' + data[after:]
        package.changed[self.main] = data


def _plain_xml(data):
    """The text inside a tag, with &amp; and friends as ordinary signs."""
    from xml.sax.saxutils import unescape
    return unescape(data.decode("utf-8"), {"&quot;": '"', "&apos;": "'"})


# ---------------------------------------------------------------------------
# TABLES: CSV
# ---------------------------------------------------------------------------
class CsvTable(Table):
    """A plain table (.csv). It has no looks and no formulas, only words and numbers."""

    def __init__(self, data):  # not Table's own start: there is no zip here
        try:
            self.text_kind = "utf-8-sig" if data.startswith(b"\xef\xbb\xbf") else "utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8"
            words = data.decode(self.text_kind)
        except UnicodeDecodeError:
            self.text_kind = "cp1252"
            words = data.decode("cp1252", "replace")
        self.line = "\r\n" if "\r\n" in words else "\n"
        top = "\n".join(line for line in words.splitlines()[:20])
        self.comma = max((",", ";", "\t", "|"), key=lambda ch: (top.count(ch), ch == ","))
        if words[:4].lower() == "sep=" and "\n" in words:  # Excel's own way to name the sign
            self.comma = words[4]
        csv.field_size_limit(10_000_000)
        try:
            rows = list(csv.reader(io.StringIO(words, newline=""), delimiter=self.comma))
        except csv.Error as ex:
            raise OfficeError("This table can't be read. It may be damaged.") from ex
        if sum(map(len, rows)) > self.MOST_CELLS:
            raise OfficeError("This file is too big for a phone.")
        g = Grid("Table")
        for r, row in enumerate(rows, 1):
            for c, v in enumerate(row, 1):
                if v != "":
                    g.place(r, c, Cell(v))
        self.sheets, self.shown, self.current, self.grids = ["Table"], [0], 0, {0: g}
        self.history, self.waiting, self.log = [], set(), {}
        self.width = [len(row) for row in rows]
        self.plain = Look()

    def open_sheet(self, i=None):
        return self.grids[0]

    def grid(self, i=None):
        return self.grids[0]

    def look(self, r, c):
        return self.plain

    def text(self, r, c, sheet=None):
        cell = self.grids[0].cell(r, c)
        return cell.value if cell else ""

    typed = text

    def is_number(self, r, c):
        cell = self.grids[0].cell(r, c)
        return bool(cell and re.match(rf"\s*[-+(]?\s*(?:[₦$£€]|{re.escape(countries.money().sign)})?\s*-?[\d,]*\.?\d+\)?\s*%?\s*$", cell.value) and not re.match(r"0\d", cell.value))

    def total_row(self):
        return 0

    def why_not_rows(self):
        return ""

    def put(self, r, c, typed, sheet=None):
        old = self.grids[0].cell(r, c)
        if typed != (old.value if old else ""):
            self.log = {}
            self._set((0, r, c), Cell(typed) if typed else None)
            self._remember({"cells": self.log})
        return ""

    def _go_back(self, cells):
        for (_s, r, c), cell in cells.items():
            self.grids[0].place(r, c, cell)

    def add_row(self):
        return self.grids[0].last_row() + 1

    new_entry = add_row

    def _move_rows(self, at, by, entry=False):
        g, self.log = self.grids[0], {}
        last = g.last_row()
        for r in range(last + 1, at, -1) if by > 0 else range(at, last + 1):
            for c in set(g.rows.get(r, {})) | set(g.rows.get(r - by, {})):
                source = g.cell(r - by, c)
                self._set((0, r, c), Cell(source.value) if source else None)
        if by > 0:
            for c in list(g.rows.get(at, {})):
                self._set((0, at, c), None)
        if self.log:
            self._remember({"cells": self.log})

    def save(self):
        g, out = self.grids[0], io.StringIO(newline="")
        writer = csv.writer(out, delimiter=self.comma, lineterminator=self.line)
        for r in range(1, g.last_row() + 1):
            row = g.rows.get(r, {})
            width = max(max(row, default=0), self.width[r - 1] if r <= len(self.width) else 0)
            writer.writerow([row[c].value if c in row else "" for c in range(1, width + 1)])
        return out.getvalue().encode(self.text_kind, "replace")


# ---------------------------------------------------------------------------
# PAPERS: WORD AND POWERPOINT
# ---------------------------------------------------------------------------
class Run:
    """Some words that look the same."""
    __slots__ = ("start", "end", "props", "bold", "italic", "under", "strike", "ink", "size", "mark", "style", "hidden", "field")

    def __init__(self, start=0):
        self.start, self.end, self.props = start, start, None  # places in the file
        self.bold = self.italic = self.under = self.strike = self.ink = self.size = self.mark = self.style = None
        self.hidden = self.field = False


class Piece:
    """A bit of text: 'text' (can be changed letter by letter), or 'sign' (a tab or a line break, as a whole)."""
    __slots__ = ("kind", "start", "end", "text", "run")

    def __init__(self, kind, start, end, text, run):
        self.kind, self.start, self.end, self.text, self.run = kind, start, end, text, run


class Para:
    """One paragraph. Its places are bytes in its part of the file."""
    __slots__ = ("part", "n", "start", "inner", "inner_end", "end", "props", "mark", "end_props", "pieces", "style", "num", "level", "align", "bullet",
                 "pictures", "images", "section", "page_break", "title", "label", "home", "nested", "field")

    def __init__(self, part, n, start, inner):
        self.part, self.n, self.start, self.inner = part, n, start, inner
        self.inner_end = self.end = inner
        self.props = self.mark = self.end_props = None
        self.pieces, self.style, self.num, self.level, self.align, self.bullet = [], None, None, 0, None, None
        self.pictures, self.section, self.page_break, self.title, self.label = 0, False, False, False, ""
        self.images = []  # the pictures that can be shown: (part of the file, width, height), in EMU (9,525 to a pixel) or 0
        self.home, self.nested, self.field = None, False, 0  # where it stands, in or around a text box, and open fields (a list of contents...)

    @property
    def text(self):
        return "".join(p.text for p in self.pieces)


class Block:
    """What is shown one under the other: 'text' (one paragraph), 'table' (rows of cells of paragraphs),
    'picture' (on a slide) or 'head' (a line of our own)."""
    __slots__ = ("kind", "para", "rows", "widths", "title", "image")

    def __init__(self, kind, para=None, rows=None, widths=None, title="", image=None):
        self.kind, self.para, self.rows, self.widths, self.title, self.image = kind, para, rows, widths, title, image


def _emu(style):
    """The size of an old drawing: 'width:120pt;height:1in'."""
    out = []
    for side in ("width", "height"):
        m = re.search(r"(?:^|;)\s*" + side + r":\s*([\d.]+)(pt|in|cm|mm|px)?", style)
        out.append(int(float(m.group(1)) * {"in": 914400, "cm": 360000, "mm": 36000, "px": 9525}.get(m.group(2), 12700)) if m else 0)
    return tuple(out)


_WORD_SPACE = ("http://schemas.openxmlformats.org/wordprocessingml/2006/main", "http://purl.oclc.org/ooxml/wordprocessingml/main")
_DRAW_SPACE = ("http://schemas.openxmlformats.org/drawingml/2006/main", "http://purl.oclc.org/ooxml/drawingml/main")


def _on(attrs, key):
    return attrs.get(key, "1") not in ("0", "false", "off", "none")


_MARKERS = {"yellow": "#FFF176", "green": "#A5E887", "cyan": "#80E5F2", "magenta": "#F7A6E9", "red": "#FF9E94", "blue": "#9DBBFF", "lightGray": "#D9D9D9", "darkYellow": "#E0C060"}


def _run_look(run, tag, a):
    """One setting inside Word's w:rPr."""
    if tag in ("b", "i", "strike", "vanish"):
        setattr(run, {"b": "bold", "i": "italic", "strike": "strike", "vanish": "hidden"}[tag], _on(a, "val"))
    elif tag == "u":
        run.under = a.get("val", "single") != "none"
    elif tag == "color" and re.fullmatch(r"[0-9A-Fa-f]{6}", a.get("val", "")):
        run.ink = "#" + a["val"].upper()
    elif tag == "sz" and a.get("val", "").isdigit():
        run.size = int(a["val"]) / 2
    elif tag == "highlight":
        run.mark = _MARKERS.get(a.get("val"), "#D9D9D9") if a.get("val") != "none" else None
    elif tag == "rStyle":
        run.style = a.get("val")


def _letters(n, big):
    out = ""
    while n > 0:
        n, rest = divmod(n - 1, 26)
        out = chr((65 if big else 97) + rest) + out
    return out


def _roman(n):
    out = ""
    for value, mark in ((1000, "m"), (900, "cm"), (500, "d"), (400, "cd"), (100, "c"), (90, "xc"), (50, "l"), (40, "xl"), (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")):
        while n >= value:
            out, n = out + mark, n - value
    return out


class Paper:
    """A Word document or a PowerPoint presentation: paragraphs you can read and change."""
    kind = "paper"

    def __init__(self, data, slides=False):
        self.package, self.slides = Package(data), slides
        root = dict(self.package.relations("").values())
        self.main = root.get("officeDocument") or ("ppt/presentation.xml" if slides else "word/document.xml")
        if not self.package.has(self.main):
            raise OfficeError("This doesn't look like a PowerPoint file." if slides else "This doesn't look like a Word file.")
        self.history = []
        self.parts, self.titles, self.wide = [], [], 12192000  # how wide a slide is, in EMU
        self._find_parts()
        self.styles, self.defaults, self.lists = {}, Run(), {}
        if not slides:
            self._read_styles()
        self.paras, self.blocks = {}, {}
        for i in range(len(self.parts)):
            self._read(i)
        if not slides and not self.paras[self.body]:
            self._first_line()

    # ---- reading
    def _first_line(self):
        """A document without a single line gets an empty one, to write on."""
        part, pre = self.parts[self.body], self.prefix[self.body].encode()
        data = self.package.read(part)
        body = re.search(rb"<%sbody\b[^>/]*>" % re.escape(pre), data)
        if body:
            self.package.changed[part] = _splice(data, [(body.end(), body.end(), b"<%sp/>" % pre)])
            self._read(self.body)

    def _find_parts(self):
        links = self.package.relations(self.main)
        if self.slides:
            order = []

            def start(tag, attrs):
                if _local(tag) == "sldId":
                    order.append(next((v for k, v in attrs.items() if _local(k) == "id" and ":" in k), None))
                elif _local(tag) == "sldSz":
                    self.wide = int(attrs.get("cx") or 0) or self.wide
            _parse(self.package.read(self.main), start)
            for rid in order:
                part = links.get(rid, ("", ""))[1]
                if self.package.has(part):
                    self.parts.append(part)
                    self.titles.append(f"Slide {len(self.parts)}")
            if not self.parts:
                raise OfficeError("There are no slides in this file.")
            return
        for kind, name in (("header", "At the top of each page"), (None, ""), ("footer", "At the bottom of each page")):
            if kind is None:
                self.parts.append(self.main)
                self.titles.append("")
                self.body = len(self.parts) - 1
                continue
            for part in sorted({p for k, p in links.values() if k == kind and self.package.has(p)}):
                self.parts.append(part)
                self.titles.append(name)

    def _read_styles(self):
        """Word's named styles: which are headings, bold, big, in a list."""
        part = self.package.related(self.main, "styles")
        now = {"style": None, "in": None, "level": None}
        found = {}

        def start(tag, attrs):
            tag, a = _local(tag), {_local(k): v for k, v in attrs.items()}
            if tag == "style":
                now["style"] = found[a.get("styleId", "")] = {"name": "", "based": None, "kind": a.get("type"), "run": Run(), "num": [None, None], "align": None, "level": None,
                                                               "default": a.get("default") in ("1", "true")}
            elif tag == "rPrDefault":
                now["style"] = {"run": self.defaults, "num": [None, None]}
            elif now["style"] is not None:
                style = now["style"]
                if tag == "name":
                    style["name"] = a.get("val", "")
                elif tag == "basedOn":
                    style["based"] = a.get("val")
                elif tag == "outlineLvl" and a.get("val", "").isdigit():
                    style["level"] = int(a["val"]) + 1
                elif tag == "jc":
                    style["align"] = a.get("val")
                elif tag == "numId":
                    style["num"][0] = a.get("val")
                elif tag == "ilvl":
                    style["num"][1] = a.get("val")
                else:
                    _run_look(style["run"], tag, a)

        def end(tag):
            if _local(tag) in ("style", "rPrDefault"):
                now["style"] = None
        if part:
            _parse(self.package.read(part), start, end)

        def whole(key, deep=0):
            style = found[key]
            if style.get("done") or deep > 20:
                return style
            style["done"] = True
            parent = whole(style["based"], deep + 1) if style["based"] in found else None
            if parent:
                for slot in ("bold", "italic", "under", "strike", "ink", "size", "mark"):
                    if getattr(style["run"], slot) is None:
                        setattr(style["run"], slot, getattr(parent["run"], slot))
                style["num"] = [a if a is not None else b for a, b in zip(style["num"], parent["num"])]
                style["align"] = style["align"] or parent["align"]
                style["level"] = style["level"] if style["level"] is not None else parent["level"]
            name = style["name"].lower()
            m = re.match(r"heading (\d)$", name)
            if m:
                style["level"] = int(m.group(1))
            elif name in ("title", "subtitle"):
                style["level"] = -1 if name == "title" else -2
            elif style["level"] and style["level"] > 9:
                style["level"] = None
            return style
        for key in found:
            whole(key)
        self.styles = found
        self.normal = next((s for s in found.values() if s["default"] and s["kind"] == "paragraph"), None)
        part = self.package.related(self.main, "numbering")
        if not part:
            return
        shapes, now2 = {}, {"shape": None, "level": None, "num": None}

        def start2(tag, attrs):
            tag, a = _local(tag), {_local(k): v for k, v in attrs.items()}
            if tag == "abstractNum":
                now2["shape"] = shapes[a.get("abstractNumId")] = {}
            elif tag == "lvl" and now2["num"] is None and now2["shape"] is not None:
                now2["level"] = now2["shape"][a.get("ilvl", "0")] = {"start": 1, "kind": "decimal", "text": ""}
            elif tag == "num":
                now2["num"] = self.lists[a.get("numId")] = {"shape": None, "starts": {}}
            elif tag == "abstractNumId" and now2["num"] is not None:
                now2["num"]["shape"] = a.get("val")
            elif tag == "lvlOverride" and now2["num"] is not None:
                now2["over"] = a.get("ilvl", "0")
            elif tag == "startOverride" and now2["num"] is not None:
                now2["num"]["starts"][now2.get("over", "0")] = int(a.get("val", 1))
            elif now2["level"] is not None and now2["num"] is None:
                if tag == "start":
                    now2["level"]["start"] = int(a.get("val", 1))
                elif tag == "numFmt":
                    now2["level"]["kind"] = a.get("val", "decimal")
                elif tag == "lvlText":
                    now2["level"]["text"] = a.get("val", "")

        def end2(tag):
            tag = _local(tag)
            if tag == "abstractNum":
                now2["shape"] = None
            elif tag == "lvl":
                now2["level"] = None
            elif tag == "num":
                now2["num"] = None
        _parse(self.package.read(part), start2, end2)
        for num in self.lists.values():
            num["levels"] = shapes.get(num["shape"], {})

    def _read(self, i):
        """Finds every paragraph of one part, and in what order things are shown."""
        data = self.package.read(self.parts[i])
        root = _TAG.search(data, re.search(rb"<[A-Za-z_]", data).start()).group(0).decode("utf-8", "replace")
        spaces = _DRAW_SPACE if self.slides else _WORD_SPACE
        found = next((m for uri in spaces for m in [re.search(r'xmlns:([\w.-]+)\s*=\s*["\']' + re.escape(uri) + "[\"']", root)] if m), None)
        pre = found.group(1) + ":" if found else ("" if any(f'xmlns="{u}"' in root for u in spaces) else "a:" if self.slides else "w:")
        self.prefix = getattr(self, "prefix", {})
        self.prefix[i] = pre
        walker = _Walker(data)
        paras, blocks = [], []
        now = {"para": None, "run": None, "props": 0, "rprops": False, "text": None, "skip": None, "table": [], "title": False, "deep": 0, "body": False, "size": (0, 0), "pic": None}
        path = [-1]          # where the elements around us begin
        stack = []           # paragraphs around the present one (text boxes)
        P, slides = pre + "p", self.slides

        def show(para):
            if now["table"]:
                table = now["table"][-1]
                if table["rows"] and table["rows"][-1]:
                    table["rows"][-1][-1].append(para)
                    return
            blocks.append(Block("text", para))

        def start(tag, attrs, pos):
            now["deep"] += 1
            path.append(pos)
            if now["skip"] is not None:
                return
            if tag.endswith(":Fallback") or tag == "Fallback" or tag in (pre + "del", pre + "moveFrom") and not slides and now["props"] == 0:
                now["skip"] = now["deep"]
                return
            para, run = now["para"], now["run"]
            if tag == P:
                if para is not None:
                    para.nested = True
                    stack.append((para, run, now["props"], now["rprops"]))
                now["para"] = para = Para(i, len(paras), pos, walker.tag_end(pos))
                para.nested, para.home, para.title = bool(stack), path[-2], now["title"]
                if now["body"]:
                    para.bullet = "•"
                paras.append(para)
                now["run"], now["props"], now["rprops"] = None, 0, False
                show(para)
                return
            if slides and tag.endswith(":ph"):
                now["title"], now["body"] = attrs.get("type") in ("title", "ctrTitle"), attrs.get("type", "body") in ("body", "obj")
                return
            if not tag.startswith(pre) and pre:
                name = _local(tag)
                if name in ("extent", "shape", "rect"):  # how large the next picture is
                    now["size"] = (int(attrs.get("cx") or 0), int(attrs.get("cy") or 0)) if name == "extent" else _emu(attrs.get("style", ""))
                elif slides and name == "pic":
                    now["pic"] = Block("picture")
                elif para is not None and (name in ("pic", "chart") or tag.endswith(":imagedata")):
                    para.pictures += 1
                if para is not None and (name == "blip" or tag.endswith(":imagedata")):
                    para.images.append((next((v for k, v in attrs.items() if _local(k) in ("embed", "id") and ":" in k), None), *now["size"]))
                return
            tag = tag[len(pre):]
            if now["pic"] is not None:
                if tag == "blip":
                    now["pic"].image = (next((v for k, v in attrs.items() if _local(k) == "embed"), None), 0, 0)
                elif tag == "ext" and now["pic"].image and "cx" in attrs:
                    now["pic"].image = (now["pic"].image[0], int(attrs["cx"] or 0), int(attrs.get("cy") or 0))
                return
            if tag == "tbl":
                table = {"rows": [], "widths": []}
                now["table"].append(table)
                if len(now["table"]) == 1:
                    blocks.append(Block("table", rows=table["rows"], widths=table["widths"]))
                return
            if now["table"] and para is None:
                table = now["table"][-1]
                if tag == "gridCol":
                    table["widths"].append(int(float(attrs.get(pre + "w") or attrs.get("w") or 0)))
                elif tag == "tr":
                    table["rows"].append([])
                elif tag == "tc" and table["rows"]:
                    table["rows"][-1].append([])
                return
            if para is None:
                return
            if tag == "pPr" and run is None:
                now["props"] = 1
                if slides:
                    para.level = int(attrs.get("lvl", 0) or 0)
                    para.align = {"ctr": "center", "r": "right", "just": "both"}.get(attrs.get("algn"))
            elif now["props"]:
                if tag == "rPr":
                    now["rprops"] = True
                elif now["rprops"]:
                    pass
                elif tag == "pStyle":
                    para.style = attrs.get(pre + "val")
                elif tag == "numId":
                    para.num = (attrs.get(pre + "val"), para.num[1] if para.num else None)
                elif tag == "ilvl":
                    para.num = (para.num[0] if para.num else None, attrs.get(pre + "val"))
                elif tag == "jc":
                    para.align = attrs.get(pre + "val")
                elif tag == "sectPr":
                    para.section = True
                elif tag == "outlineLvl" and attrs.get(pre + "val", "").isdigit() and int(attrs[pre + "val"]) < 9:
                    para.level = int(attrs[pre + "val"]) + 1
                elif tag == "buChar":
                    para.bullet = attrs.get("char", "•")
                elif tag == "buAutoNum":
                    para.bullet = "#"
                elif tag == "buNone":
                    para.bullet = ""
            elif tag == "r" or slides and tag == "fld":
                now["run"] = Run(pos)
                now["run"].field = tag == "fld"
            elif tag == "endParaRPr":
                para.end_props = (pos, None)
            elif tag == "br" and slides:
                para.pieces.append(Piece("sign", pos, None, "\n", Run(pos)))
                now["run"] = para.pieces[-1].run
            elif run is not None:
                if tag == "rPr":
                    now["rprops"] = True
                    run.props = (pos, None)
                    if slides:
                        for key, slot in (("b", "bold"), ("i", "italic")):
                            if key in attrs:
                                setattr(run, slot, _on(attrs, key))
                        run.under = attrs.get("u", "none") != "none" or None
                        run.strike = attrs.get("strike", "noStrike") != "noStrike" or None
                        run.size = int(attrs["sz"]) / 100 if attrs.get("sz", "").isdigit() else None
                elif now["rprops"]:
                    if slides:
                        if tag == "srgbClr" and run.ink is None and re.fullmatch("[0-9A-Fa-f]{6}", attrs.get("val", "")):
                            run.ink = "#" + attrs["val"].upper()
                    else:
                        _run_look(run, tag, {_local(k): v for k, v in attrs.items()})
                elif tag == "t":
                    now["text"] = ""
                elif not slides and tag in ("tab", "cr", "br", "noBreakHyphen", "ptab"):
                    if tag == "br" and attrs.get(pre + "type") in ("page", "column"):
                        para.page_break = True
                    else:
                        para.pieces.append(Piece("sign", pos, None, {"tab": "\t", "ptab": "\t", "noBreakHyphen": "-"}.get(tag, "\n"), run))
                elif not slides and tag == "object":
                    para.pictures += 1
                elif tag == "fldChar":
                    para.field += {"begin": 1, "end": -1}.get(attrs.get(pre + "fldCharType"), 0)

        def end(tag, pos, inner, finish):
            now["deep"] -= 1
            path.pop()
            if now["skip"] is not None:
                if now["deep"] < now["skip"]:
                    now["skip"] = None
                return
            para, run = now["para"], now["run"]
            if slides and tag.endswith(":sp"):
                now["title"] = now["body"] = False
            elif slides and tag.endswith(":pic") and now["pic"] is not None:
                if now["pic"].image:
                    blocks.append(now["pic"])
                now["pic"] = None
            if not tag.startswith(pre):
                return
            tag = tag[len(pre):]
            if tag == "p" and para is not None:
                para.inner_end, para.end = inner, finish
                if inner == finish:
                    para.inner = finish
                if stack:
                    now["para"], now["run"], now["props"], now["rprops"] = stack.pop()
                else:
                    now["para"] = now["run"] = None
            elif tag == "tbl" and now["table"]:
                table = now["table"].pop()
                if now["table"] and now["table"][-1]["rows"] and now["table"][-1]["rows"][-1]:  # a table inside a table: its words, one under the other
                    now["table"][-1]["rows"][-1][-1] += [p for row in table["rows"] for cell in row for p in cell]
            elif para is None:
                return
            elif tag == "pPr" and run is None:
                now["props"] = 0
                para.props = (pos, finish)
            elif tag == "rPr" and now["rprops"]:
                now["rprops"] = False
                if run is not None and run.props:
                    run.props = (pos, finish)
                elif now["props"]:
                    para.mark = (pos, finish)
            elif tag == "endParaRPr":
                para.end_props = (pos, finish)
            elif tag == "t" and run is not None and now["text"] is not None:
                kind = "sign" if run.field else "text"
                para.pieces.append(Piece(kind, run.start if run.field else pos, None if run.field else finish, now["text"], run))
                now["text"] = None
            elif tag in ("r", "fld") and run is not None:
                run.end = finish
                for piece in para.pieces:
                    if piece.end is None and piece.run is run:
                        piece.end = finish
                now["run"] = None
            elif tag == "br" and slides:
                para.pieces[-1].end = para.pieces[-1].run.end = finish
                now["run"] = None
            elif tag in ("tab", "cr", "br", "noBreakHyphen", "ptab") and para.pieces and para.pieces[-1].start == pos:
                para.pieces[-1].end = finish

        def text(t):
            if now["text"] is not None and now["skip"] is None:
                now["text"] += t
        walker.run(start, end, text)
        for para in paras:
            para.pieces = [p for p in para.pieces if not p.run.hidden]
        if any(p.images for p in paras) or any(b.image for b in blocks):
            links = self.package.relations(self.parts[i])

            def there(image):
                part = links.get(image[0], ("", ""))[1]
                return (part, *image[1:]) if self.package.has(part) else None
            for para in paras:
                para.images = [x for x in map(there, para.images) if x]
            for b in blocks:
                b.image = there(b.image) if b.image else None
            blocks = [b for b in blocks if b.kind != "picture" or b.image]
        self.paras[i], self.blocks[i] = paras, blocks
        if not slides:
            self._number(i)

    def _number(self, i):
        """The bullets and numbers in front of list paragraphs, and which paragraphs are headings."""
        counts, begun = {}, set()
        for para in self.paras[i]:
            style = self.styles.get(para.style) or self.normal
            if style:
                para.level = para.level or style["level"] or 0
                para.align = para.align or style["align"]
            num, level = para.num or (None, None)
            if num is None and style:
                num = style["num"][0]
                level = level if level is not None else style["num"][1]
            if num in (None, "0") or num not in self.lists:
                continue
            level = int(level or 0)
            shape = self.lists[num]
            rule = shape["levels"].get(str(level))
            if not rule:
                continue
            para.num = (num, str(level))
            here = counts.setdefault(shape["shape"], {})
            if (num, level) not in begun and str(level) in shape["starts"]:
                here[level] = shape["starts"][str(level)] - 1
            begun.add((num, level))
            here[level] = here.get(level, rule["start"] - 1) + 1
            for deeper in [k for k in here if k > level]:
                del here[deeper]
            if rule["kind"] == "bullet":
                sign = rule["text"][:1]
                para.label = sign if sign in "-–—*•◦▪✓➢" and sign else ("•", "◦", "▪")[level % 3]
            elif rule["kind"] != "none":
                def one(m, here=here, shape=shape):
                    k = int(m.group(1)) - 1
                    above = shape["levels"].get(str(k), rule)
                    n = here.get(k, above["start"])
                    return {"lowerLetter": _letters(n, False), "upperLetter": _letters(n, True), "lowerRoman": _roman(n), "upperRoman": _roman(n).upper()}.get(above["kind"], str(n))
                para.label = re.sub(r"%(\d)", one, rule["text"])

    def runs(self, para):
        """[(words, look)] for the screen; the look is a Run with everything filled in."""
        style = self.styles.get(para.style) or getattr(self, "normal", None)
        out = []
        for piece in para.pieces:
            if not piece.text:
                continue
            look = Run()
            layers = [piece.run]
            if piece.run.style in self.styles:
                layers.append(self.styles[piece.run.style]["run"])
            if style:
                layers.append(style["run"])
            layers.append(self.defaults)
            for slot in ("bold", "italic", "under", "strike", "ink", "size", "mark"):
                setattr(look, slot, next((getattr(x, slot) for x in layers if getattr(x, slot) is not None), None))
            same = out and all(getattr(out[-1][1], slot) == getattr(look, slot) for slot in ("bold", "italic", "under", "strike", "ink", "size", "mark"))
            if same:
                out[-1] = (out[-1][0] + piece.text, look)
            else:
                out.append((piece.text, look))
        return out

    def show(self):
        """All blocks from top to bottom, with a line above every slide."""
        out = []
        for i in range(len(self.parts)):
            blocks = self.blocks[i]
            if not self.slides and i != self.body and not any(p.text.strip() or p.images for p in self.paras[i]):
                continue  # an empty top or bottom line of the page
            if self.titles[i]:
                out.append(Block("head", title=self.titles[i]))
            out += blocks
            if self.titles[i] and not self.slides and i < self.body:
                out.append(Block("head", title="The document"))
        return out

    def find(self, words, most=200):
        """The paragraphs with these words in them."""
        words, out = words.strip().lower(), []
        for i in range(len(self.parts)):
            for para in self.paras[i]:
                if words and words in para.text.lower():
                    out.append(para)
                    if len(out) >= most:
                        return out
        return out

    def images(self):
        """The parts of the file with a picture that can be shown."""
        return {x[0] for i in self.paras for p in self.paras[i] for x in p.images} | {b.image[0] for i in self.blocks for b in self.blocks[i] if b.image}

    # ---- changing
    def _check(self):
        if not self.slides:
            part = self.package.related(self.main, "settings")
            if part and re.search(rb"<(?:\w+:)?documentProtection\b[^>]*?enforcement=\"(?:1|true|on)\"", self.package.read(part)):
                raise OfficeError("This document is locked against changes in Word. Take the protection off there first.")

    def _words(self, i, text, run, keep=False):
        """Text as it is written inside a run: with tabs and line breaks as Word or PowerPoint wants them."""
        pre = self.prefix[i]
        text = _BAD_XML.sub("", text.replace("\r\n", "\n").replace("\r", "\n"))
        if self.slides:
            props = self._bytes(i, run.props) if run else b""
            line = b"</%st></%sr><%sbr>%s</%sbr><%sr>%s<%st>" % ((pre.encode(),) * 3 + (props,) + (pre.encode(),) * 2 + (props, pre.encode()))
            return b"<%st>" % pre.encode() + line.join(escape(t).encode("utf-8") for t in text.split("\n")) + b"</%st>" % pre.encode()
        if not text and not keep:
            return b""
        out = []
        for bit in re.split(r"([\n\t])", text):
            if bit == "\n":
                out.append(f"<{pre}br/>")
            elif bit == "\t":
                out.append(f"<{pre}tab/>")
            elif bit or keep and len(text) == 0:
                out.append(f'<{pre}t xml:space="preserve">{escape(bit)}</{pre}t>')
        return "".join(out).encode("utf-8")

    def _bytes(self, i, place):
        return self.package.read(self.parts[i])[place[0]:place[1]] if place else b""

    def _new_run(self, para, text):
        """A run for a paragraph without any words yet; it looks like the end of the paragraph."""
        i, pre = para.part, self.prefix[para.part].encode()
        props = self._bytes(i, para.end_props if self.slides else para.mark)
        if self.slides and props:
            props = props.replace(b"<" + pre + b"endParaRPr", b"<" + pre + b"rPr").replace(b"</" + pre + b"endParaRPr", b"</" + pre + b"rPr")
        elif props:
            props = re.sub(rb"<(?:\w+:)?(?:ins|del|moveFrom|moveTo)\b[^>]*/>", b"", props)
        if self.slides:
            line = b"</%st></%sr><%sbr>%s</%sbr><%sr>%s<%st>" % (pre, pre, pre, props, pre, pre, props, pre)
            inside = b"<%st>" % pre + line.join(escape(_BAD_XML.sub("", t)).encode("utf-8") for t in text.split("\n")) + b"</%st>" % pre
        else:
            inside = self._words(i, text, None, True)
        return b"<%sr>" % pre + props + inside + b"</%sr>" % pre

    def _cut(self, para, a, b, new):
        """The changes in the file that put `new` in the place of the letters a to b of a paragraph."""
        i, at, spots = para.part, 0, []
        for piece in para.pieces:
            spots.append((at, at + len(piece.text), piece))
            at += len(piece.text)
        texts = [s for s in spots if s[2].kind == "text"]
        # New words go where the old ones were, else behind the word before them, else in front of the next.
        target = next((s for s in texts if s[0] <= a < s[1]), None) if b > a else None
        target = target or next((s for s in texts if s[0] < a <= s[1]), None) or next((s for s in texts if s[0] == a), None)
        changes = []
        for s in spots:
            p0, p1, piece = s
            hit = p0 < b and p1 > a
            if piece.kind == "sign":
                if hit:
                    changes.append((piece.start, piece.end, b""))
            elif hit or s is target and new:
                left, right = piece.text[:max(0, min(a - p0, len(piece.text)))], piece.text[max(0, min(b - p0, len(piece.text))):]
                if s is target:
                    left += new
                changes.append((piece.start, piece.end, self._words(i, left + right, piece.run, s is texts[0])))
        if new and target is None and spots:  # only a tab, a line break or a page number stands here
            before = next((s[2] for s in reversed(spots) if s[1] == a), None)
            near = before or spots[0][2]
            spot = near.end if before else near.start
            words = self._words(i, new, near.run)
            if self.slides:
                pre = self.prefix[i].encode()
                words = b"<%sr>" % pre + self._bytes(i, near.run.props) + words + b"</%sr>" % pre
            changes.append((spot, spot, words))
        elif new and target is None:
            run = self._new_run(para, new)
            data = self.package.read(self.parts[i])
            if para.inner_end == para.end:  # <w:p/> becomes <w:p>...</w:p>
                tag = data[para.start:para.end]
                name = re.match(rb"<([^\s/>]+)", tag).group(1)
                changes.append((para.start, para.end, tag.rstrip(b"/> \t\r\n") + b">" + run + b"</" + name + b">"))
            else:
                spot = para.end_props[0] if para.end_props else para.inner_end
                changes.append((spot, spot, run))
        return changes

    def _apply(self, i, changes):
        part = self.parts[i]
        old = self.package.read(part)
        self.history.append((i, old))
        del self.history[:-60]
        self.package.changed[part] = _splice(old, changes)
        try:
            self._read(i)
        except BaseException:
            self.package.changed[part] = old
            self.history.pop()
            self._read(i)
            raise

    def put(self, para, new):
        """Gives a paragraph new words. What stays the same keeps its look; new words look like the ones they replace."""
        self._check()
        old = para.text
        new = _BAD_XML.sub("", new.replace("\r\n", "\n").replace("\r", "\n"))
        if new == old:
            return
        a = 0
        while a < min(len(old), len(new)) and old[a] == new[a]:
            a += 1
        z = 0
        while z < min(len(old), len(new)) - a and old[-1 - z] == new[-1 - z]:
            z += 1
        self._apply(para.part, self._cut(para, a, len(old) - z, new[a:len(new) - z]))

    def write(self, para, new):
        """Like put, but new lines typed at the end become paragraphs of their own, as in Word.
        Returns the paragraph where the writing goes on."""
        old, new = para.text, new.replace("\r\n", "\n").replace("\r", "\n")
        same = 0
        while same < min(len(old), len(new)) and old[same] == new[same]:
            same += 1
        if "\n" not in new[same:] or old[same:] and new.endswith(old[same:]):
            self.put(para, new)  # also when a line was broken in the middle: then it stays one paragraph
            return self.paras[para.part][para.n]
        first, *more = new[same:].split("\n")
        i, n, before = para.part, para.n, len(self.history)
        self.put(para, new[:same] + first)
        para = self.paras[i][n]
        for line in more:
            para = self.add_below(para, line)
        self.history[before:] = self.history[before:before + 1]  # one press on undo takes it all back
        return para

    def replace_all(self, old, new, same_case=False):
        """Changes these words everywhere. Returns how many times."""
        self._check()
        if not old:
            return 0
        pattern, count, before = re.compile(re.escape(old), 0 if same_case else re.I), 0, len(self.history)
        for i in range(len(self.parts)):
            changes = []
            again = []
            for para in self.paras[i]:
                spots = [m.span() for m in pattern.finditer(para.text)]
                if not spots:
                    continue
                count += len(spots)
                if len(spots) == 1:
                    changes += self._cut(para, *spots[0], new)
                else:
                    again.append((para.n, spots))
            if changes:
                self._apply(i, changes)
            for n, spots in again:  # several in one paragraph: from the last to the first
                for a, b in reversed(spots):
                    self._apply(i, self._cut(self.paras[i][n], a, b, new))
        steps = self.history[before:]
        if len(steps) > 1:  # one press on undo takes it all back
            first = {}
            for i, data in steps:
                first.setdefault(i, data)
            self.history[before:] = [tuple(first.items())]
        return count

    def alone(self, para):
        """True if this paragraph can't be taken out (the only one in its cell or box, or it holds more than words)."""
        return bool(para.section or para.field or para.nested or sum(1 for p in self.paras[para.part] if p.home == para.home) < 2)

    def remove(self, para):
        """Takes the paragraph out; one that has to stay only loses its words."""
        self._check()
        if not self.alone(para):
            self._apply(para.part, [(para.start, para.end, b"")])
        elif para.text:
            self._apply(para.part, self._cut(para, 0, len(para.text), ""))

    def add_below(self, para, text):
        """A new paragraph under this one, with the same look (under a heading: ordinary text). Returns it."""
        self._check()
        i, pre = para.part, self.prefix[para.part].encode()
        heading = bool(para.level) and not self.slides
        props = b"" if heading else self._bytes(i, para.props)
        props = re.sub(rb"<((?:\w+:)?)(sectPr|pPrChange)\b.*?</\1\2>", b"", props, flags=re.S)
        props = re.sub(rb"<(?:\w+:)?pageBreakBefore\b[^>]*/>", b"", props)
        run = next((p.run for p in reversed(para.pieces) if p.kind == "text"), None)
        look = b"" if heading or run is None else self._bytes(i, run.props)
        if run is None and not heading:
            inside = self._new_run(para, text)
        else:
            inside = b"<%sr>" % pre + look + self._words(i, text, run if not heading else None, True) + b"</%sr>" % pre
        xml = b"<%sp>" % pre + props + inside + b"</%sp>" % pre
        n = para.n + 1 + sum(1 for p in self.paras[i] if para.start < p.start < para.end)
        self._apply(i, [(para.end, para.end, xml)])
        return self.paras[i][n]

    @property
    def can_undo(self):
        return bool(self.history)

    def undo(self):
        if not self.history:
            return
        step = self.history.pop()
        for i, data in (step if isinstance(step[0], tuple) else (step,)):
            self.package.changed[self.parts[i]] = data
            self._read(i)

    def save(self):
        return self.package.save()


# ---------------------------------------------------------------------------
# OPENING AND MAKING FILES
# ---------------------------------------------------------------------------
KINDS = {"xlsx": "excel", "xlsm": "excel", "xltx": "excel", "xltm": "excel", "csv": "excel", "tsv": "excel", "docx": "word", "docm": "word", "dotx": "word",
         "pptx": "slides", "pptm": "slides", "ppsx": "slides", "potx": "slides", "pdf": "pdf"}
OLD_KINDS = {"xls": ("Excel", ".xlsx"), "doc": ("Word", ".docx"), "ppt": ("PowerPoint", ".pptx"), "pps": ("PowerPoint", ".pptx"), "xlsb": ("Excel", ".xlsx")}


def ending(name):
    return name.rsplit(".", 1)[-1].lower() if "." in name else ""


def open_file(data, name=""):
    """A Table or a Paper, whatever the file is called."""
    ext = ending(name)
    if not data:
        raise OfficeError("This file is empty.")
    if len(data) > MAX_FILE:
        raise OfficeError("This file is bigger than 30 MB. That is too much for a phone.")
    if data[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        if "EncryptedPackage".encode("utf-16-le") in data:
            raise OfficeError("This file is locked with a password. Take the password off in Excel or Word first.")
        app, new = OLD_KINDS.get(ext, ("Office", ".xlsx or .docx"))
        raise OfficeError(f"This is an older {app} file. Save it as {new} first (in {app}, WPS or Google Drive), then open it here.")
    if data[:2] == b"PK":
        names = set(Package(data).names)
        if "xl/workbook.bin" in names:
            raise OfficeError("This kind of Excel file (.xlsb) can't be opened here. Save it as .xlsx first.")
        if "mimetype" in names and "content.xml" in names:
            raise OfficeError("This is an OpenDocument file. Save it as an Excel or Word file first, then open it here.")
        for start, kind in (("xl/", Table), ("word/", Paper), ("ppt/", lambda d: Paper(d, slides=True))):
            if any(n.lower().startswith(start) for n in names):
                return kind(data)
        raise OfficeError("This is not an Excel, Word or PowerPoint file.")
    if ext in ("csv", "tsv", "txt") and b"\0" not in data[:2000].replace(b"\xff\xfe", b"") or data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return CsvTable(data)
    if data.lstrip()[:200].lower().startswith((b"<html", b"<!doctype html", b"<table", b"<?xml")) and ext in ("xls", "xlsx", "doc", "docx"):
        raise OfficeError("This file is really a web page with an Office name. Open it in Excel or Word and save it as a new file, then open it here.")
    if data[:5] == b"%PDF-":
        raise OfficeError("This is a PDF. The app opens Excel, Word and PowerPoint files.")
    raise OfficeError("This file can't be opened here. The app opens PDF, Excel, Word, PowerPoint and .csv files, and Ajo group files.")


_HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_TYPES = "application/vnd.openxmlformats-officedocument."


def _new_package(main, parts, kinds, links):
    """A small Office file from its parts. kinds: {part: content type}; links: [(kind, part next to the main one)]"""
    types = "".join(f'<Override PartName="/{p}" ContentType="{_TYPES}{k}+xml"/>' for p, k in kinds.items())
    rels = "".join(f'<Relationship Id="rId{n}" Type="{_REL}/{k}" Target="{p}"/>' for n, (k, p) in enumerate(links, 1))
    space = "http://schemas.openxmlformats.org/package/2006/"
    folder, base = posixpath.split(main)
    everything = {
        "[Content_Types].xml": f'<Types xmlns="{space}content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                               f'<Default Extension="xml" ContentType="application/xml"/>{types}</Types>',
        "_rels/.rels": f'<Relationships xmlns="{space}relationships"><Relationship Id="rId1" Type="{_REL}/officeDocument" Target="{main}"/></Relationships>',
        f"{folder}/_rels/{base}.rels": f'<Relationships xmlns="{space}relationships">{rels}</Relationships>', **parts}
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in everything.items():
            z.writestr(name, _HEAD + text)
    return out.getvalue()


def new_excel():
    space = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    return _new_package("xl/workbook.xml", {
        "xl/workbook.xml": f'<workbook xmlns="{space}" xmlns:r="{_REL}"><sheets><sheet name="Sheet1" sheetId="1" r:id="rId1"/></sheets></workbook>',
        "xl/worksheets/sheet1.xml": f'<worksheet xmlns="{space}"><dimension ref="A1"/><sheetFormatPr defaultRowHeight="15"/><cols><col min="1" max="1" width="18" customWidth="1"/>'
                                    '<col min="2" max="8" width="13" customWidth="1"/></cols><sheetData/></worksheet>',
        "xl/styles.xml": f'<styleSheet xmlns="{space}"><fonts count="1"><font><sz val="11"/><name val="Calibri"/><family val="2"/></font></fonts>'
                         '<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>'
                         '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
                         '<cellXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>',
        "xl/sharedStrings.xml": f'<sst xmlns="{space}"></sst>',
    }, {"xl/workbook.xml": "spreadsheetml.sheet.main", "xl/worksheets/sheet1.xml": "spreadsheetml.worksheet", "xl/styles.xml": "spreadsheetml.styles",
        "xl/sharedStrings.xml": "spreadsheetml.sharedStrings"},
        [("worksheet", "worksheets/sheet1.xml"), ("styles", "styles.xml"), ("sharedStrings", "sharedStrings.xml")])


def new_word():
    space = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    font = '<w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/>'
    return _new_package("word/document.xml", {
        "word/document.xml": f'<w:document xmlns:w="{space}"><w:body><w:p><w:pPr><w:pStyle w:val="Title"/></w:pPr></w:p><w:p/><w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
                             '<w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440" w:header="708" w:footer="708" w:gutter="0"/></w:sectPr></w:body></w:document>',
        "word/styles.xml": f'<w:styles xmlns:w="{space}"><w:docDefaults><w:rPrDefault><w:rPr>{font}<w:sz w:val="22"/><w:lang w:val="en-GB"/></w:rPr></w:rPrDefault>'
                           '<w:pPrDefault><w:pPr><w:spacing w:after="160" w:line="259" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>'
                           '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/></w:style>'
                           '<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:qFormat/><w:pPr><w:spacing w:after="240"/></w:pPr>'
                           '<w:rPr><w:b/><w:sz w:val="40"/></w:rPr></w:style></w:styles>',
    }, {"word/document.xml": "wordprocessingml.document.main", "word/styles.xml": "wordprocessingml.styles"}, [("styles", "styles.xml")])
