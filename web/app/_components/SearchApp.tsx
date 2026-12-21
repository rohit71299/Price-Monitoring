"use client";

import { useMemo, useRef, useState, type FormEvent, type ReactNode } from "react";

import { CATEGORIES, DEFAULT_LOCATION, DEFAULT_PINCODE, POPULAR_SEARCHES, SOURCES } from "@/lib/catalog";
import type { Listing, ScrapeRequest } from "@/lib/types";

import { HeroCar } from "./CarArt";
import { emptyFilters, Filters, type FilterState, type SortKey } from "./Filters";
import { formatINR, formatINRShort, median } from "./format";
import { HistoryDialog } from "./HistoryDialog";
import { ResultsGrid } from "./ResultsGrid";
import { ResultsTable } from "./ResultsTable";
import { SiteLogo } from "./SiteLogo";

const POLL_MS = 4000;
const POLL_TIMEOUT_MS = 6 * 60_000;
const PAGE = 24;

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

/** Returns a function that says whether `ms` has passed since it was created. */
function deadline(ms: number): () => boolean {
  const end = Date.now() + ms;
  return () => Date.now() > end;
}

const km = (l: Listing) => (typeof l.attributes.odometer_km === "number" ? l.attributes.odometer_km : Infinity);

const SORTERS: Record<SortKey, (a: Listing, b: Listing) => number> = {
  "price-asc": (a, b) => a.price - b.price,
  "price-desc": (a, b) => b.price - a.price,
  "year-desc": (a, b) => (b.year ?? 0) - (a.year ?? 0) || a.price - b.price,
  "km-asc": (a, b) => km(a) - km(b) || a.price - b.price,
};

const SITE_KEYS = Object.keys(SOURCES);
const SITE_NAMES = Object.values(SOURCES).map((s) => s.label);
const sitesSentence = `${SITE_NAMES.slice(0, -1).join(", ")} and ${SITE_NAMES.at(-1)}`;

