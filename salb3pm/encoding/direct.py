"""Direct CNF encoding of the SALB3PM feasibility constraints (report §3.2).

Variables (only created inside the preprocessing windows, which is equivalent to
adding the unit clauses Φ_pre):
  X[i,s]  task i is assigned to station s          s in [E_i, L_i]
  B[i,t]  task i starts at period t                t in T^i = {0..c-t_i}
  A[i,t]  task i is active at period t             t in T

Clauses (numbers refer to report/main.tex):
  (12) EO_s X[i,s]                         (13) ¬X[i,s1] ∨ ¬X[j,s2], i≺j, s1>s2
  (14) EO_t B[i,t]                         (15) ¬B[i,t] ∨ A[i,t+ε], 0≤ε<t_i
  (16) ¬A[i,t] ∨ ⋁_{t-t_i<τ≤t} B[i,τ]      (17) ¬X[i,s] ∨ ¬X[j,s] ∨ ¬A[i,t] ∨ ¬A[j,t], i<j
  (18) ¬X[i,s] ∨ ¬X[j,s] ∨ ¬B[i,t1] ∨ ¬B[j,t2], i≺j, t1>t2
The cycle-time constraint needs no clause: time windows and (17) imply it.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from pysat.formula import IDPool

from ..bounds import station_windows
from ..instance import Instance
from ..solution import Solution
from .amo import exactly_one


class DirectEncoding:
    def __init__(self, inst: Instance, amo: str = "seqcounter", use_windows: bool = True) -> None:
        self.inst = inst
        self.amo = amo
        self.pool = IDPool()
        self.windows = station_windows(inst) if use_windows else [(0, inst.m - 1)] * inst.n
        self.clauses: List[List[int]] = []
        self.X: Dict[Tuple[int, int], int] = {}
        self.B: Dict[Tuple[int, int], int] = {}
        self.A: Dict[Tuple[int, int], int] = {}
        self._build()

    # ------------------------------------------------------------------ variables
    def stations_of(self, i: int) -> range:
        e, l = self.windows[i]
        return range(e, l + 1)

    def common_stations(self, i: int, j: int) -> range:
        return range(max(self.windows[i][0], self.windows[j][0]),
                     min(self.windows[i][1], self.windows[j][1]) + 1)

    def _build(self) -> None:
        inst, v = self.inst, self.pool.id
        for i in inst.tasks:
            for s in self.stations_of(i):
                self.X[i, s] = v(("X", i, s))
            for t in inst.start_window(i):
                self.B[i, t] = v(("B", i, t))
            for t in inst.periods:
                self.A[i, t] = v(("A", i, t))
        add = self.clauses.append

        for i in inst.tasks:                                            # (12), (14)
            self.clauses += exactly_one([self.X[i, s] for s in self.stations_of(i)], self.pool, self.amo)
            self.clauses += exactly_one([self.B[i, t] for t in inst.start_window(i)], self.pool, self.amo)

        for i, j in inst.prec:                                          # (13)
            for s1 in self.stations_of(i):
                for s2 in self.stations_of(j):
                    if s1 > s2:
                        add([-self.X[i, s1], -self.X[j, s2]])

        for i in inst.tasks:                                            # (15), (16)
            ti = inst.t[i]
            for t in inst.start_window(i):
                for eps in range(ti):
                    add([-self.B[i, t], self.A[i, t + eps]])
            for t in inst.periods:
                starts = [self.B[i, tau] for tau in range(max(0, t - ti + 1), min(t, inst.c - ti) + 1)]
                add([-self.A[i, t]] + starts)

        for i in inst.tasks:                                            # (17)
            for j in range(i + 1, inst.n):
                for s in self.common_stations(i, j):
                    xi, xj = self.X[i, s], self.X[j, s]
                    for t in inst.periods:
                        add([-xi, -xj, -self.A[i, t], -self.A[j, t]])

        for i, j in inst.prec:                                          # (18)
            for s in self.common_stations(i, j):
                xi, xj = self.X[i, s], self.X[j, s]
                for t1 in inst.start_window(i):
                    for t2 in inst.start_window(j):
                        if t2 >= t1:
                            break
                        add([-xi, -xj, -self.B[i, t1], -self.B[j, t2]])

    # ------------------------------------------------------------------ decoding
    def decode(self, model: List[int]) -> Solution:
        true = {lit for lit in model if lit > 0}
        station = [next(s for s in self.stations_of(i) if self.X[i, s] in true) for i in self.inst.tasks]
        start = [next(t for t in self.inst.start_window(i) if self.B[i, t] in true) for i in self.inst.tasks]
        return Solution(station=station, start=start)

    def active_literals(self, t: int) -> Tuple[List[int], List[int]]:
        """(literals A[i,t], weights w_i) of every task that can be active at period t."""
        return [self.A[i, t] for i in self.inst.tasks], list(self.inst.w)

    @property
    def n_vars(self) -> int:
        return self.pool.top

    def size(self, extra: Optional[List[List[int]]] = None) -> Dict[str, int]:
        return {"n_vars": self.pool.top, "n_clauses": len(self.clauses) + len(extra or [])}
