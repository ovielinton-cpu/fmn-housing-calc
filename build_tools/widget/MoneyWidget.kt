package {{ cookiecutter.org_name_2 }}.{{ cookiecutter.package_name }}

import android.app.AlarmManager
import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.BitmapShader
import android.graphics.Canvas
import android.graphics.Matrix
import android.graphics.Paint
import android.graphics.RectF
import android.graphics.Shader
import android.graphics.Typeface
import android.os.Build
import android.os.Bundle
import android.text.Spannable
import android.text.SpannableStringBuilder
import android.text.style.ForegroundColorSpan
import android.text.style.RelativeSizeSpan
import android.view.View
import android.widget.RemoteViews
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.util.Calendar
import java.util.Locale
import java.util.TimeZone
import kotlin.concurrent.thread
import kotlin.math.abs
import kotlin.math.floor
import kotlin.math.log10
import kotlin.math.max
import kotlin.math.min

// The widget for the phone's own screen: what is safe to spend today, today's rates, what comes next, your streak, and
// a + that opens the window for a new entry, all in front of a galaxy of its own that turns. The app writes a note for
// it whenever something changes (phone_widget.py). The widget works out the words itself, so that they are right on a
// new day too, while the app is closed; and it gets the new rates of the day by itself.
class MoneyWidget : AppWidgetProvider() {

    override fun onReceive(context: Context, intent: Intent) {
        try {
            if (intent.action in listOf(NEWS, NEW_DAY, Intent.ACTION_TIME_CHANGED, Intent.ACTION_TIMEZONE_CHANGED)) {
                intent.getStringExtra("news")?.let { kept(context).edit().putString("news", it).commit() }
                paintAll(context)
                if (intent.action == NEW_DAY) newRates(context)
            } else {
                super.onReceive(context, intent)
            }
        } catch (e: Exception) {
            // A widget that can't be painted never disturbs the phone.
        }
    }

    override fun onUpdate(context: Context, manager: AppWidgetManager, ids: IntArray) {
        paintAll(context)
        newRates(context)
    }

    override fun onAppWidgetOptionsChanged(context: Context, manager: AppWidgetManager, id: Int, options: Bundle?) = paintAll(context)

    override fun onDisabled(context: Context) = clock(context).cancel(newDay(context))

    private fun paintAll(context: Context) {
        val manager = AppWidgetManager.getInstance(context)
        val ids = manager.getAppWidgetIds(ComponentName(context, MoneyWidget::class.java))
        if (ids.isEmpty()) return
        for (id in ids) {
            val size = manager.getAppWidgetOptions(id)
            manager.updateAppWidget(id, paint(context, size.getInt(AppWidgetManager.OPTION_APPWIDGET_MIN_WIDTH, 0), size.getInt(AppWidgetManager.OPTION_APPWIDGET_MAX_HEIGHT, 0)))
        }
        // Once more when the sky gets its next colour, and just after midnight: a new day has another amount. (The phone
        // needn't wake up for it.)
        val next = Calendar.getInstance()
        val hour = SKIES.firstOrNull { it > next.get(Calendar.HOUR_OF_DAY) }
        if (hour == null) next.add(Calendar.DATE, 1)
        next.set(Calendar.HOUR_OF_DAY, hour ?: 0)
        next.set(Calendar.MINUTE, 0)
        next.set(Calendar.SECOND, 20)
        clock(context).setWindow(AlarmManager.RTC, next.timeInMillis, 10 * 60 * 1000L, newDay(context))
    }

