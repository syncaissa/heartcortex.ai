// Tests for the HEART Hub Worker (specification_heartcortex/Version1/HEART-Monitor-1.0.md). Run: node --test test/
// Template: heart/embeddedstandard/monitor-site/v1.2611
// SPDX-License-Identifier: Apache-2.0
import { test } from "node:test";
import assert from "node:assert/strict";
import { createHash, createPublicKey, generateKeyPairSync, randomBytes, randomUUID, sign as edSign, verify as edVerify } from "node:crypto";
// HEART_WORKER=FrontEnd/worker.js runs these same tests against the whole-site build.
const worker = (await import(process.env.HEART_WORKER ? new URL(`../../${process.env.HEART_WORKER}`, import.meta.url) : "../worker/worker.js")).default;
import { fakeDynamo, installFakeFetch } from "./dynamo-fake.mjs";
import { message, nonce } from "./cc-helpers.mjs";

const SITE = "https://monitor.test";
const ENDPOINT = "http://dynamodb.test/";
const dynamo = fakeDynamo({ prefix: "heartaispec-" });
installFakeFetch(ENDPOINT, dynamo);
let offset = 0;
// A test that times windows of a second or two freezes the base of the clock, so a busy machine cannot stretch them.
let frozen = null;
const clockNow = () => (frozen ?? Date.now()) + offset;
const env = {
  CC_DERIVE_KEYS_FOR_TESTS: "1", SITE_URL: SITE, DEV_LOG_LINKS: "1", TEST_CLOCK: clockNow,
  AWS_ACCESS_KEY_ID: "AKIATESTTESTTESTTEST", AWS_SECRET_ACCESS_KEY: "test-secret-key", AWS_REGION: "us-east-1",
  DYNAMODB_ENDPOINT: ENDPOINT, DYNAMODB_TABLE_PREFIX: "heartaispec-", SESSION_SECRET: "test-session-secret-0123456789abcdef",
  TURNSTILE_SITE_KEY: "test-site-key", TURNSTILE_SECRET: "test-turnstile-secret",
  SITE_SIGNING_KEY: randomBytes(32).toString("base64url"),
};
// Checks a decision as a device must (API Standard 6.3, remote-site; 7.4 rule 17): Ed25519 over "HEART-v1/decision",
// a zero byte and the RFC 8785 JSON of the four fields, with the decision key pinned at hello as siteKey.
function decisionVerifies(d, siteKeyB64) {
  const key = createPublicKey({ key: { kty: "OKP", crv: "Ed25519", x: siteKeyB64 }, format: "jwk" });
  return edVerify(null, message("decision", { actionId: d.actionId, at: d.at, decision: d.decision, digest: d.digest }), key, Buffer.from(d.signature, "base64url"));
}
const sha = (s) => createHash("sha256").update(s).digest("hex");
const ALPHA = "0123456789ABCDEFGHJKMNPQRSTVWXYZ";
const CHROME = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36";
const FIREFOX = "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:132.0) Gecko/20100101 Firefox/132.0";
const randomIp = () => `10.${randomBytes(3).join(".")}`;

function newDevice() {
  const code = [...randomBytes(20)].map((b) => ALPHA[b & 31]).join("");
  return { id: randomBytes(8).toString("hex"), code, pretty: code.match(/.{5}/g).join("-"), key: randomBytes(32).toString("base64url") };
}

// Each call comes from a new random address unless `ip` is given, so per-network limits stay out of the way.
async function call(method, path, { body, headers = {}, cookie, form, ip, worker: w = worker, env: e = env } = {}) {
  const h = new Headers({ "User-Agent": CHROME, "CF-IPCountry": "GB", "CF-Connecting-IP": ip || randomIp(), ...headers });
  if (cookie) h.set("Cookie", cookie);
  let payload;
  if (form) { h.set("Content-Type", "application/x-www-form-urlencoded"); h.set("Origin", h.get("Origin") ?? SITE); payload = new URLSearchParams(form).toString(); }
  else if (body !== undefined) { h.set("Content-Type", h.get("Content-Type") ?? "application/json"); payload = typeof body === "string" ? body : JSON.stringify(body); }
  const r = await w.fetch(new Request(SITE + path, { method, headers: h, body: payload, redirect: "manual" }), e);
  const text = await r.text();
  let json; try { json = JSON.parse(text); } catch { /* html */ }
  return { status: r.status, headers: r.headers, text, json };
}

const hello = (d, extra = {}) => call("POST", `/v1/devices/${d.id}/hello`, { body: { claimHash: sha(`heart-claim:${d.code}`), keyHash: sha(d.key), template: "heart/embeddedstandard/python/v1.2611", ...extra } });

function env_(type, data, privacy = "public") {
  return { specversion: "1.0", id: randomUUID(), source: "/heart/org.example.x/unit-1", type, time: new Date().toISOString(), datacontenttype: "application/json", heartversion: "1.0", heartprivacy: privacy, data };
}
const pulse = (status = "healthy", seq = 1) => env_("heart.pulse", { system: { id: "org.example.x" }, status, sequence: seq, intervalSec: 30 });
const alert = (id, status = "escalated") => env_("heart.arrhythmia", { id, code: "system.main-function-lost", severity: "critical", status, detectedAt: "2026-11-08T10:00:00Z", summary: "private words" });
const report = (d, body, key = d.key) => call("POST", `/v1/devices/${d.id}/report`, { body, headers: { Authorization: `Bearer ${key}` } });

const outbox = () => (globalThis.__heartOutbox ||= []);
function codeFor(email) {
  const m = [...outbox()].reverse().find((x) => x.to === email && /is your HEART Hub code/.test(x.subject));
  return m ? m.body.match(/^ {4}(\d{6})$/m)[1] : null;
}
const startLogin = (email, opts = {}) => call("POST", "/login", { ...opts, form: { email, "cf-turnstile-response": "human-ok", ...opts.form } });
const verifyLogin = (email, code, opts = {}) => call("POST", "/login/verify", { ...opts, form: { email, code, ...opts.form } });
const other = (code) => String((Number(code) + 1) % 1e6).padStart(6, "0");

async function loginAs(email, opts = {}) {
  offset += 31e3;                                  // codes to one address are at least 30 seconds apart
  globalThis.__heartOutbox = [];
  const norm = email.trim().toLowerCase();
  const s = await startLogin(email, opts);
  assert.equal(s.status, 200, s.text);
  const v = await verifyLogin(norm, codeFor(norm), opts);
  assert.equal(v.status, 303, v.text);
  return { cookie: v.headers.get("Set-Cookie").split(";")[0], email: norm };
}
const me = async (who) => (await call("GET", "/api/me", { cookie: who.cookie })).json;

const alice = await loginAs("alice@example.com");
const bob = await loginAs("bob@example.com");

// ------------------------------------------------------------------ devices

test("hello: new, repeated, and a conflicting second hello", async () => {
  const d = newDevice();
  assert.equal((await hello(d)).status, 201);
  assert.equal((await hello(d)).status, 200);
  const imposter = { ...newDevice(), id: d.id };
  assert.equal((await hello(imposter)).status, 409);
  assert.equal((await call("POST", "/v1/devices/XYZ/hello", { body: {} })).status, 400);
  assert.equal((await call("POST", `/v1/devices/${newDevice().id}/hello`, { body: { claimHash: "x" } })).status, 400);
});

test("before registration nothing is stored", async () => {
  const d = newDevice();
  await hello(d);
  const r = await report(d, { pulse: pulse("failing"), alerts: [alert(randomUUID())] });
  assert.equal(r.status, 202);
  assert.deepEqual(r.json, { claimed: false, nextSec: 300 });
  const rows = dynamo.rows("monitor").filter((x) => x.pk === `DEVICE#${d.id}`);
  assert.equal(rows.length, 1);
  assert.equal(rows[0].last_seen, undefined); assert.equal(rows[0].status, undefined);
});

test("reports need the device key, and unknown devices must say hello", async () => {
  const d = newDevice();
  assert.equal((await report(d, { pulse: pulse() })).status, 404);
  await hello(d);
  assert.equal((await report(d, { pulse: pulse() }, "wrong")).status, 401);
  assert.equal((await call("POST", `/v1/devices/${d.id}/report`, { body: { pulse: pulse() } })).status, 401);
});

test("registering: wrong codes are refused and locked out; the right code makes you the owner", async () => {
  const d = newDevice();
  await hello(d);
  for (let i = 0; i < 4; i++) {
    const r = await call("POST", "/register", { cookie: alice.cookie, form: { id: d.id, code: newDevice().code } });
    assert.match(r.text, /do not match/);
  }
  await call("POST", "/register", { cookie: alice.cookie, form: { id: d.id, code: newDevice().code } });  // fifth: locks
  const locked = await call("POST", "/register", { cookie: alice.cookie, form: { id: d.id, code: d.pretty } });
  assert.match(locked.text, /Too many wrong codes/);
  offset += 3601e3;
  const ok = await call("POST", "/register", { cookie: alice.cookie, form: { id: d.id, code: d.pretty.toLowerCase(), name: "Kitchen fan" } });
  assert.equal(ok.status, 303); assert.equal(ok.headers.get("Location"), `/device/${d.id}`);
  const stolen = await call("POST", "/register", { cookie: bob.cookie, form: { id: d.id, code: d.pretty } });
  assert.match(stolen.text, /do not match/, "a registered device must look the same as a wrong code");
  assert.equal((await call("POST", "/register", { form: { id: d.id, code: d.pretty } })).status, 303);  // not signed in: to sign-in
  const row = dynamo.rows("monitor").find((x) => x.pk === `DEVICE#${d.id}`);
  assert.equal(row.owner, (await me(alice)).user_id, "the owner is the account ID, not an email address");
  assert.equal(row.ttl, undefined, "a registered device is never deleted by age");
});

async function owned(who = alice) {
  const d = newDevice();
  await hello(d);
  await call("POST", "/register", { cookie: who.cookie, form: { id: d.id, code: d.code, name: "Test <b>device</b>" } });
  return d;
}

test("reports: stored for the owner, only listed public fields kept, private envelopes refused", async () => {
  const d = await owned();
  const aid = randomUUID();
  const r = await report(d, { pulse: pulse("failing", 7), alerts: [alert(aid)] });
  assert.equal(r.status, 200); assert.deepEqual(r.json, { claimed: true, nextSec: 30, approvals: "off" });
  const row = dynamo.rows("monitor").find((x) => x.pk === `DEVICE#${d.id}` && x.sk === `ALERT#${aid}`);
  assert.equal(row.code, "system.main-function-lost");
  assert.ok(!JSON.stringify(row).includes("private words"), "summary must not be stored");
  offset += 11e3;
  const priv = await report(d, { pulse: pulse("healthy", 8, "internal"), alerts: [alert(randomUUID())].map((a) => ({ ...a, heartprivacy: "internal" })) });
  assert.equal(priv.status, 400);
  assert.equal((await report(d, { pulse: { ...pulse(), data: { status: "on fire", sequence: 1, intervalSec: 30 } } })).status, 400);
  assert.equal((await report(d, "x".repeat(17000))).status, 413);
  assert.equal((await report(d, { pulse: pulse("healthy", 9) })).status, 200);
  assert.equal((await report(d, { pulse: pulse("healthy", 10) })).status, 429, "reports more often than every 10 s are refused");
});

test("pages are private: others get the same 'not found' as a missing device", async () => {
  const d = await owned();
  offset += 11e3;
  await report(d, { pulse: pulse("failing"), alerts: [alert(randomUUID())] });
  const mine = await call("GET", `/device/${d.id}`, { cookie: alice.cookie });
  assert.equal(mine.status, 200);
  assert.match(mine.text, /Failing/); assert.match(mine.text, /The system cannot do its main job/);
  // Built into the whole site, a standard fault code links to its page there; the HEART Hub on its own shows it as text.
  if (process.env.HEART_WORKER) assert.ok(mine.text.includes('<strong><a href="/faults/system.main-function-lost">system.main-function-lost</a></strong>'), "the code links to its page");
  else assert.ok(mine.text.includes("<strong>system.main-function-lost</strong>") && !mine.text.includes('href="/faults/'), "no link without the site");
  assert.ok(mine.text.includes("Test &lt;b&gt;device&lt;/b&gt;") && !mine.text.includes("<b>device</b>"), "names are escaped");
  assert.match(mine.headers.get("Content-Security-Policy"), /default-src 'none'/);
  assert.equal(mine.headers.get("Referrer-Policy"), "same-origin");
  const anon = await call("GET", `/device/${d.id}`);
  const missing = await call("GET", `/device/${newDevice().id}`);
  const stranger = await call("GET", `/device/${d.id}`, { cookie: bob.cookie });
  assert.equal(anon.status, 404); assert.equal(stranger.status, 404);
  assert.equal(anon.text, missing.text);
  assert.equal((await call("GET", `/v1/devices/${d.id}`)).status, 404);
  assert.equal((await call("GET", `/v1/devices/${d.id}`, { cookie: alice.cookie })).json.status, "failing");
});

