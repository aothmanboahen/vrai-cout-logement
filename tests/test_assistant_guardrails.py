"""Guardrails: the number check, the answer schema and the daily cap."""

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from assistant.guardrails import DailyCap, readings, unsupported_numbers
from assistant.schema import AssistantAnswer, output_schema

TOOL = {
    "budget_eur": 210400,
    "options": [{"commune_name": "Grigny", "total_low": 94500, "fg_share_pct": 17.4}],
    "passages": [{"text": "De 0 € à 6 500 € : 3,870 %", "source_updated": "2026-08-05"}],
}


@pytest.mark.parametrize(
    ("token", "value"),
    [("6 500", 6500.0), ("6 500", 6500.0), ("94,500", 94500.0), ("17,4", 17.4),
     ("3,870", 3.87), ("3,870", 3870.0), ("2026", 2026.0)],
)  # fmt: skip
def test_readings_cover_french_and_english(token: str, value: float) -> None:
    assert value in readings(token)


def test_numbers_from_tools_pass_in_either_language() -> None:
    fr = "Grigny : 94 500 €, 17,4 % de F/G ; budget 210 400 € ; émoluments 3,870 % (2026-08-05)"
    en = "Grigny: €94,500, 17.4% F/G; budget €210,400"
    assert unsupported_numbers(fr, [TOOL]) == []
    assert unsupported_numbers(en, [TOOL]) == []
    assert unsupported_numbers({"total_low": 94500, "share": 17.4}, [TOOL]) == []


def test_invented_or_computed_numbers_fail() -> None:
    assert unsupported_numbers("Grigny coûte 95 000 €", [TOOL]) == ["95 000"]
    # a difference the model computed itself is not in any tool output
    assert unsupported_numbers("soit 115 900 € de moins", [TOOL]) == ["115 900"]
    assert unsupported_numbers({"total": 94501}, [TOOL]) == ["94501"]
    assert unsupported_numbers("rien", []) == []


def _answer(**overrides):
    base = {"kind": "unknown", "message": "Je ne sais pas.", "comparison": None, "rules": None}
    return {**base, **overrides}


def test_schema_kind_must_match_the_filled_part() -> None:
    AssistantAnswer.model_validate(_answer())
    with pytest.raises(ValidationError):
        AssistantAnswer.model_validate(_answer(kind="rules"))  # rules missing
    with pytest.raises(ValidationError):
        AssistantAnswer.model_validate(_answer(extra="field"))  # no extra keys


def test_rules_answer_needs_a_citation() -> None:
    with pytest.raises(ValidationError, match="cites at least one"):
        AssistantAnswer.model_validate(
            _answer(kind="rules", rules={"answer": "Oui.", "citations": []})
        )


def test_schema_is_closed_and_fully_required() -> None:
    schema = output_schema()
    for name, part in schema["$defs"].items():
        assert part["additionalProperties"] is False, name
        assert set(part["required"]) == set(part["properties"]), name


def test_daily_cap_resets_each_utc_day() -> None:
    cap = DailyCap(limit=2)
    day1 = datetime(2026, 12, 12, 23, 0, tzinfo=UTC)
    assert cap.take(day1) and cap.take(day1)
    assert not cap.take(day1)
    assert cap.take(datetime(2026, 12, 13, 0, 1, tzinfo=UTC))
    assert cap.used == 1


def test_api_key_from_env_then_secrets_file(tmp_path, monkeypatch) -> None:
    from assistant.llm_client import api_key

    secrets = tmp_path / "secrets.toml"
    secrets.write_text('VOYAGE_API_KEY = "from-file"', encoding="utf-8")
    monkeypatch.delenv("VOYAGE_API_KEY", raising=False)
    assert api_key("VOYAGE_API_KEY", secrets) == "from-file"
    monkeypatch.setenv("VOYAGE_API_KEY", "from-env")
    assert api_key("VOYAGE_API_KEY", secrets) == "from-env"
    assert api_key("MISSING_KEY", tmp_path / "none.toml") is None
