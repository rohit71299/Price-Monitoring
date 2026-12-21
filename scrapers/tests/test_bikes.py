"""Used-bike scrapers: BikeWale, BikeDekho, Droom. No network: saved responses.

Fixtures are live responses (Royal Enfield / Classic 350, Delhi) trimmed to a
few bikes, with seller names, phone fields and coordinates removed.
"""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from scrapers.core.models import Listing
from scrapers.core.normalize import normalize_listing
from scrapers.motorcycle import bikedekho, bikewale, droom
from scrapers.motorcycle.common import owners_from_text, parse_query
from scrapers.registry import scrapers_for

FIXTURES = Path(__file__).parent / "fixtures"
BW = json.loads((FIXTURES / "bikewale_stocks.json").read_text())
BD = json.loads((FIXTURES / "bikedekho_listing.json").read_text())
DR = json.loads((FIXTURES / "droom_listings.json").read_text())
NOW = datetime(2026, 12, 21, 9, 0, tzinfo=UTC)


class Resp:
    def __init__(self, body):
        self._body = body
        self.text = body if isinstance(body, str) else json.dumps(body)

    def json(self):
        return self._body


class FakeHttp:
    def __init__(self, bodies):
        self.bodies = list(bodies)
        self.calls: list[tuple[str, dict]] = []

    def get(self, url, params=None, headers=None):
        self.calls.append((url, dict(params or {})))
        return Resp(self.bodies.pop(0))

    def close(self):
        pass


# --- common -----------------------------------------------------------------------


@pytest.mark.parametrize(("query", "make", "model"), [
    ("Royal Enfield Classic 350", "Royal Enfield", "classic 350"),
    ("RE Hunter 350", "Royal Enfield", "hunter 350"),
    ("honda activa", "Honda", "activa"),
    ("Harley Davidson X440", "Harley-Davidson", "x440"),
    ("TVS", "TVS", ""),
])
def test_parse_query(query, make, model) -> None:
    parsed = parse_query(query)
    assert parsed is not None and (parsed.make, parsed.model) == (make, model)


def test_parse_query_unknown_make() -> None:
    assert parse_query("Foo Bar 100") is None


def test_model_matching() -> None:
    q = parse_query("Royal Enfield Classic 350")
    assert q.matches("Classic 350 [2020]") and q.matches("Royal Enfield Classic 350 (2012-2021)")
    assert not q.matches("Thunderbird 350") and not q.matches("Classic 3500")
    assert parse_query("Honda Activa").matches("Activa 3G")
    assert parse_query("Yamaha FZS").matches("FZ S FI (V 2.0)")
    assert parse_query("Bajaj").matches("anything")


def test_owners_from_text() -> None:
    assert [owners_from_text(v) for v in ("First", "second owner", 3, None, "")] == [1, 2, 3, None, None]


def test_registered_under_motorcycle() -> None:
    assert set(scrapers_for("motorcycle")) == {"bikewale", "bikedekho", "droom"}


# --- BikeWale -----------------------------------------------------------------------


def search_page(qs: str) -> str:
    state = {"usedSearch": {"currentQS": qs, "stocks": [], "totalCount": 1}}
    return f"<html><script>window.__INITIAL_STATE__ = {json.dumps(state)};</script></html>"


def test_bikewale_parse_stock() -> None:
    listing = bikewale.parse_stock(BW["stocks"][0], NOW)
    assert listing.source == "bikewale" and listing.category == "motorcycle"
    assert listing.price == 200000 and listing.city == "Delhi"
    assert listing.title == "2022 Royal Enfield Classic 350 [2024-2025] " + BW["stocks"][0]["versionName"]
    assert listing.url == "https://www.bikewale.com/used/royalenfield-classic-bikes-in-delhi/hteatfax/"
    assert listing.image_url and listing.attributes["owners"] == 1
    assert "sellerName" not in json.dumps(listing.attributes)


def test_bikewale_search_resolves_ids_filters_model_and_follows_next_page() -> None:
    page2 = {"stocks": [], "nextPageUrl": None}
    http = FakeHttp([search_page("vehicleType=1&car=11&city=10"), BW, page2])
    results = bikewale.BikeWaleScraper(http).search("Royal Enfield Classic 350", "Delhi")

    assert [r.price for r in results] == [200000, 160000, 115000]  # Thunderbird filtered out
    (page_url, _), (api, first), (next_url, nxt) = http.calls
    assert page_url == "https://www.bikewale.com/used/royalenfield-classic-bikes-in-newdelhi/"
    assert api == bikewale.API_URL
    assert first == {"vehicleType": "1", "car": "11", "city": "10", "pn": "1", "ps": "24",
                     "sc": "-1", "so": "-1"}
    assert next_url.startswith("https://www.bikewale.com/api/stocks/?pn=2&") and "lcr=24" in next_url
    assert nxt == {"vehicleType": "1"}


def test_bikewale_unknown_city_and_make() -> None:
    http = FakeHttp([search_page("vehicleType=1&car=11")])  # city dropped -> all India
    with pytest.raises(ValueError, match="city 'Atlantis'"):
        bikewale.BikeWaleScraper(http).search("Royal Enfield", "Atlantis")
    http = FakeHttp(["<html>no state</html>", "<html>no state</html>"])
    with pytest.raises(ValueError, match="did not recognise"):
        bikewale.BikeWaleScraper(http).search("Hero Foo", "Delhi")
    with pytest.raises(ValueError, match="unknown bike make"):
        bikewale.BikeWaleScraper(FakeHttp([])).search("Foo Bar", "Delhi")


