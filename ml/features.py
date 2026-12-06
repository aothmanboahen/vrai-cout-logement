"""Features for the price-per-m² model, built from the warehouse (marts.fct_sales).

One row per sale. The same functions build the app's input row (page 3), so a
feature means the same thing in training and in the app.

The commune price feature only looks back: a sale in year Y gets the commune's
median price/m² of year Y-1 (brief). A 2025 test sale therefore sees 2024
prices, never 2025 ones. Medians over fewer than `min_sales` sales are left
empty, as in the published marts (D65); LightGBM handles the gaps.
"""

from math import radians
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]

# Point zéro des routes de France (parvis Notre-Dame), surveyed 2006 in
# Lambert-93 (X 652 215.52, Y 6 861 681.77) and converted with pyproj (EPSG:2154 -> 4326).
PARIS_CENTRE_LON, PARIS_CENTRE_LAT = 2.3487849, 48.8534023
EARTH_RADIUS_KM = 6371.0088

ENERGY_CLASSES = ("A", "B", "C", "D", "E", "F", "G")
ENERGY_SOURCES = ("dpe_exact", "dpe_building", "estimated")
PROPERTY_TYPES = ("flat", "house")

CATEGORICAL = ["commune_code", "department_code", "property_type", "energy_class", "energy_source"]
NUMERIC = [
    "surface_m2",
    "main_rooms",
    "latitude",
    "longitude",
    "distance_to_paris_km",
    "sale_year",
    "sale_month",
    "median_living_standard_eur",
    "commune_prev_year_median_m2",
]
FEATURES = NUMERIC + CATEGORICAL
TARGET = "log_price_per_m2"


def min_sales_for_median() -> int:
    """The small-sample threshold shared with the dbt marts (var min_sales_for_median)."""
    project = yaml.safe_load((REPO_ROOT / "transform" / "dbt_project.yml").read_text("utf-8"))
    return int(project["vars"]["min_sales_for_median"])


def distance_km(lon: pd.Series, lat: pd.Series, lon0: float, lat0: float) -> pd.Series:
    """Great-circle (haversine) distance in km from each point to (lon0, lat0)."""
    lon1, lat1 = np.radians(lon), np.radians(lat)
    dlon, dlat = lon1 - radians(lon0), lat1 - radians(lat0)
    a = np.sin(dlat / 2) ** 2 + np.cos(lat1) * np.cos(radians(lat0)) * np.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_KM * np.arcsin(np.sqrt(a))


def load_sales(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Every cleaned sale with the columns the model uses (never leaves the machine, D58)."""
    return con.sql(
        """
        select mutation_id, sale_date, sale_year, month(sale_date) as sale_month,
               commune_code, department_code, property_type, surface_m2, main_rooms,
               price_per_m2, energy_class, energy_source, longitude, latitude
        from marts.fct_sales
        order by mutation_id
        """
    ).df()


def load_communes(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Per-area inputs: département, Insee median living standard, population centre.

    The population centre (Insee 200 m grid) stands in for a sale's location
    when it has no coordinates, and for the home described on page 3.
    """
    return con.sql(
        """
        select d.commune_code, d.commune_name, d.department_code, d.median_living_standard_eur,
               p.origin_longitude as centre_longitude, p.origin_latitude as centre_latitude
        from marts.dim_commune as d
        join intermediate.int_commune__population_centre as p using (commune_code)
        order by d.commune_code
        """
    ).df()


def yearly_medians(sales: pd.DataFrame, min_sales: int) -> pd.DataFrame:
    """Median price/m² per commune x property type x year; empty under `min_sales` sales."""
    grouped = sales.groupby(["commune_code", "property_type", "sale_year"])["price_per_m2"]
    medians = grouped.agg(["median", "size"]).reset_index()
    medians["median"] = medians["median"].where(medians["size"] >= min_sales)
    return medians.rename(columns={"median": "median_m2", "size": "sales_count"})


def previous_year_median(
    frame: pd.DataFrame, medians: pd.DataFrame, *, prediction_year: int | None = None
) -> pd.Series:
    """For each row, the commune x type median of the year before its sale (or prediction) year."""
    lookup = medians.assign(sale_year=medians["sale_year"] + 1)  # year Y-1 serves year Y
    year = frame["sale_year"] if prediction_year is None else prediction_year
    on_keys = {"commune_code": str, "property_type": str}  # plain text: category columns too
    keys = frame[["commune_code", "property_type"]].astype(on_keys).assign(sale_year=year)
    merged = keys.merge(
        lookup[["commune_code", "property_type", "sale_year", "median_m2"]].astype(on_keys),
        on=["commune_code", "property_type", "sale_year"],
        how="left",
    )
    return pd.Series(merged["median_m2"].to_numpy(), index=frame.index, dtype="float64")


def as_categories(frame: pd.DataFrame, communes: pd.DataFrame) -> pd.DataFrame:
    """Fixed category lists, so training and the app encode categories identically."""
    levels = {
        "commune_code": sorted(communes["commune_code"]),
        "department_code": sorted(communes["department_code"].unique()),
        "property_type": list(PROPERTY_TYPES),
        "energy_class": list(ENERGY_CLASSES),
        "energy_source": list(ENERGY_SOURCES),
    }
    out = frame.copy()
    for column, categories in levels.items():
        if column in out:  # page 3's commune table has no energy columns until the user answers
            out[column] = pd.Categorical(out[column], categories=categories)
    return out


def build_features(
    sales: pd.DataFrame, communes: pd.DataFrame, medians: pd.DataFrame
) -> pd.DataFrame:
    """Model frame: FEATURES + TARGET (+ ids and the raw price for evaluation).

    `medians` must come only from the years the model may see (training years
    for the hold-out test): the caller passes them in.
    """
    frame = sales.merge(
        communes[
            [
                "commune_code",
                "median_living_standard_eur",
                "centre_longitude",
                "centre_latitude",
            ]
        ],
        on="commune_code",
        how="left",
        validate="many_to_one",
    )
    # ~0.3% of sales have no coordinates: use the commune's population centre
    frame["longitude"] = frame["longitude"].fillna(frame["centre_longitude"])
    frame["latitude"] = frame["latitude"].fillna(frame["centre_latitude"])
    frame["distance_to_paris_km"] = distance_km(
        frame["longitude"], frame["latitude"], PARIS_CENTRE_LON, PARIS_CENTRE_LAT
    )
    frame["commune_prev_year_median_m2"] = previous_year_median(frame, medians)
    frame[TARGET] = np.log(frame["price_per_m2"])
    frame = as_categories(frame, communes)
    keep = ["mutation_id", "sale_date", "price_per_m2", "centre_longitude", "centre_latitude"]
    return frame[keep + FEATURES + [TARGET]]


def at_commune_centre(frame: pd.DataFrame) -> pd.DataFrame:
    """The same rows with each sale moved to its commune's population centre (page 3 mode)."""
    out = frame.copy()
    out["longitude"], out["latitude"] = out["centre_longitude"], out["centre_latitude"]
    out["distance_to_paris_km"] = distance_km(
        out["longitude"], out["latitude"], PARIS_CENTRE_LON, PARIS_CENTRE_LAT
    )
    return out
