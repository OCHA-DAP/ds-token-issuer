#!/usr/bin/env bash
# Start a built package in Microsoft's own Functions runtime and call it.
#
#   scripts/host_check.sh dist/token-issuer-<commit>.zip
#
# This is the check that the package would start on Azure: the runtime has to find the
# function inside the zip, load every library, and answer. It runs in CI on Linux, the
# platform Azure uses. Three calls are made:
#   - an unregistered app must get 400 (the function loaded and the gate works);
#   - a registered app must get 503 "mint_failed" (the Azure libraries loaded and ran
#     as far as asking for an identity, which a test container does not have).
#   - /api/version must name the commit the package was built from.
# A real token cannot be made here; scripts/verify.py checks that after a deploy.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
need docker unzip curl uv
# uv's Python, not "python3": on a machine with pyenv, python3 can be a shim that
# fails when the pinned version is not installed. --project, because this script
# does not change into the repository.
py() { uv run --frozen --project "$REPO_ROOT" python "$@"; }

zip_path="${1:?usage: scripts/host_check.sh <package.zip>}"
[ -f "$zip_path" ] || fail "no such file: $zip_path"
IMAGE="mcr.microsoft.com/azure-functions/python:4-python3.11"
PORT="${PORT:-7071}"

work="$(mktemp -d)"; name="issuer-host-check-$$"
cleanup() { docker rm -f "$name" >/dev/null 2>&1 || true; rm -rf "$work"; }
trap cleanup EXIT
unzip -q "$zip_path" -d "$work/wwwroot"

say "start the Functions runtime with the package"
docker run -d --name "$name" --platform linux/amd64 -p "127.0.0.1:$PORT:80" \
  -v "$work/wwwroot:/home/site/wwwroot:ro" \
  -e AzureWebJobsScriptRoot=/home/site/wwwroot \
  -e FUNCTIONS_WORKER_RUNTIME=python \
  -e AzureWebJobsFeatureFlags=EnableWorkerIndexing \
  -e AzureFunctionsJobHost__Logging__Console__IsEnabled=true \
  "$IMAGE" >/dev/null

base="http://127.0.0.1:$PORT/api/token"
status=000
for _ in $(seq 1 60); do
  status="$(curl -s -o /dev/null -m 10 -w '%{http_code}' "$base?app=not-a-registered-app" || true)"
  [ "$status" = "400" ] && break
  running="$(docker inspect -f '{{.State.Running}}' "$name" 2>/dev/null || true)"
  if [ "$running" != "true" ]; then
    docker logs "$name" 2>&1 | tail -40 >&2
    fail "the runtime stopped while starting"
  fi
  sleep 5
done
if [ "$status" != "400" ]; then
  docker logs "$name" 2>&1 | tail -60 >&2
  fail "an unregistered app got $status, not 400: the runtime did not load the function"
fi
say "unregistered app -> 400"

body="$(curl -s -m 120 -w '\n%{http_code}' "$base")"
code="${body##*$'\n'}"; json="${body%$'\n'*}"
if [ "$code" != "503" ] || [[ "$json" != *'"mint_failed"'* ]]; then
  docker logs "$name" 2>&1 | tail -60 >&2
  fail "a registered app got $code ($json), expected 503 mint_failed without an identity"
fi
say "registered app -> 503 mint_failed (libraries loaded; no identity in a test container)"

want="$(py -c 'import json,sys; print(json.load(open(sys.argv[1]))["commit"])' "$work/wwwroot/build_info.json")"
got="$(curl -s -m 60 "http://127.0.0.1:$PORT/api/version" | py -c 'import json,sys; print(json.load(sys.stdin)["version"])')"
[ "$got" = "$want" ] || fail "/api/version says $got but the package was built from $want"
say "/api/version -> $got"
say "the package starts and answers in the Functions runtime"
