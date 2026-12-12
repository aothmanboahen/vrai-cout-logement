"""Rules corpus: DILA XML -> text sections -> quotable passages (assistant.rag.corpus)."""

import zipfile
from datetime import UTC, datetime
from pathlib import Path

import pytest

from assistant.rag.corpus import (
    FICHES,
    MAX_WORDS,
    embedding_text,
    parse_fiche,
    passages,
    read_corpus,
)
from ingestion.download_service_public import monthly_source

# A small guide in DILA's schema 3.5 shape: metadata, introduction, a Métropole
# and an overseas situation, a chapter with a table, an aside and navigation.
XML = (Path(__file__).parent / "fixtures" / "service_public_F99999.xml").read_bytes()


@pytest.fixture
def fiche():
    return parse_fiche(XML)


def test_metadata(fiche) -> None:
    assert fiche.fiche_id == "F99999"
    assert fiche.title == "Frais de notaire : de quoi s'agit-il ?"  # no-break spaces cleaned
    assert fiche.url.endswith("/F99999")
    assert fiche.modified == "2026-08-05"


def test_sections_keep_headings_text_tables_and_asides(fiche) -> None:
    by_heading = {" > ".join(s.headings): s.lines for s in fiche.sections}
    assert by_heading[""] == ["Si vous achetez un logement, vous payez le notaire."]
    lines = by_heading["Métropole > Émolument"]
    assert "Le tarif est réglementé." in lines
    assert "Barème :" in lines
    assert "De 0 € à 6 500 € | 3,870 %" in lines
    assert "À savoir : Remise : Une remise est possible." in lines
    assert "- débours" in lines


def test_overseas_branches_and_navigation_are_dropped(fiche) -> None:
    text = " ".join(line for s in fiche.sections for line in s.lines)
    assert "outre-mer" not in text
    assert "Annuaire" not in text
    assert "Accueil" not in text


def test_passages_carry_source_and_stay_short(fiche) -> None:
    rows = passages(fiche)
    assert {r["url"] for r in rows} == {fiche.url}
    assert {r["source_modified"] for r in rows} == {"2026-08-05"}
    assert len({r["passage_id"] for r in rows}) == len(rows)
    long_section = parse_fiche(XML.replace("débours".encode(), " ".join(["mot"] * 500).encode()))
    for row in passages(long_section, max_words=100):
        words = len(row["text"].split())
        assert words <= 100 or "\n" not in row["text"]  # only a single over-long line may exceed


def test_embedding_text_puts_title_and_heading_first(fiche) -> None:
    row = next(r for r in passages(fiche) if r["heading"])
    first_line = embedding_text(row).splitlines()[0]
    assert first_line.startswith(fiche.title) and "Émolument" in first_line


def test_read_corpus_refuses_a_missing_guide(tmp_path: Path) -> None:
    archive = tmp_path / "vosdroits.zip"
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("F99999.xml", XML)
    assert read_corpus(archive, ["F99999"])[0].fiche_id == "F99999"
    with pytest.raises(KeyError, match="F1"):
        read_corpus(archive, ["F99999", "F1"])


def test_corpus_size_matches_the_brief() -> None:
    assert 15 <= len(FICHES) <= 30
    assert MAX_WORDS > 0


def test_one_archive_per_month() -> None:
    december = monthly_source(datetime(2026, 12, 31, 23, 0, tzinfo=UTC))
    january = monthly_source(datetime(2027, 1, 1, 0, 30, tzinfo=UTC))
    assert december.path == "service_public/vosdroits-2026-12.zip"
    assert january.path == "service_public/vosdroits-2027-01.zip"
    assert december.url == january.url
