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
| `small300_v3/` | 30 small instances of the 1993 set with the smallest n·c (n ≤ 25), list in `data/instances/small30.txt` | 15 (SAT with CaDiCaL and Glucose, MaxSAT RC2/EvalMaxSAT/MaxHS, Gurobi, CPLEX MIP, CPLEX CP, CP-SAT, hybrid CP-SAT + SAT-inc-O) | 300 s, 1 thread, 3 GB, 8 parallel runs, all methods in one run (29/11/2026) | `9cf0a79` | Tables 8 (bounds), 12, 14, 19, 21; Figs. 3, 5 |
| `ablation300/` | 40 small instances of the 1993 set (n·c ≤ 1000) | SAT-inc with 11 AMO × binmerge and seqcounter × 5 PB encodings | 300 s, 1 thread | `889141c` | Tables 10–11 (RQ2) |
| `medium300_v2/` | 50 of the 72 medium instances, list in `data/instances/medium50.txt` | 14 (SAT, MaxSAT MaxHS/EvalMaxSAT, Gurobi, CPLEX MIP, CPLEX CP, CP-SAT, hybrid) | 300 s, 1 thread, 4 GB, 8 parallel runs | `c20de87`; `sat-iter-order` and `hybrid-cpsat-sat-inc-order` added on 29/11/2026 with `9cf0a79` | Tables 9, 13, 15, 16 (seed 2026), 19; Figs. 4, 6 |
| `large300/` | 20 large instances of the 1993 set (5000 < n·c ≤ 20000, n ≤ 148), list in `data/instances/large20.txt` | 8 (order-encoded SAT-inc/SAT-iter/MaxSAT MaxHS/EvalMaxSAT, Gurobi, CPLEX CP, CP-SAT, hybrid) | 300 s, 1 thread, 5 GB, 4 parallel runs | `4c858b7`; `sat-iter-order` and `hybrid-cpsat-sat-inc-order` added on 29/11/2026 with `9cf0a79` | Tables 17, 19, 22 (RQ5) |
| `medium300_cpsat8t/`, `large300_cpsat8t/` | the instances of `medium300_v2` and `large300` | 1 (CP-SAT) | 300 s, **8 threads**, 4 / 5 GB, 2 parallel runs | `9cf0a79` | text of RQ4/RQ5 and Limitations (CP-SAT with its parallel portfolio) |
| `s2013-300_v2/` | 42 SALBP 2013 instances (n = 20, c = 1000) | 8 (order-encoded SAT-iter/SAT-inc/MaxSAT MaxHS/EvalMaxSAT, Gurobi, CPLEX MIP, CPLEX CP, CP-SAT) | 300 s, 1 thread, 3 GB, 8 parallel runs | `4c858b7` | Tables 18–19 (RQ5) |
| `medium300_seed2027/`, `medium300_seed2028/` | the same 50 medium instances with powers drawn with seeds 2027 and 2028, in `data/instances_seed2027/` and `data/instances_seed2028/` | 3 (SAT-inc-O, MS-bin-O MaxHS, CPLEX CP) | 300 s, 1 thread, 4 GB, 8 parallel runs | `764646c` | Table 16 (robustness to the power values) |
| `ub_comparison.csv` | small instances | — | bounds only, no solving | `1af06a8` | Tables 7–8 |

## Rebuild tables and figures from the saved runs

From the repository root, use the full Python environment in the main README.

```bash
python scripts/analysis/make_figures.py --run small300_v3 --time-limit 300 --best sat-inc-order
python scripts/analysis/make_figures.py --run medium300_v2 --time-limit 300 --suffix _medium
python scripts/analysis/make_figures.py --run large300 --time-limit 300 --suffix _large
python scripts/analysis/extra_tables.py
python scripts/analysis/tab_ub.py --run small300_v3
python scripts/analysis/stat_tests.py
python scripts/ablation.py --run ablation300 --size small --time-limit 300 --summary-only
```

