#!/bin/bash
# Safari on a simulated iPhone. iphone.sh WHAT: page_26 (the group's web page with the real place), hub_26, hub_18 (the app online), look_26 (the same inside Safari)
mkdir -p out; exec > >(tee out/iphone_$1.txt) 2>&1; date; sw_vers | head -2; xcodebuild -version
sudo systemsetup -settimezone Africa/Lagos 2>&1 | tail -1; date
which xcodegen || brew install xcodegen 2>&1 | tail -1
what=${1%_*}; python3 phone_test/iphone_$what.py out ${1#*_}; date
