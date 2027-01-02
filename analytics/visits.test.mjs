import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { test } from "node:test";
import { createVisitHandler, recordVisit } from "./visits.mjs";

function memoryStore() {
  let record = null;
  let version = 0;
  return {
    async read() {
      return record && { etag: String(version), totals: record };
    },
    async write(totals, etag) {
      if (etag !== (record ? String(version) : undefined)) return false;
      record = totals;
      version += 1;
      return true;
    },
  };
}

test("counts visits and first-time browsers once and retains recent retry IDs", async () => {
  const store = memoryStore();
  const first = { id: randomUUID(), first: true };
  await recordVisit(store, first, 0);
  await recordVisit(store, first, 100);
  await recordVisit(store, { id: randomUUID(), first: false }, 700_000);
  const { totals } = await store.read();
  assert.equal(totals.totalVisits, 2);
  assert.equal(totals.newUsers, 1);
  assert.equal(totals.recent.length, 1);
});

test("concurrent visits update the same durable totals without losing an increment", async () => {
  const store = memoryStore();
  const results = await Promise.all([
    recordVisit(store, { id: randomUUID(), first: true }, 5),
    recordVisit(store, { id: randomUUID(), first: true }, 5),
    recordVisit(store, { id: randomUUID(), first: false }, 5),
  ]);
  assert.deepEqual(results, [true, true, true]);
  assert.equal((await store.read()).totals.totalVisits, 3);
  assert.equal((await store.read()).totals.newUsers, 2);
});

test("the public endpoint accepts valid requests only from the monitor and keeps totals private", async () => {
  const origin = "https://sidchellappan.github.io";
  const store = memoryStore();
  const handler = createVisitHandler(store, origin);
  const url = "https://collector.example/api/visits";
  const make = (method, body, caller = origin) => new Request(url, {
    method, body: body && JSON.stringify(body), headers: { Origin: caller, "Content-Type": "application/json" },
  });
  assert.equal((await handler(make("OPTIONS"))).headers.get("Access-Control-Allow-Origin"), origin);
  assert.equal((await handler(make("GET"))).status, 405);
  assert.equal((await handler(make("POST", { id: randomUUID(), first: true }, "https://example.com"))).status, 403);
  assert.equal((await handler(make("POST", { id: randomUUID(), first: "true" }))).status, 400);
  const response = await handler(make("POST", { id: randomUUID(), first: true }));
  assert.equal(response.status, 204);
  assert.equal(await response.text(), "");
  assert.equal((await store.read()).totals.totalVisits, 1);
});
