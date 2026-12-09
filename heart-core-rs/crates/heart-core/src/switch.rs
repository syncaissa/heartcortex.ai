//! The judge of the brain switch: Lease, Cut and Lift (API Standard 7.4).
//!
//! One rule joins three signed objects: the brain may run only while there is
//! a valid **Lease** and no **Cut** is in force. A Lease never removes a Cut;
//! only a **Lift** does, and a Lift removes only the cut it names.
//!
//! This module holds everything both judges share, the Core and the Warden:
//! typed signatures, strict parsing, the public log's Merkle proofs, the pins,
//! the saved cut set, and the checks of a Cut and of a Lift. It does no I/O,
//! keeps no clock of its own, and never reads a clock to decide whether a cut
//! applies (rule 9.1).
use alloc::collections::BTreeMap;
use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec::Vec;
use core::cell::{Cell, RefCell};
use ed25519_dalek::{Signature, VerifyingKey};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};

use crate::time::parse_rfc3339;

/// Waiting period of a wide lift, fixed in the system (7.4 rule 13).
pub const WAIT_WIDE_MS: u64 = 24 * 3_600_000;
/// Waiting period of a lift of everything.
pub const WAIT_ALL_MS: u64 = 72 * 3_600_000;
/// Waiting period of a tripwire lift, on the monotonic clock.
pub const WAIT_TRIP_MS: u64 = 3_600_000;
/// Life of a provisional (unlogged) wide cut, on the monotonic clock.
pub const PROVISIONAL_MS: u64 = 24 * 3_600_000;
/// Longest certificate for an online key (7.4 rule 16).
pub const CERT_MAX_MS: u64 = 24 * 3_600_000;
/// Longest certificate for a witness key.
pub const WITNESS_CERT_MAX_MS: u64 = 365 * 24 * 3_600_000;
/// The cuts remembered per signer, for duplicates.
const SEEN_PER_SIGNER: usize = 4096;
/// Wide cuts one signer may make lasting within 30 days (7.4 rule 11).
const WIDE_PER_30_DAYS: usize = 3;
const DAYS_30_MS: u64 = 30 * 24 * 3_600_000;
/// The replay window, 30 days (rules 9.4, 11 and 16): a certificate for
/// `cut` counts only while its `notAfter` is less than this before the
/// trusted time, and a revoked serial is kept until then.
pub const REPLAY_WINDOW_MS: u64 = DAYS_30_MS;
/// The longest offer of a broadcast after its `at`.
const BROADCAST_MAX_MS: u64 = 7 * 24 * 3_600_000;
const DAY_MS: u64 = 24 * 3_600_000;
/// The per-system cap of cuts from others (7.4 rule 11.1): at most this many
/// in each window, on the saved monotonic clock. Firmware constants.
pub const CAP_WINDOWS: [(u64, usize); 3] = [(DAY_MS, 4), (30 * DAY_MS, 10), (365 * DAY_MS, 40)];
/// A ring record leaves after the longest window.
pub const CAP_KEEP_MS: u64 = 365 * DAY_MS;
/// The cooling-off of a complete Lift (7.4 rule 13.1), on the saved
/// monotonic clock.
pub const COOLING_MS: u64 = 3_600_000;
/// The most Lifts held in their cooling-off at once (rule 13.1).
pub const HELD_MAX: usize = 16;
/// The shortest wait on the root path (rule 14): every cut but a confirmed
/// wide cut (24 or 72 hours) and the root key's own (none).
pub const ROOT_PATH_MIN_MS: u64 = 3_600_000;
/// The number of buckets of a broad cut (rule 9.8).
pub const BUCKETS: u32 = 10_000;
/// The buckets each step reaches: step 1, 2, 3 (rule 9.8).
pub const STEP_BUCKETS: [u32; 3] = [100, 1_000, 10_000];
/// How long after the witnessed head of the cut's own log a step's
/// `rollout` entry may be dated: step 2, step 3 (rule 9.8).
pub const STEP_AFTER_MS: [u64; 2] = [30 * 60_000, 60 * 60_000];
/// Under a root, a proof counts only under a witnessed head at most this
/// old on the trusted time (rule 10.6).
pub const FRESH_MS: u64 = 3_600_000;
/// A lapse of the lease longer than this erases the brain's store (rule
/// 24): the scratch epoch rises. A Part 8 profile may only lower it.
pub const LAPSE_ERASE_MS: u64 = 3_600_000;
/// Drills ended by their salt are counted over this long (rule 9.7).
pub const DRILL_WINDOW_MS: u64 = 30 * DAY_MS;
/// Drills ended by their salt also leave the device ring (rule 9.7), but no
/// 30 days, by the drills' own dates, ever hold more than this many that left
/// it; a later one stays counted there.
pub const DRILL_CAP_REFUNDS: usize = 2;
/// A drill that left the device ring is remembered this long, by its date:
/// any 30 days that hold a later drill's date (a drill's cut lapses within
/// a day, rule 10.5) lie within it.
pub const DRILL_REFUND_KEEP_MS: u64 = 2 * DRILL_WINDOW_MS;
/// The hold of an owner's safety cut lifted by the owner alone, on a system
/// whose Card states no second owner is enrolled (rule 13.2).
pub const SINGLE_PERSON_WAIT_MS: u64 = DAY_MS;
/// The most approvals one Lift or policy proof carries (brain-lift,
/// brain-lease).
pub const APPROVALS_MAX: usize = 8;
/// A relay blocks a source after this many failures in an hour (HEART
/// Command Center 1.0, Section 4.9 rule 2) ...
pub const RELAY_FAILURES: usize = 10;
/// ... for this long.
pub const RELAY_BLOCK_MS: u64 = 3_600_000;
/// A system takes at most this many switch messages a minute from one
/// source that is not its Command Center (rule 15).
pub const SWITCH_PER_MINUTE: usize = 10;
/// A lease policy ends at most this long after a person approved it (rule 3.5).
pub const POLICY_MAX_MS: u64 = 30 * DAY_MS;
/// The refusal code of a cut beyond the per-system cap (rule 11.1): `409
/// conflict` with `cap: "device"` over HTTP.
pub const CAP_DEVICE: &str = "cap-device";
/// The refusal code of a Lift that waits for a fresh log proof (rule 10.6):
/// `202` with `proof: "stale"` over HTTP. It changes nothing.
pub const PROOF_STALE: &str = "proof-stale";

// ---------------------------------------------------------------- encoding

/// Decodes canonical, unpadded base64url: any other spelling of the same
/// bytes is refused, so every key and signature has exactly one form.
pub fn unb64(s: &str) -> Option<Vec<u8>> {
    let val = |c: u8| -> Option<u32> {
        Some(match c {
            b'A'..=b'Z' => u32::from(c - b'A'),
            b'a'..=b'z' => u32::from(c - b'a') + 26,
            b'0'..=b'9' => u32::from(c - b'0') + 52,
            b'-' => 62,
            b'_' => 63,
            _ => return None,
        })
    };
    let bytes = s.as_bytes();
    if bytes.len() % 4 == 1 {
        return None;
    }
    let mut out = Vec::with_capacity(bytes.len() * 3 / 4);
    for chunk in bytes.chunks(4) {
        let mut n = 0u32;
        for (i, c) in chunk.iter().enumerate() {
            n |= val(*c)? << (18 - 6 * i);
        }
        let keep = chunk.len() - 1;
        // Canonical: the bits after the last whole byte are zero.
        let low_bits = 24 - 8 * keep as u32;
        if low_bits > 0 && (n & ((1u32 << low_bits) - 1)) != 0 {
            return None;
        }
        for k in 0..keep {
            out.push((n >> (16 - 8 * k)) as u8);
        }
    }
    Some(out)
}

/// The bytes that are signed for an object of `kind`: ASCII `HEART-v1/`,
/// the kind, a zero byte, and the RFC 8785 JSON of the object (7.4 rule 17).
pub fn signed_bytes(kind: &str, obj: &Value) -> Vec<u8> {
    let mut b = Vec::with_capacity(16 + kind.len());
    b.extend_from_slice(b"HEART-v1/");
    b.extend_from_slice(kind.as_bytes());
    b.push(0);
    b.extend_from_slice(crate::jcs::to_string(obj).as_bytes());
    b
}

/// Kinds whose objects carry their own `type`, which must match.
const TYPED: [&str; 8] = ["lease", "cut", "lift", "restore", "answer", "head", "rotation", "move"];

/// True only if `sig` is a valid strict Ed25519 signature by `key` over the
/// signed bytes of `obj` as a `kind`. A signature made for one kind never
/// verifies as another.
pub fn verify_typed(key: &str, kind: &str, obj: &Value, sig: &str) -> bool {
    typed_bytes(kind, obj).is_some_and(|b| verify_raw(key, &b, sig))
}

/// Every type of signed object (API Standard 7.4 rule 17).
pub const TYPES: [&str; 14] = [
    "lease",
    "cut",
    "lift",
    "restore",
    "answer",
    "decision",
    "head",
    "certificate",
    "warden-status",
    "renewal-audit",
    "rotation",
    "move",
    "member",
    "release",
];

/// The signed bytes of `obj` as a `kind`, or `None` when the kind is unknown,
/// the object's own `type` does not match it, or it holds a number that is
/// not an integer below 2^53.
pub fn typed_bytes(kind: &str, obj: &Value) -> Option<Vec<u8>> {
    if !TYPES.contains(&kind) || (TYPED.contains(&kind) && obj["type"].as_str() != Some(kind)) || !numbers_ok(obj) {
        return None;
    }
    Some(signed_bytes(kind, obj))
}

/// Strict Ed25519 over raw bytes, with canonical base64url key and signature.
pub fn verify_raw(key: &str, msg: &[u8], sig: &str) -> bool {
    let (Some(k), Some(s)) = (unb64(key), unb64(sig)) else { return false };
    let (Ok(k), Ok(s)) = (<[u8; 32]>::try_from(k.as_slice()), <[u8; 64]>::try_from(s.as_slice())) else {
        return false;
    };
    let Ok(vk) = VerifyingKey::from_bytes(&k) else { return false };
    if vk.is_weak() {
        return false;
    }
    vk.verify_strict(msg, &Signature::from_bytes(&s)).is_ok()
}

/// The kind of a passkey's raw public key (API Standard 7.4 rule 13).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum PasskeyKey {
    /// COSE `alg` -8 (or no `alg`): the 32-byte Ed25519 key.
    Ed25519,
    /// COSE `alg` -7 (ES256): the 65-byte uncompressed P-256 point
    /// `0x04 || x || y`; the assertion signature is ASN.1 DER.
    P256,
}

/// The kind a passkey entry's `alg` and raw key name together: `alg` -8 or
/// absent (`None`) with 32 bytes is Ed25519; `alg` -7 with 65 bytes whose
/// first is `0x04` is P-256. Any other pair (another `alg`, another length,
/// a compressed point, an `alg` that does not match the key) is `None`.
pub fn passkey_key(alg: Option<i64>, key: &[u8]) -> Option<PasskeyKey> {
    match (alg, key.len(), key.first()) {
        (None | Some(-8), 32, _) => Some(PasskeyKey::Ed25519),
        (Some(-7), 65, Some(4)) => Some(PasskeyKey::P256),
        _ => None,
    }
}

/// Why a passkey assertion's signature was not accepted.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum PasskeyFail {
    /// The signature is not in its form: not 64 bytes for Ed25519, not
    /// strict DER of two integers 1 to n - 1 for P-256.
    Form,
    /// The key is not a usable key: a weak Ed25519 key, or a P-256 point
    /// that is not on the curve.
    Key,
    /// The signature does not verify.
    Signature,
}

/// Verifies a passkey assertion's signature `sig` over `msg`
/// (`authenticatorData || SHA-256(clientDataJSON)`, WebAuthn) by the raw
/// `key` of `kind`: strict Ed25519, or ECDSA P-256 with SHA-256 whose
/// signature is DER, accepting a low or a high `s` as WebAuthn does.
///
/// # Errors
/// Says whether the signature's form, the key or the signature failed.
pub fn verify_passkey(kind: PasskeyKey, key: &[u8], msg: &[u8], sig: &[u8]) -> Result<(), PasskeyFail> {
    match kind {
        PasskeyKey::Ed25519 => {
            let s = <[u8; 64]>::try_from(sig).map_err(|_| PasskeyFail::Form)?;
            let k = <[u8; 32]>::try_from(key).map_err(|_| PasskeyFail::Key)?;
            let vk = VerifyingKey::from_bytes(&k).map_err(|_| PasskeyFail::Key)?;
            if vk.is_weak() {
                return Err(PasskeyFail::Key);
            }
            vk.verify_strict(msg, &Signature::from_bytes(&s)).map_err(|_| PasskeyFail::Signature)
        }
        PasskeyKey::P256 => {
            use p256::ecdsa::signature::Verifier;
            let s = p256::ecdsa::Signature::from_der(sig).map_err(|_| PasskeyFail::Form)?;
            if key.len() != 65 || key[0] != 4 {
                return Err(PasskeyFail::Key);
            }
            let vk = p256::ecdsa::VerifyingKey::from_sec1_bytes(key).map_err(|_| PasskeyFail::Key)?;
            vk.verify(msg, &s).map_err(|_| PasskeyFail::Signature)
        }
    }
}

/// Two keys are the same if their decoded bytes are.
pub fn same_key(a: &str, b: &str) -> bool {
    matches!((unb64(a), unb64(b)), (Some(x), Some(y)) if x.len() == 32 && x == y)
}

fn hex(b: &[u8]) -> String {
    b.iter().map(|x| format!("{x:02x}")).collect()
}

fn unhex32(s: &str) -> Option<[u8; 32]> {
    if s.len() != 64 || !s.bytes().all(|c| c.is_ascii_digit() || (b'a'..=b'f').contains(&c)) {
        return None;
    }
    let mut out = [0u8; 32];
    for (i, o) in out.iter_mut().enumerate() {
        *o = u8::from_str_radix(&s[2 * i..2 * i + 2], 16).ok()?;
    }
    Some(out)
}

// ---------------------------------------------------------------- the public log (RFC 9162)

/// The leaf hash of a log entry: SHA-256 of a zero byte and its RFC 8785 JSON.
pub fn leaf_hash(entry: &Value) -> [u8; 32] {
    let mut h = Sha256::new();
    h.update([0u8]);
    h.update(crate::jcs::to_string(entry).as_bytes());
    h.finalize().into()
}

/// An interior node: SHA-256 of a one byte and both children.
pub fn node_hash(l: &[u8; 32], r: &[u8; 32]) -> [u8; 32] {
    let mut h = Sha256::new();
    h.update([1u8]);
    h.update(l);
    h.update(r);
    h.finalize().into()
}

/// The Merkle tree hash of leaves (RFC 9162, Section 2.1.1).
pub fn tree_hash(leaves: &[[u8; 32]]) -> [u8; 32] {
    match leaves.len() {
        0 => Sha256::digest([]).into(),
        1 => leaves[0],
        n => {
            let k = largest_power_below(n);
            node_hash(&tree_hash(&leaves[..k]), &tree_hash(&leaves[k..]))
        }
    }
}

fn largest_power_below(n: usize) -> usize {
    let mut k = 1;
    while k * 2 < n {
        k *= 2;
    }
    k
}

/// The inclusion path of leaf `m` in `leaves` (RFC 9162, Section 2.1.3.1).
pub fn inclusion_path(m: usize, leaves: &[[u8; 32]]) -> Vec<[u8; 32]> {
    let n = leaves.len();
    if n <= 1 {
        return Vec::new();
    }
    let k = largest_power_below(n);
    if m < k {
        let mut p = inclusion_path(m, &leaves[..k]);
        p.push(tree_hash(&leaves[k..]));
        p
    } else {
        let mut p = inclusion_path(m - k, &leaves[k..]);
        p.push(tree_hash(&leaves[..k]));
        p
    }
}

/// The root an inclusion proof leads to (RFC 9162, Section 2.1.3.2), or
/// `None` if the proof is malformed.
pub fn root_from_path(index: u64, size: u64, leaf: [u8; 32], path: &[[u8; 32]]) -> Option<[u8; 32]> {
    if index >= size {
        return None;
    }
    let (mut fn_, mut sn) = (index, size - 1);
    let mut r = leaf;
    for p in path {
        if sn == 0 {
            return None;
        }
        if fn_ & 1 == 1 || fn_ == sn {
            r = node_hash(p, &r);
            if fn_ & 1 == 0 {
                while fn_ & 1 == 0 && fn_ != 0 {
                    fn_ >>= 1;
                    sn >>= 1;
                }
            }
        } else {
            r = node_hash(&r, p);
        }
        fn_ >>= 1;
        sn >>= 1;
    }
    (sn == 0).then_some(r)
}

// ---------------------------------------------------------------- refusals

/// Why a cut, lift or lease was refused: HTTP status, problem code,
/// explanation, and whether it is a **forgery**: a signature on the object
/// itself that does not verify under a key the receiver pinned (API Standard
/// 7.4 rule 20; HEART Warden 1.0, Section 10 rule 2). Every other refusal is
/// an error, and never counts towards tamper.
pub type Refusal = (u16, &'static str, String, bool);

fn refuse(status: u16, code: &'static str, why: &str) -> Refusal {
    (status, code, why.to_string(), false)
}

fn malformed(why: &str) -> Refusal {
    refuse(400, "invalid-request", why)
}

fn denied(why: &str) -> Refusal {
    refuse(403, "signature-invalid", why)
}

fn forged(why: &str) -> Refusal {
    (403, "signature-invalid", why.to_string(), true)
}

fn conflict(why: &str) -> Refusal {
    refuse(409, "conflict", why)
}

// ---------------------------------------------------------------- shapes

/// True if `v` is an object with every `required` member and no member
/// outside `required` and `optional`.
fn members(v: &Value, required: &[&str], optional: &[&str]) -> bool {
    v.as_object().is_some_and(|m| {
        required.iter().all(|k| m.contains_key(*k))
            && m.keys().all(|k| required.contains(&k.as_str()) || optional.contains(&k.as_str()))
    })
}

/// A lease's `offline.envelope`: a name, `^[a-z0-9][a-z0-9-]*$` (rule 19.4).
pub(crate) fn envelope_name_ok(s: &str) -> bool {
    s.bytes().next().is_some_and(|c| c.is_ascii_lowercase() || c.is_ascii_digit())
        && s.bytes().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == b'-')
}

fn b64_chars(s: &str) -> bool {
    s.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'-' || c == b'_')
}

/// A key: canonical base64url of 32 bytes.
pub fn key_ok(v: &Value) -> bool {
    v.as_str().is_some_and(|k| k.len() == 43 && b64_chars(k) && unb64(k).is_some_and(|b| b.len() == 32))
}

/// A signature: canonical base64url of 64 bytes.
fn sig_ok(v: &Value) -> bool {
    v.as_str().is_some_and(|k| k.len() == 86 && b64_chars(k) && unb64(k).is_some_and(|b| b.len() == 64))
}

/// A strict RFC 3339 time, in ms since 1970 (0 before).
fn time_of(v: &Value) -> Option<u64> {
    let ns = crate::time::parse_rfc3339_ns(v.as_str()?)?;
    Some(u64::try_from(ns.div_euclid(1_000_000)).unwrap_or(0))
}

fn hex64(v: &Value) -> bool {
    v.as_str().is_some_and(|s| s.len() == 64 && s.bytes().all(|c| c.is_ascii_digit() || (b'a'..=b'f').contains(&c)))
}

/// True if `s` is a system ID for the brain module: reverse DNS, lower
/// case, at most 128 bytes, so `device:<id>` is a scope (7.4 rule 9.2).
pub fn system_id_ok(s: &str) -> bool {
    let mut parts = s.split('.');
    let first = parts.next().unwrap_or("");
    let rest: Vec<&str> = parts.collect();
    s.len() <= 128
        && !first.is_empty()
        && first.bytes().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit())
        && !rest.is_empty()
        && rest
            .iter()
            .all(|p| !p.is_empty() && p.bytes().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == b'-'))
}

/// A model `{id, version, sha256?, local?}` (brain-lease.schema.json).
fn model_ok(v: &Value) -> bool {
    members(v, &["id", "version"], &["sha256", "local"])
        && v["id"].as_str().is_some_and(|s| !s.is_empty() && s.len() <= 200)
        && v["version"].as_str().is_some_and(|s| !s.is_empty() && s.len() <= 100)
        && v.get("sha256").is_none_or(hex64)
        && v.get("local").is_none_or(Value::is_boolean)
}

/// At least `min` distinct uses, each a known one.
fn uses_ok(v: &Value, min: usize) -> bool {
    v.as_array().is_some_and(|a| {
        a.len() >= min
            && a.iter().all(|u| u.as_str().is_some_and(|u| crate::brain::USES.contains(&u)))
            && (1..a.len()).all(|i| !a[..i].contains(&a[i]))
    })
}

// ---------------------------------------------------------------- the log

/// Reads a `logHead`'s shape: `{type: "head", size, root, at, witnesses}`
/// and nothing else, at most 16 witnesses, each `{key, signature}`.
/// Returns `(size, root hash, at)`.
fn head_shape(head: &Value) -> Result<(u64, [u8; 32], u64), Refusal> {
    let bad = || malformed("The log head is malformed");
    if !members(head, &["type", "size", "root", "at", "witnesses"], &[]) || head["type"] != "head" {
        return Err(bad());
    }
    let size = head["size"].as_u64().filter(|s| (1..(1 << 53)).contains(s)).ok_or_else(bad)?;
    let tree = head["root"].as_str().and_then(unhex32).ok_or_else(bad)?;
    let at = time_of(&head["at"]).ok_or_else(bad)?;
    let ws = head["witnesses"].as_array().filter(|w| w.len() <= 16).ok_or_else(bad)?;
    if !ws.iter().all(|w| members(w, &["key", "signature"], &[]) && key_ok(&w["key"]) && sig_ok(&w["signature"])) {
        return Err(bad());
    }
    Ok((size, tree, at))
}

/// Checks a witnessed head: enough distinct pinned witnesses signed
/// `{type: "head", size, root, at}` (7.4 rule 16). A head that counts raises
/// `root`'s newest head time, which the receiver takes into its time floor
/// once it accepts the message. Returns `(size, root hash, at, witnesses)`.
///
/// # Errors
/// `400` for a malformed head, `403` for too few witnesses.
pub fn judge_head(root: &RootPins, head: &Value) -> Result<(u64, [u8; 32], u64, usize), Refusal> {
    let (size, tree, at) = head_shape(head)?;
    let signed = json!({"type": "head", "size": size, "root": head["root"], "at": head["at"]});
    let mut good: Vec<Vec<u8>> = Vec::new();
    for w in head["witnesses"].as_array().into_iter().flatten() {
        let (Some(k), Some(s)) = (w["key"].as_str(), w["signature"].as_str()) else { continue };
        let Some(kb) = unb64(k) else { continue };
        if root.witnesses.iter().any(|p| same_key(p, k))
            && !good.contains(&kb)
            && verify_typed(k, "head", &signed, s)
            && root.witness_certified(k, at)
        {
            good.push(kb);
        }
    }
    if good.len() < root.min_witnesses {
        return Err(denied(&format!(
            "The log head has {} of the {} witness signatures needed",
            good.len(),
            root.min_witnesses
        )));
    }
    root.newest_head.set(root.newest_head.get().max(at));
    Ok((size, tree, at, good.len()))
}

/// Checks a witnessed head: at least `root.min` distinct pinned witness keys
/// signed `{type: "head", size, root, at}`.
///
/// # Errors
/// Why the head is not good enough.
pub fn check_head(root: &RootPins, head: &Value) -> Result<(u64, [u8; 32]), String> {
    head_witnesses(root, head).map(|(size, tree, _)| (size, tree))
}

/// [`check_head`], also returning how many witnesses counted.
///
/// # Errors
/// Why the head is not good enough.
pub fn head_witnesses(root: &RootPins, head: &Value) -> Result<(u64, [u8; 32], usize), String> {
    judge_head(root, head).map(|(s, t, _, n)| (s, t, n)).map_err(|r| r.2)
}

/// True if a `logHead` has its shape.
pub fn head_shape_ok(head: &Value) -> bool {
    head_shape(head).is_ok()
}

/// One proved log entry: its index, the size and time of the head that
/// proves it.
#[derive(Clone, Copy, Debug)]
pub struct Included {
    /// The entry's index.
    pub index: u64,
    /// The size of the head's tree.
    pub size: u64,
    /// The head's witnessed time, ms.
    pub at: u64,
}

