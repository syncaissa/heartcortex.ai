// The shared kill-switch vectors (specification_heartcortex/Version1/tools/killswitch/vectors.json, format
// heart-killswitch-vectors/2), run through the Command Center's own parsers and checks (worker.src.js) and the
// witness's (tools/witness.mjs).
//   b64     canonical base64url                     worker b64uStrict, witness b64uStrict
//   time    strict RFC 3339 UTC                      worker ccTimeParts, witness strictTime
//   jcs     I-JSON parse and RFC 8785                worker ccParseStrict + jcs / jcsAny
//   typed   typed signed bytes and strict Ed25519    worker ccMessage / ccVerify, witness typedBytes / verify
//   merkle  RFC 9162 leaf, tree hash, inclusion      worker leafHash / nodeHash, witness MemoryLog / verifyInclusion
//   bucket  a device's bucket for a broad cut        worker ccBucket (the rollout writer and the relay, Section 4.7)
//   approval-action  the canonical action, its digest, challenge, code and display text (Command Center 1.0, Section
//                    6.4 rule 5): worker ccApprovalActionProblem / ccApprovalChallenge / ccApprovalCode /
//                    ccApprovalDisplay, witness approvalChallenge
// The relay kind models a reference relay fanning one message out to 5,000 devices; the Command Center's own relay
// check (verify before fan-out, 10 forgeries an hour per source then 429 for an hour) is tested end to end in
// killswitch.test.mjs (CC-4.9.1, CC-4.9.2) and its source limit by protocol3.vectors.json: the relay vectors are listed.
// The scratch kind (the Warden's scratch key by cut epoch) has no Command Center or witness check: it is listed.
// The device kinds (cut, lift, lease, head, rotation) judge a device's whole state. Each of their vectors runs here
// through the checks a Command Center or a witness makes on the same message, where one makes any:
//   cut       the signature under a key the device pins (ccVerify, witness verify), the scope against the device's
//             facts (ccScopeMatch, as the Card facts give them), the log inclusion (verifyInclusion)
//   lift      the Lift's signature by the key its row names, and a root restore's signature, dates and log inclusion
//   lease     the lease's signature by the pinned or certified lease key; a renewal's revocations' log inclusions
//   head      the witness quorum: certified, pinned, distinct witnesses with valid head signatures (ccQuorumOf)
//   rotation  each statement signed by the pinned old key, as its own type, with a strict time
// A vector those checks find wrong must be refused, and one the device accepts must pass them (a forgery must fail
// the signature check). A vector none of them judges (a refusal that only the device's own state decides: its
// cut set, limits, clock, nonces, presence) is listed by name, with the count per kind, and none is skipped silently.
// SPDX-License-Identifier: Apache-2.0
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import { writeFileSync } from "node:fs";
globalThis.__HEART_TEST_HOOKS = {};
await import(process.env.HEART_WORKER ? new URL(`../../${process.env.HEART_WORKER}`, import.meta.url) : "../worker/worker.js");
const cc = globalThis.__HEART_TEST_HOOKS;
const W = await import("../tools/witness.mjs");

const file = JSON.parse(readFileSync(new URL("../../specification_heartcortex/Version1/tools/killswitch/vectors.json", import.meta.url), "utf8"));
const APPLY = ["b64", "time", "jcs", "typed", "merkle", "bucket", "approval-action"], DEVICE = ["head", "cut", "lift", "lease", "rotation"], LISTED = ["scratch", "relay"];
const hex = (b) => Buffer.from(b).toString("hex");
const attempt = async (fn) => { try { const result = await fn(); return result === null || result === false ? { ok: false } : { ok: true, result }; } catch { return { ok: false }; } };

