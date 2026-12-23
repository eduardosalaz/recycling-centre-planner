"""
Recycling-centre network planner.

Streamlit front end for the balanced facility location model (bflp.mod).
Run with:  streamlit run app.py
"""

import hashlib
import io
import os

import altair as alt
import numpy as np
import pandas as pd
import pydeck as pdk
import streamlit as st
from amplpy import modules

from instances import CURVES, SITE_COLUMNS, ZONE_COLUMNS, bavaria_instance, csv_instance
from scenario import closure_sweep, evaluate, nearest_assignment, solve_scenario

HERE = os.path.dirname(os.path.abspath(__file__))
# the Bavaria files may sit next to app.py or in the project's data folder
DATA_DIR = next((d for d in (os.path.join(HERE, "data"), os.path.join(os.path.dirname(HERE), "data"))
                 if os.path.exists(os.path.join(d, "users_and_facilities.xlsx"))),
                os.path.join(HERE, "data"))
MIQP_SOLVERS = ["gurobi", "cplex", "xpress", "copt", "mosek", "scip", "cbc"]
BAVARIA_PREFIXES = ["63", "80", "81", "82", "83", "84", "85", "86", "87", "88", "89",
                    "90", "91", "92", "93", "94", "95", "96", "97"]
MODEL, NEAREST = "Model assignment", "Nearest open site"

# Colours: two categorical slots for the two assignment rules, one sequential
# blue ramp for utilization, one reserved status colour for sites above capacity.
PALETTE = {
    "light": {"model": "#257de0", "nearest": "#f47230", "muted": "#666666", "ring": "#ffffff"},
    "dark": {"model": "#338ced", "nearest": "#e76624", "muted": "#9c9c9c", "ring": "#191919"},
}
BLUE_RAMP = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
CRITICAL = "#dc3c3d"

st.set_page_config(page_title="Recycling-centre network planner", layout="wide")


def theme():
    try:
        return "dark" if st.context.theme.type == "dark" else "light"
    except Exception:
        return "light"


def rgb(hex_colour, alpha=255):
    h = hex_colour.lstrip("#")
    return [int(h[i:i + 2], 16) for i in (0, 2, 4)] + [alpha]


def utilization_colour(u):
    if u > 100 + 1e-6:
        return rgb(CRITICAL)
    return rgb(BLUE_RAMP[min(int(max(u, 0) / 100 * len(BLUE_RAMP)), len(BLUE_RAMP) - 1)])


# ---------------------------------------------------------------- data ------

@st.cache_resource(show_spinner="Loading the Bavaria instance...")
def load_bavaria_cached(data_dir, prefixes, cap_factor):
    return bavaria_instance(data_dir, list(prefixes) or None, cap_factor)


@st.cache_resource(show_spinner="Building the instance from the uploaded files...")
def load_csv_cached(zones_bytes, sites_bytes, curve, cap_factor):
    return csv_instance(pd.read_csv(io.BytesIO(zones_bytes)), pd.read_csv(io.BytesIO(sites_bytes)),
                        curve, cap_factor)


def template_csv(columns, rows):
    return pd.DataFrame(rows, columns=columns).to_csv(index=False).encode()


