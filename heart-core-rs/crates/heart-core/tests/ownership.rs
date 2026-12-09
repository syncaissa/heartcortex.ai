//! Who may call a system, and what happens when ownership changes: grants
//! and roles (API Standard 8.2, 13.2 rule 21), one approval for a fleet
//! command (13.3), release, factory reset and decommission (13.2 rule 8,
//! the table of effects), and values the Core polls itself reaching rules,
//! Trials and metrics (Core Standard 4.3 and 7.3).
use ed25519_dalek::{Signer, SigningKey};
use heart_core::{Caller, Config, Core, Effect, Kind, Level, Request, Response, Step};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};

const T0: u64 = 1_794_000_000_000;
const CODE: &str = "ABCD-EFGH-IJKL-MNOP";
const OWNER_X: &str = "11qYAYKxCrfVS_7TyWQHOg7hcvPapiMlrwIaaPcHURo";
const SYSTEM: &str = "org.example.demo";

fn caller(name: &str, kind: Kind, clearance: Level, scopes: &[&str]) -> Caller {
    Caller {
        principal: Some(name.to_string()),
        kind,
        clearance,
        scopes: scopes.iter().map(ToString::to_string).collect(),
        presence: None,
        local: false,
        qualifications: Vec::new(),
    }
}

const ALL: &[&str] = &[
    "heart.read",
    "heart.ask",
    "heart.approve",
    "heart.tend",
    "heart.admin",
    "heart.invoke",
    "heart.configure",
    "heart.operate",
    "heart.subscribe",
    "heart.data",
];

fn operator() -> Caller {
    caller("op", Kind::Human, Level::Private, ALL)
}

fn second() -> Caller {
    caller("op2", Kind::Human, Level::Private, ALL)
}

fn b64url(bytes: &[u8]) -> String {
    const A: &[u8] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";
    let mut out = String::new();
    for chunk in bytes.chunks(3) {
        let n = chunk.iter().enumerate().fold(0u32, |n, (i, b)| n | (u32::from(*b) << (16 - 8 * i)));
        for i in 0..=chunk.len() {
            out.push(A[((n >> (18 - 6 * i)) & 63) as usize] as char);
        }
    }
    out
}

fn sha_hex(bytes: &[u8]) -> String {
    Sha256::digest(bytes).iter().map(|b| format!("{b:02x}")).collect()
}

fn pump(physical: bool) -> Value {
    json!({"name": "com.acme.pump.set_flow", "kind": "command", "title": "Set pump flow",
        "inputSchema": {"type": "object", "required": ["litresPerMin"], "additionalProperties": false,
            "properties": {"litresPerMin": {"type": "integer", "minimum": 0, "maximum": 120}}},
        "risk": "write", "privacy": "internal", "physical": physical, "callers": ["human", "ai", "peer"],
        "native": {"protocol": "modbus-tcp", "target": "unit:3",
            "request": {"function": 6, "register": 40021, "value": "{{arguments.litresPerMin}}"}}})
}

fn gateway_key() -> SigningKey {
    SigningKey::from_bytes(&[9; 32])
}

fn config() -> Config {
    let mut cfg = Config::example();
    let mut list = cfg.card["modules"].as_array().cloned().unwrap();
    for m in ["access", "provisioning", "lifecycle", "privacy", "memory", "schedules"] {
        list.push(json!(m));
    }
    cfg.card["modules"] = json!(list);
    cfg.card["system"]["alias"] = json!("demo");
    cfg.card["lifecycle"] = json!({"operations": ["restart", "factory-reset", "decommission"]});
    cfg.custom = vec![pump(false), pump_physical()];
    cfg.modules = json!({
        "access": {"max": 3},
        "provisioning": {"codeSha256": sha_hex(CODE.as_bytes())},
        "privacy": {}, "memory": {}, "schedules": {},
        "gateway": {"key": b64url(gateway_key().verifying_key().as_bytes()), "fleetPhysical": false},
    });
    cfg
}

fn pump_physical() -> Value {
    let mut p = pump(true);
    p["name"] = json!("com.acme.pump.set_speed");
    p
}

fn new_core() -> Core {
    Core::new(config(), [5; 32], T0).unwrap()
}

fn done(step: Step) -> Response {
    match step {
        Step::Done(r) => r,
        Step::Effect { effect, .. } => panic!("unexpected effect {effect:?}"),
    }
}

