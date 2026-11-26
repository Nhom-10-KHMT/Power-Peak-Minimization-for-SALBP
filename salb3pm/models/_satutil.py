from __future__ import annotations

import threading
from typing import Optional


def is_interruptible(sat_solver: str) -> bool:
    return not sat_solver.startswith("cadical")


def timed_solve(solver, remaining: float, interruptible: bool) -> Optional[bool]:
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
