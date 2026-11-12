"""Extra LaTeX tables for the report, computed from existing benchmark runs (no solving).

  tab_size_medium.tex   direct vs order encoding: mean #vars / #clauses per family, from the
                        n_vars / n_clauses recorded by the runs of medium300_v2 (RQ1)
  tab_s2013.tex         #OPT / #FEAS / #none and best peaks on the SALBP 2013 n=20 sample (s2013-300)

Example:
  python scripts/analysis/extra_tables.py
"""

from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[2]
RES = ROOT / "data" / "results"
TAB_DIR = ROOT / "report" / "tables"

PAIRS = [("sat-inc", "sat-inc-order", "SAT-inc"), ("maxsat-bin-maxhs", "maxsat-bin-order-maxhs", "MS-bin")]
LABELS = {"sat-inc-order": "SAT-inc-O", "sat-iter-order": "SAT-iter-O",
          "maxsat-bin-order-maxhs": "MS-bin-O (MaxHS)", "gurobi": "Gurobi", "cplex-cp": "CPLEX CP",
          "cpsat": "CP-SAT"}


def load(run: str):
    with open(RES / run / "summary.csv", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def fam(name: str) -> str:
    return name.rsplit("-", 1)[0]


def k(x: float) -> str:
    """Thousands, LaTeX thin space separator."""
    return f"{x / 1000:,.0f}".replace(",", "\\,") + "k"


def tab_size_medium() -> str:
    rows = load("medium300_v2")
    size = defaultdict(lambda: defaultdict(list))        # method -> family -> [(vars, clauses)]
    for r in rows:
        if r["n_vars"] and r["n_clauses"]:
            size[r["method"]][fam(r["instance"])].append((int(r["n_vars"]), int(r["n_clauses"])))
    families = sorted({fam(r["instance"]) for r in rows},
                      key=lambda f: int(next(r["n"] for r in rows if fam(r["instance"]) == f)))
    lines = ["\\begin{tabular}{l rr rr rr rr}", "\\toprule",
             " & \\multicolumn{4}{c}{SAT-inc (unary peak)} & \\multicolumn{4}{c}{MS-bin (binary peak)}\\\\",
             "\\cmidrule(lr){2-5}\\cmidrule(lr){6-9}",
             "Family & \\multicolumn{2}{c}{direct} & \\multicolumn{2}{c}{order} & "
             "\\multicolumn{2}{c}{direct} & \\multicolumn{2}{c}{order}\\\\",
             " & vars & clauses & vars & clauses & vars & clauses & vars & clauses\\\\", "\\midrule"]
    ratios = []
    for f in families:
        cells = []
        for d, o, _ in PAIRS:
            for m in (d, o):
                v = size[m].get(f)
                cells += [k(mean(x[0] for x in v)), k(mean(x[1] for x in v))] if v else ["--", "--"]
            dv, ov = size[d].get(f), size[o].get(f)
            if dv and ov:
                ratios.append(mean(x[1] for x in dv) / mean(x[1] for x in ov))
        lines.append(f"{f.capitalize()} & " + " & ".join(cells) + "\\\\")
    lines += ["\\bottomrule", "\\end{tabular}",
              f"% mean clause ratio direct/order over families and both models: {mean(ratios):.2f}", ""]
    return "\n".join(lines)


def tab_s2013() -> str:
    rows = load("s2013-300")
    by_m = defaultdict(list)
    best = {}
    for r in rows:
        by_m[r["method"]].append(r)
        if r["peak"]:
            best[r["instance"]] = min(best.get(r["instance"], 10**9), int(r["peak"]))
    order = ["cplex-cp", "cpsat", "sat-iter-order", "sat-inc-order", "maxsat-bin-order-maxhs", "gurobi"]
    lines = ["\\begin{tabular}{lrrrrr}", "\\toprule",
             "Method & \\#OPT & \\#FEAS & \\#none & best peak & time OPT (s)\\\\", "\\midrule"]
    for m in order:
        rs = by_m[m]
        opt = [r for r in rs if r["status"] == "OPT" and float(r["time"]) <= 300]
        feas = [r for r in rs if r["status"] == "FEAS" or (r["status"] == "OPT" and float(r["time"]) > 300)]
        none = len(rs) - len(opt) - len(feas)
        nb = sum(1 for r in rs if r["peak"] and int(r["peak"]) == best[r["instance"]])
        lines.append(f"{LABELS[m]} & {len(opt)} & {len(feas)} & {none} & {nb} & "
                     f"{sum(float(r['time']) for r in opt):.0f}\\\\")
    lines += ["\\bottomrule", "\\end{tabular}",
              "% OPT proved after the 300 s limit (CaDiCaL cannot be interrupted) is counted as FEAS", ""]
    return "\n".join(lines)


def main() -> None:
    TAB_DIR.mkdir(parents=True, exist_ok=True)
    for name, fn in [("tab_size_medium.tex", tab_size_medium), ("tab_s2013.tex", tab_s2013)]:
        (TAB_DIR / name).write_text(fn(), encoding="utf-8")
        print(f"  report/tables/{name}")


if __name__ == "__main__":
    main()