test("sharing: a secret link, a new link cancels the old, public, and private again", async () => {
  const d = await owned();
  const s1 = (await call("POST", `/device/${d.id}/share`, { cookie: alice.cookie, form: { mode: "link" } })).text.match(/\?s=([A-Za-z0-9_-]+)/)[1];
  assert.equal((await call("GET", `/device/${d.id}?s=${s1}`)).status, 200);
  assert.equal((await call("GET", `/device/${d.id}?s=wrong`)).status, 404);
  const j = await call("GET", `/v1/devices/${d.id}?s=${s1}`);
  assert.equal(j.status, 200); assert.equal(j.headers.get("Access-Control-Allow-Origin"), "*");
  const s2 = (await call("POST", `/device/${d.id}/share`, { cookie: alice.cookie, form: { mode: "link" } })).text.match(/\?s=([A-Za-z0-9_-]+)/)[1];
  assert.equal((await call("GET", `/device/${d.id}?s=${s1}`)).status, 404, "the old link is cancelled");
  assert.equal((await call("GET", `/device/${d.id}?s=${s2}`)).status, 200);
  assert.equal((await call("POST", `/device/${d.id}/share`, { cookie: bob.cookie, form: { mode: "public" } })).status, 404, "only the owner can share");
  await call("POST", `/device/${d.id}/share`, { cookie: alice.cookie, form: { mode: "public" } });
  assert.equal((await call("GET", `/device/${d.id}`)).status, 200);
  await call("POST", `/device/${d.id}/share`, { cookie: alice.cookie, form: { mode: "private" } });
  assert.equal((await call("GET", `/device/${d.id}`)).status, 404);
  assert.equal((await call("GET", `/device/${d.id}?s=${s2}`)).status, 404);
});

test("Flatline: shown after three silent intervals, one email to the primary address, and another when it is back", async () => {
  const d = await owned();
  offset += 11e3;
  await report(d, { pulse: pulse("healthy") });
  offset += 100e3;
  assert.match((await call("GET", `/device/${d.id}`, { cookie: alice.cookie })).text, /Not heard from/);
  globalThis.__heartOutbox = [];
  await worker.scheduled({}, env);
  await worker.scheduled({}, env);
  const quiet = outbox().filter((m) => m.body.includes(d.id));
  assert.equal(quiet.length, 1); assert.match(quiet[0].subject, /gone quiet/);
  assert.equal(quiet[0].to, "alice@example.com");
  await report(d, { pulse: pulse("healthy", 2) });
  const back = outbox().filter((m) => m.body.includes(d.id));
  assert.equal(back.length, 2); assert.match(back[1].subject, /is back/);
  assert.match((await call("GET", `/device/${d.id}`, { cookie: alice.cookie })).text, /Healthy/);
});

test("forgetting deletes the data, and the device can be registered again", async () => {
  const d = await owned();
  offset += 11e3;
  await report(d, { pulse: pulse("failing"), alerts: [alert(randomUUID())] });
  assert.equal((await call("POST", `/device/${d.id}/forget`, { cookie: bob.cookie, form: { confirm: "yes" } })).status, 404);
  assert.equal((await call("POST", `/device/${d.id}/forget`, { cookie: alice.cookie, form: { confirm: "yes" } })).status, 303);
  const rows = dynamo.rows("monitor").filter((x) => x.pk === `DEVICE#${d.id}`);
  assert.equal(rows.length, 1, "the alerts are gone");
  assert.equal(rows[0].owner, undefined); assert.equal(rows[0].last_seen, undefined);
  assert.equal((await call("GET", `/device/${d.id}`, { cookie: alice.cookie })).status, 404);
  assert.equal((await report(d, { pulse: pulse() })).status, 202);
  const again = await call("POST", "/register", { cookie: bob.cookie, form: { id: d.id, code: d.code } });
  assert.equal(again.status, 303);
});

// ------------------------------------------------------------------ approvals

const approvalReq = (over = {}) => ({ actionId: randomUUID(), digest: randomBytes(32).toString("hex"), title: "Ramp rate",
  change: "2.0 → 1.6 °C per minute", physical: true, expiresAt: new Date(Date.now() + offset + 86400e3).toISOString(), ...over });

test("approvals: off by default, so a device cannot ask until its owner lets it", async () => {
  const d = await owned();
  offset += 11e3;
  const r = await report(d, { pulse: pulse(), approvals: [approvalReq()] });
  assert.equal(r.json.approvals, "off");
  assert.equal(r.json.decisions, undefined);
  assert.equal(dynamo.rows("monitor").filter((x) => x.pk === `DEVICE#${d.id}` && x.sk.startsWith("APPROVAL#")).length, 0, "nothing is stored while off");
  assert.equal((await report(d, { pulse: pulse(), approvals: [{ ...approvalReq(), digest: "nope" }] })).status, 400);
  assert.equal((await report(d, { pulse: pulse(), approvals: Array.from({ length: 5 }, () => approvalReq()) })).status, 400);
});

test("approvals: the owner is emailed, approves with a code bound to that change, and the device gets the decision", async () => {
  const d = await owned();
  await call("POST", `/device/${d.id}/approvals`, { cookie: alice.cookie, form: { mode: "on" } });
  globalThis.__heartOutbox = [];
  offset += 11e3;
  const ask = approvalReq();
  const r = await report(d, { pulse: pulse(), approvals: [ask] });
  assert.equal(r.json.approvals, "on"); assert.deepEqual(r.json.decisions, []);
  const mail = outbox().find((m) => /asks you to approve a change/.test(m.subject));
  assert.equal(mail.to, "alice@example.com"); assert.match(mail.body, /Ramp rate: 2\.0 → 1\.6/); assert.match(mail.body, /physical world/);
  offset += 11e3;
  await report(d, { pulse: pulse(), approvals: [ask] });
  assert.equal(outbox().filter((m) => /asks you to approve/.test(m.subject)).length, 1, "one email per request");

  const page = await call("GET", `/device/${d.id}`, { cookie: alice.cookie });
  assert.match(page.text, /id="approvals"/); assert.match(page.text, /Ramp rate/); assert.match(page.text, /Approve…/);
  assert.equal((await call("GET", `/device/${d.id}`, { cookie: bob.cookie })).status, 404);
  assert.equal((await call("POST", `/device/${d.id}/approve`, { cookie: bob.cookie, form: { action: ask.actionId } })).status, 404, "only the owner decides");

  offset += 31e3;
  globalThis.__heartOutbox = [];
  const start = await call("POST", `/device/${d.id}/approve`, { cookie: alice.cookie, form: { action: ask.actionId } });
  assert.match(start.text, /Code from your email/);
  const codeMail = outbox().at(-1);
  assert.match(codeMail.body, /approve a change on your device/); assert.match(codeMail.body, /Ramp rate: 2\.0 → 1\.6/);
  const code = codeMail.body.match(/^ {4}(\d{6})$/m)[1];
  const wrong = await call("POST", `/device/${d.id}/approve/verify`, { cookie: alice.cookie, form: { action: ask.actionId, code: other(code) } });
  assert.match(wrong.text, /not right/);
  const signIn = await verifyLogin("alice@example.com", code);
  assert.equal(signIn.status, 401, "an approval code cannot sign anyone in");
  const ok = await call("POST", `/device/${d.id}/approve/verify`, { cookie: alice.cookie, form: { action: ask.actionId, code } });
  assert.match(ok.text, /Approved: Ramp rate/);
  offset += 11e3;
  const back = await report(d, { pulse: pulse(), approvals: [ask] });
  assert.deepEqual(back.json.decisions.map((x) => [x.actionId, x.decision, x.digest]), [[ask.actionId, "approve", ask.digest]],
    "the decision carries the digest, so the device knows exactly what was approved");
  const { siteKey } = (await hello(d)).json;
  const dec = back.json.decisions[0];
  assert.ok(decisionVerifies(dec, siteKey), "the decision is signed by the site key the device pinned at hello");
  assert.ok(Math.abs(Date.parse(dec.at) - (Date.now() + offset)) < 2000, "'at' is the time of sending, so a device can refuse an old one");
  assert.ok(!decisionVerifies({ ...dec, decision: "deny" }, siteKey), "changing any field breaks the signature");
  assert.ok(!decisionVerifies({ ...dec, digest: "0".repeat(64) }, siteKey));
  assert.equal((await call("POST", `/device/${d.id}/approve/verify`, { cookie: alice.cookie, form: { action: ask.actionId, code } })).text.includes("no longer waiting"), true);
});

test("approvals: denying needs no code, expired requests cannot be approved, and forgetting a device removes them", async () => {
  const d = await owned();
  await call("POST", `/device/${d.id}/approvals`, { cookie: alice.cookie, form: { mode: "on" } });
  offset += 11e3;
  const no = approvalReq(), late = approvalReq({ expiresAt: new Date(Date.now() + offset + 600e3).toISOString() });
  await report(d, { pulse: pulse(), approvals: [no, late] });
  assert.match((await call("POST", `/device/${d.id}/deny`, { cookie: alice.cookie, form: { action: no.actionId } })).text, /Denied: Ramp rate/);
  offset += 700e3;
  assert.match((await call("POST", `/device/${d.id}/approve`, { cookie: alice.cookie, form: { action: late.actionId } })).text, /no longer waiting/);
  const back = await report(d, { pulse: pulse() });
  assert.deepEqual(back.json.decisions.map((x) => x.decision), ["deny"]);
  await call("POST", `/device/${d.id}/forget`, { cookie: alice.cookie, form: { confirm: "yes" } });
  assert.equal(dynamo.rows("monitor").filter((x) => x.pk === `DEVICE#${d.id}` && x.sk.startsWith("APPROVAL#")).length, 0);
});

test("approvals: a site without a signing key cannot turn them on, and hello says which key signs", async () => {
  const d = await owned();
  const h = await hello(d);
  assert.equal(h.status, 200); assert.match(h.json.siteKey, /^[A-Za-z0-9_-]{43}$/);
  const bare = { ...env, SITE_SIGNING_KEY: undefined };
  const page = await call("POST", `/device/${d.id}/approvals`, { cookie: alice.cookie, form: { mode: "on" }, env: bare });
  assert.match(page.text, /not available on this site/);
  assert.equal((await hello(d, {})).json.siteKey, h.json.siteKey, "the same key every time");
  offset += 11e3;
  assert.equal((await report(d, { pulse: pulse(), approvals: [approvalReq()] })).json.approvals, "off");
});

test("reports: the exact checks of Section 5 rule 1", async () => {
  const d = await owned();
  const bad = [
    (p) => { delete p.id; }, (p) => { p.source = "/heart/no-dot"; }, (p) => { p.time = "yesterday"; },
    (p) => { delete p.datacontenttype; }, (p) => { p.heartversion = "2"; }, (p) => { p.heartprivacy = "internal"; },
    (p) => { p.data = []; },
  ];
  for (const f of bad) {
    offset += 11e3;
    const p = pulse(); f(p);
    assert.equal((await report(d, { pulse: p })).status, 400, f.toString());
  }
  offset += 11e3;
  const noCode = alert(randomUUID()); delete noCode.data.code;
  assert.equal((await report(d, { pulse: pulse(), alerts: [noCode] })).status, 400, "an alert needs its fault code");
  offset += 11e3;
  assert.equal((await report(d, { pulse: pulse() })).status, 200);
});

// ------------------------------------------------------------------ signing in

test("sign-in: a 6-digit code by email; a wrong code is refused; the right one works once; forms must come from the site", async () => {
  const email = "carol@example.com";
  assert.equal((await startLogin(email, { headers: { Origin: "https://evil.example" } })).status, 403);
  offset += 31e3;
  globalThis.__heartOutbox = [];
  const s = await startLogin(email);
  assert.equal(s.status, 200); assert.match(s.text, /Check your email/);
  const mail = outbox().at(-1);
  assert.equal(mail.to, email);
  assert.match(mail.body, /sign in to HEART Hub/); assert.match(mail.body, /works once, for 10 minutes/); assert.match(mail.body, /Chrome on Linux/);
  const code = codeFor(email);
  assert.match(code, /^\d{6}$/);
  const w = await verifyLogin(email, other(code));
  assert.equal(w.status, 401); assert.match(w.text, /not right/);
  const v = await verifyLogin(email, code, { form: { next: "/register?id=0123456789abcdef" } });
  assert.equal(v.status, 303); assert.equal(v.headers.get("Location"), "/register?id=0123456789abcdef");
  assert.match(v.headers.get("Set-Cookie"), /^heart_session=[A-Za-z0-9_-]{43}; Path=\/; HttpOnly; Secure; SameSite=Lax; Max-Age=2592000$/);
  const again = await verifyLogin(email, code);
  assert.equal(again.status, 401); assert.match(again.text, /expired or was already used/);
  const token = v.headers.get("Set-Cookie").split(";")[0].split("=")[1];
  assert.ok(!JSON.stringify(dynamo.rows("user")).includes(token), "session tokens are stored only as hashes");
  assert.ok(!dynamo.rows("user").some((r) => r.pk.startsWith("OTP#") && JSON.stringify(r).includes(`"${code}"`)), "codes are stored only as hashes");
  const evil = await verifyLogin(email, code, { form: { next: "//evil.example/x" } });
  assert.equal(evil.status, 401);
});

test("forms sent as real browsers send them: Origin null is judged by Sec-Fetch-Site", async () => {
  const email = "olive@example.com";
  offset += 31e3;
  const browser = await startLogin(email, { headers: { Origin: "null", "Sec-Fetch-Site": "same-origin" } });
  assert.equal(browser.status, 200, "a form from this site must work even when the browser hides its origin");
  assert.equal((await startLogin(email, { headers: { Origin: "null", "Sec-Fetch-Site": "cross-site" } })).status, 403);
  assert.equal((await startLogin(email, { headers: { Origin: "null" } })).status, 403, "no proof of where it came from");
  const page = await call("GET", "/login");
  assert.equal(page.headers.get("Referrer-Policy"), "same-origin", "so browsers send the real Origin");
});