export function SearchApp() {
  const [form, setForm] = useState<Form>({
    q: "",
    category: CATEGORIES[0].value,
    location: DEFAULT_LOCATION,
    pincode: DEFAULT_PINCODE,
  });
  const [submitted, setSubmitted] = useState<Form | null>(null);
  const [phase, setPhase] = useState<Phase>({ kind: "idle" });
  const [filters, setFilters] = useState<FilterState>(emptyFilters([]));
  const [view, setView] = useState<"cards" | "table">("cards");
  const [shown, setShown] = useState(PAGE);
  const [history, setHistory] = useState<Listing | null>(null);
  const resultsRef = useRef<HTMLDivElement>(null);
  // Each search gets a number; older async work stops when a newer search starts.
  const generation = useRef(0);

  const params = (f: Form) =>
    new URLSearchParams({ q: f.q, category: f.category, location: f.location, pincode: f.pincode });

  function showResults(results: Listing[]) {
    setFilters(emptyFilters(new Set(results.map((l) => l.source))));
    setShown(PAGE);
    setPhase({ kind: "results", listings: results });
  }

  async function search(f: Form, gen: number) {
    setPhase({ kind: "searching" });
    const { results } = await getJSON<{ results: Listing[] }>(`/api/search?${params(f)}`);
    if (gen !== generation.current) return;
    if (results.length) showResults(results);
    else await scrape(f, gen);
  }

  async function scrape(f: Form, gen: number) {
    const created = await getJSON<{ request: ScrapeRequest; dispatched: boolean }>("/api/scrape-requests", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(f),
    });
    const { dispatched } = created;
    let { request } = created;
    const expired = deadline(POLL_TIMEOUT_MS);
    while (gen === generation.current) {
      setPhase({ kind: "scraping", request, dispatched });
      if (request.status === "done" || request.status === "failed") break;
      if (expired()) {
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
    if (results.length) showResults(results);
    else setPhase({ kind: "none", request });
  }

  function run(next: Form) {
    const f = { ...next, q: next.q.trim(), location: next.location.trim() };
    const gen = ++generation.current;
    setSubmitted(f);
    requestAnimationFrame(() => resultsRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }));
    search(f, gen).catch((err: Error) => {
      if (gen === generation.current) setPhase({ kind: "error", message: err.message });
    });
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    run(form);
  }

  function quickSearch(q: string) {
    const next = { ...form, q };
    setForm(next);
    run(next);
  }

  const listings = useMemo(() => (phase.kind === "results" ? phase.listings : []), [phase]);
  const sources = useMemo(() => [...new Set(listings.map((l) => l.source))].sort(), [listings]);
  const counts = useMemo(() => {
    const c: Record<string, number> = {};
    for (const l of listings) c[l.source] = (c[l.source] ?? 0) + 1;
    return c;
  }, [listings]);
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
      .sort(SORTERS[filters.sort]);
  }, [listings, filters]);

  const prices = useMemo(() => visible.map((l) => l.price), [visible]);
  const cheapest = prices.length ? Math.min(...prices) : null;
  const typical = useMemo(() => median(prices), [prices]);
  const best = visible.find((l) => l.price === cheapest) ?? null;

  const busy = phase.kind === "searching" || phase.kind === "scraping";
  const where = submitted?.location ? ` in ${submitted.location}` : "";

  return (
    <>
      {/* ---------- Hero + search ---------- */}
      <section className="hero">
        <div className="hero-grid" aria-hidden />
        <div className="relative mx-auto grid w-full max-w-6xl items-center gap-6 px-4 pb-24 pt-24 sm:pb-28 sm:pt-28 lg:grid-cols-[1.05fr_1fr]">
          <div>
            <p className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/5 px-3 py-1 text-xs font-medium text-blue-100">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" aria-hidden /> Live prices from {SITE_NAMES.length} sites
            </p>
            <h1 className="mt-4 text-4xl font-bold leading-[1.1] tracking-tight sm:text-5xl">
              Find the best price on your{" "}
              <span className="bg-gradient-to-r from-amber-300 to-rose-400 bg-clip-text text-transparent">next car</span>
            </h1>
            <p className="mt-4 max-w-lg text-base text-blue-100/80 sm:text-lg">
              One search compares used-car listings on {sitesSentence}, highlights the cheapest, and tracks how prices
              change.
            </p>
          </div>
          <div className="relative mx-auto w-full max-w-md lg:max-w-none">
            <div className="float-tag absolute -top-2 right-6 z-10 hidden sm:block rounded-xl border border-white/15 bg-white/10 px-3.5 py-2 text-sm shadow-lg backdrop-blur-md">
              <div className="text-xs text-blue-100/80">Lowest across {SITE_NAMES.length} sites</div>
              <div className="font-bold">
                <span className="text-emerald-300">★</span> Cheapest highlighted
              </div>
            </div>
            <HeroCar className="w-full drop-shadow-2xl" />
          </div>
        </div>
      </section>

      <div className="relative z-10 mx-auto -mt-20 w-full max-w-6xl px-4">
        <form onSubmit={onSubmit} className="card grid gap-3 p-4 shadow-[var(--shadow-lg)] sm:p-5 md:grid-cols-[2.2fr_1fr_1.2fr_0.9fr_auto] md:items-end">
          <Field label="Which car?">
            <input
              className="field text-base"
              required
              minLength={2}
              maxLength={80}
              placeholder="e.g. Tata Nexon, Hyundai Creta"
              value={form.q}
              onChange={(e) => setForm({ ...form, q: e.target.value })}
            />
          </Field>
          <Field label="Category">
            <select className="field" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>
              {CATEGORIES.map((c) => (
                <option key={c.value} value={c.value}>
                  {c.label}
                </option>
              ))}
            </select>
          </Field>
          <Field label="City">
            <input
              className="field"
              maxLength={60}
              value={form.location}
              onChange={(e) => setForm({ ...form, location: e.target.value })}
            />
          </Field>
          <Field label="Pincode">
            <input
              className="field"
              inputMode="numeric"
              pattern="[1-9][0-9]{5}"
              title="6-digit pincode"
              maxLength={6}
              value={form.pincode}
              onChange={(e) => setForm({ ...form, pincode: e.target.value.replace(/\D/g, "") })}
            />
          </Field>
          <button type="submit" disabled={busy} className="btn-primary h-11 px-6">
            {busy ? (
              <>
                <span className="h-4 w-4 animate-spin rounded-full border-2 border-white/40 border-t-white" aria-hidden />
                Searching
              </>
            ) : (
              <>
                <SearchIcon /> Compare prices
              </>
            )}
          </button>
        </form>

        <div className="mt-4 flex flex-col gap-3 text-sm sm:flex-row sm:items-center sm:justify-between">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-[var(--text-secondary)]">Popular:</span>
            {POPULAR_SEARCHES.map((q) => (
              <button key={q} type="button" className="chip" disabled={busy} onClick={() => quickSearch(q)}>
                {q}
              </button>
            ))}
          </div>
        </div>

        <div className="mt-6 flex flex-wrap items-center gap-x-6 gap-y-3 rounded-2xl border border-dashed border-[var(--border)] px-4 py-3">
          <span className="text-xs font-semibold uppercase tracking-wide text-[var(--text-secondary)]">
            Comparing prices on
          </span>
          {SITE_KEYS.map((s) => (
            <SiteLogo key={s} source={s} size={28} className="text-base" />
          ))}
        </div>
      </div>

      {/* ---------- Results ---------- */}
      <div ref={resultsRef} className="mx-auto w-full max-w-6xl scroll-mt-4 px-4 pb-16 pt-8">
        <div aria-live="polite" className="flex flex-col gap-5">
          {phase.kind === "idle" && <HowItWorks />}

          {phase.kind === "searching" && <Skeleton />}

          {phase.kind === "scraping" && <ScrapeProgress phase={phase} query={submitted?.q ?? ""} where={where} />}

          {phase.kind === "none" && (
            <Notice title={`No listings for “${submitted?.q}”${where} yet`}>
              {phase.request ? `We just checked ${sitesSentence}. ` : ""}Try a different spelling, a nearby city, or
              just the make (for example “Hyundai”).
            </Notice>
          )}

          {phase.kind === "error" && (
            <div role="alert" className="card border-red-300 p-5 text-red-800 dark:border-red-900 dark:text-red-300">
              <p className="font-semibold">Something went wrong</p>
              <p className="mt-1 text-sm">{phase.message}</p>
            </div>
          )}

          {phase.kind === "results" && (
            <>
              <div className="flex flex-col gap-1">
                <h2 className="text-2xl font-bold tracking-tight">
                  {submitted?.q}
                  <span className="font-normal text-[var(--text-secondary)]">{where}</span>
                </h2>
                <p className="text-sm text-[var(--text-secondary)]">
                  {listings.length} listings across {sources.length} {sources.length === 1 ? "site" : "sites"}
                </p>
              </div>

              <div className="grid gap-4 sm:grid-cols-3">
                <Stat label="Lowest price" tone="best">
                  <div className="text-2xl font-bold tabular-nums">{cheapest !== null ? formatINR(cheapest) : "—"}</div>
                  {best && (
                    <div className="mt-1 flex items-center gap-1.5 text-sm text-[var(--text-secondary)]">
                      on <SiteLogo source={best.source} size={16} />
                    </div>
                  )}
                </Stat>
                <Stat label="Typical price">
                  <div className="text-2xl font-bold tabular-nums">{typical !== null ? formatINR(typical) : "—"}</div>
                  {prices.length > 1 && (
                    <div className="mt-1 text-sm text-[var(--text-secondary)] tabular-nums">
                      Range {formatINRShort(Math.min(...prices))} – {formatINRShort(Math.max(...prices))}
                    </div>
                  )}
                </Stat>
                <Stat label="Listings by site">
                  <div className="flex flex-wrap gap-x-4 gap-y-1.5 pt-1">
                    {sources.map((s) => (
                      <span key={s} className="inline-flex items-center gap-1.5 text-sm">
                        <SiteLogo source={s} size={18} showName={false} />
                        <span className="font-bold tabular-nums">{counts[s]}</span>
                        <span className="text-[var(--text-secondary)]">{SOURCES[s]?.label ?? s}</span>
                      </span>
                    ))}
                  </div>
                </Stat>
              </div>

              <Filters value={filters} onChange={(f) => (setFilters(f), setShown(PAGE))} sources={sources} years={years} counts={counts} />

              <div className="flex items-center justify-between gap-3">
                <p className="text-sm text-[var(--text-secondary)]">
                  Showing {Math.min(shown, visible.length)} of {visible.length}
                  {visible.length !== listings.length ? ` matching (${listings.length} total)` : ""}
                </p>
                <div role="group" aria-label="View" className="inline-flex rounded-lg border border-[var(--border)] bg-[var(--surface)] p-0.5 text-sm">
                  {(["cards", "table"] as const).map((v) => (
                    <button
                      key={v}
                      type="button"
                      aria-pressed={view === v}
                      onClick={() => setView(v)}
                      className={`rounded-md px-3 py-1.5 font-medium capitalize ${
                        view === v ? "bg-[var(--accent)] text-white" : "text-[var(--text-secondary)] hover:text-[var(--foreground)]"
                      }`}
                    >
                      {v}
                    </button>
                  ))}
                </div>
              </div>

              {visible.length === 0 ? (
                <Notice title="No listings match these filters">Widen the price or year range, or turn a site back on.</Notice>
              ) : view === "cards" ? (
                <ResultsGrid listings={visible.slice(0, shown)} cheapest={cheapest} typical={typical} onHistory={setHistory} />
              ) : (
                <ResultsTable listings={visible.slice(0, shown)} cheapest={cheapest} onHistory={setHistory} />
              )}

              {shown < visible.length && (
                <button type="button" className="btn-ghost mx-auto h-11 px-6" onClick={() => setShown((n) => n + PAGE)}>
                  Show more ({visible.length - shown} more)
                </button>
              )}
            </>
          )}
        </div>
      </div>

      <HistoryDialog listing={history} onClose={() => setHistory(null)} />
    </>
  );
}

