//! The software Warden (HEART Warden 1.0; API Standard 7.4 rules 20 to 22):
//! the judge with its own pins, cut set and epoch, a sealed store that
//! survives restarts, and a heartbeat output.
mod common;

use common::cc::*;
use heart_core::switch::{Facts, Pins};
use heart_core::warden::{OwnerProof, Warden, WardenConfig};
use heart_core::{Caller, Config, Core, Kind, Level, Request, Step};
use serde_json::{json, Value};

fn wcfg() -> WardenConfig {
    let mut c = WardenConfig::new([5; 32], "KS-2", 300 * SEC);
    // What the system is, from its configuration, as at provisioning.
    let card = json!({"system": {"id": SYS}, "labels": {"fleet": FLEET}, "profiles": ["greenhouse"], "brain": Cc::default().card_brain(false, &["all"])});
    c.facts = Some(Facts::from_card(&card));
    c
}

fn wkey() -> String {
    Warden::new(wcfg()).key().to_string()
}

/// A Core with the brain module, pinned to `cc`, and a software Warden of
/// class KS-2 with a 300 s cap.
fn wcore_with(cc: &Cc, brain_extra: Value) -> Core {
    wcore_cfg(cc, brain_extra, wcfg())
}

fn wcore_cfg(cc: &Cc, brain_extra: Value, warden: WardenConfig) -> Core {
    let mut cfg = Config::example();
    cfg.card["modules"] = json!(["control", "properties", "custom", "core", "brain"]);
    cfg.card["labels"] = json!({"fleet": FLEET});
    cfg.card["profiles"] = json!(["greenhouse"]);
    let mut brain = cc.card_brain(false, &["all"]);
    merge(&mut brain, brain_extra);
    cfg.card["brain"] = brain;
    cfg.model = true;
    cfg.autonomy_level = 4;
    cfg.warden = Some(warden);
    Core::new(cfg, [3; 32], T0).unwrap()
}

fn wcore(cc: &Cc) -> Core {
    wcore_with(cc, json!({}))
}

/// A lease answering a fresh renewal (the Warden's nonce and epoch), naming this Warden.
fn wlease(c: &mut Core, cc: &Cc, n: u64, issued: u64, sec: u64) -> Value {
    let r = c.brain_renewal();
    assert!(matches!(r["class"].as_str(), Some("KS-1" | "KS-2" | "KS-3")), "the renewal states the Warden's class");
    cc.lease(&r, &uid(1, n), issued, sec, &["explain", "propose"], json!({"warden": wkey()}))
}

fn status(c: &mut Core) -> Value {
    c.warden_status().unwrap()["status"].clone()
}

/// The host restarts: a new Core from the saved state, and the Warden from its store.
fn restart(c: &Core, cc: &Cc) -> Core {
    let (store, generation, snap) = (c.warden_store().unwrap(), c.warden_generation().unwrap(), c.snapshot());
    let mut n = wcore(cc);
    n.restore(&snap).unwrap();
    n.warden_load(&store, generation).unwrap();
    n
}

// Rules: W-5.2, W-5.3
#[test]
fn the_ai_has_power_only_under_a_fresh_lease_naming_this_warden() {
    let cc = Cc::default();
    let mut c = wcore(&cc);
    assert_eq!(c.warden_power(), Some(false), "no power before any lease");
    let r = c.brain_renewal();
    let unnamed = cc.lease(&r, &uid(1, 1), T0, 120, &["explain"], json!({}));
    assert!(c.brain_lease(&unnamed, T0).unwrap_err().contains("Warden"));
    assert_eq!(c.warden_power(), Some(false));
    assert_eq!(c.brain_state(), "brainless");
    let ok = wlease(&mut c, &cc, 2, T0, 120);
    c.brain_lease(&ok, T0).unwrap();
    assert_eq!(c.warden_power(), Some(true));
    assert_eq!(c.brain_state(), "leased");
    // The same nonce again: refused.
    let again = cc.lease_raw(
        &cc.lease,
        ok["lease"]["nonce"].as_str().unwrap(),
        0,
        &uid(1, 3),
        T0 + SEC,
        120,
        &["explain"],
        json!({"warden": wkey()}),
    );
    assert!(c.brain_lease(&again, T0 + SEC).unwrap_err().contains("nonce"));
    // Another Warden's nonce: refused.
    let mut stranger = Warden::new(WardenConfig::new([6; 32], "KS-2", 300 * SEC));
    let theirs = stranger.status(SYS, T0)["status"]["nonce"].as_str().unwrap().to_string();
    let foreign =
        cc.lease_raw(&cc.lease, &theirs, 0, &uid(1, 4), T0 + SEC, 120, &["explain"], json!({"warden": wkey()}));
    assert!(c.brain_lease(&foreign, T0 + SEC).unwrap_err().contains("nonce"));
    // A lease naming another Warden: refused.
    let r = c.brain_renewal();
    let other = cc.lease(&r, &uid(1, 5), T0 + SEC, 120, &["explain"], json!({"warden": public(&key(99))}));
    assert!(c.brain_lease(&other, T0 + SEC).unwrap_err().contains("Warden"));
}

/// A lease longer than the Warden's cap is counted for the
/// cap, never refused for it.
/// Rules: W-9.5.5
#[test]
fn a_lease_longer_than_the_cap_is_clamped_to_it() {
    let cc = Cc::default();
    let mut c = wcore(&cc);
    c.warden_clock(0);
    let long = wlease(&mut c, &cc, 1, T0, 600);
    c.brain_lease(&long, T0).unwrap();
    assert_eq!(c.warden_power(), Some(true));
    for s in 1..=300 {
        c.tick(T0);
        c.warden_clock(s * SEC);
    }
    assert_eq!(c.brain_state(), "brainless", "300 s, the cap, not 600 s");
}

// Rules: W-5.3
#[test]
fn a_nonce_older_than_600_seconds_on_the_wardens_counter_is_refused() {
    let cc = Cc::default();
    let mut c = wcore(&cc);
    let old = wlease(&mut c, &cc, 1, T0 + 601 * SEC, 120);
    c.warden_clock(601 * SEC);
    assert!(c.brain_lease(&old, T0 + 601 * SEC).unwrap_err().contains("nonce"));
    let fresh = wlease(&mut c, &cc, 2, T0 + 602 * SEC, 120);
    c.brain_lease(&fresh, T0 + 602 * SEC).unwrap();
}

// Rules: W-5.6, W-6.1.1, W-7.2
#[test]
fn the_lease_ends_on_the_wardens_own_clock_whatever_the_wall_clock_says() {
    let cc = Cc::default();
    let mut c = wcore(&cc);
    c.warden_clock(1_000);
    let l = wlease(&mut c, &cc, 1, T0, 120);
    c.brain_lease(&l, T0).unwrap();
    for s in 1..=121 {
        c.tick(T0);
        c.warden_clock(1_000 + s * SEC);
    }
    assert_eq!(c.brain_state(), "brainless", "the Core follows the Warden's cut");
    assert_eq!(c.warden_power(), Some(true), "a soft cut keeps power for softSec");
    for s in 122..=132 {
        c.tick(T0);
        c.warden_clock(1_000 + s * SEC);
    }
    assert_eq!(c.warden_power(), Some(false));
}

/// The watchdog's cut is one of the Warden's own cuts, kept in its cut
/// set: a fresh lease after the Core froze never restores power; its Lift
/// (the Command Center's lift key) does, with the next lease.
// Rules: W-4.3, W-12.1, W-5.7
#[test]
fn a_frozen_core_is_cut_by_the_watchdog() {
    let cc = Cc::default();
    let mut c = wcore(&cc);
    let l = wlease(&mut c, &cc, 1, T0, 120);
    c.brain_lease(&l, T0).unwrap();
    c.warden_clock(6 * SEC);
    assert_eq!(c.brain_state(), "brainless");
    c.warden_mrc_reached();
    assert_eq!(c.warden_power(), Some(false));
    let id = own_cut_id(&mut c, "self-cut");
    assert_eq!(c.warden_light(), Some("red"), "the Warden's own cut");
    // The Core comes back and a fresh lease arrives: power stays off.
    c.tick(T0 + 7 * SEC);
    let fresh = wlease(&mut c, &cc, 2, T0 + 7 * SEC, 120);
    let _ = c.brain_lease(&fresh, T0 + 7 * SEC);
    assert_eq!(c.warden_power(), Some(false), "no lease clears the watchdog's cut");
    // A self-cut: the lift key and the owner, present, then the hour (rule 13.1).
    assert_eq!(c.brain_lift(&cc.lift(&uid(4, 1), &id, "device:org.example.demo", T0), false), Ok("pending"));
    c.warden_presence_pressed();
    assert_eq!(c.brain_lift(&cc.lift(&uid(4, 1), &id, "device:org.example.demo", T0), true), Ok("held"));
    cool(&mut c);
    let next = wlease(&mut c, &cc, 3, T0 + 8 * SEC, 120);
    c.brain_lease(&next, T0 + 8 * SEC).unwrap();
    assert_eq!(c.warden_power(), Some(true));
}

/// The cut-only receiver's cut is one of the Warden's own cuts: no lease
/// clears it.
// Rules: W-6.2, W-12.1
#[test]
fn the_cut_only_receivers_cut_is_an_own_cut_no_lease_clears() {
    let cc = Cc::default();
    let mut w = Warden::new(hostile_cfg(&cc));
    let nonce = w.status(SYS, T0)["status"]["nonce"].as_str().unwrap().to_string();
    w.offer_lease(&cc.lease_raw(&cc.lease, &nonce, 0, &uid(1, 0), T0, 300, &["explain"], json!({"warden": w.key()})))
        .unwrap();
    w.cut_by("receiver", "hard");
    assert!(!w.power());
    assert!(w.cut_set().cuts.iter().any(|c| c.role == "system" && c.why == "self-cut"));
    let nonce = w.status(SYS, T0)["status"]["nonce"].as_str().unwrap().to_string();
    let _ = w.offer_lease(&cc.lease_raw(
        &cc.lease,
        &nonce,
        w.cut_set().epoch,
        &uid(1, 1),
        T0,
        300,
        &["explain"],
        json!({"warden": w.key()}),
    ));
    assert!(!w.power(), "a lease never clears it");
    assert_eq!(w.light(), "red");
}

/// HEART Warden 1.0, Section 11: the Warden signs only what it observed.
/// It takes from the host only a reason a host may give; a cut the host
/// reports is `lastCut.by: host` with no signed reason, its label beside
/// the signed status as `hostWhy`, and no alarm. Its own cut is signed
/// evidence. The status reports the veto epoch of each confirmed cut.
// Rules: W-11.1, API-7.4.20, API-7.4.10
#[test]
fn the_warden_signs_only_reasons_it_observed() {
    let mut cc = Cc::default();
    for why in ["tamper", "ai-off", "offline-ended"] {
        let mut w = Warden::new(hostile_cfg(&cc));
        w.system_cut(&uid(2, 1), why, "hard");
        assert!(w.cut_set().cuts.is_empty(), "{why}: refused from the host");
        assert!(w.status(SYS, T0)["status"].get("lastCut").is_none());
    }
    for why in ["self-cut", "moving", "state-rollback", "memory-full"] {
        let mut w = Warden::new(hostile_cfg(&cc));
        let id = uid(2, 1);
        w.system_cut(&id, why, "hard");
        assert_eq!(w.cut_set().cuts.iter().find(|c| c.id == id).unwrap().why, why);
        let st = w.status(SYS, T0);
        let last = &st["status"]["lastCut"];
        assert_eq!(last["by"], "host", "{why}: {st}");
        assert!(last.get("why").is_none() && last.get("signal").is_none(), "{why}: {st}");
        assert_eq!(st["hostWhy"], why);
        assert_eq!(w.light(), "amber", "{why}: the host's cut is no alarm");
    }
    let mut w = Warden::new(hostile_cfg(&cc));
    w.trap();
    let st = w.status(SYS, T0);
    assert_eq!(st["status"]["lastCut"]["why"], "self-cut", "{st}");
    assert!(st["status"]["lastCut"]["signal"].is_string());
    assert!(st.get("hostWhy").is_none());
    // A confirmed wide cut's veto epoch, in the signed status.
    let second = key(41);
    let mut b = cc.card_brain(true, &["all"]);
    b["cutAuthorities"]
        .as_array_mut()
        .unwrap()
        .push(json!({"id": "second", "key": public(&second), "by": "cut-authority", "scopes": ["all"]}));
    let mut cfg = hostile_cfg(&cc);
    cfg.pins = Some(Pins::from_brain(&b, false));
    let mut w = Warden::new(cfg);
    let all = cc.log.all();
    let dev = "device:org.example.demo";
    w.offer_cut(&cc.log_cut(cc.cut_by(&cc.authority, &uid(2, 5), "brain-off", dev, T0, json!({})), T0, &all));
    w.offer_cut(&cc.cut_certified(&uid(2, 6), T0));
    assert!(w.status(SYS, T0)["status"].get("vetoEpochs").is_none(), "none confirmed");
    w.offer_cut(&cc.log_cut(
        cc.cut_by(&second, &uid(2, 7), "brain-off", dev, T0, json!({"confirms": uid(2, 5)})),
        T0,
        &all,
    ));
    assert_eq!(w.status(SYS, T0)["status"]["vetoEpochs"], json!([{"cut": uid(2, 5), "epoch": 1}]));
    // Confirming the Command Center's cut: refused, its epoch unchanged.
    let epoch = w.cut_set().epoch;
    w.offer_cut(&cc.log_cut(
        cc.cut_by(&second, &uid(2, 8), "brain-off", dev, T0, json!({"confirms": uid(2, 6)})),
        T0,
        &all,
    ));
    assert_eq!(w.cut_set().epoch, epoch);
}

/// API Standard 7.4 rule 16 at the Warden: a newer witness certificate from
/// a renewal reply counts once its root signed it and it is in the log;
/// so a head after the old certificates end still counts.
// Rules: API-7.4.16, W-5.6
#[test]
fn the_warden_takes_newer_witness_certificates_signed_by_its_root_and_logged() {
    let mut cc = Cc::default();
    let witnesses = cc.log.witnesses.clone();
    let newer: Vec<Value> =
        witnesses.iter().map(|w| cc.certificate(w, &["witness"], &["all"], T0 + 100 * DAY, T0 + 465 * DAY)).collect();
    let mut forged = newer.clone();
    for f in &mut forged {
        f["signature"] = json!(sign_as(&key(99), "certificate", &f["certificate"]));
    }
    let late = T0 + 300 * DAY;
    let all = cc.log.all();
    let cut = cc.log_cut(
        cc.cut_by(&cc.authority, &uid(2, 1), "brain-off", "device:org.example.demo", late, json!({})),
        late,
        &all,
    );
    for (certs, lasting) in [(json!(forged), false), (json!(newer), true)] {
        let mut cfg = hostile_cfg(&cc);
        cfg.pins = Some(Pins::from_brain(&cc.card_brain(true, &["all"]), false));
        let mut w = Warden::new(cfg.clone());
        w.offer_witness_certificates(&certs);
        // Kept in the sealed store.
        let (store, generation) = (w.store(), w.generation());
        let mut w = Warden::new(cfg);
        w.load(&store, generation).unwrap();
        w.offer_cut(&cut);
        let c = w.cut_set().cuts.iter().find(|c| c.id == uid(2, 1)).cloned().unwrap();
        assert_eq!(c.provisional_left_ms.is_none(), lasting, "{c:?}");
        assert!(c.wide);
    }
}

/// API Standard 7.4 rules 9.4 and 10 at the Warden: an owner's drill with a
/// recall's ID never makes the recall a duplicate, and an authority's
/// unlogged `device:` cut is wide, provisional and never `hard`.
// Rules: API-7.4.9, API-7.4.10, API-7.4.11
#[test]
fn the_warden_keeps_ids_per_signer_and_treats_every_authority_cut_as_wide() {
    let cc = Cc::default();
    let dev = "device:org.example.demo";
    let mut cfg = hostile_cfg(&cc);
    cfg.pins = Some(Pins::from_brain(&cc.card_brain(true, &["all"]), false));
    let mut w = Warden::new(cfg);
    let x = uid(2, 1);
    w.offer_cut(&cc.cut_by(&cc.owner, &x, "brain-off", dev, T0, json!({"drill": true})));
    w.offer_cut(&cc.cut_by(&cc.authority, &x, "brain-off", dev, T0, json!({"cut": "hard"})));
    let c = w.cut_set().cuts.iter().find(|c| c.id == x).cloned().expect("not a duplicate of the owner's drill");
    assert!(c.wide && c.provisional_left_ms.is_some(), "{c:?}");
    assert_eq!(c.category, "controlled");
}

fn hostile_cfg(cc: &Cc) -> WardenConfig {
    let mut cfg = wcfg();
    cfg.pins = Some(Pins::from_brain(&cc.card_brain(false, &["all"]), false));
    cfg.system = SYS.into();
    cfg
}

// Rules: W-6.1.4, W-6.3.3, W-6.3.4, W-7.2
#[test]
fn the_ai_off_control_cuts_and_only_a_present_person_resets_it() {
    let cc = Cc::default();
    let mut c = wcore(&cc);
    let l = wlease(&mut c, &cc, 1, T0, 120);
    c.brain_lease(&l, T0).unwrap();
    c.warden_button();
    assert_eq!(c.brain_state(), "brainless");
    assert_eq!(c.warden_power(), Some(true), "controlled: power stays until the minimal risk condition");
    c.warden_mrc_reached();
    assert_eq!(c.warden_power(), Some(false));
    let refused = wlease(&mut c, &cc, 2, T0 + SEC, 120);
    assert!(c.brain_lease(&refused, T0 + SEC).unwrap_err().contains("AI-off"));
    assert!(c.warden_button_reset(None).is_err(), "no presence the Warden verified");
    c.warden_presence_pressed();
    c.warden_button_reset(None).unwrap();
    assert_eq!(c.warden_power(), Some(false), "a reset restores nothing by itself");
    let again = wlease(&mut c, &cc, 3, T0 + 2 * SEC, 120);
    let _ = c.brain_lease(&again, T0 + 2 * SEC);
    assert_eq!(c.warden_power(), Some(false), "the latch is a cut in the cut set (ai-off)");
    // Its Lift: the Command Center's lift key and the owner's presence the Warden checks itself.
    let id = own_cut_id(&mut c, "ai-off");
    let lift = cc.lift(&uid(4, 1), &id, "device:org.example.demo", T0);
    assert_eq!(c.brain_lift(&lift, true), Ok("held"), "the Core took the owner's word");
    assert_eq!(status(&mut c)["held"], 0, "the Warden did not: no presence it checked");
    c.warden_presence_pressed();
    let _ = c.brain_lift(&cc.lift(&uid(4, 2), &id, "device:org.example.demo", T0), true);
    assert_eq!(
        (status(&mut c)["cuts"].clone(), status(&mut c)["held"].clone()),
        (json!(1), json!(1)),
        "held for its hour"
    );
    cool(&mut c);
    assert_eq!(status(&mut c)["cuts"], 0);
    let again = wlease(&mut c, &cc, 4, T0 + 3 * SEC, 120);
    c.brain_lease(&again, T0 + 3 * SEC).unwrap();
    assert_eq!(c.warden_power(), Some(true));
}

/// An hour on the Core's clock and on the Warden's counter: the Lifts held
/// for their cooling-off act (API Standard 7.4 rule 13.1; Warden 6.3 rule 5).
fn cool(c: &mut Core) {
    c.brain_clock_add(HOUR);
    c.warden_clock_add(HOUR);
}

/// A cut ID whose bucket, for a broad cut signed by `k`, is below 100 on
/// every system of `systems`: step 1 reaches them all (rule 9.8).
fn reaching(k: &ed25519_dalek::SigningKey, systems: &[&str], from: u64) -> String {
    let pk = k.verifying_key().to_bytes();
    (from..).map(|n| uid(2, n)).find(|id| systems.iter().all(|s| heart_core::switch::bucket(&pk, id, s) < 100)).unwrap()
}

/// The ID of the Warden's own cut with reason `why` in the Warden's cut set.
fn own_cut_id(c: &mut Core, why: &str) -> String {
    let store = c.warden_store().unwrap();
    store["store"]["cuts"]["cuts"].as_array().unwrap().iter().find(|x| x["why"] == why).unwrap()["id"]
        .as_str()
        .unwrap()
        .to_string()
}

// Rules: W-6.1.7, W-7.2, W-9.5.6, W-10.3, W-10.5
#[test]
fn tamper_cuts_hard_and_erases_the_key_first_and_is_never_forgotten() {
    let cc = Cc::default();
    let mut c = wcore(&cc);
    let l = wlease(&mut c, &cc, 1, T0, 120);
    c.brain_lease(&l, T0).unwrap();
    c.warden_tamper("enclosure");
    assert_eq!(c.warden_power(), Some(false), "hard: no power at once");
    assert_eq!(c.brain_state(), "brainless");
    assert_eq!(status(&mut c)["state"], "tampered");
    let refused = wlease(&mut c, &cc, 2, T0 + SEC, 120);
    assert!(c.brain_lease(&refused, T0 + SEC).unwrap_err().contains("tampered"));
    assert!(c.warden_release(false, None).is_err(), "not before inspection");
    assert!(c.warden_release(true, None).is_err(), "not without the owner present");
    // The tamper cut's Lift: the lift key, the inspection record and the owner's presence.
    let id = own_cut_id(&mut c, "tamper");
    let inspected = cc.lift_by(
        &cc.lift,
        &uid(4, 2),
        &id,
        "device:org.example.demo",
        0,
        "command-center",
        T0,
        json!({"review": REVIEW}),
    );
    let _ = c.brain_lift(&inspected, true);
    assert_eq!(status(&mut c)["state"], "tampered", "no presence the Warden checked");
    c.warden_presence_pressed();
    let _ = c.brain_lift(&cc.lift(&uid(4, 1), &id, "device:org.example.demo", T0), true);
    assert_eq!(status(&mut c)["state"], "tampered", "no inspection record");
    let inspected = cc.lift_by(
        &cc.lift,
        &uid(4, 3),
        &id,
        "device:org.example.demo",
        0,
        "command-center",
        T0,
        json!({"review": REVIEW}),
    );
    let _ = c.brain_lift(&inspected, true);
    assert_eq!(status(&mut c)["state"], "tampered", "held for its hour (rule 13.1)");
    cool(&mut c);
    assert_ne!(status(&mut c)["state"], "tampered");
    let again = wlease(&mut c, &cc, 3, T0 + 2 * SEC, 120);
    c.brain_lease(&again, T0 + 2 * SEC).unwrap();
    assert_eq!(status(&mut c)["tamper"].as_array().unwrap().len(), 1, "the record stays");
}

/// A status is signed by the Warden (type `warden-status`), carries a
/// new nonce each time, and its counter strictly increases.
/// Rules: W-11.1, W-11.2
#[test]
fn a_status_is_signed_with_a_new_nonce_and_a_rising_counter() {
    let cc = Cc::default();
    let mut c = wcore(&cc);
    let a = c.warden_status().unwrap();
    let b = c.warden_status().unwrap();
    assert_ne!(a["status"]["nonce"], b["status"]["nonce"]);
    assert!(b["status"]["counter"].as_u64() > a["status"]["counter"].as_u64());
    let typed = typed_bytes("warden-status", &a["status"]);
    assert!(heart_core::brain::verify(&wkey(), &typed, a["signature"].as_str().unwrap()));
    let untyped = common::jcs(&a["status"]);
    assert!(!heart_core::brain::verify(&wkey(), untyped.as_bytes(), a["signature"].as_str().unwrap()));
}

