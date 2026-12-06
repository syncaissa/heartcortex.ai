//! One value, one target (API Standard 6.3; Part 9 `P6-PROPERTY-ROUTES`):
//! `PUT /heart/v1/properties/{name}` and a capability that declares `writes`
//! are gated, digested and allowlisted the same, by one `property:<name>`
//! entry with one envelope on `value`, measured from the last value by
//! either route. Physical stays physical, entries for the other routes are
//! refused, and a config key that is a property is refused.
use heart_core::{Caller, Config, Core, Kind, Level, Request, Response, Step};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};

const T0: u64 = 1_794_000_000_000;
const SETPOINT: &str = "com.acme.pump.outlet_setpoint";
const PUT_SETPOINT: &str = "PUT /heart/v1/properties/com.acme.pump.outlet_setpoint";

const ALL: &[&str] = &["heart.read", "heart.approve", "heart.tend", "heart.admin", "heart.invoke", "heart.configure"];

fn caller(name: &str, kind: Kind) -> Caller {
    Caller {
        principal: Some(name.to_string()),
        kind,
        clearance: Level::Private,
        scopes: ALL.iter().map(ToString::to_string).collect(),
        presence: None,
        local: false,
        qualifications: Vec::new(),
    }
}

fn person() -> Caller {
    caller("op", Kind::Human)
}

fn rule() -> Caller {
    caller("rule", Kind::Rule)
}

fn property(name: &str, physical: bool) -> Value {
    json!({"name": name, "kind": "property", "description": "A setpoint", "writable": true, "physical": physical,
        "valueSchema": {"type": "number", "minimum": 0, "maximum": 6}, "privacy": "internal",
        "native": {"protocol": "modbus-tcp", "target": "tcp:127.0.0.1:1502:3", "request": {"function": 6, "register": 22, "value": "{{value}}"}}})
}

fn command(name: &str, writes: &str) -> Value {
    json!({"name": name, "kind": "command", "description": "Set the target", "writes": writes,
        "inputSchema": {"type": "object", "required": ["value"], "additionalProperties": false,
                        "properties": {"value": {"type": "number", "minimum": 0, "maximum": 6}}},
        "risk": "write", "privacy": "internal", "physical": false, "callers": ["human", "rule", "ai"],
        "native": {"protocol": "modbus-tcp", "target": "tcp:127.0.0.1:1502:3", "request": {"function": 6, "register": 22, "value": "{{arguments.value}}"}}})
}

fn config() -> Config {
    let mut cfg = Config::example();
    let mut list = cfg.card["modules"].as_array().cloned().unwrap();
    list.push(json!("config"));
    cfg.card["modules"] = json!(list);
    cfg.custom = vec![
        property(SETPOINT, false),
        command("com.acme.pump.set_target", SETPOINT),
        property("com.acme.pump.heater", true),
        command("com.acme.pump.set_heater", "com.acme.pump.heater"),
    ];
    cfg.allowlist = vec![json!({"target": format!("property:{SETPOINT}"), "initiators": ["rule"],
        "envelope": {"arguments": {"value": {"min": 2, "max": 4, "maxStep": 1}}}})];
    cfg.modules = json!({"config": {"settings": {"report_every_sec": {"type": "integer", "minimum": 10, "maximum": 3600, "default": 60}}}});
    cfg
}

fn send(method: &str, path: &str, body: &Value, who: Caller, key: &str) -> Request {
    let mut r = Request::json(method, path, body, who);
    r.idempotency_key = Some(format!("key-{key}-0000"));
    r
}

/// Runs a request to its end: a native write answers at once.
fn run(core: &mut Core, req: Request) -> Response {
    match core.api(req, T0) {
        Step::Done(r) => r,
        Step::Effect { token, .. } => match core.resume(token, Ok(json!({})), T0) {
            Step::Done(r) => r,
            Step::Effect { effect, .. } => panic!("a second effect {effect:?}"),
        },
    }
}

fn put(core: &mut Core, name: &str, value: f64, who: Caller, key: &str) -> Response {
    run(core, send("PUT", &format!("/heart/v1/properties/{name}"), &json!({"value": value}), who, key))
}

fn invoke(core: &mut Core, cap: &str, value: f64, who: Caller, key: &str) -> Response {
    run(
        core,
        send(
            "POST",
            &format!("/heart/v1/capabilities/{cap}/invoke"),
            &json!({"arguments": {"value": value}}),
            who,
            key,
        ),
    )
}

