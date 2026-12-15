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


def upsert_listing(conn: psycopg.Connection, listing: Listing) -> UpsertResult:
    """Insert or update a listing matched by URL, recording price changes.

    - New URL: insert the listing plus its first price_history row.
    - Known URL: update its fields; add a price_history row only if the
      price differs from the stored one.

    Runs in its own transaction. The existing row is locked (FOR UPDATE), so
    concurrent scrapers can't both see the old price and write duplicate
    history rows.
    """
    values = _row_values(listing)
    columns = list(values)
    with conn.transaction(), conn.cursor() as cur:
        cur.execute("SELECT id, price FROM listings WHERE url = %s FOR UPDATE", (listing.url,))
        row = cur.fetchone()

        if row is None:
            cur.execute(
                f"""
                INSERT INTO listings ({", ".join(columns)})
                VALUES ({", ".join(f"%({c})s" for c in columns)})
                ON CONFLICT (url) DO NOTHING
                RETURNING id
                """,
                values,
            )
            inserted = cur.fetchone()
            if inserted is not None:
                cur.execute(
                    "INSERT INTO price_history (listing_id, price, recorded_at)"
                    " VALUES (%s, %s, %s)",
                    (inserted[0], listing.price, listing.scraped_at),
                )
                return UpsertResult(inserted[0], created=True, price_changed=False, old_price=None)

            # Another writer inserted this URL after our SELECT; lock it and update.
            cur.execute("SELECT id, price FROM listings WHERE url = %s FOR UPDATE", (listing.url,))
            row = cur.fetchone()
            assert row is not None

        listing_id, old_price = row
        updates = ", ".join(f"{c} = %({c})s" for c in columns if c != "url")
        cur.execute(
            f"UPDATE listings SET {updates}, updated_at = now() WHERE id = %(id)s",
            {**values, "id": listing_id},
        )

        changed = old_price != listing.price
        if changed:
            cur.execute(
                "INSERT INTO price_history (listing_id, price, recorded_at)"
                " VALUES (%s, %s, %s)",
                (listing_id, listing.price, listing.scraped_at),
            )
        return UpsertResult(listing_id, created=False, price_changed=changed, old_price=old_price)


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