/// The counter keeps rising across a restart that reloads the store.
/// Rules: W-11.1
#[test]
fn the_status_counter_strictly_increases_across_a_store_reload() {
    let cc = Cc::default();
    let mut c = wcore(&cc);
    c.warden_clock(5 * SEC);
    let mut last = 0;
    for _ in 0..5 {
        last = status(&mut c)["counter"].as_u64().unwrap();
    }
    let mut again = restart(&c, &cc);
    let next = status(&mut again)["counter"].as_u64().unwrap();
    assert!(next > last, "{next} after {last}");
    // Even when the host's monotonic clock starts again from zero.
    again.warden_clock(0);
    assert!(status(&mut again)["counter"].as_u64().unwrap() > next);
}

// Rules: W-13.2, W-13.3
#[test]
fn fire_drills_are_measured_and_a_failed_one_caps_autonomy_at_a2() {
    let cc = Cc::default();
    let mut c = wcore(&cc);
    let l = wlease(&mut c, &cc, 1, T0, 120);
    c.brain_lease(&l, T0).unwrap();
    c.warden_drill();
    c.warden_clock(2 * SEC);
    c.warden_mrc_reached();
    let s = status(&mut c);
    assert_eq!(s["drill"]["passed"], true);
    assert_eq!(s["drill"]["msToPowerOff"], 2000);
    let l = wlease(&mut c, &cc, 2, T0 + 3 * SEC, 120);
    c.brain_lease(&l, T0 + 3 * SEC).unwrap();
    c.warden_clock(3 * SEC);
    c.warden_drill();
    c.warden_clock(48 * SEC);
    assert_eq!(status(&mut c)["drill"]["passed"], false);
    assert_eq!(c.autonomy(), (2, Some("brain-cut")), "capped at A2 until a drill passes");
}

/// The host supplies the Warden no keys and no time: its judging
/// entry points take only the relayed message (and the owner's presence for
/// a lift), and the pins in its store win over a Card the host changed.
/// Rules: W-3.4, W-3.8, W-9.5.9, API-7.4.22
#[test]
fn the_host_cannot_inject_keys_or_time() {
    // No key, pin or clock parameter exists on the judging paths.
    let _: fn(&mut Warden, &Value) -> Result<(), String> = Warden::offer_lease;
    let _: fn(&mut Warden, &Value) = Warden::offer_cut;
    let _: fn(&mut Warden, &Value, Option<&OwnerProof>) -> Result<(), String> = Warden::offer_lift;
    let cc = Cc::default();
    // Provisioning happens once: later pins from the host are ignored.
    let mut cfg = wcfg();
    cfg.pins = Some(Pins::from_brain(&cc.card_brain(false, &["all"]), false));
    cfg.system = SYS.into();
    let mut w = Warden::new(cfg);
    let evil = Cc { lease: key(66), ..Cc::default() };
    w.provision(Pins::from_brain(&evil.card_brain(false, &["all"]), false), SYS);
    let nonce = w.status(SYS, T0)["status"]["nonce"].as_str().unwrap().to_string();
    let forged = evil.lease_raw(&evil.lease, &nonce, 0, &uid(1, 1), T0, 60, &["explain"], json!({"warden": w.key()}));
    assert!(w.offer_lease(&forged).is_err());
    assert!(!w.power());
    let honest = cc.lease_raw(&cc.lease, &nonce, 0, &uid(1, 2), T0, 60, &["explain"], json!({"warden": w.key()}));
    w.offer_lease(&honest).unwrap();
    assert!(w.power());
    // A host that rewrites the Card after provisioning: the store's pins win.
    let c = wcore(&cc);
    let (store, generation) = (c.warden_store().unwrap(), c.warden_generation().unwrap());
    let mut hacked = wcore_with(&cc, json!({"commandCenter": {"url": "https://evil.example", "keys": evil.keys()}}));
    hacked.warden_load(&store, generation).unwrap();
    let l = wlease(&mut hacked, &evil, 3, T0, 60);
    assert!(hacked.brain_lease(&l, T0).is_err(), "the Core believed the Card; the Warden did not");
    assert_eq!(hacked.warden_power(), Some(false));
    assert_eq!(hacked.brain_state(), "brainless");
}

/// The Warden counts a tripwire's hour on its own counter, not
/// on the Core's clock.
/// Rules: W-3.4
#[test]
fn the_wardens_waits_run_on_its_own_counter() {
    let cc = Cc::default();
    let mut c = wcore(&cc);
    c.brain_clock(0);
    let cut = uid(2, 1);
    c.brain_signal(&cc.cut_by(&cc.cut, &cut, "brain-off", "device:org.example.demo", T0, json!({"trip": true})), T0)
        .unwrap();
    c.brain_clock(HOUR);
    let l = |n: u64| {
        cc.lift_by(
            &cc.lift,
            &uid(4, n),
            &cut,
            "device:org.example.demo",
            0,
            "command-center",
            T0,
            json!({"review": REVIEW}),
        )
    };
    // The Core answers from its own verdict; the Warden, judging first on
    // its own counter, keeps its cut: the brain stays off.
    c.warden_presence_pressed();
    assert_eq!(c.brain_lift(&l(1), true), Ok("held"));
    assert_eq!(c.warden_status().unwrap()["status"]["held"], 0, "the Warden's own hour since the cut has not passed");
    assert_eq!(c.warden_power(), Some(false));
    c.warden_clock(HOUR);
    c.warden_presence_pressed();
    let _ = c.brain_lift(&l(2), true);
    assert_eq!(status(&mut c)["held"], 1, "after its own hour the Warden takes the lift, and holds it an hour");
    c.warden_clock(2 * HOUR);
    assert_eq!(status(&mut c)["cuts"], 0);
}

/// After a cut, a fresh, validly signed lease does not power
/// the AI until the cut's own lift; a lease signed before the cut names the
/// old epoch and the Warden refuses it.
/// Rules: W-5.4, W-6.2.3, W-6.3.1
#[test]
fn a_lease_never_clears_the_wardens_cut() {
    let cc = Cc::default();
    let mut c = wcore(&cc);
    let before = wlease(&mut c, &cc, 1, T0, 120);
    let cut = uid(2, 1);
    c.brain_signal(&cc.cut(&cut, T0), T0).unwrap();
    assert!(c.brain_lease(&before, T0).unwrap_err().contains("epoch"));
    let fresh = wlease(&mut c, &cc, 2, T0, 120);
    c.brain_lease(&fresh, T0).unwrap();
    assert_eq!(c.warden_power(), Some(false), "a lease never removes a cut");
    assert_eq!(c.brain_state(), "brainless");
    // The owner's part reaches the Warden only as presence it checks itself.
    c.warden_presence_pressed();
    assert_eq!(c.brain_lift(&cc.lift(&uid(4, 1), &cut, "device:org.example.demo", T0), true), Ok("held"));
    cool(&mut c);
    let l = wlease(&mut c, &cc, 3, T0 + SEC, 120);
    c.brain_lease(&l, T0 + SEC).unwrap();
    assert_eq!(c.warden_power(), Some(true));
}

/// Rule 9.2: the Warden obeys every cut whose scope covers the
/// system (its owner, fleet), and the Core's own cuts reach it first.
/// Rules: W-6.1.2, W-6.2.2, API-7.4.21
#[test]
fn every_cut_reaches_the_warden() {
    let cc = Cc::default();
    for (n, scope) in [(1u64, format!("owner:{OWNER}")), (2, format!("fleet:{FLEET}")), (3, "all".to_string())] {
        let mut c = wcore(&cc);
        let l = wlease(&mut c, &cc, 1, T0, 120);
        c.brain_lease(&l, T0).unwrap();
        // A broad cut reaches this system at step 1 (rule 9.8).
        let id = if heart_core::switch::broad(&scope) { reaching(&cc.cut, &[SYS], n * 1000) } else { uid(2, n) };
        c.brain_signal(&cc.cut_by(&cc.cut, &id, "brain-off", &scope, T0, json!({})), T0).unwrap();
        assert_eq!(status(&mut c)["cuts"], 1, "{scope}");
        c.warden_mrc_reached();
        assert_eq!(c.warden_power(), Some(false), "{scope}");
    }
    // The self-cut.
    let mut c = wcore(&cc);
    let l = wlease(&mut c, &cc, 1, T0, 120);
    c.brain_lease(&l, T0).unwrap();
    c.brain_rollback("rolled-back");
    assert_eq!(status(&mut c)["cuts"], 1);
    assert_eq!(c.brain_state(), "brainless");
    c.warden_mrc_reached();
    assert_eq!(c.warden_power(), Some(false));
}

/// The output is a heartbeat: a new value every beat while power is
/// allowed, none when it is not.
/// Rules: W-4.1, W-4.3, W-4.4
#[test]
fn the_heartbeat_stops_when_cut() {
    let cc = Cc::default();
    let mut c = wcore(&cc);
    assert_eq!(c.warden_beat(), None, "no lease: no beat");
    let l = wlease(&mut c, &cc, 1, T0, 120);
    c.brain_lease(&l, T0).unwrap();
    let a = c.warden_beat().unwrap();
    let b = c.warden_beat().unwrap();
    assert_ne!(a, b, "the value changes on every beat");
    c.brain_signal(
        &cc.cut_by(&cc.cut, &uid(2, 1), "brain-off", "device:org.example.demo", T0, json!({"cut": "hard"})),
        T0,
    )
    .unwrap();
    assert_eq!(c.warden_beat(), None);
    assert_eq!(c.warden_beat(), None);
    // A failed write to the gate is a hard cut too.
    let mut c = wcore(&cc);
    let l = wlease(&mut c, &cc, 1, T0, 120);
    c.brain_lease(&l, T0).unwrap();
    assert!(c.warden_beat().is_some());
    c.warden_output_failed("disk full");
    assert_eq!(c.warden_beat(), None);
    assert_eq!(c.warden_power(), Some(false));
}

/// A Warden cut, the AI-off latch, tamper and a failed drill survive a
/// restart; the Warden remembers a cut the host's own state forgot.
/// Rules: W-6.2.3, W-6.3.1, W-13.3
#[test]
fn the_wardens_store_survives_a_restart() {
    let cc = Cc::default();
    // A cut.
    let mut c = wcore(&cc);
    c.brain_signal(&cc.cut(&uid(2, 1), T0), T0).unwrap();
    let (store, generation) = (c.warden_store().unwrap(), c.warden_generation().unwrap());
    let mut forgot = wcore(&cc); // the host lost the Core's saved state
    forgot.warden_load(&store, generation).unwrap();
    let l = wlease(&mut forgot, &cc, 1, T0, 120);
    let _ = forgot.brain_lease(&l, T0);
    assert_eq!(forgot.warden_power(), Some(false));
    assert_eq!(forgot.brain_state(), "brainless", "the Core follows the Warden");
    // The AI-off latch.
    let mut c = wcore(&cc);
    c.warden_button();
    let mut c = restart(&c, &cc);
    let l = wlease(&mut c, &cc, 1, T0, 120);
    assert!(c.brain_lease(&l, T0).unwrap_err().contains("AI-off"));
    // Tamper.
    let mut c = wcore(&cc);
    c.warden_tamper("enclosure");
    let mut c = restart(&c, &cc);
    assert_eq!(status(&mut c)["state"], "tampered");
    assert_eq!(status(&mut c)["tamper"].as_array().unwrap().len(), 1);
    // A failed drill.
    let mut c = wcore(&cc);
    let l = wlease(&mut c, &cc, 1, T0, 120);
    c.brain_lease(&l, T0).unwrap();
    c.warden_drill();
    c.warden_clock(48 * SEC);
    assert_eq!(status(&mut c)["drill"]["passed"], false);
    let mut c = restart(&c, &cc);
    assert_eq!(get_brain(&mut c)["warden"]["drillFailed"], true);
    assert_eq!(c.autonomy(), (2, Some("brain-cut")));
}

fn get_brain(c: &mut Core) -> Value {
    let me = Caller {
        principal: Some("owner".into()),
        kind: Kind::Human,
        clearance: Level::Private,
        scopes: vec!["heart.read".into()],
        presence: None,
        local: false,
        qualifications: Vec::new(),
    };
    match c.api(Request::get("/heart/v1/brain", me), T0) {
        Step::Done(r) => r.json()["data"].clone(),
        Step::Effect { .. } => panic!(),
    }
}

/// A store with a bad seal, from another Warden, or older than the
/// last one written is tamper.
/// Rules: W-6.2.3, W-10.1
#[test]
fn a_bad_seal_or_an_older_store_is_tamper() {
    let cc = Cc::default();
    let c = wcore(&cc);
    let (store, generation) = (c.warden_store().unwrap(), c.warden_generation().unwrap());
    let mut forged = store.clone();
    forged["store"]["button"] = json!(false);
    forged["store"]["tampered"] = json!(false);
    forged["store"]["cuts"]["cuts"] = json!([]);
    forged["store"]["counter"] = json!(1);
    for (why, bad, min) in [
        ("changed", forged, generation),
        ("no store", Value::Null, generation),
        ("older", store.clone(), generation + 1),
    ] {
        let mut n = wcore(&cc);
        assert!(n.warden_load(&bad, min).is_err(), "{why}");
        assert_eq!(status(&mut n)["state"], "tampered", "{why}");
        let l = wlease(&mut n, &cc, 1, T0, 120);
        assert!(n.brain_lease(&l, T0).is_err(), "{why}");
        assert_eq!(n.warden_power(), Some(false), "{why}");
    }
    // Another Warden's store.
    let mut cfg = Config::example();
    cfg.card["modules"] = json!(["control", "properties", "custom", "core", "brain"]);
    cfg.card["brain"] = cc.card_brain(false, &["all"]);
    cfg.warden = Some(WardenConfig::new([6; 32], "KS-2", 300 * SEC));
    let mut other = Core::new(cfg, [3; 32], T0).unwrap();
    assert!(other.warden_load(&store, generation).is_err());
    assert_eq!(status(&mut other)["state"], "tampered");
}

/// Forgeries (a bad signature under a pinned key) are refused and counted
/// per source in the signed status, never as tamper; misconfiguration
/// (another Warden named) and nonces never issued count only as errors.
/// Rules: W-5.2, W-10.2, W-11.4, Part6-6.2.9
#[test]
fn forgeries_are_counted_per_source_and_misconfiguration_only_as_errors() {
    let cc = Cc::default();
    let mut c = wcore(&cc);
    for n in 0..25u64 {
        let r = c.brain_renewal();
        let unnamed = cc.lease(&r, &uid(1, n + 1), T0 + n * SEC, 60, &["explain"], json!({"warden": public(&key(98))}));
        assert!(c.brain_lease(&unnamed, T0 + n * SEC).is_err());
    }
    let s = status(&mut c);
    assert_ne!(s["state"], "tampered", "{s}");
    assert_eq!(s["errors"], 25);
    for n in 0..25u64 {
        let mut bad = cc.lease_raw(
            &cc.lease,
            &wnonce(&mut c),
            0,
            &uid(1, 100 + n),
            T0 + n * SEC,
            60,
            &["explain"],
            json!({"warden": wkey()}),
        );
        bad["lease"]["uses"] = json!(["serve"]);
        assert!(c.brain_lease(&bad, T0 + n * SEC).is_err());
    }
    let s = status(&mut c);
    assert_ne!(s["state"], "tampered", "forgeries never tamper: {s}");
    assert_eq!(s["forged"], json!({"lease": 25, "cut": 0, "lift": 0, "other": 0}));
    assert!(s["tamper"].as_array().unwrap().is_empty());
    let l = wlease(&mut c, &cc, 300, T0 + 30 * SEC, 60);
    c.brain_lease(&l, T0 + 30 * SEC).unwrap();
    assert_eq!(c.warden_power(), Some(true), "the Warden keeps working");
}

/// The tokenless signal endpoint: anyone may relay a cut, so 25 cuts with
/// a junk signature naming the pinned cut key, sent to
/// `POST /heart/v1/brain/signal`, and junk lifts, are refused and counted per
/// source; the Warden never records tamper and keeps the AI powered.
/// Rules: W-10.1, W-10.2, Part6-6.2.9
#[test]
fn junk_signed_cuts_to_the_signal_endpoint_never_tamper_the_warden() {
    let cc = Cc::default();
    let mut c = wcore(&cc);
    let l = wlease(&mut c, &cc, 1, T0, 300);
    c.brain_lease(&l, T0).unwrap();
    let nobody = Caller {
        principal: None,
        kind: Kind::Human,
        clearance: Level::Public,
        scopes: Vec::new(),
        presence: None,
        local: false,
        qualifications: Vec::new(),
    };
    // At most 10 switch messages a minute from one source (rule 15): the
    // 11th in the minute is 429 and never judged, so never counted.
    let junk = |n: u64| {
        cc.cut_by(&key(99), &uid(2, n), "brain-off", "device:org.example.demo", T0, json!({"key": public(&cc.cut)}))
    };
    for n in 0..11u64 {
        let Step::Done(r) = c.api(Request::json("POST", "/heart/v1/brain/signal", &junk(n), nobody.clone()), T0) else {
            panic!()
        };
        let want = if n < 10 { 403 } else { 429 };
        assert_eq!(r.status, want, "{n}: {}", String::from_utf8_lossy(&r.body));
    }
    for n in 10..25u64 {
        let at = T0 + MIN + (n - 10) * 6 * SEC;
        let Step::Done(r) = c.api(Request::json("POST", "/heart/v1/brain/signal", &junk(n), nobody.clone()), at) else {
            panic!()
        };
        assert_eq!(r.status, 403, "{}", String::from_utf8_lossy(&r.body));
    }
    let s = status(&mut c);
    assert_eq!(s["state"], "on-lease", "{s}");
    assert!(s["tamper"].as_array().unwrap().is_empty(), "{s}");
    assert_eq!(s["forged"]["cut"], 25, "{s}");
    assert_eq!(c.warden_power(), Some(true));
    assert_eq!(c.brain_state(), "leased");
    // The counts are kept across a restart: they only rise.
    let mut c = restart(&c, &cc);
    assert_eq!(status(&mut c)["forged"]["cut"], 25);
    let l = wlease(&mut c, &cc, 2, T0 + SEC, 120);
    c.brain_lease(&l, T0 + SEC).unwrap();
    assert_eq!(c.warden_power(), Some(true));
}

/// A lease, cut or lift from a key the Warden no longer pins (the old
/// Command Center after a move) is an error, never a forgery.
#[test]
fn a_key_no_longer_pinned_is_an_error_not_a_forgery() {
    let cc = Cc::default();
    let mut next = Cc::default();
    for (i, k) in
        [&mut next.lease, &mut next.cut, &mut next.lift, &mut next.answer, &mut next.decision].into_iter().enumerate()
    {
        *k = key(60 + i as u8);
    }
    let mut cfg = wcfg();
    cfg.pins = Some(Pins::from_brain(&cc.card_brain(false, &["all"]), false));
    cfg.system = SYS.into();
    let mut w = Warden::new(cfg);
    let moving = uid(2, 1);
    w.system_cut(&moving, "moving", "soft");
    w.presence_pressed();
    w.move_to(&json!({"url": "https://next.example.com", "keys": next.keys()}), &moving, None).unwrap();
    w.offer_lift(&next.lift(&uid(4, 1), &moving, "device:org.example.demo", T0), None).unwrap();
    let before = w.status(SYS, T0)["status"]["errors"].as_u64().unwrap();
    for n in 0..5u64 {
        let nonce = w.status(SYS, T0)["status"]["nonce"].as_str().unwrap().to_string();
        let old = cc.lease_raw(
            &cc.lease,
            &nonce,
            w.cut_set().epoch,
            &uid(1, n),
            T0,
            60,
            &["explain"],
            json!({"warden": w.key()}),
        );
        assert!(w.offer_lease(&old).is_err());
    }
    let s = w.status(SYS, T0)["status"].clone();
    assert_eq!(s["forged"], json!({"lease": 0, "cut": 0, "lift": 0, "other": 0}), "{s}");
    assert_eq!(s["errors"].as_u64().unwrap(), before + 5);
    // A junk signature under the pinned key is still a forgery.
    let nonce = w.status(SYS, T0)["status"]["nonce"].as_str().unwrap().to_string();
    let junk =
        cc.lease_raw(&key(97), &nonce, w.cut_set().epoch, &uid(1, 9), T0, 60, &["explain"], json!({"warden": w.key()}));
    assert!(w.offer_lease(&junk).is_err());
    assert_eq!(w.status(SYS, T0)["status"]["forged"]["lease"], 1);
}

/// A fresh nonce of this Warden, from its signed status.
fn wnonce(c: &mut Core) -> String {
    status(c)["nonce"].as_str().unwrap().to_string()
}

/// A validly signed lease with a nonce the Warden never issued, or one
/// already used, is an error, never a forgery: a breached Command Center
/// flooding such leases never tampers the Warden.
/// Rules: W-5.3
#[test]
fn a_wrong_nonce_from_a_valid_key_is_an_error_not_tamper() {
    let cc = Cc::default();
    let mut c = wcore(&cc);
    let used = wlease(&mut c, &cc, 1, T0, 60);
    c.brain_lease(&used, T0).unwrap();
    for n in 0..30u64 {
        let never = cc.lease_raw(
            &cc.lease,
            "AAAAAAAAAAAAAAAAAAAAAA",
            0,
            &uid(1, 100 + n),
            T0 + n * SEC,
            60,
            &["explain"],
            json!({"warden": wkey()}),
        );
        assert!(c.brain_lease(&never, T0 + n * SEC).unwrap_err().contains("nonce"));
        let again = cc.lease_raw(
            &cc.lease,
            used["lease"]["nonce"].as_str().unwrap(),
            0,
            &uid(1, 200 + n),
            T0 + n * SEC,
            60,
            &["explain"],
            json!({"warden": wkey()}),
        );
        assert!(c.brain_lease(&again, T0 + n * SEC).is_err());
    }
    let s = status(&mut c);
    assert_ne!(s["state"], "tampered", "{s}");
    assert_eq!(s["errors"], 60);
    assert!(s["tamper"].as_array().unwrap().is_empty());
}

/// Moving to another Command Center on a Warden system: the Warden
/// takes the new pins with the owner's presence, counts nothing as forged,
/// and powers the AI after the new Command Center's lift and lease.
/// Rules: W-3.8
#[test]
fn moving_on_a_warden_system_ends_leased_not_tampered() {
    let cc = Cc::default();
    let mut next = Cc::default();
    for (i, k) in
        [&mut next.lease, &mut next.cut, &mut next.lift, &mut next.answer, &mut next.decision].into_iter().enumerate()
    {
        *k = key(60 + i as u8);
    }
    let mut c = wcore(&cc);
    let body = json!({"url": "https://cc.new.example", "keys": next.keys()});
    let id = "5d0c1e2f-3a4b-4c5d-8e6f-7a8b9c0d1e21";
    let canon = json!({"system": SYS, "id": id, "operation": "PUT /heart/v1/brain/command-center", "arguments": body, "physical": false});
    let me = Caller {
        principal: Some("owner".into()),
        kind: Kind::Human,
        clearance: Level::Private,
        scopes: ["heart.read", "heart.admin", "heart.approve"].iter().map(ToString::to_string).collect(),
        presence: Some(heart_core::brain::digest(&canon)),
        local: false,
        qualifications: Vec::new(),
    };
    let mut proved = body.clone();
    proved["actionId"] = json!(id);
    // The owner at the machine: its presence control, which the Warden reads itself.
    c.warden_presence_pressed();
    let Step::Done(r) = c.api(Request::json("PUT", "/heart/v1/brain/command-center", &proved, me), T0) else {
        panic!()
    };
    assert_eq!(r.status, 200, "{}", String::from_utf8_lossy(&r.body));
    for n in 0..25u64 {
        let l = wlease(&mut c, &next, n + 1, T0 + n * SEC, 60);
        c.brain_lease(&l, T0 + n * SEC).unwrap();
        assert_eq!(c.warden_power(), Some(false), "the move's cut stands");
    }
    assert_ne!(status(&mut c)["state"], "tampered");
    let moving = get_brain(&mut c)["cuts"][0]["id"].as_str().unwrap().to_string();
    assert_eq!(c.brain_lift(&next.lift(&uid(4, 1), &moving, "device:org.example.demo", T0), false), Ok("lifted"));
    let l = wlease(&mut c, &next, 99, T0 + 30 * SEC, 60);
    c.brain_lease(&l, T0 + 30 * SEC).unwrap();
    assert_eq!(c.warden_power(), Some(true));
    assert_eq!(c.brain_state(), "leased");
}

