"""The nodes of the triage graph (docs/specs/agent-graph.md). Each one adds an entry to `steps`.

A node catches the errors in section 4 of the spec and sets `review_reason`. Any other exception is
a bug and gets out. Neither the steps nor the log repeat what the policyholder or the policy service
wrote: only the message of a service that is down is logged.

They are all asynchronous because LangGraph runs synchronous nodes in other threads.
"""

import logging
from collections.abc import Iterable
from decimal import Decimal
from zoneinfo import ZoneInfo

from langgraph.runtime import Runtime
from pydantic import ValidationError

from claims_assistant.adapters.classifier import (
    ClassifierError,
    ClassifierInvalidAnswer,
    ClassifierRefused,
    ClassifierUnavailable,
)
from claims_assistant.adapters.llm_usage import LlmUsage
from claims_assistant.adapters.policy_client import (
    PolicyInvalid,
    PolicyNotFound,
    PolicyServiceUnavailable,
)
from claims_assistant.adapters.writer import (
    JustificationRequest,
    WriterError,
    WriterInvalidAnswer,
    WriterRefused,
    WriterUnavailable,
)
from claims_assistant.agent.context import TriageContext
from claims_assistant.agent.state import Step, StepStatus, TriageState
from claims_assistant.domain import (
    AccidentStatement,
    Claim,
    ClaimFacts,
    ClauseId,
    Policy,
    ReviewReason,
    TriageResult,
    Verdict,
    check_citations,
)
from claims_assistant.domain.triage import ClaimStatus, DecidedBy
from claims_assistant.rag.retriever import RetrievalError
from claims_assistant.rules import RuleOutcome, evaluate

logger = logging.getLogger(__name__)

MAX_SUPPORTING_CLAUSES = 5
# Loaded here so that a machine without time zones fails at startup and not on every claim.
SPAIN = ZoneInfo("Europe/Madrid")

# The errors of `Claim` about a statement that does not fit the notification. Any other error means
# that a field has no usable value.
_CONTRADICTIONS = {"statement_date_mismatch", "statement_not_expected"}
# Pydantic's errors for a field that the model does not have. The second is for a name that is not
# text.
_UNKNOWN_FIELD = {"extra_forbidden", "invalid_key"}


async def validate_claim(state: TriageState, runtime: Runtime[TriageContext]) -> TriageState:
    node = "validate_claim"
    try:
        claim = Claim.model_validate(state["raw_claim"])
    except ValidationError as error:
        contradicts = _error_types(error) <= _CONTRADICTIONS
        reason = ReviewReason.CONTRADICTION if contradicts else ReviewReason.MISSING_FIELD
        return _review(node, reason, _describe(error))
    today = runtime.context.now().astimezone(SPAIN).date()
    if claim.notification.date_of_loss > today:
        return _review(node, ReviewReason.CONTRADICTION, "notification.date_of_loss: in the future")
    return {"claim": claim, "steps": [_step(node)]}


async def extract_facts(state: TriageState, runtime: Runtime[TriageContext]) -> TriageState:
    node, claim = "extract_facts", state["claim"]
    try:
        classification = await runtime.context.classifier.classify(
            claim.notification, claim.description, claim.statement
        )
    except ClassifierUnavailable as error:
        _log_outage(node, error)
        return _llm_review(node, ReviewReason.SERVICE_UNAVAILABLE, error)
    except (ClassifierInvalidAnswer, ClassifierRefused) as error:
        return _llm_review(node, ReviewReason.UNUSABLE_ANSWER, error)
    return {"classification": classification, "steps": [_llm_step(node, classification.usage)]}


async def look_up_policy(state: TriageState, runtime: Runtime[TriageContext]) -> TriageState:
    node, claim = "look_up_policy", state["claim"]
    try:
        policy = await runtime.context.policies.get_policy(claim.notification.policy_id)
    except PolicyNotFound as error:
        return _review(node, ReviewReason.POLICY_NOT_FOUND, type(error).__name__)
    except PolicyServiceUnavailable as error:
        _log_outage(node, error)
        return _review(node, ReviewReason.SERVICE_UNAVAILABLE, type(error).__name__)
    except PolicyInvalid as error:
        # Never log this error: its message has the values of the policy, such as the plate.
        cause = error.__cause__
        if not isinstance(cause, ValidationError):
            return _review(node, ReviewReason.UNUSABLE_ANSWER, "PolicyInvalid (another policy)")
        missing = "missing" in _error_types(cause)
        reason = ReviewReason.MISSING_FIELD if missing else ReviewReason.UNUSABLE_ANSWER
        return _review(node, reason, f"PolicyInvalid ({_describe(cause)})")
    if claim.statement is not None and not _has_insured_vehicle(claim.statement, policy):
        return _review(
            node,
            ReviewReason.CONTRADICTION,
            "neither plate in the statement is the insured vehicle's",
        )
    return {"policy": policy, "steps": [_step(node)]}


