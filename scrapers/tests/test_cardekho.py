"""CarDekho scraper tests. No network: the API is replaced with saved responses.

tests/fixtures/cardekho_srp_listings.json is a live "Tata Nexon" / New Delhi
response trimmed to three dealer cars (one sponsored); map links removed.
"""

import copy
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from scrapers.automobile import cardekho
from scrapers.automobile.cardekho import (
    CarDekhoScraper,
    build_search_string,
    check_understood,
    family_slugs,
    parse_response,
)

FIXTURE = json.loads(
    (Path(__file__).parent / "fixtures" / "cardekho_srp_listings.json").read_text()
)
NOW = datetime(2026, 12, 14, 9, 0, tzinfo=UTC)


# --- mapping ----------------------------------------------------------------


def test_sample_car_maps_to_listing() -> None:
    nexon = parse_response(FIXTURE, NOW)[0]
    assert nexon.category == "automobile"
    assert nexon.source == "cardekho"
    assert nexon.title == "2020 Tata Nexon 1.2 Revotron XZ Plus"
    assert nexon.price == 510889
    # ad-tracking query string removed
    assert nexon.url == (
        "https://www.cardekho.com/used-car-details/used-Tata-nexon-12-revotron-xz-plus-cars-"
        "New-Delhi_abb35a46-7a4b-45b9-9702-26426e614a69.htm"
    )
    assert nexon.image_url.startswith("https://images10.gaadi.com/usedcar_image/5654717/")
    assert nexon.city == "New Delhi"
    assert nexon.pincode is None
    assert nexon.scraped_at == NOW
    assert nexon.attributes == {
        "sku_id": "abb35a46-7a4b-45b9-9702-26426e614a69",
        "used_car_id": 5654717,
        "make": "Tata",
        "model": "Tata Nexon",
        "model_name": "Nexon 2017-2020",
        "variant": "1.2 Revotron XZ Plus",
        "year": 2020,
        "fuel_type": "Petrol",
        "transmission": "Manual",
        "body_type": "SUV",
        "odometer_km": 46138,
        "owners": 1,
        "registration_rto": "HR06",
        "locality": "Rohini Courts",
        "seller_type": "Dealer",
        "certified": False,
        "price_badge": "Great Price",
        "emi_per_month": 12681,
        "active": True,
        "sponsored": True,
    }


def test_non_sponsored_car() -> None:
    _, second, third = parse_response(FIXTURE, NOW)
    assert second.attributes["sponsored"] is False
    assert second.url.endswith("_298bf13d-434a-4e63-ae64-8f41ab497e3e.htm")
    assert (second.price, third.price) == (820000, 905000)


def test_missing_image_and_bad_rows() -> None:
    data = copy.deepcopy(FIXTURE)
    cars = data["data"]["cars"]
    cars[0]["pi"] = ""
    cars[1]["price"] = 0
    del cars[2]["vlink"]
    [only] = parse_response(data, NOW)
    assert only.image_url is None


def test_title_falls_back_without_vid() -> None:
    data = copy.deepcopy(FIXTURE)
    del data["data"]["cars"][1]["vid"]
    assert parse_response(data, NOW)[1].title == "2023 Tata Nexon Fearless S DT"


# --- search string ------------------------------------------------------------


@pytest.mark.parametrize(
    ("query", "city", "expected"),
    [
        ("Tata Nexon", "Delhi", "used-tata-nexon+cars+in+new-delhi"),
        ("tata  NEXON", None, "used-tata-nexon+cars"),
        ("Tata", "Delhi NCR", "used-tata+cars+in+delhi-ncr"),
        ("", "Mumbai", "used-cars+in+mumbai"),
        ("Maruti Suzuki Swift", "Bengaluru", "used-maruti-swift+cars+in+bangalore"),
        ("Mercedes C-Class", None, "used-mercedes-benz-c-class+cars"),
        ("Mercedes-Benz C-Class", None, "used-mercedes-benz-c-class+cars"),
        ("Landrover Defender", None, "used-land-rover-defender+cars"),
        ("Hyundai i20 N Line", "Gurugram", "used-hyundai-i20-n-line+cars+in+gurgaon"),
    ],
)
def test_build_search_string(query, city, expected) -> None:
    assert build_search_string(query, city) == expected


