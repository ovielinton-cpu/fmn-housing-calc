package {{ cookiecutter.org_name_2 }}.{{ cookiecutter.package_name }}

import io.flutter.embedding.android.FlutterActivity

class MainActivity : FlutterActivity() {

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
