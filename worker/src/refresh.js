const DAY_MS = 24 * 60 * 60 * 1000;
const ALLOWED_ORIGIN = "https://jaredholsing.com";

export function easternHour(date) {
  const hour = new Intl.DateTimeFormat("en-US", {
    timeZone: "America/New_York",
    hour: "numeric",
    hourCycle: "h23",
  }).format(date);
  return Number(hour);
}

export function weeklyRunShouldContinue(date) {
  return easternHour(date) === 0;
}

export function dispatchIsRecent(lastDispatchAt, nowMs) {
  if (!lastDispatchAt) return false;
  const previous = Date.parse(lastDispatchAt);
  if (Number.isNaN(previous)) return false;
  return nowMs - previous < DAY_MS;
}

export function corsHeaders(origin) {
  if (origin !== ALLOWED_ORIGIN) return {};
  return {
    "Access-Control-Allow-Origin": ALLOWED_ORIGIN,
    "Access-Control-Allow-Methods": "POST, OPTIONS",
    "Access-Control-Allow-Headers": "Accept, Content-Type",
    "Vary": "Origin",
  };
}

function jsonResponse(body, status, origin) {
  return new Response(JSON.stringify(body), {
    status,
    headers: {
      "Content-Type": "application/json",
      ...corsHeaders(origin),
    },
  });
}

let claimChain = Promise.resolve();

async function claimDispatchUnlocked(kv, nowMs) {
  const last = await kv.get("lastRefreshDispatchAt");
  if (dispatchIsRecent(last, nowMs)) return false;
  await kv.put("lastRefreshDispatchAt", new Date(nowMs).toISOString());
  return true;
}

export function claimDispatch(kv, nowMs) {
  const run = claimChain.then(() => claimDispatchUnlocked(kv, nowMs));
  claimChain = run.catch(() => {});
  return run;
}

export async function dispatchWorkflow(env, fetchImpl = fetch) {
  const owner = env.GITHUB_OWNER;
  const repo = env.GITHUB_REPO;
  const workflow = env.GITHUB_WORKFLOW;
  const ref = env.GITHUB_REF || "main";
  const token = env.GITHUB_DISPATCH_TOKEN;
  if (!token) {
    throw new Error("missing dispatch token");
  }
  const response = await fetchImpl(
    `https://api.github.com/repos/${owner}/${repo}/actions/workflows/${workflow}/dispatches`,
    {
      method: "POST",
      headers: {
        Authorization: `Bearer ${token}`,
        Accept: "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "jaredholsing-tournament-tracker",
      },
      body: JSON.stringify({ ref }),
    }
  );
  if (response.status !== 204) {
    throw new Error(`dispatch failed with status ${response.status}`);
  }
}

export async function startRefresh(env, nowMs, fetchImpl = fetch) {
  const allowed = await claimDispatch(env.REFRESH_KV, nowMs);
  if (!allowed) return { state: "recent" };
  try {
    await dispatchWorkflow(env, fetchImpl);
  } catch (error) {
    await env.REFRESH_KV.delete("lastRefreshDispatchAt");
    throw error;
  }
  return { state: "started" };
}

export async function handleRequest(request, env, nowMs = Date.now(), fetchImpl = fetch) {
  const url = new URL(request.url);
  const origin = request.headers.get("Origin") || "";

  if (url.pathname !== "/refresh") {
    return jsonResponse({ error: "not found" }, 404, origin);
  }

  if (request.method === "OPTIONS") {
    if (origin !== ALLOWED_ORIGIN) {
      return new Response(null, { status: 403 });
    }
    return new Response(null, { status: 204, headers: corsHeaders(origin) });
  }

  if (request.method !== "POST") {
    return jsonResponse({ error: "method not allowed" }, 405, origin);
  }

  if (origin && origin !== ALLOWED_ORIGIN) {
    return jsonResponse({ error: "forbidden" }, 403, origin);
  }

  try {
    const result = await startRefresh(env, nowMs, fetchImpl);
    return jsonResponse(result, 200, origin);
  } catch (error) {
    return jsonResponse({ error: "refresh unavailable" }, 502, origin);
  }
}

export async function handleSchedule(env, date = new Date(), fetchImpl = fetch) {
  if (!weeklyRunShouldContinue(date)) {
    return { state: "skipped-hour" };
  }
  return startRefresh(env, date.getTime(), fetchImpl);
}
