"""The deterministic citation check: the rule's clause must be named, and nothing not given."""

from pathlib import Path

import pytest

from claims_assistant.domain import CitationCheck, check_citations, parse_policy_wording

WORDING_PATH = Path("data/policy_wording/condiciones-generales-auto.md")
RULE = "3.1.1"
SUPPORTING = ("5.2.1",)


def check(text: str) -> CitationCheck:
    return check_citations(text, rule_clause_id=RULE, supporting_ids=SUPPORTING)


@pytest.mark.parametrize(
    "text",
    [
        "Cubierto según la cláusula 3.1.1 de las condiciones generales.",
        "Cubierto según la cláusula 3.1.1. La cláusula 5.2.1 excluye los efectos personales.",
        "Se aplica la cláusula 3.1.1.",
        "Se aplica la cláusula 3.1.1.La póliza está en vigor.",
        "Se aplica la cláusula 3.1.1",
        "Según la 3.1.1, está cubierto.",
        "Está cubierto (3.1.1).",
        "Está cubierto («3.1.1»).",
        "Está cubierto por la **3.1.1**",
        "3.1.1\nCubierto.",
    ],
)
def test_passes_when_only_given_clauses_are_named(text: str) -> None:
    result = check(text)

    assert result == CitationCheck(missing=None, not_given=())
    assert result.passed


@pytest.mark.parametrize(
    "text", ["", "Está cubierto.", "Según la cláusula 5.2.1, no se pagan las maletas."]
)
def test_fails_when_the_rules_clause_is_not_named(text: str) -> None:
    result = check(text)

    assert result == CitationCheck(missing="3.1.1", not_given=())
    assert not result.passed


@pytest.mark.parametrize("other", ["3.1.10", "13.1.1", "3.1.1.2", "1.3.1.1", "03.1.1"])
def test_an_id_that_contains_the_rules_clause_is_another_id(other: str) -> None:
    result = check(f"Cubierto según la cláusula {other}.")

    assert result == CitationCheck(missing="3.1.1", not_given=(other,))


def test_an_id_that_is_the_start_of_the_rules_clause_is_another_id() -> None:
    result = check_citations("Según la 3.1.1.", rule_clause_id="3.1.10", supporting_ids=())

    assert result == CitationCheck(missing="3.1.10", not_given=("3.1.1",))


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("Según la 3.1.1 y la 4.1.1.", ("4.1.1",)),
        ("Según la 3.1.1, en vigor el 12.05.2026.", ("12.05.2026",)),
        ("Según la 3.1.1, hasta 50.000.000 de euros.", ("50.000.000",)),
        ("Según las cláusulas 3.1.1-3.1.3.", ("3.1.3",)),
        ("Según la 6.1.1, la 3.1.1, la 4.1.1 y otra vez la 6.1.1.", ("6.1.1", "4.1.1")),
    ],
    ids=["clause", "date-with-dots", "amount-with-dots", "range", "repeated"],
)
def test_fails_when_something_not_given_looks_like_a_clause(
    text: str, found: tuple[str, ...]
) -> None:
    result = check(text)

    assert result == CitationCheck(missing=None, not_given=found)
    assert not result.passed


@pytest.mark.parametrize(
    "number", ["12 de mayo de 2026", "2026-05-12", "12/05/2026", "1.500 euros", "24:00", "3,5"]
)
def test_other_numbers_are_not_clauses(number: str) -> None:
    assert check(f"Según la cláusula 3.1.1. Dato: {number}.").passed


def test_a_clause_named_inside_a_given_clause_was_not_given() -> None:
    """The real 5.2.1 sends the reader to 5.1.3. Repeating that needs 5.1.3 to be given too."""
    wording = parse_policy_wording(WORDING_PATH.read_text(encoding="utf-8"))
    clause = next(clause for clause in wording if clause.clause_id == "5.2.1")
    assert "5.1.3" in clause.text
    text = f"Cubierto según la cláusula 3.1.1. La cláusula 5.2.1 dice: «{clause.text}»"

    assert check(text) == CitationCheck(missing=None, not_given=("5.1.3",))
    assert check_citations(text, rule_clause_id=RULE, supporting_ids=("5.2.1", "5.1.3")).passed


@pytest.mark.parametrize("reference", ["el apartado 5.1", "el capítulo 5", "la cláusula 5. 1. 3"])
def test_known_limit_sections_and_spaced_ids_are_not_seen(reference: str) -> None:
    """Accepted: the writer's prompt forbids them. This records the limit, it is not a goal."""
    assert check(f"Según la cláusula 3.1.1 y {reference}.").passed
