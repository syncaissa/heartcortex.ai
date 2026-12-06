//! Module authority (API Standard 13.2 rule 24; Part 6, Section 9.2):
//! one control holder for a machine that moves.
//!
//! - A `local` holder is any person on the local interface. Nobody elsewhere
//!   can take control from them, and they can take it from anyone (reclaim).
//! - A `remote`, `fleet` or `autonomy` holder holds a lease, counted on the
//!   Core's clock from when the claim or renewal arrived. A clock that goes
//!   back ends it. The Core never extends a lease by itself.
//! - When a lease ends unrenewed, the Card's link-loss policy for that kind
//!   is handed to the host ([`Core::take_link_losses`]), the system raises
//!   `connectivity.control-lost`, and nobody holds control.
//! - A request that needs control is checked against the holder when it
//!   arrives and again just before it is carried out (`control` epoch), so a
//!   request accepted under one holder never runs under another.
//!
//! Control is never saved: after a restart nobody holds it.
use crate::core_impl::{Caller, Core};
use crate::time::rfc3339;
use crate::vocab::Kind;
use alloc::{format, string::String, string::ToString, vec::Vec};
use serde_json::{json, Value};

/// The holder kinds.
pub const KINDS: &[&str] = &["local", "remote", "fleet", "autonomy"];
/// The link-loss policies.
pub const POLICIES: &[&str] = &["hold", "stop", "return-home", "finish-task", "continue-mission", "safe-mode"];
/// Default shortest and longest lease, in ms.
pub const DEFAULT_MIN_MS: u64 = 500;
/// Default longest lease, in ms.
pub const DEFAULT_MAX_MS: u64 = 60_000;
/// Default and longest time a handover offer stays open, in seconds.
pub const OFFER_DEFAULT_SEC: u64 = 30;
/// Longest handover offer.
pub const OFFER_MAX_SEC: u64 = 300;

/// The current holder.
#[derive(Clone, Debug)]
pub struct Holder {
    /// `local`, `remote`, `fleet` or `autonomy`.
    pub kind: String,
    /// Who claimed (absent for `local`).
    pub principal: Option<String>,
    /// The initiator kind that claimed.
    pub caller: Kind,
    /// The lease ID (absent for `local`).
    pub lease: Option<String>,
    /// Lease length in ms (0 for `local`).
    pub lease_ms: u64,
    /// When the claim or last renewal arrived, on the Core's clock.
    pub received: u64,
    /// When the lease ends.
    pub until: u64,
    /// When control was taken.
    pub since: u64,
    /// Changes whenever control changes hands.
    pub epoch: u64,
}

impl Holder {
    fn leased(&self) -> bool {
        self.kind != "local"
    }
}

/// An open handover offer.
#[derive(Clone, Debug)]
pub struct Offer {
    /// The holder kind the claimer will be.
    pub kind: String,
    /// The claimer.
    pub principal: String,
    /// When the offer closes.
    pub until: u64,
}

/// Live control state. Never saved.
#[derive(Clone, Debug, Default)]
pub struct Live {
    /// The holder, if any.
    pub holder: Option<Holder>,
    /// An open handover.
    pub offer: Option<Offer>,
    /// The last lease that ran out.
    pub last_loss: Option<Value>,
    /// Link losses for the host to carry out.
    pub losses: Vec<Value>,
    /// Counts changes of hands.
    pub epoch: u64,
}

