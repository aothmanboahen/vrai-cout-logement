"""Shared download helpers: idempotent, verified, resumable, with a provenance manifest.

Three guarantees:
- Idempotent: a file already on disk is not downloaded again, so re-running
  `make ingest` is cheap, and the rolling GTFS snapshot is never silently replaced.
- Atomic and verified: bytes stream to `<name>.part`, which is renamed only once
  its size matches what the server announced (and, for zips, once it opens).
  An interrupted download never leaves a truncated file that looks valid.
- Resumable: slow or flaky servers (Insee Melodi throttles and drops long
  transfers) are resumed with HTTP `Range: bytes=N-` instead of restarting.
- Traceable: `_manifest.json` records URL, size, SHA-256, server Last-Modified
  and the UTC download time of every file, which answers "which data version
  produced this number?"
"""

import hashlib
import json
import logging
import os
import zipfile
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

import requests
from requests.adapters import HTTPAdapter, Retry  # Retry re-exported: no direct urllib3 import

from ingestion.config import USER_AGENT

logger = logging.getLogger(__name__)

# 64 KiB: bytes buffered in a chunk are lost if the connection drops mid-chunk,
# so smaller chunks mean less to re-fetch on resume; still fast on disk.
CHUNK_SIZE = 1 << 16


@dataclass(frozen=True)
class DownloadRecord:
    """Provenance of one downloaded file, as stored in the manifest."""

    url: str
    path: str
    bytes: int
    sha256: str
    downloaded_at_utc: str
    last_modified: str | None


class IncompleteDownloadError(OSError):
    """The bytes received do not form the complete file the server announced."""


def expected_total(status_code: int, headers: Mapping[str, str]) -> int | None:
    """Return the full file size the server announced, or None if it cannot be known.

    For a 206 (partial) response the total is after the slash of
    `Content-Range: bytes 100-199/1000`; for a 200 it is `Content-Length`.
    Content-encoded bodies (e.g. gzip) are skipped: the header then counts
    compressed bytes, while we count decoded ones.

    Args:
        status_code: HTTP status of the response.
        headers: Response headers.

    Returns:
        Total size in bytes, or None.
    """
    if headers.get("Content-Encoding", "identity") != "identity":
        return None
    if status_code == 206:
        total = headers.get("Content-Range", "").rsplit("/", 1)[-1]
        return int(total) if total.isdigit() else None
    length = headers.get("Content-Length")
    return int(length) if length and length.isdigit() else None


def _sha256(path: Path) -> str:
    sha = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(CHUNK_SIZE):
            sha.update(chunk)
    return sha.hexdigest()


def make_session(retries: int = 5) -> requests.Session:
    """Return a requests session that retries transient server and network errors.

    Args:
        retries: Maximum retries per request, with exponential backoff.

    Returns:
        A session with our generic User-Agent and retry policy mounted.
    """
    retry = Retry(
        total=retries,
        backoff_factor=2,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=("GET", "HEAD"),
    )
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