    // wide, high: how much room it has on the screen, in dp (0: the phone doesn't say).
    internal fun paint(context: Context, wide: Int, high: Int): RemoteViews {
        val news = read(kept(context).getString("news", null))
        val letters = max(1f, context.resources.configuration.fontScale)
        val room = if (high <= 0) 270f else high / (0.35f + 0.65f * letters)  // large letters need more of it
        val big = high <= 0 || high >= 112
        val look = RemoteViews(context.packageName, if (big) R.layout.nfh_widget_big else R.layout.nfh_widget)

        val still = news.optBoolean("still")
        for (part in listOf(R.id.nfh_stars, R.id.nfh_turns, R.id.nfh_orbit)) look.setViewVisibility(part, if (still) View.GONE else View.VISIBLE)
        look.setViewVisibility(R.id.nfh_stands, if (still) View.VISIBLE else View.GONE)
        try {
            look.setImageViewBitmap(R.id.nfh_sky, sky(context, if (wide > 0) wide else 340, if (high > 0) high else 270))
        } catch (e: Throwable) {
            // the plain dark ground stays
        }

        val worlds = news.optString("worlds").let { if (it.isEmpty()) "" else (if (Build.VERSION.SDK_INT >= 29) "\uD83E\uDE90 " else "\uD83C\uDF0D ") + it }
        val roomForLine = (if (wide > 0) wide else 340) - (if (big) 48f + length(context, worlds) else 110f)
        val title = money(context, look, news, big, wide in 1..219, roomForLine)
        if (big) {
            val rates = room >= 178 && rates(context, look, news)
            look.setViewVisibility(R.id.nfh_rates, if (rates) View.VISIBLE else View.GONE)
            var left = room - 116 - (if (rates) 68 else 0)
            val foot = left >= 22
            if (rates && !foot) look.setViewVisibility(R.id.nfh_left, View.GONE)  // the two would touch
            look.setViewVisibility(R.id.nfh_foot, if (foot) View.VISIBLE else View.GONE)
            if (foot) left -= 22
            lines(context, look, news, if (left < 38) 0 else min(4, floor((left - 17) / 21.5).toInt()))
            look.setTextViewText(R.id.nfh_worlds, worlds)
            look.setOnClickPendingIntent(R.id.nfh_worlds, opens(context, "My Galaxy", 703))
        } else {
            look.setViewVisibility(R.id.nfh_line, if (high in 1..71) View.GONE else View.VISIBLE)
            val worth = if (wide in 1..249) emptyList() else worths(context, news)
            if (worth.isNotEmpty() && (high == 0 || high > 71)) {  // the rates in one line; the streak moves up to the title
                val space = ((if (wide > 0) wide else 340) - 108) / (letters * 1.08f)  // as many as really have room, also with large letters
                look.setTextViewText(R.id.nfh_line, inOneLine((worth.size downTo 1).map { worth.take(it) }.firstOrNull { some -> some.sumOf { short(it).length * 6.0 + 33 } - 8 <= space } ?: worth.take(1)))
                val streak = news.optInt("streak", 0)
                if (streak >= 2 && news.optString("last") in listOf(day(0), day(-1))) look.setTextViewText(R.id.nfh_title, "$title   \uD83D\uDD25 $streak")
            }
            val next = news.optJSONArray("lines")?.optJSONArray(0)
            val away = next?.let { daysTo(it.optString(2)) }
            val fits = next != null && room >= 90
            look.setViewVisibility(R.id.nfh_next, if (fits) View.VISIBLE else View.GONE)
            if (fits) look.setTextViewText(R.id.nfh_next, (next!!.optString(0) + " " + next.optString(1) + (if (away == null) "" else ", " + said(away, next.optString(3)))).trim())
        }
        look.setOnClickPendingIntent(R.id.nfh_all, opens(context, "Home", 701))
        look.setOnClickPendingIntent(R.id.nfh_add, opens(context, "Add", 702))
        return look
    }

    // How long these words are in the bold letters of the line at the bottom, in dp. (Phones have letters of their own, and some are wide.)
    private fun length(context: Context, words: String): Float {
        val phone = context.resources.displayMetrics
        val pen = Paint(Paint.ANTI_ALIAS_FLAG).apply { textSize = 12 * phone.scaledDensity; typeface = Typeface.DEFAULT_BOLD }
        return pen.measureText(words) / phone.density
    }

