"""BikeWale used-bike listings (https://www.bikewale.com/used/).

A search page such as /used/royalenfield-classic-bikes-in-newdelhi/ embeds the
first results and, in `usedSearch.currentQS`, the ids it resolved the slug to
("car=11.12&city=10": make 11, model family 12, city 10). Further pages come
from the JSON API, following each response's nextPageUrl (adding vehicleType=1).

BikeWale filters by make and by model family ("Classic", "Activa"), not by a
model like "Classic 350", and an unknown model silently widens to the whole
make. So results are filtered here by the query's model words. An unknown city
widens to all of India, which is checked and rejected.

CLI (from the repo root):
    python -m scrapers.motorcycle.bikewale "Royal Enfield Classic 350" Delhi
"""

from __future__ import annotations

import json
import logging
import re
import sys
from datetime import UTC, datetime
from typing import Any
from urllib.parse import parse_qsl, urljoin

from scrapers.core.base import BaseScraper
from scrapers.core.cli import run_cli
from scrapers.core.models import Listing
from scrapers.motorcycle.common import (
    CATEGORY,
    BikeQuery,
    canonical_city,
    parse_query,
    to_int,
)

log = logging.getLogger(__name__)

SITE_URL = "https://www.bikewale.com/"
API_URL = "https://www.bikewale.com/api/stocks/"
PAGE_SIZE = 24
MAX_PAGES = 12  # make-wide searches are filtered by model; don't read thousands

# Canonical city -> BikeWale's slug where it differs from the name without spaces.
CITY_SLUGS = {"delhi": "newdelhi", "bengaluru": "bangalore", "gurugram": "gurgaon"}


def make_slug(make: str) -> str:
    """'Royal Enfield' -> 'royalenfield', 'Harley-Davidson' -> 'harleydavidson'."""
    return re.sub(r"[^a-z0-9]", "", make.lower())


def city_slug(city: str | None) -> str:
    name = canonical_city(city)
    if not name:
        return "india"
    return CITY_SLUGS.get(name, name.replace(" ", ""))


def search_path(query: BikeQuery, city: str | None, *, with_family: bool) -> str:
    """'/used/royalenfield-classic-bikes-in-newdelhi/' (family = first model word)."""
    parts = [make_slug(query.make)]
    if with_family and query.model_words:
        parts.append(re.sub(r"[^a-z0-9]", "", query.model_words[0]))
    return f"/used/{'-'.join(parts)}-bikes-in-{city_slug(city)}/"


def embedded_search(html: str) -> dict[str, Any] | None:
    """The page's `usedSearch` state, or None if the page has none (unknown make)."""
    for match in re.finditer(r"<script[^>]*>(.*?)</script>", html, re.DOTALL):
        text = re.sub(r"^window\.__[A-Z_]+__\s*=\s*", "", match.group(1).strip(), count=1)
        try:
            state = json.loads(text.rstrip(";"))
        except ValueError:
            continue
        if isinstance(state, dict) and isinstance(state.get("usedSearch"), dict):
            return state["usedSearch"]
    return None


def parse_stock(stock: dict[str, Any], scraped_at: datetime) -> Listing | None:
    """Map one element of `stocks` to a Listing (None if unusable)."""
    price = to_int(stock.get("priceNumeric") or stock.get("price"))
    path = stock.get("url")
    if not price or not path:
        return None
    make, model, version = stock.get("makeName"), stock.get("modelName"), stock.get("versionName")
    year = to_int(stock.get("makeYear"))
    title = " ".join(str(p).strip() for p in (year, make, model, version) if p)
    images = stock.get("stockImages") or []
    image = stock.get("imageUrl") or (images[0] if images and isinstance(images[0], str) else None)
    attributes = {
        "stock_id": stock.get("stockId"),
        "make": make,
        "model": model,
        "variant": version,
        "year": year,
        "odometer_km": to_int(stock.get("kmNumeric") or stock.get("km")),
        "owners": to_int(stock.get("ownersId")),
        "fuel_type": stock.get("fuel"),
        "seller_type": {1: "Dealer", 2: "Individual"}.get(stock.get("sellerType")),
    }
    return Listing(
        category=CATEGORY,
        source=BikeWaleScraper.source,
        title=title,
        price=price,
        url=urljoin(SITE_URL, path),
        image_url=image or None,
        city=stock.get("cityName") or None,
        pincode=None,
        attributes={k: v for k, v in attributes.items() if v not in (None, "")},
        scraped_at=scraped_at,
    )


class BikeWaleScraper(BaseScraper):
    source = "bikewale"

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
            log.info("bikewale searches by city only; ignoring pincode %s", pincode)
        bike = parse_query(query)
        if bike is None:
            raise ValueError(f"BikeWale: unknown bike make in {query!r}")
        qs = self._resolve(bike, city)
        scraped_at = datetime.now(UTC)
        found: dict[str, Listing] = {}
        # Page 1 from the ids; later pages only via the API's own nextPageUrl,
        # whose counters (lcr, stockfetched) are what make the next page differ.
        url: str | None = API_URL
        params: dict[str, str] | None = {**qs, "pn": "1", "ps": str(PAGE_SIZE), "sc": "-1",
                                          "so": "-1"}
        for _ in range(MAX_PAGES):
            if url is None or len(found) >= limit:
                break
            data = self.http.get(url, params=params, headers=self._api_headers()).json()
            stocks = data.get("stocks") or []
            for stock in stocks:
                listing = parse_stock(stock, scraped_at)
                if listing and bike.matches(stock.get("modelName"), stock.get("versionName")):
                    found.setdefault(listing.url, listing)
            next_url = data.get("nextPageUrl")
            url = urljoin(SITE_URL, next_url) if stocks and next_url else None
            params = {"vehicleType": "1"}  # nextPageUrl leaves it out; the API defaults to cars
        return list(found.values())[:limit]

    def _resolve(self, bike: BikeQuery, city: str | None) -> dict[str, str]:
        """BikeWale's ids for the make (and model family) and city, from its search page."""
        for with_family in (True, False) if bike.model_words else (False,):
            html = self.http.get(urljoin(SITE_URL, search_path(bike, city, with_family=with_family)),
                                 headers=self._page_headers()).text
            state = embedded_search(html)
            if state is None:
                continue
            qs = dict(parse_qsl(state.get("currentQS") or ""))
            if "car" not in qs:
                continue
            if canonical_city(city) and "city" not in qs:
                raise ValueError(f"BikeWale did not recognise the city {city!r}")
            qs["vehicleType"] = "1"  # bikes; the API defaults to cars
            return qs
        raise ValueError(f"BikeWale did not recognise the bike {bike.make!r}")

    @staticmethod
    def _page_headers() -> dict[str, str]:
        return {
            "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "sec-fetch-dest": "document",
            "sec-fetch-mode": "navigate",
            "sec-fetch-site": "none",
        }

    @staticmethod
    def _api_headers() -> dict[str, str]:
        return {
            "accept": "application/json, text/plain, */*",
            "referer": SITE_URL,
            "sec-fetch-dest": "empty",
            "sec-fetch-mode": "cors",
            "sec-fetch-site": "same-origin",
        }


def main(argv: list[str] | None = None) -> int:
    return run_cli(
        lambda: BikeWaleScraper(),
        prog="python -m scrapers.motorcycle.bikewale",
        description="Search BikeWale used-bike listings.",
        argv=argv,
    )


if __name__ == "__main__":
    sys.exit(main())