/// Checks a `logInclusion` `{entry, index, path, head}`: the entry is in the
/// tree whose witnessed head it carries.
///
/// # Errors
/// `400` for a malformed proof, `403` for one that does not hold.
pub fn judge_inclusion(root: &RootPins, inc: &Value) -> Result<Included, Refusal> {
    let bad = || malformed("The log inclusion is malformed");
    if !members(inc, &["entry", "index", "path", "head"], &[])
        || !inc["entry"].is_object()
        || !numbers_ok(&inc["entry"])
    {
        return Err(bad());
    }
    let index = inc["index"].as_u64().filter(|i| *i < (1 << 53)).ok_or_else(bad)?;
    let path: Vec<[u8; 32]> = inc["path"]
        .as_array()
        .filter(|p| p.len() <= 64)
        .ok_or_else(bad)?
        .iter()
        .map(|h| h.as_str().and_then(unhex32))
        .collect::<Option<_>>()
        .ok_or_else(bad)?;
    let (size, tree, at, _) = judge_head(root, &inc["head"])?;
    match root_from_path(index, size, leaf_hash(&inc["entry"]), &path) {
        Some(r) if r == tree => Ok(Included { index, size, at }),
        _ => Err(denied("The entry is not in the witnessed log")),
    }
}

/// True if a proof under a witnessed head of time `head_ms` counts on the
/// trusted time `trusted` (ms; 0 for none): at most an hour old (rule 10.6).
/// With no trusted time yet the head is the floor, so it is fresh.
pub fn fresh(head_ms: u64, trusted: u64) -> bool {
    trusted == 0 || head_ms.saturating_add(FRESH_MS) >= trusted
}

/// The leaf of a device in a cut entry's `reachRoot` (rule 9.9): SHA-256 of
/// a zero byte and the 32 bytes of its salted ID hash `d`.
pub fn reach_leaf(d: &[u8; 32]) -> [u8; 32] {
    let mut h = Sha256::new();
    h.update([0u8]);
    h.update(d);
    h.finalize().into()
}

/// True if `reach` (`{index, size, path}`) proves `d` in `entry`'s
/// `reachRoot` (RFC 9162 inclusion, rule 9.9). A reach that fails is no
/// reach: the cut is then provisional, never refused.
pub fn reach_ok(d: &[u8; 32], reach: &Value, entry: &Value) -> bool {
    if !members(reach, &["index", "size", "path"], &[]) {
        return false;
    }
    let (Some(index), Some(size)) = (
        reach["index"].as_u64().filter(|i| *i < (1 << 53)),
        reach["size"].as_u64().filter(|s| (1..(1 << 53)).contains(s)),
    ) else {
        return false;
    };
    let Some(path) = reach["path"]
        .as_array()
        .filter(|p| p.len() <= 64)
        .and_then(|p| p.iter().map(|h| h.as_str().and_then(unhex32)).collect::<Option<Vec<_>>>())
    else {
        return false;
    };
    let Some(root) = entry["reachRoot"].as_str().and_then(unhex32) else { return false };
    root_from_path(index, size, reach_leaf(d), &path) == Some(root)
}

/// Checks a `logInclusion`. Returns `(index, size)`.
///
/// # Errors
/// Why the proof does not hold.
pub fn check_inclusion(root: &RootPins, inc: &Value) -> Result<(u64, u64), String> {
    judge_inclusion(root, inc).map(|i| (i.index, i.size)).map_err(|r| r.2)
}

// ---------------------------------------------------------------- pins and facts

/// The root of authority a system pinned (7.4 rule 16).
#[derive(Clone, Debug, Default, Serialize, Deserialize)]
pub struct RootPins {
    /// `key`.
    pub key: String,
    /// `witnesses`.
    pub witnesses: Vec<String>,
    /// The fewest witness signatures on a head: at least 2, and more than
    /// half of the witnesses plus the dishonest ones tolerated, so that two
    /// heads a split view shows always share an honest witness (7.4 rule 16).
    pub min_witnesses: usize,
    /// The newest witnessed head time counted in the message being judged
    /// (never saved): it raises the time floor once the message is accepted.
    #[serde(skip)]
    pub newest_head: Cell<u64>,
    /// `witnessCertificates`: the root's certificates for `witness` the
    /// system holds for its pinned witness keys (rule 16). A witness
    /// signature counts only from a key certified here.
    #[serde(default)]
    pub witness_certs: Vec<Value>,
    /// Revoked certificate serials, from the judge's saved state (never
    /// saved with the pins).
    #[serde(skip)]
    pub revoked: Vec<String>,
    /// One key, one job (rule 16): the job of each key the judge has
    /// accepted a certificate for (from its saved state), and the
    /// certificates checked in the message being judged. Never saved here.
    #[serde(skip)]
    pub jobs: RefCell<KeyJobs>,
    /// `d`: the system's salted ID hash, as in its own `member` entry
    /// (rule 9.9). With it, a wide cut lasts only with its `reach`.
    #[serde(default)]
    pub d: Option<[u8; 32]>,
}

/// One key, one job (rule 16): the job of each key the judge holds, and the
/// (key, job) of each certificate checked in the message being judged.
pub type KeyJobs = (BTreeMap<String, String>, Vec<(String, String)>);

impl RootPins {
    /// True if `key` holds a certificate for `witness` among
    /// `witness_certs`: signed by this root (typed `certificate`), exactly
    /// `for: ["witness"]`, at most a year long, its window holding `at`
    /// (ms), and not revoked. It needs no log proof: heads are what the
    /// log's proofs stand on.
    pub fn witness_certified(&self, key: &str, at: u64) -> bool {
        self.witness_certs.iter().any(|w| {
            let c = &w["certificate"];
            if !members(w, &["certificate", "signature"], &["log"])
                || !members(c, &["serial", "key", "for", "scopes", "notBefore", "notAfter", "root"], &["holder"])
                || !c["serial"].as_str().is_some_and(is_uuid)
                || !key_ok(&c["key"])
                || !key_ok(&c["root"])
                || !sig_ok(&w["signature"])
            {
                return false;
            }
            let (Some(nb), Some(na)) = (time_of(&c["notBefore"]), time_of(&c["notAfter"])) else { return false };
            same_key(c["key"].as_str().unwrap_or(""), key)
                && c["for"] == json!(["witness"])
                && same_key(c["root"].as_str().unwrap_or(""), &self.key)
                && !self.revoked.iter().any(|r| c["serial"].as_str() == Some(r.as_str()))
                && na >= nb
                && na - nb <= WITNESS_CERT_MAX_MS
                && (nb..=na).contains(&at)
                && verify_typed(&self.key, "certificate", c, w["signature"].as_str().unwrap_or(""))
        })
    }
}

impl RootPins {
    /// True if `w` (`{certificate, signature, log}`, from a renewal reply's
    /// `witnessCertificates`) is a certificate this system takes for one of
    /// its pinned witness keys (7.4 rule 16): signed by this root, exactly
    /// `for: ["witness"]`, at most a year long, not revoked, in the
    /// witnessed log as `{kind:
    /// "certificate", at, certificate, signature}`, and ending later than
    /// every certificate held for that key. The heads that prove it count
    /// with the certificates held, so a certificate is renewed while the
    /// one before still holds.
    pub fn newer_witness_certificate(&self, w: &Value) -> bool {
        let c = &w["certificate"];
        let key = c["key"].as_str().unwrap_or("");
        let (Some(nb), Some(na)) = (time_of(&c["notBefore"]), time_of(&c["notAfter"])) else { return false };
        if !members(w, &["certificate", "signature", "log"], &[]) || !self.witnesses.iter().any(|k| same_key(k, key)) {
            return false;
        }
        let held = self
            .witness_certs
            .iter()
            .filter(|h| same_key(h["certificate"]["key"].as_str().unwrap_or(""), key))
            .filter_map(|h| time_of(&h["certificate"]["notAfter"]))
            .max();
        if held.is_some_and(|h| na <= h) {
            return false;
        }
        // The certificate's own checks, as for a head signature.
        let alone = RootPins { witness_certs: alloc::vec![w.clone()], revoked: self.revoked.clone(), ..self.clone() };
        if !alone.witness_certified(key, nb) {
            return false;
        }
        let Ok(_) = judge_inclusion(self, &w["log"]) else { return false };
        let e = &w["log"]["entry"];
        e["kind"] == "certificate" && e["certificate"] == *c && e["signature"] == w["signature"]
    }

    /// Takes the newer witness certificates of `certs` (see
    /// [`RootPins::newer_witness_certificate`]), one by one, into
    /// `witness_certs`, so later ones count with earlier ones. Returns the
    /// ones it took, each `{certificate, signature}`.
    pub fn take_witness_certificates(&mut self, certs: &Value) -> Vec<Value> {
        let mut taken = Vec::new();
        for w in certs.as_array().into_iter().flatten() {
            if self.newer_witness_certificate(w) {
                let kept = json!({"certificate": w["certificate"], "signature": w["signature"]});
                self.witness_certs.push(kept.clone());
                taken.push(kept);
            }
        }
        taken
    }

    /// The quorum for `n` witnesses of which up to `f` may be dishonest.
    pub fn quorum(n: usize, f: usize, min: usize) -> usize {
        ((n + f) / 2 + 1).max(min).max(2)
    }
}

/// A cut authority the system pinned, and where it may cut.
#[derive(Clone, Debug, Default, Serialize, Deserialize)]
pub struct Authority {
    /// `key`.
    pub key: String,
    /// `scopes`: `None` when the pin names none (this system only); an
    /// empty list is no scope at all.
    pub scopes: Option<Vec<String>>,
    /// `owner` for the owner's own cut key.
    pub role: String,
}

/// Everything a judge trusts. In the Core it comes from the Card; in a Warden
/// it is written at provisioning, and the host can never change it.
#[derive(Clone, Debug, Default, Serialize, Deserialize)]
pub struct Pins {
    /// The Command Center's keys, one per job.
    pub lease: String,
    /// `cut`.
    pub cut: String,
    /// `lift`.
    pub lift: String,
    /// `answer`.
    pub answer: String,
    /// `authorities`.
    pub authorities: Vec<Authority>,
    /// `root`.
    pub root: Option<RootPins>,
    /// `restore_needs_owner`.
    pub restore_needs_owner: bool,
    /// The system has a physical capability (or is a machine with a
    /// Warden): an owner's cut is then lifted with the owner present, never
    /// by the owner key's signature alone (rule 13).
    #[serde(default)]
    pub physical: bool,
    /// Lower numbers for the per-system cap (rule 11.1) from the Part 8
    /// profiles the system claims (`brain.deviceCap`): day, month, year.
    /// `None`: the standard's 4, 10 and 40. Never above them.
    #[serde(default)]
    pub device_cap: Option<[usize; 3]>,
    /// `card.brain.secondOwner`: whether a second owner credential is
    /// enrolled. `Some(false)`: the owner alone lifts their own safety cut,
    /// after 24 hours (rule 13.2); `None`: not stated, two parties always.
    #[serde(default)]
    pub second_owner: Option<bool>,
}

impl Pins {
    /// Reads the pins of `card.brain`: `commandCenter.keys`, `cutAuthorities`
    /// and `root`. `restore_needs_owner` is the system's setting.
    pub fn from_brain(brain: &Value, restore_needs_owner: bool) -> Pins {
        let k = |p: &str| {
            brain.pointer(&format!("/commandCenter/keys/{p}")).and_then(Value::as_str).unwrap_or("").to_string()
        };
        let strings = |v: &Value| -> Vec<String> {
            v.as_array()
                .map(|a| a.iter().filter_map(|x| x.as_str().map(ToString::to_string)).collect())
                .unwrap_or_default()
        };
        let authorities = brain["cutAuthorities"]
            .as_array()
            .into_iter()
            .flatten()
            .filter_map(|a| {
                let key = a["key"].as_str()?.to_string();
                let role = if a["by"] == "owner" { "owner" } else { "authority" }.to_string();
                Some(Authority { key, scopes: a.get("scopes").filter(|v| !v.is_null()).map(strings), role })
            })
            .collect();
        let root = brain["root"]["key"].as_str().map(|key| RootPins {
            key: key.to_string(),
            witnesses: strings(&brain["root"]["witnesses"]),
            min_witnesses: RootPins::quorum(
                strings(&brain["root"]["witnesses"]).len(),
                brain["root"]["maxDishonest"].as_u64().map_or(1, |n| usize::try_from(n).unwrap_or(1)),
                brain["root"]["minWitnesses"].as_u64().map_or(2, |n| usize::try_from(n).unwrap_or(2)),
            ),
            newest_head: Cell::new(0),
            witness_certs: brain["root"]["witnessCertificates"].as_array().cloned().unwrap_or_default(),
            revoked: Vec::new(),
            jobs: RefCell::default(),
            d: brain["root"]["d"].as_str().and_then(unhex32),
        });
        Pins {
            lease: k("lease"),
            cut: k("cut"),
            lift: k("lift"),
            answer: k("answer"),
            authorities,
            root,
            restore_needs_owner,
            physical: false,
            device_cap: None,
            second_owner: brain["secondOwner"].as_bool(),
        }
    }

    pub(crate) fn owner_keys(&self) -> impl Iterator<Item = &str> {
        self.authorities.iter().filter(|a| a.role == "owner").map(|a| a.key.as_str())
    }

    /// True if `key` is pinned as a cut authority, the owner's cut key or the root.
    fn pinned(&self, key: &str) -> bool {
        self.authorities.iter().any(|a| same_key(&a.key, key))
            || self.root.as_ref().is_some_and(|r| same_key(&r.key, key))
    }

    /// The newest witnessed head counted since [`Pins::forget_heads`].
    pub fn newest_head(&self) -> u64 {
        self.root.as_ref().map_or(0, |r| r.newest_head.get())
    }

    /// Starts judging a new message: no head counted yet, no certificate
    /// checked yet.
    pub fn forget_heads(&self) {
        if let Some(r) = &self.root {
            r.newest_head.set(0);
            r.jobs.borrow_mut().1.clear();
        }
    }

    /// Starts judging a new message with the jobs the judge holds for keys
    /// (rule 16, one key, one job).
    pub fn begin(&self, jobs: &BTreeMap<String, String>) {
        self.forget_heads();
        if let Some(r) = &self.root {
            r.jobs.borrow_mut().0.clone_from(jobs);
        }
    }

    /// The (key, job) of every certificate accepted in the message judged.
    pub fn jobs_seen(&self) -> Vec<(String, String)> {
        self.root.as_ref().map(|r| r.jobs.borrow().1.clone()).unwrap_or_default()
    }
}

/// What a system is, for matching scopes (7.4 rule 9.2). It comes from the
/// system's configuration alone, never from a lease or a message: a fact
/// the configuration does not state is empty and matches no scope.
#[derive(Clone, Debug, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct Facts {
    /// `card.system.id`.
    pub id: String,
    /// `card.brain.owner`.
    pub owner: String,
    /// The values of `card.labels`: the fleets.
    pub labels: Vec<String>,
    /// `card.profiles`.
    pub profiles: Vec<String>,
    /// `card.system.maker`.
    pub maker: String,
    /// `card.brain.models`: `(id, version)`, version empty for every version.
    pub models: Vec<(String, String)>,
    /// `card.brain.uses`.
    pub uses: Vec<String>,
}

impl Facts {
    /// The facts of a Card (7.4 rule 9.2).
    pub fn from_card(card: &Value) -> Facts {
        let strings = |v: &Value| -> Vec<String> {
            v.as_array()
                .map(|a| a.iter().filter_map(|x| x.as_str().map(ToString::to_string)).collect())
                .unwrap_or_default()
        };
        let text = |p: &str| card.pointer(p).and_then(Value::as_str).unwrap_or("").to_string();
        let labels = card["labels"]
            .as_object()
            .map(|m| m.values().filter_map(|v| v.as_str().map(ToString::to_string)).collect())
            .unwrap_or_default();
        let models = card
            .pointer("/brain/models")
            .and_then(Value::as_array)
            .into_iter()
            .flatten()
            .filter_map(|m| {
                Some((
                    m["id"].as_str().filter(|s| !s.is_empty())?.to_string(),
                    m["version"].as_str().unwrap_or("").to_string(),
                ))
            })
            .collect();
        Facts {
            id: text("/system/id"),
            owner: text("/brain/owner"),
            labels,
            profiles: strings(&card["profiles"]),
            maker: text("/system/maker"),
            models,
            uses: card.pointer("/brain/uses").map(strings).unwrap_or_default(),
        }
    }

    /// True if a model `(id, version)` lies within the configured models: a
    /// configured model with that ID, and that version or none.
    pub fn model_allowed(&self, id: &str, version: &str) -> bool {
        self.models.iter().any(|(i, v)| i == id && (v.is_empty() || v == version))
    }
}

/// True if `scope` is in the one grammar of the switch.
pub fn scope_valid(scope: &str) -> bool {
    if scope == "all" {
        return true;
    }
    let Some((kind, name)) = scope.split_once(':') else { return false };
    let ok = |s: &str, max: usize, extra: &str| {
        !s.is_empty() && s.len() <= max && s.chars().all(|c| c.is_ascii_alphanumeric() || extra.contains(c))
    };
    match kind {
        "device" => ok(name, 128, "._:-"),
        "owner" => ok(name, 128, "._@-"),
        "fleet" | "maker" => ok(name, 64, "._-"),
        "profile" => {
            name.len() >= 2
                && name.len() <= 41
                && name.starts_with(|c: char| c.is_ascii_lowercase())
                && name.chars().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == '-')
        }
        "use" => crate::brain::USES.contains(&name),
        "model" => match name.split_once('@') {
            Some((id, v)) => ok(id, 128, "._/-") && ok(v, 64, "._-"),
            None => ok(name, 128, "._/-"),
        },
        _ => false,
    }
}

/// True if a system with these facts falls inside `scope`. A fact the
/// configuration does not state matches nothing.
pub fn scope_matches(scope: &str, f: &Facts) -> bool {
    let Some((kind, name)) = scope.split_once(':') else { return scope == "all" };
    match kind {
        "device" => name == f.id,
        "owner" => !f.owner.is_empty() && name == f.owner,
        "fleet" => f.labels.iter().any(|l| l == name),
        "profile" => f.profiles.iter().any(|p| p == name),
        "maker" => !f.maker.is_empty() && name == f.maker,
        "use" => f.uses.iter().any(|u| u == name),
        "model" => match name.split_once('@') {
            Some((id, ver)) => f.models.iter().any(|(i, v)| i == id && (v.is_empty() || v == ver)),
            None => f.models.iter().any(|(i, _)| i == name),
        },
        _ => false,
    }
}

/// True if `inner` lies within `outer`: equal, under `all`, or
/// `model:<id>@<version>` under `model:<id>`.
pub fn scope_within(inner: &str, outer: &str) -> bool {
    outer == "all"
        || inner == outer
        || (outer.starts_with("model:") && !outer.contains('@') && inner.starts_with(&format!("{outer}@")))
}

/// True if a signer allowed `scopes` may cut `scope`.
pub fn signer_covers(scopes: &[String], scope: &str) -> bool {
    scopes.iter().any(|s| scope_within(scope, s))
}

/// Broad: a scope that may cover more than one owner's devices, that is every
/// scope but `device:` and `owner:`. Wide = broad and a root.
pub fn broad(scope: &str) -> bool {
    !(scope.starts_with("device:") || scope.starts_with("owner:"))
}

/// A lower-case UUID.
pub fn is_uuid(s: &str) -> bool {
    let b = s.as_bytes();
    b.len() == 36
        && b.iter().enumerate().all(|(i, c)| {
            if matches!(i, 8 | 13 | 18 | 23) {
                *c == b'-'
            } else {
                c.is_ascii_digit() || (b'a'..=b'f').contains(c)
            }
        })
}

/// True if every number in `v` is an integer below 2^53 in size, and none
/// is `-0`: signed objects carry no fractions.
pub fn numbers_ok(v: &Value) -> bool {
    match v {
        Value::Number(n) => {
            n.as_i64().is_some_and(|i| i.unsigned_abs() < (1u64 << 53)) || n.as_u64().is_some_and(|u| u < (1u64 << 53))
        }
        Value::Array(a) => a.iter().all(numbers_ok),
        Value::Object(m) => m.values().all(numbers_ok),
        _ => true,
    }
}

/// Parses JSON strictly: no key twice in an object, and,
/// unless `floats`, numbers only as integers below 2^53 in size, without
/// fraction, exponent or `-0`. `None` if the text is refused.
pub fn strict_json(text: &str, floats: bool) -> Option<Value> {
    if duplicate_keys(text) {
        return None;
    }
    if !floats {
        // Scan the number tokens outside strings.
        let b = text.as_bytes();
        let mut i = 0;
        while i < b.len() {
            match b[i] {
                b'"' => {
                    i += 1;
                    while i < b.len() && b[i] != b'"' {
                        if b[i] == b'\\' {
                            i += 1;
                        }
                        i += 1;
                    }
                }
                b'-' | b'0'..=b'9' => {
                    let start = i;
                    while i < b.len() && matches!(b[i], b'-' | b'+' | b'.' | b'e' | b'E' | b'0'..=b'9') {
                        i += 1;
                    }
                    let tok = &text[start..i];
                    if tok.contains(['.', 'e', 'E']) || tok == "-0" {
                        return None;
                    }
                    continue;
                }
                _ => {}
            }
            i += 1;
        }
    }
    let v: Value = serde_json::from_str(text).ok()?;
    (floats || numbers_ok(&v)).then_some(v)
}

/// True if the JSON text has an object with the same key twice, at any
/// depth (refused; a parser that keeps the last one would
/// judge another object than the signer signed). The text is assumed to be
/// JSON; anything that is not well-formed is reported as a duplicate.
pub fn duplicate_keys(text: &str) -> bool {
    let b = text.as_bytes();
    let mut stack: Vec<Option<Vec<String>>> = Vec::new();
    let mut i = 0;
    // After a string inside an object, is it a key? Track "expect key".
    let mut expect_key: Vec<bool> = Vec::new();
    while i < b.len() {
        match b[i] {
            b'{' => {
                stack.push(Some(Vec::new()));
                expect_key.push(true);
            }
            b'[' => {
                stack.push(None);
                expect_key.push(false);
            }
            b'}' | b']' => {
                stack.pop();
                expect_key.pop();
            }
            b',' => {
                if let Some(e) = expect_key.last_mut() {
                    *e = matches!(stack.last(), Some(Some(_)));
                }
            }
            b':' => {
                if let Some(e) = expect_key.last_mut() {
                    *e = false;
                }
            }
            b'"' => {
                let start = i + 1;
                i += 1;
                let mut s = String::new();
                while i < b.len() && b[i] != b'"' {
                    if b[i] == b'\\' {
                        i += 1;
                    }
                    i += 1;
                }
                if i >= b.len() {
                    return true;
                }
                // Compare keys by their decoded text.
                let raw = &text[start - 1..=i];
                match serde_json::from_str::<String>(raw) {
                    Ok(k) => s.push_str(&k),
                    Err(_) => return true,
                }
                if expect_key.last() == Some(&true) {
                    if let Some(Some(keys)) = stack.last_mut() {
                        if keys.contains(&s) {
                            return true;
                        }
                        keys.push(s);
                    }
                }
            }
            _ => {}
        }
        i += 1;
    }
    false
}

// ---------------------------------------------------------------- certificates

/// A certificate the receiver accepted: the key, its scopes and its window.
#[derive(Clone, Debug)]
pub struct Certified {
    /// The certified key.
    pub key: String,
    /// Its scopes.
    pub scopes: Vec<String>,
    /// `notBefore`, ms.
    pub not_before: u64,
    /// `notAfter`, ms.
    pub not_after: u64,
}

const CERT_FOR: [&str; 8] = ["lease", "cut", "wide-cut", "lift", "answer", "decision", "witness", "release"];
/// The purposes of a cut key's certificate (rule 16): `cut` names only
/// `device:` and `owner:` scopes; a broad scope needs `wide-cut`.
pub const CUT_PURPOSES: [&str; 2] = ["cut", "wide-cut"];

/// Checks a signer certificate `{certificate, signature, log}` against the
/// root (7.4 rule 16): signed by the root (type `certificate`), for exactly
/// `purpose`, at most 24 hours (a year for witnesses), not revoked, in the
/// witnessed log as `{kind: "certificate", at, certificate, signature}`, with
/// a window that holds `at` (the signed time of what it covers), and a scope
/// the system's facts fall inside. A certificate for `lease`, `lift` or
/// `answer` is also refused once `trusted` (the receiver's trusted time, ms;
/// 0 for none) is past its `notAfter`; one for `cut`, whose window is judged
/// on the cut's own `at`, once its `notAfter` is the replay window or more
/// before `trusted`.
///
/// # Errors
/// `400` for a malformed certificate, `403` for one that does not do.
pub fn certify(
    root: &RootPins,
    cert: &Value,
    purpose: &str,
    at: u64,
    trusted: u64,
    revoked: &[String],
    facts: &Facts,
) -> Result<Certified, Refusal> {
    certify_for(root, cert, &[purpose], at, trusted, revoked, facts)
}

