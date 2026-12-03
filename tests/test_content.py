import pytest
from riskdesk.content import contains_visible_selection


@pytest.mark.parametrize(
    "markdown, selected",
    [
        ("**Concentration** is _high_ in [Apple](https://example.test).", "Concentration is high in Apple"),
        ("| Asset | Return |\n|---|---|\n| AAPL | -2.50% |", "AAPL\t-2.50%"),
        ("## Allocation\n\nUse `25%` for AAPL.\n\nNext review.", "Use 25% for AAPL.\n\nNext review."),
        ("Keep ~~old~~ weights &amp; review.", "old weights & review."),
    ],
)
def test_rendered_markdown_selection_matches_without_trusting_browser_text(markdown, selected):
    assert contains_visible_selection(markdown, selected)


def test_changed_numbers_injected_claims_and_empty_selections_fail():
    markdown = "**Loss:** -2.50% from [source](https://example.test)."
    assert not contains_visible_selection(markdown, "Loss: 2.50%")
    assert not contains_visible_selection(markdown, "Guaranteed returns")
    assert not contains_visible_selection(markdown, "  ")
