"""The tool-calling loop of Mon conseiller logement (Phase 8).

One question:
1. The model calls tools (at most `max_tool_rounds` rounds) until it gives a
   final answer as JSON (structured output).
2. The answer is validated with Pydantic (assistant.schema).
3. "I don't know" is enforced: a comparison needs areas from the tools, a
   rules answer needs passages from explain_rules.
4. Every number must appear in a tool output of this question.
If 2 or 4 fails, the model gets one retry with the errors spelled out. If the
retry fails too, the user sees the raw tool results instead of an answer.
"""

import json
import time
from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError

from assistant.guardrails import DONT_KNOW, unsupported_numbers
from assistant.llm_client import LLMClient, Reply, Turn, Usage
from assistant.prompts import SYSTEM, user_message
from assistant.schema import AssistantAnswer, output_schema
from assistant.tools import TOOL_SPECS, AssistantData, run_tool


@dataclass
class ToolRun:
    """One tool call and its result, kept for the number check and the raw fallback."""

    name: str
    arguments: dict[str, Any]
    result: dict[str, Any]
    is_error: bool


@dataclass
class Outcome:
    """Everything about one answered question (shown in the app, scored by the eval)."""

    answer: AssistantAnswer | None
    status: str  # "answered" | "dont_know" | "raw_results" | "error"
    tool_runs: list[ToolRun] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    retried: bool = False
    usage: Usage = field(default_factory=Usage)
    requests: int = 0
    seconds: float = 0.0
    model: str = ""


def _found_nothing(runs: list[ToolRun], kind: str) -> bool:
    """True when no tool gave the material a `kind` answer needs."""
    ok = [r.result for r in runs if not r.is_error]
    if kind == "rules":
        return not any(r.get("passages") for r in ok)
    if kind == "comparison":
        return not any(r.get("options") or r.get("communes") for r in ok)
    return False


def check(answer_json: str, runs: list[ToolRun]) -> tuple[AssistantAnswer | None, list[str]]:
    """Validate a final answer against the schema, the evidence and the numbers.

    Returns:
        (answer, problems). An empty problem list means the answer can be shown.
    """
    try:
        answer = AssistantAnswer.model_validate_json(answer_json)
    except ValidationError as error:
        return None, [f"schema: {e['loc']}: {e['msg']}" for e in error.errors()]
    if answer.kind != "unknown" and _found_nothing(runs, answer.kind):
        return answer, [f"no tool result supports a {answer.kind} answer: answer kind 'unknown'"]
    missing = unsupported_numbers(answer.model_dump(), [r.result for r in runs])
    if missing:
        return answer, [f"numbers not in any tool result: {', '.join(sorted(set(missing)))}"]
    return answer, []


def dont_know(lang: str) -> AssistantAnswer:
    """The fixed "I don't know" answer."""
    return AssistantAnswer(kind="unknown", message=DONT_KNOW[lang], comparison=None, rules=None)


def ask(
    question: str,
    profile: dict[str, Any],
    lang: str,
    data: AssistantData,
    client: LLMClient,
    max_tool_rounds: int = 6,
) -> Outcome:
    """Answer one question with tools, checks and at most one retry.

    Args:
        question: The user's question.
        profile: Salary, deposit, hub, size, max commute, property type (session only).
        lang: "fr" or "en", the language of the answer and of the fixed texts.
        data: What the tools read.
        client: Any LLMClient (Anthropic in the app, scripted in tests).
        max_tool_rounds: Tool rounds allowed before the question is abandoned.
    """
    start = time.perf_counter()
    out = Outcome(answer=None, status="error", model=client.model)
    turns = [Turn("user", text=user_message(question, profile, lang))]
    schema = output_schema()
    rounds = 0
    while True:
        reply: Reply = client.respond(SYSTEM, turns, TOOL_SPECS, schema)
        out.requests += 1
        out.usage.add(reply.usage)
        turns.append(Turn("assistant", reply=reply))

        if reply.stop_reason == "refusal":
            out.problems.append("the model declined the question")
            break
        if reply.tool_calls:
            rounds += 1
            if rounds > max_tool_rounds:
                out.problems.append(f"more than {max_tool_rounds} tool rounds")
                break
            results = []
            for call in reply.tool_calls:
                result, is_error = run_tool(data, call.name, call.arguments)
                out.tool_runs.append(ToolRun(call.name, call.arguments, result, is_error))
                results.append((call.call_id, result, is_error))
            turns.append(Turn("tool_results", results=results))
            continue

        answer, problems = check(reply.text, out.tool_runs)
        if not problems:
            out.answer = answer
            out.status = "dont_know" if answer and answer.kind == "unknown" else "answered"
            break
        out.problems.extend(problems)
        if out.retried:
            out.status = "raw_results"
            break
        out.retried = True
        turns.append(
            Turn(
                "user",
                text="Your answer was rejected:\n- "
                + "\n- ".join(problems)
                + "\nAnswer again with the same schema, copying numbers exactly from the tool "
                "results, or answer with kind 'unknown'.",
            )
        )

    if out.answer is None and out.status == "error" and not out.tool_runs:
        out.answer, out.status = dont_know(lang), "dont_know"
    elif out.answer is None and out.status == "error":
        out.status = "raw_results"
    out.seconds = time.perf_counter() - start
    return out


def raw_results_markdown(runs: list[ToolRun]) -> str:
    """The tool results as they came, for when no checked answer could be produced."""
    parts = []
    for run in runs:
        parts.append(f"**{run.name}** `{json.dumps(run.arguments, ensure_ascii=False)}`")
        parts.append("```json\n" + json.dumps(run.result, ensure_ascii=False, indent=1) + "\n```")
    return "\n\n".join(parts)
