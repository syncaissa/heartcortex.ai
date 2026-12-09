//! The brain switch in the Core (API Standard 7.4, Core Standard 7.8).
//!
//! Three signed objects, one rule: the Core consults a brain only while it
//! holds a valid **Lease** and no **Cut** is in force for that model and use.
//! A Lease never removes a Cut; only a **Lift** does, and only the one it
//! names (the checks are in [`crate::switch`], shared with the Warden).
//!
//! A lease answers one renewal: it echoes the fresh nonce the Core sent and
//! the Core's cut epoch, so a lease signed in advance, replayed, moved to
//! another machine, or signed before a cut is refused. It is counted on the
//! Core's monotonic clock. A cut is applied with no clock check at all, goes
//! into the saved cut set, and stays until its own Lift.
//!
//! When the brain may not run, the Core is brainless: waiting AI work is
//! cancelled, a brain Trial is undone, and everything a person approved or
//! adopted goes on.
use alloc::collections::VecDeque;
use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec::Vec;
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};

use crate::core_impl::{text, Core};
use crate::switch::{self, Applied, CutSet, Facts, LiftCheck, Pins};
use crate::time::{parse_rfc3339, rfc3339};

/// The uses a lease may name (common.schema.json `brainUse`).
pub const USES: [&str; 5] = ["explain", "serve", "propose", "plan", "chat"];
/// The longest lease accepted when the Card says nothing.
pub const DEFAULT_MAX_LEASE_SEC: u64 = 300;
/// The hard ceiling on a lease for a physical system, or KS-2 and KS-3.
pub const CEILING_PHYSICAL_SEC: u64 = 300;
/// The hard ceiling on a lease otherwise.
pub const CEILING_SEC: u64 = 3600;
/// The hard ceiling on auto mode.
pub const CEILING_OFFLINE_SEC: u64 = 24 * 3600;

/// At most this many local answers in one offline audit (HEART Command
/// Center 1.0, Section 3 rule 9).
pub const MAX_AUDIT_ENTRIES: usize = 100;

/// At most this many ended audits wait for the host; the oldest goes first.
const MAX_AUDITS: usize = 8;
/// The ceiling on auto mode for a system that names no Part 8 profile
/// (rule 19.2): a profile may set its own cap, never above the hard ceiling.
pub const CEILING_OFFLINE_NO_PROFILE_SEC: u64 = 3600;
/// The ceiling on auto mode for this Card (rule 19.2), in seconds: an
/// hour when the Card names no Part 8 profile this Core knows with an
/// offline ceiling; with the profiles `profiles` names, the strictest of
/// their ceilings, never above 24 hours ([`crate::profile::offline_ceiling_sec`]).
/// A `card.brain.offline.maxSec` above it is refused at start-up, never clamped.
pub fn offline_ceiling_sec(card: &Value) -> u64 {
    crate::profile::offline_ceiling_sec(card, &crate::profile::known())
}

/// A renewal's nonce is good this long.
pub const NONCE_MAX_AGE_MS: u64 = 600_000;
/// Refused Proposals in one hour before the Core cuts its own brain.
pub const DEFAULT_REFUSALS_PER_HOUR: usize = 10;
/// Rejected answers in one hour before the Core cuts its own brain.
pub const REJECTIONS_PER_HOUR: usize = 3;
const HOUR_MS: u64 = 3_600_000;
const MAX_REQUESTS: usize = 64;
const MAX_NONCES: usize = 16;
const MAX_PENDING: usize = 16;
/// The sources whose switch messages are counted at once (rule 15).
const MAX_SOURCES: usize = 64;
const MINUTE_MS: u64 = 60_000;
/// Without a monotonic clock from the host, a wall-clock step this large is
/// the most the cut clock advances at once (it may only run slow: safe).
const CUT_CLOCK_STEP_MS: u64 = 5_000;

/// What survives a restart.
#[derive(Clone, Debug, Default, Serialize, Deserialize)]
#[serde(default)]
pub(crate) struct Saved {
    /// Why the Core is brainless, when it is.
    pub why: Option<String>,
    /// Since when it is brainless, or leased.
    pub since: Option<String>,
    /// Every cut in force, the cut epoch, the IDs seen (7.4 rule 9.3).
    pub cuts: CutSet,
    /// Lifts that wait for the owner's proof of presence.
    pub pending: Vec<Value>,
    /// Auto mode: the owner turned it on, for at most this many seconds.
    pub offline_enabled: bool,
    pub offline_max_sec: u64,
    /// Answers rejected since start.
    pub rejected: u64,
    /// Times of refused Proposals and rejected answers, for the self-cut.
    pub refusals: VecDeque<u64>,
    pub rejections: VecDeque<u64>,
    /// Counts sent with the next renewal.
    pub refused_since_renewal: u64,
    pub rejected_since_renewal: u64,
    /// The Command Center pinned through the API: `{"url", "keys"}`.
    pub cc: Option<Value>,
    /// The Command Center the owner moved the system to: `{"url", "keys",
    /// "since", "cut"}`, until the Lift of the move's cut pins it.
    pub cc_next: Option<Value>,
    /// The category of the last cut: `soft`, `controlled` or `hard`.
    pub last_cut: Option<String>,
    /// The root this system pinned (`card.brain.root`), kept so that it is
    /// never removed or replaced while a wide cut is in force (rule 16).
    pub root: Option<Value>,
    /// The newest rotation statement's `at` accepted (rule 17), in ms: an
    /// older statement is never accepted again.
    pub last_rotation: u64,
    /// The record of the move the owner approved (rule 18), until a renewal
    /// carried it to the new Command Center: `{type: "move", system, cut,
    /// url, at}`. The host signs it with the identity key.
    pub move_record: Option<Value>,
}

/// The current lease, the requests sent under it, and the clocks. Never saved.
#[derive(Clone, Debug, Default)]
pub(crate) struct Live {
    pub lease: Option<Lease>,
    /// The lease the current one replaced: answers in flight under it still
    /// count until it would have ended (API Standard 7.4 rule 5).
    pub previous: Option<Lease>,
    /// (request digest, use) of requests sent under the current lease.
    pub requests: VecDeque<(String, String)>,
    /// The host could not reach the Command Center.
    pub link_down: bool,
    /// Auto mode began at this time (lease clock).
    pub offline_since: Option<u64>,
    /// The audit of the auto mode now running: the lease, when it began
    /// (wall time) and the local model's answers (at most 100).
    pub audit: Option<(String, u64, Vec<Value>)>,
    /// Audits of auto mode that ended, waiting for the host to sign them
    /// with the identity key and upload them (7.4 rule 19.5): oldest first.
    pub audits: VecDeque<Value>,
    /// Nonces sent in renewals and not yet used: (nonce, lease clock).
    pub nonces: VecDeque<(String, u64)>,
    /// Nonces a lease used: never used again (rule 3.1).
    pub used_nonces: VecDeque<String>,
    /// The lease clock, in ms: monotonic, from the host's monotonic source,
    /// or from forward steps of the wall clock. It only ends things early.
    pub mono: u64,
    /// The last host monotonic reading, once the host gives one.
    pub host_mono: Option<u64>,
    /// The last wall time seen, for systems without a monotonic source.
    pub last_wall: u64,
    /// Rotated Command Center keys still counting during their overlap
    /// (rule 17): (job, old key, until on the lease clock). Never saved: a
    /// restart ends every overlap.
    pub rotated: Vec<(String, String, u64)>,
    /// The seconds of cooling-off left on the Lift last judged, when it is
    /// held (rule 13.1): the `202` answer's `coolingSec`.
    pub cooling: Option<u64>,
    /// The switch messages each source sent in the last minute, on the
    /// lease clock (rule 15): the newest sources only.
    pub sources: VecDeque<(String, VecDeque<u64>)>,
}

/// A lease the Core checked and accepted.
#[derive(Clone, Debug)]
pub(crate) struct Lease {
    pub id: String,
    pub models: Vec<Value>,
    pub uses: Vec<String>,
    pub countersign: Value,
    /// Under a root: the key certified for `answer` that came with the lease.
    pub answer_key: Option<(String, u64, u64)>,
    pub offline: Value,
    /// When it was accepted and when it ends, on the lease clock.
    pub received: u64,
    pub until: u64,
}

/// Why a brain request was refused: HTTP status, problem code, explanation.
/// A forgery is a bad signature under a pinned key; every other refusal is an
/// error (API Standard 7.4 rule 20).
pub type Refused = switch::Refusal;

fn sha256_hex(text: &str) -> String {
    Sha256::digest(text.as_bytes()).iter().map(|b| format!("{b:02x}")).collect()
}

/// SHA-256, lower-case hex, of the RFC 8785 JSON of `v`.
pub fn digest(v: &Value) -> String {
    sha256_hex(&crate::jcs::to_string(v))
}

/// Decodes canonical, unpadded base64url. `None` if it is not.
pub(crate) fn unb64url(s: &str) -> Option<Vec<u8>> {
    switch::unb64(s)
}

/// Decodes canonical, unpadded base64url, for hosts checking configuration.
pub fn unb64url_public(s: &str) -> Option<Vec<u8>> {
    switch::unb64(s)
}

/// True only if `sig` (base64url) is a valid strict Ed25519 signature of the
/// raw bytes `msg` by `key` (base64url of 32 bytes). For objects of the
/// switch, use [`switch::verify_typed`], which adds the type prefix.
pub fn verify(key: &str, msg: &[u8], sig: &str) -> bool {
    switch::verify_raw(key, msg, sig)
}

fn same_model(a: &Value, b: &Value) -> bool {
    a["id"] == b["id"] && a["version"] == b["version"]
}

fn strings(v: &Value) -> Vec<String> {
    v.as_array().map(|a| a.iter().filter_map(|x| x.as_str().map(ToString::to_string)).collect()).unwrap_or_default()
}

fn keys_ok(keys: &Value) -> bool {
    ["lease", "cut", "lift", "answer"]
        .iter()
        .all(|k| keys[*k].as_str().is_some_and(|v| unb64url(v).is_some_and(|b| b.len() == 32)))
}

impl Core {
    /// True if this system has the `brain` module.
    pub(crate) fn brain_on(&self) -> bool {
        self.cfg.card["modules"].as_array().is_some_and(|m| m.iter().any(|x| x == "brain"))
    }

    /// The Command Center the system trusts: pinned through the API, or
    /// configured. `{"url", "keys"}`.
    fn cc_pinned(&self) -> Value {
        match &self.st.brain.cc {
            Some(cc) => cc.clone(),
            None => self.cfg.card.pointer("/brain/commandCenter").cloned().unwrap_or(Value::Null),
        }
    }

    /// Everything the Core's judge trusts (7.4 rules 1, 8 and 16).
    pub(crate) fn brain_pins(&self) -> Pins {
        let mut brain = self.cfg.card["brain"].clone();
        if !brain.is_object() {
            brain = json!({});
        }
        brain["commandCenter"] = self.cc_pinned();
        let mut pins = Pins::from_brain(&brain, self.restore_needs_owner());
        pins.physical = self.physical() || self.warden.is_some();
        pins.device_cap = self.device_cap();
        self.with_revoked(pins)
    }

    /// The per-system cap of cuts from others, where a claimed Part 8
    /// profile lowers it (API Standard 7.4 rule 11.1); `None`: the standard's.
    fn device_cap(&self) -> Option<[usize; 3]> {
        let cap = self.profiles.device_cap();
        (cap != switch::CAP_WINDOWS.map(|(_, n)| n)).then_some(cap)
    }

    /// The pins with the revoked serials this system holds, for its
    /// witnesses' certificates, and the witness certificates it took from
    /// renewal replies.
    fn with_revoked(&self, mut pins: Pins) -> Pins {
        if let Some(r) = pins.root.as_mut() {
            r.revoked.clone_from(&self.st.brain.cuts.revoked);
            for w in &self.st.brain.cuts.witness_certs {
                if !r.witness_certs.iter().any(|h| h["certificate"]["serial"] == w["certificate"]["serial"]) {
                    r.witness_certs.push(w.clone());
                }
            }
        }
        pins
    }

    /// Takes the newer witness certificates of a renewal reply (7.4 rule
    /// 16): only for a pinned witness key, signed by the root and logged.
    /// The Warden judges them with its own pins.
    /// Returns the ones the Core took.
    pub fn brain_witness_certificates(&mut self, certs: &Value) -> Vec<Value> {
        let mut pins = self.brain_pins();
        pins.forget_heads();
        let taken = pins.root.as_mut().map(|root| root.take_witness_certificates(certs)).unwrap_or_default();
        // The witnessed heads that counted raise the time floor.
        self.st.brain.cuts.raise_floor(pins.newest_head());
        if !taken.is_empty() {
            let cuts = &mut self.st.brain.cuts;
            cuts.witness_certs.extend(taken.iter().cloned());
            cuts.witness_certs_shown = true;
            cuts.generation += 1;
            self.record(
                "ai.brain.command-center-changed",
                "ai",
                "info",
                None,
                "Newer witness certificates, signed by the root and logged, were taken",
            );
            self.dirty = true;
        }
        if let Some(w) = self.warden.as_mut() {
            w.offer_witness_certificates(certs);
        }
        taken
    }

