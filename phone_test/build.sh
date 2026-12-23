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
  case $APP in
    old)  pip install -q flet==0.83.0 flet-ads==0.83.0 flet-audio==0.83.0 fpdf2
          flet build apk --yes --verbose --arch x86_64 --template https://github.com/ovielinton-cpu/flet-android-template --template-ref main \
            --bundle-id com.linton.naira_finance_hub.personal --product "Naira Hub (Personal)" --build-number 56 "${SIGN[@]}" ;;
    oldplay) pip install -q flet==0.83.0 flet-ads==0.83.0 flet-audio==0.83.0 fpdf2
          flet build apk --yes --verbose --arch x86_64 --build-number 20 "${SIGN[@]}" ;;
    new|newarm)
          pip install -q -r build_tools/personal/requirements.txt && python build_tools/prepare.py personal "$RUNNER_TEMP/template" && cat pyproject.toml
          ARCH="x86_64"; [ $APP = newarm ] && ARCH="arm64-v8a armeabi-v7a"
          flet build apk --yes --verbose --arch $ARCH --template "$RUNNER_TEMP/template/build" \
            --bundle-id com.linton.naira_finance_hub.personal --product "Naira Hub (Personal)" --build-number 57 "${SIGN[@]}" ;;
    play) pip install -q flet==0.83.0 flet-ads==0.83.0 flet-audio==0.83.0 fpdf2
          python build_tools/prepare.py play "$RUNNER_TEMP/template"
          flet build apk --yes --verbose --arch x86_64 --template "$RUNNER_TEMP/template/build" --build-number 21 "${SIGN[@]}" ;;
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
