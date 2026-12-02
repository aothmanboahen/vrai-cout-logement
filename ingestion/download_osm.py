"""Download the Île-de-France OpenStreetMap extract into data/raw/osm/.

Geofabrik only serves "latest"; the first snapshot is kept (idempotent) and its
date is in the manifest. Nothing is loaded into DuckDB: r5py reads the .pbf
directly in Phase 3.

Run: `uv run python -m ingestion.download_osm`
"""

from ingestion.config import MANIFEST_PATH, RAW_DIR
from ingestion.fetch import FileSource, download_sources, setup_logging

SOURCES: list[FileSource] = [
    FileSource(
        key="osm_idf",
        url="https://download.geofabrik.de/europe/france/ile-de-france/ile-de-france-latest.osm.pbf",
        path="osm/ile-de-france-latest.osm.pbf",
        licence="ODbL 1.0 (OpenStreetMap contributors)",
    )
]


def main() -> None:
    """Download the OSM extract if not yet on disk."""
    setup_logging()
    download_sources(SOURCES, raw_dir=RAW_DIR, manifest_path=MANIFEST_PATH)


if __name__ == "__main__":
    main()