with st.sidebar:
    st.header("Data")
    source = st.radio("Source", ["Bavaria (published instance)", "Upload CSV files"],
                      label_visibility="collapsed")
    inst, inst_key = None, None
    if source.startswith("Bavaria"):
        data_dir = st.text_input(
            "Folder with the published data files",
            os.environ.get("BFLP_DATA_DIR", DATA_DIR),
            help="Must contain users_and_facilities.xlsx and travel_dict.json.pbz2 from "
                 "github.com/INFORMSJoC/2022.0308 (folder data).")
        prefixes = st.multiselect(
            "ZIP-code regions (first two digits)", BAVARIA_PREFIXES, ["90", "91", "92"],
            help="Leave empty for all of Bavaria (2,060 zones, 1,394 sites). "
                 "Mid-range closure counts on the full state can take many minutes.")
        cap_factor = st.number_input("Capacity factor", 0.1, 5.0, 1.5, 0.1,
                                     help="The published experiments scale capacities by 1.5.")
        needed = ["users_and_facilities.xlsx", "travel_dict.json.pbz2"]
        if all(os.path.exists(os.path.join(data_dir, f)) for f in needed):
            inst = load_bavaria_cached(data_dir, tuple(sorted(prefixes)), cap_factor)
            inst_key = ("bavaria", data_dir, tuple(sorted(prefixes)), cap_factor)
        else:
            st.error("The data files were not found in that folder.")
    else:
        zones_file = st.file_uploader("Zones CSV", type="csv",
                                      help="Columns: " + ", ".join(ZONE_COLUMNS))
        sites_file = st.file_uploader("Sites CSV", type="csv",
                                      help="Columns: " + ", ".join(SITE_COLUMNS))
        c1, c2 = st.columns(2)
        c1.download_button("Zones template", template_csv(
            ZONE_COLUMNS, [["SO14 0", 8200, 50.905, -1.397, "urban"]]), "zones_template.csv")
        c2.download_button("Sites template", template_csv(
            SITE_COLUMNS, [["Southampton", 95000, 50.917, -1.433]]), "sites_template.csv")
        curve = st.selectbox("Willingness-to-travel curve", list(CURVES))
        cap_factor = st.number_input("Capacity factor", 0.1, 5.0, 1.0, 0.1)
        if zones_file and sites_file:
            zb, sb = zones_file.getvalue(), sites_file.getvalue()
            try:
                inst = load_csv_cached(zb, sb, curve, cap_factor)
                inst_key = ("csv", hashlib.sha1(zb + sb).hexdigest(), curve, cap_factor)
            except Exception as err:
                st.error(f"Could not read the files: {err}")

st.title("Recycling-centre network planner")
st.caption("Choose which sites stay open and how residents are assigned, balancing access "
           "against even utilization. Model: Schmitt and Singh (2024), solved with AMPL.")

if inst is None:
    st.info("Select a data source in the sidebar to begin.")
    st.stop()

n_sites = len(inst.facs)
site_label = inst.sites["label"].to_dict()

with st.sidebar:
    st.header("Scenario")
    closures = st.slider("Number of sites to close", 0, n_sites - 1, max(1, round(0.1 * n_sites)),
                         help="A minimum: the model keeps at most this many fewer sites open, "
                              "and sites forced to close can raise the number closed.")
    forced_open = st.multiselect("Sites that must stay open", inst.facs,
                                 format_func=site_label.get)
    forced_closed = st.multiselect("Sites that must close",
                                   [j for j in inst.facs if j not in forced_open],
                                   format_func=site_label.get)
    with st.expander("Model and solver settings"):
        objective = st.selectbox("Objective", ["Balance access and utilization",
                                               "Maximize access only"])
        formulation = st.selectbox(
            "Formulation", ["Perspective (faster)", "Base (as published)"],
            help="Both give the same plans. The perspective form has a tighter relaxation "
                 "and usually proves optimality in seconds.")
        cutoff = st.number_input("Willingness cutoff", 0.0, 0.9, 0.2, 0.05,
                                 help="Zone-site pairs at or below this willingness are left out "
                                      "of the main model; leftover zones are assigned afterwards.")
        strict = st.checkbox("Assign every zone in the main model", False)
        installed = [s for s in MIQP_SOLVERS if s in modules.installed()]
        solver = st.selectbox("Solver", installed or ["gurobi"])
        gap_pct = st.number_input("MIP gap (%)", 0.0, 10.0, 0.1, 0.05)
        timelimit = st.number_input("Time limit per solve (s)", 5, 7200, 60, 5)
        threads = st.number_input("Threads (0 = solver default)", 0, 64, 0)
    run = st.button("Solve scenario", type="primary", width="stretch")