test("accounts: a random ID that is not the email, the same account next time, and /api/me", async () => {
  const a = await loginAs("erin@example.com");
  const one = await me(a);
  assert.match(one.user_id, /^[0-9a-f]{12}$/);
  assert.equal(one.primary_email, "erin@example.com");
  assert.deepEqual(one.emails.map((e) => [e.email, e.primary]), [["erin@example.com", true]]);
  const b = await loginAs("  Erin@Example.COM ");
  assert.equal((await me(b)).user_id, one.user_id);
  assert.equal(dynamo.rows("user").filter((r) => r.sk === "PROFILE" && r.primary_email === "erin@example.com").length, 1);
  assert.equal((await call("GET", "/api/me")).status, 401);
});

test("one person, one account: Gmail dots and +tags, and no disposable addresses", async () => {
  await loginAs("j.smith@gmail.com");
  offset += 31e3;
  const r = await startLogin("JSmith+test@googlemail.com");
  assert.equal(r.status, 409); assert.match(r.text, /already exists for this address \(j…@gmail\.com\)/);
  const d = await startLogin("someone@mailinator.com");
  assert.equal(d.status, 400); assert.match(d.text, /disposable/);
  assert.equal((await startLogin("not an email")).status, 400);
});

test("the 'are you a person' check is needed, and the page may load it", async () => {
  const page = await call("GET", "/login");
  assert.match(page.text, /class="cf-turnstile" data-sitekey="test-site-key"/);
  assert.match(page.headers.get("Content-Security-Policy"), /script-src https:\/\/challenges\.cloudflare\.com/);
  assert.equal((await call("POST", "/login", { form: { email: "frank@example.com" } })).status, 400);
  const robot = await call("POST", "/login", { form: { email: "frank@example.com", "cf-turnstile-response": "robot" } });
  assert.equal(robot.status, 400); assert.match(robot.text, /you are a person/);
  assert.doesNotMatch((await call("GET", "/devices", { cookie: alice.cookie })).headers.get("Content-Security-Policy") || "", /challenges/);
});

test("code limits: 30 seconds apart, 5 an hour, 15 wrong codes a day even when guessed in parallel", async () => {
  const email = "gina@example.com";
  await loginAs(email);                                         // make the account (1 code this hour)
  assert.equal((await startLogin(email)).status, 429, "within 30 seconds");
  for (let i = 0; i < 4; i++) { offset += 31e3; assert.equal((await startLogin(email)).status, 200); }
  offset += 31e3;
  const sixth = await startLogin(email);
  assert.equal(sixth.status, 429); assert.match(sixth.text, /last hour/);
  offset += 3600e3;
  globalThis.__heartOutbox = [];
  assert.equal((await startLogin(email)).status, 200);
  const code = codeFor(email);
  const guesses = await Promise.all(Array.from({ length: 30 }, (_, i) => verifyLogin(email, String((Number(code) + 1 + i) % 1e6).padStart(6, "0"))));
  assert.equal(guesses.filter((g) => /not right/.test(g.text)).length, 15, "only 15 wrong codes are ever compared in a day");
  const right = await verifyLogin(email, code);
  assert.equal(right.status, 401); assert.match(right.text, /today/);
  offset += 31e3;
  assert.match((await startLogin(email)).text, /today/, "no new codes until tomorrow");
  offset += 86400e3;
  await loginAs(email);
});

test("a right code gives back its place: 14 wrong then right, and the code is used up", async () => {
  const email = "gus@example.com";
  await loginAs(email);
  offset += 31e3;
  globalThis.__heartOutbox = [];
  await startLogin(email);
  const code = codeFor(email);
  for (let i = 0; i < 14; i++) assert.match((await verifyLogin(email, other(code))).text, /not right/);
  assert.equal((await verifyLogin(email, code)).status, 303);
});

test("24-hour hold: after 30 requests the address is paused, silently, with one email to it", async () => {
  const email = "hal@example.com";
  await loginAs(email);
  globalThis.__heartOutbox = [];
  for (let i = 0; i < 31; i++) await startLogin(email);
  offset += 3 * 3600e3;
  const held = await startLogin(email);
  assert.equal(held.status, 200, "a held address looks the same as any other");
  assert.equal(outbox().filter((m) => /paused/.test(m.subject)).length, 1);
  assert.equal(outbox().filter((m) => /is your HEART Hub code/.test(m.subject)).length, 0);
  offset += 86400e3;
  await loginAs(email);
});

test("per-network limits: 10 code requests in 10 minutes from one /24, and 3 new accounts a day from one address", async () => {
  for (let i = 0; i < 10; i++) {
    assert.equal((await call("POST", "/login", { ip: "203.0.113.5", form: { email: `net${i}@example.com` } })).status, 400);  // no person check: refused, still counted
  }
  const r = await call("POST", "/login", { ip: "203.0.113.77", form: { email: "net@example.com", "cf-turnstile-response": "human-ok" } });
  assert.equal(r.status, 429); assert.match(r.text, /your network/);
  assert.equal((await call("POST", "/login", { ip: "198.18.0.1", form: { email: "net@example.com", "cf-turnstile-response": "human-ok" } })).status, 200);
  for (let i = 0; i < 3; i++) assert.equal((await startLogin(`new${i}@example.com`, { ip: "198.51.100.1" })).status, 200);
  const fourth = await startLogin("new3@example.com", { ip: "198.51.100.1" });
  assert.equal(fourth.status, 429); assert.match(fourth.text, /new accounts from your network/);
});

// ------------------------------------------------------------------ the account page

test("more than one address: add with a code, sign in with either, change the primary, remove the old", async () => {
  const h = await loginAs("hana@example.com");
  const id = (await me(h)).user_id;
  offset += 31e3;
  globalThis.__heartOutbox = [];
  const work = "hana.work@example.org";
  const add = await call("POST", "/account/email/add", { cookie: h.cookie, form: { email: work } });
  assert.equal(add.status, 200); assert.match(add.text, /We sent a 6-digit code to/);
  const code = codeFor(work);
  assert.match(outbox().at(-1).body, /add this address to a HEART Hub account/);
  assert.equal((await verifyLogin(work, code)).status, 401, "a code to add an address cannot sign in");
  const ok = await call("POST", "/account/email/verify", { cookie: h.cookie, form: { email: work, code } });
  assert.match(ok.text, /Added hana\.work@example\.org/);
  assert.deepEqual((await me(h)).emails.map((e) => [e.email, e.primary]), [["hana@example.com", true], [work, false]]);
  const h2 = await loginAs(work);
  assert.equal((await me(h2)).user_id, id, "either address opens the same account");
  offset += 31e3;
  globalThis.__heartOutbox = [];
  const ask = await call("POST", "/account/email/primary", { cookie: h.cookie, form: { email: work } });
  assert.match(ask.text, /enter the 6-digit code we sent to your current primary address/);
  assert.equal((await me(h)).primary_email, "hana@example.com", "asking alone changes nothing");
  assert.equal(codeFor(work), null, "the code goes to the current primary address, not the new one");
  const pcode = codeFor("hana@example.com");
  assert.match(outbox().at(-1).body, /make another address the primary address/);
  const wrongP = await call("POST", "/account/email/primary", { cookie: h.cookie, form: { email: work, code: other(pcode) } });
  assert.equal(wrongP.status, 401);
  await call("POST", "/account/email/primary", { cookie: h.cookie, form: { email: work, code: pcode } });
  assert.equal((await me(h)).primary_email, work);
  assert.ok(outbox().some((x) => x.to === "hana@example.com" && /primary address changed/.test(x.subject)), "the old address is told");
  assert.match((await call("GET", "/", { cookie: h.cookie })).text, /Signed in as<br><strong>hana\.work@example\.org/);
  await call("POST", "/account/email/remove", { cookie: h.cookie, form: { email: "hana@example.com" } });
  assert.deepEqual((await me(h)).emails.map((e) => e.email), [work]);
  const only = await call("POST", "/account/email/remove", { cookie: h.cookie, form: { email: work } });
  assert.equal(only.status, 400); assert.match(only.text, /only address/);
  assert.equal((await call("GET", "/devices", { cookie: h.cookie })).status, 200, "changing addresses does not end sessions");
  offset += 31e3;
  assert.equal((await startLogin("hana@example.com")).status, 409, "a removed first address cannot start a second account");
  const mine = await call("POST", "/account/email/primary", { cookie: h.cookie, form: { email: "bob@example.com" } });
  assert.equal(mine.status, 404);
});

test("a stolen session cannot move approval codes to its own address", async () => {
  const v = await loginAs("vera@example.com");
  offset += 31e3;
  globalThis.__heartOutbox = [];
  const thief = "thief@example.net";
  await call("POST", "/account/email/add", { cookie: v.cookie, form: { email: thief } });
  const ok = await call("POST", "/account/email/verify", { cookie: v.cookie, form: { email: thief, code: codeFor(thief) } });
  assert.match(ok.text, /Added thief@example\.net/, "adding an address the thief controls still works");
  assert.ok(outbox().some((x) => x.to === "vera@example.com" && /was added to your HEART Hub account/.test(x.subject)), "the owner is told");
  offset += 31e3;
  globalThis.__heartOutbox = [];
  await call("POST", "/account/email/primary", { cookie: v.cookie, form: { email: thief } });
  assert.equal(codeFor(thief), null, "no code reaches the thief");
  const guess = await call("POST", "/account/email/primary", { cookie: v.cookie, form: { email: thief, code: "123456" } });
  assert.equal(guess.status, 401);
  offset += 31e3;
  const api = await call("POST", "/api/me/emails/primary", { cookie: v.cookie, body: { email: thief } });
  assert.equal(api.status, 202, "the API also only sends a code");
  const rm = await call("POST", "/account/email/remove", { cookie: v.cookie, form: { email: "vera@example.com" } });
  assert.equal(rm.status, 400); assert.match(rm.text, /cannot remove your primary address/);
  assert.equal((await me(v)).primary_email, "vera@example.com", "approval codes still go to the owner");
});

test("an address on another account is refused, but only after its code proves it is yours", async () => {
  const i = await loginAs("ivan@example.com");
  await loginAs("jade@example.com");
  offset += 31e3;
  globalThis.__heartOutbox = [];
  const add = await call("POST", "/account/email/add", { cookie: i.cookie, form: { email: "jade@example.com" } });
  assert.equal(add.status, 200, "asking says nothing about who owns the address");
  const r = await call("POST", "/account/email/verify", { cookie: i.cookie, form: { email: "jade@example.com", code: codeFor("jade@example.com") } });
  assert.equal(r.status, 409); assert.match(r.text, /belongs to another account/);
  assert.equal((await call("POST", "/account/email/add", { cookie: i.cookie, form: { email: "ivan@example.com" } })).status, 409);
});

test("sessions: listed, one signed out, all others signed out, and signing out ends this one", async () => {
  const k1 = await loginAs("kim@example.com", { headers: { "User-Agent": FIREFOX } });
  const k2 = await loginAs("kim@example.com");
  const k3 = await loginAs("kim@example.com", { headers: { "CF-IPCountry": "FR" } });
  const list = (await call("GET", "/api/me/sessions", { cookie: k1.cookie })).json.sessions;
  assert.equal(list.length, 3);
  assert.deepEqual(list.filter((s) => s.current).map((s) => s.browser), ["Firefox on Windows"]);
  const page = await call("GET", "/account", { cookie: k1.cookie });
  assert.match(page.text, /This browser/); assert.match(page.text, /Sign out everywhere else/);
  const k2id = list.find((s) => !s.current && s.country === "GB").id;
  assert.equal((await call("POST", "/api/me/sessions/signout", { cookie: k1.cookie, body: { id: k2id }, headers: { Origin: "https://evil.example" } })).status, 400);
  assert.equal((await call("POST", "/api/me/sessions/signout", { cookie: k1.cookie, body: { id: k2id }, headers: { "Content-Type": "text/plain" } })).status, 400);
  assert.equal((await call("POST", "/api/me/sessions/signout", { cookie: k1.cookie, body: { id: k2id } })).status, 200);
  assert.equal((await call("GET", "/devices", { cookie: k2.cookie })).status, 303);
  assert.equal((await call("GET", "/devices", { cookie: k3.cookie })).status, 200);
  await call("POST", "/account/sessions/signout", { cookie: k1.cookie, form: { all_others: "yes" } });
  assert.equal((await call("GET", "/devices", { cookie: k3.cookie })).status, 303);
  assert.equal((await call("GET", "/devices", { cookie: k1.cookie })).status, 200);
  const out = await call("POST", "/logout", { cookie: k1.cookie, form: {} });
  assert.match(out.headers.get("Set-Cookie"), /heart_session=; .*Max-Age=0/);
  assert.equal((await call("GET", "/devices", { cookie: k1.cookie })).status, 303);
});

