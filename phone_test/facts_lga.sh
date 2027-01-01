#!/bin/bash
# The states and local governments of Nigeria, from GeoNames (CC BY 4.0), made by the app's own script.
mkdir -p out; curl -sSL -o NG.zip https://download.geonames.org/export/dump/NG.zip; unzip -o -q NG.zip NG.txt; cat readme.txt 2>/dev/null | head -3
python3 build_tools/places/make_lgas.py NG.txt && sha256sum lgas.py && echo "BEGIN LGAS" && cat lgas.py && echo "END LGAS"
