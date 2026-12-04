"""Planner validation: comparison logic and README section replacement."""

from pathlib import Path

import pandas as pd
import pytest

from commute.validation import (
    END,
    JOURNEYS,
    START,
    compare,
    markdown_table,
    minutes_after,
    write_readme_section,
)


def _sheet(engine: list, planner_arrival: list | None = None) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "journey": [1, 2],
            "from_area": ["Paris 11e (75111)", "Provins (77379)"],
            "from_address": ["6 Avenue Parmentier 75011 Paris", "1 Rue X 77160 Provins"],
            "to_hub": ["Châtelet", "Châtelet"],
            "our_median_minutes": [20, 151],
            "planner_minutes": [16, 108],
            "planner_arrival": planner_arrival or ["08:33", "10:25"],
            "engine_0815_minutes": engine,
        }
    )


def test_minutes_after_departure() -> None:
    assert minutes_after("08:33") == 18
    assert minutes_after("10:25") == 130


def test_engine_check_compares_like_with_like() -> None:
    result = compare(_sheet([20, 140]))
    # A: engine at 08:15 vs planner leaving at 08:15 (arrival - 08:15)
    assert result["planner_from_0815"].tolist() == [18, 130]
    assert result["engine_difference"].tolist() == [2, 10]
    assert result["within_tolerance"].tolist() == [True, False]
    # B: median vs planner's best-case duration, information only
    assert result["median_difference"].tolist() == [4, 43]


def test_missing_engine_time_is_refused() -> None:
    with pytest.raises(ValueError, match="engine_0815_minutes missing for journeys \\[2\\]"):
        compare(_sheet([20, None]))


def test_missing_planner_arrival_is_refused() -> None:
    with pytest.raises(ValueError, match="planner_arrival missing for journeys \\[1\\]"):
        compare(_sheet([20, 140], planner_arrival=[None, "10:25"]))


def test_tables_have_both_sections_and_summary() -> None:
    table = markdown_table(compare(_sheet([20, 140])))
    assert (
        "| 1 | Paris 11e (75111), 6 Avenue Parmentier 75011 Paris | Châtelet | 20 | 18 | +2 | ✅ |"
        in table
    )
    assert "1/2 journeys within ±5 minutes" in table
    assert "| 2 | Provins (77379) | Châtelet | 151 | 108 | +43 |" in table
    assert "What the median adds" in table


def test_readme_section_is_replaced_not_duplicated(tmp_path: Path) -> None:
    readme = tmp_path / "README.md"
    readme.write_text(f"# commute\n\n{START}\nold\n{END}\n\nafter\n", encoding="utf-8")
    write_readme_section("new table", readme)
    write_readme_section("newer table", readme)
    text = readme.read_text(encoding="utf-8")
    assert text.count(START) == 1 and "newer table" in text and "old" not in text
    assert text.endswith("after\n")


def test_ten_journeys_cover_all_five_hubs() -> None:
    assert len(JOURNEYS) == 10
    assert {hub for _, hub, _ in JOURNEYS} == {
        "chatelet",
        "la_defense",
        "paris_saclay",
        "marne_la_vallee",
        "roissy_cdg",
    }


def test_journey_points_pair_each_origin_with_its_hub() -> None:
    import geopandas as gpd

    from commute.validation import journey_points

    codes = sorted({code for code, _, _ in JOURNEYS})
    origins = gpd.GeoDataFrame(
        {"id": codes},
        geometry=gpd.points_from_xy(range(len(codes)), [0] * len(codes)),
        crs="EPSG:4326",
    )
    hub_ids = ["chatelet", "la_defense", "paris_saclay", "marne_la_vallee", "roissy_cdg"]
    hubs = gpd.GeoDataFrame(
        {"id": hub_ids}, geometry=gpd.points_from_xy([0] * 5, range(5)), crs="EPSG:4326"
    )
    starts, ends = journey_points(origins, hubs)

    assert starts["id"].tolist() == [f"j{n}" for n in range(1, 11)]
    assert ends["id"].tolist() == [f"h{n}" for n in range(1, 11)]  # distinct from origins
    # journey 10 starts at Provins (77379) and ends at Chatelet
    assert starts.geometry[9].x == codes.index("77379")
    assert ends.geometry[9].y == hub_ids.index("chatelet")


def test_platforms_near_keeps_only_close_platforms() -> None:
    from commute.validation import platforms_near

    stops = pd.DataFrame(
        {
            "stop_id": ["near", "station", "far"],
            "stop_lat": ["48.8620", "48.8617", "48.8700"],  # ~30 m, 0 m, ~920 m north
            "stop_lon": ["2.3470", "2.3470", "2.3470"],
            "location_type": ["0", "1", "0"],
        }
    )
    kept = platforms_near(stops, 2.3470, 48.8617, 300)
    assert kept["stop_id"].tolist() == ["near"]  # the station (type 1) and far stop dropped
    assert kept["distance_m"].iloc[0] == pytest.approx(33, abs=2)


def test_table_shows_before_column_when_present() -> None:
    sheet = _sheet([18, 132]).assign(engine_0815_walk36_minutes=[21, 133])
    table = markdown_table(compare(sheet))
    assert "Before D54, walk 3.6 km/h" in table
    assert "| 18 | 18 | +0 | ✅ | 21 (+3) |" in table
