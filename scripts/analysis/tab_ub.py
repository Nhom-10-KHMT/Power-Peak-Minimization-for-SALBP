"""LaTeX table comparing the old and new upper bounds on the peak (Table ub).

Reads data/results/ub_comparison.csv (written by compare_ub.py) and keeps the instances
of a benchmark run (any <run>/<method>/<instance>.json). Writes report/tables/tab_ub.tex
with, per family: mean LB, UB_old (sum of the m largest w), UB_new (min with the
heuristic peak), the best known peak, and the mean gaps (UB - best)/best in %.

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

    lines = ["\\begin{tabular}{lrrrrrrr}", "\\toprule",
             "Family & \\#I & $\\LB$ & $\\UB_{\\mathrm{old}}$ & $\\UB_{\\mathrm{new}}$ & "
             "gap$_{\\mathrm{old}}$ (\\%) & gap$_{\\mathrm{new}}$ (\\%) & $\\UB_{\\mathrm{new}}=\\mathrm{OPT}$\\\\",
             "\\midrule"]
    for k in sorted(fam, key=lambda k: (n_of[fam[k][0]["name"]], k)):
        lines.append(line(k.capitalize(), fam[k]))
    lines += ["\\midrule", line("Total", rows), "\\bottomrule", "\\end{tabular}", ""]
    TAB_DIR.mkdir(parents=True, exist_ok=True)
    (TAB_DIR / "tab_ub.tex").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
