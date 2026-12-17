"""Test set-up: call the HTTP function directly and sign tokens with a fake key.

Nothing here talks to Azure. The real service asks Azure for a "user delegation key"
and signs the token with it; the tests swap in a locally made key, so the token the
function builds is real in every respect except that Azure would not accept it.
"""

import base64
import json
from datetime import UTC, datetime, timedelta

import azure.functions as func
import pytest
from azure.storage.filedatalake import UserDelegationKey

import function_app


def _fake_key(start: datetime, expiry: datetime) -> UserDelegationKey:
    key = UserDelegationKey()
    key.signed_oid = "00000000-0000-0000-0000-000000000001"
    key.signed_tid = "00000000-0000-0000-0000-000000000002"
    key.signed_start = start.strftime("%Y-%m-%dT%H:%M:%SZ")
    key.signed_expiry = expiry.strftime("%Y-%m-%dT%H:%M:%SZ")
    key.signed_service = "b"
    key.signed_version = "2021-08-06"
    key.value = base64.b64encode(b"not-a-real-key-not-a-real-key-32").decode()
    return key


class FakeDataLakeServiceClient:
    """Stands in for the Azure client; records which account was asked."""

    asked_accounts: list[str] = []

    def __init__(self, account_url: str, credential=None):
        self.account_url = account_url
        FakeDataLakeServiceClient.asked_accounts.append(account_url)

    def get_user_delegation_key(self, start, expiry):
        return _fake_key(start, expiry)


@pytest.fixture
def fake_azure(monkeypatch):
    FakeDataLakeServiceClient.asked_accounts = []
    monkeypatch.setattr(function_app, "DataLakeServiceClient", FakeDataLakeServiceClient)
    return FakeDataLakeServiceClient


@pytest.fixture
def call():
    """call(app="x", tier="y") -> (status code, parsed JSON body, headers)."""
    handler = function_app.token.build().get_user_function()

    def _call(**params):
        req = func.HttpRequest(
            method="GET",
            url="https://example.invalid/api/token",
            params=params,
            body=b"",
        )
        resp = handler(req)
        return resp.status_code, json.loads(resp.get_body()), dict(resp.headers)

    return _call


@pytest.fixture
def now():
    return datetime.now(UTC)


ONE_DAY = timedelta(hours=24)
