"""Integration tests for core.db. Need TEST_DATABASE_URL (see conftest.py)."""

from scrapers.core.db import claim_request, finish_request, get_request, upsert_listing
from scrapers.core.models import Listing


def listing(price: int, **kw) -> Listing:
    return Listing(category="phones", source="example", title="Phone", price=price,
                   url="https://example.com/p/1", attributes={"ram": "8GB"}, **kw)


def history(conn) -> list[int]:
    return [r[0] for r in conn.execute("select price from price_history order by id")]


def test_insert_then_same_price_then_change(db) -> None:
    r1 = upsert_listing(db, listing(1000))
    assert r1.created and not r1.price_changed
    assert history(db) == [1000]

    r2 = upsert_listing(db, listing(1000, city="Pune"))
    assert r2.listing_id == r1.listing_id and not r2.created and not r2.price_changed
    assert history(db) == [1000]
    assert db.execute("select city from listings").fetchone()[0] == "Pune"

    r3 = upsert_listing(db, listing(900))
    assert r3.price_changed and r3.old_price == 1000
    assert history(db) == [1000, 900]
    assert db.execute("select count(*), max(price) from listings").fetchone() == (1, 900)


def test_normalised_columns_saved(db) -> None:
    car = Listing(category="automobile", source="cars24", title="2020 Tata NEXON XZ PLUS PETROL",
                  price=510889, url="https://example.com/car/1",
                  attributes={"make": "Tata", "model": "NEXON", "variant": "XZ PLUS PETROL",
                              "year": 2020, "fuel_type": "Petrol"})
    upsert_listing(db, car)
    upsert_listing(db, listing(5))  # non-automobile: columns stay null
    rows = db.execute(
        "select make, model, variant, variant_key, fuel_type, year, group_key"
        " from listings order by id").fetchall()
    assert rows == [
        ("Tata", "Nexon", "XZ PLUS PETROL", "xz plus", "petrol", 2020, "tata:nexon:2020"),
        (None, None, None, None, None, None, None),
    ]


def test_request_lifecycle(db) -> None:
    rid = db.execute(
        "insert into scrape_requests (category, query, city) values ('automobile', 'Tata Nexon',"
        " 'Delhi') returning id").fetchone()[0]
    claimed = claim_request(db, rid)
    assert claimed["status"] == "running" and claimed["query"] == "Tata Nexon"
    assert claim_request(db, rid) is None  # can't claim twice
    finish_request(db, rid, status="done", listings_found=7)
    row = get_request(db, rid)
    assert (row["status"], row["listings_found"], row["error"]) == ("done", 7, None)
    assert row["finished_at"] is not None
    assert claim_request(db, rid) is None
