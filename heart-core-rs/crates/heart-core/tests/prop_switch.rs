//! Property tests of the switch's judge (API Standard 7.4 rules 3 to 15),
//! each against an independent reference model written here
//! from the spec, never by calling `switch.rs` logic:
//!
//! (a) adversarial Lifts: random wrappers mixing valid and broken parts;
//!     `CutSet::check_lift` accepts, holds for the owner, or refuses exactly
//!     as the who-may-lift table says (four properties, by table row group);
//! (b) interleavings of renewals, delayed / reordered / replayed leases,
//!     cuts, lifts, restarts (the saved state serialised and reloaded) and
//!     clock jumps (wall +/- 1 year, monotonic steps): at every step "brain
//!     usable => a valid fresh lease and no full cut", the cut set equals the
//!     model's, and a cut leaves only by its rightful lift or by lapsing;
//! (c) the RFC 9162 Merkle helpers against a naive reference.
//!
//! Case counts. (a) and (c): `PROPTEST_CASES` (or `HEART_PROP_CASES`), default
//! 300 for each (a) property and 512 for (c). (b): `HEART_INTERLEAVE_CASES`,
//! default 48. At least 10^6 adversarial lifts (4 x 250,000):
//!
//! ```text
//! PROPTEST_CASES=250000 cargo test -p heart-core --test prop_switch -- --test-threads=4
//! ```
//!
//! Mutation check (what each property catches; three were tried, see the
//! final report): (a) catches dropping `restore.epoch == cut.epoch` (stale
//! veto epoch accepted), the wait table (`not_before - at < wait`), the
//! owner-approval branch (`need_owner` turned into `done`), the
//! holders / review / 24 h checks and the tripwire hour; (b) catches dropping
//! the cut-epoch fencing in `brain_lease`, `elapse` not counting provisional
//! time, or a lift removing more than the cut it names; (c) catches any
//! change to `largest_power_below`, `tree_hash`, `inclusion_path` or the
//! `fn_ == sn` step of `root_from_path`.
mod common;

use std::cell::RefCell;
use std::collections::HashMap;

use common::cc::*;
use ed25519_dalek::Signer as _;
use heart_core::switch::{self, CutEntry, CutSet, Facts, LiftCheck, Pins};
use heart_core::{Config, Core, Kind, Level, Request, Step};
use proptest::prelude::*;
use proptest::test_runner::{Config as PConfig, FileFailurePersistence};
use serde_json::{json, Value};

const DEV: &str = "device:org.example.demo";
const NOW: u64 = T0 + 10 * DAY;

thread_local! {
    static SIGS: RefCell<HashMap<(u8, Vec<u8>), String>> = RefCell::new(HashMap::new());
}

/// Typed signature by `key(seed)`, cached (Ed25519 signing is deterministic).
fn sign(seed: u8, kind: &str, obj: &Value) -> String {
    let msg = typed_bytes(kind, obj);
    SIGS.with(|c| {
        let mut c = c.borrow_mut();
        if c.len() > 200_000 {
            c.clear();
        }
        c.entry((seed, msg.clone())).or_insert_with(|| b64(&key(seed).sign(&msg).to_bytes())).clone()
    })
}

/// The public key of `key(seed)`, computed once.
fn pk(seed: u8) -> String {
    static PUBS: std::sync::OnceLock<Vec<String>> = std::sync::OnceLock::new();
    PUBS.get_or_init(|| (0..=255u8).map(|n| public(&key(n))).collect())[seed as usize].clone()
}

/// The pins, made once per (rooted, restoreNeedsOwner).
fn pins_for(rooted: bool, rno: bool) -> Pins {
    static BRAINS: std::sync::OnceLock<Vec<Value>> = std::sync::OnceLock::new();
    let all = BRAINS.get_or_init(|| {
        let cc = Cc::default();
        [false, true].iter().map(|r| cc.card_brain(*r, &["all"])).collect()
    });
    Pins::from_brain(&all[usize::from(rooted)], rno)
}

/// Saved counterexamples (`prop_switch.proptest-regressions`) are replayed
/// first on every run.
fn cfg(cases: u32) -> PConfig {
    PConfig {
        cases,
        failure_persistence: Some(Box::new(FileFailurePersistence::SourceParallel("proptest-regressions"))),
        max_shrink_iters: 2048,
        ..PConfig::default()
    }
}

fn interleave_cases() -> u32 {
    std::env::var("HEART_INTERLEAVE_CASES").ok().and_then(|v| v.parse().ok()).unwrap_or(48)
}

// Seeds of the fake Command Center's keys (common::cc).
const CUT_K: u8 = 8;
const LIFT_K: u8 = 9;
const AUTH_K: u8 = 11;
const OWNER_K: u8 = 12;
const ROOT_K: u8 = 13;
const STRANGER_K: u8 = 99;

fn facts() -> Facts {
    Facts {
        id: SYS.into(),
        owner: OWNER.into(),
        labels: vec![FLEET.into()],
        profiles: vec!["greenhouse".into()],
        ..Facts::default()
    }
}

