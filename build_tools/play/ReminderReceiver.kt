package {{ cookiecutter.org_name_2 }}.{{ cookiecutter.package_name }}

import android.app.AlarmManager
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.graphics.drawable.Icon
import android.os.Build
import org.json.JSONArray
import org.json.JSONObject

// To-dos, debts and Ajo rounds that ring while the app is closed. The app hands its reminders to this small part
// (see phone_alarms.py). It keeps them in a list of its own and asks the phone's alarm clock to wake it: then it shows
// the notification, without starting the app. (Your personal build has an add-on of Flet for this.)
class ReminderReceiver : BroadcastReceiver() {

    override fun onReceive(context: Context, intent: Intent) {
        try {
            when (intent.action) {
                CHANGE -> change(context, JSONArray(intent.getStringExtra("changes") ?: "[]"))
                RING, RING_TOO -> ring(context, intent.getIntExtra("id", 0))
                SAID -> said(context, intent.getIntExtra("id", 0), intent.getStringExtra("say") ?: "")
                // The phone was switched on again, or the app was updated: Android has forgotten the alarms.
                Intent.ACTION_BOOT_COMPLETED, Intent.ACTION_MY_PACKAGE_REPLACED -> setAll(context)
            }
        } catch (e: Exception) {
            // A reminder that can't be shown never closes the app.
        }
    }

    private fun change(context: Context, changes: JSONArray) {
        val all = read(context)
        for (i in 0 until changes.length()) {
            val one = changes.getJSONObject(i)
            val id = one.getInt("id")
            if (one.optBoolean("now")) {
                show(context, id, one)
            } else if (one.optBoolean("off")) {
                all.remove(id.toString())
                takeBack(context, id)
            } else {
                all.put(id.toString(), one)
                set(context, id, one.getLong("when"))
            }
        }
        write(context, all)
    }

    private fun ring(context: Context, id: Int) {
        val all = read(context)
        val one = all.optJSONObject(id.toString()) ?: return  // the other of its two alarms was first
        all.remove(id.toString())
        write(context, all)
        takeBack(context, id)
        show(context, id, one)
    }

    // The button on a reminder ("Done", "Nothing today"): kept until the app looks (take_taps in phone_alarms.py).
    private fun said(context: Context, id: Int, words: String) {
        (context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager).cancel(id)
        if (words.isEmpty()) return
        val kept = context.getSharedPreferences(LIST, Context.MODE_PRIVATE)
        val all = try { JSONArray(kept.getString("said", null) ?: "[]") } catch (e: Exception) { JSONArray() }
        kept.edit().putString("said", all.put(words).toString()).commit()
    }

    private fun setAll(context: Context) {
        val all = read(context)
        for (id in all.keys()) set(context, id.toInt(), all.getJSONObject(id).getLong("when"))
    }

    private fun set(context: Context, id: Int, time: Long) {
        val clock = context.getSystemService(Context.ALARM_SERVICE) as AlarmManager
        if (Build.VERSION.SDK_INT < 31) {
            clock.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, time, alarm(context, id, RING))
        } else {
            // Newer phones keep alarms on the minute for clocks and calendars. Two ordinary ones come close: the first
            // rings within ten minutes, the second also while the phone is in a deep sleep.
            clock.setWindow(AlarmManager.RTC_WAKEUP, time, 10 * 60 * 1000L, alarm(context, id, RING))
            clock.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, time, alarm(context, id, RING_TOO))
        }
    }

    private fun takeBack(context: Context, id: Int) {
        val clock = context.getSystemService(Context.ALARM_SERVICE) as AlarmManager
        clock.cancel(alarm(context, id, RING))
        clock.cancel(alarm(context, id, RING_TOO))
    }

    private fun alarm(context: Context, id: Int, action: String): PendingIntent =
        PendingIntent.getBroadcast(context, id, Intent(context, ReminderReceiver::class.java).setAction(action).putExtra("id", id),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)

    private fun show(context: Context, id: Int, one: JSONObject) {
        val shade = context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        val note = if (Build.VERSION.SDK_INT >= 26) {
            val channel = NotificationChannel(CHANNEL, "Reminders", NotificationManager.IMPORTANCE_HIGH)
            channel.description = "To-dos, debts and savings groups"
            shade.createNotificationChannel(channel)
            Notification.Builder(context, CHANNEL)
        } else {
            @Suppress("DEPRECATION")
            Notification.Builder(context).setPriority(Notification.PRIORITY_HIGH).setDefaults(Notification.DEFAULT_ALL)
        }
        context.packageManager.getLaunchIntentForPackage(context.packageName)?.let {
            if (one.has("opens")) it.putExtra(OPENS, one.optString("opens"))  // MainActivity.kt keeps it for the app
            note.setContentIntent(PendingIntent.getActivity(context, id, it, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE))
        }
        val shield = context.resources.getIdentifier("ic_stat_nfh", "drawable", context.packageName)
        val words = one.optString("body")
        note.setSmallIcon(if (shield != 0) shield else context.applicationInfo.icon)
            .setColor(0xFF6A1BB0.toInt())
            .setContentTitle(one.optString("title"))
            .setContentText(words)
            .setStyle(Notification.BigTextStyle().bigText(words))
            .setCategory(Notification.CATEGORY_REMINDER)
            .setVisibility(Notification.VISIBILITY_PRIVATE)
            .setShowWhen(true)
            .setAutoCancel(true)
        one.optJSONObject("button")?.let {
            val tap = Intent(context, ReminderReceiver::class.java).setAction(SAID).putExtra("id", id).putExtra("say", it.optString("say"))
            note.addAction(Notification.Action.Builder(null as Icon?, it.optString("text"),
                PendingIntent.getBroadcast(context, id, tap, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)).build())
        }
        shade.notify(id, note.build())
    }

    private fun read(context: Context): JSONObject =
        try { JSONObject(context.getSharedPreferences(LIST, Context.MODE_PRIVATE).getString("all", null) ?: "{}") } catch (e: Exception) { JSONObject() }

    private fun write(context: Context, all: JSONObject) {
        context.getSharedPreferences(LIST, Context.MODE_PRIVATE).edit().putString("all", all.toString()).commit()
    }

    companion object {
        const val LIST = "nfh_reminders"           // phone_alarms.py reads this list too
        const val OPENS = "nfh_opens"
        private const val SAID = "nfh.SAID"
        private const val CHANNEL = "reminders"
        private const val CHANGE = "nfh.CHANGE"
        private const val RING = "nfh.RING"
        private const val RING_TOO = "nfh.RING_TOO"
    }
}
