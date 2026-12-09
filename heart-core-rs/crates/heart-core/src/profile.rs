//! Product profiles (Part 8): what HEART means for one kind of machine.
//!
//! A system claims profiles in `card.profiles`. For each *standard* profile
//! (a name without dots) that this Core knows, the Core:
//!
//! - refuses to start with a configuration that breaks it, and says which
//!   requirement and which value ([`profile_problems`]; Part 8, Section 3
//!   rule 3). It never clamps a setting to fit;
//! - fills in what the Card leaves out: the smaller of the profile's number
//!   and the standard's default for `card.limits` and
//!   `card.brain.maxLeaseSec`, and the profile's link-loss policy for each
//!   leased kind ([`Rules::apply_defaults`]; rule 4);
//! - treats every operation of the profile's `hazardous` list as
//!   `hazardous`, so it is armed, then fired, and never automatic;
//! - with `expiringCommands: physical`, refuses a physical request without
//!   `Heart-Valid-Until`, and a physical mission step without `validForSec`;
//! - asks for the profile's `stopCategory` when a stop request names none;
//! - with `missions.hazardousSteps: preapproved`, accepts pre-approved
//!   hazardous steps of a mission (API Standard 13.2 rule 26.9); otherwise
//!   refuses them. Where two claimed profiles differ, `live` wins;
//! - on a system of class KS-0, refuses a brain lease that names a local
//!   model while a claimed profile needs a Warden class above KS-0.
//!
//! Where several profiles give numbers, the stricter wins; where they give
//! defaults, the first in `card.profiles` wins (rule 6). A standard name this
//! Core does not know gives no rules: the standard's own limits apply, with
//! the 3600-second offline ceiling (rule 5). `heartd check` reports it.
//! A vendor's own profile (a reverse-DNS name, with dots) is not checked.
use crate::core_impl::Config;
use alloc::{format, string::String, string::ToString, vec::Vec};
use core::fmt;
use serde_json::{json, Value};

/// The `mobile-robot` profile file (Part 8, Section 4).
pub const MOBILE_ROBOT: &str = include_str!("../../../spec/1.0/profiles/mobile-robot.json");
/// The `space` profile file (Part 8, Section 5).
pub const SPACE: &str = include_str!("../../../spec/1.0/profiles/space.json");
/// Every profile file this Core knows.
pub const FILES: &[&str] = &[MOBILE_ROBOT, SPACE];

/// The standard's default longest control lease (`card.limits.maxLeaseSec`).
pub const STANDARD_MAX_LEASE_SEC: f64 = 60.0;
/// The standard's offline ceiling when no profile sets one (API Standard 7.4 rule 19.2).
pub const STANDARD_OFFLINE_CEILING_SEC: u64 = 3600;
/// No profile sets an offline ceiling above 24 hours (rule 19.2).
pub const HARD_OFFLINE_CEILING_SEC: u64 = 86_400;

/// One parsed profile: the parts a Core enforces.
#[derive(Clone, Debug, PartialEq)]
pub struct Profile {
    /// Its name in `card.profiles`.
    pub name: String,
    /// Its version, `major.minor`.
    pub version: String,
    /// Modules `card.modules` must list.
    pub required_modules: Vec<String>,
    /// The loosest `card.limits.maxLeaseSec`.
    pub max_lease_sec: f64,
    /// The loosest `card.limits.maxValidSec`.
    pub max_valid_sec: u64,
    /// The loosest `card.limits.armWindowSec`.
    pub arm_window_sec: u64,
    /// `expiringCommands: physical`: every physical request carries `Heart-Valid-Until`.
    pub expiring_physical: bool,
    /// Operation ids that are always hazardous.
    pub hazardous: Vec<String>,
    /// `missions.hazardousSteps: preapproved` (API Standard 13.2 rule 26.9).
    pub preapproved_steps: bool,
    /// The link-loss policy for each leased kind, when the Card names none.
    pub on_link_loss: Vec<(String, String)>,
    /// The stop category a stop request asks for when it names none.
    pub stop_category: u64,
    /// Ceilings on the Autonomy Level: `system` or an area name.
    pub max_autonomy: Vec<(String, u64)>,
    /// The lowest Warden class (0 to 3) for a system that runs a model on the device.
    pub min_warden_class: Option<u8>,
    /// The longest brain lease (`card.brain.maxLeaseSec`).
    pub brain_max_lease_sec: Option<u64>,
    /// Lower numbers for the per-system cap of cuts from others
    /// (`brain.deviceCap`: day, month, year; API Standard 7.4 rule 11.1).
    pub device_cap: [Option<u64>; 3],
    /// The offline ceiling for auto mode (`card.brain.offline.maxSec`).
    pub offline_max_sec: Option<u64>,
    /// A lapse of the lease longer than this erases the brain's store
    /// (`brain.lapseEraseSec`, 1 to 3,600; API Standard 7.4 rule 24).
    pub lapse_erase_sec: Option<u64>,
    /// The user-assigned region codes the profile defines (`brain.regionCodes`,
    /// each entry's `code`; HC 8.3(2)(k)).
    pub region_codes: Vec<String>,
}

