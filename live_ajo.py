"""Live Ajo: the members of a group see on their own phones what the admin does, a few seconds later. The rules, without
a screen (live_page.py has that).

How it works. The admin's phone keeps the group, as always. When the group is live, every change is also laid down in one
place on the internet, and the phones of the members fetch it there. What lies there is locked: the key is in the
invitation the admin sends to the members, and nowhere else, so neither Google nor we can read a name or an amount.
Only the admin's phone has the pen, a second secret, and without it nothing in that place can be changed.

  a/<place>          the newest state of the group, locked: {v: number of the change, t: when, d: the group}
  p/<place>          the pen (nobody can read it): {k: the pen, n: number of the last change}
  m/<place>/<phone>  what one member's phone says: who it belongs to, "I have paid", and the bank account that the member
                     typed in, locked as well. The account counts only when the admin has approved it: whoever has the link
                     could say to be somebody else
  r/<place>/<phone>  a member's receipt, a small picture. Only the admin can open it, not the other members; when the
                     payment is confirmed it is deleted

(The rules of the place itself are in build_tools/live/rules.json; the page for phones without the app reads the same.)"""
import base64
import datetime
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import time
import zlib

import finance_logic as logic

PLACE = os.getenv("NFH_LIVE_PLACE") or "https://linton-live-default-rtdb.europe-west1.firebasedatabase.app/"
LINK = "https://ovielinton-cpu.github.io/ajo/#"
SCHEME = "lintonhub://ajo/"
SIGNS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
KEY = re.compile(r"[A-Za-z0-9]{22}")
MOST = 60_000                   # letters that fit in one state
RECEIPT = 105_000               # the largest receipt, in bytes (as letters it is a third longer)
SAYS_KEEP = 3                   # rounds a member's phone remembers "I have paid" for
WELCOME = 36 * 3600             # so long the group says welcome to somebody new, in seconds
BEGAN = 1_767_225_600           # 1 January 2026: the changes are numbered by the seconds since then


