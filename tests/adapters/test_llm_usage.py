"""Cost of an LLM answer. When the price is not certain there is no cost, never a wrong one."""

from decimal import Decimal

import pytest
from anthropic.types import Message, Usage

from claims_assistant.adapters.llm_usage import LlmUsage, cost_usd, usage_of

HAIKU = "claude-haiku-5-5"


def message(*, model: str = HAIKU, stop_reason: str = "end_turn", **usage: object) -> Message:
    return Message.model_validate(
        {
            "id": "msg_1",
            "type": "message",
            "role": "assistant",
            "model": model,
            "content": [],
            "stop_reason": stop_reason,
            "stop_sequence": None,
            "usage": {"input_tokens": 1_000, "output_tokens": 200} | usage,
        }
    )


@pytest.mark.parametrize(
    ("input_tokens", "output_tokens", "cost"),
    [
        (1_000_000, 0, "0.50"),  # over 100,000 tokens the whole prompt pays the higher price
        (100_001, 1_000_000, "2.5500005"),
        (100_000, 1_000_000, "0.51"),
        (1_000, 200, "0.0002"),
        (0, 0, "0"),
    ],
)
def test_haiku_has_a_higher_price_for_prompts_over_100_000_tokens(
    input_tokens: int, output_tokens: int, cost: str
) -> None:
    assert cost_usd(HAIKU, input_tokens, output_tokens) == Decimal(cost)


@pytest.mark.parametrize(
    ("input_tokens", "output_tokens", "cost"),
    [(1_000, 200, "0.004"), (100_001, 0, "0.200002"), (1_000_000, 1_000_000, "12")],
)
def test_sonnet_has_one_price_for_any_length(
    input_tokens: int, output_tokens: int, cost: str
) -> None:
    assert cost_usd("claude-sonnet-5-6", input_tokens, output_tokens) == Decimal(cost)


@pytest.mark.parametrize("model", ["claude-haiku-9", "claude-haiku-5-5-20261007", ""])
def test_an_unknown_model_has_no_cost(model: str) -> None:
    assert cost_usd(model, 1_000, 200) is None


def test_reads_tokens_and_cost_from_the_answer() -> None:
    assert usage_of(message()) == LlmUsage(
        model=HAIKU, input_tokens=1_000, output_tokens=200, cost_usd=Decimal("0.0002")
    )


def test_the_price_is_that_of_the_model_that_answered() -> None:
    usage = usage_of(message(model="claude-other"))

    assert (usage.model, usage.input_tokens, usage.cost_usd) == ("claude-other", 1_000, None)


@pytest.mark.parametrize(
    "different_price",
    [
        {"cache_read_input_tokens": 10},
        {"cache_creation_input_tokens": 10},
        {"inference_geo": "us"},
        {"service_tier": "priority"},
        {"speed": "fast"},
        {"stop_reason": "refusal"},  # some refusals are not billed, and no field says which
    ],
    ids=lambda case: next(iter(case)),
)
def test_no_cost_when_other_prices_apply(different_price: dict[str, str]) -> None:
    usage = usage_of(message(**different_price))

    assert usage.cost_usd is None
    assert (usage.input_tokens, usage.output_tokens) == (1_000, 200)


def test_fields_that_mean_the_normal_price_keep_the_cost() -> None:
    normal = message(
        cache_read_input_tokens=0,
        cache_creation_input_tokens=0,
        inference_geo="global",
        service_tier="standard",
        speed="standard",
    )

    assert usage_of(normal).cost_usd == Decimal("0.0002")


def test_two_answers_add_up() -> None:
    usage = usage_of(message())

    assert usage.plus(usage) == LlmUsage(
        model=HAIKU, input_tokens=2_000, output_tokens=400, cost_usd=Decimal("0.0004")
    )


def test_one_unknown_cost_makes_the_total_unknown() -> None:
    known = usage_of(message())
    unknown = usage_of(message(stop_reason="refusal"))

    for total in (known.plus(unknown), unknown.plus(known)):
        assert total.cost_usd is None
        assert total.input_tokens == 2_000


def test_the_cost_can_be_dropped_without_losing_the_tokens() -> None:
    assert usage_of(message()).without_cost() == LlmUsage(
        model=HAIKU, input_tokens=1_000, output_tokens=200, cost_usd=None
    )


def test_the_sdk_still_has_the_fields_that_change_the_price() -> None:
    """If the SDK renames one, the checks above would stop working without an error."""
    assert Usage.model_fields.keys() >= {
        "cache_creation_input_tokens",
        "cache_read_input_tokens",
        "inference_geo",
        "service_tier",
        "speed",
    }