async def apply_rules(state: TriageState, runtime: Runtime[TriageContext]) -> TriageState:
    node, claim, facts = "apply_rules", state["claim"], state["classification"].facts
    outcome = evaluate(claim.notification, facts, state["policy"], runtime.context.rules)
    if outcome.review_reason is not None:
        detail = _describe_doubt(outcome.review_reason, claim, facts)
        return {"outcome": outcome} | _review(node, outcome.review_reason, detail)
    return {"outcome": outcome, "steps": [_step(node, f"rule {outcome.rule_id}")]}


async def retrieve_clauses(state: TriageState, runtime: Runtime[TriageContext]) -> TriageState:
    """Never sends the case to review: without clauses, the step is degraded (ADR-0008)."""
    node, wording = "retrieve_clauses", runtime.context.clauses
    query = state["classification"].search_text(state["claim"].description)
    try:
        # One more, because the rule's own clause is usually among the first ones.
        hits = await runtime.context.retriever.retrieve(query, MAX_SUPPORTING_CLAUSES + 1)
    except RetrievalError as error:
        _log_outage(node, error)
        return {"supporting_clauses": (), "steps": [_degraded(node, type(error).__name__)]}
    clauses = tuple(
        wording[hit.clause_id]
        for hit in hits
        if hit.clause_id in wording and hit.clause_id != state["outcome"].clause_id
    )[:MAX_SUPPORTING_CLAUSES]
    step = _step(node) if clauses else _degraded(node, "no usable clause")
    return {"supporting_clauses": clauses, "steps": [step]}


async def write_justification(state: TriageState, runtime: Runtime[TriageContext]) -> TriageState:
    node = "write_justification"
    notification, policy, outcome = state["claim"].notification, state["policy"], state["outcome"]
    assert outcome.verdict is not Verdict.HUMAN_REVIEW
    request = JustificationRequest(
        verdict=outcome.verdict,
        declared_claim_type=notification.declared_claim_type,
        coverage_tier=policy.coverage_tier,
        date_of_loss=notification.date_of_loss,
        valid_from=policy.valid_from,
        valid_to=policy.valid_to,
        deductible_applies=outcome.deductible_eur is not None,
        rule_clause_id=_rule_clause_id(outcome),
        supporting_ids=tuple(clause.clause_id for clause in state["supporting_clauses"]),
    )
    try:
        justification = await runtime.context.writer.write(request)
    except WriterUnavailable as error:
        _log_outage(node, error)
        return _llm_review(node, ReviewReason.SERVICE_UNAVAILABLE, error)
    except (WriterInvalidAnswer, WriterRefused) as error:
        return _llm_review(node, ReviewReason.UNUSABLE_ANSWER, error)
    return {"justification": justification.text, "steps": [_llm_step(node, justification.usage)]}


async def verify_citations(state: TriageState) -> TriageState:
    node = "verify_citations"
    check = check_citations(
        state["justification"],
        rule_clause_id=_rule_clause_id(state["outcome"]),
        supporting_ids=[clause.clause_id for clause in state["supporting_clauses"]],
    )
    if check.passed:
        return {"steps": [_step(node)]}
    problems = []
    if check.missing is not None:
        problems.append(f"not cited: {check.missing}")
    if check.not_given:
        problems.append(f"cited but not given: {', '.join(check.not_given)}")
    return _review(node, ReviewReason.FAILED_CITATION_CHECK, "; ".join(problems))


