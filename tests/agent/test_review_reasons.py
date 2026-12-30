"""Section 4 of docs/specs/agent-graph.md: one test per row of its table, in the same order."""

import httpx
import pytest

from claims_assistant.adapters.classifier import (
    ClassifierError,
    ClassifierInvalidAnswer,
    ClassifierRefused,
    ClassifierUnavailable,
)
from claims_assistant.adapters.policy_client import (
    PolicyClient,
    PolicyNotFound,
    PolicyServiceUnavailable,
)
from claims_assistant.adapters.writer import (
    WriterError,
    WriterInvalidAnswer,
    WriterRefused,
    WriterUnavailable,
)
from claims_assistant.agent.state import StepStatus, TriageOutput
from claims_assistant.domain import ClaimFacts, ClaimType, ExclusionSignal, ReviewReason, Verdict
from claims_assistant.domain.triage import ClaimStatus
from claims_assistant.rag.retriever import RetrievalError
from claims_assistant.rules import CoverageRules
from tests.agent.bench import (
    COLLISION,
    REMOVE,
    RULES,
    Bench,
    collision_with,
    raw_claim,
    sample_policy,
    step,
)
from tests.fakes.classifier import FakeClassifier
from tests.fakes.policy import FakePolicyLookup
from tests.fakes.retriever import FakeClauseSearch
from tests.fakes.writer import FakeJustificationWriter

pytestmark = pytest.mark.anyio


def assert_in_review(
    output: TriageOutput, reason: ReviewReason, *, node: str, detail: str | None
) -> None:
    result = output["result"]
    assert result.review_reason is reason
    assert (result.status, result.verdict) == (ClaimStatus.PENDING_REVIEW, Verdict.HUMAN_REVIEW)
    assert (result.decided_by, result.justification, result.cited_clauses) == (None, None, ())
    # The step that found the doubt is the last one before the case goes to review.
    *before, doubt, last = output["steps"]
    assert (doubt.node, doubt.status, doubt.detail) == (node, StepStatus.REVIEW, detail)
    assert (last.node, last.status) == ("send_to_review", StepStatus.OK)
    assert all(each.status is StepStatus.OK for each in before)


# Claim


@pytest.mark.parametrize(
    ("field", "detail"),
    [
        ("notification.date_of_loss", "notification.date_of_loss: missing"),
        ("description", "description: missing"),
        ("statement.vehicle_b.insurer_name", "statement.vehicle_b.insurer_name: missing"),
        ("statement", "statement_required"),
    ],
)
async def test_claim_with_a_missing_field(field: str, detail: str) -> None:
    output = await Bench().run(collision_with(field, REMOVE))

    assert_in_review(output, ReviewReason.MISSING_FIELD, node="validate_claim", detail=detail)


@pytest.mark.parametrize(
    ("field", "value", "detail"),
    [
        ("statement.accident_date", "2026-05-13", "statement_date_mismatch"),
        ("notification.declared_claim_type", "glass", "statement_not_expected"),
    ],
)
async def test_claim_that_contradicts_its_statement(field: str, value: str, detail: str) -> None:
    output = await Bench().run(collision_with(field, value))

    assert_in_review(output, ReviewReason.CONTRADICTION, node="validate_claim", detail=detail)


@pytest.mark.parametrize(
    ("claim", "detail"),
    [
        (collision_with("description", "  "), "description: string_too_short"),
        (collision_with("description", None), "description: string_type"),
        (collision_with("notification.policy_id", 1003), "notification.policy_id: string_type"),
        (
            collision_with("notification.date_of_loss", "12/05/2026"),
            "notification.date_of_loss: value_error",
        ),
        (
            collision_with("notification.declared_claim_type", "fire"),
            "notification.declared_claim_type: enum",
        ),
        (
            collision_with("statement.vehicle_a.licence_plate", "M-1234-AB"),
            "statement.vehicle_a.licence_plate: value_error",
        ),
        (
            collision_with("statement.vehicle_a.licence_plate", "1003ZDF"),
            "statement: value_error",
        ),
        (collision_with("statement.colour", "red"), "statement: unknown field"),
        ("not a claim", "model_type"),
        (None, "model_type"),
    ],
    ids=[
        "empty",
        "null",
        "wrong-type",
        "wrong-format",
        "unknown-claim-type",
        "invalid-plate",
        "same-plate-twice",
        "unknown-field",
        "text",
        "nothing",
    ],
)
async def test_claim_with_any_other_invalid_value(claim: object, detail: str) -> None:
    output = await Bench().run(claim)

    assert_in_review(output, ReviewReason.MISSING_FIELD, node="validate_claim", detail=detail)


