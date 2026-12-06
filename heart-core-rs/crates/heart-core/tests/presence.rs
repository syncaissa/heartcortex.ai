//! Presence methods (API Standard 13.2 rule 13; Part 6, Section 3.5) and a
//! person's proof of presence sent with their own request (API Standard 6.3).
use heart_core::{Caller, Config, Core, Kind, Level, Passkey, Request, Step};
use serde_json::{json, Value};

const T0: u64 = 1_794_000_000_000;
const PATH: &str = "/heart/v1/presence/methods";

fn person(name: &str) -> Caller {
    Caller {
        principal: Some(name.to_string()),
        kind: Kind::Human,
        clearance: Level::Private,
        scopes: ["heart.read", "heart.admin", "heart.approve", "heart.tend"].iter().map(ToString::to_string).collect(),
        presence: None,
        local: false,
        qualifications: Vec::new(),
    }
}

fn at_device(name: &str) -> Caller {
    Caller { local: true, ..person(name) }
}

fn core_with(card: Value) -> Core {
    let mut cfg = Config::example();
    if let Value::Object(extra) = card {
        for (k, v) in extra {
            cfg.card[k] = v;
        }
    }
    Core::new(cfg, [5; 32], T0).unwrap()
}

fn done(step: Step) -> heart_core::Response {
    match step {
        Step::Done(r) => r,
        Step::Effect { effect, .. } => panic!("unexpected effect {effect:?}"),
    }
}

fn passkey(n: u8) -> Value {
    let id = format!("Y3JlZGVudGlhbC1udW1iZXIt{n:02}");
    json!({"method": "webauthn", "label": format!("Key {n}"), "credentialId": id, "alg": "EdDSA",
        "publicKey": format!("{}{n:02}", "A".repeat(41))})
}

fn enrol(core: &mut Core, body: &Value, who: Caller) -> heart_core::Response {
    static NEXT: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
    let key = format!("test-key-{:08}", NEXT.fetch_add(1, std::sync::atomic::Ordering::Relaxed));
    done(core.api(Request::json("POST", PATH, body, who).with_key(&key), T0))
}

fn list(core: &mut Core) -> Vec<Value> {
    done(core.api(Request::get(PATH, person("owner")), T0)).json()["items"].as_array().unwrap().clone()
}

/// The person's request with proof for the Action it creates (API Standard 6.3).
fn proved(body: &Value, id: &str, who: &str) -> (Value, Caller) {
    let canon = json!({"system": "org.example.demo", "id": id, "operation": format!("POST {PATH}"),
        "arguments": body, "physical": false});
    let mut me = person(who);
    me.presence = Some(heart_core::brain::digest(&canon));
    let mut body = body.clone();
    body["actionId"] = json!(id);
    (body, me)
}

#[test]
fn the_first_method_needs_a_person_at_the_device() {
    let mut core = core_with(json!({}));
    assert!(list(&mut core).is_empty());
    // Over the network, with nothing enrolled, nobody can prove anything: it waits.
    let r = enrol(&mut core, &passkey(1), person("owner"));
    assert_eq!(r.status, 202, "{}", String::from_utf8_lossy(&r.body));
    assert_eq!(r.json()["data"]["status"], "awaiting-approval");
    assert!(list(&mut core).is_empty());
    // Through the local interface it is enrolled at once.
    let r = enrol(&mut core, &passkey(1), at_device("owner"));
    assert_eq!(r.status, 201, "{}", String::from_utf8_lossy(&r.body));
    let m = r.json();
    assert_eq!((m["principal"].as_str(), m["source"].as_str()), (Some("owner"), Some("api")));
    assert!(m.get("publicKey").is_none(), "key material is never returned");
    let items = list(&mut core);
    assert_eq!(items.len(), 1);
    assert!(items[0].get("publicKey").is_none());
    // The host verifies proofs against it.
    let keys = core.passkeys();
    assert_eq!(keys.len(), 1);
    assert_eq!((keys[0].principal.as_str(), keys[0].alg.as_str()), ("owner", "EdDSA"));
    // Only while nothing is enrolled does the device stand in for a proof.
    let r = enrol(&mut core, &passkey(2), at_device("owner"));
    assert_eq!(r.status, 202);
}

