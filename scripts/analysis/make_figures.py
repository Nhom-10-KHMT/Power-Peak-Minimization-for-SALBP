"""Figures and LaTeX tables for the report from a benchmark run (task 3.5).

Reads data/results/<run>/summary.csv (written by run_all.py) and data/instances/catalog.csv.
Writes into report/figures/ and report/tables/:
  cactus_sat.pdf         #instances solved to optimality vs time, SAT/MaxSAT methods (Fig. cactus-sat)
  cactus_all.pdf         same, best SAT/MaxSAT method vs the ILP/CP baselines
  scatter_baselines.pdf  log-log runtime, best SAT/MaxSAT method vs each baseline (Fig. scatter)
  tab_bench.tex          families of the instances in the run (Table bench)
  tab_schemes.tex        #OPT/#FEAS/#TO, PAR-2 and mean gap per SAT/MaxSAT method (RQ3)
  tab_solvers.tex        #OPT and cumulative time per family, baselines vs best SAT/MaxSAT (Table solvers)

Unsolved runs (not OPT) are plotted at the time limit; PAR-2 counts them as 2 x time limit.

Example:
  python scripts/analysis/make_figures.py --run small300_v3 --time-limit 300 --best sat-inc-order
  python scripts/analysis/make_figures.py --run medium300_v2 --time-limit 300 --suffix _medium --best sat-inc-order
"""

from __future__ import annotations

import argparse
import csv
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean

import cnsplots
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[2]
RES_ROOT = ROOT / "data" / "results"
CATALOG = ROOT / "data" / "instances" / "catalog.csv"
FIG_DIR = ROOT / "report" / "figures"
TAB_DIR = ROOT / "report" / "tables"

BASELINES = ["gurobi", "cplex-mip", "cplex-cp", "cpsat"]
HYBRIDS = ["hybrid-cpsat-sat-inc-order"]      # CP-SAT then SAT: neither a pure SAT method nor a baseline
LABELS = {
    "sat-iter": "SAT-iter", "sat-iter-shrink": "SAT-iter (shrink)", "sat-iter-order": "SAT-iter-O",
    "sat-inc": "SAT-inc", "sat-inc-glucose": "SAT-inc (Glucose)", "sat-inc-order": "SAT-inc-O",
    "maxsat-unary-rc2": "MS-unary (RC2)", "maxsat-bin-rc2": "MS-bin (RC2)",
    "maxsat-bin-order-rc2": "MS-bin-O (RC2)", "maxsat-unary-maxhs": "MS-unary (MaxHS)",
    "maxsat-bin-maxhs": "MS-bin (MaxHS)", "maxsat-bin-order-maxhs": "MS-bin-O (MaxHS)",
    "maxsat-unary-evalmaxsat": "MS-unary (EvalMaxSAT)", "maxsat-bin-evalmaxsat": "MS-bin (EvalMaxSAT)",
    "maxsat-bin-order-evalmaxsat": "MS-bin-O (EvalMaxSAT)",
    "gurobi": "Gurobi", "cplex-mip": "CPLEX MIP", "cplex-cp": "CPLEX CP", "cpsat": "CP-SAT",
    "hybrid-cpsat-sat-inc-order": "Hybrid",
}


def label(m: str) -> str:
    return LABELS.get(m, m)


# Fixed colour / marker / line style per method: a method looks the same in every figure,
# and no two curves of one figure share a style (10 curves exceed one colour cycle).
_C = ["#d62728", "#1f77b4", "#2ca02c", "#9467bd", "#ff7f0e", "#8c564b", "#e377c2",
      "#17becf", "#7f7f7f", "#bcbd22"]
