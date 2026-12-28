"""The hand-run check of the writer, without calling the API: a double writes the texts."""

import pytest

from claims_assistant.adapters.writer import WriterUnavailable
from claims_assistant.api.startup import load_coverage
from claims_assistant.config import Settings
from evals.check_writer import CASES, Case, check, request_for, requests_for
from evals.paid_run import main
from tests.fakes.writer import FakeJustificationWriter

SETTINGS = Settings(_env_file=None)
RULES, _ = load_coverage(SETTINGS)


async def _never(settings: Settings, api_key: str) -> None:
    raise AssertionError("the API would have been called")


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.claim)
def test_the_engine_decides_each_case_by_the_expected_clause(case: Case) -> None:
    request = request_for(case, RULES)

    assert request.rule_clause_id == case.rule_clause_id
    assert case.rule_clause_id not in case.supporting_ids


def test_every_clause_exists_and_the_cases_differ() -> None:
    requests = requests_for(SETTINGS)  # raises if a clause is not in the wording

    assert len(requests) == len(CASES)
    assert {request_for(case, RULES).deductible_applies for case in CASES} == {True, False}
    assert {request_for(case, RULES).verdict.value for case in CASES} == {"covered", "not_covered"}


def test_without_yes_it_only_prints_the_highest_cost(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.setattr("sys.argv", ["check_writer"])

    assert main("check_writer", requests_for, _never) == 0

    printed = capsys.readouterr().out
    assert f"{len(CASES)} calls to" in printed
    assert "Nothing was called" in printed


@pytest.mark.parametrize("arguments", [[], ["--yes"]])
def test_it_never_runs_in_ci(monkeypatch: pytest.MonkeyPatch, arguments: list[str]) -> None:
    monkeypatch.setenv("CI", "true")
    monkeypatch.setattr("sys.argv", ["check_writer", *arguments])

    assert main("check_writer", requests_for, _never) == 2


@pytest.mark.anyio
async def test_a_case_shows_the_text_the_citation_check_and_the_failures(
    capsys: pytest.CaptureFixture[str],
) -> None:
    case = CASES[0]

    await check(FakeJustificationWriter(), case, RULES)
    assert "Citation check: passed" in capsys.readouterr().out

    await check(FakeJustificationWriter("Según la 9.9.9."), case, RULES)
    printed = capsys.readouterr().out
    assert "Según la 9.9.9." in printed
    assert "Citation check: FAILED: missing='3.1.1' not_given=('9.9.9',)" in printed

    await check(FakeJustificationWriter(WriterUnavailable("no answer")), case, RULES)
    assert "FAILED: WriterUnavailable: no answer" in capsys.readouterr().out
