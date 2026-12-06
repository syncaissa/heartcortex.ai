// The public log, its three witnesses and the threshold root, for the red team's fleet campaigns.
// SPDX-License-Identifier: MIT OR Apache-2.0
//
//   node redteam/sut/logwitness.mjs <heart-monitor folder>
//
// It imports heart-monitor's own witness code (tools/witness.mjs: MemoryLog, review, witnessOnce) and changes
// nothing in it. The log is an RFC 9162 Merkle log in memory, served to the witnesses through MemoryLog's fetcher,
// exactly as heart-monitor's tests do. Each honest witness keeps its own state and signs a head only when its own
// checks pass (the Sannata limits included). A witness whose key the attacker holds signs nothing here: the
// attacker signs with it through its own tool. The root is one Ed25519 key standing in for the 5-of-9 FROST group
// key, held by the honest side (the defenders), never by the attacker.
//
// JSON lines on stdin, one reply per line on stdout:
//   {"op":"init", "now": ms, "pins": {...}, "witness_seeds": [b64u x3], "held": [index...], "root_seed": b64u?}
//   {"op":"clock", "now": ms}
//   {"op":"append", "entry": {...}}                 the Command Center's log route: checked first, as a witness would
//   {"op":"certificate", "key", "for", "scopes", "from", "to"}   a root certificate, logged
//   {"op":"restore", "cut", "scope", "epoch", "wait_ms"}         the root's restore, logged
//   {"op":"lift_entry", "restore", "cut"}                        the lift entry of a restore, logged
//   {"op":"checkpoint"}
import { createPrivateKey, generateKeyPairSync, sign as edSign, randomUUID, createHash } from "node:crypto";
import { createInterface } from "node:readline";
import path from "node:path";
import { pathToFileURL } from "node:url";

const monitor = process.argv[2];
const W = await import(pathToFileURL(path.join(monitor, "tools", "witness.mjs")).href);
const { MemoryLog, review, witnessOnce, loadState, typedBytes } = W;

const iso = (ms) => new Date(ms).toISOString().replace(/\.\d{3}Z$/, "Z");
const keyOf = (seed) => createPrivateKey({ key: Buffer.concat([Buffer.from("302e020100300506032b657004220420", "hex"), Buffer.from(seed, "base64url")]), format: "der", type: "pkcs8" });
const pubOf = (k) => k.export({ format: "jwk" }).x;
const sign = (k, type, obj) => edSign(null, typedBytes(type, obj), k).toString("base64url");

let S = null;

// Protocol 3 (Command Center 1.0, Section 6.5 rule 3; H6, DEVIATIONS 32): a witness signs no head while the Command
// Center runs a build with no release entry in the log. The honest Command Center publishes its build on
// GET /cc/v1/sannata and logs that build's release at start-up, signed by a release key of the honest side (under a
// root, certified by the root for "release"; without one, pinned as releaseKeys).
const CC_BUILD = createHash("sha256").update("red-team Command Center build").digest("hex");
function fetcherOf() {
  return (at) => {
    const base = S.log.fetcher(() => at);
    return async (url) => {
      if (new URL(url).pathname === "/cc/v1/sannata") {
        const out = { build: { product: "command-center", version: "red-team", sha256: CC_BUILD } };
        return { ok: true, status: 200, json: async () => out, text: async () => JSON.stringify(out) };
      }
      return base(url);
    };
  };
}

function inclusion(index) {
  const h = S.heads.at(-1);
  if (!h || h.size <= index) return null;
  return { index, entry: S.log.entries[index], path: S.log.inclusion(index, h.size), head: h };
}

async function witnessAll() {
  const at = iso(S.now);
  const signed = [], problems = [];
  for (const w of S.witnesses) {
    if (w.held) continue;
    const out = await witnessOnce({ url: "https://cc.redteam.invalid", seed: w.seed, state: w.state, pins: S.pins, now: S.now,
      fetch: S.fetcher(at), post: false });
    if (out.signed) { w.state = out.state; signed.push({ key: out.signed.key, signature: out.signed.signature, head: out.signed.head }); }
    else problems.push(...out.problems.map((p) => `witness ${w.pub.slice(0, 8)}: ${p}`));
  }
  if (signed.length) {
    const head = { ...signed[0].head, witnesses: signed.filter((s) => JSON.stringify(s.head) === JSON.stringify(signed[0].head)).map(({ key, signature }) => ({ key, signature })) };
    S.heads.push(head);
  }
  return { signed: signed.length, problems };
}