    // Fills in the amount, and gives back the words above it. room: for the line about your streak.
    private fun money(context: Context, look: RemoteViews, news: JSONObject, big: Boolean, narrow: Boolean, room: Float): String {
        val today = day(0)
        val front = news.optString("front")
        val hide = news.optBoolean("hide")
        val net = news.optDouble("net", 0.0)
        var title = "Safe to spend today"
        var under = ""
        val amount: String
        val fresh = news.has("state") && today <= news.optString("until")
        if (!news.has("state")) {
            title = "Your money"
            amount = "Open the app"
        } else if (!fresh) {
            title = "A new month"
            amount = "Write down your income"
        } else if (news.optString("state") == "none") {
            title = "Nothing written down yet"
            amount = "Tap +"
        } else if (hide) {
            amount = "$front •••••"
            under = "Amounts are hidden"
        } else if (news.optString("state") == "over") {
            title = "Spent more than came in"
            amount = front + written(-net, 1.0)
        } else if (news.optDouble("free", 0.0) < 0) {
            title = "Your plans need"
            amount = front + written(-news.optDouble("free", 0.0), 1.0) + " more"
            under = front + written(net, 1.0) + " left this month"
        } else {
            // the same sum as safe_to_spend() in finance_logic.py
            val days = daysUntil(news.optString("until"))
            var step = news.optDouble("step", 10.0)
            val each = max(news.optDouble("free", 0.0), 0.0) / days
            if (step == 1.0 && each < 10) step = 0.1
            amount = front + written(floor(each / step + 1e-9) * step, step)
            under = front + written(net, 1.0) + " left this month"
        }
        if (narrow && title == "Safe to spend today") title = "Safe today"
        look.setTextViewText(R.id.nfh_title, title)
        look.setTextViewText(R.id.nfh_amount, amount)
        val streak = news.optInt("streak", 0)
        val last = news.optString("last")
        val line = when {  // the long words, and shorter ones for when there is no room
            streak >= 2 && last == today -> listOf("\uD83D\uDD25 $streak days in a row", "\uD83D\uDD25 $streak days")
            last == today -> listOf("\uD83D\uDD25 Today is written down", "\uD83D\uDD25 Today is done")
            streak >= 2 && last == day(-1) -> listOf("\uD83D\uDD25 $streak days in a row. And today?", "\uD83D\uDD25 $streak days. And today?", "\uD83D\uDD25 $streak days")
            streak == 1 && last == day(-1) -> listOf("\uD83D\uDD25 Make it 2 days in a row", "\uD83D\uDD25 Make it 2 days")
            else -> listOf("Start a new streak today", "Start a new streak")
        }
        look.setTextViewText(R.id.nfh_line, line.firstOrNull { length(context, it) + 2 <= room } ?: line.last())
        if (big) {
            val used = if (fresh && !hide) news.optInt("used", -1) else -1
            look.setViewVisibility(R.id.nfh_bar, if (used < 0) View.GONE else View.VISIBLE)
            look.setProgressBar(R.id.nfh_bar, 100, min(100, max(0, used)), false)
            look.setTextViewText(R.id.nfh_left, under)
            look.setViewVisibility(R.id.nfh_left, if (under.isEmpty()) View.GONE else View.VISIBLE)
        }
        return title
    }

    private class Worth(val code: String, val flag: String, val worth: Double, val moved: Double) {
        val same get() = abs(moved) < 0.0005
        val sign get() = if (moved > 0) "\u25B2" else "\u25BC"
        val colour get() = if (same) 0xFF9FC9C2.toInt() else if (moved > 0) 0xFFFFC46B.toInt() else 0xFF7CF5C0.toInt()
    }

