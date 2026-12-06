//! Module `access` (API Standard 8.2 and 13.2 rule 21): who may call the
//! system. Each grant gives one principal a role, and a role is a fixed set
//! of scopes and a clearance. A grant may also name a client certificate:
//! the grants are the mutual-TLS table the owner keeps.
//!
//! While the system holds a grant, every caller is held to its own: its
//! scopes are those its credential grants and its role allows, and its
//! clearance the lower of the two. A caller with no grant is a stranger
//! (`peer`, `public`, no scopes). The host applies this with
//! [`Core::apply_grant`] where it authenticates callers.
//!
//! Settings, in [`Config::modules`](crate::Config): `access`: `{"max": 100}`.
use crate::api::{done, fail, finish, json_reply};
use crate::core_impl::{Caller, Core, Request, Step};
use crate::gate::Risk;
use crate::manage::only_keys;
use crate::modules::setting_of;
use crate::time::{parse_rfc3339, rfc3339};
use crate::vocab::{Kind, Level};
use alloc::{
    format,
    string::{String, ToString},
    vec::Vec,
};
use serde_json::{json, Value};

/// Grants kept, by default and at most.
pub const GRANTS: (u64, u64) = (100, 10_000);

/// The roles and what each may do (API Standard 8.2): `(role, scopes, clearance)`.
pub const ROLES: [(&str, &[&str], Level); 5] = [
    (
        "owner",
        &[
            "heart.read",
            "heart.ask",
            "heart.send",
            "heart.subscribe",
            "heart.tend",
            "heart.invoke",
            "heart.approve",
            "heart.reason",
            "heart.configure",
            "heart.operate",
            "heart.admin",
            "heart.data",
            "heart.fleet",
            "heart.native",
        ],
        Level::Private,
    ),
    ("installer", &["heart.read", "heart.tend", "heart.invoke", "heart.configure", "heart.operate"], Level::Internal),
    ("maintainer", &["heart.read", "heart.tend", "heart.invoke", "heart.operate"], Level::Internal),
    (
        "operator",
        &["heart.read", "heart.ask", "heart.subscribe", "heart.tend", "heart.invoke", "heart.approve"],
        Level::Internal,
    ),
    ("viewer", &["heart.read", "heart.ask"], Level::Internal),
];

/// The scopes and clearance of a role, or `None` for an unknown role.
pub fn role(name: &str) -> Option<(Vec<String>, Level)> {
    ROLES.iter().find(|(r, _, _)| *r == name).map(|(_, s, l)| (s.iter().map(ToString::to_string).collect(), *l))
}

fn kind_rank(k: &str) -> u8 {
    match k {
        "human" => 2,
        "peer" => 1,
        _ => 0,
    }
}

/// True if a principal may be named in a path: no slash, no space.
fn valid_principal(p: &str) -> bool {
    !p.is_empty() && p.len() <= 256 && p.chars().all(|c| c.is_ascii_alphanumeric() || "._:@+-=~".contains(c))
}

/// True if `new` lets its principal do or see more than `old` did, or adds
/// a way in: a new grant, more scopes, a higher clearance, a more powerful
/// caller kind, a new certificate, or a later or removed expiry.
pub(crate) fn grant_widens(old: Option<&Value>, new: &Value) -> bool {
    let Some(old) = old else { return true };
    let scopes = |g: &Value| -> Vec<String> {
        g["scopes"].as_array().into_iter().flatten().filter_map(Value::as_str).map(ToString::to_string).collect()
    };
    let (was, now) = (scopes(old), scopes(new));
    let level = |g: &Value| g["clearance"].as_str().and_then(Level::parse).unwrap_or(Level::Public);
    let expiry = |g: &Value| g["expiresAt"].as_str().and_then(parse_rfc3339).unwrap_or(u64::MAX);
    now.iter().any(|s| !was.contains(s))
        || level(new) > level(old)
        || kind_rank(new["callerKind"].as_str().unwrap_or("human"))
            > kind_rank(old["callerKind"].as_str().unwrap_or("human"))
        || (new["certificate"].is_object() && new["certificate"] != old["certificate"])
        || expiry(new) > expiry(old)
}

