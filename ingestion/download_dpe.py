"""Download ADEME's "DPE Logements existants (depuis juillet 2021)" into data/raw/dpe/.

ADEME no longer publishes a bulk file for this dataset (checked 2026-12-01),
so we page through the data-fair API: CSV pages of 10,000 rows, filtered on
the département, following the `Link: rel=next` cursor. Cursor paging, unlike
`page=N` offset paging, stays fast deep into a 870k-row result.

We request a fixed list of columns (`DPE_FIELDS`) instead of all 231. This is a
projection, not cleaning: the values stay exactly as ADEME serves them.

One CSV per département; a file already on disk is not pulled again.

Run: `uv run python -m ingestion.download_dpe`
"""

import csv
import io
import logging
import os
import time
from pathlib import Path

import requests

from ingestion.config import RAW_DIR, SCOPE_DEPARTEMENTS
from ingestion.fetch import make_session, setup_logging

logger = logging.getLogger(__name__)

DPE_DATASET_ID = "meg-83tjwtg8dyz4vv7h1dqe"
DPE_LINES_URL = f"https://data.ademe.fr/data-fair/api/v1/datasets/{DPE_DATASET_ID}/lines"
PAGE_SIZE = 10_000  # maximum the API accepts

# Columns needed downstream (label, consumption, surface, building, location,
# identifiers to join BDNB). Names checked against the live schema on 2026-12-01.
DPE_FIELDS: tuple[str, ...] = (
    "numero_dpe",
    "numero_dpe_remplace",
    "date_etablissement_dpe",
    "date_reception_dpe",
    "date_fin_validite_dpe",
    "date_derniere_modification_dpe",
    "modele_dpe",
    "version_dpe",
    "methode_application_dpe",
    "etiquette_dpe",
    "etiquette_ges",
    "conso_5_usages_par_m2_ep",
    "conso_5_usages_par_m2_ef",
    "conso_5_usages_ep",
    "emission_ges_5_usages_par_m2",
    "cout_total_5_usages",
    "type_batiment",
    "typologie_logement",
    "surface_habitable_logement",
    "annee_construction",
    "periode_construction",
    "nombre_niveau_immeuble",
    "numero_etage_appartement",
    "type_energie_principale_chauffage",
    "type_installation_chauffage",
    "qualite_isolation_enveloppe",
    "adresse_ban",
    "code_postal_ban",
    "code_insee_ban",
    "nom_commune_ban",
    "code_departement_ban",
    "identifiant_ban",
    "score_ban",
    "statut_geocodage",
    "coordonnee_cartographique_x_ban",
    "coordonnee_cartographique_y_ban",
    "id_rnb",
    "provenance_id_rnb",
    "numero_immatriculation_copropriete",
)


class RowCountMismatchError(RuntimeError):
    """The rows written differ from the total the API announced."""


def count_dpe(session: requests.Session, departement: str, timeout: float = 120.0) -> int:
    """Return how many DPE rows the API holds for one département."""
    params = {"size": 0, "qs": f"code_departement_ban:{departement}"}
    response = session.get(DPE_LINES_URL, params=params, timeout=timeout)
    response.raise_for_status()
    return int(response.json()["total"])


def _split_header(page_text: str) -> tuple[str, str]:
    """Split a CSV page into (header line, body). Headers never contain newlines."""
    page_text = page_text.removeprefix("﻿")  # ADEME prefixes each page with a BOM
    header, _, body = page_text.partition("\n")
    return header.rstrip("\r"), body


def _count_rows(body: str) -> int:
    """Count CSV records, correctly handling quoted fields that contain newlines."""
    return sum(1 for _ in csv.reader(io.StringIO(body)))


