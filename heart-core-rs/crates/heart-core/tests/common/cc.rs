//! A fake Command Center for the brain switch tests (API Standard 7.4):
//! five Ed25519 keys, one per job (lease, cut, lift, answer,
//! decision), the owner's and an independent authority's cut keys, a fake
//! threshold root (one plain Ed25519 key standing in for the FROST group key:
//! a FROST signature *is* an ordinary Ed25519 signature), and a fake RFC 9162
//! Merkle log whose heads are signed by N witnesses (type `head`).
//!
//! The signed bytes are built here independently of the crate: ASCII
//! `HEART-v1/`, the type, a zero byte, and RFC 8785 JSON from `common::jcs`.
//! Only `inclusion_path` comes from `heart_core::switch`, as the brief asks;
//! the tree head is computed by this file's own naive Merkle tree hash.
use ed25519_dalek::{Signer, SigningKey};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};

use super::jcs;

pub const SEC: u64 = 1000;
pub const MIN: u64 = 60 * SEC;
pub const HOUR: u64 = 3600 * SEC;
pub const DAY: u64 = 24 * HOUR;
pub const YEAR: u64 = 365 * DAY;
pub const T0: u64 = 1_794_000_000_000;
pub const SYS: &str = "org.example.demo";
pub const OWNER: &str = "acme";
pub const FLEET: &str = "greenhouses";
/// A review digest (64 hex digits), as the table asks for.
pub const REVIEW: &str = "abababababababababababababababababababababababababababababababab";

/// Canonical unpadded base64url.
pub fn b64(bytes: &[u8]) -> String {
    const ABC: &[u8; 64] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";
    let mut out = String::new();
    for chunk in bytes.chunks(3) {
        let n = chunk.iter().enumerate().fold(0u32, |acc, (i, b)| acc | (u32::from(*b) << (16 - 8 * i)));
        for k in 0..=chunk.len() {
            out.push(ABC[((n >> (18 - 6 * k)) & 63) as usize] as char);
        }
    }
    out
}

pub fn hex(b: &[u8]) -> String {
    b.iter().map(|x| format!("{x:02x}")).collect()
}

pub fn key(n: u8) -> SigningKey {
    SigningKey::from_bytes(&[n; 32])
}

pub fn public(k: &SigningKey) -> String {
    b64(k.verifying_key().as_bytes())
}

pub fn rfc(ms: u64) -> String {
    heart_core::time::rfc3339(ms)
}

/// `HEART-v1/<kind>` + 0x00 + JCS(obj), built without the crate.
pub fn typed_bytes(kind: &str, obj: &Value) -> Vec<u8> {
    let mut b = b"HEART-v1/".to_vec();
    b.extend_from_slice(kind.as_bytes());
    b.push(0);
    b.extend_from_slice(jcs(obj).as_bytes());
    b
}

/// A typed signature (7.4 rule 17).
pub fn sign_as(k: &SigningKey, kind: &str, obj: &Value) -> String {
    b64(&k.sign(&typed_bytes(kind, obj)).to_bytes())
}

/// SHA-256 hex of the JCS of `v` (request and answer digests).
pub fn digest(v: &Value) -> String {
    hex(&Sha256::digest(jcs(v).as_bytes()))
}

/// Merges the members of `extra` into `obj`; a `null` member removes the key.
pub fn merge(obj: &mut Value, extra: Value) {
    if let Value::Object(m) = extra {
        for (k, v) in m {
            if v.is_null() {
                obj.as_object_mut().unwrap().remove(&k);
            } else {
                obj[k] = v;
            }
        }
    }
}

/// A UUID-shaped ID from a number and a tag digit.
pub fn uid(tag: u8, n: u64) -> String {
    format!("{n:08x}-{tag:x}{tag:x}{tag:x}{tag:x}-4000-8000-{n:012x}")
}

// ---------------------------------------------------------------- the log

/// RFC 9162 leaf hash, written here: SHA-256(0x00 || JCS(entry)).
pub fn leaf(entry: &Value) -> [u8; 32] {
    let mut h = Sha256::new();
    h.update([0u8]);
    h.update(jcs(entry).as_bytes());
    h.finalize().into()
}

