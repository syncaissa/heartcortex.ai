//! The modules `software`, `artifacts` and `schedules` (API Standard 13.1,
//! 13.2 rules 4, 16 and 17, and the deferred actions of 6.3): happy paths,
//! scopes, the Valve, the gate, Stop, every bound, signature refusals, and a
//! schedule passing the gate again as its author when it fires.
use ed25519_dalek::{Signer, SigningKey};
use heart_core::{Caller, Config, Core, Effect, Kind, Level, Request, Response, Step};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};

const T0: u64 = 1_794_000_000_000; // 2026-11-06T21:20:00Z
const MIN: u64 = 60_000;
const PAYLOAD: &[u8] = b"pump firmware 1.5.0";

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

const ALL: &[&str] =
    &["heart.read", "heart.configure", "heart.operate", "heart.approve", "heart.tend", "heart.admin", "heart.invoke"];

fn operator() -> Caller {
    caller("op", Kind::Human, Level::Private, ALL)
}

fn second() -> Caller {
    caller("op2", Kind::Human, Level::Private, ALL)
}

fn reader() -> Caller {
    caller("reader", Kind::Human, Level::Internal, &["heart.read"])
}

fn peer() -> Caller {
    caller("peer", Kind::Peer, Level::Internal, ALL)
}

fn agent() -> Caller {
    caller("agent", Kind::Ai, Level::Internal, ALL)
}

fn key() -> SigningKey {
    SigningKey::from_bytes(&[5; 32])
}

fn b64url(bytes: &[u8]) -> String {
    heart_core::codec::encode(bytes).replace('+', "-").replace('/', "_").trim_end_matches('=').to_string()
}

fn hex(bytes: &[u8]) -> String {
    Sha256::digest(bytes).iter().map(|b| format!("{b:02x}")).collect()
}

fn manifest(version: &str) -> Value {
    json!({"name": "pump-fw", "version": version, "kind": "firmware", "sizeBytes": PAYLOAD.len(),
        "sha256": hex(PAYLOAD), "payload": format!("pump-{version}.bin"), "channel": "stable"})
}

fn signed_by(k: &SigningKey, m: &Value) -> Value {
    json!({"manifest": m, "signature": b64url(&k.sign(heart_core::jcs::to_string(m).as_bytes()).to_bytes())})
}

fn offers() -> Value {
    let forged = SigningKey::from_bytes(&[6; 32]);
    json!({"updates": [
        signed_by(&key(), &manifest("1.5.0")),
        {"manifest": manifest("1.6.0-beta")},
        signed_by(&forged, &manifest("1.7.0")),
        signed_by(&key(), &json!({"name": "pump-fw", "version": "9", "payload": "../../etc/passwd",
            "sha256": hex(PAYLOAD), "sizeBytes": 1})),
        signed_by(&key(), &json!({"name": "pump-fw", "version": "8", "payload": "x.bin", "channel": "beta",
            "sha256": hex(PAYLOAD), "sizeBytes": PAYLOAD.len()})),
    ]})
}

fn config() -> Config {
    let mut cfg = Config::example();
    let mut list = cfg.card["modules"].as_array().cloned().unwrap();
    for m in ["software", "artifacts", "schedules"] {
        list.push(json!(m));
    }
    cfg.card["modules"] = json!(list);
    cfg.card["capabilities"] = json!([
        {"name": "flush", "title": "Flush lines", "risk": "write", "privacy": "public", "callers": ["human", "peer", "ai", "rule"]},
        {"name": "purge", "title": "Purge tank", "risk": "destructive", "privacy": "public", "callers": ["human", "peer"]},
        {"name": "internal-only", "risk": "write", "privacy": "private", "callers": ["human"]}
    ]);
    cfg.modules = json!({
        "software": {"packages": [{"name": "pump-fw", "version": "1.4.2", "kind": "firmware"}],
            "channel": "stable", "bootSlot": "A", "keys": [b64url(key().verifying_key().as_bytes())],
            "rollback": true, "updates": 3,
            "sbom": {"spdxVersion": "SPDX-2.3", "name": "pump", "packages": []}},
        "artifacts": {"maxCount": 3, "maxTotalBytes": 64, "maxFileBytes": 40},
        "schedules": {"max": 4, "minIntervalSec": 60, "runs": 3, "graceSec": 120}
    });
    cfg.allowlist = vec![json!({"target": "flush", "initiators": ["peer"]})];
    cfg
}