solve_kwargs = dict(forced_open=forced_open, forced_closed=forced_closed, cutoff=cutoff,
                    strict=strict, objective="Access" if objective.startswith("Max") else "Imbalance",
                    formulation="perspective" if formulation.startswith("Persp") else "base",
                    solver=solver, mipgap=gap_pct / 100, timelimit=timelimit, threads=threads)
model_key = (inst_key, cutoff, strict, solve_kwargs["objective"], solve_kwargs["formulation"])
forced_key = (frozenset(forced_open), frozenset(forced_closed))
scenario_key = (closures, forced_key)


def gap_of(res):
    if res.get("main_bound") is None or not res["main_objective"]:
        return None
    return abs(res["main_objective"] - res["main_bound"]) / abs(res["main_objective"])


def failure_message(diag):
    step, status = diag.get("step"), diag.get("status")
    if step == "post" and status == "infeasible":
        return ("The main model found a plan, but the zones it left unassigned (those with no "
                "open site above the willingness cutoff) do not fit into the open sites within "
                "capacity. Lower the willingness cutoff, raise the capacity factor, or close "
                "fewer sites.")
    if step == "post":
        return ("The main model found a plan, but assigning the leftover zones stopped with "
                f"solver status '{status}'. Raise the time limit or try another solver.")
    if status == "infeasible":
        return ("No feasible plan exists for this scenario. Close fewer sites, relax the "
                "sites forced open or closed, or check capacities.")
    return (f"The solver stopped with status '{status}' and returned no plan. Check that the "
            "solver is installed and licensed, or choose another solver in the settings.")


if run:
    diag, res, failure = {}, None, None
    try:
        with st.spinner("Solving..."):
            baselines = st.session_state.setdefault("baselines", {})
            if model_key not in baselines:
                base = solve_scenario(inst, 0, **{**solve_kwargs, "forced_open": (), "forced_closed": ()})
                baselines[model_key] = evaluate(inst, base["open_facs"], base["assignment"]) if base else None
            res = solve_scenario(inst, closures, diagnostics=diag, **solve_kwargs)
        if res is None:
            failure = failure_message(diag)
    except Exception as err:
        res, failure = None, f"The solve could not run with solver '{solver}': {err}"
    if failure:
        st.session_state["result"] = {"key": model_key, "failure": failure}
    else:
        st.session_state["result"] = {
            "key": model_key, "failure": None, "res": res, "closures": closures,
            "scenario": scenario_key,
            "model": evaluate(inst, res["open_facs"], res["assignment"]),
            "nearest": evaluate(inst, res["open_facs"], nearest_assignment(inst, res["open_facs"])),
            "baseline": st.session_state["baselines"].get(model_key),
        }

tab_scenario, tab_path, tab_data = st.tabs(["Scenario", "Closure path", "Data"])

# ------------------------------------------------------------ scenario ------

def kpi_table(model, nearest, unit):
    rows = [("Overall access, within capacity (%)", "access_capped_pct", 1),
            (f"Median trip ({unit})", "dist_p50", 1),
            (f"90th percentile trip ({unit})", "dist_p90", 1),
            ("Median utilization (%)", "util_p50", 1), ("Highest utilization (%)", "util_max", 1),
            ("Sites above 70% utilization", "sites_over_70", 0),
            ("Sites above capacity", "sites_over_capacity", 0)]
    return pd.DataFrame({"Measure": [r[0] for r in rows],
                         MODEL: [f"{model[r[1]]:.{r[2]}f}" for r in rows],
                         NEAREST: [f"{nearest[r[1]]:.{r[2]}f}" for r in rows]})


