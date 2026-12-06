// Test helpers for the Command Center (the kill switch): signing as API Standard 7.4 rule 17 says, a software passkey
// (WebAuthn authenticator), and an RFC 9162 proof checker. Not a test file itself.
// SPDX-License-Identifier: Apache-2.0
import { createHash, createPublicKey, generateKeyPairSync, randomBytes, sign as edSign, verify as edVerify, X509Certificate } from "node:crypto";

export const sha = (s) => createHash("sha256").update(s).digest("hex");
export const shaBytes = (b) => createHash("sha256").update(b).digest();
// RFC 8785 for the integers-only objects that are signed.
export const jcs = (v) => (v === null || typeof v !== "object" ? JSON.stringify(v) : Array.isArray(v) ? `[${v.map(jcs).join(",")}]`
  : `{${Object.keys(v).filter((k) => v[k] !== undefined).sort().map((k) => `${JSON.stringify(k)}:${jcs(v[k])}`).join(",")}}`);
export const message = (type, obj) => Buffer.concat([Buffer.from(`HEART-v1/${type}\u0000`), Buffer.from(jcs(obj))]);
const pubOf = (b64) => createPublicKey({ key: { kty: "OKP", crv: "Ed25519", x: b64 }, format: "jwk" });
export const verifies = (type, obj, signature, keyB64) => {
  try { return edVerify(null, message(type, obj), pubOf(keyB64), Buffer.from(signature, "base64url")); } catch { return false; }
};
// An Ed25519 key pair that signs as API Standard 7.4 rule 17 says.
export function keyPair() {
  const { publicKey, privateKey } = generateKeyPairSync("ed25519");
  const pub = publicKey.export({ format: "jwk" }).x;
  return { pub, privateKey, sign: (type, obj) => edSign(null, message(type, obj), privateKey).toString("base64url"),
    signRaw: (bytes) => edSign(null, bytes, privateKey).toString("base64url") };
}
export const nonce = () => randomBytes(16).toString("base64url");
export const iso = (ms) => new Date(ms).toISOString().replace(/\.\d+Z$/, "Z");

// ---- RFC 9162 proofs (Section 2.1.3.2 and 2.1.4.2)
const leafOf = (entry) => shaBytes(Buffer.concat([Buffer.from([0]), Buffer.from(jcs(entry))]));
const node = (l, r) => shaBytes(Buffer.concat([Buffer.from([1]), l, r]));
export const leafHex = (entry) => leafOf(entry).toString("hex");
export function inclusionRoot(entry, index, size, path) {
  let fn = index, sn = size - 1, r = leafOf(entry);
  for (const p of path.map((h) => Buffer.from(h, "hex"))) {
    if (sn === 0) return null;
    if (fn % 2 === 1 || fn === sn) {
      r = node(p, r);
      if (fn % 2 === 0) while (fn % 2 === 0 && fn !== 0) { fn = Math.floor(fn / 2); sn = Math.floor(sn / 2); }
    } else r = node(r, p);
    fn = Math.floor(fn / 2); sn = Math.floor(sn / 2);
  }
  return sn === 0 ? r.toString("hex") : null;
}
export function rootOf(entries) {
  const mth = (a, b) => { if (b - a === 1) return leafOf(entries[a]); let k = 1; while (k * 2 < b - a) k *= 2; return node(mth(a, a + k), mth(a + k, b)); };
  return mth(0, entries.length).toString("hex");
}

// ---- X.509 (RFC 5280) DER, for test attestation certificates: a maker's root, intermediates and an authenticator's
// attestation certificate (WebAuthn Level 3, Section 8.2.1)
const derLen = (n) => (n < 128 ? [n] : n < 256 ? [0x81, n] : [0x82, n >> 8, n & 255]);
const tlv = (tag, ...parts) => { const body = Buffer.concat(parts.map((x) => Buffer.from(x))); return Buffer.concat([Buffer.from([tag, ...derLen(body.length)]), body]); };
const seq = (...p) => tlv(0x30, ...p), set = (...p) => tlv(0x31, ...p);
const oid = (dotted) => {
  const [a, b, ...rest] = dotted.split(".").map(Number), out = [a * 40 + b];
  for (const n of rest) { const bytes = [n & 0x7f]; let v = Math.floor(n / 128); while (v) { bytes.unshift((v & 0x7f) | 0x80); v = Math.floor(v / 128); } out.push(...bytes); }
  return tlv(0x06, out);
};
const int = (b) => { let x = Buffer.from(b); while (x.length > 1 && x[0] === 0 && !(x[1] & 0x80)) x = x.subarray(1); return tlv(0x02, x[0] & 0x80 ? Buffer.concat([Buffer.from([0]), x]) : x); };
const utf8 = (s) => tlv(0x0c, Buffer.from(s));
const time = (ms) => { const d = new Date(ms).toISOString().replace(/[-:T]/g, "").slice(0, 14) + "Z"; return d.slice(0, 4) < "2050" ? tlv(0x17, d.slice(2)) : tlv(0x18, d); };
const SIG_ALG = { ES256: ["1.2.840.10045.4.3.2", "sha256"], ES384: ["1.2.840.10045.4.3.3", "sha384"], RS256: ["1.2.840.113549.1.1.11", "sha256"], EdDSA: ["1.3.101.112", null] };
const algId = (alg) => (alg === "RS256" ? seq(oid(SIG_ALG[alg][0]), Buffer.from([5, 0])) : seq(oid(SIG_ALG[alg][0])));
const nameOf = (rdns) => seq(...rdns.map(([o, v]) => set(seq(oid(o), utf8(v)))));
export const keyFor = (alg) => (alg === "ES256" ? generateKeyPairSync("ec", { namedCurve: "P-256" }) : alg === "ES384" ? generateKeyPairSync("ec", { namedCurve: "P-384" })
  : alg === "RS256" ? generateKeyPairSync("rsa", { modulusLength: 2048 }) : generateKeyPairSync("ed25519"));
