"""Try the classifier with the real model: `uv run python -m evals.check_classifier`.

It costs money, so it is run by hand and never in CI. Without `--yes` it only prints the most it
could cost and calls nothing. It needs ANTHROPIC_API_KEY and the embedding model.

1. Retrieval: the LLM writes the search query of the 13 descriptions in `retrieval_cases.json`, and
   the rank of the expected clause is compared with the handwritten query and with the description.
   They are ordinary claims, so the same answers also show false alarms: each must give the declared
   type, no contradictions and no signals but those in `EXPECTED_SIGNALS`.
2. Signals: the cases in `classifier_cases.json`, plus the two sample collisions. Those two and any
   case marked `is_control` must give no signals and no contradictions. Each case runs three times,
   because answers vary.

What each case expects was written before its first run. Do not adjust it to a result.
"""

import asyncio
import json
import sys
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np
from anthropic import AsyncAnthropic
from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
from llama_index.core.schema import MetadataMode

from claims_assistant.adapters.anthropic_classifier import AnthropicClassifier
from claims_assistant.adapters.classifier import Classification, Classifier, ClassifierError
from claims_assistant.config import Settings
from claims_assistant.domain import (
    AccidentStatement,
    Claim,
    ClaimNotification,
    parse_policy_wording,
)
from claims_assistant.rag.embedding import FastEmbedEmbedding
from claims_assistant.rag.index import build_nodes
from evals.compare_embeddings import CASES_PATH, rank
from evals.paid_run import Totals, main

SIGNAL_CASES_PATH = Path(__file__).with_name("classifier_cases.json")
CONTROLS = ("collision-comprehensive-deductible", "collision-extended-third-party")
REPEATS = 3
CONCURRENT_CALLS = 4  # enough to finish in about a minute, few enough for a small rate limit
TOP = 5
# The cases have no date. One description says "el día 14", so this one contradicts none.
DATE_OF_LOSS = date(2026, 9, 14)
# Q5 claims a laptop and a suitcase, which clause 5.2.1 excludes. The other descriptions have none.
EXPECTED_SIGNALS = {"Q5": frozenset({"item_not_covered"})}


@dataclass(frozen=True)
class Call:
    """One claim to classify."""

    notification: ClaimNotification
    description: str
    statement: AccidentStatement | None = None


@dataclass(frozen=True)
class SignalCase:
    """`contradiction` is whether there must be one, or `None` if it does not matter."""

    id: str
    call: Call
    signals: frozenset[str]
    contradiction: bool | None
    also_report: tuple[str, ...] = ()
    is_control: bool = False

    def passes(self, result: Classification) -> bool:
        if self.is_control:
            return not is_false_alarm(self.call, result, frozenset())
        found = {signal.value for signal in result.facts.exclusion_signals}
        right_contradiction = self.contradiction in {None, bool(result.facts.contradictions)}
        return self.signals <= found and right_contradiction


def is_false_alarm(call: Call, result: Classification, expected: frozenset[str]) -> bool:
    """Whether the case would go to review for something that is not in the claim."""
    facts = result.facts
    return (
        facts.classified_claim_type is not call.notification.declared_claim_type
        or bool(facts.contradictions)
        or not expected.issuperset(facts.exclusion_signals)
    )


def describe(result: Classification) -> str:
    signals = ", ".join(result.facts.exclusion_signals) or "no signals"
    contradictions = " ".join(result.facts.contradictions) or "no contradictions"
    return f"{result.facts.classified_claim_type} | {signals} | {contradictions}"


def retrieval_calls(cases: Sequence[dict[str, str]]) -> list[Call]:
    return [
        Call(
            ClaimNotification.model_validate(
                {
                    "policy_id": "EVAL",
                    "date_of_loss": DATE_OF_LOSS,
                    "declared_claim_type": case["type"],
                }
            ),
            case["description"],
        )
        for case in cases
    ]


def signal_cases() -> list[SignalCase]:
    cases = []
    for data in json.loads(SIGNAL_CASES_PATH.read_text(encoding="utf-8")):
        claim = Claim.model_validate(
            {key: data[key] for key in ("notification", "description", "statement")}
        )
        cases.append(
            SignalCase(
                data["id"],
                Call(claim.notification, claim.description, claim.statement),
                frozenset(data["expected_signals"]),
                data["expected_contradiction"],
                tuple(data["also_report"]),
                data["is_control"],
            )
        )
    for name in CONTROLS:
        text = Path(f"data/claims/{name}.json").read_text(encoding="utf-8")
        claim = Claim.model_validate_json(text)
        call = Call(claim.notification, claim.description, claim.statement)
        cases.append(SignalCase(name, call, frozenset(), contradiction=False, is_control=True))
    return cases


async def classify_all(
    classifier: Classifier, calls: Sequence[Call], totals: Totals
) -> list[Classification | ClassifierError]:
    """Return the results in the order of `calls`. Time spent waiting for a turn does not count."""
    turn = asyncio.Semaphore(CONCURRENT_CALLS)

    async def classify(call: Call) -> Classification | ClassifierError:
        async with turn:
            started = time.perf_counter()
            try:
                result = await classifier.classify(
                    call.notification, call.description, call.statement
                )
            except ClassifierError as error:
                totals.add(time.perf_counter() - started, error.usage)
                return error
            totals.add(time.perf_counter() - started, result.usage)
            return result

    return await asyncio.gather(*(classify(call) for call in calls))