fn node(l: &[u8; 32], r: &[u8; 32]) -> [u8; 32] {
    let mut h = Sha256::new();
    h.update([1u8]);
    h.update(l);
    h.update(r);
    h.finalize().into()
}

/// Naive RFC 9162 Merkle tree hash (Section 2.1.1).
pub fn mth(leaves: &[[u8; 32]]) -> [u8; 32] {
    match leaves.len() {
        0 => Sha256::digest([]).into(),
        1 => leaves[0],
        n => {
            let mut k = 1;
            while k * 2 < n {
                k *= 2;
            }
            node(&mth(&leaves[..k]), &mth(&leaves[k..]))
        }
    }
}

/// A Merkle log with its witnesses.
pub struct Log {
    pub entries: Vec<Value>,
    pub witnesses: Vec<SigningKey>,
}

impl Log {
    pub fn new(witnesses: usize) -> Log {
        Log { entries: Vec::new(), witnesses: (0..witnesses).map(|i| key(21 + i as u8)).collect() }
    }

    /// Appends an entry and returns its index.
    pub fn append(&mut self, entry: Value) -> u64 {
        self.entries.push(entry);
        self.entries.len() as u64 - 1
    }

    pub fn leaves(&self, size: usize) -> Vec<[u8; 32]> {
        self.entries[..size].iter().map(leaf).collect()
    }

    /// A head `{type, size, root, at, witnesses}`, signed by the witnesses
    /// whose positions are in `signers`.
    pub fn head(&self, size: usize, at: u64, signers: &[usize]) -> Value {
        let h = json!({"type": "head", "size": size, "root": hex(&mth(&self.leaves(size))), "at": rfc(at)});
        let w: Vec<Value> = signers
            .iter()
            .map(|i| json!({"key": public(&self.witnesses[*i]), "signature": sign_as(&self.witnesses[*i], "head", &h)}))
            .collect();
        let mut out = h;
        out["witnesses"] = json!(w);
        out
    }

    /// A `logInclusion` of entry `index` in the tree of `size`, under a head
    /// signed by `signers`.
    pub fn inclusion(&self, index: u64, size: usize, at: u64, signers: &[usize]) -> Value {
        let path = heart_core::switch::inclusion_path(index as usize, &self.leaves(size));
        json!({"index": index, "entry": self.entries[index as usize], "path": path.iter().map(|p| hex(p)).collect::<Vec<_>>(),
            "head": self.head(size, at, signers)})
    }

    /// All witnesses.
    pub fn all(&self) -> Vec<usize> {
        (0..self.witnesses.len()).collect()
    }
}

// ---------------------------------------------------------------- the Command Center

pub struct Cc {
    pub lease: SigningKey,
    pub cut: SigningKey,
    pub lift: SigningKey,
    pub answer: SigningKey,
    pub decision: SigningKey,
    pub owner: SigningKey,
    pub authority: SigningKey,
    pub root: SigningKey,
    pub log: Log,
    pub system: String,
}

impl Default for Cc {
    fn default() -> Self {
        Cc::new(3)
    }
}

impl Cc {
    /// A Command Center with `witnesses` log witnesses.
    pub fn new(witnesses: usize) -> Cc {
        Cc {
            lease: key(7),
            cut: key(8),
            lift: key(9),
            answer: key(10),
            decision: key(14),
            owner: key(12),
            authority: key(11),
            root: key(13),
            log: Log::new(witnesses),
            system: SYS.to_string(),
        }
    }

    /// `GET /cc/v1/keys`.
    pub fn keys(&self) -> Value {
        json!({"lease": public(&self.lease), "cut": public(&self.cut), "lift": public(&self.lift),
            "answer": public(&self.answer), "decision": public(&self.decision)})
    }

