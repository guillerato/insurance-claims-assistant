"""Checks on the real policy wording file. The parser itself is tested in `tests/domain/`."""

import re
from pathlib import Path

import pytest

from claims_assistant.domain import Clause, parse_policy_wording

WORDING_PATH = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "policy_wording"
    / "condiciones-generales-auto.md"
)

# Clauses the coverage rules (#6) will cite, with the title each one must keep.
CLAUSES_BEHIND_VERDICTS = {
    "2.2.2": "Garantías no incluidas en la modalidad Terceros",
    "2.3.2": "Garantías no incluidas en la modalidad Terceros Ampliado",
    "2.5.2": "Siniestros fuera del periodo de vigencia",
    "3.1.1": "Daños propios por colisión con otro vehículo",
    "4.1.1": "Rotura de lunas",
    "5.1.1": "Robo del vehículo y de sus piezas fijas",
    "6.1.1": "Daños por granizo",
}


@pytest.fixture(scope="module")
def clauses() -> list[Clause]:
    return parse_policy_wording(WORDING_PATH.read_text(encoding="utf-8"))


def test_wording_parses_with_unique_clause_ids(clauses: list[Clause]) -> None:
    ids = [clause.clause_id for clause in clauses]

    assert len(set(ids)) == len(ids)


def test_wording_has_between_100_and_120_clauses(clauses: list[Clause]) -> None:
    assert 100 <= len(clauses) <= 120


def test_clause_titles_are_unique(clauses: list[Clause]) -> None:
    titles = [clause.title for clause in clauses]

    assert len(set(titles)) == len(titles)


@pytest.mark.parametrize(("clause_id", "title"), CLAUSES_BEHIND_VERDICTS.items())
def test_clauses_that_back_verdicts_exist(
    clauses: list[Clause], clause_id: str, title: str
) -> None:
    assert {clause.clause_id: clause.title for clause in clauses}.get(clause_id) == title


@pytest.mark.parametrize("clause_id", CLAUSES_BEHIND_VERDICTS)
def test_clauses_that_back_verdicts_mention_no_other_clause(
    clauses: list[Clause], clause_id: str
) -> None:
    """The justification may only name the clauses it was given, and it could copy this one."""
    text = next(clause.text for clause in clauses if clause.clause_id == clause_id)

    assert re.findall(r"\d+(?:\.\d+)+", text) == []


def test_every_clause_id_mentioned_in_the_text_exists(clauses: list[Clause]) -> None:
    """Also catches amounts such as 50.000.000, which would read as a clause ID."""
    ids = {clause.clause_id for clause in clauses}
    unknown = {
        (clause.clause_id, mention)
        for clause in clauses
        for mention in re.findall(r"\d+(?:\.\d+){2,}", clause.text)
        if mention not in ids
    }

    assert unknown == set()