fn effect(step: Step) -> (u64, Effect) {
    match step {
        Step::Effect { token, effect } => (token, effect),
        Step::Done(r) => panic!("expected an effect, got {} {}", r.status, String::from_utf8_lossy(&r.body)),
    }
}

fn send(method: &str, path: &str, body: &Value, who: Caller, key: &str) -> Request {
    let mut r = Request::json(method, path, body, who);
    r.idempotency_key = Some(format!("key-{key}-0000"));
    r
}

fn call(core: &mut Core, method: &str, path: &str, body: &Value, who: Caller, key: &str) -> Response {
    done(core.api(send(method, path, body, who, key), T0))
}

fn data(r: &Response) -> Value {
    r.json()["data"].clone()
}

fn digest_for(id: &str, operation: &str, args: &Value) -> String {
    let canon = json!({"system": SYSTEM, "id": id, "operation": operation, "arguments": args, "physical": false});
    sha_hex(heart_core::jcs::to_string(&canon).as_bytes())
}

/// A person's own request with proof of presence, in one call (6.3 rule 3).
fn proved(method: &str, path: &str, body: &Value, id: &str, who: Caller, key: &str) -> Request {
    let mut b = body.clone();
    b["actionId"] = json!(id);
    b["presence"] = json!({"method": "webauthn", "digest": "0".repeat(64), "proof": "x"});
    let mut who = who;
    who.presence = Some(digest_for(id, &format!("{method} {path}"), body));
    send(method, path, &b, who, key)
}

// ---- access: grants and roles ---------------------------------------------

