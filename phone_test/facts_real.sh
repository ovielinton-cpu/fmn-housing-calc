#!/bin/bash
# The real place of live Ajo: the same tests, how fast it is, and the website.
mkdir -p out; exec > >(tee out/facts_real.txt) 2>&1; date
U=https://linton-live-default-rtdb.europe-west1.firebasedatabase.app/
CODE=phone_test/live python3 phone_test/live/test_place.py "$U"; echo "exit $?"
echo "--- one answer"; curl -s -D - -o /dev/null "${U}a/xxxxxxxxxxxxxxxxxxxxxx/v.json"; curl -s -w "handshake %{time_appconnect} s, whole %{time_total} s, %{size_header} + %{size_download} bytes\n" -o /dev/null "${U}a/xxxxxxxxxxxxxxxxxxxxxx/v.json"
echo "--- a browser asks before it writes"; curl -s -D - -o /dev/null -X OPTIONS -H 'Origin: https://ovielinton-cpu.github.io' -H 'Access-Control-Request-Method: PUT' "${U}m/xxxxxxxxxxxxxxxxxxxxxx/yyyyyyyyyyyy.json?print=silent" | head -12
echo "--- the website"; for p in .well-known/assetlinks.json ajo/ ajo/ajo.js ajo/img/p0.webp app-ads.txt; do curl -s -o /tmp/x -w "$p: %{http_code} %{content_type} %{size_download}\n" "https://ovielinton-cpu.github.io/$p"; done; curl -s https://ovielinton-cpu.github.io/.well-known/assetlinks.json | head -12
echo "--- Google's own check of the links"; for a in com.linton.naira_finance_hub com.linton.naira_finance_hub.personal; do curl -s "https://digitalassetlinks.googleapis.com/v1/statements:list?source.web.site=https://ovielinton-cpu.github.io&relation=delegate_permission/common.handle_all_urls" | grep -c "$a"; done
date
