import pytest

from scrapers.core.cli import format_inr


@pytest.mark.parametrize(
    ("amount", "text"),
    [(0, "₹0"), (999, "₹999"), (1000, "₹1,000"), (640796, "₹6,40,796"),
     (12345678, "₹1,23,45,678")],
)
def test_format_inr(amount, text) -> None:
    assert format_inr(amount) == text
