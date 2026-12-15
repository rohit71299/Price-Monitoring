"""Spinny used-car listings (https://www.spinny.com).

Uses the JSON API behind the site's listing pages:
    GET https://api.spinny.com/v3/api/listing/v7/?city=...&model=...

Query handling: "Tata Nexon" -> model=nexon (the API ignores `model` when
`make` is also sent, so the make is checked on the results instead);
"Tata" -> make=tata; a query without a known make is sent as a model.
An unknown model or make simply returns no cars. An unknown city is detected
via `total_available_cars_in_city == 0` and raises ValueError.

Pagination: the response's `next` link points at an internal host, so only
its query string is reused against the public endpoint.

Price: Listing.price is the car's price before tax. Above ₹10 lakh Spinny's
`price` field adds 1% TCS; that total is kept in attributes["price_with_tax"].

CLI (from the repo root):
    python -m scrapers.automobile.spinny "Tata Nexon" Delhi
    python -m scrapers.automobile.spinny "Hyundai Grand i10 Nios" Bengaluru --json
"""

from __future__ import annotations

import logging
import re
import sys
from datetime import UTC, datetime
from typing import Any
from urllib.parse import parse_qsl, urljoin, urlsplit

from scrapers.core.base import BaseScraper
from scrapers.core.cli import run_cli
from scrapers.core.http import HttpClient
from scrapers.core.models import Listing

log = logging.getLogger(__name__)

API_URL = "https://api.spinny.com/v3/api/listing/v7/"
SITE_URL = "https://www.spinny.com/"
CATEGORY = "automobile"
PAGE_SIZE = 20

# Spinny's make keys.
MAKES = frozenset({
    "audi", "bmw", "byd", "chevrolet", "citroen", "datsun", "fiat", "force-motors", "ford",
    "honda", "hyundai", "isuzu", "jaguar", "jeep", "kia", "land-rover", "lexus", "mahindra",
    "maruti-suzuki", "mercedes-benz", "mg-motors", "mini", "mitsubishi", "nissan", "porsche",
    "renault", "skoda", "ssangyong", "tata", "toyota", "volkswagen", "volvo",
})
MAKE_ALIASES = {
    "maruti": "maruti-suzuki",
    "suzuki": "maruti-suzuki",
    "mg": "mg-motors",
    "mercedes": "mercedes-benz",
    "landrover": "land-rover",
    "force": "force-motors",
    "vw": "volkswagen",
}
CITY_ALIASES = {
    "new delhi": "delhi",
    "bengaluru": "bangalore",
    "gurugram": "gurgaon",
    "bombay": "mumbai",
    "madras": "chennai",
    "calcutta": "kolkata",
}
STATUS_FLAGS = ("sold", "booked", "on_hold", "upcoming", "waitlist_open")


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _number(value: Any) -> float | None:
    if isinstance(value, int | float) and not isinstance(value, bool) and value > 0:
        return float(value)
    return None


# --- request building -------------------------------------------------------


def parse_query(query: str) -> tuple[str | None, str | None]:
    """'Tata Nexon' -> ('tata', 'nexon'); 'Tata' -> ('tata', None); 'Nexon' -> (None, 'nexon')."""
    words = query.lower().split()
    for n in range(min(3, len(words)), 0, -1):
        key = _slug(" ".join(words[:n]))
        make = key if key in MAKES else MAKE_ALIASES.get(key)
        if make:
            return make, _slug(" ".join(words[n:])) or None
    return None, _slug(query) or None


def city_slug(city: str) -> str:
    name = " ".join(city.lower().split())
    return _slug(CITY_ALIASES.get(name, name))


def _same_make(make_key: str, display_make: str | None) -> bool:
    # "maruti-suzuki" vs "Maruti Suzuki", "mg-motors" vs "MG Motors"/"MG": compare first words.
    return _slug(display_make or "").split("-")[0] == make_key.split("-")[0]


# --- response parsing -------------------------------------------------------


def car_price(item: dict[str, Any]) -> int | None:
    """Price before TCS, in whole rupees."""
    breakdown = item.get("price_breakdown_v2") or {}
    for value in (
        breakdown.get("listing_price_without_tax"),
        (item.get("current_price_data") or {}).get("mid_listing_price"),
    ):
        if (number := _number(value)) is not None:
            return round(number)
    price = _number(item.get("price"))
    if price is None:
        return None
    tcs = _number((breakdown.get("tax_data") or {}).get("numeric_value")) or 0
    return round(price - tcs)


def _status(item: dict[str, Any]) -> str:
    return next((flag for flag in STATUS_FLAGS if item.get(flag)), "available")


def _image(item: dict[str, Any]) -> str | None:
    url = ((item.get("without_bg_image") or {}).get("file") or {}).get("absurl")
    if not url:
        return None
    return "https:" + url if url.startswith("//") else url


