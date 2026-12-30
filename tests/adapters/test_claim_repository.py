"""What any `ClaimRepository` does, checked on the double and on Postgres.

The API tests trust the double, so it must behave like the real one.
"""

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from claims_assistant.adapters.claim_repository import (
    ClaimRepository,
    ClaimRepositoryError,
    StoredClaim,
)
from claims_assistant.adapters.classifier import Classification, ClassifierUnavailable
from claims_assistant.adapters.llm_usage import LlmUsage
from claims_assistant.adapters.postgres_repository import PostgresClaimRepository, create_engine
from claims_assistant.adapters.writer import Justification
from claims_assistant.domain import ClaimFacts, ClaimType, ExclusionSignal
from tests.agent.bench import COLLISION, Bench, raw_claim
from tests.fakes.claim_repository import InMemoryClaimRepository
from tests.fakes.classifier import FakeClassifier
from tests.fakes.writer import FakeJustificationWriter

pytestmark = pytest.mark.anyio

RECEIVED_AT = datetime(2026, 12, 30, 9, 30, 0, 123456, tzinfo=UTC)


@pytest.fixture(
    params=["memory", pytest.param("postgres", marks=pytest.mark.integration("postgres"))]
)
async def repository(request: pytest.FixtureRequest) -> AsyncIterator[ClaimRepository]:
    if request.param == "memory":
        yield InMemoryClaimRepository()
        return
    engine = create_engine(request.getfixturevalue("database_url"))
    try:
        yield PostgresClaimRepository(engine)
    finally:
        await engine.dispose()


def usage(model: str, cost: str) -> LlmUsage:
    return LlmUsage(model=model, input_tokens=2610, output_tokens=298, cost_usd=Decimal(cost))


def classifier(facts: ClaimFacts) -> FakeClassifier:
    return FakeClassifier(
        Classification(facts=facts, search_query=None, usage=usage("claude-haiku-5-5", "0.000410"))
    )


NO_SIGNALS = ClaimFacts(
    classified_claim_type=ClaimType.COLLISION, exclusion_signals=(), contradictions=()
)
DOUBTFUL = ClaimFacts(
    classified_claim_type=ClaimType.COLLISION,
    exclusion_signals=(ExclusionSignal.ALCOHOL_OR_DRUGS,),
    contradictions=("El parte dice que el conductor había bebido.",),
)
WRITER = FakeJustificationWriter(
    Justification(
        text="Está cubierto según la cláusula 3.1.1: «daños propios».",
        usage=usage("claude-sonnet-5-6", "0.00628"),
    )
)


async def case(bench: Bench, claim: object, received_at: datetime = RECEIVED_AT) -> StoredClaim:
    output = await bench.run(claim)
    return StoredClaim(
        claim_id=uuid4(),
        received_at=received_at,
        claim=claim,
        result=output["result"],
        steps=tuple(output["steps"]),
    )


@pytest.mark.parametrize(
    ("bench", "claim", "expected"),
    [
        pytest.param(
            Bench(classifier=classifier(NO_SIGNALS), writer=WRITER),
            raw_claim(COLLISION),
            ['"deductible_eur":"300"', '"cost_usd":"0.006690"', "2026-12-30T09:30:00.123456Z"],
            id="closed",
        ),
        pytest.param(
            Bench(classifier=classifier(DOUBTFUL)),
            raw_claim(COLLISION),
            ['"review_reason":"contradiction"', "había bebido"],
            id="review-with-signals",
        ),
        pytest.param(
            Bench(classifier=FakeClassifier(ClassifierUnavailable("down"))),
            raw_claim(COLLISION),
            ['"review_reason":"service_unavailable"', '"cost_usd":null'],
            id="unknown-cost",
        ),
        pytest.param(
            Bench(),
            {"z": [1, 2.50, True, None], "description": "Con \x00 y ñ €", "a": {"nested": "x"}},
            ['"review_reason":"missing_field"', '"facts":null', '"z":'],
            id="not-a-valid-claim",
        ),
        pytest.param(Bench(), None, ['"claim":null'], id="null"),
        pytest.param(Bench(), [], ['"claim":[]'], id="empty-list"),
    ],
)
async def test_a_case_comes_back_with_exactly_the_same_json(
    repository: ClaimRepository, bench: Bench, claim: object, expected: list[str]
) -> None:
    saved = await case(bench, claim)
    before = saved.model_dump_json()
    assert [text for text in expected if text not in before] == []

    await repository.save(saved)
    found = await repository.get(saved.claim_id)

    assert found is not None
    assert found.model_dump_json() == before


async def test_the_time_is_kept_in_utc_whatever_zone_it_had(repository: ClaimRepository) -> None:
    in_madrid = RECEIVED_AT.astimezone(timezone(timedelta(hours=1)))
    saved = await case(Bench(), {}, received_at=in_madrid)

    await repository.save(saved)
    found = await repository.get(saved.claim_id)

    assert '"received_at":"2026-12-30T09:30:00.123456Z"' in saved.model_dump_json()
    assert found == saved


async def test_each_id_gives_its_own_case(repository: ClaimRepository) -> None:
    first, second = await case(Bench(), {"n": 1}), await case(Bench(), raw_claim(COLLISION))
    await repository.save(first)
    await repository.save(second)

    assert await repository.get(first.claim_id) == first
    assert await repository.get(second.claim_id) == second


async def test_an_unknown_id_gives_none(repository: ClaimRepository) -> None:
    assert await repository.get(UUID(int=0)) is None


async def test_an_id_is_never_overwritten(repository: ClaimRepository) -> None:
    saved = await case(Bench(), raw_claim(COLLISION))
    await repository.save(saved)

    with pytest.raises(ClaimRepositoryError):
        await repository.save(saved.model_copy(update={"claim": {}}))

    assert await repository.get(saved.claim_id) == saved


@pytest.mark.parametrize("number", [float("nan"), float("inf")])
async def test_a_number_that_json_does_not_have_is_rejected(
    repository: ClaimRepository, number: float
) -> None:
    """Python reads `NaN` and `1e999`, but Postgres could not store them."""
    saved = await case(Bench(), {"n": number})

    with pytest.raises(ClaimRepositoryError):
        await repository.save(saved)

    assert await repository.get(saved.claim_id) is None


async def test_a_justification_with_a_nul_character_is_rejected(
    repository: ClaimRepository,
) -> None:
    """A Postgres `text` column cannot hold it. `Justification` rejects it, `TriageResult` not."""
    saved = await case(
        Bench(classifier=classifier(NO_SIGNALS), writer=WRITER), raw_claim(COLLISION)
    )
    result = saved.result.model_copy(update={"justification": "Cubierto seg\x00n la 3.1.1."})

    with pytest.raises(ClaimRepositoryError):
        await repository.save(saved.model_copy(update={"result": result}))

    assert await repository.get(saved.claim_id) is None


async def test_check_passes_when_the_storage_works(repository: ClaimRepository) -> None:
    await repository.check()


async def test_the_double_fails_when_asked() -> None:
    saved = await case(Bench(), {})
    repository = InMemoryClaimRepository(fails=frozenset({"check", "save", "get"}))

    with pytest.raises(ClaimRepositoryError):
        await repository.check()
    with pytest.raises(ClaimRepositoryError):
        await repository.save(saved)
    with pytest.raises(ClaimRepositoryError):
        await repository.get(saved.claim_id)
