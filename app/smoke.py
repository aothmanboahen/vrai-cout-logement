"""Smoke test of the published data: load every Parquet file and check row counts.

Run before publishing a Release (refresh.yml, on data/export) and in CI against
the newest Release (inside the app's Docker image), so a broken or truncated
export is caught before the public app shows it (D91).

    uv run python -m app.smoke                  # newest export Release on GitHub
    uv run python -m app.smoke --dir data/export

It also loads the price model and the Line 14 study the way the app does, and checks
the assistant's official passages (columns, guides, embeddings).
Exit code 0 when every check passes, 1 otherwise.
"""

import argparse
import fnmatch
import io
import json
import logging
import sys
from collections.abc import Callable
from pathlib import Path

import lightgbm as lgb
import pandas as pd

from app.data import RULES_FILE, fetch, latest_tag, release_assets
from ml.train import META_FILE, MODEL_FILES
from study.line14 import RESULTS_FILE as STUDY_FILE

RULES_META_FILE = "rules_corpus.json"  # assistant.rag.build.CORPUS_META_FILE

# Île-de-France has ~1,265 communes; with Paris in 20 arrondissements the
# export has 1,285 areas. Minimums sit a little below the scope, so a new
# commune merger does not fail the check but a truncated export does.
MIN_AREAS = 1_200
PROPERTY_TYPES = 2  # flats and houses
JOB_HUBS = 5
# 8 départements + Île-de-France, 2 types, at least 4 years of quarters
MIN_TREND_ROWS = 9 * PROPERTY_TYPES * 16

MIN_ROWS: dict[str, int] = {
    "dim_commune.parquet": MIN_AREAS,
    "mart_true_cost.parquet": MIN_AREAS * PROPERTY_TYPES,
    "mart_commune_prices.parquet": MIN_AREAS * PROPERTY_TYPES,
    "mart_commute.parquet": MIN_AREAS * JOB_HUBS,
    "mart_market_trends.parquet": MIN_TREND_ROWS,
    "mart_energy_benchmark.parquet": 1,
    "price_model_communes.parquet": MIN_AREAS * PROPERTY_TYPES,
    "travel_times_*.parquet": MIN_AREAS * JOB_HUBS,
    # the assistant's official passages: 571 from 28 guides when built (Phase 8)
    RULES_FILE: 300,
}
MIN_GUIDES = 15  # the brief asks for 15 to 30 official pages
RULES_COLUMNS = {
    "passage_id",
    "fiche_id",
    "title",
    "url",
    "source_modified",
    "fetched_at_utc",
    "text",
    "embedding",
}

log = logging.getLogger(__name__)


def minimum_rows(name: str) -> int | None:
    """The minimum row count for a published Parquet file, None if it has none."""
    for pattern, minimum in MIN_ROWS.items():
        if fnmatch.fnmatch(name, pattern):
            return minimum
    return None


def check_parquet(name: str, frame: pd.DataFrame) -> list[str]:
    """Problems with one published table: unknown file, too few rows."""
    minimum = minimum_rows(name)
    if minimum is None:
        return [f"{name}: no minimum row count defined in app/smoke.py"]
    if len(frame) < minimum:
        return [f"{name}: {len(frame):,} rows, expected at least {minimum:,}"]
    return []


def check_rules(frame: pd.DataFrame) -> list[str]:
    """Problems with the assistant's passages: missing columns, too few guides, no vectors."""
    missing = RULES_COLUMNS - set(frame.columns)
    if missing:
        return [f"{RULES_FILE}: missing columns {sorted(missing)}"]
    problems = []
    if frame["fiche_id"].nunique() < MIN_GUIDES:
        problems.append(
            f"{RULES_FILE}: {frame['fiche_id'].nunique()} guides, expected {MIN_GUIDES}+"
        )
    if frame["embedding"].isna().any() or frame["url"].eq("").any():
        problems.append(f"{RULES_FILE}: passages without an embedding or a URL")
    return problems


def check_rules_folder(folder: Path) -> list[str]:
    """Problems with a freshly built rules corpus (refresh.yml's monthly rules job)."""
    if not (folder / RULES_META_FILE).exists():
        return [f"{RULES_META_FILE}: missing"]
    frame = pd.read_parquet(folder / RULES_FILE)
    return check_parquet(RULES_FILE, frame) + check_rules(frame)


def check_manifest(manifest: dict, counts: dict[str, int]) -> list[str]:
    """Problems with manifest.json: row counts that differ from the files."""
    problems = []
    for table, expected in manifest.get("tables", {}).items():
        actual = counts.get(f"{table}.parquet")
        if actual is None:
            problems.append(f"manifest lists {table}, but {table}.parquet is missing")
        elif actual != expected:
            problems.append(f"{table}: manifest says {expected:,} rows, file has {actual:,}")
    return problems


def check_release(names: list[str], read: Callable[[str], bytes]) -> list[str]:
    """Every check on one export, given its file names and a reader.

    Returns:
        One line per problem; empty when the export is fine.
    """
    problems: list[str] = []
    parquets = sorted(n for n in names if n.endswith(".parquet"))
    counts: dict[str, int] = {}
    for pattern in MIN_ROWS:
        # the assistant's passages are optional until its API keys exist (D104)
        if pattern != RULES_FILE and not fnmatch.filter(parquets, pattern):
            problems.append(f"{pattern}: missing")
    for name in parquets:
        frame = pd.read_parquet(io.BytesIO(read(name)))
        counts[name] = len(frame)
        log.info("%-36s %8s rows", name, f"{len(frame):,}")
        problems += check_parquet(name, frame)
        if name == RULES_FILE:
            problems += check_rules(frame)

    if "manifest.json" in names:
        problems += check_manifest(json.loads(read("manifest.json")), counts)
    else:
        problems.append("manifest.json: missing")

    required = [*MODEL_FILES.values(), META_FILE, STUDY_FILE]
    if RULES_FILE in names:
        required.append(RULES_META_FILE)
    for name in required:
        if name not in names:
            problems.append(f"{name}: missing")
    if not problems:
        for name in MODEL_FILES.values():
            lgb.Booster(model_str=read(name).decode("utf-8"))
        study = json.loads(read(STUDY_FILE))
        if "main" not in study:
            problems.append(f"{STUDY_FILE}: no main estimate")
    return problems


def main(argv: list[str] | None = None) -> int:
    """Check the newest export Release, or a local export folder with --dir."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dir", type=Path, help="local export folder (default: GitHub)")
    parser.add_argument("--rules", type=Path, help="only check a rules corpus folder")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    if args.rules:
        problems = check_rules_folder(args.rules)
        for problem in problems:
            log.error("FAIL %s", problem)
        if not problems:
            log.info("OK: the rules passages have their columns, guides and embeddings.")
        return 1 if problems else 0

    if args.dir:
        source = str(args.dir)
        names = [p.name for p in args.dir.iterdir() if p.is_file()]

        def read(name: str) -> bytes:
            return (args.dir / name).read_bytes()
    else:
        source, assets = release_assets()
        names = list(assets)
        # The app reads the Release marked Latest (D106): it must be the newest export
        marked = latest_tag()
        if marked != source:
            log.error("FAIL Release marked Latest: %s, newest export: %s", marked, source)
            return 1

        def read(name: str) -> bytes:
            return fetch(assets[name]).content

    log.info("Smoke test of %s", source)
    problems = check_release(names, read)
    for problem in problems:
        log.error("FAIL %s", problem)
    if not problems:
        log.info("OK: every Parquet file loads with enough rows; model and study load.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