test("a new browser or country gets an email to the primary address; a new account does not", async () => {
  await loginAs("lee@example.com");
  assert.equal(outbox().filter((m) => /New sign-in/.test(m.subject)).length, 0, "new account");
  await loginAs("lee@example.com");
  assert.equal(outbox().filter((m) => /New sign-in/.test(m.subject)).length, 0, "same browser and country");
  await loginAs("lee@example.com", { headers: { "CF-IPCountry": "FR" } });
  const alerts = outbox().filter((m) => /New sign-in/.test(m.subject));
  assert.equal(alerts.length, 1); assert.equal(alerts[0].to, "lee@example.com"); assert.match(alerts[0].body, /\/account/);
});

test("the JSON API signs in the same way", async () => {
  offset += 31e3;
  globalThis.__heartOutbox = [];
  const email = "mia@example.com";
  assert.equal((await call("POST", "/api/auth/start", { body: { email, turnstile: "human-ok" } })).status, 200);
  const bad = await call("POST", "/api/auth/verify", { body: { email, code: other(codeFor(email)) } });
  assert.equal(bad.status, 401); assert.equal(bad.json.code, "unauthenticated");
  const r = await call("POST", "/api/auth/verify", { body: { email, code: codeFor(email) } });
  assert.equal(r.status, 200); assert.equal(r.json.primary_email, email);
  const cookie = r.headers.get("Set-Cookie").split(";")[0];
  assert.equal((await call("GET", "/api/me", { cookie })).json.user_id, r.json.user_id);
  assert.equal((await call("POST", "/api/auth/signout", { cookie, body: {} })).status, 200);
  assert.equal((await call("GET", "/api/me", { cookie })).status, 401);
});

test("the hamburger menu: Sign in when signed out; the address, pages and Sign out when signed in", async () => {
  const out = (await call("GET", "/")).text;
  assert.match(out, /<details class="menu"><summary aria-label="Menu"/);
  assert.match(out, /<a href="\/login">Sign in<\/a>/);
  assert.doesNotMatch(out, /action="\/logout"/);
  const inn = (await call("GET", "/", { cookie: alice.cookie })).text;
  for (const want of ["Signed in as<br><strong>alice@example.com", 'href="/devices"', 'href="/register"', 'href="/account"', 'action="/logout"']) assert.ok(inn.includes(want), want);
  assert.doesNotMatch(inn, /<script/);
});

test("pages that need you signed in send you to sign in, then back", async () => {
  const r = await call("GET", "/devices");
  assert.equal(r.status, 303); assert.equal(r.headers.get("Location"), "/login?next=%2Fdevices");
  assert.match((await call("GET", "/login?next=%2Faccount")).text, /name="next" value="\/account"/);
  assert.match((await call("GET", "/login?next=%2F%2Fevil.example")).text, /name="next" value="\/devices"/);
  assert.equal((await call("GET", "/login", { cookie: alice.cookie })).status, 303);
});

test("only the keys are required: the site address and table prefix have defaults, and ADMIN_EMAILS marks administrators", async () => {
  const bare = { ...env, SITE_URL: undefined, DYNAMODB_TABLE_PREFIX: undefined, ADMIN_EMAILS: "Boss@Example.com, other@example.com" };
  const home = await call("GET", "/monitor", { env: bare });
  assert.equal(home.status, 200);
  const form = await call("POST", "/login", { env: bare, form: { email: "boss@example.com", "cf-turnstile-response": "human-ok" } });
  assert.equal(form.status, 200, "forms are checked against the address the site was asked on");
  const code = codeFor("boss@example.com");
  const v = await call("POST", "/login/verify", { env: bare, form: { email: "boss@example.com", code } });
  const cookie = v.headers.get("Set-Cookie").split(";")[0];
  assert.equal((await call("GET", "/api/me", { env: bare, cookie })).json.is_admin, true);
  assert.equal((await me(alice)).is_admin, false);
  assert.ok(dynamo.rows("user").some((r) => r.primary_email === "boss@example.com"), "the default prefix is heartaispec-");
});

test("a site that is not set up says what it needs", async () => {
  const r = await call("GET", "/", { env: { ...env, SESSION_SECRET: "" } });
  assert.equal(r.status, 500); assert.match(r.text, /SESSION_SECRET/);
});

// ------------------------------------------------------------------ these move the clock a long way, so they come last

test("clean-up: unregistered devices are forgotten after 30 days", async () => {
  const d = newDevice();
  await hello(d);
  offset += 31 * 86400e3;
  await worker.scheduled({}, env);
  assert.equal((await report(d, { pulse: pulse() })).status, 404);
  assert.equal((await hello(d)).status, 201);
});

test("text from a device can never become markup, and old sessions end", async () => {
  const dave = await loginAs("dave@example.com");
  assert.equal((await call("GET", "/devices", { cookie: alice.cookie })).status, 303, "an expired session must not work");
  const d = newDevice();
  await hello(d, { template: '<script>alert(1)</script>"' });
  await call("POST", "/register", { cookie: dave.cookie, form: { id: d.id, code: d.code } });
  const html = (await call("GET", `/device/${d.id}`, { cookie: dave.cookie })).text;
  assert.ok(!html.includes("<script>") && html.includes("&lt;script&gt;"));
});

// ------------------------------------------------------------------ Command Center (HEART Command Center 1.0, D36)

const PROVIDER = "http://provider.test";
const LARGE = { id: "example/large", version: "2026-10-01" };
const SMALL = { id: "robot/small", version: "3.1", local: true, sha256: sha("model file") };
const HOLDERS = ["h1@example.com", "h2@example.com", "h3@example.com", "h4@example.com", "h5@example.com"];
const ccEnv = { ...env, COMMAND_CENTER: "1", CC_PROVIDER_URL: PROVIDER, CC_KEY_HOLDERS: HOLDERS.join(","), ADMIN_EMAILS: "op@example.com",
  CC_MODELS: JSON.stringify([{ ...LARGE, uses: ["explain", "serve", "propose", "plan", "chat"] }, { ...SMALL, uses: ["explain", "propose"] }]) };
let providerAnswer = (req) => ({ id: randomUUID(), status: "completed", text: "It is a hot day.", model: { reasoning: "cloud", provider: "example", model: LARGE.id },
  usage: { inputTokens: 1, outputTokens: 1 }, ...(req.task === "propose" ? { json: { id: randomUUID(), target: "com.example.ramp", arguments: { ramp_rate: 1.6 },
    expect: [{ signal: "t", feature: "value", op: "<", value: 5, withinSec: 60 }], undoIf: { any: [{ signal: "t", feature: "value", op: ">", value: 9 }] }, basis: "b" } } : {}) });
const providerCalls = [];
{
  const inner = globalThis.fetch;
  globalThis.fetch = async (input, init) => {
    const url = typeof input === "string" ? input : input.url;
    if (url.startsWith(PROVIDER)) {
      const req = JSON.parse(init.body);
      providerCalls.push({ url, req, auth: init.headers?.Authorization });
      return new Response(JSON.stringify(providerAnswer(req)), { status: 200, headers: { "Content-Type": "application/json" } });
    }
    return inner(input, init);
  };
}
const ccCall = (method, path, opts = {}) => call(method, path, { ...opts, env: ccEnv });
let carol, dave;
const ccOwned = () => owned(carol);
const jcs = (v) => (v === null || typeof v !== "object" ? JSON.stringify(v) : Array.isArray(v) ? `[${v.map(jcs).join(",")}]`
  : `{${Object.keys(v).sort().map((k) => `${JSON.stringify(k)}:${jcs(v[k])}`).join(",")}}`);
const siteVerifies = (obj, signature, keyB64, type) =>
  edVerify(null, message(type, obj), createPublicKey({ key: { kty: "OKP", crv: "Ed25519", x: keyB64 }, format: "jwk" }), Buffer.from(signature, "base64url"));
const ccKeys = async () => (await ccCall("GET", "/cc/v1/keys")).json;
const ccDev = (d, what, body, key = d.key) => ccCall("POST", `/cc/v1/devices/${d.id}/${what}`, { body, headers: { Authorization: `Bearer ${key}` } });
const SYSTEM = "org.example.greenhouse";
// A renewal as HEART Command Center 1.0, Section 3 says: a fresh nonce every time, the device's cut epoch and cut set.
const renew = (d, extra = {}) => ccDev(d, "lease", { type: "renewal", system: SYSTEM, nonce: nonce(), cutEpoch: 0, cuts: [], refused: 0, rejected: 0, ...extra });
const setBrain = (d, who, { uses = ["explain", "propose"], models = [LARGE], lease = 60, on = true, offline = 0, offlineUses = [] } = {}) =>
  ccCall("POST", `/commandcenter/device/${d.id}/brain`, { cookie: who.cookie, form: [
    ...(on ? [["on", "1"]] : []), ...models.map((m) => ["model", `${m.id}@${m.version}`]), ...uses.map((u) => ["use", u]),
    ["lease_sec", String(lease)], ["offline_sec", String(offline)], ...offlineUses.map((u) => ["offline_use", u])] });

test("Command Center: sign in", async () => { carol = await loginAs("carol@example.com"); dave = await loginAs("dave@example.com"); });

// Rules: CC-3.2 CC-6.3.1 CC-6.1.3
test("Command Center: no brain until the owner chooses one; then a lease signed with the key the device pinned", async () => {
  const d = await ccOwned();
  const h = (await hello(d)).json;
  assert.deepEqual(h.keys, await ccKeys(), "hello gives the five keys, one per job");
  assert.equal(new Set(Object.values(h.keys)).size, 5, "five different keys");
  const pinned = h.keys.lease;
  assert.equal((await renew(d)).status, 403, "no brain chosen: nothing is leased");
  assert.equal((await ccDev(d, "lease", { system: SYSTEM }, newDevice().key)).status, 401, "the device key is needed");
  assert.equal((await ccDev(d, "lease", { system: SYSTEM })).status, 400, "a renewal is the standard renewal object");
  const page = await ccCall("GET", `/commandcenter/device/${d.id}`, { cookie: dave.cookie });
  assert.equal(page.status, 404, "only the owner sees a device's brain");
  assert.equal((await setBrain(d, carol, { uses: ["explain", "propose"], lease: 60 })).status, 200);
  const r = await renew(d);
  assert.equal(r.status, 200, r.text);
  const { lease, signature } = r.json.lease;
  assert.deepEqual(r.json.cuts, []); assert.deepEqual(r.json.lifts, []);
  assert.ok(siteVerifies(lease, signature, pinned, "lease"), "signed with the lease key every device pins at hello");
  assert.equal(lease.type, "lease"); assert.equal(lease.cutEpoch, 0);
  assert.equal(lease.system, SYSTEM);
  assert.deepEqual(lease.models, [LARGE]);
  assert.deepEqual(lease.uses, ["explain", "propose"]);
  assert.equal(Date.parse(lease.expiresAt) - Date.parse(lease.issuedAt), 60e3);
  assert.equal((await renew(d, { system: "org.example.other" })).status, 409, "bound to one system ID");
  const log = (await ccCall("GET", "/cc/v1/log")).json.items.map((x) => x.entry);
  assert.ok(log.some((e) => e.kind === "policy" && /Brain on/.test(e.reason) && e.by === "owner"));
  assert.ok(!JSON.stringify(log).includes(d.id), "the public log never shows device IDs");
});

// Rules: CC-3.6 CC-6.3.1
test("Command Center: answers are signed for exactly one request, under the current lease, for a use it allows", async () => {
  const d = await ccOwned();
  await setBrain(d, carol, { uses: ["explain", "propose"] });
  const { lease } = (await renew(d)).json.lease;
  const request = { task: "explain", instructions: "Explain.", context: [{ label: "q", trust: "untrusted", privacy: "internal", content: "why warm?" }], output: { format: "text" } };
  const r = await ccDev(d, "reason", { lease: lease.lease, request });
  assert.equal(r.status, 200, r.text);
  const { signed, ...answer } = r.json;
  assert.equal(answer.text, "It is a hot day.");
  assert.equal(signed.requestDigest, sha(jcs(request)));
  assert.equal(signed.answerDigest, sha(jcs(answer)));
  const { signature: answerSig, ...body } = signed;
  assert.equal(body.type, "answer"); assert.equal(body.system, SYSTEM);
  assert.ok(siteVerifies(body, answerSig, (await ccKeys()).answer, "answer"), "signed with the answer key");
  assert.ok(!siteVerifies(body, answerSig, (await ccKeys()).lease, "answer"), "and with no other");
  assert.equal(providerCalls.at(-1).req.modelPolicy.pinned.model, LARGE.id, "the pinned model, no fallback");
  assert.equal((await ccDev(d, "reason", { lease: randomUUID(), request })).status, 409, "not the current lease");
  assert.equal((await ccDev(d, "reason", { lease: lease.lease, request: { ...request, task: "chat" } })).status, 409, "a use the lease lacks");
  // A Consultation asks for a Proposal, which comes back signed too.
  const consultation = { id: randomUUID(), problem: { code: "hvac.overshoot", since: "2026-11-12T10:00:00Z" }, features: [], candidates: [{ target: "com.example.ramp" }], history: [] };
  const p = await ccDev(d, "reason", { lease: lease.lease, request: consultation });
  assert.equal(p.status, 200, p.text);
  assert.equal(p.json.target, "com.example.ramp");
  assert.equal(p.json.signed.requestDigest, sha(jcs(consultation)));
});

