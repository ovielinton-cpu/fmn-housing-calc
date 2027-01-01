"""The link between MT5 and the trading journal. The rules, without a screen (trade_page.py has that).

A small helper (build_tools/mt5/Linton_Link.mq5) runs in MT5 on a PC or a VPS. It never trades. When a trade is closed it
sends the trades of the account to the place where the live groups lie too (see live_ajo.py), locked with a code that only
this phone and the helper know. It reads the account, so trades made by hand come along as well, also those from a phone.

  a/<place>          written by the app with its pen: your loss limits, locked {hub, "day 3255": 150, "week 3255": 400}: for each account its own
  p/<place>          the pen
  r/<place>/<slot>   one trading account: everything the helper sent last, locked

The code is the key of the place, as in an invitation to a group. The pen stays on this phone.
"""
import datetime
import json
import math
import re

import live_ajo as live

ADDRESS = live.PLACE.split("?")[0].rstrip("/")  # what has to be allowed in MT5
FILE = "Linton_Link.mq5"
KEEP = 3000                                      # so many trades are kept on the phone
WHY = {0: "hand", 1: "hand", 2: "hand", 3: "robot", 4: "sl", 5: "tp", 6: "out"}  # why it was closed
HOW = {0: "pc", 1: "phone", 2: "web", 3: "robot"}                                 # who opened it
OWN = re.compile(r"(m|c|r|z|pro|\.[a-z]{1,4}|_[a-z]{1,4}|#|\+)$")                  # what a broker hangs on a name


# ---------------------------------------------------------------------------
# THE LOCK, WITHOUT PRESSING IT TOGETHER (MT5 can't do that in the same way)
# ---------------------------------------------------------------------------
def lock(key, kind, value):
    data = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return live._short(b"\x03" + live._close(live._part(key, b"lock"), live._part(key, b"seal"), kind.encode("ascii"), data))


def unlock(key, kind, text):
    """What the helper locked, or None."""
    try:
        raw = live._long(str(text))
        if raw[:1] != b"\x03":
            return None
        return json.loads(live._open(live._part(key, b"lock"), live._part(key, b"seal"), kind.encode("ascii"), raw[1:]).decode("utf-8", "replace"))
    except Exception:
        return None


# ---------------------------------------------------------------------------
# WHAT THIS PHONE KNOWS ABOUT ITS LINK
# ---------------------------------------------------------------------------
def new_link(now):
    return {"key": live.new_key(), "pen": live.new_key(), "n": 0, "since": now.date().isoformat(), "seen": {}, "accounts": {}}


def sound_link(saved):
    """What was kept, or None."""
    try:
        one = json.loads(saved) if isinstance(saved, str) else saved
        if not isinstance(one, dict) or not live.KEY.fullmatch(str(one["key"])) or not live.KEY.fullmatch(str(one["pen"])):
            return None
    except (KeyError, TypeError, ValueError):
        return None
    return {"key": one["key"], "pen": one["pen"], "n": one["n"] if isinstance(one.get("n"), int) else 0, "since": str(one.get("since") or "")[:10],
            "seen": {str(k)[:12]: int(v) for k, v in one["seen"].items() if isinstance(v, (int, float))} if isinstance(one.get("seen"), dict) else {},
            "accounts": {str(k)[:12]: v for k, v in one["accounts"].items() if isinstance(v, dict)} if isinstance(one.get("accounts"), dict) else {}}


def helper(source, key=""):
    """The helper file for MT5, with the code in it."""
    found = re.search(r'(input string InpCode\s*=\s*)""', source)
    return source[:found.start()] + found.group(1) + f'"{key}"' + source[found.end():]


# ---------------------------------------------------------------------------
# WHAT THE HELPER SAYS
# ---------------------------------------------------------------------------
def _num(x, least=-1e12, most=1e12):
    return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and least <= x <= most else 0.0


def _text(x, most):
    return " ".join("".join(c for c in str(x if x is not None else "") if c.isprintable()).split())[:most]


def module(comment, magic=0, how=""):
    """The name that stands on the order is the name of the EA or of its module, exactly as the EA wrote it. What MT5 writes there by
    itself is none."""
    words = _text(comment, 40)
    if re.match(r"^\[?(sl|tp|so)\b", words, re.I) or re.match(r"^(from|to|close(d)?|partial close|cancelled|deleted)\s?#", words, re.I):
        words = ""
    if words:
        return words
    return f"EA {int(magic)}" if magic else "By hand" if how in ("pc", "phone", "web") else ""


