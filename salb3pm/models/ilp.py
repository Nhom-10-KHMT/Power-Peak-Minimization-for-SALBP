"""Time-indexed ILP of Gianessi et al. (2019), report §2.2, solved with Gurobi or CPLEX.

    min W
    (3) Σ_s X[j,s] = 1                       (4) Σ_j t_j X[j,s] ≤ c
    (5) X[j,s] ≤ Σ_{h≤s} X[i,h]   i≺j        (6) Σ_{t∈T^j} B[j,t] = 1
    (7) B[j,t] ≤ Σ_{τ≤t-t_i} B[i,τ] + 2 - X[i,s] - X[j,s]          i≺j
    (8) X[i,s] + X[j,s] + Σ_{τ=t-t_i+1}^{t} B[i,τ] + Σ_{τ=t-t_j+1}^{t} B[j,τ] ≤ 3   i<j
    (9) Σ_j w_j Σ_{τ=t-t_j+1}^{t} B[j,τ] ≤ W

With `preprocess=True` (default, same as the SAT models) X is restricted to the station
windows and W to [LB, UB]. UB may be the peak of the heuristic solution, which then has to
be given as a MIP start: otherwise the tight bound cuts off every easy incumbent.
"""

from __future__ import annotations

import math
import time
from typing import Dict

from ..bounds import lower_bound, upper_bound
from ..graph import station_windows
from ..heuristic import cached_heuristic_solution
from ..instance import Instance
from ..result import FEASIBLE, INFEASIBLE, OPTIMAL, TIMEOUT, SolveResult
from ..solution import Solution, compute_peak


class _Structure:
    """Index sets shared by both back-ends."""

    def __init__(self, inst: Instance, preprocess: bool) -> None:
        self.inst = inst
        self.win = station_windows(inst) if preprocess else [(0, inst.m - 1)] * inst.n
        self.lb = lower_bound(inst) if preprocess else 0
        self.ub = upper_bound(inst)
        self.st = [range(e, l + 1) for e, l in self.win]
        self.start_sol = cached_heuristic_solution(inst) if preprocess else None

    def start_values(self, X: Dict, B: Dict):
        """(variable, value) pairs of the heuristic solution, for a MIP start."""
        sol = self.start_sol
        if sol is None:
            return []
        out = [(v, 1.0 if sol.station[i] == s else 0.0) for (i, s), v in X.items()]
        out += [(v, 1.0 if sol.start[i] == t else 0.0) for (i, t), v in B.items()]
        return out

    def common(self, i: int, j: int) -> range:
        return range(max(self.win[i][0], self.win[j][0]), min(self.win[i][1], self.win[j][1]) + 1)

    def running(self, i: int, t: int) -> range:
        """Start times τ ∈ T^i with τ ≤ t < τ + t_i."""
        return range(max(0, t - self.inst.t[i] + 1), min(t, self.inst.c - self.inst.t[i]) + 1)


def _decode(inst: Instance, st: _Structure, xval, bval) -> Solution:
    station = [max(st.st[i], key=lambda s: xval(i, s)) for i in inst.tasks]
    start = [max(inst.start_window(i), key=lambda t: bval(i, t)) for i in inst.tasks]
    return Solution(station=station, start=start)


def solve_gurobi(inst: Instance, time_limit: float = 600.0, threads: int = 1,
                 preprocess: bool = True, method_name: str = "gurobi", **_) -> SolveResult:
    import gurobipy as gp
    from gurobipy import GRB

    t0 = time.perf_counter()
    S = _Structure(inst, preprocess)
    env = gp.Env(empty=True)
    env.setParam("OutputFlag", 0)
    env.start()
    m = gp.Model(env=env)
    X = {(i, s): m.addVar(vtype=GRB.BINARY) for i in inst.tasks for s in S.st[i]}
    B = {(i, t): m.addVar(vtype=GRB.BINARY) for i in inst.tasks for t in inst.start_window(i)}
    W = m.addVar(lb=S.lb, ub=S.ub, vtype=GRB.INTEGER)
    _add_constraints(inst, S, X, B, W, lambda e: m.addConstr(e), gp.quicksum)
    m.setObjective(W, GRB.MINIMIZE)
    for v, val in S.start_values(X, B):
        v.Start = val
    if S.start_sol is not None:
        W.Start = compute_peak(inst, S.start_sol)
    m.Params.TimeLimit = max(1.0, time_limit - (time.perf_counter() - t0))
    m.Params.Threads = threads
    build_time = time.perf_counter() - t0
    m.optimize()

    res = SolveResult(method=method_name, instance=inst.name,
                      stats={"n_vars": m.NumVars, "n_constrs": m.NumConstrs,
                             "build_time": round(build_time, 3), "threads": threads})
    if m.SolCount > 0:
        sol = _decode(inst, S, lambda i, s: X[i, s].X, lambda i, t: B[i, t].X)
        res.solution, res.peak = sol, compute_peak(inst, sol)
        res.status = OPTIMAL if m.Status == GRB.OPTIMAL else FEASIBLE
        res.lower_bound = res.peak if res.status == OPTIMAL else math.ceil(m.ObjBound - 1e-6)
    elif m.Status == GRB.INFEASIBLE:
        res.status = INFEASIBLE
    else:
        res.status = TIMEOUT
    m.dispose()
    env.dispose()
    res.time = time.perf_counter() - t0
    return res


