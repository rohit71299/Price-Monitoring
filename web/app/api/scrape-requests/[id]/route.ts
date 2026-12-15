import type { NextRequest } from "next/server";

import { getScrapeRequest } from "@/lib/requests";

// GET /api/scrape-requests/123 -> {request}
export async function GET(_req: NextRequest, ctx: RouteContext<"/api/scrape-requests/[id]">) {
  const { id } = await ctx.params;
  if (!/^\d{1,12}$/.test(id)) return Response.json({ error: "Bad id." }, { status: 400 });
  try {
    const request = await getScrapeRequest(Number(id));
    if (!request) return Response.json({ error: "Not found." }, { status: 404 });
    return Response.json({ request });
  } catch (err) {
    console.error(err);
    return Response.json({ error: "Lookup failed." }, { status: 500 });
  }
}
