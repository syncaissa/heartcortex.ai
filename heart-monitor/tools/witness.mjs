// A stateful witness for a Command Center's public log (HEART Command Center 1.0, Section 6.2).
// SPDX-License-Identifier: Apache-2.0
//
//   node tools/witness.mjs sign  <config.json>        check the log's new entries and countersign its head
//   node tools/witness.mjs heads <config.json>        print the heads this witness signed (JSON)
//   node tools/witness.mjs serve <config.json> <port> publish them at GET /heads
//
// config.json: {"commandCenter": "https://heartcortex.ai", "key": "<file with the 32-byte Ed25519 seed, base64url>",
//   "state": "<state file>", "pins": {"root": "<root group key>", "authorities": [{"id", "key", "scopes"}],
//   "commandCenter": {"cut": "<the Command Center's cut key>", ...}, "witnesses": ["<other witness keys>"],
//   "maxDishonest": 1, "minWitnesses": 2, "makerRoots": [{"id", "key"}] (protocol 3: as CC_MAKER_ROOTS)}, "peers": [{"url", "key"}]}
//
// A witness is run by an independent organisation. It keeps the last head it signed (size, root, and the compact
// Merkle frontier), and signs a new head only when:
//   - the new log extends the old one: a consistency proof (RFC 9162 Section 2.1.4) and its own recomputed root;
//   - every new entry passes its own checks: the signatures inside cut, confirm, restore, certificate and revoke
//     entries, with the root, authority and Command Center keys it pinned (the root's own cuts included); the
//     a revoke entry's notAfter is that of the logged certificate with its serial; the
//     waiting periods from ITS OWN table (no wait for an unconfirmed wide cut (no other authority confirmed it),
//     24 h for a confirmed one, 72 h for `all`; 1 h for a tripwire's lift, 24 h for key holders), counted for a
//     root's lift from the earliest head holding the restore that it signed or that a witness quorum signed; a restore's
//     own at within 10 minutes before and 5 minutes after its entry's at; without a root, an authority's own signed
//     Lift; a root's restore of a cut authority's cut the log never held (one a device reported) with no wait, at
//     veto epoch 0, and never for a cut logged afterwards; no lift before its restore's notBefore, or after its notAfter, or for a restore whose veto epoch is stale;
//     each restore once; under a root every cut of a cut authority or of the root is wide, whatever its scope; the
//     Sannata limits for every key that signs a wide cut, the root and the Command Center's key included, counted in
//     devices: its cut entries of the last 30 days, confirmed or not, lifted or not, reach at most 100 devices (a
//     broadcast weighs 100, a cut naming a system 1), none while suspended; cut IDs per signer (the same signer and ID
//     twice is refused); no broad cut signed by the Command Center's cut key under a root; a confirmation only by
//     another cut authority, with a key other than the cut's, naming a wide authority cut in force by its ID and
//     exact scope;
//     every entry's own `at` and every signed time at most 5 minutes ahead of its clock, and no entry earlier than
//     the one before; no lone surrogate anywhere;
//   - the head's own at is within 5 minutes of its clock, and no earlier than any entry it covers or the last head
//     it signed;
//   - for the waits above, a head counts when this witness signed it, or when it carries a full quorum of valid
//     signatures from pinned witness keys (under a root, keys the root certified for witness: a certificate entry
//     in the log, not revoked, its window holding the head's at); a head signed by one other witness never does;
//   - every peer witness's latest published head is consistent with the new one (so a split view is refused); a
//     peer that does not answer within 10 seconds is skipped, and that is recorded with the head it publishes.
// With "protocol2": true in its pins (Command Center 1.0, Section 6.2 rules 2, 4 and 9) it also refuses: a key
// certified for two purposes, a cut certificate with a broad scope, a third new cut key per holder or a seventh in all in
// 30 days; a cut whose key's cuts and refused attempts pass 100 in 30 days or 300 in 365 days (a tenth for a key's first
// 90 days); a broad cut by a key certified for cut, not wide-cut; a rollout step of no cut, out of order, less than 30
// minutes after the earliest head that counts holding the step before, or after a halt without the signer's signed
// resume (the root's, for a root cut); a drill entry whose salt does not hash to its cut's mark. An unconfirmed cut then
// waits 1 hour on the root path, except the root's own.
// With "protocol3": true as well (Command Center 1.0, Section 6.2 rules 10 and 11, Section 6.5) it also refuses: an
// approval (in a lift, policy or other entry) whose credential has no passkey entry, whose challenge is not the digest
// of the entry's canonical action, whose signature does not verify, two places filled by one account, or the proposer
// in a place it asked of others; a request opened (attempt of propose, accepted) that asks an approver an 11th time in
// 24 hours or a 4th time about one subject, inside a subject's pause after a refusal (24 h, 48 h, then 96 h), or by a
// requester refused 10 times in 30 days (since an operator's re-enable entry); a passkey entry outside the invite chain
// (by "setup" once, for the first operator; "claim" for an owner's first passkey; else a logged credential of the same
// account, or an operator's attested hardware key inviting an operator's or key holder's first passkey; operators and
// key holders attested), or an owner's passkey entry without owner (the card.brain.owner it approves for); a member entry not signed by the key it names, stating no class (KS-0 to KS-3), of class KS-1
// to KS-3 without its maker's attestation, or carrying a Warden attestation that does not verify under a pinned maker
// root (pins.makerRoots) or sits outside the signed member object; a re-enable whose
// approval does not verify; a census whose member counts (groups of 100 or more) disagree with the member entries; a
// counted cut or step without reachRoot, whose reach names more devices of a group than it has members, or takes a
// group of 100 members or more past 2 % in 24 hours (a drill its salt ended refunded); a release entry not signed by a key certified for
// release (pins.releaseKeys without a root), an urgent one without the root's signature, a release review not by a
// pinned monitor (pins.releaseMonitors); and any head while the Command Center publishes a build with no release entry.
// It signs "HEART-v1/head", a zero byte and the RFC 8785 JSON of {type: "head", size, root, at}, and publishes it,
// rate-limited per source address.
import { readFileSync, writeFileSync, existsSync, renameSync } from "node:fs";
import http from "node:http";
import { createHash, createPrivateKey, createPublicKey, sign as edSign, verify as edVerify } from "node:crypto";