    /// `card.brain`: the Command Center's pins, the owner's cut key and one
    /// independent cut authority (scopes `authority_scopes`), and the root
    /// when `rooted`.
    pub fn card_brain(&self, rooted: bool, authority_scopes: &[&str]) -> Value {
        let mut b = json!({"commandCenter": {"url": "https://cc.example.com", "keys": self.keys()},
            "owner": OWNER, "models": [{"id": model()["id"]}], "uses": ["explain", "serve", "propose", "plan", "chat"],
            "cutAuthorities": [
                {"id": "independent", "key": public(&self.authority), "by": "cut-authority", "scopes": authority_scopes},
                {"id": "owner", "key": public(&self.owner), "by": "owner"}]});
        if rooted {
            b["root"] = self.root_pins(1, 2);
        }
        b
    }

    pub fn root_pins(&self, max_dishonest: u64, min: u64) -> Value {
        json!({"key": public(&self.root), "witnesses": self.log.witnesses.iter().map(public).collect::<Vec<_>>(),
            "maxDishonest": max_dishonest, "minWitnesses": min, "witnessCertificates": self.witness_certificates()})
    }

    /// The root's certificate for `witness` of each witness key: a year,
    /// from 200 days before T0 (rule 16).
    pub fn witness_certificates(&self) -> Vec<Value> {
        self.log
            .witnesses
            .iter()
            .enumerate()
            .map(|(i, w)| {
                let c = json!({"serial": uid(9, i as u64), "key": public(w), "for": ["witness"], "scopes": ["all"],
                    "notBefore": rfc(T0 - 200 * DAY), "notAfter": rfc(T0 + 165 * DAY), "root": public(&self.root)});
                json!({"certificate": c, "signature": sign_as(&self.root, "certificate", &c)})
            })
            .collect()
    }

    /// A lease answering `renewal` (its nonce and cut epoch), signed by the lease key.
    pub fn lease(&self, renewal: &Value, id: &str, issued: u64, sec: u64, uses: &[&str], extra: Value) -> Value {
        self.lease_raw(
            &self.lease,
            renewal["nonce"].as_str().unwrap_or(""),
            renewal["cutEpoch"].as_u64().unwrap_or(0),
            id,
            issued,
            sec,
            uses,
            extra,
        )
    }

    #[allow(clippy::too_many_arguments)]
    pub fn lease_raw(
        &self,
        k: &SigningKey,
        nonce: &str,
        epoch: u64,
        id: &str,
        issued: u64,
        sec: u64,
        uses: &[&str],
        extra: Value,
    ) -> Value {
        let mut l = json!({"type": "lease", "system": self.system, "lease": id, "nonce": nonce, "cutEpoch": epoch,
            "models": [model()], "uses": uses, "issuedAt": rfc(issued), "expiresAt": rfc(issued + sec * SEC)});
        merge(&mut l, extra);
        json!({"lease": l, "signature": sign_as(k, "lease", &l)})
    }

    /// A Cut wrapper `{signal, signature}` signed by `k`.
    pub fn cut_by(&self, k: &SigningKey, id: &str, kind: &str, scope: &str, at: u64, extra: Value) -> Value {
        let mut s = json!({"type": "cut", "id": id, "kind": kind, "scope": scope, "at": rfc(at)});
        // The one system it is for, unless it is a broadcast.
        if extra.get("broadcast").is_none() {
            s["system"] = json!(self.system);
        }
        merge(&mut s, extra);
        json!({"signal": s, "signature": sign_as(k, "cut", &s)})
    }

    /// The Command Center's cut of this device.
    pub fn cut(&self, id: &str, at: u64) -> Value {
        self.cut_by(&self.cut, id, "brain-off", &format!("device:{}", self.system), at, json!({}))
    }

    /// The Command Center's cut of this device under a root: with its
    /// logged certificate for `cut` (rule 16), an hour either side of `at`.
    pub fn cut_certified(&mut self, id: &str, at: u64) -> Value {
        let mut w = self.cut(id, at);
        let k = self.cut.clone();
        let (dev, owner) = (format!("device:{}", self.system), format!("owner:{OWNER}"));
        w["certificate"] = self.certificate(&k, &["cut"], &[&dev, &owner], at - HOUR, at + HOUR);
        w
    }

