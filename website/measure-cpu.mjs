// Measures the time each page of the site takes to answer, the median of 15 times after the first (Markdown, B2 text and
// templates already warm), as a stand-in for the Worker's CPU time per request. Not a test:
//   node --expose-gc website/measure-cpu.mjs        (with --expose-gc, garbage is collected before each timed request)
// SPDX-License-Identifier: Apache-2.0
import { readFileSync } from "node:fs";
import worker from "../FrontEnd/worker.js";
import { fakeDynamo, installFakeFetch } from "../heart-monitor/test/dynamo-fake.mjs";
import { installFakeB2, B2_TEST } from "./b2-fake.mjs";
import { buildArtifacts, mergeManifest } from "./artifacts.mjs";

const SITE = "https://heartcortex.ai", ENDPOINT = "http://dynamodb.test/", BUCKET = "heart-ai-spec";
installFakeFetch(ENDPOINT, fakeDynamo({ prefix: "heartaispec-" }));
const b2 = installFakeB2();
const r0 = mergeManifest(null, buildArtifacts(), {});
for (const f of [...r0.uploads, r0.manifestFile]) b2.put(BUCKET, f);
for (const f of JSON.parse(readFileSync(new URL("../FrontEnd/site-b2.json", import.meta.url), "utf8"))) b2.put(BUCKET, { name: f.name, type: f.type, data: readFileSync(new URL(`../${f.src}`, import.meta.url)) });
const env = { ...B2_TEST, B2_BUCKET_NAME: BUCKET, SITE_URL: SITE, AWS_ACCESS_KEY_ID: "AKIATESTTESTTESTTEST", AWS_SECRET_ACCESS_KEY: "test", AWS_REGION: "us-east-1",
  DYNAMODB_ENDPOINT: ENDPOINT, DYNAMODB_TABLE_PREFIX: "heartaispec-", SESSION_SECRET: "test-session-secret-0123456789abcdef" };
// The CPU time until the Worker has its Response (its own work); reading the body back here is not counted.
let spent = 0;
// CPU time (process.cpuUsage), not wall time: waits (the stand-ins for DynamoDB and B2 answer through timers) do not count.
const get = async (p) => { const c0 = process.cpuUsage(); const r = await worker.fetch(new Request(SITE + p, { headers: { "CF-Connecting-IP": "10.0.0.1" }, redirect: "manual" }), env); const c = process.cpuUsage(c0); spent = (c.user + c.system) / 1000; return { status: r.status, text: await r.text() }; };

const pages = new Set(["/", "/spec", "/spec/1.0", "/docs", "/downloads", "/problems", "/problems/1.0", "/problems/invalid-request", "/faults", "/system-code", "/monitor/demos"]);
for (const p of ["/spec", "/spec/1.0", "/docs", "/monitor/demos"]) for (const [, h] of (await get(p)).text.matchAll(/href="(\/[^"#?]+)"/g)) if (/\.md$|^\/monitor\/demos\/[a-z0-9-]+(\/inside)?$/.test(h)) pages.add(h);
const rows = [];
for (const p of pages) {
  await get(p);                                           // first: B2 reads and caches
  const times = []; let r;
  for (let i = 0; i < 15; i++) { globalThis.gc?.(); r = await get(p); times.push(spent); }
  const ms = times.sort((a, b) => a - b)[7];                // the median of 15 (garbage collection pauses fall outside it)
  rows.push([ms, p, r.status, r.text.length]);
}
rows.sort((a, b) => b[0] - a[0]);
console.log(`${rows.length} pages; slowest:`);
for (const [ms, p, st, n] of rows.slice(0, 12)) console.log(`  ${ms.toFixed(1).padStart(6)} ms  ${st}  ${String(Math.round(n / 1024)).padStart(5)} KB  ${p}`);
for (const name of ["/spec/1.1/HC-RULES.md", "/spec/1.1/HEART-Part-9-Testing-and-Certification-1.0.md", "/spec", "/docs", "/"]) {
  const r = rows.find((x) => x[1] === name); if (r) console.log(`  ${r[0].toFixed(1).padStart(6)} ms  ${name}`);
}
const sorted = rows.map((r) => r[0]).sort((a, b) => a - b);
console.log(`median ${sorted[Math.floor(sorted.length / 2)].toFixed(1)} ms, max ${sorted.at(-1).toFixed(1)} ms`);
