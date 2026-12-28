"""Writer double: returns what the test gives it, or raises it. No LLM."""

from claims_assistant.adapters.writer import Justification, JustificationRequest, WriterError
from tests.fakes.classifier import NO_COST


class FakeJustificationWriter:
    """Without a result, it writes a text that names the rule's clause and passes the check."""

    def __init__(self, result: str | Justification | WriterError | None = None) -> None:
        self._result = result
        self.calls: list[JustificationRequest] = []

    async def write(self, request: JustificationRequest) -> Justification:
        self.calls.append(request)
        result = self._result
        if isinstance(result, WriterError):
            raise result
        if isinstance(result, Justification):
            return result
        text = result or f"Justificación de prueba según la cláusula {request.rule_clause_id}."
        return Justification(text=text, usage=NO_COST)
