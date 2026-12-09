//! Module authority: one control holder for a machine that moves (API
//! Standard 13.2 rule 24; Part 6, Section 9.2; Part 9 P6-AUTH-ONE,
//! P6-AUTH-LEASE, P6-AUTH-RECLAIM, P6-AUTH-HANDOVER).
use heart_core::{Caller, Config, Core, Effect, Kind, Level, Request, Step};
use serde_json::{json, Value};

const T0: u64 = 1_794_000_000_000;

fn person(name: &str) -> Caller {
    Caller {
        principal: Some(name.to_string()),
        kind: Kind::Human,
        clearance: Level::Private,
        scopes: ["heart.read", "heart.operate", "heart.invoke", "heart.approve", "heart.tend", "heart.admin"]
            .iter()
            .map(ToString::to_string)
            .collect(),
        presence: None,
        local: false,
        qualifications: Vec::new(),
    }
}

fn at_machine() -> Caller {
    Caller { local: true, ..person("pendant") }
}

fn rules() -> Caller {
    Caller { kind: Kind::Rule, ..person("tending") }
}

fn core_with(modules_authority: bool) -> Core {
    let mut cfg = Config::example();
    if modules_authority {
        let mut m: Vec<Value> = cfg.card["modules"].as_array().cloned().unwrap_or_default();
        m.push(json!("authority"));
        cfg.card["modules"] = json!(m);
    }
    cfg.card["authority"] = json!({"kinds": ["local", "remote", "fleet", "autonomy"],
        "onLinkLoss": {"remote": "hold", "fleet": "stop", "autonomy": "return-home"}});
    cfg.card["limits"] = json!({"minLeaseSec": 0.5, "maxLeaseSec": 30});
    cfg.card["capabilities"] = json!([
        {"name": "beep", "description": "Sound the horn", "inputSchema": {"type": "object"}, "risk": "write",
         "privacy": "internal", "callers": ["human", "rule", "ai", "peer"], "needsAuthority": true},
        {"name": "drive", "description": "Drive to a place", "inputSchema": {"type": "object"}, "risk": "write",
         "privacy": "internal", "callers": ["human", "rule", "ai", "peer"], "physical": true, "needsAuthority": true},
        {"name": "lamp", "description": "Status lamp", "inputSchema": {"type": "object"}, "risk": "write",
         "privacy": "internal", "callers": ["human"]}
    ]);
    Core::new(cfg, [5; 32], T0).unwrap()
}

fn core() -> Core {
    core_with(true)
}

fn done(step: Step) -> heart_core::Response {
    match step {
        Step::Done(r) => r,
        Step::Effect { effect, .. } => panic!("unexpected effect {effect:?}"),
    }
}

static NEXT: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
fn key() -> String {
    format!("auth-key-{:08}", NEXT.fetch_add(1, std::sync::atomic::Ordering::Relaxed))
}

fn post(path: &str, body: Value, caller: Caller) -> Request {
    Request::json("POST", path, &body, caller).with_key(&key())
}

/// A command that needs control says until when it is valid (6.3 rule 7.3).
fn invoke(core: &mut Core, cap: &str, caller: Caller, now: u64) -> Step {
    let mut r = post(&format!("/heart/v1/capabilities/{cap}/invoke"), json!({"arguments": {}}), caller);
    r.valid_until = Some(heart_core::time::rfc3339(now + 5_000));
    core.api(r, now)
}

fn status(step: Step) -> (u16, Value) {
    match step {
        Step::Done(r) => (r.status, r.json()),
        Step::Effect { .. } => (0, Value::Null),
    }
}

fn authority(core: &mut Core, now: u64) -> Value {
    done(core.api(Request::get("/heart/v1/authority", person("viewer")), now)).json()["data"].clone()
}

/// A remote claim, proved in the same request (API Standard 6.3, rule 3).
fn claim_remote(core: &mut Core, who: &str, lease: f64, id: &str, now: u64) -> heart_core::Response {
    let card = done(core.api(Request::get("/heart/v1/card", person(who)), now)).json();
    let args = json!({"kind": "remote", "leaseSec": lease});
    let canon = json!({"system": card["data"]["system"]["id"], "id": id,
        "operation": "POST /heart/v1/authority/claim", "arguments": args, "physical": false});
    let mut me = person(who);
    me.presence = Some(heart_core::brain::digest(&canon));
    let mut body = args;
    body["actionId"] = json!(id);
    done(core.api(post("/heart/v1/authority/claim", body, me), now))
}