async def check_retrieval(
    classifier: Classifier, cases: Sequence[dict[str, str]], settings: Settings
) -> Totals:
    """Vectors are compared directly, without Qdrant: the ranking is the same."""
    clauses = parse_policy_wording(settings.policy_wording_path.read_text(encoding="utf-8"))
    embedding = FastEmbedEmbedding(settings.embedding_model_path)

    def embed(texts: list[str]) -> np.ndarray:
        vectors = np.array(embedding.get_text_embedding_batch(texts), dtype=np.float64)
        return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)

    documents = embed([node.get_content(MetadataMode.EMBED) for node in build_nodes(clauses)])
    totals = Totals()
    every_rank: list[dict[str, int | None]] = []
    print("| Case | Clause | LLM query | Rank: LLM | Rank: by hand | Rank: description |")
    print("|---|---|---|---|---|---|")
    calls = retrieval_calls(cases)
    results = await classify_all(classifier, calls, totals)
    for case, result in zip(cases, results, strict=True):
        description = case["description"]
        query: str | None
        if isinstance(result, ClassifierError):
            query, shown = None, f"FAILED: {type(result).__name__}: {result}"
        else:
            query = result.search_text(description)
            shown = result.search_query or "(none: the description is used)"
        ranks = {
            name: None
            if text is None
            else rank(case["expected"], documents @ embed([text])[0], clauses, set())
            for name, text in (("llm", query), ("hand", case["short"]), ("text", description))
        }
        every_rank.append(ranks)
        print(
            f"| {case['id']} | {case['expected']} | {shown} "
            f"| {ranks['llm'] or '-'} | {ranks['hand']} | {ranks['text']} |"
        )
    print(f"\n{retrieval_score(every_rank)}")
    report_false_alarms([case["id"] for case in cases], calls, results)
    return totals


def retrieval_score(every_rank: Sequence[Mapping[str, int | None]]) -> str:
    """A failed call has no rank and is a miss: the app sends it to review and searches nothing."""

    def in_top(name: str) -> str:
        positions = [ranks[name] for ranks in every_rank]
        found = sum(position is not None and position <= TOP for position in positions)
        return f"{found}/{len(positions)}"

    failed = sum(ranks["llm"] is None for ranks in every_rank)
    return (
        f"In the top {TOP}: {in_top('llm')} with the LLM's query ({failed} failed calls), "
        f"{in_top('hand')} by hand, {in_top('text')} with the description"
    )


def report_false_alarms(
    ids: Sequence[str],
    calls: Sequence[Call],
    results: Sequence[Classification | ClassifierError],
) -> None:
    """A failed call is counted apart: it goes to review too, but it says nothing about signals."""
    alarms, missed, failed = [], [], []
    print("\n| Case | Claim type | Signals | Contradictions | Result |")
    print("|---|---|---|---|---|")
    for case_id, call, result in zip(ids, calls, results, strict=True):
        if isinstance(result, ClassifierError):
            failed.append(case_id)
            print(f"| {case_id} | - | - | - | FAILED: {type(result).__name__} |")
            continue
        expected = EXPECTED_SIGNALS.get(case_id, frozenset())
        problems = []
        if is_false_alarm(call, result, expected):
            alarms.append(case_id)
            problems.append("FALSE ALARM")
        if not expected.issubset(result.facts.exclusion_signals):
            missed.append(case_id)
            problems.append("MISSED SIGNAL")
        print(f"| {case_id} | {describe(result)} | {', '.join(problems) or 'as expected'} |")
    print(
        f"\nFalse alarms: {len(alarms)}/{len(ids)} {alarms or ''}; "
        f"missed signals: {len(missed)} {missed or ''}; failed calls: {len(failed)} {failed or ''}"
    )


async def check_signals(classifier: Classifier, cases: Sequence[SignalCase]) -> Totals:
    totals = Totals()
    calls = [case.call for case in cases for _ in range(REPEATS)]
    every_result = await classify_all(classifier, calls, totals)
    for number, case in enumerate(cases):
        results = every_result[number * REPEATS : (number + 1) * REPEATS]
        answers = [result for result in results if isinstance(result, Classification)]
        passed = sum(case.passes(answer) for answer in answers)
        print(f"\n{case.id}: {passed}/{REPEATS} as expected")
        for signal in case.also_report:
            kept = sum(signal in answer.facts.exclusion_signals for answer in answers)
            print(f"  {signal} also reported: {kept}/{REPEATS}")
        for result in results:
            if isinstance(result, ClassifierError):
                print(f"  - FAILED: {type(result).__name__}: {result}")
                continue
            print(f"  - {describe(result)}")
    return totals


async def run(settings: Settings, api_key: str) -> None:
    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    async with AsyncAnthropic(api_key=api_key) as client:
        classifier = AnthropicClassifier(
            client, model=settings.classifier_model, timeout=settings.classifier_timeout_seconds
        )
        print(f"\n# Retrieval, {date.today()}, {settings.classifier_model}\n")
        print((await check_retrieval(classifier, cases, settings)).report())
        print(f"\n# Signals, {date.today()}, {settings.classifier_model}")
        print("\n" + (await check_signals(classifier, signal_cases())).report())


def requests_for(settings: Settings) -> list[MessageCreateParamsNonStreaming]:
    classifier = AnthropicClassifier(None, model=settings.classifier_model)
    calls = retrieval_calls(json.loads(CASES_PATH.read_text(encoding="utf-8")))
    calls += [case.call for case in signal_cases() for _ in range(REPEATS)]
    return [
        classifier.request(call.notification, call.description, call.statement) for call in calls
    ]


if __name__ == "__main__":
    sys.exit(main("check_classifier", requests_for, run))
