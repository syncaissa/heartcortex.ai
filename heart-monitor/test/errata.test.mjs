// Book errata (/errata, /errata.json): anyone reads them, only an administrator (ADMIN_EMAILS) changes them.
// SPDX-License-Identifier: Apache-2.0
import { test } from "node:test";
import assert from "node:assert/strict";
import { randomBytes } from "node:crypto";
const worker = (await import(process.env.HEART_WORKER ? new URL(`../../${process.env.HEART_WORKER}`, import.meta.url) : "../worker/worker.js")).default;
import { fakeDynamo, installFakeFetch } from "./dynamo-fake.mjs";

const SITE = "https://errata.test";
const ENDPOINT = "http://dynamodb-errata.test/";
const dynamo = fakeDynamo({ prefix: "heartaispec-" });
installFakeFetch(ENDPOINT, dynamo);
let offset = 0;
const env = {
  SITE_URL: SITE, DEV_LOG_LINKS: "1", TEST_CLOCK: () => Date.now() + offset,
  AWS_ACCESS_KEY_ID: "AKIATESTTESTTESTTEST", AWS_SECRET_ACCESS_KEY: "test-secret-key", AWS_REGION: "us-east-1",
  DYNAMODB_ENDPOINT: ENDPOINT, DYNAMODB_TABLE_PREFIX: "heartaispec-", SESSION_SECRET: "test-session-secret-0123456789abcdef",
  ADMIN_EMAILS: "editor@example.com", SITE_SIGNING_KEY: randomBytes(32).toString("base64url"),
};
async function call(method, path, { cookie, form, origin = SITE } = {}) {
  const h = new Headers({ "User-Agent": "Mozilla/5.0 Chrome/130.0", "CF-Connecting-IP": `10.${randomBytes(3).join(".")}` });
  if (cookie) h.set("Cookie", cookie);
  let body;
  if (form) { h.set("Content-Type", "application/x-www-form-urlencoded"); if (origin) h.set("Origin", origin); body = new URLSearchParams(form).toString(); }
  const r = await worker.fetch(new Request(SITE + path, { method, headers: h, body, redirect: "manual" }), env);
  const text = await r.text();
  let json; try { json = JSON.parse(text); } catch { /* html */ }
  return { status: r.status, headers: r.headers, text, json };
}
async function login(email) {
  offset += 31e3; globalThis.__heartOutbox = [];
  assert.equal((await call("POST", "/login", { form: { email } })).status, 200);
  const code = globalThis.__heartOutbox.at(-1).body.match(/^ {4}(\d{6})$/m)[1];
  const v = await call("POST", "/login/verify", { form: { email, code } });
  assert.equal(v.status, 303);
  return v.headers.get("Set-Cookie").split(";")[0];
}
const admin = await login("editor@example.com");
const reader = await login("reader@example.com");
const entry = (extra = {}) => ({ chapter: "3", section: "3.2", page: "41", edition: "1st edition, 1st printing",
  wrong: "The pulse interval is given as 30 ms.", correction: "The pulse interval is 30 s.", status: "confirmed", ...extra });
const rows = () => dynamo.rows("monitor").filter((r) => r.pk === "ERRATA" && r.sk.startsWith("E#"));

test("the public page and the JSON, with no sign-in; the menu and the report line", async () => {
  const r = await call("GET", "/errata");
  assert.equal(r.status, 200);
  assert.match(r.text, /<h1>Book errata<\/h1>/);
  assert.match(r.text, /HEART-CORTEX V1\.1/);
  assert.ok(r.text.includes('Found an error? Report it at <a href="https://github.com/syncaissa/heartcortex.ai/issues">https://github.com/syncaissa/heartcortex.ai/issues</a>'));
  assert.doesNotMatch(r.text, /href="\/errata\/new"/, "no admin controls for the public");
  if (process.env.HEART_WORKER) {   // the whole site: the hamburger menu and the Documentation page link here
    assert.ok(r.text.includes('<a href="/errata">Book errata</a>'), "the menu");
    assert.ok((await call("GET", "/docs")).text.includes('<a href="/errata">Book errata</a>'), "/docs");
  }
  const j = await call("GET", "/errata.json");
  assert.equal(j.status, 200);
  assert.equal(j.headers.get("Content-Type"), "application/json");
  assert.equal(j.json.book, "HEART-CORTEX V1.1");
  assert.ok(Array.isArray(j.json.errata));
  assert.equal((await call("POST", "/errata.json", { form: {} })).status, 404, "read-only");
});

