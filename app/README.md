# Recycling-centre network planner

AMPL port of the balanced facility location model of Schmitt and Singh (2024,
INFORMS Journal on Computing, doi:10.1287/ijoc.2022.0308) with a Streamlit front end.

## Files

| File | Purpose |
|---|---|
| `bflp.mod` | AMPL model |
| `bflp.py` | amplpy driver: main model plus postprocessing step |
| `instances.py` | Instance object, Bavaria loader with region filter, CSV loader, willingness curves |
| `bavaria_data.py` | Reader for the published Bavaria files |
| `scenario.py` | Scenario solve, evaluation, nearest-open-site comparison, closure sweep |
| `app.py` | Streamlit app |
| `validate_bavaria.py` | Reproduces published Bavaria results with the port |

## Setup

```bash
python -m pip install -r requirements.txt
python -m amplpy.modules install gurobi scip cbc      # any MIQP-capable solver
python -m amplpy.modules activate <your-license-uuid>
```

The Bavaria data is in the `data` folder of https://github.com/INFORMSJoC/2022.0308
(`users_and_facilities.xlsx` and `travel_dict.json.pbz2`). Copy that folder next to
`app.py` or into the project root, or point the app to it with the `BFLP_DATA_DIR` environment variable or the
folder field in the sidebar.

## Run

```bash
streamlit run app.py
```

## Using your own data

Choose "Upload CSV files" in the sidebar and provide two files.

- Zones: `zone_id, population, lat, lon, type` with `type` equal to `urban` or `rural`.
- Sites: `site_id, capacity, lat, lon` with capacity in persons served.

Willingness to travel is computed from geodesic distance with one of two published curves:
the Bavaria curve (kilometres) or the Hampshire curve of Jaidee et al. (2026, miles).

## Notes

- The balance objective is solved in the perspective formulation by default: the squared
  utilization term is replaced by a variable S with the constraint `Util^2 <= S * Open`.
  It has the same optimal plans as the published form and a much tighter relaxation.
  The published form remains available as "Base" in the settings and as
  `formulation="base"` in `solve_bflp`.
- The app solves to the MIP gap and time limit set under "Model and solver settings"
  (defaults 0.1% and 60 s). With the base formulation, mid-range closure counts often
  stop at the time limit.
- `validation_results.csv` was produced with the perspective formulation: zero gap on the
  small instances and a 0.01% gap on the full Bavaria instance.
- The nearest-open-site comparison uses the same open sites as the model and sends each
  zone to the open site it is most willing to travel to, ignoring capacity.
