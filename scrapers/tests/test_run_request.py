"""run_request end to end against a real Postgres. Need TEST_DATABASE_URL (see conftest.py)."""

import os

import pytest

from scrapers import run_request
from scrapers.tests.fakes import fake


def new_request(db, **kw) -> int:
    values = {"category": "automobile", "query": "Tata Nexon", "city": "Delhi", "pincode": "110001",
              **kw}
    cols = ", ".join(values)
    marks = ", ".join(["%s"] * len(values))
    return db.execute(f"insert into scrape_requests ({cols}) values ({marks}) returning id",
                      list(values.values())).fetchone()[0]


@pytest.fixture
def env(db, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", os.environ["TEST_DATABASE_URL"])
    return db


def status(db, rid):
    return db.execute("select status, listings_found, error from scrape_requests where id = %s",
                      (rid,)).fetchone()


def test_done_saves_listings(env, monkeypatch) -> None:
    monkeypatch.setattr(run_request, "scrapers_for",
                        lambda category, source=None: {"a": fake("a", 3), "b": fake("b", 2)})
    rid = new_request(env)
    assert run_request.main([str(rid)]) == 0
    assert status(env, rid) == ("done", 5, None)
    assert env.execute("select count(*), count(group_key) from listings").fetchone() == (5, 5)
    # running again is a no-op
    assert run_request.main([str(rid)]) == 0


def test_partial_failure_is_done_with_error(env, monkeypatch) -> None:
    monkeypatch.setattr(run_request, "scrapers_for", lambda category, source=None: {
        "a": fake("a", 1), "b": fake("b", 1, fail_on="Tata Nexon")})
    rid = new_request(env)
    assert run_request.main([str(rid)]) == 0
    st, found, error = status(env, rid)
    assert (st, found) == ("done", 1) and "b: RuntimeError: site changed" in error


def test_zero_results_is_done(env, monkeypatch) -> None:
    monkeypatch.setattr(run_request, "scrapers_for",
                        lambda category, source=None: {"a": fake("a", 0)})
    rid = new_request(env)
    assert run_request.main([str(rid)]) == 0
    assert status(env, rid) == ("done", 0, None)


def test_all_failed(env, monkeypatch) -> None:
    monkeypatch.setattr(run_request, "scrapers_for",
                        lambda category, source=None: {"a": fake("a", 1, fail_on="Tata Nexon")})
    rid = new_request(env)
    assert run_request.main([str(rid)]) == 1
    assert status(env, rid)[0] == "failed"


def test_unknown_category_fails(env) -> None:
    rid = new_request(env, category="spaceships")
    assert run_request.main([str(rid)]) == 1
    assert status(env, rid)[0] == "failed"


def test_missing_request(env) -> None:
    assert run_request.main(["999999"]) == 2


def test_crash_marks_failed(env, monkeypatch) -> None:
    def boom(request):
        raise KeyError("oops")
    monkeypatch.setattr(run_request, "_process", boom)
    rid = new_request(env)
    with pytest.raises(KeyError):
        run_request.main([str(rid)])
    assert status(env, rid)[0] == "failed"
