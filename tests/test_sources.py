"""Source registry: complete scope, safe paths, unique keys. Plus opt-in live URL checks."""

from pathlib import PurePosixPath

import pytest
import requests

from ingestion import (
    download_admin_express,
    download_bdnb,
    download_dvf,
    download_georisques,
    download_gtfs,
    download_insee,
    download_insee_grid,
    download_osm,
)
from ingestion import download_dpe as ademe_dpe
from ingestion.config import IDF_DEPARTEMENTS, SCOPE_DEPARTEMENTS, USER_AGENT, scope_departements

SCRIPTS = {
    "dvf": download_dvf,
    "insee": download_insee,
    "georisques": download_georisques,
    "bdnb": download_bdnb,
    "gtfs": download_gtfs,
    "osm": download_osm,
    "admin_express": download_admin_express,
    "insee_grid": download_insee_grid,
}
SOURCES = [src for module in SCRIPTS.values() for src in module.SOURCES]


def test_scope_is_the_eight_idf_departements() -> None:
    assert IDF_DEPARTEMENTS == ("75", "77", "78", "91", "92", "93", "94", "95")


def test_keys_and_paths_are_unique() -> None:
    assert len({s.key for s in SOURCES}) == len(SOURCES)
    assert len({s.path for s in SOURCES}) == len(SOURCES)


@pytest.mark.parametrize("source", SOURCES, ids=lambda s: s.key)
def test_paths_stay_inside_raw_dir(source) -> None:
    path = PurePosixPath(source.path)
    assert not path.is_absolute() and ".." not in path.parts and "\\" not in source.path


@pytest.mark.parametrize("source", SOURCES, ids=lambda s: s.key)
def test_urls_are_https_and_licensed(source) -> None:
    assert source.url.startswith("https://")
    assert source.licence


@pytest.mark.parametrize(("folder", "module"), SCRIPTS.items())
def test_each_script_saves_under_its_own_folder(folder, module) -> None:
    assert all(src.path.startswith(f"{folder}/") for src in module.SOURCES)


def test_every_departement_in_scope_has_bdnb_and_tri() -> None:
    # all 8 IDF départements by default; only the sample's in CI (D57)
    assert scope_departements("") == IDF_DEPARTEMENTS
    assert {s.key for s in download_bdnb.SOURCES} == {f"bdnb_{d}" for d in SCOPE_DEPARTEMENTS}
    tri = {s.key for s in download_georisques.SOURCES if "tri" in s.key}
    assert tri == {f"georisques_tri_{d}" for d in SCOPE_DEPARTEMENTS}


def test_dvf_covers_five_rolling_years() -> None:
    assert list(download_dvf.PINNED_FILES) == ["2021s2", "2022", "2023", "2024", "2025", "2026s1"]
    keys = [s.key for s in download_dvf.SOURCES]
    assert keys == [f"dvf_{p}" for p in download_dvf.selected_periods()]  # all, or CI's sample


def test_user_agent_carries_no_personal_data() -> None:
    assert "@" not in USER_AGENT


# --- Live checks: `uv run pytest -m network` (excluded from `make test`) -----------


@pytest.mark.network
@pytest.mark.parametrize("source", SOURCES, ids=lambda s: s.key)
def test_source_url_is_live(source) -> None:
    response = requests.head(
        source.url, allow_redirects=True, timeout=60, headers={"User-Agent": USER_AGENT}
    )
    if response.status_code in (403, 405):  # some servers refuse HEAD: ask for one byte
        response = requests.get(
            source.url, headers={"Range": "bytes=0-0", "User-Agent": USER_AGENT}, timeout=60
        )
    assert response.status_code in (200, 206), f"{source.url} -> {response.status_code}"


@pytest.mark.network
def test_dpe_schema_still_has_our_fields() -> None:
    url = f"https://data.ademe.fr/data-fair/api/v1/datasets/{ademe_dpe.DPE_DATASET_ID}"
    schema = requests.get(url, timeout=60, headers={"User-Agent": USER_AGENT}).json()["schema"]
    live = {field["key"] for field in schema}
    assert set(ademe_dpe.DPE_FIELDS) <= live, set(ademe_dpe.DPE_FIELDS) - live


def test_scope_defaults_to_all_of_idf_and_accepts_a_subset() -> None:
    from ingestion.config import scope_departements

    assert scope_departements("") == IDF_DEPARTEMENTS
    assert scope_departements("94") == ("94",)
    assert scope_departements(" 94,75 ") == ("75", "94")  # canonical order
    with pytest.raises(ValueError, match="not Île-de-France"):
        scope_departements("13")


def test_dvf_periods_default_to_all_and_accept_a_subset() -> None:
    from ingestion.download_dvf import _FILES, selected_periods

    assert selected_periods("") == tuple(_FILES)
    assert selected_periods("2024") == ("2024",)
    with pytest.raises(ValueError, match="unknown DVF periods"):
        selected_periods("1999")
