//! The kill-switch test vectors of the independent implementation
//! (`specification_heartcortex/Version1/tools/killswitch/vectors.json`, format
//! `heart-killswitch-vectors/2`; its README gives the format), run through
//! the Core's own entry points.
//!
//! For every vector a Core is built from a Card made of the vector's `pins`
//! and `config` (the Core derives its facts itself: none are handed to it),
//! its saved switch state is loaded from `state`, the monotonic clock moves
//! by `monoStepMs`, and the input goes to `Core::brain_signal_applied`,
//! `Core::brain_own_cut`, `Core::brain_lift_at`, `Core::brain_lease_judged`,
//! `Core::brain_consult`, `Core::brain_reply` or
//! `Core::brain_witness_certificates`. The result, the refusal's
//! forgery class, and the state after (`Core::brain_switch_state`) are
//! compared with `expect` and `stateAfter`. No vector is skipped, except those
//! with `capacity`, which are for a store smaller than the Core's (counted).
//! Run: `cargo test -p heart-core --test vectors -- --nocapture`.
use heart_core::switch::{self, Applied, Pins};
use heart_core::time::parse_rfc3339_ns;
use heart_core::{Config, Core};
use serde_json::{json, Value};

fn vectors() -> Value {
    let path = std::path::Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("../../../specification_heartcortex/Version1/tools/killswitch/vectors.json");
    let text = std::fs::read_to_string(&path).unwrap_or_else(|e| panic!("{}: {e}", path.display()));
    serde_json::from_str(&text).unwrap()
}

fn hex(b: &[u8]) -> String {
    b.iter().map(|x| format!("{x:02x}")).collect()
}

fn unhex(s: &str) -> Option<[u8; 32]> {
    let v: Option<Vec<u8>> = (0..s.len() / 2).map(|i| u8::from_str_radix(s.get(2 * i..2 * i + 2)?, 16).ok()).collect();
    v.filter(|v| v.len() == 32 && s.len() == 64).map(|v| v.try_into().unwrap())
}

fn pins(v: &Value) -> Pins {
    let mut brain = json!({"commandCenter": {"keys": v["commandCenter"]}, "cutAuthorities": v["cutAuthorities"], "root": v["root"]});
    if let Some(s) = v.get("secondOwner").filter(|s| s.is_boolean()) {
        brain["secondOwner"] = s.clone();
    }
    Pins::from_brain(&brain, v["restoreNeedsOwner"] == true || v["physical"] == true)
}

/// A capability with `physical: true`, for `pins.physical`.
fn physical_capability() -> Value {
    json!({"name": "com.example.arm.move", "kind": "command", "title": "Move the arm", "description": "Moves the arm.",
        "inputSchema": {"type": "object", "additionalProperties": false, "properties": {}},
        "risk": "write", "privacy": "internal", "physical": true, "callers": ["human"],
        "native": {"protocol": "modbus-tcp", "target": "unit:1", "request": {"function": 6, "register": 1, "value": 1}}})
}

/// The Core a vector describes: its Card from `pins` and `config`.
fn device(v: &Value) -> Core {
    let cfg = config_of(v);
    let mut core = Core::new(cfg, [3; 32], 1_794_000_000_000).unwrap_or_else(|e| panic!("{}: {e}", v["name"]));
    core.brain_clock(0);
    core
}

/// The configuration of the device a vector describes.
fn config_of(v: &Value) -> Config {
    let (p, c) = (&v["pins"], &v["config"]);
    let mut cfg = Config::example();
    cfg.card["modules"] = json!(["control", "properties", "custom", "core", "brain"]);
    cfg.card["system"]["id"] = c["system"].clone();
    match c.get("maker") {
        Some(m) => cfg.card["system"]["maker"] = m.clone(),
        None => {
            cfg.card["system"].as_object_mut().unwrap().remove("maker");
        }
    }
    let labels: serde_json::Map<String, Value> = c["fleets"]
        .as_array()
        .into_iter()
        .flatten()
        .enumerate()
        .map(|(i, f)| (format!("fleet{i}"), f.clone()))
        .collect();
    cfg.card["labels"] = Value::Object(labels);
    match c.get("profiles") {
        Some(pr) => cfg.card["profiles"] = pr.clone(),
        None => {
            cfg.card.as_object_mut().unwrap().remove("profiles");
        }
    }
    let mut brain = json!({"commandCenter": {"url": "https://cc.example.com", "keys": p["commandCenter"]}});
    for (k, from) in
        [("cutAuthorities", p), ("root", p), ("maxLeaseSec", p), ("class", p), ("owner", c), ("models", c), ("uses", c)]
    {
        if from.get(k).is_some_and(|x| !x.is_null()) {
            brain[k] = from[k].clone();
        }
    }
    if p["restoreNeedsOwner"] == true {
        brain["restoreNeedsOwner"] = json!(true);
    }
    // Rule 13.2: whether a second owner credential is enrolled.
    if let Some(s) = p.get("secondOwner").filter(|s| s.is_boolean()) {
        brain["secondOwner"] = s.clone();
    }
    if let Some(w) = p["warden"].as_str() {
        brain["warden"] = json!({"key": w, "firmware": "0".repeat(64)});
    }
    // Rule 19.4: the Card's named offline envelopes.
    if let Some(e) = c.get("offlineEnvelopes") {
        brain["offline"] = json!({"maxSec": 60, "envelopes": e});
    }
    cfg.card["brain"] = brain;
    if p["physical"] == true {
        cfg.custom = vec![physical_capability()];
    }
    cfg.model = true;
    cfg
}

