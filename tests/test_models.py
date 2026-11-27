"""Check the known optima of the two paper examples on each registered method."""

from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

from salb3pm.instance import load_instance
from salb3pm.models import get_method, method_names
from salb3pm.result import OPTIMAL
from salb3pm.solution import verify

EXAMPLES = sorted((ROOT / "data" / "instances" / "examples").glob("*.json"))
INTEGRATION = {"gurobi", "cplex-mip", "cplex-cp"}
METHODS = [
    pytest.param(method, marks=pytest.mark.integration)
    if method in INTEGRATION or method.endswith(("-evalmaxsat", "-maxhs"))
    else method
    for method in method_names()
]


def check(method: str, path: Path) -> None:
    inst = load_instance(path)
    res = get_method(method)(inst, time_limit=60)
    assert res.status == OPTIMAL, f"{method} on {inst.name}: status {res.status}"
    assert verify(inst, res.solution) == res.peak == inst.meta["known_opt"], \
        f"{method} on {inst.name}: peak {res.peak}, expected {inst.meta['known_opt']}"


@pytest.mark.parametrize("method", METHODS)
@pytest.mark.parametrize("path", EXAMPLES, ids=lambda path: path.stem)
def test_examples(method, path):
    check(method, path)


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__]))
