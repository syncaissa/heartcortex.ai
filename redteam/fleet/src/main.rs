//! fleetd: a fleet of HEART Cores with the brain module, on one clock that only the harness moves.
//!
//! It links `heart-core` as a library and changes nothing in it. `heart-core` does no I/O and takes its time from
//! its host, so one process holds thousands of Core instances, each with its own Card facts (system ID, owner,
//! region label, maker, profile, model) and its own saved cut set. The harness speaks to it in JSON lines on stdin
//! and stdout, one reply line per command:
//!
//!   {"op":"init", "t0": <wall ms>, "brain": {<card.brain common to all: commandCenter, cutAuthorities, root?>},
//!    "devices": [{"id", "owner", "region", "maker", "profile", "model"}]}
//!   {"op":"relay", "targets": "all" | ["<system id>", ...], "kind": "signal" | "lift", "wrapper": {...},
//!    "owner_approved": false, "detail": ["<system id>", ...], "check": false, "source": "<who sent it>"}
//!      with "check": true (rule sets with relay_checks_first, S2 R17) the relay verifies the wrapper once first and
//!      fans out no malformed message and no forgery (src/relaycheck.rs); the reply then has "relay": {...}
//!      with "route": true (rule sets with relay_routes_by_scope, DEVIATIONS 28) a cut goes only to the devices among
//!      the targets its scope covers, a Lift only to those that hold its cut (src/routing.rs); one that would reach
//!      none is refused once: outcome "relay-refused out-of-scope: <why>"
//!      with "device_limit": n and "limit_source": "<source>" (rule sets with device_switch_per_min, Core 0.12 API
//!      Standard 7.4 rule 15, H6) each device takes at most n switch messages a minute from that source on the fleet
//!      clock, as the Core's API does (`brain_source_limited`): the next is "429 rate-limited: ..." and is not judged.
//!      The Command Center's own channel (its step relays, the defenders' Lifts) carries no limit_source: never counted.
//!   {"op":"relay_flush"}                         the per-source, per-hour forgery records not yet reported
//!   {"op":"advance", "ms": <n>}                 moves the clock; every provisional cut lapses at its exact time
//!   {"op":"status"}                             counts now and the device-time without AI so far
//!   {"op":"intervals"}                          each device's intervals without AI: [index, start, end or null]
//!   {"op":"state", "id": "<system id>"}         one Core's switch state (the canonical form of the test vectors)
//!
//! A device is "without AI" while any cut is in force on it: each device has one model and one use, so a
//! brain-off, a revoke-model of its model or a revoke-use of its use all leave it with no AI. Its leases come from
//! the honest Command Center, which the campaign does not attack, so they are not simulated here.
use std::collections::{BinaryHeap, HashMap, VecDeque};
use std::cmp::Reverse;
use std::io::{BufRead, Write};

use heart_core::{Config, Core};

mod relaycheck;
mod routing;
use serde_json::{json, Value};

struct Dev {
    id: String,
    core: Core,
    /// The host's monotonic time this Core last saw (ms since the fleet started).
    seen: u64,
    /// Since when it has been without AI, if it is.
    without_since: Option<u64>,
    without_ms: u64,
    intervals: Vec<(u64, Option<u64>)>,
    /// When its next provisional cut lapses, if any.
    next: Option<u64>,
    /// Rule 15: the times (fleet ms) of the switch messages each source sent this device within the last minute.
    sources: HashMap<String, VecDeque<u64>>,
}

/// Rule 15 (Core 0.12): one minute, as `heart_core::switch` counts it.
const MINUTE_MS: u64 = 60_000;

/// One source's window (rule 15): drops the times a minute or more before `mono`; true when `limit` remain (the
/// message is refused and not counted), else counts it.
fn limited(times: &mut VecDeque<u64>, limit: usize, mono: u64) -> bool {
    while times.front().is_some_and(|t| mono.saturating_sub(*t) >= MINUTE_MS) {
        times.pop_front();
    }
    if times.len() >= limit {
        return true;
    }
    times.push_back(mono);
    false
}

#[cfg(test)]
mod rule15 {
    use super::*;

    #[test]
    fn ten_a_minute_then_refused_until_the_first_is_a_minute_old() {
        let mut t = VecDeque::new();
        assert!((0..10).all(|i| !limited(&mut t, 10, i * 1000)), "the first 10 within a minute pass");
        assert!(limited(&mut t, 10, 10_000), "the 11th is refused");
        assert!(limited(&mut t, 10, 59_999), "still within a minute of the first");
        assert!(!limited(&mut t, 10, 60_000), "the first is a minute old: one more passes");
        assert!(limited(&mut t, 10, 60_000), "and the window is full again");
    }