async def close_case(state: TriageState, runtime: Runtime[TriageContext]) -> TriageState:
    outcome = state["outcome"]
    result = TriageResult(
        status=ClaimStatus.CLOSED,
        verdict=outcome.verdict,
        decided_by=DecidedBy.RULES,
        cited_clauses=(runtime.context.clauses[_rule_clause_id(outcome)],),
        justification=state["justification"],
        facts=state["classification"].facts,
        deductible_eur=outcome.deductible_eur,
        cost_usd=_total_cost(state["steps"]),
    )
    return {"result": result, "steps": [_step("close_case")]}


async def send_to_review(state: TriageState) -> TriageState:
    classification = state.get("classification")
    result = TriageResult(
        status=ClaimStatus.PENDING_REVIEW,
        verdict=Verdict.HUMAN_REVIEW,
        review_reason=state["review_reason"],
        facts=classification.facts if classification else None,
        cost_usd=_total_cost(state["steps"]),
    )
    return {"result": result, "steps": [_step("send_to_review")]}


def _step(node: str, detail: str | None = None) -> Step:
    """A step that went well and called no LLM."""
    return Step(node=node, detail=detail, cost_usd=Decimal(0))


def _llm_step(node: str, usage: LlmUsage) -> Step:
    return Step(node=node, usage=usage, cost_usd=usage.cost_usd)


def _degraded(node: str, detail: str) -> Step:
    return Step(node=node, status=StepStatus.DEGRADED, detail=detail, cost_usd=Decimal(0))


def _review(
    node: str,
    reason: ReviewReason,
    detail: str,
    *,
    usage: LlmUsage | None = None,
    cost_usd: Decimal | None = Decimal(0),
) -> TriageState:
    logger.info("%s sends the case to review: %s (%s)", node, reason, detail)
    step = Step(node=node, status=StepStatus.REVIEW, detail=detail, usage=usage, cost_usd=cost_usd)
    return {"review_reason": reason, "steps": [step]}


def _llm_review(
    node: str, reason: ReviewReason, error: ClassifierError | WriterError
) -> TriageState:
    """Count what a failed call spent. If it does not say, the cost is unknown."""
    usage = error.usage
    cost_usd = None if usage is None else usage.cost_usd
    return _review(node, reason, type(error).__name__, usage=usage, cost_usd=cost_usd)


def _log_outage(node: str, error: Exception) -> None:
    """Log why a service is down. The step only names the error: the message is for us."""
    logger.warning("%s: %s: %s", node, type(error).__name__, error)


def _error_types(error: ValidationError) -> set[str]:
    return {each["type"] for each in error.errors()}


def _describe(error: ValidationError) -> str:
    """Name the fields and the types of error, never a value.

    The name of an unknown field is left out too: the sender chose it, so it can say anything.
    """
    problems = []
    for each in error.errors(include_url=False, include_context=False, include_input=False):
        unknown = each["type"] in _UNKNOWN_FIELD
        path = ".".join(str(part) for part in (each["loc"][:-1] if unknown else each["loc"]))
        problem = "unknown field" if unknown else each["type"]
        problems.append(f"{path}: {problem}" if path else problem)
    return "; ".join(dict.fromkeys(problems))


def _has_insured_vehicle(statement: AccidentStatement, policy: Policy) -> bool:
    plates = (statement.vehicle_a.licence_plate, statement.vehicle_b.licence_plate)
    return policy.vehicle.licence_plate in plates


def _describe_doubt(reason: ReviewReason, claim: Claim, facts: ClaimFacts) -> str:
    """Say why the rules engine gave no verdict. The texts of the contradictions are in `facts`."""
    if reason is ReviewReason.CLAIM_TYPE_MISMATCH:
        described = facts.classified_claim_type or "none in scope"
        return f"declared {claim.notification.declared_claim_type}, described {described}"
    if reason is ReviewReason.CONTRADICTION:
        return f"contradictions found: {len(facts.contradictions)}"
    if reason is ReviewReason.POSSIBLE_EXCLUSION:
        return f"signals found: {', '.join(facts.exclusion_signals)}"
    return "no rule applies"


def _total_cost(steps: Iterable[Step]) -> Decimal | None:
    """Add up the steps. One unknown cost makes the total unknown: a partial sum looks real."""
    total = Decimal(0)
    for step in steps:
        if step.cost_usd is None:
            return None
        total += step.cost_usd
    return total


def _rule_clause_id(outcome: RuleOutcome) -> ClauseId:
    assert outcome.clause_id is not None, "RuleOutcome requires it when a rule decides"
    return outcome.clause_id
