from __future__ import annotations

import sys

import csv
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

from salb3pm.bounds import energetic_bound, lower_bounds, upper_bounds
from salb3pm.graph import station_windows
from salb3pm.instance import Instance, load_instance, parse_in2
from salb3pm.solution import Solution, VerificationError, verify

EX_PY = ROOT / "data" / "instances" / "examples" / "EX-PY.json"


def _rejects(inst: Instance, sol: Solution) -> bool:
    try:
        verify(inst, sol)
    except VerificationError:
        return True
    return False


def test_bounds_example():
    inst = load_instance(EX_PY)
    lb = lower_bounds(inst)
    assert lb["task"] == 4
    assert lb["energy"] == -(-(5 * 4 + 2 * 4 + 3 * 2 + 3 * 4) // 5)
    assert lb["energetic"] >= max(lb["energy"], lb["compulsory"])
    assert lb["best"] <= 10 <= upper_bounds(inst)["best"]
    assert upper_bounds(inst)["m_largest"] == 12


def test_energetic_generalizes_compulsory():

    inst = Instance(name="comp", n=2, m=2, c=6, t=[4, 1], w=[7, 3], prec=[])
    lb = lower_bounds(inst)
    assert lb["compulsory"] == 7
    assert energetic_bound(inst) >= 7


def test_station_windows_chain():

    inst = Instance(name="chain", n=3, m=3, c=4, t=[4, 4, 4], w=[1, 1, 1], prec=[(0, 1), (1, 2)])
    assert station_windows(inst) == [(0, 0), (1, 1), (2, 2)]


def test_verify_accepts_optimum():
    inst = load_instance(EX_PY)

    sol = Solution(station=[0, 1, 1, 2], start=[0, 0, 2, 2])
    assert verify(inst, sol) == 10


def test_verify_rejects():
    inst = load_instance(EX_PY)
    good = Solution(station=[0, 1, 1, 2], start=[0, 0, 2, 2])
    bad = [
        Solution(station=[0, 1, 1], start=[0, 0, 2]),
        Solution(station=[0, 1, 1, 3], start=[0, 0, 2, 2]),
        Solution(station=[0, 1, 1, 2], start=[0, 0, 3, 2]),
        Solution(station=[1, 0, 1, 2], start=[0, 0, 2, 2]),
        Solution(station=[0, 1, 1, 2], start=[0, 2, 0, 2]),
        Solution(station=[0, 1, 1, 1], start=[0, 0, 2, 2]),
    ]
    assert not _rejects(inst, good)
    for k, sol in enumerate(bad):
        assert _rejects(inst, sol), f"case {k} accepted"


def test_parse_in2_matches_instances():
    with open(ROOT / "data" / "instances" / "catalog.csv", newline="") as f:
        rows = {r["name"]: r for r in csv.DictReader(f)}
    for name in ("MERTENS-1", "BUXEY-1", "ROSZIEG-1"):
        inst = load_instance(ROOT / "data" / "instances" / f"{name}.json")
        times, prec = parse_in2(ROOT / "data" / "raw" / "salbp1" / inst.meta["source_file"])
        assert times == inst.t and [tuple(p) for p in prec] == inst.prec
        assert int(rows[name]["c"]) == inst.c and int(rows[name]["m"]) == inst.m


def test_generation_is_reproducible():
    for name in ("MERTENS-1", "SAWYER30-4", "ARC111-1"):
        inst = load_instance(ROOT / "data" / "instances" / f"{name}.json")
        lo, hi = inst.meta["w_range"]
        rng = random.Random(f"{inst.meta['seed']}:{name}")
        assert inst.w == [rng.randint(lo, hi) for _ in inst.t]


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for fn in tests:
        fn()
    print(f"OK: {len(tests)} phép kiểm tra")
