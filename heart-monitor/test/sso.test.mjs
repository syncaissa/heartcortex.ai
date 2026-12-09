// One sign-in across heartcortex.ai and api.heartcortex.ai (SSO_SECRET, SSO_DOMAIN): the HEART Hub side.
// SPDX-License-Identifier: Apache-2.0
import { test } from "node:test";
import assert from "node:assert/strict";
import { createHmac, randomBytes } from "node:crypto";
const worker = (await import(process.env.HEART_WORKER ? new URL(`../../${process.env.HEART_WORKER}`, import.meta.url) : "../worker/worker.js")).default;
import { fakeDynamo, installFakeFetch } from "./dynamo-fake.mjs";

const SITE = "https://heart.test";
const ENDPOINT = "http://dynamodb-sso.test/";
installFakeFetch(ENDPOINT, fakeDynamo({ prefix: "heartaispec-" }));
let offset = 0;
const env = {
  SITE_URL: SITE, DEV_LOG_LINKS: "1", TEST_CLOCK: () => Date.now() + offset,
  AWS_ACCESS_KEY_ID: "AKIATESTTESTTESTTEST", AWS_SECRET_ACCESS_KEY: "test-secret-key", AWS_REGION: "us-east-1",
  DYNAMODB_ENDPOINT: ENDPOINT, DYNAMODB_TABLE_PREFIX: "heartaispec-", SESSION_SECRET: "test-session-secret-0123456789abcdef",
  TURNSTILE_SITE_KEY: "test-site-key", TURNSTILE_SECRET: "test-turnstile-secret", SITE_SIGNING_KEY: randomBytes(32).toString("base64url"),
  SSO_SECRET: "shared-sso-secret-0123456789abcdef", SSO_DOMAIN: "heart.test",
};
const CHROME = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36";
async function call(method, path, { cookie, form, e = env } = {}) {
  const h = new Headers({ "User-Agent": CHROME, "CF-IPCountry": "GB", "CF-Connecting-IP": `10.${randomBytes(3).join(".")}` });
  if (cookie) h.set("Cookie", cookie);
  let body;
  if (form) { h.set("Content-Type", "application/x-www-form-urlencoded"); h.set("Origin", SITE); body = new URLSearchParams(form).toString(); }
  const r = await worker.fetch(new Request(SITE + path, { method, headers: h, body, redirect: "manual" }), e);
  return { status: r.status, headers: r.headers, text: await r.text() };
}
const codeFor = (email) => {
  const m = [...(globalThis.__heartOutbox || [])].reverse().find((x) => x.to === email && /is your HEART Hub code/.test(x.subject));
  return m ? m.body.match(/^ {4}(\d{6})$/m)[1] : null;
};
const jar = (r) => r.headers.getSetCookie().map((c) => c.split(";")[0]).filter((c) => !/=$/.test(c)).join("; ");
const tok = (claim, secret = env.SSO_SECRET) => {   // what the HEART API makes with the same secret
  const body = Buffer.from(JSON.stringify(claim)).toString("base64url");
  return `${body}.${createHmac("sha256", `heartcortex-sso-v1\0${secret}`).update(body).digest("base64url")}`;
};
async function login(email) {
  offset += 31e3; globalThis.__heartOutbox = [];
  assert.equal((await call("POST", "/login", { form: { email, "cf-turnstile-response": "human-ok" } })).status, 200);
  return call("POST", "/login/verify", { form: { email, code: codeFor(email) } });
}

test("signing in on HEART Hub also sets hc_sso for the whole domain; signing out clears it", async () => {
  const v = await login("ann@example.com");
  assert.equal(v.status, 303);
  const sso = v.headers.getSetCookie().find((c) => c.startsWith("hc_sso="));
  assert.match(sso, /Domain=heart\.test; Path=\/; HttpOnly; Secure; SameSite=Lax; Max-Age=2592000/);
  const cookies = jar(v);
  assert.match((await call("GET", "/account", { cookie: cookies })).text, /ann@example\.com/);
  const out = await call("POST", "/logout", { cookie: cookies, form: {} });
  assert.ok(out.headers.getSetCookie().some((c) => /^hc_sso=;.*Max-Age=0/.test(c)));
});

test("signed in on the HEART API (hc_sso only): HEART Hub signs you in, making the account for that address", async () => {
  const sso = `hc_sso=${tok({ e: "newbie@example.com", aud: "site", exp: Date.now() + 3600e3 })}`;
  const r = await call("GET", "/devices", { cookie: sso });
  assert.equal(r.status, 303); assert.equal(r.headers.get("Location"), "/devices");
  const session = jar(r);
  const page = await call("GET", "/account", { cookie: `${session}; ${sso}` });
  assert.equal(page.status, 200); assert.match(page.text, /newbie@example\.com/);
});

test("signed out on the other site (hc_sso gone or for someone else): the session here no longer counts", async () => {
  const v = await login("bo@example.com");
  const cookies = jar(v);
  const sessionOnly = cookies.split("; ").find((c) => c.startsWith("heart_session="));
  assert.equal((await call("GET", "/account", { cookie: sessionOnly })).status, 303);
  const eve = `hc_sso=${tok({ e: "eve@example.com", aud: "site", exp: Date.now() + 3600e3 })}`;
  const r = await call("GET", "/account", { cookie: `${sessionOnly}; ${eve}` });
  assert.equal(r.status, 303);
  assert.doesNotMatch((await call("GET", "/account", { cookie: `${sessionOnly}; ${eve}` })).text, /bo@example\.com/);
});

test("a forged, expired or wrong-purpose hc_sso signs no one in; devices' routes are never touched", async () => {
  for (const c of [tok({ e: "x@example.com", aud: "site", exp: Date.now() + 3600e3 }, "wrong"), tok({ e: "x@example.com", aud: "site", exp: Date.now() - 1 }),
    tok({ e: "x@example.com", aud: "reason", exp: Date.now() + 60e3 })]) {
    const r = await call("GET", "/devices", { cookie: `hc_sso=${c}` });
    assert.match(r.headers.get("Location") || "", /^\/login/);
  }
  const good = `hc_sso=${tok({ e: "x@example.com", aud: "site", exp: Date.now() + 3600e3 })}`;
  assert.notEqual((await call("GET", "/v1/devices/0123456789abcdef", { cookie: good })).status, 303);
});

test("without SSO_SECRET nothing changes: no hc_sso cookie, sessions stand alone", async () => {
  const plain = { ...env, SSO_SECRET: "" };
  offset += 31e3; globalThis.__heartOutbox = [];
  await call("POST", "/login", { form: { email: "solo@example.com", "cf-turnstile-response": "human-ok" }, e: plain });
  const v = await call("POST", "/login/verify", { form: { email: "solo@example.com", code: codeFor("solo@example.com") }, e: plain });
  assert.ok(!v.headers.getSetCookie().some((c) => c.startsWith("hc_sso=")));
  assert.equal((await call("GET", "/account", { cookie: jar(v), e: plain })).status, 200);
});
