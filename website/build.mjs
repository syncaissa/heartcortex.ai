// Builds FrontEnd/worker.js: all of heartcortex.ai in one file, to paste into the Cloudflare dashboard.
// SPDX-License-Identifier: Apache-2.0
//
//   node website/build.mjs
//
// It is the HEART Monitor Worker (heart-monitor/src/worker.src.js) plus the site (website/site.src.js),
// with the site's pages embedded: the standard's documents, schemas, OpenAPI file and tools, the guides, and the
// Rust HEART Core's documents. Rebuild after changing any of them.
// The programs (templates, HEART Core source) and the paper are NOT in this file: they live in the B2 bucket,
// the source of truth for them, with every version ever published. Upload them with website/publish-b2.mjs.
import { readFileSync, writeFileSync, mkdirSync, readdirSync, statSync, existsSync, rmSync } from "node:fs";
import { createHash } from "node:crypto";
import { join, relative, sep } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { TRACK_NAMES, trackLine, tracksOf, TRACK_LINES_1_0 } from "./tracks.mjs";

const ROOT = fileURLToPath(new URL("../", import.meta.url));
// The paper is in B2 but left off the site for now (decided 2026-11-11). Set to true to show it at /paper.pdf
// and on the home and downloads pages again.
const SHOW_PAPER = true;
const OUT = join(ROOT, "FrontEnd", "worker.js");
const read = (p) => readFileSync(join(ROOT, p), "utf8");
const SKIP = /(^|\/)(__pycache__|node_modules|target|\.git|\.venv)(\/|$)|\.pyc$|^heart-core-rs\/(conformance\/results\.local\.json|examples\/pump-station\/state\.(json|tmp))$/;

function walk(dir) {
  const out = [];
  for (const name of readdirSync(join(ROOT, dir))) {
    const rel = `${dir}/${name}`;
    if (SKIP.test(rel)) continue;
    if (statSync(join(ROOT, rel)).isDirectory()) out.push(...walk(rel));
    else out.push(rel);
  }
  return out;
}