#[test]
fn a_second_method_is_proved_by_the_first_in_one_call_or_by_another_person() {
    let mut core = core_with(json!({}));
    assert_eq!(enrol(&mut core, &passkey(1), at_device("owner")).status, 201);
    // The owner proves presence with the request itself.
    let (body, me) = proved(&passkey(2), "1e2d3c4b-5a69-4f78-8e9d-0a1b2c3d4e5f", "owner");
    let r = enrol(&mut core, &body, me);
    assert_eq!(r.status, 200, "{}", String::from_utf8_lossy(&r.body));
    assert_eq!(r.json()["data"]["status"], "succeeded");
    assert_eq!(r.json()["data"]["result"]["principal"], "owner");
    assert!(r.json()["data"]["result"].get("publicKey").is_none());
    assert_eq!(list(&mut core).len(), 2);
    // A second person has no method: their request waits for another person.
    let r = enrol(&mut core, &passkey(3), person("guest"));
    assert_eq!(r.status, 202);
    let action = r.json()["data"].clone();
    let id = action["id"].as_str().unwrap();
    // They may not approve it themselves.
    let mut guest = person("guest");
    guest.presence = action["digest"].as_str().map(ToString::to_string);
    let decide = |who: Caller| {
        Request::json("POST", &format!("/heart/v1/actions/{id}/decision"), &json!({"decision": "approve"}), who)
    };
    assert_eq!(done(core.api(decide(guest), T0)).status, 403);
    // The owner approves it with proof: the method is the guest's, not the approver's.
    let mut owner = person("owner");
    owner.presence = action["digest"].as_str().map(ToString::to_string);
    let r = done(core.api(decide(owner), T0));
    assert_eq!(r.json()["data"]["status"], "succeeded", "{}", String::from_utf8_lossy(&r.body));
    let items = list(&mut core);
    assert_eq!(items.iter().filter(|m| m["principal"] == "guest").count(), 1);
}

#[test]
fn enrolling_is_refused_for_software_duplicates_and_unverified_methods() {
    let mut core = core_with(json!({}));
    let mut agent = at_device("assistant");
    agent.kind = Kind::Ai;
    let r = enrol(&mut core, &passkey(1), agent.clone());
    assert_eq!((r.status, r.json()["code"].clone()), (403, json!("capability-not-allowed")));
    assert_eq!(done(core.api(Request::get(PATH, agent), T0)).status, 403);
    assert_eq!(enrol(&mut core, &passkey(1), at_device("owner")).status, 201);
    let (body, me) = proved(&passkey(1), "2e2d3c4b-5a69-4f78-8e9d-0a1b2c3d4e5f", "owner");
    assert_eq!(enrol(&mut core, &body, me).status, 409, "a credential already enrolled");
    let r = enrol(&mut core, &json!({"method": "ciba", "loginHint": "owner@example.com"}), at_device("owner"));
    assert_eq!(r.status, 501, "this Card verifies only webauthn");
    for bad in [
        json!({"method": "webauthn", "credentialId": "short", "alg": "EdDSA", "publicKey": "A".repeat(43)}),
        json!({"method": "webauthn", "credentialId": "Y3JlZGVudGlhbC1udW1iZXIt99", "alg": "RS256", "publicKey": "A".repeat(43)}),
        json!({"method": "webauthn", "credentialId": "Y3JlZGVudGlhbC1udW1iZXIt99", "alg": "ES256", "publicKey": "A".repeat(43)}),
        json!({"method": "webauthn", "credentialId": "Y3JlZGVudGlhbC1udW1iZXIt99", "alg": "EdDSA", "publicKey": "A".repeat(43), "principal": "someone-else"}),
        json!({"method": "password"}),
    ] {
        assert_eq!(enrol(&mut core, &bad, at_device("owner")).status, 400, "{bad}");
    }
    // A Card that verifies ciba accepts it.
    let mut core = core_with(json!({"presence": {"methods": ["webauthn", "ciba"]}}));
    let r = enrol(&mut core, &json!({"method": "ciba", "loginHint": "owner@example.com"}), at_device("owner"));
    assert_eq!(r.status, 201, "{}", String::from_utf8_lossy(&r.body));
}