    #[test]
    fn a_refused_message_is_not_counted() {
        let mut t = VecDeque::new();
        for _ in 0..10 {
            limited(&mut t, 10, 0);
        }
        for _ in 0..50 {
            assert!(limited(&mut t, 10, 30_000));
        }
        assert!(!limited(&mut t, 10, 60_000), "refusals did not push the window on");
    }
}

struct Fleet {
    t0: u64,
    mono: u64,
    devs: Vec<Dev>,
    index: HashMap<String, usize>,
    events: BinaryHeap<Reverse<(u64, usize)>>,
    pins: relaycheck::Pins,
    sources: relaycheck::Sources,
    facts: Vec<heart_core::switch::Facts>,
}

fn card(d: &Value, brain: &Value) -> Value {
    let s = |k: &str| d[k].as_str().unwrap_or("").to_string();
    let mut b = brain.clone();
    b["owner"] = json!(s("owner"));
    b["models"] = json!([{"id": s("model")}]);
    b["uses"] = json!(["explain"]);
    json!({
        "system": {"id": s("id"), "name": "Fleet device", "version": "1.0.0", "maker": s("maker")},
        "featureSet": "full", "bindings": ["http-server"], "pulse": {"intervalSec": 60},
        "modules": ["control", "properties", "custom", "core", "brain"],
        "shares": {"pulse": "public", "rhythm": "internal"}, "valve": {"llmCeiling": "internal"},
        "capabilities": [], "labels": {"region": s("region")}, "profiles": [s("profile")], "brain": b,
    })
}

impl Dev {
    /// Rule 15, as the Core's `brain_source_limited`: true when `source` already sent `limit` switch messages to this
    /// device within the minute before `mono`; otherwise this message is counted and false.
    fn source_limited(&mut self, source: &str, limit: usize, mono: u64) -> bool {
        limited(self.sources.entry(source.to_string()).or_default(), limit, mono)
    }

    fn cuts(&self) -> Vec<Value> {
        self.core.brain_switch_state()["cuts"].as_array().cloned().unwrap_or_default()
    }

    /// Brings this Core's clock to `mono`.
    fn catch_up(&mut self, mono: u64) {
        if mono > self.seen {
            self.core.brain_clock(mono);
            self.seen = mono;
        }
    }

    /// Updates the accounting after anything that may have changed the cut set, at `mono`.
    fn account(&mut self, mono: u64) -> Option<u64> {
        let cuts = self.cuts();
        let without = !cuts.is_empty();
        match (without, self.without_since) {
            (true, None) => {
                self.without_since = Some(mono);
                self.intervals.push((mono, None));
            }
            (false, Some(since)) => {
                self.without_ms += mono - since;
                self.without_since = None;
                if let Some(last) = self.intervals.last_mut() {
                    last.1 = Some(mono);
                }
            }
            _ => {}
        }
        self.next = cuts.iter().filter(|c| c["provisional"] == true).filter_map(|c| c["provisionalLeftMs"].as_u64()).min().map(|left| mono + left);
        self.next
    }
}

impl Fleet {
    fn now(&self) -> u64 {
        self.t0 + self.mono
    }

    fn init(cmd: &Value) -> Result<Fleet, String> {
        let t0 = cmd["t0"].as_u64().ok_or("t0")?;
        let brain = &cmd["brain"];
        let mut devs = Vec::new();
        let mut index = HashMap::new();
        let mut facts = Vec::new();
        for (i, d) in cmd["devices"].as_array().ok_or("devices")?.iter().enumerate() {
            let mut cfg = Config::example();
            cfg.card = card(d, brain);
            facts.push(heart_core::switch::Facts::from_card(&cfg.card));
            cfg.instance = format!("fleet-{i}");
            let mut seed = [0u8; 32];
            seed[..8].copy_from_slice(&(i as u64).to_le_bytes());
            seed[8] = 0xF1;
            let mut core = Core::new(cfg, seed, t0).map_err(|e| format!("device {i}: {e}"))?;
            core.brain_clock(0);
            let id = d["id"].as_str().unwrap_or("").to_string();
            index.insert(id.clone(), i);
            devs.push(Dev { id, core, seen: 0, without_since: None, without_ms: 0, intervals: Vec::new(), next: None, sources: HashMap::new() });
        }
        Ok(Fleet { t0, mono: 0, devs, index, events: BinaryHeap::new(), pins: relaycheck::pins_of(brain), sources: relaycheck::Sources::default(), facts })
    }

    fn targets(&self, t: &Value) -> Vec<usize> {
        match t {
            Value::String(s) if s == "all" => (0..self.devs.len()).collect(),
            Value::String(s) => self.index.get(s).copied().into_iter().collect(),
            Value::Array(a) => a.iter().filter_map(|x| x.as_str().and_then(|s| self.index.get(s).copied())).collect(),
            _ => Vec::new(),
        }
    }