    /// Attaches to a broad cut's wrapper the step proof of rule 9.8: a
    /// `{kind: "rollout", at, cut, key, step}` entry for the cut's signer
    /// `k`, dated `at`, under a head at `head_at` signed by `signers`.
    pub fn rollout(
        &mut self,
        mut wrapper: Value,
        k: &SigningKey,
        step: u64,
        at: u64,
        head_at: u64,
        signers: &[usize],
    ) -> Value {
        let entry =
            json!({"kind": "rollout", "at": rfc(at), "cut": wrapper["signal"]["id"], "key": public(k), "step": step});
        let i = self.log.append(entry);
        wrapper["rollout"] = self.log.inclusion(i, self.log.entries.len(), head_at, signers);
        wrapper
    }

    /// Writes a cut wrapper into the log and attaches its inclusion (under a
    /// head of the whole log, signed by `signers`).
    pub fn log_cut(&mut self, mut wrapper: Value, at: u64, signers: &[usize]) -> Value {
        let kind = if wrapper["signal"].get("confirms").is_some() { "confirm" } else { "cut" };
        let entry = json!({"kind": kind, "at": wrapper["signal"]["at"], "signal": wrapper["signal"], "signature": wrapper["signature"]});
        let i = self.log.append(entry);
        wrapper["log"] = self.log.inclusion(i, self.log.entries.len(), at, signers);
        wrapper
    }

    /// A Lift wrapper `{lift, signature}` signed by `k`.
    #[allow(clippy::too_many_arguments)]
    pub fn lift_by(
        &self,
        k: &SigningKey,
        id: &str,
        cut: &str,
        scope: &str,
        epoch: u64,
        by: &str,
        at: u64,
        extra: Value,
    ) -> Value {
        let mut l =
            json!({"type": "lift", "id": id, "cut": cut, "scope": scope, "epoch": epoch, "by": by, "at": rfc(at)});
        merge(&mut l, extra);
        json!({"lift": l, "signature": sign_as(k, "lift", &l)})
    }

    /// The Command Center's Lift of `cut` (scope `scope`).
    pub fn lift(&self, id: &str, cut: &str, scope: &str, at: u64) -> Value {
        self.lift_by(&self.lift, id, cut, scope, 0, "command-center", at, json!({}))
    }

    /// Rule 10.6: writes a Lift into the log as `{kind: "lift", at, cut,
    /// lift}` and attaches its inclusion (`liftLog`), under a head at `at`
    /// signed by every witness.
    pub fn log_lift(&mut self, mut wrapper: Value, at: u64) -> Value {
        let entry = json!({"kind": "lift", "at": wrapper["lift"]["at"], "cut": wrapper["lift"]["cut"], "lift": wrapper["lift"]});
        let i = self.log.append(entry);
        let all = self.log.all();
        wrapper["liftLog"] = self.log.inclusion(i, self.log.entries.len(), at, &all);
        wrapper
    }

    /// The root's restore of a cut, logged, then its `lift` entry logged at
    /// `lift_at`; returns the `restore` part of a Lift wrapper.
    #[allow(clippy::too_many_arguments)]
    pub fn restore(
        &mut self,
        id: &str,
        cut: &str,
        scope: &str,
        at: u64,
        not_before: u64,
        not_after: u64,
        epoch: u64,
        lift_at: u64,
        signers: &[usize],
    ) -> Value {
        self.restore_witnessed(id, cut, scope, at, not_before, not_after, epoch, at, lift_at, signers)
    }

