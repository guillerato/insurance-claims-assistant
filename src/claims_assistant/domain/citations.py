"""The deterministic citation check of a justification (ADR-0003). No LLM."""

import re
from collections.abc import Collection

from claims_assistant.domain.base import DomainModel
from claims_assistant.domain.wording import ClauseId

# Three numbers or more, taken whole: in 3.1.10 there is no 3.1.1.
_ID = re.compile(r"[0-9]+(?:\.[0-9]+){2,}")


class CitationCheck(DomainModel):
    """`missing` is the rule's clause if the text does not name it.

    `not_given` has everything else that looks like a clause ID and was not given to the writer.
    """

    missing: ClauseId | None
    not_given: tuple[str, ...]

    @property
    def passed(self) -> bool:
        return self.missing is None and not self.not_given


def check_citations(
    text: str, *, rule_clause_id: ClauseId, supporting_ids: Collection[ClauseId]
) -> CitationCheck:
    """Check that `text` names the rule's clause and no clause that the writer was not given.

    A date or an amount written with two dots or more, such as 12.05.2026, counts as a clause that
    was not given. That sends a good text to review, which is the safe side.

    Known limit: a section or chapter ("apartado 5.1") and an ID written with spaces ("5. 1. 3") are
    not seen. The writer's prompt forbids both.
    """
    found = tuple(dict.fromkeys(_ID.findall(text)))
    return CitationCheck(
        missing=None if rule_clause_id in found else rule_clause_id,
        not_given=tuple(
            clause_id
            for clause_id in found
            if clause_id != rule_clause_id and clause_id not in supporting_ids
        ),
    )
