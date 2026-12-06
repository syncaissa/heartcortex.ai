// HEART Basic starter for Node.js. Template: heart/embeddedstandard/javascript-node/v1.2611.6
// SPDX-License-Identifier: Apache-2.0
//
// Gives you HEART Basic at Autonomy Level A1: the Card, the Pulse and alerts,
// a check of the main job every PULSE_SEC seconds, and escalation to a person.
// No dependencies, no internet, no AI model needed. Run: node heart.mjs
// Change the lines marked CHANGE, and write checkMainFunction().
//
// Restart and shutdown (optional, off by default, API Standard 13.2 rule 3): set LIFECYCLE = true, or
// HEART_LIFECYCLE=1. The program makes an owner key once, shows it once, and keeps only its SHA-256 in LIFECYCLE_FILE
// (the Basic credential profile, API Standard 8.2). To replace it, remove ownerKeySha256 there and restart.
// With it, POST /heart/v1/lifecycle/restart restarts the program gracefully: beforeLifecycle() lets the product
// finish its work first, and if it cannot by timeoutSec the restart fails and is never forced. A force restart,
// and a shutdown only a person can undo, are destructive: they need a person's proof of presence. This starter
// can check no proof method and keeps no waiting Actions, so they answer 403 presence-required, and a request
// that sends presence answers 403 presence-invalid. Do those at the device.
// A request may name its Action with actionId (a UUID). Every lifecycle POST needs an Idempotency-Key header
// (API Standard 5.5): a repeat with the same key and body returns the first answer and runs nothing, and keys
// are kept for 24 hours, across restarts. GET /heart/v1/actions lists the Actions, newest first, and
// POST /heart/v1/actions/{id}/decision answers 409 conflict, because no Action here ever waits for a decision.
import http from "node:http";
import { spawn } from "node:child_process";
import { createHash, randomBytes, randomUUID, timingSafeEqual } from "node:crypto";
import { existsSync, readFileSync, renameSync, writeFileSync } from "node:fs";

const TEMPLATE = "heart/embeddedstandard/javascript-node/v1.2611.6";
const SYSTEM_ID = "org.example.my-product"; // CHANGE: reverse-DNS name under a domain you own
const NAME = "My Product"; // CHANGE
const VERSION = "0.1.0"; // CHANGE
const INSTANCE = "unit-1"; // CHANGE: must not identify a person
const BIND = "127.0.0.1"; // Plain HTTP on loopback only. On a network, use TLS or a HEART Gateway.
const PORT = 43278; // CHANGE only if 43278 is taken: the Card then gives the real port
const PULSE_SEC = 30;
const LIFECYCLE = process.env.HEART_LIFECYCLE === "1"; // CHANGE: true to offer restart and shutdown
const LIFECYCLE_FILE = process.env.HEART_LIFECYCLE_FILE || "heart-lifecycle.json"; // owner key and lifecycle Actions: private
const WAKE_SOURCES = ["local"]; // CHANGE: what starts the product again after a shutdown ("local": a person or the service manager)
const RESTART_SEC = 10; // CHANGE: about how long a restart takes, for nextReachableAt
const API_ROOTS = new Set("actions ai arrhythmias artifacts ask audit batch brain capabilities card components config consents core custom data dependencies diagnostics evolution feedback fleet inbox lifecycle logs memory metrics native peers platform properties provisioning pulse reason receipts rhythm schedules security serve software subscriptions systems tending valve".split(" "));

// CHANGE: return { ok: true } while the product does its main job, else { ok: false, why: "plain words" }.
// This demo fails while a file named fault.flag exists.
function checkMainFunction() {
  return existsSync("fault.flag") ? { ok: false, why: "The product has stopped doing its main job. It needs attention." } : { ok: true };
}

// CHANGE: before a graceful restart or shutdown, stop taking new work and finish or save what is running.
// Resolve true when it is safe to go on, or false if it cannot be done by `deadline` (a Date.now() value): the
// operation then fails, and is never forced. This demo is busy while a file named busy.flag exists.
async function beforeLifecycle(operation, deadline) {
  while (existsSync("busy.flag")) {
    if (Date.now() > deadline) return false;
    await new Promise((r) => setTimeout(r, 200));
  }
  return true;
}