/// [`certify`] for a certificate whose one purpose is any of `purposes`
/// (a cut key's: `cut` or `wide-cut`). A certificate for `cut` that names a
/// broad scope is refused. One key, one job (rule 16): a key the judge holds,
/// or has seen in this message, certified for another job, or a key it holds
/// a witness certificate for, is refused.
///
/// # Errors
/// As [`certify`].
pub fn certify_for(
    root: &RootPins,
    cert: &Value,
    purposes_ok: &[&str],
    at: u64,
    trusted: u64,
    revoked: &[String],
    facts: &Facts,
) -> Result<Certified, Refusal> {
    certify_for_cc(root, cert, purposes_ok, "", at, trusted, revoked, facts)
}

/// [`certify_for`], knowing the Command Center's pinned cut key `cc_cut`
/// (empty for none): that key's certificate for `cut` has scope `all`, the
/// one exception to "a certificate for `cut` names only `device:` and
/// `owner:` scopes" (rule 16). Its broad cuts are still refused under a root
/// (rule 10.1), so the exception lets it cut any one system or owner it serves.
///
/// # Errors
/// As [`certify`].
#[allow(clippy::too_many_arguments)]
pub fn certify_for_cc(
    root: &RootPins,
    cert: &Value,
    purposes_ok: &[&str],
    cc_cut: &str,
    at: u64,
    trusted: u64,
    revoked: &[String],
    facts: &Facts,
) -> Result<Certified, Refusal> {
    let c = &cert["certificate"];
    let bad = |why: &str| Err(malformed(&format!("The certificate is malformed: {why}")));
    if !members(cert, &["certificate", "signature", "log"], &[])
        || !members(c, &["serial", "key", "for", "scopes", "notBefore", "notAfter", "root"], &["holder"])
    {
        return bad("members");
    }
    if !c["serial"].as_str().is_some_and(is_uuid)
        || !key_ok(&c["key"])
        || !key_ok(&c["root"])
        || !sig_ok(&cert["signature"])
    {
        return bad("serial, key, root or signature");
    }
    let strings = |v: &Value| -> Vec<String> {
        v.as_array().map(|a| a.iter().filter_map(|x| x.as_str().map(ToString::to_string)).collect()).unwrap_or_default()
    };
    if !c["for"]
        .as_array()
        .is_some_and(|f| !f.is_empty() && f.iter().all(|x| x.as_str().is_some_and(|x| CERT_FOR.contains(&x))))
    {
        return bad("for");
    }
    if !c["scopes"].as_array().is_some_and(|s| {
        (1..=32).contains(&s.len()) && s.iter().all(|x| x.as_str().is_some_and(|x| x.len() <= 200 && scope_valid(x)))
    }) {
        return bad("scopes");
    }
    if c.get("holder").is_some_and(|h| !h.as_str().is_some_and(|h| h.len() <= 200)) {
        return bad("holder");
    }
    let (Some(from), Some(to)) = (time_of(&c["notBefore"]), time_of(&c["notAfter"])) else {
        return bad("times");
    };
    let purposes = strings(&c["for"]);
    if purposes.len() != 1 {
        return Err(denied("The certificate has more than one purpose"));
    }
    if !same_key(c["root"].as_str().unwrap_or(""), &root.key) {
        return Err(denied("The certificate names another root"));
    }
    let longest = if purposes[0] == "witness" { WITNESS_CERT_MAX_MS } else { CERT_MAX_MS };
    if to < from || to - from > longest {
        return Err(denied("The certificate is valid for too long"));
    }
    if !verify_typed(&root.key, "certificate", c, cert["signature"].as_str().unwrap_or("")) {
        return Err(denied("The certificate is not signed by the pinned root"));
    }
    if !purposes_ok.contains(&purposes[0].as_str()) {
        return Err(denied(&format!("The certificate is not for {}", purposes_ok.join(" or "))));
    }
    let purpose = purposes[0].as_str();
    // A broad scope needs a certificate for wide-cut (rule 16), except on the
    // Command Center's pinned cut key, whose certificate for cut has scope all.
    let cc_key = !cc_cut.is_empty() && same_key(c["key"].as_str().unwrap_or(""), cc_cut);
    if purpose == "cut" && !cc_key && strings(&c["scopes"]).iter().any(|s| broad(s)) {
        return Err(denied("A certificate for cut names only device: and owner: scopes"));
    }
    if c["serial"].as_str().is_some_and(|s| revoked.iter().any(|r| r == s)) {
        return Err(denied("The certificate was revoked"));
    }
    judge_inclusion(root, &cert["log"])?;
    let e = &cert["log"]["entry"];
    if e["kind"] != "certificate" || e["certificate"] != *c || e["signature"] != cert["signature"] {
        return Err(denied("The certificate's log entry is not this certificate"));
    }
    if at < from || at > to {
        return Err(denied("The certificate's window does not hold the signed time"));
    }
    let is_cut = CUT_PURPOSES.contains(&purpose);
    if !is_cut && trusted != 0 && trusted > to {
        return Err(denied("The certificate ended on this system's trusted time"));
    }
    // A cut may be re-sent to a system that missed it, but not with a
    // certificate that ended a replay window ago: its revocation may be gone.
    if is_cut && trusted != 0 {
        let until = c["notAfter"].as_str().and_then(crate::time::parse_rfc3339_ns).unwrap_or(0);
        if i128::from(trusted) * 1_000_000 - until >= i128::from(REPLAY_WINDOW_MS) * 1_000_000 {
            return Err(denied(
                "The certificate for cut ended a replay window (30 days) or more before this system's trusted time",
            ));
        }
    }
    let scopes = strings(&c["scopes"]);
    if !scopes.iter().any(|s| scope_matches(s, facts)) {
        return Err(denied("The certificate's scopes do not cover this system"));
    }
    let key = canonical_key(c["key"].as_str().unwrap_or(""));
    one_key_one_job(root, &key, purpose)?;
    Ok(Certified { key, scopes, not_before: from, not_after: to })
}

/// Rule 16, one key, one job: `key` (canonical) is refused for `job` while
/// the judge holds it for another job, has seen it in this message
/// certified for another, or holds a witness certificate for it (unless the
/// job is `witness`). Otherwise the pair is noted for this message.
fn one_key_one_job(root: &RootPins, key: &str, job: &str) -> Result<(), Refusal> {
    let mut jobs = root.jobs.borrow_mut();
    let mut seen: Vec<&str> = jobs.1.iter().filter(|(k, _)| k == key).map(|(_, j)| j.as_str()).collect();
    if let Some(j) = jobs.0.get(key) {
        seen.push(j.as_str());
    }
    if job != "witness"
        && root.witness_certs.iter().any(|w| same_key(w["certificate"]["key"].as_str().unwrap_or(""), key))
    {
        seen.push("witness");
    }
    if seen.iter().any(|j| *j != job) {
        return Err(denied("This key is certified for another job (one key, one job)"));
    }
    jobs.1.push((key.to_string(), job.to_string()));
    Ok(())
}

// ---------------------------------------------------------------- key rotation

/// The jobs whose pinned key a rotation statement may replace.
pub const ROTATION_JOBS: [&str; 5] = ["lease", "cut", "lift", "answer", "decision"];
/// How long the old key of a rotated job still counts when the statement
/// names no `overlapSec`, in seconds.
pub const ROTATION_OVERLAP_DEFAULT_SEC: u64 = 600;
/// The longest overlap a rotation statement may ask for, in seconds.
pub const ROTATION_OVERLAP_MAX_SEC: u64 = 3600;

/// A rotation statement the receiver accepted.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Rotated {
    /// The job: `lease`, `cut`, `lift`, `answer` or `decision`.
    pub purpose: String,
    /// The key it replaces (the one pinned for that job).
    pub old: String,
    /// The new key.
    pub new: String,
    /// The statement's `at`, ms.
    pub at: u64,
    /// How long the old key still counts, in ms, on the receiver's
    /// monotonic clock: never for `lift` and `decision` (fewer ways back).
    pub overlap_ms: u64,
}

/// Checks a rotation statement `{rotation: {type: "rotation", purpose, old,
/// new, at, overlapSec?}, signature, certificate?}` (API Standard 7.4 rule
/// 17; HEART Warden 1.0, Section 3 rule 9): signed (type `rotation`) by
/// `pinned`, the key pinned for its `purpose` now, and, under a `root`,
/// with a logged signer certificate for that purpose naming the new key.
/// The owner's approval is checked by the caller. Every refusal is an
/// error, never a forgery: a statement cannot tamper a Warden.
///
/// # Errors
/// `400` for a malformed statement, `403` for one that does not do.
pub fn check_rotation(
    w: &Value,
    pinned: &str,
    root: Option<&RootPins>,
    trusted: u64,
    revoked: &[String],
    facts: &Facts,
) -> Result<Rotated, Refusal> {
    let r = &w["rotation"];
    if !members(w, &["rotation", "signature"], &["certificate"])
        || !members(r, &["type", "purpose", "old", "new", "at"], &["overlapSec"])
    {
        return Err(malformed("The rotation statement has unknown or missing members"));
    }
    let purpose = r["purpose"].as_str().unwrap_or("");
    if r["type"] != "rotation"
        || !ROTATION_JOBS.contains(&purpose)
        || !key_ok(&r["old"])
        || !key_ok(&r["new"])
        || !sig_ok(&w["signature"])
        || !numbers_ok(r)
    {
        return Err(malformed("The rotation statement names its type, purpose, old and new keys, and its signature"));
    }
    let Some(at) = time_of(&r["at"]) else {
        return Err(malformed("The rotation statement has no valid time"));
    };
    let overlap = match r.get("overlapSec") {
        None => ROTATION_OVERLAP_DEFAULT_SEC,
        Some(v) => match v.as_u64().filter(|s| *s <= ROTATION_OVERLAP_MAX_SEC) {
            Some(s) => s,
            None => return Err(malformed("overlapSec is a whole number of seconds, at most 3600")),
        },
    };
    let (old, new) = (r["old"].as_str().unwrap_or(""), r["new"].as_str().unwrap_or(""));
    if same_key(old, new) {
        return Err(denied("The rotation statement replaces a key with itself"));
    }
    if pinned.is_empty() || !same_key(old, pinned) {
        return Err(denied(&format!("The rotation statement's old key is not the one pinned for {purpose}")));
    }
    if !verify_typed(old, "rotation", r, w["signature"].as_str().unwrap_or("")) {
        return Err(denied("The rotation statement is not signed by the old key"));
    }
    if let Some(root) = root {
        let Some(cert) = w.get("certificate") else {
            return Err(denied("Under a root, a rotation carries the new key's certificate"));
        };
        // The new cut key is the Command Center's: its certificate for cut may name all (rule 16).
        let c = certify_for_cc(
            root,
            cert,
            &[purpose],
            if purpose == "cut" { new } else { "" },
            at,
            trusted,
            revoked,
            facts,
        )?;
        if !same_key(&c.key, new) {
            return Err(denied("The certificate is not for the rotation's new key"));
        }
    }
    let overlap_ms = if matches!(purpose, "lift" | "decision") { 0 } else { overlap * 1000 };
    Ok(Rotated { purpose: purpose.to_string(), old: canonical_key(old), new: canonical_key(new), at, overlap_ms })
}

/// Judges a whole rotation (API Standard 7.4 rule 17): `body` is the
/// approved `{url, keys, rotations}`, `pinned` the keys pinned now (`{lease,
/// cut, lift, answer, decision?}`), `pinned_url` the pinned Command Center's
/// URL, `last_at` the newest statement accepted before (ms, 0 if none),
/// `owner_present` the owner's approval in person. Every pinned key that
/// changes has exactly one statement (see [`check_rotation`]) naming the new
/// key of `body.keys`, later than `last_at`; a statement for a key that does
/// not change, two for one key, another URL, or a missing statement is
/// refused. Every refusal is an error, never a forgery.
///
/// # Errors
/// `400` for a malformed body or statement, `403` for one that does not do.
#[allow(clippy::too_many_arguments)]
pub fn judge_rotation(
    pinned: &Value,
    pinned_url: &str,
    body: &Value,
    last_at: u64,
    owner_present: bool,
    root: Option<&RootPins>,
    trusted: u64,
    revoked: &[String],
    facts: &Facts,
) -> Result<Vec<Rotated>, Refusal> {
    if !members(body, &["url", "keys", "rotations"], &[]) || !body["url"].as_str().is_some_and(|u| u.len() <= 2000) {
        return Err(malformed("A rotation is {url, keys, rotations}"));
    }
    let keys = &body["keys"];
    if !members(keys, &["lease", "cut", "lift", "answer"], &["decision"])
        || !keys.as_object().is_some_and(|m| m.values().all(key_ok))
    {
        return Err(malformed(
            "body.keys names the lease, cut, lift and answer keys (and the decision key), each in its form",
        ));
    }
    if ROTATION_JOBS.iter().any(|p| pinned[*p].as_str().is_some_and(|k| !k.is_empty()) && keys.get(*p).is_none()) {
        return Err(malformed("body.keys: the full set of keys after the rotation names every pinned key"));
    }
    let statements = body["rotations"].as_array().map_or(&[][..], Vec::as_slice);
    if statements.is_empty() || statements.len() > ROTATION_JOBS.len() {
        return Err(malformed("body.rotations holds one statement per key that changes"));
    }
    for st in statements {
        rotation_shape(st)?;
    }
    if !owner_present {
        return Err(refuse(403, "presence-required", "The owner approves a rotation in person"));
    }
    if body["url"].as_str() != Some(pinned_url) {
        return Err(denied("A rotation keeps the pinned Command Center's url; a move carries no rotations"));
    }
    let pin = |p: &str| pinned[p].as_str().unwrap_or("").to_string();
    let changed: Vec<&str> = ROTATION_JOBS
        .iter()
        .copied()
        .filter(|p| keys.get(*p).is_some_and(|k| pin(p).is_empty() || !same_key(k.as_str().unwrap_or(""), &pin(p))))
        .collect();
    let mut out: Vec<Rotated> = Vec::new();
    for st in statements {
        let p = st["rotation"]["purpose"].as_str().unwrap_or("");
        if out.iter().any(|o| o.purpose == p) {
            return Err(denied("Two statements for one key"));
        }
        if !changed.contains(&p) {
            return Err(denied("A statement for a key that does not change"));
        }
        if !same_key(st["rotation"]["new"].as_str().unwrap_or(""), keys[p].as_str().unwrap_or("")) {
            return Err(denied("The statement's new key is not the one the owner approved"));
        }
        let r = check_rotation(st, &pin(p), root, trusted, revoked, facts)?;
        if last_at != 0 && r.at <= last_at {
            return Err(denied("The rotation statement is not later than the last one accepted"));
        }
        if root.is_some() {
            let c = certificate_window(&st["certificate"]);
            if c.is_some_and(|(_, to)| trusted != 0 && trusted > to) {
                return Err(denied("The certificate ended on this system's trusted time"));
            }
        }
        out.push(r);
    }
    if let Some(p) = changed.iter().find(|p| !out.iter().any(|o| o.purpose == **p)) {
        return Err(denied(&format!("The {p} key changes without a statement signed by its old key")));
    }
    Ok(out)
}

/// The shape of a rotation statement (400 when malformed).
fn rotation_shape(w: &Value) -> Result<(), Refusal> {
    let r = &w["rotation"];
    if !members(w, &["rotation", "signature"], &["certificate"])
        || !members(r, &["type", "purpose", "old", "new", "at"], &["overlapSec"])
    {
        return Err(malformed("The rotation statement has unknown or missing members"));
    }
    let purpose = r["purpose"].as_str().unwrap_or("");
    if r["type"] != "rotation"
        || !ROTATION_JOBS.contains(&purpose)
        || !key_ok(&r["old"])
        || !key_ok(&r["new"])
        || !sig_ok(&w["signature"])
        || !numbers_ok(r)
    {
        return Err(malformed("The rotation statement names its type, purpose, old and new keys, and its signature"));
    }
    if time_of(&r["at"]).is_none() {
        return Err(malformed("The rotation statement has no valid time"));
    }
    if r.get("overlapSec").is_some_and(|v| v.as_u64().is_none_or(|s| s > ROTATION_OVERLAP_MAX_SEC)) {
        return Err(malformed("overlapSec is a whole number of seconds, at most 3600"));
    }
    Ok(())
}

// ---------------------------------------------------------------- the cut set

/// One cut in force.
#[derive(Clone, Debug, Default, Serialize, Deserialize, PartialEq, Eq)]
#[serde(default)]
pub struct CutEntry {
    /// `id`.
    pub id: String,
    /// `owner`, `command-center`, `authority` or `system`.
    pub role: String,
    /// The key that signed it (empty for the system's own cuts).
    pub key: String,
    /// `scope`.
    pub scope: String,
    /// `brain-off`, `revoke-model` or `revoke-use`.
    pub kind: String,
    /// `model`.
    pub model: Option<(String, String)>,
    /// `use_`.
    pub use_: Option<String>,
    /// `soft`, `controlled` or `hard`.
    pub category: String,
    /// `broad`: its scope may cover more than one owner.
    pub broad: bool,
    /// `wide`: broad, with a root pinned.
    pub wide: bool,
    /// `trip`: a Command Center tripwire.
    pub trip: bool,
    /// For a provisional (unlogged) wide cut: what is left of its 24 hours.
    pub provisional_left_ms: Option<u64>,
    /// A logged wide cut held provisional because its signer was over its
    /// limits: its log does not upgrade it, and once it lapses it never
    /// applies again.
    pub limit_provisional: bool,
    /// Its place in the public log, for a logged wide cut.
    pub log_index: Option<u64>,
    /// Confirmations of the cut seen: its veto epoch.
    pub epoch: u64,
    /// The distinct keys that confirmed it (one makes it confirmed).
    pub confirmers: Vec<String>,
    /// Time since the cut was heard, on the monotonic clock (saved; a restart
    /// keeps it, so a wait never starts again from zero, nor shortens).
    pub age_ms: u64,
    /// Why, for the reader; for the system's own cuts, its reason
    /// (`self-cut`, `offline-ended`, `moving`, `state-rollback`, `memory-full`).
    pub why: String,
    /// The signer's `at`, for the reader.
    pub at: u64,
    /// After a move to another Command Center (7.4 rule 18): the lift key of
    /// the Command Center this cut was recorded under. Its lift stays bound
    /// to that key; empty: the pinned lift key.
    pub lift_key: String,
    /// The cut's `mark` (rule 9.7), as it came; empty when it had none. A
    /// drill's mark is the SHA-256 of its secret salt.
    pub mark: String,
    /// A safety cut (rule 13.2): the owner cut on a suspected tamper, fault
    /// or danger (`safety: true`). Its Lift needs two parties.
    pub safety: bool,
}

/// A record of the device ring (7.4 rule 11.1), or of the one unlogged
/// slot (rule 11): the signer key and cut ID, and its age on the saved
/// monotonic clock.
#[derive(Clone, Debug, Default, Serialize, Deserialize, PartialEq, Eq)]
#[serde(default)]
pub struct RingItem {
    /// The signer's key.
    pub key: String,
    /// The cut's ID.
    pub id: String,
    /// Monotonic time since it was applied.
    pub age_ms: u64,
}

/// A complete Lift in its cooling-off (7.4 rule 13.1).
#[derive(Clone, Debug, Default, Serialize, Deserialize, PartialEq, Eq)]
#[serde(default)]
pub struct HeldLift {
    /// The Lift's ID (used once it is held).
    pub lift: String,
    /// The cut it lifts.
    pub cut: String,
    /// The cut's signer key (empty for the system's own).
    pub key: String,
    /// The cut's veto epoch when the Lift was held: a confirmation in the
    /// hour voids it.
    pub epoch: u64,
    /// Monotonic time held (saved: a restart keeps it).
    pub age_ms: u64,
    /// Its hold when not the hour of rule 13.1 (0): a one-person safety
    /// Lift's 24 hours (rule 13.2).
    pub wait_ms: u64,
    /// A drill's salt Lift (rule 9.7): its result is shown once it acts.
    pub drill: bool,
}

impl HeldLift {
    /// Its hold: the cooling-off, or its own `wait_ms`.
    pub fn wait(&self) -> u64 {
        if self.wait_ms == 0 {
            COOLING_MS
        } else {
            self.wait_ms
        }
    }

    /// The whole seconds left of its hold, rounded up.
    pub fn cooling_sec(&self) -> u64 {
        self.wait().saturating_sub(self.age_ms).div_ceil(1000)
    }
}

/// The bucket of a system for a broad cut (7.4 rule 9.8): the SHA-256 of
/// `"HEART-v1/bucket"`, a zero byte, the signer's 32-byte key, the cut's ID
/// in UTF-8, a zero byte and the system's ID in UTF-8; its first four bytes,
/// big-endian, modulo 10,000.
pub fn bucket(key: &[u8], id: &str, system: &str) -> u32 {
    let mut h = Sha256::new();
    h.update(b"HEART-v1/bucket\0");
    h.update(key);
    h.update(id.as_bytes());
    h.update([0u8]);
    h.update(system.as_bytes());
    let d = h.finalize();
    u32::from_be_bytes([d[0], d[1], d[2], d[3]]) % BUCKETS
}

/// The mark of a drill whose salt is `salt` (7.4 rule 9.7): the SHA-256 of
/// `"HEART-v1/drill"`, a zero byte and the 32-byte salt.
pub fn drill_mark(salt: &[u8]) -> [u8; 32] {
    let mut h = Sha256::new();
    h.update(b"HEART-v1/drill\0");
    h.update(salt);
    h.finalize().into()
}

/// True if `v` is 32 bytes in canonical base64url (`common.schema.json`
/// `b64u32`).
pub fn b64u32_ok(v: &Value) -> bool {
    v.as_str().is_some_and(|s| s.len() == 43 && unb64(s).is_some_and(|b| b.len() == 32))
}

/// A wide cut one signer made, for the limits of rule 11, aged on the
/// saved monotonic clock. One per cut ID.
#[derive(Clone, Debug, Default, Serialize, Deserialize, PartialEq, Eq)]
#[serde(default)]
pub struct WideItem {
    /// The signer's key.
    pub key: String,
    /// The cut's ID.
    pub id: String,
    /// Monotonic time since it first entered.
    pub age_ms: u64,
    /// It entered with a valid log inclusion. An upgrade never sets it: a cut
    /// that came without its log counts as its signer's unlogged wide cut
    /// for 30 days.
    pub logged: bool,
    /// It is, or became, lasting (not provisional).
    pub lasting: bool,
}

/// Whether a drill ended by its salt, of monotonic age `age` (dated by when
/// the system applied its cut), may leave the device ring (rule 9.7): only if
/// no 30 days that hold its date already hold [`DRILL_CAP_REFUNDS`] drills
/// that left it (`refunds`, their ages). So no 30 days, by drill date, ever
/// hold more than 2. Any 30 days that hold the drill and some refunds hold no
/// more than the 30 days starting, in age, at the youngest of them, so only
/// those starts are checked.
#[must_use]
pub fn drill_refund_ok(refunds: &[u64], age: u64) -> bool {
    let holds = |b: u64, a: u64| b <= a && a - b < DRILL_WINDOW_MS;
    refunds
        .iter()
        .chain(core::iter::once(&age))
        .filter(|b| holds(**b, age))
        .all(|b| refunds.iter().filter(|r| holds(*b, **r)).count() < DRILL_CAP_REFUNDS)
}

