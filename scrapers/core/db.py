"""Postgres (Supabase) access for the scrapers.

Connects straight to Postgres using DATABASE_URL (Supabase: Project Settings ->
Database -> connection string). That connection bypasses row-level security,
so keep it server-side only.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from scrapers.core.models import Listing
from scrapers.core.normalize import normalize_listing


@dataclass(frozen=True, slots=True)
class UpsertResult:
    listing_id: int
    created: bool
    price_changed: bool
    old_price: int | None


def connect(dsn: str | None = None) -> psycopg.Connection:
    dsn = dsn or os.environ.get("DATABASE_URL")
    if not dsn:
        raise RuntimeError("DATABASE_URL is not set")
    # prepare_threshold=None: Supabase's transaction pooler (port 6543) doesn't
    # support prepared statements.
    return psycopg.connect(dsn, prepare_threshold=None)


def _row_values(listing: Listing) -> dict[str, Any]:
    car = normalize_listing(listing)
    return {
        "category": listing.category,
        "source": listing.source,
        "title": listing.title,
        "price": listing.price,
        "url": listing.url,
        "image_url": listing.image_url,
        "city": listing.city,
        "pincode": listing.pincode,
        "attributes": Jsonb(listing.attributes),
        "make": car.make if car else None,
        "model": car.model if car else None,
        "variant": car.variant if car else None,
        "variant_key": car.variant_key if car else None,
        "fuel_type": car.fuel if car else None,
        "year": car.year if car else None,
        "group_key": car.group_key if car else None,
        "scraped_at": listing.scraped_at,
    }


# Column types for reading a batch of rows out of one jsonb parameter.
_COLUMN_TYPES = {
    "category": "text", "source": "text", "title": "text", "price": "bigint", "url": "text",
    "image_url": "text", "city": "text", "pincode": "text", "attributes": "jsonb",
    "make": "text", "model": "text", "variant": "text", "variant_key": "text",
    "fuel_type": "text", "year": "smallint", "group_key": "text", "scraped_at": "timestamptz",
}
_COLUMNS = ", ".join(_COLUMN_TYPES)
_BATCH_ROWS = (
    "jsonb_to_recordset(%(rows)s) AS t("
    + ", ".join(f"{c} {t}" for c, t in _COLUMN_TYPES.items())
    + ")"
)
_LOCK_BY_URL = "SELECT url, id, price FROM listings WHERE url = ANY(%s) ORDER BY id FOR UPDATE"


def _json_row(listing: Listing) -> dict[str, Any]:
    row = _row_values(listing)
    row["attributes"] = listing.attributes
    row["scraped_at"] = listing.scraped_at.isoformat()
    return row


def upsert_listing(conn: psycopg.Connection, listing: Listing) -> UpsertResult:
    """Save one listing; see upsert_listings."""
    return upsert_listings(conn, [listing])[0]


def upsert_listings(conn: psycopg.Connection, listings: list[Listing]) -> list[UpsertResult]:
    """Insert or update listings matched by URL, recording price changes.

    - New URL: insert the listing plus its first price_history row.
    - Known URL: update its fields; add a price_history row only if the
      price differs from the stored one.

    The whole batch is one transaction of a few statements, however many
    listings it has, so a far-away database costs a handful of round trips
    rather than several per listing. Existing rows are locked (FOR UPDATE,
    in id order) before they're compared, so concurrent scrapers can't both
    see the old price and write duplicate history rows.

    A URL repeated in the batch is saved once, from its last occurrence.
    Returns one result per distinct URL, in first-seen order.
    """
    by_url: dict[str, Listing] = {}
    for listing in listings:
        by_url.pop(listing.url, None)  # keep first-seen position, last values
        by_url[listing.url] = listing
    if not by_url:
        return []
    # Sorted so two batches insert shared new URLs in the same order (no deadlock).
    urls = sorted(by_url)
    order = list(dict.fromkeys(listing.url for listing in listings))

    with conn.transaction(), conn.cursor() as cur:
        cur.execute(_LOCK_BY_URL, (urls,))
        existing = {url: (lid, price) for url, lid, price in cur.fetchall()}

        created: dict[str, int] = {}
        new_urls = [u for u in urls if u not in existing]
        if new_urls:
            cur.execute(
                f"INSERT INTO listings ({_COLUMNS}) SELECT {_COLUMNS} FROM {_BATCH_ROWS}"
                " ON CONFLICT (url) DO NOTHING RETURNING url, id",
                {"rows": Jsonb([_json_row(by_url[u]) for u in new_urls])},
            )
            created = dict(cur.fetchall())
            raced = [u for u in new_urls if u not in created]
            if raced:  # another writer inserted these after our SELECT
                cur.execute(_LOCK_BY_URL, (raced,))
                existing.update({url: (lid, price) for url, lid, price in cur.fetchall()})

        if existing:
            updates = ", ".join(f"{c} = t.{c}" for c in _COLUMN_TYPES if c != "url")
            cur.execute(
                f"UPDATE listings AS l SET {updates}, updated_at = now()"
                f" FROM {_BATCH_ROWS} WHERE l.url = t.url",
                {"rows": Jsonb([_json_row(by_url[u]) for u in existing])},
            )

        results: dict[str, UpsertResult] = {}
        for url, lid in created.items():
            results[url] = UpsertResult(lid, created=True, price_changed=False, old_price=None)
        for url, (lid, old_price) in existing.items():
            changed = old_price != by_url[url].price
            results[url] = UpsertResult(lid, created=False, price_changed=changed,
                                        old_price=old_price)

        history = [(r.listing_id, by_url[url].price, by_url[url].scraped_at)
                   for url, r in results.items() if r.created or r.price_changed]
        if history:
            ids, prices, times = map(list, zip(*history, strict=True))
            cur.execute(
                "INSERT INTO price_history (listing_id, price, recorded_at)"
                " SELECT * FROM unnest(%s::bigint[], %s::bigint[], %s::timestamptz[])",
                (ids, prices, times),
            )
    return [results[url] for url in order]


# --- scrape_requests ------------------------------------------------------------


def get_request(conn: psycopg.Connection, request_id: int) -> dict[str, Any] | None:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT * FROM scrape_requests WHERE id = %s", (request_id,))
        return cur.fetchone()


def claim_request(conn: psycopg.Connection, request_id: int) -> dict[str, Any] | None:
    """Mark a pending request as running and return it; None if it isn't pending.

    The status check and update are one statement, so two workers started for
    the same request can't both claim it.
    """
    with conn.transaction(), conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            UPDATE scrape_requests
               SET status = 'running', started_at = now(), error = NULL
             WHERE id = %s AND status = 'pending'
            RETURNING *
            """,
            (request_id,),
        )
        return cur.fetchone()


def finish_request(
    conn: psycopg.Connection,
    request_id: int,
    *,
    status: str,
    listings_found: int,
    error: str | None = None,
) -> None:
    if status not in ("done", "failed"):
        raise ValueError(f"bad final status: {status}")
    with conn.transaction():
        conn.execute(
            """
            UPDATE scrape_requests
               SET status = %s, listings_found = %s, error = %s, finished_at = now()
             WHERE id = %s
            """,
            (status, listings_found, error[:2000] if error else None, request_id),
        )
