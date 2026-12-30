package com.linton.mini

import android.app.Activity
import android.graphics.Color
import android.os.Bundle
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.ScrollView

// Shows the widget in the sizes that come as "sizes": "360x290,360x90".
class Look : Activity() {
    override fun onCreate(s: Bundle?) {
        super.onCreate(s)
        intent.getStringExtra("news")?.let { getSharedPreferences("nfh_widget", MODE_PRIVATE).edit().clear().putString("news", it).commit() }
        val k = resources.displayMetrics.density
        val all = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setBackgroundColor(Color.parseColor("#B9A58F")); setPadding((8 * k).toInt(), (34 * k).toInt(), 0, 60) }
        for (size in (intent.getStringExtra("sizes") ?: "360x290").split(",")) {
            val (w, h) = size.split("x").map { it.toInt() }
            val box = FrameLayout(this)
            val preview = intent.getStringExtra("news") == null
            val look = if (preview) android.widget.RemoteViews(packageName, R.layout.nfh_widget_preview) else MoneyWidget().paint(this, w, h)
            box.addView(look.apply(this, box))
            all.addView(box, LinearLayout.LayoutParams((w * k).toInt(), (h * k).toInt()).apply { bottomMargin = (9 * k).toInt() })
        }
        setContentView(ScrollView(this).apply { addView(all) })
    }
}
