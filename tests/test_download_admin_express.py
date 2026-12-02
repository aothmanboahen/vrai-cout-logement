"""ADMIN EXPRESS via WFS: the completeness check that replaces the size check."""

import json
from pathlib import Path

import pytest

from ingestion.download_admin_express import (
    SOURCES,
    IncompleteFeatureCollectionError,
    check_feature_collection,
    wfs_url,
)


def _write(path: Path, payload: dict | str) -> Path:
    text = payload if isinstance(payload, str) else json.dumps(payload)
    path.write_text(text, encoding="utf-8")
    return path


def _collection(n: int, matched: int | None) -> dict:
    features = [{"type": "Feature", "properties": {}, "geometry": None} for _ in range(n)]
    collection = {"type": "FeatureCollection", "features": features}
    if matched is not None:
        collection["numberMatched"] = matched
    return collection


def test_complete_collection_returns_count(tmp_path) -> None:
    assert check_feature_collection(_write(tmp_path / "c.geojson", _collection(3, 3))) == 3


def test_server_cap_is_detected(tmp_path) -> None:
    path = _write(tmp_path / "c.geojson", _collection(1000, 1266))
    with pytest.raises(IncompleteFeatureCollectionError, match="1000 features returned, 1266"):
        check_feature_collection(path)


@pytest.mark.parametrize(
    "payload",
    ['{"type": "FeatureCollection", "features": [', "<ows:ExceptionReport/>", {"type": "x"}],
    ids=["truncated-json", "wfs-error-xml", "not-a-collection"],
)
def test_invalid_answers_are_rejected(tmp_path, payload) -> None:
    with pytest.raises(IncompleteFeatureCollectionError):
        check_feature_collection(_write(tmp_path / "c.geojson", payload))


def test_urls_pin_the_2026_edition_and_ask_for_geojson() -> None:
    for src in SOURCES:
        assert "ADMINEXPRESS-COG.2026" in src.url
        assert "OUTPUTFORMAT=application%2Fjson" in src.url
    assert "%2775%27" in wfs_url("commune", "code_insee_du_departement IN ('75')")
