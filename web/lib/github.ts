import "server-only";

/**
 * Start .github/workflows/on_demand.yml for a scrape request.
 * Returns false (and does nothing) when GitHub isn't configured, e.g. locally.
 */
export async function dispatchScrape(requestId: number): Promise<boolean> {
  const token = process.env.GITHUB_DISPATCH_TOKEN;
  const repo = process.env.GITHUB_REPOSITORY; // "owner/name"
  if (!token || !repo) {
    console.warn(
      `GITHUB_DISPATCH_TOKEN/GITHUB_REPOSITORY not set; run it yourself: ` +
        `python -m scrapers.run_request ${requestId}`,
    );
    return false;
  }
  const res = await fetch(`https://api.github.com/repos/${repo}/dispatches`, {
    method: "POST",
    headers: {
      Accept: "application/vnd.github+json",
      Authorization: `Bearer ${token}`,
      "X-GitHub-Api-Version": "2022-11-28",
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ event_type: "scrape_request", client_payload: { request_id: requestId } }),
    cache: "no-store",
  });
  if (res.status !== 204) {
    throw new Error(`GitHub dispatch failed: HTTP ${res.status} ${await res.text()}`);
  }
  return true;
}
