"""Download Insee reference data into data/raw/insee/.

- COG 2026: official list of communes (plain CSV).
- Filosofi 2023 and census 2023 housing: Melodi files (no API key), each a zip
  with <name>_data.csv and <name>_metadata.csv, extracted into
  data/raw/insee/extracted/<name>/.

The Melodi server is slow and has truncated transfers silently; fetch.py
verifies sizes and resumes, so a re-run continues where it stopped.

Run: `uv run python -m ingestion.download_insee`
"""

from ingestion.archive import extract_members
from ingestion.config import MANIFEST_PATH, RAW_DIR
from ingestion.fetch import LICENCE_OUVERTE, FileSource, download_sources, setup_logging

_MELODI = {
    "filosofi_2023": ("DS_FILOSOFI_CC", "DS_FILOSOFI_CC_2023_CSV_FR"),
    "rp_logement_2023": (
        "DS_RP_TD_LOGEMENT_CARACT_PRINC",
        "DS_RP_TD_LOGEMENT_CARACT_PRINC_2023_CSV_FR",
    ),
}

SOURCES: list[FileSource] = [
    FileSource(
        key="insee_cog_communes_2026",
        url="https://www.insee.fr/fr/statistiques/fichier/8740222/v_commune_2026.csv",
        path="insee/v_commune_2026.csv",
        licence=LICENCE_OUVERTE,
    ),
    *(
        FileSource(
            key=f"insee_{key}",
            url=f"https://api.insee.fr/melodi/file/{dataset}/{file}",
            path=f"insee/{file}.zip",
            licence=LICENCE_OUVERTE,
        )
        for key, (dataset, file) in _MELODI.items()
    ),
]


def main() -> None:
    """Download the Insee files and extract the Melodi zips."""
    setup_logging()
    paths = download_sources(SOURCES, raw_dir=RAW_DIR, manifest_path=MANIFEST_PATH)
    for path in paths:
        if path.suffix == ".zip":
            extract_members(path, RAW_DIR / "insee" / "extracted" / path.stem)


if __name__ == "__main__":
    main()
