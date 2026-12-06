//! Event traces of the brain switch for `formal/trace/check_trace.py`
//! (API Standard 7.4). Each scenario drives the Core against the fake Command
//! Center of `common::cc` and writes down what the device did: every renewal
//! (its nonce), lease accepted or refused, cut, Lift, lapse, restart, and
//! every time the brain went on or off (`brain_state() == "leased"`), on the
//! device's own monotonic clock. Every lease, cut and Lift records the keys
//! whose signatures on it verify (found by checking each signature against
//! every key the scenario knows), and the header records the pinned keys:
//! the checker derives who approved a Lift from these, never from a claim
//! written by the test. With `HEART_TRACE_DIR` set, each scenario
//! writes `<dir>/<name>.json`; `formal/trace/run.sh` then checks every trace.
//! Without it the scenarios still run, and assert the outcomes they expect.
//!
//! A complete Lift that the device holds for its cooling-off (API Standard
//! 7.4 rule 13.1) is written as a `hold` when the device answers `202` with
//! `coolingSec`, and as an accepted `lift` when its cut leaves, an hour later
//! on the monotonic clock, with the keys it carried. `salt` says whether a
//! Lift carries a drill's salt.
mod common;

use common::cc::*;
use ed25519_dalek::SigningKey;
use heart_core::switch::verify_typed;
use heart_core::{Config, Core};
use serde_json::{json, Value};

const DEV: &str = "device:org.example.demo";
const CAP_MS: u64 = 300 * SEC;

/// A cut ID whose bucket on this system, for a broad cut signed by `k`, is
/// below 100: step 1 reaches it (API Standard 7.4 rule 9.8).
fn reaching(k: &SigningKey, from: u64) -> String {
    let pk = k.verifying_key().to_bytes();
    (from..).map(|n| uid(2, n)).find(|id| heart_core::switch::bucket(&pk, id, SYS) < 100).unwrap()
}

struct Tracer {
    c: Core,
    rooted: bool,
    mono: u64,
    /// Real time since the start, across restarts (ms).
    wall: u64,
    on: bool,
    lease_until: Option<u64>,
    events: Vec<Value>,
    device: Value,
    n: u64,
    /// Every key the scenario knows: the signer of a message is the one
    /// whose signature on it verifies.
    known: Vec<String>,
    /// Lifts the device holds for their cooling-off: the cut and the event
    /// written when it leaves.
    held: Vec<(String, Value)>,
}

/// The key among `known` whose `kind` signature `sig` over `obj` verifies, or "".
fn signer(known: &[String], kind: &str, obj: &Value, sig: &Value) -> String {
    let Some(sig) = sig.as_str() else { return String::new() };
    known.iter().find(|k| verify_typed(k, kind, obj, sig)).cloned().unwrap_or_default()
}

fn new_core(cc: &Cc, rooted: bool) -> Core {
    let mut cfg = Config::example();
    cfg.card["modules"] = json!(["control", "properties", "custom", "core", "brain"]);
    cfg.card["brain"] = cc.card_brain(rooted, &["all"]);
    cfg.model = true;
    Core::new(cfg, [3; 32], T0).unwrap()
}

impl Tracer {
    fn new(cc: &Cc, rooted: bool) -> Tracer {
        let mut c = new_core(cc, rooted);
        c.brain_clock(0);
        let p = |k: &SigningKey| json!([public(k)]);
        let pins = json!({"lease": p(&cc.lease), "cut": p(&cc.cut), "lift": p(&cc.lift), "owner": p(&cc.owner),
            "authority": p(&cc.authority), "root": if rooted { p(&cc.root) } else { json!([]) }});
        let device = json!({"rooted": rooted, "physical": false, "capMs": CAP_MS, "reactMs": 300, "pins": pins,
            "waitsMs": {"trip": HOUR, "ccwide": DAY}, "lapseMs": {"prov": DAY, "drill": MIN}});
        let known = [&cc.lease, &cc.cut, &cc.lift, &cc.answer, &cc.decision, &cc.owner, &cc.authority, &cc.root]
            .iter()
            .map(|k| public(k))
            .collect();
        Tracer {
            c,
            rooted,
            mono: 0,
            wall: 0,
            on: false,
            lease_until: None,
            events: Vec::new(),
            device,
            n: 0,
            known,
            held: Vec::new(),
        }
    }

    fn ev(&mut self, mut e: Value) {
        e["t"] = json!(self.mono);
        self.events.push(e);
    }

