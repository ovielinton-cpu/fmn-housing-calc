#!/bin/bash
# Safari on a simulated iPhone. iphone.sh WHAT: page (the group's web page with the real place)
mkdir -p out; exec > >(tee out/iphone_$1.txt) 2>&1; date; sw_vers; xcodebuild -version
pip install -q selenium pillow 2>&1 | tail -1; sudo safaridriver --enable; python3 phone_test/iphone_$1.py out; date