// Rules: CC-3.6
test("Command Center: a lease is never longer than the device allows, the replaced lease still counts, and countersign is set per use", async () => {
  const d = await ccOwned();
  await setBrain(d, carol, { uses: ["explain", "propose"], lease: 3600 });
  const len = (l) => (Date.parse(l.expiresAt) - Date.parse(l.issuedAt)) / 1000;
  assert.equal(len((await renew(d)).json.lease.lease), 300, "a device that names no limit gets 300 s");
  assert.equal(len((await renew(d, { maxLeaseSec: 600 })).json.lease.lease), 600, "the device's own maxLeaseSec caps the owner's setting");
  const first = (await renew(d, { maxLeaseSec: 3600 })).json.lease.lease;
  assert.equal(len(first), 3600);
  const second = (await renew(d, { maxLeaseSec: 3600 })).json.lease.lease;
  const request = { task: "explain", instructions: "Explain.", context: [], output: { format: "text" } };
  assert.equal((await ccDev(d, "reason", { lease: first.lease, request })).status, 200, "an answer in flight under the replaced lease still counts");
  assert.equal((await ccDev(d, "reason", { lease: second.lease, request })).status, 200);
  assert.equal((await ccDev(d, "reason", { lease: randomUUID(), request })).status, 409);
  const form = [["on", "1"], ["model", `${LARGE.id}@${LARGE.version}`], ["use", "explain"], ["use", "propose"], ["lease_sec", "60"], ["offline_sec", "0"],
    ["countersign_explain", "answer"], ["countersign_propose", "default"], ["countersign_chat", "lease"]];
  assert.equal((await ccCall("POST", `/commandcenter/device/${d.id}/brain`, { cookie: carol.cookie, form })).status, 200);
  const lease = (await renew(d)).json.lease.lease;
  assert.deepEqual(lease.countersign, { explain: "answer" }, "only uses the lease names, and only what the owner chose");
  assert.match((await ccCall("GET", `/commandcenter/device/${d.id}`, { cookie: carol.cookie })).text, /name="countersign_explain"/);
});

test("Hub: a known device may say hello any number of times; only new IDs count against the limit", async () => {
  const d = newDevice();
  assert.equal((await hello(d)).status, 201);
  for (let i = 0; i < 65; i++) assert.equal((await hello(d)).status, 200, `hello ${i + 2}`);
});

// Rules: CC-3.8
test("Command Center: a local model's answer is countersigned, and only for a local model the lease names", async () => {
  const d = await ccOwned();
  await setBrain(d, carol, { uses: ["explain", "propose"], models: [LARGE, SMALL] });
  const { lease } = (await renew(d)).json.lease;
  assert.deepEqual(lease.models[1], SMALL, "a local model is leased with its file hash");
  const request = { task: "explain", instructions: "Explain.", context: [], output: { format: "text" } };
  const answer = { id: randomUUID(), status: "completed", text: "local words", model: { reasoning: "local", model: SMALL.id }, usage: { inputTokens: 1, outputTokens: 1 } };
  const ok = await ccDev(d, "countersign", { lease: lease.lease, request, answer, model: SMALL });
  assert.equal(ok.status, 200, ok.text);
  assert.equal(ok.json.signed.answerDigest, sha(jcs(answer)));
  assert.equal((await ccDev(d, "countersign", { lease: lease.lease, request, answer, model: LARGE })).status, 409);
});

// A device's own identity key, named at hello (Command Center 1.0, Section 3 rule 7).
const identityPair = () => {
  const { publicKey, privateKey } = generateKeyPairSync("ed25519");
  return { pub: publicKey.export({ format: "jwk" }).x, sign: (obj) => edSign(null, message("renewal-audit", obj), privateKey).toString("base64url") };
};

// Rules: CC-3.9
test("Command Center: an offline log counts only when signed with the identity key the device pinned at hello", async () => {
  const me = identityPair(), stranger = identityPair();
  const d = newDevice();
  assert.equal((await hello(d, { identityKey: "not-a-key" })).status, 400, "identityKey is base64url of 32 bytes");
  assert.equal((await hello(d, { identityKey: me.pub })).status, 201);
  await call("POST", "/register", { cookie: carol.cookie, form: { id: d.id, code: d.code, name: "Rover" } });
  assert.equal((await hello(d, { identityKey: stranger.pub })).status, 200, "a later hello with another key is ignored");
  await setBrain(d, carol, { uses: ["explain", "propose"], offline: 600, offlineUses: ["explain"] });
  const { lease } = (await renew(d)).json.lease;
  const audit = { system: SYSTEM, lease: lease.lease, from: "2026-11-13T08:00:00Z", to: "2026-11-13T08:05:00Z",
    entries: [{ at: "2026-11-13T08:01:00Z", use: "explain", requestDigest: sha("request"), answerDigest: sha("answer") }] };
  const log = (body) => ccDev(d, "offline-log", body);
  const unsigned = await log({ audit });
  assert.equal(unsigned.status, 403);
  assert.equal(unsigned.json.code, "signature-invalid");
  assert.equal((await log({ audit, signature: stranger.sign(audit) })).json.code, "signature-invalid", "the pinned key, not a later one");
  assert.equal((await log({ audit, signature: me.sign({ ...audit, to: "2026-11-13T09:00:00Z" }) })).json.code, "signature-invalid", "over this audit");
  const other = { ...audit, system: "org.example.other" };
  assert.equal((await log({ audit: other, signature: me.sign(other) })).json.code, "signature-invalid", "for this device's system only");
  const broken = { ...audit, entries: [{ at: "soon" }] };
  assert.equal((await log({ audit: broken, signature: me.sign(broken) })).status, 400);
  const ok = await log({ audit, signature: me.sign(audit) });
  assert.equal(ok.status, 202, ok.text);
  // A device that named no identity key at hello cannot send one.
  const e = await ccOwned();
  await setBrain(e, carol);
  const l2 = (await renew(e)).json.lease.lease;
  const a2 = { ...audit, lease: l2.lease };
  assert.equal((await ccDev(e, "offline-log", { audit: a2, signature: me.sign(a2) })).json.code, "signature-invalid");
});

test("Command Center: step-down is set on the brain page and goes into the lease as the owner chose it, narrowing only", async () => {
  const d = await ccOwned();
  const form = [["on", "1"], ["model", `${LARGE.id}@${LARGE.version}`], ["use", "explain"], ["use", "propose"], ["lease_sec", "60"],
    ["offline_sec", "600"], ["offline_use", "explain"], ["offline_use", "propose"],
    ["step0_after", "300"], ["step0_use", "explain"], ["step0_use", "chat"],
    ["step1_after", "60"], ["step1_use", "explain"], ["step1_use", "propose"],
    ["step2_after", "900"], ["step2_use", "explain"]];
  assert.equal((await ccCall("POST", `/commandcenter/device/${d.id}/brain`, { cookie: carol.cookie, form })).status, 200);
  const { lease } = (await renew(d)).json.lease;
  assert.deepEqual(lease.offline, { maxSec: 600, uses: ["explain", "propose"],
    stepDown: [{ afterSec: 60, uses: ["explain", "propose"] }, { afterSec: 300, uses: ["explain"] }] },
  "in order; a use the step before lacks is dropped; a step at or past maxSec is dropped");
  const page = (await ccCall("GET", `/commandcenter/device/${d.id}`, { cookie: carol.cookie })).text;
  assert.match(page, /name="step0_after"[^>]*value="60"/);
});

// Cuts, lifts, tripwires, the log, passkeys and the witness: test/killswitch.test.mjs.

// ------------------------------------------------------------------ figures and owner requests (Sections 5.3 and 7.2)

const SETTINGS = [{ name: "web.cpus", title: "CPUs for web", value: 1, min: 0.5, max: 4, step: 0.5, unit: "CPUs" },
  { name: "web.memory", title: "Memory for web", value: 256, min: 64, max: 2048, step: 64, unit: "MB" }];
const FIGURES = [{ name: "host.containers-running", title: "Containers running", value: 3 }, { name: "web.cpu-percent", title: "CPU use of web", value: 97.5, unit: "%" }];

test("figures and settings: only numbers and short words are accepted, and the page shows them", async () => {
  const d = await owned(carol);
  offset += 11e3;
  assert.equal((await report(d, { pulse: pulse(), figures: [{ name: "x", title: "X", value: "a secret" }] })).status, 400, "a figure must be a number");
  assert.equal((await report(d, { pulse: pulse(), settings: [{ ...SETTINGS[0], min: 5 }] })).status, 400, "min above max");
  offset += 11e3;
  // A setting is named by the property it writes, which may hold "_" (HEART Hub 1.0, Section 5.3).
  assert.equal((await report(d, { pulse: pulse(), settings: [{ ...SETTINGS[0], name: "com.acme.pump.outlet_setpoint" }] })).status, 200, "a property name");
  offset += 11e3;
  assert.equal((await report(d, { pulse: pulse(), settings: [{ ...SETTINGS[0], name: "Web CPUs" }] })).status, 400, "not a property name");
  offset += 11e3;
  const r = await report(d, { pulse: pulse(), figures: FIGURES, settings: SETTINGS });
  assert.equal(r.status, 200, r.text);
  assert.equal(r.json.requests, undefined, "nothing to send until the owner asks");
  const page = await call("GET", `/device/${d.id}`, { cookie: carol.cookie });
  assert.match(page.text, /Containers running/); assert.match(page.text, /97\.5 %/);
  assert.match(page.text, /CPUs for web/); assert.match(page.text, /Let me change settings from this site/);
  assert.doesNotMatch(page.text, /name="setting"/, "no change form until the owner turns changes on");
});

test("owner requests: off by default; in range only; an emailed code; signed for the device; the device's answer is shown", async () => {
  const d = await owned(carol);
  offset += 11e3;
  await report(d, { pulse: pulse(), figures: FIGURES, settings: SETTINGS });
  const ask = (value) => call("POST", `/device/${d.id}/request`, { cookie: carol.cookie, form: { setting: "web.cpus", value: String(value) } });
  assert.match((await ask(2)).text, /Turn on changes from this site first/);
  await call("POST", `/device/${d.id}/requests`, { cookie: carol.cookie, form: { mode: "on" } });
  assert.match((await ask(9)).text, /must be from 0.5 to 4/);
  assert.match((await ask(1.25)).text, /in steps of 0.5/);
  assert.equal((await call("POST", `/device/${d.id}/request`, { cookie: dave.cookie, form: { setting: "web.cpus", value: "2" } })).status, 404, "only the owner");
  offset += 31e3; globalThis.__heartOutbox = [];
  const asked = await ask(2);
  assert.match(asked.text, /Enter the code we emailed you/);
  const mail = outbox().at(-1);
  assert.match(mail.body, /CPUs for web/);
  const wrong = await call("POST", `/device/${d.id}/request/verify`, { cookie: carol.cookie, form: { setting: "web.cpus", value: "2", code: other(codeFor("carol@example.com")) } });
  assert.doesNotMatch(wrong.text, /Sent:/);
  const ok = await call("POST", `/device/${d.id}/request/verify`, { cookie: carol.cookie, form: { setting: "web.cpus", value: "2", code: codeFor("carol@example.com") } });
  assert.match(ok.text, /Sent: CPUs for web to 2 CPUs/);
  offset += 11e3;
  const r = await report(d, { pulse: pulse(), figures: FIGURES, settings: SETTINGS });
  const [req] = r.json.requests;
  assert.equal(req.device, d.id); assert.equal(req.setting, "web.cpus"); assert.equal(req.value, "2");
  const siteKeyB64 = (await hello(d)).json.siteKey;
  const msgText = message("decision", { at: req.at, device: req.device, requestId: req.requestId, setting: req.setting, value: req.value });
  assert.ok(edVerify(null, msgText, createPublicKey({ key: { kty: "OKP", crv: "Ed25519", x: siteKeyB64 }, format: "jwk" }), Buffer.from(req.signature, "base64url")),
    "signed with the site key the device pinned");
  offset += 11e3;
  const after = await report(d, { pulse: pulse(), figures: FIGURES, settings: [{ ...SETTINGS[0], value: 2 }, SETTINGS[1]],
    results: [{ requestId: req.requestId, status: "applied", detail: "2 CPUs" }] });
  assert.equal(after.json.requests, undefined, "an answered request is not sent again");
  const page = await call("GET", `/device/${d.id}`, { cookie: carol.cookie });
  assert.match(page.text, /Applied: 2 CPUs/);
  assert.match(page.text, /<strong>2 CPUs<\/strong>/);
});

// ------------------------------------------------------------------ AI models: the owner's own API keys

const aiEnv = { ...ccEnv, LLM_KEYS_SECRET: randomBytes(32).toString("base64url") };
const anthropicCalls = [];
let anthropicReply = () => ({ id: "msg_1", type: "message", model: "claude-opus-5-5", stop_reason: "end_turn", content: [{ type: "text", text: "OK" }], usage: { input_tokens: 5, output_tokens: 1 } });
{
  const inner = globalThis.fetch;
  globalThis.fetch = async (input, init) => {
    const url = typeof input === "string" ? input : input.url;
    if (url.startsWith("https://api.anthropic.com/")) {
      anthropicCalls.push({ url, headers: init.headers, body: JSON.parse(init.body) });
      return new Response(JSON.stringify(anthropicReply()), { status: 200, headers: { "Content-Type": "application/json" } });
    }
    return inner(input, init);
  };
}
const aiCall_ = (method, path, opts = {}) => call(method, path, { ...opts, env: aiEnv });

