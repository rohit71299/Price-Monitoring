import { createScrapeRequest, RateLimited } from "@/lib/requests";
import { parseSearchInput } from "@/lib/validate";

// POST /api/scrape-requests {q, category, location, pincode}
export async function POST(request: Request) {
  const body = await request.json().catch(() => null);
  const input = parseSearchInput(body ?? {});
  if (typeof input === "string") return Response.json({ error: input }, { status: 400 });

  try {
    const result = await createScrapeRequest(input);
    return Response.json(result, { status: result.reused ? 200 : 201 });
  } catch (err) {
    if (err instanceof RateLimited) return Response.json({ error: err.message }, { status: 429 });
    console.error(err);
    return Response.json({ error: "Could not start a scrape." }, { status: 502 });
  }
}