    /// The pins of the Command Center the owner is moving the system to.
    fn brain_pins_next(&self) -> Option<Pins> {
        let next = self.st.brain.cc_next.as_ref()?;
        let mut brain = self.cfg.card["brain"].clone();
        brain["commandCenter"] = json!({"url": next["url"], "keys": next["keys"]});
        let mut pins = Pins::from_brain(&brain, self.restore_needs_owner());
        pins.physical = self.physical() || self.warden.is_some();
        pins.device_cap = self.device_cap();
        Some(self.with_revoked(pins))
    }

    /// A rotated key of `job` still counting during its overlap (rule 17).
    fn rotated_key(&self, job: &str) -> Option<String> {
        let mono = self.brain.mono;
        self.brain.rotated.iter().find(|(j, _, until)| j == job && mono < *until).map(|(_, k, _)| k.clone())
    }

    /// The pins with the old key of `job` (`lease` or `cut`) during a
    /// rotation's overlap.
    fn brain_pins_old(&self, job: &str) -> Option<Pins> {
        let old = self.rotated_key(job)?;
        let mut p = self.brain_pins();
        match job {
            "lease" => p.lease = old,
            "cut" => p.cut = old,
            _ => return None,
        }
        Some(p)
    }

    /// What this system is, for matching the scope of a cut (7.4 rule 9.2):
    /// from its configuration alone.
    pub(crate) fn brain_facts(&self) -> Facts {
        Facts::from_card(&self.cfg.card)
    }

    /// The Warden key a lease must name: the system's Warden, or the one the
    /// Card states for class KS-1 to KS-3 (empty when none is known).
    fn lease_warden(&self) -> Option<String> {
        if let Some(w) = &self.warden {
            return Some(w.key().to_string());
        }
        let class = self.cfg.card.pointer("/brain/class").and_then(Value::as_str).unwrap_or("KS-0");
        let named = self.cfg.card.pointer("/brain/warden/key").and_then(Value::as_str);
        (class != "KS-0" || named.is_some()).then(|| named.unwrap_or("").to_string())
    }

    /// The wall clock for the checks that may use one (a broadcast's offer, a
    /// certificate's window, a restore's notAfter): 0 when it is not
    /// synchronised (rule 17: a trusted source set it since start, and it
    /// reads at or after the firmware's build time; never before 2020).
    fn trusted_wall(&self) -> u64 {
        if self.clock_unsynced() || self.now < 1_600_000_000_000 {
            0
        } else {
            self.now
        }
    }

    /// The host gives the Core its monotonic clock (ms since it started). The
    /// lease clock and the cut clock then follow it, never the wall clock.
    pub fn brain_clock(&mut self, mono_ms: u64) {
        let step = match self.brain.host_mono {
            Some(last) => mono_ms.saturating_sub(last),
            None => 0,
        };
        self.brain.host_mono = Some(mono_ms.max(self.brain.host_mono.unwrap_or(0)));
        self.brain.mono += step;
        self.cut_clock(step, step);
    }

    /// The host's monotonic clock moved `ms` past its last reading (see
    /// [`Core::brain_clock`]).
    pub fn brain_clock_add(&mut self, ms: u64) {
        if self.brain.host_mono.is_none() {
            self.brain_clock(0);
        }
        let last = self.brain.host_mono.unwrap_or(0);
        self.brain_clock(last.saturating_add(ms));
    }

    /// Without a monotonic source, the wall clock's forward steps advance
    /// the lease clock (a jump only ends a lease early) and, a few seconds at
    /// a time, the cut clock (so a jump never makes a wait pass early).
    fn advance_clocks(&mut self) {
        // A revoked serial whose certificate ended is dropped (rule 16).
        let wall = self.trusted_wall();
        self.st.brain.cuts.drop_ended_revocations(wall);
        let now = self.now;
        let step = now.saturating_sub(self.brain.last_wall);
        let first = self.brain.last_wall == 0;
        self.brain.last_wall = self.brain.last_wall.max(now);
        if first || self.brain.host_mono.is_some() {
            return;
        }
        self.brain.mono += step;
        self.cut_clock(step.min(CUT_CLOCK_STEP_MS), step);
    }

    /// The cut clock moved `step` and the lease clock `lease_step` (already
    /// added to the lease clock).
    fn cut_clock(&mut self, step: u64, lease_step: u64) {
        // A lapse of the lease longer than an hour (or a profile's lower
        // `brain.lapseEraseSec`) erases the brain's store: a new scratch
        // epoch, whatever the next lease says (rule 24).
        let since_end = self
            .brain
            .lease
            .as_ref()
            .map(|l| i128::from(self.brain.mono) - i128::from(lease_step) - i128::from(l.until));
        let limit = self.profiles.lapse_erase_ms();
        self.st.brain.cuts.lapse_clock(since_end, if since_end.is_some() { lease_step } else { step }, limit);
        // The Warden counts its waits on its own counter (warden_clock),
        // never on time the host or the Core hands it (7.4 rule 20).
        let (lapsed, lifted) = self.st.brain.cuts.elapse_all(step);
        if step > 0 {
            self.dirty = true;
        }
        for id in lapsed {
            self.record(
                "ai.brain.provisional-lapsed",
                "ai",
                "info",
                None,
                &format!("A cut lapsed 24 hours after it was heard ({id})"),
            );
        }
        // A held Lift acts once its cooling-off ends (rule 13.1). The lease is
        // not restored: the brain comes back only with a lease.
        for id in &lifted {
            self.record(
                "ai.brain.lifted",
                "ai",
                "info",
                None,
                &format!("A cut was lifted after its cooling-off ({id})"),
            );
        }
        if !lifted.is_empty() && self.brain_state() == "leased" {
            self.brain_back();
        }
    }

    /// Where the host renews the lease and asks the brain: the Command
    /// Center the system is moving to, until it is pinned, or the pinned one.
    pub fn command_center(&self) -> Option<String> {
        if let Some(n) = &self.st.brain.cc_next {
            return n["url"].as_str().map(ToString::to_string);
        }
        self.cc_pinned()["url"].as_str().map(ToString::to_string)
    }

    /// Checks `PUT /heart/v1/brain/command-center` (7.4 rule 18): `{url,
    /// keys: {lease, cut, lift, answer, decision?}, reason?}`; with
    /// `rotations` (rule 17), the same Command Center's keys renewed.
    pub(crate) fn command_center_check(&self, body: &Value) -> Result<(String, Value), crate::core_impl::Step> {
        let bad = |d: &str| Err(crate::api::fail(400, "invalid-request", d));
        if !crate::manage::only_keys(body, &["url", "keys", "reason", "rotations"]) {
            return bad("The body is {url, keys, reason, rotations}");
        }
        let Some(url) = body["url"].as_str().filter(|u| {
            (u.starts_with("https://") || u.starts_with("http://127.0.0.1:") || u.starts_with("http://127.0.0.1/"))
                && u.len() <= 512
                && !u.contains(char::is_whitespace)
        }) else {
            return bad("url is the Command Center's https address");
        };
        if !keys_ok(&body["keys"]) {
            return bad("keys holds the Command Center's lease, cut, lift and answer keys, each base64url of 32 bytes");
        }
        if body.get("reason").is_some_and(|r| !r.as_str().is_some_and(|r| r.len() <= 500)) {
            return bad("reason is text, at most 500 characters");
        }
        if let Some(r) = body.get("rotations") {
            // A rotation keeps the Command Center and renews some of its keys.
            if !r
                .as_array()
                .is_some_and(|a| (1..=switch::ROTATION_JOBS.len()).contains(&a.len()) && a.iter().all(Value::is_object))
            {
                return bad("rotations is a list of 1 to 5 rotation statements");
            }
            if self.cc_pinned()["url"].as_str() != Some(url) || self.st.brain.cc_next.is_some() {
                return bad("A rotation keeps the pinned Command Center's url; a move names no rotations");
            }
            let pinned = &self.cc_pinned()["keys"];
            if switch::ROTATION_JOBS
                .iter()
                .all(|j| body["keys"][*j].as_str().unwrap_or("") == pinned[*j].as_str().unwrap_or(""))
            {
                return Err(crate::api::fail(409, "conflict", "Those keys are already pinned"));
            }
        } else if switch::same_key(body["keys"]["lease"].as_str().unwrap_or(""), &self.brain_pins().lease) {
            return Err(crate::api::fail(409, "conflict", "Those keys are already pinned"));
        }
        Ok((url.to_string(), body["keys"].clone()))
    }

    /// The owner's proof of presence as the request carried it (`actionId`
    /// and `presence`), for the Warden to check itself; `None` without one.
    pub(crate) fn owner_proof(
        &self,
        req: &crate::core_impl::Request,
        operation: &str,
        arguments: &Value,
    ) -> Option<crate::warden::OwnerProof> {
        let raw: Value = serde_json::from_slice(&req.body).ok()?;
        let presence = raw.get("presence").filter(|p| p.is_object())?.clone();
        let action_id = raw["actionId"].as_str().map(ToString::to_string).or_else(|| self.current_action.clone())?;
        let physical = self.st.actions.get(&action_id).is_some_and(|a| a["physical"] == true);
        Some(crate::warden::OwnerProof {
            action_id,
            operation: operation.to_string(),
            arguments: arguments.clone(),
            physical,
            presence,
        })
    }

    /// `PUT /heart/v1/brain/command-center`, once allowed: the system pins
    /// the next keys and cuts its own brain (`moving`) until the new
    /// Command Center's Lift, approved by the owner where needed.
    pub(crate) fn put_command_center(
        &mut self,
        body: &Value,
        req: &crate::core_impl::Request,
    ) -> crate::core_impl::Step {
        if !self.brain_on() {
            return crate::api::fail(501, "not-implemented", "Not offered by this system");
        }
        if let Err(step) = self.move_gate("putBrainCommandCenter", body, req) {
            return step;
        }
        let (url, keys) = match self.command_center_check(body) {
            Ok(v) => v,
            Err(step) => return step,
        };
        if body.get("rotations").is_some() {
            return self.rotate_command_center(&url, &keys, body, req);
        }
        // The Warden re-pins only on the owner's presence, which it checks
        // itself (rule 18): it gets the proof as the owner gave it. Without
        // it the Warden keeps its pins, and the move does not happen.
        let cut = self.uuid();
        let proof = self.owner_proof(req, "PUT /heart/v1/brain/command-center", &crate::api::without_proof(body));
        if let Some(w) = self.warden.as_mut() {
            if let Err(e) = w.move_to(&crate::api::without_proof(body), &cut, proof.as_ref()) {
                self.record("ai.brain.refused", "ai", "warning", None, &format!("The Warden keeps its pins: {e}"));
                return crate::api::fail(
                    403,
                    "presence-invalid",
                    "The Warden checks the owner's presence itself, and did not find it: the move does not happen",
                );
            }
        }
        let _ = self.brain_own_cut_as(&cut, "moving", "soft");
        self.st.brain.cc_next = Some(json!({"url": url, "keys": keys, "since": rfc3339(self.now), "cut": cut}));
        // The owner approved this move in person: the record of it, which the
        // host signs with the identity key and the first renewal carries to
        // the new Command Center as the signed evidence of the move.
        self.st.brain.move_record =
            Some(json!({"type": "move", "system": self.system_id(), "cut": cut, "url": url, "at": rfc3339(self.now)}));
        self.record(
            "ai.brain.cut",
            "ai",
            "warning",
            None,
            "Moving to another Command Center: brainless until it lifts the move",
        );
        self.dirty = true;
        let msg = self.envelope("heart.brain", self.brain_view());
        self.reply(&msg, req.caller.clearance)
    }

    /// Checks the rotation statements of an approved rotation (7.4 rule 17)
    /// against the keys pinned now: every key that changes has a statement
    /// signed by its old key, newer than the last accepted, naming the new
    /// key the owner approved, and under a root the new key's certificate.
    fn rotation_check(&self, keys: &Value, statements: &[Value]) -> Result<Vec<switch::Rotated>, String> {
        let url = self.cc_pinned()["url"].as_str().unwrap_or("").to_string();
        // The owner's presence and the URL were checked on the way here.
        let body = json!({"url": url, "keys": keys, "rotations": statements});
        let wall = self.trusted_wall();
        self.brain_judge_rotation(&url, &body, self.st.brain.last_rotation, true, wall).map_err(|e| e.2)
    }

    /// Records a Command Center this system moved away from (7.4 rule 18):
    /// its `keys` are no longer pinned (a message signed by one is an
    /// error, never a forgery), and the cuts `cuts`, recorded under it, keep
    /// their Lift bound to its lift key.
    pub fn brain_moved_from(&mut self, keys: &Value, cuts: &[String]) {
        self.st.brain.cuts.moved_from(keys, cuts);
        self.dirty = true;
    }

