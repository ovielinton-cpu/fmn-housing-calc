"""Gets the Android project ready for a build. Both workflows run it on their own throw-away copy of the
code, so the files in the repository stay as they are.

    python build_tools/prepare.py play     FOLDER    the Google Play app
    python build_tools/prepare.py personal FOLDER    your own app: reads bank alerts, rings reminders
                                                     while it is closed, opens with a fingerprint

It fetches Flet's own Android project template (for the Flet version this build uses) into FOLDER and
adds our few files to it. "flet build ... --template FOLDER/build" then uses it. If Flet ever changes
its template, the build stops here with a clear message instead of making a broken app.
"""
import io
import os
import re
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE.parent
TEMPLATE = "https://github.com/flet-dev/flet/releases/download/v{0}/flet-build-template.zip"

LISTENER = """        <!-- Bank alerts: reads the notifications of other apps, once you allow it in the phone's settings.
             It runs in a process of its own, so it keeps working while the app is closed. -->
        <service
            android:name=".NotificationCaptureService"
            android:process=":capture"
            android:label="Transaction capture"
            android:permission="android.permission.BIND_NOTIFICATION_LISTENER_SERVICE"
            android:exported="false">
            <intent-filter>
                <action android:name="android.service.notification.NotificationListenerService" />
            </intent-filter>
        </service>
"""
GOES_BEFORE = "        <!-- Don't delete the meta-data below."

# "Open with Linton Finance Hub" for Excel, Word, PowerPoint, PDF and .csv files, and for the group files of an
# Ajo (.ajo): "application/octet-stream" is what WhatsApp says about a file it doesn't know (see OpenFileActivity.kt).
OFFICE = ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
          "application/vnd.openxmlformats-officedocument.presentationml.presentation", "text/csv", "text/comma-separated-values", "application/pdf",
          "application/octet-stream")
OPEN_WITH = """        <!-- "Open with": shows nothing, copies the file into the app's own folder and opens the app. -->
        <activity
            android:name=".OpenFileActivity"
            android:exported="true"
            android:excludeFromRecents="true"
            android:taskAffinity=""
            android:theme="@android:style/Theme.Translucent.NoTitleBar">
            <intent-filter>
                <action android:name="android.intent.action.VIEW" />
                <category android:name="android.intent.category.DEFAULT" />
""" + "".join(f'                <data android:scheme="content" android:mimeType="{m}" />\n' for m in OFFICE) + """            </intent-filter>
            <intent-filter>
                <action android:name="android.intent.action.SEND" />
                <category android:name="android.intent.category.DEFAULT" />
""" + "".join(f'                <data android:mimeType="{m}" />\n' for m in OFFICE) + """            </intent-filter>
            <!-- The link to a live Ajo group: from the page in the browser, and directly from WhatsApp (that needs
                 https://ovielinton-cpu.github.io/.well-known/assetlinks.json, which says that the page and the app belong together). -->
            <intent-filter>
                <action android:name="android.intent.action.VIEW" />
                <category android:name="android.intent.category.DEFAULT" />
                <category android:name="android.intent.category.BROWSABLE" />
                <data android:scheme="lintonhub" android:host="ajo" />
            </intent-filter>
            <intent-filter android:autoVerify="true">
                <action android:name="android.intent.action.VIEW" />
                <category android:name="android.intent.category.DEFAULT" />
                <category android:name="android.intent.category.BROWSABLE" />
                <data android:scheme="https" android:host="ovielinton-cpu.github.io" android:pathPrefix="/ajo" />
            </intent-filter>
        </activity>
"""

# The app may see whether WhatsApp is on the phone, so it can open it with a group file (hand_file_to in main.py).
WHATSAPP = """    <queries>
        <package android:name="com.whatsapp" />
        <package android:name="com.whatsapp.w4b" />
"""

# Phones with Android 8 or older: the app closed itself at the start, because the part of Flet that starts Python
# asks for the app's version in a way those phones don't know. Newer versions of Flet have this corrected; for the
# version used here it is done just before that part goes into the app.
OLD_PHONES = """
subprojects {
    if (name == "serious_python_android") {
        val starter = file("src/main/java/com/flet/serious_python_android/AndroidPlugin.java")
        val before = "long versionCode = info.getLongVersionCode();"
        val after = "long versionCode = android.os.Build.VERSION.SDK_INT >= 28 ? info.getLongVersionCode() : (long) info.versionCode;"
        starter.writeText(starter.readText().replace(before, after))
        check(after in starter.readText()) { "AndroidPlugin.java looks different: is OLD_PHONES in prepare.py still needed?" }
    }
}
"""