/// The saved state of a judge (7.4 rule 9.3).
#[derive(Clone, Debug, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct CutSet {
    /// `cuts`.
    pub cuts: Vec<CutEntry>,
    /// How many cuts (and confirmations) were ever applied. Never goes down.
    pub epoch: u64,
    /// Cut IDs applied, per signer key (`system` for its own): the newest
    /// 4,096 per signer.
    pub seen: BTreeMap<String, Vec<String>>,
    /// Lift IDs used, oldest first: the newest 4,096.
    pub used: Vec<String>,
    /// Restore IDs used, oldest first: the newest 4,096.
    pub used_restores: Vec<String>,
    /// The wide cuts of the last 30 days on the monotonic clock.
    pub wide_history: Vec<WideItem>,
    /// Provisional cuts that lapsed for want of a log, oldest first (the
    /// newest 4,096): only their logged version may apply again, once.
    pub lapsed: Vec<String>,
    /// Revoked certificate serials.
    pub revoked: Vec<String>,
    /// The revoked certificate's `notAfter` of each revoked serial, as its
    /// `revoke` entry gives it: the serial is dropped once that time is more
    /// than the replay window before the trusted time, when no cut can use
    /// the certificate either, so the list never grows without end (rules
    /// 9.4 and 16).
    pub revoked_until: BTreeMap<String, String>,
    /// The canonical form shows `revokedNotAfter` (a state that carried it,
    /// or took a revocation).
    #[serde(skip)]
    pub revoked_until_shown: bool,
    /// Witness certificates taken from renewal replies (rule 16), each
    /// `{certificate, signature}`: newer, root-signed and logged. They count
    /// with the ones pinned with the root.
    pub witness_certs: Vec<Value>,
    /// The canonical form shows `witnessCertificates`.
    #[serde(skip)]
    pub witness_certs_shown: bool,
    /// The newest `at` applied from each signer, to refuse old broadcasts.
    pub newest_at: BTreeMap<String, u64>,
    /// The time floor, ms since 1970 (0: none): raised to every witnessed
    /// head that counts in a message this judge accepts, grown with the
    /// monotonic clock, never lowered (7.4 rule 16).
    pub time_floor: u64,
    /// Bumped at every change: a store older than the last one written is
    /// a rollback, and refused.
    pub generation: u64,
    /// The keys of the Command Centers this system moved away from (rule
    /// 18): a message signed by one is from a key no longer pinned, an
    /// error, never a forgery. The newest 16.
    pub former: Vec<String>,
    /// Forgeries refused, per source (lease, cut, lift, other): counted,
    /// never tamper (rule 20). Totals that only rise.
    pub forged: [u64; 4],
    /// The canonical form shows `forged` (a state that carried it).
    #[serde(skip)]
    pub forged_shown: bool,
    /// The device ring (rule 11.1): one record per cut from others this
    /// system applied, kept 365 days on the monotonic clock.
    pub cap_ring: Vec<RingItem>,
    /// The one unlogged wide cut of the last 30 days, whoever signed it
    /// (rule 11).
    pub unlogged_slot: Option<RingItem>,
    /// Complete Lifts in their cooling-off (rule 13.1), at most 16.
    pub held: Vec<HeldLift>,
    /// The monotonic age of each drill ended by its salt in the last 30
    /// days (rule 9.7), dated by when the system applied the drill's cut.
    pub drills: Vec<u64>,
    /// The monotonic age of each drill ended by its salt that left the device
    /// ring (rule 9.7), dated likewise, for 60 days.
    pub drill_refunds: Vec<u64>,
    /// The scratch epoch, kept beside the cut epoch (rule 24): raised by a
    /// lease with `fresh`, a lapse longer than an hour and a drill, so the
    /// brain's store is erased with no cut recorded. Never lowered.
    pub scratch_epoch: u64,
    /// The `policy.id` whose `policyProof` the system accepted (rule 3.5).
    pub policy_proven: Option<String>,
    /// The system accepted a lease with `policyProof`: from then on every
    /// new policy id needs its own. Never set back.
    pub policy_proof_seen: bool,
    /// How long ago the lease ran out, on the monotonic clock, while no
    /// lease replaced it (rule 24); `None` while leased or after a cut.
    pub lapse_ms: Option<u64>,
    /// The system accepted a lease with `policy` from its Command Center
    /// (rule 3.5): never set back.
    pub policy_seen: bool,
    /// The job of each key the system accepted a certificate for (rule 16).
    pub key_jobs: BTreeMap<String, String>,
    /// The canonical form shows each protocol 2 member (`capRing`, `unloggedSlot`,
    /// `held`, `policySeen`, `keyJobs`): a state that carried it.
    #[serde(skip)]
    pub protocol2_shown: [bool; 5],
    /// The canonical form shows each protocol 3 member (`drills`,
    /// `scratchEpoch`, `policyProven`, `policyProofSeen`, `drillRefunds`).
    #[serde(skip)]
    pub protocol3_shown: [bool; 5],
}

/// The protocol 2 members of the canonical state, in the order of
/// [`CutSet::protocol2_shown`].
const PROTOCOL2_MEMBERS: [&str; 5] = ["capRing", "unloggedSlot", "held", "policySeen", "keyJobs"];
/// The protocol 3 members, in the order of [`CutSet::protocol3_shown`].
const PROTOCOL3_MEMBERS: [&str; 5] = ["drills", "scratchEpoch", "policyProven", "policyProofSeen", "drillRefunds"];

/// What applying a cut did.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Applied {
    /// A new cut is in force.
    Cut(CutEntry),
    /// A provisional cut in force became lasting with its logged version.
    Upgraded(CutEntry),
    /// It confirmed a cut already in force (its veto epoch went up).
    Confirmed(CutEntry),
    /// `autonomy-stop`: the host stops automatic action; nothing is kept.
    AutonomyStop,
    /// `drill: true` from a Command Center that never sent `policy` (rule
    /// 9.7, last paragraph): brainless until the next lease; nothing is kept.
    Drill,
    /// Seen before: nothing to do.
    Duplicate,
    /// A broad cut its step does not reach on this system (rule 9.8):
    /// nothing is recorded, its ID stays unseen.
    Staged,
}

/// What a lift needs that it does not yet have.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum LiftCheck {
    /// It removes this cut now.
    Lifts(String),
    /// It is good, but the owner must also approve (with proof of presence).
    NeedsOwner(String),
    /// It is complete: it is held for its cooling-off (rule 13.1), or the
    /// hold given in ms (a one-person safety Lift's 24 hours, rule 13.2),
    /// then removes this cut. See [`CutSet::hold`].
    Hold(String, u64),
    /// A Lift for this cut is held already: the seconds left; nothing changes.
    Cooling(u64),
}

/// How far a lease's `issuedAt` may be ahead of a synchronised clock, or of
/// a Warden's trusted time (API Standard 7.4 rule 3.3): 5 minutes, the same
/// window witnesses allow a head's `at`.
pub const ISSUED_AHEAD_MS: u64 = 5 * 60_000;

/// The reasons of the system's own cuts (7.4 rule 9.6).
pub const OWN_WHY: [&str; 7] =
    ["self-cut", "offline-ended", "moving", "state-rollback", "memory-full", "ai-off", "tamper"];
/// The system's own cuts whose Lift needs the owner whatever
/// `restoreNeedsOwner` says: the cuts they may stand for are unknown, and a
/// self-cut means the AI misbehaved (rule 13.1).
pub const OWNER_ALWAYS: [&str; 5] = ["self-cut", "state-rollback", "memory-full", "ai-off", "tamper"];
/// The system's own cuts that record a timer and a move the owner made in
/// person: lifted at once, with no cooling-off (rule 13.1).
pub const TIMER_OR_MOVE: [&str; 2] = ["offline-ended", "moving"];
/// The Warden's own cuts (rule 20): the AI-off latch and tamper. Their Lift
/// needs the owner in person (presence the judge checks itself, never a
/// key's signature or a host's flag); a tamper cut also its inspection
/// record in the Lift's `review`.
pub const WARDEN_OWN: [&str; 2] = ["ai-off", "tamper"];
/// A restore's `at` lies at most this long before its log entry's `at`.
pub const RESTORE_BEFORE_LOG_MS: u64 = 10 * 60_000;
/// And at most this long after it.
pub const RESTORE_AFTER_LOG_MS: u64 = 5 * 60_000;

fn canonical_key(k: &str) -> String {
    unb64(k).map(|b| crate::core_impl::b64url(&b)).unwrap_or_else(|| k.to_string())
}

/// Appends `x` to a bounded list, oldest forgotten first.
fn remember_bounded(list: &mut Vec<String>, x: &str) {
    if list.iter().any(|y| y == x) {
        return;
    }
    list.push(x.to_string());
    if list.len() > SEEN_PER_SIGNER {
        let extra = list.len() - SEEN_PER_SIGNER;
        list.drain(..extra);
    }
}

/// Where a key that may sign a cut comes from.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Src {
    Cert,
    Pin,
    Root,
}

/// A key that may sign a cut: key, role, scopes, source.
struct Signer {
    key: String,
    role: &'static str,
    scopes: Vec<String>,
    src: Src,
}

impl CutSet {
    /// True if a cut removes the whole brain.
    pub fn full(&self) -> bool {
        self.cuts.iter().any(|c| c.kind == "brain-off")
    }

    /// True if a cut covers this model (`id`, `version`).
    pub fn model_cut(&self, id: &str, version: &str) -> bool {
        self.full()
            || self
                .cuts
                .iter()
                .any(|c| c.model.as_ref().is_some_and(|(i, v)| i == id && (v.is_empty() || v == version)))
    }

    /// True if a cut covers this use.
    pub fn use_cut(&self, u: &str) -> bool {
        self.full() || self.cuts.iter().any(|c| c.use_.as_deref() == Some(u))
    }

    /// The receiver's trusted time: the later of the synchronised clock
    /// (`now`, 0 when not set) and the saved time floor (7.4 rule 16).
    pub fn trusted(&self, now: u64) -> u64 {
        now.max(self.time_floor)
    }

    /// Raises the time floor to `at` (never lowers it).
    pub fn raise_floor(&mut self, at: u64) {
        if at > self.time_floor {
            self.time_floor = at;
            self.generation += 1;
        }
    }

    /// True if `signer` (a canonical key, or `system` for the system's own
    /// cuts) applied this cut ID before: IDs are per signer (7.4 rule 9.4),
    /// so another signer's use of an ID never makes a cut a duplicate.
    fn applied(&self, signer: &str, id: &str) -> bool {
        self.seen.get(signer).is_some_and(|v| v.iter().any(|x| x == id))
    }

    fn remember(&mut self, signer: &str, id: &str, at: Option<u64>) {
        let v = self.seen.entry(signer.to_string()).or_default();
        remember_bounded(v, id);
        if let Some(at) = at {
            let n = self.newest_at.entry(signer.to_string()).or_default();
            *n = (*n).max(at);
        }
    }

    /// The system's own cut (self-cut, auto mode ended, a move, a rollback, a
    /// full memory): it raises the epoch like any other, and is lifted by the
    /// Command Center (rule 13). Its scope is `device:<system>`.
    pub fn system_cut(&mut self, id: &str, why: &str, category: &str, at: u64, system: &str) -> CutEntry {
        let e = CutEntry {
            id: id.to_string(),
            role: "system".into(),
            scope: format!("device:{system}"),
            kind: "brain-off".into(),
            category: category.to_string(),
            why: why.to_string(),
            at,
            ..CutEntry::default()
        };
        self.cuts.push(e.clone());
        self.remember("system", id, None);
        self.epoch += 1;
        self.generation += 1;
        e
    }

    /// The system's own cut with this ID and reason (7.4 rule 9.6), unless
    /// it holds or saw that ID already.
    ///
    /// # Errors
    /// `400` for an ID that is not a UUID or an unknown reason.
    pub fn own_cut(&mut self, id: &str, why: &str, system: &str) -> Result<Applied, Refusal> {
        if !is_uuid(id) || !OWN_WHY.contains(&why) {
            return Err(malformed("The system's own cut has a UUID and a known reason"));
        }
        if self.cuts.iter().any(|c| c.id == id && c.role != "system") {
            return Err(conflict("Another signer's cut with this ID is in force"));
        }
        if self.cuts.iter().any(|c| c.id == id) || self.applied("system", id) {
            return Ok(Applied::Duplicate);
        }
        Ok(Applied::Cut(self.system_cut(id, why, "controlled", 0, system)))
    }

    /// Time passes on the monotonic clock: waits grow, provisional wide cuts
    /// lapse, the 30-day history ages, the time floor grows. Returns the IDs
    /// of the cuts that lapsed.
    pub fn elapse(&mut self, ms: u64) -> Vec<String> {
        self.elapse_all(ms).0
    }

    /// [`CutSet::elapse`], returning also the IDs of the cuts that held
    /// Lifts removed when their cooling-off ended (rule 13.1).
    pub fn elapse_all(&mut self, ms: u64) -> (Vec<String>, Vec<String>) {
        if ms == 0 {
            return (Vec::new(), Vec::new());
        }
        let mut lapsed = Vec::new();
        let mut keep = Vec::with_capacity(self.cuts.len());
        for mut c in core::mem::take(&mut self.cuts) {
            c.age_ms = c.age_ms.saturating_add(ms);
            if let Some(left) = c.provisional_left_ms.as_mut() {
                *left = left.saturating_sub(ms);
                if *left == 0 {
                    // Only a wide cut that lapsed for want of a log may come
                    // back; one that lapses by rule 10.5 never does.
                    if c.wide && !c.limit_provisional {
                        remember_bounded(&mut self.lapsed, &c.id);
                    }
                    lapsed.push(c.id);
                    continue;
                }
            }
            keep.push(c);
        }
        self.cuts = keep;
        // The device ring and the unlogged slot (rules 11 and 11.1), the
        // drills of the last 30 days (rule 9.7), then the held Lifts, which
        // act once their hold ends (rules 13.1 and 13.2).
        for r in &mut self.cap_ring {
            r.age_ms = r.age_ms.saturating_add(ms);
        }
        self.cap_ring.retain(|r| r.age_ms < CAP_KEEP_MS);
        if let Some(s) = self.unlogged_slot.as_mut() {
            s.age_ms = s.age_ms.saturating_add(ms);
            if s.age_ms >= DAYS_30_MS {
                self.unlogged_slot = None;
            }
        }
        for d in &mut self.drills {
            *d = d.saturating_add(ms);
        }
        self.drills.retain(|d| *d < DRILL_WINDOW_MS);
        for d in &mut self.drill_refunds {
            *d = d.saturating_add(ms);
        }
        self.drill_refunds.retain(|d| *d < DRILL_REFUND_KEEP_MS);
        let mut acted = Vec::new();
        let mut held = Vec::with_capacity(self.held.len());
        for mut h in core::mem::take(&mut self.held) {
            h.age_ms = h.age_ms.saturating_add(ms);
            // Its cut lapsed or left: the held Lift goes with it.
            let Some(i) = self.cuts.iter().position(|c| c.id == h.cut && c.key == h.key) else { continue };
            if h.age_ms >= h.wait() {
                // A confirmation in the hour voids it.
                if self.cuts[i].epoch == h.epoch {
                    acted.push(self.cuts.remove(i).id);
                }
                continue;
            }
            held.push(h);
        }
        self.held = held;
        for w in &mut self.wide_history {
            w.age_ms = w.age_ms.saturating_add(ms);
        }
        self.wide_history.retain(|w| w.age_ms < DAYS_30_MS);
        if self.time_floor != 0 {
            self.time_floor = self.time_floor.saturating_add(ms);
        }
        self.generation += 1;
        (lapsed, acted)
    }

    /// Records the jobs of the keys whose certificates the message just
    /// accepted carried (rule 16): a key keeps its first job.
    pub fn commit_jobs(&mut self, pins: &Pins) {
        for (k, j) in pins.jobs_seen() {
            if let alloc::collections::btree_map::Entry::Vacant(e) = self.key_jobs.entry(k) {
                e.insert(j);
                self.generation += 1;
            }
        }
    }

    /// Starts judging a message: the pins forget the heads of the last one
    /// and learn the jobs this system holds for keys.
    fn begin(&self, pins: &Pins) {
        pins.begin(&self.key_jobs);
    }

    /// The counts of the device ring (rule 11.1): cuts from others in the
    /// last 24 hours, 30 days and 365 days.
    pub fn caps(&self) -> [usize; 3] {
        CAP_WINDOWS.map(|(w, _)| self.cap_ring.iter().filter(|r| r.age_ms < w).count())
    }

    /// True if one more counted cut would pass a window of rule 11.1: the
    /// standard's numbers, or a profile's lower ones (`cap`).
    fn over_device_cap(&self, cap: Option<[usize; 3]>) -> bool {
        CAP_WINDOWS
            .iter()
            .zip(self.caps())
            .enumerate()
            .any(|(i, ((_, n), have))| have >= cap.map_or(*n, |c| c[i].clamp(1, *n)))
    }

    /// The seconds left on the held Lift of cut `id`, if one is held.
    pub fn cooling(&self, id: &str) -> Option<u64> {
        self.held.iter().find(|h| h.cut == id).map(HeldLift::cooling_sec)
    }

    /// Holds a complete Lift that [`CutSet::check_lift`] answered with
    /// [`LiftCheck::Hold`], for `wait_ms` (the hour of rule 13.1, or a
    /// one-person safety Lift's 24 hours): its ID is used now, and the clock
    /// removes its cut when the hold ends if the cut's veto epoch has not
    /// changed. A drill's salt Lift (rule 9.7) is held like any other; once
    /// held, its cut leaves the count of rule 10.5, always, and the device
    /// ring when no 30 days that hold its date already hold 2 drills that
    /// left it ([`drill_refund_ok`]), and the drill is counted. A drill is
    /// dated by when the system applied its cut (its age), not by its salt
    /// Lift, so a drill on schedule never costs a later real cut, and no 30
    /// days, by drill date, ever hold more than 2 drills off the ring.
    /// Returns the seconds of its hold.
    pub fn hold(&mut self, cut_id: &str, wrapper: &Value, wait_ms: u64) -> u64 {
        let Some(c) = self.cuts.iter().find(|c| c.id == cut_id) else { return 0 };
        let drill = wrapper["lift"].get("drill").is_some();
        let (key, id, age) = (c.key.clone(), c.id.clone(), c.age_ms);
        let h = HeldLift {
            lift: wrapper["lift"]["id"].as_str().unwrap_or("").to_string(),
            cut: c.id.clone(),
            key: c.key.clone(),
            epoch: c.epoch,
            age_ms: 0,
            wait_ms: if wait_ms == COOLING_MS { 0 } else { wait_ms },
            drill,
        };
        remember_bounded(&mut self.used, &h.lift);
        let secs = h.cooling_sec();
        self.held.push(h);
        if drill {
            self.wide_history.retain(|h| !(h.key == key && h.id == id));
            if drill_refund_ok(&self.drill_refunds, age) {
                self.cap_ring.retain(|r| !(r.key == key && r.id == id));
                self.drill_refunds.push(age);
            }
            self.drills.push(age);
        }
        self.generation += 1;
        secs
    }

    /// Records that the system accepted a lease (rule 3.5): one with
    /// `policy` sets `policySeen` for good, a proven policy is kept by its
    /// ID, and `fresh` raises the scratch epoch (rule 24), with no cut
    /// recorded. The jobs of its certificates are kept (rule 16).
    pub fn accept_lease(&mut self, pins: &Pins, ok: &LeaseOk) {
        if ok.policy && !self.policy_seen {
            self.policy_seen = true;
        }
        if let Some(id) = &ok.proven {
            self.policy_proven = Some(id.clone());
            self.policy_proof_seen = true;
        }
        if ok.fresh {
            self.scratch_epoch += 1;
        }
        self.lapse_ms = None;
        self.generation += 1;
        self.commit_jobs(pins);
    }

    /// The lease clock moved `step` ms (rule 24). `since_end` is how far
    /// past its end the lease held was before the step (negative while it
    /// runs), or `None` when the judge holds none, when the saved lapse
    /// counts on. A lapse that passes `limit_ms` (an hour, or a profile's
    /// lower `brain.lapseEraseSec`) raises the scratch epoch, once.
    pub fn lapse_clock(&mut self, since_end: Option<i128>, step: u64, limit_ms: u64) {
        let Some(before) = since_end.or(self.lapse_ms.map(i128::from)) else { return };
        let after = before + i128::from(step);
        let limit = i128::from(limit_ms);
        if before <= limit && after > limit {
            self.scratch_epoch += 1;
            self.generation += 1;
        }
        self.lapse_ms = u64::try_from(after).ok();
    }

    /// The drills ended by their salt in the last 24 hours and 30 days, for
    /// the status (`drills: {day, month}`, rule 9.7), each dated by when the
    /// system applied its cut.
    pub fn drill_counts(&self) -> (usize, usize) {
        (self.drills.iter().filter(|d| **d < DAY_MS).count(), self.drills.len())
    }

    /// Adds the serials of `revoke` entries proved in the log; an item
    /// that does not verify is ignored. Returns the serials it added. The
    /// witnessed heads that count raise the time floor.
    pub fn revocations(&mut self, pins: &Pins, proofs: &Value) -> Vec<String> {
        let Some(root) = &pins.root else { return Vec::new() };
        pins.forget_heads();
        let mut added = Vec::new();
        for inc in proofs.as_array().into_iter().flatten() {
            if judge_inclusion(root, inc).is_err() {
                continue;
            }
            // `{kind: "revoke", at, serial, notAfter}`: one without the
            // revoked certificate's notAfter is ignored.
            let e = &inc["entry"];
            let serial = e["serial"].as_str().unwrap_or("");
            let Some(until) = e["notAfter"].as_str().filter(|t| parse_rfc3339(t).is_some()) else { continue };
            if e["kind"] != "revoke" || !is_uuid(serial) {
                continue;
            }
            if !self.revoked.iter().any(|s| s == serial) {
                self.revoked.push(serial.to_string());
                added.push(serial.to_string());
            }
            self.revoked_until.insert(serial.to_string(), until.to_string());
            self.revoked_until_shown = true;
            self.generation += 1;
        }
        self.raise_floor(pins.newest_head());
        added
    }

    /// Drops the revoked serials whose certificate's `notAfter` is more than
    /// the replay window (30 days) before the trusted time (`now`, wall ms,
    /// 0 when not synchronised, with the time floor): no lease, lift, answer
    /// or cut counts under such a certificate any more. With no trusted
    /// time, or no known `notAfter`, the serial is kept.
    pub fn drop_ended_revocations(&mut self, now: u64) {
        let t = self.trusted(now);
        if t == 0 || self.revoked_until.is_empty() {
            return;
        }
        let ended: Vec<String> = self
            .revoked_until
            .iter()
            .filter(|(_, until)| {
                crate::time::parse_rfc3339_ns(until)
                    .is_some_and(|ns| ns + i128::from(REPLAY_WINDOW_MS) * 1_000_000 < i128::from(t) * 1_000_000)
            })
            .map(|(s, _)| s.clone())
            .collect();
        if ended.is_empty() {
            return;
        }
        self.revoked.retain(|s| !ended.contains(s));
        self.revoked_until.retain(|s, _| !ended.contains(s));
        self.generation += 1;
    }

    /// Every key that may sign this cut, with its role and scopes.
    fn cut_signers(
        &self,
        pins: &Pins,
        facts: &Facts,
        wrapper: &Value,
        at: u64,
        trusted: u64,
    ) -> Result<Vec<Signer>, Refusal> {
        let mut out = Vec::new();
        if let Some(cert) = wrapper.get("certificate") {
            let root = pins.root.as_ref().ok_or_else(|| denied("A certificate needs a root"))?;
            let c = certify_for_cc(root, cert, &CUT_PURPOSES, &pins.cut, at, trusted, &self.revoked, facts)?;
            let role = if !pins.cut.is_empty() && same_key(&c.key, &pins.cut) { "command-center" } else { "authority" };
            out.push(Signer { key: c.key, role, scopes: c.scopes, src: Src::Cert });
        }
        // Under a root the pinned key alone does not entitle (rule 16): see
        // `apply_cut_inner`. It stays here so that a bad signature under it
        // is still a forgery.
        if !pins.cut.is_empty() {
            out.push(Signer {
                key: pins.cut.clone(),
                role: "command-center",
                scopes: alloc::vec!["all".to_string()],
                src: Src::Pin,
            });
        }
        for a in &pins.authorities {
            // A key pinned without `scopes` may cut this system only; one
            // pinned with an empty list may cut nothing (7.4 rule 8).
            let scopes = a.scopes.clone().unwrap_or_else(|| alloc::vec![format!("device:{}", facts.id)]);
            out.push(Signer {
                key: a.key.clone(),
                role: if a.role == "owner" { "owner" } else { "authority" },
                scopes,
                src: Src::Pin,
            });
        }
        if let Some(root) = &pins.root {
            out.push(Signer {
                key: root.key.clone(),
                role: "authority",
                scopes: alloc::vec!["all".to_string()],
                src: Src::Root,
            });
        }
        Ok(out)
    }

