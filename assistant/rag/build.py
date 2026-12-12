"""Build the rules corpus the app searches: passages + embeddings, one Parquet file.

    uv run python -m ingestion.download_service_public   # this month's archive
    uv run python -m assistant.rag.build                 # needs VOYAGE_API_KEY

Writes data/assistant/rules_passages.parquet (published in the export Release
with the other app files) and rules_corpus.json (what was built, from what).
Each passage keeps its guide's URL, DILA's last-modified date and our download
date (`fetched_at_utc`, from the raw-data manifest), so answers cite both.
"""

import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import requests

from assistant.llm_client import api_key, load_config
from assistant.rag.corpus import embedding_text, passages, read_corpus
from assistant.rag.embed import embed
from ingestion.config import DATA_DIR, MANIFEST_PATH, RAW_DIR
from ingestion.download_service_public import LICENCE, latest_archive
from ingestion.fetch import setup_logging

logger = logging.getLogger(__name__)

OUT_DIR = DATA_DIR / "assistant"
PASSAGES_FILE = "rules_passages.parquet"
CORPUS_META_FILE = "rules_corpus.json"


def fetched_at(archive: Path, manifest_path: Path = MANIFEST_PATH, raw_dir: Path = RAW_DIR) -> str:
    """When the archive was downloaded (UTC, ISO), from the raw-data manifest."""
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    key = archive.relative_to(raw_dir).as_posix()
    return manifest[key]["downloaded_at_utc"]


def passages_table(
    rows: list[dict[str, Any]], vectors: list[list[float]], fetched: str
) -> pa.Table:
    """Passages with a fixed-size FLOAT embedding column (DuckDB reads it as FLOAT[n])."""
    frame = pd.DataFrame(rows).assign(fetched_at_utc=fetched)
    dim = len(vectors[0])
    table = pa.Table.from_pandas(frame, preserve_index=False)
    embedding = pa.FixedSizeListArray.from_arrays(
        pa.array([x for v in vectors for x in v], type=pa.float32()), dim
    )
    return table.append_column("embedding", embedding)


def build(
    archive: Path,
    api_key: str,
    out_dir: Path = OUT_DIR,
    *,
    fiche_ids: list[str] | None = None,
    settings: dict[str, Any] | None = None,
    manifest_path: Path = MANIFEST_PATH,
    raw_dir: Path = RAW_DIR,
    session: requests.Session | None = None,
) -> dict[str, Any]:
    """Parse, cut, embed and write the corpus. Returns its metadata.

    Args:
        archive: A monthly service-public archive.
        api_key: Voyage AI key.
        out_dir: Where the Parquet file and its metadata go.
        fiche_ids: Guides to include (default: the 28 of corpus.FICHES).
        settings: The [embeddings] config block (default: assistant/config.toml).
        manifest_path: Raw-data manifest holding the archive's download date.
        raw_dir: Raw data root the manifest paths are relative to.
        session: HTTP session for the embeddings API.
    """
    settings = settings or load_config()["embeddings"]
    fiches = read_corpus(archive, fiche_ids)
    rows = [row for fiche in fiches for row in passages(fiche)]
    vectors, tokens = embed(
        [embedding_text(r) for r in rows],
        input_type="document",
        settings=settings,
        api_key=api_key,
        session=session,
    )
    fetched = fetched_at(archive, manifest_path, raw_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    pq.write_table(passages_table(rows, vectors, fetched), out_dir / PASSAGES_FILE)
    meta = {
        "built_at_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "archive": archive.name,
        "fetched_at_utc": fetched,
        "licence": LICENCE,
        "publisher": "service-public.gouv.fr (DILA)",
        "fiches": {
            f.fiche_id: {"title": f.title, "url": f.url, "modified": f.modified} for f in fiches
        },
        "passages": len(rows),
        "embedding_model": settings["model"],
        "embedding_dimension": settings["dimension"],
        "embedding_tokens": tokens,
    }
    (out_dir / CORPUS_META_FILE).write_text(
        json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    logger.info("%d passages from %d guides, %d tokens embedded", len(rows), len(fiches), tokens)
    return meta


def published_files(out_dir: Path = OUT_DIR) -> tuple[Path, ...]:
    """What the export Release carries for the assistant."""
    return (out_dir / PASSAGES_FILE, out_dir / CORPUS_META_FILE)


def main() -> None:
    """Build from the newest monthly archive; the key comes from VOYAGE_API_KEY (env or secrets)."""
    setup_logging()
    key = api_key("VOYAGE_API_KEY")
    if not key:
        raise SystemExit("VOYAGE_API_KEY is not set (env or .streamlit/secrets.toml)")
    build(latest_archive(), key)


if __name__ == "__main__":
    main()
