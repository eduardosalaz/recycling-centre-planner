<!-- claude-science-folder-record: Claude Science rewrites this file after each cell until you edit it; keep your own notes in another file -->
# Claude Science log

What Claude ran in this folder and what those runs asked of Claude Science, oldest first, written by Claude Science from its records. `notebook.ipynb` beside this file holds the cells themselves with their outputs; the cell numbers here are the notebook's.
Environment prj-p-eegtnqjhrjh6-py: not built: Claude saw no package request succeed in this conversation; Python cells ran on the compute service's own Python.
Not recorded: which of your files a cell opened, and the conversation itself.
Not listed: a cell that was refused outright, such as one in a language that this machine does not have.
Opening `notebook.ipynb` in JupyterLab, or following a link or path in it or in this file, can run code that a cell wrote, as you; a copy in an empty folder that cells do not write, with JupyterLab started there, lowers that risk and does not end it.

## Conversation 1 · 2026-12-11

```text
16:02  cell 1 · Python · 0.3 s — Check the compute kernel: working folder, Python, and whether amplpy with the licensed solvers is importable
16:02  cell 2 · Python · 12 s — Write the two-formulation study model and worker, build four Bavaria instances, and compute continuous-relaxation bou…
       wrote results/bflp_formulations.mod, results/relaxation_bounds.csv, results/study_worker.py
16:03  cell 3 · Python · 5.9 s — Fix the worker's fix statement and recompute the continuous-relaxation bounds for both formulations
       wrote results/relaxation_bounds.csv, results/study_worker.py
16:03  cell 4 · Python · 7 min 15 s — Run the solver and formulation grid: 6 solvers, base and perspective formulations, 4 instances, 20 s limit, one threa…
       wrote results/solver_comparison.csv
16:13  cell 5 · Python · 5.7 s — Rescale the formulations to utilization variables, add an independent objective check to the worker, and recompute re…
       wrote results/bflp_formulations.mod, results/relaxation_bounds.csv, results/study_worker.py
16:13  cell 6 · Python · 6 min 47 s — Re-run the 52-solve solver and formulation grid with the rescaled model and the independent objective check
       wrote results/solver_comparison.csv
16:22  cell 7 · Python · 4 min 1 s — Run the full Bavaria instance (70% and 30% budgets) with Gurobi in both formulations at a 120 s limit, then write sum…
       wrote results/REPORT.md, results/full_instance.csv, results/relaxation_summary.csv, results/solver_summary.csv
```

<!--
These last lines are Claude Science's own, so that Vim and Neovim
take no words of this log for their settings.
-->
