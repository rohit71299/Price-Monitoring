import "server-only";

import { db } from "./supabase";
import type { Listing } from "./types";
import type { SearchInput } from "./validate";

/** Listings older than this are treated as gone from the site. */
export const MAX_AGE_DAYS = 7;
const MAX_RESULTS = 500;

// Sites spell some cities differently from what people type.
const CITY_ALIASES: Record<string, string> = {
  bengaluru: "bangalore",
  gurugram: "gurgaon",
  bombay: "mumbai",
  madras: "chennai",
  calcutta: "kolkata",
  "new delhi": "delhi",
};

/** Words safe to put inside a PostgREST filter value (letters, digits, '.', '-'). */
export function searchWords(q: string): string[] {
  return q
    .toLowerCase()
    .split(/\s+/)
    .map((w) => w.replace(/[^\p{L}\p{N}.-]/gu, ""))
    .filter(Boolean)
    .slice(0, 6);
}

export function cityPattern(location: string): string | null {
  const key = location.toLowerCase().replace(/\s+/g, " ").trim();
  const city = (CITY_ALIASES[key] ?? key).replace(/[^\p{L}\p{N} -]/gu, "");
  return city ? `%${city}%` : null;
}

/**
 * Recently seen listings matching every word of the query (in the title, or the
 * normalised make/model), in the given city, cheapest first. Pincode isn't used:
 * the sites only filter by city.
 */
export async function searchListings(input: SearchInput): Promise<Listing[]> {
  const since = new Date(Date.now() - MAX_AGE_DAYS * 86_400_000).toISOString();
  let query = db()
    .from("listings")
    .select(
      "id, source, title, price, url, image_url, city, pincode, make, model, variant," +
        " fuel_type, year, group_key, attributes, scraped_at",
    )
    .eq("category", input.category)
    .gte("scraped_at", since)
    .order("price", { ascending: true })
    .limit(MAX_RESULTS);

  for (const word of searchWords(input.q)) {
    const p = `"%${word}%"`;
    query = query.or(`title.ilike.${p},make.ilike.${p},model.ilike.${p}`);
  }
  const city = cityPattern(input.location);
  if (city) query = query.ilike("city", city);

  const { data, error } = await query;
  if (error) throw new Error(`search failed: ${error.message}`);
  return (data ?? []) as unknown as Listing[];
}