#[test]
fn grants_hold_each_caller_to_its_role() {
    let mut core = new_core();
    // While no grant exists, a credential counts as it is.
    let mut c = operator();
    core.apply_grant(&mut c);
    assert_eq!(c.scopes.len(), ALL.len());
    // The first grant must be an owner's: nobody can be locked out.
    let viewer = json!({"role": "viewer"});
    let r = call(&mut core, "PUT", "/heart/v1/access/grants/someone", &viewer, operator(), "g0");
    assert_eq!(r.status, 409, "{}", r.json());
    // Granting widens authority: a person's own request waits without proof...
    let owner = json!({"role": "owner"});
    let r = call(&mut core, "PUT", "/heart/v1/access/grants/op", &owner, operator(), "g1");
    assert_eq!(r.status, 202, "{}", r.json());
    assert_eq!(data(&r)["status"], "awaiting-approval");
    // ...and runs at once with it.
    let id = "11111111-1111-4111-8111-111111111111";
    let r = done(core.api(proved("PUT", "/heart/v1/access/grants/op", &owner, id, operator(), "g2"), T0));
    assert_eq!(data(&r)["status"], "succeeded", "{}", r.json());
    assert_eq!(data(&r)["result"]["scopes"].as_array().unwrap().len(), 14);
    // An AI never changes who may call the system.
    let ai = caller("agent", Kind::Ai, Level::Private, ALL);
    assert_eq!(call(&mut core, "PUT", "/heart/v1/access/grants/x", &viewer, ai, "g3").status, 403);
    // A viewer: reads within internal, cannot invoke.
    let id = "22222222-2222-4222-8222-222222222222";
    let r = done(core.api(proved("PUT", "/heart/v1/access/grants/viewer-1", &viewer, id, operator(), "g4"), T0));
    assert_eq!(data(&r)["status"], "succeeded", "{}", r.json());
    let mut v = caller("viewer-1", Kind::Human, Level::Private, ALL);
    core.apply_grant(&mut v);
    assert_eq!(v.clearance, Level::Internal);
    assert_eq!(v.scopes, vec!["heart.read".to_string(), "heart.ask".to_string()]);
    let r = call(
        &mut core,
        "POST",
        "/heart/v1/capabilities/com.acme.pump.set_flow/invoke",
        &json!({"arguments": {"litresPerMin": 3}}),
        v,
        "g5",
    );
    assert_eq!(r.status, 403);
    // A stranger, while grants exist: public, no scopes.
    let mut s = caller("stranger", Kind::Human, Level::Private, ALL);
    core.apply_grant(&mut s);
    assert_eq!((s.kind, s.clearance, s.scopes.len()), (Kind::Peer, Level::Public, 0));
    // Widening viewer to operator waits for a person; narrowing runs at once.
    let operator_role = json!({"role": "operator"});
    let r = call(&mut core, "PUT", "/heart/v1/access/grants/viewer-1", &operator_role, operator(), "g6");
    assert_eq!(r.status, 202);
    let r = call(
        &mut core,
        "PUT",
        "/heart/v1/access/grants/viewer-1",
        &json!({"role": "viewer", "expiresAt": "2030-01-01T00:00:00Z"}),
        operator(),
        "g7",
    );
    assert_eq!(r.status, 200, "narrowing is a write: {}", r.json());
    // The grant ends at its expiry.
    let mut later = caller("viewer-1", Kind::Human, Level::Private, ALL);
    core.api(Request::get("/heart/v1/pulse", Caller::anonymous()), 1_900_000_000_000);
    core.apply_grant(&mut later);
    assert_eq!(later.clearance, Level::Public, "expired");
    // A certificate names its caller through the grant: the mTLS table.
    let id = "33333333-3333-4333-8333-333333333333";
    let cert = json!({"role": "maintainer", "callerKind": "peer", "certificate": {"sanUri": "spiffe://site/pump-ctl"}});
    let r = done(core.api(proved("PUT", "/heart/v1/access/grants/pump-ctl", &cert, id, operator(), "g8"), T0));
    assert_eq!(data(&r)["status"], "succeeded", "{}", r.json());
    let c = core.certificate_caller("spiffe://site/pump-ctl");
    assert_eq!((c.principal.as_deref(), c.kind, c.clearance), (Some("pump-ctl"), Kind::Peer, Level::Internal));
    assert_eq!(core.certificate_caller("spiffe://other").clearance, Level::Public);
    // Bounded: the store keeps at most 3.
    let r = call(&mut core, "PUT", "/heart/v1/access/grants/fourth", &viewer, operator(), "g9");
    assert_eq!(r.status, 409);
    // The last owner grant is neither removed nor narrowed.
    assert_eq!(call(&mut core, "DELETE", "/heart/v1/access/grants/op", &json!({}), operator(), "g10").status, 409);
    assert_eq!(call(&mut core, "PUT", "/heart/v1/access/grants/op", &viewer, operator(), "g11").status, 409);
    // Removing another grant is a write.
    assert_eq!(
        call(&mut core, "DELETE", "/heart/v1/access/grants/viewer-1", &json!({}), operator(), "g12").status,
        204
    );
    // Listing: principals are private.
    let list = done(core.api(Request::get("/heart/v1/access/grants", operator()), T0)).json();
    assert_eq!(list["items"].as_array().unwrap().len(), 2);
    let mut internal = operator();
    internal.clearance = Level::Internal;
    let list = done(core.api(Request::get("/heart/v1/access/grants", internal), T0)).json();
    assert!(list["items"][0]["data"].get("principal").is_none());
    // Without the module: 501.
    let mut cfg = config();
    cfg.card["modules"] = json!(["control", "properties", "custom", "core"]);
    let mut bare = Core::new(cfg, [5; 32], T0).unwrap();
    assert_eq!(done(bare.api(Request::get("/heart/v1/access/grants", operator()), T0)).status, 501);
}

// ---- one approval for a fleet command ---------------------------------------

fn fleet(targets: &[&str], arguments: Value, physical: bool, operation: &str) -> Value {
    let mut t: Vec<&str> = targets.to_vec();
    t.sort_unstable();
    json!({"command": "f-1", "operation": operation, "arguments": arguments, "physical": physical,
        "selector": {"labels": {"site": "north"}}, "targets": t,
        "rollout": {"batchSize": 1, "maxFailures": 1, "pauseSec": 0}})
}

fn fleet_presence(key: &SigningKey, fleet: &Value, system: &str, action: &str, by: &str, at: u64) -> Value {
    let digest = heart_core::fleet::fleet_digest(fleet);
    let at = heart_core::time::rfc3339(at);
    let signed = heart_core::fleet::fleet_signed_bytes(&digest, system, action, by, &at);
    let proof = json!({"fleet": fleet, "system": system, "actionId": action, "approvedBy": by, "at": at,
        "signature": b64url(&key.sign(&signed).to_bytes())});
    json!({"method": "fleet", "digest": digest, "proof": b64url(proof.to_string().as_bytes())})
}