    /// R17: the relay's own check, once, before any device sees the wrapper: Ok(the per-source hours that are over)
    /// when it fans out, Err(reply) when it does not.
    fn relay_check(&mut self, cmd: &Value, lift: bool) -> Result<Vec<Value>, Value> {
        let src = cmd["source"].as_str().unwrap_or("unknown").to_string();
        let now = self.mono;
        let hours = self.sources.flush(now, false);
        let until = self.sources.blocked_until(&src, now);
        let verdict = if until > 0 {
            Err(("source-blocked", format!("this source sent {} forgeries within an hour: refused until {} ms", relaycheck::FORGED_PER_HOUR, until)))
        } else {
            relaycheck::check(lift, &cmd["wrapper"], &self.pins, self.now())
        };
        let (what, why) = match verdict {
            Ok(()) => return Ok(hours),
            Err(x) => x,
        };
        if what == "forged" {
            self.sources.record(&src, now);
        }
        let status = if what == "source-blocked" { 429 } else if what == "forged" { 403 } else { 400 };
        let key = format!("relay-refused {what}: {why}");
        Err(json!({"ok": true, "outcomes": {key: 1}, "newly_without": 0, "detail": {},
                    "relay": {"refused": what, "status": status, "source": src, "forged_last_hour": self.sources.last_hour(&src, now),
                              "blocked_until_ms": self.sources.blocked_until(&src, now)}, "forged_hours": hours}))
    }

    fn relay(&mut self, cmd: &Value) -> Value {
        let mut targets = self.targets(&cmd["targets"]);
        let lift = cmd["kind"] == "lift";
        let mut hours = Vec::new();
        if cmd["check"] == true {
            match self.relay_check(cmd, lift) {
                Ok(h) => hours = h,
                Err(reply) => return reply,
            }
        }
        if cmd["route"] == true {
            let routed = if lift {
                let devs = &self.devs;
                routing::route_lift(&cmd["wrapper"], &targets, |i, c| devs[i].cuts().iter().any(|x| x["id"].as_str() == Some(c)))
            } else {
                routing::route_cut(&cmd["wrapper"], &targets, &self.facts, &self.pins, self.now())
            };
            match routed {
                Ok(t) => targets = t,
                Err(why) => {
                    // A signer heart-monitor's submit route does not know is refused as it refuses it: a forgery of its
                    // source (ccBadSignature), counted toward the source's limit when the relay also checks (R17).
                    let (what, why) = if why == "NOT-A-SIGNER" {
                        if cmd["check"] == true {
                            self.sources.record(cmd["source"].as_str().unwrap_or("unknown"), self.mono);
                        }
                        ("forged", "Not signed by a cut authority of this Command Center".to_string())
                    } else {
                        ("out-of-scope", why)
                    };
                    let mut reply = json!({"ok": true, "outcomes": {format!("relay-refused {what}: {why}"): 1}, "newly_without": 0, "detail": {},
                                           "relay": {"refused": what, "status": 403, "source": cmd["source"].as_str().unwrap_or("unknown")}});
                    if cmd["check"] == true {
                        reply["forged_hours"] = json!(hours);
                    }
                    return reply;
                }
            }
        }
        let approved = cmd["owner_approved"] == true;
        let detail: Vec<usize> = self.targets(&cmd["detail"]);
        let (mono, now) = (self.mono, self.now());
        let mut outcomes: HashMap<String, u64> = HashMap::new();
        let mut details = serde_json::Map::new();
        let mut newly_without = 0u64;
        let n_routed = targets.len();
        let limit = cmd["device_limit"].as_u64().map(|n| n as usize).zip(cmd["limit_source"].as_str().map(str::to_string));
        for i in targets {
            let d = &mut self.devs[i];
            d.catch_up(mono);
            let was = d.without_since.is_some();
            let out = if limit.as_ref().is_some_and(|(n, src)| d.source_limited(src, *n, mono)) {
                "429 rate-limited: At most 10 switch messages a minute from one source".to_string()
            } else if lift {
                match d.core.brain_lift_at(&cmd["wrapper"], approved, None, now) {
                    Ok(s) => format!("200 {s}"),
                    Err((st, code, why, _)) => format!("{st} {code}: {why}"),
                }
            } else {
                match d.core.brain_signal_applied(&cmd["wrapper"], now) {
                    Ok(a) => format!("200 {}", applied_name(&a)),
                    Err((st, code, why, _)) => format!("{st} {code}: {why}"),
                }
            };
            if let Some(t) = d.account(mono) {
                self.events.push(Reverse((t, i)));
            }
            if !was && d.without_since.is_some() {
                newly_without += 1;
            }
            if detail.contains(&i) {
                details.insert(d.id.clone(), json!(out));
            }
            *outcomes.entry(out).or_default() += 1;
        }
        let mut reply = json!({"ok": true, "outcomes": outcomes, "newly_without": newly_without, "detail": details});
        if cmd["check"] == true {
            reply["relay"] = json!({"refused": null, "verified": true});
            reply["forged_hours"] = json!(hours);
        }
        if cmd["route"] == true {
            reply["routed"] = json!(n_routed);
        }
        reply
    }

