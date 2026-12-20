"""Load the app's tables from the latest export Release on GitHub.

The app never reads the warehouse: it uses the same aggregated Parquet files
anyone can download (D58), from the newest `export-dvf-<date>` Release. Set
VCL_APP_DATA_DIR to read a local folder instead (e.g. data/export, offline).
"""

import io
import json
import os
from pathlib import Path
from typing import Any

import lightgbm as lgb
import pandas as pd
import requests
import shapely
import streamlit as st

from ingestion.config import USER_AGENT
from ml.train import COMMUNES_FILE, META_FILE, MODEL_FILES
from study.line14 import RESULTS_FILE as STUDY_FILE

REPO = "aothmanboahen/vrai-cout-logement"
RELEASE_PREFIX = "export-dvf-"
RELEASES_PAGE = f"https://github.com/{REPO}/releases"
TABLES = (
    "dim_commune",
    "mart_true_cost",
    "mart_commute",
    "mart_market_trends",
    "mart_energy_benchmark",
)
CACHE_SECONDS = 6 * 3600  # a new Release appears at most twice a year
RULES_FILE = "rules_passages.parquet"  # assistant.rag.build.PASSAGES_FILE


def latest_release(releases: list[dict[str, Any]]) -> dict[str, Any]:
    """The newest published export Release (tags sort by date: export-dvf-YYYY-MM-DD).

    Raises:
        LookupError: No export Release is published.
    """
    exports = [
        r
        for r in releases
        if r["tag_name"].startswith(RELEASE_PREFIX)
        and not r.get("draft")
        and not r.get("prerelease")
    ]
    if not exports:
        raise LookupError(f"no {RELEASE_PREFIX}* Release in {REPO}")
    return max(exports, key=lambda r: r["tag_name"])


def fetch(url: str) -> requests.Response:
    """GET a URL with the project's User-Agent; raises on an HTTP error.

    Only the smoke test calls the GitHub API (to list every file of a Release).
    GitHub allows 60 unauthenticated API calls per hour and per IP address, and
    CI runners share addresses: when GITHUB_TOKEN is set, API calls send it.
    """
    headers = {"User-Agent": USER_AGENT}
    token = os.environ.get("GITHUB_TOKEN")
    if token and url.startswith("https://api.github.com/"):
        headers["Authorization"] = f"Bearer {token}"
    response = requests.get(url, headers=headers, timeout=60)
    response.raise_for_status()
    return response


def tag_from_location(location: str) -> str:
    """The tag in github.com's redirect for /releases/latest (.../releases/tag/<tag>).

    Raises:
        LookupError: No tag in the redirect, or the Release marked Latest is not
            an export (a backup Release published without --latest=false).
    """
    _, found, tag = location.rstrip("/").rpartition("/releases/tag/")
    if not found or not tag.startswith(RELEASE_PREFIX):
        raise LookupError(f"the Release marked Latest in {REPO} is not an export: {location!r}")
    return tag


def latest_tag() -> str:
    """Tag of the Release marked Latest, which refresh.yml sets on every export (D106).

    Read from the redirect of github.com/<repo>/releases/latest, which is not
    the GitHub API: no rate limit and no token. On Streamlit Community Cloud,
    whose apps share IP addresses, the API's 60 calls per hour ran out.
    """
    response = requests.get(
        f"{RELEASES_PAGE}/latest",
        headers={"User-Agent": USER_AGENT},
        allow_redirects=False,
        timeout=60,
    )
    return tag_from_location(response.headers.get("Location", ""))


def asset_url(tag: str, name: str) -> str:
    """Download link of one file of a Release (github.com, not the API)."""
    return f"{RELEASES_PAGE}/download/{tag}/{name}"


def release_assets() -> tuple[str, dict[str, str]]:
    """Tag and download URL per file name of the newest export Release (GitHub API).

    For the smoke test, which needs the list of every file; the app itself
    uses latest_tag() and asset_url(), which need no API call.
    """
    release = latest_release(
        fetch(f"https://api.github.com/repos/{REPO}/releases?per_page=100").json()
    )
    return release["tag_name"], {a["name"]: a["browser_download_url"] for a in release["assets"]}


