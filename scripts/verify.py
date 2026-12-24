"""Check the running service against the allow-list in this checkout.

    uv run --frozen python scripts/verify.py              # check once
    uv run --frozen python scripts/verify.py --wait 300   # retry for up to 300 seconds
    uv run --frozen python scripts/verify.py --expect-version <commit>   # after a deploy

First it asks the service which commit it runs and which apps it knows (/api/version),
and compares both with this checkout. Then, for every registered app and tier, it asks
for a token and uses that token against storage the way a browser would:

  1. the service answers 200 with the documented fields;
  2. the token is read-and-list only and scoped to a folder;
  3. the token can list its own folder (so it really works);
  4. the token is refused on the parent folder (so it really is limited).

It also checks that an unregistered app is refused. Exit code 0 means every check
passed; 1 means at least one failed, and each failure says which kind it is. Needs no
Azure sign-in: it uses only the public address, so it also runs as a scheduled check.
"""

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import function_app  # noqa: E402

ISSUER_URL = os.environ.get(
    "ISSUER_URL", "https://chd-ds-token-issuer.azurewebsites.net/api/token"
)
RESPONSE_KEYS = {"account", "container", "base_url", "platinum_dir", "sas", "mode", "expires"}
TIMEOUT = 60  # seconds; the first call after a restart can take most of this


def _get(url: str) -> tuple[int, bytes]:
    """Status and body of a GET. HTTP errors are answers, not exceptions."""
    if not url.startswith("https://"):
        raise ValueError(f"refusing a non-https address: {url[:40]}")
    try:
        with urllib.request.urlopen(url, timeout=TIMEOUT) as resp:  # noqa: S310
            return resp.status, resp.read()
    except urllib.error.HTTPError as err:
        return err.code, err.read()


def _list_status(account: str, container: str, folder: str, sas: str) -> int:
    query = urllib.parse.urlencode(
        {"resource": "filesystem", "recursive": "false", "maxResults": "1", "directory": folder}
    )
    status, _ = _get(f"https://{account}.dfs.core.windows.net/{container}?{query}&{sas}")
    return status


def check_scope(app_id: str, tier: str, cfg: dict) -> str | None:
    """None if the scope works, otherwise one sentence saying what is wrong."""
    folder = f"{cfg['project_prefix']}/{cfg['dirs'][tier]}"
    query = urllib.parse.urlencode({"app": app_id, "tier": tier})
    try:
        status, raw = _get(f"{ISSUER_URL}?{query}")
    except (urllib.error.URLError, TimeoutError) as err:
        return f"UNAVAILABLE: the service did not answer ({err})"
    if status == 400:
        return "NOT DEPLOYED: the running service does not know this app or tier"
    if status != 200:
        return f"UNAVAILABLE: the service answered {status}: {raw[:200]!r}"
    try:
        body = json.loads(raw)
    except json.JSONDecodeError:
        return f"BROKEN CONTRACT: the answer is not JSON: {raw[:120]!r}"
    if set(body) != RESPONSE_KEYS:
        return f"BROKEN CONTRACT: fields are {sorted(body)}, expected {sorted(RESPONSE_KEYS)}"
    if body["mode"] != "delegation-platinum":
        return f"BROKEN CONTRACT: mode is {body['mode']!r}"
    expected_base = (
        f"https://{cfg['account']}.blob.core.windows.net/{cfg['container']}/{cfg['project_prefix']}"
    )
    if body["base_url"] != expected_base or body["platinum_dir"] != cfg["dirs"][tier]:
        return "WRONG SCOPE: the answer points at a different folder than the allow-list"
    sas = {k: v[0] for k, v in urllib.parse.parse_qs(body["sas"]).items()}
    if sas.get("sp") != "rl" or sas.get("sr") != "d":
        return f"WRONG PERMISSIONS: token has sp={sas.get('sp')} sr={sas.get('sr')}, want rl / d"

    try:
        inside = _list_status(cfg["account"], cfg["container"], folder, body["sas"])
        parent = folder.rsplit("/", 1)[0] if "/" in folder else ""
        outside = _list_status(cfg["account"], cfg["container"], parent, body["sas"])
    except (urllib.error.URLError, TimeoutError) as err:
        return f"UNAVAILABLE: storage did not answer ({err})"
    if inside == 404:
        return f"MISSING FOLDER: {cfg['container']}/{folder} does not exist in {cfg['account']}"
    if inside != 200:
        return f"TOKEN REFUSED: storage answered {inside} when listing the token's own folder"
    if outside != 403:
        return (
            f"TOKEN TOO WIDE: storage answered {outside}, not 403, when listing "
            f"{cfg['container']}/{parent or '(container root)'}"
        )
    return None


