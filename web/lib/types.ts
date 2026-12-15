// Shapes shared by the API routes and the browser.

export type Listing = {
  id: number;
  source: string;
  title: string;
  price: number;
  url: string;
  image_url: string | null;
  city: string | null;
  pincode: string | null;
  make: string | null;
  model: string | null;
  variant: string | null;
  fuel_type: string | null;
  year: number | null;
  group_key: string | null;
  attributes: Record<string, unknown>;
  scraped_at: string;
};

export type RequestStatus = "pending" | "running" | "done" | "failed";

export type ScrapeRequest = {
  id: number;
  category: string;
  query: string | null;
  city: string | null;
  pincode: string | null;
  status: RequestStatus;
  listings_found: number | null;
  error: string | null;
  requested_at: string;
  finished_at: string | null;
};

export type PricePoint = { price: number; recorded_at: string };