# Reminders while the app is closed (build_tools/reminders). The system wakes this part after a restart of the phone and after
# an update, because Android forgets the alarms then, and when alarms on the minute are allowed (only your own app asks for that).
REMINDERS = """        <!-- Reminders: shows them at their time, without starting the app. -->
        <receiver
            android:name=".ReminderReceiver"
            android:exported="false">
            <intent-filter>
                <action android:name="android.intent.action.BOOT_COMPLETED" />
                <action android:name="android.intent.action.MY_PACKAGE_REPLACED" />
                <action android:name="android.app.action.SCHEDULE_EXACT_ALARM_PERMISSION_STATE_CHANGED" />
            </intent-filter>
        </receiver>
"""

# The widget for the phone's own screen (build_tools/widget).
WIDGET = """        <!-- The widget: safe to spend today, the streak, and a + for a new entry. -->
        <receiver
            android:name=".MoneyWidget"
            android:label="Safe to spend"
            android:exported="false">
            <intent-filter>
                <action android:name="android.appwidget.action.APPWIDGET_UPDATE" />
            </intent-filter>
            <intent-filter>
                <action android:name="android.intent.action.TIME_SET" />
                <action android:name="android.intent.action.TIMEZONE_CHANGED" />
            </intent-filter>
            <meta-data
                android:name="android.appwidget.provider"
                android:resource="@xml/nfh_widget" />
        </receiver>
"""

# Live Ajo groups while the app is closed (build_tools/live/LiveWatch.kt). Only the phone itself can wake it.
LIVE_WATCH = """        <!-- Looks a few times a day whether something has happened in your live Ajo groups. -->
        <service
            android:name=".LiveWatch"
            android:permission="android.permission.BIND_JOB_SERVICE"
            android:exported="false" />
"""

# Photos of receipts (build_tools/photos): the phone's camera writes into one folder of the app, and into nothing else.
PHOTO_PLACE = """        <!-- Here the phone's camera puts the photo of a receipt, when you ask for one. -->
        <provider
            android:name=".PhotoPlace"
            android:authorities="${applicationId}.photos"
            android:exported="false"
            android:grantUriPermissions="true">
            <meta-data
                android:name="android.support.FILE_PROVIDER_PATHS"
                android:resource="@xml/nfh_photos" />
        </provider>
"""

# The phone's own backup into its owner's Google account: only the records (build_tools/copy).
OWN_COPY = """    <application
        android:allowBackup="true"
        android:backupAgent=".RecordsCopy"
        android:fullBackupOnly="true"
        android:fullBackupContent="@xml/nfh_copy_old"
        android:dataExtractionRules="@xml/nfh_copy"
"""

PERSONAL_ANDROID = """[tool.flet.android]
extract_packages = ["fpdf"]
"""
# READ_SMS: import bank alerts from the SMS inbox. SCHEDULE_EXACT_ALARM: reminders on the minute (the
# phone asks you first). Google Play is strict about both, so they are never in the Play build.
PERSONAL_PERMISSIONS = """[tool.flet.android.permission]
"android.permission.READ_SMS" = true
"android.permission.SCHEDULE_EXACT_ALARM" = true
"""


def swap(text, old, new, where):
    """Replaces exactly one place, or stops the build with a clear message."""
    if text.count(old) != 1:
        sys.exit(f"{where}: expected this once, found it {text.count(old)} times:\n{old}")
    return text.replace(old, new)


def read(path):
    return path.read_text(encoding="utf-8")


def packages(path):
    lines = (line.split("#")[0].strip() for line in read(path).splitlines())
    return [line for line in lines if line]


def get_template(version, folder):
    shutil.rmtree(folder, ignore_errors=True)
    with urllib.request.urlopen(TEMPLATE.format(version), timeout=120) as answer:
        zipfile.ZipFile(io.BytesIO(answer.read())).extractall(folder)
    project = folder / "build" / "{{cookiecutter.out_dir}}"
    main = project / "android" / "app" / "src" / "main"
    code = main / "kotlin" / "{{ cookiecutter.kotlin_dir }}"
    if not (code / "MainActivity.kt").exists():
        sys.exit(f"The template of Flet {version} looks different: no MainActivity.kt in {code}")
    print(f"Template of Flet {version}: {folder / 'build'}")
    return project, main, code


