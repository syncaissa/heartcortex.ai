//! The Core 0.11 counting and lift rules on the device (API Standard 7.4 rules 3.5, 9.7,
//! 9.8, 11, 11.1, 13.1, 14, 16 and 24; HEART Warden 1.0, Sections 5 rule 11,
//! 6.2 rules 8 and 9, 6.3 rule 5 and 8 rule 4): the per-system cap of cuts
//! from others, broad cuts in steps, drills that look like cuts, a lift that
//! is harder than a cut, the lease policy's end, one key for one job, and
//! nothing the brain wrote carried over a cut.
mod common;

use common::cc::*;
use ed25519_dalek::SigningKey;
use heart_core::switch::{self, Applied, CutSet, Facts, LiftCheck, Pins};
use heart_core::warden::{self, Warden, WardenConfig};
use heart_core::{Config, Core, Request, Step};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};

const DEV: &str = "device:org.example.demo";

fn core_with(cc: &Cc, rooted: bool, brain_extra: Value) -> Core {
    let mut cfg = Config::example();
    cfg.card["modules"] = json!(["control", "properties", "custom", "core", "brain"]);
    cfg.card["labels"] = json!({"fleet": FLEET});
    cfg.card["profiles"] = json!(["greenhouse"]);
    let mut brain = cc.card_brain(rooted, &["all"]);
    merge(&mut brain, brain_extra);
    cfg.card["brain"] = brain;
    cfg.model = true;
    let mut c = Core::new(cfg, [3; 32], T0).unwrap();
    c.brain_clock(0);
    c
}

fn ids(c: &Core) -> Vec<String> {
    c.brain_cut_set().cuts.iter().map(|x| x.id.clone()).collect()
}

/// A cut of this device by `k`, certified for `cut` (`DEV`) and logged, under a root.
fn certified_cut(cc: &mut Cc, k: &SigningKey, id: &str, at: u64) -> Value {
    certified_cut_seen(cc, k, id, at, at)
}

/// [`certified_cut`] logged under a head at `head_at`: a proof counts only
/// under a head at most an hour old on the system's trusted time (rule 10.6).
fn certified_cut_seen(cc: &mut Cc, k: &SigningKey, id: &str, at: u64, head_at: u64) -> Value {
    let mut w = cc.cut_by(k, id, "brain-off", DEV, at, json!({}));
    w["certificate"] = cc.certificate(k, &["cut"], &[DEV], at - HOUR, at + HOUR);
    let all = cc.log.all();
    cc.log_cut(w, head_at, &all)
}

/// The first `uid(2, n)` from `from` whose bucket for `k` on this system is in `range`.
fn id_in(k: &SigningKey, range: core::ops::Range<u32>, from: u64) -> String {
    let pk = k.verifying_key().to_bytes();
    (from..).map(|n| uid(2, n)).find(|id| range.contains(&switch::bucket(&pk, id, SYS))).unwrap()
}

fn post(c: &mut Core, path: &str, body: &Value, now: u64) -> heart_core::Response {
    let k = format!("p2-{}", &common::sha256_hex(body.to_string().as_bytes())[..16]);
    match c.api(Request::json("POST", path, body, common::operator()).with_key(&k), now) {
        Step::Done(r) => r,
        Step::Effect { .. } => panic!("no effect expected"),
    }
}

// ================================================================ the device cap

/// Rule 11.1: whatever the number of keys, a system obeys at most 4 cuts
/// from others in 24 hours and 10 in 30 days, on its saved monotonic
/// clock; the 5th and the 11th are `409` with `cap: "device"`, change
/// nothing and leave their ID unseen. The owner's and the system's own cuts
/// are never capped. A restart forgets nothing; the renewal reports the counts.
/// Rules: API-7.4.11.1, API-7.4.15 (P6-CAP-DEVICE)
#[test]
fn cuts_from_others_are_capped_on_each_system_whatever_the_number_of_keys() {
    let mut cc = Cc::default();
    let mut c = core_with(&cc, true, json!({}));
    let keys: Vec<SigningKey> = (0..12).map(|i| key(60 + i)).collect();
    // Four keys, four cuts, one day.
    for (i, k) in keys[..4].iter().enumerate() {
        let w = certified_cut(&mut cc, k, &uid(2, i as u64), T0);
        assert!(matches!(c.brain_signal_applied(&w, T0), Ok(Applied::Cut(_))), "cut {i}");
    }
    assert_eq!(c.brain_renewal()["caps"], json!({"day": 4, "month": 4, "year": 4}));
    assert_eq!(c.brain_renewal()["protocol"], 3);
    let fifth = certified_cut(&mut cc, &keys[4], &uid(2, 4), T0);
    let epoch = c.brain_cut_set().epoch;
    let e = c.brain_signal_applied(&fifth, T0).unwrap_err();
    assert_eq!((e.0, e.1), (409, switch::CAP_DEVICE));
    assert_eq!(c.brain_cut_set().epoch, epoch, "the 5th changes nothing");
    // Over HTTP: 409 conflict with cap: "device".
    let r = post(&mut c, "/heart/v1/brain/signal", &fifth, T0);
    assert_eq!(
        (r.status, r.json()["code"].clone(), r.json()["cap"].clone()),
        (409, json!("conflict"), json!("device"))
    );
    // The owner's cut and the system's own: never capped.
    c.brain_signal(&cc.cut_by(&cc.owner, &uid(7, 1), "brain-off", DEV, T0, json!({})), T0).unwrap();
    assert!(matches!(c.brain_own_cut(&uid(8, 1), "self-cut"), Ok(Applied::Cut(_))));
    // A restart forgets nothing.
    let saved = c.snapshot();
    let mut again = core_with(&cc, true, json!({}));
    again.restore(&saved).unwrap();
    again.brain_clock(0);
    assert_eq!(again.brain_signal(&fifth, T0).unwrap_err().1, switch::CAP_DEVICE, "after a restart");
    // A record exactly 24 hours old is outside the window; the ID was never seen.
    again.brain_clock(DAY - 1);
    assert_eq!(again.brain_signal(&fifth, T0).unwrap_err().1, switch::CAP_DEVICE, "24 h less a millisecond");
    again.brain_clock(DAY);
    // Each resent under a head fresh on the system's trusted time (rule 10.6).
    let fifth = certified_cut_seen(&mut cc, &keys[4], &uid(2, 4), T0, T0 + DAY);
    assert!(matches!(again.brain_signal_applied(&fifth, T0), Ok(Applied::Cut(_))), "24 h on: the 5th applies");
    // Ten in 30 days: four more the next day, one the day after; then the 11th.
    for (i, k) in keys[5..9].iter().enumerate() {
        let n = 5 + i as u64;
        let w = certified_cut_seen(&mut cc, k, &uid(2, n), T0, T0 + DAY);
        if i < 3 {
            assert!(matches!(again.brain_signal_applied(&w, T0), Ok(Applied::Cut(_))), "cut {n}");
        } else {
            assert_eq!(again.brain_signal(&w, T0).unwrap_err().1, switch::CAP_DEVICE, "the day's 5th");
            again.brain_clock(2 * DAY);
            let w = certified_cut_seen(&mut cc, k, &uid(2, n), T0, T0 + 2 * DAY);
            assert!(matches!(again.brain_signal_applied(&w, T0), Ok(Applied::Cut(_))), "cut {n}, a day on");
        }
    }
    let w = certified_cut_seen(&mut cc, &keys[9], &uid(2, 9), T0, T0 + 2 * DAY);
    assert!(matches!(again.brain_signal_applied(&w, T0), Ok(Applied::Cut(_))), "the 10th in 30 days");
    again.brain_clock(4 * DAY);
    let eleventh = certified_cut_seen(&mut cc, &keys[10], &uid(2, 10), T0, T0 + 4 * DAY);
    assert_eq!(again.brain_signal(&eleventh, T0).unwrap_err().1, switch::CAP_DEVICE, "the 11th in 30 days");
    assert_eq!(again.brain_renewal()["caps"]["month"], 10);
    again.brain_clock(30 * DAY);
    let eleventh = certified_cut_seen(&mut cc, &keys[10], &uid(2, 10), T0, T0 + 30 * DAY);
    assert!(matches!(again.brain_signal_applied(&eleventh, T0), Ok(Applied::Cut(_))), "30 days after the first");
}

