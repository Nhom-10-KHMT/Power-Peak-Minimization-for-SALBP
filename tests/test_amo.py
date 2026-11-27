"""Brute-force check of every AMO/EO encoding: projected onto the original literals, the
clauses must allow exactly the assignments with at most one (resp. exactly one) true lit.

Run with `python -m pytest tests/test_amo.py` or `python tests/test_amo.py`.
"""

from __future__ import annotations

import sys

import itertools


from pysat.formula import IDPool
from pysat.solvers import Solver

from salb3pm.encoding.amo import AMO_ENCODINGS, at_most_one, exactly_one

MAX_K = 8


def _check(encoding: str, k: int, exact: bool) -> None:
    lits = list(range(1, k + 1))
    pool = IDPool(start_from=k + 1)
    clauses = (exactly_one if exact else at_most_one)(lits, pool, encoding)
    with Solver(name="cd19", bootstrap_with=clauses) as s:
        for bits in itertools.product((False, True), repeat=k):
            assumptions = [x if b else -x for x, b in zip(lits, bits)]
            ones = sum(bits)
            expected = ones == 1 if exact else ones <= 1
            got = s.solve(assumptions=assumptions)
            assert got == expected, (f"{encoding} {'EO' if exact else 'AMO'} k={k}: "
                                     f"assignment {bits} -> {got}, expected {expected}")


def test_amo_all_encodings():
    for encoding in AMO_ENCODINGS:
        for k in range(1, MAX_K + 1):
            _check(encoding, k, exact=False)


def test_eo_all_encodings():
    for encoding in AMO_ENCODINGS:
        for k in range(1, MAX_K + 1):
            _check(encoding, k, exact=True)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    test_amo_all_encodings()
    test_eo_all_encodings()
    print(f"OK: {len(AMO_ENCODINGS)} mã hóa, k = 1..{MAX_K}, AMO và EO")
