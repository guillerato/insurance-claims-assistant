"""The setting that stops integration tests from being skipped must not fail silently itself."""

import pytest

from tests import conftest
from tests.conftest import parse_required


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("", set()),
        ("qdrant,model", {"qdrant", "model"}),
        ("qdrant, model", {"qdrant", "model"}),
        (" qdrant ,, model ,", {"qdrant", "model"}),
    ],
)
def test_names_are_read_without_their_spaces(value: str, expected: set[str]) -> None:
    assert parse_required(value) == expected


def test_an_unknown_name_is_an_error_that_lists_the_known_ones() -> None:
    with pytest.raises(pytest.UsageError, match=r"'modle'.*model, postgres, qdrant"):
        parse_required("qdrant,modle")


@pytest.mark.parametrize(
    ("required", "outcome"),
    [
        ("", pytest.skip.Exception),
        ("model", pytest.fail.Exception),
        ("qdrant", pytest.fail.Exception),
    ],
)
def test_a_missing_requirement_fails_even_if_an_optional_one_is_missing_too(
    request: pytest.FixtureRequest,
    monkeypatch: pytest.MonkeyPatch,
    required: str,
    outcome: type[BaseException],
) -> None:
    monkeypatch.setenv("INTEGRATION_REQUIRED", required)
    monkeypatch.setattr(conftest, "_missing", lambda need: f"{need} is missing")
    request.node.add_marker(pytest.mark.integration("qdrant", "model"))

    # Catch both: a skip that got out would mark this test as skipped, not as failed.
    with pytest.raises((pytest.skip.Exception, pytest.fail.Exception)) as caught:
        conftest.pytest_runtest_setup(request.node)

    assert caught.type is outcome
    assert f"{required or 'qdrant'} is missing" in str(caught.value)
