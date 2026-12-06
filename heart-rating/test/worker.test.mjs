import { test } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
// The exact file that is pasted into the Cloudflare dashboard.
import worker from "../worker/worker.js";

const BUNDLED_METRICS = JSON.parse(readFileSync(new URL("../metrics/heart-metrics.json", import.meta.url), "utf8"));
// The template release comes from heart-templates/catalog.json, so the template test follows new releases.
const TEMPLATE_RELEASE = JSON.parse(readFileSync(new URL("../../heart-templates/catalog.json", import.meta.url), "utf8")).release;
const CLIENT_VERSION = readFileSync(new URL("../client/heart_rating.py", import.meta.url), "utf8").match(/^CLIENT_VERSION = "([^"]+)"/m)[1];

// A minimal in-memory stand-in for a KV namespace.
function memoryKV() {
  const m = new Map();
  return { get: async (k) => m.get(k) ?? null, put: async (k, v) => void m.set(k, v) };
}

const call = (path, init = {}, env = {}) => worker.fetch(new Request(`https://rating.test${path}`, init), env);

// The rating, as the service computes it.
async function rate(_metrics, results) {
  const body = JSON.stringify({ results: Object.entries(results).map(([id, result]) => ({ id, result })) });
  return (await call("/v1/score", { method: "POST", body })).json();
}

test("home page and health", async () => {
  const r = await call("/");
  assert.equal(r.status, 200);
  assert.match(await r.text(), /HEART-Rating service/);
  assert.equal((await call("/v1/health")).status, 200);
});

test("latest metrics are served with an ETag, and revalidate", async () => {
  const r = await call("/v1/metrics/latest");
  assert.equal(r.status, 200);
  const m = await r.json();
  assert.equal(m.version, BUNDLED_METRICS.version);
  const etag = r.headers.get("ETag");
  const again = await call("/v1/metrics/latest", { headers: { "If-None-Match": etag } });
  assert.equal(again.status, 304);
});

test("versions and a named version", async () => {
  const v = await (await call("/v1/metrics/versions")).json();
  assert.deepEqual(v.versions, [BUNDLED_METRICS.version]);
  assert.equal((await call(`/v1/metrics/${BUNDLED_METRICS.version}`)).status, 200);
  assert.equal((await call("/v1/metrics/1999.1.1")).status, 404);
  assert.equal((await call("/v1/metrics/..%2Fsecret")).status, 404);
});

test("the client can be downloaded", async () => {
  const r = await call("/v1/client/heart_rating.py");
  assert.equal(r.status, 200);
  assert.equal(r.headers.get("Heart-Client-Version"), CLIENT_VERSION);
  assert.match(await r.text(), /def rate\(metrics, results\)/);
});

test("bundled metrics are accepted by the service's own checks", async () => {
  const env = { METRICS: memoryKV(), ADMIN_TOKEN: "t".repeat(40) };
  const next = { ...BUNDLED_METRICS, version: "2099.1.1" };
  const r = await call("/v1/metrics", { method: "PUT", body: JSON.stringify(next), headers: { Authorization: `Bearer ${"t".repeat(40)}` } }, env);
  assert.equal(r.status, 201, await r.text());
});

test("rating: everything passes gives 10, Excellent", async () => {
  const all = Object.fromEntries(BUNDLED_METRICS.tests.map((t) => [t.id, "pass"]));
  const r = await rate(BUNDLED_METRICS, all);
  assert.equal(r.rating, 10);
  assert.equal(r.label, "Excellent");
  assert.equal(r.provisional, false);
});

test("rating: one critical failure gives no number, Non-conforming (Part 9, 8.1)", async () => {
  const res = Object.fromEntries(BUNDLED_METRICS.tests.map((t) => [t.id, "pass"]));
  res["SEC-02-TOKEN-AUDIENCE"] = "fail";
  const r = await rate(BUNDLED_METRICS, res);
  assert.equal(r.rating, null);
  assert.equal(r.label, "Non-conforming");
});

test("rating: one MUST failure caps at 6.9", async () => {
  const res = Object.fromEntries(BUNDLED_METRICS.tests.map((t) => [t.id, "pass"]));
  res["P3-PULSE"] = "fail";
  assert.equal((await rate(BUNDLED_METRICS, res)).rating, 6.9);
});

test("rating: should failures lower the score but keep it Good or better", async () => {
  const res = Object.fromEntries(BUNDLED_METRICS.tests.map((t) => [t.id, "pass"]));
  for (const t of BUNDLED_METRICS.tests) if (t.requirement === "should") res[t.id] = "fail";
  const r = await rate(BUNDLED_METRICS, res);
  assert.ok(r.rating >= 7 && r.rating < 10, `got ${r.rating}`);
});

test("rating: untested required tests make it provisional and cap at 8.9", async () => {
  const res = Object.fromEntries(BUNDLED_METRICS.tests.map((t) => [t.id, "pass"]));
  res["P6-STOP"] = "untested";
  const r = await rate(BUNDLED_METRICS, res);
  assert.equal(r.rating, 8.9);
  assert.equal(r.provisional, true);
});