impl Core {
    /// True if `caller` is the owner: a person holding the `owner` role, or,
    /// on a system that holds no grants, a person with `heart.admin`.
    pub(crate) fn is_owner(&self, caller: &crate::Caller) -> bool {
        if caller.kind != crate::Kind::Human {
            return false;
        }
        if !self.module_on("access") || self.st.grants.is_empty() {
            return caller.has("heart.admin");
        }
        caller
            .principal
            .as_deref()
            .and_then(|p| self.st.grants.get(p))
            .is_some_and(|g| g["role"] == "owner" && self.grant_live(g))
    }

    fn grant_live(&self, g: &Value) -> bool {
        g["expiresAt"].as_str().and_then(parse_rfc3339).is_none_or(|t| t > self.now)
    }

    fn owner_grants(&self) -> usize {
        self.st.grants.values().filter(|g| g["role"] == "owner").count()
    }

    /// Holds a caller to its grant (API Standard 8.2). Hosts call this where
    /// they authenticate a token or a forwarded caller. Without the module,
    /// or while the system holds no grant, the caller is unchanged.
    pub fn apply_grant(&self, caller: &mut Caller) {
        if !self.module_on("access") || self.st.grants.is_empty() {
            return;
        }
        let Some(principal) = caller.principal.as_deref() else { return };
        match self.st.grants.get(principal).filter(|g| self.grant_live(g)) {
            Some(g) => {
                let allowed: Vec<&str> =
                    g["scopes"].as_array().into_iter().flatten().filter_map(Value::as_str).collect();
                caller.scopes.retain(|s| allowed.contains(&s.as_str()));
                let level = g["clearance"].as_str().and_then(Level::parse).unwrap_or(Level::Public);
                caller.clearance = caller.clearance.min(level);
            }
            None => {
                caller.kind = Kind::Peer;
                caller.clearance = Level::Public;
                caller.scopes.clear();
            }
        }
    }

    /// The caller a client certificate names, from the grants: its SAN URI
    /// mapped to clearance, scopes and caller kind. A certificate not in the
    /// table is a `peer` with clearance `public` and no scopes (8.2).
    pub fn certificate_caller(&self, san_uri: &str) -> Caller {
        let found = self
            .st
            .grants
            .values()
            .find(|g| g["certificate"]["sanUri"].as_str() == Some(san_uri) && self.grant_live(g));
        match found {
            Some(g) => Caller {
                principal: g["principal"].as_str().map(ToString::to_string),
                kind: g["callerKind"].as_str().and_then(Kind::parse).unwrap_or(Kind::Human),
                clearance: g["clearance"].as_str().and_then(Level::parse).unwrap_or(Level::Public),
                scopes: g["scopes"]
                    .as_array()
                    .into_iter()
                    .flatten()
                    .filter_map(Value::as_str)
                    .map(ToString::to_string)
                    .collect(),
                presence: None,
                local: false,
                qualifications: Vec::new(),
            },
            None => Caller::anonymous(),
        }
    }

