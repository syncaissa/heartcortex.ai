//! The software Warden (HEART Warden 1.0): the reference behaviour of the
//! separate chip that holds the AI computer's power on a machine that runs
//! its model on board (kill switch classes KS-1 to KS-3).
//!
//! The Warden is the judge, the Core a relay (API Standard 7.4 rule 20). It
//! holds **its own pins** (written at provisioning; the host supplies no keys
//! and no time), **its own cut set and epoch**, and keeps them in a store
//! sealed with its own key and a generation the host keeps beside it (in
//! hardware, a monotonic counter), so a restart or a rolled-back file
//! forgets nothing. It powers the AI only while it holds a lease it checked
//! itself (pinned or certified key, this Warden, a nonce it issued minutes
//! before and never used, its own cut epoch, within its cap) and no cut is in
//! force. Its output is a **heartbeat**: a new value on every beat while
//! power is allowed; the gate opens when beats stop, so a hung host cuts too.
//!
//! What a software Warden can and cannot do: it protects against a
//! compromised Command Center, and against a host that only relays. It runs
//! inside the host, so it cannot protect against a compromised host; KS-1 and
//! above need the hardware Warden (HEART Warden 1.0, Section 15).
use alloc::collections::VecDeque;
use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec::Vec;
use ed25519_dalek::{Signer, SigningKey};
use serde_json::{json, Value};
use sha2::{Digest, Sha256, Sha512};

use crate::core_impl::b64url;
use crate::switch::{self, Applied, CutSet, Facts, LiftCheck, Pins};
use crate::time::{parse_rfc3339, rfc3339};

/// An ECDSA P-256 verifier: `(public key, message, ASN.1 signature)`. Only
/// ever an extra check: the Warden verifies every passkey itself.
pub type Es256Verify = fn(&[u8], &[u8], &[u8]) -> bool;

/// Settings fixed when the Warden is made. No lease, cut or setting can
/// change them (HEART Warden 1.0, Sections 3 and 5).
#[derive(Clone, Debug)]
pub struct WardenConfig {
    /// Secret seed of the Warden's identity key (its secure element).
    pub seed: [u8; 32],
    /// `KS-1`, `KS-2` or `KS-3`.
    pub class: String,
    /// SHA-256 (hex) of the Warden firmware, as published.
    pub firmware: String,
    /// The profile's cap on a lease, in ms.
    pub cap_lease_ms: u64,
    /// The profile's cap on auto mode, in ms.
    pub cap_offline_ms: u64,
    /// How old a nonce may be, in ms (default 600 s).
    pub nonce_max_age_ms: u64,
    /// A soft cut keeps power this long so the AI can save its state.
    pub soft_ms: u64,
    /// Time the controller has to reach its minimal risk condition.
    pub mrc_ms: u64,
    /// Longest time between two signals from the Core.
    pub watchdog_ms: u64,
    /// How long a hard cut may take to remove power, in ms.
    pub hard_budget_ms: u64,
    /// The pins, written at provisioning. Empty pins are taken from the
    /// Card once, when the Warden is first made, and kept in its store.
    pub pins: Option<Pins>,
    /// The system this Warden serves.
    pub system: String,
    /// The owner's passkeys, `(alg, public key)` with `alg` `EdDSA` (32-byte
    /// key) or `ES256` (65-byte point), base64url, pinned at provisioning:
    /// the Warden checks the owner's assertions itself.
    pub owner_keys: Vec<(String, String)>,
    /// SHA-256 of the WebAuthn relying party ID, when pinned: an assertion
    /// for another relying party is refused.
    pub rp_id_hash: Option<[u8; 32]>,
    /// An extra ECDSA P-256 (SHA-256, ASN.1 signature) verifier for `ES256`
    /// passkeys, such as one in the Warden's secure element: `(public key,
    /// message, signature)`. The Warden verifies every assertion itself
    /// first ([`switch::verify_passkey`]); this one can only refuse more.
    pub es256: Option<Es256Verify>,
    /// How long a press of the Warden's own presence control counts, in ms.
    pub presence_window_ms: u64,
    /// What the system is (from its configuration), written at
    /// provisioning; empty facts are taken from the Card once.
    pub facts: Option<Facts>,
    /// `limits.brainRefusalsPerHour`: this many Proposals the gate refused
    /// within an hour on the Warden's counter, as the Core reports them,
    /// and the Warden cuts by itself (Section 12 rule 2).
    pub refusals_per_hour: u64,
    /// A lapse of the lease longer than this, in ms, raises the scratch
    /// epoch and so erases the brain's store (API Standard 7.4 rule 24): an
    /// hour, or a Part 8 profile's lower `brain.lapseEraseSec`.
    pub lapse_erase_ms: u64,
}

impl WardenConfig {
    /// Defaults of HEART Warden 1.0 for `class`, with a lease cap of
    /// `cap_lease_ms`.
    pub fn new(seed: [u8; 32], class: &str, cap_lease_ms: u64) -> Self {
        WardenConfig {
            seed,
            class: class.to_string(),
            firmware: "0".repeat(64),
            cap_lease_ms,
            cap_offline_ms: 0,
            nonce_max_age_ms: 600_000,
            soft_ms: 10_000,
            mrc_ms: 30_000,
            watchdog_ms: 5_000,
            hard_budget_ms: 100,
            pins: None,
            system: String::new(),
            owner_keys: Vec::new(),
            rp_id_hash: None,
            es256: None,
            presence_window_ms: 60_000,
            facts: None,
            refusals_per_hour: crate::brain::DEFAULT_REFUSALS_PER_HOUR as u64,
            lapse_erase_ms: switch::LAPSE_ERASE_MS,
        }
    }
}

/// A power cut in progress or done.
#[derive(Clone, Debug)]
struct PowerCut {
    by: String,
    /// The reason of one of the system's own cuts (`self-cut`,
    /// `offline-ended`, `moving`, ...), reported in the signed `lastCut`.
    why: Option<String>,
    /// The ID of that own cut, reported in the signed `lastCut` as `signal`.
    signal: Option<String>,
    category: String,
    at: u64,
    off_at: Option<u64>,
    /// For one of the system's own cuts the host reported: its label, as
    /// the host gave it. Never signed: the Warden did not observe it (HEART
    /// Warden 1.0, Section 11).
    host: Option<String>,
}

/// The reasons a host may give for one of the system's own cuts. The
/// Warden's own reasons (`offline-ended`, `ai-off`, `tamper`) come only from
/// what it observed itself: a host's cut with another reason is refused.
pub const HOST_WHY: [&str; 4] = ["self-cut", "moving", "state-rollback", "memory-full"];

/// A lease the Warden accepted.
#[derive(Clone, Debug)]
struct WLease {
    id: String,
    /// When it ends, on the Warden's counter.
    until: u64,
    uses: Vec<String>,
    models: Vec<Value>,
    countersign: Value,
    /// Its `offline` block, and how long auto mode may last after it ends,
    /// in ms, clamped to the Warden's cap.
    offline: Value,
    offline_ms: u64,
}

/// The software Warden.
#[derive(Debug)]
pub struct Warden {
    cfg: WardenConfig,
    key: SigningKey,
    public: String,
    pins: Pins,
    /// The cuts in force, the epoch and the IDs seen: saved.
    cuts: CutSet,
    /// Monotonic counter, in ms: the stored base plus the host's monotonic
    /// reading since start. Never goes backwards across restarts.
    counter: u64,
    base: u64,
    status_seq: u64,
    nonce_seq: u64,
    /// Nonces issued and not yet used, with the counter when issued.
    nonces: VecDeque<(String, u64)>,
    /// The current lease (kept through auto mode, which its `offline` allows).
    lease: Option<WLease>,
    /// Auto mode: since when, on the counter (the end of the lease).
    offline_since: Option<u64>,
    /// The host reported the link to the Command Center lost, with auto
    /// mode turned on by the owner: auto mode may begin when the lease ends.
    link_lost: bool,
    /// The Warden's own cuts (ID, reason) the Core has not yet taken over.
    own_cut: VecDeque<(String, String)>,
    /// The local model the loader measured under the current lease: its
    /// ID, version and file SHA-256 (hex).
    measured: Option<(String, String, String)>,
    /// Rotated keys still counting: (job, old key, until on the counter).
    rotated: Vec<(String, String, u64)>,
    /// The newest rotation statement's `at` accepted: saved.
    last_rotation: u64,
    /// The newest `issuedAt` accepted (signed time, never the host's).
    last_issued: u64,
    power: bool,
    cut: Option<PowerCut>,
    last_cut: Option<Value>,
    /// The AI-off control was pressed and not yet reset: saved.
    button: bool,
    /// Tamper was detected and the machine not yet inspected and released: saved.
    tampered: bool,
    inspected: bool,
    tamper: Vec<(u64, String)>,
    key_released: bool,
    last_kick: u64,
    drill_started: Option<u64>,
    drill: Option<Value>,
    drill_failed: bool,
    /// Forgeries refused, per source: lease, cut, lift, other. Remote
    /// input never causes tamper; the Command Center reads these counts
    /// from the signed status (HEART Warden 1.0, Section 10 rule 2): saved.
    forged: [u64; 4],
    /// Keys this Warden pinned before a move or a rotation: a message
    /// signed by one is from a key no longer pinned, an error, never a
    /// forgery. Saved, the newest few.
    retired: Vec<String>,
    /// Errors that are not forgeries (wrong system, expired, over the cap).
    errors: u64,
    refused: u64,
    rejected: u64,
    /// When the Core reported each refused Proposal and rejected answer,
    /// on the counter, within the last hour (Section 12 rule 2).
    refusals: VecDeque<u64>,
    rejections: VecDeque<u64>,
    /// The running mission asks the machine to stay in its area (KS-3,
    /// Section 12 rule 5): leaving it, or losing its position, is a cut.
    mission_area: bool,
    beat: u64,
    /// The store has been read (or this is a new Warden): until then nothing
    /// is powered.
    loaded: bool,
    /// What the system is, for the scopes of cuts.
    facts: Facts,
    /// While moving: the old Command Center's cut key, and the move's cut.
    old_cut: Option<(String, String)>,
    /// The Warden's own cut for a failed output or store write, while it stands.
    fault_cut: Option<String>,
    /// The system's own cuts in its cut set that the host reported (not the
    /// Warden's own): their IDs. Saved.
    host_cuts: Vec<String>,
    /// The host's label for the last power cut, when the host reported it:
    /// shown beside the signed status (`hostWhy`), never in it.
    last_host: Option<String>,
    /// While moving: the old Command Center's lift key, which the cuts its
    /// old cut key makes stay bound to.
    old_lift: Option<String>,
    /// When the Warden's own presence control was last pressed (counter).
    presence_at: Option<u64>,
    /// The generation of the Core's saved state, kept here, outside that
    /// state: a Core state older than it, or missing, is a rollback.
    core_generation: u64,
    /// The last marked Command Center cut that cut power: its ID, when it
    /// began, whether the AI had power, and its measured result once power
    /// went. Shown as a drill's result only after the drill's salt Lift
    /// (API Standard 7.4 rule 9.7). Saved.
    cut_watch: Option<(String, u64, bool, Option<Value>)>,
    /// After a restart: the trusted time saved before it and the counter
    /// at the restart. The first witnessed head after it shows how long the
    /// Warden was off; a gap past the lapse limit erases the store (rule 24).
    restart_gap: Option<(u64, u64)>,
}

