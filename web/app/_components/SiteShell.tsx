import Link from "next/link";

import { sitesSentence, VERTICAL_LIST, VERTICALS, type VerticalSlug } from "@/lib/catalog";

import { SearchApp } from "./SearchApp";

function BrandMark() {
  return (
    <svg viewBox="0 0 32 32" className="h-8 w-8" aria-hidden>
      <rect width="32" height="32" rx="9" fill="url(#bm)" />
      <defs>
        <linearGradient id="bm" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#4a7dff" />
          <stop offset="1" stopColor="#e11d48" />
        </linearGradient>
      </defs>
      <path d="M7 19.5q0-2 2-2.4l3-.6q2-3.2 5.2-3.2h3.3q2 0 3.3 2.2l1.4.4q1.8.5 1.8 2.3v1.9q0 1-1 1H8q-1 0-1-1Z" fill="#fff" />
      <circle cx="11.5" cy="21" r="2.2" fill="#0a1224" />
      <circle cx="21.5" cy="21" r="2.2" fill="#0a1224" />
      <path d="M9 10.5l3-3M12 10.5h-3v-3" stroke="#fff" strokeWidth="1.6" fill="none" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function VerticalTabs({ current }: { current: VerticalSlug }) {
  return (
    <nav aria-label="What are you buying?" className="flex rounded-full border border-white/15 bg-white/10 p-1 text-sm backdrop-blur-md">
      {VERTICAL_LIST.map((v) => {
        const active = v.slug === current;
        return (
          <Link
            key={v.slug}
            href={`/${v.slug}`}
            aria-current={active ? "page" : undefined}
            className={`rounded-full px-4 py-1.5 font-semibold transition-colors ${
              active ? "bg-white text-slate-900 shadow-sm" : "text-blue-100/80 hover:text-white"
            }`}
          >
            {v.label}
          </Link>
        );
      })}
    </nav>
  );
}

/** Header, search page and footer for one vertical (/cars or /bikes). */
export function SiteShell({ vertical }: { vertical: VerticalSlug }) {
  const v = VERTICALS[vertical];
  return (
    <div className="flex flex-1 flex-col">
      <header className="absolute inset-x-0 top-0 z-20">
        <div className="mx-auto flex w-full max-w-6xl items-center justify-between px-4 py-4 text-white">
          <Link href="/" className="flex items-center gap-2.5" aria-label="Price Monitor home">
            <BrandMark />
            <span className="text-lg font-bold tracking-tight">
              Price<span className="text-blue-300">Monitor</span>
            </span>
          </Link>
          <div className="flex items-center gap-4">
            <span className="hidden text-sm text-blue-100/70 md:inline">Used-{v.noun} price comparison · India</span>
            <VerticalTabs current={vertical} />
          </div>
        </div>
      </header>

      <main className="flex flex-1 flex-col">
        <SearchApp key={vertical} vertical={vertical} />
      </main>

      <footer className="border-t border-[var(--border)] bg-[var(--surface)]">
        <div className="mx-auto flex w-full max-w-6xl flex-col gap-2 px-4 py-6 text-xs text-[var(--text-secondary)] sm:flex-row sm:justify-between">
          <p>Prices are collected from public listings and may have changed; always confirm on the seller’s site.</p>
          <p>Not affiliated with {sitesSentence(v.sources).replace(" and ", " or ")}. Logos belong to their owners.</p>
        </div>
      </footer>
    </div>
  );
}
