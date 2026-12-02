"""Download IGN ADMIN EXPRESS COG 2026 boundaries into data/raw/admin_express/.

Commune polygons for maps, for clipping risk maps to communes, and for checking
that DVF points fall in their commune. Not in the original brief; added
2026-12-02 (decision D26) because no other source provides boundaries.

IGN's file downloads are .7z archives (a format we cannot read without a new
dependency), so we query IGN's WFS service instead. It returns GeoJSON
(WGS-84) filtered server-side to IDF. The layer name pins the 2026 edition,
matching the Insee COG 2026 we use.

- communes: the 1,266 IDF communes (Paris as one commune, 75056)
- arrondissements: Paris's 20 municipal arrondissements (75101-75120), the
  level at which Filosofi and the census publish Paris figures

Run: `uv run python -m ingestion.download_admin_express`
"""

import json
import logging
from pathlib import Path
from urllib.parse import urlencode

from ingestion.config import IDF_DEPARTEMENTS, MANIFEST_PATH, RAW_DIR
from ingestion.fetch import LICENCE_OUVERTE, FileSource, download_sources, setup_logging

logger = logging.getLogger(__name__)

EDITION = "ADMINEXPRESS-COG.2026"
_WFS = "https://data.geopf.fr/wfs/ows"


def wfs_url(layer: str, cql_filter: str) -> str:
    """Return a WFS 2.0 GetFeature URL returning GeoJSON for one filtered layer."""
    params = {
        "SERVICE": "WFS",
        "VERSION": "2.0.0",
        "REQUEST": "GetFeature",
        "TYPENAMES": f"{EDITION}:{layer}",
        "OUTPUTFORMAT": "application/json",
        "CQL_FILTER": cql_filter,
    }
    return f"{_WFS}?{urlencode(params)}"


_DEPS = ",".join(f"'{d}'" for d in IDF_DEPARTEMENTS)

SOURCES: list[FileSource] = [
    FileSource(
        key="admin_express_communes",
        url=wfs_url("commune", f"code_insee_du_departement IN ({_DEPS})"),
        path="admin_express/communes_idf_2026.geojson",
        licence=LICENCE_OUVERTE,
    ),
    FileSource(
        key="admin_express_arrondissements",
        url=wfs_url("arrondissement_municipal", "code_insee_de_la_commune_de_rattach = '75056'"),
        path="admin_express/arrondissements_paris_2026.geojson",
        licence=LICENCE_OUVERTE,
    ),
]


class IncompleteFeatureCollectionError(ValueError):
    """The WFS answer is not valid GeoJSON, or holds fewer features than matched."""


def check_feature_collection(path: Path) -> int:
    """Check a downloaded WFS GeoJSON answer is complete; return its feature count.

    WFS servers cap features per request and answer without Content-Length,
    so the size check of fetch.py cannot apply. Completeness is checked on the
    content instead: the JSON must parse and every matched feature must be returned.

    Raises:
        IncompleteFeatureCollectionError: Unparseable, or numberReturned < numberMatched.
    """
    try:
        collection = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise IncompleteFeatureCollectionError(f"{path.name}: not valid GeoJSON ({exc})") from exc
    features = collection.get("features")
    if collection.get("type") != "FeatureCollection" or not isinstance(features, list):
        raise IncompleteFeatureCollectionError(f"{path.name}: not a FeatureCollection")
    matched = collection.get("numberMatched")
    if isinstance(matched, int) and matched != len(features):
        raise IncompleteFeatureCollectionError(
            f"{path.name}: {len(features)} features returned, {matched} matched (server cap?)"
        )
    return len(features)


def main() -> None:
    """Download both boundary layers and verify they are complete."""
    setup_logging()
    for path in download_sources(SOURCES, raw_dir=RAW_DIR, manifest_path=MANIFEST_PATH):
        try:
            count = check_feature_collection(path)
        except IncompleteFeatureCollectionError:
            path.unlink()  # never keep a file that would be skipped as "done" next run
            raise
        logger.info("%s: %d features", path.name, count)


if __name__ == "__main__":
    main()
