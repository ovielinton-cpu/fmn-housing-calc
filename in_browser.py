"""The app online, for phones that can't have the Android app (iPhones above all): Python runs inside the browser there, and
nothing of it on a server. main.py loads this first, and only there.

A browser gives Python no threads and no line to the internet. So work that runs beside the screen in the phone app is done
at once here, and a question to the internet goes through the browser itself: the work stops at the question, the app goes
on, and when the answer is there the work begins again and finds it waiting."""
import asyncio
import importlib
import sys
import types

LINES = {"answers": None, "at": 0}


class _Question(BaseException):
    """Not answered yet. (Not an Exception, so that nobody on the way takes it for "no internet".)"""

    def __init__(self, method, url, body):
        super().__init__(url)
        self.method, self.url, self.body = method, url, body


class _Answer:
    def __init__(self, status, data):
        self.status, self.data = status, data

    def read(self, _most=None):
        return self.data

    def getheader(self, _name):
        return None  # what else came with it stays in the browser

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


def ask(method, url, body=None):
    """The answer to this question. The first time there is none yet: at_once() fetches it."""
    known = LINES["answers"]
    if known is None:
        raise OSError("ask only from asyncio.to_thread()")
    if LINES["at"] >= len(known):
        raise _Question(method, url, body)
    got = known[LINES["at"]]
    LINES["at"] += 1
    if isinstance(got, Exception):
        raise got
    return got


async def _fetch(q, seconds=15):
    from pyodide.http import pyfetch
    more = {} if q.body is None else {"body": q.body.decode("utf-8") if isinstance(q.body, bytes) else q.body}  # (no header of our own: a browser would have to ask for leave first)
    try:
        got = await asyncio.wait_for(pyfetch(q.url, method=q.method, cache="no-store", credentials="omit", **more), seconds)
        return _Answer(got.status, await asyncio.wait_for(got.bytes(), seconds))
    except Exception as ex:
        return OSError(str(ex)[:120] or "no answer")


async def at_once(work, *args, **more):
    """What asyncio.to_thread() is here."""
    answers = []
    while True:
        await asyncio.sleep(0)
        LINES["answers"], LINES["at"] = answers, 0
        try:
            return work(*args, **more)
        except _Question as q:
            question = q
        except ImportError:  # it needs one of the parts that come later
            if PARTS["here"]:
                raise
            question = None
        finally:
            LINES["answers"] = None
        if question is None:
            await parts()
        else:
            answers.append(await _fetch(question))


PARTS = {"here": False, "way": None}


async def parts():
    """What a receipt and a PDF need, and the towns of the world. It is large, so it comes when the app is open already."""
    async def bring():
        from pyodide.http import pyfetch
        got = await pyfetch("more.tar.gz")
        if got.status != 200:
            raise OSError(f"more.tar.gz {got.status}")
        await got.unpack_archive(format="gztar")
        importlib.invalidate_caches()
        PARTS["here"] = True
    if not PARTS["here"]:
        if PARTS["way"] is None or PARTS["way"].done():
            PARTS["way"] = asyncio.ensure_future(bring())
        await asyncio.shield(PARTS["way"])


class _Line:
    """Looks like http.client.HTTPSConnection to live_ajo.py."""

    def __init__(self, host, port=None, safe=True, **_more):
        self.home, self.asked = f"{'https' if safe else 'http'}://{host}{f':{port}' if port else ''}", None

    def request(self, method, path, body=None, _headers=None):
        self.asked = (method, self.home + path, body)

    def getresponse(self):
        return ask(*self.asked)

    def close(self):
        pass


async def same_clock(post):
    """A draw begins at the same moment everywhere. In the phone app every answer tells the time; here only answers of this
    very website do. Several of them together tell it to a part of a second."""
    import time
    from pyodide.http import pyfetch
    for n in range(5):
        try:
            began = time.time()
            got = await asyncio.wait_for(pyfetch(f"version.json?now={int(began * 1000)}", method="HEAD", cache="no-store"), 8)
            if not int(got.headers.get("age") or 0):
                post._clock(got.headers.get("date"), began, time.time())
        except Exception:
            pass
        await asyncio.sleep(0.27)


def settle():
    """Puts all of this in the places where the app looks for it."""
    import urllib.request
    import live_ajo
    asyncio.to_thread = at_once
    if "ssl" not in sys.modules:
        try:
            __import__("ssl")
        except ImportError:  # the browser takes care of the lock
            sys.modules["ssl"] = types.SimpleNamespace(create_default_context=lambda *a, **k: None)
    urllib.request.urlopen = lambda url, *a, **k: ask("GET", getattr(url, "full_url", url))
    live_ajo.Post._new_line = lambda self: _Line(self.host, self.port, self.safe)
    make = live_ajo.Post.__init__

    def made(self, *args, **more):
        make(self, *args, **more)
        asyncio.ensure_future(same_clock(self))
    live_ajo.Post.__init__ = made


def time_zone():
    """The name of the phone's time zone, like Africa/Lagos: it tells the country, and is sent nowhere."""
    try:
        from js import Intl
        return str(Intl.DateTimeFormat.new().resolvedOptions().timeZone)
    except Exception:
        return ""


EDGE = {"bottom": 0.0, "tell": None, "line": None}


def watch_the_edge():
    """An iPhone has a line at the bottom of its screen. The page around the app measures the room for it (hub.js) and says
    so here; EDGE["tell"] is called when it has changed."""
    from js import BroadcastChannel
    from pyodide.ffi import create_proxy

    def heard(e):
        try:
            now = max(0.0, min(80.0, float(e.data)))
        except (TypeError, ValueError):
            return  # a question from another page
        if now != EDGE["bottom"]:
            EDGE["bottom"] = now
            if EDGE["tell"]:
                EDGE["tell"]()
    line = BroadcastChannel.new("hub")
    line.onmessage = create_proxy(heard)
    line.postMessage("?")
    EDGE["line"] = line


def ready():
    """Tells the page around the app that it can put the loading picture away."""
    from js import postMessage
    postMessage("hub:ready")

    async def later():
        await asyncio.sleep(12)
        try:
            await parts()
        except Exception:
            pass  # asked again when it is needed
    asyncio.ensure_future(later())


settle()
try:
    watch_the_edge()
except Exception:  # an old browser: the app stands on the line, as before
    pass
