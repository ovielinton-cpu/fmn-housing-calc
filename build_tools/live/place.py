"""The online place of live Ajo: a Firebase Realtime Database on the free plan. Run by the workflow "Live Ajo", which
Google gives a key for one hour (see google_play_setup.sh). The owner made the Firebase project "Linton Live" and gave
the robot the role Editor in it.

look: what is there. "set up": the database, and its rules (rules.json). rules: only the rules. clean: groups that
nobody has touched for a year. remove: a group that was reported goes off the internet, and can't come back."""
import json
import os
import re
import secrets
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).parent
TOKEN, WHAT = os.environ["GOOGLE_TOKEN"], os.environ.get("WHAT", "look")
RELEASE = (HERE.parent / "store" / "google_project.txt").read_text().split()[1]
WHERE = "europe-west1"  # Belgium: the nearest one to West Africa


def call(method, url, body=None, project="", quiet=False):
    head = {"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"}
    if project:
        head["X-Goog-User-Project"] = project
    data = body if isinstance(body, bytes) else None if body is None else json.dumps(body).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data, head, method=method), timeout=90) as answer:
            text = answer.read().decode()
            return json.loads(text) if text.strip() else {}
    except urllib.error.HTTPError as ex:
        text = ex.read().decode("utf-8", "replace")
        try:
            text = json.loads(text)["error"]
            text = text if isinstance(text, str) else text.get("message", str(text))
        except (ValueError, KeyError, TypeError):
            pass
        if not quiet:
            print(f"  {method} {url.split('?')[0]}: {ex.code} {str(text)[:400]}")
        return {"failed": ex.code, "why": str(text)}


def find():
    """The project of live Ajo, among those that the robot may see."""
    got = call("GET", "https://cloudresourcemanager.googleapis.com/v1/projects?pageSize=100")
    all_of_them = [p for p in got.get("projects", []) if p.get("lifecycleState") == "ACTIVE" and p["projectId"] != RELEASE]
    print("projects the robot may work in:", [(p["projectId"], p.get("name")) for p in all_of_them] or "none yet")
    named = [p for p in all_of_them if "live" in (p["projectId"] + p.get("name", "")).lower()]
    return (named or all_of_them or [None])[0]


def wait_for(name, base, project):
    for _ in range(30):
        got = call("GET", f"{base}/{name}", project=project)
        if got.get("done") or got.get("failed"):
            return got
        time.sleep(4)
    return {}


def database(p, make):
    """The address of the database, or ""."""
    base, number = "https://firebasedatabase.googleapis.com/v1beta", p["projectNumber"]
    got = {}
    for project in (p["projectId"], ""):
        got = call("GET", f"{base}/projects/{number}/locations/-/instances", project=project, quiet=not make)
        if "failed" not in got:
            break
    if got.get("instances"):
        one = got["instances"][0]
        print("database:", one.get("databaseUrl"), one.get("state"), one.get("type"))
        return one["databaseUrl"]
    if not make:
        print("database: none yet", got.get("why", "")[:200])
        return ""
    for service in ("firebasedatabase.googleapis.com", "firebase.googleapis.com"):
        for project in (p["projectId"], ""):
            on = call("POST", f"https://serviceusage.googleapis.com/v1/projects/{number}/services/{service}:enable", {}, project=project)
            if "failed" not in on:
                if on.get("name", "").startswith("operations/") and not on.get("done"):
                    wait_for(on["name"], "https://serviceusage.googleapis.com/v1", project)
                print("switched on:", service)
                break
    for again in range(6):
        made = call("POST", f"{base}/projects/{number}/locations/{WHERE}/instances?databaseId={p['projectId']}-default-rtdb", {"type": "DEFAULT_DATABASE"}, project=p["projectId"])
        if made.get("databaseUrl"):
            print("made:", made["databaseUrl"])
            return made["databaseUrl"]
        time.sleep(15)  # Google needs a moment to know what was switched on
    return ""


def rules(url):
    done = call("PUT", f"{url}/.settings/rules.json", (HERE / "rules.json").read_bytes())
    there = call("GET", f"{url}/.settings/rules.json")
    same = isinstance(there, dict) and there.get("rules") == json.loads((HERE / "rules.json").read_text())["rules"]
    print("rules:", done if "failed" in done else "written", "| the same as in rules.json:", same)
    return same


def count(url):
    a, m, p = (call("GET", f"{url}/{x}.json?shallow=true") or {} for x in "amp")
    print(f"groups that are live: {len(a)}; groups with members in them: {len(m)}; places used so far: {len(p)}")


def clean(url):
    old, gone = (time.time() - 365 * 86400) * 1000, 0
    for g in call("GET", f"{url}/a.json?shallow=true") or {}:
        when = call("GET", f"{url}/a/{g}/t.json")
        if isinstance(when, (int, float)) and when < old:
            call("PATCH", f"{url}/.json?print=silent", {f"a/{g}": None, f"m/{g}": None, f"r/{g}": None})
            gone += 1
    print("taken away after a year without a change:", gone)


def remove(url, number):
    """x/<number> stays, so that the admin's phone can't lay the group down again."""
    if not re.fullmatch(r"[A-Za-z0-9_-]{22}", number):
        sys.exit("The number of a group has 22 letters and digits.")
    there = call("GET", f"{url}/a/{number}/t.json")
    call("PATCH", f"{url}/.json?print=silent", {f"a/{number}": None, f"m/{number}": None, f"r/{number}": None, f"x/{number}": True})
    print("taken off:", "it was there" if isinstance(there, (int, float)) else "nothing was there", "| still there:", call("GET", f"{url}/a/{number}.json") is not None and bool(call("GET", f"{url}/a/{number}.json")))


def try_a_removed_one(url):
    """Somebody lays down a group; it is removed; the same phone tries again."""
    number, pen = secrets.token_urlsafe(16), secrets.token_urlsafe(16)

    def lay(n):
        body = json.dumps({f"p/{number}": {"k": pen, "n": n}, f"a/{number}": {"v": n, "t": {".sv": "timestamp"}, "d": "x" * 60}}).encode()
        try:
            with urllib.request.urlopen(urllib.request.Request(f"{url}/.json?print=silent", body, {"Content-Type": "application/json"}, method="PATCH"), timeout=60):
                return True
        except urllib.error.HTTPError:
            return False
    first = lay(5)
    remove(url, number)
    again = lay(6)
    call("PATCH", f"{url}/.json?print=silent", {f"p/{number}": None, f"a/{number}": None, f"x/{number}": None})
    print("a removed group: could be laid down", first, "| and again after the removal", again)
    return first and not again


project = find()
if project is None:
    sys.exit("The owner has not given the robot a project yet." if WHAT != "look" else 0)
address = database(project, WHAT == "set up")
if address:
    if WHAT in ("set up", "rules") and not rules(address):
        sys.exit("The rules are not there.")
    if WHAT in ("set up", "rules") and not try_a_removed_one(address):
        sys.exit("A removed group could come back.")
    if WHAT == "clean":
        clean(address)
    if WHAT == "remove":
        remove(address, os.environ.get("NUMBER", "").strip())
    count(address)
elif WHAT != "look":
    sys.exit("There is no database.")
