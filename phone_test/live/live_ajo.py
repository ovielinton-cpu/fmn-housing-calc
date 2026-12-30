"""Live Ajo: the members of a group see on their own phones what the admin does, a few seconds later. The rules, without
a screen (live_page.py has that).

How it works. The admin's phone keeps the group, as always. When the group is live, every change is also laid down in one
place on the internet, and the phones of the members fetch it there. What lies there is locked: the key is in the
invitation the admin sends to the members, and nowhere else, so neither Google nor we can read a name or an amount.
Only the admin's phone has the pen, a second secret, and without it nothing in that place can be changed.

  a/<place>          the newest state of the group, locked: {v: number of the change, t: when, d: the group}
  p/<place>          the pen (nobody can read it): {k: the pen, n: number of the last change}
  m/<place>/<phone>  what one member's phone says: who it belongs to, and "I have paid", locked as well"""
import base64
import datetime
import hashlib
import hmac
import json
import os
import re
import time
import zlib

LINK = "https://ovielinton-cpu.github.io/ajo/#"
SCHEME = "lintonhub://ajo/"
KEY = re.compile(r"[A-Za-z0-9_-]{22}")
MOST = 60_000                   # letters that fit in one state (see build_tools/live/rules.json)
SAYS_KEEP = 3                   # rounds a member's phone remembers "I have paid" for


