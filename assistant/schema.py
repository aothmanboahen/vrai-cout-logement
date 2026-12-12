"""What the assistant must answer: a comparison card, a rules answer, or "I don't know".

The model fills this schema through structured outputs (output_config.format);
Pydantic validates it again here, with the rules a JSON schema sent to the API
cannot express (at most 3 options, at least one citation, the kind matching the
filled part). One failed validation gets one retry; a second failure shows the
raw tool results instead (agent.py).
"""

from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, model_validator

MAX_OPTIONS = 3


class Strict(BaseModel):
    """No extra keys anywhere (additionalProperties: false, required by structured outputs)."""

    model_config = ConfigDict(extra="forbid")


class CostBreakdown(Strict):
    """10-year cost of one option, EUR, as find_options / compare_communes returned it."""

    purchase: int
    buying_costs: int
    commute_pass: int
    energy: int
    renovation_low: int
    renovation_high: int
    total_low: int
    total_high: int


class Commute(Strict):
    """Travel to the user's workplace hub, copied from the tool result."""

    hub: str
    minutes_one_way: int | None
    hours_over_horizon: int | None


class Energy(Strict):
    """Energy of the area (not of a specific home), with where it comes from."""

    fg_share_pct: float
    expected_kwh_m2_year: int
    source: str


class Risks(Strict):
    """Climate risk flags of the area, copied from the tool result (no euro figure)."""

    flood_zone: bool
    flood_high_probability: bool
    clay_shrink_swell_high: bool


class PriceRange(Strict):
    """estimate_price's calibrated 10-90% range for the user's home there, if called."""

    estimate_eur: int | None
    low_eur: int | None
    high_eur: int | None


class Option(Strict):
    """One area of the card; every number copied exactly from a tool result."""

    commune_code: str
    commune_name: str
    costs_10y_eur: CostBreakdown
    commute: Commute
    energy: Energy
    risks: Risks
    price_range: PriceRange
    note: str


class Source(Strict):
    """Where the figures come from (published tables, official pages)."""

    title: str
    url: str | None
    date: str | None


class ComparisonCard(Strict):
    """Up to 3 options side by side, what to check before buying, and sources."""

    summary: str
    options: list[Option]
    what_to_check_before_buying: list[str]
    sources: list[Source]

    @model_validator(mode="after")
    def _one_to_three_options(self) -> Self:
        if not 1 <= len(self.options) <= MAX_OPTIONS:
            raise ValueError(f"a comparison card has 1 to {MAX_OPTIONS} options")
        if not self.what_to_check_before_buying:
            raise ValueError("what_to_check_before_buying must not be empty")
        return self


class Citation(Strict):
    """One official passage the rules answer relies on, as explain_rules returned it."""

    title: str
    url: str
    source_updated: str
    fetched: str
    passage_id: str


class RulesAnswer(Strict):
    """An answer written only from explain_rules passages, each cited with its dates."""

    answer: str
    citations: list[Citation]

    @model_validator(mode="after")
    def _cited(self) -> Self:
        if not self.citations:
            raise ValueError("a rules answer cites at least one passage")
        return self


class AssistantAnswer(Strict):
    """The single object every final answer must be."""

    kind: Literal["comparison", "rules", "unknown"]
    message: str
    comparison: ComparisonCard | None
    rules: RulesAnswer | None

    @model_validator(mode="after")
    def _kind_matches(self) -> Self:
        filled = {"comparison": self.comparison, "rules": self.rules}
        for kind, part in filled.items():
            if (self.kind == kind) != (part is not None):
                raise ValueError(f"kind={self.kind!r} but {kind} is {'set' if part else 'null'}")
        return self


def output_schema() -> dict[str, Any]:
    """JSON schema of AssistantAnswer for output_config.format.

    Pydantic's schema already has additionalProperties: false (extra="forbid")
    and `$defs` references, which structured outputs accept; the count rules
    above stay client-side, since numeric and array constraints are not supported.
    """
    return AssistantAnswer.model_json_schema()
