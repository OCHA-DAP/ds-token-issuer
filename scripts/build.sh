#!/usr/bin/env bash
# Build the package the Function App runs: the code plus its dependencies, in one zip.
#
#   scripts/build.sh            -> dist/token-issuer-<commit>.zip (path printed last)
#
# Why the dependencies are inside the zip: this app's plan (Linux Consumption) does not
# install anything at deploy time, so the libraries must already be there, built for
# Linux even when this runs on a Mac. The versions come from uv.lock and each download
# is checked against the hash recorded there, so the same commit always builds the same
# libraries.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
need uv zip unzip git

PYVER="3.11"                       # must match the app (linuxFxVersion Python|3.11)
PLATFORM="x86_64-manylinux2014"    # what Azure Functions on Linux runs

cd "$REPO_ROOT"
sha="$(git rev-parse --short=12 HEAD)"
out="$REPO_ROOT/dist/token-issuer-$sha.zip"
work="$(mktemp -d)"; trap 'rm -rf "$work"' EXIT
pkg="$work/pkg"; site="$pkg/.python_packages/lib/site-packages"
mkdir -p "$site" "$REPO_ROOT/dist"

say "code at commit $sha" >&2
# Everything the service needs at run time. A new module or data file must be added here.
cp function_app.py allowlist.py allowlist.json host.json "$pkg/"
# Which commit this is, for GET /api/version. The deploy checks the live answer against it.
printf '{"commit": "%s", "built": "%s"}\n' "$sha" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" >"$pkg/build_info.json"

say "dependencies from uv.lock, for $PLATFORM / Python $PYVER" >&2
uv export --frozen --no-dev --no-emit-project --format requirements-txt \
  --output-file "$pkg/requirements.txt" >/dev/null
uv pip install --quiet --target "$site" --python-platform "$PLATFORM" \
  --python-version "$PYVER" --require-hashes --no-deps -r "$pkg/requirements.txt" >&2

say "zip" >&2
rm -f "$out"
( cd "$pkg" && zip -rqX "$out" . -x '*.pyc' '*/__pycache__/*' )

# Checks on the finished zip. Each one is a way a build has gone wrong before, or would
# go wrong silently.
listing="$(unzip -Z1 "$out")"
for required in function_app.py allowlist.py allowlist.json build_info.json host.json requirements.txt; do
  grep -qx "$required" <<<"$listing" || fail "$required is not at the top of the zip"
done
grep -q '^\.python_packages/lib/site-packages/azure/functions/' <<<"$listing" \
  || fail "the azure-functions library is missing from the zip"
compiled="$(grep -E '\.(so|dylib|pyd)$' <<<"$listing" || true)"
[ -n "$compiled" ] || fail "no compiled libraries in the zip (cryptography should have one)"
if grep -qiE 'darwin|macosx|win32|win_amd64|\.dylib$|\.pyd$' <<<"$compiled"; then
  fail "the zip holds libraries built for this computer, not for Linux:
$(grep -iE 'darwin|macosx|win32|win_amd64|\.dylib$|\.pyd$' <<<"$compiled" | head -5)"
fi
bytes="$(wc -c <"$out" | tr -d ' ')"
[ "$bytes" -gt 1000000 ] || fail "the zip is only $bytes bytes; a real package is several MB"

say "built $(basename "$out") ($bytes bytes)" >&2
printf '%s\n' "$out"
