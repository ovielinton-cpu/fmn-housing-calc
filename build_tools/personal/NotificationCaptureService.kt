package {{ cookiecutter.org_name_2 }}.{{ cookiecutter.package_name }}

import android.app.Notification
import android.content.ComponentName
import android.os.Bundle
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification
import org.json.JSONObject
import java.io.File
import java.io.FileOutputStream

/**
 * Listens for notifications system-wide and appends them, as one JSON line each, to
 * notification_inbox.jsonl in the app's own files folder
 * (/storage/emulated/0/Android/data/<package>/files/). The Python side of the app
 * reads that file, decides which ones are bank alerts, and adds them to Money Tracker.
 *
 * Needs only the "Notification access" switch in Android Settings; no storage permission.
 */
class NotificationCaptureService : NotificationListenerService() {

    companion object {
        private const val INBOX_FILE = "notification_inbox.jsonl"
    }

    override fun onListenerDisconnected() {
        super.onListenerDisconnected()
        // Phones with aggressive battery managers (Honor, Huawei, Xiaomi...) sometimes cut
        // the connection. Ask Android to reconnect instead of silently going deaf.
        try {
            NotificationListenerService.requestRebind(ComponentName(this, NotificationCaptureService::class.java))
        } catch (e: Exception) { }
    }

    override fun onListenerConnected() {
        super.onListenerConnected()
        // Catch up: alerts still sitting in the notification shade (for example ones that came
        // while the phone had put this listener to sleep) are captured as soon as it reconnects.
        // The app ignores anything it has already seen.
        try {
            activeNotifications?.forEach { capture(it) }
        } catch (e: Exception) { }
    }

    override fun onNotificationPosted(sbn: StatusBarNotification) {
        capture(sbn)
    }

    private fun capture(sbn: StatusBarNotification) {
        val pkg = sbn.packageName ?: return

        // Never capture our own app's notifications.
        if (pkg == applicationContext.packageName) return

        val notification = sbn.notification ?: return

        // Skip "doing work in the background", music players, downloads and the
        // summary card that groups several messages; they are never bank alerts.
        val flags = notification.flags
        if (flags and Notification.FLAG_ONGOING_EVENT != 0) return
        if (flags and Notification.FLAG_GROUP_SUMMARY != 0) return

        val extras: Bundle = notification.extras ?: return
        val title = extras.getCharSequence(Notification.EXTRA_TITLE)?.toString().orEmpty()
        val text = extras.getCharSequence(Notification.EXTRA_TEXT)?.toString().orEmpty()
        val bigText = extras.getCharSequence(Notification.EXTRA_BIG_TEXT)?.toString().orEmpty()

        // (body, time) pairs to save. SMS apps (Google Messages etc.) use MessagingStyle and
        // put SEVERAL messages in one notification when alerts arrive close together, so every
        // message is saved, not just the last one (that was how some alerts got lost).
        val entries = mutableListOf<Pair<String, Long>>()
        try {
            val msgs = extras.getParcelableArray(Notification.EXTRA_MESSAGES)
            msgs?.forEach { p ->
                val b = p as? Bundle
                if (b != null) {
                    val body = b.getCharSequence("text")?.toString().orEmpty()
                    val time = b.getLong("time", 0L)
                    if (body.isNotBlank()) entries.add(Pair(body, if (time > 0L) time else sbn.postTime))
                }
            }
        } catch (e: Exception) { }

        if (entries.isEmpty()) {
            // InboxStyle: one line per message. Save each line on its own.
            val lines = extras.getCharSequenceArray(Notification.EXTRA_TEXT_LINES)
                ?.map { it.toString() }?.filter { it.isNotBlank() }.orEmpty()
            if (lines.size > 1) {
                lines.forEach { entries.add(Pair(it, sbn.postTime)) }
            } else {
                val body = listOf(bigText, lines.joinToString("\n"), text).maxByOrNull { it.length }.orEmpty()
                if (title.isBlank() && body.isBlank()) return
                entries.add(Pair(body, sbn.postTime))
            }
        }

        for ((body, time) in entries) {
            val entry = JSONObject().apply {
                put("package", pkg)
                put("title", title)
                put("text", body)
                put("posted_at", time)
            }
            appendLine(entry.toString())
        }
    }

    override fun onNotificationRemoved(sbn: StatusBarNotification) {
        // Intentionally empty: only arriving notifications matter.
    }

    @Synchronized
    private fun appendLine(line: String) {
        try {
            val dir = getExternalFilesDir(null) ?: return
            if (!dir.exists()) dir.mkdirs()
            FileOutputStream(File(dir, INBOX_FILE), true).use {
                it.write((line + "\n").toByteArray(Charsets.UTF_8))
            }
        } catch (e: Exception) {
            // A missed notification must never crash a system-bound listener.
        }
    }
}
