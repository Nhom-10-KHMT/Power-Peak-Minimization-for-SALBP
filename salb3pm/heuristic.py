"""Randomized constructive heuristic: a feasible solution used as an upper bound on the peak.

1. Station packing (SALBP-1 style, station-oriented): open stations 0..m-1 in turn and
   fill each with available tasks (all predecessors already placed) that still fit into
   the cycle time, picking by positional weight t_i + Σ_{succ*} t perturbed by noise.
   Fails if tasks remain after station m-1.
2. Scheduling: tasks of a station run in packing order (precedence-compatible). Each
   task gets the start in [end of previous task, latest start leaving room for the rest]
   that minimizes the peak of the power profile built so far. A few passes re-place one
   station at a time against the profile of all other stations.

Deterministic for a given seed: the number of restarts depends only on the instance
(default_tries); an optional `time_budget` cap exists but is off by default, because a
clock-based stop would make the upper bound depend on the machine load.
"""

from __future__ import annotations

import random
import time
from typing import List, Optional

from .graph import transitive_closure
from .instance import Instance
from .solution import Solution, compute_peak


def _pack(inst: Instance, prio: List[float], rng: random.Random, noise: float) -> Optional[List[List[int]]]:
    pred = inst.predecessors()
    succ = inst.successors()
    missing = [len(p) for p in pred]
    avail = {i for i in inst.tasks if missing[i] == 0}
    stations: List[List[int]] = []
    placed = 0
    for _ in inst.stations:
        load, cur = 0, []
        while True:
            cand = [i for i in avail if load + inst.t[i] <= inst.c]
            if not cand:
                break
            i = max(cand, key=lambda j: prio[j] * (1.0 + noise * rng.random()))
            avail.discard(i)
            cur.append(i)
            load += inst.t[i]
            placed += 1
            for j in succ[i]:
                missing[j] -= 1
                if missing[j] == 0:
                    avail.add(j)
        stations.append(cur)
        if placed == inst.n:
            return stations
    return None


def _place_station(inst: Instance, tasks: List[int], prof: List[int], start: List[int]) -> None:
    """Choose start times for one station's sequence against profile `prof` (updated in place)."""
    rest = sum(inst.t[i] for i in tasks)
    t0 = 0
    for i in tasks:
        ti, wi = inst.t[i], inst.w[i]
        latest = inst.c - rest
        best_s, best_v = t0, None
        for s in range(t0, latest + 1):
            v = max(prof[s:s + ti]) + wi
            if best_v is None or v < best_v:
                best_s, best_v = s, v
        start[i] = best_s
        for tau in range(best_s, best_s + ti):
            prof[tau] += wi
        t0 = best_s + ti
        rest -= ti


def _schedule(inst: Instance, stations: List[List[int]], passes: int = 3) -> Solution:
    station = [0] * inst.n
    start = [0] * inst.n
    for k, tasks in enumerate(stations):
        for i in tasks:
            station[i] = k
    prof = [0] * inst.c
    order = sorted(range(len(stations)), key=lambda k: -sum(inst.w[i] * inst.t[i] for i in stations[k]))
    for k in order:
        _place_station(inst, stations[k], prof, start)
    for _ in range(passes):
        for k in order:
            for i in stations[k]:
                for tau in range(start[i], start[i] + inst.t[i]):
                    prof[tau] -= inst.w[i]
            _place_station(inst, stations[k], prof, start)
    return Solution(station=station, start=start)


WORK_PER_RUN = 2 * 10**7   # n*c budget of all restarts together: 100 restarts up to n*c = 2e5


def default_tries(inst: Instance) -> int:
    """Number of restarts, a function of the instance only (never of the clock), so that the
    heuristic upper bound is reproducible: 100 for every instance with n*c <= 2e5 (all
    instances used in the experiments), fewer for the huge ones (at least 5)."""
    return max(5, min(100, WORK_PER_RUN // (inst.n * inst.c)))


def heuristic_solution(inst: Instance, seed: int = 0, tries: Optional[int] = None,
                       time_budget: Optional[float] = None) -> Optional[Solution]:
    """Best solution over `tries` restarts (default: default_tries). `time_budget` (seconds)
    is an optional extra cap; it makes the result depend on the machine, so it is off by
    default."""
    if tries is None:
        tries = default_tries(inst)
    succ_all = transitive_closure(inst.successors())
    prio = [inst.t[i] + sum(inst.t[j] for j in succ_all[i]) for i in inst.tasks]
    rng = random.Random(seed)
    best, best_peak = None, None
    t_end = time.perf_counter() + time_budget if time_budget is not None else None
    for k in range(tries):
        stations = _pack(inst, prio, rng, noise=0.0 if k == 0 else 0.5)
        if stations is not None:
            sol = _schedule(inst, stations)
            p = compute_peak(inst, sol)
            if best_peak is None or p < best_peak:
                best, best_peak = sol, p
        if t_end is not None and time.perf_counter() > t_end:
            break
    return best


_CACHE: dict = {}


def cached_heuristic_solution(inst: Instance) -> Optional[Solution]:
    """heuristic_solution with default parameters, computed once per instance and process."""
    key = (inst.name, inst.m, inst.c, tuple(inst.t), tuple(inst.w), tuple(inst.prec))
    if key not in _CACHE:
        _CACHE[key] = heuristic_solution(inst)
    return _CACHE[key]


def clear_heuristic_cache() -> None:
    _CACHE.clear()