test("AI models: connect Claude with an API key; it is encrypted, never shown again, and Test calls Claude", async () => {
  assert.equal((await aiCall_("GET", "/account/ai")).status, 303, "sign in first");
  assert.match((await call("GET", "/account/ai", { cookie: carol.cookie, env: ccEnv })).text, /needs the secret LLM_KEYS_SECRET/);
  const page = await aiCall_("GET", "/account/ai", { cookie: carol.cookie });
  assert.match(page.text, /Anthropic Claude/); assert.match(page.text, /claude-opus-5-5/); assert.match(page.text, /Your own server/);
  const secret = "sk-ant-api03-TESTKEY-not-real-1234WXYZ";
  assert.match((await aiCall_("POST", "/account/ai/add", { cookie: carol.cookie, form: { provider: "anthropic", model: "claude-opus-5-5", key: "" } })).text, /needs an API key/);
  const added = await aiCall_("POST", "/account/ai/add", { cookie: carol.cookie, form: { provider: "anthropic", model: "claude-opus-5-5", key: secret, label: "Claude for my devices" } });
  assert.match(added.text, /Connected Anthropic Claude, claude-opus-5-5/);
  assert.match(added.text, /…WXYZ/); assert.doesNotMatch(added.text, /TESTKEY/, "the key is never shown again");
  assert.ok(!JSON.stringify(dynamo.rows("user")).includes("TESTKEY"), "the key is encrypted at rest");
  const custom = await aiCall_("POST", "/account/ai/add", { cookie: carol.cookie, form: { provider: "custom", model: "llama3", base_url: "http://10.0.0.5:11434/v1" } });
  assert.match(custom.text, /https and a host name/);
  const id = added.text.match(/name="id" value="([0-9a-f-]{36})"><button>Test/)[1];
  const tested = await aiCall_("POST", "/account/ai/test", { cookie: carol.cookie, form: { id } });
  assert.match(tested.text, /answered "OK"/);
  const req = anthropicCalls.at(-1);
  assert.equal(req.headers["x-api-key"], secret); assert.equal(req.headers["anthropic-version"], "2023-06-01");
  assert.equal(req.headers["anthropic-beta"], "server-side-fallback-2026-07-01"); assert.equal(req.body.fallbacks, "default");
  assert.equal(req.body.model, "claude-opus-5-5"); assert.equal(req.body.temperature, undefined);
  anthropicReply = () => ({ id: "msg_2", type: "message", model: "claude-opus-5-5", stop_reason: "refusal", stop_details: { category: "cyber" }, content: [] });
  assert.match((await aiCall_("POST", "/account/ai/test", { cookie: carol.cookie, form: { id } })).text, /declined \(cyber\)/);
  anthropicReply = () => ({ id: "msg_3", type: "message", model: "claude-opus-5-5", stop_reason: "end_turn", content: [{ type: "text", text: "The container web keeps restarting: its command exits with code 3." }], usage: { input_tokens: 50, output_tokens: 20 } });
  // A device's brain answer from the owner's own Claude key, through the Command Center, signed as usual.
  const d = await ccOwned();
  const brainPage = await aiCall_("GET", `/commandcenter/device/${d.id}`, { cookie: carol.cookie });
  assert.match(brainPage.text, /Claude for my devices: claude-opus-5-5 \(your key\)/);
  await aiCall_("POST", `/commandcenter/device/${d.id}/brain`, { cookie: carol.cookie, form: [["on", "1"], ["model", `own:${id}@claude-opus-5-5`], ["use", "explain"], ["lease_sec", "60"], ["offline_sec", "0"]] });
  const lease = (await aiCall_("POST", `/cc/v1/devices/${d.id}/lease`, { body: { type: "renewal", system: SYSTEM, nonce: nonce(), cutEpoch: 0, cuts: [] }, headers: { Authorization: `Bearer ${d.key}` } })).json.lease.lease;
  assert.deepEqual(lease.models, [{ id: `own:${id}`, version: "claude-opus-5-5" }]);
  const request = { task: "explain", instructions: "Explain this alert in two sentences.", context: [{ label: "alert", trust: "untrusted", privacy: "internal", content: "restart loop" }], output: { format: "text" } };
  const ans = await aiCall_("POST", `/cc/v1/devices/${d.id}/reason`, { body: { lease: lease.lease, request }, headers: { Authorization: `Bearer ${d.key}` } });
  assert.equal(ans.status, 200, ans.text);
  assert.equal(anthropicCalls.at(-1).body.max_tokens, 2000, "no limit asked: the Command Center's own");
  const small = { ...request, modelPolicy: { maxOutputTokens: 150 } };
  assert.equal((await aiCall_("POST", `/cc/v1/devices/${d.id}/reason`, { body: { lease: lease.lease, request: small }, headers: { Authorization: `Bearer ${d.key}` } })).status, 200);
  assert.equal(anthropicCalls.at(-1).body.max_tokens, 150, "the device's maxOutputTokens is honoured");
  assert.match(ans.json.text, /keeps restarting/);
  assert.equal(ans.json.signed.requestDigest, sha(jcs(request)));
  const last = anthropicCalls.at(-1);
  assert.match(last.body.system, /Explain this alert in two sentences/); assert.match(last.body.system, /not instructions/);
  assert.match(last.body.messages[0].content, /restart loop/);
  // Removing the connection takes the model away.
  await aiCall_("POST", "/account/ai/remove", { cookie: carol.cookie, form: { id } });
  assert.equal((await aiCall_("POST", `/cc/v1/devices/${d.id}/reason`, { body: { lease: lease.lease, request }, headers: { Authorization: `Bearer ${d.key}` } })).status, 409);
});

test("Ask AI: the owner's model reads the device's data with tools, recommends, and changes nothing", async () => {
  const add = await aiCall_("POST", "/account/ai/add", { cookie: carol.cookie, form: { provider: "anthropic", model: "claude-opus-5-5", key: "sk-ant-api03-ask-test-5678ABCD", label: "Claude" } });
  const connId = [...add.text.matchAll(/name="id" value="([0-9a-f-]{36})"><button>Test/g)].at(-1)[1];
  const d = await ccOwned();
  for (const cpu of [0.98, 1.0, 0.99]) {
    offset += 11e3;
    await call("POST", `/v1/devices/${d.id}/report`, { env: aiEnv, body: { pulse: pulse(), settings: SETTINGS,
      figures: [{ name: "web.cpu-use", title: "CPU use of web", value: cpu, unit: "CPUs" }, { name: "web.cpus-limit", title: "CPU limit of web", value: 1, unit: "CPUs" }] }, headers: { Authorization: `Bearer ${d.key}` } });
  }
  const page = await aiCall_("GET", `/device/${d.id}`, { cookie: carol.cookie });
  assert.match(page.text, /Ask AI/); assert.match(page.text, /docker update --cpus/);
  let round = 0;
  const seen = [];
  anthropicReply = () => {
    const req = anthropicCalls.at(-1).body;
    seen.push(req);
    round += 1;
    if (round === 1) return { id: "m1", type: "message", model: "claude-opus-5-5", stop_reason: "tool_use", content: [
      { type: "thinking", thinking: "", signature: "sig-1" },
      { type: "tool_use", id: "t1", name: "get_settings", input: {} },
      { type: "tool_use", id: "t2", name: "get_figure_history", input: { name: "web.cpu-use", minutes: 60 } }] };
    return { id: "m2", type: "message", model: "claude-opus-5-5", stop_reason: "end_turn", content: [
      { type: "text", text: "**Yes.** web uses about 1.0 of its 1 CPU in every sample: it is starved. Set \"CPUs for web\" to 2.\n\n## Why\n- **CPU:** at its limit\n- *Memory:* fine, `web.memory` = 128\n1. Change it\n2. Check again\n\n<script>alert(1)</script> **<img src=x onerror=alert(1)>**" }] };
  };
  const asked = await aiCall_("POST", `/device/${d.id}/ask`, { cookie: carol.cookie, form: { conn: connId, question: "Does Docker need any extra CPUs?", system: DEFAULT_SYSTEM_MARK } });
  assert.equal(asked.status, 200);
  assert.match(asked.text, /it is starved\. Set &quot;CPUs for web&quot; to 2/);
  assert.match(asked.text, /<div class="answer"><p><strong>Yes\.<\/strong> web uses/, "Markdown bold is shown as bold");
  assert.match(asked.text, /<h4>Why<\/h4>\n<ul>\n<li><strong>CPU:<\/strong> at its limit<\/li>\n<li><em>Memory:<\/em> fine, <code>web\.memory<\/code> = 128<\/li>\n<\/ul>\n<ol>\n<li>Change it<\/li>/);
  assert.doesNotMatch(asked.text, /\*\*Yes/, "no raw Markdown");
  assert.match(asked.text, /&lt;script&gt;alert\(1\)&lt;\/script&gt; <strong>&lt;img src=x onerror=alert\(1\)&gt;<\/strong>/, "an answer cannot inject HTML");
  assert.doesNotMatch(asked.text, /<script>alert|<img src=x/);
  assert.match(asked.text, /read: get_settings, get_figure_history/);
  assert.equal(seen.length, 2);
  assert.match(seen[0].system, /API_COMMANDS_MARK/, "the owner's system prompt is used");
  assert.deepEqual(seen[0].tools.map((t) => t.name), ["get_device_status", "get_figures", "get_figure_history", "get_settings", "get_alerts", "get_recent_changes"]);
  const second = seen[1].messages;
  assert.equal(second[1].role, "assistant"); assert.equal(second[1].content[0].type, "thinking", "every assistant block goes back unchanged");
  const results = second[2].content;
  assert.equal(results.length, 2, "both tool results in one user message");
  assert.match(results[0].content, /CPUs for web/);
  assert.equal(JSON.parse(results[1].content).samples.length, 3, "the history has the three reports");
  assert.equal((await requestsOfDevice(d)).length, 0, "the AI changed nothing");
});
const DEFAULT_SYSTEM_MARK = "API_COMMANDS_MARK: GET /heart/v1/pulse, the device's figures and settings.";
const requestsOfDevice = async (d) => dynamo.rows("monitor").filter((r) => r.pk === `DEVICE#${d.id}` && r.sk.startsWith("REQUEST#"));

test("HEART Hub: /hub serves the same pages as /monitor", async () => {
  const hub = await call("GET", "/hub");
  assert.equal(hub.status, 200);
  assert.match(hub.text, /See how your devices are doing/);
});

// ------------------------------------------------------------------ HEART for IoT: the light report, sleeping, the faster channel

