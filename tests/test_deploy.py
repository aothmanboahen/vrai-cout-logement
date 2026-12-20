"""Phase 9: smoke test of the published data, pinned app requirements, Dockerfile."""

import json
import shutil
import subprocess
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
import pytest

from app import smoke
from app.data import RULES_FILE
from app.smoke import RULES_META_FILE
from ml.train import META_FILE, MODEL_FILES
from study.line14 import RESULTS_FILE as STUDY_FILE

ROOT = Path(__file__).resolve().parents[1]

ROWS = {
    "dim_commune": 1_285,
    "mart_true_cost": 2_570,
    "mart_commune_prices": 2_570,
    "mart_commute": 6_425,
    "mart_market_trends": 360,
    "mart_energy_benchmark": 1,
}


@pytest.fixture(scope="module")
def model_text() -> str:
    rng = np.random.default_rng(0)
    x = rng.normal(size=(200, 2))
    data = lgb.Dataset(x, x[:, 0] + rng.normal(size=200))
    booster = lgb.train({"verbose": -1, "num_leaves": 4}, data, num_boost_round=2)
    return booster.model_to_string()


@pytest.fixture
def export(tmp_path: Path, model_text: str) -> Path:
    """A complete export folder with the real row counts, as published."""
    for table, n in ROWS.items():
        pd.DataFrame({"id": range(n)}).to_parquet(tmp_path / f"{table}.parquet")
    pd.DataFrame({"id": range(2_570)}).to_parquet(tmp_path / "price_model_communes.parquet")
    pd.DataFrame({"id": range(6_425)}).to_parquet(tmp_path / "travel_times_2026-12-08.parquet")
    (tmp_path / "manifest.json").write_text(json.dumps({"tables": ROWS}), encoding="utf-8")
    for name in MODEL_FILES.values():
        (tmp_path / name).write_bytes(model_text.encode("utf-8"))  # LF, as published
    (tmp_path / META_FILE).write_text("{}", encoding="utf-8")
    (tmp_path / STUDY_FILE).write_text(json.dumps({"main": {"coef": 0.0}}), encoding="utf-8")
    rules_passages(571, 28).to_parquet(tmp_path / RULES_FILE)
    (tmp_path / RULES_META_FILE).write_text("{}", encoding="utf-8")
    return tmp_path


def rules_passages(n: int, guides: int) -> pd.DataFrame:
    """Passages shaped like rules_passages.parquet."""
    fiche = [f"F{i % guides}" for i in range(n)]
    return pd.DataFrame(
        {
            "passage_id": [f"{f}-{i}" for i, f in enumerate(fiche)],
            "fiche_id": fiche,
            "title": "t",
            "url": [
                f"https://www.service-public.gouv.fr/particuliers/vosdroits/{f}" for f in fiche
            ],
            "source_modified": "2026-08-05",
            "fetched_at_utc": "2026-12-12T09:00:00+00:00",
            "text": "x",
            "embedding": [[0.1, 0.2]] * n,
        }
    )


def test_rules_passages_need_enough_guides_and_columns(export: Path) -> None:
    rules_passages(571, 10).to_parquet(export / RULES_FILE)
    assert run(export) == [f"{RULES_FILE}: 10 guides, expected 15+"]
    rules_passages(571, 28).drop(columns="fetched_at_utc").to_parquet(export / RULES_FILE)
    assert run(export) == [f"{RULES_FILE}: missing columns ['fetched_at_utc']"]
    (export / RULES_META_FILE).unlink()
    rules_passages(571, 28).to_parquet(export / RULES_FILE)
    assert run(export) == [f"{RULES_META_FILE}: missing"]


def run(folder: Path) -> list[str]:
    names = [p.name for p in folder.iterdir()]
    return smoke.check_release(names, lambda name: (folder / name).read_bytes())


def test_complete_export_passes(export: Path) -> None:
    assert run(export) == []
    assert smoke.main(["--dir", str(export)]) == 0