The first six commands write the relevant outputs to `report/tables/` and
`report/figures/`. This includes the two upper-bound tables shared by both
reports. The last command regenerates `ablation_amo.tex` and `ablation_pb.tex`
under `data/results/ablation300/`. The copies under `report/tables/` have the
`tab_` prefix and use `[H]` for table placement.

## Earlier runs (kept for reference, not used in the report)

| Directory | Content | Why it is not used |
|---|---|---|
| `small300/` | 40 small instances × 16 methods (incl. Glucose, MaxHS, CPLEX MIP), 20/10/2026 | first version of the code (energy + compulsory LB, UB = sum of the m largest w, no warm start) |
| `medium300/` | 72 medium instances × 10 methods, 21/10/2026 | first version of the code; superseded by `medium300_v2` |
| `small300_v2/` | 40 small instances × 10 methods, 27/10/2026 | intermediate code version; superseded by `small300_30` |
| `small300_30/` | the 30 instances of `small300_v3` × 14 methods, 10/2026–28/11/2026 | methods added with three code versions (`1af06a8`, `4c858b7`, `764646c`), and the first 8 MaxHS runs include a 6 s WSL boot; superseded by `small300_v3` |
| `s2013-300/` | 42 SALBP 2013 instances × 6 methods, no memory limit | code `708847d` (energy + compulsory LB, UB = sum of the m largest w, no warm start); superseded by `s2013-300_v2` |

Results of different code versions must not be mixed in one comparison: the bounds, the
upper bound of the peak representation and the warm starts differ between versions.

## Known caveats

- In the runs made before `4c858b7` (`ablation300`, the methods of `medium300_v2` run with
  `c20de87`), the constructive heuristic of
  `salb3pm/heuristic.py` stopped after 100 restarts or 2 s. On these instances 100 restarts
  take less than 0.3 s, so the clock never stopped it. Since 12/11/2026 (`4c858b7`, used by
  `large300` and `s2013-300_v2`) the number of restarts depends only on the instance
  (`default_tries`, 100 for n·c ≤ 2·10^5) and there is no clock limit; 100 restarts take up
  to about 0.6 s on `large300` and about 10 s on the `c = 1000` instances of `s2013-300_v2`.
  In every case the heuristic is deterministic: its upper bound is the value in
  `data/instances/catalog.csv` (column `ub`), as checked against the recorded `ub_used`. The solver runner
  now writes the bounds in `lb_used` and `ub_used`, which are exported to
  `summary.csv`. These fields are blank in older records and can be absent when
  the runner terminates before writing a result. The `catalog.csv`
  committed on 25/10/2026 had been produced by an older state of the code and differed on 94
  heuristic values; it has been regenerated.
- Since `03344a3`, `run_all.py` boots WSL and keeps it alive while MaxHS/EvalMaxSAT runs are
  pending, so no run waits for the WSL VM to boot.
- MaxHS and EvalMaxSAT read their WCNF from `/mnt/c` inside WSL at about 5–7 MB/s, and this
  transfer counts towards their time limit (about 2–3 s for the largest medium formula,
  10 s for the largest long-horizon formula, more on the large set).
- Runs were executed 8 at a time (4 for `large300`) on an Intel Core i7-13650HX (6 performance
  + 8 efficiency cores) laptop, so individual running times include some noise.
- 16 runs of `large300` overlapped a system suspend of the laptop (checked against the Windows
  power event log); they were deleted and run again. No run of the other directories overlaps
  a suspend.
- Runs killed while exiting were recorded as `FEAS` without a solution by an earlier runner;
  `scripts/fix_results.py` turned them into `TO` (one run of `medium300_v2`, three of `large300`).
- CaDiCaL cannot be interrupted from PySAT: a CaDiCaL run that hits the limit is killed and
  keeps its last incumbent (`FEAS`); an optimum proved after the limit is counted as `FEAS`
  in the report.