fn digest(id: &str, operation: &str, args: &Value, physical: bool) -> String {
    let canon = json!({"system": "org.example.demo", "id": id, "operation": operation, "arguments": args, "physical": physical});
    Sha256::digest(heart_core::jcs::to_string(&canon).as_bytes()).iter().map(|b| format!("{b:02x}")).collect()
}

fn data(r: &Response) -> Value {
    r.json()["data"].clone()
}

#[test]
fn set_target_and_the_property_put_gate_the_same_under_one_entry() {
    let mut core = Core::new(config(), [5; 32], T0).unwrap();
    // A person sets the value: it is now known, so maxStep can be measured.
    assert_eq!(put(&mut core, SETPOINT, 3.0, person(), "p0").status, 200);
    // Inside the one envelope, by either route, a Playbook's change runs.
    let r = put(&mut core, SETPOINT, 3.5, rule(), "r1");
    assert_eq!(r.status, 200, "{}", r.json());
    let r = invoke(&mut core, "com.acme.pump.set_target", 4.0, rule(), "r2");
    assert_eq!((r.status, data(&r)["status"].clone()), (200, json!("succeeded")), "{}", r.json());
    // The step is measured from the last value by any route: 4.0 to 2.0 is
    // larger than maxStep 1, through the property or the capability.
    for r in
        [put(&mut core, SETPOINT, 2.0, rule(), "r3"), invoke(&mut core, "com.acme.pump.set_target", 2.0, rule(), "r4")]
    {
        assert_eq!((r.status, data(&r)["status"].clone()), (202, json!("awaiting-approval")), "{}", r.json());
    }
    // Outside the range: both wait, with the same operation and arguments in the digest.
    let a = data(&put(&mut core, SETPOINT, 5.0, rule(), "r5"));
    let b = data(&invoke(&mut core, "com.acme.pump.set_target", 5.0, rule(), "r6"));
    assert_eq!((a["status"].clone(), b["status"].clone()), (json!("awaiting-approval"), json!("awaiting-approval")));
    assert_eq!(a["operation"], PUT_SETPOINT);
    assert_eq!((b["capability"].clone(), b["writes"].clone()), (json!("com.acme.pump.set_target"), json!(SETPOINT)));
    for x in [&a, &b] {
        assert_eq!(x["arguments"], json!({"value": 5.0}));
        assert_eq!(x["digest"], digest(x["id"].as_str().unwrap(), PUT_SETPOINT, &json!({"value": 5.0}), false), "{x}");
    }
    // The AI has no entry: it asks a person by both routes.
    let ai = caller("agent", Kind::Ai);
    assert_eq!(data(&put(&mut core, SETPOINT, 3.0, ai.clone(), "a1"))["status"], "awaiting-approval");
    assert_eq!(data(&invoke(&mut core, "com.acme.pump.set_target", 3.0, ai, "a2"))["status"], "awaiting-approval");
}

#[test]
fn a_person_proves_presence_for_the_same_digest_by_either_route() {
    let mut core = Core::new(config(), [5; 32], T0).unwrap();
    // The heater is physical; set_heater says it is not, and is physical anyway.
    for (i, path, body) in [
        (1, "/heart/v1/properties/com.acme.pump.heater", json!({"value": 2.0})),
        (2, "/heart/v1/capabilities/com.acme.pump.set_heater/invoke", json!({"arguments": {"value": 2.0}})),
    ] {
        let r = run(&mut core, send(if i == 1 { "PUT" } else { "POST" }, path, &body, person(), &format!("h{i}")));
        let a = data(&r);
        assert_eq!(
            (a["status"].clone(), a["physical"].clone()),
            (json!("awaiting-approval"), json!(true)),
            "{}",
            r.json()
        );
        let op = "PUT /heart/v1/properties/com.acme.pump.heater";
        assert_eq!(a["digest"], digest(a["id"].as_str().unwrap(), op, &json!({"value": 2.0}), true));
        // With proof for that digest, sent with the request, it runs at once.
        let id = format!("{i}{i}{i}{i}{i}{i}{i}{i}-0000-4000-8000-000000000000");
        let mut b = body.clone();
        b["actionId"] = json!(id);
        b["presence"] = json!({"method": "webauthn", "digest": "0".repeat(64), "proof": "x"});
        let mut who = person();
        who.presence = Some(digest(&id, op, &json!({"value": 2.0}), true));
        let r = run(&mut core, send(if i == 1 { "PUT" } else { "POST" }, path, &b, who, &format!("hp{i}")));
        assert_eq!(r.status, 200, "{}", r.json());
    }
}

