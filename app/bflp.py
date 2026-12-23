"""
amplpy driver for the balanced facility location model (bflp.mod).

Port of the Pyomo implementation that accompanies
  C. Schmitt and B. Singh (2024), "Quadratic Optimization Models for Balancing
  Preferential Access and Fairness", INFORMS Journal on Computing,
  https://github.com/INFORMSJoC/2022.0308

The solve follows the original two steps:
  1. main model on the zone-site pairs whose travel probability exceeds `cutoff`;
  2. postprocessing model that assigns the zones left without a site to the
     sites opened in step 1, with all earlier decisions fixed.

The balance objective can be solved in two equivalent formulations:
  "perspective" (default)  tighter relaxation, much faster;
  "base"                   the published form.

The AMPL license must be active before running
(python -m amplpy.modules activate <license-uuid>).
"""

import os

import pandas as pd
from amplpy import AMPL

HERE = os.path.dirname(os.path.abspath(__file__))
OK_RESULTS = ("solved", "limit")


def _new_model():
    ampl = AMPL()
    ampl.cd(HERE)
    ampl.read("bflp.mod")
    return ampl


def _load(ampl, users, facs, pop, cap, pairs, budget, strict,
          forced_open=(), forced_closed=(), fixed_assign=None):
    """pairs: Series of travel probabilities indexed by (user, facility)."""
    ampl.set["USERS"] = list(users)
    ampl.set["FACS"] = list(facs)
    ampl.param["pop"] = {i: float(pop[i]) for i in users}
    ampl.param["cap"] = {j: float(cap[j]) for j in facs}
    pairs_df = pairs.rename("p").to_frame()
    pairs_df.index.names = ["USERS", "FACS"]
    ampl.set_data(pairs_df, "PAIRS")
    ampl.param["budget"] = int(budget)
    ampl.param["strict"] = int(bool(strict))
    if forced_open:
        ampl.param["open_lb"] = {j: 1 for j in forced_open}
    if forced_closed:
        ampl.param["open_ub"] = {j: 0 for j in forced_closed}
    if fixed_assign:
        ampl.param["assign_lb"] = {(i, j): 1 for i, j in fixed_assign.items()}


def _solve(ampl, objective, formulation, solver, mipgap, timelimit, threads,
           solver_options, verbose):
    """Select objective and formulation, solve, and return (status, AMPL objective name)."""
    if objective == "Imbalance" and formulation == "perspective":
        name = "Imbalance_Persp"
    else:
        name = objective
        ampl.eval("drop Persp; fix {j in FACS} S[j] := 0;")
    ampl.eval(f"objective {name};")
    ampl.option["solver"] = solver
    opts = f"outlev={int(verbose)} mipgap={mipgap} bestbound=1"
    if threads:
        opts += f" threads={threads}"
    if timelimit:
        opts += f" timelim={timelimit}"
    ampl.option[f"{solver}_options"] = f"{opts} {solver_options}".strip()
    ampl.solve(verbose=verbose)
    return ampl.solve_result, name


def _extract(ampl, name):
    open_vals = ampl.get_variable("Open").get_values().to_dict()
    assign_vals = ampl.get_variable("Assign").get_values().to_dict()
    try:
        bound = ampl.get_value(f"{name}.bestbound")
    except Exception:
        bound = None
    return {
        "open_facs": [j for j, v in open_vals.items() if v > 0.5],
        "assignment": {i: j for (i, j), v in assign_vals.items() if v > 0.5},
        "solver_objective": ampl.get_objective(name).value(),
        "bound": bound,
        "solving_time": ampl.get_value("_solve_elapsed_time"),
    }


def evaluate_objective(assignment, facs, pop, cap, prob, objective="Imbalance"):
    """Objective value recomputed from an assignment, independent of the solver."""
    load = {j: 0.0 for j in facs}
    for i, j in assignment.items():
        load[j] += pop[i] * prob[(i, j)]
    if objective == "Access":
        return sum(load.values())
    return sum(cap[j] * (1 - load[j] / cap[j]) ** 2 for j in facs)