/// Rule 11.1 with a Part 8 profile's lower numbers (`brain.deviceCap`; Part 8,
/// Section 3 rule 3.7): the judge and the Warden obey them; the owner's cut
/// is never capped.
/// Rules: API-7.4.11.1, W-6.2.8
#[test]
fn a_profiles_lower_device_cap_is_obeyed_by_the_judge_and_the_warden() {
    let cc = Cc::default();
    let mut brain = cc.card_brain(false, &["all"]);
    let keys: Vec<SigningKey> = (0..3).map(|i| key(60 + i)).collect();
    for (i, k) in keys.iter().enumerate() {
        brain["cutAuthorities"]
            .as_array_mut()
            .unwrap()
            .push(json!({"id": format!("a{i}"), "key": public(k), "by": "cut-authority", "scopes": [DEV]}));
    }
    let mut pins = Pins::from_brain(&brain, false);
    pins.device_cap = Some([2, 10, 40]);
    let facts = Facts::from_card(&json!({"system": {"id": SYS}, "brain": {"owner": OWNER}}));
    let mut set = CutSet::default();
    for (i, k) in keys[..2].iter().enumerate() {
        assert!(matches!(
            set.apply_cut(&pins, &facts, &cc.cut_by(k, &uid(2, i as u64), "brain-off", DEV, T0, json!({})), 0),
            Ok(Applied::Cut(_))
        ));
    }
    let third = cc.cut_by(&keys[2], &uid(2, 2), "brain-off", DEV, T0, json!({}));
    assert_eq!(set.apply_cut(&pins, &facts, &third, 0).unwrap_err().1, switch::CAP_DEVICE, "the profile's 2 a day");
    assert!(matches!(
        set.apply_cut(&pins, &facts, &cc.cut_by(&cc.owner, &uid(7, 1), "brain-off", DEV, T0, json!({})), 0),
        Ok(Applied::Cut(_))
    ));
    // Higher numbers than the standard's are never applied.
    let mut many = CutSet::default();
    let more: Vec<SigningKey> = (0..5).map(|i| key(90 + i)).collect();
    let mut b2 = cc.card_brain(false, &["all"]);
    for (i, k) in more.iter().enumerate() {
        b2["cutAuthorities"]
            .as_array_mut()
            .unwrap()
            .push(json!({"id": format!("m{i}"), "key": public(k), "by": "cut-authority", "scopes": [DEV]}));
    }
    let mut loose2 = Pins::from_brain(&b2, false);
    loose2.device_cap = Some([9, 99, 99]);
    for (i, k) in more.iter().enumerate() {
        let got = many.apply_cut(&loose2, &facts, &cc.cut_by(k, &uid(3, i as u64), "brain-off", DEV, T0, json!({})), 0);
        if i < 4 {
            assert!(got.is_ok(), "{i}");
        } else {
            assert_eq!(got.unwrap_err().1, switch::CAP_DEVICE, "never above 4 a day");
        }
    }
    // The Warden, provisioned with the pins, judges with them.
    let mut cfg = wcfg();
    cfg.pins = Some(pins);
    cfg.system = SYS.into();
    let mut w = Warden::new(cfg);
    for (i, k) in keys.iter().enumerate() {
        w.offer_cut(&cc.cut_by(k, &uid(2, i as u64), "brain-off", DEV, T0, json!({})));
    }
    assert_eq!(w.cut_set().cuts.len(), 2, "the Warden obeys the profile's 2 a day");
}

/// Rule 11.1: the wall clock changes nothing; the windows run on the saved
/// monotonic clock, and a confirmation is never counted.
/// Rules: API-7.4.11.1
#[test]
fn the_device_cap_runs_on_the_monotonic_clock_and_counts_no_confirmation() {
    let mut cc = Cc::default();
    let mut c = core_with(&cc, true, json!({}));
    let keys: Vec<SigningKey> = (0..6).map(|i| key(80 + i)).collect();
    for (i, k) in keys[..4].iter().enumerate() {
        c.brain_signal(&certified_cut(&mut cc, k, &uid(2, i as u64), T0), T0).unwrap();
    }
    // The wall clock a year ahead, then back: still capped.
    c.tick(T0 + 365 * DAY);
    let w = certified_cut(&mut cc, &keys[4], &uid(2, 4), T0);
    assert_eq!(c.brain_signal(&w, T0).unwrap_err().1, switch::CAP_DEVICE);
    // A confirmation by another authority certified for cut: not a cut, never counted.
    let mut conf = cc.cut_by(&keys[5], &uid(2, 50), "brain-off", DEV, T0, json!({"confirms": uid(2, 0)}));
    conf["certificate"] = cc.certificate(&keys[5], &["cut"], &[DEV], T0 - HOUR, T0 + HOUR);
    let all = cc.log.all();
    let conf = cc.log_cut(conf, T0, &all);
    assert!(matches!(c.brain_signal_applied(&conf, T0), Ok(Applied::Confirmed(_))));
    assert_eq!(c.brain_cut_set().caps(), [4, 4, 4]);
}

/// Rule 11: one unlogged wide cut per system in 30 days, whoever signs; its
/// logged version still upgrades it, and the slot stays taken.
/// Rules: API-7.4.11 (P6-UNLOGGED-ONE)
#[test]
fn one_unlogged_wide_cut_per_system_whoever_signs() {
    let mut cc = Cc::default();
    let mut c = core_with(&cc, true, json!({}));
    let (a, b) = (key(70), key(71));
    let mut first = cc.cut_by(&a, &uid(2, 1), "brain-off", DEV, T0, json!({}));
    first["certificate"] = cc.certificate(&a, &["cut"], &[DEV], T0 - HOUR, T0 + HOUR);
    c.brain_signal(&first, T0).unwrap();
    assert_eq!(c.brain_cut_set().unlogged_slot.as_ref().map(|s| s.id.clone()), Some(uid(2, 1)));
    let mut second = cc.cut_by(&b, &uid(2, 2), "brain-off", DEV, T0, json!({}));
    second["certificate"] = cc.certificate(&b, &["cut"], &[DEV], T0 - HOUR, T0 + HOUR);
    assert_eq!(c.brain_signal(&second, T0).unwrap_err().0, 409, "another signer");
    // The first one's logged version upgrades it; the slot stays.
    let all = cc.log.all();
    let logged = cc.log_cut(first, T0, &all);
    assert!(matches!(c.brain_signal_applied(&logged, T0), Ok(Applied::Upgraded(_))));
    assert!(c.brain_cut_set().unlogged_slot.is_some());
    assert_eq!(c.brain_signal(&second, T0).unwrap_err().0, 409, "still within 30 days");
    // A logged one from the other signer applies.
    let all = cc.log.all();
    assert!(matches!(c.brain_signal_applied(&cc.log_cut(second.clone(), T0, &all), T0), Ok(Applied::Cut(_))));
    c.brain_clock(30 * DAY);
    assert!(c.brain_cut_set().unlogged_slot.is_none(), "it empties at 30 days");
}

// ================================================================ steps

/// Rule 9.8: a broad cut from anyone but the owner reaches a system only at
/// the step its bucket falls in: below 100 at step 1, below 1,000 at step
/// 2, every system at step 3, each step proved by a `rollout` entry under a
/// witnessed head at least 30 or 60 minutes after the head of the cut's own
/// log. A system the step does not reach answers `200` with `staged: true`,
/// records nothing and leaves the ID unseen. The owner's cut is never staged.
/// Rules: API-7.4.9.8, API-7.4.15 (P6-ROLLOUT)
#[test]
fn broad_cuts_arrive_in_steps() {
    let mut cc = Cc::default();
    let mut c = core_with(&cc, true, json!({}));
    let auth = cc.authority.clone();
    let all = cc.log.all();
    // Bucket from 100 to 999: step 1 does not reach, step 2 does.
    let id = id_in(&auth, 100..1000, 1);
    let bare = cc.cut_by(&auth, &id, "brain-off", "all", T0, json!({}));
    let before = c.brain_switch_state();
    assert_eq!(c.brain_signal_applied(&bare, T0), Ok(Applied::Staged));
    let r = post(&mut c, "/heart/v1/brain/signal", &bare, T0);
    assert_eq!((r.status, r.json()), (200, json!({"staged": true})));
    assert_eq!(c.brain_switch_state(), before, "a staged cut records nothing, not even its ID");
    let logged = cc.log_cut(bare, T0, &all);
    assert_eq!(c.brain_signal_applied(&logged, T0), Ok(Applied::Staged), "logged, without a step proof");
    // Step 2 proved a second too early, then on time.
    let early = cc.rollout(logged.clone(), &auth, 2, T0 + 30 * MIN - SEC, T0 + 30 * MIN - SEC, &all);
    assert_eq!(c.brain_signal_applied(&early, T0), Ok(Applied::Staged), "29:59 after the cut's head");
    let other_key = cc.rollout(logged.clone(), &key(99), 2, T0 + 30 * MIN, T0 + 30 * MIN, &all);
    assert_eq!(c.brain_signal_applied(&other_key, T0), Ok(Applied::Staged), "a rollout naming another key");
    let short = cc.rollout(logged.clone(), &auth, 2, T0 + 30 * MIN, T0 + 30 * MIN, &[0, 1]);
    assert_eq!(c.brain_signal_applied(&short, T0), Ok(Applied::Staged), "a rollout under a head short of the quorum");
    let on_time = cc.rollout(logged, &auth, 2, T0 + 30 * MIN, T0 + 30 * MIN, &all);
    assert!(
        matches!(c.brain_signal_applied(&on_time, T0), Ok(Applied::Cut(_))),
        "30:00: step 2 reaches bucket 100 to 999"
    );
    // Bucket 1,000 or more: step 2 does not reach; step 3 at 60:00 does.
    let id = id_in(&auth, 1000..10_000, 1);
    let w = cc.cut_by(&auth, &id, "revoke-use", "all", T0, json!({"use": "chat"}));
    let w = cc.log_cut(w, T0, &all);
    let step2 = cc.rollout(w.clone(), &auth, 2, T0 + 30 * MIN, T0 + 30 * MIN, &all);
    assert_eq!(c.brain_signal_applied(&step2, T0), Ok(Applied::Staged));
    let early3 = cc.rollout(w.clone(), &auth, 3, T0 + 60 * MIN - SEC, T0 + 60 * MIN - SEC, &all);
    assert_eq!(c.brain_signal_applied(&early3, T0), Ok(Applied::Staged), "59:59");
    let step3 = cc.rollout(w, &auth, 3, T0 + 60 * MIN, T0 + 60 * MIN, &all);
    assert!(matches!(c.brain_signal_applied(&step3, T0), Ok(Applied::Cut(_))), "step 3 reaches every system");
    // The owner's broad cut is never staged.
    let owners = id_in(&cc.owner, 9000..10_000, 100_000);
    assert!(matches!(
        c.brain_signal_applied(&cc.cut_by(&cc.owner, &owners, "brain-off", "all", T0, json!({})), T0),
        Ok(Applied::Cut(_))
    ));
}

