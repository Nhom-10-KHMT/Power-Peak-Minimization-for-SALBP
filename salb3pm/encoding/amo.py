"""Exactly-one constraints EO(L) = ALO(L) ∧ AMO(L) with a selectable AMO encoding.

PySAT CardEnc encodings: pairwise, seqcounter, bitwise (binary), ladder, totalizer,
sortnetwrk, cardnetwrk, mtotalizer, kmtotalizer. Commander and product are not part of
PySAT and will be implemented here (see `_commander`, `_product`).
"""

from __future__ import annotations

import math
from typing import List

from pysat.card import CardEnc, EncType
from pysat.formula import IDPool

PYSAT_AMO = {
    "pairwise": EncType.pairwise,
    "seqcounter": EncType.seqcounter,
    "bitwise": EncType.bitwise,
    "ladder": EncType.ladder,
    "totalizer": EncType.totalizer,
    "sortnetwrk": EncType.sortnetwrk,
    "cardnetwrk": EncType.cardnetwrk,
    "mtotalizer": EncType.mtotalizer,
    "kmtotalizer": EncType.kmtotalizer,
}
AMO_ENCODINGS = list(PYSAT_AMO) + ["commander", "product"]


def at_most_one(lits: List[int], pool: IDPool, encoding: str) -> List[List[int]]:
    if len(lits) <= 1:
        return []
    if encoding in PYSAT_AMO:
        return CardEnc.atmost(lits=lits, bound=1, vpool=pool, encoding=PYSAT_AMO[encoding]).clauses
    if encoding == "commander":
        return _commander(lits, pool)
    if encoding == "product":
        return _product(lits, pool)
    raise ValueError(f"unknown AMO encoding: {encoding}")


def exactly_one(lits: List[int], pool: IDPool, encoding: str) -> List[List[int]]:
    if not lits:
        return [[]]                       # empty clause: unsatisfiable
    return [list(lits)] + at_most_one(lits, pool, encoding)


def _pairwise(lits: List[int]) -> List[List[int]]:
    return [[-a, -b] for k, a in enumerate(lits) for b in lits[k + 1:]]


def _commander(lits: List[int], pool: IDPool, group: int = 3) -> List[List[int]]:
    """Klieber & Kwon (2007): split L into groups G_1..G_g of size `group`, one commander c_j
    per group. AMO(G_j) pairwise, c_j <-> OR(G_j), then AMO(c_1..c_g) recursively."""
    if len(lits) <= group + 1:
        return _pairwise(lits)
    clauses: List[List[int]] = []
    commanders: List[int] = []
    for k in range(0, len(lits), group):
        g = lits[k:k + group]
        c = pool.id()
        commanders.append(c)
        clauses += _pairwise(g)
        clauses.append([-c] + g)                    # c -> OR(G)
        clauses += [[-x, c] for x in g]             # x -> c
    return clauses + _commander(commanders, pool, group)


def _product(lits: List[int], pool: IDPool) -> List[List[int]]:
    """Chen (2010): place L on a p x q grid (p = ceil(sqrt n), q = ceil(n/p)) with row
    variables u_r and column variables v_s; x_(r,s) -> u_r and x_(r,s) -> v_s, then
    AMO(u) and AMO(v) recursively. Two lits share a row and a column only if equal."""
    n = len(lits)
    if n <= 4:
        return _pairwise(lits)
    p = math.isqrt(n - 1) + 1
    q = -(-n // p)
    u = [pool.id() for _ in range(p)]
    v = [pool.id() for _ in range(q)]
    clauses: List[List[int]] = []
    for k, x in enumerate(lits):
        r, s = divmod(k, q)
        clauses += [[-x, u[r]], [-x, v[s]]]
    return clauses + _product(u, pool) + _product(v, pool)
