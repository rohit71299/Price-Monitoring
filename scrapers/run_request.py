"""Process one row of scrape_requests: claim it, scrape, save, mark done/failed.

    python -m scrapers.run_request REQUEST_ID [--summary-file PATH]

The request must be 'pending'. It's searched on every site of its category (or
only its `source`, if set). Status becomes 'done' when at least one site
searched successfully, even with zero listings (an unknown or out-of-stock car
is a valid answer), and 'failed' when every site errored.

Exit codes: 0 done (or already handled); 1 failed; 2 no such request / bad usage.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

from scrapers.core import db
from scrapers.pipeline import Job, run_jobs, summarize, summary_markdown
from scrapers.registry import scrapers_for

LIMIT_PER_SOURCE = 60


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m scrapers.run_request")
    parser.add_argument("request_id", type=int)
    parser.add_argument("--summary-file", type=Path)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    with db.connect() as conn:
        request = db.claim_request(conn, args.request_id)
        if request is None:
            existing = db.get_request(conn, args.request_id)
            if existing is None:
                print(f"error: scrape request {args.request_id} does not exist", file=sys.stderr)
                return 2
            print(f"scrape request {args.request_id} is already {existing['status']}; nothing to do")
            return 0

        try:
            status, found, error, report = _process(request)
        except Exception as exc:  # never leave a request stuck in 'running'
            db.finish_request(conn, args.request_id, status="failed", listings_found=0,
                              error=f"{type(exc).__name__}: {exc}")
            raise

        db.finish_request(conn, args.request_id, status=status, listings_found=found, error=error)

    print(report)
    if args.summary_file:
        args.summary_file.write_text(report)
    if step_summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(step_summary, "a") as fh:
            fh.write(report)
    print(f"scrape request {args.request_id}: {status}, {found} listing(s)")
    return 0 if status == "done" else 1


def _process(request: dict) -> tuple[str, int, str | None, str]:
    scrapers = scrapers_for(request["category"], request.get("source"))
    if not scrapers:
        error = f"no scrapers for category {request['category']!r}, source {request.get('source')!r}"
        return "failed", 0, error, f"## Scrape request {request['id']}: failed\n\n{error}\n"

    jobs = [
        Job(request["category"], source, request.get("query") or "", request.get("city"),
            request.get("pincode"), limit=LIMIT_PER_SOURCE)
        for source in scrapers
    ]
    results = run_jobs(jobs, scrapers)
    summaries = summarize(results)
    found = sum(r.found for r in results)
    errors = [f"{r.job.source}: {r.error}" for r in results if r.error]
    status = "failed" if errors and len(errors) == len(results) else "done"
    title = f"Scrape request {request['id']} ({request.get('query')!r} in {request.get('city')}): {status}"
    return status, found, "; ".join(errors) or None, summary_markdown(title, summaries)


if __name__ == "__main__":
    sys.exit(main())
