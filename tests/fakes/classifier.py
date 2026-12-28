"""Classifier double: returns what the test gives it, or raises it. No LLM."""

from claims_assistant.adapters.classifier import Classification, ClassifierError
from claims_assistant.adapters.llm_usage import LlmUsage
from claims_assistant.domain import AccidentStatement, ClaimFacts, ClaimNotification

NO_COST = LlmUsage(model="fake", input_tokens=0, output_tokens=0, cost_usd=None)


class FakeClassifier:
    """Without a result, it finds the declared claim type and no signals."""

    def __init__(self, result: ClaimFacts | Classification | ClassifierError | None = None) -> None:
        self._result = result
        self.calls: list[tuple[ClaimNotification, str, AccidentStatement | None]] = []

    async def classify(
        self,
        notification: ClaimNotification,
        description: str,
        statement: AccidentStatement | None = None,
    ) -> Classification:
        self.calls.append((notification, description, statement))
        result = self._result
        if isinstance(result, ClassifierError):
            raise result
        if isinstance(result, Classification):
            return result
        facts = result or ClaimFacts(
            classified_claim_type=notification.declared_claim_type,
            exclusion_signals=(),
            contradictions=(),
        )
        return Classification(facts=facts, search_query=None, usage=NO_COST)
