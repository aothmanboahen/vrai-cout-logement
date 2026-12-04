"""Download Géorisques climate-risk maps into data/raw/georisques/.

- Clay shrink-swell exposure: one national shapefile zip (ExpoArgile_Fxx_L93).
- Floods: Directive Inondation 2020 "TRI" maps, one zip per département
  (the number in the file name is a département code, not a region code).
  They cover designated TRI areas only (Métropole francilienne, Meaux).

The zips are read directly by load_raw.py (GDAL reads inside zips), so nothing
is extracted here.

Run: `uv run python -m ingestion.download_georisques`
"""

from ingestion.config import MANIFEST_PATH, RAW_DIR, SCOPE_DEPARTEMENTS
from ingestion.fetch import LICENCE_OUVERTE, FileSource, download_sources, setup_logging

SOURCES: list[FileSource] = [
    FileSource(
        key="georisques_argiles",
        url="https://files.georisques.fr/argiles/AleaRG_Fxx_L93.zip",
        path="georisques/AleaRG_Fxx_L93.zip",
        licence=LICENCE_OUVERTE,
    ),
    *(
        FileSource(
            key=f"georisques_tri_{dep}",
            url=f"https://files.georisques.fr/di_2020/tri_2020_sig_di_{dep}.zip",
            path=f"georisques/tri_2020_sig_di_{dep}.zip",
            licence=LICENCE_OUVERTE,
        )
        for dep in SCOPE_DEPARTEMENTS
    ),
]


def main() -> None:
    """Download the clay map and the TRI flood maps not yet on disk."""
    setup_logging()
    download_sources(SOURCES, raw_dir=RAW_DIR, manifest_path=MANIFEST_PATH)


if __name__ == "__main__":
    main()