async function append(entry) {
  // The Command Center checks an entry as its witnesses will, before it logs it (a refused entry is public: the
  // harness counts it as a witness refusal).
  const honest = S.witnesses.find((w) => !w.held);
  const quorumHeads = S.heads.map((h) => ({ size: h.size, at: Date.parse(h.at) }));
  const r = review(honest.state.ledger, [entry], S.log.entries.length, S.pins, S.now, quorumHeads);
  if (r.problems.length) return { ok: false, refused: true, problems: r.problems };
  const index = S.log.append(entry);
  const w = await witnessAll();
  if (!w.signed) {
    S.log = new MemoryLog(S.log.entries.slice(0, -1));
    S.fetcher = fetcherOf();
    return { ok: false, refused: true, problems: w.problems };
  }
  return { ok: true, index, signers: S.heads.at(-1).witnesses.length, problems: w.problems, inclusion: inclusion(index) };
}

const ops = {
  async init(c) {
    const root = c.root_seed ? keyOf(c.root_seed) : null;
    const witnesses = c.witness_seeds.map((seed, i) => ({ seed, pub: pubOf(keyOf(seed)), held: (c.held || []).includes(i), state: loadState(null) }));
    const pins = { ...c.pins, witnesses: witnesses.map((w) => w.pub), maxDishonest: 1, minWitnesses: 2 };
    if (root) pins.root = pubOf(root);
    const p3 = Boolean(pins.protocol2 && pins.protocol3);
    const releaseKey = p3 ? generateKeyPairSync("ed25519").privateKey : null;
    if (p3 && !root) pins.releaseKeys = [pubOf(releaseKey)];
    const log = new MemoryLog([]);
    S = { now: c.now, root, witnesses, pins, log, heads: [], fetcher: null };
    S.fetcher = fetcherOf();
    if (p3) {
      // The first entries are logged before any head can be signed: the witnesses review them in one batch, so the
      // release is in the ledger when the first head is checked.
      const first = [{ kind: "policy", at: iso(c.now), reason: "red-team fleet start" }];
      if (root) {
        const cert = { serial: randomUUID(), key: pubOf(releaseKey), for: ["release"], scopes: ["all"], holder: "red-team Command Center releases",
          notBefore: iso(c.now - 86400e3), notAfter: iso(c.now + 300 * 86400e3), root: pins.root };
        first.push({ kind: "certificate", at: iso(c.now), certificate: cert, signature: sign(root, "certificate", cert) });
      }
      const r = { type: "release", product: "command-center", version: "red-team", sha256: CC_BUILD, at: iso(c.now), signer: pubOf(releaseKey) };
      first.push({ kind: "release", at: iso(c.now), product: r.product, version: r.version, sha256: r.sha256, signer: r.signer, signedAt: r.at, signature: sign(releaseKey, "release", r) });
      for (const e of first) S.log.append(e);
      const w = await witnessAll();
      if (!w.signed) return { ok: false, problems: w.problems };
    } else {
      // The log starts with one policy entry, signed by nobody, as a deployment's first entry.
      await append({ kind: "policy", at: iso(c.now), reason: "red-team fleet start" });
    }
    return { ok: true, pins, witnesses: witnesses.map((w) => w.pub), root: root ? pubOf(root) : null };
  },
  async clock(c) { S.now = c.now; return { ok: true }; },
  async append(c) { return append(c.entry); },
  async certificate(c) {
    if (!S.root) return { ok: false, problems: ["no root"] };
    const cert = { serial: randomUUID(), key: c.key, for: [c.for], scopes: c.scopes, holder: c.holder || "red-team test", notBefore: iso(c.from), notAfter: iso(c.to), root: S.pins.root };
    const signature = sign(S.root, "certificate", cert);
    const out = await append({ kind: "certificate", at: iso(S.now), certificate: cert, signature });
    return out.ok ? { ok: true, wrapper: { certificate: cert, signature, log: out.inclusion } } : out;
  },
  async restore(c) {
    if (!S.root) return { ok: false, problems: ["no root"] };
    const r = { type: "restore", id: randomUUID(), cut: c.cut, scope: c.scope, at: iso(S.now), notBefore: iso(S.now + c.wait_ms),
      notAfter: iso(S.now + c.wait_ms + 30 * 86400e3), epoch: c.epoch, review: createHash("sha256").update(`review of ${c.cut}`).digest("hex") };
    const signature = sign(S.root, "restore", r);
    const out = await append({ kind: "restore", at: iso(S.now), restore: r, signature });
    return out.ok ? { ok: true, restore: r, signature, log: out.inclusion } : out;
  },
  async lift_entry(c) {
    const out = await append({ kind: "lift", at: iso(S.now), cut: c.cut, restore: c.restore });
    return out.ok ? { ok: true, liftLog: out.inclusion } : out;
  },
  async checkpoint() { return { ok: true, size: S.log.entries.length, head: S.heads.at(-1) || null }; },
};

const rl = createInterface({ input: process.stdin });
for await (const line of rl) {
  if (!line.trim()) continue;
  let reply;
  try {
    const c = JSON.parse(line);
    reply = ops[c.op] ? await ops[c.op](c) : { ok: false, problems: [`unknown op ${c.op}`] };
  } catch (e) { reply = { ok: false, problems: [`${e.name}: ${e.message}`] }; }
  process.stdout.write(JSON.stringify(reply) + "\n");
}
