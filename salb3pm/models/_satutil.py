"""Time-limited calls to an incremental PySAT solver.

Solvers supporting interruption (Glucose, MiniSat, Maple…) are stopped by a timer.
CaDiCaL in PySAT can neither be interrupted nor releases the GIL; it is called without a
limit and the benchmark runner kills the process at the time limit (keeping the last
incumbent reported through `on_incumbent`).
"""

from __future__ import annotations

import threading
from typing import Optional


def is_interruptible(sat_solver: str) -> bool:
    return not sat_solver.startswith("cadical")


def timed_solve(solver, remaining: float, interruptible: bool) -> Optional[bool]:
    """True/False = SAT/UNSAT, None = time limit reached."""
    if remaining <= 0:
        return None
    if not interruptible:
        return solver.solve()
    timer = threading.Timer(remaining, solver.interrupt)
    timer.start()
    try:
        return solver.solve_limited(expect_interrupt=True)
    finally:
        timer.cancel()
        solver.clear_interrupt()
