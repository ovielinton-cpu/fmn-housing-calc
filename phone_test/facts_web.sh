#!/bin/bash
# A member without the app: the real website with the real place.
mkdir -p out; exec > >(tee out/facts_web.txt) 2>&1; date
pip install -q playwright pillow 2>&1 | tail -1; google-chrome --version
timeout 300 python3 phone_test/web_real.py out; date