# ---------------------------------------------------------------------------
# KEYS, AND THE LOCK
# ---------------------------------------------------------------------------
def _short(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _long(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def new_key(length=22):
    """22 letters and digits that nobody can guess (131 bits of chance)."""
    return "".join(secrets.choice(SIGNS) for _ in range(length))


def _mac(key, data):
    return hmac.digest(key, data, "sha256")


def _part(key, what):
    return _mac(key.encode("ascii"), b"linton live ajo: " + what)


def place(key):
    """Where the group lies. Who knows the place but not the key finds only locked data."""
    return _short(_part(key, b"place")[:16])


def _mixed(key, nonce, data):
    """The data with a stream of chance over it that only the key can make again: HMAC-SHA256 of 0, 1, 2 ..."""
    stream = b"".join(_mac(key, nonce + n.to_bytes(4, "big")) for n in range((len(data) + 31) // 32))[:len(data)]
    return (int.from_bytes(data, "little") ^ int.from_bytes(stream, "little")).to_bytes(len(data), "little")


def _close(lock_key, seal_key, kind, data):
    """Mixed, and then sealed with a second key: whoever changes one letter of it breaks the seal."""
    nonce = os.urandom(12)
    body = _mixed(lock_key, nonce, data)
    return nonce + body + _mac(seal_key, kind + b"|" + nonce + body)[:16]


def _open(lock_key, seal_key, kind, raw):
    nonce, body, seal = raw[:12], raw[12:-16], raw[-16:]
    if len(raw) < 29 or not hmac.compare_digest(seal, _mac(seal_key, kind + b"|" + nonce + body)[:16]):
        raise ValueError("the seal is broken")
    return _mixed(lock_key, nonce, body)


def lock(key, kind, value):
    """Anything that JSON can hold, locked. kind: what it is for, so that nothing can be put in another's place."""
    data = zlib.compress(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), 9)
    return _short(b"\x01" + _close(_part(key, b"lock"), _part(key, b"seal"), kind.encode("ascii"), data))


def unlock(key, kind, text, most=2_000_000):
    """What was locked, or None when the key doesn't fit or something was changed on the way."""
    try:
        raw = _long(str(text))
        if raw[:1] != b"\x01":
            return None
        opener = zlib.decompressobj()
        out = opener.decompress(_open(_part(key, b"lock"), _part(key, b"seal"), kind.encode("ascii"), raw[1:]), most)
        return None if opener.unconsumed_tail else json.loads(out.decode("utf-8"))
    except Exception:
        return None


# ---------------------------------------------------------------------------
# RECEIPTS: ALL MEMBERS HAVE THE KEY OF THE GROUP, SO THESE NEED A LOCK OF THEIR OWN
# ---------------------------------------------------------------------------
# The admin's phone keeps a secret number and tells the group what comes out of it (its "door"). Whoever knows the door
# can lock something that only the secret opens again. This is X25519, exactly as in RFC 7748.
_P, _NINE = 2 ** 255 - 19, b"\x09" + bytes(31)


def _x25519(secret, point):
    k = bytearray(secret)
    k[0] &= 248
    k[31] = k[31] & 127 | 64
    k, x1 = int.from_bytes(k, "little"), int.from_bytes(point, "little") & (1 << 255) - 1
    x2, z2, x3, z3, swap = 1, 0, x1, 1, 0
    for t in range(254, -1, -1):
        bit = k >> t & 1
        if swap != bit:
            x2, x3, z2, z3 = x3, x2, z3, z2
        swap = bit
        a, b, c, d = x2 + z2, x2 - z2, x3 + z3, x3 - z3
        aa, bb, da, cb = a * a % _P, b * b % _P, d * a % _P, c * b % _P
        e = aa - bb
        x3, z3 = (da + cb) ** 2 % _P, x1 * (da - cb) ** 2 % _P
        x2, z2 = aa * bb % _P, e * (aa + 121665 * e) % _P
    if swap:
        x2, z2 = x3, z3
    return (x2 * pow(z2, _P - 2, _P) % _P).to_bytes(32, "little")


def new_door():
    """(the secret, the door)"""
    secret = os.urandom(32)
    return _short(secret), _short(_x25519(secret, _NINE))


def _both(shared, mine, door):
    key = _mac(shared, b"linton live ajo: receipt" + mine + door)
    return _mac(key, b"lock"), _mac(key, b"seal")


def lock_receipt(door, picture):
    """A receipt, locked for the admin alone."""
    once, door = os.urandom(32), _long(door)
    mine = _x25519(once, _NINE)
    return _short(b"\x02" + mine + _close(*_both(_x25519(once, door), mine, door), b"r", picture))


def open_receipt(secret, text):
    """The picture, or None."""
    try:
        raw, secret = _long(str(text)), _long(secret)
        if raw[:1] != b"\x02" or len(raw) > 2 * RECEIPT:
            return None
        return _open(*_both(_x25519(secret, raw[1:33]), raw[1:33], _x25519(secret, _NINE)), b"r", raw[33:])
    except Exception:
        return None


def small_picture(data, most=RECEIPT):
    """A photo or a screenshot of a receipt, as a small JPEG that can still be read. Raises ValueError when it is none."""
    from PIL import Image, ImageOps
    try:
        im = Image.open(io.BytesIO(data))
        if im.size[0] * im.size[1] > 120_000_000:
            raise ValueError("too large")
        im.draft("RGB", (1700, 1700))
        im = ImageOps.exif_transpose(im)
        if im.mode != "RGB":  # what is see-through becomes white paper
            im = im.convert("RGBA")
            paper = Image.new("RGB", im.size, "white")
            paper.paste(im, mask=im.getchannel("A"))
            im = paper
    except Exception as ex:
        raise ValueError(str(ex)) from None
    for longest, quality in ((1600, 62), (1600, 46), (1400, 40), (1200, 36), (1000, 32), (800, 28)):
        small = im.copy()
        small.thumbnail((longest * 0.75, longest))
        out = io.BytesIO()
        small.save(out, "JPEG", quality=quality, optimize=True)
        if out.tell() <= most:
            return out.getvalue()
    raise ValueError("too large")


def safe_picture(data):
    """(width, height) of a receipt that came from somebody else's phone, or None: a strange file is never shown."""
    from PIL import Image
    try:
        im = Image.open(io.BytesIO(data))
        return im.size if im.format == "JPEG" and 0 < im.size[0] <= 3000 and 0 < im.size[1] <= 6000 else None
    except Exception:
        return None


# ---------------------------------------------------------------------------
# THE INVITATION
# ---------------------------------------------------------------------------
def invitation(key):
    """The link for the members. What stands behind the # never leaves the phone that opens it."""
    return LINK + key


def key_in(text):
    """The key in a link (or in a message with the link in it), or None."""
    text = str(text or "")
    for start in (r"ovielinton-cpu\.github\.io/ajo/?(?:index\.html)?#", r"lintonhub://ajo/", r"^\s*"):
        found = re.search(start + r"([A-Za-z0-9]{22})(?![A-Za-z0-9])", text)
        if found:
            return found.group(1)
    return None


# ---------------------------------------------------------------------------
# WHAT THIS PHONE KNOWS ABOUT ITS LIVE GROUPS: {id of the group: {...}}
# ---------------------------------------------------------------------------
def new_place():
    """A group of yours goes live. (Again: a new place, and who should not see it any more stays behind.)"""
    secret, door = new_door()
    return {"key": new_key(), "pen": new_key(), "secret": secret, "door": door, "v": 0, "sent": "", "since": datetime.date.today().isoformat()}


def new_member(key):
    """This phone follows a group. dev: what the phone is called there, by chance: nothing about it or its owner."""
    return {"key": key, "dev": new_key(12), "me": None, "v": 0, "paid": {}, "slip": {}, "told": ""}


def sound(saved):
    """What was kept, without anything that isn't in order."""
    try:
        book = json.loads(saved) if isinstance(saved, str) else saved or {}
    except ValueError:
        return {}
    out = {}
    for gid, e in book.items() if isinstance(book, dict) else ():
        if not isinstance(e, dict) or not KEY.fullmatch(str(e.get("key") or "")):
            continue
        e["v"] = e["v"] if isinstance(e.get("v"), int) else 0
        if "pen" in e:
            if not KEY.fullmatch(str(e["pen"])):
                continue
            if not e.get("secret"):
                e["secret"], e["door"] = new_door()
        else:
            e["dev"] = e["dev"] if re.fullmatch(r"[A-Za-z0-9]{12}", str(e.get("dev") or "")) else new_key(12)
            e["paid"], e["slip"] = (e[k] if isinstance(e.get(k), dict) else {} for k in ("paid", "slip"))
        out[str(gid)] = e
    return out


# ---------------------------------------------------------------------------
# WHAT IS LAID DOWN
# ---------------------------------------------------------------------------
LEFT_OUT = ("last_shared_at", "last_sent_on", "by_money", "round_since", "is_admin")  # only the admin's own phone needs these


def before_the_draw(group):
    """The group as the members may see it while a draw is still running: the order is not told yet."""
    return {**group, "order": [], "current_round": 1, "payments": {}, "history": [], "paid_ahead": {}}


def state(group, number, code, draw=None, door="", must=False, front="", circle="", joined=None, refused=None):
    """What the members' phones get: the group itself, a draw that is planned or was held, and how to lock a receipt.
    must: nobody can say "I have paid" without a receipt. joined: who came in, and when (see who_came). refused: the bank
    accounts that the admin did not approve. own: the members can type their accounts themselves (not with an admin whose
    app is older). front, circle: "₦" and "Ajo", for the page in the browser."""
    out = {"v": number, "own": 1, "group": {**{k: v for k, v in group.items() if k not in LEFT_OUT}, "currency": group.get("currency") or code}}
    return {**out, **{k: v for k, v in (("draw", draw), ("door", door), ("must", must), ("joined", newcomers(joined)), ("refused", refused), ("front", front), ("circle", circle)) if v}}


def print_of(group, *more):
    """Tells one state of a group from another."""
    copy = {k: v for k, v in group.items() if k not in LEFT_OUT and k not in ("updated_at", "planets")}
    return hashlib.sha256(json.dumps([copy, *more], sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")).hexdigest()[:20]


def next_number(last, now_ms):
    """Later changes have larger numbers, whichever phone they come from (the pen can be on two phones after a restore)."""
    return max(int(last) + 1, int(now_ms / 1000) - BEGAN)


# ---------------------------------------------------------------------------
# WHAT A MEMBER'S PHONE SAYS
# ---------------------------------------------------------------------------
def _rounds(raw):
    """{"4": "2026-12-30T10:12"}, and nothing else."""
    return {str(k): str(v)[:19] for k, v in list(raw.items())[-9:] if re.fullmatch(r"\d{1,3}", str(k))} if isinstance(raw, dict) else {}


def says(entry, app=""):
    """paid: the rounds this member says to have paid for, and when. slip: the same for those with a receipt. acct: the bank
    account that the member typed in, until the admin has approved it."""
    last = lambda what: dict(sorted(_rounds(entry.get(what)).items(), key=lambda x: int(x[0]))[-SAYS_KEEP:])
    out, acct = {"me": str(entry.get("me") or "")[:60], "paid": last("paid"), "app": app}, account_of(entry.get("acct"))
    return {**out, **({"slip": last("slip")} if entry.get("slip") else {}), **({"acct": acct} if acct and out["me"] else {})}


def account_of(raw):
    """{"bank", "number", "name", "at": when it was typed in}, checked, or None."""
    words = lambda x, most: " ".join(str(x if isinstance(x, (str, int)) else "").split())[:most]
    if not isinstance(raw, dict) or not words(raw.get("number"), 40):
        return None
    return {"bank": words(raw.get("bank"), 40), "number": words(raw.get("number"), 40), "name": words(raw.get("name"), 60), "at": words(raw.get("at"), 19)}


def heard(key, answers):
    """{phone: what it says} from what lies in m/<place>. What can't be read is left out: anybody can write there who
    knows the place, but not in our words."""
    out = {}
    for phone, note in list(answers.items())[:400] if isinstance(answers, dict) else ():
        said = unlock(key, "m", note.get("d"), 20_000) if isinstance(note, dict) else None
        if isinstance(said, dict):
            out[str(phone)] = {"me": " ".join(str(said.get("me") or "").split())[:60], "at": int(note["t"]) if isinstance(note.get("t"), (int, float)) else 0,
                               "paid": _rounds(said.get("paid")), "slip": _rounds(said.get("slip"))}
            acct = account_of(said.get("acct"))
            if acct:
                out[str(phone)]["acct"] = acct
    return out


def members_of(group):
    return list(group.get("order") or group.get("members") or [])


def who_is_in(group, said):
    """(members whose phone follows the group, how many phones only look on)."""
    names = members_of(group)
    there = {s["me"] for s in (said or {}).values()}
    return [m for m in names if m in there], sum(1 for s in (said or {}).values() if s["me"] not in names)


# ---- somebody new
def who_came(before, group, said, now):
    """{member: when he came in, "2027-01-01T10:12"}, kept on the admin's phone. before: the same from the last time; None: not
    counted so far, then everybody who is in was in already ("") and nobody is new. Who tapped a wrong name and takes
    another one a moment later was never here."""
    names, inside = members_of(group), who_is_in(group, said)[0]
    if before is None:
        return {m: "" for m in inside}
    out = {m: str(at) for m, at in before.items() if m in names and (m in inside or not fresh(at, now, 86400))}
    return {**out, **{m: now.isoformat(timespec="minutes") for m in inside if m not in out}}


def fresh(at, now, seconds=WELCOME):
    """Was that less than so many seconds ago? (A phone whose clock is a little ahead counts too.)"""
    try:
        return -3600 <= (now - datetime.datetime.fromisoformat(str(at))).total_seconds() < seconds
    except (TypeError, ValueError):
        return False


def newcomers(joined, most=20):
    """What the members' phones get of it: the last ones who came in."""
    there = {" ".join(str(m).split())[:60]: str(at)[:16] for m, at in joined.items() if re.fullmatch(r"20\d\d-\d\d-\d\dT\d\d:\d\d(:\d\d)?", str(at)[:19])} if isinstance(joined, dict) else {}
    return dict(sorted(there.items(), key=lambda x: x[1])[-most:])


def to_welcome(joined, now, me=None, done=()):
    """The members that this phone should say welcome to, the newest first. done: whom it has welcomed already."""
    return [m for m, at in sorted(newcomers(joined).items(), key=lambda x: x[1], reverse=True) if m != me and fresh(at, now) and f"{m}|{at}" not in (done or ())]


# ---- bank accounts that the members type in themselves
def hand_of(group, member):
    """"Ada (2)" is the second hand of Ada: both have one account."""
    first = re.sub(r" \(\d+\)$", "", str(member))
    return first if first in members_of(group) else member


def accounts_waiting(group, said, refused=None):
    """Accounts that wait for the admin: [{"member", "bank", "number", "name", "at", "before": the one until now or None, "phones":
    how many phones say to be this member}, ...]. refused: {member: "at" of the one that he did not approve}."""
    out, names = {}, members_of(group)
    for s in sorted((said or {}).values(), key=lambda s: (s.get("acct") or {}).get("at", "")):
        if not s.get("acct") or s["me"] not in names:
            continue
        member, acct = hand_of(group, s["me"]), s["acct"]
        have = logic.ajo_account(group, member)
        if same_account(have, acct):
            out.pop(member, None)  # (an older one from another phone doesn't come up again)
            continue
        if (refused or {}).get(member) == acct["at"]:
            continue
        out[member] = {"member": member, **acct, "before": have, "phones": sum(1 for x in said.values() if x["me"] in names and hand_of(group, x["me"]) == member)}
    return list(out.values())


def same_account(a, b):
    """The number decides, and the bank; the name can be written in another way."""
    plain = lambda x: re.sub(r"[\W_]+", "", str(x or "")).lower()
    return bool(a and b) and plain(a.get("number")) == plain(b.get("number")) and plain(a.get("bank")) == plain(b.get("bank"))


def claims(group, said, dismissed=()):
    """{member: when}: who says to have paid for this round, and is not ticked yet."""
    round_now = str(group.get("current_round", 1))
    ticks, order = (group.get("payments") or {}).get(round_now) or {}, group.get("order") or []
    collector = order[int(round_now) - 1] if 0 < int(round_now) <= len(order) else None
    out = {}
    for s in (said or {}).values():
        when = (s.get("paid") or {}).get(round_now)
        if when and s["me"] in order and s["me"] != collector and not ticks.get(s["me"]) and claim_name(round_now, s["me"], when) not in (dismissed or ()):
            out[s["me"]] = max(when, out.get(s["me"], ""))
    return out


def slip_of(group, said, member):
    """The phone that has laid down this member's receipt for the running round, or None."""
    number = str(group.get("current_round", 1))
    there = [(s["slip"][number], phone) for phone, s in (said or {}).items() if s["me"] == member and s.get("slip", {}).get(number)]
    return max(there)[1] if there else None


def claim_name(number, member, when):
    return f"{number}|{member}|{when}"


# ---------------------------------------------------------------------------
# WHO AM I, AND WHAT IS NEW, IN WORDS
# ---------------------------------------------------------------------------
def still_me(old, new, me):
    """The member's name in the new state. The admin can write a name differently: then it stands in the same place."""
    before, after = members_of(old or {}), members_of(new)
    if not me or me in after:
        return me
    if me in before and len(before) == len(after):
        k = before.index(me)
        if [n for i, n in enumerate(before) if i != k] == [n for i, n in enumerate(after) if i != k]:
            return after[k]
    return None  # ask again


def names_in_words(names, most=3):
    if len(names) > most:
        return f"{', '.join(names[:most - 1])} and {len(names) - most + 1} more"
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + f" and {names[-1]}"


def what_changed(old, new, me=""):
    """One sentence about the difference between two states of a group, for the members. "" when there is nothing to say."""
    if not old:
        return ""
    before, order = old.get("order") or [], new.get("order") or []
    was, now = int(old.get("current_round") or 1), int(new.get("current_round") or 1)
    if order and (not before or len(new.get("past_cycles") or []) > len(old.get("past_cycles") or [])):
        return f"The order is set. You collect in round {order.index(me) + 1} of {len(order)}." if me in order else f"The order is set. {order[0]} collects first."
    if before and not order:
        return "A new cycle is being prepared."
    if now > was and order:
        if now > len(order):
            return "All rounds are over."
        return f"Round {now} begins: it is your turn to collect!" if order[now - 1] == me else f"Round {now} begins. {order[now - 1]} collects."
    for who in ([order[now - 1]] if 0 < now <= len(order) else []) + order:  # money that goes to a wrong account doesn't come back: this comes first
        a, b = ((x.get("accounts") or {}).get(who) for x in (old, new))
        if a != b and b and (a or who == order[min(now, len(order)) - 1]):
            return f"{who}'s bank account was changed. Check the name before you send money." if a else f"{who}'s bank account is there now."
    if now == was and order:
        ticks, after = (old.get("payments") or {}).get(str(now)) or {}, (new.get("payments") or {}).get(str(now)) or {}
        fresh = [m for m in order if after.get(m) and not ticks.get(m)]
        if me and me in fresh:
            return "Your payment is confirmed." + (f" {len(fresh) - 1} more paid too." if len(fresh) > 1 else "")
        if fresh:
            return f"{names_in_words(fresh)} {'has' if len(fresh) == 1 else 'have'} paid."
        back = [m for m in order if ticks.get(m) and not after.get(m)]
        if back:
            return f"{names_in_words(back)} {'has' if len(back) == 1 else 'have'} not paid yet: the admin took the tick{'' if len(back) == 1 else 's'} back."
    a, b = old.get("members") or [], new.get("members") or []
    came = [m for m in b if m not in a]
    if came and len(b) > len(a):
        return f"{names_in_words(came)} {'is' if len(came) == 1 else 'are'} in the group now."
    if order != before:
        return "The order was changed."
    if (old.get("rules") or "") != (new.get("rules") or ""):
        return "The rules were changed."
    return ""


# ---------------------------------------------------------------------------
# A DRAW FOR EVERYBODY AT THE SAME TIME
# ---------------------------------------------------------------------------
def planned_draw(names, at_ms):
    """A draw at a time that everybody knows. Who collects when is drawn only then, so nobody can know it before."""
    return {"id": new_key(8), "at": int(at_ms), "names": list(names)}


def held_draw(before, names, given, at_ms, labels, shorts, kinds, amount, when, times):
    """The draw itself, for all the phones: given is the order (numbers in names), at the moment when the show begins,
    times: when each place begins and when its name is there, in seconds (for the page in the browser)."""
    return {"id": (before or {}).get("id") or new_key(8), "at": int(at_ms), "names": list(names), "given": list(given),
            "labels": list(labels), "shorts": list(shorts), "kinds": list(kinds), "amount": amount, "when": when,
            "times": [[round(a, 2), round(b, 2)] for a, b in times]}


def draw_of(raw):
    """A draw from the group's place, checked: planned (without "given") or held. None when there is none."""
    try:
        names = [" ".join(str(n).split())[:60] for n in raw["names"]][:200]
        out = {"id": str(raw["id"])[:12], "at": int(raw["at"]), "names": names}
        if len(names) < 2 or not 0 <= out["at"] < 4e12:
            return None
        if "given" not in raw:
            return out
        given = [int(k) for k in raw["given"]]
        labels, shorts, kinds = [str(x)[:40] for x in raw["labels"]], [str(x)[:40] for x in raw["shorts"]], [max(0, min(11, int(k))) for k in raw["kinds"]]
        if sorted(given) != list(range(len(names))) or not len(labels) == len(shorts) == len(kinds) == len(names):
            return None
        return {**out, "given": given, "labels": labels, "shorts": shorts, "kinds": kinds, "amount": str(raw.get("amount") or "")[:40], "when": str(raw.get("when") or "")[:40]}
    except (KeyError, TypeError, ValueError):
        return None


def pace_of(place, count):
    """The first ones are drawn slowly, the later ones faster (as in draw_show.py)."""
    return "a" if place == 0 else "b" if place <= (5 if count <= 7 else 3 if count <= 12 else 1) else "c"


# ---------------------------------------------------------------------------
# GOING THERE
# ---------------------------------------------------------------------------
class Away(Exception):
    """No internet, or the place doesn't answer."""


class No(Exception):
    """The place says no: somebody else has the pen, or it is full."""


class Post:
    """Lays down and fetches. Every call runs in a thread beside the app; the line stays open for the next one."""

    def __init__(self, base=None, seconds=12):
        from urllib.parse import urlsplit
        cut = urlsplit(base or PLACE)
        self.safe, self.host, self.port, self.query = cut.scheme == "https", cut.hostname, cut.port, cut.query
        self.seconds, self.lines, self.early, self.late = seconds, [], None, None

    def _new_line(self):
        import http.client
        if not self.safe:  # (only for tests on one computer)
            return http.client.HTTPConnection(self.host, self.port, timeout=self.seconds)
        import ssl
        try:
            import certifi
            trust = ssl.create_default_context(cafile=certifi.where())
        except Exception:
            trust = ssl.create_default_context()
        return http.client.HTTPSConnection(self.host, self.port, timeout=self.seconds, context=trust)

    def ask(self, method, path, value=None, more=""):
        """One question. Returns what JSON says. Raises Away or No."""
        if not self.host:
            raise Away("no place yet")
        body = None if value is None else json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        asked = "&".join(x for x in (self.query, more) if x)
        while True:
            old = bool(self.lines)
            line = self.lines.pop() if old else self._new_line()
            began = time.time()
            try:
                line.request(method, f"/{path}.json" + (f"?{asked}" if asked else ""), body, {"Content-Type": "application/json", "User-Agent": "Linton Finance Hub", "Accept": "application/json"})
                answer = line.getresponse()
                data = answer.read(3_000_000)
            except Exception as ex:
                line.close()
                if old:
                    continue  # a line that was open for a while is often dead: a new one
                raise Away(str(ex)[:120]) from None
            self._clock(answer.getheader("Date"), began, time.time())
            if answer.status in (200, 204):
                self.lines.append(line)
                if not data:
                    return None
                try:
                    return json.loads(data.decode("utf-8"))
                except ValueError:
                    raise Away("not JSON") from None
            line.close()
            what = f"{answer.status} {data[:120].decode('utf-8', 'replace')}"
            raise No(what) if answer.status in (400, 401, 403, 412) else Away(what)

    def _clock(self, words, began, ended):
        """Phones are often a minute off, and a draw has to begin at the same moment everywhere. Every answer says the
        second it was given in: a few of them together tell the time of the place to a part of a second."""
        from email.utils import parsedate_to_datetime
        try:
            second = parsedate_to_datetime(words).timestamp()
        except (TypeError, ValueError):
            return
        early, late = second - ended, second + 1 - began
        if self.early is None or early > self.late or late < self.early:  # the first one, or the phone's clock was changed
            self.early, self.late = early, late
        else:
            self.early, self.late = max(early, self.early), min(late, self.late)

    def now(self):
        """The time at the place, in milliseconds."""
        return int((time.time() + ((self.early + self.late) / 2 if self.early is not None else 0)) * 1000)

    # ---- the admin
    def lay_down(self, key, pen, number, value):
        """The newest state. number has to be larger than the last one, and the pen the same as at the first time."""
        at, words = place(key), lock(key, "a", value)
        if len(words) > MOST:
            raise No("too large")
        self.ask("PATCH", "", {f"a/{at}": {"v": number, "t": {".sv": "timestamp"}, "d": words}, f"p/{at}": {"k": pen, "n": number}}, "print=silent")

    def take_away(self, key, pen, number):
        """Not live any more: nothing stays there."""
        at = place(key)
        self.ask("PATCH", "", {f"a/{at}": None, f"m/{at}": None, f"r/{at}": None, f"p/{at}": {"k": pen, "n": number}}, "print=silent")

    def listen(self, key):
        """What the members' phones say."""
        return heard(key, self.ask("GET", f"m/{place(key)}"))

    # ---- everybody
    def number(self, key):
        """The number of the last change: a few letters only, so it can be asked often. None: the place is empty."""
        got = self.ask("GET", f"a/{place(key)}/v")
        return int(got) if isinstance(got, (int, float)) else None

    def fetch(self, key):
        """The newest state, or None when there is none."""
        got = self.ask("GET", f"a/{place(key)}")
        if got is None:
            return None
        value = unlock(key, "a", got.get("d")) if isinstance(got, dict) else None
        if not isinstance(value, dict) or not isinstance(value.get("group"), dict):
            raise No("not ours")
        value["v"] = int(got.get("v") or 0)
        return value

    def say(self, key, phone, value):
        self.ask("PUT", f"m/{place(key)}/{phone}", {"t": {".sv": "timestamp"}, "d": lock(key, "m", value)}, "print=silent")

    def say_goodbye(self, key, phone):
        self.ask("DELETE", f"m/{place(key)}/{phone}", None, "print=silent")
        self.drop(key, phone)

    # ---- receipts
    def give(self, key, phone, locked):
        self.ask("PUT", f"r/{place(key)}/{phone}", {"t": {".sv": "timestamp"}, "d": locked}, "print=silent")

    def receipt(self, key, phone):
        """The locked receipt, or None when there is none."""
        got = self.ask("GET", f"r/{place(key)}/{phone}")
        return got.get("d") if isinstance(got, dict) else None

    def drop(self, key, phone):
        self.ask("DELETE", f"r/{place(key)}/{phone}", None, "print=silent")

    def close(self):
        while self.lines:
            self.lines.pop().close()