# --- BikeDekho ----------------------------------------------------------------------


def test_bikedekho_search_string() -> None:
    assert bikedekho.search_string("Royal Enfield", "Delhi") == "used-royal-enfield+bikes+in+delhi"
    assert bikedekho.search_string("Honda", "Bengaluru") == "used-honda+bikes+in+bangalore"
    assert bikedekho.search_string("Bajaj", None) == "used-bajaj+bikes+in+india"


def test_bikedekho_parse_and_search() -> None:
    empty = {"status": True, "data": {**BD["data"], "cars": [], "from": 40}}
    http = FakeHttp([BD, empty])
    results = bikedekho.BikeDekhoScraper(http).search("Royal Enfield Classic 350", "Delhi")
    assert [r.price for r in results] == [85000, 140000, 110000]  # Bullet filtered out
    first = results[0]
    assert first.title == "2015 " + " ".join(BD["data"]["cars"][0]["vid"].split())
    assert first.url.startswith("https://www.bikedekho.com/used-bike-details/")
    assert first.attributes["owners"] == 1 and first.attributes["odometer_km"] == 33500
    assert "phone" not in json.dumps(first.attributes)
    (_, first_page), (_, second_page) = http.calls
    assert first_page["searchstring"] == "used-royal-enfield+bikes+in+delhi"
    assert (first_page["pagefrom"], second_page["pagefrom"]) == ("", "20")


def test_bikedekho_rejects_dropped_make_or_city() -> None:
    dropped = {"status": True, "data": {"url": "/used-bikes+in+india", "cars": [], "count": 0}}
    with pytest.raises(ValueError, match="make 'Bajaj'"):
        bikedekho.BikeDekhoScraper(FakeHttp([dropped])).search("Bajaj Pulsar")
    no_city = {"status": True, "data": {"url": "/used-royal-enfield+bikes+in+india", "cars": []}}
    with pytest.raises(ValueError, match="city 'Atlantis'"):
        bikedekho.BikeDekhoScraper(FakeHttp([no_city])).search("Royal Enfield", "Atlantis")


def test_bikedekho_city_from_link_for_all_india() -> None:
    bike = {**BD["data"]["cars"][0], "city": "India"}
    assert bikedekho.parse_bike(bike, NOW).city == "Delhi"


# --- Droom ----------------------------------------------------------------------------


def rsc_page(listings) -> str:
    payload = json.dumps({"x": ["$", "div", None, {"listings": listings}]}, separators=(",", ":"))
    half = len(payload) // 2  # split across two chunks, as Next.js does
    chunks = [json.dumps(payload[:half])[1:-1], json.dumps(payload[half:])[1:-1]]
    return "".join(f'<script>self.__next_f.push([1,"{c}"])</script>' for c in chunks)


def test_droom_embedded_listings_and_parse() -> None:
    items = droom.embedded_listings(rsc_page(DR))
    assert len(items) == 3
    listing = droom.parse_item(items[0], NOW)
    assert listing.title == "2020 Royal Enfield Classic 350 S ABS"
    assert listing.price == 179996 and listing.city == "Delhi"
    assert listing.url == f"https://droom.in/product/{DR[0]['listing_alias']}"
    assert listing.attributes["make"] == "Royal Enfield" and listing.attributes["owners"] == 1


def test_droom_search_filters_make_model_and_kind() -> None:
    other_make = {**DR[1], "make": "bajaj", "model": "pulsar", "listing_alias": "b-1"}
    new_bike = {**DR[2], "condition": "new", "listing_alias": "n-1"}
    http = FakeHttp([rsc_page([DR[0], other_make, new_bike])])
    results = droom.DroomScraper(http).search("Royal Enfield Classic 350", "Delhi")
    assert [r.price for r in results] == [179996]
    url, params = http.calls[0]
    assert url == droom.SEARCH_URL
    assert params == {"category": "bike", "q": "Royal Enfield Classic 350", "location": "delhi"}


# --- normalisation -----------------------------------------------------------------------


@pytest.mark.parametrize(("model", "variant", "expected_model", "expected_variant"), [
    ("Royal Enfield Classic 350 (2012-2021)", "STD", "Classic 350", "STD"),
    ("Classic 350 [2024-2025]", "Dark", "Classic 350", "Dark"),
    ("Classic", "350 S Abs", "Classic 350", "S Abs"),  # Droom
    ("Royal Enfield Bullet 350 (2019 - 2023 )", None, "Bullet 350", None),
])
def test_bike_normalisation(model, variant, expected_model, expected_variant) -> None:
    listing = Listing(category="motorcycle", source="x", title="t", price=1, url="u",
                      attributes={"make": "Royal Enfield", "model": model, "variant": variant,
                                  "year": 2020})
    car = normalize_listing(listing)
    assert (car.make, car.model, car.variant, car.year) == (
        "Royal Enfield", expected_model, expected_variant, 2020)
    assert car.group_key == f"royalenfield:{expected_model.lower().replace(' ', '')}:2020"
