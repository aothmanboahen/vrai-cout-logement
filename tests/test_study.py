"""Line 14 study: rings, periods, wild cluster bootstrap and the whole analysis."""

import json
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import statsmodels.api as sm

from study import line14
from study.sample import (
    after_start,
    assign,
    half_year,
    lambert_xy,
    line_stations,
    load_openings,
    nearest,
    quarter,
    ring,
    split_stations,
)

# --- sample ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("dist_new", "dist_old", "expected"),
    [
        (0, 5000, "near"),
        (800, 5000, "near"),
        (801, 5000, ""),  # 800 m-1.5 km left out
        (500, 700, "near_served"),  # already near an older Line 14 station (D83)
        (1499, 5000, ""),
        (1500, 5000, "far"),
        (3000, 5000, "far"),
        (3001, 5000, "placebo_ring"),
        (4000, 5000, "placebo_ring"),
        (4001, 5000, ""),
        (2000, 300, "far"),  # the control ring may be near an older station
    ],
)
def test_ring_bounds(dist_new: float, dist_old: float, expected: str) -> None:
    assert ring(np.array([dist_new]), np.array([dist_old]))[0] == expected


def test_after_starts_with_the_next_half_year() -> None:
    opened = pd.to_datetime(pd.Series(["2024-06-24", "2025-01-18", "2024-07-01"]))
    assert list(after_start(opened).dt.strftime("%Y-%m-%d")) == [
        "2024-07-01",  # 7 stations
        "2025-07-01",  # Villejuif - Gustave Roussy (D82)
        "2025-01-01",
    ]


def test_time_labels() -> None:
    dates = pd.to_datetime(pd.Series(["2024-06-30", "2024-07-01", "2021-12-31"]))
    assert list(half_year(dates)) == ["2024H1", "2024H2", "2021H2"]
    assert list(quarter(dates)) == ["2024Q2", "2024Q3", "2021Q4"]


def test_lambert_distances_are_metres() -> None:
    # Point zero of Paris and a point 0.01 degree further north (~1,112 m)
    xy = lambert_xy(np.array([2.3487849, 2.3487849]), np.array([48.8534023, 48.8634023]))
    assert xy[0] == pytest.approx([652215.52, 6861681.77], abs=0.05)
    index, dist = nearest(xy[1:], xy[:1])
    assert index[0] == 0 and dist[0] == pytest.approx(1112, abs=3)


def test_openings_file_lists_the_8_new_stations_with_sources() -> None:
    openings = load_openings()
    assert len(openings) == 8 and openings["stop_id"].is_unique
    assert (openings["opened_on"] == "2024-06-24").sum() == 7
    vgr = openings.loc[openings["station"] == "Villejuif - Gustave Roussy", "opened_on"]
    assert vgr.iloc[0] == pd.Timestamp("2025-01-18")
    assert openings["source"].str.startswith("https://").all()


def _gtfs(path: Path) -> Path:
    tables = {
        "routes.txt": "route_id,route_short_name,route_type\nR14,14,1\nR7,7,1\nB14,14,3\n",
        "trips.txt": "route_id,trip_id\nR14,t1\nR7,t2\nB14,t3\n",
        "stop_times.txt": "trip_id,stop_id\nt1,q1\nt1,q2\nt2,q3\nt3,q4\n",
        "stops.txt": (
            "stop_id,stop_name,stop_lat,stop_lon,parent_station\n"
            "q1,A,48.80,2.35,P1\nq2,B,48.90,2.33,P2\nq3,C,48.85,2.30,P3\nq4,D,48.7,2.3,P4\n"
            "P1,Alpha,48.80,2.35,\nP2,Beta,48.90,2.33,\nP3,Gamma,48.85,2.30,\nP4,Delta,48.7,2.3,\n"
        ),
    }
    with zipfile.ZipFile(path, "w") as z:
        for name, text in tables.items():
            z.writestr(name, text)
    return path


def test_line_stations_takes_metro_14_parent_stops_only(tmp_path: Path) -> None:
    stations = line_stations(_gtfs(tmp_path / "gtfs.zip"))
    assert sorted(stations["stop_id"]) == ["P1", "P2"]  # not line 7, not bus 14


