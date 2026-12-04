"""Download Geo-DVF (property sales) into data/raw/dvf/.

Since the 2026-10-20 delivery Etalab publishes one national file per year; the
former per-département tree is archived and scheduled for deletion. We fetch
the national files (pinned to the October 2026 delivery, Jul 2021 - Jun 2026)
and keep only the 8 IDF départements in load_raw.py.

Run: `uv run python -m ingestion.download_dvf`
"""

import os

from ingestion.config import MANIFEST_PATH, RAW_DIR
from ingestion.fetch import LICENCE_OUVERTE, FileSource, download_sources, setup_logging

_BASE = "https://static.data.gouv.fr/resources/demandes-de-valeurs-foncieres-geolocalisees"
_FILES = {
    "2021s2": "20261020-113024/full-2021-s2.csv.gz",
    "2022": "20261020-114218/full-2022.csv.gz",
    "2023": "20261020-114336/full-2023.csv.gz",
    "2024": "20261020-114532/full-2024.csv.gz",
    "2025": "20261020-114721/full-2025.csv.gz",
    "2026s1": "20261020-114825/full-2026-s1.csv.gz",
}


def selected_periods(value: str | None = None) -> tuple[str, ...]:
    """Periods this run downloads: all, or a subset such as "2024" for CI (D57).

    Read from VCL_DVF_PERIODS (comma-separated keys of _FILES) when not given.

    Raises:
        ValueError: A period is not one of the published files.
    """
    raw = os.environ.get("VCL_DVF_PERIODS", "") if value is None else value
    if not raw.strip():
        return tuple(_FILES)
    periods = tuple(p.strip() for p in raw.split(",") if p.strip())
    unknown = sorted(set(periods) - set(_FILES))
    if unknown:
        raise ValueError(f"unknown DVF periods {unknown}; known: {list(_FILES)}")
    return tuple(p for p in _FILES if p in periods)


SOURCES: list[FileSource] = [
    FileSource(
        key=f"dvf_{period}",
        url=f"{_BASE}/{suffix}",
        path=f"dvf/{suffix.rsplit('/', 1)[1]}",
        licence=LICENCE_OUVERTE,
    )
    for period, suffix in _FILES.items()
    if period in selected_periods()
]


def main() -> None:
    """Download every Geo-DVF yearly file not yet on disk."""
    setup_logging()
    download_sources(SOURCES, raw_dir=RAW_DIR, manifest_path=MANIFEST_PATH)


if __name__ == "__main__":
    main()