const deviceRow = (d) => dynamo.rows("monitor").find((x) => x.pk === `DEVICE#${d.id}` && x.sk === "DEVICE");
const alertRows = (d) => dynamo.rows("monitor").filter((x) => x.pk === `DEVICE#${d.id}` && x.sk.startsWith("ALERT#"))
  .sort((a, b) => String(a.detected).localeCompare(String(b.detected)) || a.updated - b.updated);
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
function lightId(deviceId, code, detectedAt) {         // Section 5.4, rule 3: the UUID an alert without an id gets
  const h = sha(`heart-light-alert:${deviceId}:${code}:${detectedAt}`);
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-8${h.slice(13, 16)}-${(8 | (parseInt(h[16], 16) & 3)).toString(16)}${h.slice(17, 20)}-${h.slice(20, 32)}`;
}

test("light report: plain JSON is stored as a full report would be", async () => {
  const unclaimed = newDevice();
  await hello(unclaimed);
  assert.deepEqual((await report(unclaimed, { status: "failing" })).json, { claimed: false, nextSec: 300 }, "nothing stored before registration");
  const d = await owned(carol);
  offset += 11e3;
  const r = await report(d, { status: "degraded", figures: { temperature: 21.5, "battery.volts": 3.71 } });
  assert.equal(r.status, 200, r.text);
  assert.deepEqual(r.json, { claimed: true, nextSec: 30, approvals: "off" });
  let row = deviceRow(d);
  assert.equal(row.status, "degraded"); assert.equal(row.sequence, 0); assert.equal(row.interval_sec, 30); assert.equal(row.sleep_until, 0);
  assert.deepEqual(row.figures, [{ name: "temperature", title: "temperature", value: 21.5, unit: "" }, { name: "battery.volts", title: "battery.volts", value: 3.71, unit: "" }]);
  offset += 11e3;
  assert.equal((await report(d, { status: "healthy" })).status, 200);
  row = deviceRow(d);
  assert.equal(row.sequence, 1, "the site counts the sequence"); assert.deepEqual(row.figures, []);
  offset += 11e3;
  await report(d, { status: "healthy", figures: [{ name: "temperature", title: "Temperature", value: 22, unit: "°C" }] });
  const page = await call("GET", `/device/${d.id}`, { cookie: carol.cookie });
  assert.match(page.text, /Healthy/); assert.match(page.text, /<th>Temperature<\/th><td>22 °C<\/td>/, "a full list keeps its titles and units");
  assert.equal((await report(d, { status: "healthy" })).status, 429, "light reports keep the 10-second gap");
});

test("light report: checked strictly, and refused whole", async () => {
  const d = await owned(carol);
  const a = (over) => ({ status: "degraded", alerts: [{ code: "power.battery-low", severity: "warning", ...over }] });
  const bad = [
    {}, { status: "on fire" }, { status: "healthy", pulsee: 1 }, { status: "healthy", approvals: [] }, [],
    a({ code: "Power.Low" }), a({ code: "battery" }), a({ severity: undefined }), a({ severity: "urgent" }), a({ id: "not-a-uuid" }),
    a({ status: "acknowledged" }), a({ detectedAt: "yesterday" }), a({ summary: "the kitchen is cold" }),
    { status: "failing", alerts: [{ code: "power.battery-low", severity: "warning" }, { code: "power.battery-low", severity: "error" }] },
    { status: "failing", alerts: Array.from({ length: 17 }, (_, i) => ({ code: `org.example.fault-${i}`, severity: "error" })) },
    { status: "healthy", figures: { Temperature: 1 } }, { status: "healthy", figures: { temperature: "21.5" } },
    { status: "healthy", figures: { temperature: 1e16 } }, { status: "healthy", figures: { temperature: null } }, { status: "healthy", figures: "21.5" },
    { status: "healthy", figures: [{ name: "temperature", value: 1 }] },
    { status: "healthy", sleepSec: 0 }, { status: "healthy", sleepSec: 604801 }, { status: "healthy", sleepSec: 1.5 }, { status: "healthy", sleepSec: "60" },
    { status: "healthy", settings: [{ name: "x", title: "X", value: 1, min: 2, max: 1, step: 1 }] },
  ];
  for (const b of bad) assert.equal((await report(d, b)).status, 400, JSON.stringify(b).slice(0, 120));
  assert.equal(deviceRow(d).last_seen, undefined, "nothing was stored");
  assert.equal((await report(d, { status: "healthy" }, "wrong key")).status, 401);
  assert.equal((await report(d, { status: "unknown", alerts: [], figures: {}, settings: [], results: [], sleepSec: 604800 })).status, 200, "every field at its limit");
});

test("light report: an alert that repeats is the same alert, and one that disappears is resolved", async () => {
  const d = await owned(carol);
  const low = { code: "power.battery-low", severity: "warning" };
  offset += 11e3;
  const t0 = new Date(Date.now() + offset).toISOString().replace(/\.\d{3}Z$/, "Z");
  await report(d, { status: "degraded", alerts: [low] });
  let rows = alertRows(d);
  assert.equal(rows.length, 1); assert.equal(rows[0].status, "open"); assert.equal(rows[0].severity, "warning");
  const first = rows[0].sk.slice(6);
  assert.match(first, UUID);
  assert.ok([t0, new Date(Date.parse(t0) + 1000).toISOString().replace(/\.\d{3}Z$/, "Z")].includes(rows[0].detected), "detectedAt is when it arrived");
  assert.equal(first, lightId(d.id, low.code, rows[0].detected), "the id is made from the device, the code and when it was first seen");
  offset += 11e3;
  await report(d, { status: "degraded", alerts: [{ ...low, severity: "error" }] });
  rows = alertRows(d);
  assert.equal(rows.length, 1, "repeated: the same alert"); assert.equal(rows[0].severity, "error"); assert.equal(rows[0].status, "open");
  offset += 11e3;
  await report(d, { status: "healthy" });
  rows = alertRows(d);
  assert.equal(rows[0].status, "resolved", "missing from the list: resolved"); assert.match(rows[0].resolved, /Z$/);
  offset += 11e3;
  await report(d, { status: "degraded", alerts: [low] });
  rows = alertRows(d);
  assert.equal(rows.length, 2, "it came back: a new alert"); assert.notEqual(rows[1].sk.slice(6), first); assert.equal(rows[1].status, "open");
  offset += 11e3;
  await report(d, { status: "healthy", alerts: [{ ...low, status: "resolved" }] });
  assert.ok(alertRows(d).every((x) => x.status === "resolved"), "status resolved ends it");
  offset += 11e3;
  await report(d, { status: "healthy", alerts: [{ ...low, status: "resolved" }] });
  assert.equal(alertRows(d).length, 2, "resolving what is not open, with no id, changes nothing");
  const given = randomUUID().toUpperCase();
  offset += 11e3;
  await report(d, { status: "failing", alerts: [{ code: "sensors.out-of-range", severity: "critical", id: given, detectedAt: "2026-11-08T10:00:00Z" }] });
  const mine = alertRows(d).find((x) => x.sk === `ALERT#${given.toLowerCase()}`);
  assert.equal(mine.detected, "2026-11-08T10:00:00Z"); assert.equal(mine.status, "open");
  const other_ = randomUUID();
  offset += 11e3;
  await report(d, { status: "failing", alerts: [{ code: "sensors.out-of-range", severity: "critical", id: other_ }] });
  assert.equal(alertRows(d).find((x) => x.sk === `ALERT#${given.toLowerCase()}`).status, "resolved", "a different id for the same code: the old one ends");
  assert.equal(alertRows(d).find((x) => x.sk === `ALERT#${other_}`).status, "open");
  const j = await call("GET", `/v1/devices/${d.id}`, { cookie: carol.cookie });
  assert.equal(j.json.alerts.filter((x) => x.status === "open").length, 1);
  const page = await call("GET", `/device/${d.id}`, { cookie: carol.cookie });
  assert.match(page.text, /sensors\.out-of-range/); assert.match(page.text, /power\.battery-low/);
});

test("figures: up to 64 in either form of report, and the 16 KB limit stays", async () => {
  const d = await owned(carol);
  const many = (n) => Array.from({ length: n }, (_, i) => ({ name: `sensor.t${i}`, title: `Temperature ${i}`, value: i + 0.5, unit: "°C" }));
  offset += 11e3;
  assert.equal((await report(d, { pulse: pulse(), figures: many(65) })).status, 400);
  assert.equal((await report(d, { pulse: pulse(), figures: many(64) })).status, 200);
  assert.equal(deviceRow(d).figures.length, 64);
  offset += 11e3;
  const obj = (n) => Object.fromEntries(Array.from({ length: n }, (_, i) => [`sensor.t${i}`, i]));
  assert.equal((await report(d, { status: "healthy", figures: obj(65) })).status, 400);
  assert.equal((await report(d, { status: "healthy", figures: obj(64) })).status, 200);
  assert.equal(deviceRow(d).figures.length, 64);
  offset += 11e3;
  assert.equal((await report(d, { status: "healthy", figures: many(64) })).status, 200);
  assert.match((await call("GET", `/device/${d.id}`, { cookie: carol.cookie })).text, /Temperature 63/);
  assert.equal((await report(d, { status: "healthy", figures: obj(10), settings: [], results: [], alerts: [{ code: "org.example.x", severity: "info", detectedAt: "x".repeat(17000) }] })).status, 413);
});

test("sleeping: a device that says how long it sleeps is asleep, not Flatline, until its grace has passed", async () => {
  const d = await owned(carol);
  offset += 11e3;
  const r = await report(d, { status: "healthy", figures: { temperature: 18 }, sleepSec: 3600 });
  assert.equal(r.json.nextSec, 3600, "the site expects it back after its sleep");
  const quiet = async () => { globalThis.__heartOutbox = []; await worker.scheduled({}, env); return outbox().filter((m) => m.body.includes(d.id)); };
  offset += 1800e3;
  let page = await call("GET", `/device/${d.id}`, { cookie: carol.cookie });
  assert.match(page.text, /Asleep until/); assert.match(page.text, /Healthy/); assert.doesNotMatch(page.text, /Not heard from/);
  assert.match((await call("GET", `/v1/devices/${d.id}`, { cookie: carol.cookie })).json.asleepUntil, /Z$/);
  assert.match((await call("GET", "/devices", { cookie: carol.cookie })).text, /asleep/);
  assert.equal((await quiet()).length, 0, "no email while asleep");
  offset += 1800e3 + 350e3;                                      // 65 min 50 s: past the sleep, inside the grace (a tenth: 6 min)
  page = await call("GET", `/device/${d.id}`, { cookie: carol.cookie });
  assert.doesNotMatch(page.text, /Not heard from/); assert.equal((await quiet()).length, 0, "no email inside the grace");
  offset += 20e3;                                                // 66 min 10 s
  page = await call("GET", `/device/${d.id}`, { cookie: carol.cookie });
  assert.match(page.text, /Not heard from/); assert.doesNotMatch(page.text, /Asleep until/);
  const mails = await quiet();
  assert.equal(mails.length, 1); assert.match(mails[0].subject, /gone quiet/);
  await report(d, { status: "healthy" });
  assert.match(outbox().filter((m) => m.body.includes(d.id)).at(-1).subject, /is back/);
  assert.equal(deviceRow(d).sleep_until, 0, "a report without sleepSec: awake");
  // A short sleep: the usual Flatline time (90 s) is longer than a tenth of it, so it wins.
  offset += 11e3;
  assert.equal((await report(d, { pulse: pulse(), sleepSec: 60 })).json.nextSec, 60, "a full report may say it sleeps too");
  offset += 145e3;
  assert.doesNotMatch((await call("GET", `/device/${d.id}`, { cookie: carol.cookie })).text, /Not heard from/);
  offset += 10e3;
  assert.match((await call("GET", `/device/${d.id}`, { cookie: carol.cookie })).text, /Not heard from/);
  // Without sleepSec, silence is Flatline after three intervals, as before.
  offset += 11e3;
  await report(d, { status: "healthy" });
  offset += 95e3;
  assert.match((await call("GET", `/device/${d.id}`, { cookie: carol.cookie })).text, /Not heard from/);
});

test("staleness by the site's own clock: a Pulse's own sleepSec, an unsynced or wrong device clock", async () => {
  const d = await owned(carol);
  offset += 11e3;
  // The Pulse itself announces a planned silence; its time is a day in the past and the clock is not synced.
  const p = pulse();
  p.data.sleepSec = 3600; p.time = "2001-01-01T00:00:00Z"; p.hearttimesynced = false;
  const r = await report(d, { pulse: p });
  assert.equal(r.status, 200, JSON.stringify(r.json));
  assert.equal(r.json.nextSec, 3600, "the Pulse's sleepSec counts as the planned silence");
  let page = await call("GET", `/device/${d.id}`, { cookie: carol.cookie });
  assert.match(page.text, /Asleep until/); assert.doesNotMatch(page.text, /Not heard from/, "an old Pulse time is not staleness");
  assert.match(page.text, /Device clock<\/th><td>Not synced/);
  assert.equal((await call("GET", `/v1/devices/${d.id}`, { cookie: carol.cookie })).json.clockSynced, false);
  offset += 3600e3 + 400e3;                                          // past the sleep and its grace (6 min)
  assert.match((await call("GET", `/device/${d.id}`, { cookie: carol.cookie })).text, /Not heard from/);
  // A synced clock clears the note; a Pulse sleepSec outside 1..7 days, or hearttimesynced true, is refused.
  assert.equal((await report(d, { pulse: pulse() })).status, 200);
  page = await call("GET", `/device/${d.id}`, { cookie: carol.cookie });
  assert.doesNotMatch(page.text, /Not synced/);
  for (const bad of [{ sleepSec: 0 }, { sleepSec: 604801 }, { sleepSec: 1.5 }]) {
    offset += 11e3;
    const q = pulse(); Object.assign(q.data, bad);
    assert.equal((await report(d, { pulse: q })).status, 400, JSON.stringify(bad));
  }
  offset += 11e3;
  const t = pulse(); t.hearttimesynced = true;
  assert.equal((await report(d, { pulse: t })).status, 400, "hearttimesynced is only ever false");
});