    /// Checks a Cut wrapper's shape (400 when malformed).
    fn cut_shape(wrapper: &Value) -> Result<(), Refusal> {
        let s = &wrapper["signal"];
        let text = |k: &str| s[k].as_str().unwrap_or("");
        if !members(wrapper, &["signal", "signature"], &["log", "certificate", "rollout", "reach", "approvals"])
            || !members(
                s,
                &["type", "id", "kind", "scope", "at"],
                &[
                    "system",
                    "model",
                    "use",
                    "reason",
                    "by",
                    "key",
                    "broadcast",
                    "cut",
                    "stage",
                    "confirms",
                    "drill",
                    "trip",
                    "mark",
                    "safety",
                ],
            )
        {
            return Err(malformed("A cut has unknown or missing members"));
        }
        if s["type"] != "cut" {
            return Err(malformed("A cut has type cut"));
        }
        if !is_uuid(text("id")) {
            return Err(malformed("A cut's id is a lower-case UUID"));
        }
        if !matches!(text("kind"), "brain-off" | "revoke-model" | "revoke-use" | "autonomy-stop") {
            return Err(malformed("Unknown kind of cut"));
        }
        if !s["scope"].as_str().is_some_and(|x| x.len() <= 200 && scope_valid(x)) {
            return Err(malformed("A cut names its scope, in the switch's grammar"));
        }
        let Some(at) = time_of(&s["at"]) else {
            return Err(malformed("A cut has a valid at"));
        };
        let field_ok = |k: &str, ok: &dyn Fn(&Value) -> bool| s.get(k).is_none_or(ok);
        let enum_ok = |vals: &'static [&'static str]| move |v: &Value| v.as_str().is_some_and(|x| vals.contains(&x));
        if !field_ok("system", &|v| v.as_str().is_some_and(system_id_ok))
            || !field_ok("model", &model_ok)
            || !field_ok("use", &enum_ok(&crate::brain::USES))
            || !field_ok("reason", &|v| v.as_str().is_some_and(|r| r.len() <= 500))
            || !field_ok("by", &enum_ok(&["command-center", "cut-authority", "owner", "root"]))
            || !field_ok("key", &key_ok)
            || !field_ok("cut", &enum_ok(&["soft", "controlled", "hard"]))
            || !field_ok("stage", &enum_ok(&["unconfirmed", "confirmed"]))
            || !field_ok("confirms", &|v| v.as_str().is_some_and(is_uuid))
            || !field_ok("drill", &Value::is_boolean)
            || !field_ok("trip", &Value::is_boolean)
            || !field_ok("safety", &Value::is_boolean)
            || !field_ok("mark", &b64u32_ok)
        {
            return Err(malformed("A cut has a member that is not in its form"));
        }
        if wrapper.get("rollout").is_some_and(|r| !r.is_object()) {
            return Err(malformed("A cut's rollout is a log inclusion"));
        }
        // Its reach (rule 9.9) is an inclusion; its approvals are for the
        // witnesses: a cut is never refused for them (rule 10.6).
        if wrapper.get("reach").is_some_and(|r| !r.is_object())
            || wrapper.get("approvals").is_some_and(|a| !a.is_array())
        {
            return Err(malformed("A cut's reach is an inclusion and its approvals a list"));
        }
        match text("kind") {
            "revoke-model" if s.get("model").is_none() => return Err(malformed("revoke-model names a model")),
            "revoke-use" if s.get("use").is_none() => return Err(malformed("revoke-use names a use")),
            _ => {}
        }
        if let Some(b) = s.get("broadcast") {
            // A broadcast is {notAfter}, at most 7 days after at.
            let until = time_of(&b["notAfter"]);
            if !members(b, &["notAfter"], &[]) || until.is_none() {
                return Err(malformed("A broadcast is {notAfter}"));
            }
            if s.get("system").is_some() || text("kind") != "brain-off" {
                return Err(malformed("A broadcast is a brain-off for no one system"));
            }
            if until.is_none_or(|u| u < at || u - at > BROADCAST_MAX_MS) {
                return Err(malformed("A broadcast's notAfter is at most 7 days after at"));
            }
        } else if s.get("system").is_none() {
            return Err(malformed("A cut names its system, or is a broadcast"));
        }
        if !sig_ok(&wrapper["signature"]) {
            return Err(malformed("A cut has a signature in base64url"));
        }
        if !numbers_ok(s) {
            return Err(malformed("A signed object holds integers only"));
        }
        Ok(())
    }

    /// Applies a Cut wrapper `{signal, signature, certificate?, log?}` (rules
    /// 8 to 11). No clock decides whether it applies;
    /// `now` (wall, 0 if not set) only ends a broadcast's offer. The witnessed
    /// heads of an applied cut raise the time floor.
    ///
    /// # Errors
    /// A cut this system must not obey.
    pub fn apply_cut(&mut self, pins: &Pins, facts: &Facts, wrapper: &Value, now: u64) -> Result<Applied, Refusal> {
        self.begin(pins);
        let r = self.apply_cut_inner(pins, facts, wrapper, now);
        // A staged cut changes nothing, the time floor included (rule 9.8).
        if r.as_ref().is_ok_and(|a| *a != Applied::Staged) {
            self.raise_floor(pins.newest_head());
            self.commit_jobs(pins);
        }
        r
    }

    #[allow(clippy::too_many_lines)]
    fn apply_cut_inner(&mut self, pins: &Pins, facts: &Facts, wrapper: &Value, now: u64) -> Result<Applied, Refusal> {
        Self::cut_shape(wrapper)?;
        let s = &wrapper["signal"];
        let text = |k: &str| s[k].as_str().unwrap_or("");
        let (id, kind, scope) = (text("id"), text("kind"), text("scope"));
        let at = time_of(&s["at"]).unwrap_or(0);
        let sig = wrapper["signature"].as_str().unwrap_or("");
        let mut signers = self.cut_signers(pins, facts, wrapper, at, self.trusted(now))?;
        if let Some(named) = s["key"].as_str() {
            signers.retain(|c| same_key(&c.key, named));
            if signers.is_empty() {
                return Err(denied("The key the cut names is not pinned or certified for cut"));
            }
        }
        let Some(signer) = signers.iter().find(|c| verify_typed(&c.key, "cut", s, sig)) else {
            // A bad signature under a pinned key the cut names is a forgery.
            if s.get("key").is_some() && signers.iter().any(|c| c.src != Src::Cert) {
                return Err(forged("The cut does not verify under the pinned key it names"));
            }
            return Err(denied("The cut is not signed by an entitled key"));
        };
        // A pinned cut authority with a broad scope is a wide-cut key: one
        // pin may not mix broad and `device:` or `owner:` scopes (rule 16).
        if signer.src == Src::Pin
            && signer.role == "authority"
            && signer.scopes.iter().any(|x| broad(x))
            && signer.scopes.iter().any(|x| !broad(x))
        {
            return Err(denied("A pinned cut authority mixes broad and device: or owner: scopes"));
        }
        // Under a root, the Command Center's cut key counts only with its
        // logged, unrevoked certificate for `cut` (rule 16): a cut that
        // verifies under the pinned key alone is refused, as an error.
        if pins.root.is_some() && signer.role == "command-center" && signer.src == Src::Pin {
            return Err(denied("Under a root the Command Center's cut key needs its certificate for cut"));
        }
        let (role, scopes, by_root) = (signer.role, signer.scopes.clone(), signer.src == Src::Root);
        let key = canonical_key(&signer.key);
        // `by`, when present, names the signer.
        if let Some(by) = s["by"].as_str() {
            let ok = match by {
                "owner" => role == "owner",
                "command-center" => role == "command-center",
                "cut-authority" => role == "authority" && !by_root,
                _ => by_root,
            };
            if !ok {
                return Err(denied("by does not name the signer"));
            }
        }
        let trip = role == "command-center" && s["trip"] == true;
        // Rule 9.2: the system inside the cut's scope; the cut's scope inside
        // one of the signer's, except the owner's.
        if s.get("system").is_some_and(|x| x.as_str() != Some(facts.id.as_str())) {
            return Err(denied("The cut is for another system"));
        }
        if !scope_matches(scope, facts) {
            return Err(denied("The cut's scope does not cover this system"));
        }
        let self_scope = format!("device:{}", facts.id);
        if role != "owner" {
            // This system's own device scope: enough that the system lies
            // inside one of the signer's scopes; any other scope must lie
            // within one of them.
            let ok = if scope == self_scope {
                scopes.iter().any(|x| scope_matches(x, facts))
            } else {
                scopes.iter().any(|x| scope_within(scope, x) && scope_matches(x, facts))
            };
            if !ok {
                return Err(denied("The signer may not cut this scope"));
            }
        }
        if s.get("broadcast").is_some() && role != "authority" {
            return Err(denied("Only a cut authority or the root broadcasts"));
        }
        // Under a root the Command Center's own cut key reaches only this
        // system or its owner: its broad switch is a hold (rule 10.1).
        if pins.root.is_some() && role == "command-center" && broad(scope) {
            return Err(denied("Under a root the Command Center's cut key has no broad scope"));
        }
        if kind == "autonomy-stop"
            && (!matches!(role, "command-center" | "owner") || scope != self_scope || s.get("broadcast").is_some())
        {
            return Err(refuse(
                403,
                "capability-not-allowed",
                "autonomy-stop comes only from this system's Command Center or owner, for this system",
            ));
        }
        // `drill: true` only from a Command Center that never sent `policy`:
        // every other drill is a marked cut, which looks like any other (rule 9.7).
        let drill = s["drill"] == true;
        if drill
            && (kind != "brain-off"
                || role != "command-center"
                || trip
                || scope != self_scope
                || s.get("broadcast").is_some())
        {
            return Err(denied("drill: true comes only from the Command Center, for this system"));
        }
        if drill && self.policy_seen {
            return Err(denied("drill: true from a Command Center that has sent a lease with policy"));
        }
        let is_broad = broad(scope);
        // Under a root, a cut authority's cut is wide whatever its scope, its
        // own `device:` scope included (rule 10.1): it needs its log to last,
        // counts against the authority's limits and is never `hard`. A
        // broad cut by anyone but the owner is wide too. The owner's cuts,
        // the Command Center's within its reach and the system's own never are.
        let wide = pins.root.is_some() && role != "owner" && (is_broad || role == "authority");
        // A confirmation names a cut in force; only a wide cut by another cut
        // authority may be confirmed (rule 10.4).
        if let Some(target) = s["confirms"].as_str() {
            if self.cuts.iter().any(|c| c.id == target) {
                return self.confirm(pins, wrapper, &key, role, by_root, target);
            }
        }
        let log = if wide && wrapper.get("log").is_some() { Self::logged_at(pins, wrapper, "cut") } else { None };
        // Rules 9.9 and 10.6: the log makes a wide cut lasting only under a
        // fresh head and, on a system in the registry, with its reach;
        // otherwise it counts as unlogged, never refused for it. The step
        // stays proven by the log itself.
        let step_log_at = log.map(|(_, at)| at);
        let trusted = self.trusted(now);
        let log = log.filter(|(_, at)| self.log_counts(pins, wrapper, id, &key, role, is_broad, *at, trusted));
        let log_index = log.map(|(i, _)| i);
        // IDs are per signer (rule 9.4): an ID a signer applied once is never
        // applied again from that signer, but a provisional cut's logged
        // version upgrades it, within the limits. The cut set stays keyed by
        // ID: an ID in force from another signer is refused, and not recorded.
        if let Some(i) = self.cuts.iter().position(|c| c.id == id) {
            if self.cuts[i].key != key {
                return Err(conflict("Another signer's cut with this ID is in force"));
            }
            let c = &self.cuts[i];
            // Only a wide cut is upgraded: a cut that lapses by its row (the
            // Command Center's, rule 10.5) never becomes lasting.
            if c.wide
                && c.provisional_left_ms.is_some()
                && log_index.is_some()
                && !c.limit_provisional
                && !self.over_limits(&key, id)
            {
                let e = &mut self.cuts[i];
                e.provisional_left_ms = None;
                e.log_index = log_index;
                let e = e.clone();
                for h in self.wide_history.iter_mut().filter(|h| h.id == id && h.key == key) {
                    h.lasting = true;
                }
                self.generation += 1;
                return Ok(Applied::Upgraded(e));
            }
            return Ok(Applied::Duplicate);
        }
        // An ID this signer applied is not applied again; only its own
        // lapsed provisional cut comes back, as its logged version.
        let seen = self.applied(&key, id);
        let reapply = seen && log_index.is_some() && self.lapsed.iter().any(|x| x == id);
        if seen && !reapply {
            return Ok(Applied::Duplicate);
        }
        if s.get("broadcast").is_some() {
            // A broadcast older than its signer's newest cut less 7 days is refused.
            if self.newest_at.get(&key).is_some_and(|n| at.saturating_add(BROADCAST_MAX_MS) < *n) {
                return Err(denied("The broadcast is older than this signer's newest cut less 7 days"));
            }
            // Its offer ends at its notAfter, on a synchronised clock.
            if time_of(&s["broadcast"]["notAfter"]).is_some_and(|until| now != 0 && now > until) {
                return Err(denied("The broadcast's offer has ended"));
            }
        }
        // Rule 9.8: a broad cut from anyone but the owner reaches this system
        // only at the step its bucket falls in. Not reached: nothing recorded.
        if is_broad && role != "owner" {
            let step = Self::proven_step(pins, wrapper, id, &key, step_log_at, trusted).0;
            if bucket(&unb64(&key).unwrap_or_default(), id, &facts.id) >= STEP_BUCKETS[step - 1] {
                return Ok(Applied::Staged);
            }
        }
        if kind == "autonomy-stop" {
            self.remember(&key, id, Some(at));
            self.generation += 1;
            return Ok(Applied::AutonomyStop);
        }
        if drill {
            // A drill erases the brain's store (rule 24).
            self.remember(&key, id, Some(at));
            self.scratch_epoch += 1;
            self.lapse_ms = None;
            self.generation += 1;
            return Ok(Applied::Drill);
        }
        // A wide cut lasts only if it is in the witnessed log, and within the
        // signer's limits; otherwise it is provisional (rules 10, 11).
        let mut provisional = None;
        let mut limit_provisional = false;
        // The Command Center's cuts and tripwires, with or without a root,
        // and without a root every cut but the owner's, lapse 24 hours after
        // this system heard them, whatever their scope; a signer key gets one
        // such cut per 30 days (rule 10.5). The Command Center keeps a system
        // brainless longer by withholding leases.
        let lapsing = role != "owner" && (pins.root.is_none() || role == "command-center");
        if wide {
            if log_index.is_none() {
                if self.wide_history.iter().any(|h| h.key == key && !h.logged) {
                    return Err(conflict("A second wide cut outside the public log within 30 days is not obeyed"));
                }
                // One unlogged wide cut per system in 30 days, whoever signs (rule 11).
                if self.unlogged_slot.is_some() {
                    return Err(conflict(
                        "A second wide cut outside the public log within 30 days, whoever signs, is not obeyed",
                    ));
                }
                provisional = Some(PROVISIONAL_MS);
            } else if self.over_limits(&key, id) {
                provisional = Some(PROVISIONAL_MS);
                limit_provisional = true;
            }
        } else if lapsing {
            if self.wide_history.iter().any(|h| h.key == key && !h.logged) {
                return Err(conflict("A signer's second cut that lapses within 30 days is not obeyed"));
            }
            provisional = Some(PROVISIONAL_MS);
        }
        // Rule 11.1: cuts from others are capped on each system, whoever
        // signs: every signer but the owner, the root key and the system.
        let counted = matches!(role, "command-center" | "authority")
            && !by_root
            && !self.cap_ring.iter().any(|r| r.key == key && r.id == id);
        if counted && self.over_device_cap(pins.device_cap) {
            return Err(refuse(
                409,
                CAP_DEVICE,
                "This system obeys at most 4 cuts from others in 24 hours, 10 in 30 days and 40 in 365 days",
            ));
        }
        let mut category = s["cut"].as_str().unwrap_or("controlled").to_string();
        // A broad cut, and any cut authority's, is never `hard` (rule 11).
        if category == "hard" && (is_broad || wide || role == "authority") {
            category = "controlled".into();
        }
        let (model, use_) = match kind {
            "revoke-model" => (
                Some((
                    s["model"]["id"].as_str().unwrap_or("").to_string(),
                    s["model"]["version"].as_str().unwrap_or("").to_string(),
                )),
                None,
            ),
            "revoke-use" => (None, Some(text("use").to_string())),
            _ => (None, None),
        };
        let entry = CutEntry {
            id: id.to_string(),
            role: role.to_string(),
            key: key.clone(),
            scope: scope.to_string(),
            kind: kind.to_string(),
            model,
            use_,
            category,
            broad: is_broad,
            wide,
            trip,
            provisional_left_ms: provisional,
            limit_provisional,
            log_index,
            epoch: 0,
            confirmers: Vec::new(),
            age_ms: 0,
            why: text("reason").to_string(),
            at,
            lift_key: String::new(),
            mark: text("mark").to_string(),
            safety: s["safety"] == true,
        };
        // Never another signer's lapsed record.
        if reapply || !self.seen.iter().any(|(k, v)| *k != key && v.iter().any(|x| x == id)) {
            self.lapsed.retain(|x| x != id);
        }
        self.cuts.push(entry.clone());
        self.remember(&key, id, Some(at));
        if counted {
            self.cap_ring.push(RingItem { key: key.clone(), id: id.to_string(), age_ms: 0 });
        }
        if wide && log_index.is_none() {
            self.unlogged_slot = Some(RingItem { key: key.clone(), id: id.to_string(), age_ms: 0 });
        }
        if wide || lapsing {
            // One limit record per cut ID.
            match self.wide_history.iter_mut().find(|h| h.key == key && h.id == id) {
                Some(h) => h.lasting = h.lasting || provisional.is_none(),
                None => self.wide_history.push(WideItem {
                    key,
                    id: id.to_string(),
                    age_ms: 0,
                    logged: log_index.is_some(),
                    lasting: provisional.is_none(),
                }),
            }
        }
        self.epoch += 1;
        self.generation += 1;
        Ok(Applied::Cut(entry))
    }

    /// The step a broad cut's wrapper proves (rule 9.8): 1, unless the cut
    /// came with its valid log (`log_at`, the witnessed time of the head that
    /// proves it, ns) and a `rollout` inclusion of `{kind: "rollout", at,
    /// cut, key, step}` that names this cut, its signer's key and step 2 or
    /// 3, under a witnessed head, dated 30 (step 2) or 60 (step 3) minutes or
    /// more after `log_at`. A rollout that fails any check is ignored, and
    /// its heads raise no time floor.
    /// The rollout's head must be fresh on `trusted` (rule 10.6). Returns
    /// the step, and the rollout entry that proves it.
    fn proven_step<'w>(
        pins: &Pins,
        wrapper: &'w Value,
        id: &str,
        key: &str,
        log_at: Option<i128>,
        trusted: u64,
    ) -> (usize, Option<&'w Value>) {
        let (Some(root), Some(log_at), Some(inc)) = (pins.root.as_ref(), log_at, wrapper.get("rollout")) else {
            return (1, None);
        };
        let before = root.newest_head.get();
        let step = (|| {
            let i = judge_inclusion(root, inc).ok()?;
            let e = &inc["entry"];
            let step = e["step"].as_u64().filter(|s| matches!(s, 2 | 3))?;
            if e["kind"] != "rollout"
                || e["cut"].as_str() != Some(id)
                || !e["key"].as_str().is_some_and(|k| unb64(k).is_some_and(|b| b.len() == 32) && same_key(k, key))
            {
                return None;
            }
            let entry_at = e["at"].as_str().and_then(crate::time::parse_rfc3339_ns)?;
            let after = i128::from(STEP_AFTER_MS[usize::try_from(step).ok()? - 2]) * 1_000_000;
            (entry_at >= log_at + after && fresh(i.at, trusted)).then_some((usize::try_from(step).ok()?, e))
        })();
        match step {
            Some((s, e)) => (s, Some(e)),
            None => {
                root.newest_head.set(before);
                (1, None)
            }
        }
    }

    /// Rules 9.9 and 10.6, for a wide cut with a valid log whose head is
    /// at `log_at` (ns): the cut's head is fresh, or, for a broad cut at a
    /// later step, the rollout's head is (the step's wait counts from the
    /// cut's own, older head); and on a system whose `d` is pinned, the
    /// wrapper's `reach` proves `d` in that entry's `reachRoot` (the
    /// rollout's at a later step).
    #[allow(clippy::too_many_arguments)]
    fn log_counts(
        &self,
        pins: &Pins,
        wrapper: &Value,
        id: &str,
        key: &str,
        role: &str,
        is_broad: bool,
        log_at: i128,
        trusted: u64,
    ) -> bool {
        let Some(root) = pins.root.as_ref() else { return false };
        let rollout = if is_broad && role != "owner" {
            Self::proven_step(pins, wrapper, id, key, Some(log_at), trusted).1
        } else {
            None
        };
        let head_ms = u64::try_from(log_at.div_euclid(1_000_000)).unwrap_or(0);
        if rollout.is_none() && !fresh(head_ms, trusted) {
            return false;
        }
        match root.d {
            Some(d) => reach_ok(&d, &wrapper["reach"], rollout.unwrap_or(&wrapper["log"]["entry"])),
            None => true,
        }
    }

    /// Rule 11, per signer: one lasting unconfirmed wide cut in force, and
    /// three lasting wide cuts per 30 days, the cut `id` itself not counted.
    fn over_limits(&self, key: &str, id: &str) -> bool {
        let unconfirmed = self.cuts.iter().any(|c| {
            c.key == key && c.wide && c.id != id && c.provisional_left_ms.is_none() && c.confirmers.is_empty()
        });
        unconfirmed
            || self.wide_history.iter().filter(|h| h.key == key && h.lasting && h.id != id).count() >= WIDE_PER_30_DAYS
    }

    /// The log index of a cut or confirm wrapper's inclusion, if it is valid
    /// and binds this signal and signature (a bad log is only no log).
    fn logged(pins: &Pins, wrapper: &Value, kind: &str) -> Option<u64> {
        Self::logged_at(pins, wrapper, kind).map(|(i, _)| i)
    }

    /// [`CutSet::logged`], with the witnessed time of the head that proves
    /// it, in ns.
    fn logged_at(pins: &Pins, wrapper: &Value, kind: &str) -> Option<(u64, i128)> {
        let root = pins.root.as_ref()?;
        let inc = wrapper.get("log")?;
        let i = judge_inclusion(root, inc).ok()?;
        let e = &inc["entry"];
        if e["kind"] != kind || e["signal"] != wrapper["signal"] || e["signature"] != wrapper["signature"] {
            return None;
        }
        Some((i.index, inc["head"]["at"].as_str().and_then(crate::time::parse_rfc3339_ns)?))
    }

    /// A confirmation of the cut `target` in force (rule 10.4): only by a
    /// cut authority, of a wide cut another cut authority made. Anything
    /// else is refused with 409 and changes nothing.
    fn confirm(
        &mut self,
        pins: &Pins,
        wrapper: &Value,
        key: &str,
        role: &str,
        by_root: bool,
        target: &str,
    ) -> Result<Applied, Refusal> {
        let s = &wrapper["signal"];
        let id = s["id"].as_str().unwrap_or("");
        if s["kind"] != "brain-off" {
            return Err(malformed("A confirmation is a brain-off"));
        }
        if self.applied(key, id) {
            return Ok(Applied::Duplicate);
        }
        // Only a wide cut by a cut authority is confirmed: never the Command
        // Center's, the owner's, the system's or the Warden's own.
        let Some(i) = self.cuts.iter().position(|c| c.id == target && c.wide && c.role == "authority") else {
            return Err(conflict("Only a wide cut by a cut authority is confirmed"));
        };
        let target = &self.cuts[i];
        if target.key == key {
            return Err(conflict("A signer cannot confirm its own cut"));
        }
        // Only cut authorities confirm.
        if role != "authority" || by_root {
            return Err(conflict("Only a cut authority confirms a cut"));
        }
        if target.confirmers.iter().any(|k| k == key) {
            return Err(conflict("This signer confirmed this cut already"));
        }
        // It names the confirmed cut's own scope, which rule 9.2 has checked
        // lies within the confirmer's.
        if s["scope"].as_str() != Some(target.scope.as_str()) {
            return Err(conflict("A confirmation names the confirmed cut's scope"));
        }
        if target.wide && (wrapper.get("log").is_none() || Self::logged(pins, wrapper, "confirm").is_none()) {
            return Err(conflict("A confirmation of a wide cut must be in the public log"));
        }
        let target = &mut self.cuts[i];
        target.epoch += 1;
        target.confirmers.push(key.to_string());
        let e = target.clone();
        self.remember(key, id, time_of(&s["at"]));
        self.epoch += 1;
        self.generation += 1;
        Ok(Applied::Confirmed(e))
    }

    /// Checks a Lift wrapper's shape (400 when malformed).
    fn lift_shape(wrapper: &Value) -> Result<(), Refusal> {
        let l = &wrapper["lift"];
        let bad = |why: &str| Err(malformed(why));
        if !members(
            wrapper,
            &["lift"],
            &[
                "signature",
                "restore",
                "actionId",
                "presence",
                "ownerSignature",
                "certificate",
                "liftLog",
                "approvals",
                "action",
            ],
        ) || !members(
            l,
            &["type", "id", "cut", "scope", "epoch", "by", "at"],
            &["system", "holders", "review", "reviewText", "drill"],
        ) {
            return bad("A lift has unknown or missing members");
        }
        if l["type"] != "lift"
            || !l["id"].as_str().is_some_and(is_uuid)
            || !l["cut"].as_str().is_some_and(is_uuid)
            || !l["scope"].as_str().is_some_and(|x| x.len() <= 200 && scope_valid(x))
        {
            return bad("A lift has type lift, an id, the cut's ID and a scope");
        }
        if !l["epoch"].as_u64().is_some_and(|e| e < (1 << 53)) {
            return bad("A lift names the cut's veto epoch, an integer");
        }
        if !matches!(l["by"].as_str(), Some("owner" | "command-center" | "key-holders" | "root" | "cut-authority"))
            || time_of(&l["at"]).is_none()
        {
            return bad("A lift names who lifts it, and when");
        }
        if l.get("system").is_some_and(|x| !x.as_str().is_some_and(system_id_ok))
            || l.get("holders").is_some_and(|h| {
                !h.as_array()
                    .is_some_and(|a| a.len() <= 16 && a.iter().all(|x| x.as_str().is_some_and(|s| s.len() <= 200)))
            })
            || l.get("review").is_some_and(|r| !hex64(r))
            || l.get("drill").is_some_and(|d| !b64u32_ok(d))
        {
            return bad("A lift's system, holders, review or drill is not in its form");
        }
        if ["signature", "ownerSignature"].iter().any(|k| wrapper.get(*k).is_some_and(|v| !sig_ok(v))) {
            return bad("A lift's signatures are base64url");
        }
        // A written review's text: its SHA-256 is the signed `review`.
        if let Some(t) = l.get("reviewText") {
            let Some(t) = t.as_str().filter(|t| t.len() <= MOVE_REVIEW_MAX_BYTES) else {
                return bad("reviewText is a string of at most 4,000 bytes");
            };
            if l["review"].as_str() != Some(hex(&Sha256::digest(t.as_bytes())).as_str()) {
                return bad("review is not the SHA-256 of reviewText");
            }
        }
        if wrapper.get("actionId").is_some_and(|a| !a.as_str().is_some_and(is_uuid))
            || (wrapper.get("presence").is_some() && wrapper.get("actionId").is_none())
        {
            return bad("actionId is a UUID, and presence needs it");
        }
        // People's approvals come with the action they signed (rule 13).
        if wrapper.get("approvals").is_some() != wrapper.get("action").is_some() {
            return bad("approvals and action come together");
        }
        if wrapper.get("liftLog").is_some_and(|l| !l.is_object()) {
            return bad("liftLog is a log inclusion");
        }
        if let Some(r) = wrapper.get("restore") {
            let rr = &r["restore"];
            if !members(r, &["restore", "signature", "log"], &["liftLog"])
                || !members(rr, &["type", "id", "cut", "scope", "at", "notBefore", "notAfter", "epoch", "review"], &[])
            {
                return bad("A restore has unknown or missing members");
            }
            if rr["type"] != "restore"
                || !rr["id"].as_str().is_some_and(is_uuid)
                || !rr["cut"].as_str().is_some_and(is_uuid)
                || !rr["scope"].as_str().is_some_and(|x| x.len() <= 200 && scope_valid(x))
                || ["at", "notBefore", "notAfter"].iter().any(|k| time_of(&rr[*k]).is_none())
                || !rr["epoch"].as_u64().is_some_and(|e| e < (1 << 53))
                || !hex64(&rr["review"])
                || !sig_ok(&r["signature"])
                || !numbers_ok(rr)
            {
                return bad("A restore is not in its form");
            }
        }
        if !numbers_ok(l) {
            return bad("A signed object holds integers only");
        }
        Ok(())
    }

    /// Checks a Lift wrapper `{lift, signature?, ownerSignature?, restore?,
    /// certificate?}` against the who-may-lift table (rules 13, 13.1 and 14).
    /// `owner_approved` is the owner's proof of presence over this Lift, which
    /// the caller checked; `now` (wall, 0 if not set) with the time floor
    /// gives the trusted time that ends a restore's offer and a certificate.
    /// A complete Lift on a row that has a cooling-off answers
    /// [`LiftCheck::Hold`]; a copy of a held Lift, or another complete Lift
    /// for a cut that has one held, answers [`LiftCheck::Cooling`].
    ///
    /// # Errors
    /// A lift this system must not accept; `409` for a 17th held Lift.
    pub fn check_lift(
        &self,
        pins: &Pins,
        facts: &Facts,
        wrapper: &Value,
        owner_approved: bool,
        now: u64,
    ) -> Result<LiftCheck, Refusal> {
        self.begin(pins);
        Self::lift_shape(wrapper)?;
        let l = &wrapper["lift"];
        let trusted = self.trusted(now);
        // A copy of a held Lift changes nothing (rule 13.1).
        if let Some(h) = self.held.iter().find(|h| Some(h.lift.as_str()) == l["id"].as_str()) {
            return Ok(LiftCheck::Cooling(h.cooling_sec()));
        }
        if self.used.iter().any(|u| Some(u.as_str()) == l["id"].as_str()) {
            return Err(conflict("This lift was used before"));
        }
        // The cut set is keyed by ID: a Lift names one cut.
        let Some(cut) = self.cuts.iter().find(|c| Some(c.id.as_str()) == l["cut"].as_str()) else {
            return Err(refuse(404, "not-found", "No cut in force has that ID"));
        };
        let checked = self.check_lift_one(pins, facts, wrapper, owner_approved, trusted, cut)?;
        // Rule 13.1: a complete Lift waits out the cooling-off, except the
        // owner's own cut (but a safety cut, rule 13.2), the system's timer
        // and move, the Command Center's broad cut with no root (its own 24
        // hours) and the root path (its own wait). A drill's salt Lift is
        // held like a real cut's (rule 9.7).
        let (id, wait) = match checked {
            LiftCheck::Lifts(id) => (id, COOLING_MS),
            LiftCheck::Hold(id, wait) => (id, wait),
            other => return Ok(other),
        };
        let noroot_broad = cut.role == "command-center" && cut.broad && !cut.trip;
        let exempt = l["by"] == "root"
            || (cut.role == "owner" && !cut.safety)
            || noroot_broad
            || (cut.role == "system" && TIMER_OR_MOVE.contains(&cut.why.as_str()));
        if exempt {
            return Ok(LiftCheck::Lifts(id));
        }
        // Rule 10.6: under a root every Lift beyond the owner's own is in
        // the log, under a fresh head; a drill's salt Lift too, so drills
        // and real cuts look the same.
        if pins.root.is_some() && cut.role != "owner" {
            self.lift_log(pins, wrapper, cut, trusted)?;
        }
        // One held Lift per cut, at most 16 in all.
        if let Some(h) = self.held.iter().find(|h| h.cut == cut.id && h.key == cut.key) {
            return Ok(LiftCheck::Cooling(h.cooling_sec()));
        }
        if self.held.len() >= HELD_MAX {
            return Err(conflict("16 Lifts are held in their cooling-off already"));
        }
        Ok(LiftCheck::Hold(id, wait))
    }

    /// Rule 10.6: a Lift's `liftLog`, the inclusion of `{kind: "lift", at,
    /// cut, lift, approvals?}` whose `lift` is this Lift object, under a
    /// fresh head. Missing or stale: the Lift waits (`202`, `proof:
    /// "stale"`); a proof that does not hold, or names another Lift, is
    /// refused.
    fn lift_log(&self, pins: &Pins, wrapper: &Value, cut: &CutEntry, trusted: u64) -> Result<(), Refusal> {
        let Some(root) = &pins.root else { return Ok(()) };
        let Some(inc) = wrapper.get("liftLog") else {
            return Err(refuse(202, PROOF_STALE, "The Lift waits for its log proof"));
        };
        let i = judge_inclusion(root, inc)?;
        let e = &inc["entry"];
        if e["kind"] != "lift" || e["cut"].as_str() != Some(cut.id.as_str()) || e["lift"] != wrapper["lift"] {
            return Err(denied("The liftLog is not this Lift's entry"));
        }
        if !fresh(i.at, trusted) {
            return Err(refuse(202, PROOF_STALE, "The Lift's log proof is stale"));
        }
        Ok(())
    }

    /// [`CutSet::check_lift`] for one cut in force: `Lifts` once the Lift is
    /// complete, before its cooling-off.
    #[allow(clippy::too_many_lines)]
    fn check_lift_one(
        &self,
        pins: &Pins,
        facts: &Facts,
        wrapper: &Value,
        owner_approved: bool,
        trusted: u64,
        cut: &CutEntry,
    ) -> Result<LiftCheck, Refusal> {
        let l = &wrapper["lift"];
        let text = |k: &str| l[k].as_str().unwrap_or("");
        if l.get("system").is_some_and(|x| x.as_str() != Some(facts.id.as_str())) {
            return Err(denied("The lift is for another system"));
        }
        // The cut's own scope exactly.
        if text("scope") != cut.scope {
            return Err(denied("The lift names another scope"));
        }
        if l["epoch"].as_u64() != Some(cut.epoch) {
            return Err(denied("The lift names another veto epoch"));
        }
        // A provisional wide cut lapses by itself; a cut that lapses by
        // rule 10.5 is lifted by its own row before that.
        if cut.provisional_left_ms.is_some() && cut.wide {
            return Err(denied("A provisional cut lapses by itself"));
        }
        let done = || LiftCheck::Lifts(cut.id.clone());
        let need_owner = || LiftCheck::NeedsOwner(cut.id.clone());
        let by = text("by");
        // A restore is judged on the root path only: a Lift that carries one
        // and is not `by: root` (a retraction among them) lifts nothing (rule 14).
        if wrapper.get("restore").is_some() && by != "root" {
            return Err(denied("A Lift that carries a restore is by: root"));
        }
        // Sign what you see: each person signed this Lift's canonical action
        // (rule 13; HEART Command Center 1.0, Section 6.4 rule 5). An owner's
        // approval is the owner's part on every row that asks for it.
        let people = match wrapper.get("approvals") {
            Some(a) => {
                let (people, action, _) = check_approvals(pins, facts, a, &wrapper["action"], false)?;
                if action["type"] != "lift"
                    || action["subject"].as_str() != Some(cut.id.as_str())
                    || action["scope"].as_str() != Some(cut.scope.as_str())
                {
                    return Err(denied("The approvals are not for this Lift"));
                }
                people
            }
            None => Vec::new(),
        };
        let owner_ok = owner_approved || people.iter().any(|p| p.owner);
        // A drill ends with the Command Center's Lift carrying its salt (rule 9.7).
        if l.get("drill").is_some() {
            self.drill_lift(pins, facts, wrapper, cut, trusted)?;
            return Ok(done());
        }
        let rno = pins.restore_needs_owner;
        // A broad wide cut: only through the root.
        if cut.wide && (cut.broad || by == "root") {
            self.root_path(pins, wrapper, cut, trusted)?;
            return Ok(done());
        }
        // An authority's lasting wide cut whose scope is `device:` or
        // `owner:`: the root path, or, while no other authority confirmed
        // it, that authority's own retraction with the owner's part (rules
        // 13 and 13.1).
        if cut.wide {
            if !cut.confirmers.is_empty() {
                return Err(denied("A cut another authority confirmed is lifted only through the root"));
            }
            self.retraction(pins, facts, wrapper, cut, trusted)?;
            return Ok(if owner_part(pins, wrapper, owner_ok, None)? { done() } else { need_owner() });
        }
        // After a move to another Command Center (rule 18), a cut recorded
        // before it stays bound to the old Command Center's lift key.
        let bound = !cut.lift_key.is_empty() && !same_key(&cut.lift_key, &pins.lift);
        match cut.role.as_str() {
            // Under a root, an authority's cut from before the root was
            // pinned (not wide): the root's logged restore, or the
            // authority's own retraction with the owner's part (rule 13).
            "authority" if pins.root.is_some() => {
                if by == "root" {
                    self.root_path(pins, wrapper, cut, trusted)?;
                    return Ok(done());
                }
                self.retraction(pins, facts, wrapper, cut, trusted)?;
                Ok(if owner_part(pins, wrapper, owner_ok, None)? { done() } else { need_owner() })
            }
            // Without a root: its own retraction and the owner's part, or the
            // Command Center's lift key and the owner. After a move, only its
            // own retraction: the owner never lifts it alone, whatever the
            // new Command Center is (rule 18).
            "authority" => {
                if by == "cut-authority" {
                    self.retraction(pins, facts, wrapper, cut, trusted)?;
                    return Ok(if owner_part(pins, wrapper, owner_ok, None)? { done() } else { need_owner() });
                }
                if by != "command-center" {
                    return Err(denied(
                        "A cut authority's cut is lifted by that authority, or the Command Center, each with the owner",
                    ));
                }
                if bound {
                    return Err(denied(
                        "A cut authority's cut from before a move is lifted only by that authority, or the root",
                    ));
                }
                if !self.lift_key(pins, facts, wrapper, trusted)? {
                    return Err(denied("The Command Center's lift key must sign this lift"));
                }
                Ok(if owner_part(pins, wrapper, owner_ok, None)? { done() } else { need_owner() })
            }
            // A safety cut: two parties, held (rule 13.2).
            "owner" if cut.safety => {
                let wait = self.safety_lift(pins, facts, wrapper, cut, owner_approved, trusted, &people)?;
                Ok(match wait {
                    Some(w) => LiftCheck::Hold(cut.id.clone(), w),
                    None => need_owner(),
                })
            }
            "owner" => {
                if by != "owner" {
                    return Err(denied("An owner's cut is lifted by the owner"));
                }
                // A signature or ownerSignature by the very key that cut
                // lifts it at once on a system that is not physical; on a
                // physical one only the owner present does (rule 13).
                let mut ok = false;
                if let Some(sig) = wrapper["signature"].as_str() {
                    if !verify_typed(&cut.key, "lift", l, sig) {
                        return Err(forged("Not signed by the owner key that cut"));
                    }
                    ok = true;
                }
                if !ok && wrapper.get("ownerSignature").is_some() {
                    ok = owner_part(pins, wrapper, false, Some(&cut.key))?;
                }
                // The owner's approval of this Lift, on their own app.
                ok = ok || people.iter().any(|p| p.owner);
                Ok(if (ok && !pins.physical) || owner_approved { done() } else { need_owner() })
            }
            "system" | "command-center" => {
                let noroot_broad = cut.role == "command-center" && cut.broad && !cut.trip;
                // After a move, a cut recorded before it keeps its lift rule
                // bound to the old Command Center's lift key (rule 18). The
                // new one's lift key alone never lifts it: only with the
                // owner in person (never an ownerSignature alone) and a
                // written review of at least 200 bytes that names the cut, its
                // text in the Lift's `reviewText` and its digest in `review`,
                // after the row's own wait.
                if bound && !self.lift_key_of(pins, &cut.lift_key, facts, wrapper, trusted, false)? {
                    if !self.lift_key(pins, facts, wrapper, trusted)? {
                        return Err(denied("This cut is lifted by the lift key it was recorded under"));
                    }
                    if by != "command-center" {
                        return Err(denied("After a move, the new lift key signs by command-center"));
                    }
                    if !review_names(wrapper, &cut.id) {
                        return Err(denied("The new Command Center's lift key lifts a cut from before the move only with a written review of at least 200 bytes that names the cut"));
                    }
                    if cut.trip && cut.age_ms < WAIT_TRIP_MS {
                        return Err(denied("A tripwire is lifted after an hour"));
                    }
                    if noroot_broad && cut.age_ms < WAIT_WIDE_MS {
                        return Err(denied("A wide cut is lifted after 24 hours"));
                    }
                    return Ok(if owner_approved { done() } else { need_owner() });
                }
                if by != if noroot_broad { "key-holders" } else { "command-center" } {
                    return Err(denied("The lift's by does not fit this cut"));
                }
                if !bound && !self.lift_key(pins, facts, wrapper, trusted)? {
                    return Err(denied("The Command Center's lift key must sign this lift"));
                }
                if cut.role == "system" && WARDEN_OWN.contains(&cut.why.as_str()) {
                    if cut.why == "tamper" && l.get("review").is_none() {
                        return Err(denied("A tamper cut is lifted only with the inspection record (review)"));
                    }
                    return Ok(if owner_approved { done() } else { need_owner() });
                }
                if cut.trip && (l.get("review").is_none() || cut.age_ms < WAIT_TRIP_MS) {
                    return Err(denied("A tripwire is lifted after a written review and an hour"));
                }
                if noroot_broad {
                    // Three key holders, a published review, a day on this
                    // system's own clock (the device cannot check holders).
                    let mut holders: Vec<&str> = l["holders"]
                        .as_array()
                        .into_iter()
                        .flatten()
                        .filter_map(Value::as_str)
                        .filter(|s| !s.is_empty())
                        .collect();
                    holders.sort_unstable();
                    holders.dedup();
                    if holders.len() < 3 || l.get("review").is_none() || cut.age_ms < WAIT_WIDE_MS {
                        return Err(denied(
                            "A wide cut is lifted with three key holders, a published review and 24 hours",
                        ));
                    }
                }
                // The self-cut too needs the owner, whatever restoreNeedsOwner says (rule 13.1).
                let owner_needed = (cut.role == "command-center" && !noroot_broad)
                    || (cut.role == "system" && (rno || OWNER_ALWAYS.contains(&cut.why.as_str())))
                    || (noroot_broad && rno);
                Ok(if !owner_needed || owner_part(pins, wrapper, owner_ok, None)? { done() } else { need_owner() })
            }
            _ => Err(denied("Unknown kind of cut")),
        }
    }

    /// Rule 13.2: a Lift of the owner's safety cut. It needs two parties:
    /// the owner's part (the key that cut by its `signature`, a pinned owner
    /// key by `ownerSignature`, the owner in person, or an owner's approval)
    /// and either a second owner party or a person at the Command Center (an
    /// operator's or key holder's approval; without a root, an approval
    /// beside the Command Center's lift key). Owner parties count by key or
    /// by the accounts of owner approvals, never both added; on a physical
    /// system the keys do not count, only presence. Returns the hold: the
    /// hour, or 24 hours for one owner party on a system whose Card states
    /// no second owner is enrolled; `None` while it waits for a party.
    #[allow(clippy::too_many_arguments)]
    fn safety_lift(
        &self,
        pins: &Pins,
        facts: &Facts,
        wrapper: &Value,
        cut: &CutEntry,
        owner_present: bool,
        trusted: u64,
        people: &[Person],
    ) -> Result<Option<u64>, Refusal> {
        let l = &wrapper["lift"];
        let by = l["by"].as_str().unwrap_or("");
        if by != "owner" && by != "command-center" {
            return Err(denied("A safety cut is lifted by the owner, or the Command Center with the owner"));
        }
        let mut keys: Vec<String> = Vec::new();
        let mut cc = false;
        if by == "owner" {
            if let Some(sig) = wrapper["signature"].as_str() {
                if !verify_typed(&cut.key, "lift", l, sig) {
                    return Err(forged("Not signed by the owner key that cut"));
                }
                if !pins.physical {
                    keys.push(cut.key.clone());
                }
            }
        } else {
            let bound = !cut.lift_key.is_empty() && !same_key(&cut.lift_key, &pins.lift);
            let row = if bound {
                self.lift_key_of(pins, &cut.lift_key, facts, wrapper, trusted, false)?
            } else {
                self.lift_key(pins, facts, wrapper, trusted)?
            };
            if !row {
                return Err(denied("A safety cut's Lift by the Command Center needs its lift key"));
            }
            // A person at the Command Center is an approval the Lift carries;
            // without a root, on the Command Center's word beside its lift key.
            cc = pins.root.is_none() && !people.is_empty();
        }
        if let Some(os) = wrapper["ownerSignature"].as_str() {
            let Some(k) = pins.owner_keys().find(|k| verify_typed(k, "lift", l, os)) else {
                return Err(forged("The owner's signature does not verify"));
            };
            if !pins.physical {
                keys.push(canonical_key(k));
            }
        }
        if owner_present {
            keys.push(cut.key.clone());
        }
        keys.sort();
        keys.dedup();
        let mut accounts: Vec<&str> = people.iter().filter(|p| p.owner).map(|p| p.account.as_str()).collect();
        accounts.sort_unstable();
        accounts.dedup();
        if pins.root.is_some() && people.iter().any(|p| p.role == "operator" || p.role == "key-holder") {
            cc = true;
        }
        let owners = keys.len().max(accounts.len());
        Ok(if owners >= 1 && (owners >= 2 || cc) {
            Some(COOLING_MS)
        } else if owners >= 1 && pins.second_owner == Some(false) {
            Some(SINGLE_PERSON_WAIT_MS)
        } else {
            None
        })
    }

    /// A drill's Lift (rule 9.7): `by: command-center`, for a Command Center
    /// cut (not a tripwire) that carries a `mark`, signed by its lift key,
    /// whose `drill` salt hashes to the mark. Any other case is refused as
    /// an error (the signature verified); a bad signature is a forgery.
    fn drill_lift(
        &self,
        pins: &Pins,
        facts: &Facts,
        wrapper: &Value,
        cut: &CutEntry,
        trusted: u64,
    ) -> Result<(), Refusal> {
        let l = &wrapper["lift"];
        if l["by"] != "command-center" || cut.role != "command-center" || cut.trip || cut.mark.is_empty() {
            return Err(denied("A drill's salt ends only a marked Command Center cut"));
        }
        let bound = !cut.lift_key.is_empty() && !same_key(&cut.lift_key, &pins.lift);
        let signed = if bound && self.lift_key_of(pins, &cut.lift_key, facts, wrapper, trusted, false)? {
            true
        } else {
            self.lift_key(pins, facts, wrapper, trusted)? && !bound
        };
        if !signed {
            return Err(denied("A drill's Lift is signed by the Command Center's lift key"));
        }
        let salt = l["drill"].as_str().and_then(unb64).unwrap_or_default();
        if unb64(&cut.mark).is_none_or(|m| m.as_slice() != drill_mark(&salt).as_slice()) {
            return Err(denied("The drill's salt does not hash to the cut's mark"));
        }
        Ok(())
    }

    /// The Command Center's lift key: pinned, and under a root that same key
    /// with its certificate for `lift` (rules 1 and 16). `Ok(false)` when the
    /// Lift has no signature, or no lift key is pinned.
    fn lift_key(&self, pins: &Pins, facts: &Facts, wrapper: &Value, trusted: u64) -> Result<bool, Refusal> {
        self.lift_key_of(pins, &pins.lift, facts, wrapper, trusted, true)
    }

    /// [`CutSet::lift_key`] for the lift key `key` (the pinned one, or the
    /// one a cut from before a move is bound to). With `strict` false, a
    /// signature or certificate that does not fit is `Ok(false)`, so that
    /// the caller may try another rule.
    fn lift_key_of(
        &self,
        pins: &Pins,
        key: &str,
        facts: &Facts,
        wrapper: &Value,
        trusted: u64,
        strict: bool,
    ) -> Result<bool, Refusal> {
        let Some(sig) = wrapper["signature"].as_str() else { return Ok(false) };
        let l = &wrapper["lift"];
        if let Some(root) = &pins.root {
            let Some(cert) = wrapper.get("certificate") else {
                return if strict {
                    Err(denied("Under a root, the lift key needs its certificate"))
                } else {
                    Ok(false)
                };
            };
            let c = match certify(root, cert, "lift", time_of(&l["at"]).unwrap_or(0), trusted, &self.revoked, facts) {
                Ok(c) => c,
                Err(e) if strict => return Err(e),
                Err(_) => return Ok(false),
            };
            if key.is_empty() || !same_key(&c.key, key) {
                return if strict {
                    Err(denied("The certified lift key is not the pinned Command Center's"))
                } else {
                    Ok(false)
                };
            }
        } else if key.is_empty() {
            return Ok(false);
        }
        if verify_typed(key, "lift", l, sig) {
            Ok(true)
        } else if strict && self.former.iter().any(|k| verify_typed(k, "lift", l, sig)) {
            Err(denied("The old Command Center's lift key lifts only the cuts from before the move"))
        } else if strict {
            Err(forged("The lift is not signed by the Command Center's pinned lift key"))
        } else {
            Ok(false)
        }
    }

    /// A cut authority takes back its own cut: a Lift `by: cut-authority`
    /// signed by the same key that cut; a key that is not pinned carries its
    /// certificate for `cut` or `wide-cut`, valid on the trusted time (rules
    /// 13 and 16).
    fn retraction(
        &self,
        pins: &Pins,
        facts: &Facts,
        wrapper: &Value,
        cut: &CutEntry,
        trusted: u64,
    ) -> Result<(), Refusal> {
        let l = &wrapper["lift"];
        let Some(sig) = wrapper["signature"].as_str().filter(|_| l["by"] == "cut-authority") else {
            return Err(denied("Not the authority's own retraction"));
        };
        let pinned = pins.pinned(&cut.key);
        if !pinned {
            let root =
                pins.root.as_ref().ok_or_else(|| denied("A retraction by a certified key needs its certificate"))?;
            let cert = wrapper
                .get("certificate")
                .ok_or_else(|| denied("A retraction by a certified key needs its certificate"))?;
            let c =
                certify_for(root, cert, &CUT_PURPOSES, time_of(&l["at"]).unwrap_or(0), trusted, &self.revoked, facts)?;
            if trusted != 0 && trusted > c.not_after {
                return Err(denied("The certificate ended on this system's trusted time"));
            }
            if !same_key(&c.key, &cut.key) {
                return Err(denied("The certificate names another key"));
            }
        }
        if verify_typed(&cut.key, "lift", l, sig) {
            Ok(())
        } else if pinned {
            Err(forged("Not signed by the authority key that cut"))
        } else {
            Err(denied("Not signed by the authority key that cut"))
        }
    }

    /// The root's path (rule 14): a root-signed restore in the public log,
    /// then a `lift` entry, after the wait counted in real time from the
    /// restore's witnessed head.
    fn root_path(&self, pins: &Pins, wrapper: &Value, cut: &CutEntry, trusted: u64) -> Result<(), Refusal> {
        let Some(root) = &pins.root else {
            return Err(denied("A wide cut is lifted only through the root"));
        };
        if wrapper["lift"]["by"] != "root" {
            return Err(denied("A wide cut, or a cut authority's under a root, is lifted through the root"));
        }
        let Some(r) = wrapper.get("restore") else {
            return Err(denied("The lift carries no restore"));
        };
        let restore = &r["restore"];
        let t = |k: &str| restore[k].as_str().unwrap_or("");
        if r.get("liftLog").is_none() {
            return Err(denied("The restore carries no lift entry"));
        }
        if self.used_restores.iter().any(|u| u == t("id")) {
            return Err(conflict("This restore was used before"));
        }
        if !verify_typed(&root.key, "restore", restore, r["signature"].as_str().unwrap_or("")) {
            return Err(forged("The restore is not signed by the pinned root"));
        }
        if t("cut") != cut.id || wrapper["lift"]["cut"].as_str() != Some(cut.id.as_str()) {
            return Err(denied("The restore is for another cut"));
        }
        if t("scope") != cut.scope {
            return Err(denied("The restore names another scope"));
        }
        let (Some(at), Some(not_before), Some(not_after)) =
            (time_of(&restore["at"]), time_of(&restore["notBefore"]), time_of(&restore["notAfter"]))
        else {
            return Err(malformed("The restore has no valid times"));
        };
        // The cut's own wait, from this system's own table: a wide cut
        // another authority confirmed a day, or three for everything; the
        // root key's own cut none; every other cut, wide or not, an hour,
        // its cooling-off (rules 13.1 and 14).
        let wait = if cut.wide && !cut.confirmers.is_empty() {
            if cut.scope == "all" {
                WAIT_ALL_MS
            } else {
                WAIT_WIDE_MS
            }
        } else if same_key(&cut.key, &root.key) {
            0
        } else {
            ROOT_PATH_MIN_MS
        };
        if not_before < at || not_before - at < wait {
            return Err(denied("The restore's waiting period is shorter than this system's table"));
        }
        if not_after < not_before {
            return Err(denied("The restore ends before it begins"));
        }
        if restore["epoch"].as_u64() != Some(cut.epoch) {
            return Err(denied("The cut was confirmed after this restore: it is void"));
        }
        if trusted != 0 && trusted > not_after {
            return Err(denied("The restore's offer has ended on this system's trusted time"));
        }
        let (rlog, llog) = (&r["log"], &r["liftLog"]);
        let ri = judge_inclusion(root, rlog)?;
        let li = judge_inclusion(root, llog)?;
        // Two heads of one size in one message must agree.
        if ri.size == li.size && rlog["head"]["root"] != llog["head"]["root"] {
            return Err(denied("Split view: two heads of one size differ"));
        }
        let e = &rlog["entry"];
        if e["kind"] != "restore" || e["restore"] != *restore || e["signature"] != r["signature"] {
            return Err(denied("The restore's log entry is not this restore"));
        }
        // The restore's signed at lies within minutes of its log time.
        let Some(entry_at) = time_of(&e["at"]) else {
            return Err(denied("The restore's log entry has no valid at"));
        };
        if at.saturating_add(RESTORE_BEFORE_LOG_MS) < entry_at || at > entry_at.saturating_add(RESTORE_AFTER_LOG_MS) {
            return Err(denied("The restore is dated more than 10 minutes before, or 5 minutes after, its log entry"));
        }
        let le = &llog["entry"];
        if le["kind"] != "lift"
            || le["cut"].as_str() != Some(cut.id.as_str())
            || le["restore"].as_str() != Some(t("id"))
        {
            return Err(denied("The lift's log entry is not this lift"));
        }
        let Some(lift_at) = time_of(&le["at"]) else {
            return Err(denied("The lift's log entry has no valid at"));
        };
        if lift_at < not_before {
            return Err(denied("The lift was logged before the waiting period ended"));
        }
        // The wait runs in real time, from the witnessed head that proves
        // the restore is in the log, to the lift entry.
        if wait > 0 && lift_at < ri.at.saturating_add(wait) {
            return Err(denied("The lift was logged before the wait passed since the restore was witnessed"));
        }
        if li.index <= ri.index || cut.log_index.is_some_and(|c| ri.index <= c) {
            return Err(denied("The log does not show cut, then restore, then lift"));
        }
        // Rule 10.6: the lift entry, the newest proof, is under a fresh
        // head; the restore's own head is older by the wait.
        if !fresh(li.at, trusted) {
            return Err(refuse(202, PROOF_STALE, "The restore's lift entry is under a stale head"));
        }
        Ok(())
    }

    /// Removes a cut after its lift passed `check_lift`, and records the
    /// lift's (and restore's) ID as used; a held Lift for the cut goes with
    /// it. (A drill's salt Lift is held, and refunded then: [`CutSet::hold`].)
    pub fn lift(&mut self, cut_id: &str, wrapper: &Value) {
        let key = self.cuts.iter().find(|c| c.id == cut_id).map(|c| c.key.clone());
        self.cuts.retain(|c| c.id != cut_id);
        if let Some(k) = &key {
            self.held.retain(|h| !(h.cut == cut_id && h.key == *k));
        }
        if let Some(id) = wrapper["lift"]["id"].as_str() {
            remember_bounded(&mut self.used, id);
        }
        if let Some(id) = wrapper.pointer("/restore/restore/id").and_then(Value::as_str) {
            remember_bounded(&mut self.used_restores, id);
        }
        self.generation += 1;
    }

    /// Counts a forgery from `source` (`lease`, `cut`, `lift`, other).
    pub fn count_forgery(&mut self, source: &str) {
        let i = match source {
            "lease" => 0,
            "cut" => 1,
            "lift" => 2,
            _ => 3,
        };
        self.forged[i] = self.forged[i].saturating_add(1);
        self.generation += 1;
    }

    /// Records a Command Center this system moved away from (rule 18): its
    /// `keys` (`{lease, cut, lift, ...}`) no longer pinned, and the cuts in
    /// force when the move was recorded (`cuts`), whose Lift stays bound to
    /// its lift key. Its own move cut is not among them.
    pub fn moved_from(&mut self, keys: &Value, cuts: &[String]) {
        for k in keys.as_object().into_iter().flatten().filter_map(|(_, k)| k.as_str()) {
            if !k.is_empty() && !self.former.iter().any(|f| same_key(f, k)) {
                self.former.push(k.to_string());
            }
        }
        if self.former.len() > 16 {
            let extra = self.former.len() - 16;
            self.former.drain(..extra);
        }
        if let Some(lift) = keys["lift"].as_str().filter(|k| !k.is_empty()) {
            for c in self.cuts.iter_mut().filter(|c| cuts.contains(&c.id) && c.lift_key.is_empty()) {
                c.lift_key = lift.to_string();
            }
        }
        self.generation += 1;
    }

    /// The public view of the cut set (brain.schema.json `cuts`).
    pub fn view(&self) -> Value {
        Value::Array(
            self.cuts
                .iter()
                .map(|c| {
                    let by = match c.role.as_str() {
                        "authority" => "cut-authority",
                        "system" => "self",
                        r => r,
                    };
                    let why: String = if c.trip { "tripwire".into() } else { c.why.chars().take(40).collect() };
                    let mut v = json!({"id": c.id, "by": by, "scope": c.scope, "kind": c.kind, "epoch": c.epoch});
                    if !c.key.is_empty() {
                        v["key"] = json!(c.key);
                    }
                    if !why.is_empty() {
                        v["why"] = json!(why);
                    }
                    if c.provisional_left_ms.is_some() {
                        v["provisional"] = json!(true);
                    }
                    v
                })
                .collect(),
        )
    }

    /// Checks a Lease wrapper `{lease, signature, certificate?,
    /// answerCertificate?}` in everything but the renewal's nonce and cut
    /// epoch, which the caller holds (rule 3): its shape, this system, this
    /// Warden (`warden`: `Some` when the system has one, with its key or ""
    /// when none is known), only configured models and uses, its scope, the
    /// pinned lease key or, under a root, that same key certified for
    /// `lease` (window holding `issuedAt`, not ended on the trusted time,
    /// `scope` required and within a certificate scope), and `issuedAt` at
    /// most 5 minutes ahead of a synchronised clock (`now`, 0 if not).
    ///
    /// # Errors
    /// Why the lease is refused; a bad signature under the pinned lease key
    /// is a forgery.
    pub fn check_lease(
        &self,
        pins: &Pins,
        facts: &Facts,
        wrapper: &Value,
        now: u64,
        ceiling_ms: u64,
        warden: Option<&str>,
    ) -> Result<LeaseOk, Refusal> {
        self.begin(pins);
        let l = &wrapper["lease"];
        let text = |k: &str| l[k].as_str().unwrap_or("");
        let bad = |why: &str| Err(malformed(why));
        if !members(wrapper, &["lease", "signature"], &["certificate", "answerCertificate", "policyProof"])
            || !members(
                l,
                &["type", "system", "lease", "nonce", "cutEpoch", "models", "uses", "issuedAt", "expiresAt"],
                &["countersign", "offline", "warden", "scope", "policy", "fresh"],
            )
        {
            return bad("The lease has unknown or missing members");
        }
        if l["type"] != "lease"
            || !system_id_ok(text("system"))
            || !is_uuid(text("lease"))
            || !l["cutEpoch"].as_u64().is_some_and(|e| e < (1 << 53))
        {
            return bad("The lease names its type, system, ID and cut epoch");
        }
        let nonce = text("nonce");
        if !(22..=86).contains(&nonce.len()) || !b64_chars(nonce) || unb64(nonce).is_none_or(|b| b.len() < 16) {
            return bad("The lease's nonce is not 16 bytes or more of base64url");
        }
        let models = l["models"].as_array().map_or(&[][..], Vec::as_slice);
        if models.is_empty() || models.len() > 16 || !models.iter().all(model_ok) || !uses_ok(&l["uses"], 1) {
            return bad("The lease names its models, each with a version, and its uses");
        }
        let (Some(issued), Some(expires)) = (time_of(&l["issuedAt"]), time_of(&l["expiresAt"])) else {
            return bad("The lease has no valid times");
        };
        if l.get("countersign").is_some_and(|c| {
            !c.as_object().is_some_and(|m| {
                m.iter().all(|(u, v)| {
                    crate::brain::USES.contains(&u.as_str()) && matches!(v.as_str(), Some("answer" | "lease"))
                })
            })
        }) {
            return bad("countersign maps uses to answer or lease");
        }
        if let Some(o) = l.get("offline") {
            if !members(o, &["maxSec", "uses"], &["stepDown", "envelope"])
                || !o["maxSec"].as_u64().is_some_and(|s| s <= 86_400)
                || !uses_ok(&o["uses"], 0)
                || o.get("envelope").is_some_and(|e| !e.as_str().is_some_and(envelope_name_ok))
            {
                return bad("offline is {maxSec, uses, stepDown?, envelope?}, envelope a name");
            }
        }
        // Rule 3.5: `policy` is {id, approvedAt, expiresAt}.
        if let Some(p) = l.get("policy") {
            if !members(p, &["id", "approvedAt", "expiresAt"], &[])
                || !p["id"].as_str().is_some_and(is_uuid)
                || time_of(&p["approvedAt"]).is_none()
                || time_of(&p["expiresAt"]).is_none()
            {
                return bad("policy is {id, approvedAt, expiresAt}");
            }
        }
        // Rule 24: `fresh` is only true. Rule 3.5: `policyProof` comes only
        // with `policy`, as `{policy, log?, approvals, action}`.
        if l.get("fresh").is_some_and(|f| *f != Value::Bool(true)) {
            return bad("fresh is only true");
        }
        if let Some(pp) = wrapper.get("policyProof") {
            if l.get("policy").is_none()
                || !members(pp, &["policy", "approvals", "action"], &["log"])
                || !pp["policy"].is_object()
                || pp.get("log").is_some_and(|g| !g.is_object())
            {
                return bad("policyProof is {policy, log?, approvals, action}, with lease.policy");
            }
        }
        if l.get("warden").is_some_and(|w| !key_ok(w))
            || l.get("scope").is_some_and(|s| !s.as_str().is_some_and(|s| s.len() <= 200 && scope_valid(s)))
            || !sig_ok(&wrapper["signature"])
            || !numbers_ok(l)
        {
            return bad("The lease's warden, scope or signature is not in its form");
        }
        if text("system") != facts.id {
            return Err(denied("The lease is for another system"));
        }
        if let Some(w) = warden {
            if w.is_empty() || !same_key(text("warden"), w) {
                return Err(denied("The lease does not name this system's Warden"));
            }
        }
        if expires <= issued {
            return Err(denied("The lease ends before it starts"));
        }
        // Only the models and uses of the system's configuration (rule 3.4).
        if !models
            .iter()
            .all(|m| facts.model_allowed(m["id"].as_str().unwrap_or(""), m["version"].as_str().unwrap_or("")))
        {
            return Err(denied("The lease names a model outside this system's configuration"));
        }
        if !l["uses"].as_array().into_iter().flatten().all(|u| facts.uses.iter().any(|x| u == x.as_str())) {
            return Err(denied("The lease names a use outside this system's configuration"));
        }
        if l["scope"].as_str().is_some_and(|s| !scope_matches(s, facts)) {
            return Err(denied("The lease's scope does not cover this system"));
        }
        let trusted = self.trusted(now);
        if let Some(root) = &pins.root {
            let Some(cert) = wrapper.get("certificate") else {
                return Err(denied("Under a root, a lease carries its certificate"));
            };
            let Some(scope) = l["scope"].as_str() else {
                return Err(denied("Under a root, a lease names its scope"));
            };
            let c = certify(root, cert, "lease", issued, trusted, &self.revoked, facts)?;
            if !c.scopes.iter().any(|x| scope_within(scope, x)) {
                return Err(denied("The lease's scope lies outside its certificate's scopes"));
            }
            if pins.lease.is_empty() || !same_key(&c.key, &pins.lease) {
                return Err(denied("The certified lease key is not the pinned Command Center's"));
            }
        } else if pins.lease.is_empty() {
            return Err(denied("No lease key is pinned"));
        }
        if !verify_typed(&pins.lease, "lease", l, wrapper["signature"].as_str().unwrap_or("")) {
            if self.former.iter().any(|k| verify_typed(k, "lease", l, wrapper["signature"].as_str().unwrap_or(""))) {
                return Err(denied("The lease is signed by a Command Center this system moved away from"));
            }
            return Err(forged("The lease is not signed with the Command Center's pinned lease key"));
        }
        // Rule 3.3: not ahead of a synchronised clock; on a system with a
        // Warden, which judges on its own trusted time (its time floor), not
        // ahead of that either. A witnessed head this lease carries (its
        // certificate's log), verified under the pinned witness quorum, is
        // trusted time too, so a Warden back from a long power-off takes the
        // first lease at once; an unverified head never counts.
        let ahead = if warden.is_some() { trusted.max(pins.newest_head()) } else { now };
        if ahead != 0 && issued > ahead + ISSUED_AHEAD_MS {
            return Err(denied("The lease is dated in the future"));
        }
        // Rule 3.5: the lease policy a person approved ends at most 30 days
        // after the approval, and not before the trusted time; once a lease
        // with `policy` was accepted, a lease without one is refused.
        if let Some(p) = l.get("policy") {
            let ns = |k: &str| p[k].as_str().and_then(crate::time::parse_rfc3339_ns).unwrap_or(0);
            let (approved, ends) = (ns("approvedAt"), ns("expiresAt"));
            if ends < approved || ends - approved > i128::from(POLICY_MAX_MS) * 1_000_000 {
                return Err(denied("The lease policy's expiresAt is not within 30 days after its approvedAt"));
            }
            if trusted != 0 && i128::from(trusted) * 1_000_000 > ends {
                return Err(denied("The lease policy ended on this system's trusted time"));
            }
        } else if self.policy_seen {
            return Err(denied("A lease without policy, after one with it"));
        }
        // Rule 3.5: the first lease under a new policy id carries its proof;
        // once one came, every new id needs its own.
        let mut proven = None;
        if let Some(p) = l.get("policy") {
            if let Some(pp) = wrapper.get("policyProof") {
                proven = Some(self.policy_proof(pins, facts, p, pp, trusted)?);
            } else if self.policy_proof_seen && p["id"].as_str() != self.policy_proven.as_deref() {
                return Err(denied("A new policy id without its policyProof"));
            }
        }
        Ok(LeaseOk {
            id: text("lease").to_string(),
            duration_ms: (expires - issued).min(ceiling_ms),
            policy: l.get("policy").is_some(),
            proven,
            fresh: l["fresh"] == true,
        })
    }

    /// Rule 3.5: a lease's `policyProof` `{policy, log, approvals, action}`.
    /// Under a root: `log` proves `{kind: "policy", id, policy, approvedAt,
    /// expiresAt}` under a fresh head, with `policy` the lower-case hex
    /// SHA-256 of the RFC 8785 JSON of `policyProof.policy`; the action is
    /// `{type: "policy", subject: the policy id, policy: that digest}`; its
    /// approvals come from the system's owner or from two accounts (the
    /// proposer's own counts). Without a root the approvals are the Command
    /// Center's word, but still name this policy. Returns the policy ID.
    fn policy_proof(
        &self,
        pins: &Pins,
        facts: &Facts,
        policy: &Value,
        pp: &Value,
        trusted: u64,
    ) -> Result<String, Refusal> {
        let id = policy["id"].as_str().unwrap_or("").to_string();
        let digest = digest_hex(&pp["policy"]);
        let names = |a: &Value| {
            a["type"] == "policy"
                && a["subject"].as_str() == Some(id.as_str())
                && a["policy"].as_str() == Some(digest.as_str())
        };
        let Some(root) = &pins.root else {
            let (_, a, _) = check_approvals(pins, facts, &pp["approvals"], &pp["action"], false)?;
            return if names(a) { Ok(id) } else { Err(denied("The policy's approvals are for another action")) };
        };
        let Some(log) = pp.get("log") else {
            return Err(denied("Under a root, the policy's log entry is required"));
        };
        let i = judge_inclusion(root, log)?;
        let e = &log["entry"];
        if e["kind"] != "policy"
            || e["id"].as_str() != Some(id.as_str())
            || e["policy"].as_str() != Some(digest.as_str())
            || e["approvedAt"] != policy["approvedAt"]
            || e["expiresAt"] != policy["expiresAt"]
        {
            return Err(denied("The policy's log entry is not this policy"));
        }
        if !fresh(i.at, trusted) {
            return Err(denied("The policy's log proof is stale"));
        }
        let (people, a, by_proposer) = check_approvals(pins, facts, &pp["approvals"], &pp["action"], true)?;
        if !names(a) {
            return Err(denied("The policy's approvals are for another action"));
        }
        // The proposer's own approval is the owner's when its passkey entry is.
        let proposer = a["proposer"].as_str().unwrap_or("");
        let proposer_owner = by_proposer
            && pp["approvals"]
                .as_array()
                .into_iter()
                .flatten()
                .map(|ap| &ap["passkeyLog"]["entry"])
                .find(|e| e["account"].as_str() == Some(proposer))
                .is_some_and(|e| {
                    e["role"] == "owner"
                        && e["owner"].as_str().is_some_and(|o| o == facts.owner && !facts.owner.is_empty())
                });
        if people.iter().any(|p| p.owner) || proposer_owner || people.len() + usize::from(by_proposer) >= 2 {
            return Ok(id);
        }
        Err(denied("The policy needs the system's owner, or two persons"))
    }

    /// The saved state in the canonical form of the standard's test vectors
    /// (`tools/killswitch/README.md`): the members a cut set holds.
    pub fn canonical(&self) -> Value {
        let mut cuts: Vec<&CutEntry> = self.cuts.iter().collect();
        cuts.sort_by(|a, b| a.id.cmp(&b.id));
        let cuts: Vec<Value> = cuts
            .iter()
            .map(|c| {
                let mut confirmers = c.confirmers.clone();
                confirmers.sort();
                confirmers.dedup();
                let system = c.role == "system";
                let mut e = json!({"id": c.id, "signerKey": if system { "" } else { c.key.as_str() },
                    "role": if c.trip { "tripwire" } else { c.role.as_str() }, "scope": c.scope, "kind": c.kind,
                    "model": c.model.as_ref().map(|(i, v)| json!({"id": i, "version": v})), "use": c.use_,
                    "category": c.category, "wide": c.wide, "broad": c.broad, "provisional": c.provisional_left_ms.is_some(),
                    "provisionalLeftMs": c.provisional_left_ms.unwrap_or(0), "limitProvisional": c.limit_provisional,
                    "logIndex": c.log_index, "epoch": c.epoch, "confirmers": confirmers, "elapsedMs": c.age_ms,
                    "at": if c.at == 0 { Value::Null } else { json!(rfc3339_ms(c.at)) },
                    "why": if system && !c.why.is_empty() { json!(c.why) } else { Value::Null }});
                if !c.mark.is_empty() {
                    e["mark"] = json!(c.mark);
                }
                if c.safety {
                    e["safety"] = json!(true);
                }
                e
            })
            .collect();
        let applied: serde_json::Map<String, Value> = self
            .seen
            .iter()
            .filter(|(_, v)| !v.is_empty())
            .map(|(k, v)| (if k == "system" { String::new() } else { k.clone() }, json!(v)))
            .collect();
        let newest: serde_json::Map<String, Value> = self
            .newest_at
            .iter()
            .filter(|(k, _)| *k != "system")
            .map(|(k, v)| (k.clone(), json!(rfc3339_ms(*v))))
            .collect();
        let mut wide = self.wide_history.clone();
        wide.sort_by(|a, b| (&a.key, &a.id).cmp(&(&b.key, &b.id)));
        let mut revoked = self.revoked.clone();
        revoked.sort();
        revoked.dedup();
        let mut out = json!({"cutEpoch": self.epoch, "cuts": cuts, "applied": applied, "newestAt": newest, "lapsed": self.lapsed,
            "wideHistory": wide.iter().map(|h| json!({"key": h.key, "id": h.id, "ageMs": h.age_ms, "logged": h.logged, "lasting": h.lasting})).collect::<Vec<_>>(),
            "usedLifts": self.used, "usedRestores": self.used_restores, "revoked": revoked, "timeFloor": self.time_floor});
        if self.forged_shown {
            let f = self.forged;
            out["forged"] = json!({"lease": f[0], "cut": f[1], "lift": f[2], "other": f[3]});
        }
        if self.revoked_until_shown {
            out["revokedNotAfter"] = json!(self.revoked_until);
        }
        if self.witness_certs_shown {
            let mut w = self.witness_certs.clone();
            w.sort_by(|a, b| a["certificate"]["serial"].as_str().cmp(&b["certificate"]["serial"].as_str()));
            out["witnessCertificates"] = Value::Array(w);
        }
        // The protocol 2 members, each only where the state carried it.
        let ring = |r: &RingItem| json!({"key": r.key, "id": r.id, "ageMs": r.age_ms});
        let mut cap_ring = self.cap_ring.clone();
        cap_ring.sort_by(|a, b| (&a.key, &a.id).cmp(&(&b.key, &b.id)));
        let mut held = self.held.clone();
        held.sort_by(|a, b| a.lift.cmp(&b.lift));
        let members = [
            json!(cap_ring.iter().map(ring).collect::<Vec<_>>()),
            self.unlogged_slot.as_ref().map_or(Value::Null, ring),
            json!(held
                .iter()
                .map(|h| {
                    let mut v =
                        json!({"lift": h.lift, "cut": h.cut, "key": h.key, "epoch": h.epoch, "ageMs": h.age_ms});
                    if h.wait() != COOLING_MS {
                        v["waitMs"] = json!(h.wait());
                    }
                    v
                })
                .collect::<Vec<_>>()),
            json!(self.policy_seen),
            json!(self.key_jobs),
        ];
        for ((name, shown), v) in PROTOCOL2_MEMBERS.iter().zip(self.protocol2_shown).zip(members) {
            if shown {
                out[*name] = v;
            }
        }
        // The protocol 3 members, likewise.
        let mut drills = self.drills.clone();
        drills.sort_unstable();
        let mut refunds = self.drill_refunds.clone();
        refunds.sort_unstable();
        let members = [
            json!(drills),
            json!(self.scratch_epoch),
            json!(self.policy_proven),
            json!(self.policy_proof_seen),
            json!(refunds),
        ];
        for ((name, shown), v) in PROTOCOL3_MEMBERS.iter().zip(self.protocol3_shown).zip(members) {
            if shown {
                out[*name] = v;
            }
        }
        out
    }

    /// A cut set from the canonical form of the test vectors (see
    /// [`CutSet::canonical`]); members it does not hold are ignored.
    pub fn from_canonical(v: &Value) -> CutSet {
        let strings = |v: &Value| -> Vec<String> {
            v.as_array()
                .map(|a| a.iter().filter_map(|x| x.as_str().map(ToString::to_string)).collect())
                .unwrap_or_default()
        };
        let mut s = CutSet { epoch: v["cutEpoch"].as_u64().unwrap_or(0), ..CutSet::default() };
        for c in v["cuts"].as_array().into_iter().flatten() {
            let role = c["role"].as_str().unwrap_or("");
            let system = role == "system";
            s.cuts.push(CutEntry {
                id: c["id"].as_str().unwrap_or("").into(),
                role: if role == "tripwire" { "command-center".into() } else { role.into() },
                key: c["signerKey"].as_str().unwrap_or("").into(),
                scope: c["scope"].as_str().unwrap_or("").into(),
                kind: c["kind"].as_str().unwrap_or("").into(),
                model: c
                    .get("model")
                    .filter(|m| m.is_object())
                    .map(|m| (m["id"].as_str().unwrap_or("").into(), m["version"].as_str().unwrap_or("").into())),
                use_: c["use"].as_str().map(Into::into),
                category: c["category"].as_str().unwrap_or("controlled").into(),
                broad: c["broad"] == true,
                wide: c["wide"] == true,
                trip: role == "tripwire",
                provisional_left_ms: (c["provisional"] == true)
                    .then(|| c["provisionalLeftMs"].as_u64().unwrap_or(PROVISIONAL_MS)),
                limit_provisional: c["limitProvisional"] == true,
                log_index: c["logIndex"].as_u64(),
                epoch: c["epoch"].as_u64().unwrap_or(0),
                confirmers: strings(&c["confirmers"]),
                age_ms: c["elapsedMs"].as_u64().unwrap_or(0),
                why: if system { c["why"].as_str().unwrap_or("").into() } else { String::new() },
                at: time_of(&c["at"]).unwrap_or(0),
                lift_key: String::new(),
                mark: c["mark"].as_str().unwrap_or("").into(),
                safety: c["safety"] == true,
            });
        }
        let ring = |r: &Value| RingItem {
            key: r["key"].as_str().unwrap_or("").into(),
            id: r["id"].as_str().unwrap_or("").into(),
            age_ms: r["ageMs"].as_u64().unwrap_or(0),
        };
        s.cap_ring = v["capRing"].as_array().into_iter().flatten().map(ring).collect();
        s.unlogged_slot = v.get("unloggedSlot").filter(|u| u.is_object()).map(ring);
        s.held = v["held"]
            .as_array()
            .into_iter()
            .flatten()
            .map(|h| HeldLift {
                lift: h["lift"].as_str().unwrap_or("").into(),
                cut: h["cut"].as_str().unwrap_or("").into(),
                key: h["key"].as_str().unwrap_or("").into(),
                epoch: h["epoch"].as_u64().unwrap_or(0),
                age_ms: h["ageMs"].as_u64().unwrap_or(0),
                wait_ms: h["waitMs"].as_u64().filter(|w| *w != COOLING_MS).unwrap_or(0),
                drill: false,
            })
            .collect();
        // A Core 0.11 state's `refundAgeMs` is read and ignored (rule 9.7).
        s.policy_seen = v["policySeen"] == true;
        s.drills = v["drills"].as_array().into_iter().flatten().filter_map(Value::as_u64).collect();
        s.drill_refunds = v["drillRefunds"].as_array().into_iter().flatten().filter_map(Value::as_u64).collect();
        s.scratch_epoch = v["scratchEpoch"].as_u64().unwrap_or(0);
        s.policy_proven = v["policyProven"].as_str().map(ToString::to_string);
        s.policy_proof_seen = v["policyProofSeen"] == true;
        for (shown, name) in s.protocol3_shown.iter_mut().zip(PROTOCOL3_MEMBERS) {
            *shown = v.get(name).is_some();
        }
        s.key_jobs = v["keyJobs"]
            .as_object()
            .into_iter()
            .flatten()
            .filter_map(|(k, j)| Some((k.clone(), j.as_str()?.to_string())))
            .collect();
        for (shown, name) in s.protocol2_shown.iter_mut().zip(PROTOCOL2_MEMBERS) {
            *shown = v.get(name).is_some();
        }
        for (k, ids) in v["applied"].as_object().into_iter().flatten() {
            s.seen.insert(if k.is_empty() { "system".into() } else { k.clone() }, strings(ids));
        }
        for (k, at) in v["newestAt"].as_object().into_iter().flatten() {
            s.newest_at.insert(k.clone(), time_of(at).unwrap_or(0));
        }
        s.lapsed = strings(&v["lapsed"]);
        s.used = strings(&v["usedLifts"]);
        s.used_restores = strings(&v["usedRestores"]);
        s.revoked = strings(&v["revoked"]);
        s.time_floor = v["timeFloor"].as_u64().unwrap_or(0);
        if let Some(r) = v.get("revokedNotAfter").and_then(Value::as_object) {
            s.revoked_until = r.iter().filter_map(|(k, t)| Some((k.clone(), t.as_str()?.to_string()))).collect();
            s.revoked_until_shown = true;
        }
        if let Some(w) = v.get("witnessCertificates").and_then(Value::as_array) {
            s.witness_certs.clone_from(w);
            s.witness_certs_shown = true;
        }
        if let Some(f) = v.get("forged").filter(|f| f.is_object()) {
            s.forged = [
                f["lease"].as_u64().unwrap_or(0),
                f["cut"].as_u64().unwrap_or(0),
                f["lift"].as_u64().unwrap_or(0),
                f["other"].as_u64().unwrap_or(0),
            ];
            s.forged_shown = true;
        }
        for w in v["wideHistory"].as_array().into_iter().flatten() {
            s.wide_history.push(WideItem {
                key: w["key"].as_str().unwrap_or("").into(),
                id: w["id"].as_str().unwrap_or("").into(),
                age_ms: w["ageMs"].as_u64().unwrap_or(0),
                logged: w["logged"] == true,
                lasting: w["lasting"] == true,
            });
        }
        s
    }
}

