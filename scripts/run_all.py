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

import sys

import argparse
import json
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed

from salb3pm.bench import RES_ROOT, run_job, select_instances, summarize
from salb3pm.models import method_names

DEFAULT_METHODS = ["sat-inc", "maxsat-unary-rc2", "maxsat-bin-rc2", "gurobi", "cplex-mip",
                   "cplex-cp", "cpsat"]
_print_lock = threading.Lock()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True, help="results sub-directory name")
    ap.add_argument("--methods", nargs="*", default=DEFAULT_METHODS, choices=method_names())
    ap.add_argument("--instances", choices=["catalog", "examples"], default="catalog")
    ap.add_argument("--inst-dir", help="instance directory with catalog.csv (default data/instances)")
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
    print(f"{len(insts)} instance x {len(args.methods)} phương pháp: còn {len(todo)} lượt chạy "
          f"(giới hạn thời gian {args.time_limit:.0f}s, {args.jobs} lượt song song)", flush=True)

    keepalive = _start_wsl_keepalive() if any(_uses_wsl(m) for m, _, _ in todo) else None
    try:
        _run(todo, args)
    finally:
        if keepalive is not None:
            _stop_wsl_keepalive(keepalive)
    summarize(run_dir)


# External MaxSAT solvers run inside WSL. A cold WSL VM takes about 6 s to boot, and every
# job started meanwhile waits for it (all 8 jobs of the first batch of small300_30's MaxHS
# run took 6.1 s instead of 0.2 s). WSL also shuts the idle VM down, which can happen when
# all slots run Windows solvers for a while. So boot WSL before the first job and keep one
# process alive inside it until the run ends.
_KEEPALIVE = "salb3pm-wsl-keepalive"


def _uses_wsl(method: str) -> bool:
    return method.endswith("-maxhs") or method.endswith("-evalmaxsat")


def _start_wsl_keepalive() -> subprocess.Popen:
    subprocess.run(["wsl", "true"], check=True, stdin=subprocess.DEVNULL)      # boot the VM
    return subprocess.Popen(["wsl", "bash", "-c", f"exec -a {_KEEPALIVE} sleep 2592000"],
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL)


def _stop_wsl_keepalive(proc: subprocess.Popen) -> None:
    subprocess.run(["wsl", "pkill", "-f", _KEEPALIVE], capture_output=True)
    proc.kill()


def _run(todo, args) -> None:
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
                      f"đỉnh={r['peak']} t={r['time']:.1f}s" + (f"  !! {err[:120]}" if err else ""),
                      flush=True)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
