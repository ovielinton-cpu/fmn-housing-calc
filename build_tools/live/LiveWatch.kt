package {{ cookiecutter.org_name_2 }}.{{ cookiecutter.package_name }}

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.job.JobParameters
import android.app.job.JobService
import android.content.Context
import android.os.Build
import android.util.Base64
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest
import java.util.Calendar
import java.util.zip.Inflater
import javax.crypto.Mac
import javax.crypto.spec.SecretKeySpec
import kotlin.concurrent.thread
import kotlin.math.max

// Live Ajo groups while the app is closed. A few times a day the phone wakes this small part. It looks whether something
// has happened in a group that concerns the owner of this phone, and says so in a notification: your turn, your payment
// is confirmed, a draw, somebody new; and for the admin: somebody says "I have paid", or typed in a bank account.
// Everything else waits until the app is opened.
// The app hands over the list of its live groups (phone_live.py). What lies online is locked; it is opened here exactly
// as in live_ajo.py.
class LiveWatch : JobService() {

    override fun onStartJob(job: JobParameters): Boolean {
        thread {
            try {
                look()
            } catch (e: Exception) {
                // no internet: it looks again later
            }
            jobFinished(job, false)
        }
        return true
    }

    override fun onStopJob(job: JobParameters): Boolean = false

    private fun look() {
        val kept = getSharedPreferences(LIST, MODE_PRIVATE)
        val place = kept.getString("place", null) ?: return
        val groups = JSONArray(kept.getString("groups", null) ?: return)
        val hour = Calendar.getInstance().get(Calendar.HOUR_OF_DAY)
        if (hour !in 7..21) return  // at night nobody wants to hear about it
        val seen = try { JSONObject(kept.getString("seen", null) ?: "{}") } catch (e: Exception) { JSONObject() }
        for (i in 0 until groups.length()) {
            val group = groups.getJSONObject(i)
            try {
                val words = if (group.optBoolean("admin")) forTheAdmin(place, group, seen) else forAMember(place, group, seen)
                if (words != null) tell(group, words)
            } catch (e: Exception) {
                // this one can't be read now; the next one can
            }
        }
        kept.edit().putString("seen", seen.toString()).commit()
    }

    private fun forAMember(place: String, group: JSONObject, seen: JSONObject): String? {
        val at = group.getString("at")
        val had = seen.optJSONObject(at)?.takeIf { it.optLong("v") > group.optLong("v") } ?: group  // whichever is newer: what the app knows, or this part
        val number = fetch("${place}a/$at/v.json").trim().toLongOrNull() ?: return null
        if (number <= had.optLong("v")) return null
        val state = unlock(group.getString("key"), "a", JSONObject(fetch("${place}a/$at.json")).getString("d"))
        val now = state.getJSONObject("group")
        val order = now.optJSONArray("order") ?: JSONArray()
        val names = (0 until order.length()).map { order.optString(it) }
        val round = now.optInt("current_round", 1)
        val me = group.optString("me")
        val collector = names.getOrNull(round - 1) ?: ""
        val paid = now.optJSONObject("payments")?.optJSONObject(round.toString())?.optBoolean(me) ?: false
        val account = now.optJSONObject("accounts")?.optJSONObject(collector)?.optString("number") ?: ""
        val draw = state.optJSONObject("draw")?.takeIf { !it.has("given") && it.optLong("at") > System.currentTimeMillis() }
        val mine = now.optJSONObject("accounts")?.optJSONObject(group.optString("hand", me))?.optString("number") ?: ""
        val joined = state.optJSONObject("joined") ?: JSONObject()
        val before = had.optJSONArray("joined")?.let { list -> (0 until list.length()).map { list.optString(it) }.toSet() } ?: emptySet()
        val came = joined.keys().asSequence().filter { it !in before && it != me }.toList()
        val typed = had.optString("typed")
        val approved = typed.isNotEmpty() && mine == typed
        seen.put(at, JSONObject().put("v", number).put("round", round).put("paid", paid).put("order", names.size).put("account", account).put("draw", draw?.optString("id") ?: "")
            .put("joined", JSONArray((before + came).toList())).put("typed", if (approved) "" else typed))
        return when {
            draw != null && draw.optString("id") != had.optString("draw") -> "The order is drawn live ${time(draw.optLong("at"))}. Open the app and watch it with the others."
            names.isNotEmpty() && had.optInt("order") == 0 -> if (me in names) "The order is set. You collect in round ${names.indexOf(me) + 1}." else "The order is set."
            round > had.optInt("round", 1) && collector.isNotEmpty() -> if (collector == me) "Round $round begins: it is your turn to collect!" else "Round $round begins. $collector collects."
            round > had.optInt("round", 1) && names.isNotEmpty() -> "All rounds are over."
            paid && !had.optBoolean("paid") && me.isNotEmpty() -> "Your payment for round $round is confirmed."
            account.isNotEmpty() && had.optString("account").isNotEmpty() && account != had.optString("account") && round == had.optInt("round", 1) -> "$collector's bank account was changed. Check the name before you send money."
            approved -> "Your bank account is approved."
            came.isNotEmpty() -> welcome(came)
            else -> null
        }
    }

