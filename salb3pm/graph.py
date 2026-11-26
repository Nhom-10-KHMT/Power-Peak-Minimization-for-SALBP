from __future__ import annotations

from typing import List, Set, Tuple

from .instance import Instance


def topological_order(adj: List[List[int]]) -> List[int]:
    n = len(adj)
    indeg = [0] * n
    for v in range(n):
        for u in adj[v]:
            indeg[u] += 1
    stack = [v for v in range(n) if indeg[v] == 0]
    order: List[int] = []
    while stack:
        v = stack.pop()
        order.append(v)
        for u in adj[v]:
            indeg[u] -= 1
            if indeg[u] == 0:
                stack.append(u)
    if len(order) != n:
        raise ValueError("precedence graph contains a cycle")
    return order


def transitive_closure(adj: List[List[int]]) -> List[Set[int]]:
    reach: List[Set[int]] = [set() for _ in adj]
    for v in reversed(topological_order(adj)):
        for u in adj[v]:
            reach[v].add(u)
            reach[v] |= reach[u]
    return reach


def _ceil_div(a: int, b: int) -> int:
    return -(-a // b)


def station_windows(inst: Instance) -> List[Tuple[int, int]]:
    succ_all = transitive_closure(inst.successors())
    pred_all = transitive_closure(inst.predecessors())
    windows = []
    for j in inst.tasks:
        head = inst.t[j] + sum(inst.t[p] for p in pred_all[j])
        tail = inst.t[j] + sum(inst.t[s] for s in succ_all[j])
        e = _ceil_div(head, inst.c) - 1
        l = inst.m - _ceil_div(tail, inst.c)
        if e > l:
            raise ValueError(f"{inst.name}: task {j} has an empty station window [{e}, {l}]")
        windows.append((e, l))
    return windows
