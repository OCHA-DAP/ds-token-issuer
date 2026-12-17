"""The allow-list file and the rules the loader enforces on it.

An entry is what makes a folder public, so a wrong entry is the one mistake this
repository can make that exposes data. The loader catches the mechanical mistakes and
these tests prove it does. A reviewer still has to confirm the folder holds only public
data; no test can.
"""

import copy
import json
from pathlib import Path

import pytest

import function_app
from allowlist import ALLOWLIST_FILE, AllowlistError, load_allowlist

SCOPE_FIELDS = ("account", "container", "project_prefix", "dirs")
GOOD_ENTRY = {
    "page": "A test page that reads one folder of public files.",
    "holds": "Nothing real; this entry exists only in the tests.",
    "account": "imb0chd0dev",
    "container": "projects",
    "project_prefix": "ds-example",
    "dirs": {"data": "processed/site"},
}


def _write(tmp_path: Path, apps: object) -> Path:
    path = tmp_path / "allowlist.json"
    path.write_text(json.dumps({"apps": apps}))
    return path


def _entry(**changes) -> dict:
    entry = copy.deepcopy(GOOD_ENTRY)
    entry.update(changes)
    return entry


def test_moving_the_list_to_a_file_changed_no_scope():
    # allowlist_before_move.json is the dict that was in function_app.py when the list
    # became a file. The service must hand out passes for exactly the same folders.
    # This guards the move only: when an app is added or removed on purpose, update
    # that file in the same pull request, or delete this test once the move is history.
    before = json.loads((Path(__file__).parent / "allowlist_before_move.json").read_text())
    now = {
        app_id: {field: entry[field] for field in SCOPE_FIELDS}
        for app_id, entry in load_allowlist().items()
    }
    assert now == before


def test_the_service_uses_the_file():
    assert function_app.ALLOWLIST == load_allowlist(ALLOWLIST_FILE)


def test_default_app_and_tier_exist():
    # A request with no parameters falls back to these; the viewer's backend relies on it.
    assert "prod" in load_allowlist()["satellite-viewer"]["dirs"]


def test_a_good_entry_loads(tmp_path):
    assert load_allowlist(_write(tmp_path, {"my-app": GOOD_ENTRY})) == {"my-app": GOOD_ENTRY}


@pytest.mark.parametrize(
    ("why", "apps"),
    [
        ("another storage account", {"my-app": _entry(account="imb0chd0prod")}),
        ("a whole container (empty folder)", {"my-app": _entry(project_prefix="")}),
        ("a path that climbs out", {"my-app": _entry(dirs={"data": "../other-project"})}),
        ("a path with a leading slash", {"my-app": _entry(project_prefix="/ds-example")}),
        ("a path with a trailing slash", {"my-app": _entry(dirs={"data": "processed/"})}),
        ("a wildcard", {"my-app": _entry(dirs={"data": "processed/*"})}),
        ("no tiers", {"my-app": _entry(dirs={})}),
        ("an odd tier name", {"my-app": _entry(dirs={"../x": "processed"})}),
        ("an odd app name", {"My_App": GOOD_ENTRY}),
        ("no description of the page", {"my-app": _entry(page="")}),
        ("no description of the contents", {"my-app": _entry(holds="tbd")}),
        ("an unknown field", {"my-app": _entry(permissions="rw")}),
        ("a missing field", {"my-app": {k: v for k, v in GOOD_ENTRY.items() if k != "container"}}),
        ("no apps at all", {}),
    ],
)
def test_a_bad_list_is_refused(tmp_path, why, apps):
    with pytest.raises(AllowlistError):
        load_allowlist(_write(tmp_path, apps))


def test_the_same_app_twice_is_refused(tmp_path):
    # json would quietly keep the second entry and drop the reviewed first one.
    path = tmp_path / "allowlist.json"
    entry = json.dumps(GOOD_ENTRY)
    path.write_text(f'{{"apps": {{"my-app": {entry}, "my-app": {entry}}}}}')
    with pytest.raises(AllowlistError, match="twice"):
        load_allowlist(path)


def test_a_missing_or_broken_file_is_an_error_not_an_empty_list(tmp_path):
    with pytest.raises(AllowlistError, match="cannot read"):
        load_allowlist(tmp_path / "nowhere.json")
    broken = tmp_path / "allowlist.json"
    broken.write_text("{ not json")
    with pytest.raises(AllowlistError, match="not valid JSON"):
        load_allowlist(broken)


def test_the_error_names_the_app_and_the_reason(tmp_path):
    with pytest.raises(AllowlistError) as err:
        load_allowlist(_write(tmp_path, {"my-app": _entry(account="imb0chd0prod")}))
    assert "my-app" in str(err.value)
    assert "imb0chd0prod" in str(err.value)
