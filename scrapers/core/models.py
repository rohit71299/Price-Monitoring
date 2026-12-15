"""Data models shared by all scrapers."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any


def _utcnow() -> datetime:
    return datetime.now(UTC)


@dataclass(slots=True)
class Listing:
    """One product listing as seen on a source site at a point in time.

    `url` is the listing's identity: the same URL is the same listing.
    `price` is in whole Indian rupees (INR), not paise.
    """

    category: str
    source: str
    title: str
    price: int
    url: str
    image_url: str | None = None
    city: str | None = None
    pincode: str | None = None
    attributes: dict[str, Any] = field(default_factory=dict)
    scraped_at: datetime = field(default_factory=_utcnow)

    def __post_init__(self) -> None:
        # bool is a subclass of int; reject it explicitly.
        if not isinstance(self.price, int) or isinstance(self.price, bool):
            raise TypeError(f"price must be int rupees, got {type(self.price).__name__}")
        if self.price < 0:
            raise ValueError(f"price must be >= 0, got {self.price}")
        if not self.url:
            raise ValueError("url is required")
        if self.scraped_at.tzinfo is None:
            raise ValueError("scraped_at must be timezone-aware")
