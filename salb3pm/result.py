"""Uniform result record returned by every solver."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from .solution import Solution

OPTIMAL = "OPT"
FEASIBLE = "FEAS"      # time limit reached with an incumbent
TIMEOUT = "TO"         # time limit reached without any feasible solution
INFEASIBLE = "INFEAS"
ERROR = "ERROR"


@dataclass
class SolveResult:
    method: str
    instance: str
    status: str = TIMEOUT
    peak: Optional[int] = None
    lower_bound: Optional[int] = None
    time: float = 0.0                 # total wall-clock time including model building
    solution: Optional[Solution] = None
    stats: dict = field(default_factory=dict)   # n_vars, n_clauses, build_time, ...

    def to_dict(self) -> dict:
        return {
            "method": self.method, "instance": self.instance, "status": self.status,
            "peak": self.peak, "lower_bound": self.lower_bound, "time": round(self.time, 3),
            "solution": self.solution.to_dict() if self.solution else None,
            "stats": self.stats,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "SolveResult":
        sol = Solution.from_dict(d["solution"]) if d.get("solution") else None
        return cls(method=d["method"], instance=d["instance"], status=d["status"],
                   peak=d.get("peak"), lower_bound=d.get("lower_bound"), time=d.get("time", 0.0),
                   solution=sol, stats=d.get("stats", {}))