/// Rule 9.8: the bucket is SHA-256 of "HEART-v1/bucket", a zero byte, the
/// signer's key, the ID, a zero byte and the system ID; its first four
/// bytes big-endian modulo 10,000.
/// Rules: API-7.4.9.8
#[test]
fn the_bucket_is_computed_as_the_rule_says() {
    let k = key(11).verifying_key().to_bytes();
    let mut h = Sha256::new();
    h.update(b"HEART-v1/bucket");
    h.update([0]);
    h.update(k);
    h.update(b"x");
    h.update([0]);
    h.update(SYS.as_bytes());
    let d = h.finalize();
    assert_eq!(switch::bucket(&k, "x", SYS), u32::from_be_bytes([d[0], d[1], d[2], d[3]]) % 10_000);
    assert!((0..500).all(|n| switch::bucket(&k, &uid(2, n), SYS) < 10_000));
}

// ================================================================ drills

/// Rule 9.7: a drill is the Command Center's ordinary cut with a mark; the
/// brain view shows a drill and a real cut alike. Its Lift with the salt
/// needs no owner and is held the hour of every Lift (rule 13.1), so the
/// time without a brain tells nothing; once held, the drill leaves the
/// count of rule 10.5, always, and the device ring while no 30 days, by
/// drill date, hold 2 others that left it. So drill, drill, real in one day:
/// the real cut applies. A
/// wrong salt is refused. A Command Center that has sent a lease with
/// `policy` never drills with `drill: true`.
/// Rules: API-7.4.9.7, API-7.4.10.5, API-7.4.13.1 (P6-DRILL-HIDDEN, P6-CONFIRM-TARGET, P6-DRILL-TIME)
#[test]
fn drills_look_like_cuts_and_their_salt_ends_them() {
    let cc = Cc::default();
    let salt = [7u8; 32];
    let mark = b64(&Sha256::digest([b"HEART-v1/drill\0".as_slice(), &salt].concat()));
    assert_eq!(b64(&switch::drill_mark(&salt)), mark);
    let drill = cc.cut_by(&cc.cut, &uid(2, 1), "brain-off", DEV, T0, json!({"mark": mark}));
    let real = cc.cut_by(&cc.cut, &uid(2, 1), "brain-off", DEV, T0, json!({"mark": b64(&[9u8; 32])}));
    let mut a = core_with(&cc, false, json!({}));
    let mut b = core_with(&cc, false, json!({}));
    a.brain_signal(&drill, T0).unwrap();
    b.brain_signal(&real, T0).unwrap();
    let view = |c: &mut Core| match c.api(Request::get("/heart/v1/brain", common::operator()), T0) {
        Step::Done(r) => r.json()["data"].clone(),
        Step::Effect { .. } => panic!(),
    };
    assert_eq!(view(&mut a), view(&mut b), "nothing the brain side reads tells a drill from a cut");
    assert_eq!(a.brain_renewal()["cuts"], b.brain_renewal()["cuts"]);
    // A wrong salt: refused as an error (the signature verified).
    let lift = |n: u64, s: &[u8]| {
        cc.lift_by(&cc.lift, &uid(4, n), &uid(2, 1), DEV, 0, "command-center", T0, json!({"drill": b64(s)}))
    };
    let e = a.brain_lift(&lift(1, &[8u8; 32]), false).unwrap_err();
    assert_eq!((e.0, e.3), (403, false));
    assert_eq!(b.brain_lift(&lift(2, &salt), false).unwrap_err().0, 403, "a real cut has no salt");
    // The salt: no owner, held the hour like a real cut's Lift, and refunded.
    assert_eq!(a.brain_cut_set().caps(), [1, 1, 1]);
    let epochs = a.brain_store_epochs();
    assert_eq!(a.brain_lift(&lift(3, &salt), false), Ok("held"));
    assert_eq!(a.brain_lift_cooling(), Some(3600));
    assert_eq!(ids(&a), vec![uid(2, 1)], "still cut for the hour");
    assert_eq!(a.brain_cut_set().caps(), [0, 0, 0], "taken off the device ring");
    assert!(
        a.brain_cut_set().wide_history.is_empty(),
        "and off the count of rule 10.5: the Command Center may cut again"
    );
    assert_eq!(a.brain_cut_set().drills, vec![0]);
    a.brain_clock_add(HOUR);
    assert!(ids(&a).is_empty(), "lifted when the hour ends");
    assert_eq!(a.brain_store_epochs(), epochs, "a marked drill is a cut already counted in the cut epoch");
    // A second drill the same day: refunded too (the first 2 in 30 days).
    let drill_n = |a: &mut Core, n: u64, s: [u8; 32]| {
        let d = cc.cut_by(&cc.cut, &uid(2, n), "brain-off", DEV, T0, json!({"mark": b64(&switch::drill_mark(&s))}));
        a.brain_signal(&d, T0).unwrap();
        let l = cc.lift_by(&cc.lift, &uid(4, n), &uid(2, n), DEV, 0, "command-center", T0, json!({"drill": b64(&s)}));
        assert_eq!(a.brain_lift(&l, false), Ok("held"));
        a.brain_clock_add(HOUR);
    };
    drill_n(&mut a, 2, [6u8; 32]);
    assert_eq!(a.brain_cut_set().caps(), [0, 0, 0], "the second drill in 30 days is refunded from the ring");
    // Drill, drill, real: the real Command Center cut applies (rule 10.5).
    let real = cc.cut_by(&cc.cut, &uid(2, 3), "brain-off", DEV, T0, json!({"mark": b64(&[5u8; 32])}));
    assert!(matches!(a.brain_signal_applied(&real, T0), Ok(Applied::Cut(_))), "the real cut after two drills applies");
    assert_eq!(a.brain_cut_set().caps(), [1, 1, 1]);
    // A third drill in 30 days: refunded from rule 10.5, but kept in the ring.
    let mut t = core_with(&cc, false, json!({}));
    for n in 10..13 {
        drill_n(&mut t, n, [n as u8; 32]);
    }
    assert_eq!(t.brain_cut_set().caps(), [1, 1, 1], "no 30 days hold more than 2 drills off the ring");
    assert!(t.brain_cut_set().wide_history.is_empty(), "every drill leaves the count of rule 10.5");
    assert_eq!(t.brain_cut_set().drill_counts(), (3, 3));
    // drill: true from a Command Center that has sent policy: refused.
    let mut p = core_with(&cc, false, json!({}));
    let r = p.brain_renewal();
    let w = cc.lease(
        &r,
        &uid(1, 1),
        T0,
        120,
        &["explain"],
        json!({"policy": {"id": uid(6, 1), "approvedAt": rfc(T0 - DAY), "expiresAt": rfc(T0 + DAY)}}),
    );
    p.brain_lease(&w, T0).unwrap();
    let flagged = cc.cut_by(&cc.cut, &uid(2, 3), "brain-off", DEV, T0, json!({"drill": true}));
    assert_eq!(p.brain_signal(&flagged, T0).unwrap_err().0, 403);
    // Before any policy, drill: true is the earlier drill: not kept.
    let mut q = core_with(&cc, false, json!({}));
    assert_eq!(q.brain_signal_applied(&flagged, T0), Ok(Applied::Drill));
    assert!(ids(&q).is_empty());
}