    /// Judges a key rotation (7.4 rule 17) against the keys this system
    /// pins now, its root, its revocations and its trusted time (`now`,
    /// wall ms, 0 when not synchronised, with the time floor):
    /// [`switch::judge_rotation`]. `last_at` is the newest statement accepted
    /// before, `owner_present` the owner's approval in person.
    ///
    /// # Errors
    /// Why the rotation is refused: an error, never a forgery.
    pub fn brain_judge_rotation(
        &self,
        pinned_url: &str,
        body: &Value,
        last_at: u64,
        owner_present: bool,
        now: u64,
    ) -> Result<Vec<switch::Rotated>, Refused> {
        let pins = self.brain_pins();
        let facts = self.brain_facts();
        let trusted = self.st.brain.cuts.trusted(now);
        switch::judge_rotation(
            &self.cc_pinned()["keys"],
            pinned_url,
            body,
            last_at,
            owner_present,
            pins.root.as_ref(),
            trusted,
            &self.st.brain.cuts.revoked,
            &facts,
        )
    }

    /// A rotation of the pinned Command Center's keys (7.4 rule 17), once
    /// the owner approved it in person: the Warden checks it first with its
    /// own pins and presence check, then the Core. The old lease, cut and
    /// answer keys still count for the statement's overlap; no `moving`
    /// cut, since the Command Center stays. Anything else is refused and
    /// counted as an error, never as tamper.
    fn rotate_command_center(
        &mut self,
        url: &str,
        keys: &Value,
        body: &Value,
        req: &crate::core_impl::Request,
    ) -> crate::core_impl::Step {
        let approved = crate::api::without_proof(body);
        let statements = approved["rotations"].as_array().cloned().unwrap_or_default();
        // A key the body leaves out (the optional decision key) stays as pinned.
        let mut merged = self.cc_pinned()["keys"].clone();
        for (job, k) in keys.as_object().into_iter().flatten() {
            merged[job] = k.clone();
        }
        let keys = &merged;
        let checked = match self.rotation_check(keys, &statements) {
            Ok(c) => c,
            Err(e) => {
                if let Some(w) = self.warden.as_mut() {
                    // Relayed anyway: the Warden judges and counts it itself.
                    let _ = w.rotate(&approved, None);
                }
                self.record(
                    "ai.brain.refused",
                    "ai",
                    "warning",
                    None,
                    &format!("A key rotation was refused (error): {e}"),
                );
                return crate::api::fail(403, "signature-invalid", &format!("The rotation was refused: {e}"));
            }
        };
        let proof = self.owner_proof(req, "PUT /heart/v1/brain/command-center", &approved);
        if let Some(w) = self.warden.as_mut() {
            if let Err(e) = w.rotate(&approved, proof.as_ref()) {
                self.record("ai.brain.refused", "ai", "warning", None, &format!("The Warden keeps its pins: {e}"));
                return crate::api::fail(403, "signature-invalid", &format!("The Warden refused the rotation: {e}"));
            }
        }
        let mono = self.brain.mono;
        for r in &checked {
            self.st.brain.last_rotation = self.st.brain.last_rotation.max(r.at);
            self.brain.rotated.retain(|(j, _, _)| *j != r.purpose);
            if r.overlap_ms > 0 {
                self.brain.rotated.push((r.purpose.clone(), r.old.clone(), mono.saturating_add(r.overlap_ms)));
            }
        }
        let cc = json!({"url": url, "keys": keys});
        self.cfg.card["brain"]["commandCenter"] = cc.clone();
        self.st.brain.cc = Some(cc);
        let jobs: Vec<&str> = checked.iter().map(|r| r.purpose.as_str()).collect();
        self.record(
            "ai.brain.command-center-changed",
            "ai",
            "warning",
            None,
            &format!("Keys rotated by statements their old keys signed: {}", jobs.join(", ")),
        );
        self.dirty = true;
        let msg = self.envelope("heart.brain", self.brain_view());
        self.reply(&msg, req.caller.clearance)
    }

    /// After a restart: a Command Center pinned through the API is the
    /// one the Card shows.
    pub(crate) fn brain_restored(&mut self) {
        if let Some(cc) = self.st.brain.cc.clone() {
            self.cfg.card["brain"]["commandCenter"] = cc;
        }
        // Removing or replacing the root while a wide cut is in force is
        // refused (409 conflict, rule 16): the root pinned stays, so every
        // wide cut keeps the root that lifts it.
        let configured = self.cfg.card.pointer("/brain/root").filter(|r| r.is_object()).cloned();
        let pinned = self.st.brain.root.clone();
        let wide = self.st.brain.cuts.cuts.iter().any(|c| c.wide);
        match pinned {
            Some(old) if wide && configured.as_ref().is_none_or(|n| n["key"] != old["key"]) => {
                self.cfg.card["brain"]["root"] = old;
                self.record(
                    "ai.brain.refused",
                    "ai",
                    "warning",
                    None,
                    "409 conflict: the root is not removed or replaced while a wide cut is in force",
                );
            }
            _ => self.st.brain.root = configured,
        }
    }

    /// The root pinned now, saved with the state.
    pub(crate) fn brain_pin_root(&mut self) {
        self.st.brain.root = self.cfg.card.pointer("/brain/root").filter(|r| r.is_object()).cloned();
    }

    fn system_id(&self) -> String {
        self.cfg.card.pointer("/system/id").and_then(Value::as_str).unwrap_or("").to_string()
    }

    fn physical(&self) -> bool {
        self.capabilities().iter().any(|c| c["physical"] == true)
    }

    /// The Card's `brain.maxLeaseSec`, or where it names none the default:
    /// the claimed profiles' value when smaller than the standard's 300 s.
    pub(crate) fn card_lease_sec(&self) -> u64 {
        self.cfg
            .card
            .pointer("/brain/maxLeaseSec")
            .and_then(Value::as_u64)
            .unwrap_or_else(|| self.profiles.brain_lease_default_sec())
    }

    /// The longest lease, in ms: the Card's, never above the hard ceiling
    /// (7.4 rule 3).
    fn max_lease_ms(&self) -> u64 {
        let class = self.cfg.card.pointer("/brain/class").and_then(Value::as_str).unwrap_or("KS-0");
        let ceiling =
            if self.physical() || matches!(class, "KS-2" | "KS-3") { CEILING_PHYSICAL_SEC } else { CEILING_SEC };
        self.card_lease_sec().min(ceiling) * 1000
    }

    /// The owner must take part in lifting the system's own cuts and the
    /// Command Center's. Always for a system with any physical capability;
    /// otherwise as the Card says (default no).
    pub(crate) fn restore_needs_owner(&self) -> bool {
        self.physical() || self.cfg.card.pointer("/brain/restoreNeedsOwner").and_then(Value::as_bool).unwrap_or(false)
    }

    /// The auto-mode cap of the Card, in seconds (0: no auto mode), never
    /// above 24 hours, and never above an hour on a system that names no
    /// Part 8 profile (rule 19.2).
    pub(crate) fn offline_cap_sec(&self) -> u64 {
        self.cfg.card.pointer("/brain/offline/maxSec").and_then(Value::as_u64).unwrap_or(0).min(self.offline_ceiling)
    }

    fn lease_live(&self) -> bool {
        self.brain.lease.as_ref().is_some_and(|l| self.brain.mono >= l.received && self.brain.mono < l.until)
    }

    /// How long auto mode may last now, in ms.
    fn offline_ms(&self) -> u64 {
        let Some(l) = &self.brain.lease else { return 0 };
        if !self.brain_saved().offline_enabled {
            return 0;
        }
        let lease = l.offline["maxSec"].as_u64().unwrap_or(0);
        lease.min(self.brain_saved().offline_max_sec).min(self.offline_cap_sec()) * 1000
    }

    pub(crate) fn brain_saved(&self) -> &Saved {
        &self.st.brain
    }