/// The rank of a kill switch class: `KS-0` is 0, `KS-3` is 3.
pub fn class_rank(class: &str) -> Option<u8> {
    match class {
        "KS-0" => Some(0),
        "KS-1" => Some(1),
        "KS-2" => Some(2),
        "KS-3" => Some(3),
        _ => None,
    }
}

/// True for a standard profile name: no dots (Part 8, Section 3 rule 1).
pub fn is_standard_name(name: &str) -> bool {
    !name.contains('.')
}

fn strings(v: &Value) -> Vec<String> {
    v.as_array().into_iter().flatten().filter_map(Value::as_str).map(ToString::to_string).collect()
}

impl Profile {
    /// Reads a profile file's JSON (profile.schema.json).
    ///
    /// # Errors
    /// The member that is missing or of the wrong type.
    pub fn parse(v: &Value) -> Result<Profile, String> {
        let need = |p: &str| v.pointer(p).ok_or_else(|| format!("profile: {p} is missing"));
        let name = need("/name")?.as_str().ok_or("profile: name is a string")?.to_string();
        let int = |p: &str| -> Result<u64, String> {
            need(p)?.as_u64().ok_or_else(|| format!("profile {name}: {p} is a whole number"))
        };
        let pairs = |p: &str| -> Vec<(String, String)> {
            v.pointer(p).and_then(Value::as_object).map_or_else(Vec::new, |m| {
                m.iter().filter_map(|(k, x)| x.as_str().map(|s| (k.clone(), s.to_string()))).collect()
            })
        };
        let expiring = need("/expiringCommands")?.as_str().ok_or("profile: expiringCommands is a string")?;
        if !matches!(expiring, "control" | "physical") {
            return Err(format!("profile {name}: expiringCommands is control or physical"));
        }
        let steps = v.pointer("/missions/hazardousSteps").map_or(Some("live"), Value::as_str);
        if !matches!(steps, Some("live" | "preapproved")) {
            return Err(format!("profile {name}: missions.hazardousSteps is live or preapproved"));
        }
        let mut device_cap = [None; 3];
        for (i, k) in ["day", "month", "year"].iter().enumerate() {
            if let Some(x) = v.pointer(&format!("/brain/deviceCap/{k}")) {
                device_cap[i] =
                    Some(x.as_u64().ok_or_else(|| format!("profile {name}: brain.deviceCap.{k} is a whole number"))?);
            }
        }
        let min_class = match v.pointer("/brain/minWardenClass") {
            None => None,
            Some(c) => Some(
                c.as_str()
                    .and_then(class_rank)
                    .ok_or_else(|| format!("profile {name}: brain.minWardenClass is KS-0 to KS-3"))?,
            ),
        };
        Ok(Profile {
            version: need("/version")?.as_str().unwrap_or("").to_string(),
            required_modules: strings(need("/requiredModules")?),
            max_lease_sec: need("/limits/maxLeaseSec")?
                .as_f64()
                .filter(|x| *x > 0.0)
                .ok_or_else(|| format!("profile {name}: limits.maxLeaseSec is above 0"))?,
            max_valid_sec: int("/limits/maxValidSec")?,
            arm_window_sec: int("/limits/armWindowSec")?,
            expiring_physical: expiring == "physical",
            hazardous: strings(need("/hazardous")?),
            preapproved_steps: steps == Some("preapproved"),
            on_link_loss: pairs("/onLinkLoss"),
            stop_category: int("/stopCategory")?,
            max_autonomy: v
                .pointer("/maxAutonomy")
                .and_then(Value::as_object)
                .map_or_else(Vec::new, |m| m.iter().filter_map(|(k, x)| x.as_u64().map(|l| (k.clone(), l))).collect()),
            min_warden_class: min_class,
            brain_max_lease_sec: v.pointer("/brain/maxLeaseSec").and_then(Value::as_u64),
            offline_max_sec: v.pointer("/brain/offlineMaxSec").and_then(Value::as_u64),
            lapse_erase_sec: v.pointer("/brain/lapseEraseSec").and_then(Value::as_u64),
            region_codes: v
                .pointer("/brain/regionCodes")
                .and_then(Value::as_array)
                .into_iter()
                .flatten()
                .filter_map(|r| r["code"].as_str().map(ToString::to_string))
                .collect(),
            device_cap,
            name,
        })
    }
}

