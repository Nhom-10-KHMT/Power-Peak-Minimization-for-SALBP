from __future__ import annotations

import os
import shlex
import subprocess
import tempfile
from typing import List

from pysat.formula import WCNF


EXTERNAL = {
    "maxhs": os.environ.get("SALB3PM_MAXHS", "wsl maxhs -printSoln -printBstSoln -verb=0 -cpu-lim={timeout} {wcnf}"),
    "evalmaxsat": os.environ.get("SALB3PM_EVALMAXSAT",
                                 "wsl timeout -s TERM {timeout} ~/.local/bin/evalmaxsat {wcnf}"),
}
EXTERNAL_GRACE = 10.0


MEM_ENV = "SALB3PM_MEM_LIMIT_GB"


def _to_wsl_path(path: str) -> str:
    drive, rest = os.path.splitdrive(os.path.abspath(path))
    return f"/mnt/{drive[0].lower()}{rest.replace(os.sep, '/')}"


def solve_wcnf_external(wcnf: WCNF, backend: str, time_limit: float, stats: dict):
    template = EXTERNAL[backend]
    fd, path = tempfile.mkstemp(suffix=".wcnf")
    os.close(fd)
    try:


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

                raise RuntimeError(f"{backend} failed (exit {proc.returncode}): "
                                   f"{proc.stderr.decode(errors='replace')[-300:]}")
        except subprocess.TimeoutExpired as e:
            out = e.stdout or b""
            stats["external_timeout"] = True
            if command.startswith("wsl "):


                subprocess.run(["wsl", "pkill", "-f", file_arg], capture_output=True)
        return _parse_maxsat_output(out.decode("utf-8", errors="replace"), wcnf.nv)
    finally:
        os.remove(path)


def _parse_maxsat_output(out: str, nv: int):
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

    if values is None or status not in ("OPTIMUM FOUND", "SATISFIABLE", "UNKNOWN"):
        return None, False
    assigned = {abs(v): v for v in values}
    if any(v not in assigned for v in range(1, nv + 1)):
        return None, False
    model: List[int] = [assigned[v] for v in range(1, nv + 1)]
    return model, status == "OPTIMUM FOUND"
