"""Reads and changes PDF files: words on a page can be changed, made bigger, coloured, moved or taken out, new
words can be written anywhere, forms can be filled in, and pages can be turned, moved or taken out.

A page is a list of orders to the printer ("this font, go there, draw these letters"). Only the orders that
draw the changed words are taken out, and the new words are drawn in their place, with the letters of the
same font when it has them. Everything else on the page (pictures, lines, other words) is not touched.

Nothing in here knows about the screen. Pages count from 0; places on a page are in points (72 to an inch)."""
import bisect
import datetime
import io
import json
import logging
import math
import os
import re
import statistics
import struct

import pypdf
from pypdf import PdfReader, PdfWriter
from pypdf.generic import (ArrayObject, DecodedStreamObject, DictionaryObject, FloatObject, IndirectObject, NameObject, NullObject,
                           NumberObject, StreamObject, TextStringObject)

from brand import APP_NAME
from office_files import NeedsPassword, OfficeError

logging.getLogger("pypdf").setLevel(logging.CRITICAL)
MAX_PAGES = 1500
MAX_ORDERS = 6_000_000           # a page with more drawing orders than this (a big map) is only shown


# ---------------------------------------------------------------------------
# AES, for files with a password: the phone's own (quick), or worked out here
# ---------------------------------------------------------------------------
def _plain_bytes(x):
    if isinstance(x, (bytes, bytearray)):
        return bytes(x)
    return bytes(x.tostring()) if hasattr(x, "tostring") else bytes(b & 255 for b in x)


def _phone_aes(mode, key, iv, data, lock):
    from jnius import autoclass
    cipher = autoclass("javax.crypto.Cipher").getInstance(f"AES/{mode}/NoPadding")
    secret = autoclass("javax.crypto.spec.SecretKeySpec")(key, "AES")
    if iv is None:
        cipher.init(1 if lock else 2, secret)
    else:
        cipher.init(1 if lock else 2, secret, autoclass("javax.crypto.spec.IvParameterSpec")(iv))
    return _plain_bytes(cipher.doFinal(data))


class _SlowAes:
    """AES in plain Python, for when the phone's own can't be used."""
    box = None

    @classmethod
    def _tables(cls):
        if cls.box:
            return
        p = q = 1
        box = [0] * 256
        while True:
            p = p ^ ((p << 1) & 255) ^ (27 if p & 128 else 0)
            q ^= q << 1
            q ^= q << 2
            q ^= q << 4
            q &= 255
            if q & 128:
                q ^= 9
            x = q ^ (q << 1 | q >> 7) & 255 ^ (q << 2 | q >> 6) & 255 ^ (q << 3 | q >> 5) & 255 ^ (q << 4 | q >> 4) & 255
            box[p] = x ^ 99
            if p == 1:
                break
        box[0] = 99
        back = [0] * 256
        for i, v in enumerate(box):
            back[v] = i

        def times(a, b):
            out = 0
            while b:
                out ^= a if b & 1 else 0
                a = (a << 1) ^ (0x11B if a & 128 else 0)
                b >>= 1
            return out
        cls.mul = {n: [times(i, n) for i in range(256)] for n in (2, 3, 9, 11, 13, 14)}
        cls.back, cls.box = back, box

    def __init__(self, key):
        self._tables()
        n, box = len(key) // 4, self.box
        words = [list(key[i:i + 4]) for i in range(0, len(key), 4)]
        self.rounds, r = n + 6, 1
        for i in range(n, 4 * (self.rounds + 1)):
            w = list(words[-1])
            if i % n == 0:
                w = [box[b] for b in w[1:] + w[:1]]
                w[0] ^= r
                r = (r << 1) ^ (0x11B if r & 128 else 0)
            elif n > 6 and i % n == 4:
                w = [box[b] for b in w]
            words.append([a ^ b for a, b in zip(w, words[i - n])])
        self.keys = [sum(words[i:i + 4], []) for i in range(0, len(words), 4)]

    def lock(self, block):
        box, m2, m3 = self.box, self.mul[2], self.mul[3]
        s = [a ^ b for a, b in zip(block, self.keys[0])]
        for n in range(1, self.rounds + 1):
            s = [box[s[(i + 4 * (i % 4)) % 16]] for i in range(16)]
            if n < self.rounds:
                s = [m2[s[i]] ^ m3[s[i - i % 4 + (i + 1) % 4]] ^ s[i - i % 4 + (i + 2) % 4] ^ s[i - i % 4 + (i + 3) % 4] for i in range(16)]
            s = [a ^ b for a, b in zip(s, self.keys[n])]
        return bytes(s)

    def open(self, block):
        back, m9, m11, m13, m14 = self.back, self.mul[9], self.mul[11], self.mul[13], self.mul[14]
        s = [a ^ b for a, b in zip(block, self.keys[-1])]
        for n in range(self.rounds - 1, -1, -1):
            s = [back[s[(i - 4 * (i % 4)) % 16]] for i in range(16)]
            s = [a ^ b for a, b in zip(s, self.keys[n])]
            if n:
                s = [m14[s[i]] ^ m11[s[i - i % 4 + (i + 1) % 4]] ^ m13[s[i - i % 4 + (i + 2) % 4]] ^ m9[s[i - i % 4 + (i + 3) % 4]] for i in range(16)]
        return bytes(s)


def _aes(mode, key, iv, data, lock):
    try:
        return _phone_aes(mode, key, iv, data, lock)
    except Exception:  # not on a phone
        aes, out, before = _SlowAes(key), [], iv or bytes(16)
        for i in range(0, len(data) - 15, 16):
            block = data[i:i + 16]
            if lock:
                before = aes.lock(bytes(a ^ b for a, b in zip(block, before)) if mode == "CBC" else block)
                out.append(before)
            else:
                plain = aes.open(block)
                out.append(bytes(a ^ b for a, b in zip(plain, before)) if mode == "CBC" else plain)
                before = block
        return b"".join(out)


def _give_aes():
    """pypdf asks for another library for AES. This one is enough."""
    enc = pypdf._encryption
    if enc.CryptAES.__module__.endswith("_fallback"):
        class CryptAES(enc.CryptAES.__mro__[1]):
            def __init__(self, key):
                self.key = key

            def encrypt(self, data):
                iv, n = os.urandom(16), 16 - len(data) % 16
                return iv + _aes("CBC", self.key, iv, data + bytes([n]) * n, True)

            def decrypt(self, data, *, strict=True):
                iv, body = data[:16], data[16:]
                body = body[:len(body) - len(body) % 16]
                if not body:
                    return b""
                plain = _aes("CBC", self.key, iv, body, False)
                return plain[:-plain[-1]] if 1 <= plain[-1] <= 16 else plain
        enc.CryptAES = CryptAES
        enc.aes_cbc_encrypt = lambda key, iv, data: _aes("CBC", key, iv, data, True)
        enc.aes_cbc_decrypt = lambda key, iv, data: _aes("CBC", key, iv, data, False)
        enc.aes_ecb_encrypt = lambda key, data: _aes("ECB", key, None, data, True)
        enc.aes_ecb_decrypt = lambda key, data: _aes("ECB", key, None, data, False)


_give_aes()

# ---------------------------------------------------------------------------
# THE ORDERS ON A PAGE
# ---------------------------------------------------------------------------
_SPACE = b"\x00\t\n\x0c\r "
_TOKEN = re.compile(rb"[\x00\t\n\x0c\r ]+|%[^\r\n]*|<<|>>|<[^<>]*>|[\[\]{}<>()]|/[^\x00\t\n\x0c\r ()<>\[\]{}/%]*|[^\x00\t\n\x0c\r ()<>\[\]{}/%]+")
_PATH = re.compile(rb"(?:[-+]?[\d.]+[\t\n\r ]+){2,6}(?:[mlcvy]|re)(?=[\t\n\r ])(?:[\t\n\r ]+(?:[Shfn]\*?|W\*?)(?=[\t\n\r ]))*")
_IN_TEXT = re.compile(rb"[^()\\]+|\\(?:[0-7]{1,3}|\r\n|.)|[()]", re.S)
_ESCAPES = {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"\b", b"f": b"\f", b"\n": b"", b"\r": b"", b"\r\n": b""}


class Name(str):
    """/Something"""
    __slots__ = ()


def _string(data, i):
    """The text that begins with the ( at i, and where it ends."""
    out, deep, n = [], 0, len(data)
    while i < n:
        m = _IN_TEXT.match(data, i)
        if not m:
            break
        bit, i = m.group(), m.end()
        first = bit[0]
        if first == 40:
            deep += 1
            if deep > 1:
                out.append(bit)
        elif first == 41:
            deep -= 1
            if not deep:
                break
            out.append(bit)
        elif first == 92:
            rest = bit[1:]
            out.append(bytes([int(rest, 8) & 255]) if rest[:1].isdigit() and rest[0] < 56 else _ESCAPES.get(rest, rest))
        else:
            out.append(bit)
    return b"".join(out), i


def _number(word):
    try:
        if word[0] in b"0123456789+-.":
            return float(word)
    except ValueError:
        m = re.match(rb"([+-]*)(\d*\.?\d*)", word)  # 1.2.3 or --5, as some programs write it
        try:
            return float(m.group(2) or 0) * (-1 if b"-" in m.group(1) else 1)
        except ValueError:
            return 0.0
    return None


def _picture_end(data, i, args):
    """Where a small picture inside the orders ends (i: just behind ID)."""
    i += 1 if data[i:i + 1] and data[i] in _SPACE else 0
    look = dict(zip(args[::2], args[1::2]))
    if not (look.get("F") or look.get("Filter")):
        try:
            wide, high = int(look.get("W", look.get("Width"))), int(look.get("H", look.get("Height")))
            mask = look.get("IM", look.get("ImageMask")) == "true"
            bits = 1 if mask else int(look.get("BPC", look.get("BitsPerComponent", 8)))
            colours = 1 if mask else {"G": 1, "DeviceGray": 1, "RGB": 3, "DeviceRGB": 3, "CMYK": 4, "DeviceCMYK": 4}.get(look.get("CS", look.get("ColorSpace")), 1)
            end = i + (wide * bits * colours + 7) // 8 * high
            m = re.compile(rb"[\x00\t\n\x0c\r ]*EI(?![^\x00\t\n\x0c\r /%\[(<])").match(data, end)
            if m:
                return m.end()
        except (TypeError, ValueError):
            pass
    for m in re.compile(rb"[\x00\t\n\x0c\r ]EI(?=[\x00\t\n\x0c\r /%\[(<]|$)|EI(?=[\r\n ]+Q\b)").finditer(data, i):
        after = data[m.end():m.end() + 12]
        if all(b in _SPACE or 32 < b < 127 for b in after):
            return m.end()
    return len(data)


def orders(data):
    """[(name, arguments, start, end)] of everything in a list of orders."""
    out, args, around, i, n, first = [], [], [], 0, len(data), None
    match, path = _TOKEN.match, _PATH.match
    while i < n:
        if first is None and data[i] in b"0123456789-.":  # lines and curves: nothing in here for us
            m = path(data, i)
            if m:
                i = m.end()
                continue
        m = match(data, i)
        if not m:
            i += 1
            continue
        j, ch = m.end(), data[i]
        if ch in _SPACE or ch == 37:
            i = j
            continue
        if first is None:
            first = i
        if ch == 40:
            text, j = _string(data, i)
            args.append(text)
        elif ch == 47:
            word = data[i + 1:j]
            args.append(Name((re.sub(rb"#([0-9A-Fa-f]{2})", lambda h: bytes([int(h.group(1), 16)]), word) if b"#" in word else word).decode("latin-1")))
        elif ch == 60 and data[i:i + 2] != b"<<" and j - i > 1:
            text = re.sub(rb"[^0-9A-Fa-f]", b"", data[i:j])
            args.append(bytes.fromhex((text + b"0" * (len(text) % 2)).decode()))
        elif ch == 91 or data[i:j] == b"<<":
            around.append(args)
            args = []
        elif ch == 93 or data[i:j] == b">>":
            if around:
                inner, args = args, around.pop()
                args.append(inner if ch == 93 else ("dict", inner))
        elif ch in b"{}<>)":
            pass
        else:
            word = data[i:j]
            value = _number(word)
            if value is not None:
                args.append(value)
            elif word in (b"true", b"false", b"null"):
                args.append(word.decode())
            elif word == b"ID":
                j = _picture_end(data, j, args)
                out.append(("BI", [], first, j))
                args, around, first = [], [], None
            elif word != b"BI":
                out.append((word.decode("latin-1"), args, first, j))
                args, around, first = [], [], None
        i = j
    return out


def _mul(m, n):
    a, b, c, d, e, f = m
    p, q, r, s, t, u = n
    return a * p + b * r, a * q + b * s, c * p + d * r, c * q + d * s, e * p + f * r + t, e * q + f * s + u


def _inverse(m):
    a, b, c, d, e, f = m
    det = a * d - b * c
    if abs(det) < 1e-12:
        return None
    return d / det, -b / det, -c / det, a / det, (c * f - d * e) / det, (b * e - a * f) / det


def _n(x):
    """A number as it is written in a PDF."""
    text = f"{x:.5f}".rstrip("0").rstrip(".") if abs(x) < 1e9 else "0"
    return "0" if text in ("-0", "") else text


ONE = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)

# ---------------------------------------------------------------------------
# FONTS
# ---------------------------------------------------------------------------
_JOINED = {"\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl", "\ufb03": "ffi", "\ufb04": "ffl", "\ufb05": "st", "\ufb06": "st", "\xa0": " ", "\xad": "-", "\u2011": "-", "\u00b7": "\u00b7"}
_BULLETS = {0xF0B7: "•", 0xF0A7: "▪", 0xF076: "❖", 0xF0D8: "➢", 0xF0FC: "✓", 0xF02D: "-"}
_agl = None


def _letter(name):
    """The letter behind a glyph name such as /eacute or /uni20A6."""
    global _agl
    if _agl is None:
        from pypdf._codecs.adobe_glyphs import adobe_glyphs
        _agl = adobe_glyphs
    found = _agl.get("/" + name)
    if found:
        return found
    base = name.split(".")[0]
    m = re.fullmatch(r"uni((?:[0-9A-Fa-f]{4})+)", base)
    try:
        if m:
            return "".join(chr(int(m.group(1)[k:k + 4], 16)) for k in range(0, len(m.group(1)), 4))
        m = re.fullmatch(r"u([0-9A-Fa-f]{4,6})", base)
        if m:
            return chr(int(m.group(1), 16))
    except ValueError:
        return ""
    if base != name and base:
        return _letter(base)
    if "_" in base:
        return "".join(_letter(x) for x in base.split("_"))
    return ""


def _nice(text):
    """What a person reads: joined letters apart, no control signs."""
    if len(text) == 1 and " " <= text < "\x7f":
        return text
    out = ""
    for ch in text:
        n = ord(ch)
        ch = _JOINED.get(ch, ch)
        if 0xE000 <= n < 0xF900:
            ch = _BULLETS.get(n, chr(n - 0xF000) if 0xF020 <= n < 0xF07F else "•")
        elif 0x2000 <= n <= 0x200A or n == 0x202F or n == 0x3000:
            ch = " "
        elif n < 32 or 127 <= n < 160 or n in (0x200B, 0x200C, 0x200D, 0xFEFF, 0x2028, 0x2029):
            ch = ""
        out += ch
    return out


