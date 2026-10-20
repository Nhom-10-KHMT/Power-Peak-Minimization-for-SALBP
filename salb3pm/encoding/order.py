"""Order-encoding variant of the SALB3PM feasibility constraints (report §3.3).

Variables (0-indexed stations, windows from preprocessing):
  Y[i,s] ⇔ station(i) ≥ s     s ∈ [E_i, L_i+1], Y[i,E_i] true, Y[i,L_i+1] false
  X[i,s] ⇔ Y[i,s] ∧ ¬Y[i,s+1] (station(i) = s)
  G[i,t] ⇔ start(i) ≥ t       t ∈ [0, c-t_i+1], G[i,0] true, G[i,c-t_i+1] false
  A[i,t] ⇔ G[i,t-t_i+1] ∧ ¬G[i,t+1]  (task i active at t)
  Q[i,j]  "i and j are on the same station" (only the direction X∧X → Q is needed)

Clauses (report numbering):
  (19) Y[i,E_i], ¬Y[i,L_i+1], ¬Y[i,s+1] ∨ Y[i,s]      (20) X[i,s] ↔ Y[i,s] ∧ ¬Y[i,s+1]
  (21) ¬Y[i,s] ∨ Y[j,s]  for i≺j                       (22) G[i,0], ¬G[i,c-t_i+1], ¬G[i,t+1] ∨ G[i,t]
  (23) A[i,t] ↔ G[i,t-t_i+1] ∧ ¬G[i,t+1]               (24) ¬X[i,s] ∨ ¬X[j,s] ∨ Q[i,j]
  (25) ¬Q[i,j] ∨ ¬A[i,t] ∨ ¬A[j,t]                      (26) ¬Q[i,j] ∨ ¬G[i,t] ∨ G[j,t+t_i]  for i≺j
Literals outside the represented ranges are constants and are simplified away.
Same interface as DirectEncoding (pool, clauses, A, decode, active_literals).
"""

from __future__ import annotations

from typing import Dict, List, Tuple, Union

from pysat.formula import IDPool

from ..bounds import station_windows
from ..instance import Instance
from ..solution import Solution

Lit = Union[int, bool]


class OrderEncoding:
    def __init__(self, inst: Instance, use_windows: bool = True, **_) -> None:
        self.inst = inst
        self.pool = IDPool()
        self.windows = station_windows(inst) if use_windows else [(0, inst.m - 1)] * inst.n
        self.clauses: List[List[int]] = []
        self.Y: Dict[Tuple[int, int], int] = {}
        self.X: Dict[Tuple[int, int], int] = {}
        self.G: Dict[Tuple[int, int], int] = {}
        self.A: Dict[Tuple[int, int], int] = {}
        self.Q: Dict[Tuple[int, int], int] = {}
        self._build()

    # ------------------------------------------------------------ constant-aware literals
    def y(self, i: int, s: int) -> Lit:
        e, l = self.windows[i]
        if s <= e:
            return True
        if s > l:
            return False
        return self.Y[i, s]

    def g(self, i: int, t: int) -> Lit:
        if t <= 0:
            return True
        if t > self.inst.c - self.inst.t[i]:
            return False
        return self.G[i, t]

    def _add(self, lits: List[Lit]) -> None:
        """Add a clause given literals that may be the constants True/False."""
        clause = []
        for x in lits:
            if x is True:
                return
            if x is not False:
                clause.append(x)
        self.clauses.append(clause)

    @staticmethod
    def _neg(x: Lit) -> Lit:
        return (not x) if isinstance(x, bool) else -x

    def _iff_and_not(self, a: int, b: Lit, d: Lit) -> None:
        """a ↔ b ∧ ¬d."""
        n = self._neg
        self._add([-a, b])
        self._add([-a, n(d)])
        self._add([a, n(b), d])

    def common_stations(self, i: int, j: int) -> range:
        return range(max(self.windows[i][0], self.windows[j][0]),
                     min(self.windows[i][1], self.windows[j][1]) + 1)

    # ------------------------------------------------------------ construction
    def _build(self) -> None:
        inst, v, n = self.inst, self.pool.id, self._neg
        for i in inst.tasks:
            e, l = self.windows[i]
            for s in range(e + 1, l + 1):
                self.Y[i, s] = v(("Y", i, s))
            for s in range(e, l + 1):
                self.X[i, s] = v(("X", i, s))
            for t in range(1, inst.c - inst.t[i] + 1):
                self.G[i, t] = v(("G", i, t))
            for t in inst.periods:
                self.A[i, t] = v(("A", i, t))

        for i in inst.tasks:
            e, l = self.windows[i]
            for s in range(e, l + 1):                                       # (19), (20)
                self._add([n(self.y(i, s + 1)), self.y(i, s)])
                self._iff_and_not(self.X[i, s], self.y(i, s), self.y(i, s + 1))
            for t in range(0, inst.c - inst.t[i] + 1):                      # (22)
                self._add([n(self.g(i, t + 1)), self.g(i, t)])
            for t in inst.periods:                                          # (23)
                self._iff_and_not(self.A[i, t], self.g(i, t - inst.t[i] + 1), self.g(i, t + 1))

        for i, j in inst.prec:                                              # (21)
            for s in range(self.windows[i][0] + 1, self.windows[i][1] + 1):
                self._add([n(self.y(i, s)), self.y(j, s)])

        prec_pairs = {(min(i, j), max(i, j)) for i, j in inst.prec}
        for i in inst.tasks:
            for j in range(i + 1, inst.n):
                common = self.common_stations(i, j)
                if not common:
                    continue
                q = self.Q[i, j] = v(("Q", i, j))
                for s in common:                                            # (24)
                    self._add([-self.X[i, s], -self.X[j, s], q])
                if (i, j) in prec_pairs:
                    continue          # (26) already forbids overlap of i≺j on one station
                for t in inst.periods:                                      # (25)
                    self._add([-q, -self.A[i, t], -self.A[j, t]])

        for i, j in inst.prec:                                              # (26)
            if not self.common_stations(i, j):
                continue
            q = self.Q[min(i, j), max(i, j)]
            for t in range(0, inst.c - inst.t[i] + 1):
                self._add([-q, n(self.g(i, t)), self.g(j, t + inst.t[i])])

    # ------------------------------------------------------------ decoding
    def decode(self, model: List[int]) -> Solution:
        true = {lit for lit in model if lit > 0}

        def val(x: Lit) -> bool:
            return x if isinstance(x, bool) else x in true

        inst = self.inst
        station = [max(s for s in range(self.windows[i][0], self.windows[i][1] + 1) if val(self.y(i, s)))
                   for i in inst.tasks]
        start = [max(t for t in inst.start_window(i) if val(self.g(i, t))) for i in inst.tasks]
        return Solution(station=station, start=start)

    def active_literals(self, t: int):
        return [self.A[i, t] for i in self.inst.tasks], list(self.inst.w)