def open_with(main, code):
    """Other apps can hand Office files and Ajo groups to this one, and this one can hand a file to WhatsApp."""
    shutil.copy(HERE / "OpenFileActivity.kt", code / "OpenFileActivity.kt")
    manifest = main / "AndroidManifest.xml"
    text = swap(read(manifest), GOES_BEFORE, OPEN_WITH + GOES_BEFORE, "AndroidManifest.xml")
    # Only one screen of the app, ever. With the phone's file list or WhatsApp's page on top of ours, Android could
    # open a second one; Python runs only once, so that second screen stayed purple until the app was swiped away.
    text = swap(text, 'android:launchMode="singleTop"', 'android:launchMode="singleTask"', "AndroidManifest.xml")
    manifest.write_text(swap(text, "    <queries>\n", WHATSAPP, "AndroidManifest.xml"), encoding="utf-8")


def into_res(main, folder):
    """Pictures, sounds and layouts that belong to the Android side of the app."""
    for kind in folder.iterdir():
        (main / "res" / kind.name).mkdir(parents=True, exist_ok=True)
        for file in kind.iterdir():
            shutil.copy(file, main / "res" / kind.name / file.name)


def reminders(main, code):
    """Reminders come while the app is closed: with one short sound, or with a ring (the same file the app plays in Settings)."""
    shutil.copy(HERE / "reminders" / "ReminderReceiver.kt", code / "ReminderReceiver.kt")
    into_res(main, HERE / "reminders" / "res")
    shutil.copy(APP / "assets" / "reminder_ring.ogg", main / "res" / "raw" / "nfh_ring.ogg")
    manifest = main / "AndroidManifest.xml"
    manifest.write_text(swap(read(manifest), GOES_BEFORE, REMINDERS + GOES_BEFORE, "AndroidManifest.xml"), encoding="utf-8")


def widget(main, code):
    """The widget for the phone's own screen."""
    shutil.copy(HERE / "widget" / "MoneyWidget.kt", code / "MoneyWidget.kt")
    into_res(main, HERE / "widget" / "res")
    manifest = main / "AndroidManifest.xml"
    manifest.write_text(swap(read(manifest), GOES_BEFORE, WIDGET + GOES_BEFORE, "AndroidManifest.xml"), encoding="utf-8")


def own_copy(main, code):
    """At night the phone keeps a copy of the records in its owner's Google account."""
    shutil.copy(HERE / "copy" / "RecordsCopy.kt", code / "RecordsCopy.kt")
    for file in (HERE / "copy" / "res" / "xml").iterdir():
        shutil.copy(file, main / "res" / "xml" / file.name)
    manifest = main / "AndroidManifest.xml"
    text = read(manifest)
    if text.count("    <application") != 1 or "allowBackup" in text:
        sys.exit("AndroidManifest.xml: the template looks different at <application")
    manifest.write_text(re.sub(r"    <application(\n| ?)", lambda _m: OWN_COPY + ("" if _m.group(1) == "\n" else "        "), text, count=1), encoding="utf-8")


def live_watch(main, code):
    """Live Ajo groups: a notification when something concerns you, also while the app is closed."""
    shutil.copy(HERE / "live" / "LiveWatch.kt", code / "LiveWatch.kt")
    manifest = main / "AndroidManifest.xml"
    manifest.write_text(swap(read(manifest), GOES_BEFORE, LIVE_WATCH + GOES_BEFORE, "AndroidManifest.xml"), encoding="utf-8")


def photos(main, code):
    """Photos of receipts come from the phone's own camera app."""
    shutil.copy(HERE / "photos" / "PhotoPlace.kt", code / "PhotoPlace.kt")
    into_res(main, HERE / "photos" / "res")
    manifest = main / "AndroidManifest.xml"
    manifest.write_text(swap(read(manifest), GOES_BEFORE, PHOTO_PLACE + GOES_BEFORE, "AndroidManifest.xml"), encoding="utf-8")