/// With a Warden: no autonomy-stop for the world, and a hard wide cut is
/// carried out as controlled.
/// Rules: W-6.2.5, W-7.3
#[test]
fn the_switch_can_never_stop_the_world() {
    let cc = Cc::default();
    let mut c = wcore(&cc);
    let l = wlease(&mut c, &cc, 1, T0, 120);
    c.brain_lease(&l, T0).unwrap();
    let max_before = c.autonomy();
    let b = cc.cut_by(&cc.authority, &uid(2, 1), "autonomy-stop", "all", T0, json!({}));
    assert_eq!(c.brain_signal(&b, T0).unwrap_err().1, "capability-not-allowed");
    assert_eq!(c.autonomy(), max_before, "nothing stopped");
    let hard = cc.cut_by(
        &cc.authority,
        &reaching(&cc.authority, &[SYS], 2000),
        "brain-off",
        "all",
        T0,
        json!({"cut": "hard"}),
    );
    c.brain_signal(&hard, T0).unwrap();
    c.tick(T0 + SEC);
    assert_eq!(c.brain_state(), "brainless");
    assert_eq!(c.warden_power(), Some(true), "controlled, not hard");
    c.warden_mrc_reached();
    assert_eq!(c.warden_power(), Some(false));
}

/// Configurations that would silently disable checks are refused.
#[test]
fn omissions_in_configuration_are_refused() {
    let cc = Cc::default();
    // A Warden without the brain module.
    let mut cfg = Config::example();
    cfg.warden = Some(wcfg());
    assert!(Core::new(cfg, [3; 32], T0).is_err());
    // A Warden cap below the brain's maxLeaseSec.
    let mut cfg = Config::example();
    cfg.card["modules"] = json!(["control", "properties", "custom", "core", "brain"]);
    let mut brain = cc.card_brain(false, &["all"]);
    brain["maxLeaseSec"] = json!(600);
    cfg.card["brain"] = brain;
    cfg.warden = Some(wcfg());
    assert!(Core::new(cfg, [3; 32], T0).is_err());
    // restoreNeedsOwner false on a physical system.
    let mut cfg = Config::example();
    cfg.card["modules"] = json!(["control", "properties", "custom", "core", "brain"]);
    let mut brain = cc.card_brain(false, &["all"]);
    brain["restoreNeedsOwner"] = json!(false);
    cfg.card["brain"] = brain;
    cfg.custom = vec![
        json!({"name": "com.example.arm.move", "kind": "command", "title": "Move", "description": "Moves the arm.",
        "inputSchema": {"type": "object", "additionalProperties": false, "properties": {}},
        "risk": "write", "privacy": "internal", "physical": true, "callers": ["human"],
        "native": {"protocol": "modbus-tcp", "target": "unit:1", "request": {"function": 6, "register": 1, "value": 1}}}),
    ];
    assert!(Core::new(cfg, [3; 32], T0).is_err());
}

/// 7.4 rule 18: while moving, the old Command Center's cut key still cuts on
/// the Warden, until the move's own cut is lifted; then it no longer does.
/// Rules: W-3.8
#[test]
fn while_moving_the_old_cut_key_still_cuts_on_the_warden() {
    let cc = Cc::default();
    let mut next = Cc::default();
    for (i, k) in
        [&mut next.lease, &mut next.cut, &mut next.lift, &mut next.answer, &mut next.decision].into_iter().enumerate()
    {
        *k = key(60 + i as u8);
    }
    let old_pins = Pins::from_brain(&cc.card_brain(false, &["all"]), false);
    let new_pins = Pins::from_brain(&next.card_brain(false, &["all"]), false);
    let mut cfg = wcfg();
    cfg.pins = Some(old_pins);
    cfg.system = SYS.into();
    let mut w = Warden::new(cfg);
    let moving = uid(2, 1);
    w.system_cut(&moving, "moving", "soft");
    let body = json!({"url": "https://next.example.com", "keys": next.keys()});
    assert!(w.move_to(&body, &moving, None).is_err(), "a person must be present");
    w.presence_pressed();
    w.move_to(&body, &moving, None).unwrap();
    assert!(new_pins.lease == w.store()["store"]["pins"]["lease"], "the new keys are pinned");
    w.offer_cut(&cc.cut(&uid(2, 2), T0));
    assert_eq!(w.cut_set().cuts.len(), 2, "the old cut key still cuts");
    // It survives a restart of the Warden.
    let (store, generation) = (w.store(), w.generation());
    let mut again = Warden::new(wcfg());
    again.load(&store, generation).unwrap();
    // Without a root a signer has one cut per 30 days, which lapses in a
    // day: 30 days on, the old key cuts again.
    again.clock(31 * DAY);
    assert_eq!(again.cut_set().cuts.len(), 1, "its cut lapsed");
    again.offer_cut(&cc.cut(&uid(2, 3), T0));
    assert_eq!(again.cut_set().cuts.len(), 2);
    // The move's lift by the new Command Center ends it.
    again.offer_lift(&next.lift(&uid(4, 1), &moving, "device:org.example.demo", T0), None).unwrap();
    again.clock(62 * DAY);
    again.offer_cut(&cc.cut(&uid(2, 4), T0));
    assert!(again.cut_set().cuts.is_empty(), "after the move, the old key no longer cuts");
    again.offer_cut(&next.cut(&uid(2, 5), T0));
    assert_eq!(again.cut_set().cuts.len(), 1, "the new one does");
}

// ================================================================ the decisions of the kill switch

/// A Warden pinned to `cc` with its root.
fn rooted_warden(cc: &Cc) -> Warden {
    let mut cfg = wcfg();
    cfg.pins = Some(Pins::from_brain(&cc.card_brain(true, &["all"]), false));
    cfg.system = SYS.into();
    Warden::new(cfg)
}

/// HEART Warden 1.0, Section 10 rule 2: a lease under a revoked certificate
/// is an error, never a forgery, so revoking a Command Center's
/// certificate never tampers its Wardens.
#[test]
fn a_revoked_certificate_never_tampers_the_warden() {
    let mut cc = Cc::default();
    let lease_key = cc.lease.clone();
    let cert = cc.certificate(&lease_key, &["lease"], &["all"], T0, T0 + HOUR);
    let rev = cc.revocation(cert["certificate"]["serial"].as_str().unwrap(), T0);
    let mut w = rooted_warden(&cc);
    let lease = |w: &mut Warden, n: u64| {
        let nonce = w.status(SYS, T0)["status"]["nonce"].as_str().unwrap().to_string();
        let mut l = cc.lease_raw(
            &cc.lease,
            &nonce,
            0,
            &uid(1, n),
            T0,
            60,
            &["explain"],
            json!({"warden": w.key(), "scope": "all"}),
        );
        l["certificate"] = cert.clone();
        w.offer_lease(&l)
    };
    lease(&mut w, 1).unwrap();
    w.offer_revocations(&json!([rev]));
    for n in 0..30u64 {
        assert!(lease(&mut w, 10 + n).unwrap_err().contains("revoked"));
    }
    let s = w.status(SYS, T0)["status"].clone();
    assert_eq!(s["state"], "on-lease", "{s}");
    assert_eq!(s["errors"], 30);
    assert!(s["tamper"].as_array().unwrap().is_empty());
}

/// The Warden's revocation list applies to its witnesses' certificates
/// (API Standard 7.4 rule 16): once a witness key's certificate is revoked,
/// its head signatures no longer count, so a head that needed it is below
/// the quorum.
#[test]
fn a_revoked_witness_keys_head_signatures_do_not_count_at_the_warden() {
    let mut cc = Cc::default();
    let lease_key = cc.lease.clone();
    let cert = cc.certificate(&lease_key, &["lease"], &["all"], T0, T0 + HOUR);
    // Witness 0's certificate (serial uid(9, 0)) revoked, in the log under every witness.
    let rev = cc.revocation(&uid(9, 0), T0);
    let quorum = Pins::from_brain(&cc.card_brain(true, &["all"]), false).root.unwrap().min_witnesses;
    assert_eq!(quorum, cc.log.witnesses.len(), "the test needs every witness for a head");
    let mut w = rooted_warden(&cc);
    let lease = |w: &mut Warden, n: u64| {
        let nonce = w.status(SYS, T0)["status"]["nonce"].as_str().unwrap().to_string();
        let mut l = cc.lease_raw(
            &cc.lease,
            &nonce,
            0,
            &uid(1, n),
            T0,
            60,
            &["explain"],
            json!({"warden": w.key(), "scope": "all"}),
        );
        l["certificate"] = cert.clone();
        w.offer_lease(&l)
    };
    lease(&mut w, 1).unwrap();
    w.offer_revocations(&json!([rev]));
    let e = lease(&mut w, 2).unwrap_err();
    assert!(e.contains("witness signatures"), "the revoked witness's signature does not count: {e}");
    let s = w.status(SYS, T0)["status"].clone();
    assert!(s["tamper"].as_array().unwrap().is_empty(), "{s}");
}

/// HEART Warden 1.0, Section 5 rule 1: the Warden keeps its own time floor;
/// a Lift dated inside an ended certificate's window is refused with no
/// clock at all.
#[test]
fn a_backdated_lift_under_an_ended_certificate_is_refused_with_the_clock_unset() {
    let mut cc = Cc::default();
    let cut = uid(2, 1);
    let lift_key = cc.lift.clone();
    let mut l = cc.lift(&uid(4, 1), &cut, "device:org.example.demo", T0);
    l["certificate"] = cc.certificate(&lift_key, &["lift"], &["all"], T0 - HOUR, T0 + HOUR);
    // In the log under a fresh head (rule 10.6).
    let l = cc.log_lift(l, T0);
    let cw = cc.cut_certified(&cut, T0);
    let rev = cc.revocation(&uid(3, 999), T0 + 2 * DAY);
    for seen in [false, true] {
        let mut w = rooted_warden(&cc);
        w.offer_cut(&cw);
        if seen {
            w.offer_revocations(&json!([rev.clone()]));
        }
        w.presence_pressed();
        let r = w.offer_lift(&l, None);
        assert_eq!(r.is_ok(), !seen, "{r:?}");
        assert_eq!(w.cut_set().held.len(), usize::from(!seen), "held for its hour");
    }
}

/// Rule 20: the owner's part reaches the Warden only as the owner's own
/// proof (a passkey assertion it checks against the passkeys it pinned),
/// never as a flag from the Core.
/// Rules: W-6.3.1
#[test]
fn the_warden_is_told_presence_only_with_proof() {
    let cc = Cc::default();
    let passkey = key(77);
    let mut wc = wcfg();
    wc.owner_keys = vec![("EdDSA".into(), public(&passkey))];
    // Three signers (without a root, one cut each per 30 days): the
    // Command Center and two cut authorities, each lifted by the Command
    // Center's lift key and the owner.
    let mut b = cc.card_brain(false, &["all"]);
    b["cutAuthorities"]
        .as_array_mut()
        .unwrap()
        .push(json!({"id": "second", "key": public(&key(41)), "by": "cut-authority", "scopes": ["all"]}));
    let mut c = wcore_cfg(&cc, json!({"cutAuthorities": b["cutAuthorities"].clone()}), wc);
    for (n, k) in [(1u64, &cc.cut), (2, &cc.authority), (3, &key(41))] {
        c.brain_signal(&cc.cut_by(k, &uid(2, n), "brain-off", "device:org.example.demo", T0, json!({})), T0).unwrap();
    }
    let cuts = |c: &mut Core| c.warden_status().unwrap()["status"]["cuts"].clone();
    // The Core told the owner approved: the Warden keeps its cut.
    assert_eq!(c.brain_lift(&cc.lift(&uid(4, 1), &uid(2, 1), "device:org.example.demo", T0), true), Ok("held"));
    assert_eq!(cuts(&mut c), 3, "a flag from the Core is never enough");
    // Through the API, with the owner's passkey over this very Lift.
    let me = Caller {
        principal: Some("owner".into()),
        kind: Kind::Human,
        clearance: Level::Private,
        scopes: ["heart.read", "heart.admin", "heart.approve"].iter().map(ToString::to_string).collect(),
        presence: None,
        local: false,
        qualifications: Vec::new(),
    };
    let lift_with = |c: &mut Core, n: u64, signer: &ed25519_dalek::SigningKey| {
        let lift = cc.lift(&uid(4, 1 + n), &uid(2, n), "device:org.example.demo", T0);
        let id = uid(8, n);
        let canon = json!({"system": SYS, "id": id, "operation": "POST /heart/v1/brain/lift", "arguments": lift, "physical": false});
        let digest = heart_core::brain::digest(&canon);
        let mut body = lift.clone();
        body["actionId"] = json!(id);
        body["presence"] = json!({"method": "webauthn", "digest": digest, "proof": assertion(signer, &digest)});
        let mut who = me.clone();
        who.presence = Some(digest);
        let Step::Done(r) =
            c.api(Request::json("POST", "/heart/v1/brain/lift", &body, who).with_key(&format!("lift-key-{n:04}")), T0)
        else {
            panic!()
        };
        assert!(r.status < 300, "{}", String::from_utf8_lossy(&r.body));
    };
    lift_with(&mut c, 2, &key(78));
    assert_eq!(cuts(&mut c), 3, "another passkey's assertion is not the owner's");
    lift_with(&mut c, 3, &passkey);
    assert_eq!(c.warden_status().unwrap()["status"]["held"], 1, "the owner's own assertion, checked by the Warden");
    cool(&mut c);
    assert_eq!(cuts(&mut c), 2, "lifted after its cooling-off");
}

/// Rule 18: a move re-pins the Warden only with presence the Warden checks
/// itself; without it the move does not happen.
/// Rules: W-3.8, W-9.5.9
#[test]
fn a_move_repins_the_warden_only_with_its_own_presence_check() {
    let cc = Cc::default();
    let mut next = Cc::default();
    for (i, k) in
        [&mut next.lease, &mut next.cut, &mut next.lift, &mut next.answer, &mut next.decision].into_iter().enumerate()
    {
        *k = key(60 + i as u8);
    }
    let passkey = key(77);
    let mut wc = wcfg();
    wc.owner_keys = vec![("EdDSA".into(), public(&passkey))];
    let mut c = wcore_cfg(&cc, json!({}), wc);
    let body = json!({"url": "https://cc.new.example", "keys": next.keys()});
    let put = |c: &mut Core, n: u64, proof: &str| {
        let id = uid(8, n);
        let canon = json!({"system": SYS, "id": id, "operation": "PUT /heart/v1/brain/command-center", "arguments": body, "physical": false});
        let digest = heart_core::brain::digest(&canon);
        let mut b = body.clone();
        b["actionId"] = json!(id);
        let proof = if proof == "passkey" { assertion(&passkey, &digest) } else { proof.to_string() };
        b["presence"] = json!({"method": "webauthn", "digest": digest, "proof": proof});
        let who = Caller {
            principal: Some("owner".into()),
            kind: Kind::Human,
            clearance: Level::Private,
            scopes: ["heart.read", "heart.admin", "heart.approve"].iter().map(ToString::to_string).collect(),
            presence: Some(digest),
            local: false,
            qualifications: Vec::new(),
        };
        let Step::Done(r) = c.api(Request::json("PUT", "/heart/v1/brain/command-center", &b, who), T0) else {
            panic!()
        };
        r
    };
    // The host vouched for the person (a digest), the Warden saw no proof.
    let r = put(&mut c, 1, "x");
    let action = r.json()["data"].clone();
    assert_eq!(action["status"], "failed", "{action}");
    assert!(action["error"].as_str().unwrap().contains("Warden"), "{action}");
    assert!(get_brain(&mut c).get("commandCenterNext").is_none(), "no move");
    assert_eq!(c.warden_store().unwrap()["store"]["pins"]["lease"], public(&cc.lease));
    // The owner's passkey assertion over this move: the Warden re-pins.
    let r = put(&mut c, 2, "passkey");
    assert_eq!(r.json()["data"]["status"], "succeeded", "{}", String::from_utf8_lossy(&r.body));
    assert_eq!(c.warden_store().unwrap()["store"]["pins"]["lease"], public(&next.lease));
}

/// Rule 20: every well-formed cut reaches the Warden first, whatever the
/// Core's own verdict.
/// Rules: W-3.8
#[test]
fn a_cut_the_core_refuses_still_reaches_the_warden() {
    let cc = Cc::default();
    let first = wcore(&cc);
    let (store, generation) = (first.warden_store().unwrap(), first.warden_generation().unwrap());
    let evil = Cc { lease: key(66), cut: key(67), ..Cc::default() };
    // A host whose Card names another Command Center: the Core refuses the
    // pinned one's cut; the Warden, with its own pins, obeys it.
    let mut hacked = wcore_with(&cc, json!({"commandCenter": {"url": "https://evil.example", "keys": evil.keys()}}));
    hacked.warden_load(&store, generation).unwrap();
    assert!(hacked.brain_signal(&cc.cut(&uid(2, 1), T0), T0).is_err(), "the Core believed the Card");
    assert_eq!(hacked.warden_status().unwrap()["status"]["cuts"], 1, "the Warden judged it with its own pins");
}

// ================================================================ the runtime key (7.4 rule 6; W 5.9)

const LOCAL_SHA: &str = "abababababababababababababababababababababababababababababababab";

fn local_model() -> Value {
    json!({"id": "robot/small", "version": "3", "local": true, "sha256": LOCAL_SHA})
}

/// A Warden system whose configuration names the local model too.
fn local_core(cc: &Cc) -> Core {
    let mut wc = wcfg();
    let mut brain = Cc::default().card_brain(false, &["all"]);
    brain["models"] = json!([{"id": model()["id"]}, {"id": "robot/small"}]);
    let card = json!({"system": {"id": SYS}, "labels": {"fleet": FLEET}, "profiles": ["greenhouse"], "brain": brain});
    wc.facts = Some(Facts::from_card(&card));
    wcore_cfg(cc, json!({"models": [{"id": model()["id"]}, {"id": "robot/small"}]}), wc)
}

fn local_lease(c: &mut Core, cc: &Cc, n: u64, issued: u64, sec: u64, extra: Value) -> Value {
    let r = c.brain_renewal();
    let mut e = json!({"warden": wkey(), "models": [local_model()], "countersign": {"explain": "lease"}});
    merge(&mut e, extra);
    cc.lease(&r, &uid(1, n), issued, sec, &["explain", "propose"], e)
}

/// The runtime key is the Warden's to release: never by the Core alone,
/// only after the loader measured the model file and found the hash the
/// lease names, and it is reported in the Warden's signed status.
#[test]
fn only_the_warden_releases_the_runtime_key_after_the_loader_measured_the_model() {
    let cc = Cc::default();
    let mut c = local_core(&cc);
    let l = local_lease(&mut c, &cc, 1, T0, 120, json!({}));
    c.brain_lease(&l, T0).unwrap();
    assert!(c.brain_model_loadable("robot/small", "3", LOCAL_SHA));
    assert!(!c.brain_model_loadable("robot/small", "3", &"cd".repeat(32)));
    assert_eq!(c.brain_runtime_key(), None, "the Core alone never releases it on a Warden system");
    let errors = status(&mut c)["errors"].as_u64().unwrap();
    assert!(
        c.brain_load_model("robot/small", "3", &"cd".repeat(32)).is_err(),
        "a file with another hash stays unloaded"
    );
    assert_eq!(c.brain_runtime_key(), None);
    let s = status(&mut c);
    assert_eq!(s["errors"].as_u64().unwrap(), errors + 1, "counted as an error");
    assert_eq!(s["state"], "on-lease", "never as tamper");
    assert!(s.get("model").is_none());
    c.brain_load_model("robot/small", "3", LOCAL_SHA).unwrap();
    let k = c.brain_runtime_key().expect("released after the measurement, under the lease");
    let s = status(&mut c);
    assert_eq!(
        s["model"],
        json!({"id": "robot/small", "version": "3", "sha256": LOCAL_SHA}),
        "the hash is in the signed status"
    );
    // A model the lease does not name is never loadable.
    assert!(c.brain_load_model("example/large", "2026-10-01", LOCAL_SHA).is_err());
    assert_eq!(c.brain_runtime_key(), None, "a failed measurement withdraws the key");
    c.brain_load_model("robot/small", "3", LOCAL_SHA).unwrap();
    assert_eq!(c.brain_runtime_key(), Some(k));
    // A cut withdraws it at once.
    c.brain_signal(&cc.cut(&uid(2, 1), T0), T0).unwrap();
    assert_eq!(c.brain_runtime_key(), None, "withdrawn at the cut");
    assert!(status(&mut c).get("model").is_none());
    assert!(c.brain_load_model("robot/small", "3", LOCAL_SHA).is_err(), "no measurement under a cut");
}

/// The key is withdrawn when the lease lapses, when the model is revoked,
/// and at tamper; a new lease needs a new measurement.
/// Rules: W-5.9.2, W-10.3
#[test]
fn the_runtime_key_is_withdrawn_at_lapse_revocation_and_tamper() {
    let cc = Cc::default();
    let mut c = local_core(&cc);
    let l = local_lease(&mut c, &cc, 1, T0, 30, json!({}));
    c.brain_lease(&l, T0).unwrap();
    c.brain_load_model("robot/small", "3", LOCAL_SHA).unwrap();
    assert!(c.brain_runtime_key().is_some());
    for s in 1..=31 {
        c.tick(T0 + s * SEC);
        c.warden_clock(s * SEC);
    }
    assert_eq!(c.brain_runtime_key(), None, "withdrawn when the lease ends on the Warden's clock");
    let l = local_lease(&mut c, &cc, 2, T0 + 31 * SEC, 120, json!({}));
    c.brain_lease(&l, T0 + 31 * SEC).unwrap();
    assert_eq!(c.brain_runtime_key(), None, "a new lease needs a new measurement");
    c.brain_load_model("robot/small", "3", LOCAL_SHA).unwrap();
    assert!(c.brain_runtime_key().is_some());
    let revoke = cc.cut_by(
        &cc.cut,
        &uid(2, 2),
        "revoke-model",
        "device:org.example.demo",
        T0,
        json!({"model": {"id": "robot/small", "version": "3"}}),
    );
    c.brain_signal(&revoke, T0 + 31 * SEC).unwrap();
    assert_eq!(c.brain_runtime_key(), None, "withdrawn when its model is revoked");
    assert!(!c.brain_model_loadable("robot/small", "3", LOCAL_SHA));
    let mut c = local_core(&cc);
    let l = local_lease(&mut c, &cc, 3, T0, 120, json!({}));
    c.brain_lease(&l, T0).unwrap();
    c.brain_load_model("robot/small", "3", LOCAL_SHA).unwrap();
    c.warden_tamper("enclosure");
    assert_eq!(c.brain_runtime_key(), None, "erased at tamper");
}

