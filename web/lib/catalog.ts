// Categories and sources the scrapers support. Keep in sync with scrapers/registry.py.

export const CATEGORIES = [{ value: "automobile", label: "Cars (used)" }] as const;
export type Category = (typeof CATEGORIES)[number]["value"];

export const SOURCE_LABELS: Record<string, string> = {
  cars24: "Cars24",
  cardekho: "CarDekho",
  spinny: "Spinny",
};

export const DEFAULT_LOCATION = "Delhi";
export const DEFAULT_PINCODE = "110001";

export function isCategory(value: string): value is Category {
  return CATEGORIES.some((c) => c.value === value);
}