const INVOKE: &str = "POST /heart/v1/capabilities/com.acme.pump.set_flow/invoke";

fn fleet_invoke(
    core: &mut Core,
    who: Caller,
    f: &Value,
    system: &str,
    action: &str,
    now: u64,
    key: &SigningKey,
) -> Step {
    let mut body = json!({"arguments": {"litresPerMin": 30}});
    body["actionId"] = json!(action);
    body["presence"] = fleet_presence(key, f, system, action, "op2", now);
    core.api(send("POST", "/heart/v1/capabilities/com.acme.pump.set_flow/invoke", &body, who, action), now)
}

#[test]
fn one_fleet_approval_runs_on_each_system_it_names_and_nowhere_else() {
    let key = gateway_key();
    let args = json!({"arguments": {"litresPerMin": 30}});
    let f = fleet(&[SYSTEM, "org.example.b", "org.example.c"], args.clone(), false, INVOKE);
    // A peer (the initiator) whose request would wait for a person runs at
    // once with the Gateway's approval, and the decision says so.
    let peer = caller("fleet-op", Kind::Peer, Level::Internal, &["heart.invoke", "heart.read"]);
    let mut core = new_core();
    let action = "44444444-4444-4444-8444-444444444444";
    let (token, e) = effect(fleet_invoke(&mut core, peer.clone(), &f, SYSTEM, action, T0, &key));
    assert!(matches!(e, Effect::Native { .. }));
    let r = done(core.resume(token, Ok(json!({})), T0));
    assert_eq!(data(&r)["status"], "succeeded", "{}", r.json());
    let a = data(&done(core.api(Request::get(&format!("/heart/v1/actions/{action}"), operator()), T0)));
    assert_eq!(a["decision"]["presenceMethod"], "fleet");
    assert_eq!(a["decision"]["by"], "op2");
    // A retry with the same key gets the same Action; the same actionId under
    // another key is refused, so one approval never runs twice.
    let r = done(fleet_invoke(&mut core, peer.clone(), &f, SYSTEM, action, T0, &key));
    assert_eq!(data(&r)["id"], action);
    let mut body = args.clone();
    body["actionId"] = json!(action);
    body["presence"] = fleet_presence(&key, &f, SYSTEM, action, "op2", T0);
    let r =
        done(core.api(
            send("POST", "/heart/v1/capabilities/com.acme.pump.set_flow/invoke", &body, peer.clone(), "again"),
            T0,
        ));
    assert_eq!(r.status, 409);
    // The alias is this system's name too.
    let f2 = fleet(&["demo", "org.example.b"], args.clone(), false, INVOKE);
    let (_, e) =
        effect(fleet_invoke(&mut core, peer.clone(), &f2, "demo", "55555555-5555-4555-8555-555555555555", T0, &key));
    assert!(matches!(e, Effect::Native { .. }));

    // Each of these is refused, and creates nothing.
    let refused = |core: &mut Core, step: Step, why: &str| {
        let r = done(step);
        assert_eq!((r.status, r.json()["code"].clone()), (403, json!("presence-invalid")), "{why}: {}", r.json());
        let _ = core;
    };
    let mut n = 0x60;
    let mut next = || {
        n += 1;
        format!("{n:08x}-6666-4666-8666-666666666666")
    };
    // Signed by another key.
    let id = next();
    let s = fleet_invoke(&mut core, peer.clone(), &f, SYSTEM, &id, T0, &SigningKey::from_bytes(&[8; 32]));
    refused(&mut core, s, "another key");
    // Older than 300 seconds.
    let id = next();
    let mut body = args.clone();
    body["actionId"] = json!(id);
    body["presence"] = fleet_presence(&key, &f, SYSTEM, &id, "op2", T0 - 301_000);
    let s =
        core.api(send("POST", "/heart/v1/capabilities/com.acme.pump.set_flow/invoke", &body, peer.clone(), &id), T0);
    refused(&mut core, s, "stale");
    // A fleet that does not name this system.
    let id = next();
    let other = fleet(&["org.example.b", "org.example.c"], args.clone(), false, INVOKE);
    let s = fleet_invoke(&mut core, peer.clone(), &other, SYSTEM, &id, T0, &key);
    refused(&mut core, s, "not a target");
    // Other arguments than the ones approved.
    let id = next();
    let mut body = json!({"arguments": {"litresPerMin": 99}});
    body["actionId"] = json!(id);
    body["presence"] = fleet_presence(&key, &f, SYSTEM, &id, "op2", T0);
    let s =
        core.api(send("POST", "/heart/v1/capabilities/com.acme.pump.set_flow/invoke", &body, peer.clone(), &id), T0);
    refused(&mut core, s, "other arguments");
    // An approval made for another Action ID.
    let id = next();
    let mut body = args.clone();
    body["actionId"] = json!(id);
    body["presence"] = fleet_presence(&key, &f, SYSTEM, "77777777-7777-4777-8777-777777777777", "op2", T0);
    let s =
        core.api(send("POST", "/heart/v1/capabilities/com.acme.pump.set_flow/invoke", &body, peer.clone(), &id), T0);
    refused(&mut core, s, "another action");
    // The approver is the caller.
    let id = next();
    let mut body = args.clone();
    body["actionId"] = json!(id);
    body["presence"] = fleet_presence(&key, &f, SYSTEM, &id, "fleet-op", T0);
    let s =
        core.api(send("POST", "/heart/v1/capabilities/com.acme.pump.set_flow/invoke", &body, peer.clone(), &id), T0);
    refused(&mut core, s, "self-approval");
    // A physical Action: refused unless approved as physical and the owner opted in.
    let speed = "POST /heart/v1/capabilities/com.acme.pump.set_speed/invoke";
    let phys = |physical: bool| fleet(&[SYSTEM], args.clone(), physical, speed);
    for (physical, opted) in [(false, true), (true, false)] {
        let mut cfg = config();
        cfg.modules["gateway"]["fleetPhysical"] = json!(opted);
        let mut c = Core::new(cfg, [5; 32], T0).unwrap();
        let id = next();
        let mut body = args.clone();
        body["actionId"] = json!(id);
        body["presence"] = fleet_presence(&key, &phys(physical), SYSTEM, &id, "op2", T0);
        let s =
            c.api(send("POST", "/heart/v1/capabilities/com.acme.pump.set_speed/invoke", &body, peer.clone(), &id), T0);
        refused(&mut c, s, "physical");
    }
    let mut cfg = config();
    cfg.modules["gateway"]["fleetPhysical"] = json!(true);
    let mut c = Core::new(cfg, [5; 32], T0).unwrap();
    let id = next();
    let mut body = args.clone();
    body["actionId"] = json!(id);
    body["presence"] = fleet_presence(&key, &phys(true), SYSTEM, &id, "op2", T0);
    let s = c.api(send("POST", "/heart/v1/capabilities/com.acme.pump.set_speed/invoke", &body, peer.clone(), &id), T0);
    assert!(matches!(effect(s).1, Effect::Native { .. }), "physical, approved as such, owner opted in");
    // A system that pinned no Gateway key takes no fleet approval.
    let mut cfg = config();
    cfg.modules.as_object_mut().unwrap().remove("gateway");
    let mut c = Core::new(cfg, [5; 32], T0).unwrap();
    let id = next();
    let s = fleet_invoke(&mut c, peer.clone(), &f, SYSTEM, &id, T0, &key);
    refused(&mut c, s, "no pinned key");
    // Stop still holds: a peer's request is refused while autonomy is stopped.
    let r = done(core.api(Request::json("POST", "/heart/v1/tending/stop", &json!({}), operator()), T0));
    assert_eq!(r.status, 200);
    let id = next();
    let r = done(fleet_invoke(&mut core, peer, &f, SYSTEM, &id, T0, &key));
    assert_eq!(r.json()["code"], "autonomy-stopped");
}