// CHANGE if your product restarts some other way. A restart starts this program again and ends this one; a
// shutdown ends it. Under a service manager, exit with a code it restarts on instead (systemd: process.exit(75)
// with RestartForceExitStatus=75), and make sure a clean exit (0) is not restarted.
function carryOut(operation) {
  if (operation === "restart") spawn(process.execPath, process.argv.slice(1), { stdio: "inherit" }).unref();
  process.exit(0);
}

// CHANGE: tell a person, by a route the owner chose.
function escalate(alert) {
  console.error(`HEART escalate: ${alert.summary}`);
}

const state = { sequence: 0, status: "unknown", alerts: [], actions: new Map(), phase: "running", since: null, keyHash: null, keys: new Map() };
const now = () => new Date().toISOString().replace(/\.\d+Z$/, "Z");
const envelope = (type, data, privacy = "public") => ({ specversion: "1.0", id: randomUUID(), source: `/heart/${SYSTEM_ID}/${INSTANCE}`, type,
  time: now(), datacontenttype: "application/json", heartversion: "1.0", heartprivacy: privacy, data });
const publicAlert = (a) => Object.fromEntries(["id", "code", "severity", "status", "detectedAt", "resolvedAt"].filter((k) => k in a).map((k) => [k, a[k]]));

function tend() {
  const { ok, why } = checkMainFunction();
  state.sequence += 1;
  const open = state.alerts.find((a) => a.status !== "resolved");
  if (!ok && !open) {
    const alert = { id: randomUUID(), code: "system.main-function-lost", severity: "critical",
      status: "escalated", detectedAt: now(), summary: "Main function lost", explanation: why };
    state.alerts = [...state.alerts, alert].slice(-100);
    escalate(alert);
  }
  if (ok && open) Object.assign(open, { status: "resolved", resolvedAt: now() });
  state.status = ok ? "healthy" : "failing";
}

// ---------------------------------------------------------------- Lifecycle: restart and shutdown (optional)
const STANDARD_OPS = new Set("restart shutdown sleep wake drain reload power-cycle safe-mode maintenance-on maintenance-off reset-config reset-network clear-data factory-reset decommission".split(" "));
const LIFECYCLE_OPS = ["restart", "shutdown"];
const REQUEST_FIELDS = new Set("operation mode target timeoutSec drainSec delaySec depth wakeAt durationSec reason".split(" "));
const PROOF_FIELDS = new Set(["actionId", "presence"]); // a person's proof with the request (API Standard 6.3), never the arguments
const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const IDEMPOTENCY_MS = 86400 * 1000; // how long an Idempotency-Key is kept (API Standard 5.5)
const IDEMPOTENCY_MAX = 256; // keys kept at once; more in 24 hours answer 429 rather than forget one early
const stamp = (ms) => new Date(ms).toISOString().replace(/\.\d+Z$/, "Z");

// RFC 8785 JSON for the values a JSON body can hold: objects with sorted keys, arrays, strings, numbers, booleans, null.
const canonical = (v) => (Array.isArray(v) ? `[${v.map(canonical).join(",")}]`
  : v && typeof v === "object" ? `{${Object.keys(v).sort().map((k) => `${JSON.stringify(k)}:${canonical(v[k])}`).join(",")}}` : JSON.stringify(v));
const sha256 = (t) => createHash("sha256").update(t).digest("hex");

// Keeps the 20 newest Actions, and every Action a kept Idempotency-Key answered with.
function lifecycleSave() {
  const named = new Set([...state.keys.values()].map((k) => k.action));
  const ordered = [...state.actions.values()].sort((a, b) => a.createdAt.localeCompare(b.createdAt));
  const actions = ordered.filter((a, i) => i >= ordered.length - 20 || named.has(a.id));
  writeFileSync(`${LIFECYCLE_FILE}.tmp`, JSON.stringify({ ownerKeySha256: state.keyHash, actions, idempotency: [...state.keys.values()] }), { mode: 0o600 });
  renameSync(`${LIFECYCLE_FILE}.tmp`, LIFECYCLE_FILE);
}

