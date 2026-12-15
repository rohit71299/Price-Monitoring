"""Shared command-line runner for site scrapers.

Each scraper module ends with:

    def main(argv=None):
        return run_cli(lambda: MyScraper(), prog="python -m scrapers.x.y",
                       description="...", argv=argv)
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from collections.abc import Callable
from dataclasses import asdict

from scrapers.core.base import BaseScraper
from scrapers.core.http import HttpError


def format_inr(amount: int) -> str:
    """640796 -> '₹6,40,796' (Indian digit grouping)."""
    digits = str(amount)
    head, tail = digits[:-3], digits[-3:]
    groups: list[str] = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return "₹" + ",".join([*groups, tail])


def run_cli(
    make_scraper: Callable[[], BaseScraper],
    *,
    prog: str,
    description: str,
    argv: list[str] | None = None,
) -> int:
    parser = argparse.ArgumentParser(prog=prog, description=description)
    parser.add_argument("query", help='make and optional model, e.g. "Tata Nexon"')
    parser.add_argument("city", nargs="?", help="city name; omit for all India")
    parser.add_argument("--limit", type=int, default=20, help="max listings (default 20)")
    parser.add_argument("--json", action="store_true", help="print one JSON object per line")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")

    try:
        with make_scraper() as scraper:
            listings = scraper.search(args.query, args.city, limit=args.limit)
    except (ValueError, HttpError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    for listing in listings:
        if args.json:
            row = asdict(listing) | {"scraped_at": listing.scraped_at.isoformat()}
            print(json.dumps(row, ensure_ascii=False))
        else:
            km = listing.attributes.get("odometer_km")
            km_text = f"{km:,} km" if isinstance(km, int) else "-"
            print(f"{format_inr(listing.price):>12}  {listing.title[:44]:<44}  "
                  f"{km_text:>11}  {listing.city or '-':<12}  {listing.url}")
    print(f"{len(listings)} listing(s)", file=sys.stderr)
    return 0
