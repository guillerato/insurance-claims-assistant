"""The figures that the hand-run check prints. No API call and no embedding model."""

from evals.check_classifier import retrieval_score


def test_the_score_counts_each_query_in_the_top_five() -> None:
    ranks: list[dict[str, int | None]] = [
        {"llm": 1, "hand": 5, "text": 6},
        {"llm": 6, "hand": 1, "text": 6},
    ]

    assert retrieval_score(ranks) == (
        "In the top 5: 1/2 with the LLM's query (0 failed calls), 2/2 by hand, "
        "0/2 with the description"
    )


def test_a_failed_call_is_a_miss_even_if_the_description_finds_the_clause() -> None:
    """In the app a failed call goes to human review, and nothing is searched."""
    ranks: list[dict[str, int | None]] = [
        {"llm": None, "hand": 1, "text": 1},
        {"llm": 2, "hand": 1, "text": 1},
        {"llm": None, "hand": 1, "text": 1},
    ]

    assert "1/3 with the LLM's query (2 failed calls)" in retrieval_score(ranks)
