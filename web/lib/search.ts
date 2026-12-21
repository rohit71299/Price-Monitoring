import "server-only";

import { db } from "./supabase";
import type { Listing } from "./types";
import type { SearchInput } from "./validate";

/** Listings older than this are treated as gone from the site. */
export const MAX_AGE_DAYS = 7;
const MAX_RESULTS = 500;

// Sites spell some cities differently (Droom says Bengaluru, BikeWale Bangalore), so a
// city matches any of its spellings.
const CITY_SPELLINGS: string[][] = [
  ["bangalore", "bengaluru"],
  ["gurgaon", "gurugram"],
  ["mumbai", "bombay"],
  ["chennai", "madras"],
  ["kolkata", "calcutta"],
  ["delhi", "new delhi"],
];

/** Words safe to put inside a PostgREST filter value (letters, digits, '.', '-'). */
export function searchWords(q: string): string[] {
  return q
    .toLowerCase()
    .split(/\s+/)
    .map((w) => w.replace(/[^\p{L}\p{N}.-]/gu, ""))
    .filter(Boolean)
    .slice(0, 6);
}

/** ilike patterns for a city, one per spelling ([] for no city). */
export function cityPatterns(location: string): string[] {
  const key = location.toLowerCase().replace(/\s+/g, " ").trim().replace(/[^\p{L}\p{N} -]/gu, "");
  if (!key) return [];
  const spellings = CITY_SPELLINGS.find((names) => names.includes(key)) ?? [key];
  // "delhi" already matches "new delhi".
  return spellings.filter((name) => !spellings.some((o) => o !== name && name.includes(o))).map((n) => `%${n}%`);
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
  const cities = cityPatterns(input.location);
  if (cities.length === 1) query = query.ilike("city", cities[0]);
  else if (cities.length) query = query.or(cities.map((p) => `city.ilike."${p}"`).join(","));

  const { data, error } = await query;
  if (error) throw new Error(`search failed: ${error.message}`);
  return (data ?? []) as unknown as Listing[];
}
