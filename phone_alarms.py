"""Reminders that come while the app is closed.

The work is done by a small part in Android's own language, build_tools/reminders/ReminderReceiver.kt: it keeps the list, sets
the phone's alarm clock and shows the notification, also while Python is not running. What is tapped or typed there is kept
until the app looks (take_taps), and so is when each reminder came (came)."""
import asyncio
import datetime
import json

from phone_text import java_text

RECEIVER = ".ReminderReceiver"  # after the name of the app: the two apps have different ones
LIST = "nfh_reminders"


class PhoneAlarms:
    def __init__(self, activity, problem, may_ask=False):
        """activity: a function (Android can put another screen in its place). problem: is told when handing over went wrong.
        may_ask: Google Play allows alarms on the minute only for clocks and calendars, so nobody is asked for them there."""
        self.activity = activity
        self.problem = problem
        self.exact_can_be_allowed = may_ask
        self.changes = []
        self.sender = None

    def _receiver(self, action):
        from jnius import autoclass
        activity = self.activity()
        intent = autoclass("android.content.Intent")(action)
        intent.setClassName(activity.getPackageName(), activity.getPackageName() + RECEIVER)
        return activity, intent

    def is_there(self):
        """Is the small part in this app?"""
        activity, intent = self._receiver("nfh.CHANGE")
        return activity.getPackageManager().queryBroadcastReceivers(intent, 0).size() > 0

    @property
    def late(self):
        """How late a reminder can be, as words for the to-do page."""
        try:
            return "" if self._on_the_minute() else " or a few minutes later"
        except Exception:
            return ""

    # ---- what main.py asks
    async def get_pending(self):
        """The numbers of the reminders that the phone still has."""
        there = {int(n) for n in json.loads(self._kept().getString("all", "{}") or "{}")}
        for c in self.changes:  # not handed over yet
            if c.get("off"):
                there.discard(c["id"])
            elif not c.get("now"):
                there.add(c["id"])
        return there

    async def schedule(self, n, when, title, body, **more):
        self._change({"id": int(n), "when": int(when.timestamp() * 1000), "title": str(title), "body": str(body), **self._extra(**more)})

    async def show(self, n, title, body, **more):
        self._change({"id": int(n), "now": True, "title": str(title), "body": str(body), **self._extra(**more)})

    @staticmethod
    def _extra(opens="", button=None, answer=None, ring=False, until=None):
        """opens: the page that a tap leads to. button: {"text": what stands on it, "say": what take_taps() tells then}.
        answer: a field to type in, {"text", "hint", "say", "thanks": what it says afterwards, "opens"}. ring: for 20 seconds.
        until: later than this it makes no sense any more."""
        last = int(until.timestamp() * 1000) if until else 0
        return {k: v for k, v in (("opens", str(opens)), ("button", button), ("answer", answer), ("ring", bool(ring)), ("until", last)) if v}

    def take_taps(self):
        """What happened in reminders since the last time: (the page to open, or "", ["done:1790000", "quiet:2026-12-26",
        "spent:2026-12-26:1766775600000:lunch 1500"])."""
        kept = self._kept()
        opens, said = kept.getString("opens", "") or "", json.loads(kept.getString("said", "[]") or "[]")
        if opens or said:
            kept.edit().remove("opens").remove("said").apply()
        return opens, [str(x) for x in said]

    def came(self):
        """{number: (when it came, did the phone let it through)}, the last ones."""
        return {int(n): (datetime.datetime.fromtimestamp(at / 1000), bool(seen)) for n, (at, seen) in json.loads(self._kept().getString("came", "{}") or "{}").items()}

    async def cancel(self, n):
        self._change({"id": int(n), "off": True})

    async def can_schedule_exact_alarms(self):
        return self._on_the_minute()

    async def request_exact_alarm_permission(self):
        self._open("android.settings.REQUEST_SCHEDULE_EXACT_ALARM")

    async def are_notifications_enabled(self):
        from jnius import cast
        return bool(cast("android.app.NotificationManager", self.activity().getSystemService("notification")).areNotificationsEnabled())

    async def open_settings(self):
        """This app's notifications, in the phone's own settings."""
        from jnius import autoclass
        if autoclass("android.os.Build$VERSION").SDK_INT >= 26:
            self._open("android.settings.APP_NOTIFICATION_SETTINGS", named=True)
        else:
            self._open("android.settings.APPLICATION_DETAILS_SETTINGS")

    async def open_app_page(self):
        """Everything about this app, in the phone's own settings. Battery is there, too."""
        self._open("android.settings.APPLICATION_DETAILS_SETTINGS")

    def _open(self, page, named=False):
        from jnius import autoclass
        activity = self.activity()
        name, intent = activity.getPackageName(), autoclass("android.content.Intent")(page)
        if named:
            intent.putExtra("android.provider.extra.APP_PACKAGE", autoclass("java.lang.String")(name))
        else:
            intent.setData(autoclass("android.net.Uri").parse("package:" + name))
        intent.addFlags(0x10000000)  # a page of its own, so Back leads here
        activity.startActivity(intent)

    # ---- handing over
    def _kept(self):
        return self.activity().getSharedPreferences(LIST, 0)

    def _on_the_minute(self):
        from jnius import autoclass, cast
        if autoclass("android.os.Build$VERSION").SDK_INT < 31:  # Android 11 and older
            return True
        return bool(cast("android.app.AlarmManager", self.activity().getSystemService("alarm")).canScheduleExactAlarms())

    def _change(self, change):
        self.changes.append(change)
        if self.sender is None or self.sender.done():
            self.sender = asyncio.create_task(self._send_soon())

    async def _send_soon(self):
        await asyncio.sleep(0.05)  # everything of one round goes together
        try:
            while self.changes:
                mine = self.changes[:40]
                activity, intent = self._receiver("nfh.CHANGE")
                intent.putExtra("changes", java_text(json.dumps(mine)))
                activity.sendBroadcast(intent)
                del self.changes[:len(mine)]
        except Exception as ex:  # what is left goes along with the next change
            self.problem(ex)


def for_this_app(activity, problem, may_ask=False):
    """The phone's alarms, or None when this app (or this computer) has no part for them."""
    try:
        alarms = PhoneAlarms(activity, problem, may_ask)
        return alarms if alarms.is_there() else None
    except Exception:
        return None