/// The authority view in a proved claim's answer: the Action's result (6.3 rule 3).
fn lease_of(data: &Value) -> String {
    let view = if data["result"].is_object() { &data["result"] } else { data };
    view["holder"]["lease"].as_str().unwrap().to_string()
}

const A1: &str = "0f1d2c3b-4a59-4e68-8f7a-0b1c2d3e4f61";
const A2: &str = "0f1d2c3b-4a59-4e68-8f7a-0b1c2d3e4f62";
const A3: &str = "0f1d2c3b-4a59-4e68-8f7a-0b1c2d3e4f63";

#[test]
fn nobody_moves_the_machine_without_control() {
    let mut c = core();
    assert_eq!(authority(&mut c, T0)["state"], "free");
    let (s, b) = status(invoke(&mut c, "beep", person("alice"), T0));
    assert_eq!((s, b["code"].as_str()), (409, Some("not-control-holder")));
    // A capability that needs no control is unaffected.
    assert!(matches!(invoke(&mut c, "lamp", person("alice"), T0), Step::Effect { .. }));
}

#[test]
fn one_holder_only() {
    let mut c = core();
    let r = claim_remote(&mut c, "alice", 5.0, A1, T0);
    assert_eq!(r.status, 200, "{}", String::from_utf8_lossy(&r.body));
    let view = r.json()["data"]["result"].clone();
    assert_eq!((view["state"].as_str(), view["holder"]["kind"].as_str()), (Some("held"), Some("remote")));
    assert!(matches!(
        invoke(&mut c, "beep", person("alice"), T0 + 100),
        Step::Effect { effect: Effect::Handler { .. }, .. }
    ));
    // P6-AUTH-ONE: anyone else is refused before any approval is asked.
    let (s, b) = status(invoke(&mut c, "beep", person("bob"), T0 + 100));
    assert_eq!((s, b["code"].as_str()), (409, Some("not-control-holder")));
    let (s, b) = status(invoke(&mut c, "drive", person("bob"), T0 + 100));
    assert_eq!((s, b["code"].as_str()), (409, Some("not-control-holder")), "no Action waits for approval");
    // A second claim is refused while alice holds control.
    let r = claim_remote(&mut c, "bob", 5.0, A2, T0 + 100);
    assert_eq!((r.status, r.json()["code"].as_str()), (409, Some("conflict")));
    // After a release, alice herself is refused too.
    let lease = lease_of(&view);
    let r = done(c.api(post("/heart/v1/authority/release", json!({"lease": lease}), person("alice")), T0 + 200));
    assert_eq!(r.status, 200);
    let (s, _) = status(invoke(&mut c, "beep", person("alice"), T0 + 300));
    assert_eq!(s, 409);
}

#[test]
fn a_remote_claim_needs_proof_of_presence() {
    let mut c = core();
    let r =
        done(c.api(post("/heart/v1/authority/claim", json!({"kind": "remote", "leaseSec": 1}), person("alice")), T0));
    assert_eq!(r.status, 202, "waits for a person: {}", String::from_utf8_lossy(&r.body));
    assert_eq!(authority(&mut c, T0)["state"], "free");
    // Lease bounds and kinds are checked before anyone is asked.
    let r =
        done(c.api(post("/heart/v1/authority/claim", json!({"kind": "remote", "leaseSec": 0.1}), person("alice")), T0));
    assert_eq!((r.status, r.json()["code"].as_str()), (422, Some("out-of-range")));
    let r = done(c.api(post("/heart/v1/authority/claim", json!({"kind": "local"}), person("alice")), T0));
    assert_eq!((r.status, r.json()["code"].as_str()), (403, Some("capability-not-allowed")));
    let r = done(
        c.api(post("/heart/v1/authority/claim", json!({"kind": "remote", "leaseSec": 1, "x": 1}), person("alice")), T0),
    );
    assert_eq!(r.status, 400);
}

