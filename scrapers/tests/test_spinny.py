"""Spinny scraper tests. No network: the API is replaced with saved responses.

tests/fixtures/spinny_listing.json is the sample response (Mercedes C-Class,
over ₹10 lakh so TCS applies) plus a live Tata Nexon under ₹10 lakh. Long
add-on/GST breakdown lists and AI "perks" text are trimmed; `booked_for` is nulled.
"""

import copy
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from scrapers.automobile import spinny
from scrapers.automobile.spinny import (
    SpinnyScraper,
    car_price,
    city_slug,
    parse_query,
    parse_response,
)

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "spinny_listing.json").read_text())
NOW = datetime(2026, 12, 14, 9, 0, tzinfo=UTC)


# --- mapping ----------------------------------------------------------------


def test_sample_item_maps_to_listing() -> None:
    merc = parse_response(FIXTURE, NOW)[0]
    assert merc.category == "automobile"
    assert merc.source == "spinny"
    assert merc.title == "2018 Mercedes-Benz C-Class C 200 Avantgarde Edition"
    assert merc.price == 1990000  # before 1% TCS
    assert merc.url == ("https://www.spinny.com/buy-used-cars/noida/mercedes-benz/c-class/"
                        "c-200-avantgarde-edition-sector-4-2018/33032520/")
    assert merc.image_url == ("https://assets.spinny.com/sp-file-system/public/2026-11-16/"
                              "097f6fac4d0545b784657badf1854123/raw/file.JPG")
    assert merc.city == "Noida"
    assert merc.pincode is None
    assert merc.scraped_at == NOW
    assert merc.attributes == {
        "listing_id": 33032520,
        "make": "Mercedes-Benz",
        "model": "C-Class",
        "variant": "C 200 Avantgarde Edition",
        "year": 2018,
        "registration_year": 2018,
        "odometer_km": 18980,
        "fuel_type": "petrol",
        "transmission": "automatic",
        "owners": 2,
        "registration_rto": "HR26",
        "color": "silver",
        "body_type": "sedan",
        "hub": "Spinny Car Hub, Gaur City, Noida",
        "price_with_tax": 2009344,
        "tcs": 19344,
        "original_price": 2090000,
        "emi_per_month": 34217,
        "procurement_category": "luxury",
        "max_certified": False,
        "status": "available",
        "published_at": "2026-12-12 07:46:44",
    }


def test_float_price_under_10_lakh() -> None:
    nexon = parse_response(FIXTURE, NOW)[1]
    assert nexon.title == "2023 Tata Nexon XZA Plus (S)"
    assert nexon.price == 735000 and isinstance(nexon.price, int)
    assert nexon.attributes["price_with_tax"] == 735000
    assert "tcs" not in nexon.attributes
    assert nexon.attributes["odometer_km"] == 52141
    assert nexon.attributes["fuel_type"] == "petrol"
    assert nexon.attributes["owners"] == 1


def test_price_fallbacks() -> None:
    item = copy.deepcopy(FIXTURE["results"][0])
    del item["price_breakdown_v2"]["listing_price_without_tax"]
    assert car_price(item) == 1990000  # current_price_data.mid_listing_price
    del item["current_price_data"]["mid_listing_price"]
    assert car_price(item) == 1990000  # price - TCS
    item["price"] = None
    assert car_price(item) is None


@pytest.mark.parametrize(("flag", "status"), [("booked", "booked"), ("sold", "sold"),
                                              ("on_hold", "on_hold"), ("upcoming", "upcoming")])
def test_status(flag, status) -> None:
    data = copy.deepcopy(FIXTURE)
    data["results"][0][flag] = True
    assert parse_response(data, NOW)[0].attributes["status"] == status


def test_unusable_items_skipped() -> None:
    data = copy.deepcopy(FIXTURE)
    del data["results"][0]["permanent_url"]
    data["results"][1]["without_bg_image"] = None
    [only] = parse_response(data, NOW)
    assert only.image_url is None


# --- query / city -----------------------------------------------------------


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("Tata Nexon", ("tata", "nexon")),
        ("Tata", ("tata", None)),
        ("Nexon", (None, "nexon")),
        ("", (None, None)),
        ("Hyundai Grand i10 Nios", ("hyundai", "grand-i10-nios")),
        ("Maruti Swift", ("maruti-suzuki", "swift")),
        ("Maruti Suzuki Swift", ("maruti-suzuki", "swift")),
        ("MG Hector", ("mg-motors", "hector")),
        ("Mercedes-Benz C-Class", ("mercedes-benz", "c-class")),
        ("Land Rover Defender", ("land-rover", "defender")),
    ],
)
def test_parse_query(query, expected) -> None:
    assert parse_query(query) == expected


