"""Line 14 study sample: stations, distance rings and periods for every sale.

Station locations come from the IDFM GTFS snapshot already in the pipeline
(D30); opening dates from the joint RATP / SGP / IDFM press releases, listed with
their source in line14_openings.csv. Distances are measured in Lambert-93
(EPSG:2154), whose unit is the metre.
"""

import zipfile
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

from ingestion.config import RAW_DIR

STUDY_DIR = Path(__file__).resolve().parent
OPENINGS_CSV = STUDY_DIR / "line14_openings.csv"
GTFS_ZIP = RAW_DIR / "gtfs" / "IDFM-gtfs.zip"
LAMBERT_93 = 2154

METRO_ROUTE_TYPE = "1"  # GTFS route_type for metro / subway
LINE = "14"

NEAR_M = 800  # brief: near = within 800 m of a new station
FAR_M = (1500, 3000)  # brief: far = 1.5-3 km (800 m-1.5 km left out)
PLACEBO_RING_M = (3000, 4000)  # placebo: a ring the line should not move
DATA_START = pd.Timestamp("2021-07-01")  # first DVF sale in the warehouse
BEFORE_END = pd.Timestamp("2023-07-01")  # brief: before = 2021 to mid-2023
FAKE_OPENING = pd.Timestamp("2022-07-01")  # placebo: fake opening in 2022 (before data only)

RINGS = ("near", "near_served", "far", "placebo_ring")


def line_stations(gtfs_zip: Path = GTFS_ZIP) -> pd.DataFrame:
    """Every Line 14 station (GTFS parent stop) with its WGS84 position.

    Raises:
        LookupError: The feed has no metro line 14.
    """
    with zipfile.ZipFile(gtfs_zip) as z:
        routes = pd.read_csv(z.open("routes.txt"), dtype=str)
        route_ids = routes.loc[
            (routes["route_type"] == METRO_ROUTE_TYPE) & (routes["route_short_name"] == LINE),
            "route_id",
        ]
        if route_ids.empty:
            raise LookupError(f"no metro line {LINE} in {gtfs_zip}")
        trips = pd.read_csv(z.open("trips.txt"), dtype=str, usecols=["route_id", "trip_id"])
        trip_ids = set(trips.loc[trips["route_id"].isin(route_ids), "trip_id"])
        stop_ids: set[str] = set()
        for chunk in pd.read_csv(
            z.open("stop_times.txt"), dtype=str, usecols=["trip_id", "stop_id"], chunksize=2_000_000
        ):
            stop_ids |= set(chunk.loc[chunk["trip_id"].isin(trip_ids), "stop_id"])
        stops = pd.read_csv(z.open("stops.txt"), dtype=str)
    parents = set(stops.loc[stops["stop_id"].isin(stop_ids), "parent_station"].dropna())
    out = stops.loc[
        stops["stop_id"].isin(parents), ["stop_id", "stop_name", "stop_lon", "stop_lat"]
    ]
    return pd.DataFrame(
        {
            "stop_id": out["stop_id"],
            "longitude": out["stop_lon"].astype(float),
            "latitude": out["stop_lat"].astype(float),
        }
    ).reset_index(drop=True)


def load_openings(path: Path = OPENINGS_CSV) -> pd.DataFrame:
    """The 8 stations of the 2024 extensions with their opening date and source."""
    openings = pd.read_csv(path, dtype=str, encoding="utf-8")
    openings["opened_on"] = pd.to_datetime(openings["opened_on"])
    return openings


