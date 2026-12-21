"use client";

import { useState } from "react";

import type { Listing } from "@/lib/types";

import { BikePlaceholder } from "./BikeArt";
import { CarPlaceholder } from "./CarArt";
import { formatINR, keyAttributes, sourceLabel, versusTypical } from "./format";
import { SiteLogo } from "./SiteLogo";

function Photo({ listing, bike }: { listing: Listing; bike: boolean }) {
  const [failed, setFailed] = useState(false);
  if (!listing.image_url || failed) {
    return bike ? <BikePlaceholder className="h-full w-full" /> : <CarPlaceholder className="h-full w-full" />;
  }
  return (
    // Photos come from each site's own CDN; next/image would need every host allow-listed.
    // eslint-disable-next-line @next/next/no-img-element
    <img
      src={listing.image_url}
      alt=""
      loading="lazy"
      decoding="async"
      referrerPolicy="no-referrer"
      onError={() => setFailed(true)}
      className="h-full w-full object-cover transition-transform duration-500 group-hover:scale-[1.04]"
    />
  );
}

function PinIcon() {
  return (
    <svg viewBox="0 0 16 16" className="h-3.5 w-3.5" aria-hidden fill="currentColor">
      <path d="M8 1.5a4.5 4.5 0 0 0-4.5 4.5c0 3.2 4.5 8.5 4.5 8.5s4.5-5.3 4.5-8.5A4.5 4.5 0 0 0 8 1.5Zm0 6.2A1.7 1.7 0 1 1 8 4.3a1.7 1.7 0 0 1 0 3.4Z" />
    </svg>
  );
}

function ChartIcon() {
  return (
    <svg viewBox="0 0 16 16" className="h-4 w-4" aria-hidden fill="none" stroke="currentColor" strokeWidth="1.6">
      <path d="M2 13.5h12M3.5 11 6.5 7.5l2.5 2 4-5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

/** Listings as cards, already filtered and sorted. Cards at the lowest price are highlighted. */
export function ResultsGrid({
  listings,
  cheapest,
  typical,
  onHistory,
  bike = false,
}: {
  listings: Listing[];
  cheapest: number | null;
  typical: number | null;
  onHistory: (listing: Listing) => void;
  /** Use the bike illustration for listings without a photo. */
  bike?: boolean;
}) {
  return (
    <ul className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
      {listings.map((l, i) => {
        const best = l.price === cheapest;
        const diff = versusTypical(l.price, typical);
        return (
          <li
            key={l.id}
            className={`card group fade-up flex flex-col overflow-hidden transition-shadow hover:shadow-[var(--shadow-lg)] ${
              best ? "!border-[var(--best-badge)] ring-2 ring-[var(--best-badge)]/40" : ""
            }`}
            style={{ animationDelay: `${Math.min(i, 8) * 30}ms` }}
          >
            <div className="relative aspect-[16/10] overflow-hidden bg-[var(--surface-2)]">
              <Photo listing={l} bike={bike} />
              <span className="absolute left-3 top-3 rounded-full bg-white/95 px-2.5 py-1 text-xs text-slate-900 shadow-sm">
                <SiteLogo source={l.source} size={16} />
              </span>
              {best && (
                <span className="absolute right-3 top-3 inline-flex items-center gap-1 rounded-full bg-[var(--best-badge)] px-2.5 py-1 text-xs font-semibold text-white shadow-sm">
                  <span aria-hidden>★</span> Lowest price
                </span>
              )}
            </div>

            <div className="flex flex-1 flex-col gap-3 p-4">
              <div>
                <h3 className="line-clamp-2 font-semibold leading-snug" title={l.title}>
                  {l.title}
                </h3>
                {l.city && (
                  <p className="mt-1 flex items-center gap-1 text-xs text-[var(--text-secondary)]">
                    <PinIcon /> {l.city}
                  </p>
                )}
              </div>

              <div className="flex flex-wrap gap-1.5">
                {keyAttributes(l).map((fact) => (
                  <span key={fact} className="spec">
                    {fact}
                  </span>
                ))}
              </div>

              <div className="mt-auto flex items-end justify-between gap-3 border-t border-[var(--border)] pt-3">
                <div>
                  <div className="text-2xl font-bold tracking-tight tabular-nums">{formatINR(l.price)}</div>
                  {diff && (
                    <div
                      className={`text-xs font-medium ${diff.below ? "text-[var(--saving)]" : "text-[var(--text-secondary)]"}`}
                    >
                      {diff.below ? "▼ " : "▲ "}
                      {diff.text}
                    </div>
                  )}
                </div>
              </div>

              <div className="flex gap-2">
                <a
                  href={l.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="btn-primary h-10 flex-1 px-3 text-sm"
                >
                  View listing
                  <span aria-hidden>↗</span>
                  <span className="sr-only"> on {sourceLabel(l.source)} (opens in a new tab)</span>
                </a>
                <button
                  type="button"
                  className="btn-ghost h-10 px-3 text-sm"
                  onClick={() => onHistory(l)}
                  aria-label={`Price history for ${l.title}`}
                >
                  <ChartIcon /> History
                </button>
              </div>
            </div>
          </li>
        );
      })}
    </ul>
  );
}
