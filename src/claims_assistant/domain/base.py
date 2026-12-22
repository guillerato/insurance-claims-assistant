"""Base model and field types shared by the domain models."""

import re
from datetime import date, datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, StringConstraints

# Current Spanish format: four digits and three consonants (no vowels, Ñ or Q).
_PLATE_PATTERN = re.compile(r"[0-9]{4}[BCDFGHJKLMNPRSTVWXYZ]{3}")
_ISO_DATE_PATTERN = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


class DomainModel(BaseModel):
    """Immutable model that rejects unknown fields and strips surrounding whitespace."""

    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)


def _normalise_plate(value: str) -> str:
    plate = re.sub(r"[\s-]", "", value).upper()
    if not _PLATE_PATTERN.fullmatch(plate):
        raise ValueError("licence plate must be four digits followed by three consonants")
    return plate


def _require_iso_date(value: object) -> object:
    # Pydantic would also read numbers as Unix timestamps, so 0 would become 1970-01-01.
    if isinstance(value, str) and _ISO_DATE_PATTERN.fullmatch(value):
        return value
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    raise ValueError("date must be in YYYY-MM-DD format")


NonBlankStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
LicencePlate = Annotated[str, AfterValidator(_normalise_plate)]
IsoDate = Annotated[date, BeforeValidator(_require_iso_date)]
