"""Shared downloader (ingestion/fetch.py), tested against a real local HTTP server."""

import hashlib
import http.server
import json
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest
import requests

from ingestion.fetch import (
    IncompleteDownloadError,
    download_file,
    expected_total,
    make_session,
    read_manifest,
    record_download,
)

PAYLOAD = b"id_mutation,code_commune\n2024-1,01001\n" * 1000
BIG = PAYLOAD * 20  # ~760 KB: spans many download chunks


class _Handler(http.server.BaseHTTPRequestHandler):
    hits: dict[str, int] = {}

    last_accept_encoding: str | None = None

    def do_GET(self) -> None:
        _Handler.hits[self.path] = _Handler.hits.get(self.path, 0) + 1
        _Handler.last_accept_encoding = self.headers.get("Accept-Encoding")
        if self.path == "/ok.csv":
            self.send_response(200)
            self.send_header("Content-Length", str(len(PAYLOAD)))
            self.send_header("Last-Modified", "Wed, 21 Oct 2026 09:23:12 GMT")
            self.end_headers()
            self.wfile.write(PAYLOAD)
        elif self.path == "/flaky.bin":
            rng = self.headers.get("Range")
            if rng is None:
                # Announce the full file, send half, close: like the Insee gateway.
                self.send_response(200)
                self.send_header("Content-Length", str(len(BIG)))
                self.end_headers()
                self.wfile.write(BIG[: len(BIG) // 2])
                self.close_connection = True
            else:
                start = int(rng.removeprefix("bytes=").rstrip("-"))
                rest = BIG[start:]
                self.send_response(206)
                self.send_header("Content-Length", str(len(rest)))
                self.send_header("Content-Range", f"bytes {start}-{len(BIG) - 1}/{len(BIG)}")
                self.end_headers()
                self.wfile.write(rest)
        elif self.path == "/corrupt.zip":
            body = b"PK this is not really a zip"
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/truncated.csv":
            # Announce more bytes than we send: the client must not keep a partial file.
            self.send_response(200)
            self.send_header("Content-Length", str(len(PAYLOAD) * 2))
            self.end_headers()
            self.wfile.write(PAYLOAD)
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, *args: object) -> None:  # keep test output quiet
        pass


@pytest.fixture(scope="module")
def server() -> Iterator[str]:
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


@pytest.fixture
def session() -> requests.Session:
    return make_session(retries=0)


def test_download_writes_file_and_provenance(server: str, session, tmp_path: Path) -> None:
    dest = tmp_path / "dvf" / "full-2024.csv.gz"
    record = download_file(f"{server}/ok.csv", dest, session, raw_dir=tmp_path)

    assert dest.read_bytes() == PAYLOAD
    assert record is not None
    assert record.path == "dvf/full-2024.csv.gz"  # relative, POSIX: portable across machines
    assert record.bytes == len(PAYLOAD)
    assert record.sha256 == hashlib.sha256(PAYLOAD).hexdigest()
    assert record.last_modified == "Wed, 21 Oct 2026 09:23:12 GMT"
    assert record.downloaded_at_utc.endswith("+00:00")  # rule 7: UTC


def test_second_download_is_skipped(server: str, session, tmp_path: Path) -> None:
    dest = tmp_path / "skip.csv"
    _Handler.hits.pop("/ok.csv", None)
    download_file(f"{server}/ok.csv", dest, session, raw_dir=tmp_path)
    again = download_file(f"{server}/ok.csv", dest, session, raw_dir=tmp_path)

    assert again is None
    assert _Handler.hits["/ok.csv"] == 1  # the server was not contacted a second time


def test_http_error_leaves_no_file(server: str, session, tmp_path: Path) -> None:
    dest = tmp_path / "missing.csv"
    with pytest.raises(requests.HTTPError):
        download_file(f"{server}/nope.csv", dest, session, raw_dir=tmp_path)
    assert not dest.exists()
    assert not list(tmp_path.glob("*.part"))


def test_truncated_transfer_never_becomes_the_final_file(server: str, session, tmp_path) -> None:
    dest = tmp_path / "truncated.csv"
    with pytest.raises(IncompleteDownloadError, match="incomplete after 2 attempts"):
        download_file(
            f"{server}/truncated.csv", dest, session, raw_dir=tmp_path, timeout=5, max_attempts=2
        )
    assert not dest.exists(), "a partial download must never look like a complete file"


def test_interrupted_download_resumes_with_range(server: str, session, tmp_path) -> None:
    dest = tmp_path / "flaky.bin"
    _Handler.hits.pop("/flaky.bin", None)
    record = download_file(f"{server}/flaky.bin", dest, session, raw_dir=tmp_path, timeout=5)

    assert dest.read_bytes() == BIG
    assert record.sha256 == hashlib.sha256(BIG).hexdigest()  # hash of the whole file
    assert _Handler.hits["/flaky.bin"] == 2  # one cut-off transfer + one resume
    assert not list(tmp_path.glob("*.part"))


def test_manifest_accumulates_and_replaces(server: str, session, tmp_path: Path) -> None:
    manifest = tmp_path / "_manifest.json"
    first = download_file(f"{server}/ok.csv", tmp_path / "a.csv", session, raw_dir=tmp_path)
    second = download_file(f"{server}/ok.csv", tmp_path / "b.csv", session, raw_dir=tmp_path)
    record_download(manifest, first)
    record_download(manifest, second)
    record_download(manifest, first)  # same path again: replaced, not duplicated

    content = read_manifest(manifest)
    assert sorted(content) == ["a.csv", "b.csv"]
    assert json.loads(manifest.read_text(encoding="utf-8"))["a.csv"]["sha256"] == first.sha256


def test_read_manifest_missing_file_is_empty(tmp_path: Path) -> None:
    assert read_manifest(tmp_path / "nothing.json") == {}


def test_corrupt_zip_is_rejected(server: str, session, tmp_path: Path) -> None:
    dest = tmp_path / "census.zip"
    with pytest.raises(IncompleteDownloadError, match="not a readable zip"):
        download_file(f"{server}/corrupt.zip", dest, session, raw_dir=tmp_path)
    assert not dest.exists()
    assert not list(tmp_path.glob("*.part"))


@pytest.mark.parametrize(
    ("status", "headers", "total"),
    [
        (200, {"Content-Length": "168169576"}, 168_169_576),
        (206, {"Content-Range": "bytes 32693767-168169575/168169576"}, 168_169_576),
        (206, {"Content-Range": "bytes 0-9/*"}, None),
        (200, {}, None),
        (200, {"Content-Length": "10", "Content-Encoding": "gzip"}, None),
    ],
    ids=["full", "partial", "partial-unknown", "no-length", "content-encoded"],
)
def test_expected_total(status, headers, total) -> None:
    assert expected_total(status, headers) == total


def test_downloads_refuse_transparent_compression(server: str, session, tmp_path) -> None:
    # With gzip accepted, a gateway may re-compress, drop Content-Length and truncate
    # silently (Insee Melodi, 2026-12-01). Asking for identity keeps sizes checkable.
    download_file(f"{server}/ok.csv", tmp_path / "x.csv", session, raw_dir=tmp_path)
    assert _Handler.last_accept_encoding == "identity"
