"""Shared fixtures.

`db` needs TEST_DATABASE_URL and **drops and recreates** the listings,
price_history and scrape_requests tables there. Point it at a throwaway database.
"""

import os
from pathlib import Path

import pytest

DSN = os.environ.get("TEST_DATABASE_URL")
SCHEMA = Path(__file__).resolve().parents[2] / "supabase" / "schema.sql"

requires_db = pytest.mark.skipif(not DSN, reason="TEST_DATABASE_URL not set")


@pytest.fixture
def db():
    psycopg = pytest.importorskip("psycopg")
    if not DSN:
        pytest.skip("TEST_DATABASE_URL not set")
    with psycopg.connect(DSN, autocommit=True) as c:
        c.execute("drop table if exists price_history, scrape_requests, listings cascade")
        for role in ("anon", "authenticated"):  # exist on Supabase, not on plain Postgres
            c.execute(
                f"do $$ begin create role {role}; exception when duplicate_object then null; end $$"
            )
        c.execute(SCHEMA.read_text())
        yield c