/// A refusal: status, problem code and detail.
pub type Refusal = (u16, &'static str, String);

fn refuse(status: u16, code: &'static str, detail: &str) -> Refusal {
    (status, code, detail.to_string())
}

fn not_holder() -> Refusal {
    refuse(409, "not-control-holder", "This needs control of the machine, and the caller does not hold it")
}

impl Core {
    /// True if the system offers the `authority` module.
    pub(crate) fn authority_on(&self) -> bool {
        self.cfg.card["modules"].as_array().is_some_and(|m| m.iter().any(|x| x == "authority"))
    }

    fn authority_kinds(&self) -> Vec<String> {
        self.cfg.card.pointer("/authority/kinds").and_then(Value::as_array).map_or_else(
            || alloc::vec!["local".to_string(), "remote".to_string()],
            |a| a.iter().filter_map(Value::as_str).map(ToString::to_string).collect(),
        )
    }

    fn lease_bounds_ms(&self) -> (u64, u64) {
        let ms = |key: &str, default: u64| {
            self.cfg
                .card
                .pointer(key)
                .and_then(Value::as_f64)
                .filter(|v| *v > 0.0)
                .map_or(default, |v| (v * 1000.0) as u64)
        };
        (ms("/limits/minLeaseSec", DEFAULT_MIN_MS).max(1), ms("/limits/maxLeaseSec", DEFAULT_MAX_MS))
    }

    /// The link-loss policy for a holder kind. `continue-mission` is `hold`
    /// while no mission with a stated end is running (13.2 rule 24.8).
    pub(crate) fn link_loss_policy(&self, kind: &str) -> String {
        let p = self
            .cfg
            .card
            .pointer(&format!("/authority/onLinkLoss/{kind}"))
            .and_then(Value::as_str)
            .filter(|p| POLICIES.contains(p))
            .unwrap_or("hold");
        // Nothing moves the machine on its own while a lockout is in place (13.2 rule 27.9).
        if self.locked_out() && matches!(p, "return-home" | "finish-task" | "continue-mission") {
            return "hold".to_string();
        }
        if p == "continue-mission" {
            "hold".to_string()
        } else {
            p.to_string()
        }
    }

    /// The link-loss policy in force for a holder kind, as `GET /authority`
    /// reports it: `continue-mission` while a mission is running (every
    /// mission states its end, `endsBy`), otherwise what a loss now applies
    /// (13.2 rule 24.8).
    fn link_loss_in_force(&self, kind: &str) -> String {
        let named = self.cfg.card.pointer(&format!("/authority/onLinkLoss/{kind}")).and_then(Value::as_str);
        let running = self.st.missions.values().any(|m| m["status"] == "running");
        if named == Some("continue-mission") && running && !self.locked_out() {
            return "continue-mission".to_string();
        }
        self.link_loss_policy(kind)
    }

    fn holder_alive(&self, h: &Holder) -> bool {
        !h.leased() || (self.now >= h.received && self.now < h.until)
    }

    /// Ends a lease that ran out (and an offer that closed). Runs before any
    /// request is served and on every tick.
    pub(crate) fn authority_tick(&mut self) {
        if self.auth.offer.as_ref().is_some_and(|o| self.now >= o.until) {
            self.auth.offer = None;
        }
        let Some(h) = self.auth.holder.clone() else { return };
        if self.holder_alive(&h) {
            return;
        }
        self.lose_control(&h, "The control lease ran out without a renewal");
    }

    /// Ends a leased holder's control and hands its link-loss policy to the host.
    fn lose_control(&mut self, h: &Holder, why: &str) {
        let policy = self.link_loss_policy(&h.kind);
        let at = rfc3339(self.now);
        self.auth.holder = None;
        self.auth.offer = None;
        self.auth.epoch += 1;
        let loss = json!({"at": at, "kind": h.kind, "policy": policy});
        self.auth.last_loss = Some(loss.clone());
        let mut out = loss;
        out["lease"] = json!(h.lease);
        out["principal"] = json!(h.principal);
        self.auth.losses.push(out);
        self.record("system.authority.lease-expired", "system", "warning", None, &format!("{why}: {policy}"));
        self.raise(
            "connectivity.control-lost",
            "warning",
            None,
            Some(&format!("{why}; the machine was asked to {policy}")),
        );
        self.dirty = true;
    }

    /// Ends a control lease that ran out, and nothing else: for a host that
    /// checks leases more often than it ticks.
    pub fn authority_poll(&mut self, now: u64) {
        self.now = now;
        self.authority_tick();
    }

    /// Link losses the host must carry out now through the machine's
    /// controller: `{"at", "kind", "policy", "lease", "principal"}`. Each is
    /// handed over once.
    pub fn take_link_losses(&mut self) -> Vec<Value> {
        core::mem::take(&mut self.auth.losses)
    }

    /// The host reports what the controller did about the last link loss.
    pub fn link_loss_outcome(&mut self, outcome: &str) {
        if let Some(l) = self.auth.last_loss.as_mut() {
            l["outcome"] = json!(outcome.chars().take(500).collect::<String>());
            self.dirty = true;
        }
    }

    /// True if `caller` is the current holder.
    fn is_holder(&self, caller: &Caller) -> bool {
        let Some(h) = &self.auth.holder else { return false };
        if !self.holder_alive(h) {
            return false;
        }
        if h.kind == "local" {
            return caller.local && caller.kind == Kind::Human;
        }
        caller.principal.is_some() && caller.principal == h.principal && caller.kind == h.caller
    }

    /// For a request that needs control: the control epoch it was accepted
    /// under, or `409 not-control-holder`.
    pub(crate) fn control_for(&self, caller: &Caller) -> Result<u64, Refusal> {
        if self.is_holder(caller) {
            Ok(self.auth.holder.as_ref().map_or(0, |h| h.epoch))
        } else {
            Err(not_holder())
        }
    }

    /// True if control is still with the holder a request was accepted under.
    pub(crate) fn control_still(&self, epoch: u64) -> bool {
        self.auth.holder.as_ref().is_some_and(|h| h.epoch == epoch && self.holder_alive(h))
    }

    /// True if invoking this capability (or custom definition) needs control.
    pub(crate) fn needs_control(&self, cap: &Value) -> bool {
        if !self.authority_on() {
            return false;
        }
        if cap["needsAuthority"] == json!(true) {
            return true;
        }
        cap["writes"].as_str().is_some_and(|p| self.property_needs_control(p))
    }

    /// True if writing a property needs control: the property's definition,
    /// or any capability that writes it, says so.
    pub(crate) fn property_needs_control(&self, name: &str) -> bool {
        self.authority_on()
            && (self.customs.get(name).is_some_and(|d| d["needsAuthority"] == json!(true))
                || self.capabilities().iter().any(|c| c["writes"] == name && c["needsAuthority"] == json!(true)))
    }

    /// Stop ends an `autonomy` lease at once, with its policy (13.2 rule 24.9).
    pub(crate) fn authority_stop(&mut self) {
        if let Some(h) = self.auth.holder.clone().filter(|h| h.kind == "autonomy") {
            self.lose_control(&h, "Stop ended the system's own control");
        }
    }

    /// The `heart.authority` data.
    pub(crate) fn authority_view(&self) -> Value {
        let (min, max) = self.lease_bounds_ms();
        let mut on = json!({});
        for k in ["remote", "fleet", "autonomy"] {
            if self.authority_kinds().iter().any(|x| x == k) {
                on[k] = json!(self.link_loss_in_force(k));
            }
        }
        let mut v = json!({"state": "free", "kinds": self.authority_kinds(), "onLinkLoss": on,
            "leaseSec": {"min": min as f64 / 1000.0, "max": max as f64 / 1000.0}});
        if let Some(h) = self.auth.holder.as_ref().filter(|h| self.holder_alive(h)) {
            v["state"] = json!("held");
            let mut holder = json!({"kind": h.kind, "leased": h.leased(), "since": rfc3339(h.since)});
            if h.leased() {
                holder["principal"] = json!(h.principal);
                holder["lease"] = json!(h.lease);
                holder["leaseSec"] = json!(h.lease_ms as f64 / 1000.0);
                holder["leaseUntil"] = json!(rfc3339(h.until));
                holder["onLinkLoss"] = json!(self.link_loss_in_force(&h.kind));
            }
            v["holder"] = holder;
        }
        if let Some(o) = &self.auth.offer {
            v["offer"] = json!({"to": {"kind": o.kind, "principal": o.principal}, "until": rfc3339(o.until)});
        }
        if let Some(l) = &self.auth.last_loss {
            v["lastLoss"] = l.clone();
        }
        v
    }

    fn check_fields(body: &Value, allowed: &[&str]) -> Result<(), Refusal> {
        let Some(m) = body.as_object() else {
            return Err(refuse(400, "invalid-request", "The body must be a JSON object"));
        };
        if let Some(k) = m.keys().find(|k| !allowed.contains(&k.as_str())) {
            return Err(refuse(400, "invalid-request", &format!("Unknown field {k}")));
        }
        if m.get("reason").is_some_and(|r| !r.as_str().is_some_and(|r| r.chars().count() <= 500)) {
            return Err(refuse(400, "invalid-request", "reason must be text of at most 500 characters"));
        }
        Ok(())
    }

    /// Checks a claim before anyone is asked to approve it, and again when
    /// it runs. Answers whether it is a lease (`destructive`) or a local
    /// claim (`write`).
    pub(crate) fn claim_check(&self, body: &Value, caller: &Caller) -> Result<bool, Refusal> {
        Self::check_fields(body, &["kind", "leaseSec", "reason"])?;
        let Some(kind) = body["kind"].as_str().filter(|k| KINDS.contains(k)) else {
            return Err(refuse(400, "invalid-request", "kind must be local, remote, fleet or autonomy"));
        };
        if !self.authority_kinds().iter().any(|k| k == kind) {
            return Err(refuse(409, "conflict", &format!("This machine does not accept {kind} control")));
        }
        let matches = match kind {
            "local" => caller.local && caller.kind == Kind::Human,
            "remote" => !caller.local && caller.kind == Kind::Human,
            "fleet" => caller.kind == Kind::Peer,
            _ => matches!(caller.kind, Kind::Rule | Kind::Ai),
        };
        if !matches {
            return Err(refuse(
                403,
                "capability-not-allowed",
                match kind {
                    "local" => "local control is claimed only by a person on the local interface",
                    "remote" => "remote control is claimed by a person elsewhere",
                    "fleet" => "fleet control is claimed by a peer: a Gateway or fleet manager",
                    _ => "autonomy control is claimed by the system's own rules or AI",
                },
            ));
        }
        if kind == "local" {
            if body.get("leaseSec").is_some() {
                return Err(refuse(400, "invalid-request", "local control has no lease"));
            }
        } else {
            let (min, max) = self.lease_bounds_ms();
            let Some(sec) = body["leaseSec"].as_f64().filter(|s| *s > 0.0) else {
                return Err(refuse(400, "invalid-request", "leaseSec is required: a number of seconds"));
            };
            let ms = (sec * 1000.0) as u64;
            if ms < min || ms > max {
                return Err(refuse(
                    422,
                    "out-of-range",
                    &format!("leaseSec must be from {} to {}", min as f64 / 1000.0, max as f64 / 1000.0),
                ));
            }
        }
        if let Some(h) = self.auth.holder.as_ref().filter(|h| self.holder_alive(h)) {
            let offered = self.auth.offer.as_ref().is_some_and(|o| {
                o.kind == kind && caller.principal.as_deref() == Some(o.principal.as_str()) && self.now < o.until
            });
            let same = self.is_holder(caller) && h.kind == kind;
            if !offered && !same {
                return Err(refuse(409, "conflict", "Someone else holds control; they may hand it over"));
            }
            if h.kind == "local" && kind != "local" {
                // A person at the machine is never displaced from elsewhere,
                // except by their own handover (offered above).
                if !offered {
                    return Err(refuse(409, "conflict", "A person at the machine holds control"));
                }
            }
        }
        Ok(kind != "local")
    }

    /// Carries out a checked claim.
    pub(crate) fn claim_run(&mut self, body: &Value, caller: &Caller) -> Result<Value, Refusal> {
        self.claim_check(body, caller)?;
        let kind = body["kind"].as_str().unwrap_or("local").to_string();
        let ms = body["leaseSec"].as_f64().map_or(0, |s| (s * 1000.0) as u64);
        let handover = self.auth.holder.as_ref().is_some_and(|h| !(self.is_holder(caller) && h.kind == kind));
        self.auth.epoch += 1;
        let lease = if kind == "local" { None } else { Some(self.uuid()) };
        self.auth.holder = Some(Holder {
            kind: kind.clone(),
            principal: if kind == "local" { None } else { caller.principal.clone() },
            caller: caller.kind,
            lease,
            lease_ms: ms,
            received: self.now,
            until: self.now.saturating_add(ms),
            since: self.now,
            epoch: self.auth.epoch,
        });
        self.auth.offer = None;
        let what = if handover { "system.authority.handed-over" } else { "system.authority.claimed" };
        self.record(what, "system", "info", None, &format!("Control taken: {kind}"));
        self.resolve_control_lost();
        self.dirty = true;
        Ok(self.authority_view())
    }

    fn resolve_control_lost(&mut self) {
        let ids: Vec<String> = self
            .st
            .arrhythmias
            .iter()
            .filter(|(_, a)| a["code"] == "connectivity.control-lost" && a["status"] != "resolved")
            .map(|(k, _)| k.clone())
            .collect();
        for id in ids {
            self.resolve_alert(&id);
        }
    }

    fn holder_with_lease(&self, body: &Value, caller: &Caller) -> Result<Holder, Refusal> {
        let Some(h) = self.auth.holder.clone().filter(|h| self.holder_alive(h)) else {
            return Err(refuse(409, "conflict", "Nobody holds control: claim it again"));
        };
        if !self.is_holder(caller) {
            return Err(not_holder());
        }
        if h.leased() && body["lease"].as_str() != h.lease.as_deref() {
            return Err(refuse(409, "conflict", "That is not the current lease"));
        }
        Ok(h)
    }

    /// `POST /authority/renew`.
    pub(crate) fn renew_run(&mut self, body: &Value, caller: &Caller) -> Result<Value, Refusal> {
        Self::check_fields(body, &["lease"])?;
        let h = self.holder_with_lease(body, caller)?;
        if !h.leased() {
            return Err(refuse(409, "conflict", "local control has no lease"));
        }
        if let Some(cur) = self.auth.holder.as_mut() {
            cur.received = self.now;
            cur.until = self.now.saturating_add(h.lease_ms);
        }
        Ok(self.authority_view())
    }

    /// `POST /authority/handover`.
    pub(crate) fn handover_run(&mut self, body: &Value, caller: &Caller) -> Result<Value, Refusal> {
        Self::check_fields(body, &["lease", "to", "withinSec", "reason"])?;
        self.holder_with_lease(body, caller)?;
        let to = &body["to"];
        let (Some(kind), Some(principal)) = (to["kind"].as_str(), to["principal"].as_str()) else {
            return Err(refuse(400, "invalid-request", "to needs kind and principal"));
        };
        if !matches!(kind, "remote" | "fleet" | "autonomy") || principal.is_empty() || principal.len() > 256 {
            return Err(refuse(400, "invalid-request", "to.kind must be remote, fleet or autonomy, with a principal"));
        }
        if !self.authority_kinds().iter().any(|k| k == kind) {
            return Err(refuse(409, "conflict", &format!("This machine does not accept {kind} control")));
        }
        let within = match body.get("withinSec") {
            None => OFFER_DEFAULT_SEC,
            Some(v) => match v.as_u64().filter(|s| (1..=OFFER_MAX_SEC).contains(s)) {
                Some(s) => s,
                None => return Err(refuse(400, "invalid-request", "withinSec must be 1 to 300")),
            },
        };
        self.auth.offer =
            Some(Offer { kind: kind.to_string(), principal: principal.to_string(), until: self.now + within * 1000 });
        self.dirty = true;
        Ok(self.authority_view())
    }

    /// `POST /authority/release`.
    pub(crate) fn release_run(&mut self, body: &Value, caller: &Caller) -> Result<Value, Refusal> {
        Self::check_fields(body, &["lease", "reason"])?;
        self.holder_with_lease(body, caller)?;
        self.auth.holder = None;
        self.auth.offer = None;
        self.auth.epoch += 1;
        self.record("system.authority.released", "system", "info", None, "Control released");
        self.dirty = true;
        Ok(self.authority_view())
    }

    /// `POST /authority/reclaim`, from a person on the local interface.
    pub(crate) fn reclaim_run(&mut self, body: &Value, caller: &Caller) -> Result<Value, Refusal> {
        Self::check_fields(body, &["reason"])?;
        if !(caller.local && caller.kind == Kind::Human) {
            return Err(refuse(403, "capability-not-allowed", "Only a person at the machine can reclaim control"));
        }
        self.reclaim_now();
        Ok(self.authority_view())
    }

    fn reclaim_now(&mut self) {
        self.auth.epoch += 1;
        self.auth.holder = Some(Holder {
            kind: "local".to_string(),
            principal: None,
            caller: Kind::Human,
            lease: None,
            lease_ms: 0,
            received: self.now,
            until: self.now,
            since: self.now,
            epoch: self.auth.epoch,
        });
        self.auth.offer = None;
        self.record("system.authority.reclaimed", "system", "warning", None, "A person at the machine took control");
        self.resolve_control_lost();
        self.dirty = true;
    }

    /// The machine's reclaim button was pressed: a person at the machine
    /// takes control at once (13.2 rule 24.7).
    pub fn authority_reclaim_button(&mut self, now: u64) {
        self.now = now;
        if self.authority_on() {
            self.reclaim_now();
        }
    }
}
