//! Looking after a system in the field: mutes (API Standard 13.2 rule 22),
//! maintenance that only unlocks guards (rule 3.7), the update policy (rule
//! 4.7), moving to another HEART Hub (rule 23), and calibration and service
//! records (rule 14).
use heart_core::brain::digest;
use heart_core::{Caller, Config, Core, Kind, Level, Request, Step};
use serde_json::{json, Value};

const T0: u64 = 1_794_000_000_000;
const MIN: u64 = 60_000;
const SYS: &str = "org.example.demo";
const SITE_A: &str = "Nw1w7cGJXAt0tYAx1V3B6x4y8sY8yAK1Zr0xH2mQ9aE";
const SITE_B: &str = "q8V3iOQ2vYk6N0wXb1fR9sLm4tZc7uJe5hGa2dPy0Ks";

fn person(name: &str) -> Caller {
    Caller {
        principal: Some(name.to_string()),
        kind: Kind::Human,
        clearance: Level::Private,
        scopes: ["heart.read", "heart.tend", "heart.operate", "heart.admin", "heart.approve"]
            .iter()
            .map(ToString::to_string)
            .collect(),
        presence: None,
        local: false,
        qualifications: Vec::new(),
    }
}

fn agent() -> Caller {
    Caller { kind: Kind::Ai, ..person("agent") }
}

fn core() -> Core {
    let mut cfg = Config::example();
    let mut modules: Vec<Value> = cfg.card["modules"].as_array().cloned().unwrap_or_default();
    for m in ["mutes", "software", "monitoring", "inventory", "lifecycle"] {
        modules.push(json!(m));
    }
    cfg.card["modules"] = json!(modules);
    cfg.card["lifecycle"] = json!({"operations": ["maintenance-on", "maintenance-off"], "wakeSources": ["network"]});
    cfg.modules = json!({
        "mutes": {"max": 16},
        "software": {"packages": [{"name": "pump-fw", "version": "1.4.2", "kind": "firmware"}],
            "channel": "stable", "channels": ["stable", "beta"],
            "policy": {"auto": "download", "window": "02:00-05:00", "timezone": "+01:00"}},
        "monitoring": {"url": "https://heartcortex.ai", "siteKey": SITE_A},
        "inventory": {"components": [
            {"id": "controller", "kind": "board"},
            {"id": "level-sensor", "kind": "sensor", "parent": "controller", "calibrationDueAt": heart_core::time::rfc3339(T0 + 10 * MIN)}]},
    });
    Core::new(cfg, [5; 32], T0).unwrap()
}

fn done(step: Step) -> heart_core::Response {
    match step {
        Step::Done(r) => r,
        Step::Effect { effect, .. } => panic!("unexpected effect {effect:?}"),
    }
}

fn call(c: &mut Core, method: &str, path: &str, body: &Value, caller: Caller, now: u64) -> heart_core::Response {
    static NEXT: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
    let key = format!("test-key-{:08}", NEXT.fetch_add(1, std::sync::atomic::Ordering::Relaxed));
    let req = if method == "GET" {
        Request::get(path, caller)
    } else {
        Request::json(method, path, body, caller).with_key(&key)
    };
    done(c.api(req, now))
}

fn get(c: &mut Core, path: &str, now: u64) -> Value {
    call(c, "GET", path, &Value::Null, person("op"), now).json()
}

/// A person's request with proof of presence for the Action it creates.
fn proved(body: &Value, operation: &str, id: &str) -> (Value, Caller) {
    let canon = json!({"system": SYS, "id": id, "operation": operation, "arguments": body, "physical": false});
    let mut me = person("op");
    me.presence = Some(digest(&canon));
    let mut body = body.clone();
    body["actionId"] = json!(id);
    (body, me)
}

fn at(ms: u64) -> String {
    heart_core::time::rfc3339(ms)
}

fn notified(c: &mut Core, code: &str) -> bool {
    c.take_outbox()
        .iter()
        .any(|m| m["type"] == "heart.arrhythmia" && m["data"]["code"] == code && m["data"]["status"] == "open")
}

fn rhythm_names(c: &mut Core) -> Vec<String> {
    c.take_outbox()
        .iter()
        .filter(|m| m["type"] == "heart.rhythm")
        .map(|m| m["data"]["name"].as_str().unwrap_or("").to_string())
        .collect()
}

