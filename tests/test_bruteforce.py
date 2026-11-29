"""Random tiny instances checked against exhaustive enumeration.

For each instance the brute force enumerates every (station, start) assignment, so it
gives the true optimum (or proves infeasibility) independently of all encodings. Checked:
  * lower_bound <= optimum <= upper_bound, and the heuristic solution is feasible
  * every exact method returns OPT with the brute-force optimum (direct and order
    encodings, SAT-iter / SAT-inc / MaxSAT, CP-SAT); this is the empirical counterpart
    of the correctness propositions of the report (Appendix A)

Run with `python -m pytest tests/test_bruteforce.py` or `python tests/test_bruteforce.py`.
"""

from __future__ import annotations

import sys

import itertools
import random
from typing import Optional

import pytest

from salb3pm.bounds import lower_bound, upper_bound
from salb3pm.graph import station_windows
from salb3pm.heuristic import heuristic_solution
from salb3pm.instance import Instance
from salb3pm.models import get_method
from salb3pm.result import OPTIMAL
from salb3pm.solution import Solution, VerificationError, verify

N_INSTANCES = 30
METHODS = ["sat-iter", "sat-iter-shrink", "sat-inc", "sat-inc-order", "sat-iter-order",
           "maxsat-unary-rc2", "maxsat-bin-rc2", "maxsat-bin-order-rc2", "cpsat",
           "hybrid-cpsat-sat-inc-order"]


def random_instance(rng: random.Random, k: int) -> Instance:
    n = rng.randint(3, 5)
    m = rng.randint(1, 3)
    t = [rng.randint(1, 3) for _ in range(n)]
    w = [rng.randint(1, 9) for _ in range(n)]
    prec = [(i, j) for i in range(n) for j in range(i + 1, n) if rng.random() < 0.3]
    c = max(max(t), -(-sum(t) // m)) + rng.randint(0, 2)
    return Instance(name=f"rand-{k}", n=n, m=m, c=c, t=t, w=w, prec=prec)


def brute_force(inst: Instance) -> Optional[int]:
    """Minimum peak over all feasible assignments, None if there is none."""
    best = None
    choices = [[(s, b) for s in inst.stations for b in inst.start_window(i)] for i in inst.tasks]
    for combo in itertools.product(*choices):
        sol = Solution(station=[s for s, _ in combo], start=[b for _, b in combo])
        try:
            p = verify(inst, sol)
        except VerificationError:
            continue
        if best is None or p < best:
            best = p
    return best


def instances():
    rng = random.Random(12345)
    out, k = [], 0
    while len(out) < N_INSTANCES:
        inst = random_instance(rng, k)
        k += 1
        try:
            station_windows(inst)
        except ValueError:              # provably infeasible: models refuse it by design
            continue
        opt = brute_force(inst)
        if opt is not None:
            out.append((inst, opt))
    return out


def check_against_bruteforce(methods):
    for inst, opt in instances():
        lb, ub = lower_bound(inst), upper_bound(inst)
        assert lb <= opt <= ub, f"{inst.name}: bounds [{lb}, {ub}] exclude optimum {opt}"
        heur = heuristic_solution(inst)
        if heur is not None:
            assert verify(inst, heur) >= opt
        for method in methods:
            time_limit = 5 if method == "hybrid-cpsat-sat-inc-order" else 30
            res = get_method(method)(inst, time_limit=time_limit)
            assert res.status == OPTIMAL, f"{method} on {inst} : status {res.status}"
            assert verify(inst, res.solution) == res.peak == opt, \
                f"{method} on {inst}: peak {res.peak}, brute force {opt}"


def test_bruteforce():
    check_against_bruteforce(METHODS)


@pytest.mark.integration
def test_bruteforce_evalmaxsat():
    check_against_bruteforce(["maxsat-bin-evalmaxsat"])


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    test_bruteforce()
    print(f"OK: {N_INSTANCES} instance ngẫu nhiên x {len(METHODS)} phương pháp khớp với vét cạn")
