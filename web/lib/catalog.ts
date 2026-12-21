// Categories and sources the scrapers support. Keep in sync with scrapers/registry.py.

export const CATEGORIES = [{ value: "automobile", label: "Cars (used)" }] as const;
export type Category = (typeof CATEGORIES)[number]["value"];

export type SourceInfo = { label: string; logo: string; site: string };

/** Logos are the sites' own app icons, used only to identify where a listing comes from. */
export const SOURCES: Record<string, SourceInfo> = {
  cars24: { label: "Cars24", logo: "/logos/cars24.png", site: "cars24.com" },
  cardekho: { label: "CarDekho", logo: "/logos/cardekho.png", site: "cardekho.com" },
  spinny: { label: "Spinny", logo: "/logos/spinny.png", site: "spinny.com" },
};

export const SOURCE_LABELS: Record<string, string> = Object.fromEntries(
  Object.entries(SOURCES).map(([key, s]) => [key, s.label]),
);

/** Quick-search chips; mirrors scrapers/config/popular.toml so they usually have data. */
export const POPULAR_SEARCHES = [
  "Tata Nexon",
  "Hyundai Creta",
  "Maruti Swift",
  "Kia Seltos",
  "Mahindra XUV700",
  "Honda City",
  "Maruti Baleno",
  "Tata Punch",
] as const;

export const DEFAULT_LOCATION = "Delhi";
export const DEFAULT_PINCODE = "110001";

export function isCategory(value: string): value is Category {
  return CATEGORIES.some((c) => c.value === value);
}
