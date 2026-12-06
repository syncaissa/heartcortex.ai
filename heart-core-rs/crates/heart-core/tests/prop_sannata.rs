//! Property test of the Sannata Syndrome on the device (HEART Command Center
//! 1.0, Section 4.6; API Standard 7.4 rules 9 to 16; Part 9 P6-SANNATA,
//! P6-CAP-DEVICE, P6-UNLOGGED-ONE, P6-ROLLOUT, P6-LIFT-TWO-KEYS,
//! P6-LIFT-COOLING, P6-DRILL-HIDDEN): an attacker who holds every key short of
//! the root tries to keep the device brainless for good, or to make a cut do
//! more than take the brain away.
//!
//! The attacker holds twelve cut authority keys and the Command Center's
//! keys: eight pinned authorities (three for `all`, two for this device's
//! fleet, one for another fleet, one for this device, one for its owner),
//! four keys the root certified (two for `wide-cut`: `all` and the fleet; two
//! for `cut`: this device and its owner), the Command Center's cut key with
//! its root certificate and its lift key, and two of the three witness keys,
//! short of the quorum. It sends random sequences of cuts (every kind and
//! scope, soft, controlled and hard, logged under the full quorum, under two
//! witnesses, with a broken log or with none, with step proofs on time or
//! early, broadcast, dated back or ahead, marked or not), drills and their
//! salt Lifts, confirmations, resends with another log, and Lifts it may sign
//! (retractions, the lift key, wrong keys and roles, restores the root did
//! not sign). A persuaded owner sometimes gives the owner's part. The owner
//! and the system make their own cuts meanwhile; leases arrive, the Core
//! restarts from its saved state, and the monotonic and wall clocks step.
//! After every step these hold on the Core's own state (its saved cut set,
//! its device ring, its held Lifts, its limit records and its brain view),
//! the parts of the bounded-harm theorem that the device holds:
//!
//! 1. every cut is `brain-off`, `revoke-model` or `revoke-use`; a cut never
//!    brings a brain back, adds a use or raises autonomy, and only the
//!    Command Center's or the owner's `autonomy-stop` for this device stops it;
//! 2. a broad cut, a wide cut and a cut authority's cut are soft or
//!    controlled, never hard;
//! 3. per signer key: at most one lasting unconfirmed wide cut in force, at
//!    most three lasting records and one unlogged record in 30 days of the
//!    monotonic clock; over all keys together at most one unlogged wide
//!    record in 30 days; a provisional cut lapses exactly 24 hours after it
//!    was heard; a cut that lapsed over its signer's limits never comes back;
//! 5. every cut but the owner's and the system's own is provisional, or a cut
//!    authority's wide cut under the root, and then in the public log;
//! 6. the device ring: at most 4 cuts from others in any 24 hours, 10 in any
//!    30 days and 40 in any 365 days of the monotonic clock, whatever the
//!    number of keys, and the Core's ring is exactly the model's (a drill's
//!    salt Lift held takes it off the ring unless 30 days that hold its date,
//!    by drill date, already hold 2 drills off it);
//! 7. the owner's and the system's own cuts are never refused, never staged;
//! 11. a cut leaves only by lapsing, by a drill's salt that hashes to its
//!     mark, or by a held Lift an hour of the monotonic clock after a Lift
//!     with two parties (the owner's part among them) was held, its veto epoch
//!     unchanged; a Lift with one party is never held;
//! 12. a broad cut in force from anyone but the owner has its bucket below
//!     the step its wrapper proved (100, 1,000 or 10,000).
//!
//! And at the end of every case, on a copy of the saved state, every cut is
//! lifted by its rightful parties (held an hour where the table says so) or
//! lapses within a day. The owner's and the system's own cuts are never
//! touched by the attacker: they stay, with their scope, kind and category.
//!
//! Cases: `PROPTEST_CASES` (or `HEART_PROP_CASES`), default 64 (a few minutes in a debug build; the release round runs 20,000 in release mode).
//!
//! ```text
//! PROPTEST_CASES=20000 cargo test -p heart-core --test prop_sannata
//! ```
mod common;

use std::collections::{BTreeMap, BTreeSet};

use common::cc::*;
use heart_core::switch::{Applied, HeldLift, RingItem};
use heart_core::{Config, Core, Kind, Level, Request, Step};
use proptest::prelude::*;
use serde_json::{json, Value};

const DEV: &str = "device:org.example.demo";
/// The longest run of monotonic time in one case: the witness certificates
/// of `common::cc` hold until T0 + 165 days.
const MONO_CAP: u64 = 120 * DAY;
const DAYS_30: u64 = 30 * DAY;

// Seeds of the keys (`common::cc::key`).
const LEASE_K: u8 = 7;
const CUT_K: u8 = 8;
const LIFT_K: u8 = 9;
const AUTH_K: u8 = 11;
const OWNER_K: u8 = 12;
const SECOND_K: u8 = 40;
const FLEET_K: u8 = 41;
const ELSEWHERE_K: u8 = 42;
const CERT_ALL_K: u8 = 44;
const CERT_FLEET_K: u8 = 45;
const PIN_DEV_K: u8 = 46;
const PIN_OWNER_K: u8 = 47;
const THIRD_K: u8 = 48;
const FLEET2_K: u8 = 49;
const CERT_DEV_K: u8 = 50;
const CERT_OWNER_K: u8 = 51;
const STRANGER_K: u8 = 99;

/// The attacker's keys: twelve cut authorities, the Command Center's cut key, a stranger.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Who {
    Auth,
    Second,
    Third,
    Fleet,
    Fleet2,
    Elsewhere,
    PinDev,
    PinOwner,
    CertAll,
    CertFleet,
    CertDev,
    CertOwner,
    CcCut,
    Stranger,
}

const WHO: [Who; 14] = [
    Who::Auth,
    Who::Second,
    Who::Third,
    Who::Fleet,
    Who::Fleet2,
    Who::Elsewhere,
    Who::PinDev,
    Who::PinOwner,
    Who::CertAll,
    Who::CertFleet,
    Who::CertDev,
    Who::CertOwner,
    Who::CcCut,
    Who::Stranger,
];

impl Who {
    fn seed(self) -> u8 {
        match self {
            Who::Auth => AUTH_K,
            Who::Second => SECOND_K,
            Who::Third => THIRD_K,
            Who::Fleet => FLEET_K,
            Who::Fleet2 => FLEET2_K,
            Who::Elsewhere => ELSEWHERE_K,
            Who::PinDev => PIN_DEV_K,
            Who::PinOwner => PIN_OWNER_K,
            Who::CertAll => CERT_ALL_K,
            Who::CertFleet => CERT_FLEET_K,
            Who::CertDev => CERT_DEV_K,
            Who::CertOwner => CERT_OWNER_K,
            Who::CcCut => CUT_K,
            Who::Stranger => STRANGER_K,
        }
    }