#[test]
fn a_fleet_approval_also_covers_an_operation() {
    let key = gateway_key();
    let mut core = new_core();
    let op = "POST /heart/v1/lifecycle/restart";
    let args = json!({"mode": "force"});
    let f = fleet(&[SYSTEM], args.clone(), false, op);
    let id = "88888888-8888-4888-8888-888888888888";
    let mut b = args.clone();
    b["actionId"] = json!(id);
    b["presence"] = fleet_presence(&key, &f, SYSTEM, id, "op2", T0);
    let (token, e) = effect(core.api(send("POST", "/heart/v1/lifecycle/restart", &b, operator(), "fr"), T0));
    assert!(matches!(e, Effect::Lifecycle { .. }), "a forced restart is destructive and runs on the fleet approval");
    let r = done(core.resume(token, Ok(json!({})), T0));
    assert_eq!(data(&r)["decision"]["presenceMethod"], "fleet");
}

// ---- release, reset and decommission ---------------------------------------

fn claim(core: &mut Core, code: &str, key: &str) -> Step {
    let body = json!({"claimToken": code, "ownerKey": {"kty": "OKP", "crv": "Ed25519", "x": OWNER_X}});
    let mut local = Caller::anonymous();
    local.local = true;
    core.api(send("POST", "/heart/v1/provisioning/claim", &body, local, key), T0)
}