// Each runner returns {ok, result?} for one implementation.
const runners = {
  b64: [
    ["worker", (i) => attempt(() => { const b = cc.b64uStrict(i.text); return b && (i.len === null || b.length === i.len) ? hex(b) : null; })],
    ["witness", (i) => attempt(() => { const b = W.b64uStrict(i.text); return b && (i.len === null || b.length === i.len) ? hex(b) : null; })],
  ],
  time: [
    ["worker", (i) => attempt(() => cc.ccTimeParts(i.text))],
    ["witness", (i) => attempt(() => { const t = W.strictTime(i.text); if (t === null) return null; const p = cc.ccTimeParts(i.text); assert.equal(t, p[0] * 1000 + Math.floor(p[1] / 1e6)); return p; })],
  ],
  jcs: [["worker", (i) => attempt(() => { const v = cc.ccParseStrict(i.text, i.floats); return i.floats ? cc.jcsAny(v) : cc.jcs(v); })]],
  typed: [
    ["worker", (i) => attempt(async () => (i.signature === undefined ? hex(cc.ccMessage(i.type, i.object)) : (await cc.ccVerify(i.type, i.key, i.object, i.signature)) || null))],
    ["witness", (i) => attempt(() => (i.signature === undefined ? hex(W.typedBytes(i.type, i.object)) : W.verify(i.type, i.key, i.object, i.signature) || null))],
  ],
  bucket: [["worker", (i) => attempt(() => cc.ccBucket(i.key, i.id, i.system))]],
  "approval-action": [
    ["worker", (i) => attempt(async () => {
      if (cc.ccApprovalActionProblem(i.action)) return null;
      const challenge = await cc.ccApprovalChallenge(i.action), code = cc.ccApprovalCode(challenge);
      return { digest: hex(Buffer.from(challenge, "base64url")), challenge, code, display: cc.ccApprovalDisplay(i.action, code) };
    })],
    ["witness", (i) => attempt(() => { if (cc.ccApprovalActionProblem(i.action)) return null; const challenge = W.approvalChallenge(i.action); const d = hex(Buffer.from(challenge, "base64url"));
      return { digest: d, challenge, code: d.slice(0, 8), display: cc.ccApprovalDisplay(i.action, d.slice(0, 8)) }; })],
  ],
  merkle: [
    ["worker", (i) => attempt(async () => {
      if (i.op === "leaf") return cc.leafHash(i.entry);
      const leaves = await Promise.all((i.op === "root" ? i.entries : [i.entry]).map((e) => cc.leafHash(e)));
      if (i.op === "root") { if (!leaves.length) return new W.MemoryLog([]).root(); const mth = async (a, b) => { if (b - a === 1) return leaves[a]; let k = 1; while (k * 2 < b - a) k *= 2; return cc.nodeHash(await mth(a, a + k), await mth(a + k, b)); }; return mth(0, leaves.length); }
      return W.verifyInclusion(leaves[0], i.index, i.size, i.path, i.root) || null;
    })],
    ["witness", (i) => attempt(() => (i.op === "leaf" ? W.leafHash(i.entry) : i.op === "root" ? new W.MemoryLog(i.entries).root() : W.verifyInclusion(W.leafHash(i.entry), i.index, i.size, i.path, i.root) || null))],
  ],
};

test("vectors: the file is format 2, and every kind is run here", () => {
  assert.equal(file.format, "heart-killswitch-vectors/2");
  for (const v of file.vectors) assert.ok(APPLY.includes(v.kind) || DEVICE.includes(v.kind) || LISTED.includes(v.kind), `unknown kind ${v.kind}`);
  for (const kind of LISTED) console.log(`vectors: ${kind}: ${file.vectors.filter((v) => v.kind === kind).length} listed (the device's own)`);
});

for (const kind of APPLY) {
  // Rules: CC-6.1.1 CC-6.3.2 CC-6.3.5
  test(`vectors: every ${kind} vector, through the Command Center and the witness`, async () => {
    const list = file.vectors.filter((v) => v.kind === kind);
    assert.ok(list.length > 0);
    const wrong = [];
    for (const v of list) {
      for (const [who, run] of runners[kind]) {
        const got = await run(v.input);
        if (got.ok !== v.expect.ok) { wrong.push(`${who}: ${v.name}: ok ${got.ok}, want ${v.expect.ok}`); continue; }
        if (v.expect.ok && v.expect.result !== undefined && JSON.stringify(got.result) !== JSON.stringify(v.expect.result)) wrong.push(`${who}: ${v.name}: ${JSON.stringify(got.result)} != ${JSON.stringify(v.expect.result)}`);
      }
    }
    assert.deepEqual(wrong, [], `${wrong.length} of ${list.length} ${kind} vectors differ`);
  });
}

// ---- the device kinds, through the Command Center's and the witness's checks

