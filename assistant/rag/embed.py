"""Embeddings for the rules passages and the questions (Voyage AI, D96).

REST call with `requests` (no SDK): POST https://api.voyageai.com/v1/embeddings,
Bearer key, `input_type` "document" for passages and "query" for questions,
`output_dimension` from config (checked in the API reference on 2026-12-12).
"""

from typing import Any

import requests

from ingestion.config import USER_AGENT

BATCH = 128  # inputs per request; the API takes up to 1,000


class EmbeddingError(RuntimeError):
    """The embeddings API answered something unusable."""


def parse_response(payload: dict[str, Any], expected: int) -> list[list[float]]:
    """Vectors in input order from the API's JSON.

    Raises:
        EmbeddingError: If the payload has no `data` list of `embedding`s or the
            count differs from the inputs (the keys found are named in the error).
    """
    items = payload.get("data")
    if not isinstance(items, list) or not all("embedding" in i for i in items):
        raise EmbeddingError(f"unexpected embeddings response keys: {sorted(payload)}")
    items = sorted(items, key=lambda i: i.get("index", 0))
    vectors = [list(map(float, i["embedding"])) for i in items]
    if len(vectors) != expected:
        raise EmbeddingError(f"{len(vectors)} vectors for {expected} inputs")
    return vectors


def embed(
    texts: list[str],
    *,
    input_type: str,
    settings: dict[str, Any],
    api_key: str,
    session: requests.Session | None = None,
) -> tuple[list[list[float]], int]:
    """Embed texts in batches.

    Args:
        texts: Passages or one question.
        input_type: "document" (passages) or "query" (questions).
        settings: The [embeddings] block of assistant/config.toml.
        api_key: Voyage AI key (Streamlit secret or VOYAGE_API_KEY).
        session: HTTP session (tests pass a fake one).

    Returns:
        (vectors, total tokens billed).
    """
    if input_type not in ("document", "query"):
        raise ValueError("input_type is 'document' or 'query'")
    http = session or requests.Session()
    vectors: list[list[float]] = []
    tokens = 0
    for start in range(0, len(texts), BATCH):
        batch = texts[start : start + BATCH]
        response = http.post(
            settings["url"],
            headers={"Authorization": f"Bearer {api_key}", "User-Agent": USER_AGENT},
            json={
                "input": batch,
                "model": settings["model"],
                "input_type": input_type,
                "output_dimension": settings["dimension"],
            },
            timeout=60,
        )
        response.raise_for_status()
        payload = response.json()
        vectors.extend(parse_response(payload, len(batch)))
        tokens += int(payload.get("usage", {}).get("total_tokens", 0))
    if any(len(v) != settings["dimension"] for v in vectors):
        raise EmbeddingError(f"vectors are not of dimension {settings['dimension']}")
    return vectors, tokens
