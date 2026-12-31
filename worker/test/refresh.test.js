import assert from "node:assert/strict";
import test from "node:test";
import {
  dispatchIsRecent,
  handleRequest,
  handleSchedule,
  startRefresh,
  weeklyRunShouldContinue,
} from "../src/refresh.js";

function memoryKv() {
  const store = new Map();
  let chain = Promise.resolve();
  function locked(fn) {
    const next = chain.then(fn, fn);
    chain = next.catch(() => {});
    return next;
  }
  return {
    get(key) {
      return locked(() => store.get(key) ?? null);
    },
    put(key, value) {
      return locked(() => {
        store.set(key, value);
      });
    },
    delete(key) {
      return locked(() => {
        store.delete(key);
      });
    },
  };
}

function envWith(kv, fetchImpl) {
  return {
    REFRESH_KV: kv,
    GITHUB_OWNER: "jared-holsing",
    GITHUB_REPO: "jared-holsing",
    GITHUB_WORKFLOW: "refresh-tracker.yml",
    GITHUB_REF: "main",
    GITHUB_DISPATCH_TOKEN: "test-token",
    fetchImpl,
  };
}

test("weekly check passes at midnight Eastern in January and July", () => {
  assert.equal(weeklyRunShouldContinue(new Date("2027-01-04T05:05:00Z")), true);
  assert.equal(weeklyRunShouldContinue(new Date("2027-07-05T04:05:00Z")), true);
});

test("weekly check fails at the other scheduled hour", () => {
  assert.equal(weeklyRunShouldContinue(new Date("2027-01-04T04:05:00Z")), false);
  assert.equal(weeklyRunShouldContinue(new Date("2027-07-05T05:05:00Z")), false);
});

test("ten simultaneous visitor requests cause at most one dispatch", async () => {
  const kv = memoryKv();
  let dispatches = 0;
  const fetchImpl = async () => {
    dispatches += 1;
    return new Response(null, { status: 204 });
  };
  const env = envWith(kv);
  const now = Date.parse("2026-12-31T18:00:00Z");
  const results = await Promise.all(
    Array.from({ length: 10 }, () => startRefresh(env, now, fetchImpl))
  );
  assert.equal(dispatches, 1);
  assert.equal(results.filter((item) => item.state === "started").length, 1);
  assert.equal(results.filter((item) => item.state === "recent").length, 9);
});

test("a second request within 24 hours returns recent", async () => {
  assert.equal(dispatchIsRecent("2026-12-31T12:00:00Z", Date.parse("2026-12-31T18:00:00Z")), true);
  const kv = memoryKv();
  await kv.put("lastRefreshDispatchAt", "2026-12-31T12:00:00Z");
  let dispatches = 0;
  const result = await startRefresh(envWith(kv), Date.parse("2026-12-31T18:00:00Z"), async () => {
    dispatches += 1;
    return new Response(null, { status: 204 });
  });
  assert.equal(result.state, "recent");
  assert.equal(dispatches, 0);
});

test("POST /refresh takes no input and other paths are rejected", async () => {
  const kv = memoryKv();
  const env = envWith(kv);
  const fetchImpl = async () => new Response(null, { status: 204 });
  const started = await handleRequest(
    new Request("https://example.workers.dev/refresh", {
      method: "POST",
      headers: { Origin: "https://jaredholsing.com" },
      body: "ignored",
    }),
    env,
    Date.parse("2026-12-31T18:00:00Z"),
    fetchImpl
  );
  assert.equal(started.status, 200);
  assert.deepEqual(await started.json(), { state: "started" });
  assert.equal(started.headers.get("Access-Control-Allow-Origin"), "https://jaredholsing.com");

  const missing = await handleRequest(
    new Request("https://example.workers.dev/other", { method: "POST" }),
    env
  );
  assert.equal(missing.status, 404);

  const wrongMethod = await handleRequest(
    new Request("https://example.workers.dev/refresh", { method: "GET" }),
    env
  );
  assert.equal(wrongMethod.status, 405);

  const foreign = await handleRequest(
    new Request("https://example.workers.dev/refresh", {
      method: "POST",
      headers: { Origin: "https://example.com" },
    }),
    env
  );
  assert.equal(foreign.status, 403);
});

test("a failed dispatch does not lock refresh for 24 hours", async () => {
  const kv = memoryKv();
  const env = envWith(kv);
  await assert.rejects(() =>
    startRefresh(env, Date.parse("2026-12-31T18:00:00Z"), async () => new Response(null, { status: 404 }))
  );
  assert.equal(await kv.get("lastRefreshDispatchAt"), null);
});

test("the weekly timer skips outside midnight Eastern", async () => {
  const result = await handleSchedule(envWith(memoryKv()), new Date("2027-01-04T04:05:00Z"), async () => {
    throw new Error("should not dispatch");
  });
  assert.equal(result.state, "skipped-hour");
});
