"""What the checks that call a paid LLM share: the highest cost first, and nothing without `--yes`.

They are run by hand and never in CI.
"""

import asyncio
import json
import os
import statistics
import sys
from collections.abc import Callable, Coroutine, Iterable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal

from anthropic.types.message_create_params import MessageCreateParamsNonStreaming

from claims_assistant.adapters.anthropic_answers import ANSWERS
from claims_assistant.adapters.llm_usage import LlmUsage, cost_usd
from claims_assistant.config import Settings


@dataclass
class Totals:
    """What the run used."""

    seconds: list[float] = field(default_factory=list)
    usages: list[LlmUsage] = field(default_factory=list)
    without_usage: int = 0

    def add(self, seconds: float, usage: LlmUsage | None) -> None:
        self.seconds.append(seconds)
        if usage is None:
            self.without_usage += 1
        else:
            self.usages.append(usage)

    def report(self) -> str:
        known = [usage.cost_usd for usage in self.usages if usage.cost_usd is not None]
        unknown = len(self.seconds) - len(known)
        tokens = (
            f"{sum(usage.input_tokens for usage in self.usages)} input and "
            f"{sum(usage.output_tokens for usage in self.usages)} output tokens"
        )
        return (
            f"{len(self.seconds)} calls, {tokens}, {sum(known, Decimal(0)):.4f} USD"
            f"{f' plus {unknown} calls of unknown cost' if unknown else ''}; "
            f"slowest {max(self.seconds):.1f} s, mean {statistics.fmean(self.seconds):.1f} s"
        )


def highest_cost(requests: Iterable[MessageCreateParamsNonStreaming]) -> Decimal | None:
    """Every answer repeated and of the longest length, and one input token per byte sent.

    A token is at least one byte, so the real input is well below. `None` if there is no price.
    """
    total = Decimal(0)
    for request in requests:
        size = len(json.dumps(request, ensure_ascii=False).encode())
        cost = cost_usd(request["model"], size, request["max_tokens"])
        if cost is None:
            return None
        total += ANSWERS * cost
    return total


def main(
    name: str,
    requests_for: Callable[[Settings], Sequence[MessageCreateParamsNonStreaming]],
    run: Callable[[Settings, str], Coroutine[None, None, None]],
) -> int:
    """Print the most that `requests_for` could cost and, only with `--yes`, call `run`."""
    arguments = sys.argv[1:]
    if arguments not in ([], ["--yes"]):
        print(f"usage: python -m evals.{name} [--yes]", file=sys.stderr)
        return 2
    if os.environ.get("CI"):
        print("this check calls a paid API and never runs in CI", file=sys.stderr)
        return 2

    settings = Settings()
    requests = requests_for(settings)
    cost = highest_cost(requests)
    print(
        f"{len(requests)} calls to {requests[0]['model']}, at most "
        f"{'an unknown cost: the model has no price' if cost is None else f'{cost:.2f} USD'}. "
        "Attempts that time out could add to it."
    )
    if not arguments:
        print("Nothing was called. Add --yes to run it.")
        return 0
    if settings.anthropic_api_key is None:
        print("ANTHROPIC_API_KEY is not set", file=sys.stderr)
        return 2
    asyncio.run(run(settings, settings.anthropic_api_key.get_secret_value()))
    return 0
