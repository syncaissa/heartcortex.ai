//! HEART Core as a WebAssembly module.
//!
//! The interface is plain memory and integers, so it needs no bindings tool.
//! JavaScript writes JSON with `heart_alloc`, calls an export, and reads the
//! reply through `heart_result_ptr` and `heart_result_len`.
#![allow(unsafe_code)]

use heart_core::{Caller, Config, Core, Effect, Kind, Level, Request, Step};
use serde_json::{json, Value};
use std::cell::RefCell;

thread_local! {
    static CORE: RefCell<Option<Core>> = const { RefCell::new(None) };
    static RESULT: RefCell<Vec<u8>> = const { RefCell::new(Vec::new()) };
}

fn set_result(value: &Value) {
    RESULT.with(|r| *r.borrow_mut() = value.to_string().into_bytes());
}

fn input(ptr: *mut u8, len: usize) -> Value {
    // SAFETY: `ptr` came from `heart_alloc(len)` and JavaScript has filled it.
    let bytes = unsafe { Vec::from_raw_parts(ptr, len, len) };
    serde_json::from_slice(&bytes).unwrap_or(Value::Null)
}

/// Reserves `len` bytes for an input. Ownership passes to the next call.
#[no_mangle]
pub extern "C" fn heart_alloc(len: usize) -> *mut u8 {
    let mut buffer = Vec::<u8>::with_capacity(len);
    let ptr = buffer.as_mut_ptr();
    std::mem::forget(buffer);
    ptr
}

/// Address of the latest result.
#[no_mangle]
pub extern "C" fn heart_result_ptr() -> *const u8 {
    RESULT.with(|r| r.borrow().as_ptr())
}

/// Length of the latest result.
#[no_mangle]
pub extern "C" fn heart_result_len() -> usize {
    RESULT.with(|r| r.borrow().len())
}

/// Starts the Core. The input is
/// `{"card", "instance", "seed": [32 bytes], "custom", "rules", "allowlist", "model", "dailyBudgetUsd",
/// "autonomyLevel", "modules"}`, where `modules` holds the settings of the
/// `inventory`, `config`, `telemetry` and `diagnostics` modules the Card
/// lists, and `autonomyLevel` is the promised Autonomy Level (0 to 5). A
/// model at A3 or above needs the brain switch, which a page has not.
#[no_mangle]
pub extern "C" fn heart_start(ptr: *mut u8, len: usize, now_ms: f64) -> i32 {
    let v = input(ptr, len);
    let mut cfg = Config::example();
    if v["card"].is_object() {
        cfg.card = v["card"].clone();
    }
    if let Some(i) = v["instance"].as_str() {
        cfg.instance = i.to_string();
    }
    let list = |key: &str| v[key].as_array().cloned().unwrap_or_default();
    cfg.custom = list("custom");
    cfg.rules = list("rules");
    cfg.allowlist = list("allowlist");
    if v["modules"].is_object() {
        cfg.modules = v["modules"].clone();
    }
    // The page holds the user's own key and calls the provider when it
    // receives a `consult` effect, so the key never enters the Core.
    if v["model"] == json!(true) {
        cfg.model = true;
        cfg.model_tier = v["modelTier"].as_str().unwrap_or("cloud").to_string();
    }
    if let Some(level) = v["autonomyLevel"].as_u64() {
        cfg.autonomy_level = u8::try_from(level.min(5)).unwrap_or(5);
    }
    if let Some(budget) = v["dailyBudgetUsd"].as_f64() {
        cfg.daily_budget_usd = budget;
    }
    let mut seed = [0u8; 32];
    for (slot, byte) in seed.iter_mut().zip(v["seed"].as_array().into_iter().flatten()) {
        *slot = byte.as_u64().unwrap_or(0) as u8;
    }
    match Core::new(cfg, seed, now_ms as u64) {
        Ok(core) => {
            CORE.with(|c| *c.borrow_mut() = Some(core));
            0
        }
        Err(e) => {
            set_result(&json!({"error": e}));
            -1
        }
    }
}

/// Handles a request: `{"method", "path", "body", "clearance", "kind", "principal", "scopes", "presence", "local"}`.
///
/// Stores `{"status", "body"}`, or `{"effect", "token"}` when the page must
/// do something, such as call a model, and pass the result to `heart_resume`.
#[no_mangle]
pub extern "C" fn heart_api(ptr: *mut u8, len: usize, now_ms: f64) -> i32 {
    let v = input(ptr, len);
    let caller = Caller {
        principal: v["principal"].as_str().map(str::to_string),
        kind: v["kind"].as_str().and_then(Kind::parse).unwrap_or(Kind::Peer),
        clearance: v["clearance"].as_str().and_then(Level::parse).unwrap_or(Level::Public),
        scopes: v["scopes"]
            .as_array()
            .map(|s| s.iter().filter_map(|x| x.as_str().map(str::to_string)).collect())
            .unwrap_or_default(),
        // The page must verify a passkey assertion for this digest itself,
        // with the browser's WebAuthn API, before passing it here.
        presence: v["presence"].as_str().map(str::to_string),
        // The page says when the person is at the device itself.
        local: v["local"] == true,
        // Qualifications the page's login vouches for (API Standard 8.2).
        qualifications: v["qualifications"]
            .as_array()
            .map(|s| s.iter().filter_map(|x| x.as_str().map(str::to_string)).collect())
            .unwrap_or_default(),
    };
    let body = if v["body"].is_null() { Vec::new() } else { v["body"].to_string().into_bytes() };
    let request = Request {
        method: v["method"].as_str().unwrap_or("GET").to_string(),
        path: v["path"].as_str().unwrap_or("").to_string(),
        query: Vec::new(),
        body,
        caller,
        idempotency_key: v["idempotencyKey"].as_str().map(str::to_string),
        valid_until: None,
        not_before: None,
    };
    CORE.with(|c| match c.borrow_mut().as_mut() {
        Some(core) => {
            let step = core.api(request, now_ms as u64);
            report(step);
            0
        }
        None => -1,
    })
}