def check_unknown_app_refused() -> str | None:
    try:
        status, _ = _get(f"{ISSUER_URL}?app=not-a-registered-app")
    except (urllib.error.URLError, TimeoutError) as err:
        return f"UNAVAILABLE: the service did not answer ({err})"
    if status != 400:
        return f"GATE OPEN: an unregistered app got {status}, not 400"
    return None


def check_version(expect_version: str | None, allow_no_version: bool) -> str | None:
    """Compare what the service says it runs with this checkout."""
    url = ISSUER_URL.rsplit("/", 1)[0] + "/version"
    try:
        status, raw = _get(url)
    except (urllib.error.URLError, TimeoutError) as err:
        return f"UNAVAILABLE: the service did not answer ({err})"
    if status == 404:
        if allow_no_version:
            return None
        return (
            "NO VERSION ADDRESS: the running package is older than /api/version, "
            "so it is not the code in this checkout"
        )
    if status != 200:
        return f"UNAVAILABLE: {url} answered {status}: {raw[:200]!r}"
    try:
        body = json.loads(raw)
        live_version, live_apps = body["version"], body["apps"]
    except (json.JSONDecodeError, KeyError, TypeError):
        return f"BROKEN CONTRACT: unexpected answer from {url}: {raw[:120]!r}"
    if not isinstance(live_apps, dict):
        return f'BROKEN CONTRACT: "apps" from {url} is not an object: {raw[:120]!r}'
    if expect_version is not None and live_version != expect_version:
        return f"OTHER PACKAGE ANSWERING: live is {live_version}, expected {expect_version}"
    here = {app_id: list(cfg["dirs"]) for app_id, cfg in function_app.ALLOWLIST.items()}
    if live_apps != here:
        only_live = sorted(set(live_apps) - set(here))
        only_here = sorted(set(here) - set(live_apps))
        return (
            f"DIFFERENT ALLOW-LIST: live version {live_version} "
            f"(only live: {only_live}, only in this checkout: {only_here}, "
            "or the tiers of a shared app differ)"
        )
    return None


def run_once(expect_version: str | None, allow_no_version: bool) -> list[tuple[str, str | None]]:
    results = [("version and allow-list", check_version(expect_version, allow_no_version))]
    results += [
        (f"{app_id} / {tier}", check_scope(app_id, tier, cfg))
        for app_id, cfg in function_app.ALLOWLIST.items()
        for tier in cfg["dirs"]
    ]
    results.append(("an unregistered app is refused", check_unknown_app_refused()))
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument(
        "--wait", type=int, default=0, metavar="SECONDS",
        help="keep retrying for this long before giving up (use after a restart)",
    )
    parser.add_argument(
        "--expect-version", metavar="COMMIT",
        help="fail unless the service says it runs this commit (the deploy passes it)",
    )
    parser.add_argument(
        "--allow-no-version", action="store_true",
        help="accept a running package that has no /api/version (packages built before "
        "it existed; used when going back to one)",
    )
    args = parser.parse_args()
    deadline = time.monotonic() + args.wait
    while True:
        results = run_once(args.expect_version, args.allow_no_version)
        failed = [r for r in results if r[1] is not None]
        if not failed or time.monotonic() >= deadline:
            break
        print(f"    {len(failed)} of {len(results)} checks not passing yet; retrying", flush=True)
        time.sleep(10)
    for name, problem in results:
        mark = "ok  " if problem is None else "FAIL"
        print(f"  {mark}  {name}" + (f": {problem}" if problem else ""))
    if failed:
        print(f"{len(failed)} of {len(results)} checks FAILED against {ISSUER_URL}")
        return 1
    print(f"all {len(results)} checks passed against {ISSUER_URL}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
