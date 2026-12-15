-- Price-Monitoring schema (Postgres / Supabase).
-- Prices are whole Indian rupees (INR). bigint, so high-value items
-- (property, vehicles) don't overflow.

-- ---------------------------------------------------------------------------
-- listings: current state of each listing, one row per URL.
-- ---------------------------------------------------------------------------
create table if not exists public.listings (
    id            bigint generated always as identity primary key,
    category      text        not null,
    source        text        not null,
    title         text        not null,
    price         bigint      not null check (price >= 0),
    url           text        not null unique,
    image_url     text,
    city          text,
    pincode       text        check (pincode ~ '^[1-9][0-9]{5}$'),
    attributes    jsonb       not null default '{}'::jsonb,
    -- Normalised identity (scrapers/core/normalize.py), for grouping the same
    -- car across sites. Null for non-automobile categories.
    make          text,
    model         text,
    variant       text,
    variant_key   text,
    fuel_type     text,
    year          smallint,
    group_key     text,                     -- e.g. 'tata:nexon:2020'
    scraped_at    timestamptz not null,
    first_seen_at timestamptz not null default now(),
    updated_at    timestamptz not null default now()
);

create index if not exists listings_category_city_idx on public.listings (category, city);
create index if not exists listings_source_idx        on public.listings (source);
create index if not exists listings_pincode_idx       on public.listings (pincode);

-- Upgrade path for databases created before the normalised columns existed.
alter table public.listings
    add column if not exists make        text,
    add column if not exists model       text,
    add column if not exists variant     text,
    add column if not exists variant_key text,
    add column if not exists fuel_type   text,
    add column if not exists year        smallint,
    add column if not exists group_key   text;

create index if not exists listings_group_key_idx on public.listings (group_key, variant_key);
create index if not exists listings_price_idx     on public.listings (category, price);

-- ---------------------------------------------------------------------------
-- price_history: one row per observed price change (plus the first price).
-- ---------------------------------------------------------------------------
create table if not exists public.price_history (
    id          bigint generated always as identity primary key,
    listing_id  bigint      not null references public.listings (id) on delete cascade,
    price       bigint      not null check (price >= 0),
    recorded_at timestamptz not null default now()
);

create index if not exists price_history_listing_time_idx
    on public.price_history (listing_id, recorded_at desc);

-- ---------------------------------------------------------------------------
-- scrape_requests: queue of scrape jobs (e.g. requested from the web app).
-- ---------------------------------------------------------------------------
create table if not exists public.scrape_requests (
    id             bigint generated always as identity primary key,
    category       text        not null,
    source         text,                       -- null = all sources
    city           text,
    pincode        text        check (pincode ~ '^[1-9][0-9]{5}$'),
    query          text,                       -- optional search term
    status         text        not null default 'pending'
                   check (status in ('pending', 'running', 'done', 'failed')),
    listings_found integer,
    error          text,
    requested_at   timestamptz not null default now(),
    started_at     timestamptz,
    finished_at    timestamptz
);

-- Workers poll for the oldest pending request.
create index if not exists scrape_requests_pending_idx
    on public.scrape_requests (requested_at) where status = 'pending';

-- ---------------------------------------------------------------------------
-- Row-level security.
-- Scrapers connect with the database connection string (bypasses RLS).
-- The browser (anon key) may read prices; scrape_requests is server-only
-- until we decide who may create them.
-- ---------------------------------------------------------------------------
alter table public.listings        enable row level security;
alter table public.price_history   enable row level security;
alter table public.scrape_requests enable row level security;

drop policy if exists "public read listings" on public.listings;
create policy "public read listings"
    on public.listings for select to anon, authenticated using (true);

drop policy if exists "public read price_history" on public.price_history;
create policy "public read price_history"
    on public.price_history for select to anon, authenticated using (true);

-- Explicit grants, in case the project doesn't grant new tables to the API roles
-- automatically. The web app uses the secret (service_role) key server-side.
-- Guarded so the file also runs on plain Postgres, where these roles don't exist.
do $$
begin
  if exists (select 1 from pg_roles where rolname = 'service_role') then
    grant select, insert, update, delete
      on public.listings, public.price_history, public.scrape_requests to service_role;
  end if;
  if exists (select 1 from pg_roles where rolname = 'anon') then
    grant select on public.listings, public.price_history to anon;
  end if;
  if exists (select 1 from pg_roles where rolname = 'authenticated') then
    grant select on public.listings, public.price_history to authenticated;
  end if;
end $$;
