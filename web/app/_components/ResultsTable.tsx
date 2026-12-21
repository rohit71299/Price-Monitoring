"use client";

import type { Listing } from "@/lib/types";

import { formatINR, keyAttributes, sourceLabel } from "./format";
import { SiteLogo } from "./SiteLogo";

/** Compact table view of the same results. Rows at the lowest price are highlighted. */
export function ResultsTable({
  listings,
  cheapest,
  onHistory,
}: {
  listings: Listing[];
  cheapest: number | null;
  onHistory: (listing: Listing) => void;
}) {
  return (
    <div className="card overflow-x-auto">
      <table className="w-full border-collapse text-sm">
        <caption className="sr-only">Listings sorted as selected</caption>
        <thead className="bg-[var(--surface-2)] text-left text-xs uppercase tracking-wide text-[var(--text-secondary)]">
          <tr>
            <th scope="col" className="px-4 py-3 font-semibold">Site</th>
            <th scope="col" className="px-4 py-3 font-semibold">Car</th>
            <th scope="col" className="px-4 py-3 text-right font-semibold">Price</th>
            <th scope="col" className="px-4 py-3 font-semibold">Key details</th>
            <th scope="col" className="px-4 py-3 font-semibold"><span className="sr-only">Actions</span></th>
          </tr>
        </thead>
        <tbody>
          {listings.map((l) => {
            const best = l.price === cheapest;
            return (
              <tr
                key={l.id}
                className={`border-t border-[var(--border)] align-middle ${best ? "bg-[var(--best-bg)]" : "hover:bg-[var(--surface-2)]"}`}
              >
                <td className="whitespace-nowrap px-4 py-3">
                  <SiteLogo source={l.source} size={20} />
                </td>
                <td className="px-4 py-3">
                  <div className="font-medium">{l.title}</div>
                  {l.city && <div className="text-xs text-[var(--text-secondary)]">{l.city}</div>}
                </td>
                <td className="whitespace-nowrap px-4 py-3 text-right tabular-nums">
                  <div className="font-bold">{formatINR(l.price)}</div>
                  {best && (
                    <span className="mt-1 inline-flex items-center gap-1 rounded-full bg-[var(--best-badge)] px-2 py-0.5 text-xs font-medium text-white">
                      <span aria-hidden>★</span> Lowest
                    </span>
                  )}
                </td>
                <td className="px-4 py-3 text-[var(--text-secondary)]">{keyAttributes(l).join(" · ")}</td>
                <td className="whitespace-nowrap px-4 py-3">
                  <div className="flex items-center gap-2">
                    <a
                      href={l.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="btn-primary h-9 px-3 text-sm"
                    >
                      View listing<span className="sr-only"> on {sourceLabel(l.source)} (opens in a new tab)</span>
                    </a>
                    <button
                      type="button"
                      className="btn-ghost h-9 px-3 text-sm"
                      onClick={() => onHistory(l)}
                      aria-label={`Price history for ${l.title}`}
                    >
                      History
                    </button>
                  </div>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