// ================================================================ (a) adversarial lifts

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Role {
    Owner,
    System,
    /// The system's own cut after a rollback (`state-rollback`).
    Rollback,
    Cc,
    Trip,
    CcBroadNoRoot,
    AuthNoRoot,
    AuthRoot,
    Provisional,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Signer {
    CcLift,
    CcCut,
    Owner,
    Authority,
    Stranger,
    None,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Tri {
    None,
    Good,
    Bad,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Order {
    Good,
    RestoreBeforeCut,
    LiftBeforeRestore,
}

#[derive(Clone, Debug)]
struct Restore {
    root_sig: Tri,
    cut_ok: bool,
    scope_ok: bool,
    wait: u64,
    epoch_delta: i8,
    id_used: bool,
    not_after_passed: bool,
    synced: bool,
    ends_before_start: bool,
    witnesses: (usize, usize),
    path_ok: bool,
    entry_ok: bool,
    lift_entry_ok: bool,
    lift_at_ok: bool,
    order: Order,
    with_lift_log: bool,
}

#[derive(Clone, Debug)]
struct Case {
    role: Role,
    scope: &'static str,
    rno: bool,
    approved: bool,
    age: u64,
    confirmers: usize,
    lift_used: bool,
    cut_ok: bool,
    scope_ok: bool,
    epoch_ok: bool,
    by: &'static str,
    signer: Signer,
    corrupt: bool,
    owner_sig: Tri,
    review: bool,
    holders: usize,
    restore: Option<Restore>,
    /// Under a root, the Lift carries its `liftLog` under a fresh head (rule 10.6).
    lift_log: bool,
}

fn often(p: f64) -> BoxedStrategy<bool> {
    prop::bool::weighted(p).boxed()
}

fn restore_strategy() -> impl Strategy<Value = Restore> {
    (
        (prop_oneof![18 => Just(Tri::Good), 1 => Just(Tri::Bad), 1 => Just(Tri::None)], often(0.95), often(0.95)),
        (prop::sample::select(vec![0, HOUR - SEC, HOUR, DAY - SEC, DAY, 3 * DAY - SEC, 3 * DAY]), prop::sample::select(vec![0i8, 0, 0, 0, 0, 0, 1, -1]), often(0.05)),
        (often(0.05), often(0.7), often(0.03)),
        ((prop::sample::select(vec![3usize, 3, 3, 3, 3, 3, 2, 1]), prop::sample::select(vec![3usize, 3, 3, 3, 3, 3, 2, 0])), often(0.95), often(0.95)),
        (often(0.95), often(0.95), prop_oneof![16 => Just(Order::Good), 1 => Just(Order::RestoreBeforeCut), 1 => Just(Order::LiftBeforeRestore)], often(0.97)),
    )
        .prop_map(|((root_sig, cut_ok, scope_ok), (wait, epoch_delta, id_used), (not_after_passed, synced, ends_before_start), (witnesses, path_ok, entry_ok), (lift_entry_ok, lift_at_ok, order, with_lift_log))| Restore {
            root_sig,
            cut_ok,
            scope_ok,
            wait,
            epoch_delta,
            id_used,
            not_after_passed,
            synced,
            ends_before_start,
            witnesses,
            path_ok,
            entry_ok,
            lift_entry_ok,
            lift_at_ok,
            order,
            with_lift_log,
        })
}

fn case_strategy(roles: Vec<Role>) -> impl Strategy<Value = Case> {
    let signer = prop_oneof![5 => Just(Signer::CcLift), 1 => Just(Signer::CcCut), 2 => Just(Signer::Owner), 2 => Just(Signer::Authority), 1 => Just(Signer::Stranger), 1 => Just(Signer::None)];
    let tri = prop_oneof![4 => Just(Tri::None), 2 => Just(Tri::Good), 1 => Just(Tri::Bad)];
    (
        (
            prop::sample::select(roles),
            prop::sample::select(vec!["all", "fleet:greenhouses", DEV]),
            any::<bool>(),
            any::<bool>(),
        ),
        (
            prop::sample::select(vec![0, HOUR - 1, HOUR, DAY - 1, DAY, 2 * DAY]),
            0usize..=2,
            often(0.05),
            often(0.95),
            often(0.95),
            often(0.95),
        ),
        (
            prop::sample::select(vec!["owner", "command-center", "key-holders", "root", "cut-authority"]),
            signer,
            often(0.1),
            tri,
            often(0.7),
            0usize..=4,
        ),
        (prop::option::weighted(0.9, restore_strategy()), often(0.7), often(0.7), often(0.8)),
    )
        .prop_map(
            |(
                (role, scope, rno, approved),
                (age, confirmers, lift_used, cut_ok, scope_ok, epoch_ok),
                (by, signer, corrupt, owner_sig, review, holders),
                (restore, natural_by, natural_signer, lift_log),
            )| {
                // Most cases use the `by` and the signer the row expects, so that
                // the valid paths, and one broken part at a time, are common.
                let (nby, nsigner) = match role {
                    Role::Owner => ("owner", Signer::Owner),
                    Role::CcBroadNoRoot => ("key-holders", Signer::CcLift),
                    Role::AuthNoRoot => (
                        if approved { "command-center" } else { "cut-authority" },
                        if approved { Signer::CcLift } else { Signer::Authority },
                    ),
                    Role::AuthRoot | Role::Provisional => ("root", Signer::None),
                    _ => ("command-center", Signer::CcLift),
                };
                let by = if natural_by { nby } else { by };
                let signer = if natural_signer { nsigner } else { signer };
                Case {
                    role,
                    scope,
                    rno,
                    approved,
                    age,
                    confirmers,
                    lift_used,
                    cut_ok,
                    scope_ok,
                    epoch_ok,
                    by,
                    signer,
                    corrupt,
                    owner_sig,
                    review,
                    holders,
                    restore,
                    lift_log,
                }
            },
        )
}

/// The outcome the who-may-lift table gives (API Standard 7.4 rules 13, 14),
/// from the case's parts alone.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Want {
    Lift,
    /// Complete, held for its cooling-off (rule 13.1).
    Held,
    Owner,
    Refuse,
}

impl Case {
    fn scope(&self) -> &'static str {
        match self.role {
            Role::Owner | Role::System | Role::Rollback | Role::Cc | Role::Trip => DEV,
            Role::CcBroadNoRoot | Role::Provisional => {
                if self.scope == DEV {
                    "all"
                } else {
                    self.scope
                }
            }
            Role::AuthNoRoot | Role::AuthRoot => self.scope,
        }
    }
    fn rooted(&self) -> bool {
        matches!(self.role, Role::AuthRoot | Role::Provisional)
    }
    fn confirmers(&self) -> usize {
        if self.role == Role::AuthRoot {
            self.confirmers
        } else {
            0
        }
    }
    fn signed_by(&self, s: Signer) -> bool {
        self.signer == s && !self.corrupt
    }
    fn signature_present(&self) -> bool {
        self.signer != Signer::None
    }
}

/// The who-may-lift table with the cooling-off (rule 13.1): a complete Lift
/// is held for an hour, except the owner's own cut, the Command Center's
/// broad cut with no root (its own 24 hours) and the root path. Under a
/// root a held Lift needs its `liftLog` first, or it waits (rule 10.6).
fn reference(c: &Case) -> Want {
    let w = complete(c);
    let exempt = c.role == Role::Owner || c.role == Role::CcBroadNoRoot || (c.role == Role::AuthRoot && c.by == "root");
    if w == Want::Lift && !exempt {
        if c.rooted() && !(c.lift_log && c.restore.is_none()) {
            Want::Refuse
        } else {
            Want::Held
        }
    } else {
        w
    }
}

/// The who-may-lift table: whether a Lift is complete (rules 13 and 13.1).
fn complete(c: &Case) -> Want {
    use Want::*;
    if c.lift_used || !c.cut_ok || !c.scope_ok || !c.epoch_ok || c.role == Role::Provisional {
        return Refuse;
    }
    // The owner's part: presence, or a good ownerSignature; a bad one refuses.
    let owner_part = |c: &Case| match (c.approved, c.owner_sig) {
        (true, _) | (false, Tri::Good) => Ok(true),
        (false, Tri::Bad) => Err(()),
        (false, Tri::None) => Ok(false),
    };
    let then_owner = |c: &Case| match owner_part(c) {
        Ok(true) => Lift,
        Ok(false) => Owner,
        Err(()) => Refuse,
    };
    match c.role {
        // Under a root: a wide cut through the root alone; one that is not
        // wide, through the root or the same authority's own retraction. A
        // restore is judged on the root path only: a retraction that carries
        // one, valid or not, lifts nothing (rule 14).
        Role::AuthRoot => {
            let wide = c.scope() != DEV;
            if c.by == "root" {
                if root_ok(c) {
                    Lift
                } else {
                    Refuse
                }
            } else if !wide && c.by == "cut-authority" && c.signed_by(Signer::Authority) && c.restore.is_none() {
                // Two parties: the authority and the owner (rule 13.1).
                then_owner(c)
            } else {
                Refuse
            }
        }
        Role::Owner => {
            if c.by != "owner" {
                return Refuse;
            }
            if c.signature_present() {
                return if c.signed_by(Signer::Owner) { Lift } else { Refuse };
            }
            match c.owner_sig {
                Tri::Good => Lift,
                Tri::Bad => Refuse,
                Tri::None => {
                    if c.approved {
                        Lift
                    } else {
                        Owner
                    }
                }
            }
        }
        Role::AuthNoRoot => match c.by {
            "cut-authority" => {
                if c.signed_by(Signer::Authority) {
                    then_owner(c)
                } else {
                    Refuse
                }
            }
            "command-center" => {
                if c.signed_by(Signer::CcLift) {
                    then_owner(c)
                } else {
                    Refuse
                }
            }
            _ => Refuse,
        },
        Role::System | Role::Rollback | Role::Cc | Role::Trip | Role::CcBroadNoRoot => {
            let need_by = if c.role == Role::CcBroadNoRoot { "key-holders" } else { "command-center" };
            if c.by != need_by || !c.signed_by(Signer::CcLift) {
                return Refuse;
            }
            if c.role == Role::Trip && (!c.review || c.age < HOUR) {
                return Refuse;
            }
            if c.role == Role::CcBroadNoRoot && (c.holders < 3 || !c.review || c.age < DAY) {
                return Refuse;
            }
            // After a rollback the owner always takes part.
            let needed = matches!(c.role, Role::Cc | Role::Trip | Role::Rollback) || c.rno;
            if needed {
                then_owner(c)
            } else {
                Lift
            }
        }
        Role::Provisional => Refuse,
    }
}

fn root_ok(c: &Case) -> bool {
    let Some(r) = &c.restore else { return false };
    // The cut's own wait: a day (three for everything) for a wide cut
    // another authority confirmed; an hour for every other cut (rule 14).
    let required = if c.confirmers() == 0 || c.scope() == DEV {
        HOUR
    } else if c.scope() == "all" {
        3 * DAY
    } else {
        DAY
    };
    let wide = c.scope() != DEV;
    r.with_lift_log
        && !r.id_used
        && r.root_sig == Tri::Good
        && r.cut_ok
        && r.scope_ok
        && r.wait >= required
        && !r.ends_before_start
        && r.epoch_delta == 0
        && !(r.synced && r.not_after_passed)
        && r.witnesses.0 >= 3
        && r.witnesses.1 >= 3
        && r.path_ok
        && r.entry_ok
        && r.lift_entry_ok
        && r.lift_at_ok
        && (r.order == Order::Good || (r.order == Order::RestoreBeforeCut && !wide))
}

const CUT: &str = "00000002-2222-4000-8000-000000000002";
const OTHER_CUT: &str = "00000002-2222-4000-8000-000000000003";
const LIFT: &str = "00000004-4444-4000-8000-000000000004";
const RESTORE: &str = "00000005-5555-4000-8000-000000000005";

/// Builds the judge's inputs for a case: pins, the cut set, the wrapper,
/// the owner's presence and the wall clock.
fn build(c: &Case) -> (Pins, CutSet, Value, bool, u64) {
    let pins = pins_for(c.rooted(), c.rno);
    let scope = c.scope();
    let wide = c.rooted() && scope != DEV;
    let (role, k) = match c.role {
        Role::Owner => ("owner", pk(OWNER_K)),
        Role::System | Role::Rollback => ("system", String::new()),
        Role::Cc | Role::Trip | Role::CcBroadNoRoot => ("command-center", pk(CUT_K)),
        _ => ("authority", pk(AUTH_K)),
    };
    let confirmers: Vec<String> = (0..c.confirmers()).map(|i| pk(41 + i as u8)).collect();
    let epoch = confirmers.len() as u64;
    let mut set = CutSet { epoch: 1 + epoch, ..CutSet::default() };
    let mut entry = CutEntry {
        id: CUT.into(),
        role: role.into(),
        key: k,
        scope: scope.into(),
        kind: "brain-off".into(),
        category: "controlled".into(),
        broad: scope != DEV,
        wide,
        trip: c.role == Role::Trip,
        provisional_left_ms: (c.role == Role::Provisional).then_some(DAY / 2),
        epoch,
        confirmers,
        age_ms: c.age,
        at: T0,
        why: if c.role == Role::Rollback { "state-rollback".into() } else { String::new() },
        ..CutEntry::default()
    };
    // The lift.
    let lift_epoch = if c.epoch_ok { epoch } else { epoch + 1 };
    let mut l = json!({"type": "lift", "id": LIFT, "cut": if c.cut_ok { CUT } else { OTHER_CUT },
        "scope": if c.scope_ok { scope } else { "owner:someone-else" }, "epoch": lift_epoch, "by": c.by, "at": rfc(T0 + DAY)});
    if c.review {
        l["review"] = json!(REVIEW);
    }
    if c.holders > 0 {
        l["holders"] = json!((0..c.holders).map(|i| format!("kh{i}@example.org")).collect::<Vec<_>>());
    }
    let mut w = json!({"lift": l});
    let seed = match c.signer {
        Signer::CcLift => Some(LIFT_K),
        Signer::CcCut => Some(CUT_K),
        Signer::Owner => Some(OWNER_K),
        Signer::Authority => Some(AUTH_K),
        Signer::Stranger => Some(STRANGER_K),
        Signer::None => None,
    };
    if let Some(seed) = seed {
        let mut sig = sign(seed, "lift", &w["lift"]);
        if c.corrupt {
            sig = sign(seed, "lift", &json!({"type": "lift", "id": "x"}));
        }
        w["signature"] = json!(sig);
    }
    match c.owner_sig {
        Tri::Good => w["ownerSignature"] = json!(sign(OWNER_K, "lift", &w["lift"])),
        Tri::Bad => w["ownerSignature"] = json!(sign(STRANGER_K, "lift", &w["lift"])),
        Tri::None => {}
    }
    if c.lift_used {
        set.used.push(LIFT.into());
    }
    // Rule 10.6: the Lift's own log entry, under a head at NOW.
    if c.lift_log && c.rooted() && c.restore.is_none() {
        let e = json!({"kind": "lift", "at": rfc(T0 + DAY), "cut": w["lift"]["cut"], "lift": w["lift"]});
        let h = json!({"type": "head", "size": 1, "root": hex(&mth(&[leaf(&e)])), "at": rfc(NOW)});
        let ws: Vec<Value> =
            (0..3).map(|i| json!({"key": pk(21 + i as u8), "signature": sign(21 + i as u8, "head", &h)})).collect();
        let mut h = h;
        h["witnesses"] = json!(ws);
        w["liftLog"] = json!({"index": 0, "entry": e, "path": [], "head": h});
    }
    let mut now = NOW;
    if let (Some(r), true) = (&c.restore, c.rooted()) {
        now = if r.synced { NOW } else { 0 };
        let r_epoch = (epoch as i64 + i64::from(r.epoch_delta)).max(0) as u64;
        let r_epoch = if r.epoch_delta < 0 && epoch == 0 { 1 } else { r_epoch };
        let nb = T0 + r.wait;
        let na = if r.ends_before_start {
            nb - SEC
        } else if r.not_after_passed {
            NOW - SEC
        } else {
            NOW + DAY
        };
        let restore = json!({"type": "restore", "id": RESTORE, "cut": if r.cut_ok { CUT } else { OTHER_CUT },
            "scope": if r.scope_ok { scope } else { "fleet:elsewhere" }, "at": rfc(T0), "notBefore": rfc(nb), "notAfter": rfc(na),
            "epoch": r_epoch, "review": REVIEW});
        let rsig = match r.root_sig {
            Tri::Good => Some(sign(ROOT_K, "restore", &restore)),
            Tri::Bad => Some(sign(AUTH_K, "restore", &restore)),
            Tri::None => None,
        };
        let mut logged_restore = restore.clone();
        if !r.entry_ok {
            logged_restore["review"] = json!("cd".repeat(32));
        }
        let cut_e = json!({"kind": "cut", "at": rfc(T0), "signal": {"type": "cut", "id": CUT, "scope": scope}, "signature": "x"});
        let restore_e = json!({"kind": "restore", "at": rfc(T0), "restore": logged_restore, "signature": rsig});
        let lift_e = json!({"kind": "lift", "at": rfc(if r.lift_at_ok { nb } else { nb - SEC }), "cut": if r.lift_entry_ok { CUT } else { OTHER_CUT }, "restore": RESTORE});
        let entries = match r.order {
            Order::Good => vec![cut_e, restore_e, lift_e],
            Order::RestoreBeforeCut => vec![restore_e, lift_e, cut_e],
            Order::LiftBeforeRestore => vec![cut_e, lift_e, restore_e],
        };
        let pos = |kind: &str| entries.iter().position(|e| e["kind"] == kind).unwrap() as u64;
        if wide {
            entry.log_index = Some(pos("cut"));
        }
        let leaves: Vec<[u8; 32]> = entries.iter().map(leaf).collect();
        let root_hex = hex(&mth(&leaves));
        // The restore is witnessed at its own time; the lift entry later.
        let head = |n: usize, at: u64| {
            let h = json!({"type": "head", "size": entries.len(), "root": root_hex, "at": rfc(at)});
            let ws: Vec<Value> =
                (0..n).map(|i| json!({"key": pk(21 + i as u8), "signature": sign(21 + i as u8, "head", &h)})).collect();
            let mut h = h;
            h["witnesses"] = json!(ws);
            h
        };
        let inclusion = |i: u64, n: usize, at: u64| {
            let path = switch::inclusion_path(i as usize, &leaves);
            json!({"index": i, "entry": entries[i as usize], "path": path.iter().map(|p| hex(p)).collect::<Vec<_>>(), "head": head(n, at)})
        };
        let mut rlog = inclusion(pos("restore"), r.witnesses.0, T0);
        if !r.path_ok {
            rlog["path"][0] = json!("00".repeat(32));
        }
        let mut part = json!({"restore": restore, "log": rlog});
        if let Some(s) = rsig {
            part["signature"] = json!(s);
        }
        if r.with_lift_log {
            // Under a head fresh on the trusted time (rule 10.6).
            part["liftLog"] = inclusion(pos("lift"), r.witnesses.1, NOW);
        }
        w["restore"] = part;
        if r.id_used {
            set.used_restores.push(RESTORE.into());
        }
    }
    set.cuts.push(entry);
    (pins, set, w, c.approved, now)
}

fn judge(c: &Case) -> Want {
    let (pins, set, w, approved, now) = build(c);
    match set.check_lift(&pins, &facts(), &w, approved, now) {
        Ok(LiftCheck::Lifts(id)) => {
            assert_eq!(id, CUT);
            Want::Lift
        }
        Ok(LiftCheck::Hold(id, _)) => {
            assert_eq!(id, CUT);
            Want::Held
        }
        Ok(LiftCheck::NeedsOwner(_)) => Want::Owner,
        Ok(LiftCheck::Cooling(_)) => Want::Refuse,
        Err(_) => Want::Refuse,
    }
}

proptest! {
    #![proptest_config(cfg(common::cases(300)))]

    /// Table rows 1 to 3: the owner, the system, the Command Center.
    #[test]
    fn adversarial_lifts_owner_system_command_center(c in case_strategy(vec![Role::Owner, Role::System, Role::Rollback, Role::Cc])) {
        prop_assert_eq!(judge(&c), reference(&c), "{:?}", c);
    }

    /// Table rows 4 and 5, and a cut authority without a root.
    #[test]
    fn adversarial_lifts_tripwire_broad_and_authority_without_root(c in case_strategy(vec![Role::Trip, Role::CcBroadNoRoot, Role::AuthNoRoot])) {
        prop_assert_eq!(judge(&c), reference(&c), "{:?}", c);
    }

    /// Table rows 6 and 7: the root path, unconfirmed and confirmed.
    #[test]
    fn adversarial_lifts_through_the_root(c in case_strategy(vec![Role::AuthRoot])) {
        prop_assert_eq!(judge(&c), reference(&c), "{:?}", c);
    }

    /// Every row at once, with provisional cuts (row 8: never lifted).
    /// Rules: Part6-6.2.8
    #[test]
    fn adversarial_lifts_any_row(c in case_strategy(vec![Role::Owner, Role::System, Role::Rollback, Role::Cc, Role::Trip, Role::CcBroadNoRoot, Role::AuthNoRoot, Role::AuthRoot, Role::Provisional])) {
        prop_assert_eq!(judge(&c), reference(&c), "{:?}", c);
    }
}

// ================================================================ (c) Merkle helpers

fn naive_path(m: usize, leaves: &[[u8; 32]]) -> Vec<[u8; 32]> {
    if leaves.len() <= 1 {
        return Vec::new();
    }
    let mut k = 1;
    while 2 * k < leaves.len() {
        k *= 2;
    }
    if m < k {
        let mut p = naive_path(m, &leaves[..k]);
        p.push(mth(&leaves[k..]));
        p
    } else {
        let mut p = naive_path(m - k, &leaves[k..]);
        p.push(mth(&leaves[..k]));
        p
    }
}

/// The root a path leads to, recomputed by recursion on the tree's shape.
fn naive_root(m: usize, n: usize, leaf: [u8; 32], path: &[[u8; 32]]) -> Option<[u8; 32]> {
    if m >= n {
        return None;
    }
    if n == 1 {
        return path.is_empty().then_some(leaf);
    }
    let (last, rest) = path.split_last()?;
    let mut k = 1;
    while 2 * k < n {
        k *= 2;
    }
    let node = |l: &[u8; 32], r: &[u8; 32]| {
        use sha2::{Digest, Sha256};
        let mut h = Sha256::new();
        h.update([1u8]);
        h.update(l);
        h.update(r);
        <[u8; 32]>::from(h.finalize())
    };
    if m < k {
        Some(node(&naive_root(m, k, leaf, rest)?, last))
    } else {
        Some(node(last, &naive_root(m - k, n - k, leaf, rest)?))
    }
}

proptest! {
    #![proptest_config(cfg(common::cases(512)))]

    /// (c) tree hash, inclusion paths and their verification agree with the
    /// naive reference, and tampered proofs verify exactly when the naive
    /// recomputation says so.
    #[test]
    fn merkle_helpers_agree_with_a_naive_reference(n in 1usize..70, m in 0usize..70, flip in 0usize..64, other in 0usize..80, size in 0usize..80) {
        let leaves: Vec<[u8; 32]> = (0..n).map(|i| leaf(&json!({"kind": "policy", "n": i}))).collect();
        prop_assert_eq!(switch::tree_hash(&leaves), mth(&leaves));
        let m = m % n;
        let path = switch::inclusion_path(m, &leaves);
        prop_assert_eq!(&path, &naive_path(m, &leaves));
        let root = mth(&leaves);
        prop_assert_eq!(switch::root_from_path(m as u64, n as u64, leaves[m], &path), Some(root));
        // Another index or size, or one byte of the path changed.
        prop_assert_eq!(switch::root_from_path(other as u64, size as u64, leaves[m], &path), naive_root(other, size, leaves[m], &path));
        if !path.is_empty() {
            let mut bad = path.clone();
            let i = flip % bad.len();
            bad[i][flip % 32] ^= 1;
            prop_assert_eq!(switch::root_from_path(m as u64, n as u64, leaves[m], &bad), naive_root(m, n, leaves[m], &bad));
            prop_assert_ne!(switch::root_from_path(m as u64, n as u64, leaves[m], &bad), Some(root));
            let short = &path[..path.len() - 1];
            prop_assert_eq!(switch::root_from_path(m as u64, n as u64, leaves[m], short), naive_root(m, n, leaves[m], short));
        }
    }
}

// ================================================================ (b) interleavings

#[derive(Clone, Debug)]
enum Ev {
    Renew,
    Deliver(usize),
    Forged(usize),
    Cut(u8),
    Lift(usize, u8),
    ReplayLift(usize),
    Rollback,
    Restart,
    Mono(u64),
    Wall(i8),
}

fn ev() -> impl Strategy<Value = Ev> {
    prop_oneof![
        4 => Just(Ev::Renew),
        5 => (0usize..8).prop_map(Ev::Deliver),
        1 => (0usize..8).prop_map(Ev::Forged),
        4 => (0u8..5).prop_map(Ev::Cut),
        5 => ((0usize..6), (0u8..6)).prop_map(|(t, a)| Ev::Lift(t, a)),
        1 => (0usize..6).prop_map(Ev::ReplayLift),
        1 => Just(Ev::Rollback),
        1 => Just(Ev::Restart),
        4 => prop::sample::select(vec![SEC, 59 * SEC, 10 * MIN, 30 * MIN, HOUR - 1, HOUR, 23 * HOUR, DAY]).prop_map(Ev::Mono),
        1 => (-1i8..=1).prop_map(Ev::Wall),
    ]
}

#[derive(Clone, Debug, PartialEq, Eq)]
enum MRole {
    Cc,
    Owner,
    /// The system's own cut after a rollback: the lift key and the owner.
    Rollback,
    Authority,
    Provisional,
}

#[derive(Clone, Debug)]
struct MCut {
    id: String,
    role: MRole,
    scope: String,
    full: bool,
    /// It lapses after `left` ms: a provisional wide cut, or without a root
    /// any cut but the owner's and the system's own (rule 11).
    lapses: bool,
    left: u64,
}

/// The reference model: what the spec says the device holds.
#[derive(Default)]
struct Model {
    epoch: u64,
    cuts: Vec<MCut>,
    seen: Vec<String>,
    used_lifts: Vec<String>,
    /// (nonce, mono when sent); the Core keeps the newest 16.
    nonces: Vec<(String, u64)>,
    /// (id, ends at mono)
    lease: Option<(String, u64)>,
    mono: u64,
    /// Per signer, when its last cut counted against its one per 30 days
    /// (unlogged wide under a root; any but the owner's without one).
    limited: Vec<(&'static str, u64)>,
    /// Lifts held for their cooling-off (rule 13.1): (cut ID, ms held).
    held: Vec<(String, u64)>,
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

fn core(cc: &Cc, rooted: bool) -> Core {
    let mut cfg = Config::example();
    cfg.card["modules"] = json!(["control", "properties", "custom", "core", "brain"]);
    cfg.card["labels"] = json!({"fleet": FLEET});
    cfg.card["brain"] = cc.card_brain(rooted, &["all"]);
    Core::new(cfg, [3; 32], T0).unwrap()
}

fn core_cuts(c: &mut Core, now: u64) -> (Vec<String>, u64) {
    let Step::Done(r) = c.api(Request::get("/heart/v1/brain", reader()), now) else { panic!() };
    let d = r.json()["data"].clone();
    let mut ids: Vec<String> =
        d["cuts"].as_array().unwrap().iter().map(|x| x["id"].as_str().unwrap().to_string()).collect();
    ids.sort();
    (ids, d["cutEpoch"].as_u64().unwrap())
}

proptest! {
    #![proptest_config(cfg(interleave_cases()))]

    /// (b) Interleavings: the brain is usable only under a valid fresh lease
    /// and no full cut; the cut set and epoch equal the model's; a cut leaves
    /// only by its rightful lift or by lapsing.
    /// Rules: Part6-6.2.2
    #[test]
    fn interleavings_keep_cuts_until_their_rightful_lift(events in prop::collection::vec(ev(), 1..45), rooted in prop::bool::weighted(0.3)) {
        let cc = Cc::default();
        let mut c = core(&cc, rooted);
        let mut m = Model::default();
        let mut host = 0u64; // host monotonic reading since the last start
        c.brain_clock(0);
        let mut skew: i64 = 0;
        let wall = |m: &Model, skew: i64| ((T0 + m.mono) as i64 + skew) as u64;
        let mut flight: Vec<(Value, String)> = Vec::new();
        let mut lifts: Vec<(Value, bool, String, bool)> = Vec::new(); // wrapper, approval, cut, rightful
        let mut n = 0u64;
        for e in events {
            n += 1;
            let now = wall(&m, skew);
            let before: Vec<String> = m.cuts.iter().map(|x| x.id.clone()).collect();
            let mut rightful: Vec<String> = Vec::new();
            match e {
                Ev::Renew => {
                    let r = c.brain_renewal();
                    m.nonces.push((r["nonce"].as_str().unwrap().to_string(), m.mono));
                    if m.nonces.len() > 16 { m.nonces.remove(0); }
                    prop_assert_eq!(r["cutEpoch"].as_u64(), Some(m.epoch));
                    // The Command Center signs it at true time; it may arrive late, twice, or never.
                    let id = uid(1, n);
                    flight.push((cc.lease(&r, &id, T0 + m.mono, 120, &["explain", "propose"], json!({})), id));
                }
                Ev::Deliver(i) | Ev::Forged(i) => {
                    if flight.is_empty() { continue; }
                    let (mut w, id) = flight[i % flight.len()].clone();
                    let forged = matches!(e, Ev::Forged(_));
                    if forged { w["signature"] = json!(sign(STRANGER_K, "lease", &w["lease"])); }
                    let got = c.brain_lease(&w, now).is_ok();
                    // The model: signed, its nonce sent within 600 s and unused, the current epoch, not future-dated.
                    let l = &w["lease"];
                    let nonce = l["nonce"].as_str().unwrap();
                    let issued = heart_core::time::parse_rfc3339(l["issuedAt"].as_str().unwrap()).unwrap();
                    let fresh = m.nonces.iter().position(|(x, at)| x == nonce && m.mono - at <= 600_000);
                    // Under a root a lease needs a certificate (none is sent here).
                    let want = !rooted && !forged && fresh.is_some() && l["cutEpoch"].as_u64() == Some(m.epoch) && issued <= now + heart_core::switch::ISSUED_AHEAD_MS;
                    prop_assert_eq!(got, want, "lease {} at mono {} skew {}", id, m.mono, skew);
                    if got {
                        m.nonces.remove(fresh.unwrap());
                        m.lease = Some((id, m.mono + 120_000));
                    }
                }
                Ev::Cut(kind) => {
                    let id = uid(2, n);
                    let (w, role, scope, full) = match kind {
                        0 => (cc.cut(&id, now), MRole::Cc, DEV.to_string(), true),
                        1 => (cc.cut_by(&cc.cut, &id, "revoke-use", DEV, now, json!({"use": "propose"})), MRole::Cc, DEV.to_string(), false),
                        2 => (cc.cut_by(&cc.owner, &id, "brain-off", DEV, now, json!({})), MRole::Owner, DEV.to_string(), true),
                        // Under a root every authority cut is wide, whatever its
                        // scope: unlogged, it is provisional (rule 10.1).
                        3 => (cc.cut_by(&cc.authority, &id, "brain-off", DEV, now, json!({})), if rooted { MRole::Provisional } else { MRole::Authority }, DEV.to_string(), true),
                        _ => (cc.cut_by(&cc.authority, &id, "brain-off", "all", now, json!({})), if rooted { MRole::Provisional } else { MRole::Authority }, "all".to_string(), true),
                    };
                    let got = c.brain_signal(&w, now);
                    // A broad cut reaches this system at step 1 only below bucket 100 (rule 9.8).
                    if scope == "all" && switch::bucket(&key(AUTH_K).verifying_key().to_bytes(), &id, "org.example.demo") >= 100 {
                        prop_assert!(got.is_ok(), "staged: {:?}", got);
                        continue;
                    }
                    // Under a root the Command Center's cut key needs its certificate (none is sent here).
                    if rooted && role == MRole::Cc {
                        prop_assert_eq!(got.map_err(|e| (e.0, e.3)), Err((403, false)));
                        continue;
                    }
                    // An unlogged wide cut, and without a root any cut but the
                    // owner's: one per signer in 30 days of monotonic time.
                    let lapses = role == MRole::Provisional || (!rooted && role != MRole::Owner);
                    let signer = if role == MRole::Cc { "cc" } else { "authority" };
                    if lapses && m.limited.iter().any(|(k, t)| *k == signer && m.mono - t < 30 * DAY) {
                        prop_assert_eq!(got.map_err(|e| e.0), Err(409));
                        continue;
                    }
                    prop_assert!(got.is_ok(), "{:?}", got);
                    if lapses { m.limited.push((signer, m.mono)); }
                    m.seen.push(id.clone());
                    m.cuts.push(MCut { id, role, scope, full, lapses, left: DAY });
                    m.epoch += 1;
                    // A replay of the same cut changes nothing.
                    prop_assert!(c.brain_signal(&w, now).is_ok());
                }
                Ev::Lift(t, actor) => {
                    if m.cuts.is_empty() { continue; }
                    let cut = m.cuts[t % m.cuts.len()].clone();
                    let lid = uid(4, n);
                    let (w, approved) = match (cut.role.clone(), actor) {
                        (_, 0) => (cc.lift_by(&cc.lift, &lid, &cut.id, &cut.scope, 0, "command-center", now, json!({})), true),
                        (_, 1) => (cc.lift_by(&cc.lift, &lid, &cut.id, &cut.scope, 0, "command-center", now, json!({})), false),
                        (_, 2) => (cc.lift_by(&cc.owner, &lid, &cut.id, &cut.scope, 0, "owner", now, json!({})), false),
                        (_, 3) => (cc.lift_by(&cc.authority, &lid, &cut.id, &cut.scope, 0, "cut-authority", now, json!({})), false),
                        (_, 4) => (cc.lift_by(&key(99), &lid, &cut.id, &cut.scope, 0, "command-center", now, json!({})), true),
                        _ => (cc.lift_by(&cc.cut, &lid, &cut.id, &cut.scope, 0, "command-center", now, json!({})), true),
                    };
                    // The table, for this device (not physical: restoreNeedsOwner off).
                    let exempt = cut.role == MRole::Owner;
                    let complete = match (cut.role, actor) {
                        // Under a root the lift key needs its certificate (none is sent here).
                        (MRole::Cc | MRole::Rollback, 0) => !rooted,
                        (MRole::Owner, 2) => true,
                        (MRole::Authority, 0) => !rooted,
                        // Its own retraction needs the owner's part too
                        // (rule 13.1); this one has none.
                        _ => false,
                    };
                    // Complete: lifted at once on an exempt row, else held an hour
                    // (one held Lift per cut, at most 16).
                    let want = if !complete {
                        "no"
                    } else if exempt {
                        "lifted"
                    } else if m.held.iter().any(|(h, _)| *h == cut.id) {
                        "held"
                    } else if m.held.len() >= 16 {
                        "no"
                    } else {
                        "held-new"
                    };
                    let got = c.brain_lift(&w, approved);
                    let got_kind = match got {
                        Ok("lifted") => "lifted",
                        Ok("held") => "held",
                        _ => "no",
                    };
                    prop_assert_eq!(got_kind, want.trim_end_matches("-new"), "lift of {:?} by actor {}: {:?}", m.cuts[t % m.cuts.len()], actor, got);
                    if want == "lifted" {
                        rightful.push(cut.id.clone());
                        m.cuts.retain(|x| x.id != cut.id);
                        m.used_lifts.push(lid.clone());
                    }
                    if want == "held-new" {
                        m.held.push((cut.id.clone(), 0));
                        m.used_lifts.push(lid.clone());
                    }
                    lifts.push((w, approved, cut.id, want != "no"));
                }
                Ev::ReplayLift(i) => {
                    if lifts.is_empty() { continue; }
                    let (w, approved, _, _) = lifts[i % lifts.len()].clone();
                    prop_assert!(c.brain_lift(&w, approved) != Ok("lifted"), "a used lift, or one refused before, never lifts on replay");
                    // A copy of a held Lift changes nothing; a used one is 409.
                }
                Ev::Rollback => {
                    let (ids_before, _) = core_cuts(&mut c, now);
                    c.brain_rollback("rolled-back");
                    let (ids_after, _) = core_cuts(&mut c, now);
                    let new: Vec<String> = ids_after.into_iter().filter(|x| !ids_before.contains(x)).collect();
                    prop_assert_eq!(new.len(), 1);
                    m.cuts.push(MCut { id: new[0].clone(), role: MRole::Rollback, scope: DEV.into(), full: true, lapses: false, left: DAY });
                    m.epoch += 1;
                }
                Ev::Restart => {
                    let saved = c.snapshot();
                    c = core(&cc, rooted);
                    c.restore(&saved).unwrap();
                    host = 0;
                    c.brain_clock(0);
                    m.nonces.clear();
                    m.lease = None;
                }
                Ev::Mono(ms) => {
                    host += ms;
                    m.mono += ms;
                    c.brain_clock(host);
                    c.tick(wall(&m, skew));
                    for x in &mut m.cuts {
                        if x.lapses { x.left = x.left.saturating_sub(ms); }
                    }
                    let lapsed: Vec<String> = m.cuts.iter().filter(|x| x.lapses && x.left == 0).map(|x| x.id.clone()).collect();
                    rightful.extend(lapsed);
                    m.cuts.retain(|x| !(x.lapses && x.left == 0));
                    // Held Lifts act after an hour of the monotonic clock (rule 13.1).
                    for h in &mut m.held {
                        h.1 += ms;
                    }
                    let cuts_now: Vec<String> = m.cuts.iter().map(|x| x.id.clone()).collect();
                    m.held.retain(|(id, _)| cuts_now.contains(id));
                    let acted: Vec<String> = m.held.iter().filter(|(_, age)| *age >= HOUR).map(|(id, _)| id.clone()).collect();
                    m.held.retain(|(_, age)| *age < HOUR);
                    m.cuts.retain(|x| !acted.contains(&x.id));
                    rightful.extend(acted);
                }
                Ev::Wall(d) => {
                    skew = i64::from(d) * YEAR as i64;
                    c.tick(wall(&m, skew));
                }
            }
            let now = wall(&m, skew);
            // The cut set and the epoch are the model's.
            let (ids, epoch) = core_cuts(&mut c, now);
            let mut want: Vec<String> = m.cuts.iter().map(|x| x.id.clone()).collect();
            want.sort();
            prop_assert_eq!(&ids, &want, "cut set");
            prop_assert_eq!(epoch, m.epoch, "cut epoch");
            // A cut leaves only by its rightful lift or by lapsing.
            for id in before.iter().filter(|x| !want.contains(x)) {
                prop_assert!(rightful.contains(id), "cut {} left without its lift", id);
            }
            // Usable => a valid fresh lease and no full cut.
            if c.brain_state() == "leased" {
                prop_assert!(m.lease.as_ref().is_some_and(|(_, until)| m.mono < *until), "brain usable without a live lease");
                prop_assert!(!m.cuts.iter().any(|x| x.full), "brain usable under a full cut");
            }
            let _ = &m.seen;
            let _ = &m.used_lifts;
        }
    }
}

#[derive(Clone, Debug)]
enum Hold {
    /// The monotonic clock moves this many ms.
    Step(u64),
    /// The host restarts: the Core from its saved state, its clock from zero.
    Restart,
    /// A copy of the held Lift arrives.
    Copy,
}

proptest! {
    #![proptest_config(cfg(common::cases(256)))]

    /// (d) The held-Lift timer across save and load (API Standard 7.4 rule
    /// 13.1): a complete Lift acts exactly when an hour of the saved
    /// monotonic clock has passed since it was held, whatever restarts and
    /// copies come between; until then it answers the seconds left, rounded
    /// up, and the cut stays.
    /// Rules: API-7.4.13.1 (P6-LIFT-COOLING)
    #[test]
    fn a_held_lift_acts_after_an_hour_across_restarts(steps in prop::collection::vec(prop_oneof![
        6 => prop::sample::select(vec![1, SEC, 59 * SEC, 10 * MIN, 29 * MIN, 30 * MIN, HOUR - 1, HOUR]).prop_map(Hold::Step),
        2 => Just(Hold::Restart),
        1 => Just(Hold::Copy),
    ], 1..30)) {
        let cc = Cc::default();
        let mut c = core(&cc, false);
        c.brain_clock(0);
        let cut = uid(2, 1);
        c.brain_signal(&cc.cut(&cut, T0), T0).unwrap();
        let mut l = cc.lift(&uid(4, 1), &cut, DEV, T0);
        l["ownerSignature"] = json!(sign(OWNER_K, "lift", &l["lift"]));
        prop_assert_eq!(c.brain_lift(&l, false), Ok("held"));
        let mut held = 0u64;
        let mut host = 0u64;
        for st in steps {
            match st {
                Hold::Step(ms) => {
                    host += ms;
                    held += ms;
                    c.brain_clock(host);
                }
                Hold::Restart => {
                    let saved = c.snapshot();
                    c = core(&cc, false);
                    c.restore(&saved).unwrap();
                    host = 0;
                    c.brain_clock(0);
                }
                Hold::Copy => {
                    let got = c.brain_lift(&l, false);
                    if held < HOUR {
                        prop_assert_eq!(got, Ok("held"));
                        prop_assert_eq!(c.brain_lift_cooling(), Some((HOUR - held).div_ceil(SEC)));
                    } else {
                        prop_assert_eq!(got.map_err(|e| e.0), Err(409), "a used Lift ID");
                    }
                }
            }
            let (ids, _) = core_cuts(&mut c, T0);
            prop_assert_eq!(ids.contains(&cut), held < HOUR, "held {} ms", held);
            prop_assert_eq!(c.brain_cut_set().cooling(&cut), (held < HOUR).then(|| (HOUR - held).div_ceil(SEC)));
        }
    }
}
