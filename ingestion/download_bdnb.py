"""Download the BDNB (national building database) into data/raw/bdnb/.

One CSV zip per IDF département, millésime 2026-02.b (CSTB, 2026-10-05). Each
zip holds ~60 tables; we extract the 9 we use into data/raw/bdnb/extracted/depNN/.

Run: `uv run python -m ingestion.download_bdnb`
"""

from ingestion.archive import extract_members
from ingestion.config import MANIFEST_PATH, RAW_DIR, SCOPE_DEPARTEMENTS
from ingestion.fetch import LICENCE_OUVERTE, FileSource, download_sources, setup_logging

MILLESIME = "2026-02-b"
_BASE = f"https://open-data.s3.fr-par.scw.cloud/bdnb_millesime_{MILLESIME}"

# Buildings, their risks and DPE, parcels, and the relation tables that join
# DPE (via the RNB building id) and DVF (via the parcel id) to buildings.
TABLES: tuple[str, ...] = (
    "batiment_groupe",
    "batiment_groupe_risques",
    "batiment_groupe_dpe_representatif_logement",
    "dpe_logement",
    "rel_batiment_groupe_dpe_logement",
    "parcelle",
    "rel_batiment_groupe_parcelle",
    "batiment_construction",
    "rel_batiment_construction_rnb",
)


def _source(dep: str) -> FileSource:
    name = f"open_data_millesime_{MILLESIME}_dep{dep}_csv.zip"
    return FileSource(
        key=f"bdnb_{dep}",
        url=f"{_BASE}/millesime_{MILLESIME}_dep{dep}/{name}",
        path=f"bdnb/{name}",
        licence=LICENCE_OUVERTE,
    )


SOURCES: list[FileSource] = [_source(dep) for dep in SCOPE_DEPARTEMENTS]


def main() -> None:
    """Download each département zip and extract the tables we use."""
    setup_logging()
    zips = download_sources(SOURCES, raw_dir=RAW_DIR, manifest_path=MANIFEST_PATH)
    wanted = {f"{table}.csv" for table in TABLES}
    for dep, zip_path in zip(SCOPE_DEPARTEMENTS, zips, strict=True):
        extract_members(
            zip_path, RAW_DIR / "bdnb" / "extracted" / f"dep{dep}", wanted, flatten=True
        )


if __name__ == "__main__":
    main()