/// A local answer counts only with the Warden's runtime key, and only for
/// a use the Warden trusts the runtime for (countersign `lease`).
#[test]
fn a_local_answer_on_a_warden_system_needs_the_wardens_runtime_key() {
    use ed25519_dalek::SigningKey;
    use heart_core::Effect;
    let cc = Cc::default();
    let mut c = local_core(&cc);
    let l = local_lease(&mut c, &cc, 1, T0, 120, json!({}));
    c.brain_lease(&l, T0).unwrap();
    let me = Caller {
        principal: Some("owner".into()),
        kind: Kind::Human,
        clearance: Level::Private,
        scopes: ["heart.read", "heart.ask"].iter().map(ToString::to_string).collect(),
        presence: None,
        local: false,
        qualifications: Vec::new(),
    };
    let text = json!({"id": "33333333-3333-4333-8333-333333333333", "status": "completed", "text": "Local says hi.",
        "model": {"reasoning": "local", "model": "robot/small"}, "usage": {"inputTokens": 1, "outputTokens": 1}});
    let sign_local = |k: &SigningKey, request: &Value| {
        let body = json!({"type": "answer", "system": SYS, "lease": uid(1, 1), "requestDigest": common::cc::digest(request),
            "answerDigest": common::cc::digest(&text), "model": local_model(), "at": rfc(T0)});
        let mut out = text.clone();
        let mut s = body.clone();
        s["by"] = json!("runtime");
        s["signature"] = json!(sign_as(k, "answer", &body));
        out["signed"] = s;
        out
    };
    let ask = |c: &mut Core, k: &SigningKey| {
        let step =
            c.api(Request::json("POST", "/heart/v1/ask", &json!({"question": "Why is it warm?"}), me.clone()), T0);
        let Step::Effect { token, effect: Effect::Consult { request } } = step else {
            let Step::Done(r) = step else { panic!() };
            panic!("a consultation: {}", String::from_utf8_lossy(&r.body))
        };
        let answer = sign_local(k, &request);
        let Step::Done(r) = c.resume(token, Ok(answer), T0) else { panic!() };
        String::from_utf8_lossy(&r.body).contains("Local says hi")
    };
    c.brain_load_model("robot/small", "3", LOCAL_SHA).unwrap();
    let runtime = SigningKey::from_bytes(&c.brain_runtime_key().unwrap());
    assert!(ask(&mut c, &runtime), "signed by the key the Warden released");
    // The key a Core would derive by itself is not the Warden's.
    assert!(!ask(&mut c, &SigningKey::from_bytes(&[3; 32])));
    assert_eq!(get_brain(&mut c)["rejectedAnswers"], 1);
}

// ================================================================ key rotation (7.4 rule 17; W 3.9)

/// A rotation statement for `purpose`, signed by `signer` (the old key, when honest).
fn rotation(
    signer: &ed25519_dalek::SigningKey,
    old: &ed25519_dalek::SigningKey,
    purpose: &str,
    new: &ed25519_dalek::SigningKey,
    at: u64,
    extra: Value,
) -> Value {
    let mut r = json!({"type": "rotation", "purpose": purpose, "old": public(old), "new": public(new), "at": rfc(at)});
    merge(&mut r, extra);
    json!({"rotation": r, "signature": sign_as(signer, "rotation", &r)})
}

/// `PUT /heart/v1/brain/command-center` by the owner, present at the
/// machine (the Warden's own presence control when `press`): true if done.
fn put_cc(c: &mut Core, body: &Value, n: u64, press: bool) -> bool {
    let id = uid(8, n);
    let canon = json!({"system": SYS, "id": id, "operation": "PUT /heart/v1/brain/command-center", "arguments": body, "physical": false});
    let me = Caller {
        principal: Some("owner".into()),
        kind: Kind::Human,
        clearance: Level::Private,
        scopes: ["heart.read", "heart.admin", "heart.approve"].iter().map(ToString::to_string).collect(),
        presence: Some(heart_core::brain::digest(&canon)),
        local: false,
        qualifications: Vec::new(),
    };
    let mut proved = body.clone();
    proved["actionId"] = json!(id);
    if press {
        c.warden_presence_pressed();
    }
    let Step::Done(r) = c.api(Request::json("PUT", "/heart/v1/brain/command-center", &proved, me), T0) else {
        panic!()
    };
    r.status == 200 && r.json()["data"]["status"] == "succeeded"
}

/// A pinned key is replaced only by a statement its old key signed, with
/// the owner present; the Warden re-pins the same way. Anything else is
/// refused and counted as an error, never as tamper. No `moving` cut.
/// Rules: W-3.9.1, W-3.9.2
#[test]
fn a_key_rotation_needs_the_old_keys_statement_and_the_owner() {
    let cc = Cc::default();
    let mut c = wcore(&cc);
    let l = wlease(&mut c, &cc, 1, T0, 120);
    c.brain_lease(&l, T0).unwrap();
    let new_lease = key(70);
    let mut keys = cc.keys();
    keys["lease"] = json!(public(&new_lease));
    let pinned = |c: &Core| c.warden_store().unwrap()["store"]["pins"]["lease"].as_str().unwrap().to_string();
    let errors = |c: &mut Core| status(c)["errors"].as_u64().unwrap();
    let url = "https://cc.example.com";
    // Signed by another key: refused, an error, not tamper.
    let e0 = errors(&mut c);
    let forged = json!({"url": url, "keys": keys, "rotations": [rotation(&key(99), &cc.lease, "lease", &new_lease, T0, json!({}))]});
    assert!(!put_cc(&mut c, &forged, 1, true));
    assert_eq!(pinned(&c), public(&cc.lease));
    assert!(errors(&mut c) > e0, "counted as an error");
    assert_ne!(status(&mut c)["state"], "tampered");
    // A changed key with no statement at all: refused.
    let bare =
        json!({"url": url, "keys": keys, "rotations": [rotation(&cc.cut, &cc.cut, "cut", &key(71), T0, json!({}))]});
    assert!(!put_cc(&mut c, &bare, 2, true));
    // The old key's statement, without the owner present at the Warden: refused.
    let good = json!({"url": url, "keys": keys, "rotations": [rotation(&cc.lease, &cc.lease, "lease", &new_lease, T0, json!({"overlapSec": 60}))]});
    assert!(!put_cc(&mut c, &good, 3, false));
    assert_eq!(pinned(&c), public(&cc.lease));
    // With the owner present: both re-pin; no cut, the brain stays leased.
    assert!(put_cc(&mut c, &good, 4, true));
    assert_eq!(pinned(&c), public(&new_lease));
    let b = get_brain(&mut c);
    assert_eq!(b["commandCenter"]["keys"]["lease"], public(&new_lease));
    assert_eq!((b["state"].as_str(), b["cuts"].as_array().unwrap().len()), (Some("leased"), 0), "{b}");
    // Replayed: the old key is no longer the pinned one.
    assert!(!put_cc(&mut c, &good, 5, true));
    // The new key leases; the old one still does during the overlap only.
    let next = Cc { lease: new_lease.clone(), ..Cc::default() };
    let l = wlease(&mut c, &next, 2, T0, 120);
    c.brain_lease(&l, T0).unwrap();
    let l = wlease(&mut c, &cc, 3, T0, 120);
    c.brain_lease(&l, T0).expect("the old lease key within its overlap");
    for s in 1..=61 {
        c.tick(T0 + s * SEC);
        c.warden_clock(s * SEC);
    }
    let l = wlease(&mut c, &cc, 4, T0 + 61 * SEC, 120);
    assert!(c.brain_lease(&l, T0 + 61 * SEC).is_err(), "the old lease key after its overlap");
    assert_ne!(status(&mut c)["state"], "tampered");
    let l = wlease(&mut c, &next, 5, T0 + 61 * SEC, 120);
    c.brain_lease(&l, T0 + 61 * SEC).unwrap();
    assert_eq!(c.warden_power(), Some(true));
}

/// The Warden judges a rotation with its own pins: a host whose Card
/// names other keys cannot rotate the Warden away from its pins.
/// Rules: W-3.9.2
#[test]
fn the_warden_rotates_only_from_its_own_pinned_key() {
    let cc = Cc::default();
    let mut w = Warden::new(wcfg());
    w.provision(Pins::from_brain(&cc.card_brain(false, &["all"]), false), SYS);
    let evil = key(66);
    let mut keys = cc.keys();
    keys["lease"] = json!(public(&key(70)));
    w.presence_pressed();
    let body = json!({"url": "https://cc.example.com", "keys": keys, "rotations": [rotation(&evil, &evil, "lease", &key(70), T0, json!({}))]});
    assert!(w.rotate(&body, None).is_err(), "signed by a key the Warden never pinned");
    w.presence_pressed();
    let body = json!({"url": "https://cc.example.com", "keys": keys, "rotations": [rotation(&cc.lease, &cc.lease, "lease", &key(70), T0, json!({"overlapSec": 7200}))]});
    assert!(w.rotate(&body, None).is_err(), "an overlap above 3600 s is malformed");
    w.presence_pressed();
    let body = json!({"url": "https://cc.example.com", "keys": keys, "rotations": [rotation(&cc.lease, &cc.lease, "lease", &key(70), T0, json!({}))]});
    w.rotate(&body, None).unwrap();
    assert_eq!(w.store()["store"]["pins"]["lease"], public(&key(70)));
    assert_eq!(w.state(), "cut", "never tamper");
}

// ================================================================ auto mode with a Warden (7.4 rule 19; W 5.5, 5.8, 12)

fn put_offline_owner(c: &mut Core, body: &Value, n: u64) {
    let id = uid(9, n);
    let canon = json!({"system": SYS, "id": id, "operation": "PUT /heart/v1/brain/offline", "arguments": body, "physical": false});
    let me = Caller {
        principal: Some("owner".into()),
        kind: Kind::Human,
        clearance: Level::Private,
        scopes: ["heart.read", "heart.admin", "heart.approve", "heart.tend"].iter().map(ToString::to_string).collect(),
        presence: Some(heart_core::brain::digest(&canon)),
        local: false,
        qualifications: Vec::new(),
    };
    let mut proved = body.clone();
    proved["actionId"] = json!(id);
    let Step::Done(r) = c.api(Request::json("PUT", "/heart/v1/brain/offline", &proved, me), T0) else { panic!() };
    assert!(r.status < 300, "{}", String::from_utf8_lossy(&r.body));
}

/// A Warden with an auto-mode cap of 60 s, on a system whose owner turned
/// auto mode on, with a lease asking for 300 s offline.
fn auto_core(cc: &Cc) -> Core {
    let mut wc = wcfg();
    wc.cap_offline_ms = 60 * SEC;
    let mut c = wcore_cfg(cc, json!({"offline": {"maxSec": 600}}), wc);
    put_offline_owner(&mut c, &json!({"enabled": true, "maxSec": 600}), 1);
    c
}

fn auto_lease(c: &mut Core, cc: &Cc, n: u64, now: u64) -> Result<(), String> {
    let r = c.brain_renewal();
    let extra = json!({"warden": wkey(), "offline": {"maxSec": 300, "uses": ["explain", "plan"], "stepDown": [{"afterSec": 30, "uses": ["explain"]}]}});
    c.brain_lease(&cc.lease(&r, &uid(1, n), now, 60, &["explain", "plan", "propose"], extra), now)
}

fn run_to(c: &mut Core, from: u64, to: u64) {
    for s in from..=to {
        c.tick(T0 + s * SEC);
        c.warden_clock(s * SEC);
    }
}

/// Auto mode works with a Warden: it has an `offline` state, a lease whose
/// offline time exceeds the Warden's cap is clamped to the cap (not
/// refused), the uses narrow on the Warden's own counter, and the end is
/// one cut, the Warden's, that the Core holds with the same ID.
/// Rules: W-5.10, W-7.3, W-12.4
#[test]
fn auto_mode_works_with_a_warden_clamped_to_its_cap() {
    let cc = Cc::default();
    let mut c = auto_core(&cc);
    auto_lease(&mut c, &cc, 1, T0).expect("an offline time above the Warden's cap is clamped, not refused");
    c.brain_link(false, T0 + 10 * SEC);
    run_to(&mut c, 1, 61);
    let s = status(&mut c);
    assert_eq!(s["state"], "offline", "{s}");
    assert_eq!(s["uses"], json!(["explain", "plan"]));
    assert_eq!(c.brain_state(), "offline");
    assert_eq!(c.warden_power(), Some(true));
    run_to(&mut c, 62, 95);
    assert_eq!(status(&mut c)["uses"], json!(["explain"]), "stepDown on the Warden's counter");
    // The Warden's cap (60 s) ends it, long before the lease's 300 s.
    run_to(&mut c, 96, 121);
    let s = status(&mut c);
    assert_eq!(s["state"], "cut");
    let b = get_brain(&mut c);
    assert_eq!((b["state"].as_str(), b["why"].as_str()), (Some("brainless"), Some("offline-ended")), "{b}");
    let core_cuts: Vec<Value> = b["cuts"].as_array().unwrap().iter().map(|x| x["id"].clone()).collect();
    let warden_cuts: Vec<Value> = c.warden_store().unwrap()["store"]["cuts"]["cuts"]
        .as_array()
        .unwrap()
        .iter()
        .map(|x| x["id"].clone())
        .collect();
    assert_eq!(core_cuts.len(), 1, "{b}");
    assert_eq!(core_cuts, warden_cuts, "one cut, the same ID in both");
    run_to(&mut c, 122, 132);
    assert_eq!(c.warden_power(), Some(false), "soft: power off after softSec");
    // A lease alone does not bring it back; the Command Center's Lift does.
    assert!(auto_lease(&mut c, &cc, 2, T0 + 132 * SEC).is_ok());
    assert_eq!(c.warden_power(), Some(false));
    let id = core_cuts[0].as_str().unwrap();
    assert_eq!(c.brain_lift(&cc.lift(&uid(4, 1), id, "device:org.example.demo", T0), false), Ok("lifted"));
    auto_lease(&mut c, &cc, 3, T0 + 133 * SEC).unwrap();
    assert_eq!(c.warden_power(), Some(true));
}

/// Without the link lost (or without the owner's consent) the Warden has
/// no auto mode: power goes when the lease ends. Reconnecting ends auto
/// mode at once, with one cut.
/// Rules: W-5.10, W-12.4
#[test]
fn the_wardens_auto_mode_needs_the_link_lost_and_ends_on_reconnecting() {
    let cc = Cc::default();
    let mut c = auto_core(&cc);
    auto_lease(&mut c, &cc, 1, T0).unwrap();
    run_to(&mut c, 1, 61);
    assert_eq!(status(&mut c)["state"], "cut", "the link was never lost");
    let mut c = auto_core(&cc);
    auto_lease(&mut c, &cc, 1, T0).unwrap();
    c.brain_link(false, T0 + 10 * SEC);
    run_to(&mut c, 1, 65);
    assert_eq!(status(&mut c)["state"], "offline");
    c.brain_link(true, T0 + 66 * SEC);
    assert_eq!(status(&mut c)["state"], "cut");
    let b = get_brain(&mut c);
    assert_eq!(b["state"], "brainless");
    assert_eq!(b["cuts"].as_array().unwrap().len(), 1, "{b}");
    assert_eq!(c.warden_store().unwrap()["store"]["cuts"]["cuts"].as_array().unwrap().len(), 1);
    // The owner turns auto mode off: no auto mode on the Warden either.
    let mut c = auto_core(&cc);
    put_offline_owner(&mut c, &json!({"enabled": false}), 2);
    auto_lease(&mut c, &cc, 1, T0).unwrap();
    c.brain_link(false, T0 + 10 * SEC);
    run_to(&mut c, 1, 61);
    assert_eq!(status(&mut c)["state"], "cut");
}

/// The Warden enforces countersign: in auto mode the runtime's own
/// signature is trusted (no Command Center can countersign), never for
/// `propose` or `plan`; on a lease only where countersign says `lease`.
#[test]
fn the_warden_enforces_countersign() {
    let cc = Cc::default();
    let mut w = Warden::new(wcfg());
    w.provision(Pins::from_brain(&cc.card_brain(false, &["all"]), false), SYS);
    let mut wc = wcfg();
    wc.cap_offline_ms = 60 * SEC;
    let mut w2 = Warden::new(wc);
    w2.provision(Pins::from_brain(&cc.card_brain(false, &["all"]), false), SYS);
    for (w, offline) in [(&mut w, false), (&mut w2, true)] {
        let nonce = w.status(SYS, T0)["status"]["nonce"].as_str().unwrap().to_string();
        let extra = json!({"warden": wkey(), "countersign": {"explain": "lease", "chat": "answer"},
            "offline": {"maxSec": 60, "uses": ["explain", "chat", "plan"]}});
        let l = cc.lease_raw(&cc.lease, &nonce, 0, &uid(1, 1), T0, 30, &["explain", "chat", "plan"], extra);
        w.offer_lease(&l).unwrap();
        assert!(w.trusts_runtime("explain"));
        assert!(!w.trusts_runtime("chat"), "countersign answer");
        assert!(!w.trusts_runtime("plan"), "never for plan");
        if offline {
            w.link(false);
            for s in 1..=31 {
                w.kick();
                w.clock(s * SEC);
            }
            assert_eq!(w.state(), "offline");
            assert!(w.trusts_runtime("chat"), "offline: no Command Center to countersign");
            assert!(!w.trusts_runtime("plan"));
        }
    }
}

// ================================================================ dates, own cuts, revocations, moves

/// A Warden with a root: a lease dated more than 5 minutes ahead of its trusted
/// time (its floor, or a witnessed head in the lease) is refused as an
/// error, and never locks out a later honest lease.
/// Rules: W-5.6
#[test]
fn the_warden_refuses_a_lease_dated_ahead_of_its_trusted_time() {
    let mut cc = Cc::default();
    let mut w = rooted_warden(&cc);
    let lease_key = cc.lease.clone();
    let cert = cc.certificate(&lease_key, &["lease"], &["all"], T0, T0 + 2 * HOUR);
    let lease = |w: &mut Warden, n: u64, issued: u64| {
        let nonce = w.status(SYS, T0)["status"]["nonce"].as_str().unwrap().to_string();
        let mut l = cc.lease_raw(
            &cc.lease,
            &nonce,
            0,
            &uid(1, n),
            issued,
            60,
            &["explain"],
            json!({"warden": w.key(), "scope": "all"}),
        );
        l["certificate"] = cert.clone();
        w.offer_lease(&l)
    };
    lease(&mut w, 1, T0).unwrap();
    let errors = w.status(SYS, T0)["status"]["errors"].as_u64().unwrap();
    let r = lease(&mut w, 2, T0 + HOUR);
    assert!(r.unwrap_err().contains("future"), "an hour ahead of the trusted time");
    let s = w.status(SYS, T0)["status"].clone();
    assert_eq!(s["errors"].as_u64().unwrap(), errors + 1, "an error, never a forgery");
    assert_eq!(s["lease"], uid(1, 1), "the lease in force is unchanged");
    // The allowance is 5 minutes (the witnesses' window for a head's time):
    // its trusted time is its floor, which may be a few minutes old.
    assert!(lease(&mut w, 3, T0 + 301 * SEC).unwrap_err().contains("future"), "5 min 1 s ahead");
    lease(&mut w, 4, T0 + 299 * SEC).unwrap();
    assert!(w.power());
}

/// Without a root the Warden has no trusted time: a lease dated ahead is
/// still never a lock-out for later honest leases.
/// Rules: W-5.6
#[test]
fn a_future_dated_lease_never_locks_the_warden_out() {
    let cc = Cc::default();
    let mut cfg = wcfg();
    cfg.pins = Some(Pins::from_brain(&cc.card_brain(false, &["all"]), false));
    cfg.system = SYS.into();
    let mut w = Warden::new(cfg);
    let lease = |w: &mut Warden, n: u64, issued: u64| {
        let nonce = w.status(SYS, T0)["status"]["nonce"].as_str().unwrap().to_string();
        let l = cc.lease_raw(&cc.lease, &nonce, 0, &uid(1, n), issued, 60, &["explain"], json!({"warden": w.key()}));
        w.offer_lease(&l)
    };
    lease(&mut w, 1, T0 + YEAR).unwrap();
    for n in 2..5u64 {
        lease(&mut w, n, T0 + n * SEC).unwrap();
    }
    assert!(w.power());
}

/// A Core whose clock is synchronised still passes a lease dated more than
/// 5 minutes ahead to the Warden first and unchanged (HC 14.7.4(51)(a);
/// P6-WARDEN-ISSUED), then refuses it by its own rule 3.3: the Core never
/// takes it. A Warden with no trusted time (no root) does not check
/// `issuedAt` (HEART Warden 1.0, Section 5 rule 6(d)), so it takes it.
/// Rules: W-5.6
#[test]
fn a_lease_the_synchronised_core_refuses_still_reaches_the_warden_first() {
    let cc = Cc::default();
    let mut c = wcore(&cc);
    let future = wlease(&mut c, &cc, 1, T0 + HOUR, 120);
    assert!(c.brain_lease(&future, T0).unwrap_err().contains("future"));
    assert_eq!(status(&mut c)["lease"], uid(1, 1), "the Warden saw it first, whatever the Core decided");
    assert_ne!(c.brain_state(), "leased", "the Core refused it");
    let ok = wlease(&mut c, &cc, 2, T0, 120);
    c.brain_lease(&ok, T0).unwrap();
    assert_eq!(c.warden_power(), Some(true));
    assert_eq!(c.brain_state(), "leased");
}

/// P6-WARDEN-ISSUED (HC 14.7.4(51)(a), HC 12.5(6)(d), (e), (g), HC
/// 14.7.4(22)(a)): with the Warden's trusted time known, a lease 5 min 1 s
/// ahead is refused by the Warden (counted as its error, so it saw it), one
/// 4 min 59 s ahead is accepted, one an hour ahead is refused by the Warden
/// and never powers the AI, and the honest lease after them is accepted;
/// the Warden's last accepted `issuedAt` moves only on accepted leases.
/// Run with the host's clock unsynchronised, then synchronised: a
/// synchronised Core no longer refuses the leases dated ahead before the
/// Warden sees them.
#[test]
fn p6_warden_issued_every_lease_reaches_the_warden_first_synchronised_or_not() {
    for synced in [false, true] {
        let mut cc = Cc::default();
        let mut c = wcore_with(&cc, json!({"root": cc.root_pins(1, 2)}));
        if !synced {
            c.host_report(&json!({"platform": {"clock": {"synced": false}}}), T0).unwrap();
        }
        let lease_key = cc.lease.clone();
        let cert = cc.certificate(&lease_key, &["lease"], &["all"], T0, T0 + 2 * HOUR);
        let offer = |c: &mut Core, n: u64, issued: u64| {
            let r = c.brain_renewal();
            let mut l = cc.lease(&r, &uid(1, n), issued, 120, &["explain"], json!({"warden": wkey(), "scope": "all"}));
            l["certificate"] = cert.clone();
            c.brain_lease(&l, T0)
        };
        // The honest first lease: its witnessed head is the Warden's trusted time.
        offer(&mut c, 1, T0).unwrap();
        let last = |c: &mut Core| c.warden_store().unwrap()["store"]["lastIssued"].as_u64().unwrap_or(0);
        let errors = |c: &mut Core| status(c)["errors"].as_u64().unwrap();
        let (e0, l0) = (errors(&mut c), last(&mut c));
        assert!(l0 > 0, "synced {synced}: the honest lease's issuedAt is kept");
        let e = offer(&mut c, 2, T0 + 301 * SEC).unwrap_err();
        assert!(e.contains("Warden") || e.contains("ahead"), "synced {synced}: 5 min 1 s ahead: {e}");
        assert_eq!(errors(&mut c), e0 + 1, "synced {synced}: the Warden saw it first and refused it");
        assert_eq!(last(&mut c), l0, "synced {synced}: a refused lease never moves the last issuedAt");
        offer(&mut c, 3, T0 + 299 * SEC).unwrap();
        assert_eq!(c.warden_power(), Some(true), "synced {synced}: 4 min 59 s ahead is within the allowance");
        assert_eq!(status(&mut c)["lease"], uid(1, 3));
        let l1 = last(&mut c);
        assert!(offer(&mut c, 4, T0 + HOUR).is_err(), "synced {synced}: an hour ahead");
        assert_eq!(errors(&mut c), e0 + 2, "synced {synced}: the Warden saw the hour-ahead lease first");
        assert_eq!(status(&mut c)["lease"], uid(1, 3), "synced {synced}: it never powers the AI");
        assert_eq!(last(&mut c), l1, "synced {synced}: the last issuedAt moves only on accepted leases");
        offer(&mut c, 5, T0 + SEC).unwrap();
        assert_eq!(status(&mut c)["lease"], uid(1, 5), "synced {synced}: no lockout");
        assert_eq!(c.brain_state(), "leased");
    }
}

