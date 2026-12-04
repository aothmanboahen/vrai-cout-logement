"""Find the latest Geo-DVF delivery on data.gouv.fr (used by refresh.yml).

download_dvf.py pins the files of one delivery (D15). Each month refresh.yml
asks the data.gouv.fr API which yearly files are published now; when their
delivery has no export Release yet, it rebuilds with these files (handed to
download_dvf through VCL_DVF_FILES) and publishes the new aggregates.

Run: `uv run python -m ingestion.dvf_release --out dvf_files.json`
"""

import argparse
import json
import os
import re
from collections.abc import Iterable
from pathlib import Path

from ingestion.fetch import make_session

API_URL = "https://www.data.gouv.fr/api/1/datasets/demandes-de-valeurs-foncieres-geolocalisees/"
BASE_URL = "https://static.data.gouv.fr/resources/demandes-de-valeurs-foncieres-geolocalisees/"

# ".../20261020-114532/full-2024.csv.gz" -> delivery 20261020, period "2024"
_FILE = re.compile(r"/(\d{8})-\d{6}/full-(\d{4})(?:-(s[12]))?\.csv\.gz$")


def delivery_files(urls: Iterable[str]) -> dict[str, str]:
    """Map each yearly national file to its path under BASE_URL.

    Args:
        urls: Resource URLs of the dataset (other files are ignored).

    Returns:
        {period: "<timestamp>/full-<period>.csv.gz"} in chronological order, the
        shape of download_dvf.PINNED_FILES; e.g. "2024": "20261020-114532/full-2024.csv.gz".
    """
    files: dict[str, str] = {}
    for url in urls:
        match = _FILE.search(url)
        if match and url.startswith(BASE_URL):
            _, year, half = match.groups()
            files[f"{year}{half or ''}"] = url.removeprefix(BASE_URL)
    return dict(sorted(files.items()))


def delivery_date(files: dict[str, str]) -> str:
    """Date of a delivery, YYYY-MM-DD: the latest upload date among its files.

    Raises:
        ValueError: No yearly file was found.
    """
    if not files:
        raise ValueError("no Geo-DVF yearly file (full-YYYY.csv.gz) in the dataset")
    day = max(path[:8] for path in files.values())
    return f"{day[:4]}-{day[4:6]}-{day[6:]}"


def fetch_urls() -> list[str]:
    """Resource URLs of the Geo-DVF dataset, from the data.gouv.fr API."""
    response = make_session().get(API_URL, timeout=60)
    response.raise_for_status()
    return [resource["url"] for resource in response.json()["resources"]]


def main() -> None:
    """Write the latest delivery's files to --out and expose its date to GitHub Actions."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True, help="JSON file for VCL_DVF_FILES")
    args = parser.parse_args()

    files = delivery_files(fetch_urls())
    day = delivery_date(files)
    args.out.write_text(json.dumps(files, indent=2) + "\n", encoding="utf-8")
    print(f"Latest Geo-DVF delivery: {day} ({', '.join(files)})")
    if output := os.environ.get("GITHUB_OUTPUT"):
        with open(output, "a", encoding="utf-8") as handle:
            handle.write(f"delivery={day}\n")


if __name__ == "__main__":
    main()