def utilization_strip(model_sites, nearest_sites):
    pal = PALETTE[theme()]
    frames = []
    for row, (name, df) in enumerate(((MODEL, model_sites), (NEAREST, nearest_sites))):
        d = df[df["open"]][["label", "utilization", "visitors", "capacity"]].copy()
        d["rule"], d["row"] = name, row
        frames.append(d)
    data = pd.concat(frames, ignore_index=True)
    # one horizontal band per rule; a fixed vertical jitter separates overlapping sites
    data["ypos"] = data["row"] + np.random.default_rng(7).uniform(-0.32, 0.32, len(data))
    xmax = max(110.0, float(data["utilization"].max()) * 1.05)
    label_expr = f"datum.value == 0 ? '{MODEL}' : '{NEAREST}'"
    dots = alt.Chart(data).mark_circle(size=70, opacity=0.85, stroke=pal["ring"], strokeWidth=1).encode(
        x=alt.X("utilization:Q", title="Utilization of each open site (%)",
                scale=alt.Scale(domain=[0, xmax], nice=False)),
        y=alt.Y("ypos:Q", title=None, scale=alt.Scale(domain=[-0.75, 1.5], reverse=True),
                axis=alt.Axis(values=[0, 1], labelExpr=label_expr, grid=False, ticks=False,
                              domain=False, labelLimit=200)),
        color=alt.Color("rule:N", legend=None,
                        scale=alt.Scale(domain=[MODEL, NEAREST], range=[pal["model"], pal["nearest"]])),
        tooltip=[alt.Tooltip("label:N", title="Site"), alt.Tooltip("rule:N", title="Assignment"),
                 alt.Tooltip("utilization:Q", title="Utilization (%)", format=".1f"),
                 alt.Tooltip("visitors:Q", title="Visitors", format=",.0f"),
                 alt.Tooltip("capacity:Q", title="Capacity", format=",.0f")])
    cap = pd.DataFrame({"x": [100], "y": [-0.6], "text": ["Capacity"]})
    line = alt.Chart(cap).mark_rule(strokeDash=[4, 4], color=pal["muted"]).encode(x="x:Q")
    text = alt.Chart(cap).mark_text(align="left", dx=6, color=pal["muted"]).encode(
        x="x:Q", y="y:Q", text="text:N")
    return (line + dots + text).properties(height=260)


def scenario_map(ev, inst):
    pal = PALETTE[theme()]
    unit = inst.unit
    z = ev["zones"].dropna(subset=["site"]).copy()
    z["site_lat"] = inst.sites.loc[z["site"], "lat"].to_numpy()
    z["site_lon"] = inst.sites.loc[z["site"], "lon"].to_numpy()
    z["radius"] = 150 + 12 * np.sqrt(z["population"])
    z["title"] = "Zone " + z["label"]
    z["tip"] = ("Population " + z["population"].map("{:,.0f}".format)
                + "\nAssigned to " + z["site_label"] + " (" + z["distance"].map("{:.1f}".format)
                + f" {unit})")
    s = ev["sites"].copy()
    s["radius"] = 400 + 6 * np.sqrt(s["capacity"])
    s["colour"] = s["utilization"].map(utilization_colour)
    over = np.where(s["utilization"] > 100 + 1e-6, " (above capacity)", "")
    s["title"] = "Site " + s["label"]
    s["tip"] = np.where(
        s["open"],
        "Utilization " + s["utilization"].map("{:.1f}".format) + "%"
        + over + "\n" + s["visitors"].map("{:,.0f}".format) + " visitors, capacity "
        + s["capacity"].map("{:,.0f}".format),
        "Closed")
    cols = ["lat", "lon", "radius", "title", "tip"]
    layers = [
        pdk.Layer("LineLayer", z[["lat", "lon", "site_lat", "site_lon"]],
                  get_source_position="[lon, lat]", get_target_position="[site_lon, site_lat]",
                  get_color=rgb(pal["muted"], 70), get_width=1),
        pdk.Layer("ScatterplotLayer", z[cols], get_position="[lon, lat]", get_radius="radius",
                  radius_min_pixels=2, radius_max_pixels=5, get_fill_color=rgb(pal["muted"], 130),
                  pickable=True),
        pdk.Layer("ScatterplotLayer", s.loc[~s["open"], cols], get_position="[lon, lat]",
                  get_radius="radius", radius_min_pixels=5, radius_max_pixels=14, filled=False,
                  stroked=True, get_line_color=rgb(pal["muted"]), line_width_min_pixels=2,
                  pickable=True),
        pdk.Layer("ScatterplotLayer", s.loc[s["open"], cols + ["colour"]], get_position="[lon, lat]",
                  get_radius="radius", radius_min_pixels=6, radius_max_pixels=16,
                  get_fill_color="colour", stroked=True, get_line_color=rgb(pal["ring"]),
                  line_width_min_pixels=1, pickable=True),
    ]
    view = pdk.ViewState(latitude=float(inst.zones["lat"].mean()),
                         longitude=float(inst.zones["lon"].mean()), zoom=7.5)
    span = max(np.ptp(inst.zones["lat"]), np.ptp(inst.zones["lon"]) * 0.65)
    view.zoom = float(np.clip(8.6 - np.log2(max(span, 0.05)), 4, 12))
    return pdk.Deck(layers=layers, initial_view_state=view, map_style=None,
                    tooltip={"html": "<b>{title}</b><div style='white-space:pre-line'>{tip}</div>"})


