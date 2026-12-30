"""The fingerprint of the certificate with which Google Play signs the app. It is public (every phone sees it), and
.well-known/assetlinks.json on the website needs it, so that a tap on the link of a live Ajo group opens the app."""
import json
import os
import urllib.error
import urllib.request

PACKAGE = "com.linton.naira_finance_hub"
for code in range(30, 18, -1):
    try:
        with urllib.request.urlopen(urllib.request.Request(f"https://androidpublisher.googleapis.com/androidpublisher/v3/applications/{PACKAGE}/generatedApks/{code}",
                                                           headers={"Authorization": "Bearer " + os.environ["GOOGLE_TOKEN"]}), timeout=60) as answer:
            got = json.loads(answer.read())
    except urllib.error.HTTPError as ex:
        print("version", code, ex.code, ex.read().decode("utf-8", "replace")[:160].replace("\n", " "))
        continue
    for one in got.get("generatedApks", []):
        print("version", code, "signed by Google Play:", one.get("certificateSha256Hash"))
    if got.get("generatedApks"):
        break
