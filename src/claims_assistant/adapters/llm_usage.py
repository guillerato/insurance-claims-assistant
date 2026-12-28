"""Tokens and cost of the LLM calls (ADR-0007). The prices of every model are here and only here.

A price that is not certain gives no cost, never a wrong one: the tokens are recorded anyway.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Annotated

from anthropic.types import Message
from pydantic import Field

from claims_assistant.domain.base import DomainModel

_MILLION = 1_000_000


@dataclass(frozen=True)
class TokenPrices:
    """US dollars per million tokens."""

    input: Decimal
    output: Decimal


@dataclass(frozen=True)
class ModelPrices:
    """`long_prompt` replaces `standard` for the whole request when its input is over the limit."""

    standard: TokenPrices
    long_prompt: TokenPrices | None = None
    long_prompt_over: int = 0


# https://platform.claude.com/docs/en/about-claude/pricing, read on 2026-12-28. The keys are the
# model names that the API answers with.
PRICES: Mapping[str, ModelPrices] = {
    "claude-haiku-5-5": ModelPrices(
        standard=TokenPrices(input=Decimal("0.10"), output=Decimal("0.50")),
        long_prompt=TokenPrices(input=Decimal("0.50"), output=Decimal("2.50")),
        long_prompt_over=100_000,
    ),
    "claude-sonnet-5-6": ModelPrices(
        standard=TokenPrices(input=Decimal("2"), output=Decimal("10")),
    ),
}


class LlmUsage(DomainModel):
    """What one or more answers used. `cost_usd` is `None` when the price is not certain.

    It covers the answers received. If one came without its usage, the cost is not certain. An
    attempt that timed out may be billed too, but nothing came back, so it is not counted.
    """

    model: str
    input_tokens: Annotated[int, Field(ge=0)]
    output_tokens: Annotated[int, Field(ge=0)]
    cost_usd: Annotated[Decimal, Field(ge=0)] | None

    def plus(self, other: LlmUsage) -> LlmUsage:
        """Add another answer of the same model. If either cost is unknown, so is the total."""
        known = self.cost_usd is not None and other.cost_usd is not None
        return LlmUsage(
            model=self.model,
            input_tokens=self.input_tokens + other.input_tokens,
            output_tokens=self.output_tokens + other.output_tokens,
            cost_usd=(self.cost_usd or Decimal(0)) + (other.cost_usd or Decimal(0))
            if known
            else None,
        )

    def without_cost(self) -> LlmUsage:
        """Keep the tokens and drop the cost, when something else may have been billed."""
        return self.model_copy(update={"cost_usd": None})


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> Decimal | None:
    """Return the cost at the normal prices, or `None` if the model is not in `PRICES`."""
    model_prices = PRICES.get(model)
    if model_prices is None:
        return None
    prices = model_prices.standard
    if model_prices.long_prompt is not None and input_tokens > model_prices.long_prompt_over:
        prices = model_prices.long_prompt
    return (input_tokens * prices.input + output_tokens * prices.output) / _MILLION


def usage_of(message: Message) -> LlmUsage:
    """Read the usage of an answer, priced by the model that gave it."""
    usage = message.usage
    # Tuples, not sets: the SDK does not validate these fields, and a list in a set lookup raises.
    normal_price = (
        not usage.cache_read_input_tokens
        and not usage.cache_creation_input_tokens
        and usage.inference_geo in (None, "global")
        and usage.service_tier in (None, "standard")
        and usage.speed in (None, "standard")
        # Some refusals are not billed, and the answer does not say which.
        and message.stop_reason != "refusal"
    )
    return LlmUsage(
        model=message.model,
        input_tokens=usage.input_tokens,
        output_tokens=usage.output_tokens,
        cost_usd=cost_usd(message.model, usage.input_tokens, usage.output_tokens)
        if normal_price
        else None,
    )