/// A drill of this device sent at `at` and ended by its salt at `salt_at`
/// (monotonic ms from the start), its salt Lift logged under a root.
fn drill_salted(c: &mut Core, cc: &mut Cc, n: u64, at: u64, salt_at: u64) {
    let s = [n as u8; 32];
    let mut d =
        cc.cut_by(&cc.cut, &uid(2, n), "brain-off", DEV, T0 + at, json!({"mark": b64(&switch::drill_mark(&s))}));
    let k = cc.cut.clone();
    d["certificate"] = cc.certificate(&k, &["cut"], &[DEV], T0 + at - HOUR, T0 + at + HOUR);
    c.brain_clock(at);
    let r = c.brain_signal_applied(&d, T0 + at);
    assert!(matches!(r, Ok(Applied::Cut(_))), "drill {n}: {r:?}");
    c.brain_clock(salt_at);
    let mut l =
        cc.lift_by(&cc.lift, &uid(4, n), &uid(2, n), DEV, 0, "command-center", T0 + salt_at, json!({"drill": b64(&s)}));
    let k = cc.lift.clone();
    l["certificate"] = cc.certificate(&k, &["lift"], &["all"], T0 + salt_at - HOUR, T0 + salt_at + HOUR);
    let l = cc.log_lift(l, T0 + salt_at);
    assert_eq!(c.brain_lift(&l, false), Ok("held"), "drill {n}'s salt Lift");
}

/// Rule 9.7: a drill is dated by when the system applied its cut, not by
/// its salt Lift. A drill salted 12 hours into its day, then 30 days after
/// the drill two more (on schedule: 2 in those 30 days): all three leave the
/// device ring, so with 3 cuts from others that day the Command Center's
/// real cut still applies, the day's 4th. The status counts the drills by
/// the same dates.
/// Rules: API-7.4.9.7, API-7.4.11.1 (P6-DRILL-TIME)
#[test]
fn a_drill_is_dated_by_its_cut_so_drills_on_schedule_never_cost_a_real_cut() {
    let mut cc = Cc::default();
    let mut c = core_with(&cc, true, json!({}));
    drill_salted(&mut c, &mut cc, 1, 0, 12 * HOUR);
    assert_eq!(c.brain_cut_set().drills, vec![12 * HOUR], "dated by its cut: 12 hours old when its salt Lift is held");
    assert_eq!(c.brain_cut_set().caps(), [0, 0, 0]);
    // 30 days after the first drill: its date leaves the window, though its salt Lift is 29.5 days old.
    let d30 = 30 * DAY;
    drill_salted(&mut c, &mut cc, 2, d30, d30);
    assert_eq!(c.brain_cut_set().drill_counts(), (1, 1), "the first drill is 30 days old");
    drill_salted(&mut c, &mut cc, 3, d30 + HOUR, d30 + HOUR);
    assert_eq!(c.brain_cut_set().caps(), [0, 0, 0], "both drills of these 30 days leave the ring");
    assert_eq!(c.brain_cut_set().drill_counts(), (2, 2));
    // Three cuts from others the same day, then the Command Center's real cut: the day's 4th.
    let now = d30 + 2 * HOUR;
    c.brain_clock(now);
    for i in 0..3u64 {
        let w = certified_cut_seen(&mut cc, &key(80 + i as u8), &uid(2, 10 + i), T0 + now, T0 + now);
        assert!(matches!(c.brain_signal_applied(&w, T0 + now), Ok(Applied::Cut(_))), "cut {i}");
    }
    assert_eq!(c.brain_cut_set().caps()[0], 3);
    let mut real = cc.cut_by(&cc.cut, &uid(2, 20), "brain-off", DEV, T0 + now, json!({"mark": b64(&[5u8; 32])}));
    let k = cc.cut.clone();
    real["certificate"] = cc.certificate(&k, &["cut"], &[DEV], T0 + now - HOUR, T0 + now + HOUR);
    assert!(matches!(c.brain_signal_applied(&real, T0 + now), Ok(Applied::Cut(_))), "the real cut applies");
    assert_eq!(c.brain_cut_set().caps()[0], 4);
    // A restart keeps the drills' dates.
    let saved = c.snapshot();
    let mut again = core_with(&cc, true, json!({}));
    again.restore(&saved).unwrap();
    assert_eq!(again.brain_cut_set().drills, c.brain_cut_set().drills);
}

/// Rule 9.7: the refunds are counted by the drills' own dates too: no 30
/// days, by drill date, ever hold more than 2 drills off the device ring.
/// Drills applied at day 0 and day 20 leave the ring; a third applied 6
/// hours before day 30 and salted 12 hours later, when the first drill is
/// over 30 days old, still shares 30 days with both, so it stays in the ring
/// (counting at its salt Lift would have taken it off). A restart keeps the
/// refunds' dates.
/// Rules: API-7.4.9.7, API-7.4.11.1 (P6-DRILL-TIME)
#[test]
fn no_30_days_by_drill_date_hold_more_than_2_drills_off_the_ring() {
    let mut cc = Cc::default();
    let mut c = core_with(&cc, true, json!({}));
    let min = 60_000;
    drill_salted(&mut c, &mut cc, 1, 0, min);
    drill_salted(&mut c, &mut cc, 2, 20 * DAY, 20 * DAY + min);
    assert_eq!(c.brain_cut_set().caps(), [0, 0, 0], "the first 2 leave the ring");
    let at3 = 30 * DAY - 6 * HOUR;
    drill_salted(&mut c, &mut cc, 3, at3, at3 + 12 * HOUR);
    let set = c.brain_cut_set();
    assert_eq!(set.caps(), [1, 1, 1], "the third, sharing 30 days with both by drill date, stays in the ring");
    assert_eq!(set.drills, vec![10 * DAY + 6 * HOUR, 12 * HOUR], "the first drill is over 30 days old");
    let mut refunds = set.drill_refunds.clone();
    refunds.sort_unstable();
    assert_eq!(refunds, vec![10 * DAY + 6 * HOUR, 30 * DAY + 6 * HOUR], "both refunds kept by date");
    assert!(set.wide_history.is_empty(), "every drill leaves the count of rule 10.5");
    let saved = c.snapshot();
    let mut again = core_with(&cc, true, json!({}));
    again.restore(&saved).unwrap();
    assert_eq!(again.brain_cut_set().drill_refunds, c.brain_cut_set().drill_refunds);
}

/// Rule 9.7, the refund test alone: a drill leaves the ring only if no 30
/// days holding its date already hold 2 drills that left it, whichever order
/// their salts came in. Ages in ms, older is larger.
/// Rules: API-7.4.9.7
#[test]
fn a_drill_leaves_the_ring_only_if_no_30_days_holding_it_hold_2_refunds() {
    use switch::{drill_refund_ok as ok, DRILL_WINDOW_MS as W};
    assert!(ok(&[], 0) && ok(&[5], 0), "fewer than 2 refunds");
    assert!(!ok(&[0, W - 1], 0), "2 refunds in the 30 days ending at its date");
    assert!(ok(&[0, W], 0), "one of them dated exactly 30 days before: other 30 days");
    assert!(!ok(&[W + 3, 10], 5), "2 refunds in the 30 days ending at its date, one over 30 days old now");
    assert!(ok(&[W + 6, 10], 5), "the older refund 30 days and 1 ms before the drill");
    // A drill dated between two refunds 40 days apart: no 30 days hold all three.
    assert!(ok(&[0, 40 * DAY], 20 * DAY));
    // Dated before one refund and after another, 20 days apart: 30 days hold all three.
    assert!(!ok(&[0, 20 * DAY], 10 * DAY));
    // A later refund and an earlier one within 30 days of the drill but not of each other.
    assert!(ok(&[0, 50 * DAY], 25 * DAY));
    assert!(!ok(&[2 * DAY, 3 * DAY], 0), "2 refunds dated before the drill, within 30 days of it");
    assert!(!ok(&[0, DAY], 5 * DAY), "2 refunds dated after the drill (salted first), within 30 days of it");
}

// ================================================================ a lift is harder than a cut

