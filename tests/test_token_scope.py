"""What a token allows. This is the security property of the whole service.

The address is open to anyone, so the only protection is the token itself: read-only,
one folder, 24 hours. Each test below reads the token the function built and checks one
of those limits.
"""

from datetime import datetime
from urllib.parse import parse_qs

import pytest

import function_app

from .conftest import ONE_DAY

ALL_SCOPES = [
    (app_id, tier) for app_id, cfg in function_app.ALLOWLIST.items() for tier in cfg["dirs"]
]


def _sas(body):
    return {k: v[0] for k, v in parse_qs(body["sas"]).items()}


@pytest.mark.parametrize(("app_id", "tier"), ALL_SCOPES)
def test_token_is_read_and_list_only(call, fake_azure, app_id, tier):
    _, body, _ = call(app=app_id, tier=tier)
    assert _sas(body)["sp"] == "rl"  # r = read, l = list; no write, delete or permissions


@pytest.mark.parametrize(("app_id", "tier"), ALL_SCOPES)
def test_token_covers_one_folder_only(call, fake_azure, app_id, tier):
    cfg = function_app.ALLOWLIST[app_id]
    folder = f"{cfg['project_prefix']}/{cfg['dirs'][tier]}"
    _, body, _ = call(app=app_id, tier=tier)
    sas = _sas(body)
    assert sas["sr"] == "d"  # d = a directory, not the container or the account
    assert int(sas["sdd"]) == len(folder.split("/"))  # depth of that directory
    assert body["base_url"].endswith(f"/{cfg['container']}/{cfg['project_prefix']}")
    assert body["platinum_dir"] == cfg["dirs"][tier]


@pytest.mark.parametrize(("app_id", "tier"), ALL_SCOPES)
def test_token_lasts_24_hours(call, fake_azure, app_id, tier):
    _, body, _ = call(app=app_id, tier=tier)
    sas = _sas(body)
    start = datetime.fromisoformat(sas["st"].replace("Z", "+00:00"))
    end = datetime.fromisoformat(sas["se"].replace("Z", "+00:00"))
    assert end - start == ONE_DAY


def test_token_is_signed_with_a_delegation_key_not_the_account_key(call, fake_azure):
    # skoid is present only on user-delegation tokens. An account-key token would mean a
    # stored secret, which ADR-0001 rules out.
    _, body, _ = call()
    assert "skoid" in _sas(body)


def test_caller_cannot_choose_a_path(call, fake_azure):
    # Extra parameters are ignored; a path-like app or tier is simply not registered.
    status, _, _ = call(app="satellite-viewer", tier="../gold")
    assert status == 400
    status, _, _ = call(app="../../projects", tier="prod")
    assert status == 400
    status, body, _ = call(app="satellite-viewer", tier="prod", dir="gold", path="/")
    assert status == 200
    assert body["platinum_dir"] == "platinum-prod"
