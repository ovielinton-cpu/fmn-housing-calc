#!/bin/bash
# zoom.sh FLUTTER FLET: does the two-finger zoom work with this Flutter and this Flet?
mkdir -p out; O="$PWD/out/zoom_$2.txt"; HERE="$PWD"
{
git clone -q --depth 1 -b $1 https://github.com/flutter/flutter.git $HOME/flutter
export PATH="$HOME/flutter/bin:$PATH"
flutter --version 2>&1 | tail -4
flutter create --project-name zoomtest --platforms=linux /tmp/zt 2>&1 | tail -3; cd /tmp/zt || exit 1
flutter pub add flet:$2 2>&1 | tail -2
cp "$HERE/build_tools/zoom_view.dart" lib/zoom_view.dart
rm -f test/*; cp "$HERE"/phone_test/zoom_test/*.dart test/
echo "== analyze"; flutter analyze lib/zoom_view.dart 2>&1 | tail -30
echo "== test"; flutter test --no-pub 2>&1 | tail -150
} > "$O" 2>&1
tail -60 "$O"
