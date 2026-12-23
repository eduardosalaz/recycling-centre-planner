# Waste management collaboration: working files

Everything produced so far for the proposed collaboration with Bismark Singh
(recycling-centre network model, Hampshire as demonstrator).

## Contents

| Folder or file | What it is |
|---|---|
| `app/` | AMPL port of the model and the Streamlit planner. Start with `app/README.md`. |
| `app/validation_results.csv` | Port checked against the published Bavaria results. |
| `study/REPORT.md` | Solver and formulation screen: base versus perspective formulation, six solvers. |
| `study/*.csv` | Result tables behind the report. |
| `study/bflp_formulations.mod`, `study/study_worker.py` | Two-formulation model and the single-solve script used in the screen. |
| `study/notebook.ipynb`, `study/log.md` | Record of the runs that produced the study tables, including the code that launched the grid. |
| `planner_screenshot.png` | The planner on the Nuremberg region (368 zones, 234 sites). |
| `data/monterrey/` | Artificial zones and sites for the Monterrey metro area, made by `app/make_monterrey_data.py`, for trying the CSV upload. |

## Not included

- The Bavaria data. It is public at https://github.com/INFORMSJoC/2022.0308 (folder `data`).
- The Hampshire data, which is available from the authors on request.
- Any AMPL license key. Activate your own before running:
  `python -m amplpy.modules activate <your-license-uuid>`

## Status of the results

- The port reproduces the published Bavaria objective values (see `app/validation_results.csv`).
- The planner now solves the perspective formulation by default; the published form is still selectable.
- The study is a first-pass screen: single runs, 20 s limit (120 s on the full instance),
  one thread, solver defaults. It is not a benchmark.
- In `study/notebook.ipynb`, paths point to the cloud workspace where the runs were made
  and need adjusting to rerun elsewhere.