/// Rule 13.1: a complete Lift is held an hour on the saved monotonic clock
/// (`202` with `coolingSec`); a copy changes nothing; a restart keeps the
/// time waited; a cut made during the hour stays; at most 16 are held.
/// Rules: API-7.4.13.1, API-7.4.15 (P6-LIFT-COOLING, P6-LIFT-TWO-KEYS)
#[test]
fn a_complete_lift_is_held_an_hour_and_survives_a_restart() {
    let cc = Cc::default();
    let mut c = core_with(&cc, false, json!({}));
    for n in 0..18 {
        c.brain_own_cut(&uid(8, n), "self-cut").unwrap();
    }
    let lift = |n: u64| cc.lift(&uid(4, n), &uid(8, n), DEV, T0);
    // One party: never held.
    assert_eq!(c.brain_lift(&lift(0), false), Ok("pending"));
    assert!(c.brain_cut_set().held.is_empty());
    // Two parties: held, 202 coolingSec over HTTP.
    let mut both = lift(0);
    both["ownerSignature"] = json!(sign_as(&cc.owner, "lift", &both["lift"]));
    let r = post(&mut c, "/heart/v1/brain/lift", &both, T0);
    assert_eq!((r.status, r.json()), (202, json!({"coolingSec": 3600})));
    c.brain_clock(30 * MIN);
    assert_eq!(c.brain_lift(&both, false), Ok("held"), "a copy");
    assert_eq!(c.brain_lift_cooling(), Some(1800), "answers the time left, changes nothing");
    // A restart halfway keeps the half hour.
    let saved = c.snapshot();
    let mut c = core_with(&cc, false, json!({}));
    c.restore(&saved).unwrap();
    c.brain_clock(0);
    c.brain_clock(30 * MIN - 1);
    assert!(ids(&c).contains(&uid(8, 0)), "59:59.999");
    c.brain_clock(30 * MIN);
    assert!(!ids(&c).contains(&uid(8, 0)), "an hour of the monotonic clock in all");
    assert_eq!(c.brain_state(), "brainless", "the lease is not restored");
    // Sixteen held, the 17th refused.
    for n in 1..=16 {
        assert_eq!(c.brain_lift(&lift(n), true), Ok("held"), "{n}");
    }
    assert_eq!(c.brain_cut_set().held.len(), 16);
    assert_eq!(c.brain_lift(&lift(17), true).unwrap_err().0, 409, "the 17th");
    let e = c.brain_lift(&cc.lift(&uid(4, 99), &uid(8, 16), DEV, T0), true);
    assert!(matches!(e, Ok("held")), "a cut with a held Lift answers the time left: {e:?}");
    // A cut during the hour stays.
    c.brain_signal(&cc.cut_by(&cc.owner, &uid(7, 1), "brain-off", DEV, T0, json!({})), T0).unwrap();
    c.brain_clock(30 * MIN + HOUR);
    assert_eq!(ids(&c), vec![uid(8, 17), uid(7, 1)], "the held Lifts acted; the new cut stays");
}

/// Rule 13.1: the exempt rows lift at once: the owner's own cut, the
/// system's offline-ended and moving cuts. A confirmation during the hour
/// voids a held Lift.
/// Rules: API-7.4.13.1
#[test]
fn exempt_rows_lift_at_once_and_a_confirmation_voids_a_held_lift() {
    let mut cc = Cc::default();
    let mut c = core_with(&cc, false, json!({}));
    c.brain_signal(&cc.cut_by(&cc.owner, &uid(7, 1), "brain-off", DEV, T0, json!({})), T0).unwrap();
    assert_eq!(
        c.brain_lift(&cc.lift_by(&cc.owner, &uid(4, 1), &uid(7, 1), DEV, 0, "owner", T0, json!({})), false),
        Ok("lifted")
    );
    for (n, why) in [(2u64, "offline-ended"), (3, "moving")] {
        c.brain_own_cut(&uid(8, n), why).unwrap();
        assert_eq!(c.brain_lift(&cc.lift(&uid(4, n), &uid(8, n), DEV, T0), false), Ok("lifted"), "{why}");
    }
    // Under a root: an authority's device cut, its retraction and the owner, then a confirmation.
    let mut r = core_with(&cc, true, json!({}));
    let all = cc.log.all();
    let w = cc.log_cut(cc.cut_by(&cc.authority, &uid(2, 1), "brain-off", DEV, T0, json!({})), T0, &all);
    r.brain_signal(&w, T0).unwrap();
    let own = cc.lift_by(&cc.authority, &uid(4, 9), &uid(2, 1), DEV, 0, "cut-authority", T0, json!({}));
    assert_eq!(r.brain_lift(&own, false), Ok("pending"), "one party");
    let own = cc.log_lift(own, T0);
    assert_eq!(r.brain_lift(&own, true), Ok("held"));
    let other = key(41);
    let mut conf = cc.cut_by(&other, &uid(2, 2), "brain-off", DEV, T0, json!({"confirms": uid(2, 1)}));
    conf["certificate"] = cc.certificate(&other, &["cut"], &[DEV], T0 - HOUR, T0 + HOUR);
    let conf = cc.log_cut(conf, T0, &all);
    assert!(matches!(r.brain_signal_applied(&conf, T0), Ok(Applied::Confirmed(_))));
    r.brain_clock(HOUR);
    assert_eq!(ids(&r), vec![uid(2, 1)], "the confirmation voided the held Lift");
    assert!(r.brain_cut_set().held.is_empty());
    // Confirmed: its authority's retraction never lifts it (the root path only).
    let own = cc.lift_by(&cc.authority, &uid(4, 10), &uid(2, 1), DEV, 1, "cut-authority", T0, json!({}));
    assert_eq!(r.brain_lift(&own, true).unwrap_err().0, 403);
}

/// Rules 13.1 and 14 on the judge itself: the root path waits at least an
/// hour for every cut but the root key's own; it is its cooling-off.
/// Rules: API-7.4.13.1, API-7.4.14
#[test]
fn the_root_path_waits_an_hour_for_an_unconfirmed_cut() {
    let mut cc = Cc::default();
    let mut c = core_with(&cc, true, json!({}));
    let all = cc.log.all();
    let w = cc.log_cut(cc.cut_by(&cc.authority, &uid(2, 1), "brain-off", DEV, T0, json!({})), T0, &all);
    c.brain_signal(&w, T0).unwrap();
    let lift = |cc: &mut Cc, n: u64, wait: u64| {
        let all = cc.log.all();
        let r = cc.restore(&uid(5, n), &uid(2, 1), DEV, T0, T0 + wait, T0 + DAY, 0, T0 + wait, &all);
        let mut l = cc.lift_by(&cc.lift, &uid(4, n), &uid(2, 1), DEV, 0, "root", T0 + wait, json!({}));
        l["restore"] = r;
        l
    };
    let short = lift(&mut cc, 1, HOUR - SEC);
    assert_eq!(c.brain_lift(&short, true).unwrap_err().0, 403, "59:59");
    let hour = lift(&mut cc, 2, HOUR);
    assert_eq!(c.brain_lift(&hour, true), Ok("lifted"), "the root path's own wait is its cooling-off");
}

// ================================================================ the lease policy

/// Rule 3.5: under a Command Center that sends one, a lease's `policy` ends
/// at most 30 days after a person approved it, and not before the trusted
/// time (unchecked without one); once a lease with `policy` was taken, a
/// lease without it is refused for good.
/// Rules: API-7.4.3.5 (P6-DEADMAN)
#[test]
fn a_lease_policy_ends_and_once_seen_is_required() {
    let cc = Cc::default();
    let pol = |a: u64, e: u64| json!({"policy": {"id": uid(6, 1), "approvedAt": rfc(a), "expiresAt": rfc(e)}});
    let try_lease = |c: &mut Core, n: u64, now: u64, extra: Value| {
        let r = c.brain_renewal();
        c.brain_lease(&cc.lease(&r, &uid(1, n), now.max(T0), 120, &["explain"], extra), now)
    };
    let mut c = core_with(&cc, false, json!({}));
    assert!(try_lease(&mut c, 1, T0, pol(T0 - DAY, T0 - DAY + 30 * DAY + SEC)).is_err(), "30 days and a second");
    assert!(try_lease(&mut c, 2, T0, pol(T0 - 2 * DAY, T0 - DAY)).is_err(), "ended on the trusted time");
    assert!(
        try_lease(&mut c, 3, T0, json!({"policy": {"id": uid(6, 1), "approvedAt": rfc(T0)}}))
            .unwrap_err()
            .contains("policy"),
        "malformed"
    );
    assert!(try_lease(&mut c, 4, T0, json!({})).is_ok(), "no policy, none seen yet");
    assert!(!c.brain_cut_set().policy_seen);
    try_lease(&mut c, 5, T0, pol(T0 - DAY, T0 - DAY + 30 * DAY)).unwrap();
    assert!(c.brain_cut_set().policy_seen);
    assert!(try_lease(&mut c, 6, T0, json!({})).is_err(), "without policy, once one was seen");
    // Kept across a restart.
    let saved = c.snapshot();
    let mut again = core_with(&cc, false, json!({}));
    again.restore(&saved).unwrap();
    assert!(try_lease(&mut again, 7, T0, json!({})).is_err());
    // With no trusted time, an ended policy is not judged by its date.
    let mut unset = core_with(&cc, false, json!({}));
    assert!(try_lease(&mut unset, 8, 0, pol(T0 - 2 * DAY, T0 - DAY)).is_ok());
}