const LONE_SURROGATE = /[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(?<![\uD800-\uDBFF])[\uDC00-\uDFFF]/;
export const loneSurrogate = (v) => (typeof v === "string" ? LONE_SURROGATE.test(v) : Array.isArray(v) ? v.some(loneSurrogate)
  : v && typeof v === "object" ? Object.keys(v).some((k) => LONE_SURROGATE.test(k) || loneSurrogate(v[k])) : false);
export const jcs = (v) => {
  if (typeof v === "number" && !Number.isSafeInteger(v)) throw new Error("integers only");
  if (typeof v === "string" && LONE_SURROGATE.test(v)) throw new Error("a lone surrogate");
  return v === null || typeof v !== "object" ? JSON.stringify(v) : Array.isArray(v) ? `[${v.map(jcs).join(",")}]`
    : `{${Object.keys(v).filter((k) => v[k] !== undefined).sort().map((k) => `${JSON.stringify(k)}:${jcs(v[k])}`).join(",")}}`;
};
const H = (...parts) => createHash("sha256").update(Buffer.concat(parts)).digest();
export const leafHash = (entry) => H(Buffer.from([0]), Buffer.from(jcs(entry))).toString("hex");
export const nodeHash = (l, r) => H(Buffer.from([1]), Buffer.from(l, "hex"), Buffer.from(r, "hex")).toString("hex");
const HOUR = 3600e3, DAY = 86400e3, MINUTE = 60e3;
// The witness's own waiting-period table (Command Center 1.0, Section 4.4). Never read from the log.
export const WAIT = { unconfirmed: 0, confirmed: DAY, confirmedAll: 3 * DAY, tripwire: HOUR, holders: DAY };
const AHEAD = 5 * MINUTE, RESTORE_BEFORE = 10 * MINUTE, RESTORE_AFTER = 5 * MINUTE, PEER_TIMEOUT = 10e3;
const SYSTEM_RE = /^[a-z0-9]+(\.[a-z0-9-]+)+$/;
const TYPES = new Set(["lease", "cut", "lift", "restore", "answer", "decision", "head", "certificate", "revoke", "warden-status", "rotation", "renewal-audit", "attestation", "key-holder", "ceremony", "rollout", "member", "release", "release-review"]);
const TYPED = new Set(["lease", "cut", "lift", "restore", "answer", "head", "revoke"]);

export function strictTime(s) {
  const m = typeof s === "string" && /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.(\d{1,9}))?Z$/.exec(s);
  if (!m) return null;
  const [y, mo, d, h, mi, se] = m.slice(1, 7).map(Number);
  if (y < 1970) return null;   // times before 1970-01-01T00:00:00Z are not valid
  const days = [31, (y % 4 === 0 && y % 100 !== 0) || y % 400 === 0 ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
  if (mo < 1 || mo > 12 || d < 1 || d > days[mo - 1] || h > 23 || mi > 59 || se > 59) return null;
  const t = new Date(0); t.setUTCFullYear(y, mo - 1, d); t.setUTCHours(h, mi, se, m[7] ? Number(`${m[7]}00`.slice(0, 3)) : 0);
  return t.getTime();
}
// Canonical base64url (no padding, zero trailing bits): the bytes, or null.
export function b64uStrict(s) {
  if (typeof s !== "string" || !/^[A-Za-z0-9_-]*$/.test(s) || s.length % 4 === 1) return null;
  const b = Buffer.from(s, "base64url");
  return b.toString("base64url") === s ? b : null;
}
// Strict Ed25519 (API Standard 7.4 rule 17): S < L, canonical points, small-order A and R refused.
const L_ORDER = 2n ** 252n + 27742317777372353535851937790883648493n, P_FIELD = 2n ** 255n - 19n;
const le = (b) => [...b].reduceRight((n, x) => (n << 8n) + BigInt(x), 0n);
const SMALL_ORDER = ["0000000000000000000000000000000000000000000000000000000000000000", "0100000000000000000000000000000000000000000000000000000000000000",
  "26e8958fc2b227b045c3f489f2ef98f0d5dfac05d3c63339b13802886d53fc05", "c7176a703d4dd84fba3c0b760d10670f2a2053fa2c39ccc64ec7fd7792ac037a",
  "ecffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff7f", "edffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff7f",
  "eeffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff7f"].map((h) => Buffer.from(h, "hex"));
const smallOrder = (b) => SMALL_ORDER.some((x) => x.every((v, i) => (i === 31 ? (v ^ b[i]) & 0x7f : v ^ b[i]) === 0));
const goodPoint = (b) => le(b) % (2n ** 255n) < P_FIELD && !smallOrder(b);
// The signed bytes: "HEART-v1/<type>", a zero byte, RFC 8785 JSON; an unknown type, or an object whose type differs
// (or is missing where the type has one), is refused (throws).
export function typedBytes(type, obj) {
  if (!TYPES.has(type)) throw new Error(`${type} is not a signed type`);
  if (!obj || typeof obj !== "object" || Array.isArray(obj)) throw new Error("not an object");
  if ((TYPED.has(type) || obj.type !== undefined) && obj.type !== type) throw new Error(`the object's type is not ${type}`);
  return Buffer.concat([Buffer.from(`HEART-v1/${type}\u0000`), Buffer.from(jcs(obj))]);
}
export function verify(type, keyB64, obj, sig) {
  const k = b64uStrict(keyB64), s = b64uStrict(sig);
  if (!k || k.length !== 32 || !s || s.length !== 64 || !goodPoint(k) || !goodPoint(s.subarray(0, 32)) || le(s.subarray(32)) >= L_ORDER) return false;
  let msg;
  try { msg = typedBytes(type, obj); } catch { return false; }
  try {
    return edVerify(null, msg, createPublicKey({ key: { kty: "OKP", crv: "Ed25519", x: keyB64 }, format: "jwk" }), s);
  } catch { return false; }
}

// ---- RFC 9162 Merkle tree: a compact frontier (the roots of the full subtrees, largest first), and proofs
export function frontierAppend(frontier, sizes, leaf) {
  const f = [...frontier], s = [...sizes];
  f.push(leaf); s.push(1);
  while (s.length > 1 && s[s.length - 1] === s[s.length - 2]) { const r = f.pop(), l = f.pop(); s.pop(); s[s.length - 1] *= 2; f.push(nodeHash(l, r)); }
  return { frontier: f, sizes: s };
}
export const frontierRoot = (f) => (f.length ? f.reduceRight((acc, h) => (acc === null ? h : nodeHash(h, acc)), null) : null);
export function verifyInclusion(leaf, index, size, path, root) {
  if (index >= size) return false;
  let fn = index, sn = size - 1, r = leaf;
  for (const p of path) {
    if (sn === 0) return false;
    if (fn % 2 === 1 || fn === sn) { r = nodeHash(p, r); if (fn % 2 === 0) while (fn % 2 === 0 && fn !== 0) { fn = Math.floor(fn / 2); sn = Math.floor(sn / 2); } }
    else r = nodeHash(r, p);
    fn = Math.floor(fn / 2); sn = Math.floor(sn / 2);
  }
  return sn === 0 && r === root;
}
export function verifyConsistency(first, second, firstRoot, secondRoot, proof) {
  if (first > second) return false;
  if (first === second) return proof.length === 0 && firstRoot === secondRoot;
  if (first === 0) return true;
  const path = (first & (first - 1)) === 0 ? [firstRoot, ...proof] : [...proof];
  if (!path.length) return false;
  let fn = first - 1, sn = second - 1;
  while (fn % 2 === 1) { fn = Math.floor(fn / 2); sn = Math.floor(sn / 2); }
  let fr = path[0], sr = path[0];
  for (const c of path.slice(1)) {
    if (sn === 0) return false;
    if (fn % 2 === 1 || fn === sn) {
      fr = nodeHash(c, fr); sr = nodeHash(c, sr);
      if (fn % 2 === 0) while (fn % 2 === 0 && fn !== 0) { fn = Math.floor(fn / 2); sn = Math.floor(sn / 2); }
    } else sr = nodeHash(sr, c);
    fn = Math.floor(fn / 2); sn = Math.floor(sn / 2);
  }
  return sn === 0 && fr === firstRoot && sr === secondRoot;
}
// A whole log in memory, with the proofs a Command Center gives: for tests, and to check a downloaded log.
export class MemoryLog {
  constructor(entries = []) { this.leaves = []; this.entries = []; for (const e of entries) this.append(e); }
  append(e) { this.entries.push(e); this.leaves.push(leafHash(e)); return this.entries.length - 1; }
  mth(a, b) { if (b === a) return H().toString("hex"); if (b - a === 1) return this.leaves[a]; let k = 1; while (k * 2 < b - a) k *= 2; return nodeHash(this.mth(a, a + k), this.mth(a + k, b)); }
  root(n = this.leaves.length) { return this.mth(0, n); }
  path(m, a, b) { if (b - a <= 1) return []; let k = 1; while (k * 2 < b - a) k *= 2; return m - a < k ? [...this.path(m, a, a + k), this.mth(a + k, b)] : [...this.path(m, a + k, b), this.mth(a, a + k)]; }
  inclusion(i, n = this.leaves.length) { return this.path(i, 0, n); }
  sub(m, a, b, start) {
    const n = b - a; if (m === n) return start ? [] : [this.mth(a, b)];
    let k = 1; while (k * 2 < n) k *= 2;
    return m <= k ? [...this.sub(m, a, a + k, start), this.mth(a + k, b)] : [...this.sub(m - k, a + k, b, false), this.mth(a, a + k)];
  }
  consistency(m, n = this.leaves.length) { return m === n || m === 0 ? [] : this.sub(m, 0, n, true); }
  // A fetch that answers as a Command Center's log routes do.
  fetcher(at) {
    return async (url) => {
      const u = new URL(url), q = u.searchParams, n = this.entries.length;
      const out = u.pathname === "/cc/v1/log/checkpoint" ? { type: "head", size: n, root: this.root(), at: at() }
        : u.pathname === "/cc/v1/log" ? (() => { const from = Number(q.get("from") || 0), lim = Number(q.get("limit") || 100); const items = this.entries.slice(from, from + lim).map((entry, i) => ({ index: from + i, entry })); return { size: n, from, items }; })()
          : u.pathname === "/cc/v1/log/consistency" ? { path: this.consistency(Number(q.get("from")), Number(q.get("to"))) } : null;
      return { ok: Boolean(out), status: out ? 200 : 404, json: async () => out, text: async () => JSON.stringify(out) };
    };
  }
}

// ---- the checks on new entries. The ledger is what the witness remembers of the log so far.
// Protocol 3 (pins.protocol3): the ask limits (Command Center 1.0, Section 6.4 rules 3 and 6).
export const P3 = { askedPerDay: 10, asksPerSubject: 3, pauseMs: [DAY, 2 * DAY, 4 * DAY], requesterRefused: 10, requesterWindowMs: 30 * DAY, groupMin: 100, groupPct: 2 };
// The challenge of an approval: SHA-256("HEART-v1/approval", 0x00, RFC 8785 JSON of the canonical action), base64url.
export const approvalChallenge = (action) => H(Buffer.from("HEART-v1/approval"), Buffer.from([0]), Buffer.from(jcs(action))).toString("base64url");
// Checks one WebAuthn assertion {credential, authenticatorData, clientDataJSON, signature} against a challenge and the
// passkey entries ({credential: {jwk, alg, account}}): null, or why not.
export function verifyApproval(a, challenge, passkeys) {
  const k = a && typeof a === "object" && passkeys[a.credential];
  if (!k) return "an approval from a credential with no passkey entry";
  const cd = b64uStrict(a.clientDataJSON), ad = b64uStrict(a.authenticatorData), sig = b64uStrict(a.signature);
  if (!cd || !ad || !sig || ad.length < 37) return "an approval that is not a WebAuthn assertion";
  let c;
  try { c = JSON.parse(cd.toString("utf8")); } catch { return "an approval whose clientDataJSON is not JSON"; }
  if (c.type !== "webauthn.get" || c.challenge !== challenge) return "an approval whose challenge is not the digest of the action";
  if (!(ad[32] & 0x01) || !(ad[32] & 0x04)) return "an approval without user presence and verification";
  const data = Buffer.concat([ad, H(cd)]);
  let ok = false;
  try { const pub = createPublicKey({ key: k.jwk, format: "jwk" }); ok = k.alg === -7 ? edVerify("sha256", data, pub, sig) : edVerify(null, data, pub, sig); } catch { ok = false; }
  return ok ? null : "an approval whose signature does not verify";
}
// A passkey entry's publicKey (Section 6.1): base64url of 32 bytes for Ed25519 (alg -8, or no alg), of the 65-byte uncompressed
// point for P-256 (alg -7). Returns its JWK, or null.
export function passkeyJwk(text, alg) {
  const b = typeof text === "string" ? b64uStrict(text) : null;
  if (!b) return null;
  if ((alg === -8 || alg === undefined) && b.length === 32) return { kty: "OKP", crv: "Ed25519", x: text };
  if (alg === -7 && b.length === 65 && b[0] === 4) return { kty: "EC", crv: "P-256", x: b.subarray(1, 33).toString("base64url"), y: b.subarray(33).toString("base64url") };
  return null;
}
// Rule 4 of Section 6.4, the invite chain: a passkey entry's by is "setup" (the first operator's setup code, once in
// the log), "claim" (an owner's first passkey, with a device's claim code), or a credential already in the log: one on
// the same account (a further passkey), or an operator's attested hardware key (an invite, for an operator's or key
// holder's first passkey). Operators and key holders use attested hardware keys. Returns null, or why not.
export function passkeyChain(L, e) {
  const staff = e.role === "operator" || e.role === "key-holder";
  if (!["owner", "operator", "key-holder"].includes(e.role)) return "a passkey entry whose role is not owner, operator or key-holder";
  if (staff && e.attested !== true) return "an operator's or key holder's passkey that is not an attested hardware key";
  const first = !Object.values(L.passkeys).some((k) => k.account === e.account);
  if (e.by === "setup") return e.role !== "operator" || L.setupUsed || !first ? "a second use of the setup code, or not for an operator's first passkey" : null;
  if (e.by === "claim") return e.role !== "owner" || !first ? "a claim code enrolling an operator's, a key holder's or a further passkey" : null;
  const by = typeof e.by === "string" && L.passkeys[e.by];
  if (!by) return "a passkey entry not confirmed by a logged credential (the invite chain)";
  if (by.account === e.account) return null;
  if (by.role !== "operator" || !by.attested) return "an invite not confirmed by an operator's attested hardware key";
  return staff && first ? null : "an invite for an owner's or a further passkey";
}
// A member's maker attestation: base64url of the JSON {attestation: {warden, model}, signature}, signed (typed
// attestation) by a pinned maker root (pins.makerRoots: keys, or {id, key}, as the Command Center's CC_MAKER_ROOTS).
export function makerAttested(text, roots) {
  let a;
  try { a = JSON.parse((b64uStrict(text) || Buffer.from("x")).toString("utf8")); } catch { return false; }
  return obj(a) && obj(a.attestation) && typeof a.attestation.warden === "string" &&
    (roots || []).some((r) => { const k = typeof r === "string" ? r : r && r.key; return typeof k === "string" && verify("attestation", k, a.attestation, a.signature); });
}
const pauseUntil = (ts) => (ts.length ? Math.max(...ts) + P3.pauseMs[Math.min(ts.length, P3.pauseMs.length) - 1] : 0);
export const newLedger = () => ({ lastAt: 0, cuts: {}, restores: {}, usedRestores: [], suspended: [], certs: {} });
// The per-authority limits, counted in devices (Command Center 1.0, Section 4.6 rule 4).
export const LIMIT = { devices: 100, broadcast: 100 };
// Protocol 2 (pins.protocol2): a key's weight per window, a tenth for its first 90 days; new cut keys per 30 days; steps.
export const P2 = { windows: [[30 * DAY, 100], [365 * DAY, 300]], probationMs: 90 * DAY, issueHolder: 2, issueTotal: 6, stepMs: 30 * MINUTE };
const weightOf = (s) => (s.confirms ? 0 : s.system === undefined ? LIMIT.broadcast : 1);
const drillMark = (salt) => { const b = b64uStrict(salt); return b && b.length === 32 ? H(Buffer.from("HEART-v1/drill"), Buffer.from([0]), b).toString("base64url") : null; };
// The ledger keys a cut by its signer's key and its ID (cut IDs are per signer); the Command Center's own cuts by "".
const cutKey = (key, id) => `${key || ""}|${id}`;
const wideScope = (s) => !/^(device|owner):/.test(String(s || ""));
// Every entry carries its own at; a signed object inside it has its own signed time too.
const obj = (x) => x && typeof x === "object";
const signedTime = (e) => (obj(e.signal) ? e.signal.at : obj(e.restore) ? e.restore.at : obj(e.lift) ? e.lift.at : obj(e.certificate) ? e.certificate.notBefore : undefined);

const covers = (scopes, scope) => (scopes || []).some((x) => x === "all" || x === scope || (x.startsWith("model:") && !x.includes("@") && scope.startsWith(`${x}@`)));
// The waiting period of a cut at its stage, from the witness's own table.
// A cut that is not wide has none, confirmed or not (API Standard 7.4 rule 13).
// Under protocol 2 (API Standard 7.4 rules 13.1 and 14) an unconfirmed cut waits 1 hour on the root path, except the root's own.
const waitOf = (c, p2 = false) => (c.wide && c.confirmations.length >= 1 ? (c.scope === "all" ? WAIT.confirmedAll : WAIT.confirmed) : p2 && !c.root ? HOUR : WAIT.unconfirmed);

/** Checks new entries. heads: [{size, at (ms)}], the heads that count: this witness's own, or ones a witness quorum signed, from
 *  which a root's lift waits. Returns {problems, ledger}. */
export function review(ledgerIn, entries, startIndex, pins, now, heads = []) {
  const L = structuredClone(ledgerIn), problems = [];
  const bad = (i, why) => problems.push(`entry ${startIndex + i}: ${why}`);
  const authorities = pins.authorities || [], cc = pins.commandCenter || {}, rooted = Boolean(pins.root), p2 = Boolean(pins.protocol2);
  L.attempts ||= {}; L.firstSeen ||= {}; L.firstCert ||= {}; L.newKeys ||= [];
  const p3 = p2 && Boolean(pins.protocol3);
  L.passkeys ||= {}; L.members ||= {}; L.asks ||= {}; L.subjectAsks ||= {}; L.refusals ||= {}; L.subjectRefusals ||= {}; L.enabled ||= {}; L.reach ||= []; L.releases ||= {};
  const memberCounts = () => { const n = {}; for (const gs of Object.values(L.members)) for (const g of gs) n[g] = (n[g] || 0) + 1; return n; };
  // Rule 10: the people in an entry's approvals signed exactly its canonical action, each once, the proposer never in a
  // place it asked of others (only an owner's place, or the one place of a one-person act).
  const checkApprovals = (i, e) => {
    if (!p3 || e.approvals === undefined) return;
    if (!obj(e.action) || !Array.isArray(e.approvals) || !Array.isArray(e.places) || e.approvals.length !== e.places.length) { bad(i, "approvals without their canonical action and places"); return; }
    let ch;
    try { ch = approvalChallenge(e.action); } catch { bad(i, "a canonical action that is not RFC 8785 JSON"); return; }
    const accounts = [];
    for (const a of e.approvals) { const why = verifyApproval(a, ch, L.passkeys); if (why) { bad(i, why); return; } accounts.push(L.passkeys[a.credential].account); }
    if (new Set(accounts).size !== accounts.length) bad(i, "two approval places filled by one account");
    if (e.proposal !== undefined) {
      const why = verifyApproval(e.proposal, ch, L.passkeys);
      if (why) bad(i, `the proposal: ${why}`);
      else if (L.passkeys[e.proposal.credential].account !== e.action.proposer) bad(i, "a proposal by someone other than the proposer the action names");
    }
    e.places.forEach((pl, k) => { if (accounts[k] === e.action.proposer && pl !== "owner" && e.places.length !== 1) bad(i, "the proposer fills an approval place it asked of others"); });
  };
  // Rule 11: a counted cut or step names no more devices of a group than its members, and no group of 100 members or more
  // loses more than 2 % in 24 hours.
  const checkReach = (i, e, t, cut) => {
    if (!p3 || !Array.isArray(e.reach) || !Object.keys(L.members).length) return;
    if (typeof e.reachRoot !== "string" || !/^[0-9a-f]{64}$/.test(e.reachRoot)) bad(i, "a counted cut without its reachRoot");
    const size = memberCounts();
    L.reach = L.reach.filter((x) => t - x.at < DAY);
    for (const r of e.reach) {
      if (!r || typeof r.g !== "string" || !Number.isSafeInteger(r.n) || r.n < 0) { bad(i, "a reach that is not [{g, n}]"); return; }
      const m = size[r.g] || 0;
      if (r.n > m) bad(i, `a reach of ${r.n} devices in a group with ${m} members`);
      else if (m >= P3.groupMin) {
        const used = L.reach.filter((x) => x.g === r.g).reduce((n, x) => n + x.n, 0), cap = Math.floor((m * P3.groupPct) / 100);
        if (used + r.n > cap) bad(i, `a reach that takes a group of ${m} members past ${cap} devices in 24 hours`);
      }
    }
    for (const r of e.reach) L.reach.push({ g: r.g, n: r.n, at: t, cut });
  };
  // The earliest head that counts and holds entry index (its at, ms), or null.
  const firstHead = (index) => { const held = heads.filter((h) => h.size > index).map((h) => h.at); return held.length ? Math.min(...held) : null; };
  // A state file whose ledger keys a cut by its ID alone is read as keyed per signer.
  for (const [k, c] of Object.entries(L.cuts)) if (!k.includes("|")) { delete L.cuts[k]; L.cuts[cutKey(c.local ? "" : c.key, k)] = { id: k, ...(c.local ? {} : { broadcast: wideScope(c.scope) }), ...c }; }
  const cutsById = (id) => Object.values(L.cuts).filter((c) => c.id === id);
  // A certified key signs a cut only under a logged certificate for cut whose window holds the cut's signed at. Once any
  // of the key's cut certificates is revoked, its cuts dated before that revocation, or inside the revoked certificate's
  // window, are refused, whatever other certificate it holds: a revoked key's backdated cuts are never logged
  // (API Standard 7.4 rule 16). What remains (a cut dated after the revocation, under a later certificate) is a stated limit.
  const signerOf = (key, at) => {
    const a = authorities.find((x) => x.key === key);
    if (a) return { id: a.id, scopes: a.scopes || [], authority: true };
    if (pins.root && key === pins.root) return { id: "root", scopes: ["all"], root: true };
    if (cc.cut && key === cc.cut) return { id: "command-center", scopes: ["all"], cc: true };
    const mine = Object.values(L.certs).filter((x) => x.key === key && (x.for === "cut" || (p2 && x.for === "wide-cut")));
    if (at === null || mine.some((x) => x.revoked && (at <= (x.revokedAt ?? x.to) || (at >= x.from && at <= x.to)))) return null;
    const c = mine.find((x) => !x.revoked && at >= x.from && at <= x.to);
    return c ? { id: c.holder || c.key, scopes: c.scopes, authority: true, purpose: c.for } : null;
  };
  // Protocol 2 sums (Section 4.6 rule 4): every cut entry of a key and its attempts that were not accepted, over 30 and 365
  // days, with a tenth while the key is on probation. Returns why not, or null.
  const overBudget = (key, who, t, add) => {
    const pin = authorities.find((x) => x.key === key);
    const first = who.root ? null : pin ? (strictTime(pin.since) ?? L.firstSeen[key] ?? t) : L.firstCert[key] ?? L.firstSeen[key] ?? t;
    const probation = first !== null && t < first + P2.probationMs;
    for (const [w, b] of P2.windows) {
      const budget = probation ? b / 10 : b;
      const cuts = Object.values(L.cuts).filter((c) => !c.local && c.key === key && t - c.at < w).reduce((n, c) => n + (c.broadcast ? LIMIT.broadcast : 1), 0);
      const tried = (L.attempts[key] || []).filter((x) => t - x.at < w).reduce((n, x) => n + x.weight, 0);
      if (cuts + tried + add > budget) return `${who.id} spends beyond its ${w / DAY}-day budget of ${budget}${probation ? " (on probation)" : ""}, refused attempts included`;
    }
    return null;
  };
  entries.forEach((e, i) => {
    if (!e || typeof e.kind !== "string") { bad(i, "not an entry"); return; }
    if (loneSurrogate(e)) { bad(i, "holds a lone surrogate"); return; }
    try { jcs(e); } catch { bad(i, "holds a number that is not an integer"); return; }
    const t = strictTime(e.at);
    if (t === null) { bad(i, "its time is not a strict RFC 3339 UTC time"); return; }
    if (t > now + AHEAD) bad(i, "its time is more than 5 minutes ahead of the witness's clock");
    if (t < L.lastAt) bad(i, "its time is earlier than the entry before (backdated)");
    L.lastAt = Math.max(L.lastAt, t);
    const st = signedTime(e);
    if (st !== undefined && (strictTime(st) === null || strictTime(st) > now + AHEAD)) bad(i, "its signed time is not strict, or more than 5 minutes ahead");
    if ((e.kind === "cut" || e.kind === "confirm") && e.signal) {
      const s = e.signal, who = signerOf(s.key, strictTime(s.at));
      if (!who || !verify("cut", s.key, s, e.signature)) { bad(i, "the cut is not signed by a pinned authority, the root, the Command Center's cut key or a key certified for cut at its time (and never revoked for it)"); return; }
      if ((s.system !== undefined && (typeof s.system !== "string" || !SYSTEM_RE.test(s.system))) || (s.broadcast === undefined && s.system === undefined)) { bad(i, "the cut names no system, or an empty or malformed one"); return; }
      const broad = wideScope(s.scope);
      // Under a root every cut of a cut authority or of the root is wide, whatever its scope (device:<id> included);
      // without one, a broad cut is held to the limits as before.
      const wide = broad || (rooted && Boolean(who.authority || who.root));
      // Under a root the Command Center's cut key reaches one device or one owner: its broad switch is a hold entry.
      if (who.cc && rooted && broad) { bad(i, "a broad cut signed by the Command Center's cut key under a root (that is a hold entry)"); return; }
      if (e.kind === "confirm" || s.confirms) {
        if (!who.authority) { bad(i, "only cut authorities confirm, never the root or a Command Center"); return; }
        // Only a wide cut of a cut authority or of the root, in force, is confirmed (API Standard 7.4 rule 10.4); the
        // confirmation names it by its ID and exact scope.
        const byId = cutsById(s.confirms).filter((x) => !x.local && x.status === "in-force" && x.wide && (x.authority || x.root));
        const found = byId.filter((x) => x.scope === s.scope);
        if (!found.length && byId.length) { bad(i, "a confirmation whose scope is not the confirmed cut's"); return; }
        if (found.length > 1) { bad(i, "a confirmation of a cut ID and scope that name more than one wide cut in force"); return; }
        const c = found[0];
        if (!c) { bad(i, "confirms no wide cut of a cut authority in force"); return; }
        if (!covers(who.scopes, s.scope)) { bad(i, "a confirmer outside the cut's scope"); return; }
        if (c.key === s.key || c.signer === who.id || c.confirmations.includes(who.id)) { bad(i, "confirmed twice by one authority"); return; }
        c.confirmations.push(who.id); c.epoch += 1;
        return;
      }
      if (who.authority && !covers(who.scopes, s.scope)) bad(i, "the authority may not cut that scope");
      if (p2) {
        if (L.firstSeen[s.key] === undefined) L.firstSeen[s.key] = t;
        // A broad scope needs a key certified for wide-cut (API Standard 7.4 rule 16).
        if (broad && who.purpose === "cut") bad(i, "a broad cut by a key certified for cut, not wide-cut");
        if (!who.cc) { const why = overBudget(s.key, who, t, weightOf(s)); if (why) bad(i, why); }
        if (L.suspended.includes(who.id)) bad(i, `${who.id} cut while suspended`);
      } else if (wide) {
        // The limits, for every key that signs a wide cut: authorities, the root and the Command Center's key; counted
        // in devices: its cut entries of the last 30 days, confirmed or not, lifted or not, where a broadcast (no
        // system) weighs 100 and a cut that names a system 1, at most 100 (Command Center 1.0, Section 4.6 rule 4).
        // A confirm entry is not a cut and counts for nobody.
        if (L.suspended.includes(who.id)) bad(i, `${who.id} cut while suspended`);
        const weight = (c) => (c.broadcast ? LIMIT.broadcast : 1);
        const used = Object.values(L.cuts).filter((c) => !c.local && c.key === s.key && c.wide && t - c.at < 30 * DAY).reduce((n, c) => n + weight(c), 0);
        if (used + weight({ broadcast: s.system === undefined }) > LIMIT.devices) bad(i, `${who.id} has cuts in 30 days beyond its limit (one broadcast, or 100 single devices), confirmed or not`);
      }
      // Cut IDs are per signer (API Standard 7.4 rule 9.4): the same signer and ID twice is refused; another signer's
      // cut with that ID is another cut.
      if (L.cuts[cutKey(s.key, s.id)]) { bad(i, "a cut ID used twice by one signer"); return; }
      if (Object.values(L.restores).some((x) => x.cut === s.id && x.unlogged)) { bad(i, "a cut logged after the root restored it as a cut never logged"); return; }
      checkReach(i, e, t, s.id);
      L.cuts[cutKey(s.key, s.id)] = { id: s.id, signer: who.id, key: s.key, authority: Boolean(who.authority), root: Boolean(who.root), wide, broad, broadcast: s.system === undefined, scope: s.scope, at: t, epoch: 0, confirmations: [], status: "in-force", index: startIndex + i, step: 1 };
      return;
    }
    // (A drill entry with a salt ends a marked drill: it is checked below.)
    if ((e.kind === "cut" || e.kind === "hold" || e.kind === "trip" || (e.kind === "drill" && e.salt === undefined)) && e.cut) {
      if (L.cuts[cutKey("", e.cut)]) { bad(i, "a cut ID used twice by one signer"); return; }
      checkReach(i, e, t, e.cut);
      L.cuts[cutKey("", e.cut)] = { id: e.cut, local: true, origin: e.trip ? "tripwire" : e.by, at: t, status: e.kind === "drill" ? "ended" : "in-force", scope: e.scope, ...(typeof e.mark === "string" ? { mark: e.mark } : {}) };
      return;
    }
    if (p3 && e.kind === "attempt" && typeof e.by === "string") {
      // Rules 10 and 6.4.6: each request opened is checked against the ask limits; a refusal is charged to the
      // requester, and an approver's refusal pauses the subject.
      if (e.of === "propose" && e.outcome === "accepted") {
        const refused = (L.refusals[e.by] || []).filter((x) => t - x < P3.requesterWindowMs && x > (L.enabled[e.by] || 0)).length;
        if (refused >= P3.requesterRefused) bad(i, `a request opened by a requester refused ${P3.requesterRefused} times in 30 days`);
        if (typeof e.subject === "string" && t < pauseUntil(L.subjectRefusals[e.subject] || [])) bad(i, "a request opened on a subject inside its pause after a refusal");
        for (const a of Array.isArray(e.asked) ? e.asked : []) {
          L.asks[a] = (L.asks[a] || []).filter((x) => t - x < DAY);
          if (L.asks[a].length >= P3.askedPerDay) bad(i, `an approver asked more than ${P3.askedPerDay} times in 24 hours`);
          const k = `${a}|${e.subject}`;
          if ((L.subjectAsks[k] || 0) >= P3.asksPerSubject) bad(i, `an approver asked more than ${P3.asksPerSubject} times about one subject`);
          L.asks[a].push(t); L.subjectAsks[k] = (L.subjectAsks[k] || 0) + 1;
        }
      } else if (e.of === "propose") (L.refusals[e.by] ||= []).push(t);
      if (e.of === "approval" && (e.outcome === "refused" || e.outcome === "failed")) {
        (L.refusals[e.by] ||= []).push(t);
        if (e.outcome === "refused" && typeof e.subject === "string") (L.subjectRefusals[e.subject] ||= []).push(t);
      }
    }
    if (p3 && e.kind === "re-enable") { checkApprovals(i, e); if (typeof e.account === "string") L.enabled[e.account] = t; return; }
    if (p3 && e.kind === "passkey") {
      const jwk = passkeyJwk(e.publicKey, e.alg);
      if (typeof e.credential !== "string" || !jwk || typeof e.account !== "string") { bad(i, "a passkey entry without credential, publicKey (raw, for its alg) and account"); return; }
      if (L.passkeys[e.credential]) { bad(i, "a credential logged twice"); return; }
      // An owner's entry names the owner it approves for (card.brain.owner): without it no device counts its approvals.
      if (e.role === "owner" && !(typeof e.owner === "string" && e.owner.length >= 1 && e.owner.length <= 128)) { bad(i, "an owner's passkey entry without owner (the card.brain.owner it approves for)"); return; }
      const why = passkeyChain(L, e);
      if (why) { bad(i, why); return; }
      if (e.by === "setup") L.setupUsed = true;
      L.passkeys[e.credential] = { jwk, alg: e.alg, account: e.account, role: e.role, attested: e.attested === true };
      return;
    }
    if (p3 && e.kind === "member") {
      const m = e.member;
      if (!obj(m) || m.type !== "member" || !["join", "leave"].includes(m.op) || !Array.isArray(m.groups) || typeof m.d !== "string" || !verify("member", m.key, m, e.signature)) { bad(i, "a member entry not signed by the key it names"); return; }
      if (e.attestation !== undefined) { bad(i, "a maker's attestation outside the signed member object"); return; }
      if (!["KS-0", "KS-1", "KS-2", "KS-3"].includes(m.class)) { bad(i, "a member entry that states no kill switch class"); return; }
      if (m.class !== "KS-0" && m.attestation === undefined) { bad(i, "a KS-1 to KS-3 member entry without its maker's attestation"); return; }
      if (m.attestation !== undefined && !makerAttested(m.attestation, pins.makerRoots)) { bad(i, "a member entry whose Warden attestation does not verify under a pinned maker root"); return; }
      L.members[m.d] = m.op === "join" ? [...m.groups] : [];
      if (m.op === "leave") delete L.members[m.d];
      return;
    }
    if (p3 && e.kind === "census") {
      const big = Object.entries(memberCounts()).filter(([, n]) => n >= P3.groupMin);
      const listed = Array.isArray(e.members) ? Object.fromEntries(e.members.map((x) => [x && x.g, x && x.n])) : null;
      if (!listed || Object.keys(listed).length !== big.length || big.some(([g, n]) => listed[g] !== n)) bad(i, "a census whose member counts disagree with the member entries");
      return;
    }
    if (p3 && e.kind === "policy") { checkApprovals(i, e); return; }
    if (p3 && e.kind === "release") {
      const r = { type: "release", product: e.product, version: e.version, sha256: e.sha256, at: e.signedAt, signer: e.signer, ...(e.urgent ? { urgent: true } : {}) }, at = strictTime(r.at);
      const certified = (key) => (pins.root ? Object.values(L.certs).some((c) => !c.revoked && c.for === "release" && c.key === key && at !== null && at >= c.from && at <= c.to) : (pins.releaseKeys || []).includes(key));
      if (!obj(r) || r.type !== "release" || !/^[0-9a-f]{64}$/.test(r.sha256 || "") || !certified(r.signer) || !verify("release", r.signer, r, e.signature)) { bad(i, "a release entry not signed by a key certified for release"); return; }
      if (r.urgent && !(pins.root && verify("release", pins.root, r, e.rootSignature))) { bad(i, "an urgent release without the root's signature"); return; }
      L.releases[r.sha256] = { product: r.product, at: t };
      return;
    }
    if (p3 && e.kind === "release-review") {
      const v = { type: "release-review", release: e.release, verdict: e.verdict, at: e.signedAt, by: e.by };
      if ( !(pins.releaseMonitors || []).includes(v.by) || !verify("release-review", v.by, v, e.signature) || !L.releases[v.release]) bad(i, "a release review not by a pinned monitor, or of no logged release");
      return;
    }
    if (p2 && e.kind === "attempt") {
      // Every attempt is spent: one that was not accepted counts in its key's sums (Section 6.1 rule 5).
      if (typeof e.by === "string" && (e.of === "cut" || e.of === "confirm") && e.outcome !== "accepted" && Number.isSafeInteger(e.weight) && e.weight > 0) {
        (L.attempts[e.by] ||= []).push({ at: t, weight: e.weight });
        if (L.firstSeen[e.by] === undefined) L.firstSeen[e.by] = t;
      }
      return;
    }
    if (p2 && e.kind === "drill") {
      // Rule 9: the salt hashes to the mark of the logged cut it names.
      const c = L.cuts[cutKey("", e.cut)];
      if (!c || !c.mark || drillMark(e.salt) !== c.mark) bad(i, "a drill entry whose salt does not hash to its cut's mark");
      else { c.status = "lifted"; if (p3) L.reach = L.reach.filter((x) => x.cut !== e.cut); }
      return;
    }
    if (p2 && e.kind === "halt") {
      const c = L.cuts[cutKey(e.key, e.cut)];
      if (!c || c.local) { bad(i, "a halt of no logged cut"); return; }
      c.halted = true; c.haltIndex = startIndex + i;
      return;
    }
    if (p2 && e.kind === "rollout") {
      // Rule 9: a step of a logged cut, in order, 30 minutes after the earliest head that counts holding the step before;
      // after a halt, only with a resume signed by the cut's signer (the root's, for a root cut), 30 minutes after the
      // earliest such head holding the halt.
      const c = L.cuts[cutKey(e.key, e.cut)];
      if (!c || c.local) { bad(i, "a rollout entry for a cut with no cut entry"); return; }
      if (e.step !== (c.step || 1) + 1 || e.step > 3) { bad(i, `a rollout step out of order (step ${e.step} after ${c.step || 1})`); return; }
      const before = firstHead(c.step === 1 || !c.step ? c.index : c.stepIndex);
      if (before === null || t < before + P2.stepMs) bad(i, `a step ${e.step} less than 30 minutes after the earliest head holding step ${e.step - 1}`);
      if (c.halted) {
        const r = e.resume, o = r && r.rollout, signer = c.root ? pins.root : c.key;
        if (!o || o.type !== "rollout" || o.cut !== c.id || o.key !== c.key || o.step !== e.step || !verify("rollout", signer, o, r.signature)) bad(i, "a step after a halt without a resume signed by the cut's signer (the root, for a root cut)");
        const h = firstHead(c.haltIndex);
        if (h === null || t < h + P2.stepMs) bad(i, "a resumed step less than 30 minutes after the earliest head holding the halt");
      }
      checkReach(i, e, t, e.cut);
      c.step = e.step; c.stepIndex = startIndex + i; c.halted = false;
      return;
    }
    // A root key holder change is a root signature with a wait of at least 72 hours, and a ceremony record is signed
    // by the root (HEART Command Center 1.0, Section 4.5 rule 3 and Section 4.2 rule 8).
    if (e.kind === "key-holder") {
      const c = e.change;
      if (!c || !pins.root || !verify("key-holder", pins.root, c, e.signature)) { bad(i, "a key holder change without the root's signature"); return; }
      const a = strictTime(c.at), nb = strictTime(c.notBefore);
      if (a === null || nb === null || nb - a < 72 * HOUR) bad(i, "a key holder change that waits less than 72 hours");
      return;
    }
    if (e.kind === "ceremony") {
      if (!e.ceremony || !pins.root || !verify("ceremony", pins.root, e.ceremony, e.signature)) bad(i, "a ceremony record without the root's signature");
      return;
    }
    if (e.kind === "certificate") {
      const c = e.certificate;
      if (!c || !pins.root || c.root !== pins.root || !verify("certificate", pins.root, c, e.signature)) { bad(i, "a certificate not signed by the pinned root"); return; }
      const from = strictTime(c.notBefore), to = strictTime(c.notAfter);
      if (!Array.isArray(c.for) || c.for.length !== 1 || from === null || to === null || to - from > (c.for[0] === "witness" || (p3 && c.for[0] === "release") ? 365 * DAY : DAY) || to <= from) { bad(i, "a certificate for more than one job, or for too long"); return; }
      if (p2) {
        // Rule 2: one purpose per key; a cut key names only device: and owner: scopes (the Command Center's own cut key
        // excepted: it cuts one device or one owner, and its certificate covers them all). Rule 4: at most 2 new cut keys
        // per holder organisation and 6 in all in any 30 days.
        const earlier = Object.values(L.certs).filter((x) => x.key === c.key);
        if (earlier.some((x) => x.for !== c.for[0])) { bad(i, "a certificate for a key already certified for another purpose"); return; }
        if (c.for[0] === "cut" && c.key !== cc.cut && !(c.scopes || []).every((x) => /^(device|owner):/.test(x))) { bad(i, "a certificate for cut with a broad scope (that needs wide-cut)"); return; }
        if ((c.for[0] === "cut" || c.for[0] === "wide-cut") && !earlier.length) {
          const fresh = L.newKeys.filter((x) => t - x.at < 30 * DAY);
          if (fresh.filter((x) => x.holder === (c.holder || "")).length >= P2.issueHolder) bad(i, `a third new cut key for ${c.holder || "one holder"} within 30 days`);
          else if (fresh.length >= P2.issueTotal) bad(i, "a seventh new cut key within 30 days");
          L.newKeys.push({ key: c.key, holder: c.holder || "", at: t });
          L.firstCert[c.key] = t;
        }
      }
      L.certs[c.serial] = { key: c.key, for: c.for[0], scopes: c.scopes, holder: c.holder, from, to, notAfter: c.notAfter };
      return;
    }
    if (e.kind === "revoke") {
      // Signed by the root, or by the revoked key itself, over {type: "revoke", serial, at, notAfter}, notAfter being the
      // logged certificate's (API Standard 7.4 rule 16; Command Center 1.0, Section 6.2 rule 2).
      const c = L.certs[e.serial];
      if (typeof e.notAfter !== "string" || strictTime(e.notAfter) === null) { bad(i, "a revocation without notAfter"); return; }
      if (!c || (c.notAfter !== undefined ? c.notAfter !== e.notAfter : strictTime(e.notAfter) !== c.to)) { bad(i, "a revocation whose notAfter is not the logged certificate's"); return; }
      const obj = { type: "revoke", serial: e.serial, at: e.at, notAfter: e.notAfter };
      if (!((pins.root && verify("revoke", pins.root, obj, e.signature)) || verify("revoke", c.key, obj, e.signature))) { bad(i, "a revocation signed neither by the root nor by the revoked key"); return; }
      if (c) { c.revoked = true; c.revokedAt = Math.min(c.revokedAt ?? t, t); }
      return;
    }
    if (e.kind === "restore") {
      const r = e.restore;
      if (!r || !pins.root || !verify("restore", pins.root, r, e.signature)) { bad(i, "a restore without the root's signature"); return; }
      // Cut IDs are per signer: the cut of an authority (or the root) with this ID; with several, the one in force with
      // the restore's scope.
      let cs = cutsById(r.cut).filter((x) => !x.local);
      if (cs.length > 1) cs = cs.filter((x) => x.status === "in-force" && x.scope === r.scope);
      if (cs.length > 1) { bad(i, "a restore of a cut ID that names more than one cut in force"); return; }
      const c = cs[0] || (cutsById(r.cut).length ? cutsById(r.cut)[0] : undefined);
      // A cut this log never held: a cut authority's cut a device reported, which is not wide (nothing unlogged is), so
      // the root lifts it with no wait and at veto epoch 0 (API Standard 7.4 rule 13).
      const unlogged = !c;
      if (c && (c.local || c.status !== "in-force")) { bad(i, "a restore for no authority cut in force"); return; }
      if (c && r.scope !== c.scope) bad(i, "a restore for another scope");
      if (r.epoch !== (c ? c.epoch : 0)) bad(i, "a restore with a stale veto epoch");
      // Its own at is real: within 10 minutes before and 5 minutes after the entry's at (rule 14).
      const ra = strictTime(r.at);
      if (ra === null || ra < t - RESTORE_BEFORE || ra > t + RESTORE_AFTER) bad(i, "a restore dated more than 10 minutes before, or 5 minutes after, its entry");
      // Confirmed: any one other authority confirmed it (API Standard 7.4 rule 13); none: one signer's act, no wait.
      const wait = c ? waitOf(c, p2) : p2 ? HOUR : WAIT.unconfirmed;
      const nb = strictTime(r.notBefore), na = strictTime(r.notAfter);
      if (nb === null || na === null || nb - ra < wait) bad(i, `a restore whose wait is shorter than the witness's table (${wait / HOUR} h)`);
      if (nb !== null && na !== null && !(ra <= nb && nb <= na)) bad(i, "a restore needs at <= notBefore <= notAfter");
      if (L.usedRestores.includes(r.id) || L.restores[r.id]) { bad(i, "a restore ID used twice"); return; }
      L.restores[r.id] = { cut: r.cut, ...(c ? { cutKey: cutKey(c.local ? "" : c.key, r.cut) } : {}), epoch: r.epoch, notBefore: nb, notAfter: na, index: startIndex + i, wait, ...(unlogged ? { unlogged: true } : {}) };
      L.usedRestores.push(r.id);
      return;
    }
    if (e.kind === "lift") {
      let c;
      if (e.restore !== undefined) {
        const r = L.restores[e.restore];
        c = r && r.cutKey ? L.cuts[r.cutKey] : undefined;
        if (!r || r.cut !== e.cut) { bad(i, "a lift with no restore for that cut"); return; }
        if (r.used) { bad(i, "a restore lifted twice"); return; }
        if (t < r.notBefore) bad(i, "a lift logged before its restore's notBefore");
        if (t > r.notAfter) bad(i, "a lift after its restore's notAfter");
        if (r.unlogged ? Boolean(c) : (!c || r.epoch !== c.epoch)) bad(i, r.unlogged ? "a lift of a cut logged after the root restored it as never logged" : "a lift whose restore names an older veto epoch than the log shows");
        // The wait runs in real time from the earliest head holding the restore that counts: this witness's own, or one a witness quorum signed.
        if (r.wait > 0) {
          const held = heads.filter((h) => h.size > r.index).map((h) => h.at);   // the earliest head that counts
          if (!held.length) bad(i, "a lift with a wait, before any witnessed head holds its restore");
          else if (t < Math.min(...held) + r.wait) bad(i, `a lift less than ${r.wait / HOUR} h after its restore was first witnessed`);
        }
        r.used = true;
        if (c) { c.status = "lifted"; if (c.confirmations.length < 1 && c.authority && !c.root) L.suspended.push(c.signer); }
        return;
      }
      // Without a restore: an authority's own signed Lift lifts the cut its key signed; else our lift of our own cut (or,
      // without a root, of an authority's cut with the owner).
      const all = cutsById(e.cut);
      // An authority's own signed Lift is logged without by; ours (protocol 3 logs our Lift whole) carries by.
      checkApprovals(i, e);
      c = e.lift && e.by === undefined ? all.find((x) => !x.local && x.status === "in-force" && verify("lift", x.key, e.lift, e.signature)) || all.find((x) => !x.local)
        : all.find((x) => x.local && x.status === "in-force") || all.find((x) => x.local) || all.find((x) => !x.local);
      if (!c) return;      // a lift of a cut the device made itself and reported: nothing here to check
      if (!c.local) {
        // Without a root: the authority's own signed Lift, or the Command Center's with the owner at the device (Q30).
        // Under a root: a cut that is not wide may be retracted by its own authority's signed Lift.
        // Under a root a cut that is not broad (one device or one owner) is retracted by its own authority's signed
        // Lift, with no wait; a broad one only through the root.
        if (pins.root && ((c.broad !== undefined ? c.broad : c.wide) || !e.lift)) { bad(i, "a broad or authority cut lifted without a root restore"); return; }
        if (e.lift && !(e.lift.cut === e.cut && verify("lift", c.key, e.lift, e.signature))) { bad(i, "a cut authority's Lift not signed by the key that cut"); return; }
        c.status = "lifted";
        return;
      }
      if (c.origin === "tripwire" && (t - c.at < WAIT.tripwire || !e.review)) bad(i, "a tripwire's cut lifted before an hour, or without a review");
      if (c.origin === "holders" && (t - c.at < WAIT.holders || !e.review || !Array.isArray(e.holders) || e.holders.length < 3)) bad(i, "a wide cut lifted without 3 key holders, a review and 24 hours");
      c.status = "lifted";
    }
  });
  return { problems, ledger: L };
}

// Does key hold a root certificate for witness, not revoked, whose window holds at (ms)? (the ledger's certificates)
export const certifiedWitness = (certs, key, at) => at !== null && Object.values(certs || {}).some((c) => !c.revoked && c.for === "witness" && c.key === key && at >= c.from && at <= c.to);

// ---- one round: check, compare with the peers, sign, publish
export function loadState(path) {
  return path && existsSync(path) ? JSON.parse(readFileSync(path, "utf8"))
    : { size: 0, root: null, at: null, frontier: [], sizes: [], ledger: newLedger(), heads: [] };
}
export function saveState(path, st) { writeFileSync(`${path}.tmp`, JSON.stringify(st)); renameSync(`${path}.tmp`, path); }
const keyFromSeed = (seed) => createPrivateKey({ key: Buffer.concat([Buffer.from("302e020100300506032b657004220420", "hex"), Buffer.from(seed, "base64url")]), format: "der", type: "pkcs8" });

// One peer's published heads, or null when it does not answer within 10 seconds (it is then skipped).
async function peerHeads(get, peer) {
  try {
    const resp = await get(`${peer.url.replace(/\/+$/, "")}/heads`, { signal: AbortSignal.timeout(PEER_TIMEOUT) });
    if (!resp.ok) return null;
    const items = (await resp.json()).items;
    return Array.isArray(items) ? items : null;
  } catch { return null; }
}

/** Checks the log's new entries and, if all is well, signs the head. Returns {signed?, problems, state}. */
// The fewest witness signatures a head needs: more than (n + maxDishonest) / 2, and at least minWitnesses and 2
// (API Standard 7.4 rule 16; the same quorum as the Command Center's).
export const headQuorum = (n, pins = {}) => Math.max(Math.floor((n + (Number.isInteger(pins.maxDishonest) ? pins.maxDishonest : 1)) / 2) + 1, pins.minWitnesses || 2, 2);

export async function witnessOnce({ url, seed, state: st0, pins = {}, peers = [], now = Date.now(), fetch: get = fetch, post = true }) {
  const st = structuredClone(st0), problems = [];
  const j = async (path) => { const r = await get(`${url}${path}`); if (!r.ok) throw new Error(`${path}: ${r.status}`); return r.json(); };
  const key = keyFromSeed(seed), pub = key.export({ format: "jwk" }).x;
  const cp = await j("/cc/v1/log/checkpoint");
  if (!cp || cp.type !== "head" || !Number.isSafeInteger(cp.size) || !/^[0-9a-f]{64}$/.test(cp.root || "")) return { problems: ["the checkpoint is not a head"], state: st0 };
  const cpAt = strictTime(cp.at);
  // A head's at is within 5 minutes of this witness's clock, and never earlier than the last head it signed.
  if (cpAt === null || cpAt > now + AHEAD || cpAt < now - AHEAD) problems.push("the head's time is not strict, or more than 5 minutes from the witness's clock");
  if (st.at && cpAt !== null && cpAt < strictTime(st.at)) problems.push("the head's time goes backwards");
  if (cp.size < st.size) return { problems: [`the log shrank from ${st.size} to ${cp.size}: a rollback`], state: st0 };
  if (cp.size === st.size && cp.root !== st.root) return { problems: ["the same size with another root: a fork"], state: st0 };
  // Every new entry, page by page: no limit on the log's length.
  let { frontier, sizes } = st;
  const fresh = [];
  for (let from = st.size; from < cp.size;) {
    const page = await j(`/cc/v1/log?from=${from}&limit=1000`);
    const items = (page.items || []).filter((x) => x.index >= from && x.index < cp.size).sort((a, b) => a.index - b.index);
    if (!items.length || items[0].index !== from) return { problems: [`the log did not give entry ${from}`], state: st0 };
    for (const it of items) {
      if (it.index !== from) break;
      let leaf;
      try { leaf = leafHash(it.entry); } catch (e) { return { problems: [`entry ${from}: ${e.message}: not a signed-object JSON value`], state: st0 }; }
      fresh.push(it.entry); ({ frontier, sizes } = frontierAppend(frontier, sizes, leaf)); from++;
    }
  }
  if (frontierRoot(frontier) !== cp.root) return { problems: ["the entries do not make the head's root"], state: st0 };
  if (st.size > 0) {
    const proof = (await j(`/cc/v1/log/consistency?from=${st.size}&to=${cp.size}`)).path || [];
    if (!verifyConsistency(st.size, cp.size, st.root, cp.root, proof)) return { problems: ["the new log does not extend the head this witness signed (consistency proof)"], state: st0 };
  }
  // The heads a root's lift waits from: this witness's own heads, and any other head only when it carries a full
  // quorum of valid signatures from pinned witness keys (under a root, keys the root certified for witness: logged,
  // not revoked, the window holding the head's at), gathered from each peer's published list and the Command
  // Center's list of heads, each signature checked. A head signed by one other witness never counts on its own: a
  // dishonest witness could date it early (Command Center 1.0, Section 6.2 rule 3). A lift waits from the earliest
  // head that counts and holds its restore, so every witness reaches the same verdict whenever it checks.
  const witnessKeys = new Set([pub, ...(pins.witnesses || []), ...peers.map((x) => x.key)]);
  const certsSeen = review(st.ledger, fresh, st.size, pins, now, []).ledger.certs;
  const certified = (key, at) => !pins.root || key === pub || certifiedWitness(certsSeen, key, at);
  const need = headQuorum(witnessKeys.size, pins);
  const heads = st.heads.map((h) => ({ size: h.head.size, at: strictTime(h.head.at) }));
  const tally = new Map();
  const vote = (head, key, signature) => {
    if (!head || typeof head !== "object" || !witnessKeys.has(key)) return;
    const h = { type: "head", size: head.size, root: head.root, at: head.at };
    const at = strictTime(h.at);
    if (at === null || !certified(key, at) || !verify("head", key, h, signature)) return;
    const id = JSON.stringify([h.size, h.root, h.at]);
    if (!tally.has(id)) tally.set(id, { size: h.size, at, keys: new Set() });
    tally.get(id).keys.add(key);
  };
  const published = new Map(), unreachable = [];
  for (const peer of peers) {
    const items = await peerHeads(get, peer);
    if (!items) { unreachable.push(peer.url); continue; }
    published.set(peer.url, items);
    for (const it of items) if (it) vote(it.head, peer.key, it.signature);
  }
  try {
    for (const h of (await j("/cc/v1/log/heads")).items || []) for (const w of h.witnesses || []) vote(h, w.key, w.signature);
  } catch { /* a log without the list: the witnesses' own lists still count */ }
  for (const t of tally.values()) if (t.keys.size >= need) heads.push({ size: t.size, at: t.at });
  const r = review(st.ledger, fresh, st.size, pins, now, heads.filter((h) => Number.isSafeInteger(h.size) && h.at !== null));
  problems.push(...r.problems);
  if (cpAt !== null && cpAt < r.ledger.lastAt) problems.push("the head's time is earlier than an entry it covers");
  // Protocol 3 (Section 6.5 rule 3): no head while the Command Center runs a build with no release entry.
  if (pins.protocol2 && pins.protocol3) {
    let build = null;
    try { build = (await j("/cc/v1/sannata")).build; } catch { build = null; }
    const rel = build && r.ledger.releases && r.ledger.releases[build.sha256];
    if (!rel || rel.product !== "command-center") problems.push("the Command Center publishes no build, or runs a build with no release entry in the log");
  }
  // Split view: each peer's latest published head must be consistent with this one, one way or the other.
  for (const peer of peers) {
    const theirs = (published.get(peer.url) || []).at(-1);
    if (!theirs) continue;
    if (!verify("head", peer.key, theirs.head, theirs.signature)) { problems.push(`peer ${peer.url} published a head it did not sign`); continue; }
    const h = theirs.head;
    if (h.size === cp.size) { if (h.root !== cp.root) problems.push(`split view: peer ${peer.url} signed another root at size ${h.size}`); continue; }
    const [a, b] = h.size < cp.size ? [h, cp] : [cp, h];
    const proof = (await j(`/cc/v1/log/consistency?from=${a.size}&to=${b.size}`).catch(() => ({ path: null }))).path;
    if (!proof || !verifyConsistency(a.size, b.size, a.root, b.root, proof)) problems.push(`split view: peer ${peer.url}'s head and this one are not one log`);
  }
  if (problems.length) return { problems, state: st0 };
  const head = { type: "head", size: cp.size, root: cp.root, at: cp.at };
  const signature = edSign(null, typedBytes("head", head), key).toString("base64url");
  if (post) {
    const resp = await get(`${url}/cc/v1/log/witness`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ head, key: pub, signature }) });
    if (!resp.ok) return { problems: [`the Command Center refused the signature: ${resp.status}`], state: st0 };
  }
  const signed = { head, key: pub, signature, ...(unreachable.length ? { unreachable } : {}) };
  const state = { ...st, size: cp.size, root: cp.root, at: cp.at, frontier, sizes, ledger: r.ledger, heads: [...st.heads, signed].slice(-1000) };
  return { signed, problems: [], unreachable, state };
}

