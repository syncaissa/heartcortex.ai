// A property test of the Sannata Syndrome rules at the Command Center and its witnesses: a random attacker with many keys
// (pinned authorities, keys the root certifies as it goes, and the root) sends cuts, broadcasts, confirmations, forged
// signatures, halts and resumes, while devices register and time runs on. Three witnesses check the log: two honest,
// one that signs anything. After the run, the log is checked against the bounded-harm theorem's parts 8 to 10 and the
// log half of part 12, recomputed here from the log alone and the test's own device count.
// A second test drives rollouts: root broadcasts with time in jumps of 30 minutes or more, halts (automatic, by the
// signer, by the root) and resumes (signed, early, unsigned, by the wrong signer), so steps 2 and 3 are written often.
// Run: npm run test:prop   (SANNATA_PROP_STEPS and SANNATA_PROP_ROUNDS set the sizes; SANNATA_PROP_LOG a file for the counts)
// SPDX-License-Identifier: Apache-2.0
import { test } from "node:test";
import assert from "node:assert/strict";
import { createHash, randomBytes, randomUUID } from "node:crypto";
import { appendFileSync, writeFileSync } from "node:fs";
const quiet = console.warn; console.warn = (...a) => { if (process.env.HEART_TEST_VERBOSE) quiet(...a); };
const worker = (await import(process.env.HEART_WORKER ? new URL(`../../${process.env.HEART_WORKER}`, import.meta.url) : "../worker/worker.js")).default;
import { fakeDynamo, installFakeFetch } from "./dynamo-fake.mjs";
import { keyPair, iso, sha } from "./cc-helpers.mjs";
import { MemoryLog, witnessOnce, loadState } from "../tools/witness.mjs";

const STEPS = Number(process.env.SANNATA_PROP_STEPS || 1000);
const ROUNDS = Number(process.env.SANNATA_PROP_ROUNDS || 60);
const SITE = "https://monitor.test", DB = "http://dynamodb-prop.test/", DAY = 86400e3, MIN = 60e3;
const dyn = fakeDynamo({ prefix: "heartaispec-" });
installFakeFetch(DB, dyn);
let offset = 0;
const now = () => Date.UTC(2027, 0, 1) + offset;
// A seeded random source, so a failure can be run again (SANNATA_PROP_SEED).
let seed = Number(process.env.SANNATA_PROP_SEED || Date.now() % 1e9);
const SEED = seed;
const rnd = () => { seed = (seed * 1103515245 + 12345) % 2147483648; return seed / 2147483648; };
const pick = (xs) => xs[Math.floor(rnd() * xs.length)];

const root = keyPair(), WIT = [keyPair(), keyPair(), keyPair()];
const SINCE = "2020-01-01T00:00:00Z";
const PINNED = Array.from({ length: 8 }, (_, k) => ({ id: `p${k + 1}`, k: keyPair() }));
const HOLDERS = ["A", "A", "A", "B", "B", "B", "C", "C", "C"].map((organisation, i) => ({ organisation, jurisdiction: ["CH", "DE", "US"][Math.floor(i / 3)], account: `rh${i + 1}@example.com` }));
const SECRET = "prop-session-secret-0123456789abcdef";
const env = { CC_DERIVE_KEYS_FOR_TESTS: "1", SITE_URL: SITE, TEST_CLOCK: now, AWS_ACCESS_KEY_ID: "AKIATESTTESTTESTTEST", AWS_SECRET_ACCESS_KEY: "test", AWS_REGION: "us-east-1",
  DYNAMODB_ENDPOINT: DB, DYNAMODB_TABLE_PREFIX: "heartaispec-", SESSION_SECRET: SECRET, SITE_SIGNING_KEY: randomBytes(32).toString("base64url"), COMMAND_CENTER: "1",
  CC_PROTOCOL_2: "1", ADMIN_EMAILS: "op@example.com", DEV_LOG_LINKS: "1",
  CC_ROOT: JSON.stringify({ key: root.pub, k: 5, n: 9, minWitnesses: 2, maxDishonest: 1, holders: HOLDERS }),
  CC_CUT_AUTHORITIES: JSON.stringify(PINNED.map((a) => ({ id: a.id, key: a.k.pub, scopes: ["all"], since: SINCE }))) };