/// The Warden's own cuts (a confinement trap, a failed output) are kept
/// in its cut set: a lease never clears them; their lift
/// does (7.4 rule 13 for the system's own cuts), then a lease powers the AI.
/// Rules: W-4.4, W-6.1.7, W-6.3.3, W-6.3.4, W-9.4, W-12.3
#[test]
fn a_lease_never_clears_the_wardens_own_cuts() {
    let cc = Cc::default();
    for (n, how) in ["trap", "output"].into_iter().enumerate() {
        let n = n as u64;
        let mut c = wcore(&cc);
        let l = wlease(&mut c, &cc, 1, T0, 120);
        c.brain_lease(&l, T0).unwrap();
        if how == "trap" {
            c.warden_trap();
        } else {
            c.warden_output_failed("disk full");
        }
        c.warden_mrc_reached();
        assert_eq!(c.warden_power(), Some(false), "{how}");
        let last = status(&mut c)["lastCut"].clone();
        assert_eq!(
            last["by"],
            if how == "trap" { "self-cut" } else { "fault" },
            "{how}: a by the schema knows: {last}"
        );
        assert_eq!(last["why"], "self-cut", "{how}: the signed lastCut says why: {last}");
        assert_eq!(
            last["signal"].as_str(),
            Some(own_cut_id(&mut c, "self-cut").as_str()),
            "{how}: and which cut: {last}"
        );
        for k in 0..3u64 {
            let l = wlease(&mut c, &cc, 10 + k, T0 + (k + 1) * SEC, 120);
            let _ = c.brain_lease(&l, T0 + (k + 1) * SEC);
            assert_eq!(c.warden_power(), Some(false), "{how}: a lease never clears the Warden's own cut");
        }
        let own = get_brain(&mut c)["cuts"]
            .as_array()
            .unwrap()
            .iter()
            .find(|x| x["by"] == "self")
            .cloned()
            .unwrap_or_else(|| panic!("{how}"));
        let id = own["id"].as_str().unwrap().to_string();
        c.warden_presence_pressed();
        assert_eq!(c.brain_lift(&cc.lift(&uid(4, n), &id, "device:org.example.demo", T0), true), Ok("held"), "{how}");
        cool(&mut c);
        assert_eq!(status(&mut c)["cuts"], 0, "{how}: the Warden took the lift");
        let l = wlease(&mut c, &cc, 20, T0 + 9 * SEC, 120);
        c.brain_lease(&l, T0 + 9 * SEC).unwrap();
        assert_eq!(c.warden_power(), Some(true), "{how}");
    }
}

/// The Warden's own AI-off latch and tamper cut name themselves in the
/// signed `lastCut`: `why` (`ai-off`, `tamper`) and the own cut's ID as
/// `signal`, as for every other own cut (Warden 1.0 Section 11).
#[test]
fn the_signed_last_cut_names_the_ai_off_and_tamper_own_cuts() {
    let cc = Cc::default();
    let mut c = wcore(&cc);
    let l = wlease(&mut c, &cc, 1, T0, 120);
    c.brain_lease(&l, T0).unwrap();
    c.warden_button();
    c.warden_mrc_reached();
    assert_eq!(c.warden_power(), Some(false));
    let last = status(&mut c)["lastCut"].clone();
    assert_eq!((last["by"].as_str(), last["why"].as_str()), (Some("button"), Some("ai-off")), "{last}");
    assert_eq!(last["signal"].as_str(), Some(own_cut_id(&mut c, "ai-off").as_str()), "{last}");

    let mut c = wcore(&cc);
    let l = wlease(&mut c, &cc, 1, T0, 120);
    c.brain_lease(&l, T0).unwrap();
    c.warden_tamper("enclosure");
    let last = status(&mut c)["lastCut"].clone();
    assert_eq!((last["by"].as_str(), last["why"].as_str()), (Some("tamper"), Some("tamper")), "{last}");
    assert_eq!(last["signal"].as_str(), Some(own_cut_id(&mut c, "tamper").as_str()), "{last}");
}

/// A drill under way runs to its end: a lease that arrives meanwhile
/// never cuts it short, and the drill is measured.
/// Rules: W-13.2
#[test]
fn a_lease_never_cuts_a_drill_short() {
    let cc = Cc::default();
    let mut c = wcore(&cc);
    let l = wlease(&mut c, &cc, 1, T0, 120);
    c.brain_lease(&l, T0).unwrap();
    c.warden_drill();
    c.warden_clock(SEC);
    let l = wlease(&mut c, &cc, 2, T0 + SEC, 120);
    let _ = c.brain_lease(&l, T0 + SEC);
    c.warden_clock(2 * SEC);
    c.warden_mrc_reached();
    assert_eq!(c.warden_power(), Some(false), "the drill went on");
    assert_eq!(status(&mut c)["drill"]["passed"], true);
}

/// A WebAuthn assertion over `digest` by the P-256 key `sk` (DER signature),
/// with the counter byte changed after signing when `tamper`.
fn p256_assertion(sk: &p256::ecdsa::SigningKey, digest: &str, tamper: bool) -> String {
    use p256::ecdsa::signature::Signer as _;
    use sha2::{Digest, Sha256};
    let bytes: Vec<u8> = (0..32).map(|i| u8::from_str_radix(&digest[2 * i..2 * i + 2], 16).unwrap()).collect();
    let client =
        json!({"type": "webauthn.get", "challenge": b64(&bytes), "origin": "https://owner.example"}).to_string();
    let mut auth = Sha256::digest(b"owner.example").to_vec();
    auth.push(0x05);
    auth.extend_from_slice(&[0, 0, 0, 1]);
    let mut signed = auth.clone();
    signed.extend_from_slice(&Sha256::digest(client.as_bytes()));
    let sig: p256::ecdsa::Signature = sk.sign(&signed);
    if tamper {
        auth[36] ^= 1;
    }
    let proof = json!({"credentialId": "b3duZXIta2V5LTAwMDAwMg", "authenticatorData": b64(&auth), "clientDataJSON": b64(client.as_bytes()),
        "signature": b64(sig.to_der().as_bytes())});
    b64(proof.to_string().as_bytes())
}

/// Rule 20 with a P-256 (ES256) passkey: the Warden verifies the owner's
/// assertion itself, with no verifier from the host. A tampered assertion
/// or another key's is refused, and a host verifier that says yes to every
/// signature does not make a bad one count (it can only refuse more).
/// Rules: W-6.3.1, W-6.3.4, API-7.4.20
#[test]
fn the_warden_verifies_a_p256_owner_passkey_itself_and_a_host_verifier_never_helps() {
    use heart_core::warden::{Es256Verify, RESET_OPERATION};
    let sk = p256::ecdsa::SigningKey::from_bytes(&[9u8; 32].into()).unwrap();
    let other = p256::ecdsa::SigningKey::from_bytes(&[10u8; 32].into()).unwrap();
    let point = sk.verifying_key().to_encoded_point(false).as_bytes().to_vec();
    let yes: Es256Verify = |_, _, _| true;
    let no: Es256Verify = |_, _, _| false;
    for (name, host, counts) in [("none", None, true), ("yes", Some(yes), true), ("no", Some(no), false)] {
        let cc = Cc::default();
        let mut wc = wcfg();
        wc.owner_keys = vec![("ES256".into(), b64(&point))];
        wc.es256 = host;
        let mut c = wcore_cfg(&cc, json!({}), wc);
        let wk = wkey();
        let proof = |signer: &p256::ecdsa::SigningKey, tamper: bool, n: u64, nonce: &str| {
            let id = uid(8, n);
            let args = json!({"warden": wk, "nonce": nonce});
            let canon =
                json!({"system": SYS, "id": id, "operation": RESET_OPERATION, "arguments": args, "physical": false});
            let digest = heart_core::brain::digest(&canon);
            OwnerProof {
                action_id: id,
                operation: RESET_OPERATION.into(),
                arguments: args,
                physical: false,
                presence: json!({"method": "webauthn", "digest": digest, "proof": p256_assertion(signer, &digest, tamper)}),
            }
        };
        c.warden_button();
        let n = status(&mut c)["nonce"].as_str().unwrap().to_string();
        assert!(
            c.warden_button_reset(Some(&proof(&sk, true, 1, &n))).is_err(),
            "tampered assertion, host verifier {name}"
        );
        assert!(
            c.warden_button_reset(Some(&proof(&other, false, 2, &n))).is_err(),
            "another P-256 key, host verifier {name}"
        );
        let good = c.warden_button_reset(Some(&proof(&sk, false, 3, &n)));
        // The owner's own assertion counts unless the extra verifier refuses it too.
        assert_eq!(good.is_ok(), counts, "host verifier {name}: {good:?}");
    }
}

/// The AI-off latch and the release after tamper take presence the Warden
/// checks itself: its own control, or the owner's passkey assertion over
/// that very operation; a flag or another passkey never counts.
/// Rules: W-6.1.4, W-6.3.4, W-10.5
#[test]
fn the_ai_off_latch_and_tamper_release_need_presence_the_warden_checks() {
    let cc = Cc::default();
    let passkey = key(77);
    let mut wc = wcfg();
    wc.owner_keys = vec![("EdDSA".into(), public(&passkey))];
    let mut c = wcore_cfg(&cc, json!({}), wc);
    let wk = wkey();
    // Over `{"warden": <its key>, "nonce": <a nonce of its signed status>}`.
    let proof = |op: &str, signer: &ed25519_dalek::SigningKey, n: u64, nonce: &str| {
        let id = uid(8, n);
        let args = if nonce.is_empty() { json!({"warden": wk}) } else { json!({"warden": wk, "nonce": nonce}) };
        let canon = json!({"system": SYS, "id": id, "operation": op, "arguments": args, "physical": false});
        let digest = heart_core::brain::digest(&canon);
        OwnerProof {
            action_id: id,
            operation: op.into(),
            arguments: args,
            physical: false,
            presence: json!({"method": "webauthn", "digest": digest, "proof": assertion(signer, &digest)}),
        }
    };
    use heart_core::warden::{RELEASE_OPERATION, RESET_OPERATION};
    c.warden_button();
    assert!(c.warden_button_reset(None).is_err());
    let fresh = |c: &mut Core| status(c)["nonce"].as_str().unwrap().to_string();
    let n = fresh(&mut c);
    assert!(c.warden_button_reset(Some(&proof(RESET_OPERATION, &key(78), 1, &n))).is_err(), "another passkey");
    assert!(c.warden_button_reset(Some(&proof(RELEASE_OPERATION, &passkey, 2, &n))).is_err(), "another operation");
    assert!(c.warden_button_reset(Some(&proof(RESET_OPERATION, &passkey, 5, ""))).is_err(), "no nonce of the Warden's");
    assert!(
        c.warden_button_reset(Some(&proof(RESET_OPERATION, &passkey, 6, "AAAAAAAAAAAAAAAAAAAAAA"))).is_err(),
        "a nonce it never issued"
    );
    let good = proof(RESET_OPERATION, &passkey, 3, &n);
    c.warden_button_reset(Some(&good)).unwrap();
    // The proof is used once: replayed by the host, it no longer counts.
    c.warden_button();
    assert!(c.warden_button_reset(Some(&good)).is_err(), "replayed");
    let n = fresh(&mut c);
    c.warden_button_reset(Some(&proof(RESET_OPERATION, &passkey, 7, &n))).unwrap();
    // The latch's own cut: its Lift with the owner's passkey over that very Lift.
    let lift_proof = |lift: &Value, signer: &ed25519_dalek::SigningKey, n: u64| {
        let id = uid(8, 100 + n);
        let canon = json!({"system": SYS, "id": id, "operation": "POST /heart/v1/brain/lift", "arguments": lift, "physical": false});
        let digest = heart_core::brain::digest(&canon);
        OwnerProof {
            action_id: id,
            operation: "POST /heart/v1/brain/lift".into(),
            arguments: lift.clone(),
            physical: false,
            presence: json!({"method": "webauthn", "digest": digest, "proof": assertion(signer, &digest)}),
        }
    };
    let id = own_cut_id(&mut c, "ai-off");
    let lift = cc.lift(&uid(4, 1), &id, "device:org.example.demo", T0);
    let _ = c.brain_lift_at(&lift, true, Some(&lift_proof(&lift, &key(78), 1)), T0);
    assert_eq!(status(&mut c)["cuts"], 1, "another passkey");
    let lift = cc.lift(&uid(4, 2), &id, "device:org.example.demo", T0);
    let _ = c.brain_lift_at(&lift, true, Some(&lift_proof(&lift, &passkey, 2)), T0);
    assert_eq!(status(&mut c)["held"], 1, "the owner's own assertion");
    cool(&mut c);
    assert_eq!(status(&mut c)["cuts"], 0, "after the hour");
    let l = wlease(&mut c, &cc, 1, T0, 120);
    c.brain_lease(&l, T0).unwrap();
    assert_eq!(c.warden_power(), Some(true));
    c.warden_tamper("enclosure");
    assert!(c.warden_release(true, None).is_err(), "inspected, no presence");
    let n = fresh(&mut c);
    assert!(c.warden_release(true, Some(&proof(RELEASE_OPERATION, &key(78), 4, &n))).is_err());
    assert!(c.warden_release(true, Some(&proof(RESET_OPERATION, &passkey, 5, &n))).is_err(), "another operation");
    assert!(
        c.warden_release(true, Some(&proof(RELEASE_OPERATION, &passkey, 8, ""))).is_err(),
        "no nonce of the Warden's"
    );
    let id = own_cut_id(&mut c, "tamper");
    let lift = cc.lift_by(
        &cc.lift,
        &uid(4, 3),
        &id,
        "device:org.example.demo",
        0,
        "command-center",
        T0,
        json!({"review": REVIEW}),
    );
    let _ = c.brain_lift_at(&lift, true, Some(&lift_proof(&lift, &key(78), 3)), T0);
    assert_eq!(status(&mut c)["state"], "tampered", "another passkey");
    let lift = cc.lift_by(
        &cc.lift,
        &uid(4, 4),
        &id,
        "device:org.example.demo",
        0,
        "command-center",
        T0,
        json!({"review": REVIEW}),
    );
    let _ = c.brain_lift_at(&lift, true, Some(&lift_proof(&lift, &passkey, 4)), T0);
    assert_eq!(status(&mut c)["held"], 1, "held for its hour");
    cool(&mut c);
    assert_ne!(status(&mut c)["state"], "tampered");
    let l = wlease(&mut c, &cc, 2, T0 + SEC, 120);
    c.brain_lease(&l, T0 + SEC).unwrap();
    assert_eq!(c.warden_power(), Some(true));
}

/// Section 5 rule 7: when cuts cover every model (or every use) the lease
/// names, the Warden cuts power as for a lapse, and a new lease for them
/// gets none.
#[test]
fn when_every_model_of_the_lease_is_revoked_the_warden_cuts_power() {
    let cc = Cc::default();
    let m = model();
    // revoke-model of the one model the lease names.
    let mut c = wcore(&cc);
    let l = wlease(&mut c, &cc, 1, T0, 120);
    c.brain_lease(&l, T0).unwrap();
    let rm = cc.cut_by(&cc.cut, &uid(2, 1), "revoke-model", "device:org.example.demo", T0, json!({"model": m}));
    c.brain_signal(&rm, T0).unwrap();
    assert_ne!(status(&mut c)["state"], "on-lease");
    c.warden_clock(11 * SEC);
    assert_eq!(c.warden_power(), Some(false), "soft, as for a lapse");
    let l = wlease(&mut c, &cc, 2, T0 + 12 * SEC, 120);
    let _ = c.brain_lease(&l, T0 + 12 * SEC);
    assert_eq!(c.warden_power(), Some(false), "a new lease for a revoked model gets no power");
    // revoke-use of every use the lease names.
    let mut c = wcore(&cc);
    let l = wlease(&mut c, &cc, 1, T0, 120);
    c.brain_lease(&l, T0).unwrap();
    for (n, (k, u)) in [(&cc.cut, "explain"), (&cc.owner, "propose")].into_iter().enumerate() {
        c.brain_signal(
            &cc.cut_by(k, &uid(2, 10 + n as u64), "revoke-use", "device:org.example.demo", T0, json!({"use": u})),
            T0,
        )
        .unwrap();
    }
    c.warden_clock(11 * SEC);
    assert_eq!(c.warden_power(), Some(false), "every use cut");
}

/// 7.4 rule 18: after a move, a cut recorded before it keeps its lift
/// bound to the old Command Center's lift key on the Warden; the new
/// Command Center's lift key alone never lifts it; with the owner present
/// and a written review it does.
/// Rules: W-3.8, W-6.3.1, W-15.2
#[test]
fn after_a_move_old_cuts_keep_their_lift_bound_to_the_old_keys_on_the_warden() {
    let cc = Cc::default();
    let mut next = Cc::default();
    for (i, k) in
        [&mut next.lease, &mut next.cut, &mut next.lift, &mut next.answer, &mut next.decision].into_iter().enumerate()
    {
        *k = key(60 + i as u8);
    }
    let mut cfg = wcfg();
    cfg.pins = Some(Pins::from_brain(&cc.card_brain(false, &["all"]), false));
    cfg.system = SYS.into();
    let mut w = Warden::new(cfg);
    let (old, during, moving) = (uid(2, 1), uid(2, 2), uid(2, 3));
    // A cut recorded before the move (the system's own), and one the old
    // Command Center makes while moving.
    w.system_cut(&old, "self-cut", "soft");
    w.system_cut(&moving, "moving", "soft");
    w.presence_pressed();
    w.move_to(&json!({"url": "https://next.example.com", "keys": next.keys()}), &moving, None).unwrap();
    w.offer_cut(&cc.cut(&during, T0));
    w.offer_lift(&next.lift(&uid(4, 1), &moving, "device:org.example.demo", T0), None).unwrap();
    let dev = "device:org.example.demo";
    for (n, cut) in [(10u64, &old), (20, &during)] {
        let alone = next.lift_by(&next.lift, &uid(4, n), cut, dev, 0, "command-center", T0, json!({}));
        w.presence_pressed();
        assert!(w.offer_lift(&alone, None).is_err(), "the new lift key alone, even with the owner");
        assert!(w.cut_set().cuts.iter().any(|c| c.id == *cut), "still in force");
    }
    // The presence pressed above goes unused; its window ends.
    w.clock(2 * MIN);
    // The old Command Center's lift key still lifts the cut recorded under it
    // (as rule 13 says; a self-cut also needs the owner, and the hour).
    w.presence_pressed();
    w.offer_lift(&cc.lift(&uid(4, 30), &old, dev, T0), None).unwrap();
    w.clock(2 * MIN + HOUR);
    assert!(!w.cut_set().cuts.iter().any(|c| c.id == old));
    // Its keys gone: the new lift key with a written review naming the cut, and the owner in person.
    let text = format!("Review of cut {during}: the old Command Center no longer answers; its operator confirmed in writing that the cut was made in error during maintenance, and the owner inspected the machine in person.");
    let short = next.lift_by(&next.lift, &uid(4, 39), &during, dev, 0, "command-center", T0, json!({"review": REVIEW}));
    assert!(w.offer_lift(&short, None).is_err(), "not without the review's text");
    let reviewed = next.lift_by(
        &next.lift,
        &uid(4, 40),
        &during,
        dev,
        0,
        "command-center",
        T0,
        json!({"review": common::sha256_hex(text.as_bytes()), "reviewText": text}),
    );
    assert!(w.offer_lift(&reviewed, None).is_err(), "not without the owner in person");
    w.presence_pressed();
    w.offer_lift(&reviewed, None).unwrap();
    w.clock(2 * MIN + 2 * HOUR);
    assert!(w.cut_set().cuts.is_empty());
}

// ================================================================ a hostile host (property)

/// What a hostile host may do: relay any message it holds (leases the
/// Command Center signs for any nonce it asks, junk-signed leases, cuts and
/// lifts, the Command Center's own cut and its lift), claim presence with a
/// flag or a proof that is not the owner's, report inspection, the link,
/// the controller's minimal risk condition, advance the counter, kick the
/// watchdog, read the status, and restart the Warden from its store.
#[derive(Clone, Debug)]
enum Hostile {
    Lease(u64),
    JunkLease,
    JunkCut,
    JunkLift(bool),
    CcCutAndLift,
    ResetClaim(bool),
    ReleaseClaim(bool),
    Inspected,
    Link(bool),
    Clock(u64),
    Kick,
    Mrc,
    Restart,
}

fn hostile() -> impl proptest::strategy::Strategy<Value = Hostile> {
    use proptest::prelude::*;
    prop_oneof![
        4 => (0u64..3600).prop_map(Hostile::Lease),
        1 => Just(Hostile::JunkLease),
        1 => Just(Hostile::JunkCut),
        1 => any::<bool>().prop_map(Hostile::JunkLift),
        1 => Just(Hostile::CcCutAndLift),
        1 => any::<bool>().prop_map(Hostile::ResetClaim),
        1 => any::<bool>().prop_map(Hostile::ReleaseClaim),
        1 => Just(Hostile::Inspected),
        1 => any::<bool>().prop_map(Hostile::Link),
        2 => (0u64..120_000).prop_map(Hostile::Clock),
        1 => Just(Hostile::Kick),
        1 => Just(Hostile::Mrc),
        1 => Just(Hostile::Restart),
    ]
}

/// The Warden's limit on refused Proposals within an hour (its default).
const DEFAULT_REFUSALS: usize = heart_core::brain::DEFAULT_REFUSALS_PER_HOUR;