def download_file(
    url: str,
    dest: Path,
    session: requests.Session,
    *,
    raw_dir: Path,
    timeout: float = 120.0,
    max_attempts: int = 20,
) -> DownloadRecord | None:
    """Download `url` to `dest` unless `dest` already exists, resuming if interrupted.

    Args:
        url: Remote file URL.
        dest: Final local path.
        session: HTTP session (see `make_session`).
        raw_dir: Raw data root; the manifest stores `dest` relative to it.
        timeout: Seconds to wait for the server between bytes.
        max_attempts: Initial request plus resumes before giving up.

    Returns:
        The provenance record of a new download, or None if the file was already present.

    Raises:
        requests.HTTPError: The server answered with an error status after retries.
        IncompleteDownloadError: Still incomplete after `max_attempts` (the `.part`
            file is kept, so the next run resumes), or a zip that does not open.
    """
    if dest.exists():
        logger.info("skip (already downloaded): %s", dest.name)
        return None

    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    expected: int | None = None
    last_modified: str | None = None
    logger.info("download: %s", url)

    for attempt in range(1, max_attempts + 1):
        have = part.stat().st_size if part.exists() else 0
        # identity: our files are already compressed (zip, gz, pbf). Accepting gzip
        # made the Insee gateway re-compress on the fly, drop Content-Length and
        # truncate silently; identity keeps a length we can verify.
        headers = {"Accept-Encoding": "identity"}
        if have:
            headers["Range"] = f"bytes={have}-"
        stream_ended_cleanly = False
        try:
            with session.get(url, stream=True, timeout=timeout, headers=headers) as response:
                response.raise_for_status()
                if have and response.status_code != 206:
                    have = 0  # server ignored the Range header: start from scratch
                expected = expected_total(response.status_code, response.headers) or expected
                last_modified = response.headers.get("Last-Modified", last_modified)
                with part.open("ab" if have else "wb") as fh:
                    for chunk in response.iter_content(CHUNK_SIZE):
                        fh.write(chunk)
            stream_ended_cleanly = True
        except (
            requests.ConnectionError,
            requests.Timeout,
            requests.exceptions.ChunkedEncodingError,
        ) as exc:
            logger.warning("%s: transfer interrupted (%s)", dest.name, type(exc).__name__)

        size = part.stat().st_size if part.exists() else 0
        # A stream can end "cleanly" before the end of the file (Insee Melodi,
        # 2026-12-01: 32 MB of 168 MB, no error raised). Finishing the loop is
        # not proof of completeness: compare with the announced size.
        if expected is not None and size > expected:
            part.unlink()
            raise IncompleteDownloadError(f"{url}: received {size} bytes, more than {expected}")
        if stream_ended_cleanly and (expected is None or size == expected):
            break
        logger.warning(
            "%s: %d of %s bytes, resuming (attempt %d/%d)",
            dest.name, size, expected, attempt, max_attempts,
        )  # fmt: skip
    else:
        raise IncompleteDownloadError(
            f"{url}: incomplete after {max_attempts} attempts; re-run to resume from {part.name}"
        )

    if dest.suffix.lower() == ".zip" and not zipfile.is_zipfile(part):
        part.unlink()
        raise IncompleteDownloadError(f"{url}: downloaded file is not a readable zip")
    size = part.stat().st_size
    sha = _sha256(part)
    os.replace(part, dest)  # atomic on the same filesystem

    return DownloadRecord(
        url=url,
        path=dest.relative_to(raw_dir).as_posix(),
        bytes=size,
        sha256=sha,
        downloaded_at_utc=datetime.now(UTC).isoformat(timespec="seconds"),
        last_modified=last_modified,
    )


def read_manifest(manifest_path: Path) -> dict[str, dict]:
    """Return the manifest as {relative path: record}, empty if it does not exist."""
    if not manifest_path.exists():
        return {}
    return json.loads(manifest_path.read_text(encoding="utf-8"))


def record_download(manifest_path: Path, record: DownloadRecord) -> None:
    """Add or replace one record in the manifest (written atomically)."""
    manifest = read_manifest(manifest_path)
    manifest[record.path] = asdict(record)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = manifest_path.with_name(manifest_path.name + ".tmp")
    tmp.write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(tmp, manifest_path)


# --- Shared by every download_<source>.py script --------------------------------

LICENCE_OUVERTE = "Licence Ouverte / Open Licence 2.0 (Etalab)"


@dataclass(frozen=True)
class FileSource:
    """One remote file to download.

    Attributes:
        key: Unique identifier of this file (e.g. "dvf_2024").
        url: Download URL, checked on 2026-12-01.
        path: Destination relative to the raw data directory, starting with
            the source folder (e.g. "dvf/full-2024.csv.gz").
        licence: Licence the publisher states for the data.
    """

    key: str
    url: str
    path: str
    licence: str


def download_sources(
    sources: list[FileSource],
    *,
    raw_dir: Path,
    manifest_path: Path,
    session: requests.Session | None = None,
) -> list[Path]:
    """Download every source not yet on disk, record new files in the manifest.

    Args:
        sources: Files to fetch.
        raw_dir: Raw data root (`data/raw`).
        manifest_path: Provenance manifest to update.
        session: HTTP session; a retrying one is created if omitted.

    Returns:
        Local paths of all sources, in the given order.
    """
    session = session or make_session()
    paths = []
    for src in sources:
        dest = raw_dir / src.path
        record = download_file(src.url, dest, session, raw_dir=raw_dir)
        if record is not None:
            record_download(manifest_path, record)
        paths.append(dest)
    return paths


def setup_logging() -> None:
    """Log INFO and above to stderr with timestamps (used by every script's main)."""
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