def map_legend():
    swatches = "".join(f'<span style="display:inline-block;width:22px;height:10px;background:{c}"></span>'
                       for c in BLUE_RAMP)
    st.markdown(
        f'<div style="font-size:0.85rem">Open site utilization: 0% {swatches} 100% '
        f'&nbsp; <span style="display:inline-block;width:10px;height:10px;border-radius:50%;'
        f'background:{CRITICAL}"></span> above capacity &nbsp; '
        f'<span style="display:inline-block;width:8px;height:8px;border-radius:50%;'
        f'border:2px solid #888"></span> closed site &nbsp; '
        f'<span style="display:inline-block;width:7px;height:7px;border-radius:50%;'
        f'background:#888"></span> zone, linked to its site</div>', unsafe_allow_html=True)


with tab_scenario:
    result = st.session_state.get("result")
    if not result or result["key"] != model_key:
        st.info(f"{inst.name}: {len(inst.users):,} zones and {n_sites:,} sites. "
                "Set the scenario in the sidebar and press Solve scenario.")
    elif result.get("failure"):
        st.error(result["failure"])
    else:
        res, model, nearest, base = result["res"], result["model"], result["nearest"], result["baseline"]
        k, unit = model["kpis"], inst.unit
        b = base["kpis"] if base else None
        gap = gap_of(res)
        gap_txt = "" if gap is None else f" Remaining MIP gap {gap:.2%}."
        if gap is not None and res.get("unassigned_after_main"):
            gap_txt = (f" Remaining MIP gap {gap:.2%} in the main model, before the "
                       f"{res['unassigned_after_main']} leftover zones were assigned.")
        if res["main_status"] == "limit":
            st.warning(f"Time limit reached. Showing the best plan found.{gap_txt} "
                       "Raise the time limit in the settings for a tighter result.")
        else:
            st.success(f"Solved in {res['solving_time']:.1f} s.{gap_txt}")
        if result.get("scenario") != scenario_key:
            st.warning(f"Showing the last solved scenario ({result['closures']} closures). The "
                       "number of closures or the forced sites have changed since. Press Solve "
                       "scenario to update.")
        if k["unassigned_zones"]:
            st.warning(f"{k['unassigned_zones']} zones have no site assigned. They are left off "
                       "the map and out of the trip figures.")

        m = st.columns(5)
        m[0].metric("Open sites", f"{k['open_sites']} of {n_sites}")
        m[1].metric("Overall access", f"{k['access_pct']:.1f}%",
                    None if not b else f"{k['access_pct'] - b['access_pct']:+.1f} pts")
        m[2].metric("Median trip", f"{k['dist_p50']:.1f} {unit}",
                    None if not b else f"{k['dist_p50'] - b['dist_p50']:+.1f} {unit}", delta_color="inverse")
        m[3].metric("90th percentile trip", f"{k['dist_p90']:.1f} {unit}",
                    None if not b else f"{k['dist_p90'] - b['dist_p90']:+.1f} {unit}", delta_color="inverse")
        m[4].metric("Highest utilization", f"{k['util_max']:.0f}%",
                    None if not b else f"{k['util_max'] - b['util_max']:+.0f} pts", delta_color="inverse")
        if b:
            st.caption("Changes are relative to the same model with every site open.")
        st.caption("Trip lengths are straight-line distances from each zone to its site, with "
                   "percentiles taken across zones.")

        view = st.radio("Map shows", [MODEL, NEAREST], horizontal=True)
        st.pydeck_chart(scenario_map(model if view == MODEL else nearest, inst), height=520)
        map_legend()

        st.subheader("Model assignment compared with nearest open site")
        st.caption("Both use the same open sites. Under the nearest-site rule every zone goes to "
                   "the open site it is most willing to travel to, with no capacity limit. "
                   "Access counts each site's visitors only up to its capacity, so demand "
                   "sent to a full site is not counted as served.")
        left, right = st.columns([2, 3])
        left.dataframe(kpi_table(k, nearest["kpis"], unit), hide_index=True, width="stretch")
        right.altair_chart(utilization_strip(model["sites"], nearest["sites"]), width="stretch")

        st.subheader("Sites")
        table = model["sites"].assign(
            status=np.where(model["sites"]["open"], "Open", "Closed"),
            nearest_util=nearest["sites"]["utilization"])
        table = table[["label", "status", "capacity", "visitors", "utilization", "nearest_util",
                       "zones_served"]].sort_values(["status", "utilization"], ascending=[False, False])
        st.dataframe(table, hide_index=True, width="stretch", column_config={
            "label": "Site", "status": "Status",
            "capacity": st.column_config.NumberColumn("Capacity", format="%.0f"),
            "visitors": st.column_config.NumberColumn("Visitors", format="%.0f"),
            "utilization": st.column_config.ProgressColumn("Utilization (model)", format="%.0f%%",
                                                           min_value=0, max_value=100),
            "nearest_util": st.column_config.NumberColumn("Utilization (nearest site)", format="%.0f%%"),
            "zones_served": "Zones served"})
        d1, d2, _ = st.columns([1, 1, 3])
        d1.download_button("Download site table", table.to_csv(index=False).encode(), "sites.csv")
        zones_out = model["zones"][["label", "population", "site_label", "distance", "willingness",
                                    "visitors"]].rename(columns={
                                        "label": "zone", "site_label": "site", "distance": f"distance_{unit}"})
        d2.download_button("Download assignment", zones_out.to_csv(index=False).encode(), "assignment.csv")

