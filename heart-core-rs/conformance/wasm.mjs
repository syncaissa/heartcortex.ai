// Runs the WASM build of HEART Core in Node and checks that the Valve works.
import { readFile } from "node:fs/promises";
import assert from "node:assert/strict";

const path = new URL("../target/wasm32-unknown-unknown/release/heart_wasm.wasm", import.meta.url);
const { instance } = await WebAssembly.instantiate(await readFile(path), {});
const w = instance.exports;

function send(fn, value, ...rest) {
  const bytes = new TextEncoder().encode(JSON.stringify(value));
  const ptr = w.heart_alloc(bytes.length);
  new Uint8Array(w.memory.buffer, ptr, bytes.length).set(bytes);
  return fn(ptr, bytes.length, ...rest);
}
const result = () =>
  JSON.parse(new TextDecoder().decode(new Uint8Array(w.memory.buffer, w.heart_result_ptr(), w.heart_result_len())));

const now = Date.now();
assert.equal(send(w.heart_start, { instance: "browser-7f2c", seed: Array(32).fill(9) }, now), 0);
w.heart_tick(now);

send(w.heart_api, { method: "GET", path: "/heart/v1/pulse" }, now);
const open = result();
assert.equal(open.status, 200);
assert.equal(open.body.heartprivacy, "public");
assert.equal(open.body.data.ai, undefined);

send(w.heart_api, { method: "GET", path: "/heart/v1/pulse", clearance: "internal", principal: "me", scopes: ["heart.read"] }, now);
assert.equal(result().body.data.ai.reasoning, "rules-only");

send(w.heart_api, { method: "POST", path: "/heart/v1/serve", idempotencyKey: `serve-${crypto.randomUUID()}`, body: { text: "health status" },
  principal: "me", kind: "human", clearance: "internal", scopes: ["heart.ask"] }, now);
assert.equal(result().body.outcome, "done");
console.log("ok");

// A photo editor embedding the Core: the app performs its own functions.
const read = async (p) => JSON.parse(await readFile(new URL(p, import.meta.url)));
const dir = "../examples/photo-editor/";
const custom = await Promise.all(["export-image", "auto-enhance", "clear-cache", "gpu-memory"].map((n) => read(`${dir}custom/${n}.json`)));
assert.equal(send(w.heart_start, { card: await read(`${dir}card.json`), instance: "desktop-1", seed: Array(32).fill(3),
  custom, rules: await read(`${dir}rules.json`), allowlist: ["com.example.lumen.clear_cache"] }, now), 0);
const user = { principal: "me", kind: "human", clearance: "private", scopes: ["heart.read", "heart.ask", "heart.invoke", "heart.approve"] };
send(w.heart_api, { method: "POST", path: "/heart/v1/serve", idempotencyKey: `serve-${crypto.randomUUID()}`, body: { text: "Export the image as png 1080 wide" }, ...user }, now);
const served = result();
assert.equal(served.body.outcome, "pending-approval", JSON.stringify(served));
const approveAs = (presence) => send(w.heart_api, { method: "POST", path: `/heart/v1/actions/${served.body.actionId}/decision`,
  body: { decision: "approve" }, ...user, principal: "me-too", presence }, now);
// Without proof of presence, approval is refused.
approveAs(undefined);
assert.equal(result().body.code, "presence-required");
// The page verifies a passkey for the Action's digest with WebAuthn, then passes the proved digest in.
send(w.heart_api, { method: "GET", path: `/heart/v1/actions/${served.body.actionId}`, ...user }, now);
approveAs(result().body.data.digest);
const effect = result();
assert.equal(effect.effect.kind, "native");
assert.equal(effect.effect.native.request.call, "exportImage");
assert.equal(effect.effect.native.request.width, 1080);
send(w.heart_resume, { token: effect.token, ok: { file: "photo.png" } }, now);
assert.equal(result().body.data.status, "succeeded");
console.log("ok photo-editor");

// The app reports its own metric, and the allowlisted reflex raises an alert.
assert.equal(send(w.heart_report, { vital: "gpuMemoryShare", value: 0.95 }, now), 0);
send(w.heart_api, { method: "GET", path: "/heart/v1/arrhythmias", clearance: "internal", principal: "me" }, now);
assert.equal(result().body.items[0].data.code, "performance.memory-exhausted");
assert.equal(result().body.items[0].data.kind, undefined);
assert.equal(send(w.heart_report, { event: "circulation.fake" }, now), -1);
console.log("ok reflex");

// Bring your own key: the Core asks the page to consult a model, after the Valve. A page has no brain switch, so a
// model there is promised at most A2; at A3 the Core refuses to start.
assert.equal(send(w.heart_start, { card: await read(`${dir}card.json`), instance: "desktop-1", seed: Array(32).fill(4),
  custom, model: true, autonomyLevel: 3 }, now), -1, "a model at A3 without the brain switch");
assert.equal(send(w.heart_start, { card: await read(`${dir}card.json`), instance: "desktop-1", seed: Array(32).fill(4),
  custom, model: true, autonomyLevel: 2, dailyBudgetUsd: 0.5 }, now), 0);
send(w.heart_api, { method: "POST", path: "/heart/v1/serve", idempotencyKey: `serve-${crypto.randomUUID()}`, body: { text: "Make my photo look better" }, ...user }, now);
const consult = result();
assert.equal(consult.effect.kind, "consult");
assert.equal(consult.effect.request.context[0].trust, "untrusted");
send(w.heart_resume, { token: consult.token, ok: { json: { target: "com.example.lumen.auto_enhance",
  arguments: { strength: 50 }, grounding: { strength: "default" } }, usage: { costUsd: 0.001 } } }, now);
assert.equal(result().body.outcome, "needs-clarification", "an invented default must be refused");
send(w.heart_api, { method: "POST", path: "/heart/v1/serve", idempotencyKey: `serve-${crypto.randomUUID()}`, body: { text: "Make my photo look better, strength 50" }, ...user }, now);
const second = result();
if (second.effect) {
  send(w.heart_resume, { token: second.token, ok: { json: { target: "com.example.lumen.auto_enhance",
    arguments: { strength: 50 }, grounding: { strength: "stated" } }, usage: { costUsd: 0.001 } } }, now);
}
const byok = (second.effect ? result() : second).body;
// At A2 (observe) the model's Intent comes back with the answer, and nothing runs.
assert.equal(byok.outcome, "refused", JSON.stringify(byok));
assert.equal(byok.intent.target, "com.example.lumen.auto_enhance");
assert.deepEqual(byok.intent.arguments, { strength: 50 });
console.log("ok byok");