/// Every profile this Core knows, from its embedded files.
pub fn known() -> Vec<Profile> {
    FILES.iter().filter_map(|f| serde_json::from_str::<Value>(f).ok()).filter_map(|v| Profile::parse(&v).ok()).collect()
}

/// The names in `card.profiles`.
pub fn claimed_names(card: &Value) -> Vec<String> {
    strings(&card["profiles"])
}

/// The standard profile names in `card.profiles` that `known` does not hold.
pub fn unknown_names(card: &Value, known: &[Profile]) -> Vec<String> {
    claimed_names(card).into_iter().filter(|n| is_standard_name(n) && !known.iter().any(|p| p.name == *n)).collect()
}

/// The ceiling on auto mode for this Card (API Standard 7.4 rule 19.2), in
/// seconds: 3600 with no profile; otherwise the strictest of each claimed
/// name's ceiling, where a known profile gives its `brain.offlineMaxSec` and
/// any other name, or a profile that defines none, gives 3600. Never above
/// 24 hours.
pub fn offline_ceiling_sec(card: &Value, known: &[Profile]) -> u64 {
    claimed_names(card)
        .iter()
        .map(|n| {
            known.iter().find(|p| p.name == *n).and_then(|p| p.offline_max_sec).unwrap_or(STANDARD_OFFLINE_CEILING_SEC)
        })
        .min()
        .unwrap_or(STANDARD_OFFLINE_CEILING_SEC)
        .min(HARD_OFFLINE_CEILING_SEC)
}

/// One way a configuration breaks a profile it claims.
#[derive(Clone, Debug, PartialEq)]
pub struct Problem {
    /// The profile's name.
    pub profile: String,
    /// The requirement broken, as named in the profile file, such as
    /// `requiredModules` or `limits.maxLeaseSec`; `unknown` for a name this
    /// Core does not know.
    pub requirement: String,
    /// What is wrong, with the value.
    pub detail: String,
    /// The Core refuses to start. False only for an unknown name, which
    /// starts without profile rules.
    pub refuses_start: bool,
}

impl fmt::Display for Problem {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "profile {}: {}: {}", self.profile, self.requirement, self.detail)
    }
}

/// Every way `cfg` breaks the profiles it claims (Part 8, Section 3), and
/// each standard name this Core does not know. `Core::new` refuses a
/// configuration with any problem whose `refuses_start` is true; `heartd
/// check` prints them all.
pub fn profile_problems(cfg: &Config) -> Vec<Problem> {
    problems_with(&cfg.card, &known())
}

fn num(v: &Value) -> String {
    match v.as_f64() {
        Some(x) if x == libm::trunc(x) && x.abs() < 1e15 => format!("{}", x as i64),
        Some(x) => format!("{x}"),
        None => v.to_string(),
    }
}

