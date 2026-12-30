package {{ cookiecutter.org_name_2 }}.{{ cookiecutter.package_name }}

import android.content.Intent
import android.os.Bundle
import io.flutter.embedding.android.FlutterActivity

class MainActivity : FlutterActivity() {

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (savedInstanceState == null) reminderTapped(intent)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        reminderTapped(intent)
    }

    // A reminder says which page it is about. It is kept until the app looks (take_taps in phone_alarms.py). From the
    // list of open apps Android hands over the same intent once more: that is not a tap.
    private fun reminderTapped(intent: Intent?) {
        val page = intent?.getStringExtra(ReminderReceiver.OPENS) ?: return
        if (intent.flags and Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY != 0) return
        getSharedPreferences(ReminderReceiver.LIST, MODE_PRIVATE).edit().putString("opens", page).commit()
        intent.removeExtra(ReminderReceiver.OPENS)
    }

    override fun onDestroy() {
        super.onDestroy()
        // Android closed this screen but may keep the process alive. The next opening would then find
        // the old Python engine and stay blank until Force stop: end the process, so it starts clean.
        // (Turning the phone does not come here. When Android only rebuilds the screen, for example
        // after a new wallpaper, isChangingConfigurations is true and the app carries on by itself.)
        if (!isChangingConfigurations) {
            android.os.Process.killProcess(android.os.Process.myPid())
        }
    }
}