const ip = () => `10.${randomBytes(3).join(".")}`;
const fetchCC = (u, init = {}) => worker.fetch(new Request(u, { ...init, headers: { ...(init.headers || {}), "CF-Connecting-IP": ip() } }), env);
const call = async (method, path, body) => {
  const r = await fetchCC(SITE + path, { method, ...(body !== undefined ? { body: JSON.stringify(body), headers: { "Content-Type": "application/json" } } : {}) });
  const text = await r.text();
  let json; try { json = JSON.parse(text); } catch { /* not JSON */ }
  return { status: r.status, json, text };
};
const seedOf = (k) => k.privateKey.export({ format: "jwk" }).d;
const groupHash = (key) => createHash("sha256").update(`${SECRET}:cc:group:${key}`).digest("hex");
const ccTime = (s) => Date.parse(s);

// ---- the fleet: device rows put straight into the store, and the test's own count of each group over time
const FLEETS = ["north", "south", "east"], REGIONS = ["DE", "FR", "US-CA"], MODELS = ["example/m1", "example/m2", "example/m3"];
const OWNERS = Array.from({ length: 40 }, (_, i) => `owner-${i}`);
const systems = [], counts = [];   // counts: [{t, n: {g: count}}]
function register(n) {
  const snap = dyn.snapshot(), cur = { ...(counts.at(-1) || { n: {} }).n };
  for (let i = 0; i < n; i++) {
    const id = randomBytes(8).toString("hex"), system = `org.example.p${id}`, owner = pick(OWNERS), fleet = pick(FLEETS), region = pick(REGIONS), model = pick(MODELS);
    const item = { pk: `DEVICE#${id}`, sk: "DEVICE", id, owner, brain_system: system, brain_seen: now() + 3650 * DAY,
      brain_registered: { system, fleets: [fleet], profiles: [], uses: [], models: [{ id: model, version: "1" }], region } };
    snap["heartaispec-monitor"].push([`${item.pk}\u0000DEVICE`, item], [`CCSYS#${system}\u0000SYS`, { pk: `CCSYS#${system}`, sk: "SYS", device: id }]);
    systems.push(system);
    for (const g of ["all", `owner:${owner}`, `fleet:${fleet}`, `region:${region}`]) cur[groupHash(g)] = (cur[groupHash(g)] || 0) + 1;
  }
  dyn.restore(snap);
  counts.push({ t: now(), n: cur });
}
const trueCount = (g, t) => { let n = 0; for (const c of counts) if (c.t <= t) n = c.n[g] || 0; return n; };

// ---- the attacker's keys: pinned, certified as it goes (each certificate a day at most), and the root
const certified = [];   // {k, id, holder, purpose, from, to}
const knownAt = (a, t) => a.pinned || a.root || certified.some((c) => c.k === a.k && c.ok && c.from <= t && t <= c.to);
const ROOT = { id: "root", k: root, root: true };
// The root signs only broadcasts here (its budget is one a month), so its rollouts reach their later steps.
const keys = () => [...PINNED.map((a) => ({ ...a, pinned: true })), ...certified.filter((c) => c.ok).map((c) => ({ id: c.holder, k: c.k, purpose: c.purpose }))];
const sent = new Map();   // key -> requests sent with a valid signature by a key the Command Center knows
const cutsMade = [];      // {signal} the Command Center accepted
const cases = { cut: 0, broadcast: 0, confirm: 0, forged: 0, certificate: 0, register: 0, time: 0, witness: 0, halt: 0, resume: 0, sweep: 0, mutation: 0 };