/// True for a code in the user-assigned range of ISO 3166-1 alpha-2: `AA`,
/// `QM` to `QZ`, `XA` to `XZ` and `ZZ`.
pub fn is_user_assigned_region(code: &str) -> bool {
    let b = code.as_bytes();
    if b.len() != 2 || !b.iter().all(u8::is_ascii_uppercase) {
        return false;
    }
    matches!((b[0], b[1]), (b'A', b'A') | (b'Q', b'M'..=b'Z') | (b'X', _) | (b'Z', b'Z'))
}

/// HC 8.3(2)(k): a user-assigned `card.brain.region` must be one of the
/// `brain.regionCodes` of a profile the Card claims. `ZZ` is exempt: it is
/// what "no region" means (HEART Command Center 1.0, Section 2). With a
/// claimed profile this Core does not know, the code cannot be checked, so
/// the problem is reported without refusing to start.
fn region_problem(card: &Value, known: &[Profile]) -> Option<Problem> {
    let region = card.pointer("/brain/region").and_then(Value::as_str)?;
    if region == "ZZ" || !is_user_assigned_region(region) {
        return None;
    }
    let claimed = claimed_names(card);
    let defined = claimed
        .iter()
        .filter_map(|n| known.iter().find(|p| p.name == *n))
        .any(|p| p.region_codes.iter().any(|c| c == region));
    if defined {
        return None;
    }
    let unchecked = claimed.iter().any(|n| !known.iter().any(|p| p.name == *n));
    Some(Problem {
        profile: if claimed.is_empty() { "(none)".into() } else { claimed.join(", ") },
        requirement: "brain.regionCodes".into(),
        detail: format!(
            "card.brain.region is {region}, a user-assigned ISO 3166 code that no claimed profile defines in brain.regionCodes (HC 8.3(2)(k))"
        ),
        refuses_start: !unchecked,
    })
}

/// [`profile_problems`] for a Card against a given list of known profiles.
pub fn problems_with(card: &Value, known: &[Profile]) -> Vec<Problem> {
    let mut out = Vec::new();
    out.extend(region_problem(card, known));
    for name in unknown_names(card, known) {
        out.push(Problem {
            profile: name,
            requirement: "unknown".into(),
            detail: "this Core does not know this standard profile, so it checks none of its rules; the standard's own limits apply, with the 3600 s offline ceiling".into(),
            refuses_start: false,
        });
    }
    let modules = strings(&card["modules"]);
    let has = |m: &str| modules.iter().any(|x| x == m);
    for name in claimed_names(card) {
        let Some(p) = known.iter().find(|p| p.name == name) else { continue };
        let mut problem = |requirement: &str, detail: String| {
            out.push(Problem { profile: p.name.clone(), requirement: requirement.into(), detail, refuses_start: true });
        };
        for m in &p.required_modules {
            if !has(m) {
                problem("requiredModules", format!("card.modules does not list {m}, which the profile requires"));
            }
        }
        for (key, most) in [
            ("maxLeaseSec", p.max_lease_sec),
            ("maxValidSec", p.max_valid_sec as f64),
            ("armWindowSec", p.arm_window_sec as f64),
        ] {
            if let Some(v) = card.pointer(&format!("/limits/{key}")) {
                if v.as_f64().is_none_or(|x| x > most) {
                    problem(
                        &format!("limits.{key}"),
                        format!("card.limits.{key} is {}, above the profile's {}", num(v), num(&json!(most))),
                    );
                }
            }
        }
        let level = card.pointer("/autonomy/level").and_then(Value::as_u64);
        let higher: Vec<(u64, Vec<String>)> = card
            .pointer("/autonomy/higher")
            .and_then(Value::as_array)
            .into_iter()
            .flatten()
            .filter_map(|h| h["level"].as_u64().map(|l| (l, strings(&h["areas"]))))
            .collect();
        for (scope, ceiling) in &p.max_autonomy {
            if let Some(l) = level.filter(|l| l > ceiling) {
                problem(
                    "maxAutonomy",
                    format!("card.autonomy.level is A{l}, above the profile's ceiling A{ceiling} for {scope}"),
                );
            }
            for (l, areas) in &higher {
                if l > ceiling && (scope == "system" || areas.iter().any(|a| a == scope)) {
                    let at = if scope == "system" { areas.join(", ") } else { scope.clone() };
                    problem("maxAutonomy", format!("card.autonomy.higher promises A{l} for {at}, above the profile's ceiling A{ceiling} for {scope}"));
                }
            }
        }
        // A profile may lower the per-system cap, never raise it (API
        // Standard 7.4 rule 11.1; Part 8, Section 2): the standard's numbers apply.
        for ((k, (_, most)), x) in ["day", "month", "year"].iter().zip(crate::switch::CAP_WINDOWS).zip(p.device_cap) {
            if let Some(x) = x.filter(|x| *x == 0 || *x > most as u64) {
                problem(
                    &format!("brain.deviceCap.{k}"),
                    format!("the profile's brain.deviceCap.{k} is {x}, outside 1 to the standard's {most}"),
                );
            }
        }
        if let Some(x) = p.lapse_erase_sec.filter(|x| !(1..=3600).contains(x)) {
            problem(
                "brain.lapseEraseSec",
                format!("the profile's brain.lapseEraseSec is {x}, outside 1 to the standard's 3600"),
            );
        }
        if has("brain") {
            if let (Some(most), Some(v)) = (p.brain_max_lease_sec, card.pointer("/brain/maxLeaseSec")) {
                if v.as_u64().is_none_or(|x| x > most) {
                    problem(
                        "brain.maxLeaseSec",
                        format!("card.brain.maxLeaseSec is {}, above the profile's {most}", num(v)),
                    );
                }
            }
            if let (Some(most), Some(v)) = (p.offline_max_sec, card.pointer("/brain/offline/maxSec")) {
                if v.as_u64().is_none_or(|x| x > most) {
                    problem(
                        "brain.offlineMaxSec",
                        format!("card.brain.offline.maxSec is {}, above the profile's {most}", num(v)),
                    );
                }
            }
            if let Some(min) = p.min_warden_class {
                let class = card.pointer("/brain/class").and_then(Value::as_str).unwrap_or("KS-0");
                if class_rank(class).is_some_and(|c| c > 0 && c < min) {
                    problem(
                        "brain.minWardenClass",
                        format!("card.brain.class is {class}, below the profile's KS-{min} for a model on the device"),
                    );
                }
            }
        }
    }
    out
}

