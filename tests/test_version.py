"""GET /api/version: which commit is running and which apps it knows.

A deploy reads this to prove the new package is the one answering. Before it existed,
the checks after a restart could pass on the old package for a moment.
"""

import json

import azure.functions as func

import function_app


def _call_version():
    handler = function_app.version.build().get_user_function()
    req = func.HttpRequest(
        method="GET", url="https://example.invalid/api/version", params={}, body=b""
    )
    resp = handler(req)
    return resp.status_code, json.loads(resp.get_body()), dict(resp.headers)


def test_lists_every_app_and_tier_and_no_folder():
    status, body, headers = _call_version()
    assert status == 200
    assert set(body) == {"version", "apps"}
    assert body["apps"] == {
        app_id: list(cfg["dirs"]) for app_id, cfg in function_app.ALLOWLIST.items()
    }
    # Tier names only: the folder each tier maps to is not part of this answer.
    assert "platinum-prod" not in json.dumps(body)
    assert headers["Cache-Control"] == "no-store"


def test_version_is_null_in_a_checkout():
    # No build_info.json here: this is not a built package, and the answer says so
    # with null instead of a made-up value.
    _, body, _ = _call_version()
    assert body["version"] is None


def test_version_is_the_commit_of_a_built_package(tmp_path, monkeypatch):
    (tmp_path / "build_info.json").write_text('{"commit": "abc123def456", "built": "x"}')
    monkeypatch.setattr(function_app, "__file__", str(tmp_path / "function_app.py"))
    assert function_app._built_from() == "abc123def456"


def test_making_a_token_never_needs_the_version_address(call, fake_azure):
    # The token contract is unchanged by this addition.
    status, body, _ = call()
    assert status == 200
    assert "version" not in body
