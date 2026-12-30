"""Sends the app, its texts and its pictures to Google Play.

    python play_publish.py look                   what is on Google Play now, and is Google still reviewing? Changes nothing
    python play_publish.py check AAB              puts everything into a trial, lets Google check it, and throws the trial away
    python play_publish.py send  AAB [--share 0.2]   the same, and sends it to Google for review.
                                                  --share: the part of the phones that get it first (0.2 is one in five)
    ... --only-listing                            the texts and pictures without a new app

The texts and pictures are in build_tools/store/ (see there). The key is a token that lasts one hour: the workflow
publish.yml gets it from Google each time, so there is no password anywhere (see google_play_setup.sh).
"""
import argparse
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

APP = "com.linton.naira_finance_hub"
STORE = Path(__file__).resolve().parent / "store"
SITE = "https://androidpublisher.googleapis.com"
PICTURES = {"phone": "phoneScreenshots", "tablet7": "sevenInchScreenshots", "tablet10": "tenInchScreenshots"}
LIMITS = {"title": 30, "shortDescription": 80, "fullDescription": 4000, "news": 500}


class Refused(Exception):
    pass


def ask(method, path, body=None, mime="application/json", upload=False, tries=4):
    url = f"{SITE}{'/upload' if upload else ''}/androidpublisher/v3/applications/{APP}/{path}"
    data = json.dumps(body).encode() if mime == "application/json" and body is not None else body
    for turn in range(tries):
        r = urllib.request.Request(url, data=data, method=method, headers={"Authorization": f"Bearer {os.environ['PLAY_TOKEN']}", "Content-Type": mime})
        try:
            with urllib.request.urlopen(r, timeout=900) as answer:
                text = answer.read()
                return json.loads(text) if text.strip() else {}
        except urllib.error.HTTPError as ex:
            said = ex.read().decode("utf-8", "replace")
            if ex.code in (429, 500, 502, 503, 504) and turn < tries - 1:
                time.sleep(5 * 2 ** turn)
                continue
            try:
                said = json.loads(said)["error"]["message"]
            except Exception:
                pass
            raise Refused(f"{ex.code} {method} {path.split('?')[0]}: {said[:1500]}") from None
        except OSError:
            if turn == tries - 1:
                raise
            time.sleep(5 * 2 ** turn)


def text_of(name):
    f = STORE / name
    return f.read_text(encoding="utf-8").strip() if f.exists() else ""


def texts():
    """What is in the folder, checked against Google's limits before anything is sent."""
    out = {"title": text_of("title.txt"), "shortDescription": text_of("short_description.txt"), "fullDescription": text_of("description.txt"), "news": text_of("whats_new.txt")}
    for k, v in out.items():
        count = len(v.encode("utf-16-le")) // 2  # Google counts an emoji as two letters
        if count > LIMITS[k]:
            sys.exit(f"{k} is too long: {count} letters, Google allows {LIMITS[k]}")
    return out


def pictures():
    """{Google's name for the kind: [files in the right order]}"""
    out = {kind: sorted(p for p in (STORE / folder).glob("*") if p.suffix in (".jpg", ".png")) for folder, kind in PICTURES.items() if (STORE / folder).is_dir()}
    for name in ("feature.jpg", "feature.png"):
        if (STORE / name).exists():
            out["featureGraphic"] = [STORE / name]
    if (STORE / "icon.png").exists():  # the sign in the store, 512 x 512
        out["icon"] = [STORE / "icon.png"]
    for kind, files in out.items():
        if len(files) > 8 or kind == "phoneScreenshots" and len(files) < 2:
            sys.exit(f"{kind}: {len(files)} pictures (Google wants 2 to 8)")
    return {k: v for k, v in out.items() if v}


def look(edit, everything=False):
    details = ask("GET", f"edits/{edit}/details")  # (it also holds an e-mail address: never print it, this log is public)
    language = details.get("defaultLanguage", "en-GB")
    print("main language:", language, "| website (AdMob looks for app-ads.txt there):", details.get("contactWebsite") or "NONE")
    for one in ask("GET", f"edits/{edit}/listings").get("listings", []):
        print(f"\n[{one['language']}] {one.get('title')}\n  short: {one.get('shortDescription')}\n  long: {len(one.get('fullDescription', ''))} letters: {one.get('fullDescription', '')[:160]!r}")
        if everything:
            print("---- the long text ----\n" + one.get("fullDescription", "") + "\n---- end ----")
        for kind in ("icon", "featureGraphic", *PICTURES.values(), "tvScreenshots", "wearScreenshots"):
            have = ask("GET", f"edits/{edit}/listings/{one['language']}/{kind}").get("images", [])
            if have:
                print(f"  {kind}: {len(have)}", *([i.get("url") for i in have] if everything else []))
    for track in ask("GET", f"edits/{edit}/tracks").get("tracks", []):
        for r in track.get("releases", []):
            notes = {n["language"]: len(n.get("text", "")) for n in r.get("releaseNotes", [])}
            print(f"track {track['track']}: {r.get('name')} {r.get('versionCodes')} {r.get('status')} {r.get('userFraction', '')} notes {notes}")
    if everything:
        try:
            where = ask("GET", f"edits/{edit}/countryAvailability/production")
            codes = sorted(c.get("countryCode", "") for c in where.get("countries", []))
            print(f"countries: {len(codes)}, all others too: {where.get('restOfWorld', False)}:", " ".join(codes))
        except Refused as ex:
            print("countries unknown:", ex)
    return language


