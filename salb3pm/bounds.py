"""Bounds on the optimal power peak and precedence-based preprocessing.

Lower bounds (each valid for every feasible solution):
  * task       = max_i w_i                          every task runs at some period
  * energy     = ceil(sum_i w_i t_i / c)           total energy spread over c periods
  * compulsory = max_t sum{ w_i : c - t_i <= t <= t_i - 1 }
                 a task started anywhere in [0, c - t_i] is always active on
                 [c - t_i, t_i - 1] (its compulsory part, non-empty iff 2 t_i > c)
  * energetic  = max_{0<=a<b<=c} ceil( sum_i w_i * minov_i(a, b) / (b - a) )
                 minov_i(a, b) = least overlap of task i with [a, b) over its starts
                 0..c-t_i, attained at s = 0 or s = c - t_i. Generalizes energy (a=0,
                 b=c) and compulsory (b = a+1); skipped when n*c^2 > ENERGETIC_MAX_WORK
Upper bounds:
  * m_largest  = sum of the m largest w_i           at most one active task per station
  * heuristic  = peak of the solution of heuristic.py (None if it finds none)

Station windows (classical SALBP bounds): task j and all its transitive predecessors
must fit into stations <= station(j), so station(j) >= ceil((t_j + sum_{pred*} t)/c) - 1
(0-indexed); symmetrically with successors for the latest station.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Set, Tuple

import numpy as np

from .instance import Instance

ENERGETIC_MAX_WORK = 5 * 10**8


def _topological_order(adj: List[List[int]]) -> List[int]:
    n = len(adj)
    indeg = [0] * n
    for v in range(n):
        for u in adj[v]:
            indeg[u] += 1
    stack = [v for v in range(n) if indeg[v] == 0]
    order: List[int] = []
    while stack:
        v = stack.pop()
        order.append(v)
        for u in adj[v]:
            indeg[u] -= 1
            if indeg[u] == 0:
                stack.append(u)
    if len(order) != n:
        raise ValueError("precedence graph contains a cycle")
    return order


def transitive_closure(adj: List[List[int]]) -> List[Set[int]]:
    """reach[v] = all nodes reachable from v (excluding v) in a DAG."""
    reach: List[Set[int]] = [set() for _ in adj]
    for v in reversed(_topological_order(adj)):
        for u in adj[v]:
            reach[v].add(u)
            reach[v] |= reach[u]
    return reach


def _ceil_div(a: int, b: int) -> int:
    return -(-a // b)


def station_windows(inst: Instance) -> List[Tuple[int, int]]:
    """(earliest, latest) feasible station of each task, 0-indexed, inclusive."""
    succ_all = transitive_closure(inst.successors())
    pred_all = transitive_closure(inst.predecessors())
    windows = []
    for j in inst.tasks:
        head = inst.t[j] + sum(inst.t[p] for p in pred_all[j])
        tail = inst.t[j] + sum(inst.t[s] for s in succ_all[j])
        e = _ceil_div(head, inst.c) - 1
        l = inst.m - _ceil_div(tail, inst.c)
        if e > l:
            raise ValueError(f"{inst.name}: task {j} has an empty station window [{e}, {l}]")
        windows.append((e, l))
    return windows


def lower_bounds(inst: Instance) -> Dict[str, int]:
    lb_task = max(inst.w)
    lb_energy = _ceil_div(sum(w * t for w, t in zip(inst.w, inst.t)), inst.c)
    compulsory = [0] * inst.c
    for i in inst.tasks:
        for tau in range(inst.c - inst.t[i], inst.t[i]):
            compulsory[tau] += inst.w[i]
    lb_comp = max(compulsory)
    lb_en = energetic_bound(inst)
    return {"task": lb_task, "energy": lb_energy, "compulsory": lb_comp, "energetic": lb_en,
            "best": max(lb_task, lb_energy, lb_comp, lb_en)}


def energetic_bound(inst: Instance) -> int:
    """Energetic reasoning bound (see module docstring); 0 when skipped."""
    c = inst.c
    if inst.n * c * c > ENERGETIC_MAX_WORK:
        return 0
    t = np.array(inst.t, dtype=np.int64)[:, None]
    w = np.array(inst.w, dtype=np.int64)
    late = c - t                                         # latest start of each task
    best = 0
    for a in range(c):
        b = np.arange(a + 1, c + 1, dtype=np.int64)[None, :]
        ov_left = np.clip(np.minimum(t, b) - a, 0, None)                     # start at 0
        ov_right = np.clip(np.minimum(late + t, b) - np.maximum(late, a), 0, None)  # start at c-t
        energy = w @ np.minimum(ov_left, ov_right)
        width = b[0] - a
        best = max(best, int((-(-energy // width)).max()))
    return best


def lower_bound(inst: Instance) -> int:
    return lower_bounds(inst)["best"]


def upper_bounds(inst: Instance) -> Dict[str, Optional[int]]:
    from .heuristic import cached_heuristic_solution
    from .solution import compute_peak

    m_largest = sum(sorted(inst.w, reverse=True)[: inst.m])
    sol = cached_heuristic_solution(inst)
    heur = compute_peak(inst, sol) if sol is not None else None
    return {"m_largest": m_largest, "heuristic": heur,
            "best": m_largest if heur is None else min(m_largest, heur)}


def upper_bound(inst: Instance) -> int:
    return upper_bounds(inst)["best"]
