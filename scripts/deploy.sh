#!/usr/bin/env bash
# Deploy the current commit to the live Function App, and undo it if it does not work.
#
#   scripts/deploy.sh
#
# The same script runs on a laptop and in GitHub Actions. What it does, in order:
#
#   1. Refuses to start unless the commit is reviewed code: a clean checkout whose
#      commit is on origin/main.
#   2. Builds the package (scripts/build.sh).
#   3. Remembers the address of the package the app runs now. That is the way back.
#   4. Uploads the new package beside the old one, under a name that carries the commit
#      (deploy/token-issuer-<commit>.zip). The running package is never overwritten.
#   5. Points the app at the new package and restarts it.
#   6. Checks every registered app and tier against the live service (scripts/verify.py).
#   7. If any check fails: points the app back at the remembered package, restarts,
#      checks again, and exits with an error.
#
# Needs: az signed in to OCHA-PROD with Website Contributor on the app, plus uv, zip,
# unzip and git. It reads the app's storage connection from the app's own
# settings; nothing secret is printed or written inside the repository.
#
# Never deploy this app with `az functionapp deployment source config-zip`: on
# 2026-09-25 (az 2.77.0) it stored a file path in place of the package and every page
# that uses the service lost its data for an hour.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
need az uv zip unzip git
cd "$REPO_ROOT"

say "checks before touching anything"
require_subscription
[ -z "$(git status --porcelain)" ] \
  || fail "the checkout has uncommitted or untracked files. Deploy only what is committed."
git fetch --quiet origin main
git merge-base --is-ancestor HEAD origin/main \
  || fail "this commit is not on origin/main. Only merged, reviewed code is deployed."
sha="$(git rev-parse --short=12 HEAD)"
[ "$(git rev-parse HEAD)" = "$(git rev-parse origin/main)" ] \
  || say "note: deploying $sha, which is older than the tip of origin/main"
name="token-issuer-$sha.zip"

say "build"
zip_path="$(scripts/build.sh)"
local_bytes="$(wc -c <"$zip_path" | tr -d ' ')"

say "read the app's storage connection and the package it runs now"
load_storage_connection
previous_url="$(current_package_url)"
# The same test point_app_at applies. If the address the app holds now would be refused
# there, this script could switch but not go back, so it must not start.
is_package_address "$previous_url" \
  || fail "the app's $PACKAGE_SETTING (${#previous_url} characters) is not the address of a zip in
the '$PACKAGE_CONTAINER' container with a storage token, so this script could not put it back
if the new package failed. Nothing was uploaded or changed. Look at the app's settings
by hand before deploying."
previous_name="$(package_name_of "$previous_url")"
# Keep the way back in a private file outside the repository, in case this script is
# interrupted after the switch.
state_dir="${RUNNER_TEMP:-${XDG_STATE_HOME:-$HOME/.local/state}/ds-token-issuer}"
mkdir -p "$state_dir"; chmod 700 "$state_dir"
rollback_file="$state_dir/previous-package-$(date -u +%Y%m%dT%H%M%SZ).rollback"
( umask 077; printf '%s\n' "$previous_url" >"$rollback_file" )
say "now running: $previous_name (address saved in $rollback_file)"

if [ "$previous_name" = "$name" ]; then
  say "the app already runs $name; checking it and changing nothing"
  uv run --frozen python scripts/verify.py --wait 120
  exit 0
fi

say "upload $name"
az storage container create --name "$PACKAGE_CONTAINER" -o none
az storage blob upload --container-name "$PACKAGE_CONTAINER" --name "$name" \
  --file "$zip_path" --overwrite -o none
remote_bytes="$(az storage blob show --container-name "$PACKAGE_CONTAINER" --name "$name" \
  --query properties.contentLength -o tsv)"
[ "$remote_bytes" = "$local_bytes" ] \
  || fail "uploaded $remote_bytes bytes but the package is $local_bytes. The app was not changed."
new_url="$(package_url_for "$name")"

say "switch the app to $name and restart"
# From here until the checks pass, ANY way out of this script (a failed command, a
# failed check, Ctrl-C) first puts the app back on the package it ran before.
switched=1
go_back() {
  [ "$switched" = 1 ] || return 0
  switched=0
  printf '\n==> GOING BACK to %s\n' "$previous_name" >&2
  # In a subshell, so that a failure here comes back to this function instead of ending
  # the script with no word on what state the app is in.
  if ! ( point_app_at "$previous_url" ); then
    printf '\n==> COULD NOT GO BACK. The app may still be on %s, which did not pass its checks.\n' "$name" >&2
    printf '    Put it back by hand now:\n\n        scripts/rollback.sh --to %s\n\n' "$previous_name" >&2
    printf '    The address it ran before is also saved in %s\n' "$rollback_file" >&2
    return 0
  fi
  uv run --frozen python scripts/verify.py --wait 300 >&2 || true
  printf '==> The app is back on %s. Its checks are printed above. A check that says\n' "$previous_name" >&2
  printf '    NOT DEPLOYED is expected for an app the older package does not know.\n' >&2
}
trap go_back EXIT
trap 'exit 130' INT TERM
point_app_at "$new_url"

# Known limit: these checks cannot tell which package answered. Straight after a
# restart an instance of the old package may still answer, so a deploy that changes no
# allow-list entry can pass on the old code for a moment. The checks still prove the
# service works; a version address that closes this gap is proposed separately.
say "check every registered app against the live service (waits up to 5 minutes)"
uv run --frozen python scripts/verify.py --wait 300 \
  || fail "the new package did not pass its checks; putting the app back on $previous_name"

switched=0
trap - EXIT INT TERM
say "deployed $name. To go back: scripts/rollback.sh --to $previous_name"