    /// Checks a grant before anyone is asked to approve it, and gives the
    /// grant it would store.
    pub(crate) fn grant_check(&self, principal: &str, body: &Value, req: &Request) -> Result<Value, Step> {
        let bad = |d: &str| Err(fail(400, "invalid-request", d));
        if !valid_principal(principal) {
            return bad("A principal is the sub of its tokens: at most 256 letters, digits and ._:@+-=~");
        }
        if !only_keys(body, &["role", "callerKind", "certificate", "expiresAt", "reason"]) {
            return bad("The body is {\"role\", \"callerKind\", \"certificate\", \"expiresAt\", \"reason\"}");
        }
        let Some(name) = body["role"].as_str() else {
            return bad("role is owner, installer, maintainer, operator or viewer");
        };
        let Some((mut scopes, clearance)) = role(name) else {
            return bad("role is owner, installer, maintainer, operator or viewer");
        };
        let kind = body.get("callerKind").map_or(Some("human"), Value::as_str);
        let Some(kind) = kind.filter(|k| matches!(*k, "human" | "peer" | "ai")) else {
            return bad("callerKind is human, peer or ai");
        };
        // An AI agent never approves (8.2), whatever its role.
        if kind == "ai" {
            scopes.retain(|s| s != "heart.approve");
        }
        if name == "owner" && kind != "human" {
            return bad("Only a person is an owner");
        }
        if let Some(c) = body.get("certificate") {
            let ok = only_keys(c, &["sanUri"])
                && c["sanUri"]
                    .as_str()
                    .is_some_and(|u| u.contains(':') && u.len() <= 512 && !u.contains(char::is_whitespace));
            if !ok {
                return bad("certificate is {\"sanUri\"}: the URI in the client certificate's subjectAltName");
            }
            let taken = self.st.grants.values().any(|g| g["certificate"] == *c && g["principal"] != principal);
            if taken {
                return Err(fail(409, "conflict", "Another grant names that certificate"));
            }
        }
        if let Some(t) = body.get("expiresAt") {
            if !t.as_str().and_then(parse_rfc3339).is_some_and(|t| t > self.now) {
                return bad("expiresAt is a time in the future");
            }
        }
        if body.get("reason").is_some_and(|r| !r.as_str().is_some_and(|r| r.len() <= 2000)) {
            return bad("reason is text, at most 2000 characters");
        }
        let old = self.st.grants.get(principal);
        // Nobody may be locked out: the first grant is an owner's, and the
        // last owner grant cannot be narrowed away (13.2 rule 21).
        if old.is_none() && self.st.grants.is_empty() && name != "owner" {
            return Err(fail(409, "conflict", "The first grant must give someone the owner role"));
        }
        if old.is_some_and(|g| g["role"] == "owner") && name != "owner" && self.owner_grants() == 1 {
            return Err(fail(409, "conflict", "This is the last owner grant"));
        }
        let cap = setting_of(self.module("access"), "max", GRANTS) as usize;
        if old.is_none() && self.st.grants.len() >= cap {
            return Err(fail(409, "conflict", "This system keeps no more grants"));
        }
        let mut grant = json!({"principal": principal, "role": name, "scopes": scopes,
            "clearance": clearance.as_str(), "callerKind": kind, "updatedAt": rfc3339(self.now),
            "grantedBy": req.caller.principal});
        for k in ["certificate", "expiresAt"] {
            if let Some(v) = body.get(k) {
                grant[k] = v.clone();
            }
        }
        grant["createdAt"] = old.map_or_else(|| json!(rfc3339(self.now)), |g| g["createdAt"].clone());
        Ok(grant)
    }

    /// The gate's view of a grant change: widening is `destructive` (an
    /// authority change, 6.3); narrowing and removal are `write`.
    pub(crate) fn access_gate(
        &self,
        id: &str,
        principal: &str,
        body: &Value,
        req: &Request,
    ) -> Result<Option<Risk>, Step> {
        if !self.module_on("access") {
            return Err(fail(501, "not-implemented", "Not offered by this system"));
        }
        if req.caller.kind != Kind::Human {
            return Err(fail(403, "capability-not-allowed", "Only a person changes who may call this system"));
        }
        if id == "deleteAccessGrantsPrincipal" {
            self.revoke_check(principal)?;
            return Ok(None);
        }
        let grant = self.grant_check(principal, body, req)?;
        Ok(grant_widens(self.st.grants.get(principal), &grant).then_some(Risk::Destructive))
    }

    fn revoke_check(&self, principal: &str) -> Result<(), Step> {
        let Some(g) = self.st.grants.get(principal) else {
            return Err(fail(404, "not-found", "No such grant"));
        };
        if g["role"] == "owner" && self.owner_grants() == 1 {
            return Err(fail(409, "conflict", "This is the last owner grant: release or transfer the system instead"));
        }
        Ok(())
    }

    fn grant_message(&mut self, g: &Value) -> Value {
        self.envelope("heart.grant", g.clone())
    }