#[test]
fn a_lost_link_runs_the_policy_within_one_lease() {
    let mut c = core();
    let view = claim_remote(&mut c, "alice", 0.5, A1, T0).json()["data"].clone();
    let lease = lease_of(&view);
    // Renewed in time, it holds.
    let r = done(c.api(post("/heart/v1/authority/renew", json!({"lease": lease}), person("alice")), T0 + 400));
    assert_eq!(r.status, 200);
    c.tick(T0 + 800);
    assert!(c.take_link_losses().is_empty());
    // Then the operator's link is lost: no renewal.
    c.tick(T0 + 900);
    let losses = c.take_link_losses();
    assert_eq!(losses.len(), 1);
    assert_eq!((losses[0]["policy"].as_str(), losses[0]["kind"].as_str()), (Some("hold"), Some("remote")));
    assert!(c.take_link_losses().is_empty(), "handed over once");
    let v = authority(&mut c, T0 + 950);
    assert_eq!((v["state"].as_str(), v["lastLoss"]["policy"].as_str()), (Some("free"), Some("hold")));
    let alerts = done(c.api(Request::get("/heart/v1/arrhythmias", person("viewer")), T0 + 950)).json();
    assert!(alerts["items"].as_array().unwrap().iter().any(|a| a["data"]["code"] == "connectivity.control-lost"));
    // P6-AUTH-LEASE: a command delayed in transit is refused.
    let (s, b) = status(invoke(&mut c, "beep", person("alice"), T0 + 1000));
    assert_eq!((s, b["code"].as_str()), (409, Some("not-control-holder")));
    let r = done(c.api(post("/heart/v1/authority/renew", json!({"lease": lease}), person("alice")), T0 + 1000));
    assert_eq!((r.status, r.json()["code"].as_str()), (409, Some("conflict")), "a late renewal does not revive it");
    // A new claim resolves the alert.
    claim_remote(&mut c, "alice", 5.0, A2, T0 + 2000);
    let alerts = done(c.api(Request::get("/heart/v1/arrhythmias", person("viewer")), T0 + 2000)).json();
    assert!(!alerts["items"]
        .as_array()
        .unwrap()
        .iter()
        .any(|a| a["data"]["code"] == "connectivity.control-lost" && a["data"]["status"] != "resolved"));
}

#[test]
fn an_ended_lease_ends_before_the_next_request_even_without_a_tick() {
    let mut c = core();
    claim_remote(&mut c, "alice", 0.5, A1, T0);
    let (s, _) = status(invoke(&mut c, "beep", person("alice"), T0 + 501));
    assert_eq!(s, 409);
    assert_eq!(c.take_link_losses().len(), 1);
}

#[test]
fn a_clock_that_goes_back_ends_the_lease() {
    let mut c = core();
    claim_remote(&mut c, "alice", 30.0, A1, T0);
    let (s, _) = status(invoke(&mut c, "beep", person("alice"), T0 - 1));
    assert_eq!(s, 409);
    assert_eq!(c.take_link_losses().len(), 1);
}

#[test]
fn the_person_at_the_machine_always_wins() {
    let mut c = core();
    let lease = lease_of(&claim_remote(&mut c, "alice", 5.0, A1, T0).json()["data"]);
    // P6-AUTH-RECLAIM: over the network, refused.
    let r = done(c.api(post("/heart/v1/authority/reclaim", json!({}), person("alice")), T0 + 10));
    assert_eq!((r.status, r.json()["code"].as_str()), (403, Some("capability-not-allowed")));
    // At the machine, at once, with no approval, and no link-loss policy.
    let r = done(c.api(post("/heart/v1/authority/reclaim", json!({}), at_machine()), T0 + 20));
    assert_eq!(r.status, 200);
    assert_eq!(r.json()["data"]["holder"]["kind"], "local");
    assert!(c.take_link_losses().is_empty());
    // The remote person can no longer renew, move or claim.
    let r = done(c.api(post("/heart/v1/authority/renew", json!({"lease": lease}), person("alice")), T0 + 30));
    assert_eq!(r.status, 409);
    let (s, _) = status(invoke(&mut c, "beep", person("alice"), T0 + 30));
    assert_eq!(s, 409);
    let r = claim_remote(&mut c, "alice", 5.0, A2, T0 + 40);
    assert_eq!((r.status, r.json()["code"].as_str()), (409, Some("conflict")));
    // The person at the machine moves it; local control has no lease to run out.
    assert!(matches!(invoke(&mut c, "beep", at_machine(), T0 + 50), Step::Effect { .. }));
    c.tick(T0 + 3_600_000);
    assert!(c.take_link_losses().is_empty());
    assert_eq!(authority(&mut c, T0 + 3_600_000)["holder"]["kind"], "local");
    // The reclaim button does the same.
    let mut c = core();
    claim_remote(&mut c, "alice", 5.0, A1, T0);
    c.authority_reclaim_button(T0 + 5);
    assert_eq!(authority(&mut c, T0 + 6)["holder"]["kind"], "local");
}