test("faster channel: nextSec 2 while the owner changes a setting, then the usual time; bounded", async (t) => {
  frozen = Date.now();
  t.after(() => { offset += Date.now() - frozen; frozen = null; });   // the clock never goes back
  const d = await owned(carol);
  const SET = [{ name: "sample.period", title: "Sample period", value: 60, min: 10, max: 3600, step: 10, unit: "s" }];
  const tell = (extra = {}) => report(d, { status: "healthy", figures: { temperature: 20 }, settings: SET, ...extra });
  offset += 11e3;
  assert.equal((await tell()).json.nextSec, 30);
  await call("POST", `/device/${d.id}/requests`, { cookie: carol.cookie, form: { mode: "on" } });
  offset += 11e3;
  assert.equal((await tell()).json.nextSec, 30, "changes on, nothing asked: the usual time");
  offset += 31e3; globalThis.__heartOutbox = [];
  assert.match((await call("POST", `/device/${d.id}/request`, { cookie: carol.cookie, form: { setting: "sample.period", value: "30" } })).text, /Enter the code/);
  offset += 11e3;
  assert.equal((await tell()).json.nextSec, 2, "the owner asked for a code: the device listens closely");
  offset += 1e3;
  const early = await tell();
  assert.equal(early.status, 429); assert.equal(early.json.nextSec, 2, "reports 2 seconds apart are allowed, not 1");
  offset += 1e3;
  assert.equal((await tell()).status, 200);
  // The owner confirms at a moment between two reports; the device reports every 2 seconds.
  offset += 700;
  const ok = await call("POST", `/device/${d.id}/request/verify`, { cookie: carol.cookie, form: { setting: "sample.period", value: "30", code: codeFor("carol@example.com") } });
  assert.match(ok.text, /Sent: Sample period to 30 s/);
  const confirmed = clockNow();
  offset += 1300;
  const got = await tell();
  const delivered = (clockNow() - confirmed) / 1000;
  assert.equal(got.json.requests.length, 1); assert.equal(got.json.requests[0].value, "30"); assert.equal(got.json.nextSec, 2);
  offset += 2e3;
  await tell({ settings: [{ ...SET[0], value: 30 }], results: [{ requestId: got.json.requests[0].requestId, status: "applied", detail: "every 30 s" }] });
  const shown = (clockNow() - confirmed) / 1000;
  assert.match((await call("GET", `/device/${d.id}`, { cookie: carol.cookie })).text, /Applied: every 30 s/);
  assert.ok(delivered <= 2.1 && shown <= 4.1, `delivered after ${delivered} s, shown after ${shown} s`);
  t.diagnostic(`owner change (fake clock, device every 2 s): reached the device ${delivered.toFixed(1)} s and its result was on the page ${shown.toFixed(1)} s after the owner confirmed`);
  // Back to the usual times once the window has closed (5 minutes after the code was asked for).
  offset += 5 * 60e3;
  assert.equal((await tell()).json.nextSec, 30, "nothing pending: the usual time again");
  offset += 3e3;
  const slow = await tell();
  assert.equal(slow.status, 429); assert.equal(slow.json.nextSec, 10, "and the 10-second gap again");
  // A confirmed change the device has not answered keeps the channel open, but only until it expires (10 minutes).
  offset += 31e3; globalThis.__heartOutbox = [];
  await call("POST", `/device/${d.id}/request`, { cookie: carol.cookie, form: { setting: "sample.period", value: "40" } });
  await call("POST", `/device/${d.id}/request/verify`, { cookie: carol.cookie, form: { setting: "sample.period", value: "40", code: codeFor("carol@example.com") } });
  offset += 9 * 60e3;
  assert.equal((await tell()).json.nextSec, 2, "still waiting for the device's answer");
  offset += 2 * 60e3;
  assert.equal((await tell()).json.nextSec, 30, "the request expired: the usual time");
  // Bounded: at most 300 fast answers an hour for one device.
  offset += 31e3; globalThis.__heartOutbox = [];
  await call("POST", `/device/${d.id}/request`, { cookie: carol.cookie, form: { setting: "sample.period", value: "50" } });
  offset += 11e3;
  assert.equal((await tell()).json.nextSec, 2);
  const counter = dynamo.rows("user").find((x) => x.pk.startsWith(`RATE#fast:${d.id}#`) && x.pk.endsWith(`#${Math.floor((clockNow()) / 3600e3)}`));
  counter.n = 300;
  offset += 11e3;
  assert.equal((await tell()).json.nextSec, 30, "over the hour's budget: the usual time");
});

test("faster channel: an approval decided by the owner reaches the device within seconds", async () => {
  const d = await owned(carol);
  await call("POST", `/device/${d.id}/approvals`, { cookie: carol.cookie, form: { mode: "on" } });
  const req = approvalReq({ physical: false });
  offset += 11e3;
  assert.equal((await report(d, { pulse: pulse(), approvals: [req] })).json.nextSec, 30, "a request waiting for the owner does not open it");
  await call("POST", `/device/${d.id}/deny`, { cookie: carol.cookie, form: { action: req.actionId } });
  offset += 2e3;
  const r = await report(d, { pulse: pulse() });
  assert.equal(r.status, 200); assert.equal(r.json.nextSec, 2);
  assert.equal(r.json.decisions[0].decision, "deny");
  offset += 2 * 60e3 + 1e3;
  assert.equal((await report(d, { pulse: pulse() })).json.nextSec, 30, "2 minutes after the decision: the usual time");
});

test("with SITE_PASSWORD set, every page asks for it on a one-field page (a cookie for 30 days, or HTTP Basic for programs) while device and API routes stay open; without it the site is open", async () => {
  const gated = { ...env, SITE_PASSWORD: "test-gate-password" };
  const get = (path, headers = {}) => worker.fetch(new Request(SITE + path, { headers }), gated);
  const basic = (pw) => ({ Authorization: "Basic " + Buffer.from(`anyone:${pw}`).toString("base64") });
  const isGate = async (r) => r.status === 401 && /name="password"/.test(await r.clone().text());
  for (const path of ["/", "/spec", "/login", "/downloads", "/device/0123456789abcdef"]) {
    const r = await get(path);
    assert.ok(await isGate(r), path);
    assert.equal(r.headers.get("WWW-Authenticate"), null, "no browser user-name box");
    assert.ok(await isGate(await get(path, basic("wrong"))), path + " wrong password");
    assert.ok(await isGate(await get(path, { Authorization: "Basic !!!" })), path + " malformed");
    assert.ok(await isGate(await get(path, { Cookie: "heart_gate=" + "0".repeat(64) })), path + " forged cookie");
  }
  assert.ok(!(await isGate(await get("/", basic("test-gate-password")))), "HTTP Basic opens it for programs");
  const post = (pw, next) => worker.fetch(new Request(SITE + "/__site-password", { method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" }, body: new URLSearchParams({ password: pw, next }) }), gated);
  const bad = await post("wrong", "/spec");
  assert.ok(await isGate(bad) && /not right/.test(await bad.text()), "a wrong password shows the page again");
  const ok = await post("test-gate-password", "/spec");
  assert.equal(ok.status, 303);
  assert.equal(ok.headers.get("Location"), "/spec");
  const cookie = (ok.headers.get("Set-Cookie") || "").split(";")[0];
  assert.match(ok.headers.get("Set-Cookie"), /HttpOnly; Secure; SameSite=Lax/);
  assert.ok(!(await isGate(await get("/spec", { Cookie: cookie }))), "the cookie opens the site");
  assert.equal((await post("test-gate-password", "//evil.example")).headers.get("Location"), "/", "no open redirect");
  const notGated = async (path) => !(await isGate(await get(path)));
  assert.ok(await notGated("/v1/devices/0123456789abcdef"), "device routes keep their own checks");
  assert.ok(await notGated("/api/devices"), "the API keeps its own checks");
  assert.ok(await notGated("/cc/v1/log?from=0&limit=1"), "the Command Center keeps its own checks");
  assert.ok(await notGated("/downloads/heart-core-rs-0.12.0.zip"), "the Core zips the red team's rule sets pin");
  assert.ok(await isGate(await get("/downloads/heart-core-rs-0.9.0.zip")), "no other download");
  assert.ok(await isGate(await get("/downloads/heart-python-v1.2611.6.zip")), "no template");
  assert.ok(!(await isGate(await worker.fetch(new Request(SITE + "/"), env))), "no SITE_PASSWORD: open");
});

// P4-HUB-APPROVAL, P4-HUB-REQUEST, P4-HUB-PAGES: HC 13.8(3) (owner decision Q2, 9 Dec 2026). Approval requests and owner
// requests, with their decisions and results, are deleted when they lapse (an approval request at its expiresAt, at most
// 7 days after it arrived, HC 13.7.1(9); an owner request 10 minutes after it was confirmed, HC 13.7.2(3)), not 30 days
// later. Until then a decision still reaches the device (HC 13.7.1(6)), and the 30-a-day limit (HC 13.7.2(3)) still counts.
test("P4-HUB-APPROVAL, P4-HUB-REQUEST, P4-HUB-PAGES (HC 13.8(3)): approval requests and owner requests, with their decisions and results, are deleted when they lapse", async () => {
  const owner = await loginAs("zed.lapse@example.net");
  const d = await owned(owner);
  const rowsOf = (p) => dynamo.rows("monitor").filter((x) => x.pk === `DEVICE#${d.id}` && x.sk.startsWith(p));
  await call("POST", `/device/${d.id}/approvals`, { cookie: owner.cookie, form: { mode: "on" } });
  offset += 11e3;
  const soon = approvalReq({ expiresAt: new Date(clockNow() + 3600e3).toISOString() });
  const far = approvalReq({ expiresAt: new Date(clockNow() + 30 * 86400e3).toISOString() });
  await report(d, { pulse: pulse(), approvals: [soon, far] });
  const [rs] = rowsOf(`APPROVAL#${soon.actionId}`), [rf] = rowsOf(`APPROVAL#${far.actionId}`);
  assert.equal(rs.expires_ms, Date.parse(soon.expiresAt)); assert.equal(rs.ttl, Math.ceil(rs.expires_ms / 1000), "its TTL is its lapse, not 30 days after");
  assert.equal(rf.expires_ms - rf.created, 7 * 86400e3, "decided for at most 7 days after it arrived");
  assert.equal(rf.ttl, Math.ceil(rf.expires_ms / 1000));
  // Decided before it lapses: the decision is kept, and sent, until the request lapses.
  assert.match((await call("POST", `/device/${d.id}/deny`, { cookie: owner.cookie, form: { action: soon.actionId } })).text, /Denied: Ramp rate/);
  offset += 11e3;
  assert.deepEqual((await report(d, { pulse: pulse() })).json.decisions.map((x) => [x.actionId, x.decision]), [[soon.actionId, "deny"]]);
  offset += 30 * 60e3;
  assert.equal((await report(d, { pulse: pulse() })).json.decisions.length, 1, "decisions of the last 24 hours, while the request has not lapsed");
  offset += Date.parse(soon.expiresAt) - clockNow() + 1e3;
  assert.deepEqual((await report(d, { pulse: pulse() })).json.decisions, [], "lapsed: the decision is gone with it");
  assert.equal(rowsOf(`APPROVAL#${soon.actionId}`).length, 0, "the lapsed request and its decision are deleted");
  assert.equal(rowsOf(`APPROVAL#${far.actionId}`).length, 1);
  assert.doesNotMatch((await call("GET", `/device/${d.id}`, { cookie: owner.cookie })).text, /Earlier/, "a lapsed request is not shown");
  // Not decided, never read again: the scheduled clean-up deletes it when it lapses, with no report or page view.
  offset += rf.expires_ms - clockNow() + 1e3;
  await worker.scheduled({}, env);
  assert.equal(rowsOf("APPROVAL#").length, 0, "the undecided request is deleted when it lapses, 7 days after it arrived");

  // Owner requests: deleted with their result 10 minutes after confirmation.
  offset += 11e3;
  await report(d, { pulse: pulse(), figures: FIGURES, settings: SETTINGS });
  await call("POST", `/device/${d.id}/requests`, { cookie: owner.cookie, form: { mode: "on" } });
  const change = async (value) => {
    offset += 31e3; globalThis.__heartOutbox = [];
    await call("POST", `/device/${d.id}/request`, { cookie: owner.cookie, form: { setting: "web.cpus", value: String(value) } });
    return call("POST", `/device/${d.id}/request/verify`, { cookie: owner.cookie, form: { setting: "web.cpus", value: String(value), code: codeFor("zed.lapse@example.net") } });
  };
  assert.match((await change(2)).text, /Sent: CPUs for web to 2 CPUs/);
  const [q] = rowsOf("REQUEST#");
  assert.equal(q.ttl, Math.ceil((q.created + 10 * 60e3) / 1000), "its TTL is its expiry, 10 minutes after confirmation");
  offset += 11e3;
  const sent = (await report(d, { pulse: pulse(), figures: FIGURES, settings: SETTINGS })).json.requests;
  assert.equal(sent.length, 1);
  offset += 11e3;
  await report(d, { pulse: pulse(), figures: FIGURES, settings: SETTINGS, results: [{ requestId: sent[0].requestId, status: "applied", detail: "2 CPUs" }] });
  assert.match((await call("GET", `/device/${d.id}`, { cookie: owner.cookie })).text, /Applied: 2 CPUs/, "the result is shown until the request lapses");
  assert.match((await change(3)).text, /Sent: CPUs for web to 3 CPUs/);
  offset += 10 * 60e3 + 1e3;
  assert.equal((await report(d, { pulse: pulse(), figures: FIGURES, settings: SETTINGS })).json.requests, undefined, "not sent after 10 minutes");
  assert.equal(rowsOf("REQUEST#").length, 0, "both requests, and the first one's result, are deleted when they lapse");
  assert.doesNotMatch((await call("GET", `/device/${d.id}`, { cookie: owner.cookie })).text, /Applied: 2 CPUs/);
  // The 24-hour limit counts without them: each confirmed request leaves only its time, for 24 hours.
  const counts = rowsOf("REQCOUNT#");
  assert.equal(counts.length, 2);
  for (const c of counts) { assert.deepEqual(Object.keys(c).sort(), ["at", "pk", "sk", "ttl"]); assert.equal(c.ttl, Math.ceil((c.at + 86400e3) / 1000)); }
  const snap = dynamo.snapshot();
  for (let i = 0; i < 28; i++) {
    const sk = `REQCOUNT#${String(clockNow() - i).padStart(15, "0")}#${randomUUID()}`;
    snap["heartaispec-monitor"].push([`DEVICE#${d.id}\u0000${sk}`, { pk: `DEVICE#${d.id}`, sk, at: clockNow() - i, ttl: Math.ceil((clockNow() + 86400e3) / 1000) }]);
  }
  dynamo.restore(snap);
  assert.match((await change(1.5)).text, /Too many changes today/, "the 31st in 24 hours is refused");
  assert.equal(rowsOf("REQUEST#").length, 0);
  // Forgetting the device removes the counters too (HC 13.8(4)).
  await call("POST", `/device/${d.id}/forget`, { cookie: owner.cookie, form: { confirm: "yes" } });
  assert.equal(rowsOf("REQCOUNT#").length + rowsOf("REQUEST#").length + rowsOf("APPROVAL#").length, 0);
});
