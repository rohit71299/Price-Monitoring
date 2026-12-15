import pytest

from scrapers.core.base import BaseScraper
from scrapers.core.http import HttpClient
from scrapers.core.models import Listing


class Dummy(BaseScraper):
    source = "dummy"

    def search(self, query, city=None, pincode=None):
        return [Listing(category="phones", source=self.source, title=query, price=100,
                        url=f"https://dummy.test/{query}", city=city, pincode=pincode)]


def test_subclass_search() -> None:
    with Dummy(HttpClient(min_interval=0)) as s:
        [listing] = s.search("pixel", city="Pune", pincode="411001")
    assert listing.source == "dummy" and listing.pincode == "411001"


def test_missing_source_rejected() -> None:
    class NoSource(BaseScraper):
        def search(self, query, city=None, pincode=None):
            return []

    with pytest.raises(TypeError, match="source"):
        NoSource()


def test_search_is_abstract() -> None:
    class NoSearch(BaseScraper):
        source = "x"

    with pytest.raises(TypeError):
        NoSearch()


def test_closes_only_its_own_client(monkeypatch) -> None:
    closed: list[HttpClient] = []
    monkeypatch.setattr(HttpClient, "close", lambda self: closed.append(self))

    shared = HttpClient(min_interval=0)
    Dummy(shared).close()
    assert closed == []

    owned = Dummy()
    owned.close()
    assert closed == [owned.http]