// Text files only: a binary file in these folders would be a mistake, so the build stops.
const files = {};
const utf8 = new TextDecoder("utf-8", { fatal: true });
function add(rel, as = rel) {
  let text;
  try { text = utf8.decode(readFileSync(join(ROOT, rel))); }
  catch { throw new Error(`${rel} is not UTF-8 text: remove it or add it as a binary`); }
  if (rel.endsWith(".md")) text = toCurrentSpec(text.replaceAll("specification_heartcortex/Version1/", `spec/${CURRENT}/`));
  files[as] = text;
}
// Both versions of the standard, side by side: /spec/1.1/ (this tree's specification_heartcortex/Version1/, the current
// one) and /spec/1.0/ (the published 1.0, read from the frozen forGithub/ copy, never from this tree). Their files are
// served exactly as they are in the repository (byte-identical): /spec/<version>/ is as deep as
// specification_heartcortex/Version1/, so every relative link in them, also "../../guides/...", works unchanged.
// Links to the standard from the other documents ("specification_heartcortex/Version1/..." and "/spec/<file>") are
// read as links to the current version.
const SPEC_DIR = "specification_heartcortex/Version1";
const CURRENT = "1.1";
const SPEC_VERSIONS = ["1.1", "1.0"];                                  // newest first
// The names the pages give them (owner, 9 Dec 2026: "HEART-CORTEX 1.1 Candidate"; 1.0's documents call it "1.0 Candidate").
const VERSION_LABELS = { "1.1": "1.1 Candidate", "1.0": "1.0 Candidate" };
// HEART_SPEC_1_0: where the published 1.0 standard is (default: ../forGithub/specification_heartcortex/Version1, the
// frozen 1.0 repository beside this tree). A build without it would drop /spec/1.0, so it stops instead.
const SPEC_10_DIR = process.env.HEART_SPEC_1_0 || join(ROOT, "..", "forGithub", SPEC_DIR);
if (!existsSync(join(SPEC_10_DIR, "HEART-Start-Here.md"))) throw new Error(`the published 1.0 standard is not at ${SPEC_10_DIR}: set HEART_SPEC_1_0 to its specification_heartcortex/Version1 folder (git worktree of tag v1.0)`);
const SPEC_SRC = { "1.1": join(ROOT, SPEC_DIR), "1.0": SPEC_10_DIR };
function walkAbs(base, dir = "") {
  return readdirSync(join(base, dir)).flatMap((name) => {
    const rel = dir ? `${dir}/${name}` : name;
    if (SKIP.test(rel)) return [];
    return statSync(join(base, rel)).isDirectory() ? walkAbs(base, rel) : [rel];
  });
}
const specFiles = {};                                                   // version -> its files, relative to its folder
for (const v of SPEC_VERSIONS) {
  specFiles[v] = walkAbs(SPEC_SRC[v]).sort();
  for (const f of specFiles[v]) {
    try { files[`spec/${v}/${f}`] = utf8.decode(readFileSync(join(SPEC_SRC[v], f))); }
    catch { throw new Error(`${v}: ${f} is not UTF-8 text`); }
  }
}
// "/spec/<file>" in a document other than the standard: the current version's file, or 1.0's if only 1.0 has it.
function toCurrentSpec(text) {
  return text.replace(/\]\(\/spec\/(?!1\.\d+\/)([^)#\s]+)/g, (all, f) =>
    files[`spec/${CURRENT}/${f}`] !== undefined ? `](/spec/${CURRENT}/${f}` : files[`spec/1.0/${f}`] !== undefined ? `](/spec/1.0/${f}` : all);
}
for (const f of walk("heart-core-rs")) if (/^heart-core-rs\/([^/]+|docs\/[^/]+)\.md$/.test(f)) add(f);   // its documents only
for (const f of walk("guides")) add(f);
// The HEART API manuals (api.heartcortex.ai). They live beside this repository, in heartcortex-api-access/forGithub-api/,
// and are served under /heart-api/; a build without that folder simply leaves them out.
// It is found beside the main tree (../) or beside this 1.1 tree inside it (../../).
const API_DIR = [join(ROOT, "..", "heartcortex-api-access", "forGithub-api"), join(ROOT, "..", "..", "heartcortex-api-access", "forGithub-api")].find(existsSync) || join(ROOT, "..", "heartcortex-api-access", "forGithub-api");
// What is published: the README, the manuals (docs/), the OpenAPI file, the gateway itself, the clients and the
// product recipes' requests and recorded answers (examples/). Not the tests or package files.
// The gateway is published ONLY as worker-api-public-dist.js (and its .sha256): worker-api.js after the sanity check of
// forGithub-api/make-public-dist.mjs. Never worker-api.js itself, and never a dist file made from an older worker-api.js.
const API_DIST = "worker-api-public-dist.js";
function checkApiDist() {
  const again = `run: node ${join(API_DIR, "make-public-dist.mjs")}`;
  const distPath = join(API_DIR, API_DIST), sumPath = `${distPath}.sha256`;
  if (!existsSync(distPath) || !existsSync(sumPath)) throw new Error(`build: ${API_DIST} or its .sha256 is missing; ${again}`);
  const dist = readFileSync(distPath), src = readFileSync(join(API_DIR, "worker-api.js"));
  const hex = (b) => createHash("sha256").update(b).digest("hex");
  const m = /^\/\/ source worker-api\.js sha256 ([0-9a-f]{64})$/m.exec(utf8.decode(dist.subarray(0, 2000)));
  if (!m) throw new Error(`build: ${API_DIST} has no "source worker-api.js sha256" header line; ${again}`);
  if (m[1] !== hex(src)) throw new Error(`build: ${API_DIST} is stale (its header SHA-256 is not worker-api.js's); ${again}`);
  if (!dist.subarray(dist.length - src.length).equals(src)) throw new Error(`build: ${API_DIST} is not worker-api.js after its header; ${again}`);
  if (readFileSync(sumPath, "utf8").split(/\s+/)[0] !== hex(dist)) throw new Error(`build: ${API_DIST}.sha256 does not match ${API_DIST}; ${again}`);
}
if (existsSync(API_DIR)) {
  checkApiDist();
  const apiWalk = (d) => readdirSync(join(API_DIR, d)).flatMap((n) => statSync(join(API_DIR, d, n)).isDirectory() ? apiWalk(`${d}/${n}`) : [`${d}/${n}`]);
  const apiFiles = ["README.md", "openapi.yaml", API_DIST, `${API_DIST}.sha256`,
    ...["docs", "clients", "examples"].filter((d) => existsSync(join(API_DIR, d))).flatMap(apiWalk)]
    .filter((f) => existsSync(join(API_DIR, f)) && !SKIP.test(f) && /\.(md|ya?ml|js|mjs|py|json|sha256)$/.test(f));
  if (apiFiles.some((f) => /(^|\/)worker-api\.js$/.test(f))) throw new Error("build: worker-api.js must not be published; only " + API_DIST);
  for (const f of apiFiles) { const t = utf8.decode(readFileSync(join(API_DIR, f))); files[`heart-api/${f}`] = f.endsWith(".md") ? toCurrentSpec(t) : t; }
}
// The demo simulators: each <name>Simulator/ folder (shown and downloadable under /monitor/demos).
const SIMULATORS = readdirSync(ROOT).filter((d) => /^[a-z][A-Za-z0-9]*Simulator$/.test(d) && statSync(join(ROOT, d)).isDirectory()).sort();
for (const d of SIMULATORS) for (const f of walk(d)) add(f);
// Run your own HEART Monitor server: its guide and code, readable on the site.
for (const f of walk("ownMonitorServer")) if (!/^ownMonitorServer\/data\//.test(f)) add(f);
// The Documentation section (/docs): the manuals written for it (docs/*.md), and the manuals of the other parts of
// the project. Only these Markdown files are on the site, not the code around them.
// HEART_SKIP_DOCS: a folder under docs/ to leave out of this build (pages still being written), such as real-devices.
for (const f of walk("docs")) if (f.endsWith(".md") && !(process.env.HEART_SKIP_DOCS && f.startsWith(`docs/${process.env.HEART_SKIP_DOCS}/`))) add(f);
// The IoT examples (HEART for IoT): their guide and code, readable on the site.
for (const f of walk("iot-examples")) if (/\.(md|py|ino)$/.test(f)) add(f);
for (const f of ["heart-templates/README.md", "heart-templates/templates/esp32-full/README.md", "heart-monitor/README.md", "heart-rating/README.md",
  "experimentalDocker/README.md", "experimentalDocker/REPLICATE.md", "experimentalDocker/screenshots/README.md"]) add(f);

// The documents, in reading order.
// A document of the standard is named "spec/<version>/<file>"; the groups match "spec/<file>".
const GROUPS = [
  ["Start here: three reading tracks", /^spec\/HEART-(Start-Here|Track-\d)/],
  ["Standard", /^spec\/(README|HEART-Standards-Family|HEART-API-Standard|HEART-Core-Standard|HEART-Part-|HEART-Signal-Tables)/],
  ["New in 1.1", /^spec\/HEART-[A-Za-z-]+-1\.1\.md$/],
  ["Profiles", /^spec\/HEART-(Monitor|Command-Center|Warden)-/],
  ["Kill switch", /^spec\/(HEART-Kill-Switch|KILL-SWITCH-)/],
  ["Security", /^spec\/HEART-(Security-Rules-|Regulatory-)/],
  ["Design notes", /^spec\/HEART-Design-Note-/],
  ["Every rule, by number", /^spec\/HC-RULES\.md$/],
  ["HEART Core, the reference runtime in Rust", /^heart-core-rs\//],
  ["Guides", /^guides\//],
];
const ORDER = ["HEART-Start-Here", "README", "HEART-Standards-Family", "HEART-API-Standard", "HEART-Core-Standard"];
const rank = (f) => { const i = ORDER.findIndex((o) => f.includes(`/${o}`)); return i < 0 ? ORDER.length : i; };
// Each document: dir is "spec/1.1", "spec/1.0", "guides", "heart-core-rs" or "heart-core-rs/docs"; version is the
// standard's version for the standard's documents, null for the others.
const docs = Object.keys(files).filter((f) => /^(spec\/1\.\d+|guides|heart-core-rs|heart-core-rs\/docs)\/[^/]+\.md$/.test(f)).map((f) => {
  const m = f.match(/^spec\/(1\.\d+)\/(.+)$/), version = m ? m[1] : null;
  const generic = m ? `spec/${m[2]}` : f;                              // "spec/<file>", the name tracks.mjs and GROUPS use
  const group = (GROUPS.find(([, re]) => re.test(generic)) || ["Other"])[0];
  const title = ((files[f].match(/^#\s+(.+)$/m) || [, f])[1]).replace(/[`*]/g, "");
  // Its reading tracks (website/tracks.mjs): which of Tracks 1, 2 and 3 read it, and which sections.
  const track = version === "1.0" && TRACK_LINES_1_0[generic] && !/^\*\*Track:\*\*/m.test(files[f].slice(0, 3000)) ? TRACK_LINES_1_0[generic] : trackLine(generic, files[f]);
  const dir = f.slice(0, f.lastIndexOf("/")), file = f.slice(dir.length + 1);
  return { dir, file, title, group, track, tracks: tracksOf(track), ...(version ? { version } : {}) };
}).sort((a, b) => GROUPS.findIndex(([g]) => g === a.group) - GROUPS.findIndex(([g]) => g === b.group) ||
  rank(`${a.dir}/${a.file}`) - rank(`${b.dir}/${b.file}`) || a.file.localeCompare(b.file, "en", { numeric: true }));
const untracked = docs.filter((d) => !d.tracks.length).map((d) => `${d.dir}/${d.file}`);
if (untracked.length) console.warn(`  not yet placed in a reading track (add them to website/tracks.mjs): ${untracked.join(", ")}`);

// Problem types: the error table of the API Standard, section 5.6, in each version. /problems shows the current one;
// a code whose meaning 1.0 put otherwise, or that 1.0 did not have, says so.
function problemsOf(v) {
  const api = files[`spec/${v}/HEART-API-Standard-1.0.md`];
  const errors = api.slice(api.indexOf("### 5.6 Errors"), api.indexOf("\n## ", api.indexOf("### 5.6 Errors")));
  const list = [...errors.matchAll(/^\| `([a-z-]+)` \| (\d{3}) \| (.+?) \|\s*$/gm)].map(([, code, status, meaning]) => ({
    code, status: Number(status), meaning, title: code[0].toUpperCase() + code.slice(1).replace(/-/g, " "),
  }));
  if (list.length < 10) throw new Error(`could not read the problem table in the ${v} API Standard`);
  return list;
}
const problems = problemsOf(CURRENT), problems10 = problemsOf("1.0");
for (const p of problems) {
  const old = problems10.find((x) => x.code === p.code);
  if (!old) p.since = CURRENT;
  else if (old.meaning !== p.meaning || old.status !== p.status) p.v10 = { status: old.status, meaning: old.meaning };
}
const removed = problems10.filter((p) => !problems.some((x) => x.code === p.code));
if (removed.length) throw new Error(`problem types in 1.0 but not in ${CURRENT}: ${removed.map((p) => p.code).join(", ")} (their pages must stay)`);

// Schemas at their $id addresses, https://heartcortex.ai/schemas/<v>/<name>. The 1.0 schemas come from the published
// 1.0 and never change: this tree's schemas/1.0/ must be byte-identical to them, or the build stops.
const schemas = [];
const schemaFile = (s) => { const v = s.split("/")[0]; return files[`spec/${v}/schemas/${s}`] !== undefined ? `spec/${v}/schemas/${s}` : `spec/${CURRENT}/schemas/${s}`; };
for (const v of SPEC_VERSIONS) {
  for (const f of specFiles[v].filter((x) => new RegExp(`^schemas/${v.replace(".", "\\.")}/[^/]+\\.json$`).test(x))) schemas.push(f.slice("schemas/".length));
}
schemas.sort((a, b) => a.localeCompare(b, "en", { numeric: true }));
const old10 = specFiles["1.0"].filter((f) => f.startsWith("schemas/1.0/")), here10 = specFiles[CURRENT].filter((f) => f.startsWith("schemas/1.0/"));
if (old10.join() !== here10.join() || old10.some((f) => files[`spec/1.0/${f}`] !== files[`spec/${CURRENT}/${f}`])) {
  throw new Error(`${SPEC_DIR}/schemas/1.0/ differs from the published 1.0: the 1.0 schemas never change (put new ones in schemas/${CURRENT}/)`);
}
for (const s of schemas) {
  const id = JSON.parse(files[schemaFile(s)]).$id;
  if (id && id !== `https://heartcortex.ai/schemas/${s}`) throw new Error(`${schemaFile(s)}: its $id ${id} is not where it is served`);
}

// The company logo, made from Logos/HEART_EMBEDDED_SYSTEMS.jpg: favicons, and the beating heart for the header.
const ASSETS = { "/favicon.ico": ["favicon.ico", "image/x-icon"], "/favicon-32.png": ["favicon-32.png", "image/png"],
  "/apple-touch-icon.png": ["apple-touch-icon.png", "image/png"], "/icon-192.png": ["icon-192.png", "image/png"],
  "/logo/heart.png": ["heart-logo-128.png", "image/png"],
  // The beating heart on the home page: three sharp layers that CSS animates (Logos/beat-*.webp).
  "/logo/beat-base.webp": ["beat-base.webp", "image/webp"], "/logo/beat-heart.webp": ["beat-heart.webp", "image/webp"],
  "/logo/beat-traces.webp": ["beat-traces.webp", "image/webp"] };
const assets = {};
for (const [path, [file, type]] of Object.entries(ASSETS)) {
  assets[path] = { type, data: readFileSync(join(ROOT, "Logos", file)).toString("base64") };
}
// The site's files live in the B2 bucket, not in this Worker (Cloudflare allows 3 MB gzipped on the free plan). Each is
// stored once per version, under its SHA-1: site/<sha1>/<name>, so a stored file never changes and Cloudflare may cache
// it for good. The Worker keeps only the list (SITE.b2: site path -> {name, sha1, type, size}) and each document's title
// (SITE.titles), and reads the files from B2 at the same addresses as before. The bytes stored are the ones the site
// serves (after the link rewriting above); the build writes them to FrontEnd/site-b2-files/ and lists them in
// FrontEnd/site-b2.json, and website/publish-site-b2.mjs uploads what B2 does not have yet (deploy.py runs it first).
// KEEP_IN_WORKER: files read on every visit to a busy page, kept inline so that page never waits for B2.
const KEEP_IN_WORKER = new Set(["docs/Understanding-HEART.md"]);
const STAGE = join(ROOT, "FrontEnd", "site-b2-files");
rmSync(STAGE, { recursive: true, force: true });
mkdirSync(STAGE, { recursive: true });
const b2 = {}, b2Sources = [], titles = {};
function toB2(path, data, type) {
  const sha1 = createHash("sha1").update(data).digest("hex");
  const f = { name: `site/${sha1}/${path.split("/").pop()}`, sha1, type, size: data.length };
  writeFileSync(join(STAGE, sha1), data);
  b2[path] = f;
  b2Sources.push({ ...f, src: `FrontEnd/site-b2-files/${sha1}` });
}
// The manuals' pictures: docs/img/*.webp at /docs/img/<name>.webp (screenshots of the live site, made small).
for (const f of readdirSync(join(ROOT, "docs", "img")).filter((n) => n.endsWith(".webp")).sort()) toB2(`docs/img/${f}`, readFileSync(join(ROOT, "docs", "img", f)), "image/webp");
// Every text file, except the few kept inline.
const TEXT_TYPES = { md: "text/markdown; charset=utf-8", json: "application/json; charset=utf-8", yaml: "application/yaml; charset=utf-8", yml: "application/yaml; charset=utf-8" };
for (const f of Object.keys(files)) {
  if (KEEP_IN_WORKER.has(f)) continue;
  if (f.endsWith(".md")) titles[f] = ((files[f].match(/^#\s+(.+)$/m) || [, f])[1]).replace(/[`*]/g, "");
  toB2(f, Buffer.from(files[f], "utf8"), TEXT_TYPES[f.split(".").pop()] || "text/plain; charset=utf-8");
}
const inline = Object.fromEntries([...KEEP_IN_WORKER].filter((f) => files[f] !== undefined).map((f) => [f, files[f]]));
const content = { files: inline, docs, problems, problems10, schemas, showPaper: SHOW_PAPER, assets, b2, titles, trackNames: TRACK_NAMES,
  spec: { current: CURRENT, versions: SPEC_VERSIONS, labels: VERSION_LABELS } };

// The fault-code meanings, as in heart-monitor/tools/build-worker.mjs.
const part3 = files[`spec/${CURRENT}/HEART-Part-3-Information-Model-1.0.md`];
// Only the fault-code tables (Section 5.4, rows "code | H-number | meaning"): event types (Section 5.8) are not faults.
const codes = {};
for (const m of part3.matchAll(/^\| `([a-z0-9]+\.[a-z0-9-]+)` \| H-\d{5} \| (.+?) \|\s*$/gm)) codes[m[1]] = m[2].replace(/\*\*HC [0-9.]+\([0-9.]+\)(?:\([a-z]\))?\*\*(?: \*\[[^\]]*\]\*)? ?/g, "").replace(/\s*\((Part \d+|HEART Core|API Standard)[^)]*\)/g, "").trim();
// The fault-code pages (/faults, /system-code): spec/fault-codes/1.0/fault-codes.json, the same codes as Part 3.
const faultData = JSON.parse(files[`spec/${CURRENT}/fault-codes/1.0/fault-codes.json`]);
const faultList = faultData.codes.map((c) => c.code);
if (faultList.length < 50 || faultList.join() !== Object.keys(codes).join()) throw new Error("spec/fault-codes/1.0/fault-codes.json and Part 3 list different fault codes: run spec/tools/validate.py");
const events = part3.slice(part3.indexOf("### 5.8 Event types"), part3.indexOf("\n## 6.", part3.indexOf("### 5.8 Event types")));
content.faults = { areas: faultData.areas, codes: faultData.codes,
  eventTypes: [...events.matchAll(/^\| (`[^|]+) \| .+? \|\s*$/gm)].flatMap(([, cell]) => [...cell.matchAll(/`([a-z0-9.-]+)`/g)].map((m) => m[1])) };
if (content.faults.eventTypes.length < 10) throw new Error("could not read the event types in Part 3, Section 5.8");

const monitor = read("heart-monitor/src/worker.src.js");
const site = read("website/site.src.js").replace("/*DEMOS*/", () => read("website/demos.src.js"));
for (const [text, marker] of [[monitor, "/*FAULT_CODES*/ {}"], [monitor, "/*SITE*/"], [site, "/*SITE_CONTENT*/ null"]]) {
  if (!text.includes(marker)) throw new Error(`marker ${marker} missing`);
}
const makeBody = () => monitor.replace("/*FAULT_CODES*/ {}", () => JSON.stringify(codes, null, 1))
  .replace("/*SITE*/", () => site.replace("/*SITE_CONTENT*/ null", () => JSON.stringify(content)));

// Pre-rendering: no page renders Markdown when it is asked for (Cloudflare's CPU limit is 10 ms a request on the free
// plan, and HC-RULES.md alone takes about 240 ms). The site's own renderDoc() (website/site.src.js) is run here, in a
// first build of the Worker, for every document kept in B2; each result (its list of contents and its article) is
// stored in B2 by its SHA-1 like the other files, as SITE.b2[path].html. The Documentation page's "Understanding
// HEART-CORTEX" is rendered here too (SITE.understanding). The pages add only their version and track bars.
{
  const probe = join(ROOT, "FrontEnd", `.prerender-${process.pid}.mjs`);
  writeFileSync(probe, `${makeBody()}\nexport const __heart = { renderDoc, understanding };\n`);
  let mod;
  try { mod = (await import(pathToFileURL(probe).href)).__heart; } finally { rmSync(probe, { force: true }); }
  let n = 0, bytes = 0;
  const stageHtml = (path, text, ext) => {
    const data = Buffer.from(text, "utf8"), sha1 = createHash("sha1").update(data).digest("hex");
    const f = { name: `site/${sha1}/${path.split("/").pop().replace(/\.[a-z]+$/, ext)}`, sha1, type: "text/html; charset=utf-8", size: data.length };
    writeFileSync(join(STAGE, sha1), data);
    b2Sources.push({ ...f, src: `FrontEnd/site-b2-files/${sha1}` });
    n++; bytes += data.length;
    return { name: f.name, sha1, size: f.size };
  };
  // Every document (in B2 or kept inline): SITE.pre[path], its contents and article.
  content.pre = {};
  for (const path of Object.keys(files).filter((f) => f.endsWith(".md") && (b2[f] || KEEP_IN_WORKER.has(f))).sort()) {
    // Stored as: contents, its end mark, the article up to the end of its title, the rest. toc and head are the byte
    // offsets where the second and the last part start (docPage in website/site.src.js).
    const { html, toc } = mod.renderDoc(files[path], path);
    const h = html.indexOf("</h1>"), first = `${toc}\n<!--heart:toc-end-->\n`, head = h < 0 ? "" : html.slice(0, h + 5);
    content.pre[path] = { ...stageHtml(path, first + html, ".html"), toc: Buffer.byteLength(first), head: Buffer.byteLength(first + head) };
  }
  // The demo simulators' programs, shown whole on their "what is inside" pages: escaped once, here (SITE.escaped[path]).
  content.escaped = {};
  for (const path of Object.keys(b2).filter((f) => /^[a-z][A-Za-z0-9]*Simulator\/[^/]+\.py$/.test(f)).sort()) {
    content.escaped[path] = { lines: files[path].split("\n").length, ...stageHtml(path, files[path].replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]), ".py.html") };
  }
  content.understanding = mod.understanding();
  console.log(`  pre-rendered ${n} documents and programs to HTML (${Math.round(bytes / 1024)} KB, in B2)`);
}
writeFileSync(join(ROOT, "FrontEnd", "site-b2.json"), JSON.stringify(b2Sources, null, 1) + "\n");
const body = makeBody();

const header = `// heartcortex.ai: the whole site in one Cloudflare Worker.
// GENERATED by website/build.mjs on ${new Date().toISOString().slice(0, 10)} from heart-monitor/src/worker.src.js and website/site.src.js. Do not edit: rebuild.
//
// To deploy: Cloudflare dashboard -> Workers & Pages -> this Worker -> Edit code -> select all, paste this file -> Deploy.
// Route: heartcortex.ai/* (and www.heartcortex.ai/* if you use it) to this Worker.
// Settings: AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, SESSION_SECRET, RESEND_API_KEY and RESEND_FROM are required;
//   AWS_REGION, ADMIN_EMAILS, SITE_URL, DYNAMODB_TABLE_PREFIX, TURNSTILE_SITE_KEY and TURNSTILE_SECRET are optional.
//   B2_KEY_ID, B2_APP_KEY and B2_BUCKET_NAME are needed for downloads (from B2). DEEPINFRA_API_KEY, DEEPSEEK_PLATFORM_API_KEY
//   and HF_TOKEN are not used. Add a cron trigger every 5 minutes. Publish downloads with: node website/publish-b2.mjs
// Tables: python3 CreateALLTables.py. Details: heart-monitor/README.md ("Deploying").
//
// Inside: HEART-CORTEX ${SPEC_VERSIONS.join(" and ")} (current ${CURRENT}), ${docs.length} documents, ${schemas.length} schemas, ${problems.length} problem types, ${faultList.length} fault codes. Downloads and the paper come from B2 (B2_KEY_ID, B2_APP_KEY, B2_BUCKET_NAME).
`;
mkdirSync(join(ROOT, "FrontEnd"), { recursive: true });
writeFileSync(OUT, header + body);
const kb = Math.round(Buffer.byteLength(header + body) / 1024);
const gz = Math.round((await import("node:zlib")).gzipSync(header + body).length / 1024);
console.log(`${relative(ROOT, OUT).split(sep).join("/")}: ${kb} KB (${gz} KB gzipped; Cloudflare allows 3 MB gzipped on the free plan, 10 MB paid)`);
console.log(`  HEART-CORTEX ${SPEC_VERSIONS.join(" and ")} (current ${CURRENT}): ${docs.length} documents, ${schemas.length} schemas, ${problems.length} problem types, ${Object.keys(files).length} files; paper ${SHOW_PAPER ? "shown" : "hidden (SHOW_PAPER is off)"}; downloads from B2`);