fn new_core() -> Core {
    Core::new(config(), [9; 32], T0).unwrap()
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

fn get(core: &mut Core, path: &str, who: Caller) -> Response {
    done(core.api(Request::get(path, who), T0))
}

fn send(method: &str, path: &str, body: &Value, who: Caller, key: Option<&str>) -> Request {
    let mut r = Request::json(method, path, body, who);
    r.idempotency_key = key.map(|k| format!("key-{k}-0000"));
    r
}

fn items(r: &Response) -> Vec<Value> {
    assert_eq!(r.status, 200, "{}", String::from_utf8_lossy(&r.body));
    r.json()["items"].as_array().cloned().unwrap()
}

fn digest_for(core: &mut Core, id: &str, operation: &str, args: &Value) -> String {
    let card = get(core, "/heart/v1/card", operator()).json();
    let canon = json!({"system": card["data"]["system"]["id"], "id": id, "operation": operation,
        "arguments": args, "physical": false});
    Sha256::digest(heart_core::jcs::to_string(&canon).as_bytes()).iter().map(|b| format!("{b:02x}")).collect()
}

/// A person's own request with proof of presence, in one call (6.3 rule 3).
fn proved(core: &mut Core, method: &str, path: &str, body: &Value, id: &str, key: &str) -> Request {
    let presence = digest_for(core, id, &format!("{method} {path}"), body);
    let mut b = body.clone();
    b["actionId"] = json!(id);
    let mut who = operator();
    who.presence = Some(presence);
    send(method, path, &b, who, Some(key))
}

fn approve(core: &mut Core, action: &str, now: u64) -> Step {
    let digest = get(core, &format!("/heart/v1/actions/{action}"), operator()).json()["data"]["digest"].clone();
    let mut who = second();
    who.presence = digest.as_str().map(ToString::to_string);
    core.api(
        Request::json("POST", &format!("/heart/v1/actions/{action}/decision"), &json!({"decision": "approve"}), who),
        now,
    )
}

fn action(core: &mut Core, id: &str) -> Value {
    get(core, &format!("/heart/v1/actions/{id}"), operator()).json()["data"].clone()
}

fn rhythm_has(core: &mut Core, name: &str) -> bool {
    let mut r = Request::get("/heart/v1/rhythm", operator());
    r.query.push(("limit".to_string(), "500".to_string()));
    done(core.api(r, T0)).json()["items"].as_array().unwrap().iter().any(|m| m["data"]["name"] == name)
}

const A1: &str = "0f1d2c3b-4a59-4e68-8f7a-0b1c2d3e4f51";
const A2: &str = "0f1d2c3b-4a59-4e68-8f7a-0b1c2d3e4f52";
const A3: &str = "0f1d2c3b-4a59-4e68-8f7a-0b1c2d3e4f53";

// ---- not offered -----------------------------------------------------------

#[test]
fn every_operation_is_501_when_its_module_is_not_offered() {
    let mut core = Core::new(Config::example(), [1; 32], T0).unwrap();
    let id = "/11111111-2222-4333-8444-555555555555";
    for (method, path) in [
        ("GET", "/heart/v1/software".to_string()),
        ("GET", "/heart/v1/software/sbom".to_string()),
        ("GET", "/heart/v1/software/updates".to_string()),
        ("POST", "/heart/v1/software/updates".to_string()),
        ("GET", format!("/heart/v1/software/updates{id}")),
        ("POST", "/heart/v1/software/rollback".to_string()),
        ("GET", "/heart/v1/artifacts".to_string()),
        ("POST", "/heart/v1/artifacts".to_string()),
        ("GET", format!("/heart/v1/artifacts{id}")),
        ("DELETE", format!("/heart/v1/artifacts{id}")),
        ("GET", format!("/heart/v1/artifacts{id}/content")),
        ("GET", "/heart/v1/schedules".to_string()),
        ("POST", "/heart/v1/schedules".to_string()),
        ("GET", format!("/heart/v1/schedules{id}")),
        ("DELETE", format!("/heart/v1/schedules{id}")),
    ] {
        let r = done(core.api(send(method, &path, &json!({}), operator(), Some("key-12345")), T0));
        assert_eq!(r.status, 501, "{method} {path}");
    }
}

#[test]
fn bad_module_settings_are_refused_at_start() {
    for bad in [
        json!({"software": {"packages": [{"name": "a"}]}}),
        json!({"software": {"packages": [{"name": "a", "version": "1", "kind": "gizmo"}]}}),
        json!({"software": {"keys": ["not-a-key"]}}),
        json!({"software": {"sbom": {"hello": "world"}}}),
    ] {
        let mut cfg = Config::example();
        cfg.modules = bad.clone();
        assert!(Core::new(cfg, [1; 32], T0).is_err(), "{bad}");
    }
}

// ---- software --------------------------------------------------------------

#[test]
fn software_and_sbom_are_shown_at_the_callers_clearance() {
    let mut core = new_core();
    let r = get(&mut core, "/heart/v1/software", reader());
    assert_eq!(r.json()["type"], "heart.software");
    assert_eq!(r.json()["data"]["packages"], json!([{"name": "pump-fw", "version": "1.4.2", "kind": "firmware"}]));
    assert_eq!(r.json()["data"]["bootSlot"], "A");
    let public = get(&mut core, "/heart/v1/software", Caller::anonymous()).json();
    assert!(public["data"].get("packages").is_none(), "{public}");
    assert_eq!(get(&mut core, "/heart/v1/software/sbom", Caller::anonymous()).status, 403);
    let sbom = get(&mut core, "/heart/v1/software/sbom", reader());
    assert_eq!((sbom.status, sbom.json()["spdxVersion"].clone()), (200, json!("SPDX-2.3")));
    let mut cfg = config();
    cfg.modules["software"].as_object_mut().unwrap().remove("sbom");
    let mut bare = Core::new(cfg, [1; 32], T0).unwrap();
    assert_eq!(get(&mut bare, "/heart/v1/software/sbom", reader()).status, 404);
}

#[test]
fn available_updates_say_which_are_signed() {
    let mut core = new_core();
    let (t, e) = effect(core.api(Request::get("/heart/v1/software/updates", reader()), T0));
    assert!(matches!(e, Effect::UpdateCheck));
    let r = done(core.resume(t, Ok(offers()), T0));
    let data = r.json()["data"].clone();
    let shown: Vec<(String, bool)> = data["available"]
        .as_array()
        .unwrap()
        .iter()
        .map(|a| (a["version"].as_str().unwrap().to_string(), a["signed"] == true))
        .collect();
    assert_eq!(
        shown,
        [("1.5.0".to_string(), true), ("1.6.0-beta".to_string(), false), ("1.7.0".to_string(), false)],
        "unsafe payload names and other channels are not offered"
    );
    assert_eq!(data["updatePolicy"], json!({"auto": "none"}));
    assert_eq!(data["channel"], "stable");
    // The source cannot be reached: the answer says so.
    let (t, _) = effect(core.api(Request::get("/heart/v1/software/updates", reader()), T0));
    assert_eq!(done(core.resume(t, Err("timeout: update source".into()), T0)).status, 504);
}

/// Runs a proved update through its effects, answering each as given.
fn install(core: &mut Core, version: &str, id: &str, download: Value, installed: Value) -> Response {
    let body = json!({"version": version});
    let req = proved(core, "POST", "/heart/v1/software/updates", &body, id, &format!("upd-{id}"));
    let (t, e) = match core.api(req, T0) {
        Step::Done(r) => return r,
        Step::Effect { token, effect } => (token, effect),
    };
    assert!(matches!(e, Effect::UpdateCheck));
    let step = core.resume(t, Ok(offers()), T0);
    let (t, e) = match step {
        Step::Done(r) => return r,
        Step::Effect { token, effect } => (token, effect),
    };
    let Effect::UpdateDownload { manifest, action, .. } = e else { panic!("{e:?}") };
    assert_eq!(action, id);
    assert_eq!(manifest["version"], version);
    let step = core.resume(t, Ok(download), T0);
    let (t, e) = match step {
        Step::Done(r) => return r,
        Step::Effect { token, effect } => (token, effect),
    };
    assert!(matches!(e, Effect::UpdateInstall { .. }));
    // Installing: it can no longer be cancelled.
    let a = action_of(core, id);
    assert_eq!((a["status"].clone(), a["cancellable"].clone()), (json!("running"), json!(false)));
    let cancel = done(core.api(
        Request::json("POST", &format!("/heart/v1/actions/{id}/decision"), &json!({"decision": "cancel"}), second()),
        T0,
    ));
    assert_eq!(cancel.status, 409, "never cancelled while installing");
    done(core.resume(t, Ok(installed), T0))
}

fn action_of(core: &mut Core, id: &str) -> Value {
    action(core, id)
}

fn good_download() -> Value {
    json!({"sha256": hex(PAYLOAD), "sizeBytes": PAYLOAD.len()})
}

#[test]
fn a_signed_update_installs_after_proof_and_can_be_rolled_back() {
    let mut core = new_core();
    // Scope, key and body are checked first.
    let body = json!({"version": "1.5.0"});
    assert_eq!(
        done(core.api(send("POST", "/heart/v1/software/updates", &body, reader(), Some("k-123456")), T0)).status,
        403
    );
    assert_eq!(done(core.api(send("POST", "/heart/v1/software/updates", &body, operator(), None), T0)).status, 400);
    for bad in [json!({}), json!({"version": "1.5.0", "force": true}), json!({"version": "1.5.0", "sha256": "abc"})] {
        let r =
            done(core.api(send("POST", "/heart/v1/software/updates", &bad, operator(), Some(&format!("k-{bad}"))), T0));
        assert_eq!(r.status, 400, "{bad}");
    }
    let r =
        done(core.api(
            send("POST", "/heart/v1/software/updates", &json!({"version": "1.4.2"}), operator(), Some("k-same")),
            T0,
        ));
    assert_eq!(r.status, 409, "already installed");
    // Installing firmware is destructive: without proof, the person's request waits.
    let r = done(core.api(send("POST", "/heart/v1/software/updates", &body, operator(), Some("k-wait")), T0));
    assert_eq!((r.status, r.json()["data"]["status"].clone()), (202, json!("awaiting-approval")));
    assert_eq!(r.json()["data"]["risk"], "destructive");
    // No earlier version yet.
    let r = done(core.api(send("POST", "/heart/v1/software/rollback", &json!({}), operator(), Some("rb-none")), T0));
    assert_eq!(r.status, 409);
    // With proof it runs: check, download, verify, install.
    let r = install(&mut core, "1.5.0", A1, good_download(), json!({"installed": true}));
    assert_eq!(r.status, 200, "{}", String::from_utf8_lossy(&r.body));
    let a = r.json()["data"].clone();
    assert_eq!(a["status"], "succeeded");
    assert_eq!(a["operation"], "POST /heart/v1/software/updates");
    let u = &a["result"];
    assert_eq!(
        (u["status"].clone(), u["signatureVerified"].clone(), u["fromVersion"].clone()),
        (json!("succeeded"), json!(true), json!("1.4.2"))
    );
    let shown = get(&mut core, &format!("/heart/v1/software/updates/{}", u["id"].as_str().unwrap()), reader());
    assert_eq!(shown.json()["type"], "heart.update");
    assert_eq!(shown.json()["data"]["targetVersion"], "1.5.0");
    assert_eq!(get(&mut core, "/heart/v1/software", reader()).json()["data"]["packages"][0]["version"], "1.5.0");
    assert!(get(&mut core, "/heart/v1/software", reader()).json()["data"]["lastUpdate"].is_string());
    assert!(rhythm_has(&mut core, "system.update.installed"));
    assert_eq!(get(&mut core, "/heart/v1/software/updates/11111111-2222-4333-8444-555555555555", reader()).status, 404);
    // Rollback is a write: the person's request runs at once.
    let (t, e) = effect(core.api(
        send("POST", "/heart/v1/software/rollback", &json!({"reason": "flow too low"}), operator(), Some("rb-1")),
        T0,
    ));
    let Effect::Rollback { package, version, .. } = e else { panic!() };
    assert_eq!((package.as_str(), version.as_str()), ("pump-fw", "1.4.2"));
    let r = done(core.resume(t, Ok(json!({})), T0));
    assert_eq!(
        (r.status, r.json()["data"]["kind"].clone(), r.json()["data"]["status"].clone()),
        (200, json!("rollback"), json!("succeeded"))
    );
    assert_eq!(get(&mut core, "/heart/v1/software", reader()).json()["data"]["packages"][0]["version"], "1.4.2");
    // Only one step back.
    let r = done(core.api(send("POST", "/heart/v1/software/rollback", &json!({}), operator(), Some("rb-2")), T0));
    assert_eq!(r.status, 409);
    // A peer's rollback waits for a person.
    let r = install(&mut core, "1.5.0", A2, good_download(), json!({"installed": true}));
    assert_eq!(r.json()["data"]["status"], "succeeded");
    let r = done(core.api(send("POST", "/heart/v1/software/rollback", &json!({}), peer(), Some("rb-peer")), T0));
    assert_eq!((r.status, r.json()["data"]["status"].clone()), (202, json!("awaiting-approval")));
}

#[test]
fn unsigned_forged_and_tampered_updates_are_never_installed() {
    for (version, id) in [("1.6.0-beta", A1), ("1.7.0", A2)] {
        let mut core = new_core();
        let r = install(&mut core, version, id, good_download(), json!({"installed": true}));
        assert_eq!((r.status, r.json()["code"].clone()), (403, json!("signature-invalid")), "{version}");
        assert_eq!(action(&mut core, id)["status"], "failed");
    }
    let mut core = new_core();
    let r = install(&mut core, "1.7.0", A1, good_download(), json!({"installed": true}));
    assert_eq!(r.status, 403);
    assert!(rhythm_has(&mut core, "security.update.refused"));
    // Seen unsigned at the last check: refused before anyone is asked.
    let r =
        done(core.api(
            send("POST", "/heart/v1/software/updates", &json!({"version": "1.7.0"}), peer(), Some("peer-u-1")),
            T0,
        ));
    assert_eq!((r.status, r.json()["code"].clone()), (403, json!("signature-invalid")));
    // The payload does not match its signed manifest.
    let r = install(&mut core, "1.5.0", A3, json!({"sha256": hex(b"evil"), "sizeBytes": PAYLOAD.len()}), json!({}));
    assert_eq!((r.status, r.json()["code"].clone()), (403, json!("signature-invalid")));
    assert_eq!(get(&mut core, "/heart/v1/software", reader()).json()["data"]["packages"][0]["version"], "1.4.2");
    // Not offered at all.
    let r = install(&mut core, "2.0.0", "0f1d2c3b-4a59-4e68-8f7a-0b1c2d3e4f54", good_download(), json!({}));
    assert_eq!(r.status, 404);
}

#[test]
fn a_failed_install_is_rolled_back_and_stop_cancels_a_download() {
    let mut core = new_core();
    let r = install(
        &mut core,
        "1.5.0",
        A1,
        good_download(),
        json!({"installed": false, "rolledBack": true, "error": "flash write failed"}),
    );
    let a = r.json()["data"].clone();
    assert_eq!((a["status"].clone(), a["result"]["status"].clone()), (json!("failed"), json!("rolled-back")));
    assert_eq!(get(&mut core, "/heart/v1/software", reader()).json()["data"]["packages"][0]["version"], "1.4.2");
    // A peer's update, approved, then Stop while it downloads.
    let r =
        done(core.api(
            send("POST", "/heart/v1/software/updates", &json!({"version": "1.5.0"}), peer(), Some("peer-up-1")),
            T0,
        ));
    let id = r.json()["data"]["id"].as_str().unwrap().to_string();
    let (t, _) = effect(approve(&mut core, &id, T0));
    let (t2, e) = effect(core.resume(t, Ok(offers()), T0));
    assert!(matches!(e, Effect::UpdateDownload { .. }));
    assert_eq!(action(&mut core, &id)["cancellable"], true);
    // A second update cannot start meanwhile.
    let req = proved(&mut core, "POST", "/heart/v1/software/updates", &json!({"version": "1.5.0"}), A2, "busy-1");
    let r = done(core.api(req, T0));
    assert_eq!(r.status, 409);
    core.stop_autonomy();
    assert!(core.cancel_requested(&id));
    let r = done(core.resume(t2, Ok(json!({"cancelled": true})), T0));
    assert_eq!(r.json()["data"]["status"], "cancelled");
    assert_eq!(r.json()["data"]["result"]["status"], "cancelled");
    // Stopped: a peer's update is refused outright.
    let r =
        done(core.api(
            send("POST", "/heart/v1/software/updates", &json!({"version": "1.5.0"}), peer(), Some("peer-up-2")),
            T0,
        ));
    assert_eq!((r.status, r.json()["code"].clone()), (409, json!("autonomy-stopped")));
}

#[test]
fn update_records_are_bounded() {
    let mut core = new_core();
    for (i, id) in [A1, A2, A3, "0f1d2c3b-4a59-4e68-8f7a-0b1c2d3e4f54"].iter().enumerate() {
        let r = install(&mut core, "1.5.0", id, json!({"sha256": hex(b"evil"), "sizeBytes": 1}), json!({}));
        assert_eq!(r.status, 403, "run {i}");
    }
    let snapshot: Value = serde_json::from_slice(&core.snapshot()).unwrap();
    assert_eq!(snapshot["updates"].as_array().unwrap().len(), 3);
}

// ---- artifacts -------------------------------------------------------------

fn upload(core: &mut Core, body: &Value, who: Caller, key: &str) -> Step {
    core.api(send("POST", "/heart/v1/artifacts", body, who, Some(key)), T0)
}

fn stored(core: &mut Core, body: &Value, key: &str) -> String {
    let (t, e) = effect(upload(core, body, operator(), key));
    let Effect::ArtifactPut { id, content } = e else { panic!() };
    assert_eq!(heart_core::codec::encode(&content), body["content"].as_str().unwrap());
    let r = done(core.resume(t, Ok(json!({})), T0));
    assert_eq!(r.status, 201, "{}", String::from_utf8_lossy(&r.body));
    assert!(r.headers.iter().any(|(k, v)| k == "Location" && v.ends_with(&id)));
    id
}

#[test]
fn artifacts_store_list_download_and_delete() {
    let mut core = new_core();
    let content = heart_core::codec::encode(b"level,flow\n3,12\n");
    let body =
        json!({"kind": "report", "content": content, "mediaType": "text/csv", "sha256": hex(b"level,flow\n3,12\n")});
    assert_eq!(done(upload(&mut core, &body, reader(), "art-r")).status, 403, "needs heart.configure");
    assert_eq!(
        done(core.api(send("POST", "/heart/v1/artifacts", &body, operator(), None), T0)).status,
        400,
        "needs a key"
    );
    let id = stored(&mut core, &body, "art-1");
    let list = items(&get(&mut core, "/heart/v1/artifacts", reader()));
    assert_eq!(list.len(), 1);
    assert_eq!(list[0]["type"], "heart.artifact");
    assert_eq!(list[0]["data"]["privacy"], "internal");
    assert_eq!(list[0]["data"]["sizeBytes"], 16);
    let public = items(&get(&mut core, "/heart/v1/artifacts", Caller::anonymous()));
    assert!(public.is_empty(), "an internal file is not listed publicly");
    let one = get(&mut core, &format!("/heart/v1/artifacts/{id}"), reader());
    assert_eq!(one.json()["data"]["mediaType"], "text/csv");
    let (t, e) = effect(core.api(Request::get(&format!("/heart/v1/artifacts/{id}/content"), reader()), T0));
    assert!(matches!(e, Effect::ArtifactGet { .. }));
    let r = done(core.resume(t, Ok(json!({"content": content})), T0));
    assert_eq!((r.status, r.content_type.as_str(), r.body.as_slice()), (200, "text/csv", &b"level,flow\n3,12\n"[..]));
    assert!(r.headers.iter().any(|(k, v)| k == "Accept-Ranges" && v == "bytes"));
    assert!(r.headers.iter().any(|(k, v)| k == "ETag" && v.contains(&hex(b"level,flow\n3,12\n"))));
    // Bytes that no longer match their digest are never sent.
    let (t, _) = effect(core.api(Request::get(&format!("/heart/v1/artifacts/{id}/content"), reader()), T0));
    let r = done(core.resume(t, Ok(json!({"content": heart_core::codec::encode(b"tampered")})), T0));
    assert_eq!(r.status, 500);
    assert!(items(&get(&mut core, "/heart/v1/arrhythmias", reader()))
        .iter()
        .any(|a| a["data"]["code"] == "system.storage-corrupt"));
    // Delete.
    let (t, e) =
        effect(core.api(send("DELETE", &format!("/heart/v1/artifacts/{id}"), &json!({}), operator(), None), T0));
    assert!(matches!(e, Effect::ArtifactDelete { .. }));
    assert_eq!(done(core.resume(t, Ok(json!({})), T0)).status, 204);
    assert_eq!(get(&mut core, &format!("/heart/v1/artifacts/{id}"), reader()).status, 404);
    assert_eq!(
        done(core.api(send("DELETE", &format!("/heart/v1/artifacts/{id}"), &json!({}), operator(), None), T0)).status,
        404
    );
}

#[test]
fn artifact_privacy_hides_files_above_the_callers_clearance() {
    let mut core = new_core();
    let id = stored(&mut core, &json!({"kind": "recording", "content": "c2VjcmV0", "privacy": "private"}), "art-p");
    assert!(items(&get(&mut core, "/heart/v1/artifacts", reader())).is_empty());
    assert_eq!(get(&mut core, &format!("/heart/v1/artifacts/{id}"), reader()).status, 404);
    assert_eq!(get(&mut core, &format!("/heart/v1/artifacts/{id}/content"), reader()).status, 404);
    let r = done(core.api(send("DELETE", &format!("/heart/v1/artifacts/{id}"), &json!({}), peer(), None), T0));
    assert_eq!(r.status, 404, "a peer at internal cannot learn it exists");
    assert_eq!(items(&get(&mut core, "/heart/v1/artifacts", operator())).len(), 1);
    // The level cannot be above the uploader's clearance, nor never-share.
    let r =
        done(upload(&mut core, &json!({"kind": "other", "content": "eA==", "privacy": "private"}), peer(), "art-peer"));
    assert_eq!(r.status, 403);
    let r = done(upload(
        &mut core,
        &json!({"kind": "other", "content": "eA==", "privacy": "never-share"}),
        operator(),
        "art-ns",
    ));
    assert_eq!(r.status, 400);
}

#[test]
fn artifact_uploads_are_checked_and_the_store_is_bounded() {
    let mut core = new_core();
    for (body, status) in [
        (json!({"kind": "report", "content": "eA==", "sha256": hex(b"y")}), 400),
        (json!({"kind": "report", "content": "not base64!"}), 400),
        (json!({"kind": "poster", "content": "eA=="}), 400),
        (json!({"kind": "report", "content": "eA==", "mediaType": "csv"}), 400),
        (json!({"kind": "report", "content": "eA==", "expiresAt": "2020-01-01T00:00:00Z"}), 400),
        (json!({"kind": "report", "content": "eA==", "colour": "red"}), 400),
        (json!({"kind": "report", "content": heart_core::codec::encode(&[0u8; 41])}), 422),
    ] {
        assert_eq!(done(upload(&mut core, &body, operator(), &format!("bad-{body}"))).status, status, "{body}");
    }
    // 64 bytes in all, at most 3 files.
    stored(&mut core, &json!({"kind": "report", "content": heart_core::codec::encode(&[1u8; 40])}), "fill-1");
    let r = done(upload(
        &mut core,
        &json!({"kind": "report", "content": heart_core::codec::encode(&[2u8; 30])}),
        operator(),
        "fill-2",
    ));
    assert_eq!(r.status, 409, "bytes");
    stored(&mut core, &json!({"kind": "report", "content": "eA=="}), "fill-3");
    stored(&mut core, &json!({"kind": "report", "content": "eQ=="}), "fill-4");
    assert_eq!(
        done(upload(&mut core, &json!({"kind": "report", "content": "eg=="}), operator(), "fill-5")).status,
        409,
        "count"
    );
    // A failed write leaves nothing behind.
    let mut core = new_core();
    let (t, _) = effect(upload(&mut core, &json!({"kind": "report", "content": "eA=="}), operator(), "fail-1"));
    assert_eq!(done(core.resume(t, Err("disk full".into()), T0)).status, 502);
    assert!(items(&get(&mut core, "/heart/v1/artifacts", operator())).is_empty());
    assert!(core.artifact_ids().is_empty());
}

#[test]
fn artifacts_expire_and_a_peer_upload_waits_for_a_person() {
    let mut core = new_core();
    let at = heart_core::time::rfc3339(T0 + 10 * MIN);
    let id = stored(&mut core, &json!({"kind": "export", "content": "eA==", "expiresAt": at}), "exp-1");
    core.tick(T0 + 11 * MIN);
    let later = core.take_effects();
    assert!(later.iter().any(|(_, e)| matches!(e, Effect::ArtifactDelete { id: x } if *x == id)), "{later:?}");
    assert!(core.artifact_ids().is_empty());
    let r = done(upload(&mut core, &json!({"kind": "report", "content": "eA=="}), peer(), "peer-art"));
    assert_eq!((r.status, r.json()["data"]["status"].clone()), (202, json!("awaiting-approval")));
    // A DELETE may carry a key: a retry finds the same Action.
    let id = stored(&mut core, &json!({"kind": "report", "content": "eA=="}), "art-k");
    let path = format!("/heart/v1/artifacts/{id}");
    let first = done(core.api(send("DELETE", &path, &json!({}), peer(), Some("del-key-1")), T0)).json();
    let again = done(core.api(send("DELETE", &path, &json!({}), peer(), Some("del-key-1")), T0)).json();
    assert_eq!(first["data"]["id"], again["data"]["id"]);
    assert_eq!(first["data"]["status"], "awaiting-approval");
}

// ---- schedules -------------------------------------------------------------

fn at(ms: u64) -> String {
    heart_core::time::rfc3339(ms)
}

fn flush_later(when: u64) -> Value {
    json!({"kind": "operation", "at": at(when),
        "operation": {"method": "POST", "path": "/heart/v1/capabilities/flush/invoke", "body": {"arguments": {}}}})
}

fn create(core: &mut Core, body: &Value, who: Caller, key: &str) -> Response {
    done(core.api(send("POST", "/heart/v1/schedules", body, who, Some(key)), T0))
}

fn runs(core: &mut Core, id: &str) -> Vec<Value> {
    get(core, &format!("/heart/v1/schedules/{id}"), operator()).json()["data"]["runs"]
        .as_array()
        .cloned()
        .unwrap_or_default()
}

/// Runs what the Core started on its own, answering each effect `Ok`.
fn drain(core: &mut Core, now: u64) -> usize {
    let list = core.take_effects();
    let n = list.len();
    for (t, _) in list {
        let _ = core.resume(t, Ok(json!({})), now);
    }
    n
}

#[test]
fn a_persons_schedule_fires_once_as_a_new_action() {
    let mut core = new_core();
    let r = create(&mut core, &flush_later(T0 + 5 * MIN), operator(), "s-1");
    assert_eq!(r.status, 201, "{}", String::from_utf8_lossy(&r.body));
    let s = r.json()["data"].clone();
    assert_eq!(
        (s["status"].clone(), s["initiator"]["kind"].clone(), s["adoptedBy"].clone()),
        (json!("adopted"), json!("human"), json!("op"))
    );
    assert_eq!(s["nextRunAt"], at(T0 + 5 * MIN));
    let id = s["id"].as_str().unwrap().to_string();
    let public = get(&mut core, &format!("/heart/v1/schedules/{id}"), Caller::anonymous()).json();
    assert!(public["data"].get("operation").is_none() && public["data"].get("at").is_none(), "{public}");
    assert_eq!(items(&get(&mut core, "/heart/v1/schedules", reader())).len(), 1);
    core.tick(T0 + 4 * MIN);
    assert!(runs(&mut core, &id).is_empty());
    core.tick(T0 + 5 * MIN);
    let r = runs(&mut core, &id);
    assert_eq!(r.len(), 1);
    let a = action(&mut core, r[0]["actionId"].as_str().unwrap());
    assert_eq!(
        (a["capability"].clone(), a["initiator"]["id"].clone(), a["scheduleId"].clone()),
        (json!("flush"), json!("op"), json!(id))
    );
    assert_eq!(drain(&mut core, T0 + 5 * MIN), 1);
    assert_eq!(action(&mut core, r[0]["actionId"].as_str().unwrap())["status"], "succeeded");
    // Once only.
    core.tick(T0 + 60 * MIN);
    assert_eq!(runs(&mut core, &id).len(), 1);
    assert!(get(&mut core, &format!("/heart/v1/schedules/{id}"), operator()).json()["data"].get("nextRunAt").is_none());
    assert!(rhythm_has(&mut core, "tending.schedule.fired"));
}

#[test]
fn schedules_are_checked_whole_before_anyone_approves() {
    let mut core = new_core();
    let op = json!({"method": "POST", "path": "/heart/v1/capabilities/flush/invoke", "body": {"arguments": {}}});
    for (body, status) in [
        (json!({"kind": "operation", "cron": "* * * * *", "at": at(T0 + MIN), "operation": op}), 400),
        (json!({"kind": "operation", "operation": op}), 400),
        (json!({"kind": "operation", "at": at(T0 - MIN), "operation": op}), 400),
        (json!({"kind": "operation", "cron": "0 0 30 2 *", "operation": op}), 400),
        (json!({"kind": "operation", "cron": "61 * * * *", "operation": op}), 400),
        (json!({"kind": "operation", "cron": "0 * * * *", "timezone": "Europe/Berlin", "operation": op}), 400),
        (
            json!({"kind": "operation", "at": at(T0 + MIN), "operation": {"method": "POST", "path": "/heart/v1/nothing"}}),
            404,
        ),
        (
            json!({"kind": "operation", "at": at(T0 + MIN), "operation": {"method": "POST", "path": "/heart/v1/schedules", "body": {}}}),
            400,
        ),
        (
            json!({"kind": "operation", "at": at(T0 + MIN), "operation": {"method": "POST", "path": "/heart/v1/capabilities/flush/invoke", "body": {"arguments": {}, "actionId": A1}}}),
            400,
        ),
        (
            json!({"kind": "operation", "at": at(T0 + MIN), "operation": {"method": "POST", "path": "/heart/v1/capabilities/nothing/invoke"}}),
            404,
        ),
        (
            json!({"kind": "operation", "at": at(T0 + MIN), "operation": {"method": "PATCH", "path": "/heart/v1/config", "body": {}}}),
            501,
        ),
        (json!({"kind": "maintenance-window", "at": at(T0 + MIN)}), 422),
        (json!({"kind": "maintenance-window", "at": at(T0 + MIN), "durationSec": 999_999}), 422),
        (json!({"kind": "holiday", "at": at(T0 + MIN)}), 400),
    ] {
        assert_eq!(create(&mut core, &body, operator(), &format!("bad-{body}")).status, status, "{body}");
    }
    // Faster than the system allows.
    let mut cfg = config();
    cfg.modules["schedules"]["minIntervalSec"] = json!(600);
    let mut slow = Core::new(cfg, [2; 32], T0).unwrap();
    let r =
        create(&mut slow, &json!({"kind": "operation", "cron": "*/5 * * * *", "operation": op}), operator(), "fast");
    assert_eq!((r.status, r.json()["code"].clone()), (422, json!("out-of-range")));
    assert_eq!(
        create(&mut slow, &json!({"kind": "operation", "cron": "*/10 * * * *", "operation": op}), operator(), "ok-10")
            .status,
        201
    );
    // The author must hold the operation's scope, and see the capability.
    let configurer = caller("cfg", Kind::Human, Level::Internal, &["heart.read", "heart.configure"]);
    let r = create(
        &mut core,
        &json!({"kind": "operation", "at": at(T0 + MIN), "operation": {"method": "PUT", "path": "/heart/v1/tending/autonomy", "body": {"max": 3}}}),
        configurer.clone(),
        "scope",
    );
    assert_eq!(r.status, 403);
    let r = create(
        &mut core,
        &json!({"kind": "operation", "at": at(T0 + MIN), "operation": {"method": "POST", "path": "/heart/v1/capabilities/internal-only/invoke"}}),
        reader(),
        "cl",
    );
    assert_eq!(r.status, 403, "heart.configure is needed first");
    let r = create(
        &mut core,
        &json!({"kind": "operation", "at": at(T0 + MIN), "operation": {"method": "POST", "path": "/heart/v1/capabilities/internal-only/invoke"}}),
        caller("c2", Kind::Human, Level::Internal, ALL),
        "cl2",
    );
    assert_eq!(r.status, 404, "a capability above the author's clearance does not exist for it");
    // A key is required, and a reader cannot create.
    assert_eq!(
        done(core.api(send("POST", "/heart/v1/schedules", &flush_later(T0 + MIN), operator(), None), T0)).status,
        400
    );
    assert_eq!(create(&mut core, &flush_later(T0 + MIN), reader(), "rd").status, 403);
}

#[test]
fn scheduling_a_destructive_operation_needs_proof_and_each_run_waits_for_a_person() {
    let mut core = new_core();
    let body = json!({"kind": "operation", "at": at(T0 + 2 * MIN),
        "operation": {"method": "POST", "path": "/heart/v1/capabilities/purge/invoke", "body": {"arguments": {}}}});
    let r = create(&mut core, &body, operator(), "purge-1");
    assert_eq!((r.status, r.json()["data"]["status"].clone()), (202, json!("awaiting-approval")));
    assert_eq!(r.json()["data"]["risk"], "destructive");
    let req = proved(&mut core, "POST", "/heart/v1/schedules", &body, A1, "purge-2");
    let r = done(core.api(req, T0));
    assert_eq!(r.status, 200, "{}", String::from_utf8_lossy(&r.body));
    assert_eq!(
        (r.json()["data"]["status"].clone(), r.json()["data"]["result"]["id"].clone()),
        (json!("succeeded"), json!(A1))
    );
    assert_eq!(get(&mut core, &format!("/heart/v1/schedules/{A1}"), operator()).json()["data"]["status"], "adopted");
    // When it fires, nobody can prove presence: the run waits for a person.
    core.tick(T0 + 2 * MIN);
    let run = runs(&mut core, A1)[0].clone();
    assert_eq!(run["status"], "awaiting-approval");
    let run_id = run["actionId"].as_str().unwrap().to_string();
    // Its author cannot approve it; another person can.
    let digest = action(&mut core, &run_id)["digest"].clone();
    let mut me = operator();
    me.presence = digest.as_str().map(ToString::to_string);
    let r = done(core.api(
        Request::json("POST", &format!("/heart/v1/actions/{run_id}/decision"), &json!({"decision": "approve"}), me),
        T0 + 2 * MIN,
    ));
    assert_eq!(r.status, 403);
    let (_, e) = effect(approve(&mut core, &run_id, T0 + 2 * MIN));
    assert!(matches!(e, Effect::Handler { ref name, .. } if name == "purge"));
}

#[test]
fn a_peers_schedule_is_proposed_until_a_person_adopts_it_and_runs_as_the_peer() {
    let mut core = new_core();
    let body = json!({"kind": "operation", "cron": "* * * * *",
        "operation": {"method": "POST", "path": "/heart/v1/capabilities/flush/invoke", "body": {"arguments": {}}}});
    // The allowlist covers flush for a peer, never the schedule itself.
    let r = create(&mut core, &body, peer(), "peer-s-1");
    assert_eq!((r.status, r.json()["data"]["status"].clone()), (202, json!("awaiting-approval")));
    let id = r.json()["data"]["id"].as_str().unwrap().to_string();
    let listed = items(&get(&mut core, "/heart/v1/schedules", operator()));
    assert_eq!((listed[0]["data"]["id"].clone(), listed[0]["data"]["status"].clone()), (json!(id), json!("proposed")));
    core.tick(T0 + MIN);
    assert!(runs(&mut core, &id).is_empty(), "a proposed schedule never fires");
    let r = done(approve(&mut core, &id, T0 + MIN));
    assert_eq!(r.json()["data"]["status"], "succeeded", "{}", String::from_utf8_lossy(&r.body));
    let s = get(&mut core, &format!("/heart/v1/schedules/{id}"), operator()).json()["data"].clone();
    assert_eq!(
        (s["status"].clone(), s["adoptedBy"].clone(), s["initiator"]["kind"].clone()),
        (json!("adopted"), json!("op2"), json!("peer"))
    );
    // Act mode: the peer's allowlisted write runs.
    core.tick(T0 + 2 * MIN);
    let r1 = runs(&mut core, &id).last().cloned().unwrap();
    assert_eq!(r1["status"], "running", "{r1}");
    drain(&mut core, T0 + 2 * MIN);
    // The peer's rights shrink: suggest mode. The same schedule now waits for a person.
    let r =
        done(core.api(
            send("PUT", "/heart/v1/tending/autonomy", &json!({"max": 3}), operator(), Some("mode-s")),
            T0 + 2 * MIN,
        ));
    assert_eq!(r.status, 200);
    core.tick(T0 + 3 * MIN);
    assert_eq!(runs(&mut core, &id).last().unwrap()["status"], "awaiting-approval");
    // Stop: refused, and recorded with an Action.
    core.stop_autonomy();
    core.tick(T0 + 4 * MIN);
    let r3 = runs(&mut core, &id).last().cloned().unwrap();
    assert_eq!(r3["status"], "refused");
    assert_eq!(action(&mut core, r3["actionId"].as_str().unwrap())["status"], "refused");
    // Runs kept are bounded.
    core.tick(T0 + 5 * MIN);
    assert_eq!(runs(&mut core, &id).len(), 3);
}

#[test]
fn an_ai_schedule_never_uses_the_allowlist_below_level_5_and_stop_stops_a_persons_schedule() {
    let mut cfg = config();
    cfg.allowlist.push(json!({"target": "flush", "initiators": ["ai"]}));
    let mut core = Core::new(cfg, [3; 32], T0).unwrap();
    let r = create(&mut core, &flush_later(T0 + MIN), agent(), "ai-1");
    assert_eq!(r.status, 202);
    let id = r.json()["data"]["id"].as_str().unwrap().to_string();
    done(approve(&mut core, &id, T0));
    core.tick(T0 + MIN);
    assert_eq!(runs(&mut core, &id)[0]["status"], "awaiting-approval", "level 4: an ai write needs a person");
    // A person's schedule does not run while autonomy is stopped.
    let mine = create(&mut core, &flush_later(T0 + 3 * MIN), operator(), "mine-1").json()["data"]["id"]
        .as_str()
        .unwrap()
        .to_string();
    core.stop_autonomy();
    core.tick(T0 + 3 * MIN);
    let run = runs(&mut core, &mine)[0].clone();
    assert_eq!(
        (run["status"].clone(), run["detail"].clone()),
        (json!("refused"), json!("Autonomous action is stopped"))
    );
}

#[test]
fn a_maintenance_window_is_destructive_to_declare_and_opens_on_time() {
    let mut core = new_core();
    let body = json!({"kind": "maintenance-window", "cron": "0 2 * * SUN", "durationSec": 3600});
    assert_eq!(create(&mut core, &body, operator(), "mw-1").status, 202, "declaring a window needs proof");
    let req = proved(&mut core, "POST", "/heart/v1/schedules", &body, A2, "mw-2");
    let r = done(core.api(req, T0));
    assert_eq!(r.json()["data"]["status"], "succeeded", "{}", String::from_utf8_lossy(&r.body));
    let s = get(&mut core, &format!("/heart/v1/schedules/{A2}"), operator()).json()["data"].clone();
    assert_eq!(s["nextRunAt"], "2026-11-08T02:00:00Z");
    let sunday = heart_core::time::parse_rfc3339("2026-11-08T02:00:00Z").unwrap();
    core.tick(sunday);
    assert_eq!(runs(&mut core, A2)[0]["status"], "succeeded");
    assert!(rhythm_has(&mut core, "system.lifecycle.maintenance-window"));
    assert_eq!(
        get(&mut core, &format!("/heart/v1/schedules/{A2}"), operator()).json()["data"]["nextRunAt"],
        "2026-11-15T02:00:00Z"
    );
    // A peer's window waits for a person.
    let r = create(
        &mut core,
        &json!({"kind": "maintenance-window", "at": at(T0 + MIN), "durationSec": 60}),
        peer(),
        "mw-peer",
    );
    assert_eq!(r.status, 202);
    assert_eq!(r.json()["data"]["risk"], "destructive");
}

#[test]
fn schedules_are_bounded_removed_and_late_runs_are_missed() {
    let mut core = new_core();
    let mut ids = Vec::new();
    for i in 0..4 {
        let r = create(&mut core, &flush_later(T0 + (10 + i) * MIN), operator(), &format!("b-{i}"));
        assert_eq!(r.status, 201);
        ids.push(r.json()["data"]["id"].as_str().unwrap().to_string());
    }
    assert_eq!(create(&mut core, &flush_later(T0 + 30 * MIN), operator(), "b-4").status, 409);
    // The system was off for an hour: the run is missed, not carried out.
    core.tick(T0 + 70 * MIN);
    let run = runs(&mut core, &ids[0])[0].clone();
    assert_eq!(run["status"], "missed");
    assert!(run.get("actionId").is_none());
    assert_eq!(drain(&mut core, T0 + 70 * MIN), 0);
    // A finished single-time schedule makes room for a new one.
    assert_eq!(create(&mut core, &flush_later(T0 + 90 * MIN), operator(), "b-5").status, 201);
    // Delete.
    let path = format!("/heart/v1/schedules/{}", ids[1]);
    assert_eq!(done(core.api(send("DELETE", &path, &json!({}), operator(), None), T0)).status, 204);
    assert_eq!(get(&mut core, &path, operator()).status, 404);
    assert_eq!(done(core.api(send("DELETE", &path, &json!({}), operator(), None), T0)).status, 404);
    // Withdrawing a proposed schedule cancels its Action.
    let r = create(&mut core, &flush_later(T0 + 100 * MIN), peer(), "b-peer");
    let proposed = r.json()["data"]["id"].as_str().unwrap().to_string();
    let path = format!("/heart/v1/schedules/{proposed}");
    assert_eq!(done(core.api(send("DELETE", &path, &json!({}), operator(), None), T0)).status, 204);
    assert_eq!(action(&mut core, &proposed)["status"], "cancelled");
}

#[test]
fn schedules_survive_a_restart() {
    let mut core = new_core();
    let id = create(
        &mut core,
        &json!({"kind": "operation", "cron": "0 * * * *",
        "operation": {"method": "GET", "path": "/heart/v1/pulse"}}),
        operator(),
        "keep",
    )
    .json()["data"]["id"]
        .as_str()
        .unwrap()
        .to_string();
    let saved = core.snapshot();
    let mut again = Core::new(config(), [4; 32], T0 + MIN).unwrap();
    again.restore(&saved).unwrap();
    again.tick(T0 + 40 * MIN);
    let r = runs(&mut again, &id);
    assert_eq!(r.len(), 1);
    let a = action(&mut again, r[0]["actionId"].as_str().unwrap());
    assert_eq!((a["status"].clone(), a["risk"].clone()), (json!("succeeded"), json!("read")));
    assert_eq!(a["result"]["status"], "healthy", "a read run keeps its answer");
}

#[test]
fn a_delayed_lifecycle_request_becomes_a_schedule() {
    let mut cfg = config();
    cfg.card["modules"].as_array_mut().unwrap().push(json!("lifecycle"));
    cfg.card["lifecycle"] = json!({"operations": ["restart"]});
    let mut core = Core::new(cfg, [5; 32], T0).unwrap();
    let r = done(core.api(
        send(
            "POST",
            "/heart/v1/lifecycle/restart",
            &json!({"delaySec": 120, "reason": "night"}),
            operator(),
            Some("later-1"),
        ),
        T0,
    ));
    assert_eq!(r.status, 201, "{}", String::from_utf8_lossy(&r.body));
    let s = r.json()["data"].clone();
    assert_eq!(
        s["operation"],
        json!({"method": "POST", "path": "/heart/v1/lifecycle/restart", "body": {"reason": "night"}})
    );
    let id = s["id"].as_str().unwrap().to_string();
    core.tick(T0 + 2 * MIN);
    let run = runs(&mut core, &id)[0].clone();
    assert_eq!(run["status"], "running", "{run}");
    let later = core.take_effects();
    assert!(
        later.iter().any(|(_, e)| matches!(e, Effect::Lifecycle { operation, .. } if operation == "restart")),
        "{later:?}"
    );
}
