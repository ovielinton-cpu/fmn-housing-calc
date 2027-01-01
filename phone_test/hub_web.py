"""The app online in a browser engine, like an iPhone: python hub_web.py OUTFOLDER URL. ENGINE=webkit (Apple's) or chrome."""
import json, os, sys, time
from playwright.sync_api import sync_playwright
OUT, URL = sys.argv[1], sys.argv[2]; os.makedirs(OUT, exist_ok=True); t0 = time.time(); k = [0]
LIVE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "live"); sys.path.insert(0, LIVE)
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import live_ajo as L


def say(*a): print(f"[{time.time() - t0:5.1f}s]", *a, flush=True)


FIND = """([words, exact]) => { let best = null; for (const e of document.querySelectorAll('flt-semantics, flt-semantics input, flt-semantics textarea')) { const t = (e.innerText || e.getAttribute('aria-label') || e.placeholder || '').trim(); if (exact ? t === words : t.includes(words)) { const r = e.getBoundingClientRect(); if (!r.width) continue; if (!best || t.length <= best[2]) best = [r.x + r.width / 2, r.y + r.height / 2, t.length]; } } return best; }"""
READ = "() => { document.querySelectorAll('flt-semantics-placeholder').forEach(b => { const r = b.getBoundingClientRect(); for (const t of ['touchstart', 'pointerdown', 'click']) b.dispatchEvent(new MouseEvent(t, { bubbles: true, clientX: r.x + r.width / 2, clientY: r.y + r.height / 2 })); }); return document.querySelectorAll('flt-semantics').length; }"
with sync_playwright() as p:
    phone = dict(p.devices[os.environ.get("DEVICE") or "iPhone 14"])
    if os.environ.get("ENGINE") == "webkit":
        b = p.webkit.launch()
    else:
        b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox", "--use-gl=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
    say(b.browser_type.name, b.version); c = b.new_context(**{x: v for x, v in phone.items() if x != "default_browser_type"}, accept_downloads=True); q = c.new_page()
    q.on("console", lambda m: "GPU stall" in m.text or say("the page says:", m.type, m.text[:600])); q.on("pageerror", lambda e: say("PAGE ERROR", str(e)[:600])); q.on("download", lambda d: say("downloaded:", d.suggested_filename, d.save_as(os.path.join(OUT, d.suggested_filename))))
    c.on("page", lambda n: say("a new tab:", n.url[:300])); c.on("request", lambda r: "wa.me" in r.url and say("asked for:", r.url[:200]))

    def shot(name):
        k[0] += 1; q.screenshot(path=f"{OUT}/hub_{k[0]:02d}_{name}.jpg", type="jpeg", quality=82)

    def find(words, exact=False): return q.evaluate(FIND, [words, exact])

    def tap(words, exact=False, after=1.0, most=12, or_at=None):
        end, began, nudges = time.time() + most, time.time(), 0
        while time.time() < end:
            at = find(words, exact)
            if at and 0 < at[1] < q.viewport_size["height"]:
                q.touchscreen.tap(at[0], at[1]); time.sleep(after); return True
            if at and time.time() - began > 3 * (nudges + 1):  # the page has moved, but the list of its texts has not heard of it
                nudges += 1; say("the texts stand still, a little push:", words, at); scroll(-60 if nudges % 2 else 60)
            time.sleep(.3)
        if or_at:
            say("by the picture:", words, or_at); scroll(3000); q.touchscreen.tap(*or_at); time.sleep(after); return True
        say("NOT THERE:", words, at); return False

    def texts(label):
        got = q.evaluate("() => [...new Set([...document.querySelectorAll('flt-semantics')].map(e => (e.innerText || e.getAttribute('aria-label') || '').trim()).filter(t => t && t.length < 160))]"); say(label + ":", " | ".join(x.replace("\n", " / ") for x in got)[:1100])

    def scroll(dy, x=195, y=420):
        q.evaluate("([dy, x, y]) => { const e = document.querySelector('flutter-view') || document.body; e.dispatchEvent(new WheelEvent('wheel', { deltaY: dy, clientX: x, clientY: y, bubbles: true, cancelable: true })); }", [dy, x, y]); time.sleep(1)

    def until(label, f, most=40):
        began = time.time()
        while time.time() < began + most:
            v = f()
            if v:
                say(label + ":", f"after {time.time() - began:.1f} s"); return v
            time.sleep(.25)
        say("NEVER:", label); return None

    def opened(label):
        until(label, lambda: q.evaluate("() => !document.getElementById('door')"), 120); time.sleep(1.2); say("nodes to read:", q.evaluate(READ)); time.sleep(.8); q.evaluate(READ)

    prefs = lambda name: json.loads(q.evaluate("n => JSON.parse(localStorage.getItem('flutter.' + n) || '\"null\"')", name) or "null")
    q.goto(URL); time.sleep(1.5); shot("door"); say(q.inner_text("#door")[:700].replace("\n", " / "))
    if q.is_visible("#look"):
        q.tap("#look"); time.sleep(.6)
    shot("loading"); opened("the app is open"); shot("terms")
    tap("I agree", exact=True, after=2); texts("the country"); tap("Search a country", after=1, most=4); q.keyboard.type("Niger", delay=60); time.sleep(1.2); shot("country"); tap("Nigeria", after=1.2); tap("Continue with", after=2.5); shot("tour"); tap("Skip", exact=True, after=2.5)
    texts("the name"); q.keyboard.type("Ada", delay=80); time.sleep(.6); shot("name"); tap("Save", exact=True, after=2.5); shot("home"); texts("home")
    def cash():
        """The Petty Cash Book: the example, a line of one's own, the files for partners, and the page again after closing."""
        say("--- the petty cash book"); tap("Tools", exact=True, after=2); tap("Petty Cash Book", after=3); shot("cash_first"); texts("nothing yet"); tap("Look at an example first", after=3); shot("cash_example"); texts("the example")
        tap("Expense", exact=True, after=2); shot("cash_expense"); tap("Water", exact=True, after=1.2); q.keyboard.type("3000", delay=60); time.sleep(.6); shot("cash_typed"); tap("Save", exact=True, after=2.5); shot("cash_saved"); say("the last line:", json.loads(prefs("cash_books") and json.dumps(prefs("cash_books")))[0]["entries"][-1])
        tap("Died or sold", after=2); tap("Some were sold", after=2); shot("cash_sold"); tap("Cancel", exact=True, after=1.5)
        for how, tag in (("As a PDF", "pdf"), ("As an Excel file", "excel")):
            q.touchscreen.tap(q.viewport_size["width"] - 74, 40); time.sleep(2); tap(how, after=.5); until(f"{tag} is made", lambda: find("Your file is ready"), 60); time.sleep(.8); shot(f"cash_{tag}"); tap("Save", exact=True, after=3.5); texts(tag); tap("Close", exact=True, after=1.5)
        q.touchscreen.tap(q.viewport_size["width"] - 74, 40); time.sleep(2); tap("As a picture", after=3); shot("cash_picture"); tap("Save", exact=True, after=4); tap("Close", exact=True, after=1.5)
        scroll(600); shot("cash_table"); scroll(3000); shot("cash_low"); q.reload(); opened("open again"); tap("Tools", exact=True, after=2); tap("Petty Cash Book", after=3); shot("cash_again"); texts("again")
    def weather():
        """The town is chosen on Home, its forecast comes from the real service (FAKE=1: a made-up one), and it is there again after closing."""
        say("--- the weather"); q.on("response", lambda r: "api.met.no" in r.url and say("the weather service:", r.status, r.url, {x: v for x, v in r.headers.items() if x in ("expires", "last-modified", "access-control-allow-origin", "content-type")})); q.on("requestfailed", lambda r: "api.met.no" in r.url and say("the weather service, failed:", r.failure))
        if os.environ.get("FAKE"):
            import fake_weather
            c.route("**/api.met.no/**", lambda r: r.fulfill(status=200, body=fake_weather.made_up(time.time(), rule=lambda h: ("heavyrainshowersandthunder", 6.1) if 4 <= h - time.time() // 3600 < 7 else ("fair", 0)), headers={"access-control-allow-origin": "*", "content-type": "application/json"}))
        scroll(200); shot("weather_invitation"); tap("When will it rain?", after=1); until("the towns are there", lambda: find("Ibadan"), 90); shot("weather_towns"); texts("the towns"); tap("Type its name", after=.6, most=3); q.keyboard.type("festac", delay=90); time.sleep(1.5); shot("weather_festac"); texts("festac"); tap("near Lagos", after=2)
        until("the forecast is there", lambda: find("Hour by hour"), 40); time.sleep(2); shot("weather"); texts("the page"); say("kept:", str(prefs("weather_now"))[:300]); scroll(500); shot("weather_hours"); scroll(900); shot("weather_days"); scroll(3000); shot("weather_low"); texts("the lowest part")
        q.reload(); opened("open again"); time.sleep(2); scroll(200); shot("weather_home"); texts("home"); tap("Tools", exact=True, after=2); shot("weather_tools"); texts("tools")
    def storm():
        """The clear sky, stars that follow the finger, a world that is moved, and the game: played, put aside, ended, shared."""
        import math
        say("--- the clear sky"); W, H = q.viewport_size["width"], q.viewport_size["height"]; asked = []; q.on("request", lambda r: "/storm_" in r.url and asked.append(r.url.split("/")[-1].split("?")[0])); q.on("response", lambda r: r.status >= 400 and say("missing:", r.status, r.url[:200]))
        q.evaluate("v => { for (const k in v) localStorage.setItem('flutter.' + k, JSON.stringify(v[k])); }", {"motion_effects": "on", "worlds_found": json.dumps({w: "2026-12-01" for w in ("first", "todos", "newyear", "trust", "backup", "run7", "kept", "kept3")})})
        q.reload(); opened("open again, with 8 worlds"); time.sleep(2); shot("storm_home"); tap("Clear the screen", exact=True, after=2.6); shot("sky"); texts("in the sky"); time.sleep(5); shot("sky_only")
        q.mouse.move(60, H * .62); q.mouse.down()
        for i in range(71):
            q.mouse.move(60 + i * (W - 120) / 70, H * .62 - 140 * math.sin(i / 11)); time.sleep(.016)
            if i in (30, 60): shot(f"trail_{i}")
        q.mouse.up(); time.sleep(.3); shot("trail_after"); q.mouse.move(W * .823, H * .13); q.mouse.down(); [(q.mouse.move(W * .823 - i * 6, H * .13 + i * 12), time.sleep(.016)) for i in range(26)]; q.mouse.up(); time.sleep(1.5); shot("moved"); say("kept:", prefs("sky_places"))
        q.touchscreen.tap(W * .75, H * .5); time.sleep(2); shot("sky_back"); texts("back again")
        say("--- the game"); tap("Clear the screen", exact=True, after=2.4); tap("Play Bill Storm", after=5); shot("storm_first"); texts("before it"); tap("Play", exact=True, after=1.5)
        spots = [(203, 304), (99, 157), (234, 672), (62, 670), (53, 266), (342, 607), (109, 405), (46, 780), (117, 755), (195, 745), (273, 755), (343, 780)]; end, n, sofar = time.time() + 20, 0, time.time()
        while time.time() < end:
            x, y = spots[n % len(spots)]; q.touchscreen.tap(x * W / 390, y * H / 844); n += 1; time.sleep(.05)
            if time.time() - sofar > 5: shot("storm_game"); sofar = time.time()
        say("shots:", n, "| sounds and pictures asked for:", " ".join(sorted(set(asked)))); texts("in the game"); q.touchscreen.tap(W - 35, 34); time.sleep(1.5); shot("storm_break"); texts("a break"); tap("Go on", exact=True, after=2); shot("storm_on"); q.touchscreen.tap(W - 35, 34); time.sleep(1.5); tap("End the game", exact=True, after=2.5); shot("storm_result"); texts("the result")
        tap("Share my score", exact=True, after=4); shot("storm_share"); texts("the picture"); tap("Save", exact=True, after=3); tap("Close", exact=True, after=2); shot("storm_after"); texts("after it"); say("kept:", prefs("storm_best"))
    def year():
        """Several entries in one line, the gold line on Home, the show of the year, and its picture."""
        import datetime, random
        W, H = q.viewport_size["width"], q.viewport_size["height"]; q.on("response", lambda r: r.status >= 400 and say("missing:", r.status, r.url[:200]))
        say("--- several at once"); tap("Add income or expense", after=2); tap("What for", after=.8); q.keyboard.type("lunch 1500, bus 300, water 200", delay=45); time.sleep(.9); shot("line_typed"); texts("the + window"); tap("Save 3 entries", after=2.5); shot("line_saved"); say("kept:", [(t["note"], t["category"], t["amount"]) for t in prefs("money_transactions_1")])
        tap("Go on", exact=True, after=2, most=8)
        r, rows, last = random.Random(3), [], datetime.date.today().year - 1
        for m in range(3, 13):
            rows.append({"type": "income", "category": "Salary", "amount": 285000.0, "charge": 0.0, "note": "August salary", "date": f"{last}-{m:02d}-25", "time": "08:12"})
            for _ in range(22):
                cat, a, n = r.choice([("Food", 6500, "Market"), ("Transport", 1200, "Bus fare"), ("Utilities", 9000, "NEPA prepaid"), ("Airtime/Data", 2000, "MTN data"), ("Health", 5200, "Pharmacy")])
                rows.append({"type": "expense", "category": cat, "amount": float(round(a * r.uniform(0.5, 2)) // 100 * 100), "charge": 0.0, "note": n, "date": f"{last}-{m:02d}-{r.randint(1, 28):02d}", "time": f"{r.randint(7, 21):02d}:{r.randint(0, 59):02d}"})
        rows.append({"type": "income", "category": "Gift", "amount": 1450000.0, "charge": 0.0, "note": "From Uncle Emeka", "date": f"{last}-08-14", "time": "16:42"}); rows.sort(key=lambda t: (t["date"], t["time"]), reverse=True)
        q.evaluate("v => { for (const k in v) localStorage.setItem('flutter.' + k, JSON.stringify(v[k])); }", {"motion_effects": "on", "money_transactions_1": json.dumps(rows), "worlds_found": json.dumps({w: f"{last}-12-01" for w in ("first", "todos", "newyear", "trust", "backup", "run7", "kept", "kept3", "run30", "days", "many", "weekend", "weeks", "drops", "quiet", "budget", "goal")})})
        q.reload(); opened("open again, with a year"); time.sleep(2.5); shot("year_home"); texts("Home"); say("--- the show"); tap("Watch it", after=3) or tap("My 20", after=2)
        for n in range(1, 9):
            shot(f"year_{n}"); q.touchscreen.tap(W * .75, H * .5); time.sleep(3)
        time.sleep(3); shot("year_end"); texts("the end"); tap("Share", after=5); shot("year_picture"); texts("the picture"); tap("Save", exact=True, after=4); shot("year_after"); texts("after it")
        say("--- its page"); q.reload(); opened("open again"); tap("Tools", exact=True, after=2); tap("My 20", after=2.5); shot("year_page"); scroll(500); shot("year_page_low")
    if os.environ.get("ONLY") == "weather":
        weather(); say("the end"); b.close(); sys.exit(0)
    if os.environ.get("ONLY") == "year":
        year(); b.close(); print("done"); sys.exit()
    if os.environ.get("ONLY") == "storm":
        storm(); b.close(); print("done"); sys.exit()
    if os.environ.get("ONLY") == "cash":
        cash(); b.close(); print("done"); sys.exit()
    say("--- an expense"); tap("Add income or expense", after=2); shot("add"); texts("the sheet")
    for ch in "2500":
        tap(ch, exact=True, after=.25, most=2)
    tap("Food", after=.8, most=4); shot("add_filled"); tap("Save expense", after=2.5); shot("home_2"); say("kept:", str(prefs("money_transactions_1"))[:300])
    until("a new world", lambda: find("Go on", True), 12); shot("world"); tap("Go on", exact=True, after=2.5, most=5)
    say("--- a group"); tap("Ajo", exact=True, after=2); shot("ajo_empty"); texts("no group yet"); tap("Create a group", after=1.8); texts("new group"); tap("Group name", after=.8, most=4); q.keyboard.type("Office Ajo", delay=50); time.sleep(.5); shot("group_name"); tap("Create", exact=True, after=2.5) if find("Create", True) else tap("Save", exact=True, after=2.5); shot("group"); texts("the set-up")
    g = prefs("ajo_groups"); say("groups:", g and [x["name"] for x in g])

    def seeded(order, **more):
        """The rest of the names comes in one go: typing was tried above."""
        import datetime
        today = datetime.date.today(); names = ["Ada", "Bola", "Chidi", "Emeka", "Funmi", "Sani"]
        g = {"id": "1790000000001", "name": "Office Ajo", "members": names, "contribution_amount": 20000, "order": [], "current_round": 1, "payments": {}, "history": [], "rules": "", "is_admin": True, "pending_due_date": str(today + datetime.timedelta(days=5)), "every": "month", "currency": "NGN"}
        return names, g
    names, g = seeded(False); q.evaluate("g => { localStorage.setItem('flutter.ajo_groups', JSON.stringify(JSON.stringify([g]))); localStorage.setItem('flutter.active_ajo_group_id', JSON.stringify(g.id)); }", g)
    q.reload(); opened("open again, with the group"); tap("Ajo", exact=True, after=2.5); shot("names"); scroll(3000); shot("names_end")
    say("--- the draw, with everybody"); tap("Draw the order live", after=2); shot("review"); tap("Looks good, continue", after=1.5); shot("who"); tap("All members, on their own phones", after=1.5); tap("Go live", exact=True, after=5); shot("when"); texts("when")
    post = L.Post(os.environ.get("PLACE") or L.PLACE); book = prefs("ajo_live"); entry = next(iter(book.values()), None) if book else None; say("live:", bool(entry), post.host)
    if entry:
        key = entry["key"]; tap("In 5 minutes", after=3); shot("tell"); texts("tell them"); q.evaluate("() => { window.opened_links = []; const o = window.open; window.open = (u, ...a) => { opened_links.push(String(u).slice(0, 200)); return null; }; }"); tap("WhatsApp", after=2.5); say("WhatsApp gets:", q.evaluate("() => opened_links")); shot("countdown"); texts("countdown")
        post.say(key, L.new_key(12), {"me": "Bola", "paid": {}, "app": "2.1"}); until("the admin sees that Bola is in", lambda: find("members are in") or find("of 6"), 25) or texts("what it says"); shot("bola")
        off = q.evaluate("() => Date.now()") - post.now(); say(f"the clock here and there differ by {off} ms")
        tap("Start the draw now", after=.2); drawn = until("every phone has the draw", lambda: (lambda d: d if d and "given" in d else None)(post.fetch(key).get("draw")), 20)
        if drawn:
            for n in range(7):
                time.sleep(3.2); shot(f"draw_{n}"); say(f"picture {n}: {post.now() / 1000 - drawn['at'] / 1000:.1f} s after the beginning")
            until("the result", lambda: find("Done", True), 70); time.sleep(1); shot("result"); texts("the result"); want = [names[n] for n in drawn["given"]]; say("the order here:", prefs("ajo_groups")[0]["order"] == want, want); until("the same order for everybody", lambda: post.fetch(key)["group"]["order"] == want, 25)
            tap("Done", exact=True, after=3); shot("after"); texts("after the draw")
        post.take_away(key, entry["pen"], L.next_number(0, post.now()) + 5)
    say("--- tools"); tap("Tools", exact=True, after=2); shot("tools"); scroll(3000); shot("tools_end"); tap("Backup & restore", after=2.5, or_at=(195, 418)); shot("backup"); texts("backup"); tap("Save a backup file", after=4) or tap("Save", after=4); shot("backup_saved"); texts("after the backup"); tap("Go on", exact=True, after=2.5, most=5)
    scroll(3000); tap("How to use the app", after=2.5, most=8, or_at=(195, 534)); shot("guide"); tap("On your Home Screen", after=2, most=5); shot("guide_home"); q.keyboard.press("Escape")
    say("memory:", q.evaluate("() => performance.memory ? Math.round(performance.memory.usedJSHeapSize / 1e6) + ' MB' : 'not told'")); b.close()
print("done")
