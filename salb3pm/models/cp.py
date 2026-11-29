"""Constraint-programming baselines (report §5): OR-Tools CP-SAT and CPLEX CP Optimizer.

Both use the station windows and W ∈ [LB, UB] like the SAT models, and receive the heuristic
solution (whose peak may be the UB) as a starting point.
"""

from __future__ import annotations

import time

from ..bounds import lower_bound, upper_bound
from ..graph import station_windows
from ..heuristic import cached_heuristic_solution
from ..instance import Instance
from ..result import FEASIBLE, INFEASIBLE, OPTIMAL, SolveResult
from ..solution import Solution, compute_peak


def solve_cpsat(inst: Instance, time_limit: float = 600.0, threads: int = 1,
                method_name: str = "cpsat", **_) -> SolveResult:
    """X[i,s] with AddExactlyOne, start s_i, optional intervals per station with NoOverlap,
    s_j ≥ s_i + t_i if both on station s, station indices st_i ≤ st_j, Cumulative ≤ W."""
    from ortools.sat.python import cp_model

    t0 = time.perf_counter()
    win, lb, ub = station_windows(inst), lower_bound(inst), upper_bound(inst)
    md = cp_model.CpModel()
    X = {(i, s): md.NewBoolVar(f"x{i}_{s}") for i in inst.tasks for s in range(win[i][0], win[i][1] + 1)}
    start = [md.NewIntVar(0, inst.c - inst.t[i], f"s{i}") for i in inst.tasks]
    st = [md.NewIntVar(win[i][0], win[i][1], f"st{i}") for i in inst.tasks]
    for i in inst.tasks:
        stations = range(win[i][0], win[i][1] + 1)
        md.AddExactlyOne(X[i, s] for s in stations)
        md.Add(st[i] == sum(s * X[i, s] for s in stations))
    for s in inst.stations:
        md.AddNoOverlap([md.NewOptionalFixedSizeIntervalVar(start[i], inst.t[i], X[i, s], f"o{i}_{s}")
                         for i in inst.tasks if (i, s) in X])
    for i, j in inst.prec:
        md.Add(st[i] <= st[j])
        for s in inst.stations:
            if (i, s) in X and (j, s) in X:
                md.Add(start[i] + inst.t[i] <= start[j]).OnlyEnforceIf([X[i, s], X[j, s]])
    W = md.NewIntVar(lb, ub, "W")
    md.AddCumulative([md.NewFixedSizeIntervalVar(start[i], inst.t[i], f"a{i}") for i in inst.tasks],
                     inst.w, W)
    md.Minimize(W)
    heur = cached_heuristic_solution(inst)
    if heur is not None:
        for i in inst.tasks:
            md.AddHint(start[i], heur.start[i])
            md.AddHint(st[i], heur.station[i])
            for s in range(win[i][0], win[i][1] + 1):
                md.AddHint(X[i, s], heur.station[i] == s)
        md.AddHint(W, compute_peak(inst, heur))
    build_time = time.perf_counter() - t0

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = max(1.0, time_limit - build_time)
    solver.parameters.num_workers = threads
    solver.parameters.random_seed = 0
    status = solver.Solve(md)
    res = SolveResult(method=method_name, instance=inst.name,
                      stats={"build_time": round(build_time, 3), "threads": threads})
    if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        sol = Solution(station=[solver.Value(st[i]) for i in inst.tasks],
                       start=[solver.Value(start[i]) for i in inst.tasks])
        res.solution, res.peak = sol, compute_peak(inst, sol)
        res.status = OPTIMAL if status == cp_model.OPTIMAL else FEASIBLE
        res.lower_bound = int(solver.BestObjectiveBound())
    elif status == cp_model.INFEASIBLE:
        res.status = INFEASIBLE
    elif status == cp_model.UNKNOWN:
        res.lower_bound = int(solver.BestObjectiveBound())    # used by the hybrid method
    res.time = time.perf_counter() - t0
    return res


def solve_cplex_cp(inst: Instance, time_limit: float = 600.0, threads: int = 1,
                   method_name: str = "cplex-cp", **_) -> SolveResult:
    """Interval a_i with optional alternatives a_{i,s}; noOverlap per station;
    Σ_s s·presenceOf(a_{i,s}) ≤ Σ_s s·presenceOf(a_{j,s}) and endBeforeStart(a_{i,s}, a_{j,s})
    for i≺j; Σ_i pulse(a_i, w_i) ≤ W, minimize W."""
    from docplex.cp.model import CpoModel

    t0 = time.perf_counter()
    win, lb, ub = station_windows(inst), lower_bound(inst), upper_bound(inst)
    md = CpoModel(name=inst.name)
    a = [md.interval_var(start=(0, inst.c - inst.t[i]), end=(inst.t[i], inst.c), size=inst.t[i],
                         name=f"a{i}") for i in inst.tasks]
    alt = {(i, s): md.interval_var(size=inst.t[i], optional=True, name=f"a{i}_{s}")
           for i in inst.tasks for s in range(win[i][0], win[i][1] + 1)}
    for i in inst.tasks:
        md.add(md.alternative(a[i], [alt[i, s] for s in range(win[i][0], win[i][1] + 1)]))
    for s in inst.stations:
        ivs = [alt[i, s] for i in inst.tasks if (i, s) in alt]
        if len(ivs) > 1:
            md.add(md.no_overlap(ivs))

    def station_expr(i):
        return md.sum(s * md.presence_of(alt[i, s]) for s in range(win[i][0], win[i][1] + 1))

    for i, j in inst.prec:
        md.add(station_expr(i) <= station_expr(j))
        for s in inst.stations:
            if (i, s) in alt and (j, s) in alt:
                md.add(md.end_before_start(alt[i, s], alt[j, s]))
    W = md.integer_var(lb, ub, name="W")
    md.add(md.sum(md.pulse(a[i], inst.w[i]) for i in inst.tasks) <= W)
    md.add(md.minimize(W))
    heur = cached_heuristic_solution(inst)
    if heur is not None:
        sp = md.create_empty_solution()
        for i in inst.tasks:
            sp.add_interval_var_solution(a[i], presence=True, start=heur.start[i], size=inst.t[i])
            for s in range(win[i][0], win[i][1] + 1):
                present = heur.station[i] == s
                sp.add_interval_var_solution(alt[i, s], presence=present,
                                             start=heur.start[i] if present else None,
                                             size=inst.t[i] if present else None)
        sp.add_integer_var_solution(W, compute_peak(inst, heur))
        md.set_starting_point(sp)
    build_time = time.perf_counter() - t0

    r = md.solve(TimeLimit=max(1.0, time_limit - build_time), Workers=threads, LogVerbosity="Quiet")
    res = SolveResult(method=method_name, instance=inst.name,
                      stats={"build_time": round(build_time, 3), "threads": threads,
                             "solver_status": r.get_solve_status()})
    if r.is_solution():
        station, start = [], []
        for i in inst.tasks:
            for s in range(win[i][0], win[i][1] + 1):
                v = r.get_var_solution(alt[i, s])
                if v.is_present():
                    station.append(s)
                    start.append(v.get_start())
                    break
        sol = Solution(station=station, start=start)
        res.solution, res.peak = sol, compute_peak(inst, sol)
        res.status = OPTIMAL if r.get_solve_status() == "Optimal" else FEASIBLE
        bounds = r.get_objective_bounds()
        res.lower_bound = res.peak if res.status == OPTIMAL else (int(bounds[0]) if bounds else None)
    elif r.get_solve_status() == "Infeasible":
        res.status = INFEASIBLE
    res.time = time.perf_counter() - t0
    return res
