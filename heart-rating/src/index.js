// HEART-Rating service (Cloudflare Worker).
//
//   GET  /                              What this is and how to use it
//   GET  /v1/metrics/latest             The current metrics: tests and the rating formula
//   GET  /v1/metrics/versions           Every published metrics version
//   GET  /v1/metrics/{version}          One metrics version
//   GET  /v1/client/heart_rating.py     The rating client
//   GET  /v1/client/version             Client version, and the newest metrics it needs
//   POST /v1/score                      Compute a rating from test results (nothing is stored)
//   PUT  /v1/metrics                    Publish new metrics (needs ADMIN_TOKEN and the METRICS KV namespace)
//   GET  /v1/templates                  Catalog of HEART templates
//   GET  /v1/templates/{name}           One template
//   GET  /v1/templates/{name}/{v}.zip   Download a template
//   GET  /v1/health                     Liveness

import { BUNDLED_METRICS, CLIENT_PY, CLIENT_VERSION, TEMPLATES } from "./bundle.js";
import { zip } from "./zip.js";
import { rate, RESULTS } from "./rating.js";

const MAX_BODY = 256 * 1024;
// Published metrics grew past 256 KiB with the 1.1 rows (9 Dec 2026); only the admin's PUT may be larger.
const MAX_METRICS_BODY = 1024 * 1024;
const VERSION_RE = /^\d{4}\.\d{1,2}\.\d{1,4}$/;
const REQUIREMENTS = new Set(["critical", "must", "should", "may"]);
const KINDS = new Set(["http", "builtin", "manual"]);

const SECURITY_HEADERS = {
  "X-Content-Type-Options": "nosniff",
  "Referrer-Policy": "no-referrer",
  "Access-Control-Allow-Origin": "*",
};

function json(body, status = 200, extra = {}) {
  return new Response(JSON.stringify(body, null, 2) + "\n", {
    status,
    headers: { "Content-Type": "application/json; charset=utf-8", ...SECURITY_HEADERS, ...extra },
  });
}

function problem(status, code, detail) {
  return new Response(JSON.stringify({ type: "about:blank", title: code, status, code, detail }) + "\n", {
    status,
    headers: { "Content-Type": "application/problem+json", ...SECURITY_HEADERS },
  });
}

function vtuple(v) {
  return v.split(".").map(Number);
}

function newer(a, b) {
  const x = vtuple(a);
  const y = vtuple(b);
  for (let i = 0; i < Math.max(x.length, y.length); i++) {
    if ((x[i] ?? 0) !== (y[i] ?? 0)) return (x[i] ?? 0) > (y[i] ?? 0);
  }
  return false;
}