def test_minimums_follow_the_scope() -> None:
    assert smoke.minimum_rows("dim_commune.parquet") == 1_200
    assert smoke.minimum_rows("mart_commute.parquet") == 6_000
    assert smoke.minimum_rows("travel_times_2027-03-02.parquet") == 6_000
    assert smoke.minimum_rows("mart_market_trends.parquet") == 288
    assert smoke.minimum_rows("something_new.parquet") is None


def test_truncated_table_fails(export: Path) -> None:
    pd.DataFrame({"id": range(100)}).to_parquet(export / "mart_true_cost.parquet")
    problems = run(export)
    assert any("mart_true_cost.parquet: 100 rows, expected at least 2,400" in p for p in problems)
    assert any("manifest says 2,570 rows, file has 100" in p for p in problems)
    assert smoke.main(["--dir", str(export)]) == 1


def test_empty_commute_fails(export: Path) -> None:
    pd.DataFrame({"id": []}).to_parquet(export / "travel_times_2026-12-08.parquet")
    assert any(p.startswith("travel_times_2026-12-08.parquet: 0 rows") for p in run(export))


def test_missing_files_fail(export: Path) -> None:
    (export / "mart_commute.parquet").unlink()
    (export / STUDY_FILE).unlink()
    problems = run(export)
    assert "mart_commute.parquet: missing" in problems
    assert any("manifest lists mart_commute" in p for p in problems)
    assert f"{STUDY_FILE}: missing" in problems


def test_unknown_parquet_needs_a_minimum(export: Path) -> None:
    pd.DataFrame({"id": [1]}).to_parquet(export / "mart_new.parquet")
    assert run(export) == ["mart_new.parquet: no minimum row count defined in app/smoke.py"]


def test_study_without_main_estimate_fails(export: Path) -> None:
    (export / STUDY_FILE).write_text("{}", encoding="utf-8")
    assert run(export) == [f"{STUDY_FILE}: no main estimate"]


# --- Pinned requirements for Streamlit Community Cloud and Docker -------------