/// Part 9 P6-AUTH-HANDOVER (Part 3 Section 14 rule 24.5).
#[test]
fn a_handover_goes_to_exactly_the_named_claimer() {
    let mut c = core();
    let lease = lease_of(&claim_remote(&mut c, "alice", 5.0, A1, T0).json()["data"]);
    let r = done(c.api(
        post(
            "/heart/v1/authority/handover",
            json!({"lease": lease, "to": {"kind": "remote", "principal": "bob"}, "withinSec": 10}),
            person("alice"),
        ),
        T0 + 100,
    ));
    assert_eq!(r.status, 200);
    let r = claim_remote(&mut c, "carol", 5.0, A2, T0 + 200);
    assert_eq!(r.status, 409, "only bob");
    let r = claim_remote(&mut c, "bob", 5.0, A3, T0 + 300);
    assert_eq!(r.status, 200, "{}", String::from_utf8_lossy(&r.body));
    assert!(c.take_link_losses().is_empty(), "a handover is not a link loss");
    let (s, _) = status(invoke(&mut c, "beep", person("alice"), T0 + 400));
    assert_eq!(s, 409);
    assert!(matches!(invoke(&mut c, "beep", person("bob"), T0 + 400), Step::Effect { .. }));
}

/// Part 9 P6-AUTH-HANDOVER (rule 24.5: the offer lasts `withinSec`).
#[test]
fn an_offer_closes() {
    let mut c = core();
    let lease = lease_of(&claim_remote(&mut c, "alice", 30.0, A1, T0).json()["data"]);
    let renew = |c: &mut Core, now| {
        done(c.api(post("/heart/v1/authority/renew", json!({"lease": lease}), person("alice")), now))
    };
    done(c.api(
        post(
            "/heart/v1/authority/handover",
            json!({"lease": lease, "to": {"kind": "remote", "principal": "bob"}, "withinSec": 1}),
            person("alice"),
        ),
        T0,
    ));
    renew(&mut c, T0 + 900);
    let r = claim_remote(&mut c, "bob", 5.0, A2, T0 + 1500);
    assert_eq!(r.status, 409);
}

#[test]
fn a_command_accepted_under_one_holder_never_runs_under_another() {
    let mut c = core();
    claim_remote(&mut c, "alice", 2.0, A1, T0);
    // A physical command without proof waits for a person's approval.
    let r = done(invoke(&mut c, "drive", person("alice"), T0 + 100));
    assert_eq!(r.status, 202);
    let id = r.json()["data"]["id"].as_str().unwrap().to_string();
    // The lease runs out before anyone approves.
    c.tick(T0 + 2500);
    let digest = done(c.api(Request::get(&format!("/heart/v1/actions/{id}"), person("viewer")), T0 + 2600)).json()
        ["data"]["digest"]
        .clone();
    let mut who = person("supervisor");
    who.presence = digest.as_str().map(ToString::to_string);
    let step = c.api(
        Request::json("POST", &format!("/heart/v1/actions/{id}/decision"), &json!({"decision": "approve"}), who),
        T0 + 2600,
    );
    let (s, b) = status(step);
    assert_eq!((s, b["code"].as_str()), (409, Some("not-control-holder")));
    let a = done(c.api(Request::get(&format!("/heart/v1/actions/{id}"), person("viewer")), T0 + 2700)).json()["data"]
        .clone();
    assert_eq!(a["status"], "failed");
}

