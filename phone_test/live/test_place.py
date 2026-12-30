"""The place of live Ajo: what it lets through and what it doesn't. python3 test_place.py URL (the real database, Firebase's own emulator, or fake_place.py)"""
import json, os, sys, time, urllib.request
sys.path.insert(0, os.environ.get("CODE", "/home/claude/work/live"))
import live_ajo as L
URL = sys.argv[1]; good = bad = 0


def check(what, ok, more=""):
    global good, bad
    good, bad = good + bool(ok), bad + (not ok)
    print("ok  " if ok else "BAD ", what, more if not ok else "")


def refused(do):
    try:
        got = do(); return f"let through: {str(got)[:80]}"
    except L.No as ex:
        return True
    except L.Away as ex:
        return f"away: {ex}"


def raw(method, path, value=None, more=""):
    return L.Post(URL).ask(method, path, value, more)


post = L.Post(URL); k, pen = L.new_key(), L.new_key(); at = L.place(k); other = L.new_key(); oat = L.place(other)
group = {"id": "1", "name": "Family Ajo", "members": ["Ada", "Bola"], "order": ["Ada", "Bola"], "current_round": 1, "payments": {"1": {"Bola": False}}, "is_admin": True}
check("an empty place has no number", post.number(k) is None and post.fetch(k) is None)
post.lay_down(k, pen, 1, L.state(group, 1, "NGN"))
check("laid down, and the number is there", post.number(k) == 1)
got = post.fetch(k); check("fetched and opened", got and got["group"]["name"] == "Family Ajo" and got["v"] == 1 and "live" not in got["group"] and "is_admin" not in got["group"], got)
post.lay_down(k, pen, 5, L.state(group, 5, "NGN")); check("a later change", post.fetch(k)["v"] == 5)
now = {".sv": "timestamp"}; words = L.lock(k, "a", {"group": {}, "v": 6})
for what, do in {
    "an older number": lambda: post.lay_down(k, pen, 5, L.state(group, 5, "NGN")),
    "another pen": lambda: post.lay_down(k, L.new_key(), 9, L.state(group, 9, "NGN")),
    "without the pen": lambda: raw("PATCH", "", {f"a/{at}": {"v": 9, "t": now, "d": words}}),
    "without the pen, same number": lambda: raw("PUT", f"a/{at}", {"v": 5, "t": now, "d": words}),
    "the pen of another number": lambda: raw("PATCH", "", {f"a/{at}": {"v": 9, "t": now, "d": words}, f"p/{at}": {"k": pen, "n": 8}}),
    "only the pen's number, by somebody else": lambda: raw("PUT", f"p/{at}", {"k": L.new_key(), "n": 99}),
    "to read the pen": lambda: raw("GET", f"p/{at}"),
    "to read all pens": lambda: raw("GET", "p"),
    "to read everything": lambda: raw("GET", ""),
    "to list the groups": lambda: raw("GET", "a", None, "shallow=true"),
    "to list all that members say": lambda: raw("GET", "m"),
    "to delete the group": lambda: raw("DELETE", f"a/{at}"),
    "to delete the pen": lambda: raw("DELETE", f"p/{at}"),
    "to write at the top": lambda: raw("PUT", "x", 1),
    "too much": lambda: raw("PATCH", "", {f"a/{at}": {"v": 9, "t": now, "d": "x" * 60001}, f"p/{at}": {"k": pen, "n": 9}}),
    "a time of one's own": lambda: raw("PATCH", "", {f"a/{at}": {"v": 9, "t": 5, "d": words}, f"p/{at}": {"k": pen, "n": 9}}),
    "something extra": lambda: raw("PATCH", "", {f"a/{at}": {"v": 9, "t": now, "d": words, "x": 1}, f"p/{at}": {"k": pen, "n": 9}}),
    "a place with a strange name": lambda: raw("PATCH", "", {"a/short": {"v": 1, "t": now, "d": words}, "p/short": {"k": pen, "n": 1}}),
}.items():
    r = refused(do); check("refused: " + what, r is True, r)
check("still the state from before", post.fetch(k)["v"] == 5)
me, you = L.new_key(12), L.new_key(12)
post.say(k, me, L.says({"me": "Bola", "paid": {"1": "2026-12-30T10:12"}}, "2.1")); post.say(k, you, L.says({"me": ""}, "2.1"))
said = post.listen(k); check("what members say arrives", len(said) == 2 and said[me]["me"] == "Bola" and said[me]["paid"] == {"1": "2026-12-30T10:12"}, said)
check("the time is the place's", abs(said[me]["at"] - post.now()) < 5000, (said[me]["at"], post.now()))
check("Bola says to have paid", L.claims(group, said) == {"Bola": "2026-12-30T10:12"}, L.claims(group, said)); check("who is in", L.who_is_in(group, said) == (["Bola"], 1), L.who_is_in(group, said))
post.say(k, me, L.says({"me": "Bola"}, "2.1")); check("said something else", post.listen(k)[me]["paid"] == {})
for what, do in {
    "a member of no group": lambda: L.Post(URL).say(other, me, L.says({"me": "Eve"})),
    "a phone with a strange name": lambda: raw("PUT", f"m/{at}/x", {"t": now, "d": "y" * 60}),
    "a long story": lambda: raw("PUT", f"m/{at}/{me}", {"t": now, "d": "y" * 1501}),
    "to delete all members": lambda: raw("DELETE", f"m/{at}"),
}.items():
    r = refused(do); check("refused: " + what, r is True, r)
secret, door = L.new_door(); slip = L.lock_receipt(door, os.urandom(105000)); post.give(k, me, slip); check("a receipt goes over", post.receipt(k, me) == slip and L.open_receipt(secret, post.receipt(k, me)))
for what, do in {
    "a receipt for no group": lambda: L.Post(URL).give(other, me, slip),
    "a receipt that is too large": lambda: raw("PUT", f"r/{at}/{me}", {"t": now, "d": "y" * 145001}),
    "to list all receipts": lambda: raw("GET", "r"),
    "to delete all receipts of the group": lambda: raw("DELETE", f"r/{at}"),
}.items():
    r = refused(do); check("refused: " + what, r is True, r)
post.drop(k, me); check("the receipt is deleted", post.receipt(k, me) is None); post.give(k, me, slip)
post.say_goodbye(k, you); check("goodbye", list(post.listen(k)) == [me])
post.take_away(k, pen, 6); check("not live any more", post.number(k) is None and post.listen(k) == {} and post.receipt(k, me) is None)
r = refused(lambda: post.lay_down(k, L.new_key(), 7, L.state(group, 7, "NGN"))); check("the empty place still belongs to the pen", r is True, r)
post.lay_down(k, pen, 8, L.state(group, 8, "NGN")); check("live again", post.number(k) == 8); post.take_away(k, pen, 9)
t = time.time(); [post.number(k) for _ in range(10)]; print(f"ten questions on one line: {time.time() - t:.2f} s; our clock is {(post.now() - time.time() * 1000) / 1000:+.2f} s behind")
print(f"{good} ok, {bad} BAD"); sys.exit(1 if bad else 0)
