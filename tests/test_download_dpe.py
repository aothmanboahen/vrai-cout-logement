"""ADEME DPE API pull: cursor paging, header/BOM handling, row-count check."""

from pathlib import Path

import pytest
import requests

from ingestion import download_dpe as ademe_dpe
from ingestion.download_dpe import RowCountMismatchError, fetch_dpe_departement

HEADER = '﻿"numero_dpe","code_insee_ban","adresse_ban"\n'


class _Response:
    def __init__(
        self, *, text: str = "", json_data: dict | None = None, next_url: str | None = None
    ):
        self.text = text
        self._json = json_data
        self.links = {"next": {"url": next_url}} if next_url else {}
        self.encoding = None

    def raise_for_status(self) -> None:
        pass

    def json(self) -> dict:
        return self._json


class _FakeSession:
    """Serves a count call, then CSV pages chained by `Link: rel=next`."""

    def __init__(self, total: int, pages: list[str]):
        self.total = total
        self.pages = pages
        self.calls: list[tuple[str, dict | None]] = []

    def get(self, url: str, params: dict | None = None, timeout: float = 0) -> _Response:
        self.calls.append((url, params))
        if params and params.get("size") == 0:
            return _Response(json_data={"total": self.total})
        index = 0 if params else int(url.rsplit("=", 1)[1])
        next_url = f"https://next?after={index + 1}" if index + 1 < len(self.pages) else None
        return _Response(text=HEADER + self.pages[index], next_url=next_url)


PAGES = [
    '"2675E1","75056","1 rue A"\n"2675E2","75056","2 rue B"\n',
    # A quoted field spanning two lines must count as ONE row.
    '"2675E3","75101","3 rue C\nbâtiment 2"\n',
]


def test_pages_are_concatenated_with_one_header(tmp_path: Path) -> None:
    dest = tmp_path / "dpe_75.csv"
    rows = fetch_dpe_departement(_FakeSession(total=3, pages=PAGES), "75", dest)

    content = dest.read_text(encoding="utf-8")
    assert rows == 3
    assert content.count("numero_dpe") == 1
    assert "﻿" not in content, "per-page BOMs must be stripped"
    assert content.startswith('"numero_dpe"')


def test_cursor_is_followed_without_resending_params(tmp_path: Path) -> None:
    session = _FakeSession(total=3, pages=PAGES)
    fetch_dpe_departement(session, "75", tmp_path / "dpe.csv")

    count_call, first_page, second_page = session.calls
    assert count_call[1]["qs"] == "code_departement_ban:75"
    assert first_page[1]["format"] == "csv"
    assert first_page[1]["select"] == ",".join(ademe_dpe.DPE_FIELDS)
    assert second_page == ("https://next?after=1", None)  # the next URL carries everything


def test_row_count_mismatch_raises_and_leaves_no_file(tmp_path: Path) -> None:
    dest = tmp_path / "dpe.csv"
    with pytest.raises(RowCountMismatchError):
        fetch_dpe_departement(_FakeSession(total=99, pages=PAGES), "75", dest)
    assert not dest.exists()
    assert not list(tmp_path.glob("*.part"))


def test_split_header_handles_crlf_and_bom() -> None:
    header, body = ademe_dpe._split_header('﻿"a","b"\r\n"1","2"\r\n')
    assert header == '"a","b"'
    assert body == '"1","2"\r\n'


def test_dpe_fields_are_unique() -> None:
    assert len(ademe_dpe.DPE_FIELDS) == len(set(ademe_dpe.DPE_FIELDS))


class _FlakySession(_FakeSession):
    """Breaks the second page once mid-body, like data.ademe.fr on 2026-12-02."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.broken_once = False

    def get(self, url: str, params: dict | None = None, timeout: float = 0) -> _Response:
        if url.endswith("after=1") and not self.broken_once:
            self.broken_once = True
            raise requests.exceptions.ChunkedEncodingError("IncompleteRead(2110 bytes read)")
        return super().get(url, params, timeout)


def test_broken_page_is_retried_not_fatal(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(ademe_dpe.time, "sleep", lambda _s: None)
    session = _FlakySession(total=3, pages=PAGES)
    rows = fetch_dpe_departement(session, "75", tmp_path / "dpe.csv")

    assert rows == 3
    assert session.broken_once
    content = (tmp_path / "dpe.csv").read_text(encoding="utf-8")
    assert content.count("2675E3") == 1  # the retried page is written exactly once


def test_page_gives_up_after_max_attempts(monkeypatch) -> None:
    monkeypatch.setattr(ademe_dpe.time, "sleep", lambda _s: None)

    class _AlwaysBroken:
        calls = 0

        def get(self, *args, **kwargs):
            _AlwaysBroken.calls += 1
            raise requests.ConnectionError("down")

    with pytest.raises(requests.ConnectionError):
        ademe_dpe.get_page(_AlwaysBroken(), "https://x", None, attempts=3)
    assert _AlwaysBroken.calls == 3
