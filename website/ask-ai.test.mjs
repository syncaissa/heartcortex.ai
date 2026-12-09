// The Ask AI tab of the demo devices (/monitor/demos/ai): the whole-site build, a fake HEART API, a fake DynamoDB.
import { test } from "node:test";
import assert from "node:assert/strict";
import { createHmac, randomBytes } from "node:crypto";
import { fakeDynamo, installFakeFetch } from "../heart-monitor/test/dynamo-fake.mjs";
const worker = (await import("../FrontEnd/worker.js")).default;

const SITE = "https://heart.test", ENDPOINT = "http://dynamodb-askai.test/", API = "https://api.heart.test";
installFakeFetch(ENDPOINT, fakeDynamo({ prefix: "heartaispec-" }));
let apiCalls = [], apiAnswer = null;
const prev = globalThis.fetch;
globalThis.fetch = async (u, init = {}) => {
  if (String(u).startsWith(API)) {
    apiCalls.push({ url: String(u), auth: init.headers.Authorization, body: JSON.parse(init.body) });
    const [status, body] = apiAnswer || [200, { id: "x", status: "completed", text: "", json: { explanation: "The lead reads 3000 ohm, too high.",
      proposal: { target: "clinic", change: "Book a lead check", why: "Out of range" } }, model: { reasoning: "cloud", provider: "anthropic", model: "claude-haiku-5-5", fallbackUsed: false }, usage: {} }];
    return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
  }
  return prev(u, init);
};
let offset = 0;
const env = { SITE_URL: SITE, DEV_LOG_LINKS: "1", TEST_CLOCK: () => Date.now() + offset,
  AWS_ACCESS_KEY_ID: "AKIATESTTESTTESTTEST", AWS_SECRET_ACCESS_KEY: "test-secret-key", AWS_REGION: "us-east-1",
  DYNAMODB_ENDPOINT: ENDPOINT, DYNAMODB_TABLE_PREFIX: "heartaispec-", SESSION_SECRET: "test-session-secret-0123456789abcdef",
  TURNSTILE_SITE_KEY: "test-site-key", TURNSTILE_SECRET: "test-turnstile-secret", SITE_SIGNING_KEY: randomBytes(32).toString("base64url"),
  SSO_SECRET: "shared-sso-secret-0123456789abcdef", SSO_DOMAIN: "heart.test", HEART_API_URL: API };
async function call(method, path, { cookie, form } = {}) {
  const h = new Headers({ "User-Agent": "Mozilla/5.0 Chrome/130.0", "CF-IPCountry": "GB", "CF-Connecting-IP": `10.${randomBytes(3).join(".")}` });
  if (cookie) h.set("Cookie", cookie);
  let body;
  if (form) { h.set("Content-Type", "application/x-www-form-urlencoded"); h.set("Origin", SITE); body = new URLSearchParams(form).toString(); }
  const r = await worker.fetch(new Request(SITE + path, { method, headers: h, body, redirect: "manual" }), env);
  return { status: r.status, headers: r.headers, text: await r.text() };
}
async function signedIn(email) {
  offset += 31e3; globalThis.__heartOutbox = [];
  await call("POST", "/login", { form: { email, "cf-turnstile-response": "human-ok" } });
  const m = [...globalThis.__heartOutbox].reverse().find((x) => x.to === email);
  const v = await call("POST", "/login/verify", { form: { email, code: m.body.match(/^ {4}(\d{6})$/m)[1] } });
  return v.headers.getSetCookie().map((c) => c.split(";")[0]).join("; ");
}

test("the new tab lists the simulated devices; signed out, it asks you to sign in and calls no AI", async () => {
  apiCalls = [];
  const idx = await call("GET", "/monitor/demos/ai");
  assert.equal(idx.status, 200);
  assert.match(idx.text, /Ask AI \(simulated\)/); assert.match(idx.text, /SIMULATED devices, real AI/); assert.match(idx.text, /Pacemaker/);
  const one = await call("GET", "/monitor/demos/pacemaker/ai?ask=1");
  assert.match(one.text, /Sign in<\/a> to ask the AI/);
  assert.equal(apiCalls.length, 0);
  assert.match((await call("GET", "/monitor/demos")).text, /href="\/monitor\/demos\/ai"/);   // the tab is on every demo page
});

test("signed in: the device's state goes to the HEART API as the visitor; private readings stay; the HEART's decision is shown", async () => {
  const cookie = await signedIn("viv@example.com");
  apiCalls = [];
  const before = await call("GET", "/monitor/demos/pacemaker/ai", { cookie });
  assert.equal(apiCalls.length, 0);                                 // only a press of the button asks
  const r = await call("GET", "/monitor/demos/pacemaker/ai?ask=1", { cookie });
  assert.equal(r.status, 200); assert.equal(r.headers.get("Refresh"), null);   // never reloads into a second call
  assert.equal(apiCalls.length, 1);
  const c = apiCalls[0];
  assert.equal(c.url, `${API}/heart/v1/reason`);
  const [body, mac] = c.auth.replace(/^Bearer hcs_/, "").split(".");
  assert.equal(mac, createHmac("sha256", `heartcortex-sso-v1\0${env.SSO_SECRET}`).update(body).digest("base64url"));
  const claim = JSON.parse(Buffer.from(body, "base64url").toString());
  assert.equal(claim.e, "viv@example.com"); assert.equal(claim.aud, "reason"); assert.ok(claim.exp - Date.now() <= 120e3);
  assert.equal(c.body.task, "propose"); assert.equal(c.body.output.format, "json");
  assert.deepEqual(c.body.context.map((x) => x.privacy), ["public", "internal"]);
  const sent = JSON.stringify(c.body.context);
  assert.doesNotMatch(sent, /Heart rate/);                         // the pacemaker's private reading
  assert.match(before.text, /Kept on the device[\s\S]*Heart rate/);
  assert.match(r.text, /The lead reads 3000 ohm, too high\./); assert.match(r.text, /Book a lead check/);
  assert.match(r.text, /only reports \(Autonomy Level A1\)/);
});

test("an A3 device: the HEART acts on AI proposals only through a Command Center, and this demo changes nothing", async () => {
  const cookie = await signedIn("vic@example.com");
  const r = await call("GET", "/monitor/demos/greenhouse/ai?ask=1", { cookie });
  assert.match(r.text, /Autonomy Level A3\)\. The standard lets its HEART act on an AI proposal only when the AI comes through a Command Center/);
  assert.match(r.text, /nothing is changed/);
});

test("the day's simulator calls used up, or the API down: a plain message, never the API's text", async () => {
  const cookie = await signedIn("vin@example.com");
  apiAnswer = [429, { code: "budget-exceeded", detail: "secret detail" }];
  try {
    const r = await call("GET", "/monitor/demos/thermostat/ai?ask=1", { cookie });
    assert.match(r.text, /used today&#39;s AI calls for simulated devices|used today's AI calls for simulated devices/); assert.doesNotMatch(r.text, /secret detail/);
    apiAnswer = [503, { code: "model-unavailable" }];
    assert.match((await call("GET", "/monitor/demos/thermostat/ai?ask=1", { cookie })).text, /did not answer just now/);
  } finally { apiAnswer = null; }
});
