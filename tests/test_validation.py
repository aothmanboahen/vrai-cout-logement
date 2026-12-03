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
    write_readme_section,
)


def _sheet(planner: list) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "journey": [1, 2],
            "from_area": ["Paris 11e (75111)", "Provins (77379)"],
            "from_address": ["6 Avenue Parmentier 75011 Paris", "1 Rue X 77160 Provins"],
            "to_hub": ["Châtelet", "Châtelet"],
            "our_median_minutes": [14, 101],
            "planner_minutes": planner,
        }
    )


def test_difference_and_tolerance() -> None:
    result = compare(_sheet([12, 93]))
    assert result["difference_minutes"].tolist() == [2, 8]
    assert result["within_tolerance"].tolist() == [True, False]


def test_missing_planner_time_is_refused() -> None:
    with pytest.raises(ValueError, match="journeys \\[2\\]"):
        compare(_sheet([12, None]))


def test_table_has_summary_line() -> None:
    table = markdown_table(compare(_sheet([12, 93])))
    assert (
        "| 1 | Paris 11e (75111), 6 Avenue Parmentier 75011 Paris | Châtelet | 14 | 12 | +2 | ✅ |"
        in table
    )
    assert "1/2 journeys within ±5 minutes" in table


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