@pytest.mark.parametrize(("city", "slug"), [("Delhi", "delhi"), ("New Delhi", "delhi"),
                                            ("Delhi NCR", "delhi-ncr"), ("Bengaluru", "bangalore"),
                                            ("Gurugram", "gurgaon")])
def test_city_slug(city, slug) -> None:
    assert city_slug(city) == slug


# --- search() with a fake HTTP client -----------------------------------------


class FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def json(self):
        return self._payload


class FakeHttp:
    def __init__(self, pages):
        self.pages = list(pages)
        self.calls: list[dict] = []

    def get(self, url, params, headers, cookies):
        self.calls.append({"url": url, "params": dict(params), "headers": headers,
                           "cookies": cookies})
        return FakeResponse(self.pages.pop(0))

    def close(self):
        pass


INTERNAL = "http://internal.svc.cluster.local/product/listing/v10/"


def page(results, next_query=None, in_city=807):
    payload = copy.deepcopy(FIXTURE)
    payload.update(results=results, total_available_cars_in_city=in_city,
                   next=INTERNAL + "?" + next_query if next_query else None)
    return payload


def test_search_paginates_with_next_query() -> None:
    merc, nexon = FIXTURE["results"]
    tata_merc = {**merc, "make": "Tata", "permanent_url": "/x/1/"}
    http = FakeHttp([
        page([nexon], "category=used&city=delhi&model=nexon&page=2&size=20&exclude_ids_v2=1%2C2"),
        page([tata_merc]),
    ])

    results = SpinnyScraper(http).search("Tata Nexon", "Delhi")

    assert [x.url for x in results] == [
        "https://www.spinny.com/buy-used-cars/noida/tata/nexon/xza-plus-s-2023/33626482/",
        "https://www.spinny.com/x/1/",
    ]
    first, second = http.calls
    assert first["url"] == spinny.API_URL
    assert first["params"] == {"product_type": "cars", "category": "used", "size": "20",
                               "page": "1", "city": "delhi", "model": "nexon"}
    assert second["params"] == {"category": "used", "city": "delhi", "model": "nexon",
                                "page": "2", "size": "20", "exclude_ids_v2": "1,2"}
    headers = first["headers"]
    assert headers["platform"] == "web" and headers["procurement-category"] == "assured,luxury"
    assert "user-agent" not in {k.lower() for k in headers}
    assert first["cookies"] == {"platform": "web"}  # no analytics cookie


def test_search_drops_other_makes_with_same_model() -> None:
    merc, nexon = FIXTURE["results"]
    http = FakeHttp([page([merc, nexon])])
    results = SpinnyScraper(http).search("Tata Nexon", "Delhi")
    assert [x.attributes["make"] for x in results] == ["Tata"]


def test_make_only_query_sends_make() -> None:
    http = FakeHttp([page(FIXTURE["results"])])
    results = SpinnyScraper(http).search("Tata", "Delhi")
    assert http.calls[0]["params"]["make"] == "tata" and "model" not in http.calls[0]["params"]
    assert len(results) == 2  # no make filtering without a model


def test_search_respects_limit() -> None:
    http = FakeHttp([page(FIXTURE["results"], "page=2")])
    assert len(SpinnyScraper(http).search("Tata", limit=1)) == 1
    assert len(http.calls) == 1
    assert "city" not in http.calls[0]["params"]


def test_unknown_city_raises() -> None:
    http = FakeHttp([page([], in_city=0)])
    with pytest.raises(ValueError, match="no cars for the city 'Atlantis'"):
        SpinnyScraper(http).search("Tata Nexon", "Atlantis")


def test_unknown_model_returns_empty() -> None:
    http = FakeHttp([page([])])
    assert SpinnyScraper(http).search("Foo Bar", "Delhi") == []


def test_api_error_raises() -> None:
    http = FakeHttp([{"is_success": False, "status_code": 500}])
    with pytest.raises(RuntimeError, match="500"):
        SpinnyScraper(http).search("Tata Nexon", "Delhi")


# --- CLI ------------------------------------------------------------------------


def test_cli(monkeypatch, capsys) -> None:
    calls = []

    class Stub(SpinnyScraper):
        def __init__(self):
            super().__init__(FakeHttp([]))

        def search(self, query, city=None, pincode=None, *, limit=100):
            calls.append((query, city, limit))
            return parse_response(FIXTURE, NOW)

    monkeypatch.setattr(spinny, "SpinnyScraper", Stub)

    assert spinny.main(["Tata Nexon", "Delhi"]) == 0
    out, err = capsys.readouterr()
    assert calls == [("Tata Nexon", "Delhi", 20)]
    assert "₹19,90,000" in out and "₹7,35,000" in out and "18,980 km" in out
    assert "2 listing(s)" in err

    assert spinny.main(["Tata Nexon", "--json"]) == 0
    rows = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert rows[1]["price"] == 735000 and rows[1]["attributes"]["year"] == 2023
