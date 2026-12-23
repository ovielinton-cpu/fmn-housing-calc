package {{ cookiecutter.org_name_2 }}.{{ cookiecutter.package_name }}

import android.content.ComponentName
import android.content.pm.PackageManager
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import android.service.notification.NotificationListenerService
import io.flutter.embedding.android.FlutterFragmentActivity
import kotlin.concurrent.thread

// (FlutterFragmentActivity, not FlutterActivity: the fingerprint window needs it.)
class MainActivity : FlutterFragmentActivity() {

    private fun listenerComponent() = ComponentName(applicationContext, NotificationCaptureService::class.java)

    // True only when "Notification access" is switched ON for this app.
    private fun hasNotificationAccess(): Boolean {
        val enabled = Settings.Secure.getString(contentResolver, "enabled_notification_listeners") ?: return false
        return enabled.contains(packageName)
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // Phones like Honor/Huawei quietly disconnect the bank-alert listener. Switching the
        // listener component off and on again forces Android to reconnect it - the same as
        // turning Notification access OFF/ON by hand, but done for you every time the app opens.
        // It keeps the whole phone busy for a moment, so it waits until the app is open.
        Handler(Looper.getMainLooper()).postDelayed({
            thread { if (hasNotificationAccess()) restartListener() }
        }, 4000)
    }

    private fun restartListener() {
        val pm = applicationContext.packageManager
        try {
            pm.setComponentEnabledSetting(listenerComponent(),
                PackageManager.COMPONENT_ENABLED_STATE_DISABLED, PackageManager.DONT_KILL_APP)
        } catch (e: Exception) { }
        try {
            pm.setComponentEnabledSetting(listenerComponent(),
                PackageManager.COMPONENT_ENABLED_STATE_ENABLED, PackageManager.DONT_KILL_APP)
        } catch (e: Exception) { }
    }

    override fun onResume() {
        super.onResume()
        // Every time you come back to the app, also ask Android to reconnect the listener. In the
        // background and a moment later: the phone is busy bringing the screen back just then.
        Handler(Looper.getMainLooper()).postDelayed({
            thread {
                try {
                    if (hasNotificationAccess()) NotificationListenerService.requestRebind(listenerComponent())
                } catch (e: Exception) { }
            }
        }, 2500)
    }

    override fun onDestroy() {
        super.onDestroy()
        // Android closed the screen but may keep the process alive: end it, so the next opening is a clean
        // start. (Turning the phone on its side does not come here.)
        if (!isChangingConfigurations) {
            android.os.Process.killProcess(android.os.Process.myPid())
        }
    }
}
