"use client";

import { useMemo, useRef, useState, type FormEvent } from "react";

import { CATEGORIES, DEFAULT_LOCATION, DEFAULT_PINCODE, SOURCE_LABELS } from "@/lib/catalog";
import type { Listing, ScrapeRequest } from "@/lib/types";

import { emptyFilters, Filters, type FilterState } from "./Filters";
import { ResultsTable } from "./ResultsTable";

const POLL_MS = 4000;
const POLL_TIMEOUT_MS = 6 * 60_000;

type Form = { q: string; category: string; location: string; pincode: string };

type Phase =
  | { kind: "idle" }
  | { kind: "searching" }
  | { kind: "results"; listings: Listing[] }
  | { kind: "scraping"; request: ScrapeRequest; dispatched: boolean }
  | { kind: "none"; request: ScrapeRequest | null }
  | { kind: "error"; message: string };

async function getJSON<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, { cache: "no-store", ...init });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.error ?? `HTTP ${res.status}`);
  return body as T;
}

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

export function SearchApp() {
  const [form, setForm] = useState<Form>({
    q: "",
    category: CATEGORIES[0].value,
    location: DEFAULT_LOCATION,
    pincode: DEFAULT_PINCODE,
  });
  const [phase, setPhase] = useState<Phase>({ kind: "idle" });
  const [filters, setFilters] = useState<FilterState>(emptyFilters([]));
  // Each search gets a number; older async work stops when a newer search starts.
  const generation = useRef(0);

  const params = (f: Form) =>
    new URLSearchParams({ q: f.q, category: f.category, location: f.location, pincode: f.pincode });

  async function search(f: Form, gen: number, allowScrape: boolean) {
    setPhase({ kind: "searching" });
    const { results } = await getJSON<{ results: Listing[] }>(`/api/search?${params(f)}`);
    if (gen !== generation.current) return;
    if (results.length) {
      setFilters(emptyFilters(new Set(results.map((l) => l.source))));
      setPhase({ kind: "results", listings: results });
      return;
    }
    if (!allowScrape) {
      setPhase({ kind: "none", request: null });
      return;
    }
    await scrape(f, gen);
  }

  async function scrape(f: Form, gen: number) {
    const created = await getJSON<{ request: ScrapeRequest; dispatched: boolean }>("/api/scrape-requests", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(f),
    });
    const { dispatched } = created;
    let { request } = created;
    const started = Date.now();
    while (gen === generation.current) {
      setPhase({ kind: "scraping", request, dispatched });
      if (request.status === "done" || request.status === "failed") break;
      if (Date.now() - started > POLL_TIMEOUT_MS) {
        setPhase({ kind: "error", message: "The scrape is taking too long. Try searching again in a few minutes." });
        return;
      }
      await sleep(POLL_MS);
      ({ request } = await getJSON<{ request: ScrapeRequest }>(`/api/scrape-requests/${request.id}`));
    }
    if (gen !== generation.current) return;
    if (request.status === "failed") {
      setPhase({ kind: "error", message: "Scraping failed on every site. Please try again later." });
      return;
    }
    const { results } = await getJSON<{ results: Listing[] }>(`/api/search?${params(f)}`);
    if (gen !== generation.current) return;
    if (results.length) {
      setFilters(emptyFilters(new Set(results.map((l) => l.source))));
      setPhase({ kind: "results", listings: results });
    } else {
      setPhase({ kind: "none", request });
    }
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    const f = { ...form, q: form.q.trim(), location: form.location.trim() };
    const gen = ++generation.current;
    search(f, gen, true).catch((err: Error) => {
      if (gen === generation.current) setPhase({ kind: "error", message: err.message });
    });
  }

  const listings = useMemo(() => (phase.kind === "results" ? phase.listings : []), [phase]);
  const sources = useMemo(() => [...new Set(listings.map((l) => l.source))].sort(), [listings]);
  const years = useMemo(
    () => [...new Set(listings.map((l) => l.year).filter((y): y is number => !!y))].sort((a, b) => b - a),
    [listings],
  );
  const visible = useMemo(() => {
    const minP = filters.minPrice ? Number(filters.minPrice) : -Infinity;
    const maxP = filters.maxPrice ? Number(filters.maxPrice) : Infinity;
    const minY = filters.minYear ? Number(filters.minYear) : -Infinity;
    const maxY = filters.maxYear ? Number(filters.maxYear) : Infinity;
    const yearFiltered = filters.minYear || filters.maxYear;
    return listings
      .filter(
        (l) =>
          filters.sources.has(l.source) &&
          l.price >= minP &&
          l.price <= maxP &&
          (!yearFiltered || (l.year !== null && l.year >= minY && l.year <= maxY)),
      )
      .sort((a, b) => a.price - b.price);
  }, [listings, filters]);

  const busy = phase.kind === "searching" || phase.kind === "scraping";
  const sites = Object.values(SOURCE_LABELS).join(", ");

  return (
    <div className="flex flex-col gap-6">
      <form onSubmit={onSubmit} className="grid gap-3 rounded-lg border border-[var(--border)] bg-[var(--surface-2)] p-4 sm:grid-cols-[2fr_1fr_1fr_1fr_auto] sm:items-end">
        <label className="flex flex-col gap-1 text-sm">
          <span className="font-medium">Product</span>
          <input
            className="field"
            required
            minLength={2}
            maxLength={80}
            placeholder="e.g. Tata Nexon"
            value={form.q}
            onChange={(e) => setForm({ ...form, q: e.target.value })}
          />
        </label>
        <label className="flex flex-col gap-1 text-sm">
          <span className="font-medium">Category</span>
          <select className="field" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>
            {CATEGORIES.map((c) => (
              <option key={c.value} value={c.value}>
                {c.label}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-sm">
          <span className="font-medium">Location</span>
          <input
            className="field"
            maxLength={60}
            value={form.location}
            onChange={(e) => setForm({ ...form, location: e.target.value })}
          />
        </label>
        <label className="flex flex-col gap-1 text-sm">
          <span className="font-medium">Pincode</span>
          <input
            className="field"
            inputMode="numeric"
            pattern="[1-9][0-9]{5}"
            title="6-digit pincode"
            maxLength={6}
            value={form.pincode}
            onChange={(e) => setForm({ ...form, pincode: e.target.value.replace(/\D/g, "") })}
          />
        </label>
        <button
          type="submit"
          disabled={busy}
          className="h-10 rounded-md bg-[var(--accent)] px-5 font-medium text-white hover:opacity-90 disabled:opacity-60"
        >
          {busy ? "Searching…" : "Search"}
        </button>
      </form>

      <div aria-live="polite" className="flex flex-col gap-4">
        {phase.kind === "searching" && <p className="text-[var(--text-secondary)]">Searching saved listings…</p>}

        {phase.kind === "scraping" && (
          <div className="rounded-lg border border-[var(--border)] p-4">
            <p className="font-medium">No saved listings yet — checking {sites} now.</p>
            <p className="mt-1 text-sm text-[var(--text-secondary)]">
              Request #{phase.request.id}: {phase.request.status}. This usually takes 1–3 minutes; results appear here
              automatically.
            </p>
            {!phase.dispatched && (
              <p className="mt-2 text-sm text-amber-700 dark:text-amber-400">
                Automatic scraping isn’t configured on this server. Run{" "}
                <code>python -m scrapers.run_request {phase.request.id}</code> to process it.
              </p>
            )}
          </div>
        )}

        {phase.kind === "none" && (
          <p className="rounded-lg border border-[var(--border)] p-4">
            No listings found for “{form.q}”{form.location ? ` in ${form.location}` : ""} on {sites}.
            {phase.request && " We just checked every site."} Try a different spelling, a nearby city, or just the make.
          </p>
        )}

        {phase.kind === "error" && (
          <p role="alert" className="rounded-lg border border-red-300 p-4 text-red-800 dark:border-red-800 dark:text-red-300">
            {phase.message}
          </p>
        )}

        {phase.kind === "results" && (
          <>
            <Filters value={filters} onChange={setFilters} sources={sources} years={years} />
            <p className="text-sm text-[var(--text-secondary)]">
              {visible.length} of {listings.length} listings, lowest price first
            </p>
            {visible.length > 0 ? (
              <ResultsTable listings={visible} />
            ) : (
              <p className="text-[var(--text-secondary)]">No listings match these filters.</p>
            )}
          </>
        )}
      </div>
    </div>
  );
}