    /// As [`Cc::restore`], with the restore's entry first witnessed at
    /// `witnessed` (its entry dated `at`).
    #[allow(clippy::too_many_arguments)]
    pub fn restore_witnessed(
        &mut self,
        id: &str,
        cut: &str,
        scope: &str,
        at: u64,
        not_before: u64,
        not_after: u64,
        epoch: u64,
        witnessed: u64,
        lift_at: u64,
        signers: &[usize],
    ) -> Value {
        let r = json!({"type": "restore", "id": id, "cut": cut, "scope": scope, "at": rfc(at), "notBefore": rfc(not_before),
            "notAfter": rfc(not_after), "epoch": epoch, "review": REVIEW});
        let sig = sign_as(&self.root, "restore", &r);
        let ri = self.log.append(json!({"kind": "restore", "at": rfc(at), "restore": r, "signature": sig}));
        // The restore is witnessed when it is written; the lift entry later.
        let log = self.log.inclusion(ri, self.log.entries.len(), witnessed, signers);
        let li = self.log.append(json!({"kind": "lift", "at": rfc(lift_at), "cut": cut, "restore": id}));
        let size = self.log.entries.len();
        json!({"restore": r, "signature": sig, "log": log, "liftLog": self.log.inclusion(li, size, lift_at, signers)})
    }

    /// A signed answer (7.4 rule 5) for `request`, under `lease`.
    pub fn answer_for(&self, k: &SigningKey, answer: &Value, lease: &str, request: &Value, at: u64) -> Value {
        let body = json!({"type": "answer", "system": self.system, "lease": lease, "requestDigest": digest(request),
            "answerDigest": digest(answer), "model": model(), "at": rfc(at)});
        let mut out = answer.clone();
        let mut signed = body.clone();
        signed["signature"] = json!(sign_as(k, "answer", &body));
        out["signed"] = signed;
        out
    }

    /// A signer certificate for `of`, logged.
    pub fn certificate(&mut self, of: &SigningKey, purpose: &[&str], scopes: &[&str], from: u64, to: u64) -> Value {
        let c = json!({"serial": uid(3, self.log.entries.len() as u64), "key": public(of), "for": purpose, "scopes": scopes,
            "notBefore": rfc(from), "notAfter": rfc(to), "root": public(&self.root)});
        let sig = sign_as(&self.root, "certificate", &c);
        // `{kind: "certificate", at, certificate, signature}`.
        let i = self.log.append(json!({"kind": "certificate", "at": rfc(from), "certificate": c, "signature": sig}));
        let all = self.log.all();
        json!({"certificate": c, "signature": sig, "log": self.log.inclusion(i, self.log.entries.len(), from, &all)})
    }
}

pub fn model() -> Value {
    json!({"id": "example/large", "version": "2026-10-01"})
}

impl Cc {
    /// A logged revocation of a certificate's serial, under a head
    /// witnessed at `at` (a renewal reply's `revocations` item). It names
    /// the revoked certificate's `notAfter`, here a year after `at`.
    pub fn revocation(&mut self, serial: &str, at: u64) -> Value {
        let i = self
            .log
            .append(json!({"kind": "revoke", "at": rfc(at), "serial": serial, "notAfter": rfc(at + 365 * DAY)}));
        let all = self.log.all();
        self.log.inclusion(i, self.log.entries.len(), at, &all)
    }
}

/// A WebAuthn assertion by the Ed25519 passkey `k` over `digest` (hex):
/// the `proof` member of a request's `presence`.
pub fn assertion(k: &SigningKey, digest: &str) -> String {
    let bytes: Vec<u8> = (0..32).map(|i| u8::from_str_radix(&digest[2 * i..2 * i + 2], 16).unwrap()).collect();
    let client =
        json!({"type": "webauthn.get", "challenge": b64(&bytes), "origin": "https://owner.example"}).to_string();
    let mut auth = Sha256::digest(b"owner.example").to_vec();
    auth.push(0x05);
    auth.extend_from_slice(&[0, 0, 0, 1]);
    let mut signed = auth.clone();
    signed.extend_from_slice(&Sha256::digest(client.as_bytes()));
    let sig = k.sign(&signed);
    let proof = json!({"credentialId": "b3duZXIta2V5LTAwMDAwMQ", "authenticatorData": b64(&auth), "clientDataJSON": b64(client.as_bytes()),
        "signature": b64(&sig.to_bytes())});
    b64(proof.to_string().as_bytes())
}
