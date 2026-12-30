package {{ cookiecutter.org_name_2 }}.{{ cookiecutter.package_name }}

import android.app.AlarmManager
import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.view.View
import android.widget.RemoteViews
import org.json.JSONObject
import java.util.Calendar
import java.util.Locale
import kotlin.math.floor
import kotlin.math.max

// The widget for the phone's own screen: what is safe to spend today, your streak, and a + that opens the window for
// a new entry. The app writes a note for it whenever something changes (phone_widget.py): how much is free, and until
// when. So the amount is right on a new day too, while the app is closed.
class MoneyWidget : AppWidgetProvider() {

    override fun onReceive(context: Context, intent: Intent) {
        try {
            if (intent.action in listOf(NEWS, NEW_DAY, Intent.ACTION_TIME_CHANGED, Intent.ACTION_TIMEZONE_CHANGED)) {
                intent.getStringExtra("news")?.let { kept(context).edit().putString("news", it).commit() }
                paintAll(context)
            } else {
                super.onReceive(context, intent)
            }
        } catch (e: Exception) {
            // A widget that can't be painted never disturbs the phone.
        }
    }

    override fun onUpdate(context: Context, manager: AppWidgetManager, ids: IntArray) = paintAll(context)

    override fun onAppWidgetOptionsChanged(context: Context, manager: AppWidgetManager, id: Int, options: Bundle?) = paintAll(context)

    override fun onDisabled(context: Context) = clock(context).cancel(newDay(context))

    private fun paintAll(context: Context) {
        val manager = AppWidgetManager.getInstance(context)
        val ids = manager.getAppWidgetIds(ComponentName(context, MoneyWidget::class.java))
        if (ids.isEmpty()) return
        for (id in ids) manager.updateAppWidget(id, paint(context, manager.getAppWidgetOptions(id)))
        // Once more just after midnight: a new day has another amount. (The phone needn't wake up for it.)
        val next = Calendar.getInstance()
        next.add(Calendar.DATE, 1)
        next.set(Calendar.HOUR_OF_DAY, 0)
        next.set(Calendar.MINUTE, 0)
        next.set(Calendar.SECOND, 20)
        clock(context).setWindow(AlarmManager.RTC, next.timeInMillis, 10 * 60 * 1000L, newDay(context))
    }

    private fun paint(context: Context, options: Bundle?): RemoteViews {
        val look = RemoteViews(context.packageName, R.layout.nfh_widget)
        val news = try { JSONObject(kept(context).getString("news", null) ?: "{}") } catch (e: Exception) { JSONObject() }
        val today = day(0)
        val front = news.optString("front")
        var title = "Safe to spend today"
        val amount: String
        if (!news.has("state")) {
            title = "Your money"
            amount = "Open the app"
        } else if (today > news.optString("until")) {
            title = "A new month"
            amount = "Write down your income"
        } else if (news.optString("state") == "none") {
            title = "Nothing written down yet"
            amount = "Tap +"
        } else if (news.optBoolean("hide")) {
            amount = "$front •••••"
        } else if (news.optString("state") == "over") {
            title = "Spent more than came in"
            amount = front + written(-news.optDouble("net", 0.0), 1.0)
        } else if (news.optDouble("free", 0.0) < 0) {
            title = "Your plans need"
            amount = front + written(-news.optDouble("free", 0.0), 1.0) + " more"
        } else {
            // the same sum as safe_to_spend() in finance_logic.py
            val days = daysUntil(news.optString("until"))
            var step = news.optDouble("step", 10.0)
            val each = max(news.optDouble("free", 0.0), 0.0) / days
            if (step == 1.0 && each < 10) step = 0.1
            amount = front + written(floor(each / step + 1e-9) * step, step)
        }
        look.setTextViewText(R.id.nfh_title, title)
        look.setTextViewText(R.id.nfh_amount, amount)

        val streak = news.optInt("streak", 0)
        val last = news.optString("last")
        look.setTextViewText(R.id.nfh_line, when {
            streak >= 2 && last == today -> "\uD83D\uDD25 $streak days in a row"
            last == today -> "\uD83D\uDD25 Today is written down"
            streak >= 2 && last == day(-1) -> "\uD83D\uDD25 $streak days in a row. And today?"
            streak == 1 && last == day(-1) -> "\uD83D\uDD25 Make it 2 days in a row"
            else -> "Start a new streak today"
        })
        val high = options?.getInt(AppWidgetManager.OPTION_APPWIDGET_MAX_HEIGHT, 0) ?: 0
        look.setViewVisibility(R.id.nfh_line, if (high in 1..71) View.GONE else View.VISIBLE)

        look.setOnClickPendingIntent(R.id.nfh_all, opens(context, "Home", 701))
        look.setOnClickPendingIntent(R.id.nfh_add, opens(context, "Add", 702))
        return look
    }

    // MainActivity.kt keeps the page until the app looks.
    private fun opens(context: Context, page: String, number: Int): PendingIntent? =
        context.packageManager.getLaunchIntentForPackage(context.packageName)?.let {
            PendingIntent.getActivity(context, number, it.putExtra(OPENS, page), PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        }

    private fun written(value: Double, step: Double): String = String.format(Locale.US, if (step < 1) "%,.2f" else "%,.0f", value)

    private fun day(away: Int): String {
        val d = Calendar.getInstance()
        d.add(Calendar.DATE, away)
        return String.format(Locale.US, "%04d-%02d-%02d", d.get(Calendar.YEAR), d.get(Calendar.MONTH) + 1, d.get(Calendar.DAY_OF_MONTH))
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
    }
}
