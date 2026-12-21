"use client";

import { useEffect, useRef } from "react";

import type { Listing } from "@/lib/types";

import { formatINR } from "./format";
import { PriceHistory } from "./PriceHistory";
import { SiteLogo } from "./SiteLogo";

/** Modal with one listing's price history. Closes on Esc, the close button or a backdrop click. */
export function HistoryDialog({ listing, onClose }: { listing: Listing | null; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (listing && !dialog.open) dialog.showModal();
    if (!listing && dialog.open) dialog.close();
  }, [listing]);

  return (
    <dialog
      ref={ref}
      className="sheet"
      aria-labelledby="history-title"
      onClose={onClose}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      {listing && (
        <div className="flex flex-col gap-4 p-5 sm:p-6">
          <div className="flex items-start justify-between gap-4">
            <div className="min-w-0">
              <SiteLogo source={listing.source} size={18} className="text-sm" />
              <h2 id="history-title" className="mt-1.5 text-lg font-semibold leading-snug">
                {listing.title}
              </h2>
              <p className="text-sm text-[var(--text-secondary)]">
                Now {formatINR(listing.price)}
                {listing.city ? ` · ${listing.city}` : ""}
              </p>
            </div>
            <button
              type="button"
              onClick={onClose}
              className="btn-ghost h-9 w-9 shrink-0 text-lg"
              aria-label="Close price history"
            >
              ×
            </button>
          </div>
          <PriceHistory listingId={listing.id} title={listing.title} />
        </div>
      )}
    </dialog>
  );
}
