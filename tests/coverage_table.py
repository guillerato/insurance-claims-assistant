"""The approved coverage table: what each claim type and tier gives while the policy is in force.

Written out by hand from the policy wording, never read from `rules/coverage.yaml`, so the tests
compare the rules with an independent source.
"""

from claims_assistant.domain import ClaimType, CoverageTier, Verdict

_COLLISION, _GLASS, _THEFT, _HAIL = (
    ClaimType.COLLISION,
    ClaimType.GLASS,
    ClaimType.THEFT,
    ClaimType.HAIL,
)
_THIRD_PARTY, _EXTENDED, _COMPREHENSIVE = (
    CoverageTier.THIRD_PARTY,
    CoverageTier.EXTENDED_THIRD_PARTY,
    CoverageTier.COMPREHENSIVE,
)

IN_FORCE: dict[tuple[ClaimType, CoverageTier], tuple[Verdict, str]] = {
    (_COLLISION, _THIRD_PARTY): (Verdict.NOT_COVERED, "2.2.2"),
    (_COLLISION, _EXTENDED): (Verdict.NOT_COVERED, "2.3.2"),
    (_COLLISION, _COMPREHENSIVE): (Verdict.COVERED, "3.1.1"),
    (_GLASS, _THIRD_PARTY): (Verdict.NOT_COVERED, "2.2.2"),
    (_GLASS, _EXTENDED): (Verdict.COVERED, "4.1.1"),
    (_GLASS, _COMPREHENSIVE): (Verdict.COVERED, "4.1.1"),
    (_THEFT, _THIRD_PARTY): (Verdict.NOT_COVERED, "2.2.2"),
    (_THEFT, _EXTENDED): (Verdict.COVERED, "5.1.1"),
    (_THEFT, _COMPREHENSIVE): (Verdict.COVERED, "5.1.1"),
    (_HAIL, _THIRD_PARTY): (Verdict.NOT_COVERED, "2.2.2"),
    (_HAIL, _EXTENDED): (Verdict.COVERED, "6.1.1"),
    (_HAIL, _COMPREHENSIVE): (Verdict.COVERED, "6.1.1"),
}

OUTSIDE_VALIDITY = (Verdict.NOT_COVERED, "2.5.2")

# The only cell where the policy's deductible applies.
DEDUCTIBLE_CELL = (_COLLISION, _COMPREHENSIVE)
