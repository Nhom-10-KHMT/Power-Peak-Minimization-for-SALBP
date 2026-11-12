"""Solve one instance with one method, verify the solution and write a JSON result.

Usage:
  python scripts/solve_one.py --method sat-inc --instance data/instances/BUXEY-1.json \
      --time-limit 600 [--threads 1] [--out result.json] [--opt amo=pairwise pb=adder]

Run by run_all.py in a separate process, so a crash or hard kill only loses one run.
"""

from __future__ import annotations

import argparse
import json
import time
import traceback
from pathlib import Path

from salb3pm.bounds import lower_bounds, upper_bounds
from salb3pm.heuristic import clear_heuristic_cache
from salb3pm.instance import load_instance
from salb3pm.models import get_method
from salb3pm.result import ERROR, SolveResult
from salb3pm.solution import VerificationError, verify


def parse_opts(items):
    opts = {}
    for item in items or []:
        k, v = item.split("=", 1)
        opts[k] = int(v) if v.isdigit() else v
    return opts


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--method", required=True)
    ap.add_argument("--instance", required=True, type=Path)
    ap.add_argument("--time-limit", type=float, default=600.0)
    ap.add_argument("--threads", type=int, default=1)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--opt", nargs="*", help="extra method options key=value")
    args = ap.parse_args()

    inst = load_instance(args.instance)

    # Record the bounds the models will use (both are deterministic). They are computed
    # before the timer starts and the heuristic cache is then cleared, so that every method
    # still pays for its own bound computation inside its measured time, as before.
    lbs, ubs = lower_bounds(inst), upper_bounds(inst)
    bound_stats = {"lb_used": lbs["best"], "lb_energetic": lbs["energetic"],
                   "ub_used": ubs["best"], "ub_mlargest": ubs["m_largest"],
                   "ub_heuristic": ubs["heuristic"]}
    clear_heuristic_cache()

    def on_incumbent(partial: SolveResult) -> None:
        """Persist every improving solution so a hard kill at the time limit keeps it."""
        if args.out is None:
            return
        verify(inst, partial.solution)
        d = partial.to_dict()
        d["method"], d["partial"] = args.method, True
        d["stats"] = dict(d["stats"], n=inst.n, m=inst.m, c=inst.c, time_limit=args.time_limit,
                          **bound_stats)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(d), encoding="utf-8")

    t0 = time.perf_counter()
    try:
        solve = get_method(args.method)
        res = solve(inst, time_limit=args.time_limit, threads=args.threads,
                    on_incumbent=on_incumbent, **parse_opts(args.opt))
        res.method = args.method
    except Exception as e:
        res = SolveResult(method=args.method, instance=inst.name, status=ERROR,
                          time=time.perf_counter() - t0,
                          stats={"error": f"{type(e).__name__}: {e}",
                                 "traceback": traceback.format_exc(limit=5)})

    if res.solution is not None:
        try:
            checked = verify(inst, res.solution)
            if checked != res.peak:
                raise VerificationError(f"reported peak {res.peak} != verified peak {checked}")
        except VerificationError as e:
            res.status = ERROR
            res.stats["error"] = f"verification failed: {e}"
    res.stats.update({"n": inst.n, "m": inst.m, "c": inst.c, "time_limit": args.time_limit,
                      **bound_stats})

    text = json.dumps(res.to_dict())
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
