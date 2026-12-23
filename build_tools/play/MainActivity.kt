package {{ cookiecutter.org_name_2 }}.{{ cookiecutter.package_name }}

import android.content.Intent
import android.os.Bundle
import android.os.Process
import io.flutter.embedding.android.FlutterActivity

// This version of Flet can start its Python engine only once per process. A second screen in the same
// process stays blank until Force stop, so every new screen gets a process of its own here.
class MainActivity : FlutterActivity() {

    companion object {
        private var opened = false
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        if (opened) {
            // Android built the screen anew inside the running app (it does that after a new wallpaper
            // or another way of navigating, for example): start the app again from the beginning.
            // Turning the phone on its side does not come here.
            startActivity(Intent.makeRestartActivityTask(componentName))
            Process.killProcess(Process.myPid())
        }
        opened = true
        super.onCreate(savedInstanceState)
    }

    override fun onDestroy() {
        super.onDestroy()
        // Android closed the screen but may keep the process alive: end it, so the next opening is clean.
        if (!isChangingConfigurations) {
            Process.killProcess(Process.myPid())
        }
    }
}