def two_fingers(project, text):
    """An open file gets larger and smaller with two fingers (see zoom_view.dart)."""
    shutil.copy(HERE / "zoom_view.dart", project / "lib" / "zoom_view.dart")
    text = swap(text, "import 'package:flutter/foundation.dart';\n", "import 'package:flutter/foundation.dart';\nimport 'zoom_view.dart';\n", "main.dart")
    return swap(text, "  FletDeepLinkingBootstrap.install();\n", "  FletDeepLinkingBootstrap.install();\n  extensions.insert(0, ZoomExtension());\n", "main.dart")


def adverts_later(project, text):
    """The app opens first, the adverts get ready after it (adverts_later.dart), and one is asked for at a time (one_advert.dart)."""
    shutil.copy(HERE / "one_advert.dart", project / "lib" / "one_advert.dart")
    text = swap(text, "import 'package:flutter/foundation.dart';\n", "import 'package:flutter/foundation.dart';\nimport 'one_advert.dart';\n", "main.dart")
    text = swap(text, "  for (var ext in extensions) {\n    ext.ensureInitialized();\n  }\n",
                "  for (var ext in extensions) {\n    if (ext is! flet_ads.Extension) ext.ensureInitialized();\n  }\n"
                "  extensions.insert(0, AdvertsLater());\n", "main.dart")
    return text + read(HERE / "adverts_later.dart")


def play(folder):
    version = re.search(r'"flet==([\d.]+)"', read(APP / "pyproject.toml")).group(1)
    project, main, code = get_template(version, folder)
    shutil.copy(HERE / "play" / "MainActivity.kt", code / "MainActivity.kt")
    open_with(main, code)
    reminders(main, code)
    widget(main, code)
    live_watch(main, code)
    photos(main, code)
    own_copy(main, code)
    gradle = project / "android" / "build.gradle.kts"
    gradle.write_text(read(gradle) + OLD_PHONES, encoding="utf-8")
    # The purple opening screen (Flet 1.1 has a setting for it: [tool.flet.boot_screen.flet]).
    path = project / "lib" / "main.dart"
    text = read(path)
    text = swap(text, "List<FletExtension> extensions = [\n", "List<FletExtension> extensions = [\nFirstPageWatcher(),\n", "main.dart")
    text, n = re.subn(r"return FletApp\((.*?)\);", lambda m: f"return WithOpeningScreen(child: FletApp({m.group(1)}));", text, count=2, flags=re.S)
    if n != 1:
        sys.exit(f"main.dart: expected one 'return FletApp(...)', found {n}")
    text, n = re.subn(r"class BlankScreen extends StatelessWidget \{.*?\n\}\n", "", text, count=1, flags=re.S)
    if n != 1:
        sys.exit("main.dart: no BlankScreen in the template")
    text = swap(text, "import 'package:flutter/foundation.dart';\n", "import 'package:flutter/foundation.dart';\nimport 'package:audioplayers/audioplayers.dart' show AudioContextConfig, AudioContextConfigFocus;\nimport 'package:flet_audio/src/audio.dart' show AudioService;\n", "main.dart")
    text = swap(text, "List<FletExtension> extensions = [\n", "List<FletExtension> extensions = [\nSoundsTogether(),\n", "main.dart")
    text = two_fingers(project, adverts_later(project, text))
    path.write_text(text + read(HERE / "play" / "opening_screen.dart").replace("@APP_NAME@", app_name()) + read(HERE / "play" / "sounds_together.dart"), encoding="utf-8")
    print("Added: the opening screen, adverts after the app, zoom with two fingers, music under other sounds, \"Open with\" for Office files and Ajo groups, a clean start after Android closes the app, the start on Android 8 and older, and reminders while it is closed")


def app_name():
    """The app's name is written in brand.py; the name under the icon and the one in the store must be the same."""
    name = re.search(r'^APP_NAME = "([^"]+)"', read(APP / "brand.py"), re.M).group(1)
    icon = re.search(r'^product = "([^"]+)"', read(APP / "pyproject.toml"), re.M).group(1)
    store = (HERE / "store" / "title.txt").read_text(encoding="utf-8").strip() if (HERE / "store" / "title.txt").exists() else name
    if icon != name or not store.startswith(name):
        sys.exit(f"brand.py says {name!r}, pyproject.toml says {icon!r}, the store's title is {store!r}")
    return name


