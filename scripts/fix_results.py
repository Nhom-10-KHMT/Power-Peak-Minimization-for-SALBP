"""Repair benchmark records written by run_all.py before the kill-handling fix in salb3pm/bench.py.

When a run had already written its final record but was killed while exiting, the runner
marked it FEAS even when it had no solution. This script turns every FEAS record without a
solution into TO and rewrites summary.csv. With --drop-errors it also deletes the ERROR
records (e.g. Gurobi licence errors when the Internet was down) so that the next run_all.py
call with the same arguments re-runs them.

Usage:  python scripts/fix_results.py medium300_v2 large300 [--drop-errors]
"""

from __future__ import annotations

import sys

import argparse
import json
from pathlib import Path

from salb3pm.bench import RES_ROOT, summarize


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--drop-errors", action="store_true")
    args = ap.parse_args()
    for run in args.runs:
        fixed, dropped = [], []
        for f in sorted((RES_ROOT / run).glob("*/*.json")):
            d = json.loads(f.read_text(encoding="utf-8"))
            if d["status"] == "FEAS" and d.get("solution") is None:
                d["status"] = "TO"
                d.setdefault("stats", {})["fixed_feas_without_solution"] = True
                f.write_text(json.dumps(d), encoding="utf-8")
                fixed.append(f"{d['method']}/{d['instance']}")
            elif args.drop_errors and d["status"] == "ERROR":
                f.unlink()
                dropped.append(f"{d['method']}/{d['instance']}")
        print(f"{run}: FEAS không có lời giải -> TO: {fixed or 'không có'}")
        if args.drop_errors:
            print(f"{run}: đã xóa các bản ghi ERROR (chạy lại bằng đúng lệnh run_all cũ): "
                  f"{dropped or 'không có'}")
        summarize(RES_ROOT / run)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
