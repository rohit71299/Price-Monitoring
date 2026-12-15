import json
from pathlib import Path

import pytest

from scrapers.automobile import cardekho, cars24, spinny
from scrapers.core.models import Listing
from scrapers.core.normalize import (
    CarIdentity,
    clean_model,
    normalize_listing,
    parse_title,
    variant_key,
)

FIXTURES = Path(__file__).parent / "fixtures"


def load(name):
    return json.loads((FIXTURES / name).read_text())


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("2019 Tata Nexon XZ Plus Diesel",
         CarIdentity("Tata", "Nexon", "XZ Plus Diesel", 2019, "diesel")),
        ("2020 Tata NEXON XZ PLUS PETROL",
         CarIdentity("Tata", "Nexon", "XZ PLUS PETROL", 2020, "petrol")),
        ("2023 Hyundai Grand i10 Nios Asta 1.2 Kappa AMT",
         CarIdentity("Hyundai", "Grand i10 Nios", "Asta 1.2 Kappa AMT", 2023, None)),
        ("2017 Maruti Suzuki Swift ZXI",
         CarIdentity("Maruti Suzuki", "Swift", "ZXI", 2017, None)),
        ("2021 Maruti Wagon R VXI CNG",
         CarIdentity("Maruti Suzuki", "Wagon R", "VXI CNG", 2021, "cng")),
        ("2018 Mercedes-Benz C-Class C 200 Avantgarde Edition",
         CarIdentity("Mercedes-Benz", "C Class", "C 200 Avantgarde Edition", 2018, None)),
        ("2022 MG Motors Hector Sharp", CarIdentity("MG", "Hector", "Sharp", 2022, None)),
        ("2024 Land Rover Range Rover Evoque SE",
         CarIdentity("Land Rover", "Range Rover Evoque", "SE", 2024, None)),
        ("Tata Nexon XZ 2019", CarIdentity("Tata", "Nexon", "XZ 2019", 2019, None)),
        ("2020 Unknownmake Thing", CarIdentity(None, None, None, 2020, None)),
    ],
)
def test_parse_title(title, expected) -> None:
    assert parse_title(title) == expected


@pytest.mark.parametrize(
    ("variant", "key"),
    [
        ("XZ PLUS PETROL", "xz plus"),
        ("1.2 Revotron XZ Plus", "xz plus"),
        ("XZ Plus", "xz plus"),
        ("XZA Plus (S)", "xza plus s"),
        ("Creative 1.2 Revotron Petrol 6MT", "creative"),
        ("XZ PLUS DIESEL DUAL TONE", "xz plus"),
        ("1.5 Revotorq XMA", "xma"),
        ("", None),
        (None, None),
    ],
)
def test_variant_key(variant, key) -> None:
    assert variant_key(variant) == key


@pytest.mark.parametrize(
    ("model", "make", "expected"),
    [("Tata Nexon", "Tata", "Nexon"), ("Nexon 2017-2020", "Tata", "Nexon"), ("NEXON", "Tata", "Nexon"),
     ("New C-Class", "Mercedes-Benz", "C Class"), ("Maruti Suzuki Swift", "Maruti", "Swift"),
     ("i20", "Hyundai", "i20"), ("XUV700", "Mahindra", "XUV700"), (None, "Tata", None)],
)
def test_clean_model(model, make, expected) -> None:
    assert clean_model(model, make) == expected


def test_same_car_on_cars24_and_cardekho_groups_together() -> None:
    # The fixtures contain one car listed on both sites: 2020 Nexon XZ Plus, 46,138 km.
    c24 = next(x for x in cars24.parse_response(load("cars24_buy_used_car.json"))
               if x.attributes.get("odometer_km") == 46138)
    cd = next(x for x in cardekho.parse_response(load("cardekho_srp_listings.json"))
              if x.attributes.get("odometer_km") == 46138)
    a, b = normalize_listing(c24), normalize_listing(cd)
    assert a.group_key == b.group_key == "tata:nexon:2020"
    assert a.variant_key == b.variant_key == "xz plus"
    assert a.fuel == b.fuel == "petrol"
    assert (a.make, a.model) == (b.make, b.model) == ("Tata", "Nexon")


def test_spinny_and_cars24_sample_items() -> None:
    merc, nexon = spinny.parse_response(load("spinny_listing.json"))
    assert normalize_listing(merc) == CarIdentity(
        "Mercedes-Benz", "C Class", "C 200 Avantgarde Edition", 2018, "petrol")
    assert normalize_listing(nexon).group_key == "tata:nexon:2023"
    sonet = cars24.parse_response(load("cars24_buy_used_car.json"))[0]
    assert normalize_listing(sonet) == CarIdentity("Kia", "Sonet", "HTK 1.2", 2022, "petrol")


def test_title_fallback_and_other_categories() -> None:
    bare = Listing(category="automobile", source="x", title="2019 Tata Nexon XZ Plus Diesel",
                   price=1, url="https://x/1")
    assert normalize_listing(bare).group_key == "tata:nexon:2019"
    phone = Listing(category="phones", source="x", title="Pixel 9", price=1, url="https://x/2")
    assert normalize_listing(phone) is None