/// Rules 13.1 and 16: a key certified for `wide-cut` may cut one device of
/// its scopes, and takes that cut back with the same certificate, the
/// owner's part and the hour.
/// Rules: API-7.4.13.1, API-7.4.16
#[test]
fn a_wide_cut_key_retracts_its_own_device_cut() {
    let mut cc = Cc::default();
    let mut c = core_with(&cc, true, json!({}));
    let k = key(43);
    let mut w = cc.cut_by(&k, &uid(2, 1), "brain-off", DEV, T0, json!({}));
    w["certificate"] = cc.certificate(&k, &["wide-cut"], &["all"], T0 - HOUR, T0 + HOUR);
    let all = cc.log.all();
    let w = cc.log_cut(w, T0, &all);
    c.brain_signal(&w, T0).unwrap();
    let mut l = cc.lift_by(&k, &uid(4, 1), &uid(2, 1), DEV, 0, "cut-authority", T0, json!({}));
    l["certificate"] = cc.certificate(&k, &["wide-cut"], &["all"], T0 - HOUR, T0 + HOUR);
    assert_eq!(c.brain_lift(&l, false), Ok("pending"), "and the owner's part");
    // Under a root it waits for its log proof (rule 10.6), then is held.
    assert_eq!(c.brain_lift(&l, true).unwrap_err().1, switch::PROOF_STALE);
    let l = cc.log_lift(l, T0);
    assert_eq!(c.brain_lift(&l, true), Ok("held"));
    c.brain_clock_add(HOUR);
    assert!(ids(&c).is_empty());
}

// ================================================================ one key, one job

/// Rule 16: a certificate for `cut` names only device: and owner: scopes; a
/// key accepted for one job is refused for another; a pinned authority may
/// not mix broad and device: or owner: scopes.
/// Rules: API-7.4.16 (P6-KEY-JOBS)
#[test]
fn one_key_one_job() {
    let mut cc = Cc::default();
    let mut c = core_with(&cc, true, json!({}));
    let k = key(41);
    let mut broad = cc.cut_by(&k, &uid(2, 1), "brain-off", DEV, T0, json!({}));
    broad["certificate"] = cc.certificate(&k, &["cut"], &["all"], T0 - HOUR, T0 + HOUR);
    assert!(c.brain_signal(&broad, T0).unwrap_err().2.contains("device: and owner:"));
    c.brain_signal(&certified_cut(&mut cc, &k, &uid(2, 2), T0), T0).unwrap();
    assert_eq!(c.brain_cut_set().key_jobs.get(&public(&k)).map(String::as_str), Some("cut"));
    let mut wide = cc.cut_by(&k, &uid(2, 3), "brain-off", DEV, T0, json!({}));
    wide["certificate"] = cc.certificate(&k, &["wide-cut"], &["all"], T0 - HOUR, T0 + HOUR);
    assert!(c.brain_signal(&wide, T0).unwrap_err().2.contains("one key, one job"));
    // A pinned authority that mixes broad and device scopes.
    let mixed = json!({"cutAuthorities": [{"id": "mixed", "key": public(&key(42)), "by": "cut-authority", "scopes": ["all", DEV]}]});
    let mut m = core_with(&cc, false, mixed);
    assert_eq!(
        m.brain_signal(&cc.cut_by(&key(42), &uid(2, 4), "brain-off", DEV, T0, json!({})), T0).unwrap_err().0,
        403
    );
}

/// Rule 16: the one exception to "a certificate for `cut` names only device:
/// and owner: scopes" is the Command Center's pinned cut key, certified for
/// `cut` with scope `all`: under a root it cuts one system with that
/// certificate, and its broad cut is still refused (rule 10.1).
/// Rules: API-7.4.16 (P6-KEY-JOBS), API-7.4.10
#[test]
fn command_center_cut_key_certified_for_all() {
    let mut cc = Cc::default();
    let mut c = core_with(&cc, true, json!({}));
    let k = cc.cut.clone();
    let mut one = cc.cut(&uid(2, 11), T0);
    one["certificate"] = cc.certificate(&k, &["cut"], &["all"], T0 - HOUR, T0 + HOUR);
    c.brain_signal(&one, T0).unwrap();
    assert_eq!(ids(&c), vec![uid(2, 11)]);
    let mut broad = cc.cut_by(&k, &uid(2, 12), "brain-off", "all", T0, json!({}));
    broad["certificate"] = cc.certificate(&k, &["cut"], &["all"], T0 - HOUR, T0 + HOUR);
    assert_eq!(c.brain_signal(&broad, T0).unwrap_err().0, 403);
}

// ================================================================ the Warden

fn wcfg() -> WardenConfig {
    let mut c = WardenConfig::new([5; 32], "KS-2", 300 * SEC);
    let card = json!({"system": {"id": SYS}, "labels": {"fleet": FLEET}, "profiles": ["greenhouse"], "brain": Cc::default().card_brain(false, &["all"])});
    c.facts = Some(Facts::from_card(&card));
    c
}

fn plain_warden(brain: &Value) -> Warden {
    let mut cfg = wcfg();
    cfg.pins = Some(Pins::from_brain(brain, false));
    cfg.system = SYS.into();
    Warden::new(cfg)
}

fn offer(w: &mut Warden, cc: &Cc, n: u64, models: Value, extra: Value) -> Result<(), String> {
    let nonce = w.status(SYS, T0)["status"]["nonce"].as_str().unwrap().to_string();
    let mut x = json!({"warden": w.key(), "models": models});
    merge(&mut x, extra);
    let l = cc.lease_raw(&cc.lease, &nonce, w.cut_set().epoch, &uid(1, n), T0, 120, &["explain"], x);
    w.offer_lease(&l)
}

/// Warden 6.2 rule 8: the Warden keeps the ring and decides, on its own
/// counter; its signed status shows `caps` and `held`.
/// Rules: W-6.2.8, W-11.1, API-7.4.20
#[test]
fn the_warden_keeps_the_device_cap_and_reports_it() {
    let cc = Cc::default();
    let mut brain = cc.card_brain(false, &["all"]);
    let keys: Vec<SigningKey> = (0..5).map(|i| key(60 + i)).collect();
    for (i, k) in keys.iter().enumerate() {
        brain["cutAuthorities"]
            .as_array_mut()
            .unwrap()
            .push(json!({"id": format!("a{i}"), "key": public(k), "by": "cut-authority", "scopes": [DEV]}));
    }
    let mut w = plain_warden(&brain);
    for (i, k) in keys.iter().enumerate() {
        w.offer_cut(&cc.cut_by(k, &uid(2, i as u64), "brain-off", DEV, T0, json!({})));
    }
    assert_eq!(w.cut_set().cuts.len(), 4, "the 5th from a 5th key is refused");
    let s = w.status(SYS, T0)["status"].clone();
    assert_eq!((s["caps"].clone(), s["held"].clone()), (json!({"day": 4, "month": 4, "year": 4}), json!(0)));
    w.clock(DAY);
    assert_eq!(w.status(SYS, T0)["status"]["caps"]["day"], 0, "a day on its own counter");
    w.offer_cut(&cc.cut_by(&keys[4], &uid(2, 4), "brain-off", DEV, T0, json!({})));
    assert!(w.cut_set().cuts.iter().any(|c| c.id == uid(2, 4)));
}

/// Warden 6.2 rule 9: under a root, the Warden obeys a broad cut only at its
/// step; a staged one changes nothing in its store.
/// Rules: W-6.2.9, API-7.4.9.8
#[test]
fn the_warden_obeys_a_broad_cut_only_at_its_step() {
    let cc = Cc::default();
    let mut cfg = wcfg();
    cfg.pins = Some(Pins::from_brain(&cc.card_brain(true, &["all"]), false));
    cfg.system = SYS.into();
    let mut w = Warden::new(cfg);
    let far = id_in(&cc.authority, 100..10_000, 1);
    let generation = w.generation();
    w.offer_cut(&cc.cut_by(&cc.authority, &far, "brain-off", "all", T0, json!({})));
    assert!(w.cut_set().cuts.is_empty());
    assert_eq!(w.generation(), generation, "nothing recorded");
    let near = id_in(&cc.authority, 0..100, 1);
    w.offer_cut(&cc.cut_by(&cc.authority, &near, "brain-off", "all", T0, json!({})));
    assert_eq!(w.cut_set().cuts.len(), 1, "step 1 reaches bucket below 100");
}