def parse_item(item: dict[str, Any], scraped_at: datetime) -> Listing | None:
    """Map one element of `results` to a Listing (None if unusable)."""
    price = car_price(item)
    path = item.get("permanent_url")
    if price is None or not path:
        log.debug("skipping spinny car without price/url: %s", item.get("id"))
        return None

    breakdown = item.get("price_breakdown_v2") or {}
    parts = (item.get("make_year"), item.get("make"), item.get("model"), item.get("variant"))
    title = " ".join(" ".join(str(part).split()) for part in parts if part)
    with_tax = _number(item.get("price"))
    original = _number(breakdown.get("original_price_without_tax"))
    attributes = {
        "listing_id": item.get("id"),
        "make": item.get("make"),
        "model": item.get("model"),
        "variant": item.get("variant"),
        "year": item.get("make_year"),
        "registration_year": item.get("registration_year"),
        "odometer_km": item.get("mileage"),
        "fuel_type": item.get("fuel_type"),
        "transmission": item.get("transmission"),
        "owners": item.get("no_of_owners"),
        "registration_rto": item.get("rto"),
        "color": item.get("color"),
        "body_type": item.get("body_type"),
        "hub": item.get("hub"),
        "price_with_tax": round(with_tax) if with_tax else None,
        "tcs": _number((breakdown.get("tax_data") or {}).get("numeric_value")),
        "original_price": round(original) if original else None,
        "emi_per_month": item.get("emi"),
        "procurement_category": item.get("procurement_category"),
        "max_certified": item.get("is_max_certified"),
        "status": _status(item),
        "published_at": item.get("latest_publish_date"),
    }
    if attributes["tcs"] is not None:
        attributes["tcs"] = round(attributes["tcs"])
    return Listing(
        category=CATEGORY,
        source=SpinnyScraper.source,
        title=title,
        price=price,
        url=urljoin(SITE_URL, path),
        image_url=_image(item),
        city=item.get("city") or None,
        pincode=None,
        attributes={k: v for k, v in attributes.items() if v not in (None, "", [])},
        scraped_at=scraped_at,
    )


def parse_response(data: dict[str, Any], scraped_at: datetime | None = None) -> list[Listing]:
    """Map a whole API response to Listings."""
    scraped_at = scraped_at or datetime.now(UTC)
    parsed = (parse_item(item, scraped_at) for item in data.get("results") or [])
    return [listing for listing in parsed if listing is not None]


# --- scraper ----------------------------------------------------------------


class SpinnyScraper(BaseScraper):
    source = "spinny"

    def __init__(self, http: HttpClient | None = None, *, page_size: int = PAGE_SIZE) -> None:
        super().__init__(http)
        self.page_size = page_size

    def search(
        self,
        query: str,
        city: str | None = None,
        pincode: str | None = None,
        *,
        limit: int = 100,
    ) -> list[Listing]:
        """Search used cars. `query` is a make and/or model ("Tata Nexon", "Tata", "Nexon").

        `city` is a Spinny city name ("Delhi", "Delhi NCR", "Bengaluru"); None
        means all cities. `pincode` is ignored: Spinny searches by city.
        """
        if pincode:
            log.info("spinny searches by city only; ignoring pincode %s", pincode)
        make, model = parse_query(query)
        params: dict[str, str] = {
            "product_type": "cars",
            "category": "used",
            "size": str(self.page_size),
            "page": "1",
        }
        if city:
            params["city"] = city_slug(city)
        if model:
            params["model"] = model
        elif make:
            params["make"] = make
        scraped_at = datetime.now(UTC)

        found: dict[str, Listing] = {}
        first_page = True
        while len(found) < limit:
            data = self._fetch(params)
            if first_page and city and not data.get("total_available_cars_in_city"):
                raise ValueError(f"Spinny has no cars for the city {city!r}; is the name right?")
            first_page = False

            results = data.get("results") or []
            added = 0
            for listing in parse_response(data, scraped_at):
                if make and model and not _same_make(make, listing.attributes.get("make")):
                    continue  # same model name under another make
                if listing.url not in found:
                    found[listing.url] = listing
                    added += 1

            next_url = data.get("next")
            if not results or not next_url or (added == 0 and found):
                break
            params = dict(parse_qsl(urlsplit(next_url).query, keep_blank_values=True))
        return list(found.values())[:limit]

    def _fetch(self, params: dict[str, str]) -> dict[str, Any]:
        resp = self.http.get(
            API_URL, params=params, headers=self._api_headers(), cookies={"platform": "web"}
        )
        data = resp.json()
        if data.get("is_success") is False:
            raise RuntimeError(f"Spinny API error: {data.get('status_code')}")
        return data

    @staticmethod
    def _api_headers() -> dict[str, str]:
        # User-Agent and sec-ch-ua come from the HttpClient's browser profile.
        return {
            "accept": "*/*",
            "content-type": "application/json",
            "origin": "https://www.spinny.com",
            "platform": "web",
            "procurement-category": "assured,luxury",
            "referer": SITE_URL,
            "sec-fetch-dest": "empty",
            "sec-fetch-mode": "cors",
            "sec-fetch-site": "same-site",
        }


# --- CLI ----------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    return run_cli(
        lambda: SpinnyScraper(),
        prog="python -m scrapers.automobile.spinny",
        description="Search Spinny used-car listings.",
        argv=argv,
    )


if __name__ == "__main__":
    sys.exit(main())
