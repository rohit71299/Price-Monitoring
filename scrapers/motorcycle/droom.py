"""Droom used-bike listings (https://droom.in).

Droom's search page (/search?category=bike&q=...&location=...) is a Next.js
page whose listing data travels in the React Server Components payload
(`self.__next_f.push([1, "..."])` scripts). The scraper joins those chunks and
reads the `listings` array. Only the first page (24 listings) is available
without a browser, so a search returns at most 24.

Droom searches free text, so results are also checked against the query's make
and model words.

CLI (from the repo root):
    python -m scrapers.motorcycle.droom "Royal Enfield Classic 350" Delhi
"""

from __future__ import annotations

import json
import logging
import re
import sys
from datetime import UTC, datetime
from typing import Any

from scrapers.core.base import BaseScraper
from scrapers.core.cli import run_cli
from scrapers.core.models import Listing
from scrapers.motorcycle.common import (
    CATEGORY,
    canonical_city,
    owners_from_text,
    parse_query,
    to_int,
)

log = logging.getLogger(__name__)

SEARCH_URL = "https://droom.in/search"
SITE_URL = "https://droom.in"

_CHUNK_RE = re.compile(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)', re.DOTALL)


def city_slug(city: str | None) -> str:
    """Droom uses plain lowercase names ('bengaluru', 'delhi')."""
    name = canonical_city(city)
    return name.replace(" ", "-") if name else ""


def embedded_listings(html: str) -> list[dict[str, Any]]:
    """The `listings` array from the page's RSC payload ([] if there is none)."""
    payload = "".join(json.loads(f'"{chunk}"') for chunk in _CHUNK_RE.findall(html))
    decoder = json.JSONDecoder()
    for match in re.finditer(r'"listings":\[', payload):
        try:
            items, _ = decoder.raw_decode(payload, match.end() - 1)
        except ValueError:
            continue
        if items and isinstance(items[0], dict) and "selling_price" in items[0]:
            return items
    return []


def _display(text: Any) -> str | None:
    """'royal enfield' -> 'Royal Enfield' (all-caps short words like 'tvs' -> 'TVS')."""
    words = str(text or "").split()
    if not words:
        return None
    return " ".join(w.upper() if len(w) <= 3 and w.isalpha() and w in {"tvs", "ktm", "bmw"}
                    else w.capitalize() for w in words)


def parse_item(item: dict[str, Any], scraped_at: datetime) -> Listing | None:
    """Map one element of `listings` to a Listing (None if unusable or not a used bike)."""
    if item.get("category_bucket") != "bike" or item.get("condition") != "used":
        return None
    price = to_int(item.get("selling_price"))
    alias = item.get("listing_alias")
    if not price or not alias:
        return None
    year = to_int(item.get("year"))
    name = " ".join(str(item.get("product_title") or "").split())
    if year and name.endswith(f" {year}"):
        name = name[: -len(str(year)) - 1]  # "Classic 350 S ABS 2020" -> year goes first
    title = " ".join(str(p) for p in (year, name) if p)
    photos = item.get("photos") or []
    image = None
    if photos and isinstance(photos[0], dict):
        image = photos[0].get("large") or photos[0].get("original")
    locations = item.get("location") or []
    attributes = {
        "listing_id": item.get("listing_id"),
        "make": _display(item.get("make")),
        "model": _display(item.get("model")),
        "variant": _display(item.get("trim")),
        "year": year,
        "odometer_km": to_int(item.get("kms_driven")),
        "owners": owners_from_text(item.get("number_of_owners")),
        "fuel_type": _display(item.get("fuel_type")),
        "seller_type": _display(item.get("seller_type")),
    }
    return Listing(
        category=CATEGORY,
        source=DroomScraper.source,
        title=title,
        price=price,
        url=f"{SITE_URL}/product/{alias}",
        image_url=image,
        city=_display(locations[0]) if locations else None,
        pincode=None,
        attributes={k: v for k, v in attributes.items() if v not in (None, "")},
        scraped_at=scraped_at,
    )


class DroomScraper(BaseScraper):
    source = "droom"

    def search(
        self,
        query: str,
        city: str | None = None,
        pincode: str | None = None,
        *,
        limit: int = 60,
    ) -> list[Listing]:
        """`query` is a make plus optional model ("Royal Enfield Classic 350")."""
        if pincode:
            log.info("droom searches by city only; ignoring pincode %s", pincode)
        bike = parse_query(query)
        if bike is None:
            raise ValueError(f"Droom: unknown bike make in {query!r}")
        params = {"category": "bike", "q": " ".join(query.split())}
        if slug := city_slug(city):
            params["location"] = slug
        html = self.http.get(SEARCH_URL, params=params, headers={
            "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "sec-fetch-dest": "document",
            "sec-fetch-mode": "navigate",
            "sec-fetch-site": "none",
        }).text
        scraped_at = datetime.now(UTC)
        found: dict[str, Listing] = {}
        make_words = bike.make.lower().replace("-", " ")
        for item in embedded_listings(html):
            listing = parse_item(item, scraped_at)
            if listing is None:
                continue
            if make_words not in str(item.get("make") or "").lower().replace("-", " "):
                continue
            if bike.matches(item.get("model"), item.get("trim"), item.get("product_title")):
                found.setdefault(listing.url, listing)
        return list(found.values())[:limit]


def main(argv: list[str] | None = None) -> int:
    return run_cli(
        lambda: DroomScraper(),
        prog="python -m scrapers.motorcycle.droom",
        description="Search Droom used-bike listings.",
        argv=argv,
    )


if __name__ == "__main__":
    sys.exit(main())