def _utf16(raw):
    if len(raw) == 1:
        return chr(raw[0])
    return raw.decode("utf-16-be", "ignore").replace("\0", "")


def _read_cmap(data):
    """({code: letters}, {code: cid}, lengths of the codes, other map it begins with)"""
    letters, cids, sizes, parent = {}, {}, set(), None
    for name, args, _a, _b in orders(data):
        if name == "endcodespacerange":
            sizes |= {len(x) for x in args if isinstance(x, bytes)}
        elif name == "usecmap" and args:
            parent = str(args[-1])
        elif name in ("endbfchar", "endcidchar"):
            for code, to in zip(args[::2], args[1::2]):
                if isinstance(code, bytes):
                    if isinstance(to, bytes) and name == "endbfchar":
                        letters[int.from_bytes(code, "big")] = _utf16(to)
                    elif isinstance(to, float):
                        cids[int.from_bytes(code, "big")] = int(to)
        elif name in ("endbfrange", "endcidrange"):
            for low, high, to in zip(args[::3], args[1::3], args[2::3]):
                if not isinstance(low, bytes) or not isinstance(high, bytes):
                    continue
                a, b = int.from_bytes(low, "big"), int.from_bytes(high, "big")
                if b - a > 65535:
                    continue
                if isinstance(to, float):
                    cids.update({a + k: int(to) + k for k in range(b - a + 1)})
                elif isinstance(to, list):
                    letters.update({a + k: _utf16(x) for k, x in enumerate(to[:b - a + 1]) if isinstance(x, bytes)})
                elif isinstance(to, bytes) and to:
                    start, head = int.from_bytes(to[-2:], "big"), to[:-2]
                    for k in range(b - a + 1):
                        letters[a + k] = _utf16(head + (start + k & 0xFFFF).to_bytes(min(2, len(to)), "big")) if start + k <= 0xFFFF and (len(to) > 1 or start + k < 256) else ""
    return letters, cids, sizes, parent


def _get(obj, key, kind=None):
    """An entry of a dictionary, or None when it is missing, broken or of another kind."""
    try:
        value = obj.get(key) if hasattr(obj, "get") else None
        value = value.get_object() if value is not None else None
    except Exception:
        return None
    if isinstance(value, NullObject) or kind is not None and not isinstance(value, kind):
        return None
    return value


def _floats(value, many, otherwise=None):
    """The numbers in a list of the file, or something else when they are not all there."""
    try:
        out = [float(x.get_object()) for x in list(value)[:many]]
        return out if len(out) == many else otherwise
    except Exception:
        return otherwise


def _stream(obj):
    """What is in a stream, unpacked."""
    try:
        data = obj.get_data()
        return data.encode("latin-1", "replace") if isinstance(data, str) else bytes(data)
    except Exception:
        return b""


