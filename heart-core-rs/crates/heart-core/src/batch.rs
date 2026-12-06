//! The module `batch` (API Standard 13.2 rule 9): several operations in one
//! call. Each item goes through the same route as a request sent alone: its
//! scope, the caller's clearance, the gate with its own risk, proof of
//! presence for its own Action, and its own `Idempotency-Key`. An item that
//! needs the host waits for its effect; the batch goes on afterwards.
//!
//! Settings, optional, in [`Config::modules`](crate::Config): `batch`:
//! `{"maxItems": 100}`. The Card's `limits.maxBatch` also bounds a batch.
use crate::api::{fail, json_reply};
use crate::core_impl::{Caller, Core, Request, Response, Step};
use crate::manage::only_keys;
use crate::modules::setting_of;
use alloc::{
    format,
    string::{String, ToString},
    vec::Vec,
};
use serde_json::{json, Value};

/// Items in one batch, by default and at most (the schema's `maxItems`).
pub const MAX_ITEMS: (u64, u64) = (100, 100);

/// A batch on its way through its items.
pub(crate) struct BatchRun {
    items: Vec<Value>,
    next: usize,
    results: Vec<Value>,
    stop_on_error: bool,
    stopped: bool,
    caller: Caller,
    /// The batch's own `Idempotency-Key` header, from which each item's comes.
    key_base: Option<String>,
    /// The batch's scoped key, kept with its whole answer at the end.
    pub(crate) key: Option<String>,
}

/// Splits `path?query` and decodes the query.
fn split_query(path: &str) -> (String, Vec<(String, String)>) {
    let Some((p, q)) = path.split_once('?') else { return (path.to_string(), Vec::new()) };
    let query = q
        .split('&')
        .filter(|kv| !kv.is_empty())
        .map(|kv| {
            let (k, v) = kv.split_once('=').unwrap_or((kv, ""));
            (decode(k), decode(v))
        })
        .collect();
    (p.to_string(), query)
}

fn decode(s: &str) -> String {
    let b = s.as_bytes();
    let mut out = Vec::with_capacity(b.len());
    let mut i = 0;
    while i < b.len() {
        match b[i] {
            b'+' => out.push(b' '),
            b'%' if i + 2 < b.len() => {
                match u8::from_str_radix(core::str::from_utf8(&b[i + 1..i + 3]).unwrap_or("zz"), 16) {
                    Ok(x) => {
                        out.push(x);
                        i += 2;
                    }
                    Err(_) => out.push(b'%'),
                }
            }
            x => out.push(x),
        }
        i += 1;
    }
    String::from_utf8_lossy(&out).to_string()
}

impl Core {
    /// `POST /heart/v1/batch`.
    pub(crate) fn batch(&mut self, body: &Value, req: &Request) -> Step {
        if !self.module_on("batch") {
            return fail(501, "not-implemented", "Not offered by this system");
        }
        let bad = |d: &str| fail(400, "invalid-request", d);
        if !only_keys(body, &["requests", "stopOnError"]) {
            return bad("The body is {\"requests\", \"stopOnError\"}");
        }
        if body.get("stopOnError").is_some_and(|s| !s.is_boolean()) {
            return bad("stopOnError is true or false");
        }
        let Some(items) = body["requests"].as_array().filter(|r| !r.is_empty()) else {
            return bad("requests lists at least one request");
        };
        if items.len() as u64 > MAX_ITEMS.1 {
            return bad("A batch holds at most 100 requests");
        }
        let mut most = setting_of(self.module("batch"), "maxItems", MAX_ITEMS);
        if let Some(l) = self.cfg.card["limits"]["maxBatch"].as_u64().filter(|l| *l > 0) {
            most = most.min(l);
        }
        if items.len() as u64 > most {
            return fail(422, "out-of-range", &format!("This system takes at most {most} requests in one batch"));
        }
        for item in items {
            let ok = only_keys(item, &["method", "path", "body", "id"])
                && matches!(item["method"].as_str(), Some("GET" | "POST" | "PUT" | "PATCH" | "DELETE"))
                && item["path"].as_str().is_some_and(|p| p.starts_with('/') && p.len() <= 2048)
                && item.get("id").is_none_or(|i| i.as_str().is_some_and(|i| i.len() <= 128));
            if !ok {
                return bad("Each request is {\"method\", \"path\", \"body\", \"id\"}, with a path starting with /");
            }
        }
        // A batch never reaches a hazardous target (API Standard 6.3 rule 6.1).
        for item in items {
            let path = item["path"].as_str().unwrap_or("");
            let segs: Vec<&str> = path.split('/').filter(|s| !s.is_empty()).collect();
            let target = match (item["method"].as_str(), segs.as_slice()) {
                (Some("POST"), ["heart", "v1", "capabilities", name, "invoke"]) => (*name).to_string(),
                (Some("PUT"), ["heart", "v1", "properties", name]) => format!("property:{name}"),
                (Some(m), _) => format!("{m} {path}"),
                _ => String::new(),
            };
            if self.target_hazardous(&target) {
                return fail(400, "invalid-request", "A batch can never hold a hazardous request");
            }
        }
        let run = BatchRun {
            items: items.clone(),
            next: 0,
            results: Vec::new(),
            stop_on_error: body["stopOnError"] == true,
            stopped: false,
            caller: req.caller.clone(),
            key_base: req.idempotency_key.clone(),
            key: None,
        };
        self.batch_continue(run)
    }