// Both implementations must agree on every signature.
const sig = async (type, key, obj, signature) => {
  if (typeof key !== "string" || typeof signature !== "string" || !obj || typeof obj !== "object") return false;
  const a = await cc.ccVerify(type, key, obj, signature), b = W.verify(type, key, obj, signature);
  assert.equal(a, b, `the Command Center and the witness disagree on a ${type} signature`);
  return a;
};
const inLog = (l) => Boolean(l && typeof l === "object" && l.head && typeof l.head === "object" && Array.isArray(l.path) && Number.isSafeInteger(l.index) &&
  l.entry && typeof l.entry === "object" && (() => { try { return W.verifyInclusion(W.leafHash(l.entry), l.index, l.head.size, l.path, l.head.root); } catch { return false; } })());
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
// The facts a device's Card gives (the vector's config), as ccScopeMatch reads them.
const factsOf = (c) => ({ system: c.system, ownerScope: null, card: c, models: c.models || [], uses: c.uses || [] });
const pinnedKeys = (P) => [P.commandCenter && P.commandCenter.cut, ...(P.cutAuthorities || []).map((a) => a.key), P.root && P.root.key].filter(Boolean);

// Each judge returns {verdict: true (passes our checks), false (fails them, with why), or null (we make no check on
// this), signature?: whether the signature on the object itself verifies}.
const judges = {
  async cut(v) {
    const i = v.input, P = v.pins || {}, e = v.expect;
    if (!i.signal || typeof i.signal !== "object") return { verdict: null, why: "the device's own cut" };
    const s = i.signal;
    // The keys that may have signed it: the one it names, else every key the device pins for cuts (and a certificate's).
    const cands = s.key !== undefined ? [s.key] : [...(i.certificate && i.certificate.certificate ? [i.certificate.certificate.key] : []), ...pinnedKeys(P)];
    let signed = false;
    for (const k of cands) if (await sig("cut", k, s, i.signature)) { signed = true; break; }
    if (!signed) return { verdict: false, signature: false, why: "no pinned key's signature" };
    if (typeof s.scope === "string" && v.config && !s.confirms && e.ok && e.result && ["applied", "upgraded"].includes(e.result.outcome)) {
      if (cc.ccScopeMatch(s.scope, factsOf(v.config)) !== true) return { verdict: false, signature: true, why: "its scope does not cover the device's facts" };
    }
    // A wide cut lasts only with its log: one whose inclusion fails, or whose entry is another cut, stays provisional.
    if (i.log !== undefined && e.ok && e.result && e.result.cut && e.result.cut.wide && !(inLog(i.log) && same(i.log.entry.signal, s) && i.log.entry.signature === i.signature)) {
      return { verdict: e.result.cut.provisional === true ? true : false, signature: true, why: "a wide cut without a valid log is provisional" };
    }
    return { verdict: true, signature: true };
  },
  async lift(v) {
    const w = v.input.wrapper || {}, L = w.lift, P = v.pins || {}, st = v.state || {};
    if (!L || typeof L !== "object") return { verdict: false, why: "no Lift" };
    if (L.by === "root") {
      const R = w.restore;
      if (!R || !R.restore) return { verdict: false, why: "a root Lift without its restore" };
      if (!P.root) return { verdict: null, why: "a root Lift on a device without a root" };
      const ok = await sig("restore", P.root.key, R.restore, R.signature);
      if (!ok) return { verdict: false, signature: false, why: "the restore is not the root's" };
      const t = (x) => cc.ccTime(x);
      if (![R.restore.at, R.restore.notBefore, R.restore.notAfter].every((x) => t(x) !== null) || !(t(R.restore.at) <= t(R.restore.notBefore) && t(R.restore.notBefore) <= t(R.restore.notAfter))) {
        return { verdict: false, signature: true, why: "a restore needs at <= notBefore <= notAfter" };
      }
      if (R.restore.cut !== L.cut || R.restore.scope !== L.scope) return { verdict: false, signature: true, why: "the restore names another cut or scope" };
      if (!inLog(R.log) || !same(R.log.entry.restore, R.restore)) return { verdict: false, signature: true, why: "the restore's log inclusion" };
      if (!inLog(R.liftLog) || R.liftLog.entry.kind !== "lift" || R.liftLog.entry.cut !== L.cut || R.liftLog.entry.restore !== R.restore.id) return { verdict: false, signature: true, why: "the lift entry's log inclusion" };
      return { verdict: true, signature: true };
    }
    const cut = (st.cuts || []).find((c) => c.id === L.cut);
    const keyFor = L.by === "command-center" ? (w.certificate && w.certificate.certificate ? w.certificate.certificate.key : P.commandCenter && P.commandCenter.lift)
      : L.by === "cut-authority" ? cut && cut.signerKey : null;
    if (!keyFor) return { verdict: null, why: `a Lift by ${L.by}: the device's own rule (owner, presence, key holders)` };
    const former = (P.formerCommandCenters || []).map((f) => f.keys && f.keys.lift).filter(Boolean);
    let ok = await sig("lift", keyFor, L, w.signature);
    if (!ok && L.by === "command-center") for (const k of former) if (!ok) ok = await sig("lift", k, L, w.signature);
    if (!ok) return { verdict: false, signature: false, why: "not signed by the key its row names" };
    // The owner's part, when it is a signature by the owner's pinned key over the same Lift.
    if (w.ownerSignature !== undefined) {
      const owner = (P.cutAuthorities || []).find((a) => a.by === "owner");
      if (!owner || !(await sig("lift", owner.key, L, w.ownerSignature))) return { verdict: false, signature: false, why: "the owner's signature does not verify" };
    }
    return { verdict: true, signature: true };
  },
  async lease(v) {
    const i = v.input, P = v.pins || {};
    if (i.consult) return { verdict: null, why: "a consultation of the device's lease and clock" };
    // A renewal reply's revocations and witness certificates: the device takes only items that pass the checks the
    // Command Center made when it logged them; so every item it takes passes them here.
    if (i.revocations) {
      const good = i.revocations.filter((r) => inLog(r) && r.entry.kind === "revoke").map((r) => r.entry.serial);
      return { verdict: true, takes: good, field: "revoked" };
    }
    if (i.witnessCertificates) {
      if (!P.root) return { verdict: false, why: "no root" };
      const good = [];
      for (const c of i.witnessCertificates) {
        const x = c && c.certificate;
        if (!x || !(await sig("certificate", P.root.key, x, c.signature)) || !same(x.for, ["witness"]) || x.root !== P.root.key || !(P.root.witnesses || []).includes(x.key)) continue;
        const from = cc.ccTime(x.notBefore), to = cc.ccTime(x.notAfter);
        if (from === null || to === null || !(to > from) || to - from > 365 * 86400e3) continue;
        if (!inLog(c.log) || c.log.entry.kind !== "certificate" || !same(c.log.entry.certificate, x) || c.log.entry.signature !== c.signature) continue;
        good.push(x.serial);
      }
      return { verdict: true, takes: good, field: "witnessCertificates" };
    }
    const key = i.certificate && i.certificate.certificate ? i.certificate.certificate.key : P.commandCenter && P.commandCenter.lease;
    const ok = await sig("lease", key, i.lease, i.signature);
    return ok ? { verdict: true, signature: true } : { verdict: false, signature: false, why: "not signed by the lease key" };
  },
  async head(v) {
    const h = v.input, root = (v.pins || {}).root;
    if (!root) return { verdict: false, status: 403, why: "no root" };
    const { witnesses, ...head } = h;
    // The shape the Command Center takes from a witness (POST /cc/v1/log/witness).
    if (head.type !== "head" || !Number.isSafeInteger(head.size) || head.size < 1 || !/^[0-9a-f]{64}$/.test(head.root || "") || cc.ccTime(head.at) === null || Object.keys(head).length !== 4 ||
      !Array.isArray(witnesses) || witnesses.length > 16) return { verdict: false, status: 400, why: "not a head" };
    const at = cc.ccTime(head.at), pinned = [...new Set(root.witnesses || [])];
    const certified = [];
    for (const c of [...(root.witnessCertificates || []), ...((v.state || {}).witnessCertificates || [])]) {
      const x = c && c.certificate;
      if (!x || !(await sig("certificate", root.key, x, c.signature)) || !same(x.for, ["witness"]) || x.root !== root.key) continue;
      const from = cc.ccTime(x.notBefore), to = cc.ccTime(x.notAfter);
      if (from === null || to === null || to - from > 365 * 86400e3 || at < from || at > to || ((v.state || {}).revoked || []).includes(x.serial)) continue;
      certified.push(x.key);
    }
    const good = new Set();
    for (const w of witnesses) {
      if (w && pinned.includes(w.key) && certified.includes(w.key) && !good.has(w.key) && await sig("head", w.key, head, w.signature)) good.add(w.key);
    }
    const n = good.size, q = cc.ccQuorumOf(pinned.length, root);
    return n >= q ? { verdict: true, result: { witnesses: n } } : { verdict: false, status: 403, why: `${n} of ${q} witnesses` };
  },
  async rotation(v) {
    const i = v.input, P = v.pins || {}, cck = P.commandCenter || {};
    const rots = (i.body && i.body.rotations) || [];
    for (const r of rots) {
      const x = r && r.rotation;
      if (!x || x.type !== "rotation" || cc.ccTime(x.at) === null) return { verdict: false, why: "not a rotation statement" };
      if (x.overlapSec !== undefined && !(Number.isSafeInteger(x.overlapSec) && x.overlapSec >= 0 && x.overlapSec <= 3600)) return { verdict: false, why: "overlapSec above 3600" };
      if (!(await sig("rotation", x.old, x, r.signature))) return { verdict: false, signature: false, why: "not signed by its old key as a rotation" };
      if (cck[x.purpose] !== x.old) return { verdict: false, signature: true, why: "its old key is not the pinned one" };
      if (!i.body.keys || i.body.keys[x.purpose] !== x.new) return { verdict: false, signature: true, why: "its new key is not the body's" };
    }
    return rots.length ? { verdict: true } : { verdict: null, why: "no statement: the device's own rule" };
  },
};