#[test]
fn a_mute_quiets_matching_alerts_but_never_hides_them_and_never_a_critical_one_by_prefix() {
    let mut c = core();
    c.take_outbox();
    // Lengths outside 60 s to 30 days, and a mute that names nothing, are refused.
    for bad in [
        json!({"codes": ["sensors"], "until": at(T0 + 30_000)}),
        json!({"codes": ["sensors"], "until": at(T0 + 31 * 1440 * MIN)}),
        json!({"until": at(T0 + 10 * MIN)}),
        json!({"codes": [], "until": at(T0 + 10 * MIN)}),
        json!({"codes": ["Bad Code"], "until": at(T0 + 10 * MIN)}),
    ] {
        assert_eq!(call(&mut c, "POST", "/heart/v1/mutes", &bad, person("tech"), T0).status, 400, "{bad}");
    }
    let body = json!({"codes": ["sensors"], "components": ["level-sensor"], "until": at(T0 + 10 * MIN), "reason": "Replacing the transmitter"});
    // The AI's mute waits for a person, as any write it is not allowed.
    assert_eq!(call(&mut c, "POST", "/heart/v1/mutes", &body, agent(), T0).status, 202);
    let r = call(&mut c, "POST", "/heart/v1/mutes", &body, person("tech"), T0);
    assert_eq!(r.status, 201, "{}", String::from_utf8_lossy(&r.body));
    let mute = r.json();
    assert_eq!(mute["type"], "heart.mute");
    let id = mute["data"]["id"].as_str().unwrap().to_string();
    assert!(rhythm_names(&mut c).contains(&"tending.mute.started".to_string()));
    // The matching fault is raised and listed, with silencedUntil, but not notified.
    c.raise("sensors.no-reading", "warning", Some("level-sensor"), None);
    assert!(!notified(&mut c, "sensors.no-reading"));
    let list = get(&mut c, "/heart/v1/arrhythmias", T0);
    let muted =
        list["items"].as_array().unwrap().iter().find(|a| a["data"]["code"] == "sensors.no-reading").unwrap().clone();
    assert_eq!(muted["data"]["silencedUntil"], at(T0 + 10 * MIN));
    // Another code on that part, the same code on another part, and a critical fault in the area are notified.
    c.raise("storage.full", "error", Some("level-sensor"), None);
    assert!(notified(&mut c, "storage.full"));
    c.raise("sensors.stuck", "error", Some("controller"), None);
    assert!(notified(&mut c, "sensors.stuck"));
    c.raise("sensors.out-of-range", "critical", Some("level-sensor"), None);
    assert!(notified(&mut c, "sensors.out-of-range"), "a prefix never mutes a critical alert");
    // The Pulse says until when.
    assert_eq!(get(&mut c, "/heart/v1/pulse", T0)["data"]["tending"]["mutedUntil"], at(T0 + 10 * MIN));
    let listed = get(&mut c, "/heart/v1/mutes", T0);
    assert_eq!(listed["items"][0]["data"]["id"], id.as_str());
    // Ending it early: alerts it matched are notified again.
    assert_eq!(call(&mut c, "DELETE", &format!("/heart/v1/mutes/{id}"), &Value::Null, person("tech"), T0).status, 204);
    assert_eq!(call(&mut c, "DELETE", &format!("/heart/v1/mutes/{id}"), &Value::Null, person("tech"), T0).status, 404);
    assert!(get(&mut c, "/heart/v1/pulse", T0)["data"]["tending"].get("mutedUntil").is_none());
    c.raise("sensors.no-reading", "warning", Some("controller"), None);
    assert!(notified(&mut c, "sensors.no-reading"));
    // A critical code named exactly is muted; a mute ends by itself.
    let named = json!({"codes": ["system.main-function-lost"], "until": at(T0 + 2 * MIN)});
    assert_eq!(call(&mut c, "POST", "/heart/v1/mutes", &named, person("tech"), T0).status, 201);
    c.raise("system.main-function-lost", "critical", None, None);
    assert!(!notified(&mut c, "system.main-function-lost"));
    c.tick(T0 + 3 * MIN);
    assert!(rhythm_names(&mut c).contains(&"tending.mute.ended".to_string()));
    assert_eq!(get(&mut c, "/heart/v1/mutes", T0 + 3 * MIN)["items"], json!([]));
}

#[test]
fn maintenance_unlocks_guards_and_leaves_alerting_alone() {
    let mut c = core();
    let body = json!({"durationSec": 600});
    let (proof, me) = proved(&body, "POST /heart/v1/lifecycle/maintenance-on", "6c1d2c3b-4a59-4e68-8f7a-0b1c2d3e4f61");
    let req = Request::json("POST", "/heart/v1/lifecycle/maintenance-on", &proof, me).with_key("maint-key-0001");
    let Step::Effect { token, .. } = c.api(req, T0) else { panic!("maintenance goes to the host") };
    let _ = c.resume(token, Ok(json!({})), T0);
    assert_eq!(get(&mut c, "/heart/v1/lifecycle", T0)["data"]["phase"], "maintenance");
    c.take_outbox();
    c.raise("sensors.no-reading", "warning", Some("level-sensor"), None);
    assert!(notified(&mut c, "sensors.no-reading"), "maintenance is not the way to be quiet: a mute is");
}

