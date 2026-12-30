"""Policy service double: returns what the test gives it, or raises it. No HTTP."""

from claims_assistant.adapters.policy_client import PolicyServiceError
from claims_assistant.domain import Policy


class FakePolicyLookup:
    def __init__(self, result: Policy | PolicyServiceError) -> None:
        self._result = result
        self.calls: list[str] = []

    async def get_policy(self, policy_id: str) -> Policy:
        self.calls.append(policy_id)
        if isinstance(self._result, PolicyServiceError):
            raise self._result
        return self._result
