"""Read what the real model writes: `uv run python -m evals.check_writer`.

It costs money, so it is run by hand and never in CI. Without `--yes` it only prints the most it
could cost and calls nothing. It needs ANTHROPIC_API_KEY, but neither Qdrant nor the embedding
model.

The claims and policies are the samples in `data/`. The verdict and its clause come from the real
engine, as if the classifier had found no signals. Only the supporting clauses are chosen by hand,
to include the difficult ones. The citation check runs on every text; the rest is for a person to
judge, so each case says what to look at.
"""

import sys
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from anthropic import AsyncAnthropic
from anthropic.types.message_create_params import MessageCreateParamsNonStreaming

from claims_assistant.adapters.anthropic_writer import AnthropicJustificationWriter
from claims_assistant.adapters.writer import JustificationRequest, JustificationWriter, WriterError
from claims_assistant.api.startup import load_coverage
from claims_assistant.config import Settings
from claims_assistant.domain import Claim, ClaimFacts, Policy, check_citations
from claims_assistant.rules import CoverageRules, evaluate
from evals.paid_run import Totals, main


@dataclass(frozen=True)
class Case:
    """`claim` is a file in `data/claims/`."""

    claim: str
    rule_clause_id: str
    supporting_ids: tuple[str, ...]
    look_at: str


CASES = (
    Case(
        "collision-comprehensive-deductible",
        "3.1.1",
        ("3.1.2", "3.2.1", "3.1.5", "4.1.4", "7.2.1"),
        "it says that a deductible applies, without an amount",
    ),
    Case(
        "collision-extended-third-party",
        "2.3.2",
        ("3.1.1", "3.1.5", "7.2.1"),
        "it is not covered because of the tier, although 3.1.1 pays for collisions",
    ),
    Case(
        "glass-third-party",
        "2.2.2",
        ("4.1.1", "4.1.2", "4.2.1", "3.3.3"),
        "it is not covered because of the tier, although 4.1.1 pays for broken glass",
    ),
    Case(
        "theft-comprehensive",
        "5.1.1",
        ("5.1.2", "5.2.1", "5.3.1", "5.1.4"),
        "5.2.1 mentions 5.1.3, which is not given; no exclusion is said to apply or not",
    ),
    Case(
        "hail-comprehensive",
        "6.1.1",
        ("6.1.2", "6.2.1", "6.1.3", "6.3.1"),
        "6.1.2 and 6.2.1 mention 4.1.4, 8.1.2 and 11.2.3, which are not given",
    ),
    Case(
        "theft-expired-policy",
        "2.5.2",
        ("5.1.1", "2.5.1", "5.3.1"),
        "the dates are right and in words, and the loss is after the last day",
    ),
    Case(
        "glass-extended-third-party",
        "4.1.1",
        (),
        "retrieval is down: the rule's clause is enough",
    ),
)


def request_for(case: Case, rules: CoverageRules) -> JustificationRequest:
    """Build what the graph would send for this claim."""
    claim = Claim.model_validate_json(
        Path(f"data/claims/{case.claim}.json").read_text(encoding="utf-8")
    )
    notification = claim.notification
    policy = Policy.model_validate_json(
        Path(f"data/policies/{notification.policy_id}.json").read_text(encoding="utf-8")
    )
    no_signals = ClaimFacts(
        classified_claim_type=notification.declared_claim_type,
        exclusion_signals=(),
        contradictions=(),
    )
    outcome = evaluate(notification, no_signals, policy, rules)
    return JustificationRequest.model_validate(
        {
            "verdict": outcome.verdict,
            "declared_claim_type": notification.declared_claim_type,
            "coverage_tier": policy.coverage_tier,
            "date_of_loss": notification.date_of_loss,
            "valid_from": policy.valid_from,
            "valid_to": policy.valid_to,
            "deductible_applies": outcome.deductible_eur is not None,
            "rule_clause_id": outcome.clause_id,
            "supporting_ids": case.supporting_ids,
        }
    )


def requests_for(settings: Settings) -> list[MessageCreateParamsNonStreaming]:
    rules, clauses = load_coverage(settings)
    writer = AnthropicJustificationWriter(None, model=settings.justification_model, clauses=clauses)
    return [writer.request(request_for(case, rules)) for case in CASES]


async def check(writer: JustificationWriter, case: Case, rules: CoverageRules) -> Totals:
    """Write one justification and print it with everything needed to judge it."""
    request = request_for(case, rules)
    print(f"\n## {case.claim}: {request.verdict}\n")
    print(f"Rule's clause {request.rule_clause_id}; also given: ", end="")
    print(", ".join(request.supporting_ids) or "nothing")
    print(f"Look at: {case.look_at}\n")
    totals = Totals()
    started = time.perf_counter()
    try:
        result = await writer.write(request)
    except WriterError as error:
        totals.add(time.perf_counter() - started, error.usage)
        print(f"FAILED: {type(error).__name__}: {error}\n")
    else:
        totals.add(time.perf_counter() - started, result.usage)
        citations = check_citations(
            result.text,
            rule_clause_id=request.rule_clause_id,
            supporting_ids=request.supporting_ids,
        )
        print(f"{result.text}\n")
        print(f"{len(result.text.split())} words. Citation check: ", end="")
        print("passed" if citations.passed else f"FAILED: {citations}")
    print(totals.report())
    return totals


async def run(settings: Settings, api_key: str) -> None:
    rules, clauses = load_coverage(settings)
    total = Totals()
    async with AsyncAnthropic(api_key=api_key) as client:
        writer = AnthropicJustificationWriter(
            client,
            model=settings.justification_model,
            clauses=clauses,
            timeout=settings.justification_timeout_seconds,
        )
        print(f"\n# Justifications, {date.today()}, {settings.justification_model}")
        for case in CASES:  # one at a time, so that the seconds are those of a single claim
            used = await check(writer, case, rules)
            total.seconds += used.seconds
            total.usages += used.usages
    print(f"\n# Total\n\n{total.report()}")


if __name__ == "__main__":
    sys.exit(main("check_writer", requests_for, run))
