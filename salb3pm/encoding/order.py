from __future__ import annotations

from typing import Dict, List, Tuple, Union

from pysat.formula import IDPool

from ..graph import station_windows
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
        n = self._neg
        self._add([-a, b])
        self._add([-a, n(d)])
        self._add([a, n(b), d])

    def common_stations(self, i: int, j: int) -> range:
        return range(max(self.windows[i][0], self.windows[j][0]),
                     min(self.windows[i][1], self.windows[j][1]) + 1)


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
            for s in range(e, l + 1):
                self._add([n(self.y(i, s + 1)), self.y(i, s)])
                self._iff_and_not(self.X[i, s], self.y(i, s), self.y(i, s + 1))
            for t in range(0, inst.c - inst.t[i] + 1):
                self._add([n(self.g(i, t + 1)), self.g(i, t)])
            for t in inst.periods:
                self._iff_and_not(self.A[i, t], self.g(i, t - inst.t[i] + 1), self.g(i, t + 1))

        for i, j in inst.prec:
            for s in range(self.windows[i][0] + 1, self.windows[i][1] + 1):
                self._add([n(self.y(i, s)), self.y(j, s)])

        prec_pairs = {(min(i, j), max(i, j)) for i, j in inst.prec}
        for i in inst.tasks:
            for j in range(i + 1, inst.n):
                common = self.common_stations(i, j)
                if not common:
                    continue
                q = self.Q[i, j] = v(("Q", i, j))
                for s in common:
                    self._add([-self.X[i, s], -self.X[j, s], q])
                if (i, j) in prec_pairs:
                    continue
                for t in inst.periods:
                    self._add([-q, -self.A[i, t], -self.A[j, t]])

        for i, j in inst.prec:
            if not self.common_stations(i, j):
                continue
            q = self.Q[min(i, j), max(i, j)]
            for t in range(0, inst.c - inst.t[i] + 1):
                self._add([-q, n(self.g(i, t)), self.g(j, t + inst.t[i])])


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
