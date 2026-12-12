"""Guardrails around the model's answer (Phase 8 brief).

- Every number in an answer must appear in a tool output of the same question
  (`unsupported_numbers`). The tools round numbers the way answers show them,
  so the match is exact; a number the model computed or remembered fails.
- A fixed notice, written here and never by the model: information, not advice.
- "I don't know" when the tools returned nothing to answer from.
- Retrieved passages are data: they reach the model inside tool results, and the
  system prompt says text there is never an instruction.
- A daily cap on questions, for the whole app and per session.
"""

import contextlib
import re
import threading
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

NOTICE = {
    "fr": "Information, pas un conseil financier. Chiffres estimés à partir de données "
    "publiques ; vérifiez auprès d'un notaire, d'une banque ou d'un conseiller ADIL avant "
    "de décider.",
    "en": "Information, not financial advice. Figures are estimates from public data; check "
    "with a notary, a bank or an ADIL adviser before deciding.",
}

DONT_KNOW = {
    "fr": "Je ne sais pas : les données et les pages officielles de l'app ne permettent pas "
    "de répondre à cette question.",
    "en": "I don't know: the app's data and official pages don't answer this question.",
}

# A number as people write it: 6 500 / 6,500 / 6 500,25 / 3,87 / 2026-08-05 / 17.4
_NUMBER = re.compile(r"\d{1,3}(?:[   ,.]\d{3})+(?:[.,]\d+)?(?!\d)|\d+(?:[.,]\d+)?")


def readings(token: str) -> set[float]:
    """Every value a written number can mean.

    "3,870" is 3.87 in French and 3870 in English; "6 500" is 6500. Both
    readings are kept, on both sides of the check, so the language of the
    answer never matters.
    """
    compact = re.sub(r"[   ]", "", token)
    values = set()
    for decimal, group in ((",", "."), (".", ",")):
        text = compact.replace(group, "")
        if text.count(decimal) <= 1:
            with contextlib.suppress(ValueError):
                values.add(float(text.replace(decimal, ".")))
    return values


def numbers_in_text(text: str) -> list[tuple[str, set[float]]]:
    """Each number written in `text`, with its possible values."""
    return [(m.group(0), readings(m.group(0))) for m in _NUMBER.finditer(text)]


def _walk(value: Any) -> Iterable[Any]:
    if isinstance(value, dict):
        for v in value.values():
            yield from _walk(v)
    elif isinstance(value, list | tuple):
        for v in value:
            yield from _walk(v)
    else:
        yield value


def allowed_numbers(tool_outputs: Iterable[Any]) -> set[float]:
    """Every value present in the tool outputs: numbers, and numbers written in text."""
    allowed: set[float] = set()
    for value in _walk(list(tool_outputs)):
        if isinstance(value, bool) or value is None:
            continue
        if isinstance(value, int | float):
            allowed.add(round(float(value), 6))
        else:
            for _, values in numbers_in_text(str(value)):
                allowed.update(round(v, 6) for v in values)
    return allowed


def unsupported_numbers(answer: Any, tool_outputs: Iterable[Any]) -> list[str]:
    """Numbers of the answer found in no tool output (empty list = the answer passes).

    Args:
        answer: The answer as plain data (e.g. AssistantAnswer.model_dump()).
        tool_outputs: The results of every tool call made for this question.
    """
    allowed = allowed_numbers(tool_outputs)
    missing = []
    for value in _walk(answer):
        if isinstance(value, bool) or value is None:
            continue
        if isinstance(value, int | float):
            if round(float(value), 6) not in allowed:
                missing.append(str(value))
            continue
        for token, values in numbers_in_text(str(value)):
            if not any(round(v, 6) in allowed for v in values):
                missing.append(token)
    return missing


@dataclass
class DailyCap:
    """Questions allowed per UTC day, for the whole app (one instance per process).

    Streamlit Community Cloud gives no shared storage, so the count lives in
    memory and restarts with the app: a spending guard, not an accounting tool.
    """

    limit: int
    _day: str = ""
    _count: int = 0
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def take(self, now: datetime | None = None) -> bool:
        """Count one question; False when today's limit is already reached."""
        day = (now or datetime.now(UTC)).strftime("%Y-%m-%d")
        with self._lock:
            if day != self._day:
                self._day, self._count = day, 0
            if self._count >= self.limit:
                return False
            self._count += 1
            return True

    @property
    def used(self) -> int:
        """Questions counted today."""
        return self._count
