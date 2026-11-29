"""Use CP-SAT's incumbent and lower bound to seed incremental order-encoded SAT."""

from __future__ import annotations

import time
from dataclasses import replace
from functools import partial

from ..bounds import lower_bound, upper_bound
from ..encoding.order import OrderEncoding
from ..instance import Instance
from ..result import FEASIBLE, OPTIMAL, TIMEOUT, SolveResult
from ..solution import Solution
from .cp import solve_cpsat
from .sat_inc import solve_sat_inc


def _order_phases(sol: Solution, enc: OrderEncoding) -> list[int]:
    station, start = sol.station, sol.start
    phases = [lit if station[i] >= s else -lit for (i, s), lit in enc.Y.items()]
    phases.extend(lit if start[i] >= t else -lit for (i, t), lit in enc.G.items())
    phases.extend(lit if station[i] == s else -lit for (i, s), lit in enc.X.items())
    phases.extend(lit if start[i] <= t < start[i] + enc.inst.t[i] else -lit
                  for (i, t), lit in enc.A.items())
    phases.extend(lit if station[i] == station[j] else -lit for (i, j), lit in enc.Q.items())
    return phases


def solve_hybrid(inst: Instance, time_limit: float = 600.0, cp_frac: float = 0.2,
                 sat_solver: str = "cadical195", method_name: str = "hybrid-cpsat-sat-inc-order",
                 on_incumbent=None, threads: int = 1, **_) -> SolveResult:
    """Run CP-SAT for a fraction of the budget, then search for improvements with SAT."""
    t0 = time.perf_counter()
    cp_frac = float(cp_frac)
    if not 0 <= cp_frac <= 1:
        raise ValueError("cp_frac must be between 0 and 1")
    cp = solve_cpsat(inst, time_limit=cp_frac * time_limit, threads=threads)
    cp_time = time.perf_counter() - t0
    res = replace(cp, method=method_name, time=cp_time,
                  stats=dict(cp.stats, phase="cp", cp_time=round(cp_time, 3),
                             cp_status=cp.status, cp_peak=cp.peak, cp_lb=cp.lower_bound,
                             lb_used=cp.lower_bound, ub_used=cp.peak, sat_calls=0,
                             n_vars=0, n_clauses=0, phases=False))
    if cp.status == OPTIMAL:
        return res
    if cp.solution is not None and on_incumbent is not None:
        on_incumbent(replace(res, stats=res.stats.copy()))

    lb = lower_bound(inst)
    if cp.lower_bound is not None:
        lb = max(lb, cp.lower_bound)
    ub = upper_bound(inst)
    if cp.peak is not None:
        ub = min(ub, cp.peak)
    res.lower_bound = lb
    res.stats.update(lb_used=lb, ub_used=ub)
    res.time = time.perf_counter() - t0
    if cp.peak is not None and cp.peak <= lb:
        res.status, res.lower_bound = OPTIMAL, cp.peak
        return res
    if res.time >= time_limit:
        res.status = FEASIBLE if cp.solution is not None else TIMEOUT
        return res

    phases = partial(_order_phases, cp.solution) if cp.solution is not None else None
    res.stats["phase"] = "sat"
    return solve_sat_inc(inst, time_limit=time_limit, encoding="order", sat_solver=sat_solver,
                         method_name=method_name, on_incumbent=on_incumbent, initial_result=res,
                         ub=ub, phases=phases, t0=t0)