    /// `leased`, `offline` or `brainless`. A cut of everything makes the
    /// system brainless whatever lease it holds.
    pub fn brain_state(&self) -> &'static str {
        // A cut of every model the lease names is a cut of everything (rule 7).
        // So is a cut of every use it names.
        let all_models_cut = self.brain.lease.as_ref().is_some_and(|l| {
            l.models.iter().all(|m| {
                self.st.brain.cuts.model_cut(m["id"].as_str().unwrap_or(""), m["version"].as_str().unwrap_or(""))
            }) || l.uses.iter().all(|u| self.st.brain.cuts.use_cut(u))
        });
        if self.st.brain.cuts.full() || all_models_cut {
            "brainless"
        } else if self.lease_live() {
            "leased"
        } else if self.brain.offline_since.is_some() {
            "offline"
        } else {
            "brainless"
        }
    }

    /// The uses allowed now: the lease's (or in auto mode the offline uses
    /// after step-down), less every use under a cut.
    pub(crate) fn brain_uses(&self) -> Vec<String> {
        let cuts = &self.st.brain.cuts;
        let mut uses = match (self.brain_state(), &self.brain.lease) {
            ("leased", Some(l)) => l.uses.clone(),
            ("offline", Some(l)) => {
                let since = self.brain.offline_since.unwrap_or(self.brain.mono);
                let elapsed = self.brain.mono.saturating_sub(since) / 1000;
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
        uses.retain(|u| !cuts.use_cut(u));
        uses
    }

    /// In auto mode, the name of the tighter offline envelopes the lease
    /// names (`offline.envelope`, 7.4 rule 19.4); `None` outside auto mode
    /// or when the lease names none.
    pub(crate) fn brain_offline_envelope(&self) -> Option<String> {
        if self.brain_state() != "offline" {
            return None;
        }
        self.brain.lease.as_ref().and_then(|l| l.offline["envelope"].as_str().map(str::to_string))
    }

    /// True if a brain may be consulted for `use_` now. Without the `brain`
    /// module this is always true: such a system has no Command Center.
    pub(crate) fn brain_allows(&self, use_: &str) -> bool {
        if !self.brain_on() {
            return true;
        }
        // With a Warden, only what the Warden allows now (Core Standard 7.8 rule 9).
        if let Some(w) = &self.warden {
            if !w.uses().iter().any(|u| u == use_) {
                return false;
            }
        }
        self.brain_uses().iter().any(|u| u == use_)
    }

    /// Records a request sent to a brain, so its answer can be matched.
    pub(crate) fn brain_sent(&mut self, request: &Value, use_: &str) {
        if !self.brain_on() {
            return;
        }
        if self.brain.requests.len() >= MAX_REQUESTS {
            self.brain.requests.pop_front();
        }
        self.brain.requests.push_back((digest(request), use_.to_string()));
    }

    /// Checks a brain answer before it is used (API Standard 7.4 rule 5).
    /// A rejected answer is recorded, counted, and may cut the brain.
    pub(crate) fn brain_check(&mut self, answer: &Value, use_: &str) -> Result<(), String> {
        if !self.brain_on() {
            return Ok(());
        }
        let checked = self.brain_check_inner(answer, use_);
        if let Err(why) = &checked {
            self.brain_rejected(why);
        }
        checked
    }

    /// The key the local model runtime signs its answers with (7.4 rule 6).
    /// On a system with a Warden only the Warden releases it, while it holds
    /// a valid lease (or its auto mode) naming the model the loader measured
    /// and no cut applies; the Core alone can never release it then. At
    /// KS-0 the Core releases it while a lease names a local model. The host
    /// hands it to the runtime, never to the brain's inputs.
    pub fn brain_runtime_key(&self) -> Option<[u8; 32]> {
        if let Some(w) = &self.warden {
            return w.runtime_key();
        }
        let l = self.brain.lease.as_ref()?;
        if !self.lease_live() && self.brain.offline_since.is_none() {
            return None;
        }
        if !l.models.iter().any(|m| m["local"] == true) {
            return None;
        }
        let mut h = Sha256::new();
        h.update(b"heart-runtime-key");
        h.update(self.seed_bytes());
        h.update(l.id.as_bytes());
        Some(h.finalize().into())
    }

    /// True if a local model file may be loaded: a lease names this model
    /// with exactly this file hash (7.4 rule 6). The host hashes the file.
    pub fn brain_model_loadable(&self, id: &str, version: &str, sha256_hex: &str) -> bool {
        if let Some(w) = &self.warden {
            return w.model_loadable(id, version, sha256_hex);
        }
        self.brain.lease.as_ref().is_some_and(|l| {
            l.models.iter().any(|m| {
                m["id"] == id
                    && m["version"] == version
                    && m["local"] == true
                    && m["sha256"].as_str() == Some(sha256_hex)
            })
        }) && !self.st.brain.cuts.model_cut(id, version)
    }

    /// The model loader hashed a local model file (`sha256_hex`, lower-case
    /// hex) and asks to load it (7.4 rule 6). On a system with a Warden the
    /// Warden takes the measurement, releases the runtime key, and reports
    /// the hash in its status; otherwise the Core checks the lease.
    ///
    /// # Errors
    /// No lease in force names this model with this hash, or a cut covers
    /// it: the model stays unloaded and no runtime key is released.
    pub fn brain_load_model(&mut self, id: &str, version: &str, sha256_hex: &str) -> Result<(), String> {
        let loadable = self.brain_model_loadable(id, version, sha256_hex);
        let r = match self.warden.as_mut() {
            Some(w) => w.load_model(id, version, sha256_hex),
            None if loadable => Ok(()),
            None => Err("no lease in force names this local model with this file hash, or a cut covers it".to_string()),
        };
        match &r {
            Ok(()) => self.record(
                "ai.brain.model-loaded",
                "ai",
                "info",
                None,
                &format!("The local model {id} {version} was measured and may run"),
            ),
            Err(e) => self.record(
                "ai.brain.refused",
                "ai",
                "warning",
                None,
                &format!("The local model {id} {version} stays unloaded: {e}"),
            ),
        };
        r
    }

    fn brain_check_inner(&mut self, answer: &Value, use_: &str) -> Result<(), String> {
        if !self.brain_allows(use_) {
            return Err(format!("no lease allows the use {use_} now"));
        }
        let lease = self.brain.lease.clone().ok_or("no lease")?;
        let matches_request =
            |u: &str| u == use_ || (matches!(u, "propose" | "plan") && matches!(use_, "propose" | "plan"));
        let signed = &answer["signed"];
        let field = |k: &str| signed[k].as_str().unwrap_or("").to_string();
        let mut bare = answer.clone();
        if let Some(m) = bare.as_object_mut() {
            m.remove("signed");
        }
        let request = field("requestDigest");
        let Some(at) = self.brain.requests.iter().position(|(d, u)| *d == request && matches_request(u)) else {
            return Err("the answer is for a request this system did not send, or one already answered".into());
        };
        if digest(&bare) != field("answerDigest") {
            return Err("the answer was changed after it was signed".into());
        }
        if self
            .st
            .brain
            .cuts
            .model_cut(signed["model"]["id"].as_str().unwrap_or(""), signed["model"]["version"].as_str().unwrap_or(""))
        {
            return Err("the answer comes from a model under a cut".into());
        }
        if signed["by"] == "runtime" {
            // A local model, trusted while the lease lasts: never for propose or plan.
            let local = lease.models.iter().find(|m| m["local"] == true && same_model(m, &signed["model"]));
            if local.is_none() {
                return Err("the answer does not come from a local model the lease names".into());
            }
            let mode = lease.countersign[use_].as_str().unwrap_or("answer");
            if matches!(use_, "propose" | "plan") || (mode != "lease" && self.brain_state() != "offline") {
                return Err(format!("the lease asks for each {use_} answer to be countersigned"));
            }
            // With a Warden, the Warden enforces countersign too (HEART Warden 1.0, Section 5 rule 8).
            if self.warden.as_ref().is_some_and(|w| !w.trusts_runtime(use_)) {
                return Err(format!("the Warden does not trust the runtime's own signature for {use_} now"));
            }
            let key = self.brain_runtime_key().ok_or("no runtime key is released now")?;
            let public =
                crate::core_impl::b64url(ed25519_dalek::SigningKey::from_bytes(&key).verifying_key().as_bytes());
            let body = json!({"type": "answer", "system": self.system_id(), "lease": lease.id, "requestDigest": request,
                "answerDigest": field("answerDigest"), "model": signed["model"], "at": field("at")});
            if !switch::verify_typed(&public, "answer", &body, &field("signature")) {
                return Err("the answer is not signed by the runtime key of this lease".into());
            }
            self.brain.requests.remove(at);
            // In auto mode each answer goes into the offline audit (7.4 rule 19.5).
            let at = if parse_rfc3339(&field("at")).is_some() { field("at") } else { rfc3339(self.now) };
            if let Some((_, _, entries)) = self.brain.audit.as_mut().filter(|_| self.brain.offline_since.is_some()) {
                if entries.len() < MAX_AUDIT_ENTRIES {
                    entries.push(
                        json!({"at": at, "use": use_, "requestDigest": request, "answerDigest": field("answerDigest")}),
                    );
                }
            }
            return Ok(());
        }
        let under = if field("lease") == lease.id {
            lease.clone()
        } else {
            match self.brain.previous.clone() {
                Some(p) if p.id == field("lease") && self.brain.mono < p.until => p,
                _ => return Err("the answer is for another lease".into()),
            }
        };
        if !under.models.iter().any(|m| same_model(m, &signed["model"]))
            || !lease.models.iter().any(|m| same_model(m, &signed["model"]))
        {
            return Err("the answer comes from a model the lease does not name".into());
        }
        let body = json!({"type": "answer", "system": self.system_id(), "lease": under.id, "requestDigest": request,
            "answerDigest": field("answerDigest"), "model": signed["model"], "at": field("at")});
        // Under a root, answers count only with the key certified for
        // `answer` that came with the lease (7.4 rule 16).
        let answer_key = if self.brain_pins().root.is_some() {
            let (k, from, to) = under.answer_key.clone().ok_or("no certified answer key came with this lease")?;
            // The certificate's window holds the answer's own time.
            if parse_rfc3339(&field("at")).is_none_or(|at| at < from || at > to) {
                return Err("the answer was signed outside its key's certificate window".into());
            }
            k
        } else {
            self.brain_pins().answer
        };
        // A rotated answer key still counts during its overlap (rule 17), never under a root.
        let old = self.rotated_key("answer").filter(|_| self.brain_pins().root.is_none());
        if !switch::verify_typed(&answer_key, "answer", &body, &field("signature"))
            && !old.is_some_and(|k| switch::verify_typed(&k, "answer", &body, &field("signature")))
        {
            return Err("the signature is not the Command Center's answer key".into());
        }
        self.brain.requests.remove(at);
        Ok(())
    }

    fn brain_rejected(&mut self, why: &str) {
        let now = self.brain.mono;
        let s = &mut self.st.brain;
        s.rejected += 1;
        s.rejected_since_renewal += 1;
        s.rejections.push_back(now);
        s.rejections.retain(|t| now.saturating_sub(*t) < HOUR_MS);
        let many = s.rejections.len() >= REJECTIONS_PER_HOUR;
        if let Some(w) = self.warden.as_mut() {
            w.count_rejected();
        }
        // The Warden may have cut by itself (HEART Warden 1.0, Section 12 rule 2).
        self.warden_follow();
        self.record("ai.answer-rejected", "ai", "warning", None, &format!("A brain answer was rejected: {why}"));
        self.raise("ai.answer-rejected", "warning", None, Some("A brain answer was rejected and not used"));
        self.dirty = true;
        if many && self.brain_state() != "brainless" {
            self.brain_self_cut();
        }
    }

    /// The gate refused one of the brain's Proposals (counts towards the self-cut).
    pub(crate) fn brain_refused(&mut self) {
        if !self.brain_on() {
            return;
        }
        let now = self.brain.mono;
        let limit = self
            .cfg
            .card
            .pointer("/limits/brainRefusalsPerHour")
            .and_then(Value::as_u64)
            .map_or(DEFAULT_REFUSALS_PER_HOUR, |n| usize::try_from(n).unwrap_or(usize::MAX));
        let s = &mut self.st.brain;
        s.refused_since_renewal += 1;
        s.refusals.push_back(now);
        s.refusals.retain(|t| now.saturating_sub(*t) < HOUR_MS);
        let many = s.refusals.len() >= limit;
        if let Some(w) = self.warden.as_mut() {
            w.count_refused();
        }
        self.warden_follow();
        self.dirty = true;
        if many && self.brain_state() != "brainless" {
            self.brain_self_cut();
        }
    }

    fn brain_self_cut(&mut self) {
        self.brain_system_cut("self-cut", "controlled");
        self.go_brainless("self-cut", false);
    }

    /// Records one of the system's own cuts (self-cut, auto mode ended, a
    /// move, a rollback, a full memory): it raises the epoch and reaches the
    /// Warden first. `category` is how the Warden cuts power. Returns its ID.
    pub(crate) fn brain_system_cut(&mut self, why: &str, category: &str) -> String {
        let id = self.uuid();
        let _ = self.brain_own_cut_as(&id, why, category);
        id
    }

    /// The system's own cut with this ID and reason (`self-cut`,
    /// `offline-ended`, `moving`, `state-rollback`, `memory-full`): it goes to
    /// the Warden first, then into the cut set by the same path as any cut
    /// (7.4 rule 9.6). An ID it holds or saw is a duplicate.
    ///
    /// # Errors
    /// `400` for an ID that is not a UUID or an unknown reason.
    pub fn brain_own_cut(&mut self, id: &str, why: &str) -> Result<switch::Applied, Refused> {
        let applied = self.brain_own_cut_as(id, why, "controlled")?;
        // It is a brain-off: it ends the lease held at once, and a fresh
        // lease is needed once it is lifted (rule 13).
        if matches!(applied, Applied::Cut(_)) {
            self.go_brainless(why, true);
        }
        Ok(applied)
    }

    fn brain_own_cut_as(&mut self, id: &str, why: &str, category: &str) -> Result<switch::Applied, Refused> {
        if let Some(w) = self.warden.as_mut() {
            if switch::is_uuid(id) && switch::OWN_WHY.contains(&why) {
                w.system_cut(id, why, category);
            }
        }
        let system = self.system_id();
        let applied = self.st.brain.cuts.own_cut(id, why, &system)?;
        if why == "offline-ended" {
            self.brain_audit_close(Some(id));
        }
        if matches!(applied, Applied::Cut(_)) {
            self.st.brain.last_cut = Some(category.to_string());
            self.dirty = true;
        }
        Ok(applied)
    }

    /// Accepts a lease (API Standard 7.4 rule 3). The host passes each lease
    /// wrapper `{lease, signature, certificate?}` from a renewal's reply.
    ///
    /// # Errors
    /// Why the lease was refused. A refused lease changes nothing.
    pub fn brain_lease(&mut self, body: &Value, now: u64) -> Result<(), String> {
        self.brain_lease_judged(body, now).map_err(|r| r.2)
    }

    /// [`Core::brain_lease`], with the refusal classified: a forgery (a bad
    /// signature under the pinned lease key) or an error (7.4 rule 20).
    ///
    /// # Errors
    /// Why the lease was refused. A refused lease changes nothing.
    pub fn brain_lease_judged(&mut self, body: &Value, now: u64) -> Result<(), Refused> {
        self.now = now;
        self.advance_clocks();
        let refused = |why: &str| (403, "signature-invalid", why.to_string(), false);
        if !self.brain_on() {
            return Err(refused("this system has no brain module"));
        }
        // Every well-formed lease reaches the Warden first and unchanged,
        // whatever this Core's own verdict (HC 14.7.4(51)(a); test
        // P6-WARDEN-ISSUED): the Warden checks the nonce, the epoch, the pins
        // and the date on its own trusted time itself. Only after it does
        // this Core judge by its own rules (rule 3.3 on a synchronised clock
        // among them), and it may still refuse.
        if let Some(w) = self.warden.as_mut() {
            w.offer_lease(body).map_err(|e| refused(&e))?;
        }
        let r = self.brain_lease_inner(body);
        if let Err(e) = &r {
            if e.3 {
                self.st.brain.cuts.count_forgery("lease");
            }
            let kind = if e.3 { "forgery" } else { "error" };
            self.record(
                "ai.brain.refused",
                "ai",
                if e.3 { "warning" } else { "info" },
                None,
                &format!("A lease was refused ({kind}): {}", e.2),
            );
        }
        r
    }

    fn brain_lease_inner(&mut self, body: &Value) -> Result<(), Refused> {
        let refused = |why: &str| (403, "signature-invalid", why.to_string(), false);
        let lease = &body["lease"];
        let wall = self.trusted_wall();
        let facts = self.brain_facts();
        let max = self.max_lease_ms();
        let warden = self.lease_warden();
        let cuts = &self.st.brain.cuts;
        // While moving (rule 18, HC 14.7.4(45)(b), (c); test P6-MOVE-CC),
        // leases come only under the next Command Center's lease key: the
        // old Command Center's keys stay pinned for cuts alone (and their
        // rows' Lifts), never for a lease, nor does a rotated old lease key
        // still in its overlap. An old-key lease is an error (a key no
        // longer pinned for leases, rule 20), never a forgery.
        let (pins, judged) = if let Some(next) = self.brain_pins_next() {
            match cuts.check_lease(&next, &facts, body, wall, max, warden.as_deref()) {
                Ok(j) => (next, j),
                Err(e) => {
                    let old = self.brain_pins();
                    let by_old = [Some(old), self.brain_pins_old("lease")]
                        .into_iter()
                        .flatten()
                        .any(|p| cuts.check_lease(&p, &facts, body, wall, max, warden.as_deref()).is_ok());
                    if by_old {
                        return Err(refused(
                            "The lease is signed by the old Command Center's key: while moving, only the new \
                             Command Center's lease key is pinned for leases",
                        ));
                    }
                    return Err(e);
                }
            }
        } else {
            let pins = self.brain_pins();
            match cuts.check_lease(&pins, &facts, body, wall, max, warden.as_deref()) {
                Ok(j) => (pins, j),
                // A rotated lease key during its overlap.
                Err(e) => match self
                    .brain_pins_old("lease")
                    .and_then(|p| cuts.check_lease(&p, &facts, body, wall, max, warden.as_deref()).ok().map(|j| (p, j)))
                {
                    Some(pj) => pj,
                    None => return Err(e),
                },
            }
        };
        let issued = lease["issuedAt"].as_str().and_then(parse_rfc3339).unwrap_or(0);
        // Under a root, the key certified for answers comes with the lease:
        // the pinned answer key, for this lease's scope (rules 5 and 16).
        let answer_key = match (&pins.root, body.get("answerCertificate")) {
            (Some(root), Some(ac)) => {
                let c = switch::certify(root, ac, "answer", issued, cuts.trusted(wall), &cuts.revoked, &facts)?;
                if pins.answer.is_empty() || !switch::same_key(&c.key, &pins.answer) {
                    return Err(refused("the certified answer key is not the pinned Command Center's"));
                }
                if !lease["scope"].as_str().is_some_and(|s| c.scopes.iter().any(|x| switch::scope_within(s, x))) {
                    return Err(refused("the answer key's certificate does not cover this lease's scope"));
                }
                Some((c.key, c.not_before, c.not_after))
            }
            _ => None,
        };
        // It answers this system's renewal: its fresh nonce, once (rule 3.1).
        let nonce = text(lease, "nonce");
        let mono = self.brain.mono;
        let fresh =
            self.brain.nonces.iter().position(|(n, at)| *n == nonce && mono.saturating_sub(*at) <= NONCE_MAX_AGE_MS);
        if self.warden.is_none() {
            if self.brain.used_nonces.iter().any(|n| *n == nonce) {
                return Err(refused("the lease's nonce was used before"));
            }
            if fresh.is_none() {
                return Err(refused("the lease does not answer a current renewal (nonce)"));
            }
            // It names the cut epoch the renewal reported (rule 3.2).
            if lease["cutEpoch"].as_u64() != Some(self.st.brain.cuts.epoch) {
                return Err(refused("the lease was signed for an earlier cut epoch"));
            }
        }
        self.st.brain.cuts.accept_lease(&pins, &judged);
        let id = judged.id;
        let uses = strings(&lease["uses"]);
        let models: Vec<Value> = lease["models"].as_array().cloned().unwrap_or_default();
        if models.iter().any(|m| m["local"] == true && !m["sha256"].is_string()) {
            return Err(refused("a local model in the lease has no file hash"));
        }
        // A KS-0 system has no Warden: under a profile that needs one for a
        // model on the device, it takes no lease for a local model (Part 8,
        // Section 3 rule 2.7).
        let class = self.cfg.card.pointer("/brain/class").and_then(Value::as_str).unwrap_or("KS-0");
        if class == "KS-0" && self.profiles.local_model_needs_warden() && models.iter().any(|m| m["local"] == true) {
            return Err(refused(
                "this system is of class KS-0 and claims a profile that needs a Warden for a local model",
            ));
        }
        // Counted on the lease clock from now (rule 3).
        let length = judged.duration_ms;
        if let Some(at) = fresh {
            self.brain.nonces.remove(at);
        }
        if self.brain.used_nonces.len() >= 4 * MAX_NONCES {
            self.brain.used_nonces.pop_front();
        }
        self.brain.used_nonces.push_back(nonce);
        self.st.brain.cuts.raise_floor(pins.newest_head());
        let was = self.brain_state();
        self.brain.previous = self.brain.lease.take().filter(|l| mono < l.until);
        self.brain.lease = Some(Lease {
            id,
            models,
            uses,
            countersign: lease["countersign"].clone(),
            answer_key,
            offline: lease["offline"].clone(),
            received: mono,
            until: mono + length,
        });
        self.brain_audit_close(None);
        self.brain.offline_since = None;
        self.brain.link_down = false;
        if self.brain_state() == "leased" && was != "leased" {
            self.brain_back();
        }
        // The Warden took the lease but holds a cut the Core never heard of
        // (from its own store): the Core follows it at once.
        self.warden_follow();
        self.dirty = true;
        Ok(())
    }

    /// The brain may run again: a lease, and no cut of everything.
    fn brain_back(&mut self) {
        let s = &mut self.st.brain;
        s.why = None;
        s.since = Some(rfc3339(self.now));
        self.record(
            "ai.brain.leased",
            "ai",
            "info",
            None,
            "The brain is back, under a valid lease, with no cut in force",
        );
        self.resolve_code("ai.lease-expired");
        self.resolve_code("ai.brain-revoked");
    }

    fn resolve_code(&mut self, code: &str) {
        let ids: Vec<String> = self
            .st
            .arrhythmias
            .iter()
            .filter(|(_, a)| a["code"] == code && a["status"] != "resolved")
            .map(|(k, _)| k.clone())
            .collect();
        for id in ids {
            self.resolve_alert(&id);
        }
    }

    /// Ends the audit of the auto mode now running, if any: it waits for
    /// the host with `cut`, the ID of the system's own cut that ended it
    /// (`offline-ended`), when there is one.
    fn brain_audit_close(&mut self, cut: Option<&str>) {
        let Some((lease, from, entries)) = self.brain.audit.take() else { return };
        let mut audit = json!({"system": self.system_id(), "lease": lease, "from": rfc3339(from),
            "to": rfc3339(self.now.max(from)), "entries": entries});
        if let Some(id) = cut {
            audit["cut"] = json!(id);
        }
        if self.brain.audits.len() >= MAX_AUDITS {
            self.brain.audits.pop_front();
        }
        self.brain.audits.push_back(audit);
    }

    /// The audits of auto mode that ended (HEART Command Center 1.0,
    /// Section 3 rule 9: `{system, lease, from, to, entries, cut?}`), oldest
    /// first, taken once. After reconnecting, the host signs each with the
    /// system's identity key as a `renewal-audit` (7.4 rule 17) and uploads
    /// it to `POST /cc/v1/devices/{id}/offline-log` (7.4 rule 19.5). Its
    /// `cut` is the Command Center's signed evidence for lifting that cut.
    pub fn brain_take_offline_audits(&mut self) -> Vec<Value> {
        self.brain.audits.drain(..).collect()
    }

    /// The host tells the Core whether it can reach the Command Center. A
    /// failed renewal is `false`. When the link comes back (`true`), auto
    /// mode ends at once: the brain is not consulted again until a renewal
    /// has been checked (API Standard 7.4 rule 19.5).
    pub fn brain_link(&mut self, up: bool, now: u64) {
        self.now = now;
        self.advance_clocks();
        if up && self.brain.offline_since.is_some() {
            self.brain.link_down = false;
            // With a Warden, the end of auto mode is its own cut, on what it
            // observed (the link back); the Core records it with its ID.
            if let Some(w) = self.warden.as_mut() {
                w.link(true);
                self.warden_follow();
            }
            if self.brain.offline_since.is_some() {
                self.brain.offline_since = None;
                self.brain_system_cut("offline-ended", "soft");
                self.go_brainless("offline-ended", false);
            }
        } else {
            self.brain.link_down = !up;
        }
        // The Warden hears it too, and only whether auto mode may begin: it
        // takes no time and no limit from the host (HEART Warden 1.0, Section 3 rule 4).
        let lost = !up && self.st.brain.offline_enabled && self.offline_cap_sec() > 0;
        if let Some(w) = self.warden.as_mut() {
            w.link(!lost);
        }
        self.warden_follow();
    }

    /// The host's renewal reached the Command Center: the counts it carried
    /// are not sent again.
    pub fn brain_renewal_sent(&mut self) {
        self.st.brain.refused_since_renewal = 0;
        self.st.brain.rejected_since_renewal = 0;
        // The move record reached the new Command Center.
        if self.st.brain.move_record.take().is_some() {
            self.dirty = true;
        }
    }

    /// The body of the next renewal (HEART Command Center 1.0, Section 3):
    /// a fresh nonce, the cut epoch and every cut the system holds.
    pub fn brain_renewal(&mut self) -> Value {
        let warden = self.warden_status();
        let nonce = match &warden {
            Some(w) => w["status"]["nonce"].as_str().unwrap_or("").to_string(),
            None => {
                let r = self.random_bytes();
                crate::core_impl::b64url(&r[..16])
            }
        };
        if self.brain.nonces.len() >= MAX_NONCES {
            self.brain.nonces.pop_front();
        }
        let mono = self.brain.mono;
        self.brain.nonces.push_back((nonce.clone(), mono));
        let s = &self.st.brain;
        let epoch = warden.as_ref().and_then(|w| w["status"]["cutEpoch"].as_u64()).unwrap_or(s.cuts.epoch);
        let cuts: Vec<Value> = s
            .cuts
            .cuts
            .iter()
            .map(|c| {
                // Its signer's key (IDs are per signer) and its veto epoch, so
                // the Command Center builds a Lift that matches (rules 9.4, 10.4).
                let by = match c.role.as_str() {
                    "authority" => "cut-authority",
                    "system" => "self",
                    r => r,
                };
                let mut v = json!({"id": c.id, "by": by, "scope": c.scope, "kind": c.kind, "epoch": c.epoch});
                if !c.key.is_empty() {
                    v["key"] = json!(c.key);
                }
                let why: String = if c.trip { "tripwire".into() } else { c.why.chars().take(40).collect() };
                if !why.is_empty() {
                    v["why"] = json!(why);
                }
                // Seconds left on a held Lift for this cut (rule 13.1).
                if let Some(secs) = s.cuts.cooling(&c.id) {
                    v["cooling"] = json!(secs);
                }
                v
            })
            .collect();
        // The kill switch class the system states: its Warden's, else its
        // Card's, else KS-0. From KS-1 up, the Command Center gives no lease
        // without the Warden's status.
        let class = match self.warden.as_ref() {
            Some(w) => w.class().to_string(),
            None => self.cfg.card.pointer("/brain/class").and_then(Value::as_str).unwrap_or("KS-0").to_string(),
        };
        let mut body = json!({"type": "renewal", "protocol": 3, "system": self.system_id(), "nonce": nonce, "cutEpoch": epoch, "cuts": cuts,
            "class": class, "refused": s.refused_since_renewal, "rejected": s.rejected_since_renewal,
            "lastLease": self.brain.lease.as_ref().map(|l| l.id.clone()),
            "maxLeaseSec": self.max_lease_ms() / 1000});
        match warden {
            Some(status) => body["warden"] = status,
            // Without a Warden, the system's own forgery counts (rule 20) and
            // its device ring (rule 11.1); with one, they are in its status.
            None => {
                let f = s.cuts.forged;
                body["forged"] = json!({"lease": f[0], "cut": f[1], "lift": f[2], "other": f[3]});
                let [day, month, year] = s.cuts.caps();
                body["caps"] = json!({"day": day, "month": month, "year": year});
            }
        }
        // The move the owner approved, for the new Command Center: the host
        // signs `record` with the identity key (type `move`).
        if let Some(r) = &s.move_record {
            body["move"] = json!({"record": r});
        }
        self.dirty = true;
        body
    }

    /// A renewal's reply `{lease?, cuts: [...], lifts: [...]}`: cuts first,
    /// then lifts (those that need the owner wait), then the lease.
    ///
    /// # Errors
    /// Why the lease was refused, if it was.
    pub fn brain_reply(&mut self, reply: &Value, now: u64) -> Result<(), String> {
        self.now = now;
        self.advance_clocks();
        // Revoked certificates first: they are refused from now on.
        if let Some(r) = reply.get("revocations") {
            let pins = self.brain_pins();
            if !self.st.brain.cuts.revocations(&pins, r).is_empty() {
                self.dirty = true;
            }
            if let Some(w) = self.warden.as_mut() {
                w.offer_revocations(r);
            }
        }
        // Newer witness certificates, so a year's end never strands a cut.
        if let Some(c) = reply.get("witnessCertificates") {
            self.brain_witness_certificates(c);
        }
        for c in reply["cuts"].as_array().into_iter().flatten() {
            if let Err((_, _, e, _)) = self.brain_signal(c, now) {
                self.record(
                    "ai.brain.refused",
                    "ai",
                    "info",
                    None,
                    &format!("A cut in the Command Center's reply was not obeyed: {e}"),
                );
            }
        }
        for l in reply["lifts"].as_array().into_iter().flatten() {
            if let Err((_, _, e, _)) = self.brain_lift(l, false) {
                self.record(
                    "ai.brain.refused",
                    "ai",
                    "info",
                    None,
                    &format!("A lift in the Command Center's reply was refused: {e}"),
                );
            }
        }
        if reply.get("lease").is_some() {
            return self.brain_lease(&reply["lease"], now);
        }
        Ok(())
    }

    /// The Warden's signed status with a fresh nonce, if the system has one.
    pub fn warden_status(&mut self) -> Option<Value> {
        let system = self.system_id();
        let now = self.now;
        self.warden.as_mut().map(|w| w.status(&system, now))
    }

    /// When the Warden has cut, the Core goes brainless at once
    /// (Core Standard 7.8 rule 9).
    pub(crate) fn warden_follow(&mut self) {
        // The Warden's own cut (auto mode ended on its counter): the Core
        // records it with the same ID, so both hold one cut (rule 9.6).
        while let Some((id, why)) = self.warden.as_mut().and_then(crate::warden::Warden::take_own_cut) {
            let category = if matches!(why.as_str(), "offline-ended" | "moving") { "soft" } else { "controlled" };
            let _ = self.brain_own_cut_as(&id, &why, category);
            self.brain.offline_since = None;
            self.record("ai.brain.cut", "ai", "warning", None, &format!("The Warden cut the brain itself ({why})"));
            self.go_brainless(&why, false);
        }
        let Some(w) = &self.warden else { return };
        if matches!(w.state(), "on-lease" | "offline") || self.brain_state() == "brainless" {
            return;
        }
        let why = match w.state() {
            "tampered" => "warden-tamper",
            _ if self.brain.lease.as_ref().is_some_and(|l| self.brain.mono >= l.until) => "lease-expired",
            _ => "warden-cut",
        };
        self.go_brainless(why, false);
    }

    /// The host advances the Warden's own monotonic counter (never the wall clock).
    pub fn warden_clock(&mut self, mono_ms: u64) {
        if let Some(w) = self.warden.as_mut() {
            w.clock(mono_ms);
        }
        self.warden_follow();
    }

    /// The key of the brain's own store, from the Warden (API Standard 7.4
    /// rule 24, `sealed`): released only while the AI may have power under a
    /// lease; `None` otherwise, and on a system without a Warden.
    pub fn warden_scratch_key(&self) -> Option<[u8; 32]> {
        self.warden.as_ref().and_then(crate::warden::Warden::scratch_key)
    }

    /// The Warden's counter moves `ms` on (see [`Core::warden_clock`]).
    pub fn warden_clock_add(&mut self, ms: u64) {
        if let Some(w) = self.warden.as_mut() {
            w.clock_add(ms);
        }
        self.warden_follow();
    }

    /// The physical AI-off control was pressed (HEART Warden 1.0, Section 6 rule 4).
    pub fn warden_button(&mut self) {
        if let Some(w) = self.warden.as_mut() {
            w.press_button();
            self.record("ai.brain.cut", "ai", "warning", None, "The AI-off control was pressed");
        }
        self.warden_follow();
    }

    /// Resets the AI-off control. The owner's presence is checked by the
    /// Warden itself: its own presence control
    /// ([`Core::warden_presence_pressed`]) or `proof`, the owner's passkey
    /// assertion over [`crate::warden::RESET_OPERATION`]. Restores nothing
    /// by itself: a lease is still needed.
    ///
    /// # Errors
    /// Without presence the Warden verified, or without a Warden.
    pub fn warden_button_reset(&mut self, proof: Option<&crate::warden::OwnerProof>) -> Result<(), String> {
        let w = self.warden.as_mut().ok_or("no Warden")?;
        w.reset_button(proof)?;
        self.record("ai.brain.lifted", "ai", "info", None, "The AI-off control was reset by a person at the machine");
        Ok(())
    }

    /// The Warden's own presence control was pressed (a wired input on a
    /// hardware Warden): the owner's presence, which the Warden counts itself
    /// for the next Lift or pin change that needs it (HEART Warden 1.0,
    /// Section 3 rule 8).
    pub fn warden_presence_pressed(&mut self) {
        if let Some(w) = self.warden.as_mut() {
            w.presence_pressed();
        }
    }

    /// A tamper sensor fired (HEART Warden 1.0, Section 10).
    pub fn warden_tamper(&mut self, kind: &str) {
        if let Some(w) = self.warden.as_mut() {
            w.tamper(kind);
            self.record("security.tamper", "security", "critical", None, &format!("Warden tamper: {kind}"));
        }
        self.warden_follow();
    }

    /// After tamper: the machine was inspected (`inspected`, the service's
    /// record); the owner's presence is checked by the Warden itself, its own
    /// presence control or `proof`, the owner's passkey assertion over
    /// [`crate::warden::RELEASE_OPERATION`]. A fresh lease is still needed.
    ///
    /// # Errors
    /// Before inspection, without presence the Warden verified, or without
    /// a Warden.
    pub fn warden_release(&mut self, inspected: bool, proof: Option<&crate::warden::OwnerProof>) -> Result<(), String> {
        let w = self.warden.as_mut().ok_or("no Warden")?;
        if inspected {
            w.inspected();
        }
        w.release_after_tamper(proof)
    }

    /// The controller reports its minimal risk condition reached.
    pub fn warden_mrc_reached(&mut self) {
        if let Some(w) = self.warden.as_mut() {
            w.mrc_reached();
        }
    }

    /// The running mission asks the machine to stay in its area, or no
    /// longer does (HEART Warden 1.0, Section 12 rule 5; KS-3).
    pub fn warden_mission_area(&mut self, required: bool) {
        if let Some(w) = self.warden.as_mut() {
            w.mission_area(required);
        }
    }

    /// The machine's position against its mission's area, from the
    /// position input wired to the Warden: `Some(true)` inside,
    /// `Some(false)` outside, `None` lost. On a KS-3 Warden whose mission
    /// asks for it, outside or lost is the Warden's own cut (Section 12 rule 5).
    pub fn warden_position(&mut self, inside: Option<bool>) {
        if let Some(w) = self.warden.as_mut() {
            w.position(inside);
        }
        self.warden_follow();
    }

    /// The machine's light, driven by the Warden (HEART Warden 1.0, Section
    /// 14 rule 1, Section 4 rule 4): `green` while the AI is powered under a
    /// lease, `amber` while it is brainless (no lease, a lapse, or a cut by
    /// an authority, the owner, the Command Center or a drill), `red` for
    /// tamper, one of the Warden's own cuts or a failed output. `None`
    /// without a Warden.
    pub fn warden_light(&self) -> Option<&'static str> {
        self.warden.as_ref().map(crate::warden::Warden::light)
    }

    /// Starts a fire drill (HEART Warden 1.0, Section 13).
    pub fn warden_drill(&mut self) {
        if let Some(w) = self.warden.as_mut() {
            w.drill();
        }
        self.warden_follow();
    }

    /// A confinement trap fired: a hard cut (HEART Warden 1.0, Section 9 rule 4).
    pub fn warden_trap(&mut self) {
        if let Some(w) = self.warden.as_mut() {
            w.trap();
            self.record(
                "security.tamper",
                "security",
                "critical",
                None,
                "Confinement trap: the AI touched a protected resource",
            );
        }
        self.warden_follow();
    }

    /// The AI computer's power, if the system has a Warden.
    pub fn warden_power(&self) -> Option<bool> {
        self.warden.as_ref().map(crate::warden::Warden::power)
    }

    /// The Warden's heartbeat: a new value every call while the AI may have
    /// power, `None` when it must not (HEART Warden 1.0, Section 4). The host
    /// writes it to the power gate, which opens when beats stop.
    pub fn warden_beat(&mut self) -> Option<u64> {
        self.warden.as_mut().and_then(crate::warden::Warden::beat)
    }

    /// The host could not write the heartbeat: a hard cut and an alarm.
    pub fn warden_output_failed(&mut self, why: &str) {
        if let Some(w) = self.warden.as_mut() {
            w.output_failed();
            self.record(
                "security.tamper",
                "security",
                "critical",
                None,
                &format!("The Warden could not drive its power gate: {why}"),
            );
        }
        self.warden_follow();
    }

    /// The host saved the Core's state with this generation. On a system
    /// with a Warden, the Warden keeps it in its sealed store: that is the
    /// generation a later start compares the state with (7.4 rule 9.3).
    pub fn warden_keep_core_generation(&mut self, generation: u64) {
        if let Some(w) = self.warden.as_mut() {
            w.keep_core_generation(generation);
        }
    }

    /// The generation of the Core's saved state the Warden keeps, if the
    /// system has a Warden.
    pub fn warden_core_generation(&self) -> Option<u64> {
        self.warden.as_ref().map(crate::warden::Warden::core_generation)
    }

    /// The Warden's saved store (sealed with its key), for the host to keep.
    pub fn warden_store(&self) -> Option<Value> {
        self.warden.as_ref().map(crate::warden::Warden::store)
    }

    /// The store generation the host must keep beside the store (in
    /// hardware, a monotonic counter): an older store is a rollback.
    pub fn warden_generation(&self) -> Option<u64> {
        self.warden.as_ref().map(crate::warden::Warden::generation)
    }

    /// Loads the Warden's store at start. A store that fails its seal or is
    /// older than `generation` is tamper: the AI stays without power.
    ///
    /// # Errors
    /// Why the store was refused (the Warden then records tamper).
    pub fn warden_load(&mut self, store: &Value, generation: u64) -> Result<(), String> {
        let w = self.warden.as_mut().ok_or("no Warden")?;
        let r = w.load(store, generation);
        self.warden_follow();
        r
    }

    /// When the host should renew next, in ms from now: when a third of the
    /// lease is left, and every 5 seconds while it has none.
    pub fn brain_renew_in_ms(&self) -> u64 {
        match &self.brain.lease {
            Some(l) if self.lease_live() => {
                let third = (l.until - l.received) / 3;
                l.until.saturating_sub(third).saturating_sub(self.brain.mono).max(500)
            }
            _ => 5000,
        }
    }

    /// The ID of the current lease, if any, for requests to the Command Center.
    pub fn brain_lease_id(&self) -> Option<String> {
        self.brain.lease.as_ref().map(|l| l.id.clone())
    }

    /// Called by `tick`: the clocks advance, the lease ends on time, auto
    /// mode starts and ends, and its uses narrow.
    pub(crate) fn brain_tick(&mut self) {
        if !self.brain_on() {
            return;
        }
        self.advance_clocks();
        if let Some(w) = self.warden.as_mut() {
            // The Core is alive: the Warden's watchdog (HEART Warden 1.0, Section 4 rule 2).
            w.kick();
        }
        self.warden_follow();
        if self.st.brain.cuts.full() {
            if self.brain.lease.is_some() || self.brain.offline_since.is_some() {
                self.go_brainless("cut", false);
            }
            return;
        }
        let mono = self.brain.mono;
        if let Some(since) = self.brain.offline_since {
            if mono < since || mono >= since + self.offline_ms() || self.brain_uses().is_empty() {
                self.brain.offline_since = None;
                self.brain_system_cut("offline-ended", "soft");
                self.go_brainless("offline-ended", false);
            }
            return;
        }
        let Some(l) = &self.brain.lease else { return };
        if mono >= l.received && mono < l.until {
            return;
        }
        let ended = l.until;
        if self.brain.link_down && self.offline_ms() > 0 && mono >= l.received {
            self.brain.offline_since = Some(ended);
            self.brain.audit = Some((l.id.clone(), self.now, Vec::new()));
            self.st.brain.since = Some(rfc3339(self.now));
            self.record("ai.brain.offline", "ai", "warning", None, "The link is lost: auto mode, for a limited time");
            self.dirty = true;
            if self.brain_uses().is_empty() || mono >= ended + self.offline_ms() {
                self.brain.offline_since = None;
                self.brain_system_cut("offline-ended", "soft");
                self.go_brainless("offline-ended", false);
            }
            return;
        }
        self.go_brainless("lease-expired", false);
    }

    /// The brainless transition (Core Standard 7.8 rule 4), in one step. A
    /// lease that ran out is not a cut; cuts are recorded before this is
    /// called (`brain_system_cut`, or a Cut in the cut set).
    pub(crate) fn go_brainless(&mut self, why: &str, _cut: bool) {
        let had = self.brain.lease.is_some() || self.brain.offline_since.is_some();
        self.brain_audit_close(None);
        self.brain.lease = None;
        self.brain.previous = None;
        self.brain.offline_since = None;
        self.brain.requests.clear();
        let s = &mut self.st.brain;
        s.why = Some(why.to_string());
        self.dirty = true;
        if !had {
            return;
        }
        s.since = Some(rfc3339(self.now));
        // Trials from a brain: waiting ones end, running ones are undone.
        // A Trial from a Playbook a person adopted carries on.
        let brain_trial = |r: &Value| r["proposalId"].is_string() && r["ruleId"].is_null();
        let waiting: Vec<String> = self
            .st
            .trials
            .iter()
            .filter(|(_, r)| r["state"] == "awaiting-approval" && brain_trial(r))
            .map(|(k, _)| k.clone())
            .collect();
        for id in waiting {
            self.finish(&id, "stopped", "The brain was cut");
        }
        for r in self.st.trials.values_mut() {
            if r["state"] == "running" && brain_trial(r) {
                r["endAs"] = json!("stopped");
                r["undoRequested"] = json!("The brain was cut");
            }
        }
        // Waiting AI work is cancelled.
        let waiting: Vec<String> = self
            .st
            .actions
            .iter()
            .filter(|(_, a)| {
                matches!(a["status"].as_str(), Some("awaiting-approval" | "approved")) && a["initiator"]["kind"] == "ai"
            })
            .map(|(k, _)| k.clone())
            .collect();
        for id in waiting {
            self.set_action(&id, "cancelled", None);
        }
        self.tick_trials();
        let (code, summary) = match why {
            "lease-expired" | "offline-ended" => ("ai.lease-expired", "The brain lease ended: running without a brain"),
            _ => ("ai.brain-revoked", "The brain was cut: running without a brain"),
        };
        self.record("ai.brain.cut", "ai", "warning", None, &format!("Brainless ({why})"));
        self.raise(code, "warning", None, Some(summary));
    }

    /// A Cut (API Standard 7.4 rules 8 to 11): applied with no clock check,
    /// kept until its own Lift. It can only lower risk.
    ///
    /// # Errors
    /// `403 signature-invalid` for a signer that may not cut this system,
    /// `400` for a malformed cut, `409` for an ended broadcast.
    pub fn brain_signal(&mut self, body: &Value, now: u64) -> Result<(), Refused> {
        self.brain_signal_applied(body, now).map(|_| ())
    }

    /// [`Core::brain_signal`], returning what the cut did.
    ///
    /// # Errors
    /// As [`Core::brain_signal`].
    pub fn brain_signal_applied(&mut self, body: &Value, now: u64) -> Result<Applied, Refused> {
        self.now = now;
        self.advance_clocks();
        // Every well-formed cut reaches the Warden first, whatever the Core's
        // own verdict (rule 20): the Warden judges it with its own pins.
        if body["signal"].is_object() {
            if let Some(w) = self.warden.as_mut() {
                w.offer_cut(body);
            }
        }
        let pins = self.brain_pins();
        let facts = self.brain_facts();
        let wall = self.trusted_wall();
        let applied = match self.st.brain.cuts.apply_cut(&pins, &facts, body, wall) {
            Ok(a) => a,
            Err(r) => {
                // A cut the old Command Center signed still counts while
                // moving; so does a rotated cut key during its overlap.
                let others: Vec<Pins> = self.brain_pins_next().into_iter().chain(self.brain_pins_old("cut")).collect();
                match others.iter().find_map(|p| self.st.brain.cuts.apply_cut(p, &facts, body, wall).ok()) {
                    Some(a) => a,
                    None => {
                        if r.3 {
                            self.st.brain.cuts.count_forgery("cut");
                        }
                        let kind = if r.3 { "forgery" } else { "error" };
                        self.record(
                            "ai.brain.refused",
                            "ai",
                            if r.3 { "warning" } else { "info" },
                            None,
                            &format!("A cut was refused ({kind}): {}", r.2),
                        );
                        self.warden_follow();
                        return Err(r);
                    }
                }
            }
        };
        self.dirty = true;
        let reason = body["signal"]["reason"].as_str().unwrap_or("").to_string();
        let outcome = applied.clone();
        match applied {
            Applied::Duplicate => {}
            Applied::Staged => {
                self.record(
                    "ai.brain.refused",
                    "ai",
                    "info",
                    None,
                    "A broad cut was not obeyed: its step does not reach this system yet (staged)",
                );
            }
            Applied::Confirmed(c) => {
                self.record(
                    "ai.brain.cut",
                    "ai",
                    "info",
                    None,
                    &format!("A cut was confirmed ({}): its veto epoch is {}", c.id, c.epoch),
                );
            }
            Applied::Upgraded(c) => {
                self.record(
                    "ai.brain.cut",
                    "ai",
                    "info",
                    None,
                    &format!("A provisional cut is in the public log now: it lasts ({})", c.id),
                );
            }
            Applied::AutonomyStop => {
                self.record("ai.brain.cut", "ai", "warning", None, &format!("autonomy-stop. {reason}"));
                self.stop_autonomy();
            }
            Applied::Drill => {
                if let Some(w) = self.warden.as_mut() {
                    w.drill();
                }
                self.go_brainless("drill", false);
            }
            Applied::Cut(c) => {
                self.st.brain.last_cut = Some(c.category.clone());
                let provisional =
                    if c.provisional_left_ms.is_some() { " (provisional: not in the public log)" } else { "" };
                self.record(
                    "ai.brain.cut",
                    "ai",
                    "warning",
                    None,
                    &format!("Cut {} by {} ({}, {}){provisional}. {reason}", c.kind, c.role, c.scope, c.category),
                );
                // brain-off, or every use or model of the lease cut (rule 7).
                if c.kind == "brain-off" || self.brain_uses().is_empty() || self.brain_state() == "brainless" {
                    self.go_brainless("cut", true);
                }
            }
        }
        self.warden_follow();
        Ok(outcome)
    }

    /// A Lift (API Standard 7.4 rules 13 to 15). `owner_approved` is the
    /// owner's proof of presence over this Lift, which the API checked; the
    /// Warden is never told it as a flag (see [`Core::brain_lift_at`]).
    /// Returns `lifted`; `held` when it is complete and waits out its
    /// cooling-off of an hour on the saved monotonic clock (rule 13.1; the
    /// seconds left: [`Core::brain_lift_cooling`]); or `pending` when it
    /// waits for the owner.
    ///
    /// # Errors
    /// A lift this system must not accept.
    pub fn brain_lift(&mut self, body: &Value, owner_approved: bool) -> Result<&'static str, Refused> {
        let now = self.now;
        self.brain_lift_at(body, owner_approved, None, now)
    }

    /// A Lift at wall time `now` (0 when the clock is not set). `owner` is the
    /// owner's own proof of presence (the passkey assertion and the Action
    /// it covers), passed to the Warden as it is: the Warden checks it
    /// itself, or its own presence control (rule 20). Every well-formed Lift
    /// reaches the Warden first, whatever the Core's verdict; the Core
    /// answers from its own.
    ///
    /// # Errors
    /// A lift this system must not accept.
    pub fn brain_lift_at(
        &mut self,
        body: &Value,
        owner_approved: bool,
        owner: Option<&crate::warden::OwnerProof>,
        now: u64,
    ) -> Result<&'static str, Refused> {
        self.now = now;
        self.advance_clocks();
        if body["lift"].is_object() {
            if let Some(w) = self.warden.as_mut() {
                if let Err(e) = w.offer_lift(body, owner) {
                    self.record(
                        "ai.brain.refused",
                        "ai",
                        "info",
                        None,
                        &format!("The Warden did not take the lift: {e}"),
                    );
                }
            }
        }
        let wall = self.trusted_wall();
        let moving = self.st.brain.cc_next.as_ref().and_then(|n| n["cut"].as_str().map(ToString::to_string));
        let names_move = moving.as_deref().is_some_and(|m| body["lift"]["cut"].as_str() == Some(m));
        // The move's cut is lifted by the new Command Center.
        let pins =
            if names_move { self.brain_pins_next().unwrap_or_else(|| self.brain_pins()) } else { self.brain_pins() };
        let facts = self.brain_facts();
        let checked = self.st.brain.cuts.check_lift(&pins, &facts, body, owner_approved, wall);
        if let Err(r) = &checked {
            if r.3 {
                self.st.brain.cuts.count_forgery("lift");
            }
            let kind = if r.3 { "forgery" } else { "error" };
            self.record(
                "ai.brain.refused",
                "ai",
                if r.3 { "warning" } else { "info" },
                None,
                &format!("A lift was refused ({kind}): {}", r.2),
            );
        }
        let checked = checked?;
        self.brain.cooling = None;
        if !matches!(checked, LiftCheck::NeedsOwner(_)) {
            self.st.brain.cuts.commit_jobs(&pins);
        }
        match checked {
            LiftCheck::Cooling(secs) => {
                self.brain.cooling = Some(secs);
                Ok("held")
            }
            LiftCheck::Hold(cut, wait) => {
                let secs = self.st.brain.cuts.hold(&cut, body, wait);
                self.st.brain.cuts.raise_floor(pins.newest_head());
                let id = body["lift"]["id"].clone();
                self.st.brain.pending.retain(|p| p["lift"]["id"] != id);
                self.brain.cooling = Some(secs);
                self.record(
                    "ai.brain.lift-held",
                    "ai",
                    "info",
                    None,
                    &format!("A complete lift is held for its cooling-off of {} hours ({cut})", wait / 3_600_000),
                );
                self.dirty = true;
                Ok("held")
            }
            LiftCheck::NeedsOwner(_) => {
                let id = body["lift"]["id"].clone();
                if !self.st.brain.pending.iter().any(|p| p["lift"]["id"] == id) {
                    if self.st.brain.pending.len() >= MAX_PENDING {
                        self.st.brain.pending.remove(0);
                    }
                    self.st.brain.pending.push(body.clone());
                    self.record("ai.brain.lift-pending", "ai", "info", None, "A lift waits for the owner's approval");
                }
                self.dirty = true;
                Ok("pending")
            }
            LiftCheck::Lifts(cut) => {
                self.st.brain.cuts.lift(&cut, body);
                self.st.brain.cuts.raise_floor(pins.newest_head());
                let id = body["lift"]["id"].clone();
                self.st.brain.pending.retain(|p| p["lift"]["id"] != id);
                if names_move {
                    // The new Command Center's keys replace the old.
                    if let Some(next) = self.st.brain.cc_next.take() {
                        // Cuts recorded under the old Command Center keep
                        // their lift rule bound to its lift key (rule 18).
                        let old = self.cc_pinned()["keys"].clone();
                        let new_cut = next["keys"]["cut"].as_str().unwrap_or("");
                        let theirs: Vec<String> = self
                            .st
                            .brain
                            .cuts
                            .cuts
                            .iter()
                            .filter(|c| {
                                c.role == "system"
                                    || c.role == "authority"
                                    || (c.role == "command-center" && !switch::same_key(&c.key, new_cut))
                            })
                            .map(|c| c.id.clone())
                            .collect();
                        self.st.brain.cuts.moved_from(&old, &theirs);
                        let cc = json!({"url": next["url"], "keys": next["keys"]});
                        self.st.brain.cc = Some(cc.clone());
                        self.cfg.card["brain"]["commandCenter"] = cc;
                        self.record(
                            "ai.brain.command-center-changed",
                            "ai",
                            "warning",
                            None,
                            "The new Command Center's keys are pinned",
                        );
                    }
                }
                self.record("ai.brain.lifted", "ai", "info", None, &format!("A cut was lifted ({cut})"));
                if self.brain_state() == "leased" {
                    self.brain_back();
                }
                self.warden_follow();
                self.dirty = true;
                Ok("lifted")
            }
        }
    }

    /// The seconds of cooling-off left on the Lift last judged, when it is
    /// held (rule 13.1): the `coolingSec` of its `202` answer.
    pub fn brain_lift_cooling(&self) -> Option<u64> {
        self.brain.cooling
    }

    /// Rule 15: counts a switch message from `caller` and answers how long
    /// it must wait, in ms, when it is past 10 in the last minute. The
    /// Command Center's channel is not counted: its renewal replies, and the
    /// owner's and operators' authenticated clients (clearance `private` or
    /// above). Every other source is: a principal by name, the local
    /// interface, and every caller with neither as one.
    pub(crate) fn brain_source_limited(&mut self, caller: &crate::Caller) -> Option<u64> {
        if caller.clearance >= crate::Level::Private && caller.principal.is_some() {
            return None;
        }
        let source = match (&caller.principal, caller.local) {
            (Some(p), _) => format!("p:{p}"),
            (None, true) => "local".to_string(),
            (None, false) => "anonymous".to_string(),
        };
        self.advance_clocks();
        let mono = self.brain.mono;
        let i = match self.brain.sources.iter().position(|(s, _)| *s == source) {
            Some(i) => i,
            None => {
                if self.brain.sources.len() >= MAX_SOURCES {
                    self.brain.sources.pop_front();
                }
                self.brain.sources.push_back((source, VecDeque::new()));
                self.brain.sources.len() - 1
            }
        };
        let times = &mut self.brain.sources[i].1;
        while times.front().is_some_and(|t| mono.saturating_sub(*t) >= MINUTE_MS) {
            times.pop_front();
        }
        if times.len() >= switch::SWITCH_PER_MINUTE {
            return Some(MINUTE_MS.saturating_sub(mono.saturating_sub(times.front().copied().unwrap_or(mono))));
        }
        times.push_back(mono);
        None
    }

    /// The Core's own saved switch state (read only).
    pub fn brain_cut_set(&self) -> &CutSet {
        &self.st.brain.cuts
    }

    /// The scratch epoch (API Standard 7.4 rule 24): the cut epoch the
    /// brain's own store is bound to. A host whose `card.brain.scratch` is
    /// `wiped` erases that store before it powers the brain under a later
    /// epoch; one that is `sealed` asks its Warden for the key
    /// ([`crate::warden::Warden::scratch_key`]).
    pub fn brain_scratch_epoch(&self) -> u64 {
        self.warden.as_ref().map_or(self.st.brain.cuts.epoch, |w| w.cut_set().epoch)
    }

    /// The two epochs the brain's own store is bound to (API Standard 7.4
    /// rule 24): the cut epoch and the scratch epoch, which a lease with
    /// `fresh`, a lapse longer than an hour and a drill raise. A host whose
    /// `card.brain.scratch` is `wiped` erases the store, and every other
    /// path the brain can write (rule 24, every path), before it powers the
    /// brain once either has changed.
    pub fn brain_store_epochs(&self) -> (u64, u64) {
        let c = self.warden.as_ref().map_or(&self.st.brain.cuts, |w| w.cut_set());
        (c.epoch, c.scratch_epoch)
    }

    /// Whether `POST /heart/v1/brain/lift` with this body needs the owner's
    /// approval: `Ok(false)` if it lifts at once, `Ok(true)` if the owner must
    /// approve it with proof of presence.
    ///
    /// # Errors
    /// A lift that cannot be accepted at all. Such a Lift, when it is a
    /// Lift at all, still reaches the Warden unchanged, which judges it by
    /// its own pins and counts a forgery or an error (HC 14.7.4(51)(a), (e),
    /// (f); test P6-WARDEN-ISSUED): this Core's refusal never hides it.
    pub(crate) fn brain_lift_needs_owner(&mut self, body: &Value) -> Result<bool, Refused> {
        let pins = self.brain_pins();
        let next = self.brain_pins_next();
        let wall = self.trusted_wall();
        let facts = self.brain_facts();
        let check = self.st.brain.cuts.check_lift(&pins, &facts, body, false, wall).or_else(|e| match &next {
            Some(p) => self.st.brain.cuts.check_lift(p, &facts, body, false, wall),
            None => Err(e),
        });
        if check.is_err() && body["lift"].is_object() {
            if let Some(w) = self.warden.as_mut() {
                let _ = w.offer_lift(body, None);
            }
        }
        Ok(matches!(check?, LiftCheck::NeedsOwner(_)))
    }

    /// Whether a model and use may be consulted now (7.4 rule 7): a lease
    /// that has not run out on the monotonic clock names both, and no cut
    /// covers them. Returns the lease time left, ms.
    ///
    /// # Errors
    /// `400` for a malformed model or use, `409` when they may not be consulted.
    pub fn brain_consult(&self, model: &Value, use_: &str) -> Result<u64, Refused> {
        let no = |why: &str| Err((409, "conflict", why.to_string(), false));
        let well_formed = model
            .as_object()
            .is_some_and(|m| m.keys().all(|k| matches!(k.as_str(), "id" | "version" | "sha256" | "local")))
            && model["id"].as_str().is_some_and(|s| !s.is_empty() && s.len() <= 200)
            && model["version"].as_str().is_some_and(|s| !s.is_empty() && s.len() <= 100);
        if !well_formed || !USES.contains(&use_) {
            return Err((400, "invalid-request", "A consultation names a model {id, version} and a use".into(), false));
        }
        let Some(l) = &self.brain.lease else { return no("No lease") };
        if self.brain.mono < l.received || self.brain.mono >= l.until {
            return no("The lease ran out on the monotonic clock");
        }
        if !l.models.iter().any(|m| same_model(m, model)) {
            return no("The lease does not name that model");
        }
        if !l.uses.iter().any(|u| u == use_) {
            return no("The lease does not name that use");
        }
        let cuts = &self.st.brain.cuts;
        if cuts.model_cut(model["id"].as_str().unwrap_or(""), model["version"].as_str().unwrap_or(""))
            || cuts.use_cut(use_)
        {
            return no("A cut covers that model or use");
        }
        Ok(l.until - self.brain.mono)
    }

    /// The switch's state in the canonical form of the standard's test
    /// vectors (`tools/killswitch/README.md`): the saved cut set, the
    /// renewal nonces still fresh with their monotonic age, the nonces used,
    /// and the lease held with its length and age on the monotonic clock.
    pub fn brain_switch_state(&self) -> Value {
        let mut v = self.st.brain.cuts.canonical();
        let mono = self.brain.mono;
        let mut nonces: Vec<(String, u64)> = self
            .brain
            .nonces
            .iter()
            .map(|(n, at)| (n.clone(), mono.saturating_sub(*at)))
            .filter(|(_, age)| *age <= NONCE_MAX_AGE_MS)
            .collect();
        nonces.sort();
        v["nonces"] = json!(nonces.iter().map(|(n, age)| json!({"nonce": n, "ageMs": age})).collect::<Vec<_>>());
        let mut used: Vec<String> = self.brain.used_nonces.iter().cloned().collect();
        used.sort();
        used.dedup();
        v["usedNonces"] = json!(used);
        v["lease"] = match &self.brain.lease {
            Some(l) => {
                let mut models: Vec<(String, String)> =
                    l.models.iter().map(|m| (text(m, "id"), text(m, "version"))).collect();
                models.sort();
                let mut uses = l.uses.clone();
                uses.sort();
                json!({"id": l.id, "models": models.iter().map(|(i, ver)| json!({"id": i, "version": ver})).collect::<Vec<_>>(),
                    "uses": uses, "durationMs": l.until - l.received, "elapsedMs": mono.saturating_sub(l.received)})
            }
            None => Value::Null,
        };
        v
    }

    /// Loads the switch's state from the canonical form of the standard's
    /// test vectors (see [`Core::brain_switch_state`]), placing the nonces and
    /// the lease on the monotonic clock by their ages.
    pub fn brain_switch_load(&mut self, state: &Value) {
        self.st.brain.cuts = CutSet::from_canonical(state);
        let ages = state["nonces"].as_array().into_iter().flatten().filter_map(|n| n["ageMs"].as_u64());
        let lease_age = state["lease"]["elapsedMs"].as_u64().unwrap_or(0);
        let base = ages.chain(core::iter::once(lease_age)).max().unwrap_or(0);
        self.brain.mono = self.brain.mono.max(base);
        let mono = self.brain.mono;
        self.brain.nonces = state["nonces"]
            .as_array()
            .into_iter()
            .flatten()
            .map(|n| (text(n, "nonce"), mono - n["ageMs"].as_u64().unwrap_or(0)))
            .collect();
        self.brain.used_nonces = strings(&state["usedNonces"]).into();
        self.brain.lease = state["lease"].as_object().map(|_| {
            let l = &state["lease"];
            let received = mono - lease_age;
            Lease {
                id: text(l, "id"),
                models: l["models"].as_array().cloned().unwrap_or_default(),
                uses: strings(&l["uses"]),
                countersign: Value::Null,
                answer_key: None,
                offline: Value::Null,
                received,
                until: received + l["durationMs"].as_u64().unwrap_or(0),
            }
        });
        self.dirty = true;
    }

    /// The generation of the cut set, which the host keeps beside the saved
    /// state: a state older than the last one written is a rollback.
    pub fn brain_generation(&self) -> u64 {
        self.st.brain.cuts.generation
    }

    /// The host found the saved state older than the last one written, or
    /// missing or unreadable while one was written, or no generation beside a
    /// state (`what` says which, for the record): the Core keeps what it
    /// could read and records its own cut `state-rollback`, which the Command
    /// Center's lift key and the owner lift (7.4 rule 9.3).
    pub fn brain_rollback(&mut self, what: &str) {
        if self.brain_on() {
            self.brain_system_cut("state-rollback", "controlled");
            self.st.brain.cuts.generation = self.st.brain.cuts.generation.max(1);
            self.record(
                "security.tamper",
                "security",
                "critical",
                None,
                &format!("The saved state was {what}: the brain stays cut"),
            );
            self.go_brainless("cut", false);
        }
    }

    /// Turns auto mode on or off (`PUT /heart/v1/brain/offline`), once allowed.
    pub(crate) fn brain_set_offline(&mut self, enabled: bool, max_sec: u64) {
        self.st.brain.offline_enabled = enabled;
        self.st.brain.offline_max_sec = if enabled { max_sec.min(CEILING_OFFLINE_SEC) } else { 0 };
        if !enabled && self.brain.offline_since.is_some() {
            self.brain.offline_since = None;
            self.brain_system_cut("offline-ended", "soft");
            self.go_brainless("offline-ended", false);
        }
        if !enabled {
            if let Some(w) = self.warden.as_mut() {
                w.link(true);
            }
            self.warden_follow();
        }
        self.record(
            "ai.brain.offline-setting",
            "ai",
            "info",
            None,
            if enabled { "Auto mode turned on" } else { "Auto mode turned off" },
        );
        self.dirty = true;
    }

    /// The `heart.brain` view (brain.schema.json).
    pub(crate) fn brain_view(&self) -> Value {
        let state = self.brain_state();
        let s = &self.st.brain;
        let mut v = json!({"state": state, "restoreNeedsOwner": self.restore_needs_owner(), "rejectedAnswers": s.rejected,
            "cutEpoch": s.cuts.epoch, "cuts": s.cuts.view(),
            "offline": {"enabled": s.offline_enabled, "maxSec": s.offline_max_sec.min(self.offline_cap_sec())}});
        if !s.pending.is_empty() {
            v["pendingLifts"] = json!(s
                .pending
                .iter()
                .map(|p| json!({"id": p["lift"]["id"], "cut": p["lift"]["cut"]}))
                .collect::<Vec<_>>());
        }
        if let Some(since) = &s.since {
            v["since"] = json!(since);
        }
        if state == "brainless" {
            // brain.schema.json `why`: the newest cut of everything says why;
            // a system cut gives its own reason.
            let full = s.cuts.cuts.iter().rev().find(|c| c.kind == "brain-off");
            let why = match full {
                Some(c) if c.role == "system" && c.why == "ai-off" => "warden-cut".to_string(),
                Some(c) if c.role == "system" && c.why == "tamper" => "warden-tamper".to_string(),
                Some(c) if c.role == "system" && crate::switch::OWN_WHY.contains(&c.why.as_str()) => c.why.clone(),
                Some(c) if c.role == "system" => "cut".to_string(),
                Some(_) => "brain-off".to_string(),
                None if self.brain.lease.is_some() && !s.cuts.cuts.is_empty() => "revoked".to_string(),
                None => match s.why.as_deref() {
                    Some(w @ ("lease-expired" | "drill" | "warden-cut" | "warden-tamper" | "invalid-lease")) => {
                        w.to_string()
                    }
                    _ => "no-lease".to_string(),
                },
            };
            v["why"] = json!(why);
        }
        if let Some(l) = &self.brain.lease {
            let left = l.until.saturating_sub(self.brain.mono);
            v["lease"] = json!({"id": l.id, "models": l.models, "uses": self.brain_uses(), "expiresAt": rfc3339(self.now + left)});
        }
        if let Some(since) = self.brain.offline_since {
            v["offline"]["uses"] = json!(self.brain_uses());
            let left = (since + self.offline_ms()).saturating_sub(self.brain.mono);
            v["offline"]["endsAt"] = json!(rfc3339(self.now + left));
        }
        let cc = self.cc_pinned();
        if cc.is_object() {
            v["commandCenter"] = cc;
        }
        if let Some(n) = &s.cc_next {
            v["commandCenterNext"] = json!({"url": n["url"], "keys": n["keys"], "since": n["since"]});
        }
        if let Some(w) = &self.warden {
            v["warden"] = json!({"key": w.key(), "class": w.class(), "state": w.state(), "power": w.power(),
                "keyReleased": w.key_released(), "drillFailed": w.drill_failed(), "light": w.light()});
        }
        v
    }
}

/// Checks `card.brain.offline.envelopes` (API Standard 7.4 rule 19.4): an
/// object of at most 16 named envelopes, each name as a lease's
/// `offline.envelope` writes it, each an object of at most 64 targets, each
/// target's entry a change envelope (Core Standard, Section 7.4).
///
/// # Errors
/// Says what is wrong; the system does not start.
pub(crate) fn check_offline_envelopes(named: &Value) -> Result<(), String> {
    let Some(map) = named.as_object().filter(|m| m.len() <= 16) else {
        return Err("card.brain.offline.envelopes is an object of at most 16 named envelopes".into());
    };
    for (name, targets) in map {
        if name.len() > 64 || !crate::switch::envelope_name_ok(name) {
            return Err(format!("card.brain.offline.envelopes: {name} is not a name (a-z, 0-9, -)"));
        }
        let Some(targets) = targets.as_object().filter(|t| !t.is_empty() && t.len() <= 64) else {
            return Err(format!("card.brain.offline.envelopes.{name} is an object of 1 to 64 targets"));
        };
        for (target, env) in targets {
            crate::trust::check_envelope(env)
                .map_err(|e| format!("card.brain.offline.envelopes.{name}.{target}: {e}"))?;
        }
    }
    Ok(())
}
