"""Paths and scope constants shared by every ingestion module.

Data never lives in the repo tree that git tracks: everything goes under `data/`
(git-ignored, working rule 4). Set `VCL_DATA_DIR` to put it elsewhere, e.g. on
a bigger disk; the code never hard-codes an absolute path.
"""

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = Path(os.environ.get("VCL_DATA_DIR", REPO_ROOT / "data"))
RAW_DIR = DATA_DIR / "raw"
WAREHOUSE_PATH = DATA_DIR / "dvf.duckdb"  # name set by the Phase 1 brief
MANIFEST_PATH = RAW_DIR / "_manifest.json"
PROGRESS_PATH = REPO_ROOT / "PROGRESS.md"

# Project scope: the 8 Île-de-France départements (codes are TEXT, rule 7).
IDF_DEPARTEMENTS: tuple[str, ...] = ("75", "77", "78", "91", "92", "93", "94", "95")


def scope_departements(value: str | None = None) -> tuple[str, ...]:
    """Départements this run covers: all of IDF, or a subset for a sample run.

    CI builds on one département (decision D57) by setting
    VCL_DEPARTEMENTS=94; unset, the run covers all of Île-de-France.

    Raises:
        ValueError: A code is not an Île-de-France département.
    """
    raw = os.environ.get("VCL_DEPARTEMENTS", "") if value is None else value
    if not raw.strip():
        return IDF_DEPARTEMENTS
    codes = tuple(code.strip() for code in raw.split(",") if code.strip())
    unknown = sorted(set(codes) - set(IDF_DEPARTEMENTS))
    if unknown:
        raise ValueError(f"not Île-de-France départements: {unknown}")
    return tuple(code for code in IDF_DEPARTEMENTS if code in codes)  # keep canonical order


SCOPE_DEPARTEMENTS: tuple[str, ...] = scope_departements()

# Generous Lambert-93 (EPSG:2154) rectangle around Île-de-France, used only to
# avoid reading all of France from national shapefiles. Exact clipping to
# communes happens later in dbt; this box just has to contain the region.
IDF_BBOX_L93: tuple[float, float, float, float] = (580_000.0, 6_770_000.0, 750_000.0, 6_910_000.0)

# Identifies our client to open-data servers; deliberately generic (no personal data).
USER_AGENT = "vrai-cout-logement-ingestion/0.1 (+open-data research pipeline)"