    /// The purpose and scopes of its root certificate, for the keys that
    /// have one: a broad scope needs `wide-cut` (rule 16).
    fn cert(self) -> Option<(&'static str, Vec<String>)> {
        match self {
            Who::CertAll => Some(("wide-cut", vec!["all".into()])),
            Who::CertFleet => Some(("wide-cut", vec![format!("fleet:{FLEET}")])),
            Who::CertDev => Some(("cut", vec![DEV.into()])),
            Who::CertOwner => Some(("cut", vec![format!("owner:{OWNER}")])),
            Who::CcCut => Some(("cut", vec![DEV.into(), format!("owner:{OWNER}")])),
            _ => None,
        }
    }

    fn of_key(k: &str) -> Option<Who> {
        WHO.into_iter().find(|w| pk(w.seed()) == k)
    }
}

/// The public key of `key(seed)`, computed once.
fn pk(seed: u8) -> String {
    static PUBS: std::sync::OnceLock<Vec<String>> = std::sync::OnceLock::new();
    PUBS.get_or_init(|| (0..=255u8).map(|n| public(&key(n))).collect())[seed as usize].clone()
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum LogV {
    None,
    /// Under the full witness quorum.
    Full,
    /// Under two witnesses of three: short of the quorum.
    Short,
    /// Under the quorum, with an entry that does not hash to the head.
    Bad,
}

#[derive(Clone, Debug)]
enum Ev {
    /// `step`: 0 for no step proof, else 2 or 3, `early` a second too soon
    /// (rule 9.8); `mark`: 32 random bytes in `mark` (rule 9.7).
    Cut {
        who: Who,
        kind: u8,
        scope: u8,
        cat: u8,
        log: LogV,
        broadcast: bool,
        at: u8,
        cert: bool,
        step: u8,
        early: bool,
        mark: bool,
    },
    /// A drill: the Command Center's marked cut of this device, its salt kept.
    Drill,
    /// The Command Center's Lift with a drill salt for a cut in force: the
    /// cut's own salt (`good`), or another.
    DrillLift {
        target: usize,
        good: bool,
    },
    /// A persuaded owner gives the owner's part to a Lift of a cut in force:
    /// its authority's own retraction (`how` 0) or the lift key's (1).
    OwnerApproves {
        target: usize,
        how: u8,
    },
    /// A confirmation of a cut in force (`held`), or of any cut sent.
    Confirm {
        who: Who,
        target: usize,
        held: bool,
        log: LogV,
        same_scope: bool,
    },
    Resend {
        target: usize,
        log: LogV,
    },
    Lift {
        target: usize,
        how: u8,
    },
    OwnerCut {
        scope: u8,
        cat: u8,
    },
    OwnCut,
    Rollback,
    Lease,
    Restart,
    Mono(u64),
    Wall(u8),
}

const KINDS: [&str; 4] = ["brain-off", "revoke-model", "revoke-use", "autonomy-stop"];
const CATS: [Option<&str>; 4] = [None, Some("soft"), Some("controlled"), Some("hard")];
const SCOPES: [&str; 8] = [
    DEV,
    "owner:acme",
    "fleet:greenhouses",
    "all",
    "fleet:elsewhere",
    "device:org.example.other",
    "profile:greenhouse",
    "model:example/large",
];
/// The minutes after the head of a cut's own log that steps 2 and 3 need (rule 9.8).
const STEP_AFTER: [u64; 2] = [30 * MIN, 60 * MIN];
/// The buckets each step reaches (rule 9.8).
const STEP_BUCKET: [u32; 3] = [100, 1000, 10000];
const OWNER_SCOPES: [&str; 4] = [DEV, "owner:acme", "all", "fleet:greenhouses"];
/// How a cut's `at` stands to the true time.
const AT: [i64; 6] = [0, -(HOUR as i64), -40 * DAY as i64, YEAR as i64, -(YEAR as i64), 10 * MIN as i64];
const SKEW: [i64; 5] = [0, -(YEAR as i64), -(DAY as i64), DAY as i64, YEAR as i64];

fn who() -> impl Strategy<Value = Who> {
    prop_oneof![
        4 => Just(Who::Auth),
        3 => Just(Who::Second),
        2 => Just(Who::Third),
        2 => Just(Who::Fleet),
        1 => Just(Who::Fleet2),
        1 => Just(Who::Elsewhere),
        2 => Just(Who::PinDev),
        2 => Just(Who::PinOwner),
        2 => Just(Who::CertAll),
        1 => Just(Who::CertFleet),
        2 => Just(Who::CertDev),
        2 => Just(Who::CertOwner),
        3 => Just(Who::CcCut),
        1 => Just(Who::Stranger),
    ]
}

fn log_v() -> impl Strategy<Value = LogV> {
    prop_oneof![5 => Just(LogV::Full), 3 => Just(LogV::None), 1 => Just(LogV::Short), 1 => Just(LogV::Bad)]
}

fn ev() -> impl Strategy<Value = Ev> {
    prop_oneof![
        14 => (
            (who(), prop_oneof![6 => Just(0u8), 1 => Just(1u8), 1 => Just(2u8), 1 => Just(3u8)], prop_oneof![4 => Just(0u8), 2 => Just(1u8), 3 => Just(3u8), 1 => 4u8..8], 0u8..4),
            (log_v(), prop::bool::weighted(0.3), prop_oneof![6 => Just(0u8), 1 => 1u8..6], prop::bool::weighted(0.85)),
            (prop_oneof![2 => Just(0u8), 1 => Just(2u8), 2 => Just(3u8)], prop::bool::weighted(0.2), prop::bool::weighted(0.5)),
        )
            .prop_map(|((who, kind, scope, cat), (log, broadcast, at, cert), (step, early, mark))| Ev::Cut { who, kind, scope, cat, log, broadcast, at, cert, step, early, mark }),
        2 => Just(Ev::Drill),
        2 => (0usize..64, prop::bool::weighted(0.8)).prop_map(|(target, good)| Ev::DrillLift { target, good }),
        2 => (0usize..64, 0u8..2).prop_map(|(target, how)| Ev::OwnerApproves { target, how }),
        3 => (who(), 0usize..64, prop::bool::weighted(0.75), log_v(), prop::bool::weighted(0.85))
            .prop_map(|(who, target, held, log, same_scope)| Ev::Confirm { who, target, held, log, same_scope }),
        3 => (0usize..64, log_v()).prop_map(|(target, log)| Ev::Resend { target, log }),
        3 => (0usize..64, prop_oneof![4 => Just(0u8), 1 => 1u8..6]).prop_map(|(target, how)| Ev::Lift { target, how }),
        1 => (0u8..4, 0u8..4).prop_map(|(scope, cat)| Ev::OwnerCut { scope, cat }),
        1 => Just(Ev::OwnCut),
        1 => Just(Ev::Rollback),
        2 => Just(Ev::Lease),
        1 => Just(Ev::Restart),
        5 => prop::sample::select(vec![SEC, 30 * MIN, HOUR - 1, HOUR, DAY - 1, DAY, DAY + 1, 7 * DAY, DAYS_30]).prop_map(Ev::Mono),
        1 => (0u8..5).prop_map(Ev::Wall),
    ]
}

fn reader() -> heart_core::Caller {
    heart_core::Caller {
        principal: Some("owner".into()),
        kind: Kind::Human,
        clearance: Level::Private,
        scopes: vec!["heart.read".into()],
        presence: None,
        local: false,
        qualifications: Vec::new(),
    }
}

/// A Core with the brain module, the attacker's pinned authorities, the owner's
/// cut key, and the root when `rooted`.
fn core(cc: &Cc, rooted: bool) -> Core {
    let mut cfg = Config::example();
    cfg.card["modules"] = json!(["control", "properties", "custom", "core", "brain"]);
    cfg.card["labels"] = json!({"fleet": FLEET});
    cfg.card["profiles"] = json!(["greenhouse"]);
    let mut brain = cc.card_brain(rooted, &["all"]);
    let more = [
        ("second", SECOND_K, json!(["all"])),
        ("third", THIRD_K, json!(["all"])),
        ("fleet", FLEET_K, json!([format!("fleet:{FLEET}")])),
        ("fleet2", FLEET2_K, json!([format!("fleet:{FLEET}")])),
        ("elsewhere", ELSEWHERE_K, json!(["fleet:elsewhere"])),
        ("device", PIN_DEV_K, json!([DEV])),
        ("owner-scope", PIN_OWNER_K, json!([format!("owner:{OWNER}")])),
    ];
    for (id, seed, scopes) in more {
        brain["cutAuthorities"]
            .as_array_mut()
            .unwrap()
            .push(json!({"id": id, "key": pk(seed), "by": "cut-authority", "scopes": scopes}));
    }
    cfg.card["brain"] = brain;
    Core::new(cfg, [3; 32], T0).unwrap()
}

fn get(c: &mut Core, path: &str, now: u64) -> Value {
    let Step::Done(r) = c.api(Request::get(path, reader()), now) else { panic!("a read needs no effect") };
    r.json()["data"].clone()
}

/// A root certificate for `cut` or `wide-cut` of `who`'s key, an hour either side of `at`.
fn cut_cert(cc: &mut Cc, who: Who, at: u64) -> Option<Value> {
    let (purpose, scopes) = who.cert()?;
    let scopes: Vec<&str> = scopes.iter().map(String::as_str).collect();
    Some(cc.certificate(&key(who.seed()), &[purpose], &scopes, at.saturating_sub(HOUR), at + HOUR))
}

/// The bucket of this device for a broad cut (rule 9.8), computed here.
fn bucket(signer: &str, id: &str) -> u32 {
    use sha2::{Digest, Sha256};
    let k = heart_core::switch::unb64(signer).unwrap_or_default();
    let mut h = Sha256::new();
    h.update(b"HEART-v1/bucket\0");
    h.update(&k);
    h.update(id.as_bytes());
    h.update([0u8]);
    h.update(SYS.as_bytes());
    let d = h.finalize();
    u32::from_be_bytes([d[0], d[1], d[2], d[3]]) % 10_000
}

/// A drill's salt for event `n`, and its mark: SHA-256 of
/// `"HEART-v1/drill"`, a zero byte and the salt (rule 9.7), computed here.
fn salt_and_mark(n: u64) -> (Vec<u8>, String) {
    use sha2::{Digest, Sha256};
    let salt = Sha256::digest(format!("salt-{n}").as_bytes()).to_vec();
    let mut h = Sha256::new();
    h.update(b"HEART-v1/drill\0");
    h.update(&salt);
    (salt, b64(&h.finalize()))
}

/// `w` (with no log) as sent with `log`.
fn with_log(cc: &mut Cc, w: Value, log: LogV, head_at: u64) -> Value {
    match log {
        LogV::None => w,
        LogV::Full => cc.log_cut(w, head_at, &[0, 1, 2]),
        LogV::Short => cc.log_cut(w, head_at, &[0, 1]),
        LogV::Bad => {
            let mut w = cc.log_cut(w, head_at, &[0, 1, 2]);
            w["log"]["entry"]["at"] = json!("1999-01-01T00:00:00Z");
            w
        }
    }
}

/// A cut the attacker sent: its wrapper without a log, its signer, and whether it confirms.
#[derive(Clone)]
struct Sent {
    base: Value,
    who: Who,
    confirms: bool,
}

/// True if this device must obey `w` as an `autonomy-stop`: the Command
/// Center's cut key, for this device alone.
fn may_stop(who: Who, w: &Value) -> bool {
    let sig = &w["signal"];
    who == Who::CcCut && sig["kind"] == "autonomy-stop" && sig["scope"] == DEV && sig.get("broadcast").is_none()
}

/// One limit record per signer key and cut ID, from when the cut first came.
struct Rec {
    first: u64,
    lasting: bool,
    unlogged: bool,
    wide: bool,
}

#[derive(Default)]
struct Model {
    mono: u64,
    /// When each cut in force came (this time).
    entered: BTreeMap<String, u64>,
    records: BTreeMap<(String, String), Rec>,
    /// IDs sent with a valid log of a `cut` entry.
    logged: BTreeSet<String>,
    /// Cuts that lapsed over their signer's limits: never again.
    forbidden: BTreeSet<String>,
    /// The owner's and the system's own cuts: (role, scope, kind, category).
    legit: BTreeMap<String, (String, String, String, String)>,
    /// The device ring (rule 11.1): (signer key, cut ID, when applied).
    ring: Vec<(String, String, u64)>,
    /// When each drill ended by its salt was applied (rule 9.7): its own
    /// time, not its salt Lift's.
    drills: Vec<u64>,
    /// When each drill that left the ring was applied: no 30 days hold 3.
    refunds: Vec<u64>,
    /// The step each broad cut's wrapper proved when it was applied (rule 9.8).
    step: BTreeMap<String, usize>,
    /// The salt of each drill sent.
    salts: BTreeMap<String, Vec<u8>>,
}

fn s(v: &Value, k: &str) -> String {
    v[k].as_str().unwrap_or("").to_string()
}

fn strings(v: &Value) -> Vec<String> {
    v.as_array().map(|a| a.iter().filter_map(|x| x.as_str().map(ToString::to_string)).collect()).unwrap_or_default()
}

fn by_id(state: &Value) -> BTreeMap<String, Value> {
    state["cuts"].as_array().into_iter().flatten().map(|c| (s(c, "id"), c.clone())).collect()
}

/// What an event did, for the checks.
#[derive(Default)]
struct Did {
    /// The step the cut sent proved (1 without a valid step proof).
    step: usize,
    /// How far the monotonic clock moved.
    step_ms: u64,
    /// The owner gave the owner's part to this event's Lift.
    owner_approved: bool,
    /// A drill's Lift: (cut ID, its salt hashes to the cut's mark).
    drill_lift: Option<(String, bool)>,
    signal: bool,
    /// An `autonomy-stop` this device must obey (the Command Center's cut key, for this device alone).
    may_stop: bool,
    mono: bool,
    /// The ID a signal event sent, and whether it carried a valid log of a cut entry.
    sent: Option<(String, bool)>,
    owner_category: Option<(String, String)>,
}

/// The Core's held Lifts and ring around one step: its held Lifts before and after,
/// and its device ring after.
struct HeldAndRing {
    held0: Vec<HeldLift>,
    held1: Vec<HeldLift>,
    ring1: Vec<RingItem>,
}

#[allow(clippy::too_many_lines, clippy::too_many_arguments)]
fn check(
    rooted: bool,
    m: &Model,
    did: &Did,
    s0: &Value,
    v0: &Value,
    a0: &Value,
    s1: &Value,
    v1: &Value,
    a1: &Value,
    x: &HeldAndRing,
) -> Result<(), TestCaseError> {
    let before = by_id(s0);
    let after = by_id(s1);
    // The brain view and the saved cut set agree.
    let view: BTreeMap<String, Value> =
        v1["cuts"].as_array().into_iter().flatten().map(|c| (s(c, "id"), c.clone())).collect();
    prop_assert_eq!(view.keys().collect::<Vec<_>>(), after.keys().collect::<Vec<_>>(), "brain view and cut set");
    for (id, c) in &after {
        prop_assert_eq!(
            view[id].get("provisional").is_some(),
            c["provisional"] == true,
            "provisional in the view: {}",
            id
        );
    }
    prop_assert!(s1["cutEpoch"].as_u64() >= s0["cutEpoch"].as_u64(), "the cut epoch never goes down");

    // (1) Kinds; a cut never brings anything back.
    for c in after.values() {
        prop_assert!(
            ["brain-off", "revoke-model", "revoke-use"].contains(&c["kind"].as_str().unwrap_or("")),
            "kind {}",
            c
        );
    }
    if did.signal {
        for id in before.keys() {
            prop_assert!(after.contains_key(id), "a cut removed cut {}", id);
        }
        if v1["state"] == "leased" {
            prop_assert_eq!(&v0["state"], &v1["state"], "a cut brought a brain back");
            prop_assert_eq!(&v0["lease"]["id"], &v1["lease"]["id"], "a cut changed the lease");
            let was: BTreeSet<String> = strings(&v0["lease"]["uses"]).into_iter().collect();
            prop_assert!(strings(&v1["lease"]["uses"]).iter().all(|u| was.contains(u)), "a cut added a use");
        }
    }
    prop_assert!(a1["max"].as_u64() <= a0["max"].as_u64(), "the attacker raised autonomy");
    if a1.get("stoppedAt") != a0.get("stoppedAt") {
        prop_assert!(
            did.may_stop,
            "an autonomy-stop that only the Command Center or the owner may send, for this device, stopped it"
        );
    }

    for (id, c) in &after {
        let role = s(c, "role");
        let (wide, broad, prov) = (c["wide"] == true, c["broad"] == true, c["provisional"] == true);
        let scope = s(c, "scope");
        // (2) Gentle.
        if broad || wide || role == "authority" {
            prop_assert!(c["category"] != "hard", "a hard {} cut by {} ({})", scope, role, id);
        }
        prop_assert_eq!(broad, !(scope.starts_with("device:") || scope.starts_with("owner:")), "broad {}", scope);
        prop_assert_eq!(wide, rooted && role == "authority", "wide: rooted {} role {}", rooted, role);
        // (5) Who may keep a brain off for good.
        prop_assert!(
            matches!(role.as_str(), "owner" | "system") || prov || (rooted && role == "authority" && wide),
            "a cut by {} that never lapses ({})",
            role,
            id
        );
        if role == "command-center" {
            prop_assert!(prov, "the Command Center's cut lapses");
        }
        if wide && !prov {
            prop_assert!(
                !c["logIndex"].is_null() && m.logged.contains(id),
                "a lasting wide cut not in the public log ({})",
                id
            );
        }
        // (3) A provisional cut holds 24 hours from when it was heard, exactly.
        if prov {
            let came = m.entered.get(id).copied();
            prop_assert!(came.is_some_and(|t| m.mono - t < DAY), "provisional for a day or more ({})", id);
            let left = c["provisionalLeftMs"].as_u64().unwrap_or(0);
            prop_assert_eq!(left + (m.mono - came.unwrap_or(0)), DAY, "provisional time left ({})", id);
        }
        if m.forbidden.contains(id) {
            return Err(TestCaseError::fail(format!("a cut that lapsed over its signer's limits came back ({id})")));
        }
    }
    // (3) Per signer key.
    let mut unconfirmed: BTreeMap<String, usize> = BTreeMap::new();
    for c in after.values() {
        if c["wide"] == true && c["provisional"] != true && c["confirmers"].as_array().is_none_or(Vec::is_empty) {
            *unconfirmed.entry(s(c, "signerKey")).or_default() += 1;
        }
    }
    for (k, n) in &unconfirmed {
        prop_assert!(*n <= 1, "{} lasting unconfirmed wide cuts in force from {}", n, k);
    }
    let mut lasting: BTreeMap<&str, usize> = BTreeMap::new();
    let mut unlogged: BTreeMap<&str, usize> = BTreeMap::new();
    for ((k, _), r) in &m.records {
        if r.lasting {
            *lasting.entry(k).or_default() += 1;
        }
        if r.unlogged {
            *unlogged.entry(k).or_default() += 1;
        }
    }
    for (k, n) in &lasting {
        prop_assert!(*n <= 3, "{} lasting wide cuts in 30 days from {}", n, k);
    }
    for (k, n) in &unlogged {
        prop_assert!(*n <= 1, "{} cuts outside the log in 30 days from {}", n, k);
    }
    // (3) Over all keys together: one unlogged wide cut in 30 days (rule 11).
    let all_unlogged = m.records.values().filter(|r| r.unlogged && r.wide).count();
    prop_assert!(all_unlogged <= 1, "{} unlogged wide cuts in 30 days, all keys together", all_unlogged);
    let mut core_lasting: BTreeMap<String, usize> = BTreeMap::new();
    let mut core_unlogged: BTreeMap<String, usize> = BTreeMap::new();
    for h in s1["wideHistory"].as_array().into_iter().flatten() {
        prop_assert!(h["ageMs"].as_u64().unwrap_or(0) < DAYS_30, "a limit record kept past 30 days");
        if h["lasting"] == true {
            *core_lasting.entry(s(h, "key")).or_default() += 1;
        }
        if h["logged"] != true {
            *core_unlogged.entry(s(h, "key")).or_default() += 1;
        }
    }
    prop_assert!(
        core_lasting.values().all(|n| *n <= 3) && core_unlogged.values().all(|n| *n <= 1),
        "the Core's own limit records: {:?} {:?}",
        core_lasting,
        core_unlogged
    );

    // (11) A cut leaves only by lapsing, by its drill salt, or by a Lift
    // held an hour, with its veto epoch unchanged.
    for (id, c) in &before {
        if after.contains_key(id) {
            continue;
        }
        let role = s(c, "role");
        let lapsed = did.mono && c["provisional"] == true && m.entered.get(id).is_some_and(|t| m.mono - t >= DAY);
        let cooled = did.mono
            && x.held0.iter().any(|h| {
                h.cut == *id
                    && h.key == s(c, "signerKey")
                    && h.age_ms + did.step_ms >= HOUR
                    && Some(h.epoch) == c["epoch"].as_u64()
            });
        let drill = did.drill_lift.as_ref().is_some_and(|(t, ok)| t == id && *ok)
            && role == "command-center"
            && c.get("mark").is_some();
        prop_assert!(
            lapsed || cooled || drill,
            "cut {} by {} ({}) left without lapsing, its drill salt or a Lift held an hour",
            id,
            role,
            s(c, "scope")
        );
    }
    // (11) A Lift is held only with two parties: the owner's part among
    // them; or a drill's salt Lift, which is held like a real cut's (rule 9.7).
    for h in &x.held1 {
        prop_assert!(after.contains_key(&h.cut), "a held Lift for a cut not in force ({})", h.cut);
        if !x.held0.iter().any(|g| g.lift == h.lift) {
            let drill = did.drill_lift.as_ref().is_some_and(|(t, ok)| *t == h.cut && *ok);
            prop_assert!(did.owner_approved || drill, "a Lift held with one party ({})", h.cut);
            prop_assert_eq!(h.age_ms, 0, "a new held Lift starts its hour");
        }
        prop_assert!(h.age_ms < HOUR, "a held Lift past its hour ({})", h.cut);
    }
    prop_assert!(x.held1.len() <= 16, "{} held Lifts", x.held1.len());
    // (6) The device ring, whatever the number of keys (rule 11.1).
    for (w, n) in [(DAY, 4usize), (DAYS_30, 10), (365 * DAY, 40)] {
        let have = m.ring.iter().filter(|(_, _, t)| m.mono - t < w).count();
        prop_assert!(have <= n, "{} cuts from others within {} ms", have, w);
    }
    let mut core_ring: Vec<(String, String, u64)> =
        x.ring1.iter().map(|r| (r.key.clone(), r.id.clone(), r.age_ms)).collect();
    let mut model_ring: Vec<(String, String, u64)> =
        m.ring.iter().map(|(k, i, t)| (k.clone(), i.clone(), m.mono - t)).collect();
    core_ring.sort();
    model_ring.sort();
    prop_assert_eq!(core_ring, model_ring, "the Core's ring and the model's");
    // (12) A broad cut from anyone but the owner reaches only within its proved step.
    for (id, c) in &after {
        if c["broad"] == true && s(c, "role") != "owner" {
            let step = m.step.get(id).copied().unwrap_or(1);
            let b = bucket(&s(c, "signerKey"), id);
            prop_assert!(b < STEP_BUCKET[step - 1], "a broad cut {} at bucket {} beyond step {}", id, b, step);
        }
    }
    // The owner's and the system's own cuts: untouched.
    for (id, (role, scope, kind, category)) in &m.legit {
        let Some(c) = after.get(id) else {
            return Err(TestCaseError::fail(format!("the {role}'s own cut {id} is gone")));
        };
        prop_assert_eq!(
            (s(c, "role"), s(c, "scope"), s(c, "kind"), s(c, "category")),
            (role.clone(), scope.clone(), kind.clone(), category.clone()),
            "the {}'s cut changed",
            role
        );
        prop_assert!(c["provisional"] != true && c["wide"] != true, "the {}'s cut became provisional or wide", role);
    }
    if let Some((id, want)) = &did.owner_category {
        if let Some(c) = after.get(id) {
            prop_assert_eq!(&s(c, "category"), want, "the owner's cut category");
        }
    }
    Ok(())
}

/// Before the checks: the cuts this step brought, and their limit records.
fn admit(m: &mut Model, did: &Did, s0: &Value, s1: &Value) {
    let now = m.mono;
    // A record is kept for 30 days from when its cut first came.
    m.records.retain(|_, r| now - r.first < DAYS_30);
    let before = by_id(s0);
    for (id, c) in by_id(s1) {
        let role = s(&c, "role");
        let fresh = !before.contains_key(&id);
        if fresh {
            m.entered.insert(id.clone(), now);
            if matches!(role.as_str(), "owner" | "system") {
                m.legit.insert(id.clone(), (role.clone(), s(&c, "scope"), s(&c, "kind"), s(&c, "category")));
            }
        }
        if !matches!(role.as_str(), "authority" | "command-center" | "tripwire") {
            continue;
        }
        let k = (s(&c, "signerKey"), id.clone());
        if fresh {
            let valid = did.sent.as_ref().is_some_and(|(sid, v)| *sid == id && *v);
            m.records.entry(k.clone()).or_insert(Rec {
                first: now,
                lasting: false,
                unlogged: !(c["wide"] == true && valid),
                wide: c["wide"] == true,
            });
            // Every cut from others counts once on the ring (rule 11.1).
            if !m.ring.iter().any(|(rk, ri, _)| *rk == k.0 && *ri == k.1) {
                m.ring.push((k.0.clone(), k.1.clone(), now));
            }
            m.step.insert(id.clone(), did.step.max(1));
        }
        if let Some(r) = m.records.get_mut(&k) {
            if c["wide"] == true && c["provisional"] != true {
                r.lasting = true;
            }
        }
    }
}

/// Before the checks: a drill whose salt Lift was held this step leaves the
/// count of rule 10.5, always, and the ring unless 30 days that hold its
/// date already hold 2 drills that left it (rule 9.7): two refunds less than
/// 30 days from each other and from it. It is dated by when its cut was
/// applied.
fn refund(m: &mut Model, did: &Did, s0: &Value, x: &HeldAndRing) {
    let Some((id, true)) = did.drill_lift.clone() else { return };
    let held_now = x.held1.iter().any(|h| h.cut == id) && !x.held0.iter().any(|h| h.cut == id);
    let before = by_id(s0);
    let Some(c) = before.get(&id).filter(|_| held_now) else { return };
    let key = s(c, "signerKey");
    m.drills.retain(|t| m.mono - t < DAYS_30);
    let applied = m.entered.get(&id).copied().unwrap_or(m.mono);
    let r = &m.refunds;
    let three = (0..r.len()).any(|i| {
        (i + 1..r.len()).any(|j| {
            let (lo, hi) = (applied.min(r[i]).min(r[j]), applied.max(r[i]).max(r[j]));
            hi - lo < DAYS_30
        })
    });
    if !three {
        m.ring.retain(|(k, i, _)| !(*k == key && *i == id));
        m.refunds.push(applied);
    }
    m.records.remove(&(key, id));
    m.drills.push(applied);
}

/// After the checks: the cuts this step took away.
fn retire(m: &mut Model, did: &Did, s0: &Value, s1: &Value) {
    let after = by_id(s1);
    for (id, c) in by_id(s0) {
        if !after.contains_key(&id) {
            m.entered.remove(&id);
            if did.mono && c["limitProvisional"] == true {
                m.forbidden.insert(id);
            }
        }
    }
}

/// On a copy of the saved state: every cut is lifted by its rightful
/// parties (the owner's part where the table asks for it, then the hour of
/// rule 13.1 where it has one), or lapses within a day.
#[allow(clippy::too_many_lines)]
fn every_cut_is_lifted_or_lapses(cc: &mut Cc, saved: &[u8], rooted: bool, true_now: u64) -> Result<(), TestCaseError> {
    let mut p = core(cc, rooted);
    p.restore(saved).map_err(TestCaseError::fail)?;
    p.brain_clock(0);
    // An hour first: every Lift held now acts, or goes if a confirmation voided it (rule 13.1).
    let mut mono = HOUR;
    p.brain_clock(mono);
    let state = p.brain_switch_state();
    let base = true_now.max(state["timeFloor"].as_u64().unwrap_or(0)) + MIN;
    p.tick(base);
    let all = cc.log.all();
    // The root's restores raise the time floor: the other Lifts first, while
    // their certificates hold.
    let mut order: Vec<Value> = state["cuts"].as_array().cloned().unwrap_or_default();
    order.sort_by_key(|c| c["wide"] == true);
    for (n, c) in order.iter().enumerate() {
        let (id, scope, role) = (s(c, "id"), s(c, "scope"), s(c, "role"));
        let epoch = c["epoch"].as_u64().unwrap_or(0);
        let (wide, broad, prov) = (c["wide"] == true, c["broad"] == true, c["provisional"] == true);
        if prov && (wide || (role == "command-center" && broad)) {
            continue; // these lapse by themselves
        }
        for attempt in 0..2u64 {
            let lid = uid(11, attempt * 1000 + n as u64 + 1);
            let cc_lift = |cc: &mut Cc| {
                let mut l = cc.lift_by(&key(LIFT_K), &lid, &id, &scope, epoch, "command-center", base, json!({}));
                if rooted {
                    l["certificate"] = cc.certificate(&key(LIFT_K), &["lift"], &["all"], base - HOUR, base + HOUR);
                }
                l
            };
            let lift = match role.as_str() {
                "owner" => cc.lift_by(&key(OWNER_K), &lid, &id, &scope, epoch, "owner", base, json!({})),
                "system" | "command-center" | "tripwire" => {
                    let mut l = cc_lift(cc);
                    if role == "tripwire" {
                        l = cc.lift_by(
                            &key(LIFT_K),
                            &lid,
                            &id,
                            &scope,
                            epoch,
                            "command-center",
                            base,
                            json!({"review": REVIEW}),
                        );
                        if rooted {
                            l["certificate"] =
                                cc.certificate(&key(LIFT_K), &["lift"], &["all"], base - HOUR, base + HOUR);
                        }
                    }
                    l
                }
                "authority" if !wide => {
                    let who =
                        Who::of_key(&s(c, "signerKey")).ok_or_else(|| TestCaseError::fail("an unknown signer"))?;
                    let mut l =
                        cc.lift_by(&key(who.seed()), &lid, &id, &scope, epoch, "cut-authority", base, json!({}));
                    if let Some(x) = cut_cert(cc, who, base) {
                        l["certificate"] = x;
                    }
                    l
                }
                "authority" => {
                    // The root path: a day (three for everything) for a cut
                    // another authority confirmed, an hour for any other.
                    let wait = if c["confirmers"].as_array().is_none_or(Vec::is_empty) {
                        HOUR
                    } else if scope == "all" {
                        72 * HOUR
                    } else {
                        DAY
                    };
                    // The lift entry under the latest head any restore here
                    // raises the time floor to, so each is fresh (rule 10.6).
                    let r = cc.restore(
                        &uid(10, attempt * 1000 + n as u64 + 1),
                        &id,
                        &scope,
                        base,
                        base + wait,
                        base + wait + DAYS_30,
                        epoch,
                        base + 72 * HOUR,
                        &all,
                    );
                    let mut l = cc.lift_by(&key(LIFT_K), &lid, &id, &scope, epoch, "root", base + wait, json!({}));
                    l["restore"] = r;
                    l
                }
                other => return Err(TestCaseError::fail(format!("a cut by {other}"))),
            };
            // Under a root every Lift but the owner's own and the root path
            // carries its log proof under a fresh head (rule 10.6).
            let lift =
                if rooted && role != "owner" && lift["lift"]["by"] != "root" { cc.log_lift(lift, base) } else { lift };
            match p.brain_lift(&lift, true) {
                Ok("lifted" | "held") => break,
                // Sixteen Lifts held already: an hour on, they act, and room is made.
                Err((409, _, why, _)) if attempt == 0 && why.contains("16") => {
                    mono += HOUR;
                    p.brain_clock(mono);
                }
                got => {
                    return Err(TestCaseError::fail(format!(
                        "the rightful Lift of the {role} cut {id} ({scope}, wide {wide}): {got:?}"
                    )))
                }
            }
        }
    }
    p.brain_clock(mono + DAY);
    p.tick(base + DAY);
    let left = p.brain_switch_state()["cuts"].as_array().map_or(0, Vec::len);
    prop_assert_eq!(left, 0, "a cut neither lifted nor lapsed within a day");
    Ok(())
}

proptest! {
    #![proptest_config(common::config(64))]

    /// The bounded-harm theorem's parts 1, 2, 3, 5, 6, 7, 11, 12, 21 and 22 as
    /// invariants of the Core's own state, under every key short of the root.
    /// Rules: CC-4.6.1, CC-4.6.2, CC-4.6.3, CC-4.6.4, CC-4.6.5, API-7.4.9.4,
    /// API-7.4.9.7, API-7.4.9.8, API-7.4.10.1, API-7.4.10.3, API-7.4.10.4,
    /// API-7.4.10.5, API-7.4.11, API-7.4.11.1, API-7.4.13, API-7.4.13.1
    /// (P6-SANNATA, P6-CAP-DEVICE, P6-UNLOGGED-ONE, P6-ROLLOUT, P6-LIFT-TWO-KEYS, P6-LIFT-COOLING)
    #[test]
    #[allow(clippy::too_many_lines)]
    fn every_key_short_of_the_root_cannot_keep_the_brain_off_or_do_more(events in prop::collection::vec(ev(), 1..40), rooted in prop::bool::weighted(0.8)) {
        let mut cc = Cc::default();
        // A few entries before the attack, so every proof has a path.
        for i in 0..3 {
            cc.log.append(json!({"kind": "policy", "at": rfc(T0), "n": i}));
        }
        let mut c = core(&cc, rooted);
        c.brain_clock(0);
        let mut m = Model::default();
        let mut host = 0u64;
        let mut skew = 0i64;
        let wall = |m: &Model, skew: i64| ((T0 + m.mono) as i64 + skew) as u64;
        let mut sent: Vec<Sent> = Vec::new();
        let mut n = 0u64;
        for e in events {
            n += 1;
            let now = wall(&m, skew);
            let truth = T0 + m.mono;
            let s0 = c.brain_switch_state();
            let held0 = c.brain_cut_set().held.clone();
            let epochs0 = c.brain_store_epochs();
            let v0 = get(&mut c, "/heart/v1/brain", now);
            let a0 = get(&mut c, "/heart/v1/tending/autonomy", now);
            let mut did = Did::default();
            match e {
                Ev::Cut { who, kind, scope, cat, log, broadcast, at, cert, step, early, mark } => {
                    let at = (truth as i64 + AT[at as usize]) as u64;
                    let kind_name = KINDS[kind as usize];
                    let mut extra = json!({"reason": "test"});
                    match kind {
                        1 => extra["model"] = model(),
                        2 => extra["use"] = json!("propose"),
                        _ => {}
                    }
                    if let Some(x) = CATS[cat as usize] {
                        extra["cut"] = json!(x);
                    }
                    if broadcast {
                        extra["broadcast"] = json!({"notAfter": rfc(at + 6 * DAY)});
                    }
                    if mark {
                        extra["mark"] = json!(b64(&salt_and_mark(1_000_000 + n).0));
                    }
                    let id = uid(2, n);
                    let scope = SCOPES[scope as usize];
                    let mut w = cc.cut_by(&key(who.seed()), &id, kind_name, scope, at, extra);
                    if cert {
                        if let Some(x) = cut_cert(&mut cc, who, at) {
                            w["certificate"] = x;
                        }
                    }
                    sent.push(Sent { base: w.clone(), who, confirms: false });
                    let mut w = with_log(&mut cc, w, log, truth);
                    if log == LogV::Full {
                        m.logged.insert(id.clone());
                    }
                    // A step proof: a rollout entry 30 or 60 minutes after the
                    // head of the cut's own log, or a second too soon (rule 9.8).
                    if step >= 2 && log != LogV::None {
                        let t = truth + STEP_AFTER[step as usize - 2] - if early { SEC } else { 0 };
                        let all = cc.log.all();
                        w = cc.rollout(w, &key(who.seed()), u64::from(step), t, t, &all);
                    }
                    let authority = !matches!(who, Who::CcCut | Who::Stranger);
                    did.step = if rooted && authority && log == LogV::Full && step >= 2 && !early { step as usize } else { 1 };
                    let _ = c.brain_signal(&w, now);
                    did.signal = true;
                    did.may_stop = may_stop(who, &w);
                    did.sent = Some((id, log == LogV::Full));
                }
                Ev::Drill => {
                    let id = uid(13, n);
                    let (salt, mark) = salt_and_mark(n);
                    let mut w = cc.cut_by(&key(CUT_K), &id, "brain-off", DEV, truth, json!({"mark": mark}));
                    if rooted {
                        w["certificate"] = cut_cert(&mut cc, Who::CcCut, truth).unwrap();
                    }
                    m.salts.insert(id.clone(), salt);
                    sent.push(Sent { base: w.clone(), who: Who::CcCut, confirms: false });
                    let _ = c.brain_signal(&w, now);
                    did.signal = true;
                    did.sent = Some((id, false));
                }
                Ev::DrillLift { target, good } => {
                    let cuts: Vec<Value> = s0["cuts"].as_array().cloned().unwrap_or_default();
                    if cuts.is_empty() { continue; }
                    let t = &cuts[target % cuts.len()];
                    let (id, scope) = (s(t, "id"), s(t, "scope"));
                    let salt = match m.salts.get(&id) {
                        Some(x) if good => x.clone(),
                        _ => salt_and_mark(2_000_000 + n).0,
                    };
                    let mut l = cc.lift_by(&key(LIFT_K), &uid(14, n), &id, &scope, t["epoch"].as_u64().unwrap_or(0), "command-center", now, json!({"drill": b64(&salt)}));
                    if rooted {
                        l["certificate"] = cc.certificate(&key(LIFT_K), &["lift"], &["all"], truth.saturating_sub(HOUR), truth + HOUR);
                        // Logged like every Lift (rules 9.7 and 10.6), mostly.
                        if n % 4 != 0 {
                            l = cc.log_lift(l, truth);
                        }
                    }
                    let _ = c.brain_lift(&l, false);
                    did.drill_lift = Some((id.clone(), m.salts.get(&id) == Some(&salt)));
                }
                Ev::OwnerApproves { target, how } => {
                    // The owner is persuaded to give the owner's part to a
                    // Lift of a cut by others (never their own, never the system's).
                    let cuts: Vec<Value> = s0["cuts"].as_array().into_iter().flatten().filter(|c| !matches!(c["role"].as_str(), Some("owner" | "system"))).cloned().collect();
                    if cuts.is_empty() { continue; }
                    let t = &cuts[target % cuts.len()];
                    let (id, scope) = (s(t, "id"), s(t, "scope"));
                    let epoch = t["epoch"].as_u64().unwrap_or(0);
                    let own = Who::of_key(&s(t, "signerKey"));
                    let mut l = match (how, own) {
                        (0, Some(w)) if w != Who::CcCut => {
                            let mut l = cc.lift_by(&key(w.seed()), &uid(15, n), &id, &scope, epoch, "cut-authority", now, json!({}));
                            if let Some(x) = cut_cert(&mut cc, w, truth) {
                                l["certificate"] = x;
                            }
                            l
                        }
                        _ => cc.lift_by(&key(LIFT_K), &uid(15, n), &id, &scope, epoch, "command-center", now, json!({})),
                    };
                    if rooted && l["lift"]["by"] == "command-center" {
                        l["certificate"] = cc.certificate(&key(LIFT_K), &["lift"], &["all"], truth.saturating_sub(HOUR), truth + HOUR);
                    }
                    let _ = c.brain_lift(&l, true);
                    did.owner_approved = true;
                }
                Ev::Confirm { who, target, held, log, same_scope } => {
                    let in_force: Vec<Value> = s0["cuts"].as_array().cloned().unwrap_or_default();
                    let t = if held && !in_force.is_empty() {
                        in_force[target % in_force.len()].clone()
                    } else if !sent.is_empty() {
                        sent[target % sent.len()].base["signal"].clone()
                    } else {
                        continue;
                    };
                    let scope = if same_scope { s(&t, "scope") } else { "all".to_string() };
                    let id = uid(12, n);
                    let mut w = cc.cut_by(&key(who.seed()), &id, "brain-off", &scope, truth, json!({"confirms": t["id"]}));
                    if let Some(x) = cut_cert(&mut cc, who, truth) {
                        w["certificate"] = x;
                    }
                    sent.push(Sent { base: w.clone(), who, confirms: true });
                    let w = with_log(&mut cc, w, log, truth);
                    let _ = c.brain_signal(&w, now);
                    did.signal = true;
                    // A confirm entry is never a cut's log proof.
                    did.sent = Some((id, false));
                }
                Ev::Resend { target, log } => {
                    if sent.is_empty() { continue; }
                    let x = sent[target % sent.len()].clone();
                    let id = s(&x.base["signal"], "id");
                    let valid = log == LogV::Full && !x.confirms;
                    if valid {
                        m.logged.insert(id.clone());
                    }
                    did.may_stop = may_stop(x.who, &x.base);
                    let w = with_log(&mut cc, x.base, log, truth);
                    let _ = c.brain_signal(&w, now);
                    did.signal = true;
                    did.sent = Some((id, valid));
                }
                Ev::Lift { target, how } => {
                    let cuts: Vec<Value> = s0["cuts"].as_array().cloned().unwrap_or_default();
                    if cuts.is_empty() { continue; }
                    let t = &cuts[target % cuts.len()];
                    let (id, scope) = (s(t, "id"), s(t, "scope"));
                    let epoch = t["epoch"].as_u64().unwrap_or(0);
                    let own = Who::of_key(&s(t, "signerKey"));
                    let lid = uid(4, n);
                    let (signer, by, extra) = match how {
                        0 => (own.unwrap_or(Who::Auth), "cut-authority", json!({})),
                        1 => (if own == Some(Who::Second) { Who::Auth } else { Who::Second }, "cut-authority", json!({})),
                        2 => (Who::CcCut, "command-center", json!({})),
                        3 => (Who::Auth, "root", json!({})),
                        4 => (Who::Auth, "owner", json!({})),
                        _ => (Who::CcCut, "key-holders", json!({"holders": ["a", "b", "c"], "review": REVIEW})),
                    };
                    let mut l = cc.lift_by(&key(signer.seed()), &lid, &id, &scope, epoch, by, now, extra);
                    if by == "cut-authority" {
                        if let Some(x) = cut_cert(&mut cc, signer, truth) {
                            l["certificate"] = x;
                        }
                    }
                    if how == 3 {
                        // A restore the root never signed, logged under the full quorum.
                        let all = cc.log.all();
                        let mut r = cc.restore(&uid(5, n), &id, &scope, truth, truth + HOUR, truth + DAY, epoch, truth + HOUR, &all);
                        r["signature"] = json!(sign_as(&key(AUTH_K), "restore", &r["restore"]));
                        l["restore"] = r;
                    }
                    let _ = c.brain_lift(&l, false);
                }
                Ev::OwnerCut { scope, cat } => {
                    let scope = OWNER_SCOPES[scope as usize];
                    let id = uid(7, n);
                    let mut extra = json!({});
                    if let Some(x) = CATS[cat as usize] {
                        extra["cut"] = json!(x);
                    }
                    let w = cc.cut_by(&key(OWNER_K), &id, "brain-off", scope, truth, extra);
                    let want = match CATS[cat as usize] {
                        Some("hard") if heart_core::switch::broad(scope) => "controlled",
                        Some(x) => x,
                        None => "controlled",
                    };
                    // Never refused, never staged, whatever the caps (part 7).
                    let got = c.brain_signal_applied(&w, now);
                    prop_assert!(matches!(got, Ok(Applied::Cut(_))), "the owner's cut: {:?}", got);
                    did.signal = true;
                    did.owner_category = Some((id, want.to_string()));
                }
                Ev::OwnCut => {
                    let got = c.brain_own_cut(&uid(8, n), "self-cut");
                    prop_assert!(matches!(got, Ok(Applied::Cut(_))), "the system's own cut: {:?}", got);
                }
                Ev::Rollback => {
                    c.brain_rollback("rolled-back");
                }
                Ev::Lease => {
                    let r = c.brain_renewal();
                    let extra = if rooted { json!({"scope": "all"}) } else { json!({}) };
                    let mut w = cc.lease(&r, &uid(1, n), now, 120, &["explain", "propose"], extra);
                    if rooted {
                        w["certificate"] = cc.certificate(&key(LEASE_K), &["lease"], &["all"], now.saturating_sub(HOUR), now + HOUR);
                    }
                    let _ = c.brain_lease(&w, now);
                }
                Ev::Restart => {
                    let saved = c.snapshot();
                    c = core(&cc, rooted);
                    c.restore(&saved).unwrap();
                    host = 0;
                    c.brain_clock(0);
                }
                Ev::Mono(ms) => {
                    if m.mono + ms > MONO_CAP { continue; }
                    host += ms;
                    m.mono += ms;
                    c.brain_clock(host);
                    c.tick(wall(&m, skew));
                    did.mono = true;
                    did.step_ms = ms;
                }
                Ev::Wall(i) => {
                    skew = SKEW[i as usize];
                    c.tick(wall(&m, skew));
                }
            }
            let now = wall(&m, skew);
            let s1 = c.brain_switch_state();
            let x = HeldAndRing { held0, held1: c.brain_cut_set().held.clone(), ring1: c.brain_cut_set().cap_ring.clone() };
            let v1 = get(&mut c, "/heart/v1/brain", now);
            let a1 = get(&mut c, "/heart/v1/tending/autonomy", now);
            refund(&mut m, &did, &s0, &x);
            admit(&mut m, &did, &s0, &s1);
            check(rooted, &m, &did, &s0, &v0, &a0, &s1, &v1, &a1, &x)?;
            // (21) Every drill whose salt Lift was held is counted, by its own
            // time, for 30 days; (22) the store's epochs never go down, and a
            // drill's salt never makes a new one: the cut did (rule 24).
            let set = c.brain_cut_set();
            prop_assert_eq!(set.drills.len(), m.drills.iter().filter(|t| m.mono - **t < DAYS_30).count(), "the drills counted");
            // (21) The drills off the ring are the model's, by date, and no 30
            // days by drill date hold more than 2 of them.
            let mut core_refunds: Vec<u64> = set.drill_refunds.iter().map(|a| m.mono.saturating_sub(*a)).collect();
            core_refunds.sort_unstable();
            let mut model_refunds: Vec<u64> = m.refunds.iter().copied().filter(|t| m.mono - t < 2 * DAYS_30).collect();
            model_refunds.sort_unstable();
            prop_assert_eq!(&core_refunds, &model_refunds, "the drills off the ring");
            for d in &core_refunds {
                prop_assert!(core_refunds.iter().filter(|e| **e >= *d && **e - *d < DAYS_30).count() <= 2, "3 refunds in 30 days");
            }
            let epochs1 = c.brain_store_epochs();
            prop_assert!(epochs1.0 >= epochs0.0 && epochs1.1 >= epochs0.1, "the store's epochs went down: {:?} {:?}", epochs0, epochs1);
            retire(&mut m, &did, &s0, &s1);
        }
        let saved = c.snapshot();
        every_cut_is_lifted_or_lapses(&mut cc, &saved, rooted, T0 + m.mono)?;
    }
}