async function sha256Hex(text) {
  const d = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(d)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

// Constant-time comparison: compare HMACs of both values under a random key.
async function safeEqual(a, b) {
  const key = await crypto.subtle.generateKey({ name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const enc = new TextEncoder();
  const [x, y] = await Promise.all([
    crypto.subtle.sign("HMAC", key, enc.encode(a)),
    crypto.subtle.sign("HMAC", key, enc.encode(b)),
  ]);
  const u = new Uint8Array(x);
  const v = new Uint8Array(y);
  let diff = 0;
  for (let i = 0; i < u.length; i++) diff |= u[i] ^ v[i];
  return diff === 0;
}

async function readBody(request, max = MAX_BODY) {
  const len = Number(request.headers.get("Content-Length") ?? 0);
  if (len > max) return { error: problem(413, "too-large", `Body over ${max} bytes`) };
  const text = await request.text();
  if (text.length > max) return { error: problem(413, "too-large", `Body over ${max} bytes`) };
  try {
    return { value: JSON.parse(text), text };
  } catch {
    return { error: problem(400, "invalid-json", "Body is not JSON") };
  }
}

// ------------------------------------------------------------------ metrics storage

async function latestMetrics(env) {
  if (env.METRICS) {
    const text = await env.METRICS.get("metrics:latest");
    if (text) return { metrics: JSON.parse(text), text };
  }
  const text = JSON.stringify(BUNDLED_METRICS, null, 2) + "\n";
  return { metrics: BUNDLED_METRICS, text };
}

async function metricsVersion(env, version) {
  if (env.METRICS) {
    const text = await env.METRICS.get(`metrics:${version}`);
    if (text) return { metrics: JSON.parse(text), text };
  }
  if (version === BUNDLED_METRICS.version) {
    return { metrics: BUNDLED_METRICS, text: JSON.stringify(BUNDLED_METRICS, null, 2) + "\n" };
  }
  return null;
}

async function versions(env) {
  const list = new Set([BUNDLED_METRICS.version]);
  if (env.METRICS) {
    const stored = await env.METRICS.get("metrics:versions");
    if (stored) for (const v of JSON.parse(stored)) list.add(v);
  }
  return [...list].sort((a, b) => (newer(a, b) ? -1 : newer(b, a) ? 1 : 0));
}

export function validateMetrics(m) {
  const errors = [];
  if (!m || typeof m !== "object") return ["not an object"];
  if (m.format !== "heart-metrics/1") errors.push("format must be heart-metrics/1");
  if (typeof m.version !== "string" || !VERSION_RE.test(m.version)) errors.push("version must look like 2026.11.1");
  if (typeof m.minClient !== "string" || !/^\d+\.\d+\.\d+$/.test(m.minClient)) errors.push("minClient must be x.y.z");
  const r = m.rating;
  if (!r || typeof r !== "object") errors.push("rating missing");
  else {
    for (const k of REQUIREMENTS) if (typeof r.weights?.[k] !== "number") errors.push(`rating.weights.${k} missing`);
    if (!Array.isArray(r.caps)) errors.push("rating.caps must be a list");
    if (!Array.isArray(r.bands) || !r.bands.some((b) => b.min === 0)) errors.push("rating.bands must include min 0");
  }
  if (!Array.isArray(m.tests) || m.tests.length === 0) errors.push("tests must be a non-empty list");
  else {
    const ids = new Set();
    for (const t of m.tests) {
      if (typeof t.id !== "string" || !/^[A-Z0-9-]{2,40}$/.test(t.id)) errors.push(`bad test id ${JSON.stringify(t.id)}`);
      if (ids.has(t.id)) errors.push(`duplicate test id ${t.id}`);
      ids.add(t.id);
      if (!REQUIREMENTS.has(t.requirement)) errors.push(`${t.id}: bad requirement`);
      if (!KINDS.has(t.kind)) errors.push(`${t.id}: bad kind`);
      if (t.kind === "http" && (!t.request?.path?.startsWith("/") || !Array.isArray(t.expect)))
        errors.push(`${t.id}: http tests need request.path and expect`);
      if (t.kind === "builtin" && typeof t.builtin !== "string") errors.push(`${t.id}: builtin name missing`);
    }
  }
  return errors;
}

// ------------------------------------------------------------------ handlers

function home(url) {
  const base = `${url.protocol}//${url.host}`;
  const body = `<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>HEART-Rating service</title>
<style>body{font:16px/1.5 system-ui,sans-serif;max-width:46rem;margin:2rem auto;padding:0 1rem;color:#1d1d1f}
code,pre{font:14px ui-monospace,monospace;background:#f3f3f5;border-radius:4px}pre{padding:.8rem;overflow-x:auto}
table{border-collapse:collapse}td,th{padding:.25rem .8rem;border-bottom:1px solid #ddd;text-align:left}</style></head>
<body>
<h1>HEART-Rating service</h1>
<p>Rates how closely a HEART-Embedded System follows the HEART standard, from 0 to 10.</p>
<h2>Rate a system</h2>
<pre>curl -O ${base}/v1/client/heart_rating.py
python3 heart_rating.py https://your-device:43278 --service ${base}</pre>
<p>The client downloads the latest metrics from here, tests the system from your own network, and prints the rating. Your device is never contacted by this service, and no results are stored.</p>
<h2>What the numbers mean</h2>
<table><tr><th>Rating</th><th>Meaning</th></tr>
<tr><td>9.5 to 10</td><td>Excellent</td></tr><tr><td>9.0 to 9.4</td><td>Very good</td></tr>
<tr><td>7.0 to 8.9</td><td>Good: every required test passed</td></tr><tr><td>5.0 to 6.9</td><td>Fair</td></tr>
<tr><td>below 5</td><td>Poor</td></tr><tr><td>no number</td><td>Non-conforming: a critical test failed, so no rating may be given (Part 9, Section 8.1)</td></tr></table>
<h2>Endpoints</h2>
<p><code>GET /v1/metrics/latest</code>, <code>GET /v1/metrics/versions</code>, <code>GET /v1/client/heart_rating.py</code>, <code>POST /v1/score</code>, <code>GET /v1/templates</code>, <code>GET /v1/templates/{name}/{version}.zip</code></p>
</body></html>`;
  return new Response(body, {
    headers: {
      "Content-Type": "text/html; charset=utf-8",
      "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'",
      ...SECURITY_HEADERS,
    },
  });
}

async function serveMetrics(found, request) {
  const etag = `"${await sha256Hex(found.text)}"`;
  if (request.headers.get("If-None-Match") === etag) {
    return new Response(null, { status: 304, headers: { ETag: etag, ...SECURITY_HEADERS } });
  }
  return new Response(found.text, {
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "public, max-age=300",
      ETag: etag,
      "Heart-Metrics-Version": found.metrics.version,
      ...SECURITY_HEADERS,
    },
  });
}

async function score(request, env) {
  const body = await readBody(request);
  if (body.error) return body.error;
  const { metricsVersion: wanted, results } = body.value ?? {};
  const found = wanted ? await metricsVersion(env, String(wanted)) : await latestMetrics(env);
  if (!found) return problem(404, "unknown-metrics", `No metrics version ${wanted}`);
  if (!Array.isArray(results)) return problem(400, "invalid-results", "results must be a list of {id, result}");
  const map = {};
  const known = new Set(found.metrics.tests.map((t) => t.id));
  for (const r of results) {
    if (!r || !known.has(r.id)) return problem(400, "invalid-results", `Unknown test id ${JSON.stringify(r?.id)}`);
    if (!RESULTS.includes(r.result)) return problem(400, "invalid-results", `Bad result for ${r.id}`);
    map[r.id] = r.result;
  }
  return json({ metricsVersion: found.metrics.version, ...rate(found.metrics, map) });
}

async function publish(request, env) {
  if (!env.ADMIN_TOKEN) return problem(503, "publishing-disabled", "ADMIN_TOKEN is not set");
  if (!env.METRICS) return problem(503, "publishing-disabled", "No METRICS KV namespace is bound");
  const auth = request.headers.get("Authorization") ?? "";
  if (!auth.startsWith("Bearer ") || !(await safeEqual(auth.slice(7), env.ADMIN_TOKEN))) {
    return problem(401, "unauthorized", "A valid admin token is required");
  }
  const body = await readBody(request, MAX_METRICS_BODY);
  if (body.error) return body.error;
  const m = body.value;
  const errors = validateMetrics(m);
  if (errors.length) return problem(422, "invalid-metrics", errors.slice(0, 10).join("; "));
  const current = (await latestMetrics(env)).metrics;
  if (!newer(m.version, current.version)) {
    return problem(409, "version-not-newer", `Version must be newer than ${current.version}`);
  }
  const text = JSON.stringify(m, null, 2) + "\n";
  const list = await versions(env);
  await env.METRICS.put(`metrics:${m.version}`, text);
  await env.METRICS.put("metrics:versions", JSON.stringify([m.version, ...list]));
  await env.METRICS.put("metrics:latest", text);
  return json({ published: m.version, tests: m.tests.length, sha256: await sha256Hex(text) }, 201);
}

function templates(path) {
  const catalog = TEMPLATES.catalog;
  if (!catalog) return problem(404, "not-found", "No templates in this deployment");
  if (path === "/v1/templates") return json(catalog, 200, { "Cache-Control": "public, max-age=300" });
  const m = path.match(/^\/v1\/templates\/([a-z0-9-]+)(?:\/(v[0-9]+\.[0-9]+(?:\.[0-9]+)?)\.zip)?$/);
  const t = m && catalog.templates.find((x) => x.name === m[1]);
  if (!t) return problem(404, "not-found", "No such template");
  if (!m[2]) return json({ ...t, download: `/v1/templates/${t.name}/${t.version}.zip` });
  if (m[2] !== t.version) {
    return problem(404, "not-found", `This service holds ${t.id}. Older releases are kept in the template archive.`);
  }
  const folder = `${t.name}-${t.version}`;
  const files = Object.entries(TEMPLATES.files[t.name]).map(([name, text]) => ({ name: `${folder}/${name}`, text }));
  if (t.binding === "serial-line") {
    files.push({ name: `${folder}/heart_bridge.py`, text: TEMPLATES.files.bridge["heart_bridge.py"] });
  }
  files.push({ name: `${folder}/HEART-TEMPLATES.md`, text: TEMPLATES.files._readme["README.md"] });
  files.push({ name: `${folder}/LICENSE`, text: TEMPLATES.files._readme.LICENSE });
  files.push({ name: `${folder}/NOTICE`, text: TEMPLATES.files._readme.NOTICE });
  files.push({ name: `${folder}/TEMPLATE-ID.txt`, text: `${t.id}\n` });
  return new Response(zip(files), {
    headers: {
      "Content-Type": "application/zip",
      "Content-Disposition": `attachment; filename="${folder}.zip"`,
      "Heart-Template": t.id,
      ...SECURITY_HEADERS,
    },
  });
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const path = url.pathname.replace(/\/+$/, "") || "/";
    const method = request.method;

    if (method === "OPTIONS") {
      return new Response(null, {
        status: 204,
        headers: { ...SECURITY_HEADERS, "Access-Control-Allow-Methods": "GET, POST", "Access-Control-Allow-Headers": "Content-Type" },
      });
    }

    try {
      if (method === "GET" && path === "/") return home(url);
      if (method === "GET" && path === "/v1/health") return json({ ok: true });
      if (method === "GET" && path === "/v1/metrics/latest") return serveMetrics(await latestMetrics(env), request);
      if (method === "GET" && path === "/v1/metrics/versions") return json({ versions: await versions(env) });
      if (method === "GET" && path.startsWith("/v1/metrics/")) {
        const v = path.slice("/v1/metrics/".length);
        if (!VERSION_RE.test(v)) return problem(404, "not-found", "No such metrics version");
        const found = await metricsVersion(env, v);
        return found ? serveMetrics(found, request) : problem(404, "not-found", "No such metrics version");
      }
      if (method === "GET" && path === "/v1/client/heart_rating.py") {
        return new Response(CLIENT_PY, {
          headers: {
            "Content-Type": "text/x-python; charset=utf-8",
            "Content-Disposition": 'attachment; filename="heart_rating.py"',
            "Heart-Client-Version": CLIENT_VERSION,
            ...SECURITY_HEADERS,
          },
        });
      }
      if (method === "GET" && path === "/v1/client/version") {
        const latest = (await latestMetrics(env)).metrics;
        return json({ client: CLIENT_VERSION, latestMetrics: latest.version, metricsNeedClient: latest.minClient });
      }
      if (method === "GET" && path.startsWith("/v1/templates")) return templates(path);
      if (method === "POST" && path === "/v1/score") return score(request, env);
      if (method === "PUT" && path === "/v1/metrics") return publish(request, env);
      return problem(404, "not-found", "No such endpoint");
    } catch (e) {
      return problem(500, "internal-error", "Unexpected error");
    }
  },
};