STYLE = {
    "sat-inc-order": (_C[0], "o", "-"), "sat-inc": (_C[1], "s", "-"),
    "sat-inc-glucose": (_C[1], "D", "--"), "sat-iter": (_C[2], "^", "-"),
    "sat-iter-order": (_C[2], "v", "--"), "sat-iter-shrink": (_C[2], "<", ":"),
    "maxsat-bin-rc2": (_C[3], "o", "--"), "maxsat-unary-rc2": (_C[4], "s", "--"),
    "maxsat-bin-order-rc2": (_C[3], "v", ":"),
    "maxsat-bin-order-maxhs": (_C[5], "D", "-"), "maxsat-bin-maxhs": (_C[5], "x", "--"),
    "maxsat-unary-maxhs": (_C[5], "+", ":"),
    "maxsat-bin-order-evalmaxsat": (_C[6], "^", "-"), "maxsat-bin-evalmaxsat": (_C[6], "x", "--"),
    "maxsat-unary-evalmaxsat": (_C[7], "P", ":"),
    "gurobi": (_C[8], "s", "-"), "cplex-mip": (_C[9], "D", "-"),
    "cplex-cp": (_C[1], "^", "-"), "cpsat": (_C[2], "v", "-"),
    "hybrid-cpsat-sat-inc-order": ("black", "*", "-"),
}


def style(m: str) -> dict:
    color, marker, ls = STYLE.get(m, ("black", "o", "-"))
    return {"color": color, "marker": marker, "ls": ls}


def tex(s: str) -> str:
    return s.replace("_", "\\_").replace("&", "\\&")


