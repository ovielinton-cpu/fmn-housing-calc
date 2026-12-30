#!/bin/bash
# A member with an iPhone, first look: the real website with the real place, in the engine of Apple's browser.
mkdir -p out; exec > >(tee out/facts_webkit.txt) 2>&1; date
pip install -q playwright pillow 2>&1 | tail -1; playwright install --with-deps webkit 2>&1 | tail -2
ENGINE=webkit timeout 400 python3 phone_test/web_real.py out; date
