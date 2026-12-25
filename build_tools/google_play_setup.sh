#!/usr/bin/env bash
# Once only: lets this project send updates of Naira Finance Hub to Google Play, without a password or a key file.
#
# Run it in Google Cloud Shell (https://shell.cloud.google.com), signed in with your own Google account:
#   curl -sL https://raw.githubusercontent.com/ovielinton-cpu/fmn-housing-calc/main/build_tools/google_play_setup.sh | bash
#
# What it makes: a small Google Cloud project (free, no bank card), a robot address in it, and a rule that only
# the workflows on the main branch of this one repository may act as that robot. The robot can do nothing until
# you invite its address in the Play Console, and there you choose what it may do. Remove it there at any time.
set -euo pipefail
REPOSITORY=1305771448   # ovielinton-cpu/fmn-housing-calc (the number stays the same if the name changes)
OWNER=306780311
POOL=github
PROVIDER=naira-hub

step() { printf '\n\033[1;35m%s\033[0m\n' "$*"; }
again() {  # Google needs a moment to know what was made a second ago
  for try in 1 2 3 4 5 6 7 8; do "$@" > /tmp/answer.txt 2>&1 && return 0; sleep 6; done
  cat /tmp/answer.txt; return 1
}
export CLOUDSDK_CORE_DISABLE_PROMPTS=1

step "1 of 5  A project of its own"
PROJECT=$(gcloud projects list --filter="projectId:naira-hub-release*" --format="value(projectId)" --limit=1 2>/dev/null || true)
if [ -z "$PROJECT" ]; then
  PROJECT="naira-hub-release-$(( RANDOM % 9000 + 1000 ))$(( RANDOM % 90 + 10 ))"
  if ! gcloud projects create "$PROJECT" --name="Naira Hub release"; then
    echo
    echo "Google wants you to accept its terms first: open https://console.cloud.google.com once,"
    echo "tick the box, press Agree, and then run this again."
    exit 1
  fi
fi
again gcloud projects describe "$PROJECT"
gcloud config set project "$PROJECT" 2>/dev/null
NUMBER=$(gcloud projects describe "$PROJECT" --format="value(projectNumber)")

step "2 of 5  Switch on the Google Play door (about a minute)"
again gcloud services enable androidpublisher.googleapis.com iam.googleapis.com iamcredentials.googleapis.com sts.googleapis.com cloudresourcemanager.googleapis.com --project="$PROJECT"

step "3 of 5  The robot"
ROBOT="play-release@$PROJECT.iam.gserviceaccount.com"
gcloud iam service-accounts describe "$ROBOT" --project="$PROJECT" > /dev/null 2>&1 ||
  again gcloud iam service-accounts create play-release --display-name="Sends updates to Google Play" --project="$PROJECT"

step "4 of 5  Only this repository may use it"
gcloud iam workload-identity-pools describe "$POOL" --location=global --project="$PROJECT" > /dev/null 2>&1 ||
  again gcloud iam workload-identity-pools create "$POOL" --location=global --display-name="GitHub" --project="$PROJECT"
gcloud iam workload-identity-pools providers describe "$PROVIDER" --location=global --workload-identity-pool="$POOL" --project="$PROJECT" > /dev/null 2>&1 ||
  again gcloud iam workload-identity-pools providers create-oidc "$PROVIDER" --location=global --workload-identity-pool="$POOL" --project="$PROJECT" \
    --issuer-uri="https://token.actions.githubusercontent.com" \
    --attribute-mapping="google.subject=assertion.sub,attribute.repository_id=assertion.repository_id" \
    --attribute-condition="assertion.repository_id == '$REPOSITORY' && assertion.repository_owner_id == '$OWNER' && assertion.ref == 'refs/heads/main'"

step "5 of 5  Join the two"
again gcloud iam service-accounts add-iam-policy-binding "$ROBOT" --project="$PROJECT" --role=roles/iam.workloadIdentityUser \
  --member="principalSet://iam.googleapis.com/projects/$NUMBER/locations/global/workloadIdentityPools/$POOL/attribute.repository_id/$REPOSITORY"

printf '\n\033[1;32m%s\033[0m\n\n' "DONE. Two things are left:"
echo "A) In the Play Console: Users and permissions, Invite new users, and this address:"
echo
printf '     \033[1;33m%s\033[0m\n\n' "$ROBOT"
echo "B) Send this line to Claude (it is not a secret):"
echo
printf '     \033[1;33m%s\033[0m\n\n' "NAIRA $NUMBER $PROJECT"
