"""
Reproduce published Bavaria results with the AMPL port and compare.

Reference values are copied from the result tables in
https://github.com/INFORMSJoC/2022.0308/tree/master/results
(cutoff_results.xlsx, overall_results.xlsx, greedy_results_cutoff.xlsx,
strict_vs_loose_results.xlsx). All use cutoff 0.2, capacity factor 1.5,
loose assignment plus postprocessing. The published runs stopped at a 0.5% MIP gap.

Usage:
    python validate_bavaria.py /path/to/2022.0308/data [--full] [--budgets 0.7 0.3] [--gap 1e-4]
        [--timelimit 900] [--formulation perspective|base]
"""

import argparse
import time

import pandas as pd

from bavaria_data import load_bavaria
from bflp import solve_bflp, summarize

# (zones, sites, budget factor) -> published objective value after postprocessing
SMALL = {
    (206, 139, 0.7): 1807897.975526,
    (206, 279, 0.7): 3149664.847085,
    (412, 279, 0.7): 2045735.370670,
    (412, 418, 0.7): 3516904.569149,
    (618, 558, 0.7): 4186269.943562,
}
# budget factor -> (published objective or None, published overall access in %)
FULL = {
    1.0: (None, 62.198630),
    0.9: (None, 61.854502),
    0.8: (None, 61.235349),
    0.7: (8041675.797427, 60.391674),
    0.6: (None, 59.132230),
    0.5: (None, 57.558410),
    0.4: (None, 55.350755),
    0.3: (10079376.755772, 52.595353),
}


def run(users, facs, pop, cap, prob, bf, mipgap, timelimit, solver, formulation):
    t = time.time()
    res = solve_bflp(users, facs, pop, cap, prob, budget=round(bf * len(facs)),
                     cutoff=0.2, strict=False, solver=solver, mipgap=mipgap,
                     timelimit=timelimit, threads=1, formulation=formulation)
    out = {"zones": len(users), "sites": len(facs), "budget_factor": bf,
           "formulation": formulation, "mipgap": mipgap, "status": res["main_status"], "objective": res["objective_value"],
           "wall_s": time.time() - t}
    out.update(summarize(res, users, facs, pop, cap, prob))
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("data_dir")
    ap.add_argument("--full", action="store_true", help="also run the full 2060 x 1394 instance")
    ap.add_argument("--budgets", type=float, nargs="*", default=sorted(FULL, reverse=True))
    ap.add_argument("--timelimit", type=float, default=900, help="seconds per full-instance solve")
    ap.add_argument("--small-timelimit", type=float, default=120, help="seconds per small-instance solve")
    ap.add_argument("--solver", default="gurobi")
    ap.add_argument("--formulation", default="perspective", choices=["perspective", "base"])
    ap.add_argument("--gap", type=float, default=5e-3,
                    help="MIP gap for the full-instance solves (the paper used 0.5%%)")
    ap.add_argument("--out", default="validation_results.csv")
    args = ap.parse_args()

    users, facs, pop, cap, prob, _ = load_bavaria(args.data_dir)
    rows = []
    for (nu, nf, bf), ref in SMALL.items():
        # zero gap, so the comparison does not depend on where a 0.5% search stops
        row = run(users[:nu], facs[:nf], pop, cap, prob, bf, 0.0, args.small_timelimit, args.solver, args.formulation)
        row.update(ref_objective=ref, ref_access_pct=None)
        rows.append(row)
        print(row, flush=True)
    if args.full:
        for bf in args.budgets:
            ref_obj, ref_acc = FULL[bf]
            row = run(users, facs, pop, cap, prob, bf, args.gap, args.timelimit, args.solver, args.formulation)
            row.update(ref_objective=ref_obj, ref_access_pct=ref_acc)
            rows.append(row)
            print(row, flush=True)

    df = pd.DataFrame(rows)
    df["objective_diff_pct"] = 100 * (df["objective"] - df["ref_objective"]) / df["ref_objective"]
    df["access_diff_pts"] = df["overall_access_pct"] - df["ref_access_pct"]
    df.to_csv(args.out, index=False)
    print(df.to_string())
