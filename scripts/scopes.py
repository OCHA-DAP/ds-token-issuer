"""Print every registered app and tier, one "app<TAB>tier" pair per line.

The verify and deploy scripts read this, so the list they check can never drift from
the allow-list the service actually uses.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import function_app  # noqa: E402

for app_id, cfg in function_app.ALLOWLIST.items():
    for tier in cfg["dirs"]:
        print(f"{app_id}\t{tier}")