/// Expands the `$run` elements of the four bounded ID lists.
fn expand(state: &Value) -> Value {
    let mut s = state.clone();
    let ex = |l: &Value| -> Value {
        let mut out = Vec::new();
        for x in l.as_array().into_iter().flatten() {
            match x.get("$run") {
                Some(r) => {
                    let (base, from, count) =
                        (r["base"].as_u64().unwrap(), r["from"].as_u64().unwrap(), r["count"].as_u64().unwrap());
                    out.extend(
                        (from..from + count).map(|k| json!(format!("{:08x}-0000-4000-8000-{:012x}", base + k, k))),
                    );
                }
                None => out.push(x.clone()),
            }
        }
        Value::Array(out)
    };
    for f in ["usedLifts", "usedRestores", "lapsed"] {
        if s.get(f).is_some() {
            s[f] = ex(&s[f]);
        }
    }
    if let Some(m) = s.get_mut("applied").and_then(Value::as_object_mut) {
        for (_, l) in m.iter_mut() {
            *l = ex(l);
        }
    }
    s
}

fn projection(c: &switch::CutEntry) -> Value {
    json!({"id": c.id, "role": if c.trip { "tripwire" } else { c.role.as_str() }, "kind": c.kind, "scope": c.scope,
        "category": c.category, "wide": c.wide, "provisional": c.provisional_left_ms.is_some(), "epoch": c.epoch})
}

/// A refusal: `{ok: false, status?, forgery}`; a cut beyond the per-system
/// cap has `result: {cap: "device"}` (rule 11.1), and a Lift that waits for
/// a fresh log proof `result: {proof: "stale"}` (rule 10.6).
fn refused(r: &switch::Refusal, status: bool) -> Value {
    let mut out = json!({"ok": false, "forgery": r.3, "why": r.2});
    if status {
        out["status"] = json!(r.0);
    }
    if r.1 == switch::CAP_DEVICE {
        out["result"] = json!({"cap": "device"});
    }
    if r.1 == switch::PROOF_STALE {
        out["result"] = json!({"proof": "stale"});
    }
    out
}

/// serde_json (without its `float_roundtrip` feature) may read a decimal
/// fraction one unit off in the last place. Signed HEART objects never hold
/// fractions, so only the `floats: true` JCS vectors need exact
/// doubles: re-read each fractional token with Rust's exact parser.
fn exact_floats(text: &str, parsed: Value) -> Value {
    let b = text.as_bytes();
    let (mut out, mut i) = (String::new(), 0);
    while i < b.len() {
        if b[i] == b'"' {
            let start = i;
            i += 1;
            while b[i] != b'"' {
                i += if b[i] == b'\\' { 2 } else { 1 };
            }
            out.push_str(&text[start..=i]);
            i += 1;
        } else if b[i] == b'-' || b[i].is_ascii_digit() {
            let start = i;
            while i < b.len() && matches!(b[i], b'-' | b'+' | b'.' | b'e' | b'E' | b'0'..=b'9') {
                i += 1;
            }
            let tok = &text[start..i];
            if tok.contains(['.', 'e', 'E']) || tok.trim_start_matches('-').len() > 15 {
                out.push_str(&format!("\"\\u0000{tok}\""));
            } else {
                out.push_str(tok);
            }
        } else {
            out.push(b[i] as char);
            i += 1;
        }
    }
    fn fix(v: Value) -> Value {
        match v {
            Value::String(s) if s.starts_with('\u{0}') => json!(s[1..].parse::<f64>().unwrap()),
            Value::Array(a) => Value::Array(a.into_iter().map(fix).collect()),
            Value::Object(m) => Value::Object(m.into_iter().map(|(k, v)| (k, fix(v))).collect()),
            v => v,
        }
    }
    serde_json::from_str(&out).map(fix).unwrap_or(parsed)
}

