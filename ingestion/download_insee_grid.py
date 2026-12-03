"""Download the Insee 200 m population grid (Filosofi 2021) into data/raw/insee_grid/.

Used in Phase 3 to place each area's commute origin at its population-weighted
centre instead of its geometric centre (a commune's centroid can fall in a
forest or a lake; people live elsewhere).

One CSV row per inhabited 200 m cell: `idcar_200m` (INSPIRE id encoding the
cell's corner in EPSG:3035), `ind` (number of residents, imputed for very
small cells: `i_est_200` = 1), `lcog_geo` (commune code(s) as of 2021). Only the
mainland file is extracted. Insee, published February 2026, Licence Ouverte.

Run: `uv run python -m ingestion.download_insee_grid`
"""

from ingestion.archive import extract_members
from ingestion.config import MANIFEST_PATH, RAW_DIR
from ingestion.fetch import LICENCE_OUVERTE, FileSource, download_sources, setup_logging

SOURCES: list[FileSource] = [
    FileSource(
        key="insee_grid_200m_2021",
        url="https://www.insee.fr/fr/statistiques/fichier/8735162/Filosofi2021_carreaux_200m_csv.zip",
        path="insee_grid/Filosofi2021_carreaux_200m_csv.zip",
        licence=LICENCE_OUVERTE,
    )
]

MAINLAND_FILE = "carreaux_200m_met.csv"


def main() -> None:
    """Download the grid zip and extract the mainland France file."""
    setup_logging()
    (zip_path,) = download_sources(SOURCES, raw_dir=RAW_DIR, manifest_path=MANIFEST_PATH)
    extract_members(zip_path, RAW_DIR / "insee_grid" / "extracted", {MAINLAND_FILE}, flatten=True)


if __name__ == "__main__":
    main()
