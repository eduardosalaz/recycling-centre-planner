"""
Scenario logic for the recycling-centre planner: solve a closure scenario,
evaluate an assignment, and build the nearest-open-site comparison.
"""

import numpy as np
import pandas as pd

from bflp import solve_bflp
from instances import KM_PER_MILE, geodesic_km


def solve_scenario(inst, closures, forced_open=(), forced_closed=(), cutoff=0.2,
                   strict=False, objective="Imbalance", formulation="perspective",
                   solver="gurobi", mipgap=5e-3, timelimit=60, threads=1, diagnostics=None):
    """
    Solve with at most len(sites) - closures open sites. Returns None if no plan
    was found; diagnostics (a dict) then receives the failed step and solver status.
    """
    budget = len(inst.facs) - int(closures)
    return solve_bflp(inst.users, inst.facs, inst.pop, inst.cap, inst.prob_series(),
                      budget=budget, cutoff=cutoff, strict=strict, objective=objective,
                      formulation=formulation, solver=solver, mipgap=mipgap, timelimit=timelimit, threads=threads,
                      forced_open=list(forced_open), forced_closed=list(forced_closed),
                      diagnostics=diagnostics)


def nearest_assignment(inst, open_facs):
    """Every zone goes to the open site it is most willing to travel to (its nearest)."""
    best = inst.prob[list(open_facs)].idxmax(axis=1)
    return best.to_dict()


def evaluate(inst, open_facs, assignment):
    """
    Site table, zone table and headline figures for a set of open sites and an
    assignment of zones to sites. Works for any assignment, including one that
    overloads sites.
    """
    open_set = set(open_facs)
    z = inst.zones.copy()
    z["site"] = pd.Series(assignment)
    assigned = z["site"].notna()
    za = z[assigned]
    p = inst.prob.to_numpy()[inst.prob.index.get_indexer(za.index),
                             inst.prob.columns.get_indexer(za["site"])]
    z.loc[assigned, "willingness"] = p
    z["visitors"] = z["population"] * z["willingness"]
    dist = geodesic_km(za["lat"], za["lon"],
                       inst.sites.loc[za["site"], "lat"], inst.sites.loc[za["site"], "lon"])
    z.loc[assigned, "distance"] = dist / (KM_PER_MILE if inst.unit == "miles" else 1.0)
    z["site_label"] = z["site"].map(inst.sites["label"])

    s = inst.sites.copy()
    s["open"] = s.index.isin(open_set)
    s["visitors"] = z.groupby("site")["visitors"].sum().reindex(s.index).fillna(0.0)
    s["zones_served"] = z.groupby("site").size().reindex(s.index).fillna(0).astype(int)
    s["utilization"] = 100 * s["visitors"] / s["capacity"]

    util = s.loc[s["open"], "utilization"]
    d = z["distance"].dropna()
    kpis = {
        "open_sites": int(s["open"].sum()),
        "access_pct": 100 * z["visitors"].sum() / z["population"].sum(),
        # visitors beyond a site's capacity are not counted as served
        "access_capped_pct": 100 * np.minimum(s["visitors"], s["capacity"]).sum()
                             / z["population"].sum(),
        "dist_p10": float(np.percentile(d, 10)) if len(d) else np.nan,
        "dist_p50": float(np.percentile(d, 50)) if len(d) else np.nan,
        "dist_p90": float(np.percentile(d, 90)) if len(d) else np.nan,
        "util_p50": float(util.median()) if len(util) else np.nan,
        "util_max": float(util.max()) if len(util) else np.nan,
        "sites_over_70": int((util > 70).sum()),
        "sites_over_capacity": int((util > 100 + 1e-6).sum()),
        "unassigned_zones": int((~assigned).sum()),
    }
    return {"kpis": kpis, "sites": s, "zones": z}


def closure_sweep(inst, closure_counts, progress=None, **solve_kwargs):
    """
    Solve the model for each number of closures. Returns one row per count and
    reports whether the closed sets are nested (each contains the previous one).
    """
    rows, prev_closed, all_nested = [], None, True
    for n, k in enumerate(closure_counts):
        res = solve_scenario(inst, k, **solve_kwargs)
        if progress:
            progress((n + 1) / len(closure_counts), k)
        if res is None:
            rows.append({"closures": k, "status": "infeasible"})
            continue
        ev = evaluate(inst, res["open_facs"], res["assignment"])
        closed = set(inst.facs) - set(res["open_facs"])
        nested = None if prev_closed is None else prev_closed <= closed
        if nested is False:
            all_nested = False
        newly = sorted(inst.sites.loc[list(closed - (prev_closed or set())), "label"])
        rows.append({"closures": k, "status": res["main_status"], **ev["kpis"],
                     "closed_count": len(closed), "nested_with_previous": nested,
                     "newly_closed": ", ".join(newly) if prev_closed is not None else ""})
        prev_closed = closed
    return pd.DataFrame(rows), all_nested
