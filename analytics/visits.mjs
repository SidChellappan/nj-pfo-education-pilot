const VISIT_ID = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
const RETRY_WINDOW_MS = 10 * 60 * 1000;
const MAX_RECENT_VISITS = 1024;
const MAX_WRITE_ATTEMPTS = 6;

export async function recordVisit(store, visit, now) {
  for (let attempt = 0; attempt < MAX_WRITE_ATTEMPTS; attempt += 1) {
    const current = await store.read();
    const totals = current?.totals ?? { totalVisits: 0, newUsers: 0, recent: [] };
    const recent = totals.recent.filter((entry) => now - entry.at < RETRY_WINDOW_MS);
    if (recent.some((entry) => entry.id === visit.id)) return true;
    const next = {
      totalVisits: totals.totalVisits + 1,
      newUsers: totals.newUsers + Number(visit.first),
      recent: [...recent.slice(-(MAX_RECENT_VISITS - 1)), { id: visit.id, at: now }],
    };
    if (await store.write(next, current?.etag)) return true;
  }
  return false;
}

export function createVisitHandler(store, siteOrigin) {
  return async (request) => {
    if (request.headers.get("Origin") !== siteOrigin) return new Response(null, { status: 403 });
    const headers = {
      "Access-Control-Allow-Origin": siteOrigin,
      "Access-Control-Allow-Methods": "POST, OPTIONS",
      "Access-Control-Allow-Headers": "Content-Type",
      "Cache-Control": "no-store",
      Vary: "Origin",
    };
    const respond = (status) => new Response(null, { status, headers });
    if (request.method === "OPTIONS") return respond(204);
    if (request.method !== "POST") return respond(405);
    if (request.headers.get("Content-Type")?.split(";")[0].trim() !== "application/json") {
      return respond(415);
    }

    let visit;
    try {
      const body = await request.text();
      if (body.length > 256) return respond(413);
      visit = JSON.parse(body);
    } catch {
      return respond(400);
    }
    if (!visit || typeof visit.id !== "string" || !VISIT_ID.test(visit.id) || typeof visit.first !== "boolean") {
      return respond(400);
    }
    try {
      return respond(await recordVisit(store, { id: visit.id.toLowerCase(), first: visit.first }, Date.now()) ? 204 : 503);
    } catch (error) {
      console.error("Cannot record monitor visit:", error.name);
      return respond(503);
    }
  };
}
