#!/bin/bash
# The widget alone in a tiny app: built in a minute, to look at it on the emulator.
set -e -o pipefail
HERE=$(cd "$(dirname "$0")" && pwd); CODE=$1; OUT=$2; W=$(mktemp -d); cd "$W"
SDK=${ANDROID_HOME:-/usr/local/lib/android/sdk}; BT=$(ls -d $SDK/build-tools/3* | sort -V | tail -1); JAR=$(ls -d $SDK/platforms/android-3?/android.jar | sort -V | tail -1); echo "$BT $JAR"
which kotlinc || (curl -s https://get.sdkman.io | bash && . ~/.sdkman/bin/sdkman-init.sh && sdk install kotlin && ln -s ~/.sdkman/candidates/kotlin/current/bin/kotlinc /usr/local/bin/kotlinc) || true
mkdir -p gen classes; $BT/aapt2 compile --dir "$CODE/build_tools/widget/res" -o res.zip
$BT/aapt2 link -o base.apk -I "$JAR" --manifest "$HERE/AndroidManifest.xml" --java gen --min-sdk-version 24 --target-sdk-version 35 --auto-add-overlay res.zip
sed 's/^package {{.*/package com.linton.mini/' "$CODE/build_tools/widget/MoneyWidget.kt" > MoneyWidget.kt; cp "$HERE/Look.kt" .
javac -d classes -classpath "$JAR" $(find gen -name '*.java')
kotlinc MoneyWidget.kt Look.kt -classpath "$JAR:classes" -d classes -jvm-target 1.8 -no-reflect 2>&1 | grep -v "^warning: unable to find kotlin-" || true
K=$(dirname "$(dirname "$(readlink -f "$(which kotlinc)")")"); STD=$(find "$K" /usr/share /usr/local -name "kotlin-stdlib.jar" 2>/dev/null | head -1 || true); echo "$K $STD"; ls classes/com/linton/mini | head -30
$BT/d8 --min-api 24 --lib "$JAR" --output . $(find classes -name '*.class') "$STD"
cp base.apk mini.apk; zip -q -j mini.apk classes*.dex; $BT/zipalign -f 4 mini.apk aligned.apk
$BT/apksigner sign --ks "$HERE/../test.jks" --ks-key-alias test --ks-pass pass:testtest --key-pass pass:testtest --out "$OUT/mini.apk" aligned.apk
ls -la "$OUT"