/* ---------------------------------------------------------------------------------------------- */

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="flex flex-col gap-1.5 text-sm">
      <span className="font-semibold">{label}</span>
      {children}
    </label>
  );
}

function SearchIcon() {
  return (
    <svg viewBox="0 0 20 20" className="h-4 w-4" aria-hidden fill="none" stroke="currentColor" strokeWidth="2">
      <circle cx="8.5" cy="8.5" r="5.5" />
      <path d="m13 13 4 4" strokeLinecap="round" />
    </svg>
  );
}

function Stat({ label, tone, children }: { label: string; tone?: "best"; children: ReactNode }) {
  return (
    <div className={`card p-4 ${tone === "best" ? "border-[var(--best-border)] bg-[var(--best-bg)]" : ""}`}>
      <div className="text-xs font-semibold uppercase tracking-wide text-[var(--text-secondary)]">{label}</div>
      <div className="mt-1.5">{children}</div>
    </div>
  );
}

function Notice({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="card p-6 text-center">
      <p className="text-lg font-semibold">{title}</p>
      <p className="mx-auto mt-1 max-w-xl text-sm text-[var(--text-secondary)]">{children}</p>
    </div>
  );
}

function Skeleton() {
  return (
    <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3" aria-label="Loading listings">
      {Array.from({ length: 6 }, (_, i) => (
        <div key={i} className="card overflow-hidden">
          <div className="shimmer aspect-[16/10]" />
          <div className="flex flex-col gap-2 p-4">
            <div className="shimmer h-4 w-3/4 rounded" />
            <div className="shimmer h-3 w-1/3 rounded" />
            <div className="shimmer mt-3 h-7 w-1/2 rounded" />
          </div>
        </div>
      ))}
    </div>
  );
}