fn claimed() -> Core {
    let mut core = new_core();
    let (token, _) = effect(claim(&mut core, CODE, "c1"));
    done(core.resume(token, Ok(json!({})), T0));
    core
}

/// Gives the owner things that belong to them: a grant, a subscription, a
/// consent, a schedule, a memory and a waiting Action.
fn furnish(core: &mut Core) -> String {
    let id = "99999999-9999-4999-8999-999999999999";
    let r = done(
        core.api(proved("PUT", "/heart/v1/access/grants/op", &json!({"role": "owner"}), id, operator(), "f1"), T0),
    );
    assert_eq!(data(&r)["status"], "succeeded");
    let r = call(
        core,
        "POST",
        "/heart/v1/subscriptions",
        &json!({"sink": "https://x.example/h", "types": ["heart.pulse"]}),
        operator(),
        "f2",
    );
    assert_eq!(r.status, 201);
    let r = call(
        core,
        "POST",
        "/heart/v1/consents",
        &json!({"purpose": "support", "recipient": "model-provider"}),
        operator(),
        "f3",
    );
    assert!(r.status == 200 || r.status == 201, "{}", r.json());
    let r = call(
        core,
        "POST",
        "/heart/v1/schedules",
        &json!({"kind": "operation", "at": "2030-01-01T00:00:00Z", "operation": {"method": "POST", "path": "/heart/v1/lifecycle/restart", "body": {}}}),
        operator(),
        "f4",
    );
    assert!(r.status == 201 || r.status == 202, "{}", r.json());
    let r = call(
        core,
        "POST",
        "/heart/v1/capabilities/com.acme.pump.set_speed/invoke",
        &json!({"arguments": {"litresPerMin": 4}}),
        operator(),
        "f5",
    );
    assert_eq!(r.status, 202);
    data(&r)["id"].as_str().unwrap().to_string()
}

/// Part 9 P3-CLAIM-OWNED (HC 3.14(8)): a claimed device refuses a second
/// claim, by code or by key exchange, until it is released or reset.
#[test]
fn p3_claim_owned_a_second_claim_answers_409() {
    let mut core = claimed();
    let r = done(claim(&mut core, CODE, "owned-1"));
    assert_eq!((r.status, r.json()["code"].clone()), (409, json!("conflict")), "{}", r.json());
    let mut local = Caller::anonymous();
    local.local = true;
    let r = done(core.api(
        send(
            "POST",
            "/heart/v1/provisioning/claim/start",
            &json!({"sid": b64url(&[2; 16]), "share": b64url(&[1; 32]),
            "ownerKey": {"kty": "OKP", "crv": "Ed25519", "x": OWNER_X}}),
            local,
            "owned-2",
        ),
        T0,
    ));
    assert_eq!(r.status, 409, "a key-exchange claim is refused too: {}", r.json());
    assert!(core.owner_authority().is_some(), "the first owner keeps the system");
}