const ext = (o, value, critical = false) => seq(oid(o), ...(critical ? [tlv(0x01, [0xff])] : []), tlv(0x04, value));
/** One certificate, DER. subject and issuer are lists of [oid, value]; signer {privateKey, alg}. */
export function x509Cert({ subject, issuer = subject, publicKey, signer, ca = false, aaguid = null, notBefore = Date.now() - 86400e3, notAfter = Date.now() + 3650 * 86400e3,
  keyUsage = ca ? 0x06 : null, version = 2, extra = [] }) {
  const exts = [ext("2.5.29.19", ca ? seq(tlv(0x01, [0xff])) : seq(), true), ...(keyUsage !== null ? [ext("2.5.29.15", tlv(0x03, [1, keyUsage]), true)] : []),
    ...(aaguid ? [ext("1.3.6.1.4.1.45724.1.1.4", tlv(0x04, aaguid))] : []), ...extra];
  const tbs = seq(...(version ? [tlv(0xa0, int([version]))] : []), int(randomBytes(8)), algId(signer.alg), nameOf(issuer), seq(time(notBefore), time(notAfter)), nameOf(subject),
    publicKey.export({ type: "spki", format: "der" }), tlv(0xa3, seq(...exts)));
  const sig = edSign(SIG_ALG[signer.alg][1], tbs, signer.privateKey);
  return seq(tbs, algId(signer.alg), tlv(0x03, Buffer.concat([Buffer.from([0]), sig])));
}
const CN = "2.5.4.3", O = "2.5.4.10", OU = "2.5.4.11", C = "2.5.4.6";
/** A maker's attestation PKI: root (and an intermediate, optional), and an authenticator model's attestation key and
 *  certificate. rootB64 goes into CC_ATTESTATION_ROOTS. */
export function attestationCA({ alg = "ES256", intermediate = false, name = "Test Keys Inc", leafOver = {} } = {}) {
  const rootKey = keyFor(alg), rootName = [[C, "SE"], [O, name], [CN, `${name} Root CA`]];
  const root = x509Cert({ subject: rootName, publicKey: rootKey.publicKey, signer: { privateKey: rootKey.privateKey, alg }, ca: true });
  let issuerKey = rootKey, issuerName = rootName, inter = null;
  if (intermediate) {
    const k = keyFor("ES256"), n = [[C, "SE"], [O, name], [CN, `${name} Attestation CA 1`]];
    inter = x509Cert({ subject: n, issuer: rootName, publicKey: k.publicKey, signer: { privateKey: rootKey.privateKey, alg }, ca: true });
    issuerKey = k; issuerName = n; alg = "ES256";
  }
  const aaguid = randomBytes(16), leafKey = keyFor("ES256");
  const leaf = x509Cert({ subject: [[C, "SE"], [O, name], [OU, "Authenticator Attestation"], [CN, `${name} Key Model 5`]], issuer: issuerName, publicKey: leafKey.publicKey,
    signer: { privateKey: issuerKey.privateKey, alg }, aaguid, ...leafOver });
  for (const [der, up] of [[leaf, inter || root], ...(inter ? [[inter, root]] : [])]) {
    if (!new X509Certificate(der).verify(new X509Certificate(up).publicKey)) throw new Error("test PKI: a certificate does not verify");
  }
  return { root, rootB64: root.toString("base64"), x5c: inter ? [leaf, inter] : [leaf], leafKey, aaguid };
}
// The default maker of the test passkeys: every test environment accepts its root.
export const TEST_MAKER = attestationCA();
export const TEST_ATTESTATION_ROOTS = JSON.stringify([{ id: "test-keys", cert: TEST_MAKER.rootB64 }]);