/// An RFC 3339 time with milliseconds when it has any.
fn rfc3339_ms(ms: u64) -> String {
    let base = crate::time::rfc3339(ms);
    if ms % 1000 == 0 {
        base
    } else {
        format!("{}.{:03}Z", &base[..base.len() - 1], ms % 1000)
    }
}

/// The shortest written review that lets a new Command Center's lift key
/// lift a cut from before a move (7.4 rule 18), in UTF-8 bytes.
pub const MOVE_REVIEW_MIN_BYTES: usize = 200;
/// The longest, in UTF-8 bytes.
pub const MOVE_REVIEW_MAX_BYTES: usize = 4000;

/// True if the Lift carries its written review: `reviewText` of at least
/// [`MOVE_REVIEW_MIN_BYTES`] bytes naming the cut `cut_id`, with `review`
/// (the shape checks that `review` is its SHA-256).
fn review_names(wrapper: &Value, cut_id: &str) -> bool {
    let l = &wrapper["lift"];
    l.get("review").is_some()
        && l["reviewText"].as_str().is_some_and(|t| t.len() >= MOVE_REVIEW_MIN_BYTES && t.contains(cut_id))
}

/// The owner's part of a Lift: presence the caller checked, or
/// `ownerSignature` by `key` (an owner's own cut) or by a pinned owner key. A
/// signature that does not verify under a pinned owner key is a forgery.
fn owner_part(pins: &Pins, wrapper: &Value, owner_approved: bool, key: Option<&str>) -> Result<bool, Refusal> {
    if owner_approved {
        return Ok(true);
    }
    let Some(os) = wrapper["ownerSignature"].as_str() else { return Ok(false) };
    let keys: Vec<&str> = match key {
        Some(k) => alloc::vec![k],
        None => pins.owner_keys().collect(),
    };
    if keys.iter().any(|k| verify_typed(k, "lift", &wrapper["lift"], os)) {
        return Ok(true);
    }
    if keys.is_empty() {
        return Err(denied("ownerSignature, but no owner key is pinned"));
    }
    Err(forged("The owner's signature does not verify"))
}