// The owner key is made once from a cryptographic random source and shown once. Actions survive the restart,
// so the caller can read afterwards how its restart ended.
function lifecycleLoad() {
  const data = existsSync(LIFECYCLE_FILE) ? JSON.parse(readFileSync(LIFECYCLE_FILE, "utf8")) : {};
  const sha = (t) => createHash("sha256").update(t).digest("hex");
  if (data.ownerKey) data.ownerKeySha256 = sha(data.ownerKey); // kept in clear by an older version: keep only its hash
  delete data.ownerKey;
  if (!data.ownerKeySha256) {
    const key = randomBytes(32).toString("base64url");
    data.ownerKeySha256 = sha(key);
    // CHANGE for a product: show this to the owner once (screen, label, setup app), never online.
    console.error(`HEART: lifecycle owner key (shown once, keep it safe): ${key}`);
  }
  for (const a of data.actions || []) {
    if (a.status === "running") Object.assign(a, { status: "succeeded", updatedAt: now(), result: { note: `${a.operation.split("/").pop()} done; running again` } });
    state.actions.set(a.id, a);
  }
  state.keyHash = data.ownerKeySha256;
  for (const k of data.idempotency || []) if (Date.now() - k.at < IDEMPOTENCY_MS) state.keys.set(k.scope, k);
  lifecycleSave();
}

// The owner key, compared by its SHA-256 in constant time (API Standard 8.2).
function isOwner(req) {
  const auth = req.headers.authorization || "";
  if (!state.keyHash || !auth.startsWith("Bearer ")) return false;
  const got = Buffer.from(createHash("sha256").update(auth.slice(7)).digest("hex")), want = Buffer.from(state.keyHash);
  return got.length === want.length && timingSafeEqual(got, want);
}

// Checks a request (API Standard 13.2 rule 3). Returns { problem: [status, code, detail] } or { risk }.
function lifecycleCheck(op, body) {
  const bad = (detail) => ({ problem: [400, "invalid-request", detail] });
  if (!body || typeof body !== "object" || Array.isArray(body)) return bad("The body must be a JSON object");
  const unknown = Object.keys(body).filter((k) => !REQUEST_FIELDS.has(k) && !PROOF_FIELDS.has(k));
  if (unknown.length) return bad(`Unknown fields: ${unknown.join(", ")}`);
  if ("presence" in body && body.actionId === undefined) return bad("presence needs actionId: the Action whose digest it proves");
  const p = body.presence;
  if ("presence" in body && !(p && typeof p === "object" && !Array.isArray(p) && Object.keys(p).sort().join() === "digest,method,proof"
    && Object.values(p).every((v) => typeof v === "string" && v))) return bad('presence is {"method", "digest", "proof"}');
  if ("actionId" in body && !(typeof body.actionId === "string" && UUID_RE.test(body.actionId))) return bad("actionId must be a UUID");
  if ((body.operation ?? op) !== op) return bad("operation in the body must equal the one in the path");
  if (!["graceful", "force"].includes(body.mode ?? "graceful") || !["system", "heart"].includes(body.target ?? "system")) {
    return bad("mode is graceful or force; target is system or heart (this program has no components)");
  }
  for (const k of ["timeoutSec", "drainSec", "delaySec"]) {
    if (k in body && !(Number.isInteger(body[k]) && body[k] >= 0 && body[k] <= 86400)) return bad(`${k} must be a whole number of seconds up to 86400`);
  }
  if ((body.delaySec ?? 0) > 0) return bad("delaySec needs the schedules module, which this system does not offer");
  const destructive = body.mode === "force" || (op === "shutdown" && WAKE_SOURCES.every((w) => w === "none" || w === "local"));
  const args = Object.fromEntries(Object.entries(body).filter(([k]) => !PROOF_FIELDS.has(k)));
  return { risk: destructive ? "destructive" : "write", args, actionId: body.actionId?.toLowerCase() };
}

