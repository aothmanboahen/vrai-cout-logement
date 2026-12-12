"""Official rules corpus for `explain_rules`: 28 service-public.gouv.fr guides, as passages.

D95: only service-public.gouv.fr, under Licence Ouverte. Each guide comes from
DILA's open-data XML (ingestion.download_service_public), is turned into plain
text section by section, and cut into passages small enough to quote. Every
passage keeps its guide's URL, the date DILA last modified the guide and the
date we downloaded it, so an answer can cite "source, updated on, fetched on".

Overseas-only branches (Drom, Mayotte...) are dropped: the app covers
Île-de-France, and quoting overseas rules would mislead.
"""

import re
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree import ElementTree as ET

# The guides of the corpus, chosen on 2026-12-12 from the 2,996 guides of the
# archive: what a buyer of an existing home in Île-de-France meets.
FICHES: dict[str, str] = {
    # buying
    "F2753": "offre d'achat",
    "F2965": "promesse de vente ou compromis",
    "F188": "condition suspensive de prêt",
    "F2962": "acte de vente d'un logement existant",
    "F17701": "frais de notaire",
    "F37190": "achat d'un logement en copropriété",
    "F32061": "annonce de vente immobilière",
    # diagnostics and risks
    "F10798": "diagnostics à fournir à la vente",
    "F16096": "DPE",
    "F37110": "audit énergétique des passoires thermiques",
    "F12239": "état des risques",
    "F39682": "aide retrait-gonflement des argiles",
    # loans
    "F16123": "obtenir un crédit immobilier",
    "F10871": "prêt à taux zéro (PTZ)",
    "F1269": "PTZ, PAS, prêt conventionné et résidence principale",
    "F22158": "prêt d'accession sociale (PAS)",
    "F1671": "assurance emprunteur",
    "F20520": "convention Aeras",
    "F34997": "caution bancaire",
    "F1673": "vente quand le crédit est refusé",
    "F1669": "remboursement anticipé",
    # renovation
    "F35083": "MaPrimeRénov'",
    "F19905": "éco-PTZ",
    "F36448": "cumul éco-PTZ et MaPrimeRénov'",
    "F33682": "travaux d'isolation obligatoires",
    # running costs
    "F2590": "charges de copropriété",
    "F36760": "plan pluriannuel de travaux",
    "F59": "taxe foncière",
}

# Branches about overseas territories only (matched on a Situation or Cas title)
OVERSEAS = re.compile(r"(?i)outre-mer|drom|dom\b|mayotte|guadeloupe|martinique|guyane|réunion")

# Navigation, links and contact blocks: not rules, never quoted
SKIP = {
    "FilDAriane",
    "Theme",
    "SousThemePere",
    "DossierPere",
    "Audience",
    "Canal",
    "SurTitre",
    "OuSAdresser",
    "Reference",
    "ServiceEnLigne",
    "PourEnSavoirPlus",
    "VoirAussi",
    "QuiPeutMAider",
    "Source",
    "RessourceWeb",
    "PivotLocal",
    "QuestionReponse",
    "CommentFaireSi",
    "Definition",
    "Abreviation",
    "Actualite",
    "InformationComplementaire",
}

# Asides kept with a short label, as the site shows them
LABELS = {
    "ASavoir": "À savoir",
    "ANoter": "À noter",
    "Attention": "Attention",
    "Exemple": "Exemple",
    "Complement": "Complément",
    "Avertissement": "Avertissement",
}

MAX_WORDS = 320  # a passage stays quotable and focused


@dataclass
class Section:
    """Text of one leaf section of a guide, with the headings above it."""

    headings: list[str]
    lines: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Fiche:
    """One parsed guide."""

    fiche_id: str
    title: str
    url: str
    modified: str  # YYYY-MM-DD, DILA's last modification
    sections: list[Section]


def clean(text: str) -> str:
    """Collapse whitespace (including the narrow no-break spaces DILA uses)."""
    return re.sub(r"\s+", " ", text.replace(" ", " ").replace("\xa0", " ")).strip()


def _text(el: ET.Element) -> str:
    return clean("".join(el.itertext()))


def _title(el: ET.Element) -> str:
    t = el.find("Titre")
    return _text(t) if t is not None else ""


def _table(el: ET.Element) -> list[str]:
    lines = []
    caption = el.find("TitreRiche")
    if caption is not None:
        lines.append(_text(caption) + " :")
    for row in el.iter("Rangée"):
        cells = [_text(c) for c in row.findall("Cellule")]
        lines.append(" | ".join(cells))
    return lines


