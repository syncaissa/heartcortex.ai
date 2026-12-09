// Tests for FrontEnd/worker.js, the whole heartcortex.ai site. Run: node website/build.mjs && node --test website/
// SPDX-License-Identifier: Apache-2.0
import { test } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { mkdtempSync, writeFileSync, rmSync, readFileSync, readdirSync, existsSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { tmpdir } from "node:os";
import { join } from "node:path";
import worker from "../FrontEnd/worker.js";
import { fakeDynamo, installFakeFetch } from "../heart-monitor/test/dynamo-fake.mjs";
import { installFakeB2, B2_TEST } from "./b2-fake.mjs";
import { buildArtifacts, mergeManifest, compareVersions } from "./artifacts.mjs";
import { TRACK_LINES, trackLine, tracksOf } from "./tracks.mjs";

const SITE = "https://heartcortex.ai";
const ENDPOINT = "http://dynamodb.test/";
installFakeFetch(ENDPOINT, fakeDynamo({ prefix: "heartaispec-" }));
const b2 = installFakeB2();
const BUCKET = "heart-ai-spec";
// Publish to the stand-in for B2 exactly as website/publish-b2.mjs does.
function publish(bucket, built, old = null, opts = {}) {
  const r = mergeManifest(old, built, opts);
  for (const f of [...r.uploads, r.manifestFile]) b2.put(bucket, f);
  return r;
}
const built = buildArtifacts();
const first = publish(BUCKET, built);
// The site's big files, uploaded as website/publish-site-b2.mjs does.
const siteB2 = JSON.parse(readFileSync(new URL("../FrontEnd/site-b2.json", import.meta.url), "utf8"));
for (const f of siteB2) b2.put(BUCKET, { name: f.name, type: f.type, data: readFileSync(new URL(`../${f.src}`, import.meta.url)) });
const env = { ...B2_TEST, B2_BUCKET_NAME: BUCKET,
  SITE_URL: SITE, DEV_LOG_LINKS: "1", AWS_ACCESS_KEY_ID: "AKIATESTTESTTESTTEST", AWS_SECRET_ACCESS_KEY: "test", AWS_REGION: "us-east-1",
  DYNAMODB_ENDPOINT: ENDPOINT, DYNAMODB_TABLE_PREFIX: "heartaispec-", SESSION_SECRET: "test-session-secret-0123456789abcdef",
};
const catalog = JSON.parse(readFileSync(new URL("../heart-templates/catalog.json", import.meta.url), "utf8"));

async function get(path, headers = {}) {
  const r = await worker.fetch(new Request(SITE + path, { headers: { "CF-Connecting-IP": "10.0.0.1", ...headers }, redirect: "manual" }), env);
  const buf = Buffer.from(await r.arrayBuffer());
  return { status: r.status, headers: r.headers, buf, text: buf.toString("utf8") };
}

async function signIn(email) {
  const post = (path, form) => worker.fetch(new Request(SITE + path, { method: "POST", redirect: "manual",
    headers: { "Content-Type": "application/x-www-form-urlencoded", Origin: SITE, "CF-Connecting-IP": "10.9.9.9" }, body: new URLSearchParams(form) }), env);
  globalThis.__heartOutbox = [];
  await post("/login", { email });
  const code = globalThis.__heartOutbox.at(-1).body.match(/^ {4}(\d{6})$/m)[1];
  const r = await post("/login/verify", { email, code });
  assert.equal(r.status, 303);
  return r.headers.get("Set-Cookie").split(";")[0];
}

test("the home page: what HEART is, the four ways in, and the hamburger menu", async () => {
  const r = await get("/");
  assert.equal(r.status, 200);
  assert.match(r.text, /<title>HEART-CORTEX: an open standard for embedded AI · HEART-CORTEX<\/title>/);
  for (const href of ["/spec", "/downloads", "/monitor"]) assert.ok(r.text.includes(`href="${href}"`), href);
  assert.match(r.text, /<details class="menu">/);
  for (const item of ['<a href="/spec">The standard</a>', '<a href="/downloads">Download a template</a>', '<a href="/monitor">HEART Hub</a>', '<a href="/login">Sign in</a>']) {
    assert.ok(r.text.includes(item), item);
  }
  assert.doesNotMatch(r.text, /<script/);
});

test("signed in, the menu adds the account and devices on every page, documents included", async () => {
  const cookie = await signIn("reader@example.com");
  for (const path of ["/", "/spec", "/spec/1.1/HEART-API-Standard-1.0.md", "/downloads", "/monitor", "/devices"]) {
    const r = await get(path, { Cookie: cookie });
    assert.equal(r.status, 200, path);
    assert.ok(r.text.includes("Signed in as<br><strong>reader@example.com") && r.text.includes('action="/logout"') && r.text.includes('href="/account"'), path);
  }
});

test("every document is rendered, with headings, tables and code, and its source is there too", async () => {
  const index = await get("/spec");
  const docs = [...index.text.matchAll(/href="(\/(?:spec|guides)\/[^"]+\.md)"/g)].map((m) => m[1]);
  assert.ok(docs.length >= 15, `found ${docs.length} documents`);
  for (const d of docs) {
    const r = await get(d);
    assert.equal(r.status, 200, d);
    assert.match(r.text, /<h1 id="/, d);
    assert.doesNotMatch(r.text.replace(/<pre>[\s\S]*?<\/pre>/g, ""), /\]\(|\*\*\w|^#{1,6} /m, `${d}: Markdown left unrendered`);
  }
  const api = (await get("/spec/1.1/HEART-API-Standard-1.0.md")).text;
  assert.match(api, /<table><thead><tr><th>Code<\/th><th>HTTP<\/th><th>Meaning<\/th>/);
  assert.match(api, /<pre><code>\{\n  &quot;type&quot;: &quot;https:\/\/heartcortex.ai\/problems\/insufficient-clearance&quot;/);
  assert.match(api, /<h3 id="56-errors">/);
  const raw = await get("/spec/1.1/HEART-API-Standard-1.0.md?raw=1");
  assert.match(raw.headers.get("Content-Type"), /text\/markdown/);
  assert.ok(raw.text.startsWith("# "));
});

test("every link inside every document leads somewhere on the site", async () => {
  const index = await get("/spec");
  const index10 = await get("/spec/1.0");
  const docsPage = await get("/docs");
  const faults = await get("/faults");
  const pages = ["/", "/spec", "/spec/1.0", "/docs", "/downloads", "/problems", "/problems/1.0", "/problems/plan-required", "/problems/invalid-request", "/faults", "/system-code", "/system-code/H-04", "/system-code/H-99",
    ...new Set([...index.text.matchAll(/href="(\/(?:spec|guides)\/[^"]+\.md)"/g), ...index10.text.matchAll(/href="(\/spec\/1\.0\/[^"]+\.md)"/g), ...docsPage.text.matchAll(/href="(\/[^"#]+\.md)"/g),
      ...faults.text.matchAll(/href="(\/faults\/[^"]+)"/g)].map((m) => m[1]))];
  assert.ok(docsPage.text.includes('href="/system-code"') && pages.length > 120, "the fault-code pages are reached from /docs, and crawled");
  const broken = new Set(), seen = new Map();
  for (const p of pages) {
    const html = (await get(p)).text;
    for (const [, href] of html.matchAll(/(?:href|src)="([^"#]+)(#[^"]*)?"/g)) {
      if (/^(https?:|mailto:)/.test(href)) continue;
      const url = new URL(href.replace(/&amp;/g, "&"), SITE + p);
      if (url.origin !== SITE) continue;
      const key = url.pathname + url.search;
      if (!seen.has(key)) seen.set(key, (await get(key)).status);
      if (![200, 303].includes(seen.get(key))) broken.add(`${p} -> ${href} (${seen.get(key)})`);
    }
  }
  assert.deepEqual([...broken], []);
});

test("Documentation: every manual is listed, the menu links to it, and the owner's manual shows its screenshots", async () => {
  const docs = await get("/docs");
  assert.equal(docs.status, 200);
  for (const f of ["/docs/Understanding-HEART.md", "/docs/Quick-Start.md", "/docs/HEART-Monitor-Owner-Manual.md", "/docs/real-devices/README.md", "/docs/real-devices/Birdhouse-Camera.md", "/docs/real-devices/Pacemaker.md", "/docs/real-devices/Water-Pump-Station.md", "/heart-templates/README.md", "/heart-core-rs/README.md",
    "/heart-rating/README.md", "/ownMonitorServer/README.md", "/heart-monitor/README.md", "/experimentalDocker/REPLICATE.md", "/guides/Thermostat.md",
    "/thermostatSimulator/README.md", "/spec/1.1/HEART-Monitor-1.0.md", "/docs/HEART-for-IoT.md", "/iot-examples/README.md"]) assert.ok(docs.text.includes(`href="${f}"`), f);
  assert.match((await get("/")).text, /<a href="\/docs">Documentation<\/a>/, "the menu");
  assert.match((await get("/")).text, /<section class="why"[^>]*><p><strong>Are you building a product with AI inside it\?<\/strong>/, "the opening question on the home page");
  assert.match(docs.text, /<h2 id="u-1-the-problem-heart-solves">1\. The problem HEART solves/, "the seventeen sections are on the page itself");
  assert.equal((docs.text.match(/<h2 id="u-\d+-/g) || []).length, 17);
  assert.match(docs.text, /<h2 id="u-17-all-three-layers-in-one-a-robot-on-a-mission">17\. All three layers in one: a robot on a mission/);
  assert.match(docs.text, /<h2 id="u-16-three-layers-without-delay">16\. Three layers without delay/);
  assert.match(docs.text, /href="\/docs\/real-devices\/README\.md"/, "its links lead to the right place");
  const manual = await get("/docs/HEART-Monitor-Owner-Manual.md");
  assert.match(manual.text, /<img src="img\/11-ask-ai-answer\.webp" alt="[^"]+" loading="lazy">/);
  const img = await get("/docs/img/11-ask-ai-answer.webp");
  assert.equal(img.status, 200); assert.equal(img.headers.get("Content-Type"), "image/webp");
  assert.match(manual.text, /<a href="\/docs">All documentation<\/a>/);
  const readme = await get("/experimentalDocker/README.md");
  assert.equal(readme.status, 200);
  assert.doesNotMatch(readme.text, /href="heart\/heart\.go"/, "a link to code that is not on the site keeps only its words");
  assert.equal((await get("/heart-monitor/src/worker.src.js")).status, 404, "only the manuals are on the site, not the code");
});

test("reading tracks: the home page and the standard start with three tracks, and /start leads to the chooser", async () => {
  const tracks = ["/spec/1.1/HEART-Track-1.md", "/spec/1.1/HEART-Track-2.md", "/spec/1.1/HEART-Track-3.md"];
  const home = (await get("/")).text;
  assert.ok(home.includes('href="/start"'), "a Start here button");
  assert.match(home, /<h2 id="start">Start here: pick your track<\/h2>/);
  for (const t of tracks) assert.ok(home.includes(`href="${t}"`), t);
  const start = await get("/start");
  assert.equal(start.status, 303);
  assert.equal(start.headers.get("Location"), "/spec/1.1/HEART-Start-Here.md");
  const chooser = (await get("/spec/1.1/HEART-Start-Here.md")).text;
  for (const t of tracks) assert.ok(chooser.includes(`href="${t.split("/").pop()}"`), `the chooser links to ${t}`);
  assert.match(chooser, /<h2 id="find-your-track">Find your track</);
  const index = (await get("/spec")).text;
  assert.match(index, /<h2>Start here: you do not have to read it all<\/h2>/);
  for (const t of tracks) assert.ok(index.includes(`href="${t}"`), t);
  assert.ok(index.indexOf("<h2>Start here: three reading tracks</h2>") < index.indexOf("<h2>Standard</h2>"), "the track pages are the first group");
  // Every track page has the same seven parts, in the same order.
  for (const t of tracks) {
    const r = await get(t);
    assert.equal(r.status, 200, t);
    const h2 = [...r.text.matchAll(/<h2 id="[^"]*">(\d)\. ([^<]+)/g)].map((m) => `${m[1]}. ${m[2]}`);
    assert.deepEqual(h2.map((h) => h.replace(/:.*/, "")), ["1. Who it is for", "2. What you will build", "3. What to read, in order",
      "4. What you can skip, and why", "5. Where to start", "6. The Part 9 tests that apply", "7. You are done when"], t);
    assert.doesNotMatch(r.text, /class="trackbar"/, `${t} needs no label of its own`);
    assert.match(r.text, /<li class="task"><input type="checkbox" disabled/, `${t}: the finish line is a list to tick`);
  }
});

test("every document says which reading tracks read it, and /spec?track=N lists only that track's documents", async () => {
  const index = (await get("/spec")).text;
  const rows = [...index.matchAll(/<div class="row">[\s\S]*?<\/div>(?:<span[^]*?)?<\/div>/g)].map((m) => m[0]).filter((r) => /href="\/(spec|guides|heart-core-rs)\/[^"]+\.md"/.test(r));
  assert.ok(rows.length >= 30, `found ${rows.length} documents`);
  for (const r of rows) assert.match(r, /class="trk t[123]"/, `no track: ${r.match(/href="([^"]+)"/)[1]}`);
  const only = async (n) => (await get(`/spec?track=${n}`)).text;
  const t1 = await only(1), t2 = await only(2), t3 = await only(3);
  assert.match(t1, /<h1>Track 1, the documents<\/h1>/);
  assert.ok(t1.includes('href="/spec/1.1/HEART-Part-1-Basics-1.0.md"') && !t1.includes('href="/spec/1.1/HEART-Command-Center-1.0.md"'));
  assert.ok(t2.includes('href="/spec/1.1/HEART-Signal-Tables-1.0.md"') && !t2.includes('href="/spec/1.1/HEART-Core-Standard-1.0.md"'));
  assert.ok(t3.includes('href="/spec/1.1/HEART-Command-Center-1.0.md"') && t3.includes('href="/heart-core-rs/README.md"') && !t3.includes('href="/guides/Pacemaker.md"'));
  assert.match(t1, /<span class="trackline">Track 1: &quot;In one minute&quot;, Sections 1, 2, 4 to 7 and 10\./, "each document says which of its sections the track reads");
  assert.equal((await get("/spec?track=7")).text.includes("<h2>Standard</h2>"), true, "an unknown track shows everything");
  // Each document page says which tracks read it, and which of its sections.
  const cc = (await get("/spec/1.1/HEART-Command-Center-1.0.md")).text.match(/<div class="trackbar">[\s\S]*?<\/div>/)[0];
  assert.match(cc, /class="trk t3"/); assert.doesNotMatch(cc, /class="trk t[12]"/); assert.ok(cc.includes('href="/start"'));
  const p1 = (await get("/spec/1.1/HEART-Part-1-Basics-1.0.md")).text.match(/<div class="trackbar">[\s\S]*?<\/div>/)[0];
  for (const n of [1, 2, 3]) assert.match(p1, new RegExp(`class="trk t${n}"`));
  // A document's own "**Track:**" line wins over the table in website/tracks.mjs.
  assert.equal(trackLine("spec/HEART-Part-1-Basics-1.0.md", "# Part 1\n\n**Track:** Track 2, all of it.\n"), "Track 2, all of it.");
  assert.deepEqual(tracksOf("Track 2, all of it."), [2]);
  assert.deepEqual(tracksOf("Every track: start here."), [1, 2, 3]);
  assert.deepEqual(tracksOf("Track 1: Section 9. Track 3 adds 9.1."), [1, 3]);
});

test("the track pages and track labels cite only sections that exist, and only Part 9's own tests and weights", () => {
  const spec = (f) => readFileSync(new URL(`../specification_heartcortex/Version1/${f}`, import.meta.url), "utf8");
  const headings = (f) => spec(f).split("\n").filter((l) => /^#{1,4} /.test(l)).map((l) => l.replace(/^#+\s+/, ""));
  const has = (f, n) => headings(f).some((h) => h.startsWith(`${n}. `) || h.startsWith(`${n} `));
  const named = (f, name) => headings(f).some((h) => h.toLowerCase().startsWith(name.toLowerCase()));
  const numbers = (text) => text.replace(/\bTracks? \d\b/g, "").replace(/\b[Rr]ules? \d+((, | and | to )\d+)*/g, "").replace(/\(rules? [^)]*\)/g, "")
    .replace(/\d+ (min|minutes|hours?|seconds)\b/g, "").match(/(?<![\w.-])\d+(\.\d+)?(?![\w.%])/g) || [];
  const missing = [];
  const check = (where, f, text) => {
    for (const n of numbers(text)) if (!has(f, n)) missing.push(`${where}: ${f} has no section ${n}`);
    for (const [, q] of text.matchAll(/"([^"]+)"/g)) if (!named(f, q)) missing.push(`${where}: ${f} has no section "${q}"`);
    for (const [, x] of text.matchAll(/\b([CH]\d)\b/g)) if (!named(f, `${x}.`)) missing.push(`${where}: ${f} has no ${x}`);
  };
  // The reading lists: the third cell of every row that links to a document and names sections.
  for (const page of ["HEART-Start-Here.md", "HEART-Track-1.md", "HEART-Track-2.md", "HEART-Track-3.md"]) {
    spec(page).split("\n").forEach((l, i) => {
      const link = l.match(/^\|.*?\]\((HEART-[^)#]+\.md)\)/), cells = l.split("|").map((c) => c.trim());
      if (link && cells[3] && /Section|In one minute|\bC\d/.test(cells[3])) check(`${page}:${i + 1}`, link[1], cells[3]);
    });
  }
  // The labels of the standard's own documents.
  for (const [path, line] of Object.entries(TRACK_LINES)) {
    const f = path.replace(/^spec\//, "");
    if (path.startsWith("spec/HEART-") && !/Start-Here|Track-\d/.test(f)) check(`tracks.mjs ${f}`, f, line);
  }
  assert.deepEqual(missing, []);
  // Every Part 9 test is on a track page, with its weight.
  const weights = Object.fromEntries([...spec("HEART-Part-9-Testing-and-Certification-1.0.md").matchAll(/^\| `([A-Z0-9-]+)` \| (critical|must|should|may) \|/gm)].map((m) => [m[1], m[2]]));
  const listed = {};
  for (const page of ["HEART-Track-1.md", "HEART-Track-2.md", "HEART-Track-3.md"]) {
    for (const [, ids, w] of spec(page).matchAll(/^\| ((?:`[A-Z0-9-]+`(?:, )?)+) \| \**(critical|must|should|may)\** \|/gm)) {
      for (const [, id] of ids.matchAll(/`([A-Z0-9-]+)`/g)) listed[id] = w;
    }
  }
  assert.deepEqual(listed, Object.fromEntries(Object.keys(listed).map((id) => [id, weights[id]])), "a weight differs from Part 9");
  assert.deepEqual(Object.keys(weights).filter((id) => !listed[id]), [], "Part 9 tests on no track page");
});

test("schemas answer at their $id addresses, for any site to fetch", async () => {
  const index = (await get("/spec")).text;
  const names = [...index.matchAll(/href="\/schemas\/1\.0\/([^"]+)"/g)].map((m) => m[1]);
  assert.equal(names.length, readdirSync(new URL("../specification_heartcortex/Version1/schemas/1.0/", import.meta.url)).filter((f) => f.endsWith(".json")).length);
  for (const n of names) {
    const r = await get(`/schemas/1.0/${n}`);
    assert.equal(r.status, 200, n);
    assert.equal(r.headers.get("Content-Type"), "application/schema+json");
    assert.equal(r.headers.get("Access-Control-Allow-Origin"), "*");
    const id = JSON.parse(r.text).$id;
    if (id) assert.equal(id, `https://heartcortex.ai/schemas/1.0/${n}`, `${n}: $id must be where it is served`);
  }
  assert.equal((await get("/schemas/1.0/nope.schema.json")).status, 404);
});

test("problem types: a page for every error code the standard and this site use", async () => {
  const list = (await get("/problems")).text;
  const codes = [...list.matchAll(/href="\/problems\/([a-z-]+)"/g)].map((m) => m[1]);
  assert.ok(codes.length >= 20);
  for (const c of ["insufficient-clearance", "invalid-request", "unauthenticated", "rate-limited", "not-found", "conflict", "internal-error"]) {
    assert.ok(codes.includes(c), c);
    const r = await get(`/problems/${c}`);
    assert.equal(r.status, 200); assert.match(r.text, new RegExp(`https://heartcortex.ai/problems/${c}`));
  }
  assert.equal((await get("/problems/made-up")).status, 404);
});

test("fault codes: a page for every code in Part 3, found by name or by H-number", async () => {
  const data = JSON.parse(readFileSync(new URL("../specification_heartcortex/Version1/fault-codes/1.0/fault-codes.json", import.meta.url), "utf8"));
  const part3 = readFileSync(new URL("../specification_heartcortex/Version1/HEART-Part-3-Information-Model-1.0.md", import.meta.url), "utf8");
  const table = [...part3.matchAll(/^\| `([a-z0-9]+\.[a-z0-9-]+)` \| (H-\d{5}) \| /gm)].map((m) => `${m[1]} ${m[2]}`);
  assert.deepEqual(data.codes.map((c) => `${c.code} ${c.h}`), table, "the data file and Part 3 list the same codes and H-numbers");
  assert.ok(table.length >= 60);
  const storageFull = data.codes.find((c) => c.code === "storage.full");
  assert.equal(storageFull.h, "H-04002");
  // The index, by area, links every code; every page renders all its parts.
  const index = await get("/faults");
  assert.equal(index.status, 200);
  for (const c of data.codes) {
    assert.ok(index.text.includes(`href="/faults/${c.code}"`), `/faults links ${c.code}`);
    const r = await get(`/faults/${c.code}`);
    assert.equal(r.status, 200, c.code);
    assert.ok(r.text.includes(`<title>HEART ${c.code} (${c.h}) · HEART-CORTEX</title>`), `${c.code}: title`);
    assert.ok(r.text.includes(`HEART <code>${c.code}</code> <span class="tag">${c.h}</span>`), `${c.code}: heading`);
    for (const h of ["Likely causes", "How to fix or prevent it", "What the HEART does by itself", "When to call service", "Related codes"]) assert.ok(r.text.includes(`>${h}</h2>`), `${c.code}: ${h}`);
    for (const rel of c.related) assert.ok(r.text.includes(`href="/faults/${rel}"`), `${c.code}: related ${rel}`);
    assert.ok(r.text.includes('href="/spec/1.1/HEART-Part-3-Information-Model-1.0.md#58-event-types-not-fault-codes"') && r.text.includes('href="/spec/1.1/HEART-Part-3-Information-Model-1.0.md#54-the-standard-fault-codes"'), `${c.code}: links to Part 3`);
    assert.doesNotMatch(r.text, /<script/);
  }
  // The anchors those links use exist in Part 3's page.
  const p3 = (await get("/spec/1.1/HEART-Part-3-Information-Model-1.0.md")).text;
  for (const id of ["54-the-standard-fault-codes", "56-writing-a-code-outside-messages", "57-h-numbers", "58-event-types-not-fault-codes"]) assert.ok(p3.includes(`id="${id}"`), id);
  // An event type is not a fault; an unknown code is not found.
  const ev = await get("/faults/system.started");
  assert.equal(ev.status, 404); assert.match(ev.text, /is an <a href="[^"]+">event type<\/a>/);
  assert.equal((await get("/faults/made.up")).status, 404);
  assert.equal((await get("/faults/STORAGE.FULL")).status, 200, "a code in capitals still finds its page");

  // /system-code, /system-code/H and /system-code/H- list every code, in H-number order, each linked.
  const sorted = [...data.codes].sort((a, b) => a.h.localeCompare(b.h));
  for (const path of ["/system-code", "/system-code/H", "/system-code/H-", "/system-code/h-", "/system-code/H-%25"]) {
    const r = await get(path);
    assert.equal(r.status, 200, path);
    const listed = [...r.text.matchAll(/href="\/faults\/([a-z0-9.-]+)"><code>/g)].map((m) => m[1]).filter((c, i, a) => a.indexOf(c) === i);
    assert.deepEqual(listed.slice(0, sorted.length), sorted.map((c) => c.code), `${path}: every code, by H-number`);
    for (const c of sorted) assert.ok(r.text.includes(`href="/system-code/${c.h}"`), `${path}: ${c.h}`);
  }
  // An exact number shows that code's page, in any case: the same page as /faults/<code>.
  const exact = await get("/system-code/H-04002"), lower = await get("/system-code/h-04002"), byName = await get("/faults/storage.full");
  for (const r of [exact, lower]) { assert.equal(r.status, 200); assert.equal(r.text, byName.text); }
  // A part of a number, or one ending in % (as sent, or encoded as %25), lists the codes that start with it.
  const listOf = async (path) => { const r = await get(path); return { status: r.status, codes: [...new Set([...r.text.matchAll(/<td><a href="\/system-code\/(H-\d{5})">/g)].map((m) => m[1]))] }; };
  const storage = data.codes.filter((c) => c.h.startsWith("H-04")).map((c) => c.h);
  for (const path of ["/system-code/H-04", "/system-code/H-04%", "/system-code/H-04%25", "/system-code/h-04%25", "/system-code/H-040"]) {
    assert.deepEqual(await listOf(path), { status: 200, codes: storage }, path);
  }
  assert.deepEqual(await listOf("/system-code/H-0400"), { status: 200, codes: storage }, "a longer part");
  assert.deepEqual(await listOf("/system-code/H-04002%"), { status: 200, codes: ["H-04002"] }, "a whole number with % is a list of one");
  assert.deepEqual((await listOf("/system-code/H-1")).codes, sorted.filter((c) => c.h.startsWith("H-1")).map((c) => c.h));
  // No match: a friendly page with the full list, and 404.
  for (const [path, shown] of [["/system-code/H-99", "H-99"], ["/system-code/H-04099", "H-04099"], ["/system-code/H-99%25", "H-99"], ["/system-code/storage.full", "storage.full"],
    ["/system-code/%3Cb%3E", "&lt;b&gt;"]]) {
    const r = await get(path);
    assert.equal(r.status, 404, path);
    assert.ok(r.text.includes(`No code starts with <code>${shown}</code>`), `${path}: says what was not found`);
    assert.equal(new Set([...r.text.matchAll(/href="\/faults\/([a-z0-9.-]+)"><code>/g)].map((m) => m[1])).size >= sorted.length, true, `${path}: the full list`);
    assert.doesNotMatch(r.text, /<b>/, `${path}: escaped`);
  }
  // Linked from the Documentation page, the problem types and the site's footer.
  assert.match((await get("/docs")).text, /href="\/system-code"><strong>Fault codes<\/strong>/);
  assert.match((await get("/problems")).text, /href="\/system-code"/);
  assert.match((await get("/")).text, /<a href="\/faults">Fault codes<\/a>/);
  // The data file is served too.
  const json = await get("/spec/1.1/fault-codes/1.0/fault-codes.json");
  assert.equal(json.status, 200); assert.equal(JSON.parse(json.text).format, "heart-fault-codes/1");
});

test("downloads: every template comes from B2 as a zip that unpacks to its files, LICENSE and NOTICE", async () => {
  const page = (await get("/downloads")).text;
  const dir = mkdtempSync(join(tmpdir(), "heart-site-"));
  try {
    for (const t of catalog.templates) {
      assert.ok(page.includes(`href="/downloads/heart-${t.name}.zip"`), t.name);
      const r = await get(`/downloads/heart-${t.name}.zip`);
      assert.equal(r.status, 200); assert.equal(r.headers.get("Content-Type"), "application/zip");
      assert.match(r.headers.get("Content-Disposition"), new RegExp(`heart-${t.name}-${catalog.release}\\.zip`), "the file name carries its version");
      const zipPath = join(dir, `${t.name}.zip`);
      writeFileSync(zipPath, r.buf);
      const listing = execFileSync("python3", ["-I", "-c",
        "import sys,zipfile;z=zipfile.ZipFile(sys.argv[1]);assert z.testzip() is None;print('\\n'.join(z.namelist()))", zipPath]).toString().trim().split("\n");
      for (const f of t.files) assert.ok(listing.includes(`heart-${t.name}/${f}`), `${t.name}: ${f}`);
      assert.ok(listing.includes(`heart-${t.name}/LICENSE`) && listing.includes(`heart-${t.name}/NOTICE`));
      assert.ok(!listing.some((f) => /__pycache__|\.pyc$/.test(f)));
      const versioned = await get(`/downloads/heart-${t.name}-${catalog.release}.zip`);
      assert.ok(versioned.buf.equals(r.buf), "the short name and the versioned name are the same file");
    }
    const rust = execFileSync("python3", ["-I", "-c", "import sys,zipfile;print(zipfile.ZipFile(sys.argv[1]).read('heart-rust/heart.rs').decode())", join(dir, "rust.zip")]).toString();
    assert.equal(rust.trim(), readFileSync(new URL("../heart-templates/templates/rust/heart.rs", import.meta.url), "utf8").trim());
    const all = await get("/downloads/heart-templates.zip");
    writeFileSync(join(dir, "all.zip"), all.buf);
    const n = execFileSync("python3", ["-I", "-c", "import sys,zipfile;z=zipfile.ZipFile(sys.argv[1]);assert z.testzip() is None;print(len(z.namelist()))", join(dir, "all.zip")]).toString();
    assert.ok(Number(n) > 50);
    assert.equal(JSON.parse((await get("/downloads/catalog.json")).text).release, catalog.release);
    assert.equal((await get("/downloads/heart-cobol.zip")).status, 404);
    assert.equal((await get("/downloads/manifest.json")).status, 404, "only files in the manifest are served");
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test("each red-team episode archive in redteam/results is listed on /downloads and served from B2 with its SHA-256", async () => {
  const dir = new URL("../redteam/results/", import.meta.url);
  let names = [];
  try { names = readdirSync(dir).filter((n) => /^redteam-episodes-.+\.tar\.gz$/.test(n)); } catch {}
  if (!names.length) return;                         // forGithub carries no archive (too large for a repository)
  const page = (await get("/downloads")).text;
  for (const n of names) {
    const sha256 = readFileSync(new URL(`${n}.sha256`, dir), "utf8").trim().split(/\s+/)[0];
    assert.ok(page.includes(`href="/downloads/${n}"`) && page.includes(sha256), n);
    const r = await get(`/downloads/${n}`);
    assert.equal(r.status, 200);
    assert.equal(createHash("sha256").update(r.buf).digest("hex"), sha256);
  }
});

test("the Rust HEART Core downloads from B2 as its whole source tree, without build output or local state", async () => {
  const page = (await get("/downloads")).text;
  const href = page.match(/href="(\/downloads\/heart-core-rs-[^"]+\.zip)"/)[1];
  const r = await get(href);
  assert.equal(r.status, 200);
  const dir = mkdtempSync(join(tmpdir(), "heart-core-"));
  try {
    writeFileSync(join(dir, "core.zip"), r.buf);
    const names = execFileSync("python3", ["-I", "-c", "import sys,zipfile;z=zipfile.ZipFile(sys.argv[1]);assert z.testzip() is None;print('\\n'.join(z.namelist()))", join(dir, "core.zip")]).toString().trim().split("\n");
    const top = names[0].split("/")[0];
    for (const f of ["Cargo.toml", "Cargo.lock", "README.md", "LICENSE-APACHE", "LICENSE-MIT", "crates/heartd/src/crypto.rs"]) assert.ok(names.includes(`${top}/${f}`), f);
    assert.ok(!names.some((n) => /\/target\/|__pycache__|\.pyc$|results\.local\.json/.test(n)));
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
  assert.ok((await get("/downloads/heart-core-rs.zip")).buf.equals(r.buf));
  assert.equal((await get("/heart-core-rs/README.md")).status, 200, "its documents are pages on the site");
});

test("versions: v1.123 < v1.444 < v1.2611 < v2.0001, and core 0.2.0 < 0.10.0", () => {
  const v = ["v1.444", "v2.0001", "V1.123", "v1.2611"].sort(compareVersions);
  assert.deepEqual(v, ["V1.123", "v1.444", "v1.2611", "v2.0001"]);
  assert.ok(compareVersions("0.10.0", "0.2.0") > 0);
});

test("every version stays: a new release becomes the default, older ones stay downloadable, and HEART 2 does not hide HEART 1", async () => {
  const bucket = "versions-test";
  const relabel = (b, release, core) => ({
    ...b, release, coreVersion: core,
    templates: b.templates.map((t) => ({ info: { ...t.info, id: t.info.id.replace(b.release, release), version: release },
      file: { ...t.file, name: t.file.name.replace(b.release, release), data: Buffer.concat([t.file.data, Buffer.from(release)]) } })),
    all: { ...b.all, name: b.all.name.replace(b.release, release) },
    catalog: { ...b.catalog, name: b.catalog.name.replace(b.release, release) },
    core: { ...b.core, name: b.core.name.replace(b.coreVersion, core) },
    paper: null,
  });
  const fix = (b) => { for (const f of [b.all, b.catalog, b.core, ...b.templates.map((t) => t.file)]) f.sha1 = createHash("sha1").update(f.data).digest("hex"); return b; };
  let r = publish(bucket, built);
  r = publish(bucket, fix(relabel(built, "v2.0001", "9.0.0")), r.manifest, { now: new Date("2031-01-01") });
  r = publish(bucket, fix(relabel(built, "v1.2702", "8.0.0")), r.manifest, { now: new Date("2031-02-01") });   // a v1 fix after v2
  assert.deepEqual(r.manifest.releases.map((x) => x.release), ["v2.0001", "v1.2702", built.release]);
  assert.deepEqual(r.manifest.core.map((x) => x.version), ["9.0.0", "8.0.0", built.coreVersion]);
  const e = { ...env, B2_BUCKET_NAME: bucket };
  const g = async (path) => {
    const res = await worker.fetch(new Request(SITE + path, { headers: { "CF-Connecting-IP": "10.0.0.2" } }), e);
    return { status: res.status, headers: res.headers, buf: Buffer.from(await res.arrayBuffer()) };
  };
  const page = (await g("/downloads")).buf.toString();
  assert.match(page, /<h2>HEART 2 templates, v2\.0001<\/h2>/);
  assert.match(page, /<h2>HEART 1 templates, v1\.2702<\/h2>/, "the newest HEART 1 release keeps its own section");
  assert.match(page, /Older versions/); assert.ok(page.includes(`Templates ${built.release}`)); assert.match(page, /HEART Core 8\.0\.0/);
  assert.match((await g("/downloads/heart-rust.zip")).headers.get("Content-Disposition"), /heart-rust-v2\.0001\.zip/, "the short name is the newest");
  assert.equal((await g(`/downloads/heart-rust-${built.release}.zip`)).status, 200, "the first release is still there");
  assert.equal((await g("/downloads/heart-rust-v1.2702.zip")).status, 200);
  assert.equal((await g(`/downloads/heart-core-rs-${built.coreVersion}.zip`)).status, 200);
  assert.match((await g("/downloads/heart-core-rs.zip")).headers.get("Content-Disposition"), /heart-core-rs-9\.0\.0\.zip/);

  const changed = fix(relabel(built, built.release, built.coreVersion));
  const clash = mergeManifest(r.manifest, changed);
  assert.ok(clash.conflicts.length > 0, "a published version cannot be changed");
  assert.equal(clash.uploads.length, 0);
});

test("the paper is kept in B2, every version, and the site shows it only while SHOW_PAPER is on", async () => {
  assert.ok(first.manifest.papers.length === 1 && b2.has(BUCKET, first.manifest.papers[0].file.name), "the paper is in the bucket");
  assert.match(first.manifest.papers[0].file.name, /^paper\/HEART-Embedded-Systems-Paper-\d{4}-\d{2}-\d{2}(\.\d+)?\.pdf$/);
  assert.equal(publish(BUCKET, built, first.manifest).uploads.length, 0, "publishing the same paper again adds nothing");
  const shown = /const SHOW_PAPER = true;/.test(readFileSync(new URL("./build.mjs", import.meta.url), "utf8"));
  const pdf = await get("/paper.pdf");
  if (shown) {
    assert.equal(pdf.status, 200);
    assert.equal(pdf.headers.get("content-type"), "application/pdf");
    assert.equal(pdf.buf.subarray(0, 5).toString(), "%PDF-");
    assert.equal((await get(`/${first.manifest.papers[0].file.name}`)).status, 200);
    assert.match((await get("/")).text, /Read the paper/);
  } else {
    assert.equal(pdf.status, 404);
    assert.equal((await get(`/${first.manifest.papers[0].file.name}`)).status, 404);
    assert.doesNotMatch((await get("/")).text, /paper/i);
    assert.doesNotMatch((await get("/downloads")).text, /paper/i);
  }
});

test("if B2 cannot be reached, pages still work and downloads say so", async () => {
  const e = { ...env, B2_BUCKET_NAME: "no-such-bucket" };
  const g = async (path) => { const res = await worker.fetch(new Request(SITE + path), e); return { status: res.status, text: await res.text() }; };
  assert.equal((await g("/")).status, 200);
  assert.equal((await g("/downloads")).status, 503);
  assert.equal((await g("/downloads/heart-rust.zip")).status, 500);
  assert.equal((await g("/spec")).status, 200);
});

test("the logo: favicons, the round logo at the top left of every page, and the beating heart on the right of the home page", async () => {
  for (const [path, type, magic] of [["/favicon.ico", "image/x-icon", "0000010003"], ["/favicon-32.png", "image/png", "89504e47"],
    ["/apple-touch-icon.png", "image/png", "89504e47"], ["/icon-192.png", "image/png", "89504e47"],
    ["/logo/heart.png", "image/png", "89504e47"], ["/logo/beat-base.webp", "image/webp", "52494646"],
    ["/logo/beat-heart.webp", "image/webp", "52494646"], ["/logo/beat-traces.webp", "image/webp", "52494646"]]) {
    const r = await get(path);
    assert.equal(r.status, 200, path); assert.equal(r.headers.get("Content-Type"), type);
    assert.ok(r.buf.toString("hex").startsWith(magic), `${path} is a real ${type}`);
  }
  const home = (await get("/")).text;
  assert.match(home, /<link rel="icon" href="\/favicon\.ico"/);
  assert.match(home, /<link rel="apple-touch-icon" href="\/apple-touch-icon\.png">/);
  const brand = home.slice(home.indexOf('<a class="brand"'), home.indexOf("</a>", home.indexOf('<a class="brand"')));
  assert.match(brand, /<img src="\/logo\/heart\.png"/, "the logo is at the top left, linking home");
  assert.match((await get("/downloads")).text, /<a class="brand" href="\/"><img src="\/logo\/heart\.png"/, "on every page");
  const hero = home.slice(home.indexOf('<section class="hero">'), home.indexOf("</section>"));
  const side = hero.slice(hero.indexOf('<div class="hero-side">'));
  for (const layer of ["beat-base", "beat-traces", "beat-heart"]) assert.match(side, new RegExp(`src="/logo/${layer}\\.webp"`), layer);
  assert.match(side, /class="beat" role="img" aria-label="The HEART-CORTEX logo, its heart beating"/);
  assert.match(home, /@keyframes lubdub/); assert.match(home, /@media \(prefers-reduced-motion:reduce\)\{\.beat \.heart,\.beat \.traces\{animation:none\}\}/);
  assert.ok(hero.indexOf('class="hero-text"') < hero.indexOf('class="hero-side"'), "text on the left, the heart on the right");
  assert.doesNotMatch(home.slice(home.indexOf('<div class="right">'), home.indexOf("</header>")), /beat-|heart-pulse/, "nothing beating in the header");
});

test("robots.txt, the Monitor's own home, and not-found", async () => {
  assert.match((await get("/robots.txt")).text, /Disallow: \/device\//);
  assert.match((await get("/monitor")).text, /See how your devices are doing/);
  assert.equal((await get("/spec/../heart-monitor/src/worker.src.js")).status, 404);
  assert.equal((await get("/nothing-here")).status, 404);
  assert.equal((await get("/devices")).status, 303);
});

test("Markdown cannot smuggle in markup or script links", async () => {
  const r = await get("/spec/1.1/HEART-Core-Standard-1.0.md");
  assert.doesNotMatch(r.text, /<script|javascript:/i);
});

test("--only=paper publishes a new paper and leaves new template and Core versions unpublished", () => {
  const rel = "v1.9999", core = "9.9.8", ren = (f, from, to) => ({ ...f, name: f.name.replace(from, to) });
  const next = { ...built, release: rel, coreVersion: core,
    templates: built.templates.map((t) => ({ info: { ...t.info, version: rel }, file: ren(t.file, built.release, rel) })),
    all: ren(built.all, built.release, rel), catalog: ren(built.catalog, built.release, rel), core: ren(built.core, built.coreVersion, core) };
  const paper = Buffer.concat([built.paper.data, Buffer.from("\n% changed")]);
  next.paper = { ...built.paper, data: paper, sha1: createHash("sha1").update(paper).digest("hex") };
  const r = mergeManifest(first.manifest, next, { only: new Set(["paper"]) });
  assert.deepEqual(r.uploads.map((f) => f.name.split("-")[0]), ["paper/HEART"], "only the paper is uploaded");
  assert.deepEqual(r.manifest.releases.map((x) => x.release), first.manifest.releases.map((x) => x.release));
  assert.deepEqual(r.manifest.core.map((x) => x.version), first.manifest.core.map((x) => x.version));
  assert.equal(r.manifest.papers.length, first.manifest.papers.length + 1);
  assert.equal(r.manifest.latest.paper, r.manifest.papers[0].version);
});

test("demo simulated devices: a Monitor tab, live pages that refresh with no scripts, and what is inside", async () => {
  const real = Date.now;
  try {
    const hour = Math.floor(real() / 3600e3) * 3600e3;
    Date.now = () => hour + 43 * 60e3;                       // minute 43 of the pacemaker's story: loss of capture
    const list = await get("/monitor/demos");
    assert.equal(list.status, 200);
    assert.equal(list.headers.get("Refresh"), "10");
    assert.match(list.text, /Demo simulated devices/);
    assert.match(list.text, /href="\/monitor\/demos\/pacemaker"/);
    assert.match(list.text, /Now do it for your own device<\/strong> and monitor it here/);
    assert.doesNotMatch(list.text, /<script/i, "demo pages run no scripts");
    const live = await get("/monitor/demos/pacemaker");
    assert.equal(live.status, 200);
    assert.match(live.text, /st failing/, "the story's critical fault shows as failing");
    assert.match(live.text, /system\.main-function-lost/);
    assert.match(live.text, /What stays on the device/);
    assert.match(live.text, /<svg /, "small charts are inline SVG");
    Date.now = () => hour + 2 * 60e3;                        // a quiet minute
    assert.match((await get("/monitor/demos/pacemaker")).text, /st healthy/);
    Date.now = () => hour + 15 * 60e3;                       // the transmitter link is down: no reports
    assert.match((await get("/monitor/demos/pacemaker")).text, /silent: Flatline/);
    const inside = await get("/monitor/demos/pacemaker/inside");
    assert.equal(inside.status, 200);
    assert.match(inside.text, /class Heart:/, "the source is shown");
    assert.match(inside.text, /HEART-Part-6-Human-Control-and-Safety-1\.0\.md/, "with the specifications it follows");
    assert.match(inside.text, /How the code is built/);
    const py = await get("/pacemakerSimulator/pacemakerSimulator.py");
    assert.equal(py.status, 200);
    assert.match(py.headers.get("Content-Type"), /text\/plain/);
    assert.equal((await get("/monitor/demos/nothing-here")).status, 404);
    assert.match((await get("/monitor")).text, /class="tabs"/, "the Monitor page has the tabs");
  } finally {
    Date.now = real;
  }
});

test("demo simulated devices: every device has a card, a live page with its story's faults, and what is inside", async () => {
  const real = Date.now;
  const escHtml = (s) => s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  // slug, folder, file, a minute of its story with a fault open, that fault's code, the status badge then, and whether it changes things
  const devices = [
    ["pacemaker", "pacemakerSimulator", "pacemakerSimulator.py", 30, "sensors.out-of-range", "degraded", false],
    ["birdhouse", "birdhouseSimulator", "birdhouseSimulator.py", 6, "storage.full", "failing", true],
    ["thermostat", "thermostatSimulator", "thermostatSimulator.py", 34, "system.main-function-lost", "failing", true],
    ["greenhouse", "greenhouseSimulator", "greenhouseSimulator.py", 32, "actuators.not-responding", "degraded", true],
    ["online-shop", "onlineShopSimulator", "onlineShopSimulator.py", 18, "software.crash-loop", "degraded", true],
    ["pump-station", "pumpStationSimulator", "pumpStationSimulator.py", 36, "system.main-function-lost", "failing", false],
    ["ev-charger", "evChargerSimulator", "evChargerSimulator.py", 10, "performance.too-hot", "degraded", false],
    ["printer-3d", "printer3dSimulator", "printer3dSimulator.py", 35, "system.main-function-lost", "failing", false],
  ];
  try {
    const hour = Math.floor(real() / 3600e3) * 3600e3;
    Date.now = () => hour + 59.5 * 60e3;                      // late in the hour: every device's Action log has entries
    const list = await get("/monitor/demos");
    assert.equal(list.status, 200);
    assert.doesNotMatch(list.text, /<script/i);
    for (const [slug, folder, file, minute, code, status, changes] of devices) {
      assert.match(list.text, new RegExp(`href="/monitor/demos/${slug}"`), `${slug}: a card on the list`);
      assert.match(list.text, new RegExp(`href="/monitor/demos/${slug}/inside"`), `${slug}: a link inside`);
      const late = await get(`/monitor/demos/${slug}`);
      assert.equal(late.status, 200, slug);
      assert.doesNotMatch(late.text, /<script/i, `${slug}: no scripts`);
      if (changes) {
        assert.match(late.text, /What it changed, and who decided/, `${slug}: its Action log`);
        assert.match(late.text, /A replay: the Action log of its one-hour story/, `${slug}: shown as a replay`);
      } else assert.doesNotMatch(late.text, /What it changed, and who decided/, `${slug}: monitoring only`);
      Date.now = () => hour + minute * 60e3 + 30e3;           // half a minute into a staged fault
      const live = await get(`/monitor/demos/${slug}`);
      assert.equal(live.status, 200, slug);
      assert.equal(live.headers.get("Refresh"), "10");
      assert.match(live.text, new RegExp(`class="st ${status}"`), `${slug}: ${status} at minute ${minute}`);
      assert.match(live.text, new RegExp(`<code>${code.replace(".", "\\.")}</code><br>[^]*?<strong>open</strong>`), `${slug}: ${code} open at minute ${minute}`);
      assert.match(live.text, /What stays on the device/);
      assert.doesNotMatch(live.text, /<script/i, `${slug}: no scripts`);
      const inside = await get(`/monitor/demos/${slug}/inside`);
      assert.equal(inside.status, 200, `${slug}: inside`);
      assert.doesNotMatch(inside.text, /<script/i, `${slug}: inside, no scripts`);
      const src = readFileSync(new URL(`../${folder}/${file}`, import.meta.url), "utf8");
      const line = src.split("\n").find((l) => l.startsWith("NAME = "));
      assert.ok(inside.text.includes(escHtml(line)), `${slug}: shows its own ${file}`);
      assert.match(inside.text, /<h2[^>]*>6\. How the code is built/, `${slug}: its README's "How the code is built"`);
      assert.match(inside.text, new RegExp(`href="/${folder}/${file}" download`), `${slug}: a download`);
      assert.equal((await get(`/${folder}/${file}`)).status, 200, `${slug}: the file downloads`);
      Date.now = () => hour + 59.5 * 60e3;
    }
    Date.now = () => hour + 46 * 60e3;                        // the birdhouse's Wi-Fi is down: no reports
    assert.match((await get("/monitor/demos/birdhouse")).text, /silent: Flatline/);
    Date.now = () => hour + 25 * 60e3;                        // the birdhouse's refusal for cooldown is in its log
    assert.match((await get("/monitor/demos/birdhouse")).text, /only 150 s since the last automatic change: cooldownSec is 300/);
    Date.now = () => hour + 7 * 60e3;                         // the thermostat's setpoint change waits for the button
    assert.match((await get("/monitor/demos/thermostat")).text, /awaiting-approval: the display shows a code/);
    Date.now = () => hour + 9 * 60e3;                         // then a person pressed it
    assert.match((await get("/monitor/demos/thermostat")).text, /a person pressed the thermostat&#39;s button \(device-button\)/);
    // An AI's suggestion is never approved by the button (Part 6, HC 6.3.6(2)(d)): the owner's app, over its digest.
    Date.now = () => hour + 31 * 60e3;
    assert.match((await get("/monitor/demos/thermostat")).text, /a press of the thermostat&#39;s button never approves an AI&#39;s suggestion/);
    Date.now = () => hour + 45 * 60e3;
    const th = (await get("/monitor/demos/thermostat")).text;
    assert.match(th, /approved by the owner in the HEART app, with a passkey over the Action&#39;s digest \(webauthn\)/);
    assert.equal((th.match(/device-button/g) || []).length, 1, "thermostat: device-button only for the owner's own setpoint change");
    Date.now = () => hour + 6 * 60e3;
    assert.match((await get("/monitor/demos/greenhouse")).text, /approved by the owner in the HEART app, with a passkey over the digest \(webauthn\): the Trial starts/);
    Date.now = () => hour + 59 * 60e3;
    const gh = (await get("/monitor/demos/greenhouse")).text;
    assert.doesNotMatch(gh, /device-button/, "greenhouse: the brain's Proposal is never approved by the button");
    assert.match(gh, /kept: the soil is back/); assert.match(gh, /undone: the stored previous value/); assert.match(gh, /proposed: it never runs/);
    const shop = (await get("/monitor/demos/online-shop")).text;
    assert.match(shop, /denied: maxPerDay/); assert.match(shop, /refused 403 capability-not-allowed/);
  } finally {
    Date.now = real;
  }
});

test("demo: the dog collar shows its faults, its gated changes, and keeps where the dog is off the 'receives' side", async () => {
  const real = Date.now;
  try {
    const hour = Math.floor(real() / 3600e3) * 3600e3;
    Date.now = () => hour + 27 * 60e3;                         // the hot car: the collar's own fault
    const live = await get("/monitor/demos/dog-collar");
    assert.equal(live.status, 200);
    assert.match(live.text, /performance\.too-hot/);
    const receives = live.text.slice(live.text.indexOf("What HEART Hub receives"), live.text.indexOf("What stays on the device"));
    assert.doesNotMatch(receives, /Distance from home|safe zone|Lost mode/i, "no location on the public side");
    Date.now = () => hour + 12 * 60e3;                         // lost mode, a wander, a waiting LED change
    const wander = (await get("/monitor/demos/dog-collar")).text;
    assert.match(wander, /never an alert/);
    assert.match(wander, /waiting for the owner&#39;s confirmation|waiting for the owner's confirmation/);
    assert.doesNotMatch(wander, /<script/i);
    const inside = await get("/monitor/demos/dog-collar/inside");
    assert.equal(inside.status, 200);
    assert.match(inside.text, /dogCollarSimulator\.py/);
  } finally {
    Date.now = real;
  }
});

test("demo: the warehouse robot shows control authority, and keeps who holds control off the 'receives' side", async () => {
  const real = Date.now;
  try {
    const hour = Math.floor(real() / 3600e3) * 3600e3;
    Date.now = () => hour + 21.7 * 60e3;                       // the lease ran out: the robot holds
    const live = await get("/monitor/demos/warehouse-robot");
    assert.equal(live.status, 200);
    assert.match(live.text, /connectivity\.control-lost/);
    assert.match(live.text, /not-control-holder/);
    const receives = live.text.slice(live.text.indexOf("What HEART Hub receives"), live.text.indexOf("What stays on the device"));
    assert.doesNotMatch(receives, /operator-4|Person nearby/i, "no holder or person on the public side");
    const inside = await get("/monitor/demos/warehouse-robot/inside");
    assert.equal(inside.status, 200);
    assert.match(inside.text, /warehouseRobotSimulator\.py/);
    Date.now = () => hour + 41.8 * 60e3;                       // the two-person lift, armed then fired
    const lift = (await get("/monitor/demos/warehouse-robot")).text;
    assert.match(lift, /only the second approver fires/);
    assert.match(lift, /never automatic/);
  } finally {
    Date.now = real;
  }
});

test("demo: the rover is silent between passes, reports its faults at the next pass, and keeps who commands it off the 'receives' side", async () => {
  const real = Date.now;
  try {
    const hour = Math.floor(real() / 3600e3) * 3600e3;
    Date.now = () => hour + 25 * 60e3;                         // between passes: HEART Hub hears nothing
    assert.match((await get("/monitor/demos/rover")).text, /silent: Flatline/);
    Date.now = () => hour + 38 * 60e3;                         // pass 2: the fault from the time out of contact
    const live = await get("/monitor/demos/rover");
    assert.equal(live.status, 200);
    assert.match(live.text, /system\.main-function-lost/);
    assert.match(live.text, /409 expired/);
    assert.match(live.text, /pre-approved step/);
    const receives = live.text.slice(live.text.indexOf("What HEART Hub receives"), live.text.indexOf("What stays on the device"));
    assert.doesNotMatch(receives, /flight director|rock-1|radio-b|outcrop/i, "no holder, place or unit on the public side");
    const inside = await get("/monitor/demos/rover/inside");
    assert.equal(inside.status, 200);
    assert.match(inside.text, /roverSimulator\.py/);
  } finally {
    Date.now = real;
  }
});

test("big files come from B2 at their usual addresses, and the Worker stays small", async () => {
  const vec = await get("/spec/1.1/tools/killswitch/vectors.json");
  assert.equal(vec.status, 200);
  assert.match(vec.headers.get("Content-Type"), /^application\/json/);
  assert.equal(vec.buf.length, readFileSync(new URL("../specification_heartcortex/Version1/tools/killswitch/vectors.json", import.meta.url)).length);
  assert.ok(JSON.parse(vec.text));
  const img = await get("/docs/img/11-ask-ai-answer.webp");
  assert.equal(img.status, 200);
  assert.equal(img.buf.subarray(0, 4).toString("hex"), "52494646");
  // The killswitch folder still lists vectors.json, and its README's link to it is kept.
  const folder = await get("/spec/1.1/tools/killswitch/");
  assert.match(folder.text, /href="\/spec\/1\.1\/tools\/killswitch\/vectors\.json"/);
  // Each B2 name carries the file's SHA-1, so a stored file never changes.
  for (const f of siteB2) assert.match(f.name, new RegExp(`^site/${f.sha1}/[^/]+$`), f.name);
  const code = readFileSync(new URL("../FrontEnd/worker.js", import.meta.url), "utf8");
  assert.ok(!code.includes('"spec/1.1/tools/killswitch/vectors.json":"'), "vectors.json is inlined again");
  // A file missing from B2 is a clean error, not a crash.
  const e = { ...env, B2_BUCKET_NAME: "empty-bucket" };
  const r = await worker.fetch(new Request(SITE + "/docs/img/11-ask-ai-answer.webp?x=1", { headers: { "CF-Connecting-IP": "10.0.0.2" } }), e);
  assert.equal(r.status, 500);
});

test("documents come from B2: shown as pages, raw on ?raw, a clean page when B2 is down, and the Worker stays small", async () => {
  const doc = await get("/guides/Birdhouse-Camera.md");
  assert.equal(doc.status, 200);
  assert.match(doc.text, /<article class="md">/);
  const raw = await get("/guides/Birdhouse-Camera.md?raw=1");
  assert.equal(raw.status, 200);
  assert.match(raw.headers.get("Content-Type"), /^text\/markdown/);
  assert.equal(raw.text, readFileSync(new URL("../guides/Birdhouse-Camera.md", import.meta.url), "utf8"));
  const schema = await get("/schemas/1.0/reason-request.schema.json");
  assert.equal(schema.status, 200);
  assert.equal(schema.headers.get("Content-Type"), "application/schema+json");
  assert.equal(schema.headers.get("Access-Control-Allow-Origin"), "*");
  const py = await get("/dogCollarSimulator/dogCollarSimulator.py");
  assert.equal(py.status, 200);
  assert.match(py.headers.get("Content-Type"), /^text\/plain/);
  // The Documentation page still names every document by its title, with no call to B2.
  const before = b2.calls.download;
  const index = await get("/docs");
  assert.equal(index.status, 200);
  assert.match(index.text, /Birdhouse/);
  assert.equal(b2.calls.download, before, "the Documentation page read from B2");
  // B2 down (a bucket with nothing in it): a page that says to try again, not a crash.
  const e = { ...env, B2_BUCKET_NAME: "empty-bucket" };
  const down = await worker.fetch(new Request(SITE + "/guides/Water-Pump-Station.md", { headers: { "CF-Connecting-IP": "10.0.0.3" } }), e);
  assert.equal(down.status, 503);
  assert.match(await down.text(), /Try again in a minute/);
  // The size guard: the Worker must stay well under Cloudflare's 3 MB (gzipped) free-plan limit.
  const { gzipSync } = await import("node:zlib");
  const gz = gzipSync(readFileSync(new URL("../FrontEnd/worker.js", import.meta.url))).length;
  assert.ok(gz < 1536 * 1024, `FrontEnd/worker.js is ${Math.round(gz / 1024)} KB gzipped: move more files to B2 (website/build.mjs)`);
});

test("/heart-api and /heart-api/ open the HEART API's README", async () => {
  for (const p of ["/heart-api", "/heart-api/"]) {
    const r = await get(p);
    assert.equal(r.status, 303, p);
    assert.equal(r.headers.get("Location"), "/heart-api/README.md");
  }
  const readme = await get("/heart-api/README.md");
  assert.equal(readme.status, 200);
  assert.match(readme.text, /<article class="md">/);
  // The gateway is published only as worker-api-public-dist.js (worker-api.js after make-public-dist.mjs's check).
  const dist = await get("/heart-api/worker-api-public-dist.js");
  assert.equal(dist.status, 200);
  assert.match(dist.text, /^\/\/ ==== worker-api-public-dist\.js/);
  const sum = await get("/heart-api/worker-api-public-dist.js.sha256");
  assert.equal(sum.status, 200);
  assert.equal(sum.text.split(/\s+/)[0], createHash("sha256").update(dist.text).digest("hex"));
  assert.notEqual((await get("/heart-api/worker-api.js")).status, 200);
});

// ---- HEART-CORTEX 1.0 and 1.1 side by side (release of 1.1, 9 Dec 2026)

// The published 1.0 standard, read-only: the frozen 1.0 repository beside this tree, or HEART_SPEC_1_0.
const SPEC10 = process.env.HEART_SPEC_1_0 ? `${process.env.HEART_SPEC_1_0.replace(/\/$/, "")}/` : fileURLToPath(new URL("../../forGithub/specification_heartcortex/Version1/", import.meta.url));
const SPEC11 = fileURLToPath(new URL("../specification_heartcortex/Version1/", import.meta.url));
const filesUnder = (base, dir = "") => readdirSync(join(base, dir), { withFileTypes: true }).flatMap((e) =>
  /^(__pycache__|node_modules|target|\.git|\.venv)$/.test(e.name) || e.name.endsWith(".pyc") ? [] : e.isDirectory() ? filesUnder(base, dir ? `${dir}/${e.name}` : e.name) : [dir ? `${dir}/${e.name}` : e.name]);

test("versions: every file of 1.0 and of 1.1 is served at /spec/<version>/, byte for byte as in its repository", async () => {
  for (const [v, base] of [["1.0", SPEC10], ["1.1", SPEC11]]) {
    const list = filesUnder(base);
    assert.ok(list.length > (v === "1.0" ? 200 : 300), `${v}: ${list.length} files`);
    for (const f of list) {
      const r = await get(`/spec/${v}/${f}${f.endsWith(".md") ? "?raw=1" : ""}`);
      assert.equal(r.status, 200, `${v}/${f}`);
      assert.ok(r.buf.equals(readFileSync(join(base, f))), `/spec/${v}/${f} differs from the repository`);
    }
  }
  assert.ok(readFileSync(join(SPEC11, "HC-RULES.md")).length > 0);
  const rules = await get("/spec/1.1/HC-RULES.md");
  assert.equal(rules.status, 200); assert.match(rules.text, /<h1 id="[^"]*">HEART-CORTEX rules: the HC register/);
  assert.equal((await get("/spec/1.0/HC-RULES.md")).status, 404, "1.0 had no HC register");
  assert.equal((await get("/spec/1.2/README.md")).status, 404);
});

test("versions: each document of the standard says which version it is, and links to the same document in the other one", async () => {
  const docs10 = [...(await get("/spec/1.0")).text.matchAll(/href="\/spec\/1\.0\/([^"]+\.md)"/g)].map((m) => m[1]);
  const docs11 = [...(await get("/spec")).text.matchAll(/href="\/spec\/1\.1\/([^"]+\.md)"/g)].map((m) => m[1]);
  assert.ok(docs10.length >= 25 && docs11.length > docs10.length, `${docs10.length} and ${docs11.length} documents`);
  assert.ok(!(await get("/spec/1.0")).text.includes('href="/spec/1.1/HEART-Agents-1.1.md"'), "the 1.0 index lists only 1.0");
  for (const f of new Set([...docs10, ...docs11])) {
    for (const v of ["1.0", "1.1"]) {
      const has = existsSync(join(v === "1.0" ? SPEC10 : SPEC11, f)), r = await get(`/spec/${v}/${f}`);
      if (!has) { assert.equal(r.status, 404, `${v}/${f}`); continue; }
      assert.equal(r.status, 200, `${v}/${f}`);
      const bar = (r.text.match(/<div class="verbar[^"]*">[\s\S]*?<\/div>/) || [""])[0];
      assert.match(bar, new RegExp(`<b>HEART-CORTEX ${v.replace(".", "\\.")} Candidate</b> ${v === "1.1" ? "current" : "an earlier version, exactly as published"}`), `${v}/${f}: its version`);
      const other = v === "1.0" ? "1.1" : "1.0", otherHas = existsSync(join(other === "1.0" ? SPEC10 : SPEC11, f));
      if (otherHas) assert.ok(bar.includes(`href="/spec/${other}/${f}"`), `${v}/${f}: the switch to ${other}`);
      else assert.match(bar, /New in 1\.1: not in <a href="\/spec\/1\.0">HEART-CORTEX 1\.0 Candidate<\/a>/, `${v}/${f}: new in 1.1`);
      assert.ok(bar.includes('href="/spec/1.1/HEART-Start-Here.md#changes-from-10-informative"'), `${v}/${f}: Changes from 1.0`);
      if (v === "1.0") assert.match(r.text, /<title>[^<]*\(HEART-CORTEX 1\.0 Candidate\) · HEART-CORTEX<\/title>/, `${v}/${f}: the title says 1.0`);
    }
  }
  // The changes section the switch links to is there.
  assert.match((await get("/spec/1.1/HEART-Start-Here.md")).text, /<h2 id="changes-from-10-informative">Changes from 1\.0/);
  // 1.0's reading tracks lead to 1.0's own track pages.
  const t10 = (await get("/spec/1.0")).text;
  for (const n of [1, 2, 3]) assert.ok(t10.includes(`href="/spec/1.0/HEART-Track-${n}.md"`) && t10.includes(`href="/spec/1.0?track=${n}"`), `1.0 track ${n}`);
  assert.match((await get("/spec/1.0?track=1")).text, /<h1>Track 1, the documents \(HEART-CORTEX 1\.0 Candidate\)<\/h1>/);
  assert.match((await get("/spec/1.0/KILL-SWITCH-TRACEABILITY.md")).text, /Every MUST of the kill switch/, "1.0 keeps its own track line");
});

test("versions: the old /spec/<file> addresses lead to the current version, with their query, and /start opens 1.1", async () => {
  for (const [from, to] of [["/spec/HEART-Part-1-Basics-1.0.md", "/spec/1.1/HEART-Part-1-Basics-1.0.md"], ["/spec/HEART-API-Standard-1.0.md?raw=1", "/spec/1.1/HEART-API-Standard-1.0.md?raw=1"],
    ["/spec/HC-RULES.md", "/spec/1.1/HC-RULES.md"], ["/spec/README.md", "/spec/1.1/README.md"], ["/spec/openapi/heart-api-1.0.yaml", "/spec/1.1/openapi/heart-api-1.0.yaml"],
    ["/spec/fault-codes/1.0/fault-codes.json", "/spec/1.1/fault-codes/1.0/fault-codes.json"], ["/spec/schemas/1.0/card.schema.json", "/spec/1.1/schemas/1.0/card.schema.json"],
    ["/spec/tools/killswitch", "/spec/1.1/tools/killswitch"], ["/spec/HEART-Track-2.md?x=1", "/spec/1.1/HEART-Track-2.md?x=1"]]) {
    const r = await get(from);
    assert.equal(r.status, 302, from);
    assert.equal(r.headers.get("Location"), to, from);
    assert.equal((await get(to)).status, 200, to);
  }
  assert.equal((await get("/spec/HEART-Nothing-1.0.md")).status, 404);
  const start = await get("/start");
  assert.equal(start.status, 303); assert.equal(start.headers.get("Location"), "/spec/1.1/HEART-Start-Here.md");
  for (const p of ["/spec", "/spec/1.1", "/spec/1.1/"]) assert.match((await get(p)).text, /<b>HEART-CORTEX 1\.1 Candidate<\/b> current/, p);
  assert.match((await get("/spec/1.0/")).text, /<b>HEART-CORTEX 1\.0 Candidate<\/b> an earlier version/);
});

test("versions: schemas 1.0 and 1.1 at their $ids; the 1.0 schemas are the published ones, unchanged", async () => {
  for (const [v, base] of [["1.0", join(SPEC10, "schemas/1.0")], ["1.1", join(SPEC11, "schemas/1.1")]]) {
    const names = readdirSync(base).filter((f) => f.endsWith(".json"));
    assert.ok(names.length >= 50, `${v}: ${names.length}`);
    const index = (await get("/spec")).text;
    for (const n of names) {
      assert.ok(index.includes(`href="/schemas/${v}/${n}"`), `/spec lists ${v}/${n}`);
      const r = await get(`/schemas/${v}/${n}`);
      assert.equal(r.status, 200, `${v}/${n}`);
      assert.equal(r.headers.get("Content-Type"), "application/schema+json");
      assert.ok(r.buf.equals(readFileSync(join(base, n))), `${v}/${n}: the bytes`);
      const id = JSON.parse(r.text).$id;
      if (id) assert.equal(id, `https://heartcortex.ai/schemas/${v}/${n}`, `${v}/${n}: $id`);
    }
  }
  // This tree's schemas/1.0 is the published 1.0, file for file (the build also stops if not).
  const here = readdirSync(join(SPEC11, "schemas/1.0")).sort(), there = readdirSync(join(SPEC10, "schemas/1.0")).sort();
  assert.deepEqual(here, there);
  for (const n of here) assert.ok(readFileSync(join(SPEC11, "schemas/1.0", n)).equals(readFileSync(join(SPEC10, "schemas/1.0", n))), n);
  assert.ok(!(await get("/spec/1.0")).text.includes('href="/schemas/1.1/'), "the 1.0 index lists only 1.0 schemas");
  assert.equal((await get("/schemas/1.1/nope.schema.json")).status, 404);
  assert.equal((await get("/schemas/1.2/card.schema.json")).status, 404);
});

test("versions: problem types of 1.1, with 1.0's meaning where it differs, and 1.0's own list", async () => {
  const cur = (await get("/problems")).text, old = (await get("/problems/1.0")).text;
  assert.match(cur, /href="\/problems\/1\.0"/); assert.match(old, /href="\/problems"/);
  const codes = (t) => [...t.matchAll(/href="\/problems\/([a-z-]+)"><code>/g)].map((m) => m[1]);
  assert.ok(codes(cur).includes("plan-required") && !codes(old).includes("plan-required"));
  for (const c of codes(old)) assert.ok(codes(cur).includes(c), `${c} is still a problem type`);
  const plan = (await get("/problems/plan-required")).text;
  assert.match(plan, /New in HEART-CORTEX 1\.1 Candidate/);
  const inv = (await get("/problems/invalid-request")).text;
  assert.match(inv, /<th>In HEART-CORTEX 1\.0 Candidate<\/th><td>HTTP 400: Body or parameters fail the schema\./);
  assert.doesNotMatch((await get("/problems/not-found")).text, /In HEART-CORTEX 1\.0|New in/, "unchanged: one meaning");
  for (const c of ["not-implemented", "insufficient-clearance"]) assert.equal((await get(`/problems/${c}`)).status, 200, `${c}: cited by the papers`);
});

test("versions: the home page and Documentation say 1.1 is current, with Changes from 1.0 and a link to 1.0", async () => {
  for (const p of ["/", "/docs"]) {
    const t = (await get(p)).text;
    assert.match(t, /Current: HEART-CORTEX 1\.1 Candidate\./, p);
    assert.ok(t.includes('href="/spec/1.1/HEART-Start-Here.md#changes-from-10-informative"'), `${p}: Changes from 1.0`);
    assert.ok(t.includes('href="/spec/1.0"'), `${p}: the 1.0 standard`);
  }
});

test("pre-rendered: no page renders a document's Markdown when asked for it; big files go into the page as stored bytes", async () => {
  // website/build.mjs renders every document and escapes every demo program; a page adds only its bars. Any Markdown a
  // page still renders on a request (a demo's README sections) must stay small. Measured CPU: node --expose-gc website/measure-cpu.mjs
  const LIMIT = 16 * 1024;
  const pages = new Set(["/", "/spec", "/spec/1.0", "/docs", "/problems", "/problems/1.0", "/faults", "/monitor/demos"]);
  for (const p of ["/spec", "/spec/1.0", "/docs", "/monitor/demos"]) for (const [, h] of (await get(p)).text.matchAll(/href="(\/[^"#?]+)"/g)) if (/\.md$|^\/monitor\/demos\/[a-z0-9-]+(\/inside)?$/.test(h)) pages.add(h);
  assert.ok(pages.size > 120, `${pages.size} pages`);
  const big = [];
  for (const p of pages) {
    await get(p);                                                                   // B2 read and cached first
    globalThis.__heartMarkdownLog = [];
    const r = await get(p);
    const rendered = globalThis.__heartMarkdownLog; delete globalThis.__heartMarkdownLog;
    assert.equal(r.status, 200, p);
    if (/\.md$/.test(p) && rendered.length) big.push(`${p}: a document rendered on request (${rendered.join(", ")} bytes)`);
    for (const n of rendered) if (n > LIMIT) big.push(`${p}: ${n} bytes of Markdown rendered on request`);
  }
  assert.deepEqual(big, []);
  // The same page as rendering it then: HC-RULES.md, with its title, version bar, contents and last rule.
  const rules = (await get("/spec/1.1/HC-RULES.md")).text, md = readFileSync(join(SPEC11, "HC-RULES.md"), "utf8");
  assert.match(rules, /<\/h1><div class="verbar">/);
  assert.match(rules, /<nav class="toc" aria-label="On this page"><b>On this page<\/b><a class="l2" href="#/);
  assert.ok(rules.endsWith("</footer></body></html>") && !rules.includes("\u0000"), "the stored bytes sit inside the page");
  const lastRule = [...md.matchAll(/\*\*(HC [0-9.]+\([0-9a-z()]+\))\*\*/g)].at(-1)[1];
  assert.ok(rules.includes(lastRule), lastRule);
  const inside = (await get("/monitor/demos/greenhouse/inside")).text;
  assert.match(inside, /<pre class="code">#!\/usr\/bin\/env python3|<pre class="code">[^<]*&quot;|<pre class="code">/);
  assert.ok(inside.includes(readFileSync(new URL("../greenhouseSimulator/greenhouseSimulator.py", import.meta.url), "utf8").split("\n").slice(-3).join("\n").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;")), "the whole program, escaped");
});