async function lifecycleRun(a) {
  const op = a.operation.split("/").pop(), timeout = a.arguments.timeoutSec ?? 60, deadline = Date.now() + timeout * 1000;
  let ready = false;
  try {
    ready = (await beforeLifecycle(op, deadline)) && Date.now() <= deadline;
  } catch (e) {
    console.error(`HEART: beforeLifecycle failed: ${e}`); // a failing hook fails the operation, never the HEART
  }
  if (!ready) {
    delete a.nextReachableAt;
    Object.assign(a, { status: "failed", updatedAt: now(), error: `The product could not finish its work within ${timeout} s, so the ${op} did not happen. It was not forced: ask again, or do a force restart at the device.` });
    return lifecycleSave();
  }
  state.phase = "stopping";
  a.updatedAt = now();
  lifecycleSave();
  setTimeout(() => carryOut(op), 300); // let the reply reach the caller
}

// Returns { problem } or { action, start }: start() begins the work once the answer is recorded.
function lifecyclePost(op, body) {
  const checked = lifecycleCheck(op, body);
  if (checked.problem) return checked;
  if (checked.actionId && state.actions.has(checked.actionId)) return { problem: [409, "conflict", "This actionId was already used"] };
  if ("presence" in body) {
    return { problem: [403, "presence-invalid", "This starter cannot check any proof of presence method. Do it at the device."] };
  }
  if (checked.risk === "destructive") {
    return { problem: [403, "presence-required", `A ${op === "restart" ? "force restart" : op} needs a person's proof of presence, which this starter cannot check. Do it at the device.`] };
  }
  const id = checked.actionId || randomUUID(), operation = `POST /heart/v1/lifecycle/${op}`, args = checked.args;
  const a = { id, operation, status: "running", risk: checked.risk, physical: false,
    digest: sha256(canonical({ system: SYSTEM_ID, id, operation, arguments: args, physical: false })),
    createdAt: now(), updatedAt: now(), initiator: { kind: "human" }, arguments: args, cancellable: false };
  if (op === "shutdown") Object.assign(a, { nextReachableAt: null, nextReachableNote: "Starts again only when a person or the service manager starts it" });
  else a.nextReachableAt = stamp(Date.now() + (RESTART_SEC + (args.timeoutSec ?? 60)) * 1000);
  state.actions.set(id, a);
  lifecycleSave();
  return { action: a, start: () => lifecycleRun(a) };
}

// Runs post() once per Idempotency-Key (API Standard 5.5). Keys are scoped to the caller (the owner key) and the
// operation. A repeat with the same body gets the first answer and runs nothing; another body gets 422.
function idempotent(operation, key, body, post) {
  const scope = sha256(`${state.keyHash}\n${operation}\n${key}`), digest = sha256(canonical(body));
  for (const [s, k] of state.keys) if (Date.now() - k.at >= IDEMPOTENCY_MS) state.keys.delete(s);
  const seen = state.keys.get(scope);
  if (seen) {
    if (seen.body !== digest) return { problem: [422, "idempotency-conflict", "This Idempotency-Key was used with another body"] };
    if (seen.problem) return { problem: seen.problem };
    const action = state.actions.get(seen.action);
    return action ? { action } : { problem: [409, "conflict", "This Idempotency-Key was used, and its Action is no longer kept"] };
  }
  if (state.keys.size >= IDEMPOTENCY_MAX) return { problem: [429, "rate-limited", "Too many changing requests in 24 hours: try again later"] };
  const out = post(body);
  state.keys.set(scope, { scope, body: digest, at: Date.now(), ...(out.problem ? { problem: out.problem } : { action: out.action.id }) });
  lifecycleSave();
  out.start?.();
  return out;
}

