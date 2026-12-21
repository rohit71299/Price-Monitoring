# scrapers

Python 3.11. This directory is the `scrapers` package: run modules and tests from the
**repo root** (imports look like `scrapers.core.models`).

```
core/models.py        Listing dataclass (price = whole INR)
core/db.py            connect() + upsert_listings(): match by URL, log price changes
core/http.py          HttpClient: curl_cffi, random browser profile, timeouts, retries
core/base.py          BaseScraper: subclass per site, set `source`, implement search()
core/cli.py           shared CLI: query, city, --limit, --json
core/normalize.py     make/model/variant/year + group_key from titles across sites
registry.py           scrapers by category and source
pipeline.py           run jobs (one thread per site, sites in parallel) and save
run_scheduled.py      scrape config/popular.toml; exit 1 if a site returned nothing
run_request.py        process one scrape_requests row: pending -> running -> done/failed
automobile/cars24.py    Cars24 used cars (API: car-catalog-gateway-in.c24.tech)
automobile/cardekho.py  CarDekho used cars (API: listing.cardekho.com)
automobile/spinny.py    Spinny used cars (API: api.spinny.com)
motorcycle/common.py    bike makes, query parsing ("RE Classic 350"), city names
motorcycle/bikewale.py  BikeWale used bikes (API: www.bikewale.com/api/stocks)
motorcycle/bikedekho.py BikeDekho used bikes (API: api.bikedekho.com)
motorcycle/droom.py     Droom used bikes (search page's embedded data)
tests/                pytest; tests/fixtures holds saved API responses
```

## Setup (from the repo root)

```bash
python3.11 -m venv .venv && source .venv/bin/activate
pip install -e "scrapers[dev]"
pytest scrapers
```

## Cars24

```bash
python -m scrapers.automobile.cars24 "Tata Nexon" Delhi
python -m scrapers.automobile.cars24 "Maruti Swift" Bengaluru --limit 50 --json
python -m scrapers.automobile.cars24 "Mahindra"            # all India, any model
```

- Query = make + optional model. Makes use Cars24's names (`maruti`, `mercedes benz`,
  `landrover`); common aliases such as "Maruti Suzuki" and "Land Rover" are accepted.
- City = name, slug or Cars24 city id. "Delhi" means New Delhi (id 2); use
  "Delhi NCR" for the wider region. The city list is read from the Cars24 homepage.
- Cars24 filters by city only, so `pincode` is ignored for searching. A listing's
  pincode is its hub's, when the API includes the hub.

## CarDekho

```bash
python -m scrapers.automobile.cardekho "Tata Nexon" Delhi
python -m scrapers.automobile.cardekho "Maruti Swift" Bengaluru --limit 50 --json
```

- The search is a URL slug (`used-tata-nexon+cars+in+new-delhi`); CarDekho resolves
  the city itself. "Delhi" means New Delhi, as for Cars24; "Delhi NCR" is the region.
- CarDekho silently ignores a car or city it doesn't recognise and returns broader
  results; the scraper detects this and raises an error instead.
- No pincode in the API, so `pincode` is always None. Seller map locations are not stored.
- Cars24 cross-lists its cars on CarDekho, so the same car can appear under both sources.

## Spinny

```bash
python -m scrapers.automobile.spinny "Tata Nexon" Delhi
python -m scrapers.automobile.spinny "Hyundai Grand i10 Nios" Bengaluru --json
```

- "Tata Nexon" is sent as `model=nexon` (Spinny ignores the model when a make is also
  sent); results from other makes are dropped. "Tata" alone filters by make.
- Spinny's "Delhi" covers its Delhi hubs plus some Noida/Ghaziabad stock; "Delhi NCR"
  is the wider region. An unknown city raises an error; an unknown model returns nothing.
- `price` is the car price **before** the 1% TCS Spinny adds above ₹10 lakh, so it is
  comparable with the other sites. The taxed total is in `attributes["price_with_tax"]`.
- No pincode in the API, so `pincode` is always None.

## Used bikes (category `motorcycle`)

```bash
python -m scrapers.motorcycle.bikewale "Royal Enfield Classic 350" Delhi
python -m scrapers.motorcycle.bikedekho "Honda Activa" Mumbai --json
python -m scrapers.motorcycle.droom "Bajaj Pulsar"                # all India
```

- Query = make + optional model; the make list and aliases ("RE", "Harley Davidson") are
  in `motorcycle/common.py`. An unknown make raises an error. Models are matched on the
  listing's model/variant text, so "Bajaj Pulsar" covers every Pulsar.
- **BikeWale**: the search page gives the make/model/city ids, then the stocks API is paged
  by following its `nextPageUrl` (24 per page). An unknown city raises an error.
- **BikeDekho**: filters by make and city only (model filtering is done here), 20 per page.
  All-India results say "India" as the city, so the city is read from the listing link.
- **Droom**: one search page, at most 24 listings; city names are Droom's (`bengaluru`).
- None of the three gives a pincode. Seller names and phone numbers are not stored.

## Scheduled and on-demand runs

```bash
export DATABASE_URL=...                       # see .env.example
python -m scrapers.run_scheduled              # all of config/popular.toml
python -m scrapers.run_scheduled --no-save    # scrape only, print the summary
python -m scrapers.run_request 42             # process scrape request 42
```

- `run_scheduled` exits 1 when any site returned zero listings across all its searches;
  the workflow then opens or updates a `scraper-alert` issue.
- `run_request` marks the request `done` if at least one site searched successfully (zero
  listings is a valid answer for a typo or an out-of-stock car) and `failed` if every site errored.

## Normalisation

`core/normalize.py` turns each car into make / model / variant / year (+ fuel) and two keys,
saved as columns on `listings`:

- `group_key` `tata:nexon:2020`: same make, model and year on any site.
- `variant_key` `xz plus`: the variant without engine names, fuel, gearbox or emission tags,
  so "XZ PLUS PETROL" (Cars24), "1.2 Revotron XZ Plus" (CarDekho) and "XZ Plus" (Spinny) match.

Both are heuristics. Multi-word models need to be in `MULTIWORD_MODELS` when only a title is available.

## Database tests

`tests/test_db.py` runs only if `TEST_DATABASE_URL` is set. It **drops and recreates**
the tables in that database, so point it at a throwaway Postgres, e.g.:

```bash
docker run -d --rm --name pm-test-db -e POSTGRES_PASSWORD=test -p 55432:5432 postgres:17
# Postgres needs a few seconds to initialise; wait until it accepts connections.
until docker exec pm-test-db pg_isready -U postgres -h 127.0.0.1 -q; do sleep 1; done
TEST_DATABASE_URL=postgresql://postgres:test@localhost:55432/postgres pytest scrapers
docker stop pm-test-db
```