/// A `cut`, `lift` or `lease` vector, through the Core. Returns the result
/// and the state after.
fn switch_vector(v: &Value) -> (Value, Value) {
    let mut core = device(v);
    if v["state"].is_object() {
        core.brain_switch_load(&expand(&v["state"]));
    }
    // The Command Centers this system moved away from, and the cuts recorded under each.
    for f in v["pins"]["formerCommandCenters"].as_array().into_iter().flatten() {
        let cuts: Vec<String> =
            f["cuts"].as_array().into_iter().flatten().filter_map(|c| c.as_str().map(ToString::to_string)).collect();
        core.brain_moved_from(&f["keys"], &cuts);
    }
    core.brain_clock(v["monoStepMs"].as_u64().unwrap_or(0));
    // `clock` {wall, set, build}: synchronised only when a time source set it
    // since boot and it reads at or after the firmware's build time (rule 17).
    let now = match v.get("clock").filter(|c| c.is_object()) {
        Some(c) if c["set"] == true && c["wall"].as_u64().unwrap_or(0) >= c["build"].as_u64().unwrap_or(u64::MAX) => {
            c["wall"].as_u64().unwrap_or(0)
        }
        Some(_) => 0,
        None => v["now"].as_u64().unwrap_or(0),
    };
    let inp = &v["input"];
    let epoch = |c: &Core| c.brain_switch_state()["cutEpoch"].clone();
    let got = match v["kind"].as_str().unwrap_or("") {
        "cut" => {
            let applied = match inp.get("own") {
                Some(own) => {
                    let shape =
                        own.as_object().is_some_and(|m| m.keys().all(|k| matches!(k.as_str(), "id" | "why" | "kind")))
                            && own.get("kind").is_none_or(|k| k == "brain-off");
                    if shape {
                        core.brain_own_cut(own["id"].as_str().unwrap_or(""), own["why"].as_str().unwrap_or(""))
                    } else {
                        Err((400, "invalid-request", "own cut".into(), false))
                    }
                }
                None => core.brain_signal_applied(inp, now),
            };
            match applied {
                Ok(a) => {
                    let mut r = json!({"cutEpoch": epoch(&core)});
                    let (outcome, cut) = match a {
                        Applied::Cut(c) => ("applied", Some(c)),
                        Applied::Upgraded(c) => ("upgraded", Some(c)),
                        Applied::Confirmed(c) => ("confirmed", Some(c)),
                        Applied::AutonomyStop => ("autonomy-stop", None),
                        Applied::Drill => ("drill", None),
                        Applied::Duplicate => ("duplicate", None),
                        Applied::Staged => ("staged", None),
                    };
                    r["outcome"] = json!(outcome);
                    if let Some(c) = cut {
                        r["cut"] = projection(&c);
                    }
                    json!({"ok": true, "status": 200, "result": r})
                }
                Err(e) => refused(&e, true),
            }
        }
        "lift" => {
            let w = &inp["wrapper"];
            match core.brain_lift_at(w, inp["ownerPresent"] == true, None, now) {
                Ok("lifted") => {
                    let s = core.brain_switch_state();
                    let r = json!({"lifted": w["lift"]["cut"], "cutEpoch": s["cutEpoch"], "cuts": s["cuts"].as_array().map_or(0, Vec::len)});
                    json!({"ok": true, "status": 200, "result": r})
                }
                Ok("held") => json!({"ok": true, "status": 202, "result": {"coolingSec": core.brain_lift_cooling()}}),
                Ok(_) => json!({"ok": false, "status": 202, "forgery": false}),
                Err(e) => refused(&e, true),
            }
        }
        _ => {
            if let Some(c) = inp.get("consult") {
                match core.brain_consult(&c["model"], c["use"].as_str().unwrap_or("")) {
                    Ok(left) => json!({"ok": true, "status": 200, "result": {"consult": true, "leftMs": left}}),
                    Err(e) => json!({"ok": false, "status": e.0}),
                }
            } else if let Some(w) = inp.get("witnessCertificates") {
                // A renewal reply's witness certificates (rule 16).
                let one = inp.as_object().is_some_and(|m| m.len() == 1) && w.is_array();
                if one && v["pins"]["root"].is_object() {
                    let taken = core.brain_witness_certificates(w);
                    let serials: Vec<Value> = taken.iter().map(|t| t["certificate"]["serial"].clone()).collect();
                    json!({"ok": true, "status": 200, "result": {"witnessCertificates": serials}})
                } else {
                    json!({"ok": false})
                }
            } else if let Some(r) = inp.get("revocations") {
                let before = core.brain_switch_state()["revoked"].clone();
                let _ = core.brain_reply(&json!({"revocations": r}), now);
                let after = core.brain_switch_state()["revoked"].clone();
                let mut added: Vec<Value> = Vec::new();
                for inc in r.as_array().into_iter().flatten() {
                    let s = &inc["entry"]["serial"];
                    if after.as_array().unwrap().contains(s)
                        && !before.as_array().unwrap().contains(s)
                        && !added.contains(s)
                    {
                        added.push(s.clone());
                    }
                }
                json!({"ok": true, "status": 200, "result": {"revoked": added}})
            } else {
                match core.brain_lease_judged(inp, now) {
                    Ok(()) => {
                        let s = core.brain_switch_state();
                        json!({"ok": true, "status": 200, "result": {"lease": s["lease"]["id"], "durationMs": s["lease"]["durationMs"],
                            "brainless": core.brain_state() != "leased"}})
                    }
                    Err(e) => refused(&e, false),
                }
            }
        }
    };
    (got, core.brain_switch_state())
}