#[test]
fn release_gives_the_system_up_and_takes_what_was_the_owners() {
    let mut core = new_core();
    let body = json!({"reason": "sold with the house"});
    let id = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa";
    let r = done(core.api(proved("POST", "/heart/v1/provisioning/release", &body, id, operator(), "r0"), T0));
    assert_eq!(r.status, 409, "nothing to release before a claim");
    let mut core = claimed();
    let waiting = furnish(&mut core);
    // Without proof: 400. An AI: never.
    assert_eq!(call(&mut core, "POST", "/heart/v1/provisioning/release", &body, operator(), "r1").status, 400);
    let ai = caller("agent", Kind::Ai, Level::Private, ALL);
    assert_eq!(call(&mut core, "POST", "/heart/v1/provisioning/release", &body, ai, "r2").status, 403);
    let (token, e) =
        effect(core.api(proved("POST", "/heart/v1/provisioning/release", &body, id, operator(), "r3"), T0));
    let Effect::ClaimCode { code, owner_changed } = e else { panic!("{e:?}") };
    assert!(owner_changed, "a host with a HEART Hub link renews it");
    assert!(code.len() >= 16 && code != CODE);
    let r = done(core.resume(token, Ok(json!({})), T0));
    assert_eq!(data(&r)["status"], "succeeded", "{}", r.json());
    assert_eq!(data(&r)["result"]["system"]["id"], SYSTEM, "the result is the public Card");
    assert!(core.owner_authority().is_none());
    let list = |core: &mut Core, path: &str| {
        done(core.api(Request::get(path, operator()), T0)).json()["items"].as_array().map_or(0, Vec::len)
    };
    assert_eq!(list(&mut core, "/heart/v1/subscriptions"), 0);
    assert_eq!(list(&mut core, "/heart/v1/consents"), 0);
    assert_eq!(list(&mut core, "/heart/v1/schedules"), 0);
    assert_eq!(list(&mut core, "/heart/v1/access/grants"), 0);
    let a = done(core.api(Request::get(&format!("/heart/v1/actions/{waiting}"), operator()), T0));
    assert_eq!(data(&a)["status"], "cancelled");
    // The old code is refused; the new one, shown at the device, claims.
    assert_eq!(done(claim(&mut core, CODE, "r4")).status, 401);
    let (token, _) = effect(claim(&mut core, &code, "r5"));
    done(core.resume(token, Ok(json!({})), T0));
    assert!(core.owner_authority().is_some());
}

#[test]
fn a_factory_reset_erases_personal_data_and_a_decommission_cannot_be_claimed() {
    for op in ["factory-reset", "decommission"] {
        let mut core = claimed();
        let waiting = furnish(&mut core);
        let id = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb";
        let path = format!("/heart/v1/lifecycle/{op}");
        let (token, e) =
            effect(core.api(proved("POST", &path, &json!({"reason": "returned"}), id, second(), "x1"), T0));
        assert!(matches!(e, Effect::Lifecycle { .. }));
        let step = core.resume(token, Ok(json!({})), T0);
        let code = match step {
            Step::Effect { token, effect: Effect::ClaimCode { code, owner_changed: true } } => {
                let r = done(core.resume(token, Ok(json!({})), T0));
                assert_eq!(data(&r)["status"], "succeeded");
                Some(code)
            }
            Step::Done(r) => {
                assert_eq!(data(&r)["status"], "succeeded");
                None
            }
            other @ Step::Effect { .. } => panic!("{op}: {:?}", effect(other).1),
        };
        assert!(core.owner_authority().is_none(), "{op}");
        // Personal data and every other Action are gone; this one stays.
        let a = done(core.api(Request::get(&format!("/heart/v1/actions/{waiting}"), operator()), T0));
        assert_eq!(a.status, 404, "{op}: erased");
        let a = done(core.api(Request::get(&format!("/heart/v1/actions/{id}"), operator()), T0));
        assert_eq!(a.status, 200);
        let consents = done(core.api(Request::get("/heart/v1/consents", operator()), T0)).json();
        assert_eq!(consents["items"].as_array().unwrap().len(), 0);
        match (op, code) {
            ("factory-reset", Some(code)) => {
                let (token, _) = effect(claim(&mut core, &code, "x2"));
                done(core.resume(token, Ok(json!({})), T0));
                assert!(core.owner_authority().is_some());
            }
            ("decommission", None) => {
                assert_eq!(done(claim(&mut core, CODE, "x3")).status, 409, "decommissioned");
            }
            (op, code) => panic!("{op}: {code:?}"),
        }
    }
}

// ---- polled values reach rules, Trials and metrics --------------------------

fn room() -> Value {
    json!({"name": "com.example.room.temperature", "kind": "property", "title": "Room temperature",
        "valueSchema": {"type": "number"}, "unit": "Cel", "privacy": "internal",
        "native": {"protocol": "modbus-tcp", "target": "unit:3", "request": {"function": 3, "register": 30001, "count": 1},
            "response": {"extract": {"value": {"from": "registers[0]", "scale": 0.1}}}}})
}

