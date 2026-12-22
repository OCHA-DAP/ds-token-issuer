"""scripts/verify.py reading /api/version: an answer it cannot use is a named failure.

verify.py decides whether a deploy stays or is put back. If it crashed on an odd answer,
the deploy would still go back, but with a Python traceback in place of the reason.
"""

import importlib.util
import json
from pathlib import Path

import pytest

import function_app

_SPEC = importlib.util.spec_from_file_location(
    "verify", Path(__file__).resolve().parent.parent / "scripts" / "verify.py"
)
verify = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(verify)


@pytest.fixture
def service_answers(monkeypatch):
    """service_answers(body) makes /api/version answer 200 with that JSON body."""

    def _set(body):
        monkeypatch.setattr(verify, "_get", lambda url: (200, json.dumps(body).encode()))

    return _set


def test_a_matching_answer_passes(service_answers):
    here = {app_id: list(cfg["dirs"]) for app_id, cfg in function_app.ALLOWLIST.items()}
    service_answers({"version": "abc123def456", "apps": here})
    assert verify.check_version("abc123def456", allow_no_version=False) is None


def test_apps_null_is_a_broken_contract_not_a_crash(service_answers):
    service_answers({"version": "abc123def456", "apps": None})
    result = verify.check_version("abc123def456", allow_no_version=False)
    assert result is not None
    assert result.startswith("BROKEN CONTRACT")