/// The rules of the known standard profiles a Card claims, combined.
#[derive(Clone, Debug, Default)]
pub struct Rules {
    /// The claimed profiles this Core knows, in Card order.
    pub profiles: Vec<Profile>,
}

impl Rules {
    /// The rules for a Card.
    pub fn from_card(card: &Value, known: &[Profile]) -> Rules {
        let profiles =
            claimed_names(card).iter().filter_map(|n| known.iter().find(|p| p.name == *n).cloned()).collect();
        Rules { profiles }
    }

    /// True if a claimed profile makes this operation hazardous.
    pub fn hazardous(&self, operation: &str) -> bool {
        self.profiles.iter().any(|p| p.hazardous.iter().any(|h| h == operation))
    }

    /// True if pre-approved hazardous steps of a mission are selected: every
    /// claimed profile this Core knows selects them (`live` wins, Part 8,
    /// Section 3 rule 6), and at least one is claimed.
    pub fn preapproved_steps(&self) -> bool {
        !self.profiles.is_empty() && self.profiles.iter().all(|p| p.preapproved_steps)
    }

    /// True if every physical request must carry `Heart-Valid-Until`.
    pub fn expiring_physical(&self) -> bool {
        self.profiles.iter().any(|p| p.expiring_physical)
    }

    /// The stop category a stop request asks for when it names none: the
    /// first profile's.
    pub fn stop_category(&self) -> Option<u64> {
        self.profiles.first().map(|p| p.stop_category)
    }

    /// The link-loss policy for a leased kind when the Card names none: the
    /// first profile that gives one.
    pub fn on_link_loss(&self, kind: &str) -> Option<&str> {
        self.profiles.iter().find_map(|p| p.on_link_loss.iter().find(|(k, _)| k == kind).map(|(_, v)| v.as_str()))
    }

