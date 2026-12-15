import { isCategory, type Category } from "./catalog";

export type SearchInput = { q: string; category: Category; location: string; pincode: string };

/** Validate and tidy search input from a query string or JSON body. Returns an error string. */
export function parseSearchInput(raw: {
  q?: unknown;
  category?: unknown;
  location?: unknown;
  pincode?: unknown;
}): SearchInput | string {
  const q = clean(raw.q);
  const category = clean(raw.category) || "automobile";
  const location = clean(raw.location);
  const pincode = clean(raw.pincode);
  if (q.length < 2 || q.length > 80) return "Enter a product of 2–80 characters.";
  if (!isCategory(category)) return "Unknown category.";
  if (location.length > 60 || /[^\p{L}\p{N} .'-]/u.test(location)) return "Invalid location.";
  if (pincode && !/^[1-9]\d{5}$/.test(pincode)) return "Pincode must be 6 digits.";
  return { q, category, location, pincode };
}

function clean(value: unknown): string {
  return typeof value === "string" ? value.replace(/\s+/g, " ").trim() : "";
}