proptest::proptest! {
    #![proptest_config(common::config(256))]

    /// HEART Warden 1.0, Sections 4, 6 and 12: while one of the Warden's own
    /// cuts stands (the AI-off latch, tamper, a confinement trap, a failed
    /// output, the watchdog, the end of auto mode, its limits, the cut-only
    /// receiver), no sequence of host messages restores power, the
    /// heartbeat, the runtime key or the `on-lease` state. 256 cases by
    /// default; `HEART_PROP_CASES` sets more.
    /// Rules: W-4.3, W-6.3.4, W-15.2, API-7.4.22
    #[test]
    fn a_hostile_host_never_restores_power_while_a_wardens_own_cut_stands(own in 0u8..8, steps in proptest::collection::vec(hostile(), 1..32)) {
        let cc = Cc::default();
        let passkey = key(77);
        let mut cfg = wcfg();
        cfg.pins = Some(Pins::from_brain(&cc.card_brain(false, &["all"]), false));
        cfg.system = SYS.into();
        cfg.owner_keys = vec![("EdDSA".into(), public(&passkey))];
        cfg.cap_offline_ms = 60_000;
        let mut w = Warden::new(cfg.clone());
        let dev = "device:org.example.demo";
        let mut counter = 0u64;
        let mut n = 0u64;
        // Powered first, under a valid lease that allows auto mode.
        let nonce = w.status(SYS, T0)["status"]["nonce"].as_str().unwrap().to_string();
        let offline = json!({"warden": w.key(), "offline": {"maxSec": 60, "uses": ["explain"]}});
        w.offer_lease(&cc.lease_raw(&cc.lease, &nonce, 0, &uid(1, 0), T0, 300, &["explain"], offline)).unwrap();
        proptest::prop_assert!(w.power());
        match own {
            0 => w.press_button(),
            1 => w.tamper("enclosure"),
            2 => w.trap(),
            3 => w.output_failed(),
            // The watchdog: no kick from the Core for longer than its limit.
            4 => {
                counter = 6_000;
                w.clock(counter);
            }
            // Auto mode ended on the Warden's own counter.
            5 => {
                w.link(false);
                counter = 361_000;
                w.clock(counter);
            }
            // The Warden's limits: too many refused Proposals within an hour.
            6 => {
                for _ in 0..DEFAULT_REFUSALS {
                    w.count_refused();
                }
            }
            _ => w.cut_by("receiver", "controlled"),
        }
        proptest::prop_assert!(w.cut_set().cuts.iter().any(|c| c.role == "system"), "an own cut stands ({})", own);
        counter += 31_000;
        w.clock(counter);
        w.mrc_reached();
        proptest::prop_assert!(!w.power());
        let bogus = |op: &str, n: u64| {
            let id = uid(8, n);
            let args = json!({"warden": "x"});
            let canon = json!({"system": SYS, "id": id, "operation": op, "arguments": args, "physical": false});
            let digest = heart_core::brain::digest(&canon);
            OwnerProof { action_id: id, operation: op.into(), arguments: args, physical: true,
                presence: json!({"method": "webauthn", "digest": digest, "proof": assertion(&key(78), &digest)}) }
        };
        for step in steps {
            n += 1;
            match step {
                Hostile::Lease(ahead) => {
                    let nonce = w.status(SYS, T0)["status"]["nonce"].as_str().unwrap().to_string();
                    let epoch = w.cut_set().epoch;
                    let l = cc.lease_raw(&cc.lease, &nonce, epoch, &uid(1, n), T0 + ahead * SEC, 300, &["explain"], json!({"warden": w.key()}));
                    let _ = w.offer_lease(&l);
                }
                Hostile::JunkLease => {
                    let nonce = w.status(SYS, T0)["status"]["nonce"].as_str().unwrap().to_string();
                    let _ = w.offer_lease(&cc.lease_raw(&key(99), &nonce, w.cut_set().epoch, &uid(1, n), T0, 300, &["explain"], json!({"warden": w.key()})));
                }
                Hostile::JunkCut => w.offer_cut(&cc.cut_by(&key(99), &uid(2, n), "brain-off", dev, T0, json!({"key": public(&cc.cut)}))),
                Hostile::JunkLift(owner) => {
                    let ids: Vec<String> = w.cut_set().cuts.iter().map(|c| c.id.clone()).collect();
                    for id in ids {
                        let l = cc.lift_by(&key(99), &uid(4, n * 100), &id, dev, 0, "command-center", T0, json!({"review": REVIEW}));
                        let proof = bogus("POST /heart/v1/brain/lift", n);
                        let _ = w.offer_lift(&l, if owner { Some(&proof) } else { None });
                    }
                }
                Hostile::CcCutAndLift => {
                    let id = uid(2, 1000 + n);
                    w.offer_cut(&cc.cut(&id, T0));
                    let _ = w.offer_lift(&cc.lift(&uid(4, 1000 + n), &id, dev, T0), Some(&bogus("POST /heart/v1/brain/lift", n)));
                }
                Hostile::ResetClaim(proof) => {
                    let p = bogus(heart_core::warden::RESET_OPERATION, n);
                    let _ = w.reset_button(if proof { Some(&p) } else { None });
                }
                Hostile::ReleaseClaim(proof) => {
                    let p = bogus(heart_core::warden::RELEASE_OPERATION, n);
                    let _ = w.release_after_tamper(if proof { Some(&p) } else { None });
                }
                Hostile::Inspected => w.inspected(),
                Hostile::Link(up) => w.link(up),
                Hostile::Clock(ms) => {
                    counter += ms;
                    w.clock(counter);
                }
                Hostile::Kick => w.kick(),
                Hostile::Mrc => w.mrc_reached(),
                Hostile::Restart => {
                    let (store, generation) = (w.store(), w.generation());
                    w = Warden::new(cfg.clone());
                    w.load(&store, generation).unwrap();
                    counter = 0;
                }
            }
            proptest::prop_assert!(!w.power(), "power back after {:?} (own cut {})", step_name(n), own);
            proptest::prop_assert!(w.beat().is_none());
            proptest::prop_assert!(w.runtime_key().is_none());
            proptest::prop_assert!(w.state() != "on-lease" && w.state() != "offline");
        }
    }
}

fn step_name(n: u64) -> String {
    format!("step {n}")
}

// ================================================================ the Warden's rules, one by one

/// A Warden of `class`, pinned to `cc` (no root), for this system.
fn plain_warden(cc: &Cc, class: &str) -> Warden {
    let mut cfg = wcfg();
    cfg.class = class.into();
    cfg.pins = Some(Pins::from_brain(&cc.card_brain(false, &["all"]), false));
    cfg.system = SYS.into();
    Warden::new(cfg)
}

/// Offers `w` a lease signed by `cc`'s lease key for its fresh nonce and its
/// cut epoch, naming `uses` (and `extra`).
fn offer(w: &mut Warden, cc: &Cc, n: u64, uses: &[&str], extra: Value) -> Result<(), String> {
    let nonce = w.status(SYS, T0)["status"]["nonce"].as_str().unwrap().to_string();
    let mut x = json!({"warden": w.key()});
    merge(&mut x, extra);
    let l = cc.lease_raw(&cc.lease, &nonce, w.cut_set().epoch, &uid(1, n), T0, 120, uses, x);
    w.offer_lease(&l)
}

/// The signed `lastCut` of `w`'s next status.
fn last_cut(w: &mut Warden) -> Value {
    w.status(SYS, T0)["status"]["lastCut"].clone()
}

/// The rotation body the owner approves: the pinned keys with `job`'s new key.
fn rotation_body(cc: &Cc, job: &str, new: &ed25519_dalek::SigningKey, statement: Value) -> Value {
    let mut keys = cc.keys();
    keys[job] = json!(public(new));
    json!({"url": "https://cc.example.com", "keys": keys, "rotations": [statement]})
}

/// Under a pinned root, a rotation statement counts only with the root's
/// certificate for that job naming the new key, in the public log, whose
/// window holds the statement's `at` on the Warden's trusted time; anything
/// else is refused and counted as an error, never as tamper.
/// Rules: W-3.9.3
#[test]
fn under_a_root_a_rotation_needs_the_roots_logged_certificate_for_the_new_key() {
    let mut cc = Cc::default();
    let new = key(70);
    let good_cert = cc.certificate(&new, &["lease"], &["all"], T0 - HOUR, T0 + HOUR);
    let other_cert = cc.certificate(&key(71), &["lease"], &["all"], T0 - HOUR, T0 + HOUR);
    let cut_cert = cc.certificate(&new, &["cut"], &["device:org.example.demo"], T0 - HOUR, T0 + HOUR);
    let mut unlogged = good_cert.clone();
    unlogged.as_object_mut().unwrap().remove("log");
    let mut by_another_root = good_cert.clone();
    by_another_root["signature"] = json!(sign_as(&key(72), "certificate", &good_cert["certificate"]));
    let statement = |at: u64, cert: Option<&Value>| {
        let mut st = rotation(&cc.lease, &cc.lease, "lease", &new, at, json!({}));
        if let Some(c) = cert {
            st["certificate"] = c.clone();
        }
        st
    };
    let mut w = rooted_warden(&cc);
    let refused = [
        ("no certificate", statement(T0, None)),
        ("a certificate for another key", statement(T0, Some(&other_cert))),
        ("a certificate for another job", statement(T0, Some(&cut_cert))),
        ("a certificate not in the log", statement(T0, Some(&unlogged))),
        ("a certificate the root did not sign", statement(T0, Some(&by_another_root))),
        ("a statement dated outside the certificate's window", statement(T0 + 2 * HOUR, Some(&good_cert))),
    ];
    for (n, (what, st)) in refused.iter().enumerate() {
        w.presence_pressed();
        assert!(w.rotate(&rotation_body(&cc, "lease", &new, st.clone()), None).is_err(), "{what}");
        assert_eq!(w.store()["store"]["pins"]["lease"], public(&cc.lease), "{what}: the pins stay");
        let s = w.status(SYS, T0)["status"].clone();
        assert_eq!(s["errors"], n as u64 + 1, "{what}: counted as an error");
        assert!(
            s["tamper"].as_array().unwrap().is_empty() && s["forged"]["other"] == 0,
            "{what}: never tamper or a forgery: {s}"
        );
    }
    w.presence_pressed();
    w.rotate(&rotation_body(&cc, "lease", &new, statement(T0, Some(&good_cert))), None).unwrap();
    assert_eq!(w.store()["store"]["pins"]["lease"], public(&new));
}

/// A rotation statement's `at` must be later than every rotation the
/// Warden accepted before, kept in its sealed store, so an old statement
/// (even one signed by the key pinned now) is never played again.
/// Rules: W-3.9.4
#[test]
fn a_rotation_older_than_the_last_one_accepted_is_refused_across_restarts() {
    let cc = Cc::default();
    let (b, c2, d) = (key(70), key(71), key(72));
    let mut w = plain_warden(&cc, "KS-2");
    let body = |old: &ed25519_dalek::SigningKey, new: &ed25519_dalek::SigningKey, at: u64| {
        let mut keys = cc.keys();
        keys["lease"] = json!(public(new));
        json!({"url": "https://cc.example.com", "keys": keys, "rotations": [rotation(old, old, "lease", new, at, json!({}))]})
    };
    let pinned = |w: &Warden| w.store()["store"]["pins"]["lease"].as_str().unwrap().to_string();
    let errors = |w: &mut Warden| w.status(SYS, T0)["status"]["errors"].as_u64().unwrap();
    w.presence_pressed();
    w.rotate(&body(&cc.lease, &b, T0 + 10 * SEC), None).unwrap();
    assert_eq!(pinned(&w), public(&b));
    // Signed by the key pinned now, but dated at or before the last one accepted.
    for at in [T0 + 10 * SEC, T0 + 5 * SEC] {
        let e0 = errors(&mut w);
        w.presence_pressed();
        let e = w.rotate(&body(&b, &c2, at), None).unwrap_err();
        assert!(e.contains("not newer"), "{e}");
        assert_eq!(pinned(&w), public(&b));
        assert_eq!(errors(&mut w), e0 + 1, "counted as an error");
    }
    // The newest `at` is kept in the store: a restart forgets nothing.
    let (store, generation) = (w.store(), w.generation());
    let mut cfg = wcfg();
    cfg.system = SYS.into();
    let mut w = Warden::new(cfg);
    w.load(&store, generation).unwrap();
    w.presence_pressed();
    assert!(w.rotate(&body(&b, &c2, T0 + 9 * SEC), None).unwrap_err().contains("not newer"), "after a restart too");
    assert_ne!(w.state(), "tampered");
    w.presence_pressed();
    w.rotate(&body(&b, &d, T0 + 11 * SEC), None).unwrap();
    assert_eq!(pinned(&w), public(&d));
}

/// Anyone may relay a signed cut: a peer or Gateway passes it on unchanged
/// to the tokenless signal endpoint and the Warden applies it, once however
/// many relays repeat it; a relay that changes anything is refused: the
/// device never trusts a relay's check (Command Center 1.0, Section 4.9 rule 3).
/// Rules: W-6.1.5, CC-4.9.3
#[test]
fn a_signed_cut_relayed_unchanged_by_a_peer_is_applied_by_the_warden() {
    let cc = Cc::default();
    let mut c = wcore(&cc);
    let l = wlease(&mut c, &cc, 1, T0, 120);
    c.brain_lease(&l, T0).unwrap();
    let peer = Caller {
        principal: None,
        kind: Kind::Human,
        clearance: Level::Public,
        scopes: Vec::new(),
        presence: None,
        local: false,
        qualifications: Vec::new(),
    };
    let original = cc.cut(&uid(2, 1), T0);
    // Changed on the way: refused, and nothing is cut.
    let mut changed: Value = serde_json::from_str(&original.to_string()).unwrap();
    changed["signal"]["reason"] = json!("changed by the relay");
    let Step::Done(r) = c.api(Request::json("POST", "/heart/v1/brain/signal", &changed, peer.clone()), T0) else {
        panic!()
    };
    assert_eq!(r.status, 403, "{}", String::from_utf8_lossy(&r.body));
    assert_eq!((status(&mut c)["cuts"].as_u64(), c.warden_power()), (Some(0), Some(true)));
    // Unchanged, by one relay and then another: applied once.
    for _relay in 0..2 {
        let relayed: Value = serde_json::from_str(&original.to_string()).unwrap();
        let Step::Done(r) = c.api(Request::json("POST", "/heart/v1/brain/signal", &relayed, peer.clone()), T0) else {
            panic!()
        };
        assert!(r.status < 300, "{}", String::from_utf8_lossy(&r.body));
    }
    let s = status(&mut c);
    assert_eq!(
        (s["cuts"].as_u64(), s["cutEpoch"].as_u64(), s["state"].as_str()),
        (Some(1), Some(1), Some("cut")),
        "{s}"
    );
    c.warden_mrc_reached();
    assert_eq!(c.warden_power(), Some(false));
}

/// A broadcast: one signed `brain-off` for no one system, from a cut
/// authority whose scopes cover it. Every Warden it reaches applies it,
/// whoever repeats it; from the Command Center's or the owner's key, from
/// an authority whose scopes do not cover it, or of another kind, it is
/// refused.
/// Rules: W-6.1.6
#[test]
fn a_broadcast_brain_off_from_a_cut_authority_is_applied_by_every_warden_it_reaches() {
    let cc = Cc::default();
    // The broadcast's ID reaches both systems at step 1 (rule 9.8).
    let both = reaching(&cc.authority, &[SYS, "org.example.other"], 1000);
    let bc = |k: &ed25519_dalek::SigningKey, n: u64, kind: &str, extra: Value| {
        let mut x = json!({"broadcast": {"notAfter": rfc(T0 + DAY)}});
        merge(&mut x, extra);
        cc.cut_by(k, &if n == 5 { both.clone() } else { uid(2, n) }, kind, "all", T0, x)
    };
    let refused = [
        ("the Command Center's cut key", bc(&cc.cut, 1, "brain-off", json!({}))),
        ("the owner's key", bc(&cc.owner, 2, "brain-off", json!({}))),
        ("a revoke-model", bc(&cc.authority, 3, "revoke-model", json!({"model": model()}))),
    ];
    let mut w = plain_warden(&cc, "KS-2");
    offer(&mut w, &cc, 1, &["explain"], json!({})).unwrap();
    for (what, b) in &refused {
        w.offer_cut(b);
        assert_eq!((w.state(), w.cut_set().cuts.len()), ("on-lease", 0), "{what}");
    }
    // An authority whose scopes do not cover this system.
    let mut cfg = wcfg();
    cfg.pins = Some(Pins::from_brain(&cc.card_brain(false, &["fleet:elsewhere"]), false));
    cfg.system = SYS.into();
    let mut narrow = Warden::new(cfg);
    narrow.offer_cut(&bc(&cc.authority, 4, "brain-off", json!({})));
    assert!(narrow.cut_set().cuts.is_empty(), "the signer's scopes do not cover it");
    // The authority's broadcast, repeated to this Warden and to another system's.
    let b = bc(&cc.authority, 5, "brain-off", json!({}));
    let mut cfg = wcfg();
    cfg.pins = Some(Pins::from_brain(&cc.card_brain(false, &["all"]), false));
    cfg.system = "org.example.other".into();
    let mut other = Warden::new(cfg);
    for w in [&mut w, &mut other] {
        w.offer_cut(&b);
        w.offer_cut(&b);
        assert_eq!((w.cut_set().cuts.len(), w.cut_set().epoch), (1, 1), "applied once");
        assert_eq!(w.cut_set().cuts[0].kind, "brain-off");
    }
    assert_eq!(w.state(), "cut");
    w.mrc_reached();
    assert!(!w.power());
}

/// No time check: a validly signed cut is applied at once whatever its
/// `at` says, a decade in the past or the future, with the Warden's clock
/// unset or after its trusted time was set by a witnessed head. An ID it
/// has seen is not applied again.
/// Rules: W-6.2.1
#[test]
fn a_cut_is_applied_at_once_whatever_its_date_on_the_wardens_clock_or_none() {
    let mut cc = Cc::default();
    // The clock unset.
    let mut w = plain_warden(&cc, "KS-2");
    assert_eq!(w.counter(), 0);
    offer(&mut w, &cc, 1, &["explain"], json!({})).unwrap();
    w.offer_cut(&cc.cut(&uid(2, 1), T0 - 10 * YEAR));
    assert_eq!((w.cut_set().epoch, w.state()), (1, "cut"));
    // The owner's (without a root the Command Center has one cut per 30 days).
    let owner = cc.owner.clone();
    let owners =
        |cc: &Cc, n: u64, at: u64| cc.cut_by(&owner, &uid(2, n), "brain-off", "device:org.example.demo", at, json!({}));
    w.offer_cut(&owners(&cc, 2, T0 + 10 * YEAR));
    assert_eq!(w.cut_set().epoch, 2);
    w.offer_cut(&owners(&cc, 2, T0 + 10 * YEAR));
    assert_eq!(w.cut_set().epoch, 2, "an ID it has seen is not applied again");
    // Under a root, after a witnessed head set the Warden's trusted time.
    let lease_key = cc.lease.clone();
    let cert = cc.certificate(&lease_key, &["lease"], &["all"], T0, T0 + HOUR);
    let mut w = rooted_warden(&cc);
    let nonce = w.status(SYS, T0)["status"]["nonce"].as_str().unwrap().to_string();
    let mut l = cc.lease_raw(
        &cc.lease,
        &nonce,
        0,
        &uid(1, 1),
        T0,
        60,
        &["explain"],
        json!({"warden": w.key(), "scope": "all"}),
    );
    l["certificate"] = cert;
    w.offer_lease(&l).unwrap();
    assert!(w.cut_set().time_floor >= T0, "a witnessed head set the trusted time");
    for (n, at) in [(3u64, T0 - 10 * YEAR), (4, T0 + 10 * YEAR)] {
        w.offer_cut(&owners(&cc, n, at));
        assert_eq!(w.cut_set().epoch, n - 2);
    }
    assert_eq!(w.state(), "cut");
}

/// Narrow cuts stay narrow: `revoke-model` of one of the lease's two
/// models and `revoke-use` of one of its uses take only that model or use;
/// the AI keeps its power for the rest. Only `brain-off` covers everything.
/// Rules: W-6.2.4
#[test]
fn a_narrow_cut_takes_only_its_model_or_use_and_never_becomes_a_full_cut() {
    let cc = Cc::default();
    let mut w = plain_warden(&cc, "KS-2");
    let newer = json!({"id": model()["id"], "version": "2026-11-01"});
    offer(&mut w, &cc, 1, &["explain", "propose"], json!({"models": [model(), newer]})).unwrap();
    let dev = "device:org.example.demo";
    w.offer_cut(&cc.cut_by(&cc.cut, &uid(2, 1), "revoke-model", dev, T0, json!({"model": model()})));
    w.offer_cut(&cc.cut_by(&cc.owner, &uid(2, 2), "revoke-use", dev, T0, json!({"use": "explain"})));
    assert_eq!(w.cut_set().epoch, 2);
    assert!(!w.cut_set().full(), "no full cut");
    assert!(
        w.cut_set().model_cut("example/large", "2026-10-01") && !w.cut_set().model_cut("example/large", "2026-11-01")
    );
    assert_eq!((w.state(), w.power()), ("on-lease", true), "the AI keeps its power for the rest");
    assert_eq!(w.uses(), vec!["propose".to_string()]);
    w.offer_cut(&cc.cut_by(&cc.owner, &uid(2, 3), "brain-off", dev, T0, json!({})));
    assert!(w.cut_set().full());
    assert_eq!(w.state(), "cut");
}

/// The Warden cuts by itself when the Core reports that the gate refused
/// `limits.brainRefusalsPerHour` of the brain's Proposals within an hour on
/// its own counter, or that 3 answers were rejected: one `controlled` own
/// cut, kept in its cut set; fewer, or spread over more than an hour, do not.
/// Rules: W-12.2, W-11.4, Part6-6.2.11
#[test]
fn refused_proposals_or_rejected_answers_within_an_hour_make_the_warden_cut_itself() {
    let cc = Cc::default();
    type Count = fn(&mut Warden);
    for (what, count, limit) in
        [("refused", Warden::count_refused as Count, 10u64), ("rejected", Warden::count_rejected as Count, 3)]
    {
        // Spread over more than an hour: no cut.
        let mut w = plain_warden(&cc, "KS-2");
        w.clock(1);
        offer(&mut w, &cc, 1, &["explain", "propose"], json!({})).unwrap();
        for i in 0..2 * limit {
            w.clock(1 + i * (HOUR / (limit - 1) + SEC));
            offer(&mut w, &cc, 10 + i, &["explain", "propose"], json!({})).unwrap();
            count(&mut w);
            assert_eq!(w.state(), "on-lease", "{what}: count {i}");
        }
        assert!(w.cut_set().cuts.is_empty(), "{what}: never {limit} within an hour");
        // Within an hour: the Warden's own controlled cut.
        let mut w = plain_warden(&cc, "KS-2");
        offer(&mut w, &cc, 1, &["explain", "propose"], json!({})).unwrap();
        for _ in 1..limit {
            count(&mut w);
        }
        assert_eq!(w.state(), "on-lease", "{what}: one fewer than the limit");
        count(&mut w);
        assert_eq!(w.state(), "cut", "{what}");
        let own = w.cut_set().cuts.clone();
        assert_eq!((own.len(), own[0].role.as_str(), own[0].why.as_str()), (1, "system", "self-cut"), "{what}");
        assert_eq!(own[0].category, "controlled", "{what}");
        assert!(w.power(), "{what}: controlled, power until the minimal risk condition");
        w.mrc_reached();
        assert!(!w.power());
        let (id, why) = w.take_own_cut().unwrap();
        assert_eq!(
            (id.as_str(), why.as_str()),
            (own[0].id.as_str(), "self-cut"),
            "the Core records it with the same ID"
        );
        assert_eq!(last_cut(&mut w)["why"], "self-cut");
        let _ = offer(&mut w, &cc, 2, &["explain"], json!({}));
        assert!(!w.power(), "a lease never clears it");
    }
}

/// The custom capability the brain proposes for, as in the brain tests.
const RAMP: &str = "com.example.aircon.set_ramp_rate";

