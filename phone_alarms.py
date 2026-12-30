"""Reminders that ring while the app is closed, for the Google Play version. (Your personal build has an add-on of
Flet for this, flet_notifications; this one answers the same questions, so main.py treats both alike.)

The ringing is done by a small part in Android's own language, build_tools/play/ReminderReceiver.kt: it keeps the list,
sets the phone's alarm clock and shows the notification, also while Python is not running."""
import asyncio
import json
from types import SimpleNamespace

RECEIVER = "com.linton.naira_finance_hub.ReminderReceiver"
LIST = "nfh_reminders"


class PhoneAlarms:
    android_default_icon = "ic_stat_nfh"
    # Google Play allows alarms on the minute only for clocks and calendars, so nobody is asked for them.
    exact_can_be_allowed = False
    late = ""  # how late a reminder can be, as words for the to-do page

    def __init__(self, activity, problem):
        self.activity = activity  # a function: Android can put another screen in its place
        self.problem = problem  # is told when handing over went wrong
        self.changes = []
        self.sender = None

    def _receiver(self, action):
        from jnius import autoclass
        activity = self.activity()
        intent = autoclass("android.content.Intent")(action)
        intent.setClassName(activity.getPackageName(), RECEIVER)
        return activity, intent

    def is_there(self):
        """Is the small part in this app?"""
        if not self._on_the_minute():
            self.late = " or a few minutes later"
        activity, intent = self._receiver("nfh.CHANGE")
        return activity.getPackageManager().queryBroadcastReceivers(intent, 0).size() > 0

    # ---- what main.py asks
    async def get_pending(self):
        activity = self.activity()
        there = set(json.loads(activity.getSharedPreferences(LIST, 0).getString("all", "{}") or "{}"))
        for c in self.changes:  # not handed over yet
            if c.get("off"):
                there.discard(str(c["id"]))
            elif not c.get("now"):
                there.add(str(c["id"]))
        return [SimpleNamespace(id=int(n)) for n in there]

    async def schedule(self, n, when, title, body, opens="", button=None, **_more):
        self._change({"id": int(n), "when": int(when.timestamp() * 1000), "title": str(title), "body": str(body), **self._extra(opens, button)})

    async def show(self, n, title, body, opens="", button=None, **_more):
        self._change({"id": int(n), "now": True, "title": str(title), "body": str(body), **self._extra(opens, button)})

    @staticmethod
    def _extra(opens, button):
        """opens: the page that a tap leads to. button: {"text": what stands on it, "say": what take_taps() tells then}."""
        return {**({"opens": str(opens)} if opens else {}), **({"button": button} if button else {})}

    def take_taps(self):
        """What was tapped in reminders since the last time: (the page to open, or "", ["done:1790000", "quiet:2026-12-26"])."""
        kept = self.activity().getSharedPreferences(LIST, 0)
        opens, said = kept.getString("opens", "") or "", json.loads(kept.getString("said", "[]") or "[]")
        if opens or said:
            kept.edit().remove("opens").remove("said").apply()
        return opens, [str(x) for x in said]

    async def cancel(self, n):
        self._change({"id": int(n), "off": True})

    async def can_schedule_exact_alarms(self):
        return self._on_the_minute()

    async def are_notifications_enabled(self):
        return bool(self._shade().areNotificationsEnabled())

    async def open_settings(self):
        from jnius import autoclass
        activity = self.activity()
        String, name = autoclass("java.lang.String"), activity.getPackageName()
        if autoclass("android.os.Build$VERSION").SDK_INT >= 26:
            intent = autoclass("android.content.Intent")("android.settings.APP_NOTIFICATION_SETTINGS")
            intent.putExtra("android.provider.extra.APP_PACKAGE", String(name))
        else:
            intent = autoclass("android.content.Intent")("android.settings.APPLICATION_DETAILS_SETTINGS")
            intent.setData(autoclass("android.net.Uri").parse("package:" + name))
        intent.addFlags(0x10000000)  # a page of its own, so Back leads here
        activity.startActivity(intent)

    # ---- handing over
    def _on_the_minute(self):
        from jnius import autoclass
        return autoclass("android.os.Build$VERSION").SDK_INT < 31  # Android 11 and older

    def _shade(self):
        from jnius import cast
        return cast("android.app.NotificationManager", self.activity().getSystemService("notification"))

    def _change(self, change):
        self.changes.append(change)
        if self.sender is None or self.sender.done():
            self.sender = asyncio.create_task(self._send_soon())

    async def _send_soon(self):
        await asyncio.sleep(0.05)  # everything of one round goes together
        try:
            while self.changes:
                from jnius import autoclass
                mine = self.changes[:40]
                activity, intent = self._receiver("nfh.CHANGE")
                intent.putExtra("changes", autoclass("java.lang.String")(json.dumps(mine)))
                activity.sendBroadcast(intent)
                del self.changes[:len(mine)]
        except Exception as ex:  # what is left goes along with the next change
            self.problem(ex)


def for_this_app(activity, problem):
    """The phone's alarms, or None when this app (or this computer) has no part that can ring."""
    try:
        alarms = PhoneAlarms(activity, problem)
        return alarms if alarms.is_there() else None
    except Exception:
        return None
