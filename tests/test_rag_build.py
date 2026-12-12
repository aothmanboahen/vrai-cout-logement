"""Embedding calls and the published passages file, without network."""

import json
import zipfile
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from assistant.rag.build import PASSAGES_FILE, build
from assistant.rag.embed import EmbeddingError, embed, parse_response
from assistant.tools import search_passages

FIXTURE = Path(__file__).parent / "fixtures" / "service_public_F99999.xml"
SETTINGS = {"url": "https://example.test/v1/embeddings", "model": "voyage-4", "dimension": 3}


class FakeResponse:
    def __init__(self, payload: dict) -> None:
        self.payload = payload

    def raise_for_status(self) -> None:
        pass

    def json(self) -> dict:
        return self.payload


class FakeSession:
    """Answers like the embeddings API: one vector per input, a token count."""

    def __init__(self) -> None:
        self.calls: list[dict] = []

    def post(self, url, headers, json, timeout):  # noqa: A002 - mirrors requests' signature
        self.calls.append({"url": url, "headers": headers, "json": json})
        n = len(json["input"])
        data = [{"index": i, "embedding": [1.0, float(i), 0.5]} for i in reversed(range(n))]
        return FakeResponse({"data": data, "usage": {"total_tokens": 10 * n}})


def test_embed_batches_and_keeps_input_order(monkeypatch) -> None:
    monkeypatch.setattr("assistant.rag.embed.BATCH", 2)
    session = FakeSession()
    vectors, tokens = embed(
        ["a", "b", "c"], input_type="document", settings=SETTINGS, api_key="k", session=session
    )
    assert len(session.calls) == 2 and tokens == 30
    assert [v[1] for v in vectors] == [0.0, 1.0, 0.0]  # sorted by index within each batch
    call = session.calls[0]
    assert call["headers"]["Authorization"] == "Bearer k"
    assert call["json"] == {"input": ["a", "b"], "model": "voyage-4", "input_type": "document",
                            "output_dimension": 3}  # fmt: skip


def test_unexpected_responses_fail_loudly() -> None:
    with pytest.raises(EmbeddingError, match="keys"):
        parse_response({"embeddings": [[1.0]]}, 1)
    with pytest.raises(EmbeddingError, match="2 vectors for 3"):
        parse_response({"data": [{"embedding": [1.0]}, {"embedding": [2.0]}]}, 3)
    with pytest.raises(ValueError):
        embed(["a"], input_type="other", settings=SETTINGS, api_key="k", session=FakeSession())


def test_build_writes_searchable_passages(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    archive = raw / "service_public" / "vosdroits-2026-12.zip"
    archive.parent.mkdir(parents=True)
    with zipfile.ZipFile(archive, "w") as z:
        z.write(FIXTURE, "F99999.xml")
    manifest = tmp_path / "_manifest.json"
    entry = {"downloaded_at_utc": "2026-12-12T09:00:00+00:00"}
    manifest.write_text(json.dumps({"service_public/vosdroits-2026-12.zip": entry}))

    meta = build(
        archive,
        "k",
        tmp_path / "out",
        fiche_ids=["F99999"],
        settings=SETTINGS,
        manifest_path=manifest,
        raw_dir=raw,
        session=FakeSession(),
    )
    table = pq.read_table(tmp_path / "out" / PASSAGES_FILE)
    assert meta["passages"] == table.num_rows > 0
    assert meta["fetched_at_utc"] == "2026-12-12T09:00:00+00:00"
    kind = table.schema.field("embedding").type
    assert pa.types.is_fixed_size_list(kind) and kind.list_size == 3
    assert kind.value_type == pa.float32()
    hits = search_passages(table.to_pandas(), [1.0, 0.0, 0.5], k=2)
    assert hits["similarity"].iloc[0] == pytest.approx(1.0)
    assert set(hits.columns) >= {"url", "source_modified", "fetched_at_utc", "text"}
