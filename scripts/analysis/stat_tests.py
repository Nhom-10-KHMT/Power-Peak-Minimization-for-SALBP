"""Paired significance tests between methods (no solving), table tab_stats.tex.

Each benchmark run is a single run per (method, instance), so the instances are the
samples. For every method we compare it with a reference method on the same instances:
  time  : Wilcoxon signed-rank test on the PAR-2 times (unsolved = 2 x time limit);
          W/L = instances where the reference is faster / slower (ties dropped, a
          difference below 0.05 s or 5% counts as a tie, to absorb timing noise)
  peak  : two-sided sign test on the returned peaks (no peak = worse than any peak);
          W/L = instances where the reference returns a lower / higher peak
p-values are Holm-corrected within each column.

Example:
  python scripts/analysis/stat_tests.py
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

from scipy.stats import binomtest, wilcoxon

ROOT = Path(__file__).resolve().parents[2]
RES = ROOT / "data" / "results"
TAB_DIR = ROOT / "report" / "tables"
TL = 300.0

LABELS = {
    "sat-iter": "SAT-iter", "sat-iter-order": "SAT-iter-O", "sat-inc": "SAT-inc",
    "sat-inc-glucose": "SAT-inc (Glucose)", "sat-inc-order": "SAT-inc-O",
    "maxsat-unary-rc2": "MS-unary (RC2)", "maxsat-bin-rc2": "MS-bin (RC2)",
    "maxsat-bin-maxhs": "MS-bin (MaxHS)", "maxsat-bin-order-maxhs": "MS-bin-O (MaxHS)",
    "maxsat-unary-evalmaxsat": "MS-unary (EvalMaxSAT)", "maxsat-bin-evalmaxsat": "MS-bin (EvalMaxSAT)",
    "maxsat-bin-order-evalmaxsat": "MS-bin-O (EvalMaxSAT)", "gurobi": "Gurobi",
    "cplex-mip": "CPLEX MIP", "cplex-cp": "CPLEX CP", "cpsat": "CP-SAT",
    "hybrid-cpsat-sat-inc-order": "Hybrid",
}
ORDER = list(LABELS)


def load(run: str) -> dict:
    by_m: dict = {}
    with open(RES / run / "summary.csv", newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            by_m.setdefault(r["method"], {})[r["instance"]] = r
    return by_m


def par2(r) -> float:
    return float(r["time"]) if r["status"] == "OPT" and float(r["time"]) <= TL else 2 * TL


def peak(r) -> float:
    return float(r["peak"]) if r["peak"] else float("inf")


def holm(ps: list[float]) -> list[float]:
    idx = sorted(range(len(ps)), key=lambda i: ps[i])
    out, run = [1.0] * len(ps), 0.0
    for k, i in enumerate(idx):
        run = max(run, min(1.0, (len(ps) - k) * ps[i]))
        out[i] = run
    return out


def time_test(ref: dict, other: dict):
    common = sorted(set(ref) & set(other))
    a = [par2(ref[i]) for i in common]
    b = [par2(other[i]) for i in common]
    diff = [(x, y) for x, y in zip(a, b) if abs(x - y) > max(0.05, 0.05 * max(x, y))]
    w = sum(x < y for x, y in diff)
    l = sum(x > y for x, y in diff)
    if not diff:
        return w, l, 1.0
    return w, l, float(wilcoxon([x for x, _ in diff], [y for _, y in diff]).pvalue)


def peak_test(ref: dict, other: dict):
    common = sorted(set(ref) & set(other))
    w = sum(peak(ref[i]) < peak(other[i]) for i in common)
    l = sum(peak(ref[i]) > peak(other[i]) for i in common)
    return w, l, (binomtest(w, w + l).pvalue if w + l else 1.0)


def fmt_p(p: float) -> str:
    if p < 0.001:
        return "\\textbf{$<$0.001}"
    s = f"{p:.3f}"
    return f"\\textbf{{{s}}}" if p < 0.05 else s


def block(run: str, ref: str, kinds: list[str]) -> list[list[str]]:
    by_m = load(run)
    ms = [m for m in ORDER if m in by_m and m != ref]
    cols = {}
    for kind in kinds:
        res = [(time_test if kind == "time" else peak_test)(by_m[ref], by_m[m]) for m in ms]
        cols[kind] = [(w, l, p) for (w, l, _), p in zip(res, holm([x[2] for x in res]))]
    rows = []
    for j, m in enumerate(ms):
        row = [LABELS[m]]
        for kind in kinds:
            w, l, p = cols[kind][j]
            row += [f"{w}/{l}", fmt_p(p)]
        rows.append(row)
    return rows


def table() -> str:
    small = {r[0]: r[1:] for r in block("small300_v3", "sat-inc-order", ["time"])}
    med = {r[0]: r[1:] for r in block("medium300_v2", "sat-inc-order", ["time", "peak"])}
    hyb = {r[0]: r[1:] for r in block("medium300_v2", "hybrid-cpsat-sat-inc-order", ["peak"])}
    names = [LABELS[m] for m in ORDER if LABELS[m] in small or LABELS[m] in med or LABELS[m] in hyb]
    lines = ["\\begin{tabular}{l rr rr rr rr}", "\\toprule",
             " & \\multicolumn{2}{c}{Small: time} & \\multicolumn{2}{c}{Medium: time}"
             " & \\multicolumn{2}{c}{Medium: peak} & \\multicolumn{2}{c}{Medium: peak}\\\\",
             " & \\multicolumn{2}{c}{SAT-inc-O vs.} & \\multicolumn{2}{c}{SAT-inc-O vs.}"
             " & \\multicolumn{2}{c}{SAT-inc-O vs.} & \\multicolumn{2}{c}{Hybrid vs.}\\\\",
             "\\cmidrule(lr){2-3}\\cmidrule(lr){4-5}\\cmidrule(lr){6-7}\\cmidrule(lr){8-9}",
             "Method & W/L & $p$ & W/L & $p$ & W/L & $p$ & W/L & $p$\\\\", "\\midrule"]
    for n in names:
        cells = (small.get(n, ["--", "--"]) + med.get(n, ["--", "--", "--", "--"])
                 + hyb.get(n, ["--", "--"]))
        lines.append(f"{n} & " + " & ".join(cells) + "\\\\")
    lines += ["\\bottomrule", "\\end{tabular}", ""]
    return "\n".join(lines)


def main() -> None:
    TAB_DIR.mkdir(parents=True, exist_ok=True)
    (TAB_DIR / "tab_stats.tex").write_text(table(), encoding="utf-8")
    print("  đã ghi report/tables/tab_stats.tex")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
