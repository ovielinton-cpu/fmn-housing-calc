"""Live Ajo on the screen: the card on the Ajo page, the invitation, "I have paid", and the draw that everybody watches
together. It also keeps the live groups of this phone up to date while the app is open. The rules are in live_ajo.py;
main.py hands over what is needed of the app itself (kit)."""
import asyncio
import datetime
import json
import time

import flet as ft

import finance_logic as logic
import live_ajo as rules
from brand import ONLINE

GOLD, INK, SOFT, GREEN, ORANGE, RED = "#FFD54F", "#2A0845", "#D9CFE6", "#5DE88C", "#FFB74D", "#FF5252"
PURPLE, DARK = "#4B0082", "#222222"  # on the white pop-ups; at night main.py turns them light
CENTRE = ft.CrossAxisAlignment.CENTER
HELP = "ovielinton@gmail.com"
READY = 7.0      # seconds between "Start" on the admin's phone and the beginning: until then all phones know about it


def stamp(at=None):
    return (at or datetime.datetime.now()).isoformat(timespec="minutes")


def clock_words(at):
    """'10:14 AM' today, '30 Dec, 10:14 AM' on another day. at: seconds, or '2026-12-30T10:14'."""
    try:
        t = datetime.datetime.fromtimestamp(at) if isinstance(at, (int, float)) else datetime.datetime.fromisoformat(str(at))
    except (ValueError, OSError, OverflowError):
        return ""
    hour = t.strftime("%I:%M %p").lstrip("0")
    return hour if t.date() == datetime.date.today() else f"{t.day} {t.strftime('%b')}, {hour}"


def left_words(seconds):
    """'04:32', '1:04:32' or 'in 3 days'."""
    s = max(0, int(seconds + 0.999))
    if s >= 86400:
        return f"{s // 86400} day{'s' if s >= 172800 else ''}"
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60:02d}:{s % 60:02d}"


