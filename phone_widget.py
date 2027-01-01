"""The widget for the phone's own screen: what is safe to spend today, the weather of your town, the rates of the day, what
comes next, your streak, and a + for a new entry, in front of a galaxy that turns.

The painting is done by a small part in Android's own language, build_tools/widget/MoneyWidget.kt, also while the app
is closed. The app writes a note for it whenever something changes."""
import datetime
import json

import countries
import finance_logic as logic
import rates
from phone_text import java_text

WIDGET = ".MoneyWidget"
TAPS = "nfh_reminders"  # where MainActivity.kt keeps the page that a tap asked for (phone_alarms.py reads it too)


def note(net, count, safe, streak, front, hide, income=0.0, spent=0.0, worlds="", still=False, lines=(), worth=None, weather=None):
    """What the widget has to know. (It works out the amount a day itself, so that a new day has the right one.)
    net, count: this month so far. safe: see safe_to_spend(). streak: see habits.in_a_row(), "now" and the last day.
    lines: see what_comes(). worth: see three_rates(). weather: see for_the_widget() in weather.py. still: nothing moves."""
    n, last = streak
    return {"state": "none" if not count else "over" if net < 0 else "ok", "net": round(net, 2), "free": round(safe["free"], 2), "until": safe["until"].isoformat(),
            "step": safe["step"], "front": front, "hide": bool(hide), "streak": int(n), "last": last.isoformat() if last else "",
            "used": max(0, min(100, round(spent / income * 100))) if income > 0 else -1, "worlds": worlds, "still": bool(still), "lines": [list(x) for x in lines], "rates": worth or {}, "weather": weather or {}}


def three_rates(kept, history, mine, own):
    """The first three currencies of your list, and how much they moved since the day before: {"day", "own", "list":
    [[code, flag, worth, change], ...]}. (The widget gets the new rates itself on a day when the app stays closed.)"""
    if not kept or own not in kept["rates"]:
        return {}
    out = []
    for code in [c for c in mine if c != own]:
        worth = rates.worth(kept["rates"], code, own)
        if worth is None:
            continue
        moved = rates.change(history, kept["day"], code, own)
        before = worth - moved[1] if moved else 0
        out.append([code, countries.flag(code[:2]) if code[:2] == "EU" or countries.COUNTRIES.get(code[:2], ("", ""))[1] == code else "", float(f"{worth:.8g}"), round(moved[1] / before, 5) if before > 0 else 0.0])
        if len(out) == 3:
            break
    return {"day": kept["day"], "own": own, "list": out} if out else {}


def what_comes(todos, debts, groups, today, amounts=True, names=True, me=None, most=4):
    """What is due next: [[picture, words, day, hour, page], ...]. amounts: may they be seen? names: may the people and
    the to-dos be named? (Not on a phone whose app is locked with a PIN.) me: {group: your own name in it}."""
    def money(value, code=None):
        with countries.using(code):
            return countries.write(value, 0)

    out = []
    for t in todos or []:
        try:
            when = datetime.datetime.fromisoformat(str(t.get("due") or "")).replace(tzinfo=None)
        except ValueError:
            continue
        words = " ".join(str(t.get("text") or "").split()) or "To do"
        out.append((when.date(), when.hour * 60 + when.minute, ["⏰", words[:60] if names else "A reminder", when.date().isoformat(), when.strftime("%I:%M %p").lstrip("0"), "Home"]))
    for d in debts or []:
        due, left = logic.debt_due(d), logic.debt_left(d)
        if due is None or left <= 0:
            continue
        who, theirs = str(d.get("person") or "").strip()[:30] or "Someone", d.get("kind") == "owed_to_me"
        if not names:
            words = "Money comes back to you" if theirs else "Money to pay back"
        elif amounts:
            words = f"{who} owes you {money(left)}" if theirs else f"Pay {who} back {money(left)}"
        else:
            words = f"{who} pays you back" if theirs else f"Pay {who} back"
        out.append((due, 1441, ["🤝", words, due.isoformat(), "", "Debts"]))
    for g in groups or []:
        try:
            order, number = list(g.get("order") or []), int(g.get("current_round") or 1)
            due = logic.ajo_due_date(g, number - 1) if 1 <= number <= len(order) else None
        except (TypeError, ValueError):
            continue
        if due is None:
            continue
        name, collector, mine = str(g.get("name") or countries.circle())[:30], order[number - 1], (me or {}).get(g.get("id"))
        paid = bool(((g.get("payments") or {}).get(str(number)) or {}).get(mine))
        if not names:
            a_circle = countries.circle(True)
            words = f"{a_circle[0].upper()}{a_circle[1:]} payment"
        elif mine == collector:
            words = f"{name}: you collect!"
        elif mine and not paid:
            words = f"{name}: you pay" + (f" {money(logic.ajo_each(g), g.get('currency'))}" if amounts else "")
        else:
            words = f"{name}: {collector} collects"
        out.append((due, 1440, ["👑", words, due.isoformat(), "", "Ajo Groups"]))
    out = [x for x in out if -14 <= (x[0] - today).days <= 60]
    out.sort(key=lambda x: (x[0], x[1], x[2][1]))
    return [x[2] for x in out[:most]]


class PhoneWidget:
    def __init__(self, activity, problem):
        self.activity = activity  # a function: Android can put another screen in its place
        self.problem = problem
        self.told = ""

    def _name(self):
        from jnius import autoclass
        package = self.activity().getPackageName()
        return autoclass("android.content.ComponentName")(package, package + WIDGET)

    def _manager(self):
        from jnius import autoclass
        return autoclass("android.appwidget.AppWidgetManager").getInstance(self.activity())

    def is_there(self):
        """Is the widget in this app? (Not on a computer, and not in an older build.)"""
        self.activity().getPackageManager().getReceiverInfo(self._name(), 0)
        return True

    def tell(self, news):
        """The note for the widget, when it is another one than before."""
        words = json.dumps(news, ensure_ascii=False, sort_keys=True)
        if words == self.told:
            return
        from jnius import autoclass
        intent = autoclass("android.content.Intent")("nfh.WIDGET")
        intent.setComponent(self._name())
        intent.putExtra("news", java_text(words))
        self.activity().sendBroadcast(intent)
        self.told = words

    def on_the_screen(self):
        """Has somebody put it on the phone's screen?"""
        return len(self._manager().getAppWidgetIds(self._name()) or []) > 0

    def only_small(self):
        """Is the one on the screen of the small size? (A phone never makes a widget larger by itself.)"""
        manager = self._manager()
        high = [manager.getAppWidgetOptions(n).getInt("appWidgetMaxHeight", 0) for n in manager.getAppWidgetIds(self._name()) or []]
        return bool(high) and 0 < max(high) < 150

    def ask(self):
        """The phone asks whether the widget may go on its screen. False: this phone can't ask, it is done by hand."""
        from jnius import autoclass
        if autoclass("android.os.Build$VERSION").SDK_INT < 26 or not self._manager().isRequestPinAppWidgetSupported():
            return False
        return bool(self._manager().requestPinAppWidget(self._name(), None, None))

    def page_asked_for(self):
        """The page a tap on the widget asked for since the last time, or ""."""
        kept = self.activity().getSharedPreferences(TAPS, 0)
        opens = kept.getString("opens", "") or ""
        if opens:
            kept.edit().remove("opens").apply()
        return opens


def for_this_app(activity, problem):
    """The widget, or None when this app (or this computer) has none."""
    try:
        widget = PhoneWidget(activity, problem)
        return widget if widget.is_there() else None
    except Exception:
        return None
