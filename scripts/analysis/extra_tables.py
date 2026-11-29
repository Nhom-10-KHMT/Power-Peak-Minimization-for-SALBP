"""Extra LaTeX tables for the report, computed from existing benchmark runs (no solving).

  tab_size_medium.tex   direct vs order encoding: mean #vars / #clauses per family, from the
                        n_vars / n_clauses recorded by the runs of medium300_v2 (RQ1)
  tab_s2013.tex         #OPT / #FEAS / #TO / #MEMOUT and best peaks on the SALBP 2013 n=20 sample
                        (s2013-300_v2)
  tab_large.tex         the same for the 20 large instances (large300)
  tab_large_inst.tex    large300 per instance: bounds and the peak of every method

Example:
  python scripts/analysis/extra_tables.py
"""

from __future__ import annotations

import sys

import csv
from collections import defaultdict
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[2]
RES = ROOT / "data" / "results"
TAB_DIR = ROOT / "report" / "tables"

PAIRS = [("sat-inc", "sat-inc-order", "SAT-inc"), ("maxsat-bin-maxhs", "maxsat-bin-order-maxhs", "MS-bin")]
LABELS = {"sat-inc-order": "SAT-inc-O", "sat-iter-order": "SAT-iter-O",
          "maxsat-bin-order-maxhs": "MS-bin-O (MaxHS)", "maxsat-bin-order-evalmaxsat": "MS-bin-O (EvalMaxSAT)",
          "gurobi": "Gurobi", "cplex-mip": "CPLEX MIP", "cplex-cp": "CPLEX CP", "cpsat": "CP-SAT",
          "hybrid-cpsat-sat-inc-order": "Hybrid"}
ORDER = ["cplex-cp", "cpsat", "hybrid-cpsat-sat-inc-order", "sat-iter-order", "sat-inc-order", "maxsat-bin-order-maxhs",
         "maxsat-bin-order-evalmaxsat", "cplex-mip", "gurobi"]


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


def tab_status(run: str, tl: float = 300.0) -> str:
    """One row per method: #OPT, #FEAS, #TO, #MEMOUT, #instances where it has the best known
    peak (over all methods of the run) and the total time of its OPT runs."""
    rows = load(run)
    by_m = defaultdict(list)
    best = {}
    for r in rows:
        by_m[r["method"]].append(r)
        if r["peak"]:
            best[r["instance"]] = min(best.get(r["instance"], 10**9), int(r["peak"]))
    lines = ["\\begin{tabular}{lrrrrrr}", "\\toprule",
             "Method & \\#OPT & \\#FEAS & \\#TO & \\#MEM & best peak & time OPT (s)\\\\", "\\midrule"]
    for m in [m for m in ORDER if m in by_m]:
        rs = by_m[m]
        opt = [r for r in rs if r["status"] == "OPT" and float(r["time"]) <= tl]
        feas = [r for r in rs if r["status"] == "FEAS" or (r["status"] == "OPT" and float(r["time"]) > tl)]
        mem = sum(r["status"] == "MEMOUT" for r in rs)
        to = len(rs) - len(opt) - len(feas) - mem
        nb = sum(1 for r in rs if r["peak"] and int(r["peak"]) == best[r["instance"]])
        lines.append(f"{LABELS[m]} & {len(opt)} & {len(feas)} & {to} & {mem} & {nb} & "
                     + (f"{sum(float(r['time']) for r in opt):.1f}" if opt else "--") + "\\\\")
    lines += ["\\bottomrule", "\\end{tabular}",
              f"% run {run}; {len(best)} instances with a solution of {len({r['instance'] for r in rows})}; "
              "OPT proved after the time limit is counted as FEAS", ""]
    return "\n".join(lines)


LARGE_COLS = ["cplex-cp", "cpsat", "hybrid-cpsat-sat-inc-order", "gurobi", "sat-iter-order", "sat-inc-order", "maxsat-bin-order-maxhs",
              "maxsat-bin-order-evalmaxsat"]
SHORT = {"cplex-cp": "CPLEX CP", "cpsat": "CP-SAT", "hybrid-cpsat-sat-inc-order": "Hybrid",
         "gurobi": "Gurobi", "sat-iter-order": "SAT-iter-O", "sat-inc-order": "SAT-inc-O",
         "maxsat-bin-order-maxhs": "MaxHS", "maxsat-bin-order-evalmaxsat": "EvalMS"}


def tab_large_inst(run: str = "large300") -> str:
    """Per instance: n, m, c, best lower bound proved by any method, heuristic UB (-- if the
    heuristic found no solution) and the peak of each method (bold = best, * = OPT)."""
    rows = load(run)
    with open(ROOT / "data" / "instances" / "catalog.csv", newline="") as f:
        cat = {r["name"]: r for r in csv.DictReader(f)}
    by_i = defaultdict(dict)
    for r in rows:
        by_i[r["instance"]][r["method"]] = r
    names = sorted(by_i, key=lambda i: (int(cat[i]["n"]), cat[i]["family"], int(cat[i]["c"])))
    lines = ["\\begin{tabular}{lrrr rr " + "r" * len(LARGE_COLS) + "}", "\\toprule",
             "Instance & $n$ & $m$ & $c$ & $\\LB$ & $\\UB_{\\mathrm{new}}$ & "
             + " & ".join(SHORT[m] for m in LARGE_COLS) + "\\\\", "\\midrule"]
    for i in names:
        d, ci = by_i[i], cat[i]
        lb = max([int(ci["lb"])] + [int(r["lower_bound"]) for r in d.values() if r["lower_bound"]])
        peaks = [int(r["peak"]) for r in d.values() if r["peak"]]
        best = min(peaks) if peaks else None
        cells = []
        for m in LARGE_COLS:
            r = d.get(m)
            if r is None or not r["peak"]:
                cells.append("--")
                continue
            s = r["peak"] + ("$^*$" if r["status"] == "OPT" else "")
            cells.append(f"\\textbf{{{s}}}" if int(r["peak"]) == best else s)
        lines.append(f"{i.capitalize()} & {ci['n']} & {ci['m']} & {ci['c']} & {lb} & {ci['ub_heuristic'] or '--'} & "
                     + " & ".join(cells) + "\\\\")
    lines += ["\\bottomrule", "\\end{tabular}", ""]
    return "\n".join(lines)


def main() -> None:
    TAB_DIR.mkdir(parents=True, exist_ok=True)
    for name, fn in [("tab_size_medium.tex", tab_size_medium),
                     ("tab_s2013.tex", lambda: tab_status("s2013-300_v2")),
                     ("tab_large.tex", lambda: tab_status("large300")),
                     ("tab_large_inst.tex", tab_large_inst)]:
        (TAB_DIR / name).write_text(fn(), encoding="utf-8")
        print(f"  đã ghi report/tables/{name}")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
