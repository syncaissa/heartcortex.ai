#!/usr/bin/env node
// Your own HEART Monitor server: the same open code as https://heartcortex.ai/monitor, on your own machine.
// SPDX-License-Identifier: Apache-2.0
// Template: heart/embeddedstandard/monitor-site/v1.2611
//
// It runs the HEART Monitor Worker (heart-monitor/worker/worker.js) on Node, with its data in one file instead of
// Amazon DynamoDB, and the "gone quiet" check every 5 minutes. Nothing else to install: Node 20 or newer only.
//
//   node ownMonitorServer/server.mjs                         # http://127.0.0.1:8787, data in ownMonitorServer/data/
//   node ownMonitorServer/server.mjs --site-url https://monitor.example.com --port 8787 --email resend
//
// Read ownMonitorServer/README.md first: devices on a network need HTTPS in front of this (the README shows how).
import http from "node:http";
import { randomBytes } from "node:crypto";
import { existsSync, mkdirSync, readFileSync, renameSync, writeFileSync, chmodSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = resolve(HERE, "..");

// ---------------------------------------------------------------------------------------------- settings
const args = Object.fromEntries(process.argv.slice(2).reduce((acc, a, i, all) => {
  if (a.startsWith("--")) acc.push([a.slice(2), all[i + 1] && !all[i + 1].startsWith("--") ? all[i + 1] : "1"]);
  return acc;
}, []));
if (args.help) {
  console.log(`Usage: node ownMonitorServer/server.mjs [options]
  --port N            port to listen on (default 8787)
  --host ADDRESS      address to listen on (default 127.0.0.1; use 0.0.0.0 only behind HTTPS)
  --site-url URL      the address people and devices use, e.g. https://monitor.example.com (default http://127.0.0.1:PORT)
  --data DIR          where the data file and keys live (default ownMonitorServer/data)
  --email MODE        console (sign-in codes printed here; default) or resend (needs RESEND_API_KEY and RESEND_FROM)
  --trust-proxy       take the visitor's address from X-Forwarded-For (only behind your own HTTPS proxy)
  --admin EMAILS      administrator addresses, comma-separated`);
  process.exit(0);
}
const PORT = Number(args.port || process.env.PORT || 8787);
const HOST = args.host || process.env.HOST || "127.0.0.1";
const SITE_URL = (args["site-url"] || process.env.SITE_URL || `http://127.0.0.1:${PORT}`).replace(/\/+$/, "");
const DATA = resolve(args.data || process.env.HEART_MONITOR_DATA || join(HERE, "data"));
const EMAIL = args.email || process.env.HEART_MONITOR_EMAIL || "console";
const TRUST_PROXY = args["trust-proxy"] === "1" || process.env.TRUST_PROXY === "1";

if (!["console", "resend"].includes(EMAIL)) { console.error("--email must be console or resend"); process.exit(1); }
if (EMAIL === "resend" && !(process.env.RESEND_API_KEY && process.env.RESEND_FROM)) {
  console.error("--email resend needs RESEND_API_KEY and RESEND_FROM in the environment"); process.exit(1);
}
const local = /^http:\/\/(127\.0\.0\.1|localhost)(:\d+)?$/.test(SITE_URL);
if (!SITE_URL.startsWith("https://") && !local) {
  console.error(`--site-url must be https:// (or http://127.0.0.1): devices refuse a monitor site without HTTPS.`); process.exit(1);
}

// Secrets made once and kept in the data folder (mode 600): the session secret, the approval signing key, and one
// Command Center key per job (API Standard 7.4 rule 17). CC_KEY_DECISION is the approval signing key itself, so
// devices that pinned it keep it. Keys missing from an existing file are added to it.
mkdirSync(DATA, { recursive: true });
const SECRETS_FILE = join(DATA, "secrets.json");
const secrets = existsSync(SECRETS_FILE) ? JSON.parse(readFileSync(SECRETS_FILE, "utf8")) : {};
const seed = () => randomBytes(32).toString("base64url");
const before = JSON.stringify(secrets);
secrets.SESSION_SECRET ||= randomBytes(33).toString("base64url");
secrets.SITE_SIGNING_KEY ||= seed();
for (const job of ["LEASE", "CUT", "LIFT", "ANSWER"]) secrets[`CC_KEY_${job}`] ||= seed();
secrets.CC_KEY_DECISION ||= secrets.SITE_SIGNING_KEY;
if (JSON.stringify(secrets) !== before) writeFileSync(SECRETS_FILE, JSON.stringify(secrets, null, 1), { mode: 0o600 });
chmodSync(SECRETS_FILE, 0o600);

// ---------------------------------------------------------------------------------------------- the data file
// The Worker speaks DynamoDB's JSON API. Here it is answered by a small store in memory, saved to data/monitor.json
// after every change (written to a temporary file, then renamed, so a crash never leaves half a file).
const { fakeDynamo, installFakeFetch } = await import(join(ROOT, "heart-monitor/test/dynamo-fake.mjs"));
const ENDPOINT = "http://local-store.invalid/";
const PREFIX = "heartaispec-";
const store = fakeDynamo({ prefix: PREFIX });
const DB_FILE = join(DATA, "monitor.json");
if (existsSync(DB_FILE)) store.restore(JSON.parse(readFileSync(DB_FILE, "utf8")));
let dirty = false, saving = null;
function save() {
  const now = Math.floor(Date.now() / 1000);
  const snap = store.snapshot();
  for (const t of Object.keys(snap)) snap[t] = snap[t].filter(([, item]) => !(typeof item.ttl === "number" && item.ttl < now));
  store.restore(snap);                                   // drop what has expired, as DynamoDB's TTL would
  const tmp = `${DB_FILE}.tmp`;
  writeFileSync(tmp, JSON.stringify(snap), { mode: 0o600 });
  renameSync(tmp, DB_FILE);
  dirty = false;
}
const realHandle = store.handle;
store.handle = async (req) => {
  const target = req.headers.get("X-Amz-Target") || "";
  const r = await realHandle(req);
  if (!/GetItem|Query|Scan$/.test(target)) { dirty = true; saving ||= setTimeout(() => { saving = null; if (dirty) save(); }, 200); }
  return r;
};
installFakeFetch(ENDPOINT, store);

// ---------------------------------------------------------------------------------------------- the Worker
const workerFile = join(ROOT, "heart-monitor/worker/worker.js");
if (!existsSync(workerFile)) { console.error("heart-monitor/worker/worker.js is missing: run  (cd heart-monitor && npm run build)"); process.exit(1); }
const worker = (await import(workerFile)).default;

const env = {
  SITE_URL,
  AWS_ACCESS_KEY_ID: "AKIATESTTESTTESTTEST", AWS_SECRET_ACCESS_KEY: "local-store", AWS_REGION: "us-east-1",
  DYNAMODB_ENDPOINT: ENDPOINT, DYNAMODB_TABLE_PREFIX: PREFIX,
  SESSION_SECRET: secrets.SESSION_SECRET, SITE_SIGNING_KEY: secrets.SITE_SIGNING_KEY,
  CC_KEY_LEASE: secrets.CC_KEY_LEASE, CC_KEY_CUT: secrets.CC_KEY_CUT, CC_KEY_LIFT: secrets.CC_KEY_LIFT,
  CC_KEY_ANSWER: secrets.CC_KEY_ANSWER, CC_KEY_DECISION: secrets.CC_KEY_DECISION,
  ...(args.admin || process.env.ADMIN_EMAILS ? { ADMIN_EMAILS: args.admin || process.env.ADMIN_EMAILS } : {}),
  ...(EMAIL === "resend" ? { RESEND_API_KEY: process.env.RESEND_API_KEY, RESEND_FROM: process.env.RESEND_FROM } : { DEV_LOG_LINKS: "1" }),
};

// Console email: each message the site would send is printed here instead. Fine for a site only you use.
if (EMAIL === "console") {
  let shown = 0;
  setInterval(() => {
    const box = globalThis.__heartOutbox || [];
    for (; shown < box.length; shown++) {
      const m = box[shown];
      console.log(`\n--- email to ${m.to}: ${m.subject}\n${m.body.trim()}\n---`);
    }
  }, 500).unref();
}

// ---------------------------------------------------------------------------------------------- HTTP
const server = http.createServer(async (req, res) => {
  try {
    const chunks = [];
    let size = 0;
    for await (const c of req) { size += c.length; if (size > 65536) { res.writeHead(413).end(); return; } chunks.push(c); }
    const url = new URL(req.url, SITE_URL);
    const headers = new Headers();
    for (const [k, v] of Object.entries(req.headers)) if (!/^cf-/i.test(k)) headers.set(k, Array.isArray(v) ? v.join(", ") : v);
    // The Worker limits requests per visitor address (as Cloudflare's CF-Connecting-IP); here it is the socket's.
    const fwd = TRUST_PROXY && String(req.headers["x-forwarded-for"] || "").split(",")[0].trim();
    headers.set("CF-Connecting-IP", fwd || req.socket.remoteAddress || "local");
    const r = await worker.fetch(new Request(url, { method: req.method, headers,
      body: ["GET", "HEAD"].includes(req.method) ? undefined : Buffer.concat(chunks) }), env, { waitUntil: () => {} });
    const out = Buffer.from(await r.arrayBuffer());
    const h = {};
    r.headers.forEach((v, k) => { h[k] = k === "set-cookie" ? r.headers.getSetCookie() : v; });
    res.writeHead(r.status, h);
    res.end(out);
  } catch (e) {
    console.error(e);
    res.writeHead(500, { "Content-Type": "text/plain" }).end("Server error");
  }
});

// The "gone quiet" emails: every 5 minutes, as the Cloudflare cron trigger does.
setInterval(() => worker.scheduled({}, env, { waitUntil: () => {} }).catch((e) => console.error("sweep:", e)), 300e3).unref();

const stop = () => { if (dirty) save(); server.close(); process.exit(0); };
process.on("SIGINT", stop);
process.on("SIGTERM", stop);

server.listen(PORT, HOST, () => {
  console.log(`HEART Monitor on ${SITE_URL}  (listening on ${HOST}:${PORT}, data in ${DATA}, email: ${EMAIL})`);
  console.log(`Point devices at it: HEART_MONITOR_URL=${SITE_URL} (Python templates), CONFIG_HEART_MONITOR_URL (ESP32), --monitor-url (simulators)`);
});
