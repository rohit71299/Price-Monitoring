"""Cars24 scraper tests. No network: the API is replaced with saved responses.

tests/fixtures/cars24_buy_used_car.json holds the sample response (Kia Sonet,
decorative UI blocks trimmed) plus two Tata Nexon items from a live
"Tata Nexon" / New Delhi response. Hub contact details are removed.
"""

import copy
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from scrapers.automobile import cars24
from scrapers.automobile.cars24 import (
    Cars24Scraper,
    build_search_filter,
    parse_city_list,
    parse_response,
)

FIXTURE = json.loads(
    (Path(__file__).parent / "fixtures" / "cars24_buy_used_car.json").read_text()
)
NOW = datetime(2026, 12, 14, 9, 0, tzinfo=UTC)

CITY_PAGE = (
    '<script>self.__next_f.push([1,"{\\"cityList\\":[{\\"city_id\\":\\"2\\",'
    '\\"city_name\\":\\"New Delhi\\",\\"city_slug\\":\\"new-delhi\\"},{\\"city_id\\":\\"4709\\",'
    '\\"city_name\\":\\"Bangalore\\",\\"city_slug\\":\\"bangalore\\"}]}"])</script>'
)


# --- mapping ----------------------------------------------------------------


def test_sample_item_maps_to_listing() -> None:
    sonet = parse_response(FIXTURE, NOW)[0]
    assert sonet.category == "automobile"
    assert sonet.source == "cars24"
    assert sonet.title == "2022 KIA SONET HTK 1.2"
    assert sonet.price == 640796
    assert sonet.url == "https://www.cars24.com/buy-used-kia-sonet-2022-cars-faridabad-11284914151/"
    assert sonet.image_url.endswith("/slot/Right_Front_Diagonal_Image.jpeg")
    assert sonet.city == "Faridabad"  # not in `cities`; taken from the URL slug
    assert sonet.pincode is None  # its hub isn't in `hubs`
    assert sonet.scraped_at == NOW
    assert sonet.attributes == {
        "appointment_id": "11284914151",
        "make": "KIA",
        "model": "SONET",
        "variant": "HTK 1.2",
        "year": 2022,
        "fuel_type": "Petrol",
        "transmission": "Manual",
        "body_type": "SUV",
        "odometer_km": 35525,
        "owners": 1,
        "color": "Grey",
        "registration_rto": "HR98",
        "seats": 5,
        "original_price": 650796,
        "discount": 0,
        "emi_per_month": 11312,
        "status": "AVAILABLE",
        "first_listed_at": "2026-11-30T13:19:38Z",
        "features": ["RearAc", "LeatherSeats", "Bluetooth", "ParkingAssist", "Tpms"],
        "seller_type": "CARS24_OWNED",
        "car_category": "PRIME",
        "locality": "Piyush Mahendra Mall, opp. Dussehra Ground, NIT - 3",
    }


def test_city_and_pincode_from_lookup_maps() -> None:
    _, with_hub, without_hub = parse_response(FIXTURE, NOW)
    assert with_hub.city == "New Delhi"
    assert with_hub.pincode == "110085"
    assert with_hub.attributes["hub"] == "Cars24 Hub, Metro Walk, Rohini"
    assert without_hub.city == "New Delhi"
    assert without_hub.pincode is None
    assert "hub" not in without_hub.attributes


def test_title_whitespace_is_normalised() -> None:
    data = copy.deepcopy(FIXTURE)
    data["content"][1]["variant"] = " Fearless  Plus PS "
    assert parse_response(data, NOW)[1].title == "2020 Tata NEXON Fearless Plus PS"


def test_items_without_price_or_url_are_skipped() -> None:
    data = copy.deepcopy(FIXTURE)
    data["content"][0]["listingPrice"] = 0
    del data["content"][1]["cdpRelativeUrl"]
    assert [x.price for x in parse_response(data, NOW)] == [430000]


# --- query / city -----------------------------------------------------------


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("Tata Nexon", ["make:=:tata;model:in:nexon"]),
        ("  tata   NEXON ", ["make:=:tata;model:in:nexon"]),
        ("Tata", ["make:=:tata"]),
        ("Maruti Suzuki Wagon R", ["make:=:maruti;model:in:wagon r"]),
        ("Mercedes-Benz C-Class", ["make:=:mercedes benz;model:in:c-class"]),
        ("Land Rover Defender", ["make:=:landrover;model:in:defender"]),
        ("Hyundai i20;x:y", ["make:=:hyundai;model:in:i20 x y"]),
        ("", []),
    ],
)
def test_build_search_filter(query, expected) -> None:
    assert build_search_filter(query) == expected