test("rating: JavaScript and Python formulas agree", async () => {
  const cases = [];
  const ids = BUNDLED_METRICS.tests.map((t) => t.id);
  const outcomes = ["pass", "fail", "untested", "not-applicable"];
  let seed = 7;
  const rnd = () => ((seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648);
  for (let i = 0; i < 200; i++) {
    const pick = rnd() < 0.5 ? ["pass", "pass", "pass", "not-applicable", "fail"] : outcomes;
    cases.push(Object.fromEntries(ids.map((id) => [id, pick[Math.floor(rnd() * pick.length)]])));
  }
  const py = execFileSync("python3", ["-c", `
import json, sys
sys.path.insert(0, "client")
import heart_rating as h
m = json.load(open("metrics/heart-metrics.json"))
cases = json.load(sys.stdin)
print(json.dumps([[h.rate(m, {k: (v, "") for k, v in c.items()})[x] for x in ("rating", "label", "provisional")] for c in cases]))
`], { input: JSON.stringify(cases) });
  const pyOut = JSON.parse(py);
  for (const [i, c] of cases.entries()) {
    const r = await rate(BUNDLED_METRICS, c);
    assert.deepEqual([r.rating, r.label, r.provisional], pyOut[i], `case ${i}`);
  }
});

test("score endpoint computes a rating and rejects bad input", async () => {
  const results = BUNDLED_METRICS.tests.map((t) => ({ id: t.id, result: "pass" }));
  const ok = await call("/v1/score", { method: "POST", body: JSON.stringify({ results }) });
  assert.equal(ok.status, 200);
  assert.equal((await ok.json()).rating, 10);
  const bad = await call("/v1/score", { method: "POST", body: JSON.stringify({ results: [{ id: "NOPE", result: "pass" }] }) });
  assert.equal(bad.status, 400);
  const notJson = await call("/v1/score", { method: "POST", body: "{" });
  assert.equal(notJson.status, 400);
  const big = await call("/v1/score", { method: "POST", body: "x".repeat(300 * 1024) });
  assert.equal(big.status, 413);
});

test("publishing: refused without setup, without a token, or with a wrong token", async () => {
  const body = JSON.stringify({ ...BUNDLED_METRICS, version: "2026.12.30" });
  assert.equal((await call("/v1/metrics", { method: "PUT", body })).status, 503);
  const env = { METRICS: memoryKV(), ADMIN_TOKEN: "s3cret-token-for-tests" };
  assert.equal((await call("/v1/metrics", { method: "PUT", body }, env)).status, 401);
  assert.equal((await call("/v1/metrics", { method: "PUT", body, headers: { Authorization: "Bearer wrong" } }, env)).status, 401);
});

test("publishing: a newer valid version becomes latest; older or invalid ones are refused", async () => {
  const env = { METRICS: memoryKV(), ADMIN_TOKEN: "s3cret-token-for-tests" };
  const auth = { Authorization: "Bearer s3cret-token-for-tests" };
  const next = { ...BUNDLED_METRICS, version: "2026.12.30" };
  const r = await call("/v1/metrics", { method: "PUT", body: JSON.stringify(next), headers: auth }, env);
  assert.equal(r.status, 201);
  assert.equal((await (await call("/v1/metrics/latest", {}, env)).json()).version, "2026.12.30");
  assert.deepEqual((await (await call("/v1/metrics/versions", {}, env)).json()).versions, ["2026.12.30", BUNDLED_METRICS.version]);
  assert.equal((await call(`/v1/metrics/${BUNDLED_METRICS.version}`, {}, env)).status, 200);
  const old = await call("/v1/metrics", { method: "PUT", body: JSON.stringify(next), headers: auth }, env);
  assert.equal(old.status, 409);
  const broken = { ...BUNDLED_METRICS, version: "2027.1.1", tests: [{ id: "x", requirement: "maybe" }] };
  const bad = await call("/v1/metrics", { method: "PUT", body: JSON.stringify(broken), headers: auth }, env);
  assert.equal(bad.status, 422);
});

test("unknown paths and methods", async () => {
  assert.equal((await call("/nope")).status, 404);
  assert.equal((await call("/v1/metrics/latest", { method: "DELETE" })).status, 404);
});

test("templates: catalog, details, and a zip that unpacks with the right files", async () => {
  const cat = await (await call("/v1/templates")).json();
  assert.ok(cat.templates.length >= 10);
  const rust = await (await call("/v1/templates/rust")).json();
  assert.equal(rust.id, `heart/embeddedstandard/rust/${TEMPLATE_RELEASE}`);
  const r = await call(`/v1/templates/rust/${rust.version}.zip`);
  assert.equal(r.status, 200);
  assert.equal(r.headers.get("Heart-Template"), rust.id);
  const bytes = new Uint8Array(await r.arrayBuffer());
  const { writeFileSync, mkdtempSync, readFileSync } = await import("node:fs");
  const dir = mkdtempSync("/tmp/heart-zip-");
  writeFileSync(`${dir}/t.zip`, bytes);
  execFileSync("python3", ["-c", "import zipfile,sys; z=zipfile.ZipFile(sys.argv[1]); assert z.testzip() is None; z.extractall(sys.argv[2])", `${dir}/t.zip`, dir]);
  assert.match(readFileSync(`${dir}/rust-${rust.version}/heart.rs`, "utf8"), /heart\/embeddedstandard\/rust\/v1\.2611/);
  execFileSync("rm", ["-rf", dir]);
  const device = await call(`/v1/templates/c-baremetal/${TEMPLATE_RELEASE}.zip`);
  const text = new TextDecoder("latin1").decode(new Uint8Array(await device.arrayBuffer()));
  assert.ok(text.includes("heart_bridge.py"), "device templates include the bridge");
  assert.equal((await call("/v1/templates/rust/v1.1111.zip")).status, 404);
  assert.equal((await call("/v1/templates/nope")).status, 404);
  assert.equal((await call("/v1/templates/..%2F..%2Fetc")).status, 404);
});