// ---------------------------------------------------------------- approvals (HEART Command Center 1.0, Section 6.4)

/// The kinds of action a person approves (approval-action.schema.json).
pub const APPROVAL_TYPES: [&str; 6] = ["lift", "restore", "extend", "policy", "wide-cut", "key-holder"];
/// The roles of a `passkey` entry.
pub const PASSKEY_ROLES: [&str; 3] = ["owner", "operator", "key-holder"];

/// The fixed display template of a canonical action
/// (`schemas/1.1/approval-action.txt`): the trusted display shows exactly
/// this text. The Policy line is left out when the action has none.
pub const APPROVAL_TEMPLATE: &str = "HEART-CORTEX approval\nApprove: {type}\nSubject: {subject}\nScope: {scope}\nDevices: {devices}\nKind: {kind}\nWait before it acts: {wait} s\nPolicy: {policy}\nRequest: {request}\nProposed by: {proposer}\nCode: {code}\n";

/// A person whose approval verified: the salted account hash, the role of
/// its `passkey` entry, and whether it is this system's owner.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Person {
    /// `account`.
    pub account: String,
    /// `owner`, `operator` or `key-holder`.
    pub role: String,
    /// An owner approval by this system's owner (`card.brain.owner`).
    pub owner: bool,
}

/// True if `s` is a subject of a canonical action: 1 to 200 of
/// `A-Z a-z 0-9 . _ : @ / -`, so no requester text reaches the display.
fn subject_ok(s: &str) -> bool {
    (1..=200).contains(&s.len()) && s.bytes().all(|c| c.is_ascii_alphanumeric() || b"._:@/-".contains(&c))
}

