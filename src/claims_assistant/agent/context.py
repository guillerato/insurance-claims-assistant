"""What the triage graph uses but does not carry: clients, rules, policy wording and clock."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from claims_assistant.adapters.classifier import Classifier
from claims_assistant.adapters.writer import JustificationWriter
from claims_assistant.domain import Clause, ClauseId, Policy
from claims_assistant.rag.retriever import ClauseHit
from claims_assistant.rules import CoverageRules


class PolicyLookup(Protocol):
    async def get_policy(self, policy_id: str) -> Policy:
        """Return the policy, or raise a `PolicyServiceError`."""
        ...


class ClauseSearch(Protocol):
    async def retrieve(self, query: str, k: int) -> list[ClauseHit]:
        """Return the `k` clauses closest to `query`, best first, or raise a `RetrievalError`."""
        ...


@dataclass(frozen=True, kw_only=True)
class TriageContext:
    """The same for every claim. Tests put their doubles here.

    `clauses` is the whole policy wording by ID, and must be the one the writer was built with.
    `now` returns the current time with its time zone.
    """

    classifier: Classifier
    policies: PolicyLookup
    rules: CoverageRules
    retriever: ClauseSearch
    writer: JustificationWriter
    clauses: Mapping[ClauseId, Clause]
    now: Callable[[], datetime]