/// Warden 6.3 rule 5: the Warden holds a complete Lift an hour on its own
/// counter, in its sealed store; a restart keeps the time waited.
/// Rules: W-6.3.5, API-7.4.13.1
#[test]
fn the_warden_holds_a_lift_an_hour_on_its_own_counter() {
    let cc = Cc::default();
    let mut w = plain_warden(&cc.card_brain(false, &["all"]));
    w.offer_cut(&cc.cut(&uid(2, 1), T0));
    w.presence_pressed();
    w.offer_lift(&cc.lift(&uid(4, 1), &uid(2, 1), DEV, T0), None).unwrap();
    assert_eq!(w.status(SYS, T0)["status"]["held"], 1);
    w.clock(40 * MIN);
    let (store, generation) = (w.store(), w.generation());
    let mut again = plain_warden(&cc.card_brain(false, &["all"]));
    again.load(&store, generation).unwrap();
    again.clock(20 * MIN - 1);
    assert_eq!(again.cut_set().cuts.len(), 1, "59:59.999");
    again.clock(20 * MIN);
    assert!(again.cut_set().cuts.is_empty(), "an hour of its counter, across the restart");
}

/// Warden 5 rule 11: the Warden checks the lease policy itself: at most 30
/// days, and once seen, required.
/// Rules: W-5.11, API-7.4.3.5
#[test]
fn the_warden_checks_the_lease_policy() {
    let cc = Cc::default();
    let mut w = plain_warden(&cc.card_brain(false, &["all"]));
    let models = json!([model()]);
    let pol = |a: u64, e: u64| json!({"policy": {"id": uid(6, 1), "approvedAt": rfc(a), "expiresAt": rfc(e)}});
    assert!(offer(&mut w, &cc, 1, models.clone(), pol(T0, T0 + 30 * DAY + SEC)).is_err());
    offer(&mut w, &cc, 2, models.clone(), pol(T0, T0 + 30 * DAY)).unwrap();
    assert!(offer(&mut w, &cc, 3, models, json!({})).is_err(), "a lease without policy after one with it");
}

/// Rule 24 and Warden 8 rule 4: the brain's own store is bound to the cut
/// epoch and the models: the key the Warden releases under a lease changes
/// at every cut and with the model, is withheld at a lapse, and comes back
/// under a new lease of the same epoch. The signed status names the epoch
/// of the released key.
/// Rules: API-7.4.24, W-8.4, W-11.1 (P6-SCRATCH)
#[test]
fn nothing_the_brain_wrote_survives_a_cut() {
    // Known answers of the derivation (the README's).
    let secret = [1u8; 32];
    let (m1, m2) = ([2u8; 32], [3u8; 32]);
    let k = warden::scratch_key(&secret, 1, 0, &[m1, m2]);
    assert_eq!(k, warden::scratch_key(&secret, 1, 0, &[m2, m1, m2]), "sorted, without repeats");
    assert_ne!(k, warden::scratch_key(&secret, 2, 0, &[m1, m2]), "a new epoch");
    assert_ne!(k, warden::scratch_key(&secret, 1, 0, &[m1]), "another model set");
    let mut msg = b"HEART-v1/scratch\0".to_vec();
    msg.extend_from_slice(&1u64.to_be_bytes());
    msg.extend_from_slice(&m1);
    msg.extend_from_slice(&m2);
    assert_eq!(k, hmac_sha256(&secret, &msg));
    // On a Warden.
    let cc = Cc::default();
    let mut w = plain_warden(&cc.card_brain(false, &["all"]));
    assert!(w.scratch_key().is_none(), "no lease: no key");
    let a = json!([{"id": model()["id"], "version": "2026-10-01"}]);
    offer(&mut w, &cc, 1, a.clone(), json!({})).unwrap();
    let k0 = w.scratch_key().unwrap();
    assert_eq!(w.status(SYS, T0)["status"]["scratch"], 0);
    // A lapse withholds it; a new lease under the same epoch releases the same key.
    w.clock(10 * MIN);
    assert!(w.scratch_key().is_none(), "quarantined at the lapse");
    assert!(w.status(SYS, T0)["status"].get("scratch").is_none());
    offer(&mut w, &cc, 2, a.clone(), json!({})).unwrap();
    assert_eq!(w.scratch_key(), Some(k0));
    // Another model: another key.
    offer(&mut w, &cc, 3, json!([{"id": model()["id"], "version": "2026-11-01"}]), json!({})).unwrap();
    assert_ne!(w.scratch_key(), Some(k0));
    // A cut, then its Lift and a new lease: the epoch rose, the old key is gone.
    w.offer_cut(&cc.cut(&uid(2, 1), T0));
    assert!(w.scratch_key().is_none());
    w.presence_pressed();
    w.offer_lift(&cc.lift(&uid(4, 1), &uid(2, 1), DEV, T0), None).unwrap();
    w.clock(10 * MIN + HOUR);
    offer(&mut w, &cc, 4, a, json!({})).unwrap();
    assert_eq!(w.status(SYS, T0)["status"]["scratch"], 1);
    assert!(w.scratch_key().is_some_and(|k| k != k0), "erased by the cut: a key the old one cannot be derived from");
}

/// Rule 24 (R28): a deliberate stop of leasing erases the store too. A lease
/// with `fresh: true`, or a lapse longer than an hour, raises the scratch
/// epoch, so the Warden derives a key the old one cannot be derived from,
/// with no cut recorded; a lapse of up to an hour keeps the store; the
/// scratch epoch adds 8 bytes to the derivation only above 0.
/// Rules: API-7.4.24, W-8.4 (P6-LAPSE-ERASE)
#[test]
fn a_chosen_or_long_lapse_erases_the_store() {
    let secret = [1u8; 32];
    let m = [2u8; 32];
    let k = warden::scratch_key(&secret, 1, 1, &[m]);
    let mut msg = b"HEART-v1/scratch\0".to_vec();
    msg.extend_from_slice(&1u64.to_be_bytes());
    msg.extend_from_slice(&1u64.to_be_bytes());
    msg.extend_from_slice(&m);
    assert_eq!(k, hmac_sha256(&secret, &msg));
    assert_ne!(k, warden::scratch_key(&secret, 1, 0, &[m]));
    let cc = Cc::default();
    let mut w = plain_warden(&cc.card_brain(false, &["all"]));
    let a = json!([{"id": model()["id"], "version": "2026-10-01"}]);
    offer(&mut w, &cc, 1, a.clone(), json!({})).unwrap();
    let k0 = w.scratch_key().unwrap();
    // A lapse of 59 minutes after the lease's 2 minutes: kept.
    w.clock(2 * MIN + 59 * MIN);
    offer(&mut w, &cc, 2, a.clone(), json!({})).unwrap();
    assert_eq!(w.scratch_key(), Some(k0), "a short lapse costs the AI nothing");
    // A lapse of 61 minutes: erased, and the status says so; no cut.
    w.clock(2 * MIN + 59 * MIN + 2 * MIN + 61 * MIN);
    offer(&mut w, &cc, 3, a.clone(), json!({})).unwrap();
    let k1 = w.scratch_key().unwrap();
    assert_ne!(k1, k0, "a lapse over an hour erases the store");
    let st = w.status(SYS, T0)["status"].clone();
    assert_eq!((st["scratchEpoch"].clone(), st["cutEpoch"].clone()), (json!(1), json!(0)), "{st}");
    // A lease with fresh: the Command Center chose the lapse: erased at once.
    offer(&mut w, &cc, 4, a.clone(), json!({"fresh": true})).unwrap();
    assert!(w.scratch_key().is_some_and(|k| k != k1 && k != k0));
    assert_eq!(w.status(SYS, T0)["status"]["scratchEpoch"], 2);
    // The Core keeps the same epochs, and refuses fresh: false (malformed).
    let mut c = core_with(&cc, false, json!({}));
    let r = c.brain_renewal();
    let l = cc.lease(&r, &uid(1, 9), T0, 60, &["explain"], json!({"fresh": true}));
    c.brain_lease(&l, T0).unwrap();
    assert_eq!(c.brain_store_epochs(), (0, 1));
    let r = c.brain_renewal();
    assert!(c.brain_lease(&cc.lease(&r, &uid(1, 10), T0, 60, &["explain"], json!({"fresh": false})), T0).is_err());
    c.brain_clock(MIN + HOUR + 1);
    assert_eq!(c.brain_store_epochs(), (0, 2), "the lapse passed an hour on the Core's monotonic clock");
}

