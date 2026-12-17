"""The public contract: what callers send and what they get back.

Four live pages read this response in the browser (the satellite viewer, the regional
forecasts gallery and the two flood-label viewers). They build file addresses as
`${base_url}/${platinum_dir}/<file>?${sas}`. If a key is renamed or a default changes,
those pages break for the public with no error on our side, so these tests pin both.
"""

from urllib.parse import parse_qs

RESPONSE_KEYS = {"account", "container", "base_url", "platinum_dir", "sas", "mode", "expires"}


def test_bare_request_returns_the_satellite_viewer_prod_token(call, fake_azure):
    # api/main.py in ds-geospatial-impact-estimates calls the address with no parameters.
    status, body, _ = call()
    assert status == 200
    assert body["base_url"] == (
        "https://imb0chd0dev.blob.core.windows.net/projects/ds-geospatial-impact-estimates"
    )
    assert body["platinum_dir"] == "platinum-prod"


def test_response_has_exactly_the_documented_keys(call, fake_azure):
    status, body, _ = call(app="satellite-viewer", tier="staging")
    assert status == 200
    assert set(body) == RESPONSE_KEYS
    assert body["mode"] == "delegation-platinum"
    assert body["account"] == "imb0chd0dev"
    assert body["container"] == "projects"
    assert body["platinum_dir"] == "platinum"


def test_expires_matches_the_token(call, fake_azure):
    _, body, _ = call()
    assert body["expires"] == parse_qs(body["sas"])["se"][0]


def test_response_is_never_cached(call, fake_azure):
    # A cached response would hand out a token that is already expired.
    _, _, headers = call()
    assert headers["Cache-Control"] == "no-store"


def test_unknown_app_is_refused(call, fake_azure):
    status, body, _ = call(app="not-registered")
    assert status == 400
    assert body["error"] == "unknown app or tier"
    assert fake_azure.asked_accounts == []  # refused before any call to Azure


def test_unknown_tier_is_refused(call, fake_azure):
    status, body, _ = call(app="satellite-viewer", tier="gold")
    assert status == 400
    assert body["error"] == "unknown app or tier"
    assert fake_azure.asked_accounts == []


def test_azure_failure_gives_503_not_a_broken_token(call, monkeypatch):
    import function_app

    class Failing:
        def __init__(self, *a, **k):
            pass

        def get_user_delegation_key(self, start, expiry):
            raise RuntimeError("no identity here")

    monkeypatch.setattr(function_app, "DataLakeServiceClient", Failing)
    status, body, _ = call()
    assert status == 503
    assert body["error"] == "mint_failed"
    assert "sas" not in body