#[test]
fn physical_stays_physical_and_entries_for_other_routes_are_refused() {
    let mut core = Core::new(config(), [5; 32], T0).unwrap();
    let entry = json!({"initiators": ["rule"], "envelope": {"arguments": {"value": {"min": 1, "max": 2}}}});
    for target in [
        "com.acme.pump.set_target",
        "PUT%20%2Fheart%2Fv1%2Fproperties%2Fcom.acme.pump.outlet_setpoint",
        "property%3Acom.acme.pump.heater",
        "com.acme.pump.set_heater",
    ] {
        let r = run(&mut core, send("PUT", &format!("/heart/v1/tending/allowlist/{target}"), &entry, person(), target));
        assert_eq!(r.status, 400, "{target}: {}", r.json());
    }
    // A rule's change to the physical heater asks a person by both routes, with no entry possible.
    assert_eq!(data(&put(&mut core, "com.acme.pump.heater", 1.0, rule(), "x1"))["status"], "awaiting-approval");
    assert_eq!(data(&invoke(&mut core, "com.acme.pump.set_heater", 1.0, rule(), "x2"))["status"], "awaiting-approval");
    // In the configuration too.
    for target in ["com.acme.pump.set_target", PUT_SETPOINT, "property:com.acme.pump.heater"] {
        let mut cfg = config();
        cfg.allowlist = vec![json!({"target": target, "initiators": ["rule"]})];
        assert!(Core::new(cfg, [5; 32], T0).is_err(), "{target}");
    }
}

#[test]
fn a_config_key_that_is_a_property_is_refused() {
    let mut core = Core::new(config(), [5; 32], T0).unwrap();
    let r = run(&mut core, send("PATCH", "/heart/v1/config", &json!({SETPOINT: 3.0}), person(), "c1"));
    assert_eq!(r.status, 400, "{}", r.json());
    assert!(
        r.json()["detail"].as_str().unwrap_or("").contains("PUT /heart/v1/properties/")
            || r.json().to_string().contains("PUT /heart/v1/properties/"),
        "{}",
        r.json()
    );
    // A setting that is not a property still changes through config.
    assert_eq!(
        run(&mut core, send("PATCH", "/heart/v1/config", &json!({"report_every_sec": 30}), person(), "c2")).status,
        200
    );
    // A config setting may not be declared with a property's name.
    let mut cfg = config();
    cfg.modules["config"]["settings"][SETPOINT] = json!({"type": "number", "default": 3});
    assert!(Core::new(cfg, [5; 32], T0).is_err());
}

#[test]
fn writes_names_a_writable_property_and_takes_one_value() {
    let bad = [
        ("an unknown property", {
            let mut c = command("com.acme.pump.set_x", "com.acme.pump.nothing");
            c["name"] = json!("com.acme.pump.set_x");
            c
        }),
        ("another argument", {
            let mut c = command("com.acme.pump.set_x", SETPOINT);
            c["inputSchema"] = json!({"type": "object", "required": ["target"], "additionalProperties": false, "properties": {"target": {"type": "number"}}});
            c["native"]["request"]["value"] = json!("{{arguments.target}}");
            c
        }),
        ("a destructive risk", {
            let mut c = command("com.acme.pump.set_x", SETPOINT);
            c["risk"] = json!("destructive");
            c
        }),
    ];
    for (why, def) in &bad {
        let mut cfg = config();
        cfg.custom.push(def.clone());
        assert!(Core::new(cfg, [5; 32], T0).is_err(), "{why}");
        // At runtime too, before anyone is asked to approve it.
        let mut core = Core::new(config(), [5; 32], T0).unwrap();
        let r = run(&mut core, send("PUT", "/heart/v1/custom/com.acme.pump.set_x", def, person(), "d1"));
        assert_eq!(r.status, 400, "{why}: {}", r.json());
    }
}