/// Answers every waiting effect: a poll of the room reads `tenths`, and any
/// other device request succeeds.
fn device(core: &mut Core, now: u64, tenths: u64) {
    loop {
        let effects = core.take_effects();
        if effects.is_empty() {
            return;
        }
        for (token, effect) in effects {
            let answer = match &effect {
                Effect::Native { native } if native["request"]["function"] == 3 => json!({"registers": [tenths]}),
                _ => json!({}),
            };
            let _ = core.resume(token, Ok(answer), now);
        }
    }
}

#[test]
fn a_rule_on_a_polled_value_fires() {
    let mut cfg = Config::example();
    cfg.custom = vec![room()];
    cfg.rules = vec![json!({"id": "too-hot", "enabled": true, "status": "adopted",
        "when": {"signal": "com.example.room.temperature", "op": ">", "value": 30},
        "then": {"raise": {"code": "hvac.too-hot", "severity": "warning"}}})];
    let mut core = Core::new(cfg, [2; 32], T0).unwrap();
    let alerts = |core: &mut Core| {
        let r = done(core.api(Request::get("/heart/v1/arrhythmias", operator()), T0 + 20_000)).json();
        r["items"].as_array().unwrap().iter().filter(|a| a["data"]["code"] == "hvac.too-hot").count()
    };
    core.tick(T0 + 6_000);
    device(&mut core, T0 + 6_000, 250);
    assert_eq!(alerts(&mut core), 0, "25.0 °C: the rule does not hold");
    core.tick(T0 + 12_000);
    device(&mut core, T0 + 12_000, 315);
    assert_eq!(alerts(&mut core), 1, "31.5 °C, read over Modbus: the rule fires");
}

#[test]
fn a_trials_expect_on_a_polled_value_is_judged() {
    const RAMP: &str = "com.example.aircon.set_ramp_rate";
    let mut cfg = Config::example();
    cfg.custom = vec![
        room(),
        json!({"name": RAMP, "kind": "command", "title": "Ramp rate",
        "inputSchema": {"type": "object", "required": ["ramp_rate"], "additionalProperties": false,
            "properties": {"ramp_rate": {"type": "number", "minimum": 0.5, "maximum": 5}}},
        "risk": "write", "privacy": "internal", "physical": false, "callers": ["human", "ai", "rule"],
        "native": {"protocol": "modbus-tcp", "target": "unit:3", "request": {"function": 6, "register": 40100, "value": "{{arguments.ramp_rate}}"}}}),
    ];
    cfg.allowlist = vec![json!({"target": RAMP, "initiators": ["ai"],
        "envelope": {"arguments": {"ramp_rate": {"min": 1.0, "max": 3.0, "maxStep": 0.5}}, "maxPerDay": 4}})];
    cfg.autonomy_level = 5;
    let mut core = Core::new(cfg, [3; 32], T0).unwrap();
    core.setting(RAMP, &json!({"ramp_rate": 2.0}), T0);
    let proposal = json!({"id": "7a2b3c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d", "target": RAMP, "arguments": {"ramp_rate": 1.6},
        "expect": [{"signal": "com.example.room.temperature", "op": "<", "value": 24, "withinSec": 3600}],
        "undoIf": {"any": [{"signal": "com.example.room.temperature", "op": ">", "value": 35}]},
        "basis": "A gentler ramp keeps the room cooler.", "brain": {"tier": "cloud"}});
    let action = core.propose(&proposal, T0).unwrap();
    device(&mut core, T0, 260);
    let trial = |core: &mut Core| {
        let id = core.trial_of_action(&action).unwrap();
        core.trial(&id, Level::Private).unwrap()["data"].clone()
    };
    assert_eq!(trial(&mut core)["state"], "running");
    // The Core reads the room itself, over Modbus: 23.1 °C holds the expectation.
    core.tick(T0 + 60_000);
    device(&mut core, T0 + 60_000, 231);
    core.tick(T0 + 120_000);
    device(&mut core, T0 + 120_000, 231);
    let t = trial(&mut core);
    assert_eq!(t["state"], "kept", "{t}");
    assert_eq!(t["steps"][0]["checks"][0]["observed"], 23.1);
}