const listed = {};
for (const kind of DEVICE) {
  // Rules: CC-6.1.1 CC-6.2.1 CC-6.3.5
  test(`vectors: every ${kind} vector, through the Command Center's and the witness's checks where they judge; the rest listed`, async () => {
    const list = file.vectors.filter((v) => v.kind === kind);
    assert.ok(list.length > 0);
    const wrong = [], rest = [];
    let judged = 0;
    for (const v of list) {
      const j = await judges[kind](v), e = v.expect;
      if (j.verdict === null) { rest.push(`${v.name} (${j.why})`); continue; }
      judged++;
      if (j.verdict === false && e.ok) wrong.push(`${v.name}: accepted by the device, but ${j.why}`);
      if (e.forgery === true && j.signature === true) wrong.push(`${v.name}: a forgery, but the signature verifies here`);
      if (j.takes && e.ok && e.result) for (const x of e.result[j.field] || []) if (!j.takes.includes(x)) wrong.push(`${v.name}: the device takes ${x}, which fails the checks here`);
      if (kind === "head") {
        if (j.verdict !== e.ok) wrong.push(`${v.name}: ok ${j.verdict}, want ${e.ok}`);
        else if (e.ok && !same(j.result, e.result)) wrong.push(`${v.name}: ${JSON.stringify(j.result)} != ${JSON.stringify(e.result)}`);
        else if (!e.ok && e.status !== j.status) wrong.push(`${v.name}: status ${j.status}, want ${e.status}`);
      }
    }
    listed[kind] = rest;
    assert.deepEqual(wrong, [], `${wrong.length} of ${list.length} ${kind} vectors differ`);
    assert.equal(judged + rest.length, list.length);
    assert.ok(judged > 0, `no ${kind} vector is judged here`);
  });
}
test("vectors: the device-kind vectors no Command Center or witness check judges are listed", async () => {
  // On its own, this test judges them itself.
  for (const kind of DEVICE) {
    if (listed[kind]) continue;
    listed[kind] = [];
    for (const v of file.vectors.filter((x) => x.kind === kind)) { const j = await judges[kind](v); if (j.verdict === null) listed[kind].push(`${v.name} (${j.why})`); }
  }
  const out = Object.fromEntries(Object.entries(listed).map(([k, names]) => [k, { count: names.length, names }]));
  if (process.env.HEART_VECTORS_LISTED) writeFileSync(process.env.HEART_VECTORS_LISTED, `${JSON.stringify(out, null, 1)}\n`);
  for (const [k, x] of Object.entries(out)) console.log(`vectors: ${k}: ${file.vectors.filter((v) => v.kind === k).length - x.count} judged here, ${x.count} listed (the device's own)`);
  assert.deepEqual(Object.keys(out).sort(), [...DEVICE].sort());
});
