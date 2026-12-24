#!/usr/bin/env bash
# Shared settings and helpers for the scripts in this folder. Sourced, never run.

# Where the service lives. These are names, not secrets.
export SUBSCRIPTION_ID="${SUBSCRIPTION_ID:-3767353a-61dc-440a-b098-a362318edbe0}" # OCHA-PROD
export RG="${RG:-IMB-CHD-DataScience-EastUS2}"
export APP="${APP:-chd-ds-token-issuer}"
export ISSUER_URL="${ISSUER_URL:-https://$APP.azurewebsites.net/api/token}"
export PACKAGE_CONTAINER="deploy"    # in the app's own storage account, chd0tokenissuer
export PACKAGE_SETTING="WEBSITE_RUN_FROM_PACKAGE"

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export REPO_ROOT

say() { printf '==> %s\n' "$*"; }
fail() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

need() {
  local tool
  for tool in "$@"; do
    command -v "$tool" >/dev/null 2>&1 || fail "'$tool' is not installed; this script needs it"
  done
}

# Stop unless az is signed in to the subscription that holds the app. People on this
# team have more than one Azure login, and the wrong one fails later with a misleading
# "resource group not found".
require_subscription() {
  local current
  current="$(az account show --query id -o tsv 2>/dev/null)" \
    || fail "az is not signed in. Run: az login"
  [ "$current" = "$SUBSCRIPTION_ID" ] || fail "az is on subscription $current, not OCHA-PROD.
Run: az account set --subscription $SUBSCRIPTION_ID"
}

# Put the app's own storage connection string in the environment, where the az storage
# commands read it. It is never printed and never passed on a command line.
load_storage_connection() {
  local conn
  conn="$(az functionapp config appsettings list -g "$RG" -n "$APP" \
    --query "[?name=='AzureWebJobsStorage'].value | [0]" -o tsv)" \
    || fail "could not read the app's settings. Your account needs Website Contributor on $APP."
  if [ -z "$conn" ] || [ "$conn" = "None" ]; then
    fail "the app has no AzureWebJobsStorage setting; cannot reach its package storage"
  fi
  export AZURE_STORAGE_CONNECTION_STRING="$conn"
}

# The address of the package the app runs now, with its storage token. Secret: keep it
# in a variable or a private file, never print it.
current_package_url() {
  az functionapp config appsettings list -g "$RG" -n "$APP" \
    --query "[?name=='$PACKAGE_SETTING'].value | [0]" -o tsv
}

# "https://acct.blob.core.windows.net/deploy/name.zip?sig=..." -> "name.zip"
package_name_of() {
  local url="${1%%\?*}"
  printf '%s\n' "${url##*/}"
}

# True for the address of a zip in the package container that carries a storage token.
# This is the one test of "an address the app can be pointed at". deploy.sh applies it
# to the address the app holds BEFORE switching, because that address is the way back:
# if this test and the one in point_app_at differed, a deploy could switch and then be
# refused when it tried to go back.
is_package_address() {
  case "$1" in
    https://*.blob.core.windows.net/"$PACKAGE_CONTAINER"/*.zip\?*sig=*) return 0 ;;
    *) return 1 ;;
  esac
}

# Point the app at a package address and restart it. Reads the setting back afterwards:
# on 2026-09-25 an az command stored an 80-byte file path here and every page lost its
# data for an hour, so a wrong value must stop the script, not be discovered by users.
#
# Every step is checked by name, not left to "set -e": this also runs while a deploy is
# going back, inside a test, where bash does not stop on a failed command.
point_app_at() {
  local url="$1" expect_name stored
  # An empty or half-built address would be stored faithfully, pass the read-back
  # below, and restart the app with no code.
  is_package_address "$url" || fail "refusing to point the app at something that is not a \
package address (got ${#url} characters). This step changed nothing."
  expect_name="$(package_name_of "$url")"
  az functionapp config appsettings set -g "$RG" -n "$APP" \
    --settings "$PACKAGE_SETTING=$url" -o none \
    || fail "could not set the app's $PACKAGE_SETTING to $expect_name. The app was NOT restarted."
  stored="$(current_package_url)" \
    || fail "could not read the app's $PACKAGE_SETTING back after setting it to $expect_name. \
The app was NOT restarted."
  [ "$stored" = "$url" ] || fail "the app's $PACKAGE_SETTING does not hold the address just set \
(expected package $expect_name, found $(package_name_of "$stored")). The app was NOT restarted."
  az functionapp restart -g "$RG" -n "$APP" -o none \
    || fail "the app's $PACKAGE_SETTING now holds $expect_name but the restart failed, so the \
app may still run the package it ran before. Run: az functionapp restart -g $RG -n $APP"
}

# A read-only address for a package in storage, valid for about five years so the app
# can restart at any time. The token is read-only and reaches this one file.
package_url_for() {
  local name="$1" expiry
  # uv's Python, not "python3": on a machine with pyenv, python3 can be a shim that
  # fails when the pinned version is not installed.
  expiry="$(uv run --frozen python -c 'import datetime as d; print((d.datetime.now(d.UTC)+d.timedelta(days=1825)).strftime("%Y-%m-%dT%H:%MZ"))')" \
    || fail "could not work out an expiry date for the package address"
  [ -n "$expiry" ] || fail "could not work out an expiry date for the package address"
  az storage blob generate-sas --container-name "$PACKAGE_CONTAINER" --name "$name" \
    --permissions r --expiry "$expiry" --https-only --full-uri -o tsv
}
