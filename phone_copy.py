"""The phone's own backup into its owner's Google account (Android calls it Auto Backup): the app does nothing for it, but
it can say when the last copy was made, and that the records came back on a new phone. See build_tools/copy."""
import datetime

NOTES = "nfh_copy"


def notes(activity):
    """{"made": when, "came_back": when, "too_large": when}, only what has happened. None: not on a phone, or an older build."""
    try:
        import importlib
        autoclass = importlib.import_module("jnius").autoclass
        phone = activity()
        name = autoclass("android.content.ComponentName")(phone.getPackageName(), phone.getPackageName() + ".MainActivity")
        if not phone.getPackageManager().getActivityInfo(name, 0).applicationInfo.backupAgentName:
            return None
        kept = phone.getSharedPreferences(NOTES, 0)
        found = {k: kept.getLong(k, 0) for k in ("made", "came_back", "too_large")}
        return {k: datetime.datetime.fromtimestamp(v / 1000) for k, v in found.items() if v}
    except Exception:
        return None


def when(moment, now):
    """'today at 2:14 AM', 'yesterday at 2:14 AM', '24 December'."""
    clock = f"{moment.hour % 12 or 12}:{moment.minute:02d} {'AM' if moment.hour < 12 else 'PM'}"
    days = (now.date() - moment.date()).days
    return f"today at {clock}" if days <= 0 else f"yesterday at {clock}" if days == 1 else f"{moment.day} {moment.strftime('%B')}" + (f" {moment.year}" if moment.year != now.year else "")


def words(found, now):
    """(is it good, what the backup window says)."""
    made = found.get("made")
    if found.get("too_large") and (not made or found["too_large"] >= made):
        return False, "Your records are too large for it. Please save a backup file."
    if not made:
        return False, "No copy yet. Your phone makes one at night, while it charges and has Wi-Fi. In the phone's Settings, under Google and Backup, it has to be on."
    return (now - made).days < 14, f"Copy made {when(made, now)}. On a new phone your records come back by themselves when you install the app."
