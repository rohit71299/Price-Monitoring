"use client";

import { SiteLogo } from "./SiteLogo";

export type SortKey = "price-asc" | "price-desc" | "year-desc" | "km-asc";

export const SORT_LABELS: Record<SortKey, string> = {
  "price-asc": "Price: low to high",
  "price-desc": "Price: high to low",
  "year-desc": "Newest first",
  "km-asc": "Lowest km first",
};

export type FilterState = {
  sources: Set<string>;
  minPrice: string;
  maxPrice: string;
  minYear: string;
  maxYear: string;
  sort: SortKey;
};

export function emptyFilters(sources: Iterable<string>): FilterState {
  return { sources: new Set(sources), minPrice: "", maxPrice: "", minYear: "", maxYear: "", sort: "price-asc" };
}

export function Filters({
  value,
  onChange,
  sources,
  years,
  counts,
}: {
  value: FilterState;
  onChange: (next: FilterState) => void;
  sources: string[];
  years: number[];
  counts: Record<string, number>;
}) {
  const set = (patch: Partial<FilterState>) => onChange({ ...value, ...patch });
  const toggle = (source: string) => {
    const next = new Set(value.sources);
    if (next.has(source)) next.delete(source);
    else next.add(source);
    set({ sources: next });
  };

  return (
    <section aria-label="Filters" className="card flex flex-col gap-4 p-4 lg:flex-row lg:flex-wrap lg:items-end lg:gap-6">
      <div role="group" aria-labelledby="f-sites" className="flex flex-col gap-1.5">
        <span id="f-sites" className="text-xs font-semibold uppercase tracking-wide text-[var(--text-secondary)]">
          Sites
        </span>
        <div className="flex flex-wrap gap-2">
          {sources.map((s) => (
            <button key={s} type="button" className="chip" aria-pressed={value.sources.has(s)} onClick={() => toggle(s)}>
              <SiteLogo source={s} size={18} />
              <span className="text-[var(--text-secondary)] tabular-nums">{counts[s] ?? 0}</span>
            </button>
          ))}
        </div>
      </div>

      <div role="group" aria-labelledby="f-price" className="flex flex-col gap-1.5">
        <span id="f-price" className="text-xs font-semibold uppercase tracking-wide text-[var(--text-secondary)]">
          Price (₹)
        </span>
        <div className="flex items-center gap-2">
          <input
            className="field field-sm w-28"
            inputMode="numeric"
            placeholder="Min"
            aria-label="Minimum price in rupees"
            value={value.minPrice}
            onChange={(e) => set({ minPrice: e.target.value.replace(/\D/g, "") })}
          />
          <span aria-hidden className="text-[var(--text-secondary)]">–</span>
          <input
            className="field field-sm w-28"
            inputMode="numeric"
            placeholder="Max"
            aria-label="Maximum price in rupees"
            value={value.maxPrice}
            onChange={(e) => set({ maxPrice: e.target.value.replace(/\D/g, "") })}
          />
        </div>
      </div>

      <div role="group" aria-labelledby="f-year" className="flex flex-col gap-1.5">
        <span id="f-year" className="text-xs font-semibold uppercase tracking-wide text-[var(--text-secondary)]">
          Year
        </span>
        <div className="flex items-center gap-2">
          <select className="field field-sm w-24" aria-label="From year" value={value.minYear} onChange={(e) => set({ minYear: e.target.value })}>
            <option value="">Any</option>
            {years.map((y) => (
              <option key={y} value={y}>
                {y}
              </option>
            ))}
          </select>
          <span aria-hidden className="text-[var(--text-secondary)]">–</span>
          <select className="field field-sm w-24" aria-label="To year" value={value.maxYear} onChange={(e) => set({ maxYear: e.target.value })}>
            <option value="">Any</option>
            {years.map((y) => (
              <option key={y} value={y}>
                {y}
              </option>
            ))}
          </select>
        </div>
      </div>

      <label className="flex flex-col gap-1.5">
        <span className="text-xs font-semibold uppercase tracking-wide text-[var(--text-secondary)]">Sort</span>
        <select className="field field-sm w-48" value={value.sort} onChange={(e) => set({ sort: e.target.value as SortKey })}>
          {Object.entries(SORT_LABELS).map(([key, label]) => (
            <option key={key} value={key}>
              {label}
            </option>
          ))}
        </select>
      </label>

      <button
        type="button"
        className="self-start text-sm font-medium text-[var(--link)] hover:underline lg:ml-auto lg:self-end lg:pb-2"
        onClick={() => onChange(emptyFilters(sources))}
      >
        Reset filters
      </button>
    </section>
  );
}
