"""Writer that asks a mid-size Claude model, with structured output (ADR-0007).

`anthropic_answers` holds what is not about claims: retries, the time limit and unusable answers.
"""

import json
from collections.abc import Iterable

from anthropic import AsyncAnthropic
from anthropic.types.message_create_params import MessageCreateParamsNonStreaming

from claims_assistant.adapters.anthropic_answers import (
    AnthropicAnswers,
    LlmAnswer,
    LlmInvalidAnswer,
    LlmRefused,
    LlmUnavailable,
    schema_of,
)
from claims_assistant.adapters.writer import (
    Justification,
    JustificationRequest,
    WriterInvalidAnswer,
    WriterRefused,
    WriterUnavailable,
)
from claims_assistant.domain import Clause, ClauseId
from claims_assistant.domain.base import NonBlankStrWithoutNul

# Thinking counts too. A text of 120 words is some 300 tokens; the rest is room for thinking, and a
# cap on the cost.
MAX_TOKENS = 4096

SYSTEM_PROMPT = """\
You write the justification of a decision on a motor insurance claim for a Spanish insurer. The \
reader is the claims handler, who knows insurance and wants to check the decision quickly.

The decision is already made, by fixed rules. Explain it. Never change it, question it or say that \
it depends on something else.

The user message is one JSON object:
- `verdict`: `covered` or `not_covered`.
- `declared_claim_type`: `collision` (colisión con otro vehículo, a claim for the damage to the \
insured's own car), `glass` (lunas), `theft` (robo) or `hail` (granizo).
- `coverage_tier`: `third_party` (Terceros), `extended_third_party` (Terceros Ampliado) or \
`comprehensive` (Todo Riesgo).
- `date_of_loss`, and `policy_valid_from` and `policy_valid_to`, both included.
- `deductible_applies`: whether the policyholder pays a deductible (franquicia) on this claim.
- `rule_clause`: the clause of the policy that the decision rests on.
- `supporting_clauses`: other clauses that a search found. Some may have nothing to do with the \
case. The list can be empty.

# What to say
- Start with the verdict, and explain why `rule_clause` leads to it with this claim type, coverage \
tier and dates. Mention the dates only if they matter, as when the loss is outside the validity \
period.
- Use only the data and the clauses in the message. You have not been told what happened, so do \
not describe the accident or the damage, and do not say that an exclusion applies or does not apply.
- Use a supporting clause only if it helps to understand this decision. Using none is fine.
- If `deductible_applies` is true, say that the policy's deductible applies, without an amount. If \
it is false, do not mention deductibles.

# How to cite
- Always name `rule_clause` by its ID, as in "la cláusula X.Y.Z".
- Name only IDs that appear in a `clause_id` field of the message. The text of a clause may \
mention other clauses: never repeat those IDs.
- Do not refer to chapters or sections, and write every ID complete and without spaces.
- Write dates in words, such as "12 de mayo de 2026", never with dots or slashes. A clause ID is \
the only thing you write with dots between numbers.

# Format
One paragraph in Spanish from Spain, in plain text with no Markdown, of 120 words at most.
"""


class _Answer(LlmAnswer):
    """The JSON asked of the model."""

    justification: NonBlankStrWithoutNul


_SCHEMA = schema_of(_Answer)


class AnthropicJustificationWriter:
    """Writes with the Messages API. The caller owns `client`, `None` without an API key.

    `clauses` is the whole policy wording: the texts sent come from it, by clause ID. `timeout`
    limits a whole justification.
    """

    def __init__(
        self,
        client: AsyncAnthropic | None,
        *,
        model: str,
        clauses: Iterable[Clause],
        timeout: float = 30.0,
    ) -> None:
        self._answers = AnthropicAnswers(client, _Answer, timeout=timeout)
        self._model = model
        self._clauses = {clause.clause_id: clause for clause in clauses}

    def request(self, request: JustificationRequest) -> MessageCreateParamsNonStreaming:
        """Build the request. Public so that the evals can work out its cost before sending it.

        Raises `ValueError` if a clause is not in the policy wording. That is a bug in the caller,
        not a reason for review.
        """
        case = {
            "verdict": request.verdict.value,
            "declared_claim_type": request.declared_claim_type.value,
            "coverage_tier": request.coverage_tier.value,
            "date_of_loss": request.date_of_loss.isoformat(),
            "policy_valid_from": request.valid_from.isoformat(),
            "policy_valid_to": request.valid_to.isoformat(),
            "deductible_applies": request.deductible_applies,
            "rule_clause": self._clause(request.rule_clause_id),
            "supporting_clauses": [self._clause(each) for each in request.supporting_ids],
        }
        return {
            "model": self._model,
            "max_tokens": MAX_TOKENS,
            "thinking": {"type": "adaptive"},
            "system": SYSTEM_PROMPT,
            "messages": [
                {"role": "user", "content": json.dumps(case, ensure_ascii=False, indent=1)}
            ],
            "output_config": {
                "effort": "medium",
                "format": {"type": "json_schema", "schema": _SCHEMA},
            },
        }

    async def write(self, request: JustificationRequest) -> Justification:
        """Return the justification, or raise a `WriterError`."""
        try:
            answered = await self._answers.ask(self.request(request))
        except LlmUnavailable as error:
            raise WriterUnavailable(str(error), usage=error.usage) from error
        except LlmInvalidAnswer as error:
            raise WriterInvalidAnswer(str(error), usage=error.usage) from error
        except LlmRefused as error:
            raise WriterRefused(error.category, usage=error.usage) from error
        return Justification(text=answered.value.justification, usage=answered.usage)

    def _clause(self, clause_id: ClauseId) -> dict[str, str]:
        clause = self._clauses.get(clause_id)
        if clause is None:
            raise ValueError(f"clause {clause_id} is not in the policy wording")
        return clause.model_dump()