/// Runs one vector: `{ok, status?, result?}`.
fn run(v: &Value) -> Value {
    let inp = &v["input"];
    let ok = |result: Value| json!({"ok": true, "result": result});
    let no = || json!({"ok": false});
    match v["kind"].as_str().unwrap_or("") {
        "b64" => match switch::unb64(inp["text"].as_str().unwrap_or("\u{1}")) {
            Some(b) if inp["len"].as_u64().is_none_or(|n| n as usize == b.len()) => ok(json!(hex(&b))),
            _ => no(),
        },
        "time" => match inp["text"].as_str().and_then(parse_rfc3339_ns) {
            Some(ns) => ok(json!([ns.div_euclid(1_000_000_000) as i64, ns.rem_euclid(1_000_000_000) as i64])),
            None => no(),
        },
        "jcs" => match switch::strict_json(inp["text"].as_str().unwrap_or(""), inp["floats"] == true) {
            Some(val) if inp["floats"] == true => {
                ok(json!(heart_core::jcs::to_string(&exact_floats(inp["text"].as_str().unwrap_or(""), val))))
            }
            Some(val) => ok(json!(heart_core::jcs::to_string(&val))),
            None => no(),
        },
        "typed" => {
            let (t, o) = (inp["type"].as_str().unwrap_or(""), &inp["object"]);
            if let Some(sig) = inp["signature"].as_str() {
                return json!({"ok": switch::verify_typed(inp["key"].as_str().unwrap_or(""), t, o, sig)});
            }
            match switch::typed_bytes(t, o) {
                Some(b) => ok(json!(hex(&b))),
                None => no(),
            }
        }
        "merkle" => match inp["op"].as_str().unwrap_or("") {
            "leaf" => ok(json!(hex(&switch::leaf_hash(&inp["entry"])))),
            "root" => {
                let leaves: Vec<[u8; 32]> =
                    inp["entries"].as_array().into_iter().flatten().map(switch::leaf_hash).collect();
                ok(json!(hex(&switch::tree_hash(&leaves))))
            }
            _ => {
                let path: Option<Vec<[u8; 32]>> =
                    inp["path"].as_array().into_iter().flatten().map(|p| p.as_str().and_then(unhex)).collect();
                let good = (|| {
                    let r = switch::root_from_path(
                        inp["index"].as_u64()?,
                        inp["size"].as_u64()?,
                        switch::leaf_hash(&inp["entry"]),
                        &path?,
                    )?;
                    Some(Some(r) == inp["root"].as_str().and_then(unhex))
                })();
                json!({"ok": good == Some(true)})
            }
        },
        "head" => {
            let mut p = pins(&v["pins"]);
            if let Some(r) = p.root.as_mut() {
                r.revoked = v["state"]["revoked"]
                    .as_array()
                    .into_iter()
                    .flatten()
                    .filter_map(|x| x.as_str().map(ToString::to_string))
                    .collect();
                // And the witness certificates the system took from renewal replies.
                r.witness_certs.extend(v["state"]["witnessCertificates"].as_array().into_iter().flatten().cloned());
            }
            match p.root.as_ref().map(|r| switch::judge_head(r, inp)) {
                Some(Ok((_, _, _, n))) => json!({"ok": true, "status": 200, "result": {"witnesses": n}}),
                Some(Err(e)) => json!({"ok": false, "status": e.0}),
                None => json!({"ok": false, "status": 403}),
            }
        }
        "rotation" => {
            let mut core = device(v);
            if v["state"].is_object() {
                core.brain_switch_load(&expand(&v["state"]));
            }
            let last = inp["lastAt"]
                .as_str()
                .and_then(parse_rfc3339_ns)
                .map_or(0, |ns| u64::try_from(ns.div_euclid(1_000_000)).unwrap_or(0));
            let now = v["now"].as_u64().unwrap_or(0);
            match core.brain_judge_rotation(
                inp["pinnedUrl"].as_str().unwrap_or(""),
                &inp["body"],
                last,
                inp["ownerPresent"] == true,
                now,
            ) {
                Ok(rs) => {
                    let mut keys = serde_json::Map::new();
                    for (k, val) in inp["body"]["keys"].as_object().into_iter().flatten() {
                        keys.insert(k.clone(), val.clone());
                    }
                    let mut overlap = serde_json::Map::new();
                    for r in rs.iter().filter(|r| matches!(r.purpose.as_str(), "lease" | "cut" | "answer")) {
                        overlap.insert(r.purpose.clone(), json!(r.overlap_ms / 1000));
                    }
                    let newest = rs.iter().map(|r| r.at).max().unwrap_or(0);
                    let last_at = inp["body"]["rotations"]
                        .as_array()
                        .into_iter()
                        .flatten()
                        .find(|st| {
                            st["rotation"]["at"]
                                .as_str()
                                .and_then(parse_rfc3339_ns)
                                .map(|ns| u64::try_from(ns.div_euclid(1_000_000)).unwrap_or(0))
                                == Some(newest)
                        })
                        .map_or(Value::Null, |st| st["rotation"]["at"].clone());
                    json!({"ok": true, "status": 200, "result": {"keys": keys, "overlapSec": overlap, "lastAt": last_at}})
                }
                Err(e) => refused(&e, true),
            }
        }
        "cut" | "lift" | "lease" => {
            let (mut got, state) = switch_vector(v);
            got["_state"] = state;
            got
        }
        // Rule 9.8: the bucket of a system for a broad cut.
        "bucket" => {
            let exact =
                inp.as_object().is_some_and(|m| m.len() == 3) && inp["id"].is_string() && inp["system"].is_string();
            match inp["key"].as_str().filter(|_| exact).filter(|k| switch::key_ok(&json!(k))).and_then(switch::unb64) {
                Some(k) => ok(json!(switch::bucket(
                    &k,
                    inp["id"].as_str().unwrap_or(""),
                    inp["system"].as_str().unwrap_or("")
                ))),
                None => no(),
            }
        }
        // The canonical action of a person's approval: its digest, challenge,
        // code and trusted display (HEART Command Center 1.0, Section 6.4 rule 5).
        "approval-action" => {
            let exact = inp.as_object().is_some_and(|m| m.len() == 1);
            match inp.get("action").filter(|_| exact).map(switch::approval_action) {
                Some(Ok(r)) => ok(r),
                _ => no(),
            }
        }
        // The reference relay (HEART Command Center 1.0, Section 4.9).
        "relay" => {
            let shape = inp.as_object().is_some_and(|m| {
                m.keys().all(|k| matches!(k.as_str(), "source" | "devices" | "message" | "failures" | "blockedAgeMs"))
            });
            let devices = inp["devices"].as_u64().filter(|n| (1..=10_000_000).contains(n));
            let failures: Option<Vec<u64>> = match inp.get("failures") {
                None => Some(Vec::new()),
                Some(f) => f.as_array().and_then(|a| a.iter().map(Value::as_u64).collect()),
            };
            let blocked = inp.get("blockedAgeMs").map(Value::as_u64);
            let source_ok = inp["source"].as_str().is_some_and(|s| s.len() <= 200);
            match (shape && source_ok && inp.get("message").is_some(), devices, failures, blocked) {
                (true, Some(n), Some(f), None | Some(Some(_))) => {
                    let r = switch::relay(
                        &pins(&v["pins"]),
                        &switch::Facts::from_card(&config_of(v).card),
                        n,
                        &inp["message"],
                        &f,
                        blocked.flatten(),
                    );
                    json!({"ok": r.status == 200, "status": r.status, "result": {"sent": r.sent, "deviceChecks": r.device_checks, "failures": r.failures, "blocked": r.blocked}})
                }
                _ => json!({"ok": false, "status": 400}),
            }
        }
        // Rule 24: the scratch key of the brain's own store, with the
        // scratch epoch (8 more bytes only when above 0).
        "scratch" => {
            let se = match inp.get("scratchEpoch") {
                None => Some(0),
                Some(x) => x.as_u64().filter(|e| *e < (1 << 53)),
            };
            let exact = inp.as_object().is_some_and(|m| m.len() == 3 + usize::from(inp.get("scratchEpoch").is_some()));
            let lower = |x: &str| x.bytes().all(|c| c.is_ascii_digit() || (b'a'..=b'f').contains(&c));
            let unhex = |x: &str| if lower(x) { unhex(x) } else { None };
            let secret = inp["secret"].as_str().and_then(unhex);
            let epoch = inp["epoch"].as_u64().filter(|e| *e < (1 << 53));
            let models: Option<Vec<[u8; 32]>> = inp["models"]
                .as_array()
                .filter(|m| (1..=16).contains(&m.len()))
                .and_then(|m| m.iter().map(|x| x.as_str().and_then(unhex)).collect());
            match (exact, secret, epoch, models, se) {
                (true, Some(s), Some(e), Some(m), Some(se)) => {
                    ok(json!(hex(&heart_core::warden::scratch_key(&s, e, se, &m))))
                }
                _ => no(),
            }
        }
        other => panic!("unknown vector kind {other}"),
    }
}

