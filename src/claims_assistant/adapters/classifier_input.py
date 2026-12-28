"""What a classifier is told about a claim. Everything it returns leaves the app for an LLM.

The policy ID, the licence plates and the names of drivers and insurers are left out: comparing the
description with the rest of the claim does not need them. Anything that looks like a current
Spanish plate is also masked inside free text.

Known limit: names inside free text are sent as they are. Masking the drivers' names would also hide
useful words, such as the make of the car when a driver is called Mercedes. Foreign plates and
Spanish ones from before 2000 are not recognised either. "2019 BMW" is masked, because it could be a
real plate, so a year written before that make hides it. "1234 kms" is not, because it is more
likely a distance: a plate in lower case that ends like a unit is sent.
"""

import json
import re

from claims_assistant.domain import AccidentStatement, ClaimNotification, StatementVehicle

# Units that people write after a number. Only in lower case: in capitals they look like a plate.
_UNIT = r"(?-i:hrs|kms|rpm|mts|grs|kgs)(?!\w)"
_PLATE = re.compile(
    rf"(?<!\w)[0-9]{{4}}\s?-?\s?(?!{_UNIT})[BCDFGHJKLMNPRSTVWXYZ]{{3}}(?!\w)", re.IGNORECASE
)
_MASK = "[matrícula]"


def claim_as_json(
    notification: ClaimNotification,
    description: str,
    statement: AccidentStatement | None = None,
) -> str:
    """Return the claim as one JSON object.

    JSON escapes quotes and line breaks, so a description cannot end its own field and pass for
    another one or for an instruction. The statement's date is left out because `Claim` already
    requires it to match the date of loss.
    """
    claim = {
        "declared_claim_type": notification.declared_claim_type.value,
        "date_of_loss": notification.date_of_loss.isoformat(),
        "policyholder_description": _mask_plates(description),
        "accident_statement": None
        if statement is None
        else {
            "place": _mask_plates(statement.place),
            "vehicle_a": _vehicle(statement.vehicle_a),
            "vehicle_b": _vehicle(statement.vehicle_b),
        },
    }
    return json.dumps(claim, ensure_ascii=False, indent=1)


def _vehicle(vehicle: StatementVehicle) -> dict[str, str | None]:
    return {
        "make_and_model": _mask_plates(vehicle.make_and_model),
        "visible_damage": _mask_plates(vehicle.visible_damage),
        "driver_remarks": None if vehicle.remarks is None else _mask_plates(vehicle.remarks),
    }


def _mask_plates(text: str) -> str:
    return _PLATE.sub(_MASK, text)
