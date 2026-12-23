"""
Loader for the Bavaria instance published at https://github.com/INFORMSJoC/2022.0308
(data/users_and_facilities.xlsx and data/travel_dict.json.pbz2).

Zones and sites are labelled by row index of the spreadsheet, as in the original code.
A site exists in every row with capacity > 0.
"""

import bz2
import os
import pickle

import pandas as pd


class _DataOnlyUnpickler(pickle.Unpickler):
    """The travel file is a pickled dict of floats. Refuse anything else."""

    def find_class(self, module, name):
        raise pickle.UnpicklingError(f"unexpected object in data file: {module}.{name}")


def load_bavaria(data_dir, cap_factor=1.5):
    """
    Returns users, facs, pop, cap, prob and the raw spreadsheet as a DataFrame.
    cap is already multiplied by cap_factor (1.5 in the original experiments).
    prob is a Series of travel probabilities indexed by (user, facility).
    """
    df = pd.read_excel(os.path.join(data_dir, "users_and_facilities.xlsx"))
    users = [int(i) for i in df.index]
    facs = [int(i) for i in df.index if df.at[i, "capacity"] > 0]
    pop = {i: float(df.at[i, "population"]) for i in users}
    cap = {j: float(df.at[j, "capacity"]) * cap_factor for j in facs}
    with bz2.BZ2File(os.path.join(data_dir, "travel_dict.json.pbz2"), "rb") as f:
        raw = _DataOnlyUnpickler(f).load()
    prob = pd.Series({(int(i), int(j)): v for i, row in raw.items() for j, v in row.items()})
    return users, facs, pop, cap, prob, df
