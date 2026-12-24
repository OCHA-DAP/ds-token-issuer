"""Load and check the allow-list: which apps may get a pass, and for which folder.

The list is the file allowlist.json next to this module. It ships inside the deployed
package, so the list that is live is always the one that was reviewed with the code.

Every rule below is checked when the service starts. A list that breaks a rule stops
the service from starting at all, which a deploy notices and undoes. A service that
started with part of a bad list would look healthy while handing out wrong passes.
"""

import json
import re
from pathlib import Path

ALLOWLIST_FILE = Path(__file__).resolve().parent / "allowlist.json"

# Storage accounts the service's identity can read. Adding a name here does not grant
# anything: OCHA IT must first give the identity "Storage Blob Data Reader" on the
# account, and until then every pass for it fails. See docs/adding-an-app.md.
ACCOUNTS_THE_IDENTITY_CAN_READ = frozenset({"imb0chd0dev"})

ENTRY_FIELDS = {"page", "holds", "account", "container", "project_prefix", "dirs"}
# Used with fullmatch, never match: "$" also matches just before a final newline, so
# match would accept "my-app\n".
_NAME = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
_CONTAINER = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
_FORBIDDEN_IN_PATH = set("\\?#*")


class AllowlistError(ValueError):
    """The allow-list file is missing, unreadable or breaks a rule."""


def _check_folder(where: str, path: object) -> None:
    if not isinstance(path, str) or not path:
        raise AllowlistError(f"{where}: must be a folder path, got {path!r}")
    parts = path.split("/")
    if any(p in ("", ".", "..") for p in parts):
        raise AllowlistError(
            f"{where}: {path!r} must not start or end with '/' or contain '.', '..' or '//'"
        )
    if _FORBIDDEN_IN_PATH & set(path):
        raise AllowlistError(f"{where}: {path!r} contains one of \\ ? # *")


def _check_entry(app_id: str, entry: object) -> None:
    where = f"app {app_id!r}"
    if not _NAME.fullmatch(app_id):
        raise AllowlistError(f"{where}: app names are lower-case words joined by hyphens")
    if not isinstance(entry, dict):
        raise AllowlistError(f"{where}: must be an object")
    if set(entry) != ENTRY_FIELDS:
        missing, extra = ENTRY_FIELDS - set(entry), set(entry) - ENTRY_FIELDS
        raise AllowlistError(
            f"{where}: fields must be exactly {sorted(ENTRY_FIELDS)}"
            f" (missing {sorted(missing)}, unexpected {sorted(extra)})"
        )
    for field in ("page", "holds"):
        if not isinstance(entry[field], str) or len(entry[field].strip()) < 20:
            raise AllowlistError(
                f"{where}: {field!r} must say in a sentence "
                + ("which page uses this" if field == "page" else "what the folder holds")
            )
    account = entry["account"]
    if not isinstance(account, str) or account not in ACCOUNTS_THE_IDENTITY_CAN_READ:
        raise AllowlistError(
            f"{where}: the service's identity cannot read storage account "
            f"{account!r} (it can read {sorted(ACCOUNTS_THE_IDENTITY_CAN_READ)})"
        )
    if not isinstance(entry["container"], str) or not _CONTAINER.fullmatch(entry["container"]):
        raise AllowlistError(f"{where}: {entry['container']!r} is not a container name")
    _check_folder(f"{where}, project_prefix", entry["project_prefix"])
    dirs = entry["dirs"]
    if not isinstance(dirs, dict) or not dirs:
        raise AllowlistError(f"{where}: 'dirs' must map at least one tier to a folder")
    for tier, folder in dirs.items():
        if not _NAME.fullmatch(tier):
            raise AllowlistError(
                f"{where}: tier {tier!r}: tier names are lower-case words joined by hyphens"
            )
        _check_folder(f"{where}, tier {tier!r}", folder)


def _reject_duplicate_keys(pairs: list[tuple[str, object]]) -> dict:
    # Plain json.load keeps the last of two equal keys and says nothing, so a second
    # "my-app" entry would silently replace the reviewed one.
    seen: dict = {}
    for key, value in pairs:
        if key in seen:
            raise AllowlistError(f"{key!r} appears twice")
        seen[key] = value
    return seen


def load_allowlist(path: Path = ALLOWLIST_FILE) -> dict[str, dict]:
    """The checked allow-list: app name -> entry. Raises AllowlistError on any problem."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as err:
        raise AllowlistError(f"cannot read {path}: {err}") from err
    try:
        doc = json.loads(text, object_pairs_hook=_reject_duplicate_keys)
    except json.JSONDecodeError as err:
        raise AllowlistError(f"{path} is not valid JSON: {err}") from err
    if not isinstance(doc, dict) or set(doc) != {"apps"} or not isinstance(doc["apps"], dict):
        raise AllowlistError(f"{path} must be an object with the single key 'apps'")
    if not doc["apps"]:
        raise AllowlistError(f"{path} registers no apps")
    for app_id, entry in doc["apps"].items():
        _check_entry(app_id, entry)
    return doc["apps"]