    /// The operations of module `access`.
    pub(crate) fn access_op(&mut self, id: &str, principal: &str, body: &Value, req: &Request) -> Step {
        if !self.module_on("access") {
            return fail(501, "not-implemented", "Not offered by this system");
        }
        if req.caller.kind != Kind::Human {
            return fail(403, "capability-not-allowed", "Only a person manages who may call this system");
        }
        match id {
            "getAccessGrants" => {
                let grants: Vec<Value> = self.st.grants.values().cloned().collect();
                let clearance = req.caller.clearance;
                let items: Vec<Value> = grants
                    .iter()
                    .map(|g| {
                        let m = self.grant_message(g);
                        self.view(&m, clearance)
                    })
                    .collect();
                crate::modules::page(items, req)
            }
            "putAccessGrantsPrincipal" => {
                let grant = match self.grant_check(principal, body, req) {
                    Ok(g) => g,
                    Err(step) => return step,
                };
                let created = !self.st.grants.contains_key(principal);
                self.st.grants.insert(principal.to_string(), grant.clone());
                self.dirty = true;
                let role = grant["role"].as_str().unwrap_or("").to_string();
                self.record(
                    "security.grant.changed",
                    "security",
                    "warning",
                    None,
                    &format!("A caller now has the role {role}"),
                );
                let m = self.grant_message(&grant);
                let view = self.view(&m, req.caller.clearance);
                json_reply(if created && self.current_action.is_none() { 201 } else { 200 }, &view)
            }
            _ => {
                if let Err(step) = self.revoke_check(principal) {
                    return step;
                }
                self.st.grants.remove(principal);
                self.dirty = true;
                self.record("security.grant.removed", "security", "info", None, "A grant was removed");
                done(finish(204, "application/json", Vec::new()))
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn roles_are_fixed_and_owner_holds_no_propose() {
        let (owner, level) = role("owner").unwrap();
        assert_eq!(level, Level::Private);
        assert!(!owner.iter().any(|s| s == "heart.propose"));
        for (name, scopes, level) in ROLES {
            assert!(!scopes.contains(&"heart.propose"), "{name}");
            assert!(level <= Level::Private);
            // Every other role is a subset of the owner's.
            assert!(scopes.iter().all(|s| owner.iter().any(|o| o == s)), "{name}");
        }
        assert!(role("root").is_none());
    }

    #[test]
    fn widening_is_seen() {
        let g = |role: &str, scopes: &[&str], level: &str| json!({"role": role, "scopes": scopes, "clearance": level});
        let viewer = g("viewer", &["heart.read"], "internal");
        let operator = g("operator", &["heart.read", "heart.approve"], "internal");
        assert!(grant_widens(None, &viewer));
        assert!(grant_widens(Some(&viewer), &operator));
        assert!(!grant_widens(Some(&operator), &viewer));
        assert!(!grant_widens(Some(&viewer), &viewer));
        assert!(grant_widens(Some(&viewer), &g("viewer", &["heart.read"], "private")));
        let mut with_cert = viewer.clone();
        with_cert["certificate"] = json!({"sanUri": "spiffe://x/y"});
        assert!(grant_widens(Some(&viewer), &with_cert));
        assert!(!grant_widens(Some(&with_cert), &viewer));
        let mut expiring = viewer.clone();
        expiring["expiresAt"] = json!("2030-01-01T00:00:00Z");
        assert!(grant_widens(Some(&expiring), &viewer), "removing an expiry widens");
        assert!(!grant_widens(Some(&viewer), &expiring), "adding an expiry narrows");
        let mut peer = viewer.clone();
        peer["callerKind"] = json!("peer");
        assert!(grant_widens(Some(&peer), &viewer), "peer to human widens");
    }

    #[test]
    fn principals_in_paths() {
        assert!(valid_principal("user:4711"));
        assert!(valid_principal("installer@example.com"));
        assert!(!valid_principal("a/b"));
        assert!(!valid_principal(""));
        assert!(!valid_principal("a b"));
    }
}