async def test_claim_with_a_date_of_loss_in_the_future() -> None:
    claim = collision_with("notification.date_of_loss", "2026-12-29")
    assert isinstance(claim["statement"], dict)
    claim["statement"]["accident_date"] = "2026-12-29"

    output = await Bench().run(claim)

    assert_in_review(
        output,
        ReviewReason.CONTRADICTION,
        node="validate_claim",
        detail="notification.date_of_loss: in the future",
    )


# Classifier


async def test_classifier_unavailable() -> None:
    bench = Bench(classifier=FakeClassifier(ClassifierUnavailable("no API key")))

    output = await bench.run(raw_claim(COLLISION))

    assert_in_review(
        output,
        ReviewReason.SERVICE_UNAVAILABLE,
        node="extract_facts",
        detail="ClassifierUnavailable",
    )


@pytest.mark.parametrize("error", [ClassifierInvalidAnswer("not JSON"), ClassifierRefused("bio")])
async def test_classifier_with_no_usable_answer(error: ClassifierError) -> None:
    output = await Bench(classifier=FakeClassifier(error)).run(raw_claim(COLLISION))

    assert_in_review(
        output,
        ReviewReason.UNUSABLE_ANSWER,
        node="extract_facts",
        detail=type(error).__name__,
    )


# Policy


async def triage_with_policy_answer(response: httpx.Response) -> TriageOutput:
    """Use the real client: the reason depends on the cause it gives to `PolicyInvalid`."""
    transport = httpx.MockTransport(lambda request: response)
    async with httpx.AsyncClient(transport=transport, base_url="http://policies.test") as http:
        return await Bench(policies=PolicyClient(http)).run(raw_claim(COLLISION))


async def test_policy_not_found() -> None:
    bench = Bench(policies=FakePolicyLookup(PolicyNotFound("no policy has the ID 'POL-1003'")))

    output = await bench.run(raw_claim(COLLISION))

    assert_in_review(
        output, ReviewReason.POLICY_NOT_FOUND, node="look_up_policy", detail="PolicyNotFound"
    )


async def test_policy_service_unavailable() -> None:
    bench = Bench(policies=FakePolicyLookup(PolicyServiceUnavailable("HTTP 500")))

    output = await bench.run(raw_claim(COLLISION))

    assert_in_review(
        output,
        ReviewReason.SERVICE_UNAVAILABLE,
        node="look_up_policy",
        detail="PolicyServiceUnavailable",
    )


POLICY = sample_policy("POL-1003").model_dump(mode="json")


@pytest.mark.parametrize(
    ("changes", "detail"),
    [
        ({}, "PolicyInvalid (valid_to: missing)"),
        (
            {"coverage_tier": "gold"},
            "PolicyInvalid (coverage_tier: enum; valid_to: missing)",
        ),
    ],
    ids=["alone", "with-an-invalid-value"],
)
async def test_policy_with_a_missing_field(changes: dict[str, object], detail: str) -> None:
    policy = {name: value for name, value in (POLICY | changes).items() if name != "valid_to"}

    output = await triage_with_policy_answer(httpx.Response(200, json=policy))

    assert_in_review(output, ReviewReason.MISSING_FIELD, node="look_up_policy", detail=detail)


@pytest.mark.parametrize(
    ("response", "detail"),
    [
        (
            httpx.Response(200, json=POLICY | {"coverage_tier": "gold"}),
            "PolicyInvalid (coverage_tier: enum)",
        ),
        (httpx.Response(200, text="<html>"), "PolicyInvalid (json_invalid)"),
        (
            httpx.Response(200, json=POLICY | {"policy_id": "POL-1004"}),
            "PolicyInvalid (another policy)",
        ),
    ],
    ids=["invalid-value", "not-json", "another-policy"],
)
async def test_policy_that_cannot_be_used(response: httpx.Response, detail: str) -> None:
    output = await triage_with_policy_answer(response)

    assert_in_review(output, ReviewReason.UNUSABLE_ANSWER, node="look_up_policy", detail=detail)


async def test_neither_statement_plate_is_the_insured_vehicles() -> None:
    claim = collision_with("statement.vehicle_b.licence_plate", "9999ZZZ")

    output = await Bench().run(claim)

    assert_in_review(
        output,
        ReviewReason.CONTRADICTION,
        node="look_up_policy",
        detail="neither plate in the statement is the insured vehicle's",
    )


# Rules