test("an administrator adds, edits, withdraws and restores; every change is recorded with who and when", async () => {
  assert.equal((await call("GET", "/errata/new", { cookie: admin })).status, 200);
  const a = await call("POST", "/errata/new", { cookie: admin, form: entry() });
  assert.equal(a.status, 303, a.text);
  const n = Number(a.headers.get("Location").match(/#e-(\d+)$/)[1]);
  const b = await call("POST", "/errata/new", { cookie: admin, form: entry({ chapter: "7", wrong: "Figure 7.1 is upside down.", correction: "Turn it over." }) });
  assert.equal(b.status, 303);
  const page = await call("GET", "/errata");
  assert.ok(page.text.indexOf(`id="e-${n + 1}"`) < page.text.indexOf(`id="e-${n}"`), "newest first");
  assert.match(page.text, /Chapter 3, Section 3\.2, page 41/);
  assert.match(page.text, /1st edition, 1st printing · Added \d{4}-\d\d-\d\d/);
  const only7 = await call("GET", "/errata?chapter=7");
  assert.ok(only7.text.includes(`id="e-${n + 1}"`) && !only7.text.includes(`id="e-${n}"`), "the chapter filter");
  assert.match((await call("GET", "/errata", { cookie: admin })).text, /href="\/errata\/new"/);

  const edit = await call("GET", `/errata/${n}/edit`, { cookie: admin });
  assert.equal(edit.status, 200);
  const rev = edit.text.match(/name="rev" value="(\d+)"/)[1];
  const e = await call("POST", `/errata/${n}/edit`, { cookie: admin, form: { ...entry({ status: "fixed", fixed_in: "2", correction: "30 seconds." }), rev } });
  assert.equal(e.status, 303, e.text);
  assert.equal((await call("POST", `/errata/${n}/edit`, { cookie: admin, form: { ...entry(), rev } })).status, 409, "a stale form does not overwrite");
  let j = (await call("GET", "/errata.json")).json.errata.find((x) => x.number === n);
  assert.equal(j.status, "fixed"); assert.equal(j.fixedInPrinting, 2); assert.equal(j.correction, "30 seconds.");
  assert.match((await call("GET", "/errata")).text, /Fixed in printing 2/);

  const w = await call("POST", `/errata/${n}/withdraw`, { cookie: admin, form: { rev: String(Number(rev) + 1), reason: "Not an error" } });
  assert.equal(w.status, 303, w.text);
  assert.equal((await call("GET", "/errata.json")).json.errata.some((x) => x.number === n), false, "withdrawn: not public");
  assert.equal((await call("GET", "/errata")).text.includes(`id="e-${n}"`), false);
  assert.ok((await call("GET", "/errata", { cookie: admin })).text.includes(`id="e-${n}"`), "the administrator still sees it");
  assert.equal((await call("POST", `/errata/${n}/restore`, { cookie: admin, form: { rev: String(Number(rev) + 2) } })).status, 303);
  assert.ok((await call("GET", "/errata.json")).json.errata.some((x) => x.number === n));

  const row = rows().find((r) => r.number === n);
  assert.deepEqual(row.history.map((h) => h.action), ["added", "edited: correction, status, fixed_in", "withdrawn: Not an error", "restored"]);
  assert.ok(row.history.every((h) => h.by === "editor@example.com" && typeof h.at === "number"));
  assert.match((await call("GET", `/errata/${n}/edit`, { cookie: admin })).text, /<td>editor@example\.com<\/td><td>restored<\/td>/);
});

test("non-administrators get 403 on every write; signed out, no write at all", async () => {
  const before = JSON.stringify(rows());
  const n = rows()[0].number;
  for (const [path, form] of [["/errata/new", entry()], [`/errata/${n}/edit`, { ...entry(), rev: "1" }], [`/errata/${n}/withdraw`, { rev: "1" }], [`/errata/${n}/restore`, { rev: "1" }]]) {
    assert.equal((await call("POST", path, { cookie: reader, form })).status, 403, `reader ${path}`);
    assert.equal((await call("POST", path, { form })).status, 403, `signed out ${path}`);
    assert.equal((await call("POST", path, { cookie: admin, form, origin: "https://evil.example" })).status, 403, `another site ${path}`);
  }
  assert.equal((await call("GET", "/errata/new", { cookie: reader })).status, 403);
  assert.equal((await call("GET", `/errata/${n}/edit`, { cookie: reader })).status, 403);
  const out = await call("GET", "/errata/new");
  assert.equal(out.status, 303);
  assert.match(out.headers.get("Location"), /^\/login\?next=%2Ferrata%2Fnew$/);
  assert.equal(JSON.stringify(rows()), before, "nothing changed");
});

test("text is escaped, lengths are limited, and fields are checked", async () => {
  const evil = '<script>alert("x")</script><img src=x onerror=alert(1)>';
  const r = await call("POST", "/errata/new", { cookie: admin, form: entry({ chapter: `9 ${evil}`, wrong: evil, correction: "a & b" }) });
  assert.equal(r.status, 303);
  for (const view of [await call("GET", "/errata"), await call("GET", "/errata", { cookie: admin }), await call("GET", `/errata?chapter=${encodeURIComponent(`9 ${evil}`)}`)]) {
    assert.doesNotMatch(view.text, /<script>|<img src=x/);
    assert.match(view.text, /&lt;script&gt;alert\(&quot;x&quot;\)&lt;\/script&gt;/);
    assert.match(view.text, /a &amp; b/);
  }
  const n = Number(r.headers.get("Location").match(/#e-(\d+)$/)[1]);
  assert.doesNotMatch((await call("GET", `/errata/${n}/edit`, { cookie: admin })).text, /<script>/);
  assert.equal((await call("GET", "/errata.json")).json.errata.find((x) => x.number === n).wrong, evil, "the JSON keeps the text as it was");

  const count = rows().length;
  assert.equal((await call("POST", "/errata/new", { cookie: admin, form: entry({ wrong: "x".repeat(2001) }) })).status, 400);
  assert.equal((await call("POST", "/errata/new", { cookie: admin, form: entry({ chapter: "" }) })).status, 400);
  assert.equal((await call("POST", "/errata/new", { cookie: admin, form: entry({ status: "fixed", fixed_in: "0" }) })).status, 400);
  assert.equal((await call("POST", "/errata/new", { cookie: admin, form: entry({ section: "x".repeat(40000) }) })).status, 413);
  assert.equal(rows().length, count, "nothing stored");
});
