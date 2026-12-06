// Runs the monitor Worker on Node for local tests, with a test clock, an email outbox and an in-memory DynamoDB.
// Template: heart/embeddedstandard/monitor-site/v1.2611
// SPDX-License-Identifier: Apache-2.0
//   node test/serve.mjs [port]      (HEART_TEST_CC=1: also a Command Center; HEART_TEST_CC_ROOT, _CUT_AUTHORITIES, _WARDEN_FIRMWARE, _MAKER_ROOTS,
//   _WITNESSES, _WITNESS_URLS, _KEY_LEASE, _KEY_CUT, _KEY_LIFT, _KEY_ANSWER, _KEY_DECISION, _SETUP_CODE,
//   _ATTESTATION_ROOTS: [{id, cert}], the hardware-key makers' roots operators' and key holders' passkeys chain to;
//   HEART_TEST_CC_PROTOCOL_2=1: the protocol 2 rules; HEART_TEST_CC_PROTOCOL_3=1 with it: protocol 3)  then  GET /__test/outbox, POST /__test/advance?sec=600, POST /__test/sweep
import http from "node:http";
import worker from "../worker/worker.js";
import { fakeDynamo, installFakeFetch } from "./dynamo-fake.mjs";

const port = Number(process.argv[2] || 8787);
const ENDPOINT = "http://dynamodb.test/";
installFakeFetch(ENDPOINT, fakeDynamo({ prefix: "heartaispec-" }));
let offset = 0;
const env = {
  CC_DERIVE_KEYS_FOR_TESTS: "1", SITE_URL: `http://127.0.0.1:${port}`, DEV_LOG_LINKS: "1", TEST_CLOCK: () => Date.now() + offset,
  AWS_ACCESS_KEY_ID: "AKIATESTTESTTESTTEST", AWS_SECRET_ACCESS_KEY: "test", AWS_REGION: "us-east-1",
  DYNAMODB_ENDPOINT: ENDPOINT, DYNAMODB_TABLE_PREFIX: "heartaispec-", SESSION_SECRET: "local-test-secret-0123456789abcdef",
  SITE_SIGNING_KEY: process.env.HEART_TEST_SITE_KEY || "dGVzdC1vbmx5LXNpdGUta2V5LW5ldmVyLWluLXByb2Q",  // test only
};
// A Command Center too (HEART Command Center 1.0): HEART_TEST_CC=1, with the blessed models as JSON in
// HEART_TEST_CC_MODELS, the upstream Reasoning Gateway in HEART_TEST_CC_PROVIDER, and the key holders' emails.
// Owners' AI keys (AI models page), and a fake Anthropic API for end-to-end tests.
if (process.env.HEART_TEST_LLM_KEYS_SECRET) env.LLM_KEYS_SECRET = process.env.HEART_TEST_LLM_KEYS_SECRET;
if (process.env.HEART_TEST_ANTHROPIC_URL) env.TEST_ANTHROPIC_URL = process.env.HEART_TEST_ANTHROPIC_URL;
if (process.env.HEART_TEST_CC === "1") {
  Object.assign(env, { COMMAND_CENTER: "1", CC_MODELS: process.env.HEART_TEST_CC_MODELS || "[]",
    CC_PROVIDER_URL: process.env.HEART_TEST_CC_PROVIDER || "", CC_KEY_HOLDERS: process.env.HEART_TEST_CC_HOLDERS || "",
    ADMIN_EMAILS: process.env.HEART_TEST_CC_OPERATORS || "" });
  // Governance (Section 4): the root, its witnesses and the cut authorities, as JSON.
  // The kill switch: one key per job (otherwise derived from the site key), maker roots, witnesses without a root, and
  // the setup code that enrols the first operator's passkey.
  for (const k of ["CC_ROOT", "CC_CUT_AUTHORITIES", "CC_WARDEN_FIRMWARE", "CC_MAKER_ROOTS", "CC_WITNESSES", "CC_WITNESS_URLS",
    "CC_KEY_LEASE", "CC_KEY_CUT", "CC_KEY_LIFT", "CC_KEY_ANSWER", "CC_KEY_DECISION", "CC_SETUP_CODE", "CC_ATTESTATION_ROOTS", "CC_PROTOCOL_2", "CC_PROTOCOL_3", "CC_BUILD_SHA256", "CC_RELEASE_MONITORS", "CC_RELEASE_KEYS", "CC_CUT_CATEGORIES"]) if (process.env[`HEART_TEST_${k}`]) env[k] = process.env[`HEART_TEST_${k}`];
}

http.createServer(async (req, res) => {
  const chunks = [];
  for await (const c of req) chunks.push(c);
  const url = new URL(req.url, env.SITE_URL);
  if (url.pathname === "/__test/outbox") { res.end(JSON.stringify(globalThis.__heartOutbox || [])); return; }
  if (url.pathname === "/__test/clock") { res.end(JSON.stringify({ offsetSec: Math.round(offset / 1000) })); return; }
  if (url.pathname === "/__test/advance") { offset += Number(url.searchParams.get("sec")) * 1000; res.end("{}"); return; }
  if (url.pathname === "/__test/sweep") { await worker.scheduled({}, env); res.end("{}"); return; }
  const headers = new Headers();
  for (const [k, v] of Object.entries(req.headers)) headers.set(k, Array.isArray(v) ? v.join(", ") : v);
  const r = await worker.fetch(new Request(url, { method: req.method, headers, body: ["GET", "HEAD"].includes(req.method) ? undefined : Buffer.concat(chunks) }), env);
  const out = Buffer.from(await r.arrayBuffer());
  res.writeHead(r.status, Object.fromEntries(r.headers));
  res.end(out);
}).listen(port, "127.0.0.1", () => console.error(`monitor test site on ${env.SITE_URL}`));
