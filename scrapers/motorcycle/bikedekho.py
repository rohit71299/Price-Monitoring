"""BikeDekho used-bike listings (https://www.bikedekho.com).

Uses the JSON API behind the site's used-bike pages:
    GET https://api.bikedekho.com/v1/pwa/getUsedBikeFilter?searchstring=...

The search is a slug such as "used-royal-enfield+bikes+in+delhi"; the API
echoes back the part it understood, which is checked (an unknown make or city
is dropped silently). The API filters by make and city only, so results are
filtered here by the query's model words. Pages hold 20 bikes; the next page
starts at the response's `from`.

CLI (from the repo root):
    python -m scrapers.motorcycle.bikedekho "Honda Activa" Delhi
"""

from __future__ import annotations

import logging
import re
import sys
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urljoin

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

API_URL = "https://api.bikedekho.com/v1/pwa/getUsedBikeFilter"
SITE_URL = "https://www.bikedekho.com/"
MAX_PAGES = 15  # make-wide searches are filtered by model; don't read thousands

CITY_SLUGS = {"bengaluru": "bangalore", "gurugram": "gurgaon"}


def make_slug(make: str) -> str:
    """'Royal Enfield' -> 'royal-enfield'."""
    return re.sub(r"[^a-z0-9]+", "-", make.lower()).strip("-")


def city_slug(city: str | None) -> str:
    name = canonical_city(city)
    return CITY_SLUGS.get(name, name.replace(" ", "-")) if name else ""


def search_string(make: str, city: str | None) -> str:
    """('Royal Enfield', 'Delhi') -> 'used-royal-enfield+bikes+in+delhi'.

    No city means '+in+india': without it BikeDekho also drops the make.
    """
    return f"used-{make_slug(make)}+bikes+in+{city_slug(city) or 'india'}"


def check_understood(sent: str, echoed: str | None, make: str, city: str | None) -> None:
    """Raise ValueError if BikeDekho dropped the make or the city from the search."""
    echoed = (echoed or "").lstrip("/")
    sent_make, _, sent_city = sent.partition("+in+")
    echoed_make, _, echoed_city = echoed.partition("+in+")
    if sent_make != echoed_make:
        raise ValueError(f"BikeDekho did not recognise the make {make!r}")
    if sent_city and echoed_city != sent_city:
        raise ValueError(f"BikeDekho did not recognise the city {city!r}")


_LINK_CITY_RE = re.compile(r"-bikes-([a-z-]+)_[0-9a-z]+\.htm$")


def _city(bike: dict[str, Any]) -> str | None:
    """The bike's city; all-India results say "India", so read it from the link then."""
    city = bike.get("city")
    if city and city.lower() != "india":
        return city
    match = _LINK_CITY_RE.search(bike.get("vlink") or "")
    return match.group(1).replace("-", " ").title() if match else None


def parse_bike(bike: dict[str, Any], scraped_at: datetime) -> Listing | None:
    """Map one element of `data.cars` (BikeDekho reuses CarDekho's shape) to a Listing."""
    price = to_int(bike.get("p_numeric") or bike.get("pu"))
    link = bike.get("vlink")
    if not price or not link:
        return None
    year = to_int(bike.get("myear"))
    name = " ".join(str(bike.get("vid") or bike.get("model") or "").split())
    title = " ".join(str(p) for p in (year, name) if p)
    attributes = {
        "id": bike.get("ucid") or bike.get("sid"),
        "make": bike.get("oem"),
        "model": bike.get("model"),
        "variant": " ".join(str(bike.get("dvn") or "").split()) or None,
        "year": year,
        "odometer_km": to_int(bike.get("km")),
        "owners": owners_from_text(bike.get("owner")),
        "fuel_type": bike.get("ft"),
        "body_type": bike.get("bt"),
    }
    return Listing(
        category=CATEGORY,
        source=BikeDekhoScraper.source,
        title=title,
        price=price,
        url=urljoin(SITE_URL, link),
        image_url=bike.get("pi") or None,
        city=_city(bike),
        pincode=None,
        attributes={k: v for k, v in attributes.items() if v not in (None, "")},
        scraped_at=scraped_at,
    )


class BikeDekhoScraper(BaseScraper):
    source = "bikedekho"

    def search(
        self,
        query: str,
        city: str | None = None,
        pincode: str | None = None,
        *,
        limit: int = 60,
    ) -> list[Listing]:
        """`query` is a make plus optional model ("Honda Activa")."""
        if pincode:
            log.info("bikedekho searches by city only; ignoring pincode %s", pincode)
        bike = parse_query(query)
        if bike is None:
            raise ValueError(f"BikeDekho: unknown bike make in {query!r}")
        search = search_string(bike.make, city)
        scraped_at = datetime.now(UTC)
        found: dict[str, Listing] = {}
        pagefrom = ""
        for page in range(MAX_PAGES):
            data = self._fetch(search, pagefrom)
            if page == 0:
                check_understood(search, data.get("url"), bike.make, city)
            bikes = data.get("cars") or []
            for item in bikes:
                listing = parse_bike(item, scraped_at)
                if listing and bike.matches(item.get("model"), item.get("vid")):
                    found.setdefault(listing.url, listing)
            next_from = data.get("from")
            if (
                len(found) >= limit
                or not bikes
                or not isinstance(next_from, int)
                or next_from >= (data.get("count") or 0)
                or str(next_from) == pagefrom
            ):
                break
            pagefrom = str(next_from)
        return list(found.values())[:limit]

    def _fetch(self, search: str, pagefrom: str) -> dict[str, Any]:
        resp = self.http.get(
            API_URL,
            params={"_format": "json", "searchstring": search, "pagefrom": pagefrom,
                    "regionId": "0"},
            headers={
                "accept": "application/json, text/plain, */*",
                "origin": "https://www.bikedekho.com",
                "referer": SITE_URL,
                "sec-fetch-dest": "empty",
                "sec-fetch-mode": "cors",
                "sec-fetch-site": "same-site",
            },
        )
        payload = resp.json()
        if payload.get("status") is False:
            raise RuntimeError(f"BikeDekho API error: {payload.get('message')}")
        return payload.get("data") or {}


def main(argv: list[str] | None = None) -> int:
    return run_cli(
        lambda: BikeDekhoScraper(),
        prog="python -m scrapers.motorcycle.bikedekho",
        description="Search BikeDekho used-bike listings.",
        argv=argv,
    )


if __name__ == "__main__":
    sys.exit(main())
