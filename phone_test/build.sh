#!/bin/bash
# build.sh old|new|play : builds one app for the emulator, signed with the test key
set -o pipefail
APP=$1; ROOT=$PWD; mkdir -p out; KEY=$ROOT/tests/phone_test/test.jks
SIGN=(--android-signing-key-store "$KEY" --android-signing-key-alias test --android-signing-key-store-password testtest --android-signing-key-password testtest)
export FLET_CLI_NO_RICH_OUTPUT=1
cd code || exit 1
{
  date
  python "$ROOT/tests/phone_test/marks.py" main.py
  [ -f storm_page.py ] && cat "$ROOT/tests/phone_test/stormwatch.py" >> storm_page.py
  if [ $APP = play ] && [ -f live_ajo.py ]; then sed -i 's#^PLACE = .*#PLACE = "http://10.0.2.2:8790/"  \# the stand-in on the test computer#' live_ajo.py; fi; grep -n "^PLACE" live_ajo.py
  if [ $APP = fixedlist ]; then
    python - <<'L'
s = open("main.py", encoding="utf-8").read()
a = s.index('            page_area.content = ft.Column([ft.Container(PAGES[page_now["name"]][1], padding=page_padding())], scroll=ft.ScrollMode.AUTO'); b = s.index("\n\n", a)
s = s[:a] + '            page_area.content = ft.ListView([ft.Container(PAGES[page_now["name"]][1], padding=page_padding())], expand=True, padding=0, spacing=0)' + s[b:]
open("main.py", "w", encoding="utf-8").write(s)
L
  fi
  case $APP in
    old)  # the personal app he has now (build 65)
          pip install -q -r build_tools/personal/requirements.txt && python build_tools/prepare.py personal "$RUNNER_TEMP/template"
          python "$ROOT/tests/phone_test/frames.py" "$RUNNER_TEMP/template/build/{{cookiecutter.out_dir}}/lib/main.dart"
          flet build apk --yes --verbose --arch x86_64 --template "$RUNNER_TEMP/template/build" \
            --bundle-id com.linton.naira_finance_hub.personal --product "Naira Hub (Personal)" --build-number 56 "${SIGN[@]}" ;;
    oldplay) pip install -q flet==0.83.0 flet-ads==0.83.0 flet-audio==0.83.0 fpdf2
          flet build apk --yes --verbose --arch x86_64 --build-number 20 "${SIGN[@]}" ;;
    new|newarm|fixed|fixedlist)
          pip install -q -r build_tools/personal/requirements.txt && python build_tools/prepare.py personal "$RUNNER_TEMP/template" && cat pyproject.toml
          python "$ROOT/tests/phone_test/frames.py" "$RUNNER_TEMP/template/build/{{cookiecutter.out_dir}}/lib/main.dart"
          ARCH="x86_64"; [ $APP = newarm ] && ARCH="arm64-v8a armeabi-v7a"
          flet build apk --yes --verbose --arch $ARCH --template "$RUNNER_TEMP/template/build" \
            --bundle-id com.linton.naira_finance_hub.personal --product "Linton Hub (Personal)" --build-number 57 "${SIGN[@]}" ;;
    play|fixedplay) pip install -q flet==0.83.0 flet-ads==0.83.0 flet-audio==0.83.0 fpdf2
          python build_tools/prepare.py play "$RUNNER_TEMP/template"
          python "$ROOT/tests/phone_test/frames.py" "$RUNNER_TEMP/template/build/{{cookiecutter.out_dir}}/lib/main.dart"
          sed -i 's#android:backupAgent=".RecordsCopy"#android:usesCleartextTraffic="true" android:backupAgent=".RecordsCopy"#' "$RUNNER_TEMP/template/build/{{cookiecutter.out_dir}}/android/app/src/main/AndroidManifest.xml"  # (the stand-in speaks http)
          for try in 1 2 3; do flet build apk --yes --verbose --arch x86_64 --template "$RUNNER_TEMP/template/build" --build-number 21 "${SIGN[@]}"; ls build/apk/*.apk && break; echo "AGAIN after try $try"; sleep 20; done ;;
    mini) mkdir -p build/apk && bash "$ROOT/tests/phone_test/mini/build.sh" "$PWD" "$PWD/build/apk" ;;
    aab)  # exactly the steps of release-aab.yml, with the throw-away key
          pip install -q flet==0.83.0 flet-ads==0.83.0 flet-audio==0.83.0 fpdf2
          python build_tools/prepare.py play "$RUNNER_TEMP/template"
          flet build aab --yes --verbose --template "$RUNNER_TEMP/template/build" --build-number 22 "${SIGN[@]}"; echo "exit code $?"
          ls -la build/aab; jarsigner -verify build/aab/*.aab | head -3
          python - <<'Q'
import glob, zipfile, io
z = zipfile.ZipFile(glob.glob("build/aab/*.aab")[0]); n = z.namelist()
print(len(n), "files;", sorted({x.split("/")[2] for x in n if x.startswith("base/lib/")}))
for x in n:
    if x.endswith("app.zip"):
        i = zipfile.ZipFile(io.BytesIO(z.read(x))).namelist(); print(x, len(i), "files; keys:", [k for k in i if k.endswith(".jks")], "; .git:", sum(k.startswith(".git/") for k in i))
Q
          ;;
  esac
  echo "exit code $?"; date
  ls -la build/apk
  python - <<'P'
import glob, io, zipfile
for a in glob.glob("build/apk/*.apk"):
    z = zipfile.ZipFile(a); print(a, len(z.namelist()), "files")
    for i in sorted(z.infolist(), key=lambda i: -i.file_size)[:12]: print("  ", i.file_size, i.filename)
    for n in z.namelist():
        if n.endswith("app.zip"):
            inner = zipfile.ZipFile(io.BytesIO(z.read(n))); names = inner.namelist()
            print(n, "holds", len(names), "files:", [x for x in names if x.count("/") <= 1][:80])
            print("   keys inside:", [x for x in names if x.endswith(".jks")], "| .git files:", sum(x.startswith(".git/") for x in names))
P
} > "$ROOT/out/build-$APP.log" 2>&1
tail -c 3000 "$ROOT/out/build-$APP.log"
