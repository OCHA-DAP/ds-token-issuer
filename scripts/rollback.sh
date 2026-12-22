#!/usr/bin/env bash
# Put the live Function App back on a package that is already in storage.
#
#   scripts/rollback.sh --list                 # packages in storage, newest first
#   scripts/rollback.sh --to token-issuer-<commit>.zip
#
# Every deploy leaves its package in storage under the commit it was built from, so
# going back needs no build: this points the app at the older file and restarts it.
# Afterwards it runs the same checks as a deploy. The checks compare the live service
# with the allow-list in THIS checkout, so after going back to an older package, an app
# registered since then is reported as "NOT DEPLOYED". That is expected.
#
# Needs: az signed in to OCHA-PROD with Website Contributor on the app.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
need az uv
cd "$REPO_ROOT"

usage() { sed -n '2,7p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 2; }
[ $# -ge 1 ] || usage

require_subscription
load_storage_connection

case "$1" in
  --list)
    now="$(package_name_of "$(current_package_url)")"
    say "the app runs: $now"
    az storage blob list --container-name "$PACKAGE_CONTAINER" \
      --query "sort_by([], &properties.lastModified) | reverse(@) | [].{package:name, uploaded:properties.lastModified, bytes:properties.contentLength}" \
      -o table
    ;;
  --to)
    [ $# -eq 2 ] || usage
    target="$2"
    exists="$(az storage blob exists --container-name "$PACKAGE_CONTAINER" --name "$target" \
      --query exists -o tsv)"
    [ "$exists" = "true" ] || fail "there is no package named $target in storage. Try --list."
    bytes="$(az storage blob show --container-name "$PACKAGE_CONTAINER" --name "$target" \
      --query properties.contentLength -o tsv)"
    [ "$bytes" -gt 1000000 ] || fail "$target is only $bytes bytes, too small to be a package"
    now="$(package_name_of "$(current_package_url)")"
    say "the app runs $now; switching to $target"
    # On its own line: a failure inside "$(...)" used as an argument would not stop
    # the script, and an empty address would reach the app.
    target_url="$(package_url_for "$target")"
    point_app_at "$target_url"
    uv run --frozen python scripts/verify.py --wait 300 --allow-no-version \
      || fail "checks did not all pass after switching to $target (see above; apps registered
after that package was built are expected to show NOT DEPLOYED)"
    ;;
  *) usage ;;
esac
