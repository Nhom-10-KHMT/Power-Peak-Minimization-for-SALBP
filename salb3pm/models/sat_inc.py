"""Incremental SAT search over the order-encoded peak (report Algorithm 1, §4.3).

One solver instance holds Φ_core ∧ (30) ∧ (31). After each SAT answer with peak p the
unit clause ¬U[p] (W ≤ p-1) is added permanently, so learned clauses are reused.
UNSAT after an incumbent certifies optimality; p = LB certifies it directly.
"""

from __future__ import annotations

import time

from pysat.solvers import Solver

from ..bounds import lower_bound, upper_bound, upper_bounds
from ..encoding import make_encoding
from ..encoding.power import UnaryPeak
from ..instance import Instance
from ..result import FEASIBLE, INFEASIBLE, OPTIMAL, TIMEOUT, SolveResult
from ..solution import compute_peak
from ._satutil import is_interruptible, timed_solve


def solve_sat_inc(inst: Instance, time_limit: float = 600.0, encoding: str = "direct", amo: str = "seqcounter",
                  pb: str = "binmerge", sat_solver: str = "cadical195",
                  method_name: str = "sat-inc", on_incumbent=None, ub_mode: str = "best",
                  *, initial_result: SolveResult | None = None, ub: int | None = None, phases=None,
                  t0: float | None = None,
                  **_) -> SolveResult:
    """Search with the given lower bound and incumbent when an initial result is supplied.

    ub_mode="old" uses only the m-largest bound UB_old (ablation of the heuristic UB).
    """
    build_start = time.perf_counter()
    if t0 is None:
        t0 = build_start
    res = initial_result
    if res is None:
        res = SolveResult(method=method_name, instance=inst.name, lower_bound=lower_bound(inst))
    lb = res.lower_bound
    if ub is None:
        ub = upper_bounds(inst)["m_largest"] if ub_mode == "old" else upper_bound(inst)
    enc = make_encoding(inst, encoding, amo)
    peak = UnaryPeak(enc, lb, ub, pb=pb)
    if lb < ub and res.peak == ub:
        peak.clauses.append(peak.at_most(ub - 1))
    build_time = time.perf_counter() - build_start
    res.stats.update(n_vars=enc.pool.top, n_clauses=len(enc.clauses) + len(peak.clauses),
                     build_time=round(build_time, 3), encoding=encoding, amo=amo, pb=pb,
                     sat_solver=sat_solver, sat_calls=0, ub=ub, ub_mode=ub_mode)

    deadline = t0 + time_limit
    interruptible = is_interruptible(sat_solver)
    with Solver(name=sat_solver, bootstrap_with=enc.clauses + peak.clauses) as solver:
        if phases is not None:
            literals = phases(enc)
            try:
                solver.set_phases(literals)
            except (AttributeError, NotImplementedError):
                res.stats["phases"] = False
            else:
                res.stats["phases"] = True
        while True:
            answer = timed_solve(solver, deadline - time.perf_counter(), interruptible)
            res.stats["sat_calls"] += 1
            if answer is True:
                sol = enc.decode(solver.get_model())
                p = compute_peak(inst, sol)
                res.solution, res.peak, res.status = sol, p, FEASIBLE
                if on_incumbent is not None:
                    res.time = time.perf_counter() - t0
                    on_incumbent(res)
                if p <= lb:
                    res.status, res.lower_bound = OPTIMAL, p
                    break
                solver.add_clause(peak.at_most(p - 1))
            elif answer is False:
                if res.solution is not None:
                    res.status, res.lower_bound = OPTIMAL, res.peak
                else:
                    res.status = INFEASIBLE
                break
            else:
                res.status = FEASIBLE if res.solution is not None else TIMEOUT
                break
    res.time = time.perf_counter() - t0
    return res
