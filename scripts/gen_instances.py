"""Generate SALB3PM instances from the SALBP-1 benchmarks of assembly-line-balancing.de.

* SALBP 1993 (Scholl 1993), main benchmark as in Zheng et al. (ICTAI 2024) and
  Py et al. (PoS 2024): precedence graph, task times and cycle time c from SALBP-1,
  m = optimal SALBP-1 station count m* (best known upper bound if not proven).
  Instances of a graph are numbered by ascending c (BUXEY-5 = Buxey with c = 41).
* SALBP 2013 (Otto, Otto & Scholl 2013), small data set n = 20, all with c = 1000:
  a stratified sample (`--n20-per-class` instances for each of the 21 classes
  graph structure x order strength x task-time distribution, m* proven optimal)
  used as a long-horizon test set. Named S2013-N20-<instance number>.

Power values w_i ~ U(5, 50) are drawn with a per-instance deterministic seed.

Usage:  python scripts/gen_instances.py [--seed 2026] [--n20-per-class 2]
"""

from __future__ import annotations

import sys

import argparse
import csv
import random
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

from salb3pm.bounds import lower_bounds, upper_bounds
from salb3pm.instance import Instance, parse_alb, parse_in2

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


def make_instance(name, family, dataset, c, m, times, prec, seed, meta) -> Instance:
    rng = random.Random(f"{seed}:{name}")
    w = [rng.randint(W_MIN, W_MAX) for _ in times]
    cls = size_class(len(times), c)
    return Instance(name=name, n=len(times), m=m, c=c, t=times, w=w, prec=prec,
                    meta={"dataset": dataset, "family": family, **meta,
                          "w_range": [W_MIN, W_MAX], "seed": seed, "size_class": cls})


def salbp1993(seed: int) -> list:
    with open(RAW / "salbp1_instances.csv", newline="") as f:
        rows = list(csv.DictReader(f))
    by_file = defaultdict(list)
    for r in rows:
        by_file[r["file"]].append(r)
    out = []
    for fname, group in sorted(by_file.items()):
        times, prec = parse_in2(RAW / "salbp1" / fname)
        family = Path(fname).stem.upper()
        group.sort(key=lambda r: int(r["c"]))
        for idx, r in enumerate(group, start=1):
            out.append(make_instance(
                f"{family}-{idx}", family, "salbp1993", int(r["c"]), int(r["m"]), times, prec, seed,
                {"graph": r["graph"], "source_file": fname,
                 "m_proven_optimal": r["m_proven_optimal"] == "1"}))
    return out


def salbp2013_n20(seed: int, per_class: int) -> list:
    with open(RAW / "salbp2013_n20.csv", newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["m_proven_optimal"] == "1"]
    classes = defaultdict(list)
    for r in rows:
        classes[(r["graph_structure"], r["order_strength"], r["times_distribution"])].append(r)
    rng = random.Random(f"{seed}:salbp2013-n20-sample")
    out = []
    for key in sorted(classes):
        group = sorted(classes[key], key=lambda r: int(r["file"].split("_")[-1].split(".")[0]))
        for r in sorted(rng.sample(group, min(per_class, len(group))),
                        key=lambda r: int(r["file"].split("_")[-1].split(".")[0])):
            num = int(r["file"].split("_")[-1].split(".")[0])
            c, times, prec = parse_alb(RAW / "salbp2013" / "n20" / r["file"])
            out.append(make_instance(
                f"S2013-N20-{num}", "S2013-N20", "salbp2013", c, int(r["m"]), times, prec, seed,
                {"source_file": r["file"], "graph_structure": r["graph_structure"],
                 "order_strength": float(r["order_strength"]),
                 "times_distribution": r["times_distribution"], "trickiness": r["trickiness"],
                 "m_proven_optimal": True}))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--n20-per-class", type=int, default=2)
    ap.add_argument("--out", type=Path, default=OUT,
                    help="output directory (default data/instances); use another one for extra seeds")
    ap.add_argument("--names-file", type=Path,
                    help="only write the instances listed in this file (one name per line)")
    args = ap.parse_args()
    out_dir = args.out.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    instances = salbp1993(args.seed) + salbp2013_n20(args.seed, args.n20_per_class)
    if args.names_file:
        keep = set(args.names_file.read_text(encoding="utf-8").split())
        instances = [inst for inst in instances if inst.name in keep]
    catalog = []
    for inst in instances:
        inst.save(out_dir / f"{inst.name}.json")
        lb, ub = lower_bounds(inst), upper_bounds(inst)
        catalog.append({"name": inst.name, "dataset": inst.meta["dataset"],
                        "family": inst.meta["family"], "n": inst.n, "m": inst.m, "c": inst.c,
                        "num_prec": len(inst.prec), "nc": inst.n * inst.c,
                        "size_class": inst.meta["size_class"],
                        "m_proven_optimal": int(inst.meta["m_proven_optimal"]),
                        "lb_task": lb["task"], "lb_energy": lb["energy"],
                        "lb_compulsory": lb["compulsory"], "lb_energetic": lb["energetic"],
                        "lb": lb["best"], "ub_mlargest": ub["m_largest"],
                        "ub_heuristic": ub["heuristic"] if ub["heuristic"] is not None else "",
                        "ub": ub["best"]})

    if out_dir == OUT.resolve():
        for ex in paper_examples():
            ex.save(OUT / "examples" / f"{ex.name}.json")

    with open(out_dir / "catalog.csv", "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=list(catalog[0].keys()))
        wr.writeheader()
        wr.writerows(catalog)

    counts = defaultdict(int)
    for row in catalog:
        counts[(row["dataset"], row["size_class"])] += 1
    print(f"đã ghi {len(catalog)} instance vào {out_dir}")
    for k in sorted(counts):
        print(f"  {k[0]:10s} {k[1]:7s} {counts[k]}")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
