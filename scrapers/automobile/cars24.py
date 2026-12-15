"""Cars24 used-car listings (https://www.cars24.com).

Uses the JSON API behind the site's listing pages:
    POST https://car-catalog-gateway-in.c24.tech/listing/v1/buy-used-car

The query is turned into the API's filter syntax ("Tata Nexon" ->
"make:=:tata;model:in:nexon"). City names are resolved to Cars24 city ids
from the `cityList` embedded in the homepage (fetched once per scraper).
Cars24 filters by city only, so `pincode` is not used for searching; each
listing's pincode comes from the hub (yard) the car is parked at, when known.

CLI (from the repo root):
    python -m scrapers.automobile.cars24 "Tata Nexon" Delhi
    python -m scrapers.automobile.cars24 "Maruti Swift" --limit 50 --json
"""

from __future__ import annotations

import json
import logging
import re
import sys
import uuid
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urljoin

from scrapers.core.base import BaseScraper
from scrapers.core.cli import run_cli
from scrapers.core.http import HttpClient
from scrapers.core.models import Listing

log = logging.getLogger(__name__)

API_URL = "https://car-catalog-gateway-in.c24.tech/listing/v1/buy-used-car"
SITE_URL = "https://www.cars24.com/"
CATEGORY = "automobile"
PAGE_SIZE = 20  # what the website requests

# Make names exactly as the API's searchFilter expects them.
MAKES = frozenset({
    "audi", "bmw", "byd", "chevrolet", "citroen", "datsun", "fiat", "force motors", "ford",
    "honda", "hyundai", "isuzu", "jaguar", "jeep", "kia", "landrover", "lexus", "mahindra",
    "mahindra renault", "maruti", "mercedes benz", "mg", "mitsubishi", "nissan", "porsche",
    "renault", "skoda", "ssangyong", "tata", "toyota", "vinfast", "volkswagen", "volvo",
})
MAKE_ALIASES = {
    "land rover": "landrover",
    "mercedes": "mercedes benz",
    "maruti suzuki": "maruti",
    "suzuki": "maruti",
    "force": "force motors",
    "vw": "volkswagen",
}
CITY_ALIASES = {
    "delhi": "new delhi",
    "bengaluru": "bangalore",
    "gurugram": "gurgaon",
    "bombay": "mumbai",
    "madras": "chennai",
    "calcutta": "kolkata",
}

_PINCODE_RE = re.compile(r"[1-9]\d{5}")
_SLUG_CITY_RE = re.compile(r"-cars-([a-z-]+)-\d+/?$")


def _norm(text: str) -> str:
    return " ".join(text.lower().replace("-", " ").split())


# --- request building -------------------------------------------------------


def build_search_filter(query: str) -> list[str]:
    """'Tata Nexon' -> ['make:=:tata;model:in:nexon']; '' -> [] (all cars)."""
    words = query.lower().split()
    if not words:
        return []
    names = {m: m for m in MAKES} | MAKE_ALIASES
    for n in range(min(3, len(words)), 0, -1):
        make = names.get(" ".join(words[:n]).replace("-", " "))
        if make:
            # ';' and ':' are separators in the filter syntax.
            model = re.sub(r"[;:]", " ", " ".join(words[n:])).strip()
            return [f"make:=:{make}" + (f";model:in:{model}" if model else "")]
    raise ValueError(
        f"no known car make at the start of {query!r}; expected one of: "
        + ", ".join(sorted(MAKES))
    )


def parse_city_list(html: str) -> dict[str, str]:
    """Map normalised city name/slug -> Cars24 city id, from a Cars24 page."""
    text = html.replace('\\"', '"')  # the list sits inside an escaped JS string
    marker = '"cityList":'
    start = text.find(marker + "[")
    if start < 0:
        raise RuntimeError("cityList not found on the Cars24 page; has the site changed?")
    cities, _ = json.JSONDecoder().raw_decode(text, start + len(marker))
    index: dict[str, str] = {}
    for city in cities:
        for key in (city.get("city_name"), city.get("city_slug")):
            if key:
                index.setdefault(_norm(key), str(city["city_id"]))
    return index


# --- response parsing -------------------------------------------------------


def _pincode(value: Any) -> str | None:
    text = str(value) if value is not None else ""
    return text if _PINCODE_RE.fullmatch(text) else None


def _city_from_url(relative_url: str) -> str | None:
    match = _SLUG_CITY_RE.search(relative_url)
    return match.group(1).replace("-", " ").title() if match else None