const STEPS = [
  { key: "pending", label: "Request queued" },
  { key: "running", label: "Checking every site" },
  { key: "done", label: "Saving the best prices" },
] as const;

function ScrapeProgress({
  phase,
  query,
  where,
}: {
  phase: { request: ScrapeRequest; dispatched: boolean };
  query: string;
  where: string;
}) {
  const current = STEPS.findIndex((s) => s.key === phase.request.status);
  return (
    <div className="card p-6">
      <div className="flex flex-col items-center gap-2 text-center">
        <div className="flex items-center gap-3">
          {SITE_KEYS.map((s, i) => (
            <span key={s} className="animate-pulse" style={{ animationDelay: `${i * 200}ms` }}>
              <SiteLogo source={s} size={36} showName={false} />
            </span>
          ))}
        </div>
        <p className="mt-2 text-lg font-semibold">
          Fetching fresh listings for “{query}”{where}
        </p>
        <p className="text-sm text-[var(--text-secondary)]">
          We didn’t have this one saved, so we’re checking {sitesSentence} now. Results appear here automatically —
          usually within a minute.
        </p>
      </div>
      <ol className="mx-auto mt-5 grid max-w-xl gap-2 sm:grid-cols-3">
        {STEPS.map((s, i) => {
          const state = i < current ? "done" : i === current ? "active" : "todo";
          return (
            <li
              key={s.key}
              className={`flex items-center gap-2 rounded-lg border px-3 py-2 text-sm ${
                state === "active"
                  ? "border-[var(--accent)] bg-[var(--accent-soft)] font-medium"
                  : state === "done"
                    ? "border-[var(--best-border)] text-[var(--saving)]"
                    : "border-[var(--border)] text-[var(--text-secondary)]"
              }`}
              aria-current={state === "active" ? "step" : undefined}
            >
              <span aria-hidden>{state === "done" ? "✓" : state === "active" ? "●" : "○"}</span>
              {s.label}
            </li>
          );
        })}
      </ol>
      <p className="mt-4 text-center text-xs text-[var(--text-secondary)]">Request #{phase.request.id}</p>
      {!phase.dispatched && (
        <p className="mt-3 rounded-lg bg-amber-50 p-3 text-center text-sm text-amber-800 dark:bg-amber-950/40 dark:text-amber-300">
          Automatic scraping isn’t configured on this server. Run{" "}
          <code className="font-mono">python -m scrapers.run_request {phase.request.id}</code> to process it.
        </p>
      )}
    </div>
  );
}

function HowItWorks() {
  const steps = [
    { n: "1", title: "Search once", text: "Type a make and model, pick your city." },
    { n: "2", title: "We compare", text: `Listings from ${sitesSentence}, side by side.` },
    { n: "3", title: "Pick the best deal", text: "Cheapest highlighted, with each listing’s price history." },
  ];
  return (
    <section aria-labelledby="how" className="pt-2">
      <h2 id="how" className="text-xl font-bold tracking-tight">
        How it works
      </h2>
      <ol className="mt-4 grid gap-4 sm:grid-cols-3">
        {steps.map((s) => (
          <li key={s.n} className="card flex gap-4 p-5">
            <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[var(--accent-soft)] font-bold text-[var(--accent)]">
              {s.n}
            </span>
            <div>
              <p className="font-semibold">{s.title}</p>
              <p className="mt-0.5 text-sm text-[var(--text-secondary)]">{s.text}</p>
            </div>
          </li>
        ))}
      </ol>
    </section>
  );
}
