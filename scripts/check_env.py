"""Check that every solver back-end used in the project is installed and usable.

Run:  python scripts/check_env.py
Prints package versions, a smoke test per solver and the effective size limits
of the Gurobi / CPLEX licenses found on this machine.
"""

from __future__ import annotations

import sys

import importlib.metadata as md
import itertools
import random

PACKAGES = ["python-sat", "pypblib", "ortools", "gurobipy", "docplex", "cplex",
            "cnsplots", "matplotlib", "pandas", "numpy"]


def check(name, fn):
    try:
        print(f"[ OK ] {name}: {fn()}")
    except Exception as e:
        print(f"[LỖI] {name}: {str(e).splitlines()[0][:150]}")


def pysat_solvers():
    from pysat.solvers import Solver
    out = []
    for s in ["cadical195", "glucose4", "maplechrono", "minisat22"]:
        with Solver(name=s, bootstrap_with=[[1, 2], [-1]]) as solver:
            out.append(f"{s}={'SAT' if solver.solve() else 'UNSAT'}")
    return ", ".join(out)


def pysat_rc2():
    from pysat.examples.rc2 import RC2
    from pysat.formula import WCNF
    w = WCNF()
    w.append([1, 2])
    w.append([-1], weight=3)
    w.append([-2], weight=1)
    with RC2(w) as rc2:
        rc2.compute()
        return f"cost={rc2.cost} (expected 1)"


def pysat_pbenc():
    """Brute-force check of every PBEnc encoding on random small constraints."""
    from pysat.pb import EncType, PBEnc
    from pysat.solvers import Solver
    rng = random.Random(1)
    encs = ["bdd", "seqcounter", "sortnetwrk", "adder", "binmerge"]
    mismatches = 0
    for _ in range(20):
        n = rng.randint(2, 5)
        lits = list(range(1, n + 1))
        w = [rng.randint(1, 9) for _ in lits]
        k = rng.randint(0, sum(w))
        for e in encs:
            cnf = PBEnc.atmost(lits, w, bound=k, top_id=n, encoding=getattr(EncType, e))
            with Solver(name="cadical195", bootstrap_with=cnf.clauses) as s:
                for a in itertools.product([0, 1], repeat=n):
                    expected = sum(wi for wi, ai in zip(w, a) if ai) <= k
                    if s.solve(assumptions=[l if ai else -l for l, ai in zip(lits, a)]) != expected:
                        mismatches += 1
    if mismatches:
        raise RuntimeError(f"{mismatches} mismatches")
    return f"{', '.join(encs)} correct on 20 random constraints"


def cardenc():
    from pysat.card import CardEnc, EncType
    names = [n for n in ["pairwise", "seqcounter", "sortnetwrk", "cardnetwrk", "bitwise",
                         "ladder", "totalizer", "mtotalizer", "kmtotalizer"] if hasattr(EncType, n)]
    for n in names:
        CardEnc.equals(lits=[1, 2, 3, 4], bound=1, top_id=4, encoding=getattr(EncType, n))
    return "available: " + ", ".join(names)


def cpsat():
    from ortools.sat.python import cp_model
    m = cp_model.CpModel()
    x = m.NewIntVar(0, 10, "x")
    m.Add(x >= 3)
    m.Minimize(x)
    s = cp_model.CpSolver()
    return s.StatusName(s.Solve(m))


def _chain_lp_size(n):
    return n  # n binary vars, n-1 constraints


def gurobi_limit():
    import gurobipy as gp
    env = gp.Env(empty=True)
    env.setParam("OutputFlag", 0)
    env.start()
    ok = 0
    for n in (1000, 2001, 20000):
        m = gp.Model(env=env)
        x = m.addVars(n, vtype="B")
        m.addConstrs(x[i] + x[i + 1] >= 1 for i in range(n - 1))
        m.setObjective(x.sum())
        try:
            m.optimize()
            ok = n
        except gp.GurobiError:
            break
    full = ok == 20000
    return (f"version {'.'.join(map(str, gp.gurobi.version()))}, solved up to {ok} vars"
            + (" -> unrestricted license" if full else " -> SIZE-LIMITED (2000 vars/cons)"))


def cplex_mip_limit():
    from docplex.mp.model import Model
    ok = 0
    for n in (900, 1001, 5000):
        m = Model()
        x = m.binary_var_list(n)
        for i in range(n - 1):
            m.add(x[i] + x[i + 1] >= 1)
        m.minimize(m.sum(x))
        try:
            m.solve()
            ok = n
        except Exception:
            break
    return f"solved up to {ok} vars" + ("" if ok == 5000 else " -> Community edition (1000 vars/cons)")


def cplex_cp_limit():
    from docplex.cp.model import CpoModel
    res = []
    # Community edition caps the search space at 2^1000 (~300 vars with domain 0..9).
    for n in (200, 400):
        m = CpoModel()
        x = [m.integer_var(0, 9) for _ in range(n)]
        m.add(m.sum(x) >= 5)
        m.minimize(m.sum(x))
        try:
            r = m.solve(TimeLimit=5, LogVerbosity="Quiet")
            res.append(f"{n} int vars: {r.get_solve_status()}")
        except Exception as e:
            res.append(f"{n} int vars: LIMIT ({str(e).splitlines()[-1][:60]})")
    return "; ".join(res)


def cnsplots_import():
    import cnsplots  # noqa: F401
    return "import thành công"


def main():
    print("Các gói:")
    for p in PACKAGES:
        try:
            print(f"  {p}=={md.version(p)}")
        except md.PackageNotFoundError:
            print(f"  {p}: CHƯA CÀI")
    print()
    check("Các bộ giải SAT của PySAT", pysat_solvers)
    check("PySAT RC2 (MaxSAT)", pysat_rc2)
    check("PySAT CardEnc", cardenc)
    check("PySAT PBEnc (pypblib)", pysat_pbenc)
    check("OR-Tools CP-SAT", cpsat)
    check("Gurobi", gurobi_limit)
    check("CPLEX MIP", cplex_mip_limit)
    check("CPLEX CP Optimizer", cplex_cp_limit)
    check("cnsplots", cnsplots_import)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