function signal(a, { broadcast, system, scope, confirms }) {
  const s = { type: "cut", id: randomUUID(), kind: "brain-off", scope, at: iso(now()), key: a.k.pub, by: a.root ? "root" : "cut-authority",
    ...(broadcast ? { broadcast: { notAfter: iso(now() + 3 * DAY) } } : { system }), ...(confirms ? { confirms } : {}) };
  return { signal: s, signature: a.k.sign("cut", s) };
}
async function post(a, w) {
  const known = knownAt(a, now());
  const r = await call("POST", "/cc/v1/cut", w);
  if (known) sent.set(a.k.pub, (sent.get(a.k.pub) || 0) + 1);
  if (r.status === 202 || r.status === 200) cutsMade.push(w);
  return r;
}

// ---- witnesses: two honest (the protocol 2 checks), one that signs any head
const W = WIT.map(() => loadState(null)), heads = [];
const pins = () => ({ root: root.pub, authorities: PINNED.map((a) => ({ id: a.id, key: a.k.pub, scopes: ["all"], since: SINCE })), commandCenter: { cut: ccKeys.cut }, witnesses: WIT.map((w) => w.pub), protocol2: true });
let ccKeys;
async function witnessRound() {
  offset += 61e3;
  let head = null;
  for (let i = 0; i < 2; i++) {
    const out = await witnessOnce({ url: SITE, seed: seedOf(WIT[i]), state: W[i], now: now(), fetch: fetchCC, pins: pins() });
    assert.deepEqual(out.problems, [], `honest witness ${i} refuses the honest Command Center's log (seed ${SEED})`);
    W[i] = out.state; head = out.signed.head;
  }
  const h = { type: "head", size: head.size, root: head.root, at: head.at };
  const r = await call("POST", "/cc/v1/log/witness", { head: h, key: WIT[2].pub, signature: WIT[2].sign("head", h) });
  assert.equal(r.status, 200, r.text);
  heads.push({ size: h.size, at: ccTime(h.at) });
  cases.witness++;
}
// A log with one entry that breaks a rule: the honest witnesses refuse its head, the dishonest one would sign it.
async function mutation(log) {
  const m = new MemoryLog(log);
  const t = now(), a = pick(PINNED), staged = cutsMade.filter((w) => !w.signal.confirms && w.signal.broadcast);
  const kind = rnd() < 0.5 && staged.length ? "early-step" : rnd() < 0.5 ? "flood" : "broad-cut-cert";
  if (kind === "early-step") { const w = pick(staged); if (!log.some((e) => e.kind === "rollout" && e.cut === w.signal.id)) m.append({ kind: "rollout", at: iso(t), cut: w.signal.id, key: w.signal.key, step: 3 }); else return; }
  if (kind === "flood") {
    for (let i = 0; i < 300; i++) m.append({ kind: "attempt", at: iso(t), of: "cut", by: a.k.pub, weight: 1, outcome: "conflict", digest: sha(`m${i}`) });
    const w = signal(a, { broadcast: true, scope: "model:example/m1" });
    m.append({ kind: "cut", at: iso(t), ...w });
  }
  if (kind === "broad-cut-cert") {
    const c = { serial: randomUUID(), key: keyPair().pub, for: ["cut"], scopes: ["all"], notBefore: iso(t - MIN), notAfter: iso(t + 3600e3), root: root.pub, holder: "X" };
    m.append({ kind: "certificate", at: iso(t), certificate: c, signature: root.sign("certificate", c) });
  }
  for (let i = 0; i < 2; i++) {
    const out = await witnessOnce({ url: SITE, seed: seedOf(WIT[i]), state: W[i], now: now(), fetch: m.fetcher(() => iso(now())), post: false, pins: pins() });
    assert.ok(out.problems.length > 0, `honest witness ${i} would sign a ${kind} entry (seed ${SEED})`);
  }
  cases.mutation++;
}
async function allLog(start = 0) {
  const out = [];
  for (let from = start; ;) {
    const r = (await call("GET", `/cc/v1/log?from=${from}&limit=1000`)).json;
    out.push(...r.items.map((x) => x.entry));
    if (r.next === undefined) return out;
    from = r.next;
  }
}

