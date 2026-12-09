//! The modules `inventory`, `config`, `telemetry` and `diagnostics` (API
//! Standard 13.1, 13.2 rules 2, 5, 14 and 15): happy paths, scopes, the
//! Valve at each clearance, the gate for writes, Stop and every bound.
use heart_core::{Caller, Config, Core, Effect, Kind, Level, Request, Response, Step};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};

const T0: u64 = 1_794_000_000_000;
const SECRET: &str = "s3cr3t-wifi-key";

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

const ALL: &[&str] = &["heart.read", "heart.configure", "heart.operate", "heart.approve", "heart.tend", "heart.admin"];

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

fn modules() -> Value {
    json!({
        "inventory": {
            "components": [
                {"id": "pump-1", "kind": "actuator", "name": "Main pump", "parent": "board"},
                {"id": "board", "kind": "board", "name": "Controller", "version": "2.1"},
                {"id": "level", "kind": "sensor", "parent": "board"}
            ],
            "dependencies": [{"id": "weather-api", "kind": "service", "name": "Weather service"}]
        },
        "config": {
            "history": 4,
            "settings": {
                "setpoint": {"type": "number", "minimum": 10, "maximum": 30, "default": 21, "privacy": "public"},
                "mode": {"type": "string", "enum": ["eco", "boost"], "default": "eco"},
                "site": {"type": "string", "default": "Home farm", "privacy": "private"},
                "wifiKey": {"type": "string", "default": SECRET, "privacy": "never-share"}
            }
        },
        "telemetry": {"logCapacity": 50, "maxLineBytes": 64, "sampleEverySec": 0, "pointsPerMetric": 5,
            "metrics": [{"name": "flow", "kind": "gauge", "unit": "L/min"},
                        {"name": "starts", "kind": "counter"},
                        {"name": "secret.signal", "privacy": "never-share"}]},
        "diagnostics": {
            "runs": 3,
            "bundleMaxBytes": 4096,
            "tests": [
                {"name": "sensors", "description": "Read every sensor", "timeoutSec": 5},
                {"name": "pump-cycle", "disruptive": true, "cancellable": true, "timeoutSec": 9000}
            ]
        }
    })
}

fn new_core() -> Core {
    let mut cfg = Config::example();
    let mut modules_list = cfg.card["modules"].as_array().cloned().unwrap();
    for m in ["inventory", "config", "telemetry", "diagnostics"] {
        modules_list.push(json!(m));
    }
    cfg.card["modules"] = json!(modules_list);
    cfg.modules = modules();
    Core::new(cfg, [9; 32], T0).unwrap()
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
    let (path, query) = path.split_once('?').unwrap_or((path, ""));
    let mut r = Request::get(path, who);
    r.query = query
        .split('&')
        .filter(|q| !q.is_empty())
        .map(|q| {
            let (k, v) = q.split_once('=').unwrap();
            (k.to_string(), v.to_string())
        })
        .collect();
    done(core.api(r, T0))
}