def split_stations(
    stations: pd.DataFrame, openings: pd.DataFrame
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(new stations with their opening date, older Line 14 stations).

    Raises:
        ValueError: An opening in the CSV is not a Line 14 station of the feed.
    """
    missing = set(openings["stop_id"]) - set(stations["stop_id"])
    if missing:
        raise ValueError(f"stations not on line {LINE} in the GTFS: {sorted(missing)}")
    new = openings.merge(stations, on="stop_id")
    old = stations[~stations["stop_id"].isin(openings["stop_id"])].reset_index(drop=True)
    return new, old


def lambert_xy(longitude: np.ndarray, latitude: np.ndarray) -> np.ndarray:
    """WGS84 longitude/latitude to Lambert-93 metres, shape (n, 2)."""
    points = gpd.GeoSeries(gpd.points_from_xy(longitude, latitude), crs=4326).to_crs(LAMBERT_93)
    return np.column_stack([points.x.to_numpy(), points.y.to_numpy()])


def nearest(points: np.ndarray, targets: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Index of the nearest target and the distance to it (metres), for each point."""
    best = np.full(len(points), np.inf)
    index = np.zeros(len(points), dtype=int)
    for i, (x, y) in enumerate(targets):  # few targets: a loop keeps memory flat
        d = np.hypot(points[:, 0] - x, points[:, 1] - y)
        closer = d < best
        best[closer], index[closer] = d[closer], i
    return index, best


def ring(dist_new_m: np.ndarray, dist_old_m: np.ndarray) -> np.ndarray:
    """Near / near_served / far / placebo_ring, or "" (left out), from the two distances.

    near_served: within NEAR_M of a new station but also of an older Line 14
    station, so the home had the line before 2024; left out of the main
    estimate (D83), kept for a robustness check. Bounds: near <= 800 m; far
    1,500-3,000 m inclusive; placebo ring over 3,000 and up to 4,000 m.
    """
    close = dist_new_m <= NEAR_M
    served = dist_old_m <= NEAR_M
    far = (dist_new_m >= FAR_M[0]) & (dist_new_m <= FAR_M[1])
    placebo = (dist_new_m > PLACEBO_RING_M[0]) & (dist_new_m <= PLACEBO_RING_M[1])
    return np.select([close & ~served, close & served, far, placebo], list(RINGS), default="")


def after_start(opened_on: pd.Series) -> pd.Series:
    """First day of the half-year after the opening (24 Jun 2024 -> 1 Jul 2024)."""
    year, month = opened_on.dt.year, opened_on.dt.month
    return pd.to_datetime(
        pd.DataFrame({"year": year + (month > 6), "month": np.where(month > 6, 1, 7), "day": 1})
    )


def half_year(dates: pd.Series) -> pd.Series:
    """'2024H2' style labels."""
    return dates.dt.year.astype(str) + "H" + np.where(dates.dt.month <= 6, "1", "2")


def quarter(dates: pd.Series) -> pd.Series:
    """'2024Q3' style labels."""
    return dates.dt.year.astype(str) + "Q" + dates.dt.quarter.astype(str)


def assign(sales: pd.DataFrame, new: pd.DataFrame, old: pd.DataFrame) -> pd.DataFrame:
    """Sales in a ring, with station area, distances, period and time labels.

    period: before (DATA_START to BEFORE_END), after (from the station's
    after_start) or gap (in between: left out of the main estimate, kept in
    the event study). Sales without coordinates are dropped.
    """
    sales = sales.dropna(subset=["longitude", "latitude"]).reset_index(drop=True)
    xy = lambert_xy(sales["longitude"].to_numpy(), sales["latitude"].to_numpy())
    i_new, d_new = nearest(xy, lambert_xy(new["longitude"].to_numpy(), new["latitude"].to_numpy()))
    _, d_old = nearest(xy, lambert_xy(old["longitude"].to_numpy(), old["latitude"].to_numpy()))
    out = sales.assign(
        station=new["station"].to_numpy()[i_new],
        dist_new_m=d_new,
        dist_old_m=d_old,
        ring=ring(d_new, d_old),
    )
    out = out[out["ring"] != ""].reset_index(drop=True)
    dates = pd.to_datetime(out["sale_date"])
    station_start = dict(zip(new["station"], after_start(new["opened_on"]), strict=True))
    start = out["station"].map(station_start)
    out["after_start"] = start
    out["period"] = np.select(
        [dates < DATA_START, dates < BEFORE_END, dates >= start],
        ["out", "before", "after"],
        default="gap",
    )
    out = out[out["period"] != "out"].reset_index(drop=True)
    dates = pd.to_datetime(out["sale_date"])
    out["half_year"] = half_year(dates)
    out["quarter"] = quarter(dates)
    out["log_price_per_m2"] = np.log(out["price_per_m2"])
    return out