/// Part 9 P6-AUTH-HANDOVER (rule 24.5): `withinSec` defaults to 30 and is at
/// most 300; the holder keeps control until the named claimer's claim
/// succeeds, and that claim ends the old lease without its link-loss policy.
#[test]
fn p6_auth_handover_window_and_holder_until_the_claim() {
    let mut c = core();
    let lease = lease_of(&claim_remote(&mut c, "alice", 30.0, A1, T0).json()["data"]);
    let offer = |c: &mut Core, within: Value, now| {
        let mut body = json!({"lease": lease, "to": {"kind": "remote", "principal": "bob"}});
        if !within.is_null() {
            body["withinSec"] = within;
        }
        done(c.api(post("/heart/v1/authority/handover", body, person("alice")), now))
    };
    for bad in [json!(301), json!(0), json!(-1), json!("30")] {
        assert_eq!(offer(&mut c, bad.clone(), T0 + 10).status, 400, "withinSec {bad}");
    }
    assert_eq!(offer(&mut c, Value::Null, T0 + 20).status, 200, "withinSec defaults to 30");
    // The holder keeps control while the offer is open.
    assert!(matches!(invoke(&mut c, "beep", person("alice"), T0 + 25_000), Step::Effect { .. }));
    // Still open at 29 s (default 30), so bob's claim succeeds and ends alice's lease.
    let r = claim_remote(&mut c, "bob", 5.0, A2, T0 + 29_000);
    assert_eq!(r.status, 200, "{}", String::from_utf8_lossy(&r.body));
    assert!(c.take_link_losses().is_empty(), "no link-loss policy for the old holder");
    let r = done(c.api(post("/heart/v1/authority/renew", json!({"lease": lease}), person("alice")), T0 + 29_500));
    assert_eq!(r.status, 409, "the old lease ended");
}

/// Part 9 P6-AUTH-HANDOVER (rule 24.9): Stop ends an `autonomy` lease, with
/// its link-loss policy, before it answers.
#[test]
fn stop_ends_the_systems_own_control_with_its_policy() {
    let mut c = core();
    // The system's own rules claim control: destructive, so a person approves.
    let r = done(c.api(post("/heart/v1/authority/claim", json!({"kind": "autonomy", "leaseSec": 30}), rules()), T0));
    assert_eq!(r.status, 202, "{}", String::from_utf8_lossy(&r.body));
    let id = r.json()["data"]["id"].as_str().unwrap().to_string();
    let digest = done(c.api(Request::get(&format!("/heart/v1/actions/{id}"), person("viewer")), T0)).json()["data"]
        ["digest"]
        .clone();
    let mut who = person("owner");
    who.presence = digest.as_str().map(ToString::to_string);
    let r = done(c.api(
        Request::json("POST", &format!("/heart/v1/actions/{id}/decision"), &json!({"decision": "approve"}), who),
        T0 + 10,
    ));
    assert!(r.status < 300, "{}", String::from_utf8_lossy(&r.body));
    let v = authority(&mut c, T0 + 20);
    assert_eq!(v["holder"]["kind"], "autonomy", "the claim ran as the system, not as the approver: {v}");
    // Stop needs no control, and ends it.
    let r = done(c.api(post("/heart/v1/tending/stop", json!({}), person("anyone")), T0 + 30));
    assert!(r.status < 300, "{}", String::from_utf8_lossy(&r.body));
    let losses = c.take_link_losses();
    assert_eq!(losses.len(), 1);
    assert_eq!(losses[0]["policy"], "return-home");
    assert_eq!(authority(&mut c, T0 + 40)["state"], "free");
}

#[test]
fn without_the_module_nothing_changes() {
    let mut c = core_with(false);
    assert!(matches!(invoke(&mut c, "beep", person("alice"), T0), Step::Effect { .. }));
    let r = done(c.api(Request::get("/heart/v1/authority", person("viewer")), T0));
    assert_eq!(r.status, 501);
}

#[test]
fn the_public_view_shows_only_that_someone_holds_control() {
    let mut c = core();
    claim_remote(&mut c, "alice", 5.0, A1, T0);
    let r = done(c.api(Request::get("/heart/v1/authority", Caller::anonymous()), T0 + 1));
    let d = r.json()["data"].clone();
    assert_eq!(d["state"], "held");
    assert_eq!(d["holder"]["kind"], "remote");
    assert_eq!(d["holder"]["leased"], true);
    assert!(d["holder"].get("principal").is_none() && d["holder"].get("lease").is_none(), "{d}");
}
