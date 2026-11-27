"""Compare the old upper bound (sum of the m largest w) with the current one
(min of that and the heuristic peak), overall, per size class and per family.

Bounds are recomputed with the current code (salb3pm.bounds), so the comparison follows
any change to heuristic.py. Known optima are taken from every OPT result found in
data/results/*/summary.csv.

Writes data/results/ub_comparison.csv (one row per instance) and prints Markdown tables.

Examples:
  python scripts/compare_ub.py                      # all 269 instances
  python scripts/compare_ub.py --size small medium  # a subset
  python scripts/compare_ub.py --md SoSanhUB_auto.md
"""

from __future__ import annotations

import argparse
import csv
import math
import sys
import time
from collections import defaultdict
from pathlib import Path
from statistics import mean, median

ROOT = Path(__file__).resolve().parents[2]

from salb3pm.bounds import lower_bound, upper_bounds
from salb3pm.instance import load_instance

INST_DIR = ROOT / "data" / "instances"
RES_ROOT = ROOT / "data" / "results"
SIZES = ["small", "medium", "large", "huge"]


def known_optima() -> dict:
    opt = {}
    for f in RES_ROOT.glob("*/summary.csv"):
        with open(f, newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                if r["status"] == "OPT":
                    opt[r["instance"]] = int(r["peak"])
    return opt


def compute(rows, opt) -> list:
    out = []
    for k, r in enumerate(rows, 1):
        inst = load_instance(INST_DIR / f"{r['name']}.json")
        t0 = time.perf_counter()
        ub = upper_bounds(inst)
        dt = time.perf_counter() - t0
        out.append({"name": r["name"], "family": r["family"], "size_class": r["size_class"],
                    "lb": lower_bound(inst), "ub_old": ub["m_largest"],
                    "ub_heuristic": ub["heuristic"], "ub_new": ub["best"],
                    "opt": opt.get(r["name"]), "heuristic_time": round(dt, 3)})
        print(f"\r{k}/{len(rows)} {r['name']:14s}", end="", file=sys.stderr, flush=True)
    print(file=sys.stderr)
    return out


def bits(x: int) -> int:
    return math.ceil(math.log2(x + 1))


def group_stats(rs) -> dict:
    w_old = mean(r["ub_old"] - r["lb"] for r in rs)
    w_new = mean(r["ub_new"] - r["lb"] for r in rs)
    return {
        "n": len(rs),
        "heur_found": sum(r["ub_heuristic"] is not None for r in rs),
        "ub_drop_pct": 100 * mean((r["ub_old"] - r["ub_new"]) / r["ub_old"] for r in rs),
        "width_old": w_old, "width_new": w_new,
        "width_drop_pct": 100 * (1 - w_new / w_old) if w_old else 0.0,
        "bits_old": mean(bits(r["ub_old"]) for r in rs), "bits_new": mean(bits(r["ub_new"]) for r in rs),
        "closed_old": sum(r["ub_old"] == r["lb"] for r in rs),
        "closed_new": sum(r["ub_new"] == r["lb"] for r in rs),
    }


def opt_stats(rs) -> dict:
    so = [r for r in rs if r["opt"] is not None]
    if not so:
        return {}
    out = {"n": len(so)}
    for key in ("ub_old", "ub_new"):
        gaps = [100 * (r[key] - r["opt"]) / r["opt"] for r in so]
        out[key] = {"equal": sum(r[key] == r["opt"] for r in so), "mean": mean(gaps),
                    "median": median(gaps), "max": max(gaps)}
    return out


def fmt_group_table(title, groups) -> str:
    lines = [f"### {title}", "",
             "| Nhóm | #inst | Heuristic có lời giải | UB giảm TB | UB−LB cũ | UB−LB mới | Giảm | #bit cũ→mới | LB=UB cũ→mới |",
             "|---|---|---|---|---|---|---|---|---|"]
    for name, s in groups:
        lines.append(f"| {name} | {s['n']} | {s['heur_found']} | {s['ub_drop_pct']:.1f}% | {s['width_old']:.1f} | "
                     f"{s['width_new']:.1f} | {s['width_drop_pct']:.1f}% | {s['bits_old']:.1f} → {s['bits_new']:.1f} | "
                     f"{s['closed_old']} → {s['closed_new']} |")
    return "\n".join(lines) + "\n"


def fmt_opt_table(o) -> str:
    if not o:
        return "### So với tối ưu\n\n(chưa có instance nào được chứng minh OPT)\n"
    a, b = o["ub_old"], o["ub_new"]
    return "\n".join([
        f"### So với tối ưu ({o['n']} instance đã biết tối ưu)", "",
        "| Chỉ số | UB cũ | UB mới |", "|---|---|---|",
        f"| UB = tối ưu | {a['equal']} / {o['n']} | {b['equal']} / {o['n']} |",
        f"| Khoảng cách tới tối ưu, trung bình | {a['mean']:.1f}% | {b['mean']:.1f}% |",
        f"| Khoảng cách tới tối ưu, trung vị | {a['median']:.1f}% | {b['median']:.1f}% |",
        f"| Khoảng cách tới tối ưu, lớn nhất | {a['max']:.1f}% | {b['max']:.1f}% |", ""])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--size", nargs="*", choices=SIZES)
    ap.add_argument("--family", nargs="*")
    ap.add_argument("--out", type=Path, default=RES_ROOT / "ub_comparison.csv")
    ap.add_argument("--md", type=Path, help="also write the Markdown tables to this file")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")         # Vietnamese text on a cp1252 console

    with open(INST_DIR / "catalog.csv", newline="") as f:
        rows = list(csv.DictReader(f))
    if args.size:
        rows = [r for r in rows if r["size_class"] in args.size]
    if args.family:
        rows = [r for r in rows if r["family"] in set(args.family)]
    rows.sort(key=lambda r: int(r["nc"]))

    data = compute(rows, known_optima())
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=list(data[0].keys()))
        wr.writeheader()
        wr.writerows(data)

    by_size = [(s, group_stats([r for r in data if r["size_class"] == s]))
               for s in SIZES if any(r["size_class"] == s for r in data)]
    by_size.append(("**Tất cả**", group_stats(data)))
    fams = defaultdict(list)
    for r in data:
        fams[r["family"]].append(r)
    by_family = [(f"{f} ({rs[0]['size_class']})", group_stats(rs)) for f, rs in fams.items()]

    md = "\n".join([
        "# So sánh UB cũ (tổng m giá trị w lớn nhất) và UB mới (min với đỉnh heuristic)", "",
        fmt_opt_table(opt_stats(data)),
        fmt_group_table("Theo nhóm kích thước", by_size),
        fmt_group_table("Theo họ instance", by_family),
        f"Thời gian heuristic: trung bình {mean(r['heuristic_time'] for r in data):.2f} s, "
        f"lớn nhất {max(r['heuristic_time'] for r in data):.2f} s.", ""])
    print(md)
    if args.md:
        args.md.write_text(md, encoding="utf-8")
    print(f"dữ liệu theo từng instance: {args.out.relative_to(ROOT).as_posix()}", file=sys.stderr)


if __name__ == "__main__":
    main()
