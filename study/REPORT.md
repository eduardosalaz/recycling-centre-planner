# Solver and formulation screen for the balanced facility location model

First-pass screen, not a benchmark: one run per cell, 20 s limit, one thread per solve,
two solves running at a time on a two-core cloud machine. Model: `bflp_formulations.mod`.
Instances are the step-1 model of Schmitt and Singh (2024) on Bavaria data (cutoff 0.2,
capacity factor 1.5, loose assignment). Solvers: COPT 8.0.6, CPLEX 22.2.0, Gurobi 14.0.0, MOSEK 11.2.0, SCIP 10.0.2, XPRESS 9.8.1 (46.01.02).

Formulations
- base: objective sum cap * (1 - Util)^2 with Open continuous, as published.
- persp: Util^2 replaced by S with the rotated-cone constraint Util^2 <= S * Open, Open binary.

## Continuous relaxation bounds (Gurobi)

| instance | base_relaxation | persp_relaxation | best_integer | base_gap_pct | persp_gap_pct | gap_closed_pct |
|---|---|---|---|---|---|---|
| A_206x139_b70 | 1795146.999 | 1796580.623 | 1808476.609 | 0.737 | 0.658 | 10.755 |
| B_412x279_b70 | 1982333.952 | 2033190.078 | 2046314.004 | 3.127 | 0.641 | 79.487 |
| C_618x558_b70 | 4130414.299 | 4166341.201 | 4186738.927 | 1.345 | 0.487 | 63.785 |
| D_nuremberg_368x234_b50 | 1616286.683 | 1689584.434 | 1691140.502 | 4.426 | 0.092 | 97.921 |

gap_closed_pct is the share of the base relaxation gap closed by the perspective relaxation,
measured against the best integer solution found in the screen.

## Solver screen: time to proven optimality, or remaining gap at 20 s

| solver | formulation | A_206x139_b70 | B_412x279_b70 | C_618x558_b70 | D_nuremberg_368x234_b50 |
|---|---|---|---|---|---|
| gurobi | base | 3.8 s | gap 2.49% | gap 0.98% | gap 3.44% |
| gurobi | persp | 0.6 s | 2.6 s | 4.2 s | 0.9 s |
| cplex | base | 4.3 s | gap 3.37% | gap 1.27% | gap 4.46% |
| cplex | persp | 2.3 s | gap 0.00% | gap 0.05% | 3.7 s |
| xpress | base | gap 0.24% | gap 3.15% | gap 1.19% | gap 8.29% |
| xpress | persp | 0.4 s | 10.9 s | gap 0.00% | 5.7 s |
| copt | base | 9.6 s | gap 0.13% | gap 0.06% | gap 0.04% |
| copt | persp | 1.4 s | gap 0.00% | gap 0.00% | 1.9 s |
| mosek | base | gap 0.57% | gap 5.41% | gap 2.58% | gap 7.22% |
| mosek | persp | gap 0.13% | gap 0.68% | gap 0.82% | gap 0.08% |
| scip | base | 11.9 s | gap 24.18% | gap 205.65% | gap 28.63% |
| scip | persp | 6.7 s | gap 0.23% | gap 0.08% | gap 37.15% |

Every returned solution was re-evaluated outside the solver. Largest difference between a
solver's reported objective and the recomputed one: 1.2e-05 %.
No reported bound exceeded the best known integer value.

Gurobi with Open declared binary in the base formulation (base_binopen):
| instance | result |
|---|---|
| A_206x139_b70 | 3.1 s |
| B_412x279_b70 | gap 2.49% |
| C_618x558_b70 | gap 0.98% |
| D_nuremberg_368x234_b50 | gap 3.38% |

## Full Bavaria instance (2,060 zones, 1,394 sites), Gurobi, 120 s limit

| instance | formulation | status | result | objective_check |
|---|---|---|---|---|
| E_full_2060x1394_b70 | base | limit | gap 3.41% | 8072755.2 |
| E_full_2060x1394_b70 | persp | solved | 102.5 s | 8058437.2 |
| E_full_2060x1394_b30 | base | limit | gap 8.06% | 10237909.2 |
| E_full_2060x1394_b30 | persp | limit | gap 0.00% | 10120542.0 |

## Limits

- Single runs with short limits on a shared two-core machine; timings are indicative only.
- Solver defaults throughout, apart from the gap, time limit and thread count.
- Step-1 model only; the postprocessing step for zones without a pair above the cutoff is not part of this screen.
- An earlier, unscaled version of the perspective constraint (in load units) produced wrong
  "optimal" values with two solvers; the utilization-scaled version used here did not.
