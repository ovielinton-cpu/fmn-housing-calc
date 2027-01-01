#!/bin/bash
# The weather online, with the real service, in the engine of Apple's browser. hub in the name: the workflow then puts the site together.
mkdir -p out; exec > >(tee out/facts_weather_hub.txt) 2>&1; date
pip install -q playwright pillow 2>&1 | tail -1; playwright install --with-deps webkit 2>&1 | tail -1
python3 phone_test/hub_serve.py 8600 site & sleep 1
ONLY=weather ENGINE=webkit timeout 900 python3 phone_test/hub_web.py out http://localhost:8600/hub/ 2>&1 | grep -v "Deprecat\|page.add\|show_dialog\|page.update"; kill %1; date