def account(raw):
    """One account as the helper told it, checked: {"acc", "srv", "cur", "demo", "lev", "bal", "eq", "at", "open", "cash", "trades"}.
    None when it isn't one."""
    if not isinstance(raw, dict) or not isinstance(raw.get("trades"), list):
        return None
    off = int(_num(raw.get("off"), -86400, 86400))
    acc = _text(raw.get("acc"), 8)
    utc = lambda t: int(_num(t, 0, 4e10)) - off if t else 0
    out = {"acc": acc, "srv": _text(raw.get("srv"), 40), "cur": _text(raw.get("cur"), 5).upper() or "USD", "demo": bool(raw.get("demo")), "lev": int(_num(raw.get("lev"), 0, 1e10)),
           "bal": _num(raw.get("bal")), "eq": _num(raw.get("eq")), "at": int(_num(raw.get("at"), 0, 4e10)), "open": [], "cash": [], "trades": []}
    for r in raw["trades"][:2000]:
        try:
            how = HOW.get(r[13], "")
            out["trades"].append({"id": f"{acc}-{int(r[0])}", "sym": _text(r[1], 20), "side": 1 if r[2] > 0 else -1, "lots": _num(r[3], 0), "in": utc(r[4]), "out": utc(r[5]), "a": _num(r[6], 0), "b": _num(r[7], 0),
                                  "net": round(_num(r[8]), 2), "mod": module(r[10], int(r[9]), how), "magic": int(r[9]), "why": WHY.get(r[11], ""), "risk": round(_num(r[12], 0), 2), "how": how, "cur": out["cur"], "acc": acc})
        except (TypeError, ValueError, IndexError, KeyError):
            continue
    for r in (raw.get("open") if isinstance(raw.get("open"), list) else [])[:60]:
        try:
            out["open"].append({"id": f"{acc}-{int(r[0])}", "sym": _text(r[1], 20), "side": 1 if r[2] > 0 else -1, "lots": _num(r[3], 0), "in": utc(r[4]), "a": _num(r[5], 0), "net": round(_num(r[6]), 2), "mod": module(r[8], int(r[7]))})
        except (TypeError, ValueError, IndexError, KeyError):
            continue
    for r in (raw.get("cash") if isinstance(raw.get("cash"), list) else [])[:60]:
        try:
            out["cash"].append({"id": f"{acc}-{int(r[0])}", "at": utc(r[1]), "amount": round(_num(r[2]), 2)})
        except (TypeError, ValueError, IndexError, KeyError):
            continue
    return out


# ---------------------------------------------------------------------------
# GOING THERE
# ---------------------------------------------------------------------------
def lay_down(post, link, limits):
    """Opens the place, or tells the helper your new loss limits, {account: (day, week)}. Returns the link with its new number."""
    at, number = live.place(link["key"]), live.next_number(link["n"], post.now())
    value = {"hub": "trades"}
    for acc, (day, week) in limits.items():
        value.update({f"day {acc}": round(float(day or 0), 2), f"week {acc}": round(float(week or 0), 2)})
    post.ask("PATCH", "", {f"a/{at}": {"v": number, "t": {".sv": "timestamp"}, "d": lock(link["key"], "s", value)}, f"p/{at}": {"k": link["pen"], "n": number}}, "print=silent")
    return {**link, "n": number}


def take_away(post, link):
    """The link ends: nothing stays there, and the helper is told so at its next try."""
    post.take_away(link["key"], link["pen"], live.next_number(link["n"], post.now()))


def look(post, link):
    """What is new there: ({slot: account}, {slot: when it was written}). Only what has changed is fetched."""
    at, new, seen = live.place(link["key"]), {}, {}
    there = post.ask("GET", f"r/{at}", None, "shallow=true")
    for slot in list(there)[:12] if isinstance(there, dict) else ():
        if not re.fullmatch(r"[A-Za-z0-9_-]{12}", slot):
            continue
        when = post.ask("GET", f"r/{at}/{slot}/t")
        if not isinstance(when, (int, float)):
            continue
        seen[slot] = int(when)
        if link["seen"].get(slot) == int(when):
            continue
        text = post.ask("GET", f"r/{at}/{slot}/d")
        one = account(unlock(link["key"], "t", text)) if isinstance(text, str) else None
        if one:
            new[slot] = one
        else:
            seen.pop(slot)  # (somebody else's, or it was written just now: look again next time)
    return new, seen


def about(one):
    """What is kept of an account beside its trades."""
    return {k: one[k] for k in ("acc", "srv", "cur", "demo", "lev", "bal", "eq", "at", "open", "cash")}


def plain(symbol):
    """XAUUSDm, XAUUSDc -> XAUUSD"""
    short = OWN.sub("", str(symbol))
    return short if len(short) >= 4 else str(symbol)


def when(seconds):
    return datetime.datetime.fromtimestamp(seconds)