def solve_cplex_mip(inst: Instance, time_limit: float = 600.0, threads: int = 1,
                    preprocess: bool = True, method_name: str = "cplex-mip", **_) -> SolveResult:
    from docplex.mp.model import Model

    t0 = time.perf_counter()
    S = _Structure(inst, preprocess)
    m = Model(name=inst.name)
    X = {(i, s): m.binary_var() for i in inst.tasks for s in S.st[i]}
    B = {(i, t): m.binary_var() for i in inst.tasks for t in inst.start_window(i)}
    W = m.integer_var(lb=S.lb, ub=S.ub)
    _add_constraints(inst, S, X, B, W, m.add_constraint, m.sum)
    m.minimize(W)
    if S.start_sol is not None:
        start = m.new_solution()
        for v, val in S.start_values(X, B):
            if val:
                start.add_var_value(v, val)
        start.add_var_value(W, compute_peak(inst, S.start_sol))
        m.add_mip_start(start)
    m.parameters.threads = threads
    m.set_time_limit(max(1.0, time_limit - (time.perf_counter() - t0)))
    build_time = time.perf_counter() - t0
    sol_mp = m.solve(log_output=False)

    res = SolveResult(method=method_name, instance=inst.name,
                      stats={"n_vars": m.number_of_variables, "n_constrs": m.number_of_constraints,
                             "build_time": round(build_time, 3), "threads": threads})
    details = m.solve_details
    if sol_mp is not None:
        sol = _decode(inst, S, lambda i, s: X[i, s].solution_value, lambda i, t: B[i, t].solution_value)
        res.solution, res.peak = sol, compute_peak(inst, sol)
        res.status = OPTIMAL if "optimal" in details.status.lower() else FEASIBLE
        res.lower_bound = res.peak if res.status == OPTIMAL else math.ceil(details.best_bound - 1e-6)
    elif "infeasible" in details.status.lower():
        res.status = INFEASIBLE
    else:
        res.status = TIMEOUT
    res.stats["solver_status"] = details.status
    m.end()
    res.time = time.perf_counter() - t0
    return res


def _add_constraints(inst: Instance, S: _Structure, X: Dict, B: Dict, W, add, qsum) -> None:
    for j in inst.tasks:                                                 # (3), (6)
        add(qsum(X[j, s] for s in S.st[j]) == 1)
        add(qsum(B[j, t] for t in inst.start_window(j)) == 1)
    for s in inst.stations:                                              # (4)
        terms = [inst.t[j] * X[j, s] for j in inst.tasks if (j, s) in X]
        if sum(inst.t[j] for j in inst.tasks if (j, s) in X) > inst.c:
            add(qsum(terms) <= inst.c)
    for i, j in inst.prec:
        for s in S.st[j]:                                                # (5)
            add(X[j, s] <= qsum(X[i, h] for h in S.st[i] if h <= s))
        ti = inst.t[i]
        for s in S.common(i, j):                                         # (7)
            for t in inst.start_window(j):
                add(B[j, t] <= qsum(B[i, tau] for tau in range(0, min(t - ti, inst.c - ti) + 1))
                    + 2 - X[i, s] - X[j, s])
    for i in inst.tasks:                                                 # (8)
        for j in range(i + 1, inst.n):
            for s in S.common(i, j):
                for t in inst.periods:
                    add(X[i, s] + X[j, s] + qsum(B[i, tau] for tau in S.running(i, t))
                        + qsum(B[j, tau] for tau in S.running(j, t)) <= 3)
    for t in inst.periods:                                               # (9)
        add(qsum(inst.w[j] * B[j, tau] for j in inst.tasks for tau in S.running(j, t)) <= W)
