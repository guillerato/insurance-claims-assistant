import pytest

from claims_assistant.domain import Clause, parse_policy_wording

WORDING = """\
# Condiciones de prueba

Texto introductorio.

# 1. Primer capítulo

Presentación del capítulo.

## 1.1 Primera sección

### 1.1.1 Primera cláusula

Primer párrafo.

Segundo párrafo:

- un elemento
- otro elemento

### 1.1.2 Segunda cláusula

Remite a la cláusula 1.1.1.

## 1.2 Segunda sección

### 1.2.1 Tercera cláusula

Texto de la tercera.

# 10. Otro capítulo

## 10.12 Otra sección

### 10.12.3 Cuarta cláusula

Texto de la cuarta.
"""


def test_parses_id_title_and_text() -> None:
    clauses = parse_policy_wording(WORDING)

    assert [clause.clause_id for clause in clauses] == ["1.1.1", "1.1.2", "1.2.1", "10.12.3"]
    assert clauses[1] == Clause(
        clause_id="1.1.2", title="Segunda cláusula", text="Remite a la cláusula 1.1.1."
    )


def test_keeps_multiple_paragraphs_and_lists() -> None:
    clause = parse_policy_wording(WORDING)[0]

    assert clause.text == "Primer párrafo.\n\nSegundo párrafo:\n\n- un elemento\n- otro elemento"


def test_chapter_and_section_headings_are_not_clauses() -> None:
    titles = [clause.title for clause in parse_policy_wording(WORDING)]

    assert titles == ["Primera cláusula", "Segunda cláusula", "Tercera cláusula", "Cuarta cláusula"]


def test_text_stops_at_next_heading_of_any_level() -> None:
    texts = {clause.clause_id: clause.text for clause in parse_policy_wording(WORDING)}

    assert texts["1.1.2"] == "Remite a la cláusula 1.1.1."  # followed by a section
    assert texts["1.2.1"] == "Texto de la tercera."  # followed by a chapter


def test_windows_line_endings_give_the_same_clauses() -> None:
    assert parse_policy_wording(WORDING.replace("\n", "\r\n")) == parse_policy_wording(WORDING)


def test_rejects_duplicate_ids() -> None:
    text = "## 3.2 Sección\n### 3.2.1 Una\nTexto.\n### 3.2.1 Otra\nTexto."

    with pytest.raises(ValueError, match=r"line 4: duplicate clause 3\.2\.1"):
        parse_policy_wording(text)


@pytest.mark.parametrize("ending", ["", "\n \n", "\n### 3.2.2 Otra\nTexto."])
def test_rejects_clause_without_text(ending: str) -> None:
    with pytest.raises(ValueError, match=r"clause 3\.2\.1 has no text"):
        parse_policy_wording("## 3.2 Sección\n### 3.2.1 Una" + ending)


@pytest.mark.parametrize(
    "heading",
    ["### Sin número", "### 3.2 Dos niveles", "### 3.2.1.4 Cuatro niveles", "### 3.2.1"],
)
def test_rejects_clause_heading_without_valid_id(heading: str) -> None:
    with pytest.raises(ValueError, match="line 2: invalid clause heading"):
        parse_policy_wording(f"## 3.2 Sección\n{heading}\nTexto.")


@pytest.mark.parametrize(
    "heading",
    [
        "#### 3.2.1.1 Subcláusula",
        "###3.2.2 Sin espacio",
        " ### 3.2.2 Con sangría",
        "   ## 3.3 Con sangría",
        "\t### 3.2.2 Con tabulador",
    ],
)
def test_rejects_unsupported_heading(heading: str) -> None:
    text = f"## 3.2 Sección\n### 3.2.1 Una\nTexto.\n{heading}\nMás texto."

    with pytest.raises(ValueError, match="line 4: unsupported heading"):
        parse_policy_wording(text)


@pytest.mark.parametrize(
    "before", ["## 3.3 Otra sección\n", "## 3.2 Sección\n# 4. Capítulo\n", "## Sin número\n", ""]
)
def test_rejects_clause_under_the_wrong_section(before: str) -> None:
    with pytest.raises(ValueError, match=r"clause 3\.2\.1 is not under section 3\.2"):
        parse_policy_wording(f"{before}### 3.2.1 Una\nTexto.")


@pytest.mark.parametrize("text", ["", "Solo texto.", "# 1. Capítulo\n## 1.1 Sección\nTexto."])
def test_rejects_text_without_clauses(text: str) -> None:
    with pytest.raises(ValueError, match="no clauses"):
        parse_policy_wording(text)
