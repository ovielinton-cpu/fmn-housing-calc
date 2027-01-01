import flet as ft
import flet.canvas as cv

# One program for two versions of Flet: the Google Play build (0.83) and the personal build (1.1).
# Newer Flet calls this button simply "Button".
if not hasattr(ft, "ElevatedButton"):
    ft.ElevatedButton = ft.Button

import asyncio
import math
import sys
from brand import APP_NAME, FILE_NAME, HUB, OLD_NAME, ONLINE
if ONLINE:
    import in_browser
import flet_ads as fta
import flet_audio as fta_audio
import json
import datetime
import random
import calendar
import os
import re
import shutil
import hashlib
import time
import traceback
import weakref
from types import SimpleNamespace
import zlib
import finance_logic as logic
from finance_logic import split_transfer_fee
import countries
import guide
import habit_pages
import bill_storm
import habits
import moving_amount
import one_line
import phone_alarms
import phone_copy
import phone_live
import phone_widget
from phone_text import java_text
import rates_page
import star_trail
import weather_page
import year_page
# An add-on that only the newer builds carry: unlocking with a fingerprint.
try:
    import flet_local_auth as fla
except Exception:
    fla = None
try:
    from bank_notification_parser import parse as parse_bank_notification
    PARSER_LOAD_ERROR = None
except Exception as _parser_ex:  # missing file, or an error inside it
    parse_bank_notification = None
    PARSER_LOAD_ERROR = f"{type(_parser_ex).__name__}: {_parser_ex}"

NOTIF_PACKAGE_NAME = "com.linton.naira_finance_hub"
PLAY_PAGE = "https://play.google.com/store/apps/details?id=" + NOTIF_PACKAGE_NAME
PERSONAL_BUILDS = "https://github.com/ovielinton-cpu/fmn-housing-calc/actions/workflows/personal-build.yml"

# ---------------------------------------------------------------------------
# Local time on Android: embedded Python often can't see the phone's time zone and
# silently runs on UTC (1 hour behind Lagos, so times were wrong and "today" changed at
# 1 AM instead of midnight). Read the phone's zone and apply it.
# ---------------------------------------------------------------------------
_POSIX_TZ = {
    "Africa/Lagos": "WAT-1", "Africa/Douala": "WAT-1", "Africa/Kinshasa": "WAT-1", "Africa/Luanda": "WAT-1",
    "Africa/Porto-Novo": "WAT-1", "Africa/Niamey": "WAT-1", "Africa/Ndjamena": "WAT-1", "Africa/Algiers": "CET-1",
    "Africa/Tunis": "CET-1", "Africa/Accra": "GMT0", "Africa/Abidjan": "GMT0", "Africa/Dakar": "GMT0",
    "Africa/Monrovia": "GMT0", "Africa/Freetown": "GMT0", "Africa/Banjul": "GMT0", "Africa/Lome": "GMT0",
    "Africa/Casablanca": "<+01>-1", "Africa/Cairo": "EET-2EEST,M4.5.5/0,M10.5.4/24",
    "Africa/Johannesburg": "SAST-2", "Africa/Harare": "CAT-2", "Africa/Lusaka": "CAT-2", "Africa/Kigali": "CAT-2",
    "Africa/Nairobi": "EAT-3", "Africa/Addis_Ababa": "EAT-3", "Africa/Kampala": "EAT-3", "Africa/Dar_es_Salaam": "EAT-3",
    "Europe/London": "GMT0BST,M3.5.0/1,M10.5.0", "Europe/Dublin": "IST-1GMT0,M10.5.0,M3.5.0/1",
    "Europe/Paris": "CET-1CEST,M3.5.0,M10.5.0/3", "Europe/Berlin": "CET-1CEST,M3.5.0,M10.5.0/3",
    "Europe/Amsterdam": "CET-1CEST,M3.5.0,M10.5.0/3", "Europe/Madrid": "CET-1CEST,M3.5.0,M10.5.0/3",
    "Europe/Rome": "CET-1CEST,M3.5.0,M10.5.0/3", "Asia/Dubai": "<+04>-4",
    "America/New_York": "EST5EDT,M3.2.0,M11.1.0", "America/Chicago": "CST6CDT,M3.2.0,M11.1.0",
    "America/Denver": "MST7MDT,M3.2.0,M11.1.0", "America/Los_Angeles": "PST8PDT,M3.2.0,M11.1.0",
    "America/Toronto": "EST5EDT,M3.2.0,M11.1.0", "UTC": "UTC0", "Etc/UTC": "UTC0",
    "Africa/Khartoum": "CAT-2", "Africa/Juba": "CAT-2", "Africa/Maputo": "CAT-2", "Africa/Blantyre": "CAT-2",
    "Africa/Gaborone": "CAT-2", "Africa/Windhoek": "CAT-2", "Africa/Lubumbashi": "CAT-2", "Africa/Bujumbura": "CAT-2",
    "Africa/Libreville": "WAT-1", "Africa/Brazzaville": "WAT-1", "Africa/Malabo": "WAT-1", "Africa/Bangui": "WAT-1",
    "Africa/Bamako": "GMT0", "Africa/Ouagadougou": "GMT0", "Africa/Conakry": "GMT0", "Africa/Bissau": "GMT0",
    "Africa/Nouakchott": "GMT0", "Africa/Tripoli": "EET-2", "Africa/Mogadishu": "EAT-3", "Africa/Djibouti": "EAT-3",
}


def _zone_from_phone():
    """The phone's present offset from UTC, for a zone that isn't in the list above."""
    from jnius import autoclass
    minutes = autoclass("java.util.TimeZone").getDefault().getOffset(int(time.time() * 1000)) // 60000
    if not minutes:
        return None
    sign, m = ("+", minutes) if minutes > 0 else ("-", -minutes)
    hhmm = f"{m // 60:02d}" + (f":{m % 60:02d}" if m % 60 else "")
    # In TZ rules the sign is the other way round: <+02>-2 means two hours ahead of UTC.
    return f"<{sign}{hhmm.replace(':', '')}>{'-' if minutes > 0 else ''}{hhmm}"


def _fix_local_timezone():
    try:
        if os.getenv("FLET_PLATFORM", "").lower() != "android" or os.getenv("TZ") or time.timezone != 0:
            return
        import subprocess
        zone = subprocess.run(["getprop", "persist.sys.timezone"], capture_output=True,
                              text=True, timeout=2).stdout.strip()
        posix = _POSIX_TZ.get(zone) or _zone_from_phone()
        if posix is None:
            return
        os.environ["TZ"] = posix
        time.tzset()
    except Exception:
        pass


_fix_local_timezone()


def fmt_txn_when(t):
    """'30 Oct, 2:15 PM' for entries with a time, '30 Oct' otherwise (year shown if not this year)."""
    try:
        d = datetime.date.fromisoformat(t.get("date", ""))
    except Exception:
        return t.get("date", "")
    label = d.strftime("%d %b").lstrip("0") + ("" if d.year == datetime.date.today().year else d.strftime(" %Y"))
    hm = t.get("time")
    if hm:
        try:
            hh, mm = (int(x) for x in hm.split(":")[:2])
            label += f", {hh % 12 or 12}:{mm:02d} {'AM' if hh < 12 else 'PM'}"
        except Exception:
            pass
    return label


# ---------------------------------------------------------------------------
# Speed fix for Flet 0.83: when a screen is redrawn, Flet compares every removed control
# with every added one (n x n). With a few hundred rows that took seconds on a phone and
# made the app look frozen. Same logic, using fast set lookups instead.
# ---------------------------------------------------------------------------
def _install_fast_patch():
    try:
        from flet.messaging.session import Session
        from flet.messaging.protocol import ClientAction, ClientMessage, PatchControlBody
    except Exception:
        return
    if getattr(Session, "_nfh_fast_patch", False) or not hasattr(Session, "_Session__get_update_control_patch"):
        return
    try:
        from flet.version import flet_version
        if not str(flet_version).startswith("0."):
            return  # Flet 1.0 and later compare screens fast by themselves
    except Exception:
        pass

    def patch_control(self, control, prev_control=None, parent=None, path=None, frozen=False):
        patch, added_controls, removed_controls = self._Session__get_update_control_patch(
            control=control, prev_control=prev_control or control,
            parent=parent, path=path, frozen=frozen)
        index = self._Session__index
        added_ids = {c._i for c in added_controls}
        removed_ids = {c._i for c in removed_controls}
        for removed_control in removed_controls:
            if removed_control._i not in added_ids:
                removed_control.will_unmount()
            index.pop(removed_control._i, None)
        if len(patch) > 1:
            self._Session__send_message(
                ClientMessage(ClientAction.PATCH_CONTROL,
                              PatchControlBody(parent._i if parent else control._i, patch)))
        for added_control in added_controls:
            index[added_control._i] = added_control
            if added_control._i not in removed_ids:
                added_control.did_mount()

    Session.patch_control = patch_control
    Session._nfh_fast_patch = True


_install_fast_patch()


# ---------------------------------------------------------------------------
# Vibrate on tap: every button/card tap the phone sends to Python passes through
# Session.dispatch_event. We wrap it once so the app can give a short buzz on each
# tap (when "Vibrate on tap" is switched on in the Menu) without touching every button.
# ---------------------------------------------------------------------------
_TAP_HOOK = {"fn": None}
_TAP_EVENTS = {"click", "tap", "long_press"}


def _install_tap_hook():
    try:
        from flet.messaging.session import Session
    except Exception:
        return
    if getattr(Session, "_nfh_tap_hook", False) or not hasattr(Session, "dispatch_event"):
        return
    original_dispatch = Session.dispatch_event

    async def dispatch_event(self, control_id, event_name, event_data, *args, **kwargs):
        if event_name in _TAP_EVENTS:
            fn = _TAP_HOOK["fn"]
            if fn is not None:
                try:
                    fn()
                except Exception:
                    pass
        return await original_dispatch(self, control_id, event_name, event_data, *args, **kwargs)

    Session.dispatch_event = dispatch_event
    Session._nfh_tap_hook = True


_install_tap_hook()


# ---------------------------------------------------------------------------
# Real phone vibration. Flutter's "haptic feedback" is silent on many low-end phones
# (and whenever the phone's own "Touch vibration" setting is off), so on Android we call
# the phone's vibrator directly. Needs pyjnius + the VIBRATE permission (pyproject.toml).
# Returns False when that isn't possible, and the app then falls back to haptic feedback.
# ---------------------------------------------------------------------------
_NATIVE_VIBE = {"tried": False, "vibrator": None, "effect": None}


def native_vibrate(ms=35):
    """(Finding the vibrator takes a phone half a second the first time: the app does that in the
    background, with ms=0, soon after it has opened.)"""
    st = _NATIVE_VIBE
    if not st["tried"]:
        st["tried"] = True
        try:
            from jnius import autoclass, cast
            host = os.getenv("MAIN_ACTIVITY_HOST_CLASS_NAME")
            if not host:
                return False
            activity = autoclass(host).mActivity
            vib = cast("android.os.Vibrator", activity.getSystemService("vibrator"))
            if vib is None or not vib.hasVibrator():
                return False
            try:
                VibrationEffect = autoclass("android.os.VibrationEffect")
                st["effect"] = VibrationEffect.createOneShot(ms or 35, VibrationEffect.DEFAULT_AMPLITUDE)
            except Exception:
                st["effect"] = None  # Android 7 and older
            st["vibrator"] = vib
        except Exception:
            return False
    vib = st["vibrator"]
    if vib is None or not ms:
        return False
    try:
        if st["effect"] is not None:
            vib.vibrate(st["effect"])
        else:
            vib.vibrate(ms)
        return True
    except Exception:
        st["vibrator"] = None  # e.g. permission missing: stop trying, use the fallback
        return False


# ---------------------------------------------------------------------------
# Phone notifications (Android, through pyjnius). Used for to-do reminders. They can be
# posted while the app is open or still running in the background; Android needs the
# POST_NOTIFICATIONS permission (pyproject.toml) and, on Android 13+, the user's OK.
# ---------------------------------------------------------------------------
_NOTIFY_CHANNEL = "todo_reminders"
_NOTIFY = {"ready": None}


def _android_activity():
    from jnius import autoclass
    host = os.getenv("MAIN_ACTIVITY_HOST_CLASS_NAME")
    if not host:
        return None
    return autoclass(host).mActivity


def phone_country():
    """The country of the network the phone is on, else of its SIM card, else of its clock. This needs no permission."""
    if ONLINE:
        return countries.guess((), in_browser.time_zone())
    if os.getenv("NFH_COUNTRY") is not None:  # only used in tests
        return os.environ["NFH_COUNTRY"]
    try:
        from jnius import autoclass, cast
        phone = cast("android.telephony.TelephonyManager", _android_activity().getSystemService("phone"))
        return countries.guess((phone.getNetworkCountryIso(), phone.getSimCountryIso()), autoclass("java.util.TimeZone").getDefault().getID())
    except Exception:
        return ""


def phone_zone():
    """What the phone's clock is set to, for example "Africa/Lagos"."""
    if ONLINE:
        return in_browser.time_zone() or ""
    if os.getenv("NFH_ZONE") is not None:  # only used in tests
        return os.environ["NFH_ZONE"]
    try:
        from jnius import autoclass
        return autoclass("java.util.TimeZone").getDefault().getID() or ""
    except Exception:
        return ""


def weak_phone():
    """A phone with 3 GB of memory or less. The galaxy stands still there until you switch the movement on in Settings."""
    if os.getenv("NFH_WEAK") is not None:  # only used in tests
        return os.environ["NFH_WEAK"] == "1"
    try:
        with open("/proc/meminfo", encoding="ascii", errors="ignore") as f:
            return int(re.search(r"MemTotal:\s*(\d+)", f.read()).group(1)) < 3_000_000
    except Exception:
        return False


def show_in_play_store():
    """This app's own page in the Play Store, where the Update button is. A plain link can end up in the browser, or in
    another app shop that the phone came with."""
    from jnius import autoclass
    activity = _android_activity()
    intent = autoclass("android.content.Intent")("android.intent.action.VIEW")
    intent.setData(autoclass("android.net.Uri").parse(PLAY_PAGE))
    intent.setPackage("com.android.vending")
    intent.addFlags(0x10000000)  # a page of its own, so Back leads here
    activity.startActivity(intent)


def leave_app():
    """Goes back to the phone's own home screen without closing the app, so it opens again at once.
    (When Android really closes the screen, some phones show an empty page the next time.)"""
    try:
        activity = _android_activity()
        return activity is not None and bool(activity.moveTaskToBack(True))
    except Exception:
        return False


WHATSAPPS = (("com.whatsapp", "WhatsApp"), ("com.whatsapp.w4b", "WhatsApp Business"))


def whatsapps_here():
    """Which of the two WhatsApps this phone has. (The app is allowed to see them: build_tools/prepare.py.)"""
    try:
        activity = _android_activity()
        apps = activity.getPackageManager()
        return [(package, name) for package, name in WHATSAPPS if apps.getLaunchIntentForPackage(package) is not None]
    except Exception:
        return []


def hand_file_to(package, data, name, mime, text=""):
    """Opens another app with a file in its hands; there you only choose who gets it. The file lies in the
    folder that Flet's own share button uses, so the phone lets the other app read it."""
    from urllib.parse import quote
    from jnius import autoclass, cast
    activity = _android_activity()
    folder = os.path.join(activity.getCacheDir().getAbsolutePath(), "share_plus")
    os.makedirs(folder, exist_ok=True)
    for old in os.listdir(folder):
        os.remove(os.path.join(folder, old))
    with open(os.path.join(folder, name), "wb") as f:
        f.write(data)
    place = autoclass("android.net.Uri").parse(f"content://{activity.getPackageName()}.flutter.share_provider/cache/{quote(name)}")
    activity.getContentResolver().openInputStream(place).close()  # fails here, not in the other app, when the address is wrong
    intent = autoclass("android.content.Intent")("android.intent.action.SEND")
    intent.setType(mime)
    intent.setPackage(package)
    intent.putExtra("android.intent.extra.STREAM", cast("android.os.Parcelable", place))
    if text:
        intent.putExtra("android.intent.extra.TEXT", java_text(text))
    intent.addFlags(1)  # it may read this one file
    activity.startActivity(intent)


_PACKAGE = {"name": None}


def current_package_name():
    """The installed app's package: the Play version, or the side-by-side personal build
    (com.linton.naira_finance_hub.personal). Falls back to the Play package off-device."""
    if _PACKAGE["name"] is None:
        name = ""
        try:  # a running app carries its package as its name; asking Android takes far longer
            with open("/proc/self/cmdline", "rb") as f:
                name = f.read().split(b"\0")[0].decode("ascii", "ignore").split(":")[0].strip()
        except Exception:
            pass
        if not name.startswith(NOTIF_PACKAGE_NAME):
            name = ""
            try:
                activity = _android_activity()
                name = str(activity.getPackageName()) if activity is not None else ""
            except Exception:
                pass
        _PACKAGE["name"] = name or NOTIF_PACKAGE_NAME
    return _PACKAGE["name"]


def is_personal_build():
    """The side-by-side build that can read bank alerts. (NFH_PERSONAL is only used in tests.)"""
    return os.getenv("NFH_PERSONAL") == "1" or current_package_name().endswith(".personal")


def _has_permission(perm):
    try:
        activity = _android_activity()
        return activity is not None and activity.checkSelfPermission(perm) == 0
    except Exception:
        return False


def sms_permission_granted():
    return _has_permission("android.permission.READ_SMS")


def request_sms_permission():
    """Personal build only: ask to read the SMS inbox, so bank alerts can be imported, including
    ones that arrived before the app was installed or while the listener was asleep."""
    try:
        activity = _android_activity()
        if activity is None:
            return False
        if sms_permission_granted():
            return True
        activity.requestPermissions(["android.permission.READ_SMS"], 4712)
        return False
    except Exception:
        return False


_BANKISH_SMS = re.compile(r"(?i)(\bdebit|\bcredit|\bdr\b|\bcr\b|acct|a/c|\bamt|ngn|naira|txn|trans|₦)")


def clean_text(value, limit=0):
    """Text from another app, made safe to show: some messages are cut in the middle of an emoji, and
    such a half can't be sent to the screen."""
    text = value if isinstance(value, str) else ("" if value is None else str(value))
    if not text.isascii():
        text = text.encode("utf-16", "surrogatepass").decode("utf-16", "ignore")
    if not text.isprintable():
        text = "".join(ch for ch in text if ch >= " " or ch in "\n\r\t")
    return text[:limit] if limit else text


def read_sms_inbox_since(since_ms, limit=400):
    """Bank-looking SMS from the phone's inbox newer than since_ms, oldest first:
    [(address, body, date_ms), ...]. Also returns the newest date seen (even for skipped SMS)."""
    from jnius import autoclass
    activity = _android_activity()
    if activity is None:
        return [], since_ms
    Uri = autoclass("android.net.Uri")
    cursor = activity.getContentResolver().query(
        Uri.parse("content://sms/inbox"), ["address", "body", "date"],
        "date > ?", [str(int(since_ms))], "date ASC")
    rows, newest = [], since_ms
    ahead = int(time.time() * 1000) + 86_400_000
    if cursor is None:
        return rows, newest
    try:
        ai, bi, di = cursor.getColumnIndex("address"), cursor.getColumnIndex("body"), cursor.getColumnIndex("date")
        scanned = 0
        while scanned < limit and cursor.moveToNext():
            scanned += 1
            date_ms = int(cursor.getLong(di))
            if date_ms > ahead:
                continue  # sent with a wrong date, far in the future
            newest = max(newest, date_ms)
            try:
                body = cursor.getString(bi) or ""
                if _BANKISH_SMS.search(body) and re.search(r"\d", body):
                    rows.append((cursor.getString(ai) or "", body, date_ms))
            except Exception:
                continue  # one that can't be read must not hold up those that come after it
    finally:
        cursor.close()
    return rows, newest


def why_it_stopped(after_ms):
    """Android 11 and newer remembers why it closed an app. When the app had stopped responding or had
    broken down, the phone also kept what it was doing at that moment, and that tells where to look.
    Returns [(time in ms, text)], newest first. Slow: run it in a thread of its own."""
    from jnius import autoclass
    activity = _android_activity()
    if activity is None or autoclass("android.os.Build$VERSION").SDK_INT < 30:
        return []
    names = {4: "it broke down", 5: "it broke down (deep inside)", 6: "it stopped responding"}
    found = []
    notes = activity.getSystemService("activity").getHistoricalProcessExitReasons(activity.getPackageName(), 0, 6)
    for i in range(notes.size()):
        note = notes.get(i)
        reason, when = note.getReason(), note.getTimestamp()
        if when <= after_ms or reason not in names:
            continue
        text = f"The phone closed the app at {datetime.datetime.fromtimestamp(when / 1000):%d %b %H:%M}: {names[reason]}. {note.getDescription() or ''}\nprocess {note.getProcessName()}"
        try:
            stream = note.getTraceInputStream() if reason == 6 else None
            if stream is not None:
                text += "\n" + _busy_parts(autoclass("java.io.BufferedReader")(autoclass("java.io.InputStreamReader")(stream)))
        except Exception as ex:
            text += f"\n(its notes could not be read: {ex})"
        found.append((int(when), text[:14000]))
    return found


def _busy_parts(reader):
    """From the phone's long list of everything the app was doing: the screen, the drawing and Python."""
    kept, part = [], []

    def close_part():
        if part and (part[0].startswith('"main"') or ".raster" in part[0] or any(w in x for x in part for w in ("libpython", "_Py", "PyGIL", "PyEval", "DartBridge"))) and len(kept) < 220:
            kept.extend(part[:46 if part[0].startswith('"main"') else 24])
            kept.append("")

    for _ in range(30000):
        line = reader.readLine()
        if line is None:
            break
        line = re.sub(r"/(?:data/app|apex|system)\S*/| \(BuildId: \w+\)|^\s*native: ", "", line).strip()[:150]
        if line.startswith("|") or ("(???)" in line and part and "(???)" in part[-1]):
            continue  # only what tells something
        if line.startswith('"'):
            close_part()
            part = [line]
        elif not line:
            close_part()
            part = []
        elif part:
            part.append(line)
        elif line.startswith(("Subject", "Reason")):
            kept.append(line)
    close_part()
    reader.close()
    return "\n".join(kept)


def on_android(page):
    """True in the phone app (not in a browser), where the reminder and fingerprint add-ons work."""
    return page.platform == ft.PagePlatform.ANDROID and not page.web


def request_notify_permission():
    """Ask once for permission to show notifications (Android 13 and newer)."""
    try:
        from jnius import autoclass
        activity = _android_activity()
        if activity is None:
            return False
        if autoclass("android.os.Build$VERSION").SDK_INT < 33:
            return True
        perm = "android.permission.POST_NOTIFICATIONS"
        if activity.checkSelfPermission(perm) == 0:  # PackageManager.PERMISSION_GRANTED
            return True
        activity.requestPermissions([perm], 4711)
        return False
    except Exception:
        return False


def _notify_icon(sdk):
    """The app's shield as a white shape, which is what Android wants in its status bar."""
    try:
        from jnius import autoclass
        if sdk < 23:
            return None
        picture = autoclass("android.graphics.BitmapFactory").decodeFile(_asset_path("notify_icon.png"))
        return autoclass("android.graphics.drawable.Icon").createWithBitmap(picture) if picture is not None else None
    except Exception:
        return None


def native_notify(title, text, notif_id=1):
    """Show a notification in the phone's notification shade. Returns True when shown."""
    try:
        from jnius import autoclass, cast
        activity = _android_activity()
        if activity is None:
            return False
        Context = autoclass("android.content.Context")
        sdk = autoclass("android.os.Build$VERSION").SDK_INT
        manager = cast("android.app.NotificationManager", activity.getSystemService(Context.NOTIFICATION_SERVICE))
        Builder = autoclass("android.app.Notification$Builder")
        if sdk >= 26:
            if not _NOTIFY["ready"]:
                NotificationChannel = autoclass("android.app.NotificationChannel")
                NotificationManager = autoclass("android.app.NotificationManager")
                channel = NotificationChannel(_NOTIFY_CHANNEL, "To-do reminders", NotificationManager.IMPORTANCE_HIGH)
                channel.setDescription("Reminders for items on your month-end to-do list")
                manager.createNotificationChannel(channel)
                _NOTIFY["ready"] = True
            builder = Builder(activity, _NOTIFY_CHANNEL)
        else:
            builder = Builder(activity)
            builder.setPriority(1)  # PRIORITY_HIGH
            builder.setDefaults(-1)  # sound + vibration + light
        PendingIntent = autoclass("android.app.PendingIntent")
        launch = activity.getPackageManager().getLaunchIntentForPackage(activity.getPackageName())
        flags = PendingIntent.FLAG_UPDATE_CURRENT | (PendingIntent.FLAG_IMMUTABLE if sdk >= 23 else 0)
        content_intent = PendingIntent.getActivity(activity, int(notif_id) % 100000, launch, flags)
        BigText = autoclass("android.app.Notification$BigTextStyle")
        builder.setSmallIcon(_notify_icon(sdk) or activity.getApplicationInfo().icon)
        builder.setColor(-9823312)  # our purple, #6A1BB0
        builder.setContentTitle(str(title))
        builder.setContentText(str(text))
        builder.setStyle(BigText().bigText(str(text)))
        builder.setContentIntent(content_intent)
        builder.setAutoCancel(True)
        manager.notify(int(notif_id) % 100000, builder.build())
        return True
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Faster start-up: every saved setting used to be fetched from the phone one at a time
# (dozens of round trips before the first screen). Now they are all fetched together once,
# kept in memory, and saves update both the memory copy and the phone.
# ---------------------------------------------------------------------------
class _PrefsCache:
    """The phone's saved data, kept in memory after the first read.

    Safety rule: if a saved list could not be read (or is damaged), saving over it is refused.
    Otherwise a screen that got "nothing" back would save that nothing, plus one new entry,
    on top of the whole history."""
    _LAZY_PREFIXES = ("money_transactions_",)  # big lists: fetched only when needed...
    _FIRST = "money_transactions_1"            # ...except the one Home nearly always shows

    def __init__(self, real):
        self.real = real
        self.cache = {}
        self.known_keys = set()
        self.loaded = False
        self.unreadable = set()   # keys whose last read failed
        self.on_blocked = None    # called with the key when a save is refused
        self.on_saved = None      # called with the key after a save
        self.restoring = False    # True while a backup is being put back: then nothing is refused

    @staticmethod
    def _is_collection(value):
        return isinstance(value, str) and value[:1] in ("[", "{")

    def _accept(self, key, value):
        """Remember a value that was read properly. A damaged list counts as unreadable."""
        if self._is_collection(value):
            try:
                json.loads(value)
            except ValueError:
                self.unreadable.add(key)
                raise RuntimeError(f"saved data for {key} is damaged")
        self.unreadable.discard(key)
        self.cache[key] = value
        return value

    async def preload(self):
        try:
            on_phone = await asyncio.wait_for(self.real.get_keys(""), timeout=8) or []
            keys = [k for k in on_phone if k == self._FIRST or not k.startswith(self._LAZY_PREFIXES)]
            values = await asyncio.wait_for(
                asyncio.gather(*(self.real.get(k) for k in keys), return_exceptions=True), timeout=15)
            for k, v in zip(keys, values):
                if isinstance(v, BaseException):
                    self.unreadable.add(k)
                    continue
                try:
                    self._accept(k, v)
                except RuntimeError:
                    pass
            self.known_keys = set(on_phone)
            self.loaded = True
        except Exception:
            self.loaded = False

    async def get(self, key):
        if key in self.cache:
            return self.cache[key]
        if self.known_keys and key not in self.known_keys:
            return None  # never saved: no need to ask the phone (30 such questions slowed every opening)
        try:
            value = await self.real.get(key)
        except Exception:
            self.unreadable.add(key)
            raise
        return self._accept(key, value)

    async def set(self, key, value):
        """Saves a value. Returns False (and saves nothing) when the list on the phone could not
        be read just before, because `value` was then built from an empty list."""
        if key in self.unreadable and self._is_collection(value) and not self.restoring:
            if self.on_blocked is not None:
                try:
                    self.on_blocked(key)
                except Exception:
                    pass
            return False
        self.unreadable.discard(key)
        self.cache[key] = value
        result = await self.real.set(key, value)
        if self.on_saved is not None:
            try:
                self.on_saved(key)
            except Exception:
                pass
        return result

    async def remove(self, key):
        self.cache[key] = None
        return await self.real.remove(key)

    async def clear(self):
        self.cache.clear()
        self.unreadable.clear()
        self.known_keys = set()
        self.loaded = False
        return await self.real.clear()

    def __getattr__(self, name):
        return getattr(self.real, name)

# ---------------------------------------------------------------------------
# Branded data files: backups and shared Ajo groups are saved as a PNG picture
# (app logo + label) with the real data tucked inside a private PNG chunk, so the
# file shows the app's logo in Files / WhatsApp / Gallery. Old .json files still load.
# ---------------------------------------------------------------------------
import struct

_PNG_SIG = b"\x89PNG\r\n\x1a\n"
_DATA_CHUNK = b"nfHd"  # private, ancillary chunk: image viewers ignore it
_PHOTO_CHUNK = b"nfPh"  # the same for the photos of receipts, as a zip
_PAPER_CHUNK = b"nfDc"  # and for your documents, locked with your own word (see papers.lock_up)


def _asset_path(name):
    bases = [os.getenv("FLET_ASSETS_DIR"),
             os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets"),
             "assets"]
    for base in bases:
        if base and os.path.exists(os.path.join(base, name)):
            return os.path.join(base, name)
    return None


def make_branded_file(card_name, data_bytes):
    """Returns (bytes, extension). Falls back to plain JSON if the card picture is missing."""
    path = _asset_path(card_name)
    try:
        with open(path, "rb") as f:
            card = f.read()
        if not card.startswith(_PNG_SIG):
            raise ValueError("not a PNG")
        payload = zlib.compress(data_bytes, 9)
        chunk = struct.pack(">I", len(payload)) + _DATA_CHUNK + payload + \
            struct.pack(">I", zlib.crc32(_DATA_CHUNK + payload) & 0xFFFFFFFF)
        iend = card.rindex(b"IEND") - 4  # insert just before the IEND chunk
        return card[:iend] + chunk + card[iend:], "png"
    except Exception:
        return data_bytes, "json"


def with_photos(branded, zipped, name=_PHOTO_CHUNK):
    """Puts the photos of receipts (or the documents) into a backup picture. (An older version of the app just doesn't see them.)"""
    if not zipped or not branded.startswith(_PNG_SIG):
        return branded
    chunk = struct.pack(">I", len(zipped)) + name + zipped + struct.pack(">I", zlib.crc32(name + zipped) & 0xFFFFFFFF)
    iend = branded.rindex(b"IEND") - 4
    return branded[:iend] + chunk + branded[iend:]


def photos_in(raw, name=_PHOTO_CHUNK):
    """The photos of receipts in a backup picture, as a zip (or the locked documents); nothing when there are none."""
    pos = 8
    while raw.startswith(_PNG_SIG) and pos + 8 <= len(raw):
        length = struct.unpack(">I", raw[pos:pos + 4])[0]
        if raw[pos + 4:pos + 8] == name:
            return raw[pos + 8:pos + 8 + length]
        pos += 12 + length
    return b""


def read_branded_file(raw):
    """Returns the data bytes from a branded PNG or a plain JSON file.
    Raises ValueError("photo") if it's a picture whose data was stripped (e.g. sent as a WhatsApp photo)."""
    if raw.startswith(logic.GROUP_MARK):
        return logic.unpack(raw[len(logic.GROUP_MARK):])
    if not raw.startswith(_PNG_SIG):
        return raw
    pos = 8
    while pos + 8 <= len(raw):
        length = struct.unpack(">I", raw[pos:pos + 4])[0]
        ctype = raw[pos + 4:pos + 8]
        if ctype == _DATA_CHUNK:
            return zlib.decompress(raw[pos + 8:pos + 8 + length])
        if ctype == b"IEND":
            break
        pos += 12 + length
    raise ValueError("photo")


def make_pdf():
    """Returns (pdf, font_name). Uses the bundled DejaVu font so names/notes with ₦, ’, —, Ọ, Ẹ etc.
    print correctly; falls back to Helvetica if the font files are missing."""
    from fpdf import FPDF  # loaded only when a PDF is made: it would slow down every opening of the app
    pdf = FPDF()
    regular, bold = _asset_path("DejaVuSans.ttf"), _asset_path("DejaVuSans-Bold.ttf")
    if regular and bold:
        try:
            pdf.add_font("NFH", "", regular)
            pdf.add_font("NFH", "B", bold)
            pdf.add_font("NFH", "I", regular)
            pdf.add_font("NFH", "BI", bold)
            return pdf, "NFH"
        except Exception:
            pdf = FPDF()
    return pdf, "Helvetica"


def pdf_text(text, font):
    """Makes any user text safe for the PDF font (drops emoji; Helvetica only knows Latin-1)."""
    if not text:
        return ""
    text = "".join(ch for ch in str(text) if ord(ch) <= 0xFFFF and not (0xFE00 <= ord(ch) <= 0xFE0F) and ch != "\u200d")
    if font == "Helvetica":
        own = countries.money()
        if not own.sign.isascii():
            text = text.replace(own.front, own.code + " ")
        text = text.replace("₦", "NGN ").replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"').replace("—", "-").replace("–", "-")
        text = text.encode("latin-1", errors="replace").decode("latin-1")
    return text


def picked_to_date(picked):
    """DatePicker gives the chosen day as local midnight converted to UTC (e.g. 23:00 the day
    before in Lagos). Adding 12 h lands mid-day of the chosen date in every time zone."""
    if isinstance(picked, datetime.datetime):
        return (picked + datetime.timedelta(hours=12)).date()
    return picked


def to_number(text, required=False):
    """'250,000' / '₦250000' / ' 250000 ' -> 250000.0. Empty -> 0 (or ValueError if required)."""
    cleaned = re.sub(r"[,\s₦]", "", str(text or ""))
    for mark in (countries.money().code, countries.money().sign, "NGN", "N"):  # typed with its sign
        if cleaned.lower().startswith(mark.lower()):
            cleaned = cleaned[len(mark):]
            break
    if not cleaned:
        if required:
            raise ValueError("empty")
        return 0.0
    value = float(cleaned)
    if value != value or value in (float("inf"), float("-inf")) or value < 0:
        raise ValueError("bad number")
    return value


def hide_amounts_in(text):
    """'You spent ₦3,840 more' -> 'You spent ₦••• more' (the eye button on Home)."""
    front = countries.money().front
    return re.sub(r"(?:-\u2009?)?" + re.escape(front) + r"[\d,]+(?:\.\d+)?", lambda _m: front + "•••", text or "")


def plain_number(value):
    """1000000.0 -> '1000000', 1250.5 -> '1250.5', 0 -> '' (for putting a saved figure back in a box)."""
    try:
        value = float(value or 0)
    except (TypeError, ValueError):
        return ""
    return f"{value:.2f}".rstrip("0").rstrip(".") if value else ""


async def copy_to_clipboard(text):
    """Copies a text, on every version of Flet."""
    await ft.Clipboard().set(text)


async def read_clipboard():
    try:
        return await ft.Clipboard().get() or ""
    except Exception:
        return ""


def safe_filename(name):
    return re.sub(r"[^A-Za-z0-9_-]+", "_", str(name or "")).strip("_") or "File"


def NFTextField(*args, **kwargs):
    """A text box without the small "6/40" counter under it (the app already warns at the limit)."""
    if kwargs.get("max_length") and "counter" not in kwargs:
        kwargs["counter"] = ""
    # An example inside an empty box is lighter than what you type, so nobody takes it for an answer.
    kwargs.setdefault("hint_style", ft.TextStyle(color="#9A8FB0", weight=ft.FontWeight.NORMAL))
    return ft.TextField(*args, **kwargs)


def fmt_money(value, decimals=2):
    """₦1,250.00, or KSh 1,250.00 in Kenya."""
    return countries.write(value, decimals)


def fmt_compact(value):
    """Short money for small spaces: ₦850, ₦12.5K, ₦1.2M."""
    return countries.short(value)


def month_stats(transactions, year, month, up_to_day=31):
    """Totals for one month (optionally only up to a day of that month)."""
    income = expense = charges = 0.0
    by_cat = {}
    count = 0
    key = f"{year:04d}-{month:02d}"
    for t in transactions or []:
        try:
            day = t["date"]
            if day[:7] != key or int(day[8:10]) > up_to_day:  # (a plain comparison: fast with years of records)
                continue
            amount = float(t.get("amount", 0) or 0)
        except Exception:
            continue
        count += 1
        if t.get("type") == "income":
            income += amount
        else:
            expense += amount
            cat = t.get("category", "Other") or "Other"
            by_cat[cat] = by_cat.get(cat, 0.0) + amount
        try:
            charges += float(t.get("charge", 0) or 0)
        except (TypeError, ValueError):
            pass
    return {"income": income, "expense": expense, "charges": charges, "by_cat": by_cat, "count": count,
            "spent": expense + charges, "net": income - expense - charges}


def prev_month(year, month):
    return (year, month - 1) if month > 1 else (year - 1, 12)


def due_phrase(days_left):
    if days_left is None:
        return ""
    if days_left > 1:
        return f"{days_left} days left"
    if days_left == 1:
        return "1 day left"
    if days_left == 0:
        return "Due today"
    return f"Overdue by {abs(days_left)} day{'s' if abs(days_left) != 1 else ''}"


def recurring_due_dates(rule, today):
    """The dates (oldest first) on which a monthly repeating entry should have been added but
    hasn't been yet. `last_added` is the "YYYY-MM" of the last month already added.
    Never looks back more than 12 months."""
    try:
        day = max(1, min(31, int(rule.get("day", 1))))
        ly, lm = (int(x) for x in str(rule.get("last_added") or "").split("-")[:2])
    except Exception:
        return []
    months = []
    y, m = today.year, today.month
    for _ in range(12):
        if (y, m) <= (ly, lm):
            break
        months.append((y, m))
        y, m = prev_month(y, m)
    out = []
    for y, m in reversed(months):
        due = datetime.date(y, m, min(day, calendar.monthrange(y, m)[1]))
        if due <= today:
            out.append(due)
    return out


def ajo_round_status(group, today=None):
    """Where an Ajo group's current round stands, or None if no round is running."""
    today = today or datetime.date.today()
    try:
        order = list(group.get("order") or [])
        cur = int(group.get("current_round", 1))
        if not order or cur < 1 or cur > len(order):
            return None
        collector = order[cur - 1]
        payments = (group.get("payments") or {}).get(str(cur), {}) or {}
        contributors = [m for m in order if m != collector]
        paid = [m for m in contributors if payments.get(m)]
        unpaid = [m for m in contributors if not payments.get(m)]
        contribution = float(group.get("contribution_amount") or 0)
    except Exception:
        return None
    due = logic.ajo_due_date(group, cur - 1)
    month_label = logic.ajo_round_label(group, cur - 1)
    return {"name": group.get("name", f"{countries.circle()} Group"), "round": cur, "rounds": len(order), "collector": collector,
            "paid": paid, "unpaid": unpaid, "contribution": contribution,
            "pot": contribution * (1 + len(paid)), "full_pot": contribution * len(order),
            "due": due, "days_left": (due - today).days if due else None, "month_label": month_label, "planets": logic.ajo_planets(group)}


_CARD_STYLES = {  # name: (font size, bold, colour)
    "brand": (40, True, "#FFFFFF"), "sub": (30, True, "#FFD54F"), "title": (58, True, "#FFFFFF"),
    "gold": (34, True, "#FFD54F"), "big": (76, True, "#FFD54F"), "soft": (28, False, "#DDDDDD"),
    "good": (36, True, "#5DE88C"), "bad": (36, True, "#FF8A80"), "warn": (36, True, "#FFB74D"),
    "text": (38, False, "#FFFFFF"), "gap": (18, False, "#FFFFFF"),
}


def render_card_png(lines):
    """Draws a share card as a PNG without using the screen (backup for phones where the
    on-screen capture fails). `lines` is a list of (text, style) or (left, right, style)."""
    import io
    from PIL import Image, ImageDraw, ImageFont
    regular, bold = _asset_path("DejaVuSans.ttf"), _asset_path("DejaVuSans-Bold.ttf")
    if not (regular and bold):
        raise RuntimeError("font files missing")
    fonts = {}

    def font(size, is_bold):
        key = (size, is_bold)
        if key not in fonts:
            fonts[key] = ImageFont.truetype(bold if is_bold else regular, size)
        return fonts[key]

    width, pad = 900, 54
    inner = width - 2 * pad
    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))

    def wrap(text, f):
        out, line = [], ""
        for word in str(text).split():
            trial = (line + " " + word).strip()
            if probe.textlength(trial, font=f) <= inner or not line:
                line = trial
            else:
                out.append(line)
                line = word
        return out + [line] if line else out

    rows = []  # (y, kind, payload)
    y = pad
    for item in lines:
        style = item[-1]
        size, is_bold, colour = _CARD_STYLES.get(style, _CARD_STYLES["text"])
        f = font(size, is_bold)
        if style == "gap":
            y += size
        elif len(item) == 3:
            rows.append((y, "pair", (str(item[0]), str(item[1]), f, colour)))
            y += int(size * 1.45)
        else:
            for part in wrap(item[0], f):
                rows.append((y, "text", (part, f, colour)))
                y += int(size * 1.32)
            y += int(size * 0.25)
    height = y + pad
    img = Image.new("RGB", (width, height), "#2A0845")
    draw = ImageDraw.Draw(img)
    top, bottom = (0x6A, 0x1B, 0xB0), (0x2A, 0x08, 0x45)
    for row in range(height):
        k = row / max(height - 1, 1)
        draw.line([(0, row), (width, row)], fill=tuple(int(top[i] + (bottom[i] - top[i]) * k) for i in range(3)))
    for y, kind, payload in rows:
        if kind == "pair":
            left, right, f, colour = payload
            draw.text((pad, y), left, font=font(f.size, False), fill="#DDDDDD")
            draw.text((width - pad - draw.textlength(right, font=f), y), right, font=f, fill=colour)
        else:
            text, f, colour = payload
            draw.text((pad, y), text, font=f, fill=colour)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


_GROUP_META_KEYS = ("updated_at", "last_shared_at", "last_sent_on", "is_admin", "planets", "by_money", "round_since")


def group_fingerprint(group):
    """The group's content, ignoring the bookkeeping fields, to tell whether anything changed."""
    try:
        return json.dumps({k: v for k, v in group.items() if k not in _GROUP_META_KEYS}, sort_keys=True, default=str)
    except Exception:
        return ""


def fmt_day(iso):
    """'2026-12-24' -> '24 Dec 2026'."""
    try:
        d = datetime.date.fromisoformat(str(iso)[:10])
    except ValueError:
        return ""
    return f"{d.day} {d.strftime('%b %Y')}"


def fmt_stamp(iso):
    """'2026-11-16T16:40:05' -> '16 Nov, 4:40 PM'."""
    try:
        d = datetime.datetime.fromisoformat(str(iso))
    except Exception:
        return ""
    return f"{d.day} {d.strftime('%b')}, {d.strftime('%I:%M %p').lstrip('0')}"


def hash_secret(secret, salt):
    return hashlib.sha256(f"{salt}|{secret}".encode("utf-8")).hexdigest()


def ui_progress_bar(pct, color, height=10):
    """A full-width progress bar (0-100%)."""
    pct = max(0.0, min(100.0, float(pct or 0)))
    filled = int(round(pct * 10))
    parts = []
    if filled > 0:
        parts.append(ft.Container(expand=filled, height=height, bgcolor=color, border_radius=height / 2))
    if filled < 1000:
        parts.append(ft.Container(expand=1000 - filled, height=height))
    return ft.Container(content=ft.Row(parts, spacing=0), height=height, border_radius=height / 2,
                        bgcolor=ft.Colors.with_opacity(0.22, ft.Colors.WHITE))


RING_COLORS = ("#FF6B6B", "#FFD54F", "#64B5F6", "#81C784", "#BA68C8", "#FFB74D")

MONEY_GREEN = "#5DE88C"   # money in / positive balance (bright enough for the dark cards)
MONEY_RED = "#FF8A80"     # money out / negative balance
CAPTION_GOLD = "#FFD54F"  # field captions on the dark cards
GOLD = "#FFD54F"
SKY = "#80D8FF"
INK = "#2A0845"           # dark text on gold buttons
SOFT_TEXT = "#D9CFE6"     # quieter text on the dark cards
CARD_BG = ft.Colors.with_opacity(0.78, "#190A2C")
NIGHT_CARD = ft.Colors.with_opacity(0.74, "#05030D")   # at night the cards are black glass with a neon edge
NIGHT_EDGE = ft.Colors.with_opacity(0.55, "#8E6BFF")
LINE = ft.Colors.with_opacity(0.13, ft.Colors.WHITE)
# Words that stand directly on the background picture get a soft dark edge, so a bright cloud never hides them.
ON_SKY = ft.TextStyle(shadow=[ft.BoxShadow(blur_radius=3, color=ft.Colors.with_opacity(0.9, "#000000")), ft.BoxShadow(blur_radius=9, color=ft.Colors.with_opacity(0.75, "#000000"))])
SNACK_MARGIN = ft.Margin.only(bottom=150, left=12, right=12)  # floats just above the bottom bar


def category_colour(name):
    """Every category keeps its own colour, in lists, chips and charts. The first seven (where most
    money goes) were picked so that colour-blind people can tell them apart as well."""
    known = {"Food": "#F47200", "Transport": "#5BA2FA", "Housing": "#9755EC", "Utilities": "#E0BF2E",
             "Airtime/Data": "#59E7EE", "Health": "#6FAB70", "Entertainment": "#D03F90", "Salary": "#5DE88C",
             "Business": "#9FA8DA", "Miscellaneous": "#BCAAA4", "Fee": "#90A4AE", "Borrowed": "#CE93D8",
             "Other": "#B0BEC5"}
    if name in known:
        return known[name]
    spare = ("#AED581", "#FF8A80", "#9FA8DA", "#80CBC4", "#FFF176", "#F48FB1", "#A1887F", "#4FC3F7")
    return spare[sum(ord(c) for c in str(name)) % len(spare)]


def page_field(**kwargs):
    """A text box for the dark cards (the white ones are for pop-ups)."""
    look = dict(
        bgcolor=ft.Colors.with_opacity(0.10, ft.Colors.WHITE), border_color=ft.Colors.with_opacity(0.28, ft.Colors.WHITE),
        focused_border_color=GOLD, border_radius=12, color="white", cursor_color=GOLD,
        text_style=ft.TextStyle(color="white", weight=ft.FontWeight.BOLD), hint_style=ft.TextStyle(color="#A99BBE"),
        content_padding=ft.Padding(left=14, right=14, top=12, bottom=12),
    )
    look.update(kwargs)
    return NFTextField(**look)


# In galaxy mode a bright white pop-up is hard on the eyes. The pop-ups are written once, in their
# light colours, and this turns those exact colours into their dark partners before one is shown.
# Text on a gold or coloured button is left alone.
_DARK_BG = {"#ffffff": "#150D26", "white": "#150D26", "#f3e9ff": "#271A40", "#f1e7fd": "#271A40", "#f3e8ff": "#271A40", "#f3eef8": "#271A40",
            "#eeeeee": "#271A40", "#f5f5f5": "#271A40"}
_DARK_INK = {
    "#4b0082": "#E9DDFB", "#2a0845": "#E9DDFB", "#222222": "#E3DAEE", "black": "#E3DAEE", "#555555": "#B9ACCB",
    "#666666": "#B9ACCB", "#757575": "#B9ACCB", "#888888": "#B9ACCB", "#c62828": "#FF8A80", "red": "#FF8A80",
    "#2e7d32": "#5DE88C", "#2e8b57": "#5DE88C", "#1e88e5": "#64B5F6", "#8e24aa": "#CE93D8", "#e65100": "#FFB74D",
    "#ef6c00": "#FFB74D", "#dddddd": "#3D2E5C",
}
_KID_PROPS = ("content", "title", "subtitle", "leading", "trailing", "controls", "actions", "items", "suffix_icon",
              "prefix_icon", "suffix", "prefix", "icon", "spans")


def _dark(table, value):
    return table.get(value.lower(), value) if isinstance(value, str) else value


def darken(control, on_button=False):
    """Give a pop-up (and everything in it) its galaxy-mode colours. Safe to run twice."""
    if control is None or isinstance(control, (str, int, float)):
        return
    if isinstance(control, (list, tuple)):
        for c in control:
            darken(c, on_button)
        return
    if isinstance(control, (ft.SnackBar, ft.DatePicker, ft.TimePicker, ft.Screenshot)):
        return
    try:
        style = getattr(control, "style", None)
        if isinstance(style, ft.ButtonStyle):
            bg = style.bgcolor
            if isinstance(bg, str) and bg.lower() in _DARK_BG:
                style.bgcolor = _DARK_BG[bg.lower()]
                bg = None
            if bg is None:
                style.color = _dark(_DARK_INK, style.color)
                if isinstance(style.side, ft.BorderSide):
                    style.side.color = _dark(_DARK_INK, style.side.color)
            else:
                on_button = True  # a coloured button keeps its own text colour
        elif isinstance(style, ft.TextStyle) and not on_button:
            style.color = _dark(_DARK_INK, style.color)
        bg = getattr(control, "bgcolor", None)
        if isinstance(bg, str):
            if bg.lower() in _DARK_BG:
                control.bgcolor = "#271A40" if isinstance(control, (ft.TextField, ft.Dropdown)) else _DARK_BG[bg.lower()]
            elif not isinstance(control, (ft.TextField, ft.Dropdown)) and bg.startswith("#") and "," not in bg \
                    and bg not in _DARK_BG.values() and bg not in ("#271A40", "#3D2E5C"):
                on_button = True  # e.g. a gold chip: its text is already dark on bright
        elif isinstance(control, (ft.TextField, ft.Dropdown)):
            control.bgcolor = "#271A40"
        if not on_button:
            for prop in ("color", "icon_color"):
                v = getattr(control, prop, None)
                if isinstance(v, str) and v.lower() in _DARK_INK:
                    setattr(control, prop, _DARK_INK[v.lower()])
            for prop in ("text_style", "label_style", "hint_style"):
                ts = getattr(control, prop, None)
                if isinstance(ts, ft.TextStyle):
                    ts.color = _dark(_DARK_INK, ts.color)
            if isinstance(control, (ft.TextField, ft.Dropdown)):
                if getattr(control, "color", None) is None:
                    control.color = "#E9DDFB"
                if getattr(control, "label_style", None) is None:
                    control.label_style = ft.TextStyle(color="#B9ACCB")
                control.border_color = "#7E5CB5"
            sides = getattr(control, "border", None)
            if isinstance(sides, ft.Border):
                for side in (sides.top, sides.right, sides.bottom, sides.left):
                    if isinstance(side, ft.BorderSide):
                        side.color = _dark(_DARK_INK, side.color)
    except Exception:
        pass  # a colour that can't be changed is never worth a crash
    for prop in _KID_PROPS:
        kid = getattr(control, prop, None)
        if kid is not None and not isinstance(kid, (str, int)):
            darken(kid, on_button)


BACKUP_EXTRA_KEYS = ("ajo_groups", "active_ajo_group_id", "category_changes", "salary_history", "alert_category_rules", "savings_goals", "month_todos",
                     "debts", "quiet_days", "challenges", "worlds_found", "ajo_live", "cash_books", "my_things", "worth_months", "debt_plan", "ajo_mine",
                     "trades", "trading", "trade_link", "broker_moves", "broker_balances")
# Your app settings, so a restore after reinstalling brings them back too (theme, animations,
# vibration, hidden amounts, and how far the bank-SMS import had got).
BACKUP_SETTING_KEYS = ("theme_override", "motion_effects", "vibrate_on_tap", "hide_amounts", "sms_import_cursor_ms", "sky_places",
                       "salary_pension_on", "salary_nhf_on", "balance_every", "balance_speed", "country", "currency", "evening_question", "storm_best",
                       "weather_town", "weather_unit", "weather_on_home", "weather_morning", "weather_hot", "home_tools", "goals_apart", "month_need")


APP_VERSION = "2.2"  # decides who still has to see "what's new": only a big update changes it
RELEASE = "2.2.0"  # what Settings shows; the same as in pyproject.toml
BUILD = ""  # the number of your personal build, filled in by build_tools/prepare.py
PRIVACY_URL = "https://ovielinton-cpu.github.io/fmn-housing-calc/privacy.html"

PHOTO_STRIPPED_MSG = ("This picture has no data inside. It was probably sent as a photo, which removes the data. "
                      "Ask the sender to send it again on WhatsApp as a Document (📎 → Document).")

def phone_look(bottom_bar):
    """Purple pickers, white icons in the phone's status bar, and its bottom bar in our colour."""
    return ft.Theme(color_scheme_seed="#6A1BB0", system_overlay_style=ft.SystemOverlayStyle(
        status_bar_color=ft.Colors.TRANSPARENT, status_bar_icon_brightness=ft.Brightness.LIGHT,
        system_navigation_bar_color=bottom_bar, system_navigation_bar_icon_brightness=ft.Brightness.LIGHT,
        enforce_system_navigation_bar_contrast=False))  # (otherwise newer phones put a grey strip there)


def opening_page(page: ft.Page):
    """The very first page: the logo on purple while the saved data loads. Flet runs this before main()
    and sends the result to the screen by itself, so there is no white page in between."""
    page.title = f"{APP_NAME}"
    page.horizontal_alignment = ft.CrossAxisAlignment.CENTER
    page.adaptive = False  # the app's own look, also on an iPhone (which would make its windows grey and narrow)
    page.padding = 0
    page.bgcolor = "#4B0082"
    page.theme_mode = ft.ThemeMode.LIGHT
    page.theme = page.dark_theme = phone_look("#4B0082")
    page.controls = [ft.Container(
        content=ft.Column(
            [ft.Image(src="logo_small.jpg", width=110, height=110, fit=ft.BoxFit.COVER, border_radius=24),
             ft.Text(f"{APP_NAME}", size=20, weight=ft.FontWeight.BOLD, color="white"),
             ft.ProgressRing(width=22, height=22, stroke_width=3, color="#FFD700")],
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            alignment=ft.MainAxisAlignment.CENTER,
            spacing=14,
        ),
        expand=True, alignment=ft.Alignment(0, 0),
    )]


_RUNNING = {"stop": None}


async def build_ui(page: ft.Page):
    # Newer Flet can put a new screen on the app while it keeps running (for example after the phone's
    # colours are changed). The timers of the screen before it would go on in the background: stop them.
    if _RUNNING["stop"] is not None:
        _RUNNING["stop"]()
    # (newer Flet has no page.shared_preferences; the saved data is the same on the phone)
    prefs = _PrefsCache(page.shared_preferences if hasattr(page, "shared_preferences") else ft.SharedPreferences())

    def tell_problem(title, text, popup=False):
        """A message at the bottom would be hidden behind an open pop-up, so then it is a pop-up too."""
        if popup or any(getattr(d, "open", False) for d in open_popups):
            show_dialog(ft.AlertDialog(
                modal=True, bgcolor="#FFFFFF", title=ft.Text(title, color="#C62828", weight=ft.FontWeight.BOLD),
                content=ft.Text(text, color="#222222", size=14),
                actions=[ft.TextButton("OK", on_click=lambda e: page.pop_dialog(), style=ft.ButtonStyle(color="#4B0082"))],
                actions_alignment=ft.MainAxisAlignment.END))
        else:
            show_dialog(ft.SnackBar(ft.Text(text, color="white"), bgcolor="#C62828", duration=ft.Duration(seconds=6),
                                    behavior=ft.SnackBarBehavior.FLOATING, margin=SNACK_MARGIN))
        redraw()

    def storage_problem(key=""):
        """The phone could not read a saved list, so nothing was saved over it."""
        tell_problem("Not saved", "Your saved records couldn't be read just now, so nothing was changed or lost. "
                                  "Close the app fully, open it again and retry.")

    prefs.on_blocked = storage_problem

    problem_log = []  # the last few errors, for Settings > Copy problem details
    advert_note = {"came": 0, "none": 0, "why": "", "at": None}  # what Google answered since the app was opened

    def remember_problem(where, ex=None, details=None):
        """Keeps the last few problems, also after the app is closed."""
        if ex is not None:
            details = f"{type(ex).__name__}: {ex}\n{traceback.format_exc()}"
        problem_log.insert(0, f"{datetime.datetime.now():%d %b %Y %H:%M}\n{where}: {details or ''}"[:15000])
        del problem_log[5:]

        async def keep():
            try:
                await prefs.set("problem_log", json.dumps([p if i == 0 else p[:4000] for i, p in enumerate(problem_log)]))
            except Exception:
                pass
        try:
            asyncio.get_running_loop().create_task(keep())
        except RuntimeError:
            pass

    async def earlier_problems():
        """Those from before the app was opened this time, of the last two weeks."""
        try:
            kept = json.loads(await prefs.get("problem_log") or "[]")
        except Exception:
            kept = []
        for p in [k for k in kept if isinstance(k, str)] if isinstance(kept, list) else []:
            try:
                fresh = datetime.datetime.now() - datetime.datetime.strptime(p[:17], "%d %b %Y %H:%M") < datetime.timedelta(days=14)
            except ValueError:
                continue
            if fresh and p not in problem_log and len(problem_log) < 5:
                problem_log.append(p)

    def friendly_error(message):
        """Flet's own way of reporting an error in a button's code is to replace the whole app with
        an error page. The records are safe, so say so, and keep the details for a report."""
        remember_problem("Tap", details=message)
        try:
            tell_problem("Something went wrong", "Something went wrong with that tap. Your records are safe. Please try again.")
        except Exception:
            pass

    try:
        page.session.error = friendly_error
    except Exception:
        pass

    ui_theme = {"dark": False}
    open_popups = []  # the pop-ups on screen, so parts added later get their dark colours too
    cards = []        # the cards on the pages (weakly held), so they can change with day and night

    def card_colour():
        return NIGHT_CARD if ui_theme["dark"] else CARD_BG

    def card_look(box):
        box.bgcolor, box.border = card_colour(), ft.Border.all(1, NIGHT_EDGE) if ui_theme["dark"] else None

    def card(content, **kwargs):
        """A card: purple glass by day, black glass with a neon edge by night."""
        box = ft.Container(content, **kwargs)
        card_look(box)
        cards.append(weakref.ref(box))
        if len(cards) > 400:  # cards of pages drawn long ago
            cards[:] = [c for c in cards if c() is not None]
        return box

    def paint_cards():
        for c in list(cards):
            box = c()
            if box is not None:
                card_look(box)

    def show_dialog(dlg):
        if ui_theme["dark"] and not isinstance(dlg, ft.SnackBar):
            darken(dlg)
        if not isinstance(dlg, (ft.SnackBar, ft.DatePicker, ft.TimePicker)):
            open_popups.append(dlg)
            del open_popups[:-4]
        try:
            page.show_dialog(dlg)
        except RuntimeError as ex:
            if "already open" not in str(ex):
                raise  # (else: two quick taps on the same button. The window is there.)

    def redraw():
        if ui_theme["dark"]:
            for dlg in open_popups:
                if getattr(dlg, "open", False):
                    darken(dlg)
        page.update()

    def with_length_warning(field, max_len, existing_handler=None):
        async def _check(e):
            if len(field.value or "") >= max_len:
                show_dialog(ft.SnackBar(ft.Text(f"Maximum {max_len} characters reached.", color="white"), bgcolor="#C62828", duration=ft.Duration(seconds=2), behavior=ft.SnackBarBehavior.FLOATING, margin=SNACK_MARGIN))
                redraw()
            if existing_handler:
                result = existing_handler(e)
                if asyncio.iscoroutine(result):
                    await result
        return _check

    DARK_TEXT = "#222222"
    PURPLE_TEXT = "#4B0082"

    BANNER_AD_UNIT_ID = {
        ft.PagePlatform.ANDROID: "ca-app-pub-1457775538229669/6405669354",
        ft.PagePlatform.IOS: "ca-app-pub-3940256099942544/2934735716",
    }

    # ==================================================================
    # NIGERIA PAYE TAX (Nigeria Tax Act 2025, effective 1 Jan 2026)
    # ==================================================================
    # ==================================================================
    # TERMS AND CONDITIONS (full-page, scroll-gated)
    # ==================================================================
    async def close_terms(e=None):
        try:
            await prefs.set("terms_accepted", True)
            await check_name()
        except Exception as ex:
            show_error_screen(ex)

    def first_page(content, on_back=None):
        """The pages you see before the app itself. They stay clear of the status bar and the phone's own buttons.
        on_back: what the phone's back button does, for a page that was opened from Settings. (Else it leaves the app.)"""
        async def back_pressed(e):
            try:
                await page.views[0].confirm_pop(False)
            except Exception:
                pass
            answer = on_back()
            if asyncio.iscoroutine(answer):
                await answer
        try:
            view = page.views[0]
            view.can_pop, view.on_confirm_pop = on_back is None, back_pressed if on_back else None
        except Exception:
            pass
        build_gen["covered"] = True
        page.controls.clear()
        page.bgcolor = INK
        page.theme = page.dark_theme = phone_look(INK)
        page.add(ft.Container(
            ft.SafeArea(content, minimum_padding=ft.Padding(left=24, right=24, top=32, bottom=20)), expand=True,
            gradient=ft.LinearGradient(begin=ft.Alignment(0, -1), end=ft.Alignment(0, 1), colors=["#5A1899", INK]),
        ))
        redraw()

    def first_button(text, handler):
        return ft.Container(text, height=54, border_radius=27, bgcolor=GOLD, alignment=ft.Alignment(0, 0), on_click=handler, ink=True)

    def decline_terms(e=None):
        first_page(ft.Column(
            [ft.Container(ft.Column(
                [ft.Text("You have to agree first", size=24, weight=ft.FontWeight.W_800, color="white", text_align=ft.TextAlign.CENTER),
                 ft.Text("The app can only be used by people who accept the terms and conditions. You can read them again now.",
                         size=16, color="#EADFF6", text_align=ft.TextAlign.CENTER)],
                spacing=16, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH), expand=True, alignment=ft.Alignment(0, 0)),
             first_button(ft.Text("Read the terms", weight=ft.FontWeight.BOLD, color=INK, size=16), lambda ev: show_terms_screen())],
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH))

    TERMS = [
        ("Purpose",
         "This application is provided as a general tool to keep track of your money and your savings groups, and to help staff of any organization in Nigeria estimate their housing upfront payments and salary breakdowns, based on figures you enter yourself."),
        ("Accuracy",
         "The salary and housing tools are for Nigeria only. Their calculations, including PAYE tax estimates, are based on the Nigeria Tax Act 2025 as understood at the time of writing and are for guidance only. Verify against your organization's official payroll policy and current tax law. Official sources: Nigeria Revenue Service (www.nrs.gov.ng) for PAYE and the Nigeria Tax Act 2025; National Pension Commission (www.pencom.gov.ng) for pension; Federal Mortgage Bank of Nigeria (www.fmbn.gov.ng) for the National Housing Fund."),
        ("Not a government app",
         f"{APP_NAME} is an independent app. It is not affiliated with, endorsed by, or representing the Nigerian government or any government agency."),
        ("Disclaimer",
         "The developer is not responsible for any financial or tax decisions made based on these calculations. Please consult your HR department or a tax professional for official confirmation."),
        ("Live savings groups",
         "When you make a savings group live, everybody who has its link can follow it. Put nothing in it that is offensive, unlawful or meant to cheat somebody. The app only keeps the records of a group: it does not hold or move money, and it cannot check whether a payment or a bank account is right. Members can report a group in its options, and we can take such a group off the internet."),
        ("Privacy",
         "Your salary figures, transactions, savings groups and other entries are stored only on your device and are never sent to the developer. The one exception is a savings group that you make live yourself: it is kept online, locked, so that only people with its link can read it. When you choose a town for the weather, the town's place on the map goes to MET Norway, Norway's weather service, which sends the forecast. The app shows ads from Google AdMob; to serve and measure ads, Google may collect device information such as your advertising ID and approximate location, as described in Google's privacy policy (policies.google.com/privacy). You can reset or delete your advertising ID in your phone's Settings → Google → Ads."),
    ]

    def show_terms_screen():
        hint = ft.Row([ft.Icon(ft.Icons.ARROW_DOWNWARD_ROUNDED, size=16, color=GOLD), ft.Text("Scroll down to read all of it", size=13, color=GOLD)],
                      alignment=ft.MainAxisAlignment.CENTER, spacing=6, opacity=1)

        def on_terms_scroll(e):
            if hint.opacity and e.pixels >= e.max_scroll_extent - 15:
                hint.opacity = 0
                redraw()

        rows = []
        for heading, words in TERMS:
            rows += [ft.Text(heading, size=15, weight=ft.FontWeight.BOLD, color="white"), ft.Text(words, size=14, color="#EADFF6"), ft.Container(height=6)]
        first_page(ft.Column(
            [
                ft.Row([ft.Image(src="logo_small.jpg", width=52, height=52, fit=ft.BoxFit.COVER, border_radius=14),
                        ft.Column([ft.Text("Welcome to", size=14, color=SOFT_TEXT), ft.Text(f"{APP_NAME}", size=22, weight=ft.FontWeight.W_800, color="white")],
                                  spacing=0, tight=True, expand=True)], spacing=14),
                ft.Text("Terms and conditions", size=17, weight=ft.FontWeight.BOLD, color=GOLD),
                ft.Container(ft.ListView(rows, spacing=4, padding=ft.Padding(left=16, right=16, top=14, bottom=14), on_scroll=on_terms_scroll),
                             expand=True, border_radius=20, bgcolor=CARD_BG, clip_behavior=ft.ClipBehavior.ANTI_ALIAS),
                hint,
                first_button(ft.Text("I agree", weight=ft.FontWeight.BOLD, color=INK, size=16), close_terms),
                ft.Row([ft.TextButton(content=ft.Text("I don't agree", color="white", size=15), on_click=decline_terms)],
                       alignment=ft.MainAxisAlignment.CENTER),
            ],
            spacing=12, horizontal_alignment=ft.CrossAxisAlignment.STRETCH))

    # ==================================================================
    # NAME PROMPT
    # ==================================================================
    saved_name_state = {"value": "", "changed": None}  # "changed" is called after a new name is saved

    def open_name_dialog(e=None):
        first_time = not saved_name_state["value"]

        async def save_name(e):
            new_name = " ".join((name_field.value or "").split())
            saved_name_state["value"] = new_name
            await prefs.set("user_name", new_name)
            page.pop_dialog()
            if saved_name_state["changed"] is not None:
                saved_name_state["changed"]()
            redraw()

        name_field = NFTextField(
            value=saved_name_state["value"], hint_text="Your name", autofocus=True, bgcolor="#FFFFFF", border_color=PURPLE_TEXT,
            color=PURPLE_TEXT, text_style=ft.TextStyle(color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
            capitalization=ft.TextCapitalization.WORDS, max_length=30, on_submit=save_name,
        )
        name_field.on_change = with_length_warning(name_field, 30)
        show_dialog(ft.AlertDialog(
            scrollable=True, modal=True, bgcolor="#FFFFFF",
            title=ft.Text("Welcome!" if first_time else "Your name", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
            content=ft.Container(
                ft.Column([ft.Text("What should the app call you?", color=DARK_TEXT, size=14), name_field], tight=True, spacing=15),
                width=300),
            actions=[ft.TextButton("Not now" if first_time else "Cancel", on_click=lambda e: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT)),
                     ft.ElevatedButton("Save", on_click=save_name, style=ft.ButtonStyle(bgcolor="#2E8B57", color="white"))],
            actions_alignment=ft.MainAxisAlignment.END,
        ))

    def show_error_screen(ex):
        startup_error_page(page, ex)

    def tour_slides():
        home = countries.at_home()
        return [
            (ft.Icons.WAVING_HAND_ROUNDED, "#FFD54F", "Welcome",
             f"See where your salary goes, plan the month, run your {countries.circle() if countries.circle() != 'Circle' else 'savings group'} and keep track of who owes who. Your figures stay on your phone."),
            (ft.Icons.HOME_ROUNDED, "#FFD54F", "Home",
             "What is left this month, how fast the money is going, and how much you can safely spend each day. "
             f"Your to-dos, budgets, {countries.circle()} and savings goals are here too."),
            (ft.Icons.ADD_CIRCLE_ROUNDED, "#FFD54F", "The + button",
             "Tap it on any page to add what you spent or received: type the amount, tap a category, save. "
             "What you buy often can be one tap, with Quick Add shortcuts."),
            (ft.Icons.ACCOUNT_BALANCE_WALLET_ROUNDED, "#64B5F6", "Money",
             "Every entry, day by day. Tap one to change it. Charts show where the money went, and Budgets warn you before you spend too much."),
            (ft.Icons.GROUPS_ROUNDED, "#CE93D8", countries.circle(),
             ("" if home else countries.circle_words() + " ") + "Draw the order, and tick each member who pays. Tap “Go live” and send one link: all members see everything on their own phones, tell you when they have paid, and watch the draw with you."),
            (ft.Icons.LOCAL_FIRE_DEPARTMENT_ROUNDED, "#FFB74D", "Keep going",
             "Write your money down every day, and your streak grows. Every success adds a world to your own galaxy. " + ("" if ONLINE else "A widget shows it all on your phone's screen.")),
            (ft.Icons.GRID_VIEW_ROUNDED, "#81C784", "Tools",
             ("Your pay after tax, housing upfront, debts" if home else "Debts") + f", a petty cash book for your business, today's rates, Excel{'' if ONLINE else ' and PDF'} files, backup, app lock and more. “How to use the app” is there too, with simple steps for everything."),
        ]

    def show_tutorial_screen():
        at, TUTORIAL_SLIDES = {"n": 0}, tour_slides()
        tile_icon = ft.Icon(TUTORIAL_SLIDES[0][0], size=60)
        tile = ft.Container(tile_icon, width=112, height=112, border_radius=34, alignment=ft.Alignment(0, 0))
        title = ft.Text("", size=26, weight=ft.FontWeight.W_800, color="white", text_align=ft.TextAlign.CENTER)
        text = ft.Text("", size=16, color="#EADFF6", text_align=ft.TextAlign.CENTER)
        dots = ft.Row(alignment=ft.MainAxisAlignment.CENTER, spacing=8)
        next_text = ft.Text("", weight=ft.FontWeight.BOLD, color=INK, size=16)

        async def finish_tutorial(e=None):
            await prefs.set("tutorial_seen", True)
            await prefs.set("whats_new_seen", APP_VERSION)  # the tour already told you
            build_gen["stay_unlocked"] = build_gen["n"] > 0  # the tour was opened from Settings
            await check_name()

        def paint():
            icon, colour, heading, words = TUTORIAL_SLIDES[at["n"]]
            tile_icon.icon, tile_icon.color = icon, colour
            tile.bgcolor = ft.Colors.with_opacity(0.16, colour)
            title.value, text.value = heading, words
            last = at["n"] == len(TUTORIAL_SLIDES) - 1
            next_text.value = "Start" if last else "Next"
            back_btn.visible = at["n"] > 0
            skip_btn.visible = not last
            dots.controls = [ft.Container(width=22 if i == at["n"] else 9, height=9, border_radius=5,
                                          bgcolor=GOLD if i == at["n"] else ft.Colors.with_opacity(0.3, ft.Colors.WHITE)) for i in range(len(TUTORIAL_SLIDES))]

        async def go_next(e):
            if at["n"] == len(TUTORIAL_SLIDES) - 1:
                await finish_tutorial()
                return
            at["n"] += 1
            paint()
            redraw()

        def go_back(e):
            at["n"] = max(0, at["n"] - 1)
            paint()
            redraw()

        back_btn = ft.TextButton(content=ft.Text("Back", color="white", size=15), on_click=go_back)
        skip_btn = ft.TextButton(content=ft.Text("Skip", color="white", size=15), on_click=finish_tutorial)
        paint()
        first_page(ft.Column([
            ft.Container(ft.Column([ft.Row([tile], alignment=ft.MainAxisAlignment.CENTER), title, text], spacing=20, tight=True,
                                   horizontal_alignment=ft.CrossAxisAlignment.STRETCH), expand=True, alignment=ft.Alignment(0, 0)),
            dots,
            first_button(next_text, go_next),
            ft.Row([back_btn, ft.Container(expand=True), skip_btn], height=48),
        ], spacing=16, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
            on_back=(lambda: go_back(None) if at["n"] else finish_tutorial()) if build_gen["n"] else None)

    # ==================================================================
    # WHERE ARE YOU? The country decides which money sign the amounts carry (countries.py)
    # ==================================================================
    def show_country_screen(guess, done, why, back=None, code=""):
        """guess: the country that is chosen when the page opens ("" for none), code: the money you use when it isn't
        the money of that country. done() comes after the choice is saved."""
        now = {"country": guess if guess in countries.COUNTRIES else "", "code": "", "list": "country", "rest": []}
        if now["country"] and code != countries.COUNTRIES[now["country"]][1]:
            now["code"] = code
        title = ft.Text("", size=26, weight=ft.FontWeight.W_800, color="white")
        about = ft.Text("", size=14, color="#EADFF6")
        go_text = ft.Text("", weight=ft.FontWeight.BOLD, color=INK, size=16)
        other = ft.Text("", color="white", size=15)
        rows = ft.ListView([], expand=True, spacing=2, padding=ft.Padding(left=8, right=8, top=8, bottom=8), scroll_interval=100)

        def currency():
            return now["code"] or (countries.COUNTRIES[now["country"]][1] if now["country"] else "")

        def chosen():
            return now["country"] if now["list"] == "country" else currency()

        def dress(row):
            on = row.data == chosen()
            row.bgcolor = ft.Colors.with_opacity(0.16, GOLD) if on else ft.Colors.TRANSPARENT
            row.border = ft.Border.all(1.5, GOLD if on else ft.Colors.TRANSPARENT)

        def one(key):
            if now["list"] == "country":
                name, code = countries.COUNTRIES[key]
                lead, below = countries.flag(key), countries.CURRENCIES[code][0]
            else:
                name, code, lead, below = countries.CURRENCIES[key][0], key, "", key
            texts = [ft.Text(name[:1].upper() + name[1:], size=15, color="white", weight=ft.FontWeight.BOLD), ft.Text(below[:1].upper() + below[1:], size=12, color=SOFT_TEXT)]
            row = ft.Container(ft.Row([*([ft.Text(lead, size=24)] if lead else []), ft.Column(texts, spacing=0, tight=True, expand=True),
                                       ft.Text(countries.CURRENCIES[code][1], size=16, color=GOLD, weight=ft.FontWeight.BOLD)], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                               data=key, on_click=pick, ink=True, border_radius=14, padding=ft.Padding(left=10, right=12, top=7, bottom=7))
            dress(row)
            return row

        def fill(words=""):
            """The likely ones first, then all others from A to Z. (A long list comes in parts, so it opens at once.)"""
            country_list = now["list"] == "country"
            keys = countries.find_countries(words) if country_list else countries.find_currencies(words)
            if not words.strip():
                first = [k for k in ((guess, now["country"], *countries.NEAR) if country_list else (currency(), *countries.COMMON)) if k]
                first = list(dict.fromkeys(first))
                keys = first + [k for k in keys if k not in first]
            else:  # you typed until only one begins like that: that is the one
                names = {k: countries.plain(countries.COUNTRIES[k][0] if country_list else countries.CURRENCIES[k][0]) for k in keys}
                begins = [k for k in keys if names[k].startswith(countries.plain(words))]
                if len(begins) == 1 or len(keys) == 1:
                    choose((begins or keys)[0])
            now["rest"] = keys[40:]
            rows.controls = [one(k) for k in keys[:40]] or [ft.Container(ft.Text("Nothing with this name. Try the English name.", size=14, color=SOFT_TEXT, text_align=ft.TextAlign.CENTER), padding=20)]

        def more(e):
            if now["rest"] and e.pixels > e.max_scroll_extent - 700:
                rows.controls += [one(k) for k in now["rest"][:40]]
                now["rest"] = now["rest"][40:]
                redraw()

        def paint():
            sign = countries.CURRENCIES[currency()][1] if currency() else ""
            country_list = now["list"] == "country"
            title.value = "Where are you?" if country_list else "Which money?"
            about.value = why if country_list else f"The sign for all amounts in the app. Your country stays {countries.COUNTRIES[now['country']][0]}."
            go_text.value = f"Continue with {sign}" if sign else "Choose your country"
            other.value = "I use another currency" if country_list else "Back to the countries"
            other_button.visible = bool(now["country"])
            search.hint_text = "Search a country" if country_list else "Search a currency"

        def choose(key):
            if now["list"] == "country":
                if key != now["country"]:
                    now.update(country=key, code="")
            else:
                now["code"] = "" if key == countries.COUNTRIES[now["country"]][1] else key

        def pick(e):
            if now["list"] == "country":
                now["code"] = ""
            choose(e.control.data)
            for row in rows.controls:
                dress(row)
            paint()
            redraw()

        def look(e):
            fill(search.value or "")
            paint()
            redraw()

        def swap_lists(e):
            now["list"] = "currency" if now["list"] == "country" else "country"
            search.value = ""
            fill()
            paint()
            redraw()

        async def go(e):
            if not now["country"]:
                return
            await prefs.set("country", now["country"])
            await prefs.set("currency", now["code"])
            countries.choose(now["country"], now["code"])
            await done()

        async def cancel(e=None):
            await back()

        def phone_back():
            return swap_lists(None) if now["list"] == "currency" else cancel()

        search = page_field(prefix_icon=ft.Icon(ft.Icons.SEARCH_ROUNDED, size=20, color="#A99BBE"), on_change=look, max_length=40)
        other_button = ft.TextButton(content=other, on_click=swap_lists)
        rows.on_scroll = more
        fill()
        paint()
        first_page(ft.Column([
            title, about, search,
            ft.Container(rows, expand=True, border_radius=20, bgcolor=CARD_BG, clip_behavior=ft.ClipBehavior.ANTI_ALIAS),
            first_button(go_text, go),
            ft.Row([*([ft.TextButton(content=ft.Text("Cancel", color="white", size=15), on_click=cancel)] if back else []), ft.Container(expand=True), other_button], height=44),
        ], spacing=12, horizontal_alignment=ft.CrossAxisAlignment.STRETCH), on_back=phone_back if back else None)

    async def country_known(tutorial_seen):
        """Has the app asked where you are? (Who used the app before version 2.1 keeps ₦ without a question, unless the
        phone is in another country.) False: the question is on the screen now."""
        saved = await prefs.get("country")
        if saved:
            countries.choose(saved, await prefs.get("currency"))
            return True
        guess = phone_country()
        if tutorial_seen and guess in ("", countries.HOME):
            countries.choose(countries.HOME)
            await prefs.set("country", countries.HOME)
            return True
        show_country_screen(guess, check_name, "New: amounts can carry the money sign of your country, not only ₦. Your records stay as they are." if tutorial_seen
                            else "Amounts in the app then carry the money sign of your country.")
        return False

    async def check_name():
        try:
            try:
                tutorial_seen = await prefs.get("tutorial_seen")
            except Exception:
                tutorial_seen = False

            if not await country_known(tutorial_seen):
                return

            if not tutorial_seen:
                show_tutorial_screen()
                return

            saved_name_state["value"] = str(await prefs.get("user_name") or "").strip()
            await build_main_app()
            if not saved_name_state["value"] and not await prefs.get("name_asked"):
                await prefs.set("name_asked", "1")
                open_name_dialog()
                redraw()
        except Exception as ex:
            show_error_screen(ex)

    # ==================================================================
    # SHARED UI HELPER
    # ==================================================================
    def field_with_caption(caption_text, field, on_white=False):
        # Soft gold on the dark cards (the old red was hard to read); dark purple inside white pop-ups.
        return ft.Column(
            [
                ft.Text(caption_text, color=PURPLE_TEXT if on_white else CAPTION_GOLD, weight=ft.FontWeight.BOLD, size=12),
                field,
            ],
            spacing=2 if on_white else 5,
            horizontal_alignment=ft.CrossAxisAlignment.START if on_white else ft.CrossAxisAlignment.STRETCH,
            tight=True,
        )

    # ==================================================================
    # MAIN APP (Housing Upfront tab + Salary Management tab)
    # ==================================================================
    build_gen = {"n": 0, "stay_unlocked": False, "covered": False, "then": ""}  # covered: a page from before the app is on top of it

    def stop_timers():
        build_gen["n"] += 1

    _RUNNING["stop"] = stop_timers

    async def build_main_app():
        # "Replay Tutorial" rebuilds the app. Stop the old animation loops and drop the old
        # sound players so they don't pile up and slow the phone down.
        build_gen["n"] += 1
        build_gen["covered"] = False
        my_gen = build_gen["n"]
        if await prefs.get("country"):  # after a restore it can be another one
            countries.choose(await prefs.get("country"), await prefs.get("currency"))
        try:
            page.services.clear()
        except Exception:
            pass
        # The music and the sounds of the Ajo draw and of the game (made for this app). They are loaded when a draw or a
        # game is near; loading them each time the app opened only made it slower.
        draw_sound = {"on": True, "music_playing": False, "music": "draw_music"}
        sounds = {}

        def load_draw_sounds(these=(("draw_music", 0.42), ("draw_final", 0.75), ("draw_count", 0.9), ("draw_spin_a", 0.85), ("draw_spin_b", 0.85), ("draw_spin_c", 0.85),
                                    ("draw_hit_a", 1), ("draw_hit_b", 0.95), ("draw_place", 0.8))):
            for name, volume in these:
                if name not in sounds:
                    mode = fta_audio.ReleaseMode.LOOP if name in ("draw_music", "storm_music") else fta_audio.ReleaseMode.STOP  # STOP: ready to be played again at once
                    sounds[name] = fta_audio.Audio(src=f"{name}.{'m4a' if ONLINE else 'ogg'}", autoplay=False, volume=volume, release_mode=mode)

        def play_sound(name, wait=0.0, start=0.0):
            """wait: seconds until it begins; start: seconds of it that are left out."""
            async def play():
                try:
                    if name not in sounds:
                        load_draw_sounds()
                    if wait > 0:
                        await asyncio.sleep(wait)
                    await sounds[name].play(ft.Duration(milliseconds=round(start * 1000)))
                except Exception:
                    pass
            if draw_sound["on"]:
                asyncio.create_task(play())

        # ---- Settings: "Motion effects" and "Vibrate on tap" (both on by default) ----
        async def _load_flag(key, default=True):
            try:
                val = await prefs.get(key)
            except Exception:
                return default
            if val is None or val == "":
                return default
            return str(val).lower() in ("1", "true", "on", "yes")

        # On, unless you switch it off. (It was off at first, because it made small phones slow. Since the stars move
        # in whole layers that is over, except on phones with little memory: there you switch it on yourself.)
        # begun: Home comes first, then the sky begins to move (begin_to_move); still: see look_at_phone_animations
        motion = {"wanted": await _load_flag("motion_effects", default=not weak_phone()), "still": False, "begun": False, "drawn": False, "on": False}

        async def _load_choice(key, choices):
            """A saved number, if it is still one of the choices."""
            try:
                value = int(await prefs.get(key) or "")
                return value if value in choices else None
            except Exception:
                return None

        # The balance on Home that comes in number by number (moving_amount.py). every: the seconds you chose on
        # the regulator, None until then: it follows "Motion effects", which small phones do better without.
        balance = {"every": await _load_choice("balance_every", moving_amount.EVERY), "speed": await _load_choice("balance_speed", range(len(moving_amount.SPEEDS)))}
        if balance["speed"] is None:
            balance["speed"] = moving_amount.USUAL_SPEED

        def balance_every():
            return balance["every"] if balance["every"] is not None else (5 if motion["wanted"] else 0)

        haptic = {"on": await _load_flag("vibrate_on_tap")}
        haptics = ft.HapticFeedback()
        page.services.append(haptics)
        haptic_busy = {"value": False}

        async def _buzz():
            if haptic_busy["value"]:
                return
            haptic_busy["value"] = True
            try:
                if await asyncio.to_thread(native_vibrate):
                    return
                await asyncio.wait_for(haptics.vibrate(), timeout=1.5)
            except Exception:
                pass
            finally:
                haptic_busy["value"] = False

        def _on_any_tap():
            if haptic["on"] and build_gen["n"] == my_gen:
                asyncio.create_task(_buzz())

        _TAP_HOOK["fn"] = _on_any_tap
        settings_actions = {}

        async def start_draw_music(name=None):
            """name: another piece, from its beginning. Without it: go on with the one that was playing."""
            if name is not None and name != draw_sound["music"]:
                await stop_draw_music()
            fresh = name is not None
            draw_sound["music"] = name or draw_sound["music"]
            if draw_sound["on"] and not draw_sound["music_playing"]:
                try:
                    if draw_sound["music"] not in sounds:
                        load_draw_sounds()
                    draw_sound["music_playing"] = True
                    music = sounds[draw_sound["music"]]
                    await (music.play() if fresh else music.resume())
                except Exception:
                    pass

        async def stop_draw_music():
            if draw_sound["music_playing"]:
                draw_sound["music_playing"] = False
                try:
                    await sounds[draw_sound["music"]].pause()
                except Exception:
                    pass

        try:
            saved_theme = await prefs.get("theme_override")
        except Exception:
            saved_theme = None

        is_dark_mode = saved_theme != "light"  # the night galaxy, unless you chose the bright look

        wave_hand = ft.Container(
            content=ft.Text("🥰", size=17),
            rotate=0,
            animate_rotation=ft.Animation(300, ft.AnimationCurve.EASE_IN_OUT),
        )

        # Background animations only run while the app is on screen. Before, they kept
        # redrawing the whole page several times a second even when the app was in the
        # background, draining battery and piling up redraws (a likely cause of the
        # blank screen after returning to the app).
        app_active = {"value": True}
        page_now = {"name": "Home", "day": datetime.date.today()}  # the page on screen (see "PAGES, TOP BAR AND BOTTOM BAR")

        def _refresh(*controls):
            for c in controls:
                try:
                    c.update()
                except Exception:
                    pass

        async def animate_wave_loop():
            try:
                while build_gen["n"] == my_gen:
                    if not app_active["value"] or not motion["on"] or page_now["name"] != "Home" or sky_only["on"]:
                        await asyncio.sleep(1.0)  # resting while the app is in the background, or it can't be seen
                        continue
                    for angle, pause in ((0.35, 0.3), (-0.35, 0.3), (0.35, 0.3), (0, 6)):
                        wave_hand.rotate = angle
                        _refresh(wave_hand)
                        await asyncio.sleep(pause)
            except Exception:
                pass

        dark_mode_state = {"value": is_dark_mode}
        ui_theme["dark"] = is_dark_mode

        def use_phone_theme():
            """Date and time pickers, and the phone's own bars, follow the look of the app."""
            page.theme_mode = ft.ThemeMode.DARK if dark_mode_state["value"] else ft.ThemeMode.LIGHT
            page.theme = page.dark_theme = phone_look("#020108" if dark_mode_state["value"] else "#160726")

        use_phone_theme()

        # -------------------- THE GALAXY --------------------
        # The sky is a painted picture. With animations on it comes alive: the galaxy slowly turns and
        # breathes, two layers of stars float up along the Milky Way, sparkles light up here and there,
        # and shooting stars pass by. Before, each of 40 stars faded by itself, and a phone paints
        # everything that fades separately: every picture of the screen cost it several times the work,
        # and scrolling stuttered. Now nothing fades: a whole layer of stars is one drawing that moves
        # in one piece, and the phone makes the moves without asking Python.
        galaxy_now = {"anim": None}  # only the newest galaxy keeps moving
        sky_only = {"on": False, "turn": 0, "advert_gone": False, "sky": None, "size": None, "game": False}  # is the screen clear? See clear_screen() and play_storm()
        STAR_COLOURS = ["#FFFFFF", "#9CC4FF", "#FFFFFF", "#FFD08A", "#8DF0FF", "#FF9AD5"]
        SPARKLES = ("sparkle.png", "sparkle_cyan.png", "sparkle_pink.png", "sparkle.png", "sparkle_gold.png")
        SHOOTERS = ("shooting_star.png", "shooting_star_cyan.png", "shooting_star_pink.png")
        SHOOTER_W, SHOOTER_H, SPARKLE, NOVA = 270, 25, 62, 230

        def star_layer(tile_w, tile_h, count, sizes, seconds, room):
            """Stars that float up and to the right. Their pattern repeats, so after one round the
            layer starts again without anybody seeing it."""
            def apart(p, q):
                dx, dy = abs(p[0] - q[0]), abs(p[1] - q[1])
                return math.hypot(min(dx, tile_w - dx), min(dy, tile_h - dy))

            stars = []
            for _ in range(count):  # the best of ten places, so that they don't huddle together
                tries = [(random.uniform(0, tile_w), random.uniform(0, tile_h)) for _ in range(10)]
                stars.append(max(tries, key=lambda p: min((apart(p, q) for q in stars), default=0)))
            wide, high = room + tile_w, room + tile_h
            looks = {}
            for n, (x, y) in enumerate(stars):
                spots = looks.setdefault((sizes[n % len(sizes)], STAR_COLOURS[n % len(STAR_COLOURS)]), [])
                spots += [(round(x + i * tile_w, 1), round(y + j * tile_h, 1))
                          for i in range(math.ceil(wide / tile_w)) for j in range(math.ceil(high / tile_h))]

            def dots(spots, size, colour):
                return cv.Points(points=spots, point_mode=cv.PointMode.POINTS,
                                 paint=ft.Paint(color=colour, stroke_width=size, stroke_cap=ft.StrokeCap.ROUND))

            drawing = []
            for (size, colour), spots in looks.items():
                if size >= 4:  # the nearer stars have a soft glow
                    drawing.append(dots(spots, size * 3.2, ft.Colors.with_opacity(0.10, colour)))
                    drawing.append(dots(spots, size * 1.9, ft.Colors.with_opacity(0.22, colour)))
                drawing.append(dots(spots, size, ft.Colors.with_opacity(0.95 if size >= 4 else 0.75, colour)))
            box = ft.Container(ft.Screenshot(cv.Canvas(drawing, width=wide, height=high)), width=wide, height=high,
                               left=-tile_w, top=0, offset=ft.Offset(0, 0), animate_offset=ft.Animation(1))
            return {"box": box, "end": ft.Offset(tile_w / wide, -tile_h / high), "seconds": seconds, "until": 0.0}

        def paint_background():
            """The picture behind everything, for the look that is on now."""
            galaxy_now["anim"] = None  # the old one stops moving
            if not dark_mode_state["value"] and not sky_only["game"]:
                background_layer.bgcolor = sky_only["size"] = None
                background_layer.content = build_light_background()
                return
            background_layer.bgcolor = "#020108"
            wide, high = sky_only["size"] = float(page.width or 412), float(page.height or 900)
            picture = ft.Image(src="night_sky.jpg", fit=ft.BoxFit.COVER)
            worlds = my.sky_layer(wide, high, sky_only["on"], motion["on"])  # the ones you discovered, far away between the stars
            sky = ft.Container(content=ft.Stack([ft.Container(picture, left=0, top=0, right=0, bottom=0), worlds]) if worlds else picture, left=0, top=0, right=0, bottom=0,
                               scale=1.0 if sky_only["on"] else 1.1, rotate=0, animate_scale=ft.Animation(26000, ft.AnimationCurve.EASE_IN_OUT),
                               animate_rotation=ft.Animation(26000, ft.AnimationCurve.EASE_IN_OUT))
            sky_only["sky"] = sky
            if not motion["on"]:
                background_layer.content = ft.Stack([sky])
                return
            room = max(wide, high, 700)
            layers = [star_layer(460, 990, 28, [2.4, 3.2], 88, room), star_layer(540, 1160, 15, [4.5, 5.5, 4.5, 6.5], 54, room)]
            sparkles = [ft.Container(ft.Image(src=SPARKLES[n % len(SPARKLES)], width=SPARKLE, height=SPARKLE), width=SPARKLE, height=SPARKLE, left=0, top=0, scale=0,
                                     animate_scale=ft.Animation(420, ft.AnimationCurve.EASE_OUT)) for n in range(10)]
            sparkle_box = ft.Stack(sparkles, left=0, top=0, right=0, bottom=0)
            nova = ft.Container(ft.Image(src="nova.png", width=NOVA, height=NOVA), width=NOVA, height=NOVA, left=0, top=0, scale=0, animate_scale=ft.Animation(1))
            shooters = [ft.Container(ft.Image(src=src, width=SHOOTER_W, height=SHOOTER_H), width=SHOOTER_W, height=SHOOTER_H,
                                     rotate=-0.5, left=-2 * SHOOTER_W, top=0, animate_position=ft.Animation(1)) for src in SHOOTERS]
            # A page of its own for the moving things: the rest of the screen isn't painted again with them.
            background_layer.content = ft.Screenshot(ft.Stack([sky] + [d["box"] for d in layers] + [nova, sparkle_box] + shooters))
            anim = galaxy_now["anim"] = {"sky": sky, "layers": layers, "sparkles": sparkles, "sparkle_box": sparkle_box, "nova": nova,
                                         "shooters": shooters, "size": (wide, high), "turn_at": 0.0}
            asyncio.create_task(move_galaxy(anim))

        async def float_on(layer):
            box = layer["box"]
            layer["until"] = time.monotonic() + layer["seconds"] + 0.2
            box.animate_offset, box.offset = ft.Animation(1), ft.Offset(0, 0)  # back to the start, in one step
            _refresh(box)
            await asyncio.sleep(0.12)
            box.animate_offset, box.offset = ft.Animation(int(layer["seconds"] * 1000), ft.AnimationCurve.LINEAR), layer["end"]
            _refresh(box)

        async def shooting_star(anim, shooter, delay):
            """Crosses the whole screen, from beyond the right edge to beyond the left one."""
            await asyncio.sleep(delay)
            wide, high = anim["size"]
            top = random.uniform(-0.3, 0.45) * high
            shooter.animate_position, shooter.left, shooter.top = ft.Animation(1), wide + 40, top
            _refresh(shooter)
            await asyncio.sleep(0.15)
            if galaxy_now["anim"] is not anim:
                return
            way = wide + SHOOTER_W + 100
            shooter.animate_position = ft.Animation(1050, ft.AnimationCurve.EASE_IN)
            shooter.left, shooter.top = wide + 40 - way, top + way * 0.546
            _refresh(shooter)

        async def star_flash(anim):
            """A star far away explodes: it lights up in a moment and slowly goes out."""
            wide, high = anim["size"]
            nova = anim["nova"]
            nova.left, nova.top = random.uniform(-NOVA / 3, wide - NOVA * 0.6), random.uniform(-NOVA / 4, high * 0.75)
            nova.rotate = random.uniform(0, 0.7)
            nova.animate_scale, nova.scale = ft.Animation(300, ft.AnimationCurve.EASE_OUT), random.uniform(0.8, 1.25)
            _refresh(nova)
            await asyncio.sleep(0.42)
            nova.animate_scale, nova.scale = ft.Animation(1300, ft.AnimationCurve.EASE_IN_OUT), 0
            _refresh(nova)

        async def move_galaxy(anim):
            """Starts the next move of each part. The phone does the moving, so this has little to do."""
            wide, high = anim["size"]
            shoot_at, flash_at = time.monotonic() + 1.5, time.monotonic() + 3.5
            sky = anim["sky"]
            try:
                while galaxy_now["anim"] is anim and build_gen["n"] == my_gen:
                    if not app_active["value"] or not motion["on"]:
                        await asyncio.sleep(1.0)  # resting while the app is out of sight
                        continue
                    if sky_only["game"]:  # only the stars move on: what flies by and lights up would look like a part of the game
                        for layer in anim["layers"]:
                            if time.monotonic() >= layer["until"]:
                                await float_on(layer)
                        await asyncio.sleep(1.1)
                        continue
                    now = time.monotonic()
                    for layer in anim["layers"]:
                        if now >= layer["until"]:
                            await float_on(layer)
                    for s in anim["sparkles"]:
                        if s.data == "lit":
                            s.scale, s.data = 0, None
                        elif random.random() < 0.6:  # gone: it lights up again somewhere else
                            s.left, s.top = random.uniform(-16, wide - 46), random.uniform(0, high * 0.86)
                            s.scale, s.data = random.uniform(0.5, 1.3), "lit"
                    _refresh(anim["sparkle_box"])
                    if now >= anim["turn_at"] and not sky_only["on"]:  # the whole galaxy slowly turns and breathes
                        sky.animate_scale, sky.animate_rotation = ft.Animation(26000, ft.AnimationCurve.EASE_IN_OUT), ft.Animation(26000, ft.AnimationCurve.EASE_IN_OUT)
                        sky.scale = 1.1 if sky.scale > 1.12 else 1.16
                        sky.rotate = -0.035 if (sky.rotate or 0) >= 0 else 0.035
                        anim["turn_at"] = now + 26
                        _refresh(sky)
                    if now >= shoot_at:  # one, two or sometimes three shooting stars, a moment apart
                        for i, shooter in enumerate(anim["shooters"][:random.choice([1, 1, 2, 2, 3])]):
                            asyncio.create_task(shooting_star(anim, shooter, i * random.uniform(0.25, 0.7)))
                        shoot_at = now + random.uniform(4, 8)
                    if now >= flash_at:
                        asyncio.create_task(star_flash(anim))
                        flash_at = now + random.uniform(6, 11)
                    await asyncio.sleep(1.1)
            except Exception:
                pass

        def build_light_background():
            # The picture with the shield glows at the top and fades into deep purple lower down, so it never
            # cuts through the cards and text.
            return ft.Stack(
                controls=[
                    ft.Image(src="background.jpg", fit=ft.BoxFit.COVER, left=0, top=0, right=0, bottom=0),
                    ft.Container(
                        left=0, top=0, right=0, bottom=0,
                        gradient=ft.LinearGradient(
                            begin=ft.Alignment(0, -1), end=ft.Alignment(0, 1),
                            colors=[ft.Colors.with_opacity(0.25, "#2A0845"), ft.Colors.with_opacity(0.80, "#2A0845"),
                                    ft.Colors.with_opacity(0.92, "#2A0845")],
                            stops=[0.0, 0.24, 1.0],
                        ),
                    ),
                ],
            )

        async def toggle_dark_mode(e=None):
            dark = dark_mode_state["value"] = ui_theme["dark"] = not dark_mode_state["value"]
            paint_background()
            paint_cards()
            use_phone_theme()
            await prefs.set("theme_override", "dark" if dark else "light")
            paint_top_bar()
            place_bottom()
            await refresh_open_page()

        # The purple "h" (same picture as the app icon), cropped to a rounded square, on a gold one.
        logo_container = ft.Container(
            content=ft.Image(src="logo_small.jpg", width=40, height=40, fit=ft.BoxFit.COVER, border_radius=11),
            scale=1.0,
            rotate=0,
            animate_scale=ft.Animation(3300, ft.AnimationCurve.EASE_IN_OUT),
            animate_rotation=ft.Animation(18000, ft.AnimationCurve.LINEAR),
        )

        logo_backing_square = ft.Container(
            width=40,
            height=40,
            bgcolor=GOLD,
            border_radius=11,
            rotate=0,
            animate_rotation=ft.Animation(18000, ft.AnimationCurve.LINEAR),
        )

        logo_stack = ft.Stack(
            controls=[logo_backing_square, logo_container],
            width=40,
            height=40,
        )

        # On a page of its own, so the rest of the screen isn't painted again when it turns.
        logo_wrapper = ft.Container(content=ft.Screenshot(logo_stack))

        async def animate_logo_pulse_loop():
            try:
                while build_gen["n"] == my_gen:
                    if not app_active["value"] or not motion["on"] or page_now["name"] != "Home" or sky_only["on"]:  # (only Home shows it)
                        await asyncio.sleep(1.0)
                        continue
                    logo_container.scale = 1.08
                    _refresh(logo_container)
                    await asyncio.sleep(3.3)
                    logo_container.scale = 1.0
                    _refresh(logo_container)
                    await asyncio.sleep(3.3)
            except Exception:
                pass

        async def animate_logo_spin_loop():
            square_angle = 0.0
            full_turn = 6.28318530718
            try:
                while build_gen["n"] == my_gen:
                    if not app_active["value"] or not motion["on"] or page_now["name"] != "Home" or sky_only["on"]:
                        await asyncio.sleep(1.0)
                        continue
                    square_angle -= full_turn
                    logo_backing_square.rotate = square_angle
                    _refresh(logo_backing_square)
                    await asyncio.sleep(18.0)
            except Exception:
                pass

        async def load_saved(key, default=""):
            try:
                val = await prefs.get(key)
                return val if val else default
            except Exception:
                return default

        naira = countries.exact  # ₦9,300 or ₦9,326.88. (The name is from the time when the app only knew the naira.)
        SIGN, CODE = countries.money().sign, countries.money().code

        def nigerian(write):
            """The PAYE and housing tools follow Nigerian law: they count in ₦, whatever money you chose."""
            def go(*args):
                with countries.using("NGN"):
                    return write(*args)
            return go
        ngn, ngn_full = nigerian(countries.exact), nigerian(countries.write)

        def money_of(group):
            """naira() and fmt_money() for one Ajo group. A group file can come from another country."""
            code = (group or {}).get("currency")
            if not code or code == countries.money().code:
                return naira, fmt_money

            def there(write):
                def go(*args):
                    with countries.using(code):
                        return write(*args)
                return go
            return there(naira), there(fmt_money)

        # -------------------- HOUSING UPFRONT PAGE --------------------
        def saved_box(key, value, limit, after=None, **kwargs):
            """A text box that remembers what was typed, and brings the result up to date as you type."""
            box = page_field(value=value, max_length=limit, **kwargs)
            run = {"n": 0}

            async def changed(e):
                await prefs.set(key, box.value)
                if after is not None:
                    run["n"] += 1
                    mine = run["n"]
                    await asyncio.sleep(0.35)  # wait for a pause in the typing
                    if mine == run["n"]:
                        after()
                        redraw()
            box.on_change = with_length_warning(box, limit, changed)
            return box

        def result_line(label, value, colour="white"):
            return ft.Row([ft.Text(label, color=SOFT_TEXT, size=14, expand=True), ft.Text(value, color=colour, size=15, weight=ft.FontWeight.BOLD)])

        def side_by_side(*items):
            return ft.Row([ft.Container(i, expand=True) for i in items], spacing=10, vertical_alignment=ft.CrossAxisAlignment.END)

        NUMBER_BOX = dict(keyboard_type=ft.KeyboardType.NUMBER)
        housing_now = {}  # the last result, for sharing
        housing_result = ft.Column([], spacing=8, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

        def show_housing():
            housing_now.clear()
            try:
                salary = to_number(salary_input.value)
                increment_pct = to_number(increment_input.value)
                rate_pct = to_number(rate_input.value)
            except ValueError:
                housing_result.controls = [ft.Text("Check the figures: use numbers only.", color=MONEY_RED, size=14)]
                return
            increment_name = (increment_label_input.value or "").strip() or "Increment"
            increment_amount = salary * (increment_pct / 100.0)
            new_basic = salary + increment_amount
            annual_salary = new_basic * 12.0
            upfront = annual_salary * (rate_pct / 100.0)
            lines = [
                ("That is, every month", ngn(upfront / 12.0)), ("New basic salary", ngn(new_basic)),
                (increment_name, "+" + ngn(increment_amount)), ("Basic salary for a year", ngn(annual_salary)), ("Upfront rate", f"{rate_pct:g}%")]
            if salary > 0:
                housing_now.update({"upfront": upfront, "lines": lines})
            # (the card keeps the same height with or without figures, so the boxes below never jump)
            housing_result.controls = [
                ft.Text("Your housing upfront" if salary > 0 else "Type your basic salary below", color=SOFT_TEXT, size=13),
                ft.Text(ngn(upfront), color="white", size=36, weight=ft.FontWeight.W_800, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                ft.Divider(height=1, color=LINE),
            ] + [result_line(a, b, MONEY_GREEN if i == 0 else "white") for i, (a, b) in enumerate(lines)]

        async def calculate_housing(e):
            show_housing()
            redraw()
            await to_page_top()

        def share_housing(e):
            if not housing_now:
                snack("Type your basic salary first.")
                return
            org = (org_input.value or "").strip()
            lines = housing_now["lines"]
            kids = [brand_header("Housing upfront"), *([ft.Text(org, color="white", size=16, weight=ft.FontWeight.BOLD)] if org else []),
                    ft.Container(ft.Column([ft.Text("Housing upfront", color=SOFT_TEXT, size=12), ft.Text(ngn(housing_now["upfront"]), color=GOLD, size=28, weight=ft.FontWeight.BOLD)],
                                           spacing=2, tight=True), padding=12, border_radius=12, bgcolor=ft.Colors.with_opacity(0.14, ft.Colors.WHITE)),
                    *[share_line(a, b) for a, b in lines],
                    ft.Text(f"Estimate for guidance only. Made with the {APP_NAME} app.", color=SOFT_TEXT, size=10)]
            plain = [(f"{APP_NAME}", "brand"), ("Housing upfront", "sub"), ("", "gap")] + ([(org, "title"), ("", "gap")] if org else []) + \
                [(ngn_full(housing_now["upfront"], 0), "big"), ("", "gap")] + [(a, b, "text") for a, b in lines] + \
                [("", "gap"), (f"Estimate for guidance only. Made with the {APP_NAME} app.", "soft")]
            open_share_card("Share this estimate", share_card_shell(kids), "Housing_Upfront", share_text=f"My housing upfront estimate from {APP_NAME}", plain_lines=plain)

        salary_input = saved_box("last_salary", await load_saved("last_salary", ""), 15, show_housing, hint_text="e.g. 150000", **NUMBER_BOX)
        increment_label_input = saved_box("last_increment_label", await load_saved("last_increment_label", "Salary Increment"), 30, show_housing,
                                          capitalization=ft.TextCapitalization.WORDS)
        increment_input = saved_box("last_increment_pct", await load_saved("last_increment_pct", "0"), 6, show_housing, **NUMBER_BOX)
        rate_input = saved_box("last_rate_pct", await load_saved("last_rate_pct", "40"), 6, show_housing, **NUMBER_BOX)
        org_input = saved_box("last_org", await load_saved("last_org", ""), 40, hint_text="Optional", capitalization=ft.TextCapitalization.WORDS)

        housing_tab_content = ft.Column(
            [
                card(housing_result, padding=16, border_radius=20),
                card(ft.Column([
                    field_with_caption("Basic salary a month (₦)", salary_input),
                    side_by_side(field_with_caption("Increment (%)", increment_input), field_with_caption("Upfront rate (%)", rate_input)),
                    field_with_caption("Name of the increment, e.g. NJIC", increment_label_input),
                    field_with_caption("Company", org_input),
                    ft.ElevatedButton(content=ft.Text("Calculate", color="white", weight=ft.FontWeight.BOLD, size=15), on_click=calculate_housing,
                                      style=ft.ButtonStyle(bgcolor="#2E8B57", padding=ft.Padding(left=8, right=8, top=13, bottom=13))),
                    ft.OutlinedButton(content=ft.Row([ft.Icon(ft.Icons.IOS_SHARE_ROUNDED, color="white", size=16), ft.Text("Share as picture", color="white", weight=ft.FontWeight.BOLD)],
                                                     spacing=6, tight=True, alignment=ft.MainAxisAlignment.CENTER), on_click=share_housing,
                                      style=ft.ButtonStyle(side=ft.BorderSide(1, ft.Colors.with_opacity(0.4, ft.Colors.WHITE)))),
                ], spacing=14, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH), padding=16, border_radius=20),
                ft.Text("Some companies pay staff their housing allowance for the year in one go. This works out how much that is. "
                        "Confirm the rate with your HR.", color="#F1EAFB", size=12, text_align=ft.TextAlign.CENTER, style=ON_SKY),
            ],
            spacing=12, horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        )

        # -------------------- SALARY AND PAYE PAGE --------------------
        last_sm_result = {}
        sm_result = ft.Column([], spacing=8, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

        def show_payslip():
            """Works the payslip out from what is typed. Never leaves an old result on screen to be saved or shared."""
            last_sm_result.clear()
            try:
                r = logic.payslip(
                    to_number(sm_basic_input.value), to_number(sm_housing_input.value),
                    to_number(sm_transport_input.value), to_number(sm_other_input.value),
                    to_number(sm_rent_input.value),
                    pension_on=bool(sm_pension_switch.value), nhf_on=bool(sm_nhf_switch.value))
            except ValueError:
                sm_result.controls = [ft.Text("Check the figures: use numbers only.", color=MONEY_RED, size=14)]
                return
            typed = r["gross_monthly"] > 0
            if typed:
                last_sm_result.update(r)
            no_tax = 0 < r["gross_monthly"] <= logic.MINIMUM_WAGE_MONTHLY
            # (the card keeps the same height with or without figures, so the boxes below never jump)
            sm_result.controls = [
                ft.Text("Your take-home pay a month" if typed else "Type your pay below", color=SOFT_TEXT, size=13),
                ft.Text(ngn(round(r["net_monthly"], 2)), color="white", size=36, weight=ft.FontWeight.W_800, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                ft.Divider(height=1, color=LINE),
                result_line("Gross pay", ngn(round(r["gross_monthly"], 2)), MONEY_GREEN),
                result_line("Pension (8%)", ngn(-round(r["pension_monthly"], 2)) if r["pension_on"] else "off", MONEY_RED if r["pension_on"] else SOFT_TEXT),
                result_line("NHF (2.5%)", ngn(-round(r["nhf_monthly"], 2)) if r["nhf_on"] else "off", MONEY_RED if r["nhf_on"] else SOFT_TEXT),
                result_line("PAYE tax (none up to ₦70,000 a month)" if no_tax else "PAYE tax", ngn(-round(r["paye_monthly"], 2)), MONEY_GREEN if no_tax else MONEY_RED),
            ]
            buttons = [(ft.Icons.SAVE_ROUNDED, "Save", sm_on_save_click), (ft.Icons.HISTORY_ROUNDED, "Saved", sm_show_history), (ft.Icons.IOS_SHARE_ROUNDED, "Share", sm_on_share_click)]
            sm_result.controls.append(ft.Row([ft.OutlinedButton(
                content=ft.Row([ft.Icon(icon, color="white", size=16), ft.Text(text, color="white", weight=ft.FontWeight.BOLD, size=13)], spacing=5, tight=True,
                               alignment=ft.MainAxisAlignment.CENTER), on_click=handler, expand=True,
                style=ft.ButtonStyle(side=ft.BorderSide(1, ft.Colors.with_opacity(0.4, ft.Colors.WHITE)), padding=ft.Padding(left=4, right=4, top=8, bottom=8)))
                for icon, text, handler in buttons], spacing=8))

        async def sm_on_calculate_click(e):
            show_payslip()
            redraw()
            await to_page_top()

        # What is taken off before tax. NHF is optional for staff of private companies, and small
        # employers may not run a pension scheme, so each has its own switch (remembered).
        sm_pension_switch = ft.Switch(value=(await load_saved("salary_pension_on", "1")) != "0", active_color="#43A047")
        sm_nhf_switch = ft.Switch(value=(await load_saved("salary_nhf_on", "1")) != "0", active_color="#43A047")

        def deduction_row(title, hint, switch):
            return ft.Row(
                [ft.Column([ft.Text(title, color="white", size=14, weight=ft.FontWeight.BOLD),
                            ft.Text(hint, color=SOFT_TEXT, size=12)], spacing=0, tight=True, expand=True), switch],
                spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER)

        async def on_deduction_switch(e):
            await prefs.set("salary_pension_on", "1" if sm_pension_switch.value else "0")
            await prefs.set("salary_nhf_on", "1" if sm_nhf_switch.value else "0")
            show_payslip()
            redraw()

        sm_pension_switch.on_change = on_deduction_switch
        sm_nhf_switch.on_change = on_deduction_switch

        async def load_salary_history():
            try:
                raw = await prefs.get("salary_history")
                history = json.loads(raw) if raw else []
                return history if isinstance(history, list) else []
            except Exception:
                return []

        async def sm_on_save_click(e):
            if not last_sm_result:
                snack("Type your pay first.")
                return
            entry = dict(last_sm_result)
            entry["date"] = datetime.datetime.now().strftime("%d %b %Y, %I:%M %p")
            history = await load_salary_history()
            history.insert(0, entry)
            if await prefs.set("salary_history", json.dumps(history[:20])) is not False:
                snack("Payslip saved.", color="#2E8B57")

        def sm_on_share_click(e):
            if not last_sm_result:
                snack("Type your pay first.")
                return
            r = last_sm_result
            summary = (
                "Salary Breakdown\n"
                f"Basic Salary: ₦{r['basic']:,.2f}\n"
                f"Housing Allowance: ₦{r['housing']:,.2f}\n"
                f"Transport Allowance: ₦{r['transport']:,.2f}\n"
                f"Other Allowances: ₦{r['other']:,.2f}\n"
                f"Gross Pay (Monthly): ₦{r['gross_monthly']:,.2f}\n"
                + (f"Pension (8%): ₦{r['pension_monthly']:,.2f}\n" if r["pension_monthly"] else "")
                + (f"NHF (2.5%): ₦{r['nhf_monthly']:,.2f}\n" if r["nhf_monthly"] else "")
                + f"PAYE Tax: ₦{r['paye_monthly']:,.2f}\n"
                f"Net Pay (Monthly): ₦{r['net_monthly']:,.2f}"
            )
            share_payslip(dict(r), summary)

        async def sm_show_history(e):
            history = await load_salary_history()

            def use(item):
                async def go(ev):
                    """Puts a saved payslip back in the boxes."""
                    for box, key, name in ((sm_basic_input, "sm_basic", "basic"), (sm_housing_input, "sm_housing", "housing"),
                                           (sm_transport_input, "sm_transport", "transport"), (sm_other_input, "sm_other", "other")):
                        box.value = plain_number(item.get(name))
                        await prefs.set(key, box.value)
                    show_payslip()
                    page.pop_dialog()
                    redraw()
                return go
            rows = [ft.Container(
                ft.Column([ft.Text(item.get("date", ""), size=12, color="#666666"),
                           ft.Text(f"Take-home {ngn_full(item.get('net_monthly', 0))}", weight=ft.FontWeight.BOLD, color=PURPLE_TEXT, size=15),
                           ft.Text(f"Gross {ngn_full(item.get('gross_monthly', 0))}, PAYE {ngn_full(item.get('paye_monthly', 0))}", size=12, color=DARK_TEXT)],
                          spacing=2, tight=True),
                padding=12, border_radius=12, bgcolor="#F3E9FF", on_click=use(item), ink=True) for item in history if isinstance(item, dict)]

            async def clear_history(ev):
                await prefs.set("salary_history", json.dumps([]))
                page.pop_dialog()
                snack("Saved payslips cleared.")

            show_dialog(ft.AlertDialog(
                scrollable=True, modal=True, bgcolor="#FFFFFF",
                title=ft.Text("Saved payslips", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                content=ft.Container(ft.Column(
                    ([ft.Text("Tap one to use its figures again.", color=DARK_TEXT, size=13)] + rows) if rows else [ft.Text("No saved payslips yet.", color=DARK_TEXT)],
                    spacing=8, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH), width=300),
                actions=([ft.TextButton("Clear all", on_click=clear_history, style=ft.ButtonStyle(color="#C62828"))] if rows else [])
                + [ft.TextButton("Close", on_click=lambda ev: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT))],
                actions_alignment=ft.MainAxisAlignment.END,
            ))

        sm_basic_input = saved_box("sm_basic", await load_saved("sm_basic", ""), 15, show_payslip, hint_text="e.g. 150000", **NUMBER_BOX)
        sm_housing_input = saved_box("sm_housing", await load_saved("sm_housing", ""), 15, show_payslip, **NUMBER_BOX)
        sm_transport_input = saved_box("sm_transport", await load_saved("sm_transport", ""), 15, show_payslip, **NUMBER_BOX)
        sm_other_input = saved_box("sm_other", await load_saved("sm_other", ""), 15, show_payslip, **NUMBER_BOX)
        sm_rent_input = saved_box("sm_rent", await load_saved("sm_rent", ""), 15, show_payslip, hint_text="Optional", **NUMBER_BOX)

        def _source_line(label, url):
            return ft.Text(spans=[
                ft.TextSpan(f"{label}: ", ft.TextStyle(color=SOFT_TEXT, size=12)),
                ft.TextSpan(url.replace("https://", "").rstrip("/"), ft.TextStyle(color=GOLD, size=12, weight=ft.FontWeight.BOLD,
                                                                                decoration=ft.TextDecoration.UNDERLINE), url=url)])

        salary_tab_content = ft.Column(
            [
                card(sm_result, padding=16, border_radius=20),
                card(ft.Column([
                    field_with_caption("Basic salary a month (₦)", sm_basic_input),
                    side_by_side(field_with_caption("Housing", sm_housing_input), field_with_caption("Transport", sm_transport_input)),
                    side_by_side(field_with_caption("Other allowances", sm_other_input), field_with_caption("Rent you pay a year", sm_rent_input)),
                    deduction_row("Pension (8%)", "Of basic, housing and transport", sm_pension_switch),
                    deduction_row("NHF (2.5%)", "Of basic. Private company? You can switch it off", sm_nhf_switch),
                    ft.ElevatedButton(content=ft.Text("Calculate", color="white", weight=ft.FontWeight.BOLD, size=15), on_click=sm_on_calculate_click,
                                      style=ft.ButtonStyle(bgcolor="#2E8B57", padding=ft.Padding(left=8, right=8, top=13, bottom=13))),
                ], spacing=14, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH), padding=16, border_radius=20),
                # Google Play requires the official source of any government information (tax/pension/NHF
                # rules) and a clear statement that the app is not a government app.
                card(ft.Column([
                    ft.Text("How it is worked out", size=14, color="white", weight=ft.FontWeight.BOLD),
                    ft.Text("Based on the Nigeria Tax Act 2025 (in force since January 2026): the first ₦800,000 a year is tax-free, and "
                            "20% of your rent, up to ₦500,000, is taken off before tax. NHF is optional for staff of private companies. "
                            "For guidance only: confirm with your HR or a tax professional.", size=12, color=SOFT_TEXT),
                    _source_line("PAYE, Nigeria Revenue Service", "https://www.nrs.gov.ng/"),
                    _source_line("Pension, PenCom", "https://www.pencom.gov.ng/"),
                    _source_line("National Housing Fund, FMBN", "https://www.fmbn.gov.ng/"),
                    ft.Text(f"{APP_NAME} is an independent app. It is not affiliated with, endorsed by, or representing the "
                            "Nigerian government or any government agency.", size=11, color=SOFT_TEXT, italic=True),
                ], spacing=6, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH), padding=16, border_radius=20),
            ],
            spacing=12, horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        )

        async def refresh_calculators():
            show_payslip()
            show_housing()

        # -------------------- MONEY TRACKER TAB --------------------
        CATEGORY_OPTIONS = ["Food", "Transport", "Housing", "Utilities", "Airtime/Data", "Health", "Entertainment", "Salary", "Business", "Miscellaneous", "Fee", "Borrowed", "Other"]
        CATEGORY_ICONS = {
            "Food": ft.Icons.RESTAURANT_ROUNDED,
            "Transport": ft.Icons.DIRECTIONS_CAR_ROUNDED,
            "Housing": ft.Icons.HOME_ROUNDED,
            "Utilities": ft.Icons.BOLT_ROUNDED,
            "Airtime/Data": ft.Icons.WIFI_ROUNDED,
            "Health": ft.Icons.LOCAL_HOSPITAL_ROUNDED,
            "Entertainment": ft.Icons.MOVIE_ROUNDED,
            "Salary": ft.Icons.PAYMENTS_ROUNDED,
            "Business": ft.Icons.BUSINESS_CENTER_ROUNDED,
            "Miscellaneous": ft.Icons.CATEGORY_ROUNDED,
            "Fee": ft.Icons.RECEIPT_LONG_ROUNDED,
            "Borrowed": ft.Icons.HANDSHAKE_ROUNDED,
            "Other": ft.Icons.LABEL_ROUNDED,
        }

        ICON_PALETTE = {
            "Shopping Bag": ft.Icons.SHOPPING_BAG_ROUNDED,
            "Gift": ft.Icons.CARD_GIFTCARD_ROUNDED,
            "Pets": ft.Icons.PETS_ROUNDED,
            "Flight": ft.Icons.FLIGHT_ROUNDED,
            "School": ft.Icons.SCHOOL_ROUNDED,
            "Sports": ft.Icons.SPORTS_BASKETBALL_ROUNDED,
            "Subscription": ft.Icons.SUBSCRIPTIONS_ROUNDED,
            "Phone": ft.Icons.PHONE_ANDROID_ROUNDED,
            "Savings": ft.Icons.SAVINGS_ROUNDED,
            "Fitness": ft.Icons.FITNESS_CENTER_ROUNDED,
            "Coffee": ft.Icons.LOCAL_CAFE_ROUNDED,
            "Car Repair": ft.Icons.CAR_REPAIR_ROUNDED,
            "Beauty": ft.Icons.SPA_ROUNDED,
            "Book": ft.Icons.MENU_BOOK_ROUNDED,
            "Child": ft.Icons.CHILD_CARE_ROUNDED,
            "Church": ft.Icons.CHURCH_ROUNDED,
            "Wifi": ft.Icons.WIFI_ROUNDED,
            "Insurance": ft.Icons.SECURITY_ROUNDED,
            "Tools": ft.Icons.BUILD_ROUNDED,
            "Music": ft.Icons.MUSIC_NOTE_ROUNDED,
            "Party": ft.Icons.CELEBRATION_ROUNDED,
            "Home Repair": ft.Icons.HANDYMAN_ROUNDED,
            "Wallet": ft.Icons.ACCOUNT_BALANCE_WALLET_ROUNDED,
            "Star": ft.Icons.STAR_ROUNDED,
        }

        async def load_category_changes():
            try:
                raw = await prefs.get("category_changes")
                return json.loads(raw) if raw else {"added": {}, "removed": []}
            except Exception:
                return {"added": {}, "removed": []}

        async def save_category_changes(changes):
            await prefs.set("category_changes", json.dumps(changes))

        async def apply_saved_category_changes():
            changes = await load_category_changes()
            for removed_name in changes.get("removed", []):
                if removed_name != "Other" and removed_name in CATEGORY_OPTIONS:
                    CATEGORY_OPTIONS.remove(removed_name)
                CATEGORY_ICONS.pop(removed_name, None)
            for name, icon_key in changes.get("added", {}).items():
                if name not in CATEGORY_OPTIONS:
                    CATEGORY_OPTIONS.append(name)
                    CATEGORY_ICONS[name] = ICON_PALETTE.get(icon_key, ft.Icons.LABEL_ROUNDED)
                elif icon_key in ICON_PALETTE:
                    CATEGORY_ICONS[name] = ICON_PALETTE[icon_key]  # e.g. your own "Airtime/Data" icon

        await apply_saved_category_changes()

        def category_icon(cat):
            return CATEGORY_ICONS.get(cat, ft.Icons.LABEL_ROUNDED)


        def category_dropdown_options():
            return [
                ft.dropdown.Option(key=c, text=c)
                for c in CATEGORY_OPTIONS
            ]

        # -------------------- PROFILES --------------------
        PROFILE_COUNT = 3
        # Reading bank alerts exists only in the personal build; the Play version never shows it.
        alerts_on = parse_bank_notification is not None and is_personal_build()
        active_profile_state = {"value": 1}
        profile_names_state = {}

        async def load_active_profile():
            try:
                raw = await prefs.get("active_profile")
                return int(raw) if raw else 1
            except Exception:
                return 1

        async def save_active_profile(profile_num):
            await prefs.set("active_profile", str(profile_num))

        async def load_profile_names():
            try:
                raw = await prefs.get("profile_names")
                names = json.loads(raw) if raw else {}
            except Exception:
                names = {}
            for i in range(1, PROFILE_COUNT + 1):
                if str(i) not in names:
                    names[str(i)] = f"Profile {i}"
            return names

        async def save_profile_names(names):
            await prefs.set("profile_names", json.dumps(names))

        def profile_key(base_key):
            return f"{base_key}_{active_profile_state['value']}"

        txn_read = {"failed": False}  # True while the open profile's records can't be read
        mt_shown = {"n": 30}          # how many entries of the month are on screen

        opened_book = {"raw": None, "entries": []}  # the entries as last read, so a page change needn't read them again

        async def load_transactions():
            """The open profile's entries, for showing. (To change them, use transactions_for_change.)"""
            try:
                raw = await prefs.get(profile_key("money_transactions"))
                if raw is None or raw is not opened_book["raw"]:
                    full = json.loads(raw) if raw else []
                    opened_book["raw"], opened_book["entries"] = raw, [t for t in full if isinstance(t, dict)] if isinstance(full, list) else []
                txn_read["failed"] = False
                return list(opened_book["entries"])
            except Exception:
                txn_read["failed"] = True
                return []

        async def transactions_for_change(profile_num=None):
            """The saved entries, ready to be changed and saved back. Returns None, with a message
            on screen, when they can't be read: then the caller must stop."""
            try:
                raw = await prefs.get(f"money_transactions_{profile_num or active_profile_state['value']}")
                full = json.loads(raw) if raw else []
                if isinstance(full, list):
                    return full
            except Exception:
                pass
            storage_problem()
            return None

        async def save_transactions(transactions, profile_num=None):
            """Returns False if nothing was saved (the message is already on screen)."""
            key = f"money_transactions_{profile_num or active_profile_state['value']}"
            return (await prefs.set(key, json.dumps(transactions))) is not False

        # -------------------- AUTOMATED CAPTURE (banking SMS/app notifications, personal build only) --------------------
        NOTIF_DATA_DIR = f"/storage/emulated/0/Android/data/{current_package_name()}/files"
        NOTIF_INBOX_FILE = f"{NOTIF_DATA_DIR}/notification_inbox.jsonl"
        NOTIF_SEEN_PACKAGES_FILE = f"{NOTIF_DATA_DIR}/seen_packages.json"
        NOTIF_ALLOWLIST_FILE = f"{NOTIF_DATA_DIR}/allowed_packages.txt"
        NOTIF_RECENT_FILE = f"{NOTIF_DATA_DIR}/recent_captures.json"
        NOTIF_PROCESSED_FILE = f"{NOTIF_DATA_DIR}/processed_hashes.json"
        CHAT_APP_HINTS = ("whatsapp", "facebook", "instagram", "telegram", "snapchat", "twitter",
                          "tiktok", "musically", "orca", "barcelona", "discord", "imo")
        notif_sync_state = {"added": 0, "skipped": 0, "dupes": 0, "last_run": "never", "saved_total": 0, "read_errors": 0}

        # The old tick-box allow-list could silently block SMS; it's retired.
        try:
            if os.path.exists(NOTIF_ALLOWLIST_FILE):
                os.remove(NOTIF_ALLOWLIST_FILE)
        except Exception:
            pass

        def _read_json(path, default, kind=None):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                return data if kind is None or isinstance(data, kind) else default
            except Exception:
                return default

        def _write_json(path, data):
            try:
                os.makedirs(NOTIF_DATA_DIR, exist_ok=True)
                with open(path, "w") as f:
                    json.dump(data, f)
            except Exception:
                pass

        def _load_seen_packages():
            return _read_json(NOTIF_SEEN_PACKAGES_FILE, {}, dict)

        def last_capture(seen):
            """When the listener last caught something, in ms; 0 when unknown."""
            try:
                when = int(seen.get("_last_capture_ms") or 0)
            except (TypeError, ValueError, OverflowError):
                return 0
            return when if 0 < when < (time.time() + 86400) * 1000 else 0

        def _recent_alerts():
            return [r for r in _read_json(NOTIF_RECENT_FILE, [], list) if isinstance(r, dict)]

        def _pick_category(hints):
            for c in hints or ():
                if c in CATEGORY_OPTIONS:
                    return c
            return "Other"

        def _is_chat_app(pkg):
            p = (pkg or "").lower()
            return any(h in p for h in CHAT_APP_HINTS)

        def _is_sms_app(pkg):
            p = (pkg or "").lower()
            return "messag" in p or "sms" in p or "mms" in p

        # -------- Your own "alert text -> category" rules (set from the app, no coding) --------
        # Stored as [{"keyword": "MOB TOPUP", "category": "Airtime"}, ...]. A rule matches when
        # every word of its keyword appears somewhere in the alert, in any order or case.
        ALERT_RULES_KEY = "alert_category_rules"

        async def load_alert_rules():
            try:
                raw = await prefs.get(ALERT_RULES_KEY)
                rules = json.loads(raw) if raw else []
                return [r for r in rules if r.get("keyword") and r.get("category")]
            except Exception:
                return []

        async def save_alert_rules(rules):
            await prefs.set(ALERT_RULES_KEY, json.dumps(rules))

        def _rule_words(keyword):
            return [w for w in re.split(r"[\s|]+", (keyword or "").upper()) if w]

        def rule_for(text, rules):
            """The most specific of your rules whose words all appear in the alert, or None."""
            upper = (text or "").upper()
            best, best_len = None, 0
            for r in rules:
                words = _rule_words(r.get("keyword"))
                if words and all(w in upper for w in words) and r.get("category") in CATEGORY_OPTIONS:
                    length = sum(len(w) for w in words)  # the most specific rule wins
                    if length > best_len:
                        best, best_len = r, length
            return best

        def rule_category_for(text, rules):
            r = rule_for(text, rules)
            return r["category"] if r else None

        def suggest_alert_keyword(text):
            # "Auto: MOB TOPUP 08031234567" -> "MOB TOPUP" (drops numbers / references).
            t = re.sub(r"^\s*Auto:\s*", "", text or "", flags=re.IGNORECASE)
            generic = {"CARD", "PURCHASE", "POS", "PUR", "TRF", "TRANSFER", "MOB", "UTO", "WEB", "NIP", "FROM",
                       "THE", "AND", "FOR", "VIA", "REF", "PAYMENT", "DEBIT", "CREDIT", "ACCT", "TXN", "FIP", "USSD",
                       "APP", "ONLINE", "BANK", "NGN", "LTD", "LIMITED", "PLC", "TRANS"}
            words = [w for w in re.split(r"[\s|/@,:.\-]+", t)
                     if len(w) >= 3 and not any(ch.isdigit() for ch in w)]
            specific = [w for w in words if w.upper() not in generic]
            return " ".join((specific or words)[:2]).upper()[:30]

        async def add_alert_rule(keyword, category, note=""):
            """Saves the rule (category, and optionally your own note) and applies it to the matching
            bank-alert transactions already saved. Returns how many were changed."""
            keyword = " ".join(_rule_words(keyword))
            note = (note or "").strip()[:60]
            if not keyword or category not in CATEGORY_OPTIONS:
                return 0
            rules = [r for r in await load_alert_rules() if " ".join(_rule_words(r["keyword"])) != keyword]
            rule = {"keyword": keyword, "category": category}
            if note:
                rule["note"] = note
            rules.append(rule)
            await save_alert_rules(rules)
            transactions = await transactions_for_change()
            if transactions is None:
                return 0
            moved = 0
            for t in transactions:
                cur_note = t.get("note", "") or ""
                source = t.get("alert") or (cur_note if cur_note.startswith("Auto:") else "")
                if not source or not rule_for(source, [rule]):
                    continue
                changed = False
                if t.get("category") != category:
                    t["category"] = category
                    changed = True
                if note and cur_note != f"Auto: {note}":
                    t.setdefault("alert", cur_note)
                    t["note"] = f"Auto: {note}"
                    changed = True
                moved += changed
            if moved:
                await save_transactions(transactions)
            return moved

        async def open_alert_rules_dialog(e=None):
            rules_col = ft.Column([], spacing=4, tight=True)
            kw_tf = NFTextField(label="Alert contains (e.g. MOB TOPUP)", dense=True, text_size=13,
                                 color=PURPLE_TEXT, capitalization=ft.TextCapitalization.CHARACTERS, max_length=30)
            cat_dd = ft.Dropdown(label="Put it in category", value="Other", options=category_dropdown_options(),
                                 dense=True, text_size=13, color=PURPLE_TEXT)
            msg = ft.Text("", size=11, color="#2E7D32")

            async def render_rules():
                rules = await load_alert_rules()
                rows = []
                for r in rules:
                    def make_del(kw):
                        async def _del(ev):
                            await save_alert_rules([x for x in await load_alert_rules() if x["keyword"] != kw])
                            msg.value = f"Removed rule for “{kw}”."
                            await render_rules()
                            redraw()
                        return _del
                    rows.append(ft.Row([
                        ft.Text(f"“{r['keyword']}”  →  {r['category']}" + (f", note “{r['note']}”" if r.get("note") else ""),
                                size=12, color=PURPLE_TEXT,
                                weight=ft.FontWeight.BOLD, expand=True),
                        ft.IconButton(icon=ft.Icons.CLOSE, icon_color="#C62828", icon_size=16, on_click=make_del(r["keyword"])),
                    ], vertical_alignment=ft.CrossAxisAlignment.CENTER))
                rules_col.controls = rows or [ft.Text("No rules yet.", size=12, color="#757575")]

            async def add_rule(ev):
                if not (kw_tf.value or "").strip():
                    msg.color = "#C62828"
                    msg.value = "Type a word from the alert first."
                    redraw()
                    return
                moved = await add_alert_rule(kw_tf.value, cat_dd.value or "Other")
                msg.color = "#2E7D32"
                msg.value = f"Saved. {moved} earlier auto-added item(s) moved to {cat_dd.value}." if moved else "Saved."
                kw_tf.value = ""
                await render_rules()
                await money_changed()

            await render_rules()
            show_dialog(ft.AlertDialog(
                scrollable=True, modal=True, bgcolor="#FFFFFF",
                title=ft.Text("Alert category rules", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                content=ft.Container(content=ft.Column([
                    ft.Text("When a bank alert contains these words, it goes into the chosen category. "
                            "Example: “MOB TOPUP” → Airtime.", size=12, color="#555555"),
                    kw_tf, cat_dd, msg,
                    ft.Divider(height=1, color="#DDDDDD"),
                    ft.Text("Your rules", size=13, color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                    rules_col,
                ], spacing=8, tight=True), width=300),
                actions=[
                    ft.TextButton("Close", on_click=lambda ev: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT)),
                    ft.ElevatedButton("Add rule", on_click=add_rule, style=ft.ButtonStyle(bgcolor="#2E8B57", color="white")),
                ],
                actions_alignment=ft.MainAxisAlignment.END,
            ))

        ingest_run = {"task": None}
        ingest_lock = asyncio.Lock()  # one batch at a time, whoever asks for it

        sms_checked = {"t": -1e9}

        async def _ingest_run():
            try:
                await _ingest_pending_notifications()
            except Exception:
                pass
            # Out of sight, the listener catches the alerts; the SMS inbox is then only looked through
            # every ten minutes, so the phone doesn't count the app as one that never rests.
            if not app_active["value"] and time.monotonic() - sms_checked["t"] < 600:
                return
            sms_checked["t"] = time.monotonic()
            try:
                await import_sms_history()
            except Exception:
                pass

        async def ingest_pending_notifications():
            """Reads new bank alerts into Money Tracker. One run at a time. The run is a task of its
            own and is shielded: a screen that gives up waiting on a slow phone no longer cuts it off
            halfway, which used to leave alerts marked "added" without being saved."""
            if not alerts_on:
                return
            if ingest_run["task"] is None or ingest_run["task"].done():
                ingest_run["task"] = asyncio.create_task(_ingest_run())
            await asyncio.shield(ingest_run["task"])

        async def ingest_then_refresh():
            """Background check while a page is open: redraw it only if something new came in."""
            before = notif_sync_state["saved_total"]
            await ingest_pending_notifications()
            if notif_sync_state["saved_total"] == before or build_gen["n"] != my_gen:
                return
            await refresh_if_open("Money Tracker", "Home")

        def _read_inbox_tail(path, max_bytes=8_000_000):
            """Reads the inbox (at most its last 8 MB). Bank/SMS lines are all kept (up to 800);
            chat-app lines, which are only shown in the "All apps" log, are cut to the newest 60."""
            with open(path, "rb") as f:
                f.seek(0, os.SEEK_END)
                size = f.tell()
                f.seek(max(0, size - max_bytes))
                data = f.read()
            text = data.decode("utf-8", errors="replace")
            lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
            if size > max_bytes and lines:
                lines = lines[1:]  # first line may be cut in half
            def _pkg_of(ln):
                m = re.search(r'"package"\s*:\s*"([^"]*)"', ln[:200])
                return m.group(1) if m else ""
            chat_idx = [i for i, ln in enumerate(lines) if _is_chat_app(_pkg_of(ln))]
            keep_chat = set(chat_idx[-60:])
            chat_set = set(chat_idx)
            other_idx = [i for i in range(len(lines)) if i not in chat_set][-800:]
            keep = sorted(set(other_idx) | keep_chat)
            return [lines[i] for i in keep]

        def _process_inbox_sync(alert_rules):
            """All the slow work (file reading, parsing, regexes, saving the log files).
            Runs in a background thread so the screen never freezes while alerts are read.
            Returns (new_transactions, added, skipped, dupes, log) or None if there was nothing to do.
            The batch file stays where it is until _finish_inbox_sync(log) runs, after the entries
            are safely saved. If anything goes wrong in between, the same batch is read again."""
            if not (os.path.exists(NOTIF_INBOX_FILE) or os.path.exists(NOTIF_INBOX_FILE + ".processing")):
                return None
            # Move the inbox aside first: the listener then starts a fresh file, so an alert
            # that arrives while we are reading can't be wiped by the clean-up.
            processing = NOTIF_INBOX_FILE + ".processing"
            try:
                if not os.path.exists(processing):
                    os.replace(NOTIF_INBOX_FILE, processing)
                lines = _read_inbox_tail(processing)
                notif_sync_state["read_errors"] = 0
            except Exception:
                lines = None
                notif_sync_state["read_errors"] += 1
            if not lines:
                if lines is not None or notif_sync_state["read_errors"] >= 3:
                    try:
                        os.remove(processing)  # empty, or unreadable three times: don't let it block new alerts
                    except Exception:
                        pass
                return None

            seen = _load_seen_packages()
            recent = _recent_alerts()
            processed = _read_json(NOTIF_PROCESSED_FILE, [], list)
            processed_set = set(processed)
            new_txns = []
            added = skipped = dupes = 0
            latest, now_ms = 0, int(time.time() * 1000)

            def read_line(line):
                nonlocal added, skipped, dupes, latest
                raw = json.loads(line)
                pkg = clean_text(raw.get("package"), 120)
                title = clean_text(raw.get("title"), 200)
                text = clean_text(raw.get("text"), 1500)  # bank alerts are short; cap huge chat texts
                try:
                    posted_at = int(raw.get("posted_at", 0) or 0)
                except Exception:
                    posted_at = 0
                if not 0 < posted_at < now_ms + 86_400_000:
                    posted_at = 0  # some apps give their messages an impossible time
                latest = max(latest, posted_at)

                info = seen.get(pkg, {"count": 0, "sample": ""})
                info["count"] = info.get("count", 0) + 1
                info["sample"] = (title or text)[:60]
                seen[pkg] = info

                # Messaging apps re-post the same notification when a conversation updates.
                legacy_key = f"{pkg}|{title}|{text}"
                key = hashlib.md5(legacy_key.encode("utf-8", "ignore")).hexdigest()[:16]
                if key in processed_set or legacy_key in processed_set:
                    dupes += 1
                    return
                # The same SMS can reach us twice: as a notification and from the SMS inbox.
                body_key = None
                if _is_sms_app(pkg):
                    norm = re.sub(r"\s+", " ", text).strip().lower()
                    body_key = "b" + hashlib.md5(norm.encode("utf-8", "ignore")).hexdigest()[:15]
                    if body_key in processed_set:
                        dupes += 1
                        return
                    processed_set.add(body_key)
                    processed.append(body_key)
                processed_set.add(key)
                processed.append(key)

                # Chat apps never carry bank alerts: log them for "All apps" but skip the parser.
                if _is_chat_app(pkg):
                    recent.insert(0, {
                        "id": key + str(posted_at),
                        "time": (datetime.datetime.fromtimestamp(posted_at / 1000) if posted_at else datetime.datetime.now()).strftime("%d %b %H:%M"),
                        "package": pkg, "title": title[:40], "text": text[:220],
                        "date": datetime.date.today().isoformat(), "direction": "unknown", "amount": None,
                        "category": "Other", "note": (title or pkg)[:60], "status": "ignored",
                    })
                    skipped += 1
                    return

                try:
                    when = datetime.datetime.fromtimestamp(posted_at / 1000) if posted_at else datetime.datetime.now()
                except Exception:
                    when = datetime.datetime.now()
                entry_date = when.date().isoformat()
                entry_time = when.strftime("%H:%M")

                try:
                    txn = parse_bank_notification(package=pkg, title=title, text=text, posted_at=posted_at)
                except Exception:
                    txn = None

                rec = {
                    "id": key + str(posted_at),
                    "time": when.strftime("%d %b %H:%M"),
                    "hm": entry_time,
                    "package": pkg, "title": title[:40], "text": text[:220],
                    "date": entry_date,
                    "direction": getattr(txn, "direction", "unknown") if txn else "unknown",
                    "amount": getattr(txn, "amount", None) if txn else None,
                    "category": _pick_category(getattr(txn, "category_hints", ())) if txn else "Other",
                    "note": ((getattr(txn, "counterparty", None) if txn else None) or title or pkg)[:60],
                    "status": "ignored",
                }
                ruled = rule_for(f"{title} {text}", alert_rules)
                if ruled:
                    rec["category"] = ruled["category"]  # your own rule beats the built-in guess

                if (txn is not None and getattr(txn, "strict", False) and txn.amount is not None
                        and txn.direction in ("credit", "debit")):
                    base_amt, fee_amt = (split_transfer_fee(txn.amount, f"{title} {text}")
                                         if txn.direction == "debit" else (txn.amount, 0.0))
                    new_txns.append({
                        "type": "income" if txn.direction == "credit" else "expense",
                        "category": rec["category"],
                        "amount": base_amt,
                        "charge": fee_amt,
                        "note": f"Auto: {ruled['note']}" if ruled and ruled.get("note") else f"Auto: {rec['note']}",
                        "alert": f"Auto: {rec['note']}",  # the bank's own wording, kept for your rules
                        "date": entry_date,
                        "time": entry_time,
                        "_desc": f"{title} {text}"[:400],  # for matching to-dos; not saved
                        "_sms_db": raw.get("src") == "sms_db",
                    })
                    rec["status"] = "added"
                    added += 1
                else:
                    if _is_sms_app(pkg) and "hidden" in text.lower() and len(text) < 80:
                        rec["status"] = "hidden"
                    elif rec["amount"] is not None:
                        rec["status"] = "possible"
                    skipped += 1

                recent.insert(0, rec)

            for line in lines:
                try:
                    read_line(line)
                except Exception:
                    continue  # a half-written or odd line must never lose the rest of the batch

            if latest:
                seen["_last_capture_ms"] = max(latest, last_capture(seen))
            return new_txns, added, skipped, dupes, (seen, recent[:40], processed[-6000:])

        def _finish_inbox_sync(log):
            """The entries are saved: remember these alerts as done and clear the batch."""
            seen, recent, processed = log
            _write_json(NOTIF_SEEN_PACKAGES_FILE, seen)
            _write_json(NOTIF_RECENT_FILE, recent)
            _write_json(NOTIF_PROCESSED_FILE, processed)
            try:
                os.remove(NOTIF_INBOX_FILE + ".processing")
            except Exception:
                pass

        def drop_already_recorded(new_txns, existing):
            """Skip alerts that are already in Money Tracker: same type, day and amount, and within
            10 minutes of each other. An SMS imported from the inbox history also matches an entry
            you typed yourself that day (those often have no time)."""
            def minutes(t):
                try:
                    h, m = (t.get("time") or "").split(":")[:2]
                    return int(h) * 60 + int(m)
                except Exception:
                    return None

            def amounts(t):
                try:
                    a = float(t.get("amount", 0) or 0)
                    c = float(t.get("charge", 0) or 0)
                except (TypeError, ValueError):
                    return set()
                return {round(a, 2), round(a + c, 2)}

            pool = [t for t in existing[:3000] if isinstance(t, dict)]
            used = set()
            kept = []
            for n in new_txns:
                n_amts, n_min = amounts(n), minutes(n)
                hit = None
                for i, e in enumerate(pool):
                    if i in used or e.get("type") != n.get("type") or e.get("date") != n.get("date"):
                        continue
                    if not (n_amts & amounts(e)):
                        continue
                    e_min = minutes(e)
                    typed_by_you = not str(e.get("note", "")).startswith("Auto:")
                    if n.get("_sms_db") and typed_by_you:
                        pass  # an old SMS vs. what you typed yourself that day: same money
                    elif n_min is not None and e_min is not None:
                        if abs(n_min - e_min) > 10:
                            continue
                    elif not n.get("_sms_db"):
                        continue
                    hit = i
                    break
                if hit is not None:
                    used.add(hit)
                    continue
                kept.append(n)
                pool.append(n)  # a later copy of this same alert in the batch will match it
            return kept

        SMS_CURSOR_KEY = "sms_import_cursor_ms"
        sms_import_lock = asyncio.Lock()

        async def capture_loop():
            """Personal build: read new alerts every 45 s while the app is open or alive in the
            background, instead of only when Money Tracker is opened."""
            while build_gen["n"] == my_gen:
                await asyncio.sleep(45)
                try:
                    await ingest_then_refresh()
                except Exception:
                    pass

        async def import_sms_history(since_ms=None):
            """Personal build: copy bank SMS from the phone's inbox into the capture pipeline.
            Picks up where it stopped last time; the first run starts at the beginning of this month.
            Returns how many bank-looking SMS were read."""
            if not alerts_on or not sms_permission_granted():
                return 0
            async with sms_import_lock:  # the automatic check and a hand-started import take turns
                return await _import_sms_history(since_ms)

        async def _import_sms_history(since_ms):
            if since_ms is None:
                saved = await prefs.get(SMS_CURSOR_KEY)
                try:
                    since_ms = int(saved) if saved else None
                except ValueError:
                    since_ms = None
            if since_ms is None or since_ms > (time.time() + 86400) * 1000:  # never, or an SMS with a date far ahead
                first = datetime.date.today().replace(day=1)
                since_ms = int(datetime.datetime.combine(first, datetime.time()).timestamp() * 1000)
            total = 0
            for _ in range(50):  # 50 x 400 SMS at most per run
                try:
                    rows, newest = await asyncio.to_thread(read_sms_inbox_since, since_ms)
                except Exception:
                    break
                if rows:
                    try:
                        os.makedirs(NOTIF_DATA_DIR, exist_ok=True)
                        with open(NOTIF_INBOX_FILE, "a", encoding="utf-8") as f:
                            for address, body, date_ms in rows:
                                f.write(json.dumps({"package": "sms.inbox", "title": address, "text": body,
                                                    "posted_at": date_ms, "src": "sms_db"}) + "\n")
                    except Exception:
                        break
                    total += len(rows)
                    await _ingest_pending_notifications()
                if newest <= since_ms:
                    break
                since_ms = newest
                await prefs.set(SMS_CURSOR_KEY, str(since_ms))
            return total

        async def _ingest_pending_notifications():
            async with ingest_lock:
                for _ in range(3):  # a batch left from last time, then whatever arrived since
                    if not (os.path.exists(NOTIF_INBOX_FILE) or os.path.exists(NOTIF_INBOX_FILE + ".processing")):
                        break
                    if not await _ingest_one_batch():
                        break

        async def _ingest_one_batch():
            """Returns True when the batch was dealt with (saved, or nothing in it)."""
            if parse_bank_notification is None:
                return False
            alert_rules = await load_alert_rules()
            try:
                result = await asyncio.to_thread(_process_inbox_sync, alert_rules)
            except Exception:
                return False
            if not result:
                return notif_sync_state["read_errors"] == 0
            new_txns, added, skipped, dupes, log = result
            fresh = []
            if new_txns:
                # Load the list only now, right before saving, so nothing typed meanwhile is lost.
                transactions = await transactions_for_change()
                if transactions is None:
                    return False  # the alerts stay in the batch and are tried again next time
                fresh = drop_already_recorded(new_txns, transactions)
                for t in fresh:  # newest alert ends up on top
                    transactions.insert(0, {k: v for k, v in t.items() if not k.startswith("_")})
                if fresh and not await save_transactions(transactions[:10000]):
                    return False
            await asyncio.to_thread(_finish_inbox_sync, log)
            notif_sync_state.update(added=added, skipped=skipped, dupes=dupes,
                                    saved_total=notif_sync_state["saved_total"] + len(fresh),
                                    last_run=datetime.datetime.now().strftime("%H:%M:%S"))
            await _tick_todos_for(fresh)
            if fresh and settings_actions.get("debts"):
                asyncio.create_task(settings_actions["debts"](fresh))
            return True

        async def _tick_todos_for(fresh):
            if fresh:
                try:
                    ticked = await auto_tick_todos(fresh)
                except Exception:
                    ticked = []
                if ticked:
                    names = ", ".join(f"“{n}”" for n in ticked[:3]) + (" and more" if len(ticked) > 3 else "")
                    native_notify("To-do done ✓", f"{names} ticked off from your bank alert.",
                                  notif_id=zlib.crc32(("autotick" + names).encode("utf-8")))
                    try:
                        await refresh_if_open("Home")
                    except Exception:
                        pass

        async def open_notification_sync_dialog(e):
            status_text = ft.Text("", size=12, color=DARK_TEXT, weight=ft.FontWeight.BOLD)
            health_col = ft.Column([], spacing=2, tight=True)

            def render_health():
                rows = []
                if parse_bank_notification is None:
                    rows.append(ft.Text("✗ Bank-alert reader not loaded — bank_notification_parser.py is missing from "
                                        f"the app or has an error ({PARSER_LOAD_ERROR}). Nothing can be added until it's fixed.",
                                        size=11, color="#C62828", weight=ft.FontWeight.BOLD, selectable=True))
                else:
                    rows.append(ft.Text("✓ Bank-alert reader loaded", size=11, color="#2E7D32"))
                newest = 0
                for f in (NOTIF_INBOX_FILE, NOTIF_INBOX_FILE + ".processing"):
                    try:
                        newest = max(newest, os.path.getmtime(f) * 1000)
                    except OSError:
                        pass
                newest = max(newest, last_capture(_load_seen_packages()))
                if newest:
                    when = datetime.datetime.fromtimestamp(newest / 1000)
                    hours = (datetime.datetime.now() - when).total_seconds() / 3600
                    ago = f"{int(hours * 60)} min ago" if hours < 1 else f"{hours:.0f} h ago"
                    ok = hours < 2
                    rows.append(ft.Text(f"{'✓' if ok else '✗'} Listener's last capture: {when.strftime('%d %b %H:%M')} ({ago})",
                                        size=11, color="#2E7D32" if ok else "#C62828", weight=ft.FontWeight.BOLD))
                    if not ok:
                        rows.append(ft.Text("No alert captured for a while. If you did receive bank SMS in that time, the phone "
                                            "put the listener to sleep. Close this app fully and open it again (it reconnects "
                                            "itself on start). If that doesn't help: Settings → Notification access → turn "
                                            f"{APP_NAME} OFF, then ON. To stop it happening: Settings → Battery → "
                                            f"App launch → {APP_NAME} → Manage manually, with all 3 switches ON.",
                                            size=11, color="#C62828"))
                else:
                    rows.append(ft.Text("✗ The listener hasn't captured anything yet. Check Notification access is ON, "
                                        "then turn it OFF and ON again.", size=11, color="#C62828"))
                health_col.controls = rows
            error_text = ft.Text("", size=11, color="#C62828", selectable=True)
            log_view = ft.ListView(spacing=6)
            show_all = {"value": False}
            editing = {"id": None}

            def _mark_added(rec_id):
                recent = _recent_alerts()
                for r in recent:
                    if r.get("id") == rec_id:
                        r["status"] = "added_manual"
                _write_json(NOTIF_RECENT_FILE, recent)

            def build_add_form(r):
                type_dd = ft.Dropdown(
                    label="Type", value="income" if r.get("direction") == "credit" else "expense",
                    options=[ft.dropdown.Option(key="income", text="Income"), ft.dropdown.Option(key="expense", text="Expense")],
                    dense=True, text_size=13, color=PURPLE_TEXT,
                )
                amt = r.get("amount")
                amount_tf = NFTextField(label=f"Amount ({SIGN})", value=(f"{amt:.2f}" if amt is not None else ""),
                                         keyboard_type=ft.KeyboardType.NUMBER, dense=True, text_size=13, color=PURPLE_TEXT)
                cat = r.get("category") if r.get("category") in CATEGORY_OPTIONS else "Other"
                cat_dd = ft.Dropdown(label="Category", value=cat, options=category_dropdown_options(),
                                     dense=True, text_size=13, color=PURPLE_TEXT)
                note_tf = NFTextField(label="Note", value=r.get("note", ""), dense=True, text_size=13, color=PURPLE_TEXT)
                form_err = ft.Text("", size=11, color="#C62828")
                remember_cb = ft.Checkbox(label="Always use this category for alerts containing:", value=False,
                                          label_style=ft.TextStyle(size=12, color=PURPLE_TEXT))
                remember_tf = NFTextField(value=suggest_alert_keyword(r.get("note", "") or r.get("text", "")),
                                           dense=True, text_size=13, color=PURPLE_TEXT,
                                           capitalization=ft.TextCapitalization.CHARACTERS, max_length=30)

                async def save(ev):
                    try:
                        amount = float((amount_tf.value or "").replace(",", "").strip())
                    except ValueError:
                        form_err.value = "Enter a valid amount."
                        redraw()
                        return
                    transactions = await transactions_for_change()
                    if transactions is None:
                        return
                    transactions.insert(0, {
                        "type": type_dd.value or "expense",
                        "category": cat_dd.value or "Other",
                        "amount": amount,
                        "charge": 0.0,
                        "note": (note_tf.value or "").strip()[:100],
                        "date": r.get("date") or datetime.date.today().isoformat(),
                        **({"time": r["hm"]} if r.get("hm") else {}),
                    })
                    await save_transactions(transactions[:10000])
                    if remember_cb.value and (remember_tf.value or "").strip():
                        await add_alert_rule(remember_tf.value, cat_dd.value or "Other")
                    _mark_added(r.get("id"))
                    editing["id"] = None
                    render()
                    await money_changed()

                def cancel(ev):
                    editing["id"] = None
                    render()
                    redraw()

                return ft.Column([
                    type_dd, amount_tf, cat_dd, note_tf, remember_cb, remember_tf, form_err,
                    ft.Row([
                        ft.TextButton("Cancel", on_click=cancel, style=ft.ButtonStyle(color="#757575")),
                        ft.ElevatedButton("Save to Money", on_click=save,
                                          style=ft.ButtonStyle(bgcolor="#2E8B57", color="white")),
                    ], alignment=ft.MainAxisAlignment.END, wrap=True),
                ], spacing=6, tight=True)

            def render():
                s = notif_sync_state
                status_text.value = (f"Last check {s['last_run']}: {s['added']} added, "
                                     f"{s['skipped']} not added, {s['dupes']} repeats")
                recent = _recent_alerts()
                if not show_all["value"]:
                    recent = [r for r in recent if r.get("status") in ("added", "added_manual", "possible", "hidden")
                              or _is_sms_app(r.get("package", ""))]
                labels = {
                    "added": ("Added automatically", "#2E7D32"),
                    "added_manual": ("Added by you", "#2E7D32"),
                    "possible": ("Possible transaction — tap + Add if correct", "#E65100"),
                    "hidden": ("Text hidden by Android", "#C62828"),
                    "ignored": ("Not added", "#757575"),
                }
                def alert_card(r):
                    st = r.get("status", "ignored")
                    label, color = labels.get(st, labels["ignored"])
                    if st in ("added", "added_manual") and r.get("amount") is not None:
                        kind = "income" if r.get("direction") == "credit" else "expense"
                        label = f"{label}: {kind} {fmt_money(r['amount'])} · {r.get('category', 'Other')}"
                    head = clean_text(r.get("title")) or clean_text(r.get("package"))
                    parts = [
                        ft.Text(f"{r.get('time', '')}  ·  {head}", size=12, color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                        ft.Text(clean_text(r.get("text")), size=11, color=DARK_TEXT, selectable=True),
                    ]
                    if editing["id"] == r.get("id"):
                        parts.append(build_add_form(r))
                    else:
                        status_row = [ft.Text(label, size=11, color=color, weight=ft.FontWeight.BOLD, expand=True)]
                        if st not in ("added", "added_manual"):
                            def open_form(ev, rid=r.get("id")):
                                editing["id"] = rid
                                render()
                                redraw()
                            status_row.append(ft.TextButton("+ Add", on_click=open_form, style=ft.ButtonStyle(color="#2E8B57")))
                        parts.append(ft.Row(status_row, vertical_alignment=ft.CrossAxisAlignment.CENTER))
                    return ft.Container(content=ft.Column(parts, spacing=2, tight=True), padding=8, border_radius=8, bgcolor="#F3EEF8")

                rows = []
                for r in recent[:30]:
                    try:
                        rows.append(alert_card(r))
                    except Exception:
                        continue  # one odd record must not hide the others
                if not rows:
                    rows = [ft.Text(
                        "Nothing captured from SMS yet. Wait for a bank alert, then tap Check now.\n\n"
                        f"If this stays empty: Settings → Notification access → {APP_NAME} must be ON.",
                        size=12, color="#555555")]
                log_view.controls = rows
                render_health()
                toggle_btn.content = "SMS/bank only" if show_all["value"] else "All apps"

            async def check_now(ev):
                try:
                    await ingest_pending_notifications()
                    await money_changed()
                    error_text.value = ""
                except Exception as ex:
                    error_text.value = f"Error: {ex}"
                render()
                redraw()

            def toggle_all(ev):
                show_all["value"] = not show_all["value"]
                render()
                redraw()

            def clear_log(ev):
                _write_json(NOTIF_RECENT_FILE, [])
                render()
                redraw()

            small = dict(padding=ft.Padding(left=8, right=8, top=0, bottom=0))
            toggle_btn = ft.TextButton("All apps", on_click=toggle_all, style=ft.ButtonStyle(color="#1E88E5", **small))

            # ---- Bank SMS history: read alerts straight from the SMS inbox (catches anything missed)
            sms_col = ft.Column([], spacing=6, tight=True)
            sms_busy = {"v": False}

            async def render_sms():
                if sms_permission_granted():
                    saved = await prefs.get(SMS_CURSOR_KEY)
                    try:
                        upto = datetime.datetime.fromtimestamp(int(saved) / 1000).strftime("%d %b %H:%M") if saved else "not yet"
                    except (ValueError, OverflowError, OSError):
                        upto = "not yet"
                    sms_col.controls = [
                        ft.Text(f"✓ Reading bank SMS from your inbox. Checked up to: {upto}", size=11,
                                color="#2E7D32", weight=ft.FontWeight.BOLD),
                        ft.Text("Missed alerts are picked up from the inbox automatically. To bring in older "
                                "ones (even from before you installed the app), choose how far back:",
                                size=11, color="#555555"),
                        ft.Row([
                            ft.OutlinedButton(label, on_click=make_backfill(months),
                                              style=ft.ButtonStyle(color=PURPLE_TEXT, **small))
                            for label, months in (("This month", 0), ("3 months", 3), ("6 months", 6), ("1 year", 12))
                        ], wrap=True, spacing=6, run_spacing=6),
                    ]
                else:
                    sms_col.controls = [
                        ft.Text("Some alerts get missed when the phone puts the listener to sleep. Let the app "
                                "read your bank SMS inbox and it will fill the gaps, and can even import alerts "
                                "from before you installed it.", size=11, color="#555555"),
                        ft.ElevatedButton("Allow reading bank SMS", on_click=ask_sms,
                                          style=ft.ButtonStyle(bgcolor="#2E8B57", color="white")),
                    ]

            async def ask_sms(ev):
                request_sms_permission()
                # Android shows its own pop-up; check again once the user has answered.
                for _ in range(20):
                    await asyncio.sleep(1)
                    if sms_permission_granted():
                        break
                await render_sms()
                redraw()
                if sms_permission_granted():
                    await run_backfill(None)

            async def run_backfill(start_ms):
                if sms_busy["v"]:
                    return
                sms_busy["v"] = True
                status_text.value = "Reading your bank SMS… this can take a minute."
                redraw()
                try:
                    n = await import_sms_history(start_ms)
                    await money_changed()
                    render()
                    status_text.value = f"Read {n} bank SMS. New ones were added; the ones you already have were skipped."
                except Exception as ex:
                    error_text.value = f"Error: {ex}"
                finally:
                    sms_busy["v"] = False
                await render_sms()
                redraw()

            def make_backfill(months):
                async def go(ev):
                    today_d = datetime.date.today()
                    y, m = today_d.year, today_d.month
                    for _ in range(months):
                        y, m = prev_month(y, m)
                    start = datetime.datetime(y, m, 1)
                    await run_backfill(int(start.timestamp() * 1000))
                return go

            async def fill():
                """Every part by itself: if one of them fails, the window still opens and says so."""
                for part in (render, render_sms):
                    try:
                        done = part()
                        if asyncio.iscoroutine(done):
                            await done
                    except Exception as ex:
                        remember_problem(f"Bank alerts, {part.__name__}", ex)
                        error_text.value = f"A part of this window could not be shown ({type(ex).__name__}). Settings → Copy problem details has the reason."

            await fill()
            status_text.value = "Looking for new alerts…"
            show_dialog(ft.AlertDialog(scrollable=True,
                modal=True,
                bgcolor="#FFFFFF",
                title=ft.Text("Bank alerts", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                content=ft.Container(
                    content=ft.Column([
                        ft.Text("UBA/FCMB alerts are added automatically. Anything else: tap + Add.",
                                size=12, color="#555555"),
                        health_col,
                        sms_col,
                        status_text,
                        error_text,
                        ft.Row([
                            ft.TextButton("Check now", on_click=check_now, style=ft.ButtonStyle(color="#2E8B57", **small)),
                            toggle_btn,
                            ft.TextButton("Clear log", on_click=clear_log, style=ft.ButtonStyle(color="#C62828", **small)),
                            ft.TextButton("Category rules", on_click=open_alert_rules_dialog,
                                          style=ft.ButtonStyle(color=PURPLE_TEXT, **small)),
                        ], wrap=True, spacing=0),
                        ft.Divider(height=1, color="#DDDDDD"),
                        ft.Container(content=log_view, height=360),
                    ], spacing=6, tight=True),
                    width=310,
                ),
                actions=[ft.TextButton("Close", on_click=lambda ev: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT))],
                actions_alignment=ft.MainAxisAlignment.END,
            ))
            # The window is there at once; new alerts are looked for while you read.
            before = notif_sync_state["saved_total"]
            try:
                await ingest_pending_notifications()
                if notif_sync_state["saved_total"] != before:
                    await money_changed()
            except Exception as ex:
                remember_problem("Bank alerts", ex)
                error_text.value = f"Error: {ex}"
            if editing["id"] is None:  # (not while an entry is being typed)
                await fill()
            redraw()

        # -------------------- CATEGORY BUDGETS (per profile; category list itself is shared) --------------------
        async def load_budgets():
            try:
                raw = await prefs.get(profile_key("category_budgets"))
                return json.loads(raw) if raw else {}
            except Exception:
                return {}

        async def save_budgets(budgets):
            await prefs.set(profile_key("category_budgets"), json.dumps(budgets))

        # -------------------- REPEATING ENTRIES (per profile) --------------------
        # e.g. rent, salary, subscriptions: added by the app itself every month on the chosen day.
        async def load_recurring(profile_num=None):
            try:
                raw = await prefs.get(f"recurring_rules_{profile_num or active_profile_state['value']}")
                rules = json.loads(raw) if raw else []
                return [r for r in rules if isinstance(r, dict)] if isinstance(rules, list) else []
            except Exception:
                return []

        async def save_recurring(rules, profile_num=None):
            await prefs.set(f"recurring_rules_{profile_num or active_profile_state['value']}", json.dumps(rules))

        async def apply_recurring_all():
            """Adds every repeating entry that has fallen due, in all profiles. Returns how many were added."""
            added = 0
            today_d = datetime.date.today()
            for i in range(1, PROFILE_COUNT + 1):
                rules = await load_recurring(i)
                if not rules:
                    continue
                new_entries = []
                for r in rules:
                    for due in recurring_due_dates(r, today_d):
                        r["last_added"] = f"{due.year:04d}-{due.month:02d}"
                        try:
                            amount = float(r.get("amount", 0) or 0)
                        except (TypeError, ValueError):
                            amount = 0.0
                        if amount <= 0:
                            continue
                        new_entries.append({
                            "type": "income" if r.get("type") == "income" else "expense",
                            "category": r.get("category", "Other") or "Other",
                            "amount": amount,
                            "charge": 0.0,
                            "note": (r.get("note") or "").strip() or "Repeating entry",
                            "date": due.isoformat(),
                            "repeat": True,
                        })
                if not new_entries:
                    continue
                key = f"money_transactions_{i}"
                try:
                    raw = await prefs.get(key)
                    full = json.loads(raw) if raw else []
                except Exception:
                    full = None  # couldn't read the list: don't risk overwriting it
                if full is None or not isinstance(full, list):
                    continue
                new_entries.sort(key=lambda t: t["date"], reverse=True)
                await prefs.set(key, json.dumps((new_entries + full)[:10000]))
                await save_recurring(rules, i)
                added += len(new_entries)
            return added

        # -------------------- QUICK ADD SHORTCUTS (per profile) --------------------
        async def load_quick_add():
            try:
                raw = await prefs.get(profile_key("quick_add_shortcuts"))
                return json.loads(raw) if raw else []
            except Exception:
                return []

        async def save_quick_add(shortcuts):
            await prefs.set(profile_key("quick_add_shortcuts"), json.dumps(shortcuts))

        def open_budget_dialog(category=None):
            async def show_present(cat):
                now = (await load_budgets()).get(cat)
                budget_amount_input.value = plain_number(now)
                remove_btn.visible = bool(now)
                redraw()

            budget_category_picker, budget_category_state = build_category_picker(
                category or "Food", on_pick=lambda cat: asyncio.create_task(show_present(cat)))
            budget_amount_input = NFTextField(
                keyboard_type=ft.KeyboardType.NUMBER, max_length=15,
                bgcolor="#FFFFFF", border_color=PURPLE_TEXT, color=PURPLE_TEXT,
                text_style=ft.TextStyle(color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                hint_text=f"e.g. {countries.example(50_000)}",
            )
            budget_amount_input.on_change = with_length_warning(budget_amount_input, 15)
            budget_error_text = ft.Text("", color="red", size=12)

            async def save_budget(e):
                try:
                    amount = to_number(budget_amount_input.value, required=True)
                except (ValueError, TypeError):
                    budget_error_text.value = "Enter a valid amount."
                    redraw()
                    return
                budgets = await load_budgets()
                budgets[budget_category_state["value"]] = amount
                await save_budgets(budgets)
                page.pop_dialog()
                await money_changed()

            async def remove_budget(e):
                budgets = await load_budgets()
                budgets.pop(budget_category_state["value"], None)
                await save_budgets(budgets)
                page.pop_dialog()
                await money_changed()

            remove_btn = ft.TextButton("Remove", on_click=remove_budget, style=ft.ButtonStyle(color="#C62828"), visible=False)

            dlg = ft.AlertDialog(scrollable=True, 
                modal=True,
                bgcolor="#FFFFFF",
                title=ft.Text("Monthly budget", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                content=ft.Container(
                    content=ft.Column(
                        [
                            ft.Text("The most you want to spend on a category in a month. The app warns you at 80%.", color=DARK_TEXT, size=13),
                            field_with_caption("Category", budget_category_picker, on_white=True),
                            field_with_caption(f"Monthly limit ({SIGN})", budget_amount_input, on_white=True),
                            budget_error_text,
                        ],
                        tight=True, spacing=15,
                    ),
                    width=300,
                ),
                actions=[
                    remove_btn,
                    ft.TextButton("Cancel", on_click=lambda e: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT)),
                    ft.ElevatedButton("Save", on_click=save_budget, style=ft.ButtonStyle(bgcolor="#2E8B57", color="white")),
                ],
                actions_alignment=ft.MainAxisAlignment.END,
            )
            show_dialog(dlg)
            asyncio.create_task(show_present(budget_category_state["value"]))

        def find_txn_index(full, idx, entry):
            """Where `entry` is now in the saved list — or -1 if it's gone. Never trusts the old
            position alone, so a double tap or an alert arriving meanwhile can't hit the wrong row."""
            if 0 <= idx < len(full) and full[idx] == entry:
                return idx
            for i, t in enumerate(full):
                if t == entry:
                    return i
            return -1

        txn_busy = {"value": False}

        def show_undo_snackbar(deleted_entry, original_pos=0):
            undo_state = {"handled": False}
            deleted_from_key = profile_key("money_transactions")  # Undo puts it back in the SAME profile

            async def handle_undo(e):
                if undo_state["handled"]:
                    return
                undo_state["handled"] = True
                try:
                    raw = await prefs.get(deleted_from_key)
                    full = json.loads(raw) if raw else []
                except Exception:
                    storage_problem()
                    return
                if deleted_entry in full:
                    return  # already back (e.g. restored from a backup in the meantime)
                full.insert(max(0, min(original_pos, len(full))), deleted_entry)
                await prefs.set(deleted_from_key, json.dumps(full))
                await money_changed()

            try:
                note = ft.SnackBar(
                    ft.Text("Entry deleted", color="white"),
                    action=ft.SnackBarAction(label="Undo", text_color="#FFD54F", on_click=handle_undo),
                    on_action=handle_undo,  # (only one of the two runs: handle_undo ignores a second call)
                    # Newer Android versions keep a message with a button on screen forever unless told
                    # otherwise; this makes it go away after 3 seconds like other messages.
                    persist=False,
                    duration=ft.Duration(seconds=3),
                    bgcolor=PURPLE_TEXT,
                    behavior=ft.SnackBarBehavior.FLOATING,
                    margin=SNACK_MARGIN,
                )
                show_dialog(note)
                redraw()
            except Exception:
                pass

        # -------------------- PDF LOG BOOK EXPORT --------------------
        def build_transactions_pdf_bytes(title, txn_list):
            pdf, PF = make_pdf()
            pdf.add_page()
            pdf.set_font(PF, "B", 16)
            pdf.cell(0, 10, f"{APP_NAME}", ln=True, align="C")
            pdf.set_font(PF, "", 12)
            pdf.cell(0, 8, pdf_text(title, PF), ln=True, align="C")
            pdf.ln(4)

            total_income = sum(t["amount"] for t in txn_list if t["type"] == "income")
            total_expense = sum(t["amount"] for t in txn_list if t["type"] == "expense")
            total_charges = sum(t.get("charge", 0.0) or 0.0 for t in txn_list)
            net = total_income - total_expense - total_charges

            pdf.set_font(PF, "B", 11)
            pdf.cell(0, 7, f"Total Income: {CODE} {total_income:,.2f}", ln=True)
            pdf.cell(0, 7, f"Total Expense: {CODE} {total_expense:,.2f}", ln=True)
            pdf.cell(0, 7, f"Total Bank Charges: {CODE} {total_charges:,.2f}", ln=True)
            pdf.cell(0, 7, f"Net: {CODE} {net:,.2f}", ln=True)
            pdf.ln(6)

            widths = (("Date", 24), ("Time", 17), ("Category", 31), ("Details", 60), ("Charge", 22), ("Amount", 36))

            def table_head():
                pdf.set_font(PF, "B", 9)
                pdf.set_fill_color(75, 0, 130)
                pdf.set_text_color(255, 255, 255)
                for name, w in widths:
                    pdf.cell(w, 8, name, border=1, fill=True, align="R" if name in ("Charge", "Amount") else "L")
                pdf.ln(8)
                pdf.set_text_color(0, 0, 0)
                pdf.set_font(PF, "", 8.5)

            def fit(text, width):
                """The text, shortened to what the column can really hold."""
                text = pdf_text(text, PF)
                if pdf.get_string_width(text) <= width - 2:
                    return text
                while text and pdf.get_string_width(text + "...") > width - 2:
                    text = text[:-1]
                return text.rstrip() + "..."

            table_head()
            for t in sorted(txn_list, key=lambda t: (t.get("date", ""), t.get("time") or "")):
                if pdf.get_y() > 270:
                    pdf.add_page()
                    table_head()
                is_in = t["type"] == "income"
                try:
                    hh, mm = (int(x) for x in (t.get("time") or "").split(":")[:2])
                    when = f"{hh % 12 or 12}:{mm:02d} {'AM' if hh < 12 else 'PM'}"
                except Exception:
                    when = ""
                try:
                    day = datetime.date.fromisoformat(t.get("date", "")).strftime("%d %b %Y")
                except Exception:
                    day = t.get("date", "")
                note = re.sub(r"^\s*Auto:\s*", "", t.get("note", "") or "") or ("Income" if is_in else "Expense")
                charge = t.get("charge", 0.0) or 0.0
                pdf.cell(24, 7, fit(day, 24), border=1)
                pdf.cell(17, 7, when, border=1)
                pdf.cell(31, 7, fit(t.get("category", "Other"), 31), border=1)
                pdf.cell(60, 7, fit(note, 60), border=1)
                pdf.cell(22, 7, f"{charge:,.2f}" if charge else "", border=1, align="R")
                if is_in:
                    pdf.set_text_color(0, 120, 60)
                pdf.cell(36, 7, f"{'+' if is_in else '-'}{t['amount']:,.2f}", border=1, align="R")
                pdf.set_text_color(0, 0, 0)
                pdf.ln(7)

            return bytes(pdf.output())

        pdf_file_picker = ft.FilePicker()
        # While you are away in the phone's file chooser or share sheet, the app lock (PIN) must
        # not treat it as "left the app" and cover the screen the moment you come back.
        external_busy = {"n": 0, "until": 0.0}

        # A phone with little memory can close the app while its own file list or "save" screen is in front.
        # What was going on is written down, so the app can go on with it, or say that it has to be done again.
        async def in_chooser_now(what):
            if on_android(page) and build_gen["n"] == my_gen:
                try:
                    await prefs.set("chooser_now", json.dumps({**what, "at": time.time()}) if what else "")
                except Exception:
                    pass

        async def picker_save_file(**kwargs):
            external_busy["n"] += 1
            try:
                await in_chooser_now({"saving": kwargs.get("file_name") or "the file"})
                return await pdf_file_picker.save_file(**kwargs)
            finally:
                external_busy["n"] -= 1
                external_busy["until"] = time.time() + 5
                await in_chooser_now(None)

        async def after_the_chooser(opened):
            """At the start: was the app closed while you chose a file, or saved one? (opened: that file is on the screen now.)"""
            try:
                left = json.loads(await prefs.get("chooser_now") or "{}")
                if not left:
                    return
                await prefs.set("chooser_now", "")
                if opened or not 0 <= time.time() - left["at"] < 900:
                    return
                if left.get("saving"):
                    tell_problem("Please save it once more", f"Your phone closed the app to free some memory before {left['saving']} was written, "
                                 "so the file on your phone is empty. Nothing in the app is lost.", popup=True)
                else:
                    tell_problem("Please choose the file once more", "Your phone closed the app to free some memory while its file list was open. Nothing is lost.", popup=True)
            except Exception as ex:
                remember_problem("After the chooser", ex)

        async def picker_pick_files(**kwargs):
            external_busy["n"] += 1
            try:
                await in_chooser_now({"choosing": kwargs.get("dialog_title") or "a file"})
                return await pdf_file_picker.pick_files(**kwargs)
            finally:
                external_busy["n"] -= 1
                external_busy["until"] = time.time() + 5
                await in_chooser_now(None)
        page.services.append(pdf_file_picker)

        async def export_month_pdf(e):
            transactions = await load_transactions()
            view_year = current_view_date["year"]
            view_month = current_view_date["month"]
            month_txns = []
            for t in transactions:
                try:
                    d = datetime.date.fromisoformat(t["date"])
                except Exception:
                    continue
                if d.year == view_year and d.month == view_month:
                    month_txns.append(t)

            month_name = datetime.date(view_year, view_month, 1).strftime("%B %Y")
            active_name = profile_names_state.get(str(active_profile_state["value"]), f"Profile {active_profile_state['value']}")
            try:
                if ONLINE:
                    await in_browser.parts()
                pdf_bytes = build_transactions_pdf_bytes(f"Monthly Log - {active_name} - {month_name}", month_txns)
            except Exception as ex:
                snack(f"Couldn't create the PDF ({type(ex).__name__}). Please try again.", color="#C62828")
                return
            file_path = await picker_save_file(
                dialog_title="Save Monthly Log",
                file_name=f"{FILE_NAME}_{safe_filename(active_name)}_{safe_filename(month_name)}.pdf",
                file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=["pdf"],
                src_bytes=pdf_bytes,
            )
            file_path = file_path or (page.web and file_path is None)
            snack("PDF saved." if file_path else "Save cancelled.", color="#2E8B57" if file_path else PURPLE_TEXT)

        async def export_year_pdf(e):
            transactions = await load_transactions()
            view_year = current_view_date["year"]
            year_txns = []
            for t in transactions:
                try:
                    d = datetime.date.fromisoformat(t["date"])
                except Exception:
                    continue
                if d.year == view_year:
                    year_txns.append(t)

            active_name = profile_names_state.get(str(active_profile_state["value"]), f"Profile {active_profile_state['value']}")
            try:
                if ONLINE:
                    await in_browser.parts()
                pdf_bytes = build_transactions_pdf_bytes(f"Annual Log - {active_name} - {view_year}", year_txns)
            except Exception as ex:
                snack(f"Couldn't create the PDF ({type(ex).__name__}). Please try again.", color="#C62828")
                return
            file_path = await picker_save_file(
                dialog_title="Save Annual Log",
                file_name=f"{FILE_NAME}_{safe_filename(active_name)}_{view_year}_Annual.pdf",
                file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=["pdf"],
                src_bytes=pdf_bytes,
            )
            file_path = file_path or (page.web and file_path is None)
            snack("PDF saved." if file_path else "Save cancelled.", color="#2E8B57" if file_path else PURPLE_TEXT)

        # -------------------- BACKUP, RESTORE AND DAILY SAFETY COPIES --------------------
        async def collect_backup():
            """Everything the app has saved, as one dictionary. Fails if any part can't be read, so a
            half-empty backup is never made."""
            async def read(key, default):
                raw = await prefs.get(key)
                return json.loads(raw) if raw else default

            profiles_data = {}
            for i in range(1, PROFILE_COUNT + 1):
                profiles_data[str(i)] = {
                    "transactions": await read(f"money_transactions_{i}", []),
                    "budgets": await read(f"category_budgets_{i}", {}),
                    "quick_add": await read(f"quick_add_shortcuts_{i}", []),
                    "recurring": await read(f"recurring_rules_{i}", []),
                }

            # Everything else you'd hate to lose on a new phone: Ajo groups, debts, goals, your
            # custom categories, alert rules and saved salary calculations.
            extras = {}
            for key in BACKUP_EXTRA_KEYS:
                val = await prefs.get(key)
                if val:
                    extras[key] = val
            settings = {}
            for key in BACKUP_SETTING_KEYS:
                val = await prefs.get(key)
                if val not in (None, ""):
                    settings[key] = str(val)
            if settings:
                extras["settings"] = settings

            return {
                "app": f"{APP_NAME}",
                "backup_version": 3,
                "extras": extras,
                "created": datetime.datetime.now().isoformat(),
                "user_name": (await prefs.get("user_name")) or "",
                "profile_names": dict(profile_names_state),
                "profiles": profiles_data,
            }

        # The app also keeps its own copy of everything, once a day, in its private folder. If a
        # record is ever lost or changed by mistake, one of the last 7 days can be put back.
        SAFETY_NAME = re.compile(r"(\d{4}-\d{2}-\d{2})_(\d+)(_before)?\.nfh")

        def safety_dir():
            base = os.getenv("FLET_APP_STORAGE_DATA")
            if not base:
                return None
            folder = os.path.join(base, "safety_copies")
            # Newer Flet keeps the app's files in another folder of the phone: bring older copies along.
            older = os.path.join(os.path.dirname(os.path.dirname(base)), "app_flutter", "safety_copies")
            if os.path.isdir(older) and not os.path.exists(folder):
                try:
                    os.makedirs(base, exist_ok=True)
                    os.replace(older, folder)
                except OSError:
                    pass
            return folder

        def list_safety_copies():
            """[{path, date, entries, before}], newest first."""
            folder = safety_dir()
            out = []
            try:
                for name in os.listdir(folder):
                    m = SAFETY_NAME.fullmatch(name)
                    if m:
                        path = os.path.join(folder, name)
                        out.append({"path": path, "date": m.group(1), "entries": int(m.group(2)),
                                    "before": bool(m.group(3)), "saved": os.path.getmtime(path)})
            except (OSError, TypeError):
                return []
            return sorted(out, key=lambda c: c["saved"], reverse=True)

        async def make_safety_copy(before_restore=False):
            """Returns True if a copy was written. An empty app is not copied."""
            folder = safety_dir()
            if not folder:
                return False
            data = await collect_backup()
            entries = sum(len(p["transactions"]) for p in data["profiles"].values())
            if not entries and not any(k != "settings" for k in data["extras"]):
                return False
            today_s = datetime.date.today().isoformat()

            def write():
                os.makedirs(folder, exist_ok=True)
                path = os.path.join(folder, f"{today_s}_{entries}{'_before' if before_restore else ''}.nfh")
                with open(path + ".tmp", "wb") as f:
                    f.write(zlib.compress(json.dumps(data).encode("utf-8"), 6))
                os.replace(path + ".tmp", path)
                copies = list_safety_copies()
                daily = [c for c in copies if not c["before"]]
                seen_days, keep = set(), set()
                for c in daily:                       # the newest copy of each of the last 7 days
                    if c["date"] not in seen_days and len(seen_days) < 7:
                        seen_days.add(c["date"])
                        keep.add(c["path"])
                if daily:                             # and always the fullest one
                    keep.add(max(daily, key=lambda c: c["entries"])["path"])
                keep |= {c["path"] for c in [c for c in copies if c["before"]][:2]}
                for c in copies:
                    if c["path"] not in keep:
                        try:
                            os.remove(c["path"])
                        except OSError:
                            pass
            await asyncio.to_thread(write)
            return True

        def remove_old_engine():
            """An update to a newer Flet leaves the old Python engine behind in the app's private folder
            (tens of megabytes). These two folders only ever hold program files, never your records."""
            data = os.getenv("FLET_APP_STORAGE_DATA") or ""
            if os.path.basename(data) == "data" and os.path.basename(os.path.dirname(data)) == "files":
                for name in ("python_bundle", "python_site_packages"):
                    shutil.rmtree(os.path.join(os.path.dirname(data), "flet", name), ignore_errors=True)

        async def daily_safety_copy():
            try:
                today_s = datetime.date.today().isoformat()
                if not any(c["date"] == today_s and not c["before"] for c in list_safety_copies()):
                    await make_safety_copy()
            except Exception:
                pass  # e.g. a list couldn't be read: better no copy than a half-empty one

        async def photos_needed():
            """The names of the photos of receipts that belong to an entry, in every profile."""
            if ONLINE or not os.getenv("FLET_APP_STORAGE_DATA"):
                return set()
            import phone_photos
            if not await asyncio.to_thread(os.path.isdir, phone_photos.folder()):
                return set()
            return {n for i in range(1, PROFILE_COUNT + 1) for n in phone_photos.names_of(json.loads(await prefs.get(f"money_transactions_{i}") or "[]"))}

        async def photos_tidied():
            """Photos that no entry needs any more go, nine days later."""
            if ONLINE:
                return
            try:
                import phone_photos
                if await asyncio.to_thread(lambda: bool(phone_photos.folder()) and os.path.isdir(phone_photos.folder())):
                    await asyncio.to_thread(phone_photos.tidy, await photos_needed())
            except Exception as ex:  # a list that couldn't be read: then nothing is thrown away
                remember_problem("Receipts", ex)

        async def papers_here():
            """Your documents on this phone (see papers.py); [] when there are none."""
            if ONLINE or not os.path.isdir(os.path.join(os.getenv("FLET_APP_STORAGE_DATA") or "", "papers")):
                return []
            import papers
            try:
                return await asyncio.to_thread(papers.load)
            except Exception as ex:
                remember_problem("Documents", ex)
                return []

        async def backup_data(e, photos=True, papers_word=""):
            """papers_word: your documents go along, locked with this word."""
            zipped, n_photos, too_many = b"", 0, 0
            parcel, n_papers, papers_left, mine = b"", 0, 0, []
            try:
                backup_obj = await collect_backup()
                if photos and not ONLINE:
                    import phone_photos
                    zipped, n_photos, too_many = await asyncio.to_thread(phone_photos.pack, await photos_needed())
                if papers_word:
                    import papers
                    mine = await papers_here()
                    parcel, n_papers, papers_left = await asyncio.to_thread(papers.lock_up, mine, papers_word)
            except Exception:
                storage_problem()
                return
            backup_bytes, ext = make_branded_file("backup_card.png", json.dumps(backup_obj).encode("utf-8"))
            backup_bytes = with_photos(with_photos(backup_bytes, zipped), parcel, _PAPER_CHUNK)

            file_path = await picker_save_file(
                dialog_title="Save Backup File",
                file_name=f"{FILE_NAME}_Backup_{datetime.date.today().isoformat()}.{ext}",
                file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=[ext],
                src_bytes=backup_bytes,
            )
            file_path = file_path or (page.web and file_path is None)  # web: the browser downloads it and returns nothing
            if file_path:
                await prefs.set("last_backup_on", datetime.date.today().isoformat())
                if parcel:
                    await prefs.set("papers_backup", json.dumps({"on": datetime.date.today().isoformat(), "ids": [p["id"] for p in mine] if not papers_left else []}))
            along = " and ".join(f"{n} {word}{'s' if n != 1 else ''}" for n, word in ((n_photos, "receipt"), (n_papers, "document")) if n)
            saved = "Backup saved for all 3 profiles" + (f", with {along}" if along else "") + "! Keep this file somewhere safe." + (f" ({too_many} older receipts didn't fit.)" if too_many else "") + (f" ({papers_left} document{'s' if papers_left != 1 else ''} didn't fit.)" if papers_left else "")
            show_dialog(ft.SnackBar(ft.Text(saved if file_path else "Backup cancelled.", color="white"), bgcolor=PURPLE_TEXT, duration=ft.Duration(seconds=3), behavior=ft.SnackBarBehavior.FLOATING, margin=SNACK_MARGIN))
            redraw()

        async def open_backup_dialog(e=None):
            last = await prefs.get("last_backup_on")
            try:
                last_d = datetime.date.fromisoformat(last)
                ago = (datetime.date.today() - last_d).days
                last_text = (f"Last backup file: {last_d.strftime('%d %b %Y').lstrip('0')} "
                             f"({'today' if ago == 0 else 'yesterday' if ago == 1 else f'{ago} days ago'})")
                last_color = "#2E7D32" if ago <= 30 else "#C62828"
            except (TypeError, ValueError):
                last_text, last_color = "You haven't saved a backup file yet.", "#C62828"

            try:
                photos = len(await photos_needed())
            except Exception:
                photos = 0
            photos_too = ft.Checkbox(value=True, active_color="#2E8B57", label=f"With my receipts ({photos} photo{'s' if photos != 1 else ''})", label_style=ft.TextStyle(color=DARK_TEXT, size=13))
            n_papers = len(await papers_here())
            papers_word, papers_wrong = dlg_field(hint_text="Your secret word", max_length=60, password=True, can_reveal_password=True), ft.Text("", color="red", size=12, visible=False)
            papers_word_box = ft.Column([papers_word, ft.Text("It locks your documents inside the file. Nobody can open them without it, not even you, so write it down.", color="#666666", size=11), papers_wrong], spacing=4, tight=True)

            def papers_yes_no(ev):
                papers_word_box.visible = bool(papers_too.value)
                redraw()
            papers_too = ft.Checkbox(value=True, active_color="#2E8B57", label=f"With my documents ({n_papers})", label_style=ft.TextStyle(color=DARK_TEXT, size=13), on_change=papers_yes_no)

            async def save_now(ev):
                word = (papers_word.value or "").strip() if n_papers and papers_too.value else ""
                if n_papers and papers_too.value and len(word) < 6:
                    papers_wrong.value, papers_wrong.visible = "Type a word of 6 letters or more, or take the tick away.", True
                    redraw()
                    return
                page.pop_dialog()
                await backup_data(ev, photos=bool(photos_too.value), papers_word=word)

            async def pick_file(ev):
                page.pop_dialog()
                await restore_data(ev)

            def copy_row(c):
                d = datetime.date.fromisoformat(c["date"])
                days = (datetime.date.today() - d).days
                when = "Today" if days == 0 else "Yesterday" if days == 1 else d.strftime("%a %d %b").replace(" 0", " ")
                what = f"{c['entries']} entr{'y' if c['entries'] == 1 else 'ies'}" + (", before your last restore" if c["before"] else "")

                async def put_back(ev):
                    page.pop_dialog()

                    def read():
                        with open(c["path"], "rb") as f:
                            return json.loads(zlib.decompress(f.read()).decode("utf-8"))
                    try:
                        ask_restore(await asyncio.to_thread(read))
                    except Exception:
                        show_dialog(ft.SnackBar(ft.Text("That copy couldn't be opened. Please choose another one.", color="white"),
                                                     bgcolor="#C62828", behavior=ft.SnackBarBehavior.FLOATING,
                                                     margin=SNACK_MARGIN))
                        redraw()

                return ft.Row(
                    [ft.Icon(ft.Icons.HISTORY_ROUNDED, color=PURPLE_TEXT, size=18),
                     ft.Column([ft.Text(when, color=PURPLE_TEXT, size=13, weight=ft.FontWeight.BOLD),
                                ft.Text(what, color="#666666", size=11)], spacing=0, tight=True, expand=True),
                     ft.TextButton("Put back", on_click=put_back, style=ft.ButtonStyle(color="#C62828"))],
                    spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER)

            copies = list_safety_copies()
            google, google_rows = phone_copy.notes(_android_activity) if on_android(page) else None, []
            if google is not None:
                good, says = phone_copy.words(google, datetime.datetime.now())
                google_rows = [ft.Divider(height=1, color="#DDDDDD"),
                               ft.Row([ft.Icon(ft.Icons.CLOUD_DONE_ROUNDED if good else ft.Icons.CLOUD_QUEUE_ROUNDED, color="#2E8B57" if good else "#EF6C00", size=20),
                                       ft.Column([ft.Text("In your Google account", color=PURPLE_TEXT, size=13, weight=ft.FontWeight.BOLD), ft.Text(says, color="#666666", size=11)], spacing=0, tight=True, expand=True)],
                                      spacing=8, vertical_alignment=ft.CrossAxisAlignment.START)]
            show_dialog(ft.AlertDialog(
                scrollable=True, modal=True, bgcolor="#FFFFFF",
                title=ft.Text("Backup & restore", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                content=ft.Container(
                    content=ft.Column(
                        [
                            ft.Text(last_text, color=last_color, size=13, weight=ft.FontWeight.BOLD),
                            *([photos_too] if photos else []),
                            *([papers_too, papers_word_box] if n_papers else []),
                            ft.ElevatedButton(content=ft.Text("Save a backup file", color="white", weight=ft.FontWeight.BOLD),
                                              on_click=save_now, style=ft.ButtonStyle(bgcolor="#2E8B57")),
                            ft.OutlinedButton(content=ft.Text("Restore from a file", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                                              on_click=pick_file, style=ft.ButtonStyle(side=ft.BorderSide(1, PURPLE_TEXT))),
                            *google_rows,
                            ft.Divider(height=1, color="#DDDDDD"),
                            ft.Text("Copies on this phone", color=PURPLE_TEXT, size=13, weight=ft.FontWeight.BOLD),
                            ft.Text("The app keeps a copy of everything once a day, for 7 days. Deleting the app deletes "
                                    "them too, so save a backup file as well.", color="#666666", size=11),
                        ] + ([copy_row(c) for c in copies] or
                             [ft.Text("No copy yet. The first one is made a few seconds after you open the app with records in it.",
                                      color="#666666", size=12)]),
                        tight=True, spacing=10, horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    ),
                    width=300,
                ),
                actions=[
                    ft.TextButton("How it works", on_click=lambda ev: (page.pop_dialog(), show_backup_help(ev)), style=ft.ButtonStyle(color=PURPLE_TEXT)),
                    ft.TextButton("Close", on_click=lambda ev: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT)),
                ],
                actions_alignment=ft.MainAxisAlignment.END,
            ))

        async def restore_data(e):
            result = await picker_pick_files(
                dialog_title="Select Backup File to Restore",
                file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=["png", "json"],
                allow_multiple=False,
                with_data=True,
            )
            files = getattr(result, "files", result)
            if not files:
                show_dialog(ft.SnackBar(ft.Text("Restore cancelled.", color="white"), bgcolor=PURPLE_TEXT, duration=ft.Duration(seconds=3), behavior=ft.SnackBarBehavior.FLOATING, margin=SNACK_MARGIN))
                redraw()
                return

            picked = files[0]
            if not getattr(picked, "bytes", None):
                show_dialog(ft.SnackBar(ft.Text("Could not read that file. Please try again.", color="white"), bgcolor="#C62828", duration=ft.Duration(seconds=3), behavior=ft.SnackBarBehavior.FLOATING, margin=SNACK_MARGIN))
                redraw()
                return

            try:
                try:
                    backup_obj = json.loads(read_branded_file(bytes(picked.bytes)).decode("utf-8"))
                except ValueError as ve:
                    if str(ve) == "photo":
                        show_dialog(ft.SnackBar(ft.Text(PHOTO_STRIPPED_MSG, color="white"), bgcolor="#C62828", duration=ft.Duration(seconds=7), behavior=ft.SnackBarBehavior.FLOATING, margin=SNACK_MARGIN))
                        redraw()
                        return
                    raise

                if isinstance(backup_obj, dict) and "members" in backup_obj and "profiles" not in backup_obj:
                    await take_in_group(bytes(picked.bytes))  # an Ajo group from its admin, not a backup
                    return
                if not isinstance(backup_obj, dict) or not ("profiles" in backup_obj or "money_transactions" in backup_obj):
                    show_dialog(ft.SnackBar(ft.Text("That doesn't look like a valid backup file.", color="white"), bgcolor="#C62828", duration=ft.Duration(seconds=5), behavior=ft.SnackBarBehavior.FLOATING, margin=SNACK_MARGIN))
                    redraw()
                    return

                ask_restore(backup_obj, b"" if ONLINE else photos_in(bytes(picked.bytes)), b"" if ONLINE else photos_in(bytes(picked.bytes), _PAPER_CHUNK))
            except Exception:
                show_dialog(ft.SnackBar(ft.Text("That doesn't look like a valid backup file.", color="white"), bgcolor="#C62828", duration=ft.Duration(seconds=3), behavior=ft.SnackBarBehavior.FLOATING, margin=SNACK_MARGIN))
                redraw()

        def ask_papers_word(parcel, then):
            """The documents in a backup open with the word that locked them. then(how many came back) goes on with the rest."""
            import papers
            word, wrong = dlg_field(hint_text="Your secret word", max_length=60, password=True, can_reveal_password=True), ft.Text("", color="red", size=12)

            async def go(ev):
                wrong.value = "One moment…"
                redraw()
                try:
                    n = await asyncio.to_thread(papers.open_up, parcel, (word.value or "").strip())
                except papers.WrongWord:
                    wrong.value = "That is not the word."
                    redraw()
                    return
                except Exception as ex:
                    remember_problem("Documents from the backup", ex)
                    wrong.value = "The documents in this file are damaged."
                    redraw()
                    return
                page.pop_dialog()
                await then(n)

            async def leave(ev):
                page.pop_dialog()
                await then(0)
            show_dialog(ft.AlertDialog(
                scrollable=True, modal=True, bgcolor="#FFFFFF",
                title=ft.Text("Your documents", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                content=ft.Container(ft.Column([ft.Text("They are in this backup too, locked. Type the word that you chose when you saved it.", color=DARK_TEXT, size=13), word, wrong], tight=True, spacing=10), width=300),
                actions=[ft.TextButton("Without them", on_click=leave, style=ft.ButtonStyle(color=PURPLE_TEXT)), ft.ElevatedButton("Open", on_click=go, style=ft.ButtonStyle(bgcolor="#2E8B57", color="white"))],
                actions_alignment=ft.MainAxisAlignment.END))
            redraw()

        def ask_restore(backup_obj, photos=b"", parcel=b""):
            try:
                made = datetime.date.fromisoformat(str(backup_obj.get("created", ""))[:10]).strftime("%d %B %Y").lstrip("0")
            except ValueError:
                made = ""
            entries = sum(len(p.get("transactions") or []) for p in (backup_obj.get("profiles") or {}).values())
            entries = entries or len(backup_obj.get("money_transactions") or [])

            async def do_restore(ev):
                page.pop_dialog()
                if parcel:
                    ask_papers_word(parcel, go_on)
                else:
                    await go_on()

            async def go_on(n_papers=0):
                try:
                    await make_safety_copy(before_restore=True)  # so this restore can itself be undone
                except Exception:
                    pass
                if photos:
                    try:
                        import phone_photos
                        await asyncio.to_thread(phone_photos.unpack, photos)
                    except Exception as ex:
                        remember_problem("Receipts from the backup", ex)
                prefs.restoring = True
                try:
                    await apply_backup(backup_obj, f" {n_papers} document{'s are' if n_papers != 1 else ' is'} back too." if n_papers else "")
                except Exception:
                    show_dialog(ft.SnackBar(ft.Text("The restore stopped before the end. Please try it again.", color="white"), bgcolor="#C62828", duration=ft.Duration(seconds=4), behavior=ft.SnackBarBehavior.FLOATING, margin=SNACK_MARGIN))
                    redraw()
                finally:
                    prefs.restoring = False

            show_dialog(ft.AlertDialog(
                scrollable=True, modal=True, bgcolor="#FFFFFF",
                title=ft.Text("Restore this backup?", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                content=ft.Text(
                    (f"Made on {made}, with {entries} entries.\n\n" if made else "") +
                    "Your money entries, budgets, Quick Add shortcuts and repeating entries on this phone will be "
                    f"REPLACED by the ones in it. {countries.circle()} groups, debts, cash books, trades, categories, to-dos and savings goals are added to what "
                    "you already have.",
                    color=DARK_TEXT, size=13),
                actions=[
                    ft.TextButton("Cancel", on_click=lambda ev: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT)),
                    ft.ElevatedButton("Restore", on_click=do_restore, style=ft.ButtonStyle(bgcolor="#C62828", color="white")),
                ],
                actions_alignment=ft.MainAxisAlignment.END,
            ))
            redraw()

        async def apply_backup(backup_obj, more=""):
            if "profiles" in backup_obj:
                # New-format backup: restore all 3 profiles, each into its own correct slot
                for i in range(1, PROFILE_COUNT + 1):
                    profile_data = backup_obj["profiles"].get(str(i), {"transactions": [], "budgets": {}})
                    await prefs.set(f"money_transactions_{i}", json.dumps(profile_data.get("transactions", [])))
                    await prefs.set(f"category_budgets_{i}", json.dumps(profile_data.get("budgets", {})))
                    if "quick_add" in profile_data:
                        await prefs.set(f"quick_add_shortcuts_{i}", json.dumps(profile_data.get("quick_add", [])))
                    if isinstance(profile_data.get("recurring"), list):
                        await save_recurring(profile_data["recurring"], i)
                restored_names = backup_obj.get("profile_names", {})
                if restored_names:
                    profile_names_state.clear()
                    profile_names_state.update(restored_names)
                    await save_profile_names(profile_names_state)
                    paint_top_bar()
                restore_msg = "Backup restored! All 3 profiles are back."
            else:
                # Older backup format: only had one profile's data, restore into the currently active profile
                await save_transactions(backup_obj.get("money_transactions", []))
                restore_msg = "Backup restored into the current profile (older backup format)."

            await merge_backup_extras(backup_obj.get("extras", {}) or {})

            if backup_obj.get("user_name"):
                await prefs.set("user_name", backup_obj["user_name"])
                saved_name_state["value"] = str(backup_obj["user_name"]).strip()

            # Open the app afresh, so the names, categories, settings and look from the backup all show.
            build_gen["stay_unlocked"] = True
            await build_main_app()
            show_dialog(ft.SnackBar(ft.Text(restore_msg + more, color="white"), bgcolor="#2E8B57", duration=ft.Duration(seconds=4), behavior=ft.SnackBarBehavior.FLOATING, margin=SNACK_MARGIN))
            redraw()

        async def merge_backup_extras(extras):
            """Adds the backup's extras to what's on the phone without throwing anything away."""
            async def get_json(key, default):
                try:
                    raw = await prefs.get(key)
                    return json.loads(raw) if raw else default
                except Exception:
                    return default
            def parse(key, default):
                try:
                    return json.loads(extras[key]) if key in extras else default
                except Exception:
                    return default

            # Ajo groups: add the ones this phone doesn't have yet (same group = keep the phone's copy).
            b_groups = [g for g in parse("ajo_groups", []) if is_valid_ajo_group(g)]
            if b_groups:
                cur = await load_ajo_groups()
                have = {g["id"] for g in cur}
                cur.extend(g for g in b_groups if g["id"] not in have)
                await save_ajo_groups(cur)
                if not await prefs.get("active_ajo_group_id") and cur:
                    await save_active_ajo_id(cur[0]["id"])

            # Live groups: with their keys this phone goes on where the other one stopped.
            b_live = parse("ajo_live", {})
            if isinstance(b_live, dict) and b_live:
                cur, here = await get_json("ajo_live", {}), {g["id"] for g in await load_ajo_groups()}
                await prefs.set("ajo_live", json.dumps({**{k: v for k, v in b_live.items() if k in here}, **(cur if isinstance(cur, dict) else {})}))
                if live_ui["it"] is not None:
                    await live_ui["it"].load()
                else:
                    await live()

            # Custom categories
            b_cats = parse("category_changes", None)
            if isinstance(b_cats, dict):
                cur = await load_category_changes()
                added = dict(b_cats.get("added", {}))
                added.update(cur.get("added", {}))
                removed = sorted((set(b_cats.get("removed", [])) | set(cur.get("removed", []))) - set(added))
                await save_category_changes({"added": added, "removed": removed})
                await apply_saved_category_changes()

            # App settings (theme, animations, vibration, hidden amounts, SMS import position)
            b_settings = extras.get("settings")
            if isinstance(b_settings, dict):
                for key, val in b_settings.items():
                    if key == "storm_best" and not await better_game(val):
                        continue
                    if key in BACKUP_SETTING_KEYS and isinstance(val, str):
                        await prefs.set(key, val)

            # Alert category rules
            b_rules = parse(ALERT_RULES_KEY, [])
            if b_rules:
                cur = await load_alert_rules()
                have = {r.get("keyword") for r in cur}
                cur.extend(r for r in b_rules if isinstance(r, dict) and r.get("keyword") not in have)
                await save_alert_rules(cur)

            # Savings goals: add the ones this phone doesn't have yet.
            b_goals = [g for g in parse("savings_goals", []) if isinstance(g, dict) and g.get("id")]
            if b_goals:
                cur = await get_json("savings_goals", [])
                cur = cur if isinstance(cur, list) else []
                have = {g.get("id") for g in cur if isinstance(g, dict)}
                cur.extend(g for g in b_goals if g["id"] not in have)
                await prefs.set("savings_goals", json.dumps(cur))

            # Month-end to-do items: add the ones this phone doesn't have yet.
            b_todos = [t for t in parse("month_todos", []) if isinstance(t, dict) and t.get("id")]
            if b_todos:
                cur = await get_json("month_todos", [])
                cur = cur if isinstance(cur, list) else []
                have = {t.get("id") for t in cur if isinstance(t, dict)}
                cur.extend(t for t in b_todos if t["id"] not in have)
                await prefs.set("month_todos", json.dumps(cur))

            # Debts: add the ones this phone doesn't have yet.
            b_debts = [d for d in parse("debts", []) if isinstance(d, dict) and d.get("id")]
            if b_debts:
                cur = await get_json("debts", [])
                cur = cur if isinstance(cur, list) else []
                have = {d.get("id") for d in cur if isinstance(d, dict)}
                cur.extend(d for d in b_debts if d["id"] not in have)
                await prefs.set("debts", json.dumps(cur))

            # Cash books: add the ones this phone doesn't have yet. Of the same book, the one in which more is written stays.
            if "cash_books" in extras:
                import cash_book
                try:
                    b_books = cash_book.read(extras["cash_books"])
                except Exception:
                    b_books = []
                if b_books:
                    await prefs.set("cash_books", cash_book.write(cash_book.together(cash_book.read(await prefs.get("cash_books")), b_books)))

            # Days marked "nothing today", challenges, and the worlds you discovered: both sides together.
            b_quiet = [d for d in parse("quiet_days", []) if isinstance(d, str)]
            if b_quiet:
                cur = await get_json("quiet_days", [])
                await prefs.set("quiet_days", json.dumps(sorted(set(b_quiet) | {d for d in cur if isinstance(d, str)})[-800:]))
            b_challenges = [c for c in parse("challenges", []) if habits.sound_challenge(c)]
            if b_challenges:
                cur = [c for c in await get_json("challenges", []) if habits.sound_challenge(c)]
                have = {c["id"] for c in cur}
                await prefs.set("challenges", json.dumps(cur + [c for c in b_challenges if c["id"] not in have]))
            b_worlds = parse("worlds_found", {})
            if isinstance(b_worlds, dict) and b_worlds:
                cur = await get_json("worlds_found", {})
                cur = cur if isinstance(cur, dict) else {}
                for k, since in b_worlds.items():
                    if k in habits.WORLDS and isinstance(since, str):
                        cur[k] = min(since, cur.get(k) or since)
                await prefs.set("worlds_found", json.dumps(cur))

            # What you own, how it grew, your plan out of debt, and who you are in your groups: what this phone knows counts.
            ahead = [key for key in ("my_things", "worth_months", "debt_plan", "ajo_mine") if key in extras]
            if ahead:
                import planner
                for key in ahead:
                    both = planner.together(key, await prefs.get(key), extras[key])
                    if both:
                        await prefs.set(key, both)

            # Trading: the trades, the money with brokers, and the link to MT5.
            traded = [key for key in ("trades", "trading", "trade_link", "broker_moves", "broker_balances") if key in extras]
            if traded:
                import forex
                for key in traded:
                    both = forex.together(key, await prefs.get(key), extras[key])
                    if both:
                        await prefs.set(key, both)
                if await prefs.get("trade_link"):
                    await (await trading()).begin()

            # Saved salary calculations: only fill in if this phone has none.
            if "salary_history" in extras and not await get_json("salary_history", []):
                await prefs.set("salary_history", extras["salary_history"])

        def show_backup_help(e):
            dlg = ft.AlertDialog(scrollable=True, 
                modal=True,
                bgcolor="#FFFFFF",
                title=ft.Text("How backup works", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                content=ft.Container(
                    content=ft.Column(
                        [
                            ft.Text(
                                "This app has no login. Everything is saved on this phone only, so a backup file is the only way "
                                "to move to a new phone or to come back after deleting the app.",
                                color=DARK_TEXT, size=13
                            ),
                            ft.Text("Saving a backup file", weight=ft.FontWeight.BOLD, color="#C62828", size=13),
                            ft.Text(
                                f"One file holds everything: all 3 profiles, your {countries.circle()} groups, debts, savings goals, to-dos, cash books, trades, categories, "
                                "what you own and, if you want, the photos of your receipts and your documents. The documents are locked inside it with a word that you "
                                "choose. Your app lock PIN is not in it. Save it to Google Drive or email it to yourself, not only to this phone.",
                                color=DARK_TEXT, size=12
                            ),
                            ft.Text("What the file looks like", weight=ft.FontWeight.BOLD, color="#C62828", size=13),
                            ft.Text(
                                "It looks like a purple picture with the logo and the word BACKUP. Your records are inside "
                                "that picture. Older .json backups still work too.",
                                color=DARK_TEXT, size=12
                            ),
                            ft.Text("Sending it on WhatsApp", weight=ft.FontWeight.BOLD, color="#C62828", size=13),
                            ft.Text(
                                "Send it as a DOCUMENT (📎, then Document), never as a photo. WhatsApp shrinks photos and the records "
                                "inside are lost.",
                                color=DARK_TEXT, size=12, weight=ft.FontWeight.BOLD
                            ),
                            ft.Text("Copies on this phone", weight=ft.FontWeight.BOLD, color="#C62828", size=13),
                            ft.Text(
                                "Once a day the app also keeps its own copy, for 7 days. Use one if an entry was deleted or changed by "
                                "mistake. Before every restore the app makes a copy first, so a restore can be undone.",
                                color=DARK_TEXT, size=12
                            ),
                        ],
                        spacing=10, tight=True,
                    ),
                    width=300,
                ),
                actions=[ft.TextButton("Got it", on_click=lambda e: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT))],
                actions_alignment=ft.MainAxisAlignment.END,
            )
            show_dialog(dlg)

        today = datetime.date.today()
        current_view_date = {"year": today.year, "month": today.month}

        active_profile_state["value"] = await load_active_profile()
        profile_names_state.update(await load_profile_names())

        def build_type_toggle(initial_value, on_white=False):
            state = {"value": initial_value}
            idle_bg = "#9E9E9E" if on_white else ft.Colors.with_opacity(0.3, ft.Colors.WHITE)
            income_btn = ft.ElevatedButton(
                content=ft.Text("Income", weight=ft.FontWeight.BOLD, size=13, color="white"),
                style=ft.ButtonStyle(bgcolor="#2E8B57" if initial_value == "income" else idle_bg),
            )
            expense_btn = ft.ElevatedButton(
                content=ft.Text("Expense", weight=ft.FontWeight.BOLD, size=13, color="white"),
                style=ft.ButtonStyle(bgcolor="#C62828" if initial_value == "expense" else idle_bg),
            )

            def select(val):
                def handler(e):
                    state["value"] = val
                    income_btn.style = ft.ButtonStyle(bgcolor="#2E8B57" if val == "income" else idle_bg)
                    expense_btn.style = ft.ButtonStyle(bgcolor="#C62828" if val == "expense" else idle_bg)
                    redraw()
                return handler

            income_btn.on_click = select("income")
            expense_btn.on_click = select("expense")
            row = ft.Row([income_btn, expense_btn], spacing=8, alignment=ft.MainAxisAlignment.CENTER)
            return row, state

        def open_category_list(on_pick):
            """The list of categories in a pop-up; calls on_pick(name)."""
            def pick(cat):
                def handler(e):
                    page.pop_dialog()
                    on_pick(cat)
                    redraw()
                return handler
            rows = [
                ft.Container(
                    ft.Row([ft.Container(ft.Icon(category_icon(c), color=PURPLE_TEXT, size=18), width=34, height=34, border_radius=10,
                                         bgcolor="#F3E9FF", alignment=ft.Alignment(0, 0)),
                            ft.Text(c, color=PURPLE_TEXT, weight=ft.FontWeight.BOLD, size=14, expand=True)], spacing=12),
                    on_click=pick(c), ink=True, border_radius=10, padding=ft.Padding(left=4, right=4, top=5, bottom=5))
                for c in CATEGORY_OPTIONS
            ]
            show_dialog(ft.AlertDialog(
                scrollable=True, modal=True, bgcolor="#FFFFFF",
                title=ft.Text("Choose a category", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                content=ft.Container(ft.Column(rows, spacing=2, tight=True), width=280),
                actions=[ft.TextButton("Cancel", on_click=lambda e: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT))],
                actions_alignment=ft.MainAxisAlignment.END,
            ))

        def build_category_picker(initial_value, on_pick=None):
            state = {"value": initial_value}
            label_text = ft.Text(initial_value, color=PURPLE_TEXT, weight=ft.FontWeight.BOLD, size=14, expand=True)
            label_icon = ft.Icon(category_icon(initial_value), color=PURPLE_TEXT, size=18)

            def picked(cat):
                state["value"] = cat
                label_text.value = cat
                label_icon.icon = category_icon(cat)
                if on_pick is not None:
                    on_pick(cat)

            picker_btn = ft.Container(
                ft.Row([label_icon, label_text, ft.Icon(ft.Icons.ARROW_DROP_DOWN, color=PURPLE_TEXT)], spacing=8),
                on_click=lambda e: open_category_list(picked), ink=True, bgcolor="#FFFFFF", border=ft.Border.all(1, PURPLE_TEXT),
                border_radius=10, padding=ft.Padding(left=12, right=6, top=10, bottom=10), width=300,
            )
            return picker_btn, state

        def profile_name(num=None):
            num = num or active_profile_state["value"]
            return profile_names_state.get(str(num), f"Profile {num}")

        async def switch_to_profile(profile_num):
            active_profile_state["value"] = profile_num
            await save_active_profile(profile_num)
            current_view_date["year"] = datetime.date.today().year
            current_view_date["month"] = datetime.date.today().month
            mt_shown["n"] = 30
            page.pop_dialog()
            paint_top_bar()
            await refresh_open_page()

        def open_rename_dialog(profile_num):
            name_field = NFTextField(
                value=profile_names_state.get(str(profile_num), f"Profile {profile_num}"),
                bgcolor="#FFFFFF", border_color=PURPLE_TEXT, color=PURPLE_TEXT,
                text_style=ft.TextStyle(color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                autofocus=True,
                capitalization=ft.TextCapitalization.WORDS,
                max_length=30,
            )
            name_field.on_change = with_length_warning(name_field, 30)

            async def save_rename(e):
                new_name = (name_field.value or "").strip() or f"Profile {profile_num}"
                profile_names_state[str(profile_num)] = new_name
                await save_profile_names(profile_names_state)
                page.pop_dialog()
                page.pop_dialog()
                paint_top_bar()
                await refresh_open_page()

            rename_dlg = ft.AlertDialog(scrollable=True, 
                modal=True,
                bgcolor="#FFFFFF",
                title=ft.Text("Rename profile", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                content=ft.Container(content=name_field, width=260),
                actions=[
                    ft.TextButton("Cancel", on_click=lambda e: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT)),
                    ft.TextButton("Save", on_click=save_rename, style=ft.ButtonStyle(color=PURPLE_TEXT)),
                ],
                actions_alignment=ft.MainAxisAlignment.END,
            )
            show_dialog(rename_dlg)

        def open_profile_picker(e=None):
            def switch(num):
                async def go(ev):
                    await switch_to_profile(num)
                return go
            rows = []
            for i in range(1, PROFILE_COUNT + 1):
                on = i == active_profile_state["value"]
                rows.append(ft.Container(
                    ft.Row([ft.Icon(ft.Icons.CHECK_CIRCLE_ROUNDED if on else ft.Icons.RADIO_BUTTON_UNCHECKED, color="#2E8B57" if on else "#888888", size=22),
                            ft.Text(profile_name(i), color=PURPLE_TEXT, weight=ft.FontWeight.BOLD, size=15, expand=True, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                            ft.IconButton(icon=ft.Icons.EDIT_ROUNDED, icon_color="#1E88E5", icon_size=18, tooltip="Rename", on_click=lambda ev, n=i: open_rename_dialog(n))],
                           spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    on_click=switch(i), ink=True, border_radius=12, bgcolor="#F3E9FF" if on else None, padding=ft.Padding(left=10, right=0, top=4, bottom=4)))
            show_dialog(ft.AlertDialog(
                scrollable=True, modal=True, bgcolor="#FFFFFF",
                title=ft.Text("Profiles", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                content=ft.Container(ft.Column([ft.Text("Keep separate books, for example Personal and Business. Each one has its own entries and budgets.",
                                                        color=DARK_TEXT, size=12)] + rows, spacing=6, tight=True), width=290),
                actions=[ft.TextButton("Close", on_click=lambda ev: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT))],
                actions_alignment=ft.MainAxisAlignment.END,
            ))

        # ==================================================================
        # MONEY PAGE
        # ==================================================================
        mt_month_label = ft.Text("", size=15, weight=ft.FontWeight.BOLD, color="white", text_align=ft.TextAlign.CENTER, expand=True)
        mt_in_text = ft.Text("", size=16, weight=ft.FontWeight.W_800, color=MONEY_GREEN, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)
        mt_out_text = ft.Text("", size=16, weight=ft.FontWeight.W_800, color=MONEY_RED, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)
        mt_left_text = ft.Text("", size=16, weight=ft.FontWeight.W_800, color="white", max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)
        mt_fee_text = ft.Text("", size=11, color=SOFT_TEXT, visible=False)
        mt_body = ft.Column([], spacing=12, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        money_view = {"tab": "list"}  # list, charts or budgets
        last_auto_ingest = {"t": 0.0}

        def when_key(pair):
            """Newest first, by the date and time the money moved (for bank alerts: when the alert
            arrived), not by the order the entries were saved in. Same date and time: the one saved
            last comes first. Entries without a time sit after the timed ones of that day."""
            idx, t = pair
            hm = (t.get("time") or "")[:5]
            return (t.get("date", ""), 1 if hm else 0, hm, -idx)

        def day_name(iso):
            try:
                d = datetime.date.fromisoformat(iso)
            except (TypeError, ValueError):
                return iso or "No date"
            days = (datetime.date.today() - d).days
            if days == 0:
                return "Today"
            if days == 1:
                return "Yesterday"
            return f"{d.strftime('%a')} {d.day} {d.strftime('%B')}" + ("" if d.year == datetime.date.today().year else f" {d.year}")

        def clock_of(entry):
            """"7:41 AM", or nothing when the entry has no time."""
            try:
                hh, mm = (int(x) for x in (entry.get("time") or "").split(":")[:2])
                return f"{hh % 12 or 12}:{mm:02d} {'AM' if hh < 12 else 'PM'}"
            except ValueError:
                return ""

        def icon_tile(icon, colour, size=40):
            return ft.Container(ft.Icon(icon, color=colour, size=size // 2), width=size, height=size, border_radius=12,
                                bgcolor=ft.Colors.with_opacity(0.16, colour), alignment=ft.Alignment(0, 0))

        def entry_row(actual_idx, t, with_date=False):
            """One line of a list of entries. Tapping it opens the entry."""
            is_in = t.get("type") == "income"
            cat = t.get("category") or "Other"
            raw_note = str(t.get("note") or "").strip()
            title = re.sub(r"^\s*Auto:\s*", "", raw_note)
            sub = ", ".join(x for x in ((cat if title else ""), (fmt_txn_when(t) if with_date else clock_of(t))) if x)
            marks = []
            if raw_note.startswith("Auto:"):
                marks.append(ft.Icon(ft.Icons.BOLT_ROUNDED, size=13, color=GOLD))
            if t.get("repeat"):
                marks.append(ft.Icon(ft.Icons.REPEAT_ROUNDED, size=13, color=SKY))
            if t.get("photo"):
                marks.append(ft.Icon(ft.Icons.RECEIPT_LONG_ROUNDED, size=13, color="#FFAB91"))
            amount = float(t.get("amount") or 0)
            charge = float(t.get("charge") or 0)
            right = [ft.Text(f"+{naira(amount)}" if is_in else naira(-amount), size=14, weight=ft.FontWeight.W_800,
                             color=MONEY_GREEN if is_in else "white")]
            if charge:
                right.append(ft.Text(f"{naira(charge)} charge", size=11, color=SOFT_TEXT))
            return ft.Container(
                content=ft.Row(
                    [
                        icon_tile(category_icon(cat), category_colour(cat)),
                        ft.Column(
                            [ft.Text(title or cat, size=14, weight=ft.FontWeight.BOLD, color="white", max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                             ft.Row(marks + [ft.Text(sub, size=12, color=SOFT_TEXT, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS, expand=True)],
                                    spacing=3)],
                            spacing=1, tight=True, expand=True,
                        ),
                        ft.Column(right, spacing=0, tight=True, horizontal_alignment=ft.CrossAxisAlignment.END),
                    ],
                    spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                padding=ft.Padding(left=4, right=4, top=5, bottom=5), border_radius=12, ink=True,
                on_click=lambda e: open_edit_dialog(actual_idx, t),
            )

        def panel(controls, spacing=12, **kwargs):
            return card(ft.Column(controls, spacing=spacing, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
                        padding=14, border_radius=20, **kwargs)

        def panel_title(text, trailing=None):
            return ft.Row([ft.Text(text, color="white", size=15, weight=ft.FontWeight.BOLD, expand=True)] + ([trailing] if trailing else []),
                          vertical_alignment=ft.CrossAxisAlignment.CENTER)

        def build_entry_list(entries):
            """The month's entries, grouped by day with a total for each day."""
            if not entries:
                if txn_read["failed"]:
                    return [panel([ft.Text("Your saved entries couldn't be read just now. Nothing is lost: close the app fully "
                                           "and open it again.", color=MONEY_RED, size=14)])]
                return [panel([
                    ft.Row([ft.Icon(ft.Icons.RECEIPT_LONG_ROUNDED, color=GOLD, size=34)], alignment=ft.MainAxisAlignment.CENTER),
                    ft.Text(f"Nothing recorded in {mt_month_label.value} yet.", color="white", size=15, weight=ft.FontWeight.BOLD,
                            text_align=ft.TextAlign.CENTER),
                    ft.Text("Tap the + button to add what came in or went out.", color=SOFT_TEXT, size=13, text_align=ft.TextAlign.CENTER),
                ], spacing=6)]
            day_net = {}
            for _i, t in entries:
                a, c = float(t.get("amount") or 0), float(t.get("charge") or 0)
                day_net[t.get("date", "")] = day_net.get(t.get("date", ""), 0.0) + (a if t.get("type") == "income" else -a) - c
            shown = max(30, mt_shown["n"])
            rows, last_day = [], None
            for idx, t in entries[:shown]:
                day = t.get("date", "")
                if day != last_day:
                    if last_day is not None:
                        rows.append(ft.Divider(height=9, color=LINE))
                    net = day_net[day]
                    rows.append(ft.Row(
                        [ft.Text(day_name(day), size=13, color=SOFT_TEXT, weight=ft.FontWeight.BOLD, expand=True),
                         ft.Text(f"+{naira(net)}" if net > 0 else naira(net), size=13, color=SOFT_TEXT, weight=ft.FontWeight.BOLD)]))
                    last_day = day
                rows.append(entry_row(idx, t))
            left_over = len(entries) - shown
            if left_over > 0:
                async def show_more(e):
                    mt_shown["n"] = shown + 30
                    await refresh_money_ui()
                rows.append(ft.TextButton(
                    content=ft.Text(f"Show older entries ({left_over} more)", color=GOLD, weight=ft.FontWeight.BOLD, size=13),
                    on_click=show_more))
            return [panel(rows, spacing=6)]

        # Month by month: money in beside money out, for every month there is. The strip slides left and right
        # under the finger, and a tap opens a month. It is one and the same strip all the time, so it stays where
        # it was pushed when the figures around it change.
        month_strip = ft.ListView([], horizontal=True, reverse=True, spacing=0, padding=0, scroll_interval=80)  # (reverse: it begins at the right, with the newest month)
        month_range = ft.Text("", size=12, color=GOLD, weight=ft.FontWeight.BOLD)
        month_top = ft.Text("", size=12, color=SOFT_TEXT)
        month_chart = {"months": [], "figures": (), "made_of": None, "open": None, "spots": {}, "peak": 0, "offset": 0.0, "view": 0.0, "wide": 56.0, "letters": 1.0,
                       "moved": 0.0, "fitting": False, "panel": None, "look": None}

        def months_in_view(part):
            """The first and the last month in view, counted from the newest one. A month counts when this part of
            it can be seen."""
            most, wide, at = len(month_chart["months"]) - 1, month_chart["wide"], max(0.0, month_chart["offset"])
            first = max(0, min(most, math.ceil(at / wide - 1 + part - 0.001)))
            return first, max(first, min(most, math.floor((at + month_chart["view"]) / wide - part + 0.001)))

        def say_month_range():
            """The months in view, in words. True when they have changed."""
            first, last = months_in_view(0.5)
            (y2, m2), (y1, m1) = month_chart["months"][first], month_chart["months"][last]
            begin, finish = (datetime.date(y, m, 1).strftime("%b") for y, m in ((y1, m1), (y2, m2)))
            words = f"{begin} to {finish} {y2}" if y1 == y2 else f"{begin} {y1} to {finish} {y2}"
            changed, month_range.value = words != month_range.value, words
            return changed

        def fit_bars():
            """The tallest bar in view fills the height: a very large month long ago must not make all the others
            tiny. True when something has changed."""
            first, last = months_in_view(0.3)
            peak = max(max(a, b) for _y, _m, a, b in month_chart["figures"][first:last + 1])
            if peak == month_chart["peak"]:
                return False
            month_chart["peak"], month_top.value = peak, f"Tallest bar {fmt_compact(peak)}" if peak else ""
            for y, m, a, b in month_chart["figures"]:
                money_in, money_out = month_chart["spots"][(y, m)].content.controls[:2]
                money_in.height, money_out.height = (max(3, min(102, x / max(1, peak) * 96)) for x in (a, b))
            return True

        async def fit_when_still():
            """As soon as the strip has come to rest."""
            try:
                while time.monotonic() - month_chart["moved"] < 0.2:
                    await asyncio.sleep(0.1)
                if fit_bars():
                    _refresh(month_strip, month_top)
            finally:
                month_chart["fitting"] = False

        def months_slid(e):
            ft.context.mark_update_called()  # only what changes is sent, not the whole page
            month_chart["offset"], month_chart["view"], month_chart["moved"] = float(e.pixels or 0), float(e.viewport_dimension or month_chart["view"]), time.monotonic()
            if say_month_range():
                _refresh(month_range)
            if not month_chart["fitting"]:
                month_chart["fitting"] = True
                asyncio.create_task(fit_when_still())

        month_strip.on_scroll = months_slid

        async def show_open_month(fresh=False):
            """Brings the open month into view, when it isn't. fresh: the strip was just put on the screen, so it
            stands at its beginning."""
            months, wide, view = month_chart["months"], month_chart["wide"], month_chart["view"]
            if month_chart["open"] not in months:
                return
            k, at = months.index(month_chart["open"]), max(0.0, month_chart["offset"])
            if k * wide < at - 1 or (k + 1) * wide > at + view + 1:
                at = (k + 0.5) * wide - view / 2
            elif not fresh:
                return
            at = max(0.0, min(at, len(months) * wide - view))
            if fresh and at < 1:
                return
            try:
                await month_strip.scroll_to(offset=at, duration=0 if fresh else 350)
                month_chart["offset"] = at
                say_month_range()
                if fit_bars():
                    _refresh(month_strip, month_top)
                _refresh(month_range)
            except Exception:
                pass

        async def months_on_screen(e):
            """The strip has come on the screen, or the phone was turned."""
            if not e.width:
                return
            other = abs(e.width - month_chart["view"]) > 4
            month_chart["view"] = float(e.width)
            if other:
                await refresh_if_open("Money Tracker")  # as many months as fit side by side now
            await show_open_month(fresh=True)

        async def month_letters(e):
            """How large the phone's letters are: the names of the months need that much room."""
            big = round(max(1.0, min(1.8, (e.height or 0) / 15.5)), 2)
            if abs(big - month_chart["letters"]) > 0.06:
                month_chart["letters"] = big
                await refresh_if_open("Money Tracker")

        month_box = ft.Container(month_strip, height=139, on_size_change=months_on_screen)

        def build_month_chart(transactions, year, month):
            sums, today_d, ch = logic.months_in_and_out(transactions), datetime.date.today(), month_chart
            if not any(a > 0 or b > 0 for a, b in sums.values()):
                return None
            ch["view"] = ch["view"] or max(240.0, (page.width or 400) - 2 * side_pad["v"] - 30)
            wide, big = max(46.0, min(74.0, ch["view"] / 6.4)), ch["letters"]
            months = logic.months_to_show(sums, (year, month), (today_d.year, today_d.month))
            figures = tuple((y, m) + tuple(round(x) for x in sums.get(f"{y:04d}-{m:02d}", (0, 0))) for y, m in months)
            if ch["made_of"] != (round(wide, 1), big, figures):
                names, bars = 4 + 13 * big, 8 + 29 * big

                def pick_month(y, m):
                    async def go(e):
                        current_view_date["year"], current_view_date["month"] = y, m
                        mt_shown["n"] = 30
                        await refresh_money_ui()
                    return go

                def spot(y, m):
                    def bar(colour, left):  # (its height: see fit_bars)
                        return ft.Container(left=left, bottom=bars, width=14, height=3, bgcolor=colour, border_radius=4, animate=ft.Animation(260, ft.AnimationCurve.EASE_OUT))
                    drawn = [bar(MONEY_GREEN, wide / 2 - 15.5), bar("#EF5350", wide / 2 + 1.5),
                             ft.Text(datetime.date(y, m, 1).strftime("%b"), left=0, right=0, bottom=names, size=12, color=SOFT_TEXT, text_align=ft.TextAlign.CENTER)]
                    if m == 1 or (y, m) == months[-1]:  # where a year begins
                        drawn.append(ft.Text(str(y), left=0, right=0, bottom=4, size=10, color=GOLD, weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER))
                    return ft.Container(ft.Stack(drawn, width=wide, height=bars + 102), width=wide, border_radius=10, ink=True, on_click=pick_month(y, m))

                ch["spots"] = {(y, m): spot(y, m) for y, m in months}
                month_strip.controls, month_strip.item_extent, month_box.height = list(ch["spots"].values()), wide, bars + 102
                ch.update(made_of=(round(wide, 1), big, figures), months=months, figures=figures, wide=wide, open=None, peak=-1)
            if ch["open"] != (year, month):
                for key, on in ((ch["open"], False), ((year, month), True)):
                    if key in ch["spots"]:
                        name = ch["spots"][key].content.controls[2]
                        ch["spots"][key].bgcolor = ft.Colors.with_opacity(0.10, ft.Colors.WHITE) if on else None
                        name.color, name.weight = ("white", ft.FontWeight.BOLD) if on else (SOFT_TEXT, None)
                ch["open"] = (year, month)
            say_month_range()
            fit_bars()

            def key_of(words, colour):
                return ft.Row([ft.Container(width=10, height=10, border_radius=3, bgcolor=colour), ft.Text(words, size=12, color=SOFT_TEXT)], spacing=6, tight=True)
            if ch["panel"] is None or ch["look"] != dark_mode_state["value"]:
                ch["look"] = dark_mode_state["value"]
                ch["panel"] = panel([
                    panel_title("Month by month", month_range),
                    month_box,
                    ft.Row([ft.Container(key_of("Money in", MONEY_GREEN), on_size_change=month_letters), key_of("Money out", "#EF5350"), month_top],
                           wrap=True, spacing=14, run_spacing=4, alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                ])
            return ch["panel"]

        def build_charts(transactions, year, month, stats):
            """Where the money went, compared with last month and with all the other months."""
            cards = []
            today_d = datetime.date.today()
            viewing_now = (year, month) == (today_d.year, today_d.month)
            exp_items = sorted(((c, a) for c, a in stats["by_cat"].items() if a > 0), key=lambda x: x[1], reverse=True)
            exp_total = sum(a for _, a in exp_items)

            # ---- ring by category
            ring_rows = [panel_title("Where your money went")]
            if exp_total > 0:
                top = [(c, a, category_colour(c)) for c, a in exp_items[:5]]
                others = sum(a for _, a in exp_items[5:])
                if others > 0:
                    top.append(("Others", others, "#78909C"))
                arcs, legend = [], []
                angle, gap = -math.pi / 2, 0.06 if len(top) > 1 else 0.0
                for cat, amt, colour in top:
                    frac = amt / exp_total
                    sweep = (2 * math.pi - 0.001) if len(top) == 1 else max(frac * 2 * math.pi - gap, 0.02)
                    arcs.append(cv.Arc(x=14, y=14, width=112, height=112, start_angle=angle, sweep_angle=sweep,
                                       paint=ft.Paint(style=ft.PaintingStyle.STROKE, stroke_width=24, color=colour)))
                    angle += frac * 2 * math.pi
                    legend.append(ft.Row(
                        [ft.Container(width=10, height=10, border_radius=5, bgcolor=colour),
                         ft.Text(cat, color="white", size=13, expand=True, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                         ft.Text(f"{frac * 100:.0f}%", color="white", size=13, weight=ft.FontWeight.BOLD)], spacing=6))
                ring_rows.append(ft.Row(
                    [ft.Stack([cv.Canvas(arcs, width=140, height=140),
                               ft.Container(ft.Column([ft.Text("Spent", size=11, color=SOFT_TEXT),
                                                       ft.Text(fmt_compact(exp_total), size=fit_size(fmt_compact(exp_total), 88, 15, 9), weight=ft.FontWeight.BOLD, color="white")],
                                                      spacing=0, tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                                            width=140, height=140, alignment=ft.Alignment(0, 0))], width=140, height=140),
                     ft.Column(legend, spacing=6, expand=True, tight=True)],
                    spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER))
            else:
                ring_rows.append(ft.Text("No spending recorded this month yet.", color=SOFT_TEXT, size=13))
            cards.append(panel(ring_rows))

            # ---- this month against the last one
            p_year, p_month = prev_month(year, month)
            this_spent = stats["spent"]
            last_spent = month_stats(transactions, p_year, p_month, up_to_day=today_d.day if viewing_now else 31)["spent"]
            if this_spent > 0 or last_spent > 0:
                this_name, last_name = (datetime.date(y, m, 1).strftime("%B") for y, m in ((year, month), (p_year, p_month)))
                biggest = max(this_spent, last_spent, 1.0)

                def compare_row(label, amount, colour):
                    return ft.Column(
                        [ft.Row([ft.Text(label, color="white", size=13, expand=True), ft.Text(naira(amount), color="white", size=13, weight=ft.FontWeight.BOLD)]),
                         ui_progress_bar(amount / biggest * 100.0, colour, height=9)], spacing=4, tight=True)
                rows = [panel_title("Compared with last month" if viewing_now else f"{this_name} and {last_name}"),
                        compare_row(f"{this_name} so far" if viewing_now else this_name, this_spent, "#FF8A80"),
                        compare_row(f"{last_name}, up to day {today_d.day}" if viewing_now else last_name, last_spent, "#64B5F6")]
                if last_spent > 0 and this_spent > 0:
                    diff = (this_spent - last_spent) / last_spent * 100.0
                    versus = f"at this point in {last_name}" if viewing_now else f"in {last_name}"
                    if abs(diff) < 1:
                        rows.append(ft.Text(f"About the same as {versus}.", color=SOFT_TEXT, size=13))
                    else:
                        rows.append(ft.Text(f"{abs(diff):.0f}% {'less' if diff < 0 else 'more'} than {versus}.", size=13,
                                            color=MONEY_GREEN if diff < 0 else MONEY_RED, weight=ft.FontWeight.BOLD))
                cards.append(panel(rows, spacing=10))

            # ---- month by month, money in beside money out
            chart = build_month_chart(transactions, year, month)
            if chart is not None:
                cards.append(chart)

            # ---- every category of the month (tap one to see its entries)
            flows = {}
            for t in transactions:
                if str(t.get("date", ""))[:7] != f"{year:04d}-{month:02d}":
                    continue
                key = (t.get("category") or "Other", "income" if t.get("type") == "income" else "expense")
                flows[key] = flows.get(key, 0.0) + float(t.get("amount") or 0)
            if flows:
                def cat_line(cat, kind, amt):
                    async def open_it(e):
                        await open_search(category=cat, kind=kind)
                    return ft.Container(
                        ft.Row([icon_tile(category_icon(cat), category_colour(cat), 34),
                                ft.Text(cat, size=14, color="white", weight=ft.FontWeight.BOLD, expand=True, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                                ft.Text(f"+{naira(amt)}" if kind == "income" else naira(-amt), size=14, weight=ft.FontWeight.W_800,
                                        color=MONEY_GREEN if kind == "income" else "white"),
                                ft.Icon(ft.Icons.CHEVRON_RIGHT_ROUNDED, size=18, color=SOFT_TEXT)], spacing=10),
                        on_click=open_it, ink=True, border_radius=10, padding=ft.Padding(left=2, right=0, top=3, bottom=3))
                cards.append(panel([panel_title("By category")] + [
                    cat_line(c, k, a) for (c, k), a in sorted(flows.items(), key=lambda x: x[1], reverse=True)], spacing=6))

            # ---- the whole year
            r = logic.year_review(transactions, year)

            async def open_year(e):
                await my_year.open(year)

            def line(label, value, colour="white"):
                return ft.Row([ft.Text(label, size=13, color=SOFT_TEXT, expand=True), ft.Text(value, size=14, color=colour, weight=ft.FontWeight.BOLD)])
            cards.append(panel([
                panel_title(f"All of {year}", ft.TextButton(content=ft.Text(f"See my {year}", color=GOLD, size=13, weight=ft.FontWeight.BOLD), on_click=open_year)),
                line("Money in", naira(r["income"]), MONEY_GREEN),
                line("Money out", naira(r["spent"]), MONEY_RED),
                line("Bank charges (inside money out)", naira(r["charges"])),
                line("Left", naira(r["net"]), MONEY_GREEN if r["net"] >= 0 else MONEY_RED),
            ], spacing=6))
            return cards

        async def build_budgets(stats):
            """The month's budgets, each with how much of it is gone."""
            try:
                budgets = {c: float(v) for c, v in (await load_budgets()).items() if float(v) > 0}
            except (TypeError, ValueError, AttributeError):
                budgets = {}
            add_btn = ft.ElevatedButton(
                content=ft.Row([ft.Icon(ft.Icons.ADD_ROUNDED, color=INK, size=18), ft.Text("Set a budget", color=INK, weight=ft.FontWeight.BOLD)],
                               spacing=6, tight=True, alignment=ft.MainAxisAlignment.CENTER),
                on_click=lambda e: open_budget_dialog(), style=ft.ButtonStyle(bgcolor=GOLD))
            if not budgets:
                return [panel([
                    ft.Text("No budgets yet", color="white", size=15, weight=ft.FontWeight.BOLD),
                    ft.Text("Choose a category, for example Food, and the most you want to spend on it in a month. "
                            "The app shows how much is left and warns you at 80%.", color=SOFT_TEXT, size=13),
                    add_btn])]
            limit_all = sum(budgets.values())
            used_all = sum(stats["by_cat"].get(c, 0.0) for c in budgets)

            def tone(pct):
                return ("#EF5350", MONEY_RED) if pct >= 100 else (("#FFA726", "#FFB74D") if pct >= 80 else ("#43A047", MONEY_GREEN))
            left = limit_all - used_all
            pct_all = used_all / limit_all * 100.0
            cards = [panel([
                ft.Text(f"{naira(left)} left" if left >= 0 else f"Over by {naira(-left)}", size=24, weight=ft.FontWeight.W_800, color=tone(pct_all)[1]),
                ui_progress_bar(pct_all, tone(pct_all)[0]),
                ft.Text(f"{naira(used_all)} used of {naira(limit_all)}", size=13, color=SOFT_TEXT)], spacing=8)]
            rows = []
            for cat, limit in sorted(budgets.items(), key=lambda kv: stats["by_cat"].get(kv[0], 0.0) / kv[1], reverse=True):
                used = stats["by_cat"].get(cat, 0.0)
                pct = used / limit * 100.0
                bar_c, text_c = tone(pct)
                rows.append(ft.Container(
                    ft.Row([icon_tile(category_icon(cat), category_colour(cat)),
                            ft.Column([
                                ft.Row([ft.Text(cat, size=14, color="white", weight=ft.FontWeight.BOLD, expand=True), ft.Text(f"{pct:.0f}%", size=13, color=text_c, weight=ft.FontWeight.BOLD)]),
                                ui_progress_bar(pct, bar_c, height=8),
                                ft.Text(f"{naira(limit - used)} left of {naira(limit)}" if used <= limit else f"Over by {naira(used - limit)} (budget {naira(limit)})",
                                        size=12, color=text_c if pct >= 80 else SOFT_TEXT)], spacing=4, tight=True, expand=True)],
                           spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    on_click=lambda e, c=cat: open_budget_dialog(c), ink=True, border_radius=12, padding=4))
            cards.append(panel([panel_title("By category")] + rows + [add_btn], spacing=12))
            return cards

        def money_tab_button(key, text):
            async def pick(e):
                if money_view["tab"] != key:
                    money_view["tab"] = key
                    await refresh_money_ui()
            return ft.Container(ft.Text(text, size=13, weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER), height=40, expand=True,
                                border_radius=20, alignment=ft.Alignment(0, 0), on_click=pick, ink=True, data=key)

        money_tabs = [money_tab_button("list", "Transactions"), money_tab_button("charts", "Charts"), money_tab_button("budgets", "Budgets")]

        def paint_money_tabs():
            for b in money_tabs:
                on = b.data == money_view["tab"]
                b.bgcolor = GOLD if on else None
                b.content.color = INK if on else "white"

        async def refresh_money_ui():
            """Draws the Money page for the month on screen."""
            # New bank alerts are read at most once every 20 s, in the background, so the page never
            # waits for them; "Check now" still reads them at once.
            if alerts_on and time.monotonic() - last_auto_ingest["t"] > 20:
                last_auto_ingest["t"] = time.monotonic()
                asyncio.create_task(ingest_then_refresh())
            year, month = current_view_date["year"], current_view_date["month"]
            transactions = [t for t in await load_transactions()]
            stats = month_stats(transactions, year, month)
            mt_month_label.value = datetime.date(year, month, 1).strftime("%B %Y")
            mt_in_text.value = naira(stats["income"])
            mt_out_text.value = naira(stats["spent"])
            mt_left_text.value = naira(stats["net"])
            mt_left_text.color = "white" if stats["net"] >= 0 else MONEY_RED
            third = ((page.width or 400) - 2 * side_pad["v"] - 44) / 3
            size = min(fit_size(t.value, third, 16, 9) for t in (mt_in_text, mt_out_text, mt_left_text))
            for t in (mt_in_text, mt_out_text, mt_left_text):
                t.size = size
            size = min(fit_size(b.content.value, third - 6, 13, 8) for b in money_tabs)
            for b in money_tabs:
                b.content.size = size
            mt_fee_text.visible = stats["charges"] > 0
            mt_fee_text.value = f"Out includes {naira(stats['charges'])} of bank charges."
            if money_view["tab"] == "charts":
                mt_body.controls = build_charts(transactions, year, month, stats)
            elif money_view["tab"] == "budgets":
                mt_body.controls = await build_budgets(stats)
            else:
                key = f"{year:04d}-{month:02d}"
                entries = [(i, t) for i, t in enumerate(transactions) if isinstance(t, dict) and str(t.get("date", ""))[:7] == key]
                entries.sort(key=when_key, reverse=True)
                mt_body.controls = build_entry_list(entries)
            paint_money_tabs()
            redraw()
            if money_view["tab"] == "charts":
                asyncio.create_task(show_open_month())

        async def money_changed():
            """An entry was added, changed or removed: redraw the page that is open. The other pages
            are drawn fresh when they are opened."""
            try:
                paid = await settle_debts()
            except Exception as ex:
                remember_problem("Debts and Money", ex)
                paid = []
            try:
                ticked = await settle_ajo()
            except Exception:  # (an entry that is added while the app is still being built)
                ticked = []
            await refresh_open_page()
            if paid:
                asyncio.create_task(say_paid(paid))
            if ticked:
                asyncio.create_task(say_ticked(ticked))

        async def step_month(step):
            total = current_view_date["year"] * 12 + current_view_date["month"] - 1 + step
            current_view_date["year"], current_view_date["month"] = total // 12, total % 12 + 1
            mt_shown["n"] = 30
            await refresh_money_ui()

        async def go_prev_month(e):
            await step_month(-1)

        async def go_next_month(e):
            await step_month(1)

        def money_figure(label, value_text):
            return ft.Column([ft.Text(label, size=12, color=SOFT_TEXT), value_text], spacing=0, tight=True, expand=True)

        money_tab_content = ft.Column(
            [
                card(
                    ft.Column([
                        ft.Row([ft.IconButton(ft.Icons.CHEVRON_LEFT_ROUNDED, icon_color="white", icon_size=26, on_click=go_prev_month, tooltip="Month before"),
                                mt_month_label,
                                ft.IconButton(ft.Icons.CHEVRON_RIGHT_ROUNDED, icon_color="white", icon_size=26, on_click=go_next_month, tooltip="Month after")],
                               vertical_alignment=ft.CrossAxisAlignment.CENTER),
                        ft.Row([money_figure("In", mt_in_text), money_figure("Out", mt_out_text), money_figure("Left", mt_left_text)], spacing=8),
                        mt_fee_text,
                    ], spacing=4, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
                    padding=ft.Padding(left=14, right=14, top=4, bottom=12), border_radius=20),
                card(ft.Row(money_tabs, spacing=4), padding=4, border_radius=24),
                mt_body,
            ],
            spacing=12, horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        )

        # -------------------- THE + BUTTON: add an entry in seconds --------------------
        def ranked_categories(transactions, kind):
            """The categories you use most for this kind of entry come first."""
            since = (datetime.date.today() - datetime.timedelta(days=120)).isoformat()
            use = {}
            for t in transactions[:3000]:
                if isinstance(t, dict) and (t.get("type") == "income") == (kind == "income") and str(t.get("date", "")) >= since:
                    use[t.get("category")] = use.get(t.get("category"), 0) + 1
            first = ["Salary", "Business", "Borrowed", "Other"] if kind == "income" else ["Food", "Transport", "Airtime/Data", "Utilities", "Housing"]
            order = {c: i for i, c in enumerate(first + CATEGORY_OPTIONS)}
            return sorted(CATEGORY_OPTIONS, key=lambda c: (-use.get(c, 0), order.get(c, 99)))

        async def save_new_entries(entries):
            """Puts new entries in the open profile, all of them or none. Returns False if they could not be saved."""
            full = await transactions_for_change()
            if full is None:
                return False
            return await save_transactions((list(entries) + full)[:10000])

        add_draft = {"at": 0.0}  # what was typed when the sheet was closed by accident

        sheet_strip = {"box": None}  # the part of the add window that lies behind the phone's three buttons

        async def open_add_sheet(e=None, kind="expense", day=None, note="", photo=None, typed=None):
            dark = ui_theme["dark"]
            sheet_bg, ink, quiet = ("#0F0920", "white", "#B9ACCB") if dark else ("#FFFFFF", INK, "#6B5A7E")
            soft = ft.Colors.with_opacity(0.09 if dark else 0.07, "white" if dark else INK)
            transactions = await load_transactions()
            shortcuts = await load_quick_add()
            top_space, bottom_space, _typing = screen_space()
            usable = (page.height or 800) - top_space - bottom_space
            small, tiny = usable < 700, usable < 605
            st = {"type": kind, "typed": "", "category": None, "picked": False, "date": None, "busy": False, "line": [], "own": {}}  # line: see read_note
            draft = add_draft if time.monotonic() - add_draft["at"] < 600 and add_draft.get("st") and not note else None
            if draft:
                st.update(draft["st"], busy=False)
            if day:
                st["date"] = day
            if typed:  # what was on the sheet when the phone closed the app behind its camera
                st.update({k: typed.get(k) for k in ("type", "typed", "category", "picked", "lead")}, date=datetime.date.fromisoformat(typed["date"]) if typed.get("date") else None)
                note = note or typed.get("note") or ""
            if photo:
                st["photo"] = photo

            amount_text = ft.Text(f"{countries.money().front}0", size=30 if tiny else (36 if small else 42), weight=ft.FontWeight.W_800, color=quiet, text_align=ft.TextAlign.CENTER,
                                  max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)
            message = ft.Text("", size=12, color="#FF8A80" if dark else "#C62828", text_align=ft.TextAlign.CENTER, visible=False)
            save_text = ft.Text("", size=16, weight=ft.FontWeight.BOLD, color="white")
            chips_row = ft.Row([], spacing=8, scroll=ft.ScrollMode.HIDDEN)
            line_list = ft.Column([], spacing=4, tight=True, visible=False)
            learned = one_line.learn(transactions)
            box = dict(bgcolor=soft, border_color=ft.Colors.TRANSPARENT, focused_border_color="#7E5CB5", border_radius=14, color=ink,
                       cursor_color="#7E5CB5", text_style=ft.TextStyle(color=ink, weight=ft.FontWeight.BOLD, size=14),
                       hint_style=ft.TextStyle(color=quiet, size=14), content_padding=ft.Padding(left=12, right=12, top=10, bottom=10))
            note_field = NFTextField(value=note, hint_text=f"What for? Or: {one_line.example()}", max_length=200, capitalization=ft.TextCapitalization.SENTENCES,
                                     prefix_icon=ft.Icon(ft.Icons.EDIT_ROUNDED, size=18, color=quiet), **box)
            charge_field = NFTextField(hint_text="Bank charge" if (page.width or 360) >= 330 * max(1.0, draw_stage["letters"]) else "Charge", keyboard_type=ft.KeyboardType.NUMBER, max_length=10, expand=True, **box)
            date_text = ft.Text(day_name(st["date"].isoformat()) if st["date"] else "Today", size=14, color=ink, weight=ft.FontWeight.BOLD)
            if draft:
                note_field.value, charge_field.value = draft["note"], draft["charge"]
            if typed:
                charge_field.value = typed.get("charge") or ""

            def keep_draft(ev=None):
                """The sheet was closed without saving: bring it back as it was if + is tapped again soon."""
                if not st["busy"] and (st["typed"] or note_field.value or st.get("photo")):
                    add_draft.update(at=time.monotonic(), st=dict(st), note=note_field.value, charge=charge_field.value)
                else:
                    add_draft.update(at=0.0, st=None)

            def amount_value():
                try:
                    return float(st["typed"] or 0)
                except ValueError:
                    return 0.0

            def paint_amount():
                whole, dot, part = st["typed"].partition(".")
                amount_text.value = f"{countries.money().front}{int(whole or 0):,}{dot}{part}" if not st["line"] else naira(sum(x["amount"] for x in st["line"]))
                amount_text.size = fit_size(amount_text.value, min(page.width or 360, 520) - 44, 30 if tiny else (36 if small else 42))
                amount_text.color = ink if st["typed"] or st["line"] else quiet
                message.visible = False

            def read_note():
                """"Lunch 1500, bus 300" in the note, and no amount on the number keys: then each of them is an entry of its own."""
                line = one_line.read(note_field.value, st["type"]) if not st["typed"] and re.search(r"[^\W_]", note_field.value or "") else None
                st["line"] = [] if line is None else line.entries
                for x in st["line"]:
                    x["category"] = st["own"].get(x["note"].lower()) or one_line.category(x["note"], x["type"], CATEGORY_OPTIONS, learned, guess_todo_category)
                several = len(st["line"]) > 1

                def other(x):
                    def go(ev):
                        def picked(cat):
                            st["own"][x["note"].lower()] = cat
                            read_note()
                            redraw()
                        open_category_list(picked)
                    return go
                rows = [ft.Container(ft.Row([ft.Icon(category_icon(x["category"]), size=18, color=category_colour(x["category"])),
                                             ft.Text(x["note"] or x["category"], size=14, color=ink, weight=ft.FontWeight.BOLD, expand=True, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                                             ft.Text(x["category"] if x["note"] else "", size=12, color=quiet),
                                             ft.Text(("+" if x["type"] == "income" else "") + naira(x["amount"]), size=14, color=ink, weight=ft.FontWeight.BOLD)], spacing=8),
                                     padding=ft.Padding(left=10, right=10, top=6, bottom=6), border_radius=10, bgcolor=soft, on_click=other(x), ink=True) for x in st["line"][:6]]
                if len(st["line"]) > 6:
                    rows.append(ft.Text(f"and {len(st['line']) - 6} more", size=12, color=quiet))
                if line is not None and st["line"] and line.left:
                    rows.append(ft.Text(f"No amount yet: {', '.join(line.left)}", size=12, color="#FFB74D" if dark else "#B35900"))
                line_list.controls, line_list.visible, chips_row.visible = rows, several or len(rows) > 1, not several
                paint_amount()
                paint_type()

            def press(key):
                def go(ev):
                    typed = st["typed"]
                    if key == "back":
                        typed = typed[:-1]
                    elif key == ".":
                        if "." not in typed:
                            typed = (typed or "0") + "."
                    elif "." in typed:
                        if len(typed.split(".")[1]) < max(2, countries.money().decimals):
                            typed += key
                    elif len(typed) < 11:
                        typed = (typed + key).lstrip("0") or "0"
                    st["typed"] = typed
                    read_note()
                    redraw()
                return go

            def paint_chips():
                ranked = ranked_categories(transactions, st["type"])
                chosen = st["category"]
                first = ranked[:7]
                lead = st.get("lead")  # suggested from the note, or chosen from the full list: show it first
                if lead:
                    first = [lead] + [c for c in first if c != lead][:6]

                def chip(cat):
                    on = cat == chosen

                    def pick(ev):
                        st["category"], st["picked"] = cat, True
                        paint_chips()
                        redraw()
                    return ft.Container(
                        ft.Row([ft.Icon(category_icon(cat), size=18, color=INK if on else ink), ft.Text(cat, size=13, color=INK if on else ink, weight=ft.FontWeight.BOLD)],
                               spacing=6, tight=True),
                        padding=ft.Padding(left=12, right=14, top=9, bottom=9), border_radius=20, bgcolor=GOLD if on else soft, on_click=pick, ink=True)

                def pick_any(cat):
                    st["category"], st["lead"], st["picked"] = cat, cat, True
                    paint_chips()
                    redraw()
                more = ft.Container(ft.Row([ft.Icon(ft.Icons.MORE_HORIZ_ROUNDED, size=18, color=ink), ft.Text("All", size=13, color=ink, weight=ft.FontWeight.BOLD)], spacing=6, tight=True),
                                    padding=ft.Padding(left=12, right=14, top=9, bottom=9), border_radius=20, bgcolor=soft, ink=True,
                                    on_click=lambda ev: open_category_list(pick_any))
                chips_row.controls = [chip(c) for c in first] + [more]

            type_buttons = {}

            def paint_type():
                for name, colour in (("expense", "#C62828"), ("income", "#2E8B57")):
                    on = st["type"] == name
                    type_buttons[name].bgcolor = colour if on else None
                    type_buttons[name].content.color = "white" if on else ink
                save_text.value = f"Save {len(st['line'])} entries" if len(st["line"]) > 1 else "Save expense" if st["type"] == "expense" else "Save income"

            def choose_type(name):
                def go(ev):
                    if st["type"] != name:
                        st["type"] = name
                        if not st["picked"]:
                            st["category"] = st["lead"] = None
                        read_note()
                        paint_chips()
                        redraw()
                return go

            for name, label in (("expense", "Expense"), ("income", "Income")):
                type_buttons[name] = ft.Container(ft.Text(label, size=14, weight=ft.FontWeight.BOLD), expand=True, height=40, border_radius=20,
                                                  alignment=ft.Alignment(0, 0), on_click=choose_type(name), ink=True)

            async def note_changed(ev):
                # "DSTV" is Utilities, "bus fare" is Transport: suggest it until you choose one yourself.
                before = (amount_text.value, save_text.value, len(line_list.controls))
                read_note()
                changed = bool(st["line"]) or before != (amount_text.value, save_text.value, len(line_list.controls))
                if not st["picked"]:
                    guess = st["line"][0]["category"] if st["line"] else one_line.category(note_field.value, st["type"], CATEGORY_OPTIONS, learned, guess_todo_category)
                    guess = guess if guess != "Other" else None
                    if guess != st["category"]:
                        st["category"] = st["lead"] = guess
                        paint_chips()
                        changed = True
                if changed:
                    redraw()
            note_field.on_change = with_length_warning(note_field, 200, note_changed)

            def on_date(ev):
                picked = ev.control.value
                if picked:
                    d = min(picked_to_date(picked), datetime.date.today())
                    st["date"] = None if d == datetime.date.today() else d
                    date_text.value = day_name(d.isoformat())
                    redraw()
            date_picker = ft.DatePicker(first_date=datetime.datetime(2020, 1, 1), last_date=datetime.datetime.now(),
                                        current_date=datetime.datetime.now(), on_change=on_date)

            keypad = ft.Column([
                ft.Row([ft.Container(
                    ft.Icon(ft.Icons.BACKSPACE_OUTLINED, size=20, color=ink) if k == "back" else ft.Text(k, size=21, color=ink, weight=ft.FontWeight.BOLD),
                    expand=True, height=36 if tiny else (42 if small else 47), border_radius=12, bgcolor=soft, alignment=ft.Alignment(0, 0), on_click=press(k), ink=True)
                    for k in line], spacing=6 if tiny else 7)
                for line in (("1", "2", "3"), ("4", "5", "6"), ("7", "8", "9"), (".", "0", "back"))], spacing=6 if tiny else 7, tight=True)

            # Writing a note needs the phone's keyboard, so the number keys step aside meanwhile.
            def keyboard_on(ev):
                keypad.visible = False
                redraw()

            def keyboard_off(ev):
                keypad.visible = True
                redraw()
            for f in (note_field, charge_field):
                f.on_focus = keyboard_on
                f.on_blur = keyboard_off

            async def save(ev):
                if st["busy"]:
                    return
                amount = amount_value()
                try:
                    charge = to_number(charge_field.value)
                except ValueError:
                    message.value, message.visible = "The bank charge must be a number.", True
                    redraw()
                    return
                if amount <= 0 and not st["line"]:
                    message.value, message.visible = "Type the amount first.", True
                    redraw()
                    return
                st["busy"] = True
                day = st["date"] or datetime.date.today()
                if st["line"]:
                    new = [{"type": x["type"], "category": x["category"], "amount": x["amount"], "charge": 0.0, "note": x["note"]} for x in st["line"]]
                    if len(new) == 1:
                        new[0]["category"] = st["category"] or "Other"
                else:
                    new = [{"type": st["type"], "category": st["category"] or "Other", "amount": amount, "note": " ".join((note_field.value or "").split())[:100]}]
                new[0]["charge"] = charge
                if st.get("photo"):
                    new[0]["photo"] = st["photo"]
                for entry in new:
                    entry["date"] = day.isoformat()
                    if st["date"] is None:
                        entry["time"] = datetime.datetime.now().strftime("%H:%M")
                if not await save_new_entries(new):
                    st["busy"] = False
                    return
                page.pop_dialog()
                current_view_date["year"], current_view_date["month"] = day.year, day.month
                await money_changed()
                snack(f"Saved {len(new)} entries: {naira(sum(x['amount'] for x in new))}" if len(new) > 1 else f"Saved: {naira(new[0]['amount'])}, {new[0]['note'] or new[0]['category']}", color="#2E8B57", seconds=3)

            def use_shortcut(s):
                async def go(ev):
                    if st["busy"]:
                        return
                    st["busy"] = True
                    ok = await save_new_entries([{
                        "type": s.get("type", "expense"), "category": s.get("category", "Other"), "amount": s.get("amount", 0), "charge": 0.0,
                        "note": s.get("note") or s.get("label") or "", "date": datetime.date.today().isoformat(),
                        "time": datetime.datetime.now().strftime("%H:%M")}])
                    st["busy"] = False
                    if not ok:
                        return
                    page.pop_dialog()
                    today_d = datetime.date.today()
                    current_view_date["year"], current_view_date["month"] = today_d.year, today_d.month
                    await money_changed()
                    snack(f"Saved: {naira(s.get('amount', 0))}, {s.get('label', 'Quick add')}", color="#2E8B57", seconds=3)
                return go

            quick = []
            if shortcuts:
                quick = [ft.Row([ft.Container(
                    ft.Row([ft.Icon(ft.Icons.FLASH_ON_ROUNDED, size=16, color=INK), ft.Text(f"{s.get('label', '')}  {naira(s.get('amount', 0))}", size=12, color=INK, weight=ft.FontWeight.BOLD)],
                           spacing=4, tight=True),
                    padding=ft.Padding(left=10, right=12, top=7, bottom=7), border_radius=16, bgcolor="#FFECB3", on_click=use_shortcut(s), ink=True)
                    for s in shortcuts[:12]], spacing=8, scroll=ft.ScrollMode.HIDDEN)]

            read_note()
            if note and not st["picked"]:
                await note_changed(None)
            paint_chips()
            camera = []
            if not ONLINE:
                async def nothing(name):
                    pass
                square, paint_square = photo_square(st, nothing, lambda: {"draft": {**{k: st.get(k) for k in ("type", "typed", "category", "picked", "lead")}, "date": st["date"].isoformat() if st["date"] else "", "note": note_field.value, "charge": charge_field.value}},
                                                    lambda: " ".join((note_field.value or "").split()) or "Receipt")
                await paint_square()
                camera = [square]
            body = ft.Column(
                [
                    ft.Row([ft.Container(width=44, height=5, border_radius=3, bgcolor=ft.Colors.with_opacity(0.25, ink))], alignment=ft.MainAxisAlignment.CENTER),
                    ft.Container(ft.Row([type_buttons["expense"], type_buttons["income"]], spacing=4), padding=4, border_radius=24, bgcolor=soft),
                    *quick,
                    amount_text, message, chips_row, line_list, note_field,
                    ft.Row([ft.Container(ft.Row([ft.Icon(ft.Icons.TODAY_ROUNDED, size=18, color=quiet), date_text], spacing=8), expand=True, height=46,
                                         border_radius=14, bgcolor=soft, padding=ft.Padding(left=12, right=12, top=0, bottom=0),
                                         alignment=ft.Alignment(-1, 0), on_click=lambda ev: show_dialog(date_picker), ink=True),
                            charge_field, *camera], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    keypad,
                ],
                spacing=8 if small else 10, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH, scroll=ft.ScrollMode.HIDDEN,
                expand=True, expand_loose=True,
            )
            # The Save button stays in view; on a very small screen the part above it scrolls.
            body = ft.Column([body, ft.Container(save_text, height=46 if tiny else 50, border_radius=25, bgcolor="#2E8B57", alignment=ft.Alignment(0, 0), on_click=save, ink=True)],
                             spacing=8 if small else 10, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
            # Only as tall as what is in it (newer Flet stretches anything that can scroll to the full screen).
            body = ft.Row([ft.Container(body, expand=True)], intrinsic_height=True)
            # Newer phones draw the app behind their own buttons. Save stays clear of them, and phones with
            # three buttons get a dark strip there, so the white buttons can be seen.
            strip = bottom_space >= 40
            body = ft.Container(body, padding=ft.Padding(left=16, right=16, top=10, bottom=14 + (0 if strip else bottom_space)))
            sheet_strip["box"] = ft.Container(height=0 if _typing else bottom_space, bgcolor="#160726") if strip else None
            if strip:
                body.expand = body.expand_loose = True
                body = ft.Column([body, sheet_strip["box"]], spacing=0, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
            show_dialog(ft.BottomSheet(
                content=body,
                bgcolor=sheet_bg, scrollable=True, use_safe_area=True, maintain_bottom_view_insets_padding=True, draggable=True, on_dismiss=keep_draft,
                shape=ft.RoundedRectangleBorder(radius=ft.BorderRadius.only(top_left=26, top_right=26)),
            ))

        # -------------------- SEARCH: every month at once --------------------
        # how: what the amount that you type in means: "" exactly this one, "above", "below" or "between". ask: the choice is open before an amount is there
        search_state = {"words": "", "kind": "", "category": "", "shown": 40, "run": 0, "how": "", "to": "", "ask": False, "largest": False}
        search_summary = ft.Text("", size=13, color="#F1EAFB", style=ON_SKY, expand=True)
        search_order = ft.Container(ink=True, border_radius=14, padding=ft.Padding(left=8, right=8, top=5, bottom=5))
        search_results = ft.Column([], spacing=12, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        search_chips = ft.Row([], spacing=8, scroll=ft.ScrollMode.HIDDEN)
        search_amounts = ft.Row([], spacing=7, visible=False)

        def filter_chip(text, on, handler, icon=None, close=None):
            items = ([ft.Icon(icon, size=16, color=INK if on else "white")] if icon else []) + [ft.Text(text, size=13, weight=ft.FontWeight.BOLD, color=INK if on else "white")]
            if close:
                items.append(ft.Container(ft.Icon(ft.Icons.CLOSE_ROUNDED, size=16, color=INK), on_click=close, padding=2))
            return ft.Container(ft.Row(items, spacing=5, tight=True), padding=ft.Padding(left=13, right=13, top=8, bottom=8), border_radius=18,
                                bgcolor=GOLD if on else card_colour(), on_click=handler, ink=True)

        def amount_box(title, value, count, on):
            """Exactly, above, below or between: with how many entries that would be."""
            async def choose(e):
                search_state.update(how=value, shown=40)
                await run_search()
            return ft.Container(ft.Column([ft.Text(title, size=13, weight=ft.FontWeight.BOLD, color=INK if on else "white", max_lines=1, text_align=ft.TextAlign.CENTER),
                                           ft.Text(count, size=11, color=INK if on else SOFT_TEXT, max_lines=1, text_align=ft.TextAlign.CENTER)], spacing=0, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
                                expand=True, on_click=choose, ink=True, border_radius=14, bgcolor=GOLD if on else card_colour(), padding=ft.Padding(left=3, right=3, top=7, bottom=7))

        async def run_search():
            """Looks through every month of the open profile."""
            transactions = await load_transactions()
            kind, category = search_state["kind"], search_state["category"]
            words, amount, second, typed = logic.amount_wish(search_state["words"])
            how = typed or search_state["how"]
            if how == "between" and second is None:
                second = logic.amount_wish(search_state["to"])[1]
            span = {} if amount is None else {"low": amount} if how == "above" else {"high": amount} if how == "below" else {"equal": amount}
            if amount is not None and how == "between":
                span = {"low": min(amount, second), "high": max(amount, second)} if second is not None else {"low": amount}
            hits = logic.search_transactions(transactions, words, kind, category, largest=search_state["largest"], **span)

            def set_kind(kind):
                async def go(e):
                    search_state.update(kind=kind, shown=40)
                    await run_search()
                return go

            def pick_category(e):
                def picked(cat):
                    search_state.update(category=cat, shown=40)
                    asyncio.create_task(run_search())
                open_category_list(picked)

            async def clear_category(e):
                search_state.update(category="", shown=40)
                await run_search()

            async def ask_amount(e):
                search_state.update(ask=True, how=search_state["how"] or "above")
                await run_search()
                try:
                    await search_field.focus()
                except Exception:
                    pass

            async def no_amount(e):  # the other words stay
                search_field.value = search_state["words"] = words
                search_state.update(how="", to="", ask=False, shown=40)
                search_to.value = ""
                await run_search()
            span_words = "" if amount is None or not how else f"{naira(amount)} and above" if "high" not in span else f"Up to {naira(amount)}" if "low" not in span else f"{naira(span['low'])} to {naira(span['high'])}"
            search_chips.controls = [
                filter_chip("All", not search_state["kind"], set_kind("")),
                filter_chip("Money out", search_state["kind"] == "expense", set_kind("expense")),
                filter_chip("Money in", search_state["kind"] == "income", set_kind("income")),
                filter_chip("Amount", bool(span_words), ask_amount, ft.Icons.PAYMENTS_ROUNDED, close=no_amount if span_words else None),
                filter_chip(search_state["category"] or "Category", bool(search_state["category"]), pick_category, ft.Icons.CATEGORY_ROUNDED,
                            close=clear_category if search_state["category"] else None),
            ]
            search_amounts.visible = amount is not None or search_state["ask"]
            search_to.visible = search_amounts.visible and how == "between" and typed != "between"
            if search_amounts.visible:
                counts = {}
                if amount is not None:
                    values = [logic.amount_of(t) for _, t in logic.search_transactions(transactions, words, kind, category)]
                    counts = {"above": sum(v > amount - 0.004 for v in values), "below": sum(v < amount + 0.004 for v in values), "": len(hits) if not how else len(logic.search_transactions(transactions, words, kind, category, equal=amount))}
                    if second is not None:
                        low, high = sorted((amount, second))
                        counts["between"] = sum(low - 0.004 < v < high + 0.004 for v in values)
                search_amounts.controls = [amount_box(title, value, f"{counts[value]:,}" if value in counts else "–", how == value) for title, value in (("Exactly", ""), ("Above", "above"), ("Below", "below"), ("Between", "between"))]
            money_in = sum(logic.amount_of(t) for _, t in hits if t.get("type") == "income")
            money_out = sum(logic.amount_of(t) for _, t in hits if t.get("type") != "income")
            searching = bool(search_state["words"].strip() or search_state["kind"] or search_state["category"])
            if search_state["ask"] and amount is None:
                search_summary.value = "Type an amount, like 400,000 or 400k."
            elif not searching:
                search_summary.value = f"{len(hits):,} entries in all your months. Type a word or an amount."
            else:
                parts = [f"{len(hits):,} entr{'y' if len(hits) == 1 else 'ies'}" + (f" of {span_words[:1].lower()}{span_words[1:]}" if span_words else "")]
                if money_out:
                    parts.append(f"{naira(money_out)} out")
                if money_in:
                    parts.append(f"{naira(money_in)} in")
                search_summary.value = ", ".join(parts)

            async def other_order(e):
                search_state.update(largest=not search_state["largest"], shown=40)
                await run_search()
            search_order.content = ft.Row([ft.Icon(ft.Icons.SWAP_VERT_ROUNDED, size=16, color=GOLD), ft.Text("Largest first" if search_state["largest"] else "Newest first", size=12, color=GOLD, weight=ft.FontWeight.BOLD, style=ON_SKY)], spacing=3, tight=True)
            search_order.on_click, search_order.visible = other_order, len(hits) > 1
            groups, last = [], None
            for idx, t in hits[:search_state["shown"]]:
                key = "" if search_state["largest"] else str(t.get("date", ""))[:7]
                if key != last:
                    try:
                        name = "The largest first" if search_state["largest"] else datetime.date(int(key[:4]), int(key[5:7]), 1).strftime("%B %Y")
                    except ValueError:
                        name = "No date"
                    groups.append([ft.Text(name, size=13, color=SOFT_TEXT, weight=ft.FontWeight.BOLD)])
                    last = key
                groups[-1].append(entry_row(idx, t, with_date=True))
            search_results.controls = [panel(g, spacing=6) for g in groups]
            if len(hits) > search_state["shown"]:
                async def more(e):
                    search_state["shown"] += 40
                    await run_search()
                search_results.controls.append(ft.TextButton(
                    content=ft.Text(f"Show more ({len(hits) - search_state['shown']} left)", color=GOLD, weight=ft.FontWeight.BOLD), on_click=more))
            if searching and hits:
                async def as_excel(e):
                    await save_excel([t for _, t in hits], "Search" + (f" {search_state['words'].strip()}" if search_state["words"].strip() else ""))
                search_results.controls.append(ft.Row([link_button("Save these as Excel", as_excel)], alignment=ft.MainAxisAlignment.CENTER))
            if searching and not hits:
                others = "" if amount is None else "Tap Above or Below to see the amounts around it." if not how else "Try another amount."
                search_results.controls = [panel([ft.Text(f"There is no entry of {naira(amount)}. {others}" if amount is not None and not how and not words else f"Nothing found. {others or 'Try fewer words, or another category.'}", color="white", size=14)])]
            redraw()

        async def on_search_typed(e):
            search_state["words"], search_state["to"], search_state["shown"] = search_field.value or "", search_to.value or "", 40
            search_state["run"] += 1
            mine = search_state["run"]
            await asyncio.sleep(0.25)  # wait for a pause in the typing
            if mine == search_state["run"]:
                await run_search()

        async def clear_search(e):
            search_field.value = search_to.value = ""
            search_state.update(words="", how="", to="", ask=False)
            await run_search()

        search_field = page_field(hint_text="A word or an amount", prefix_icon=ft.Icon(ft.Icons.SEARCH_ROUNDED, color=SOFT_TEXT, size=20),
                                  suffix_icon=ft.IconButton(icon=ft.Icons.CANCEL_ROUNDED, icon_color=SOFT_TEXT, icon_size=20, on_click=clear_search, tooltip="Clear"),
                                  max_length=40, on_change=on_search_typed)
        search_to = page_field(hint_text="and the other amount", keyboard_type=ft.KeyboardType.NUMBER, max_length=15, counter="", on_change=on_search_typed, visible=False)
        search_tab_content = ft.Column([search_field, search_amounts, search_to, search_chips, ft.Row([search_summary, search_order], spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER), search_results], spacing=12,
                                       horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

        async def open_search(e=None, category="", kind=""):
            search_field.value = search_to.value = ""
            search_state.update(words="", category=category, kind=kind, shown=40, how="", to="", ask=False, largest=False)
            await open_page("Search")

        # -------------------- EXCEL FILE --------------------
        async def save_excel(entries, title):
            """These entries as a file, with totals."""
            who = profile_names_state.get(str(active_profile_state["value"]), f"Profile {active_profile_state['value']}")
            if not entries:
                snack("There are no entries to put in the file yet.")
                return
            try:
                data = await asyncio.to_thread(logic.transactions_workbook, entries, f"{who}: {title}", saved_name_state["value"])
            except Exception as ex:
                snack(f"Couldn't make the Excel file ({type(ex).__name__}). Please try again.", color="#C62828")
                return
            path = await picker_save_file(
                dialog_title="Save Excel File", file_name=f"{FILE_NAME}_{safe_filename(who)}_{safe_filename(title)}.xlsx",
                file_type=ft.FilePickerFileType.CUSTOM, allowed_extensions=["xlsx"], src_bytes=data)
            path = path or (page.web and path is None)
            snack("Excel file saved." if path else "Save cancelled.", color="#2E8B57" if path else PURPLE_TEXT)

        async def export_excel(e=None):
            year, month = current_view_date["year"], current_view_date["month"]
            month_name = datetime.date(year, month, 1).strftime("%B %Y")

            def make(title, test):
                async def go(ev):
                    await save_excel([t for t in await load_transactions() if isinstance(t, dict) and test(str(t.get("date", "")))], title)
                return go
            rows = [make_option_row(ft.Icons.TABLE_CHART_ROUNDED, text, "#2E8B57", make(title, test)) for text, title, test in (
                (month_name, month_name, lambda d: d[:7] == f"{year:04d}-{month:02d}"),
                (f"All of {year}", str(year), lambda d: d[:4] == str(year)),
                ("Everything", "All months", lambda d: True))]
            show_menu_dialog("Export to Excel", [ft.Text("The file has every entry, plus totals by month and by category.", color="#666666", size=12)] + rows)

        def open_edit_dialog(actual_idx, entry):
            edit_type_row, edit_type_state = build_type_toggle(entry.get("type", "expense"), on_white=True)
            edit_category_picker, edit_category_state = build_category_picker(entry.get("category", "Other"))
            def _plain_amount(v):
                try:
                    f = float(v)
                    return f"{f:.0f}" if f == int(f) else f"{f:.2f}"
                except (TypeError, ValueError):
                    return str(v or "")
            edit_amount_input = NFTextField(
                value=_plain_amount(entry.get("amount", "")), keyboard_type=ft.KeyboardType.NUMBER, max_length=15,
                bgcolor="#FFFFFF", border_color=PURPLE_TEXT, color=PURPLE_TEXT,
                text_style=ft.TextStyle(color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
            )
            edit_amount_input.on_change = with_length_warning(edit_amount_input, 15)
            edit_charge_input = NFTextField(
                value=_plain_amount(entry.get("charge")) if entry.get("charge") else "",
                keyboard_type=ft.KeyboardType.NUMBER, max_length=15,
                hint_text="e.g. bank/POS fee",
                bgcolor="#FFFFFF", border_color=PURPLE_TEXT, color=PURPLE_TEXT,
                text_style=ft.TextStyle(color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
            )
            edit_charge_input.on_change = with_length_warning(edit_charge_input, 15)
            edit_note_input = NFTextField(
                # Bank-alert entries keep an "Auto:" mark inside; it isn't shown here and is put back on save.
                value=re.sub(r"^\s*Auto:\s*", "", entry.get("note", "") or ""),
                bgcolor="#FFFFFF", border_color=PURPLE_TEXT, color=PURPLE_TEXT,
                text_style=ft.TextStyle(color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                capitalization=ft.TextCapitalization.WORDS,
                max_length=100,
                # Wraps onto up to 3 lines so the whole note is visible, and an ✕ clears it in one tap.
                multiline=True, min_lines=1, max_lines=3,
                suffix_icon=ft.IconButton(icon=ft.Icons.CANCEL_ROUNDED, icon_color="#9E9E9E", icon_size=22,
                                          on_click=lambda e: clear_edit_note(), tooltip="Clear note"),
            )
            edit_note_input.on_change = with_length_warning(edit_note_input, 100)

            def clear_edit_note():
                edit_note_input.value = ""
                redraw()
            edit_error_text = ft.Text("", color="red", size=12)
            entry_note = entry.get("note", "") or ""
            # The bank's own wording: kept in "alert" even after you rename the note.
            alert_source = entry.get("alert") or (entry_note if entry_note.startswith("Auto:") else "")
            is_auto_alert = bool(alert_source)
            edit_remember_cb = ft.Checkbox(value=False, active_color=PURPLE_TEXT)

            def _toggle_remember(e):
                edit_remember_cb.value = not edit_remember_cb.value
                redraw()
            remember_row = ft.Row(
                [edit_remember_cb,
                 ft.Container(content=ft.Text("Remember this: use the same category and note for similar bank "
                                              "alerts next time", size=12, color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                              expand=True, on_click=_toggle_remember)],
                spacing=4, vertical_alignment=ft.CrossAxisAlignment.CENTER)
            edit_remember_tf = NFTextField(value=suggest_alert_keyword(alert_source or entry_note), dense=True,
                                            label="Alerts containing",
                                            bgcolor="#FFFFFF", border_color=PURPLE_TEXT, color=PURPLE_TEXT,
                                            capitalization=ft.TextCapitalization.CHARACTERS, max_length=30)
            remember_hint = ft.Text(
                (f"Bank's wording: {alert_source[5:].strip()}" if is_auto_alert
                 else "Works for bank alerts captured from now on."),
                size=11, color="#757575", selectable=True)
            remember_box = ft.Container(
                content=ft.Column([remember_row, edit_remember_tf, remember_hint], spacing=6, tight=True),
                padding=10, border_radius=10, bgcolor="#F3E9FF",
            )

            try:
                existing_date = datetime.date.fromisoformat(entry.get("date", ""))
            except Exception:
                existing_date = datetime.date.today()
            edit_selected_date = {"value": existing_date}
            edit_date_button_text = ft.Text(existing_date.strftime("%d %b %Y"), color=PURPLE_TEXT, size=13, weight=ft.FontWeight.BOLD)

            # Time of the transaction (bank alerts keep the time the alert arrived).
            try:
                hh, mm = (int(x) for x in (entry.get("time") or "").split(":")[:2])
                existing_time = datetime.time(hh, mm)
            except Exception:
                existing_time = None
            edit_selected_time = {"value": existing_time}
            edit_time_button_text = ft.Text("", color=PURPLE_TEXT, size=13, weight=ft.FontWeight.BOLD)

            def show_edit_time():
                tv = edit_selected_time["value"]
                edit_time_button_text.value = tv.strftime("%I:%M %p").lstrip("0") if tv else "Add time"
            show_edit_time()

            def edit_on_time_picked(e):
                picked = e.control.value
                if isinstance(picked, datetime.time):
                    chosen = picked.replace(second=0, microsecond=0)
                    if edit_selected_date["value"] == datetime.date.today() and chosen > datetime.datetime.now().time():
                        edit_error_text.value = "That time hasn't come yet today. Pick an earlier time."
                        redraw()
                        return
                    edit_selected_time["value"] = chosen
                    edit_error_text.value = ""
                    show_edit_time()
                    redraw()

            edit_time_picker = ft.TimePicker(value=existing_time or datetime.datetime.now().time().replace(second=0, microsecond=0),
                                             on_change=edit_on_time_picked, help_text="Time of the transaction")
            edit_time_button = ft.ElevatedButton(
                content=ft.Container(content=edit_time_button_text, width=200),
                on_click=lambda e: show_dialog(edit_time_picker),
                style=ft.ButtonStyle(bgcolor="#FFD700"),
            )

            def edit_on_date_picked(e):
                picked = e.control.value
                if picked:
                    picked_date = picked_to_date(picked)
                    if picked_date > datetime.date.today():
                        edit_error_text.value = "You can't select a future date. Please pick today or an earlier date."
                        redraw()
                        return
                    edit_selected_date["value"] = picked_date
                    edit_date_button_text.value = picked_date.strftime("%d %b %Y")
                    edit_error_text.value = ""
                    redraw()

            edit_date_picker = ft.DatePicker(
                first_date=datetime.datetime(2020, 1, 1),
                last_date=datetime.datetime.now(),
                current_date=datetime.datetime(existing_date.year, existing_date.month, existing_date.day),
                on_change=edit_on_date_picked,
            )
            edit_date_button = ft.ElevatedButton(
                content=ft.Container(content=edit_date_button_text, width=200),
                on_click=lambda e: (setattr(edit_date_picker, "last_date", datetime.datetime.now()), show_dialog(edit_date_picker)),
                style=ft.ButtonStyle(bgcolor="#FFD700"),
            )

            async def save_edit(e):
                try:
                    new_amount = to_number(edit_amount_input.value, required=True)
                except (ValueError, TypeError):
                    edit_error_text.value = "Enter a valid amount."
                    redraw()
                    return

                charge_raw = (edit_charge_input.value or "").strip()
                try:
                    new_charge = to_number(charge_raw)
                except ValueError:
                    edit_error_text.value = "Transaction charge must be a number."
                    redraw()
                    return

                full = await transactions_for_change()
                if full is None:
                    return
                pos = find_txn_index(full, actual_idx, entry)
                if pos >= 0:
                    full[pos]["type"] = edit_type_state["value"]
                    full[pos]["category"] = edit_category_state["value"]
                    full[pos]["amount"] = new_amount
                    full[pos]["charge"] = new_charge
                    typed_note = " ".join((edit_note_input.value or "").split())  # one line, no stray Enter
                    if is_auto_alert:
                        full[pos].setdefault("alert", alert_source)
                        if typed_note and not typed_note.startswith("Auto:"):
                            typed_note = f"Auto: {typed_note}"  # still a bank alert (keeps the ⚡ mark)
                    full[pos]["note"] = typed_note
                    full[pos]["date"] = edit_selected_date["value"].isoformat()
                    if edit_selected_time["value"] is not None:
                        full[pos]["time"] = edit_selected_time["value"].strftime("%H:%M")
                    await save_transactions(full)
                moved = 0
                rule_note = ""
                if edit_remember_cb.value and (edit_remember_tf.value or "").strip():
                    plain_note = re.sub(r"^\s*Auto:\s*", "", (edit_note_input.value or "").strip())
                    original = re.sub(r"^\s*Auto:\s*", "", alert_source or "")
                    rule_note = plain_note if plain_note and plain_note != original else ""
                    moved = await add_alert_rule(edit_remember_tf.value, edit_category_state["value"], rule_note)
                page.pop_dialog()
                await money_changed()
                if edit_remember_cb.value and (edit_remember_tf.value or "").strip():
                    show_dialog(ft.SnackBar(ft.Text(
                        f"Remembered: alerts with “{' '.join(_rule_words(edit_remember_tf.value))}” go to "
                        f"{edit_category_state['value']}" + (f" as “{rule_note}”" if rule_note else "") + "."
                        + (f" {moved} other item(s) updated too." if moved else ""),
                        color="white"), bgcolor="#2E8B57", duration=ft.Duration(seconds=4),
                        behavior=ft.SnackBarBehavior.FLOATING, margin=SNACK_MARGIN))

            async def delete_from_edit(e):
                full = await transactions_for_change()
                if full is None:
                    return
                deleted_entry = None
                pos = find_txn_index(full, actual_idx, entry)
                if pos >= 0:
                    deleted_entry = full.pop(pos)
                    await save_transactions(full)
                page.pop_dialog()
                await money_changed()
                if deleted_entry:
                    show_undo_snackbar(deleted_entry, pos)

            async def repeat_today(e):
                """The same entry again, dated now (e.g. the bus fare you pay every day)."""
                if txn_busy["value"]:
                    return
                txn_busy["value"] = True
                try:
                    ok = await save_new_entries([{
                        "type": entry.get("type", "expense"), "category": entry.get("category", "Other"),
                        "amount": entry.get("amount", 0), "charge": entry.get("charge", 0.0) or 0.0,
                        # you repeated it yourself, so it is not a bank alert any more
                        "note": re.sub(r"^\s*Auto:\s*", "", entry.get("note", "") or ""),
                        "date": datetime.date.today().isoformat(), "time": datetime.datetime.now().strftime("%H:%M"),
                    }])
                finally:
                    txn_busy["value"] = False
                if not ok:
                    return
                page.pop_dialog()
                today_d = datetime.date.today()
                current_view_date["year"], current_view_date["month"] = today_d.year, today_d.month
                await money_changed()
                snack("Added again for today. Tap it if something should change.", color="#2E8B57", seconds=3)

            photo_row = []
            if not ONLINE:
                photo_now = {"photo": entry.get("photo")}
                photo_words = ft.Text("", size=13, color=PURPLE_TEXT, weight=ft.FontWeight.BOLD, expand=True)

                async def photo_changed(name):
                    if not await put_photo_on(entry, name, actual_idx):
                        snack("This entry is not there any more.", color="#C62828")
                        return
                    say_photo()
                    await money_changed()

                def say_photo():
                    photo_words.value = "The receipt. Tap it to look at it" if photo_now["photo"] else "Add a photo of the receipt"
                square, paint_square = photo_square(photo_now, photo_changed, lambda: {"entry": logic.entry_key(entry)}, lambda: re.sub(r"^\s*Auto:\s*", "", edit_note_input.value or "").strip() or str(entry.get("category") or "Receipt"), on_white=True)
                say_photo()
                asyncio.create_task(paint_photo_row(paint_square))
                photo_row = [ft.Container(ft.Row([square, photo_words], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER), on_click=square.on_click, ink=True, border_radius=14)]

            edit_dialog = ft.AlertDialog(scrollable=True, 
                modal=True,
                bgcolor="#FFFFFF",
                title=ft.Text("Edit entry", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                content=ft.Container(
                    content=ft.Column(
                        [
                            field_with_caption("Type", edit_type_row, on_white=True),
                            field_with_caption("Category", edit_category_picker, on_white=True),
                            field_with_caption(f"Amount ({SIGN})", edit_amount_input, on_white=True),
                            field_with_caption(f"Bank charges ({SIGN}, optional)", edit_charge_input, on_white=True),
                            field_with_caption("Note", edit_note_input, on_white=True),
                            *photo_row,
                            field_with_caption("Date", edit_date_button, on_white=True),
                            field_with_caption("Time", edit_time_button, on_white=True),
                            *([remember_box] if alerts_on else []),
                            ft.OutlinedButton(
                                content=ft.Row([ft.Icon(ft.Icons.REPLAY_ROUNDED, size=18, color="#1E88E5"),
                                                ft.Text("Add it again for today", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD)], spacing=6, tight=True),
                                on_click=repeat_today, style=ft.ButtonStyle(side=ft.BorderSide(1, "#DDDDDD"))),
                            edit_error_text,
                        ],
                        tight=True, spacing=15,
                    ),
                    width=300,
                ),
                actions=[
                    ft.TextButton("Cancel", on_click=lambda e: page.pop_dialog(), style=ft.ButtonStyle(color="#666666")),
                    ft.TextButton("Delete", on_click=delete_from_edit, style=ft.ButtonStyle(color="#C62828")),
                    ft.TextButton("Save", on_click=save_edit, style=ft.ButtonStyle(color=PURPLE_TEXT)),
                ],
                actions_alignment=ft.MainAxisAlignment.END,
            )
            show_dialog(edit_dialog)

        async def manage_categories_dialog(e):
            changes = await load_category_changes()

            list_col = ft.Column([], spacing=6)
            selected_icon_key = {"value": None}
            new_cat_field = NFTextField(label="New category name", bgcolor="#FFFFFF", color="black", text_style=ft.TextStyle(color="black"), capitalization=ft.TextCapitalization.WORDS, dense=True, max_length=25)
            new_cat_field.on_change = with_length_warning(new_cat_field, 25)
            add_error_text = ft.Text("", color="red", size=12)

            def build_list():
                rows = []
                for cat in CATEGORY_OPTIONS:
                    def make_remove(name):
                        async def _remove(e):
                            if name == "Other":
                                return
                            if name in CATEGORY_OPTIONS:
                                CATEGORY_OPTIONS.remove(name)
                            CATEGORY_ICONS.pop(name, None)
                            changes.setdefault("removed", [])
                            if name not in changes["removed"]:
                                changes["removed"].append(name)
                            changes.get("added", {}).pop(name, None)
                            await save_category_changes(changes)
                            build_list()
                            redraw()
                        return _remove

                    rows.append(
                        ft.Row(
                            [
                                ft.Row([ft.Icon(category_icon(cat), color=PURPLE_TEXT, size=18), ft.Text(cat, color=PURPLE_TEXT, weight=ft.FontWeight.BOLD, size=13)], spacing=8),
                                ft.IconButton(icon=ft.Icons.CLOSE, icon_color="#C62828", icon_size=16, on_click=make_remove(cat)) if cat != "Other" else ft.Container(width=16),
                            ],
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        )
                    )
                list_col.controls = rows

            build_list()

            icon_buttons = {}

            def build_icon_grid():
                for key, btn in icon_buttons.items():
                    btn.bgcolor = "#FFD700" if selected_icon_key["value"] == key else None
                redraw()

            def make_pick_icon(key):
                def _pick(e):
                    selected_icon_key["value"] = key
                    build_icon_grid()
                return _pick

            for key, icon_val in ICON_PALETTE.items():
                icon_buttons[key] = ft.IconButton(icon=icon_val, icon_color=PURPLE_TEXT, on_click=make_pick_icon(key), bgcolor=None)

            icon_grid = ft.Row(
                list(icon_buttons.values()),
                wrap=True, spacing=2,
            )

            async def add_category(e):
                name = (new_cat_field.value or "").strip()
                if not name:
                    add_error_text.value = "Enter a category name."
                    redraw()
                    return
                if name in CATEGORY_OPTIONS:
                    add_error_text.value = "That category already exists."
                    redraw()
                    return
                if not selected_icon_key["value"]:
                    add_error_text.value = "Pick an icon for it."
                    redraw()
                    return
                CATEGORY_OPTIONS.append(name)
                CATEGORY_ICONS[name] = ICON_PALETTE[selected_icon_key["value"]]
                changes.setdefault("added", {})[name] = selected_icon_key["value"]
                if name in changes.get("removed", []):
                    changes["removed"].remove(name)
                await save_category_changes(changes)
                new_cat_field.value = ""
                selected_icon_key["value"] = None
                add_error_text.value = ""
                build_list()
                build_icon_grid()
                redraw()

            dlg = ft.AlertDialog(scrollable=True, 
                modal=True, bgcolor="#FFFFFF",
                title=ft.Text("Manage categories", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                # No fixed height: the dialog itself scrolls and shrinks with the keyboard.
                # "Add category" sits in the bottom button bar, so the keyboard can't hide it.
                content=ft.Container(
                    content=ft.Column(
                        [
                            ft.Text("Add a new one", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD, size=13),
                            new_cat_field,
                            ft.Text("Pick an icon:", color=PURPLE_TEXT, size=12),
                            icon_grid,
                            add_error_text,
                            ft.Divider(height=1, color="#DDDDDD"),
                            ft.Text("Your categories", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD, size=13),
                            list_col,
                        ],
                        spacing=8, tight=True,
                    ),
                    width=300,
                ),
                actions=[
                    ft.TextButton("Close", on_click=lambda e: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT)),
                    ft.ElevatedButton("Add category", on_click=add_category, style=ft.ButtonStyle(bgcolor="#2E8B57", color="white")),
                ],
                actions_alignment=ft.MainAxisAlignment.END,
            )
            show_dialog(dlg)

        async def manage_quick_add_dialog(e):
            shortcuts = await load_quick_add()

            new_label = NFTextField(label="Label", bgcolor="#FFFFFF", color=PURPLE_TEXT, text_style=ft.TextStyle(color=PURPLE_TEXT, weight=ft.FontWeight.BOLD), dense=True, capitalization=ft.TextCapitalization.WORDS, max_length=30)
            new_label.on_change = with_length_warning(new_label, 30)
            new_type_row, new_type_state = build_type_toggle("expense", on_white=True)
            new_category_picker, new_category_state = build_category_picker("Other")
            new_amount = NFTextField(label=f"Amount ({SIGN})", keyboard_type=ft.KeyboardType.NUMBER, bgcolor="#FFFFFF", color=PURPLE_TEXT, text_style=ft.TextStyle(color=PURPLE_TEXT, weight=ft.FontWeight.BOLD), dense=True, max_length=15)
            new_amount.on_change = with_length_warning(new_amount, 15)
            error_text = ft.Text("", color="red", size=12)

            list_col = ft.Column([], spacing=6)

            def build_list():
                rows = []
                for i, s in enumerate(shortcuts):
                    def make_remove(idx):
                        async def _remove(e):
                            del shortcuts[idx]
                            await save_quick_add(shortcuts)
                            build_list()
                            redraw()
                        return _remove
                    rows.append(
                        ft.Row(
                            [
                                ft.Text(f"{s.get('label')} ({naira(s.get('amount', 0))})", color=PURPLE_TEXT, size=13, weight=ft.FontWeight.BOLD),
                                ft.IconButton(icon=ft.Icons.CLOSE, icon_color="#C62828", icon_size=16, on_click=make_remove(i)),
                            ],
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        )
                    )
                list_col.controls = rows if rows else [ft.Text("No shortcuts yet.", color=DARK_TEXT, size=12)]

            build_list()

            async def add_shortcut(e):
                label = (new_label.value or "").strip()
                try:
                    amount = to_number(new_amount.value, required=True)
                except (ValueError, TypeError):
                    error_text.value = "Enter a valid amount."
                    redraw()
                    return
                if not label:
                    error_text.value = "Enter a label."
                    redraw()
                    return
                shortcuts.append({
                    "label": label,
                    "type": new_type_state["value"],
                    "category": new_category_state["value"],
                    "amount": amount,
                    "note": "",
                })
                await save_quick_add(shortcuts)
                new_label.value = ""
                new_amount.value = ""
                error_text.value = ""
                build_list()
                redraw()

            async def close_manager(e):
                page.pop_dialog()
                redraw()

            dlg = ft.AlertDialog(scrollable=True, 
                modal=True,
                bgcolor="#FFFFFF",
                title=ft.Text("Quick Add shortcuts", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                content=ft.Container(
                    content=ft.Column(
                        [
                            ft.Text("Add a new one", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD, size=13),
                            new_label,
                            new_type_row,
                            new_category_picker,
                            new_amount,
                            error_text,
                            ft.Divider(height=1, color="#DDDDDD"),
                            ft.Text("Your shortcuts", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD, size=13),
                            list_col,
                        ],
                        spacing=10, tight=True,
                    ),
                    width=280,
                ),
                actions=[
                    ft.TextButton("Done", on_click=close_manager, style=ft.ButtonStyle(color=PURPLE_TEXT)),
                    ft.ElevatedButton("Save shortcut", on_click=add_shortcut, style=ft.ButtonStyle(bgcolor="#2E8B57", color="white")),
                ],
                actions_alignment=ft.MainAxisAlignment.END,
            )
            show_dialog(dlg)

        # -------------------- MENUS --------------------
        def _menu_row_content(icon, label, color, trailing=None):
            items = [ft.Icon(icon, color=color, size=20),
                     ft.Text(label, color=PURPLE_TEXT, weight=ft.FontWeight.BOLD, size=14, expand=True)]
            if trailing is not None:
                items.append(trailing)
            return ft.Container(content=ft.Row(items, spacing=12), width=240)

        def make_option_row(icon, label, color, action, trailing=None):
            async def run_after_close(e):
                page.pop_dialog()
                result = action(e)
                if asyncio.iscoroutine(result):
                    await result
            return ft.TextButton(content=_menu_row_content(icon, label, color, trailing), on_click=run_after_close)

        def show_menu_dialog(title, rows):
            show_dialog(ft.AlertDialog(
                scrollable=True, modal=True, bgcolor="#FFFFFF",
                title=ft.Text(title, color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                content=ft.Container(ft.Column(rows, spacing=4, tight=True), width=270),
                actions=[ft.TextButton("Close", on_click=lambda e: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT))],
                actions_alignment=ft.MainAxisAlignment.END,
            ))

        def open_money_options_menu(e):
            month_name = datetime.date(current_view_date["year"], current_view_date["month"], 1).strftime("%B")
            rows = [
                make_option_row(ft.Icons.SWITCH_ACCOUNT_ROUNDED, "Change profile", "#1E88E5", open_profile_picker),
                make_option_row(ft.Icons.TABLE_CHART_ROUNDED, "Export to Excel", "#2E8B57", export_excel),
                make_option_row(ft.Icons.PICTURE_AS_PDF_ROUNDED, f"PDF of {month_name}", "#C62828", export_month_pdf),
                make_option_row(ft.Icons.PICTURE_AS_PDF_ROUNDED, f"PDF of {current_view_date['year']}", "#C62828", export_year_pdf),
                make_option_row(ft.Icons.REPEAT_ROUNDED, "Repeating entries", "#2E8B57", manage_recurring_dialog),
                make_option_row(ft.Icons.FLASH_ON_ROUNDED, "Quick Add shortcuts", "#EF6C00", manage_quick_add_dialog),
                make_option_row(ft.Icons.CATEGORY_ROUNDED, "Categories", "#8E24AA", manage_categories_dialog),
                make_option_row(ft.Icons.BACKUP_ROUNDED, "Backup & restore", "#1E88E5", open_backup_dialog),
            ]
            if is_personal_build():
                rows.append(make_option_row(ft.Icons.SYNC_ROUNDED, "Bank alerts", "#2E8B57", open_notification_sync_dialog))
            show_menu_dialog("Money options", rows)

        # Don't read captured bank alerts while the app is opening; that runs a few
        # seconds after the first screen is up (see "after_first_screen" below).
        last_auto_ingest["t"] = time.monotonic()
        try:
            await apply_recurring_all()  # add rent/salary etc. that fell due while the app was closed
        except Exception:
            pass

        # ==================================================================
        # AJO (ROTATING SAVINGS GROUP) TAB
        # ==================================================================
        def is_valid_ajo_group(g):
            return (isinstance(g, dict) and isinstance(g.get("id"), str) and g.get("id")
                    and isinstance(g.get("name"), str) and isinstance(g.get("members", []), list))

        def give_planets(groups):
            """Every member has a planet from the start, and keeps it whatever happens to the order."""
            for g in groups:
                try:
                    logic.ajo_keep_planets(g)
                except Exception:
                    pass  # a strange name in an old group: the page finds a planet for it by itself
            return groups

        async def load_ajo_groups():
            try:
                raw = await prefs.get("ajo_groups")
                groups = json.loads(raw) if raw else []
                # Skip anything that isn't a real group, so one bad entry can never stop the app opening.
                return give_planets([g for g in groups if is_valid_ajo_group(g)]) if isinstance(groups, list) else []
            except Exception:
                return []

        async def save_ajo_groups(groups):
            # Stamp the time on any group YOU run (admin) whose content changed, so members can
            # tell which shared file is the newest.
            try:
                old_raw = await prefs.get("ajo_groups")
                old = {g.get("id"): g for g in (json.loads(old_raw) if old_raw else []) if isinstance(g, dict)}
            except Exception:
                old = {}
            now_iso = datetime.datetime.now().isoformat(timespec="seconds")
            for i, g in enumerate(give_planets(groups)):
                if not isinstance(g, dict):
                    continue
                if not g.get("is_admin", True):
                    # Somebody else's group: a page that was drawn earlier must not bring back an older state of it.
                    kept = old.get(g.get("id"))
                    if kept and not kept.get("is_admin", True) and str(kept.get("updated_at") or "") > str(g.get("updated_at") or ""):
                        groups[i] = kept
                    continue
                if g.get("order") and not g.get("round_since"):
                    g["round_since"] = now_iso[:16]  # a round begins: money from now on counts for it (logic.ajo_follow_money)
                prev = old.get(g.get("id"))
                logic.ajo_stamp_payments(prev, g, now_iso[:16])  # the proof of every payment (logic.ajo_receipt)
                if prev is None or group_fingerprint(prev) != group_fingerprint(g) or not g.get("updated_at"):
                    g["updated_at"] = now_iso
            return (await prefs.set("ajo_groups", json.dumps(groups))) is not False

        async def send_group_file(group_id, any_app=False):
            """Sends the group to its members: WhatsApp opens with the file in its hands. The members tap it there,
            and their own app opens it (see take_in_group). any_app: the phone's whole list of apps."""
            groups_now = await load_ajo_groups()
            group = next((g for g in groups_now if g.get("id") == group_id), None)
            if not group:
                return
            if not group.get("updated_at"):
                group["updated_at"] = datetime.datetime.now().isoformat(timespec="seconds")
            lively = await live()
            data = logic.pack_ajo_group(group, lively.key_of(group))
            st = ajo_round_status(group)
            stand = f"round {st['round']} of {st['rounds']}" if st else f"{len(group.get('members') or [])} members"
            plain_name = re.sub(r"[^\w \-]+", " ", group["name"]).strip() or countries.circle()
            name = f"{plain_name} - {stand}.ajo"
            text = (f"{group['name']}, {stand}. Tap the file to open it in the {APP_NAME} app. "
                    f"No app yet? {PLAY_PAGE}")

            async def sent():
                group["last_shared_at"] = group["updated_at"]
                group["last_sent_on"] = datetime.datetime.now().isoformat(timespec="seconds")
                await save_ajo_groups(groups_now)
                await refresh_if_open("Ajo Groups")

            async def with_any_app(e=None):
                if e is not None:
                    page.pop_dialog()
                if await share_file(data, name, "application/octet-stream", text):
                    await sent()
                    return
                path = await picker_save_file(dialog_title="Save the group file", file_name=name, file_type=ft.FilePickerFileType.ANY, src_bytes=data)
                if path or (page.web and path is None):  # web: the browser downloads it and returns nothing
                    await sent()
                    snack("Group file saved. Send it to your members on WhatsApp, as a document.", color="#8E24AA", seconds=6)

            def with_whatsapp(package):
                async def go(e=None):
                    if e is not None:
                        page.pop_dialog()
                    external_busy["until"] = time.time() + 5
                    try:
                        await asyncio.to_thread(hand_file_to, package, data, name, "application/octet-stream", text)
                    except Exception as ex:
                        remember_problem("Group file to WhatsApp", ex)
                        await with_any_app()
                        return
                    await sent()
                return go

            here = await asyncio.to_thread(whatsapps_here) if on_android(page) and not any_app else []
            if len(here) == 1:
                await with_whatsapp(here[0][0])()
            elif here:
                show_dialog(ft.AlertDialog(modal=True, bgcolor="#FFFFFF", title=ft.Text("Send with", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                                           content=ft.Column([gold_button(label, ft.Icons.SEND_ROUNDED, with_whatsapp(package)) for package, label in here], tight=True, spacing=10, width=270),
                                           actions=[ft.TextButton("Another app", on_click=with_any_app, style=ft.ButtonStyle(color=PURPLE_TEXT)),
                                                    ft.TextButton("Cancel", on_click=lambda e: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT))]))
                redraw()
            else:
                await with_any_app()

        async def load_active_ajo_id():
            try:
                return await prefs.get("active_ajo_group_id")
            except Exception:
                return None

        async def save_active_ajo_id(gid):
            await prefs.set("active_ajo_group_id", gid or "")

        def new_ajo_id():
            return str(int(datetime.datetime.now().timestamp() * 1000))

        ajo_now = {"name": "", "admin": True, "exists": False, "id": None, "all_owing": False}  # the group on screen
        ajo_cards = ft.Column([], spacing=12, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

        def wide_button(text, icon, colour, handler, outlined=False, disabled=False, expand=None):
            content = ft.Row([ft.Icon(icon, color=colour if outlined else "white", size=18), ft.Text(text, color="white", weight=ft.FontWeight.BOLD, size=14)],
                             spacing=6, tight=True, alignment=ft.MainAxisAlignment.CENTER)
            if outlined:
                return ft.OutlinedButton(content=content, on_click=handler, disabled=disabled, expand=expand,
                                         style=ft.ButtonStyle(side=ft.BorderSide(1, colour), bgcolor=ft.Colors.with_opacity(0.42, ft.Colors.BLACK), padding=ft.Padding(left=8, right=8, top=12, bottom=12)))
            return ft.ElevatedButton(content=content, on_click=handler, disabled=disabled, expand=expand,
                                     style=ft.ButtonStyle(bgcolor=colour, padding=ft.Padding(left=8, right=8, top=12, bottom=12)))

        def small_button(text, icon, colour, handler):
            return ft.Container(ft.Row([ft.Icon(icon, color="white", size=16), ft.Text(text, color="white", weight=ft.FontWeight.BOLD, size=13)], spacing=6, tight=True),
                                on_click=handler, ink=True, bgcolor=colour, border_radius=18, padding=ft.Padding(left=13, right=15, top=9, bottom=9))

        def planet_pic(number, size, **more):
            """The planet of a member (see logic.ajo_planets)."""
            return ft.Image(src=f"draw_planet_{number:02d}.webp", width=size, height=size, gapless_playback=True, **more)

        def crown_pic(wide):
            """The crown alone (its picture has some empty room under it)."""
            return ft.Stack([ft.Container(ft.Image(src="draw_crown_worn.webp", width=wide, height=wide * 1.136, gapless_playback=True), left=0, top=0)], width=wide, height=wide * 0.78)

        def crowned_planet(number, size):
            """The planet of the one who collects, with the crown on it."""
            wide = size * 0.56
            return ft.Stack([ft.Container(planet_pic(number, size), left=0, top=size * 0.28),
                             ft.Container(ft.Image(src="draw_crown_worn.webp", width=wide, height=wide * 1.136, gapless_playback=True), left=size * 0.18, top=0, rotate=-0.17)],
                            width=size, height=size * 1.28)

        def choice_row(icon, colour, text, sub, handler):
            """One answer in a white window: what it is, and what it does."""
            return ft.Container(
                ft.Row([ft.Icon(icon, color=colour, size=24),
                        ft.Column([ft.Text(text, color=PURPLE_TEXT, weight=ft.FontWeight.BOLD, size=14)] + ([ft.Text(sub, color="#666666", size=12)] if sub else []),
                                  spacing=1, tight=True, expand=True)], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                on_click=handler, ink=True, border_radius=12, bgcolor="#F3EEF8", padding=ft.Padding(left=12, right=12, top=11, bottom=11))

        def names_in_words(names, most=3, many="members"):
            """'Ese', 'Ese and Tega', 'Ese, Tega and Love', or 'All 7 members' when it gets long."""
            if len(names) > most:
                return f"{len(names)} {many}"
            return names[0] if len(names) == 1 else ", ".join(names[:-1]) + f" and {names[-1]}"

        def collected_words(done, members):
            return ("Both" if done == members == 2 else f"All {members}" if done == members else f"{done} of {members}") + " members have collected"

        def undo_snack(text, undo, seconds=6):
            """A message with an Undo button."""
            used = {"it": False}

            async def once(e):  # (the phone tells it twice: as a tap on the button and on the message)
                if not used["it"]:
                    used["it"] = True
                    await undo()
            show_dialog(ft.SnackBar(ft.Text(text, color="white"), action=ft.SnackBarAction(label="Undo", text_color="#FFD54F", on_click=once), on_action=once, persist=False,
                                    duration=ft.Duration(seconds=seconds), bgcolor=PURPLE_TEXT, behavior=ft.SnackBarBehavior.FLOATING, margin=SNACK_MARGIN))
            redraw()

        def offer_group_undo(say, gid, before, after, at=0):
            """Undo for something that was done to a group. before: the whole group as it was; after: its
            fingerprint now, None when it was deleted (at: where it stood in the list)."""
            async def undo():
                groups = await load_ajo_groups()
                now = next((i for i, g in enumerate(groups) if g["id"] == gid), None)
                if (group_fingerprint(groups[now]) if now is not None else None) != after:
                    snack("The group has changed since then, so it stays as it is.", color="#8E24AA", seconds=4)
                    return
                old = json.loads(before)
                if now is None:
                    groups.insert(min(at, len(groups)), old)
                    await save_active_ajo_id(gid)
                sent = now is not None and groups[now].get("last_shared_at") != old.get("last_shared_at")
                if now is not None:
                    old.update({k: groups[now][k] for k in ("last_shared_at", "last_sent_on") if k in groups[now]})
                    known = {r.get("entry") for r in old.get("by_money") or []}  # money that was seen stays seen: it must not tick anybody again
                    old["by_money"] = (old.get("by_money") or []) + [dict(r, who=[]) for r in groups[now].get("by_money") or [] if r.get("entry") not in known]
                    groups[now] = old
                if sent or live_ui["it"] is not None and live_ui["it"].of(old):  # the members have the newer state: this one has to count as newer again
                    await save_ajo_groups(groups)
                else:
                    await prefs.set("ajo_groups", json.dumps(groups))
                await refresh_ajo_ui()
                if page_now["name"] != "Ajo Groups":
                    await refresh_open_page()
                snack("It is as it was before.", color="#2E8B57")
            undo_snack(say, undo)

        async def change_ajo_group(gid, change, say):
            """Does something to a group you run, and offers Undo. change(group) returns False when it can't be done."""
            groups = await load_ajo_groups()
            group = next((g for g in groups if g["id"] == gid), None)
            if group is None or not group.get("is_admin", True):
                return False
            before = json.dumps(group)
            if change(group) is False:
                await refresh_ajo_ui()
                snack("The group has changed in the meantime. Please look again.", color="#8E24AA", seconds=4)
                return False
            if not await save_ajo_groups(groups):
                return False
            await refresh_ajo_ui()
            offer_group_undo(say, gid, before, group_fingerprint(group))
            return True

        async def ask_delete_group(gid):
            """Takes a group off this phone, at any time, after one question. Undo brings it back."""
            group = next((g for g in await load_ajo_groups() if g["id"] == gid), None)
            if group is None:
                return
            name, mine, st = group["name"], group.get("is_admin", True), ajo_round_status(group)

            async def delete(e):
                page.pop_dialog()
                groups = await load_ajo_groups()
                at = next((i for i, g in enumerate(groups) if g["id"] == gid), None)
                if at is None:  # a second tap
                    return
                gone = groups.pop(at)
                if not await save_ajo_groups(groups):
                    return
                if await load_active_ajo_id() in (gid, None, ""):
                    await save_active_ajo_id(groups[min(at, len(groups) - 1)]["id"] if groups else "")
                await refresh_ajo_ui()
                await to_page_top()
                offer_group_undo(f"{name} is {'deleted' if mine else 'removed'}.", gid, json.dumps(gone), None, at)

            say = f"“{name}” goes off this phone, with all its members, payments and past cycles." if mine else f"“{name}” goes off this phone. The group itself goes on: your admin keeps it."
            if mine and st:
                say += f"\n\nRound {st['round']} of {st['rounds']} is still running."
            if mine and (await live()).mine(group):
                say += "\n\nThe group is live: your members keep what they see now, but get no more changes."
            show_dialog(ft.AlertDialog(
                modal=True, bgcolor="#FFFFFF",
                title=ft.Text("Delete this group?" if mine else "Remove this group?", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                content=ft.Text(say, color=DARK_TEXT, size=14),
                actions=[ft.TextButton("Cancel", on_click=lambda ev: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT)),
                         ft.ElevatedButton("Delete" if mine else "Remove", on_click=delete, style=ft.ButtonStyle(bgcolor="#C62828", color="white"))],
                actions_alignment=ft.MainAxisAlignment.END))
            redraw()

        # ---- where the money goes: the bank account of the one who collects
        async def copy_account(account):
            try:
                await copy_to_clipboard(account["number"])
                snack(f"{account['number']} is copied. Paste it in your bank app.", color="#2E8B57", seconds=4)
            except Exception:
                snack("Could not copy it. Please type the number.", color="#C62828")

        def pay_block(group, name, admin=False):
            """Bank, number and name, with a button that copies the number. None: nothing is written down (the admin can do that)."""
            account = logic.ajo_account(group, name)

            async def write(e):
                await bank_window(group["id"], name)

            async def copy(e):
                await copy_account(account)
            if account is None:
                if not admin:
                    return None
                return ft.Container(ft.Row([ft.Icon(ft.Icons.ACCOUNT_BALANCE_ROUNDED, color=GOLD, size=18), ft.Text(f"Write down {name}'s bank account", color=GOLD, size=13, weight=ft.FontWeight.BOLD, expand=True),
                                            ft.Icon(ft.Icons.CHEVRON_RIGHT_ROUNDED, color=GOLD, size=18)], spacing=8), on_click=write, ink=True, border_radius=12,
                                    padding=ft.Padding(left=12, right=8, top=9, bottom=9), border=ft.Border.all(1, ft.Colors.with_opacity(0.45, GOLD)))
            room = (page.width or 400) - 2 * side_pad["v"] - 28 - 22 - 24 - 24 - 45 - 38 * draw_stage["letters"]  # the icon, the button and the air around them
            return ft.Container(
                ft.Row([ft.Icon(ft.Icons.ACCOUNT_BALANCE_ROUNDED, color=GOLD, size=24),
                        ft.Column([ft.Text(account["number"], color="white", size=fit_size(account["number"], room, 20, 10), weight=ft.FontWeight.W_800),  # (never cut: every digit counts)
                                   ft.Text(", ".join(x for x in (account["bank"], account["name"]) if x), color=SOFT_TEXT, size=13, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS)], spacing=0, tight=True, expand=True),
                        ft.Container(ft.Row([ft.Icon(ft.Icons.CONTENT_COPY_ROUNDED, color=INK, size=15), ft.Text("Copy", color=INK, size=13, weight=ft.FontWeight.BOLD)], spacing=5, tight=True),
                                     on_click=copy, ink=True, bgcolor=GOLD, border_radius=16, padding=ft.Padding(left=12, right=13, top=8, bottom=8))], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                on_click=write if admin else copy, ink=True, border_radius=14, bgcolor=ft.Colors.with_opacity(0.10, ft.Colors.WHITE), padding=ft.Padding(left=12, right=10, top=10, bottom=10))

        async def bank_window(gid, name, then=None):
            """The admin writes down where a member wants the money."""
            group = next((g for g in await load_ajo_groups() if g["id"] == gid), None)
            if group is None or not group.get("is_admin", True):
                return
            async def save(bank, number, holder):
                await change_ajo_group(gid, lambda g: logic.ajo_set_account(g, name, bank, number, holder) or None, f"{name}'s bank account is saved.")
                await after()

            async def remove():
                await change_ajo_group(gid, lambda g: logic.ajo_set_account(g, name) or None, f"{name}'s bank account is taken away.")
                await after()

            async def after():
                if then:
                    await then()
            account_form(group, name, logic.ajo_account(group, name) or {}, f"The members see it when {name} collects.", save, remove, after)

        def account_form(group, name, have, words, save_it, remove_it=None, after=None, title=None):
            """Bank, number and the name on the account. save_it(bank, number, holder), remove_it() and after() are what comes then."""
            code = group.get("currency") or countries.money().code
            nigeria = code == "NGN"
            bank = dlg_field(label="Bank" if nigeria else "Bank or mobile money", value=have.get("bank", ""), max_length=40, capitalization=ft.TextCapitalization.WORDS)
            number = dlg_field(label="Account number" if nigeria else "Account or phone number", value=have.get("number", ""), max_length=14 if nigeria else 40, keyboard_type=ft.KeyboardType.NUMBER if nigeria else ft.KeyboardType.TEXT)
            holder = dlg_field(label="Name on the account", value=have.get("name", ""), max_length=60, capitalization=ft.TextCapitalization.CHARACTERS)
            problem, hints = ft.Text("", color="red", size=12, visible=False), ft.Row([], spacing=6, run_spacing=6, wrap=True, visible=False)

            def suggest(e=None):
                found = logic.banks_like(bank.value) if nigeria else []

                def take(b):
                    def _take(ev):
                        bank.value = b
                        suggest()
                    return _take
                hints.controls = [ft.Container(ft.Text(b, color=PURPLE_TEXT, size=13, weight=ft.FontWeight.BOLD), on_click=take(b), ink=True, bgcolor="#F3EEF8", border_radius=14, padding=ft.Padding(left=12, right=12, top=7, bottom=7)) for b in found]
                hints.visible = bool(found)
                redraw()
            bank.on_change = suggest

            async def save(e):
                clean, wrong = logic.account_number(number.value, code)
                if not wrong and not (bank.value or "").strip():
                    wrong = "Type the bank."
                if wrong:
                    problem.value, problem.visible = wrong, True
                    redraw()
                    return
                page.pop_dialog()
                await save_it(bank.value, clean, holder.value)

            async def remove(e):
                page.pop_dialog()
                await remove_it()

            async def cancel(e):
                page.pop_dialog()
                if after:
                    await after()
            show_dialog(ft.AlertDialog(
                scrollable=True, modal=True, bgcolor="#FFFFFF", title=ft.Row([planet_pic(logic.ajo_planets(group).get(name, 0), 40), ft.Text(title or f"{name}'s bank account", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD, size=19, expand=True, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS)], spacing=12),
                content=ft.Container(ft.Column([ft.Text(words, color=DARK_TEXT, size=13), number, bank, hints, holder, problem], spacing=10, tight=True), width=300),
                actions=([ft.TextButton("Remove", on_click=remove, style=ft.ButtonStyle(color="#C62828"))] if have and remove_it else [])
                + [ft.TextButton("Cancel", on_click=cancel, style=ft.ButtonStyle(color=PURPLE_TEXT)), ft.ElevatedButton("Save", on_click=save, style=ft.ButtonStyle(bgcolor="#2E8B57", color="white"))], actions_alignment=ft.MainAxisAlignment.END))
            redraw()

        async def accounts_window(gid):
            """All members, and where each one wants the money."""
            group = next((g for g in await load_ajo_groups() if g["id"] == gid), None)
            if group is None:
                return
            admin, theirs = group.get("is_admin", True), logic.ajo_planets(group)

            def tapped(name, account):
                async def go(e):
                    page.pop_dialog()
                    if admin:
                        async def again():
                            await accounts_window(gid)
                        await bank_window(gid, name, again)
                    elif account:
                        await copy_account(account)
                return go
            rows = []
            for name in group.get("order") or group.get("members") or []:
                account = logic.ajo_account(group, name)
                rows.append(ft.Container(
                    ft.Row([planet_pic(theirs.get(name, 0), 32),
                            ft.Column([ft.Text(name, color=PURPLE_TEXT, weight=ft.FontWeight.BOLD, size=14, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                                       ft.Text(logic.account_words(account) if account else "Not written down yet", color="#666666", size=12)], spacing=1, tight=True, expand=True),
                            ft.Icon(ft.Icons.EDIT_ROUNDED if admin else ft.Icons.CONTENT_COPY_ROUNDED, color="#00897B", size=18, visible=admin or account is not None)], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    on_click=tapped(name, account), ink=True, border_radius=12, bgcolor="#F3EEF8", padding=ft.Padding(left=12, right=12, top=8, bottom=8)))
            show_dialog(ft.AlertDialog(
                scrollable=True, modal=True, bgcolor="#FFFFFF", title=ft.Text("Bank accounts", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                content=ft.Container(ft.Column([ft.Text("Tap a member to write down the bank, the number and the name. The members see it when it is that member's turn." if admin else "Tap a number to copy it. Check the name in your bank app before you send money.", color=DARK_TEXT, size=13)]
                                               + (rows or [ft.Text("There are no members yet.", color=DARK_TEXT, size=14)]), spacing=8, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH), width=300),
                actions=[ft.TextButton("Close", on_click=lambda e: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT))], actions_alignment=ft.MainAxisAlignment.END))
            redraw()

        def delete_group_button(group):
            async def ask(e):
                await ask_delete_group(group["id"])
            return wide_button("Delete this group" if group.get("is_admin", True) else "Remove this group from my phone", ft.Icons.DELETE_OUTLINE_ROUNDED, MONEY_RED, ask, outlined=True)

        def view_only_note():
            return ft.Row([ft.Icon(ft.Icons.VISIBILITY_ROUNDED, color=GOLD, size=16),
                           ft.Text("View only. The admin of this group makes the changes.", color=GOLD, size=12, weight=ft.FontWeight.BOLD, expand=True)], spacing=6)

        def blend_countdown_color(days_left):
            green = (46, 139, 87)
            yellow = (255, 215, 0)
            red = (198, 40, 40)
            max_days = 30
            clamped = max(0, min(days_left, max_days))
            t = 1 - (clamped / max_days)
            if t <= 0.5:
                local_t = t / 0.5
                r = int(green[0] + (yellow[0] - green[0]) * local_t)
                g = int(green[1] + (yellow[1] - green[1]) * local_t)
                b = int(green[2] + (yellow[2] - green[2]) * local_t)
            else:
                local_t = (t - 0.5) / 0.5
                r = int(yellow[0] + (red[0] - yellow[0]) * local_t)
                g = int(yellow[1] + (red[1] - yellow[1]) * local_t)
                b = int(yellow[2] + (red[2] - yellow[2]) * local_t)
            return f"#{r:02x}{g:02x}{b:02x}"

        def build_ajo_pdf_bytes(group, note=""):
            pdf, PF = make_pdf()
            code = group.get("currency") or CODE

            def _san(t):
                return pdf_text(t, PF)
            pdf.add_page()
            pdf.set_font(PF, "B", 16)
            pdf.cell(0, 10, f"{APP_NAME} - {countries.circle()} Progress Report", ln=True, align="C")
            pdf.set_font(PF, "", 12)
            pdf.cell(0, 8, _san(group.get("name", f"{countries.circle()} Group")), ln=True, align="C")
            pdf.set_font(PF, "", 9)
            pdf.cell(0, 6, f"Generated: {datetime.date.today().isoformat()}", ln=True, align="C")
            pdf.ln(6)

            if note:
                pdf.set_font(PF, "B", 12)
                pdf.cell(0, 8, "Note from Admin", ln=True)
                pdf.set_font(PF, "I", 10)
                pdf.multi_cell(0, 6, _san(note))
                pdf.ln(4)

            rules = _san(group.get("rules", ""))
            pdf.set_font(PF, "B", 12)
            pdf.cell(0, 8, "Rules & Regulations", ln=True)
            pdf.set_font(PF, "", 10)
            pdf.multi_cell(0, 6, rules if rules else "No rules have been set.")
            pdf.ln(4)

            order = group.get("order", [])

            if order:
                pdf.set_font(PF, "B", 12)
                pdf.cell(0, 8, "Full Payout Schedule", ln=True)
                pdf.set_font(PF, "", 10)
                for i, name in enumerate(order):
                    safe_name = _san(name)
                    month_str = logic.ajo_round_label(group, i)
                    due = logic.ajo_due_date(group, i) if group.get("every", "month") == "month" else None
                    due_str = f", due {due.day} {due.strftime('%b')}" if due else ""
                    pdf.cell(0, 6, f"{i + 1}. {safe_name} - {month_str}{due_str}", ln=True)
                pdf.ln(4)

                current_round = group.get("current_round", 1)
                if current_round <= len(order):
                    raw_collector = order[current_round - 1]
                    collector = _san(raw_collector)
                    contribution = group.get("contribution_amount", 0)
                    payments = group.get("payments", {}).get(str(current_round), {})
                    paid_count_pdf = sum(1 for v in payments.values() if v)
                    total_pot = contribution * (1 + paid_count_pdf)
                    pdf.set_font(PF, "B", 12)
                    pdf.cell(0, 8, f"Current Status - Round {current_round} of {len(order)}", ln=True)
                    pdf.set_font(PF, "", 10)
                    pdf.cell(0, 6, f"Collector: {collector}", ln=True)
                    pdf.cell(0, 6, f"Amount So Far: {code} {total_pot:,.2f}", ln=True)
                    due_date_pdf = logic.ajo_due_date(group, current_round - 1)
                    if due_date_pdf:
                        try:
                            days_left_pdf = (due_date_pdf - datetime.date.today()).days
                            if days_left_pdf > 0:
                                pdf.cell(0, 6, f"Days Left: {days_left_pdf}", ln=True)
                            elif days_left_pdf == 0:
                                pdf.cell(0, 6, "Due Today", ln=True)
                            else:
                                pdf.cell(0, 6, f"Overdue by {abs(days_left_pdf)} day(s)", ln=True)

                            bar_color_hex = blend_countdown_color(days_left_pdf)
                            bar_r = int(bar_color_hex[1:3], 16)
                            bar_g = int(bar_color_hex[3:5], 16)
                            bar_b = int(bar_color_hex[5:7], 16)
                            bar_fill_ratio = max(0.05, min(1.0, days_left_pdf / 30))
                            bar_x = pdf.get_x()
                            bar_y = pdf.get_y() + 2
                            pdf.set_fill_color(220, 220, 220)
                            pdf.rect(bar_x, bar_y, 60, 4, style="F")
                            pdf.set_fill_color(bar_r, bar_g, bar_b)
                            pdf.rect(bar_x, bar_y, 60 * bar_fill_ratio, 4, style="F")
                            pdf.ln(8)
                        except Exception:
                            pass
                    pdf.ln(4)

                    contributing_members = [m for m in order if m != raw_collector]
                    paid_members = [m for m in contributing_members if payments.get(m, False)]
                    unpaid_members = [m for m in contributing_members if not payments.get(m, False)]
                    pdf.set_font(PF, "B", 12)
                    pdf.cell(0, 8, f"Paid This Round ({len(paid_members)})", ln=True)
                    pdf.set_font(PF, "", 10)
                    if paid_members:
                        for m in paid_members:
                            pdf.cell(0, 6, _san(m), ln=True)
                    else:
                        pdf.cell(0, 6, "No one has paid yet.", ln=True)
                    pdf.ln(2)
                    pdf.set_font(PF, "B", 12)
                    pdf.cell(0, 8, f"Not Yet Paid ({len(unpaid_members)})", ln=True)
                    pdf.set_font(PF, "", 10)
                    if unpaid_members:
                        for m in unpaid_members:
                            pdf.cell(0, 6, _san(m), ln=True)
                    else:
                        pdf.cell(0, 6, "Everyone has paid!", ln=True)
                    pdf.ln(4)
                else:
                    pdf.set_font(PF, "B", 12)
                    pdf.cell(0, 8, f"This {countries.circle()} cycle is complete.", ln=True)
                    pdf.ln(4)

            owing = logic.ajo_still_owing(group)
            if owing:
                pdf.set_font(PF, "B", 12)
                pdf.cell(0, 8, f"Still Owing From Earlier Rounds ({len(owing)})", ln=True)
                pdf.set_font(PF, "", 10)
                for o in owing:
                    pdf.cell(0, 6, _san(f"{o['member']}: {code} {o['amount']:,.2f} to {o['collector']} (round {o['round']})"), ln=True)
                pdf.ln(4)

            collected, skipped = logic.ajo_rounds_over(group)
            if collected:
                pdf.set_font(PF, "B", 12)
                pdf.cell(0, 8, "Already Collected (History)", ln=True)
                pdf.set_font(PF, "", 10)
                for h in collected:
                    pdf.cell(0, 6, _san(f"Round {h.get('round')}: {h.get('collector', '')} collected {code} {h.get('amount', 0):,.2f} on {h.get('date', '')}"), ln=True)
                pdf.ln(4)
            if skipped:
                pdf.set_font(PF, "B", 12)
                pdf.cell(0, 8, "Skipped Rounds", ln=True)
                pdf.set_font(PF, "", 10)
                for h in skipped:
                    pdf.cell(0, 6, _san(f"Round {h.get('round')}: {h.get('collector', '')} did not collect (skipped on {h.get('date', '')})"), ln=True)

            return bytes(pdf.output())

        async def refresh_ajo_ui():
            lively = await live()
            groups = await load_ajo_groups()
            active_id = await load_active_ajo_id()

            active_group = None
            for g in groups:
                if g["id"] == active_id:
                    active_group = g
                    break
            if not active_group and groups:
                active_group = groups[0]
                await save_active_ajo_id(active_group["id"])

            if not active_group:
                ajo_now.update(name="", admin=True, exists=False)
                paint_top_bar()
                ajo_cards.controls = [panel([
                    ft.Row([ft.Icon(ft.Icons.GROUPS_ROUNDED, color="#CE93D8", size=40)], alignment=ft.MainAxisAlignment.CENTER),
                    ft.Text(f"You're not in any {countries.circle()} group yet", color="white", size=17, weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER),
                    ft.Text((f"Start a group for your {countries.circle()}, Esusu or Adashe." if countries.at_home() else countries.circle_words()) +
                            " The app draws the order, keeps count of who has paid, and reminds you when a round is due.", color=SOFT_TEXT, size=13, text_align=ft.TextAlign.CENTER),
                    wide_button("Create a group", ft.Icons.ADD_ROUNDED, "#8E24AA", create_ajo_group_dialog),
                    wide_button("Join with a link from my admin", ft.Icons.SENSORS_ROUNDED, "#FF8A80", lambda e: lively.ask_for_link(), outlined=True),
                    wide_button("Open a group file", ft.Icons.DOWNLOAD_ROUNDED, "#64B5F6", import_ajo_group, outlined=True),
                    ft.Row([ft.TextButton(content=ft.Text("How does it work?", color=GOLD, size=14, weight=ft.FontWeight.BOLD), on_click=page_opener("Guide"))], alignment=ft.MainAxisAlignment.CENTER),
                ], spacing=12)]
                redraw()
                return

            is_admin = active_group.get("is_admin", True)
            if ajo_now["id"] != active_group["id"]:
                ajo_now.update(id=active_group["id"], all_owing=False)  # a long list opens with its first five
            ajo_now.update(name=active_group["name"], admin=is_admin, exists=True)
            paint_top_bar()

            planets = logic.ajo_planets(active_group)
            naira, fmt_money = money_of(active_group)
            live_front, live_card = lively.cards(active_group)

            def planet_of(name, size=28, **more):
                if name not in planets:  # somebody was added just now
                    planets.update(logic.ajo_planets(active_group))
                return planet_pic(planets.get(name, 0), size, **more)

            def sign_of(name):
                """The planet in a WhatsApp message."""
                return logic.AJO_SIGNS[planets[name]] if name in planets else "•"

            if not active_group.get("order"):
                members_col = ft.Column([], spacing=6)
                member_count_text = ft.Text("", color=GOLD, weight=ft.FontWeight.BOLD, size=13)
                plan_text = ft.Text("", color=SOFT_TEXT, size=12)

                def update_member_count():
                    n = len(active_group.get("members", []))
                    amt = active_group.get("contribution_amount") or 0
                    member_count_text.value = f"{n} member{'s' if n != 1 else ''}"
                    lines = []
                    if amt and n > 1:
                        lines.append(f"Each round pays out {naira(amt * n)}.")
                    try:
                        first = datetime.date.fromisoformat(active_group.get("pending_due_date") or "")
                    except ValueError:
                        first = None
                    if first and n > 1:
                        last = logic.ajo_round_dates(first, n, active_group.get("every") or "month")[-1]
                        lines.append(f"{n} rounds, from {first.day} {first.strftime('%b %Y')} to {last.day} {last.strftime('%b %Y')}.")
                    plan_text.value = " ".join(lines)
                    plan_text.visible = bool(lines)

                update_member_count()

                # Defined once, before the loop: a brand-new group has no members, so a
                # definition inside the loop never ran and adding the first name crashed.
                def make_remove_member(idx):
                    async def _rm(e):
                        if 0 <= idx < len(active_group.get("members", [])):
                            active_group["members"].pop(idx)
                            await save_ajo_groups(groups)
                        await refresh_ajo_ui()
                    return _rm

                def setup_member_row(i, m):
                    return ft.Row(
                        [ft.Container(ft.Text(str(i + 1), color=SOFT_TEXT, size=13, weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.RIGHT), width=20), planet_of(m, 32),
                         ft.Text(m, color="white", size=15, weight=ft.FontWeight.BOLD, expand=True, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)]
                        + ([ft.IconButton(icon=ft.Icons.ACCOUNT_BALANCE_ROUNDED, icon_color=MONEY_GREEN if logic.ajo_account(active_group, m) else SOFT_TEXT, icon_size=18, on_click=make_bank_window(m), tooltip="Bank account"),
                            ft.IconButton(icon=ft.Icons.CLOSE_ROUNDED, icon_color=MONEY_RED, icon_size=18, on_click=make_remove_member(i), tooltip="Remove")] if is_admin else []),
                        spacing=4 if is_admin else 10, vertical_alignment=ft.CrossAxisAlignment.CENTER)

                def make_bank_window(name):
                    async def _open(e):
                        await bank_window(active_group["id"], name)
                    return _open

                for i, m in enumerate(active_group.get("members", [])):
                    members_col.controls.append(setup_member_row(i, m))

                new_member_field = page_field(hint_text="Type a name, then tap +", capitalization=ft.TextCapitalization.WORDS, expand=True, disabled=not is_admin, max_length=30)
                new_member_field.on_change = with_length_warning(new_member_field, 30)

                async def add_member(e):
                    name = (new_member_field.value or "").strip()
                    if not name:
                        return
                    existing = active_group.setdefault("members", [])
                    # Same person holding a second "hand": label it so the draw and payment
                    # tracking can tell the two slots apart.
                    lower_existing = {m.lower() for m in existing}
                    if name.lower() in lower_existing:
                        n = 2
                        while f"{name} ({n})".lower() in lower_existing:
                            n += 1  # always a brand-new label, even after someone was removed
                        name = f"{name} ({n})"
                        show_dialog(ft.SnackBar(ft.Text(f"Added as \"{name}\" — a second hand for the same person.", color="white"), bgcolor=PURPLE_TEXT, duration=ft.Duration(seconds=3), behavior=ft.SnackBarBehavior.FLOATING, margin=SNACK_MARGIN))
                    existing.append(name)
                    await save_ajo_groups(groups)
                    new_member_field.value = ""
                    new_idx = len(active_group["members"]) - 1
                    members_col.controls.append(
                        setup_member_row(new_idx, name)
                    )
                    update_member_count()
                    redraw()
                    try:
                        await new_member_field.focus()  # ready for the next name
                    except Exception:
                        pass

                new_member_field.on_submit = add_member  # keyboard ✓ adds the name too

                contribution_field = page_field(
                    value=plain_number(active_group.get("contribution_amount")), hint_text=f"e.g. {countries.example(50_000)}",
                    keyboard_type=ft.KeyboardType.NUMBER, disabled=not is_admin, max_length=15)
                contribution_field.on_change = with_length_warning(contribution_field, 15)

                async def save_contribution(e):
                    try:
                        active_group["contribution_amount"] = to_number(contribution_field.value)
                        await save_ajo_groups(groups)
                        update_member_count()
                        redraw()
                    except (ValueError, TypeError):
                        pass

                contribution_field.on_blur = save_contribution

                existing_pending_date = None
                if active_group.get("pending_due_date"):
                    try:
                        existing_pending_date = datetime.date.fromisoformat(active_group["pending_due_date"])
                    except Exception:
                        existing_pending_date = None

                due_date_state = {"value": existing_pending_date}
                due_date_label = ft.Text(
                    existing_pending_date.strftime("%a %d %b %Y") if existing_pending_date else "Pick a date",
                    color="white", size=15, weight=ft.FontWeight.BOLD, expand=True)

                async def on_due_date_picked(e):
                    picked = e.control.value
                    if picked:
                        d = picked_to_date(picked)
                        due_date_state["value"] = d
                        due_date_label.value = d.strftime("%a %d %b %Y")
                        active_group["pending_due_date"] = d.isoformat()
                        await save_ajo_groups(groups)
                        update_member_count()
                        redraw()

                due_date_picker = ft.DatePicker(
                    first_date=datetime.datetime.now(),
                    last_date=datetime.datetime(datetime.date.today().year + 3, 12, 31),
                    current_date=datetime.datetime.now(),
                    on_change=on_due_date_picked,
                )
                due_date_btn = ft.Container(
                    ft.Row([ft.Icon(ft.Icons.EVENT_ROUNDED, color=GOLD, size=20), due_date_label], spacing=10),
                    on_click=(lambda e: show_dialog(due_date_picker)) if is_admin else None, ink=is_admin, border_radius=12,
                    bgcolor=ft.Colors.with_opacity(0.10, ft.Colors.WHITE), border=ft.Border.all(1, ft.Colors.with_opacity(0.28, ft.Colors.WHITE)),
                    padding=ft.Padding(left=14, right=14, top=13, bottom=13))

                every_row = ft.Row([], spacing=6)

                def paint_every():
                    now_every = active_group.get("every") or "month"

                    def choose(key):
                        async def go(e):
                            active_group["every"] = key
                            await save_ajo_groups(groups)
                            paint_every()
                            update_member_count()
                            redraw()
                        return go
                    every_row.controls = [ft.Container(
                        ft.Text(label, size=13, weight=ft.FontWeight.BOLD, color=INK if key == now_every else "white", text_align=ft.TextAlign.CENTER),
                        height=42, expand=True, border_radius=12, alignment=ft.Alignment(0, 0), on_click=choose(key) if is_admin else None, ink=is_admin,
                        bgcolor=GOLD if key == now_every else ft.Colors.with_opacity(0.10, ft.Colors.WHITE))
                        for key, label in (("week", "Every week"), ("2weeks", "Every 2 weeks"), ("month", "Every month"))]

                paint_every()

                def plan_rounds(first_due, count):
                    """What to save about the dates of the rounds, and the words to show for each one.
                    (round_months and due_day are kept for phones with an older version of the app.)"""
                    every = active_group.get("every") or "month"
                    dates = logic.ajo_round_dates(first_due, count, every)
                    plan = {"every": every, "round_dates": [d.isoformat() for d in dates],
                            "round_months": [f"{d.year}-{d.month:02d}" for d in dates], "due_day": first_due.day}
                    return plan, [logic.ajo_round_label(plan, i) for i in range(count)]

                async def manual_order_dialog(e):
                    members = list(active_group.get("members", []))
                    if len(members) < 2:
                        show_dialog(ft.SnackBar(ft.Text("Add at least 2 members first.", color="white"), bgcolor="#C62828", duration=ft.Duration(seconds=3), behavior=ft.SnackBarBehavior.FLOATING, margin=SNACK_MARGIN))
                        redraw()
                        return
                    try:
                        typed_contribution = to_number(contribution_field.value)
                    except (ValueError, TypeError):
                        typed_contribution = 0
                    if typed_contribution > 0:
                        active_group["contribution_amount"] = typed_contribution
                        await save_ajo_groups(groups)
                    if not active_group.get("contribution_amount", 0):
                        show_dialog(ft.SnackBar(ft.Text("Enter the contribution amount per person first.", color="white"), bgcolor="#C62828", duration=ft.Duration(seconds=3), behavior=ft.SnackBarBehavior.FLOATING, margin=SNACK_MARGIN))
                        redraw()
                        return
                    due_date = due_date_state.get("value")
                    if not due_date:
                        show_dialog(ft.SnackBar(ft.Text("Pick the first payment due date first.", color="white"), bgcolor="#C62828", duration=ft.Duration(seconds=3), behavior=ft.SnackBarBehavior.FLOATING, margin=SNACK_MARGIN))
                        redraw()
                        return

                    selected_order = []
                    remaining = list(members)
                    order_display = ft.Column([], spacing=4)
                    remaining_display = ft.Column([], spacing=4)
                    manual_error_text = ft.Text("", color="red", size=12)

                    def refresh_manual_lists():
                        order_display.controls = [
                            ft.Row([ft.Text(f"{i + 1}.", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD, size=14), planet_of(m, 24),
                                    ft.Text(m, color=PURPLE_TEXT, weight=ft.FontWeight.BOLD, size=14, expand=True)], spacing=8)
                            for i, m in enumerate(selected_order)
                        ]

                        def make_pick(name):
                            def _pick(e):
                                if name not in remaining:  # second tap before the list redrew
                                    return
                                selected_order.append(name)
                                remaining.remove(name)
                                refresh_manual_lists()
                                redraw()
                            return _pick

                        def make_undo(name):
                            def _undo(e):
                                if name not in selected_order:
                                    return
                                selected_order.remove(name)
                                remaining.append(name)
                                # back in its usual place, not at the bottom
                                remaining.sort(key=lambda m: members.index(m) if m in members else len(members))
                                refresh_manual_lists()
                                redraw()
                            return _undo

                        def make_delete_remaining(name):
                            def _ask(e):
                                if name not in remaining:
                                    return

                                async def _confirm(ev):
                                    page.pop_dialog()
                                    if name in remaining:
                                        remaining.remove(name)
                                    if name in members:
                                        members.remove(name)
                                    if name in active_group.get("members", []):
                                        active_group["members"].remove(name)
                                        await save_ajo_groups(groups)
                                    refresh_manual_lists()
                                    redraw()

                                show_dialog(ft.AlertDialog(
                                    modal=True, bgcolor="#FFFFFF",
                                    title=ft.Text(f"Remove {name}?", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                                    content=ft.Text(f"{name} will be taken out of this group, not just the order.", color=DARK_TEXT, size=13),
                                    actions=[
                                        ft.TextButton("Cancel", on_click=lambda ev: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT)),
                                        ft.ElevatedButton("Remove", on_click=_confirm, style=ft.ButtonStyle(bgcolor="#C62828", color="white")),
                                    ],
                                    actions_alignment=ft.MainAxisAlignment.END,
                                ))
                            return _ask

                        remaining_display.controls = [
                            ft.Row(
                                [
                                    ft.TextButton(content=ft.Row([ft.Icon(ft.Icons.ADD_ROUNDED, color="#2E8B57", size=18), planet_of(m, 24),
                                                                  ft.Text(m, color="#2E8B57", weight=ft.FontWeight.BOLD, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS, expand=True)], spacing=6),
                                                  on_click=make_pick(m), expand=True, style=ft.ButtonStyle(padding=ft.Padding(left=4, right=4, top=0, bottom=0))),
                                    ft.IconButton(icon=ft.Icons.CLOSE, icon_color="#C62828", icon_size=16, on_click=make_delete_remaining(m)),
                                ],
                            )
                            for m in remaining
                        ] + ([
                            ft.TextButton(content=ft.Text(f"Undo last: {selected_order[-1]}", color="#C62828", size=12), on_click=make_undo(selected_order[-1]))
                        ] if selected_order else [])

                    refresh_manual_lists()

                    async def confirm_manual_order(e):
                        if remaining or len(selected_order) < 2:
                            manual_error_text.value = "Tap every member above before confirming (at least 2 needed)."
                            redraw()
                            return
                        page.pop_dialog()
                        await reveal_manual_order(list(selected_order), due_date)

                    manual_dlg = ft.AlertDialog(scrollable=True, 
                        modal=True, bgcolor="#FFFFFF",
                        title=ft.Text("Set the order yourself", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                        content=ft.Container(
                            content=ft.Column(
                                [
                                    ft.Text("Tap members below in the order they should collect:", color=DARK_TEXT, size=12),
                                    ft.Text("Selected order:", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD, size=13),
                                    order_display,
                                    ft.Divider(height=1, color="#DDDDDD"),
                                    ft.Text("Remaining members:", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD, size=13),
                                    remaining_display,
                                    manual_error_text,
                                ],
                                spacing=8, scroll=ft.ScrollMode.AUTO, tight=True,
                            ),
                            width=280, height=380,
                        ),
                        actions=[
                            ft.TextButton("Cancel", on_click=lambda e: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT)),
                            ft.TextButton("Confirm order", on_click=confirm_manual_order, style=ft.ButtonStyle(color="#2E8B57")),
                        ],
                        actions_alignment=ft.MainAxisAlignment.END,
                    )
                    manual_dlg.content.content.controls.append(await draw_warm_up())
                    show_dialog(manual_dlg)

                async def draw_order(e):
                    members = list(active_group.get("members", []))
                    if len(members) < 2:
                        show_dialog(ft.SnackBar(ft.Text("Add at least 2 members first.", color="white"), bgcolor="#C62828", duration=ft.Duration(seconds=3), behavior=ft.SnackBarBehavior.FLOATING, margin=SNACK_MARGIN))
                        redraw()
                        return
                    try:
                        typed_contribution = to_number(contribution_field.value)
                    except (ValueError, TypeError):
                        typed_contribution = 0
                    if typed_contribution > 0:
                        active_group["contribution_amount"] = typed_contribution
                        await save_ajo_groups(groups)
                    if not active_group.get("contribution_amount", 0):
                        show_dialog(ft.SnackBar(ft.Text("Enter the contribution amount per person first.", color="white"), bgcolor="#C62828", duration=ft.Duration(seconds=3), behavior=ft.SnackBarBehavior.FLOATING, margin=SNACK_MARGIN))
                        redraw()
                        return
                    due_date = due_date_state.get("value")
                    if not due_date:
                        show_dialog(ft.SnackBar(ft.Text("Pick the first payment due date first.", color="white"), bgcolor="#C62828", duration=ft.Duration(seconds=3), behavior=ft.SnackBarBehavior.FLOATING, margin=SNACK_MARGIN))
                        redraw()
                        return

                    async def show_recording_reminder():
                        async def start_after_reminder(e):
                            page.pop_dialog()
                            await run_the_draw(due_date)

                        reminder_dlg = ft.AlertDialog(scrollable=True, 
                            modal=True, bgcolor="#FFFFFF",
                            title=ft.Text("Ready to draw?", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                            content=ft.Text(
                                "For a bias-free record you can share with the group, swipe down now and start your phone's built-in Screen Recorder before continuing.",
                                color=DARK_TEXT, size=13,
                            ),
                            actions=[
                                ft.TextButton("Cancel", on_click=lambda e: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT)),
                                ft.TextButton("I'm ready, start the draw", on_click=start_after_reminder, style=ft.ButtonStyle(color="#2E8B57")),
                            ],
                            actions_alignment=ft.MainAxisAlignment.END,
                        )
                        show_dialog(reminder_dlg)

                    review_rows_col = ft.Column([], spacing=2, scroll=ft.ScrollMode.AUTO, expand=True)  # fills the box and scrolls inside it

                    def review_height():
                        """As high as the list needs, as long as the phone has the room for it."""
                        return min((56 + 40 * len(members)) * max(1.0, min(1.4, draw_stage["letters"])), max(240.0, (page.height or 800) * 0.5))

                    review_box = ft.Container(
                        ft.Column([ft.Text("Check the list below for mistakes or missing names before drawing. Tap ✕ to remove someone.", color=DARK_TEXT, size=12), review_rows_col], spacing=8, tight=True),
                        width=280)

                    def build_review_rows():
                        def make_delete_from_review(name):
                            async def _delete(e):
                                if name in active_group.get("members", []):
                                    active_group["members"].remove(name)
                                    await save_ajo_groups(groups)
                                members[:] = list(active_group.get("members", []))
                                build_review_rows()
                                review_dlg.title = ft.Text(f"Review members ({len(members)})", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD)
                                redraw()
                            return _delete

                        review_rows_col.controls = [
                            ft.Row(
                                [
                                    ft.Text(f"{i + 1}.", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD, size=14), planet_of(m, 26),
                                    ft.Text(m, color=PURPLE_TEXT, weight=ft.FontWeight.BOLD, size=14, expand=True),
                                    ft.IconButton(icon=ft.Icons.CLOSE, icon_color="#C62828", icon_size=18, width=44, height=38, padding=0, on_click=make_delete_from_review(m), tooltip=f"Remove {m}"),
                                ],
                                spacing=8,
                            )
                            for i, m in enumerate(members)
                        ]
                        review_box.height = review_height()

                    build_review_rows()

                    async def proceed_to_reminder(e):
                        if len(members) < 2:
                            page.pop_dialog()
                            show_dialog(ft.SnackBar(ft.Text("Add at least 2 members first.", color="white"), bgcolor="#C62828", duration=ft.Duration(seconds=3), behavior=ft.SnackBarBehavior.FLOATING, margin=SNACK_MARGIN))
                            redraw()
                            return
                        page.pop_dialog()
                        if lively.mine(active_group):  # everybody can watch: when shall it begin?
                            lively.when_window(active_group)
                        else:
                            lively.ask_who_watches(active_group, show_recording_reminder)

                    review_dlg = ft.AlertDialog(scrollable=True, 
                        modal=True, bgcolor="#FFFFFF",
                        title=ft.Text(f"Review members ({len(members)})", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                        content=review_box,
                        actions=[
                            ft.TextButton("Go back and edit", on_click=lambda e: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT)),
                            ft.TextButton("Looks good, continue", on_click=proceed_to_reminder, style=ft.ButtonStyle(color="#2E8B57")),
                        ],
                        actions_alignment=ft.MainAxisAlignment.END,
                    )
                    review_box.content.controls.append(await draw_warm_up())
                    show_dialog(review_dlg)

                async def keep_order(order, plan):
                    active_group["order"] = order
                    active_group.update(plan)
                    active_group["current_round"] = 1
                    active_group["history"] = []
                    active_group.pop("pending_due_date", None)
                    active_group["payments"] = {}
                    active_group.pop("paid_ahead", None)
                    logic.ajo_forget_money(active_group)
                    logic.ajo_start_round(active_group)
                    await save_ajo_groups(groups)

                def every_pot(count):
                    return fmt_money((active_group.get("contribution_amount") or 0) * count, 0) if active_group.get("contribution_amount") else ""

                async def show_result(show, order, labels, shorts, when, again=None):
                    try:
                        await show.result(active_group.get("name", countries.circle()), when, order, labels, shorts, every_pot(len(order)),
                                          share=lambda e: share_ajo_order(active_group, when), again=again, done=close_draw_overlay)
                    except Exception as ex:  # the order is kept already: the Ajo page shows it
                        remember_problem("Result of the draw", ex)
                        await close_draw_overlay()

                async def run_the_draw(due_date, alone=False):
                    """The live draw (see draw_show.py). The order is kept as soon as it is known.
                    When the group is live, every member's phone shows the same draw at the same moment. alone: only this one."""
                    names = list(active_group.get("members", []))
                    plan, labels = plan_rounds(due_date, len(names))
                    shorts = [logic.ajo_round_label(plan, i, short=True) for i in range(len(names))]
                    when = datetime.datetime.now().strftime("%d %b %Y, %I:%M %p").lstrip("0").replace(", 0", ", ")
                    show, theirs = await draw_show(), logic.ajo_planets(active_group, names)
                    kinds, order, how = [theirs[m] for m in names], None, {}
                    if lively.mine(active_group) and not alone:
                        given = random.SystemRandom().sample(range(len(names)), len(names))  # drawn now, by the phone's own source of chance
                        together = await lively.hand_out(active_group, names, given, labels, shorts, kinds, every_pot(len(names)), when)
                        if together is None:
                            async def without_them(e):
                                page.pop_dialog()
                                await run_the_draw(due_date, alone=True)
                            show_dialog(ft.AlertDialog(
                                modal=True, bgcolor="#FFFFFF", title=ft.Text("No internet just now", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                                content=ft.Text("Your members can't watch the draw on their phones. They get the order as soon as you are online again.", color=DARK_TEXT, size=14),
                                actions=[ft.TextButton("Wait", on_click=lambda e: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT)),
                                         ft.ElevatedButton("Draw without them", on_click=without_them, style=ft.ButtonStyle(bgcolor="#8E24AA", color="white"))], actions_alignment=ft.MainAxisAlignment.END))
                            redraw()
                            return
                        order, how = [names[k] for k in given], dict(given=given, clock=lively.clock_of(together))
                        await keep_order(order, plan)
                    try:
                        drawn = await show.live(active_group.get("name", countries.circle()), f"Live draw, {when}", names, labels, shorts, kinds, every_pot(len(names)), **how)
                    except Exception as ex:
                        remember_problem("Draw", ex)
                        drawn = order or random.SystemRandom().sample(names, len(names))  # just as fair, without the show
                    if drawn is None:
                        return
                    if order is None:
                        order = drawn
                        await keep_order(order, plan)

                    async def again(e):
                        await run_the_draw(due_date)

                    await show_result(show, order, labels, shorts, f"Drawn live on {when}", again)

                async def reveal_manual_order(order, due_date):
                    plan, labels = plan_rounds(due_date, len(order))
                    shorts = [logic.ajo_round_label(plan, i, short=True) for i in range(len(order))]
                    await keep_order(order, plan)
                    show, theirs = await draw_show(), logic.ajo_planets(active_group, order)
                    try:
                        await show.agreed(active_group.get("name", countries.circle()), f"{len(order)} members", order, labels, shorts, [theirs[m] for m in order])
                    except Exception as ex:
                        remember_problem("Order", ex)
                    await show_result(show, order, labels, shorts, "Agreed on " + datetime.datetime.now().strftime("%d %b %Y").lstrip("0"))

                async def discard_setup(e):
                    async def do_discard(ev):
                        page.pop_dialog()
                        active_group["members"] = []
                        active_group["contribution_amount"] = 0
                        active_group.pop("pending_due_date", None)
                        await save_ajo_groups(groups)
                        await refresh_ajo_ui()

                    show_dialog(ft.AlertDialog(
                        modal=True, bgcolor="#FFFFFF",
                        title=ft.Text("Discard the setup?", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                        content=ft.Text("All members, the contribution amount and the due date you entered will be cleared.",
                                        color=DARK_TEXT, size=13),
                        actions=[
                            ft.TextButton("Cancel", on_click=lambda ev: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT)),
                            ft.ElevatedButton("Discard", on_click=do_discard, style=ft.ButtonStyle(bgcolor="#C62828", color="white")),
                        ],
                        actions_alignment=ft.MainAxisAlignment.END,
                    ))

                async def planned_draw():
                    """The time has come that was told to everybody."""
                    first = due_date_state.get("value")
                    if len(active_group.get("members") or []) < 2 or not active_group.get("contribution_amount") or not first:
                        snack("The draw needs at least 2 members, the amount and the first payment day.", color="#C62828", seconds=5)
                        return
                    await run_the_draw(first)
                lively.starter = (active_group["id"], planned_draw if is_admin else None)

                has_something_to_discard = bool(active_group.get("members")) or bool(active_group.get("contribution_amount"))

                discard = [ft.TextButton(content=ft.Text("Clear", color=MONEY_RED, size=13, weight=ft.FontWeight.BOLD), on_click=discard_setup)] \
                    if is_admin and has_something_to_discard else []
                if not is_admin:  # a member looks at the plan; there is nothing to fill in
                    each, first = active_group.get("contribution_amount") or 0, due_date_state["value"]
                    often = {"week": "every week", "2weeks": "every 2 weeks"}.get(active_group.get("every"), "every month")
                    facts = [(ft.Icons.PAYMENTS_ROUNDED, f"Each member pays {naira(each)} {often}." if each else "The admin has not set the amount yet."),
                             (ft.Icons.EVENT_ROUNDED, f"The first payment is on {first.strftime('%A')}, {first.day} {first.strftime('%B %Y')}." if first else "The first payment day is not set yet."),
                             *([(ft.Icons.EMOJI_EVENTS_ROUNDED, plan_text.value)] if plan_text.value else [])]
                    ajo_cards.controls = [
                        live_front, live_card,
                        panel([
                            ft.Row([ft.Text("Before the draw", color="white", weight=ft.FontWeight.BOLD, size=16, expand=True), member_count_text]),
                            *[ft.Row([ft.Icon(icon, color=GOLD, size=20), ft.Text(words, color="white", size=14, expand=True)], spacing=10) for icon, words in facts],
                            ft.Row([ft.Container(ft.Column([planet_of(m, 42), ft.Text(m, color="white", size=12, weight=ft.FontWeight.BOLD, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS, text_align=ft.TextAlign.CENTER)],
                                                           spacing=4, horizontal_alignment=ft.CrossAxisAlignment.CENTER), width=76) for m in active_group.get("members") or []],
                                   wrap=True, spacing=6, run_spacing=12, alignment=ft.MainAxisAlignment.CENTER),
                            ft.Text("The admin draws who collects when, or types in the order you agreed on.", color=SOFT_TEXT, size=12),
                            view_only_note(),
                        ], spacing=12),
                        delete_group_button(active_group),
                    ]
                    redraw()
                    return
                ajo_cards.controls = [
                    live_front,
                    panel([
                        ft.Row([ft.Text("Set up your group", color="white", weight=ft.FontWeight.BOLD, size=16, expand=True)] + discard),
                        field_with_caption(f"How much does each member pay? ({countries.CURRENCIES.get(active_group.get('currency'), ('', SIGN))[1]})", contribution_field),
                        field_with_caption("How often?", every_row),
                        field_with_caption("First payment day", due_date_btn),
                        plan_text,
                    ], spacing=14),
                    panel([
                        ft.Row([ft.Text("Members", color="white", weight=ft.FontWeight.BOLD, size=16, expand=True), member_count_text]),
                        members_col,
                        ft.Row([new_member_field, ft.IconButton(icon=ft.Icons.ADD_CIRCLE_ROUNDED, icon_color=MONEY_GREEN, icon_size=34, on_click=add_member, tooltip="Add this member")], spacing=4),
                    ], spacing=10),
                    *([live_card] if len(active_group.get("members") or []) > 1 else []),
                    panel([
                        ft.Text("Who collects first?", color="white", weight=ft.FontWeight.BOLD, size=16),
                        ft.Text("Let the app draw the names, and all members watch it on their own phones at the same moment. Or type the order that your group agreed on.", color=SOFT_TEXT, size=13),
                        wide_button("Draw the order live", ft.Icons.CASINO_ROUNDED, "#8E24AA", draw_order),
                        wide_button("Set the order myself", ft.Icons.EDIT_NOTE_ROUNDED, "#64B5F6", manual_order_dialog, outlined=True),
                    ], spacing=10),
                    delete_group_button(active_group),
                ]
                redraw()
                return

            gid = active_group["id"]
            collected_rounds, skipped_rounds = logic.ajo_rounds_over(active_group)

            def round_date(number):
                return logic.ajo_round_label(active_group, number - 1, short=True)

            def member_window(name):
                """A planet was tapped: who it is, when it is this member's turn, and what was paid."""
                def _open(e):
                    m, count = logic.ajo_member(active_group, name), len(active_group["order"])
                    label = logic.ajo_round_label(active_group, m["round"] - 1)
                    turn = {"now": (ft.Icons.EMOJI_EVENTS_ROUNDED, "#EF6C00", f"Collects {naira(m['amount'])} now, in round {m['round']} of {count}"),
                            "later": (ft.Icons.EVENT_ROUNDED, "#1E88E5", f"Collects {naira(m['amount'])} in round {m['round']} of {count}" + (f", {label}" if label else "")),
                            "collected": (ft.Icons.EMOJI_EVENTS_ROUNDED, "#2E8B57", f"Collected {naira(m['amount'])} in round {m['round']}" + (f", on {fmt_day(m['date'])}" if fmt_day(m["date"]) else "")),
                            "skipped": (ft.Icons.SKIP_NEXT_ROUNDED, "#EF6C00", f"Round {m['round']} was skipped: has not collected yet")}[m["state"]]
                    facts = [turn] if m["round"] else [(ft.Icons.PERSON_OFF_ROUNDED, "#888888", "Is not in the group any more")]
                    account = logic.ajo_account(active_group, name)
                    if account:
                        facts.append((ft.Icons.ACCOUNT_BALANCE_ROUNDED, "#00897B", logic.account_words(account)))
                    if m["now"] is not None:
                        day = logic.ajo_seen_in_money(active_group, active_group.get("current_round", 1)).get(name)
                        facts.append((ft.Icons.CHECK_CIRCLE_ROUNDED, "#2E8B57", "Has paid for this round" + (f", seen in Money on {fmt_day(day)}" if day else "")) if m["now"]
                                     else (ft.Icons.RADIO_BUTTON_UNCHECKED, "#888888", "Has not paid for this round yet"))
                    if m["of"] and m["paid"] == m["of"] and not m["late"]:
                        facts.append((ft.Icons.STAR_ROUNDED, "#EF6C00", "Always on time so far" if m["of"] > 1 else "On time so far"))
                    elif m["of"]:
                        facts.append((ft.Icons.HISTORY_ROUNDED, "#8E24AA", f"Paid {m['paid']} of {m['of']} earlier rounds" + (f", {m['late']} of them late" if m["late"] else "")))
                    if m["owes"]:
                        facts.append((ft.Icons.ERROR_ROUNDED, "#C62828", f"Owes {naira(m['owes'])} for round{'s' if len(m['owes_for']) > 1 else ''} {names_in_words([str(n) for n in m['owes_for']], 6)}"))

                    async def share(ev):
                        page.pop_dialog()
                        share_ajo_member(active_group, name)

                    async def remind(ev):
                        page.pop_dialog()
                        number, lines = active_group.get("current_round", 1), []
                        if m["now"] is False:
                            due_day = logic.ajo_due_date(active_group, number - 1)
                            lines.append(f"{naira(logic.ajo_each(active_group))} for round {number}, {active_group['order'][number - 1]} collects" + (f" (due {due_day.day} {due_day.strftime('%B')})" if due_day else ""))
                        lines += [f"{naira(o['amount'])} for round {o['round']}, to {o['collector']}" for o in logic.ajo_still_owing(active_group) if o["member"] == name]
                        there = logic.ajo_account(active_group, active_group["order"][number - 1]) if m["now"] is False else None
                        if there:
                            lines.append(f"Pay to: {logic.account_words(there)}")
                        await send_on_whatsapp(f"{sign_of(name)} Hello {name}, a reminder from the {countries.circle()} *{active_group['name']}*:\n" + "\n".join(f"• {x}" for x in lines).replace("\u2009", "") + "\n\nThank you.")

                    def rename(ev):
                        page.pop_dialog()
                        box, problem = dlg_field(value=name, max_length=30, capitalization=ft.TextCapitalization.WORDS, autofocus=True), ft.Text("", color="red", size=12)

                        async def save(ev2):
                            new = " ".join((box.value or "").split())
                            if new == name:
                                page.pop_dialog()
                                return
                            if not logic.ajo_rename(json.loads(json.dumps(active_group)), name, new):
                                problem.value = "Type a name." if not new else "Somebody in the group has this name already."
                                redraw()
                                return
                            page.pop_dialog()
                            await change_ajo_group(gid, lambda g: logic.ajo_rename(g, name, new), f"{name} is now {new}.")
                        show_dialog(ft.AlertDialog(
                            scrollable=True, modal=True, bgcolor="#FFFFFF", title=ft.Row([planet_of(name, 40), ft.Text("Change the name", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD, size=20, expand=True)], spacing=12),
                            content=ft.Container(ft.Column([ft.Text("Write it as the bank does, and money from this member ticks the name by itself.", color=DARK_TEXT, size=13), box, problem], spacing=8, tight=True), width=300),
                            actions=[ft.TextButton("Cancel", on_click=lambda ev2: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT)), ft.TextButton("Save", on_click=save, style=ft.ButtonStyle(color="#2E8B57"))]))
                        redraw()

                    def receipt(ev):
                        page.pop_dialog()
                        share_ajo_receipt(active_group, name, active_group.get("current_round", 1))
                    rows = [choice_row(ft.Icons.IOS_SHARE_ROUNDED, "#8E24AA", "Share this card", "", share)] if m["round"] else []
                    if m["now"] and (is_admin or (lively.of(active_group) or {}).get("me") == name):
                        rows.append(choice_row(ft.Icons.RECEIPT_LONG_ROUNDED, "#1E88E5", "Payment receipt", "To send as the proof" if is_admin else "The proof that you have paid", receipt))
                    if m["now"] is False or m["owes"]:
                        rows.append(choice_row(ft.Icons.SEND_ROUNDED, "#2E8B57", "Remind on WhatsApp", "", remind))
                    async def copy_number(ev):
                        page.pop_dialog()
                        await copy_account(account)

                    async def bank(ev):
                        page.pop_dialog()
                        await bank_window(gid, name)
                    if account:
                        rows.append(choice_row(ft.Icons.CONTENT_COPY_ROUNDED, "#00897B", "Copy the account number", account["number"], copy_number))
                    if is_admin and m["round"]:
                        rows.append(choice_row(ft.Icons.ACCOUNT_BALANCE_ROUNDED, "#00897B", "Change the bank account" if account else "Write down the bank account", "", bank))
                        rows.append(choice_row(ft.Icons.EDIT_ROUNDED, "#1E88E5", "Change the name", "", rename))
                    show_dialog(ft.AlertDialog(
                        scrollable=True, modal=True, bgcolor="#FFFFFF",
                        title=ft.Row([crowned_planet(planets.get(name, 0), 64) if m["state"] == "now" else planet_of(name, 64),
                                      ft.Text(name, color=PURPLE_TEXT, weight=ft.FontWeight.BOLD, size=22, expand=True, max_lines=3, overflow=ft.TextOverflow.ELLIPSIS)], spacing=14),
                        content=ft.Container(ft.Column([ft.Row([ft.Icon(i, color=c, size=20), ft.Text(t, color=DARK_TEXT, size=14, expand=True)], spacing=10) for i, c, t in facts]
                                                       + [ft.Container(height=2)] + rows, spacing=9, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH), width=300),
                        actions=[ft.TextButton("Close", on_click=lambda ev: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT))]))
                    redraw()
                return _open

            def planet_button(name, size, **more):
                """A planet with room for a finger around it."""
                return ft.Container(planet_of(name, size, **more), on_click=member_window(name), border_radius=12, padding=ft.Padding(left=7, right=7, top=8, bottom=8))

            def owes_for(items):
                """'round 1, to Joy' or 'rounds 1 and 3'."""
                if len(items) == 1:
                    return f"round {items[0]['round']}, to {items[0]['collector']}"
                return f"{len(items)} rounds" if len(items) > 4 else "rounds " + names_in_words([str(i["round"]) for i in items], 4)

            def owing_card():
                """Members who hadn't paid when somebody collected. The admin ticks them when they pay."""
                debtors = logic.ajo_debtors(active_group)
                if not debtors:
                    return None

                def paid_late(items):
                    async def _paid(e):
                        def change(group):
                            for item in items:
                                h = logic.ajo_round_over(group, item["round"])
                                if h and item["member"] in (h.get("unpaid") or []):
                                    h["unpaid"].remove(item["member"])
                                    h["amount"] = float(h.get("amount") or 0) + item["amount"]
                                    h.setdefault("paid_late", []).append({"member": item["member"], "date": datetime.date.today().isoformat()})
                                    if not h["unpaid"]:
                                        h.pop("unpaid")
                        rounds = names_in_words([str(i["round"]) for i in items], 9)
                        await change_ajo_group(gid, change, f"{items[0]['member']}'s payment for round{'s' if len(items) > 1 else ''} {rounds} is recorded.")
                    return _paid

                def ask_which(person):
                    """Somebody owes for more than one round: which of them were paid?"""
                    def pick(items):
                        async def go(e):
                            page.pop_dialog()
                            await paid_late(items)(e)
                        return go

                    def _ask(e):
                        rows = [choice_row(ft.Icons.CHECK_CIRCLE_ROUNDED, "#2E8B57", f"All of it, {naira(person['amount'])}", names_in_words([f"round {i['round']}" for i in person["rounds"]], 9), pick(person["rounds"]))]
                        rows += [choice_row(ft.Icons.PAYMENTS_ROUNDED, "#1E88E5", f"Round {i['round']}, {naira(i['amount'])}", f"To {i['collector']}", pick([i])) for i in person["rounds"]]
                        show_dialog(ft.AlertDialog(
                            scrollable=True, modal=True, bgcolor="#FFFFFF", title=ft.Text(f"What did {person['member']} pay?", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                            content=ft.Container(ft.Column(rows, spacing=8, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH), width=300),
                            actions=[ft.TextButton("Cancel", on_click=lambda ev: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT))]))
                        redraw()
                    return _ask

                total = sum(p["amount"] for p in debtors)
                rows = [ft.Row([ft.Text("Still owing from earlier rounds", color=MONEY_RED, weight=ft.FontWeight.BOLD, size=15, expand=True), ft.Text(naira(total), color=MONEY_RED, weight=ft.FontWeight.BOLD, size=15)])]
                shown = debtors if len(debtors) <= 6 or ajo_now["all_owing"] else debtors[:5]
                for person in shown:
                    items = person["rounds"]
                    about = owes_for(items)
                    rows.append(ft.Row(
                        [planet_button(person["member"], 30),
                         ft.Column([ft.Text(person["member"], color="white", size=14, weight=ft.FontWeight.BOLD, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                                    ft.Text(f"{naira(person['amount'])}  ·  {about}", color="#DDDDDD", size=12, max_lines=3, overflow=ft.TextOverflow.ELLIPSIS)], spacing=0, tight=True, expand=True)]
                        + ([ft.OutlinedButton(content=ft.Text("Has paid", color=MONEY_GREEN, weight=ft.FontWeight.BOLD, size=12), on_click=paid_late(items) if len(items) == 1 else ask_which(person),
                                              style=ft.ButtonStyle(side=ft.BorderSide(1, MONEY_GREEN), padding=ft.Padding(left=12, right=12, top=0, bottom=0)))] if is_admin else []),
                        spacing=3, vertical_alignment=ft.CrossAxisAlignment.CENTER))
                if len(shown) < len(debtors):
                    async def show_all(e):
                        ajo_now["all_owing"] = True
                        await refresh_ajo_ui()
                    rows.append(ft.TextButton(content=ft.Text(f"Show all {len(debtors)}", color=GOLD, weight=ft.FontWeight.BOLD, size=13), on_click=show_all))
                return panel(rows, spacing=3)

            def round_window(h):
                """A round that is over was tapped: the admin can still correct it."""
                number, who, was_skipped = h.get("round"), h.get("collector", ""), logic.ajo_skipped(h, logic.ajo_each(active_group))
                unpaid = h.get("unpaid") or []

                def do(change, say):
                    async def go(e):
                        page.pop_dialog()
                        await change_ajo_group(gid, change, say)
                    return go

                def say_so(skipped):
                    def change(group):
                        entry = logic.ajo_round_over(group, number)
                        if entry is None:
                            return False
                        entry["skipped"] = skipped
                    return change

                def _open(e):
                    rows = []
                    if was_skipped:
                        rows.append(choice_row(ft.Icons.UPDATE_ROUNDED, "#1E88E5", f"{who} collects later", "Gets a new round after everybody else. All other dates stay.",
                                               do(lambda g: logic.ajo_collect_later(g, number), f"{who} collects after everybody else now.")))
                        rows.append(choice_row(ft.Icons.EMOJI_EVENTS_ROUNDED, "#2E8B57", f"{who} did collect", f"{names_in_words(unpaid)} then still owe{'s' if len(unpaid) == 1 else ''} for this round." if unpaid else "",
                                               do(say_so(False), f"Round {number} counts as collected.")))
                    else:
                        if len(unpaid) > 1:
                            def all_paid_now(group):
                                entry = logic.ajo_round_over(group, number)
                                late = entry.pop("unpaid", []) if entry else []
                                if not late:
                                    return False
                                entry["amount"] = float(entry.get("amount") or 0) + logic.ajo_each(group) * len(late)
                                entry.setdefault("paid_late", []).extend({"member": m, "date": datetime.date.today().isoformat()} for m in late)
                            rows.append(choice_row(ft.Icons.CHECK_CIRCLE_ROUNDED, "#2E8B57", "Everybody has paid now", f"Takes all {len(unpaid)} off the “Still owing” list.", do(all_paid_now, f"Everybody has paid for round {number}.")))
                        rows.append(choice_row(ft.Icons.SKIP_NEXT_ROUNDED, "#EF6C00", "This round was skipped", f"{who} did not collect. Nobody owes for it, and {who} can collect later.",
                                               do(say_so(True), f"Round {number} counts as skipped.")))
                    if number == active_group.get("current_round", 1) - 1:
                        rows.append(choice_row(ft.Icons.UNDO_ROUNDED, "#8E24AA", "Go back to this round", "Opens it again, with the same payments.", do(logic.ajo_reopen, f"Round {number} is open again.")))
                    if was_skipped and len(active_group["order"]) > 2:
                        rows.append(choice_row(ft.Icons.PERSON_REMOVE_ROUNDED, "#C62828", f"{who} leaves the group", "The others go on without this member.",
                                               do(lambda g: logic.ajo_member_leaves(g, number), f"{who} is out of the group.")))
                    when = fmt_day(h.get("date"))
                    about = f"Skipped{' on ' + when if when else ''}. Nobody owes for this round." if was_skipped else f"{who} collected {naira(h.get('amount'))}{' on ' + when if when else ''}."
                    if unpaid and not was_skipped:
                        about += f" {names_in_words(unpaid)} still owe{'s' if len(unpaid) == 1 else ''}."
                    show_dialog(ft.AlertDialog(
                        scrollable=True, modal=True, bgcolor="#FFFFFF",
                        title=ft.Row([planet_of(who, 40), ft.Text(f"Round {number}: {who}", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD, size=19, expand=True, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS)], spacing=12),
                        content=ft.Container(ft.Column([ft.Text(about, color=DARK_TEXT, size=13), *rows], spacing=8, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH), width=300),
                        actions=[ft.TextButton("Close", on_click=lambda ev: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT))]))
                    redraw()
                return _open

            def over_row(h, about, tail, faded=False):
                return ft.Container(
                    ft.Row([planet_button(h.get("collector", ""), 32, opacity=0.6 if faded else 1),
                            ft.Column([ft.Text(h.get("collector", ""), color="white", size=14, weight=ft.FontWeight.BOLD, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS), ft.Text(about, color=SOFT_TEXT, size=12)],
                                      spacing=0, tight=True, expand=True), tail], spacing=3, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    on_click=round_window(h) if is_admin else member_window(h.get("collector", "")), ink=True, border_radius=10, padding=ft.Padding(left=0, right=2, top=0, bottom=0))

            def round_words(h):
                return ", ".join(x for x in (f"Round {h.get('round')}", round_date(h.get("round") or 1)) if x)

            def collected_card():
                """Who has had their turn, and how much they got."""
                rows = [over_row(h, round_words(h) + (f"  ·  {len(h['unpaid'])} still owe{'s' if len(h['unpaid']) == 1 else ''}" if h.get("unpaid") else ""), ft.Text(naira(h.get("amount")), color=GOLD, size=14, weight=ft.FontWeight.BOLD))
                        for h in collected_rounds]
                head = [ft.Text(f"Already collected ({len(rows)})", color="white", weight=ft.FontWeight.BOLD, size=15)]
                if rows and is_admin:
                    head.append(ft.Text("Tap a name to correct something.", color=SOFT_TEXT, size=12))
                return panel(head + (rows or [ft.Text("No one has collected yet.", color=SOFT_TEXT, size=13)]), spacing=6)

            def skipped_card():
                """Whose round went by without them: nobody owes for it, and they can collect later."""
                if not skipped_rounds:
                    return None

                def later_button(h):
                    number, who = h.get("round"), h.get("collector", "")

                    async def later(e):
                        await change_ajo_group(gid, lambda g: logic.ajo_collect_later(g, number), f"{who} collects after everybody else now.")
                    return ft.OutlinedButton(content=ft.Text("Collect later", color="#64B5F6", weight=ft.FontWeight.BOLD, size=12), on_click=later,
                                             style=ft.ButtonStyle(side=ft.BorderSide(1, "#64B5F6"), padding=ft.Padding(left=12, right=12, top=0, bottom=0)))
                return panel([ft.Text(f"Skipped ({len(skipped_rounds)})", color="#FFB74D", weight=ft.FontWeight.BOLD, size=15),
                              ft.Text("They have not collected, and nobody owes for these rounds.", color=SOFT_TEXT, size=12)]
                             + [over_row(h, round_words(h), later_button(h) if is_admin else ft.Container(), faded=True) for h in skipped_rounds], spacing=6)

            # Group has an order set — show round tracker
            order = active_group["order"]
            current_round = active_group.get("current_round", 1)
            contribution = active_group.get("contribution_amount", 0)

            if current_round > len(order):
                async def save_history(e):
                    logic.ajo_new_cycle(active_group)
                    await save_ajo_groups(groups)
                    await refresh_ajo_ui()

                async def skipped_collect_now(e):
                    """Everybody whose round was skipped gets one now, one after the other."""
                    def change(group):
                        done = 0
                        while logic.ajo_rounds_over(group)[1] and logic.ajo_collect_later(group, logic.ajo_rounds_over(group)[1][0]["round"]):
                            done += 1
                        return done > 0
                    await change_ajo_group(gid, change, f"The group goes on: {skipped_rounds[0].get('collector', '')} collects next.")

                left_out = names_in_words([h.get("collector", "") for h in skipped_rounds], 4) if skipped_rounds else ""
                ajo_cards.controls = [
                    panel([
                        ft.Row([crown_pic(66)], alignment=ft.MainAxisAlignment.CENTER),
                        ft.Text("All rounds are over" if left_out else f"This {countries.circle()} cycle is complete!", color=GOLD, weight=ft.FontWeight.W_800, size=21, text_align=ft.TextAlign.CENTER),
                        ft.Text(f"{left_out} {'was' if len(skipped_rounds) == 1 else 'were'} skipped and {'has' if len(skipped_rounds) == 1 else 'have'} not collected." if left_out
                                else collected_words(len(order), len(order)) + ".", color="white", size=14, text_align=ft.TextAlign.CENTER),
                        ft.Row([planet_of(m, 26) for m in order], spacing=4, run_spacing=4, wrap=True, alignment=ft.MainAxisAlignment.CENTER),
                    ] + ([wide_button("Let them collect now" if len(skipped_rounds) > 1 else f"Let {left_out} collect now", ft.Icons.UPDATE_ROUNDED, "#1E88E5", skipped_collect_now)] if left_out and is_admin else [])
                      + ([
                        wide_button("Save it and start a new cycle", ft.Icons.REPLAY_ROUNDED, "#8E24AA", save_history),
                        ft.Text("The finished cycle moves to Past cycles, where you can use the same arrangement again.", color=SOFT_TEXT, size=12,
                                text_align=ft.TextAlign.CENTER)] if is_admin else [])
                      + [wide_button("Share picture", ft.Icons.IOS_SHARE_ROUNDED, "#2E8B57", lambda e: share_ajo_finish(active_group))], spacing=10),
                    live_card,
                    *[c for c in (owing_card(), skipped_card()) if c],
                    collected_card(),
                    delete_group_button(active_group),
                ]
                redraw()
                return

            collector = order[current_round - 1]
            payments = active_group.setdefault("payments", {}).setdefault(str(current_round), {m: False for m in order if m != collector})

            round_months = active_group.get("round_months", [])

            async def edit_order_dialog(e):
                # Once somebody has paid for this round, it stays with the member who collects it.
                fixed = current_round if paid_count > 0 else current_round - 1
                already_collected = list(order[:fixed])
                pending = list(order[fixed:])
                if current_round == len(order):
                    snack("This is the last round: there is nothing left to change.", seconds=4)
                    return
                edit_error_text = ft.Text("", color="red", size=12)
                edit_list_col = ft.Column([], spacing=6)

                def build_edit_list():
                    rows = []
                    for i, name in enumerate(pending):
                        def make_move_up(idx):
                            def _up(e):
                                if idx > 0:
                                    pending[idx - 1], pending[idx] = pending[idx], pending[idx - 1]
                                    build_edit_list()
                                    redraw()
                            return _up

                        def make_move_down(idx):
                            def _down(e):
                                if idx < len(pending) - 1:
                                    pending[idx + 1], pending[idx] = pending[idx], pending[idx + 1]
                                    build_edit_list()
                                    redraw()
                            return _down

                        def make_delete(idx):
                            def _del(e):
                                if len(already_collected) + len(pending) <= 2 or len(pending) <= 1 and fixed < current_round:
                                    edit_error_text.value = "The group needs at least two members, and somebody to collect this round."
                                    redraw()
                                    return
                                pending.pop(idx)
                                edit_error_text.value = ""
                                build_edit_list()
                                redraw()
                            return _del

                        rows.append(
                            ft.Row(
                                [
                                    planet_of(name, 24),
                                    ft.Text(f"{fixed + 1 + i}. {name}", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD, size=13, expand=True, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS),
                                    ft.Row(
                                        [
                                            ft.IconButton(icon=ft.Icons.ARROW_UPWARD_ROUNDED, icon_size=16, icon_color=PURPLE_TEXT, on_click=make_move_up(i), disabled=(i == 0)),
                                            ft.IconButton(icon=ft.Icons.ARROW_DOWNWARD_ROUNDED, icon_size=16, icon_color=PURPLE_TEXT, on_click=make_move_down(i), disabled=(i == len(pending) - 1)),
                                            ft.IconButton(icon=ft.Icons.DELETE_OUTLINE_ROUNDED, icon_size=16, icon_color="#C62828", on_click=make_delete(i)),
                                        ],
                                        spacing=0, tight=True,
                                    ),
                                ],
                                spacing=6,
                            )
                        )
                    edit_list_col.controls = rows

                build_edit_list()

                async def save_edit_order(e):
                    before = json.dumps(active_group)
                    deleted_members = set(order[fixed:]) - set(pending)

                    new_full_order = already_collected + pending
                    # The dates belong to the rounds, not to the people, so they stay; the list only gets
                    # shorter when somebody is removed.
                    count = len(new_full_order)
                    new_round_months = list(round_months[:count])
                    while len(new_round_months) < count:  # a group without saved dates: carry on from this month
                        last = new_round_months[-1] if new_round_months else None
                        y, m = (int(x) for x in last.split("-")) if last else prev_month(datetime.date.today().year, datetime.date.today().month)
                        new_round_months.append(f"{y + m // 12}-{m % 12 + 1:02d}")
                    if active_group.get("round_dates"):
                        active_group["round_dates"] = active_group["round_dates"][:count]

                    for deleted_name in deleted_members:
                        for round_key in list(active_group.get("payments", {}).keys()):
                            active_group["payments"][round_key].pop(deleted_name, None)
                        (active_group.get("paid_ahead") or {}).pop(deleted_name, None)

                    active_group["order"] = new_full_order
                    active_group["round_months"] = new_round_months
                    # Everyone except this round's collector pays — including members who already
                    # collected in earlier rounds. Keep any "paid" ticks already made this round.
                    old_round_pay = active_group.get("payments", {}).get(str(current_round), {})
                    active_group.setdefault("payments", {})[str(current_round)] = {
                        m: bool(old_round_pay.get(m, False)) for m in new_full_order if m != new_full_order[current_round - 1]}
                    await save_ajo_groups(groups)
                    page.pop_dialog()
                    await refresh_ajo_ui()
                    if new_full_order != order:
                        offer_group_undo("The order is changed.", gid, before, group_fingerprint(active_group))

                edit_dlg = ft.AlertDialog(scrollable=True, 
                    modal=True, bgcolor="#FFFFFF",
                    title=ft.Text("Edit order", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                    content=ft.Container(
                        content=ft.Column(
                            [
                                ft.Text((f"Round {current_round} stays with {collector}: members have paid for it. You can move or remove the ones who come after." if fixed == current_round
                                         else "Move or remove members, from this round on.") + " The dates stay with the rounds.", color=DARK_TEXT, size=12),
                                edit_list_col,
                                edit_error_text,
                            ],
                            spacing=8, scroll=ft.ScrollMode.AUTO, tight=True,
                        ),
                        width=290, height=350,
                    ),
                    actions=[
                        ft.TextButton("Cancel", on_click=lambda e: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT)),
                        ft.TextButton("Save changes", on_click=save_edit_order, style=ft.ButtonStyle(color="#2E8B57")),
                    ],
                    actions_alignment=ft.MainAxisAlignment.END,
                )
                show_dialog(edit_dlg)

            due = logic.ajo_due_date(active_group, current_round - 1)
            days_left = (due - datetime.date.today()).days if due else None

            def make_toggle_paid(member):
                async def _toggle(e):
                    if not is_admin:
                        return
                    payments[member] = not payments.get(member, False)
                    await save_ajo_groups(groups)
                    await refresh_ajo_ui()
                return _toggle

            out_of_turn = {h.get("round") for h in skipped_rounds}
            in_money = logic.ajo_seen_in_money(active_group, current_round)

            def member_row(m, paid):
                idx = order.index(m)
                when = logic.ajo_round_label(active_group, idx, short=True)
                state = "Collects " + when if idx >= current_round else ("Was skipped" if idx + 1 in out_of_turn else "Collected " + when)
                if paid and m in in_money:
                    day = fmt_day(in_money[m])[:-5]
                    state = f"Paid {day}, seen in Money"
                return ft.Container(
                    ft.Row([ft.Icon(ft.Icons.CHECK_CIRCLE_ROUNDED if paid else ft.Icons.RADIO_BUTTON_UNCHECKED, color=MONEY_GREEN if paid else "#DDDDDD", size=26), planet_button(m, 30),
                            ft.Column([ft.Text(m, color="white", size=15, weight=ft.FontWeight.BOLD, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)]
                                      + ([ft.Text(state, color=SOFT_TEXT, size=12)] if when or idx + 1 in out_of_turn or m in in_money else []), spacing=0, tight=True, expand=True)],
                           spacing=3, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    on_click=make_toggle_paid(m) if is_admin else member_window(m), ink=True, border_radius=10,
                    padding=ft.Padding(left=2, right=2, top=0, bottom=0))

            unpaid_rows = [member_row(m, False) for m in order if m != collector and not payments.get(m)]
            paid_rows = [member_row(m, True) for m in order if m != collector and payments.get(m)]

            paid_count = sum(1 for v in payments.values() if v)
            total_pot = contribution * (1 + paid_count)

            async def advance_round(e):
                """Is the round over? One question: has the member collected? Then the show, and the next round."""
                missing = [m for m in order if m != collector and not payments.get(m)]
                paid = [m for m in order if m != collector and payments.get(m)]
                pot = naira(contribution * len(order))

                def answer(**how):
                    async def go(ev):
                        page.pop_dialog()
                        await close_round(**how)
                    return go

                if missing:
                    who = names_in_words(missing, 3, "members")
                    say = "Nobody has paid for this round yet." if not paid else f"{len(paid)} of {len(paid) + len(missing)} have paid. {who} {'has' if len(missing) == 1 else 'have'} not."
                    rows = [choice_row(ft.Icons.EMOJI_EVENTS_ROUNDED, "#2E8B57", "Yes, and everyone has paid", f"{collector} got {pot}.", answer(all_paid=True)),
                            choice_row(ft.Icons.HOURGLASS_BOTTOM_ROUNDED, "#EF6C00", f"Yes, but {'one still owes' if len(missing) == 1 else str(len(missing)) + ' still owe'}",
                                       f"{who if len(missing) < 4 else 'They'} stay{'s' if len(missing) == 1 else ''} on the “Still owing” list until {'the' if len(missing) == 1 else 'their'} money comes.", answer()),
                            choice_row(ft.Icons.SKIP_NEXT_ROUNDED, "#1E88E5", "No, skip this round", f"Nobody owes for it, and {collector} can collect later."
                                       + (f" What {names_in_words(paid)} paid counts for that." if paid else ""), answer(skipped=True))]
                else:
                    say = f"Everyone has paid. Give {collector} the {pot}, then go on."
                    rows = []
                show_dialog(ft.AlertDialog(
                    scrollable=True, modal=True, bgcolor="#FFFFFF",
                    title=ft.Row([planet_of(collector, 44), ft.Text(f"Has {collector} collected?", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD, size=20, expand=True, max_lines=3, overflow=ft.TextOverflow.ELLIPSIS)], spacing=12),
                    content=ft.Container(ft.Column([ft.Text(say, color=DARK_TEXT, size=14), *rows, await draw_warm_up()], spacing=9, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH), width=300),
                    content_padding=ft.Padding(left=24, right=24, top=16, bottom=2 if rows else 18),
                    actions=[ft.TextButton("Not yet", on_click=lambda ev: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT))]
                    + ([] if missing else [ft.ElevatedButton(f"Yes, {'next round' if current_round < len(order) else 'finish'}", on_click=answer(), style=ft.ButtonStyle(bgcolor="#2E8B57", color="white"))]),
                    actions_alignment=ft.MainAxisAlignment.END,
                ))
                redraw()

            async def close_round(skipped=False, all_paid=False):
                """Writes down what happened, starts the next round, and then shows it."""
                groups_now = await load_ajo_groups()
                group = next((g for g in groups_now if g["id"] == gid), None)
                if group is None or group.get("current_round", 1) != current_round or group.get("order") != order:
                    return  # a second tap: this round was closed already
                before = json.dumps(group)
                entry = logic.ajo_close_round(group, datetime.date.today(), skipped, all_paid)
                if not await save_ajo_groups(groups_now):
                    return  # (the phone could not read its own list just now: a message says so)
                say = f"{collector} is skipped." if skipped else f"{collector} has collected."
                if group["current_round"] <= len(order):
                    say += f" Next: {order[current_round]}."
                draw_stage["after"] = lambda: offer_group_undo(say, gid, before, group_fingerprint(group))
                await show_round_over(group, entry)

            async def everyone_has_paid(e):
                def change(group):
                    if group.get("current_round", 1) != current_round:
                        return False
                    ticks = group.setdefault("payments", {}).setdefault(str(current_round), {})
                    ticks.update({m: True for m in order if m != collector})
                await change_ajo_group(gid, change, "Everyone is marked as paid.")

            async def remind_on_whatsapp(e):
                """One message for the group chat: who still has to pay, how much, and by when."""
                missing = [m for m in order if m != collector and not payments.get(m)]
                lines = [f"*{active_group['name']}*, round {current_round} of {len(order)}", f"👑 {collector} collects {fmt_money(contribution * len(order), 0)}."]
                account = logic.ajo_account(active_group, collector)
                if account:
                    lines.append(f"🏦 Pay to: {logic.account_words(account)}")
                if due:
                    day = f"{due.strftime('%A')} {due.day} {due.strftime('%B')}"
                    lines.append(f"Payment was due on {day}." if days_left < 0 else ("Payment is due today." if days_left == 0 else f"Payment is due on {day} ({days_left} day{'s' if days_left != 1 else ''} left)."))
                lines += ["", f"Yet to pay {fmt_money(contribution, 0)}{' each' if len(missing) > 1 else ''}:"] + [f"{sign_of(m)} {m}" for m in missing]
                late = logic.ajo_debtors(active_group)
                if late:
                    lines += ["", "Still owing from earlier rounds:"] + [f"{sign_of(p['member'])} {p['member']}: {fmt_money(p['amount'], 0)} ({owes_for(p['rounds'])})" for p in late]
                lines += ["", "Please pay on time so everybody collects in full. Thank you."]
                await send_on_whatsapp("\n".join(lines))

            n_pay = len(order) - 1
            pot_text = naira(contribution * len(order))
            hero = [
                ft.Row([ft.Text(f"Round {current_round} of {len(order)}", color=SOFT_TEXT, size=13, expand=True),
                        ft.Text(logic.ajo_round_label(active_group, current_round - 1), color=GOLD, size=13, weight=ft.FontWeight.BOLD)]),
                ft.Row([ft.Container(crowned_planet(planets.get(collector, 0), 60), on_click=member_window(collector)),
                        ft.Column([ft.Text(f"{collector} collects", color=GOLD, weight=ft.FontWeight.BOLD, size=17, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS),
                                   ft.Text(pot_text, color="white", weight=ft.FontWeight.W_800, size=fit_size(pot_text, (page.width or 400) - 2 * side_pad["v"] - 104, 35), max_lines=1)], spacing=0, tight=True, expand=True)],
                       spacing=14, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                *[b for b in ([] if lively.asks_to_pay(active_group) else [pay_block(active_group, collector, is_admin)]) if b],
                ui_progress_bar(paid_count / n_pay * 100.0 if n_pay else 0, "#AB47BC"),
                ft.Row([ft.Text(f"{paid_count} of {n_pay} have paid", color="white", size=13, weight=ft.FontWeight.BOLD, expand=True),
                        ft.Text(f"{naira(total_pot)} in so far", color=SOFT_TEXT, size=13)]),
            ]
            if due:
                tone = MONEY_RED if days_left <= 0 else ("#FFB74D" if days_left <= 7 else MONEY_GREEN)
                span = {"week": 7, "2weeks": 14}.get(active_group.get("every"), 30)
                gone = 1 - max(0.0, min(1.0, days_left / span))
                hero += [
                    ft.Container(height=2),
                    ft.Row([ft.Icon(ft.Icons.ALARM_ROUNDED if days_left >= 0 else ft.Icons.WARNING_ROUNDED, color=tone, size=18),
                            ft.Text(due_phrase(days_left), color=tone, size=15, weight=ft.FontWeight.W_800, expand=True),
                            ft.Text(f"{due.strftime('%a')} {due.day} {due.strftime('%b %Y')}", color="white", size=13, weight=ft.FontWeight.BOLD)], spacing=6),
                    # green is far away, red is close; the white mark is today
                    ft.Stack([
                        ft.Container(height=10, border_radius=5, left=0, right=0, top=4,
                                     gradient=ft.LinearGradient(begin=ft.Alignment(-1, 0), end=ft.Alignment(1, 0), colors=["#2E8B57", "#FFD700", "#C62828"])),
                        ft.Container(ft.Row([ft.Container(expand=int(gone * 1000) + 1, height=18), ft.Container(width=8, height=18, border_radius=4, bgcolor="white"),
                                             ft.Container(expand=int((1 - gone) * 1000) + 1, height=18)], spacing=0), left=0, right=0, top=0)], height=18),
                ]
            if current_round < len(order):  # who comes after this one: a row of planets that slides
                hero += [
                    ft.Divider(height=1, color=ft.Colors.with_opacity(0.18, ft.Colors.WHITE)),
                    ft.Row([ft.Text("Who comes next", color=SOFT_TEXT, size=12, expand=True), ft.Text("Tap a planet", color=SOFT_TEXT, size=11, italic=True)]),
                    ft.Row([ft.Container(ft.Column([planet_of(m, 38),
                                                    ft.Text(m, color="white", size=11, weight=ft.FontWeight.BOLD, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS, text_align=ft.TextAlign.CENTER, width=64),
                                                    ft.Text(logic.ajo_round_label(active_group, current_round + k, short=True), color=GOLD if k == 0 else SOFT_TEXT, size=10, max_lines=1)],
                                                   spacing=2, tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER), width=66, on_click=member_window(m), ink=True, border_radius=12)
                            for k, m in enumerate(order[current_round:])], spacing=2, scroll=ft.ScrollMode.HIDDEN),
                ]
            everyone_paid = not unpaid_rows
            tick_all = [ft.TextButton(content=ft.Text("All have paid", color=MONEY_GREEN, weight=ft.FontWeight.BOLD, size=13), on_click=everyone_has_paid,
                                      style=ft.ButtonStyle(padding=ft.Padding(left=8, right=8, top=0, bottom=0)))] if is_admin and len(unpaid_rows) > 1 else []
            ajo_cards.controls = [
                live_front,
                panel(([view_only_note()] if not is_admin else []) + hero, spacing=8),
                panel([
                    ft.Row([ft.Text("Everyone has paid!" if everyone_paid else f"Yet to pay ({len(unpaid_rows)})", color=MONEY_GREEN if everyone_paid else MONEY_RED, weight=ft.FontWeight.BOLD, size=15, expand=True)] + tick_all),
                    *([ft.Text("Tap a name when the money comes in." + ("" if active_group.get("by_money") else " A payment in Money with the same name and amount ticks it for you."), color=SOFT_TEXT, size=12)] if is_admin and not everyone_paid else []),
                    *unpaid_rows,
                    *([wide_button("Remind them on WhatsApp", ft.Icons.SEND_ROUNDED, "#2E8B57", remind_on_whatsapp)] if not everyone_paid else []),
                ], spacing=4 if unpaid_rows else 8),
                *([panel([ft.Text(f"Paid ({len(paid_rows)})", color=MONEY_GREEN, weight=ft.FontWeight.BOLD, size=15)] + paid_rows, spacing=4)] if paid_rows else []),
                *([wide_button("Advance to the next round" if current_round < len(order) else "Finish the last round", ft.Icons.SKIP_NEXT_ROUNDED,
                               "#2E8B57" if everyone_paid else "#81C784", advance_round, outlined=not everyone_paid)] if is_admin else []),
                ft.Row([wide_button("Share picture", ft.Icons.IOS_SHARE_ROUNDED, "#8E24AA", lambda e: share_ajo_round(active_group), expand=True)]
                       + ([wide_button("Edit order", ft.Icons.SWAP_VERT_ROUNDED, "#1E88E5", edit_order_dialog, expand=True)] if is_admin else []), spacing=10),
                *[c for c in (owing_card(),) if c],
                live_card,
                *[c for c in (skipped_card(),) if c],
                collected_card(),
                delete_group_button(active_group),
            ]
            redraw()

        async def import_ajo_group(e):
            """The phone's own list of files. (Easier: tap the file in WhatsApp, see take_waiting_file.)"""
            result = await picker_pick_files(dialog_title="Open a group file", file_type=ft.FilePickerFileType.ANY, allow_multiple=False, with_data=True)
            files = getattr(result, "files", result)
            if not files:
                return
            if not getattr(files[0], "bytes", None):
                snack("Could not read that file.", color="#C62828")
                return
            await take_in_group(bytes(files[0].bytes))

        def looks_like_group(name, data):
            """Is this file from another app an Ajo group? (The older ones were pictures with the group inside.)"""
            return name.lower().endswith(".ajo") or data.startswith(logic.GROUP_MARK) or data.startswith(_PNG_SIG) and _DATA_CHUNK in data

        def round_begun(old, new):
            """The round that is over now, when a new one has begun between these two states of a group."""
            last = new["history"][-1] if new.get("history") else None
            if last and set(new["order"]) == set(old.get("order") or []) and new["current_round"] == last["round"] + 1 > (old.get("current_round") or 1) and last.get("collector") == new["order"][last["round"] - 1]:
                return last
            return None

        async def take_in_group(data):
            """A group file from the admin: this phone gets the group, or its newest state, and shows it."""
            async def look_at(group_id):
                await save_active_ajo_id(group_id)
                await open_page("Ajo Groups")
                await to_page_top()

            try:
                raw = json.loads(read_branded_file(data).decode("utf-8"))
            except ValueError as ex:
                snack(PHOTO_STRIPPED_MSG if str(ex) == "photo" else "This is not a group file, or it is damaged. Ask your admin to send it again.", color="#C62828", seconds=7)
                return
            except Exception:
                snack("This is not a group file, or it is damaged. Ask your admin to send it again.", color="#C62828", seconds=6)
                return
            group = logic.clean_ajo_group(raw)
            if group is None:
                snack(f"That's a backup of your records, not {countries.circle(True)} group. Open it from Tools → Backup & restore." if isinstance(raw, dict) and "profiles" in raw
                      else "This is not a group file. Ask your admin to send it again.", color="#C62828", seconds=6)
                return
            group.setdefault("currency", "NGN")  # a file from before version 2.1: then every group was in ₦
            key = raw["live"].get("key") if isinstance(raw.get("live"), dict) else None
            mine = await load_ajo_groups()
            at = next((i for i, g in enumerate(mine) if g["id"] == group["id"]), None)
            if at is not None and mine[at].get("is_admin", True):
                await look_at(group["id"])
                snack(f"{mine[at].get('name', 'This group')} is your own group, so your copy stays as it is. Your members tap this file to follow it.", color="#2E8B57", seconds=7)
                return
            new_t, begun = str(group.get("updated_at") or ""), None
            if at is None:
                mine.append(group)
                say = f"You now follow {group['name']}."
            else:
                have_t = str(mine[at].get("updated_at") or "")
                if have_t and new_t and new_t < have_t:
                    await look_at(group["id"])
                    snack(f"You already have a newer copy, from {fmt_stamp(have_t)}. This file is from {fmt_stamp(new_t)}, so nothing was changed.", color="#8E24AA", seconds=7)
                    return
                old, mine[at] = mine[at], group
                begun = round_begun(old, group)
                say = f"{group['name']} is up to date." if have_t and new_t == have_t else f"{group['name']} is up to date, with the admin's changes from {fmt_stamp(new_t)}." if new_t else f"{group['name']} is up to date."
            await save_ajo_groups(mine)
            lively = await live()
            if key and lively.key_of(group) != key and await lively.follow(group, key):  # the group is live: from now on every change comes by itself
                return
            await look_at(group["id"])
            if begun:  # a new round since the last file: the members see it too
                draw_stage["after"] = lambda: snack(say, color="#2E8B57", seconds=5)
                await show_round_over(group, begun, cold=True)
            else:
                snack(say, color="#2E8B57", seconds=5)

        async def create_ajo_group_dialog(e=None):
            name_field = NFTextField(label="Group name", bgcolor="#FFFFFF", color=PURPLE_TEXT, text_style=ft.TextStyle(color=PURPLE_TEXT, weight=ft.FontWeight.BOLD), capitalization=ft.TextCapitalization.WORDS, max_length=30)
            name_field.on_change = with_length_warning(name_field, 30)
            rules_field = NFTextField(
                label="Rules (optional)", multiline=True, min_lines=3, max_lines=6,
                bgcolor="#FFFFFF", color="black", text_style=ft.TextStyle(color="black"),
                capitalization=ft.TextCapitalization.SENTENCES, max_length=500,
            )
            rules_field.on_change = with_length_warning(rules_field, 500)
            error_text = ft.Text("", color="red", size=12)

            async def create_it(e):
                gname = (name_field.value or "").strip()
                if not gname:
                    error_text.value = "Enter a group name."
                    redraw()
                    return
                groups = await load_ajo_groups()
                new_group = {
                    "id": new_ajo_id(), "name": gname, "members": [], "contribution_amount": 0,
                    "order": [], "current_round": 1, "payments": {}, "history": [],
                    "rules": (rules_field.value or "").strip(),
                    "is_admin": True,
                }
                groups.append(new_group)
                await save_ajo_groups(groups)
                await save_active_ajo_id(new_group["id"])
                page.pop_dialog()
                await refresh_ajo_ui()

            dlg = ft.AlertDialog(scrollable=True, 
                modal=True, bgcolor="#FFFFFF",
                title=ft.Text(f"New {countries.circle()} group", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                content=ft.Container(content=ft.Column([name_field, rules_field, error_text], tight=True, spacing=10), width=300),
                actions=[
                    ft.TextButton("Cancel", on_click=lambda e: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT)),
                    ft.TextButton("Create", on_click=create_it, style=ft.ButtonStyle(color="#2E8B57")),
                ],
                actions_alignment=ft.MainAxisAlignment.END,
            )
            show_dialog(dlg)

        async def open_ajo_options(e=None):
            await open_ajo_switcher(e, options=True)

        async def open_ajo_switcher(e=None, options=False):
            """Your groups (choose, rename, delete, add), or the options of the group on screen."""
            groups = await load_ajo_groups()
            active_id = await load_active_ajo_id()
            current_group_is_admin = next((g.get("is_admin", True) for g in groups if g["id"] == active_id), True)

            def make_select_group(gid):
                async def _select(e):
                    nonlocal active_id, current_group_is_admin
                    await save_active_ajo_id(gid)
                    active_id = gid
                    current_group_is_admin = next((g.get("is_admin", True) for g in groups if g["id"] == active_id), True)
                    page.pop_dialog()
                    await refresh_ajo_ui()
                return _select

            def make_delete_group(gid):
                async def _delete(e):
                    page.pop_dialog()
                    await ask_delete_group(gid)
                return _delete

            def make_rename_group(target_group):
                def _open_rename(e):
                    rename_field = NFTextField(value=target_group["name"], bgcolor="#FFFFFF", color=PURPLE_TEXT, text_style=ft.TextStyle(color=PURPLE_TEXT, weight=ft.FontWeight.BOLD), capitalization=ft.TextCapitalization.WORDS, autofocus=True, max_length=30)
                    rename_field.on_change = with_length_warning(rename_field, 30)

                    async def save_rename(e):
                        new_name = (rename_field.value or "").strip()
                        if not new_name:
                            return
                        target_group["name"] = new_name
                        await save_ajo_groups(groups)
                        page.pop_dialog()
                        build_rows()
                        switcher_body.controls = build_switcher_controls()
                        redraw()
                        await refresh_ajo_ui()

                    rename_dlg = ft.AlertDialog(scrollable=True, 
                        modal=True, bgcolor="#FFFFFF",
                        title=ft.Text("Rename group", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                        content=ft.Container(content=rename_field, width=260),
                        actions=[
                            ft.TextButton("Cancel", on_click=lambda e: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT)),
                            ft.TextButton("Save", on_click=save_rename, style=ft.ButtonStyle(color="#2E8B57")),
                        ],
                        actions_alignment=ft.MainAxisAlignment.END,
                    )
                    show_dialog(rename_dlg)
                return _open_rename

            rows = []

            def build_rows():
                rows.clear()
                for g in groups:
                    is_active = g["id"] == active_id
                    done = len(g.get("past_cycles", []))
                    st = ajo_round_status(g)
                    about = ", ".join(x for x in (
                        "admin" if g.get("is_admin", True) else "view only",
                        f"round {st['round']} of {st['rounds']}" if st else ("" if g.get("order") else "not started"),
                        f"{done} past cycle{'s' if done != 1 else ''}" if done else "") if x)
                    rows.append(ft.Container(
                        ft.Row([
                            ft.Icon(ft.Icons.CHECK_CIRCLE_ROUNDED if is_active else ft.Icons.RADIO_BUTTON_UNCHECKED, color="#2E8B57" if is_active else "#888888", size=22),
                            ft.Column([ft.Text(g["name"], color=PURPLE_TEXT, weight=ft.FontWeight.BOLD, size=15, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                                       ft.Text(about[:1].upper() + about[1:], color="#666666", size=11)], spacing=0, tight=True, expand=True),
                            ft.IconButton(icon=ft.Icons.EDIT_ROUNDED, icon_color="#1E88E5", icon_size=18, on_click=make_rename_group(g), tooltip="Rename"),
                            ft.IconButton(icon=ft.Icons.DELETE_OUTLINE_ROUNDED, icon_color="#C62828", icon_size=18, on_click=make_delete_group(g["id"]), tooltip="Delete"),
                        ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                        on_click=make_select_group(g["id"]), ink=True, border_radius=12, bgcolor="#F3E9FF" if is_active else None,
                        padding=ft.Padding(left=10, right=0, top=4, bottom=4)))

            build_rows()

            async def new_group_from_switcher(e):
                page.pop_dialog()
                await create_ajo_group_dialog()

            async def view_past_cycles_dialog(e):
                page.pop_dialog()
                fresh_groups_for_view = await load_ajo_groups()
                current_active_group = next((g for g in fresh_groups_for_view if g["id"] == active_id), None)
                if not current_active_group:
                    show_dialog(ft.SnackBar(ft.Text("This group no longer exists.", color="white"), bgcolor="#C62828", duration=ft.Duration(seconds=3), behavior=ft.SnackBarBehavior.FLOATING, margin=SNACK_MARGIN))
                    redraw()
                    return
                past_cycles = current_active_group.get("past_cycles", [])
                naira, _full = money_of(current_active_group)

                def make_launch(cycle_data):
                    async def _launch(e):
                        page.pop_dialog()
                        fresh_groups_for_launch = await load_ajo_groups()
                        target = next((g for g in fresh_groups_for_launch if g["id"] == current_active_group["id"]), None)
                        if not target:
                            show_dialog(ft.SnackBar(ft.Text("This group no longer exists.", color="white"), bgcolor="#C62828", duration=ft.Duration(seconds=3), behavior=ft.SnackBarBehavior.FLOATING, margin=SNACK_MARGIN))
                            redraw()
                            return
                        target["members"] = list(cycle_data.get("order", []))
                        target["contribution_amount"] = cycle_data.get("contribution_amount", 0)
                        await save_ajo_groups(fresh_groups_for_launch)
                        await refresh_ajo_ui()
                    return _launch

                def make_delete_cycle(idx):
                    async def _delete_cycle(e):
                        fresh_groups_for_delete = await load_ajo_groups()
                        target = next((g for g in fresh_groups_for_delete if g["id"] == current_active_group["id"]), None)
                        if not target:
                            page.pop_dialog()
                            show_dialog(ft.SnackBar(ft.Text("This group no longer exists.", color="white"), bgcolor="#C62828", duration=ft.Duration(seconds=3), behavior=ft.SnackBarBehavior.FLOATING, margin=SNACK_MARGIN))
                            redraw()
                            return
                        target_cycles = target.get("past_cycles", [])
                        if idx < len(target_cycles):
                            target_cycles.pop(idx)
                        await save_ajo_groups(fresh_groups_for_delete)
                        page.pop_dialog()
                        await view_past_cycles_dialog(None)
                    return _delete_cycle

                cycle_sections = []
                if not past_cycles:
                    cycle_sections.append(ft.Text("No saved cycles yet.", color=DARK_TEXT, size=12, italic=True))
                else:
                    for i, cycle in enumerate(past_cycles):
                        cycle_history = cycle.get("history", []) if isinstance(cycle, dict) else cycle
                        cycle_sections.append(
                            ft.Row(
                                [
                                    ft.Text(f"Cycle {i + 1}", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD, size=13),
                                    ft.IconButton(icon=ft.Icons.DELETE_OUTLINE_ROUNDED, icon_color="#C62828", icon_size=16, on_click=make_delete_cycle(i)),
                                ],
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            )
                        )
                        if cycle_history:
                            for h in cycle_history:
                                cycle_sections.append(ft.Text(f"Round {h.get('round')}: {h.get('collector')}, " + ("skipped" if h.get("skipped") else f"{naira(h.get('amount'))}, {fmt_day(h.get('date'))}"), color=DARK_TEXT, size=12))
                        else:
                            cycle_sections.append(ft.Text("No rounds recorded.", color="#888888", size=12, italic=True))
                        if isinstance(cycle, dict) and cycle.get("order"):
                            cycle_sections.append(
                                ft.TextButton(
                                    content=ft.Row([ft.Icon(ft.Icons.ROCKET_LAUNCH_ROUNDED, color="#2E8B57", size=14), ft.Text("Launch this arrangement", color="#2E8B57", weight=ft.FontWeight.BOLD, size=12)], spacing=6),
                                    on_click=make_launch(cycle),
                                )
                            )
                        cycle_sections.append(ft.Divider(height=1, color="#DDDDDD"))

                dlg = ft.AlertDialog(scrollable=True, 
                    modal=True, bgcolor="#FFFFFF",
                    title=ft.Text("Past cycles", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                    content=ft.Container(
                        content=ft.Column(cycle_sections, spacing=6, scroll=ft.ScrollMode.AUTO, tight=True),
                        width=280, height=400,
                    ),
                    actions=[ft.TextButton("Close", on_click=lambda e: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT))],
                    actions_alignment=ft.MainAxisAlignment.END,
                )
                show_dialog(dlg)

            async def view_rules_dialog(e):
                page.pop_dialog()
                current_active_group = next((g for g in groups if g["id"] == active_id), None)
                if not current_active_group:
                    return
                group_is_admin = current_active_group.get("is_admin", True)
                current_rules = current_active_group.get("rules", "")

                if group_is_admin:
                    rules_edit_field = NFTextField(
                        value=current_rules, multiline=True, min_lines=4, max_lines=8,
                        bgcolor="#FFFFFF", color="black", text_style=ft.TextStyle(color="black"),
                        capitalization=ft.TextCapitalization.SENTENCES, max_length=500,
                    )
                    rules_edit_field.on_change = with_length_warning(rules_edit_field, 500)

                    async def save_rules(e):
                        current_active_group["rules"] = (rules_edit_field.value or "").strip()
                        await save_ajo_groups(groups)
                        page.pop_dialog()

                    rules_dlg = ft.AlertDialog(scrollable=True, 
                        modal=True, bgcolor="#FFFFFF",
                        title=ft.Text("Rules", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                        content=ft.Container(content=rules_edit_field, width=280),
                        actions=[
                            ft.TextButton("Cancel", on_click=lambda e: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT)),
                            ft.TextButton("Save", on_click=save_rules, style=ft.ButtonStyle(color="#2E8B57")),
                        ],
                        actions_alignment=ft.MainAxisAlignment.END,
                    )
                else:
                    rules_dlg = ft.AlertDialog(scrollable=True, 
                        modal=True, bgcolor="#FFFFFF",
                        title=ft.Text("Rules", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                        content=ft.Container(
                            content=ft.Text(current_rules or "No rules have been set by the Admin yet.", color=DARK_TEXT, size=13),
                            width=280,
                        ),
                        actions=[ft.TextButton("Close", on_click=lambda e: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT))],
                        actions_alignment=ft.MainAxisAlignment.END,
                    )
                show_dialog(rules_dlg)

            async def export_ajo_group(e):
                page.pop_dialog()
                await send_group_file(active_id, any_app=True)

            async def import_from_switcher(e):
                page.pop_dialog()
                await import_ajo_group(e)

            async def accounts_from_switcher(e):
                page.pop_dialog()
                await accounts_window(active_id)

            async def join_from_switcher(e):
                page.pop_dialog()
                (await live()).ask_for_link()

            async def export_ajo_pdf(e):
                page.pop_dialog()
                current_active_group = next((g for g in groups if g["id"] == active_id), None)
                if not current_active_group:
                    return
                if not current_active_group.get("is_admin", True):
                    show_dialog(ft.SnackBar(ft.Text("Only the admin can make a progress report.", color="white"), bgcolor="#C62828", duration=ft.Duration(seconds=3), behavior=ft.SnackBarBehavior.FLOATING, margin=SNACK_MARGIN))
                    redraw()
                    return

                note_field = NFTextField(
                    label="Note or instructions (optional)", multiline=True, min_lines=3, max_lines=6,
                    bgcolor="#FFFFFF", color="black", text_style=ft.TextStyle(color="black"),
                    capitalization=ft.TextCapitalization.SENTENCES, max_length=500,
                )
                note_field.on_change = with_length_warning(note_field, 500)

                async def generate_with_note(e):
                    page.pop_dialog()
                    try:
                        if ONLINE:
                            await in_browser.parts()
                        pdf_bytes = build_ajo_pdf_bytes(current_active_group, note=(note_field.value or "").strip())
                        file_path = await picker_save_file(
                            dialog_title=f"Save {countries.circle()} Progress Report",
                            file_name=f"{countries.circle()}_{safe_filename(current_active_group['name'])}_Progress.pdf",
                            file_type=ft.FilePickerFileType.CUSTOM,
                            allowed_extensions=["pdf"],
                            src_bytes=pdf_bytes,
                        )
                        show_dialog(ft.SnackBar(ft.Text("Progress report saved! Share it via WhatsApp." if file_path else "Export cancelled.", color="white"), bgcolor="#C62828", duration=ft.Duration(seconds=3), behavior=ft.SnackBarBehavior.FLOATING, margin=SNACK_MARGIN))
                        redraw()
                    except Exception as ex:
                        show_dialog(ft.SnackBar(ft.Text(f"Export failed: {ex}", color="white"), bgcolor="#C62828", duration=ft.Duration(seconds=5), behavior=ft.SnackBarBehavior.FLOATING, margin=SNACK_MARGIN))
                        redraw()

                note_dlg = ft.AlertDialog(scrollable=True, 
                    modal=True, bgcolor="#FFFFFF",
                    title=ft.Text("Add a note? (optional)", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                    content=ft.Container(
                        content=ft.Column(
                            [ft.Text("Anything you type here will be included in the PDF. Leave blank to skip.", color=DARK_TEXT, size=12), note_field],
                            spacing=10, tight=True,
                        ),
                        width=280,
                    ),
                    actions=[
                        ft.TextButton("Cancel", on_click=lambda e: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT)),
                        ft.TextButton("Make the PDF", on_click=generate_with_note, style=ft.ButtonStyle(color="#2E8B57")),
                    ],
                    actions_alignment=ft.MainAxisAlignment.END,
                )
                show_dialog(note_dlg)

            def line(icon, colour, text, handler, sub=""):
                return ft.Container(
                    ft.Row([ft.Icon(icon, color=colour, size=20),
                            ft.Column([ft.Text(text, color=PURPLE_TEXT, weight=ft.FontWeight.BOLD, size=14)]
                                      + ([ft.Text(sub, color="#666666", size=11)] if sub else []), spacing=0, tight=True, expand=True)],
                           spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    on_click=handler, ink=True, border_radius=10, padding=ft.Padding(left=8, right=8, top=9, bottom=9))

            def build_switcher_controls():
                more = [
                    line(ft.Icons.ADD_ROUNDED, "#2E8B57", "New group", new_group_from_switcher),
                    line(ft.Icons.SENSORS_ROUNDED, "#C62828", "Join a live group", join_from_switcher, "Copy the link in WhatsApp, and paste it here" if ONLINE else "Easier: tap the link in WhatsApp"),
                    line(ft.Icons.DOWNLOAD_ROUNDED, "#1E88E5", "Open a group file", import_from_switcher,
                         "One that you saved on this phone" if ONLINE else f"Easier: tap the file in WhatsApp and choose {APP_NAME}"),
                ]
                if not options:
                    return rows + [ft.Divider(height=9, color="#DDDDDD")] + more
                if not groups:
                    return more
                return [
                    line(ft.Icons.GAVEL_ROUNDED, "#8E24AA", "Rules", view_rules_dialog),
                    line(ft.Icons.HISTORY_ROUNDED, "#8E24AA", "Past cycles", view_past_cycles_dialog),
                    line(ft.Icons.ACCOUNT_BALANCE_ROUNDED, "#00897B", "Bank accounts", accounts_from_switcher, "Where each member wants the money"),
                    line(ft.Icons.SHARE_ROUNDED, "#2E8B57", "Send group file to members", export_ajo_group, "For members without internet. Easier: make the group live"),
                    *([line(ft.Icons.PICTURE_AS_PDF_ROUNDED, "#C62828", "Progress report (PDF)", export_ajo_pdf)] if current_group_is_admin else []),
                    ft.Divider(height=9, color="#DDDDDD"),
                    *more,
                    ft.Divider(height=9, color="#DDDDDD"),
                    line(ft.Icons.DELETE_OUTLINE_ROUNDED, "#C62828", "Delete this group" if current_group_is_admin else "Remove this group from my phone", make_delete_group(active_id)),
                ]

            switcher_body = ft.Column(build_switcher_controls(), spacing=2, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
            title = next((g["name"] for g in groups if g["id"] == active_id), countries.circle()) if options else f"Your {countries.circle()} groups"
            show_dialog(ft.AlertDialog(
                scrollable=True, modal=True, bgcolor="#FFFFFF",
                title=ft.Text(title, color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                content=ft.Container(switcher_body, width=300),
                actions=[ft.TextButton("Close", on_click=lambda e: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT))],
                actions_alignment=ft.MainAxisAlignment.END,
            ))

        ajo_tab_content = ajo_cards

        # ==================================================================
        # HOME DASHBOARD, SAVINGS GOALS, REMINDERS, REPEATING ENTRIES,
        # SHARE AS PICTURE AND APP LOCK
        # ==================================================================
        def snack(text, color=PURPLE_TEXT, seconds=3, up=0):
            show_dialog(ft.SnackBar(ft.Text(text, color="white"), bgcolor=color, duration=ft.Duration(seconds=seconds),
                                         behavior=ft.SnackBarBehavior.FLOATING, margin=ft.Margin.only(bottom=150 + up, left=12, right=12) if up else SNACK_MARGIN))
            redraw()

        def file_snack(text, **more):
            """On the page of an open file, a message stands above that page's own bar (Write, Find, New row)."""
            snack(text, up=68 if page_now["name"] == "Office file" else 0, **more)

        def dlg_field(**kwargs):
            """A text box styled for the white pop-ups."""
            return NFTextField(bgcolor="#FFFFFF", border_color=PURPLE_TEXT, color=PURPLE_TEXT,
                               text_style=ft.TextStyle(color=PURPLE_TEXT, weight=ft.FontWeight.BOLD), **kwargs)

        # -------------------- SAVINGS GOALS --------------------
        MAX_GOALS = 10

        async def load_goals():
            try:
                raw = await prefs.get("savings_goals")
                goals = json.loads(raw) if raw else []
                return [g for g in goals if isinstance(g, dict) and g.get("id")] if isinstance(goals, list) else []
            except Exception:
                return []

        async def save_goals(goals):
            await prefs.set("savings_goals", json.dumps(goals))

        def goal_numbers(goal):
            try:
                target = float(goal.get("target", 0) or 0)
                saved = float(goal.get("saved", 0) or 0)
            except (TypeError, ValueError):
                target, saved = 0.0, 0.0
            return saved, target, ((saved / target * 100.0) if target > 0 else 0.0)

        def goal_hint(goal, today_d):
            saved, target, _pct = goal_numbers(goal)
            if target > 0 and saved >= target:
                return "Goal reached!", MONEY_GREEN
            left = max(target - saved, 0.0)
            try:
                deadline = datetime.date.fromisoformat(goal.get("deadline") or "")
            except Exception:
                return f"{fmt_money(left, 0)} to go", SOFT_TEXT
            days = (deadline - today_d).days
            when = deadline.strftime("%d %b %Y").lstrip("0")
            if days < 0:
                return f"{fmt_money(left, 0)} to go · the target date ({when}) has passed", MONEY_RED
            months_left = max(1, math.ceil(days / 30.4))
            return f"{fmt_money(left, 0)} to go by {when} · about {fmt_money(left / months_left, 0)} a month", SOFT_TEXT

        def open_goal_dialog(goal=None, start=None):
            editing = goal is not None
            current = goal or start or {}
            name_field = dlg_field(value=current.get("name", ""), hint_text="e.g. Rent", max_length=40,
                                   capitalization=ft.TextCapitalization.WORDS, autofocus=not editing)
            name_field.on_change = with_length_warning(name_field, 40)
            try:
                target_text = f"{float(current.get('target') or 0):.0f}" if current.get("target") else ""
            except (TypeError, ValueError):
                target_text = ""
            target_field = dlg_field(value=target_text, hint_text=f"e.g. {countries.example(500_000)}", keyboard_type=ft.KeyboardType.NUMBER, max_length=15)
            target_field.on_change = with_length_warning(target_field, 15)
            try:
                start_deadline = datetime.date.fromisoformat(current.get("deadline") or "")
            except Exception:
                start_deadline = None
            deadline_state = {"value": start_deadline}
            no_date_label = "Pick a target date (optional)"
            deadline_text = ft.Text(start_deadline.strftime("%d %b %Y") if start_deadline else no_date_label,
                                    color="#4B0082", size=12, weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER)
            error_text = ft.Text("", color="red", size=12)

            def on_deadline_picked(e):
                picked = e.control.value
                if picked:
                    deadline_state["value"] = picked_to_date(picked)
                    deadline_text.value = deadline_state["value"].strftime("%d %b %Y")
                    redraw()

            deadline_picker = ft.DatePicker(
                first_date=datetime.datetime.now(),
                last_date=datetime.datetime.now() + datetime.timedelta(days=3650),
                on_change=on_deadline_picked,
            )

            def clear_deadline(e):
                deadline_state["value"] = None
                deadline_text.value = no_date_label
                redraw()

            async def save_goal(e):
                name = (name_field.value or "").strip()
                try:
                    target = to_number(target_field.value, required=True)
                except (ValueError, TypeError):
                    target = 0.0
                if not name:
                    error_text.value = "Give the goal a name."
                elif target <= 0:
                    error_text.value = "Enter the amount you want to save."
                else:
                    error_text.value = ""
                goals = await load_goals()
                if not error_text.value and not editing and len(goals) >= MAX_GOALS:
                    error_text.value = f"You can keep up to {MAX_GOALS} goals. Delete one first."
                if error_text.value:
                    redraw()
                    return
                deadline = deadline_state["value"].isoformat() if deadline_state["value"] else ""
                if editing:
                    for g in goals:
                        if g.get("id") == current.get("id"):
                            g.update({"name": name, "target": target, "deadline": deadline})
                else:
                    goals.append({"id": new_ajo_id(), "name": name, "target": target, "saved": 0.0,
                                  "deadline": deadline, "created": datetime.date.today().isoformat()})
                await save_goals(goals)
                page.pop_dialog()
                await refresh_open_page()

            show_dialog(ft.AlertDialog(
                scrollable=True, modal=True, bgcolor="#FFFFFF",
                title=ft.Text("Edit goal" if editing else "New savings goal", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                content=ft.Container(
                    content=ft.Column(
                        [
                            ft.Text("What are you saving for, and how much do you need?", color=DARK_TEXT, size=12),
                            field_with_caption("Goal name", name_field, on_white=True),
                            field_with_caption(f"Target amount ({SIGN})", target_field, on_white=True),
                            ft.Row(
                                [
                                    ft.ElevatedButton(content=ft.Container(content=deadline_text, width=170),
                                                      on_click=lambda e: show_dialog(deadline_picker),
                                                      style=ft.ButtonStyle(bgcolor="#FFD700")),
                                    ft.TextButton("Clear", on_click=clear_deadline, style=ft.ButtonStyle(color=PURPLE_TEXT)),
                                ],
                                spacing=4, wrap=True,
                            ),
                            error_text,
                        ],
                        tight=True, spacing=14,
                    ),
                    width=300,
                ),
                actions=[
                    ft.TextButton("Cancel", on_click=lambda e: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT)),
                    ft.ElevatedButton("Save goal", on_click=save_goal, style=ft.ButtonStyle(bgcolor="#2E8B57", color="white")),
                ],
                actions_alignment=ft.MainAxisAlignment.END,
            ))

        def open_goal_money_dialog(goal):
            saved, target, pct = goal_numbers(goal)
            amount_field = dlg_field(hint_text=f"e.g. {countries.example(20_000)}", keyboard_type=ft.KeyboardType.NUMBER, max_length=15)
            amount_field.on_change = with_length_warning(amount_field, 15)
            error_text = ft.Text("", color="red", size=12)

            async def change(sign):
                try:
                    amount = to_number(amount_field.value, required=True)
                except (ValueError, TypeError):
                    amount = 0.0
                if amount <= 0:
                    error_text.value = "Enter an amount."
                    redraw()
                    return
                goals = await load_goals()
                reached = False
                for g in goals:
                    if g.get("id") == goal.get("id"):
                        now_saved, now_target, _ = goal_numbers(g)
                        if sign < 0 and amount > now_saved:
                            error_text.value = f"There is only {fmt_money(now_saved, 0)} in this goal."
                            redraw()
                            return
                        g["saved"] = round(now_saved + sign * amount, 2)
                        reached = sign > 0 and now_target > 0 and now_saved < now_target <= g["saved"]
                await save_goals(goals)
                page.pop_dialog()
                await refresh_home_ui()
                redraw()
                if reached:
                    snack(f"You reached your goal: {goal.get('name', '')}!", color="#2E8B57", seconds=4)

            async def add_money(e):
                await change(1)

            async def take_out(e):
                await change(-1)

            def edit_goal(e):
                page.pop_dialog()
                open_goal_dialog(goal)

            def ask_delete(e):
                page.pop_dialog()

                async def do_delete(ev):
                    await save_goals([g for g in await load_goals() if g.get("id") != goal.get("id")])
                    page.pop_dialog()
                    await refresh_home_ui()
                    redraw()

                show_dialog(ft.AlertDialog(
                    scrollable=True, modal=True, bgcolor="#FFFFFF",
                    title=ft.Text("Delete this goal?", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                    content=ft.Text(f"“{goal.get('name', '')}” and its progress will be removed. This can't be undone.",
                                    color=DARK_TEXT, size=13),
                    actions=[
                        ft.TextButton("Cancel", on_click=lambda ev: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT)),
                        ft.ElevatedButton("Delete", on_click=do_delete, style=ft.ButtonStyle(bgcolor="#C62828", color="white")),
                    ],
                    actions_alignment=ft.MainAxisAlignment.END,
                ))

            show_dialog(ft.AlertDialog(
                scrollable=True, modal=True, bgcolor="#FFFFFF",
                title=ft.Text(goal.get("name", "Goal"), color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                content=ft.Container(
                    content=ft.Column(
                        [
                            ft.Text(f"{fmt_money(saved, 0)} saved of {fmt_money(target, 0)} ({pct:.0f}%)",
                                    color=DARK_TEXT, size=13, weight=ft.FontWeight.BOLD),
                            field_with_caption(f"Amount ({SIGN})", amount_field, on_white=True),
                            error_text,
                            ft.Text("This only tracks your goal. It does not add an entry to Money.",
                                    color="#666666", size=11),
                            ft.Row(
                                [
                                    ft.TextButton("Edit goal", on_click=edit_goal, style=ft.ButtonStyle(color=PURPLE_TEXT)),
                                    ft.TextButton("Delete goal", on_click=ask_delete, style=ft.ButtonStyle(color="#C62828")),
                                ],
                                spacing=4, wrap=True,
                            ),
                        ],
                        tight=True, spacing=10,
                    ),
                    width=300,
                ),
                actions=[
                    ft.TextButton("Close", on_click=lambda e: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT)),
                    ft.TextButton("Take out", on_click=take_out, style=ft.ButtonStyle(color="#C62828")),
                    ft.ElevatedButton("Add money", on_click=add_money, style=ft.ButtonStyle(bgcolor="#2E8B57", color="white")),
                ],
                actions_alignment=ft.MainAxisAlignment.END,
            ))

        # -------------------- REMINDERS --------------------
        # Shown on the Home page, and once a day as a pop-up for the urgent ones.
        tight_seen = {"of": None, "dry": None, "task": None}

        async def look_ahead_later():
            await asyncio.sleep(2.5)
            await asyncio.to_thread(__import__, "planner")
            if build_gen["n"] == my_gen and await tight_days(None, datetime.date.today()):
                await refresh_if_open("Home")

        async def tight_days(transactions, today_d, within=10):
            """The days on which the money may not reach (see planner.tight), when they begin soon. It is only worked out again
            when something has changed."""
            if transactions is None:
                transactions = await load_transactions()
            this = month_stats(transactions, today_d.year, today_d.month)
            if not this["count"]:
                return None
            planner = sys.modules.get("planner")
            if planner is None:  # the app has just been opened: first show Home, then look ahead
                if not tight_seen["task"]:
                    tight_seen["task"] = asyncio.create_task(look_ahead_later())
                return None
            lists = [await load_recurring(), await load_todos(), await load_debts(), await load_ajo_groups()]
            of = (today_d, active_profile_state["value"], this["net"], len(transactions), countries.money().code, saved_name_state["value"], await prefs.get("ajo_mine"), json.dumps(lists, default=str))
            if tight_seen["of"] != of:
                ends = planner.month_end(today_d.year, today_d.month)
                try:
                    chosen = json.loads(await prefs.get("ajo_mine") or "{}")
                except Exception:
                    chosen = {}
                me = planner.who_am_i(lists[3], await names_in_groups(), chosen, saved_name_state["value"])
                plans = planner.planned(today_d, max(ends, today_d + 40 * planner.DAY), *lists[:3], lists[3], me, countries.money().code, transactions)
                pay = next((p["day"] - planner.DAY for p in plans if p["kind"] == "payday" and p["day"] and p["day"] > today_d), today_d)
                tight_seen.update(of=of, dry=planner.tight(today_d, max(ends, pay), this["net"], plans, planner.everyday(transactions, today_d)))
            dry = tight_seen["dry"]
            return dry if dry and (dry["from"] - today_d).days <= within else None

        async def compute_reminders(transactions=None):
            """[{urgent, icon, color, title, sub, page}], the most pressing kinds first."""
            items = []
            today_d = datetime.date.today()

            def add(urgent, icon, color, title, sub, page_name):
                items.append({"urgent": urgent, "icon": icon, "color": color, "title": title, "sub": sub, "page": page_name})

            def names_of(people):
                if len(people) <= 2:
                    return " and ".join(people) + (" has" if len(people) == 1 else " have")
                return f"{len(people)} members have"
            try:
                for g in await load_ajo_groups():
                    st = ajo_round_status(g, today_d)
                    if not st or st["days_left"] is None or st["days_left"] > 7 or not st["unpaid"]:
                        continue
                    d = st["days_left"]
                    when = "is due today" if d == 0 else (f"is due in {d} day{'s' if d != 1 else ''}" if d > 0 else f"is late by {-d} day{'s' if d != -1 else ''}")
                    add(d <= 3, ft.Icons.GROUPS_ROUNDED, MONEY_RED if d <= 0 else "#CE93D8", f"{st['name']} {when}",
                        f"{names_of(st['unpaid'])} not paid", "Ajo Groups")
            except Exception:
                pass
            try:
                now_dt = datetime.datetime.now()
                for t in reminder_todos(await load_todos()):
                    due = todo_due(t)
                    if due is None:
                        continue
                    days = (due.date() - today_d).days
                    if days > 1:
                        continue
                    when = due.strftime("%I:%M %p").lstrip("0")
                    if days < 0:
                        sub = f"Was due {fmt_due(due)}"
                    elif days == 0:
                        sub = f"Today, {when}" if due > now_dt else f"Was due today, {when}"
                    else:
                        sub = f"Tomorrow, {when}"
                    add(days <= 0, ft.Icons.ALARM_ROUNDED, MONEY_RED if due <= now_dt else "#FFB74D", t.get("text", ""), sub, "Home")
            except Exception:
                pass
            try:
                for d in logic.debts_in_order(await load_debts()):
                    due, left = logic.debt_due(d), logic.debt_left(d)
                    if due is None or left <= 0 or (due - today_d).days > 3:
                        continue
                    late = (due - today_d).days < 0
                    title = f"{d.get('person', '')} owes you {naira(left)}" if d.get("kind") == "owed_to_me" else f"You owe {d.get('person', '')} {naira(left)}"
                    add((due - today_d).days <= 1, ft.Icons.HANDSHAKE_ROUNDED, MONEY_RED if late else "#FFB74D", title, debt_when(d, today_d)[0], "Debts")
            except Exception:
                pass
            try:
                mine = await papers_here()
                if mine:
                    import papers
                    for title, until, over in papers.news(mine, today_d, countries.country()):
                        add(True, ft.Icons.BADGE_ROUNDED, MONEY_RED if over else "#FFB74D", title, until, "Documents")
            except Exception:
                pass
            try:
                dry = await tight_days(transactions, today_d)
                if dry:
                    a = dry["from"]
                    add((a - today_d).days <= 3, ft.Icons.CALENDAR_MONTH_ROUNDED, "#FFB74D", f"Money may be tight from {a.day} {a.strftime('%B')}",
                        f"{naira(float(round(dry['short'])))} could be missing. See it in your calendar", "Calendar")
            except Exception:
                pass
            try:
                budgets = await load_budgets()
                if budgets:
                    if transactions is None:
                        transactions = await load_transactions()
                    by_cat = month_stats(transactions, today_d.year, today_d.month)["by_cat"]
                    for cat, limit in budgets.items():
                        try:
                            limit = float(limit)
                        except (TypeError, ValueError):
                            continue
                        if limit <= 0:
                            continue
                        used = by_cat.get(cat, 0.0)
                        pct = used / limit * 100.0
                        if pct >= 100:
                            add(True, ft.Icons.WARNING_ROUNDED, MONEY_RED, f"{cat} budget is used up", f"{naira(used)} spent of {naira(limit)}", "Budgets")
                        elif pct >= 80:
                            add(False, ft.Icons.WARNING_ROUNDED, "#FFB74D", f"{cat} budget is {pct:.0f}% used", f"{naira(limit - used)} left", "Budgets")
            except Exception:
                pass
            try:
                for g in await load_goals():
                    saved, target, _pct = goal_numbers(g)
                    if target <= 0 or saved >= target or not g.get("deadline"):
                        continue
                    days = (datetime.date.fromisoformat(g["deadline"]) - today_d).days
                    if 0 <= days <= 14:
                        add(days <= 3, ft.Icons.FLAG_ROUNDED, "#81C784", f"Goal: {g.get('name', '')}", f"{due_phrase(days)}, {naira(target - saved)} to go", "Home")
            except Exception:
                pass
            try:
                days_to_end = calendar.monthrange(today_d.year, today_d.month)[1] - today_d.day
                if days_to_end <= 3:
                    this_key = f"{today_d.year:04d}-{today_d.month:02d}"
                    open_items = [t for t in await load_todos() if t.get("month") == this_key and not t.get("done")]
                    if open_items:
                        n = len(open_items)
                        ends = "today" if days_to_end == 0 else f"in {days_to_end} day" + ("s" if days_to_end != 1 else "")
                        add(False, ft.Icons.CHECKLIST_ROUNDED, "#4FC3F7", f"{n} to-do{'s' if n != 1 else ''} still open", f"The month ends {ends}", "Home")
            except Exception:
                pass
            return items

        NEW_NOW = (  # what came with 2.2
            (ft.Icons.BEACH_ACCESS_ROUNDED, "#0277BD", "The weather", "When rain comes, hour by hour: at home, at work, or in any other town. It stands on Home" + ("." if ONLINE else " and on the widget, and your phone can tell you in the morning about rain or great heat.")),
            (ft.Icons.GROUPS_ROUNDED, "#C2185B", f"Live {countries.circle()}: welcome!", "Everybody says welcome to a new member. Members type their own bank account, and get a receipt when a payment is confirmed."),
            (ft.Icons.CALENDAR_MONTH_ROUNDED, "#00838F", "Money calendar", "Your paydays, bills, debts and rounds, day by day. It warns you before money gets tight."),
            *([] if ONLINE else [(ft.Icons.PHOTO_CAMERA_ROUNDED, "#D84315", "Photos of receipts", "Tap the little camera when you write something down. Tools, My receipts shows them all.")]),
            *([] if ONLINE else [(ft.Icons.BADGE_ROUNDED, "#00695C", "Your documents", ("NIN slip, licence, voter's card, passport" if countries.at_home() else "ID card, licence, passport and more") + ": both sides, only on this phone. It tells you before one runs out.")]),
            (ft.Icons.DIAMOND_ROUNDED, "#5E35B1", "What I own, minus what I owe", "Watch it grow, and see for how many months your savings would last. Debts has a plan to get out of them."),
            (ft.Icons.PUSH_PIN_ROUNDED, "#AD1457", "Your favourites on Home", "Choose the four tools that you open most."),
            (ft.Icons.MENU_BOOK_ROUNDED, "#8E24AA", "A Petty Cash Book", "For livestock, or any small business: what is left of your capital, and what each bird, goat or bag has cost you."),
            (ft.Icons.CANDLESTICK_CHART_ROUNDED, "#2E7D32", "For traders", "How large your trade may be, also for gold and cent accounts. And a journal that fills itself from MT5."),
            (ft.Icons.ROCKET_LAUNCH_ROUNDED, "#E64A19", "Bill Storm, the game", "Bills fly at your galaxy. Shoot them down before they land, but never touch a bomb! Every world you have discovered makes your shield stronger."),
            (ft.Icons.PLAY_CIRCLE_ROUNDED, "#F9A825", "Your year as a show", "Your best month, your longest streak, and the day big money came. It is under Tools."))

        def new_line(icon, colour, title, words):
            sign = ft.Container(ft.Icon(icon, color="white", size=24), width=46, height=46, border_radius=14, bgcolor=colour, alignment=ft.Alignment(0, 0))
            return ft.Row([sign, ft.Column([ft.Text(title, color=PURPLE_TEXT, size=14, weight=ft.FontWeight.BOLD), ft.Text(words, color=DARK_TEXT, size=12)], spacing=2, tight=True, expand=True)],
                          spacing=12, vertical_alignment=ft.CrossAxisAlignment.START)

        async def tell_what_is_new():
            """What is new since 2.1, in one small window."""
            await prefs.set("whats_new_seen", APP_VERSION)

            def then(what):
                async def go(e):
                    page.pop_dialog()
                    await asyncio.sleep(0.4)
                    await what()
                return go

            async def to_weather():
                await open_page("Weather")
            show_dialog(ft.AlertDialog(
                scrollable=True, modal=True, bgcolor="#FFFFFF", title=ft.Text("New in this version", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                content=ft.Container(ft.Column([new_line(*n) for n in NEW_NOW], spacing=14, tight=True), width=300),
                actions=[ft.TextButton("Weather", on_click=then(to_weather), style=ft.ButtonStyle(color=PURPLE_TEXT)), ft.TextButton("Play", on_click=then(play_storm), style=ft.ButtonStyle(color=PURPLE_TEXT)),
                         ft.ElevatedButton("Got it", on_click=then(maybe_show_reminders_popup), style=ft.ButtonStyle(bgcolor="#2E8B57", color="white"))],
                actions_alignment=ft.MainAxisAlignment.END))
            redraw()

        def window_open():
            return any(getattr(d, "open", False) for d in open_popups)

        async def opening_popups():
            """After an update: what is new, once. Then today's urgent reminders. Never on top of a window that is there already."""
            until = time.monotonic() + 600
            while window_open():
                if build_gen["n"] != my_gen or time.monotonic() > until:
                    return
                await asyncio.sleep(0.4)
            if lock_state["locked"] or build_gen["n"] != my_gen or await tell_records_came_back():
                return
            try:
                seen = await prefs.get("whats_new_seen")
            except Exception:
                seen = APP_VERSION
            if seen == APP_VERSION:
                await maybe_show_reminders_popup()
                return
            if seen == "2.1":
                await tell_what_is_new()
                return
            await read_all_books()
            worlds = await my.already()
            if build_gen["n"] != my_gen or lock_state["locked"]:
                return
            await prefs.set("whats_new_seen", APP_VERSION)

            async def close(e):
                page.pop_dialog()
                my.may_ask = True  # the evening question, when nothing else is on the screen
                await asyncio.sleep(0.4)
                await maybe_show_reminders_popup()
                worlds_later(1.2)

            async def to_galaxy(e):
                page.pop_dialog()
                my.may_ask = True
                await open_page("My Galaxy")
                worlds_later(9)

            def line(picture, text, sub):
                return ft.Row([ft.Container(picture, width=34, alignment=ft.Alignment(0, 0)),
                               ft.Column([ft.Text(text, color=PURPLE_TEXT, size=14, weight=ft.FontWeight.BOLD), ft.Text(sub, color=DARK_TEXT, size=12)],
                                         spacing=0, tight=True, expand=True)], spacing=12, vertical_alignment=ft.CrossAxisAlignment.START)

            def sign(icon, colour):
                return ft.Icon(icon, color=colour, size=26)
            n = len(worlds)
            lines = [line(ft.Container(ft.Image(src="logo_small.jpg", width=34, height=34, fit=ft.BoxFit.COVER), border_radius=9, clip_behavior=ft.ClipBehavior.ANTI_ALIAS),
                          APP_NAME, f"The new name of {OLD_NAME}, with an L in its shield. It is the same app, and all your records are still here.")]
            lines.append(line(sign(ft.Icons.SENSORS_ROUNDED, "#C62828"), f"Live groups for your {countries.circle()}",
                              "Tap “Go live” and send one link: every member sees who has paid and who collects on their own phone, and watches the draw with you."))
            lines += [line(sign(icon, colour), title, words) for icon, colour, title, words in NEW_NOW]
            if seen != "2.0":  # who comes from the time before the bar at the bottom
                lines += [line(sign(ft.Icons.SPACE_DASHBOARD_ROUNDED, "#8E24AA"), "The menu is now at the bottom", "Tap + to add income or an expense. Everything else is in Tools"),
                          line(sign(ft.Icons.EMOJI_EVENTS_ROUNDED, "#EF6C00"), f"A new live draw for your {countries.circle()}", "Planets, music and a crown")]
            lines.append(line(sign(ft.Icons.PUBLIC_ROUNDED, "#5E35B1"), f"You own {n} world{'s' if n != 1 else ''} already" if n else "Your own galaxy",
                              "Every success adds a world to your own galaxy." + ("" if n else " Your first entry gives you the first one.")))
            if n:
                lines.append(my.worlds_strip(worlds))
            lines += [line(sign(ft.Icons.LOCAL_FIRE_DEPARTMENT_ROUNDED, "#EF6C00"), "Your streak on Home", "Write your money down every day, and watch the days add up."),
                      line(sign(ft.Icons.SAVINGS_ROUNDED, "#2E8B57"), "Savings challenges", "A little every day, 52 weeks and more. They are in Tools."),
                      line(sign(ft.Icons.FLAG_CIRCLE_ROUNDED, "#1E88E5"), "The money of the world", f"Your own sign is {countries.money().sign}; for another country, look in Settings. What dollars, pounds and others cost today is in Tools.")]
            if widget["it"] is not None:
                lines.append(line(sign(ft.Icons.WIDGETS_ROUNDED, "#B8860B"), "A widget for your phone's screen", "Safe to spend today, the rates, and what comes next, in front of a living galaxy. It is in Tools."))
            if saved_theme not in ("dark", "light"):
                lines.append(line(sign(ft.Icons.NIGHTLIGHT_ROUNDED, "#3949AB"), "The night galaxy is the new look", "Do you prefer it bright? Tap the moon at the top."))
            show_dialog(ft.AlertDialog(
                scrollable=True, modal=True, bgcolor="#FFFFFF",
                title=ft.Text("New name, new worlds", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                content=ft.Container(ft.Column(lines, spacing=14, tight=True), width=300),
                actions=[ft.TextButton("My galaxy", on_click=to_galaxy, style=ft.ButtonStyle(color=PURPLE_TEXT)),
                         ft.ElevatedButton("Got it", on_click=close, style=ft.ButtonStyle(bgcolor="#2E8B57", color="white"))],
                actions_alignment=ft.MainAxisAlignment.END,
            ))
            redraw()

        async def tell_records_came_back():
            """On a new phone, or after the app was deleted: the phone put the records back from its Google account. Said once."""
            back = (phone_copy.notes(_android_activity) or {}).get("came_back") if on_android(page) else None
            if back is None or await prefs.get("came_back_told") == back.isoformat():
                return False
            await prefs.set("came_back_told", back.isoformat())
            entries = await load_transactions()
            newest = max((t.get("date", "") for t in entries), default="")

            async def good(ev):
                page.pop_dialog()
                if alarms["phone"] is not None and await handed_over():
                    request_notify_permission()  # the saved settings say that it was asked for: on the other phone
            show_dialog(ft.AlertDialog(
                scrollable=True, modal=True, bgcolor="#FFFFFF", title=ft.Text("Welcome back!", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                content=ft.Container(ft.Text("Your records are here again. Your phone had a copy of them in your Google account." + (f" The newest entry is from {habit_pages.short_day(datetime.date.fromisoformat(newest[:10]))}." if len(newest) >= 10 else ""), color=DARK_TEXT, size=14), width=300),
                actions=[ft.ElevatedButton("Good", on_click=good, style=ft.ButtonStyle(bgcolor="#2E8B57", color="white"))], actions_alignment=ft.MainAxisAlignment.END))
            redraw()
            return True

        came_for = {"at": -999.0}  # when a notification or the widget was tapped that leads to a page

        async def maybe_show_reminders_popup():
            """Once a day, when the app is opened, list anything urgent. True when there was something. Whoever comes for
            something else, from a notification or the widget, sees that first, and the list the next time."""
            try:
                if lock_state["locked"] or build_gen["n"] != my_gen or time.monotonic() - came_for["at"] < 30:
                    return
                today_s = datetime.date.today().isoformat()
                if await prefs.get("reminders_shown_on") == today_s:
                    return
                urgent = [r for r in await compute_reminders() if r["urgent"]]
                if not urgent:
                    return
                if await prefs.get("hide_amounts") == "1":
                    for r in urgent:
                        r["title"], r["sub"] = hide_amounts_in(r["title"]), hide_amounts_in(r["sub"])
                await prefs.set("reminders_shown_on", today_s)
                show_dialog(ft.AlertDialog(
                    scrollable=True, modal=True, bgcolor="#FFFFFF",
                    title=ft.Text("Reminders", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                    content=ft.Container(
                        content=ft.Column(
                            [ft.Row([ft.Icon(r["icon"], color="#C62828", size=20),
                                     ft.Column([ft.Text(r["title"], color=PURPLE_TEXT, size=14, weight=ft.FontWeight.BOLD),
                                                ft.Text(r["sub"], color=DARK_TEXT, size=12)], spacing=0, tight=True, expand=True)],
                                    spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER) for r in urgent[:6]],
                            tight=True, spacing=12,
                        ),
                        width=300,
                    ),
                    actions=[ft.TextButton("OK", on_click=lambda e: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT))],
                    actions_alignment=ft.MainAxisAlignment.END,
                ))
                redraw()
                return True
            except Exception:
                pass

        # -------------------- MONTH-END TO-DO LIST --------------------
        # A simple checklist of what you plan to do with this month's money (pay rent, send money home,
        # buy foodstuff...). Each item belongs to a month; unfinished ones can be brought into the next.
        TODO_KEY = "month_todos"
        MAX_TODOS = 30

        def month_key(d=None):
            d = d or datetime.date.today()
            return f"{d.year:04d}-{d.month:02d}"

        async def load_todos():
            try:
                raw = await prefs.get(TODO_KEY)
                items = json.loads(raw) if raw else []
                return [t for t in items if isinstance(t, dict) and t.get("id")] if isinstance(items, list) else []
            except Exception:
                return []

        async def save_todos(items):
            # Keep this month and the two before it; older lists are no longer shown anywhere.
            # (What you have planned in the calendar for a later month stays as well.)
            today_d = datetime.date.today()
            oldest = month_key(datetime.date(*prev_month(*prev_month(today_d.year, today_d.month)), 1))
            await prefs.set(TODO_KEY, json.dumps([t for t in items if str(t.get("month") or "") >= oldest]))

        def todo_amount(t):
            try:
                return max(float(t.get("amount", 0) or 0), 0.0)
            except (TypeError, ValueError):
                return 0.0

        TODO_STOP_WORDS = {
            "pay", "paid", "payment", "send", "sent", "money", "buy", "bought", "the", "for", "and", "with",
            "from", "month", "monthly", "this", "that", "my", "our", "your", "fee", "fees", "charge", "charges",
            "transfer", "trf", "naira", "ngn", "debit", "credit", "alert", "account", "acct", "bank", "amount",
            "balance", "bal", "date", "time", "via", "ref", "txn", "transaction", "plus", "own", "new",
        }

        def todo_words(text):
            return {w for w in re.findall(r"[a-z0-9]+", (text or "").lower())
                    if len(w) >= 3 and w not in TODO_STOP_WORDS and not w.isdigit()}

        async def auto_tick_todos(new_txns):
            """Bank alerts (personal build): when a debit matches an open to-do of this month, by its
            words (e.g. "rent", "DSTV") or by the exact planned amount, tick that to-do as done.
            Only payments made this month, on or after the day the to-do was written, count: an old
            SMS from the inbox must never tick today's list.
            Returns the names of the to-dos that were ticked."""
            this_key = month_key()
            debits = [t for t in new_txns if t.get("type") == "expense" and str(t.get("date", ""))[:7] == this_key]
            if not debits:
                return []
            items = await load_todos()
            open_items = [t for t in items if t.get("month") == this_key and not t.get("done")]
            if not open_items:
                return []
            ticked = []
            for txn in debits:
                desc_words = todo_words(txn.get("_desc", "") + " " + txn.get("note", ""))
                desc_low = (txn.get("_desc", "") + " " + txn.get("note", "")).lower()
                try:
                    amount = float(txn.get("amount", 0) or 0)
                except (TypeError, ValueError):
                    amount = 0.0
                best, best_score = None, 0
                for t in open_items:
                    if t.get("done") or str(txn.get("date", "")) < str(t.get("created") or "")[:10]:
                        continue
                    words = todo_words(t.get("text", ""))
                    word_hit = any(w in desc_words or (len(w) >= 4 and w in desc_low) for w in words)
                    planned = todo_amount(t)
                    amount_hit = planned > 0 and abs(amount - planned) <= max(1.0, planned * 0.005)
                    score = (2 if word_hit else 0) + (1 if amount_hit else 0)
                    if score > best_score:
                        best, best_score = t, score
                if best is not None:
                    best["done"] = True
                    best["auto_done"] = {"note": txn.get("note", "")[:60], "amount": amount,
                                         "date": txn.get("date", "")}
                    ticked.append(best.get("text", ""))
            if ticked:
                await save_todos(items)
            return ticked

        def reminder_todos(items):
            """Items that can still remind: not done, not brought over into a newer month, and not an
            older copy of something already on this month's list."""
            this_key = month_key()
            current = {t.get("text", "").strip().lower() for t in items if t.get("month") == this_key}
            return [t for t in items if not t.get("done") and not t.get("carried")
                    and (str(t.get("month") or "") >= this_key or t.get("text", "").strip().lower() not in current)]

        def todo_due(t):
            """The reminder date/time of a to-do item, or None."""
            try:
                return datetime.datetime.fromisoformat(t.get("due") or "")
            except Exception:
                return None

        def fmt_due(dt):
            time_s = dt.strftime("%I:%M %p").lstrip("0")
            return f"{dt.strftime('%d %b').lstrip('0')}, {time_s}"

        def open_todo_dialog(item=None, day=None):
            editing = item is not None
            current = item or {}
            text_field = dlg_field(value=current.get("text", ""), hint_text="e.g. Pay rent", max_length=50,
                                   capitalization=ft.TextCapitalization.SENTENCES, autofocus=not editing)
            text_field.on_change = with_length_warning(text_field, 50)
            amount_val = todo_amount(current)
            amount_field = dlg_field(value=f"{amount_val:.0f}" if amount_val else "", hint_text=f"e.g. {countries.example(50_000)} (optional)",
                                     keyboard_type=ft.KeyboardType.NUMBER, max_length=15)
            amount_field.on_change = with_length_warning(amount_field, 15)
            error_text = ft.Text("", color="red", size=12)
            busy = {"v": False}

            # Reminder: an optional date and time. When it comes, the app shows a phone notification.
            start_due = todo_due(current) or (datetime.datetime.combine(day, datetime.time(9, 0)) if day else None)
            due_state = {"date": start_due.date() if start_due else None,
                         "time": start_due.time() if start_due else datetime.time(9, 0)}
            no_date_label = "Pick a date (optional)"
            date_text = ft.Text("", color="#4B0082", size=12, weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER)
            time_text = ft.Text("", color="#4B0082", size=12, weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER)
            time_button = ft.ElevatedButton(content=ft.Container(content=time_text, width=80),
                                            on_click=lambda e: show_dialog(time_picker),
                                            style=ft.ButtonStyle(bgcolor="#FFD700"))
            clear_button = ft.TextButton("Clear", on_click=lambda e: clear_due(), style=ft.ButtonStyle(color=PURPLE_TEXT))

            def show_due():
                d = due_state["date"]
                date_text.value = d.strftime("%a %d %b %Y") if d else no_date_label
                time_text.value = due_state["time"].strftime("%I:%M %p").lstrip("0")
                time_button.visible = d is not None
                clear_button.visible = d is not None

            def clear_due():
                due_state["date"] = None
                show_due()
                redraw()

            def on_date_picked(e):
                picked = e.control.value
                if picked:
                    due_state["date"] = picked_to_date(picked)
                    show_due()
                    request_notify_permission()
                    redraw()

            def on_time_picked(e):
                picked = e.control.value
                if isinstance(picked, datetime.time):
                    due_state["time"] = picked.replace(second=0, microsecond=0)
                    show_due()
                    redraw()

            date_picker = ft.DatePicker(
                value=datetime.datetime.combine(due_state["date"], datetime.time(12, 0))
                if due_state["date"] and due_state["date"] >= datetime.date.today() else None,
                first_date=datetime.datetime.now() - datetime.timedelta(days=1),
                last_date=datetime.datetime.now() + datetime.timedelta(days=400),
                on_change=on_date_picked,
            )
            time_picker = ft.TimePicker(value=due_state["time"], on_change=on_time_picked,
                                        help_text="Remind me at")
            show_due()

            async def save_item(e):
                if busy["v"]:
                    return
                text = (text_field.value or "").strip()
                amount = 0.0
                if (amount_field.value or "").strip():
                    try:
                        amount = to_number(amount_field.value, required=True)
                    except (ValueError, TypeError):
                        amount = -1.0
                if not text:
                    error_text.value = "Write what you want to do."
                elif amount < 0:
                    error_text.value = "Enter the amount as a number, or leave it empty."
                else:
                    error_text.value = ""
                items = await load_todos()
                this_month = max(month_key(), month_key(due_state["date"])) if day and due_state["date"] else month_key()
                if not error_text.value and not editing and \
                        len([t for t in items if t.get("month") == this_month]) >= MAX_TODOS:
                    error_text.value = f"You can keep up to {MAX_TODOS} items a month. Delete one first."
                if error_text.value:
                    redraw()
                    return
                busy["v"] = True
                due = ""
                if due_state["date"]:
                    due = datetime.datetime.combine(due_state["date"], due_state["time"]).isoformat(timespec="minutes")
                if editing:
                    for t in items:
                        if t.get("id") == current.get("id"):
                            if t.get("due", "") != due:
                                t["notified"] = False  # new time: remind again
                            t.update({"text": text, "amount": amount, "due": due})
                else:
                    items.append({"id": new_ajo_id(), "text": text, "amount": amount, "done": False,
                                  "month": this_month, "created": datetime.date.today().isoformat(),
                                  "due": due, "notified": False})
                await save_todos(items)
                page.pop_dialog()
                await refresh_open_page()
                if due:
                    request_notify_permission()
                    asyncio.create_task(check_todo_reminders())

            async def delete_item(e):
                if busy["v"]:
                    return
                page.pop_dialog()
                open_todo_delete_dialog(current)

            actions = [ft.TextButton("Cancel", on_click=lambda e: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT))]
            if editing:
                actions.append(ft.TextButton("Delete", on_click=delete_item, style=ft.ButtonStyle(color="#C62828")))
            actions.append(ft.ElevatedButton("Save" if editing else "Add", on_click=save_item,
                                             style=ft.ButtonStyle(bgcolor="#2E8B57", color="white")))
            show_dialog(ft.AlertDialog(
                scrollable=True, modal=True, bgcolor="#FFFFFF",
                title=ft.Text("Edit to-do" if editing else "New to-do", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                content=ft.Container(
                    content=ft.Column(
                        [
                            ft.Text("What do you want to do with this month's money?" if day is None else "What do you want to do on that day?", color=DARK_TEXT, size=12),
                            field_with_caption("To-do", text_field, on_white=True),
                            field_with_caption(f"Amount ({SIGN}), optional", amount_field, on_white=True),
                            ft.Text("Remind me on", color=PURPLE_TEXT, size=12, weight=ft.FontWeight.BOLD),
                            ft.Row(
                                [
                                    ft.ElevatedButton(content=ft.Container(content=date_text, width=150),
                                                      on_click=lambda e: show_dialog(date_picker),
                                                      style=ft.ButtonStyle(bgcolor="#FFD700")),
                                    time_button,
                                    clear_button,
                                ],
                                spacing=6, wrap=True, run_spacing=6,
                            ),
                            ft.Text("Your phone reminds you at that time if the app is still open. If not, you see it when you next open the app."
                                    if alarms["phone"] is None else
                                    f"Your phone reminds you at that time{alarms['phone'].late}, even when the app is closed.", color="#666666", size=11),
                            error_text,
                        ],
                        tight=True, spacing=12,
                    ),
                    width=300,
                ),
                actions=actions,
                actions_alignment=ft.MainAxisAlignment.END,
            ))

        TODO_CATEGORY_HINTS = [
            ("Fee", ("school fee", "tuition", "levy", "dues")),
            ("Housing", ("rent", "house", "landlord", "apartment", "agent", "caution fee")),
            ("Food", ("food", "market", "rice", "beans", "garri", "yam", "provision", "grocer", "meat", "fish", "bread", "lunch",
                      "breakfast", "dinner", "restaurant", "suya", "drinks")),
            ("Transport", ("transport", "fuel", "petrol", "diesel", "uber", "bolt", "indrive", "bus", "fare", "car", "taxi", "okada", "keke", "danfo",
                           "brt", "flight", "parking")),
            ("Airtime/Data", ("airtime", "data", "recharge", "top up", "topup", "mtn", "glo", "airtel", "9mobile")),
            ("Utilities", ("light", "nepa", "electric", "prepaid", "water", "dstv", "gotv", "startimes",
                           "internet", "wifi", "gas", "waste")),
            ("Health", ("hospital", "drug", "medic", "pharmacy", "clinic", "health", "hmo")),
            ("Entertainment", ("netflix", "showmax", "cinema", "party", "outing", "spotify", "movie")),
            ("Fee", ("fees",)),
        ]

        def guess_todo_category(text):
            low = (text or "").lower()

            def says(word):
                # Short words must stand alone: "business" is not a bus, "card" is not a car.
                return re.search(rf"\b{re.escape(word)}" + (r"s?\b" if len(word) <= 4 else ""), low) is not None
            for cat, words in TODO_CATEGORY_HINTS:
                if cat in CATEGORY_OPTIONS and any(says(w) for w in words):
                    return cat
            return "Other"

        def open_todo_delete_dialog(item):
            """Before a to-do is deleted, offer to record its amount as an expense in Money Tracker."""
            text = item.get("text", "")
            amount = todo_amount(item)
            busy = {"v": False}

            async def remove(add_expense, category=None):
                if busy["v"]:
                    return
                busy["v"] = True
                if add_expense:
                    transactions = await transactions_for_change()
                    if transactions is None:
                        busy["v"] = False
                        return
                    transactions.insert(0, {
                        "type": "expense",
                        "category": category or "Other",
                        "amount": amount,
                        "charge": 0.0,
                        "note": text[:60],
                        "date": datetime.date.today().isoformat(),
                        "time": datetime.datetime.now().strftime("%H:%M"),
                    })
                    await save_transactions(transactions[:10000])
                items = await load_todos()
                await save_todos([t for t in items if t.get("id") != item.get("id")])
                page.pop_dialog()
                await refresh_home_ui()
                redraw()
                if add_expense:
                    snack(f"Added {fmt_money(amount, 0)} to your expenses ({category}) and removed the to-do.",
                          color="#2E8B57", seconds=3)
                else:
                    snack("To-do deleted.", color="#2E8B57", seconds=3)

            def cancel(e):
                page.pop_dialog()

            async def just_delete(e):
                await remove(False)

            async def add_and_delete(e):
                await remove(True, category_state["value"])

            category_state = {"value": "Other"}
            if amount <= 0:
                # Nothing to record: just make sure the delete was meant.
                show_dialog(ft.AlertDialog(
                    modal=True, bgcolor="#FFFFFF",
                    title=ft.Text("Delete this to-do?", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                    content=ft.Text(f"“{text}” will be removed from your list.", color=DARK_TEXT),
                    actions=[
                        ft.TextButton("Cancel", on_click=cancel, style=ft.ButtonStyle(color=PURPLE_TEXT)),
                        ft.ElevatedButton("Delete", on_click=just_delete,
                                          style=ft.ButtonStyle(bgcolor="#C62828", color="white")),
                    ],
                    actions_alignment=ft.MainAxisAlignment.END,
                ))
                return

            category_picker, category_state = build_category_picker(guess_todo_category(text))
            show_dialog(ft.AlertDialog(
                scrollable=True, modal=True, bgcolor="#FFFFFF",
                title=ft.Text("Add it to your expenses?", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                content=ft.Container(
                    content=ft.Column(
                        [
                            ft.Container(
                                content=ft.Row(
                                    [ft.Icon(ft.Icons.CHECKLIST_ROUNDED, color=PURPLE_TEXT, size=20),
                                     ft.Text(text, color=PURPLE_TEXT, weight=ft.FontWeight.BOLD, size=15, expand=True),
                                     ft.Text(fmt_money(amount, 0), color="#C62828", weight=ft.FontWeight.W_800, size=15)],
                                    spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                ),
                                padding=12, border_radius=12, bgcolor="#F3E9FF",
                            ),
                            ft.Text("Did you spend this money? Before this to-do is deleted, you can record it "
                                    "as an expense in Money (dated today).", color=DARK_TEXT, size=13),
                            ft.Text("Category", color=PURPLE_TEXT, size=12, weight=ft.FontWeight.BOLD),
                            category_picker,
                        ],
                        tight=True, spacing=12,
                    ),
                    width=300,
                ),
                actions=[
                    ft.ElevatedButton("Yes, add to expenses",
                                      on_click=add_and_delete,
                                      style=ft.ButtonStyle(bgcolor="#2E8B57", color="white")),
                    ft.TextButton("No, just delete", on_click=just_delete,
                                  style=ft.ButtonStyle(color="#C62828")),
                    ft.TextButton("Cancel", on_click=cancel, style=ft.ButtonStyle(color=PURPLE_TEXT)),
                ],
                actions_alignment=ft.MainAxisAlignment.END,
            ))

        # -------------------- REMINDERS, ALSO WHILE THE APP IS CLOSED --------------------
        # The phone itself keeps the alarms (phone_alarms.py): a reminder comes with the app closed, and also after a restart
        # or an update. Where that doesn't work, the app looks at the clock every minute while it is open.
        ALARM_KEYS = ("month_todos", "debts", "ajo_groups", "ajo_live", "hide_amounts", "evening_question", "quiet_days", "challenges", "reminder_ring", "weather_now", "weather_town", "weather_unit", "weather_morning", "weather_hot", "news_days",  # a change here changes the alarms
                      *(f"money_transactions_{n}" for n in range(1, PROFILE_COUNT + 1)))
        alarms = {"phone": None, "known": {}, "task": None, "at": 0.0, "open": "", "evening": False, "ring": False}  # evening: is the evening question on. ring: 20 seconds, not one short sound

        def alarm_id(key):
            return zlib.crc32(key.encode("utf-8")) & 0x7FFFFFFF

        TEST_ALARM = alarm_id("test")

        def alarm_parts(reminder):
            """How a reminder looks in the notification shade, and what it tells the app when something is tapped or typed there
            (see take_taps in phone_alarms.py)."""
            todo, day = reminder.get("todo", ""), reminder.get("day", "")
            button = {"text": "Done", "say": f"done:{todo}"} if todo else {"text": reminder["nothing"], "say": f"quiet:{day}"} if day else None
            answer = {"text": "Answer", "hint": one_line.example(), "say": f"spent:{day}", "thanks": "Got it. Open the app to see it", "opens": "Money Tracker"} if day else None
            return {"title": reminder["title"], "body": reminder["body"], "opens": reminder["page"], "button": button, "answer": answer, "ring": alarms["ring"], "until": reminder.get("until")}

        async def handed_over():
            """{reminder: time} of what the phone was asked to show."""
            try:
                return dict(json.loads(await prefs.get("phone_alarms") or "{}"))
            except Exception:
                return {}

        async def set_phone_alarms():
            """Gives the phone every reminder that is still to come, and takes back the ones that no
            longer count (ticked, paid, deleted or moved)."""
            phone = alarms["phone"]
            now = datetime.datetime.now()
            if not await prefs.get("alarms_since"):
                await prefs.set("alarms_since", now.isoformat())  # from now on the phone writes down when a reminder came
            lists = (reminder_todos(await load_todos()), await load_debts(), await load_ajo_groups())
            show_amounts = (await prefs.get("hide_amounts")) != "1"
            alarms["evening"] = bool((await my.evening())["on"])
            alarms["ring"] = (await prefs.get("reminder_ring")) == "1"
            # (A phone can be late: an alarm of the last hour may still be about to come, so it is left alone.)
            lately, fast = now - habits.PATIENCE, time.time() * 1000 - live_ui["it"].now() if live_ui["it"] else 0
            recent = logic.phone_reminders(*lists, lately, show_amounts, me=await names_in_groups()) + logic.draw_reminders(lists[2], await known_live(), lately, fast) + await my.coming_questions(now, show_amounts, lately) + await my_weather.coming_rain(lately) + await coming_news(lately) + await coming_papers(lately)
            waiting = await phone.get_pending()
            for n in waiting - {alarm_id(r["key"]) for r in recent} - {TEST_ALARM}:
                await phone.cancel(n)
                alarms["known"].pop(n, None)
            exact = await phone.can_schedule_exact_alarms()
            for r in recent:
                # The phone never showed the question of this evening (some throw alarms away when an app is swiped off the
                # list): you are here now, so it comes ten minutes later, unless you write something down.
                if r["key"].startswith("evening:") and alarm_id(r["key"]) in waiting and now - r["when"] > datetime.timedelta(minutes=1 if exact else 12):
                    r["when"] = now + datetime.timedelta(minutes=10)
            coming = [r for r in recent if r["when"] > now + datetime.timedelta(seconds=15)]
            for r in coming:
                # Everything is handed over again each time the app starts: a phone that force-stops
                # apps throws their alarms away without telling.
                n, sign = alarm_id(r["key"]), (r["when"], r["title"], r["body"], exact, alarms["ring"])
                if n not in waiting or alarms["known"].get(n) != sign:
                    await phone.schedule(n, when=r["when"], **alarm_parts(r))
                    alarms["known"][n] = sign
            oldest, now_s = (now - datetime.timedelta(days=60)).isoformat(), now.isoformat()
            handed = {k: v for k, v in (await handed_over()).items() if oldest < v <= now_s}
            handed.update({r["key"]: r["when"].isoformat(timespec="minutes") for r in coming})
            await prefs.set("phone_alarms", json.dumps(handed))
            if coming and not lock_state["locked"] and not await prefs.get("notify_asked"):
                await prefs.set("notify_asked", "1")
                request_notify_permission()

        async def evening_news(now):
            """What became of the last evening question (see habits.last_evening), and when the next one comes."""
            phone, evening = alarms["phone"], await my.evening()
            if phone is None:
                return None, None
            days = {(now.date() - k * habits.DAY).isoformat(): None for k in (0, 1)}
            for d in days:
                days[d] = alarm_id(f"evening:{d}")
            came, waiting, handed = phone.came(), await phone.get_pending(), await handed_over()
            since = await prefs.get("alarms_since") or ""
            written = {d for d in await all_days() if d < since[:10]} | await own_days()
            last = habits.last_evening(now, evening["hour"], evening["minute"], {d: datetime.datetime.fromisoformat(handed[f"evening:{d}"]) for d in days if f"evening:{d}" in handed},
                                       {d: came[n] for d, n in days.items() if n in came}, {d for d, n in days.items() if n in waiting}, written, since)
            coming = await my.coming_questions(now)
            return last, coming[0]["when"] if coming else None

        async def sync_when_quiet():
            while build_gen["n"] == my_gen:
                wait, stamp = alarms["at"] - time.monotonic(), alarms["at"]
                if wait > 0:
                    await asyncio.sleep(wait)
                    continue
                try:
                    await asyncio.wait_for(set_phone_alarms(), timeout=40)
                except Exception as ex:
                    remember_problem("Reminders", ex)
                if alarms["at"] == stamp:
                    return

        def alarms_changed(key=None):
            """Something that has a date was saved: hand the new list to the phone."""
            if alarms["phone"] is None or build_gen["n"] != my_gen or (key is not None and key not in ALARM_KEYS):
                return
            if key is not None and key.startswith("money_transactions_") and not alarms["evening"]:
                return  # an entry in Money only matters to the evening question
            alarms["at"] = time.monotonic() + 0.3
            if alarms["task"] is None or alarms["task"].done():
                alarms["task"] = asyncio.create_task(sync_when_quiet())

        async def ring_now(n, reminder):
            phone = alarms["phone"]
            if phone is not None:
                try:
                    await asyncio.wait_for(phone.cancel(n), timeout=5)
                    await asyncio.wait_for(phone.show(n, **alarm_parts(reminder)), timeout=5)
                    return
                except Exception:
                    pass
            native_notify(reminder["title"], reminder["body"], notif_id=n)

        async def reminder_opens(name):
            name, _, gid = name.partition(":")  # "Ajo Groups:1790000000001" comes from a notice about a live group, "Weather:6.47,3.28" from one about rain
            if gid and name == "Weather":
                await my_weather.show(gid)
            elif gid and name == "Document":
                those = await documents()
                those.open, those.side = gid, 0
            elif gid and any(g["id"] == gid for g in await load_ajo_groups()):
                await save_active_ajo_id(gid)
            if name not in PAGES and name != "Add" or build_gen["n"] != my_gen:
                return
            if lock_state["locked"]:
                alarms["open"] = name
            elif not ajo_draw_overlay_container.visible:
                await open_from_reminder(name)

        async def open_from_reminder(name):
            """"Add" is the window behind the + button: the evening question leads there."""
            if name != "Add":
                await open_page(name)
            elif not window_open():
                await open_add_sheet()

        async def reminder_answered(words):
            """"done:1790000": a to-do is done. "quiet:2026-12-26": nothing was spent that day."""
            kind, _, what = str(words).partition(":")
            if build_gen["n"] != my_gen or not what:
                return
            if kind == "done":
                await toggle_todo(what, True)
            elif kind == "quiet" and re.fullmatch(r"\d{4}-\d\d-\d\d", what):
                await my.mark_quiet(what)
                await refresh_if_open("Home", "Challenges", "My Week")

        async def what_was_tapped():
            """The phone keeps what was tapped or typed in a reminder, and what was tapped on the widget, until the app looks."""
            phone, answers = alarms["phone"], []
            try:
                if phone is not None:
                    opens, answers = phone.take_taps()
                elif widget["it"] is not None:
                    opens = widget["it"].page_asked_for()
                else:
                    return
            except Exception as ex:
                remember_problem("Reminders", ex)
                return
            for words in answers:
                if not words.startswith("spent:"):
                    await reminder_answered(words)
            typed = [words for words in answers if words.startswith("spent:")]
            if typed:
                try:
                    await write_answers(typed)
                except Exception as ex:
                    remember_problem("Answer", ex)
            if opens:
                came_for["at"] = time.monotonic()
                await reminder_opens(opens)
            await show_answers()

        # ---- the evening question, answered in the notification: "lunch 1500, bus 300"
        typed_answers = []  # [(day, what was typed, the new entries, words without an amount)], until it was shown

        async def words_to_entries(text, kind, day, clock=None):
            """(new entries, words without an amount, was "nothing" the answer): see one_line.py."""
            line = one_line.read(text, kind)
            learned = one_line.learn(await load_transactions()) if line.entries else None
            out = []
            for e in line.entries:
                entry = {"type": e["type"], "category": one_line.category(e["note"], e["type"], CATEGORY_OPTIONS, learned, guess_todo_category), "amount": e["amount"], "charge": 0.0, "note": e["note"], "date": day}
                out.append({**entry, "time": clock} if clock else entry)
            return out, line.left, line.nothing

        async def write_answers(typed):
            for words in typed:
                _kind, day, at, text = words.split(":", 3)
                if not re.fullmatch(r"\d{4}-\d\d-\d\d", day):
                    continue
                when = datetime.datetime.fromtimestamp(int(at) / 1000)
                entries, left, nothing = await words_to_entries(text, "expense", day, when.strftime("%H:%M") if when.date().isoformat() == day else None)
                if nothing:
                    await my.mark_quiet(day)
                    continue
                if entries and not await save_new_entries(entries):
                    left, entries = [text], []  # it could not be saved: nothing of it gets lost
                typed_answers.append((day, text, entries, left))

        async def show_answers():
            """A small window: this is what I made of your answer. Each entry can be taken out again."""
            if not typed_answers or lock_state["locked"] or build_gen["n"] != my_gen:
                return
            answers = list(typed_answers)
            typed_answers.clear()
            hidden = (await prefs.get("hide_amounts")) == "1"
            mask = hide_amounts_in if hidden else (lambda t: t)
            saved = await load_transactions()
            body = ft.Column([], spacing=10, tight=True)

            def undo(entry):
                async def go(e):
                    full = await transactions_for_change()
                    if full is None or entry not in full:
                        return
                    full.remove(entry)
                    if await save_transactions(full):
                        for a in answers:
                            if entry in a[2]:
                                a[2].remove(entry)
                        paint()
                        redraw()
                        await money_changed()
                return go

            def later(day, words):
                async def go(e):
                    page.pop_dialog()
                    await open_add_sheet(day=None if day == datetime.date.today().isoformat() else datetime.date.fromisoformat(day), note=words)
                return go

            def paint():
                body.controls = []
                for day, text, entries, left in answers:
                    name = day_name(day)
                    body.controls.append(ft.Text(f"{name}: \u201C{re.sub(r'[0-9]', '•', text) if hidden else text}\u201D", color="#666666", size=12))
                    for t in entries:
                        twin = next((x for x in saved if x is not t and x != t and habits.from_a_bank(x) and x.get("date") == t["date"] and x.get("type") == t["type"] and abs(float(x.get("amount") or 0) - t["amount"]) < 0.005), None)
                        body.controls.append(ft.Row([
                            ft.Icon(category_icon(t["category"]), size=22, color=category_colour(t["category"])),
                            ft.Column([ft.Text(t["note"] or t["category"], size=14, color=DARK_TEXT, weight=ft.FontWeight.BOLD, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS),
                                       ft.Text(t["category"] if twin is None else "The same amount is there from your bank" + (f", {clock_of(twin)}" if clock_of(twin) else ""), size=12, color="#666666" if twin is None else "#C62828")], spacing=0, tight=True, expand=True),
                            ft.Text(("+ " if t["type"] == "income" else "") + mask(naira(t["amount"])), size=14, color="#2E8B57" if t["type"] == "income" else DARK_TEXT, weight=ft.FontWeight.BOLD),
                            ft.IconButton(ft.Icons.DELETE_OUTLINE_ROUNDED, icon_size=20, icon_color="#C62828", on_click=undo(t), tooltip="Take it out again")], spacing=8))
                    for words in left:
                        body.controls.append(ft.Row([ft.Icon(ft.Icons.HELP_OUTLINE_ROUNDED, size=22, color="#EF6C00"),
                                                     ft.Text(f"{words}: no amount", size=13, color=DARK_TEXT, expand=True, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS),
                                                     ft.TextButton("Add it", on_click=later(day, words), style=ft.ButtonStyle(color=PURPLE_TEXT))], spacing=8))
                    if not entries and not left:
                        body.controls.append(ft.Text("Nothing of it is written down.", color=DARK_TEXT, size=13))
            paint()
            await refresh_open_page()
            show_dialog(ft.AlertDialog(
                scrollable=True, modal=True, bgcolor="#FFFFFF", title=ft.Text("Written down from your answer" if any(a[2] for a in answers) else "Your answer", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                content=ft.Container(body, width=300),
                actions=[ft.ElevatedButton("OK", on_click=lambda e: page.pop_dialog(), style=ft.ButtonStyle(bgcolor="#2E8B57", color="white"))], actions_alignment=ft.MainAxisAlignment.END))

        def start_phone_alarms():
            if not on_android(page):
                return
            alarms["phone"] = phone_alarms.for_this_app(_android_activity, lambda ex: remember_problem("Reminders", ex), may_ask=is_personal_build())
            if alarms["phone"] is not None:
                alarms_changed()

        async def choose_reminder_sound(e=None):
            """One short sound, or a ring of 20 seconds."""
            ring = (await prefs.get("reminder_ring")) == "1"
            playing = {"on": False}

            async def quiet_again():
                if playing["on"]:
                    playing["on"] = False
                    try:
                        await sounds["reminder_ring"].pause()
                    except Exception:
                        pass

            async def listen(ev):
                if playing["on"]:
                    await quiet_again()
                else:
                    try:
                        load_draw_sounds((("reminder_ring", 1),))
                        await sounds["reminder_ring"].play(ft.Duration(milliseconds=0))
                        playing["on"] = True
                    except Exception as ex:
                        remember_problem("Ring", ex)

            def pick(value):
                async def go(ev):
                    page.pop_dialog()
                    await quiet_again()
                    await prefs.set("reminder_ring", "1" if value else "0")
                    await refresh_if_open("Settings")
                    snack("Reminders ring for 20 seconds now." if value else "Reminders make one short sound now.", color="#2E8B57")
                return go

            async def close(ev):
                page.pop_dialog()
                await quiet_again()

            def choice(value, icon, colour, title, text):
                on = ring == value
                return ft.Container(ft.Row([ft.Icon(icon, color=colour, size=26), ft.Column([ft.Text(title, size=15, color=PURPLE_TEXT, weight=ft.FontWeight.BOLD), ft.Text(text, size=12, color=DARK_TEXT)], spacing=0, tight=True, expand=True),
                                            ft.Icon(ft.Icons.CHECK_CIRCLE_ROUNDED if on else ft.Icons.RADIO_BUTTON_UNCHECKED_ROUNDED, color="#2E8B57" if on else "#9E9E9E", size=22)], spacing=12),
                                    on_click=pick(value), ink=True, border_radius=12, bgcolor="#F3E9FF", padding=12)
            show_dialog(ft.AlertDialog(
                scrollable=True, modal=True, bgcolor="#FFFFFF", title=ft.Text("How shall reminders sound?", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                content=ft.Container(ft.Column([
                    choice(False, ft.Icons.NOTIFICATIONS_ROUNDED, "#1E88E5", "One short sound", "Like a message"),
                    choice(True, ft.Icons.NOTIFICATIONS_ACTIVE_ROUNDED, "#EF6C00", "They ring", "For 20 seconds, as loud as a call"),
                    ft.TextButton(content=ft.Row([ft.Icon(ft.Icons.PLAY_CIRCLE_ROUNDED, color="#EF6C00", size=22), ft.Text("Listen to the ring", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD)], spacing=8, tight=True), on_click=listen),
                    ft.Text("To stop a ring, swipe the reminder away. When your phone is on silent, it stays silent.", color="#666666", size=12)], spacing=10, tight=True), width=300),
                actions=[ft.TextButton("Close", on_click=close, style=ft.ButtonStyle(color=PURPLE_TEXT))], actions_alignment=ft.MainAxisAlignment.END))

        async def reminder_rows():
            """Settings: is the phone letting the reminders through?"""
            phone = alarms["phone"]
            if phone is None:
                return []
            try:
                allowed = await phone.are_notifications_enabled()
                exact = await phone.can_schedule_exact_alarms()
            except Exception:
                return []

            async def open_phone_settings(e):
                try:
                    await phone.open_settings()
                except Exception:
                    snack("Open your phone's Settings, then Apps, then this app, then Notifications.", seconds=5)

            async def allow_exact(e):
                try:
                    await phone.request_exact_alarm_permission()
                except Exception:
                    snack("Open your phone's Settings, then Apps, then this app, and allow alarms.", seconds=5)

            async def try_it(e):
                ring = alarms["ring"] = (await prefs.get("reminder_ring")) == "1"
                try:
                    await phone.schedule(TEST_ALARM, when=datetime.datetime.now() + datetime.timedelta(seconds=20),
                                         **alarm_parts({"title": "It works", "body": "Your reminders come even when the app is closed.", "page": "Home"}))
                except Exception as ex:
                    friendly_error(f"Try a reminder: {type(ex).__name__}: {ex}")
                    return

                async def app_page(ev):
                    page.pop_dialog()
                    await open_app_page()
                comes = "your phone rings" if ring else "a notification comes, with one short sound"
                show_dialog(ft.AlertDialog(
                    scrollable=True, modal=True, bgcolor="#FFFFFF",
                    title=ft.Text("Now close the app", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                    content=ft.Container(ft.Column([
                        ft.Text(f"Close it fully and wait. In about 20 seconds {comes}." if exact
                                else f"Close it fully and wait, with the screen on. In a minute or two {comes}.", color=DARK_TEXT, size=14),
                        ft.Text(f"Nothing within {'two' if exact else 'ten'} minutes? Then your phone puts the app to sleep. Tap Battery below, "
                                "then Battery once more, and choose \"No restrictions\" (or \"Unrestricted\").", color="#666666", size=12),
                    ], tight=True, spacing=10), width=300),
                    actions=[ft.TextButton("Battery", on_click=app_page, style=ft.ButtonStyle(color=PURPLE_TEXT)), ft.ElevatedButton("OK", on_click=lambda ev: page.pop_dialog(), style=ft.ButtonStyle(bgcolor="#2E8B57", color="white"))],
                    actions_alignment=ft.MainAxisAlignment.END))

            async def open_evening(e):
                await my.open_evening()
            rows = [nav_row(ft.Icons.NOTIFICATIONS_ACTIVE_ROUNDED, "#81C784", "Reminders", "On. They come even when the app is closed", open_phone_settings) if allowed
                    else nav_row(ft.Icons.NOTIFICATIONS_OFF_ROUNDED, MONEY_RED, "Reminders are blocked", "Tap here and allow notifications for this app", open_phone_settings)]
            if not exact and phone.exact_can_be_allowed:
                rows.append(nav_row(ft.Icons.TIMER_ROUNDED, "#FFB74D", "Exactly on time", "Tap and allow it. Until then they can come a few minutes late", allow_exact))
            rows.append(nav_row(ft.Icons.VOLUME_UP_ROUNDED, "#CE93D8", "Sound", "They ring for 20 seconds, like a call" if (await prefs.get("reminder_ring")) == "1" else "One short sound. Tap to let them ring", choose_reminder_sound))
            evening = await my.evening()
            rows.append(nav_row(ft.Icons.LOCAL_FIRE_DEPARTMENT_ROUNDED, "#FFB74D", "Evening question", f"What did you spend? Every evening at {habit_pages.clock(evening['hour'], evening['minute'])}" if evening["on"] else "Off. Your phone can ask what you spent", open_evening))
            if allowed:
                rows.append(nav_row(ft.Icons.PLAY_CIRCLE_ROUNDED, "#64B5F6", "Try a reminder", f"It comes in {'20 seconds' if exact else 'a minute or two'}, with the app closed", try_it))
            return [panel(rows, spacing=8)]

        async def open_app_page():
            """This app in the phone's own settings: there is Battery, too."""
            try:
                await alarms["phone"].open_app_page()
            except Exception:
                snack("Open your phone's Settings, then Apps, then this app, then Battery.", seconds=6)

        todo_notify_state = {"running": False}

        async def check_todo_reminders():
            """A phone notification for each to-do whose time has come, unless the phone has rung by itself."""
            if todo_notify_state["running"]:
                return
            todo_notify_state["running"] = True
            try:
                items = await load_todos()
                now = datetime.datetime.now()
                due_now = [(t, todo_due(t)) for t in reminder_todos(items) if not t.get("notified") and todo_due(t) is not None and todo_due(t) <= now]
                if not due_now:
                    return
                handed, waiting = {}, set()
                if alarms["phone"] is not None:
                    handed = await handed_over()
                    waiting = await alarms["phone"].get_pending()
                hidden = (await prefs.get("hide_amounts")) == "1"
                changed = False
                for t, due in due_now:
                    key = f"todo:{t.get('id')}"
                    given = handed.get(key) == due.isoformat(timespec="minutes")
                    if given and alarm_id(key) in waiting and (now - due).total_seconds() < 120:
                        continue  # the phone is just about to ring
                    if not given or alarm_id(key) in waiting:
                        amt = todo_amount(t)
                        body = t.get("text", "") + (f" ({fmt_money(amt, 0)})" if amt and not hidden else "")
                        if (now - due).total_seconds() > 3600:
                            body += f". It was due {fmt_due(due)}."
                        await ring_now(alarm_id(key), {"title": "To-do reminder", "body": body, "page": "Home", "todo": str(t.get("id"))})
                    t["notified"] = True
                    changed = True
                if changed:
                    await save_todos(items)
                    await refresh_if_open("Home")
            except Exception:
                pass
            finally:
                todo_notify_state["running"] = False

        async def todo_reminder_loop():
            # Checks every minute while the app is open or still alive in the background.
            while build_gen["n"] == my_gen:
                await check_todo_reminders()
                await asyncio.sleep(60)

        async def toggle_todo(item_id, done):
            items = await load_todos()
            for t in items:
                if t.get("id") == item_id:
                    t["done"] = bool(done)
                    if not done:
                        t.pop("auto_done", None)
            await save_todos(items)
            await refresh_home_ui()
            redraw()

        async def carry_over_todos(e):
            today_d = datetime.date.today()
            p_year, p_month = prev_month(today_d.year, today_d.month)
            last_key, this_key = f"{p_year:04d}-{p_month:02d}", month_key(today_d)
            items = await load_todos()
            have = {(t.get("text", "").strip().lower(), todo_amount(t)) for t in items if t.get("month") == this_key}
            room = MAX_TODOS - len([t for t in items if t.get("month") == this_key])
            moved = 0
            for t in [t for t in items if t.get("month") == last_key and not t.get("done")]:
                if room <= 0:
                    break
                sig = (t.get("text", "").strip().lower(), todo_amount(t))
                t["carried"] = True  # the copy in this month takes over its reminders
                if sig in have:
                    continue
                items.append({"id": new_ajo_id(), "text": t.get("text", ""), "amount": todo_amount(t), "done": False,
                              "month": this_key, "created": today_d.isoformat()})
                have.add(sig)
                room -= 1
                moved += 1
            await save_todos(items)
            await prefs.set("todo_carried_" + this_key, "1")
            await refresh_home_ui()
            redraw()
            snack(f"Brought over {moved} item{'s' if moved != 1 else ''}." if moved else "Nothing new to bring over.",
                  color="#2E8B57", seconds=3)

        async def dismiss_carry_over(e):
            await prefs.set("todo_carried_" + month_key(), "1")
            await refresh_home_ui()
            redraw()

        async def toggle_hide_amounts(e):
            hidden_now = (await prefs.get("hide_amounts")) == "1"
            await prefs.set("hide_amounts", "0" if hidden_now else "1")
            await refresh_home_ui()
            redraw()

        # -------------------- HOME PAGE --------------------
        home_body = ft.Column([], spacing=12, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        moving = moving_amount.MovingAmount(_refresh)   # the big balance
        home_slide = {"at": 0.0, "down": 0.0}           # when Home was last scrolled, and how far down it is

        def home_slid(e):
            home_slide["at"], home_slide["down"] = time.monotonic(), float(e.pixels or 0)
            ft.context.mark_update_called()  # nothing to show: Flet would go through the whole page to find that out

        async def balance_loop():
            """The balance comes in again and again, while you look at it and the phone has nothing better to do."""
            shown, due = None, 0.0
            await asyncio.sleep(1.0)
            while build_gen["n"] == my_gen:
                every = 0 if motion["still"] else balance_every()
                if not (every and moving.text and page_now["name"] == "Home" and app_active["value"] and not lock_state["locked"]
                        and not ajo_draw_overlay_container.visible and not window_open()):
                    shown = None
                    await asyncio.sleep(0.4 if every else 1.0)
                    continue
                now, looks = time.monotonic(), (moving.text, every, balance["speed"])
                if looks != shown:
                    shown, due = looks, now + 0.5    # you have just come here, or the amount is another one
                if now < due or now - home_slide["at"] < 0.7 or home_slide["down"] > 130:
                    await asyncio.sleep(0.2)
                    continue
                due = now + every
                try:
                    await moving.play(moving_amount.SPEEDS[balance["speed"]])
                except Exception as ex:
                    remember_problem("Moving balance", ex)
                    return
                due = max(due, time.monotonic() + 1.5)  # it has to stand long enough to be read

        async def open_balance_regulator(e=None):
            """How often the balance comes in again, and how fast. You see it at work while you turn the knob."""
            hidden = (await prefs.get("hide_amounts")) == "1"
            text = moving.text if moving.text and not hidden else naira(countries.example(123_456))
            wide = min(page.width or 400, 420) - 2 * 16 - 2 * 16
            preview = moving_amount.MovingAmount(_refresh)
            run = {"open": True, "again": True, "kept": 0}
            words = ft.Text("", size=14, color="white", weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER)

            def say():
                words.value = ("The phone's own animations are switched off (battery saver, or Accessibility in its settings), so nothing moves." if motion["still"] and balance_every()
                               else moving_amount.every_words(balance_every()))

            async def keep():
                run["kept"] += 1
                mine = run["kept"]
                await asyncio.sleep(0.4)  # only the place where the knob stops
                if mine == run["kept"]:
                    await prefs.set("balance_every", str(balance_every()))
                    await prefs.set("balance_speed", str(balance["speed"]))

            def changed():
                say()
                preview.stand()
                run["again"] = True
                _refresh(words)
                asyncio.create_task(keep())

            def turned(place):
                balance["every"] = moving_amount.EVERY[place]
                _on_any_tap()   # every place clicks, like a real one
                changed()

            def other_speed(ev):
                balance["speed"] = max(0, min(len(moving_amount.SPEEDS) - 1, round(float(ev.control.value or 0))))
                changed()

            async def show_it():
                due = 0.0
                while run["open"] and build_gen["n"] == my_gen:
                    every, now = 0 if motion["still"] else balance_every(), time.monotonic()
                    if run["again"]:
                        run["again"], due = False, now + 0.45
                    if every and now >= due and app_active["value"]:
                        due = now + every
                        await preview.play(moving_amount.SPEEDS[balance["speed"]])
                        due = max(due, time.monotonic() + 1.5)
                    await asyncio.sleep(0.1)

            async def closed(ev=None):
                run["open"] = False
                if page_now["name"] == "Settings":
                    await refresh_open_page()

            regulator = moving_amount.Regulator(moving_amount.EVERY.index(balance_every()), _refresh, turned, draw_stage["letters"])
            speed = ft.Slider(min=0, max=len(moving_amount.SPEEDS) - 1, divisions=len(moving_amount.SPEEDS) - 1, value=balance["speed"], on_change=other_speed,
                              active_color=GOLD, thumb_color=GOLD, inactive_color=ft.Colors.with_opacity(0.25, ft.Colors.WHITE), expand=True)
            say()
            show_dialog(ft.AlertDialog(
                scrollable=True, bgcolor="#FFFFFF", on_dismiss=closed,
                inset_padding=ft.Padding(left=16, right=16, top=20, bottom=20), content_padding=ft.Padding(left=16, right=16, top=10, bottom=4),
                title=ft.Text("Moving balance", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD, size=20),
                content=ft.Container(ft.Column([
                    ft.Container(preview.paint(text, fit_size(text, wide - 24, 32, 16)), alignment=ft.Alignment(0, 0), height=62),
                    ft.Row([regulator.control], alignment=ft.MainAxisAlignment.CENTER),
                    words,
                    ft.Container(ft.Text("How fast the numbers drop in", size=12, color=SOFT_TEXT, text_align=ft.TextAlign.CENTER), margin=ft.Margin(left=0, right=0, top=8, bottom=0)),
                    ft.Row([ft.Text("Slow", size=12, color=SOFT_TEXT), speed, ft.Text("Fast", size=12, color=SOFT_TEXT)], spacing=0, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                ], spacing=4, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
                    width=wide, padding=ft.Padding(left=12, right=12, top=6, bottom=4), border_radius=20, border=ft.Border.all(1, NIGHT_EDGE),
                    gradient=ft.LinearGradient(begin=ft.Alignment(0, -1), end=ft.Alignment(0, 1), colors=["#33126B", "#0D0524"])),
                actions=[ft.TextButton("Done", on_click=lambda ev: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT))],
                actions_alignment=ft.MainAxisAlignment.END,
            ))
            redraw()
            asyncio.create_task(show_it())

        def card_title(icon, text, color=GOLD, trailing=None):
            items = [ft.Icon(icon, color=color, size=18),
                     ft.Text(text, color="white", weight=ft.FontWeight.BOLD, size=15, expand=True)]
            if trailing is not None:
                items.append(trailing)
            return ft.Row(items, spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER)

        def link_button(text, handler):
            return ft.TextButton(content=ft.Text(text, color=GOLD, weight=ft.FontWeight.BOLD, size=13), on_click=handler)

        def explain_safe(safe, net):
            """How "safe to spend" was worked out, line by line."""
            def line(label, value, bold=False):
                return ft.Row([ft.Text(label, color=DARK_TEXT, size=13, expand=True, weight=ft.FontWeight.BOLD if bold else None),
                               ft.Text(value, color=PURPLE_TEXT, size=14, weight=ft.FontWeight.BOLD)])
            rows = [line("Left this month", naira(net))]
            if safe["planned"]:
                rows.append(line("Take away: to-dos not done yet", naira(-safe["planned"])))
            if safe["coming"]:
                rows.append(line("Take away: repeating bills still to come", naira(-safe["coming"])))
            rows += [ft.Divider(height=1, color="#DDDDDD"), line("Free to use", naira(safe["free"]), True),
                     line("Days left, today included", str(safe["days"]))]
            if safe["free"] > 0:
                rows.append(line("Safe to spend each day", naira(safe["per_day"]), True))
            else:
                rows.append(ft.Text("Your plans need more than you have left. Remove a to-do, move it to next month, or add income "
                                    "you haven't recorded.", color=DARK_TEXT, size=13))
            show_dialog(ft.AlertDialog(
                scrollable=True, modal=True, bgcolor="#FFFFFF",
                title=ft.Text("Safe to spend", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                content=ft.Container(ft.Column(rows, spacing=10, tight=True), width=300),
                actions=[ft.TextButton("OK", on_click=lambda e: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT))],
                actions_alignment=ft.MainAxisAlignment.END,
            ))

        async def refresh_home_ui():
            today_d = datetime.date.today()
            cards = []
            transactions = await load_transactions()
            this = month_stats(transactions, today_d.year, today_d.month)

            # The eye button hides every naira amount on Home (handy when someone is looking at your phone).
            hidden = (await prefs.get("hide_amounts")) == "1"
            MASK = f"{SIGN} •••••"

            def money(value):
                return MASK if hidden else naira(value)

            def mask_text(text):
                return hide_amounts_in(text) if hidden else text

            # ---- the month: what is left, how fast it is going, and what is safe to spend a day
            all_todos = await load_todos()
            this_key = month_key(today_d)
            todos = [t for t in all_todos if t.get("month") == this_key]
            open_todos = [t for t in todos if not t.get("done")]
            days_in_month = calendar.monthrange(today_d.year, today_d.month)[1]
            moving.clear()
            hero = [ft.Row(
                [ft.Text("Left this month", size=13, color=SOFT_TEXT, expand=True),
                 ft.Container(ft.Row([ft.Text(profile_name(), color=GOLD, size=12, weight=ft.FontWeight.BOLD),
                                      ft.Icon(ft.Icons.ARROW_DROP_DOWN, color=GOLD, size=18)], spacing=0, tight=True),
                              on_click=open_profile_picker, ink=True, border_radius=10, padding=ft.Padding(left=8, right=2, top=4, bottom=4)),
                 ft.IconButton(icon=ft.Icons.VISIBILITY_OFF_ROUNDED if hidden else ft.Icons.VISIBILITY_ROUNDED, icon_color=GOLD, icon_size=20,
                               on_click=toggle_hide_amounts, tooltip="Show amounts" if hidden else "Hide amounts",
                               style=ft.ButtonStyle(padding=ft.Padding(left=4, right=4, top=0, bottom=0)))],
                spacing=2, vertical_alignment=ft.CrossAxisAlignment.CENTER)]
            if txn_read["failed"]:
                hero.append(ft.Text("Your saved entries couldn't be read just now. Nothing is lost: close the app fully and open it again.",
                                    color=MONEY_RED, size=14))
            elif this["count"] == 0:
                hero += [ft.Text(money(0), size=38, weight=ft.FontWeight.W_800, color="white"),
                         ft.Text(f"Nothing recorded in {today_d.strftime('%B')} yet. Tap the + button to add your salary or your first expense.",
                                 color=SOFT_TEXT, size=13)]
            else:
                left, left_colour = money(this["net"]), "white" if hidden or this["net"] >= 0 else MONEY_RED
                left_size = fit_size(left, (page.width or 400) - 2 * side_pad["v"] - 28, 38, 18)
                if hidden:
                    hero.append(ft.Text(left, size=left_size, weight=ft.FontWeight.W_800, max_lines=1, color=left_colour))
                else:
                    hero.append(ft.Row([ft.Container(moving.paint(left, left_size, left_colour), on_click=open_balance_regulator, ink=True, border_radius=10)], spacing=0))
                if this["income"] > 0:
                    used = this["spent"] / this["income"]
                    gone = today_d.day / days_in_month
                    # Rent and bills are often paid on the first days, so early in the month the money may run
                    # further ahead of the calendar before the bar turns orange.
                    ahead = 0.1 + 0.25 * (1 - gone) ** 2
                    bar_colour = "#EF5350" if used >= 1 else ("#FFA726" if used > gone + ahead else GOLD)
                    # the bar is the money, the white mark is today: a bar past the mark means it is going too fast
                    def part(share, colour, left=False, right=False):
                        return ft.Container(height=12, expand=max(1, int(share * 1000)), bgcolor=colour,
                                            border_radius=ft.BorderRadius.only(top_left=6 if left else 0, bottom_left=6 if left else 0,
                                                                               top_right=6 if right else 0, bottom_right=6 if right else 0))
                    fill = min(max(used, 0.0), 1.0)
                    bar = [part(fill, bar_colour, True, fill >= 1)] if fill > 0.002 else []
                    if fill < 1:
                        bar.append(part(1 - fill, ft.Colors.with_opacity(0.18, ft.Colors.WHITE), not bar, True))
                    mark = [ft.Container(expand=max(1, int(gone * 1000)), height=26),
                            ft.Container(width=3, height=26, border_radius=2, bgcolor="white")]
                    if gone < 1:
                        mark.append(ft.Container(expand=max(1, int((1 - gone) * 1000)), height=26))
                    hero.append(ft.Stack([ft.Container(ft.Row(bar, spacing=0), left=0, right=0, top=7), ft.Container(ft.Row(mark, spacing=0), left=0, right=0, top=0)], height=26))
                    hero.append(ft.Row([ft.Text(f"{used * 100:.0f}% of the money used", size=12, color=bar_colour if used < 1 else MONEY_RED, weight=ft.FontWeight.BOLD, expand=True),
                                        ft.Text(f"Day {today_d.day} of {days_in_month}", size=12, color="white", weight=ft.FontWeight.BOLD)]))
                planned = sum(todo_amount(t) for t in open_todos)
                coming = logic.coming_repeats(await load_recurring(), [t.get("text", "") for t in open_todos], today_d)
                safe = logic.safe_to_spend(this["net"], planned, coming, today_d, countries.day_step())
                until = f"until {today_d.replace(day=days_in_month).strftime('%d %B').lstrip('0')}"
                after = "after your to-dos and bills" if planned and coming else ("after your to-dos" if planned else ("after your bills" if coming else ""))
                if this["net"] <= 0:
                    note = (ft.Icons.TRENDING_DOWN_ROUNDED, MONEY_RED, mask_text(f"You spent {naira(-this['net'])} more than came in") if this["net"] < 0 else "Everything that came in is spent",
                            "Add income you haven't recorded yet, or go easy" if this["net"] < 0 else until)
                elif safe["free"] <= 0:
                    note = (ft.Icons.WARNING_ROUNDED, "#FFB74D", mask_text(f"Your plans need {naira(-safe['free'])} more"), "than you have left. Tap to see why")
                else:
                    note = (ft.Icons.TODAY_ROUNDED, MONEY_GREEN, mask_text(f"{naira(safe['per_day'])} a day is safe to spend"),
                            ", ".join(x for x in (until, after) if x))
                hero.append(ft.Container(
                    ft.Row([ft.Icon(note[0], color=note[1], size=22),
                            ft.Column([ft.Text(note[2], size=15, color=note[1], weight=ft.FontWeight.W_800), ft.Text(note[3], size=12, color=SOFT_TEXT)],
                                      spacing=0, tight=True, expand=True)], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    padding=12, border_radius=14, bgcolor=ft.Colors.with_opacity(0.12, note[1]), ink=not hidden,
                    on_click=None if hidden else (lambda e: explain_safe(safe, this["net"]))))

            async def open_money(e):
                await open_page("Money Tracker")
            if this["count"]:
                hero.append(ft.Container(
                    ft.Row([ft.Row([ft.Icon(ft.Icons.SOUTH_WEST_ROUNDED, color=MONEY_GREEN, size=16), ft.Text(money(this["income"]), size=14, color=MONEY_GREEN, weight=ft.FontWeight.BOLD),
                                    ft.Text("in", size=12, color=SOFT_TEXT)], spacing=4, tight=True),
                            ft.Row([ft.Icon(ft.Icons.NORTH_EAST_ROUNDED, color=MONEY_RED, size=16), ft.Text(money(this["spent"]), size=14, color=MONEY_RED, weight=ft.FontWeight.BOLD),
                                    ft.Text("out", size=12, color=SOFT_TEXT)], spacing=4, tight=True)],
                           alignment=ft.MainAxisAlignment.SPACE_BETWEEN, wrap=True),
                    on_click=open_money, ink=True, border_radius=8, padding=ft.Padding(left=0, right=0, top=4, bottom=4)))
            cards.append(panel(hero, spacing=8))

            # ---- your favourites
            try:
                favourites = await favourites_card()
                if favourites is not None:
                    cards.append(favourites)
            except Exception as ex:
                remember_problem("Favourites", ex)

            # ---- the days in a row, and the world you discovered last
            try:
                row_card = await my.strip(today_d)
                if row_card is not None:
                    cards.append(row_card)
            except Exception as ex:
                remember_problem("Days in a row", ex)

            # ---- the weather of your places
            try:
                weather_card = await my_weather.strip()
                if weather_card is not None:
                    cards.append(weather_card)
            except Exception as ex:
                remember_problem("Weather", ex)

            # ---- what the money of other countries costs today
            try:
                rates_card = await todays.strip()
                if rates_card is not None:
                    cards.append(rates_card)
            except Exception as ex:
                remember_problem("Rates", ex)

            # ---- the petty cash book, for who keeps one
            try:
                if (await prefs.get("cash_books") or "[]") != "[]":
                    cash_card = await (await cash()).strip(mask_text)
                    if cash_card is not None:
                        cards.append(cash_card)
            except Exception as ex:
                remember_problem("Petty Cash Book", ex)

            # ---- reminders (only when there is something to say)
            reminders = await compute_reminders(transactions)
            if reminders:
                def reminder_row(r):
                    async def open_it(e):
                        if r["page"] == "Budgets":
                            await open_budgets(e)
                        elif r["page"] != "Home":
                            await open_page(r["page"])
                    return ft.Container(
                        ft.Row([icon_tile(r["icon"], r["color"], 34),
                                ft.Column([ft.Text(mask_text(r["title"]), color="white", size=14, weight=ft.FontWeight.BOLD),
                                           ft.Text(mask_text(r["sub"]), color=SOFT_TEXT, size=12)], spacing=0, tight=True, expand=True)],
                               spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                        on_click=open_it, ink=r["page"] != "Home", border_radius=10, padding=ft.Padding(left=0, right=0, top=3, bottom=3))
                cards.append(panel([reminder_row(r) for r in reminders[:5]], spacing=6))

            # ---- the week in one picture (from Saturday evening until Tuesday)
            week_card = None
            try:
                week_card = await my.week_banner(today_d)
                if week_card is not None:
                    cards.append(week_card)
            except Exception as ex:
                remember_problem("My week", ex)

            # ---- the year to look back at (from 20 December until the end of January)
            try:
                year_banner = await my_year.banner(today_d, transactions) if week_card is None else None
                if year_banner is not None:
                    cards.append(year_banner)
            except Exception as ex:
                remember_problem("My year", ex)

            # ---- month-end to-do list
            p_year, p_month = prev_month(today_d.year, today_d.month)
            last_key = f"{p_year:04d}-{p_month:02d}"
            unfinished_last = [t for t in all_todos if t.get("month") == last_key and not t.get("done")]
            todo_rows = [card_title(ft.Icons.CHECKLIST_ROUNDED, f"To-do for {today_d.strftime('%B')}", color="#4FC3F7",
                                    trailing=link_button("+ Add", lambda e: open_todo_dialog()))]
            if unfinished_last and await prefs.get("todo_carried_" + this_key) != "1":
                n_left = len(unfinished_last)
                todo_rows.append(ft.Container(
                    content=ft.Row(
                        [ft.Icon(ft.Icons.HISTORY_ROUNDED, color="#4FC3F7", size=18),
                         ft.Text(f"{n_left} item{'s' if n_left != 1 else ''} from "
                                 f"{datetime.date(p_year, p_month, 1).strftime('%B')} not done.",
                                 color="white", size=12, expand=True),
                         ft.TextButton(content=ft.Text("Bring over", color=GOLD, weight=ft.FontWeight.BOLD, size=12),
                                       on_click=carry_over_todos),
                         ft.IconButton(icon=ft.Icons.CLOSE_ROUNDED, icon_color=SOFT_TEXT, icon_size=16,
                                       on_click=dismiss_carry_over, tooltip="Hide")],
                        spacing=4, vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    padding=ft.Padding(left=8, right=0, top=2, bottom=2), border_radius=10,
                    bgcolor=ft.Colors.with_opacity(0.10, "#4FC3F7"),
                ))
            if not todos:
                todo_rows.append(ft.Text("Plan what this month's salary should do: pay rent, send money home, "
                                         "buy foodstuff, save for a goal. Then tick each one off.",
                                         color=SOFT_TEXT, size=13))
            else:
                done_n = len(todos) - len(open_todos)
                planned_all = sum(todo_amount(t) for t in todos)
                still = sum(todo_amount(t) for t in open_todos)
                todo_rows.append(ft.Text("All done!" if not open_todos else f"{done_n} of {len(todos)} done",
                                         color=MONEY_GREEN if not open_todos else SOFT_TEXT, size=12, weight=ft.FontWeight.BOLD))
                todo_rows.append(ui_progress_bar(done_n / len(todos) * 100.0, "#4FC3F7" if open_todos else "#43A047", height=7))
                # Not-done items first, in the order they were added; done ones sink to the bottom.
                for t in open_todos + [t for t in todos if t.get("done")]:
                    is_done = bool(t.get("done"))
                    amt = todo_amount(t)
                    due_dt = todo_due(t)
                    due_label, due_color = "", SOFT_TEXT
                    if due_dt is not None and not is_done:
                        days = (due_dt.date() - today_d).days
                        when = due_dt.strftime("%I:%M %p").lstrip("0")
                        if days < 0 or (days == 0 and due_dt <= datetime.datetime.now()):
                            due_label, due_color = f"Due {fmt_due(due_dt)} (passed)", MONEY_RED
                        elif days == 0:
                            due_label, due_color = f"Today, {when}", "#FFB74D"
                        elif days == 1:
                            due_label, due_color = f"Tomorrow, {when}", "#FFB74D"
                        else:
                            due_label, due_color = fmt_due(due_dt), "#81D4FA"
                    elif due_dt is not None:
                        due_label = fmt_due(due_dt)
                    if is_done and t.get("auto_done"):
                        due_label, due_color = "Ticked from a bank alert", MONEY_GREEN

                    async def on_tick(e, tid=t["id"]):
                        await toggle_todo(tid, e.control.value)

                    todo_rows.append(ft.Container(
                        content=ft.Row(
                            [
                                ft.Checkbox(value=is_done, on_change=on_tick, active_color="#43A047", check_color="white",
                                            border_side=ft.BorderSide(2, "#4FC3F7")),
                                ft.Column(
                                    [ft.Text(t.get("text", ""), size=15, max_lines=2,
                                             overflow=ft.TextOverflow.ELLIPSIS,
                                             color=SOFT_TEXT if is_done else SKY,
                                             weight=ft.FontWeight.W_500 if is_done else ft.FontWeight.W_800,
                                             style=ft.TextStyle(decoration=ft.TextDecoration.LINE_THROUGH) if is_done else None)]
                                    + ([ft.Row([ft.Icon(ft.Icons.TASK_ALT_ROUNDED if (is_done and t.get("auto_done"))
                                                        else ft.Icons.ALARM_ROUNDED, size=13, color=due_color),
                                                ft.Text(due_label, size=11, color=due_color)], spacing=3, tight=True)]
                                       if due_label else []),
                                    spacing=1, tight=True, expand=True,
                                ),
                                ft.Text(money(amt) if amt else "", size=14, weight=ft.FontWeight.W_800,
                                        color=SOFT_TEXT if is_done else GOLD),
                            ],
                            spacing=4, vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                        border_radius=10, padding=ft.Padding(left=0, right=8, top=0, bottom=0),
                        on_click=lambda e, it=t: open_todo_dialog(it), ink=True,
                    ))
                if planned_all > 0:
                    # The totals, in bold green so they stand out.
                    todo_rows.append(ft.Container(
                        content=ft.Column(
                            [
                                ft.Row([ft.Text("Total planned", color="white", size=14, weight=ft.FontWeight.BOLD, expand=True),
                                        ft.Text(money(planned_all), color=MONEY_GREEN, size=17, weight=ft.FontWeight.W_900)]),
                                ft.Row([ft.Text("Still to go" if still > 0 else "All paid", color=SOFT_TEXT, size=13,
                                                weight=ft.FontWeight.BOLD, expand=True),
                                        ft.Text(money(still), color=MONEY_GREEN, size=15, weight=ft.FontWeight.W_800)
                                        if still > 0 else ft.Icon(ft.Icons.CHECK_CIRCLE_ROUNDED, color=MONEY_GREEN, size=20)]),
                            ],
                            spacing=4, tight=True,
                        ),
                        padding=ft.Padding(left=12, right=12, top=10, bottom=10), border_radius=12,
                        bgcolor=ft.Colors.with_opacity(0.12, MONEY_GREEN),
                    ))
            cards.append(panel(todo_rows, spacing=8))

            # ---- budget left
            try:
                budgets = {c: float(v) for c, v in (await load_budgets()).items() if float(v) > 0}
            except Exception:
                budgets = {}

            async def open_budgets(e):
                money_view["tab"] = "budgets"
                current_view_date["year"], current_view_date["month"] = today_d.year, today_d.month
                await open_page("Money Tracker")
            if budgets:
                total_limit = sum(budgets.values())
                total_used = sum(this["by_cat"].get(c, 0.0) for c in budgets)
                left = total_limit - total_used
                pct = total_used / total_limit * 100.0
                cards.append(panel(
                    [
                        card_title(ft.Icons.SAVINGS_ROUNDED, "Budgets", trailing=ft.Icon(ft.Icons.CHEVRON_RIGHT_ROUNDED, color=SOFT_TEXT, size=20)),
                        ft.Text(f"{money(left)} left" if left >= 0 else f"Over by {money(-left)}",
                                size=20, weight=ft.FontWeight.BOLD, color=MONEY_GREEN if left >= 0 else MONEY_RED),
                        ui_progress_bar(pct, "#EF5350" if pct >= 100 else ("#FFA726" if pct >= 80 else "#43A047")),
                        ft.Text(f"{money(total_used)} used of {money(total_limit)}", color=SOFT_TEXT, size=12),
                    ], spacing=8, on_click=open_budgets, ink=True))
            else:
                cards.append(panel([
                    card_title(ft.Icons.SAVINGS_ROUNDED, "Budgets", trailing=link_button("Set a budget", lambda e: open_budget_dialog())),
                    ft.Text("Set a monthly limit for a category (e.g. Food) and see how much is left here.", color=SOFT_TEXT, size=13),
                ], spacing=4))

            # ---- Ajo: the round that is due soonest
            running = []
            for g in await load_ajo_groups():
                st = ajo_round_status(g, today_d)
                if st:
                    running.append((g, st))
            running.sort(key=lambda x: (x[1]["days_left"] is None, x[1]["days_left"] or 0))
            if running:
                g, st = running[0]

                async def open_this_group(e, gid=g["id"]):
                    await save_active_ajo_id(gid)
                    await open_page("Ajo Groups")

                d = st["days_left"]
                ajo_rows = [
                    card_title(ft.Icons.GROUPS_ROUNDED, st["name"], color="#CE93D8",
                               trailing=ft.Text(f"Round {st['round']} of {st['rounds']}", color=GOLD, size=12, weight=ft.FontWeight.BOLD)),
                    ft.Row([planet_pic(st["planets"][st["collector"]], 26), ft.Text(f"{st['collector']} collects {MASK if hidden else money_of(g)[0](st['full_pot'])}", color="white", size=15, weight=ft.FontWeight.BOLD, expand=True)], spacing=8),
                ]
                if st["due"]:
                    ajo_rows.append(ft.Text(
                        f"Due {st['due'].strftime('%d %B').lstrip('0')}, {due_phrase(d).lower()}", size=13, weight=ft.FontWeight.BOLD,
                        color=MONEY_RED if d <= 0 else ("#FFB74D" if d <= 7 else MONEY_GREEN)))
                total_members = len(st["paid"]) + len(st["unpaid"])
                ajo_rows.append(ui_progress_bar(len(st["paid"]) / total_members * 100.0 if total_members else 0, "#AB47BC"))
                ajo_rows.append(ft.Text(f"{len(st['paid'])} of {total_members} members have paid"
                                        + (f" (+ {len(running) - 1} more group{'s' if len(running) != 2 else ''} running)" if len(running) > 1 else ""),
                                        color=SOFT_TEXT, size=12))
                cards.append(panel(ajo_rows, spacing=8, on_click=open_this_group, ink=True))

            # ---- savings challenges that are running
            try:
                cards += await my.home_challenges(today_d, hidden)
            except Exception as ex:
                remember_problem("Challenges", ex)

            # ---- savings goals
            goals = await load_goals()
            goal_rows = [card_title(ft.Icons.FLAG_ROUNDED, "Savings goals", color=MONEY_GREEN,
                                    trailing=link_button("+ Add", lambda e: open_goal_dialog()))]
            if not goals:
                goal_rows.append(ft.Text(f"Set a goal like “{fmt_money(countries.example(500_000), 0)} for rent by March” and watch it fill up.", color=SOFT_TEXT, size=13))
            for goal in goals:
                saved, target, pct = goal_numbers(goal)
                hint, hint_color = goal_hint(goal, today_d)
                goal_rows.append(ft.Container(
                    content=ft.Column(
                        [
                            ft.Row([ft.Text(goal.get("name", "Goal"), color="white", size=14, weight=ft.FontWeight.BOLD, expand=True,
                                            max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                                    ft.Text(f"{min(pct, 999):.0f}%", color=GOLD, size=13, weight=ft.FontWeight.BOLD)], spacing=8),
                            ui_progress_bar(pct, "#43A047" if pct < 100 else GOLD),
                            ft.Text(f"{money(saved)} of {money(target)}", color="white", size=12),
                            ft.Text(mask_text(hint), color=hint_color, size=12),
                        ],
                        spacing=4, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    ),
                    padding=10, border_radius=12, bgcolor=ft.Colors.with_opacity(0.07, ft.Colors.WHITE),
                    on_click=lambda e, g=goal: open_goal_money_dialog(g), ink=True,
                ))
            cards.append(panel(goal_rows, spacing=8))

            home_body.controls = cards


        # -------------------- REPEATING ENTRIES: manage --------------------
        async def manage_recurring_dialog(e):
            rules = await load_recurring()
            list_col = ft.Column([], spacing=6, tight=True)
            rec_type_row, rec_type_state = build_type_toggle("expense", on_white=True)
            rec_category_picker, rec_category_state = build_category_picker("Housing" if "Housing" in CATEGORY_OPTIONS else "Other")
            amount_field = dlg_field(hint_text=f"e.g. {countries.example(150_000)}", keyboard_type=ft.KeyboardType.NUMBER, max_length=15)
            amount_field.on_change = with_length_warning(amount_field, 15)
            note_field = dlg_field(hint_text="e.g. Rent", max_length=40, capitalization=ft.TextCapitalization.WORDS)
            note_field.on_change = with_length_warning(note_field, 40)
            day_field = dlg_field(value=str(datetime.date.today().day), hint_text="1 to 31",
                                  keyboard_type=ft.KeyboardType.NUMBER, max_length=2)
            error_text = ft.Text("", color="red", size=12)
            info_text = ft.Text("", color="#2E8B57", size=12, weight=ft.FontWeight.BOLD)

            def first_date_for(day):
                today_d = datetime.date.today()
                this_due = datetime.date(today_d.year, today_d.month, min(day, calendar.monthrange(today_d.year, today_d.month)[1]))
                if this_due >= today_d:
                    return this_due
                y, m = (today_d.year, today_d.month + 1) if today_d.month < 12 else (today_d.year + 1, 1)
                return datetime.date(y, m, min(day, calendar.monthrange(y, m)[1]))

            def make_delete(rule_id):
                async def _delete(ev):
                    rules[:] = [r for r in rules if r.get("id") != rule_id]
                    await save_recurring(rules)
                    rebuild()
                    redraw()
                return _delete

            def rebuild():
                rows = []
                for r in rules:
                    try:
                        amount = float(r.get("amount", 0) or 0)
                        day = int(r.get("day", 1))
                    except (TypeError, ValueError):
                        amount, day = 0.0, 1
                    is_income = r.get("type") == "income"
                    rows.append(ft.Row(
                        [
                            ft.Icon(category_icon(r.get("category", "Other")), color=PURPLE_TEXT, size=18),
                            ft.Column(
                                [ft.Text((r.get("note") or r.get("category") or "Entry"), color=PURPLE_TEXT, weight=ft.FontWeight.BOLD, size=13,
                                         max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                                 ft.Text(f"{'+' if is_income else '-'}{fmt_money(amount, 0)} · day {day} of every month",
                                         color="#2E8B57" if is_income else "#C62828", size=11)],
                                spacing=0, tight=True, expand=True,
                            ),
                            ft.IconButton(icon=ft.Icons.DELETE_OUTLINE_ROUNDED, icon_color="#C62828", icon_size=18,
                                          on_click=make_delete(r.get("id")), tooltip="Stop repeating"),
                        ],
                        spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ))
                list_col.controls = rows or [ft.Text("Nothing repeats yet.", color="#666666", size=12, italic=True)]

            async def add_rule(ev):
                try:
                    amount = to_number(amount_field.value, required=True)
                except (ValueError, TypeError):
                    amount = 0.0
                try:
                    day = int((day_field.value or "").strip())
                except ValueError:
                    day = 0
                if amount <= 0:
                    error_text.value = "Enter the amount."
                elif not 1 <= day <= 31:
                    error_text.value = "Day must be a number from 1 to 31."
                elif len(rules) >= 20:
                    error_text.value = "You can keep up to 20 repeating entries."
                else:
                    error_text.value = ""
                if error_text.value:
                    info_text.value = ""
                    redraw()
                    return
                first = first_date_for(day)
                # "last_added" is the month before the first one, so the first entry lands on `first`.
                ly, lm = prev_month(first.year, first.month)
                rules.append({
                    "id": new_ajo_id(), "type": rec_type_state["value"] or "expense",
                    "category": rec_category_state["value"] or "Other", "amount": amount,
                    "note": (note_field.value or "").strip(), "day": day, "last_added": f"{ly:04d}-{lm:02d}",
                })
                await save_recurring(rules)
                amount_field.value = ""
                note_field.value = ""
                rebuild()
                added_now = 0
                try:
                    added_now = await apply_recurring_all()  # due today? add it straight away
                    rules[:] = await load_recurring()
                    rebuild()
                except Exception:
                    pass
                if added_now:
                    current_view_date["year"], current_view_date["month"] = datetime.date.today().year, datetime.date.today().month
                    await money_changed()
                info_text.value = ("Saved, and added to Money today. It will repeat every month." if added_now
                                   else f"Saved. The first one will be added on {first.strftime('%d %b %Y').lstrip('0')}.")
                redraw()

            rebuild()
            show_dialog(ft.AlertDialog(
                scrollable=True, modal=True, bgcolor="#FFFFFF",
                title=ft.Text("Repeating entries", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                content=ft.Container(
                    content=ft.Column(
                        [
                            ft.Text("For things that happen every month, like rent, salary or a subscription. "
                                    "The app adds them to this profile's entries by itself on the day you choose.",
                                    color=DARK_TEXT, size=12),
                            list_col,
                            ft.Divider(height=1, color="#DDDDDD"),
                            ft.Text("Add a repeating entry", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD, size=13),
                            field_with_caption("Type", rec_type_row, on_white=True),
                            field_with_caption("Category", rec_category_picker, on_white=True),
                            field_with_caption(f"Amount ({SIGN})", amount_field, on_white=True),
                            field_with_caption("Name / note (optional)", note_field, on_white=True),
                            field_with_caption("Day of the month (1 to 31)", day_field, on_white=True),
                            ft.Text("If a month is shorter (e.g. day 31 in February), it is added on the last day.",
                                    color="#666666", size=11),
                            error_text,
                            info_text,
                        ],
                        tight=True, spacing=12,
                    ),
                    width=300,
                ),
                actions=[
                    ft.TextButton("Done", on_click=lambda ev: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT)),
                    ft.ElevatedButton("Save", on_click=add_rule, style=ft.ButtonStyle(bgcolor="#2E8B57", color="white")),
                ],
                actions_alignment=ft.MainAxisAlignment.END,
            ))

        # -------------------- SHARE AS A PICTURE --------------------
        share_service = ft.Share()
        link_service = ft.UrlLauncher()
        access_service = ft.SemanticsService()
        page.services.append(share_service)
        page.services.append(link_service)
        page.services.append(access_service)

        async def open_link(url):
            """Opens a page in the phone's browser (or the Play Store, WhatsApp...). False if it can't."""
            try:
                await link_service.launch_url(url, mode=ft.LaunchMode.EXTERNAL_APPLICATION)
                return True
            except Exception:
                return False

        async def send_text(text):
            """The phone's own share list: WhatsApp, SMS, email..."""
            external_busy["n"] += 1
            try:
                result = await share_service.share_text(text)
                sent = getattr(result, "status", None) != ft.ShareResultStatus.UNAVAILABLE
            except Exception:
                sent = False
            finally:
                external_busy["n"] -= 1
                external_busy["until"] = time.time() + 5
            if not sent:
                try:
                    await copy_to_clipboard(text)
                    snack("The message is copied. Paste it in WhatsApp or SMS.", color="#2E8B57", seconds=4)
                except Exception:
                    snack("This phone could not share the message.", color="#C62828")

        async def send_on_whatsapp(text):
            """Opens WhatsApp with the message written; you choose who gets it, and you press send."""
            from urllib.parse import quote
            if not await open_link("https://wa.me/?text=" + quote(text)):
                await send_text(text)

        def brand_header(subtitle):
            return ft.Row(
                [
                    ft.Image(src="logo_small.jpg", width=38, height=38, fit=ft.BoxFit.COVER, border_radius=10),
                    ft.Column([ft.Text(f"{APP_NAME}", color="white", size=14, weight=ft.FontWeight.BOLD),
                               ft.Text(subtitle, color="#FFD54F", size=11, weight=ft.FontWeight.BOLD)], spacing=0, tight=True),
                ],
                spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER,
            )

        def share_card_shell(children):
            return ft.Container(
                content=ft.Column(children, spacing=10, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
                width=300, padding=18,
                gradient=ft.LinearGradient(begin=ft.Alignment(-1, -1), end=ft.Alignment(1, 1), colors=["#6A1BB0", "#2A0845"]),
            )

        def share_line(label, value, value_color="white", size=13):
            return ft.Row([ft.Text(label, color=SOFT_TEXT, size=size), ft.Text(value, color=value_color, size=size, weight=ft.FontWeight.BOLD)],
                          alignment=ft.MainAxisAlignment.SPACE_BETWEEN)

        def open_share_card(dialog_title, card, file_stub, share_text="", copy_text=None, plain_lines=None, remake=None):
            """Shows the picture, then shares it (WhatsApp etc.) or saves it to the phone. remake: (are amounts on it now,
            what makes the picture and its plain lines once more, with or without them) puts a switch above it."""
            shot = ft.Screenshot(content=card)
            above = []
            if remake:
                on_it, make = remake
                hint = ft.Text("", size=12, color=DARK_TEXT)

                def say_so(on):
                    hint.value = "On: everybody can read them" if on else "Off: safe to post"

                def switch_amounts(e):
                    nonlocal plain_lines
                    shot.content, plain_lines = make(bool(e.control.value))
                    say_so(bool(e.control.value))
                    redraw()
                say_so(on_it)
                above = [ft.Row([ft.Column([ft.Text("Show amounts", size=14, color=PURPLE_TEXT, weight=ft.FontWeight.BOLD), hint], spacing=0, tight=True, expand=True),
                                 ft.Switch(value=on_it, on_change=switch_amounts, active_color="#43A047")])]
            status = ft.Text("", size=12, color=DARK_TEXT, text_align=ft.TextAlign.CENTER)
            busy = {"value": False}

            async def capture():
                if busy["value"]:
                    return None
                busy["value"] = True
                problem = ""
                try:
                    # 1) photograph the card on screen (sharp first, then the phone's own sharpness)
                    for ratio in (3, None):
                        try:
                            data = await asyncio.wait_for(shot.capture(pixel_ratio=ratio), timeout=8)
                            if data:
                                return bytes(data)
                        except Exception as ex:
                            problem = f"{type(ex).__name__}: {ex}"[:120]
                    # 2) some phones refuse that: draw the same card ourselves instead
                    if plain_lines:
                        try:
                            return await asyncio.to_thread(render_card_png, plain_lines)
                        except Exception as ex:
                            problem = f"{type(ex).__name__}: {ex}"[:120]
                    status.value = f"Couldn't make the picture. ({problem or 'no picture returned'})"
                    redraw()
                    return None
                finally:
                    busy["value"] = False

            async def save_picture(data):
                try:
                    path = await picker_save_file(
                        dialog_title="Save Picture", file_name=f"{file_stub}.png",
                        file_type=ft.FilePickerFileType.CUSTOM, allowed_extensions=["png"], src_bytes=data,
                    )
                    path = path or (page.web and path is None)  # web: the browser downloads it and returns nothing
                    status.value = "Picture saved. You can now send it on WhatsApp." if path else "Save cancelled."
                except Exception:
                    status.value = "Couldn't save the picture. Please try again."
                redraw()

            async def on_share(e):
                data = await capture()
                if not data:
                    return
                external_busy["n"] += 1
                try:
                    result = await share_service.share_files(
                        [ft.ShareFile.from_bytes(data, mime_type="image/png", name=f"{file_stub}.png")],
                        text=share_text or None,
                    )
                    unavailable = getattr(result, "status", None) == ft.ShareResultStatus.UNAVAILABLE
                except Exception:
                    unavailable = True
                finally:
                    external_busy["n"] -= 1
                    external_busy["until"] = time.time() + 5
                if unavailable:
                    await save_picture(data)  # no share sheet on this device: save the picture instead

            async def on_save(e):
                data = await capture()
                if data:
                    await save_picture(data)

            async def on_copy(e):
                try:
                    await copy_to_clipboard(copy_text)
                    status.value = "Text copied. Paste it in WhatsApp, email, etc."
                except Exception:
                    status.value = "Could not copy automatically."
                redraw()

            actions = [ft.TextButton("Close", on_click=lambda e: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT))]
            if copy_text:
                actions.append(ft.TextButton("Copy", on_click=on_copy, tooltip="Copy it as text", style=ft.ButtonStyle(color=PURPLE_TEXT)))
            actions.append(ft.TextButton("Save", on_click=on_save, style=ft.ButtonStyle(color=PURPLE_TEXT)))
            actions.append(ft.ElevatedButton(
                content=ft.Row([ft.Icon(ft.Icons.IOS_SHARE_ROUNDED, color="white", size=16),
                                ft.Text("Share", color="white", weight=ft.FontWeight.BOLD)], spacing=6, tight=True),
                on_click=on_share, style=ft.ButtonStyle(bgcolor="#2E8B57")))
            show_dialog(ft.AlertDialog(
                scrollable=True, modal=True, bgcolor="#FFFFFF",
                inset_padding=ft.Padding(left=16, right=16, top=24, bottom=24),
                content_padding=ft.Padding(left=12, right=12, top=12, bottom=0),
                title=ft.Text(dialog_title, color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                content=ft.Container(
                    content=ft.Column([*above, shot, status], tight=True, spacing=8, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                    width=300,
                ),
                actions=actions, actions_padding=ft.Padding(left=8, right=12, top=10, bottom=16),  # four buttons in one line
                actions_alignment=ft.MainAxisAlignment.END,
            ))

        def share_ajo_round(group):
            st = ajo_round_status(group)
            _naira, fmt_money = money_of(group)
            if not st:
                snack("This group has no running round to share yet.")
                return

            def names_block(title, names, color, icon):
                rows = [ft.Text(f"{title} ({len(names)})", color=color, size=12, weight=ft.FontWeight.BOLD)]
                rows += [ft.Row([ft.Icon(icon, color=color, size=14), planet_pic(st["planets"].get(n, 0), 20), ft.Text(n, color="white", size=13, expand=True)], spacing=6)
                         for n in names]
                if not names:
                    rows.append(ft.Text("None", color=SOFT_TEXT, size=12, italic=True))
                return ft.Column(rows, spacing=3, tight=True)

            children = [
                brand_header(f"{countries.circle()} update"),
                ft.Text(st["name"], color="white", size=20, weight=ft.FontWeight.BOLD),
                ft.Text(f"Round {st['round']} of {st['rounds']}" + (f" · {st['month_label']}" if st["month_label"] else ""),
                        color="#FFD54F", size=12, weight=ft.FontWeight.BOLD),
                ft.Container(
                    content=ft.Row([
                        crowned_planet(st["planets"][st["collector"]], 52),
                        ft.Column(
                            [ft.Text(f"{st['collector']} collects", color="white", size=14, weight=ft.FontWeight.BOLD),
                             ft.Text(fmt_money(st["full_pot"], 0), color="#FFD54F", size=26, weight=ft.FontWeight.BOLD),
                             ft.Text(f"{fmt_money(st['contribution'], 0)} each · {fmt_money(st['pot'], 0)} in so far", color=SOFT_TEXT, size=11)],
                            spacing=2, tight=True, expand=True)],
                        spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    padding=12, border_radius=12, bgcolor=ft.Colors.with_opacity(0.14, ft.Colors.WHITE),
                ),
            ]
            account = logic.ajo_account(group, st["collector"])
            if account:
                children.append(ft.Row([ft.Icon(ft.Icons.ACCOUNT_BALANCE_ROUNDED, color="#FFD54F", size=18),
                                        ft.Column([ft.Text(account["number"], color="white", size=17, weight=ft.FontWeight.BOLD), ft.Text(", ".join(x for x in (account["bank"], account["name"]) if x), color=SOFT_TEXT, size=12)], spacing=0, tight=True, expand=True)], spacing=10))
            if st["due"]:
                d = st["days_left"]
                children.append(ft.Text(f"Due {st['due'].strftime('%d %b %Y').lstrip('0')} · {due_phrase(d)}", size=13, weight=ft.FontWeight.BOLD,
                                        color=MONEY_RED if d <= 0 else ("#FFB74D" if d <= 7 else MONEY_GREEN)))
            children.append(names_block("Paid", st["paid"], MONEY_GREEN, ft.Icons.CHECK_CIRCLE_ROUNDED))
            children.append(names_block("Yet to pay", st["unpaid"], MONEY_RED, ft.Icons.RADIO_BUTTON_UNCHECKED_ROUNDED))
            children.append(ft.Text(f"As at {datetime.datetime.now().strftime('%d %b %Y, %I:%M %p').lstrip('0')} · from the {APP_NAME} app",
                                    color=SOFT_TEXT, size=10))
            plain = [
                (f"{APP_NAME}", "brand"), (f"{countries.circle()} update", "sub"), ("", "gap"),
                (st["name"], "title"),
                (f"Round {st['round']} of {st['rounds']}" + (f" · {st['month_label']}" if st["month_label"] else ""), "gold"),
                ("", "gap"),
                (f"{st['collector']} collects", "text"),
                (fmt_money(st["full_pot"], 0), "big"),
                (f"{fmt_money(st['contribution'], 0)} each · {fmt_money(st['pot'], 0)} in so far", "soft"),
                *([(f"Pay to: {logic.account_words(account)}", "text")] if account else []),
                ("", "gap"),
            ]
            if st["due"]:
                d = st["days_left"]
                plain.append((f"Due {st['due'].strftime('%d %b %Y').lstrip('0')} · {due_phrase(d)}",
                              "bad" if d <= 0 else ("warn" if d <= 7 else "good")))
                plain.append(("", "gap"))
            plain.append((f"Paid ({len(st['paid'])})", "good"))
            plain += [(f"✔ {n}", "text") for n in st["paid"]] or [("None", "soft")]
            plain.append(("", "gap"))
            plain.append((f"Yet to pay ({len(st['unpaid'])})", "bad"))
            plain += [(f"○ {n}", "text") for n in st["unpaid"]] or [("None", "soft")]
            plain.append(("", "gap"))
            plain.append((f"As at {datetime.datetime.now().strftime('%d %b %Y, %I:%M %p').lstrip('0')} · from the {APP_NAME} app", "soft"))
            open_share_card(
                "Share this round", share_card_shell(children), f"{countries.circle()}_{safe_filename(st['name'])}_Round_{st['round']}",
                share_text=f"{st['name']} · Round {st['round']} of {st['rounds']}: {len(st['paid'])} paid, {len(st['unpaid'])} yet to pay.",
                plain_lines=plain,
            )

        def share_ajo_order(group, when):
            """The whole order in one picture, for the group's chat right after the draw. (Its letters are as large
            for everybody, whatever size the phone uses: there has to be room for the names.)"""
            order, big, planets = list(group.get("order") or []), draw_stage["letters"], logic.ajo_planets(group)
            _naira, fmt_money = money_of(group)
            labels = [logic.ajo_round_label(group, i) for i in range(len(order))]
            each = float(group.get("contribution_amount") or 0)
            about = f"{len(order)} members" + (f"  ·  {fmt_money(each, 0)} each" if each else "")
            medals = {0: "#FFD54F", 1: "#DDE3EC", 2: "#E6A15C"}
            long_names = any(len(name) > 16 for name in order)
            rows = [ft.Row([ft.Container(ft.Text(str(i + 1), size=11 / big, color=INK, weight=ft.FontWeight.W_900), width=24, height=24, border_radius=12, alignment=ft.Alignment(0, 0), bgcolor=medals.get(i, "#B79AE0")),
                            planet_pic(planets[name], 24),
                            ft.Text(name, color="white", size=14 / big, weight=ft.FontWeight.BOLD, expand=True, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS),
                            ft.Text(logic.ajo_round_label(group, i, short=True) if long_names else labels[i], color=SOFT_TEXT, size=12 / big)], spacing=8) for i, name in enumerate(order)]
            children = [brand_header(f"{countries.circle()} order"), ft.Text(group.get("name", countries.circle()), color="white", size=20 / big, weight=ft.FontWeight.BOLD), ft.Text(about, color="#FFD54F", size=12 / big, weight=ft.FontWeight.BOLD)]
            if each:
                children.append(ft.Text(f"Each one collects {fmt_money(each * len(order), 0)}", color="white", size=13 / big))
            children += [ft.Container(ft.Column(rows, spacing=7, tight=True), padding=12, border_radius=12, bgcolor=ft.Colors.with_opacity(0.14, ft.Colors.WHITE)),
                         ft.Text(f"{when} · from the {APP_NAME} app", color=SOFT_TEXT, size=10)]
            plain = [(f"{APP_NAME}", "brand"), (f"{countries.circle()} order", "sub"), ("", "gap"), (group.get("name", countries.circle()), "title"), (about.replace("  ", " "), "gold")]
            plain += [(f"Each one collects {fmt_money(each * len(order), 0)}", "text")] if each else []
            plain += [("", "gap")] + [(f"{i + 1}. {name}", labels[i], "text") for i, name in enumerate(order)] + [("", "gap"), (f"{when} · from the {APP_NAME} app", "soft")]
            open_share_card("Share the order", share_card_shell(children), f"{countries.circle()}_{safe_filename(group.get('name', countries.circle()))}_Order", share_text=f"{group.get('name', countries.circle())}: who collects when. {when}.", plain_lines=plain)

        def share_ajo_member(group, name):
            """The card of one member, to send to him or her: the planet, and when it is their turn."""
            m, big, count = logic.ajo_member(group, name), draw_stage["letters"], len(group.get("order") or [])
            number, label, planet = m["round"], logic.ajo_round_label(group, m["round"] - 1), logic.ajo_planets(group).get(name, 0)
            pot = money_of(group)[0](m["amount"])
            says = {"now": f"collects {pot} now", "later": f"will collect {pot}", "collected": f"has collected {pot}", "skipped": "can still collect"}[m["state"]]
            about = f"Round {number} of {count}" + (f", {label}" if label else "")
            star = "Always pays on time" if m["of"] > 1 and m["paid"] == m["of"] and not m["late"] else ""
            middle = dict(text_align=ft.TextAlign.CENTER, color="white")
            children = [brand_header(f"{countries.circle()} member"),
                        ft.Row([ft.Stack([ft.Container(ft.Image(src="draw_rays.webp", width=250, height=250, opacity=0.75), left=0, top=-14),
                                          ft.Container(crowned_planet(planet, 128) if m["state"] in ("now", "collected") else planet_pic(planet, 128), left=61, top=11 if m["state"] in ("now", "collected") else 47)], width=250, height=210)],
                               alignment=ft.MainAxisAlignment.CENTER),
                        ft.Text(name, size=27 / big, weight=ft.FontWeight.W_900, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS, **middle),
                        ft.Text(says, size=16 / big, weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER, color="#FFD54F"),
                        ft.Text(about, size=13 / big, **middle),
                        *([ft.Row([ft.Icon(ft.Icons.STAR_ROUNDED, color="#FFD54F", size=18), ft.Text(star, color="white", size=13 / big, weight=ft.FontWeight.BOLD)], spacing=5, alignment=ft.MainAxisAlignment.CENTER)] if star else []),
                        ft.Text(f"{group.get('name', countries.circle())} · from the {APP_NAME} app", size=10, text_align=ft.TextAlign.CENTER, color=SOFT_TEXT)]
            plain = [(f"{APP_NAME}", "brand"), (f"{countries.circle()} member", "sub"), ("", "gap"), (name, "title"), (says, "gold"), (about, "text")] \
                + ([(star, "good")] if star else []) + [("", "gap"), (f"{group.get('name', countries.circle())} · from the {APP_NAME} app", "soft")]
            open_share_card(f"Card of {name}", share_card_shell(children), f"{countries.circle()}_{safe_filename(group.get('name', countries.circle()))}_{safe_filename(name)}", share_text=f"{name} {says} in the {countries.circle()} {group.get('name', '')}. {about}.", plain_lines=plain)

        def share_ajo_receipt(group, name, number):
            """The proof that a member has paid for a round, as a picture: for the member to keep, and for the admin to send."""
            r = logic.ajo_receipt(group, name, number)
            if r is None:
                snack("This payment is not confirmed yet.", color="#8E24AA")
                return
            big, naira, circle = draw_stage["letters"], money_of(group)[0], countries.circle()
            planets, ink, soft = logic.ajo_planets(group), "#2A0845", "#6B6078"
            amount, about = naira(r["amount"]), f"Round {r['round']} of {r['of']}" + (f", {r['label']}" if r["label"] else "")
            when = f"{fmt_day(r['on'][:10])}" + (f", {datetime.datetime.fromisoformat(r['on']).strftime('%I:%M %p').lstrip('0')}" if "T" in r["on"] else "") if r["on"] else ""

            def line(label, value, colour=ink):
                return ft.Row([ft.Text(label, color=soft, size=13 / big), ft.Text(value, color=colour, size=13 / big, weight=ft.FontWeight.BOLD, expand=True, text_align=ft.TextAlign.RIGHT, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS)], spacing=10, vertical_alignment=ft.CrossAxisAlignment.START)
            facts = [("From", name), ("To", r["collector"]), ("For", about), ("Group", group.get("name", circle)), *([("Paid late" if r["late"] else "Confirmed", when)] if when else []), ("Receipt", r["code"])]
            stamp = ft.Container(ft.Text("PAID", size=21 / big, weight=ft.FontWeight.W_900, color="#2E8B57"), rotate=-0.22, border=ft.Border.all(3, "#2E8B57"), border_radius=8, padding=ft.Padding(left=10, right=10, top=1, bottom=1), opacity=0.9)
            paper = ft.Container(ft.Column([
                ft.Row([planet_pic(planets.get(name, 0), 46), ft.Column([ft.Text(name, color=ink, size=17 / big, weight=ft.FontWeight.W_900, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS), ft.Text("has paid", color=soft, size=12 / big)], spacing=0, tight=True, expand=True), stamp], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                ft.Text(amount, color=ink, size=fit_size(amount, 232, 34 / big, 14 / big), weight=ft.FontWeight.W_900, text_align=ft.TextAlign.CENTER),
                ft.Divider(height=1, color="#D8CFE3"), *[line(a, b) for a, b in facts]], spacing=9, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH), bgcolor="#FFFFFF", border_radius=14, padding=14)
            card = share_card_shell([brand_header("Payment receipt"), paper, ft.Text("The admin of the group has confirmed this payment.", color="white", size=12 / big, text_align=ft.TextAlign.CENTER), ft.Text(f"From the {APP_NAME} app", color=SOFT_TEXT, size=10, text_align=ft.TextAlign.CENTER)])
            plain = [(f"{APP_NAME}", "brand"), ("Payment receipt", "sub"), ("", "gap"), (amount, "big"), ("PAID", "good"), ("", "gap"), *[(a, b, "text") for a, b in facts], ("", "gap"), ("The admin of the group has confirmed this payment.", "soft"), (f"From the {APP_NAME} app", "soft")]
            open_share_card("Payment receipt", card, f"Receipt_{safe_filename(name)}_{safe_filename(group.get('name', circle))}_round_{r['round']}",
                            share_text=f"Receipt: {name} has paid {amount} to {r['collector']}. {group.get('name', circle)}, {about[0].lower()}{about[1:]}. Receipt {r['code']}.".replace("\u2009", ""), plain_lines=plain)

        def share_ajo_finish(group):
            """The whole cycle in one picture, when its last round is over."""
            order, big, planets = list(group.get("order") or []), draw_stage["letters"], logic.ajo_planets(group)
            done, skipped = logic.ajo_rounds_over(group)
            naira, _full = money_of(group)
            by_round = {h.get("round"): h for h in done}
            heading = "All rounds are over" if skipped else "Cycle complete"
            about = collected_words(len(done), len(order))
            total = f"{naira(sum(float(h.get('amount') or 0) for h in done))} went from hand to hand"
            rows, plain_rows = [], []
            for i, name in enumerate(order):
                h = by_round.get(i + 1)
                value = naira(h.get("amount")) if h else "Skipped"
                rows.append(ft.Row([ft.Icon(ft.Icons.CHECK_CIRCLE_ROUNDED if h else ft.Icons.SKIP_NEXT_ROUNDED, color=MONEY_GREEN if h else SOFT_TEXT, size=18), planet_pic(planets[name], 24),
                                    ft.Text(name, color="white", size=14 / big, weight=ft.FontWeight.BOLD, expand=True, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS),
                                    ft.Text(value, color=GOLD if h else SOFT_TEXT, size=13 / big, weight=ft.FontWeight.BOLD)], spacing=8))
                plain_rows.append((f"{'✔' if h else '○'} {name}", value, "text"))
            when = datetime.datetime.now().strftime("%d %b %Y").lstrip("0")
            children = [brand_header(f"{countries.circle()} result"),
                        ft.Row([ft.Column([ft.Text(group.get("name", countries.circle()), color="white", size=20 / big, weight=ft.FontWeight.BOLD), ft.Text(heading, color="#FFD54F", size=14 / big, weight=ft.FontWeight.BOLD)], spacing=0, tight=True, expand=True),
                                crown_pic(48)], vertical_alignment=ft.CrossAxisAlignment.CENTER),
                        ft.Text(f"{about}. {total}.", color="white", size=13 / big),
                        ft.Container(ft.Column(rows, spacing=7, tight=True), padding=12, border_radius=12, bgcolor=ft.Colors.with_opacity(0.14, ft.Colors.WHITE)),
                        ft.Text(f"{when} · from the {APP_NAME} app", color=SOFT_TEXT, size=10)]
            plain = [(f"{APP_NAME}", "brand"), (f"{countries.circle()} result", "sub"), ("", "gap"), (group.get("name", countries.circle()), "title"), (heading, "gold"), (about, "text"), (total, "text"), ("", "gap")] \
                + plain_rows + [("", "gap"), (f"{when} · from the {APP_NAME} app", "soft")]
            open_share_card("Share the result", share_card_shell(children), f"{countries.circle()}_{safe_filename(group.get('name', countries.circle()))}_Complete", share_text=f"{group.get('name', countries.circle())}: {heading.lower()}. {about}.", plain_lines=plain)

        def share_payslip(result, copy_text):
            children = [
                brand_header("Payslip estimate"),
                share_line("Basic salary", ngn_full(result["basic"])),
                share_line("Housing allowance", ngn_full(result["housing"])),
                share_line("Transport allowance", ngn_full(result["transport"])),
                share_line("Other allowances", ngn_full(result["other"])),
                ft.Divider(height=1, color=ft.Colors.with_opacity(0.3, ft.Colors.WHITE)),
                share_line("Gross pay (monthly)", ngn_full(result["gross_monthly"]), MONEY_GREEN),
                *([share_line("Pension (8%)", f"-{ngn_full(result['pension_monthly'])}", MONEY_RED)] if result["pension_monthly"] else []),
                *([share_line("NHF (2.5%)", f"-{ngn_full(result['nhf_monthly'])}", MONEY_RED)] if result["nhf_monthly"] else []),
                share_line("PAYE tax", f"-{ngn_full(result['paye_monthly'])}", MONEY_RED),
                ft.Container(
                    content=ft.Column([ft.Text("Net pay (monthly)", color=SOFT_TEXT, size=12),
                                       ft.Text(ngn_full(result["net_monthly"]), color="#FFD54F", size=26, weight=ft.FontWeight.BOLD)],
                                      spacing=2, tight=True),
                    padding=12, border_radius=12, bgcolor=ft.Colors.with_opacity(0.14, ft.Colors.WHITE),
                ),
                ft.Text("Estimate for guidance only, using the Nigeria Tax Act 2025 bands. Not an official payslip. "
                        f"Made with the {APP_NAME} app.", color=SOFT_TEXT, size=10),
            ]
            plain = [
                (f"{APP_NAME}", "brand"), ("Payslip estimate", "sub"), ("", "gap"),
                ("Basic salary", ngn_full(result["basic"]), "text"),
                ("Housing allowance", ngn_full(result["housing"]), "text"),
                ("Transport allowance", ngn_full(result["transport"]), "text"),
                ("Other allowances", ngn_full(result["other"]), "text"),
                ("", "gap"),
                ("Gross pay (monthly)", ngn_full(result["gross_monthly"]), "good"),
                *([("Pension (8%)", f"-{ngn_full(result['pension_monthly'])}", "bad")] if result["pension_monthly"] else []),
                *([("NHF (2.5%)", f"-{ngn_full(result['nhf_monthly'])}", "bad")] if result["nhf_monthly"] else []),
                ("PAYE tax", f"-{ngn_full(result['paye_monthly'])}", "bad"),
                ("", "gap"),
                ("Net pay (monthly)", "soft"),
                (ngn_full(result["net_monthly"]), "big"),
                ("", "gap"),
                ("Estimate for guidance only, using the Nigeria Tax Act 2025 bands. Not an official payslip. "
                 f"Made with the {APP_NAME} app.", "soft"),
            ]
            open_share_card("Share payslip", share_card_shell(children), "Payslip_Estimate",
                            share_text=f"My payslip estimate from {APP_NAME}", copy_text=copy_text, plain_lines=plain)

        # -------------------- DEBTS: who owes you, and who you owe --------------------
        async def load_debts():
            try:
                raw = await prefs.get("debts")
                items = json.loads(raw) if raw else []
                return [d for d in items if isinstance(d, dict) and d.get("id")] if isinstance(items, list) else []
            except Exception:
                return []

        async def save_debts(items):
            return (await prefs.set("debts", json.dumps(items))) is not False

        async def debts_changed():
            await refresh_open_page()

        # Money that comes in with the same amount and the same name (or note) as a debt marks that debt
        # as paid, and the same goes for money you pay back. When only one of the two is the same, the
        # Debts page asks.
        debt_lock, debt_maybe = asyncio.Lock(), {}

        async def settle_debts(fresh=None):
            """Looks in Money for debts that are paid. fresh: entries that came in just now, with the full
            text of their bank alert. Returns [(debt, entry)] of the debts that were marked."""
            async with debt_lock:
                debts = await load_debts()
                debt_maybe.clear()
                if not debts:
                    return []
                entries, book = await load_transactions(), active_profile_state["value"]
                if txn_read["failed"]:
                    return []
                changed = logic.debts_follow_money(debts, entries, book, datetime.date.today()) if entries else 0
                paid, maybe = logic.match_debts(debts, entries, {logic.entry_key(t): t.get("_desc") or "" for t in fresh or []})
                for debt, entry in paid:
                    logic.pay_debt(debt, entry)
                    debt["payments"][-1]["book"] = book
                if (paid or changed) and not await save_debts(debts):
                    return []
                debt_maybe.update(maybe)
                return paid

        def paid_words(paid):
            """'Tunde paid you ₦20,000.' for the message on the phone."""
            words = [(f"{d.get('person')} paid you {naira(t.get('amount'))}." if d.get("kind") == "owed_to_me" else f"You paid {d.get('person')} {naira(t.get('amount'))}.").replace("\u2009", "")
                     for d, t in paid[:3]]
            return " ".join(words) + (f" And {len(paid) - 3} more." if len(paid) > 3 else "")

        async def say_paid(paid):
            if paid:
                await asyncio.sleep(0.5)
                snack(paid_words(paid) + f" The debt{'s are' if len(paid) > 1 else ' is'} marked as paid.", color="#2E8B57", seconds=5)

        async def settle_ajo(fresh=None):
            """Looks in Money for what members paid into the Ajo groups you run, and ticks them. fresh: entries that
            came in just now, with the full text of their bank alert. Returns what was ticked."""
            try:
                if not any(g.get("is_admin", True) and g.get("order") for g in await load_ajo_groups()):
                    return []
                entries, debts = await load_transactions(), await load_debts()
                if txn_read["failed"]:
                    return []
                taken = {p.get("entry") for d in debts for p in d.get("payments") or [] if p.get("entry")}
                groups = await load_ajo_groups()  # only now: a tap on the Ajo page in the meantime must not get lost
                before = {g["id"]: json.dumps(g) for g in groups}
                ticked, changed = logic.ajo_follow_money(groups, entries, datetime.datetime.now().isoformat(timespec="minutes"),
                                                         {logic.entry_key(t): t.get("_desc") or "" for t in fresh or []}, taken, saved_name_state["value"])
                if changed and not await save_ajo_groups(groups):
                    return []
                now = {g["id"]: group_fingerprint(g) for g in groups}
                for d in ticked:
                    d["before"], d["after"] = before[d["id"]], now[d["id"]]
                return ticked
            except Exception as ex:
                remember_problem("Groups and Money", ex)
                return []

        def ticked_words(ticked):
            """'Ese paid ₦50,000 into the Ajo “Ovie”.'"""
            words = [f"{d['member']} paid {naira(d['amount'])} into the {countries.circle()} “{d['group']}”.".replace("\u2009", "") for d in ticked[:3]]
            return " ".join(words) + (f" And {len(ticked) - 3} more." if len(ticked) > 3 else "")

        async def say_ticked(ticked):
            await asyncio.sleep(0.5)
            if len({d["id"] for d in ticked}) == 1:
                offer_group_undo(ticked_words(ticked), ticked[0]["id"], ticked[0]["before"], ticked[0]["after"])
            else:
                snack(ticked_words(ticked), color="#2E8B57", seconds=6)

        async def _settle_debts_for(fresh):
            """Bank alerts came in: tell which debts they paid."""
            try:
                paid = await settle_debts(fresh)
            except Exception as ex:
                remember_problem("Debts and bank alerts", ex)
                return
            ticked = await settle_ajo(fresh)
            if paid:
                words = paid_words(paid)
                native_notify("Debt paid ✓", words, notif_id=zlib.crc32(("debtpaid" + words).encode("utf-8")))
                await say_paid(paid)
            if ticked:
                words = ticked_words(ticked)
                native_notify(f"{countries.circle()} payment ✓", words, notif_id=zlib.crc32(("ajopaid" + words).encode("utf-8")))
            await refresh_if_open("Debts", "Home", "Tools", *(["Ajo Groups"] if any(d["id"] == ajo_now["id"] for d in ticked) else []))
            if ticked:
                await say_ticked(ticked)

        settings_actions["debts"] = _settle_debts_for

        def debt_when(debt, today_d):
            """('Due in 5 days', colour) for an open debt."""
            due = logic.debt_due(debt)
            if due is None:
                return "No date set", SOFT_TEXT
            days = (due - today_d).days
            day = f"{due.day} {due.strftime('%b')}" + ("" if due.year == today_d.year else f" {due.year}")
            if days < 0:
                return f"Late by {-days} day{'s' if days != -1 else ''} ({day})", MONEY_RED
            if days == 0:
                return "Due today", "#FFB74D"
            return f"Due in {days} day{'s' if days != 1 else ''} ({day})", "#FFB74D" if days <= 7 else SOFT_TEXT

        debts_body = ft.Column([], spacing=12, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

        def debt_paid_text(debt):
            """'Paid 24 Dec (bank alert)'"""
            day, last = logic.debt_paid_on(debt), (debt.get("payments") or [{}])[-1]
            return "Paid" + (f" {day.day} {day.strftime('%b')}" if day else "") + (" (bank alert)" if last.get("alert") else "")

        async def refresh_debts_ui():
            try:
                await settle_debts()
            except Exception as ex:
                remember_problem("Debts and Money", ex)
            today_d = datetime.date.today()
            debts = logic.debts_in_order(await load_debts())
            to_me, i_owe = logic.debt_totals(debts)

            def total(label, value, colour):
                return ft.Container(ft.Column([ft.Text(label, size=12, color=SOFT_TEXT), ft.Text(naira(value), size=20, color=colour, weight=ft.FontWeight.W_800,
                                                                                                 max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)], spacing=0, tight=True), expand=True)

            def debt_row(d):
                left = logic.debt_left(d)
                settled = left <= 0
                mine = d.get("kind") == "owed_to_me"
                colour = MONEY_GREEN if mine or settled else MONEY_RED
                when, when_colour = (debt_paid_text(d), MONEY_GREEN) if settled else debt_when(d, today_d)
                try:
                    whole = float(d.get("amount") or 0)
                except (TypeError, ValueError):
                    whole = 0.0
                right = [ft.Text(naira(whole if settled else left), size=15, color=SOFT_TEXT if settled else "white", weight=ft.FontWeight.W_800)]
                if settled:
                    right.append(ft.Container(ft.Text("Paid", size=11, color="#06331C", weight=ft.FontWeight.W_800), bgcolor=MONEY_GREEN, border_radius=8,
                                              padding=ft.Padding(left=8, right=8, top=1, bottom=1)))
                elif left < whole:
                    right.append(ft.Text(f"of {naira(whole)}", size=11, color=SOFT_TEXT))
                row = ft.Container(
                    ft.Row([ft.Container(ft.Icon(ft.Icons.CHECK_ROUNDED, size=20, color=colour) if settled else
                                         ft.Text((d.get("person") or "?").strip()[:1].upper(), size=16, color=colour, weight=ft.FontWeight.W_800), width=40, height=40,
                                         border_radius=20, bgcolor=ft.Colors.with_opacity(0.16, colour), alignment=ft.Alignment(0, 0)),
                            ft.Column([ft.Text(d.get("person", ""), size=15, color="white", weight=ft.FontWeight.BOLD, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                                       ft.Text(when + (f", {d['note']}" if d.get("note") else ""), size=12, color=when_colour, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)],
                                      spacing=0, tight=True, expand=True),
                            ft.Column(right, spacing=0, tight=True, horizontal_alignment=ft.CrossAxisAlignment.END)],
                           spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    on_click=lambda e: open_debt_dialog(d), ink=True, border_radius=12, padding=ft.Padding(left=2, right=2, top=5, bottom=5))
                entry = debt_maybe.get(d["id"]) if not settled else None
                return ft.Column([row, maybe_paid(d, entry, left)], spacing=2, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH) if entry else row

            def maybe_paid(d, entry, left):
                """Money that may be this debt: the app is not sure, so it asks."""
                person, amount = d.get("person", ""), float(entry.get("amount") or 0)
                mine, part = d.get("kind") == "owed_to_me", amount < left - 1
                source = re.sub(r"^\s*Auto:\s*", "", str(entry.get("note") or entry.get("category") or "")).strip()[:40]
                text = (f"{naira(amount)} {'came in' if mine else 'went out'} {day_name(entry.get('date', '')).lower() if day_name(entry.get('date', '')) in ('Today', 'Yesterday') else 'on ' + day_name(entry.get('date', ''))}"
                        + (f" ({source})" if source else "") + ". " + (f"Take it off what {person} owes you?" if mine and part else f"Take it off what you owe {person}?" if part
                                                                        else f"Did {person} pay you back?" if mine else f"Did you pay {person} back?"))

                async def answer(yes):
                    items = await load_debts()
                    for x in items:
                        if x["id"] == d["id"]:
                            if yes:
                                logic.pay_debt(x, entry, sure=not part)
                                x["payments"][-1]["book"] = active_profile_state["value"]
                            else:  # and don't ask again about others of the same amount that are there already
                                same = [logic.entry_key(t) for t in await load_transactions() if t.get("type") == entry.get("type") and abs(float(t.get("amount") or 0) - amount) < 1
                                        and str(t.get("date") or "") >= str(d.get("created") or "")]
                                x["not_entries"] = list(dict.fromkeys((x.get("not_entries") or []) + [logic.entry_key(entry)] + same))[-200:]
                    if await save_debts(items):
                        await debts_changed()

                async def yes(e):
                    await answer(True)

                async def no(e):
                    await answer(False)
                return ft.Container(ft.Column([
                    ft.Text(text, size=12, color="white"),
                    ft.Row([link_button("Yes" if part else "Yes, it is paid", yes), link_button("No", no)], spacing=0)], spacing=0, tight=True),
                    bgcolor=ft.Colors.with_opacity(0.14, GOLD), border_radius=12, padding=ft.Padding(left=12, right=8, top=8, bottom=0), margin=ft.Margin(left=0, right=0, top=0, bottom=4))

            def section(title, kind, empty):
                items = [d for d in debts if d.get("kind") == kind]
                return panel([card_title(ft.Icons.SOUTH_WEST_ROUNDED if kind == "owed_to_me" else ft.Icons.NORTH_EAST_ROUNDED, title,
                                         color=MONEY_GREEN if kind == "owed_to_me" else MONEY_RED,
                                         trailing=link_button("+ Add", lambda e: open_debt_form(kind)))]
                             + ([debt_row(d) for d in items] or [ft.Text(empty, color=SOFT_TEXT, size=13)]), spacing=6)
            debts_body.controls = [
                panel([ft.Row([total("Owed to you", to_me, MONEY_GREEN), total("You owe", i_owe, MONEY_RED)], spacing=10)]),
                section("People who owe you", "owed_to_me", "Lent someone money? Add it here with the date they promised, and the app reminds you."),
                section("People you owe", "i_owe", "Borrowed money, or bought something on credit? Add it so the date never passes you by."),
                panel([*([nav_row(ft.Icons.FLAG_ROUNDED, MONEY_GREEN, "My plan out of debt", "Which one to pay first, and when you are free", page_opener("Debt plan"))] if i_owe else []),
                       nav_row(ft.Icons.CALCULATE_ROUNDED, "#90CAF9", "What does a loan cost?", "What you pay every month, and in all", page_opener("Loan"))], spacing=8),
            ]

        async def record_debt_in_tracker(kind, paying_back, amount, person, debt_id):
            """Money that really moved: lending is money out, borrowing is money in, and the other way
            round when it is paid back."""
            money_in = (kind == "owed_to_me") == paying_back
            what = (f"{person} paid back" if paying_back else f"Lent to {person}") if kind == "owed_to_me" else \
                   (f"Paid back {person}" if paying_back else f"Borrowed from {person}")
            return await save_new_entries([{
                "type": "income" if money_in else "expense", "category": "Borrowed" if "Borrowed" in CATEGORY_OPTIONS else "Other",
                "amount": amount, "charge": 0.0, "note": what[:100], "date": datetime.date.today().isoformat(),
                "time": datetime.datetime.now().strftime("%H:%M"), "debt": debt_id}])

        def open_debt_form(kind, debt=None):
            """Add a debt, or change one."""
            editing = debt is not None
            now = debt or {}
            mine = kind == "owed_to_me"
            person_field = dlg_field(value=now.get("person", ""), hint_text="e.g. Tunde", max_length=40, capitalization=ft.TextCapitalization.WORDS)
            amount_field = dlg_field(value=plain_number(now.get("amount")), hint_text=f"e.g. {countries.example(20_000)}",
                                     keyboard_type=ft.KeyboardType.NUMBER, max_length=15)
            note_field = dlg_field(value=now.get("note", ""), hint_text="e.g. for school fees", max_length=60, capitalization=ft.TextCapitalization.SENTENCES)
            due_state = {"d": logic.debt_due(now)}
            date_text = ft.Text("", color=INK, size=13, weight=ft.FontWeight.BOLD)
            error_text = ft.Text("", color="red", size=12, visible=False)
            also_box = ft.Checkbox(value=False, active_color="#2E8B57",
                                   label=f"Also record it as money {'out' if mine else 'in'}",
                                   label_style=ft.TextStyle(color=DARK_TEXT, size=13))
            busy = {"v": False}

            def show_date():
                d = due_state["d"]
                date_text.value = f"{d.strftime('%a')} {d.day} {d.strftime('%b %Y')}" if d else "Pick a date (optional)"

            def on_date(e):
                if e.control.value:
                    due_state["d"] = picked_to_date(e.control.value)
                    show_date()
                    redraw()
            show_date()
            picker = ft.DatePicker(first_date=datetime.datetime.now() - datetime.timedelta(days=365), last_date=datetime.datetime.now() + datetime.timedelta(days=3650),
                                   on_change=on_date)

            async def save(e):
                if busy["v"]:
                    return
                person = " ".join((person_field.value or "").split())
                try:
                    amount = to_number(amount_field.value, required=True)
                except (ValueError, TypeError):
                    amount = 0.0
                paid = sum(float(p.get("amount") or 0) for p in now.get("payments") or [])
                problem = ("Write the person's name." if not person else "Enter the amount." if amount <= 0
                           else f"{naira(paid)} is already paid, so the amount can't be less than that." if amount < paid else "")
                if problem:
                    error_text.value, error_text.visible = problem, True
                    redraw()
                    return
                busy["v"] = True
                items = await load_debts()
                fields = {"person": person, "amount": amount, "note": (note_field.value or "").strip(),
                          "due": due_state["d"].isoformat() if due_state["d"] else ""}
                if editing:
                    for d in items:
                        if d["id"] == now["id"]:
                            d.update(fields)
                else:
                    new_id = new_ajo_id()
                    items.append({"id": new_id, "kind": kind, "payments": [], "created": datetime.date.today().isoformat(), **fields})
                if not await save_debts(items):
                    busy["v"] = False
                    return
                if not editing and also_box.value:
                    await record_debt_in_tracker(kind, False, amount, person, new_id)
                if due_state["d"]:
                    request_notify_permission()
                page.pop_dialog()
                await debts_changed()
                snack("Saved." if editing else (f"{person} owes you {naira(amount)}." if mine else f"You owe {person} {naira(amount)}."), color="#2E8B57")

            show_dialog(ft.AlertDialog(
                scrollable=True, modal=True, bgcolor="#FFFFFF",
                title=ft.Text("Change debt" if editing else ("Someone owes you" if mine else "You owe someone"), color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                content=ft.Container(ft.Column([
                    field_with_caption("Who?", person_field, on_white=True),
                    field_with_caption(f"How much? ({SIGN})", amount_field, on_white=True),
                    field_with_caption("When will it be paid back?", ft.ElevatedButton(content=date_text, on_click=lambda e: show_dialog(picker), style=ft.ButtonStyle(bgcolor="#FFD700")), on_white=True),
                    field_with_caption("Note (optional)", note_field, on_white=True),
                    *([] if editing else [also_box]), error_text], tight=True, spacing=12), width=300),
                actions=[ft.TextButton("Cancel", on_click=lambda e: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT)),
                         ft.ElevatedButton("Save", on_click=save, style=ft.ButtonStyle(bgcolor="#2E8B57", color="white"))],
                actions_alignment=ft.MainAxisAlignment.END,
            ))

        def open_debt_dialog(debt):
            """One debt: what is left, the payments so far, and what you can do with it."""
            mine = debt.get("kind") == "owed_to_me"
            left = logic.debt_left(debt)
            person = debt.get("person", "")
            when, _c = debt_when(debt, datetime.date.today())
            pay_field = dlg_field(value=plain_number(left), keyboard_type=ft.KeyboardType.NUMBER, max_length=15)
            also_box = ft.Checkbox(value=False, active_color="#2E8B57", label=f"Also record it as money {'in' if mine else 'out'}",
                                   label_style=ft.TextStyle(color=DARK_TEXT, size=13))
            error_text = ft.Text("", color="red", size=12, visible=False)
            busy = {"v": False}

            async def record(e):
                if busy["v"]:
                    return
                try:
                    amount = to_number(pay_field.value, required=True)
                except (ValueError, TypeError):
                    amount = 0.0
                if amount <= 0 or amount > left + 0.005:
                    error_text.value = "Enter the amount paid." if amount <= 0 else f"Only {naira(left)} is left."
                    error_text.visible = True
                    redraw()
                    return
                busy["v"] = True
                items = await load_debts()
                done = False
                for d in items:
                    if d["id"] == debt["id"]:
                        d["payments"] = (d.get("payments") or []) + [{"date": datetime.date.today().isoformat(), "amount": amount}]
                        done = logic.debt_left(d) <= 0
                if not await save_debts(items):
                    busy["v"] = False
                    return
                if also_box.value:
                    await record_debt_in_tracker(debt.get("kind"), True, amount, person, debt["id"])
                page.pop_dialog()
                await debts_changed()
                snack(f"Paid! {person} {'owes you' if mine else 'is owed'} nothing now." if done else f"Recorded. {naira(left - amount)} is left.", color="#2E8B57", seconds=4)

            async def remind(e):
                due = logic.debt_due(debt)
                text = (f"Hello {person}, a gentle reminder about the {naira(left).replace(chr(8201), '')}"
                        + (f" for {debt['note']}" if debt.get("note") else "")
                        + (f", due on {due.day} {due.strftime('%B')}" if due else "") + ". Please let me know when you can send it. Thank you.")
                await send_on_whatsapp(text)

            def change(e):
                page.pop_dialog()
                open_debt_form(debt.get("kind"), debt)

            def ask_delete(e):
                async def do_delete(ev):
                    await save_debts([d for d in await load_debts() if d["id"] != debt["id"]])
                    page.pop_dialog()
                    await debts_changed()
                page.pop_dialog()
                show_dialog(ft.AlertDialog(
                    modal=True, bgcolor="#FFFFFF", title=ft.Text("Delete this debt?", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                    content=ft.Text(f"{person}, {naira(debt.get('amount'))}. Its payments are removed with it.", color=DARK_TEXT, size=13),
                    actions=[ft.TextButton("Cancel", on_click=lambda ev: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT)),
                             ft.ElevatedButton("Delete", on_click=do_delete, style=ft.ButtonStyle(bgcolor="#C62828", color="white"))],
                    actions_alignment=ft.MainAxisAlignment.END))

            def payment_line(p):
                line = ft.Row([ft.Text(fmt_txn_when({"date": p.get("date", "")}), color=DARK_TEXT, size=13, expand=True),
                               ft.Text(naira(p.get("amount")), color="#2E7D32", size=13, weight=ft.FontWeight.BOLD)])
                if not p.get("entry"):
                    return line

                async def not_this(e):
                    """The app took somebody else's money for this debt: the debt is open again."""
                    items = await load_debts()
                    for d in items:
                        if d["id"] == debt["id"]:
                            d["payments"] = [x for x in d.get("payments") or [] if x.get("entry") != p["entry"]]
                            d["not_entries"] = ((d.get("not_entries") or []) + [p["entry"]])[-200:]
                    if await save_debts(items):
                        page.pop_dialog()
                        await debts_changed()
                        snack(f"{naira(p.get('amount'))} no longer counts for {person}.", seconds=4)
                return ft.Column([line, ft.Row([ft.Text(("Bank alert: " if p.get("alert") else "In Money: ") + (p.get("from") or "no note"), size=11, color="#757575", expand=True, max_lines=2,
                                                        overflow=ft.TextOverflow.ELLIPSIS),
                                                ft.TextButton(content=ft.Text("Not this one", size=12, color="#C62828", weight=ft.FontWeight.BOLD), on_click=not_this)],
                                               vertical_alignment=ft.CrossAxisAlignment.CENTER)], spacing=0, tight=True)
            payments = [payment_line(p) for p in debt.get("payments") or []]
            body = [ft.Text(f"{naira(left)} left of {naira(debt.get('amount'))}" if left > 0 else f"{naira(debt.get('amount'))}, paid",
                            color=PURPLE_TEXT, size=17, weight=ft.FontWeight.BOLD),
                    ft.Text((when if left > 0 else debt_paid_text(debt)) + (f"\n{debt['note']}" if debt.get("note") else ""), color="#666666", size=13)]
            if payments:
                body += [ft.Text("Paid so far", color=PURPLE_TEXT, size=13, weight=ft.FontWeight.BOLD)] + payments
            if left > 0:
                body += [ft.Divider(height=1, color="#DDDDDD"),
                         field_with_caption(f"Record a payment ({SIGN})", pay_field, on_white=True), also_box, error_text,
                         ft.ElevatedButton("They paid me" if mine else "I paid", on_click=record, style=ft.ButtonStyle(bgcolor="#2E8B57", color="white"))]
                if mine:
                    body.append(ft.OutlinedButton(
                        content=ft.Row([ft.Icon(ft.Icons.SEND_ROUNDED, size=16, color="#2E8B57"), ft.Text("Remind on WhatsApp", color="#2E8B57", weight=ft.FontWeight.BOLD)],
                                       spacing=6, tight=True, alignment=ft.MainAxisAlignment.CENTER),
                        on_click=remind, style=ft.ButtonStyle(side=ft.BorderSide(1, "#2E8B57"))))
            show_dialog(ft.AlertDialog(
                scrollable=True, modal=True, bgcolor="#FFFFFF",
                title=ft.Text((f"{person} owes you" if mine else f"You owe {person}") if left > 0 else (f"{person} paid you" if mine else f"You paid {person}"), color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                content=ft.Container(ft.Column(body, tight=True, spacing=10, horizontal_alignment=ft.CrossAxisAlignment.STRETCH), width=300),
                actions=[ft.TextButton("Delete", on_click=ask_delete, style=ft.ButtonStyle(color="#C62828")),
                         ft.TextButton("Change", on_click=change, style=ft.ButtonStyle(color=PURPLE_TEXT)),
                         ft.TextButton("Close", on_click=lambda e: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT))],
                actions_alignment=ft.MainAxisAlignment.END,
            ))

        # -------------------- TOOLS AND SETTINGS PAGES --------------------
        def nav_row(icon, colour, title, text="", on_click=None, trailing=None):
            return ft.Container(
                ft.Row([icon_tile(icon, colour),
                        ft.Column([ft.Text(title, size=15, color="white", weight=ft.FontWeight.BOLD)] + ([ft.Text(text, size=12, color=SOFT_TEXT)] if text else []),
                                  spacing=0, tight=True, expand=True),
                        trailing if trailing is not None else ft.Icon(ft.Icons.CHEVRON_RIGHT_ROUNDED, color=SOFT_TEXT, size=20)],
                       spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                on_click=on_click, ink=on_click is not None, border_radius=12, padding=ft.Padding(left=2, right=2, top=5, bottom=5))

        def page_opener(name):
            async def go(e):
                await open_page(name)
            return go

        tools_body = ft.Column([], spacing=12, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

        async def open_play_page():
            try:
                show_in_play_store()
            except Exception:  # a phone without the Play Store, or a computer
                if not await open_link(PLAY_PAGE):
                    snack("This phone could not open Google Play.", color="#C62828")

        async def update_app(e):
            """Google Play shows the Update button when there is a newer version. (Your personal app isn't there: its
            builds are on GitHub, the newest on top.)"""
            if not is_personal_build():
                await open_play_page()
            elif not await open_link(PERSONAL_BUILDS):
                snack("This phone could not open the page with your builds.", color="#C62828")

        async def refresh_tools_ui():
            to_me, i_owe = logic.debt_totals(await load_debts())
            debt_text = ", ".join(x for x in ((f"{naira(to_me)} owed to you" if to_me else ""), (f"you owe {naira(i_owe)}" if i_owe else "")) if x)
            hidden = (await prefs.get("hide_amounts")) == "1"
            version_text = f"You have Build {BUILD or '?'}. See your newest builds" if is_personal_build() else f"You have version {RELEASE}. Look for a newer one"

            words = {"debts": (debt_text if debt_text and not hidden else "") or "Who owes you, who you owe, and what a loan costs", "weather": await my_weather.in_a_line(),
                     "galaxy": f"{len(await my.found())} of {len(habits.WORLDS)} worlds discovered", "storm": await storm_words(), "update": version_text, "trading": await trade_words(),
                     "widget": "The one on your screen is the small size. Tap for the large one" if small_widget() else "Your money, the rates and what comes next, on your phone's own screen"}
            there = all_tools()

            def section(title, keys):
                return panel([ft.Text(title, size=13, color=CAPTION_GOLD, weight=ft.FontWeight.W_800)] + [nav_row(*there[k][:3], words.get(k) or there[k][4], there[k][5]) for k in keys if k in there], spacing=8)
            tools_body.controls = [section(title, keys) for title, keys in TOOL_SECTIONS]

        TOOL_SECTIONS = (("My money", ("calendar", "own", "debts", "cash", "repeat", "salary", "housing", "trading")), ("Look it up", ("receipts", "documents", "search", "weather", "rates", "excel", "office")),
                         ("Look back, and have fun", ("year", "week", "challenges", "galaxy", "storm")), ("The app", ("alerts", "favourites", "widget", "backup", "settings", "guide", "update")))
        NOT_FOR_HOME = ("favourites", "widget", "settings", "guide", "update")  # (these are not opened every day)

        def all_tools():
            """{key: (icon, colour, title, a short title for Home, what it does, what a tap does)}: everything that this phone and this country have."""
            year, i = my_year.suggested(), ft.Icons

            async def open_this_year(e):
                await my_year.open(year)
            out = {
                "calendar": (i.CALENDAR_MONTH_ROUNDED, "#4DD0E1", "Money calendar", "Calendar", "What comes in and goes out, day by day", page_opener("Calendar")),
                "own": (i.DIAMOND_ROUNDED, "#B39DDB", "What I own", "I own", "Minus what you owe, and how long it would last", page_opener("Standing")),
                "debts": (i.HANDSHAKE_ROUNDED, "#CE93D8", "Debts", "Debts", "Who owes you, and who you owe", page_opener("Debts")),
                "cash": (i.MENU_BOOK_ROUNDED, GOLD, "Petty Cash Book", "Cash book", "What each bird, goat or bag costs you", page_opener("Cash Book")),
                "repeat": (i.REPEAT_ROUNDED, "#80E8D0", "Repeating entries", "Repeating", "Rent, salary and bills, added by themselves", manage_recurring_dialog),
                "trading": (i.CANDLESTICK_CHART_ROUNDED, "#5DE88C", "Forex trading", "Trading", "Lot calculator, journal from MT5, market clock", page_opener("Trading")),
                "weather": (i.BEACH_ACCESS_ROUNDED, "#4FC3F7", "Weather", "Weather", "Sun, rain and heat, at home and at work", page_opener("Weather")),
                "rates": (i.CURRENCY_EXCHANGE_ROUNDED, "#AED581", "Today's rates", "Rates", "What dollars, pounds and others cost today", page_opener("Rates")),
                "search": (i.SEARCH_ROUNDED, "#64B5F6", "Search", "Search", "Any entry of any month, by word or amount", open_search),
                "excel": (i.TABLE_CHART_ROUNDED, "#81C784", "Export to Excel", "Excel", "Your entries as a file, with totals", export_excel),
                "year": (i.AUTO_AWESOME_ROUNDED, GOLD, f"My {year}", f"My {year}", "Watch your year, and share it as a picture", open_this_year),
                "week": (i.INSIGHTS_ROUNDED, "#80E8D0", "My week", "My week", "How it compares, in one picture", page_opener("My Week")),
                "challenges": (i.EMOJI_EVENTS_ROUNDED, "#FFB74D", "Savings challenges", "Challenges", "A little every day, 52 weeks and more", page_opener("Challenges")),
                "galaxy": (i.PUBLIC_ROUNDED, "#B39DDB", "My galaxy", "My galaxy", "The worlds you have discovered", page_opener("My Galaxy")),
                "storm": (i.ROCKET_LAUNCH_ROUNDED, "#FF8A65", "Bill Storm", "Bill Storm", "A game among your worlds", play_storm),
                "favourites": (i.PUSH_PIN_ROUNDED, "#F48FB1", "My favourites on Home", "", "Choose up to 4 of these tools", open_favourites),
                "backup": (i.BACKUP_ROUNDED, "#64B5F6", "Backup & restore", "Backup", "Keep your records safe", open_backup_dialog),
                "settings": (i.SETTINGS_ROUNDED, "#B0BEC5", "Settings", "Settings", "Galaxy mode, app lock, your name", page_opener("Settings")),
                "guide": (i.HELP_ROUNDED, GOLD, "How to use the app", "Guide", "Simple steps for everything", page_opener("Guide")),
            }
            if countries.at_home():  # these two follow Nigerian law and practice, so they are only shown there
                out["salary"] = (i.WORK_ROUNDED, "#FF8A80", "Salary and PAYE", "Salary", "Your take-home pay after tax, pension and NHF", page_opener("Salary"))
                out["housing"] = (i.HOME_WORK_ROUNDED, "#FFB74D", "Housing upfront", "Housing", "Your housing money for the year, at once", page_opener("Housing"))
            if not ONLINE:  # (online it is always the newest one)
                out["receipts"] = (i.RECEIPT_LONG_ROUNDED, "#FFAB91", "My receipts", "Receipts", "Photos of them, on your entries", page_opener("Receipts"))
                out["documents"] = (i.BADGE_ROUNDED, "#80CBC4", "My documents", "Documents", "NIN slip, driver's licence, voter's card, passport" if countries.at_home() else "ID card, driver's licence, passport and more", page_opener("Documents"))
                out["office"] = (i.FOLDER_OPEN_ROUNDED, "#90CAF9", "Office and PDF files", "Files", "Read and change PDF, Word and Excel", page_opener("Office"))
                out["update"] = (i.SYSTEM_UPDATE_ROUNDED, "#AED581", "Update app", "Update", "Look for a newer one", update_app)
            if is_personal_build():
                out["alerts"] = (i.SYNC_ROUNDED, "#81C784", "Bank alerts", "Alerts", "Read from your SMS and notifications", open_notification_sync_dialog)
            if widget["it"] is not None:
                out["widget"] = (i.WIDGETS_ROUNDED, GOLD, "Widget", "Widget", "Your money on your phone's own screen", put_widget_on_screen)
            return out

        # ---- your favourites: the tools that stand on Home
        MOST_FAVOURITES = 4

        async def my_favourites():
            """Their keys, in your order. An empty list: you don't want any on Home."""
            try:
                mine = json.loads(await prefs.get("home_tools") or "null")
            except Exception:
                mine = None
            there = all_tools()
            return [k for k in (mine if isinstance(mine, list) else ("calendar", "own", "debts", "search")) if k in there and k not in NOT_FOR_HOME][:MOST_FAVOURITES]

        async def favourites_card():
            keys, there = await my_favourites(), all_tools()
            if not keys:
                return None
            small = max(1.0, draw_stage["letters"])

            def tile(icon, colour, title, handler, quiet=False):
                return ft.Container(ft.Column([ft.Container(ft.Icon(icon, color=colour, size=20 if quiet else 24), width=46, height=46, border_radius=16, alignment=ft.Alignment(0, 0),
                                                            bgcolor=None if quiet else ft.Colors.with_opacity(0.16, colour)),
                                               ft.Text(title, size=11 / small ** 0.6, color=SOFT_TEXT if quiet else "white", weight=ft.FontWeight.BOLD, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS, text_align=ft.TextAlign.CENTER)],
                                              spacing=4, tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER), expand=True, on_click=handler, ink=True, border_radius=14, padding=ft.Padding(left=0, right=0, top=5, bottom=5))
            return card(ft.Row([tile(there[k][0], there[k][1], there[k][3], there[k][5]) for k in keys] + [tile(ft.Icons.TUNE_ROUNDED, SOFT_TEXT, "Change", open_favourites, True)], spacing=2),
                        padding=ft.Padding(left=6, right=6, top=7, bottom=6), border_radius=20)

        async def open_favourites(e=None):
            """Which tools stand on Home: tap them in the order you want."""
            there, mine = {k: v for k, v in all_tools().items() if k not in NOT_FOR_HOME}, await my_favourites()
            chips, count = ft.Row([], wrap=True, spacing=7, run_spacing=7), ft.Text("", size=12, color="#666666")

            def paint(full=False):
                def choose(key):
                    def go(ev):
                        if key in mine:
                            mine.remove(key)
                        elif len(mine) < MOST_FAVOURITES:
                            mine.append(key)
                        paint(key not in mine and len(mine) >= MOST_FAVOURITES)
                        redraw()
                    return go

                def chip(key):
                    icon, _colour, title = there[key][:3]
                    on = key in mine
                    return ft.Container(ft.Row([ft.Container(ft.Text(str(mine.index(key) + 1), size=11, color=INK, weight=ft.FontWeight.W_900), width=18, height=18, border_radius=9, bgcolor=GOLD, alignment=ft.Alignment(0, 0)) if on else ft.Icon(icon, size=17, color=PURPLE_TEXT),
                                                ft.Text(title, size=12, color="white" if on else PURPLE_TEXT, weight=ft.FontWeight.BOLD)], spacing=6, tight=True), on_click=choose(key), ink=True, border_radius=16,
                                        bgcolor="#2E8B57" if on else "#F3EEF8", padding=ft.Padding(left=10, right=12, top=8, bottom=8))
                chips.controls = [chip(k) for _title, keys in TOOL_SECTIONS for k in keys if k in there]
                count.value = f"{MOST_FAVOURITES} fit on Home. Tap one of them again to take it away." if full else "Nothing chosen: then Home shows none." if not mine else f"{len(mine)} of {MOST_FAVOURITES} chosen. Tap them in the order you want."
                count.color = "#C62828" if full else "#666666"
            paint()

            async def save(ev):
                await prefs.set("home_tools", json.dumps(mine))
                page.pop_dialog()
                await refresh_open_page()
                if page_now["name"] != "Home":
                    snack("Your favourites are on Home now." if mine else "Home shows no favourites now.", color="#2E8B57", seconds=3)
            show_dialog(ft.AlertDialog(scrollable=True, modal=True, bgcolor="#FFFFFF", title=ft.Text("My favourites on Home", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                                       content=ft.Container(ft.Column([count, chips], spacing=10, tight=True), width=300),
                                       actions=[ft.TextButton("Cancel", on_click=lambda ev: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT)),
                                                ft.ElevatedButton("Save", on_click=save, style=ft.ButtonStyle(bgcolor="#2E8B57", color="white"))], actions_alignment=ft.MainAxisAlignment.END))

        settings_body = ft.Column([], spacing=12, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

        async def refresh_settings_ui():
            hidden = (await prefs.get("hide_amounts")) == "1"
            alarm_rows = await reminder_rows()

            def switch(value, handler):
                async def changed(e):
                    await handler(bool(e.control.value))
                return ft.Switch(value=value, on_change=changed, active_color="#43A047")

            async def set_haptic(on):
                haptic["on"] = on
                await prefs.set("vibrate_on_tap", "on" if on else "off")
                if on:
                    await _buzz()

            async def set_motion(on):
                fn = settings_actions.get("motion")
                if fn:
                    await fn(on)
                    if balance["every"] is None:
                        await refresh_open_page()  # the balance goes along with it, until you choose a time

            async def set_theme(on):
                if on != dark_mode_state["value"]:
                    await toggle_dark_mode(None)

            async def set_hidden(on):
                await prefs.set("hide_amounts", "1" if on else "0")

            async def share_app(e):
                await send_text(f"I use {APP_NAME} to track my money, my {countries.circle()} and my {'salary' if countries.at_home() else 'savings'}. It's free.\n\nAndroid: {PLAY_PAGE}\niPhone: {HUB}")

            async def rate_app(e):
                await open_play_page()

            async def open_privacy(e):
                await open_link(PRIVACY_URL)

            async def copy_problems(e):
                try:
                    await copy_to_clipboard(f"{APP_NAME} {RELEASE} {BUILD}\n\n" + "\n\n".join(problem_log))
                    snack("Copied. Paste it in a message to the developer.", color="#2E8B57", seconds=4)
                except Exception:
                    snack("Could not copy it.", color="#C62828")

            async def copy_version(e):
                """Press and hold the version: for a developer who wants to know why there is no advert."""
                told = "not asked yet" if advert_note["at"] is None else (
                    f"{advert_note['came']} came, {advert_note['none']} times none, last answer at {advert_note['at']:%H:%M}"
                    + (f" ({advert_note['why']})" if advert_note["why"] else ""))
                text = f"{APP_NAME} {RELEASE} {BUILD}".strip() + f"\nAdverts since the app was opened: {told}"
                try:
                    await copy_to_clipboard(text)
                    snack(f"Copied. Adverts: {told}", color="#2E8B57", seconds=6)
                except Exception:
                    snack(f"Adverts: {told}", color="#2E8B57", seconds=6)

            def choose_country(e):
                async def done():
                    build_gen["stay_unlocked"] = True
                    await check_name()

                async def back():
                    build_gen["then"] = "Settings"
                    await done()
                show_country_screen(countries.country(), done, "Only the sign in front of your amounts changes. Nothing is converted: 5,000 stays 5,000.", back, CODE)

            settings_body.controls = [
                panel([
                    nav_row(ft.Icons.PERSON_ROUNDED, GOLD, "Your name", saved_name_state["value"] or "Not set yet", open_name_dialog),
                    nav_row(ft.Icons.PUBLIC_ROUNDED, "#4DD0E1", "Country and currency", countries.words(), choose_country),
                    nav_row(ft.Icons.SWITCH_ACCOUNT_ROUNDED, "#64B5F6", "Profile", f"{profile_name()} is open (3 separate books)", open_profile_picker),
                ], spacing=8),
                panel([
                    nav_row(ft.Icons.DARK_MODE_ROUNDED, "#B39DDB", "Galaxy mode", "The dark, starry look", trailing=switch(dark_mode_state["value"], set_theme)),
                    nav_row(ft.Icons.AUTO_AWESOME_ROUNDED, "#FFB74D", "Motion effects", "Your phone's own animations are switched off, so nothing moves here either" if motion["still"] and motion["wanted"]
                            else "Moving stars and logo. Turn it off if the phone feels slow", trailing=switch(motion["wanted"], set_motion)),
                    nav_row(ft.Icons.AV_TIMER_ROUNDED, "#4DD0E1", "Moving balance", "Your phone's own animations are switched off, so it stands still" if motion["still"] and balance_every()
                            else moving_amount.every_words(balance_every()), open_balance_regulator),
                    *([] if ONLINE else [nav_row(ft.Icons.VIBRATION_ROUNDED, "#CE93D8", "Vibrate on tap", trailing=switch(haptic["on"], set_haptic))]),
                ], spacing=8),
                panel([
                    nav_row(ft.Icons.LOCK_ROUNDED, "#FF8A80", "App lock", "On: the app asks for your PIN" if pin_state["hash"] else "Off. Set a PIN to protect the app", open_pin_settings),
                    *finger_rows(switch),
                    nav_row(ft.Icons.VISIBILITY_OFF_ROUNDED, "#90A4AE", "Hide amounts", "On Home, until you tap the eye", trailing=switch(hidden, set_hidden)),
                    nav_row(ft.Icons.BACKUP_ROUNDED, "#64B5F6", "Backup & restore", "Keep your records safe", open_backup_dialog),
                ], spacing=8),
                *alarm_rows,
                panel([
                    nav_row(ft.Icons.HELP_ROUNDED, GOLD, "How to use the app", "Simple steps for everything", page_opener("Guide")),
                    nav_row(ft.Icons.IOS_SHARE_ROUNDED, "#81C784", "Share the app", "Send the link to a friend, Android or iPhone", share_app),
                    *([] if ONLINE else [nav_row(ft.Icons.STAR_ROUNDED, "#FFD54F", "Rate the app", "It takes a minute and helps a lot", rate_app)]),
                    nav_row(ft.Icons.PRIVACY_TIP_ROUNDED, "#90A4AE", "Privacy policy", on_click=open_privacy),
                    *([nav_row(ft.Icons.BUG_REPORT_ROUNDED, "#FF8A80", "Copy problem details", "Something failed. Send this to the developer", copy_problems)] if problem_log else []),
                    ft.GestureDetector(ft.Text(f"{APP_NAME} {RELEASE}" + (f" (personal build {BUILD})".replace(" )", ")") if is_personal_build() else ""), size=11, color="#F1EAFB", text_align=ft.TextAlign.CENTER, style=ON_SKY),
                                       on_long_press=copy_version),
                ], spacing=8),
            ]

        # -------------------- APP LOCK (PIN) --------------------
        # Keeps other people who pick up the phone out of the app. The PIN is never stored itself,
        # only a scrambled check value; the data is not encrypted.
        pin_state = {
            "hash": await load_saved("app_pin_hash", ""),
            "salt": await load_saved("app_pin_salt", ""),
            "recovery": await load_saved("app_pin_recovery", ""),
        }
        # (After a restore or the tour the app is rebuilt while you are using it: no PIN needed again.)
        lock_state = {"locked": bool(pin_state["hash"]) and not build_gen["stay_unlocked"], "entered": "", "fails": 0,
                      "blocked_until": 0.0, "hidden_at": None}
        build_gen["stay_unlocked"] = False
        LOCK_PROMPT = "Enter your PIN"
        lock_message = ft.Text(LOCK_PROMPT, color="white", size=16, weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER)
        lock_dots = ft.Row(
            [ft.Container(width=16, height=16, border_radius=8, bgcolor=ft.Colors.with_opacity(0.25, ft.Colors.WHITE)) for _ in range(4)],
            alignment=ft.MainAxisAlignment.CENTER, spacing=16,
        )

        def paint_lock_dots():
            filled = len(lock_state["entered"])
            for i, dot in enumerate(lock_dots.controls):
                dot.bgcolor = "#FFD54F" if i < filled else ft.Colors.with_opacity(0.25, ft.Colors.WHITE)

        async def save_pin(pin, recovery_word):
            pin_state["shown"] = time.monotonic()
            salt = os.urandom(8).hex()
            pin_state.update({"salt": salt, "hash": hash_secret(pin, salt),
                              "recovery": hash_secret(recovery_word.strip().lower(), salt)})
            for key in ("hash", "salt", "recovery"):
                await prefs.set(f"app_pin_{key}", pin_state[key])

        async def clear_pin():
            for key in ("hash", "salt", "recovery"):
                pin_state[key] = ""
                await prefs.set(f"app_pin_{key}", "")
            await save_finger(False)

        # Unlocking with a finger (or face), on builds with the add-on. The phone does the check; the app
        # only hears yes or no. The PIN always works too.
        finger = {"phone": None, "on": await _load_flag("fingerprint_unlock", default=False), "asking": False}
        finger_button = ft.Container(
            ft.Row([ft.Icon(ft.Icons.FINGERPRINT_ROUNDED, color="#FFD54F", size=26), ft.Text("Use fingerprint", color="#FFD54F", size=15, weight=ft.FontWeight.BOLD)],
                   spacing=8, tight=True), visible=False, ink=True, border_radius=24, padding=ft.Padding(left=16, right=18, top=8, bottom=8))

        async def save_finger(on):
            finger["on"] = on
            finger_button.visible = on and finger["phone"] is not None
            await prefs.set("fingerprint_unlock", "on" if on else "off")

        async def finger_check(reason):
            """The phone's own fingerprint window. Returns "yes", "no" or "blocked"."""
            if finger["phone"] is None or finger["asking"]:
                return "no"
            finger["asking"] = True
            try:
                yes = await finger["phone"].authenticate(
                    reason, biometric_only=True, sensitive_transaction=False,
                    android_messages=fla.AndroidAuthMessages(sign_in_title=f"{APP_NAME}", sign_in_hint="Touch the fingerprint sensor", cancel_button="Use PIN"))
                return "yes" if yes else "no"
            except Exception as ex:
                return "blocked" if "ockout" in str(getattr(getattr(ex, "code", None), "value", "")) else "no"
            finally:
                finger["asking"] = False

        async def finger_unlock(e=None):
            if not finger["on"] or not lock_state["locked"]:
                return
            answer = await finger_check("Open the app")
            if answer == "yes" and lock_state["locked"]:
                await unlock_app()
            elif answer == "blocked":
                lock_message.value = "Too many tries. Enter your PIN"
                _refresh(lock_message)

        finger_button.on_click = finger_unlock

        def start_finger():
            if fla is None or not on_android(page):
                return
            try:
                finger["phone"] = fla.LocalAuthentication()
                page.services.append(finger["phone"])
            except Exception:
                finger["phone"] = None
                return
            finger_button.visible = finger["on"]
            _refresh(finger_button)
            asyncio.create_task(finger_unlock())

        async def unlock_app():
            lock_state.update({"locked": False, "entered": "", "fails": 0})
            pin_state["shown"] = time.monotonic()
            paint_lock_dots()
            lock_message.value = LOCK_PROMPT
            lock_overlay.visible = False
            place_bottom()
            set_back_button()
            if page_now["name"] in document_bodies:  # it was waiting for the PIN
                await refresh_open_page()
                await (await documents()).go_on()
            redraw()
            tapped, alarms["open"] = alarms["open"], ""
            if tapped:
                await open_from_reminder(tapped)
            await show_answers()
            await opening_popups()

        def lock_app(why=""):
            if not pin_state["hash"] or lock_state["locked"] or build_gen["n"] != my_gen:
                return
            if build_gen["covered"]:  # the tour or the countries, opened from Settings: the app comes back, locked
                asyncio.create_task(build_main_app())
                return
            lock_state.update({"locked": True, "entered": ""})
            paint_lock_dots()
            lock_message.value = why or LOCK_PROMPT
            lock_overlay.visible = True
            place_bottom()
            set_back_button()
            for _ in range(6):  # close any pop-up so nothing sits on top of the lock screen
                try:
                    if page.pop_dialog() is None:
                        break
                except Exception:
                    break
            redraw()
            asyncio.create_task(finger_unlock())

        def make_lock_key(key):
            async def press(e):
                if not lock_state["locked"]:
                    return
                wait = lock_state["blocked_until"] - time.time()
                if wait > 0:
                    lock_message.value = f"Too many wrong tries. Wait {int(wait) + 1} seconds."
                    _refresh(lock_message)
                    return
                if key == "back":
                    lock_state["entered"] = lock_state["entered"][:-1]
                elif len(lock_state["entered"]) < 4:
                    lock_state["entered"] += key
                    lock_message.value = LOCK_PROMPT
                if len(lock_state["entered"]) == 4:
                    if hash_secret(lock_state["entered"], pin_state["salt"]) == pin_state["hash"]:
                        await unlock_app()
                        return
                    lock_state["entered"] = ""
                    lock_state["fails"] += 1
                    if lock_state["fails"] >= 5:
                        lock_state["fails"] = 0
                        lock_state["blocked_until"] = time.time() + 30
                        lock_message.value = "Too many wrong tries. Wait 30 seconds."
                    else:
                        lock_message.value = "Wrong PIN. Try again."
                paint_lock_dots()
                _refresh(lock_message, lock_dots)
            return press

        def open_forgot_pin(e):
            word_field = dlg_field(hint_text="Your recovery word", max_length=30, password=True, can_reveal_password=True)
            error_text = ft.Text("", color="red", size=12)

            async def check_word(ev):
                word = (word_field.value or "").strip().lower()
                if word and pin_state["recovery"] and hash_secret(word, pin_state["salt"]) == pin_state["recovery"]:
                    await clear_pin()
                    page.pop_dialog()
                    await unlock_app()
                    snack("PIN removed. You can set a new one in Settings.", color="#2E8B57", seconds=4)
                else:
                    error_text.value = "That is not the recovery word you saved."
                    redraw()

            show_dialog(ft.AlertDialog(
                scrollable=True, modal=True, bgcolor="#FFFFFF",
                title=ft.Text("Forgot your PIN?", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                content=ft.Container(
                    content=ft.Column(
                        [
                            ft.Text("Type the recovery word you chose when you set the PIN.", color=DARK_TEXT, size=13),
                            word_field,
                            error_text,
                            ft.Text("Forgot that too? The only way in is to clear this app's storage in your phone's Settings "
                                    "(this deletes the app's data) and then restore your backup file from Tools → Backup & restore.",
                                    color="#666666", size=11),
                        ],
                        tight=True, spacing=10,
                    ),
                    width=300,
                ),
                actions=[
                    ft.TextButton("Cancel", on_click=lambda ev: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT)),
                    ft.ElevatedButton("Remove PIN", on_click=check_word, style=ft.ButtonStyle(bgcolor="#C62828", color="white")),
                ],
                actions_alignment=ft.MainAxisAlignment.END,
            ))

        def finger_rows(switch):
            """Settings: the fingerprint switch, under App lock (only on builds that have it)."""
            if finger["phone"] is None or not pin_state["hash"]:
                return []

            async def turn(on):
                if on:
                    try:
                        ready = await finger["phone"].can_check_biometrics() and bool(await finger["phone"].get_available_biometrics())
                    except Exception:
                        ready = False
                    if not ready:
                        snack("First add a fingerprint in your phone's own settings.", seconds=4)
                    if not ready or await finger_check("Use your finger to open the app") != "yes":
                        await refresh_if_open("Settings")  # puts the switch back
                        return
                await save_finger(on)
                snack("Next time, just touch the sensor to open the app." if on else "The app asks for your PIN again.", color="#2E8B57", seconds=4)
            return [nav_row(ft.Icons.FINGERPRINT_ROUNDED, "#80CBC4", "Fingerprint", "Instead of the PIN, which still works", trailing=switch(finger["on"], turn))]

        def lock_key_button(key):
            if key == "forgot":
                return ft.Container(content=ft.Text("Forgot?", color="#FFD54F", size=13, weight=ft.FontWeight.BOLD),
                                    width=68, height=68, alignment=ft.Alignment(0, 0), border_radius=34,
                                    on_click=open_forgot_pin, ink=True)
            if key == "back":
                content = ft.Icon(ft.Icons.BACKSPACE_OUTLINED, color="white", size=24)
                bg = None
            else:
                content = ft.Text(key, color="white", size=26, weight=ft.FontWeight.BOLD)
                bg = ft.Colors.with_opacity(0.14, ft.Colors.WHITE)
            return ft.Container(content=content, width=68, height=68, alignment=ft.Alignment(0, 0), border_radius=34,
                                bgcolor=bg, on_click=make_lock_key(key), ink=True)

        lock_logo = ft.Image(src="logo_small.jpg", width=76, height=76, fit=ft.BoxFit.COVER, border_radius=18)
        lock_name = ft.Text(f"{APP_NAME}", color="white", size=18, weight=ft.FontWeight.BOLD)
        lock_keys = [lock_key_button(k) for k in ("1", "2", "3", "4", "5", "6", "7", "8", "9", "forgot", "0", "back")]
        lock_top = ft.Container(ft.Column([lock_logo, lock_name, lock_message, lock_dots], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=14, tight=True))
        lock_pad = ft.Column([ft.Row(lock_keys[i:i + 3], spacing=22, tight=True) for i in (0, 3, 6, 9)] + [finger_button],
                             horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=14, tight=True)
        lock_overlay = ft.Container(
            visible=lock_state["locked"], left=0, top=0, right=0, bottom=0, bgcolor=INK, alignment=ft.Alignment(0, 0),
            # The keys go below the logo, or beside it when the phone is on its side.
            content=ft.Row([lock_top, lock_pad], wrap=True, spacing=40, run_spacing=22, alignment=ft.MainAxisAlignment.CENTER,
                           run_alignment=ft.MainAxisAlignment.CENTER, vertical_alignment=ft.CrossAxisAlignment.CENTER))

        def fit_lock():
            """All the keys stay on the screen, however short it is."""
            top, bottom, _typing = screen_space()
            width, room = page.width or 400, (page.height or 800) - top - bottom - 16
            beside = width > 580 and width > room
            tight = not beside and room < 625
            gap = 10 if tight or beside else 14
            above = 0 if beside else (48 + 22 + 16 + 3 * gap if tight else 76 + 26 + 22 + 16 + 4 * gap + 8)
            size = max(40, min(68, (room - above - 44 - 4 * gap) / 4))
            for key in lock_keys:
                key.width, key.height, key.border_radius = max(size, 60), size, size / 2
            lock_logo.width = lock_logo.height = 48 if tight else 76
            lock_logo.border_radius = 12 if tight else 18
            lock_name.visible = not tight
            lock_top.content.spacing = lock_pad.spacing = gap
            lock_overlay.content.run_spacing = gap if tight else 22
            lock_top.width = 220 if beside else width
            lock_overlay.padding = ft.Padding(left=0, right=0, top=top, bottom=bottom)

        def open_set_pin_dialog():
            def pin_field(hint):
                return dlg_field(hint_text=hint, keyboard_type=ft.KeyboardType.NUMBER, max_length=4, password=True,
                                 can_reveal_password=True, input_filter=ft.NumbersOnlyInputFilter())
            pin1, pin2 = pin_field("4 digits"), pin_field("Type it again")
            word_field = dlg_field(hint_text="e.g. your first school", max_length=30)
            error_text = ft.Text("", color="red", size=12)

            async def save_new_pin(ev):
                a, b = (pin1.value or "").strip(), (pin2.value or "").strip()
                word = (word_field.value or "").strip()
                if len(a) != 4 or not a.isdigit():
                    error_text.value = "The PIN must be exactly 4 digits."
                elif a != b:
                    error_text.value = "The two PINs don't match."
                elif len(word) < 3:
                    error_text.value = "Choose a recovery word of at least 3 letters."
                else:
                    error_text.value = ""
                if error_text.value:
                    redraw()
                    return
                await save_pin(a, word)
                page.pop_dialog()
                await refresh_if_open("Settings")
                snack("App lock is on. You'll be asked for the PIN when you open the app.", color="#2E8B57", seconds=4)

            show_dialog(ft.AlertDialog(
                scrollable=True, modal=True, bgcolor="#FFFFFF",
                title=ft.Text("Set a PIN", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                content=ft.Container(
                    content=ft.Column(
                        [
                            ft.Text("The app will ask for this PIN each time it is opened, and after it has been in the "
                                    "background for a minute.", color=DARK_TEXT, size=12),
                            field_with_caption("New PIN", pin1, on_white=True),
                            field_with_caption("Confirm PIN", pin2, on_white=True),
                            field_with_caption("Recovery word (used if you forget the PIN)", word_field, on_white=True),
                            ft.Text("Pick a word you will remember but others won't guess. Capital letters don't matter.",
                                    color="#666666", size=11),
                            error_text,
                        ],
                        tight=True, spacing=12,
                    ),
                    width=300,
                ),
                actions=[
                    ft.TextButton("Cancel", on_click=lambda ev: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT)),
                    ft.ElevatedButton("Turn on", on_click=save_new_pin, style=ft.ButtonStyle(bgcolor="#2E8B57", color="white")),
                ],
                actions_alignment=ft.MainAxisAlignment.END,
            ))

        def open_pin_settings(e):
            if not pin_state["hash"]:
                open_set_pin_dialog()
                return
            current_field = dlg_field(hint_text="Current PIN", keyboard_type=ft.KeyboardType.NUMBER, max_length=4, password=True,
                                      can_reveal_password=True, input_filter=ft.NumbersOnlyInputFilter())
            error_text = ft.Text("", color="red", size=12)

            def pin_ok():
                if hash_secret((current_field.value or "").strip(), pin_state["salt"]) == pin_state["hash"]:
                    return True
                error_text.value = "That PIN is not correct."
                redraw()
                return False

            async def turn_off(ev):
                if pin_ok():
                    await clear_pin()
                    page.pop_dialog()
                    await refresh_if_open("Settings")
                    snack("App lock is off.", seconds=3)

            def change_pin(ev):
                if pin_ok():
                    page.pop_dialog()
                    open_set_pin_dialog()

            show_dialog(ft.AlertDialog(
                scrollable=True, modal=True, bgcolor="#FFFFFF",
                title=ft.Text("App lock is on", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                content=ft.Container(
                    content=ft.Column(
                        [ft.Text("Enter your current PIN to turn the lock off or change the PIN.", color=DARK_TEXT, size=13),
                         current_field, error_text],
                        tight=True, spacing=10,
                    ),
                    width=300,
                ),
                actions=[
                    ft.TextButton("Cancel", on_click=lambda ev: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT)),
                    ft.TextButton("Turn off", on_click=turn_off, style=ft.ButtonStyle(color="#C62828")),
                    ft.ElevatedButton("Change PIN", on_click=change_pin, style=ft.ButtonStyle(bgcolor="#2E8B57", color="white")),
                ],
                actions_alignment=ft.MainAxisAlignment.END,
            ))

        # -------------------- THE LIVE DRAW OF AN AJO GROUP --------------------
        # The show itself is in draw_show.py. It is loaded when a draw is near.
        draw_stage = {"show": None, "after": None, "letters": 1.0, "world": None}  # after: what is said when it is closed; world: see on_stage
        try:
            draw_stage["letters"] = max(0.8, min(2.0, float(await prefs.get("letters_seen") or 1.0)))
        except Exception:
            pass

        def letters_measured(e):
            """Ten zeros that nobody sees tell how much larger than usual the phone shows its letters. (They are measured
            when the phone draws the first page: so they tell that it is there, too.)"""
            motion["drawn"] = True
            size = max(0.8, min(2.0, (e.width or 73) / 73))
            if abs(size - draw_stage["letters"]) > 0.03:
                draw_stage["letters"] = size
                asyncio.create_task(prefs.set("letters_seen", f"{size:.2f}"))
                if page_now["name"] in ("Home", "Ajo Groups", "Money Tracker"):
                    asyncio.create_task(refresh_open_page())

        def fit_size(text, room, most, least=12):
            """The largest letters, up to `most`, with which this text stands on one line of this width."""
            wide = sum(0.28 if c in "iljI.,:;!'| \u2009" else 0.41 if c in "rtf-()" else 0.89 if c in "mwMW" else 0.69 if c.isupper() or c == "₦" else 0.59 for c in text)
            return max(least, min(most, room * 0.98 / max(wide * draw_stage["letters"], 0.1)))

        def draw_opened():
            """The show covers everything, so the phone doesn't have to paint what is under it."""
            background_layer.visible = top_bar.visible = page_area.visible = False
            galaxy_now["anim"] = None
            place_bottom()
            redraw()

        async def clear_stage():
            background_layer.visible = top_bar.visible = page_area.visible = True
            paint_background()
            place_bottom()

        async def end_draw():
            await draw_stage["show"].close()
            await clear_stage()

        async def close_draw_overlay(e=None):
            """The show is over: back to the page of the group."""
            if ajo_draw_overlay_container.visible:
                await end_draw()
            elif e is not None:
                return  # a second tap
            await refresh_ajo_ui()
            await to_page_top()
            redraw()
            after, draw_stage["after"] = draw_stage["after"], None
            if after:
                after()
            asyncio.create_task(open_waiting_file())  # tapped in WhatsApp while the show was on

        async def toggle_draw_sound():
            draw_sound["on"] = not draw_sound["on"]
            if draw_sound["on"]:
                await start_draw_music()
            else:
                await stop_draw_music()
                for name, sound in sounds.items():
                    if name.startswith(("draw_spin", "draw_hit", "draw_count")):
                        try:
                            await sound.pause()
                        except Exception:
                            pass
            return draw_sound["on"]

        async def draw_show():
            if draw_stage["show"] is None:
                module = await asyncio.to_thread(__import__, "draw_show")
                draw_stage["show"] = draw_stage["show"] or module.DrawShow(stage_kit(), ajo_draw_overlay_container)
            return draw_stage["show"]

        def stage_kit():
            """What a show needs of the app (see draw_show.py and world_show.py)."""
            return SimpleNamespace(
                page=page, refresh=_refresh, insets=lambda: screen_space()[:2], opened=draw_opened, letter_size=lambda: draw_stage["letters"], motion=lambda: motion["on"], still=lambda: motion["still"], ON_SKY=ON_SKY,
                play=play_sound, start_music=start_draw_music, stop_music=stop_draw_music, sound_on=lambda: draw_sound["on"], toggle_sound=toggle_draw_sound, buzz=_on_any_tap,
                round_button=round_button, gold_button=gold_button, wide_button=wide_button)

        async def show_round_over(group, entry, cold=False):
            """The step to the next round as a show (see draw_show.py). It is all written down already.
            cold: there was no window before it in which the phone could get the pictures ready."""
            order, number, who = group["order"], entry["round"], entry["collector"]
            planets, each, today_d = logic.ajo_planets(group), logic.ajo_each(group), datetime.date.today()
            naira, _full = money_of(group)
            pot = naira(each * len(order))
            shorts = [logic.ajo_round_label(group, i, short=True) for i in range(len(order))]
            done, skipped = logic.ajo_rounds_over(group)
            marks = [None] * len(order)
            for mark, rounds in (("ok", done), ("skip", skipped)):
                for h in rounds:
                    if 1 <= (h.get("round") or 0) <= len(order):
                        marks[h["round"] - 1] = mark
            if entry.get("skipped"):
                was = [who, "is skipped this time", "and can still collect later"]
            elif entry.get("unpaid"):
                was = [who, "has collected", f"{naira(entry['amount'])} of {pot} so far"]
            else:
                was = [who, f"has collected {pot}", ""]
            then, asks = None, [(f"Round {number} of {len(order)}", logic.ajo_round_label(group, number - 1)), ("That was the last round", ""), ("", "")]
            if number < len(order):
                due = logic.ajo_due_date(group, number)
                then = [order[number], f"collects {pot} next", f"due {due.strftime('%a')} {due.day} {due.strftime('%b' if due.year == today_d.year else '%b %Y')}" if due else ""]
                asks[1:] = [("Who is next?", ""), (f"Round {number + 1} of {len(order)}", logic.ajo_round_label(group, number))]
            show = await draw_show()
            if cold:
                await draw_warm_up()
                await look_at_phone_animations()
            try:
                await show.next_round(group["name"], f"{len(order)} members, {naira(each)} each", order, [planets[m] for m in order], shorts, marks, number - 1, was, then, asks,
                                      share=lambda e: share_ajo_round(group), done=close_draw_overlay, wait=1.0 if cold else 0.3)
                if then is None and show.alive:
                    round_sum = naira(sum(float(h.get("amount") or 0) for h in done))
                    amounts = {h["round"]: naira(h.get("amount")) for h in done}
                    await show.result(group["name"], f"{collected_words(len(done), len(order))}\n{round_sum} went from hand to hand", order,
                                      [amounts.get(i + 1, "Skipped") for i in range(len(order))], [amounts.get(i + 1, "Skipped") for i in range(len(order))], "",
                                      share=lambda e: share_ajo_finish(group), done=close_draw_overlay, heading="All rounds are over" if skipped else "The cycle is complete!", marks=marks)
            except Exception as ex:
                remember_problem("Next round", ex)
                await close_draw_overlay()

        async def draw_warm_up():
            """Something nobody sees, for the window before the draw: the phone gets the pictures and the sounds ready."""
            load_draw_sounds()
            asyncio.create_task(look_at_phone_animations())
            return ft.Row([(await draw_show()).warm_up()], height=1, spacing=0)

        # -------------------- OFFICE FILES --------------------
        # Everything about Excel, Word and PowerPoint is in office_page.py and office_files.py. They are
        # loaded when the page is opened for the first time, so the app opens as fast without them.
        office_body = ft.Column([], spacing=12, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        office_file_body = ft.Column([], spacing=8, expand=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        office_ui = {"it": None}

        async def share_file(data, name, mime, text=None):
            """The phone's own share list with a file in it. False when the phone can't do that."""
            return await share_files([(data, name, mime)], text)

        async def share_files(files, text=None):
            """The same with several: [(what is in it, its name, what it is)]."""
            external_busy["n"] += 1
            try:
                result = await share_service.share_files([ft.ShareFile.from_bytes(data, mime_type=mime, name=name) for data, name, mime in files], text=text or None)
                return getattr(result, "status", None) != ft.ShareResultStatus.UNAVAILABLE
            except Exception as ex:
                remember_problem("Sharing a file", ex, files[0][1])
                return False
            finally:
                external_busy["n"] -= 1
                external_busy["until"] = time.time() + 5

        async def office():
            if office_ui["it"] is None:
                office_page = await asyncio.to_thread(__import__, "office_page")
                office_ui["it"] = office_ui["it"] or office_page.OfficePages(SimpleNamespace(
                    page=page, prefs=prefs, list_body=office_body, file_body=office_file_body, top_bar=top_bar, is_dark=lambda: dark_mode_state["value"], page_name=lambda: page_now["name"], pdf_fonts=_asset_path("pdf"),
                    pick_files=picker_pick_files, save_file=picker_save_file, share_file=share_file, copy_to_clipboard=copy_to_clipboard, read_clipboard=read_clipboard,
                    open_page=open_page, refresh_open_page=refresh_open_page, paint_top_bar=paint_top_bar, remember_problem=remember_problem,
                    show_dialog=show_dialog, show_menu_dialog=show_menu_dialog, make_option_row=make_option_row, snack=file_snack, redraw=redraw, refresh=_refresh,
                    panel=panel, panel_title=panel_title, nav_row=nav_row, round_button=round_button, gold_button=gold_button, dlg_field=dlg_field, page_field=page_field,
                    card=card, card_colour=card_colour, GOLD=GOLD, INK=INK, SOFT_TEXT=SOFT_TEXT, PURPLE_TEXT=PURPLE_TEXT, DARK_TEXT=DARK_TEXT, ON_SKY=ON_SKY))
            return office_ui["it"]

        # -------------------- PETTY CASH BOOK --------------------
        # What a small business spends, and what each bird has cost so far. The rules are in cash_book.py, the page is in
        # cash_page.py: loaded when somebody opens it, or keeps a book already.
        cash_body = ft.Column([], spacing=12, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        cash_ui = {"it": None}

        async def cash():
            if cash_ui["it"] is None:
                cash_page = await asyncio.to_thread(__import__, "cash_page")

                async def pdf_ready():
                    if ONLINE:
                        await in_browser.parts()
                cash_ui["it"] = cash_ui["it"] or cash_page.CashBooks(SimpleNamespace(
                    page=page, prefs=prefs, body=cash_body, letters=lambda: draw_stage["letters"], side=lambda: side_pad["v"], card=card, panel=panel, panel_title=panel_title, gold_button=gold_button, wide_button=wide_button,
                    choice_row=choice_row, round_button=round_button, make_option_row=make_option_row, show_menu_dialog=show_menu_dialog, dlg_field=dlg_field, page_field=page_field, field_with_caption=field_with_caption,
                    show_dialog=show_dialog, snack=snack, undo_snack=undo_snack, redraw=redraw, to_number=to_number, plain_number=plain_number, picked_to_date=picked_to_date, problem=remember_problem,
                    open_page=lambda name: open_page(name), refresh_open_page=lambda: refresh_open_page(), refresh_if_open=lambda *names: refresh_if_open(*names), brand_header=brand_header, share_card_shell=share_card_shell,
                    open_share_card=open_share_card, share_file=share_file, save_file=picker_save_file, make_pdf=make_pdf, pdf_text=pdf_text, pdf_ready=pdf_ready))
            return cash_ui["it"]

        async def refresh_cash_ui():
            await (await cash()).refresh()
            if page_now["name"] == "Cash Book":
                paint_top_bar()  # the name of the open book stands there

        # Photos of receipts on your entries: receipts_page.py, loaded when somebody takes one or looks at one.
        receipts_body = ft.Column([], spacing=12, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        receipts_ui = {"it": None}

        async def receipts():
            if receipts_ui["it"] is None:
                receipts_page = await asyncio.to_thread(__import__, "receipts_page")

                def goes_out(seconds):
                    external_busy["until"] = time.time() + seconds
                receipts_ui["it"] = receipts_ui["it"] or receipts_page.Receipts(SimpleNamespace(
                    page=page, prefs=prefs, body=receipts_body, activity=_android_activity if on_android(page) else lambda: None, goes_out=goes_out, pick_file=pick_file, make_small=small_receipt, problem=remember_problem, both=receipts_or_documents,
                    panel=panel, wide_button=wide_button, small_button=small_button, link_button=link_button, choice_row=choice_row, show_dialog=show_dialog, snack=snack, naira=naira, day_name=day_name,
                    my_name=lambda: saved_name_state["value"], load_transactions=load_transactions, refresh_open_page=lambda: refresh_open_page(), new_entry_with=lambda name: open_add_sheet(photo=name),
                    share_file=share_file, save_file=picker_save_file, make_pdf=make_pdf, safe_filename=safe_filename))
            return receipts_ui["it"]

        async def refresh_receipts():
            await (await receipts()).refresh()

        # Your documents: NIN slip, driver's licence, passport and more. papers.py and papers_page.py, loaded when somebody
        # opens the page or has one.
        document_bodies = {name: ft.Column([], spacing=12, horizontal_alignment=ft.CrossAxisAlignment.STRETCH) for name in ("Documents", "Document")}
        documents_ui = {"it": None}
        WITHOUT_PIN = 300  # seconds: so long after the PIN, or after you last looked at them, they open without it

        def receipts_or_documents(which):
            """The switch at the top of both pages."""
            def half(name, icon):
                on = name == which

                async def go(e):
                    if not on:
                        await open_page(name, going_back=True)
                return ft.Container(ft.Row([ft.Icon(icon, size=18, color=INK if on else "white"), ft.Text(name, size=14, color=INK if on else "white", weight=ft.FontWeight.BOLD)], spacing=7, alignment=ft.MainAxisAlignment.CENTER),
                                    expand=True, on_click=go, ink=not on, border_radius=18, bgcolor=GOLD if on else ft.Colors.with_opacity(0.01, ft.Colors.BLACK), padding=ft.Padding(left=6, right=6, top=9, bottom=9))
            return ft.Container(ft.Row([half("Receipts", ft.Icons.RECEIPT_LONG_ROUNDED), half("Documents", ft.Icons.BADGE_ROUNDED)], spacing=4), border_radius=22, padding=4, bgcolor=ft.Colors.with_opacity(0.4, ft.Colors.BLACK))

        async def documents():
            if documents_ui["it"] is None:
                papers_page = await asyncio.to_thread(__import__, "papers_page")

                async def photo(*how):
                    await (await receipts()).choose(*how)
                documents_ui["it"] = documents_ui["it"] or papers_page.Documents(SimpleNamespace(
                    page=page, prefs=prefs, bodies=document_bodies, letters=lambda: draw_stage["letters"], side=lambda: side_pad["v"], land=countries.country, both=receipts_or_documents, photo=photo, pick_document=lambda: pick_file("Choose the document"), phone_reads=phone_reads_picture,
                    card=card, panel=panel, wide_button=wide_button, gold_button=gold_button, round_button=round_button, choice_row=choice_row, make_option_row=make_option_row, show_menu_dialog=show_menu_dialog, dlg_field=dlg_field, field_with_caption=field_with_caption,
                    show_dialog=show_dialog, snack=snack, undo_snack=undo_snack, redraw=redraw, problem=remember_problem, picked_to_date=picked_to_date, safe_filename=safe_filename, copy=copy_to_clipboard, share_files=share_files, make_pdf=make_pdf,
                    has_pin=lambda: bool(pin_state["hash"]), locked=lambda: lock_state["locked"], set_pin=lambda: open_set_pin_dialog(), open_backup=lambda e: open_backup_dialog(e), alarms_changed=alarms_changed, ask_permission=ask_for_notifications,
                    open_page=lambda name: open_page(name), go_back=lambda: go_back(), refresh_open_page=lambda: refresh_open_page()))
            return documents_ui["it"]

        def documents_shown(name, show):
            """The page name, but first the PIN or the finger, unless you have just shown that it is you."""
            async def refresh():
                if pin_state["hash"] and time.monotonic() - pin_state.get("shown", -WITHOUT_PIN) >= WITHOUT_PIN:
                    document_bodies[name].controls = [panel([ft.Row([ft.Icon(ft.Icons.LOCK_ROUNDED, size=44, color=GOLD)], alignment=ft.MainAxisAlignment.CENTER), ft.Text("Your documents are locked", size=17, color="white", weight=ft.FontWeight.W_800, text_align=ft.TextAlign.CENTER),
                                                             wide_button("Open them", ft.Icons.LOCK_OPEN_ROUNDED, "#1E88E5", lambda e: lock_app("Enter your PIN to see your documents"))])]
                    lock_app("Enter your PIN to see your documents")
                    return
                pin_state["shown"] = time.monotonic()
                await getattr(await documents(), show)()
                if page_now["name"] == name:
                    paint_top_bar()  # its name, and what can be done with it
            return refresh

        async def coming_papers(since):
            """The notices before a document runs out."""
            return await (await documents()).coming(since) if await papers_here() else []

        def photo_square(state, changed, left, title, on_white=False):
            """The little camera on the windows for an entry; when there is a photo, it shows that one. state["photo"]: its name.
            changed(name): there is a new one, or none any more. left(): what has to be written down while the camera is open.
            Returns (the square, paint): paint() draws it."""
            dark = ui_theme["dark"] and not on_white
            square = ft.Container(width=46, height=46, border_radius=14, alignment=ft.Alignment(0, 0), clip_behavior=ft.ClipBehavior.ANTI_ALIAS, ink=True,
                                  bgcolor=ft.Colors.with_opacity(0.09, "white") if dark else "#F3EEF8")

            async def paint():
                name = state.get("photo")
                small = (await receipts()).small(name) if name else None
                square.content = ft.Image(src=small, width=46, height=46, fit=ft.BoxFit.COVER, gapless_playback=True) if small else \
                    ft.Icon(ft.Icons.RECEIPT_LONG_ROUNDED if name else ft.Icons.PHOTO_CAMERA_ROUNDED, size=22, color="#B9ACCB" if dark else PURPLE_TEXT)
                square.border, square.tooltip = ft.Border.all(1.5, GOLD) if name else None, "Look at the receipt" if name else "Photo of the receipt"

            async def set_to(name):
                state["photo"] = name
                await changed(name)
                await paint()
                redraw()

            async def take():
                await (await receipts()).choose(set_to, left())

            async def tapped(e):
                if state.get("photo"):
                    async def remove():
                        await set_to(None)
                    (await receipts()).show(state["photo"], title(), "", remove, take)
                else:
                    await take()
            square.on_click = tapped
            return square, paint

        async def paint_photo_row(paint):
            await paint()
            redraw()

        async def put_photo_on(entry, name, idx=-1):
            """The photo belongs to this entry now (or none does any more). False when the entry is gone."""
            full = await transactions_for_change()
            pos = find_txn_index(full, idx, entry) if full is not None else -1
            if pos < 0:
                return False
            for t in (full[pos], entry):
                if name:
                    t["photo"] = name
                else:
                    t.pop("photo", None)
            return await save_transactions(full)

        async def photo_after_start():
            """The phone had closed the app while its camera was open: the photo goes where it was meant for."""
            if ONLINE or not await prefs.get("photo_waiting"):
                return False

            async def attach(key, name):
                entry = next((t for t in await load_transactions() if isinstance(t, dict) and logic.entry_key(t) == key), None)
                if entry is not None and await put_photo_on(entry, name):
                    await money_changed()
                    snack("The receipt is on your entry now.", color="#2E8B57", seconds=4)
                else:
                    await open_add_sheet(photo=name)

            async def new_entry(name, typed):
                await open_add_sheet(photo=name, typed=typed)
            return await (await receipts()).after_start(attach, new_entry, documents)

        # What looks ahead is in planner_page.py: the calendar, what you own, what a loan costs and the plan out of debt.
        ahead_bodies = {name: ft.Column([], spacing=12, horizontal_alignment=ft.CrossAxisAlignment.STRETCH) for name in ("Calendar", "Standing", "Loan", "Debt plan")}
        ahead_ui = {"it": None}

        async def looking_ahead():
            if ahead_ui["it"] is None:
                planner_page = await asyncio.to_thread(__import__, "planner_page")
                ahead_ui["it"] = ahead_ui["it"] or planner_page.Planner(SimpleNamespace(
                    page=page, prefs=prefs, bodies=ahead_bodies, letters=lambda: draw_stage["letters"], side=lambda: side_pad["v"], panel=panel, panel_title=panel_title, nav_row=nav_row, icon_tile=icon_tile,
                    wide_button=wide_button, small_button=small_button, link_button=link_button, progress_bar=ui_progress_bar, page_field=page_field, dlg_field=dlg_field, field_with_caption=field_with_caption,
                    show_dialog=show_dialog, snack=snack, redraw=redraw, refresh=_refresh, to_number=to_number, naira=naira, fmt_money=fmt_money, fit_size=fit_size, month_stats=month_stats,
                    category_icon=category_icon, category_colour=category_colour, load_transactions=load_transactions, load_recurring=load_recurring, load_todos=load_todos, load_debts=load_debts, load_goals=load_goals,
                    load_ajo_groups=load_ajo_groups, names_in_groups=names_in_groups, my_name=lambda: saved_name_state["value"], open_page=lambda name: open_page(name), refresh_open_page=lambda: refresh_open_page(),
                    open_repeating=manage_recurring_dialog, open_add_on=add_on_day, plan_on=lambda day: open_todo_dialog(day=day), safety_goal=safety_goal, new_debt=new_debt, broker_money=broker_money,
                    brand_header=brand_header, share_card_shell=share_card_shell, share_line=share_line, open_share_card=open_share_card))
            return ahead_ui["it"]

        async def broker_money():
            """What lies with your brokers, in your own money, as lines for "What I own"."""
            if not await prefs.get("trade_link") and not await prefs.get("broker_balances"):
                return []
            return await (await trading()).lines_for_owning()

        async def refresh_calendar():
            await (await looking_ahead()).refresh_calendar()

        async def refresh_standing():
            await (await looking_ahead()).refresh_standing()

        async def refresh_loan():
            await (await looking_ahead()).refresh_loan()

        async def refresh_debt_plan():
            await (await looking_ahead()).refresh_plan()

        async def safety_goal(target):
            """A savings goal for bad days, with the amount already in it."""
            open_goal_dialog(start={"name": "Emergency fund", "target": target})

        async def new_debt(person, amount, note):
            """A loan from the calculator goes into the list of debts. Its name there is returned."""
            items, new_id = await load_debts(), new_ajo_id()
            items.append({"id": new_id, "kind": "i_owe", "payments": [], "created": datetime.date.today().isoformat(), "person": person, "amount": amount, "note": note, "due": ""})
            await save_debts(items)
            await debts_changed()
            return new_id

        # For traders: how large a trade may be, a journal that fills itself from MT5, EAs and strategies, the money with a
        # broker, the market clock and the big news. The rules are in forex.py and mt5_link.py, the pages in trade_page.py:
        # loaded when somebody opens them, or has linked his MT5.
        trade_bodies = {name: ft.Column([], spacing=12, horizontal_alignment=ft.CrossAxisAlignment.STRETCH) for name in ("Trading", "Lots", "Journal", "Modules", "Module", "Broker", "Market", "MT5")}
        trade_ui = {"it": None}

        async def trading():
            if trade_ui["it"] is None:
                trade_page = await asyncio.to_thread(__import__, "trade_page")
                trade_ui["it"] = trade_ui["it"] or trade_page.Trading(SimpleNamespace(
                    page=page, prefs=prefs, bodies=trade_bodies, letters=lambda: draw_stage["letters"], side=lambda: side_pad["v"], panel=panel, panel_title=panel_title, card=card, nav_row=nav_row, icon_tile=icon_tile,
                    wide_button=wide_button, small_button=small_button, link_button=link_button, progress_bar=ui_progress_bar, page_field=page_field, dlg_field=dlg_field, field_with_caption=field_with_caption,
                    show_dialog=show_dialog, snack=snack, redraw=redraw, refresh=_refresh, to_number=to_number, naira=naira, fit_size=fit_size, share_file=share_file, save_file=save_any_file, copy=copy_to_clipboard, problem=remember_problem,
                    open_page=lambda name: open_page(name), refresh_open_page=lambda: refresh_open_page(), refresh_if_open=lambda *names: refresh_if_open(*names), is_open=lambda name: page_now["name"] == name and build_gen["n"] == my_gen,
                    alive=lambda: build_gen["n"] == my_gen, in_front=lambda: app_active["value"] and build_gen["n"] == my_gen and not lock_state["locked"], can_ring=lambda: alarms["phone"] is not None or os.getenv("NFH_RING") == "1",
                    ask_permission=ask_for_notifications, alarms_changed=alarms_changed))
            return trade_ui["it"]

        async def save_any_file(data, name):
            """Where the phone (or a browser) should keep it. False when it was not kept."""
            path = await picker_save_file(dialog_title="Save the file", file_name=name, file_type=ft.FilePickerFileType.ANY, src_bytes=data)
            return bool(path) or page.web and path is None

        def trade_refresher(work):
            async def go():
                await getattr(await trading(), work)()
            return go

        async def coming_news(since):
            """The notices before the big news, when a trader wants them."""
            return await (await trading()).coming_news(since) if '"bell":1' in (await prefs.get("trading") or "") else []

        async def trade_words():
            """For the list in Tools."""
            return (await (await trading()).in_a_line()) if await prefs.get("trades") else None

        def gold_button(text, icon, handler):
            return ft.Container(ft.Row([ft.Icon(icon, color=INK, size=20), ft.Text(text, color=INK, size=15, weight=ft.FontWeight.BOLD)],
                                       spacing=8, alignment=ft.MainAxisAlignment.CENTER),
                                height=48, border_radius=24, bgcolor=GOLD, on_click=handler, ink=True)

        def kept_by_chooser():
            """(name, contents) of the file you chose in the phone's own list when the phone had closed the app
            meanwhile, to free some memory: the chooser keeps it for the app. "wait": it is still being copied."""
            activity = _android_activity()
            if activity is None:
                return None
            kept = activity.getSharedPreferences("flutter_file_picker_lost_data", 0)
            raw = kept.getString("lost_result", None)
            if not raw:
                return "wait" if kept.contains("pending_request") else None
            kept.edit().remove("lost_result").apply()
            files = json.loads(raw).get("files") or []
            path = files[0].get("path") if files else None
            if not path or not os.path.exists(path):
                return None
            with open(path, "rb") as f:
                return files[0].get("name") or os.path.basename(path), f.read()

        async def open_chosen_file():
            """See kept_by_chooser. Returns True when there was a file."""
            if not on_phone or external_busy["n"]:
                return False
            try:
                for _ in range(12):
                    found = await asyncio.to_thread(kept_by_chooser)
                    if found != "wait":
                        break
                    await asyncio.sleep(0.7)
                if not found or found == "wait":
                    return False
                name, data = found
                if looks_like_group(name, data):
                    await take_in_group(data)
                    return True
                if name.rsplit(".", 1)[-1].lower() in ("png", "json"):  # a backup: choose it again (after_the_chooser says so)
                    return False
                await (await office()).take_in(data, name)
                return True
            except Exception as ex:
                remember_problem("File from the chooser", ex)
                return False

        async def open_waiting_file():
            """A file that another app handed over ("Open with ...", see OpenFileActivity.kt).
            Returns True when there was one."""
            async with waiting_file_lock:  # at the start, and when the app comes back: only one of them takes it
                return await take_waiting_file()
        waiting_file_lock = asyncio.Lock()

        async def take_waiting_file():
            base, package = os.getenv("FLET_APP_STORAGE_DATA") or "", current_package_name()
            if package not in base:
                return False
            folder = os.path.join(base[:base.index(package) + len(package)], "files", "office_open")

            def waiting():
                return [n for n in os.listdir(folder) if n != "part"] if os.path.isdir(folder) else []

            def take():
                names = waiting()
                if not names:
                    return None
                with open(os.path.join(folder, names[0]), "rb") as f:
                    data = f.read()
                for n in names:
                    os.remove(os.path.join(folder, n))
                return names[0], data
            try:
                if draw_stage["world"] is not None:
                    if await asyncio.to_thread(waiting) and draw_stage["world"] is not None:
                        draw_stage["world"].leave()  # the party (or the game) makes room; then it is looked at again (off_stage)
                    return False
                if ajo_draw_overlay_container.visible and await asyncio.to_thread(waiting):
                    if not draw_stage["show"].over:
                        return False  # a live draw goes on; the file opens when you close the result (close_draw_overlay)
                    await close_draw_overlay()
                found = await asyncio.to_thread(take)
                if not found:
                    return False
                name, data = found
                if name.endswith(".live"):  # the link to a live group (see OpenFileActivity.kt)
                    import live_ajo
                    await (await live()).join(live_ajo.key_in(data.decode("utf-8", "replace")) or "")
                    return True
                if looks_like_group(name, data):
                    await take_in_group(data)
                    return True
                pages = await office()
                if name == "failed":
                    remember_problem("File from another app", details=data.decode("utf-8", "replace"))
                    pages.explain("This file could not be read", "Save it to your phone first, then open it here: Tools, Office and PDF files, Open a file.")
                else:
                    await pages.take_in(data, name)
                return True
            except Exception as ex:
                remember_problem("File from another app", ex)
                return False

        # -------------------- LIVE AJO: the members see every change on their own phones --------------------
        live_ui = {"it": None, "lock": asyncio.Lock()}

        async def live():
            """Everything about live groups is in live_page.py and live_ajo.py. Loaded when this phone has a live group, or
            when the Ajo page is opened."""
            async with live_ui["lock"]:
                if live_ui["it"] is None:
                    live_page = await asyncio.to_thread(__import__, "live_page")
                    it = live_page.Live(SimpleNamespace(
                        page=page, prefs=prefs, alive=lambda: build_gen["n"] == my_gen, awake=lambda: app_active["value"], motion=lambda: motion["on"], free=nothing_on_top,
                        on_ajo_page=lambda: page_now["name"] == "Ajo Groups" and not ajo_draw_overlay_container.visible, load_groups=load_ajo_groups, save_groups=keep_groups_as_they_are, change_group=change_ajo_group,
                        open_group=open_group, refresh_ajo=lambda: refresh_if_open("Ajo Groups"), new_state=group_moved_on, news=group_news, send_file=send_group_file, pay_block=pay_block, account_form=account_form, receipt=lambda group, name, number: share_ajo_receipt(group, name, number), leave=ask_delete_group, open_link=lambda url: open_link(url), money_of=money_of,
                        planet=lambda group, name, size: planet_pic(logic.ajo_planets(group).get(name, 0), size), crowned=lambda group, name, size: crowned_planet(logic.ajo_planets(group).get(name, 0), size),
                        circle=countries.circle, code=lambda: countries.money().code, front=front_of, draw_times=draw_times, version=lambda: APP_VERSION, panel=panel, wide_button=wide_button, gold_button=gold_button, choice_row=choice_row, dlg_field=dlg_field,
                        show_dialog=show_dialog, snack=snack, redraw=redraw, refresh=_refresh, send_on_whatsapp=send_on_whatsapp, send_text=send_text, copy=copy_to_clipboard, read_clipboard=read_clipboard,
                        to_top=lambda: to_page_top(), watch_draw=watch_draw, draw_length=draw_length, show_is_on=lambda: ajo_draw_overlay_container.visible, clear_result=clear_result, pick_receipt=pick_receipt, share_file=share_file, problem=remember_problem,
                        watch=phone_live.for_this_app(_android_activity, lambda ex: remember_problem("Notices", ex)) if on_android(page) else None, ask_permission=ask_for_notifications))
                    await it.load()
                    live_ui["it"] = it
                    it.start()
                return live_ui["it"]

        async def keep_groups_as_they_are(groups):
            """A state from the group's admin keeps his time, so that it stays clear which one is the newest."""
            return (await prefs.set("ajo_groups", json.dumps(give_planets(groups)))) is not False

        async def open_group(gid):
            await save_active_ajo_id(gid)
            await open_page("Ajo Groups")
            await to_page_top()

        async def group_moved_on(old, new, news):
            """A live group has changed: onto the screen, with a word about it."""
            here = page_now["name"] == "Ajo Groups" and await load_active_ajo_id() == new["id"]
            begun = round_begun(old, new)
            if here and begun and nothing_on_top():
                asyncio.create_task(show_round_over(new, begun, cold=True))
                return
            if not ajo_draw_overlay_container.visible:
                await refresh_if_open("Ajo Groups", "Home")
            if news:
                group_news(new["id"], news, new["name"])

        def group_news(gid, words, name=""):
            """Something happened in a live group: one line at the bottom, that leads there."""
            if lock_state["locked"] or not app_active["value"] or ajo_draw_overlay_container.visible:
                return
            here = page_now["name"] == "Ajo Groups" and ajo_now["id"] == gid

            async def look(e):
                await open_group(gid)

            async def tell():
                title = name or next((g["name"] for g in await load_ajo_groups() if g["id"] == gid), "")
                show_dialog(ft.SnackBar(ft.Text(words if here else f"{title}: {words}", color="white"), bgcolor="#2E8B57", duration=ft.Duration(seconds=6), behavior=ft.SnackBarBehavior.FLOATING, margin=SNACK_MARGIN,
                                        persist=False, **({} if here else {"action": ft.SnackBarAction(label="Look", text_color="#FFD54F", on_click=look)})))
                redraw()
            asyncio.create_task(tell())

        def draw_times(names, given):
            import draw_show as module
            return module.moments(names, given)[:-1]

        def front_of(group):
            """The sign in front of the group's money."""
            with countries.using(group.get("currency")):
                return countries.money().front

        async def clear_result():
            """Makes room for a new draw, when only the result of the last one is on the screen."""
            if draw_stage["show"] is None or not draw_stage["show"].over or lock_state["locked"] or not app_active["value"]:
                return False
            await close_draw_overlay()
            return nothing_on_top()

        def small_receipt(data, most=None):
            """A photo, a screenshot or a PDF as a small JPEG that can still be read. Raises when it is none."""
            import live_ajo
            most = most or live_ajo.RECEIPT
            if data[:1024].lstrip()[:5] == b"%PDF-":
                import pdf_page
                pages = pdf_page.Drawer()
                try:
                    return live_ajo.small_picture(pages.draw(pages.write("receipt.pdf", data), 0, 1100)[0], most)
                finally:
                    pages.close()
            try:
                return live_ajo.small_picture(data, most)
            except ValueError:
                return live_ajo.small_picture(phone_reads_picture(data), most)  # HEIC: only the phone itself knows it

        async def pick_file(title):
            """A screenshot, a photo or a PDF from the phone, as it is. None: nothing was chosen."""
            result = await picker_pick_files(dialog_title=title, file_type=ft.FilePickerFileType.CUSTOM, allowed_extensions=["jpg", "jpeg", "png", "webp"] + ([] if ONLINE else ["heic", "heif", "pdf"]),
                                             allow_multiple=False, with_data=True)  # (an iPhone turns its photos into JPEG when it isn't offered more)
            files = getattr(result, "files", result)
            return bytes(files[0].bytes) if files and getattr(files[0], "bytes", None) else None

        async def pick_receipt(most=None):
            """A receipt from the phone, as a small picture. None: nothing was chosen; False: it can't be read."""
            data = await pick_file("Choose the receipt")
            if data is None:
                return None
            try:
                return await asyncio.to_thread(small_receipt, data, most)
            except Exception as ex:
                remember_problem("Receipt", ex)
                return False

        def phone_reads_picture(data):
            """A picture that only the phone itself can read (HEIC), as a JPEG that stands upright."""
            import tempfile
            from jnius import autoclass
            folder = tempfile.mkdtemp(dir=os.getenv("FLET_APP_STORAGE_TEMP") or None)
            try:
                there, out = os.path.join(folder, "in.heic"), os.path.join(folder, "out.jpg")
                with open(there, "wb") as f:
                    f.write(data)
                Factory, Options = autoclass("android.graphics.BitmapFactory"), autoclass("android.graphics.BitmapFactory$Options")
                how = Options()
                how.inJustDecodeBounds = True
                Factory.decodeFile(there, how)
                wide, high = how.outWidth, how.outHeight
                how = Options()
                how.inSampleSize = max(1, max(wide, high) // 1700)
                picture, turn = Factory.decodeFile(there, how), 0
                if picture is not None:
                    turn = {3: 180, 6: 270, 8: 90}.get(autoclass("android.media.ExifInterface")(there).getAttributeInt("Orientation", 1), 0)
                elif wide * high < 30_000_000:  # some phones read it only with the part that plays films; that one turns it by itself
                    film = autoclass("android.media.MediaMetadataRetriever")()
                    film.setDataSource(there)
                    picture = film.getPrimaryImage()
                    film.release()
                if picture is None:
                    raise ValueError("no picture")
                stream = autoclass("java.io.FileOutputStream")(out)
                picture.compress(autoclass("android.graphics.Bitmap$CompressFormat").JPEG, 90, stream)
                stream.close()
                picture.recycle()
                if turn:
                    from PIL import Image
                    with Image.open(out) as im:
                        im.rotate(turn, expand=True).save(out + "t", "JPEG", quality=90)
                    out += "t"
                with open(out, "rb") as f:
                    return f.read()
            finally:
                shutil.rmtree(folder, ignore_errors=True)

        def draw_length(draw):
            """How many seconds a draw takes on all phones."""
            import draw_show as module
            return module.timetable(draw["names"], draw["given"])[-1]

        async def watch_draw(group, draw, clock=None):
            """The draw of a live group on a member's phone. clock: at the same moment as everybody; None: once more, later."""
            names, title = draw["names"], group.get("name", countries.circle())
            order = [names[k] for k in draw["given"]]
            show = await draw_show()
            await draw_warm_up()
            await look_at_phone_animations()
            try:
                drawn = await show.live(title, f"Live draw, {draw['when']}", names, draw["labels"], draw["shorts"], draw["kinds"], draw["amount"], given=draw["given"], clock=clock, guest=True)
                if drawn is not None:
                    await show.result(title, f"Drawn live on {draw['when']}", order, draw["labels"], draw["shorts"], draw["amount"], done=close_draw_overlay)
            except Exception as ex:
                remember_problem("Watching the draw", ex)
                await close_draw_overlay()

        async def refresh_office_ui():
            await (await office()).refresh_list()

        async def refresh_office_file():
            await (await office()).refresh_file()

        # -------------------- HABITS: days in a row, the evening question, your week, challenges, your own galaxy --------------------
        # The rules are in habits.py, the pages and windows in habit_pages.py.
        day_lists = {}  # {book: (what was saved, its entries, their days)}, so that nothing is worked out twice

        async def all_books(only_ready=False):
            """[(entries, their days)] of your three books. only_ready: a book that isn't read from the phone yet stays there
            (it can be long, and Home has to open at once); then its last known days have to do."""
            out, known = [], None
            for n in range(1, PROFILE_COUNT + 1):
                key = f"money_transactions_{n}"
                if only_ready and key not in prefs.cache and key in prefs.known_keys and str(n) != str(active_profile_state["value"]):
                    if known is None:
                        try:
                            known = json.loads(await prefs.get("days_of_books") or "{}")
                        except Exception:
                            known = {}
                    out.append(([], set(known.get(str(n)) or [])))
                    continue
                try:
                    raw = await prefs.get(key)
                    kept = day_lists.get(n)
                    if kept is None or kept[0] is not raw:
                        entries = await load_transactions() if str(n) == str(active_profile_state["value"]) else [t for t in (json.loads(raw) if raw else []) if isinstance(t, dict)]
                        kept = day_lists[n] = (raw, entries, habits.recorded_days([entries]))
                    out.append(kept[1:])
                except Exception:
                    out.append(([], set()))
            return out

        async def all_days():
            """The days with something written down in any of your books, or marked "nothing today"."""
            days = {d for d in await my.quiet() if len(d) == 10}
            for _entries, its_days in await all_books(only_ready=not home_ready["v"]):
                days |= its_days
            return days

        async def own_days():
            """The days you have said something about yourself: bank alerts don't count (see habits.said_yourself)."""
            return habits.said_yourself([entries for entries, _days in await all_books(only_ready=not home_ready["v"])], await my.quiet())

        async def today_by_bank():
            """How many entries of today came from bank alerts."""
            return habits.bank_alerts_on([entries for entries, _days in await all_books(only_ready=not home_ready["v"])], datetime.date.today().isoformat())

        async def read_all_books():
            """After the first picture of Home: now also the books that aren't open."""
            before = await all_days()
            home_ready["v"] = True
            books = await all_books()
            index = json.dumps({str(n + 1): sorted(days)[-400:] for n, (_entries, days) in enumerate(books) if days})
            if index != (await prefs.get("days_of_books") or "{}"):
                await prefs.set("days_of_books", index)
            alarms_changed()  # (what you wrote down today in another book counts for the evening question, too)
            if await all_days() != before:
                await refresh_if_open("Home")
        home_ready = {"v": build_gen["n"] > 1}

        def ajo_went_round(group):
            """Has everybody in this group collected once?"""
            order = group.get("order") or []
            return bool(group.get("past_cycles")) or len(order) >= 2 and len(logic.ajo_rounds_over(group)[0]) >= len(order)

        async def habit_facts():
            books = await all_books()
            return dict(books=[entries for entries, _days in books], active=await load_transactions(), budgets=await load_budgets(), goals=await load_goals(), debts=await load_debts(),
                        groups=await load_ajo_groups(), todos=await load_todos(), backed_up=await prefs.get("last_backup_on"), ajo_done=ajo_went_round)

        async def safe_a_day():
            """What is safe to spend a day, as Home shows it. 0 when nothing is left."""
            today_d = datetime.date.today()
            this = month_stats(await load_transactions(), today_d.year, today_d.month)
            return (await safe_now(today_d, this["net"]))["per_day"] if this["net"] > 0 else 0

        async def safe_now(today_d, net):
            todos = [t for t in await load_todos() if t.get("month") == month_key(today_d) and not t.get("done")]
            coming = logic.coming_repeats(await load_recurring(), [t.get("text", "") for t in todos], today_d)
            return logic.safe_to_spend(net, sum(todo_amount(t) for t in todos), coming, today_d, countries.day_step())

        def nothing_on_top():
            """Is this a good moment for a party?"""
            return (build_gen["n"] == my_gen and not build_gen["covered"] and app_active["value"] and not lock_state["locked"] and not ajo_draw_overlay_container.visible and not sky_only["on"]
                    and page_now["name"] != "Office file" and not screen_state["typing"] and not window_open())

        def on_stage(show):
            draw_stage["world"] = show

        async def off_stage():
            show, draw_stage["world"] = draw_stage["world"], None
            await show.close()
            await clear_stage()
            redraw()
            asyncio.create_task(open_waiting_file())

        async def add_on_day(day):
            await open_add_sheet(day=None if day == datetime.date.today() else day)

        async def write_it_down(e=None):
            await open_add_sheet()

        def ask_for_notifications():
            asyncio.create_task(prefs.set("notify_asked", "1"))
            request_notify_permission()

        async def only_the_sky(e=None):
            await clear_screen()

        async def best_game():
            """Your best game of Bill Storm: {"score", "month" ...}, or None."""
            try:
                return bill_storm.sound_best(json.loads(await prefs.get("storm_best") or "null"))
            except Exception:
                return None

        async def storm_words():
            best = await best_game()
            return f"Your best: {best['score']:,} points, {bill_storm.month_name(best['month'])}" if best else "The game: guard your galaxy against the bills"

        async def better_game(saved):
            """Is the best game in a backup better than the one on this phone?"""
            try:
                game = bill_storm.sound_best(json.loads(saved))
            except Exception:
                return False
            return game is not None and bill_storm.better(game, await best_game())

        # -------------------- BILL STORM, THE GAME IN YOUR GALAXY --------------------
        # The rules are in bill_storm.py, everything you see in storm_page.py. The galaxy behind it is the one behind the
        # pages: the screen is cleared for it (clear_screen), so your worlds stand where you have put them.
        storm_now = {"it": None, "module": None}

        async def play_storm(e=None):
            if sky_only["game"] or lock_state["locked"] or ajo_draw_overlay_container.visible:
                return
            if motion["still"]:
                snack("The game needs movement, and the animations are switched off on your phone (Settings, Accessibility).", color="#5B1372", seconds=7)
                return
            if storm_now["it"] is None:
                module = await asyncio.to_thread(__import__, "storm_page")
                if storm_now["it"] is None:
                    storm_now.update(module=module, it=module.BillStorm(storm_kit(), ajo_draw_overlay_container))
            if sky_only["game"]:
                return  # a second tap
            storm = storm_now["it"]
            sky_only["turn"] += 1
            sky_only["on"] = sky_only["game"] = True
            sky_overlay.visible, sky_hint.opacity = False, 0
            if dark_mode_state["value"]:
                sky_comes_near()
            else:
                paint_background()
            advert_away()
            draw_stage["world"], ajo_draw_overlay_container.bgcolor = storm, None  # (the galaxy shines through)
            load_draw_sounds(storm_now["module"].SOUNDS)
            result = None
            try:
                await storm.open()
                result = storm.to_share
            except Exception as ex:
                remember_problem("Bill Storm", ex)
            finally:
                await storm.close()
                draw_stage["world"], ajo_draw_overlay_container.bgcolor, draw_sound["music"] = None, STAGE_COLOUR, "draw_music"
                sky_only["game"] = False
                await screen_back(slowly=True)
                if not dark_mode_state["value"]:
                    paint_background()
                    redraw()
            await refresh_if_open("Tools", "My Galaxy")
            if result:
                share_game(result)
            asyncio.create_task(open_waiting_file())

        def storm_kit():
            def opened():
                place_bottom()
                redraw()

            def worlds():
                """[(x, y, half its size, which one)]: where your worlds stand when the screen is clear."""
                return [(x, y, my.sky["far"][key][2] * larger / 2, key) for key, (x, y, larger) in my.sky["near"].items()] if my.sky and my.sky["near"] else []

            async def own():
                """What you spend most on, from this month and the two before: those bills come flying too."""
                since, sums = (datetime.date.today() - datetime.timedelta(days=92)).isoformat(), {}
                for t in await load_transactions():
                    if t.get("type") == "expense" and str(t.get("date") or "") >= since and t.get("category") not in (None, "", "Other"):
                        sums[t["category"]] = sums.get(t["category"], 0) + float(t.get("amount") or 0)
                return sorted(sums, key=sums.get, reverse=True)[:8]

            def set_sound(on):
                draw_sound["on"] = bool(on)
            return SimpleNamespace(
                page=page, prefs=prefs, refresh=_refresh, insets=lambda: screen_space()[:2], letters=lambda: draw_stage["letters"], ON_SKY=ON_SKY, play=play_sound, start_music=start_draw_music, stop_music=stop_draw_music,
                sound_on=lambda: draw_sound["on"], set_sound=set_sound, buzz=_on_any_tap, round_button=round_button, gold_button=gold_button, wide_button=wide_button, opened=opened, worlds=worlds, count=lambda: len(my.known), own=own,
                money=naira, sign=lambda: countries.money().sign, debt_step=lambda month: countries.example(5_000) * (1 + month // 9), problem=remember_problem)

        def share_game(result):
            """Your score as a picture, for your friends."""
            big, middle = draw_stage["letters"], dict(text_align=ft.TextAlign.CENTER, color="white")
            month = bill_storm.month_name(result["month"])
            debts = f" and {result['debts']} debt{'s' if result['debts'] != 1 else ''} paid off" if result["debts"] else ""
            sky = ft.Container(ft.Stack([
                ft.Image(src="night_sky.jpg", width=264, height=178, fit=ft.BoxFit.COVER), ft.Container(ft.Image(src="storm_home.webp", width=264, height=66), left=0, bottom=0),
                ft.Container(ft.Image(src="storm_debt.webp", width=112, height=173.6), left=76, top=-22), ft.Container(ft.Image(src="storm_bill_a.webp", width=36, height=68.4), left=26, top=22, rotate=-0.35),
                ft.Container(ft.Image(src="storm_bill_c.webp", width=34, height=64.6), left=204, top=14, rotate=0.35), ft.Container(ft.Image(src="storm_boom_a.webp", width=70, height=70), left=184, top=78)], width=264, height=178), border_radius=16, clip_behavior=ft.ClipBehavior.ANTI_ALIAS)
            card = share_card_shell([
                brand_header("Bill Storm"), sky, ft.Text(f"{result['score']:,}", size=40 / big, weight=ft.FontWeight.W_900, color=GOLD, text_align=ft.TextAlign.CENTER), ft.Text(f"I made it to {month}", size=18 / big, weight=ft.FontWeight.BOLD, **middle),
                ft.Text(f"{result['shot']:,} bills shot down{debts}", size=13 / big, **middle), ft.Text("How far do you get?", size=13 / big, weight=ft.FontWeight.BOLD, color=GOLD, text_align=ft.TextAlign.CENTER), ft.Text(f"From the {APP_NAME} app", size=10, color=SOFT_TEXT, text_align=ft.TextAlign.CENTER)])
            plain = [(f"{APP_NAME}", "brand"), ("Bill Storm", "sub"), ("", "gap"), (f"{result['score']:,} points", "big"), (f"I made it to {month}", "title"), (f"{result['shot']:,} bills shot down{debts}", "text"), ("", "gap"), ("How far do you get?", "text"), (f"From the {APP_NAME} app", "soft")]
            open_share_card("Share my score", card, "Bill_Storm", share_text=storm_now["module"].share_words(result), plain_lines=plain)

        my = habit_pages.Habits(SimpleNamespace(
            page=page, prefs=prefs, box=lambda: ajo_draw_overlay_container, stage=stage_kit, on_stage=on_stage, off_stage=off_stage, free=nothing_on_top, facts=habit_facts, all_days=all_days, own_days=own_days, today_by_bank=today_by_bank, evening_news=evening_news, app_page=open_app_page, notification_page=lambda: alarms["phone"].open_settings(),
            load_transactions=load_transactions, safe_a_day=safe_a_day, open_add=write_it_down, open_add_on=add_on_day, ask_permission=ask_for_notifications,
            can_ring=lambda: alarms["phone"] is not None or os.getenv("NFH_RING") == "1", new_sky=lambda: paint_background(), night=lambda: dark_mode_state["value"], clear_screen=only_the_sky, play=play_storm, play_words=storm_words, motion=lambda: motion["on"], side=lambda: side_pad["v"], letters=lambda: draw_stage["letters"],
            mask=hide_amounts_in, naira=naira, fmt_money=fmt_money, to_number=to_number, panel=panel, nav_row=nav_row, wide_button=wide_button, dlg_field=dlg_field, field_with_caption=field_with_caption,
            brand_header=brand_header, share_card_shell=share_card_shell, share_line=share_line, open_share_card=open_share_card, show_dialog=show_dialog, snack=snack, redraw=redraw, refresh=_refresh,
            open_page=lambda name: open_page(name), refresh_open_page=lambda: refresh_open_page(), refresh_if_open=lambda *names: refresh_if_open(*names), problem=remember_problem))

        await my.found()  # (for the sky)

        async def open_month(year, month):
            """A month of "My year", in Money."""
            current_view_date["year"], current_view_date["month"] = year, month
            money_view["tab"] = "list"
            mt_shown["n"] = 30
            await open_page("Money Tracker")
        my_year = year_page.Year(SimpleNamespace(
            prefs=prefs, load_transactions=load_transactions, all_days=all_days, found=my.found, load_ajo_groups=load_ajo_groups, load_goals=load_goals, goal_numbers=goal_numbers, name=lambda: (saved_name_state["value"] or "").split(" ")[0],
            category_icon=category_icon, category_colour=category_colour, naira=naira, fmt_money=fmt_money, panel=panel, panel_title=panel_title, progress_bar=ui_progress_bar, gold_button=gold_button, wide_button=wide_button,
            brand_header=brand_header, share_line=share_line, open_share_card=open_share_card, open_month=open_month, open_page=lambda name: open_page(name), refresh_open_page=lambda: refresh_open_page(),
            stage=stage_kit, box=lambda: ajo_draw_overlay_container, on_stage=on_stage, off_stage=off_stage, free=nothing_on_top, load_sounds=load_draw_sounds, letters=lambda: draw_stage["letters"], problem=remember_problem))
        todays = rates_page.Rates(SimpleNamespace(
            page=page, prefs=prefs, to_number=to_number, card=card, panel=panel, nav_row=nav_row, wide_button=wide_button, page_field=page_field, dlg_field=dlg_field, brand_header=brand_header, share_card_shell=share_card_shell,
            share_line=share_line, open_share_card=open_share_card, show_dialog=show_dialog, snack=snack, redraw=redraw, open_link=lambda url: open_link(url), open_page=lambda name: open_page(name),
            refresh_open_page=lambda: refresh_open_page(), refresh_if_open=lambda *names: refresh_if_open(*names)))
        my_weather = weather_page.Weather(SimpleNamespace(
            page=page, prefs=prefs, version=RELEASE, card=card, panel=panel, panel_title=panel_title, wide_button=wide_button, dlg_field=dlg_field, show_dialog=show_dialog, snack=snack, redraw=redraw, refresh=_refresh,
            open_link=lambda url: open_link(url), open_page=lambda name: open_page(name), refresh_open_page=lambda: refresh_open_page(), refresh_if_open=lambda *names: refresh_if_open(*names),
            is_open=lambda name: page_now["name"] == name and build_gen["n"] == my_gen, in_front=lambda: app_active["value"] and build_gen["n"] == my_gen, zone=phone_zone, motion=lambda: motion["on"], side=lambda: side_pad["v"],
            letters=lambda: draw_stage["letters"], can_ring=lambda: alarms["phone"] is not None or os.getenv("NFH_RING") == "1", ask_permission=ask_for_notifications, problem=remember_problem))
        help_pages = guide.Guide(SimpleNamespace(page=page, panel=panel, nav_row=nav_row, show_dialog=show_dialog, redraw=redraw, tour=lambda: show_tutorial_screen(), open_page=lambda name: open_page(name),
                                                 play=play_storm, personal=is_personal_build, has_widget=lambda: widget["it"] is not None))
        world_check = {"at": 0.0, "task": None}
        WORLD_KEYS = ("savings_goals", "debts", "ajo_groups", "month_todos", "quiet_days", "last_backup_on")

        def worlds_later(seconds=3.3):
            """Something was saved that can make a new world yours: look when nothing else is on the screen."""
            world_check["at"] = time.monotonic() + seconds
            if world_check["task"] is None or world_check["task"].done():
                world_check["task"] = asyncio.create_task(look_when_quiet())

        async def look_when_quiet():
            until = time.monotonic() + 120
            while build_gen["n"] == my_gen and time.monotonic() < until:
                left = world_check["at"] - time.monotonic()
                if left > 0 or not nothing_on_top():
                    await asyncio.sleep(max(0.4, min(left, 2)))
                    continue
                if not await my.close_finished():
                    await my.look()
                return

        # -------------------- THE WIDGET ON THE PHONE'S SCREEN --------------------
        widget = {"it": None, "at": 0.0, "task": None}
        WIDGET_KEYS = ("money_transactions_", "recurring_rules_", "month_todos", "quiet_days", "hide_amounts", "active_profile", "country", "currency", "app_pin_hash",
                       "ajo_groups", "ajo_live", "debts", "worlds_found", "rates_now", "rates_mine", "motion_effects", "weather_now", "weather_town", "weather_unit")

        def widget_later(key="money_transactions_"):
            """Something changed that the widget shows: write it a new note, when everything of this round is saved."""
            if widget["it"] is None or not key.startswith(WIDGET_KEYS):
                return
            widget["at"] = time.monotonic() + 1.5
            if widget["task"] is None or widget["task"].done():
                widget["task"] = asyncio.create_task(tell_widget())

        async def tell_widget():
            while build_gen["n"] == my_gen and widget["at"] > time.monotonic():
                await asyncio.sleep(max(0.05, widget["at"] - time.monotonic()))
            if build_gen["n"] != my_gen:
                return
            try:
                widget["it"].tell(await widget_note())
            except Exception as ex:
                remember_problem("Widget", ex)

        async def known_live():
            """{group: what this phone keeps about it}, for the live groups."""
            try:
                return {gid: e for gid, e in json.loads(await prefs.get("ajo_live") or "{}").items() if isinstance(e, dict)}
            except Exception:
                return {}

        async def names_in_groups():
            """{group: your own name in it}, for the live groups that you follow."""
            return {gid: e["me"] for gid, e in (await known_live()).items() if e.get("me")}

        async def widget_note():
            """The same sum as on Home, and what comes next. Whoever hides the amounts or locks the app doesn't want them on
            the phone's screen either; with a PIN the names stay away too."""
            today_d, own = datetime.date.today(), countries.money().code
            this = month_stats(await load_transactions(), today_d.year, today_d.month)
            row = habits.in_a_row(await all_days(), today_d)
            last = (today_d if row["today"] else today_d - habits.DAY) if row["now"] else None
            locked = bool(await prefs.get("app_pin_hash"))
            hide = locked or (await prefs.get("hide_amounts")) == "1"
            lines, worth, rain = [], {}, {}
            try:
                rain = await my_weather.for_the_widget()
            except Exception as ex:
                remember_problem("Weather", ex)
            try:
                lines = phone_widget.what_comes(reminder_todos(await load_todos()), await load_debts(), await load_ajo_groups(), today_d, not hide, not locked, await names_in_groups())
                if todays.kept is None:
                    await todays.load()
                worth = phone_widget.three_rates(todays.kept, todays.history, todays.mine, own)
            except Exception as ex:
                remember_problem("Widget", ex)
            return phone_widget.note(this["net"], this["count"], await safe_now(today_d, this["net"]), (row["now"], last), countries.money().front, hide, this["income"], this["spent"],
                                     f"{len(await my.found())} of {len(habits.WORLDS)} worlds", not motion["wanted"] or motion["still"], lines, worth, rain)

        def start_widget():
            if on_android(page):
                widget["it"] = phone_widget.for_this_app(_android_activity, lambda ex: remember_problem("Widget", ex))
                widget_later()
                if widget["it"] is not None:
                    asyncio.create_task(tell_about_size())

        def small_widget():
            try:
                return widget["it"] is not None and widget["it"].only_small()
            except Exception as ex:
                remember_problem("Widget", ex)
                return False

        async def tell_about_size():
            """Once: the widget on the phone's screen is of the small size, and there is a large one that shows much more."""
            await asyncio.sleep(9)
            for _ in range(40):
                if nothing_on_top():
                    break
                await asyncio.sleep(3)
            if build_gen["n"] != my_gen or not nothing_on_top() or await prefs.get("widget_size_told") or not small_widget():
                return
            await prefs.set("widget_size_told", "1")
            show_dialog(ft.SnackBar(ft.Text("The widget on your phone's screen is the small size. The large one also shows your Ajo and what comes next.", color="white"), bgcolor=PURPLE_TEXT, duration=ft.Duration(seconds=12),
                                    behavior=ft.SnackBarBehavior.FLOATING, margin=SNACK_MARGIN, persist=False, action=ft.SnackBarAction(label="Large one", text_color="#FFD54F", on_click=put_widget_on_screen)))
            redraw()

        async def put_widget_on_screen(e):
            """The phone asks, and puts it there by itself. Some phones can't: then by hand."""
            small = small_widget()
            try:
                if widget["it"].ask():
                    if small:
                        snack("When the large one is there: hold the small one on your phone's screen, and pull it to Remove.", seconds=9)
                    return
            except Exception as ex:
                remember_problem("Widget", ex)
            show_dialog(ft.AlertDialog(
                scrollable=True, modal=True, bgcolor="#FFFFFF", title=ft.Text("Put the widget on your screen", color=PURPLE_TEXT, weight=ft.FontWeight.BOLD),
                content=ft.Container(ft.Text(f"1. Go to your phone's own screen, and hold your finger on an empty place.\n2. Choose Widgets.\n3. Look for {APP_NAME}, hold the widget and pull it to its place.",
                                             color=DARK_TEXT, size=14), width=300),
                actions=[ft.TextButton("OK", on_click=lambda ev: page.pop_dialog(), style=ft.ButtonStyle(color=PURPLE_TEXT))], actions_alignment=ft.MainAxisAlignment.END))

        def something_saved(key):
            """prefs tells about everything that is saved."""
            alarms_changed(key)
            widget_later(key)
            if key in WORLD_KEYS or key.startswith("money_transactions_"):
                worlds_later()

        # -------------------- PAGES, TOP BAR AND BOTTOM BAR --------------------
        # Four main pages in the bar at the bottom. Everything else opens from them, with a back arrow.
        MAIN_PAGES = ("Home", "Money Tracker", "Ajo Groups", "Tools")
        PAGES = {  # name: (title, what is on the page, how it is brought up to date)
            "Home": ("Home", home_body, refresh_home_ui),
            "Money Tracker": ("Money", money_tab_content, refresh_money_ui),
            "Ajo Groups": (countries.circle(), ajo_tab_content, refresh_ajo_ui),
            "Tools": ("Tools", tools_body, refresh_tools_ui),
            "Salary": ("Salary and PAYE", salary_tab_content, refresh_calculators),
            "Housing": ("Housing upfront", housing_tab_content, refresh_calculators),
            "Debts": ("Debts", debts_body, refresh_debts_ui),
            "Receipts": ("My receipts", receipts_body, refresh_receipts),
            "Documents": ("My documents", document_bodies["Documents"], documents_shown("Documents", "refresh")),
            "Document": ("Document", document_bodies["Document"], documents_shown("Document", "refresh_one")),
            "Calendar": ("Money calendar", ahead_bodies["Calendar"], refresh_calendar),
            "Standing": ("What I own", ahead_bodies["Standing"], refresh_standing),
            "Loan": ("What a loan costs", ahead_bodies["Loan"], refresh_loan),
            "Debt plan": ("My plan out of debt", ahead_bodies["Debt plan"], refresh_debt_plan),
            "Cash Book": ("Petty Cash Book", cash_body, refresh_cash_ui),
            "Trading": ("Forex trading", trade_bodies["Trading"], trade_refresher("refresh")),
            "Lots": ("Lot calculator", trade_bodies["Lots"], trade_refresher("refresh_lots")),
            "Journal": ("Trading journal", trade_bodies["Journal"], trade_refresher("refresh_journal")),
            "Modules": ("EAs and strategies", trade_bodies["Modules"], trade_refresher("refresh_modules")),
            "Module": ("EA or strategy", trade_bodies["Module"], trade_refresher("refresh_module")),
            "Broker": ("Money with my broker", trade_bodies["Broker"], trade_refresher("refresh_broker")),
            "Market": ("Market clock and news", trade_bodies["Market"], trade_refresher("refresh_market")),
            "MT5": ("Link MT5", trade_bodies["MT5"], trade_refresher("refresh_link")),
            "My Year": ("My year", my_year.body, my_year.refresh),
            "Search": ("Search", search_tab_content, run_search),
            "Office": ("Office and PDF files", office_body, refresh_office_ui),
            "Office file": ("File", office_file_body, refresh_office_file),
            "Settings": ("Settings", settings_body, refresh_settings_ui),
            "Guide": ("How to use the app", help_pages.body, help_pages.refresh),
            "My Week": ("My week", my.week_body, my.refresh_week),
            "Challenges": ("Savings challenges", my.challenge_body, my.refresh_challenges),
            "My Galaxy": ("My galaxy", my.galaxy_body, my.refresh_galaxy),
            "Rates": ("Today's rates", todays.body, todays.refresh),
            "Weather": ("Weather", my_weather.body, my_weather.refresh),
        }
        trail = []  # the pages the back arrow returns to
        NAV_HEIGHT, AD_HEIGHT = 62, 66
        side_pad = {"v": 14}

        def round_button(icon, handler, tip, colour="white"):
            return ft.Container(ft.Icon(icon, color=colour, size=20), width=40, height=40, border_radius=20, alignment=ft.Alignment(0, 0),
                                bgcolor=ft.Colors.with_opacity(0.38, ft.Colors.BLACK), on_click=handler, ink=True, tooltip=tip)

        top_title = ft.Text("", size=19, weight=ft.FontWeight.W_800, color="white", max_lines=1, overflow=ft.TextOverflow.ELLIPSIS, expand=True, expand_loose=True, style=ON_SKY)
        top_sub = ft.Text("", size=12, color="#EADFF6", max_lines=1, overflow=ft.TextOverflow.ELLIPSIS, expand=True, expand_loose=True, style=ON_SKY)
        top_sub_arrow = ft.Icon(ft.Icons.ARROW_DROP_DOWN, color=GOLD, size=18, visible=False)
        top_text = ft.Container(
            ft.Column([ft.Row([top_sub, top_sub_arrow], spacing=0, tight=True), ft.Row([top_title, wave_hand], spacing=6, tight=True)], spacing=0, tight=True),
            expand=True, border_radius=10)
        top_actions = ft.Row([], spacing=8, tight=True)
        top_lead = ft.Container()
        top_bar = ft.Container(ft.Row([top_lead, top_text, top_actions], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER))

        def paint_top_bar():
            """The title, the small line above it, and the buttons on the right, for the open page."""
            name = page_now["name"]
            hour = datetime.datetime.now().hour
            top_title.value = PAGES[name][0]
            wave_hand.visible = name == "Home"
            top_sub_arrow.visible = name == "Money Tracker"
            top_text.on_click, top_text.ink = None, False
            top_actions.controls = []
            if name == "Home":
                top_sub.value = "Good morning" if 4 <= hour < 12 else ("Good afternoon" if 12 <= hour < 17 else "Good evening")
                top_title.value = saved_name_state["value"] or "Welcome"
                top_actions.controls = [
                    *([round_button(ft.Icons.FULLSCREEN_ROUNDED, only_the_sky, "Clear the screen")] if dark_mode_state["value"] and (page.width or 400) >= 350 else []),  # (on a very small phone: Tools, My galaxy)
                    round_button(ft.Icons.DARK_MODE_ROUNDED if dark_mode_state["value"] else ft.Icons.LIGHT_MODE_ROUNDED, toggle_dark_mode, "Galaxy mode on or off", GOLD),
                    round_button(ft.Icons.SETTINGS_ROUNDED, page_opener("Settings"), "Settings")]
            elif name == "Money Tracker":
                top_sub.value, top_sub.color = profile_name(), GOLD
                top_text.on_click, top_text.ink = open_profile_picker, True
                top_actions.controls = [round_button(ft.Icons.SEARCH_ROUNDED, open_search, "Search"),
                                        round_button(ft.Icons.TUNE_ROUNDED, open_money_options_menu, "More options", GOLD)]
            elif name == "Ajo Groups":
                top_sub.value, top_sub.color = ajo_now["name"] or "Rotating savings", GOLD
                top_sub_arrow.visible = ajo_now["exists"]
                if ajo_now["exists"]:
                    top_text.on_click, top_text.ink = open_ajo_switcher, True
                    top_actions.controls = [round_button(ft.Icons.TUNE_ROUNDED, open_ajo_options, "Group options", GOLD)]
            elif name in ("Tools", "Settings"):
                top_sub.value = f"{APP_NAME}"
            elif name in ("Search", "My Year"):
                top_sub.value = profile_name()
            elif name == "Office file" and office_ui["it"] is not None:
                office_ui["it"].paint_top(top_title, top_sub, top_actions)
            elif name == "Cash Book" and cash_ui["it"] is not None:
                cash_ui["it"].paint_top(top_sub, top_sub_arrow, top_text, top_actions)
            elif name == "Document":
                top_sub.value = "My documents"
                if documents_ui["it"] is not None and not lock_state["locked"]:
                    documents_ui["it"].paint_top(top_title, top_actions)
            else:
                top_sub.value = "Debts" if name in ("Loan", "Debt plan") else "EAs and strategies" if name == "Module" else "Forex trading" if name in trade_bodies and name != "Trading" else "Tools"
            if name not in ("Money Tracker", "Ajo Groups") and not (name == "Cash Book" and top_sub_arrow.visible):
                top_sub.color = "#EADFF6"
            top_lead.content = logo_wrapper if name in MAIN_PAGES else round_button(ft.Icons.ARROW_BACK_ROUNDED, go_back, "Back")

        # ---- the bar at the bottom: four pages and the + button, with the advert under it
        def nav_item(name, icon, text):
            return ft.Container(
                ft.Column([ft.Icon(icon, size=24), ft.Text(text, size=11, max_lines=1)], spacing=1, tight=True,
                          horizontal_alignment=ft.CrossAxisAlignment.CENTER, alignment=ft.MainAxisAlignment.CENTER),
                expand=True, height=54, border_radius=16, alignment=ft.Alignment(0, 0), ink=True, on_click=main_page_opener(name), data=name)

        def main_page_opener(name):
            async def go(e):
                await open_page(name)
            return go

        nav_items = [nav_item("Home", ft.Icons.HOME_ROUNDED, "Home"), nav_item("Money Tracker", ft.Icons.ACCOUNT_BALANCE_WALLET_ROUNDED, "Money"),
                     nav_item("Ajo Groups", ft.Icons.GROUPS_ROUNDED, countries.circle()), nav_item("Tools", ft.Icons.GRID_VIEW_ROUNDED, "Tools")]
        async def plus(e):
            """Money in or out. On the page of a cash book: a line for that book."""
            if page_now["name"] == "Cash Book" and cash_ui["it"] is not None and cash_ui["it"].book is not None:
                cash_ui["it"].open_expense()
            else:
                await open_add_sheet(e)
        add_button = ft.Container(ft.Icon(ft.Icons.ADD_ROUNDED, color=INK, size=32), width=54, height=54, border_radius=27, bgcolor=GOLD,
                                  alignment=ft.Alignment(0, 0), on_click=plus, ink=True, tooltip="Add income or expense")
        nav_bar = ft.Container(
            ft.Row([nav_items[0], nav_items[1], add_button, nav_items[2], nav_items[3]], spacing=2, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            height=NAV_HEIGHT, padding=ft.Padding(left=6, right=6, top=0, bottom=0))

        def paint_nav():
            main = next((p for p in [page_now["name"]] + trail[::-1] if p in MAIN_PAGES), "Home")
            for item in nav_items:
                on = item.data == main
                icon, text = item.content.controls
                icon.color = text.color = GOLD if on else "#EDE4F7"
                text.weight = ft.FontWeight.BOLD if on else None

        # -------------------- BANNER AD --------------------
        # Always in the same place under the buttons, with a clear gap, so it never covers anything
        # and nobody taps it by mistake. The space is given back when there is no advert to show.
        on_phone = page.platform in (ft.PagePlatform.ANDROID, ft.PagePlatform.IOS) and not page.web  # (an advert needs the phone app)
        fake_ad = os.getenv("NFH_FAKE_AD") == "1"  # only used in tests
        ad_state = {"room": on_phone or fake_ad}
        banner_ad_slot = ft.Container(width=320, height=50, alignment=ft.Alignment(0, 0),
                                      content=ft.Text("Advert", size=12, color="#7A6A8C") if fake_ad else None, bgcolor="#EDE7F3" if fake_ad else None)
        # Without an advert the strip is one pixel high. The next one is asked for out of sight, and the
        # buttons only move once there is really something to show.
        ad_strip = ft.Container(
            ft.Stack([ft.Container(ft.Row([banner_ad_slot], alignment=ft.MainAxisAlignment.CENTER), left=0, right=0, top=10)], clip_behavior=ft.ClipBehavior.HARD_EDGE),
            bgcolor="#0B0414", height=AD_HEIGHT if ad_state["room"] else 1, visible=on_phone or fake_ad, clip_behavior=ft.ClipBehavior.HARD_EDGE)

        def load_banner_ad():
            """Asks for the first advert. From then on the phone does it by itself: when there is none, it asks
            again after a pause (build_tools/one_advert.dart)."""
            if not on_phone or build_gen["n"] != my_gen:
                return

            def on_ad_error(e):
                # No advert at the moment (offline, or Google has none to show): the page gets the room.
                advert_note.update(none=advert_note["none"] + 1, why=str(e.data or ""), at=datetime.datetime.now())
                if ad_state["room"]:
                    ad_state["room"] = False
                    place_bottom()
                    redraw()

            def on_ad_load(e):
                advert_note.update(came=advert_note["came"] + 1, at=datetime.datetime.now())
                if not ad_state["room"]:
                    ad_state["room"] = True
                    place_bottom()
                    redraw()

            banner_ad_slot.content = fta.BannerAd(
                # The personal build shows Google's test ads, so your own phone never counts
                # as views on your real AdMob account.
                unit_id=("ca-app-pub-3940256099942544/6300978111" if is_personal_build()
                         else BANNER_AD_UNIT_ID.get(page.platform, BANNER_AD_UNIT_ID[ft.PagePlatform.ANDROID])),
                width=320, height=50, on_load=on_ad_load, on_error=on_ad_error)
            redraw()

        # ---- everything is stacked: bar on top, the page in the middle, buttons at the bottom
        page_area = ft.Container(expand=True)
        bottom_inner = ft.Container(ft.Column([nav_bar, ad_strip], spacing=0, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
                                    left=0, right=0, top=0)
        bottom_holder = ft.Container(ft.Stack([bottom_inner], clip_behavior=ft.ClipBehavior.HARD_EDGE), clip_behavior=ft.ClipBehavior.HARD_EDGE)
        room_box = ft.Container(ft.Column([top_bar, page_area, bottom_holder], spacing=0, horizontal_alignment=ft.CrossAxisAlignment.STRETCH))
        # (0.9999 is drawn as 1, without any extra work for the phone. With the 1 that every control has from the start, the
        # page would be built anew each time the app is locked, and forget how far you had scrolled.)
        SEEN = 0.9999
        main_layer = ft.Container(room_box, left=0, top=0, right=0, bottom=0, opacity=SEEN)
        screen_state = {"typing": False, "sig": None, "room": None}

        def screen_space():
            """(status bar height, height of the phone's own buttons at the bottom, is the keyboard open?)"""
            try:
                media = page.media
                # The keyboard makes the app's own room smaller than the screen; its height is not told here.
                covered = (page.height or 0) - screen_state["room"] if screen_state["room"] else 0
                bottom = float(media.view_padding.bottom or 0) or (in_browser.EDGE["bottom"] if ONLINE else 0.0)
                return float(media.view_padding.top or 0), bottom, max(covered, float(media.view_insets.bottom or 0)) > 120
            except Exception:
                return (28.0, 0.0, False) if on_phone else (0.0, 0.0, False)

        def place_bottom():
            """The buttons and the advert step aside while you type, while the app is locked, while there is only the sky,
            and during the Ajo draw. (The advert stays loaded; it is only out of sight.)"""
            main_layer.opacity = 0 if lock_state["locked"] or sky_only["on"] else SEEN  # a screen reader finds nothing behind the PIN page
            _top, phone_buttons, _typing = screen_space()
            ad_strip.height = AD_HEIGHT if ad_state["room"] else 1
            hide = (screen_state["typing"] or lock_state["locked"] or sky_only["on"] or ajo_draw_overlay_container.visible
                    or page_now["name"] == "Office file" and (page.height or 800) < 500)  # a sheet on a phone that lies on its side
            bottom_holder.height = 0 if hide else NAV_HEIGHT + (AD_HEIGHT if ad_state["room"] else 0) + phone_buttons
            night = dark_mode_state["value"]
            ad_strip.bgcolor = "#020108" if night else "#0B0414"
            nav_bar.bgcolor = "#05030D" if night else "#160726"
            nav_bar.border = ft.Border(top=ft.BorderSide(1, NIGHT_EDGE)) if night else None
            bottom_holder.bgcolor = ad_strip.bgcolor if ad_state["room"] else nav_bar.bgcolor

        def fit_screen():
            """Leaves room for the phone's status bar and buttons, and keeps lines short on tablets."""
            top, _bottom, _typing = screen_space()
            side_pad["v"] = max(14, ((page.width or 400) - 520) / 2)
            top_bar.padding = ft.Padding(left=side_pad["v"], right=side_pad["v"], top=max(top, 6) + 6, bottom=8)
            nav_bar.padding = ft.Padding(left=max(6, side_pad["v"] - 8), right=max(6, side_pad["v"] - 8), top=0, bottom=0)
            fit_lock()
            if page_area.content is not None:
                page_area.content.controls[0].padding = page_padding()
            place_bottom()

        def page_padding():
            if page_now["name"] == "Office file":  # a sheet needs all the room there is
                return ft.Padding(left=8, right=8, top=2, bottom=6)
            return ft.Padding(left=side_pad["v"], right=side_pad["v"], top=4, bottom=28)

        async def keyboard_gone():
            await asyncio.sleep(0.2)
            on_screen_change(sure=True)

        def on_screen_change(e=None, sure=False):
            """The keyboard opened or closed, or the phone was turned. It reports every small step of
            the movement; only a real change is acted on."""
            try:
                ft.context.mark_update_called()
            except Exception:
                pass
            top, bottom, typing = screen_space()
            sig = (round(top), round(bottom), typing, round(page.width or 0))
            if sig == screen_state["sig"] or build_gen["n"] != my_gen:
                return
            if screen_state["typing"] and not typing and not sure and screen_state["sig"][3] == sig[3]:
                page.run_task(keyboard_gone)  # from one box to the next it goes away for a moment only
                return
            turned = screen_state["sig"] is None or screen_state["sig"][3] != sig[3]
            opened = typing and not screen_state["typing"]
            screen_state["sig"], screen_state["typing"] = sig, typing
            fit_screen()
            if page_now["name"] == "Office file" and office_ui["it"] is not None:
                office_ui["it"].on_keyboard(opened)
                if turned:
                    office_ui["it"].on_turn()
            if sky_only["size"] and abs(sky_only["size"][0] - (page.width or 0)) > 60:
                paint_background()  # turned: the stars and the worlds need the new shape of the screen
                _refresh(background_layer)
            if turned and sky_only["game"]:
                asyncio.create_task(storm_now["it"].reshape())
            # The page itself only changes when the phone is turned, not each time the keyboard opens.
            _refresh(top_bar, bottom_holder, lock_overlay, *([page_area] if turned else []))
            if sheet_strip["box"] is not None:
                sheet_strip["box"].height = 0 if typing else bottom  # the keyboard takes that place
                _refresh(sheet_strip["box"])

        def on_room_change(e):
            screen_state["room"] = e.height
            on_screen_change()

        page.on_media_change = on_screen_change
        page.on_resize = on_screen_change
        if ONLINE:
            in_browser.EDGE["tell"] = on_screen_change
        # (Not on main_layer itself: its place in the Stack would be lost and the screen stays empty.)
        # (0: every step is reported. With a pause between the reports, the last one can be an old size: when the
        # keyboard goes away and comes back at once, the buttons would stand over it.)
        room_box.on_size_change, room_box.size_change_interval = on_room_change, 0

        def mount_page():
            """Puts the open page on the screen, from its top. (A ListView keeps the finished page and only
            slides it while you scroll. A scrolling Column drew every line again at each step: measured on
            a phone with a long list, that is 3 to 4 times the work.)"""
            body = ft.Container(PAGES[page_now["name"]][1], padding=page_padding())
            if page_now["name"] == "Office file":  # it scrolls by itself, with its own buttons in view
                body.expand = True
                page_area.content = ft.Column([body], expand=True, spacing=0, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
            else:
                home = page_now["name"] == "Home"
                home_slide["down"] = 0.0
                page_area.content = ft.ListView([body], expand=True, padding=0, spacing=0, on_scroll=home_slid if home else None, scroll_interval=250)

        async def to_page_top():
            try:
                await page_area.content.scroll_to(offset=0, duration=300)
            except Exception:
                pass

        async def bring_up_to_date(name):
            refresh = PAGES[name][2]
            page_now["day"] = datetime.date.today()
            if refresh is None:
                return
            try:
                await refresh()
            except Exception as ex:
                remember_problem(name, ex)
                snack("This page could not be brought up to date. Your records are safe.", color="#C62828", seconds=4)

        async def refresh_open_page():
            await bring_up_to_date(page_now["name"])
            redraw()

        async def refresh_if_open(*names):
            """For changes that arrive by themselves (bank alerts, repeating bills): a page you are
            typing in is left alone."""
            if page_now["name"] in names and build_gen["n"] == my_gen:
                await refresh_open_page()

        async def open_page(name, going_back=False):
            before = page_now["name"]
            if name not in PAGES:
                return
            if sky_only["game"]:
                storm_now["it"].leave()
                for _ in range(60):
                    if not sky_only["game"]:
                        break
                    await asyncio.sleep(0.05)
            elif sky_only["on"]:
                await screen_back()
            if name == before:
                await refresh_open_page()
                return
            if before == "Office file" and office_ui["it"] is not None:
                await office_ui["it"].leave()
            if name == "Home":
                trail.clear()
            elif not going_back:
                if name in MAIN_PAGES:
                    trail[:] = ["Home"]
                else:
                    trail.append(before)
            page_now["name"] = name
            if before == "Money Tracker":
                mt_shown["n"] = 30
            # The buttons answer the tap at once; the page follows as soon as its figures are ready.
            paint_nav()
            paint_top_bar()
            _refresh(nav_bar, top_bar)
            await bring_up_to_date(name)
            if page_now["name"] != name:
                return  # another page was tapped meanwhile
            mount_page()
            place_bottom()
            set_back_button()
            redraw()

        async def go_back(e=None):
            await open_page(trail.pop() if trail else "Home", going_back=True)

        # ---- the phone's own back button: page by page back to Home, then out of the app
        back_state = {"we_leave": on_android(page)}  # False: the phone closes the app by itself

        def set_back_button():
            try:
                view = page.views[0]
                view.can_pop = not back_state["we_leave"] and (page_now["name"] == "Home" or lock_state["locked"])
                view.on_confirm_pop = on_back_button
            except Exception:
                pass

        async def on_back_button(e):
            try:
                await page.views[0].confirm_pop(False)
            except Exception:
                pass
            if sky_only["on"] and not sky_only["game"] and not lock_state["locked"]:
                await screen_back()
            elif lock_state["locked"] or (page_now["name"] == "Home" and not ajo_draw_overlay_container.visible):
                if not leave_app():
                    back_state["we_leave"] = False
                    set_back_button()
                    redraw()
            elif draw_stage["world"] is not None:
                if draw_stage["world"].back():
                    draw_stage["world"].leave()
            elif ajo_draw_overlay_container.visible:
                if draw_stage["show"] is not None and draw_stage["show"].back():
                    await close_draw_overlay()
            else:
                await go_back()

        def name_changed():
            paint_top_bar()
            asyncio.create_task(refresh_open_page())

        saved_name_state["changed"] = name_changed

        try:
            await refresh_home_ui()
        except Exception as ex:
            remember_problem("Home", ex)
            home_body.controls = [ft.Text("Home could not load. Use the buttons below to open a page.", color="white", size=13)]

        background_layer = ft.Container(left=0, top=0, right=0, bottom=0)
        paint_background()

        def show_motion():
            motion["on"] = motion["wanted"] and motion["begun"] and not motion["still"]
            if not motion["on"]:
                logo_container.scale = 1.0
                wave_hand.rotate = 0
            paint_background()
            redraw()

        async def set_motion_effects(on):
            motion["wanted"] = bool(on)
            try:
                await prefs.set("motion_effects", "on" if on else "off")
            except Exception:
                pass
            show_motion()

        async def look_at_phone_animations():
            """Are the phone's own animations switched off (under Accessibility, or in the developer options)? Then
            the phone shows every movement as one quick jump: so nothing moves by itself here, and the live draw
            of an Ajo goes from planet to planet instead of turning (draw_show.py)."""
            try:
                seen = await asyncio.wait_for(access_service.get_accessibility_features(), timeout=3)
                still = bool(seen.disable_animations)
            except Exception:
                return
            if still != motion["still"]:
                motion["still"] = still
                if motion["wanted"]:
                    show_motion()

        settings_actions["motion"] = set_motion_effects

        STAGE_COLOUR = "#0D0D1A"
        ajo_draw_overlay_container = ft.Container(
            visible=False,
            bgcolor=STAGE_COLOUR,
            left=0, top=0, right=0, bottom=0,
        )

        # -------------------- ONLY THE SKY --------------------
        # The corners at the top of Home clear the screen: there is nothing but the galaxy, and the worlds you discovered
        # come closer. A finger moves them, two fingers make them larger or smaller (habit_pages.py). A tap anywhere, or the
        # phone's back button, brings everything back as it was.
        async def sky_tapped(e):
            await screen_back(slowly=True)

        stardust = star_trail.StarTrail(_refresh)  # shining stars follow the finger

        def fingers_come(e):
            ft.context.mark_update_called()
            my.sky_take(e.local_focal_point.x, e.local_focal_point.y, e.pointer_count or 1)
            stardust.begin(e.local_focal_point.x, e.local_focal_point.y)

        def fingers_move(e):
            ft.context.mark_update_called()
            my.sky_move(e.local_focal_point.x, e.local_focal_point.y, (e.scale or 1.0) if (e.pointer_count or 1) > 1 else 1.0)
            stardust.move(e.local_focal_point.x, e.local_focal_point.y)

        async def fingers_go(e):
            ft.context.mark_update_called()
            stardust.end()
            await my.sky_drop()

        sky_words = ft.Text("", size=14, color=GOLD, weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER)
        sky_how = ft.Text("", size=13, color="white", text_align=ft.TextAlign.CENTER)
        sky_play = ft.Container(ft.Row([ft.Icon(ft.Icons.ROCKET_LAUNCH_ROUNDED, color=INK, size=18), ft.Text("Play Bill Storm", color=INK, size=14, weight=ft.FontWeight.BOLD)], spacing=8, tight=True), bgcolor=GOLD, border_radius=21,
                                padding=ft.Padding(left=18, right=20, top=10, bottom=10), on_click=play_storm, ink=True)
        sky_hint = ft.Container(ft.Column([
            sky_play, ft.Container(ft.Column([sky_words, sky_how], spacing=0, tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                                   bgcolor=ft.Colors.with_opacity(0.6, ft.Colors.BLACK), border_radius=17, padding=ft.Padding(left=18, right=18, top=7, bottom=8))], spacing=10, tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
            opacity=0, animate_opacity=ft.Animation(500), ignore_interactions=True)
        sky_front = ft.Container(ft.Stack([stardust.layer, ft.Container(sky_hint, left=20, right=20, bottom=26, alignment=ft.Alignment(0, 1))]), bgcolor=ft.Colors.with_opacity(0.004, ft.Colors.BLACK))
        sky_overlay = ft.GestureDetector(sky_front, visible=False, left=0, top=0, right=0, bottom=0, on_tap=sky_tapped, on_scale_start=fingers_come, on_scale_update=fingers_move, on_scale_end=fingers_go)

        async def clear_screen(e=None):
            if sky_only["on"] or not dark_mode_state["value"] or lock_state["locked"] or ajo_draw_overlay_container.visible:
                return
            turn = sky_only["turn"] = sky_only["turn"] + 1
            sky_only["on"] = True
            if motion["on"]:
                for seen in (0.7, 0.35):
                    main_layer.opacity = seen
                    _refresh(main_layer)
                    await asyncio.sleep(0.05)
            place_bottom()
            found = len(my.known)
            sky_words.value = f"{found} of {len(habits.WORLDS)} worlds discovered" if found else "Every success adds a world here"
            sky_how.value = ("Move a world, or draw with stars. " if found else "Draw with stars. ") + "Tap to come back"
            sky_front.content.controls[1].bottom = 26 + screen_space()[1]
            stardust.ready()
            sky_overlay.visible = True
            sky_comes_near()
            redraw()
            asyncio.create_task(tell_and_leave(turn))

        def sky_comes_near():
            my.sky_near(True)
            sky = sky_only["sky"]
            sky.animate_scale, sky.animate_rotation = (ft.Animation(1500 if motion["on"] else 1, ft.AnimationCurve.EASE_IN_OUT_CUBIC) for _ in "ab")
            sky.scale, sky.rotate = 1.0, 0  # as large as the screen: the finger is where the world is

        def advert_away():
            """Google would go on changing the advert that nobody sees: it is given back, and asked for again later."""
            if on_phone and banner_ad_slot.content is not None:
                banner_ad_slot.content, sky_only["advert_gone"] = None, True
                _refresh(banner_ad_slot)

        async def tell_and_leave(turn):
            """The names and the hint are there for a moment. Then it is really only the sky."""
            def still():
                return sky_only["on"] and sky_only["turn"] == turn and build_gen["n"] == my_gen
            for wait, seen in ((1.0, True), (5.5, False)):
                await asyncio.sleep(wait)
                if not still():
                    return
                sky_hint.opacity, sky_hint.ignore_interactions = (1, False) if seen else (0, True)
                my.sky_near(True, names=seen)
                _refresh(sky_hint, *([my.sky["layer"]] if my.sky else []))
            await asyncio.sleep(18)
            if still():
                advert_away()

        async def screen_back(e=None, slowly=False):
            """Everything is there again."""
            if not sky_only["on"] or sky_only["game"]:
                return
            sky_only["on"] = False
            sky_overlay.visible, sky_hint.opacity, sky_hint.ignore_interactions = False, 0, True
            my.sky_near(False)
            if galaxy_now["anim"] is not None:
                galaxy_now["anim"]["turn_at"] = 0.0  # it goes on turning
            else:
                sky_only["sky"].scale = 1.1
            place_bottom()
            if slowly and motion["on"]:
                main_layer.opacity = 0.4
                redraw()
                await asyncio.sleep(0.06)
                place_bottom()
            redraw()
            if sky_only["advert_gone"]:
                sky_only["advert_gone"] = False
                load_banner_ad()

        view_container = ft.Stack(
            controls=[
                ft.Container(ft.Container(ft.Text("0000000000", size=13, no_wrap=True), on_size_change=letters_measured), left=0, top=0, opacity=0),
                background_layer,
                main_layer,
                sky_overlay,
                ajo_draw_overlay_container,
                lock_overlay,
            ],
            expand=True,
            opacity=0,
            animate_opacity=ft.Animation(400, ft.AnimationCurve.EASE_OUT),
        )

        paint_top_bar()
        paint_nav()
        mount_page()
        fit_screen()
        page.controls.clear()
        set_back_button()
        if not motion["on"]:
            view_container.opacity = 1
            view_container.animate_opacity = None
        page.add(view_container)
        redraw()
        if motion["on"]:
            await asyncio.sleep(0.03)
            view_container.opacity = 1
            _refresh(view_container)
        if build_gen["then"]:
            then, build_gen["then"] = build_gen["then"], ""
            if not lock_state["locked"]:
                await open_page(then)
        start_finger()
        prefs.on_saved = something_saved
        start_widget()
        start_phone_alarms()
        asyncio.create_task(what_was_tapped())

        async def begin_to_move():
            """The first page is there: now the sky comes alive. Together they kept a small phone busy for seconds."""
            until = time.monotonic() + 7
            while not motion["drawn"] and time.monotonic() < until:
                await asyncio.sleep(0.1)
            await asyncio.sleep(0.7)
            if build_gen["n"] == my_gen:
                motion["begun"] = True
                if motion["wanted"] and not motion["still"]:
                    show_motion()

        async def after_first_screen():
            # Heavy extras wait until the app is already usable.
            await asyncio.sleep(0.8)
            if on_phone:
                try:
                    await asyncio.to_thread(native_vibrate, 0)  # gets ready for the first tap
                except Exception:
                    pass
            file_opened = await open_waiting_file() or await open_chosen_file()
            await after_the_chooser(file_opened)
            try:
                file_opened = await photo_after_start() or file_opened
            except Exception as ex:
                remember_problem("Receipt", ex)
            await look_at_phone_animations()
            asyncio.create_task(begin_to_move())
            await asyncio.sleep(1.7)
            if build_gen["n"] != my_gen:
                return
            if os.path.exists(NOTIF_INBOX_FILE) or os.path.exists(NOTIF_INBOX_FILE + ".processing"):
                last_auto_ingest["t"] = time.monotonic()
                try:
                    await ingest_then_refresh()
                except Exception:
                    pass
            asyncio.create_task(todo_reminder_loop())
            if alerts_on:
                asyncio.create_task(capture_loop())
            if (await prefs.get("ajo_live") or "{}") != "{}" or await prefs.get("ajo_join"):
                await live()
            if await prefs.get("trade_link"):
                await (await trading()).begin()
            if not file_opened and window_open():
                asyncio.create_task(opening_popups())  # when that one is closed
            elif not file_opened:
                await opening_popups()
            await read_all_books()
            try:
                paid = await settle_debts()  # money that was already in Money, for a debt written down before
                ticked = await settle_ajo()
                if paid or ticked:
                    await refresh_if_open("Debts", "Home", "Tools")
                if paid:
                    await say_paid(paid)
                if ticked:
                    await say_ticked(ticked)
            except Exception as ex:
                remember_problem("Debts and Money", ex)
            worlds_later(1.0)
            await asyncio.sleep(1.5)
            if build_gen["n"] == my_gen:
                load_banner_ad()
            await asyncio.sleep(3)
            if build_gen["n"] == my_gen:
                asyncio.create_task(new_rates())
                asyncio.create_task(new_weather())
            if alerts_on and build_gen["n"] == my_gen:
                try:
                    await ingest_then_refresh()  # alerts found again when the listener was restarted (MainActivity.kt)
                except Exception:
                    pass
            await daily_safety_copy()
            await asyncio.to_thread(remove_old_engine)
            await photos_tidied()
            await look_back()

        async def new_rates():
            """Once a day, when there is internet."""
            try:
                await todays.load()
                await todays.look_for_new()
            except Exception as ex:
                remember_problem("Rates", ex)

        async def new_weather():
            """Every few hours, when there is internet and you chose a town or several (see weather.py for the rules of MET Norway)."""
            try:
                await my_weather.load()
                await my_weather.look_for_new()
            except Exception as ex:
                remember_problem("Weather", ex)

        async def look_back():
            """Did the phone close the app because something was wrong? Then keep the reason for a report."""
            await earlier_problems()
            if not on_android(page):
                return
            try:
                seen = int(await prefs.get("exit_notes_seen") or 0)
                notes = await asyncio.to_thread(why_it_stopped, max(seen, int((time.time() - 3 * 86400) * 1000)))
                if notes or not seen:
                    await prefs.set("exit_notes_seen", str(notes[0][0] if notes else int(time.time() * 1000)))
            except Exception:
                return
            for _when, text in reversed(notes):
                remember_problem("Look back", details=text)
            # (the first time, the notes are about the version before this one: nothing to say then)
            if notes and seen and is_personal_build() and build_gen["n"] == my_gen:
                snack("The app stopped by itself last time. Settings → Copy problem details has the reason.", color="#5B1372", seconds=8)

        asyncio.create_task(after_first_screen())
        resume_state = {"task": None}

        async def _catch_up_after_resume(away):
            """What can have changed while you were away. The phone is busy waking the app up at that
            moment, so the screen goes first, and the rest follows step by step."""
            if draw_sound.pop("resume_after", False) and ajo_draw_overlay_container.visible:
                try:
                    await asyncio.wait_for(start_draw_music(), timeout=3)
                except Exception:
                    pass
            await asyncio.sleep(0.8)
            if live_ui["it"] is not None:
                live_ui["it"].wake()
            if trade_ui["it"] is not None:
                trade_ui["it"].wake()
            for step in (look_at_phone_animations, check_todo_reminders, apply_recurring_all):
                if not app_active["value"] or build_gen["n"] != my_gen:
                    return  # gone again already
                try:
                    await asyncio.wait_for(step(), timeout=5)
                except Exception:
                    pass
                await asyncio.sleep(0.05)
            try:
                on_screen_change()
                if away > 60 or page_now["day"] != datetime.date.today():
                    paint_top_bar()  # the greeting follows the clock
                    _refresh(top_bar)
                    await asyncio.wait_for(refresh_if_open("Home", "Money Tracker", "Tools", "Debts", "Settings", "My Week", "Challenges", "Weather", "Trading", "Market"), timeout=10)
            except Exception:
                pass
            asyncio.create_task(new_weather())
            if alerts_on and app_active["value"]:
                await asyncio.sleep(0.7)
                last_auto_ingest["t"] = time.monotonic()
                try:
                    await ingest_then_refresh()
                except Exception:
                    pass

        async def on_app_lifecycle(e):
            state = getattr(e, "state", None)
            if state in (ft.AppLifecycleState.HIDE, ft.AppLifecycleState.PAUSE):
                app_active["value"] = False
                if sky_only["game"]:
                    storm_now["it"].rest()
                elif sky_only["on"]:
                    asyncio.create_task(screen_back())  # who comes back later finds the app, not an empty screen
                if lock_state["hidden_at"] is None:
                    lock_state["hidden_at"] = time.time()
                if office_ui["it"] is not None:
                    asyncio.create_task(office_ui["it"].leave())
                if draw_sound["music_playing"] and not sky_only["game"]:
                    draw_sound["resume_after"] = True
                    try:
                        # The phone may stop answering while the app is hidden; never wait forever.
                        await asyncio.wait_for(stop_draw_music(), timeout=3)
                    except Exception:
                        draw_sound["music_playing"] = False
            elif state in (ft.AppLifecycleState.RESUME, ft.AppLifecycleState.SHOW):
                hidden_at, lock_state["hidden_at"] = lock_state["hidden_at"], None
                in_chooser = external_busy["n"] > 0 or time.time() < external_busy["until"]
                if hidden_at is not None and time.time() - hidden_at > 60 and not in_chooser:
                    lock_app()  # away for over a minute: ask for the PIN again (if one is set)
                asyncio.create_task(open_waiting_file())  # also when the app was in view all the time (two apps side by side)
                asyncio.create_task(what_was_tapped())
                if receipts_ui["it"] is not None and receipts_ui["it"].camera is not None:
                    asyncio.create_task(receipts_ui["it"].came_back())
                if not app_active["value"]:
                    app_active["value"] = True
                    running = resume_state["task"]
                    if running is None or running.done():
                        resume_state["task"] = asyncio.create_task(_catch_up_after_resume(time.time() - hidden_at if hidden_at else 0))

        page.on_app_lifecycle_state_change = on_app_lifecycle
        asyncio.create_task(animate_logo_pulse_loop())
        asyncio.create_task(animate_logo_spin_loop())
        asyncio.create_task(animate_wave_loop())
        asyncio.create_task(balance_loop())

    # ==================================================================
    # STARTUP FLOW
    # ==================================================================
    if not page.controls:
        opening_page(page)
        redraw()
    await prefs.preload()

    try:
        terms_already_accepted = await prefs.get("terms_accepted")
    except Exception:
        terms_already_accepted = False

    if not terms_already_accepted:
        show_terms_screen()
    else:
        await check_name()


def startup_error_page(page, ex):
    """Shown only if the app cannot open at all: plain words first, the technical part for a report."""
    details = traceback.format_exc()

    async def copy_details(e):
        try:
            await copy_to_clipboard(details)
            e.control.content = ft.Text("Copied", color="#2A0845", weight=ft.FontWeight.BOLD)
            page.update()
        except Exception:
            pass

    page.controls.clear()
    page.bgcolor = "#4B0082"
    page.add(
        ft.Container(
            content=ft.Column(
                [
                    ft.Container(height=30),
                    ft.Text("The app couldn't open", size=22, weight=ft.FontWeight.BOLD, color="white"),
                    ft.Text("Your records are still saved on this phone. Close the app fully and open it again. "
                            "If this page comes back, tap the button and send the details to the developer.",
                            size=14, color="white"),
                    ft.ElevatedButton(content=ft.Text("Copy problem details", color="#2A0845", weight=ft.FontWeight.BOLD),
                                      on_click=copy_details, style=ft.ButtonStyle(bgcolor="#FFD54F")),
                    ft.Divider(color="white"),
                    ft.Text(f"{type(ex).__name__}: {ex}", size=12, color="#DDDDDD", selectable=True),
                    ft.Text(details[-1500:], size=9, color="#BBBBBB", selectable=True),
                ],
                scroll=ft.ScrollMode.AUTO,
                expand=True,
            ),
            padding=20,
            expand=True,
        )
    )
    page.update()


async def main(page: ft.Page):
    try:
        await build_ui(page)
    except Exception as ex:
        startup_error_page(page, ex)
    if ONLINE:
        in_browser.ready()


def before_main(page: ft.Page):
    try:
        opening_page(page)
    except Exception:
        pass  # main() tries again, and explains itself if the app really can't open


if __name__ == "__main__":
    ft.run(main, before_main=before_main)