// GET /heart/v1/actions: newest first, limit up to 500 (default 100), an opaque cursor, optional status.
function actionsPage(query) {
  const q = new URLSearchParams(query);
  const limit = Number(q.get("limit") ?? "100");
  if (!Number.isInteger(limit) || limit < 1 || limit > 500) return { problem: [400, "invalid-request", "limit is a whole number from 1 to 500"] };
  let items = [...state.actions.values()].sort((a, b) => a.createdAt.localeCompare(b.createdAt)).reverse();
  if (q.has("status")) items = items.filter((a) => a.status === q.get("status"));
  let start = 0;
  if (q.has("cursor")) {
    const after = Buffer.from(q.get("cursor"), "base64url").toString();
    start = items.findIndex((a) => a.id === after) + 1;
    if (!start) return { problem: [400, "invalid-request", "Unknown cursor"] };
  }
  const page = items.slice(start, start + limit);
  const nextCursor = start + limit < items.length && page.length ? Buffer.from(page.at(-1).id).toString("base64url") : null;
  return { page: { items: page.map((a) => envelope("heart.action", a, "internal")), nextCursor } };
}

// POST /heart/v1/actions/{id}/decision (API Standard 6.3). No Action here ever waits for a decision: a destructive
// request is refused at once, and a running one cannot be cancelled. So every decision on a known Action is 409.
function actionDecide(id, body) {
  const ok = body && typeof body === "object" && !Array.isArray(body) && ["approve", "deny", "cancel"].includes(body.decision)
    && Object.keys(body).every((k) => ["decision", "note", "presence"].includes(k)) && (body.note === undefined || (typeof body.note === "string" && body.note.length <= 2000));
  if (!ok) return [400, "invalid-request", 'Send {"decision": "approve" | "deny" | "cancel", "note"?, "presence"?}'];
  const a = state.actions.get(id);
  if (!a) return [404, "not-found", "No such Action"];
  return [409, "conflict", `This Action is ${a.status}: it cannot be ${body.decision === "cancel" ? "cancelled" : "decided"} now`];
}

function readBody(req) {
  return new Promise((resolve) => {
    let raw = "";
    req.on("data", (c) => { raw += c; if (raw.length > 4096) req.destroy(); });
    req.on("end", () => { try { resolve(raw ? JSON.parse(raw) : {}); } catch { resolve(null); } });
  });
}

async function handleLifecycle(req, res, op) {
  if (!STANDARD_OPS.has(op) && !/^x-[a-z0-9][a-z0-9-]*$/.test(op)) return problem(res, 404, "not-found", "No such lifecycle operation");
  if (!isOwner(req)) return problem(res, 401, "unauthenticated", "Use: Authorization: Bearer <owner key>");
  if (!LIFECYCLE_OPS.includes(op)) return problem(res, 501, "not-implemented", `This system does not offer ${op}`);
  const key = req.headers["idempotency-key"];
  if (!key || key.length < 8 || key.length > 255) {
    return problem(res, 400, "invalid-request", "This request changes something: send an Idempotency-Key header of 8 to 255 characters, and the same key on any retry");
  }
  const body = await readBody(req);
  if (!body || typeof body !== "object" || Array.isArray(body)) return problem(res, 400, "invalid-request", "The body must be a JSON object of at most 4096 bytes");
  const out = idempotent(`POST /heart/v1/lifecycle/${op}`, key, body, (b) => lifecyclePost(op, b));
  if (out.problem) return problem(res, ...out.problem);
  send(res, 202, envelope("heart.action", out.action, "internal"), undefined, { Location: `/heart/v1/actions/${out.action.id}` });
}

function send(res, status, body, type = "application/cloudevents+json", extra = {}) {
  const raw = JSON.stringify(body);
  res.writeHead(status, { "Content-Type": type, "Content-Length": Buffer.byteLength(raw), "Heart-Version": "1.0", ...extra });
  res.end(raw);
}
const problem = (res, status, code, detail) => send(res, status, { type: `https://heartcortex.ai/problems/${code}`,
  title: code.replaceAll("-", " "), status, detail, code }, "application/problem+json", status === 429 ? { "Retry-After": "3600" } : {});