@pytest.mark.skipif(shutil.which("uv") is None, reason="needs uv")
def test_app_requirements_match_the_lock() -> None:
    """app/requirements.txt is exactly what uv exports from uv.lock (regenerate if not)."""
    exported = subprocess.run(
        ["uv", "export", "--only-group", "app", "--no-hashes", "--no-emit-project", "--frozen"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout

    def pins(text: str) -> list[str]:
        return [line for line in text.splitlines() if line and not line.startswith(("#", " "))]

    committed = (ROOT / "app" / "requirements.txt").read_text(encoding="utf-8")
    assert pins(committed) == pins(exported), (
        "app/requirements.txt is stale: uv export --only-group app --no-hashes "
        "--no-emit-project -o app/requirements.txt"
    )


def test_app_requirements_are_pinned_and_light() -> None:
    lines = (ROOT / "app" / "requirements.txt").read_text(encoding="utf-8").splitlines()
    pins = [line.split(";")[0].strip() for line in lines if line and line[0] not in "# "]
    assert pins and all("==" in p for p in pins)
    names = {p.split("==")[0].lower() for p in pins}
    assert {"streamlit", "lightgbm", "pandas", "pyarrow", "plotly"} <= names
    # pipeline-only tools stay out of the app's install
    assert not names & {"dagster", "dbt-core", "dbt-duckdb", "r5py", "shap", "pre-commit"}


# --- GitHub token: only for the API, only when set -----------------------------


class _Response:
    def raise_for_status(self) -> None:
        pass


def test_fetch_sends_the_token_to_the_api_only(monkeypatch: pytest.MonkeyPatch) -> None:
    from app import data

    seen: dict[str, dict[str, str]] = {}

    def fake_get(url: str, headers: dict[str, str], timeout: int) -> _Response:
        seen[url] = headers
        return _Response()

    monkeypatch.setattr(data.requests, "get", fake_get)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    data.fetch("https://api.github.com/repos/x/y/releases")
    assert "Authorization" not in seen["https://api.github.com/repos/x/y/releases"]

    monkeypatch.setenv("GITHUB_TOKEN", "t0ken")
    data.fetch("https://api.github.com/repos/x/y/releases")
    data.fetch("https://github.com/x/y/releases/download/tag/file.parquet")
    assert seen["https://api.github.com/repos/x/y/releases"]["Authorization"] == "Bearer t0ken"
    assert "Authorization" not in seen["https://github.com/x/y/releases/download/tag/file.parquet"]


def test_docker_image_stays_small_and_clean() -> None:
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    ignore = (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
    assert "pip install -r app/requirements.txt" in dockerfile
    assert "USER streamlit" in dockerfile
    assert {"data/", ".env", ".git", "*.duckdb", "*.parquet"} <= set(ignore)
    # Streamlit Community Cloud installs the same system package
    assert "libgomp1" in dockerfile
    assert "libgomp1" in (ROOT / "packages.txt").read_text(encoding="utf-8").splitlines()


def test_packages_txt_holds_package_names_only() -> None:
    """Streamlit Cloud passes every word to apt-get: no comments, no blank lines."""
    lines = (ROOT / "packages.txt").read_text(encoding="utf-8").splitlines()
    assert lines
    for line in lines:
        assert line and " " not in line and not line.startswith("#"), repr(line)


def test_rules_folder_check(tmp_path: Path) -> None:
    rules_passages(571, 28).to_parquet(tmp_path / RULES_FILE)
    assert smoke.main(["--rules", str(tmp_path)]) == 1  # metadata file missing
    (tmp_path / RULES_META_FILE).write_text("{}", encoding="utf-8")
    assert smoke.main(["--rules", str(tmp_path)]) == 0
    rules_passages(100, 28).to_parquet(tmp_path / RULES_FILE)
    assert smoke.check_rules_folder(tmp_path) == [f"{RULES_FILE}: 100 rows, expected at least 300"]


def test_release_without_the_assistant_corpus_passes(export: Path) -> None:
    (export / RULES_FILE).unlink()
    (export / RULES_META_FILE).unlink()
    assert run(export) == []  # optional until the assistant is activated (D104)


# --- The app downloads without the GitHub API (D106) ----------------------------


def test_latest_tag_is_read_from_the_redirect() -> None:
    from app.data import tag_from_location

    base = "https://github.com/aothmanboahen/vrai-cout-logement/releases/tag/"
    assert tag_from_location(base + "export-dvf-2026-10-20") == "export-dvf-2026-10-20"
    with pytest.raises(LookupError):  # a backup Release marked Latest by mistake
        tag_from_location(base + "data-insee-2026-12")
    with pytest.raises(LookupError):  # no Release at all: no redirect
        tag_from_location("")


def test_app_loaders_never_call_the_api(monkeypatch: pytest.MonkeyPatch) -> None:
    from app import data

    monkeypatch.delenv("VCL_APP_DATA_DIR", raising=False)
    urls: list[str] = []

    class _Redirect:
        headers = {"Location": f"{data.RELEASES_PAGE}/tag/export-dvf-2026-10-20"}

    def fake_get(url: str, **_: object) -> object:
        urls.append(url)
        if url.endswith("/releases/latest"):
            return _Redirect()
        raise RuntimeError("stop after the first download")

    monkeypatch.setattr(data.requests, "get", fake_get)
    for loader in (data.load_tables, data.load_price_model, data.load_study):
        with pytest.raises(RuntimeError):
            loader.__wrapped__()
    assert urls and not [u for u in urls if "api.github.com" in u]
    assert any("/releases/download/export-dvf-2026-10-20/" in u for u in urls)


def test_refresh_marks_each_export_as_latest() -> None:
    workflow = (ROOT / ".github" / "workflows" / "refresh.yml").read_text(encoding="utf-8")
    assert 'gh release create "$TAG" data/export/* --latest' in workflow
    assert 'gh release edit "$TAG" --latest' in workflow
