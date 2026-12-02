"""Phase 0 contract tests: the Makefile interface and the data-safety net.

These guard the two promises the repo makes before any data arrives:
1. Anyone can discover and run the pipeline through `make` (the agreed targets).
2. Data, databases, models and secrets can never be committed (working rule 4).
"""

import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
MAKEFILE = REPO_ROOT / "Makefile"

REQUIRED_TARGETS = {
    "help",
    "ingest",
    "transform",
    "commute",
    "train",
    "study",
    "app",
    "test",
    "all",
}

# Pipeline steps not built yet, with the phase that will implement them.
PENDING_TARGETS = {
    "commute": 3,
    "app": 5,
    "train": 6,
    "study": 7,
}

requires_make = pytest.mark.skipif(shutil.which("make") is None, reason="GNU make not installed")


def _run_make(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["make", "--no-print-directory", *args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def _declared_targets() -> set[str]:
    return set(re.findall(r"^([a-z][a-z0-9_-]*):", MAKEFILE.read_text(encoding="utf-8"), re.M))


def test_makefile_declares_every_required_target() -> None:
    missing = REQUIRED_TARGETS - _declared_targets()
    assert not missing, f"Makefile is missing targets: {sorted(missing)}"


def test_every_target_is_phony() -> None:
    phony_line = re.search(r"^\.PHONY:(.*)$", MAKEFILE.read_text(encoding="utf-8"), re.M)
    assert phony_line, "Makefile has no .PHONY declaration"
    not_phony = REQUIRED_TARGETS - set(phony_line.group(1).split())
    assert not not_phony, f"Targets missing from .PHONY: {sorted(not_phony)}"


@requires_make
def test_make_help_lists_every_target() -> None:
    result = _run_make("help")
    assert result.returncode == 0, result.stderr
    for target in REQUIRED_TARGETS:
        assert f"make {target}" in result.stdout, f"`make help` does not mention {target}"


@requires_make
def test_make_without_arguments_shows_help() -> None:
    assert "available commands" in _run_make().stdout


@requires_make
@pytest.mark.parametrize(("target", "phase"), sorted(PENDING_TARGETS.items()))
def test_unbuilt_targets_fail_loudly(target: str, phase: int) -> None:
    """A step that does nothing must not exit 0, or `make all` would lie."""
    result = _run_make(target)
    assert result.returncode != 0
    assert f"Phase {phase}" in result.stdout


@pytest.mark.parametrize(
    "path",
    [
        "data/raw/dvf/2025/75.csv.gz",
        "data/dvf.duckdb",
        "somewhere/else/warehouse.duckdb",
        "commute/output/travel_times.parquet",
        "app/cache/mart_true_cost.parquet",
        "ml/models/price_model.lgb",
        "models/quantile_p90.txt",
        "ml/price_model.joblib",
        ".env",
        ".env.local",
        ".streamlit/secrets.toml",
        "transform/target/manifest.json",
    ],
)
def test_gitignore_blocks_data_models_and_secrets(path: str) -> None:
    """Working rule 4, enforced: `git check-ignore` must match each path."""
    result = subprocess.run(
        ["git", "check-ignore", "--no-index", "-q", path],
        cwd=REPO_ROOT,
        check=False,
    )
    assert result.returncode == 0, f"{path} is NOT ignored by .gitignore"


@pytest.mark.parametrize(
    "path",
    [".env.example", "ingestion/download.py", "README.md", "transform/models/marts/fct_sales.sql"],
)
def test_gitignore_keeps_source_files(path: str) -> None:
    """The ignore rules must not be so broad that they hide real source files."""
    result = subprocess.run(
        ["git", "check-ignore", "--no-index", "-q", path],
        cwd=REPO_ROOT,
        check=False,
    )
    assert result.returncode == 1, f"{path} is wrongly ignored by .gitignore"
