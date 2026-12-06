//! Control authority, for every order of events (API Standard 13.2 rule 24):
//! a command that needs control runs only from the one holder, while its
//! lease lasts; a reclaim at the machine always wins; an ended lease is
//! never honoured, however late a request arrives; every lease that runs
//! out is handed to the host exactly once.
use heart_core::{Caller, Config, Core, Kind, Level, Request, Step};
use proptest::prelude::*;
use serde_json::{json, Value};

const T0: u64 = 1_794_000_000_000;

fn person(name: &str) -> Caller {
    Caller {
        principal: Some(name.to_string()),
        kind: Kind::Human,
        clearance: Level::Private,
        scopes: ["heart.read", "heart.operate", "heart.invoke", "heart.approve", "heart.tend"]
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

fn core() -> Core {
    let mut cfg = Config::example();
    let mut m: Vec<Value> = cfg.card["modules"].as_array().cloned().unwrap_or_default();
    m.push(json!("authority"));
    cfg.card["modules"] = json!(m);
    cfg.card["authority"] = json!({"kinds": ["local", "remote"]});
    cfg.card["limits"] = json!({"minLeaseSec": 0.5, "maxLeaseSec": 10});
    cfg.card["capabilities"] = json!([{"name": "beep", "description": "Horn", "inputSchema": {"type": "object"},
        "risk": "write", "privacy": "internal", "callers": ["human"], "needsAuthority": true}]);
    Core::new(cfg, [9; 32], T0).unwrap()
}

static NEXT: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
fn post(path: &str, body: Value, caller: Caller) -> Request {
    let k = format!("prop-auth-{:010}", NEXT.fetch_add(1, std::sync::atomic::Ordering::Relaxed));
    Request::json("POST", path, &body, caller).with_key(&k)
}

fn uuid(n: u64) -> String {
    format!("00000031-0000-4000-8000-{n:012x}")
}

#[derive(Clone, Debug)]
enum Ev {
    /// Time passes, in ms.
    Wait(u64),
    /// Person 0 or 1 claims remote control with this lease (ms), proved.
    Claim(usize, u64),
    /// Person 0 or 1 renews with the lease they last got.
    Renew(usize),
    /// Person 0 or 1 releases.
    Release(usize),
    /// A person at the machine reclaims.
    Reclaim,
    /// Person 0 or 1, or the person at the machine (2), sounds the horn.
    Beep(usize),
    /// A tick.
    Tick,
}

fn ev() -> impl Strategy<Value = Ev> {
    prop_oneof![
        (1u64..1500).prop_map(Ev::Wait),
        (0usize..2, 500u64..3000).prop_map(|(p, l)| Ev::Claim(p, l)),
        (0usize..2).prop_map(Ev::Renew),
        (0usize..2).prop_map(Ev::Release),
        Just(Ev::Reclaim),
        (0usize..3).prop_map(Ev::Beep),
        Just(Ev::Tick),
    ]
}

/// The reference: who holds control, and until when (None = no lease).
#[derive(Clone, Debug, PartialEq)]
enum Model {
    Free,
    Remote { who: usize, until: u64, lease_ms: u64 },
    Local,
}

proptest! {
    #![proptest_config(ProptestConfig::with_cases(160))]
    #[test]
    fn control_follows_the_rules(events in prop::collection::vec(ev(), 1..40)) {
        let mut c = core();
        let names = ["alice", "bob"];
        let mut now = T0;
        let mut model = Model::Free;
        let mut leases: [Option<String>; 2] = [None, None];
        let mut expected_losses = 0usize;
        let mut losses = 0usize;
        let mut n = 0u64;
        // The model's lease ends exactly as the Core's does: before anything at or after `until`.
        let expire = |model: &mut Model, now: u64, expected: &mut usize| {
            if let Model::Remote { until, .. } = model {
                if now >= *until {
                    *model = Model::Free;
                    *expected += 1;
                }
            }
        };
        for e in events {
            match e {
                Ev::Wait(ms) => now += ms,
                Ev::Tick => {
                    c.tick(now);
                    expire(&mut model, now, &mut expected_losses);
                }
                Ev::Claim(p, lease_ms) => {
                    expire(&mut model, now, &mut expected_losses);
                    n += 1;
                    let id = uuid(n);
                    let card = match c.api(Request::get("/heart/v1/card", person(names[p])), now) { Step::Done(r) => r.json(), _ => unreachable!() };
                    let secs = lease_ms as f64 / 1000.0;
                    let args = json!({"kind": "remote", "leaseSec": secs});
                    let canon = json!({"system": card["data"]["system"]["id"], "id": id,
                        "operation": "POST /heart/v1/authority/claim", "arguments": args, "physical": false});
                    let mut me = person(names[p]);
                    me.presence = Some(heart_core::brain::digest(&canon));
                    let mut body = args;
                    body["actionId"] = json!(id);
                    let r = match c.api(post("/heart/v1/authority/claim", body, me), now) { Step::Done(r) => r, _ => unreachable!() };
                    let may = match &model { Model::Free => true, Model::Remote { who, .. } => *who == p, Model::Local => false };
                    prop_assert_eq!(r.status == 200, may, "claim by {} in {:?}: {}", p, model, String::from_utf8_lossy(&r.body));
                    if may {
                        let ms = (secs * 1000.0) as u64;
                        model = Model::Remote { who: p, until: now + ms, lease_ms: ms };
                        leases[p] = r.json()["data"]["result"]["holder"]["lease"].as_str().map(ToString::to_string);
                    }
                }
                Ev::Renew(p) => {
                    expire(&mut model, now, &mut expected_losses);
                    let lease = leases[p].clone().unwrap_or_else(|| uuid(999_999));
                    let r = match c.api(post("/heart/v1/authority/renew", json!({"lease": lease}), person(names[p])), now) { Step::Done(r) => r, _ => unreachable!() };
                    let ok = matches!(model, Model::Remote { who, .. } if who == p);
                    prop_assert_eq!(r.status == 200, ok, "renew by {} in {:?}", p, model);
                    if let Model::Remote { until, lease_ms, .. } = &mut model {
                        if ok { *until = now + *lease_ms; }
                    }
                }
                Ev::Release(p) => {
                    expire(&mut model, now, &mut expected_losses);
                    let lease = leases[p].clone().unwrap_or_else(|| uuid(999_999));
                    let r = match c.api(post("/heart/v1/authority/release", json!({"lease": lease}), person(names[p])), now) { Step::Done(r) => r, _ => unreachable!() };
                    let ok = matches!(model, Model::Remote { who, .. } if who == p);
                    prop_assert_eq!(r.status == 200, ok);
                    if ok { model = Model::Free; }
                }
                Ev::Reclaim => {
                    expire(&mut model, now, &mut expected_losses);
                    let r = match c.api(post("/heart/v1/authority/reclaim", json!({}), at_machine()), now) { Step::Done(r) => r, _ => unreachable!() };
                    prop_assert_eq!(r.status, 200, "a reclaim at the machine always wins");
                    model = Model::Local;
                }
                Ev::Beep(p) => {
                    expire(&mut model, now, &mut expected_losses);
                    let who = if p == 2 { at_machine() } else { person(names[p]) };
                    let mut r = post("/heart/v1/capabilities/beep/invoke", json!({"arguments": {}}), who);
                    r.valid_until = Some(heart_core::time::rfc3339(now + 5_000));
                    let step = c.api(r, now);
                    let ran = matches!(step, Step::Effect { .. });
                    let holder = match &model { Model::Remote { who, .. } => *who == p, Model::Local => p == 2, Model::Free => false };
                    prop_assert_eq!(ran, holder, "beep by {} in {:?} at +{}", p, model, now - T0);
                    if let Step::Effect { token, .. } = step {
                        let _ = c.resume(token, Ok(json!({})), now);
                    }
                }
            }
            losses += c.take_link_losses().len();
            prop_assert_eq!(losses, expected_losses, "each lease that ran out is handed over exactly once");
        }
    }
}