#[test]
fn removing_needs_no_proof_but_keeps_the_last_method_where_the_system_needs_one() {
    let mut core = core_with(json!({"presence": {"requireMethod": true}}));
    let first = enrol(&mut core, &passkey(1), at_device("owner")).json()["id"].as_str().unwrap().to_string();
    let (body, me) = proved(&passkey(2), "3e2d3c4b-5a69-4f78-8e9d-0a1b2c3d4e5f", "owner");
    assert_eq!(enrol(&mut core, &body, me).status, 200);
    let delete = |id: &str| Request::json("DELETE", &format!("{PATH}/{id}"), &json!({}), person("owner"));
    assert_eq!(done(core.api(delete(&first), T0)).status, 204, "removing only lowers authority");
    let last = list(&mut core)[0]["id"].as_str().unwrap().to_string();
    let r = done(core.api(delete(&last), T0));
    assert_eq!((r.status, r.json()["code"].clone()), (409, json!("conflict")));
    assert_eq!(done(core.api(delete("00000000-0000-4000-8000-000000000000"), T0)).status, 404);
    // Without requireMethod, the last one goes too.
    let mut core = core_with(json!({}));
    let id = enrol(&mut core, &passkey(1), at_device("owner")).json()["id"].as_str().unwrap().to_string();
    assert_eq!(done(core.api(delete(&id), T0)).status, 204);
    assert!(list(&mut core).is_empty());
}

#[test]
fn configured_passkeys_are_a_seed_and_methods_survive_a_restart() {
    let mut core = core_with(json!({}));
    let seed = Passkey {
        principal: "owner".to_string(),
        credential_id: "c2VlZGVkLWNyZWRlbnRpYWwtMQ".to_string(),
        alg: "EdDSA".to_string(),
        public_key: "B".repeat(43),
    };
    core.seed_passkeys(core::slice::from_ref(&seed));
    let items = list(&mut core);
    assert_eq!((items.len(), items[0]["source"].as_str()), (1, Some("config")));
    // A seeded method counts as enrolled: the device no longer stands in for a proof.
    assert_eq!(enrol(&mut core, &passkey(1), at_device("owner")).status, 202);
    // It is removed in the configuration, not here.
    let id = items[0]["id"].as_str().unwrap().to_string();
    let r = done(core.api(Request::json("DELETE", &format!("{PATH}/{id}"), &json!({}), person("owner")), T0));
    assert_eq!(r.status, 409);
    let (body, me) = proved(&passkey(2), "4e2d3c4b-5a69-4f78-8e9d-0a1b2c3d4e5f", "owner");
    assert_eq!(enrol(&mut core, &body, me).status, 200);
    core.passkey_used(&seed.credential_id, T0 + 1000);
    let saved = core.snapshot();
    let mut next = core_with(json!({}));
    next.restore(&saved).unwrap();
    // Seeding again keeps the same entry, and drops seeds no longer configured.
    next.seed_passkeys(core::slice::from_ref(&seed));
    let items = list(&mut next);
    assert_eq!(items.len(), 2);
    assert!(items.iter().any(|m| m["lastUsedAt"].is_string() && m["source"] == "config"));
    next.seed_passkeys(&[]);
    assert_eq!(list(&mut next).len(), 1);
    assert_eq!(next.passkeys().len(), 1);
}
