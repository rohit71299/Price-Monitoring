"""Scrape the popular models/cities in config/popular.toml on every site, in parallel.

    python -m scrapers.run_scheduled [--config PATH] [--no-save] [--summary-file PATH]

Exit codes: 0 ok; 1 if any site returned zero listings across all its searches
(the scheduled workflow turns that into an alert issue); 2 for bad usage/config.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import tomllib
from pathlib import Path

from scrapers.pipeline import Job, run_jobs, summarize, summary_markdown
from scrapers.registry import scrapers_for

DEFAULT_CONFIG = Path(__file__).parent / "config" / "popular.toml"


def build_jobs(config: dict) -> tuple[list[Job], dict]:
    jobs: list[Job] = []
    scrapers: dict = {}
    for category, section in config.items():
        found = scrapers_for(category)
        if not found:
            raise ValueError(f"no scrapers for category {category!r} in config")
        scrapers.update(found)
        limit = int(section.get("limit", 40))
        for source in found:
            for query in section["queries"]:
                for city in section.get("cities") or [None]:
                    jobs.append(Job(category, source, query, city, limit=limit))
    return jobs, scrapers


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m scrapers.run_scheduled")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--no-save", action="store_true", help="scrape only; don't write to DB")
    parser.add_argument("--summary-file", type=Path, help="also write the summary here")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    try:
        jobs, scrapers = build_jobs(tomllib.loads(args.config.read_text()))
    except (OSError, ValueError, KeyError, tomllib.TOMLDecodeError) as exc:
        print(f"error: bad config {args.config}: {exc}", file=sys.stderr)
        return 2

    summaries = summarize(run_jobs(jobs, scrapers, save=not args.no_save))
    empty = [s.source for s in summaries.values() if s.found == 0]
    title = "Scheduled scrape" + (f": no results from {', '.join(empty)}" if empty else "")
    report = summary_markdown(title, summaries)

    print(report)
    if args.summary_file:
        args.summary_file.write_text(report)
    if step_summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(step_summary, "a") as fh:
            fh.write(report)
    return 1 if empty else 0


if __name__ == "__main__":
    sys.exit(main())