def get_page(
    session: requests.Session,
    url: str,
    params: dict[str, str | int] | None,
    *,
    timeout: float = 120.0,
    attempts: int = 6,
    backoff: float = 2.0,
) -> requests.Response:
    """Fetch one API page in full, retrying if the response breaks off mid-body.

    The session already retries failed connections and 5xx statuses, but not a
    body cut short after a 200 (seen on 2026-12-02 at row ~600k of Paris). A
    cursor URL always returns the same page, so asking again is safe, and the
    page is only written once its whole body has arrived.

    Args:
        session: HTTP session.
        url: Page URL (the first one, or a `rel=next` cursor URL).
        params: Query parameters for the first page; None for cursor URLs.
        timeout: Seconds to wait for the server.
        attempts: Tries before giving up.
        backoff: Seconds to wait before retry n is backoff * 2**(n-1).

    Returns:
        The response, with its text fully read and decoded as UTF-8.
    """
    for attempt in range(1, attempts + 1):
        try:
            response = session.get(url, params=params, timeout=timeout)
            response.raise_for_status()
            response.encoding = "utf-8"
            _ = response.text  # force the full body to be read now, inside the try
            return response
        except (
            requests.ConnectionError,
            requests.Timeout,
            requests.exceptions.ChunkedEncodingError,
        ) as exc:
            if attempt == attempts:
                raise
            wait = backoff * 2 ** (attempt - 1)
            logger.warning(
                "DPE page broke off (%s), retry %d in %.0fs", type(exc).__name__, attempt, wait
            )
            time.sleep(wait)
    raise AssertionError("unreachable")


def fetch_dpe_departement(
    session: requests.Session,
    departement: str,
    dest: Path,
    *,
    fields: tuple[str, ...] = DPE_FIELDS,
    page_size: int = PAGE_SIZE,
    timeout: float = 120.0,
) -> int:
    """Download all DPE rows of one département into a single CSV file.

    The file is written to `<dest>.part` and renamed at the end, so a crash
    never leaves a partial file. The row count is checked against the total
    the API announced before we started.

    Args:
        session: HTTP session (see `ingestion.fetch.make_session`).
        departement: Département code, e.g. "75".
        dest: Final CSV path.
        fields: Columns to request.
        page_size: Rows per API call.
        timeout: Seconds to wait for each response.

    Returns:
        Number of data rows written.

    Raises:
        RowCountMismatchError: Rows written differ from the announced total
            (e.g. ADEME updated the dataset mid-pull: just re-run).
    """
    expected = count_dpe(session, departement, timeout=timeout)
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")

    url: str | None = DPE_LINES_URL
    params: dict[str, str | int] | None = {
        "size": page_size,
        "format": "csv",
        "select": ",".join(fields),
        "qs": f"code_departement_ban:{departement}",
    }
    written = 0
    pages = 0
    try:
        with part.open("w", encoding="utf-8", newline="") as fh:
            while url:
                response = get_page(session, url, params, timeout=timeout)
                header, body = _split_header(response.text)
                if pages == 0:
                    fh.write(header + "\n")
                if body and not body.endswith("\n"):
                    body += "\n"
                fh.write(body)
                written += _count_rows(body)
                pages += 1
                if pages % 20 == 0:
                    logger.info("DPE %s: %d / %d rows", departement, written, expected)
                # The next URL already carries every parameter, cursor included.
                url = response.links.get("next", {}).get("url")
                params = None
    except BaseException:
        part.unlink(missing_ok=True)
        raise

    if written != expected:
        part.unlink(missing_ok=True)
        raise RowCountMismatchError(
            f"DPE {departement}: wrote {written} rows, API announced {expected}"
        )
    os.replace(part, dest)
    logger.info("DPE %s: %d rows in %d pages", departement, written, pages)
    return written


def main() -> None:
    """Pull every IDF département not yet on disk (about 345 API calls in total)."""
    setup_logging()
    session = make_session()
    for dep in SCOPE_DEPARTEMENTS:
        dest = RAW_DIR / "dpe" / f"dpe_logements_existants_{dep}.csv"
        if dest.exists():
            logger.info("skip (already downloaded): %s", dest.name)
            continue
        fetch_dpe_departement(session, dep, dest)


if __name__ == "__main__":
    main()
