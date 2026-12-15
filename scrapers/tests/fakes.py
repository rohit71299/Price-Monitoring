"""Fake scrapers for tests."""

import threading

from scrapers.core.base import BaseScraper
from scrapers.core.models import Listing

THREADS: dict[str, set[int]] = {}


def fake(source: str, per_search: int, fail_on: str | None = None):
    class Fake(BaseScraper):
        def search(self, query, city=None, pincode=None, *, limit=100):
            THREADS.setdefault(self.source, set()).add(threading.get_ident())
            if query == fail_on:
                raise RuntimeError("site changed")
            return [Listing(category="automobile", source=self.source, title=f"2020 Tata {query}",
                            price=100 + i, url=f"https://{self.source}/{query}/{city}/{i}")
                    for i in range(min(per_search, limit))]

    Fake.source = source
    Fake.__name__ = f"Fake_{source}"
    return Fake
