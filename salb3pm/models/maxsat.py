"""Weighted MaxSAT models of Zheng et al. (2024) (report §4.4).

hard: Φ_core ∧ power constraint with a unary (30)-(31) or binary (32)-(33) peak
soft: unary (¬U[k], 1)  -> cost = W* - LB
      binary (¬b_j, 2^j) -> cost = W*

Back-ends:
  * "rc2": PySAT RC2 in-process (no internal time limit; the benchmark runner kills it)
  * external WCNF solvers (e.g. MaxHS) through `external.solve_wcnf_external`.
Neither reports intermediate solutions, so the heuristic solution (heuristic.py), if any,
is reported first as the incumbent: a run killed at the time limit is then FEAS, not TO.
"""

from __future__ import annotations

import time
from typing import Optional

from pysat.examples.rc2 import RC2, RC2Stratified
from pysat.formula import WCNF

from ..bounds import lower_bound, upper_bound
from ..encoding import make_encoding
from ..encoding.power import BinaryPeak, UnaryPeak
from ..heuristic import cached_heuristic_solution
from ..instance import Instance
from ..result import FEASIBLE, INFEASIBLE, OPTIMAL, TIMEOUT, SolveResult
from ..solution import compute_peak
from .external import solve_wcnf_external


def build_wcnf(inst: Instance, peak_repr: str, amo: str, pb: str, encoding: str = "direct"):
    lb, ub = lower_bound(inst), upper_bound(inst)
    enc = make_encoding(inst, encoding, amo)
    peak = UnaryPeak(enc, lb, ub, pb=pb) if peak_repr == "unary" else BinaryPeak(enc, lb, ub, pb=pb)
    wcnf = WCNF()
    wcnf.extend(enc.clauses)
    wcnf.extend(peak.clauses)
    for clause, weight in peak.soft():
        wcnf.append(clause, weight=weight)
    return wcnf, enc, peak, lb


def solve_maxsat(inst: Instance, time_limit: float = 600.0, peak_repr: str = "binary", encoding: str = "direct",
                 amo: str = "seqcounter", pb: str = "binmerge", backend: str = "rc2",
                 method_name: Optional[str] = None, on_incumbent=None, **_) -> SolveResult:
    t0 = time.perf_counter()
    wcnf, enc, peak, lb = build_wcnf(inst, peak_repr, amo, pb, encoding)
    build_time = time.perf_counter() - t0
    res = SolveResult(method=method_name or f"maxsat-{peak_repr}-{backend}", instance=inst.name,
                      lower_bound=lb,
                      stats={"n_vars": wcnf.nv, "n_clauses": len(wcnf.hard) + len(wcnf.soft),
                             "n_soft": len(wcnf.soft), "build_time": round(build_time, 3),
                             "encoding": encoding, "amo": amo, "pb": pb, "peak_repr": peak_repr, "backend": backend})
    heur = cached_heuristic_solution(inst)
    if heur is not None:
        res.solution, res.peak, res.status = heur, compute_peak(inst, heur), FEASIBLE
        res.stats["heuristic_peak"] = res.peak
        if on_incumbent is not None:
            res.time = time.perf_counter() - t0
            on_incumbent(res)

    if backend == "rc2":
        cls = RC2Stratified if peak_repr == "binary" else RC2
        with cls(wcnf, solver="cd19") as rc2:
            model = rc2.compute()
        optimal = model is not None
    else:
        model, optimal = solve_wcnf_external(wcnf, backend, time_limit - build_time, res.stats)

    if model is not None:
        sol = enc.decode(model)
        p = compute_peak(inst, sol)
        if optimal or res.peak is None or p < res.peak:
            res.solution, res.peak = sol, p
        res.status = OPTIMAL if optimal else FEASIBLE
        if optimal:
            res.lower_bound = res.peak
    elif optimal:
        res.solution, res.peak, res.status = None, None, INFEASIBLE
    elif res.solution is None:
        res.status = TIMEOUT
    res.time = time.perf_counter() - t0
    return res
