import pytest

from claims_assistant.domain import ClaimType, Clause, CoverageTier, Verdict
from claims_assistant.rules import (
    CoverageRule,
    RuleConditions,
    parse_coverage_rules,
    validate_rules_against_wording,
)

RULES = """\
rules:
  - id: collision-comprehensive
    when:
      policy_in_force: true
      claim_type: collision
      coverage_tier: comprehensive
    verdict: covered
    clause_id: "3.1.1"
    deductible_applies: true

  - id: outside-validity-period
    when:
      policy_in_force: false
    verdict: not_covered
    clause_id: "2.5.2"
"""


def clause(clause_id: str) -> Clause:
    return Clause(clause_id=clause_id, title="Título", text="Texto.")


def test_parses_rules_in_document_order() -> None:
    assert parse_coverage_rules(RULES).rules == (
        CoverageRule(
            id="collision-comprehensive",
            when=RuleConditions(
                policy_in_force=True,
                claim_type=ClaimType.COLLISION,
                coverage_tier=CoverageTier.COMPREHENSIVE,
            ),
            verdict=Verdict.COVERED,
            clause_id="3.1.1",
            deductible_applies=True,
        ),
        CoverageRule(
            id="outside-validity-period",
            when=RuleConditions(policy_in_force=False),
            verdict=Verdict.NOT_COVERED,
            clause_id="2.5.2",
        ),
    )


@pytest.mark.parametrize("text", ["", "# only a comment\n", "rules:\n", "rules: []\n", "- a\n"])
def test_rejects_text_without_rules(text: str) -> None:
    with pytest.raises(ValueError, match="CoverageRules"):
        parse_coverage_rules(text)


@pytest.mark.parametrize("text", ["rules: [", "rules:\n\t- id: a\n", "rules: !!python/none x\n"])
def test_rejects_malformed_or_unsafe_yaml(text: str) -> None:
    with pytest.raises(ValueError, match="invalid YAML"):
        parse_coverage_rules(text)


@pytest.mark.parametrize(
    ("value", "cause"),
    [
        ("!!bool maybe", "KeyError: 'maybe'"),
        ("!!timestamp x", "AttributeError"),
        ("!!int x", "ValueError"),
        ("[" * 10_000, "RecursionError"),
    ],
    ids=["bool", "timestamp", "int", "too-deep"],
)
def test_rejects_yaml_that_makes_pyyaml_fail_with_its_own_error(value: str, cause: str) -> None:
    """PyYAML lets these escape as plain Python errors instead of a `YAMLError`."""
    text = RULES.replace("policy_in_force: false", f"policy_in_force: {value}")

    with pytest.raises(ValueError, match=f"^invalid YAML: {cause}"):
        parse_coverage_rules(text)


def test_rejects_a_repeated_verdict() -> None:
    """`yaml.safe_load` would keep the last one and silently turn the verdict around."""
    text = RULES.replace("verdict: covered\n", "verdict: covered\n    verdict: not_covered\n", 1)

    with pytest.raises(ValueError, match=r"(?s)invalid YAML.*duplicate key 'verdict'.*line 8"):
        parse_coverage_rules(text)


@pytest.mark.parametrize(
    ("text", "key"),
    [
        (RULES + "rules: []\n", "rules"),
        (RULES.replace("claim_type: collision", "policy_in_force: false"), "policy_in_force"),
        (RULES.replace("verdict: covered", '"id": other'), "id"),
    ],
    ids=["top-level", "nested", "quoted"],
)
def test_rejects_duplicate_keys_at_any_level(text: str, key: str) -> None:
    with pytest.raises(ValueError, match=f"duplicate key '{key}'"):
        parse_coverage_rules(text)


@pytest.mark.parametrize(
    ("old", "new", "location"),
    [
        ("claim_type: collision", "claim_tipe: collision", "rules.0.when.claim_tipe"),
        ("claim_type: collision", "claim_type: fire", "rules.0.when.claim_type"),
        ("coverage_tier: comprehensive", "coverage_tier: gold", "rules.0.when.coverage_tier"),
        ("      policy_in_force: true\n", "", "rules.0.when.policy_in_force"),
        ("policy_in_force: true", "policy_in_force: 1", "rules.0.when.policy_in_force"),
        ("verdict: covered", "verdict: human_review", "rules.0.verdict"),
        ('clause_id: "3.1.1"', 'clause_id: "3.1"', "rules.0.clause_id"),
        ("id: collision-comprehensive", 'id: ""', "rules.0.id"),
    ],
)
def test_rejects_an_invalid_field_and_says_where(old: str, new: str, location: str) -> None:
    assert old in RULES

    with pytest.raises(ValueError, match=rf"(?m)^{location}$"):
        parse_coverage_rules(RULES.replace(old, new, 1))


def test_rejects_a_deductible_on_a_rule_that_is_not_covered() -> None:
    with pytest.raises(ValueError, match="deductible_applies needs verdict covered"):
        parse_coverage_rules(RULES.replace("verdict: covered", "verdict: not_covered"))


def test_rejects_duplicate_rule_ids() -> None:
    text = RULES.replace("id: outside-validity-period", "id: collision-comprehensive")

    with pytest.raises(ValueError, match="duplicate rule id collision-comprehensive"):
        parse_coverage_rules(text)


@pytest.mark.parametrize(
    "conditions",
    [
        "{policy_in_force: true, claim_type: collision, coverage_tier: comprehensive}",
        "{policy_in_force: true, claim_type: collision}",
        "{policy_in_force: true, coverage_tier: comprehensive}",
        "{policy_in_force: true}",
    ],
)
def test_rejects_rules_that_overlap(conditions: str) -> None:
    text = RULES + (
        f'  - id: other\n    when: {conditions}\n    verdict: not_covered\n    clause_id: "2.2.2"\n'
    )

    with pytest.raises(ValueError, match="rules collision-comprehensive, other overlap"):
        parse_coverage_rules(text)


def test_accepts_rules_whose_clauses_exist() -> None:
    validate_rules_against_wording(
        parse_coverage_rules(RULES), [clause("2.5.2"), clause("3.1.1"), clause("4.1.1")]
    )


def test_rejects_every_clause_missing_from_the_wording() -> None:
    with pytest.raises(ValueError, match="missing from the policy wording") as error:
        validate_rules_against_wording(parse_coverage_rules(RULES), [clause("4.1.1")])

    assert "3.1.1 (rule collision-comprehensive)" in str(error.value)
    assert "2.5.2 (rule outside-validity-period)" in str(error.value)