#[test]
fn every_vector_agrees_with_the_core() {
    let all = vectors();
    assert_eq!(all["format"], "heart-killswitch-vectors/2");
    let mut failed = Vec::new();
    let mut passed = 0;
    let only = std::env::var("HEART_VECTOR").ok();
    // Vectors with `capacity` are for stores smaller than the standard's
    // (rule 9.4: memory-full); the Core keeps the standard's, so they are
    // counted here and checked by the implementations that have one.
    let mut smaller_store = 0;
    for v in all["vectors"].as_array().unwrap() {
        if only.as_deref().is_some_and(|o| !v["name"].as_str().unwrap_or("").contains(o)) {
            continue;
        }
        if v.get("capacity").is_some_and(Value::is_object) {
            smaller_store += 1;
            continue;
        }
        let got = run(v);
        let want = &v["expect"];
        let mut why = Vec::new();
        if got["ok"] != want["ok"] {
            why.push("ok");
        }
        if want.get("status").is_some_and(|s| got.get("status") != Some(s)) {
            why.push("status");
        }
        if want.get("result").is_some_and(|r| got["result"] != *r) {
            why.push("result");
        }
        if want.get("forgery").is_some_and(|f| got.get("forgery") != Some(f)) {
            why.push("forgery");
        }
        if let Some(after) = v.get("stateAfter").filter(|s| s.is_object()) {
            if got["_state"] != expand(after) {
                why.push("stateAfter");
            }
        }
        if why.is_empty() {
            passed += 1;
        } else {
            let mut g = got.clone();
            if let Some(m) = g.as_object_mut() {
                m.remove("_state");
            }
            let diff = if why.contains(&"stateAfter") {
                format!("\n    state want {}\n    state got  {}", expand(&v["stateAfter"]), got["_state"])
            } else {
                String::new()
            };
            failed.push(format!(
                "{} [{}] {:?}: want {} got {}{diff}",
                v["name"].as_str().unwrap_or("?"),
                v["kind"].as_str().unwrap_or(""),
                why,
                want,
                g
            ));
        }
    }
    let total = all["vectors"].as_array().unwrap().len();
    println!(
        "vectors: {passed}/{total} passed, {} failed, {smaller_store} for a smaller store than the Core's",
        failed.len()
    );
    for f in &failed {
        println!("  {f}");
    }
    assert!(failed.is_empty(), "{} vectors disagree", failed.len());
    if only.is_none() {
        assert_eq!(passed + smaller_store, total, "every vector runs");
    }
}
