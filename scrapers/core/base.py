"""Base class every site scraper extends."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import ClassVar, Self

from scrapers.core.http import HttpClient
from scrapers.core.models import Listing


class BaseScraper(ABC):
    """One source site. Subclasses set `source` and implement `search`.

    Use `self.http` for all requests so retries, timeouts and pacing apply.
    Use as a context manager (or call close()) to release the HTTP session.
    """

    source: ClassVar[str]

    def __init__(self, http: HttpClient | None = None) -> None:
        if not getattr(type(self), "source", None):
            raise TypeError(f"{type(self).__name__} must set a non-empty `source`")
        self._owns_http = http is None
        self.http = http if http is not None else HttpClient()

    @abstractmethod
    def search(
        self, query: str, city: str | None = None, pincode: str | None = None
    ) -> list[Listing]:
        """Return listings matching `query`, near `city`/`pincode` when the site supports it.

        Contract:
        - every Listing has `source == self.source` and `price` in whole INR;
        - no results -> empty list, not an exception;
        - fetch failures propagate as scrapers.core.http.HttpError.
        """

    def close(self) -> None:
        if self._owns_http:
            self.http.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