// ---- a software passkey: a WebAuthn authenticator with user verification, ES256 or EdDSA
function cbor(v) {
  const head = (mt, n) => (n < 24 ? Buffer.from([(mt << 5) | n]) : n < 256 ? Buffer.from([(mt << 5) | 24, n]) : n < 65536 ? Buffer.from([(mt << 5) | 25, n >> 8, n & 255])
    : Buffer.from([(mt << 5) | 26, (n >>> 24) & 255, (n >> 16) & 255, (n >> 8) & 255, n & 255]));
  if (typeof v === "number") return v >= 0 ? head(0, v) : head(1, -1 - v);
  if (typeof v === "string") { const b = Buffer.from(v); return Buffer.concat([head(3, b.length), b]); }
  if (Buffer.isBuffer(v) || v instanceof Uint8Array) return Buffer.concat([head(2, v.length), Buffer.from(v)]);
  if (Array.isArray(v)) return Buffer.concat([head(4, v.length), ...v.map(cbor)]);
  if (v instanceof Map) return Buffer.concat([head(5, v.size), ...[...v].flatMap(([k, x]) => [cbor(k), cbor(x)])]);
  return cbor(new Map(Object.entries(v)));
}
// attest: "packed" (default: an x5c chain from maker, TEST_MAKER unless given), "fido-u2f", "self" (packed, signed with the
// credential's own key) or "none". attSig: change the attestation signature's bytes (a forgery).
export function passkey({ alg = "ES256", rpId, origin, uv = true, flagsOverride = null, attest = "packed", maker = TEST_MAKER, attSig = null } = {}) {
  const pair = alg === "ES256" ? generateKeyPairSync("ec", { namedCurve: "P-256" }) : generateKeyPairSync("ed25519");
  const jwk = pair.publicKey.export({ format: "jwk" });
  const credId = randomBytes(16);
  let counter = 0;
  const cose = alg === "ES256" ? new Map([[1, 2], [3, -7], [-1, 1], [-2, Buffer.from(jwk.x, "base64url")], [-3, Buffer.from(jwk.y, "base64url")]])
    : new Map([[1, 1], [3, -8], [-1, 6], [-2, Buffer.from(jwk.x, "base64url")]]);
  const flags = (at, f) => (f ?? flagsOverride ?? (0x01 | (uv ? 0x04 : 0))) | (at ? 0x40 : 0);
  const rpHash = (id = rpId) => shaBytes(Buffer.from(id));
  const count = (n) => Buffer.from([(n >>> 24) & 255, (n >> 16) & 255, (n >> 8) & 255, n & 255]);
  const sign = (data) => (alg === "ES256" ? edSign("sha256", data, pair.privateKey) : edSign(null, data, pair.privateKey));
  const cd = (type, challenge, o = origin) => Buffer.from(JSON.stringify({ type, challenge, origin: o, crossOrigin: false }));
  return {
    id: credId.toString("base64url"),
    // navigator.credentials.create, answered
    create(options, over = {}) {
      const aaguid = attest === "packed" ? maker.aaguid : Buffer.alloc(16);
      const ad = Buffer.concat([rpHash(over.rpId), Buffer.from([flags(true, over.flags)]), count(0), aaguid, Buffer.from([0, credId.length]), credId, cbor(cose)]);
      const c = cd("webauthn.create", options.publicKey.challenge, over.origin), cdh = shaBytes(c);
      let fmt = attest, stmt = new Map();
      const fix = (sig) => (attSig ? attSig(sig) : sig);
      if (attest === "packed") stmt = new Map([["alg", -7], ["sig", fix(edSign("sha256", Buffer.concat([ad, cdh]), maker.leafKey.privateKey))], ["x5c", maker.x5c]]);
      if (attest === "self") { fmt = "packed"; stmt = new Map([["alg", alg === "ES256" ? -7 : -8], ["sig", fix(sign(Buffer.concat([ad, cdh])))]]); }
      if (attest === "fido-u2f") {
        const point = Buffer.concat([Buffer.from([4]), Buffer.from(jwk.x, "base64url"), Buffer.from(jwk.y || "", "base64url")]);
        stmt = new Map([["sig", fix(edSign("sha256", Buffer.concat([Buffer.from([0]), rpHash(over.rpId), cdh, credId, point]), maker.leafKey.privateKey))], ["x5c", [maker.x5c[0]]]]);
      }
      return { id: credId.toString("base64url"), response: { clientDataJSON: c.toString("base64url"),
        attestationObject: cbor(new Map([["fmt", fmt], ["attStmt", stmt], ["authData", ad]])).toString("base64url") } };
    },
    // navigator.credentials.get, answered
    get(options, over = {}) {
      counter = over.counter ?? counter + 1;
      const ad = Buffer.concat([rpHash(over.rpId), Buffer.from([flags(false, over.flags)]), count(counter)]);
      const c = cd(over.type || "webauthn.get", over.challenge || options.publicKey.challenge, over.origin);
      return { id: credId.toString("base64url"), response: { clientDataJSON: c.toString("base64url"), authenticatorData: ad.toString("base64url"),
        signature: sign(Buffer.concat([ad, shaBytes(c)])).toString("base64url") } };
    },
  };
}