#[test]
fn widening_the_update_policy_needs_a_person_in_person_and_narrowing_runs_at_once() {
    let mut c = core();
    let p = get(&mut c, "/heart/v1/software/policy", T0);
    assert_eq!(p["type"], "heart.software");
    assert_eq!(p["data"]["channels"], json!(["stable", "beta"]));
    assert_eq!(p["data"]["updatePolicy"], json!({"auto": "download", "window": "02:00-05:00", "timezone": "+01:00"}));
    let put =
        |c: &mut Core, body: &Value, caller: Caller| call(c, "PUT", "/heart/v1/software/policy", body, caller, T0);
    // Every widening waits for a person with proof of presence: more automatic,
    // a wider window, a new time zone that moves it, a less stable channel.
    for wide in [
        json!({"auto": "install", "window": "02:00-05:00", "timezone": "+01:00"}),
        json!({"auto": "download", "window": "01:00-05:00", "timezone": "+01:00"}),
        json!({"auto": "download", "window": "02:00-05:00", "timezone": "UTC"}),
        json!({"auto": "download", "window": "02:00-05:00", "timezone": "+01:00", "channel": "beta"}),
    ] {
        assert_eq!(put(&mut c, &wide, person("op")).status, 202, "{wide}");
        assert_eq!(put(&mut c, &wide, agent()).status, 202, "{wide}");
    }
    assert_eq!(put(&mut c, &json!({"auto": "none", "channel": "nightly"}), person("op")).status, 422);
    assert_eq!(put(&mut c, &json!({"auto": "none", "window": "25:00-01:00"}), person("op")).status, 422);
    assert_eq!(put(&mut c, &json!({"auto": "sometimes"}), person("op")).status, 400);
    // With proof it runs.
    let wide = json!({"auto": "install", "window": "02:00-05:00", "timezone": "+01:00", "channel": "beta"});
    let (body, me) = proved(&wide, "PUT /heart/v1/software/policy", "6c1d2c3b-4a59-4e68-8f7a-0b1c2d3e4f62");
    let r = put(&mut c, &body, me);
    assert_eq!(r.status, 200, "{}", String::from_utf8_lossy(&r.body));
    assert_eq!(r.json()["data"]["result"]["channel"], "beta");
    assert_eq!(r.json()["data"]["result"]["updatePolicy"]["auto"], "install");
    assert!(rhythm_names(&mut c).contains(&"system.update.policy-changed".to_string()));
    // Narrowing is a write: a person's runs at once, without proof.
    let narrow = json!({"auto": "none", "window": "03:00-04:00", "timezone": "+01:00", "channel": "stable"});
    let r = put(&mut c, &narrow, person("op"));
    assert_eq!(r.status, 200);
    assert_eq!(get(&mut c, "/heart/v1/software/policy", T0)["data"]["updatePolicy"]["auto"], "none");
}

