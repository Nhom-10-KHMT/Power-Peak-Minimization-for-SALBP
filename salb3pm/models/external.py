"""Calls to external MaxSAT solvers (MaxHS, EvalMaxSAT) running in WSL on a WCNF built in Python.

The WCNF is written in the pre-2022 format (read by both solvers), the solver runs with a
time limit and a memory cap inside WSL, and its MaxSAT Evaluation output is parsed back
into a model.
"""

from __future__ import annotations

import os
import shlex
import subprocess
import tempfile
from typing import List

from pysat.formula import WCNF

# Command templates; {wcnf} is replaced by the file path and {timeout} by the remaining
# time in whole seconds. The solver must stop by itself, because killing wsl.exe does not
# kill the process running inside WSL. "wsl ..." commands run through `bash -c` in WSL.
# Override with the environment variables SALB3PM_MAXHS / SALB3PM_EVALMAXSAT.
#   MaxHS 4.0: own CPU limit; prints its best model on interrupt (-printBstSoln).
#   EvalMaxSAT (built in ~/.local/bin, see README): no hard time limit option, so it is
#   wrapped in `timeout`; when stopped it prints "s UNKNOWN" without a model.
EXTERNAL = {
    "maxhs": os.environ.get("SALB3PM_MAXHS", "wsl maxhs -printSoln -printBstSoln -verb=0 -cpu-lim={timeout} {wcnf}"),
    "evalmaxsat": os.environ.get("SALB3PM_EVALMAXSAT",
                                 "wsl timeout -s TERM {timeout} ~/.local/bin/evalmaxsat {wcnf}"),
}
EXTERNAL_GRACE = 10.0     # extra wall-clock seconds before we kill the solver; must stay below
                          # run_all.py --grace, or the runner kills wsl.exe first
# Memory cap (GB) for solvers run inside WSL, where the runner cannot measure their memory.
# run_all.py passes its --mem-limit through this variable.
MEM_ENV = "SALB3PM_MEM_LIMIT_GB"


def _to_wsl_path(path: str) -> str:
    drive, rest = os.path.splitdrive(os.path.abspath(path))
    return f"/mnt/{drive[0].lower()}{rest.replace(os.sep, '/')}"


def solve_wcnf_external(wcnf: WCNF, backend: str, time_limit: float, stats: dict):
    """Run an external MaxSAT solver; returns (model or None, proven_optimal)."""
    template = EXTERNAL[backend]
    fd, path = tempfile.mkstemp(suffix=".wcnf")
    os.close(fd)
    try:
        # pre-2022 format ("p wcnf nv nc top", hard clauses weighted top): MaxHS 4.0 does
        # not parse the "h ..." lines written by PySAT's WCNF.to_file
        top = sum(wcnf.wght) + 1
        with open(path, "w") as f:
            f.write(f"p wcnf {wcnf.nv} {len(wcnf.hard) + len(wcnf.soft)} {top}\n")
            for cl in wcnf.hard:
                f.write(f"{top} {' '.join(map(str, cl))} 0\n")
            for w, cl in zip(wcnf.wght, wcnf.soft):
                f.write(f"{w} {' '.join(map(str, cl))} 0\n")
        file_arg = _to_wsl_path(path) if template.startswith("wsl") else path
        limit = max(1, int(time_limit))
        command = template.format(wcnf=file_arg, timeout=limit)
        mem_gb = float(os.environ.get(MEM_ENV, "0") or 0)
        if command.startswith("wsl "):
            # ulimit inside WSL: the Windows-side runner only sees the small wsl.exe process
            ulimit = f"ulimit -v {int(mem_gb * 2**20)}; " if mem_gb > 0 else ""
            cmd = ["wsl", "bash", "-c", f"{ulimit}exec {command[4:]}"]
            if mem_gb > 0:
                stats["external_mem_limit_gb"] = mem_gb
        else:
            cmd = shlex.split(command, posix=False)
        try:
            proc = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True,
                                  timeout=limit + EXTERNAL_GRACE)
            out = proc.stdout
            stats["external_returncode"] = proc.returncode
            if proc.returncode != 0 and b"\ns " not in b"\n" + out:
                # no status line: the solver did not run (e.g. not installed) or crashed
                raise RuntimeError(f"{backend} failed (exit {proc.returncode}): "
                                   f"{proc.stderr.decode(errors='replace')[-300:]}")
        except subprocess.TimeoutExpired as e:
            out = e.stdout or b""
            stats["external_timeout"] = True
            if command.startswith("wsl "):
                # killing wsl.exe leaves the solver running inside WSL: kill whatever still
                # has this run's WCNF file on its command line
                subprocess.run(["wsl", "pkill", "-f", file_arg], capture_output=True)
        return _parse_maxsat_output(out.decode("utf-8", errors="replace"), wcnf.nv)
    finally:
        os.remove(path)


def _parse_maxsat_output(out: str, nv: int):
    """Parse MaxSAT Evaluation output ("s ..." status, "v ..." model).

    The model is either a 2020+ bit string ("v 0110...") or the older literal list
    ("v -1 2 3 ...", possibly over several lines). A truncated model (solver killed while
    printing) is discarded. Returns (model over 1..nv or None, proven_optimal).
    """
    status, values = None, None
    for line in out.splitlines():
        line = line.strip()
        if line.startswith("s "):
            status = line[2:].strip()
        elif line.startswith("v "):
            body = line[2:].strip()
            if " " not in body and set(body) <= {"0", "1"} and len(body) >= nv:
                values = [i + 1 if ch == "1" else -(i + 1) for i, ch in enumerate(body)]
            else:
                values = (values or []) + [int(x) for x in body.split() if x != "0"]
    if status == "UNSATISFIABLE":
        return None, True
    # MaxHS -printBstSoln: on a cpu-lim interrupt it prints "s UNKNOWN" plus the best model
    if values is None or status not in ("OPTIMUM FOUND", "SATISFIABLE", "UNKNOWN"):
        return None, False
    assigned = {abs(v): v for v in values}
    if any(v not in assigned for v in range(1, nv + 1)):
        return None, False
    model: List[int] = [assigned[v] for v in range(1, nv + 1)]
    return model, status == "OPTIMUM FOUND"