def test_unknown_opening_station_is_refused(tmp_path: Path) -> None:
    stations = line_stations(_gtfs(tmp_path / "gtfs.zip"))
    openings = pd.DataFrame({"stop_id": ["P9"], "station": ["Nowhere"]})
    with pytest.raises(ValueError, match="not on line 14"):
        split_stations(stations, openings)


# --- synthetic study with a known effect -------------------------------------------

EFFECT = 0.10  # +10.5% price per m² near a station once it is open
STATIONS = {  # name: (lon, lat, opened_on)
    "S1": (2.30, 48.70, "2024-06-24"),
    "S2": (2.60, 48.70, "2024-06-24"),
    "S3": (2.30, 48.95, "2024-06-24"),
    "S4": (2.60, 48.95, "2025-01-18"),  # opens later, like Villejuif - Gustave Roussy
}
OFFSETS_M = {"near": 300, "far": 2200, "placebo_ring": 3500}


def _synthetic_sales(n_per_cell: int = 70, seed: int = 0) -> tuple[pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    new = pd.DataFrame(
        {
            "stop_id": list(STATIONS),
            "station": list(STATIONS),
            "longitude": [v[0] for v in STATIONS.values()],
            "latitude": [v[1] for v in STATIONS.values()],
            "opened_on": pd.to_datetime([v[2] for v in STATIONS.values()]),
            "source": "https://example.org",
        }
    )
    rows = []
    months = pd.date_range("2021-07-01", "2026-06-01", freq="MS")
    for name, (lon, lat, opened) in STATIONS.items():
        start = after_start(pd.Series([pd.Timestamp(opened)]))[0]
        for kind, metres in OFFSETS_M.items():
            for month in months:
                k = n_per_cell // 10 if kind == "near" else n_per_cell // 5
                for _ in range(k):
                    date = month + pd.Timedelta(days=int(rng.integers(0, 28)))
                    treated = kind == "near" and date >= start
                    surface = float(rng.uniform(20, 120))
                    log_m2 = (
                        8.5
                        + 0.02 * (date.year - 2021)
                        - 0.1 * np.log(surface / 50)
                        + EFFECT * treated
                        + rng.normal(0, 0.08)
                    )
                    rows.append(
                        {
                            "mutation_id": f"m{len(rows)}",
                            "sale_date": date,
                            "commune_code": f"{name}{int(rng.integers(0, 2))}",
                            "property_type": "flat" if rng.random() < 0.7 else "house",
                            "surface_m2": surface,
                            "main_rooms": int(rng.integers(1, 7)),
                            "price_per_m2": float(np.exp(log_m2)),
                            "longitude": lon,
                            "latitude": lat + (metres + rng.uniform(-50, 50)) / 111_200,
                        }
                    )
    old = pd.DataFrame({"stop_id": ["OLD"], "longitude": [1.0], "latitude": [47.0]})
    return assign(pd.DataFrame(rows), new, old), new


@pytest.fixture(scope="module")
def synthetic() -> tuple[pd.DataFrame, pd.DataFrame]:
    return _synthetic_sales()


def test_assign_periods_follow_each_station(synthetic: tuple[pd.DataFrame, pd.DataFrame]) -> None:
    sample, _ = synthetic
    late = sample[(sample["station"] == "S4") & (sample["half_year"] == "2024H2")]
    early = sample[(sample["station"] == "S1") & (sample["half_year"] == "2024H2")]
    assert set(late["period"]) == {"gap"}  # S4 opened in January 2025
    assert set(early["period"]) == {"after"}
    assert set(sample[sample["half_year"] == "2023H1"]["period"]) == {"before"}
    assert set(sample["ring"]) == {"near", "far", "placebo_ring"}


def test_bootstrap_se_matches_statsmodels_cluster_se(
    synthetic: tuple[pd.DataFrame, pd.DataFrame],
) -> None:
    sample, _ = synthetic
    frame = line14.did_frame(sample, "near")
    frame = frame[frame["period"].isin(["before", "after"])]
    result = line14.fit(frame, "treat + group")
    exog, j = result.model.exog, result.model.exog_names.index("treat")
    boot = line14.WildBootstrap.from_design(
        result.model.endog,
        exog[:, j],
        np.delete(exog, j, axis=1),
        frame["station"].to_numpy(),
        k=int(result.df_model) + 1,
    )
    assert boot.beta == pytest.approx(result.params["treat"], rel=1e-9)
    assert boot.se() == pytest.approx(result.bse["treat"], rel=1e-9)
    assert boot.p_value(boot.beta) == 1.0
    low, high = boot.interval()
    assert low < boot.beta < high


def test_webb_weights_enumerate_every_draw_when_few_clusters() -> None:
    weights = line14.webb_weights(3)
    assert weights.shape == (216, 3)
    assert len(np.unique(weights, axis=0)) == 216
    assert set(np.round(weights.ravel(), 6)) == set(np.round(line14.WEBB, 6))


def test_bootstrap_rejects_a_strong_effect_and_not_a_null_one() -> None:
    rng = np.random.default_rng(1)
    groups = np.repeat(np.arange(8), 200)
    x = rng.integers(0, 2, len(groups)).astype(float)
    shock = rng.normal(0, 0.2, 8)[groups]  # common shock per cluster
    others = sm.add_constant(rng.normal(size=(len(groups), 1)))
    for beta, rejected in ((0.5, True), (0.0, False)):
        y = beta * x + shock + rng.normal(0, 0.3, len(groups))
        boot = line14.WildBootstrap.from_design(y, x, others, groups, k=3)
        assert (boot.p_value(0.0) < 0.05) is rejected


def test_analysis_recovers_a_known_effect(synthetic: tuple[pd.DataFrame, pd.DataFrame]) -> None:
    sample, new = synthetic
    result = line14.analyse(sample, new)

    main = result["main"]
    assert main["effect_pct"] == pytest.approx(100 * np.expm1(EFFECT), abs=2.5)
    assert main["ci95_pct"][0] > 0 and main["p_value"] < 0.05
    assert main["clusters"] == 4
    # no fake effect before the opening, none in a ring the line does not reach
    for placebo in result["placebos"].values():
        assert placebo["ci95_pct"][0] < 0 < placebo["ci95_pct"][1]
    points = {p["half_year"]: p for p in result["event_study"]["points"]}
    assert points["2023H1"]["reference"] and points["2023H1"]["effect_pct"] == 0
    assert abs(points["2022H1"]["effect_pct"]) < 4
    assert points["2025H2"]["effect_pct"] > 6

    # published aggregates: JSON-safe, no cell under 10 sales (D65)
    text = json.dumps(result, allow_nan=False)
    assert "mutation_id" not in text

    def counts_in(node: object, key: str = "") -> list[int]:
        if isinstance(node, dict):
            return [n for k, v in node.items() for n in counts_in(v, k)]
        if isinstance(node, list):
            return [n for v in node for n in counts_in(v, key)]
        is_count = key.endswith(("sales", "_before", "_after", "after", "before", "gap"))
        return [node] if is_count and isinstance(node, int) else []

    assert all(n >= line14.MIN_CELL_SALES for n in counts_in(result))
    assert all(t["sales"] >= line14.MIN_CELL_SALES for t in result["trends"])
    assert len(result["stations"]) == 4


def test_small_cells_are_suppressed() -> None:
    assert line14.suppress(9) is None
    assert line14.suppress(10) == 10


def test_write_outputs(tmp_path: Path, synthetic: tuple[pd.DataFrame, pd.DataFrame]) -> None:
    sample, new = synthetic
    result = line14.analyse(sample, new)
    path = line14.write({"design": line14.design()}, result, tmp_path)
    assert json.loads(path.read_text(encoding="utf-8"))["main"]["clusters"] == 4
    table = (tmp_path / line14.SUMMARY_FILE).read_text(encoding="utf-8")
    assert "Placebo: fake opening July 2022" in table


def test_per_station_hides_small_counts(synthetic: tuple[pd.DataFrame, pd.DataFrame]) -> None:
    sample, _ = synthetic
    s1_near_after = (
        (sample["station"] == "S1") & (sample["ring"] == "near") & (sample["period"] == "after")
    )
    keep = ~s1_near_after | (s1_near_after.cumsum() <= 3)  # only 3 such sales left
    rows = {r["station"]: r for r in line14.per_station(sample[keep])}
    assert rows["S1"]["near_after"] is None  # 3 sales: not published (D65)
    assert "effect_pct" not in rows["S1"]  # and no estimate from so few
    assert rows["S2"]["near_after"] >= line14.MIN_STATION_SALES