STATES = {"IN_REVIEW": "Google is reviewing it", "PUBLISHED": "LIVE, everybody can get it", "DRAFT": "a draft, not sent",
          "NOT_SENT_FOR_REVIEW": "not sent yet: Play Console, Publishing overview, Send for review",
          "APPROVED_NOT_PUBLISHED": "approved, one tap is left: Play Console, Publishing overview, Publish",
          "NOT_APPROVED": "Google did not approve it: the reason is in the Play Console and in an e-mail"}


def review():
    """Is it still with Google, or can people get it already?"""
    try:
        for r in ask("GET", "tracks/production/releases").get("releases", []):
            state = r.get("releaseLifecycleState", "").replace("RELEASE_LIFECYCLE_STATE_", "")
            print(f"STATE of {r.get('releaseName')} {[a.get('versionCode') for a in r.get('activeArtifacts', [])]}: {STATES.get(state, state or 'unknown')}")
    except Refused as ex:
        print("STATE unknown:", ex)


def put_listing(edit, language, words):
    now = next((x for x in ask("GET", f"edits/{edit}/listings").get("listings", []) if x["language"] == language), {})
    new = {"language": language, **{k: words[k] or now.get(k, "") for k in ("title", "shortDescription", "fullDescription")}}
    if now.get("video"):
        new["video"] = now["video"]
    if any(new[k] != now.get(k) for k in ("title", "shortDescription", "fullDescription")):
        ask("PUT", f"edits/{edit}/listings/{language}", new)
        print("texts: changed", [k for k in ("title", "shortDescription", "fullDescription") if new[k] != now.get(k)])
    for kind, files in pictures().items():
        there = [i.get("sha256") for i in ask("GET", f"edits/{edit}/listings/{language}/{kind}").get("images", [])]
        if there == [hashlib.sha256(f.read_bytes()).hexdigest() for f in files]:
            print(f"{kind}: the same {len(files)} are there already")
            continue
        ask("DELETE", f"edits/{edit}/listings/{language}/{kind}")
        for f in files:
            ask("POST", f"edits/{edit}/listings/{language}/{kind}?uploadType=media", f.read_bytes(), "image/png" if f.suffix == ".png" else "image/jpeg", upload=True)
        print(f"{kind}: {len(there)} old out, {len(files)} new in")


def put_app(edit, language, aab, share, words):
    size = os.path.getsize(aab)
    code = ask("POST", f"edits/{edit}/bundles?uploadType=media", Path(aab).read_bytes(), "application/octet-stream", upload=True)["versionCode"]
    print(f"app: {size / 1e6:.0f} MB, version code {code}")
    release = {"versionCodes": [str(code)], "status": "completed"}
    if share and share < 1:
        release.update(status="inProgress", userFraction=share)
    if words["news"]:
        release["releaseNotes"] = [{"language": language, "text": words["news"]}]
    ask("PUT", f"edits/{edit}/tracks/production", {"track": "production", "releases": [release]})
    print("release:", {k: v for k, v in release.items() if k != "releaseNotes"})


def main():
    a = argparse.ArgumentParser()
    a.add_argument("what", choices=["look", "check", "send"])
    a.add_argument("aab", nargs="?")
    a.add_argument("--share", type=float, default=0)
    a.add_argument("--only-listing", action="store_true")
    a = a.parse_args()
    if a.what != "look" and not a.aab and not a.only_listing:
        sys.exit("Which app? Give the .aab file, or say --only-listing.")
    if not 0 <= a.share <= 1:
        sys.exit("--share is a part of one: 0.2 is one phone in five")
    words = texts()
    if a.what == "look":
        review()
    edit = ask("POST", "edits", {})["id"]
    try:
        language = look(edit, a.what == "look")
        if a.what == "look":
            return
        print()
        put_listing(edit, language, words)
        if a.aab:
            put_app(edit, language, a.aab, a.share, words)
        ask("POST", f"edits/{edit}:validate")
        print("Google has checked it: all fine")
        if a.what == "check":
            return
        try:
            ask("POST", f"edits/{edit}:commit")
            print("SENT: Google reviews it now")
        except Refused as ex:
            if "changesNotSentForReview" not in str(ex):
                raise
            ask("POST", f"edits/{edit}:commit?changesNotSentForReview=true")
            print("SAVED. One tap is left: Play Console, Publishing overview, Send for review")
        edit = None
        review()
    finally:
        if edit:
            try:
                ask("DELETE", f"edits/{edit}")
                print("(the trial is thrown away, nothing has changed)")
            except Exception:
                pass


if __name__ == "__main__":
    try:
        main()
    except Refused as ex:
        sys.exit(f"Google said no: {ex}")
