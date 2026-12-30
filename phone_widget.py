"""The widget for the phone's own screen: what is safe to spend today, your streak, and a + for a new entry.

The painting is done by a small part in Android's own language, build_tools/widget/MoneyWidget.kt, also while the app
is closed. The app writes a note for it whenever something changes."""
import json

WIDGET = ".MoneyWidget"
TAPS = "nfh_reminders"  # where MainActivity.kt keeps the page that a tap asked for (phone_alarms.py reads it too)


def note(net, count, safe, streak, front, hide):
    """What the widget has to know. (It works out the amount a day itself, so that a new day has the right one.)
    net, count: this month so far. safe: see safe_to_spend(). streak: see habits.in_a_row(), "now" and the last day."""
    n, last = streak
    return {"state": "none" if not count else "over" if net < 0 else "ok", "net": round(net, 2), "free": round(safe["free"], 2), "until": safe["until"].isoformat(),
            "step": safe["step"], "front": front, "hide": bool(hide), "streak": int(n), "last": last.isoformat() if last else ""}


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
        intent.putExtra("news", autoclass("java.lang.String")(words))
        self.activity().sendBroadcast(intent)
        self.told = words

    def on_the_screen(self):
        """Has somebody put it on the phone's screen?"""
        return len(self._manager().getAppWidgetIds(self._name()) or []) > 0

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