@st.cache_data(ttl=CACHE_SECONDS, show_spinner=False)
def load_tables() -> tuple[dict[str, pd.DataFrame], dict[str, Any]]:
    """Every table the app uses, plus the Release's manifest (date, licence note)."""
    local = os.environ.get("VCL_APP_DATA_DIR")
    if local:
        folder = Path(local)
        tables = {t: pd.read_parquet(folder / f"{t}.parquet") for t in TABLES}
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        manifest["release"] = f"local: {folder}"
        return tables, manifest

    tag = latest_tag()
    tables = {
        t: pd.read_parquet(io.BytesIO(fetch(asset_url(tag, f"{t}.parquet")).content))
        for t in TABLES
    }
    manifest = fetch(asset_url(tag, "manifest.json")).json()
    manifest["release"] = tag
    return tables, manifest


@st.cache_resource(ttl=CACHE_SECONDS, show_spinner=False)
def load_price_model() -> tuple[dict[str, lgb.Booster], pd.DataFrame, dict[str, Any]]:
    """Page 3's models (estimate, 10th and 90th percentile), inputs and metadata.

    From the same Release (or VCL_APP_DATA_DIR) as the tables (D74).
    """
    local = os.environ.get("VCL_APP_DATA_DIR")
    if local:
        folder = Path(local)

        def read(name: str) -> bytes:
            return (folder / name).read_bytes()
    else:
        tag = latest_tag()

        def read(name: str) -> bytes:
            return fetch(asset_url(tag, name)).content

    models = {k: lgb.Booster(model_str=read(f).decode("utf-8")) for k, f in MODEL_FILES.items()}
    inputs = pd.read_parquet(io.BytesIO(read(COMMUNES_FILE)))
    meta = json.loads(read(META_FILE))
    return models, inputs, meta


@st.cache_resource(ttl=CACHE_SECONDS, show_spinner=False)
def load_rules_passages() -> pd.DataFrame:
    """Page 5's official passages with their embeddings (rules_passages.parquet, D95-D98).

    From the same Release (or VCL_APP_DATA_DIR) as the tables. Raises if the file
    is missing, so page 5 can say the assistant is not available yet.
    """
    local = os.environ.get("VCL_APP_DATA_DIR")
    if local:
        return pd.read_parquet(Path(local) / RULES_FILE)
    return pd.read_parquet(io.BytesIO(fetch(asset_url(latest_tag(), RULES_FILE)).content))


@st.cache_data(ttl=CACHE_SECONDS, show_spinner=False)
def load_study() -> dict[str, Any]:
    """Page 4's Line 14 study results, from the same Release (or VCL_APP_DATA_DIR) (D85)."""
    local = os.environ.get("VCL_APP_DATA_DIR")
    if local:
        return json.loads((Path(local) / STUDY_FILE).read_text(encoding="utf-8"))
    return fetch(asset_url(latest_tag(), STUDY_FILE)).json()


def boundaries_geojson(communes: pd.DataFrame, tolerance_deg: float = 0.0005) -> dict[str, Any]:
    """Area outlines as a GeoJSON FeatureCollection (WGS84), keyed by commune_code.

    Simplified to ~50 m (tolerance in degrees) so 1,285 areas draw quickly;
    neighbouring outlines may no longer touch exactly, invisible at map scale.
    """
    geoms = shapely.from_wkt(communes["boundary_wkt_wgs84"].to_numpy())
    geoms = shapely.simplify(geoms, tolerance_deg, preserve_topology=True)
    features = [
        {
            "type": "Feature",
            "geometry": shapely.geometry.mapping(geom),
            "properties": {"commune_code": code},
        }
        for code, geom in zip(communes["commune_code"], geoms, strict=True)
    ]
    return {"type": "FeatureCollection", "features": features}