class Font:
    """One font of the file: how codes turn into letters, how wide they are, and which letters it has."""

    def __init__(self, obj):
        self.obj = obj
        self.kind = str(_get(obj, "/Subtype") or "")
        self.wide = self.kind == "/Type0"
        self.name = str(_get(obj, "/BaseFont") or "").lstrip("/")
        self.letters, self.widths, self.step, self.used = {}, {}, 1, set()
        self.scale, self.standing, self.cids, self.usual = 0.001, False, None, 0.0
        kid = obj
        if self.wide:
            kids = _get(obj, "/DescendantFonts", ArrayObject) or _get(obj, "/DescendantFonts")
            try:
                kid = kids[0].get_object() if isinstance(kids, ArrayObject) else kids or obj
            except Exception:
                kid = obj
        self.about = _get(kid, "/FontDescriptor", DictionaryObject) or {}
        self.file = next((f for f in (_get(self.about, k) for k in ("/FontFile2", "/FontFile3", "/FontFile")) if f is not None), None)
        self.part = bool(re.match(r"[A-Z]{6}\+", self.name))
        self.name = re.sub(r"^[A-Z]{6}\+", "", self.name)
        try:
            self.flags = int(_get(self.about, "/Flags") or 0)
        except (TypeError, ValueError):
            self.flags = 0
        if self.wide:
            self._read_wide(kid)
        else:
            self._read_plain()
        given = _get(obj, "/ToUnicode")
        if isinstance(given, StreamObject):
            letters, _cids, sizes, _p = _read_cmap(_stream(given))
            self.told = {k for k, v in letters.items() if v}
            if not self.wide and any(k > 255 for k in letters) and all(k & 255 == 0 or k > 255 for k in letters):
                letters = {k >> 8: v for k, v in letters.items()}
            self.letters.update({k: v for k, v in letters.items() if v})
            if self.wide and self.step is None:
                self.step = 1 if sizes == {1} else 2
        else:
            self.told = set()
        self.step = self.step or 2
        self.back = None

    # ---- composite fonts
    def _read_wide(self, kid):
        code = _get(self.obj, "/Encoding")
        self.step = None
        if isinstance(code, StreamObject):
            _letters, self.cids, sizes, parent = _read_cmap(_stream(code))
            if sizes and sizes != {2}:
                self.step = 1 if sizes == {1} else 0
            self.standing = str(_get(code, "/WMode") or 0) == "1"
            if parent and "Identity" in parent and not self.cids:
                self.cids = None
        else:
            name = str(code or "")
            self.standing = name.endswith("-V")
            if name and "Identity" not in name:
                self.cids = {}  # an Asian code table: widths and letters are only known from the file's own list
                self.step = None if any(x in name for x in ("UCS2", "UTF16")) else 0
        try:
            self.usual = float(_get(kid, "/DW") if _get(kid, "/DW") is not None else 1000)
        except (TypeError, ValueError):
            self.usual = 1000.0
        rows, i = _get(kid, "/W", ArrayObject) or [], 0
        try:
            rows = [x.get_object() for x in rows]
            while i < len(rows) - 1:
                first, then = int(rows[i]), rows[i + 1]
                if isinstance(then, ArrayObject):
                    for k, w in enumerate(then):
                        self.widths[first + k] = float(w.get_object())
                    i += 2
                else:
                    w = float(rows[i + 2])
                    for c in range(first, min(int(then), first + 70000) + 1):
                        self.widths[c] = w
                    i += 3
        except (TypeError, ValueError, IndexError):
            pass

    # ---- simple fonts
    def _read_plain(self):
        from pypdf._codecs import charset_encoding
        code, base, name = _get(self.obj, "/Encoding"), None, self.name
        changes = []
        if isinstance(code, DictionaryObject):
            base = charset_encoding.get(str(_get(code, "/BaseEncoding")))
            changes = _get(code, "/Differences", ArrayObject) or []
        elif code is not None:
            base = charset_encoding.get(str(code))
        plain = name.replace(" ", "").replace(",", "-")
        if base is None:
            if "Symbol" in plain and not self.file:
                base = charset_encoding["/Symbol"]
            elif "Dingbats" in plain:
                base = charset_encoding["/ZapfDingbats"]
            else:
                base = charset_encoding["/WinAnsiEncoding" if self.kind == "/TrueType" else "/StandardEncoding"]
                if self.file is not None and self.kind == "/Type1":
                    base = self._own_letters(base)
        self.letters = {i: ch for i, ch in enumerate(base) if ch and ch != "\0"}
        at = 0
        self.changed = set()
        for x in changes:
            try:
                x = x.get_object()
                if isinstance(x, (NumberObject, FloatObject)):
                    at = int(x)
                    continue
                ch = _letter(str(x)[1:])
            except Exception:
                continue
            if ch:
                self.letters[at] = ch
            elif at in self.letters and str(x) != "/.notdef":
                del self.letters[at]
            self.changed.add(at)
            at += 1
        widths, first = _get(self.obj, "/Widths", ArrayObject), 0
        if self.kind == "/Type3":
            try:
                self.scale = abs(float(_get(self.obj, "/FontMatrix", ArrayObject)[0]))
            except (TypeError, ValueError, IndexError):
                pass
        if widths:
            try:
                first = int(_get(self.obj, "/FirstChar") or 0)
            except (TypeError, ValueError):
                first = 0
            for k, w in enumerate(widths):
                try:
                    self.widths[first + k] = float(w.get_object())
                except (TypeError, ValueError, AttributeError):
                    pass
            try:
                self.usual = float(_get(self.about, "/MissingWidth") or 0)
            except (TypeError, ValueError):
                pass
        else:
            known = _core_widths(plain, self.flags)
            self.widths = {c: known.get(ch, 600.0 if "Courier" in plain else 500.0) for c, ch in self.letters.items()}
            self.usual = 500.0

    def _own_letters(self, base):
        """The letters a Type 1 font has by itself."""
        data = _stream(self.file)[:60000]
        found = re.findall(rb"dup\s+(\d+)\s*/([^\s/]+)\s+put", data.split(b"eexec")[0])
        if not found:
            return base
        out = [""] * 256
        for n, name in found:
            if int(n) < 256:
                out[int(n)] = _letter(name.decode("latin-1"))
        return out

    # ---- using it
    def split(self, text):
        """[(code, how many bytes)]"""
        if self.step == 1:
            return [(b, 1) for b in text]
        if self.step == 2:
            return [(text[i] << 8 | text[i + 1], 2) for i in range(0, len(text) - 1, 2)]
        out, i = [], 0
        while i < len(text):
            if text[i] < 0x81 or 0xA0 <= text[i] < 0xE0 and "RKSJ" in str(_get(self.obj, "/Encoding")) or i + 1 >= len(text):
                out.append((text[i], 1))
                i += 1
            else:
                out.append((text[i] << 8 | text[i + 1], 2))
                i += 2
        return out

    def width(self, code):
        if self.wide:
            if self.cids is not None:
                code = self.cids.get(code, code if not self.cids else 0)
        return self.widths.get(code, self.usual) * self.scale

    def letter(self, code):
        """The letters of a code; \ufffd when nobody can tell."""
        ch = self.letters.get(code)
        if ch is None:
            return "\ufffd"
        return _nice(ch) or ("" if ch else "\ufffd")

    def _has(self, code):
        """True when the font in the file can really draw this code (small fonts only hold the letters that were used)."""
        if self.file is None:
            return not self.wide
        if not self.part and not self.wide:
            return self.widths.get(code, 0) > 0 or not self.widths
        return code in self.used or code in self.told and (not self.wide or self._drawn(code))

    def _drawn(self, code):
        """Looks into a TrueType font whether there is something to draw for a code."""
        if not hasattr(self, "places"):
            self.places = None
            try:
                kid = _get(self.obj, "/DescendantFonts", ArrayObject)[0].get_object()
                if _get(self.about, "/FontFile2") is not None and str(_get(kid, "/CIDToGIDMap") or "/Identity") == "/Identity":
                    data = _stream(self.file)
                    tables = {data[p:p + 4]: struct.unpack(">II", data[p + 8:p + 16]) for p in range(12, 12 + 16 * struct.unpack(">H", data[4:6])[0], 16)}
                    long = struct.unpack(">h", data[tables[b"head"][0] + 50:tables[b"head"][0] + 52])[0]
                    at, size = tables[b"loca"]
                    self.places = struct.unpack(f">{size // (4 if long else 2)}{'I' if long else 'H'}", data[at:at + size // (4 if long else 2) * (4 if long else 2)])
            except Exception:
                self.places = None
        if self.places is None:
            return True
        cid = code if self.cids is None else self.cids.get(code, 0)
        return cid + 1 < len(self.places) and self.places[cid + 1] > self.places[cid]

    def code_for(self, ch):
        """The code that draws this letter, or None when the font doesn't have it."""
        if self.standing or self.step == 0:
            return None
        if self.back is None:
            self.back = {}
            for code, text in self.letters.items():
                if len(text) == 1:
                    self.back.setdefault(text, []).append(code)
        best = None
        for code in self.back.get(ch, ()):
            if self._has(code) and (self.width(code) > 0 or ch in "\u0300\u0301\u0302\u0303\u0304\u0323"):
                if code in self.used:
                    return code
                best = code if best is None else best
        return best

    def write(self, code):
        return code.to_bytes(self.step or 1, "big")

    @property
    def look(self):
        """Which of the app's own fonts is the most like this one."""
        name = self.name.lower().replace(" ", "")
        if "calibri" in name or "carlito" in name or "nfhlight" in name:
            family = "calibri"
        elif self.flags & 1 or any(x in name for x in ("courier", "mono", "consol", "typewriter", "cmtt")):
            family = "mono"
        elif any(x in name for x in ("arial", "helvet", "sans", "verdana", "tahoma", "segoe", "roboto", "gothic")):
            family = "sans"
        elif self.flags & 2 or any(x in name for x in ("times", "serif", "roman", "georgia", "garamond", "cambria", "caladea", "book", "cmr", "cmbx", "cmti", "minion", "palat",
                                                        "century", "constantia", "baskerville", "charter", "utopia", "tinos", "caslon", "bodoni")):
            family = "serif"
        else:
            family = "sans"
        bold = self.bold
        lean = any(x in name for x in ("italic", "oblique", "-it", "cmti", "slant")) or bool(self.flags & 64)
        mark = ("b" if bold else "") + ("i" if lean and family != "mono" else "")
        return family + ("-" + mark if mark else "")

    @property
    def bold(self):
        name = self.name.lower()
        try:
            heavy = float(_get(self.about, "/FontWeight") or 0) >= 600 or float(_get(self.about, "/StemV") or 0) >= 140
        except (TypeError, ValueError):
            heavy = False
        return any(x in name for x in ("bold", "black", "heavy", "semibold", "cmbx", "demi")) or bool(self.flags & 0x40000) or heavy


def _core_widths(name, flags):
    """How wide the letters are in the fonts every PDF program has."""
    from pypdf._codecs.core_font_metrics import CORE_FONT_METRICS
    low = name.lower()
    bold, lean = any(x in low for x in ("bold", "black")), any(x in low for x in ("italic", "oblique"))
    if "courier" in low or "mono" in low:
        key = "Courier" + ("-" + ("Bold" if bold else "") + ("Oblique" if lean else "") if bold or lean else "")
    elif "symbol" in low:
        key = "Symbol"
    elif "dingbat" in low:
        key = "ZapfDingbats"
    elif "times" in low or "serif" in low and "sans" not in low or flags & 2 and not ("arial" in low or "helvetica" in low):
        key = "Times-" + ({(0, 0): "Roman", (1, 0): "Bold", (0, 1): "Italic", (1, 1): "BoldItalic"}[(int(bold), int(lean))])
    else:
        key = "Helvetica" + ("-" + ("Bold" if bold else "") + ("Oblique" if lean else "") if bold or lean else "")
    found = CORE_FONT_METRICS.get(key)
    return getattr(found, "character_widths", None) or {}


class OwnFont:
    """One of the app's own small fonts (assets/pdf), for letters the file's font doesn't have."""
    folder, about = None, None

    @classmethod
    def ready(cls):
        if cls.about is None and cls.folder:
            with open(os.path.join(cls.folder, "fonts.json"), encoding="utf-8") as f:
                cls.about = json.load(f)
        return cls.about is not None

    def __init__(self, key):
        info = self.about[key]
        self.key, self.info, self.ref = key, info, None
        self.codes = {chr(u): g for u, g, _w in info["chars"]}
        self.widths = {g: w for _u, g, w in info["chars"]}
        self.scale, self.step, self.bold = 0.001, 2, key.endswith(("-b", "-bi"))

    def width(self, code):
        return self.widths.get(code, 500) * 0.001

    def code_for(self, ch):
        return self.codes.get(ch)

    def write(self, code):
        return code.to_bytes(2, "big")

    def put_in(self, writer):
        """Adds the font to the file, once."""
        if self.ref is None:
            with open(os.path.join(self.folder, self.key + ".ttf"), "rb") as f:
                data = f.read()
            info, name = self.info, "NFHPDF+" + self.info["name"]
            program = DecodedStreamObject()
            program.set_data(data)
            program[NameObject("/Length1")] = NumberObject(len(data))
            family = self.key.partition("-")[0]
            about = DictionaryObject({
                NameObject("/Type"): NameObject("/FontDescriptor"), NameObject("/FontName"): NameObject("/" + name),
                NameObject("/Flags"): NumberObject(32 + (1 if family == "mono" else 0) + (2 if family == "serif" else 0) + (64 if info["lean"] else 0)),
                NameObject("/FontBBox"): ArrayObject([NumberObject(x) for x in info["box"]]), NameObject("/ItalicAngle"): FloatObject(info["lean"]),
                NameObject("/Ascent"): NumberObject(info["up"]), NameObject("/Descent"): NumberObject(info["down"]), NameObject("/CapHeight"): NumberObject(info["capital"]),
                NameObject("/StemV"): NumberObject(140 if self.bold else 80), NameObject("/FontFile2"): writer._add_object(program.flate_encode())})
            widths = ArrayObject()
            for g, w in sorted(self.widths.items()):
                widths += [NumberObject(g), ArrayObject([NumberObject(w)])]
            kid = DictionaryObject({
                NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/CIDFontType2"), NameObject("/BaseFont"): NameObject("/" + name),
                NameObject("/CIDSystemInfo"): DictionaryObject({NameObject("/Registry"): TextStringObject("Adobe"), NameObject("/Ordering"): TextStringObject("Identity"),
                                                                NameObject("/Supplement"): NumberObject(0)}),
                NameObject("/FontDescriptor"): writer._add_object(about), NameObject("/DW"): NumberObject(500), NameObject("/W"): widths,
                NameObject("/CIDToGIDMap"): NameObject("/Identity")})
            rows, seen = [], set()
            for u, g, _w in info["chars"]:
                if g not in seen:
                    seen.add(g)
                    rows.append(f"<{g:04X}> <{u:04X}>")
            blocks = "\n".join(f"{len(rows[i:i + 100])} beginbfchar\n" + "\n".join(rows[i:i + 100]) + "\nendbfchar" for i in range(0, len(rows), 100))
            table = DecodedStreamObject()
            table.set_data(("/CIDInit /ProcSet findresource begin\n12 dict begin\nbegincmap\n/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def\n"
                            "/CMapName /Adobe-Identity-UCS def\n/CMapType 2 def\n1 begincodespacerange\n<0000> <FFFF>\nendcodespacerange\n" + blocks
                            + "\nendcmap\nCMapName currentdict /CMap defineresource pop\nend\nend").encode("ascii"))
            self.ref = writer._add_object(DictionaryObject({
                NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type0"), NameObject("/BaseFont"): NameObject("/" + name),
                NameObject("/Encoding"): NameObject("/Identity-H"), NameObject("/DescendantFonts"): ArrayObject([writer._add_object(kid)]),
                NameObject("/ToUnicode"): writer._add_object(table.flate_encode())}))
        return self.ref


# ---------------------------------------------------------------------------
# THE LETTERS ON A PAGE
# ---------------------------------------------------------------------------
class Look:
    """How letters are drawn: font, size, colour."""
    __slots__ = ("font", "name", "size", "fill", "mode", "more", "node")

    def __init__(self, font, name, size, fill, mode, more, node):
        self.font, self.name, self.size, self.fill, self.mode, self.more, self.node = font, name, size, fill, mode, more, node


class Glyph:
    """One letter on the page (sometimes two or three, such as 'fi')."""
    __slots__ = ("text", "code", "bytes", "move", "mat", "u", "u2", "v", "size", "show", "look", "n", "twins", "rise")

    def __init__(self, text, code, raw, move, mat, u, u2, v, size, show, look):
        self.text, self.code, self.bytes, self.move, self.mat, self.u, self.u2, self.v, self.size, self.show, self.look = text, code, raw, move, mat, u, u2, v, size, show, look
        self.n, self.twins = 0, None  # n: when it is drawn
        self.rise = 0.0  # small letters above or below the line (24th, m2): how much higher they stand than the line


class Show:
    """An order that draws letters."""
    __slots__ = ("node", "order", "items", "size", "head")

    def __init__(self, node, order, size, head):
        self.node, self.order, self.items, self.size, self.head = node, order, [], size, head


class Node:
    """The orders of a page, or of a drawing inside it (a "form")."""
    __slots__ = ("obj", "data", "orders", "means", "base", "parent", "order", "ends")

    def __init__(self, obj, data, means, base, parent=None, order=None):
        self.obj, self.data, self.means, self.base, self.parent, self.order = obj, data, means, base, parent, order
        self.orders = orders(data) if len(data) < MAX_ORDERS else []
        self.ends = 0


class Line:
    """Letters next to each other on one line."""
    __slots__ = ("glyphs", "text", "spots", "u", "u2", "v", "size", "angle", "ghost")

    def __init__(self, glyphs, angle, ghost):
        self.glyphs, self.angle, self.ghost = glyphs, angle, ghost
        self.u, self.u2 = glyphs[0].u, max(g.u2 for g in glyphs)
        main = [g for g in glyphs if not g.rise] or glyphs
        self.v, self.size = statistics.median(g.v for g in main), statistics.median(g.size for g in main)
        text, spots, before = [], [], None
        for g in glyphs:
            if before is not None and g.text[:1] != " " and text and text[-1] != " " and g.u - before.u2 > _gap(before, g):
                text.append(" ")
                spots.append((None, 0))
            for k, ch in enumerate(g.text):
                text.append(ch)
                spots.append((g, k))
            before = g if before is None or g.u2 > before.u2 - 0.01 * g.size else before
        self.text, self.spots = "".join(text), spots

    def corners(self, aside=0.0, under=0.24, over=0.82):
        """The four corners around the line on the page."""
        c, s, z = math.cos(math.radians(self.angle)), math.sin(math.radians(self.angle)), self.size
        return [(u * c - v * s, u * s + v * c) for u, v in ((self.u - aside * z, self.v - under * z), (self.u2 + aside * z, self.v - under * z),
                                                            (self.u2 + aside * z, self.v + over * z), (self.u - aside * z, self.v + over * z))]


def _gap(a, b):
    """From here on, the room between two letters counts as a space."""
    return 0.17 * max(a.size, b.size) if a.size and b.size else 1.0


class Words:
    """What you can tap and change: a line, or a paragraph of several lines."""
    __slots__ = ("lines", "text", "spots", "page", "n", "right", "even", "field")

    def __init__(self, lines, page):
        self.lines, self.page, self.n, self.field = lines, page, 0, None
        self.right, self.even = max(x.u2 for x in lines), False
        text, spots = "", []
        for k, line in enumerate(lines):
            if k and not (text.endswith("-") and line.text[:1].islower()):
                text += " "
                spots.append((k, None, 0))
            text += line.text
            spots += [(k, g, i) for g, i in line.spots]
        self.text, self.spots = text, spots

    @property
    def readable(self):
        return self.text.count("\ufffd") <= 0.2 * len(self.text) and not re.search("[\u0590-\u08ff\ufb1d-\ufdff\ufe70-\ufefc]", self.text)

    @property
    def size(self):
        return self.lines[0].size

    def box(self):
        """(left, bottom, right, top) on the page, in points."""
        corners = [p for x in self.lines for p in x.corners()]
        return min(p[0] for p in corners), min(p[1] for p in corners), max(p[0] for p in corners), max(p[1] for p in corners)


_COLOURS = {"g", "rg", "k", "sc", "scn"}


class _State:
    __slots__ = ("ctm", "tc", "tw", "tz", "tl", "font", "name", "size", "mode", "rise", "space", "fill", "gs", "line", "stroke_space", "stroke", "clear")

    def __init__(self, ctm):
        self.ctm, self.tc, self.tw, self.tz, self.tl, self.font, self.name, self.size, self.mode, self.rise = ctm, 0.0, 0.0, 1.0, 0.0, None, "", 0.0, 0, 0.0
        self.space = self.fill = self.gs = self.line = self.stroke_space = self.stroke = b""
        self.clear = False  # see-through ink: some scanning programs hide the words under the photo this way

    def copy(self):
        new = _State.__new__(_State)
        for slot in _State.__slots__:
            setattr(new, slot, getattr(self, slot))
        return new


def _numbers(args, n):
    out = [x if isinstance(x, float) else 0.0 for x in args[-n:]]
    return [0.0] * (n - len(out)) + out


class Page:
    """One page: its size, its letters, its boxes to fill in."""

    def __init__(self, doc, obj):
        self.doc, self.obj, self.found, self.shows, self.root = doc, obj, None, None, None
        self.photo = 0.0  # how much of the page is pictures: 1 for a scanned page
        self.version = 0  # goes up with every change, so the screen knows when to draw it again

    # ---- the paper
    def _rect(self, key):
        value, node, deep = None, self.obj, 0
        while node is not None and deep < 40:
            value = _get(node, key, ArrayObject)
            if value is not None:
                break
            node, deep = _get(node, "/Parent", DictionaryObject), deep + 1
        box = _floats(value, 4) if value is not None else None
        if box is None:
            return None
        box = min(box[0], box[2]), min(box[1], box[3]), max(box[0], box[2]), max(box[1], box[3])
        return box if box[2] - box[0] > 1 and box[3] - box[1] > 1 else None

    @property
    def box(self):
        media = self._rect("/MediaBox") or (0.0, 0.0, 612.0, 792.0)
        crop = self._rect("/CropBox")
        if crop:
            both = max(media[0], crop[0]), max(media[1], crop[1]), min(media[2], crop[2]), min(media[3], crop[3])
            if both[2] - both[0] > 1 and both[3] - both[1] > 1:
                return both
        return media

    @property
    def turn(self):
        value, node, deep = 0, self.obj, 0
        while node is not None and deep < 40:
            value = _get(node, "/Rotate")
            if value is not None:
                break
            node, deep = _get(node, "/Parent", DictionaryObject), deep + 1
        try:
            return int(value or 0) % 360 // 90 * 90
        except (TypeError, ValueError):
            return 0

    @property
    def size(self):
        """(width, height) as you see it."""
        a, b, c, d = self.box
        return (d - b, c - a) if self.turn in (90, 270) else (c - a, d - b)

    def seen(self, x, y):
        """A place on the page, counted from the top left corner of what you see."""
        a, b, c, d = self.box
        return {0: (x - a, d - y), 90: (y - b, x - a), 180: (c - x, y - b), 270: (d - y, c - x)}[self.turn]

    def place(self, x, y):
        """The other way round: from what you see to the page."""
        a, b, c, d = self.box
        return {0: (a + x, d - y), 90: (a + y, b + x), 180: (c - x, b + y), 270: (c - y, d - x)}[self.turn]

    def seen_box(self, box):
        """(left, top, right, bottom) of a box on the page, as you see it."""
        p, q = self.seen(box[0], box[1]), self.seen(box[2], box[3])
        return min(p[0], q[0]), min(p[1], q[1]), max(p[0], q[0]), max(p[1], q[1])

    # ---- reading
    def _means(self):
        node, deep = self.obj, 0
        while node is not None and deep < 40:
            found = _get(node, "/Resources", DictionaryObject)
            if found is not None:
                return found
            node, deep = _get(node, "/Parent", DictionaryObject), deep + 1
        return DictionaryObject()

    def contents(self):
        value = _get(self.obj, "/Contents")
        if isinstance(value, ArrayObject):
            parts = []
            for x in value:
                try:
                    parts.append(_stream(x.get_object()))
                except Exception:
                    pass
            return b"\n".join(parts)
        return _stream(value) if value is not None else b""

    def read(self):
        """Finds the letters, once."""
        if self.found is None:
            self.shows, self.glyphs, self.photo = [], [], 0.0
            data = self.contents()
            self.root, self.hidden = Node(self.obj, data, self._means(), ONE), False
            self._walk(self.root, 0, ())
            if self.photo < 0.02:  # unseen words with no photo under them: nobody can mean those
                self.glyphs = [x for x in self.glyphs if not x[1]]
            self.found = self._group()
        return self.found

    def forget(self):
        self.found = self.shows = self.root = None
        self.version += 1

    def _walk(self, node, deep, inside):
        fonts, forms = _get(node.means, "/Font", DictionaryObject) or {}, _get(node.means, "/XObject", DictionaryObject) or {}
        st, stack, data, doc = _State(node.base), [], node.data, self.doc
        tm = tlm = ONE
        marks, before = [], self.hidden
        for n, (name, args, start, end) in enumerate(node.orders):
            if name in ("Tj", "TJ", "'", '"'):
                if name in ("'", '"'):
                    if name == '"' and len(args) >= 3:
                        st.tw, st.tc = _numbers(args[:2], 2)
                    tlm = tm = _mul((1, 0, 0, 1, 0, -st.tl), tlm)
                if st.font is None or not args:
                    continue
                parts = args[-1] if name == "TJ" else [args[-1]]
                if isinstance(parts, list):
                    tm = self._letters(node, n, name, parts, st, tm, args)
            elif name == "Tm":
                tm = tlm = tuple(_numbers(args, 6))
            elif name == "Td":
                tlm = tm = _mul((1, 0, 0, 1, *_numbers(args, 2)), tlm)
            elif name == "TD":
                x, y = _numbers(args, 2)
                st.tl = -y
                tlm = tm = _mul((1, 0, 0, 1, x, y), tlm)
            elif name == "T*":
                tlm = tm = _mul((1, 0, 0, 1, 0, -st.tl), tlm)
            elif name == "BT":
                tm = tlm = ONE
            elif name == "Tf":
                if len(args) >= 2 and isinstance(args[-1], float):
                    st.name, st.size = str(args[-2]), args[-1]
                    st.font = doc.font(fonts, st.name)
            elif name == "q":
                stack.append(st.copy())
            elif name == "Q":
                if stack:
                    st = stack.pop()
            elif name == "cm":
                st.ctm = _mul(tuple(_numbers(args, 6)), st.ctm)
            elif name in ("Tc", "Tw", "TL", "Ts"):
                setattr(st, {"Tc": "tc", "Tw": "tw", "TL": "tl", "Ts": "rise"}[name], _numbers(args, 1)[0])
            elif name == "Tz":
                st.tz = _numbers(args, 1)[0] / 100
            elif name == "Tr":
                st.mode = int(_numbers(args, 1)[0]) % 8
            elif name in _COLOURS:
                st.fill = data[start:end] if name in ("g", "rg", "k") else st.space + b" " + data[start:end]
                if name in ("g", "rg", "k"):
                    st.space = b""
            elif name == "cs":
                st.space = st.fill = data[start:end]
            elif name in ("G", "RG", "K", "SC", "SCN"):
                st.stroke = data[start:end] if name in ("G", "RG", "K") else st.stroke_space + b" " + data[start:end]
            elif name == "CS":
                st.stroke_space = st.stroke = data[start:end]
            elif name == "w":
                st.line = data[start:end]
            elif name in ("BDC", "BMC", "EMC"):  # what stands on a layer that is switched off can't be seen
                if name == "EMC":
                    marks = marks[:-1]
                else:
                    marks.append(name == "BDC" and len(args) > 1 and args[0] == "OC" and isinstance(args[1], Name)
                                 and not doc.layer_shown(_get(_get(node.means, "/Properties", DictionaryObject), "/" + args[1])))
                self.hidden = before or any(marks)
            elif name == "BI":
                a, b, c, d = st.ctm[:4]
                self.photo += abs(a * d - b * c) / max(1.0, self.size[0] * self.size[1])
            elif name == "gs" and args:
                st.gs = data[start:end]
                ready = _get(_get(node.means, "/ExtGState", DictionaryObject), "/" + str(args[-1]), DictionaryObject)
                ink = _get(ready, "/ca") if ready is not None else None
                if isinstance(ink, (int, float)):
                    st.clear = ink < 0.02
                own = _get(ready, "/Font", ArrayObject) if ready is not None else None
                if own:
                    try:
                        st.font, st.size, st.name = doc.font_of(own[0]), float(own[1].get_object()), ""
                    except Exception:
                        pass
            elif name == "Do" and args and deep < 8:
                form = _get(forms, "/" + str(args[-1]))
                if isinstance(form, StreamObject) and str(_get(form, "/Subtype")) == "/Image":
                    a, b, c, d = st.ctm[:4]
                    self.photo += abs(a * d - b * c) / max(1.0, self.size[0] * self.size[1])
                elif isinstance(form, StreamObject) and str(_get(form, "/Subtype")) == "/Form" and id(form) not in inside and doc.layer_shown(_get(form, "/OC")):
                    matrix = _floats(_get(form, "/Matrix", ArrayObject), 6, ONE)
                    kid = Node(form, _stream(form), _get(form, "/Resources", DictionaryObject) or node.means, _mul(matrix, st.ctm), node, n)
                    self._walk(kid, deep + 1, (*inside, id(form)))
        self.hidden = before

    def _letters(self, node, n, name, parts, st, tm, args):
        """The letters of one order. Returns where the pen is afterwards."""
        font, size, tz, tc, tw = st.font, st.size, st.tz, st.tc, st.tw
        mode, ctm = 3 if st.clear and st.mode < 4 else st.mode, st.ctm
        look = Look(font, st.name, abs(size), st.fill, mode, (b"" if st.clear else st.gs, st.stroke, st.line), node)
        show = Show(node, n, size, (name, st.tw, st.tc) if name == '"' else (name,))
        a, b, c, d, e, f = _mul((tz, 0, 0, 1, 0, st.rise), _mul(tm, ctm))
        back = -1 if size < 0 else 1  # a size below zero turns the letters round
        long, high = math.hypot(a, b), math.hypot(c, d)
        # The way the letters run; upside down or mirrored text keeps its own way.
        angle = math.degrees(math.atan2(b * back, a * back)) if long > 1e-9 else 0.0
        near = round(angle * 2) / 2
        cos, sin = math.cos(math.radians(near)), math.sin(math.radians(near))
        tall = abs(size) * high * (abs(a * d - b * c) / (long * high) if long * high > 1e-12 else 1)
        mat, x = (a * back, b * back, c * back, d * back), 0.0  # x: in text space, before the stretch
        glyphs, width, letter, used, items = self.glyphs, font.width, font.letter, font.used, show.items
        for part in parts:
            if isinstance(part, float):
                items.append(part)
                x -= part / 1000 * size
                continue
            if not isinstance(part, bytes):
                continue
            pos = 0
            for code, length in font.split(part):
                raw = part[pos:pos + length]
                pos += length
                w = width(code) * size
                move = w + tc + (tw if length == 1 and code == 32 else 0.0)
                px, py = x * a + e, x * b + f
                u, v = px * cos + py * sin, py * cos - px * sin
                text = letter(code)
                used.add(code)
                glyph = Glyph(text, code, raw, move, mat, u, u + abs(w) * long, v, tall, show, look)
                items.append(glyph)
                if long > 1e-9 and tall > 0.4 and text and mode != 7 and not font.standing and not self.hidden:
                    glyph.n = len(glyphs)
                    glyphs.append((near, mode == 3, glyph))
                x += move
        self.shows.append(show)
        return _mul((1, 0, 0, 1, x * tz, 0), tm)

    # ---- lines and paragraphs
    def _group(self):
        kinds, self.loose = {}, []  # loose: spaces that belong to no words
        for near, ghost, g in self.glyphs:
            kinds.setdefault((near, ghost), []).append(g)
        lines = []
        for (angle, ghost), glyphs in kinds.items():
            glyphs.sort(key=lambda g: -g.v)
            row, top = [], None
            for g in glyphs:
                if row and top - g.v > 0.28 * min(g.size, row[-1].size):
                    lines += self._cut_row(row, angle, ghost)
                    row = []
                if not row:
                    top = g.v
                row.append(g)
            if row:
                lines += self._cut_row(row, angle, ghost)
        groups = self._paragraphs(self._columns(self._raised(lines)))
        for n, w in enumerate(groups):
            w.n = n
        return groups

    def _cut_row(self, row, angle, ghost):
        """Letters on the same line, cut where a table column or another block begins."""
        def twin(g, h):  # drawn twice, to look bold
            return g.text == h.text and abs(g.u - h.u) < 0.12 * g.size and abs(g.v - h.v) < 0.12 * g.size and g.text.strip()
        # First what is written in one go...
        row.sort(key=lambda g: g.n)
        runs = []
        for g in row:
            last = runs[-1][-1] if runs else None
            if last is not None and twin(g, last):
                last.twins = (last.twins or []) + [g]
            elif last is not None and -0.6 * g.size < g.u - last.u2 <= 0.95 * max(g.size, 1):
                runs[-1].append(g)
            else:
                runs.append([g])
        # ... then what stands behind each other. Words written over other words stay words of their own.
        runs.sort(key=lambda r: r[0].u)
        parts = []
        for run in runs:
            g, best = run[0], None
            for part in parts[-40:]:
                gap = g.u - part[1]
                if -0.35 * g.size < gap <= 0.95 * max(g.size, 1) and (best is None or abs(gap) < abs(g.u - best[1])):
                    best = part
            if best is None:
                over = next((part[0] for part in parts[-40:] if part[1] >= run[-1].u2 - 0.2 * g.size and part[0][0].u <= g.u + 0.2 * g.size), None)
                letters = [x for x in run if x.text.strip()]
                if over is not None and letters:
                    pairs = [next((h for h in over if twin(x, h)), None) for x in letters]
                    if None not in pairs:
                        for x, h in zip(letters, pairs):
                            h.twins = (h.twins or []) + [x]
                        continue
                    if not any(min(x.u2, h.u2) - max(x.u, h.u) > 0.35 * min(x.u2 - x.u, h.u2 - h.u) for x in letters for h in over if h.text.strip()):
                        over += letters  # it stands in a gap that was left for it (a ₦ from another font)
                        over.sort(key=lambda x: x.u)
                        continue
                parts.append([list(run), max(x.u2 for x in run)])
            else:
                best[0] += run
                best[1] = max(best[1], max(x.u2 for x in run))
        out = []
        for glyphs, _end in parts:
            now, spaces = [], 0
            for g in glyphs:
                blank = not g.text.strip()
                if spaces >= 3 and not blank and now:  # columns made with spaces
                    out.append(now)
                    now, spaces = [], 0
                if blank and not now:
                    self.loose.append((angle, g))
                    continue
                now.append(g)
                spaces = spaces + 1 if blank else 0
            if now:
                out.append(now)
        lines = []
        for glyphs in out:
            while glyphs and not glyphs[-1].text.strip():
                self.loose.append((angle, glyphs.pop()))
            if glyphs:
                lines.append(Line(glyphs, angle, ghost))
        return lines

    @staticmethod
    def _raised(lines):
        """Puts small raised (or lowered) letters into the line they belong to: 24th, m2, a mark for a footnote.
        On the page they stand on a line of their own, and would stay behind when the words around them move."""
        kinds, gone = {}, set()
        for x in lines:
            kinds.setdefault((x.angle, x.ghost), []).append(x)
        for group in kinds.values():
            small = [x for x in group if len(x.text) <= 12]
            if len(group) < 2 or not small:
                continue
            group.sort(key=lambda x: x.v)
            heights = [x.v for x in group]
            for x in small:
                best = None
                for line in group[bisect.bisect_left(heights, x.v - 3.2 * x.size):bisect.bisect_right(heights, x.v + 1.2 * x.size)]:
                    up = x.v - line.v
                    if line is x or id(line) in gone or x.size > 0.82 * line.size or not (0.12 * line.size < up < 0.66 * line.size or -0.36 * line.size < up < -0.04 * line.size):
                        continue
                    main = [g for g in line.glyphs if g.text.strip() and not g.rise]
                    if not main or not line.u - 0.2 * line.size - (x.u2 - x.u) <= x.u <= line.u2 + 0.16 * line.size:
                        continue
                    before = min((abs(x.u - g.u2) for g in main if g.u < x.u), default=9e9)
                    if before > 0.16 * line.size and not (x.u2 <= main[0].u + 0.05 * line.size and main[0].u - x.u2 < 0.2 * line.size):
                        continue
                    if any(min(g.u2, m.u2) - max(g.u, m.u) > 0.3 * min(g.u2 - g.u, m.u2 - m.u) for g in x.glyphs if g.text.strip() for m in main):
                        continue  # there is no room left for it: it only happens to stand near
                    if best is None or before < best[0]:
                        best = (before, line)
                if best is None:
                    continue
                line = best[1]
                for g in x.glyphs:
                    g.rise = g.v - line.v or 0.001
                line.__init__(sorted(line.glyphs + x.glyphs, key=lambda g: g.u), line.angle, line.ghost)
                gone.add(id(x))
        return [x for x in lines if id(x) not in gone]

    @staticmethod
    def _columns(lines):
        """Cuts lines between the columns of a table, also when the columns stand close to each other: there
        the words of more lines begin, or end, at exactly the same place."""
        kinds = {}
        for x in lines:
            kinds.setdefault((x.angle, x.ghost), []).append(x)
        out = []
        for group in kinds.values():
            starts, ends, spots = [], [], []  # (place, line, word before it)
            for k, x in enumerate(group):
                starts.append((x.u, k, ""))
                before, word, wide = None, "", 0.0
                for n, g in enumerate(x.glyphs):
                    if not g.text.strip():
                        continue
                    if before is not None and g.u - before.u2 > 0.1 * x.size:
                        if g.u - before.u2 > 0.33 * x.size and not wide:
                            code = g.look.font.code_for(" ")
                            wide = max(0.33, 1.3 * (g.look.font.width(code) if code is not None else 0.25))
                        spots.append((k, n, before.u2, g.u, word, g.u - before.u2 > (wide or 9) * x.size))
                        starts.append((g.u, k, word))
                        ends.append((before.u2, k, word))
                        word = ""
                    word, before = word + g.text, g
                ends.append((x.u2, k, word))
            starts.sort()
            ends.sort()
            heights = sorted({round(x.v, 1) for x in group})

            def reach(x):
                """Two rows up and down."""
                n = bisect.bisect_left(heights, round(x.v, 1))
                away = [abs(h - x.v) for h in heights[max(0, n - 4):n + 5] if abs(h - x.v) > 0.6 * x.size]
                return max(4.0 * x.size, 2.4 * min(away, default=0.0))

            def same(table, u, k, word):
                """How many other lines near this one have the same place, after another word."""
                a, b = bisect.bisect_left(table, (u - 0.12, -1, "")), bisect.bisect_right(table, (u + 0.12, 1 << 30, ""))
                return len({j for _u, j, other in table[a:b] if j != k and other != word and abs(group[j].v - group[k].v) < far})
            cuts = {}
            for k, n, end, start, word, wide in spots:
                far = reach(group[k])
                left, right = same(ends, end, k, word), same(starts, start, k, word)
                if left >= 2 and right >= 2 or wide and (left >= 2 or right >= 2):
                    cuts.setdefault(k, []).append(n)
            for k, x in enumerate(group):
                if k not in cuts:
                    out.append(x)
                    continue
                at = 0
                for n in [*cuts[k], len(x.glyphs)]:
                    part = x.glyphs[at:n]
                    at = n
                    while part and not part[-1].text.strip():
                        part.pop()
                    if part:
                        out.append(Line(part, x.angle, x.ghost))
        return out

    def _paragraphs(self, lines):
        """Joins the lines of running text."""
        lines.sort(key=lambda x: (x.angle, x.ghost, -x.v, x.u))
        rows = {}
        for x in lines:
            rows.setdefault((x.angle, x.ghost), []).append(x)
        out = []
        for _kind, group in rows.items():
            nexts, taken = {}, set()
            for i, x in enumerate(group):
                if len(x.text) < 18:
                    continue
                column = [y.u2 for y in group if abs(y.u - x.u) < 1.2 * x.size and abs(y.size - x.size) < 0.1 * x.size and abs(y.v - x.v) < 40 * x.size]
                limit = max(column, default=x.u2)
                best = None
                for j in range(i + 1, len(group)):
                    y = group[j]
                    down = x.v - y.v
                    if down < 0.8 * x.size:
                        continue
                    if down > 2.2 * x.size:
                        break
                    if j in taken or abs(y.size - x.size) > 0.08 * x.size:
                        continue
                    if -0.6 * x.size <= x.u - y.u <= 5 * x.size and (best is None or down < best[0] + 0.3 * x.size and abs(y.u - x.u) < abs(group[best[1]].u - x.u)):
                        best = (down, j)
                if best is None:
                    continue
                y = group[best[1]]
                word = next((s for s in y.text.split(" ") if s), "")
                wide = (y.u2 - y.u) * len(word) / max(1, len(y.text))
                full = x.u2 + wide + 0.3 * x.size > limit
                indent = x.u - y.u > 0.6 * x.size
                fresh = re.match(r"(?:[•▪◦●○■□➢✓❖*–-]|\(?\d{1,3}[.)]|\(?[A-Za-z][.)])\s", y.text) is not None
                beside = [z for z in group if z is not y and abs(z.v - y.v) < 0.4 * y.size]
                if indent and i in taken:
                    continue  # only the first line of a paragraph stands further in
                if full and not fresh and (not beside or len(x.text) > 28 and len(y.text) > 8 and not any(z.u2 < y.u for z in beside if z.u2 - z.u < 12 * z.size)):
                    nexts[i] = best
                    taken.add(best[1])
            starts = [i for i in range(len(group)) if i not in taken]
            while starts:
                k = starts.pop(0)
                chain, step = [group[k]], None
                while k in nexts:
                    down, k = nexts[k]
                    if step is not None and abs(down - step) > 0.14 * step:
                        starts.append(k)  # another distance between the lines: another paragraph
                        break
                    step = step or down
                    chain.append(group[k])
                out.append(self._as_words(chain))
        out.sort(key=lambda w: (-round(w.lines[0].v / 3), w.lines[0].u) if w.lines[0].angle == 0 else (9e9, w.lines[0].u))
        return out

    def _as_words(self, chain):
        words = Words(chain, self)
        full = chain[:-1]
        words.even = len(full) >= 2 and max(x.u2 for x in full) - min(x.u2 for x in full) < 0.12 * chain[0].size
        return words

    def at(self, x, y, reach=6.0):
        """The words at a place on the page (or very near to it)."""
        best = None
        for w in self.read():
            a, b, c, d = w.box()
            off = max(a - x, 0, x - c), max(b - y, 0, y - d)
            away = math.hypot(*off)
            if away <= reach:
                if away == 0 and len(w.lines) > 1:  # in a paragraph: near one of its lines
                    away = 0.01
                key = (away, (c - a) * (d - b))
                if best is None or key < best[0]:
                    best = (key, w)
        return best[1] if best else None


# ---------------------------------------------------------------------------
# CHANGING WORDS
# ---------------------------------------------------------------------------
class _Cell:
    """A letter of the new text: one that stays (glyph), or a new one."""
    __slots__ = ("text", "glyph", "like", "k", "font", "code", "wide", "narrow")

    def __init__(self, text, glyph, like, k=None):
        self.text, self.glyph, self.like, self.k = text, glyph, like, k  # like: the line it stands on, or the letter a new one copies
        self.font, self.code, self.wide, self.narrow = None, None, 0.0, 1.0


class _Word:
    __slots__ = ("cells", "wide", "at", "gap", "stuck")

    def __init__(self, stuck=False):
        self.cells, self.wide, self.at, self.gap = [], 0.0, [], None
        self.stuck = stuck  # goes on from the word before it without a space (the second half of cloud-function)


class Change:
    """New words in the place of old ones."""

    def __init__(self, doc, words, new, move=(0.0, 0.0), grow=1.0, fill=None, bold=None, under=False):
        self.doc, self.words, self.page, self.under = doc, words, words.page, under
        self.move, self.grow, self.fill, self.bold = move, grow, fill, bold
        self.first = words.lines[0]
        self.angle = self.first.angle
        self.whole = move != (0.0, 0.0) or grow != 1.0 or fill is not None or bold is not None or under or self.first.ghost
        self.gone, self.drawn, self.shrunk = [], [], False
        self.plan(new)

    # ---- what stays and what is new
    def plan(self, new):
        old, spots = self.words.text, self.words.spots
        a = 0
        while a < min(len(old), len(new)) and old[a] == new[a]:
            a += 1
        z = 0
        while z < min(len(old), len(new)) - a and old[-1 - z] == new[-1 - z]:
            z += 1
        # Never cut through two letters that are drawn as one.
        while 0 < a < len(spots) and spots[a][1] is not None and spots[a][2] > 0:
            a -= 1
        while 0 < z and spots[len(old) - z][1] is not None and spots[len(old) - z][2] > 0:
            z -= 1
        z = min(z, len(new) - a)
        self.a, self.z, self.old_end = a, z, len(old) - z
        cells = []

        def stay(i, j):
            k = i
            while k < j:
                line, g, _part = spots[k]
                if g is None:
                    cells.append(_Cell(" ", None, line, k))
                    k += 1
                else:
                    cells.append(_Cell(g.text, g, line, k))
                    k += len(g.text)
        stay(0, a)
        there = [spots[k][1] for k in range(a, self.old_end) if spots[k][1] is not None and spots[k][1].text.strip()]
        fresh, raised = new[a:len(new) - z], next((g for g in there if g.rise), None)
        near = next((g for g in there if not g.rise), None)
        if near is None and raised is not None and 0 < len(fresh) <= 3 and " " not in fresh and "\n" not in fresh:
            near = raised  # only the small letters are others now: 23th becomes 23rd
        near = near or next((spots[k][1] for k in range(a - 1, -1, -1) if spots[k][1] is not None and spots[k][1].text.strip() and not spots[k][1].rise), None)
        near = near or next((g for _l, g, _k in spots if g is not None and not g.rise), None) or next(g for _l, g, _k in spots if g is not None)
        small = set()
        if raised is not None and raised.rise > 0:  # another date: its small letters stay small
            small = {k for m in re.finditer(r"(?<=\d)(?:st|nd|rd|th)\b", new) for k in range(*m.span())}
        for k, ch in enumerate(fresh, a):
            cells.append(_Cell(ch, None, raised if k in small else near))
        stay(len(old) - z, len(old))
        self.near = near
        self.lay_out(self.as_words(cells))

    def as_words(self, cells):
        """Cells between the spaces; None stands for a line break you typed."""
        out, now = [], None
        for c in cells:
            if c.text == "\n":
                now = None
                out.append(None)
            elif not c.text.strip():
                now = None
                if out and out[-1] is not None:
                    out[-1].gap = (out[-1].gap or 0) + 1
            else:
                if now is None:
                    now = _Word()
                    out.append(now)
                elif len(now.cells) > 2 and now.cells[-1].text == "-" and now.cells[-2].text.isalpha() and c.text.isalpha() and len(self.words.lines) > 1:
                    now = _Word(True)
                    out.append(now)
                now.cells.append(c)
        for w in out:
            if w is not None:
                self.measure(w)
        return out

    def measure(self, word):
        """Gives every new letter a font that has it, and tells how wide the word is."""
        restyle = self.bold is not None or self.first.ghost
        fresh = [c for c in word.cells if c.glyph is None or restyle]
        if fresh:
            for c in fresh:
                look = c.like.look if c.glyph is None else c.glyph.look
                c.font = look.font
                c.code = look.font.code_for(c.text) if not restyle else None
            if any(c.code is None for c in fresh):  # one font for the whole word
                cells = []
                for c in word.cells:
                    source = c.glyph if c.glyph is not None else c.like
                    if c.glyph is not None and not self.first.ghost and any(not self.doc.has_letter(source.look.font, ch) for ch in c.text):
                        cells.append(c)
                        continue
                    for ch in c.text:  # 'fi' becomes two letters again
                        new = _Cell(ch, None, source)
                        new.font, new.code, new.narrow = self.doc.stand_in(source.look.font, ch, self.bold)
                        cells.append(new)
                word.cells = cells
        x, before, at = 0.0, None, []
        for c in word.cells:
            if c.glyph is not None and before is not None and before.glyph is not None and c.like == before.like and c.k == before.k + len(before.text):
                x = at[-1] + (c.glyph.u - before.glyph.u) * self.grow
                if x < at[-1] - 0.5 * c.glyph.size:
                    x = at[-1] + before.wide
            at.append(x)
            c.wide = self.how_wide(c)
            x += c.wide
            before = c
        word.at, word.wide = at, x

    def how_wide(self, c):
        if c.glyph is not None:
            g = c.glyph
            return (g.u2 - g.u) * self.grow
        g = c.like
        stretch = math.hypot(g.mat[0], g.mat[1])
        return c.font.width(c.code) * g.look.size * stretch * c.narrow * self.grow

    # ---- where everything goes
    def neighbours(self, a, b):
        """True when word b came right behind word a on the same line, and both are still whole there."""
        last, first = a.cells[-1], b.cells[0]
        if last.glyph is None or first.glyph is None or last.like != first.like:
            return False
        end = last.k + len(last.text)
        return end <= first.k and not self.words.text[end:first.k].strip()

    def ended_here(self, now, w):
        """True when a line holds what it always held, and this word always began the next one."""
        first = w.cells[0]
        if first.glyph is None or first.like == 0:
            return False
        k, many = first.like - 1, 0
        for item in now:
            for c in item[0].cells:
                if c.glyph is None or c.like != k:
                    return False
                many += 1
        line = self.words.lines[k]
        return many == sum(1 for g in line.glyphs if g.text.strip()) and first.glyph is next((g for g in self.words.lines[k + 1].glyphs if g.text.strip()), None)

    def usual_gap(self):
        """The room between two words in this text."""
        gaps, lines = [], self.words.lines[-1:] if self.words.even else self.words.lines
        for line in lines:
            before = None
            for g in line.glyphs:
                if g.text.strip():
                    if before is not None and (g.u - before.u2 > _gap(before, g)):
                        gaps.append(g.u - before.u2)
                    before = g
        if gaps:
            return statistics.median(gaps) * self.grow
        g, font = self.near, self.near.look.font
        code = font.code_for(" ") if hasattr(font, "code_for") else None
        wide = font.width(code) if code is not None else 0.27
        return max(0.18, min(0.6, wide)) * g.size * self.grow

    def side(self):
        """Which side of the words stays in its place when they get longer: the left, the right or the middle."""
        me, votes = self.words, {"left": 0, "right": 0, "middle": 0}
        line = me.lines[0]
        a, b, c = line.u, line.u2, (line.u + line.u2) / 2
        for w in self.page.read():
            for x in w.lines:
                if x is line or x.angle != line.angle or abs(x.size - line.size) > 0.3 * line.size or abs(x.v - line.v) > 14 * line.size:
                    continue
                if abs(x.v - line.v) < 0.5 * line.size:
                    continue
                left, right, middle = abs(x.u - a) < 0.7, abs(x.u2 - b) < 0.7, abs((x.u + x.u2) / 2 - c) < 0.7
                if left and right:
                    continue
                votes["left"] += left
                votes["right"] += right
                votes["middle"] += middle and not left and not right
        if votes["right"] > votes["left"] and votes["right"] >= votes["middle"]:
            return "right"
        if votes["middle"] > votes["left"]:
            return "middle"
        if line.angle == 0 and not votes["left"]:
            box = self.page.box
            if abs(c - (box[0] + box[2]) / 2) < 2 and a - box[0] > 90:
                return "middle"
        return "left"

    def room(self, line):
        """How far to the right a single line may go."""
        c, s = math.cos(math.radians(line.angle)), math.sin(math.radians(line.angle))
        box = self.page.box
        ends = [x * c + y * s for x in (box[0], box[2]) for y in (box[1], box[3])]
        lefts = [x.u for w in self.page.read() for x in w.lines if x.angle == line.angle]
        low, high = min(ends), max(ends)
        edge = min(60.0, max(14.0, min(lefts, default=low + 40) - low)) * 0.7
        right, left = high - edge, low + edge
        mine = set(map(id, self.words.lines))
        for w in self.page.read():
            for x in w.lines:
                if id(x) in mine or x.angle != line.angle or abs(x.v - line.v) > 0.75 * max(x.size, line.size):
                    continue
                if x.u > line.u + 0.1:
                    right = min(right, x.u - 0.35 * line.size)
                if x.u2 < line.u2 - 0.1:
                    left = max(left, x.u2 + 0.35 * line.size)
        return left, max(right, line.u2)

    def free_below(self, line, step):
        """True when nothing stands on the next line under these words."""
        for w in self.page.read():
            for x in w.lines:
                if x.angle == line.angle and x not in self.words.lines and 0.3 * step < line.v - x.v < 1.6 * step and x.u < line.u + 30 * line.size and x.u2 > line.u:
                    return False
        box = self.page.box
        return line.angle != 0 or line.v - step > box[1] + 14

    def lay_out(self, words):
        me, grow = self.words, self.grow
        lines, gap, size = me.lines, self.usual_gap(), self.first.size * grow
        if len(lines) == 1 and None not in words:
            self.one_line([w for w in words if w], gap)
            return
        # Running text: the words flow from line to line. Nothing before the first change moves.
        steps = [a.v - b.v for a, b in zip(lines, lines[1:])]
        usual = statistics.median(steps) if steps else 1.2 * self.first.size
        step, top = usual * grow, lines[0].v + (0.72 * self.first.size * (1 - grow) if self.shrunk else 0.0)
        lefts = [x.u for x in lines]
        left_rest = min(lefts[1:]) if len(lefts) > 1 else lefts[0]
        limit = me.right + (0.25 if grow == 1.0 else 0.1) * self.first.size
        if len(lines) == 1:
            limit = self.room(self.first)[1]
        begin = 0 if self.whole or not self.a else me.spots[self.a - 1][0]
        flowing = [w for w in words if w is None or not all(c.glyph is not None and c.like < begin for c in w.cells)]

        def flow(narrow):
            rows, now, x = [], [], None
            for w in flowing:
                if w is None:
                    rows.append((now, True))
                    now, x = [], None
                    continue
                start = (lefts[0] if begin + len(rows) == 0 else left_rest) if x is None else x - (now[-1][2] if w.stuck and now else 0.0)
                if now and self.neighbours(now[-1][0], w):
                    before = now[-1]
                    start = before[1] + (before[0].at[-1] + (w.cells[0].glyph.u - before[0].cells[-1].glyph.u) * grow) * narrow
                if now and (start + w.wide * narrow > limit or narrow == 1.0 and self.ended_here(now, w)):
                    rows.append((now, False))
                    now, start = [], left_rest
                space = gap * narrow * max(1, min(w.gap or 1, 2))
                now.append([w, start, space])
                x = start + w.wide * narrow + space
            rows.append((now, True))
            return rows
        rows, narrow, most = flow(1.0), 1.0, len(lines) - begin
        if len(rows) > most and (grow == 1.0 or self.shrunk) and not self.free_under(len(rows) - most, usual, left_rest):
            # No room for one more line: letters a little closer, or else a little smaller.
            if not self.shrunk:
                for n in (0.97, 0.94, 0.91, 0.88):
                    tried = flow(n)
                    if len(tried) <= most:
                        rows, narrow = tried, n
                        break
            if narrow == 1.0 and len(rows) * step > len(lines) * usual + 0.01 and grow > 0.62:
                self.shrunk = self.whole = True
                self.grow = round(grow - 0.04, 2)
                for w in words:
                    if w is not None:
                        self.measure(w)
                self.lay_out(words)
                return
        out = [None] * begin + rows
        # The lines before the first change, and those that come out the same, are left alone.
        moved = {}
        for k in range(begin, len(out)):
            row, last = out[k]
            v = lines[k].v if k < len(lines) and grow == 1.0 else top - k * step if grow != 1.0 or not steps else lines[-1].v - (k - len(lines) + 1) * step
            same = (k < len(lines) and not self.whole and narrow == 1.0 and row and all(c.glyph is not None and c.like == k for item in row for c in item[0].cells)
                    and sum(len(item[0].cells) for item in row) == sum(1 for g in lines[k].glyphs if g.text.strip()))
            if same:
                continue
            if me.even and not last and len(row) > 1 and row:
                spare = me.right - (row[-1][1] + row[-1][0].wide * narrow)
                many = sum(1 for item in row[1:] if not item[0].stuck)
                if many and -0.5 * size < spare < 0.35 * (me.right - left_rest):
                    n = 0
                    for item in row[1:]:
                        n += not item[0].stuck
                        item[1] += spare * n / many
            moved[k] = (row, v)
        kept, staying = set(), {}
        for k, (row, v) in moved.items():
            if k < len(lines) and not self.whole and narrow == 1.0:
                staying[k] = {n for n, item in enumerate(row) if self.unmoved(item[0], item[1], k)}
                kept |= self.stay(row, staying[k])
        for k, line in enumerate(lines):
            if k in moved or k >= len(out):
                row = moved[k][0] if k in moved else []
                self.take_out([g for g in line.glyphs if id(g) not in kept], line, row[-1][1] + row[-1][0].wide if row else line.u2)
        for k, (row, v) in moved.items():
            self.put_down(row, v, narrow, staying.get(k, ()))

    def free_under(self, many, step, left):
        """True when nothing stands where a paragraph would go on."""
        last, right = self.words.lines[-1], self.words.right
        if last.angle == 0 and last.v - many * step < self.page.box[1] + 16:
            return False
        for w in self.page.read():
            if w is not self.words:
                for x in w.lines:
                    if x.angle == last.angle and x.u < right and x.u2 > left and 0.3 * step < last.v - x.v < (many + 0.75) * step:
                        return False
        return True

    def blanks(self, word):
        """The spaces that stand behind a word in the file (not every file has them: often it is only a gap)."""
        last, out = word.cells[-1], []
        if last.glyph is not None:
            for _line, g, _part in self.words.spots[last.k + len(last.text):]:
                if g is not None and g.text.strip():
                    break
                if g is not None:
                    out.append(g)
        return out

    def stay(self, row, stays):
        """The letters (and the spaces behind them) that are left where they are."""
        kept = set()
        for n in stays:
            word = row[n][0]
            kept |= {id(c.glyph) for c in word.cells}
            after = row[n + 1][1] if n + 1 < len(row) else 1e9
            kept |= {id(g) for g in self.blanks(word) if g.u < after}
        return kept

    def unmoved(self, word, x, k):
        """True for a word that stays exactly where it is: it is not drawn again."""
        return all(c.glyph is not None and c.like == k and abs(c.glyph.u - x - at) < 0.02 for c, at in zip(word.cells, word.at))

    def one_line(self, words, gap):
        line = self.first
        side = "left" if self.whole and self.grow == 1.0 else self.side()
        x, places = line.u, []
        for n, w in enumerate(words):
            if n:
                before = words[n - 1]
                if w.stuck:
                    pass
                elif self.neighbours(before, w):
                    x += max(0.0, (w.cells[0].glyph.u - before.cells[-1].glyph.u2) * self.grow)
                else:
                    x += gap * max(1, min(before.gap or 1, 4))
            places.append([w, x])
            x += w.wide
        wide = x - line.u
        left, right = self.room(line)
        if side == "left":
            space = right - line.u
        elif side == "right":
            space = line.u2 - left
        else:
            space = 2 * min(right - (line.u + line.u2) / 2, (line.u + line.u2) / 2 - left)
        space = max(space, line.u2 - line.u)
        squeeze = 1.0
        if wide > space + 0.01 and self.move == (0.0, 0.0):
            step = 1.2 * line.size * self.grow
            if space / wide < 0.8 and side == "left" and len(places) > 1 and space > 7 * line.size and self.free_below(line, step):
                self.wrap(places, gap, space, line, step)
                return
            squeeze = max(0.55, space / wide)
        start = line.u if side == "left" else line.u2 - wide * squeeze if side == "right" else (line.u + line.u2 - wide * squeeze) / 2
        places = [[w, start + (x - line.u) * squeeze] for w, x in places]
        stays = set() if self.whole or squeeze != 1.0 else {n for n, (w, x) in enumerate(places) if self.unmoved(w, x, 0)}
        kept = self.stay(places, stays)
        self.take_out([g for g in line.glyphs if id(g) not in kept], line, start + wide * squeeze)
        self.put_down(places, line.v, squeeze, stays)

    def wrap(self, places, gap, space, line, step):
        """A single line that got too long goes on under itself."""
        rows, now, x = [], [], line.u
        for w, _x in places:
            if now and x + w.wide > line.u + space:
                rows.append(now)
                now, x = [], line.u
            now.append([w, x])
            x += w.wide + gap
        rows.append(now)
        self.take_out(line.glyphs, line, line.u + space)
        for k, row in enumerate(rows):
            self.put_down(row, line.v - k * step, 1.0)

    def take_out(self, glyphs, line, end):
        for g in glyphs:
            self.gone.append(g)
            self.gone += g.twins or []
        for angle, g in self.page.loose:  # spaces that stood behind the words: they would now stand inside them
            if angle == line.angle and abs(g.v - line.v) < 0.3 * line.size and line.u - 1 < g.u < end - 0.05 * line.size:
                self.gone.append(g)

    def put_down(self, row, v, squeeze, stays=()):
        """Remembers what has to be drawn: [(font, code, letter it looks like, u, v, stretch)]. Letters that were
        drawn twice or more (to look bold, or with an edge) are drawn as often again, one layer after the other."""
        cells = []
        for n, (w, x, *_space) in enumerate(row):
            if n in stays:
                continue
            if n and n - 1 not in stays and not w.stuck:  # a space, so other programs read separate words too
                before, start = row[n - 1][:2]
                old = self.blanks(before)[:1] if self.neighbours(before, w) else []
                last = before.cells[-1]
                like = last.glyph if last.glyph is not None else last.like
                font = like.look.font if last.glyph is not None else last.font
                code = font.code_for(" ") if not old else None
                space = _Cell(" ", old[0] if old else None, last.like if old else like)
                space.font, space.code = font, code
                if old or code is not None:
                    cells.append((space, start + before.wide * squeeze))
            cells += [(c, x + at * squeeze) for c, at in zip(w.cells, w.at)]
        many = max((len((c.glyph or c.like).twins or []) for c, _u in cells), default=0)
        for layer in range(many + 1):
            for c, u in cells:
                first = c.glyph if c.glyph is not None else c.like
                if layer > len(first.twins or []):
                    continue
                g = sorted([first, *first.twins], key=lambda x: x.n)[layer] if first.twins else first
                push = (g.u - first.u) * self.grow
                if c.glyph is not None:
                    self.drawn.append((g.look.font, g.code, g, u + push, v + (g.v - self.words.lines[c.like].v) * self.grow, squeeze, True))
                else:
                    self.drawn.append((c.font, c.code, g, u + push, v + (g.v - first.v + first.rise) * self.grow, squeeze * c.narrow, False))


def _hex(raw):
    return "<" + raw.hex().upper() + ">"


class Pdf:
    """A PDF file whose words, boxes and pages can be changed."""
    kind = "pdf"

    def __init__(self, data, password=""):
        try:
            reader = PdfReader(io.BytesIO(data), strict=False)
            locked = reader.is_encrypted
            opened = reader.decrypt(password or "") if locked else 1
        except OfficeError:
            raise
        except Exception as ex:
            raise OfficeError("This PDF is damaged and can't be opened.") from ex
        if not opened:
            raise NeedsPassword("This PDF is locked with a password." if not password else "That is not the password of this PDF.")
        self.unlocked = bool(password)
        self.read_only = ""
        if locked and int(opened) == 1:
            try:
                allowed = int(reader.user_access_permissions or 0)
                if not allowed & 8:
                    self.read_only = "The one who made this PDF locked it against changes."
            except Exception:
                pass
        try:
            self.writer = PdfWriter(clone_from=reader)
            root = self.writer._root_object
            pages = [p for p in self.writer.pages]
            if not pages:
                raise OfficeError("There are no pages in this PDF.")
            if len(pages) > MAX_PAGES:
                raise OfficeError(f"This PDF has {len(pages):,} pages. That is too much for a phone.")
        except OfficeError:
            raise
        except Exception as ex:
            raise OfficeError("Something in this PDF is broken, so it can't be changed here.") from ex
        self.fonts, self.own, self.slim, self.history, self.details, self.layers = {}, {}, {}, [], None, None
        self.pages = [Page(self, p) for p in pages]
        form = _get(root, "/AcroForm", DictionaryObject)
        self.form = form if form is not None and (_get(form, "/Fields", ArrayObject) or None) else None
        self.signed = self.form is not None and any(str(_get(f.get_object(), "/FT")) == "/Sig" and _get(f.get_object(), "/V") is not None
                                                    for f in list(_get(self.form, "/Fields", ArrayObject))[:200] if hasattr(f.get_object(), "get"))

    # ---- fonts
    def font(self, fonts, name):
        try:
            raw = fonts.raw_get("/" + name) if hasattr(fonts, "raw_get") else fonts.get("/" + name)
        except KeyError:
            raw = None
        return self.font_of(raw) if raw is not None else None

    def font_of(self, raw):
        key = raw.idnum if isinstance(raw, IndirectObject) else id(raw)
        if key not in self.fonts:
            try:
                obj = raw.get_object()
                self.fonts[key] = Font(obj) if isinstance(obj, DictionaryObject) else None
            except RecursionError:
                raise
            except Exception:
                self.fonts[key] = None
        return self.fonts[key]

    def stand_in(self, font, ch, bold=None):
        """(font, code, how much narrower) of a font like this one that has the letter."""
        if not OwnFont.ready():
            raise OfficeError("The letters for this change are missing in the app.")
        key = font.key if isinstance(font, OwnFont) else font.look
        if bold is not None:
            family, _dash, mark = key.partition("-")
            mark = ("b" if bold else "") + ("i" if "i" in mark else "")
            key = family + ("-" + mark if mark else "")
        for k in (key, "sans-b" if "b" in key.partition("-")[2] else "sans", "sans"):
            if k not in OwnFont.about:
                continue
            own = self.own.get(k)
            if own is None:
                own = self.own[k] = OwnFont(k)
            code = own.code_for(ch)
            if code is not None:
                return own, code, self._narrow(font, own) if bold is None or bold == font.bold else 1.0
        own = self.own["sans"]
        return own, own.code_for("?"), 1.0

    def has_letter(self, font, ch):
        return OwnFont.ready() and any(chr(row[0]) == ch for row in OwnFont.about[font.look if font.look in OwnFont.about else "sans"]["chars"])

    def _narrow(self, font, own):
        key = (id(font), own.key)
        if key not in self.slim:
            ratios = []
            for code, ch in getattr(font, "letters", {}).items():
                mine = own.code_for(ch) if len(ch) == 1 and ch.isalnum() else None
                w = font.width(code) if mine is not None else 0
                if w > 0.05 and (font.file is None or code in font.used or code in font.told):
                    ratios.append(w / own.width(mine))
            self.slim[key] = max(0.65, min(1.3, statistics.median(ratios))) if len(ratios) >= 5 else 1.0
        return self.slim[key]

    # ---- reading
    def words(self, i):
        try:
            return self.pages[i].read()
        except (RecursionError, MemoryError):
            self.pages[i].found = []
            return []

    def find(self, text, most=60, stop=None):
        """[(page, words)] with this text in them."""
        text, out = " ".join(text.lower().split()), []
        for i in range(len(self.pages)):
            if stop and stop():
                break
            for w in self.words(i):
                if text and text in w.text.lower():
                    out.append((i, w))
                    if len(out) >= most:
                        return out
        return out

    # ---- changing words
    def _check(self):
        if self.read_only:
            raise OfficeError(self.read_only)

    def change(self, i, words, new, paper=(1.0, 1.0, 1.0), boxes=None, **how):
        """New words in the place of old ones; how: move, grow, fill, bold (see Change), under: hide what is
        under the words. On a photo the old words are covered: paper is the colour for that, boxes are the
        places to cover, one for every line (or None)."""
        self._check()
        page = self.pages[i]
        new = new.replace("\r\n", "\n").replace("\r", "\n").replace("\t", " ").strip()
        if new == words.text and not how:
            return None
        if not words.readable and new:
            raise OfficeError("The letters here can't be read by the app, so they can't be changed. You can take them out and write new ones.")
        if not new:
            gone = [g for line in words.lines for g in line.glyphs]
            self._apply(page, gone + [t for g in gone for t in g.twins or []], [], words, None, paper, boxes)
            return None
        c = Change(self, words, new, **how)
        self._apply(page, c.gone, c.drawn, words, c, paper, boxes)
        return self._again(page, words, new, c)

    def _again(self, page, words, new, c):
        """The changed words, found again on the page."""
        first = words.lines[0]
        u, v = c.drawn[0][3:5] if c.drawn else (first.u, first.v)
        cos, sin = math.cos(math.radians(first.angle)), math.sin(math.radians(first.angle))
        u, v = u + 0.2, v + 0.2 * first.size
        x, y = u * cos - v * sin + c.move[0], u * sin + v * cos + c.move[1]
        want = re.sub(r"\s+", "", new)
        near = sorted(page.read(), key=lambda w: (re.sub(r"\s+", "", w.text) != want, _away(w.box(), x, y)))
        return near[0] if near else None

    def _apply(self, page, gone, drawn, words, c=None, paper=None, boxes=None):
        """Takes letters out of the orders of a page and draws new ones."""
        cuts, before = {}, self._keep(page)
        for g in gone:
            cuts.setdefault(id(g.show), (g.show, set()))[1].add(id(g))
        changes = {}
        for show, ids in cuts.values():
            node = show.node
            _name, _args, start, end = node.orders[show.order]
            changes.setdefault(id(node), (node, []))[1].append((start, end, self._without(show, ids)))
        home, cover = None, b""
        if drawn:
            home = c.near.look.node
            changes.setdefault(id(home), (home, []))
        if words.lines[0].ghost or c is not None and c.under:
            home = home or gone[0].look.node
            cover = self._cover(words, home, paper, boxes)
        made = {}
        for node, cut in changes.values():
            data = node.data
            for start, end, new in sorted(cut, reverse=True):
                data = data[:start] + new + data[end:]
            made[id(node)] = [node, data, node.means]
        if drawn or cover:
            entry, block = made[id(home)], b""
            if drawn:
                block, entry[2] = self._drawing(home, entry[2], drawn, c)
            entry[1] = _wrapped(entry[1]) + cover + block
        self._store(page, made)
        page.forget()
        self.history.append((page, before))

    @staticmethod
    def _cover(words, node, paper, boxes=None):
        """A patch in the colour of the paper over words that are part of a photo."""
        back, out = _inverse(node.base) or ONE, ["q " + " ".join(_n(z) for z in paper or (1, 1, 1)) + " rg"]
        for k, line in enumerate(words.lines):
            corners = line.corners(0.12, 0.27, 0.86)
            if boxes and boxes[k]:
                x, y, x2, y2 = boxes[k]
                corners = [(x, y), (x2, y), (x2, y2), (x, y2)]
            corners = [" ".join(_n(z) for z in _mul((1, 0, 0, 1, *p), back)[4:]) for p in corners]
            out.append(corners[0] + " m " + " ".join(x + " l" for x in corners[1:]) + " h f")
        return ("\n".join(out) + " Q\n").encode("ascii")

    def _keep(self, page):
        return {k: page.obj.raw_get(k) if k in page.obj else None for k in ("/Contents", "/Resources", "/Rotate")}

    @staticmethod
    def _without(show, ids):
        """The same order without some of its letters: the pen still goes over their place."""
        parts, text, skip, size = [], b"", 0.0, show.size
        for x in show.items:
            if isinstance(x, float):
                if text:
                    parts.append(_hex(text))
                    text = b""
                skip += x
            elif id(x) in ids:
                if text:
                    parts.append(_hex(text))
                    text = b""
                skip -= x.move * 1000 / size if size else 0.0
            else:
                if skip:
                    parts.append(_n(skip))
                    skip = 0.0
                text += x.bytes
        if text:
            parts.append(_hex(text))
        if skip:
            parts.append(_n(skip))
        head = {"'": "T* ", '"': "{1} Tw {2} Tc T* "}.get(show.head[0], "")
        if len(show.head) > 1:
            head = head.format("", _n(show.head[1]), _n(show.head[2]))
        return (head + "[" + " ".join(parts or ["0"]) + "] TJ").encode("ascii")

    def _drawing(self, node, means, drawn, c):
        """The orders that draw new letters in a node, and its fonts with the new ones added."""
        back = _inverse(node.base) or ONE
        angle = math.radians(c.angle)
        cos, sin = math.cos(angle), math.sin(angle)
        out, now, run = [], None, None
        names = {}

        def flush():
            nonlocal run
            if run:
                out.append("[" + " ".join(run["parts"] + [_hex(run["text"])]) + "] TJ")
            run = None
        for font, code, g, u, v, squeeze, old in drawn:
            look = g.look
            name, raw = look.name if font is look.font else None, g.bytes if old else font.write(code)
            if not name or look.node is not node:
                ref = font.put_in(self.writer) if isinstance(font, OwnFont) else self._ref_of(font)
                if ref is None:
                    raise OfficeError("These words can't be changed: their font is not whole.")
                key = id(font)
                if key not in names:
                    names[key], means = self._add_font(node, means, ref)
                name = names[key]
            mode = look.mode if look.mode not in (3, 7) else 0
            fill = c.fill if c.fill is not None else b"0 g" if look.mode == 3 else look.fill if look.node is node or look.fill.endswith((b" g", b" rg", b" k")) else b""
            more = look.more if look.node is node else (b"", b"", b"")
            state = (name, look.size, fill, mode, more)
            a, b, p, q = g.mat
            a, b, p, q = a * squeeze * c.grow, b * squeeze * c.grow, p * c.grow, q * c.grow
            x, y = u * cos - v * sin + c.move[0], u * sin + v * cos + c.move[1]
            if state != now:
                flush()
                if now is None or state[2:] != now[2:]:
                    if now is not None:
                        out.append("ET Q")
                    gs, stroke, line = more
                    out.append("q " + b" ".join(z for z in (gs, fill, stroke if mode in (1, 2, 5, 6) else b"", line if mode in (1, 2, 5, 6) else b"") if z).decode("latin-1"))
                    out.append(f"BT 0 Tc 0 Tw 100 Tz 0 Ts {mode} Tr")
                out.append("/" + _name(name) + " " + _n(look.size) + " Tf")
                now = state
            # The next letter of a run needs no new place, only a small push when it doesn't follow by itself.
            if run and run["mat"] == (a, b, p, q) and abs(v - run["v"]) < 1e-6:
                long = math.hypot(a, b) * look.size
                push = (run["next"] - u) * 1000 / long if long else 0.0
                if abs(push) < 4000:
                    if abs(push) > 0.4:
                        run["parts"].append(_hex(run["text"]))
                        run["parts"].append(_n(push))
                        run["text"] = b""
                        run["next"] = run["next"] - push * long / 1000
                    run["text"] += raw
                    run["next"] += font.width(code) * long
                    continue
            flush()
            out.append(" ".join(_n(z) for z in _mul((a, b, p, q, x, y), back)) + " Tm")
            run = {"mat": (a, b, p, q), "v": v, "parts": [], "text": raw, "next": u + font.width(code) * math.hypot(a, b) * look.size}
        flush()
        out.append("ET Q\n")
        return "\n".join(out).encode("latin-1"), means

    def _ref_of(self, font):
        obj = font.obj
        return obj.indirect_reference if getattr(obj, "indirect_reference", None) is not None else self.writer._add_object(obj)

    def _add_font(self, node, means, ref):
        """A copy of the node's dictionary with one more font in it."""
        means = DictionaryObject(means)
        fonts = DictionaryObject(_get(means, "/Font", DictionaryObject) or {})
        for key in fonts:
            if key.startswith("/NFH") and fonts.raw_get(key) == ref:
                return key[1:], means
        n = 1
        while f"/NFH{n}" in fonts:
            n += 1
        fonts[NameObject(f"/NFH{n}")] = ref
        means[NameObject("/Font")] = fonts
        return f"NFH{n}", means

    def _store(self, page, made):
        """Puts changed orders into the file. A drawing that is used in more places gets a copy for this page.
        From the inside out: a changed form gets a new name in the orders around it."""
        todo = dict(made)
        while todo:
            key = max(todo, key=lambda k: self._depth(todo[k][0]))
            node, data, means = todo.pop(key)
            if node.parent is None:
                page.obj[NameObject("/Contents")] = self.writer._add_object(_packed(data))
                page.obj[NameObject("/Resources")] = means if means is not node.means else page.obj.raw_get("/Resources") if "/Resources" in page.obj else means
                continue
            form = DecodedStreamObject()
            for k, v in node.obj.items():
                if k not in ("/Length", "/Filter", "/DecodeParms", "/DL"):
                    form[NameObject(k)] = node.obj.raw_get(k)
            form.set_data(data)
            if means is not node.means or "/Resources" in form:
                form[NameObject("/Resources")] = means
            packed = form.flate_encode()
            ref = self.writer._add_object(packed)
            up = node.parent
            if id(up) not in todo:
                todo[id(up)] = [up, up.data, up.means]
            entry = todo[id(up)]
            entry[2] = DictionaryObject(entry[2])
            forms = DictionaryObject(_get(entry[2], "/XObject", DictionaryObject) or {})
            n = 1
            while f"/NFHf{n}" in forms:
                n += 1
            forms[NameObject(f"/NFHf{n}")] = ref
            entry[2][NameObject("/XObject")] = forms
            entry[1] = self._renamed(up, entry[1], node.order, f"NFHf{n}")

    @staticmethod
    def _depth(node):
        n = 0
        while node.parent is not None:
            node, n = node.parent, n + 1
        return n

    @staticmethod
    def _renamed(up, data, order, name):
        """The orders of the node around a form, with another name for the form (its place may have moved)."""
        if data is up.data:
            _name, _args, start, end = up.orders[order]
            return data[:start] + f"/{name} Do".encode("ascii") + data[end:]
        want = sum(1 for x in up.orders[:order] if x[0] == "Do")
        for k, (what, _args, start, end) in enumerate(x for x in orders(data) if x[0] == "Do"):
            if k == want:
                return data[:start] + f"/{name} Do".encode("ascii") + data[end:]
        raise OfficeError("These words can't be changed here.")

    # ---- new words
    def write(self, i, x, y, text, size=12.0, fill=b"0 g", family="sans", bold=False, behind=None):
        """Writes new words on a page, upright as you see it. (x, y): where the first letter begins, on its line."""
        self._check()
        page = self.pages[i]
        text = "\n".join(re.sub(r"[ \t]+", " ", t).strip() for t in text.replace("\r\n", "\n").replace("\r", "\n").strip("\n").split("\n"))
        if not text.strip():
            return None
        if not OwnFont.ready():
            raise OfficeError("The letters for new words are missing in the app.")
        page.read()
        before, means = self._keep(page), page.root.means
        key = family + ("-b" if bold else "")
        own = self.own.setdefault(key, OwnFont(key))
        name, means = self._add_font(page.root, means, own.put_in(self.writer))
        a, b, p, q = {0: (1, 0, 0, 1), 90: (0, 1, -1, 0), 180: (-1, 0, 0, -1), 270: (0, -1, 1, 0)}[page.turn]
        out = ["q " + fill.decode("ascii"), f"BT 0 Tc 0 Tw 100 Tz 0 Ts 0 Tr /{name} {_n(size)} Tf"]
        for k, line in enumerate(text.split("\n")):
            down = -1.2 * size * k
            codes = b"".join(own.write(own.code_for(ch) or own.code_for("?")) for ch in line)
            out.append(f"{a} {b} {p} {q} {_n(x + p * down)} {_n(y + q * down)} Tm {_hex(codes)} Tj")
        out.append("ET Q\n")
        data = _wrapped(page.root.data) + ((behind or "") + "\n".join(out)).encode("ascii")
        page.obj[NameObject("/Contents")] = self.writer._add_object(_packed(data))
        page.obj[NameObject("/Resources")] = means
        page.forget()
        self.history.append((page, before))
        first = text.split("\n")[0]
        want = re.sub(r"\s+", "", first)
        near = sorted(page.read(), key=lambda w: (not re.sub(r"\s+", "", w.text).startswith(want), _away(w.box(), x, y)))
        return near[0] if near else None

    def draw_lines(self, i, lines, fill=(0, 0, 0.55), width=1.6):
        """Draws strokes on a page (a signature): [[(x, y), ...], ...] in points on the page."""
        self._check()
        page = self.pages[i]
        page.read()
        before = self._keep(page)
        out = ["q " + " ".join(_n(z) for z in fill) + f" RG {_n(width)} w 1 J 1 j"]
        for points in lines:
            if len(points) == 1:
                points = points + [(points[0][0] + 0.1, points[0][1])]
            out.append(" ".join(f"{_n(x)} {_n(y)} {'l' if k else 'm'}" for k, (x, y) in enumerate(points)) + " S")
        out.append("Q\n")
        page.obj[NameObject("/Contents")] = self.writer._add_object(_packed(_wrapped(page.root.data) + "\n".join(out).encode("ascii")))
        page.obj[NameObject("/Resources")] = page.root.means
        page.forget()
        self.history.append((page, before))

    # ---- pages
    def turn_page(self, i):
        page, before = self.pages[i], self._keep(self.pages[i])
        self._check()
        page.obj[NameObject("/Rotate")] = NumberObject((page.turn + 90) % 360)
        page.version += 1
        self.history.append((page, before))

    def take_page(self, i):
        self._check()
        if len(self.pages) < 2:
            raise OfficeError("This is the only page. It has to stay.")
        self.history.append((None, list(self.pages)))
        del self.pages[i]

    def move_page(self, i, to):
        self._check()
        if 0 <= to < len(self.pages) and to != i:
            self.history.append((None, list(self.pages)))
            self.pages.insert(to, self.pages.pop(i))

    # ---- boxes to fill in
    def boxes(self, i):
        """[Box] of a form on this page."""
        page, out = self.pages[i], []
        for ref in _get(page.obj, "/Annots", ArrayObject) or []:
            try:
                widget = ref.get_object()
                if str(_get(widget, "/Subtype")) != "/Widget" or int(_get(widget, "/F") or 0) & 2:
                    continue
                box = Box(self, page, widget)
                if box.kind:
                    out.append(box)
            except Exception:
                continue
        return out

    # ---- back, and out
    @property
    def can_undo(self):
        return bool(self.history)

    def undo(self):
        """Takes the last change back. Returns the page it was on (None: the pages themselves)."""
        page, before = self.history.pop()
        if page is None:
            self.pages = before
            return None
        if callable(before):
            before()
        else:
            for k, v in before.items():
                if v is None:
                    page.obj.pop(k, None)
                else:
                    page.obj[NameObject(k)] = v
        page.forget()
        return self.pages.index(page) if page in self.pages else None

    def alone(self, i):
        """A small PDF with only this page, as it is now, for drawing it. Boxes and notes become part of it,
        because the phone's own PDF drawing leaves them out."""
        page = self.pages[i]
        writer = PdfWriter()
        copy = writer.add_page(page.obj, excluded_keys=["/Annots", "/B", "/StructParents", "/AA", "/Thumb", "/PieceInfo", "/Metadata"])
        copy[NameObject("/Rotate")] = NumberObject(page.turn)
        box = page.box
        copy[NameObject("/MediaBox")] = ArrayObject([FloatObject(_n(x)) for x in box])
        copy.pop("/CropBox", None)
        out, forms = [], None
        for ref in _get(page.obj, "/Annots", ArrayObject) or []:
            try:
                note = ref.get_object()
                if str(_get(note, "/Subtype")) in ("/Popup", "/Link") or int(_get(note, "/F") or 0) & 2:
                    continue
                look = _get(_get(note, "/AP", DictionaryObject), "/N")
                if isinstance(look, DictionaryObject) and not isinstance(look, StreamObject):
                    look = _get(look, str(_get(note, "/AS") or "/Off"))
                if not isinstance(look, StreamObject):
                    continue
                rect, frame = _floats(_get(note, "/Rect", ArrayObject), 4), _floats(_get(look, "/BBox", ArrayObject), 4)
                matrix = _floats(_get(look, "/Matrix", ArrayObject), 6, ONE)
                corners = [_mul((1, 0, 0, 1, x, y), matrix)[4:] for x in frame[::2] for y in frame[1::2]]
                x0, x1, y0, y1 = min(p[0] for p in corners), max(p[0] for p in corners), min(p[1] for p in corners), max(p[1] for p in corners)
                if x1 - x0 < 1e-6 or y1 - y0 < 1e-6:
                    continue
                left, bottom, right, top = min(rect[0], rect[2]), min(rect[1], rect[3]), max(rect[0], rect[2]), max(rect[1], rect[3])
                sx, sy = (right - left) / (x1 - x0), (top - bottom) / (y1 - y0)
                if forms is None:
                    means = DictionaryObject(_get(copy, "/Resources", DictionaryObject) or {})
                    forms = DictionaryObject(_get(means, "/XObject", DictionaryObject) or {})
                    means[NameObject("/XObject")] = forms
                    copy[NameObject("/Resources")] = means
                own = look.clone(writer)
                own[NameObject("/Subtype")] = NameObject("/Form")
                name = f"NFHn{len(out)}"
                forms[NameObject("/" + name)] = own.indirect_reference if own.indirect_reference is not None else writer._add_object(own)
                out.append(f"q {_n(sx)} 0 0 {_n(sy)} {_n(left - x0 * sx)} {_n(bottom - y0 * sy)} cm /{name} Do Q")
            except Exception:
                continue
        if out:
            copy[NameObject("/Contents")] = writer._add_object(_packed(_wrapped(page.contents()) + ("\n".join(out) + "\n").encode("ascii")))
        file = io.BytesIO()
        writer.write(file)
        return file.getvalue()

    @property
    def has_notes(self):
        return [bool(_get(p.obj, "/Annots", ArrayObject)) for p in self.pages]

    def layer_shown(self, layer, deep=0):
        """False for a layer (or a rule about layers) that is switched off in this file."""
        if layer is None or deep > 6:
            return True

        def number(x):
            return getattr(getattr(x, "indirect_reference", None) or x, "idnum", None)
        if self.layers is None:
            now = _get(_get(self.writer._root_object, "/OCProperties", DictionaryObject), "/D", DictionaryObject)
            self.layers = (str(_get(now, "/BaseState")) != "/OFF", {number(x) for x in _get(now, "/ON", ArrayObject) or []}, {number(x) for x in _get(now, "/OFF", ArrayObject) or []})
        if isinstance(layer, ArrayObject):  # a rule: [/And ...], [/Or ...] or [/Not ...]
            kind, rest = str(layer[0]) if layer else "", [self.layer_shown(x.get_object(), deep + 1) for x in layer[1:]]
            return not any(rest) if kind == "/Not" else all(rest) if kind == "/And" else any(rest) if kind == "/Or" else True
        if not isinstance(layer, DictionaryObject):
            return True
        if str(_get(layer, "/Type")) == "/OCMD":
            rule = _get(layer, "/VE", ArrayObject)
            if rule is not None:
                return self.layer_shown(rule, deep + 1)
            these = _get(layer, "/OCGs")
            states = [self.layer_shown(x.get_object(), deep + 1) for x in (these if isinstance(these, ArrayObject) else [these]) if x is not None]
            how = str(_get(layer, "/P") or "/AnyOn")
            return not states or {"/AllOn": all(states), "/AnyOff": not all(states), "/AllOff": not any(states)}.get(how, any(states))
        base, on, off = self.layers
        me = number(layer)
        return False if me in off else True if me in on else base

    def _say_changed(self):
        """Writes in the file's own details that it was changed, when, and with what. Every honest PDF program
        does this: whoever gets the file can see that it is not as its maker left it."""
        now = datetime.datetime.now().astimezone()
        zone = now.strftime("%z")
        writer, root, mark = self.writer, self.writer._root_object, "modified using " + APP_NAME
        try:
            old = str((writer.metadata or {}).get("/Producer") or "").split("; " + mark)[0].replace(mark, "").strip()
        except Exception:
            old = ""
        maker = f"{old}; {mark}" if old else mark
        try:
            writer.add_metadata({"/ModDate": now.strftime("D:%Y%m%d%H%M%S") + (f"{zone[:3]}'{zone[3:5]}'" if zone else ""), "/Producer": maker})
        except Exception:  # details that can't be read: new ones
            writer._info = None
            writer.add_metadata({"/ModDate": now.strftime("D:%Y%m%d%H%M%S"), "/Producer": maker})
        details = _get(root, "/Metadata")  # the newer kind of details, which many files have as well
        if isinstance(details, StreamObject):
            text = _stream(details)
            new, day = text, now.isoformat(timespec="seconds").encode("ascii")
            shown = maker.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;").encode("utf-8")
            for tag, value in ((rb"xmp:ModifyDate", day), (rb"xmp:MetadataDate", day), (rb"pdf:Producer", shown)):
                new = re.sub(rb"(<" + tag + rb">)[^<]*(</)", lambda m, value=value: m[1] + value + m[2], new)
                new = re.sub(rb"(\s" + tag + rb"\s*=\s*)(\"[^\"]*\"|'[^']*')", lambda m, value=value: m[1] + b'"' + value + b'"', new)
            if new != text:
                if self.details is None:
                    self.details = DecodedStreamObject()
                    self.details.update({NameObject("/Type"): NameObject("/Metadata"), NameObject("/Subtype"): NameObject("/XML")})
                    root[NameObject("/Metadata")] = writer._add_object(self.details)
                self.details.set_data(new)

    def save(self):
        """The whole file. What was taken out is really gone from it."""
        self._say_changed()
        writer = self.writer
        root = writer._root_object
        tree = _get(root, "/Pages", DictionaryObject)
        old = {k: tree.raw_get(k) for k in tree}
        for p in self.pages:  # what a page had from the group it was in, it now has itself
            for key in ("/Resources", "/MediaBox", "/CropBox", "/Rotate"):
                if key not in p.obj:
                    value, node, deep = None, _get(p.obj, "/Parent", DictionaryObject), 0
                    while node is not None and deep < 40:
                        if key in node:
                            value = node.raw_get(key)
                            break
                        node, deep = _get(node, "/Parent", DictionaryObject), deep + 1
                    if value is not None:
                        p.obj[NameObject(key)] = value
            p.obj[NameObject("/Parent")] = tree.indirect_reference
        tree[NameObject("/Kids")] = ArrayObject([p.obj.indirect_reference for p in self.pages])
        tree[NameObject("/Count")] = NumberObject(len(self.pages))
        for k in ("/Resources", "/MediaBox", "/CropBox", "/Rotate"):
            tree.pop(k, None)
        here = {p.obj.indirect_reference.idnum for p in self.pages}
        everything, keep = writer._objects, set()
        others = {o.indirect_reference.idnum for o in everything if isinstance(o, DictionaryObject) and str(o.get("/Type")) == "/Page" and getattr(o, "indirect_reference", None) is not None} - here
        todo = [root, getattr(writer, "_info", None)]
        keep.add(root.indirect_reference.idnum)
        while todo:
            x = todo.pop()
            if isinstance(x, IndirectObject):
                if x.idnum in keep or x.idnum in others or not 0 < x.idnum <= len(everything):
                    continue
                keep.add(x.idnum)
                x = everything[x.idnum - 1]
            if isinstance(x, DictionaryObject):
                todo += [x.raw_get(k) for k in x if k != "/Parent" or str(x.get("/Type")) not in ("/Page",)]
                ref = getattr(x, "indirect_reference", None)
                if ref is not None and ref.pdf is writer:
                    keep.add(ref.idnum)
            elif isinstance(x, ArrayObject):
                todo += list(x)
        keep.add(tree.indirect_reference.idnum)
        out = io.BytesIO()
        writer._objects = [o if n + 1 in keep else None for n, o in enumerate(everything)]
        try:
            writer.write(out)
        finally:
            writer._objects = everything
            for k in list(tree):
                if k not in old:
                    tree.pop(k)
            for k, v in old.items():
                tree[NameObject(k)] = v
        return out.getvalue()


def _name(name):
    return re.sub(r"[^!-~]|[#()<>\[\]{}/%]", lambda m: f"#{ord(m.group()) & 255:02X}", name)


def _packed(data):
    stream = DecodedStreamObject()
    stream.set_data(data)
    return stream.flate_encode()


_END = b"\nQ\n%NFH\n"


def _wrapped(data):
    """The orders of a page in brackets, so nothing they set (size, colour) works on into what comes after."""
    if _END in data and data.startswith(b"q\n"):
        return data if data.endswith(b"\n") else data + b"\n"
    deep = 0
    for name, _args, _a, _b in orders(data) if len(data) < MAX_ORDERS else ():
        deep += 1 if name == "q" else -1 if name == "Q" and deep else 0
    return b"q\n" + data + b"\nQ" * deep + _END


def _away(box, x, y):
    return math.hypot(max(box[0] - x, 0, x - box[2]), max(box[1] - y, 0, y - box[3]))


class Box:
    """A box of a form: words ('text'), a tick ('tick') or a choice ('choice')."""

    def __init__(self, doc, page, widget):
        self.doc, self.page, self.widget = doc, page, widget
        node, self.field, kind, flags, value, name = widget, widget, None, None, None, []
        deep = 0
        while node is not None and deep < 20:
            kind = kind if kind is not None else _get(node, "/FT")
            flags = flags if flags is not None else _get(node, "/Ff")
            if value is None and _get(node, "/V") is not None:
                value = _get(node, "/V")
            if _get(node, "/T") is not None:
                name.append(str(_get(node, "/T")))
                if len(name) == 1:
                    self.field = node
            node, deep = _get(node, "/Parent", DictionaryObject), deep + 1
        self.flags = int(flags or 0)
        self.name = str(_get(self.field, "/TU") or ".".join(reversed(name)))
        rect = _floats(_get(widget, "/Rect", ArrayObject), 4)
        self.rect = min(rect[0], rect[2]), min(rect[1], rect[3]), max(rect[0], rect[2]), max(rect[1], rect[3])
        self.kind, self.value, self.options = "", "", []
        if self.flags & 1:
            return  # not to be filled in
        kind = str(kind or "")
        if kind == "/Tx":
            self.kind, self.value = "text", _text_of(value)
        elif kind == "/Btn" and not self.flags & 65536:
            self.kind = "tick"
            looks = _get(_get(widget, "/AP", DictionaryObject), "/N", DictionaryObject) or {}
            self.yes = next((k for k in looks if k != "/Off"), "/Yes")
            self.value = str(_get(widget, "/AS") or _get(widget, "/V") or "/Off") == self.yes
        elif kind == "/Ch":
            self.kind, self.value = "choice", _text_of(value)
            for x in _get(self.field, "/Opt", ArrayObject) or []:
                x = x.get_object()
                self.options.append(_text_of(x[-1].get_object()) if isinstance(x, ArrayObject) and x else _text_of(x))


def _text_of(value):
    if isinstance(value, ArrayObject):
        return ", ".join(_text_of(x.get_object()) for x in value)
    if isinstance(value, StreamObject):
        return _stream(value).decode("utf-8", "replace")
    if isinstance(value, bytes):
        return value.decode("latin-1")
    return str(value or "").replace("\r\n", "\n").replace("\r", "\n")


def fill_box(doc, box, value):
    """Fills in a box of a form: words, or True/False for a tick."""
    doc._check()
    page, widget, field = box.page, box.widget, box.field
    kids = [k.get_object() for k in _get(field, "/Kids", ArrayObject) or []] or [widget]
    kids = [k for k in kids if str(_get(k, "/Subtype")) == "/Widget"] or [widget]
    old = [(o, k, o.raw_get(k) if k in o else None) for o in {id(x): x for x in [field, *kids, widget]}.values() for k in ("/V", "/AS", "/AP")]
    if box.kind == "tick":
        radio = bool(box.flags & 32768)
        state = NameObject(box.yes if value else "/Off")
        field[NameObject("/V")] = state
        for k in kids:
            looks = _get(_get(k, "/AP", DictionaryObject), "/N", DictionaryObject) or {}
            if k is widget or not radio and box.yes in looks:
                k[NameObject("/AS")] = state
            else:
                k[NameObject("/AS")] = NameObject("/Off")
        if not (_get(_get(widget, "/AP", DictionaryObject), "/N", DictionaryObject) or {}):
            _tick_look(doc, widget, box)
    else:
        text = str(value or "")
        field[NameObject("/V")] = TextStringObject(text)
        for k in kids:
            _text_look(doc, k, box, text)
    form = doc.form
    if form is not None:
        form.pop("/XFA", None)
        form.pop("/NeedAppearances", None)

    def back():
        for o, k, v in old:
            if v is None:
                o.pop(k, None)
            else:
                o[NameObject(k)] = v
    page.version += 1
    doc.history.append((page, back))


def _tick_look(doc, widget, box):
    a, b, c, d = box.rect
    w, h = c - a, d - b
    looks = DictionaryObject()
    for name, data in ((box.yes, f"q 0 0 0 RG {_n(max(1, h * 0.1))} w {_n(w * .2)} {_n(h * .5)} m {_n(w * .42)} {_n(h * .24)} l {_n(w * .82)} {_n(h * .8)} l S Q"), ("/Off", "")):
        looks[NameObject(name)] = doc.writer._add_object(_form(data, w, h))
    widget[NameObject("/AP")] = DictionaryObject({NameObject("/N"): looks})


def _form(data, w, h, means=None):
    form = DecodedStreamObject()
    form.set_data(data if isinstance(data, bytes) else data.encode("ascii"))
    form[NameObject("/Type")], form[NameObject("/Subtype")] = NameObject("/XObject"), NameObject("/Form")
    form[NameObject("/BBox")] = ArrayObject([FloatObject(0), FloatObject(0), FloatObject(_n(w)), FloatObject(_n(h))])
    if means is not None:
        form[NameObject("/Resources")] = means
    return form


def _text_look(doc, widget, box, text):
    """Draws the words of a box the way the form asks for."""
    if not OwnFont.ready():
        raise OfficeError("The letters for new words are missing in the app.")
    rect = _floats(_get(widget, "/Rect", ArrayObject), 4)
    w, h = abs(rect[2] - rect[0]), abs(rect[3] - rect[1])
    rule, side, node, deep = None, None, widget, 0
    while node is not None and deep < 20:
        rule = rule if rule is not None else _get(node, "/DA")
        side = side if side is not None else _get(node, "/Q")
        node, deep = _get(node, "/Parent", DictionaryObject), deep + 1
    rule = str(rule or _get(doc.form, "/DA") or "") if doc.form is not None or rule is not None else ""
    size, fill, font = 0.0, "0 g", ""
    for name, args, _a, _b in orders(rule.encode("latin-1", "replace")):
        if name == "Tf" and len(args) >= 2 and isinstance(args[-1], float):
            size, font = args[-1], str(args[-2])
        elif name in ("g", "rg", "k"):
            fill = " ".join(_n(z) for z in args if isinstance(z, float)) + " " + name
    turn = 0
    look = _get(widget, "/MK", DictionaryObject)
    if look is not None:
        try:
            turn = int(_get(look, "/R") or 0) % 360
        except (TypeError, ValueError):
            turn = 0
    if turn in (90, 270):
        w, h = h, w
    key = "mono" if font.lower().startswith("cour") else "serif" if font.lower().startswith(("ti", "tr")) else "sans"
    key += "-b" if re.search(r"bo|bd", font.lower()) and key + "-b" in OwnFont.about else ""
    own = doc.own.setdefault(key, OwnFont(key))

    def wide(t, s):
        return sum(own.width(own.code_for(ch) or own.code_for("?")) for ch in t) * s
    many = bool(box.flags & 4096)
    comb = 0
    if box.flags & (1 << 24) and not many:
        try:
            comb = int(_get(box.field, "/MaxLen") or 0)
        except (TypeError, ValueError):
            comb = 0
    size = size or (min(12.0, max(4.0, h * 0.68)) if not many else 10.0)
    lines = [text.replace("\n", " ")]
    if many:
        while True:
            lines = []
            for part in text.split("\n"):
                now = ""
                for word in part.split(" "):
                    if now and wide(now + " " + word, size) > w - 5:
                        lines.append(now)
                        now = word
                    else:
                        now = now + " " + word if now else word
                lines.append(now)
            if len(lines) * size * 1.18 <= h - 2 or size <= 5:
                break
            size -= 0.5
    elif not comb:
        while size > 4 and wide(lines[0], size) > w - 4:
            size -= 0.25
    out = [f"/Tx BMC q 1 1 {_n(max(1, w - 2))} {_n(max(1, h - 2))} re W n BT {fill} /NFH1 {_n(size)} Tf"]
    y = h - 2 - size * 0.92 if many else (h - size * 0.72) / 2
    for line in lines:
        if comb:
            for k, ch in enumerate(line[:comb]):
                x = w / comb * (k + 0.5) - wide(ch, size) / 2
                out.append(f"1 0 0 1 {_n(x)} {_n(y)} Tm {_hex(own.write(own.code_for(ch) or own.code_for('?')))} Tj")
        else:
            x = {1: (w - wide(line, size)) / 2, 2: w - 2 - wide(line, size)}.get(int(side or 0), 2)
            out.append(f"1 0 0 1 {_n(x)} {_n(y)} Tm {_hex(b''.join(own.write(own.code_for(ch) or own.code_for('?')) for ch in line))} Tj")
        y -= size * 1.18
    out.append("ET Q EMC")
    form = _form("\n".join(out), w, h, DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/NFH1"): own.put_in(doc.writer)})}))
    if turn:
        form[NameObject("/Matrix")] = ArrayObject([FloatObject(z) for z in {90: (0, 1, -1, 0, h, 0), 180: (-1, 0, 0, -1, w, h), 270: (0, -1, 1, 0, 0, w)}[turn]])
    widget[NameObject("/AP")] = DictionaryObject({NameObject("/N"): doc.writer._add_object(form.flate_encode())})