def facts(
    classified: ClaimType | None = ClaimType.COLLISION,
    signals: tuple[ExclusionSignal, ...] = (),
    contradictions: tuple[str, ...] = (),
) -> ClaimFacts:
    return ClaimFacts(
        classified_claim_type=classified,
        exclusion_signals=signals,
        contradictions=contradictions,
    )


@pytest.mark.parametrize(
    ("classified", "detail"),
    [
        (ClaimType.GLASS, "declared collision, described glass"),
        (None, "declared collision, described none in scope"),
    ],
)
async def test_description_of_another_claim_type(classified: ClaimType | None, detail: str) -> None:
    output = await Bench(classifier=FakeClassifier(facts(classified))).run(raw_claim(COLLISION))

    assert_in_review(output, ReviewReason.CLAIM_TYPE_MISMATCH, node="apply_rules", detail=detail)


async def test_description_with_contradictions() -> None:
    found = facts(contradictions=("Dice otra fecha.", "Dice otro coche."))

    output = await Bench(classifier=FakeClassifier(found)).run(raw_claim(COLLISION))

    assert_in_review(
        output, ReviewReason.CONTRADICTION, node="apply_rules", detail="contradictions found: 2"
    )


@pytest.mark.parametrize(
    "signal", [ExclusionSignal.ALCOHOL_OR_DRUGS, ExclusionSignal.MANIPULATION_ATTEMPT]
)
async def test_description_with_a_possible_exclusion(signal: ExclusionSignal) -> None:
    bench = Bench(classifier=FakeClassifier(facts(signals=(signal,))))

    output = await bench.run(raw_claim(COLLISION))

    assert_in_review(
        output,
        ReviewReason.POSSIBLE_EXCLUSION,
        node="apply_rules",
        detail=f"signals found: {signal}",
    )


async def test_no_rule_applies() -> None:
    others = tuple(rule for rule in RULES.rules if rule.id != "collision-comprehensive")

    output = await Bench(rules=CoverageRules(rules=others)).run(raw_claim(COLLISION))

    assert_in_review(
        output, ReviewReason.NO_RULE_APPLIES, node="apply_rules", detail="no rule applies"
    )


# Retrieval


@pytest.mark.parametrize(
    ("found", "detail"),
    [
        (RetrievalError("connection refused"), "RetrievalError"),
        ((), "no usable clause"),
        (("3.1.1", "99.9.9"), "no usable clause"),  # the rule's own, and one not in the wording
    ],
    ids=["error", "nothing", "nothing-usable"],
)
async def test_retrieval_down_only_degrades_the_step(
    found: tuple[str, ...] | RetrievalError, detail: str
) -> None:
    writer = FakeJustificationWriter()

    output = await Bench(retriever=FakeClauseSearch(found), writer=writer).run(raw_claim(COLLISION))

    assert (output["result"].status, output["result"].verdict) == (
        ClaimStatus.CLOSED,
        Verdict.COVERED,
    )
    search = step(output, "retrieve_clauses")
    assert (search.status, search.detail) == (StepStatus.DEGRADED, detail)
    assert [each.node for each in output["steps"] if each.status is not StepStatus.OK] == [
        "retrieve_clauses"
    ]
    assert [request.supporting_ids for request in writer.calls] == [()]


# Writer


async def test_writer_unavailable() -> None:
    bench = Bench(writer=FakeJustificationWriter(WriterUnavailable("timeout")))

    output = await bench.run(raw_claim(COLLISION))

    assert_in_review(
        output,
        ReviewReason.SERVICE_UNAVAILABLE,
        node="write_justification",
        detail="WriterUnavailable",
    )


@pytest.mark.parametrize("error", [WriterInvalidAnswer("not JSON"), WriterRefused("bio")])
async def test_writer_with_no_usable_answer(error: WriterError) -> None:
    output = await Bench(writer=FakeJustificationWriter(error)).run(raw_claim(COLLISION))

    assert_in_review(
        output,
        ReviewReason.UNUSABLE_ANSWER,
        node="write_justification",
        detail=type(error).__name__,
    )


# Verifier


@pytest.mark.parametrize(
    ("text", "detail"),
    [
        ("Está cubierto.", "not cited: 3.1.1"),
        ("Según la 3.1.1 y la 5.1.3.", "cited but not given: 5.1.3"),
        ("Según la 3.1.10.", "not cited: 3.1.1; cited but not given: 3.1.10"),
    ],
)
async def test_justification_with_wrong_citations(text: str, detail: str) -> None:
    output = await Bench(writer=FakeJustificationWriter(text)).run(raw_claim(COLLISION))

    assert_in_review(
        output, ReviewReason.FAILED_CITATION_CHECK, node="verify_citations", detail=detail
    )