def _walk(el: ET.Element, headings: list[str], out: list[Section]) -> None:
    """Append the text under `el` to `out`, opening a new section at each heading."""
    tag = el.tag
    if tag in SKIP:
        return
    if tag in ("Situation", "Cas", "Chapitre", "SousChapitre"):
        title = _title(el)
        if tag in ("Situation", "Cas") and OVERSEAS.search(title):
            return
        heads = headings + [title] if title else headings
        out.append(Section(heads))
        for child in el:
            if child.tag not in ("Titre", "TitreRiche"):
                _walk(child, heads, out)
        out.append(Section(headings))  # text after the block belongs to the parent
        return
    if tag == "Paragraphe":
        text = _text(el)
        if text:
            out[-1].lines.append(text)
        return
    if tag == "Item":
        text = _text(el)
        if text:
            out[-1].lines.append(f"- {text}")
        return
    if tag == "Tableau":
        out[-1].lines.extend(_table(el))
        return
    if tag in LABELS:
        title = _title(el)
        start = len(out[-1].lines)
        for child in el:
            if child.tag not in ("Titre", "TitreRiche"):
                _walk(child, headings, out)
        prefix = f"{LABELS[tag]} : {title + ' : ' if title else ''}"
        if len(out[-1].lines) > start:
            out[-1].lines[start] = prefix + out[-1].lines[start]
        return
    for child in el:
        _walk(child, headings, out)


def parse_fiche(xml: bytes) -> Fiche:
    """Parse one guide's XML (DILA schema 3.5) into text sections.

    Args:
        xml: Raw bytes of e.g. F17701.xml.

    Returns:
        The guide with its metadata and non-empty sections.
    """
    root = ET.fromstring(xml)
    dc = "{http://purl.org/dc/elements/1.1/}"
    date = root.findtext(f"{dc}date", "")
    match = re.search(r"\d{4}-\d{2}-\d{2}", date)
    sections = [Section([])]
    for part in ("Introduction", "Texte", "ListeSituations", "BlocCas"):
        for el in root.findall(part):
            _walk(el, [], sections)
    return Fiche(
        fiche_id=root.get("ID", ""),
        title=clean(root.findtext(f"{dc}title", "")),
        url=root.get("spUrl", ""),
        modified=match.group(0) if match else "",
        sections=[s for s in sections if s.lines],
    )


def _split(lines: list[str], max_words: int) -> Iterator[list[str]]:
    """Group lines into runs of at most `max_words` words (a longer line stays whole)."""
    run, words = [], 0
    for line in lines:
        n = len(line.split())
        if run and words + n > max_words:
            yield run
            run, words = [], 0
        run.append(line)
        words += n
    if run:
        yield run


def passages(fiche: Fiche, max_words: int = MAX_WORDS) -> list[dict[str, str]]:
    """Cut a guide into quotable passages.

    Each passage is one section (or a part of a long one). `heading` gives its
    place in the guide; the text that gets embedded is title + heading + text,
    so a passage about "Métropole > Achat" is found by a question about buying.

    Returns:
        Rows with passage_id, fiche_id, title, url, source_modified, heading, text.
    """
    rows = []
    for s_i, section in enumerate(fiche.sections):
        for p_i, run in enumerate(_split(section.lines, max_words)):
            rows.append(
                {
                    "passage_id": f"{fiche.fiche_id}-{s_i:02d}-{p_i}",
                    "fiche_id": fiche.fiche_id,
                    "title": fiche.title,
                    "url": fiche.url,
                    "source_modified": fiche.modified,
                    "heading": " > ".join(h for h in section.headings if h),
                    "text": "\n".join(run),
                }
            )
    return rows


def read_corpus(archive: Path, fiche_ids: list[str] | None = None) -> list[Fiche]:
    """Parse the chosen guides from a monthly archive.

    Raises:
        KeyError: If a chosen guide is missing from the archive (renamed or withdrawn):
            the corpus list must then be reviewed, not silently shortened.
    """
    ids = fiche_ids or list(FICHES)
    with zipfile.ZipFile(archive) as z:
        names = set(z.namelist())
        missing = [i for i in ids if f"{i}.xml" not in names]
        if missing:
            raise KeyError(f"guides missing from {archive.name}: {missing}")
        return [parse_fiche(z.read(f"{i}.xml")) for i in ids]


def embedding_text(row: dict[str, str]) -> str:
    """What gets embedded for a passage: guide title, place in the guide, then the text."""
    head = f"{row['title']} — {row['heading']}" if row["heading"] else row["title"]
    return f"{head}\n{row['text']}"
