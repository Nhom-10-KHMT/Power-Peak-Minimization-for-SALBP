"""Generate SALB3PM instances from the Scholl (1993) SALBP-1 benchmark.

As in Zheng et al. (ICTAI 2024) and Py et al. (PoS 2024): precedence graph, task times
and cycle time c come from SALBP-1, m is the optimal SALBP-1 station count m* (or the
best known upper bound when m* is not proven), and w_i ~ U(5, 50) is drawn with a
per-instance deterministic seed. Instances of a graph are numbered by ascending c
(BUXEY-5 = Buxey with c = 41), matching the naming in Zheng et al.

Usage:  python scripts/gen_instances.py [--seed 2026]
"""

from __future__ import annotations

import argparse
import csv
import random
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from salb3pm.bounds import lower_bounds, upper_bounds  # noqa: E402
from salb3pm.instance import Instance, parse_in2  # noqa: E402

RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "instances"
W_MIN, W_MAX = 5, 50

# Size classes by n*c, the number of activity variables A[i,t].
SIZE_CLASSES = [("small", 1_000), ("medium", 5_000), ("large", 20_000)]


def size_class(n: int, c: int) -> str:
    for name, limit in SIZE_CLASSES:
        if n * c <= limit:
            return name
    return "huge"


def paper_examples() -> list:
    return [
        # Zheng et al. (2024), Fig. 1: optimum 9
        Instance(name="EX-ZHENG", n=4, m=3, c=5, t=[3, 2, 2, 5], w=[4, 3, 4, 2],
                 prec=[(0, 1), (0, 2), (1, 3), (2, 3)], meta={"family": "EXAMPLE", "known_opt": 9}),
        # Py et al. (2024), Example 2: optimum 10
        Instance(name="EX-PY", n=4, m=3, c=5, t=[5, 2, 3, 3], w=[4, 4, 2, 4],
                 prec=[(0, 1), (1, 2), (2, 3)], meta={"family": "EXAMPLE", "known_opt": 10}),
    ]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=2026)
    args = ap.parse_args()

    with open(RAW / "salbp1_instances.csv", newline="") as f:
        rows = list(csv.DictReader(f))
    by_file = defaultdict(list)
    for r in rows:
        by_file[r["file"]].append(r)

    catalog = []
    for fname, group in sorted(by_file.items()):
        times, prec = parse_in2(RAW / "salbp1" / fname)
        family = Path(fname).stem.upper()
        group.sort(key=lambda r: int(r["c"]))
        for idx, r in enumerate(group, start=1):
            name = f"{family}-{idx}"
            c, m = int(r["c"]), int(r["m"])
            rng = random.Random(f"{args.seed}:{name}")
            w = [rng.randint(W_MIN, W_MAX) for _ in times]
            cls = size_class(len(times), c)
            inst = Instance(name=name, n=len(times), m=m, c=c, t=times, w=w, prec=prec,
                            meta={"family": family, "graph": r["graph"], "source_file": fname,
                                  "m_proven_optimal": r["m_proven_optimal"] == "1",
                                  "w_range": [W_MIN, W_MAX], "seed": args.seed, "size_class": cls})
            inst.save(OUT / f"{name}.json")
            lb, ub = lower_bounds(inst), upper_bounds(inst)
            catalog.append({"name": name, "family": family, "n": inst.n, "m": m, "c": c,
                            "num_prec": len(prec), "nc": inst.n * c, "size_class": cls,
                            "m_proven_optimal": int(inst.meta["m_proven_optimal"]),
                            "lb_task": lb["task"], "lb_energy": lb["energy"],
                            "lb_compulsory": lb["compulsory"], "lb_energetic": lb["energetic"],
                            "lb": lb["best"], "ub_mlargest": ub["m_largest"],
                            "ub_heuristic": ub["heuristic"] if ub["heuristic"] is not None else "",
                            "ub": ub["best"]})

    for ex in paper_examples():
        ex.save(OUT / "examples" / f"{ex.name}.json")

    with open(OUT / "catalog.csv", "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=list(catalog[0].keys()))
        wr.writeheader()
        wr.writerows(catalog)

    counts = defaultdict(int)
    for row in catalog:
        counts[row["size_class"]] += 1
    print(f"{len(catalog)} instances written to data/instances; size classes (n*c): {dict(counts)}")


if __name__ == "__main__":
    main()
