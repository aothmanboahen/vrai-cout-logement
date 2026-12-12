"""The tool loop with a scripted model: answers, retry, raw fallback, I don't know."""

import json

import pytest

from assistant.agent import ask, raw_results_markdown
from assistant.llm_client import Reply, ScriptedClient, ToolCall, Usage
from assistant.tools import run_tool
from tests.test_assistant_tools import PROFILE, toy_data


@pytest.fixture(scope="module")
def data():
    return toy_data()


def _call(*calls: tuple[str, dict]) -> Reply:
    return Reply(
        text="",
        tool_calls=[ToolCall(f"call_{i}", name, args) for i, (name, args) in enumerate(calls)],
        stop_reason="tool_use",
        usage=Usage(input_tokens=1000, output_tokens=50),
    )


def _final(answer: dict) -> Reply:
    return Reply(json.dumps(answer, ensure_ascii=False), [], "end_turn", Usage(1200, 400))


def _card(option: dict, total_low: int | None = None) -> dict:
    costs = dict(option["costs_10y_eur"])
    if total_low is not None:
        costs["total_low"] = total_low
    return {
        "kind": "comparison",
        "message": f"{option['commune_name']} est l'option la moins chère.",
        "comparison": {
            "summary": "Trois options au vrai coût sur 10 ans.",
            "options": [
                {
                    "commune_code": option["commune_code"],
                    "commune_name": option["commune_name"],
                    "costs_10y_eur": costs,
                    "commute": {
                        "hub": "chatelet",
                        "minutes_one_way": option["commute"]["minutes_one_way"],
                        "hours_over_horizon": option["commute"]["hours_over_horizon"],
                    },
                    "energy": {
                        "fg_share_pct": option["energy"]["fg_share_pct"],
                        "expected_kwh_m2_year": option["energy"]["expected_kwh_m2_year"],
                        "source": option["energy"]["source"],
                    },
                    "risks": option["risks"],
                    "price_range": {"estimate_eur": None, "low_eur": None, "high_eur": None},
                    "note": "Prix de la commune.",
                }
            ],
            "what_to_check_before_buying": ["L'état des risques (diagnostic obligatoire)."],
            "sources": [{"title": "Tables publiées", "url": None, "date": None}],
        },
        "rules": None,
    }


def test_a_checked_comparison_is_answered(data) -> None:
    options, _ = run_tool(data, "find_options", PROFILE)
    client = ScriptedClient(
        [_call(("find_options", PROFILE)), _final(_card(options["options"][0]))]
    )
    out = ask("Où acheter ?", PROFILE, "fr", data, client)
    assert out.status == "answered" and not out.retried
    assert out.answer.comparison.options[0].commune_code == options["options"][0]["commune_code"]
    assert out.requests == 2 and out.usage.input_tokens == 2200
    # the tool result went back to the model
    assert client.requests[1][-1].role == "tool_results"


def test_a_computed_number_gets_one_retry(data) -> None:
    options, _ = run_tool(data, "find_options", PROFILE)
    first = options["options"][0]
    client = ScriptedClient(
        [
            _call(("find_options", PROFILE)),
            _final(_card(first, total_low=first["costs_10y_eur"]["total_low"] + 1)),
            _final(_card(first)),
        ]
    )
    out = ask("Où acheter ?", PROFILE, "fr", data, client)
    assert out.status == "answered" and out.retried
    assert "numbers not in any tool result" in out.problems[0]
    assert "rejected" in client.requests[2][-1].text


def test_two_failures_show_the_raw_tool_results(data) -> None:
    options, _ = run_tool(data, "find_options", PROFILE)
    bad = _final(_card(options["options"][0], total_low=1))
    client = ScriptedClient([_call(("find_options", PROFILE)), bad, bad])
    out = ask("Où acheter ?", PROFILE, "fr", data, client)
    assert out.status == "raw_results" and out.answer is None
    assert "find_options" in raw_results_markdown(out.tool_runs)


def test_a_rules_answer_without_passages_becomes_i_dont_know(data) -> None:
    invented = {
        "kind": "rules",
        "message": "Oui.",
        "comparison": None,
        "rules": {
            "answer": "La météo n'a pas d'effet.",
            "citations": [
                {"title": "x", "url": "https://x", "source_updated": "d", "fetched": "d",
                 "passage_id": "p"}
            ],
        },
    }  # fmt: skip
    unknown = {"kind": "unknown", "message": "Je ne sais pas.", "comparison": None, "rules": None}
    client = ScriptedClient(
        [_call(("explain_rules", {"question": "météo"})), _final(invented), _final(unknown)]
    )
    out = ask("La météo change-t-elle le prix ?", PROFILE, "fr", data, client)
    assert out.status == "dont_know" and out.retried
    assert "no tool result supports" in out.problems[0]


def test_invalid_json_is_retried_then_accepted(data) -> None:
    unknown = {"kind": "unknown", "message": "Je ne sais pas.", "comparison": None, "rules": None}
    client = ScriptedClient([Reply("{not json", [], "end_turn", Usage()), _final(unknown)])
    out = ask("Bonjour", PROFILE, "fr", data, client)
    assert out.status == "dont_know" and out.problems[0].startswith("schema")


def test_too_many_tool_rounds_stop(data) -> None:
    loop = [_call(("find_options", PROFILE)) for _ in range(3)]
    out = ask("?", PROFILE, "fr", data, ScriptedClient(loop), max_tool_rounds=2)
    assert out.status == "raw_results"
    assert "more than 2 tool rounds" in out.problems[-1]


def test_a_refusal_with_no_tools_is_i_dont_know(data) -> None:
    out = ask("?", PROFILE, "en", data, ScriptedClient([Reply("", [], "refusal", Usage())]))
    assert out.status == "dont_know" and out.answer.message.startswith("I don't know")