    // What the money of other countries is worth, and how that changed since the day before: from the app, or newer ones that the widget got itself.
    private fun worths(context: Context, news: JSONObject): List<Worth> {
        val list = news.optJSONObject("rates")?.optJSONArray("list") ?: return emptyList()
        val own = read(kept(context).getString("rates", null))
        val mine = if (own.optString("day") > (news.optJSONObject("rates")?.optString("day") ?: "") && own.optString("own") == news.optJSONObject("rates")?.optString("own")) own.optJSONObject("list") else null
        return (0 until min(3, list.length())).mapNotNull { list.optJSONArray(it) }.map { one ->
            val newer = mine?.optJSONArray(one.optString(0))
            Worth(one.optString(0), one.optString(1), newer?.optDouble(0) ?: one.optDouble(2), newer?.optDouble(1, 0.0) ?: one.optDouble(3, 0.0))
        }
    }

    private fun short(one: Worth): String = if (one.worth >= 100) String.format(Locale.US, "%,.0f", one.worth) else number(one.worth)

    // For the small size: a flag, the worth, and a small arrow, up to three times.
    private fun inOneLine(list: List<Worth>): CharSequence {
        val line = SpannableStringBuilder()
        for (one in list) {
            if (line.isNotEmpty()) line.append("   ")
            line.append(one.flag.ifEmpty { one.code }).append(" ")
            val from = line.length
            line.append(short(one))
            line.setSpan(ForegroundColorSpan(0xFFFFFFFF.toInt()), from, line.length, Spannable.SPAN_EXCLUSIVE_EXCLUSIVE)
            if (one.same) continue
            val at = line.length
            line.append(" " + one.sign)
            line.setSpan(ForegroundColorSpan(one.colour), at, line.length, Spannable.SPAN_EXCLUSIVE_EXCLUSIVE)
            line.setSpan(RelativeSizeSpan(0.72f), at, line.length, Spannable.SPAN_EXCLUSIVE_EXCLUSIVE)
        }
        return line
    }

    private fun rates(context: Context, look: RemoteViews, news: JSONObject): Boolean {
        val list = worths(context, news)
        val columns = listOf(R.id.nfh_r1, R.id.nfh_r2, R.id.nfh_r3)
        val names = listOf(R.id.nfh_r1_name, R.id.nfh_r2_name, R.id.nfh_r3_name)
        val amounts = listOf(R.id.nfh_r1_worth, R.id.nfh_r2_worth, R.id.nfh_r3_worth)
        val moves = listOf(R.id.nfh_r1_move, R.id.nfh_r2_move, R.id.nfh_r3_move)
        for (n in 0..2) {
            val one = list.getOrNull(n)
            look.setViewVisibility(columns[n], if (one == null) View.GONE else View.VISIBLE)
            if (one == null) continue
            look.setTextViewText(names[n], (one.flag + " 1 " + one.code).trim())
            look.setTextViewText(amounts[n], number(one.worth))
            look.setTextViewText(moves[n], if (one.same) "no change" else one.sign + " " + String.format(Locale.US, "%.2f%%", abs(one.moved) * 100))
            look.setTextColor(moves[n], one.colour)
        }
        look.setOnClickPendingIntent(R.id.nfh_rates, opens(context, "Rates", 704))
        return list.isNotEmpty()
    }

    // What comes next: a round of a group, a to-do with a date, a debt. [picture, words, day, hour, page]
    private fun lines(context: Context, look: RemoteViews, news: JSONObject, most: Int) {
        val list = news.optJSONArray("lines") ?: JSONArray()
        val rows = listOf(Triple(R.id.nfh_l1, R.id.nfh_l1_what, R.id.nfh_l1_when), Triple(R.id.nfh_l2, R.id.nfh_l2_what, R.id.nfh_l2_when),
            Triple(R.id.nfh_l3, R.id.nfh_l3_what, R.id.nfh_l3_when), Triple(R.id.nfh_l4, R.id.nfh_l4_what, R.id.nfh_l4_when))
        val shown = min(most, max(1, list.length()))
        look.setViewVisibility(R.id.nfh_lines, if (shown > 0 && news.has("state")) View.VISIBLE else View.GONE)
        rows.forEachIndexed { n, row ->
            look.setViewVisibility(row.first, if (n < shown) View.VISIBLE else View.GONE)
            if (n >= shown) return@forEachIndexed
            val one = list.optJSONArray(n)
            look.setTextViewText(row.second, if (one == null) "\u2728 Nothing is due this week" else (one.optString(0) + " " + one.optString(1)).trim())
            val away = one?.let { daysTo(it.optString(2)) }
            look.setTextViewText(row.third, if (one == null || away == null) "" else said(away, one.optString(3)))
            look.setTextColor(row.third, if (away != null && away < 0) 0xFFFF9E94.toInt() else 0xFFFFD98A.toInt())
            look.setOnClickPendingIntent(row.first, opens(context, one?.optString(4) ?: "Home", 705 + n))
        }
    }

