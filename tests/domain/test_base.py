from datetime import date, datetime

import pytest
from pydantic import TypeAdapter, ValidationError

from claims_assistant.domain.base import IsoDate

ADAPTER: TypeAdapter[date] = TypeAdapter(IsoDate)


@pytest.mark.parametrize("value", ["2026-05-10", date(2026, 5, 10)])
def test_iso_date_accepts_dates_and_iso_strings(value: object) -> None:
    assert ADAPTER.validate_python(value) == date(2026, 5, 10)


def test_iso_date_is_read_from_json() -> None:
    assert ADAPTER.validate_json('"2026-05-10"') == date(2026, 5, 10)


@pytest.mark.parametrize(
    "value",
    [
        0,
        1778544000,
        1778544000.0,
        "0",
        "1778544000",
        "",
        "2026-5-10",
        "10/05/2026",
        "2026-05-10T00:00:00",
        "2026-02-30",
        datetime(2026, 5, 10),
        None,
    ],
)
def test_iso_date_rejects_anything_else(value: object) -> None:
    with pytest.raises(ValidationError):
        ADAPTER.validate_python(value)