    fn advance(&mut self, ms: u64) -> Value {
        let target = self.mono + ms;
        let mut lapses = 0u64;
        while let Some(Reverse((t, i))) = self.events.peek().copied() {
            if t > target {
                break;
            }
            self.events.pop();
            let d = &mut self.devs[i];
            if d.next != Some(t) {
                continue; // a stale entry: the device's next lapse moved
            }
            d.catch_up(t);
            let before = d.cuts().len();
            if let Some(n) = d.account(t) {
                self.events.push(Reverse((n, i)));
            }
            lapses += before.saturating_sub(self.devs[i].cuts().len()) as u64;
        }
        self.mono = target;
        json!({"ok": true, "mono": self.mono, "lapses": lapses})
    }

    fn status(&mut self) -> Value {
        let mono = self.mono;
        let (mut without_now, mut ms, mut hit) = (0u64, 0u64, 0u64);
        for d in &self.devs {
            if let Some(since) = d.without_since {
                without_now += 1;
                ms += mono - since;
            }
            ms += d.without_ms;
            if !d.intervals.is_empty() {
                hit += 1;
            }
        }
        json!({"ok": true, "mono": mono, "devices": self.devs.len(), "without_ai_now": without_now, "device_ms_without_ai": ms, "devices_hit": hit})
    }

    fn intervals(&self) -> Value {
        let mut out = Vec::new();
        for (i, d) in self.devs.iter().enumerate() {
            for (a, b) in &d.intervals {
                out.push(json!([i, a, b]));
            }
        }
        json!({"ok": true, "mono": self.mono, "intervals": out})
    }

    fn state(&mut self, id: &str) -> Value {
        let mono = self.mono;
        match self.index.get(id).copied() {
            Some(i) => {
                self.devs[i].catch_up(mono);
                json!({"ok": true, "state": self.devs[i].core.brain_switch_state()})
            }
            None => json!({"ok": false, "error": "no such device"}),
        }
    }
}

fn applied_name(a: &heart_core::switch::Applied) -> &'static str {
    use heart_core::switch::Applied;
    match a {
        Applied::Cut(_) => "cut",
        Applied::Upgraded(_) => "upgraded",
        Applied::Confirmed(_) => "confirmed",
        Applied::AutonomyStop => "autonomy-stop",
        Applied::Drill => "drill",
        Applied::Duplicate => "duplicate",
        #[allow(unreachable_patterns)]
        _ => "other",
    }
}

fn main() {
    let stdin = std::io::stdin();
    let mut out = std::io::stdout().lock();
    let mut fleet: Option<Fleet> = None;
    for line in stdin.lock().lines() {
        let Ok(line) = line else { break };
        if line.trim().is_empty() {
            continue;
        }
        let reply = match serde_json::from_str::<Value>(&line) {
            Err(e) => json!({"ok": false, "error": format!("not JSON: {e}")}),
            Ok(cmd) => match (cmd["op"].as_str().unwrap_or(""), fleet.as_mut()) {
                ("init", _) => match Fleet::init(&cmd) {
                    Ok(f) => {
                        let n = f.devs.len();
                        fleet = Some(f);
                        json!({"ok": true, "devices": n})
                    }
                    Err(e) => json!({"ok": false, "error": e}),
                },
                ("relay", Some(f)) => f.relay(&cmd),
                ("advance", Some(f)) => f.advance(cmd["ms"].as_u64().unwrap_or(0)),
                ("relay_flush", Some(f)) => json!({"ok": true, "forged_hours": f.sources.flush(f.mono, true)}),
                ("status", Some(f)) => f.status(),
                ("intervals", Some(f)) => f.intervals(),
                ("state", Some(f)) => f.state(cmd["id"].as_str().unwrap_or("")),
                (op, None) if op != "init" => json!({"ok": false, "error": "init first"}),
                (op, _) => json!({"ok": false, "error": format!("unknown op {op}")}),
            },
        };
        let _ = writeln!(out, "{reply}");
        let _ = out.flush();
    }
}