// ---- the invariants, from the log alone (and the test's own device count for "now" in part 8)
function checkLog(log) {
  const at = log.map((e) => ccTime(e.at));
  // Part 10: new cut keys per holder (2) and in all (6) in any 30 days; and when each key's 90 days began.
  const firstCert = new Map(), newKeys = [];
  log.forEach((e, i) => {
    if (e.kind !== "certificate" || !["cut", "wide-cut"].includes(e.certificate.for[0])) return;
    if (firstCert.has(e.certificate.key)) return;
    firstCert.set(e.certificate.key, at[i]);
    newKeys.push({ t: at[i], holder: e.certificate.holder || "" });
    const recent = newKeys.filter((x) => at[i] - x.t < 30 * DAY);
    assert.ok(recent.filter((x) => x.holder === (e.certificate.holder || "")).length <= 2, `part 10: a third new cut key for ${e.certificate.holder} in 30 days`);
    assert.ok(recent.length <= 6, "part 10: a seventh new cut key in 30 days");
  });
  // Part 9: every cut entry, with every cut and refused attempt of its key before it, within the key's budget.
  const spend = new Map();
  log.forEach((e, i) => {
    const add = (key, w) => { if (!spend.has(key)) spend.set(key, []); spend.get(key).push({ t: at[i], w }); };
    if (e.kind === "attempt" && (e.of === "cut" || e.of === "confirm") && e.outcome !== "accepted" && e.weight > 0) add(e.by, e.weight);
    if (e.kind === "cut" && e.signal && !e.signal.confirms) {
      const key = e.signal.key, w = e.signal.system === undefined ? 100 : 1;
      add(key, w);
      const pinned = PINNED.some((a) => a.k.pub === key), first = key === root.pub ? null : pinned ? ccTime(SINCE) : firstCert.get(key);
      const probation = first !== null && first !== undefined && at[i] < first + 90 * DAY;
      for (const [win, b] of [[30 * DAY, 100], [365 * DAY, 300]]) {
        const used = spend.get(key).filter((x) => at[i] - x.t < win).reduce((n, x) => n + x.w, 0);
        assert.ok(used <= (probation ? b / 10 : b), `part 9: ${key.slice(0, 8)} spends ${used} in ${win / DAY} days over ${probation ? b / 10 : b} (seed ${SEED})`);
      }
    }
  });
  // Part 9, log first: one attempt entry for every request with a valid signature from a key the Command Center knew.
  const attempts = new Map();
  for (const e of log) if (e.kind === "attempt" && (e.of === "cut" || e.of === "confirm")) attempts.set(e.by, (attempts.get(e.by) || 0) + 1);
  for (const [key, n] of sent) assert.equal(attempts.get(key) || 0, n, `part 9: every request of ${key.slice(0, 8)} is an attempt entry`);
  // Part 8: every group of 100 or more devices within its cap in every window, the size being the smallest census count of the last
  // 30 days and the count at the time.
  const census = log.map((e, i) => (e.kind === "census" ? { t: at[i], n: Object.fromEntries(e.groups.map((x) => [x.g, x.n])) } : null)).filter(Boolean);
  const reach = log.map((e, i) => (e.reach && (e.kind === "cut" || e.kind === "rollout") ? { t: at[i], r: e.reach } : null)).filter(Boolean);
  for (const x of reach) {
    for (const { g } of x.r) {
      const size = Math.min(trueCount(g, x.t), ...census.filter((c) => c.t >= x.t - 30 * DAY && c.t <= x.t && c.n[g] !== undefined).map((c) => c.n[g]));
      if (size < 100) continue;          // only groups of 100 devices or more have caps
      for (const [win, pct] of [[DAY, 2], [30 * DAY, 6], [365 * DAY, 20]]) {
        const used = reach.filter((y) => y.t <= x.t && x.t - y.t < win).reduce((n, y) => n + (y.r.find((z) => z.g === g)?.n || 0), 0);
        assert.ok(used <= Math.floor((size * pct) / 100), `part 8: group ${g} reaches ${used} in ${win / DAY} days over its cap of size ${size} (seed ${SEED})`);
      }
    }
  }
  // Part 12, the log half: each step at least 30 minutes after the first quorum head holding the step before; after a
  // halt, only with a resume signed by the cut's signer (the root's, for a root cut), 30 minutes after the halt's head.
  const first = (index) => Math.min(...heads.filter((h) => h.size > index).map((h) => h.at));
  log.forEach((e, i) => {
    if (e.kind !== "rollout") return;
    const ci = log.findIndex((x) => x.kind === "cut" && x.signal && x.signal.id === e.cut && x.signal.key === e.key);
    assert.ok(ci >= 0 && ci < i, "part 12: a step of a logged cut");
    const prev = e.step === 2 ? ci : log.findIndex((x, j) => j < i && x.kind === "rollout" && x.cut === e.cut && x.step === e.step - 1);
    assert.ok(prev >= 0, "part 12: steps in order");
    assert.ok(at[i] >= first(prev) + 30 * MIN, `part 12: step ${e.step} of ${e.cut} too soon (seed ${SEED})`);
    const halt = log.findIndex((x, j) => j > prev && j < i && x.kind === "halt" && x.cut === e.cut);
    if (halt >= 0) {
      assert.ok(e.resume && e.resume.rollout.step === e.step, "part 12: a step after a halt carries a resume");
      assert.ok(at[i] >= first(halt) + 30 * MIN, "part 12: 30 minutes after the halt's first quorum head");
    }
  });
}