#[test]
fn a_playbook_for_set_target_gets_a_property_entry() {
    let mut cfg = config();
    cfg.rules = vec![json!({"id": "lower-setpoint", "enabled": true, "origin": "owner", "status": "adopted",
        "description": "Lower the setpoint when the motor runs hot",
        "when": {"signal": "motor.temp", "op": ">", "value": 80},
        "then": {"capability": "com.acme.pump.set_target", "arguments": {"value": 2.5}}})];
    let mut core = Core::new(cfg, [5; 32], T0).unwrap();
    let control = data(&run(&mut core, Request::get("/heart/v1/tending/autonomy", person())));
    let own: Vec<&Value> =
        control["allowlist"].as_array().unwrap().iter().filter(|e| e["playbook"] == "lower-setpoint").collect();
    assert_eq!(own.len(), 1, "{control}");
    assert_eq!(own[0]["target"], format!("property:{SETPOINT}"));
    assert_eq!(own[0]["envelope"], json!({"arguments": {"value": {"min": 2.5, "max": 2.5}}}));
}

const HEATER: &str = "com.acme.pump.heater";

fn with_human_envelope(per_day: u64) -> Config {
    let mut cfg = config();
    cfg.allowlist.push(json!({"target": format!("property:{HEATER}"), "initiators": ["human"],
        "envelope": {"arguments": {"value": {"min": 1, "max": 3, "maxStep": 1}}, "maxPerDay": per_day}}));
    cfg
}

#[test]
fn a_human_envelope_lets_a_person_make_a_routine_physical_change_without_fresh_presence() {
    let mut core = Core::new(with_human_envelope(2), [5; 32], T0).unwrap();
    // Before the value is known, a step cannot be measured: presence as before.
    assert_eq!(data(&put(&mut core, HEATER, 2.0, person(), "h0"))["status"], "awaiting-approval");
    core.setting(&format!("property:{HEATER}"), &json!({"value": 2.0}), T0);
    // Inside the envelope, by either route, a person's change runs at once.
    let r = put(&mut core, HEATER, 2.5, person(), "h1");
    assert_eq!(
        (r.status, r.json()["type"].clone()),
        (200, json!("heart.property")),
        "it ran with no Action: {}",
        r.json()
    );
    let r = invoke(&mut core, "com.acme.pump.set_heater", 3.0, person(), "h2");
    assert_eq!((r.status, data(&r)["status"].clone()), (200, json!("succeeded")), "{}", r.json());
    // maxPerDay reached: the next one needs presence again, even inside the range.
    assert_eq!(data(&put(&mut core, HEATER, 2.5, person(), "h3"))["status"], "awaiting-approval");
    // Outside the range, or too big a step: presence, as without an envelope.
    let mut core = Core::new(with_human_envelope(10), [5; 32], T0).unwrap();
    core.setting(&format!("property:{HEATER}"), &json!({"value": 2.0}), T0);
    assert_eq!(data(&put(&mut core, HEATER, 5.0, person(), "h4"))["status"], "awaiting-approval");
    assert_eq!(put(&mut core, HEATER, 1.0, person(), "h5").json()["type"], "heart.property");
    assert_eq!(data(&put(&mut core, HEATER, 3.0, person(), "h6"))["status"], "awaiting-approval", "a step of 2");
    // It covers only people: a rule or an AI still asks.
    assert_eq!(data(&put(&mut core, HEATER, 1.5, rule(), "h7"))["status"], "awaiting-approval");
    assert_eq!(data(&put(&mut core, HEATER, 1.5, caller("agent", Kind::Ai), "h8"))["status"], "awaiting-approval");
    // A human envelope lists human alone, and never covers a destructive capability.
    for initiators in [json!(["human", "rule"]), json!(["human", "ai"])] {
        let mut cfg = config();
        cfg.allowlist = vec![json!({"target": format!("property:{HEATER}"), "initiators": initiators})];
        assert!(Core::new(cfg, [5; 32], T0).is_err());
    }
    let entry = json!({"initiators": ["human", "rule"], "envelope": {"arguments": {"value": {"min": 1, "max": 2}}}});
    let r = run(
        &mut core,
        send("PUT", "/heart/v1/tending/allowlist/property%3Acom.acme.pump.heater", &entry, person(), "h9"),
    );
    assert_eq!(r.status, 400, "{}", r.json());
    // Adding one is widening: it needs the owner's presence.
    let mut core = Core::new(config(), [5; 32], T0).unwrap();
    let entry = json!({"initiators": ["human"], "envelope": {"arguments": {"value": {"min": 1, "max": 2}}}});
    let r = run(
        &mut core,
        send("PUT", "/heart/v1/tending/allowlist/property%3Acom.acme.pump.heater", &entry, person(), "h10"),
    );
    assert_eq!(data(&r)["status"], "awaiting-approval", "{}", r.json());
}

