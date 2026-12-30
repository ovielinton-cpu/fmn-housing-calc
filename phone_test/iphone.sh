#!/bin/bash
# Safari on a simulated iPhone. iphone.sh WHAT: page (the group's web page with the real place), hub_26, hub_18 (the app online)
mkdir -p out; exec > >(tee out/iphone_$1.txt) 2>&1; date; sw_vers | head -2; xcodebuild -version | head -1
pip install -q selenium pillow 2>&1 | tail -1
case $1 in
  page*) sudo safaridriver --enable; python3 phone_test/iphone_page.py out;;
  hub*) brew tap cameroncooke/axe 2>&1 | tail -1; brew trust cameroncooke/axe 2>/dev/null; brew install axe 2>&1 | tail -3; which axe; python3 phone_test/iphone_hub.py out ${1#hub_};;
esac; date
