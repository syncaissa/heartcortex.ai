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
import { readFileSync, writeFileSync, mkdirSync, readdirSync, statSync, existsSync } from "node:fs";
import { join, relative, sep } from "node:path";
import { fileURLToPath } from "node:url";
import { TRACK_NAMES, trackLine, tracksOf } from "./tracks.mjs";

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
  if (rel.endsWith(".md")) {
    // A link out of the standard climbs one folder more in the repository than on the site.
    if (as !== rel && /^spec\/[^/]+$/.test(as)) text = text.replaceAll("](../../", "](../");
    text = text.replaceAll("specification_heartcortex/Version1/", "spec/");
  }
  files[as] = text;
}
// The standard lives in specification_heartcortex/Version1/; the site serves it under /spec/, so its files keep
// "spec/..." names here, and links to it from other documents are read the same way.
const SPEC_DIR = "specification_heartcortex/Version1";
for (const f of walk(SPEC_DIR)) add(f, "spec" + f.slice(SPEC_DIR.length));
for (const f of walk("heart-core-rs")) if (/^heart-core-rs\/([^/]+|docs\/[^/]+)\.md$/.test(f)) add(f);   // its documents only
for (const f of walk("guides")) add(f);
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
const GROUPS = [
  ["Start here: three reading tracks", /^spec\/HEART-(Start-Here|Track-\d)/],
  ["Standard", /^spec\/(README|HEART-Standards-Family|HEART-API-Standard|HEART-Core-Standard|HEART-Part-|HEART-Signal-Tables)/],
  ["Profiles", /^spec\/HEART-(Monitor|Command-Center|Warden)-/],
  ["Security", /^spec\/HEART-Security-Rules-/],
  ["Design notes", /^spec\/HEART-Design-Note-/],
  ["HEART Core, the reference runtime in Rust", /^heart-core-rs\//],
  ["Guides", /^guides\//],
];
const ORDER = ["HEART-Start-Here", "README", "HEART-Standards-Family", "HEART-API-Standard", "HEART-Core-Standard"];
const rank = (f) => { const i = ORDER.findIndex((o) => f.includes(`/${o}`)); return i < 0 ? ORDER.length : i; };
const docs = Object.keys(files).filter((f) => /^(spec|guides|heart-core-rs|heart-core-rs\/docs)\/[^/]+\.md$/.test(f) || /^heart-core-rs\/docs\/[^/]+\.md$/.test(f)).map((f) => {
  const group = (GROUPS.find(([, re]) => re.test(f)) || ["Other"])[0];
  const title = ((files[f].match(/^#\s+(.+)$/m) || [, f])[1]).replace(/[`*]/g, "");
  // Its reading tracks (website/tracks.mjs): which of Tracks 1, 2 and 3 read it, and which sections.
  const track = trackLine(f, files[f]);
  return { dir: f.split("/")[0], file: f.split("/").slice(1).join("/"), title, group, track, tracks: tracksOf(track) };
}).sort((a, b) => GROUPS.findIndex(([g]) => g === a.group) - GROUPS.findIndex(([g]) => g === b.group) ||
  rank(`${a.dir}/${a.file}`) - rank(`${b.dir}/${b.file}`) || a.file.localeCompare(b.file, "en", { numeric: true }));

const untracked = docs.filter((d) => !d.tracks.length).map((d) => `${d.dir}/${d.file}`);
if (untracked.length) console.warn(`  not yet placed in a reading track (add them to website/tracks.mjs): ${untracked.join(", ")}`);

// Problem types: the error table of the API Standard, section 5.6.
const api = files["spec/HEART-API-Standard-1.0.md"];
const errors = api.slice(api.indexOf("### 5.6 Errors"), api.indexOf("\n## ", api.indexOf("### 5.6 Errors")));
const problems = [...errors.matchAll(/^\| `([a-z-]+)` \| (\d{3}) \| (.+?) \|\s*$/gm)].map(([, code, status, meaning]) => ({
  code, status: Number(status), meaning, title: code[0].toUpperCase() + code.slice(1).replace(/-/g, " "),
}));
if (problems.length < 10) throw new Error("could not read the problem table in the API Standard");

const schemas = Object.keys(files).filter((f) => /^spec\/schemas\/\d+\.\d+\/[^/]+\.json$/.test(f)).map((f) => f.slice("spec/schemas/".length)).sort();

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
// The manuals' pictures: docs/img/*.webp at /docs/img/<name>.webp (screenshots of the live site, made small).
for (const f of readdirSync(join(ROOT, "docs", "img")).filter((n) => n.endsWith(".webp")).sort()) {
  assets[`/docs/img/${f}`] = { type: "image/webp", data: readFileSync(join(ROOT, "docs", "img", f)).toString("base64") };
}
const content = { files, docs, problems, schemas, showPaper: SHOW_PAPER, assets, trackNames: TRACK_NAMES };

// The fault-code meanings, as in heart-monitor/tools/build-worker.mjs.
const part3 = files["spec/HEART-Part-3-Information-Model-1.0.md"];
// Only the fault-code tables (Section 5.4, rows "code | H-number | meaning"): event types (Section 5.8) are not faults.
const codes = {};
for (const m of part3.matchAll(/^\| `([a-z0-9]+\.[a-z0-9-]+)` \| H-\d{5} \| (.+?) \|\s*$/gm)) codes[m[1]] = m[2].replace(/\s*\((Part \d+|HEART Core|API Standard)[^)]*\)/g, "").trim();
// The fault-code pages (/faults, /system-code): spec/fault-codes/1.0/fault-codes.json, the same codes as Part 3.
const faultData = JSON.parse(files["spec/fault-codes/1.0/fault-codes.json"]);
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
const siteCode = site.replace("/*SITE_CONTENT*/ null", () => JSON.stringify(content));
const body = monitor.replace("/*FAULT_CODES*/ {}", () => JSON.stringify(codes, null, 1)).replace("/*SITE*/", () => siteCode);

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
// Inside: ${docs.length} documents, ${schemas.length} schemas, ${problems.length} problem types, ${faultList.length} fault codes. Downloads and the paper come from B2 (B2_KEY_ID, B2_APP_KEY, B2_BUCKET_NAME).
`;
mkdirSync(join(ROOT, "FrontEnd"), { recursive: true });
writeFileSync(OUT, header + body);
const kb = Math.round(Buffer.byteLength(header + body) / 1024);
const gz = Math.round((await import("node:zlib")).gzipSync(header + body).length / 1024);
console.log(`${relative(ROOT, OUT).split(sep).join("/")}: ${kb} KB (${gz} KB gzipped; Cloudflare allows 3 MB gzipped on the free plan, 10 MB paid)`);
console.log(`  ${docs.length} documents, ${schemas.length} schemas, ${problems.length} problem types, ${Object.keys(files).length} files; paper ${SHOW_PAPER ? "shown" : "hidden (SHOW_PAPER is off)"}; downloads from B2`);
