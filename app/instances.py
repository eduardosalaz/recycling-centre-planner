"""
Problem instances for the recycling-centre planner.

An Instance holds everything the model and the app need: zones, sites,
populations, capacities, coordinates and the willingness-to-travel matrix.
Two sources are supported:
  - the published Bavaria instance (optionally restricted to ZIP-code regions);
  - two CSV files (zones and sites), with willingness computed from distance.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd
from pyproj import Geod

from bavaria_data import load_bavaria

_GEOD = Geod(ellps="WGS84")
KM_PER_MILE = 1.609344


@dataclass
class Instance:
    name: str
    zones: pd.DataFrame      # index zone id; columns label, lat, lon, population, type
    sites: pd.DataFrame      # index site id; columns label, lat, lon, capacity
    prob: pd.DataFrame       # willingness matrix, rows zones, columns sites
    unit: str = "km"         # distance unit shown in the app

    @property
    def users(self):
        return list(self.zones.index)

    @property
    def facs(self):
        return list(self.sites.index)

    @property
    def pop(self):
        return self.zones["population"].to_dict()

    @property
    def cap(self):
        return self.sites["capacity"].to_dict()

    def prob_series(self):
        """Willingness as a Series indexed by (zone, site), the solver's input format."""
        s = self.prob.stack()
        s.index.names = ["zone", "site"]
        return s


def geodesic_km(lat1, lon1, lat2, lon2):
    """Geodesic distance on WGS84 in kilometres, elementwise on arrays."""
    _, _, dist = _GEOD.inv(np.asarray(lon1, float), np.asarray(lat1, float),
                           np.asarray(lon2, float), np.asarray(lat2, float))
    return np.asarray(dist) / 1000.0


def distance_matrix_km(zones, sites):
    zi, sj = np.meshgrid(np.arange(len(zones)), np.arange(len(sites)), indexing="ij")
    d = geodesic_km(zones["lat"].to_numpy()[zi], zones["lon"].to_numpy()[zi],
                    sites["lat"].to_numpy()[sj], sites["lon"].to_numpy()[sj])
    return pd.DataFrame(d, index=zones.index, columns=sites.index)


# Willingness-to-travel curves: share of a zone willing to travel distance d.

def _bavaria_curve(d_km, urban):
    """Schmitt and Singh (2024), fitted to Mobility in Germany data. d in km."""
    d = np.asarray(d_km, float)
    u = np.where(d < 5, np.exp(-0.2550891696011455 * d ** 0.8674531576586394),
                 4.639450774188538 * np.exp(-1.4989521421856289 * d ** 0.3288777336829004))
    r = np.where(d < 5, np.exp(-0.24990116894290326 * d ** 0.8201058149904008),
                 1.6114912595353221 * np.exp(-0.6887217475464711 * d ** 0.43652329253292316))
    return np.where(urban, u, r)


def _hampshire_curve(d_km, urban):
    """Jaidee et al. (2026), fitted to the UK National Travel Survey 2023. d in miles."""
    d = np.asarray(d_km, float) / KM_PER_MILE
    u = 1.02 * np.exp(-0.113 * d ** 1.01)
    r = 1.02 * np.exp(-0.0762 * d ** 1.19)
    return np.where(urban, u, r)


CURVES = {
    "Bavaria (Schmitt and Singh 2024)": (_bavaria_curve, "km"),
    "Hampshire (Jaidee et al. 2026)": (_hampshire_curve, "miles"),
}


def willingness_matrix(zones, sites, curve):
    fn, _ = CURVES[curve]
    d = distance_matrix_km(zones, sites)
    urban = (zones["type"].str.lower() == "urban").to_numpy()[:, None]
    p = np.clip(fn(d.to_numpy(), urban), 1e-9, 1.0)
    return pd.DataFrame(p, index=zones.index, columns=sites.index)


def bavaria_instance(data_dir, zip_prefixes=None, cap_factor=1.5):
    """
    The published Bavaria instance. zip_prefixes restricts zones and sites to
    ZIP codes starting with one of the given two-digit prefixes.
    """
    users, facs, pop, _, prob, df = load_bavaria(data_dir, cap_factor=1.0)
    keep = pd.Series(True, index=df.index)
    if zip_prefixes:
        keep = df["zipcode"].astype(str).str[:2].isin(set(zip_prefixes))
    zdf = df[keep]
    zones = pd.DataFrame({
        "label": zdf["zipcode"].astype(str), "lat": zdf["centroid_lat"],
        "lon": zdf["centroid_lon"], "population": zdf["population"].astype(float),
        "type": zdf["regional spatial type"]})
    sdf = zdf[zdf["capacity"] > 0]
    sites = pd.DataFrame({
        "label": sdf["zipcode"].astype(str), "lat": sdf["rc_centroid_lat"],
        "lon": sdf["rc_centroid_lon"], "capacity": sdf["capacity"] * cap_factor})
    p = prob.unstack().loc[zones.index, sites.index]
    region = "all" if not zip_prefixes else "ZIP " + ", ".join(sorted(zip_prefixes))
    return Instance(f"Bavaria ({region})", zones, sites, p, "km")


ZONE_COLUMNS = ["zone_id", "population", "lat", "lon", "type"]
SITE_COLUMNS = ["site_id", "capacity", "lat", "lon"]


def csv_instance(zones_csv, sites_csv, curve, cap_factor=1.0, name="Custom data"):
    """
    Build an instance from two tables.
      zones: zone_id, population, lat, lon, type (urban or rural)
      sites: site_id, capacity (persons served), lat, lon
    """
    z = pd.read_csv(zones_csv) if not isinstance(zones_csv, pd.DataFrame) else zones_csv
    s = pd.read_csv(sites_csv) if not isinstance(sites_csv, pd.DataFrame) else sites_csv
    for df, cols, what in ((z, ZONE_COLUMNS, "zones"), (s, SITE_COLUMNS, "sites")):
        missing = [c for c in cols if c not in df.columns]
        if missing:
            raise ValueError(f"{what} file is missing columns: {', '.join(missing)}")
    if z["zone_id"].duplicated().any() or s["site_id"].duplicated().any():
        raise ValueError("zone_id and site_id values must be unique")
    zones = pd.DataFrame({
        "label": z["zone_id"].astype(str).to_numpy(), "lat": z["lat"].to_numpy(float),
        "lon": z["lon"].to_numpy(float), "population": z["population"].to_numpy(float),
        "type": z["type"].astype(str).to_numpy()}, index=["z" + str(v) for v in z["zone_id"]])
    sites = pd.DataFrame({
        "label": s["site_id"].astype(str).to_numpy(), "lat": s["lat"].to_numpy(float),
        "lon": s["lon"].to_numpy(float),
        "capacity": s["capacity"].to_numpy(float) * cap_factor},
        index=["s" + str(v) for v in s["site_id"]])
    if (sites["capacity"] <= 0).any():
        raise ValueError("every site needs a positive capacity")
    return Instance(name, zones, sites, willingness_matrix(zones, sites, curve),
                    CURVES[curve][1])
