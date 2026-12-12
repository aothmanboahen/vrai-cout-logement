"""Download the service-public.gouv.fr practical guides (Particuliers) for the assistant.

The rules assistant (Phase 8, `explain_rules`) answers only from official pages
(D95). DILA publishes every guide as XML in one archive, under Licence Ouverte;
this script stores one copy per month, so a monthly refresh picks up updated
guides while a rerun in the same month downloads nothing (idempotent).

Source checked on 2026-12-12: data.gouv.fr dataset "Fiches pratiques et
ressources de Service-Public.gouv.fr Particuliers" (Premier ministre / DILA).

Run: `uv run python -m ingestion.download_service_public`
"""

import logging
from datetime import UTC, datetime
from pathlib import Path

from ingestion.config import MANIFEST_PATH, RAW_DIR
from ingestion.fetch import FileSource, download_sources, setup_logging

logger = logging.getLogger(__name__)

URL = "https://lecomarquage.service-public.gouv.fr/vdd/3.5/part/zip/vosdroits-latest.zip"
LICENCE = "Licence Ouverte / Etalab 2.0"


def monthly_source(today: datetime | None = None) -> FileSource:
    """The archive for the current UTC month, e.g. service_public/vosdroits-2026-12.zip.

    Args:
        today: Reference time (UTC); defaults to now.

    Returns:
        The file to download; its path changes once a month.
    """
    month = (today or datetime.now(UTC)).strftime("%Y-%m")
    return FileSource(
        key=f"service_public_{month}",
        url=URL,
        path=f"service_public/vosdroits-{month}.zip",
        licence=LICENCE,
    )


def latest_archive(raw_dir: Path = RAW_DIR) -> Path:
    """Most recent monthly archive on disk.

    Raises:
        FileNotFoundError: If no archive was downloaded yet.
    """
    archives = sorted((raw_dir / "service_public").glob("vosdroits-*.zip"))
    if not archives:
        raise FileNotFoundError("no service-public archive: run ingestion.download_service_public")
    return archives[-1]


def main() -> None:
    """Download this month's archive unless it is already on disk."""
    setup_logging()
    paths = download_sources([monthly_source()], raw_dir=RAW_DIR, manifest_path=MANIFEST_PATH)
    logger.info("service-public archive: %s", paths[0])


if __name__ == "__main__":
    main()