/// Passes an effect's result back: `{"token", "ok"}` or `{"token", "error"}`.
#[no_mangle]
pub extern "C" fn heart_resume(ptr: *mut u8, len: usize, now_ms: f64) -> i32 {
    let v = input(ptr, len);
    let token = v["token"].as_u64().unwrap_or(0);
    let result = match v["error"].as_str() {
        Some(e) => Err(e.to_string()),
        None => Ok(v["ok"].clone()),
    };
    CORE.with(|c| match c.borrow_mut().as_mut() {
        Some(core) => {
            report(core.resume(token, result, now_ms as u64));
            0
        }
        None => -1,
    })
}

/// Reports an event, metric or state from the app itself, in the host feed
/// format. Returns 0, or -1 with the reason as the result.
#[no_mangle]
pub extern "C" fn heart_report(ptr: *mut u8, len: usize, now_ms: f64) -> i32 {
    let v = input(ptr, len);
    CORE.with(|c| match c.borrow_mut().as_mut() {
        Some(core) => match core.host_report(&v, now_ms as u64) {
            Ok(()) => 0,
            Err(e) => {
                set_result(&json!({"error": e}));
                -1
            }
        },
        None => -1,
    })
}

/// Gives the Core time to work.
#[no_mangle]
pub extern "C" fn heart_tick(now_ms: f64) {
    CORE.with(|c| {
        if let Some(core) = c.borrow_mut().as_mut() {
            core.tick(now_ms as u64);
        }
    });
}

fn report(step: Step) {
    match step {
        Step::Done(r) => set_result(&json!({"status": r.status, "body": r.json()})),
        Step::Effect { token, effect } => {
            let effect = match effect {
                Effect::Native { native } => json!({"kind": "native", "native": native}),
                Effect::Handler { name, arguments } => json!({"kind": "handler", "name": name, "arguments": arguments}),
                Effect::Consult { request } => json!({"kind": "consult", "request": request}),
                Effect::Safety { request } => json!({"kind": "safety", "request": request}),
                Effect::Simulate { mission } => json!({"kind": "simulate", "mission": mission}),
                Effect::Machine { operation, request } => {
                    json!({"kind": "machine", "operation": operation, "request": request})
                }
                Effect::Lifecycle { action, operation, request } => {
                    json!({"kind": "lifecycle", "action": action, "operation": operation, "request": request})
                }
                Effect::ApplyConfig { action, revision, values } => {
                    json!({"kind": "config", "action": action, "revision": revision, "values": values})
                }
                Effect::Diagnostic { run, test, action, timeout_sec } => {
                    json!({"kind": "diagnostic", "run": run, "test": test, "action": action, "timeoutSec": timeout_sec})
                }
                Effect::UpdateCheck => json!({"kind": "update-check"}),
                Effect::UpdateDownload { update, action, manifest } => {
                    json!({"kind": "update-download", "update": update, "action": action, "manifest": manifest})
                }
                Effect::UpdateInstall { update, action, manifest } => {
                    json!({"kind": "update-install", "update": update, "action": action, "manifest": manifest})
                }
                Effect::Rollback { update, package, version } => {
                    json!({"kind": "rollback", "update": update, "package": package, "version": version})
                }
                Effect::ArtifactPut { id, content } => {
                    json!({"kind": "artifact-put", "id": id, "content": heart_core::codec::encode(&content)})
                }
                Effect::ArtifactGet { id } => json!({"kind": "artifact-get", "id": id}),
                Effect::ArtifactDelete { id } => json!({"kind": "artifact-delete", "id": id}),
                Effect::Regression { action, purpose, candidate, suite, timeout_sec } => {
                    json!({"kind": "regression", "action": action, "purpose": purpose, "candidate": candidate,
                        "suite": suite, "timeoutSec": timeout_sec})
                }
                Effect::Attest { claims } => json!({"kind": "attest", "claims": claims}),
                Effect::RotateKey { action, system, overlap_sec } => {
                    json!({"kind": "rotate-key", "action": action, "system": system, "overlapSec": overlap_sec})
                }
                Effect::ClaimCode { code, owner_changed } => {
                    json!({"kind": "claim-code", "code": code, "ownerChanged": owner_changed})
                }
                Effect::Reason { upstream, provider, model, prompt } => {
                    json!({"kind": "reason", "upstream": upstream, "provider": provider, "model": model, "prompt": prompt})
                }
            };
            set_result(&json!({"token": token, "effect": effect}));
        }
    }
}