# -------------------------------------------------------- closure path ------

def path_chart(df, column, title, fmt):
    pal = PALETTE[theme()]
    return alt.Chart(df).mark_line(strokeWidth=2, color=pal["model"],
                                   point=alt.OverlayMarkDef(size=64, filled=True)).encode(
        x=alt.X("closures:Q", title="Sites closed", axis=alt.Axis(tickMinStep=1)),
        y=alt.Y(f"{column}:Q", title=title, scale=alt.Scale(zero=False)),
        tooltip=[alt.Tooltip("closures:Q", title="Sites closed"),
                 alt.Tooltip(f"{column}:Q", title=title, format=fmt)]).properties(height=230)


with tab_path:
    st.caption("Solves the model for a range of closure counts to show how access, trip length "
               "and utilization respond, and whether the closed sets are nested (each plan keeps "
               "the previous closures), which allows closing sites in stages.")
    p1, p2, p3 = st.columns(3)
    path_max = p1.number_input("Up to how many closures", 1, n_sites - 1, min(n_sites - 1, max(2, round(0.2 * n_sites))))
    path_step = p2.number_input("Step", 1, max(1, n_sites // 2), max(1, round(0.025 * n_sites)))
    path_time = p3.number_input("Time limit per step (s)", 5, 3600, 20, 5)
    if st.button("Compute closure path"):
        counts = list(range(0, int(path_max) + 1, int(path_step)))
        bar = st.progress(0.0, "Solving...")
        try:
            df, nested = closure_sweep(
                inst, counts, progress=lambda f, c: bar.progress(f, f"Solved {c} closures"),
                **{**solve_kwargs, "timelimit": path_time})
            st.session_state["path"] = {"key": model_key, "forced": forced_key,
                                        "df": df, "nested": nested}
        except Exception as err:
            st.error(f"The closure path could not run with solver '{solver}': {err}")
        bar.empty()
    path = st.session_state.get("path")
    if path and path["key"] == model_key:
        df = path["df"]
        if path.get("forced") != forced_key:
            st.warning("This path was computed with different forced sites. Press Compute "
                       "closure path to update.")
        ok = df[df["status"] != "infeasible"]
        if len(ok) > 1:
            if path["nested"]:
                st.success("The closed sets are nested across all steps.")
            else:
                st.warning("The closed sets are not nested at every step. Each step is solved only "
                           "to the MIP gap and time limit in the settings, which can break nesting "
                           "between near-equal plans. Tighten both to test it properly.")
            c = st.columns(3)
            c[0].altair_chart(path_chart(ok, "access_pct", "Overall access (%)", ".1f"), width="stretch")
            c[1].altair_chart(path_chart(ok, "dist_p90", f"90th percentile trip ({inst.unit})", ".1f"),
                              width="stretch")
            c[2].altair_chart(path_chart(ok, "util_max", "Highest utilization (%)", ".0f"), width="stretch")
        show = df[[c for c in ["closures", "status", "open_sites", "access_pct", "dist_p50", "dist_p90",
                               "util_p50", "util_max", "nested_with_previous", "newly_closed"]
                   if c in df.columns]]
        st.dataframe(show, hide_index=True, width="stretch", column_config={
            "closures": "Sites closed", "status": "Solver status", "open_sites": "Open sites",
            "access_pct": st.column_config.NumberColumn("Access (%)", format="%.1f"),
            "dist_p50": st.column_config.NumberColumn(f"Median trip ({inst.unit})", format="%.1f"),
            "dist_p90": st.column_config.NumberColumn(f"P90 trip ({inst.unit})", format="%.1f"),
            "util_p50": st.column_config.NumberColumn("Median utilization (%)", format="%.0f"),
            "util_max": st.column_config.NumberColumn("Highest utilization (%)", format="%.0f"),
            "nested_with_previous": "Nested with previous step", "newly_closed": "Newly closed sites"})

# ---------------------------------------------------------------- data ------

with tab_data:
    total_pop, total_cap = inst.zones["population"].sum(), inst.sites["capacity"].sum()
    d = st.columns(4)
    d[0].metric("Zones", f"{len(inst.users):,}")
    d[1].metric("Sites", f"{n_sites:,}")
    d[2].metric("Population", f"{total_pop:,.0f}")
    d[3].metric("Capacity per resident", f"{total_cap / total_pop:.2f}")
    st.caption("Capacity is in persons served and already includes the capacity factor.")
    st.subheader("Sites")
    st.dataframe(inst.sites, hide_index=True, width="stretch")
    st.subheader("Zones")
    st.dataframe(inst.zones, hide_index=True, width="stretch")
