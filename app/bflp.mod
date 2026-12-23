# Balanced facility location model
# Schmitt and Singh (2024), INFORMS Journal on Computing, doi:10.1287/ijoc.2022.0308
#
# Choose which sites stay open and assign each user zone to one open site,
# balancing total access against even utilization of the open sites.
#
# Two equivalent formulations of the balance objective are provided:
#   Imbalance        the published form, sum cap * (1 - Util)^2
#   Imbalance_Persp  the perspective form: Util^2 is replaced by S and the
#                    rotated-cone constraint Persp links S, Util and Open.
# Both have the same integer solutions. The perspective form has a tighter
# continuous relaxation and solves much faster. To use the published form,
# drop Persp, fix S and select objective Imbalance.

set USERS;                              # population zones (ZIP codes, postcodes)
set FACS;                               # candidate sites
set PAIRS within {USERS, FACS};         # zone-site pairs that may be assigned

param pop {USERS} >= 0;                 # population of each zone
param cap {FACS} > 0;                   # capacity of each site, in persons
param p {PAIRS} > 0, <= 1;              # share of zone i willing to travel to site j
param budget integer >= 0;              # maximum number of open sites
param strict binary default 0;          # 1: every zone with a pair must be assigned

# Scenario controls: force sites open or closed, and fix earlier assignments
param open_lb {FACS} binary default 0;
param open_ub {j in FACS} binary >= open_lb[j], default 1;
param assign_lb {PAIRS} binary default 0;

param w {(i,j) in PAIRS} := pop[i] * p[i,j];     # expected visitors from i at j
set USERS_A := setof {(i,j) in PAIRS} i;         # zones with at least one pair

var Assign {(i,j) in PAIRS} binary >= assign_lb[i,j];
var Open {j in FACS} binary >= open_lb[j], <= open_ub[j];
var Util {FACS} >= 0, <= 1;             # utilization = visitors / capacity
var S {FACS} >= 0, <= 1;                # stands in for Util^2 in the perspective form

minimize Imbalance:
   sum {j in FACS} cap[j] * (1 - Util[j])^2;

minimize Imbalance_Persp:
   sum {j in FACS} cap[j] * (1 - 2 * Util[j] + S[j]);

# Alternative objective used for the price-of-fairness comparison
maximize Access:
   sum {j in FACS} cap[j] * Util[j];

subject to Util_Def {j in FACS}:
   Util[j] = sum {(i,j) in PAIRS} (w[i,j] / cap[j]) * Assign[i,j];

subject to Budget:
   sum {j in FACS} Open[j] <= budget;

subject to Assign_One {i in USERS_A}:
   strict <= sum {(i,j) in PAIRS} Assign[i,j] <= 1;

subject to Assign_To_Open {(i,j) in PAIRS}:
   Assign[i,j] <= Open[j];

# Perspective constraint: a site open at fraction Open with utilization Util
# is charged Util^2 / Open, which equals Util^2 when the site is fully open.
subject to Persp {j in FACS}:
   Util[j]^2 <= S[j] * Open[j];
