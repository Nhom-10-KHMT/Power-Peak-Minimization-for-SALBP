"""Solution representation and an independent verifier.

Every solver output must pass `verify` before it is counted as solved.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List

from .instance import Instance


class VerificationError(Exception):
    pass


@dataclass
class Solution:
    station: List[int]   # station[i] in 0..m-1
    start: List[int]     # start[i] in 0..c-t_i

    def to_dict(self) -> dict:
        return {"station": list(self.station), "start": list(self.start)}

    @classmethod
    def from_dict(cls, d: dict) -> "Solution":
        return cls(station=list(d["station"]), start=list(d["start"]))


def power_profile(inst: Instance, sol: Solution) -> List[int]:
    """Total power drawn in each period 0..c-1."""
    prof = [0] * inst.c
    for i in inst.tasks:
        for tau in range(sol.start[i], sol.start[i] + inst.t[i]):
            prof[tau] += inst.w[i]
    return prof


def compute_peak(inst: Instance, sol: Solution) -> int:
    return max(power_profile(inst, sol))


def verify(inst: Instance, sol: Solution) -> int:
    """Check feasibility and return the power peak; raise VerificationError otherwise."""
    if len(sol.station) != inst.n or len(sol.start) != inst.n:
        raise VerificationError("solution length does not match n")
    for i in inst.tasks:
        if not 0 <= sol.station[i] < inst.m:
            raise VerificationError(f"task {i}: station {sol.station[i]} out of range")
        if not 0 <= sol.start[i] <= inst.c - inst.t[i]:
            raise VerificationError(f"task {i}: start {sol.start[i]} outside [0, {inst.c - inst.t[i]}]")
    for i, j in inst.prec:
        si, sj = sol.station[i], sol.station[j]
        if si > sj:
            raise VerificationError(f"precedence {i}<{j}: station {si} > {sj}")
        if si == sj and sol.start[i] + inst.t[i] > sol.start[j]:
            raise VerificationError(f"precedence {i}<{j} on station {si}: {i} ends after {j} starts")
    by_station: List[List[int]] = [[] for _ in inst.stations]
    for i in inst.tasks:
        by_station[sol.station[i]].append(i)
    for k, tasks in enumerate(by_station):
        tasks.sort(key=lambda i: sol.start[i])
        for a, b in zip(tasks, tasks[1:]):
            if sol.start[a] + inst.t[a] > sol.start[b]:
                raise VerificationError(f"station {k}: tasks {a} and {b} overlap")
    return compute_peak(inst, sol)
