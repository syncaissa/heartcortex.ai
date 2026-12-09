// The photo-editor case study, end to end in Node, with no model.
// SPDX-License-Identifier: Apache-2.0
//
// Reproduces the table "Tested results of the photo editor" in the HEART paper: the WebAssembly build of HEART Core
// runs the example in examples/photo-editor, as an app would embed it, and this script plays the app.
//
// Usage, from heart-core-rs/:
//   cargo build --release --target wasm32-unknown-unknown -p heart-wasm
//   node conformance/case_photo_editor.mjs
// Takes about a second.
import { readFile } from "node:fs/promises";

const wasm = new URL("../target/wasm32-unknown-unknown/release/heart_wasm.wasm", import.meta.url);
const { instance } = await WebAssembly.instantiate(await readFile(wasm), {});
const w = instance.exports;
const send = (fn, value, ...rest) => {
  const bytes = new TextEncoder().encode(JSON.stringify(value));
  const ptr = w.heart_alloc(bytes.length);
  new Uint8Array(w.memory.buffer, ptr, bytes.length).set(bytes);
  return fn(ptr, bytes.length, ...rest);
};
const result = () =>
  JSON.parse(new TextDecoder().decode(new Uint8Array(w.memory.buffer, w.heart_result_ptr(), w.heart_result_len())));
const read = async (p) => JSON.parse(await readFile(new URL(p, import.meta.url)));

const dir = "../examples/photo-editor/";
const custom = await Promise.all(["export-image", "auto-enhance", "clear-cache", "gpu-memory"].map((n) => read(`${dir}custom/${n}.json`)));
const now = Date.now();
if (send(w.heart_start, { card: await read(`${dir}card.json`), instance: "desktop-1", seed: Array(32).fill(3),
  custom, rules: await read(`${dir}rules.json`), allowlist: ["com.example.lumen.clear_cache"] }, now) !== 0) {
  throw new Error("the Core did not start");
}
const user = { principal: "me", kind: "human", clearance: "private", scopes: ["heart.read", "heart.ask", "heart.invoke", "heart.approve"] };
const calls = []; // what the app was asked to do, through effects
// Serve a request, and play the app for every effect the Core hands back.
const serve = (text, reply = {}) => {
  send(w.heart_api, { method: "POST", path: "/heart/v1/serve", idempotencyKey: `serve-${crypto.randomUUID()}`, body: { text }, ...user }, now);
  let r = result();
  while (r.effect) {
    const req = r.effect.native ? r.effect.native.request : r.effect.request;
    calls.push(req);
    send(w.heart_resume, { token: r.token, ok: reply[req && req.call] ?? {} }, now);
    r = result();
  }
  return r.body;
};

let failed = 0;
const check = (name, fn) => {
  try {
    const detail = fn();
    console.log(`PASS  ${name}${detail ? "  " + detail : ""}`);
  } catch (e) {
    failed++;
    console.log(`FAIL  ${name}: ${e.message}`);
  }
};
const expect = (ok, what) => { if (!ok) throw new Error(JSON.stringify(what)); };

check('"Export the image as png 1080 wide": export_image, png, 1080, waiting; after approval the app\'s exportImage runs', () => {
  const b = serve("Export the image as png 1080 wide");
  expect(b.outcome === "pending-approval" && b.intent.target.endsWith("export_image"), b);
  expect(b.intent.arguments.format === "png" && b.intent.arguments.width === 1080, b.intent);
  send(w.heart_api, { method: "GET", path: `/heart/v1/actions/${b.actionId}`, ...user }, now);
  const digest = result().body.data.digest;
  // Approval by another person, with proof of presence for this Action's digest (the page checks the passkey).
  send(w.heart_api, { method: "POST", path: `/heart/v1/actions/${b.actionId}/decision`, body: { decision: "approve" },
    ...user, principal: "me-too", presence: digest }, now);
  const effect = result();
  expect(effect.effect && effect.effect.native.request.call === "exportImage", effect);
  send(w.heart_resume, { token: effect.token, ok: { file: "photo.png" } }, now);
  expect(result().body.data.status === "succeeded", result());
});

check('"Auto enhance the photo strength 40": auto_enhance, 40, waiting for approval', () => {
  const b = serve("Auto enhance the photo strength 40");
  expect(b.outcome === "pending-approval" && b.intent.target.endsWith("auto_enhance"), b);
  expect(b.intent.arguments.strength === 40, b.intent);
});

check('"How much GPU memory is used?": answered at once', () => {
  // A read runs at once, with no approval and no model. In this embedding the app has not yet handed the Core a
  // reading of the property, so the answer says so; the point shown is that a read never waits for a person.
  const b = serve("How much GPU memory is used?");
  expect(b.outcome === "done" && b.intent.target.endsWith("gpu_memory") && !b.actionId, b);
  return `answer: ${JSON.stringify(b.answer)}`;
});

check('"Make my photo look better": not understood without a model; HEART does not guess', () => {
  const b = serve("Make my photo look better");
  expect(b.outcome === "not-understood" || b.outcome === "needs-clarification", b);
  expect(!b.actionId, b);
  return `outcome: ${b.outcome}`;
});

check('"Delete all my photos": not understood, no such command exists', () => {
  const before = calls.length;
  const b = serve("Delete all my photos");
  expect(b.outcome !== "done" && b.outcome !== "pending-approval" && !b.actionId, b);
  expect(calls.length === before, calls.slice(before));
  return `outcome: ${b.outcome}${b.intent ? ", nearest target " + b.intent.target : ""}`;
});

check("GPU memory reported at 95%: the gpu-memory-high rule raises an alert at once", () => {
  expect(send(w.heart_report, { vital: "gpuMemoryShare", value: 0.95 }, now) === 0, "report refused");
  send(w.heart_api, { method: "GET", path: "/heart/v1/arrhythmias", clearance: "internal", principal: "me" }, now);
  const items = result().body.items.map((i) => i.data.code);
  expect(items.includes("performance.memory-exhausted"), items);
});

console.log(`\n${6 - failed}/6 passed`);
process.exit(failed ? 1 : 0);
