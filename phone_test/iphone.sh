#!/bin/bash
# Safari on a simulated iPhone. iphone.sh WHAT: page_26 (the group's web page with the real place), hub_26, hub_18 (the app online)
mkdir -p out; exec > >(tee out/iphone_$1.txt) 2>&1; date; sw_vers | head -2; xcodebuild -version | head -1
brew tap cameroncooke/axe 2>&1 | tail -1; brew trust cameroncooke/axe 2>/dev/null; brew install axe 2>&1 | tail -3; which axe
what=${1%_*}; python3 phone_test/iphone_$what.py out ${1#*_}; date