# ---------------------------------------------------------------------------
# KEYS, AND THE LOCK
# ---------------------------------------------------------------------------
def _short(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _long(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def new_key():
    """22 letters and digits that nobody can guess (128 bits of chance)."""
    return _short(os.urandom(16))


def phone_name():
    """What this phone is called in one group: 12 letters by chance, nothing about the phone or its owner."""
    return _short(os.urandom(9))


def _part(key, what):
    return hmac.new(_long(key), b"linton live ajo: " + what, hashlib.sha256).digest()


def place(key):
    """Where the group lies. Who knows the place but not the key finds only locked data."""
    return _short(_part(key, b"place")[:16])


def _stream(key, nonce, length):
    out = bytearray()
    for n in range(0, (length + 31) // 32):
        out += hmac.new(key, nonce + n.to_bytes(4, "big"), hashlib.sha256).digest()
    return bytes(out[:length])


def lock(key, kind, value):
    """Anything that JSON can hold, locked. kind: what it is for, so that nothing can be put in another's place.
    (A stream from HMAC-SHA256 in counter mode, sealed with a second HMAC: both are in every Python and in every browser.)"""
    data = zlib.compress(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), 9)
    nonce = os.urandom(12)
    body = bytes(a ^ b for a, b in zip(data, _stream(_part(key, b"lock"), nonce, len(data))))
    seal = hmac.new(_part(key, b"seal"), kind.encode("ascii") + b"|" + nonce + body, hashlib.sha256).digest()[:16]
    return _short(b"\x01" + nonce + body + seal)


def unlock(key, kind, text, most=2_000_000):
    """What was locked, or None when the key doesn't fit or something was changed on the way."""
    try:
        raw = _long(str(text))
        nonce, body, seal = raw[1:13], raw[13:-16], raw[-16:]
        if raw[:1] != b"\x01" or len(raw) < 30:
            return None
        if not hmac.compare_digest(seal, hmac.new(_part(key, b"seal"), kind.encode("ascii") + b"|" + nonce + body, hashlib.sha256).digest()[:16]):
            return None
        opener = zlib.decompressobj()
        out = opener.decompress(bytes(a ^ b for a, b in zip(body, _stream(_part(key, b"lock"), nonce, len(body)))), most)
        return None if opener.unconsumed_tail else json.loads(out.decode("utf-8"))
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
        found = re.search(start + r"([A-Za-z0-9_-]{22})(?![A-Za-z0-9_-])", text)
        if found:
            return found.group(1)
    return None


# ---------------------------------------------------------------------------
# WHAT IS LAID DOWN
# ---------------------------------------------------------------------------
LEFT_OUT = ("last_shared_at", "last_sent_on", "by_money", "round_since", "live")  # only the admin's own phone needs these


def state(group, number, code, draw=None):
    """What the members' phones get: the group itself, and a draw that is planned or was held."""
    copy = {k: v for k, v in group.items() if k not in LEFT_OUT}
    copy["is_admin"] = False
    copy["currency"] = group.get("currency") or code
    out = {"v": number, "group": copy}
    if draw:
        out["draw"] = draw
    return out


def print_of(group):
    """Tells one state of the group from another."""
    copy = {k: v for k, v in group.items() if k not in LEFT_OUT and k != "updated_at"}
    draw = (group.get("live") or {}).get("draw")
    return hashlib.sha256(json.dumps([copy, draw], sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")).hexdigest()[:20]


def is_live(group):
    live = group.get("live") if isinstance(group, dict) else None
    return isinstance(live, dict) and bool(KEY.fullmatch(str(live.get("key") or ""))) and not live.get("over")


def is_mine(group):
    """Does this phone have the pen?"""
    return is_live(group) and bool(group.get("is_admin", True)) and bool(KEY.fullmatch(str(group["live"].get("pen") or "")))


def go_live(group):
    """A group gets its place. (Again: a new place, and who should not see it any more stays behind.)"""
    group["live"] = {"key": new_key(), "pen": new_key(), "v": 0, "sent": "", "since": datetime.date.today().isoformat(), "says": {}}
    return group["live"]


# ---------------------------------------------------------------------------
# WHAT A MEMBER'S PHONE SAYS
# ---------------------------------------------------------------------------
def says(me, paid=None, app=""):
    """paid: {"4": "2026-12-30T10:12"}, the rounds this member says to have paid for."""
    paid = {k: v for k, v in (paid or {}).items() if re.fullmatch(r"\d{1,3}", str(k)) and isinstance(v, str)}
    return {"me": str(me or "")[:60], "paid": dict(sorted(paid.items(), key=lambda x: int(x[0]))[-SAYS_KEEP:]), "app": app}


def heard(key, answers):
    """{phone: what it says} from what lies in m/<place>. What can't be read is left out: anybody can write there who
    knows the place, but not in our words."""
    out = {}
    for phone, note in (answers or {}).items() if isinstance(answers, dict) else ():
        said = unlock(key, "m", note.get("d"), 20_000) if isinstance(note, dict) and isinstance(phone, str) else None
        if isinstance(said, dict):
            paid = said.get("paid") if isinstance(said.get("paid"), dict) else {}
            out[phone] = {"me": " ".join(str(said.get("me") or "").split())[:60], "at": int(note.get("t") or 0),
                          "paid": {str(k): str(v)[:16] for k, v in list(paid.items())[:9] if re.fullmatch(r"\d{1,3}", str(k))}}
    return out


def who_is_in(group, said):
    """(members whose phone follows the group, how many phones only look on)."""
    names = set(group.get("order") or group.get("members") or [])
    there = {s["me"] for s in said.values() if s["me"] in names}
    return [m for m in (group.get("order") or group.get("members") or []) if m in there], sum(1 for s in said.values() if s["me"] not in names)


def claims(group, said, dismissed=()):
    """{member: when}: who says to have paid for this round, and is not ticked yet."""
    round_now = str(group.get("current_round", 1))
    ticks = (group.get("payments") or {}).get(round_now) or {}
    out = {}
    for s in said.values():
        when = s["paid"].get(round_now)
        if when and s["me"] in ticks and not ticks[s["me"]] and f"{round_now}|{s['me']}|{when}" not in dismissed:
            out[s["me"]] = max(when, out.get(s["me"], ""))
    return out


# ---------------------------------------------------------------------------
# WHAT IS NEW, IN WORDS
# ---------------------------------------------------------------------------
def names_in_words(names, most=3):
    if len(names) > most:
        return f"{', '.join(names[:most - 1])} and {len(names) - most + 1} more"
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + f" and {names[-1]}"


def what_changed(old, new, me=""):
    """One sentence about the difference between two states of a group, for the members. "" when there is nothing to say."""
    if not old:
        return ""
    if (old.get("order") or []) != (new.get("order") or []) and new.get("order") and not old.get("order"):
        order = new["order"]
        return f"The order is set. You collect in round {order.index(me) + 1}." if me in order else f"The order is set. {order[0]} collects first."
    was, now = int(old.get("current_round") or 1), int(new.get("current_round") or 1)
    order = new.get("order") or []
    if now > was and order:
        if now > len(order):
            return "All rounds are over."
        return f"Round {now}: it is your turn to collect!" if order[now - 1] == me else f"Round {now} begins. {order[now - 1]} collects."
    if now == was:
        before, after = (old.get("payments") or {}).get(str(now)) or {}, (new.get("payments") or {}).get(str(now)) or {}
        fresh = [m for m, paid in after.items() if paid and not before.get(m)]
        if me and me in fresh:
            return "Your payment is confirmed." + (f" {len(fresh) - 1} more paid too." if len(fresh) > 1 else "")
        if fresh:
            return f"{names_in_words(fresh)} {'has' if len(fresh) == 1 else 'have'} paid."
    if sorted(old.get("members") or []) != sorted(new.get("members") or []):
        joined = [m for m in new.get("members") or [] if m not in (old.get("members") or [])]
        if joined:
            return f"{names_in_words(joined)} {'is' if len(joined) == 1 else 'are'} in the group now."
    if order != (old.get("order") or []):
        return "The order was changed."
    return ""


# ---------------------------------------------------------------------------
# A DRAW FOR EVERYBODY AT THE SAME TIME
# ---------------------------------------------------------------------------
def plan_draw(names, at_ms, plan, shown):
    """The order is drawn when the draw is planned, by the admin's phone and its own source of chance, and nobody gets to
    see it before the time comes. plan: the dates of the rounds; shown: what the show needs (see draw_show.live)."""
    import random
    given = list(range(len(names)))
    random.SystemRandom().shuffle(given)
    return {"id": _short(os.urandom(6)), "at": int(at_ms), "names": list(names), "given": given, "plan": plan, "shown": shown}


def draw_of(raw):
    """A planned draw from the group's place, checked. None when there is none."""
    try:
        names, given = [str(n)[:60] for n in raw["names"]], [int(k) for k in raw["given"]]
        shown = raw["shown"]
        if sorted(given) != list(range(len(names))) or not 2 <= len(names) <= 200:
            return None
        labels, shorts, kinds = ([str(x)[:40] for x in shown[k]] for k in ("labels", "shorts", "kinds"))
        kinds = [max(0, min(11, int(k))) for k in kinds]
        if not len(labels) == len(shorts) == len(kinds) == len(names):
            return None
        plan = raw.get("plan") if isinstance(raw.get("plan"), dict) else {}
        return {"id": str(raw["id"])[:20], "at": int(raw["at"]), "names": names, "given": given, "plan": plan,
                "shown": {"labels": labels, "shorts": shorts, "kinds": kinds, "amount": str(shown.get("amount") or "")[:40]}}
    except (KeyError, TypeError, ValueError):
        return None


def draw_seconds(count):
    """About how long the show takes: the ring turns once for every member but the last."""
    return 4.5 + sum(7.2 if k == 0 else 5.6 if k <= (5 if count <= 7 else 3 if count <= 12 else 1) else 4.0 for k in range(count))


# ---------------------------------------------------------------------------
# GOING THERE
# ---------------------------------------------------------------------------
class Away(Exception):
    """No internet, or the place doesn't answer."""


class No(Exception):
    """The place says no: somebody else has the pen, or it is full."""


class Post:
    """Lays down and fetches. Every call runs in a thread beside the app; the line stays open for the next one."""

    def __init__(self, base, seconds=12):
        from urllib.parse import urlsplit
        cut = urlsplit(base)
        self.safe, self.host, self.port, self.query = cut.scheme == "https", cut.hostname, cut.port, cut.query
        self.seconds, self.lines, self.ahead = seconds, [], 0.0   # ahead: how far the place's clock is before ours, in seconds
        self.seen_clock = False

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
        body = None if value is None else json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        asked = "&".join(x for x in (self.query, more) if x)
        for again in (True, False):
            old = bool(self.lines)
            line = self.lines.pop() if old else self._new_line()
            began = time.time()
            try:
                line.request(method, f"/{path}.json" + (f"?{asked}" if asked else ""), body, {"Content-Type": "application/json", "User-Agent": "Linton Finance Hub", "Accept": "application/json"})
                answer = line.getresponse()
                data = answer.read(3_000_000)
            except Exception as ex:
                line.close()
                if old and again:
                    continue  # a line that was open for a while is often dead: a new one
                raise Away(str(ex)[:120]) from None
            self._clock(answer.getheader("Date"), began)
            if answer.status in (200, 204):
                self.lines.append(line)
                if not data:
                    return None
                try:
                    return json.loads(data.decode("utf-8"))
                except ValueError:
                    raise Away("not JSON") from None
            line.close()
            if answer.status in (400, 401, 403, 412):
                raise No(f"{answer.status} {data[:120].decode('utf-8', 'replace')}")
            raise Away(f"{answer.status} {data[:120].decode('utf-8', 'replace')}")
        raise Away("no line")

    def _clock(self, words, began):
        """Phones are often a minute off. A draw has to begin at the same moment everywhere."""
        from email.utils import parsedate_to_datetime
        try:
            theirs = parsedate_to_datetime(words).timestamp() + 0.5
        except (TypeError, ValueError):
            return
        off = theirs - (began + time.time()) / 2
        self.ahead = off if not self.seen_clock or abs(off - self.ahead) > 3 else self.ahead * 0.7 + off * 0.3
        self.seen_clock = True

    def now(self):
        """The time at the place, in milliseconds."""
        return int((time.time() + self.ahead) * 1000)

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
        self.ask("PATCH", "", {f"a/{at}": None, f"m/{at}": None, f"p/{at}": {"k": pen, "n": number}}, "print=silent")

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

    def close(self):
        while self.lines:
            self.lines.pop().close()