    /// Writes the Lift of each held cut that has left.
    fn flush_held(&mut self) {
        if self.held.is_empty() {
            return;
        }
        let cuts = self.cuts();
        for (id, e) in core::mem::take(&mut self.held) {
            if cuts.contains(&id) {
                self.held.push((id, e));
            } else {
                self.ev(e);
            }
        }
    }

    /// Emits a `brain` event when the brain went on or off.
    fn sample(&mut self) {
        self.flush_held();
        let on = self.c.brain_state() == "leased";
        if on != self.on {
            self.on = on;
            self.ev(json!({"ev": "brain", "on": on}));
        }
    }

    /// The monotonic clock moves to `t`, stopping where the lease ends so
    /// that the brain's going off is written at that moment.
    fn at(&mut self, t: u64) {
        self.wall += t.saturating_sub(self.mono);
        if let Some(until) = self.lease_until.filter(|u| self.on && *u > self.mono && *u <= t) {
            for step in [until, until + 1] {
                self.mono = step;
                self.c.brain_clock(step);
                self.c.tick(T0);
                self.sample();
            }
        }
        self.mono = self.mono.max(t);
        self.c.brain_clock(self.mono);
        self.c.tick(T0);
        self.sample();
    }

    fn after(&mut self, ms: u64) {
        let t = self.mono + ms;
        self.at(t);
    }

    /// A renewal, and the lease `cc` signs for it (`epoch`, `nonce` override
    /// the echo). Returns whether the device took it.
    fn lease_with(&mut self, cc: &mut Cc, sec: u64, epoch: Option<u64>, nonce: Option<&str>) -> bool {
        let r = self.c.brain_renewal();
        let sent = r["nonce"].as_str().unwrap().to_string();
        self.ev(json!({"ev": "nonce", "nonce": sent}));
        self.n += 1;
        let nonce = nonce.unwrap_or(&sent).to_string();
        let epoch = epoch.unwrap_or_else(|| r["cutEpoch"].as_u64().unwrap());
        let extra = if self.rooted { json!({"scope": "all"}) } else { json!({}) };
        // Signed now, by the device's own clock: its trusted time grows with
        // the monotonic clock, and an ended certificate is refused.
        let now = T0 + self.wall;
        let mut w = cc.lease_raw(&cc.lease, &nonce, epoch, &uid(1, self.n), now, sec, &["explain"], extra);
        if self.rooted {
            let lease_key = cc.lease.clone();
            w["certificate"] = cc.certificate(&lease_key, &["lease"], &["all"], now - HOUR, now + HOUR);
        }
        let ok = self.c.brain_lease(&w, now).is_ok();
        let len = (sec * SEC).min(CAP_MS);
        let key = signer(&self.known, "lease", &w["lease"], &w["signature"]);
        self.ev(json!({"ev": "lease", "nonce": nonce, "epoch": epoch, "lenMs": len, "key": key, "accepted": ok}));
        if ok {
            self.lease_until = Some(self.mono + len);
        }
        self.sample();
        ok
    }

    fn lease(&mut self, cc: &mut Cc, sec: u64) -> bool {
        self.lease_with(cc, sec, None, None)
    }

    /// A Cut wrapper of row `kind` (check_trace.py's names). Returns whether
    /// it was applied (a duplicate is not).
    fn cut(&mut self, w: &Value, kind: &str) -> bool {
        let before = self.epoch();
        let r = self.c.brain_signal(w, T0);
        let applied = r.is_ok() && self.epoch() == before + 1;
        let key = signer(&self.known, "cut", &w["signal"], &w["signature"]);
        self.ev(json!({"ev": "cut", "id": w["signal"]["id"], "kind": kind, "key": key, "accepted": applied}));
        self.sample();
        applied
    }

    /// A Lift; with `owner`, the owner approves it with an `ownerSignature`
    /// by the pinned owner key. The event records the keys whose signatures
    /// verify on it, and the key holders it names.
    fn lift(&mut self, cc: &Cc, w: &Value, owner: bool) -> bool {
        let mut w = w.clone();
        if owner {
            w["ownerSignature"] = json!(sign_as(&cc.owner, "lift", &w["lift"]));
        }
        let got = self.c.brain_lift(&w, false);
        let key = signer(&self.known, "lift", &w["lift"], &w["signature"]);
        let owner_key = signer(&self.known, "lift", &w["lift"], &w["ownerSignature"]);
        let restore_key = signer(&self.known, "restore", &w["restore"]["restore"], &w["restore"]["signature"]);
        let holders = w["lift"]["holders"].as_array().map_or(0, Vec::len);
        let salt = w["lift"].get("drill").is_some();
        let e = json!({"ev": "lift", "id": w["lift"]["cut"], "key": key, "ownerKey": owner_key, "restoreKey": restore_key,
            "holders": holders, "salt": salt, "accepted": got == Ok("lifted")});
        if got == Ok("held") {
            let id = w["lift"]["cut"].as_str().unwrap_or("").to_string();
            // A new hold now (a copy of a held Lift changes nothing); the
            // accepted Lift is written when the cut leaves.
            if !self.held.iter().any(|(h, _)| *h == id) {
                let mut hold = e.clone();
                hold["ev"] = json!("hold");
                hold.as_object_mut().unwrap().remove("accepted");
                self.ev(hold);
                let mut e = e;
                e["accepted"] = json!(true);
                self.held.push((id, e));
            }
        } else {
            self.ev(e);
        }
        self.sample();
        matches!(got, Ok("lifted" | "held"))
    }