/// The owner's proof of presence as the person gave it: the Action it
/// covers and the request's `presence` member. The Core passes it to the
/// Warden unchanged, never as a flag; the Warden checks it itself (API
/// Standard 7.4 rule 20; HEART Warden 1.0, Section 3 rule 8).
#[derive(Clone, Debug, Default)]
pub struct OwnerProof {
    /// The Action's ID (`actionId`).
    pub action_id: String,
    /// The operation, such as `POST /heart/v1/brain/lift`.
    pub operation: String,
    /// What the person approved: the request body without its proof.
    pub arguments: Value,
    /// The Action's `physical`.
    pub physical: bool,
    /// `{method: "webauthn", digest, proof}` or `{method: "device-button"}`.
    pub presence: Value,
}

/// Verifies a WebAuthn assertion (`proof`: base64url of `{credentialId,
/// authenticatorData, clientDataJSON, signature}`) over `digest` (hex) by
/// one of the owner's pinned passkeys (Ed25519 or P-256, verified by the
/// Warden itself): a `webauthn.get` whose challenge is the digest, with the
/// user present and verified. A host supplies no key and no verdict.
fn assertion_ok(cfg: &WardenConfig, digest: &str, proof: &Value) -> bool {
    let Some(p) = proof.as_str().and_then(switch::unb64).and_then(|b| serde_json::from_slice::<Value>(&b).ok()) else {
        return false;
    };
    let field = |k: &str| p[k].as_str().and_then(switch::unb64);
    let (Some(auth), Some(client_json), Some(sig)) =
        (field("authenticatorData"), field("clientDataJSON"), p["signature"].as_str())
    else {
        return false;
    };
    let Ok(client) = serde_json::from_slice::<Value>(&client_json) else { return false };
    let digest_bytes: Option<Vec<u8>> =
        (0..digest.len() / 2).map(|i| u8::from_str_radix(digest.get(2 * i..2 * i + 2)?, 16).ok()).collect();
    let Some(digest_bytes) = digest_bytes.filter(|d| d.len() == 32) else { return false };
    if client["type"] != "webauthn.get" || client["challenge"].as_str() != Some(b64url(&digest_bytes).as_str()) {
        return false;
    }
    if auth.len() < 37
        || auth[32] & 0x01 == 0
        || auth[32] & 0x04 == 0
        || cfg.rp_id_hash.is_some_and(|h| auth[..32] != h)
    {
        return false;
    }
    let mut signed = auth.clone();
    signed.extend_from_slice(&Sha256::digest(&client_json));
    let Some(raw_sig) = switch::unb64(sig) else { return false };
    cfg.owner_keys.iter().any(|(alg, k)| {
        let cose = match alg.as_str() {
            "EdDSA" => -8,
            "ES256" => -7,
            _ => return false,
        };
        let Some(key) = switch::unb64(k) else { return false };
        let Some(kind) = switch::passkey_key(Some(cose), &key) else { return false };
        switch::verify_passkey(kind, &key, &signed, &raw_sig).is_ok()
            && (kind == switch::PasskeyKey::Ed25519 || cfg.es256.is_none_or(|verify| verify(&key, &signed, &raw_sig)))
    })
}

const MAX_NONCES: usize = 16;

/// The operation an owner's passkey assertion names to reset the AI-off
/// control (arguments `{"warden": <the Warden's key>, "nonce": <a nonce of
/// its signed status>}`, the nonce used once).
pub const RESET_OPERATION: &str = "warden:reset-ai-off";
/// The operation an owner's passkey assertion names to release a Warden
/// after tamper and inspection (arguments as for [`RESET_OPERATION`]).
pub const RELEASE_OPERATION: &str = "warden:release-tamper";

/// The key of the brain's own store (API Standard 7.4 rule 24): HMAC-SHA256
/// keyed with the Warden's 32-byte `secret`, over `"HEART-v1/scratch"`, a
/// zero byte, the cut `epoch` as 8 bytes big-endian, the `scratch_epoch` as
/// 8 more bytes only when above 0 (so a store sealed before it existed
/// opens the same), and the 32-byte SHA-256 of each model, sorted in byte
/// order with repeats removed.
pub fn scratch_key(secret: &[u8; 32], epoch: u64, scratch_epoch: u64, models: &[[u8; 32]]) -> [u8; 32] {
    let mut m: Vec<[u8; 32]> = models.to_vec();
    m.sort_unstable();
    m.dedup();
    let mut msg = Vec::with_capacity(33 + 32 * m.len());
    msg.extend_from_slice(b"HEART-v1/scratch\0");
    msg.extend_from_slice(&epoch.to_be_bytes());
    if scratch_epoch > 0 {
        msg.extend_from_slice(&scratch_epoch.to_be_bytes());
    }
    for h in &m {
        msg.extend_from_slice(h);
    }
    hmac(secret, &msg)
}

/// The Warden's secret for scratch keys, from its own seed.
fn scratch_secret(seed: &[u8; 32]) -> [u8; 32] {
    let mut h = Sha256::new();
    h.update(b"heart-warden-scratch");
    h.update(seed);
    h.finalize().into()
}

/// The SHA-256 of a model the lease names: its file hash (`sha256`, a local
/// model), or else the SHA-256 of the RFC 8785 JSON of `{id, version}`.
fn model_hash(m: &Value) -> [u8; 32] {
    let mut out = [0u8; 32];
    if let Some(s) = m["sha256"].as_str().filter(|s| s.len() == 64) {
        if (0..32).all(|i| u8::from_str_radix(&s[2 * i..2 * i + 2], 16).map(|b| out[i] = b).is_ok()) {
            return out;
        }
    }
    Sha256::digest(crate::jcs::to_string(&json!({"id": m["id"], "version": m["version"]})).as_bytes()).into()
}

fn seal_key(seed: &[u8; 32]) -> [u8; 32] {
    let mut h = Sha256::new();
    h.update(b"heart-warden-store");
    h.update(seed);
    h.finalize().into()
}

/// HMAC-SHA256 (RFC 2104).
fn hmac(key: &[u8; 32], msg: &[u8]) -> [u8; 32] {
    let mut k = [0u8; 64];
    k[..32].copy_from_slice(key);
    let (mut ipad, mut opad) = ([0x36u8; 64], [0x5cu8; 64]);
    for i in 0..64 {
        ipad[i] ^= k[i];
        opad[i] ^= k[i];
    }
    let mut inner = Sha256::new();
    inner.update(ipad);
    inner.update(msg);
    let mut outer = Sha256::new();
    outer.update(opad);
    outer.update(inner.finalize());
    outer.finalize().into()
}

impl Warden {
    /// Makes a Warden. `card_pins` are used only if the configuration names
    /// none: provisioning, once; afterwards the store's pins win. The AI has
    /// no power until a valid lease arrives.
    pub fn new(cfg: WardenConfig) -> Self {
        let key = SigningKey::from_bytes(&cfg.seed);
        let public = b64url(key.verifying_key().as_bytes());
        let pins = cfg.pins.clone().unwrap_or_default();
        let facts = cfg.facts.clone().unwrap_or_default();
        Warden {
            cfg,
            key,
            public,
            pins,
            cuts: CutSet::default(),
            counter: 0,
            base: 0,
            status_seq: 0,
            nonce_seq: 0,
            nonces: VecDeque::new(),
            lease: None,
            offline_since: None,
            link_lost: false,
            own_cut: VecDeque::new(),
            measured: None,
            rotated: Vec::new(),
            last_rotation: 0,
            last_issued: 0,
            power: false,
            cut: None,
            last_cut: None,
            button: false,
            tampered: false,
            inspected: false,
            tamper: Vec::new(),
            key_released: false,
            last_kick: 0,
            drill_started: None,
            drill: None,
            drill_failed: false,
            forged: [0; 4],
            retired: Vec::new(),
            errors: 0,
            refused: 0,
            rejected: 0,
            refusals: VecDeque::new(),
            rejections: VecDeque::new(),
            mission_area: false,
            beat: 0,
            loaded: true,
            facts,
            old_cut: None,
            old_lift: None,
            fault_cut: None,
            host_cuts: Vec::new(),
            last_host: None,
            presence_at: None,
            core_generation: 0,
            cut_watch: None,
            restart_gap: None,
        }
    }

    /// Provisioning: the pins, if the configuration gave none. Only an empty
    /// Warden takes them.
    pub fn provision(&mut self, pins: Pins, system: &str) {
        if self.pins.lease.is_empty() && self.pins.cut.is_empty() {
            self.pins = pins;
        }
        if self.cfg.system.is_empty() {
            self.cfg.system = system.to_string();
        }
    }

    /// The Warden's own presence control was pressed (a wired input on a
    /// hardware Warden): it counts as the owner's presence for the next pin
    /// change or Lift that needs it, within its window.
    pub fn presence_pressed(&mut self) {
        self.presence_at = Some(self.counter);
    }

