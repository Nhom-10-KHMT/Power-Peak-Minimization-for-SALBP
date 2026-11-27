"""Benchmark infrastructure shared by scripts/run_all.py and scripts/ablation.py.

Each (method, instance) run is a separate `scripts/solve_one.py` process. `run_job` waits
for it and kills its process tree on timeout (recorded TO, or FEAS if an incumbent was
saved) or when the tree's RSS exceeds the memory limit (MEMOUT). `summarize` writes
summary.csv and cross-checks OPT values between methods.
"""

from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
import tempfile
import time
from collections import defaultdict
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[1]
INST_DIR = ROOT / "data" / "instances"
RES_ROOT = ROOT / "data" / "results"


def select_instances(args) -> list:
    inst_dir = Path(getattr(args, "inst_dir", None) or INST_DIR)
    if args.instances == "examples":
        return sorted((inst_dir / "examples").glob("*.json"))
    with open(inst_dir / "catalog.csv", newline="") as f:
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
    return [inst_dir / f"{r['name']}.json" for r in rows]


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
        if out.exists():
            rec = json.loads(out.read_text(encoding="utf-8"))
            if rec.pop("partial", False):
                # incumbent reported before the kill -> FEAS
                rec["status"], rec["time"] = "FEAS", elapsed
            # otherwise the run had already written its final record and was killed while
            # exiting (e.g. slow solver shutdown): keep its own status and time
            if rec["status"] == "FEAS" and rec.get("solution") is None:
                rec["status"] = "TO"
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
                     "build_time": st.get("build_time"), "lb_used": st.get("lb_used"),
                     "ub_used": st.get("ub_used"), "error": st.get("error", "")[:200]})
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
    print("\n" + f"{'phương pháp':22s} {'OPT':>5s} {'FEAS':>5s} {'TO':>5s} {'LỖI':>5s}")
    for m in methods:
        cnt = defaultdict(int)
        for r in rows:
            if r["method"] == m:
                cnt[r["status"]] += 1
        print(f"{m:22s} {cnt['OPT']:5d} {cnt['FEAS']:5d} {cnt['TO']:5d} {cnt['ERROR'] + cnt['INFEAS'] + cnt['MEMOUT']:5d}")
    if conflicts:
        print("\n!! MÂU THUẪN GIÁ TRỊ OPT (lỗi mã hóa hoặc bộ giải):")
        for inst, opts, best in conflicts:
            print(f"   {inst}: các giá trị OPT {opts}, lời giải khả thi tốt nhất {best}")
    else:
        print("\nđối chiếu chéo: mọi giá trị OPT đều khớp")
    print(f"tổng hợp: {(run_dir / 'summary.csv').relative_to(ROOT).as_posix()}")
