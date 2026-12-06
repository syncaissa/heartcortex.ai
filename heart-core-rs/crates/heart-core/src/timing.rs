//! Requests that expire, and Action stages (API Standard 6.3 rules 7 and 8;
//! Part 6, Section 9.5).
use crate::api::fail;
use crate::core_impl::{Core, Request, Step};
use crate::time::parse_rfc3339;
use alloc::{format, string::String};
use serde_json::{json, Value};

/// Default longest `Heart-Valid-Until` on a request that needs control, in seconds.
pub const DEFAULT_MAX_VALID_SEC: u64 = 10;

impl Core {
    /// Reads `Heart-Valid-Until` and `Heart-Not-Before` on a changing
    /// request: `409 expired` after the first, `409 conflict` before the
    /// second, and `409 conflict` for any time limit while the clock is not
    /// trusted (6.3 rule 7).
    pub(crate) fn request_times(&mut self, req: &Request) -> Result<Option<u64>, Step> {
        if req.valid_until.is_none() && req.not_before.is_none() {
            return Ok(None);
        }
        let parse = |v: &Option<String>, name: &str| -> Result<Option<u64>, Step> {
            match v {
                None => Ok(None),
                Some(t) => parse_rfc3339(t)
                    .map(Some)
                    .ok_or_else(|| fail(400, "invalid-request", &format!("{name} must be an RFC 3339 time"))),
            }
        };
        let until = parse(&req.valid_until, "Heart-Valid-Until")?;
        let not_before = parse(&req.not_before, "Heart-Not-Before")?;
        if self.clock_unsynced() {
            self.raise(
                "connectivity.clock-unsynced",
                "warning",
                None,
                Some("A time-limited request came while the clock is not trusted"),
            );
            return Err(fail(
                409,
                "conflict",
                "This system cannot trust its clock, so it refuses time-limited requests",
            ));
        }
        if until.is_some_and(|u| self.now >= u) {
            return Err(fail(409, "expired", "The request arrived after its Heart-Valid-Until"));
        }
        if let Some(nb) = not_before.filter(|nb| self.now < *nb) {
            let mut step = fail(409, "conflict", "Not before Heart-Not-Before: send it again then");
            if let Step::Done(r) = &mut step {
                r.headers.push(("Retry-After".into(), format!("{}", (nb - self.now).div_ceil(1000))));
            }
            return Err(step);
        }
        Ok(until)
    }

    /// A request that needs control must carry `Heart-Valid-Until`, at most
    /// `limits.maxValidSec` ahead (6.3 rule 7.3).
    /// A hazardous request may add its arm window, so its approvals fit (7.3).
    pub(crate) fn control_timing(&self, hazardous: bool) -> Result<(), Step> {
        let what =
            if self.profiles.expiring_physical() { "A physical command" } else { "A command that needs control" };
        let arm = if hazardous {
            self.cfg
                .card
                .pointer("/limits/armWindowSec")
                .and_then(Value::as_u64)
                .unwrap_or(crate::hazard::DEFAULT_ARM_SEC)
        } else {
            0
        };
        let max = self.max_valid_sec() + arm;
        match self.req_valid_until {
            None => Err(fail(400, "invalid-request", &format!("{what} must carry Heart-Valid-Until"))),
            Some(u) if u > self.now + max * 1000 => Err(fail(
                400,
                "invalid-request",
                &format!("Heart-Valid-Until may be at most {max} s ahead on this machine"),
            )),
            Some(_) => Ok(()),
        }
    }

    /// The longest `Heart-Valid-Until` ahead on a command, in seconds
    /// (`card.limits.maxValidSec`, default 10).
    pub(crate) fn max_valid_sec(&self) -> u64 {
        self.cfg.card.pointer("/limits/maxValidSec").and_then(Value::as_u64).unwrap_or(DEFAULT_MAX_VALID_SEC)
    }

    /// True if an Action may still be carried out; otherwise it ends `expired`.
    pub(crate) fn still_valid(&mut self, id: &str) -> Result<(), Step> {
        let until = self.st.actions.get(id).and_then(|a| a["_validUntil"].as_u64());
        if until.is_some_and(|u| self.now >= u) {
            self.set_action(id, "expired", Some("Its Heart-Valid-Until passed before it could be carried out"));
            return Err(fail(409, "expired", "The request's Heart-Valid-Until passed before it could be carried out"));
        }
        Ok(())
    }

    /// Records the stage a status change means (6.3 rule 8).
    pub(crate) fn stage(a: &mut Value, status: &str, at: &str) {
        let has = |a: &Value, s: &str| a["stages"].as_array().is_some_and(|x| x.iter().any(|e| e["stage"] == s));
        let push = |a: &mut Value, s: &str| {
            if !has(a, s) {
                if !a["stages"].is_array() {
                    a["stages"] = json!([]);
                }
                if let Some(list) = a["stages"].as_array_mut() {
                    list.push(json!({"stage": s, "at": at}));
                }
            }
        };
        // A pre-approved mission step is accepted when it is checked at its
        // time, not when its second person approves it (13.2 rule 26.9.6).
        if status == "approved" && a["_preapproved"] == true {
            return;
        }
        match status {
            "approved" | "armed" | "accepted" => push(a, "accepted"),
            "running" => {
                push(a, "accepted");
                push(a, "started");
            }
            "succeeded" => {
                push(a, "accepted");
                push(a, "started");
                push(a, "completed");
            }
            "failed" | "expired" | "refused" => push(a, "failed"),
            _ => {}
        }
    }
}