fn send(method: &str, path: &str, body: &Value, who: Caller, key: Option<&str>) -> Request {
    let mut r = Request::json(method, path, body, who);
    r.idempotency_key = key.map(ToString::to_string);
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

fn approve(core: &mut Core, action: &str) -> Step {
    let digest = get(core, &format!("/heart/v1/actions/{action}"), operator()).json()["data"]["digest"].clone();
    let mut who = second();
    who.presence = digest.as_str().map(ToString::to_string);
    core.api(
        Request::json("POST", &format!("/heart/v1/actions/{action}/decision"), &json!({"decision": "approve"}), who),
        T0,
    )
}

// ---- not offered -----------------------------------------------------------

#[test]
fn every_operation_is_501_when_its_module_is_not_offered() {
    let mut core = Core::new(Config::example(), [1; 32], T0).unwrap();
    let ops = [
        ("GET", "/heart/v1/components"),
        ("GET", "/heart/v1/components/x"),
        ("GET", "/heart/v1/dependencies"),
        ("GET", "/heart/v1/config"),
        ("PATCH", "/heart/v1/config"),
        ("POST", "/heart/v1/config/validate"),
        ("GET", "/heart/v1/config/history"),
        ("POST", "/heart/v1/config/rollback"),
        ("GET", "/heart/v1/metrics"),
        ("GET", "/heart/v1/metrics/flow"),
        ("GET", "/heart/v1/logs"),
        ("GET", "/heart/v1/diagnostics"),
        ("POST", "/heart/v1/diagnostics/bundle"),
        ("POST", "/heart/v1/diagnostics/sensors"),
    ];
    for (method, path) in ops {
        let r = done(core.api(send(method, path, &json!({}), operator(), Some("key-12345")), T0));
        assert_eq!(r.status, 501, "{method} {path}");
        assert_eq!(r.json()["code"], "not-implemented");
    }
    // Plain language does not reach them either.
    let r = done(
        core.api(
            Request::json("POST", "/heart/v1/serve", &json!({"text": "Show the configuration"}), operator())
                .with_key(&fresh_key()),
            T0,
        ),
    );
    assert!(!String::from_utf8_lossy(&r.body).contains("revision"), "{}", String::from_utf8_lossy(&r.body));
}

#[test]
fn bad_module_settings_are_refused_at_start() {
    for bad in [
        json!({"config": {"settings": {"x": {"type": "object"}}}}),
        json!({"config": {"settings": {"x": {"type": "number", "default": "nine"}}}}),
        json!({"config": {"settings": {"x": {"type": "number", "privacy": "secret"}}}}),
        json!({"config": {"settings": {"x": {"type": "number", "format": "uuid"}}}}),
        json!({"inventory": {"components": [{"id": "a", "kind": "gizmo"}]}}),
        json!({"inventory": {"components": [{"id": "a", "kind": "board"}, {"id": "a", "kind": "board"}]}}),
        json!({"diagnostics": {"tests": [{"name": "bundle"}]}}),
        json!({"diagnostics": {"tests": [{"name": "Bad Name"}]}}),
    ] {
        let mut cfg = Config::example();
        cfg.modules = bad.clone();
        assert!(Core::new(cfg, [1; 32], T0).is_err(), "{bad}");
    }
}

// ---- inventory -------------------------------------------------------------

#[test]
fn components_are_a_tree_filtered_by_clearance() {
    let mut core = new_core();
    let list = items(&get(&mut core, "/heart/v1/components", reader()));
    let ids: Vec<&str> = list.iter().map(|m| m["data"]["id"].as_str().unwrap()).collect();
    assert_eq!(ids, ["board", "pump-1", "level"], "parents come before children");
    assert!(list.iter().all(|m| m["type"] == "heart.component" && m["data"]["status"] == "healthy"));
    assert_eq!(list[0]["data"]["name"], "Controller");
    // Without heart.read, the public view: id, kind and status only.
    let anon = items(&get(&mut core, "/heart/v1/components", Caller::anonymous()));
    for m in &anon {
        let keys: Vec<&String> = m["data"].as_object().unwrap().keys().collect();
        assert!(keys.iter().all(|k| ["id", "kind", "status"].contains(&k.as_str())), "{m}");
        assert_eq!(m["heartprivacy"], "public");
    }
    // Paging.
    let first = get(&mut core, "/heart/v1/components?limit=2", reader()).json();
    assert_eq!(first["items"].as_array().unwrap().len(), 2);
    let cursor = first["nextCursor"].as_str().unwrap();
    let rest = items(&get(&mut core, &format!("/heart/v1/components?limit=2&cursor={cursor}"), reader()));
    assert_eq!(rest.len(), 1);
    assert_eq!(get(&mut core, "/heart/v1/components?cursor=abc", reader()).status, 400);
    // One component.
    let one = get(&mut core, "/heart/v1/components/pump-1", reader()).json();
    assert_eq!(one["data"]["parent"], "board");
    assert_eq!(get(&mut core, "/heart/v1/components/nothing", reader()).status, 404);
}

#[test]
fn an_unreachable_dependency_raises_an_alert_and_shows_failing() {
    let mut core = new_core();
    let deps = items(&get(&mut core, "/heart/v1/dependencies", reader()));
    assert_eq!(deps.len(), 1);
    assert_eq!(deps[0]["data"]["status"], "healthy");
    core.dependency_status("weather-api", false, T0 + 1000);
    let deps = items(&get(&mut core, "/heart/v1/dependencies", reader()));
    assert_eq!(deps[0]["data"]["status"], "failing");
    let alerts = items(&get(&mut core, "/heart/v1/arrhythmias", reader()));
    assert!(
        alerts
            .iter()
            .any(|a| a["data"]["code"] == "connectivity.dependency-unreachable"
                && a["data"]["component"] == "weather-api")
    );
    core.dependency_status("weather-api", true, T0 + 2000);
    let deps = items(&get(&mut core, "/heart/v1/dependencies", reader()));
    assert_eq!(deps[0]["data"]["status"], "healthy");
    // Unknown services are ignored.
    core.dependency_status("nothing", false, T0 + 3000);
    assert_eq!(get(&mut core, "/heart/v1/components/weather-api", reader()).status, 200);
}

// ---- config ----------------------------------------------------------------

fn patch(core: &mut Core, body: Value, who: Caller, key: &str) -> Step {
    core.api(send("PATCH", "/heart/v1/config", &body, who, Some(key)), T0)
}

#[test]
fn config_values_take_each_settings_level() {
    let mut core = new_core();
    let public = get(&mut core, "/heart/v1/config", Caller::anonymous()).json();
    assert_eq!(public["type"], "heart.config");
    assert_eq!(public["data"]["revision"], 0);
    assert!(public["data"].get("values").is_none(), "values are internal: {public}");
    let internal = get(&mut core, "/heart/v1/config", reader()).json();
    let values = &internal["data"]["values"];
    assert_eq!(values["setpoint"], 21);
    assert_eq!(values["mode"], "eco");
    assert!(values.get("site").is_none() && values.get("wifiKey").is_none(), "{values}");
    assert_eq!(internal["heartredacted"], true);
    let private = get(&mut core, "/heart/v1/config", operator()).json();
    assert_eq!(private["data"]["values"]["site"], "Home farm");
    assert!(private["data"]["values"].get("wifiKey").is_none(), "never-share is never returned");
    assert!(!private.to_string().contains(SECRET));
    assert_eq!(core.config_values().unwrap()["wifiKey"], SECRET, "the host still gets every value");
}

#[test]
fn a_person_changes_settings_and_each_change_is_a_revision() {
    let mut core = new_core();
    let (token, eff) = effect(patch(&mut core, json!({"setpoint": 24, "mode": "boost"}), operator(), "change-001"));
    let Effect::ApplyConfig { action, revision, values } = eff else { panic!() };
    assert_eq!((action, revision), (None, 1));
    assert_eq!(values["setpoint"], 24);
    assert_eq!(values["wifiKey"], SECRET, "the host applies the whole configuration");
    let r = done(core.resume(token, Ok(json!({})), T0));
    assert_eq!(r.status, 200);
    let m = r.json();
    assert_eq!(m["data"]["revision"], 1);
    assert_eq!(m["data"]["changedBy"], "op");
    assert_eq!(get(&mut core, "/heart/v1/config", reader()).json()["data"]["values"]["setpoint"], 24);
    // Null returns a setting to its default (JSON Merge Patch).
    let (token, _) = effect(patch(&mut core, json!({"setpoint": null}), operator(), "change-002"));
    assert_eq!(done(core.resume(token, Ok(json!({})), T0)).json()["data"]["values"]["setpoint"], 21);
    let history = items(&get(&mut core, "/heart/v1/config/history", reader()));
    let revisions: Vec<u64> = history.iter().map(|m| m["data"]["revision"].as_u64().unwrap()).collect();
    assert_eq!(revisions, [2, 1, 0], "newest first");
    // Rollback to revision 1 makes revision 3 with its values.
    let (token, eff) = effect(
        core.api(send("POST", "/heart/v1/config/rollback", &json!({"revision": 1}), operator(), Some("roll-0001")), T0),
    );
    let Effect::ApplyConfig { revision, values, .. } = eff else { panic!() };
    assert_eq!((revision, values["setpoint"].clone(), values["mode"].clone()), (3, json!(24), json!("boost")));
    done(core.resume(token, Ok(json!({})), T0));
    let rb = |core: &mut Core, body: Value, key: &str| {
        done(core.api(send("POST", "/heart/v1/config/rollback", &body, operator(), Some(key)), T0))
    };
    assert_eq!(rb(&mut core, json!({"revision": 99}), "roll-0002").status, 404);
    assert_eq!(rb(&mut core, json!({"revision": "one"}), "roll-0003").status, 400);
    assert_eq!(rb(&mut core, json!({"revision": 1, "x": 1}), "roll-0004").status, 400);
}

#[test]
fn bad_patches_are_refused_before_anything_is_applied() {
    let mut core = new_core();
    let cases = [
        (json!({"setpoint": 99}), 422, "out-of-range"),
        (json!({"setpoint": "warm"}), 400, "invalid-request"),
        (json!({"mode": "turbo"}), 400, "invalid-request"),
        (json!({"colour": "red"}), 400, "invalid-request"),
        (json!({"wifiKey": "new-key-123"}), 403, "insufficient-clearance"),
        (json!([1, 2]), 400, "invalid-request"),
    ];
    for (i, (body, status, code)) in cases.into_iter().enumerate() {
        let r = done(patch(&mut core, body.clone(), operator(), &format!("bad-key-{i:03}")));
        assert_eq!((r.status, r.json()["code"].clone()), (status, json!(code)), "{body}");
    }
    // A private setting needs private clearance to change.
    let mut internal = operator();
    internal.clearance = Level::Internal;
    let r = done(patch(&mut core, json!({"site": "Elsewhere"}), internal, "bad-key-100"));
    assert_eq!(r.status, 403);
    // Nothing changed.
    assert_eq!(items(&get(&mut core, "/heart/v1/config/history", reader())).len(), 1);
    // Scope: heart.configure, and credentials.
    let r = done(patch(&mut core, json!({"setpoint": 20}), reader(), "scope-key-1"));
    assert_eq!((r.status, r.json()["code"].clone()), (403, json!("insufficient-clearance")));
    let r = done(patch(&mut core, json!({"setpoint": 20}), Caller::anonymous(), "scope-key-2"));
    assert_eq!(r.status, 401);
}

#[test]
fn validate_checks_without_changing_anything() {
    let mut core = new_core();
    let mut who = operator();
    who.clearance = Level::Internal;
    let r = done(core.api(
        Request::json("POST", "/heart/v1/config/validate", &json!({"setpoint": 50, "colour": 1, "site": "x"}), who),
        T0,
    ));
    assert_eq!(r.status, 200);
    assert_eq!(r.content_type, "application/json");
    let v = r.json();
    assert_eq!(v["valid"], false);
    assert_eq!(v["revision"], 0);
    let codes: Vec<(String, String)> = v["errors"]
        .as_array()
        .unwrap()
        .iter()
        .map(|e| (e["setting"].as_str().unwrap().to_string(), e["code"].as_str().unwrap().to_string()))
        .collect();
    assert!(codes.contains(&("setpoint".into(), "out-of-range".into())));
    assert!(codes.contains(&("colour".into(), "invalid-request".into())));
    assert!(codes.contains(&("site".into(), "insufficient-clearance".into())));
    let ok =
        done(core.api(Request::json("POST", "/heart/v1/config/validate", &json!({"setpoint": 12}), operator()), T0));
    assert_eq!(ok.json()["valid"], true);
    assert_eq!(items(&get(&mut core, "/heart/v1/config/history", reader())).len(), 1);
    // validate is read: no key needed, but heart.configure is.
    let r = done(core.api(Request::json("POST", "/heart/v1/config/validate", &json!({}), reader()), T0));
    assert_eq!(r.status, 403);
}

#[test]
fn idempotency_keys_are_required_kept_and_checked() {
    let mut core = new_core();
    // A non-read POST needs a key; a PATCH sets a whole value, so it may go
    // without one (API Standard 5.5).
    let r = done(core.api(send("POST", "/heart/v1/config/rollback", &json!({"revision": 1}), operator(), None), T0));
    assert_eq!((r.status, r.json()["code"].clone()), (400, json!("invalid-request")));
    let (token, _) =
        effect(core.api(send("PATCH", "/heart/v1/config", &json!({"setpoint": 21}), operator(), None), T0));
    done(core.resume(token, Ok(json!({})), T0));
    let r = done(patch(&mut core, json!({"setpoint": 22}), operator(), "short"));
    assert_eq!(r.status, 400);
    let (token, _) = effect(patch(&mut core, json!({"setpoint": 22}), operator(), "same-key-1"));
    // While the host applies it, a retry runs nothing.
    let r = done(patch(&mut core, json!({"setpoint": 22}), operator(), "same-key-1"));
    assert_eq!((r.status, r.json()["code"].clone()), (409, json!("conflict")));
    let first = done(core.resume(token, Ok(json!({})), T0));
    // A retry gets the original answer and applies nothing.
    let again = done(patch(&mut core, json!({"setpoint": 22}), operator(), "same-key-1"));
    assert_eq!((again.status, again.body.clone()), (first.status, first.body.clone()));
    assert_eq!(items(&get(&mut core, "/heart/v1/config/history", reader())).len(), 3);
    let r = done(patch(&mut core, json!({"setpoint": 23}), operator(), "same-key-1"));
    assert_eq!((r.status, r.json()["code"].clone()), (422, json!("idempotency-conflict")));
    // Keys belong to their caller.
    let (token, _) = effect(patch(&mut core, json!({"setpoint": 22}), second(), "same-key-1"));
    done(core.resume(token, Ok(json!({})), T0));
}

#[test]
fn a_failed_apply_creates_no_revision() {
    let mut core = new_core();
    let (token, _) = effect(patch(&mut core, json!({"setpoint": 25}), operator(), "fail-key-1"));
    let r = done(core.resume(token, Err("apply command exited 1".into()), T0));
    assert_eq!(r.status, 502);
    assert_eq!(items(&get(&mut core, "/heart/v1/config/history", reader())).len(), 1);
    assert_eq!(get(&mut core, "/heart/v1/config", reader()).json()["data"]["values"]["setpoint"], 21);
    // And the next change goes ahead.
    let (token, _) = effect(patch(&mut core, json!({"setpoint": 25}), operator(), "fail-key-2"));
    assert_eq!(done(core.resume(token, Ok(json!({})), T0)).status, 200);
}

#[test]
fn history_is_bounded_and_says_so() {
    let mut core = new_core();
    for i in 0..6 {
        let (token, _) = effect(patch(&mut core, json!({"setpoint": 11 + i}), operator(), &format!("bound-key-{i}")));
        done(core.resume(token, Ok(json!({})), T0));
    }
    let page = get(&mut core, "/heart/v1/config/history", reader()).json();
    assert_eq!(page["items"].as_array().unwrap().len(), 4, "history = 4");
    assert_eq!(page["gap"], true);
    assert_eq!(page["items"][0]["data"]["revision"], 6);
    let r = done(
        core.api(send("POST", "/heart/v1/config/rollback", &json!({"revision": 1}), operator(), Some("roll-gone")), T0),
    );
    assert_eq!(r.status, 404, "a discarded revision is not found");
}

#[test]
fn a_peers_change_waits_for_a_person_and_stop_refuses_it() {
    let mut core = new_core();
    let r = done(patch(&mut core, json!({"setpoint": 26}), peer(), "peer-key-01"));
    assert_eq!(r.status, 202);
    let a = r.json();
    assert_eq!(a["data"]["status"], "awaiting-approval");
    assert_eq!(a["data"]["operation"], "PATCH /heart/v1/config");
    let action = a["data"]["id"].as_str().unwrap().to_string();
    assert_eq!(items(&get(&mut core, "/heart/v1/config/history", reader())).len(), 1, "nothing applied yet");
    // A retry with the same key returns the same Action.
    let again = done(patch(&mut core, json!({"setpoint": 26}), peer(), "peer-key-01"));
    assert_eq!(again.json()["data"]["id"], action.as_str());
    // A person approves with proof of presence: then it is applied.
    let (token, eff) = effect(approve(&mut core, &action));
    let Effect::ApplyConfig { action: Some(for_action), .. } = eff else { panic!() };
    assert_eq!(for_action, action);
    let r = done(core.resume(token, Ok(json!({})), T0));
    let a = r.json();
    assert_eq!(a["data"]["status"], "succeeded");
    assert_eq!(a["data"]["result"]["revision"], 1);
    assert!(!r.json().to_string().contains(SECRET), "the Action's result never holds never-share values");
    let cfg = get(&mut core, "/heart/v1/config", operator()).json();
    assert_eq!(cfg["data"]["changedBy"], "peer", "the change is the initiator's");
    // A bad change from a peer is refused before anyone is asked.
    let r = done(patch(&mut core, json!({"setpoint": 1000}), peer(), "peer-key-02"));
    assert_eq!(r.status, 422);
    // After Stop, a peer's change is refused.
    done(core.api(Request::json("POST", "/heart/v1/tending/stop", &json!({}), operator()), T0));
    let r = done(patch(&mut core, json!({"setpoint": 20}), peer(), "peer-key-03"));
    assert_eq!((r.status, r.json()["code"].clone()), (409, json!("autonomy-stopped")));
    // A person's own change still runs.
    let (token, _) = effect(patch(&mut core, json!({"setpoint": 20}), operator(), "op-key-0001"));
    assert_eq!(done(core.resume(token, Ok(json!({})), T0)).status, 200);
}

#[test]
fn an_allowlisted_peer_change_inside_its_envelope_runs() {
    let mut cfg = Config::example();
    let mut list = cfg.card["modules"].as_array().cloned().unwrap();
    list.push(json!("config"));
    cfg.card["modules"] = json!(list);
    cfg.modules = modules();
    cfg.allowlist = vec![json!({"target": "PATCH /heart/v1/config", "initiators": ["peer"],
        "envelope": {"arguments": {"setpoint": {"min": 18, "max": 24, "maxStep": 2}}}})];
    let mut core = Core::new(cfg, [3; 32], T0).unwrap();
    let (token, _) = effect(patch(&mut core, json!({"setpoint": 22}), peer(), "allow-key-1"));
    assert_eq!(done(core.resume(token, Ok(json!({})), T0)).status, 200);
    // A step too large, or a setting outside the envelope, waits.
    assert_eq!(done(patch(&mut core, json!({"setpoint": 18}), peer(), "allow-key-2")).status, 202);
    assert_eq!(done(patch(&mut core, json!({"mode": "boost"}), peer(), "allow-key-3")).status, 202);
}

#[test]
fn a_person_runs_their_own_change_with_presence_in_one_call() {
    let mut core = new_core();
    let id = "7a1d2c3b-4a59-4e68-8f7a-0b1c2d3e4f51";
    let args = json!({"setpoint": 27});
    let mut who = operator();
    who.presence = Some(digest_for(&mut core, id, "PATCH /heart/v1/config", &args));
    // A write needs no proof from a person, so the proof is not used: it
    // still runs at once, with no Action.
    let (token, eff) = effect(patch(&mut core, json!({"setpoint": 27, "actionId": id}), who, "present-01"));
    let Effect::ApplyConfig { action: None, .. } = eff else { panic!("{eff:?}") };
    done(core.resume(token, Ok(json!({})), T0));
    // presence without actionId is refused.
    let mut who = operator();
    who.presence = Some("00".repeat(32));
    let r = done(patch(&mut core, json!({"setpoint": 28, "presence": {"method": "webauthn"}}), who, "present-02"));
    assert_eq!(r.status, 400);
}

// ---- telemetry -------------------------------------------------------------

#[test]
fn metrics_come_from_vitals_with_time_series() {
    let mut core = new_core();
    for (i, v) in [10.0, 20.0, 30.0, 40.0].iter().enumerate() {
        core.tick(T0 + i as u64 * 60_000);
        core.vital("flow", *v);
        core.vital("starts", i as f64);
        core.vital("secret.signal", 1.0);
    }
    let list = items(&get(&mut core, "/heart/v1/metrics", Caller::anonymous()));
    let names: Vec<&str> = list.iter().map(|m| m["data"]["name"].as_str().unwrap()).collect();
    assert_eq!(names, ["flow", "starts"], "never-share metrics are not listed");
    assert!(list.iter().all(|m| m["data"].get("points").is_none()));
    let flow = get(&mut core, "/heart/v1/metrics/flow", reader()).json();
    assert_eq!(flow["data"]["unit"], "L/min");
    assert_eq!(flow["data"]["points"].as_array().unwrap().len(), 4);
    // Public: the metric, without its points.
    let public = get(&mut core, "/heart/v1/metrics/flow", Caller::anonymous()).json();
    assert!(public["data"].get("points").is_none());
    // from and to.
    let from = heart_core::time::rfc3339(T0 + 60_000);
    let to = heart_core::time::rfc3339(T0 + 120_000);
    let part = get(&mut core, &format!("/heart/v1/metrics/flow?from={from}&to={to}"), reader()).json();
    let values: Vec<f64> =
        part["data"]["points"].as_array().unwrap().iter().map(|p| p["value"].as_f64().unwrap()).collect();
    assert_eq!(values, [20.0, 30.0]);
    // step: the mean of each step; for a counter, its last value.
    let stepped = get(&mut core, "/heart/v1/metrics/flow?step=120", reader()).json();
    let values: Vec<f64> =
        stepped["data"]["points"].as_array().unwrap().iter().map(|p| p["value"].as_f64().unwrap()).collect();
    assert_eq!(values, [15.0, 35.0]);
    let counter = get(&mut core, "/heart/v1/metrics/starts?step=120", reader()).json();
    let values: Vec<f64> =
        counter["data"]["points"].as_array().unwrap().iter().map(|p| p["value"].as_f64().unwrap()).collect();
    assert_eq!(values, [1.0, 3.0]);
    assert_eq!(get(&mut core, "/heart/v1/metrics/flow?step=0", reader()).status, 400);
    assert_eq!(get(&mut core, "/heart/v1/metrics/flow?from=yesterday", reader()).status, 400);
    assert_eq!(get(&mut core, &format!("/heart/v1/metrics/flow?from={to}&to={from}"), reader()).status, 400);
    assert_eq!(get(&mut core, "/heart/v1/metrics/nothing", reader()).status, 404);
    assert_eq!(get(&mut core, "/heart/v1/metrics/secret.signal", operator()).status, 404);
    // Bounded: pointsPerMetric = 5.
    for i in 0..20 {
        core.tick(T0 + 600_000 + i * 60_000);
        core.vital("flow", 1.0);
    }
    let all = get(&mut core, "/heart/v1/metrics/flow", reader()).json();
    assert_eq!(all["data"]["points"].as_array().unwrap().len(), 5);
}

#[test]
fn logs_hold_the_cores_events_and_the_hosts_lines_without_secrets() {
    let mut core = new_core();
    core.host_log(
        &json!({"log": format!("joined wifi with {SECRET}"), "severity": "warning", "component": "wifi"}),
        T0,
    )
    .unwrap();
    core.host_log(&json!({"log": "login password=hunter2 user=admin"}), T0).unwrap();
    core.host_report(&json!({"log": "Authorization: Bearer abc.def.ghi", "severity": "error", "component": "api"}), T0)
        .unwrap();
    core.host_log(&json!({"log": "x".repeat(500)}), T0).unwrap();
    assert!(core.host_log(&json!({"log": "x", "severity": "loud"}), T0).is_err());
    let page = get(&mut core, "/heart/v1/logs", reader()).json();
    let all = page["items"].as_array().unwrap();
    assert!(all.iter().all(|m| m["type"] == "heart.log"));
    let text = page.to_string();
    assert!(!text.contains(SECRET) && !text.contains("hunter2") && !text.contains("abc.def.ghi"), "{text}");
    assert!(all.iter().any(|m| m["data"]["message"] == "HEART Core started"), "the Core's own events are logged");
    assert!(all.iter().all(|m| m["data"]["message"].as_str().unwrap().len() <= 64), "maxLineBytes");
    // Filters.
    let errors = items(&get(&mut core, "/heart/v1/logs?minSeverity=error", reader()));
    assert_eq!(errors.len(), 1);
    assert_eq!(errors[0]["data"]["component"], "api");
    let wifi = items(&get(&mut core, "/heart/v1/logs?component=wifi", reader()));
    assert_eq!(wifi.len(), 1);
    let later = heart_core::time::rfc3339(T0 + 60_000);
    assert!(items(&get(&mut core, &format!("/heart/v1/logs?since={later}"), reader())).is_empty());
    assert_eq!(items(&get(&mut core, &format!("/heart/v1/logs?until={later}"), reader())).len(), all.len());
    assert_eq!(get(&mut core, "/heart/v1/logs?minSeverity=loud", reader()).status, 400);
    assert_eq!(get(&mut core, "/heart/v1/logs?since=soon", reader()).status, 400);
    // Paging with cursor.
    let first = get(&mut core, "/heart/v1/logs?limit=2", reader()).json();
    let cursor = first["nextCursor"].as_str().unwrap().to_string();
    let next = items(&get(&mut core, &format!("/heart/v1/logs?limit=2&cursor={cursor}"), reader()));
    assert!(next[0]["data"]["sequence"].as_u64().unwrap() > first["items"][1]["data"]["sequence"].as_u64().unwrap());
    // Public: sequence, time and severity only.
    let public = items(&get(&mut core, "/heart/v1/logs", Caller::anonymous()));
    assert!(public.iter().all(|m| m["data"].get("message").is_none()));
    // Bounded: logCapacity = 50, and the loss is shown.
    for i in 0..80 {
        core.host_log(&json!({"log": format!("line {i}")}), T0).unwrap();
    }
    let page = get(&mut core, "/heart/v1/logs?limit=500", reader()).json();
    assert_eq!(page["items"].as_array().unwrap().len(), 50);
    assert_eq!(page["gap"], true);
}

#[test]
fn logs_are_refused_without_the_module() {
    let mut core = Core::new(Config::example(), [1; 32], T0).unwrap();
    assert!(core.host_log(&json!({"log": "x"}), T0).is_err());
}

// ---- diagnostics -----------------------------------------------------------

fn run_test(core: &mut Core, name: &str, who: Caller, key: Option<&str>) -> Step {
    core.api(send("POST", &format!("/heart/v1/diagnostics/{name}"), &json!({}), who, key), T0)
}

#[test]
fn a_self_test_runs_through_the_host_and_is_listed() {
    let mut core = new_core();
    let list = items(&get(&mut core, "/heart/v1/diagnostics", reader()));
    assert_eq!(list.len(), 2);
    assert!(list.iter().all(|m| m["data"]["status"] == "available"));
    let (token, eff) = effect(run_test(&mut core, "sensors", operator(), None));
    let Effect::Diagnostic { test, action, timeout_sec, .. } = eff else { panic!() };
    assert_eq!((test.as_str(), action, timeout_sec), ("sensors", None, 5));
    // One run of a test at a time.
    let r = done(run_test(&mut core, "sensors", operator(), None));
    assert_eq!(r.status, 409);
    let r = done(core.resume(token, Ok(json!({"passed": true, "findings": ["all 3 sensors answer", 7]})), T0));
    assert_eq!(r.status, 200);
    let d = r.json();
    assert_eq!(d["type"], "heart.diagnostic");
    assert_eq!(d["data"]["status"], "passed");
    assert_eq!(d["data"]["findings"], json!(["all 3 sensors answer"]));
    let list = items(&get(&mut core, "/heart/v1/diagnostics", reader()));
    assert_eq!(list.len(), 3);
    assert_eq!(list[2]["data"]["status"], "passed");
    // A failing test, and a test the host could not run.
    let (token, _) = effect(run_test(&mut core, "sensors", operator(), None));
    let r = done(core.resume(token, Ok(json!({"passed": false, "findings": [format!("bad token={SECRET}")]})), T0));
    assert_eq!(r.json()["data"]["status"], "failed");
    assert!(!r.json().to_string().contains(SECRET));
    let (token, _) = effect(run_test(&mut core, "sensors", operator(), None));
    let r = done(core.resume(token, Err("timeout: test sensors took longer than 5 s".into()), T0));
    assert_eq!(r.json()["data"]["status"], "failed");
    // Runs are bounded: runs = 3.
    let (token, _) = effect(run_test(&mut core, "sensors", operator(), None));
    done(core.resume(token, Ok(json!({"passed": true})), T0));
    assert_eq!(items(&get(&mut core, "/heart/v1/diagnostics", reader())).len(), 2 + 3);
    // Public: findings are internal.
    let public = items(&get(&mut core, "/heart/v1/diagnostics", Caller::anonymous()));
    assert!(public.iter().all(|m| m["data"].get("findings").is_none()));
    // Unknown tests, bad bodies and scope.
    assert_eq!(done(run_test(&mut core, "nothing", operator(), None)).status, 404);
    let r = done(core.api(send("POST", "/heart/v1/diagnostics/sensors", &json!({"x": 1}), operator(), None), T0));
    assert_eq!(r.status, 400);
    assert_eq!(done(run_test(&mut core, "sensors", reader(), None)).status, 403);
}

#[test]
fn a_disruptive_test_is_a_write_with_an_action() {
    let mut core = new_core();
    // A write needs an Idempotency-Key.
    assert_eq!(done(run_test(&mut core, "pump-cycle", operator(), None)).status, 400);
    let (token, eff) = effect(run_test(&mut core, "pump-cycle", operator(), Some("cycle-key-1")));
    let Effect::Diagnostic { action: Some(action), timeout_sec, .. } = eff else { panic!() };
    assert_eq!(timeout_sec, 600, "the longest a test may take");
    let a = get(&mut core, &format!("/heart/v1/actions/{action}"), operator()).json();
    assert_eq!(a["data"]["status"], "running");
    assert_eq!(a["data"]["cancellable"], true);
    assert_eq!(a["data"]["operation"], "POST /heart/v1/diagnostics/pump-cycle");
    let r = done(core.resume(token, Ok(json!({"passed": true, "findings": ["cycled"]})), T0));
    assert_eq!(r.status, 200);
    let a = r.json();
    assert_eq!(a["type"], "heart.action");
    assert_eq!(a["data"]["status"], "succeeded");
    assert_eq!(a["data"]["result"]["status"], "passed");
    assert_eq!(a["data"]["result"]["test"], "pump-cycle");
    // A retry returns the same Action and runs nothing.
    let again = done(run_test(&mut core, "pump-cycle", operator(), Some("cycle-key-1")));
    assert_eq!(again.json()["data"]["id"], action.as_str());
}

#[test]
fn a_peers_disruptive_test_waits_and_stop_cancels_a_running_one() {
    let mut core = new_core();
    let r = done(run_test(&mut core, "pump-cycle", peer(), Some("peer-cycle-1")));
    assert_eq!(r.status, 202);
    assert_eq!(r.json()["data"]["risk"], "write", "a per-item operation records the risk it was given");
    let action = r.json()["data"]["id"].as_str().unwrap().to_string();
    // A non-disruptive test runs for a peer at once: it is read.
    let (t, _) = effect(run_test(&mut core, "sensors", peer(), None));
    done(core.resume(t, Ok(json!({"passed": true})), T0));
    let (token, eff) = effect(approve(&mut core, &action));
    let Effect::Diagnostic { action: Some(running), .. } = eff else { panic!() };
    assert_eq!(running, action);
    assert!(!core.cancel_requested(&action));
    // Stop: the running test is cancelled at its next safe point.
    done(core.api(Request::json("POST", "/heart/v1/tending/stop", &json!({}), operator()), T0));
    assert!(core.cancel_requested(&action));
    let r = done(core.resume(token, Ok(json!({"cancelled": true})), T0));
    let a = r.json();
    assert_eq!(a["data"]["status"], "cancelled");
    assert_eq!(a["data"]["result"]["status"], "skipped");
    // While stopped, a peer's disruptive test is refused.
    let r = done(run_test(&mut core, "pump-cycle", peer(), Some("peer-cycle-2")));
    assert_eq!((r.status, r.json()["code"].clone()), (409, json!("autonomy-stopped")));
}

#[test]
fn a_support_bundle_is_scoped_filtered_and_bounded() {
    let mut core = new_core();
    core.host_log(&json!({"log": format!("key is {SECRET}")}), T0).unwrap();
    let bundle = |core: &mut Core, body: Value, who: Caller| {
        done(core.api(Request::json("POST", "/heart/v1/diagnostics/bundle", &body, who), T0))
    };
    let r = bundle(&mut core, json!({}), operator());
    assert_eq!(r.status, 200);
    let m = r.json();
    assert_eq!(m["type"], "heart.diagnostic");
    assert_eq!(m["data"]["test"], "bundle");
    assert_eq!(m["heartprivacy"], "private");
    let b = &m["data"]["bundle"];
    let sections = b["sections"].as_object().unwrap();
    for s in ["logs", "rhythm", "config", "components", "diagnostics", "metrics", "pulse"] {
        assert!(sections.contains_key(s), "{s} in {b}");
    }
    assert!(!m.to_string().contains(SECRET), "never a never-share value or a secret");
    assert_eq!(sections["config"]["values"]["site"], "Home farm");
    assert!(b["bytes"].as_u64().unwrap() <= 4096);
    // At internal clearance, private values are left out.
    let mut support = operator();
    support.clearance = Level::Internal;
    let m = bundle(&mut core, json!({"include": ["config", "components"]}), support).json();
    let sections = m["data"]["bundle"]["sections"].as_object().unwrap();
    let mut keys: Vec<&String> = sections.keys().collect();
    keys.sort();
    assert_eq!(keys, ["components", "config"]);
    assert!(sections["config"]["values"].get("site").is_none());
    // At public clearance there is no bundle at all.
    let mut public = operator();
    public.clearance = Level::Public;
    let m = bundle(&mut core, json!({}), public).json();
    assert!(m["data"].get("bundle").is_none());
    // Bounded: the oldest log lines go first.
    for i in 0..60 {
        core.host_log(&json!({"log": format!("a long line number {i} with some text")}), T0).unwrap();
    }
    let m = bundle(&mut core, json!({"include": ["logs"], "maxBytes": 2000}), operator()).json();
    let b = &m["data"]["bundle"];
    assert_eq!(b["truncated"], true);
    assert!(m["data"]["bundle"].to_string().len() < 2600, "{}", m["data"]["bundle"].to_string().len());
    let logs = b["sections"]["logs"].as_array().unwrap();
    assert!(logs.last().unwrap()["message"].as_str().unwrap().contains("59"), "the newest lines are kept");
    // since/until scope the time.
    let later = heart_core::time::rfc3339(T0 + 3_600_000);
    let m = bundle(&mut core, json!({"include": ["logs", "rhythm"], "since": later}), operator()).json();
    assert!(m["data"]["bundle"]["sections"]["logs"].as_array().unwrap().is_empty());
    // Bad bodies.
    for bad in [json!({"include": ["passwords"]}), json!({"maxBytes": 10}), json!({"since": "now"}), json!({"x": 1})] {
        assert_eq!(bundle(&mut core, bad.clone(), operator()).status, 400, "{bad}");
    }
    assert_eq!(bundle(&mut core, json!({}), reader()).status, 403, "needs heart.operate");
}

#[test]
fn module_state_survives_a_restart() {
    let mut core = new_core();
    let (token, _) = effect(patch(&mut core, json!({"setpoint": 29}), operator(), "restart-k1"));
    done(core.resume(token, Ok(json!({})), T0));
    let (_token, _) = effect(run_test(&mut core, "sensors", operator(), None));
    let saved = core.snapshot();
    let mut again = new_core();
    again.restore(&saved).unwrap();
    assert_eq!(get(&mut again, "/heart/v1/config", reader()).json()["data"]["values"]["setpoint"], 29);
    let runs = items(&get(&mut again, "/heart/v1/diagnostics", reader()));
    assert_eq!(runs.last().unwrap()["data"]["status"], "failed", "a run cut off by the restart");
    // A key whose request was cut off is released.
    let _cut_off = effect(patch(&mut again, json!({"setpoint": 28}), operator(), "restart-k2"));
    let saved = again.snapshot();
    let mut third = new_core();
    third.restore(&saved).unwrap();
    let (t, _) = effect(patch(&mut third, json!({"setpoint": 28}), operator(), "restart-k2"));
    assert_eq!(done(third.resume(t, Ok(json!({})), T0)).status, 200);
}

/// A fresh Idempotency-Key: `/serve` and firing need one (HC 4.4.3(3)).
fn fresh_key() -> String {
    static N: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
    format!("fresh-key-{:08}", N.fetch_add(1, std::sync::atomic::Ordering::Relaxed))
}
