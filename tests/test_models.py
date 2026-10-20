"""Every exact method must find the known optimum of the two paper examples.

Run:  python -m pytest tests/test_models.py   (or: python tests/test_models.py)
External back-ends (MaxHS) are skipped here; they need WSL.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from salb3pm.instance import load_instance  # noqa: E402
from salb3pm.models import get_method, method_names  # noqa: E402
from salb3pm.result import OPTIMAL  # noqa: E402
from salb3pm.solution import verify  # noqa: E402

EXAMPLES = sorted((ROOT / "data" / "instances" / "examples").glob("*.json"))
METHODS = [m for m in method_names() if "maxhs" not in m]


def check(method: str, path: Path) -> None:
    inst = load_instance(path)
    res = get_method(method)(inst, time_limit=60)
    assert res.status == OPTIMAL, f"{method} on {inst.name}: status {res.status}"
    assert verify(inst, res.solution) == res.peak == inst.meta["known_opt"], \
        f"{method} on {inst.name}: peak {res.peak}, expected {inst.meta['known_opt']}"


def test_examples():
    for method in METHODS:
        for path in EXAMPLES:
            check(method, path)


if __name__ == "__main__":
    test_examples()
    print(f"OK: {len(METHODS)} methods x {len(EXAMPLES)} examples")