    private fun said(away: Int, hour: String): String = when {
        away == 0 -> hour.ifEmpty { "today" }
        away == 1 -> "tomorrow"
        away > 1 -> "in $away days"
        away == -1 -> "yesterday"
        else -> "${-away} days late"
    }

    // The sky behind everything has the colour of the time of day: a pink sunrise, turquoise, a red evening, a blue night.
    // It is painted here, because older phones can't cut the corners of a picture round by themselves.
    private fun sky(context: Context, wide: Int, high: Int): Bitmap {
        val now = Calendar.getInstance().get(Calendar.HOUR_OF_DAY)
        val (morning, day, evening, night) = SKIES
        val which = when (now) { in morning until day -> R.drawable.nfh_sky_morning; in day until evening -> R.drawable.nfh_sky_day; in evening until night -> R.drawable.nfh_sky_evening; else -> R.drawable.nfh_sky_night }
        val picture = BitmapFactory.decodeResource(context.resources, which, BitmapFactory.Options().apply { inScaled = false })
        val w = 640
        val h = max(80, min(1100, w * high / max(1, wide)))
        val out = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
        val zoom = max(w / picture.width.toFloat(), h / picture.height.toFloat())
        val paint = Paint(Paint.ANTI_ALIAS_FLAG or Paint.FILTER_BITMAP_FLAG)
        paint.shader = BitmapShader(picture, Shader.TileMode.CLAMP, Shader.TileMode.CLAMP).apply { setLocalMatrix(Matrix().apply { setScale(zoom, zoom) }) }
        val round = 26f * w / max(1, wide)
        Canvas(out).drawRoundRect(RectF(0f, 0f, w.toFloat(), h.toFloat()), round, round, paint)
        return out
    }

    // Once a day there are new rates. When the app wasn't opened, the widget asks for them itself.
    private fun newRates(context: Context) {
        val news = read(kept(context).getString("news", null)).optJSONObject("rates") ?: return
        val list = news.optJSONArray("list") ?: return
        val had = read(kept(context).getString("rates", null))
        val today = Calendar.getInstance(TimeZone.getTimeZone("UTC")).let { String.format(Locale.US, "%04d-%02d-%02d", it.get(Calendar.YEAR), it.get(Calendar.MONTH) + 1, it.get(Calendar.DAY_OF_MONTH)) }
        val asked = kept(context).getLong("asked", 0)
        if (list.length() == 0 || maxOf(news.optString("day"), had.optString("day")) >= today || abs(System.currentTimeMillis() - asked) < 2 * 3600 * 1000L) return
        kept(context).edit().putLong("asked", System.currentTimeMillis()).commit()
        val wait = goAsync()
        thread {
            try {
                for (address in listOf("https://latest.currency-api.pages.dev/v1/currencies/usd.json", "https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@latest/v1/currencies/usd.json")) {
                    val got = try { fetch(address) } catch (e: Exception) { null } ?: continue
                    val usd = got.optJSONObject("usd") ?: continue
                    val home = news.optString("own")
                    val one = usd.optDouble(home.lowercase(Locale.US), 0.0)
                    val newDay = got.optString("date")
                    if (one <= 0 || newDay.length != 10 || newDay <= maxOf(news.optString("day"), had.optString("day"))) break
                    val before = if (had.optString("day") > news.optString("day") && had.optString("own") == home) had.optJSONObject("list") else null
                    val fresh = JSONObject()
                    for (n in 0 until list.length()) {
                        val row = list.getJSONArray(n)
                        val other = usd.optDouble(row.getString(0).lowercase(Locale.US), 0.0)
                        if (other <= 0) continue
                        val was = before?.optJSONArray(row.getString(0))?.optDouble(0) ?: row.optDouble(2)
                        fresh.put(row.getString(0), JSONArray().put(one / other).put(if (was > 0) one / other / was - 1 else 0.0))
                    }
                    kept(context).edit().putString("rates", JSONObject().put("day", newDay).put("own", home).put("list", fresh).toString()).commit()
                    paintAll(context)
                    break
                }
            } catch (e: Exception) {
                // no internet: the ones from before stay, and it asks again later
            } finally {
                wait.finish()
            }
        }
    }