#[test]
fn moving_to_another_hub_keeps_the_old_pin_until_the_first_hello_there() {
    let mut c = core();
    let m = get(&mut c, "/heart/v1/monitoring", T0);
    assert_eq!(m["data"]["siteKey"], SITE_A);
    let body = json!({"url": "https://hub.water.example", "siteKey": SITE_B, "reason": "Our own Hub"});
    let put = |c: &mut Core, body: &Value, caller: Caller| call(c, "PUT", "/heart/v1/monitoring", body, caller, T0);
    assert_eq!(put(&mut c, &body, agent()).status, 403, "only a person moves it");
    assert_eq!(put(&mut c, &body, person("op")).status, 202, "destructive: it waits for proof");
    assert_eq!(put(&mut c, &json!({"url": "https://heartcortex.ai"}), person("op")).status, 409, "already there");
    assert_eq!(put(&mut c, &json!({"url": "http://hub.example"}), person("op")).status, 400);
    let (proof, me) = proved(&body, "PUT /heart/v1/monitoring", "6c1d2c3b-4a59-4e68-8f7a-0b1c2d3e4f63");
    let r = put(&mut c, &proof, me);
    assert_eq!(r.status, 200, "{}", String::from_utf8_lossy(&r.body));
    // A request proved in one call answers with its Action, whose result is the message's data.
    assert_eq!(r.json()["data"]["result"]["next"]["url"], "https://hub.water.example");
    assert_eq!(c.hub_site_key().as_deref(), Some(SITE_A), "the old pin is in force");
    assert_eq!(c.hub_url().as_deref(), Some("https://hub.water.example"), "hello goes to the new Hub");
    // A site that gives another key is not pinned.
    assert!(!c.hub_hello("https://hub.water.example", Some(SITE_A), T0 + MIN));
    assert!(rhythm_names(&mut c).contains(&"security.monitoring.key-refused".to_string()));
    assert_eq!(c.hub_site_key().as_deref(), Some(SITE_A));
    assert!(c.hub_hello("https://hub.water.example", Some(SITE_B), T0 + MIN));
    assert!(rhythm_names(&mut c).contains(&"system.monitoring.changed".to_string()));
    let m = get(&mut c, "/heart/v1/monitoring", T0 + MIN);
    assert_eq!(
        (m["data"]["url"].as_str(), m["data"]["siteKey"].as_str()),
        (Some("https://hub.water.example"), Some(SITE_B))
    );
    assert!(m["data"].get("next").is_none());
    // The public view shows nothing of it.
    let public = done(c.api(Request::get("/heart/v1/monitoring", Caller::anonymous()), T0)).json();
    assert!(public["data"].get("siteKey").is_none() && public["data"].get("url").is_none(), "{public}");
}

#[test]
fn service_records_set_calibration_and_an_overdue_part_raises_its_alert() {
    let mut c = core();
    let path = "/heart/v1/components/level-sensor/service";
    assert_eq!(
        call(&mut c, "POST", "/heart/v1/components/nothing/service", &json!({"kind": "inspected"}), person("tech"), T0)
            .status,
        404
    );
    assert_eq!(
        call(&mut c, "POST", path, &json!({"kind": "inspected", "at": at(T0 + 10 * MIN)}), person("tech"), T0).status,
        400
    );
    assert_eq!(call(&mut c, "POST", path, &json!({"kind": "polished"}), person("tech"), T0).status, 400);
    // The part passes its date: the alert is raised for it.
    c.tick(T0 + 11 * MIN);
    let overdue = |c: &mut Core, now: u64| {
        get(c, "/heart/v1/arrhythmias", now)["items"].as_array().unwrap().iter().any(|a| {
            a["data"]["code"] == "sensors.calibration-overdue"
                && a["data"]["component"] == "level-sensor"
                && a["data"]["status"] != "resolved"
        })
    };
    assert!(overdue(&mut c, T0 + 11 * MIN));
    // A repair is a write: recorded at once, without proof.
    let r = call(
        &mut c,
        "POST",
        path,
        &json!({"kind": "repaired", "part": "Cable gland", "note": "Water in the gland"}),
        person("tech"),
        T0 + 11 * MIN,
    );
    assert_eq!(r.status, 200, "{}", String::from_utf8_lossy(&r.body));
    assert_eq!(r.json()["data"]["servicedAt"], at(T0 + 11 * MIN));
    assert!(overdue(&mut c, T0 + 11 * MIN), "only a calibration resolves it");
    // A calibration with a new due date resolves it.
    let due = at(T0 + 180 * 1440 * MIN);
    let r = call(&mut c, "POST", path, &json!({"kind": "calibrated", "nextDueAt": due}), person("tech"), T0 + 12 * MIN);
    let comp = r.json()["data"].clone();
    assert_eq!(comp["calibratedAt"], at(T0 + 12 * MIN));
    assert_eq!(comp["calibratedBy"], "tech");
    assert_eq!(comp["calibrationDueAt"], due);
    assert_eq!(comp["service"].as_array().unwrap().len(), 2);
    assert_eq!(comp["service"][0]["kind"], "calibrated", "newest first");
    assert!(!overdue(&mut c, T0 + 12 * MIN));
    c.tick(T0 + 13 * MIN);
    assert!(!overdue(&mut c, T0 + 13 * MIN), "not raised again");
    assert!(rhythm_names(&mut c).iter().filter(|n| *n == "component.serviced").count() >= 1);
    // The AI's service record waits for a person.
    assert_eq!(call(&mut c, "POST", path, &json!({"kind": "inspected"}), agent(), T0 + 13 * MIN).status, 202);
    // It is kept across a restart.
    let saved = c.snapshot();
    let mut again = core();
    again.restore(&saved).unwrap();
    assert_eq!(get(&mut again, "/heart/v1/components/level-sensor", T0 + 13 * MIN)["data"]["calibrationDueAt"], due);
}