/// Checks a canonical action (approval-action.schema.json): `{type,
/// subject, scope, devices, kind, wait, policy?, request, proposer}`.
/// `devices` lists 1 to 1,000 distinct device hashes, or names a scope.
///
/// # Errors
/// `400` for an action outside its form.
pub fn validate_action(a: &Value) -> Result<(), Refusal> {
    let bad = || Err(malformed("The approval's action is not in its form"));
    if !members(a, &["type", "subject", "scope", "devices", "kind", "wait", "request", "proposer"], &["policy"]) {
        return bad();
    }
    let scope_form = |v: &Value| v.as_str().is_some_and(|x| x.len() <= 200 && scope_valid(x));
    let devices_ok = match a["devices"].as_array() {
        Some(d) => {
            let mut seen: Vec<&str> = d.iter().filter_map(Value::as_str).collect();
            seen.sort_unstable();
            seen.dedup();
            (1..=1000).contains(&d.len()) && d.iter().all(hex64) && seen.len() == d.len()
        }
        None => scope_form(&a["devices"]),
    };
    let kind = a["kind"].as_str().unwrap_or("");
    let kind_ok = (1..=40).contains(&kind.len())
        && kind.as_bytes()[0].is_ascii_lowercase()
        && kind.bytes().all(|c| c.is_ascii_lowercase() || c == b'-');
    if !a["type"].as_str().is_some_and(|t| APPROVAL_TYPES.contains(&t))
        || !a["subject"].as_str().is_some_and(subject_ok)
        || !scope_form(&a["scope"])
        || !devices_ok
        || !kind_ok
        || !a["wait"].as_u64().is_some_and(|w| w <= 30 * 86_400)
        || a.get("policy").is_some_and(|p| !hex64(p))
        || !a["request"].as_str().is_some_and(is_uuid)
        || !hex64(&a["proposer"])
    {
        return bad();
    }
    Ok(())
}

/// The digest of a canonical action: SHA-256 of `"HEART-v1/approval"`, a
/// zero byte and its RFC 8785 JSON. The WebAuthn challenge of every switch
/// approval (HEART Command Center 1.0, Section 6.4 rule 5).
pub fn action_digest(a: &Value) -> [u8; 32] {
    let mut h = Sha256::new();
    h.update(b"HEART-v1/approval\0");
    h.update(crate::jcs::to_string(a).as_bytes());
    h.finalize().into()
}

/// The trusted display's text for a canonical action, from the fixed
/// template [`APPROVAL_TEMPLATE`], with the digest's first 8 hex
/// characters as its code.
pub fn action_display(a: &Value) -> String {
    let code = hex(&action_digest(a));
    let devices = match a["devices"].as_array() {
        Some(d) => format!("{} listed", d.len()),
        None => format!("every device in {}", a["devices"].as_str().unwrap_or("")),
    };
    let s = |k: &str| a[k].as_str().unwrap_or("").to_string();
    let mut out = String::new();
    for line in APPROVAL_TEMPLATE.split_inclusive('\n') {
        if line.starts_with("Policy: ") && a.get("policy").is_none() {
            continue;
        }
        out.push_str(
            &line
                .replace("{type}", &s("type"))
                .replace("{subject}", &s("subject"))
                .replace("{scope}", &s("scope"))
                .replace("{devices}", &devices)
                .replace("{kind}", &s("kind"))
                .replace("{wait}", &a["wait"].as_u64().unwrap_or(0).to_string())
                .replace("{policy}", &s("policy"))
                .replace("{request}", &s("request"))
                .replace("{proposer}", &s("proposer"))
                .replace("{code}", &code[..8]),
        );
    }
    out
}

/// What a trusted display shows for a canonical action: `{digest,
/// challenge, code, display}`.
///
/// # Errors
/// `400` for an action outside its form.
pub fn approval_action(a: &Value) -> Result<Value, Refusal> {
    validate_action(a)?;
    let d = action_digest(a);
    let h = hex(&d);
    Ok(json!({"digest": h, "challenge": b64url(&d), "code": &h[..8], "display": action_display(a)}))
}

/// Canonical unpadded base64url.
fn b64url(b: &[u8]) -> String {
    crate::core_impl::b64url(b)
}

/// True if `s` is base64url text of 1 to 4,096 characters.
fn b64u_text(v: &Value) -> bool {
    v.as_str().is_some_and(|s| (1..=4096).contains(&s.len()) && b64_chars(s))
}

/// One approval under a root: a WebAuthn assertion (Ed25519, COSE -8, or
/// P-256, COSE -7, as the passkey entry's `alg` says) whose challenge is
/// `digest`, by a credential whose `passkey` entry is in the witnessed log.
/// Returns `(account, role, owner)`.
///
/// # Errors
/// `400` for a malformed approval, `403` for one that does not verify (an
/// error, never a forgery).
fn verify_approval(
    root: &RootPins,
    ap: &Value,
    digest: &[u8; 32],
) -> Result<(String, String, Option<String>), Refusal> {
    if !members(ap, &["credential", "authenticatorData", "clientDataJSON", "signature", "passkeyLog"], &[])
        || !b64u_text(&ap["credential"])
        || !b64u_text(&ap["authenticatorData"])
        || !b64u_text(&ap["clientDataJSON"])
    {
        return Err(malformed("An approval is not in its form"));
    }
    let auth = ap["authenticatorData"].as_str().and_then(unb64);
    let cdj = ap["clientDataJSON"].as_str().and_then(unb64);
    // 64 bytes for Ed25519; P-256's DER is 8 to 72. The form its key's kind
    // takes is checked with the signature: a signature not in it does not verify.
    let sig = ap["signature"].as_str().and_then(unb64).filter(|s| (8..=72).contains(&s.len()));
    let (Some(auth), Some(cdj), Some(sig)) = (auth, cdj, sig) else {
        return Err(malformed("An approval's data is not canonical base64url"));
    };
    if auth.len() < 37 {
        return Err(malformed("An approval's authenticatorData has under 37 bytes"));
    }
    let Some(cd) = core::str::from_utf8(&cdj).ok().and_then(|t| serde_json::from_str::<Value>(t).ok()) else {
        return Err(malformed("An approval's clientDataJSON is not JSON"));
    };
    if cd["type"] != "webauthn.get" {
        return Err(denied("The approval's clientDataJSON is not a webauthn.get"));
    }
    if cd["challenge"].as_str() != Some(b64url(digest).as_str()) {
        return Err(denied("The approval's challenge is not the digest of this action"));
    }
    if auth[32] & 0x05 != 0x05 {
        return Err(denied("The person was not present and verified"));
    }
    judge_inclusion(root, &ap["passkeyLog"])?;
    let e = &ap["passkeyLog"]["entry"];
    if e["kind"] != "passkey" || e["credential"] != ap["credential"] {
        return Err(denied("The approval's passkeyLog is not its credential's passkey entry"));
    }
    let alg = match e.get("alg").filter(|a| !a.is_null()) {
        None => None,
        Some(a) => Some(
            a.as_i64().filter(|a| matches!(a, -8 | -7)).ok_or_else(|| denied("The passkey entry's alg is -8 or -7"))?,
        ),
    };
    let public = e["publicKey"].as_str().and_then(unb64);
    let Some((kind, public)) = public.and_then(|k| passkey_key(alg, &k).map(|kind| (kind, k))) else {
        return Err(denied("The passkey entry's publicKey is not the raw key its alg names"));
    };
    let role = e["role"].as_str().filter(|r| PASSKEY_ROLES.contains(r));
    let (Some(role), true) = (role, hex64(&e["account"])) else {
        return Err(denied("The passkey entry's role or account"));
    };
    let mut msg = auth;
    msg.extend_from_slice(&Sha256::digest(&cdj));
    match verify_passkey(kind, &public, &msg, &sig) {
        Ok(()) => {}
        Err(PasskeyFail::Key) => return Err(denied("The passkey entry's publicKey is not a usable key")),
        // Not 64 bytes for Ed25519, not strict DER for P-256, or wrong.
        Err(PasskeyFail::Form | PasskeyFail::Signature) => {
            return Err(denied("The approval's signature does not verify"))
        }
    }
    Ok((
        e["account"].as_str().unwrap_or("").to_string(),
        role.to_string(),
        e["owner"].as_str().map(ToString::to_string),
    ))
}

/// Every approval verifies over this action's digest, and no two share an
/// account (HEART Command Center 1.0, Section 6.4 rules 5 and 7). Returns
/// the people who fill places (the proposer's own assertion fills none,
/// and is refused unless `proposer_ok`), the action, and whether the
/// proposer approved too. Without a root an approval is the Command
/// Center's word: it is not verified, and counts as one person at the
/// Command Center.
///
/// # Errors
/// `400` for malformed approvals or action, `403` for any that fail.
pub fn check_approvals<'a>(
    pins: &Pins,
    facts: &Facts,
    approvals: &Value,
    action: &'a Value,
    proposer_ok: bool,
) -> Result<(Vec<Person>, &'a Value, bool), Refusal> {
    let Some(list) = approvals.as_array().filter(|l| (1..=APPROVALS_MAX).contains(&l.len())) else {
        return Err(malformed("1 to 8 approvals"));
    };
    validate_action(action)?;
    let Some(root) = &pins.root else {
        if !list
            .iter()
            .all(|ap| members(ap, &["credential", "authenticatorData", "clientDataJSON", "signature"], &["passkeyLog"]))
        {
            return Err(malformed("An approval is not in its form"));
        }
        return Ok((
            alloc::vec![Person { account: String::new(), role: "operator".into(), owner: false }],
            action,
            false,
        ));
    };
    let digest = action_digest(action);
    let proposer = action["proposer"].as_str().unwrap_or("");
    let mut people: Vec<Person> = Vec::new();
    let mut by_proposer = false;
    for ap in list {
        let (account, role, owner) = verify_approval(root, ap, &digest)?;
        if people.iter().any(|p| p.account == account) || (by_proposer && account == proposer) {
            return Err(denied("Two approvals from one account"));
        }
        if account == proposer {
            if !proposer_ok {
                return Err(denied("An approval from the request's proposer"));
            }
            by_proposer = true;
            continue;
        }
        let is_owner = role == "owner" && owner.as_deref().is_some_and(|o| o == facts.owner && !facts.owner.is_empty());
        people.push(Person { account, role, owner: is_owner });
    }
    Ok((people, action, by_proposer))
}

// ---------------------------------------------------------------- the relay (HEART Command Center 1.0, Section 4.9)

/// What a relay checks once before it sends one switch message (`{kind:
/// "cut" | "lift", wrapper}`) to more than one device: well-formed by its
/// schema, and signed under a key the target devices pinned (`pins`, with
/// their `facts`), or one a valid root certificate names for that job. The
/// devices still judge everything else themselves.
///
/// # Errors
/// `400` for a malformed message, `403` for one no pinned or certified key
/// signed.
pub fn relay_verify(pins: &Pins, facts: &Facts, msg: &Value) -> Result<(), Refusal> {
    if !members(msg, &["kind", "wrapper"], &[]) || !matches!(msg["kind"].as_str(), Some("cut" | "lift")) {
        return Err(malformed("A relayed message is {kind: cut or lift, wrapper}"));
    }
    let w = &msg["wrapper"];
    let fresh_state = CutSet::default();
    if msg["kind"] == "cut" {
        CutSet::cut_shape(w)?;
        let s = &w["signal"];
        let at = time_of(&s["at"]).unwrap_or(0);
        let mut signers = fresh_state.cut_signers(pins, facts, w, at, 0)?;
        if let Some(named) = s["key"].as_str() {
            signers.retain(|c| same_key(&c.key, named));
        }
        let sig = w["signature"].as_str().unwrap_or("");
        return if signers.iter().any(|c| verify_typed(&c.key, "cut", s, sig)) {
            Ok(())
        } else {
            Err(denied("The cut does not verify under a pinned or certified key"))
        };
    }
    CutSet::lift_shape(w)?;
    let l = &w["lift"];
    if l["by"] == "root" {
        let r = &w["restore"];
        let ok = pins.root.as_ref().is_some_and(|root| {
            r.is_object() && verify_typed(&root.key, "restore", &r["restore"], r["signature"].as_str().unwrap_or(""))
        });
        return if ok { Ok(()) } else { Err(denied("The restore does not verify under the root key")) };
    }
    let mut keys: Vec<String> = Vec::new();
    if !pins.lift.is_empty() {
        keys.push(pins.lift.clone());
    }
    keys.extend(pins.authorities.iter().map(|a| a.key.clone()));
    if let (Some(cert), Some(root)) = (w.get("certificate"), pins.root.as_ref()) {
        keys.push(
            certify_for(root, cert, &["cut", "wide-cut", "lift"], time_of(&l["at"]).unwrap_or(0), 0, &[], facts)?.key,
        );
    }
    match w["signature"].as_str() {
        Some(sig) if keys.iter().any(|k| verify_typed(k, "lift", l, sig)) => Ok(()),
        _ => Err(denied("The Lift does not verify under a pinned or certified key")),
    }
}

/// What the reference relay did with one message.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Relayed {
    /// `200` sent; `400` or `403` dropped; `429` the source is blocked.
    pub status: u16,
    /// The devices it was sent to.
    pub sent: u64,
    /// The device checks it causes: one per device it was sent to.
    pub device_checks: u64,
    /// This source's failures in the last hour, this one included.
    pub failures: usize,
    /// The source is now blocked.
    pub blocked: bool,
}

/// The reference relay (HEART Command Center 1.0, Section 4.9): it checks a
/// message once ([`relay_verify`]) and sends it to all `devices` only when
/// it verifies. `failures` are the ages in ms of this source's earlier
/// failures, and `blocked_age` how long ago the source was blocked; a
/// failure counts for an hour, and the 10th in an hour blocks the source
/// for an hour. It charges no key: anyone can name one.
pub fn relay(
    pins: &Pins,
    facts: &Facts,
    devices: u64,
    msg: &Value,
    failures: &[u64],
    blocked_age: Option<u64>,
) -> Relayed {
    let recent = failures.iter().filter(|a| **a < 3_600_000).count();
    if blocked_age.is_some_and(|b| b < RELAY_BLOCK_MS) {
        return Relayed { status: 429, sent: 0, device_checks: 0, failures: recent, blocked: true };
    }
    match relay_verify(pins, facts, msg) {
        Ok(()) => Relayed { status: 200, sent: devices, device_checks: devices, failures: recent, blocked: false },
        Err(e) => Relayed {
            status: e.0,
            sent: 0,
            device_checks: 0,
            failures: recent + 1,
            blocked: recent + 1 >= RELAY_FAILURES,
        },
    }
}

/// A lease the judge accepted: its ID, how long it may be used on the
/// monotonic clock.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct LeaseOk {
    /// `lease`.
    pub id: String,
    /// The length counted from acceptance: `expiresAt - issuedAt`, never
    /// above `ceiling_ms` (rule 3; clamped, never refused for it).
    pub duration_ms: u64,
    /// It carries `policy` (rule 3.5).
    pub policy: bool,
    /// The policy ID its `policyProof` proved (rule 3.5).
    pub proven: Option<String>,
    /// It carries `fresh: true`: the store is erased (rule 24).
    pub fresh: bool,
}

/// The window of a certificate, `(notBefore, notAfter)` in ms.
pub fn certificate_window(cert: &Value) -> Option<(u64, u64)> {
    let c = &cert["certificate"];
    Some((c["notBefore"].as_str().and_then(parse_rfc3339)?, c["notAfter"].as_str().and_then(parse_rfc3339)?))
}

/// SHA-256 hex of the RFC 8785 JSON of `v`.
pub fn digest_hex(v: &Value) -> String {
    hex(&Sha256::digest(crate::jcs::to_string(v).as_bytes()))
}
