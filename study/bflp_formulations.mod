# Balanced facility location model in two formulations, written in utilization
# variables (Util = load / capacity) so that all model coefficients are well scaled.
#   Imbalance        base objective of Schmitt and Singh (2024)
#   Imbalance_Persp  same objective with Util^2 replaced by S, where Persp is the
#                    perspective (rotated second-order cone) constraint
# For the base formulation: drop Persp, fix S and select objective Imbalance.
set USERS;
set FACS;
set PAIRS within {USERS, FACS};
param pop {USERS} >= 0;
param cap {FACS} > 0;
param p {PAIRS} > 0, <= 1;
param budget integer >= 0;
param strict binary default 0;
param w {(i,j) in PAIRS} := pop[i] * p[i,j];
set USERS_A := setof {(i,j) in PAIRS} i;

var Assign {PAIRS} binary;
var Open {FACS} binary;
var Util {FACS} >= 0, <= 1;
var S {FACS} >= 0, <= 1;

minimize Imbalance:
   sum {j in FACS} cap[j] * (1 - Util[j])^2;
minimize Imbalance_Persp:
   sum {j in FACS} cap[j] * (1 - 2 * Util[j] + S[j]);

subject to Util_Def {j in FACS}:
   Util[j] = sum {(i,j) in PAIRS} (w[i,j] / cap[j]) * Assign[i,j];
subject to Budget:
   sum {j in FACS} Open[j] <= budget;
subject to Assign_One {i in USERS_A}:
   strict <= sum {(i,j) in PAIRS} Assign[i,j] <= 1;
subject to Assign_To_Open {(i,j) in PAIRS}:
   Assign[i,j] <= Open[j];
subject to Persp {j in FACS}:
   Util[j]^2 <= S[j] * Open[j];
