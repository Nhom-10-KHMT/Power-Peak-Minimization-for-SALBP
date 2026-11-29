"""Solver back-ends and the method registry used by the benchmark scripts."""

from __future__ import annotations

from functools import partial
from typing import Callable, Dict


def _registry() -> Dict[str, Callable]:
    from .cp import solve_cplex_cp, solve_cpsat
    from .hybrid import solve_hybrid
    from .ilp import solve_cplex_mip, solve_gurobi
    from .maxsat import solve_maxsat
    from .sat_inc import solve_sat_inc
    from .sat_iter import solve_sat_iter

    return {
        "sat-iter": partial(solve_sat_iter, method_name="sat-iter"),
        "sat-iter-shrink": partial(solve_sat_iter, shrink_cuts=True, method_name="sat-iter-shrink"),
        "sat-inc": partial(solve_sat_inc, method_name="sat-inc"),
        "sat-inc-glucose": partial(solve_sat_inc, sat_solver="glucose4", method_name="sat-inc-glucose"),
        "sat-inc-order": partial(solve_sat_inc, encoding="order", method_name="sat-inc-order"),
        "sat-inc-order-ubold": partial(solve_sat_inc, encoding="order", ub_mode="old",
                                       method_name="sat-inc-order-ubold"),
        "hybrid-cpsat-sat-inc-order": solve_hybrid,
        "sat-iter-order": partial(solve_sat_iter, encoding="order", shrink_cuts=True,
                                  method_name="sat-iter-order"),
        "maxsat-bin-order-rc2": partial(solve_maxsat, peak_repr="binary", encoding="order", backend="rc2",
                                        method_name="maxsat-bin-order-rc2"),
        "maxsat-bin-order-maxhs": partial(solve_maxsat, peak_repr="binary", encoding="order",
                                          backend="maxhs", method_name="maxsat-bin-order-maxhs"),
        "maxsat-unary-rc2": partial(solve_maxsat, peak_repr="unary", backend="rc2",
                                    method_name="maxsat-unary-rc2"),
        "maxsat-bin-rc2": partial(solve_maxsat, peak_repr="binary", backend="rc2",
                                  method_name="maxsat-bin-rc2"),
        "maxsat-unary-maxhs": partial(solve_maxsat, peak_repr="unary", backend="maxhs",
                                      method_name="maxsat-unary-maxhs"),
        "maxsat-bin-maxhs": partial(solve_maxsat, peak_repr="binary", backend="maxhs",
                                    method_name="maxsat-bin-maxhs"),
        "maxsat-unary-evalmaxsat": partial(solve_maxsat, peak_repr="unary", backend="evalmaxsat",
                                           method_name="maxsat-unary-evalmaxsat"),
        "maxsat-bin-evalmaxsat": partial(solve_maxsat, peak_repr="binary", backend="evalmaxsat",
                                         method_name="maxsat-bin-evalmaxsat"),
        "maxsat-bin-order-evalmaxsat": partial(solve_maxsat, peak_repr="binary", encoding="order",
                                               backend="evalmaxsat", method_name="maxsat-bin-order-evalmaxsat"),
        "gurobi": solve_gurobi,
        "cplex-mip": solve_cplex_mip,
        "cplex-cp": solve_cplex_cp,
        "cpsat": solve_cpsat,
    }


def get_method(name: str) -> Callable:
    reg = _registry()
    if name not in reg:
        raise KeyError(f"unknown method '{name}'; available: {', '.join(reg)}")
    return reg[name]


def method_names():
    return list(_registry())
