"""Iterative SAT with conflict cuts — the method of Py et al. (2024), report §4.2.

Solve Φ_core ∧ Φ_pre (no power constraint). For each model, compute its peak p and keep
the best p*. Every set C of tasks running simultaneously at some period with load ≥ p*
can never appear together in an improving solution, so add the cuts
    ⋁_{j∈C} ¬A[j,t']   for all t' ∈ T
and solve again. UNSAT means the best solution found is optimal.

Options:
  shrink_cuts: replace C by a minimal subset (heaviest tasks first) whose load still
               reaches p*; a stronger but equally valid cut. False = original method.
  use_lb:      stop as soon as p* reaches the lower bound of bounds.py (not in Py et al.).
"""

from __future__ import annotations

import time
from typing import List, Set, Tuple

from pysat.solvers import Solver

from ..bounds import lower_bound
from ..encoding import make_encoding
from ..instance import Instance
from ..result import FEASIBLE, INFEASIBLE, OPTIMAL, TIMEOUT, SolveResult
from ..solution import Solution, power_profile
from ._satutil import is_interruptible, timed_solve


def _overload_sets(inst: Instance, sol: Solution, best: int, shrink: bool) -> Set[Tuple[int, ...]]:
    """Distinct sets of simultaneously active tasks whose load is >= best."""
    sets: Set[Tuple[int, ...]] = set()
    prof = power_profile(inst, sol)
    for t in inst.periods:
        if prof[t] < best:
            continue
        active = [i for i in inst.tasks if sol.start[i] <= t < sol.start[i] + inst.t[i]]
        if shrink:
            active.sort(key=lambda i: -inst.w[i])
            chosen, load = [], 0
            for i in active:
                chosen.append(i)
                load += inst.w[i]
                if load >= best:
                    break
            active = chosen
        sets.add(tuple(sorted(active)))
    return sets


def solve_sat_iter(inst: Instance, time_limit: float = 600.0, encoding: str = "direct", amo: str = "seqcounter",
                   sat_solver: str = "cadical195", shrink_cuts: bool = False, use_lb: bool = True,
                   method_name: str = "sat-iter", on_incumbent=None, **_) -> SolveResult:
    t0 = time.perf_counter()
    lb = lower_bound(inst)
    enc = make_encoding(inst, encoding, amo)
    build_time = time.perf_counter() - t0
    res = SolveResult(method=method_name, instance=inst.name, lower_bound=lb if use_lb else None,
                      stats={"n_vars": enc.pool.top, "n_clauses": len(enc.clauses),
                             "build_time": round(build_time, 3), "encoding": encoding, "amo": amo, "sat_solver": sat_solver,
                             "shrink_cuts": shrink_cuts, "sat_calls": 0, "cut_sets": 0, "cut_clauses": 0})

    interruptible = is_interruptible(sat_solver)
    seen: Set[Tuple[int, ...]] = set()
    with Solver(name=sat_solver, bootstrap_with=enc.clauses) as solver:
        while True:
            answer = timed_solve(solver, time_limit - (time.perf_counter() - t0), interruptible)
            res.stats["sat_calls"] += 1
            if answer is True:
                sol = enc.decode(solver.get_model())
                p = max(power_profile(inst, sol))
                if res.peak is None or p < res.peak:
                    res.solution, res.peak, res.status = sol, p, FEASIBLE
                    if on_incumbent is not None:
                        res.time = time.perf_counter() - t0
                        on_incumbent(res)
                    if use_lb and p <= lb:
                        res.status, res.lower_bound = OPTIMAL, p
                        break
                cuts: List[List[int]] = []
                for C in _overload_sets(inst, sol, res.peak, shrink_cuts):
                    if C in seen:
                        continue
                    seen.add(C)
                    for t in inst.periods:
                        cuts.append([-enc.A[j, t] for j in C])
                if not cuts:                     # cannot happen for a correct encoding
                    raise RuntimeError("model repeats an already cut configuration")
                res.stats["cut_sets"] = len(seen)
                res.stats["cut_clauses"] += len(cuts)
                solver.append_formula(cuts)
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