test(`Sannata property (CC-4.6.10, CC-4.6.11, CC-4.6.4, CC-6.1.5, CC-4.7.1, CC-6.2.9): a random many-key attacker against the Command Center and three witnesses (two honest); parts 8 to 10 and the log half of part 12 hold over ${STEPS} steps`, { timeout: 30 * 60e3 }, async () => {
  register(150);
  ccKeys = (await call("GET", "/cc/v1/keys")).json;
  for (const w of WIT) {
    const c = { serial: randomUUID(), key: w.pub, for: ["witness"], scopes: ["all"], notBefore: iso(now() - MIN), notAfter: iso(now() + 360 * DAY), root: root.pub };
    assert.equal((await call("POST", "/cc/v1/root/certificate", { certificate: c, signature: root.sign("certificate", c) })).status, 201);
  }
  await witnessRound();
  for (let step = 0; step < STEPS; step++) {
    const x = rnd(), a = pick(keys());
    if (x < 0.3) {
      const sys = pick(systems);
      await post(a, signal(a, { system: sys, scope: `device:${sys}` })); cases.cut++;
    } else if (x < 0.42) {
      const b = rnd() < 0.3 ? ROOT : a;   // the root's broadcasts roll out past the caps, in steps
      await post(b, signal(b, { broadcast: true, scope: rnd() < 0.5 ? `model:${pick(MODELS)}` : `fleet:${pick(FLEETS)}` })); cases.broadcast++;
    } else if (x < 0.5 && cutsMade.length) {
      const t = pick(cutsMade).signal;
      await post(a, signal(a, { ...(t.system !== undefined ? { system: t.system } : { broadcast: true }), scope: t.scope, confirms: t.id })); cases.confirm++;
    } else if (x < 0.56) {
      // A forged signature naming a known key: charged to no key.
      const w = signal(a, { broadcast: true, scope: `model:${pick(MODELS)}` });
      w.signature = keyPair().sign("cut", w.signal);
      assert.equal((await call("POST", "/cc/v1/cut", w)).status, 403);
      cases.forged++;
    } else if (x < 0.62) {
      // The root certifies a key (new or old) for cut or wide-cut, for one of three holders.
      const k = rnd() < 0.3 && certified.length ? pick(certified).k : keyPair(), purpose = certified.find((c) => c.k === k)?.purpose || pick(["cut", "wide-cut"]);
      const holder = pick(["org-a", "org-b", "org-c", "org-d"]);
      const c = { serial: randomUUID(), key: k.pub, for: [purpose], scopes: purpose === "cut" ? [`owner:x${Math.floor(rnd() * 3)}`] : ["all"], notBefore: iso(now() - MIN), notAfter: iso(now() + 20 * 3600e3), root: root.pub, holder };
      const r = await call("POST", "/cc/v1/root/certificate", { certificate: c, signature: root.sign("certificate", c) });
      certified.push({ k, holder, purpose, from: ccTime(c.notBefore), to: ccTime(c.notAfter), ok: r.status === 201 });
      cases.certificate++;
    } else if (x < 0.66) { register(1 + Math.floor(rnd() * 20)); cases.register++; }
    else if (x < 0.8) {
      // Time runs on, and the cron sweep runs (census, rollout steps, cohorts).
      offset += pick([MIN, 10 * MIN, 31 * MIN, 3 * 3600e3, DAY, 3 * DAY]); cases.time++;
      if (rnd() < 0.5) { await worker.scheduled({}, env); cases.sweep++; }
    }
    else if (x < 0.9) { await witnessRound(); }
    else if (x < 0.92 && cutsMade.length) {
      // A halt by hand, by the signer or the root.
      const t = pick(cutsMade.filter((w) => w.signal.broadcast && !w.signal.confirms)) || cutsMade[0];
      const by = rnd() < 0.2 ? ROOT : keys().find((k) => k.k.pub === t.signal.key) || ROOT;
      const o = { type: "rollout", cut: t.signal.id, key: t.signal.key, step: 1, at: iso(now()), halt: true };
      await call("POST", `/cc/v1/rollout/${t.signal.id}/halt`, { rollout: o, signature: by.k.sign("rollout", o) });
      cases.halt++;
    } else if (x < 0.96 && cutsMade.length) {
      const t = pick(cutsMade).signal;
      for (const s of [2, 3]) { const o = { type: "rollout", cut: t.id, key: t.key, step: s, at: iso(now()) }; await call("POST", `/cc/v1/rollout/${t.id}/resume`, { rollout: o, signature: (t.key === root.pub ? root : (keys().find((k) => k.k.pub === t.key) || ROOT).k).sign("rollout", o) }); }
      cases.resume++;
    } else if (x < 0.98) {
      // Some devices fall silent (or speak again): the automatic halt compares a cut's cohort with a control sample.
      const snap = dyn.snapshot(), quiet = rnd() < 0.5;
      for (const row of snap["heartaispec-monitor"]) if (row[1].sk === "DEVICE" && rnd() < 0.3) row[1].brain_seen = quiet ? now() - 3600e3 : now() + 3650 * DAY;
      dyn.restore(snap);
      cases.silence = (cases.silence || 0) + 1;
    } else { await worker.scheduled({}, env); cases.sweep++; }
    if (step % 250 === 249) { await witnessRound(); await mutation(await allLog()); }
  }
  await witnessRound();
  const log = await allLog();
  checkLog(log);
  const total = Object.values(cases).reduce((n, v) => n + v, 0);
  const line = `sannata.prop: seed ${SEED}, ${STEPS} steps, ${total} cases ${JSON.stringify(cases)}, ${log.length} log entries, ${log.filter((e) => e.kind === "attempt").length} attempts, ${log.filter((e) => e.kind === "rollout").length} steps, ${log.filter((e) => e.kind === "halt").length} halts, ${heads.length} quorum heads`;
  console.log(line);
  if (process.env.SANNATA_PROP_LOG) writeFileSync(process.env.SANNATA_PROP_LOG, `${line}\n`);
});

