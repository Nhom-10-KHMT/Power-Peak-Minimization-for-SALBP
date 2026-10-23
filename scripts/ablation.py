"""AMO / PB encoding ablation (task 3.2, RQ1-RQ2): CNF size, CNF build time and solve time.

The method is fixed (sat-inc, CaDiCaL, direct encoding); one parameter varies at a time:
  * AMO study: every AMO encoding in salb3pm.encoding.amo, PB fixed to binmerge
  * PB study:  every PB encoding below, AMO fixed to seqcounter
The baseline (seqcounter, binmerge) is shared by both studies.

Each run writes data/results/<run>/<amo>__<pb>/<instance>.json (resumable like run_all.py).
At the end it writes, in the run directory:
  ablation.csv        one row per (config, instance)
  ablation_agg.csv    one row per config: #OPT, mean #vars/#clauses/build time, PAR-2
  ablation_amo.tex, ablation_pb.tex   LaTeX tables for the report

Example:
  python scripts/ablation.py --run ablation300 --size small --time-limit 300 --jobs 8
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from run_all import RES_ROOT, run_job, select_instances  # noqa: E402
from salb3pm.encoding.amo import AMO_ENCODINGS  # noqa: E402

METHOD = "sat-inc"
BASE_AMO, BASE_PB = "seqcounter", "binmerge"
PB_STUDY = ["binmerge", "seqcounter", "sortnetwrk", "adder", "bdd"]


def configs(amos, pbs):
    seen = []
    for a in amos:
        seen.append(("amo", a, BASE_PB))
    for p in pbs:
        seen.append(("pb", BASE_AMO, p))
    out, keys = [], set()
    for study, a, p in seen:
        if (a, p) not in keys:
            keys.add((a, p))
            out.append((a, p))
    return out


def tag(amo: str, pb: str) -> str:
    return f"{amo}__{pb}"


def collect(run_dir: Path, cfgs, insts) -> list:
    rows = []
    for amo, pb in cfgs:
        for p in insts:
            f = run_dir / tag(amo, pb) / f"{p.stem}.json"
            if not f.exists():
                continue
            r = json.loads(f.read_text(encoding="utf-8"))
            st = r.get("stats", {})
            rows.append({"instance": r["instance"], "amo": amo, "pb": pb, "status": r["status"],
                         "peak": r["peak"], "time": r["time"], "build_time": st.get("build_time"),
                         "n_vars": st.get("n_vars"), "n_clauses": st.get("n_clauses"),
                         "time_limit": st.get("time_limit"), "error": st.get("error", "")[:200]})
    return rows


def aggregate(rows, cfgs, time_limit: float) -> list:
    by_cfg = defaultdict(list)
    for r in rows:
        by_cfg[r["amo"], r["pb"]].append(r)
    # instances whose size is known for every config: compare sizes on the same set
    sized = defaultdict(set)
    for r in rows:
        if r["n_vars"] is not None:
            sized[r["amo"], r["pb"]].add(r["instance"])
    common = set.intersection(*sized.values()) if sized else set()

    agg = []
    for amo, pb in cfgs:
        rs = by_cfg.get((amo, pb), [])
        if not rs:
            continue
        cs = [r for r in rs if r["instance"] in common]
        opt = [r for r in rs if r["status"] == "OPT"]
        par2 = [r["time"] if r["status"] == "OPT" else 2 * time_limit for r in rs]
        agg.append({
            "amo": amo, "pb": pb, "runs": len(rs), "opt": len(opt),
            "err": sum(r["status"] in ("ERROR", "INFEAS") for r in rs),
            "mean_vars": round(mean(r["n_vars"] for r in cs)) if cs else None,
            "mean_clauses": round(mean(r["n_clauses"] for r in cs)) if cs else None,
            "mean_build": round(mean(r["build_time"] for r in cs), 3) if cs else None,
            "par2": round(mean(par2), 1),
        })
    return agg, len(common)


def cross_check(rows) -> list:
    opts = defaultdict(dict)
    for r in rows:
        if r["status"] == "OPT":
            opts[r["instance"]][tag(r["amo"], r["pb"])] = r["peak"]
    return [(i, d) for i, d in opts.items() if len(set(d.values())) > 1]


def latex(agg, study: str, n_common: int, n_inst: int, time_limit: float) -> str:
    key = "amo" if study == "amo" else "pb"
    fixed = f"PB = {BASE_PB}" if study == "amo" else f"AMO = {BASE_AMO}"
    sel = [a for a in agg if (a["pb"] == BASE_PB if study == "amo" else a["amo"] == BASE_AMO)]
    best = {c: min(a[c] for a in sel if a[c] is not None) for c in ("mean_vars", "mean_clauses",
                                                                      "mean_build", "par2")}
    best_opt = max(a["opt"] for a in sel)

    def fmt(a, c, f):
        v = a[c]
        if v is None:
            return "--"
        s = f(v)
        return f"\\textbf{{{s}}}" if v == best.get(c, best_opt if c == "opt" else None) else s

    lines = [
        "\\begin{table}[ht]", "\\centering",
        f"\\caption{{{'AMO' if study == 'amo' else 'PB'} encoding ablation for SAT-inc ({fixed}). "
        f"Sizes and build times are means over the {n_common} instances built by every encoding; "
        f"\\#OPT over {n_inst} instances, time limit {time_limit:.0f}\\,s; PAR-2 in seconds.}}",
        f"\\label{{tab:ablation-{study}}}",
        "\\begin{tabular}{lrrrrr}", "\\toprule",
        f"{'AMO' if study == 'amo' else 'PB'} & \\#vars & \\#clauses & build (s) & \\#OPT & PAR-2 \\\\",
        "\\midrule",
    ]
    for a in sel:
        lines.append(" & ".join([
            a[key].replace("_", "\\_"),
            fmt(a, "mean_vars", lambda v: f"{v:,}".replace(",", "\\,")),
            fmt(a, "mean_clauses", lambda v: f"{v:,}".replace(",", "\\,")),
            fmt(a, "mean_build", lambda v: f"{v:.2f}"),
            f"\\textbf{{{a['opt']}}}" if a["opt"] == best_opt else str(a["opt"]),
            fmt(a, "par2", lambda v: f"{v:.1f}"),
        ]) + " \\\\")
    lines += ["\\bottomrule", "\\end{tabular}", "\\end{table}", ""]
    return "\n".join(lines)


def write_csv(path: Path, rows) -> None:
    if not rows:
        return
    with open(path, "w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        wr.writeheader()
        wr.writerows(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True, help="results sub-directory name")
    ap.add_argument("--amo", nargs="*", default=AMO_ENCODINGS, choices=AMO_ENCODINGS)
    ap.add_argument("--pb", nargs="*", default=PB_STUDY, choices=PB_STUDY)
    ap.add_argument("--instances", choices=["catalog", "examples"], default="catalog")
    ap.add_argument("--names", nargs="*")
    ap.add_argument("--size", nargs="*", choices=["small", "medium", "large", "huge"])
    ap.add_argument("--family", nargs="*")
    ap.add_argument("--max-nc", type=int)
    ap.add_argument("--time-limit", type=float, default=300.0)
    ap.add_argument("--grace", type=float, default=15.0)
    ap.add_argument("--mem-limit", type=float, default=3.0, help="GB per run, 0 = no limit")
    ap.add_argument("--threads", type=int, default=1)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--summary-only", action="store_true", help="only rebuild the CSV/LaTeX outputs")
    args = ap.parse_args()

    run_dir = RES_ROOT / args.run
    insts = select_instances(args)
    cfgs = configs(args.amo, args.pb)

    todo = []
    if not args.summary_only:
        for amo, pb in cfgs:
            (run_dir / tag(amo, pb)).mkdir(parents=True, exist_ok=True)
            for p in insts:
                out = run_dir / tag(amo, pb) / f"{p.stem}.json"
                if args.force or not out.exists() or json.loads(out.read_text(encoding="utf-8")).get("partial"):
                    if out.exists():
                        out.unlink()
                    todo.append((amo, pb, p, out))
    print(f"{len(insts)} instances x {len(cfgs)} configs: {len(todo)} runs to do "
          f"(time limit {args.time_limit:.0f}s, {args.jobs} parallel jobs)", flush=True)

    with ThreadPoolExecutor(max_workers=args.jobs) as ex:
        futures = {ex.submit(run_job, METHOD, p, o, args, {"amo": a, "pb": b}): (a, b, p)
                   for a, b, p, o in todo}
        for done, fut in enumerate(as_completed(futures), 1):
            a, b, p = futures[fut]
            r = fut.result()
            st = r.get("stats", {})
            err = st.get("error", "")
            print(f"[{done}/{len(todo)}] {p.stem:14s} {tag(a, b):24s} {r['status']:5s} "
                  f"peak={r['peak']} t={r['time']:.1f}s clauses={st.get('n_clauses')}"
                  + (f"  !! {err[:120]}" if err else ""), flush=True)

    rows = collect(run_dir, cfgs, insts)
    write_csv(run_dir / "ablation.csv", rows)
    agg, n_common = aggregate(rows, cfgs, args.time_limit)
    write_csv(run_dir / "ablation_agg.csv", agg)
    for study in ("amo", "pb"):
        (run_dir / f"ablation_{study}.tex").write_text(
            latex(agg, study, n_common, len(insts), args.time_limit), encoding="utf-8")

    print(f"\n{'amo':12s} {'pb':11s} {'OPT':>4s} {'ERR':>4s} {'#vars':>10s} {'#clauses':>11s} "
          f"{'build':>7s} {'PAR-2':>8s}")
    for a in agg:
        print(f"{a['amo']:12s} {a['pb']:11s} {a['opt']:4d} {a['err']:4d} {a['mean_vars'] or 0:10d} "
              f"{a['mean_clauses'] or 0:11d} {a['mean_build'] or 0:7.2f} {a['par2']:8.1f}")
    conflicts = cross_check(rows)
    if conflicts:
        print("\n!! OPT CONFLICTS (encoding bug):")
        for inst, d in conflicts:
            print(f"   {inst}: {d}")
    else:
        print("\ncross-check: all OPT values agree")
    print(f"outputs: {run_dir.relative_to(ROOT).as_posix()}/ablation*.csv, ablation_*.tex")


if __name__ == "__main__":
    main()