def solve_bflp(users, facs, pop, cap, prob, budget, cutoff=0.2, strict=False,
               objective="Imbalance", formulation="perspective", solver="gurobi",
               mipgap=5e-3, timelimit=20000, threads=1, solver_options="",
               forced_open=(), forced_closed=(), post_solver_options="", verbose=False,
               diagnostics=None):
    """
    Solve the balanced facility location model.

    users, facs : lists of zone and site labels
    pop, cap    : mappings zone -> population and site -> capacity (already scaled)
    prob        : Series of travel probabilities indexed by (zone, site), all pairs
    budget      : maximum number of open sites
    cutoff      : pairs with probability <= cutoff are left out of the main model
    strict      : True forces every zone with a remaining pair to be assigned
    objective   : "Imbalance" (default) or "Access"
    formulation : "perspective" (default) or "base"; applies to "Imbalance" only
    forced_open, forced_closed : sites fixed open or closed in the scenario
    diagnostics : optional dict; when no plan is returned it receives the step
                  that failed ("main" or "post") and the solver status
    Returns a dict with the open sites, the assignment and solve statistics,
    or None if the model is infeasible. objective_value is recomputed from the
    final assignment. main_objective and main_bound are the solver's values for
    the step-1 model and give its remaining MIP gap.
    """
    prob = prob[prob.index.get_level_values(0).isin(set(users))
                & prob.index.get_level_values(1).isin(set(facs))]

    # Step 1: main model
    ampl = _new_model()
    _load(ampl, users, facs, pop, cap, prob[prob > cutoff], budget, strict,
          forced_open, forced_closed)
    status, name = _solve(ampl, objective, formulation, solver, mipgap, timelimit,
                          threads, solver_options, verbose)
    if status not in OK_RESULTS:
        if diagnostics is not None:
            diagnostics.update(step="main", status=status)
        return None
    res = _extract(ampl, name)
    res.update(main_status=status, main_objective=res.pop("solver_objective"),
               main_bound=res["bound"], formulation=formulation,
               unassigned_after_main=len(users) - len(res["assignment"]))
    ampl.close()

    # Step 2: postprocessing for zones left without a site
    if res["unassigned_after_main"] > 0:
        res["bound"] = None        # the step-1 bound does not cover the full model
        left = [i for i in users if i not in res["assignment"]]
        fixed = pd.Series({(i, j): prob[(i, j)] for i, j in res["assignment"].items()})
        extra = prob[prob.index.get_level_values(0).isin(set(left))
                     & prob.index.get_level_values(1).isin(set(res["open_facs"]))]
        post = _new_model()
        closed = [j for j in facs if j not in set(res["open_facs"])]
        _load(post, users, facs, pop, cap, pd.concat([fixed, extra[extra > 0]]),
              len(res["open_facs"]), True, res["open_facs"], closed, res["assignment"])
        status, name = _solve(post, objective, formulation, solver, 0.0, timelimit,
                              threads, post_solver_options, verbose)
        if status not in OK_RESULTS:
            if diagnostics is not None:
                diagnostics.update(step="post", status=status)
            return None
        post_res = _extract(post, name)
        res["assignment"] = post_res["assignment"]
        res["solving_time"] += post_res["solving_time"]
        post.close()
    res["objective_value"] = evaluate_objective(res["assignment"], facs, pop, cap, prob, objective)
    return res


def summarize(res, users, facs, pop, cap, prob):
    """Access and utilization figures for a solution returned by solve_bflp."""
    load = {j: 0.0 for j in res["open_facs"]}
    for i, j in res["assignment"].items():
        load[j] += pop[i] * prob[(i, j)]
    util = pd.Series({j: load[j] / cap[j] for j in res["open_facs"]})
    return {
        "open_sites": len(res["open_facs"]),
        "overall_access_pct": 100 * sum(load.values()) / sum(pop[i] for i in users),
        "util_p10_pct": 100 * util.quantile(0.1),
        "util_p50_pct": 100 * util.quantile(0.5),
        "util_p90_pct": 100 * util.quantile(0.9),
        "util_max_pct": 100 * util.max(),
    }