class Live:
    def __init__(self, kit):
        self.kit, self.book, self.post, self.run, self.clockwork = kit, {}, None, None, None
        self.next, self.away, self.said, self.full = {}, {}, {}, set()   # by group: when to look again; answers that did not come; what members say; too large
        self.looked = {}                     # by group: when it was asked for the last time
        self.raw, self.push_at, self.kept = None, None, None
        self.busy = asyncio.Lock()           # one conversation with the place at a time
        self.turns = {}                      # by group: one sending after the other
        self.moved = time.monotonic()        # when something happened the last time: then it is asked more often
        self.shown = {"gid": None, "group": None, "front": None, "card": None}
        self.dot, self.tick, self.beat = None, None, 0
        self.starter = (None, None)          # the setup page of a group: how its draw begins
        self.playing = self.stage = None     # the draw on this screen, and its group (until the result is closed)
        self.told_draw = set()
        self.joining = None                  # a link that was tapped without internet
        self.notes, self.hand_at = None, 0.0  # may the phone tell you something while the app is closed ("on", "off", None: not asked yet); when to hand over the list for that

    # ==================================================================
    # WHAT THIS PHONE KNOWS
    # ==================================================================
    async def load(self):
        saved = await self.kit.prefs.get("ajo_live")
        if saved is not self.kept:
            self.kept, self.book = saved, rules.sound(saved)
        self.joining = await self.kit.prefs.get("ajo_join") or None
        self.notes = await self.kit.prefs.get("live_notes") or None

    async def keep(self):
        self.hand_at = time.monotonic() + 0.8
        self.kept = json.dumps(self.book, separators=(",", ":"), ensure_ascii=False)
        await self.kit.prefs.set("ajo_live", self.kept)

    def of(self, group):
        """What there is about this group, when it is live."""
        return self.book.get((group or {}).get("id"))

    def mine(self, group):
        """Is it live, and does this phone have the pen?"""
        entry = self.of(group)
        return bool(entry and "pen" in entry and group.get("is_admin", True))

    def key_of(self, group):
        entry = self.of(group)
        return entry["key"] if entry and not entry.get("over") else None

    async def there(self, work, *args):
        """One question to the place, beside the app."""
        if self.post is None:
            self.post = rules.Post()
        async with self.busy:
            return await asyncio.to_thread(getattr(self.post, work), *args)

    def now(self):
        return self.post.now() if self.post else int(time.time() * 1000)

    # ==================================================================
    # IN THE BACKGROUND, WHILE THE APP IS OPEN
    # ==================================================================
    def start(self):
        if self.run is None:
            self.run = asyncio.create_task(self.loop())
            self.clockwork = asyncio.create_task(self.ticking())

    def wake(self):
        """The app is back on the screen, or the Ajo page was opened: look at once."""
        self.next.clear()
        self.away.clear()
        self.moved = time.monotonic()
        if self.kit.watch is not None and self.book:
            try:
                self.kit.watch.clear([rules.place(e["key"]) for e in self.book.values()])
            except Exception as ex:
                self.kit.problem("Live group", ex)

    async def loop(self):
        while self.kit.alive():
            await asyncio.sleep(0.5)
            if not self.kit.awake():
                continue
            try:
                await self.step()
            except Exception as ex:
                self.kit.problem("Live group", ex)
                await asyncio.sleep(20)

    async def ticking(self):
        """The countdown to a draw, its beginning, and the red dot: they never wait for the internet."""
        while self.kit.alive():
            await asyncio.sleep(0.5)
            if not self.kit.awake() or not self.book:
                continue
            try:
                await self.look_at_draws()
                self.beat += 1
                if self.dot is not None and self.beat % 2 == 0 and self.kit.motion() and self.on_screen():
                    self.dot.opacity = 0.25 if self.dot.opacity == 1 else 1
                    self.kit.refresh(self.dot)
            except Exception as ex:
                self.kit.problem("Live draw", ex)
                await asyncio.sleep(5)

    async def step(self):
        now = time.monotonic()
        if self.joining and now >= self.next.get("join", 0):
            self.next["join"] = now + 15
            await self.join(self.joining, again=True)
        if self.kit.watch is not None and self.hand_at is not None and now >= self.hand_at:
            self.hand_at = None
            await self.hand_over()
        if not self.book:
            return
        raw = await self.kit.prefs.get("ajo_groups")
        if raw is not self.raw:  # something was changed, wherever in the app: it goes out when it is quiet for a moment
            self.push_at, self.raw = now if self.raw is None else now + 1.2, raw
            self.hand_at = now + 1.5
        if self.push_at is not None and now >= self.push_at:
            self.push_at = None
            await self.push_all()
        for gid in list(self.book):
            if now >= self.next.get(gid, 0) and gid in self.book:
                await self.look(gid)
                self.next[gid] = time.monotonic() + self.pause(gid)

    async def hand_over(self):
        """Tells the small part that looks while the app is closed (LiveWatch.kt) which groups there are, and what you know already."""
        out = []
        for g in await self.kit.load_groups() if self.notes == "on" else ():
            entry = self.book.get(g["id"])
            if not entry or entry.get("over") or not entry.get("v"):
                continue
            order, number = g.get("order") or [], int(g.get("current_round") or 1)
            collector = order[number - 1] if 1 <= number <= len(order) else ""
            ticks = (g.get("payments") or {}).get(str(number)) or {}
            one = {"id": g["id"], "key": entry["key"], "at": rules.place(entry["key"]), "name": g["name"], "round": number}
            if "pen" in entry:
                all_said = list((self.said.get(g["id"]) or {}).values())
                said = [s for s in all_said if s["paid"].get(str(number))]
                known = [rules.claim_name(number, s["me"], s["paid"][str(number)]) for s in said] + list(entry.get("no") or [])
                known += [f"in|{m}" for m in entry.get("joined") or {}] + [f"acct|{s['me']}|{s['acct']['at']}" for s in all_said if s.get("acct")] + [f"acct|{m}|{at}" for m, at in (entry.get("refused") or {}).items()]
                one.update(admin=True, unpaid=[m for m in order if m != collector and not ticks.get(m)], known=known, names=rules.members_of(g) if entry.get("joined") is not None else [])
            else:
                draw = entry.get("draw") or {}
                one.update(v=entry["v"], me=entry.get("me") or "", paid=bool(ticks.get(entry.get("me"))), order=len(order), account=(logic.ajo_account(g, collector) or {}).get("number", ""), draw="" if "given" in draw else draw.get("id", ""),
                           joined=list(entry.get("joined") or {}), typed=(entry.get("acct") or {}).get("number", ""), hand=rules.hand_of(g, entry.get("me") or ""))
            out.append(one)
        await asyncio.to_thread(self.kit.watch.hand_over, rules.PLACE, out)

    async def may_tell(self, yes):
        """May the phone say something while the app is closed?"""
        self.notes, self.hand_at = "on" if yes else "off", 0.0
        await self.kit.prefs.set("live_notes", self.notes)
        self.start()
        if yes:
            self.kit.ask_permission()
        self.paint()

    def on_screen(self, gid=None):
        return self.kit.on_ajo_page() and self.shown["gid"] is not None and (gid is None or self.shown["gid"] == gid)

    def pause(self, gid):
        """Seconds until the next question. The free place is for everybody: often only while somebody looks."""
        tried, entry = self.away.get(gid, 0), self.book.get(gid) or {}
        if tried:
            return min(12.0 if self.on_screen(gid) else 60.0, 4.0 * 2 ** (tried - 1))
        draw, admin = entry.get("draw"), "pen" in entry
        if draw and "given" not in draw and not admin:
            left = draw["at"] / 1000 - self.now() / 1000
            if -900 < left < 25:
                return 1.6
        if self.on_screen(gid) or self.stage == gid and self.kit.show_is_on():
            lively = time.monotonic() - self.moved < 180
            return (7.0 if lively else 20.0) if admin else (4.0 if lively else 12.0)
        return 120.0 if admin else 90.0

    async def group(self, gid):
        return next((g for g in await self.kit.load_groups() if g["id"] == gid), None)

    async def push_all(self):
        """Lays down what has changed in the groups of this phone, and clears up after the ones that were deleted."""
        groups = {g["id"]: g for g in await self.kit.load_groups()}
        for gid, entry in list(self.book.items()):
            group = groups.get(gid)
            if group is None:
                gone = entry.setdefault("gone", time.time())
                if time.time() - gone > 30:  # (until then "Undo" brings it back)
                    await self.forget(gid)
                else:
                    self.push_at = time.monotonic() + 31
                continue
            entry.pop("gone", None)
            if "pen" in entry and group.get("is_admin", True):
                async with self.turn(gid):
                    newest = await self.group(gid)  # (it can have changed while another sending was on its way)
                    if newest is not None and gid in self.book:
                        await self.push_now(gid, newest)

    def turn(self, gid):
        """One sending at a time for each group."""
        return self.turns.setdefault(gid, asyncio.Lock())

    async def push(self, gid, group):
        """The group goes to its place. One after the other: a change that began earlier must not arrive after a newer one."""
        async with self.turn(gid):
            return await self.push_now(gid, group) if gid in self.book else False

    async def push_now(self, gid, group):
        entry = self.book[gid]
        draw, now = entry.get("draw"), self.now()
        if draw and not group.get("order") and "given" in draw and now > entry.get("hold", 0) + 60_000:
            draw = None  # a new cycle: the old draw is history
            entry.pop("draw", None)
        hidden = bool(draw and "given" in draw and now < entry.get("hold", 0))
        shown = rules.before_the_draw(group) if hidden else group
        if hidden:
            self.push_at = time.monotonic() + (entry["hold"] - now) / 1000 + 0.2
            if entry.get("held") == draw["id"]:  # they have the draw; what comes after it goes out when the show is over
                return True
        more, people = (draw, entry.get("door", ""), bool(entry.get("must"))), {"joined": entry.get("joined"), "refused": entry.get("refused")}
        what = self.print_of(shown, entry, draw)
        if entry.get("sent") == what:
            return True
        number = rules.next_number(entry.get("v", 0), now)
        for again in (True, False):
            try:
                await self.there("lay_down", entry["key"], entry["pen"], number, rules.state(shown, number, self.kit.code(), *more, front=self.kit.front(group), circle=self.kit.circle(), **people))
            except rules.No as ex:
                if "too large" in str(ex):
                    self.full.add(gid)
                    break
                try:
                    last = await self.there("number", entry["key"])
                except rules.Away:
                    last = None
                if not again or last is None or last < number:
                    self.kit.problem("Live group", ex)
                    self.missed(gid)
                    return False
                number = last + 1  # this phone's clock was far off
                continue
            except rules.Away:
                self.missed(gid)
                self.push_at = time.monotonic() + self.pause(gid)
                return False
            entry.update(v=number, sent=what, at=int(time.time()), held=draw["id"] if hidden else "")
            self.full.discard(gid)
            self.answered(gid)
            self.moved = time.monotonic()
            await self.keep()
            break
        self.paint(gid)
        return True

    @staticmethod
    def print_of(group, entry, draw):
        """Tells whether the members' phones have to get something new."""
        return rules.print_of(group, draw, entry.get("door", ""), bool(entry.get("must")), rules.newcomers(entry.get("joined")), entry.get("refused") or {})

    def missed(self, gid):
        first = not self.away.get(gid)
        self.away[gid] = self.away.get(gid, 0) + 1
        if first:
            self.paint(gid)

    def answered(self, gid):
        if self.away.pop(gid, 0):
            self.paint(gid)

    async def look(self, gid):
        entry, self.looked[gid] = self.book[gid], time.monotonic()
        try:
            if "pen" in entry:
                await self.look_as_admin(gid, entry)
            else:
                await self.look_as_member(gid, entry)
        except rules.Away:
            self.missed(gid)
        except rules.No as ex:
            self.missed(gid)
            self.kit.problem("Live group", ex)
        else:
            self.answered(gid)

    async def look_as_admin(self, gid, entry):
        if gid not in self.next or not entry.get("v"):  # at the start and when the app comes back: did another phone of yours change something?
            last = await self.there("number", entry["key"]) if entry.get("v") else None
            if last is not None and last > entry["v"]:
                got = await self.there("fetch", entry["key"])
                if got:
                    await self.take(gid, got)
            elif last is None and entry.get("v"):  # the place was cleared: lay it down again
                entry["sent"] = ""
                self.push_at = time.monotonic()
        for old in list(entry.get("old") or []):  # places of earlier links
            await self.there("take_away", old["key"], old["pen"], rules.next_number(old.get("v", 0), self.now()))
            entry["old"].remove(old)
            await self.keep()
        if not entry.get("v"):
            return
        said = await self.there("listen", entry["key"])
        await self.drop_receipts(gid, entry, said)
        await self.count_who_came(gid, entry, said)
        if said != self.said.get(gid):
            before, self.said[gid] = self.said.get(gid), said
            self.hand_at = time.monotonic() + 1
            self.moved = time.monotonic()
            await self.tell_admin(gid, before, said)
            self.paint(gid)

    async def count_who_came(self, gid, entry, said):
        """Somebody new is in: the phones of all the members get to know it, and say welcome."""
        group = await self.group(gid)
        joined = rules.who_came(entry.get("joined"), group, said, datetime.datetime.now()) if group else None
        if joined is not None and joined != entry.get("joined"):
            news = rules.newcomers(joined) != rules.newcomers(entry.get("joined"))
            entry["joined"] = joined
            await self.keep()
            if news:
                self.push_at = time.monotonic() + 0.3

    async def drop_receipts(self, gid, entry, said):
        """Receipts that are not needed any more are deleted: the payment is confirmed, or its round is over."""
        group = await self.group(gid)
        if group is None:
            return
        now, done = int(group.get("current_round") or 1), entry.setdefault("dropped", [])
        ticks = (group.get("payments") or {}).get(str(now)) or {}
        for phone, s in said.items():
            if s["slip"]:
                number = max(s["slip"], key=int)
                name = f"{phone}|{number}|{s['slip'][number]}"
                if name not in done and (int(number) < now or int(number) == now and ticks.get(s["me"])):
                    await self.there("drop", entry["key"], phone)
                    entry["dropped"] = (done + [name])[-60:]
                    done = entry["dropped"]
                    await self.keep()

    async def look_as_member(self, gid, entry):
        if entry.get("over") and self.next.get(gid) and not self.on_screen(gid):
            return
        words = json.dumps(rules.says(entry, self.kit.version()), sort_keys=True)
        last = await self.there("number", entry["key"])
        if last is None:
            if not entry.get("over"):
                entry["over"] = True
                await self.keep()
                self.paint(gid)
            return
        if entry.pop("over", None):
            entry["told"] = ""
        if last != entry.get("v"):
            got = await self.there("fetch", entry["key"])
            if got:
                await self.take(gid, got)
        entry["at"] = int(time.time())
        if entry.get("told") != words and entry.get("me") is not None:
            if entry.get("send"):  # first the receipt itself, then the word that it is there
                locked = await self.kit.prefs.get("ajo_receipt_" + gid)
                if locked:
                    await self.there("give", entry["key"], entry["dev"], locked)
                    await self.kit.prefs.set("ajo_receipt_" + gid, "")
                entry["send"] = False
            await self.there("say", entry["key"], entry["dev"], json.loads(words))
            entry["told"] = words
            await self.keep()
            self.paint(gid)

    async def take(self, gid, value):
        """A newer state from the place: into the list of groups, and onto the screen."""
        entry, new = self.book[gid], logic.clean_ajo_group(value["group"])
        groups = await self.kit.load_groups()
        at = next((i for i, g in enumerate(groups) if g["id"] == gid), None)
        if at is None or new is None or new["id"] != gid:
            return
        old, draw = groups[at], rules.draw_of(value.get("draw"))
        if "pen" in entry:
            if str(old.get("updated_at") or "") > str(new.get("updated_at") or ""):  # mine is the newer one: it goes out again
                entry.update(v=value["v"], sent="")
                self.push_at = time.monotonic()
                return
            new = {**new, "is_admin": True, **{k: old[k] for k in ("by_money", "round_since", "last_shared_at", "last_sent_on") if k in old}}
        elif entry.get("me"):
            entry["me"] = rules.still_me(old, new, entry["me"])
        groups[at] = new
        before = entry.get("draw")
        door, must = str(value.get("door") or "")[:60], bool(value.get("must"))
        entry.update(v=value["v"], draw=draw, at=int(time.time()), must=must)
        joined, refused = rules.newcomers(value.get("joined")), {str(k)[:60]: str(v)[:19] for k, v in value["refused"].items()} if isinstance(value.get("refused"), dict) else {}
        if "pen" in entry:
            entry.update(joined={**(entry.get("joined") or {}), **joined}, refused=refused)
            entry["sent"] = self.print_of(new, entry, draw)
        else:
            came = [m for m in rules.to_welcome(joined, datetime.datetime.now(), entry.get("me"), entry.get("greeted")) if m not in (entry.get("joined") or {})] if "joined" in entry else []
            entry.update(door=door, joined=joined, refused=refused, own=bool(value.get("own")))
            approved = rules.same_account(logic.ajo_account(new, entry.get("me")), entry.get("acct"))
            if approved:
                entry.pop("acct")
            number = str(new["current_round"])
            if (new["payments"].get(number) or {}).get(entry.get("me")):  # confirmed: nothing more to say about it
                entry["paid"].pop(number, None)
                entry["slip"].pop(number, None)
        if not draw:
            entry.pop("draw")
        if not await self.kit.save_groups(groups):
            return
        self.raw = await self.kit.prefs.get("ajo_groups")
        await self.keep()
        self.moved = time.monotonic()
        news = rules.what_changed(old, new, entry.get("me") or "")
        if "pen" not in entry:
            news = "Your bank account is approved." if approved else news or (self.welcome_words(came) if came else "")
        if draw and "given" not in draw and (before or {}).get("id") != draw["id"]:
            news = f"The admin draws the order {self.when_words(draw)}. Everybody can watch."
        await self.kit.new_state(old, new, news)

    # ==================================================================
    # BEGINNING AND ENDING
    # ==================================================================
    async def go_live(self, gid):
        """A group of yours gets its place. True when it lies there."""
        group = await self.group(gid)
        if group is None:
            return False
        fresh, had = {**rules.new_place(), "joined": {}}, self.book.get(gid)
        if had and "pen" in had:
            fresh["old"] = (had.get("old") or []) + [{k: had[k] for k in ("key", "pen", "v")}]
            fresh.update({k: had[k] for k in ("draw", "hold", "must", "joined", "refused") if k in had})
        self.book[gid] = fresh
        self.said.pop(gid, None)
        self.away.pop(gid, None)
        ok = await self.push(gid, group) and gid not in self.full
        if not ok:
            if had:
                self.book[gid] = had
            else:
                del self.book[gid]
            return False
        await self.keep()
        self.next.pop(gid, None)
        self.start()
        return True

    async def forget(self, gid):
        """The group is not on this phone any more, or not live any more."""
        entry = self.book.get(gid)
        if entry is None:
            return
        try:
            if "pen" in entry:
                for one in [entry] + (entry.get("old") or []):
                    await self.there("take_away", one["key"], one["pen"], rules.next_number(one.get("v", 0), self.now()))
            elif entry.get("told"):
                await self.there("say_goodbye", entry["key"], entry["dev"])
        except rules.Away:
            self.push_at = time.monotonic() + 60
            return False
        except rules.No as ex:
            self.kit.problem("Live group", ex)
        self.book.pop(gid, None)
        self.said.pop(gid, None)
        await self.keep()
        return True

    async def join(self, key, again=False):
        """A link was tapped, or pasted. again: it was tapped before, without internet."""
        kit = self.kit
        known = next((gid for gid, e in self.book.items() if e["key"] == key), None)
        if known is not None and await self.group(known):
            await self.no_more_joining()
            await kit.open_group(known)
            mine = "pen" in self.book[known]
            kit.snack("This is your own group. Your members tap this link to follow it." if mine else "You follow this group already.", color="#2E8B57", seconds=5)
            self.wake()
            return True
        if not again:
            kit.snack("Opening the group...", seconds=2)
        try:
            got = await self.there("fetch", key)
        except rules.Away:
            if not again:
                self.joining = key
                await kit.prefs.set("ajo_join", key)
                self.next["join"] = time.monotonic() + 8
                self.start()
                kit.snack("No internet just now. The group opens as soon as you are online.", color="#EF6C00", seconds=6)
            return False
        except rules.No:
            got = {}
        await self.no_more_joining()
        group = logic.clean_ajo_group(got["group"]) if got else None
        if group is None:
            kit.snack("This group is not live any more. Ask your admin for a new link." if got is None else "This link is damaged. Ask your admin to send it again.", color="#C62828", seconds=7)
            return False
        return await self.follow(group, key, got["v"], rules.draw_of(got.get("draw")), {"door": str(got.get("door") or "")[:60], "must": bool(got.get("must")), "own": bool(got.get("own")), "joined": rules.newcomers(got.get("joined"))})

    async def no_more_joining(self):
        if self.joining:
            self.joining = None
            await self.kit.prefs.set("ajo_join", "")

    async def follow(self, group, key, number=0, draw=None, more=None):
        """This phone follows a group from now on: it goes into the list, and says "I am in"."""
        kit, gid = self.kit, group["id"]
        groups = await kit.load_groups()
        at = next((i for i, g in enumerate(groups) if g["id"] == gid), None)
        if at is not None and groups[at].get("is_admin", True):
            await kit.open_group(gid)
            kit.snack(f"{groups[at]['name']} is your own group, so your copy stays as it is.", color="#2E8B57", seconds=6)
            return False
        entry = rules.new_member(key)
        had = self.book.get(gid)
        if had and "dev" in had:
            entry.update({k: had[k] for k in ("me", "paid", "slip", "dev", "acct", "greeted") if k in had})
        entry.update(v=number, at=int(time.time()), **(more or {}))
        if draw:
            entry["draw"] = draw
        if number:  # (a file has the key too, but not the newest state: that comes at the next look)
            if at is None:
                groups.append(group)
            else:
                groups[at] = group
            if not await kit.save_groups(groups):
                return False
        self.book[gid] = entry
        await self.keep()
        self.wake()
        self.start()
        await kit.open_group(gid)
        if entry.get("me") is None and rules.members_of(group):
            self.ask_who(group)
        else:
            kit.snack(f"You follow {group['name']} live now.", color="#2E8B57", seconds=5)
        return True

    # ==================================================================
    # THE CARDS ON THE AJO PAGE
    # ==================================================================
    def cards(self, group):
        """(what stands at the top of the page, the card further down). Both are painted again when something happens."""
        gid = group["id"]
        if self.shown["gid"] != gid or not self.kit.on_ajo_page() or time.monotonic() - self.looked.get(gid, 0) > 30:
            self.moved = time.monotonic()    # somebody opened the page: look at once
            if gid in self.next and time.monotonic() - self.looked.get(gid, 0) > 2:
                self.next[gid] = 0
        self.shown = {"gid": gid, "group": group, "front": ft.Container(), "card": ft.Container(), "asks": self.asks_to_pay(group)}
        self.tick = self.dot = None
        self.fill()
        return self.shown["front"], self.shown["card"]

    def fill(self):
        """What stands in the two cards now. Flet ignores a new content that looks exactly like the old one: then the old one
        stays on the screen, and with it the old countdown and the old red dot."""
        group, front, card = self.shown["group"], self.shown["front"], self.shown["card"]
        tick, dot, self.tick, self.dot = self.tick, self.dot, None, None
        top = self.front_of(group)
        new = ft.Column(top, spacing=12, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH) if top else None
        front.content, front.visible = new, bool(top)
        if front.content is not new:
            self.tick = tick
        new = self.kit.panel(self.card_of(group), spacing=10)
        card.content = new
        if card.content is not new:
            self.dot = dot

    def paint(self, gid=None):
        """The two cards again, without the rest of the page: somebody may be typing there."""
        if self.on_screen(gid):
            if self.asks_to_pay(self.shown["group"]) != self.shown["asks"]:  # the bank account has another place on the page now
                self.shown["asks"] = not self.shown["asks"]
                asyncio.create_task(self.kit.refresh_ajo())
                return
            self.fill()
            self.kit.refresh(self.shown["front"], self.shown["card"])

    def live_sign(self, off=False):
        dot = ft.Container(width=9, height=9, border_radius=5, bgcolor=SOFT if off else RED, opacity=1, animate_opacity=ft.Animation(420))
        self.dot = None if off else dot
        return ft.Container(ft.Row([dot, ft.Text("OFFLINE" if off else "LIVE", color="white", size=11, weight=ft.FontWeight.W_900)], spacing=5, tight=True, vertical_alignment=CENTRE),
                            padding=ft.Padding(left=8, right=9, top=4, bottom=4), border_radius=12, bgcolor=ft.Colors.with_opacity(0.45, "#5A5A5A" if off else "#7A0B1E"))

    def small_button(self, text, icon, colour, handler):
        return ft.ElevatedButton(content=ft.Row([ft.Icon(icon, size=16, color="white"), ft.Text(text, color="white", weight=ft.FontWeight.BOLD, size=13)], spacing=6, tight=True, alignment=ft.MainAxisAlignment.CENTER),
                                 on_click=handler, style=ft.ButtonStyle(bgcolor=colour, padding=ft.Padding(left=14, right=16, top=0, bottom=0)))

    @staticmethod
    def quiet_button(text, handler, colour=GOLD):
        return ft.TextButton(content=ft.Text(text, color=colour, size=13, weight=ft.FontWeight.BOLD), on_click=handler, style=ft.ButtonStyle(padding=ft.Padding(left=6, right=6, top=0, bottom=0)))

    def faces(self, group, names, size=26, most=8):
        """The planets of these members, one behind the other."""
        step = size * 0.68
        row = [ft.Container(self.kit.planet(group, m, size), left=i * step, top=0) for i, m in enumerate(names[:most])]
        return ft.Stack(row, width=size + step * (len(row) - 1) if row else 0, height=size)

    def card_of(self, group):
        kit, entry, admin = self.kit, self.of(group), group.get("is_admin", True)
        gid = group["id"]

        async def send_file(e):
            await kit.send_file(gid)

        if admin and not self.mine(group):
            return [ft.Row([ft.Icon(ft.Icons.SENSORS_ROUNDED, color=GOLD, size=22), ft.Text("Make this group live", color="white", size=16, weight=ft.FontWeight.BOLD, expand=True)], spacing=8),
                    ft.Text("Your members see every change on their own phone within seconds: who has paid, who collects next, and the draw. No more files to send.", color=SOFT, size=13),
                    ft.Row([self.small_button("Go live", ft.Icons.SENSORS_ROUNDED, "#C62828", lambda e: self.ask_to_go_live(group)), self.quiet_button("Send a file instead", send_file)], spacing=8, wrap=True)]
        if entry is None:
            when = clock_words(group.get("updated_at"))
            return [ft.Text(f"Admin's update from {when}. Ask the admin for the live link: then you see every change by yourself." if when else "Ask the admin for the live link: then you see every change by yourself.",
                            color=SOFT, size=12, text_align=ft.TextAlign.CENTER),
                    ft.Row([self.quiet_button("I have a link", lambda e: self.ask_for_link())], alignment=ft.MainAxisAlignment.CENTER)]
        off = bool(self.away.get(gid))
        if admin:
            inside, others = rules.who_is_in(group, self.said.get(gid) or {})
            count = len(rules.members_of(group))
            if gid in self.full:
                line = "This group has become too long to be sent."
            elif off:
                line = "No internet just now. Your changes go out as soon as it is back."
            else:
                line = "Your members see every change within seconds."
            bell = self.bell_row("Tell me when a member has paid, also when the app is closed")
            who = f"{len(inside)} of {count} members are in" if inside else "Nobody has opened your link yet"
            if others:
                who += f", {others} look{'s' if others == 1 else ''} on"
            return [ft.Row([self.live_sign(off), ft.Text(line, color=ORANGE if off or gid in self.full else "white", size=13, expand=True)], spacing=10, vertical_alignment=CENTRE),
                    ft.Container(ft.Row(([self.faces(group, inside)] if inside else []) + [ft.Text(who, color=SOFT, size=13, expand=True), ft.Icon(ft.Icons.CHEVRON_RIGHT_ROUNDED, color=SOFT, size=20)], spacing=10, vertical_alignment=CENTRE),
                                 on_click=lambda e: self.who_window(group), ink=True, border_radius=10, padding=ft.Padding(left=4, right=2, top=6, bottom=6)),
                    ft.Row([self.small_button("Invite members" if not inside else "Invite more", ft.Icons.PERSON_ADD_ALT_1_ROUNDED, "#2E8B57", lambda e: self.invite_window(group)),
                            self.quiet_button("Options", lambda e: self.options_window(group))], spacing=8), *bell]
        at = clock_words(entry.get("at") or 0) if entry.get("at") else ""
        if entry.get("over"):
            line = "This link does not work any more. Ask the admin for the new one." + (f" What you see is from {clock_words(group.get('updated_at'))}." if group.get("updated_at") else "")
        elif off:
            line = "No internet just now." + (f" This is from {at}." if at else "")
        else:
            line = "Every change of the admin comes by itself." + (f" Up to date, {at}." if at else "")
        me = entry.get("me")
        rows = [ft.Row([self.live_sign(off or bool(entry.get("over"))), ft.Text(line, color=ORANGE if off else "white", size=13, expand=True)], spacing=10, vertical_alignment=CENTRE)]
        if entry.get("over"):
            rows.append(ft.Row([self.quiet_button("I have a new link", lambda e: self.ask_for_link())]))
        elif rules.members_of(group):  # (who has not chosen yet has the question at the top)
            rows.append(ft.Row(([kit.planet(group, me, 26)] if me else []) + [ft.Text(f"You are {me}" if me else "You only look on" if me == "" else "Which one are you?", color=SOFT, size=13, expand=True, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                                self.quiet_button("Change" if me is not None else "Choose", lambda e: self.ask_who(group))], spacing=8, vertical_alignment=CENTRE))
            have = logic.ajo_account(group, me) if me and entry.get("own") else None
            if have and not entry.get("acct"):
                rows.append(ft.Row([ft.Icon(ft.Icons.ACCOUNT_BALANCE_ROUNDED, color=GOLD, size=20), ft.Text(f"Your money goes to {have['number']}" + (f", {have['bank']}" if have["bank"] else ""), color=SOFT, size=13, expand=True),
                                    self.quiet_button("Change", lambda e: self.my_account_window(group))], spacing=8, vertical_alignment=CENTRE))
        draw, more = entry.get("draw"), [self.quiet_button("Options", lambda e: self.member_window(group))]
        if draw and "given" in draw and [draw["names"][k] for k in draw["given"]] == group.get("order"):
            more.insert(0, self.quiet_button("Watch the draw again", lambda e: asyncio.create_task(self.play(group["id"], draw, None))))
        rows.append(ft.Row(more, spacing=8, wrap=True))
        return rows + (self.bell_row("Tell me when it is my turn, also when the app is closed") if me and not entry.get("over") else [])

    def bell_row(self, words):
        """The question about notices, until it is answered."""
        if self.kit.watch is None or self.notes is not None:
            return []

        async def yes(e):
            await self.may_tell(True)
        return [ft.Row([ft.Icon(ft.Icons.NOTIFICATIONS_ACTIVE_ROUNDED, color=GOLD, size=18), ft.Text(words, color=SOFT, size=12, expand=True), self.quiet_button("Switch on", yes)], spacing=8, vertical_alignment=CENTRE)]

    def bell_choice(self):
        """The same as a line in the options."""
        if self.kit.watch is None:
            return []
        on = self.notes == "on"

        async def change(e):
            self.kit.page.pop_dialog()
            await self.may_tell(not on)
            self.kit.snack("The phone says nothing about your live groups any more while the app is closed." if on else "The phone looks a few times a day now, also when the app is closed.", color="#2E8B57", seconds=5)
        return [self.kit.choice_row(ft.Icons.NOTIFICATIONS_OFF_ROUNDED if on else ft.Icons.NOTIFICATIONS_ACTIVE_ROUNDED, "#EF6C00", "Switch the notices off" if on else "Notices when the app is closed",
                                    "For all your live groups" if on else "The phone looks a few times a day", change)]

    def front_of(self, group):
        """What needs somebody now: a draw that is near, members who say to have paid, or your own payment."""
        entry = self.of(group)
        if entry is None or entry.get("over"):
            return []
        out = []
        draw = entry.get("draw")
        if draw and "given" not in draw and not group.get("order"):
            out.append(self.draw_card(group, draw, "pen" in entry))
        elif draw and "given" in draw and self.draw_runs(draw) and "pen" not in entry:
            out.append(self.kit.panel([ft.Row([self.live_sign(), ft.Text("The draw is running!", color="white", size=17, weight=ft.FontWeight.BOLD, expand=True)], spacing=10),
                                       self.kit.gold_button("Watch it", ft.Icons.PLAY_ARROW_ROUNDED, lambda e: asyncio.create_task(self.play(group["id"], draw)))], spacing=12))
        elif draw and "given" in draw and not group.get("order") and "pen" not in entry:  # everybody saw it, but the admin's phone has not sent the rest yet
            order = [draw["names"][k] for k in draw["given"]]
            out.append(self.kit.panel([ft.Row([self.live_sign(), ft.Text("The order is set", color=GOLD, size=17, weight=ft.FontWeight.BOLD, expand=True)], spacing=10),
                                       *[ft.Row([ft.Text(str(i + 1), color=GOLD, size=15, weight=ft.FontWeight.BOLD, width=24), self.kit.planet(group, name, 28),
                                                 ft.Text(name, color="white", size=15, weight=ft.FontWeight.BOLD, expand=True, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS), ft.Text(draw["labels"][i], color=SOFT, size=12)], spacing=8)
                                         for i, name in enumerate(order)],
                                       ft.Text("The rest comes as soon as the admin's phone is online again.", color=SOFT, size=13)], spacing=8))
        if self.mine(group):
            out += self.claims_card(group, entry) + self.accounts_card(group, entry) + self.welcome_card(group, entry)
        elif "pen" not in entry:
            out += self.my_card(group, entry) + self.my_account_card(group, entry) + self.welcome_card(group, entry)
        return out

    # ---- somebody new
    @staticmethod
    def welcome_words(names):
        return f"Welcome, {rules.names_in_words(names)}! {'You are' if not names else names[0] + ' has' if len(names) == 1 else 'They have'} joined the group."

    def welcome_card(self, group, entry):
        """Everybody in the group says welcome to the one who has just come in."""
        kit, gid = self.kit, group["id"]
        new = [m for m in rules.to_welcome(entry.get("joined"), datetime.datetime.now(), entry.get("me"), entry.get("greeted")) if m in rules.members_of(group)]
        if not new:
            return []

        async def away(e):
            entry["greeted"] = ((entry.get("greeted") or []) + [f"{m}|{entry['joined'][m]}" for m in new if m in entry["joined"]])[-60:]
            await self.keep()
            self.paint(gid)

        async def whatsapp(e):
            await kit.send_on_whatsapp(self.welcome_text(group, new))
        return [kit.panel([ft.Row([self.faces(group, new, 46, 3),
                                   ft.Column([ft.Text(f"🎉 Welcome, {rules.names_in_words(new)}!", color=GOLD, size=17, weight=ft.FontWeight.W_800),
                                              ft.Text(f"{new[0] + ' has' if len(new) == 1 else 'They have'} joined {group['name']}. Glad that you are here!", color=SOFT, size=13)], spacing=1, tight=True, expand=True),
                                   ft.IconButton(icon=ft.Icons.CLOSE_ROUNDED, icon_color=SOFT, icon_size=20, on_click=away, tooltip="Close")], spacing=12, vertical_alignment=CENTRE),
                           *([ft.Row([self.small_button("Say it on WhatsApp too", ft.Icons.CHAT_ROUNDED, "#2E8B57", whatsapp)])] if "pen" in entry else [])], spacing=8)]

    def welcome_text(self, group, names):
        """For the group chat."""
        naira, _full = self.kit.money_of(group)
        lines, order = [f"🎉 Welcome to *{group['name']}*, {rules.names_in_words(names)}!"], group.get("order") or []
        if len(names) == 1 and names[0] in order:
            at = order.index(names[0]) + 1
            label = logic.ajo_round_label(group, at - 1)
            if at >= group.get("current_round", 1):
                lines.append(f"You collect in round {at} of {len(order)}" + (f", {label}." if label else "."))
        if logic.ajo_each(group):
            lines.append(f"Each of us pays {naira(logic.ajo_each(group))} {({'week': 'every week', '2weeks': 'every 2 weeks'}).get(group.get('every'), 'every month')}.")
        return "\n".join(lines + ["We are glad that you are here. 🤝"]).replace("\u2009", "")

    def welcome_window(self, group, name):
        """For the one who has just come in: the planet, light and confetti, and what to do first."""
        kit, entry = self.kit, self.book.get(group["id"]) or {}
        order, moves = group.get("order") or [], kit.motion()
        wide, high, go = min(300.0, (kit.page.width or 400) - 84), 168.0, lambda ms, curve=ft.AnimationCurve.LINEAR: ft.Animation(ms, curve)
        rays = ft.Container(ft.Image(src="draw_rays.webp", width=260, height=260, opacity=0.85), left=wide / 2 - 130, top=high / 2 - 130, rotate=0, animate_rotation=go(16000))
        ball = ft.Container(kit.planet(group, name, 96), left=wide / 2 - 48, top=high / 2 - 48, scale=0.15 if moves else 1, animate_scale=go(900, ft.AnimationCurve.ELASTIC_OUT))
        fall = ft.Container(ft.Image(src="draw_confetti_near.webp", width=wide, height=wide * 1.388), left=0, top=0, offset=ft.Offset(0, -1.05 if moves else -0.3), animate_offset=go(4200))
        sky = ft.Container(ft.Stack([ft.Image(src="night_sky.jpg", width=wide, height=high, fit=ft.BoxFit.COVER, opacity=0.75), rays, ball, fall], width=wide, height=high, clip_behavior=ft.ClipBehavior.HARD_EDGE), width=wide, height=high, border_radius=18, bgcolor="#0A0618", clip_behavior=ft.ClipBehavior.ANTI_ALIAS)
        naira, _full = kit.money_of(group)
        facts = []
        if name in order:
            at = order.index(name) + 1
            label = logic.ajo_round_label(group, at - 1)
            facts.append(f"You collect {naira(logic.ajo_each(group) * len(order))} in round {at} of {len(order)}" + (f", {label}." if label else "."))
        elif logic.ajo_each(group):
            facts.append(f"{len(rules.members_of(group))} members, and each pays {naira(logic.ajo_each(group))}. The admin draws who collects when.")
        facts.append("The whole group sees that you are in, and says welcome.")
        wants = bool(entry.get("own")) and logic.ajo_account(group, name) is None and not entry.get("acct")

        async def account(e):
            kit.page.pop_dialog()
            self.my_account_window(group)

        async def done(e):
            kit.page.pop_dialog()
            await self.ask_to_tell_once()
        self.window(f"Welcome, {name}!", [sky, ft.Text(f"You are in {group['name']} now.", color=PURPLE, size=16, weight=ft.FontWeight.BOLD), *[ft.Text(f, color=DARK, size=14) for f in facts],
                                          *([kit.choice_row(ft.Icons.ACCOUNT_BALANCE_ROUNDED, "#00897B", "Type your bank account", "So that your money finds you when it is your turn", account)] if wants else [])],
                    [ft.ElevatedButton("Good", on_click=done, style=ft.ButtonStyle(bgcolor="#2E8B57", color="white"))], wide)

        async def celebrate():
            await asyncio.sleep(0.25)
            for box, what, value in ((ball, "scale", 1), (rays, "rotate", 1.4), (fall, "offset", ft.Offset(0, 0.62))):
                setattr(box, what, value)
                kit.refresh(box)
        if moves:
            asyncio.create_task(celebrate())

    async def ask_to_tell_once(self):
        """After joining: may the phone say something while the app is closed? Asked once."""
        if self.notes is None and self.kit.watch is not None:
            await asyncio.sleep(0.5)
            self.ask_to_tell()

    # ---- bank accounts: each member types the own one, and the admin approves it
    def accounts_card(self, group, entry):
        """For the admin: what members typed in. Nothing of it counts before the tap."""
        kit, gid = self.kit, group["id"]
        waiting = rules.accounts_waiting(group, self.said.get(gid), entry.get("refused"))
        if not waiting:
            return []

        def approve(one):
            async def go(e):
                await kit.change_group(gid, lambda g: logic.ajo_set_account(g, one["member"], one["bank"], one["number"], one["name"]) or None, f"{one['member']}'s bank account is saved.")
            return go

        def refuse(one):
            async def go(e):
                entry["refused"] = {**{m: at for m, at in (entry.get("refused") or {}).items() if m in rules.members_of(group)}, one["member"]: one["at"]}
                await self.keep()
                self.push_at = time.monotonic()
                self.paint(gid)
                kit.snack(f"{one['member']} sees that you did not approve it, and can type it again.", color="#8E24AA", seconds=5)
            return go
        rows = []
        for one in waiting[:10]:
            had = one["before"]
            rows += [ft.Row([kit.planet(group, one["member"], 32),
                             ft.Column([ft.Text(one["member"], color="white", size=15, weight=ft.FontWeight.BOLD, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                                        ft.Text(one["number"], color="white", size=18, weight=ft.FontWeight.W_800), ft.Text(", ".join(x for x in (one["bank"], one["name"]) if x), color=SOFT, size=13),
                                        *([ft.Text(f"Until now: {logic.account_words(had)}", color=ORANGE, size=12)] if had else []),
                                        *([ft.Text(f"{one['phones']} phones say that they are {one['member']}. Ask before you approve!", color=RED, size=12, weight=ft.FontWeight.BOLD)] if one["phones"] > 1 else [])], spacing=0, tight=True, expand=True)], spacing=10, vertical_alignment=ft.CrossAxisAlignment.START),
                     ft.Row([self.small_button("Approve", ft.Icons.CHECK_ROUNDED, "#2E8B57", approve(one)), self.quiet_button("Not right", refuse(one), SOFT)], spacing=8)]
        return [kit.panel([ft.Row([ft.Icon(ft.Icons.ACCOUNT_BALANCE_ROUNDED, color=GOLD, size=20), ft.Text("A bank account waits for you" if len(waiting) == 1 else f"{len(waiting)} bank accounts wait for you", color=GOLD, size=15, weight=ft.FontWeight.BOLD, expand=True)], spacing=8),
                           *rows, ft.Text("The members pay to this account when it is that member's turn. If you are not sure who typed it, ask first.", color=SOFT, size=12)], spacing=8)]

    def my_account_window(self, group):
        """A member types where the own money should go."""
        kit, gid = self.kit, group["id"]
        entry = self.book.get(gid)
        if entry is None or not entry.get("me"):
            return
        me = rules.hand_of(group, entry["me"])

        async def save(bank, number, holder):
            entry["acct"] = {"bank": " ".join(str(bank).split())[:40], "number": str(number)[:40], "name": " ".join(str(holder).split())[:60], "at": datetime.datetime.now().isoformat(timespec="seconds")}
            if rules.same_account(logic.ajo_account(group, me), entry["acct"]) and logic.ajo_account(group, me)["name"] == entry["acct"]["name"]:
                entry.pop("acct")
                kit.snack("This account is there already.", color="#2E8B57")
                return
            await self.said_something(gid)
            kit.snack("The admin gets it now, and approves it with one tap.", color="#2E8B57", seconds=5)
            await self.ask_to_tell_once()
        kit.account_form(group, me, entry.get("acct") or logic.ajo_account(group, me) or {}, "Your money goes here when it is your turn to collect. The admin approves it, then all members see it.", save, title="Your bank account")

    def my_account_card(self, group, entry):
        """For a member, when there is something to do about the own account: it is missing, it waits, or it was not approved."""
        kit, me = self.kit, entry.get("me")
        if not me or not entry.get("own") or me not in rules.members_of(group):
            return []
        order, acct = group.get("order") or [], entry.get("acct")

        async def open_it(e):
            self.my_account_window(group)

        async def later(e):
            entry["acct_later"] = True
            await self.keep()
            self.paint(group["id"])
        if acct:
            no = (entry.get("refused") or {}).get(rules.hand_of(group, me)) == acct["at"]
            words = ", ".join(x for x in (acct["number"], acct["bank"]) if x)
            return [kit.panel([ft.Row([ft.Icon(ft.Icons.ERROR_ROUNDED if no else ft.Icons.HOURGLASS_TOP_ROUNDED, color=RED if no else ORANGE, size=22),
                                       ft.Column([ft.Text("The admin did not approve your account" if no else "Your account waits for the admin", color=RED if no else ORANGE, size=15, weight=ft.FontWeight.BOLD),
                                                  ft.Text(f"{words}. Ask the admin what is wrong, and type it again." if no else words, color=SOFT, size=13)], spacing=1, tight=True, expand=True),
                                       self.quiet_button("Change", open_it)], spacing=10, vertical_alignment=CENTRE)])]
        over = bool(order) and me in order and order.index(me) + 1 < group.get("current_round", 1)
        if logic.ajo_account(group, me) or entry.get("acct_later") or over:
            return []
        return [kit.panel([ft.Row([ft.Icon(ft.Icons.ACCOUNT_BALANCE_ROUNDED, color=GOLD, size=22),
                                   ft.Column([ft.Text("Where shall your money go?", color="white", size=15, weight=ft.FontWeight.BOLD), ft.Text("Type your bank account yourself, so that there is no mistake in it.", color=SOFT, size=13)], spacing=1, tight=True, expand=True),
                                   ft.IconButton(icon=ft.Icons.CLOSE_ROUNDED, icon_color=SOFT, icon_size=20, on_click=later, tooltip="Later")], spacing=10, vertical_alignment=CENTRE),
                           ft.Row([self.small_button("Type my account", ft.Icons.EDIT_ROUNDED, "#00897B", open_it)])], spacing=8)]

    def claims_card(self, group, entry):
        kit, gid, number = self.kit, group["id"], group.get("current_round", 1)
        waiting = rules.claims(group, self.said.get(gid), entry.get("no"))
        if not waiting:
            return []
        naira, _full = kit.money_of(group)
        each = logic.ajo_each(group)

        def confirm(names):
            async def go(e):
                def change(g):
                    if g.get("current_round", 1) != number:
                        return False
                    g.setdefault("payments", {}).setdefault(str(number), {}).update({m: True for m in names if m in (g.get("order") or [])})
                await kit.change_group(gid, change, f"{rules.names_in_words(names)} {'is' if len(names) == 1 else 'are'} marked as paid.")
            return go

        def not_yet(name, when):
            async def go(e):
                entry["no"] = ((entry.get("no") or []) + [rules.claim_name(str(number), name, when)])[-40:]
                await self.keep()
                self.paint(gid)
                kit.snack(f"{name} stays on the list of those who have not paid.", color="#8E24AA", seconds=4)
            return go

        rows = []
        for name, when in list(waiting.items())[:12]:
            phone = rules.slip_of(group, self.said.get(gid), name)
            tick = self.small_button("Confirm", ft.Icons.CHECK_ROUNDED, "#2E8B57", confirm([name]))
            rows.append(ft.Row([kit.planet(group, name, 32),
                                ft.Column([ft.Text(name, color="white", size=15, weight=ft.FontWeight.BOLD, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                                           ft.Text(f"“I have paid”, {clock_words(when)}", color=SOFT, size=12, max_lines=1)], spacing=0, tight=True, expand=True),
                                ft.IconButton(icon=ft.Icons.CLOSE_ROUNDED, icon_color=SOFT, icon_size=20, on_click=not_yet(name, when), tooltip="Not yet")]
                               + ([] if phone else [tick]), spacing=8, vertical_alignment=CENTRE))
            if phone:
                rows.append(ft.Row([self.small_button("See the receipt", ft.Icons.RECEIPT_LONG_ROUNDED, "#1E88E5", self.see_receipt(group, name, phone, confirm([name]), not_yet(name, when))), tick], spacing=8, wrap=True))
        head = ft.Row([ft.Icon(ft.Icons.NOTIFICATIONS_ACTIVE_ROUNDED, color=GOLD, size=20),
                       ft.Text(f"{len(waiting)} member{'s say they have' if len(waiting) > 1 else ' says to have'} paid {naira(each)}", color=GOLD, size=15, weight=ft.FontWeight.BOLD, expand=True)]
                      + ([self.quiet_button("Confirm all", confirm(list(waiting)), GREEN)] if len(waiting) > 1 else []), spacing=8, vertical_alignment=CENTRE)
        return [kit.panel([head, *rows, ft.Text("Confirm when you see the money in your bank. Your members see the tick at once.", color=SOFT, size=12)], spacing=8)]

    def see_receipt(self, group, name, phone, confirm, not_yet):
        """The receipt, large, with the two answers under it."""
        kit, gid = self.kit, group["id"]

        async def go(e):
            entry = self.book.get(gid)
            if entry is None:
                return
            kit.snack("Fetching the receipt...", seconds=2)
            try:
                locked = await self.there("receipt", entry["key"], phone)
            except (rules.Away, rules.No):
                kit.snack("No internet just now. Please try again.", color="#C62828", seconds=4)
                return
            picture = await asyncio.to_thread(rules.open_receipt, entry.get("secret"), locked) if locked else None
            size = await asyncio.to_thread(rules.safe_picture, picture) if picture else None
            if size is None:
                kit.snack("The receipt is not there any more." if not locked else "This receipt can't be opened. Ask for it again.", color="#C62828", seconds=5)
                return

            def answer(do):
                async def run(ev):
                    kit.page.pop_dialog()
                    await do(ev)
                return run

            async def save(ev):
                await kit.share_file(picture, f"Receipt {name}.jpg", "image/jpeg")
            wide = min(320.0, (kit.page.width or 400) - 70)
            high = min((kit.page.height or 800) * 0.56, wide * size[1] / size[0])
            view = ft.InteractiveViewer(ft.Image(src=picture, fit=ft.BoxFit.CONTAIN, width=wide, height=high, gapless_playback=True), min_scale=1, max_scale=5, width=wide, height=high)
            kit.show_dialog(ft.AlertDialog(
                modal=True, scrollable=True, bgcolor="#FFFFFF", inset_padding=ft.Padding(left=14, right=14, top=20, bottom=20), content_padding=ft.Padding(left=18, right=18, top=10, bottom=0),
                title=ft.Row([kit.planet(group, name, 34), ft.Text(f"{name}'s receipt", color=PURPLE, weight=ft.FontWeight.BOLD, size=19, expand=True, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                              ft.IconButton(icon=ft.Icons.IOS_SHARE_ROUNDED, icon_color=PURPLE, icon_size=20, on_click=save, tooltip="Save or share")], spacing=10),
                content=ft.Container(ft.Column([ft.Container(view, border_radius=10, clip_behavior=ft.ClipBehavior.ANTI_ALIAS, bgcolor="#EEEEEE", alignment=ft.Alignment(0, 0)),
                                                ft.Text("Two fingers make it larger. Look in your bank too: a picture alone is no money.", color="#666666", size=12)], tight=True, spacing=8), width=wide),
                actions=[ft.TextButton("Not yet", on_click=answer(not_yet), style=ft.ButtonStyle(color=PURPLE)),
                         ft.ElevatedButton("Confirm", on_click=answer(confirm), style=ft.ButtonStyle(bgcolor="#2E8B57", color="white"))], actions_alignment=ft.MainAxisAlignment.END))
            kit.redraw()
        return go

    def my_card(self, group, entry):
        """For a member: your own part of it."""
        kit, me, order = self.kit, entry.get("me"), group.get("order") or []
        if me is None and rules.members_of(group):
            return [kit.panel([ft.Text("Which one are you?", color="white", size=17, weight=ft.FontWeight.BOLD),
                               ft.Text("Then the app shows you your own turn and your own payments.", color=SOFT, size=13),
                               kit.gold_button("Choose my name", ft.Icons.PERSON_SEARCH_ROUNDED, lambda e: self.ask_who(group))], spacing=10)]
        number = group.get("current_round", 1)
        if not me or me not in order or number > len(order):
            return []
        naira, _full = kit.money_of(group)
        each, collector = logic.ajo_each(group), order[number - 1]
        ticks = (group.get("payments") or {}).get(str(number)) or {}
        paid = sum(1 for m in order if m != collector and ticks.get(m))
        at, claimed = order.index(me) + 1, (entry.get("paid") or {}).get(str(number))
        label = logic.ajo_round_label(group, at - 1)
        turn = f"You collect {naira(each * len(order))} in round {at}" + (f", {label}." if label else ".")
        face = kit.crowned(group, me, 52) if me == collector else kit.planet(group, me, 48)

        def row(title, sub, colour="white", more=()):
            return [kit.panel([ft.Row([face, ft.Column([ft.Text(title, color=colour, size=16, weight=ft.FontWeight.BOLD), ft.Text(sub, color=SOFT, size=13)], spacing=2, tight=True, expand=True)], spacing=12, vertical_alignment=CENTRE), *more], spacing=10)]

        async def i_have_paid(e):
            self.paid_window(group, number, naira(each))

        async def i_have_not(e):
            for what in ("paid", "slip"):
                entry.get(what, {}).pop(str(number), None)
            entry["send"] = False
            await kit.prefs.set("ajo_receipt_" + group["id"], "")
            await self.said_something(group["id"])

        if me == collector:
            return row(f"{me}, it is your turn!", f"You collect {naira(each * len(order))} now. {paid} of {len(order) - 1} have paid so far.", GOLD)
        if ticks.get(me):
            async def receipt(e):
                kit.receipt(group, me, number)
            return row("You have paid for this round", turn if at > number else "Thank you!", GREEN, [ft.Row([self.small_button("My receipt", ft.Icons.RECEIPT_LONG_ROUNDED, "#1E88E5", receipt)])])
        if claimed:
            told = entry.get("told") == json.dumps(rules.says(entry, kit.version()), sort_keys=True)
            slip = (entry.get("slip") or {}).get(str(number))
            if told:
                say = f"You told the admin, {clock_words(claimed)}{', with your receipt' if slip else ''}. The tick comes when the admin has seen the money."
            else:
                say = "The admin gets it as soon as there is internet." if self.away.get(group["id"]) else "Sending the receipt..." if slip else "Telling the admin..."
            async def add(e):
                await self.choose_receipt(group, number)
            return row("Waiting for the admin", say, ORANGE, [ft.Row(([self.small_button("Add the receipt", ft.Icons.RECEIPT_LONG_ROUNDED, "#1E88E5", add)] if entry.get("door") and not slip else [])
                                                                     + [self.quiet_button("I have not paid yet", i_have_not, SOFT)], spacing=8, wrap=True, alignment=ft.MainAxisAlignment.SPACE_BETWEEN if entry.get("door") and not slip else ft.MainAxisAlignment.END)])
        due = logic.ajo_due_date(group, number - 1)
        account = kit.pay_block(group, collector)
        return row(f"You pay {naira(each)} this round", f"{collector} collects." + (f" Due {due.strftime('%A')}, {due.day} {due.strftime('%B')}." if due else ""), "white",
                   ([account, ft.Text("Check the name in your bank app before you send.", color=SOFT, size=12)] if account else [])
                   + [kit.wide_button("I have paid", ft.Icons.CHECK_ROUNDED, "#2E8B57", i_have_paid)])

    def asks_to_pay(self, group):
        """Is there a card for a member who has to pay? Then the bank account stands there."""
        entry, order, number = self.of(group), group.get("order") or [], group.get("current_round", 1)
        if entry is None or "pen" in entry or entry.get("over") or not 1 <= number <= len(order):
            return False
        me = entry.get("me")
        return me in order and me != order[number - 1] and not ((group.get("payments") or {}).get(str(number)) or {}).get(me) and not (entry.get("paid") or {}).get(str(number))

    def paid_window(self, group, number, amount):
        """ "I have paid": with the receipt, or without one when the admin doesn't want it."""
        kit, gid = self.kit, group["id"]
        entry = self.book.get(gid)
        if entry is None:
            return

        async def without(e):
            kit.page.pop_dialog()
            entry.setdefault("slip", {}).pop(str(number), None)
            entry.setdefault("paid", {})[str(number)] = stamp()
            await self.said_something(gid)

        async def choose(e):
            kit.page.pop_dialog()
            await self.choose_receipt(group, number)

        rows = []
        if entry.get("door"):
            rows.append(kit.choice_row(ft.Icons.RECEIPT_LONG_ROUNDED, "#1E88E5", "Add the receipt", f"A screenshot{' or a photo' if ONLINE else ', a photo or a PDF'} of the transfer. Only the admin can open it.", choose))
        if not entry.get("must") or not rows:
            rows.append(kit.choice_row(ft.Icons.CHECK_ROUNDED, "#2E8B57", "Without a receipt", "For example when you paid in cash", without))
        self.window(f"You have paid {amount}", [ft.Text("Your admin wants to see a receipt." if len(rows) == 1 and entry.get("must") else "A receipt helps the admin to find your money.", color=DARK, size=14), *rows], [self.close_button("Cancel")])

    async def choose_receipt(self, group, number):
        """The bank's receipt, as a picture for the admin: together with "I have paid", or afterwards."""
        kit, gid = self.kit, group["id"]
        picture = await kit.pick_receipt()
        if picture is None:
            return
        if picture is False:
            kit.snack("This file can't be used. Take a screenshot of your receipt, and choose that.", color="#C62828", seconds=6)
            return

        async def send(e):
            kit.page.pop_dialog()
            entry = self.book.get(gid)
            if entry is None or not entry.get("door"):
                return
            await kit.prefs.set("ajo_receipt_" + gid, await asyncio.to_thread(rules.lock_receipt, entry["door"], picture))
            entry.setdefault("slip", {})[str(number)] = datetime.datetime.now().isoformat(timespec="seconds")
            entry["send"] = True
            entry.setdefault("paid", {})[str(number)] = stamp()
            await self.said_something(gid)

        async def another(e):
            kit.page.pop_dialog()
            await self.choose_receipt(group, number)
        wide = min(280.0, (kit.page.width or 400) - 110)
        self.window("Send this receipt?", [
            ft.Container(ft.Image(src=picture, fit=ft.BoxFit.CONTAIN, width=wide, height=min(380.0, (kit.page.height or 800) * 0.46), gapless_playback=True), border_radius=10, clip_behavior=ft.ClipBehavior.ANTI_ALIAS, bgcolor="#EEEEEE"),
            ft.Text("Only the admin can open it. When your payment is confirmed, it is deleted from the internet.", color="#666666", size=12)],
            [ft.TextButton("Another one", on_click=another, style=ft.ButtonStyle(color=PURPLE)), ft.ElevatedButton("Send", on_click=send, style=ft.ButtonStyle(bgcolor="#2E8B57", color="white"))], wide)

    def receipts_window(self, group):
        """All my payments of this cycle, each with its receipt."""
        kit, me = self.kit, (self.of(group) or {}).get("me")
        naira, _full = kit.money_of(group)

        def show(number):
            def go(e):
                kit.page.pop_dialog()
                kit.receipt(group, me, number)
            return go
        rows = [kit.choice_row(ft.Icons.RECEIPT_LONG_ROUNDED, "#1E88E5", f"Round {r['round']}, to {r['collector']}", ", ".join(x for x in (naira(r["amount"]), clock_words(r["on"]) if "T" in r["on"] else r["on"]) if x), show(r["round"])) for r in logic.ajo_receipts(group, me)]
        self.window("My receipts", rows, [self.close_button()])

    async def said_something(self, gid):
        """The member's phone has something new to say: at once, and again later when there is no internet."""
        await self.keep()
        self.moved = time.monotonic()
        self.paint(gid)
        self.next[gid] = 0

    async def tell_admin(self, gid, before, said):
        """Somebody came in, or says to have paid, while you are on another page."""
        if before is None:
            return
        group = await self.group(gid)
        if group is None:
            return
        old, new = rules.claims(group, before, self.book[gid].get("no")), rules.claims(group, said, self.book[gid].get("no"))
        fresh = [m for m in new if old.get(m) != new[m]]
        came = [m for m in rules.who_is_in(group, said)[0] if m not in rules.who_is_in(group, before)[0]]
        if fresh:
            self.kit.news(gid, f"{rules.names_in_words(fresh)} say{'s' if len(fresh) == 1 else ''}: “I have paid”{', with a receipt' if any(rules.slip_of(group, said, m) for m in fresh) else ''}.")
        elif [a for a in rules.accounts_waiting(group, said, self.book[gid].get("refused")) if a not in rules.accounts_waiting(group, before, self.book[gid].get("refused"))]:
            self.kit.news(gid, "A member typed in a bank account. Please look at it, and approve it.")
        elif came:
            self.kit.news(gid, self.welcome_words(came))

    # ==================================================================
    # WINDOWS
    # ==================================================================
    def window(self, title, content, actions, wide=300, **more):
        self.kit.show_dialog(ft.AlertDialog(modal=True, scrollable=True, bgcolor="#FFFFFF", title=ft.Text(title, color=PURPLE, weight=ft.FontWeight.BOLD),
                                            content=ft.Container(ft.Column(content, tight=True, spacing=10, horizontal_alignment=ft.CrossAxisAlignment.STRETCH), width=wide),
                                            actions=actions, actions_alignment=ft.MainAxisAlignment.END, **more))
        self.kit.redraw()

    def close_button(self, text="Close"):
        return ft.TextButton(text, on_click=lambda e: self.kit.page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE))

    def ask_who_watches(self, group, alone):
        """ "Draw the order live", and the group is not live yet: the members should be witnesses."""
        kit = self.kit

        async def everybody(e):
            kit.page.pop_dialog()
            self.ask_to_go_live(group, then=self.when_window)

        async def only_here(e):
            kit.page.pop_dialog()
            await alone()
        self.window("Who shall watch the draw?", [
            kit.choice_row(ft.Icons.SENSORS_ROUNDED, "#C62828", "All members, on their own phones", "You send one link to your group chat. The draw then runs on every phone at the same moment, also on an iPhone.", everybody),
            kit.choice_row(ft.Icons.SMARTPHONE_ROUNDED, "#1E88E5", "Only this phone", "For example when everybody is with you", only_here)], [self.close_button("Cancel")])

    def ask_to_go_live(self, group, then=None):
        """The one question before anything leaves the phone. then: what comes after it, instead of the invitation."""
        kit, gid = self.kit, group["id"]
        wait = ft.Row([ft.ProgressRing(width=20, height=20, stroke_width=3, color=PURPLE), ft.Text("Going live...", color=DARK, size=14)], spacing=12, visible=False)
        button = ft.ElevatedButton("Go live", style=ft.ButtonStyle(bgcolor="#C62828", color="white"))

        def fact(icon, colour, text):
            return ft.Row([ft.Icon(icon, color=colour, size=22), ft.Text(text, color=DARK, size=13, expand=True)], spacing=12, vertical_alignment=ft.CrossAxisAlignment.START)

        async def go(e):
            button.disabled, wait.visible = True, True
            kit.redraw()
            ok = await self.go_live(gid)
            kit.page.pop_dialog()
            if not ok:
                full = gid in self.full
                self.full.discard(gid)
                kit.snack("This group is too long to go live." if full else "No internet just now. Please try again when you are online.", color="#C62828", seconds=6)
                return
            await kit.refresh_ajo()
            fresh = await self.group(gid)
            if fresh and then:
                then(fresh)
            elif fresh:
                self.invite_window(fresh, first=True)

        button.on_click = go
        self.window(f"Make “{group['name']}” live?", [
            fact(ft.Icons.BOLT_ROUNDED, "#EF6C00", "Your members see every change on their own phone within seconds: the names, the order, who has paid, the bank accounts, and the rules."),
            fact(ft.Icons.LOCK_ROUNDED, "#2E8B57", "The group is kept online for this, locked. Only somebody with your link can open it: not Google, and not the makers of this app."),
            fact(ft.Icons.EDIT_OFF_ROUNDED, "#1E88E5", "Only you can change it, and you can stop at any time. It is free."),
            fact(ft.Icons.HANDSHAKE_ROUNDED, "#8E24AA", "Keep it honest and decent: a group that its members report can be taken offline."), wait],
            [self.close_button("Not now"), button])

    def invite_text(self, group):
        circle, entry = self.kit.circle(), self.book[group["id"]]
        return (f"👥 *{group['name']}* is live!\nTap the link to follow our {circle} on your own phone: who collects, who has paid, and when it is your turn. Android and iPhone.\n\n{rules.invitation(entry['key'])}")

    def invite_window(self, group, first=False):
        kit = self.kit
        if not self.mine(group):
            return

        async def whatsapp(e):
            kit.page.pop_dialog()
            await kit.send_on_whatsapp(self.invite_text(group))

        async def other(e):
            kit.page.pop_dialog()
            await kit.send_text(self.invite_text(group))

        async def copy(e):
            kit.page.pop_dialog()
            await kit.copy(rules.invitation(self.book[group["id"]]["key"]))
            kit.snack("The link is copied.", color="#2E8B57")

        self.window("Your group is live" if first else "Invite your members", [
            ft.Text("Send this link to your group chat. Who taps it follows the group in the app. Without the app, and on an iPhone, it opens in the browser.", color=DARK, size=14),
            kit.choice_row(ft.Icons.CHAT_ROUNDED, "#2E8B57", "WhatsApp", "To your group chat", whatsapp),
            kit.choice_row(ft.Icons.IOS_SHARE_ROUNDED, "#1E88E5", "Another app", "SMS, Telegram, email...", other),
            kit.choice_row(ft.Icons.LINK_ROUNDED, "#8E24AA", "Copy the link", None, copy),
            ft.Text("Send it only to members: whoever has the link can see the names, the payments and the bank accounts.", color="#666666", size=12)], [self.close_button()])

    def who_window(self, group):
        """Who follows the group on a phone, and who doesn't yet."""
        kit, said = self.kit, self.said.get(group["id"]) or {}
        inside, others = rules.who_is_in(group, said)
        last = {}
        for s in said.values():
            last[s["me"]] = max(s["at"], last.get(s["me"], 0))
        rows = [ft.Row([kit.planet(group, m, 28), ft.Text(m, color=PURPLE, size=14, weight=ft.FontWeight.BOLD, expand=True, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                        ft.Icon(ft.Icons.CHECK_CIRCLE_ROUNDED if m in inside else ft.Icons.RADIO_BUTTON_UNCHECKED, color="#2E8B57" if m in inside else "#999999", size=20)], spacing=10)
                for m in rules.members_of(group)]
        if others:
            rows.append(ft.Text(f"{others} more phone{'s' if others > 1 else ''} look{'' if others > 1 else 's'} on.", color="#666666", size=12))

        def invite(e):
            kit.page.pop_dialog()
            self.invite_window(group)

        self.window("Who is in?", rows or [ft.Text("There are no members yet.", color=DARK, size=14)],
                    [self.close_button(), ft.ElevatedButton("Send the link", on_click=invite, style=ft.ButtonStyle(bgcolor="#2E8B57", color="white"))])

    def options_window(self, group):
        kit, gid = self.kit, group["id"]

        async def send_file(e):
            kit.page.pop_dialog()
            await kit.send_file(gid)

        async def new_link(e):
            kit.page.pop_dialog()

            async def go(ev):
                kit.page.pop_dialog()
                if await self.go_live(gid):
                    await kit.refresh_ajo()
                    fresh = await self.group(gid)
                    if fresh:
                        self.invite_window(fresh)
                else:
                    kit.snack("No internet just now. The old link still works.", color="#C62828", seconds=5)
            self.window("Make a new link?", [ft.Text("The old link stops working, on all phones. Send the new one to the members who should go on following the group.", color=DARK, size=14)],
                        [self.close_button("Cancel"), ft.ElevatedButton("New link", on_click=go, style=ft.ButtonStyle(bgcolor="#8E24AA", color="white"))])

        async def stop(e):
            kit.page.pop_dialog()

            async def go(ev):
                kit.page.pop_dialog()
                if await self.forget(gid):
                    await kit.refresh_ajo()
                    kit.snack("The group is not live any more. Nothing of it is online.", color="#2E8B57", seconds=5)
                else:
                    kit.snack("No internet just now. Please try again when you are online.", color="#C62828", seconds=5)
            self.window("Stop the live group?", [ft.Text("Your members keep what they see now, but get no more changes. The group is taken off the internet. On your phone everything stays as it is.", color=DARK, size=14)],
                        [self.close_button("Cancel"), ft.ElevatedButton("Stop", on_click=go, style=ft.ButtonStyle(bgcolor="#C62828", color="white"))])

        entry = self.book[gid]

        async def must(e):
            entry["must"] = not entry.get("must")
            kit.page.pop_dialog()
            await self.keep()
            self.push_at = time.monotonic()
            kit.snack("From now on “I have paid” needs a receipt." if entry["must"] else "Members can say “I have paid” without a receipt too.", color="#2E8B57", seconds=5)

        self.window("Live group", [
            kit.choice_row(ft.Icons.RECEIPT_LONG_ROUNDED, "#2E8B57", "A receipt is a must" if not entry.get("must") else "A receipt is a choice again",
                           "Then nobody can tap “I have paid” without one" if not entry.get("must") else "Now nobody can tap “I have paid” without one", must),
            *self.bell_choice(),
            kit.choice_row(ft.Icons.AUTORENEW_ROUNDED, "#8E24AA", "Make a new link", "When somebody has the link who should not", new_link),
            kit.choice_row(ft.Icons.ATTACH_FILE_ROUNDED, "#1E88E5", "Send a file", "For a member without internet", send_file),
            kit.choice_row(ft.Icons.SENSORS_OFF_ROUNDED, "#C62828", "Stop the live group", "Nothing of it stays online", stop)], [self.close_button()])

    def member_window(self, group):
        """What a member can do with a live group, besides looking at it."""
        kit, gid = self.kit, group["id"]

        async def who(e):
            kit.page.pop_dialog()
            self.ask_who(group)

        async def leave(e):
            kit.page.pop_dialog()
            await kit.leave(gid)

        async def report(e):
            from urllib.parse import quote
            kit.page.pop_dialog()
            entry = self.book.get(gid)
            if entry:
                body = f"I want to report the live group with the number {rules.place(entry['key'])}.\n\nWhat is wrong with it:\n"
                await kit.open_link(f"mailto:{HELP}?subject={quote('Report a live group')}&body={quote(body)}")

        entry = self.of(group) or {}
        me = entry.get("me")

        async def account(e):
            kit.page.pop_dialog()
            self.my_account_window(group)

        async def receipts(e):
            kit.page.pop_dialog()
            self.receipts_window(group)
        self.window(group["name"], [
            *([kit.choice_row(ft.Icons.RECEIPT_LONG_ROUNDED, "#1E88E5", "My receipts", "The proof of every payment", receipts)] if me and logic.ajo_receipts(group, me) else []),
            *([kit.choice_row(ft.Icons.ACCOUNT_BALANCE_ROUNDED, "#00897B", "My bank account", "Where your money goes when you collect", account)] if me and entry.get("own") and me in rules.members_of(group) else []),
            *self.bell_choice(),
            kit.choice_row(ft.Icons.PERSON_SEARCH_ROUNDED, "#8E24AA", "I am somebody else", None, who),
            kit.choice_row(ft.Icons.LOGOUT_ROUNDED, "#EF6C00", "Leave this group", "It goes off this phone", leave),
            kit.choice_row(ft.Icons.FLAG_ROUNDED, "#C62828", "Report this group", "When its names or rules are offensive, or somebody is cheated with it", report)], [self.close_button()])

    def ask_who(self, group):
        """Which of the members holds this phone? Only then it can say "it is your turn"."""
        kit, gid = self.kit, group["id"]

        def pick(name):
            async def go(e):
                kit.page.pop_dialog()
                entry = self.book.get(gid)
                if entry is None:
                    return
                fresh = entry.get("me") != name
                if fresh:
                    entry["me"], entry["paid"], entry["slip"] = name, {}, {}
                    entry.pop("acct", None)
                await self.said_something(gid)
                if name and fresh:
                    self.welcome_window(await self.group(gid) or group, name)
                    return
                kit.snack(f"You are {name}." if name else "You look on. The admin sees that somebody does.", color="#2E8B57", seconds=4)
            return go

        rows = [ft.Container(ft.Row([kit.planet(group, m, 32), ft.Text(m, color=PURPLE, size=15, weight=ft.FontWeight.BOLD, expand=True, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)], spacing=12, vertical_alignment=CENTRE),
                             on_click=pick(m), ink=True, border_radius=12, bgcolor="#F3EEF8", padding=ft.Padding(left=12, right=12, top=8, bottom=8)) for m in rules.members_of(group)]
        self.window("Which one are you?", [ft.Text(f"Tap your name in {group['name']}. The group sees that you are in.", color=DARK, size=14), *rows],
                    [ft.TextButton("I only look on", on_click=pick(""), style=ft.ButtonStyle(color=PURPLE))])

    def ask_to_tell(self):
        """Right after joining: shall the phone say something while the app is closed?"""
        kit = self.kit

        def answer(yes):
            async def go(e):
                kit.page.pop_dialog()
                await self.may_tell(yes)
            return go
        self.window("Shall your phone tell you?", [ft.Text("When it is your turn to collect, when your payment is confirmed, and when a draw is planned. The phone looks a few times a day, also when the app is closed.", color=DARK, size=14)],
                    [ft.TextButton("Not now", on_click=answer(False), style=ft.ButtonStyle(color=PURPLE)), ft.ElevatedButton("Yes, tell me", on_click=answer(True), style=ft.ButtonStyle(bgcolor="#2E8B57", color="white"))])

    def ask_for_link(self):
        """For a link that was copied, not tapped."""
        kit = self.kit
        box, problem = kit.dlg_field(label="The link from your admin", autofocus=False), ft.Text("", color="red", size=12)

        async def paste(e):
            box.value = await kit.read_clipboard() or ""
            if rules.key_in(box.value):
                await go(e)
                return
            problem.value = "There is no group link in what you copied. Hold the message in WhatsApp, and tap Copy."
            kit.redraw()

        async def go(e):
            key = rules.key_in(box.value)
            if key is None:
                problem.value = "This is not a group link. It looks like this: " + rules.LINK + "..."
                kit.redraw()
                return
            kit.page.pop_dialog()
            await self.join(key)

        self.window("Join a live group", [ft.Text("Hold the message with the link in WhatsApp, and tap Copy. Then paste it here." if ONLINE else "Tap the link in WhatsApp and it opens here by itself. Or copy it, and paste it here.", color=DARK, size=14),
                                          kit.choice_row(ft.Icons.CONTENT_PASTE_ROUNDED, "#1E88E5", "Paste the link", "You copied it already", paste), box, problem],
                    [self.close_button("Cancel"), ft.ElevatedButton("Join", on_click=go, style=ft.ButtonStyle(bgcolor="#2E8B57", color="white"))])

    # ==================================================================
    # THE DRAW, FOR EVERYBODY AT THE SAME TIME
    # ==================================================================
    def seconds_to(self, draw):
        return (draw["at"] - self.now()) / 1000

    def draw_runs(self, draw):
        """Is it on, or about to begin?"""
        return -self.kit.draw_length(draw) < self.seconds_to(draw) < 60

    def when_words(self, draw):
        left = self.seconds_to(draw)
        at = datetime.datetime.now() + datetime.timedelta(seconds=left)
        hour = at.strftime("%I:%M %p").lstrip("0")
        days = (at.date() - datetime.date.today()).days
        return f"at {hour}" if days == 0 else f"tomorrow at {hour}" if days == 1 else f"on {at.day} {at.strftime('%B')} at {hour}"

    def draw_card(self, group, draw, admin):
        left = self.seconds_to(draw)
        self.tick = ft.Text(left_words(left) if left > 0 else "Now", color="white", size=34, weight=ft.FontWeight.W_900, text_align=ft.TextAlign.CENTER)
        head = ft.Row([self.live_sign(), ft.Text(f"The draw is {self.when_words(draw)}", color=GOLD, size=16, weight=ft.FontWeight.BOLD, expand=True)], spacing=10, vertical_alignment=CENTRE)
        if not admin:
            return self.kit.panel([head, self.tick, ft.Text("Stay on this page: it begins by itself, on all phones at the same moment." if left > 0 else "Waiting for the admin to begin...", color=SOFT, size=13, text_align=ft.TextAlign.CENTER)], spacing=8)

        async def now(e):
            if await self.nobody(group):
                self.nobody_window(group["id"])
            else:
                await self.begin(group["id"])

        async def off(e):
            await self.plan(group["id"], None)

        inside, others = rules.who_is_in(group, self.said.get(group["id"]) or {})
        count = len(rules.members_of(group))
        who = "Nobody has opened your link yet" if not inside and not others else f"{len(inside)} of {count} members are in" + (f", {others} look{'s' if others == 1 else ''} on" if others else "")
        return self.kit.panel([head, self.tick, ft.Text("It begins by itself, on all phones. Stay on this page until then." if left > 0 else "Everybody is waiting for you.", color=SOFT, size=13, text_align=ft.TextAlign.CENTER),
                               ft.Row(([self.faces(group, inside)] if inside else []) + [ft.Text(who, color=GOLD, size=13, weight=ft.FontWeight.BOLD)], spacing=10, alignment=ft.MainAxisAlignment.CENTER, vertical_alignment=CENTRE),
                               self.kit.wide_button("Send the link to everybody", ft.Icons.SEND_ROUNDED, "#2E8B57", lambda e: self.tell_window(group["id"])),
                               self.kit.wide_button("Start the draw now", ft.Icons.PLAY_ARROW_ROUNDED, "#CE93D8", now, outlined=True),
                               ft.Row([self.quiet_button("Call it off", off, SOFT)], alignment=ft.MainAxisAlignment.CENTER)], spacing=8)

    async def nobody(self, group):
        """Is there no witness yet?"""
        if self.said.get(group["id"]) is None:  # just went live, or the app was just opened: look first
            await self.look(group["id"])
        inside, others = rules.who_is_in(group, self.said.get(group["id"]) or {})
        return self.said.get(group["id"]) is not None and not inside and not others

    def nobody_window(self, gid):
        """The draw should begin, and no member has opened the link."""
        kit = self.kit

        async def wait(e):
            kit.page.pop_dialog()
            if await self.plan(gid, int(self.now() + 5 * 60_000)):
                self.tell_window(gid)

        async def anyway(e):
            kit.page.pop_dialog()
            await asyncio.sleep(0.3)
            await self.begin(gid)
        self.window("Nobody is in yet", [ft.Text("No member has opened your link so far. If you draw now, nobody can watch it.", color=DARK, size=14)],
                    [ft.TextButton("Draw anyway", on_click=anyway, style=ft.ButtonStyle(color=PURPLE)), ft.ElevatedButton("In 5 minutes", on_click=wait, style=ft.ButtonStyle(bgcolor="#2E8B57", color="white"))])

    def when_window(self, group):
        """The names are checked. When shall it begin?"""
        kit, gid = self.kit, group["id"]
        inside, _others = rules.who_is_in(group, self.said.get(gid) or {})

        def later(minutes):
            async def go(e):
                kit.page.pop_dialog()
                if await self.plan(gid, int(self.now() + minutes * 60_000)):
                    self.tell_window(gid)
                    await kit.to_top()
            return go

        async def at_once(e):
            kit.page.pop_dialog()
            if await self.nobody(group):
                self.nobody_window(gid)
                return
            await asyncio.sleep(0.3)
            await self.begin(gid)

        async def choose(e):
            kit.page.pop_dialog()
            picker = ft.TimePicker(value=(datetime.datetime.now() + datetime.timedelta(minutes=60)).time().replace(second=0, microsecond=0), help_text="When shall the draw begin?")

            async def picked(ev):
                t = picker.value
                if t is None:
                    return
                at = datetime.datetime.combine(datetime.date.today(), t if isinstance(t, datetime.time) else datetime.time(t.hour, t.minute))
                if at <= datetime.datetime.now():
                    at += datetime.timedelta(days=1)
                if await self.plan(gid, int(self.now() + (at - datetime.datetime.now()).total_seconds() * 1000)):
                    self.tell_window(gid)
                    await kit.to_top()
            picker.on_change = picked
            kit.show_dialog(picker)
            kit.redraw()

        rows = [kit.choice_row(ft.Icons.TIMER_ROUNDED, "#EF6C00", "In 5 minutes", "Time to call them together", later(5)),
                kit.choice_row(ft.Icons.TIMER_ROUNDED, "#EF6C00", "In 15 minutes", None, later(15)),
                kit.choice_row(ft.Icons.SCHEDULE_ROUNDED, "#1E88E5", "At a time you choose", None, choose)]
        if inside:
            rows.insert(0, kit.choice_row(ft.Icons.PLAY_ARROW_ROUNDED, "#8E24AA", "Now", "When everybody is looking already", at_once))
        self.window("When shall it begin?", [
            ft.Text(f"{rules.names_in_words(inside)} {'is' if len(inside) == 1 else 'are'} in already. The draw runs on all phones at the same moment." if inside
                    else "Choose the time first. Then you send the link to your group chat, and everybody sees the countdown.", color=DARK, size=14), *rows], [self.close_button("Cancel")])

    async def plan(self, gid, at):
        """Tells all phones when the draw begins. at None: it is called off."""
        group, entry = await self.group(gid), self.book.get(gid)
        if group is None or entry is None:
            return False
        had = entry.get("draw")
        if at is None:
            entry.pop("draw", None)
        else:
            entry["draw"] = rules.planned_draw(group.get("members") or [], at)
        entry.pop("hold", None)
        if not await self.push(gid, group):
            entry.pop("draw", None)
            if had:
                entry["draw"] = had
            self.kit.snack("No internet just now, so your members would not know. Please try again.", color="#C62828", seconds=5)
            return False
        self.paint(gid)
        return True

    def tell_window(self, gid):
        kit, draw = self.kit, (self.book.get(gid) or {}).get("draw")
        if not draw:
            return

        async def words():
            group = await self.group(gid)
            return f"🎲 *{group['name'] if group else kit.circle()}*: we draw the order live {self.when_words(draw)}.\nOpen the link and watch it on your own phone (Android or iPhone), all at the same moment:\n\n{rules.invitation(self.book[gid]['key'])}"

        async def whatsapp(e):
            kit.page.pop_dialog()
            await kit.send_on_whatsapp(await words())

        async def other(e):
            kit.page.pop_dialog()
            await kit.send_text(await words())

        async def copy(e):
            kit.page.pop_dialog()
            await kit.copy(rules.invitation(self.book[gid]["key"]))
            kit.snack("The link is copied.", color="#2E8B57")

        self.window(f"The draw is {self.when_words(draw)}", [
            ft.Text("Now send the link to your group chat. Who taps it sees the countdown and watches the draw. Without the app, and on an iPhone, it opens in the browser.", color=DARK, size=14),
            kit.choice_row(ft.Icons.CHAT_ROUNDED, "#2E8B57", "WhatsApp", "To your group chat", whatsapp),
            kit.choice_row(ft.Icons.IOS_SHARE_ROUNDED, "#1E88E5", "Another app", "SMS, Telegram, email...", other),
            kit.choice_row(ft.Icons.LINK_ROUNDED, "#8E24AA", "Copy the link", None, copy)], [self.close_button()])

    async def begin(self, gid):
        """The admin starts the draw that was planned."""
        if self.starter[0] == gid and self.starter[1] and self.kit.free():
            await self.starter[1]()

    async def look_at_draws(self):
        """A draw that is planned: the countdown moves, and it begins on all phones."""
        for gid, entry in list(self.book.items()):
            draw = entry.get("draw")
            if not draw:
                continue
            left = self.seconds_to(draw)
            if "given" not in draw:
                if self.tick is not None and self.on_screen(gid):
                    words = left_words(left) if left > 0 else "Now"
                    if words != self.tick.value:
                        self.tick.value = words
                        if left <= 0:
                            self.paint(gid)
                        else:
                            self.kit.refresh(self.tick)
                if "pen" in entry and -20 < left <= 0 and draw["id"] not in self.told_draw:
                    self.told_draw.add(draw["id"])
                    if self.on_screen(gid) and self.starter[0] == gid and self.kit.free():
                        group = await self.group(gid)
                        if group and await self.nobody(group):
                            self.nobody_window(gid)
                        else:
                            await self.begin(gid)
                    else:
                        self.kit.news(gid, "It is time for the draw. Everybody is waiting for you.")
                elif "pen" not in entry and 0 < left <= 60 and draw["id"] not in self.told_draw and not self.on_screen(gid):
                    self.told_draw.add(draw["id"])
                    self.kit.news(gid, "The draw begins in a minute!")
            elif "pen" not in entry and self.draw_runs(draw) and draw["id"] + "!" not in self.told_draw:
                self.told_draw.add(draw["id"] + "!")
                again = self.stage == gid and self.kit.show_is_on()  # the admin draws once more, and the last result is still here
                if self.on_screen(gid) and self.kit.free() or again and await self.kit.clear_result():
                    asyncio.create_task(self.play(gid, draw))
                else:
                    self.kit.news(gid, "The draw begins now!")

    async def hand_out(self, group, names, given, labels, shorts, kinds, amount, when):
        """The admin's phone has drawn: every phone gets the order and the moment when the show begins. None: there is
        no internet, so nobody would see it."""
        gid = group["id"]
        async with self.turn(gid):  # what is on its way arrives first: the show begins a few seconds from here
            pass
        entry = self.book[gid]
        had, hold = entry.get("draw"), entry.get("hold")
        entry["draw"] = rules.held_draw(had if had and "given" not in had else None, names, given, self.now() + READY * 1000, labels, shorts, kinds, amount, when, self.kit.draw_times(names, given))
        entry["hold"] = int(entry["draw"]["at"] + (self.kit.draw_length(entry["draw"]) + 2.5) * 1000)
        if await self.push(gid, group):
            return entry["draw"]
        entry.pop("draw"), entry.pop("hold")
        if had:
            entry["draw"] = had
        if hold:
            entry["hold"] = hold
        return None

    def clock_of(self, draw):
        """Seconds since the show began, the same on all phones."""
        return lambda: (self.now() - draw["at"]) / 1000

    async def play(self, gid, draw, clock=True):
        """The draw on a member's phone. clock None: again, some time later."""
        group = await self.group(gid)
        if group is None or self.playing or not self.kit.free():
            return
        self.playing, self.stage = draw["id"], gid
        try:
            await self.kit.watch_draw(group, draw, self.clock_of(draw) if clock else None)
        finally:
            self.playing = None
        self.next[gid] = 0