def personal(folder):
    mine = HERE / "personal"
    wanted = packages(mine / "requirements.txt")
    version = next(p.split("==")[1] for p in wanted if p.startswith("flet=="))
    project, main, code = get_template(version, folder)
    for name in ("MainActivity.kt", "NotificationCaptureService.kt"):
        shutil.copy(mine / name, code / name)
    open_with(main, code)
    reminders(main, code)
    widget(main, code)
    live_watch(main, code)
    photos(main, code)
    own_copy(main, code)
    path = project / "lib" / "main.dart"
    text = swap(read(path), "import 'flet_generated.dart';\n", "import 'flet_generated.dart';\nimport 'package:flet_ads/flet_ads.dart' as flet_ads;\n", "main.dart")
    path.write_text(two_fingers(project, adverts_later(project, text)), encoding="utf-8")
    # Taps are handed to Python by a helper, so the screen never waits for it (see courier.dart).
    path = project / "lib" / "native_runtime.dart"
    text = swap(read(path), "import 'dart:io';\n", "import 'dart:ffi' show AllocatorAlloc, Uint8, Uint8Pointer;\nimport 'dart:io';\nimport 'dart:isolate';\n", "native_runtime.dart")
    text = swap(text, "import 'package:flet/flet.dart';\n", "import 'package:ffi/ffi.dart' show malloc;\nimport 'package:flet/flet.dart';\n", "native_runtime.dart")
    text = swap(text, "    if (_pending.isEmpty && _bridge.send(packet)) return;\n    _pending.add(packet);\n    _retryTimer ??= _retryPending();\n  }\n",
                "    if (!_Courier.to(_bridge.port, _sendOldWay).take(packet)) _sendOldWay(packet);\n  }\n\n"
                "  void _sendOldWay(Uint8List packet) {\n    if (_pending.isEmpty && _bridge.send(packet)) return;\n    _pending.add(packet);\n"
                "    _retryTimer ??= _retryPending();\n  }\n", "native_runtime.dart")
    path.write_text(text + read(mine / "courier.dart"), encoding="utf-8")
    manifest = main / "AndroidManifest.xml"
    manifest.write_text(swap(read(manifest), GOES_BEFORE, LISTENER + GOES_BEFORE, "AndroidManifest.xml"), encoding="utf-8")
    # Newer Flet leaves more room around the phone icon, so it needs its own picture.
    shutil.copy(mine / "icon_android.png", APP / "assets" / "icon_android.png")
    # Settings shows which build it is.
    path = APP / "main.py"
    path.write_text(swap(read(path), 'BUILD = ""', f'BUILD = "{os.environ.get("GITHUB_RUN_NUMBER", "")}"', "main.py"), encoding="utf-8")
    # The newer packages, in place of the ones for Google Play.
    path = APP / "pyproject.toml"
    text = read(path)
    block = "dependencies = [\n" + "".join(f'  "{p}",\n' for p in wanted) + "]\n"
    text, n = re.subn(r'^dependencies = \[\n  "flet==[^\]]*\]\n', lambda _m: block, text, count=1, flags=re.M)
    if n != 1:
        sys.exit("pyproject.toml: could not find the list of packages")
    text = swap(text, "[tool.flet.android]\n", PERSONAL_ANDROID, "pyproject.toml")
    text = swap(text, "[tool.flet.android.permission]\n", PERSONAL_PERMISSIONS, "pyproject.toml")
    path.write_text(text, encoding="utf-8")
    print("Added: the bank-alert listener, a helper that hands taps to Python, zoom with two fingers, \"Open with\" for Office files and Ajo groups, reminders while it is closed, and adverts after the app. Packages:", ", ".join(wanted))


if __name__ == "__main__":
    kinds = {"play": play, "personal": personal}
    if len(sys.argv) != 3 or sys.argv[1] not in kinds:
        sys.exit(__doc__)
    named = [re.search(p, read(APP / f), re.M).group(1) for p, f in ((r'^version = "([^"]+)"', "pyproject.toml"), (r'^RELEASE = "([^"]+)"', "main.py"))]
    if named[0] != named[1]:
        sys.exit(f"pyproject.toml says version {named[0]}, main.py says {named[1]}")
    app_name()
    kinds[sys.argv[1]](Path(sys.argv[2]).resolve())
