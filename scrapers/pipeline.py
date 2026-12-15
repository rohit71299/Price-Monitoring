"""Run scrape jobs (one worker per source, in parallel) and save the results."""

from __future__ import annotations

import logging
import time
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

import psycopg

from scrapers.core import db
from scrapers.core.base import BaseScraper

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Job:
    category: str
    source: str
    query: str
    city: str | None = None
    pincode: str | None = None
    limit: int = 40


@dataclass(slots=True)
class JobResult:
    job: Job
    found: int = 0
    new: int = 0
    price_changes: int = 0
    error: str | None = None
    seconds: float = 0.0


@dataclass(slots=True)
class SourceSummary:
    source: str
    jobs: int = 0
    found: int = 0
    new: int = 0
    price_changes: int = 0
    errors: list[str] = field(default_factory=list)


def run_jobs(
    jobs: Iterable[Job],
    scrapers: Mapping[str, type[BaseScraper]],
    *,
    save: bool = True,
    connect: Callable[[], psycopg.Connection] = db.connect,
) -> list[JobResult]:
    """Run jobs grouped by source: sources in parallel, each source's jobs in order.

    One thread per site keeps each site's request rate polite (the HttpClient's
    delay applies per thread) while different sites are scraped at the same time.
    A failing search is recorded on its JobResult and the run carries on.
    """
    by_source: dict[str, list[Job]] = defaultdict(list)
    for job in jobs:
        by_source[job.source].append(job)
    if not by_source:
        return []

    def run_source(source: str, source_jobs: list[Job]) -> list[JobResult]:
        conn = connect() if save else None
        try:
            with scrapers[source]() as scraper:
                return [_run_one(scraper, job, conn) for job in source_jobs]
        finally:
            if conn is not None:
                conn.close()

    with ThreadPoolExecutor(max_workers=len(by_source)) as pool:
        futures = [pool.submit(run_source, s, js) for s, js in by_source.items()]
        return [result for future in futures for result in future.result()]


def _run_one(scraper: BaseScraper, job: Job, conn: psycopg.Connection | None) -> JobResult:
    started = time.monotonic()
    result = JobResult(job)
    try:
        listings = scraper.search(job.query, job.city, job.pincode, limit=job.limit)
        result.found = len(listings)
        if conn is not None:
            for listing in listings:
                saved = db.upsert_listing(conn, listing)
                result.new += saved.created
                result.price_changes += saved.price_changed
    except Exception as exc:  # noqa: BLE001 - one failed search must not stop the others
        log.warning("%s %r in %s failed: %s", job.source, job.query, job.city, exc)
        result.error = f"{type(exc).__name__}: {exc}"
    result.seconds = time.monotonic() - started
    log.info("%s %r in %s: %d found, %d new, %d price changes",
             job.source, job.query, job.city, result.found, result.new, result.price_changes)
    return result


def summarize(results: Iterable[JobResult]) -> dict[str, SourceSummary]:
    summaries: dict[str, SourceSummary] = {}
    for r in results:
        s = summaries.setdefault(r.job.source, SourceSummary(r.job.source))
        s.jobs += 1
        s.found += r.found
        s.new += r.new
        s.price_changes += r.price_changes
        if r.error:
            s.errors.append(f"{r.job.query!r} in {r.job.city}: {r.error}")
    return summaries


def summary_markdown(title: str, summaries: Mapping[str, SourceSummary]) -> str:
    lines = [f"## {title}", "", "| Source | Searches | Listings | New | Price changes | Errors |",
             "|---|---:|---:|---:|---:|---:|"]
    for s in summaries.values():
        flag = " ⚠️" if s.found == 0 else ""
        lines.append(f"| {s.source}{flag} | {s.jobs} | {s.found} | {s.new} | "
                     f"{s.price_changes} | {len(s.errors)} |")
    for s in summaries.values():
        if s.errors:
            lines += ["", f"<details><summary>{s.source} errors ({len(s.errors)})</summary>", ""]
            lines += [f"- {e}" for e in s.errors[:50]]
            lines += ["", "</details>"]
    return "\n".join(lines) + "\n"
