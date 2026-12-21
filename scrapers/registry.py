"""Which scrapers exist, by category and source name."""

from __future__ import annotations

from scrapers.automobile.cardekho import CarDekhoScraper
from scrapers.automobile.cars24 import Cars24Scraper
from scrapers.automobile.spinny import SpinnyScraper
from scrapers.core.base import BaseScraper
from scrapers.motorcycle.bikedekho import BikeDekhoScraper
from scrapers.motorcycle.bikewale import BikeWaleScraper
from scrapers.motorcycle.droom import DroomScraper

SCRAPERS: dict[str, dict[str, type[BaseScraper]]] = {
    "automobile": {
        Cars24Scraper.source: Cars24Scraper,
        CarDekhoScraper.source: CarDekhoScraper,
        SpinnyScraper.source: SpinnyScraper,
    },
    "motorcycle": {
        BikeWaleScraper.source: BikeWaleScraper,
        BikeDekhoScraper.source: BikeDekhoScraper,
        DroomScraper.source: DroomScraper,
    },
}


def scrapers_for(category: str, source: str | None = None) -> dict[str, type[BaseScraper]]:
    """Scrapers for a category, optionally just one source. Empty if none match."""
    available = SCRAPERS.get(category, {})
    if source:
        return {source: available[source]} if source in available else {}
    return dict(available)
