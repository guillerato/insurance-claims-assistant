"""Repository double: keeps the cases in memory, or fails if the test asks for it. No database."""

import json
from uuid import UUID

from claims_assistant.adapters.claim_repository import ClaimRepositoryError, StoredClaim


class InMemoryClaimRepository:
    """`fails` has the names of the methods that raise. It can be changed at any time."""

    def __init__(self, *, fails: frozenset[str] = frozenset()) -> None:
        self.fails = fails
        self.cases: dict[UUID, StoredClaim] = {}

    async def check(self) -> None:
        self._fail_if_asked("check")

    async def save(self, case: StoredClaim) -> None:
        self._fail_if_asked("save")
        if case.claim_id in self.cases:
            raise ClaimRepositoryError("could not save a claim: the ID exists")
        try:
            json.dumps(case.claim, allow_nan=False)
        except ValueError as error:
            raise ClaimRepositoryError("could not save a claim: it is not JSON") from error
        if "\x00" in (case.result.justification or ""):
            raise ClaimRepositoryError("could not save a claim: NUL in the justification")
        self.cases[case.claim_id] = case

    async def get(self, claim_id: UUID) -> StoredClaim | None:
        self._fail_if_asked("get")
        return self.cases.get(claim_id)

    def _fail_if_asked(self, method: str) -> None:
        if method in self.fails:
            raise ClaimRepositoryError(f"could not {method} a claim: asked by the test")
