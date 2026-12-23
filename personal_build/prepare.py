"""Gets everything ready for the personal build: the app that reads bank alerts, rings reminders while
it is closed and opens with a fingerprint. The workflow "Personal Build" runs it on its own throw-away
copy of the code, so the files in the repository (and the Google Play build) stay as they are.

    python personal_build/prepare.py FOLDER_FOR_THE_TEMPLATE

1. Fetches Flet's own Android project template, for the Flet version in requirements.txt, and adds the
   bank-alert listener to it. (No copy of the whole template to look after.)
2. Points pyproject.toml at the newer packages, and adds the permissions only this build needs.
"""
import io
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
LISTENER_GOES_BEFORE = "        <!-- Don't delete the meta-data below."

ANDROID_SETTINGS = """[tool.flet.android]
res_dir = "personal_build/android_res"
extract_packages = ["fpdf"]
"""
# READ_SMS: import bank alerts from the SMS inbox. SCHEDULE_EXACT_ALARM: reminders on the minute (the
# phone asks you first). Google Play is strict about both, so they are never in the Play build.
PERMISSIONS = """[tool.flet.android.permission]
"android.permission.READ_SMS" = true
"android.permission.SCHEDULE_EXACT_ALARM" = true
"""


def swap(text, old, new, where):
    """Replaces exactly one place, or stops the build with a clear message."""
    if text.count(old) != 1:
        sys.exit(f"{where}: expected this once, found it {text.count(old)} times:\n{old}")
    return text.replace(old, new)


def packages():
    lines = (line.split("#")[0].strip() for line in (HERE / "requirements.txt").read_text().splitlines())
    return [line for line in lines if line]


def get_template(folder):
    version = next(p.split("==")[1] for p in packages() if p.startswith("flet=="))
    shutil.rmtree(folder, ignore_errors=True)
    with urllib.request.urlopen(TEMPLATE.format(version), timeout=120) as answer:
        zipfile.ZipFile(io.BytesIO(answer.read())).extractall(folder)
    main = folder / "build" / "{{cookiecutter.out_dir}}" / "android" / "app" / "src" / "main"
    code = main / "kotlin" / "{{ cookiecutter.kotlin_dir }}"
    if not (code / "MainActivity.kt").exists():
        sys.exit(f"The template of Flet {version} looks different: no MainActivity.kt in {code}")
    for name in ("MainActivity.kt", "NotificationCaptureService.kt"):
        shutil.copy(HERE / name, code / name)
    manifest = main / "AndroidManifest.xml"
    manifest.write_text(swap(manifest.read_text(encoding="utf-8"), LISTENER_GOES_BEFORE, LISTENER + LISTENER_GOES_BEFORE, "AndroidManifest.xml"),
                        encoding="utf-8")
    print(f"Template of Flet {version} with the bank-alert listener: {folder / 'build'}")


def point_pyproject():
    path = APP / "pyproject.toml"
    text = path.read_text(encoding="utf-8")
    wanted = "dependencies = [\n" + "".join(f'  "{p}",\n' for p in packages()) + "]\n"
    text, n = re.subn(r'^dependencies = \[\n  "flet==[^\]]*\]\n', lambda _m: wanted, text, count=1, flags=re.M)
    if n != 1:
        sys.exit("pyproject.toml: could not find the list of packages")
    text = swap(text, "[tool.flet.android]\n", ANDROID_SETTINGS, "pyproject.toml")
    text = swap(text, "[tool.flet.android.permission]\n", PERMISSIONS, "pyproject.toml")
    path.write_text(text, encoding="utf-8")
    print("pyproject.toml now asks for:", ", ".join(packages()))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    get_template(Path(sys.argv[1]).resolve())
    point_pyproject()
