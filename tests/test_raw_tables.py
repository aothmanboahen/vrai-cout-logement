"""Phase 1 acceptance: every raw table exists in data/dvf.duckdb and is non-empty.

Runs against the real database built by `make ingest`. When the database does
not exist (fresh clone, CI without data) the tests are skipped with a clear
reason instead of failing: the offline unit tests cover the code itself.
"""

import duckdb
import pytest

from ingestion import download_dvf
from ingestion.config import SCOPE_DEPARTEMENTS, WAREHOUSE_PATH
from ingestion.load_raw import EXPECTED_TABLES

pytestmark = pytest.mark.skipif(
    not WAREHOUSE_PATH.exists(), reason=f"{WAREHOUSE_PATH} not built yet: run `make ingest`"
)


@pytest.fixture(scope="module")
def con() -> duckdb.DuckDBPyConnection:
    connection = duckdb.connect(str(WAREHOUSE_PATH), read_only=True)
    yield connection
    connection.close()


@pytest.mark.parametrize("table", EXPECTED_TABLES)
def test_raw_table_exists_and_is_not_empty(con, table: str) -> None:
    exists = con.execute(
        "SELECT count(*) FROM duckdb_tables() WHERE schema_name = 'raw' AND table_name = ?",
        [table],
    ).fetchone()[0]
    assert exists == 1, f"raw.{table} is missing"
    rows = con.execute(f"SELECT count(*) FROM raw.{table}").fetchone()[0]
    assert rows > 0, f"raw.{table} is empty"


@pytest.mark.parametrize("table", EXPECTED_TABLES)
def test_raw_table_is_all_varchar_plus_lineage(con, table: str) -> None:
    types = dict(
        con.execute(f"SELECT column_name, column_type FROM (DESCRIBE raw.{table})").fetchall()
    )
    assert types.pop("_loaded_at") == "TIMESTAMP"
    assert types.pop("_source_file") == "VARCHAR"
    assert set(types.values()) == {"VARCHAR"}


def test_dvf_holds_exactly_the_scope_departements(con) -> None:
    deps = {
        r[0]
        for r in con.execute("SELECT DISTINCT code_departement FROM raw.dvf_mutations").fetchall()
    }
    assert deps == set(SCOPE_DEPARTEMENTS)


def test_dvf_has_every_selected_yearly_file(con) -> None:
    files = con.execute("SELECT count(DISTINCT _source_file) FROM raw.dvf_mutations").fetchone()[0]
    assert files == len(download_dvf.selected_periods())  # full run: 2021 S2 ... 2026 S1


def test_dpe_covers_every_scope_departement(con) -> None:
    deps = {
        r[0]
        for r in con.execute(
            "SELECT DISTINCT code_departement_ban FROM raw.dpe_logements"
        ).fetchall()
    }
    assert deps == set(SCOPE_DEPARTEMENTS)


def test_commune_codes_keep_leading_zeros(con) -> None:
    # COG covers all of France, so département 01 communes must read "01001", not "1001".
    assert (
        con.execute("SELECT count(*) FROM raw.insee_cog_communes WHERE COM = '01001'").fetchone()[0]
        == 1
    )