    private fun forTheAdmin(place: String, group: JSONObject, seen: JSONObject): String? {
        val at = group.getString("at")
        val answer = fetch("${place}m/$at.json").trim()
        if (!answer.startsWith("{")) return null
        val notes = JSONObject(answer)
        val round = group.optInt("round", 1).toString()
        val open = group.optJSONArray("unpaid")?.toString() ?: "[]"
        val known = HashSet<String>()
        for (list in listOf(group.optJSONArray("known"), seen.optJSONArray(at))) if (list != null) for (i in 0 until list.length()) known.add(list.optString(i))
        val fresh = LinkedHashSet<String>()
        val came = LinkedHashSet<String>()
        val typed = LinkedHashSet<String>()
        val names = group.optJSONArray("names")?.toString() ?: "[]"
        var receipt = false
        for (phone in notes.keys()) {
            val said = try { unlock(group.getString("key"), "m", notes.getJSONObject(phone).getString("d")) } catch (e: Exception) { continue }
            val name = said.optString("me")
            if (name.isNotEmpty() && names.contains(JSONObject.quote(name))) {
                if (known.add("in|$name")) came.add(name)
                val account = said.optJSONObject("acct")
                if (account != null && known.add("acct|$name|${account.optString("at")}")) typed.add(name)
            }
            val since = said.optJSONObject("paid")?.optString(round) ?: ""
            if (since.isEmpty() || !open.contains(JSONObject.quote(name)) || !known.add("$round|$name|$since")) continue
            fresh.add(name)
            if (said.optJSONObject("slip")?.has(round) == true) receipt = true
        }
        seen.put(at, JSONArray(known.toList().takeLast(300)))
        val words = ArrayList<String>()
        if (fresh.isNotEmpty()) words.add(together(fresh.toList()) + (if (fresh.size == 1) " says" else " say") + ": \u201CI have paid\u201D" + (if (receipt) ", with a receipt" else "") + ". Tap to confirm it.")
        if (typed.isNotEmpty()) words.add(together(typed.toList()) + " typed in " + (if (typed.size == 1) "a bank account" else "bank accounts") + ". Tap to approve " + (if (typed.size == 1) "it." else "them."))
        if (came.isNotEmpty()) words.add(welcome(came.toList()))
        return if (words.isEmpty()) null else words.joinToString(" ")
    }

    private fun together(names: List<String>) = when {
        names.size > 3 -> "${names[0]}, ${names[1]} and ${names.size - 2} more"
        names.size == 1 -> names[0]
        else -> "${names.dropLast(1).joinToString(", ")} and ${names.last()}"
    }

    private fun welcome(names: List<String>) = "${together(names)} ${if (names.size == 1) "has" else "have"} joined the group. Welcome!"

    private fun time(at: Long): String {
        val then = Calendar.getInstance().apply { timeInMillis = at }
        val today = Calendar.getInstance()
        val hour = android.text.format.DateFormat.format("h:mm a", then)
        return if (then.get(Calendar.DAY_OF_YEAR) == today.get(Calendar.DAY_OF_YEAR)) "today at $hour" else "on ${android.text.format.DateFormat.format("d MMMM", then)} at $hour"
    }

