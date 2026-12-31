

# ---- Test builds only (build.sh adds this to storm_page.py): writes down what is in the sky, so that the test's player can aim.
import os as _os, sys as _sys
_me = _sys.modules[__name__]
_FILE = _os.path.join(_os.environ.get("FLET_APP_STORAGE_DATA") or _os.environ.get("HOME") or ".", "storm_now.json")
_LOG = _FILE.replace("storm_now.json", "storm_log.txt")
print("NFH-STORM", _FILE, flush=True)


def _note(words):
    with open(_LOG, "a") as f:
        f.write(f"{time.monotonic():.3f} {words}\n")


def _dump(self):
    try:
        g = self.game
        sky = [{"kind": f.kind, "from": f.start, "to": f.to, "sent": f.sent + self.lost_time, "takes": f.takes, "left": f.left} for f in self.fliers if f.flies]
        s = {"on": self.on, "paused": self.paused, "sky": sky, "shield": g.shield if g else 0, "score": g.score if g else 0, "month": g.month if g else 0, "ground": self.g.ground, "W": self.g.W, "H": self.g.H, "over": bool(g and g.over), "taps": g.taps if g else 0, "shot": g.shot if g else 0,
             "off": time.clock_gettime(getattr(time, "CLOCK_BOOTTIME", time.CLOCK_MONOTONIC)) - time.monotonic()}
        with open(_FILE + ".tmp", "w") as f:
            f.write(json.dumps(s))
        _os.replace(_FILE + ".tmp", _FILE)
    except Exception as ex:
        print("NFH-STORM trouble", ex, flush=True)


def _wrap(name):
    old = getattr(BillStorm, name)

    def new(self, *a, **k):
        if name == "struck":
            f = a[0]; x, y = self.where(f); _note(f"struck {f.kind} after {self.clock() - f.sent:.2f} of {f.takes:.2f}; seen {a[1]:.0f},{a[2]:.0f} reckoned {x:.0f},{y:.0f}")
        if name == "arrived":
            f = a[0]; _note(f"landed {f.kind} after {self.clock() - f.sent:.2f} of {f.takes:.2f}")
        if name == "missed":
            _note(f"missed at {a[0].local_position.x:.0f},{a[0].local_position.y:.0f}")
        out = old(self, *a, **k)
        if hasattr(self, "fliers") and hasattr(self, "g"):
            _dump(self)
        return out
    setattr(BillStorm, name, new)


for _n in ("launch", "park", "struck", "arrived", "missed", "rest", "head_line"):
    _wrap(_n)