    fn epoch(&mut self) -> u64 {
        self.view()["cutEpoch"].as_u64().unwrap()
    }

    fn view(&mut self) -> Value {
        let msg = match self.c.api(heart_core::Request::get("/heart/v1/brain", common::operator()), T0) {
            heart_core::Step::Done(r) => r.json(),
            heart_core::Step::Effect { .. } => panic!("reading needs no effect"),
        };
        msg["data"].clone()
    }

    fn cuts(&mut self) -> Vec<String> {
        self.view()["cuts"].as_array().unwrap().iter().map(|x| x["id"].as_str().unwrap().to_string()).collect()
    }

    /// What the device says it holds, for the checker to compare.
    fn state(&mut self) {
        let (cuts, epoch) = (self.cuts(), self.epoch());
        self.ev(json!({"ev": "state", "cuts": cuts, "epoch": epoch}));
    }

    /// The host restarts: a new Core from the saved state; the monotonic
    /// clock starts again; the lease and the nonces are gone.
    fn restart(&mut self, cc: &Cc) {
        let saved = self.c.snapshot();
        let mut c = new_core(cc, self.rooted);
        c.restore(&saved).unwrap();
        c.brain_clock(0);
        // `t`: the uptime at which the device went down, so that the checker counts it.
        self.ev(json!({"ev": "restart"}));
        self.c = c;
        self.mono = 0;
        self.lease_until = None;
        self.on = false;
        self.sample();
    }

    fn write(&self, name: &str) {
        if let Ok(dir) = std::env::var("HEART_TRACE_DIR") {
            let path = std::path::Path::new(&dir).join(format!("{name}.json"));
            let out = json!({"device": self.device, "events": self.events});
            std::fs::write(&path, serde_json::to_string_pretty(&out).unwrap()).unwrap();
        }
    }
}

/// Without a root: a lease; the owner's cut, which the Command Center alone
/// cannot lift; a stale lease refused; the owner's Lift; the Command Center's
/// cut, which survives a restart; a replayed cut; a replayed nonce; its Lift
/// with the owner present; a lease that runs out.
#[test]
fn trace_owner_and_command_center_cuts_across_a_restart() {
    let mut cc = Cc::default();
    let mut t = Tracer::new(&cc, false);
    assert!(t.lease(&mut cc, 120));
    t.after(10 * SEC);
    let owner_cut = cc.cut_by(&cc.owner, &uid(2, 1), "brain-off", DEV, T0, json!({"by": "owner"}));
    assert!(t.cut(&owner_cut, "owner"));
    assert!(!t.on);
    t.after(SEC);
    assert!(
        !t.lift(&cc, &cc.lift(&uid(4, 1), &uid(2, 1), DEV, T0), false),
        "the Command Center alone cannot lift the owner's cut"
    );
    assert!(!t.lease_with(&mut cc, 120, Some(0), None), "a lease for the epoch before the cut");
    assert!(t.lease(&mut cc, 120), "a lease under a cut is harmless: taken, not used");
    assert!(!t.on, "a lease never removes a cut");
    let owner_lift = cc.lift_by(&cc.owner, &uid(4, 2), &uid(2, 1), DEV, 0, "owner", T0, json!({}));
    assert!(t.lift(&cc, &owner_lift, false));
    t.state();
    t.after(5 * SEC);
    assert!(t.lease(&mut cc, 120));
    assert!(t.on);
    t.after(20 * SEC);
    let cc_cut = cc.cut(&uid(2, 2), T0 - YEAR);
    assert!(t.cut(&cc_cut, "cc"), "a cut dated a year ago is obeyed");
    t.state();
    t.after(SEC);
    t.restart(&cc);
    t.state();
    assert!(!t.cut(&cc_cut, "cc"), "the same cut after the restart is a duplicate");
    assert!(t.lease(&mut cc, 120));
    assert!(!t.on, "the cut survived the restart");
    let lift = cc.lift(&uid(4, 3), &uid(2, 2), DEV, T0);
    assert!(!t.lift(&cc, &lift, false), "it waits for the owner");
    assert!(t.lift(&cc, &lift, true));
    t.after(HOUR);
    t.state();
    // The last lease was taken while the cut stood, for the epoch it named: it counts again.
    let r = t.c.brain_renewal();
    let n = r["nonce"].as_str().unwrap().to_string();
    t.ev(json!({"ev": "nonce", "nonce": n}));
    let w = cc.lease_raw(&cc.lease, &n, r["cutEpoch"].as_u64().unwrap(), &uid(1, 90), T0, 60, &["explain"], json!({}));
    let ok = t.c.brain_lease(&w, T0).is_ok();
    t.ev(json!({"ev": "lease", "nonce": n, "epoch": r["cutEpoch"], "lenMs": 60 * SEC, "key": public(&cc.lease), "accepted": ok}));
    assert!(ok);
    t.lease_until = Some(t.mono + 60 * SEC);
    t.sample();
    let again =
        cc.lease_raw(&cc.lease, &n, r["cutEpoch"].as_u64().unwrap(), &uid(1, 91), T0, 60, &["explain"], json!({}));
    let ok = t.c.brain_lease(&again, T0).is_ok();
    t.ev(json!({"ev": "lease", "nonce": n, "epoch": r["cutEpoch"], "lenMs": 60 * SEC, "key": public(&cc.lease), "accepted": ok}));
    assert!(!ok, "a nonce gives one lease");
    t.after(2 * MIN);
    assert!(!t.on, "the lease ran out");
    t.write("owner-and-command-center");
}