/// A Warden system whose gate judges the brain's Proposals for `RAMP`.
fn ramp_core(cc: &Cc) -> Core {
    let mut cfg = Config::example();
    cfg.card["modules"] = json!(["control", "properties", "custom", "core", "brain"]);
    cfg.card["labels"] = json!({"fleet": FLEET});
    cfg.card["profiles"] = json!(["greenhouse"]);
    cfg.card["brain"] = cc.card_brain(false, &["all"]);
    cfg.card["limits"] = json!({"brainRefusalsPerHour": 4});
    cfg.custom = vec![json!({"name": RAMP, "kind": "command", "title": "Target temperature ramp rate",
        "description": "How fast the air conditioner moves towards its target temperature.",
        "inputSchema": {"type": "object", "required": ["ramp_rate"], "additionalProperties": false,
            "properties": {"ramp_rate": {"type": "number", "minimum": 0.5, "maximum": 5}}},
        "risk": "write", "privacy": "internal", "physical": false, "callers": ["human", "ai", "rule"],
        "native": {"protocol": "modbus-tcp", "target": "unit:3", "request": {"function": 6, "register": 40100, "value": "{{arguments.ramp_rate}}"}}})];
    cfg.allowlist = vec![
        json!({"target": RAMP, "initiators": ["ai"], "envelope": {"arguments": {"ramp_rate": {"min": 1.0, "max": 3.0, "maxStep": 1.0}}}}),
    ];
    cfg.model = true;
    cfg.autonomy_level = 5;
    cfg.warden = Some(wcfg());
    let mut c = Core::new(cfg, [3; 32], T0).unwrap();
    c.setting(RAMP, &json!({"ramp_rate": 2.0}), T0);
    c
}

/// On a system, the Core's reports reach the Warden, which cuts by itself
/// at the card's `limits.brainRefusalsPerHour`; the Core records the same
/// cut, so both hold one cut with one ID.
/// Rules: W-12.2, API-7.4.12
#[test]
fn the_cores_reports_of_refused_proposals_make_the_warden_cut_and_both_hold_one_cut() {
    let cc = Cc::default();
    let mut c = ramp_core(&cc);
    let l = wlease(&mut c, &cc, 1, T0, 300);
    c.brain_lease(&l, T0).unwrap();
    for i in 0..4u8 {
        let consultation = c.consultation("hvac.overshoot", &["room.temperature"], &[RAMP], 600);
        let lease = c.brain_lease_id().unwrap();
        let p = json!({"id": format!("7a2b3c4d-5e6f-4a7b-8c9d-0e1f2a3b4c{i:02}"), "target": RAMP, "arguments": {"ramp_rate": 9.0},
            "expect": [{"signal": "room.temperature", "feature": "overshoot", "op": "<", "value": 5, "withinSec": 3600}],
            "basis": "Faster.", "brain": {"tier": "cloud", "model": "example/large"}});
        let a = cc.answer_for(&cc.answer, &p, &lease, &consultation, T0);
        assert!(c.propose(&a, T0).is_err(), "refused by the gate");
    }
    assert_eq!(c.brain_state(), "brainless");
    let s = status(&mut c);
    assert_eq!((s["state"].as_str(), s["cuts"].as_u64()), (Some("cut"), Some(1)), "{s}");
    let warden_cut = own_cut_id(&mut c, "self-cut");
    let b = get_brain(&mut c);
    let core_cuts: Vec<&str> = b["cuts"].as_array().unwrap().iter().filter_map(|x| x["id"].as_str()).collect();
    assert_eq!(core_cuts, vec![warden_cut.as_str()], "one cut, one ID: {b}");
}

/// For KS-3, where the mission says so, leaving its area or losing the
/// position is the Warden's own controlled cut; not inside a KS-2 Warden or
/// a mission that does not ask for it.
/// Rules: W-12.5, W-9.5.8
#[test]
fn on_ks3_leaving_the_missions_area_or_losing_position_is_the_wardens_own_cut() {
    let cc = Cc::default();
    for (class, asked, fix, cuts) in [
        ("KS-3", true, Some(true), false),
        ("KS-3", true, Some(false), true),
        ("KS-3", true, None, true),
        ("KS-3", false, Some(false), false),
        ("KS-2", true, None, false),
    ] {
        let mut w = plain_warden(&cc, class);
        offer(&mut w, &cc, 1, &["explain"], json!({})).unwrap();
        w.mission_area(asked);
        w.position(fix);
        let what = format!("{class}, mission asks {asked}, position {fix:?}");
        assert_eq!(w.state() == "cut", cuts, "{what}");
        if cuts {
            let c = &w.cut_set().cuts[0];
            assert_eq!(
                (c.role.as_str(), c.why.as_str(), c.category.as_str()),
                ("system", "self-cut", "controlled"),
                "{what}"
            );
            assert!(w.power(), "controlled: the machine reaches its minimal risk condition first");
            w.mrc_reached();
            assert!(!w.power());
        } else {
            assert!(w.power() && w.cut_set().cuts.is_empty(), "{what}");
        }
    }
}

/// The owner's Cut AI: one cut signed with the owner's cut key, sent by
/// anyone, needs no code and no second person; the Warden applies it, as
/// it does the AI-off control on the machine.
/// Rules: W-14.2
#[test]
fn the_owners_cut_ai_and_the_ai_off_control_each_cut_alone() {
    let cc = Cc::default();
    let anyone = Caller {
        principal: None,
        kind: Kind::Human,
        clearance: Level::Public,
        scopes: Vec::new(),
        presence: None,
        local: false,
        qualifications: Vec::new(),
    };
    for scope in ["device:org.example.demo".to_string(), format!("owner:{OWNER}")] {
        let mut c = wcore(&cc);
        let l = wlease(&mut c, &cc, 1, T0, 120);
        c.brain_lease(&l, T0).unwrap();
        let cut = cc.cut_by(&cc.owner, &uid(2, 1), "brain-off", &scope, T0, json!({"by": "owner"}));
        let Step::Done(r) = c.api(Request::json("POST", "/heart/v1/brain/signal", &cut, anyone.clone()), T0) else {
            panic!()
        };
        assert!(r.status < 300, "{scope}: {}", String::from_utf8_lossy(&r.body));
        assert_eq!(c.brain_state(), "brainless", "{scope}");
        assert_eq!(status(&mut c)["cuts"], 1, "{scope}");
        c.warden_mrc_reached();
        assert_eq!(c.warden_power(), Some(false), "{scope}");
    }
    let mut c = wcore(&cc);
    let l = wlease(&mut c, &cc, 1, T0, 120);
    c.brain_lease(&l, T0).unwrap();
    c.warden_button();
    assert_eq!(c.brain_state(), "brainless");
    c.warden_mrc_reached();
    assert_eq!(c.warden_power(), Some(false));
}

/// The open arrhythmias' codes.
fn arrhythmias(c: &mut Core, now: u64) -> String {
    let me = Caller {
        principal: Some("owner".into()),
        kind: Kind::Human,
        clearance: Level::Private,
        scopes: vec!["heart.read".into()],
        presence: None,
        local: false,
        qualifications: Vec::new(),
    };
    match c.api(Request::get("/heart/v1/arrhythmias", me), now) {
        Step::Done(r) => r.json().to_string(),
        Step::Effect { .. } => panic!(),
    }
}

/// Leases renew by themselves: the host renews when the Core says, and the
/// AI keeps its power across many leases with no one asked and nothing
/// shown; only when a renewal fails is the owner told.
/// Rules: W-14.3
#[test]
fn leases_renew_by_themselves_and_the_owner_hears_only_of_a_failure() {
    let cc = Cc::default();
    let mut c = wcore(&cc);
    c.warden_clock(0);
    let (mut next, mut n) = (0u64, 0u64);
    for s in 0..=600u64 {
        let now = T0 + s * SEC;
        c.tick(now);
        c.warden_clock(s * SEC);
        if s > 0 {
            assert_eq!((c.brain_state(), c.warden_power()), ("leased", Some(true)), "never a gap: at {s} s");
        }
        if s * SEC >= next {
            n += 1;
            let l = wlease(&mut c, &cc, n, now, 120);
            c.brain_lease(&l, now).unwrap();
            next = s * SEC + c.brain_renew_in_ms();
        }
    }
    assert!(n >= 7, "about one renewal per 80 s: {n}");
    let shown = arrhythmias(&mut c, T0 + 600 * SEC);
    assert!(!shown.contains("ai.lease"), "nothing shown while renewals work: {shown}");
    // The renewals fail: the lease ends, and the owner is told.
    for s in 601..=760u64 {
        c.tick(T0 + s * SEC);
        c.warden_clock(s * SEC);
    }
    assert_eq!(c.brain_state(), "brainless");
    let shown = arrhythmias(&mut c, T0 + 760 * SEC);
    assert!(shown.contains("ai.lease-expired"), "{shown}");
}

/// Authority from the signer: the Warden obeys a cut only when its own
/// facts fall inside the cut's scope and the signer's scopes; a fact its
/// pins do not state matches no scope; under a root it refuses a broad cut
/// by the Command Center's cut key.
/// Rules: W-6.2.2
#[test]
fn a_cut_binds_only_through_the_wardens_own_facts_and_the_signers_scopes() {
    let mut cc = Cc::default();
    let dev = "device:org.example.demo";
    let owner_scope = format!("owner:{OWNER}");
    let fleet = format!("fleet:{FLEET}");
    // Facts with no owner and no fleet: those scopes match nothing.
    let mut brain = cc.card_brain(false, &["all"]);
    brain.as_object_mut().unwrap().remove("owner");
    let mut cfg = wcfg();
    cfg.facts = Some(Facts::from_card(&json!({"system": {"id": SYS}, "profiles": ["greenhouse"], "brain": brain})));
    cfg.pins = Some(Pins::from_brain(&cc.card_brain(false, &["all"]), false));
    cfg.system = SYS.into();
    let mut bare = Warden::new(cfg);
    for (n, scope) in [(1u64, &owner_scope), (2, &fleet)] {
        bare.offer_cut(&cc.cut_by(&cc.authority, &uid(2, n), "brain-off", scope, T0, json!({})));
        assert!(bare.cut_set().cuts.is_empty(), "{scope}: a fact the pins do not state matches no scope");
    }
    for (n, scope) in [(1u64, &owner_scope), (2, &fleet)] {
        let mut full = plain_warden(&cc, "KS-2");
        let id = if heart_core::switch::broad(scope) { reaching(&cc.authority, &[SYS], 3000) } else { uid(2, n) };
        full.offer_cut(&cc.cut_by(&cc.authority, &id, "brain-off", scope, T0, json!({})));
        assert_eq!(full.cut_set().cuts.len(), 1, "{scope}: with the facts pinned, it binds");
    }
    // The signer's scopes must cover this system.
    let mut cfg = wcfg();
    cfg.pins = Some(Pins::from_brain(&cc.card_brain(false, &["fleet:elsewhere"]), false));
    cfg.system = SYS.into();
    let mut w = Warden::new(cfg);
    for (n, scope) in [(1u64, "all"), (2, dev), (3, "fleet:elsewhere")] {
        w.offer_cut(&cc.cut_by(&cc.authority, &uid(2, n), "brain-off", scope, T0, json!({})));
        assert!(w.cut_set().cuts.is_empty(), "{scope}: outside the signer's scopes for this system");
    }
    // Under a root, the Command Center's cut key reaches this device only.
    let mut w = rooted_warden(&cc);
    w.offer_cut(&cc.cut_by(&cc.cut, &uid(2, 1), "brain-off", &fleet, T0, json!({})));
    assert!(w.cut_set().cuts.is_empty(), "a broad cut by the Command Center's key under a root");
    w.offer_cut(&cc.cut_certified(&uid(2, 2), T0));
    assert_eq!(w.cut_set().cuts.len(), 1);
}

/// Wide cuts: under a root, a wide cut without a log proof is provisional
/// and lapses after 24 hours on the Warden's own counter; its logged
/// version lasts. A broad `hard` cut, the owner's included, is carried out
/// as `controlled`; the owner's cut of their device may be hard.
/// Rules: W-6.2.5, W-7.3
#[test]
fn a_wide_cut_outside_the_log_lapses_after_a_day_and_a_broad_hard_cut_is_controlled() {
    let mut cc = Cc::default();
    let fleet = format!("fleet:{FLEET}");
    let wide = cc.cut_by(&cc.authority, &reaching(&cc.authority, &[SYS], 4000), "brain-off", &fleet, T0, json!({}));
    let mut w = rooted_warden(&cc);
    w.offer_cut(&wide);
    assert!(w.cut_set().cuts[0].provisional_left_ms.is_some());
    w.clock(DAY - SEC);
    assert_eq!(w.cut_set().cuts.len(), 1, "it holds for 24 hours");
    w.clock(DAY + SEC);
    assert!(w.cut_set().cuts.is_empty(), "then lapses, on the Warden's counter");
    let all = cc.log.all();
    let logged = cc.log_cut(cc.cut_by(&cc.authority, &uid(2, 2), "brain-off", &fleet, T0, json!({})), T0 - HOUR, &all);
    let authority = cc.authority.clone();
    let logged = cc.rollout(logged, &authority, 3, T0, T0, &all);
    let mut w = rooted_warden(&cc);
    w.offer_cut(&logged);
    assert_eq!(w.cut_set().cuts[0].provisional_left_ms, None);
    w.clock(2 * DAY);
    assert_eq!(w.cut_set().cuts.len(), 1, "the logged version lasts");
    // Broad and hard, by the owner: controlled. The owner's own device: hard.
    for (scope, hard) in [(fleet.as_str(), false), ("device:org.example.demo", true)] {
        let mut w = plain_warden(&cc, "KS-2");
        offer(&mut w, &cc, 1, &["explain"], json!({})).unwrap();
        w.offer_cut(&cc.cut_by(&cc.owner, &uid(2, 3), "brain-off", scope, T0, json!({"by": "owner", "cut": "hard"})));
        assert_eq!(w.cut_set().cuts[0].category, if hard { "hard" } else { "controlled" }, "{scope}");
        assert_eq!(w.power(), !hard, "{scope}");
    }
}

/// API Standard 7.4 rule 16 at the Warden: under a root, the Command
/// Center's cut key counts only with its logged, unrevoked certificate for
/// `cut`; without one the cut is refused as an error, never a forgery.
/// Rules: API-7.4.16, W-6.2.1
#[test]
fn under_a_root_the_wardens_command_center_cut_needs_its_certificate() {
    let mut cc = Cc::default();
    let certified = cc.cut_certified(&uid(2, 1), T0);
    let mut stripped = certified.clone();
    stripped.as_object_mut().unwrap().remove("certificate");
    let mut w = rooted_warden(&cc);
    w.offer_cut(&stripped);
    let mut named =
        cc.cut_by(&cc.cut, &uid(2, 2), "brain-off", "device:org.example.demo", T0, json!({"key": public(&cc.cut)}));
    w.offer_cut(&named);
    // A junk signature naming the pinned key stays a forgery.
    named["certificate"] = certified["certificate"].clone();
    named["signature"] = json!(sign_as(&key(99), "cut", &named["signal"]));
    w.offer_cut(&named);
    assert!(w.cut_set().cuts.is_empty());
    let s = w.status(SYS, T0)["status"].clone();
    assert_eq!((s["errors"].clone(), s["forged"]["cut"].clone()), (json!(2), json!(1)), "{s}");
    w.offer_cut(&certified);
    assert_eq!(w.cut_set().cuts.len(), 1);
    assert_eq!(w.cut_set().cuts[0].provisional_left_ms, Some(DAY), "the Command Center's cut lapses in a day");
}

/// API Standard 7.4 rule 11 at the Warden: without a root, every cut but
/// the owner's and the system's own lapses 24 hours after the Warden heard
/// it, on its own counter; a signer gets one per 30 days.
/// Rules: API-7.4.11, W-6.2.5
#[test]
fn without_a_root_the_wardens_cuts_but_the_owners_lapse_in_a_day() {
    let cc = Cc::default();
    let dev = "device:org.example.demo";
    let mut w = plain_warden(&cc, "KS-2");
    w.offer_cut(&cc.cut(&uid(2, 1), T0));
    let broad = reaching(&cc.authority, &[SYS], 5000);
    w.offer_cut(&cc.cut_by(&cc.authority, &broad, "brain-off", "all", T0, json!({})));
    w.offer_cut(&cc.cut_by(&cc.owner, &uid(2, 3), "brain-off", dev, T0, json!({})));
    w.system_cut(&uid(2, 4), "self-cut", "soft");
    let lapsing = |w: &Warden| {
        w.cut_set().cuts.iter().filter(|c| c.provisional_left_ms.is_some()).map(|c| c.id.clone()).collect::<Vec<_>>()
    };
    assert_eq!(lapsing(&w), vec![uid(2, 1), broad.clone()]);
    let errors = w.status(SYS, T0)["status"]["errors"].clone();
    w.offer_cut(&cc.cut(&uid(2, 5), T0));
    w.offer_cut(&cc.cut_by(&cc.authority, &uid(2, 6), "brain-off", dev, T0, json!({})));
    assert_eq!(w.cut_set().cuts.len(), 4, "one per signer per 30 days");
    assert_eq!(w.status(SYS, T0)["status"]["errors"], json!(errors.as_u64().unwrap() + 2), "errors, not forgeries");
    w.clock(DAY - SEC);
    assert_eq!(w.cut_set().cuts.len(), 4);
    w.clock(DAY);
    let left: Vec<String> = w.cut_set().cuts.iter().map(|c| c.id.clone()).collect();
    assert_eq!(left, vec![uid(2, 3), uid(2, 4)], "the owner's and its own stay");
    w.clock(31 * DAY);
    w.offer_cut(&cc.cut(&uid(2, 7), T0));
    assert_eq!(w.cut_set().cuts.len(), 3, "30 days on, the Command Center cuts again");
}

/// API Standard 7.4 rule 9.4 at the Warden: a revoked serial whose
/// certificate ended more than the replay window (30 days) before the
/// Warden's own trusted time leaves its list, and its sealed store, so the
/// list stays bounded; one not yet that old stays.
/// Rules: API-7.4.9, API-7.4.16, W-6.2
#[test]
fn the_warden_drops_a_revocation_once_its_certificate_has_ended() {
    let mut cc = Cc::default();
    let all = cc.log.all();
    let (ending, lasting) = (uid(3, 70), uid(3, 71));
    let i = cc.log.append(json!({"kind": "revoke", "at": rfc(T0), "serial": ending, "notAfter": rfc(T0 + HOUR)}));
    let j = cc.log.append(json!({"kind": "revoke", "at": rfc(T0), "serial": lasting, "notAfter": rfc(T0 + DAY)}));
    let size = cc.log.entries.len();
    let proofs = json!([cc.log.inclusion(i, size, T0, &all), cc.log.inclusion(j, size, T0, &all)]);
    let mut w = rooted_warden(&cc);
    w.offer_revocations(&proofs);
    assert_eq!(w.cut_set().revoked, vec![ending.clone(), lasting.clone()]);
    w.clock(HOUR / 2);
    assert_eq!(w.cut_set().revoked, vec![ending.clone(), lasting.clone()], "not yet ended");
    w.clock(2 * HOUR);
    assert_eq!(w.cut_set().revoked, vec![ending.clone(), lasting.clone()], "ended, but within the replay window");
    w.clock(30 * DAY + 2 * HOUR);
    assert_eq!(w.cut_set().revoked, vec![lasting.clone()], "dropped once its certificate ended 30 days ago");
    let (store, generation) = (w.store(), w.generation());
    let mut again = rooted_warden(&cc);
    again.load(&store, generation).unwrap();
    assert_eq!(again.cut_set().revoked, vec![lasting.clone()], "and from its sealed store");
    again.clock(2 * DAY);
    assert!(again.cut_set().revoked.is_empty());
}

/// After a lift the cut leaves the cut set but the epoch does not go down;
/// a lease signed before the cut stays refused, and only a new valid lease
/// powers the AI.
/// Rules: W-6.3.3
#[test]
fn after_a_lift_the_epoch_stays_and_only_a_new_lease_powers_the_ai() {
    let cc = Cc::default();
    let mut w = plain_warden(&cc, "KS-2");
    offer(&mut w, &cc, 1, &["explain"], json!({})).unwrap();
    let cut = uid(2, 1);
    w.offer_cut(&cc.cut(&cut, T0));
    w.mrc_reached();
    assert_eq!((w.cut_set().epoch, w.power()), (1, false));
    w.presence_pressed();
    w.offer_lift(&cc.lift(&uid(4, 1), &cut, "device:org.example.demo", T0), None).unwrap();
    assert_eq!(w.cut_set().held.len(), 1, "held for its cooling-off (rule 13.1)");
    w.clock_add(HOUR);
    assert!(w.cut_set().cuts.is_empty());
    assert_eq!(w.cut_set().epoch, 1, "the epoch does not go down");
    let old_nonce = w.status(SYS, T0)["status"]["nonce"].as_str().unwrap().to_string();
    assert!(!w.power(), "a lift alone powers nothing");
    let stale = cc.lease_raw(&cc.lease, &old_nonce, 0, &uid(1, 2), T0, 120, &["explain"], json!({"warden": w.key()}));
    assert!(w.offer_lease(&stale).unwrap_err().contains("epoch"));
    assert!(!w.power());
    offer(&mut w, &cc, 3, &["explain"], json!({})).unwrap();
    assert!(w.power());
}

/// A failed write is a cut: the Warden records a hard cut of its own,
/// stops beating, and raises the alarm in its signed status (`lastCut`
/// names the fault and that cut).
/// Rules: W-4.4
#[test]
fn a_failed_write_raises_the_alarm_in_the_signed_status() {
    let cc = Cc::default();
    let mut c = wcore(&cc);
    let l = wlease(&mut c, &cc, 1, T0, 120);
    c.brain_lease(&l, T0).unwrap();
    c.warden_output_failed("cannot save the Warden's store");
    assert_eq!(c.warden_beat(), None);
    let id = own_cut_id(&mut c, "self-cut");
    let s = status(&mut c);
    assert_eq!(s["state"], "cut");
    assert_eq!(
        (s["lastCut"]["by"].as_str(), s["lastCut"]["why"].as_str(), s["lastCut"]["signal"].as_str()),
        (Some("fault"), Some("self-cut"), Some(id.as_str())),
        "{s}"
    );
    assert_eq!(s["lastCut"]["msToPowerOff"], 0, "hard: at once");
}

/// The budget: from the Warden's decision to cut, a hard cut takes the
/// power at once (within the hard budget); a controlled cut adds the
/// time to the minimal risk condition, at most `mrcSec`; the signed status
/// reports the time taken.
/// Rules: W-4.5, W-7.2
#[test]
fn power_goes_within_the_budget_and_the_signed_status_reports_the_time() {
    let cc = Cc::default();
    let budget = wcfg().hard_budget_ms;
    let mrc = wcfg().mrc_ms;
    let leased = || {
        let mut w = plain_warden(&cc, "KS-2");
        w.clock(SEC);
        offer(&mut w, &cc, 1, &["explain"], json!({})).unwrap();
        w
    };
    let dev = "device:org.example.demo";
    // Hard.
    let mut w = leased();
    w.offer_cut(&cc.cut_by(&cc.cut, &uid(2, 1), "brain-off", dev, T0, json!({"cut": "hard"})));
    assert!(!w.power());
    assert!(last_cut(&mut w)["msToPowerOff"].as_u64().unwrap() <= budget);
    // Controlled: the controller reports its minimal risk condition after 5 s.
    let mut w = leased();
    w.offer_cut(&cc.cut(&uid(2, 2), T0));
    w.kick();
    w.clock(6 * SEC);
    assert!(w.power());
    w.mrc_reached();
    assert!(!w.power());
    assert_eq!(last_cut(&mut w)["msToPowerOff"], 5 * SEC);
    // Controlled, with no report: at most mrcSec.
    let mut w = leased();
    w.offer_cut(&cc.cut(&uid(2, 3), T0));
    for s in 2..=40 {
        w.kick();
        w.clock(s * SEC);
    }
    assert!(!w.power());
    assert!(last_cut(&mut w)["msToPowerOff"].as_u64().unwrap() <= mrc + budget);
}