// A fixed-window counter per source address (Command Center 1.0, Section 6.2 rule 8).
export function rateLimiter(max = 300, windowMs = MINUTE, clock = Date.now) {
  const counts = new Map();
  return (addr) => {
    const w = Math.floor(clock() / windowMs), k = `${addr}#${w}`;
    for (const x of counts.keys()) if (!x.endsWith(`#${w}`)) counts.delete(x);
    const n = (counts.get(k) || 0) + 1;
    counts.set(k, n);
    return n > max ? Math.max(1, Math.ceil((windowMs - (clock() % windowMs)) / 1000)) : 0;
  };
}

async function main() {
  const [cmd, cfgPath, port] = process.argv.slice(2);
  if (!cmd || !cfgPath) { console.error("usage: node tools/witness.mjs sign|heads|serve <config.json> [port]"); process.exit(2); }
  const cfg = JSON.parse(readFileSync(cfgPath, "utf8"));
  const state = loadState(cfg.state);
  if (cmd === "heads") { console.log(JSON.stringify({ items: state.heads }, null, 1)); return; }
  if (cmd === "serve") {
    const limited = rateLimiter(Number(cfg.ratePerMinute) || 300);
    http.createServer((req, res) => {
      const retry = limited(req.socket.remoteAddress || "unknown");
      if (retry) { res.statusCode = 429; res.setHeader("Retry-After", String(retry)); res.setHeader("Content-Type", "application/problem+json"); res.end(JSON.stringify({ status: 429, code: "rate-limited" })); return; }
      const st = loadState(cfg.state);
      if (req.url === "/heads") { res.setHeader("Content-Type", "application/json"); res.end(JSON.stringify({ items: st.heads })); return; }
      res.statusCode = 404; res.end();
    }).listen(Number(port || 8790), () => console.error(`witness heads on :${port || 8790}/heads`));
    return;
  }
  const out = await witnessOnce({ url: cfg.commandCenter.replace(/\/+$/, ""), seed: readFileSync(cfg.key, "utf8").trim(), state, pins: cfg.pins || {}, peers: cfg.peers || [] });
  if (out.problems.length) { console.error(`Refused to countersign:\n  ${out.problems.join("\n  ")}`); process.exit(1); }
  saveState(cfg.state, out.state);
  console.log(`Countersigned the head at size ${out.signed.head.size}: ${out.signed.head.root}`);
}

if (import.meta.url === `file://${process.argv[1]}`) main();