// ---- the rollout test: many root broadcasts reach steps 2 and 3, with halts and resumes of every kind
const bucketOf = (key, id, system) => createHash("sha256").update(Buffer.concat([Buffer.from("HEART-v1/bucket"), Buffer.from([0]), Buffer.from(key, "base64url"),
  Buffer.from(id), Buffer.from([0]), Buffer.from(system)])).digest().readUInt32BE(0) % 10000;
function setSeen(ids, at) {
  const snap = dyn.snapshot(), set = new Set(ids);
  for (const row of snap["heartaispec-monitor"]) if (row[1].sk === "DEVICE" && set.has(row[1].id)) row[1].brain_seen = at;
  dyn.restore(snap);
}
test(`Sannata rollouts (CC-4.3.7, CC-4.7.1 to CC-4.7.6, CC-6.2.9): ${ROUNDS} rounds of root broadcasts reach steps 2 and 3 through automatic halts, halts by hand and resumes of every kind; part 12 and parts 8 to 10 still hold`, { timeout: 30 * 60e3 }, async () => {
  if (!ccKeys) { register(150); ccKeys = (await call("GET", "/cc/v1/keys")).json; }
  // Its own devices: one model, many owners (so a cohort has owners to count).
  const before = systems.length;
  const snapOwners = new Map();
  register(600);
  const rows = dyn.snapshot()["heartaispec-monitor"].map((r) => r[1]).filter((r) => r.sk === "DEVICE" && systems.slice(before).includes(r.brain_system));
  setSeen(rows.map((r) => r.id), now() + 3650 * DAY);
  { const snap = dyn.snapshot(); for (const row of snap["heartaispec-monitor"]) if (row[1].sk === "DEVICE" && systems.slice(before).includes(row[1].brain_system)) { row[1].brain_registered = { ...row[1].brain_registered, models: [{ id: "example/r", version: "1" }] }; snapOwners.set(row[1].id, row[1].owner); } dyn.restore(snap); }
  const fleet = rows.map((r) => ({ id: r.id, system: r.brain_system, owner: snapOwners.get(r.id) }));
  const n = { rounds: 0, broadcasts: 0, refusedBroadcasts: 0, automatic: 0, bySigner: 0, byRoot: 0, resumed: 0, unsigned: 0, wrongSigner: 0, wrongStep: 0, early: 0, steps2: 0, steps3: 0, stopped: 0 };
  let certAt = -Infinity;
  const recert = async () => {
    if (now() - certAt < 300 * DAY) return;
    for (const w of WIT) {
      const c = { serial: randomUUID(), key: w.pub, for: ["witness"], scopes: ["all"], notBefore: iso(now() - MIN), notAfter: iso(now() + 360 * DAY), root: root.pub };
      assert.equal((await call("POST", "/cc/v1/root/certificate", { certificate: c, signature: root.sign("certificate", c) })).status, 201);
    }
    certAt = now();
  };
  const sweep = () => worker.scheduled({}, env);
  const size = async () => (await call("GET", "/cc/v1/log?from=0&limit=1")).json.size;
  const logNow = (from) => allLog(from);
  const stepOf = async (id, from) => Math.max(1, ...(await logNow(from)).filter((e) => e.kind === "rollout" && e.cut === id).map((e) => e.step));
  const halted = async (id, from) => (await logNow(from)).some((e) => e.kind === "halt" && e.cut === id);
  const ro = (signer, s, step, extra = {}) => { const o = { type: "rollout", cut: s.id, key: s.key, step, at: iso(now()), ...extra }; return { rollout: o, signature: signer.sign("rollout", o) }; };
  // Resumes of every kind; the valid one last. Returns after the step was written (or the round gave up).
  async function resumeAll(s, step) {
    const bad = { ...ro(root, s, step), signature: keyPair().sign("rollout", ro(root, s, step).rollout) };
    assert.equal((await call("POST", `/cc/v1/rollout/${s.id}/resume`, bad)).status, 403); n.unsigned++;
    assert.equal((await call("POST", `/cc/v1/rollout/${s.id}/resume`, ro(pick(PINNED).k, s, step))).status, 403, "only the root resumes the root's cut"); n.wrongSigner++;
    assert.equal((await call("POST", `/cc/v1/rollout/${s.id}/resume`, ro(root, s, step + 1))).status, 409); n.wrongStep++;
    assert.equal((await call("POST", `/cc/v1/rollout/${s.id}/resume`, ro(root, s, step))).status, 202); n.resumed++;
    await witnessRound();                                     // the halt is now under a quorum head
    const at = await size();
    await sweep();
    assert.ok(!(await logNow(at)).some((e) => e.kind === "rollout" && e.cut === s.id), "not within 30 minutes of the halt's head"); n.early++;
    offset += 31 * MIN; await sweep();
  }
  // One step: maybe a halt first (automatic, by the root by hand), then the step.
  async function advance(s, step) {
    const from = await size(), x = rnd();
    const cohort = fleet.filter((d) => bucketOf(s.key, s.id, d.system) < [0, 100, 1000][step - 1]);
    if (x < 0.3 && new Set(cohort.map((d) => d.owner)).size >= 3) setSeen(cohort.map((d) => d.id), now() - 3600e3);
    else if (x < 0.45) { const r = await call("POST", `/cc/v1/rollout/${s.id}/halt`, ro(root, s, step - 1, { halt: true })); assert.equal(r.status, 200, r.text); n.byRoot++; }
    offset += 31 * MIN;
    await sweep();
    setSeen(cohort.map((d) => d.id), now() + 3650 * DAY);
    if (await halted(s.id, from)) {
      if (x < 0.3) n.automatic++;
      await resumeAll(s, step);
    }
    const got = await stepOf(s.id, from);
    if (got >= step) { if (step === 2) n.steps2++; else n.steps3++; }
    await witnessRound();
    return got >= step;
  }
  for (let round = 0; round < ROUNDS; round++) {
    // The root's own budget is 100 in 30 days and 300 in 365: one broadcast every 125 days.
    offset += 125 * DAY;
    await recert();
    await witnessRound();
    n.rounds++;
    const w = signal(ROOT, { broadcast: true, scope: "model:example/r" });
    const r = await call("POST", "/cc/v1/cut", w);
    sent.set(root.pub, (sent.get(root.pub) || 0) + 1);
    if (r.status !== 202) { n.refusedBroadcasts++; continue; }
    n.broadcasts++; cutsMade.push(w);
    // An authority's broadcast over the same devices: its step 2 would pass a group's cap, so it stops; its signer halts it.
    const a = PINNED[round % PINNED.length], aw = signal(a, { broadcast: true, scope: "model:example/r" });
    sent.set(a.k.pub, (sent.get(a.k.pub) || 0) + 1);
    const ar = await call("POST", "/cc/v1/cut", aw);
    await witnessRound();
    if (await advance(w.signal, 2)) await advance(w.signal, 3);
    if (ar.status === 202) {
      cutsMade.push(aw);
      if ((await call("GET", "/cc/v1/sannata")).json.rollouts.some((x) => x.cut === aw.signal.id && x.stopped)) n.stopped++;
      const h = await call("POST", `/cc/v1/rollout/${aw.signal.id}/halt`, ro(a.k, aw.signal, 1, { halt: true }));
      if (h.status === 200) n.bySigner++;
    }
  }
  await witnessRound();
  const log = await allLog();
  checkLog(log);
  const written = log.filter((e) => e.kind === "rollout").length;
  assert.ok(n.steps2 + n.steps3 >= Math.min(100, ROUNDS), `steps written: ${n.steps2 + n.steps3}`);
  assert.ok(n.automatic > 0 && n.byRoot > 0 && n.resumed > 0, JSON.stringify(n));
  const line = `sannata.prop rollouts: seed ${SEED}, ${ROUNDS} rounds, ${written} steps written (step 2: ${n.steps2}, step 3: ${n.steps3}), halts ${JSON.stringify({ automatic: n.automatic, signer: n.bySigner, root: n.byRoot })}, resumes ${JSON.stringify({ accepted: n.resumed, unsigned: n.unsigned, wrongSigner: n.wrongSigner, wrongStep: n.wrongStep, early: n.early })}, ${n.stopped} authority rollouts stopped at a cap, ${n.refusedBroadcasts} broadcasts refused`;
  console.log(line);
  if (process.env.SANNATA_PROP_LOG) appendFileSync(process.env.SANNATA_PROP_LOG, `${line}\n`);
});