    private fun tell(group: JSONObject, words: String) {
        val shade = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        val number = group.getString("at").hashCode()
        val note = if (Build.VERSION.SDK_INT >= 26) {
            shade.createNotificationChannel(NotificationChannel(CHANNEL, "Live groups", NotificationManager.IMPORTANCE_DEFAULT).apply { description = "Your turn, your payments, and draws" })
            Notification.Builder(this, CHANNEL)
        } else {
            @Suppress("DEPRECATION")
            Notification.Builder(this).setDefaults(Notification.DEFAULT_ALL)
        }
        packageManager.getLaunchIntentForPackage(packageName)?.let {
            it.putExtra("nfh_opens", "Ajo Groups:" + group.optString("id"))  // MainActivity.kt keeps it for the app
            note.setContentIntent(PendingIntent.getActivity(this, number, it, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE))
        }
        val shield = resources.getIdentifier("ic_stat_nfh", "drawable", packageName)
        note.setSmallIcon(if (shield != 0) shield else applicationInfo.icon)
            .setColor(0xFF6A1BB0.toInt())
            .setContentTitle(group.optString("name"))
            .setContentText(words)
            .setStyle(Notification.BigTextStyle().bigText(words))
            .setVisibility(Notification.VISIBILITY_PRIVATE)
            .setShowWhen(true)
            .setAutoCancel(true)
        shade.notify(number, note.build())
    }

    private fun fetch(address: String): String {
        val line = URL(address).openConnection() as HttpURLConnection
        line.connectTimeout = 15000
        line.readTimeout = 15000
        line.setRequestProperty("User-Agent", "Linton Finance Hub")
        try {
            return line.inputStream.bufferedReader().use { it.readText() }
        } finally {
            line.disconnect()
        }
    }

    // ---- the lock (see live_ajo.py)
    private fun mac(key: ByteArray, vararg parts: ByteArray): ByteArray {
        val mac = Mac.getInstance("HmacSHA256")
        mac.init(SecretKeySpec(key, "HmacSHA256"))
        for (p in parts) mac.update(p)
        return mac.doFinal()
    }

    private fun part(key: String, what: String) = mac(key.toByteArray(), "linton live ajo: $what".toByteArray())

    private fun unlock(key: String, kind: String, words: String): JSONObject {
        val raw = Base64.decode(words, Base64.URL_SAFE or Base64.NO_PADDING or Base64.NO_WRAP)
        if (raw.size < 30 || raw[0] != 1.toByte()) throw IllegalArgumentException("another kind")
        val nonce = raw.copyOfRange(1, 13)
        val body = raw.copyOfRange(13, raw.size - 16)
        val seal = mac(part(key, "seal"), "$kind|".toByteArray(), nonce, body).copyOf(16)
        if (!MessageDigest.isEqual(seal, raw.copyOfRange(raw.size - 16, raw.size))) throw IllegalArgumentException("the seal is broken")
        val lock = part(key, "lock")
        var n = 0
        while (n * 32 < body.size) {
            val stream = mac(lock, nonce, byteArrayOf((n shr 24).toByte(), (n shr 16).toByte(), (n shr 8).toByte(), n.toByte()))
            for (i in 0 until minOf(32, body.size - n * 32)) body[n * 32 + i] = (body[n * 32 + i].toInt() xor stream[i].toInt()).toByte()
            n++
        }
        val opener = Inflater()
        opener.setInput(body)
        val out = java.io.ByteArrayOutputStream()
        val piece = ByteArray(16 * 1024)
        while (!opener.finished()) {
            val got = opener.inflate(piece)
            if (got == 0 && (opener.needsInput() || opener.needsDictionary())) break
            out.write(piece, 0, got)
            if (out.size() > 2_000_000) throw IllegalArgumentException("too much")
        }
        opener.end()
        return JSONObject(out.toString("UTF-8"))
    }

    companion object {
        const val LIST = "nfh_live"  // phone_live.py writes this list
        private const val CHANNEL = "live"
    }
}
