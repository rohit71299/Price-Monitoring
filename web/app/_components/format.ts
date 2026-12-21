import { SOURCE_LABELS } from "@/lib/catalog";
import type { Listing } from "@/lib/types";

const inr = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  maximumFractionDigits: 0,
});
const dateFmt = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", year: "numeric" });

/** 640796 -> "₹6,40,796" */
export const formatINR = (n: number) => inr.format(n);

/** 640796 -> "₹6.41 L", 12500000 -> "₹1.25 Cr" (axis labels). */
export function formatINRShort(n: number): string {
  if (n >= 1e7) return `₹${(n / 1e7).toFixed(2)} Cr`;
  if (n >= 1e5) return `₹${(n / 1e5).toFixed(2)} L`;
  return inr.format(n);
}

export const formatDate = (iso: string) => dateFmt.format(new Date(iso));

export const sourceLabel = (source: string) => SOURCE_LABELS[source] ?? source;

function capitalize(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1).toLowerCase();
}

function ordinal(n: number): string {
  const suffix = n % 10 === 1 && n !== 11 ? "st" : n % 10 === 2 && n !== 12 ? "nd" : n % 10 === 3 && n !== 13 ? "rd" : "th";
  return `${n}${suffix}`;
}

/** Short facts shown under each result: year, km, fuel, transmission, owners. */
export function keyAttributes(listing: Listing): string[] {
  const a = listing.attributes;
  const facts: string[] = [];
  const year = listing.year ?? (typeof a.year === "number" ? a.year : null);
  if (year) facts.push(String(year));
  if (typeof a.odometer_km === "number") facts.push(`${a.odometer_km.toLocaleString("en-IN")} km`);
  const fuel = listing.fuel_type ?? (typeof a.fuel_type === "string" ? a.fuel_type : null);
  if (fuel) facts.push(fuel.toUpperCase() === "CNG" ? "CNG" : capitalize(fuel));
  if (typeof a.transmission === "string") facts.push(capitalize(a.transmission));
  if (typeof a.owners === "number" && a.owners > 0) facts.push(`${ordinal(a.owners)} owner`);
  return facts;
}

/** Middle value of a list of prices (the "typical" price). */
export function median(values: number[]): number | null {
  if (!values.length) return null;
  const sorted = [...values].sort((a, b) => a - b);
  const mid = sorted.length >> 1;
  return sorted.length % 2 ? sorted[mid] : Math.round((sorted[mid - 1] + sorted[mid]) / 2);
}

/** "₹42,000 below typical" style comparison; null when within 1% of the median. */
export function versusTypical(price: number, typical: number | null): { below: boolean; text: string } | null {
  if (!typical || Math.abs(price - typical) < typical * 0.01) return null;
  const below = price < typical;
  return { below, text: `${formatINRShort(Math.abs(price - typical))} ${below ? "below" : "above"} typical` };
}
