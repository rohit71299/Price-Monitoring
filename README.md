# Price-Monitoring

Track product prices over time. A set of Python scrapers collects prices, and a Next.js web app displays them.

## Layout

```
.
├── .github/workflows/   scheduled.yml (popular searches, twice a day) · on_demand.yml (one request)
├── scrapers/   Python 3.11 package — core/ (models, DB, HTTP, normalize), automobile/ (cars24,
│               cardekho, spinny), run_scheduled.py, run_request.py, config/popular.toml
├── supabase/   schema.sql — listings, price_history, scrape_requests
├── web/        Next.js (App Router, TypeScript, Tailwind) — search page and API routes
└── docs/       DEPLOY.md — Supabase, GitHub secrets, Vercel
```

How it fits together: the scheduled workflow scrapes popular models into Supabase. The web
app searches what's saved; when a search finds nothing, it creates a `scrape_requests` row and
triggers `on_demand.yml`, then polls the request until the results are in.

## Prerequisites

- Python 3.11
- Node.js 20.9+ and npm

## Setup

```bash
git clone https://github.com/rohit71299/Price-Monitoring.git
cd Price-Monitoring
cp .env.example .env              # used by scrapers (DATABASE_URL)
cp .env.example web/.env.local    # used by Next.js
```

### Scrapers

Run from the repo root (the `scrapers/` directory is a Python package):

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -e "scrapers[dev]"
pytest scrapers        # DB tests need TEST_DATABASE_URL, see scrapers/README.md
python -m scrapers.automobile.cars24 "Tata Nexon" Delhi
```

### Database

Run [supabase/schema.sql](supabase/schema.sql) in the Supabase SQL editor (it is
idempotent). Put the project's Postgres connection string in `DATABASE_URL`.

### Web

```bash
cd web
npm install
npm run dev            # http://localhost:3000 (needs SUPABASE_URL / SUPABASE_SECRET_KEY in web/.env.local)
```

Without `GITHUB_DISPATCH_TOKEN`, a search with no results still creates a scrape request;
process it yourself with `python -m scrapers.run_request <id>`.

### Deploy

See [docs/DEPLOY.md](docs/DEPLOY.md).

## Environment variables

See [.env.example](.env.example). Real `.env` files are git-ignored.