/// Without a root: a tripwire's cut, lifted only after an hour (and not by
/// the Command Center alone); within 30 days no second cut from the same
/// key; then a wide Command Center cut that three key holders cannot lift
/// before a day, which lapses after a day on the saved clock; a lease longer
/// than the cap, clamped.
#[test]
fn trace_tripwire_and_key_holders_wait_on_the_monotonic_clock() {
    let mut cc = Cc::default();
    let mut t = Tracer::new(&cc, false);
    assert!(t.lease(&mut cc, 600), "longer than the cap: clamped, not refused");
    t.after(CAP_MS - SEC);
    assert!(t.on);
    t.after(2 * SEC);
    assert!(!t.on, "the cap, not 600 s");
    assert!(t.lease(&mut cc, 120));
    let trip = cc.cut_by(&cc.cut, &uid(2, 1), "brain-off", DEV, T0, json!({"trip": true}));
    assert!(t.cut(&trip, "trip"));
    let reviewed =
        |n: u64| cc.lift_by(&cc.lift, &uid(4, n), &uid(2, 1), DEV, 0, "command-center", T0, json!({"review": REVIEW}));
    t.after(HOUR - SEC);
    assert!(!t.lift(&cc, &reviewed(1), true), "before the hour");
    t.after(SEC);
    assert!(!t.lift(&cc, &reviewed(2), false), "and not without the owner");
    assert!(t.lift(&cc, &reviewed(3), true));
    t.after(HOUR);
    assert!(t.lease(&mut cc, 120));
    assert!(t.on);
    let wide = cc.cut_by(&cc.cut, &reaching(&cc.cut, 2000), "brain-off", "all", T0, json!({}));
    assert!(!t.cut(&wide, "ccwide"), "without a root, one cut per signer per 30 days");
    t.after(30 * DAY);
    assert!(t.lease(&mut cc, 120));
    assert!(t.on);
    let wide_id = reaching(&cc.cut, 3000);
    let wide = cc.cut_by(&cc.cut, &wide_id, "brain-off", "all", T0, json!({}));
    assert!(t.cut(&wide, "ccwide"));
    let holders = json!({"holders": ["kh1@example.org", "kh2@example.org", "kh3@example.org"], "review": REVIEW});
    let kh = |n: u64| cc.lift_by(&cc.lift, &uid(4, n), &wide_id, "all", 0, "key-holders", T0, holders.clone());
    t.after(12 * HOUR);
    assert!(!t.lift(&cc, &kh(4), false), "half a day is not a day");
    t.restart(&cc);
    t.after(12 * HOUR - 1);
    assert!(!t.lift(&cc, &kh(5), false), "the wait survives the restart, and the restart adds nothing");
    assert_eq!(t.cuts(), vec![wide_id.clone()]);
    t.after(1);
    assert!(t.cuts().is_empty(), "without a root it lapses after a day, on the saved clock");
    t.ev(json!({"ev": "lapse", "id": wide_id}));
    t.state();
    assert!(t.lease(&mut cc, 120));
    assert!(t.on);
    // A state found rolled back: the system's own cut, which the lift key
    // alone does not lift; the lift key and the owner do.
    let before = t.cuts();
    t.c.brain_rollback("older than the last one written");
    let id = t.cuts().into_iter().find(|x| !before.contains(x)).unwrap();
    t.ev(json!({"ev": "cut", "id": id, "kind": "rollback", "key": "", "accepted": true}));
    t.sample();
    assert!(!t.lift(&cc, &cc.lift(&uid(4, 20), &id, DEV, T0), false), "the lift key alone");
    assert!(t.lift(&cc, &cc.lift(&uid(4, 21), &id, DEV, T0), true));
    t.after(HOUR);
    t.state();
    assert!(t.lease(&mut cc, 120));
    assert!(t.on);
    t.write("tripwire-and-key-holders");
}

