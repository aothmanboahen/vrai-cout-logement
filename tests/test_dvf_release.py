"""Detection of a new Geo-DVF delivery (refresh.yml) and the download override."""

import json
from pathlib import Path

import pytest

from ingestion import download_dvf
from ingestion.dvf_release import BASE_URL, delivery_date, delivery_files, fetch_urls


def test_pinned_files_parse_back_to_themselves() -> None:
    # the API parser and the pinned table use the same shape: a refresh run and
    # a normal run name periods and paths identically
    urls = [BASE_URL + path for path in download_dvf.PINNED_FILES.values()]
    assert delivery_files(urls) == download_dvf.PINNED_FILES


def test_other_resources_are_ignored() -> None:
    urls = [
        BASE_URL + "20270415-101010/full-2026.csv.gz",
        BASE_URL + "20270415-101010/notice.pdf",
        BASE_URL + "20270415-101010/departements-2026.zip",
        "https://elsewhere.example/20270415-101010/full-2025.csv.gz",  # not data.gouv
    ]
    assert delivery_files(urls) == {"2026": "20270415-101010/full-2026.csv.gz"}


def test_periods_are_in_chronological_order() -> None:
    urls = [
        BASE_URL + "20270415-000002/full-2027-s1.csv.gz",
        BASE_URL + "20270415-000001/full-2022-s2.csv.gz",
        BASE_URL + "20270415-000001/full-2024.csv.gz",
    ]
    assert list(delivery_files(urls)) == ["2022s2", "2024", "2027s1"]


def test_delivery_date_is_the_latest_upload_day() -> None:
    assert delivery_date(download_dvf.PINNED_FILES) == "2026-10-20"
    files = {"2024": "20270414-235959/full-2024.csv.gz", "2025": "20270415-000100/full-2025.csv.gz"}
    assert delivery_date(files) == "2027-04-15"


def test_no_yearly_file_is_an_error() -> None:
    with pytest.raises(ValueError, match="no Geo-DVF yearly file"):
        delivery_date({})


def test_download_uses_pinned_files_unless_told_otherwise(tmp_path: Path) -> None:
    assert download_dvf.delivery_files("") == download_dvf.PINNED_FILES
    newer = {"2026": "20270415-101010/full-2026.csv.gz"}
    path = tmp_path / "dvf_files.json"
    path.write_text(json.dumps(newer), encoding="utf-8")
    assert download_dvf.delivery_files(str(path)) == newer


@pytest.mark.network
def test_live_api_lists_a_delivery() -> None:
    files = delivery_files(fetch_urls())
    assert len(files) >= 4  # about five years of sales, one file per year
    assert delivery_date(files) >= "2026-10-20"