def test_check_understood() -> None:
    sent = "used-tata-nexon+cars+in+delhi"
    check_understood(sent, "used-tata-nexon+cars+in+delhi-ncr", "Tata Nexon", "Delhi")  # ok
    with pytest.raises(ValueError, match="car 'Foo Bar'"):
        check_understood("used-foo-bar+cars+in+delhi", "used-cars+in+delhi", "Foo Bar", "Delhi")
    with pytest.raises(ValueError, match="city 'Atlantis'"):
        check_understood("used-tata-nexon+cars+in+atlantis", "used-tata-nexon+cars",
                         "Tata Nexon", "Atlantis")


# --- search() with a fake HTTP client -----------------------------------------


class FakeResponse:
    def __init__(self, payload):
        self._payload = payload
        self.text = payload if isinstance(payload, str) else ""

    def json(self):
        return self._payload


class FakeHttp:
    def __init__(self, pages):
        self.pages = list(pages)
        self.calls: list[dict] = []

    def get(self, url, params, headers):
        self.calls.append({"url": url, "params": dict(params), "headers": headers})
        return FakeResponse(self.pages.pop(0))

    def close(self):
        pass


def page(cars, *, next_from, count=127, url="used-tata-nexon+cars+in+new-delhi",
         pagination=None):
    payload = copy.deepcopy(FIXTURE)
    payload["data"].update(cars=cars, count=count, url=url, **{"from": next_from})
    payload["data"]["pagination"] = pagination or {"common": next_from}
    return payload


def test_search_paginates_dedupes_and_builds_requests() -> None:
    a, b, c = FIXTURE["data"]["cars"]
    http = FakeHttp([
        page([a, b], next_from=20, pagination={"common": 17, "carAd": 0}),
        page([a, c], next_from=40),  # `a` repeats (sponsored)
        page([], next_from=60),
    ])

    results = CarDekhoScraper(http).search("Tata Nexon", "Delhi")

    assert [x.price for x in results] == [510889, 820000, 905000]
    first, second, third = http.calls
    assert first["url"] == cardekho.API_URL
    assert first["params"]["searchstring"] == "used-tata-nexon+cars+in+new-delhi"
    assert first["params"]["pagefrom"] == "0"
    assert "pagination" not in first["params"]
    assert "sessionid" not in first["params"] and "connectoid" not in first["params"]
    assert second["params"]["pagefrom"] == "20"
    assert second["params"]["pagination"] == '{"common":17,"carAd":0}'
    assert third["params"]["pagefrom"] == "40"
    headers = first["headers"]
    assert headers["source"] == "WEB" and headers["origin"] == "https://www.cardekho.com"
    assert "user-agent" not in {k.lower() for k in headers}


def test_search_stops_at_count_and_limit() -> None:
    cars = FIXTURE["data"]["cars"]
    http = FakeHttp([page(cars, next_from=20, count=3)])
    assert len(CarDekhoScraper(http).search("Tata Nexon", "Delhi")) == 3
    assert len(http.calls) == 1

    http = FakeHttp([page(cars, next_from=20)])
    assert len(CarDekhoScraper(http).search("Tata Nexon", "Delhi", limit=2)) == 2
    assert len(http.calls) == 1


def test_search_stops_when_page_adds_nothing() -> None:
    cars = FIXTURE["data"]["cars"]
    http = FakeHttp([page(cars, next_from=20), page(cars, next_from=40), page(cars, next_from=60)])
    assert len(CarDekhoScraper(http).search("Tata Nexon", "Delhi")) == 3
    assert len(http.calls) == 2


