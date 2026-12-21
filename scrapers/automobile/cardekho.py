"""CarDekho used-car listings (https://www.cardekho.com).

Uses the JSON API behind the site's search pages:
    GET https://listing.cardekho.com/api/v1/srp-listings?searchstring=...

The search is a URL slug: "Tata Nexon" in "Delhi" ->
"used-tata-nexon+cars+in+new-delhi". CarDekho resolves the city itself and
silently drops parts it doesn't recognise (searching for "Foo Bar" returns
every car in the city), so the slug it echoes back is checked against the one
sent. Pagination sends back the previous response's `from` and `pagination`.

Some names are a family of models on CarDekho: there is no "Maruti Alto",
only "Alto 800" and "Alto K10". When the model isn't recognised, the scraper
reads the make's used-car page, takes the model slugs that extend the one
searched for ("maruti-alto" -> "maruti-alto-800", "maruti-alto-k10"), and
searches each of them.
CarDekho returns no pincode, so `pincode` is always None.

CLI (from the repo root):
    python -m scrapers.automobile.cardekho "Tata Nexon" Delhi
    python -m scrapers.automobile.cardekho "Maruti Swift" Bengaluru --limit 50 --json
"""

from __future__ import annotations

import json
import logging
import re
import sys
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urljoin, urlsplit

from scrapers.core.base import BaseScraper
from scrapers.core.cli import run_cli
from scrapers.core.models import Listing

log = logging.getLogger(__name__)

API_URL = "https://listing.cardekho.com/api/v1/srp-listings"
SITE_URL = "https://www.cardekho.com/"
CATEGORY = "automobile"

# Spellings CarDekho doesn't recognise -> the ones it does.
MAKE_ALIASES = {
    "maruti suzuki": "maruti",
    "mercedes benz": "mercedes-benz",
    "mercedes": "mercedes-benz",
    "landrover": "land rover",
    "vw": "volkswagen",
}
# "Delhi" means New Delhi, as in the Cars24 scraper; "Delhi NCR" is the region.
CITY_ALIASES = {
    "delhi": "new delhi",
    "bengaluru": "bangalore",
    "gurugram": "gurgaon",
    "bombay": "mumbai",
    "madras": "chennai",
    "calcutta": "kolkata",
}

BASE_PARAMS = {
    "lang_code": "en",
    "regionId": "0",
    "sortby": "",
    "sortorder": "desc",
    "device": "web",
    "platform": "web",
    "showCarsOnly": "1",
}


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _to_int(value: Any) -> int | None:
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    digits = re.sub(r"\D", "", str(value or ""))
    return int(digits) if digits else None


# --- request building -------------------------------------------------------


def car_slug(query: str) -> str:
    """'Maruti Suzuki Alto' -> 'maruti-alto'."""
    car = " ".join(query.lower().split())
    for alias in sorted(MAKE_ALIASES, key=len, reverse=True):
        if car == alias or car.startswith(alias + " "):
            car = MAKE_ALIASES[alias] + car[len(alias):]
            break
    return _slug(car)


def city_slug(city: str | None) -> str:
    """'Delhi' -> 'new-delhi'; '' for no city."""
    if not city:
        return ""
    name = " ".join(city.lower().split())
    return _slug(CITY_ALIASES.get(name, name))


def search_string(car: str, city: str = "") -> str:
    """('tata-nexon', 'new-delhi') -> 'used-tata-nexon+cars+in+new-delhi'."""
    search = f"used-{car}+cars" if car else "used-cars"
    return f"{search}+in+{city}" if city else search


def build_search_string(query: str, city: str | None = None) -> str:
    """('Tata Nexon', 'Delhi') -> 'used-tata-nexon+cars+in+new-delhi'."""
    return search_string(car_slug(query), city_slug(city))


def family_slugs(html: str, car: str) -> list[str]:
    """Model slugs on a CarDekho page that extend `car` ('maruti-alto' -> 'maruti-alto-800')."""
    found = re.findall(rf"used-({re.escape(car)}-[a-z0-9-]+?)\+cars", html)
    return sorted(set(found))


class CarNotRecognised(ValueError):
    """CarDekho dropped the car from the search (it isn't one of its model names)."""


def check_understood(sent: str, echoed: str | None, query: str, city: str | None) -> None:
    """Raise ValueError if CarDekho dropped the car or the city from the search."""
    sent_car, _, sent_city = sent.partition("+in+")
    echoed_car, _, echoed_city = (echoed or "").partition("+in+")
    if sent_car != echoed_car:
        raise CarNotRecognised(f"CarDekho did not recognise the car {query!r}")
    if sent_city and not echoed_city:
        raise ValueError(f"CarDekho did not recognise the city {city!r}")


# --- response parsing -------------------------------------------------------


