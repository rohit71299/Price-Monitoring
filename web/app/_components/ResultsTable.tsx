"use client";

import { Fragment, useState } from "react";

import type { Listing } from "@/lib/types";

import { formatINR, keyAttributes, sourceLabel } from "./format";
import { PriceHistory } from "./PriceHistory";

/** Results, already filtered and sorted cheapest first. Rows at the lowest price are highlighted. */
export function ResultsTable({ listings }: { listings: Listing[] }) {
  const [open, setOpen] = useState<number | null>(null);
  const cheapest = listings.length ? listings[0].price : null;

  return (
    <div className="overflow-x-auto rounded-lg border border-[var(--border)]">
      <table className="w-full border-collapse text-sm">
        <caption className="sr-only">Listings sorted by price, lowest first</caption>
        <thead className="bg-[var(--surface-2)] text-left text-[var(--text-secondary)]">
          <tr>
            <th scope="col" className="px-3 py-2 font-medium">Source</th>
            <th scope="col" className="px-3 py-2 font-medium">Title</th>
            <th scope="col" className="px-3 py-2 text-right font-medium">Price</th>
            <th scope="col" className="px-3 py-2 font-medium">Key details</th>
            <th scope="col" className="px-3 py-2 font-medium"><span className="sr-only">Actions</span></th>
          </tr>
        </thead>
        <tbody>
          {listings.map((l) => {
            const isCheapest = l.price === cheapest;
            const expanded = open === l.id;
            return (
              <Fragment key={l.id}>
                <tr className={`border-t border-[var(--border)] align-top ${isCheapest ? "bg-[var(--best-bg)]" : ""}`}>
                  <td className="whitespace-nowrap px-3 py-2.5">{sourceLabel(l.source)}</td>
                  <td className="px-3 py-2.5">
                    <div className="font-medium">{l.title}</div>
                    {l.city && <div className="text-xs text-[var(--text-secondary)]">{l.city}</div>}
                  </td>
                  <td className="whitespace-nowrap px-3 py-2.5 text-right tabular-nums">
                    <div className="font-semibold">{formatINR(l.price)}</div>
                    {isCheapest && (
                      <span className="mt-1 inline-flex items-center gap-1 rounded-full bg-[var(--best-badge)] px-2 py-0.5 text-xs font-medium text-white">
                        <span aria-hidden>★</span> Cheapest
                      </span>
                    )}
                  </td>
                  <td className="px-3 py-2.5 text-[var(--text-secondary)]">{keyAttributes(l).join(" · ")}</td>
                  <td className="whitespace-nowrap px-3 py-2.5">
                    <div className="flex flex-col items-start gap-1.5 sm:flex-row sm:items-center">
                      <a
                        href={l.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="rounded-md bg-[var(--accent)] px-3 py-1.5 font-medium text-white hover:opacity-90"
                      >
                        View listing<span className="sr-only"> on {sourceLabel(l.source)} (opens in a new tab)</span>
                      </a>
                      <button
                        type="button"
                        className="rounded-md px-2 py-1.5 text-[var(--link)] underline-offset-2 hover:underline"
                        aria-expanded={expanded}
                        aria-controls={`history-${l.id}`}
                        onClick={() => setOpen(expanded ? null : l.id)}
                      >
                        {expanded ? "Hide history" : "Price history"}
                      </button>
                    </div>
                  </td>
                </tr>
                {expanded && (
                  <tr id={`history-${l.id}`} className={isCheapest ? "bg-[var(--best-bg)]" : ""}>
                    <td colSpan={5} className="px-3 pb-4 pt-1">
                      <PriceHistory listingId={l.id} title={l.title} />
                    </td>
                  </tr>
                )}
              </Fragment>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
