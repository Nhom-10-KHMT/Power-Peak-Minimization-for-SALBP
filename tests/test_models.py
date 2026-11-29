"""Check the known optima of the two paper examples on each registered method."""

from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

from salb3pm.instance import load_instance
from salb3pm.models import get_method, method_names
from salb3pm.models import hybrid
from salb3pm.result import FEASIBLE, OPTIMAL, SolveResult
from salb3pm.solution import Solution, verify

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
    time_limit = 5 if method == "hybrid-cpsat-sat-inc-order" else 60
    res = get_method(method)(inst, time_limit=time_limit)
    assert res.status == OPTIMAL, f"{method} on {inst.name}: status {res.status}"
    assert verify(inst, res.solution) == res.peak == inst.meta["known_opt"], \
        f"{method} on {inst.name}: peak {res.peak}, expected {inst.meta['known_opt']}"


@pytest.mark.parametrize("method", METHODS)
@pytest.mark.parametrize("path", EXAMPLES, ids=lambda path: path.stem)
def test_examples(method, path):
    check(method, path)


def test_hybrid_proves_cp_incumbent_with_one_sat_call(monkeypatch):
    inst = load_instance(ROOT / "data" / "instances" / "examples" / "EX-ZHENG.json")
    cp = SolveResult(method="cpsat", instance=inst.name, status=FEASIBLE, peak=9, lower_bound=8,
                     solution=Solution(station=[0, 0, 1, 2], start=[0, 3, 3, 0]))
    monkeypatch.setattr(hybrid, "solve_cpsat", lambda *args, **kwargs: cp)
    incumbents = []

    res = hybrid.solve_hybrid(inst, time_limit=5, on_incumbent=incumbents.append)

    assert res.status == OPTIMAL
    assert verify(inst, res.solution) == res.peak == res.lower_bound == 9
    assert res.stats["lb_used"] == 8
    assert res.stats["ub_used"] == 9
    assert res.stats["sat_calls"] == 1
    assert res.stats["phases"] is True
    assert [(inc.status, inc.peak) for inc in incumbents] == [(FEASIBLE, 9)]


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__]))