def test_search_rejects_unrecognised_query() -> None:
    # The make pages ("foo", in Delhi and all of India) link no "foo-bar-*" models.
    http = FakeHttp([page(FIXTURE["data"]["cars"], next_from=20, url="used-cars+in+new-delhi"),
                     "<html></html>", "<html></html>"])
    with pytest.raises(ValueError, match="did not recognise the car"):
        CarDekhoScraper(http).search("Foo Bar", "Delhi")


def test_family_slugs() -> None:
    html = ('<a href="/used-maruti-alto-800+cars+in+new-delhi">Alto 800</a>'
            '<a href="/used-maruti-alto-k10+cars+in+new-delhi">Alto K10</a>'
            '<a href="/used-maruti-swift+cars+in+new-delhi">Swift</a>'
            '<a href="/used-maruti-alto-800+cars">again</a>')
    assert family_slugs(html, "maruti-alto") == ["maruti-alto-800", "maruti-alto-k10"]
    assert family_slugs(html, "maruti-swift") == []


def alto(cars, model, *, next_from=20, count=127):
    return page(cars, next_from=next_from, count=count, url=f"used-{model}+cars+in+new-delhi")


def test_search_falls_back_to_model_family() -> None:
    a, b, c = FIXTURE["data"]["cars"]
    city_page = '<a href="/used-maruti-alto-k10+cars+in+new-delhi">K10</a>'
    india_page = '<a href="/used-maruti-alto-800+cars">800</a>'
    http = FakeHttp([
        page([a], next_from=20, url="used-cars+in+new-delhi"),  # "maruti-alto" dropped
        city_page,
        india_page,
        alto([a, b], "maruti-alto-800", count=2),
        alto([b, c], "maruti-alto-k10", count=2),  # b repeats: kept once
    ])

    results = CarDekhoScraper(http).search("Maruti Alto", "Delhi", limit=10)

    assert len(results) == 3
    pages = [call["url"] for call in http.calls[1:3]]
    assert pages == ["https://www.cardekho.com/used-maruti+cars+in+new-delhi",
                     "https://www.cardekho.com/used-maruti+cars"]
    searched = [call["params"]["searchstring"] for call in http.calls[3:]]
    assert searched == ["used-maruti-alto-800+cars+in+new-delhi",
                        "used-maruti-alto-k10+cars+in+new-delhi"]


def test_family_search_splits_the_limit() -> None:
    a, b, c = FIXTURE["data"]["cars"]
    http = FakeHttp([
        page([a], next_from=20, url="used-cars+in+new-delhi"),
        ('<a href="/used-maruti-alto-800+cars+in+new-delhi"></a>'
         '<a href="/used-maruti-alto-k10+cars+in+new-delhi"></a>'),
        "",
        alto([a, b, c], "maruti-alto-800"),
        alto([b, c, a], "maruti-alto-k10"),
    ])
    results = CarDekhoScraper(http).search("Maruti Alto", "Delhi", limit=2)
    assert len(results) == 2  # one from each model's share


def test_api_error_status_raises() -> None:
    http = FakeHttp([{"status": False, "statusCode": 500, "statusText": "Oops", "data": {}}])
    with pytest.raises(RuntimeError, match="500 Oops"):
        CarDekhoScraper(http).search("Tata Nexon", "Delhi")


# --- CLI ------------------------------------------------------------------------


def test_cli(monkeypatch, capsys) -> None:
    calls = []

    class Stub(CarDekhoScraper):
        def __init__(self):
            super().__init__(FakeHttp([]))

        def search(self, query, city=None, pincode=None, *, limit=100):
            calls.append((query, city, limit))
            return parse_response(FIXTURE, NOW)

    monkeypatch.setattr(cardekho, "CarDekhoScraper", Stub)

    assert cardekho.main(["Tata Nexon", "Delhi"]) == 0
    out, err = capsys.readouterr()
    assert calls == [("Tata Nexon", "Delhi", 20)]
    assert "₹5,10,889" in out and "46,138 km" in out and "New Delhi" in out
    assert "3 listing(s)" in err

    assert cardekho.main(["Tata Nexon", "--json"]) == 0
    rows = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert rows[0]["source"] == "cardekho" and rows[0]["attributes"]["sponsored"] is True
