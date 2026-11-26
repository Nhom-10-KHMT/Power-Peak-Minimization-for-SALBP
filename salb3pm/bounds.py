from __future__ import annotations

from typing import Dict, Optional

import numpy as np

from .heuristic import cached_heuristic_solution
from .instance import Instance
from .solution import compute_peak

ENERGETIC_MAX_WORK = 5 * 10**8


def _ceil_div(a: int, b: int) -> int:
    return -(-a // b)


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
    c = inst.c
    if inst.n * c * c > ENERGETIC_MAX_WORK:
        return 0
    t = np.array(inst.t, dtype=np.int64)[:, None]
    w = np.array(inst.w, dtype=np.int64)
    late = c - t
    best = 0
    for a in range(c):
        b = np.arange(a + 1, c + 1, dtype=np.int64)[None, :]
        ov_left = np.clip(np.minimum(t, b) - a, 0, None)
        ov_right = np.clip(np.minimum(late + t, b) - np.maximum(late, a), 0, None)
        energy = w @ np.minimum(ov_left, ov_right)
        width = b[0] - a
        best = max(best, int((-(-energy // width)).max()))
    return best


def lower_bound(inst: Instance) -> int:
    return lower_bounds(inst)["best"]


def upper_bounds(inst: Instance) -> Dict[str, Optional[int]]:
    m_largest = sum(sorted(inst.w, reverse=True)[: inst.m])
    sol = cached_heuristic_solution(inst)
    heur = compute_peak(inst, sol) if sol is not None else None
    return {"m_largest": m_largest, "heuristic": heur,
            "best": m_largest if heur is None else min(m_largest, heur)}


def upper_bound(inst: Instance) -> int:
    return upper_bounds(inst)["best"]
