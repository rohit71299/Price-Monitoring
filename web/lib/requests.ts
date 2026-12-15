import "server-only";

import { dispatchScrape } from "./github";
import { db } from "./supabase";
import type { ScrapeRequest } from "./types";
import type { SearchInput } from "./validate";

const COLUMNS =
  "id, category, query, city, pincode, status, listings_found, error, requested_at, finished_at";
/** Reuse an identical request this recent instead of scraping again. */
const REUSE_MINUTES = 15;
/** Site-wide cap on new requests per hour, so the page can't be used to run up Actions minutes. */
const MAX_NEW_PER_HOUR = 60;

export class RateLimited extends Error {}

function escapeLike(value: string): string {
  return value.replace(/[\\%_]/g, (c) => `\\${c}`);
}

/**
 * Create a scrape request for a search with no results and start the scraper
 * workflow. An identical recent request (pending, running or just finished) is
 * returned instead of creating a new one.
 */
export async function createScrapeRequest(
  input: SearchInput,
): Promise<{ request: ScrapeRequest; dispatched: boolean; reused: boolean }> {
  const since = new Date(Date.now() - REUSE_MINUTES * 60_000).toISOString();
  let recent = db()
    .from("scrape_requests")
    .select(COLUMNS)
    .eq("category", input.category)
    .ilike("query", escapeLike(input.q))
    .gte("requested_at", since)
    .in("status", ["pending", "running", "done"])
    .order("requested_at", { ascending: false })
    .limit(1);
  recent = input.location ? recent.ilike("city", escapeLike(input.location)) : recent.is("city", null);
  const { data: existing, error: findError } = await recent;
  if (findError) throw new Error(findError.message);
  if (existing?.length) {
    return { request: existing[0] as ScrapeRequest, dispatched: true, reused: true };
  }

  const hourAgo = new Date(Date.now() - 3_600_000).toISOString();
  const { count, error: countError } = await db()
    .from("scrape_requests")
    .select("id", { count: "exact", head: true })
    .gte("requested_at", hourAgo);
  if (countError) throw new Error(countError.message);
  if ((count ?? 0) >= MAX_NEW_PER_HOUR) throw new RateLimited("Too many scrape requests; try later.");

  const { data, error } = await db()
    .from("scrape_requests")
    .insert({
      category: input.category,
      query: input.q,
      city: input.location || null,
      pincode: input.pincode || null,
    })
    .select(COLUMNS)
    .single();
  if (error) throw new Error(error.message);
  const request = data as ScrapeRequest;

  try {
    const dispatched = await dispatchScrape(request.id);
    return { request, dispatched, reused: false };
  } catch (err) {
    const message = err instanceof Error ? err.message : String(err);
    await db()
      .from("scrape_requests")
      .update({ status: "failed", error: message, finished_at: new Date().toISOString() })
      .eq("id", request.id);
    throw err;
  }
}

export async function getScrapeRequest(id: number): Promise<ScrapeRequest | null> {
  const { data, error } = await db().from("scrape_requests").select(COLUMNS).eq("id", id).maybeSingle();
  if (error) throw new Error(error.message);
  return data as ScrapeRequest | null;
}
