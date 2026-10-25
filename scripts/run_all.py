"""Run every (method, instance) pair in its own process, resumable, then summarize.

Each run writes data/results/<run>/<method>/<instance>.json. Existing files are skipped,
so an interrupted benchmark continues where it stopped. A run that exceeds
time-limit + grace is killed (with its child processes) and recorded as TO.
At the end, summary.csv is written and OPT values are cross-checked between methods.

Examples:
  python scripts/run_all.py --run smoke --instances examples --time-limit 30
  python scripts/run_all.py --run small600 --size small --time-limit 600 --jobs 6 \
      --methods sat-inc maxsat-bin-rc2 maxsat-unary-rc2 gurobi cplex-mip cplex-cp cpsat
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from salb3pm.models import method_names  # noqa: E402

INST_DIR = ROOT / "data" / "instances"
RES_ROOT = ROOT / "data" / "results"
DEFAULT_METHODS = ["sat-inc", "maxsat-unary-rc2", "maxsat-bin-rc2", "gurobi", "cplex-mip",
                   "cplex-cp", "cpsat"]
_print_lock = threading.Lock()


def select_instances(args) -> list:
    if args.instances == "examples":
        return sorted((INST_DIR / "examples").glob("*.json"))
    with open(INST_DIR / "catalog.csv", newline="") as f:
        rows = list(csv.DictReader(f))
    if args.names:
        rows = [r for r in rows if r["name"] in set(args.names)]
    if args.size:
        rows = [r for r in rows if r["size_class"] in args.size]
    if args.family:
        rows = [r for r in rows if r["family"] in set(args.family)]
    if args.max_nc:
        rows = [r for r in rows if int(r["nc"]) <= args.max_nc]
    rows.sort(key=lambda r: int(r["nc"]))
    return [INST_DIR / f"{r['name']}.json" for r in rows]


def _kill_tree(proc: subprocess.Popen) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
    else:
        proc.kill()


def _tree_rss(proc: psutil.Process) -> int:
    total = 0
    for p in [proc] + proc.children(recursive=True):
        try:
            total += p.memory_info().rss
        except psutil.Error:
            pass
    return total


def _watch(proc: subprocess.Popen, timeout: float, mem_bytes: float):
    """Wait for proc; kill its tree on timeout ("TO") or when its RSS exceeds mem_bytes ("MEMOUT").
    Returns None if it exited by itself."""
    deadline = time.perf_counter() + timeout
    ps = psutil.Process(proc.pid)
    while True:
        try:
            proc.wait(timeout=0.5)
            return None
        except subprocess.TimeoutExpired:
            pass
        reason = None
        if time.perf_counter() > deadline:
            reason = "TO"
        elif mem_bytes > 0:
            try:
                if _tree_rss(ps) > mem_bytes:
                    reason = "MEMOUT"
            except psutil.Error:
                pass
        if reason:
            _kill_tree(proc)
            proc.wait()
            return reason


def run_job(method: str, inst_path: Path, out: Path, args, opts: dict = None) -> dict:
    cmd = [sys.executable, str(ROOT / "scripts" / "solve_one.py"), "--method", method,
           "--instance", str(inst_path), "--time-limit", str(args.time_limit),
           "--threads", str(args.threads), "--out", str(out)]
    if opts:
        cmd += ["--opt"] + [f"{k}={v}" for k, v in opts.items()]
    env = dict(os.environ, PYTHONIOENCODING="utf-8", SALB3PM_MEM_LIMIT_GB=str(args.mem_limit))
    t0 = time.perf_counter()
    with tempfile.TemporaryFile() as errf:
        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=errf, env=env)
        killed = _watch(proc, args.time_limit + args.grace, args.mem_limit * 2**30)
        errf.seek(0)
        err = errf.read()
    if killed:
        # the kill happens up to `grace` seconds late; a killed run counts as the full limit
        elapsed = args.time_limit if killed == "TO" else round(time.perf_counter() - t0, 3)
        if out.exists():          # incumbent reported before the kill -> FEAS
            rec = json.loads(out.read_text(encoding="utf-8"))
            rec.pop("partial", None)
            rec["status"], rec["time"] = "FEAS", elapsed
            rec["stats"]["killed"] = True
        else:
            rec = {"method": method, "instance": inst_path.stem, "status": killed, "peak": None,
                   "lower_bound": None, "time": elapsed, "solution": None,
                   "stats": {"killed": True, "time_limit": args.time_limit}}
        if killed == "MEMOUT":
            rec["stats"]["memout"] = args.mem_limit
        out.write_text(json.dumps(rec), encoding="utf-8")
        return rec
    if not out.exists():
        rec = {"method": method, "instance": inst_path.stem, "status": "ERROR", "peak": None,
               "lower_bound": None, "time": round(time.perf_counter() - t0, 3), "solution": None,
               "stats": {"error": (err or b"").decode(errors="replace")[-2000:]}}
        out.write_text(json.dumps(rec), encoding="utf-8")
        return rec
    return json.loads(out.read_text(encoding="utf-8"))


def summarize(run_dir: Path) -> None:
    rows = []
    for f in sorted(run_dir.glob("*/*.json")):
        r = json.loads(f.read_text(encoding="utf-8"))
        st = r.get("stats", {})
        rows.append({"instance": r["instance"], "method": r["method"], "status": r["status"],
                     "peak": r["peak"], "lower_bound": r["lower_bound"], "time": r["time"],
                     "n": st.get("n"), "m": st.get("m"), "c": st.get("c"),
                     "n_vars": st.get("n_vars"), "n_clauses": st.get("n_clauses", st.get("n_constrs")),
                     "build_time": st.get("build_time"), "error": st.get("error", "")[:200]})
    if not rows:
        return
    with open(run_dir / "summary.csv", "w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        wr.writeheader()
        wr.writerows(rows)

    by_inst = defaultdict(dict)
    for r in rows:
        by_inst[r["instance"]][r["method"]] = r
    conflicts = []
    for inst, d in by_inst.items():
        opts = {m: r["peak"] for m, r in d.items() if r["status"] == "OPT"}
        best_feas = min((r["peak"] for r in d.values() if r["peak"] is not None), default=None)
        if len(set(opts.values())) > 1 or (opts and best_feas is not None and best_feas < min(opts.values())):
            conflicts.append((inst, opts, best_feas))
    methods = sorted({r["method"] for r in rows})
    print("\n" + f"{'method':22s} {'OPT':>5s} {'FEAS':>5s} {'TO':>5s} {'ERR':>5s}")
    for m in methods:
        cnt = defaultdict(int)
        for r in rows:
            if r["method"] == m:
                cnt[r["status"]] += 1
        print(f"{m:22s} {cnt['OPT']:5d} {cnt['FEAS']:5d} {cnt['TO']:5d} {cnt['ERROR'] + cnt['INFEAS'] + cnt['MEMOUT']:5d}")
    if conflicts:
        print("\n!! OPT CONFLICTS (encoding/solver bug):")
        for inst, opts, best in conflicts:
            print(f"   {inst}: OPT values {opts}, best feasible {best}")
    else:
        print("\ncross-check: all OPT values agree")
    print(f"summary: {(run_dir / 'summary.csv').relative_to(ROOT).as_posix()}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True, help="results sub-directory name")
    ap.add_argument("--methods", nargs="*", default=DEFAULT_METHODS, choices=method_names())
    ap.add_argument("--instances", choices=["catalog", "examples"], default="catalog")
    ap.add_argument("--names", nargs="*")
    ap.add_argument("--size", nargs="*", choices=["small", "medium", "large", "huge"])
    ap.add_argument("--family", nargs="*")
    ap.add_argument("--max-nc", type=int)
    ap.add_argument("--time-limit", type=float, default=600.0)
    ap.add_argument("--grace", type=float, default=15.0, help="extra seconds before a hard kill")
    ap.add_argument("--mem-limit", type=float, default=3.0, help="GB per run, 0 = no limit")
    ap.add_argument("--threads", type=int, default=1)
    ap.add_argument("--jobs", type=int, default=4, help="parallel runs")
    ap.add_argument("--force", action="store_true", help="re-run existing results")
    args = ap.parse_args()

    run_dir = RES_ROOT / args.run
    insts = select_instances(args)
    todo = []
    for method in args.methods:
        (run_dir / method).mkdir(parents=True, exist_ok=True)
        for p in insts:
            out = run_dir / method / f"{p.stem}.json"
            if args.force or not out.exists() or json.loads(out.read_text(encoding="utf-8")).get("partial"):
                if out.exists():
                    out.unlink()
                todo.append((method, p, out))
    print(f"{len(insts)} instances x {len(args.methods)} methods: {len(todo)} runs to do "
          f"(time limit {args.time_limit:.0f}s, {args.jobs} parallel jobs)", flush=True)

    done = 0
    with ThreadPoolExecutor(max_workers=args.jobs) as ex:
        futures = {ex.submit(run_job, m, p, o, args): (m, p) for m, p, o in todo}
        for fut in as_completed(futures):
            m, p = futures[fut]
            r = fut.result()
            done += 1
            with _print_lock:
                err = r.get("stats", {}).get("error", "")
                print(f"[{done}/{len(todo)}] {p.stem:14s} {m:20s} {r['status']:5s} "
                      f"peak={r['peak']} t={r['time']:.1f}s" + (f"  !! {err[:120]}" if err else ""),
                      flush=True)
    summarize(run_dir)


if __name__ == "__main__":
    main()