/// With a root: a lease under its certificate; an authority's logged wide
/// cut, which the Command Center cannot lift, lifted at once by the root's
/// logged restore (unconfirmed: its hour); an unlogged wide cut, provisional,
/// which survives a restart and lapses after 24 hours on the saved clock; the
/// owner's own cut and Lift.
#[test]
fn trace_root_restore_and_a_provisional_cut_that_lapses() {
    let mut cc = Cc::default();
    let all = cc.log.all();
    let mut t = Tracer::new(&cc, true);
    assert!(t.lease(&mut cc, 300));
    assert!(t.on);
    t.after(MIN);
    let w = cc.cut_by(&cc.authority, &uid(2, 1), "brain-off", "all", T0, json!({"by": "cut-authority"}));
    // Logged, and at its last step an hour later (rule 9.8).
    let w = cc.log_cut(w, T0 - HOUR, &all);
    let authority = cc.authority.clone();
    let w = cc.rollout(w, &authority, 3, T0, T0, &all);
    assert!(t.cut(&w, "wide"));
    assert!(!t.lift(&cc, &cc.lift(&uid(4, 1), &uid(2, 1), "all", T0), true), "a wide cut is the root's");
    let restore = cc.restore(&uid(5, 1), &uid(2, 1), "all", T0, T0 + HOUR, T0 + DAY, 0, T0 + HOUR, &all);
    let mut l = cc.lift_by(&cc.lift, &uid(4, 2), &uid(2, 1), "all", 0, "root", T0, json!({}));
    l["restore"] = restore;
    assert!(t.lift(&cc, &l, false));
    assert!(t.lease(&mut cc, 300));
    assert!(t.on);
    t.after(MIN);
    let prov_id = reaching(&cc.authority, 2000);
    let prov = cc.cut_by(&cc.authority, &prov_id, "brain-off", "all", T0, json!({"by": "cut-authority"}));
    assert!(t.cut(&prov, "prov"));
    assert!(t.view()["cuts"][0]["provisional"] == json!(true));
    let second = cc.cut_by(
        &cc.authority,
        &reaching(&cc.authority, 3000),
        "brain-off",
        "all",
        T0,
        json!({"by": "cut-authority"}),
    );
    // Not in the trace: the limits per signer (Section 5) are not part of check_trace.py's rules.
    assert_eq!(t.c.brain_signal(&second, T0).unwrap_err().0, 409, "a second unlogged wide cut is not obeyed");
    t.after(10 * HOUR);
    t.restart(&cc);
    t.after(14 * HOUR - SEC);
    assert_eq!(t.cuts(), vec![prov_id.clone()], "not yet: the 24 hours run on the saved clock");
    t.after(SEC);
    assert!(t.cuts().is_empty(), "lapsed");
    t.ev(json!({"ev": "lapse", "id": prov_id}));
    t.state();
    let owner_cut = cc.cut_by(&cc.owner, &uid(2, 4), "brain-off", DEV, T0, json!({"by": "owner"}));
    assert!(t.lease(&mut cc, 300));
    assert!(t.on);
    assert!(t.cut(&owner_cut, "owner"));
    let ol = cc.lift_by(&cc.owner, &uid(4, 3), &uid(2, 4), DEV, 0, "owner", T0, json!({}));
    assert!(t.lift(&cc, &ol, false));
    assert!(t.lease(&mut cc, 300));
    assert!(t.on);
    t.after(6 * MIN);
    assert!(!t.on);
    t.state();
    t.write("root-and-provisional");
}