def test_unknown_make_rejected() -> None:
    with pytest.raises(ValueError, match="no known car make"):
        build_search_filter("Nexon")


def test_parse_city_list() -> None:
    assert parse_city_list(CITY_PAGE) == {"new delhi": "2", "bangalore": "4709"}
    with pytest.raises(RuntimeError):
        parse_city_list("<html></html>")


# --- search() with a fake HTTP client -----------------------------------------


class FakeResponse:
    def __init__(self, data=None, text=""):
        self._data, self.text = data, text

    def json(self):
        return self._data


class FakeHttp:
    def __init__(self, pages):
        self.pages = list(pages)
        self.posts: list[dict] = []
        self.gets: list[str] = []

    def post(self, url, json, headers):
        self.posts.append({"url": url, "body": copy.deepcopy(json), "headers": headers})
        return FakeResponse(self.pages.pop(0))

    def get(self, url):
        self.gets.append(url)
        return FakeResponse(text=CITY_PAGE)

    def close(self):
        pass


def page(items, cursor):
    return {**FIXTURE, "content": items, "page": {**FIXTURE["page"], "searchAfter": cursor}}


def test_search_paginates_and_builds_requests() -> None:
    items = FIXTURE["content"]
    http = FakeHttp([page(items[:2], ["c1"]), page(items[2:], ["c2"])])
    scraper = Cars24Scraper(http, page_size=2)

    results = scraper.search("Tata Nexon", "Delhi")

    assert [x.price for x in results] == [640796, 510889, 430000]
    assert http.gets == [cars24.SITE_URL]
    first, second = http.posts
    assert first["url"] == cars24.API_URL
    assert first["body"] == {
        "searchFilter": ["make:=:tata;model:in:nexon"],
        "cityId": "2",
        "sort": "bestmatch",
        "size": 2,
        "filterVersion": 4,
    }
    assert second["body"]["searchAfter"] == ["c1"]
    headers = first["headers"]
    assert headers["x_tenant_id"] == "INDIA_CAR_LISTING"
    assert headers["source"] == "WebApp"
    assert headers["origin"] == "https://www.cars24.com"
    assert "user-agent" not in {k.lower() for k in headers}


def test_search_respects_limit() -> None:
    http = FakeHttp([page(FIXTURE["content"][:2], ["c1"])])
    results = Cars24Scraper(http, page_size=2).search("Tata", limit=1)
    assert len(results) == 1
    assert len(http.posts) == 1
    assert http.posts[0]["body"]["cityId"] == ""  # no city -> all India
    assert http.gets == []  # city list not needed


def test_search_stops_when_cursor_repeats() -> None:
    items = FIXTURE["content"][:2]
    http = FakeHttp([page(items, ["same"]), page(items, ["same"]), page(items, ["same"])])
    Cars24Scraper(http, page_size=2).search("Tata")
    assert len(http.posts) == 2


def test_city_resolution() -> None:
    scraper = Cars24Scraper(FakeHttp([]))
    assert scraper.resolve_city("Bengaluru") == "4709"
    assert scraper.resolve_city("new-delhi") == "2"
    assert scraper.resolve_city("123") == "123"
    with pytest.raises(ValueError, match="unknown Cars24 city"):
        scraper.resolve_city("Atlantis")
    assert len(scraper.http.gets) == 1  # fetched once, then cached


# --- CLI ------------------------------------------------------------------------


def test_cli(monkeypatch, capsys) -> None:
    calls = []

    class Stub(Cars24Scraper):
        def __init__(self):
            super().__init__(FakeHttp([]))

        def search(self, query, city=None, pincode=None, *, limit=100):
            calls.append((query, city, limit))
            return parse_response(FIXTURE, NOW)

    monkeypatch.setattr(cars24, "Cars24Scraper", Stub)

    assert cars24.main(["Tata Nexon", "Delhi"]) == 0
    out, err = capsys.readouterr()
    assert calls == [("Tata Nexon", "Delhi", 20)]
    assert "₹6,40,796" in out and "35,525 km" in out and "Faridabad" in out
    assert "3 listing(s)" in err

    assert cars24.main(["Tata Nexon", "--json", "--limit", "5"]) == 0
    rows = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert rows[1]["pincode"] == "110085" and rows[1]["scraped_at"] == NOW.isoformat()


def test_cli_reports_bad_input(capsys) -> None:
    assert cars24.main(["Nexon"]) == 1
    assert "no known car make" in capsys.readouterr().err