/// Rule 15: a system takes at most 10 switch messages a minute from one
/// source that is not its Command Center's channel; the 11th is 429 with
/// Retry-After, judged not at all, and another source is never held back by
/// it. The owner's and operators' authenticated clients are not counted.
/// Rules: API-7.4.15, CC-4.9.3
#[test]
fn ten_switch_messages_a_minute_from_one_source() {
    let cc = Cc::default();
    let mut c = core_with(&cc, false, json!({}));
    let cut = |n: u64| cc.cut_by(&cc.owner, &uid(7, n), "brain-off", DEV, T0, json!({}));
    let relay = common::caller(Some("relay-7"), heart_core::Kind::Human, heart_core::Level::Public, &[]);
    let send = |c: &mut Core, w: &Value, now: u64| match c
        .api(Request::json("POST", "/heart/v1/brain/signal", w, relay.clone()), now)
    {
        Step::Done(r) => r,
        Step::Effect { .. } => panic!(),
    };
    for n in 0..10 {
        assert_eq!(send(&mut c, &cut(n), T0).status, 200, "{n}");
    }
    let r = send(&mut c, &cut(10), T0);
    assert_eq!(r.status, 429);
    assert!(r.headers.iter().any(|(k, _)| k == "Retry-After"));
    assert!(!ids(&c).contains(&uid(7, 10)), "not judged");
    // Another source is not held back.
    let other =
        common::caller(Some("someone-else"), heart_core::Kind::Human, heart_core::Level::Private, &["heart:control"]);
    let Step::Done(r) = c.api(Request::json("POST", "/heart/v1/brain/signal", &cut(11), other), T0) else { panic!() };
    assert_eq!(r.status, 200);
    // An operator's client is the Command Center's channel: not counted.
    assert_eq!(post(&mut c, "/heart/v1/brain/signal", &cut(13), T0).status, 200);
    // A minute on the monotonic clock, the first source again.
    c.brain_clock(MIN);
    assert_eq!(send(&mut c, &cut(12), T0 + MIN).status, 200);
}

fn hmac_sha256(key: &[u8; 32], msg: &[u8]) -> [u8; 32] {
    let mut k = [0u8; 64];
    k[..32].copy_from_slice(key);
    let ipad: Vec<u8> = k.iter().map(|b| b ^ 0x36).collect();
    let opad: Vec<u8> = k.iter().map(|b| b ^ 0x5c).collect();
    let inner = Sha256::digest([ipad.as_slice(), msg].concat());
    Sha256::digest([opad.as_slice(), inner.as_slice()].concat()).into()
}

/// Rule 9.7 at the Warden: a drill is measured as any Command Center cut,
/// its salt Lift is held the hour of every Lift on the Warden's counter,
/// and its result is in the signed status only once that Lift acts. The
/// status counts it in `drills` the moment it is held, a real cut's Lift
/// never.
/// Rules: W-13.1, API-7.4.9.7, API-7.4.13.1
#[test]
fn the_warden_shows_a_drill_only_after_its_salt() {
    let cc = Cc::default();
    let mut w = plain_warden(&cc.card_brain(false, &["all"]));
    offer(&mut w, &cc, 1, json!([model()]), json!({})).unwrap();
    let salt = [4u8; 32];
    w.offer_cut(&cc.cut_by(
        &cc.cut,
        &uid(2, 1),
        "brain-off",
        DEV,
        T0,
        json!({"mark": b64(&switch::drill_mark(&salt))}),
    ));
    w.mrc_reached();
    assert!(!w.power());
    assert!(w.status(SYS, T0)["status"].get("drill").is_none(), "nothing shows it is a drill");
    w.offer_lift(
        &cc.lift_by(&cc.lift, &uid(4, 1), &uid(2, 1), DEV, 0, "command-center", T0, json!({"drill": b64(&salt)})),
        None,
    )
    .unwrap();
    assert_eq!(w.cut_set().cuts.len(), 1, "held, with no owner, for the hour");
    let s = w.status(SYS, T0)["status"].clone();
    assert!(s.get("drill").is_none(), "nothing shows it is a drill while held");
    assert_eq!(s["drills"], json!({"day": 1, "month": 1}));
    w.clock_add(HOUR);
    assert!(w.cut_set().cuts.is_empty(), "lifted when the hour ends");
    let d = w.status(SYS, T0)["status"]["drill"].clone();
    assert_eq!(d["passed"], true, "{d}");
}

/// The judge directly: `check_lift` answers `Hold`, `hold` uses the Lift's
/// ID, and a held Lift's timer runs only on `elapse`.
/// Rules: API-7.4.13.1
#[test]
fn the_judge_holds_and_the_clock_acts() {
    let cc = Cc::default();
    let pins = Pins::from_brain(&cc.card_brain(false, &["all"]), false);
    let facts = Facts::from_card(&json!({"system": {"id": SYS}, "brain": {"owner": OWNER}}));
    let mut set = CutSet::default();
    set.apply_cut(&pins, &facts, &cc.cut(&uid(2, 1), T0), 0).unwrap();
    let mut l = cc.lift(&uid(4, 1), &uid(2, 1), DEV, T0);
    l["ownerSignature"] = json!(sign_as(&cc.owner, "lift", &l["lift"]));
    assert_eq!(set.check_lift(&pins, &facts, &l, false, 0), Ok(LiftCheck::Hold(uid(2, 1), switch::COOLING_MS)));
    assert_eq!(set.hold(&uid(2, 1), &l, switch::COOLING_MS), 3600);
    assert_eq!(set.check_lift(&pins, &facts, &l, false, 0), Ok(LiftCheck::Cooling(3600)));
    assert_eq!(set.used, vec![uid(4, 1)], "its ID is used once it is held");
    assert_eq!(set.elapse_all(HOUR - 1).1, Vec::<String>::new());
    assert_eq!(set.cooling(&uid(2, 1)), Some(1), "rounded up");
    assert_eq!(set.elapse_all(1).1, vec![uid(2, 1)]);
    assert!(set.cuts.is_empty() && set.held.is_empty());
}

/// Rule 13.2 (R31): the owner's safety cut is placed as easily as any cut,
/// but its Lift needs two parties, held an hour from the second; the owner
/// alone waits, unless the Card states no second owner is enrolled, when
/// the owner alone lifts it after 24 hours. An ordinary owner cut keeps the
/// one-step lift.
/// Rules: API-7.4.13.2 (P6-SAFETY-LIFT)
#[test]
fn a_safety_cut_needs_two_parties_to_lift() {
    let cc = Cc::default();
    let cut = |id: &str, safety: bool| {
        cc.cut_by(&cc.owner, id, "brain-off", DEV, T0, if safety { json!({"safety": true}) } else { json!({}) })
    };
    let lift = |n: u64, cut: &str| cc.lift_by(&cc.owner, &uid(4, n), cut, DEV, 0, "owner", T0, json!({}));
    for (second, alone) in [(None, Err(())), (Some(true), Err(())), (Some(false), Ok(24 * 3600))] {
        let extra = second.map_or(json!({}), |s| json!({"secondOwner": s}));
        let mut c = core_with(&cc, false, extra);
        c.brain_signal(&cut(&uid(7, 1), true), T0).unwrap();
        assert!(c.brain_cut_set().cuts[0].safety);
        match alone {
            Err(()) => {
                assert_eq!(c.brain_lift(&lift(1, &uid(7, 1)), false), Ok("pending"), "{second:?}: one party waits")
            }
            Ok(secs) => {
                assert_eq!(c.brain_lift(&lift(1, &uid(7, 1)), false), Ok("held"), "{second:?}");
                assert_eq!(c.brain_lift_cooling(), Some(secs));
                c.brain_clock(DAY - 1);
                assert_eq!(ids(&c), vec![uid(7, 1)]);
                c.brain_clock(DAY);
                assert!(ids(&c).is_empty(), "the owner alone, after 24 hours");
            }
        }
        // The owner's key and the owner in person are one party, never two.
        let mut c = core_with(&cc, false, extra_for(second));
        c.brain_signal(&cut(&uid(7, 2), true), T0).unwrap();
        let r = c.brain_lift(&lift(2, &uid(7, 2)), true);
        assert_eq!(r, if second == Some(false) { Ok("held") } else { Ok("pending") }, "{second:?}");
        // An ordinary owner cut: one step, at once.
        c.brain_signal(&cut(&uid(7, 3), false), T0).unwrap();
        assert_eq!(c.brain_lift(&lift(3, &uid(7, 3)), false), Ok("lifted"));
    }
}

fn extra_for(second: Option<bool>) -> Value {
    second.map_or(json!({}), |s| json!({"secondOwner": s}))
}
