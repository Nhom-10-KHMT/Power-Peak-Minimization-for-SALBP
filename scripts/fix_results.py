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