def load(run: str):
    with open(RES_ROOT / run / "summary.csv", newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["time"] = float(r["time"])
        r["peak"] = int(r["peak"]) if r["peak"] else None
        r["lower_bound"] = int(r["lower_bound"]) if r["lower_bound"] else None
    with open(CATALOG, newline="") as f:
        cat = {r["name"]: r for r in csv.DictReader(f)}
    return rows, cat


def is_sat_method(m: str) -> bool:
    return m.startswith("sat-") or m.startswith("maxsat-")


def per_method(rows):
    d = defaultdict(dict)
    for r in rows:
        d[r["method"]][r["instance"]] = r
    return d


def par2(rs, tl: float) -> float:
    return mean(r["time"] if r["status"] == "OPT" else 2 * tl for r in rs)


def rank_key(rs, tl):
    return (-sum(r["status"] == "OPT" for r in rs), par2(rs, tl))


def best_sat(by_m, tl: float) -> str:
    cands = [m for m in by_m if is_sat_method(m)]
    return min(cands, key=lambda m: rank_key(by_m[m].values(), tl))


def cactus(by_m, methods, tl: float, path: Path, legend_loc: str = "upper left") -> None:
    fig, ax = plt.subplots(figsize=(6.4, 3.4) if legend_loc == "outside" else (4.6, 3.4))
    for m in sorted(methods, key=lambda m: rank_key(by_m[m].values(), tl)):
        times = sorted(r["time"] for r in by_m[m].values() if r["status"] == "OPT")
        ax.plot(range(1, len(times) + 1), times, ms=3, label=f"{label(m)} ({len(times)})",
                lw=1.2, **style(m))
    ax.set_yscale("log")
    ax.set_xlabel("#instances solved to optimality")
    ax.set_ylabel("time (s)")
    ax.set_ylim(top=tl)
    ax.grid(True, which="major", alpha=0.3)
    if legend_loc == "outside":
        ax.legend(fontsize=7, loc="center left", bbox_to_anchor=(1.02, 0.5), frameon=False)
    else:
        ax.legend(fontsize=7, loc=legend_loc, frameon=False)
    plt.tight_layout()
    cnsplots.savefig(str(path))
    plt.close("all")


def scatter(by_m, best: str, tl: float, path: Path) -> None:
    bases = [b for b in BASELINES if b in by_m]
    cols = 2
    nrows = (len(bases) + cols - 1) // cols
    fig, axes = plt.subplots(nrows, cols, figsize=(6.4, 3.1 * nrows), squeeze=False)
    lo = 0.01

    def t(r):
        return max(r["time"], lo) if r and r["status"] == "OPT" else tl

    for ax, b in zip(axes.flat, bases):
        common = sorted(set(by_m[best]) & set(by_m[b]))
        xs = [t(by_m[b][i]) for i in common]
        ys = [t(by_m[best][i]) for i in common]
        ax.scatter(xs, ys, s=12, alpha=0.75, edgecolors="none")
        ax.plot([lo, tl], [lo, tl], color="gray", lw=0.8, ls="--")
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_xlim(lo, tl * 1.5)
        ax.set_ylim(lo, tl * 1.5)
        ax.set_xlabel(f"{label(b)} (s)")
        ax.set_ylabel(f"{label(best)} (s)")
        wins = sum(y < x for x, y in zip(xs, ys))
        ax.set_title(f"below diagonal: {wins}/{len(common)}", fontsize=8)
    for ax in list(axes.flat)[len(bases):]:
        ax.axis("off")
    fig.tight_layout()
    cnsplots.savefig(str(path))
    plt.close("all")


# ---------------------------------------------------------------------------- tables
def rng(vals) -> str:
    lo, hi = min(vals), max(vals)
    return f"{lo}" if lo == hi else f"{lo}--{hi}"


def tab_bench(insts, cat) -> str:
    fam = defaultdict(list)
    for i in insts:
        fam[cat[i]["family"]].append(cat[i])
    lines = ["\\begin{tabular}{lrrrr}", "\\toprule", "Family & \\#Inst. & $n$ & $m$ & $c$\\\\", "\\midrule"]
    for f in sorted(fam, key=lambda f: (int(fam[f][0]["n"]), f)):
        rs = fam[f]
        lines.append(f"{tex(f.capitalize())} & {len(rs)} & {rng([int(r['n']) for r in rs])} & "
                     f"{rng([int(r['m']) for r in rs])} & {rng([int(r['c']) for r in rs])}\\\\")
    lines += ["\\midrule", f"Total & {len(insts)} & & & \\\\", "\\bottomrule", "\\end{tabular}", ""]
    return "\n".join(lines)


def tab_schemes(by_m, tl: float) -> str:
    ms = sorted((m for m in by_m if is_sat_method(m)), key=lambda m: rank_key(by_m[m].values(), tl))
    stats = []
    for m in ms:
        rs = list(by_m[m].values())
        gaps = [(r["peak"] - r["lower_bound"]) / r["peak"] for r in rs
                if r["status"] == "FEAS" and r["peak"] and r["lower_bound"] is not None]
        stats.append((m, sum(r["status"] == "OPT" for r in rs), sum(r["status"] == "FEAS" for r in rs),
                      sum(r["status"] not in ("OPT", "FEAS") for r in rs), par2(rs, tl),
                      100 * mean(gaps) if gaps else None))
    n_sat = len(stats)
    for m in [h for h in HYBRIDS if h in by_m]:                  # listed below a rule, not ranked
        rs = list(by_m[m].values())
        gaps = [(r["peak"] - r["lower_bound"]) / r["peak"] for r in rs
                if r["status"] == "FEAS" and r["peak"] and r["lower_bound"] is not None]
        stats.append((m, sum(r["status"] == "OPT" for r in rs), sum(r["status"] == "FEAS" for r in rs),
                      sum(r["status"] not in ("OPT", "FEAS") for r in rs), par2(rs, tl),
                      100 * mean(gaps) if gaps else None))
    best_opt = max(s[1] for s in stats)
    best_par = min(s[4] for s in stats)
    lines = ["\\begin{tabular}{lrrrrr}", "\\toprule",
             "Method & \\#OPT & \\#FEAS & \\#TO & PAR-2 (s) & gap FEAS (\\%)\\\\", "\\midrule"]
    for j, (m, o, fe, no, p, g) in enumerate(stats):
        if j == n_sat:
            lines.append("\midrule")
        o_s = f"\\textbf{{{o}}}" if o == best_opt else str(o)
        p_s = f"\\textbf{{{p:.1f}}}" if p == best_par else f"{p:.1f}"
        lines.append(f"{tex(label(m))} & {o_s} & {fe} & {no} & {p_s} & "
                     f"{'--' if g is None else f'{g:.1f}'}\\\\")
    lines += ["\\bottomrule", "\\end{tabular}", ""]
    return "\n".join(lines)


def tab_solvers(by_m, best: str, cat, tl: float) -> str:
    cols = [b for b in BASELINES if b in by_m] + [best]
    insts = sorted(set().union(*(by_m[m] for m in cols)))
    fam = defaultdict(list)
    for i in insts:
        fam[cat[i]["family"]].append(i)

    def cell(m, names):
        rs = [by_m[m][i] for i in names if i in by_m[m]]
        opt = [r for r in rs if r["status"] == "OPT"]
        return len(opt), sum(r["time"] for r in opt)

    def row(name, names):
        cells = [cell(m, names) for m in cols]
        top = max(c[0] for c in cells)
        out = []
        for o, t in cells:
            out.extend([f"\\textbf{{{o}}}" if o == top and top > 0 else str(o), f"{t:.1f}" if o else "--"])
        return f"{name} & {len(names)} & " + " & ".join(out) + "\\\\"

    head = " & ".join(f"\\multicolumn{{2}}{{c}}{{{tex(label(m))}}}" for m in cols)
    rules = "".join(f"\\cmidrule(lr){{{i}-{i + 1}}}" for i in range(3, 3 + 2 * len(cols), 2))
    subhead = " & ".join(["OPT & Time (s)"] * len(cols))
    lines = [f"\\begin{{tabular}}{{lr{'rr' * len(cols)}}}", "\\toprule",
             " & & " + head + "\\\\", rules, "Family & \\#I & " + subhead + "\\\\", "\\midrule"]
    for f in sorted(fam, key=lambda f: (int(cat[fam[f][0]]["n"]), f)):
        lines.append(row(tex(f.capitalize()), fam[f]))
    lines += ["\\midrule", row("Total", insts), "\\bottomrule", "\\end{tabular}",
              f"% best SAT/MaxSAT method: {best}", ""]
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True, help="results sub-directory with summary.csv")
    ap.add_argument("--time-limit", type=float, required=True)
    ap.add_argument("--sat-methods", nargs="*", help="SAT/MaxSAT methods for the cactus plot (default: all)")
    ap.add_argument("--best", help="method used as 'best SAT/MaxSAT' (default: most OPT, then PAR-2)")
    ap.add_argument("--suffix", default="", help="appended to every output name, e.g. _medium, so that "
                                                   "several runs can be reported side by side")
    args = ap.parse_args()
    sfx = args.suffix

    rows, cat = load(args.run)
    by_m = per_method(rows)
    tl = args.time_limit
    best = args.best or best_sat(by_m, tl)
    sat_ms = args.sat_methods or [m for m in by_m if is_sat_method(m)]
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    TAB_DIR.mkdir(parents=True, exist_ok=True)
    cnsplots.setup_matplotlib()

    cactus(by_m, sat_ms, tl, FIG_DIR / f"cactus_sat{sfx}.pdf",
           legend_loc="outside")
    cactus(by_m, [best] + [b for b in BASELINES + HYBRIDS if b in by_m], tl, FIG_DIR / f"cactus_all{sfx}.pdf",
           legend_loc="lower right")
    scatter(by_m, best, tl, FIG_DIR / f"scatter_baselines{sfx}.pdf")

    insts = sorted({r["instance"] for r in rows})
    (TAB_DIR / f"tab_bench{sfx}.tex").write_text(tab_bench(insts, cat), encoding="utf-8")
    (TAB_DIR / f"tab_schemes{sfx}.tex").write_text(tab_schemes(by_m, tl), encoding="utf-8")
    (TAB_DIR / f"tab_solvers{sfx}.tex").write_text(tab_solvers(by_m, best, cat, tl), encoding="utf-8")

    print(f"phương pháp SAT/MaxSAT tốt nhất: {best}")
    for p in sorted(FIG_DIR.glob("*.pdf")) + sorted(TAB_DIR.glob("tab_*.tex")):
        print(f"  {p.relative_to(ROOT).as_posix()}")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
