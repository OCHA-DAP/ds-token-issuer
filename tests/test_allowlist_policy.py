"""Rules every allow-list entry must meet. These run on each pull request.

An allow-list entry is what makes a folder public, so a wrong entry is the one mistake
this repository can make that exposes data. The rules catch the mechanical mistakes; a
reviewer still has to confirm the folder holds only public data.
"""

import re

import pytest

import function_app

# Storage accounts the issuer's identity can read. Listing another account here is not
# enough: OCHA IT must first grant the identity "Storage Blob Data Reader" on it, and
# until then every token for it fails. See docs/adding-an-app.md.
ACCOUNTS_THE_IDENTITY_CAN_READ = {"imb0chd0dev"}

NAME = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
ENTRIES = list(function_app.ALLOWLIST.items())


def _bad_path(path: str) -> bool:
    parts = path.split("/")
    return (
        path == ""
        or path.startswith("/")
        or path.endswith("/")
        or any(p in ("", ".", "..") for p in parts)
        or any(c in path for c in "\\?#*")
    )


@pytest.mark.parametrize(("app_id", "cfg"), ENTRIES)
def test_entry_has_exactly_the_expected_fields(app_id, cfg):
    assert set(cfg) == {"account", "container", "project_prefix", "dirs"}
    assert NAME.match(app_id), "app ids are lower-case words joined by hyphens"
    assert isinstance(cfg["dirs"], dict) and cfg["dirs"], "at least one tier"
    for tier in cfg["dirs"]:
        assert NAME.match(tier), "tier names are lower-case words joined by hyphens"


@pytest.mark.parametrize(("app_id", "cfg"), ENTRIES)
def test_entry_uses_an_account_the_identity_can_read(app_id, cfg):
    assert cfg["account"] in ACCOUNTS_THE_IDENTITY_CAN_READ


@pytest.mark.parametrize(("app_id", "cfg"), ENTRIES)
def test_entry_names_a_real_folder_never_a_whole_container(app_id, cfg):
    assert not _bad_path(cfg["project_prefix"])
    for folder in cfg["dirs"].values():
        assert not _bad_path(folder)


def test_default_app_and_tier_exist():
    # A bare request falls back to these; removing them would break the viewer's backend.
    assert "prod" in function_app.ALLOWLIST["satellite-viewer"]["dirs"]
