"""SALB3PM instance: data model, Scholl .IN2 parser and compact JSON (de)serialization.

Indices are 0-based internally: tasks 0..n-1, stations 0..m-1, periods 0..c-1.
A precedence (i, j) means i ≺ j.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import List, Tuple


@dataclass
class Instance:
    name: str
    n: int
    m: int
    c: int
    t: List[int]                      # processing times
    w: List[int]                      # power drawn per period while running
    prec: List[Tuple[int, int]]       # (i, j): i precedes j
    meta: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.prec = [tuple(p) for p in self.prec]
        if len(self.t) != self.n or len(self.w) != self.n:
            raise ValueError(f"{self.name}: t/w length does not match n={self.n}")
        for i, j in self.prec:
            if not (0 <= i < self.n and 0 <= j < self.n) or i == j:
                raise ValueError(f"{self.name}: bad precedence ({i}, {j})")
        if max(self.t) > self.c:
            raise ValueError(f"{self.name}: a task is longer than the cycle time")

    @property
    def tasks(self) -> range:
        return range(self.n)

    @property
    def stations(self) -> range:
        return range(self.m)

    @property
    def periods(self) -> range:
        return range(self.c)

    def start_window(self, i: int) -> range:
        """Feasible start times T^i = {0, ..., c - t_i}."""
        return range(self.c - self.t[i] + 1)

    def predecessors(self) -> List[List[int]]:
        pred: List[List[int]] = [[] for _ in self.tasks]
        for i, j in self.prec:
            pred[j].append(i)
        return pred

    def successors(self) -> List[List[int]]:
        succ: List[List[int]] = [[] for _ in self.tasks]
        for i, j in self.prec:
            succ[i].append(j)
        return succ

    def to_dict(self) -> dict:
        d = asdict(self)
        d["prec"] = [list(p) for p in self.prec]
        return d

    def save(self, path: Path | str) -> None:
        """One top-level field per line: short files and readable git diffs."""
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        fields = [f'  "{k}": {json.dumps(v, separators=(",", ":"))}' for k, v in self.to_dict().items()]
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write("{\n" + ",\n".join(fields) + "\n}\n")

    @classmethod
    def from_dict(cls, d: dict) -> "Instance":
        return cls(name=d["name"], n=d["n"], m=d["m"], c=d["c"], t=list(d["t"]),
                   w=list(d["w"]), prec=[tuple(p) for p in d["prec"]], meta=d.get("meta", {}))


def load_instance(path: Path | str) -> Instance:
    with open(path, encoding="utf-8") as f:
        return Instance.from_dict(json.load(f))


def parse_alb(path: Path | str) -> Tuple[int, List[int], List[Tuple[int, int]]]:
    """Parse an .alb file of the SALBP 2013 benchmark (Otto, Otto & Scholl 2013).

    Sections: <number of tasks>, <cycle time>, <order strength>, <task times> ("id time"),
    <precedence relations> ("i,j", 1-indexed), <end>. Returns (c, times, precedences).
    """
    sections: dict = {}
    current = None
    with open(path, encoding="latin-1") as f:
        for raw in f:
            ln = raw.strip()
            if not ln:
                continue
            if ln.startswith("<") and ln.endswith(">"):
                current = ln[1:-1].strip().lower()
                sections[current] = []
            elif current is not None:
                sections[current].append(ln)
    n = int(sections["number of tasks"][0])
    c = int(sections["cycle time"][0])
    times = [0] * n
    for ln in sections["task times"]:
        k, tk = ln.split()
        times[int(k) - 1] = int(tk)
    prec = []
    for ln in sections.get("precedence relations", []):
        a, b = (int(x) for x in ln.split(","))
        prec.append((a - 1, b - 1))
    return c, times, prec


def parse_in2(path: Path | str) -> Tuple[List[int], List[Tuple[int, int]]]:
    """Parse a Scholl SALBP .IN2 file.

    Format: n, then n task times (one per line), then precedence pairs "i,j"
    (1-indexed) terminated by "-1,-1". Returns 0-indexed (times, precedences).
    """
    with open(path, encoding="latin-1") as f:
        lines = [ln.strip() for ln in f if ln.strip()]
    n = int(lines[0])
    times = [int(x) for x in lines[1:1 + n]]
    prec: List[Tuple[int, int]] = []
    for ln in lines[1 + n:]:
        a, b = (int(x) for x in ln.replace(" ", "").split(","))
        if a == -1 and b == -1:
            break
        prec.append((a - 1, b - 1))
    return times, prec