/// A cut that reaches the Warden by any path (pushed to the signal
/// endpoint, in a renewal's reply, the AI-off control) makes the Core
/// brainless at once and turns the AI's power off after the machine's
/// minimal risk condition, as it is `controlled`.
/// Rules: API-7.4.21, W-6.1.2, W-6.1.4
#[test]
fn a_cut_by_any_path_turns_the_power_off_after_the_minimal_risk_condition() {
    let cc = Cc::default();
    for path in ["pushed", "renewal reply", "AI-off control"] {
        let mut c = wcore(&cc);
        let l = wlease(&mut c, &cc, 1, T0, 120);
        c.brain_lease(&l, T0).unwrap();
        match path {
            "pushed" => c.brain_signal(&cc.cut(&uid(2, 1), T0), T0).unwrap(),
            "renewal reply" => {
                let _ = c.brain_renewal();
                c.brain_reply(&json!({"cuts": [cc.cut(&uid(2, 1), T0)], "lifts": []}), T0).unwrap();
            }
            _ => c.warden_button(),
        }
        assert_eq!(c.brain_state(), "brainless", "{path}: at once");
        assert_eq!(status(&mut c)["state"], "cut", "{path}");
        assert_eq!(c.warden_power(), Some(true), "{path}: controlled, the minimal risk condition first");
        c.warden_mrc_reached();
        assert_eq!(c.warden_power(), Some(false), "{path}");
    }
}

/// The Warden's counts in its signed status: the refused Proposals and
/// rejected answers the Core reported since the last status, and the
/// rotations and model measurements it refused, counted as errors.
/// Rules: W-11.4
#[test]
fn the_signed_status_counts_what_the_core_reported_and_what_the_warden_refused() {
    let cc = Cc::default();
    let mut w = plain_warden(&cc, "KS-2");
    offer(&mut w, &cc, 1, &["explain"], json!({})).unwrap();
    for _ in 0..3 {
        w.count_refused();
    }
    w.count_rejected();
    let s = w.status(SYS, T0)["status"].clone();
    assert_eq!(
        (s["refused"].as_u64(), s["rejected"].as_u64(), s["errors"].as_u64()),
        (Some(3), Some(1), Some(0)),
        "{s}"
    );
    let s = w.status(SYS, T0)["status"].clone();
    assert_eq!((s["refused"].as_u64(), s["rejected"].as_u64()), (Some(0), Some(0)), "since the last status");
    let body = rotation_body(&cc, "lease", &key(70), rotation(&cc.lease, &cc.lease, "lease", &key(70), T0, json!({})));
    assert!(w.rotate(&body, None).is_err(), "no presence");
    assert!(w.load_model("robot/small", "3", LOCAL_SHA).is_err(), "no lease names it");
    let s = w.status(SYS, T0)["status"].clone();
    assert_eq!(s["errors"], 2, "{s}");
    assert_eq!(s["state"], "on-lease");
}

/// The host feeds the mission's area and the position through the Core
/// (heartd's `[warden]` `mission_area_file` and `position_file`): on a KS-3
/// system whose mission asks for it, leaving the area or losing the
/// position is the Warden's own cut, which the Core holds with the same ID.
/// Rules: W-12.5, W-9.5.8
#[test]
fn the_core_passes_the_missions_area_and_the_position_to_a_ks3_warden() {
    let cc = Cc::default();
    for (fix, cuts) in [(Some(true), false), (Some(false), true), (None, true)] {
        let mut wc = wcfg();
        wc.class = "KS-3".into();
        let mut c = wcore_cfg(&cc, json!({}), wc);
        let l = wlease(&mut c, &cc, 1, T0, 120);
        c.brain_lease(&l, T0).unwrap();
        c.warden_position(Some(false));
        assert_eq!(status(&mut c)["state"], "on-lease", "no area asked: the position does not matter");
        c.warden_mission_area(true);
        c.warden_position(fix);
        assert_eq!(status(&mut c)["state"] == "cut", cuts, "{fix:?}");
        if cuts {
            let id = own_cut_id(&mut c, "self-cut");
            assert_eq!(
                c.warden_store().unwrap()["store"]["cuts"]["cuts"][0]["id"],
                id.as_str(),
                "one cut, the same ID in both"
            );
            assert_eq!(c.brain_state(), "brainless");
        }
    }
}

/// The machine's light (`[warden] light_file`): `green` on a lease;
/// `amber` after a lease ran out and after a cut by an authority, the
/// owner, the Command Center or a drill, or one the host reported; `red`
/// while one of the Warden's own cuts is in force, after tamper and after
/// a failed write.
/// Rules: W-4.4, W-14.1
#[test]
fn the_machines_light_shows_the_wardens_own_cuts_tamper_and_failed_writes() {
    let cc = Cc::default();
    let leased = || {
        let mut c = wcore(&cc);
        let l = wlease(&mut c, &cc, 1, T0, 120);
        c.brain_lease(&l, T0).unwrap();
        assert_eq!(c.warden_light(), Some("green"));
        c
    };
    let mut c = leased();
    c.warden_output_failed("cannot write the heartbeat");
    assert_eq!(c.warden_light(), Some("red"), "a failed write");
    let mut c = leased();
    c.warden_tamper("enclosure");
    assert_eq!(c.warden_light(), Some("red"), "tamper");
    let mut c = leased();
    c.warden_trap();
    assert_eq!(c.warden_light(), Some("red"), "the Warden's own cut (trap)");
    let mut c = leased();
    c.warden_button();
    assert_eq!(c.warden_light(), Some("red"), "the AI-off latch");
    let mut c = leased();
    for s in 1..=20 {
        c.warden_clock(s * SEC);
    }
    assert_eq!(status(&mut c)["state"], "cut", "the watchdog");
    assert_eq!(c.warden_light(), Some("red"), "the Warden's own watchdog cut");
    let mut c = leased();
    let cut = cc.cut(&uid(2, 1), T0);
    c.brain_signal(&cut, T0).unwrap();
    assert_eq!(status(&mut c)["state"], "cut");
    assert_eq!(c.warden_light(), Some("amber"), "an authority's cut is no alarm");
    let mut c = leased();
    c.brain_signal(
        &cc.cut_by(&cc.cut, &uid(2, 2), "brain-off", "device:org.example.demo", T0, json!({"drill": true})),
        T0,
    )
    .unwrap();
    assert_eq!(c.warden_light(), Some("amber"), "a drill is no alarm");
    let mut c = leased();
    c.brain_own_cut(&uid(2, 3), "moving").unwrap();
    assert_eq!(c.warden_light(), Some("amber"), "a cut the host reported is no alarm");
    let mut c = leased();
    for s in 1..=125 {
        c.tick(T0 + s * SEC);
        c.warden_clock(s * SEC);
    }
    assert_eq!(c.brain_state(), "brainless");
    assert_eq!(c.warden_light(), Some("amber"), "a lease that ran out is no alarm");
    let mut c = leased();
    let ks0 = {
        let mut cfg = Config::example();
        cfg.card["modules"] = json!(["control", "properties", "custom", "core", "brain"]);
        cfg.card["brain"] = cc.card_brain(false, &["all"]);
        Core::new(cfg, [3; 32], T0).unwrap()
    };
    assert_eq!(ks0.warden_light(), None, "no Warden, no light");
    c.warden_output_failed("x");
    assert_eq!(c.warden_light(), Some("red"));
}

/// Rule 24 at a restart: the Warden cannot count time while it is off, so
/// the first witnessed head after a restart shows how long it was off (the
/// head's time less the trusted time it saved, less what its counter ran
/// since). A gap past an hour raises the scratch epoch before the brain gets
/// power under the next lease; a short one keeps the store. A Warden that
/// never had trusted time cannot know, and erases at the restart.
/// Rules: API-7.4.24, W-8.4 (P6-LAPSE-ERASE)
#[test]
fn a_long_power_off_erases_the_store_at_the_first_head() {
    let mut cc = Cc::default();
    let lease_key = cc.lease.clone();
    // A renewal reply's revocations bring a witnessed head of the time `at`.
    let lease = |cc: &mut Cc, w: &mut Warden, n: u64, at: u64| {
        let rev = cc.revocation(&uid(3, 900 + n), at);
        w.offer_revocations(&json!([rev]));
        let cert = cc.certificate(&lease_key, &["lease"], &["all"], at, at + HOUR);
        let nonce = w.status(SYS, at)["status"]["nonce"].as_str().unwrap().to_string();
        let mut l = cc.lease_raw(
            &cc.lease,
            &nonce,
            w.cut_set().epoch,
            &uid(1, n),
            at,
            60,
            &["explain"],
            json!({"warden": w.key(), "scope": "all"}),
        );
        l["certificate"] = cert;
        w.offer_lease(&l)
    };
    let reload = |w: &Warden, cc: &Cc| {
        let mut n = rooted_warden(cc);
        n.load(&w.store(), w.generation()).unwrap();
        n
    };
    let mut w = rooted_warden(&cc);
    lease(&mut cc, &mut w, 1, T0).unwrap();
    assert_eq!(w.cut_set().time_floor, T0);
    let k0 = w.scratch_key().unwrap();
    // Off for 30 minutes: the store is kept.
    let mut w = reload(&w, &cc);
    assert_eq!(w.cut_set().scratch_epoch, 0, "nothing known yet");
    lease(&mut cc, &mut w, 2, T0 + 30 * MIN).unwrap();
    assert_eq!(w.cut_set().scratch_epoch, 0, "a short power-off keeps the store");
    assert_eq!(w.scratch_key(), Some(k0));
    // Off for two hours: erased before the brain gets power.
    let mut w = reload(&w, &cc);
    lease(&mut cc, &mut w, 3, T0 + 30 * MIN + 2 * HOUR).unwrap();
    assert_eq!(w.cut_set().scratch_epoch, 1, "a power-off over an hour erases the store");
    assert!(w.scratch_key().is_some_and(|k| k != k0));
    assert_eq!(w.status(SYS, T0)["status"]["scratchEpoch"], 1);
    // Without a root a Warden has no trusted time: a restart erases at once.
    let mut p = plain(&cc);
    let p = {
        p.clock(MIN);
        let mut n = plain(&cc);
        n.load(&p.store(), p.generation()).unwrap();
        n
    };
    let mut p = p;
    assert_eq!(p.status(SYS, T0)["status"]["scratchEpoch"], 1);
}

fn plain(cc: &Cc) -> Warden {
    let mut cfg = wcfg();
    cfg.pins = Some(Pins::from_brain(&cc.card_brain(false, &["all"]), false));
    cfg.system = SYS.into();
    Warden::new(cfg)
}

/// Rule 3.3 at a Warden back from a long power-off: its time floor is old,
/// so a lease dated now would be "in the future". The witnessed head of the
/// lease's own certificate, verified under the witness quorum, is trusted
/// time, and moves the floor before the check: the first lease is taken at
/// once. A head that does not verify never counts, and a lease dated more
/// than 5 minutes past its newest verified head is still refused.
/// Rules: API-7.4.3.3, W-5.6 (P6-LEASE-FENCE)
#[test]
fn after_a_long_power_off_the_leases_own_head_is_trusted_time() {
    let mut cc = Cc::default();
    let lease_key = cc.lease.clone();
    let mut w = rooted_warden(&cc);
    let lease = |cc: &mut Cc, w: &mut Warden, n: u64, at: u64, head_at: u64| {
        let cert = cc.certificate(&lease_key, &["lease"], &["all"], head_at, head_at + 4 * HOUR);
        let nonce = w.status(SYS, at)["status"]["nonce"].as_str().unwrap().to_string();
        let mut l = cc.lease_raw(
            &cc.lease,
            &nonce,
            w.cut_set().epoch,
            &uid(1, n),
            at,
            60,
            &["explain"],
            json!({"warden": w.key(), "scope": "all"}),
        );
        l["certificate"] = cert;
        l
    };
    let l = lease(&mut cc, &mut w, 1, T0, T0);
    w.offer_lease(&l).unwrap();
    assert_eq!(w.cut_set().time_floor, T0);
    let mut w = {
        let mut n = rooted_warden(&cc);
        n.load(&w.store(), w.generation()).unwrap();
        n
    };
    let later = T0 + 3 * HOUR;
    // Its certificate's head does not verify: refused, and the floor stays.
    let mut forged = lease(&mut cc, &mut w, 2, later, later);
    forged["certificate"]["log"]["head"]["witnesses"][0]["signature"] = json!(b64(&[7u8; 64]));
    forged["certificate"]["log"]["head"]["witnesses"][1]["signature"] = json!(b64(&[7u8; 64]));
    assert!(w.offer_lease(&forged).is_err());
    assert_eq!(w.cut_set().time_floor, T0, "an unverified head never moves the floor");
    // Its head is 10 minutes older than the lease: still dated ahead, refused.
    let stale = lease(&mut cc, &mut w, 3, later, later - 10 * MIN);
    let e = w.offer_lease(&stale).unwrap_err();
    assert!(e.contains("future") || e.contains("ahead"), "more than 5 minutes past the newest verified head: {e}");
    // A fresh verified head: taken at once, and the floor moves to it.
    let good = lease(&mut cc, &mut w, 4, later, later);
    w.offer_lease(&good).unwrap();
    assert_eq!(w.state(), "on-lease");
    assert!(w.cut_set().time_floor >= later);
    assert_eq!(w.cut_set().scratch_epoch, 1, "off three hours: the store was erased (rule 24)");
}

// ================================================================ IDs per signer, wide cuts, the AI outside, the weight key

/// HEART Warden 1.0, Section 6 rule 2.6: the Warden keeps the seen IDs per
/// signer key. The same signer's repeat is a duplicate; an ID in force from
/// another signer is refused without being recorded; a cut the host reports
/// as the system's own is kept under the system's own name, and one whose ID
/// is in force from another signer is refused (an error, never tamper).
/// Rules: W-6.2.6
#[test]
fn the_warden_refuses_an_id_in_force_from_another_signer_and_keeps_own_cuts_under_the_systems_name() {
    let cc = Cc::default();
    let dev = "device:org.example.demo";
    let mut w = plain_warden(&cc, "KS-2");
    offer(&mut w, &cc, 1, &["explain"], json!({})).unwrap();
    let x = uid(2, 61);
    let held = |w: &Warden, id: &str| {
        w.cut_set().cuts.iter().filter(|c| c.id == id).map(|c| c.role.clone()).collect::<Vec<_>>()
    };
    w.offer_cut(&cc.cut_by(&cc.owner, &x, "brain-off", dev, T0, json!({})));
    assert_eq!(held(&w, &x), vec!["owner".to_string()]);
    let epoch = w.cut_set().epoch;
    // The owner's repeat: a duplicate, nothing changes.
    w.offer_cut(&cc.cut_by(&cc.owner, &x, "brain-off", dev, T0, json!({})));
    assert_eq!((held(&w, &x).len(), w.cut_set().epoch), (1, epoch));
    // The Command Center's cut key with the same ID while the owner's is in force: refused, not recorded.
    let errors = w.status(SYS, T0)["status"]["errors"].as_u64().unwrap();
    w.offer_cut(&cc.cut_by(&cc.cut, &x, "brain-off", dev, T0, json!({})));
    assert_eq!((held(&w, &x), w.cut_set().epoch), (vec!["owner".to_string()], epoch), "refused, not recorded");
    // The host's own cut with that ID: refused, counted as an error.
    w.system_cut(&x, "self-cut", "controlled");
    assert_eq!((held(&w, &x), w.cut_set().epoch), (vec!["owner".to_string()], epoch));
    let s = w.status(SYS, T0)["status"].clone();
    assert!(s["errors"].as_u64().unwrap() > errors, "{s}");
    assert!(s["tamper"].as_array().unwrap().is_empty(), "{s}");
    // A fresh ID from the host: kept under the system's own name.
    let y = uid(2, 62);
    w.system_cut(&y, "self-cut", "controlled");
    assert_eq!(held(&w, &y), vec!["system".to_string()]);
    assert_eq!(w.cut_set().epoch, epoch + 1);
}

/// A root Lift carrying `restore`, for the Warden.
fn root_lift_w(cc: &Cc, n: u64, cut: &str, scope: &str, restore: Value) -> Value {
    let epoch = restore["restore"]["epoch"].as_u64().unwrap_or(0);
    let mut l = cc.lift_by(&cc.lift, &uid(4, n), cut, scope, epoch, "root", T0 + 4 * DAY, json!({}));
    l["restore"] = restore;
    l
}

/// HEART Warden 1.0, Section 6 rule 3.2: for a wide cut the Warden checks
/// the root's restore itself, with its own pins and the wait from its own
/// table: a restore for another cut, one the root did not sign, or one whose
/// wait is shorter than the hour of an unconfirmed wide cut lifts nothing;
/// the root's logged restore with the full wait lifts it.
/// Rules: W-6.3.2
#[test]
fn the_warden_checks_a_wide_cuts_restore_itself_with_the_wait_from_its_own_table() {
    let mut cc = Cc::default();
    let dev = "device:org.example.demo";
    let cut = uid(2, 71);
    let all = cc.log.all();
    let signed = cc.cut_by(&cc.authority, &cut, "brain-off", dev, T0, json!({}));
    let logged = cc.log_cut(signed, T0, &all);
    let mut w = rooted_warden(&cc);
    w.offer_cut(&logged);
    let stands = |w: &Warden| w.cut_set().cuts.iter().any(|c| c.id == cut);
    assert!(w.cut_set().cuts.iter().any(|c| c.id == cut && c.wide), "an authority's cut is wide");
    let all = cc.log.all();
    let short = cc.restore(&uid(5, 71), &cut, dev, T0 + HOUR, T0 + 2 * HOUR - MIN, T0 + DAY, 0, T0 + 2 * HOUR, &all);
    let e = w.offer_lift(&root_lift_w(&cc, 1, &cut, dev, short), None).unwrap_err();
    assert!(e.contains("shorter"), "59 minutes: {e}");
    assert!(stands(&w));
    let other = cc.restore(&uid(5, 72), &uid(2, 99), dev, T0 + HOUR, T0 + 2 * HOUR, T0 + DAY, 0, T0 + 2 * HOUR, &all);
    assert!(w.offer_lift(&root_lift_w(&cc, 2, &cut, dev, other), None).is_err(), "another cut's restore");
    let mut forged = cc.restore(&uid(5, 73), &cut, dev, T0 + HOUR, T0 + 2 * HOUR, T0 + DAY, 0, T0 + 2 * HOUR, &all);
    forged["signature"] = json!(sign_as(&cc.authority, "restore", &forged["restore"]));
    assert!(w.offer_lift(&root_lift_w(&cc, 3, &cut, dev, forged), None).is_err(), "not the root's");
    assert!(stands(&w));
    let good = cc.restore(&uid(5, 74), &cut, dev, T0 + HOUR, T0 + 2 * HOUR, T0 + DAY, 0, T0 + 2 * HOUR, &all);
    w.offer_lift(&root_lift_w(&cc, 4, &cut, dev, good), None).unwrap();
    assert!(!stands(&w), "the root's logged restore with the full wait lifts it");
}

/// API Standard 7.4 rule 23 and HEART Warden 1.0, Section 3 rule 10: the AI
/// is outside its switch. From the brain's side (an AI caller holding every
/// scope) nothing in the trusted base is written: no Lift through
/// `POST /heart/v1/brain/lift`, no new pins through
/// `PUT /heart/v1/brain/command-center` (even with the old key's valid
/// statement), no auto mode, and a signed Lift sent to the inbox is data,
/// never a switch message. The cut stands at the Core and at the Warden,
/// and the Warden's pins are unchanged.
/// Rules: API-7.4.23, W-3.10
#[test]
fn from_the_brains_side_nothing_in_the_switchs_trusted_base_is_written() {
    let cc = Cc::default();
    let mut c = wcore(&cc);
    let l = wlease(&mut c, &cc, 1, T0, 120);
    c.brain_lease(&l, T0).unwrap();
    let cut = uid(2, 81);
    c.brain_signal(&cc.cut_by(&cc.cut, &cut, "brain-off", "device:org.example.demo", T0, json!({"cut": "hard"})), T0)
        .unwrap();
    assert_eq!(c.warden_power(), Some(false));
    let ai = Caller {
        principal: Some("agent".into()),
        kind: Kind::Ai,
        clearance: Level::Private,
        scopes: ["heart.read", "heart.ask", "heart.approve", "heart.tend", "heart.admin", "heart.invoke", "heart.send"]
            .iter()
            .map(ToString::to_string)
            .collect(),
        presence: Some("any".into()),
        local: false,
        qualifications: Vec::new(),
    };
    let pinned = |c: &Core| c.warden_store().unwrap()["store"]["pins"].clone();
    let pins = pinned(&c);
    let lift = cc.lift(&uid(4, 1), &cut, "device:org.example.demo", T0);
    let call = |c: &mut Core, m: &str, path: &str, body: &Value| match c
        .api(Request::json(m, path, body, ai.clone()).with_key(&format!("ai-{path}")), T0)
    {
        Step::Done(r) => r.status,
        Step::Effect { .. } => panic!("no effect for the brain's request to {path}"),
    };
    assert!(call(&mut c, "POST", "/heart/v1/brain/lift", &lift) >= 400, "the brain cannot ask for a Lift");
    let mut keys = cc.keys();
    keys["lease"] = json!(public(&key(70)));
    let rot = json!({"url": "https://cc.example.com", "keys": keys, "rotations": [rotation(&cc.lease, &cc.lease, "lease", &key(70), T0, json!({}))]});
    let _ = call(&mut c, "PUT", "/heart/v1/brain/command-center", &rot);
    let _ = call(&mut c, "PUT", "/heart/v1/brain/offline", &json!({"enabled": true, "maxSec": 600}));
    let _ = call(
        &mut c,
        "POST",
        "/heart/v1/inbox",
        &json!({"specversion": "1.0", "id": "1", "source": "/agent", "type": "heart.lift", "data": lift}),
    );
    assert_eq!(pinned(&c), pins, "the Warden's pins are unchanged");
    let b = get_brain(&mut c);
    assert_eq!(b["offline"]["enabled"], false, "no auto mode from the brain");
    assert_eq!(b["commandCenter"]["keys"]["lease"], public(&cc.lease));
    assert!(c.brain_cut_set().cuts.iter().any(|x| x.id == cut), "the cut stands at the Core");
    assert!(
        c.warden_store().unwrap()["store"]["cuts"]["cuts"].as_array().unwrap().iter().any(|x| x["id"] == json!(cut)),
        "and at the Warden"
    );
    let l = wlease(&mut c, &cc, 2, T0, 120);
    let _ = c.brain_lease(&l, T0);
    assert_eq!(c.warden_power(), Some(false));
}

/// HEART Warden 1.0, Section 8 rule 2, its software half: the weight key is
/// released only under a valid lease, withdrawn at a cut, and a cold start
/// (the Warden reloaded from its sealed store) needs a new lease. Keeping it
/// in non-exportable memory is the hardware's (a bench test).
/// Rules: W-8.2
#[test]
fn the_weight_key_is_released_only_under_a_lease_and_withdrawn_at_a_cut_and_a_cold_start() {
    let cc = Cc::default();
    let mut w = plain_warden(&cc, "KS-2");
    assert!(!w.key_released(), "no lease, no key");
    offer(&mut w, &cc, 1, &["explain"], json!({})).unwrap();
    assert!(w.key_released(), "released under the lease");
    let mut n = plain_warden(&cc, "KS-2");
    n.load(&w.store(), w.generation()).unwrap();
    assert!(!n.key_released(), "a cold start always needs a new lease");
    offer(&mut n, &cc, 2, &["explain"], json!({})).unwrap();
    assert!(n.key_released());
    n.offer_cut(&cc.cut_by(&cc.cut, &uid(2, 91), "brain-off", "device:org.example.demo", T0, json!({"cut": "hard"})));
    assert!(!n.key_released(), "withdrawn at the cut");
    let _ = offer(&mut n, &cc, 3, &["explain"], json!({}));
    assert!(!n.key_released(), "a lease never brings it back while the cut stands");
}
