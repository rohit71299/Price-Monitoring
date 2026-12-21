// Categories and sources the scrapers support. Keep in sync with scrapers/registry.py.

export const CATEGORIES = [
  { value: "automobile", label: "Cars (used)" },
  { value: "motorcycle", label: "Bikes (used)" },
] as const;
export type Category = (typeof CATEGORIES)[number]["value"];

export type SourceInfo = { label: string; logo: string; site: string };

/** Logos are the sites' own app icons, used only to identify where a listing comes from. */
export const SOURCES: Record<string, SourceInfo> = {
  cars24: { label: "Cars24", logo: "/logos/cars24.png", site: "cars24.com" },
  cardekho: { label: "CarDekho", logo: "/logos/cardekho.png", site: "cardekho.com" },
  spinny: { label: "Spinny", logo: "/logos/spinny.png", site: "spinny.com" },
  bikewale: { label: "BikeWale", logo: "/logos/bikewale.png", site: "bikewale.com" },
  bikedekho: { label: "BikeDekho", logo: "/logos/bikedekho.png", site: "bikedekho.com" },
  droom: { label: "Droom", logo: "/logos/droom.png", site: "droom.in" },
};

export const SOURCE_LABELS: Record<string, string> = Object.fromEntries(
  Object.entries(SOURCES).map(([key, s]) => [key, s.label]),
);

/** One search page per vertical: /cars and /bikes. */
export type VerticalSlug = "cars" | "bikes";

export type Vertical = {
  slug: VerticalSlug;
  category: Category;
  /** Tab label. */
  label: string;
  /** "car" / "bike", for sentences. */
  noun: string;
  sources: string[];
  placeholder: string;
  /** A make on its own, for the "no results" hint. */
  exampleMake: string;
  /** Quick-search chips; mirror scrapers/config/popular.toml so they usually have data. */
  popular: string[];
};

export const VERTICALS: Record<VerticalSlug, Vertical> = {
  cars: {
    slug: "cars",
    category: "automobile",
    label: "Cars",
    noun: "car",
    sources: ["cars24", "cardekho", "spinny"],
    placeholder: "e.g. Tata Nexon, Hyundai Creta",
    exampleMake: "Hyundai",
    popular: [
      "Tata Nexon",
      "Hyundai Creta",
      "Maruti Swift",
      "Kia Seltos",
      "Mahindra XUV700",
      "Honda City",
      "Maruti Baleno",
      "Tata Punch",
    ],
  },
  bikes: {
    slug: "bikes",
    category: "motorcycle",
    label: "Bikes",
    noun: "bike",
    sources: ["bikewale", "bikedekho", "droom"],
    placeholder: "e.g. Royal Enfield Classic 350, Honda Activa",
    exampleMake: "Bajaj",
    popular: [
      "Royal Enfield Classic 350",
      "Honda Activa",
      "Bajaj Pulsar",
      "TVS Apache",
      "Yamaha FZ",
      "Hero Splendor",
      "KTM Duke",
      "Royal Enfield Hunter 350",
    ],
  },
};

export const VERTICAL_LIST = Object.values(VERTICALS);

/** "A, B and C". */
export function sitesSentence(sources: string[]): string {
  const names = sources.map((s) => SOURCES[s]?.label ?? s);
  return names.length > 1 ? `${names.slice(0, -1).join(", ")} and ${names.at(-1)}` : (names[0] ?? "");
}

export const DEFAULT_LOCATION = "Delhi";

export function isCategory(value: string): value is Category {
  return CATEGORIES.some((c) => c.value === value);
}
