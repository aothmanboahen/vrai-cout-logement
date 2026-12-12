"""Model-agnostic LLM client (Phase 8, D97): provider and model come from config.toml.

The agent (agent.py) only sees this neutral interface: it sends a system
prompt, the conversation, the tool definitions and the answer's JSON schema,
and gets back either tool calls or a final text, with token usage. Each
provider adapter translates to its own API. A provider's assistant turn is kept
as `raw` and replayed unchanged on the next request: some models require their
own blocks (thinking, refusal-fallback markers) to come back exactly as sent.

Adapters:
- AnthropicClient: Claude Messages API through the official SDK.
- ScriptedClient: replays fixed replies; offline tests and dry runs, no network.
"""

import json
import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

CONFIG_PATH = Path(__file__).with_name("config.toml")


def load_config(path: Path = CONFIG_PATH) -> dict[str, Any]:
    """The assistant's settings (model, embeddings, limits)."""
    return tomllib.loads(path.read_text(encoding="utf-8"))


SECRETS_PATH = Path(__file__).resolve().parents[1] / ".streamlit" / "secrets.toml"


def api_key(name: str, secrets_path: Path = SECRETS_PATH) -> str | None:
    """An API key from the environment, else from the git-ignored .streamlit/secrets.toml.

    The command-line tools (corpus build, evaluation) read the same file as the
    app, so a key is written in one place and never in code or chat.
    """
    value = os.environ.get(name)
    if value:
        return value
    if secrets_path.exists():
        found = tomllib.loads(secrets_path.read_text(encoding="utf-8")).get(name)
        return str(found) if found else None
    return None


@dataclass(frozen=True)
class ToolCall:
    """One tool call the model asked for."""

    call_id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class Usage:
    """Tokens of one or more requests."""

    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0

    def add(self, other: "Usage") -> None:
        """Accumulate another request's usage into this one."""
        self.input_tokens += other.input_tokens
        self.output_tokens += other.output_tokens
        self.cache_read_tokens += other.cache_read_tokens
        self.cache_write_tokens += other.cache_write_tokens

    def cost_usd(self, prices: dict[str, float] | None) -> float | None:
        """List-price cost; None when the model's prices are not in config.

        A cache read without a listed price is charged at the input price
        (overstates, never invents a price); cache writes cost 1.25x input.
        """
        if not prices:
            return None
        cache_read = prices.get("cache_read", prices["input"])
        return (
            self.input_tokens * prices["input"]
            + self.output_tokens * prices["output"]
            + self.cache_read_tokens * cache_read
            + self.cache_write_tokens * prices["input"] * 1.25
        ) / 1_000_000


@dataclass
class Reply:
    """What the model answered to one request."""

    text: str
    tool_calls: list[ToolCall]
    stop_reason: str
    usage: Usage
    raw: Any = None  # provider-native assistant content, replayed as is
    served_by: str = ""


@dataclass
class Turn:
    """One conversation entry: user text, an assistant reply, or tool results."""

    role: str  # "user" | "assistant" | "tool_results"
    text: str = ""
    reply: Reply | None = None
    results: list[tuple[str, dict[str, Any], bool]] = field(default_factory=list)


class LLMClient(Protocol):
    """What the agent needs from any provider."""

    model: str

    def respond(
        self,
        system: str,
        turns: list[Turn],
        tools: list[dict[str, Any]],
        output_schema: dict[str, Any],
    ) -> Reply:
        """One request: tool calls to run, or the final answer as JSON text."""
        ...


class AnthropicClient:
    """Claude through the official `anthropic` SDK.

    - Tools are sent with strict: true, so arguments always match their schema.
    - The final answer uses structured outputs (output_config.format).
    - Effort is set explicitly; thinking stays adaptive (the model's default).
    - Refusals are retried server-side on Anthropic's recommended model
      (fallbacks: "default"), unless the config turns it off.
    - The stable prefix (tools, system) is cached across the turns of a question.
    """

    FALLBACK_BETA = "server-side-fallback-2026-07-01"

    def __init__(self, settings: dict[str, Any], api_key: str | None = None) -> None:
        """Build the client; with no api_key the SDK reads its usual credentials."""
        import anthropic

        self.model: str = settings["model"]
        self.settings = settings
        self._client = anthropic.Anthropic(api_key=api_key) if api_key else anthropic.Anthropic()

    def _messages(self, turns: list[Turn]) -> list[dict[str, Any]]:
        messages: list[dict[str, Any]] = []
        for turn in turns:
            if turn.role == "user":
                messages.append({"role": "user", "content": turn.text})
            elif turn.role == "assistant" and turn.reply is not None:
                messages.append({"role": "assistant", "content": turn.reply.raw})
            elif turn.role == "tool_results":
                messages.append(
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "tool_result",
                                "tool_use_id": call_id,
                                "content": json.dumps(result, ensure_ascii=False),
                                "is_error": is_error,
                            }
                            for call_id, result, is_error in turn.results
                        ],
                    }
                )
        return messages

    def respond(
        self,
        system: str,
        turns: list[Turn],
        tools: list[dict[str, Any]],
        output_schema: dict[str, Any],
    ) -> Reply:
        """One Messages API request (non-streaming: answers stay well under the timeout)."""
        request: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self.settings["max_tokens"],
            "system": system,
            "messages": self._messages(turns),
            "tools": [{**spec, "strict": True} for spec in tools],
            "output_config": {
                "effort": self.settings["effort"],
                "format": {"type": "json_schema", "schema": output_schema},
            },
            "cache_control": {"type": "ephemeral"},
        }
        if self.settings.get("server_side_fallback"):
            response = self._client.beta.messages.create(
                **request, betas=[self.FALLBACK_BETA], fallbacks="default"
            )
        else:
            response = self._client.messages.create(**request)

        calls, texts = [], []
        for block in response.content:
            if block.type == "tool_use":
                calls.append(ToolCall(block.id, block.name, dict(block.input)))
            elif block.type == "text":
                texts.append(block.text)
        u = response.usage
        return Reply(
            text="".join(texts),
            tool_calls=calls,
            stop_reason=response.stop_reason or "",
            usage=Usage(
                input_tokens=u.input_tokens or 0,
                output_tokens=u.output_tokens or 0,
                cache_read_tokens=getattr(u, "cache_read_input_tokens", 0) or 0,
                cache_write_tokens=getattr(u, "cache_creation_input_tokens", 0) or 0,
            ),
            raw=response.content,
            served_by=response.model,
        )


class ScriptedClient:
    """Replays prepared replies in order (tests, offline demos). Records what it was sent."""

    def __init__(self, replies: list[Reply], model: str = "scripted") -> None:
        """Queue the replies to return."""
        self.model = model
        self._replies = list(replies)
        self.requests: list[list[Turn]] = []

    def respond(
        self,
        system: str,
        turns: list[Turn],
        tools: list[dict[str, Any]],
        output_schema: dict[str, Any],
    ) -> Reply:
        """Return the next prepared reply."""
        self.requests.append(list(turns))
        if not self._replies:
            raise RuntimeError("ScriptedClient ran out of replies")
        return self._replies.pop(0)


def make_client(settings: dict[str, Any], api_key: str | None = None) -> LLMClient:
    """The client for the configured provider.

    Raises:
        ValueError: For a provider without an adapter.
    """
    provider = settings["provider"]
    if provider == "anthropic":
        return AnthropicClient(settings, api_key)
    raise ValueError(f"no adapter for LLM provider {provider!r}")
