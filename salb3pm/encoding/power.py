from __future__ import annotations

from typing import Dict, List

from pysat.formula import IDPool
from pysat.pb import EncType, PBEnc

PB_ENCODINGS = {
    "binmerge": EncType.binmerge,
    "seqcounter": EncType.seqcounter,
    "sortnetwrk": EncType.sortnetwrk,
    "adder": EncType.adder,
    "bdd": EncType.bdd,
    "best": EncType.best,
}


def _pb_leq(lits: List[int], weights: List[int], bound: int, pool: IDPool, enc: str) -> List[List[int]]:
    if sum(weights) <= bound:
        return []
    return PBEnc.leq(lits=lits, weights=weights, bound=bound, vpool=pool,
                     encoding=PB_ENCODINGS[enc]).clauses


class UnaryPeak:
    def __init__(self, enc, lb: int, ub: int, pb: str = "binmerge") -> None:
        self.lb, self.ub = lb, ub
        pool = enc.pool
        self.U: Dict[int, int] = {k: pool.id(("U", k)) for k in range(lb + 1, ub + 1)}
        self.clauses: List[List[int]] = []
        for k in range(lb + 1, ub):
            self.clauses.append([-self.U[k + 1], self.U[k]])
        neg_u = [-self.U[k] for k in range(lb + 1, ub + 1)]
        for t in enc.inst.periods:
            a, w = enc.active_literals(t)
            self.clauses += _pb_leq(a + neg_u, w + [1] * len(neg_u), ub, pool, pb)

    def at_most(self, k: int) -> List[int]:
        return [-self.U[k + 1]]

    def soft(self) -> List[tuple]:
        return [([-u], 1) for u in self.U.values()]

    def value(self, model: List[int]) -> int:
        true = {lit for lit in model if lit > 0}
        return self.lb + sum(1 for u in self.U.values() if u in true)


class BinaryPeak:
    def __init__(self, enc, lb: int, ub: int, pb: str = "binmerge") -> None:
        self.lb, self.ub = lb, ub
        pool = enc.pool
        self.L = max(ub.bit_length() - 1, 0)
        self.b: List[int] = [pool.id(("b", j)) for j in range(self.L + 1)]
        pw = [1 << j for j in range(self.L + 1)]
        cap = (1 << (self.L + 1)) - 1
        self.clauses: List[List[int]] = []
        neg_b = [-x for x in self.b]
        for t in enc.inst.periods:
            a, w = enc.active_literals(t)
            self.clauses += _pb_leq(a + neg_b, w + pw, cap, pool, pb)
        if lb > 0:
            self.clauses += PBEnc.geq(lits=self.b, weights=pw, bound=lb, vpool=pool,
                                      encoding=PB_ENCODINGS[pb]).clauses

    def soft(self) -> List[tuple]:
        return [([-x], 1 << j) for j, x in enumerate(self.b)]

    def value(self, model: List[int]) -> int:
        true = {lit for lit in model if lit > 0}
        return sum(1 << j for j, x in enumerate(self.b) if x in true)