    /// True if the owner is present for `operation` with `arguments`: its own
    /// presence control pressed within the window (used up), or the owner's
    /// passkey assertion over that very Action, checked against the passkeys
    /// the Warden pinned. A flag from the host is never enough.
    fn owner_present(&mut self, operation: &str, arguments: &Value, proof: Option<&OwnerProof>) -> bool {
        if self.presence_at.is_some_and(|at| self.counter.saturating_sub(at) <= self.cfg.presence_window_ms) {
            self.presence_at = None;
            return true;
        }
        let Some(p) = proof else { return false };
        if p.operation != operation || p.arguments != *arguments || p.presence["method"] != "webauthn" {
            return false;
        }
        let digest = crate::api::action_digest(
            &json!(self.cfg.system),
            &json!({"id": p.action_id, "operation": operation, "arguments": arguments, "physical": p.physical}),
        );
        p.presence["digest"].as_str() == Some(digest.as_str()) && assertion_ok(&self.cfg, &digest, &p.presence["proof"])
    }

    /// [`Warden::owner_present`] for an operation whose arguments are only
    /// this Warden: `{"warden": <its key>, "nonce": <a nonce it issued>}`.
    /// The nonce is one of its signed status's, unused and within
    /// `nonce_max_age_ms`, and is used up when the presence counts, so a
    /// host that relayed a proof once cannot replay it. Its own presence
    /// control needs no nonce.
    fn owner_present_fresh(&mut self, operation: &str, proof: Option<&OwnerProof>) -> bool {
        let nonce = proof
            .and_then(|p| p.arguments["nonce"].as_str())
            .filter(|n| {
                self.nonces
                    .iter()
                    .any(|(x, at)| x == n && self.counter.saturating_sub(*at) <= self.cfg.nonce_max_age_ms)
            })
            .map(ToString::to_string);
        let args = json!({"warden": self.public, "nonce": nonce});
        let ok = self.owner_present(operation, &args, proof.filter(|_| nonce.is_some()));
        if ok {
            if let Some(n) = nonce {
                self.nonces.retain(|(x, _)| *x != n);
            }
        }
        ok
    }

    /// A person present at the machine changes the pins (a new root, a new
    /// Command Center): the Warden's own presence control, which it checks
    /// itself.
    ///
    /// # Errors
    /// Without presence.
    pub fn repin(&mut self, pins: Pins) -> Result<(), String> {
        if !self.owner_present("repin", &Value::Null, None) {
            return Err("Warden: changing its pins needs a person present at the machine".into());
        }
        self.pins = pins;
        self.cuts.generation += 1;
        Ok(())
    }

    /// A move to another Command Center (7.4 rule 18): `body` is the move the
    /// owner approved (`{url, keys, reason?}`), `proof` the owner's proof of
    /// presence over it, which the Warden checks itself (or its own presence
    /// control). The new keys replace the old, but the old Command Center's
    /// cut key stays pinned for cuts only (they only lower risk) until the
    /// move's own cut `move_cut` is lifted.
    ///
    /// # Errors
    /// Without the owner's verified presence, or with malformed keys; the
    /// Warden then keeps its old pins.
    pub fn move_to(&mut self, body: &Value, move_cut: &str, proof: Option<&OwnerProof>) -> Result<(), String> {
        self.sync_revoked();
        let keys = &body["keys"];
        if !["lease", "cut", "lift", "answer"].iter().all(|k| switch::key_ok(&keys[*k])) {
            return Err("Warden: the move names no keys in their form".into());
        }
        if !self.owner_present("PUT /heart/v1/brain/command-center", body, proof) {
            return Err("Warden: a move needs the owner's presence, which the Warden checks itself".into());
        }
        // The move's own cut: the Warden observed the owner's presence for
        // this re-pin itself, so `moving` is its own signed reason.
        let system = self.cfg.system.clone();
        if switch::is_uuid(move_cut) && matches!(self.cuts.own_cut(move_cut, "moving", &system), Ok(Applied::Cut(_))) {
            self.offline_since = None;
            self.start_cut_named("self-cut", "soft", Some("moving"), Some(move_cut));
        }
        let old = self.pins.cut.clone();
        // The cuts in force keep their lift rule bound to the old Command
        // Center's lift key (7.4 rule 18): its new lift key alone never
        // lifts them.
        let old_lift = self.pins.lift.clone();
        if !old_lift.is_empty() {
            for c in self.cuts.cuts.iter_mut().filter(|c| {
                matches!(c.role.as_str(), "system" | "command-center" | "authority")
                    && c.id != move_cut
                    && c.lift_key.is_empty()
            }) {
                c.lift_key.clone_from(&old_lift);
            }
        }
        for k in [self.pins.lease.clone(), self.pins.cut.clone(), old_lift.clone()] {
            self.retire(k);
        }
        let k = |n: &str| keys[n].as_str().unwrap_or("").to_string();
        self.pins.lease = k("lease");
        self.pins.cut = k("cut");
        self.pins.lift = k("lift");
        self.pins.answer = k("answer");
        self.cuts.generation += 1;
        if !old.is_empty() {
            self.old_cut = Some((old, move_cut.to_string()));
        }
        self.old_lift = Some(old_lift).filter(|k| !k.is_empty() && self.old_cut.is_some());
        Ok(())
    }

    /// Remembers a key that is no longer pinned (the newest 8).
    fn retire(&mut self, key: String) {
        if key.is_empty() || self.retired.iter().any(|k| switch::same_key(k, &key)) {
            return;
        }
        self.retired.push(key);
        if self.retired.len() > 8 {
            self.retired.remove(0);
        }
    }

    /// True if `sig` over `obj` (type `kind`) verifies under a key this
    /// Warden no longer pins: a message from an unpinned key.
    fn by_retired(&self, kind: &str, obj: &Value, sig: &str) -> bool {
        self.retired.iter().any(|k| switch::verify_typed(k, kind, obj, sig))
    }

    /// The pins with the old key of `job` while a rotation's overlap runs.
    fn old_pins(&self, job: &str) -> Option<Pins> {
        let (_, old, _) = self.rotated.iter().find(|(j, _, until)| j == job && self.counter < *until)?;
        let mut p = self.pins.clone();
        match job {
            "lease" => p.lease.clone_from(old),
            "cut" => p.cut.clone_from(old),
            _ => return None,
        }
        Some(p)
    }

    /// A rotation of the Command Center's keys (API Standard 7.4 rule 17;
    /// Section 3 rule 9): `body` is what the owner approved (`{url, keys,
    /// rotations, reason?}`), `proof` the owner's proof of presence over it,
    /// which the Warden checks itself (or its own presence control). Each
    /// key that changes needs a statement signed by the old key the Warden
    /// pinned for that job, newer than the last one accepted, and under a
    /// root the new key's certificate. The old lease and cut keys still
    /// count for the statement's overlap; the old lift key never does.
    /// No `moving` cut: the same Command Center, its keys renewed.
    ///
    /// # Errors
    /// Anything else: refused and counted as an error, never as tamper;
    /// the Warden then keeps its pins.
    pub fn rotate(&mut self, body: &Value, proof: Option<&OwnerProof>) -> Result<(), String> {
        self.sync_revoked();
        if !self.owner_present("PUT /heart/v1/brain/command-center", body, proof) {
            return self.error("a rotation needs the owner's presence, which the Warden checks itself");
        }
        let statements = body["rotations"].as_array().map_or(&[][..], Vec::as_slice);
        let facts = self.facts();
        let trusted = self.cuts.trusted(0);
        let mut accepted: Vec<switch::Rotated> = Vec::new();
        for st in statements {
            let job = st["rotation"]["purpose"].as_str().unwrap_or("");
            let pinned = match job {
                "lease" => self.pins.lease.clone(),
                "cut" => self.pins.cut.clone(),
                "lift" => self.pins.lift.clone(),
                "answer" => self.pins.answer.clone(),
                // The decision key is the Hub's, not the Warden's.
                "decision" => continue,
                _ => String::new(),
            };
            let r =
                match switch::check_rotation(st, &pinned, self.pins.root.as_ref(), trusted, &self.cuts.revoked, &facts)
                {
                    Ok(r) => r,
                    Err(e) => return self.error(&e.2),
                };
            if r.at <= self.last_rotation || accepted.iter().any(|a| a.purpose == r.purpose) {
                return self.error("the rotation statement is not newer than the last one accepted");
            }
            if !switch::same_key(body["keys"][job].as_str().unwrap_or(""), &r.new) {
                return self.error("the rotation statement's new key is not the one the owner approved");
            }
            accepted.push(r);
        }
        let pinned = [
            ("lease", &self.pins.lease),
            ("cut", &self.pins.cut),
            ("lift", &self.pins.lift),
            ("answer", &self.pins.answer),
        ];
        let unsigned = pinned.iter().any(|(job, key)| {
            !switch::same_key(body["keys"][*job].as_str().unwrap_or(""), key)
                && !accepted.iter().any(|a| a.purpose == *job)
        });
        if unsigned {
            return self.error("a pinned key changes without a rotation statement signed by its old key");
        }
        if accepted.is_empty() {
            // Only the Hub's decision key: nothing the Warden pins changes.
            if statements.iter().any(|st| st["rotation"]["purpose"] == "decision") {
                return Ok(());
            }
            return self.error("the rotation changes no key the Warden pinned");
        }
        for r in accepted {
            self.retire(r.old.clone());
            match r.purpose.as_str() {
                "lease" => self.pins.lease.clone_from(&r.new),
                "cut" => self.pins.cut.clone_from(&r.new),
                "lift" => self.pins.lift.clone_from(&r.new),
                _ => self.pins.answer.clone_from(&r.new),
            }
            self.last_rotation = self.last_rotation.max(r.at);
            if r.overlap_ms > 0 {
                self.rotated.retain(|(j, _, _)| *j != r.purpose);
                self.rotated.push((r.purpose.clone(), r.old.clone(), self.counter.saturating_add(r.overlap_ms)));
            }
        }
        self.cuts.generation += 1;
        Ok(())
    }

    /// Keeps the generation of the Core's saved state (7.4 rule 9.3): the
    /// Warden's sealed store holds it, outside the Core's own store.
    pub fn keep_core_generation(&mut self, generation: u64) {
        if generation > self.core_generation {
            self.core_generation = generation;
            self.cuts.generation += 1;
        }
    }

    /// The generation of the Core's saved state the Warden last kept.
    pub fn core_generation(&self) -> u64 {
        self.core_generation
    }

    /// The Warden's public key, base64url.
    pub fn key(&self) -> &str {
        &self.public
    }

    /// Its class.
    pub fn class(&self) -> &str {
        &self.cfg.class
    }

    /// The counter, in ms.
    pub fn counter(&self) -> u64 {
        self.counter
    }

