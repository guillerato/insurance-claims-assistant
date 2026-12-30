"""Runs the graph on the sample claims with doubles, the real rules and the real policy wording."""

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from claims_assistant.adapters.classifier import Classifier
from claims_assistant.adapters.writer import JustificationWriter
from claims_assistant.agent.context import ClauseSearch, PolicyLookup, TriageContext
from claims_assistant.agent.graph import triage
from claims_assistant.agent.state import Step, StepStatus, TriageOutput
from claims_assistant.api.startup import load_coverage
from claims_assistant.config import Settings
from claims_assistant.domain import Policy
from claims_assistant.rules import CoverageRules
from tests.fakes.classifier import FakeClassifier
from tests.fakes.policy import FakePolicyLookup
from tests.fakes.retriever import FakeClauseSearch
from tests.fakes.writer import FakeJustificationWriter

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
RULES, _WORDING = load_coverage(Settings(_env_file=None))
CLAUSES = {clause.clause_id: clause for clause in _WORDING}
NOW = datetime(2026, 12, 28, 12, 0, tzinfo=UTC)

COLLISION = "collision-comprehensive-deductible"
REMOVE = object()


def raw_claim(name: str) -> dict[str, object]:
    data = json.loads((DATA_DIR / "claims" / f"{name}.json").read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def sample_policy(policy_id: str) -> Policy:
    return Policy.model_validate_json(
        (DATA_DIR / "policies" / f"{policy_id}.json").read_text(encoding="utf-8")
    )


@dataclass
class Bench:
    """By default, everything `COLLISION` needs to be closed: its policy, no signals, two clauses
    found and a correct citation.
    """

    policies: PolicyLookup = field(
        default_factory=lambda: FakePolicyLookup(sample_policy("POL-1003"))
    )
    classifier: Classifier = field(default_factory=FakeClassifier)
    retriever: ClauseSearch = field(default_factory=lambda: FakeClauseSearch(("4.1.2", "7.2.1")))
    writer: JustificationWriter = field(default_factory=FakeJustificationWriter)
    rules: CoverageRules = RULES
    now: Callable[[], datetime] = lambda: NOW

    async def run(self, claim: object) -> TriageOutput:
        context = TriageContext(
            classifier=self.classifier,
            policies=self.policies,
            rules=self.rules,
            retriever=self.retriever,
            writer=self.writer,
            clauses=CLAUSES,
            now=self.now,
        )
        return await triage(claim, context)


def collision_with(path: str, value: object) -> dict[str, object]:
    """Return the sample collision with one field changed or added, or removed with `REMOVE`."""
    claim = raw_claim(COLLISION)
    *parents, last = path.split(".")
    target = claim
    for name in parents:
        inner = target[name]
        assert isinstance(inner, dict)
        target = inner
    if value is REMOVE:
        del target[last]
    else:
        target[last] = value
    return claim


def statuses(steps: list[Step]) -> list[tuple[str, StepStatus]]:
    return [(step.node, step.status) for step in steps]


def step(output: TriageOutput, node: str) -> Step:
    (found,) = [each for each in output["steps"] if each.node == node]
    return found
