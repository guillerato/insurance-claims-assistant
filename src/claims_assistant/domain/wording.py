"""Policy wording (condiciones generales) as numbered clauses, and its parser."""

import re
from typing import Annotated

from pydantic import StringConstraints

from claims_assistant.domain.base import DomainModel, NonBlankStr

ClauseId = Annotated[str, StringConstraints(pattern=r"^[0-9]+\.[0-9]+\.[0-9]+$")]

_HEADING = re.compile(r"(#{1,3})\s+(.+)")
_SECTION = re.compile(r"([0-9]+\.[0-9]+)\s+.+")
_CLAUSE = re.compile(r"(([0-9]+\.[0-9]+)\.[0-9]+)\s+(.+)")


class Clause(DomainModel):
    """A numbered clause, the unit that rules cite and retrieval indexes."""

    clause_id: ClauseId
    title: NonBlankStr
    text: NonBlankStr


def parse_policy_wording(text: str) -> list[Clause]:
    """Split a policy wording in Markdown into its clauses, in document order.

    Headings are `# chapter`, `## 3.2 section` and `### 3.2.1 clause`. A clause's text runs until
    the next heading. Text directly under a chapter or section belongs to no clause and is left
    out. Raises `ValueError` if the structure is wrong, so a bad wording is never half-loaded.
    """
    clauses: list[Clause] = []
    seen: set[str] = set()
    section: str | None = None
    current: tuple[str, str] | None = None  # ID and title of the open clause
    body: list[str] = []

    def close_clause() -> None:
        if current is None:
            return
        clause_id, title = current
        clause_text = "\n".join(body).strip()
        if not clause_text:
            raise ValueError(f"clause {clause_id} has no text")
        clauses.append(Clause(clause_id=clause_id, title=title, text=clause_text))

    for number, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.rstrip()
        # An indented heading is caught here too, and rejected below as unsupported.
        if not line.lstrip().startswith("#"):
            body.append(line)
            continue

        heading = _HEADING.fullmatch(line)
        if heading is None:
            raise ValueError(f"line {number}: unsupported heading {line!r}")
        close_clause()
        current = None
        body = []

        level, content = len(heading[1]), heading[2]
        if level == 1:
            section = None
        elif level == 2:
            match = _SECTION.fullmatch(content)
            section = match[1] if match else None
        else:
            match = _CLAUSE.fullmatch(content)
            if match is None:
                raise ValueError(f"line {number}: invalid clause heading {line!r}")
            clause_id, parent, title = match[1], match[2], match[3]
            if parent != section:
                raise ValueError(f"line {number}: clause {clause_id} is not under section {parent}")
            if clause_id in seen:
                raise ValueError(f"line {number}: duplicate clause {clause_id}")
            seen.add(clause_id)
            current = (clause_id, title)

    close_clause()
    if not clauses:
        raise ValueError("the policy wording has no clauses")
    return clauses
