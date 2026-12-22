import pytest
from pydantic import ValidationError

from claims_assistant.domain import DecidedBy, ReviewReason, TriageResult, Verdict

CLAUSE = {"clause_id": "9.8.7", "title": "Cláusula de prueba", "text": "Texto de prueba."}


def closed_by_rules(**overrides: object) -> dict[str, object]:
    data: dict[str, object] = {
        "status": "closed",
        "verdict": "covered",
        "decided_by": "rules",
        "cited_clauses": [CLAUSE],
        "justification": "Cubierto según la cláusula 9.8.7.",
        "review_reason": None,
        "cost_usd": "0.004",
    }
    return data | overrides


def pending_review(**overrides: object) -> dict[str, object]:
    data: dict[str, object] = {
        "status": "pending_review",
        "verdict": "human_review",
        "review_reason": "contradiction",
        "cost_usd": "0.001",
    }
    return data | overrides


def closed_by_handler(**overrides: object) -> dict[str, object]:
    data: dict[str, object] = {
        "status": "closed",
        "verdict": "not_covered",
        "decided_by": "claims_handler",
        "review_reason": "possible_exclusion",
        "cost_usd": "0.001",
    }
    return data | overrides


@pytest.mark.parametrize("verdict", ["covered", "not_covered"])
def test_closed_by_rules_is_valid(verdict: str) -> None:
    result = TriageResult.model_validate(closed_by_rules(verdict=verdict))

    assert result.verdict is Verdict(verdict)
    assert result.cited_clauses[0].clause_id == "9.8.7"


def test_pending_review_is_valid() -> None:
    result = TriageResult.model_validate(pending_review())

    assert result.verdict is Verdict.HUMAN_REVIEW
    assert result.decided_by is None


def test_closed_by_claims_handler_keeps_review_reason() -> None:
    result = TriageResult.model_validate(closed_by_handler())

    assert result.decided_by is DecidedBy.CLAIMS_HANDLER
    assert result.review_reason is ReviewReason.POSSIBLE_EXCLUSION


@pytest.mark.parametrize(
    ("data", "message"),
    [
        pytest.param(pending_review(verdict="covered"), "human_review", id="pending-final-verdict"),
        pytest.param(pending_review(review_reason=None), "review reason", id="pending-no-reason"),
        pytest.param(pending_review(decided_by="rules"), "decided_by", id="pending-decided"),
        pytest.param(closed_by_rules(verdict="human_review"), "human_review", id="closed-review"),
        pytest.param(closed_by_rules(decided_by=None), "decided_by", id="closed-undecided"),
        pytest.param(
            closed_by_rules(review_reason="contradiction"), "review reason", id="rules-reason"
        ),
        pytest.param(closed_by_rules(cited_clauses=[]), "cited clause", id="rules-no-clause"),
        pytest.param(
            closed_by_rules(justification=None), "justification", id="rules-no-justification"
        ),
        pytest.param(
            closed_by_handler(review_reason=None), "review reason", id="handler-no-reason"
        ),
    ],
)
def test_inconsistent_results_are_rejected(data: dict[str, object], message: str) -> None:
    with pytest.raises(ValidationError) as error:
        TriageResult.model_validate(data)

    # Checked on `msg`: str(error) also echoes the input, which contains the field names.
    assert [message in e["msg"] for e in error.value.errors()] == [True]


def test_negative_cost_is_rejected() -> None:
    with pytest.raises(ValidationError) as error:
        TriageResult.model_validate(closed_by_rules(cost_usd="-0.01"))

    assert [e["loc"] for e in error.value.errors()] == [("cost_usd",)]
