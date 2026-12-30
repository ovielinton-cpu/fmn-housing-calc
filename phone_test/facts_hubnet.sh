#!/bin/bash
# The app online on the real website: what the server says about the files, and a new user in the engine of Apple's browser.
mkdir -p out; exec > >(tee out/facts_hubnet.txt) 2>&1; date
U=https://ovielinton-cpu.github.io/hub
for f in "" files.json hub.js sw.js main.dart.js main.dart.js.gz canvaskit/canvaskit.wasm canvaskit/canvaskit.wasm.gz pyodide/pyodide.mjs pyodide/pyodide.asm.mjs pyodide/pyodide.asm.wasm pyodide/python_stdlib.zip app.tar.gz more.tar.gz draw_music.m4a night_sky.jpg draw_galaxy.webp manifest.json; do
  curl -s -o /dev/null -D /tmp/h -H "Accept-Encoding: gzip, deflate, br" -w "%{http_code} %{size_download} bytes %{time_total}s " "$U/$f?now=$RANDOM"; echo "$f | $(grep -i "^content-type\|^content-encoding\|^cache-control\|^date" /tmp/h | tr -d '\r' | tr '\n' ' ')"
done
for u in https://latest.currency-api.pages.dev/v1/currencies/usd.json https://open.er-api.com/v6/latest/USD "https://fonts.gstatic.com/s/notocoloremoji/v32/Yq6P-KqIXTD0t4D9z1ESnKM3-HpFabsE4tq3luCC7p-aXxcn.0.woff2"; do echo "$u: $(curl -s -o /dev/null -D - -H 'Origin: https://ovielinton-cpu.github.io' "$u" | grep -i "^HTTP\|access-control" | tr -d '\r' | tr '\n' ' ')"; done
pip install -q playwright pillow 2>&1 | tail -1; playwright install --with-deps webkit 2>&1 | tail -1
ENGINE=webkit timeout 900 python3 phone_test/hub_web.py out $U/ 2>&1 | grep -v "Deprecat\|page.add\|show_dialog\|page.update"; date