def parse_item(
    item: dict[str, Any],
    cities: dict[str, Any],
    hubs: dict[str, Any],
    scraped_at: datetime,
) -> Listing | None:
    """Map one element of the API's `content` array to a Listing (None if unusable)."""
    price = item.get("listingPrice")
    relative_url = item.get("cdpRelativeUrl")
    if not isinstance(price, int | float) or price <= 0 or not relative_url:
        log.debug("skipping cars24 item without price/url: %s", item.get("appointmentId"))
        return None

    city = (cities.get(str(item.get("cityId"))) or {}).get("name") or _city_from_url(relative_url)
    hub = hubs.get(str(item.get("locationId"))) or {}
    parts = (item.get("year"), item.get("carName"), item.get("variant"))
    title = " ".join(" ".join(str(part).split()) for part in parts if part)
    attributes = {
        "appointment_id": item.get("appointmentId"),
        "make": item.get("make"),
        "model": item.get("model"),
        "variant": item.get("variant"),
        "year": item.get("year"),
        "fuel_type": item.get("fuelType"),
        "transmission": (item.get("transmissionType") or {}).get("value"),
        "body_type": item.get("bodyType"),
        "odometer_km": (item.get("odometer") or {}).get("value"),
        "owners": item.get("ownership"),
        "color": item.get("color"),
        "registration_rto": item.get("cityRto"),
        "seats": item.get("seats"),
        "original_price": item.get("originalPrice"),
        "discount": item.get("discount"),
        "emi_per_month": (item.get("emiDetails") or {}).get("emiStartingValue"),
        "status": item.get("status"),
        "first_listed_at": item.get("firstListingTime"),
        "features": item.get("features"),
        "seller_type": item.get("sellerSubType"),
        "car_category": (item.get("meta") or {}).get("carCategory"),
        "locality": (item.get("address") or {}).get("locality") or hub.get("locality"),
        "hub": hub.get("displayName"),
    }
    return Listing(
        category=CATEGORY,
        source=Cars24Scraper.source,
        title=title,
        price=int(price),
        url=urljoin(item.get("cdpBaseUrl") or SITE_URL, relative_url),
        image_url=(item.get("listingImage") or {}).get("uri"),
        city=city,
        pincode=_pincode(hub.get("pincode")),
        attributes={k: v for k, v in attributes.items() if v not in (None, "", [])},
        scraped_at=scraped_at,
    )


def parse_response(data: dict[str, Any], scraped_at: datetime | None = None) -> list[Listing]:
    """Map a whole API response to Listings."""
    scraped_at = scraped_at or datetime.now(UTC)
    cities = data.get("cities") or {}
    hubs = data.get("hubs") or {}
    parsed = (parse_item(item, cities, hubs, scraped_at) for item in data.get("content") or [])
    return [listing for listing in parsed if listing is not None]


# --- scraper ----------------------------------------------------------------


class Cars24Scraper(BaseScraper):
    source = "cars24"

    def __init__(self, http: HttpClient | None = None, *, page_size: int = PAGE_SIZE) -> None:
        super().__init__(http)
        self.page_size = page_size
        # The website sends a per-visitor experiment id; use a fresh random one.
        self._experiment_id = str(uuid.uuid4())
        self._city_index: dict[str, str] | None = None

    def search(
        self,
        query: str,
        city: str | None = None,
        pincode: str | None = None,
        *,
        limit: int = 100,
    ) -> list[Listing]:
        """Search used cars. `query` is a make plus optional model ("Tata Nexon").

        `city` is a name ("Delhi", "Bengaluru") or a Cars24 city id; None means
        all of India. `pincode` is ignored: Cars24 only filters by city.
        """
        if pincode:
            log.info("cars24 filters by city only; ignoring pincode %s", pincode)
        body: dict[str, Any] = {
            "searchFilter": build_search_filter(query),
            "cityId": self.resolve_city(city) if city else "",
            "sort": "bestmatch",
            "size": self.page_size,
            "filterVersion": 4,
        }

        listings: list[Listing] = []
        cursor = None
        while len(listings) < limit:
            if cursor:
                body["searchAfter"] = cursor
            data = self.http.post(API_URL, json=body, headers=self._api_headers()).json()
            items = data.get("content") or []
            listings.extend(parse_response(data))
            next_cursor = (data.get("page") or {}).get("searchAfter")
            if len(items) < self.page_size or not next_cursor or next_cursor == cursor:
                break
            cursor = next_cursor
        return listings[:limit]

    def resolve_city(self, city: str) -> str:
        """City name, slug or numeric id -> Cars24 city id (as a string)."""
        city = city.strip()
        if city.isdigit():
            return city
        if self._city_index is None:
            self._city_index = parse_city_list(self.http.get(SITE_URL).text)
        key = _norm(city)
        key = CITY_ALIASES.get(key, key)
        try:
            return self._city_index[key]
        except KeyError:
            raise ValueError(f"unknown Cars24 city: {city!r}") from None

    def _api_headers(self) -> dict[str, str]:
        # User-Agent and sec-ch-ua come from the HttpClient's browser profile.
        return {
            "accept": "application/json, text/plain, */*",
            "content-type": "application/json",
            "origin": "https://www.cars24.com",
            "referer": SITE_URL,
            "sec-fetch-dest": "empty",
            "sec-fetch-mode": "cors",
            "sec-fetch-site": "cross-site",
            "source": "WebApp",
            "x_experiment_id": self._experiment_id,
            "x_tenant_id": "INDIA_CAR_LISTING",
        }


# --- CLI ----------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    return run_cli(
        lambda: Cars24Scraper(),
        prog="python -m scrapers.automobile.cars24",
        description="Search Cars24 used-car listings. City may also be a Cars24 city id.",
        argv=argv,
    )


if __name__ == "__main__":
    sys.exit(main())
