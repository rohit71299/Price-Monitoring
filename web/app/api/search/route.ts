import type { NextRequest } from "next/server";

import { searchListings } from "@/lib/search";
import { parseSearchInput } from "@/lib/validate";

// GET /api/search?q=Tata+Nexon&category=automobile&location=Delhi&pincode=110001
export async function GET(request: NextRequest) {
  const params = request.nextUrl.searchParams;
  const input = parseSearchInput({
    q: params.get("q"),
    category: params.get("category"),
    location: params.get("location"),
    pincode: params.get("pincode"),
  });
  if (typeof input === "string") return Response.json({ error: input }, { status: 400 });

  try {
    return Response.json({ results: await searchListings(input) });
  } catch (err) {
    console.error(err);
    return Response.json({ error: "Search failed." }, { status: 500 });
  }
}