def parse_car(car: dict[str, Any], scraped_at: datetime) -> Listing | None:
    """Map one element of `data.cars` to a Listing (None if unusable)."""
    price = car.get("price")
    vlink = car.get("vlink")
    if not isinstance(price, int | float) or isinstance(price, bool) or price <= 0 or not vlink:
        log.debug("skipping cardekho car without price/url: %s", car.get("usedCarSkuId"))
        return None

    name = car.get("vid") or " ".join(p for p in (car.get("model"), car.get("variantName")) if p)
    title = " ".join(" ".join(str(part).split()) for part in (car.get("myear"), name) if part)
    attributes = {
        "sku_id": car.get("usedCarSkuId"),
        "used_car_id": car.get("usedCarId"),
        "make": car.get("oem"),
        "model": car.get("model"),
        "model_name": car.get("modelName"),
        "variant": car.get("variantName"),
        "year": car.get("myear"),
        "fuel_type": car.get("ft"),
        "transmission": car.get("tt"),
        "body_type": car.get("bt"),
        "odometer_km": _to_int(car.get("km")),
        "owners": car.get("owner"),
        "registration_rto": car.get("rto"),
        "locality": car.get("locality"),
        "seller_type": car.get("utype"),
        "certified": car.get("cdCertified"),
        "price_badge": car.get("aiPriceBadge"),
        "emi_per_month": _to_int((car.get("emiwidget") or {}).get("cost")),
        "active": car.get("active"),
        "sponsored": bool(car.get("adId")),
    }
    return Listing(
        category=CATEGORY,
        source=CarDekhoScraper.source,
        title=title,
        price=int(price),
        # Drop ?adId=...&adType=...: ad tracking that changes between requests.
        url=urljoin(SITE_URL, urlsplit(vlink).path),
        image_url=car.get("pi") or None,
        city=car.get("city") or None,
        pincode=None,
        attributes={k: v for k, v in attributes.items() if v not in (None, "", [])},
        scraped_at=scraped_at,
    )


def parse_response(payload: dict[str, Any], scraped_at: datetime | None = None) -> list[Listing]:
    """Map a whole API response to Listings."""
    scraped_at = scraped_at or datetime.now(UTC)
    cars = (payload.get("data") or {}).get("cars") or []
    parsed = (parse_car(car, scraped_at) for car in cars)
    return [listing for listing in parsed if listing is not None]


# --- scraper ----------------------------------------------------------------


class CarDekhoScraper(BaseScraper):
    source = "cardekho"

    def search(
        self,
        query: str,
        city: str | None = None,
        pincode: str | None = None,
        *,
        limit: int = 100,
    ) -> list[Listing]:
        """Search used cars. `query` is a make plus optional model ("Tata Nexon").

        `city` is a city name ("Delhi", "Bengaluru", "Delhi NCR"); None means all
        of India. `pincode` is ignored: CarDekho searches by city.
        """
        if pincode:
            log.info("cardekho searches by city only; ignoring pincode %s", pincode)
        car, city_part = car_slug(query), city_slug(city)
        scraped_at = datetime.now(UTC)
        try:
            return self._collect(search_string(car, city_part), query, city, limit, scraped_at)
        except CarNotRecognised:
            models = self._model_family(car, city_part)
            if not models:
                raise
        log.info("cardekho: %r is a family of models; searching %s", query, ", ".join(models))
        found: dict[str, Listing] = {}
        for i, model in enumerate(models):
            share = -(-(limit - len(found)) // (len(models) - i))  # even split of what's left
            try:
                listings = self._collect(search_string(model, city_part), query, city, share,
                                         scraped_at)
            except CarNotRecognised:
                log.info("cardekho: skipping %s, not recognised", model)
                continue
            for listing in listings:
                found.setdefault(listing.url, listing)
        return list(found.values())[:limit]

    def _collect(
        self, search: str, query: str, city: str | None, limit: int, scraped_at: datetime
    ) -> list[Listing]:
        """Page through one search string until `limit` listings or the end."""
        params = {**BASE_PARAMS, "searchstring": search, "pagefrom": "0"}
        found: dict[str, Listing] = {}  # by URL: sponsored cars can repeat across pages
        first_page = True
        while len(found) < limit:
            payload = self._fetch(params)
            data = payload.get("data") or {}
            if first_page:
                check_understood(search, data.get("url"), query, city)
                first_page = False

            cars = data.get("cars") or []
            added = 0
            for listing in parse_response(payload, scraped_at):
                if listing.url not in found:
                    found[listing.url] = listing
                    added += 1

            next_from = data.get("from")
            done = (
                not cars
                or added == 0
                or not isinstance(next_from, int)
                or next_from <= int(params["pagefrom"])
                or next_from >= (data.get("count") or 0)
            )
            if done:
                break
            params["pagefrom"] = str(next_from)
            params["pagination"] = json.dumps(data.get("pagination") or {}, separators=(",", ":"))
        return list(found.values())[:limit]

    def _model_family(self, car: str, city: str) -> list[str]:
        """Model slugs extending `car`, read from the make's used-car pages ([] if none).

        Tries the make (every shorter prefix of the slug, longest first, so
        "land-rover-range" finds "land-rover"). Each page links only its popular
        models, so the city page and the all-India page are combined.
        """
        parts = car.split("-")
        for n in range(len(parts) - 1, 0, -1):
            make = "-".join(parts[:n])
            models: set[str] = set()
            for where in dict.fromkeys((city, "")):
                html = self.http.get(urljoin(SITE_URL, search_string(make, where)),
                                     params={}, headers=self._page_headers()).text
                models.update(family_slugs(html, car))
            if models:
                return sorted(models)
        return []

    def _fetch(self, params: dict[str, str]) -> dict[str, Any]:
        resp = self.http.get(API_URL, params=params, headers=self._api_headers())
        payload = resp.json()
        if not payload.get("status"):
            raise RuntimeError(
                f"CarDekho API error: {payload.get('statusCode')} {payload.get('statusText')}"
            )
        return payload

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
        # User-Agent and sec-ch-ua come from the HttpClient's browser profile.
        return {
            "accept": "application/json, text/plain, */*",
            "origin": "https://www.cardekho.com",
            "referer": SITE_URL,
            "sec-fetch-dest": "empty",
            "sec-fetch-mode": "cors",
            "sec-fetch-site": "same-site",
            "source": "WEB",
        }


# --- CLI ----------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    return run_cli(
        lambda: CarDekhoScraper(),
        prog="python -m scrapers.automobile.cardekho",
        description="Search CarDekho used-car listings.",
        argv=argv,
    )


if __name__ == "__main__":
    sys.exit(main())
