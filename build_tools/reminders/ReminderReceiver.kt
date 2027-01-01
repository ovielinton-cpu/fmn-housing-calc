package {{ cookiecutter.org_name_2 }}.{{ cookiecutter.package_name }}

import android.app.AlarmManager
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.RemoteInput
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.graphics.drawable.Icon
import android.media.AudioAttributes
import android.net.Uri
import android.os.Build
import org.json.JSONArray
import org.json.JSONObject

// To-dos, debts, Ajo rounds and the evening question, while the app is closed. The app hands its reminders to this small
// part (see phone_alarms.py). It keeps them in a list of its own and asks the phone's alarm clock to wake it: then it shows
// the notification, without starting the app. It also writes down when that was, so the app can tell what became of it.
class ReminderReceiver : BroadcastReceiver() {

    override fun onReceive(context: Context, intent: Intent) {
        try {
            when (intent.action) {
                CHANGE -> change(context, JSONArray(intent.getStringExtra("changes") ?: "[]"))
                RING, RING_TOO -> ring(context, intent.getIntExtra("id", 0))
                SAID -> said(context, intent.getIntExtra("id", 0), intent.getStringExtra("say") ?: "")
                ANSWERED -> answered(context, intent)
                // The phone was switched on again, or the app was updated: Android has forgotten the alarms. And when
                // it is allowed to be on the minute from now on, the alarms it has are set once more.
                Intent.ACTION_BOOT_COMPLETED, Intent.ACTION_MY_PACKAGE_REPLACED, EXACT_ALLOWED -> setAll(context)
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
        // The phone was off until the next morning: "What did you spend today?" makes no sense any more.
        if (one.optLong("until", Long.MAX_VALUE) < System.currentTimeMillis()) return
        show(context, id, one)
        came(context, id, one)
    }

    // When it came, and whether the phone lets this app's notifications through: {id: [time, 1 or 0]}, the newest 60.
    private fun came(context: Context, id: Int, one: JSONObject) {
        val kept = context.getSharedPreferences(LIST, Context.MODE_PRIVATE)
        val all = try { JSONObject(kept.getString("came", null) ?: "{}") } catch (e: Exception) { JSONObject() }
        val shade = context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        val seen = (Build.VERSION.SDK_INT < 24 || shade.areNotificationsEnabled()) &&
            (Build.VERSION.SDK_INT < 26 || shade.getNotificationChannel(channelOf(one))?.importance != NotificationManager.IMPORTANCE_NONE)
        all.put(id.toString(), JSONArray().put(System.currentTimeMillis()).put(if (seen) 1 else 0))
        while (all.length() > 60) all.remove(all.keys().asSequence().minByOrNull { all.optJSONArray(it)?.optLong(0) ?: 0L } ?: break)
        kept.edit().putString("came", all.toString()).commit()
    }

    // The button on a reminder ("Done", "Nothing today").
    private fun said(context: Context, id: Int, words: String) {
        (context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager).cancel(id)
        if (words.isNotEmpty()) keep(context, words)
    }

    // What was typed under a reminder ("lunch 1500, bus 300"), like an answer in a chat. Android turns a little wheel until the
    // notification changes: so it says that the words have arrived, and goes away by itself.
    private fun answered(context: Context, intent: Intent) {
        val id = intent.getIntExtra("id", 0)
        val one = JSONObject(intent.getStringExtra("one") ?: "{}")
        val answer = one.optJSONObject("answer") ?: return
        val words = RemoteInput.getResultsFromIntent(intent)?.getCharSequence(WORDS)?.toString()?.trim() ?: ""
        if (words.isEmpty()) return show(context, id, one, quietly = true)
        keep(context, answer.optString("say") + ":" + System.currentTimeMillis() + ":" + words)
        val thanks = JSONObject().put("title", answer.optString("thanks")).put("body", words).put("ring", one.optBoolean("ring")).put("opens", answer.optString("opens"))
        if (Build.VERSION.SDK_INT >= 26) show(context, id, thanks, quietly = true, seconds = 8)
        else (context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager).cancel(id)
    }

    // Kept until the app looks (take_taps in phone_alarms.py), in plain letters only: a picture among the words (a flag, a
    // face) would be cut in half on its way to Python.
    private fun keep(context: Context, words: String) {
        val kept = context.getSharedPreferences(LIST, Context.MODE_PRIVATE)
        val all = try { JSONArray(kept.getString("said", null) ?: "[]") } catch (e: Exception) { JSONArray() }
        val plain = all.put(words).toString().map { if (it.code in 32..126) it.toString() else String.format("\\u%04x", it.code) }.joinToString("")
        kept.edit().putString("said", plain).commit()
    }

    private fun setAll(context: Context) {
        val all = read(context)
        for (id in all.keys()) set(context, id.toInt(), all.getJSONObject(id).getLong("when"))
    }

    private fun set(context: Context, id: Int, time: Long) {
        val clock = context.getSystemService(Context.ALARM_SERVICE) as AlarmManager
        takeBack(context, id)
        if (Build.VERSION.SDK_INT < 31 || clock.canScheduleExactAlarms()) {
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

    private fun channelOf(one: JSONObject) = if (one.optBoolean("ring")) RINGING else CHANNEL

    // One short sound, or a ring of 20 seconds (reminder_ring.ogg) as loud as a call. On a silent phone both are silent.
    private fun builder(context: Context, shade: NotificationManager, one: JSONObject): Notification.Builder {
        val rings = one.optBoolean("ring")
        val tune = Uri.parse("android.resource://" + context.packageName + "/raw/nfh_ring")
        val asACall = AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_NOTIFICATION_RINGTONE).setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build()
        if (Build.VERSION.SDK_INT >= 26) {
            val channel = NotificationChannel(channelOf(one), if (rings) "Reminders that ring" else "Reminders", NotificationManager.IMPORTANCE_HIGH)
            channel.description = "To-dos, debts, savings groups and the evening question"
            if (rings) {
                channel.setSound(tune, asACall)
                channel.enableVibration(true)
                channel.vibrationPattern = PULSE
            }
            shade.createNotificationChannel(channel)
            return Notification.Builder(context, channel.id)
        }
        @Suppress("DEPRECATION")
        val note = Notification.Builder(context).setPriority(Notification.PRIORITY_HIGH)
        @Suppress("DEPRECATION")
        return if (rings) note.setSound(tune, asACall).setVibrate(PULSE).setDefaults(Notification.DEFAULT_LIGHTS) else note.setDefaults(Notification.DEFAULT_ALL)
    }

    // quietly: it was there before and only says something else now. seconds: then it goes by itself.
    private fun show(context: Context, id: Int, one: JSONObject, quietly: Boolean = false, seconds: Int = 0) {
        val shade = context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        val note = builder(context, shade, one)
        context.packageManager.getLaunchIntentForPackage(context.packageName)?.let {
            if (one.optString("opens").isNotEmpty()) it.putExtra(OPENS, one.optString("opens"))  // MainActivity.kt keeps it for the app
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
            .setOnlyAlertOnce(quietly)
            .setAutoCancel(true)
        if (seconds > 0 && Build.VERSION.SDK_INT >= 26) note.setTimeoutAfter(seconds * 1000L)
        val here = Intent(context, ReminderReceiver::class.java).putExtra("id", id)
        one.optJSONObject("answer")?.takeIf { Build.VERSION.SDK_INT >= 24 }?.let {
            val typed = RemoteInput.Builder(WORDS).setLabel(it.optString("hint")).build()
            // (Android writes the words into this intent, so it may be changed.)
            val send = PendingIntent.getBroadcast(context, id, Intent(here).setAction(ANSWERED).putExtra("one", one.toString()),
                PendingIntent.FLAG_UPDATE_CURRENT or (if (Build.VERSION.SDK_INT >= 31) PendingIntent.FLAG_MUTABLE else 0))
            note.addAction(Notification.Action.Builder(null as Icon?, it.optString("text"), send).addRemoteInput(typed).setAllowGeneratedReplies(false).build())
        }
        one.optJSONObject("button")?.let {
            note.addAction(Notification.Action.Builder(null as Icon?, it.optString("text"),
                PendingIntent.getBroadcast(context, id, Intent(here).setAction(SAID).putExtra("say", it.optString("say")), PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)).build())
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
        private const val EXACT_ALLOWED = "android.app.action.SCHEDULE_EXACT_ALARM_PERMISSION_STATE_CHANGED"
        private const val SAID = "nfh.SAID"
        private const val ANSWERED = "nfh.ANSWERED"
        private const val WORDS = "words"
        private const val CHANNEL = "reminders"
        private const val RINGING = "reminders_ring"
        private const val CHANGE = "nfh.CHANGE"
        private const val RING = "nfh.RING"
        private const val RING_TOO = "nfh.RING_TOO"
        private val PULSE = LongArray(32) { if (it == 0) 0L else if (it % 2 == 1) 700L else 560L }  // 20 seconds, too
    }
}