    /// True if a claimed profile needs a Warden class above KS-0 for a model
    /// on the device: a KS-0 system then accepts no lease for a local model.
    pub fn local_model_needs_warden(&self) -> bool {
        self.profiles.iter().any(|p| p.min_warden_class.is_some_and(|c| c > 0))
    }

    /// The per-system cap of cuts from others (API Standard 7.4 rule 11.1;
    /// Part 8, Section 2): for each window, the smallest of the standard's
    /// number and every claimed profile's `brain.deviceCap`, never above the
    /// standard's and never below 1.
    pub fn device_cap(&self) -> [usize; 3] {
        let mut cap = crate::switch::CAP_WINDOWS.map(|(_, n)| n);
        for p in &self.profiles {
            for (c, x) in cap.iter_mut().zip(p.device_cap) {
                if let Some(x) = x.and_then(|x| usize::try_from(x).ok()).filter(|x| *x >= 1) {
                    *c = (*c).min(x);
                }
            }
        }
        cap
    }

    /// How long a lapse of the lease may last before the brain's store is
    /// erased, in ms (API Standard 7.4 rule 24): the standard's hour, or the
    /// lowest `brain.lapseEraseSec` of the claimed profiles (1 to 3,600; a
    /// profile only lowers it).
    pub fn lapse_erase_ms(&self) -> u64 {
        self.profiles
            .iter()
            .filter_map(|p| p.lapse_erase_sec)
            .filter(|s| (1..=3600).contains(s))
            .fold(crate::switch::LAPSE_ERASE_MS, |m, s| m.min(s * 1000))
    }

    /// The longest brain lease where the Card names none, in seconds: the
    /// smaller of the profiles' `brain.maxLeaseSec` and the standard's
    /// default (Part 8, Section 3 rule 4), whether or not the Card has a
    /// `brain` object.
    pub fn brain_lease_default_sec(&self) -> u64 {
        self.profiles.iter().filter_map(|p| p.brain_max_lease_sec).fold(crate::brain::DEFAULT_MAX_LEASE_SEC, u64::min)
    }

    fn min_f(&self, f: impl Fn(&Profile) -> Option<f64>) -> Option<f64> {
        self.profiles.iter().filter_map(f).fold(None, |a: Option<f64>, b| Some(a.map_or(b, |a| a.min(b))))
    }

