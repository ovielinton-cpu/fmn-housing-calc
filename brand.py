"""The app's name, in one place: every text, picture and file takes it from here.

It is written in three more places, which can't look here:
  pyproject.toml ("product", the name under the icon), .github/workflows/personal-build.yml (the maker's own app) and
  build_tools/store (title.txt, description.txt, the pictures) with privacy.html.
The package com.linton.naira_finance_hub keeps its old name: Google Play knows the app by it, for good."""
import sys

APP_NAME = "Linton Finance Hub"
OLD_NAME = "Naira Finance Hub"         # until version 2.0.1
FILE_NAME = APP_NAME.replace(" ", "")  # at the beginning of the files that the app makes
HUB = "https://ovielinton-cpu.github.io/hub/"  # the app online, for iPhones: the same program inside a browser
ONLINE = sys.platform == "emscripten"          # is this that one? (see in_browser.py)
