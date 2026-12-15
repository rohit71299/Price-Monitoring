# Deploying Price Monitor

Three pieces, set up in this order:

1. **Supabase** holds the data (`supabase/schema.sql`).
2. **GitHub Actions** runs the scrapers: `scheduled.yml` twice a day, `on_demand.yml` when the web app asks.
3. **Vercel** hosts `web/`.

The workflows and the web app both need values from Supabase, so start there.

## 1. Supabase

1. Create a project at <https://supabase.com/dashboard> (region: Mumbai `ap-south-1` is closest to the sites).
   Save the database password you choose.
2. **SQL Editor → New query**, paste all of `supabase/schema.sql`, **Run**. It is safe to run again later.
3. Collect three values:
   - **Project URL**: Project Settings → Data API → *Project URL* (`https://<ref>.supabase.co`). This is `SUPABASE_URL`.
   - **Secret key**: Project Settings → API Keys → *Secret keys* → create/reveal one (`sb_secret_…`).
     The legacy `service_role` key also works. This is `SUPABASE_SECRET_KEY`. It bypasses row-level
     security: only ever put it in Vercel's server environment, never in client code or a `NEXT_PUBLIC_` variable.
   - **Database connection string**: **Connect** (top bar) → *Session pooler* → URI, with your password filled in:
     `postgresql://postgres.<ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres`.
     This is `DATABASE_URL`. Use the session pooler, not the "Direct connection": GitHub's runners only
     have IPv4 and the direct host is IPv6-only.

## 2. GitHub: token for the web app, and the Actions secret

### 2a. Token the web app uses to start on_demand.yml

1. GitHub → your avatar → **Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token**.
2. Name: `price-monitor-dispatch`. Expiration: your choice (note the date; the web app's scrape
   requests fail with "Could not start a scrape" once it expires).
3. Repository access: **Only select repositories → rohit71299/Price-Monitoring**.
4. Permissions → Repository permissions → **Contents: Read and write** (required by the
   `repository_dispatch` API). Nothing else.
5. Generate and copy it. This is `GITHUB_DISPATCH_TOKEN` (used in Vercel, step 3).

### 2b. Actions secret for the scrapers

Repo → **Settings → Secrets and variables → Actions → New repository secret**:

| Name | Value |
|---|---|
| `DATABASE_URL` | the session pooler connection string from step 1 |

Or with the GitHub CLI: `gh secret set DATABASE_URL --repo rohit71299/Price-Monitoring` (it prompts for the value).

That is the only secret. The alert step uses the workflow's built-in `GITHUB_TOKEN`
(the workflows request `issues: write` themselves).

### 2c. Check the workflows run

Workflows only run from the default branch, so the code must be on `main`.

1. Repo → **Actions** → enable workflows if asked.
2. **Scheduled scrape → Run workflow**. It takes about 5–10 minutes. The run summary shows a table per site;
   rows appear in Supabase's `listings` table.
3. If a site returns nothing, or the run fails, an issue labelled `scraper-alert` is opened (or commented on).
   You get notified as long as you watch the repo (the default for your own repos).

Note: GitHub pauses scheduled workflows in public repos after 60 days without commits. Re-enable it from the Actions tab.

## 3. Vercel (web/)

1. <https://vercel.com/new> → **Import Git Repository** → `rohit71299/Price-Monitoring`.
2. **Root Directory: `web`** (Edit → choose `web`). Framework preset: Next.js (detected). Leave build settings as they are.
3. **Environment Variables**: add these for Production (and Preview if you use preview deployments):

   | Name | Value |
   |---|---|
   | `SUPABASE_URL` | `https://<ref>.supabase.co` |
   | `SUPABASE_SECRET_KEY` | the secret key from step 1 |
   | `GITHUB_DISPATCH_TOKEN` | the fine-grained token from step 2a |
   | `GITHUB_REPOSITORY` | `rohit71299/Price-Monitoring` |

   None of these start with `NEXT_PUBLIC_`, so none reach the browser.
4. **Deploy**.

Or with the Vercel CLI, from `web/`:

```bash
npx vercel link                                   # pick/create the project; set root to web/
npx vercel env add SUPABASE_URL production        # paste each value when prompted
npx vercel env add SUPABASE_SECRET_KEY production
npx vercel env add GITHUB_DISPATCH_TOKEN production
npx vercel env add GITHUB_REPOSITORY production
npx vercel --prod
```

Changing an environment variable later needs a redeploy (Deployments → ⋯ → Redeploy) to take effect.

### Check it end to end

1. Open the site, search **Tata Nexon** in **Delhi**. After the first scheduled run, results show immediately.
2. Search something not scraped yet (e.g. **Honda Amaze**, **Pune**). The page says it's checking the
   sites, and **Actions → On-demand scrape** shows a new run. Results appear in 1–3 minutes.
3. If it says "Could not start a scrape": check `GITHUB_DISPATCH_TOKEN`/`GITHUB_REPOSITORY` in Vercel
   (Logs show the GitHub API's error), then redeploy.

You can also trigger the on-demand workflow without the web app:

```bash
curl -X POST https://api.github.com/repos/rohit71299/Price-Monitoring/dispatches \
  -H "Authorization: Bearer $GITHUB_DISPATCH_TOKEN" -H "Accept: application/vnd.github+json" \
  -d '{"event_type":"scrape_request","client_payload":{"request_id":1}}'
```

(`request_id` must be a `pending` row in `scrape_requests`.)
