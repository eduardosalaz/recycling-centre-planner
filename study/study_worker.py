"""One solve of one instance with one solver and one formulation. Prints a JSON line.
Formulations: base (Open continuous, as published), base_binopen (Open binary),
persp (perspective constraint, Open binary). relax=1 solves the continuous relaxation.
For integer solves the objective is recomputed from the returned assignment
(objective_check), together with basic feasibility checks."""
import json, pickle, sys, time
from amplpy import AMPL

def main(model, inst_path, solver, form, timelimit, relax):
    d = pickle.load(open(inst_path, "rb"))
    ampl = AMPL()
    ampl.read(model)
    ampl.set["USERS"] = d["users"]; ampl.set["FACS"] = d["facs"]
    ampl.param["pop"] = d["pop"]; ampl.param["cap"] = d["cap"]
    ampl.set_data(d["pairs"], "PAIRS")
    ampl.param["budget"] = d["budget"]
    if form.startswith("base"):
        obj = "Imbalance"
        ampl.eval("drop Persp; fix {j in FACS} S[j] := 0; objective Imbalance;")
        if form == "base":
            ampl.eval("let {j in FACS} Open[j].relax := 1;")
    else:
        obj = "Imbalance_Persp"
        ampl.eval("objective Imbalance_Persp;")
    if relax:
        ampl.option["relax_integrality"] = 1
    ampl.option["solver"] = solver
    ampl.option[solver + "_options"] = f"outlev=0 mipgap=0 timelim={timelimit} threads=1 bestbound=1"
    t = time.time()
    ampl.solve(verbose=False)
    out = {"instance": d["name"], "solver": solver, "formulation": form, "relax": int(relax),
           "status": ampl.solve_result, "wall_s": round(time.time() - t, 2),
           "message": ampl.get_value("solve_message").splitlines()[0][:120]}
    try:
        out["objective"] = ampl.get_objective(obj).value()
    except Exception:
        out["objective"] = None
    try:
        out["bound"] = ampl.get_value(obj + ".bestbound")
    except Exception:
        out["bound"] = None
    if not relax and out["objective"] is not None:
        a = ampl.get_data("{(i,j) in PAIRS: Assign[i,j] > 0.5} w[i,j]").to_pandas()
        a.index.names = ["i", "j"]
        load = a.iloc[:, 0].groupby(level="j").sum()
        cap = d["cap"]
        out["objective_check"] = float(sum(c * (1 - load.get(j, 0.0) / c) ** 2 for j, c in cap.items()))
        out["max_util_check"] = float(max(load.get(j, 0.0) / c for j, c in cap.items()))
        out["sites_used"] = int(len(load))
        out["budget"] = d["budget"]
        out["zones_assigned_twice"] = int((a.groupby(level="i").size() > 1).sum())
        out["fractional_assign"] = int(ampl.get_value("card({(i,j) in PAIRS: Assign[i,j] > 1e-4 and Assign[i,j] < 1 - 1e-4})"))
    print("RESULT " + json.dumps(out))

if __name__ == "__main__":
    a = sys.argv
    main(a[1], a[2], a[3], a[4], float(a[5]), int(a[6]))