    /// Writes the defaults the profiles give where the Card is silent (Part 8,
    /// Section 3 rule 4): the smaller of the profile's number and the
    /// standard's default for `limits.maxLeaseSec`, `maxValidSec`,
    /// `armWindowSec` and `brain.maxLeaseSec`, and the profile's
    /// `onLinkLoss` for each leased kind. The Card the Core serves then
    /// states the values in force. A value the Card gives stays.
    pub fn apply_defaults(&self, card: &mut Value) {
        if self.profiles.is_empty() {
            return;
        }
        let as_json = |x: f64| if x == libm::trunc(x) && x >= 0.0 { json!(x as u64) } else { json!(x) };
        let limits = [
            ("maxLeaseSec", self.min_f(|p| Some(p.max_lease_sec)), STANDARD_MAX_LEASE_SEC),
            ("maxValidSec", self.min_f(|p| Some(p.max_valid_sec as f64)), crate::timing::DEFAULT_MAX_VALID_SEC as f64),
            ("armWindowSec", self.min_f(|p| Some(p.arm_window_sec as f64)), crate::hazard::DEFAULT_ARM_SEC as f64),
        ];
        for (key, profile, standard) in limits {
            if card.pointer(&format!("/limits/{key}")).is_none() {
                if !card["limits"].is_object() {
                    card["limits"] = json!({});
                }
                card["limits"][key] = as_json(profile.map_or(standard, |p| p.min(standard)));
            }
        }
        if card["brain"].is_object() && card.pointer("/brain/maxLeaseSec").is_none() {
            if let Some(p) = self.min_f(|p| p.brain_max_lease_sec.map(|x| x as f64)) {
                card["brain"]["maxLeaseSec"] = as_json(p.min(crate::brain::DEFAULT_MAX_LEASE_SEC as f64));
            }
        }
        if card["modules"].as_array().is_some_and(|m| m.iter().any(|x| x == "authority")) {
            for kind in ["remote", "fleet", "autonomy"] {
                let Some(policy) = self.on_link_loss(kind) else { continue };
                if card.pointer(&format!("/authority/onLinkLoss/{kind}")).is_none() {
                    if !card["authority"].is_object() {
                        card["authority"] = json!({});
                    }
                    if !card["authority"]["onLinkLoss"].is_object() {
                        card["authority"]["onLinkLoss"] = json!({});
                    }
                    card["authority"]["onLinkLoss"][kind] = json!(policy);
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn robot_card() -> Value {
        json!({"system": {"id": "org.example.robot"}, "profiles": ["mobile-robot"],
            "modules": ["control", "authority", "safety", "motion", "zones", "permits"]})
    }

    #[test]
    fn both_files_parse() {
        let k = known();
        assert_eq!(k.len(), FILES.len());
        let robot = &k[0];
        assert_eq!(robot.name, "mobile-robot");
        assert_eq!((robot.max_lease_sec, robot.max_valid_sec, robot.arm_window_sec), (1.0, 2, 30));
        assert_eq!(
            (robot.min_warden_class, robot.brain_max_lease_sec, robot.offline_max_sec),
            (Some(3), Some(60), Some(300))
        );
        assert!(robot.hazardous.iter().any(|h| h == "postLocalizationReset"));
        let space = &k[1];
        assert!(space.expiring_physical && !robot.expiring_physical);
        assert_eq!((space.stop_category, space.offline_max_sec), (2, Some(86_400)));
    }

    /// The mobile-robot profile with `brain.deviceCap` set to `cap`.
    fn capped(cap: Value) -> Profile {
        let mut v: Value = serde_json::from_str(MOBILE_ROBOT).unwrap();
        v["name"] = json!("capped");
        v["brain"]["deviceCap"] = cap;
        Profile::parse(&v).unwrap()
    }

    /// A profile lowers the per-system cap of cuts from others, never raises
    /// it; the stricter number wins across profiles.
    /// Rules: API-7.4.11.1 (and Part 8, Section 2 `deviceCap`, Section 3 rule 3.7)
    #[test]
    fn a_profile_lowers_the_device_cap_never_raises_it() {
        let low = capped(json!({"day": 2, "year": 20}));
        assert_eq!(low.device_cap, [Some(2), None, Some(20)]);
        assert_eq!(Rules { profiles: vec![low.clone()] }.device_cap(), [2, 10, 20]);
        let other = capped(json!({"month": 6, "day": 3}));
        assert_eq!(
            Rules { profiles: vec![low.clone(), other] }.device_cap(),
            [2, 6, 20],
            "the stricter number of each window"
        );
        assert_eq!(Rules::default().device_cap(), [4, 10, 40], "no profile: the standard's");
        // Higher numbers, or 0: reported, and the start refused; never applied.
        let high = capped(json!({"day": 5, "month": 0, "year": 40}));
        assert_eq!(Rules { profiles: vec![high.clone()] }.device_cap(), [4, 10, 40]);
        let mut card = robot_card();
        card["profiles"] = json!(["capped"]);
        let p = problems_with(&card, &[high]);
        let reqs: Vec<&str> = p.iter().filter(|x| x.refuses_start).map(|x| x.requirement.as_str()).collect();
        assert_eq!(reqs, vec!["brain.deviceCap.day", "brain.deviceCap.month"], "{p:?}");
        assert!(problems_with(&card, &[low]).is_empty());
        let mut bad: Value = serde_json::from_str(MOBILE_ROBOT).unwrap();
        bad["brain"]["deviceCap"] = json!({"day": "two"});
        assert!(Profile::parse(&bad).is_err());
    }

    /// The Core and its Warden judge with the profile's lower numbers.
    /// Rules: API-7.4.11.1 (and Part 8, Section 2 `deviceCap`, Section 3 rule 3.7)
    #[test]
    fn the_core_pins_the_profiles_device_cap() {
        let mut cfg = Config::example();
        cfg.card["modules"] = json!(["control", "properties", "custom", "core", "brain"]);
        cfg.card["brain"] = json!({"commandCenter": {"url": "https://cc.example.com", "keys": {}}});
        let mut core = crate::Core::new(cfg, [3; 32], 1_794_000_000_000).unwrap();
        assert_eq!(core.brain_pins().device_cap, None, "the standard's numbers");
        core.profiles = Rules { profiles: vec![capped(json!({"day": 1}))] };
        assert_eq!(core.brain_pins().device_cap, Some([1, 10, 40]));
    }

    #[test]
    fn a_good_card_has_no_problems() {
        assert!(problems_with(&robot_card(), &known()).is_empty());
    }

    #[test]
    fn unknown_names_do_not_refuse_start() {
        let mut card = robot_card();
        card["profiles"] = json!(["greenhouse", "com.acme.forklift"]);
        let p = problems_with(&card, &known());
        assert_eq!(p.len(), 1, "a vendor name is not checked: {p:?}");
        assert_eq!(
            (p[0].profile.as_str(), p[0].requirement.as_str(), p[0].refuses_start),
            ("greenhouse", "unknown", false)
        );
    }

    #[test]
    fn offline_ceiling_follows_the_profiles() {
        let k = known();
        let ceiling = |names: Value| offline_ceiling_sec(&json!({"profiles": names}), &k);
        assert_eq!(offline_ceiling_sec(&json!({}), &k), 3600);
        assert_eq!(ceiling(json!([])), 3600);
        assert_eq!(ceiling(json!(["greenhouse"])), 3600, "an unknown name gives the standard's ceiling");
        assert_eq!(ceiling(json!(["mobile-robot"])), 300);
        assert_eq!(ceiling(json!(["space"])), 86_400);
        assert_eq!(ceiling(json!(["space", "mobile-robot"])), 300, "the stricter wins");
        assert_eq!(ceiling(json!(["space", "com.acme.rover"])), 3600, "a name with no ceiling gives 3600");
    }

    #[test]
    fn max_autonomy_is_a_ceiling() {
        let mut k = known();
        k[0].max_autonomy = alloc::vec![("system".into(), 3), ("actuators".into(), 2)];
        let mut card = robot_card();
        card["autonomy"] = json!({"level": 2, "higher": [{"level": 3, "areas": ["power"]}]});
        assert!(problems_with(&card, &k).is_empty());
        card["autonomy"]["higher"] = json!([{"level": 4, "areas": ["power"]}, {"level": 3, "areas": ["actuators"]}]);
        let p = problems_with(&card, &k);
        assert_eq!(p.len(), 2, "{p:?}");
        assert!(p.iter().all(|x| x.requirement == "maxAutonomy" && x.refuses_start));
        assert!(p[0].detail.contains("A4") && p[1].detail.contains("actuators"));
        card["autonomy"] = json!({"level": 3});
        let p = problems_with(&card, &k);
        assert_eq!(p.len(), 1, "the headline level applies in every area: {p:?}");
    }

    #[test]
    fn defaults_take_the_stricter_number_and_the_first_policy() {
        let k = known();
        let mut card = robot_card();
        card["profiles"] = json!(["space", "mobile-robot"]);
        card["modules"] = json!(["authority", "brain"]);
        card["brain"] = json!({});
        let rules = Rules::from_card(&card, &k);
        rules.apply_defaults(&mut card);
        assert_eq!(card["limits"], json!({"maxLeaseSec": 1, "maxValidSec": 2, "armWindowSec": 30}));
        assert_eq!(card["brain"]["maxLeaseSec"], 60);
        assert_eq!(
            card["authority"]["onLinkLoss"]["autonomy"], "continue-mission",
            "the first listed profile's default"
        );
        assert_eq!(rules.stop_category(), Some(2));
        assert!(
            rules.expiring_physical()
                && rules.hazardous("postRedundancyUnitOp")
                && rules.hazardous("postLocalizationReset")
        );
        // A value the Card gives stays.
        let mut card = json!({"profiles": ["space"], "limits": {"maxValidSec": 600}, "modules": []});
        Rules::from_card(&card, &k).apply_defaults(&mut card);
        assert_eq!(card["limits"], json!({"maxLeaseSec": 60, "maxValidSec": 600, "armWindowSec": 30}));
    }
}
