# Benchmark results

Every run directory contains one JSON file per (method, instance) in `<method>/<instance>.json`
(status, peak, lower bound, time, verified solution, model size) and a `summary.csv`
written by `scripts/run_all.py`. Every solution was checked by the independent verifier
(`salb3pm/solution.py`), and the optimal values of different methods were cross-checked.

Status: `OPT` optimum proved, `FEAS` solution without proof, `TO` no solution,
`MEMOUT` memory limit exceeded, `ERROR` crash (none in the runs below).

## Runs used in the report (`report/main.tex`)

| Directory | Instances | Methods | Settings | Code version | Report |
|---|---|---|---|---|---|
| `small300_30/` | 30 small instances of the 1993 set with the smallest n·c (n ≤ 25) | 10 (SAT, MaxSAT RC2/EvalMaxSAT, Gurobi, CPLEX CP, CP-SAT) | 300 s, 1 thread, 3 GB, 8 parallel runs | `1af06a8` (energetic LB, heuristic UB, warm starts) | Tables 4, 6–7 (bounds), 11, 13; Figs. 2, 4 |
| `ablation300/` | 40 small instances of the 1993 set (n·c ≤ 1000) | SAT-inc with 11 AMO × binmerge and seqcounter × 5 PB encodings | 300 s, 1 thread | `889141c` | Tables 9–10 (RQ2) |
| `medium300_v2/` | 50 of the 72 medium instances, list in `data/instances/medium50.txt` | 12 (SAT, MaxSAT MaxHS/EvalMaxSAT, Gurobi, CPLEX MIP, CPLEX CP, CP-SAT) | 300 s, 1 thread, 4 GB, 8 parallel runs | `c20de87` | Tables 5, 8, 12, 14; Figs. 3, 5 |
| `s2013-300/` | 42 SALBP 2013 instances (n = 20, c = 1000) | 6 (order-encoded SAT/MaxSAT, Gurobi, CPLEX CP, CP-SAT) | 300 s, 1 thread, no memory limit | `708847d` (**previous code**: energy + compulsory LB, UB = sum of the m largest w, no warm start) | Table 15 (RQ5) |
| `ub_comparison.csv` | small instances | — | bounds only, no solving | `1af06a8` | Tables 6–7 |

Tables and figures are regenerated with
`python scripts/analysis/make_figures.py --run <dir> --time-limit 300 [--suffix _medium]`
and `python scripts/analysis/extra_tables.py`.

## Earlier runs (kept for reference, not used in the report)

| Directory | Content | Why it is not used |
|---|---|---|
| `small300/` | 40 small instances × 16 methods (incl. Glucose, MaxHS, CPLEX MIP), 20/10/2026 | first version of the code (energy + compulsory LB, UB = sum of the m largest w, no warm start) |
| `medium300/` | 72 medium instances × 10 methods, 21/10/2026 | first version of the code; superseded by `medium300_v2` |
| `small300_v2/` | 40 small instances × 10 methods, 27/10/2026 | intermediate code version; superseded by `small300_30` |

Results of different code versions must not be mixed in one comparison: the bounds, the
upper bound of the peak representation and the warm starts differ between versions.

## Known caveats

- The constructive heuristic of `salb3pm/heuristic.py` stopped after 100 restarts or 2 s in
  the runs above. On every instance of these runs, 100 restarts take less than 0.3 s, so the
  clock never stopped it and the heuristic is deterministic: its upper bound is the value in
  `data/instances/catalog.csv` (column `ub`). Since 19/11/2026 the number of restarts depends
  only on the instance (`default_tries`, 100 for n·c ≤ 2·10^5) and every run records the
  bounds it used (`lb_used`, `ub_used` in its JSON and in `summary.csv`). The `catalog.csv`
  committed on 25/10/2026 had been produced by an older state of the code and differed on 94
  heuristic values; it has been regenerated.
- Runs were executed 8 at a time on an Intel Core i7-13650HX (6 performance + 8 efficiency
  cores) laptop, so individual running times include some noise.
- CaDiCaL cannot be interrupted from PySAT: a CaDiCaL run that hits the limit is killed and
  keeps its last incumbent (`FEAS`); an optimum proved after the limit is counted as `FEAS`
  in the report.