fn with_button() -> Config {
    let mut cfg = config();
    cfg.card["presence"] = json!({"methods": ["webauthn", "device-button"], "buttonWindowSec": 60});
    cfg
}

fn by_button(path: &str, body: &Value, id: &str, key: &str) -> Request {
    let mut b = body.clone();
    b["actionId"] = json!(id);
    b["presence"] = json!({"method": "device-button"});
    send(if path.contains("/invoke") { "POST" } else { "PUT" }, path, &b, person(), key)
}

#[test]
fn the_device_button_proves_presence_for_the_one_request_waiting_for_it() {
    let mut core = Core::new(with_button(), [5; 32], T0).unwrap();
    let heater = "/heart/v1/properties/com.acme.pump.heater";
    let first = "11111111-1111-4111-8111-111111111111";
    let r = run(&mut core, by_button(heater, &json!({"value": 2.0}), first, "b1"));
    let a = data(&r);
    assert_eq!((r.status, a["status"].clone()), (202, json!("awaiting-approval")), "{}", r.json());
    assert_eq!(a["awaitingPresence"]["method"], "device-button");
    assert_eq!(
        a["digest"],
        digest(first, "PUT /heart/v1/properties/com.acme.pump.heater", &json!({"value": 2.0}), true)
    );
    // One at a time, so a press is never ambiguous.
    let second = "22222222-2222-4222-8222-222222222222";
    let r = run(
        &mut core,
        by_button(
            "/heart/v1/capabilities/com.acme.pump.set_heater/invoke",
            &json!({"arguments": {"value": 1.0}}),
            second,
            "b2",
        ),
    );
    assert_eq!(r.status, 409, "{}", r.json());
    // The press runs it, as the person's own request.
    let step = core.button_pressed(T0 + 5000).expect("an Action waits");
    let r = match step {
        Step::Effect { token, .. } => match core.resume(token, Ok(json!({})), T0 + 5000) {
            Step::Done(r) => r,
            Step::Effect { effect, .. } => panic!("{effect:?}"),
        },
        Step::Done(r) => r,
    };
    assert_eq!(r.status, 200, "{}", r.json());
    let Step::Done(r) = core.api(Request::get(&format!("/heart/v1/actions/{first}"), person()), T0 + 5000) else {
        panic!()
    };
    assert_eq!(data(&r)["status"], "succeeded", "{}", r.json());
    assert_eq!(data(&r)["decision"]["presenceMethod"], "device-button");
    assert!(data(&r).get("awaitingPresence").is_none());
    assert!(core.button_pressed(T0 + 6000).is_none(), "a press with nothing waiting does nothing");
    // A press after the window does nothing: the Action waits for another person.
    let late = "33333333-3333-4333-8333-333333333333";
    let r = run(
        &mut core,
        by_button(
            "/heart/v1/capabilities/com.acme.pump.set_heater/invoke",
            &json!({"arguments": {"value": 1.0}}),
            late,
            "b3",
        ),
    );
    assert_eq!(data(&r)["awaitingPresence"]["method"], "device-button", "{}", r.json());
    assert!(core.button_pressed(T0 + 61_000).is_none());
    let r = core.api(Request::get(&format!("/heart/v1/actions/{late}"), person()), T0 + 61_000);
    let Step::Done(r) = r else { panic!() };
    assert_eq!(data(&r)["status"], "awaiting-approval");
    // Without the button on the Card, or without actionId, it is refused.
    let mut core = Core::new(config(), [5; 32], T0).unwrap();
    assert_eq!(run(&mut core, by_button(heater, &json!({"value": 2.0}), first, "b4")).status, 403);
    let mut core = Core::new(with_button(), [5; 32], T0).unwrap();
    let r = run(
        &mut core,
        send("PUT", heater, &json!({"value": 2.0, "presence": {"method": "device-button"}}), person(), "b5"),
    );
    assert_eq!(r.status, 400);
}