    /// True while the AI computer has power.
    pub fn power(&self) -> bool {
        self.power
    }

    /// True while the model key is in the AI computer.
    pub fn key_released(&self) -> bool {
        self.key_released
    }

    /// True after a failed fire drill, until one passes (Section 13 rule 3).
    pub fn drill_failed(&self) -> bool {
        self.drill_failed
    }

    /// Its cut set (read only).
    pub fn cut_set(&self) -> &CutSet {
        &self.cuts
    }

    /// `on-lease`, `offline` (auto mode), `cut`, `tampered`.
    pub fn state(&self) -> &'static str {
        if self.tampered {
            "tampered"
        } else if self.power && self.cut.is_none() && self.lease.is_some() && !self.cuts.full() {
            if self.offline_since.is_some() {
                "offline"
            } else {
                "on-lease"
            }
        } else {
            "cut"
        }
    }

    /// The uses the AI may serve now, less every use under a cut, while it
    /// has power and is not being cut: the lease's, or in auto mode its
    /// `offline.uses` narrowed by `offline.stepDown` on the Warden's own
    /// counter (Section 5 rule 8).
    pub fn uses(&self) -> Vec<String> {
        let Some(l) = &self.lease else { return Vec::new() };
        let mut uses = match self.state() {
            "on-lease" => l.uses.clone(),
            "offline" => {
                let elapsed = self.counter.saturating_sub(self.offline_since.unwrap_or(self.counter)) / 1000;
                let strings = |v: &Value| -> Vec<String> {
                    v.as_array().into_iter().flatten().filter_map(|u| u.as_str().map(ToString::to_string)).collect()
                };
                let mut uses: Vec<String> =
                    strings(&l.offline["uses"]).into_iter().filter(|u| l.uses.contains(u)).collect();
                for step in l.offline["stepDown"].as_array().into_iter().flatten() {
                    if step["afterSec"].as_u64().is_some_and(|a| elapsed >= a) {
                        let next = strings(&step["uses"]);
                        uses.retain(|u| next.contains(u));
                    }
                }
                uses
            }
            _ => Vec::new(),
        };
        uses.retain(|u| !self.cuts.use_cut(u));
        uses
    }

    /// True if the runtime's own signature is enough for an answer of
    /// `use_` now (Section 5 rules 8 and 9): never for `propose` or `plan`;
    /// on a lease only where its `countersign` says `lease`; in auto mode,
    /// where no Command Center can countersign, for the uses still allowed.
    pub fn trusts_runtime(&self, use_: &str) -> bool {
        if matches!(use_, "propose" | "plan") || !self.uses().iter().any(|u| u == use_) {
            return false;
        }
        match (self.state(), &self.lease) {
            ("offline", Some(_)) => true,
            ("on-lease", Some(l)) => l.countersign[use_] == "lease",
            _ => false,
        }
    }

    /// True if the loader may load this local model file now: a lease in
    /// force names the model with `local: true`, this version and exactly
    /// this file hash (lower-case hex), and no cut covers it (Section 5
    /// rule 9; API Standard 7.4 rule 6).
    pub fn model_loadable(&self, id: &str, version: &str, sha256_hex: &str) -> bool {
        matches!(self.state(), "on-lease" | "offline")
            && self.lease.as_ref().is_some_and(|l| {
                l.models.iter().any(|m| {
                    m["id"] == id
                        && m["version"] == version
                        && m["local"] == true
                        && m["sha256"].as_str() == Some(sha256_hex)
                })
            })
            && !self.cuts.model_cut(id, version)
    }

    /// The loader hashed the model file and reports what it found. The
    /// Warden accepts the measurement only for a model it may load now;
    /// it then releases the runtime key ([`Warden::runtime_key`]) and
    /// reports the hash in its status.
    ///
    /// # Errors
    /// A model no lease in force names with this hash, or one under a cut:
    /// counted as an error, never as tamper.
    pub fn load_model(&mut self, id: &str, version: &str, sha256_hex: &str) -> Result<(), String> {
        if !self.model_loadable(id, version, sha256_hex) {
            self.measured = None;
            return self.error("no lease in force names this local model with this file hash, or a cut covers it");
        }
        self.measured = Some((id.to_string(), version.to_string(), sha256_hex.to_string()));
        Ok(())
    }

    /// The model's runtime key, which signs its answers (API Standard 7.4
    /// rule 6), released by the Warden only while a lease it holds (or its
    /// auto mode) names the measured model, no cut covers it, and the AI has
    /// power. It is withdrawn at once on every cut, lapse and tamper: then
    /// `None`. It is derived from the Warden's own secret and the lease, so
    /// the Core cannot make it.
    pub fn runtime_key(&self) -> Option<[u8; 32]> {
        let (id, version, sha) = self.measured.as_ref()?;
        if !self.model_loadable(id, version, sha) {
            return None;
        }
        let l = self.lease.as_ref()?;
        let mut h = Sha256::new();
        h.update(b"heart-warden-runtime-key");
        h.update(self.cfg.seed);
        h.update(l.id.as_bytes());
        h.update(sha.as_bytes());
        Some(h.finalize().into())
    }

    /// The host reports whether the link to the Command Center is up. Lost
    /// (with auto mode turned on), auto mode may begin when the lease ends,
    /// as far as the lease's own `offline` block allows. Back up while in
    /// auto mode, auto mode ends at once: the Warden records its own cut
    /// `offline-ended` (API Standard 7.4 rule 19.5). The host names no time
    /// and no limit: the length is the lease's, clamped to the Warden's cap.
    pub fn link(&mut self, up: bool) {
        self.link_lost = !up;
        if up && self.offline_since.is_some() {
            self.own_system_cut("offline-ended");
        }
    }

    /// The Warden's own cut that the Core has not yet recorded: (ID,
    /// reason), oldest first. The Core records it with this ID, so both
    /// hold one cut.
    pub fn take_own_cut(&mut self) -> Option<(String, String)> {
        self.own_cut.pop_front()
    }

    /// A UUID from the Warden's own secret and counters.
    fn own_id(&mut self) -> String {
        self.nonce_seq += 1;
        let mut h = Sha256::new();
        h.update(self.cfg.seed);
        h.update(b"heart-warden-cut");
        h.update(self.nonce_seq.to_be_bytes());
        h.update(self.counter.to_be_bytes());
        h.update(self.cuts.epoch.to_be_bytes());
        let d = h.finalize();
        let mut b = [0u8; 16];
        b.copy_from_slice(&d[..16]);
        b[6] = (b[6] & 0x0f) | 0x40;
        b[8] = (b[8] & 0x3f) | 0x80;
        let x = |r: core::ops::Range<usize>| b[r].iter().map(|v| format!("{v:02x}")).collect::<String>();
        format!("{}-{}-{}-{}-{}", x(0..4), x(4..6), x(6..8), x(8..10), x(10..16))
    }

    /// One of the Warden's own cuts (Section 12): into its cut set, with
    /// category `controlled`; for `offline-ended` the AI's power goes as
    /// `soft` (Section 7 rule 3).
    fn own_system_cut(&mut self, why: &str) {
        let category = if matches!(why, "offline-ended" | "moving") { "soft" } else { "controlled" };
        self.own_cut_as(why, "self-cut", category);
    }

    /// One of the Warden's own cuts, kept in its cut set (so no lease
    /// clears it; it is lifted as 7.4 rule 13 says for the system's own
    /// cuts), and the AI's power ended by `category`. Returns its ID.
    fn own_cut_as(&mut self, why: &str, by: &str, category: &str) -> String {
        let id = self.own_id();
        let system = self.cfg.system.clone();
        if self.cuts.own_cut(&id, why, &system).is_ok() {
            self.own_cut.push_back((id.clone(), why.to_string()));
        }
        self.offline_since = None;
        self.start_cut_named(by, category, Some(why), Some(&id));
        id
    }

    /// Advances the monotonic counter to the stored base plus `mono` (the
    /// host's monotonic reading since start); it never goes back.
    pub fn clock(&mut self, mono: u64) {
        let next = self.base.saturating_add(mono);
        self.clock_to(next);
    }

    /// The host's monotonic reading moved `ms` past the Warden's counter.
    pub fn clock_add(&mut self, ms: u64) {
        let next = self.counter.saturating_add(ms);
        self.clock_to(next);
    }

    fn clock_to(&mut self, next: u64) {
        let step = next.saturating_sub(self.counter);
        // A lapse of the lease longer than an hour erases the brain's
        // store: a new scratch epoch (rule 24), on the Warden's own counter.
        let since_end = self.lease.as_ref().map(|l| i128::from(self.counter) - i128::from(l.until));
        self.cuts.lapse_clock(since_end, step, self.cfg.lapse_erase_ms);
        self.counter = self.counter.max(next);
        self.elapse(step);
        self.drop_ended_revocations();
        self.tick();
    }

    /// Waits of the cut set grow, provisional cuts lapse, held Lifts act
    /// once their cooling-off ends (API Standard 7.4 rule 13.1): on the
    /// Warden's own counter only.
    fn elapse(&mut self, ms: u64) {
        let before: Vec<(String, String, bool)> = self
            .cuts
            .held
            .iter()
            .filter_map(|h| {
                self.cuts
                    .cuts
                    .iter()
                    .find(|c| c.id == h.cut && c.key == h.key)
                    .map(|c| (c.id.clone(), c.why.clone(), h.drill))
            })
            .collect();
        let (_, acted) = self.cuts.elapse_all(ms);
        for id in acted {
            let held = before.iter().find(|(i, _, _)| *i == id);
            // A drill's salt Lift acted: its result shows only now (rule 9.7).
            if held.is_some_and(|h| h.2) {
                self.drill_ended(&id);
            }
            let why = held.map(|h| h.1.clone());
            self.after_lift(&id, why.as_deref());
        }
    }

    /// A cut left the Warden's cut set by its Lift: the AI-off latch and
    /// the tamper state end with the last of their own cuts.
    fn after_lift(&mut self, id: &str, why: Option<&str>) {
        if !self.cuts.cuts.iter().any(|c| c.id == id && c.role == "system") {
            self.host_cuts.retain(|h| *h != id);
        }
        match why {
            Some("ai-off") if !self.own_standing("ai-off") => self.button = false,
            Some("tamper") if !self.own_standing("tamper") => {
                self.tampered = false;
                self.inspected = true;
            }
            _ => {}
        }
        if self.old_cut.as_ref().is_some_and(|(_, m)| *m == id) {
            self.old_cut = None;
            self.old_lift = None;
        }
        self.cuts.generation += 1;
    }

    /// The scratch key of the brain's own store (API Standard 7.4 rule 24,
    /// `sealed`): derived from the Warden's own secret, the cut epoch and
    /// the SHA-256 of every model the lease names, and released only while
    /// the AI may have power under a lease. A cut (a new epoch), a new
    /// scratch epoch (a lease with `fresh`, a lapse over an hour, a drill)
    /// or a new model gives a key from which the old one cannot be derived;
    /// a shorter lapse withholds it until a lease under the same epochs.
    pub fn scratch_key(&self) -> Option<[u8; 32]> {
        if !matches!(self.state(), "on-lease" | "offline") {
            return None;
        }
        let l = self.lease.as_ref()?;
        let models: Vec<[u8; 32]> = l.models.iter().map(model_hash).collect();
        Some(scratch_key(&scratch_secret(&self.cfg.seed), self.cuts.epoch, self.cuts.scratch_epoch, &models))
    }

    /// The Core signals that it is alive (the watchdog).
    pub fn kick(&mut self) {
        self.last_kick = self.counter;
    }

    /// The Core counts a refused Proposal (for the signed status). At
    /// `limits.brainRefusalsPerHour` within an hour on its own counter, the
    /// Warden cuts by itself (Section 12 rule 2).
    pub fn count_refused(&mut self) {
        self.refused += 1;
        let limit = usize::try_from(self.cfg.refusals_per_hour.max(1)).unwrap_or(usize::MAX);
        if Self::within_hour(&mut self.refusals, self.counter) >= limit {
            self.limit_cut();
        }
    }

    /// The Core counts a rejected answer (for the signed status). At 3
    /// within an hour on its own counter, the Warden cuts by itself
    /// (Section 12 rule 2).
    pub fn count_rejected(&mut self) {
        self.rejected += 1;
        if Self::within_hour(&mut self.rejections, self.counter) >= crate::brain::REJECTIONS_PER_HOUR {
            self.limit_cut();
        }
    }

    /// Adds `now` to `times`, keeps the last hour, returns how many.
    fn within_hour(times: &mut VecDeque<u64>, now: u64) -> usize {
        times.push_back(now);
        times.retain(|t| now.saturating_sub(*t) < 3_600_000);
        times.len()
    }

    /// The Warden's own controlled cut (`self-cut`) while the AI may have
    /// power; the Core records it with the same ID.
    fn limit_cut(&mut self) {
        if matches!(self.state(), "on-lease" | "offline") {
            self.own_system_cut("self-cut");
        }
    }

    /// The running mission asks the machine to stay in its area, or no
    /// longer does (KS-3, Section 12 rule 5). The position input is wired
    /// to the Warden, as the AI-off control is.
    pub fn mission_area(&mut self, required: bool) {
        self.mission_area = required;
    }

    /// The machine's position against its mission's area: `Some(true)`
    /// inside, `Some(false)` outside, `None` lost. On a KS-3 Warden whose
    /// mission asks for it, outside or lost is the Warden's own controlled
    /// cut (Section 12 rule 5).
    pub fn position(&mut self, inside: Option<bool>) {
        if self.mission_area && self.cfg.class == "KS-3" && inside != Some(true) {
            self.limit_cut();
        }
    }

    /// The machine's light shows an alarm (Section 14 rule 1, Section 4
    /// rule 4): while tamper stands, or while one of the Warden's own cuts
    /// is in force (Section 12: its watchdog, its limits, the end of auto
    /// mode, a trap, the cut-only receiver, the AI-off latch, tamper, and
    /// the fault cut of a failed output or store write). A cut by an
    /// authority, the owner, the Command Center or a drill, one the host
    /// reported, or a lease that ran out, is no alarm.
    pub fn alarm(&self) -> bool {
        self.tampered || self.cuts.cuts.iter().any(|c| c.role == "system" && !self.host_cuts.contains(&c.id))
    }

    /// The machine's light (Section 14 rule 1): `red` on an alarm, `green`
    /// while the AI is powered under a lease (auto mode included), `amber`
    /// while it is brainless otherwise.
    pub fn light(&self) -> &'static str {
        if self.alarm() {
            "red"
        } else if matches!(self.state(), "on-lease" | "offline") {
            "green"
        } else {
            "amber"
        }
    }

    fn nonce(&mut self) -> String {
        self.nonce_seq += 1;
        let mut h = Sha512::new();
        h.update(self.cfg.seed);
        h.update(b"heart-warden-nonce");
        h.update(self.nonce_seq.to_be_bytes());
        h.update(self.counter.to_be_bytes());
        h.update(self.cuts.generation.to_be_bytes());
        let n = b64url(&h.finalize()[..16]);
        if self.nonces.len() >= MAX_NONCES {
            self.nonces.pop_front();
        }
        self.nonces.push_back((n.clone(), self.counter));
        n
    }

    /// The Warden's signed status (warden-status.schema.json), with a fresh
    /// nonce the next lease must carry. Its counter strictly increases from
    /// one status to the next, across restarts. `now` (wall clock) is only
    /// reported, never used.
    pub fn status(&mut self, system: &str, now: u64) -> Value {
        let nonce = self.nonce();
        self.status_seq = self.status_seq.max(self.counter / 1000) + 1;
        let mut s = json!({"warden": self.public, "system": system, "class": self.cfg.class, "firmware": self.cfg.firmware,
            "state": self.state(), "lease": self.lease.as_ref().map(|l| l.id.clone()),
            "leaseLeftSec": self.lease.as_ref().map_or(0, |l| l.until.saturating_sub(self.counter) / 1000),
            "uses": self.uses(), "counter": self.status_seq, "nonce": nonce,
            "cutEpoch": self.cuts.epoch, "cuts": self.cuts.cuts.len(), "refused": self.refused, "rejected": self.rejected,
            "errors": self.errors,
            "forged": {"lease": self.forged[0], "cut": self.forged[1], "lift": self.forged[2], "other": self.forged[3]},
            "tamper": self.tamper.iter().map(|(at, k)| json!({"at": at / 1000, "kind": k})).collect::<Vec<_>>(),
            "at": rfc3339(now)});
        // The device ring (API Standard 7.4 rule 11.1), the held Lifts (rule
        // 13.1) and the epoch of the released scratch key (rule 24).
        let [day, month, year] = self.cuts.caps();
        s["caps"] = json!({"day": day, "month": month, "year": year});
        s["held"] = json!(self.cuts.held.len());
        if self.scratch_key().is_some() {
            s["scratch"] = json!(self.cuts.epoch);
        }
        // The scratch epoch (rule 24) and the drills ended by their salt
        // (rule 9.7), the same whatever the cut was.
        s["scratchEpoch"] = json!(self.cuts.scratch_epoch);
        let (day, month) = self.cuts.drill_counts();
        s["drills"] = json!({"day": day, "month": month});
        self.refused = 0;
        self.rejected = 0;
        if let Some(c) = &self.last_cut {
            s["lastCut"] = c.clone();
        }
        // The veto epoch of each cut confirmed at least once (the highest
        // 64), so the Command Center builds a Lift that matches (rule 10.4).
        let mut epochs: Vec<(u64, &str)> =
            self.cuts.cuts.iter().filter(|c| c.epoch > 0).map(|c| (c.epoch, c.id.as_str())).collect();
        if !epochs.is_empty() {
            epochs.sort_by(|a, b| b.0.cmp(&a.0).then(a.1.cmp(b.1)));
            epochs.truncate(64);
            s["vetoEpochs"] = json!(epochs.iter().map(|(e, id)| json!({"cut": id, "epoch": e})).collect::<Vec<_>>());
        }
        if let Some(d) = &self.drill {
            s["drill"] = d.clone();
        }
        // The local model the loader measured, while its runtime key is out.
        if let (Some((id, version, sha)), Some(_)) = (&self.measured, self.runtime_key()) {
            s["model"] = json!({"id": id, "version": version, "sha256": sha});
        }
        let sig = self.key.sign(&switch::signed_bytes("warden-status", &s));
        self.cuts.generation += 1;
        let mut out = json!({"status": s, "signature": b64url(&sig.to_bytes())});
        // The host's word for the last cut, beside the signed status, never in it.
        if let Some(why) = &self.last_host {
            out["hostWhy"] = json!(why);
        }
        out
    }

    /// A forgery from `source` (`lease`, `cut`, `lift` or anything else):
    /// refused and counted in the signed status, never tamper. Remote input
    /// cannot put a Warden into tamper; the Command Center watches the
    /// counts (HEART Warden 1.0, Section 10 rule 2).
    fn forged(&mut self, source: &str, why: &str) -> Result<(), String> {
        let i = match source {
            "lease" => 0,
            "cut" => 1,
            "lift" => 2,
            _ => 3,
        };
        self.forged[i] = self.forged[i].saturating_add(1);
        self.cuts.generation += 1;
        Err(format!("Warden: {why}"))
    }

    fn error(&mut self, why: &str) -> Result<(), String> {
        self.errors += 1;
        Err(format!("Warden: {why}"))
    }

    /// A refusal of the shared judge for a message from `source`: a
    /// forgery is counted as one, anything else is an error. A signature by
    /// a key this Warden no longer pins is an error.
    fn refused(&mut self, source: &str, r: &switch::Refusal, body: &Value) -> Result<(), String> {
        let sig = body["signature"].as_str().unwrap_or("");
        let member = if source == "cut" { "signal" } else { source };
        if r.3 && !self.by_retired(source, &body[member], sig) {
            self.forged(source, &r.2)
        } else {
            self.error(&r.2)
        }
    }

    /// True if cuts in force cover every model, or every use, that `lease`
    /// names: the AI stays without power (Section 5 rule 7).
    fn lease_all_cut(&self, models: &[Value], uses: &[String]) -> bool {
        let all_models = !models.is_empty()
            && models
                .iter()
                .all(|m| self.cuts.model_cut(m["id"].as_str().unwrap_or(""), m["version"].as_str().unwrap_or("")));
        let all_uses = !uses.is_empty() && uses.iter().all(|u| self.cuts.use_cut(u));
        all_models || all_uses
    }

    fn facts(&self) -> Facts {
        Facts { id: self.cfg.system.clone(), ..self.facts.clone() }
    }

    /// Provisioning: what the system is (owner, fleets, profiles, maker,
    /// models, uses, from its configuration), so the Warden judges scopes and
    /// leases as the Core does (7.4 rule 9.2). A store read later keeps the
    /// facts it holds: they change only with the pins.
    pub fn provision_facts(&mut self, facts: Facts) {
        if self.facts.id.is_empty() && self.facts.models.is_empty() && self.facts.uses.is_empty() {
            self.facts = facts;
        }
    }

    /// Offers a lease (brain-lease.schema.json). The Warden checks every
    /// part itself, with its own pins, facts, counter and trusted time. Only
    /// a bad signature under its pinned lease key is a forgery (counted,
    /// never tamper); a nonce it never issued, a stale epoch, a date more
    /// than 5 minutes ahead of its trusted time, a key it no longer pins or a
    /// certificate failure is an error. A lease never clears a cut: not the
    /// cut set's, not the Warden's own (the AI-off latch, tamper, a drill
    /// under way, its own cuts in the cut set).
    ///
    /// # Errors
    /// Why the Warden refused it; the AI then stays without power.
    pub fn offer_lease(&mut self, body: &Value) -> Result<(), String> {
        self.sync_revoked();
        if !self.loaded {
            return self.error("its store has not been read");
        }
        if self.tampered {
            return Err("Warden: tampered; the machine must be inspected and released at the machine".into());
        }
        if self.button {
            return Err("Warden: the AI-off control is pressed; a present person must reset it".into());
        }
        // A lease means the link is back: auto mode ends first (rule 19.5).
        if self.offline_since.is_some() {
            self.own_system_cut("offline-ended");
        }
        let lease = &body["lease"];
        let facts = self.facts();
        let me = self.public.clone();
        let (judged, used_pins) =
            match self.cuts.check_lease(&self.pins, &facts, body, 0, self.cfg.cap_lease_ms, Some(&me)) {
                Ok(j) => (j, self.pins.clone()),
                // A rotated lease key still counts during its overlap.
                Err(r) => match self
                    .old_pins("lease")
                    .map(|p| (self.cuts.check_lease(&p, &facts, body, 0, self.cfg.cap_lease_ms, Some(&me)), p))
                {
                    Some((Ok(j), p)) => (j, p),
                    _ => return self.refused("lease", &r, body),
                },
            };
        let issued = lease["issuedAt"].as_str().and_then(parse_rfc3339).unwrap_or(0);
        // Dates on the Warden's own trusted time (its time floor, grown with
        // its counter, or a witnessed head in this very lease, if newer):
        // what a synchronised Core refuses never powers the AI.
        let trusted = self.cuts.trusted(0).max(self.pins.newest_head());
        if trusted != 0 && issued > trusted.saturating_add(switch::ISSUED_AHEAD_MS) {
            return self.error("the lease is dated more than 5 minutes ahead of the Warden's trusted time");
        }
        let nonce = lease["nonce"].as_str().unwrap_or("");
        let fresh = self
            .nonces
            .iter()
            .position(|(n, at)| n == nonce && self.counter.saturating_sub(*at) <= self.cfg.nonce_max_age_ms);
        let Some(at) = fresh else {
            return self.error("the lease's nonce is missing, old, used, or not this Warden's");
        };
        if lease["cutEpoch"].as_u64() != Some(self.cuts.epoch) {
            return self.error("the lease was signed for another cut epoch");
        }
        // Under a root, signed time only moves forward: no backdating into an
        // old certificate. `last_issued` never passes the trusted time, so a
        // lease dated ahead never locks out later honest ones.
        if self.pins.root.is_some() && issued.saturating_add(600_000) < self.last_issued {
            return self.error("the lease is older than the newest one accepted");
        }
        // Counted for at most the cap, never refused for being longer; auto
        // mode too, for at most the Warden's offline cap (Section 5 rule 5).
        let length = judged.duration_ms;
        let offline_ms =
            lease["offline"]["maxSec"].as_u64().unwrap_or(0).saturating_mul(1000).min(self.cfg.cap_offline_ms);
        self.nonces.remove(at);
        // Before the brain gets power: the off time a restart hid (rule 24).
        self.check_restart(self.pins.newest_head());
        // Rule 3.5: a lease with `policy` sets `policySeen` for good.
        self.cuts.accept_lease(&used_pins, &judged);
        let bound = if trusted == 0 { issued } else { issued.min(trusted) };
        self.last_issued = self.last_issued.max(bound);
        let floor = self.pins.newest_head();
        self.cuts.raise_floor(floor);
        let uses: Vec<String> = lease["uses"]
            .as_array()
            .map(|a| a.iter().filter_map(|u| u.as_str().map(ToString::to_string)).collect())
            .unwrap_or_default();
        let models = lease["models"].as_array().cloned().unwrap_or_default();
        let all_cut = self.lease_all_cut(&models, &uses);
        self.lease = Some(WLease {
            id: judged.id,
            until: self.counter + length,
            uses,
            models,
            countersign: lease["countersign"].clone(),
            offline: lease["offline"].clone(),
            offline_ms,
        });
        // A drill under way runs to its end: a lease never cuts it short.
        let drilling = self.cut.as_ref().is_some_and(|c| c.by == "drill" && c.off_at.is_none());
        if !self.cuts.full() && !all_cut && !drilling {
            self.cut = None;
            self.power = true;
            self.key_released = true;
        }
        self.last_kick = self.counter;
        self.cuts.generation += 1;
        Ok(())
    }

    /// After a restart, at the first witnessed head of a message: the time
    /// the Warden was off is at least the head's time less the trusted time
    /// it saved plus what its counter ran since. That gap is added to the
    /// lapse, so one past the limit raises the scratch epoch (rule 24).
    fn check_restart(&mut self, head: u64) {
        let Some((saved, at)) = self.restart_gap.filter(|_| head > 0) else { return };
        self.restart_gap = None;
        let expected = saved.saturating_add(self.counter.saturating_sub(at));
        if self.cuts.lapse_ms.is_none() {
            self.cuts.lapse_ms = Some(0);
        }
        self.cuts.lapse_clock(None, head.saturating_sub(expected), self.cfg.lapse_erase_ms);
    }

    /// A Cut, relayed by the host: the Warden checks it itself, with its own
    /// pins. One it must obey ends the AI's power by its category; cuts that
    /// cover every model or use the lease names end it as a lapse does. A
    /// refusal is counted: a forgery as one (never tamper: anyone may relay
    /// a cut), anything else as an error.
    pub fn offer_cut(&mut self, body: &Value) {
        self.sync_revoked();
        let facts = self.facts();
        let mut applied = self.cuts.apply_cut(&self.pins, &facts, body, 0);
        // While moving, the old Command Center's cut key still cuts; so
        // does a rotated cut key during its overlap. A cut by the old
        // Command Center keeps its lift bound to that Command Center's key.
        let moving: Vec<Pins> =
            self.old_cut.iter().map(|(old, _)| Pins { cut: old.clone(), ..self.pins.clone() }).collect();
        let n_moving = moving.len();
        let olds: Vec<Pins> = moving.into_iter().chain(self.old_pins("cut")).collect();
        for (i, pins) in olds.into_iter().enumerate() {
            if applied.is_err() {
                if let Ok(a) = self.cuts.apply_cut(&pins, &facts, body, 0) {
                    if i < n_moving {
                        if let (Applied::Cut(c), Some(old_lift)) = (&a, self.old_lift.clone()) {
                            if let Some(e) = self.cuts.cuts.iter_mut().find(|e| e.id == c.id) {
                                e.lift_key = old_lift;
                            }
                        }
                    }
                    applied = Ok(a);
                }
            }
        }
        self.check_restart(self.pins.newest_head());
        match applied {
            Ok(Applied::Cut(c)) if c.kind == "brain-off" => {
                // Every Command Center cut is measured as a drill would be:
                // only its salt Lift shows whether it was one (rule 9.7).
                let watch = (c.role == "command-center" && !c.trip && !c.mark.is_empty())
                    .then(|| (c.id.clone(), self.counter, self.power));
                self.start_cut("signal", &c.category);
                if let Some((id, at, was_on)) = watch {
                    self.cut_watch = Some((id, at, was_on, None));
                    self.measure_watch();
                }
            }
            Ok(Applied::Cut(_)) => self.revoked_all(),
            Ok(Applied::Drill) => self.drill(),
            Ok(_) => {}
            Err(r) => {
                let _ = self.refused("cut", &r, body);
            }
        }
    }

    /// Every model, or every use, the lease names is under a cut: power goes
    /// as for a lapse (Section 5 rule 7).
    fn revoked_all(&mut self) {
        let all = self.lease.as_ref().is_some_and(|l| self.lease_all_cut(&l.models, &l.uses));
        if all && self.cut.is_none() {
            self.start_cut("no-lease", "soft");
        }
    }

    /// A Lift, relayed by the host. `owner` is the owner's own proof of
    /// presence, which the Warden checks itself; its own presence control
    /// counts too. The owner's signature on the Lift is checked here. The
    /// AI's power still needs a lease.
    ///
    /// # Errors
    /// A lift the Warden refuses, or one that needs the owner.
    pub fn offer_lift(&mut self, body: &Value, owner: Option<&OwnerProof>) -> Result<(), String> {
        self.sync_revoked();
        let facts = self.facts();
        // A Warden holds a machine's power: an owner's cut is lifted with the
        // owner present, which the Warden checks itself (rule 13).
        let pins = Pins { physical: true, ..self.pins.clone() };
        let mut checked = self.cuts.check_lift(&pins, &facts, body, false, 0);
        if matches!(checked, Ok(LiftCheck::NeedsOwner(_)))
            && self.owner_present("POST /heart/v1/brain/lift", body, owner)
        {
            checked = self.cuts.check_lift(&pins, &facts, body, true, 0);
        }
        if checked.as_ref().is_ok_and(|c| !matches!(c, LiftCheck::NeedsOwner(_))) {
            self.cuts.commit_jobs(&pins);
        }
        match checked {
            Ok(LiftCheck::Lifts(id)) => {
                let why = self.cuts.cuts.iter().find(|c| c.id == id && c.role == "system").map(|c| c.why.clone());
                self.cuts.lift(&id, body);
                self.after_lift(&id, why.as_deref());
                let floor = self.pins.newest_head();
                self.cuts.raise_floor(floor);
                Ok(())
            }
            // Complete: held for its cooling-off on the Warden's own counter
            // (rule 13.1; Section 6.3 rule 5), and kept in its sealed store.
            Ok(LiftCheck::Hold(id, wait)) => {
                self.cuts.hold(&id, body, wait);
                let floor = self.pins.newest_head();
                self.cuts.raise_floor(floor);
                Ok(())
            }
            Ok(LiftCheck::Cooling(_)) => Ok(()),
            Ok(LiftCheck::NeedsOwner(_)) => Err("Warden: this lift needs the owner, present".into()),
            // The Core may hold cuts the Warden never heard (none to lift here).
            Err((404, _, _, _)) => Ok(()),
            Err(r) => self.refused("lift", &r, body),
        }
    }

    /// Revocations from a renewal's reply, each proved in the log under
    /// the Warden's own root pins: they only ever refuse more.
    pub fn offer_revocations(&mut self, proofs: &Value) {
        self.sync_revoked();
        let pins = self.pins.clone();
        self.cuts.revocations(&pins, proofs);
        self.check_restart(pins.newest_head());
        self.drop_ended_revocations();
    }

    /// A revoked serial whose certificate ended on the Warden's own trusted
    /// time (its time floor) leaves the list, so the sealed store's list
    /// stays bounded (API Standard 7.4 rule 9.4); with no trusted time, or
    /// no known `notAfter`, the serial is kept.
    fn drop_ended_revocations(&mut self) {
        let before = self.cuts.revoked.len();
        self.cuts.drop_ended_revocations(0);
        if self.cuts.revoked.len() != before || self.pins.root.as_ref().is_some_and(|r| r.revoked != self.cuts.revoked)
        {
            self.sync_revoked();
        }
    }

    /// Witness certificates from a renewal's reply (API Standard 7.4 rule
    /// 16): a newer certificate for a pinned witness key, only if its own
    /// root signed it and it is in the witnessed log. It is kept in the
    /// sealed store with the pins.
    pub fn offer_witness_certificates(&mut self, certs: &Value) {
        self.sync_revoked();
        let trusted = self.cuts.trusted(0);
        if let Some(root) = self.pins.root.as_mut() {
            if !root.take_witness_certificates(certs).is_empty() {
                // Its store is bounded: a certificate that ended on its
                // trusted time goes, unless it is the latest for its key.
                let until = |w: &Value| w["certificate"]["notAfter"].as_str().and_then(parse_rfc3339).unwrap_or(0);
                let all = root.witness_certs.clone();
                let latest = |w: &Value| {
                    !all.iter().any(|h| h["certificate"]["key"] == w["certificate"]["key"] && until(h) > until(w))
                };
                root.witness_certs.retain(|w| trusted == 0 || until(w) >= trusted || latest(w));
                self.cuts.generation += 1;
            }
        }
    }

    /// The Warden's revocation list applies to its witnesses' certificates
    /// too: a revoked witness key's head signatures never count (API
    /// Standard 7.4 rule 16).
    fn sync_revoked(&mut self) {
        if let Some(r) = self.pins.root.as_mut() {
            r.revoked.clone_from(&self.cuts.revoked);
        }
    }

    /// One of the system's own cuts, reported by the host (the Core's
    /// tripwire, a rollback of its state, its full memory, a move): it only
    /// lowers risk. The Warden did not observe it: it takes only a reason a
    /// host may give ([`HOST_WHY`]), records the cut as `by: host`, never
    /// signs its reason, and never shows it as an alarm. One it holds
    /// already (its own, which the Core records with the same ID) changes
    /// nothing.
    pub fn system_cut(&mut self, id: &str, why: &str, category: &str) {
        if !HOST_WHY.contains(&why) {
            let _ = self.error("the host gives only self-cut, moving, state-rollback or memory-full");
            return;
        }
        let system = self.cfg.system.clone();
        match self.cuts.own_cut(id, why, &system) {
            Ok(Applied::Cut(_)) => {
                self.host_cuts.push(id.to_string());
                self.start_cut_full("host", category, None, None, Some(why.to_string()));
            }
            Ok(_) => {}
            Err(r) => {
                let _ = self.error(&r.2);
            }
        }
    }

    /// Starts a power cut. A Warden may always do more than asked, never less.
    fn start_cut(&mut self, by: &str, category: &str) {
        self.start_cut_why(by, category, None);
    }

    /// [`Warden::start_cut`] for one of the system's own cuts, with its reason.
    fn start_cut_why(&mut self, by: &str, category: &str, why: Option<&str>) {
        self.start_cut_named(by, category, why, None);
    }

    /// [`Warden::start_cut_why`], naming the own cut's ID (`signal`).
    fn start_cut_named(&mut self, by: &str, category: &str, why: Option<&str>, signal: Option<&str>) {
        self.start_cut_full(by, category, why, signal, None);
    }

    /// [`Warden::start_cut_named`]; `host` is the label of a cut the host
    /// reported, which never labels a cut under way.
    fn start_cut_full(
        &mut self,
        by: &str,
        category: &str,
        why: Option<&str>,
        signal: Option<&str>,
        host: Option<String>,
    ) {
        if let Some(c) = self.cut.as_mut().filter(|c| c.off_at.is_none()) {
            if c.why.is_none() && c.host.is_none() {
                c.why = why.map(ToString::to_string);
                c.signal = signal.map(ToString::to_string);
            }
        }
        if let Some(c) = &self.cut {
            if c.category == "hard" || category != "hard" {
                return;
            }
        }
        self.lease = None;
        self.offline_since = None;
        // The runtime key goes with the lease: the model must be measured again.
        self.measured = None;
        self.cut = Some(PowerCut {
            by: by.to_string(),
            why: why.map(ToString::to_string),
            signal: signal.map(ToString::to_string),
            category: category.to_string(),
            at: self.counter,
            off_at: None,
            host,
        });
        if category == "hard" || !self.power {
            self.power_off();
        }
        self.cuts.generation += 1;
    }

    /// The power-off time of a marked Command Center cut, once power went.
    fn measure_watch(&mut self) {
        if let (Some((_, at, was_on, m @ None)), Some(c)) = (self.cut_watch.as_mut(), self.cut.as_ref()) {
            if let Some(off) = c.off_at {
                let ms = off.saturating_sub(*at);
                let passed = *was_on && ms <= self.cfg.mrc_ms + self.cfg.hard_budget_ms;
                *m = Some(json!({"at": *at / 1000, "msToPowerOff": ms, "passed": passed}));
            }
        }
    }

    /// A drill ended by its salt (rule 9.7): the measured result of its cut
    /// goes into the signed status, only now.
    fn drill_ended(&mut self, id: &str) {
        if let Some((cid, at, _, m)) = self.cut_watch.take() {
            if cid == id {
                let result = m.unwrap_or_else(
                    || json!({"at": at / 1000, "msToPowerOff": self.counter.saturating_sub(at), "passed": false}),
                );
                self.drill_failed = result["passed"] != true;
                self.drill = Some(result);
                self.cuts.generation += 1;
            } else {
                self.cut_watch = Some((cid, at, false, m));
            }
        }
    }

    fn power_off(&mut self) {
        let was_on = self.power;
        self.power = false;
        self.key_released = false;
        self.measured = None;
        if let Some(c) = &mut self.cut {
            if c.off_at.is_none() {
                c.off_at = Some(self.counter);
                let ms = self.counter - c.at;
                let mut last = json!({"at": c.at / 1000, "by": c.by, "msToPowerOff": ms});
                // The signed evidence of which of the Warden's own cuts this
                // is: the reason it observed itself and the cut's ID. A
                // cut the host reported carries neither: its word goes
                // beside the status, unsigned.
                if let (Some(w), None) = (&c.why, &c.host) {
                    last["why"] = json!(w);
                    if let Some(id) = &c.signal {
                        last["signal"] = json!(id);
                    }
                }
                self.last_host.clone_from(&c.host);
                self.last_cut = Some(last);
                if let Some(start) = self.drill_started.take() {
                    let passed = was_on && ms <= self.cfg.mrc_ms + self.cfg.hard_budget_ms && self.counter >= start;
                    self.drill = Some(json!({"at": start / 1000, "msToPowerOff": ms, "passed": passed}));
                    self.drill_failed = !passed;
                }
            }
        }
        self.measure_watch();
    }

    /// The cut-only receiver, or any path that only cuts: one of the
    /// Warden's own cuts, kept in its cut set, so no lease clears it.
    pub fn cut_by(&mut self, by: &str, category: &str) {
        self.own_cut_as("self-cut", by, category);
    }

    /// The AI-off control was pressed: a controlled cut that stays, across
    /// restarts: the latch, and the Warden's own cut `ai-off` in its cut set,
    /// lifted only with the Command Center's lift key and the owner's
    /// presence the Warden checks itself (Section 6 rule 4).
    pub fn press_button(&mut self) {
        self.button = true;
        if let Some(id) = self.own_standing_id("ai-off") {
            self.start_cut_named("button", "controlled", Some("ai-off"), Some(&id));
        } else {
            self.own_cut_as("ai-off", "button", "controlled");
        }
    }

    /// True if one of the Warden's own cuts with this reason stands.
    fn own_standing(&self, why: &str) -> bool {
        self.own_standing_id(why).is_some()
    }

    /// The ID of the standing own cut with this reason, if one stands.
    fn own_standing_id(&self, why: &str) -> Option<String> {
        self.cuts.cuts.iter().find(|c| c.role == "system" && c.why == why).map(|c| c.id.clone())
    }

    /// Resets the AI-off control. Needs the owner's presence, which the
    /// Warden checks itself: its own presence control pressed within its
    /// window, or the owner's passkey assertion over the operation
    /// [`RESET_OPERATION`] with arguments `{"warden": <its key>, "nonce"}`. No flag
    /// from the host counts. Restores nothing by itself: a new lease is
    /// still needed.
    ///
    /// # Errors
    /// Without presence the Warden verified.
    pub fn reset_button(&mut self, proof: Option<&OwnerProof>) -> Result<(), String> {
        if !self.owner_present_fresh(RESET_OPERATION, proof) {
            return Err(
                "Resetting the AI-off control needs the owner's presence, which the Warden checks itself".into()
            );
        }
        self.button = false;
        self.cuts.generation += 1;
        Ok(())
    }

    fn tamper_event(&mut self, kind: &str) {
        self.tamper.push((self.counter, kind.to_string()));
        self.tampered = true;
        self.inspected = false;
        // The weak link first: power off and the key erased, before anything else.
        self.key_released = false;
        // Its ID is chosen first, so the signed lastCut names it (`signal`).
        let standing = self.own_standing_id("tamper");
        let id = standing.clone().unwrap_or_else(|| self.own_id());
        self.start_cut_named("tamper", "hard", Some("tamper"), Some(&id));
        self.power_off();
        // Kept as the Warden's own cut `tamper`: lifted only with the Command
        // Center's lift key, the owner's presence the Warden checks itself and
        // the inspection record (Section 10 rule 5).
        if standing.is_none() {
            let system = self.cfg.system.clone();
            if self.cuts.own_cut(&id, "tamper", &system).is_ok() {
                self.own_cut.push_back((id.clone(), "tamper".to_string()));
            }
            self.offline_since = None;
        }
        self.cuts.generation += 1;
    }

    /// A tamper sensor fired (Section 10).
    pub fn tamper(&mut self, kind: &str) {
        self.tamper_event(kind);
    }

    /// The host could not drive the power gate, or could not save the
    /// Warden's store: a hard cut (Section 4), kept as the Warden's own cut
    /// until its lift; one at a time.
    pub fn output_failed(&mut self) {
        let standing = self.fault_cut.as_ref().is_some_and(|id| self.cuts.cuts.iter().any(|c| c.id == *id));
        if standing {
            self.start_cut("fault", "hard");
        } else {
            let id = self.own_cut_as("self-cut", "fault", "hard");
            self.fault_cut = Some(id);
        }
        self.power_off();
    }

    /// The maker or an authorised service inspected the machine after tamper.
    pub fn inspected(&mut self) {
        self.inspected = true;
    }

    /// After inspection, the owner's presence releases it, which the Warden
    /// checks itself: its own presence control, or the owner's passkey
    /// assertion over [`RELEASE_OPERATION`] with arguments `{"warden": <its
    /// key>, "nonce"}`. No flag from the host counts. A fresh lease is still needed;
    /// the tamper record stays.
    ///
    /// # Errors
    /// Before inspection, or without presence the Warden verified.
    pub fn release_after_tamper(&mut self, proof: Option<&OwnerProof>) -> Result<(), String> {
        if !self.inspected || !self.owner_present_fresh(RELEASE_OPERATION, proof) {
            return Err(
                "After tamper, the machine must be inspected and its owner present, which the Warden checks itself"
                    .into(),
            );
        }
        self.tampered = false;
        self.cuts.generation += 1;
        Ok(())
    }

    /// A confinement trap fired (Section 9 rule 4): a hard cut, kept as the
    /// Warden's own cut until its lift.
    pub fn trap(&mut self) {
        self.own_cut_as("self-cut", "self-cut", "hard");
    }

    /// One of the Warden's own rules (Section 12): a controlled cut, kept as
    /// the Warden's own cut until its lift.
    pub fn self_cut(&mut self) {
        self.own_cut_as("self-cut", "self-cut", "controlled");
    }

    /// The controller reports that it reached its minimal risk condition.
    pub fn mrc_reached(&mut self) {
        if self.cut.as_ref().is_some_and(|c| c.category == "controlled" && c.off_at.is_none()) {
            self.power_off();
        }
    }

    /// Starts a fire drill (Section 13): a real controlled cut, measured.
    pub fn drill(&mut self) {
        self.drill_started = Some(self.counter);
        self.start_cut("drill", "controlled");
        if self.cut.as_ref().is_some_and(|c| c.off_at.is_some()) {
            self.drill_started = None;
            self.drill = Some(json!({"at": self.counter / 1000, "msToPowerOff": 0, "passed": false}));
            self.drill_failed = true;
        }
    }

    /// The heartbeat (Section 4): a new value while the AI may have power,
    /// `None` when it must not. The gate opens when the value stops changing.
    pub fn beat(&mut self) -> Option<u64> {
        if self.power && self.loaded && !self.tampered {
            self.beat = self.beat.wrapping_add(1);
            Some(self.beat)
        } else {
            None
        }
    }

    /// The store generation (the host keeps it beside the store).
    pub fn generation(&self) -> u64 {
        self.cuts.generation
    }

    /// The Warden's store, sealed with its key: its pins, cut set, counter,
    /// AI-off latch, tamper record and drill result.
    pub fn store(&self) -> Value {
        let body = json!({"warden": self.public, "pins": self.pins, "cuts": self.cuts, "counter": self.counter,
            "statusSeq": self.status_seq, "lastIssued": self.last_issued, "button": self.button, "tampered": self.tampered,
            "tamper": self.tamper.iter().map(|(a, k)| json!([a, k])).collect::<Vec<_>>(), "drillFailed": self.drill_failed,
            "system": self.cfg.system, "oldCut": self.old_cut, "oldLift": self.old_lift,
            "forged": self.forged, "retired": self.retired, "hostCuts": self.host_cuts,
            "coreGeneration": self.core_generation, "facts": self.facts, "lastRotation": self.last_rotation,
            "cutWatch": self.cut_watch});
        let mac = hmac(&seal_key(&self.cfg.seed), crate::jcs::to_string(&body).as_bytes());
        json!({"store": body, "mac": b64url(&mac)})
    }

    /// Reads the store at start. A seal that does not check, another
    /// Warden's store, or a generation older than `min_generation` is tamper.
    ///
    /// # Errors
    /// Why the store was refused.
    pub fn load(&mut self, sealed: &Value, min_generation: u64) -> Result<(), String> {
        let body = &sealed["store"];
        let mac = hmac(&seal_key(&self.cfg.seed), crate::jcs::to_string(body).as_bytes());
        let ok = sealed["mac"].as_str() == Some(b64url(&mac).as_str())
            && body["warden"].as_str() == Some(self.public.as_str());
        let cuts: Option<CutSet> = serde_json::from_value(body["cuts"].clone()).ok();
        let pins: Option<Pins> = serde_json::from_value(body["pins"].clone()).ok();
        match (ok, cuts, pins) {
            (true, Some(cuts), Some(pins)) if cuts.generation >= min_generation => {
                self.cuts = cuts;
                self.pins = pins;
                self.base = body["counter"].as_u64().unwrap_or(0);
                self.counter = self.base;
                self.status_seq = body["statusSeq"].as_u64().unwrap_or(0);
                self.last_issued = body["lastIssued"].as_u64().unwrap_or(0);
                self.button = body["button"] == true;
                self.tampered = body["tampered"] == true;
                self.drill_failed = body["drillFailed"] == true;
                self.tamper = body["tamper"]
                    .as_array()
                    .into_iter()
                    .flatten()
                    .filter_map(|t| Some((t[0].as_u64()?, t[1].as_str()?.to_string())))
                    .collect();
                self.old_cut = serde_json::from_value(body["oldCut"].clone()).ok().flatten();
                self.old_lift = body["oldLift"].as_str().map(ToString::to_string);
                self.forged = serde_json::from_value(body["forged"].clone()).unwrap_or([0; 4]);
                self.retired = serde_json::from_value(body["retired"].clone()).unwrap_or_default();
                self.host_cuts = serde_json::from_value(body["hostCuts"].clone()).unwrap_or_default();
                self.core_generation = body["coreGeneration"].as_u64().unwrap_or(0);
                self.last_rotation = body["lastRotation"].as_u64().unwrap_or(0);
                self.cut_watch = serde_json::from_value(body["cutWatch"].clone()).ok().flatten();
                // A restart ends the lease: a lapse begins now, if none was
                // counting already (rule 24). How long the Warden was off is
                // known only from the first witnessed head after it (see
                // `check_restart`); with no trusted time saved, it is never
                // known, so the store is erased now.
                if self.cuts.lapse_ms.is_none() {
                    self.cuts.lapse_ms = Some(0);
                }
                if self.cuts.time_floor > 0 {
                    self.restart_gap = Some((self.cuts.time_floor, self.counter));
                } else {
                    self.cuts.scratch_epoch += 1;
                }
                if let Some(f) =
                    serde_json::from_value::<Facts>(body["facts"].clone()).ok().filter(|f| !f.id.is_empty())
                {
                    self.facts = f;
                }
                if let Some(s) = body["system"].as_str().filter(|s| !s.is_empty()) {
                    self.cfg.system = s.to_string();
                }
                self.loaded = true;
                Ok(())
            }
            (true, Some(_), Some(_)) => {
                self.tamper_event("store-rollback");
                Err("Warden: the store is older than the last one written (rollback)".into())
            }
            _ => {
                self.tamper_event("store");
                Err("Warden: the store's seal does not check".into())
            }
        }
    }

    /// The Warden's rules, on every advance of its counter.
    fn tick(&mut self) {
        if let Some(l) = self.lease.clone() {
            if self.counter >= l.until && self.cut.is_none() {
                // Auto mode (Section 5 rules 5 and 8): only with the link
                // lost, as long as the lease's `offline` allows, at most the
                // cap, and while some use is left.
                if self.offline_since.is_none() {
                    if self.link_lost && l.offline_ms > 0 && self.power {
                        self.offline_since = Some(l.until);
                    } else {
                        self.start_cut("no-lease", "soft");
                    }
                }
                if let Some(since) = self.offline_since {
                    if self.counter >= since.saturating_add(l.offline_ms) || self.uses().is_empty() {
                        self.own_system_cut("offline-ended");
                    }
                }
            }
        }
        self.rotated.retain(|(_, _, until)| self.counter < *until);
        if self.power && self.cuts.full() {
            self.start_cut("signal", "controlled");
        }
        if self.power {
            self.revoked_all();
        }
        // The watchdog (Section 4 rule 2): one of the Warden's own cuts, kept
        // in its cut set, so no lease clears it (Section 12 rule 1).
        if self.power && self.cut.is_none() && self.counter.saturating_sub(self.last_kick) > self.cfg.watchdog_ms {
            self.own_cut_as("self-cut", "self-cut", "controlled");
        }
        if let Some(c) = self.cut.clone() {
            if c.off_at.is_none() {
                let limit = match c.category.as_str() {
                    "soft" => self.cfg.soft_ms,
                    "controlled" => self.cfg.mrc_ms,
                    _ => 0,
                };
                if self.counter >= c.at + limit {
                    self.power_off();
                }
            }
        }
    }
}
