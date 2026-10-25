"""Weighted MaxSAT models of Zheng et al. (2024) (report §4.4).

hard: Φ_core ∧ power constraint with a unary (30)-(31) or binary (32)-(33) peak
soft: unary (¬U[k], 1)  -> cost = W* - LB
      binary (¬b_j, 2^j) -> cost = W*

Back-ends:
  * "rc2": PySAT RC2 in-process (no internal time limit; the benchmark runner kills it)
  * external WCNF solvers (e.g. MaxHS) through `solve_wcnf_external`.
Neither reports intermediate solutions, so the heuristic solution (heuristic.py), if any,
is reported first as the incumbent: a run killed at the time limit is then FEAS, not TO.
"""

from __future__ import annotations

import os
import shlex
import subprocess
import tempfile
import time
from typing import List, Optional

from pysat.examples.rc2 import RC2, RC2Stratified
from pysat.formula import WCNF

from ..bounds import lower_bound, upper_bound
from ..encoding import make_encoding
from ..encoding.power import BinaryPeak, UnaryPeak
from ..heuristic import cached_heuristic_solution
from ..instance import Instance
from ..result import FEASIBLE, INFEASIBLE, OPTIMAL, TIMEOUT, SolveResult
from ..solution import compute_peak


def build_wcnf(inst: Instance, peak_repr: str, amo: str, pb: str, encoding: str = "direct"):
    lb, ub = lower_bound(inst), upper_bound(inst)
    enc = make_encoding(inst, encoding, amo)
    peak = UnaryPeak(enc, lb, ub, pb=pb) if peak_repr == "unary" else BinaryPeak(enc, lb, ub, pb=pb)
    wcnf = WCNF()
    wcnf.extend(enc.clauses)
    wcnf.extend(peak.clauses)
    for clause, weight in peak.soft():
        wcnf.append(clause, weight=weight)
    return wcnf, enc, peak, lb


def solve_maxsat(inst: Instance, time_limit: float = 600.0, peak_repr: str = "binary", encoding: str = "direct",
                 amo: str = "seqcounter", pb: str = "binmerge", backend: str = "rc2",
                 method_name: Optional[str] = None, on_incumbent=None, **_) -> SolveResult:
    t0 = time.perf_counter()
    wcnf, enc, peak, lb = build_wcnf(inst, peak_repr, amo, pb, encoding)
    build_time = time.perf_counter() - t0
    res = SolveResult(method=method_name or f"maxsat-{peak_repr}-{backend}", instance=inst.name,
                      lower_bound=lb,
                      stats={"n_vars": wcnf.nv, "n_clauses": len(wcnf.hard) + len(wcnf.soft),
                             "n_soft": len(wcnf.soft), "build_time": round(build_time, 3),
                             "encoding": encoding, "amo": amo, "pb": pb, "peak_repr": peak_repr, "backend": backend})
    heur = cached_heuristic_solution(inst)
    if heur is not None:
        res.solution, res.peak, res.status = heur, compute_peak(inst, heur), FEASIBLE
        res.stats["heuristic_peak"] = res.peak
        if on_incumbent is not None:
            res.time = time.perf_counter() - t0
            on_incumbent(res)

    if backend == "rc2":
        cls = RC2Stratified if peak_repr == "binary" else RC2
        with cls(wcnf, solver="cd19") as rc2:
            model = rc2.compute()
        optimal = model is not None
    else:
        model, optimal = solve_wcnf_external(wcnf, backend, time_limit - build_time, res.stats)

    if model is not None:
        sol = enc.decode(model)
        p = compute_peak(inst, sol)
        if optimal or res.peak is None or p < res.peak:
            res.solution, res.peak = sol, p
        res.status = OPTIMAL if optimal else FEASIBLE
        if optimal:
            res.lower_bound = res.peak
    elif optimal:
        res.solution, res.peak, res.status = None, None, INFEASIBLE
    elif res.solution is None:
        res.status = TIMEOUT
    res.time = time.perf_counter() - t0
    return res


# ---------------------------------------------------------------------- external
# Command templates; {wcnf} is replaced by the file path. Configure MaxHS via the
# environment variable SALB3PM_MAXHS, e.g. 'wsl ~/maxhs/bin/maxhs -printSoln {wcnf}'.
# {timeout} (optional) is the remaining time in whole seconds: the solver must stop by
# itself, because killing wsl.exe does not kill the process running inside WSL.
EXTERNAL = {
    "maxhs": os.environ.get("SALB3PM_MAXHS", "wsl maxhs -printSoln -printBstSoln -verb=0 -cpu-lim={timeout} {wcnf}"),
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
        if command.startswith("wsl ") and mem_gb > 0:
            # ulimit inside WSL: the Windows-side runner only sees the small wsl.exe process
            cmd = ["wsl", "bash", "-c", f"ulimit -v {int(mem_gb * 2**20)}; exec {command[4:]}"]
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
                # killing wsl.exe leaves the solver running inside WSL
                exe = shlex.split(command[4:])[0].rsplit("/", 1)[-1]
                subprocess.run(["wsl", "pkill", "-x", exe], capture_output=True)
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
