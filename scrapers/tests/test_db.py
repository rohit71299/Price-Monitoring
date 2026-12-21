"""Integration tests for core.db. Need TEST_DATABASE_URL (see conftest.py)."""

import threading
import time

import psycopg

from scrapers.core.db import (
    claim_request,
    finish_request,
    get_request,
    upsert_listing,
    upsert_listings,
)
from scrapers.core.models import Listing
from scrapers.tests.conftest import DSN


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


def item(n: int, price: int, **kw) -> Listing:
    return Listing(category="phones", source="example", title=f"Phone {n}", price=price,
                   url=f"https://example.com/p/{n}", attributes={"n": n}, **kw)


def prices(conn) -> dict[str, list[int]]:
    rows = conn.execute(
        "select l.url, h.price from price_history h join listings l on l.id = h.listing_id"
        " order by h.id").fetchall()
    out: dict[str, list[int]] = {}
    for url, price in rows:
        out.setdefault(url.rsplit("/", 1)[1], []).append(price)
    return out


def test_batch_mixes_new_unchanged_and_changed(db) -> None:
    first = upsert_listings(db, [item(1, 100), item(2, 200)])
    assert [(r.created, r.price_changed) for r in first] == [(True, False), (True, False)]

    second = upsert_listings(db, [item(3, 300), item(2, 250), item(1, 100, city="Pune")])
    assert [(r.created, r.price_changed, r.old_price) for r in second] == [
        (True, False, None), (False, True, 200), (False, False, 100)]
    assert second[1].listing_id == first[1].listing_id
    assert second[2].listing_id == first[0].listing_id
    assert prices(db) == {"1": [100], "2": [200, 250], "3": [300]}
    rows = db.execute("select url, price, city, attributes from listings order by id").fetchall()
    assert [(r[1], r[2], r[3]) for r in rows] == [
        (100, "Pune", {"n": 1}), (250, None, {"n": 2}), (300, None, {"n": 3})]


def test_batch_duplicates_and_empty(db) -> None:
    assert upsert_listings(db, []) == []
    results = upsert_listings(db, [item(1, 100), item(2, 200), item(1, 90)])
    assert len(results) == 2  # one per distinct URL, first-seen order
    assert db.execute("select price from listings where url like '%/1'").fetchone()[0] == 90
    assert prices(db) == {"1": [90], "2": [200]}


def test_batch_matches_single_upsert_columns(db) -> None:
    car = Listing(category="automobile", source="cars24", title="2020 Tata NEXON XZ PLUS PETROL",
                  price=510889, url="https://example.com/car/9",
                  attributes={"make": "Tata", "model": "NEXON", "year": 2020})
    upsert_listings(db, [car])
    row = db.execute("select make, model, year, group_key, scraped_at from listings").fetchone()
    assert row[:4] == ("Tata", "Nexon", 2020, "tata:nexon:2020")
    assert row[4] == car.scraped_at


def test_batch_insert_losing_a_race_becomes_an_update(db) -> None:
    """Another writer inserts the URL after our lock SELECT but before our INSERT."""
    with psycopg.connect(DSN) as other, psycopg.connect(DSN) as ours:
        other.execute(
            "insert into listings (category, source, title, price, url, scraped_at)"
            " values ('phones', 'example', 'Phone 1', 100, 'https://example.com/p/1', now())")
        # Uncommitted: our batch doesn't see it, and its INSERT blocks on the unique key.
        result: list = []
        worker = threading.Thread(
            target=lambda: result.extend(upsert_listings(ours, [item(1, 120), item(2, 200)])))
        worker.start()
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            waiting = db.execute("select count(*) from pg_stat_activity"
                                 " where wait_event_type = 'Lock'").fetchone()[0]
            if waiting:
                break
            time.sleep(0.05)
        assert waiting, "our batch never blocked on the other insert"
        other.commit()
        worker.join(10)
        assert not worker.is_alive()

    raced, fresh = result
    assert (raced.created, raced.price_changed, raced.old_price) == (False, True, 100)
    assert fresh.created
    assert db.execute("select price from listings where url like '%/1'").fetchone()[0] == 120
    # The other writer recorded no history itself; ours records the change only.
    assert prices(db) == {"1": [120], "2": [200]}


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
