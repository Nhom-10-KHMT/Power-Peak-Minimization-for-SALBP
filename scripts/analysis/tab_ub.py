"""LaTeX tables comparing the old and new upper bounds on the peak.

Reads data/results/ub_comparison.csv (written by compare_ub.py) and keeps the instances
of a benchmark run (any <run>/<method>/<instance>.json). Writes tab_ub.tex by family
and tab_ub_inst.tex by instance. Gaps are computed against the known optimum.

Example:
  python scripts/analysis/tab_ub.py --run small300_30
"""

from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[2]
RES_ROOT = ROOT / "data" / "results"
CATALOG = ROOT / "data" / "instances" / "catalog.csv"
TAB_DIR = ROOT / "report" / "tables"


def gap(ub: float, ref: float) -> float:
    return 100.0 * (ub - ref) / ref


def instance_line(row: dict) -> str:
    optimum = int(row["opt"]) if row["opt"] else None
    old, new = int(row["ub_old"]), int(row["ub_new"])
    new_cell = rf"\textbf{{{new}}}" if new == optimum else str(new)
    gap_old = "--" if optimum is None else f"{gap(old, optimum):.1f}"
    gap_new = "--" if optimum is None else f"{gap(new, optimum):.1f}"
    return (f"{row['name'].capitalize()} & {row['lb']} & {old} & {new_cell} & "
            f"{row['opt'] or '--'} & {gap_old} & {gap_new}\\\\")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True, help="results sub-directory whose instances are kept")
    ap.add_argument("--csv", type=Path, default=RES_ROOT / "ub_comparison.csv")
    args = ap.parse_args()

    names = {p.stem for p in (RES_ROOT / args.run).glob("*/*.json")}
    with open(CATALOG, newline="", encoding="utf-8") as f:
        n_of = {r["name"]: int(r["n"]) for r in csv.DictReader(f)}
    with open(args.csv, newline="", encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r["name"] in names]
    if not rows:
        ap.error(f"no instances from {args.run!r} found in {args.csv}")

    fam = defaultdict(list)
    for r in rows:
        fam[r["family"]].append(r)

    def line(name, rs):
        lb = mean(int(r["lb"]) for r in rs)
        old = mean(int(r["ub_old"]) for r in rs)
        new = mean(int(r["ub_new"]) for r in rs)
        known = [r for r in rs if r["opt"]]
        g_old = mean(gap(int(r["ub_old"]), int(r["opt"])) for r in known) if known else None
        g_new = mean(gap(int(r["ub_new"]), int(r["opt"])) for r in known) if known else None
        hit = sum(r["ub_new"] == r["opt"] for r in known)
        f = (lambda g: "--" if g is None else f"{g:.1f}")
        return (f"{name} & {len(rs)} & {lb:.1f} & {old:.1f} & {new:.1f} & "
                f"{f(g_old)} & \\textbf{{{f(g_new)}}} & {hit}/{len(known)}\\\\")

    by_family = sorted(fam, key=lambda k: (n_of[fam[k][0]["name"]], k))
    lines = ["\\begin{tabular}{lrrrrrrr}", "\\toprule",
             "\\UBFamily & \\#I & $\\LB$ & $\\UB_{\\mathrm{old}}$ & $\\UB_{\\mathrm{new}}$ & "
             "gap$_{\\mathrm{old}}$ (\\%) & gap$_{\\mathrm{new}}$ (\\%) & $\\UB_{\\mathrm{new}}=\\mathrm{OPT}$\\\\",
             "\\midrule"]
    for k in by_family:
        lines.append(line(k.capitalize(), fam[k]))
    lines += ["\\midrule", line(r"\UBTotal", rows), "\\bottomrule", "\\end{tabular}", ""]

    by_instance = ["\\begin{tabular}{lrrrrrr}", "\\toprule",
                   "Instance & $\\LB$ & $\\UB_{\\mathrm{old}}$ & $\\UB_{\\mathrm{new}}$ & OPT & "
                   "gap$_{\\mathrm{old}}$ (\\%) & gap$_{\\mathrm{new}}$ (\\%)\\\\", "\\midrule"]
    for k in by_family:
        # Generated instance names end with their numeric index within the family.
        for row in sorted(fam[k], key=lambda r: int(r["name"].rsplit("-", 1)[-1])):
            by_instance.append(instance_line(row))
    by_instance += ["\\bottomrule", "\\end{tabular}", ""]

    TAB_DIR.mkdir(parents=True, exist_ok=True)
    for name, table in [("tab_ub.tex", lines), ("tab_ub_inst.tex", by_instance)]:
        (TAB_DIR / name).write_text("\n".join(table), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
