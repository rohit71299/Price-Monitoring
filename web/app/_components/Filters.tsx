"use client";

import { sourceLabel } from "./format";

export type FilterState = {
  sources: Set<string>;
  minPrice: string;
  maxPrice: string;
  minYear: string;
  maxYear: string;
};

export function emptyFilters(sources: Iterable<string>): FilterState {
  return { sources: new Set(sources), minPrice: "", maxPrice: "", minYear: "", maxYear: "" };
}

export function Filters({
  value,
  onChange,
  sources,
  years,
}: {
  value: FilterState;
  onChange: (next: FilterState) => void;
  sources: string[];
  years: number[];
}) {
  const set = (patch: Partial<FilterState>) => onChange({ ...value, ...patch });
  const toggle = (source: string) => {
    const next = new Set(value.sources);
    if (next.has(source)) next.delete(source);
    else next.add(source);
    set({ sources: next });
  };

  return (
    <fieldset className="flex flex-wrap items-end gap-x-6 gap-y-3 rounded-lg border border-[var(--border)] p-3 text-sm">
      <legend className="px-1 font-medium">Filters</legend>

      <div role="group" aria-label="Source" className="flex flex-wrap items-center gap-3">
        <span className="text-[var(--text-secondary)]">Source</span>
        {sources.map((s) => (
          <label key={s} className="flex items-center gap-1.5">
            <input type="checkbox" checked={value.sources.has(s)} onChange={() => toggle(s)} />
            {sourceLabel(s)}
          </label>
        ))}
      </div>

      <div role="group" aria-label="Price range" className="flex items-center gap-2">
        <span className="text-[var(--text-secondary)]">Price ₹</span>
        <input
          className="field w-28"
          inputMode="numeric"
          placeholder="Min"
          aria-label="Minimum price in rupees"
          value={value.minPrice}
          onChange={(e) => set({ minPrice: e.target.value.replace(/\D/g, "") })}
        />
        <span aria-hidden>–</span>
        <input
          className="field w-28"
          inputMode="numeric"
          placeholder="Max"
          aria-label="Maximum price in rupees"
          value={value.maxPrice}
          onChange={(e) => set({ maxPrice: e.target.value.replace(/\D/g, "") })}
        />
      </div>

      <div role="group" aria-label="Year" className="flex items-center gap-2">
        <span className="text-[var(--text-secondary)]">Year</span>
        <select className="field" aria-label="From year" value={value.minYear} onChange={(e) => set({ minYear: e.target.value })}>
          <option value="">Any</option>
          {years.map((y) => (
            <option key={y} value={y}>
              {y}
            </option>
          ))}
        </select>
        <span aria-hidden>–</span>
        <select className="field" aria-label="To year" value={value.maxYear} onChange={(e) => set({ maxYear: e.target.value })}>
          <option value="">Any</option>
          {years.map((y) => (
            <option key={y} value={y}>
              {y}
            </option>
          ))}
        </select>
      </div>

      <button type="button" className="text-[var(--link)] underline" onClick={() => onChange(emptyFilters(sources))}>
        Reset
      </button>
    </fieldset>
  );
}
