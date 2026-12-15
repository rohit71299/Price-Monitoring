from datetime import datetime

import pytest

from scrapers.core.models import Listing


def make(**kw):
    base = {"category": "phones", "source": "example", "title": "Phone",
            "price": 19999, "url": "https://example.com/p/1"}
    return Listing(**{**base, **kw})


def test_defaults() -> None:
    listing = make()
    assert listing.attributes == {}
    assert listing.scraped_at.tzinfo is not None
    assert make().attributes is not listing.attributes


@pytest.mark.parametrize("price", [199.99, "199", True])
def test_price_must_be_int(price) -> None:
    with pytest.raises(TypeError):
        make(price=price)


def test_negative_price_rejected() -> None:
    with pytest.raises(ValueError):
        make(price=-1)


def test_naive_datetime_rejected() -> None:
    with pytest.raises(ValueError):
        make(scraped_at=datetime(2026, 1, 1))