    /// Runs items until one needs the host, or all are done.
    fn batch_continue(&mut self, mut run: BatchRun) -> Step {
        while run.next < run.items.len() && !run.stopped {
            let item = run.items[run.next].clone();
            let (path, query) = split_query(item["path"].as_str().unwrap_or("/"));
            if path.trim_end_matches('/') == "/heart/v1/batch" {
                let r = crate::api::problem(400, "invalid-request", "A batch cannot hold a batch");
                Self::batch_record(&mut run, &r);
                continue;
            }
            let sub = Request {
                method: item["method"].as_str().unwrap_or("GET").to_string(),
                path,
                query,
                body: item.get("body").map(|b| b.to_string().into_bytes()).unwrap_or_default(),
                caller: run.caller.clone(),
                // An item that needs a key uses the batch's, with its position (rule 9.2).
                idempotency_key: run.key_base.as_ref().map(|k| format!("{}.{}", &k[..k.len().min(240)], run.next)),
                valid_until: None,
                not_before: None,
            };
            match self.route(sub) {
                Step::Done(r) => Self::batch_record(&mut run, &r),
                Step::Effect { token, effect } => {
                    self.batch_tokens.insert(token, run);
                    return Step::Effect { token, effect };
                }
            }
        }
        let step = json_reply(200, &json!({"results": run.results, "stopped": run.stopped}));
        if let Some(k) = run.key.take() {
            self.idempotency_track(k, &step);
        }
        step
    }

    fn batch_record(run: &mut BatchRun, r: &Response) {
        let item = &run.items[run.next];
        let body = if r.body.is_empty() {
            Value::Null
        } else {
            serde_json::from_slice(&r.body).unwrap_or_else(|_| json!(String::from_utf8_lossy(&r.body)))
        };
        let mut result = json!({"status": r.status, "body": body});
        if let Some(id) = item.get("id") {
            result["id"] = id.clone();
        }
        if let Some((_, at)) = r.headers.iter().find(|(h, _)| h == "Location") {
            result["location"] = json!(at);
        }
        run.results.push(result);
        run.next += 1;
        if run.stop_on_error && r.status >= 400 && run.next < run.items.len() {
            run.stopped = true;
        }
    }

    /// Goes on with a batch once the host answered an item's effect.
    pub(crate) fn batch_after(&mut self, run: BatchRun, step: Step) -> Step {
        match step {
            Step::Effect { token, effect } => {
                self.batch_tokens.insert(token, run);
                Step::Effect { token, effect }
            }
            Step::Done(r) => {
                let mut run = run;
                Self::batch_record(&mut run, &r);
                self.batch_continue(run)
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn queries_are_split_and_decoded() {
        let (p, q) = split_query("/heart/v1/rhythm?limit=5&category=tending%2Fx&a+b=c");
        assert_eq!(p, "/heart/v1/rhythm");
        assert_eq!(
            q,
            vec![("limit".into(), "5".into()), ("category".into(), "tending/x".into()), ("a b".into(), "c".into())]
        );
        assert_eq!(decode("100%"), "100%");
        assert_eq!(decode("%zz"), "%zz");
    }
}