    private fun fetch(address: String): JSONObject {
        val line = URL(address).openConnection() as HttpURLConnection
        line.connectTimeout = 4000
        line.readTimeout = 4000
        line.setRequestProperty("User-Agent", "Linton Finance Hub")
        try {
            return JSONObject(line.inputStream.bufferedReader().readText())
        } finally {
            line.disconnect()
        }
    }

    // MainActivity.kt keeps the page until the app looks.
    private fun opens(context: Context, page: String, number: Int): PendingIntent? =
        context.packageManager.getLaunchIntentForPackage(context.packageName)?.let {
            PendingIntent.getActivity(context, number, it.putExtra(OPENS, page), PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        }

    private fun read(text: String?): JSONObject = try { JSONObject(text ?: "{}") } catch (e: Exception) { JSONObject() }

    private fun written(value: Double, step: Double): String = String.format(Locale.US, if (step < 1) "%,.2f" else "%,.0f", value)

    // the same as number() in rates.py
    private fun number(value: Double): String {
        val v = abs(value)
        if (v >= 1 || v == 0.0) return String.format(Locale.US, "%,.2f", value)
        return String.format(Locale.US, "%.${max(2, min(9, 1 - floor(log10(v)).toInt()))}f", value)
    }

    private fun day(away: Int): String {
        val d = Calendar.getInstance()
        d.add(Calendar.DATE, away)
        return String.format(Locale.US, "%04d-%02d-%02d", d.get(Calendar.YEAR), d.get(Calendar.MONTH) + 1, d.get(Calendar.DAY_OF_MONTH))
    }

    private fun daysTo(day: String): Int? {
        val p = day.split("-").mapNotNull { it.toIntOrNull() }
        if (p.size != 3) return null
        fun noon(y: Int, m: Int, d: Int) = Calendar.getInstance(TimeZone.getTimeZone("UTC")).apply { clear(); set(y, m, d, 12, 0) }.timeInMillis
        val now = Calendar.getInstance()
        return Math.round((noon(p[0], p[1] - 1, p[2]) - noon(now.get(Calendar.YEAR), now.get(Calendar.MONTH), now.get(Calendar.DAY_OF_MONTH))) / 86400000.0).toInt()
    }

    // today counts too; "until" is always in this month here
    private fun daysUntil(until: String): Int = max(1, (until.takeLast(2).toIntOrNull() ?: 31) - Calendar.getInstance().get(Calendar.DAY_OF_MONTH) + 1)

    private fun kept(context: Context) = context.getSharedPreferences("nfh_widget", Context.MODE_PRIVATE)

    private fun clock(context: Context) = context.getSystemService(Context.ALARM_SERVICE) as AlarmManager

    private fun newDay(context: Context): PendingIntent =
        PendingIntent.getBroadcast(context, 700, Intent(context, MoneyWidget::class.java).setAction(NEW_DAY), PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)

    companion object {
        const val OPENS = "nfh_opens"
        private const val NEWS = "nfh.WIDGET"
        private const val NEW_DAY = "nfh.NEW_DAY"
        private val SKIES = listOf(5, 10, 17, 20)  // the hours in which the morning, the day, the evening and the night begin
    }
}
