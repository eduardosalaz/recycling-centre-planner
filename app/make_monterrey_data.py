"""
Artificial planner data for the Monterrey metropolitan area.

Writes zones.csv and sites.csv to ../data/monterrey in the format the app's
"Upload CSV files" option expects. Municipality names are real; their centres
and 2020 populations are approximate. Zones, sites and capacities are randomly
generated around those centres and do not describe real neighbourhoods or
real facilities.

Run with:  python make_monterrey_data.py
"""

import os

import numpy as np
import pandas as pd

SEED = 2026
PEOPLE_PER_ZONE = 15_000        # average zone size
PEOPLE_PER_SITE = 120_000       # one site per this many residents, at least one per municipality
CAPACITY_PER_RESIDENT = 0.8     # total site capacity as a share of total population

# name, code, lat, lon, population (approx. 2020), spread in degrees, zone type
MUNICIPALITIES = [
    ("Monterrey",              "MTY", 25.67, -100.31, 1_143_000, 0.040, "urban"),
    ("Apodaca",                "APO", 25.78, -100.19,   656_000, 0.035, "urban"),
    ("Guadalupe",              "GPE", 25.68, -100.23,   643_000, 0.030, "urban"),
    ("General Escobedo",       "ESC", 25.80, -100.32,   481_000, 0.030, "urban"),
    ("Juarez",                 "JUA", 25.65, -100.10,   472_000, 0.030, "urban"),
    ("San Nicolas",            "SNG", 25.75, -100.28,   412_000, 0.022, "urban"),
    ("Garcia",                 "GAR", 25.78, -100.50,   397_000, 0.035, "urban"),
    ("Santa Catarina",         "SCA", 25.68, -100.46,   306_000, 0.025, "urban"),
    ("Pesqueria",              "PES", 25.78, -100.05,   148_000, 0.030, "rural"),
    ("San Pedro Garza Garcia", "SPG", 25.66, -100.40,   132_000, 0.020, "urban"),
    ("Cadereyta Jimenez",      "CAD", 25.59, -100.00,   122_000, 0.040, "rural"),
    ("El Carmen",              "CAR", 25.93, -100.36,   104_000, 0.025, "rural"),
    ("General Zuazua",         "ZUA", 25.90, -100.11,   102_000, 0.025, "rural"),
    ("Salinas Victoria",       "SVI", 25.96, -100.29,    87_000, 0.030, "rural"),
    ("Cienega de Flores",      "CFL", 25.95, -100.17,    69_000, 0.025, "rural"),
    ("Santiago",               "STG", 25.42, -100.15,    47_000, 0.040, "rural"),
]


def build(seed=SEED):
    rng = np.random.default_rng(seed)
    zones, sites = [], []
    for name, code, lat, lon, pop, spread, kind in MUNICIPALITIES:
        n_zones = max(2, round(pop / PEOPLE_PER_ZONE))
        shares = rng.dirichlet(np.full(n_zones, 6.0))
        zlat = lat + rng.normal(0, spread, n_zones)
        zlon = lon + rng.normal(0, spread * 1.1, n_zones)
        for k in range(n_zones):
            zones.append({"zone_id": f"{code}-{k + 1:03d}", "population": int(round(pop * shares[k], -1)),
                          "lat": round(zlat[k], 5), "lon": round(zlon[k], 5), "type": kind})
        n_sites = max(1, round(pop / PEOPLE_PER_SITE))
        # each site sits near a randomly chosen zone of its municipality
        near = rng.choice(n_zones, n_sites, replace=False)
        for k, z in enumerate(near):
            sites.append({"site_id": f"{name} {k + 1}" if n_sites > 1 else name,
                          "weight": rng.lognormal(0, 0.35),
                          "lat": round(zlat[z] + rng.normal(0, 0.004), 5),
                          "lon": round(zlon[z] + rng.normal(0, 0.004), 5)})
    zones, sites = pd.DataFrame(zones), pd.DataFrame(sites)
    total_cap = CAPACITY_PER_RESIDENT * zones["population"].sum()
    weight = sites.pop("weight")
    sites["capacity"] = (total_cap * weight / weight.sum()).round(-2).astype(int)
    return zones, sites


def main():
    zones, sites = build()
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "monterrey")
    os.makedirs(out, exist_ok=True)
    zones.to_csv(os.path.join(out, "zones.csv"), index=False)
    sites[["site_id", "capacity", "lat", "lon"]].to_csv(os.path.join(out, "sites.csv"), index=False)
    print(f"{len(zones)} zones, population {zones['population'].sum():,}")
    print(f"{len(sites)} sites, capacity {sites['capacity'].sum():,}")
    print("written to", os.path.normpath(out))


if __name__ == "__main__":
    main()
