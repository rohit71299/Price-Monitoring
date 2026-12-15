import type { NextRequest } from "next/server";

import { db } from "@/lib/supabase";

// GET /api/listings/123/history -> {history: [{price, recorded_at}], current}
export async function GET(_req: NextRequest, ctx: RouteContext<"/api/listings/[id]/history">) {
  const { id } = await ctx.params;
  if (!/^\d{1,12}$/.test(id)) return Response.json({ error: "Bad id." }, { status: 400 });

  const [history, listing] = await Promise.all([
    db()
      .from("price_history")
      .select("price, recorded_at")
      .eq("listing_id", Number(id))
      .order("recorded_at", { ascending: true })
      .limit(500),
    db().from("listings").select("price, scraped_at").eq("id", Number(id)).maybeSingle(),
  ]);
  if (history.error || listing.error) {
    console.error(history.error ?? listing.error);
    return Response.json({ error: "Lookup failed." }, { status: 500 });
  }
  if (!listing.data) return Response.json({ error: "Not found." }, { status: 404 });
  return Response.json({ history: history.data, lastSeen: listing.data.scraped_at });
}