function handle(req, res, port) {
  const path = req.url.split("?")[0].replace(/\/+$/, "");
  const parts = path.split("/");
  const owner = LIFECYCLE && isOwner(req);
  if (LIFECYCLE && req.method === "POST" && parts.length === 5 && parts[1] === "heart" && parts[2] === "v1" && parts[3] === "lifecycle") {
    return handleLifecycle(req, res, parts[4]);
  }
  if (LIFECYCLE && req.method === "POST" && parts.length === 6 && parts[1] === "heart" && parts[2] === "v1" && parts[3] === "actions" && parts[5] === "decision") {
    if (!owner) return problem(res, 401, "unauthenticated", "Use: Authorization: Bearer <owner key>"); // idempotent by itself: no key needed
    return readBody(req).then((body) => problem(res, ...actionDecide(parts[4], body)));
  }
  if (req.method === "GET") {
    if (path === "/.well-known/heart-card.json") {
      const card = { system: { id: SYSTEM_ID, name: NAME, version: VERSION }, featureSet: "basic",
        bindings: ["http-server"], endpoints: { api: `http://${BIND}:${port}/heart/v1` }, pulse: { intervalSec: PULSE_SEC },
        modules: LIFECYCLE ? ["lifecycle"] : [], shares: { pulse: "public" }, autonomy: { level: 1 }, template: TEMPLATE };
      if (owner) card.lifecycle = { operations: LIFECYCLE_OPS, wakeSources: WAKE_SOURCES }; // internal: only with the owner key
      return send(res, 200, envelope("heart.card", card));
    }
    if (LIFECYCLE && path === "/heart/v1/lifecycle") {
      const view = owner ? { phase: state.phase, allowed: LIFECYCLE_OPS, since: state.since, wakeSources: WAKE_SOURCES } : { phase: state.phase };
      return send(res, 200, envelope("heart.lifecycle", view, owner ? "internal" : "public"));
    }
    if (LIFECYCLE && path === "/heart/v1/actions") {
      if (!owner) return problem(res, 401, "unauthenticated", "Use: Authorization: Bearer <owner key>");
      const out = actionsPage(req.url.split("?")[1] || "");
      return out.problem ? problem(res, ...out.problem) : send(res, 200, out.page, "application/json");
    }
    if (LIFECYCLE && path.startsWith("/heart/v1/actions/")) {
      if (!owner) return problem(res, 401, "unauthenticated", "Use: Authorization: Bearer <owner key>");
      const found = parts.length === 5 ? state.actions.get(parts.pop()) : undefined;
      return found ? send(res, 200, envelope("heart.action", found, "internal")) : problem(res, 404, "not-found", "No such Action");
    }
    if (path === "/heart/v1/pulse") {
      return send(res, 200, envelope("heart.pulse", { system: { id: SYSTEM_ID, name: NAME, version: VERSION, instance: INSTANCE },
        status: state.status, sequence: state.sequence, intervalSec: PULSE_SEC }));
    }
    if (path === "/heart/v1/arrhythmias") {
      return send(res, 200, { items: [...state.alerts].reverse().map((a) => envelope("heart.arrhythmia", publicAlert(a))), nextCursor: null }, "application/json");
    }
    if (path.startsWith("/heart/v1/arrhythmias/")) {
      const found = state.alerts.find((a) => a.id === path.split("/").pop());
      return found ? send(res, 200, envelope("heart.arrhythmia", publicAlert(found))) : problem(res, 404, "not-found", "No such alert");
    }
  }
  if (parts[1] === "heart" && parts[2] === "v1" && API_ROOTS.has(parts[3])) return problem(res, 501, "not-implemented", "Not offered by this system");
  problem(res, 404, "not-found", "No such operation");
}

state.since = now();
if (LIFECYCLE) lifecycleLoad();
tend();
setInterval(tend, PULSE_SEC * 1000);
const server = http.createServer((req, res) => handle(req, res, PORT));
server.once("error", (e) => {
  console.error(`HEART: cannot bind ${PORT}: ${e.message}. Free it, or set PORT to another port: the Card then gives the real port`);
  process.exit(1);
});
server.listen(PORT, BIND, () => console.error(JSON.stringify({ heart: TEMPLATE, listening: `${BIND}:${PORT}` })));
