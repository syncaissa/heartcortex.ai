//! The Core's state and its life between requests.
use crate::log::BoundedLog;
use crate::privacy;
use crate::recall::Entry;
use crate::time::rfc3339;
use crate::vocab::{severity_rank, Kind, Level};
use crate::{custom, API_INDEX, PRIVACY_TABLE};
use alloc::borrow::ToOwned;
use alloc::{
    collections::{BTreeMap, BTreeSet, VecDeque},
    format,
    string::{String, ToString},
    vec,
    vec::Vec,
};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};

/// Who is calling. The host builds this from verified credentials.
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Caller {
    /// Authenticated identity, if any.
    pub principal: Option<String>,
    /// Kind of initiator.
    pub kind: Kind,
    /// Highest level this caller may see.
    pub clearance: Level,
    /// Granted scopes.
    pub scopes: Vec<String>,
    /// An Action digest (lower-case hex SHA-256) that this caller has proved,
    /// in person, that they approve. The host sets it only after verifying a
    /// proof of presence such as a WebAuthn assertion (API Standard 6.3).
    #[serde(default)]
    pub presence: Option<String>,
    /// True when the request came through the system's local interface (a
    /// Unix socket or loopback) and not from a Gateway: presence at the
    /// device, which proves the first presence method (API Standard 13.2,
    /// rule 13).
    #[serde(default)]
    pub local: bool,
    /// Qualifications the owner's issuer vouches for (token claim
    /// `heart_qual`, API Standard 8.2), checked by capabilities with
    /// `requiresQualification` (6.3 rule 6.7).
    #[serde(default)]
    pub qualifications: Vec<String>,
}

impl Caller {
    /// An unauthenticated caller.
    pub fn anonymous() -> Self {
        Self {
            principal: None,
            kind: Kind::Peer,
            clearance: Level::Public,
            scopes: Vec::new(),
            presence: None,
            local: false,
            qualifications: Vec::new(),
        }
    }

    /// True if the caller holds a scope.
    pub fn has(&self, scope: &str) -> bool {
        self.scopes.iter().any(|s| s == scope)
    }
}

/// A request, independent of transport.
#[derive(Clone, Debug)]
pub struct Request {
    /// HTTP method, in upper case.
    pub method: String,
    /// Path without the query string.
    pub path: String,
    /// Decoded query parameters.
    pub query: Vec<(String, String)>,
    /// Raw body.
    pub body: Vec<u8>,
    /// Verified caller.
    pub caller: Caller,
    /// Value of the `Idempotency-Key` header.
    pub idempotency_key: Option<String>,
    /// `Heart-Valid-Until`: not carried out after this RFC 3339 time (API
    /// Standard 6.3 rule 7).
    pub valid_until: Option<String>,
    /// `Heart-Not-Before`: not carried out before this RFC 3339 time.
    pub not_before: Option<String>,
}

impl Request {
    /// A `GET` request.
    pub fn get(path: &str, caller: Caller) -> Self {
        Self {
            method: "GET".to_string(),
            path: path.to_string(),
            query: Vec::new(),
            body: Vec::new(),
            caller,
            idempotency_key: None,
            valid_until: None,
            not_before: None,
        }
    }

    /// A request with a JSON body.
    pub fn json(method: &str, path: &str, body: &Value, caller: Caller) -> Self {
        Self {
            method: method.to_string(),
            path: path.to_string(),
            query: Vec::new(),
            body: body.to_string().into_bytes(),
            caller,
            idempotency_key: None,
            valid_until: None,
            not_before: None,
        }
    }

    /// The same request with an `Idempotency-Key` (API Standard 5.5).
    #[must_use]
    pub fn with_key(mut self, key: &str) -> Self {
        self.idempotency_key = Some(key.to_string());
        self
    }

    pub(crate) fn param(&self, name: &str) -> Option<&str> {
        self.query.iter().find(|(k, _)| k == name).map(|(_, v)| v.as_str())
    }
}

/// A response, independent of transport.
#[derive(Clone, Debug)]
pub struct Response {
    /// HTTP status.
    pub status: u16,
    /// Media type.
    pub content_type: String,
    /// Extra headers.
    pub headers: Vec<(String, String)>,
    /// Body.
    pub body: Vec<u8>,
}

impl Response {
    /// The body parsed as JSON, or `null`.
    pub fn json(&self) -> Value {
        serde_json::from_slice(&self.body).unwrap_or(Value::Null)
    }
}

/// Work only the host can do. The Core never touches the outside world.
#[derive(Clone, Debug)]
pub enum Effect {
    /// Send a native request through an adapter.
    Native {
        /// The `native` object with arguments filled in.
        native: Value,
    },
    /// Run a function the product registered.
    Handler {
        /// Capability name.
        name: String,
        /// Validated arguments.
        arguments: Value,
    },
    /// Ask the model in the Model Slot, in the Reason format.
    Consult {
        /// Reason request, already through the Valve.
        request: Value,
    },
    /// Carry out a lifecycle operation (API Standard 13.2 rule 3), already
    /// checked and approved. While it runs, the host checks
    /// [`Core::cancel_requested`] at each safe point and, if it stopped
    /// there, answers `{"cancelled": true}`. It may add `nextReachableAt`
    /// and `progress` (0 to 1) to its answer.
    Lifecycle {
        /// The Action that records it.
        action: String,
        /// The operation, such as `restart`.
        operation: String,
        /// The checked request body (`lifecycle-request.schema.json`).
        request: Value,
    },
    /// A machine-module request for the controller (API Standard 13.2 rule
    /// 27): the operation ID and `{"params", "body"}`. Answer `{"state"?:
    /// module state, "frozen"?, "export"?}`.
    Machine {
        /// The operation, such as `postMotionGoal`.
        operation: String,
        /// Its path parameters and body.
        request: Value,
    },
    /// Run a mission against the machine's twin, touching nothing (module
    /// `mission`, API Standard 13.2 rule 26.7). Answer `{"steps": [expected,
    /// ...]}`, one per step, or an error if the machine has no twin.
    Simulate {
        /// The mission.
        mission: Value,
    },
    /// Ask the machine's controller to stop, or to release a stop HEART
    /// asked for (module `safety`, API Standard 13.2 rule 25): `{"action":
    /// "stop", "category", "reason"}` or `{"action": "release"}`. Answer
    /// `{"ok", "controller"}` with what the controller did, and may add the
    /// safety state (`estop`, `protectiveStop`, `limits`, `category`).
    Safety {
        /// The request.
        request: Value,
    },
    /// Apply a checked configuration revision (module `config`, API
    /// Standard 13.2 rule 2). The values are the whole new configuration,
    /// `never-share` settings included. Answer `Ok` once applied; only then
    /// does the revision exist.
    ApplyConfig {
        /// The Action that records it, when the change was approved as one.
        action: Option<String>,
        /// The revision these values become.
        revision: u64,
        /// Every setting's value.
        values: Value,
    },
    /// Run a self-test (module `diagnostics`, API Standard 13.2 rule 5).
    /// Answer `{"passed": bool, "findings": [text]}`. While it runs, a
    /// disruptive test checks [`Core::cancel_requested`] for its Action and,
    /// if it stopped, answers `{"cancelled": true}`.
    Diagnostic {
        /// The run's ID.
        run: String,
        /// The test's name.
        test: String,
        /// The Action of a disruptive test.
        action: Option<String>,
        /// Longest the test may take.
        timeout_sec: u64,
    },
    /// List the updates the update source offers (module `software`). Answer
    /// `{"updates": [{"manifest": {...}, "signature": "..."}]}`, each as the
    /// source has it. The Core verifies every signature itself.
    UpdateCheck,
    /// Fetch an update's payload to a staging place, checking
    /// [`Core::cancel_requested`] for its Action between blocks. Answer
    /// `{"sha256": hex, "sizeBytes": n}` of what was fetched, or
    /// `{"cancelled": true}`. Nothing is installed yet.
    UpdateDownload {
        /// The update's ID.
        update: String,
        /// The Action that records it.
        action: String,
        /// The verified manifest.
        manifest: Value,
    },
    /// Install the fetched payload, whose signature and digest the Core has
    /// verified. Answer `{"installed": true}` (with `"awaitingReboot": true`
    /// if it takes effect at the next start), or `{"installed": false,
    /// "rolledBack": bool, "error": text}` after returning to the version
    /// that ran before.
    UpdateInstall {
        /// The update's ID.
        update: String,
        /// The Action that records it.
        action: String,
        /// The verified manifest.
        manifest: Value,
    },
    /// Return a package to the version it had before its last update
    /// (`POST /software/rollback`). Answer `Ok` once it runs that version.
    Rollback {
        /// The update entry that records it.
        update: String,
        /// The package.
        package: String,
        /// The version it returns to.
        version: String,
    },
    /// Store an artifact's bytes under its ID (module `artifacts`).
    ArtifactPut {
        /// The artifact's ID.
        id: String,
        /// Its content, already checked against its `sha256`.
        content: Vec<u8>,
    },
    /// Read an artifact's bytes. Answer `{"content": base64}`.
    ArtifactGet {
        /// The artifact's ID.
        id: String,
    },
    /// Delete an artifact's bytes.
    ArtifactDelete {
        /// The artifact's ID.
        id: String,
    },
    /// Run the system's regression suite on a candidate model before it is
    /// pinned (module `evolving`, API Standard 11 and 13.2 rule 11). Answer
    /// `{"passed": bool, "score": number, "findings": [text]}`. While it
    /// runs, check [`Core::cancel_requested`] for its Action and, if it
    /// stopped, answer `{"cancelled": true}`.
    Regression {
        /// The Action that records the pin change.
        action: Option<String>,
        /// The purpose, such as `explain`.
        purpose: String,
        /// `{"provider", "model", "version"}`.
        candidate: Value,
        /// The suite's name.
        suite: String,
        /// Longest the suite may take.
        timeout_sec: u64,
    },
    /// Sign attestation evidence with the identity key (module `security`,
    /// API Standard 13.2 rule 7). Answer `{"jws": compact JWS}` over the
    /// claims as given, with header `{"alg": "EdDSA", "kid", "typ": "eat+jws"}`.
    Attest {
        /// The claims: `eat_nonce`, `system`, `iat` and what is running.
        claims: Value,
    },
    /// Rotate the identity key (API Standard 10.1 rule 7). Make a new key,
    /// sign a rotation statement with the old one, keep the old key for
    /// `overlap_sec`, and answer `{"kid", "thumbprint", "previousThumbprint",
    /// "statement", "at"}`. The private keys never leave the host.
    RotateKey {
        /// The Action that records it.
        action: Option<String>,
        /// The system ID the statement names.
        system: String,
        /// How long the old key stays served.
        overlap_sec: u64,
    },
    /// Keep a new claim code where only someone at the device can read it
    /// (module `provisioning`, API Standard 13.2 rule 8): a label, a screen
    /// or a file only the device's administrator can open. Answer `{}`.
    /// It comes after a claim, a transfer, a release and a factory reset.
    ClaimCode {
        /// The new code. It is shown nowhere else.
        code: String,
        /// True after all but a claim: ownership ended or changed. A host
        /// that reports to a HEART Hub then makes a new device ID, Hub claim
        /// code and device key, and says hello again, so the old owner's Hub
        /// page no longer sees the device (13.2 rule 8).
        owner_changed: bool,
    },
    /// Call a model provider for a Reasoning Gateway (API Standard 7.2). The
    /// host adds the provider's key, which the Core never sees, sends
    /// `prompt` (`{"system", "messages": [{"role", "content"}],
    /// "maxOutputTokens", "json"}`) to `upstream`, and answers `{"text",
    /// "inputTokens", "outputTokens", "stop": "end" | "length" | "refused"}`.
    /// An error must never quote the key or the provider's error text.
    Reason {
        /// The configured upstream's name.
        upstream: String,
        /// Its provider.
        provider: String,
        /// The model to ask.
        model: String,
        /// Owner instructions apart from untrusted context.
        prompt: Value,
    },
}

/// The result of giving the Core something to do.
#[derive(Debug)]
pub enum Step {
    /// Finished.
    Done(Response),
    /// The host must perform `effect` and pass the result to [`Core::resume`].
    Effect {
        /// Identifies this effect.
        token: u64,
        /// What to do.
        effect: Effect,
    },
}

/// Startup configuration.
#[derive(Clone, Debug)]
pub struct Config {
    /// The `data` part of the HEART Card.
    pub card: Value,
    /// Instance label.
    pub instance: String,
    /// Rhythm entries to keep.
    pub log_capacity: usize,
    /// Alerts, Actions and receipts to keep, each.
    pub store_capacity: usize,
    /// How long an automatic fix may work on an alert before the alert goes
    /// to a person: at most the time to notice on the test sheet, less the
    /// time to detect the fault and deliver to the owner's route (HC 2.4(5)).
    /// An alert with no automatic fix under way goes to a person at once,
    /// whatever its severity.
    pub escalate_after_sec: u64,
    /// Where escalations go.
    pub escalate_to: Option<String>,
    /// Daily AI budget in USD.
    pub daily_budget_usd: f64,
    /// Most one model call may cost, in USD.
    pub max_call_usd: f64,
    /// Tending rules.
    pub rules: Vec<Value>,
    /// The allowlist (Part 6, Section 2.3; Core Standard, Section 7.4): write
    /// actions that `rule`, `ai` or `peer` may run without approval, as
    /// `heart.control` entries `{"target", "initiators", "envelope"}`. A bare
    /// string is read as an entry for `rule` only, with no envelope.
    pub allowlist: Vec<Value>,
    /// Custom definitions.
    pub custom: Vec<Value>,
    /// True if the Model Slot holds a model.
    pub model: bool,
    /// Tier of that model: `local` or `cloud`.
    pub model_tier: String,
    /// Model pins, as in `heart.evolution`.
    pub pins: Vec<Value>,
    /// Starting autonomy ceiling `max`, 0 to 5 (Part 2, Section 7). The
    /// mode is never set: it follows from the current level.
    pub autonomy_max: u8,
    /// The promised Autonomy Level, 0 to 5 (Part 2). An `ai` Action may use
    /// the allowlist only while the current level is 5.
    pub autonomy_level: u8,
    /// How long an Action waits for approval before it expires.
    pub approval_timeout_sec: u64,
    /// Settings of the optional modules this Core serves from its own
    /// data: `{"inventory", "config", "telemetry", "diagnostics", "software",
    /// "artifacts", "schedules", "privacy", "ai", "memory", "evolving",
    /// "security", "platform", "provisioning", "peers", "batch", "native"}`,
    /// each an object (see the modules `modules`, `manage`, `rights`,
    /// `evolve`, `trust` and `batch`). A module is offered only when the Card
    /// lists it. `reasoning` makes the system a Reasoning Gateway (`reason`).
    pub modules: Value,
    /// The software Warden, for kill switch classes KS-1 to KS-3 (HEART
    /// Warden 1.0). `None`: the Core checks leases itself (KS-0).
    pub warden: Option<crate::warden::WardenConfig>,
    /// The build time of the system's firmware, in milliseconds since 1970
    /// (API Standard 7.4 rule 17, the synchronised clock). The wall clock
    /// counts as synchronised only while it reads at or after this time, and
    /// only if the host has not said that no trusted source set it. `heartd`
    /// sets it from its own build time (`HEARTD_BUILD_UNIX_MS`, made by its
    /// `build.rs`, or `SOURCE_DATE_EPOCH` for a reproducible build). 0: not
    /// known; the wall-clock checks then still need a time after 2020.
    pub firmware_built_ms: u64,
}

impl Config {
    /// A small working configuration.
    pub fn example() -> Self {
        Self {
            card: json!({
                "system": {"id": "org.example.demo", "name": "Demo", "version": "0.1.0"},
                "featureSet": "full",
                "bindings": ["http-server"],
                "pulse": {"intervalSec": 60},
                "modules": ["control", "properties", "custom", "core", "presence"],
                "shares": {"pulse": "public", "rhythm": "internal"},
                "valve": {"llmCeiling": "internal"},
                "capabilities": [],
            }),
            instance: "demo-1".to_string(),
            log_capacity: 1024,
            store_capacity: 256,
            escalate_after_sec: 900,
            escalate_to: None,
            daily_budget_usd: 1.0,
            max_call_usd: 0.05,
            rules: Vec::new(),
            allowlist: Vec::new(),
            custom: Vec::new(),
            model: false,
            model_tier: "cloud".to_string(),
            pins: Vec::new(),
            autonomy_max: 5,
            autonomy_level: 4,
            approval_timeout_sec: 86_400,
            modules: json!({}),
            warden: None,
            firmware_built_ms: 0,
        }
    }
}

#[derive(Debug, Serialize, Deserialize)]
pub(crate) struct State {
    pub pulse_sequence: u64,
    pub rhythm: BoundedLog,
    pub arrhythmias: BTreeMap<String, Value>,
    pub actions: BTreeMap<String, Value>,
    pub action_order: VecDeque<String>,
    /// Missions (module `mission`), kept across restarts.
    #[serde(default)]
    pub missions: BTreeMap<String, Value>,
    /// Lockouts and tags people placed (module `permits`), kept across restarts.
    #[serde(default)]
    pub permits: BTreeMap<String, Value>,
    /// Zones people set (module `zones`), kept across restarts.
    #[serde(default)]
    pub zones: BTreeMap<String, Value>,
    pub requests: BTreeMap<String, Value>,
    pub receipts: BoundedLog,
    #[serde(default = "full_ceiling")]
    pub max: u8,
    pub stopped_at: Option<String>,
    /// External tools whose definition changed, by `source#name`, with the
    /// new digest already recorded as `ai.tool.changed` (HC 16.15.3(2)(c)).
    #[serde(default)]
    pub tool_changes: BTreeMap<String, String>,
    /// Decisions on waiting Actions, for the oversight figures (HC 19.12).
    #[serde(default)]
    pub oversight: VecDeque<Value>,
    /// When the last daily oversight summary was recorded.
    #[serde(default)]
    pub oversight_summary_ms: u64,
    pub subscriptions: BTreeMap<String, Value>,
    pub idempotency: BTreeMap<String, Value>,
    pub seen: VecDeque<String>,
    pub spent_day: u64,
    pub spent_usd: f64,
    pub calls_today: u64,
    pub restarts: u64,
    pub last_restart: Option<String>,
    pub random_counter: u64,
    pub fired: BTreeMap<String, Vec<u64>>,
    pub silenced: BTreeMap<String, u64>,
    /// Trials (Core Standard, Section 7.5), with internal fields.
    #[serde(default)]
    pub trials: BTreeMap<String, Value>,
    /// The arguments last applied to each capability: what a Trial restores.
    #[serde(default)]
    pub last_args: BTreeMap<String, Value>,
    /// Start times of automatic Trials per target, for `maxPerDay`.
    #[serde(default)]
    pub auto_changes: BTreeMap<String, Vec<u64>>,
    /// End time of the last automatic Trial per target, for `cooldownSec`.
    #[serde(default)]
    pub auto_ended: BTreeMap<String, u64>,
    /// Times of a person's changes under a human envelope, per target (6.3).
    #[serde(default)]
    pub human_changes: BTreeMap<String, Vec<u64>>,
    /// When maintenance ends by itself, in ms (API Standard 13.2 rule 3).
    #[serde(default)]
    pub maintenance_until: Option<u64>,
    /// The brain switch: what survives a restart (D36).
    #[serde(default)]
    pub brain: crate::brain::Saved,
    /// Enrolled ways to prove presence, by ID (API Standard 13.2 rule 13).
    #[serde(default)]
    pub presence_methods: BTreeMap<String, Value>,
    /// Configuration revisions, oldest first (module `config`).
    #[serde(default)]
    pub config_revisions: VecDeque<Value>,
    /// Past self-test runs, oldest first (module `diagnostics`).
    #[serde(default)]
    pub diagnostic_runs: VecDeque<Value>,
    /// Installed versions and the version before the last update (module `software`).
    #[serde(default)]
    pub software: Value,
    /// Updates and rollbacks, oldest first (module `software`).
    #[serde(default)]
    pub updates: VecDeque<Value>,
    /// Stored files, by ID, without their bytes (module `artifacts`).
    #[serde(default)]
    pub artifacts: BTreeMap<String, Value>,
    /// Schedules and maintenance windows, by ID (module `schedules`).
    #[serde(default)]
    pub schedules: BTreeMap<String, Value>,
    /// The Valve policy and its revision (module `privacy`).
    #[serde(default)]
    pub valve_policy: Value,
    /// Consents, by ID (module `privacy`).
    #[serde(default)]
    pub consents: BTreeMap<String, Value>,
    /// Records that an erasure happened, oldest first (module `privacy`).
    #[serde(default)]
    pub erasures: VecDeque<Value>,
    /// `[receipt ID, subject]`: transfers made for a person, oldest first.
    #[serde(default)]
    pub receipt_subjects: VecDeque<Value>,
    /// Memory items, by ID (module `memory`).
    #[serde(default)]
    pub memory: BTreeMap<String, Value>,
    /// The AI policy and its revision (module `ai`).
    #[serde(default)]
    pub ai_policy: Value,
    /// Model use per day, oldest first (module `ai`).
    #[serde(default)]
    pub ai_usage: VecDeque<Value>,
    /// Model pins per purpose, the pin before each one's last change, and
    /// the purpose changed last (API Standard 11).
    #[serde(default)]
    pub evolution: Value,
    /// Candidate models tested, oldest first (module `evolving`).
    #[serde(default)]
    pub candidates: VecDeque<Value>,
    /// Ratings of answers and actions, oldest first (module `evolving`).
    #[serde(default)]
    pub feedback: VecDeque<Value>,
    /// Audit entries, oldest first, each chained to the one before (module `security`).
    #[serde(default)]
    pub audit: VecDeque<Value>,
    /// The sequence number of the next audit entry.
    #[serde(default)]
    pub audit_next: u64,
    /// SHA-256 of the newest audit entry's canonical JSON.
    #[serde(default)]
    pub audit_hash: String,
    /// The identity key's version and the last rotation (module `security`).
    #[serde(default)]
    pub security: Value,
    /// The owner's authority, the claim code's digest and failed claims (module `provisioning`).
    #[serde(default)]
    pub provisioning: Value,
    /// Trusted peers, by ID (module `peers`).
    #[serde(default)]
    pub peers: BTreeMap<String, Value>,
    /// The allowlist as changed through the API, with a digest of the configured one.
    #[serde(default)]
    pub allowlist: Value,
    /// Spending per caller today, for a Reasoning Gateway: `{"day", "usd"}`.
    #[serde(default)]
    pub reason_spend: BTreeMap<String, Value>,
    /// Who may call the system, by principal (module `access`).
    #[serde(default)]
    pub grants: BTreeMap<String, Value>,
    /// Mutes in force, by ID (module `mutes`).
    #[serde(default)]
    pub mutes: BTreeMap<String, Value>,
    /// The update policy as changed through the API (module `software`).
    #[serde(default)]
    pub update_policy: Value,
    /// The HEART Hub, its pinned key and a move in progress (module `monitoring`).
    #[serde(default)]
    pub monitoring: Value,
    /// Calibration and service records, by component (module `inventory`).
    #[serde(default)]
    pub service: BTreeMap<String, Value>,
}

pub(crate) struct Op {
    pub id: String,
    pub method: String,
    pub path: Vec<String>,
    pub risk: String,
    pub feature_set: String,
    pub scope: Option<String>,
    pub summary: String,
    pub phrases: Vec<String>,
}

pub(crate) enum Cont {
    Invoke {
        action: String,
        serve: Option<Value>,
        clearance: Level,
    },
    Interlock {
        action: String,
        serve: Option<Value>,
        index: usize,
        property: String,
        clearance: Level,
    },
    ReadProperty {
        name: String,
        clearance: Level,
    },
    WriteProperty {
        name: String,
        clearance: Level,
        action: Option<String>,
        value: Value,
    },
    Poll {
        name: String,
    },
    Ask {
        receipt: String,
        question: String,
        caller: Caller,
    },
    Serve {
        text: String,
        shortlist: Vec<String>,
        caller: Caller,
        dry_run: bool,
        receipt: String,
    },
    Lifecycle {
        action: String,
        operation: String,
        duration_sec: Option<u64>,
        clearance: Level,
    },
    Safety {
        kind: String,
        clearance: Level,
    },
    Simulate {
        mission: String,
        clearance: Level,
    },
    Machine {
        module: String,
        clearance: Level,
        action: Option<String>,
    },
    ApplyConfig {
        action: Option<String>,
        revision: u64,
        values: Value,
        changed_by: String,
        clearance: Level,
    },
    Diagnostic {
        run: String,
        action: Option<String>,
        clearance: Level,
    },
    UpdateList {
        clearance: Level,
    },
    UpdateStart {
        update: String,
        action: String,
        clearance: Level,
    },
    UpdateDownload {
        update: String,
        action: String,
        manifest: Value,
        clearance: Level,
    },
    UpdateInstall {
        update: String,
        action: String,
        manifest: Value,
        clearance: Level,
    },
    Rollback {
        update: String,
        action: Option<String>,
        clearance: Level,
    },
    ArtifactPut {
        meta: Value,
        action: Option<String>,
        clearance: Level,
    },
    ArtifactGet {
        id: String,
    },
    ArtifactDelete {
        id: String,
        action: Option<String>,
    },
    Regression {
        candidate: String,
        action: Option<String>,
        clearance: Level,
    },
    ExportPut {
        data: Value,
        action: Option<String>,
        clearance: Level,
    },
    Attest {
        clearance: Level,
    },
    RotateKey {
        action: Option<String>,
        clearance: Level,
    },
    ClaimCode {
        action: Option<String>,
        answer: Value,
        clearance: Level,
    },
    NativePass {
        action: Option<String>,
        clearance: Level,
    },
    Reason {
        call: Value,
        tried: Vec<String>,
    },
    /// An effect started by the Core on its own, such as deleting an expired
    /// artifact: its answer is not awaited by anyone.
    Background,
}

/// The longest planned silence a Pulse announces, in seconds (7 days).
pub const MAX_SLEEP_SEC: u64 = 604_800;

/// A HEART Core.
pub struct Core {
    pub(crate) cfg: Config,
    pub(crate) table: Value,
    pub(crate) index: Vec<Op>,
    pub(crate) st: State,
    pub(crate) customs: BTreeMap<String, Value>,
    pub(crate) properties: BTreeMap<String, (Value, u64, bool)>,
    pub(crate) vitals: BTreeMap<String, f64>,
    pub(crate) samples: BTreeMap<String, VecDeque<(u64, f64)>>,
    pub(crate) state_name: String,
    pub(crate) phase: String,
    pub(crate) pending: BTreeMap<u64, Cont>,
    pub(crate) deferred: Vec<(u64, Effect)>,
    pub(crate) outbox: Vec<Value>,
    pub(crate) dirty: bool,
    pub(crate) now: u64,
    seed: [u8; 32],
    next_token: u64,
    next_pulse: u64,
    next_poll: u64,
    started: u64,
    rule_hits: BTreeMap<String, Vec<u64>>,
    pub(crate) model_down_until: u64,
    /// Claims started by key exchange and not yet finished, by session ID
    /// (API Standard 13.2 rule 8). Kept in memory only.
    pub(crate) claims: BTreeMap<String, crate::trust::ClaimSession>,
    /// The end of a planned silence, in ms on the Core's clock (Pulse `sleepSec`).
    pub(crate) silent_until: u64,
    pub(crate) tier_reported: String,
    pub(crate) current_action: Option<String>,
    /// `Heart-Valid-Until` of the request being served, in ms (6.3 rule 7).
    pub(crate) req_valid_until: Option<u64>,
    /// The current brain lease (D36). Never saved.
    pub(crate) brain: crate::brain::Live,
    /// The software Warden, if the system has one. Never saved: after a
    /// restart the AI has no power until a fresh lease.
    pub(crate) warden: Option<crate::warden::Warden>,
    /// Control of the machine (module authority). Never saved: after a
    /// restart nobody holds control.
    pub(crate) auth: crate::authority::Live,
    /// The machine's safety system and HEART's stop request (module `safety`).
    pub(crate) safety: Value,
    /// What the machine reports for each machine module (13.2 rule 27).
    pub(crate) machine: Value,
    /// Live data of the optional modules (telemetry, inventory). Never saved.
    pub(crate) live: crate::modules::Live,
    /// Idempotency keys of requests whose effect is still with the host.
    pub(crate) idem_tokens: BTreeMap<u64, String>,
    /// Batches waiting for an item's effect (module `batch`).
    pub(crate) batch_tokens: BTreeMap<u64, crate::batch::BatchRun>,
    /// Audit entries waiting for the outcome of a request's effect.
    pub(crate) audit_tokens: BTreeMap<u64, Value>,
    /// The rules of the Part 8 profiles the Card claims and this Core knows.
    pub(crate) profiles: crate::profile::Rules,
    /// The ceiling on auto mode for this Card, in seconds (7.4 rule 19.2).
    pub(crate) offline_ceiling: u64,
}

impl Core {
    /// Starts a Core. `seed` must come from a secure random source.
    pub fn new(mut cfg: Config, seed: [u8; 32], now: u64) -> Result<Core, String> {
        // A rule in the configuration runs only if it says it was adopted
        // (Core Standard, Section 4.3): the owner wrote that file.
        let at = rfc3339(now);
        for rule in &mut cfg.rules {
            normalize_rule(rule);
            if rule["status"] == "adopted" {
                if rule.get("adoptedAt").is_none() {
                    rule["adoptedAt"] = json!(at);
                }
                if rule.get("_adopted").is_none() {
                    rule["_adopted"] = adoption(rule, "configuration", &at);
                }
            }
        }
        cfg.allowlist = cfg.allowlist.iter().map(normalize_allow).collect();
        normalize_card(&mut cfg.card);
        // A configuration that breaks a profile it claims is refused, never
        // clamped (Part 8, Section 3 rule 3). A standard name this Core does
        // not know gives no rules (rule 5).
        let known = crate::profile::known();
        let broken: Vec<String> = crate::profile::problems_with(&cfg.card, &known)
            .iter()
            .filter(|p| p.refuses_start)
            .map(ToString::to_string)
            .collect();
        if !broken.is_empty() {
            return Err(broken.join("; "));
        }
        let profiles = crate::profile::Rules::from_card(&cfg.card, &known);
        profiles.apply_defaults(&mut cfg.card);
        let offline_ceiling = crate::profile::offline_ceiling_sec(&cfg.card, &known);
        // A model at Autonomy Level 3 or above gets its brain only through a
        // Command Center, under the brain switch (API Standard 7.4 rule 2).
        let brain_switch = cfg.card["modules"].as_array().is_some_and(|m| m.iter().any(|x| x == "brain"))
            && cfg.card.pointer("/brain/commandCenter/keys").is_some_and(Value::is_object);
        if cfg.model && cfg.autonomy_level >= 3 && !brain_switch {
            return Err(format!(
                "a model at Autonomy Level A{} needs the brain switch: configure [brain] with its Command Center, or promise A2 or below",
                cfg.autonomy_level.min(5)
            ));
        }
        // Auto mode above its ceiling is refused at start-up, never clamped
        // (API Standard 7.4 rule 19.2); the ceiling follows the Card's profiles.
        if brain_switch
            && cfg.card.pointer("/brain/offline/maxSec").and_then(Value::as_u64).is_some_and(|s| s > offline_ceiling)
        {
            return Err(format!("brain.offline.maxSec is at most {offline_ceiling} for this Card's profiles"));
        }
        let mut table: Value = serde_json::from_str(PRIVACY_TABLE).map_err(|e| e.to_string())?;
        // Redaction Validity: no classification may raise a required field
        // above its parent's level (Part 5, next to HC 5.4.3(4)).
        let required: Value = serde_json::from_str(privacy::REQUIRED_FIELDS).map_err(|e| e.to_string())?;
        for row in cfg.card.pointer("/valve/classifications").and_then(Value::as_array).into_iter().flatten() {
            if let (Some(path), Some(level)) = (row["path"].as_str(), row["level"].as_str().and_then(Level::parse)) {
                privacy::classification_check(&table, &required, path, level)
                    .map_err(|e| format!("card.valve.classifications: {e}"))?;
            }
        }
        // HC 19.12(2)(a): a decision's review time and `fast` are private
        // (the row the 1.1 privacy table adds; a no-op once it has it).
        if let Some(props) = table.pointer_mut("/heart.action/props/decision/props").and_then(Value::as_object_mut) {
            for k in ["decisionMs", "fast"] {
                props.entry(k.to_string()).or_insert_with(|| json!({"level": "private"}));
            }
        }
        let index: Value = serde_json::from_str(API_INDEX).map_err(|e| e.to_string())?;
        let ops = index["operations"]
            .as_array()
            .ok_or("bad API Index")?
            .iter()
            .map(|o| Op {
                id: text(o, "id"),
                method: text(o, "method"),
                path: o["path"]
                    .as_str()
                    .unwrap_or("")
                    .split('/')
                    .filter(|s| !s.is_empty())
                    .map(ToString::to_string)
                    .collect(),
                risk: text(o, "risk"),
                // The index names it featureSet; an older index, level.
                feature_set: o["featureSet"].as_str().or_else(|| o["level"].as_str()).unwrap_or("").to_string(),
                scope: o["scope"].as_str().map(ToString::to_string),
                summary: text(o, "summary"),
                phrases: o["phrases"]
                    .as_array()
                    .map(|p| p.iter().filter_map(|x| x.as_str().map(ToString::to_string)).collect())
                    .unwrap_or_default(),
            })
            .collect();
        let mut customs = BTreeMap::new();
        for def in &cfg.custom {
            custom::check(def)?;
            customs.insert(text(def, "name"), def.clone());
        }
        let st = State {
            pulse_sequence: 0,
            rhythm: BoundedLog::new(cfg.log_capacity),
            arrhythmias: BTreeMap::new(),
            actions: BTreeMap::new(),
            action_order: VecDeque::new(),
            missions: BTreeMap::new(),
            permits: BTreeMap::new(),
            zones: BTreeMap::new(),
            requests: BTreeMap::new(),
            receipts: BoundedLog::new(cfg.store_capacity),
            max: cfg.autonomy_max.min(5),
            stopped_at: None,
            tool_changes: BTreeMap::new(),
            oversight: VecDeque::new(),
            oversight_summary_ms: 0,
            subscriptions: BTreeMap::new(),
            idempotency: BTreeMap::new(),
            seen: VecDeque::new(),
            spent_day: 0,
            spent_usd: 0.0,
            calls_today: 0,
            restarts: 0,
            last_restart: None,
            random_counter: 0,
            fired: BTreeMap::new(),
            silenced: BTreeMap::new(),
            trials: BTreeMap::new(),
            last_args: BTreeMap::new(),
            auto_changes: BTreeMap::new(),
            auto_ended: BTreeMap::new(),
            human_changes: BTreeMap::new(),
            maintenance_until: None,
            brain: crate::brain::Saved::default(),
            presence_methods: BTreeMap::new(),
            config_revisions: VecDeque::new(),
            diagnostic_runs: VecDeque::new(),
            software: Value::Null,
            updates: VecDeque::new(),
            artifacts: BTreeMap::new(),
            schedules: BTreeMap::new(),
            valve_policy: Value::Null,
            consents: BTreeMap::new(),
            erasures: VecDeque::new(),
            receipt_subjects: VecDeque::new(),
            memory: BTreeMap::new(),
            ai_policy: Value::Null,
            ai_usage: VecDeque::new(),
            evolution: Value::Null,
            candidates: VecDeque::new(),
            feedback: VecDeque::new(),
            audit: VecDeque::new(),
            audit_next: 0,
            audit_hash: String::new(),
            security: Value::Null,
            provisioning: Value::Null,
            peers: BTreeMap::new(),
            allowlist: Value::Null,
            reason_spend: BTreeMap::new(),
            grants: BTreeMap::new(),
            mutes: BTreeMap::new(),
            update_policy: Value::Null,
            monitoring: Value::Null,
            service: BTreeMap::new(),
        };
        let mut core = Core {
            cfg,
            table,
            index: ops,
            st,
            customs,
            properties: BTreeMap::new(),
            vitals: BTreeMap::new(),
            samples: BTreeMap::new(),
            state_name: "running".to_string(),
            phase: "running".to_string(),
            pending: BTreeMap::new(),
            deferred: Vec::new(),
            outbox: Vec::new(),
            dirty: true,
            now,
            seed,
            next_token: 1,
            next_pulse: now,
            next_poll: now,
            started: now,
            rule_hits: BTreeMap::new(),
            model_down_until: 0,
            claims: BTreeMap::new(),
            silent_until: 0,
            tier_reported: String::new(),
            current_action: None,
            brain: crate::brain::Live::default(),
            warden: None,
            auth: crate::authority::Live::default(),
            safety: json!({}),
            machine: json!({}),
            req_valid_until: None,
            live: crate::modules::Live::default(),
            idem_tokens: BTreeMap::new(),
            batch_tokens: BTreeMap::new(),
            audit_tokens: BTreeMap::new(),
            profiles,
            offline_ceiling,
        };
        // A system with an empty or malformed ID does not start its brain
        // module (7.4 rule 1): no scope could be matched against it.
        if core.brain_on()
            && !crate::switch::system_id_ok(core.cfg.card.pointer("/system/id").and_then(Value::as_str).unwrap_or(""))
        {
            return Err("the brain module needs card.system.id, a reverse-DNS system ID".into());
        }
        // An unknown kill switch class is refused, never read as KS-0
        // (HEART Warden 1.0, Section 2).
        if core.brain_on() {
            if let Some(class) = core.cfg.card.pointer("/brain/class") {
                if class.as_str().and_then(crate::profile::class_rank).is_none() {
                    return Err("card.brain.class is KS-0, KS-1, KS-2 or KS-3".into());
                }
            }
        }
        // Named offline envelopes (7.4 rule 19.4): `{name: {target:
        // changeEnvelope}}`. A malformed one is refused at start-up, never
        // read as no limit.
        if let Some(named) = core.cfg.card.pointer("/brain/offline/envelopes") {
            crate::brain::check_offline_envelopes(named)?;
        }
        if let Some(w) = &core.cfg.warden {
            // A Warden without the brain module would gate nothing.
            if !core.brain_on() {
                return Err("[warden] needs the brain module".into());
            }
            if w.cap_lease_ms < core.card_lease_sec().min(crate::brain::CEILING_SEC) * 1000 {
                return Err("the Warden's lease cap is below the brain's maxLeaseSec".into());
            }
        }
        if core.cfg.card.pointer("/brain/restoreNeedsOwner") == Some(&json!(false))
            && core.capabilities().iter().any(|c| c["physical"] == true)
        {
            return Err("brain.restoreNeedsOwner cannot be false on a system with physical capabilities".into());
        }
        core.brain_pin_root();
        let refusals = core.cfg.card.pointer("/limits/brainRefusalsPerHour").and_then(Value::as_u64);
        let lapse = core.profiles.lapse_erase_ms();
        core.warden = core.cfg.warden.clone().map(|mut wc| {
            if let Some(n) = refusals {
                wc.refusals_per_hour = n;
            }
            // A profile's lower `brain.lapseEraseSec` (rule 24).
            wc.lapse_erase_ms = wc.lapse_erase_ms.min(lapse);
            crate::warden::Warden::new(wc)
        });
        let pins = core.brain_pins();
        let system = core.cfg.card.pointer("/system/id").and_then(Value::as_str).unwrap_or("").to_string();
        let facts = core.brain_facts();
        if let Some(w) = core.warden.as_mut() {
            w.provision(pins, &system);
            w.provision_facts(facts);
        }
        core.modules_start()?;
        // One value, one target (API Standard 6.3): what writes a property
        // says so correctly, the allowlist names a property's value only as
        // `property:<name>`, and no config setting is also a property.
        for cap in core.capabilities() {
            core.check_writes(&cap)?;
        }
        for e in &core.cfg.allowlist {
            if let Some(why) = core.allowlist_target_refusal(e["target"].as_str().unwrap_or(""), human_entry(e)) {
                return Err(why);
            }
        }
        if let Some(k) = core.module("config")["settings"]
            .as_object()
            .and_then(|m| m.keys().find(|k| core.customs.get(*k).is_some_and(|d| d["kind"] == "property")))
        {
            return Err(format!("config setting {k} is a property: it is written with PUT /heart/v1/properties/{k}"));
        }
        // A Playbook adopted in the configuration has its own allowlist entry
        // too (Core Standard 7.6, rule 5).
        for i in 0..core.cfg.rules.len() {
            let rule = &core.cfg.rules[i];
            if rule["status"] == "adopted" && rule["_adopted"].get("entry").is_none() {
                let entry = core.playbook_entry(rule).unwrap_or(Value::Null);
                core.cfg.rules[i]["_adopted"]["entry"] = entry;
            }
        }
        core.tier_reported = core.tier().to_string();
        core.record("system.started", "system", "info", None, "HEART Core started");
        Ok(core)
    }

    /// Loads saved state. Anything that was running stays not repeated: it is
    /// marked failed, because the Core cannot know how far it got.
    pub fn restore(&mut self, bytes: &[u8]) -> Result<(), String> {
        let mut st: State = serde_json::from_slice(bytes).map_err(|e| e.to_string())?;
        let at = rfc3339(self.now);
        for action in st.actions.values_mut() {
            let status = action["status"].as_str().unwrap_or("");
            // A pre-approved mission step that has not fired keeps its two
            // approvals; one that was sent is never sent again (13.2 rule 26.9.5).
            if status == "approved" && action["_preapproved"] == true {
                continue;
            }
            if matches!(status, "running" | "approved") {
                action["status"] = json!("failed");
                action["error"] = json!("Interrupted by a restart; not repeated");
                action["updatedAt"] = json!(at);
            }
        }
        st.restarts += 1;
        st.last_restart = Some(at.clone());
        // A key whose request was cut off by the restart is released: its
        // retry runs, as nothing ran before (API Standard 5.5).
        st.idempotency.retain(|_, v| v.get("pending").is_none());
        for run in st.diagnostic_runs.iter_mut() {
            if run["status"] == "running" {
                run["status"] = json!("failed");
                run["findings"] = json!(["Interrupted by a restart"]);
            }
        }
        // An update cut off by a restart is not repeated. One cut off while
        // installing may have left the system changed, which its record says.
        for u in st.updates.iter_mut() {
            let status = u["status"].as_str().unwrap_or("");
            if matches!(status, "queued" | "downloading" | "verifying" | "installing" | "cancelling") {
                let note = if status == "installing" {
                    "Interrupted by a restart while installing: check GET /software"
                } else {
                    "Interrupted by a restart; not repeated"
                };
                u["status"] = json!("failed");
                u["error"] = json!(note);
                u["cancellable"] = json!(false);
                u["finishedAt"] = json!(at);
            }
        }
        self.st = st;
        self.brain_restored();
        self.modules_restored();
        self.dirty = true;
        self.resume_trials();
        self.record("system.restarted", "system", "warning", None, "HEART Core resumed from saved state");
        Ok(())
    }

    /// Serialised state, for the host to store atomically.
    pub fn snapshot(&self) -> Vec<u8> {
        serde_json::to_vec(&self.st).unwrap_or_default()
    }

    /// True once if state changed since the last call.
    pub fn take_dirty(&mut self) -> bool {
        core::mem::take(&mut self.dirty)
    }

    /// Messages produced since the last call, unfiltered.
    pub fn take_outbox(&mut self) -> Vec<Value> {
        core::mem::take(&mut self.outbox)
    }

    /// Effects that no request is waiting for, such as Tending actions.
    pub fn take_effects(&mut self) -> Vec<(u64, Effect)> {
        core::mem::take(&mut self.deferred)
    }

    /// Filters a message for a recipient.
    pub fn view(&self, msg: &Value, clearance: Level) -> Value {
        view_message(&self.table, &self.cfg.card, msg, clearance)
    }

    /// Reports the product's current activity.
    pub fn set_state(&mut self, name: &str) {
        name.clone_into(&mut self.state_name);
    }

    /// Reports the operating phase, such as `maintenance`.
    pub fn set_phase(&mut self, name: &str) {
        name.clone_into(&mut self.phase);
    }

    /// Reports a metric, and checks any rule watching it. A rule's check
    /// fires each time a new sample makes it hold (Core Standard, Section 4.3).
    pub fn vital(&mut self, name: &str, value: f64) {
        self.vitals.insert(name.to_string(), value);
        self.signal(name, value);
    }

    /// One new sample of a signal, from the host feed or from a value the
    /// Core polled itself: it feeds Trials' `expect` and `undoIf`, the
    /// signal's metric, and every Tending rule that watches it.
    pub(crate) fn signal(&mut self, name: &str, value: f64) {
        self.sample(name, value);
        self.metric_point(name, value);
        let rules = self.cfg.rules.clone();
        for rule in &rules {
            let when = &rule["when"];
            let Some(signal) = when["signal"].as_str() else { continue };
            let feature = when["feature"].as_str().unwrap_or("value");
            let observed = if name == crate::trial::vital_name(when) {
                Some(value)
            } else if name == signal && feature != "value" && feature != "overshoot" {
                let window = when["windowSec"].as_u64().unwrap_or(3600) * 1000;
                self.observe(when, self.now.saturating_sub(window))
            } else {
                None
            };
            let limit = when["value"].as_f64().unwrap_or(f64::NAN);
            if observed.is_some_and(|o| crate::trial::holds(when["op"].as_str().unwrap_or(""), o, limit)) {
                self.fire_rule(rule, Some(name));
            }
        }
    }

    /// Sets the address shown in the Card, once the host knows its port.
    pub fn set_endpoint(&mut self, name: &str, value: &str) {
        if !self.cfg.card["endpoints"].is_object() {
            self.cfg.card["endpoints"] = json!({});
        }
        self.cfg.card["endpoints"][name] = json!(value);
    }

    /// Applies one report from the product itself, in the host feed format:
    /// `{"event", "severity", "component", "summary"}`, `{"vital", "value"}`,
    /// `{"state"}`, `{"phase"}` or `{"recovered"}`.
    ///
    /// Only the product may use this. Unlike messages from peers, these
    /// events can trigger Tending rules.
    pub fn host_report(&mut self, report: &Value, now: u64) -> Result<(), String> {
        self.now = now;
        let component = report["component"].as_str();
        if let Some(event) = report["event"].as_str() {
            let valid = event.split('.').count() >= 2
                && event.bytes().all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b"._-".contains(&b));
            let reserved = ["circulation.", "security.", "valve."].iter().any(|p| event.starts_with(p));
            if !valid || reserved {
                return Err(format!("bad event name {event}"));
            }
            let severity = report["severity"].as_str().unwrap_or("info");
            if !matches!(severity, "info" | "warning" | "error" | "critical") {
                return Err("bad severity".to_string());
            }
            let category = if event.starts_with("component.") { "component" } else { "domain" };
            let summary = report["summary"].as_str().unwrap_or(event).chars().take(500).collect::<String>();
            self.record(event, category, severity, component, &summary);
        } else if let Some(name) = report["vital"].as_str() {
            let value = report["value"].as_f64().ok_or("vital needs a number")?;
            self.vital(name, value);
        } else if let Some(state) = report["state"].as_str() {
            self.set_state(state);
        } else if let Some(phase) = report["phase"].as_str() {
            self.set_phase(phase);
        } else if let Some(c) = report["recovered"].as_str() {
            self.recovered(c);
        } else if report.get("log").is_some() {
            self.host_log(report, now)?;
        } else if report.get("platform").is_some() {
            self.set_platform(&report["platform"], now)?;
        } else if let Some(sec) = report.get("sleepSec") {
            // A planned silence (API Standard 5.3): 0 ends it.
            let sec = sec.as_u64().filter(|s| *s <= MAX_SLEEP_SEC).ok_or("sleepSec is 0 to 604800 seconds")?;
            self.plan_silence(sec);
        } else {
            return Err("unknown report".to_string());
        }
        Ok(())
    }

    /// Sets where the system's signing keys are published.
    pub fn set_jwks_uri(&mut self, value: &str) {
        if !self.cfg.card["auth"].is_object() {
            self.cfg.card["auth"] = json!({});
        }
        self.cfg.card["auth"]["jwksUri"] = json!(value);
    }

    /// Adds an event to the Rhythm.
    pub fn record(
        &mut self,
        name: &str,
        category: &str,
        severity: &str,
        component: Option<&str>,
        summary: &str,
    ) -> u64 {
        self.record_with(name, category, severity, component, summary, None)
    }

    /// As [`Core::record`], with `attributes` (private in the privacy table).
    pub fn record_with(
        &mut self,
        name: &str,
        category: &str,
        severity: &str,
        component: Option<&str>,
        summary: &str,
        attributes: Option<Value>,
    ) -> u64 {
        let sequence = self.st.rhythm.next_sequence();
        let mut data =
            json!({"sequence": sequence, "name": name, "category": category, "severity": severity, "summary": summary});
        if let Some(c) = component {
            data["component"] = json!(c);
        }
        if let Some(a) = attributes {
            data["attributes"] = a;
        }
        let msg = self.envelope("heart.rhythm", data);
        self.outbox.push(msg.clone());
        self.st.rhythm.push(severity, msg);
        self.dirty = true;
        self.log_event(name, category, severity, component, summary);
        // Received messages are data. They can never trigger a rule.
        if category != "circulation" {
            self.check_rules(name, component);
        }
        sequence
    }

    fn check_rules(&mut self, event: &str, component: Option<&str>) {
        let rules = self.cfg.rules.clone();
        for rule in &rules {
            let when = &rule["when"];
            if when["event"].as_str() != Some(event) {
                continue;
            }
            if when["component"].as_str().is_some_and(|c| Some(c) != component) {
                continue;
            }
            let id = text(rule, "id");
            let count = when["count"].as_u64().unwrap_or(1) as usize;
            let window = when["windowSec"].as_u64().unwrap_or(3600) * 1000;
            let now = self.now;
            let hits = self.rule_hits.entry(id).or_default();
            hits.retain(|t| now.saturating_sub(*t) <= window);
            hits.push(now);
            if hits.len() > count.max(1) * 2 {
                hits.remove(0);
            }
            if hits.len() >= count {
                hits.clear();
                self.fire_rule(rule, component);
            }
        }
    }

    fn fire_rule(&mut self, rule: &Value, component: Option<&str>) {
        // A rule runs only if it is enabled and adopted (Core Standard, Section 4.3).
        if rule["enabled"] != json!(true) || rule["status"] != "adopted" {
            return;
        }
        let then = &rule["then"];
        let mut alert = None;
        if let Some(code) = then["raise"]["code"].as_str() {
            let severity = then["raise"]["severity"].as_str().unwrap_or("warning");
            alert = self.raise(code, severity, component, then["raise"]["summary"].as_str());
        }
        if let Some(capability) = then["capability"].as_str() {
            if rule["origin"] == "learned" {
                // A learned fix runs as a Trial, with its own undo (Section 7.6).
                self.rule_trial(rule, alert.as_deref());
            } else {
                self.tend(capability, then.get("arguments").cloned().unwrap_or(json!({})), alert.as_deref(), rule);
            }
        }
    }

    /// Raises an Arrhythmia, unless the same one is open. `code`
    /// is a fault code (Part 3, Section 5).
    pub fn raise(
        &mut self,
        code: &str,
        severity: &str,
        component: Option<&str>,
        summary: Option<&str>,
    ) -> Option<String> {
        let muted = self.muted_until(code, component, severity);
        let open = self
            .st
            .arrhythmias
            .values()
            .find(|a| a["code"] == code && a["status"] != "resolved" && a["component"].as_str() == component);
        if let Some(a) = open {
            return Some(text(a, "id"));
        }
        let id = self.uuid();
        let mut data = json!({
            "id": id, "code": code, "severity": severity, "status": "open",
            "detectedAt": rfc3339(self.now),
            "_detectedMs": self.now,
            "summary": summary.unwrap_or(code),
            "explanation": explain(code, component),
            "actions": [],
            "evidence": [self.st.rhythm.next_sequence().saturating_sub(1)],
        });
        if let Some(c) = component {
            data["component"] = json!(c);
        }
        if let Some(until) = muted {
            data["silencedUntil"] = json!(rfc3339(until));
        }
        self.bound_alerts();
        self.st.arrhythmias.insert(id.clone(), data.clone());
        // A silenced or muted alert is listed but not notified (API
        // Standard 5.1, 13.2 rule 22).
        if muted.is_none() {
            let mut data = data;
            strip_internal(&mut data);
            let msg = self.envelope("heart.arrhythmia", data);
            self.outbox.push(msg);
        }
        self.dirty = true;
        // The black box keeps what happened (13.2 rule 27.7).
        if severity == "critical" {
            self.recorder_autofreeze(&format!("critical alert {code}"));
        }
        Some(id)
    }

    /// Until when an alert is not notified: a silence on its code, or a
    /// mute that matches it. `None` when it is notified. Maintenance
    /// changes nothing here: it only unlocks guards (13.2 rule 3.7).
    pub(crate) fn muted_until(&self, code: &str, component: Option<&str>, severity: &str) -> Option<u64> {
        let silence = self.st.silenced.get(code).copied().filter(|until| *until > self.now);
        silence.max(self.mute_until(code, component, severity))
    }

    fn bound_alerts(&mut self) {
        while self.st.arrhythmias.len() >= self.cfg.store_capacity {
            let oldest = self
                .st
                .arrhythmias
                .iter()
                .min_by_key(|(_, a)| {
                    (
                        a["status"] != "resolved",
                        severity_rank(a["severity"].as_str().unwrap_or("")),
                        a["detectedAt"].as_str().unwrap_or("").to_string(),
                    )
                })
                .map(|(k, _)| k.clone());
            match oldest {
                Some(k) => {
                    self.st.arrhythmias.remove(&k);
                }
                None => break,
            }
        }
    }

    /// Resolves open alerts for a component.
    pub fn recovered(&mut self, component: &str) {
        let ids: Vec<String> = self
            .st
            .arrhythmias
            .iter()
            .filter(|(_, a)| a["component"] == component && a["status"] != "resolved")
            .map(|(k, _)| k.clone())
            .collect();
        for id in ids {
            self.resolve_alert(&id);
        }
    }

    pub(crate) fn resolve_alert(&mut self, id: &str) {
        let at = rfc3339(self.now);
        if let Some(a) = self.st.arrhythmias.get_mut(id) {
            a["status"] = json!("resolved");
            a["resolvedAt"] = json!(at);
            let mut data = a.clone();
            strip_internal(&mut data);
            let msg = self.envelope("heart.arrhythmia", data);
            self.outbox.push(msg);
            self.dirty = true;
        }
    }

    /// The Action an effect belongs to, if any.
    pub fn action_for(&self, token: u64) -> Option<&str> {
        match self.pending.get(&token)? {
            Cont::Invoke { action, .. } | Cont::Interlock { action, .. } | Cont::Lifecycle { action, .. } => {
                Some(action)
            }
            Cont::UpdateStart { action, .. }
            | Cont::UpdateDownload { action, .. }
            | Cont::UpdateInstall { action, .. } => Some(action),
            Cont::ApplyConfig { action, .. }
            | Cont::Diagnostic { action, .. }
            | Cont::Rollback { action, .. }
            | Cont::ArtifactPut { action, .. }
            | Cont::ArtifactDelete { action, .. }
            | Cont::Regression { action, .. }
            | Cont::ExportPut { action, .. }
            | Cont::Machine { action, .. } => action.as_deref(),
            _ => None,
        }
    }

    /// Gives the Core time to work. Call at least once a second.
    pub fn tick(&mut self, now: u64) {
        self.now = now;
        // The brain lease ends on time, before anything else this tick (D36).
        self.brain_tick();
        // So does a control lease (13.2 rule 24.8), and an arm window (6.3 rule 6.3).
        self.authority_tick();
        self.hazard_tick();
        self.mission_tick();
        self.oversight_tick();
        let interval = self.pulse_interval_ms();
        if now >= self.next_pulse {
            self.next_pulse = now + interval;
            self.st.pulse_sequence += 1;
            let msg = self.pulse();
            self.outbox.push(msg);
        }
        // Tell a person (HC 2.4(5), (5)(a); Part 3, Section 3.4): every alert
        // the system does not fix without a person goes to the owner's route,
        // whatever its severity and level.
        // An alert a person acknowledged has reached a person; a silenced or
        // muted one is the owner's choice not to be told (13.2 rule 22).
        let after = self.cfg.escalate_after_sec * 1000;
        let at = rfc3339(now);
        let fixes_nothing = self.autonomy().0 <= 2;
        let fixing: BTreeSet<String> = self
            .st
            .actions
            .values()
            .filter(|x| matches!(x["status"].as_str(), Some("approved" | "running" | "cancelling" | "succeeded")))
            .filter(|x| x.pointer("/initiator/kind").and_then(Value::as_str) != Some("human"))
            .filter_map(|x| x["arrhythmiaId"].as_str().map(ToString::to_string))
            .collect();
        // Silenced or muted now: every silence and mute has an end, at most
        // 30 days ahead (alert_patch, mute_check); when it ends, the alert
        // escalates as usual (owner decision 9 Dec 2026).
        let muted_now: BTreeSet<String> = self
            .st
            .arrhythmias
            .iter()
            .filter(|(_, a)| {
                self.muted_until(&text(a, "code"), a["component"].as_str(), a["severity"].as_str().unwrap_or(""))
                    .is_some()
            })
            .map(|(id, _)| id.clone())
            .collect();
        let mut escalated = Vec::new();
        for (id, a) in &mut self.st.arrhythmias {
            let open = matches!(a["status"].as_str(), Some("open" | "tending"));
            let muted = muted_now.contains(id);
            let age = a.get("_detectedMs").and_then(Value::as_u64).map_or_else(
                || {
                    a["_detectedMs"] = json!(now);
                    0
                },
                |t| now.saturating_sub(t),
            );
            if !open || muted {
                continue;
            }
            // Every unfixed alert goes when `escalate_after_sec` has passed:
            // a product sets it no longer than the time to notice on its test
            // sheet, less detection and delivery time, so the alert reaches the
            // route in time; until then a person may acknowledge it or an
            // automatic fix may resolve it.
            if age < after {
                continue;
            }
            let automatic = a["status"] == "tending" && fixing.contains(id);
            let reason = if fixes_nothing {
                "This system fixes nothing on its own at its current level: a person is needed"
            } else if automatic {
                "The automatic fix did not resolve it in time"
            } else {
                "No automatic fix resolved it: a person is needed"
            };
            a["status"] = json!("escalated");
            a["escalation"] = json!({"at": at, "reason": reason});
            if let Some(to) = &self.cfg.escalate_to {
                a["escalation"]["to"] = json!(to);
            }
            escalated.push(a.clone());
        }
        for mut data in escalated {
            strip_internal(&mut data);
            let msg = self.envelope("heart.arrhythmia", data);
            self.outbox.push(msg);
            self.dirty = true;
        }
        self.expire_actions();
        if self.st.maintenance_until.is_some_and(|until| now >= until) {
            self.st.maintenance_until = None;
            self.phase = "running".to_string();
            self.dirty = true;
            self.record("system.lifecycle.maintenance-ended", "system", "info", None, "Maintenance ended by itself");
        }
        self.tick_trials();
        self.tick_manage();
        self.tick_rights();
        self.tick_upkeep();
        let day_old = 86_400_000;
        self.st.idempotency.retain(|_, v| now.saturating_sub(v["at"].as_u64().unwrap_or(0)) <= day_old);
        self.st.silenced.retain(|_, until| *until > now);
        let tier = self.tier().to_string();
        if tier != self.tier_reported {
            let text = format!("Reasoning tier is now {tier}");
            self.tier_reported.clone_from(&tier);
            self.record("ai.tier.changed", "ai", "warning", Some("model-slot"), &text);
        }
        self.poll();
    }

    fn poll(&mut self) {
        if self.now < self.next_poll {
            return;
        }
        let every = self.cfg.card.pointer("/ext/org.heartcore.poll/sec").and_then(Value::as_u64).unwrap_or(5);
        self.next_poll = self.now + every * 1000;
        let names: Vec<String> =
            self.customs.iter().filter(|(_, d)| d["kind"] == "property").map(|(k, _)| k.clone()).collect();
        for name in names {
            if let Some(native) = self.customs[&name].get("native").cloned() {
                let token = self.token(Cont::Poll { name });
                self.deferred.push((token, Effect::Native { native }));
            }
        }
    }

    fn expire_actions(&mut self) {
        let now = self.now;
        let ids: Vec<String> = self
            .st
            .actions
            .iter()
            .filter(|(_, a)| a["status"] == "awaiting-approval" && now >= a["_expiresMs"].as_u64().unwrap_or(u64::MAX))
            .map(|(k, _)| k.clone())
            .collect();
        for id in ids {
            if let Some(a) = self.st.actions.get(&id).cloned() {
                self.oversight_expired(&a);
            }
            self.set_action(&id, "expired", None);
        }
    }

    pub(crate) fn pulse_interval_ms(&self) -> u64 {
        self.cfg.card.pointer("/pulse/intervalSec").and_then(Value::as_u64).unwrap_or(60) * 1000
    }

    /// The highest tier working now.
    pub fn tier(&self) -> &str {
        if self.cfg.model
            && self.now >= self.model_down_until
            && !(self.brain_on() && self.brain_state() == "brainless")
        {
            &self.cfg.model_tier
        } else {
            "recall"
        }
    }

    pub(crate) fn reasoning(&self) -> &str {
        match self.tier() {
            "cloud" => "cloud",
            "local" => "local",
            _ => "rules-only",
        }
    }

    /// Current status, derived from open alerts.
    pub fn status(&self) -> &'static str {
        let worst = self
            .st
            .arrhythmias
            .values()
            .filter(|a| a["status"] != "resolved")
            .map(|a| severity_rank(a["severity"].as_str().unwrap_or("")))
            .max();
        match worst {
            None | Some(0) => "healthy",
            Some(3) => "failing",
            Some(_) => "degraded",
        }
    }

    pub(crate) fn pulse(&mut self) -> Value {
        let open = self.st.arrhythmias.values().filter(|a| a["status"] != "resolved").count();
        // The id of the most recent Action, or null (pulse.schema.json).
        let last_action = self.st.action_order.back().filter(|id| self.st.actions.contains_key(*id)).cloned();
        let mut system = self.cfg.card["system"].clone();
        system["instance"] = json!(self.cfg.instance);
        let (provider, model) = self
            .pin_for("explain")
            .map_or((String::new(), String::new()), |p| (text(&p, "provider"), text(&p, "model")));
        let mut ai = json!({"reasoning": self.reasoning(), "callsToday": self.st.calls_today,
            "costUsdToday": self.st.spent_usd});
        if let Some(b) = self.daily_budget() {
            ai["budgetUsdToday"] = json!(b);
        }
        if !provider.is_empty() {
            ai["provider"] = json!(provider);
            ai["model"] = json!(model);
        }
        let vitals = json!({"uptimeSec": (self.now - self.started.min(self.now)) / 1000});
        // The last event anyone may see: not a tool-call record or an
        // oversight summary (HC 16.15.2(6)(a), HC 19.12(2)(a)).
        let last = self
            .st
            .rhythm
            .after(self.st.rhythm.next_sequence().checked_sub(65), 64)
            .0
            .into_iter()
            .rev()
            .find(|m| crate::api::event_floor(m) == Level::Public)
            .map(|m| text(&m["data"], "name"));
        let mut rec = json!({"state": self.state_name, "vitals": vitals});
        if let Some(name) = last {
            rec["lastEvent"] = json!(name);
        }
        let mut data = json!({
            "system": system, "status": self.status(), "sequence": self.st.pulse_sequence,
            "intervalSec": self.pulse_interval_ms() / 1000,
            "reconnaissance": rec, "ai": ai,
            "tending": {"openIssues": open, "lastAction": last_action},
            "evolving": {"heartVersion": env_version()},
        });
        if let Some(until) = self.muted_until_any() {
            data["tending"]["mutedUntil"] = json!(rfc3339(until));
        }
        // A planned silence, counted from now so no clock but the reader's matters (5.3).
        if self.silent_until > self.now {
            data["sleepSec"] = json!((self.silent_until - self.now).div_ceil(1000).min(MAX_SLEEP_SEC));
        }
        // The current Autonomy Level (Part 2, Section 7), always present at Full.
        let (current, limited_by) = self.autonomy();
        data["autonomy"] = json!({"max": self.st.max, "current": current});
        if let Some(why) = limited_by {
            data["autonomy"]["limitedBy"] = json!(why);
        }
        for (name, value) in &self.vitals {
            match name.as_str() {
                "errorRate" | "latencyMsP95" | "cpuUtilization" | "memoryUtilization" => {
                    data["reconnaissance"]["vitals"][name] = json!(value);
                }
                _ => {}
            }
        }
        self.envelope("heart.pulse", data)
    }

    /// A message from this system, with its privacy level worked out from its
    /// content, for a host that answers some operations itself (the Gateway).
    pub fn message(&mut self, kind: &str, data: Value, now: u64) -> Value {
        self.now = now;
        self.envelope(kind, data)
    }

    /// Says the system will send no Pulse for up to `sec` seconds from now:
    /// a planned silence, such as a sleep (API Standard 5.3). The Pulse then
    /// carries `sleepSec`, and consumers do not raise a Flatline before it
    /// ends. 0 ends it. At most 7 days.
    pub fn plan_silence(&mut self, sec: u64) {
        self.silent_until = if sec == 0 { 0 } else { self.now + sec.min(MAX_SLEEP_SEC) * 1000 };
    }

    /// True when the wall clock is not synchronised (API Standard 7.4 rule
    /// 17): the host said no trusted source set it since start (module
    /// `platform`), or it reads earlier than the firmware's build time.
    /// Messages then carry `hearttimesynced: false` (API Standard 3.1). A
    /// host that does not say takes the build-time test alone (the rule's
    /// fallback).
    pub(crate) fn clock_unsynced(&self) -> bool {
        let reported = &self.live.platform["clock"]["synced"];
        let reported = if reported.is_boolean() { reported } else { &self.cfg.modules["platform"]["clock"]["synced"] };
        reported == &json!(false) || self.now < self.cfg.firmware_built_ms
    }

    pub(crate) fn envelope(&mut self, kind: &str, data: Value) -> Value {
        let id = self.uuid();
        let system = self.cfg.card["system"]["id"].as_str().unwrap_or("org.example.unknown");
        let short = kind.strip_prefix("heart.").unwrap_or(kind);
        let mut msg = json!({
            "specversion": "1.0", "id": id,
            "source": format!("/heart/{system}/{}", self.cfg.instance),
            "type": kind, "time": rfc3339(self.now),
            "datacontenttype": "application/json",
            "dataschema": format!("https://heartcortex.ai/schemas/1.1/{short}.schema.json"),
            "heartversion": "1.0", "heartprivacy": "public", "data": data,
        });
        if self.clock_unsynced() {
            msg["hearttimesynced"] = json!(false);
        }
        let level = privacy::highest_level(&self.table, &msg);
        msg["heartprivacy"] = json!(level.as_str());
        msg
    }

    /// The host's secret seed, for keys derived from it.
    pub(crate) fn seed_bytes(&self) -> [u8; 32] {
        self.seed
    }

    /// 32 unpredictable bytes, derived from the host's secret seed.
    pub(crate) fn random_bytes(&mut self) -> [u8; 32] {
        self.st.random_counter += 1;
        let mut hash = Sha256::new();
        hash.update(b"heart-random-bytes");
        hash.update(self.seed);
        hash.update(self.st.random_counter.to_le_bytes());
        hash.finalize().into()
    }

    /// A keyed digest of a value, so a record can name it without holding
    /// it: SHA-256 over the host's secret seed, a label and the value.
    pub(crate) fn keyed_digest(&self, label: &str, value: &str) -> String {
        let mut hash = Sha256::new();
        hash.update(b"heart-keyed-digest");
        hash.update(self.seed);
        hash.update(label.as_bytes());
        hash.update([0x1f]);
        hash.update(value.as_bytes());
        hash.finalize().iter().map(|b| format!("{b:02x}")).collect()
    }

    pub(crate) fn uuid(&mut self) -> String {
        self.st.random_counter += 1;
        let mut hash = Sha256::new();
        hash.update(self.seed);
        hash.update(self.st.random_counter.to_le_bytes());
        let d = hash.finalize();
        let mut b = [0u8; 16];
        b.copy_from_slice(&d[..16]);
        b[6] = (b[6] & 0x0f) | 0x40;
        b[8] = (b[8] & 0x3f) | 0x80;
        let h = |r: core::ops::Range<usize>| b[r].iter().map(|x| format!("{x:02x}")).collect::<String>();
        format!("{}-{}-{}-{}-{}", h(0..4), h(4..6), h(6..8), h(8..10), h(10..16))
    }

    pub(crate) fn token(&mut self, cont: Cont) -> u64 {
        let token = self.next_token;
        self.next_token += 1;
        self.pending.insert(token, cont);
        token
    }

    /// Records what is about to leave the system, returning the receipt ID
    /// and the salt that must travel with the data (API Standard 4.5).
    pub fn receipt(
        &mut self,
        kind: &str,
        name: &str,
        level: Level,
        purpose: &str,
        payload: &[u8],
        transforms: Value,
    ) -> (String, String) {
        let id = self.uuid();
        // A salted commitment: without the salt, which goes only to the
        // recipient, nobody can guess a short value from the receipt.
        let salt = self.random_bytes();
        let mut hash = Sha256::new();
        hash.update(salt);
        hash.update(payload);
        let sha: String = hash.finalize().iter().map(|b| format!("{b:02x}")).collect();
        let data = json!({
            "id": id, "recipient": {"kind": kind, "name": name},
            "highestLevelSent": if level > Level::Private { "private" } else { level.as_str() },
            "purpose": purpose, "bytesSent": payload.len(), "contentSha256": sha,
            "commitment": "sha256-salted", "transforms": transforms, "blocked": false,
        });
        let msg = self.envelope("heart.receipt", data);
        self.st.receipts.push("info", msg.clone());
        self.outbox.push(msg);
        self.dirty = true;
        (id, b64url(&salt))
    }

    /// Everything the Core can be asked for on this system.
    pub(crate) fn system_map(&self) -> Vec<Entry> {
        let mut map: Vec<Entry> = self
            .index
            .iter()
            .filter(|o| {
                crate::api::implemented(&o.id)
                    && self.offers(&o.feature_set)
                    && !crate::recall::NOT_SERVED.contains(&o.id.as_str())
            })
            .map(|o| {
                let mut texts = vec![o.summary.clone()];
                texts.extend(o.phrases.iter().cloned());
                Entry { name: o.id.clone(), texts }
            })
            .collect();
        for cap in self.capabilities() {
            map.push(Entry { name: text(&cap, "name"), texts: vec![text(&cap, "title"), text(&cap, "description")] });
        }
        for (name, def) in &self.customs {
            if def["kind"] == "property" {
                map.push(Entry { name: name.clone(), texts: vec![text(def, "title"), text(def, "description")] });
            }
        }
        map
    }

    /// Capabilities from the Card and from custom definitions.
    pub(crate) fn capabilities(&self) -> Vec<Value> {
        let mut all: Vec<Value> = self.cfg.card["capabilities"].as_array().cloned().unwrap_or_default();
        for def in self.customs.values().filter(|d| d["kind"] == "command") {
            let mut cap = def.clone();
            if let Value::Object(map) = &mut cap {
                map.remove("native");
                map.remove("kind");
                map.insert("kind".to_string(), json!("custom"));
            }
            all.push(cap);
        }
        all
    }

    /// The property a capability declares it writes (API Standard 6.3, "One
    /// value, one target"), if any.
    pub(crate) fn writes_of(&self, capability: &str) -> Option<String> {
        if let Some(def) = self.customs.get(capability).filter(|d| d["kind"] == "command") {
            return def["writes"].as_str().map(ToString::to_string);
        }
        self.cfg.card["capabilities"]
            .as_array()?
            .iter()
            .find(|c| c["name"] == capability)
            .and_then(|c| c["writes"].as_str().map(ToString::to_string))
    }

    /// The one target a change is gated, allowlisted and remembered under:
    /// `property:<name>` for a capability that writes a property, otherwise
    /// the capability's own name.
    pub(crate) fn value_target(&self, capability: &str) -> String {
        self.writes_of(capability).map_or_else(|| capability.to_string(), |p| property_target(&p))
    }

    /// True if a property's writes are physical: the property, or any
    /// capability that writes it, says so. Physical stays physical by every route.
    pub(crate) fn property_physical(&self, name: &str) -> bool {
        self.customs.get(name).is_some_and(|d| d["kind"] == "property" && d["physical"] == json!(true))
            || self.capabilities().iter().any(|c| c["writes"] == name && c["physical"] == json!(true))
    }

    /// True if invoking `cap` is physical: the capability, or the property it writes.
    pub(crate) fn cap_physical(&self, cap: &Value) -> bool {
        cap["physical"] == json!(true) || cap["writes"].as_str().is_some_and(|p| self.property_physical(p))
    }

    /// Why an allowlist target may not be used, if it may not: a property's
    /// value is named only as `property:<name>`, and never when its writes
    /// are physical (API Standard 6.3).
    /// `human` is true for the owner's human envelope (API Standard 6.3),
    /// which may name a physical property.
    pub(crate) fn allowlist_target_refusal(&self, target: &str, human: bool) -> Option<String> {
        if let Some(name) = target.strip_prefix("PUT /heart/v1/properties/") {
            return Some(format!("A property's value is named property:{name}"));
        }
        if let Some(p) = self.writes_of(target) {
            return Some(format!("{target} writes {p}: name it property:{p}"));
        }
        match target.strip_prefix("property:") {
            Some(name) if !human && self.property_physical(name) => {
                Some("Only a human envelope covers a physical property".to_string())
            }
            _ => None,
        }
    }

    /// Checks a capability that declares `writes` (API Standard 6.3): it names
    /// a writable property, takes the one argument `value`, and its risk is `write`.
    pub(crate) fn check_writes(&self, cap: &Value) -> Result<(), String> {
        let Some(prop) = cap.get("writes") else { return Ok(()) };
        let name = cap["name"].as_str().unwrap_or("");
        let Some(prop) = prop.as_str() else { return Err(format!("{name}: writes is a property name")) };
        if !self.customs.get(prop).is_some_and(|d| d["kind"] == "property" && d["writable"] == json!(true)) {
            return Err(format!("{name}: writes names {prop}, which is not a writable property of this system"));
        }
        if cap["risk"] != "write" {
            return Err(format!("{name}: a capability that writes a property has risk write"));
        }
        let input = &cap["inputSchema"];
        let one = input["properties"].as_object().is_some_and(|p| p.len() == 1 && p.contains_key("value"));
        if !one || input["required"] != json!(["value"]) || input["additionalProperties"] != json!(false) {
            return Err(format!("{name}: a capability that writes a property takes the one argument value"));
        }
        Ok(())
    }
}

/// The allowlist target of a property's value (API Standard 6.3).
pub(crate) fn property_target(name: &str) -> String {
    format!("property:{name}")
}

/// The operation every route to a property's value is gated and digested
/// as: `PUT /heart/v1/properties/{name}`, the name percent-encoded as one
/// path segment (API Standard 13.2 rule 10).
pub(crate) fn property_operation(name: &str) -> String {
    let mut seg = String::new();
    for b in name.bytes() {
        if b.is_ascii_alphanumeric() || matches!(b, b'-' | b'.' | b'_' | b'~') {
            seg.push(b as char);
        } else {
            seg.push_str(&format!("%{b:02X}"));
        }
    }
    format!("PUT /heart/v1/properties/{seg}")
}

/// Filters a message for a recipient, applying the owner's classifications
/// from a Card and removing capabilities above the recipient's clearance.
pub fn view_message(table: &Value, card: &Value, msg: &Value, clearance: Level) -> Value {
    view_message_with(table, card, msg, clearance, &[])
}

/// As [`view_message`], with further levels for fields of this one message,
/// such as a setting's own privacy. They can only raise a level.
pub(crate) fn view_message_with(
    table: &Value,
    card: &Value,
    msg: &Value,
    clearance: Level,
    more: &[(String, Level)],
) -> Value {
    let kind = msg["type"].as_str().unwrap_or("").strip_prefix("heart.").unwrap_or("");

    let mut extra: Vec<(&str, Level)> = more.iter().map(|(p, l)| (p.as_str(), *l)).collect();
    if let Some(rows) = card.pointer("/valve/classifications").and_then(Value::as_array) {
        for row in rows {
            if let (Some(path), Some(level)) = (row["path"].as_str(), row["level"].as_str().and_then(Level::parse)) {
                if let Some((message, pointer)) = path.split_once(':') {
                    if message == kind {
                        extra.push((pointer, level));
                    }
                }
            }
        }
    }
    let mut view = privacy::filter(table, msg, clearance, &extra);
    if msg["type"] == "heart.card" {
        // get_mut, not indexing: indexing would add `capabilities: null` to a Card without them.
        if let Some(items) = view.get_mut("data").and_then(|d| d.get_mut("capabilities")).and_then(Value::as_array_mut)
        {
            let before = items.len();
            items.retain(|c| c["privacy"].as_str().and_then(Level::parse).unwrap_or(Level::Private) <= clearance);
            if items.len() != before {
                view["heartredacted"] = json!(true);
            }
        }
    }
    view
}

/// A Card's Feature Set (API Standard 2): `featureSet`, or its read alias
/// `level` in a Card that has only that, or `basic` when neither is there.
pub fn feature_set(card: &Value) -> &str {
    card["featureSet"].as_str().or_else(|| card["level"].as_str()).unwrap_or("basic")
}

/// The Card the Core serves says `featureSet`, even if its configuration
/// wrote the read alias `level`.
fn normalize_card(card: &mut Value) {
    if let Some(map) = card.as_object_mut() {
        if let Some(l) = map.remove("level") {
            map.entry("featureSet").or_insert(l);
        }
    }
}

pub(crate) fn strip_internal(v: &mut Value) {
    if let Value::Object(map) = v {
        map.retain(|k, _| !k.starts_with('_'));
    }
}

pub(crate) fn text(v: &Value, key: &str) -> String {
    v[key].as_str().unwrap_or("").to_string()
}

fn env_version() -> &'static str {
    env!("CARGO_PKG_VERSION")
}

/// True if `code` is a well-formed fault code: `area.problem`, a profile
/// code or a reverse-DNS product code (arrhythmia.schema.json).
pub(crate) fn valid_code(code: &str) -> bool {
    let mut parts = code.split('.');
    let first = parts.next().unwrap_or("");
    let rest: Vec<&str> = parts.collect();
    let word = |s: &str, hyphen: bool| {
        !s.is_empty() && s.bytes().all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || (hyphen && b == b'-'))
    };
    code.len() <= 200 && word(first, false) && !rest.is_empty() && rest.iter().all(|p| word(p, true))
}

fn explain(code: &str, component: Option<&str>) -> String {
    let what = component.unwrap_or("the system");
    match code {
        "connectivity.dependency-unreachable" => format!(
            "Something {what} depends on has stopped responding. Features that need it may not work until it returns."
        ),
        "software.error-spike" => format!("Errors in {what} have risen above the normal level."),
        "performance.slow" => format!("{what} is responding more slowly than usual."),
        "performance.memory-exhausted" | "storage.full" => format!("{what} is running out of a resource it needs."),
        "ai.budget-near-limit" | "ai.cost-spike" => {
            "AI spending has reached the warning level for today. Calls stop if the budget runs out.".to_string()
        }
        "security.anomaly" => {
            format!("Something unusual was detected in {what}. Treat it as a security event until checked.")
        }
        "ai.provider-unavailable" => "No AI model can be reached. The system keeps running on its rules.".to_string(),
        "system.flatline" => format!("No Pulse has arrived from {what} for three intervals."),
        "system.undo-failed" => {
            "A change the HEART made could not be undone, so the system is left changed. A person must look."
                .to_string()
        }
        _ => format!("An abnormal condition ({code}) was detected in {what}."),
    }
}

/// Unpadded base64url, as used for salts and digests in HEART messages.
/// True for an allowlist entry that is a human envelope: its initiators are
/// exactly `["human"]` (API Standard 6.3).
pub(crate) fn human_entry(e: &Value) -> bool {
    e["initiators"] == json!(["human"])
}

pub(crate) fn b64url(bytes: &[u8]) -> String {
    const ABC: &[u8; 64] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";
    let mut out = String::with_capacity(bytes.len() * 4 / 3 + 2);
    for chunk in bytes.chunks(3) {
        let n = chunk.iter().enumerate().fold(0u32, |acc, (i, b)| acc | (u32::from(*b) << (16 - 8 * i)));
        let take = chunk.len() + 1;
        for k in 0..take {
            out.push(ABC[((n >> (18 - 6 * k)) & 63) as usize] as char);
        }
    }
    out
}

/// What a person approved when adopting a Playbook: exactly the capability
/// it names, and a physical one only if the rule says so (API Standard 6.3).
pub(crate) fn adoption(rule: &Value, by: &str, at: &str) -> Value {
    let capabilities: Vec<Value> = rule["then"]["capability"].as_str().map(|c| json!(c)).into_iter().collect();
    json!({"by": by, "at": at, "capabilities": capabilities, "physical": rule["adoptedPhysical"] == json!(true)})
}

/// Reads an allowlist entry. A bare string is an entry for `rule` only.
pub(crate) fn normalize_allow(entry: &Value) -> Value {
    match entry.as_str() {
        Some(target) => json!({"target": target, "initiators": ["rule"]}),
        None => entry.clone(),
    }
}

/// Brings a rule written in the older form into the form of `rule.schema.json`
/// (Core Standard, Section 4.3): `{"vital", "above"|"below"}` becomes a check,
/// `withinSec` on an event trigger becomes `windowSec`, a `raise` string
/// becomes `{"code", "severity", "summary"}`, and `physical: true` becomes
/// `adoptedPhysical`. A rule with no status is `proposed`.
pub(crate) fn normalize_rule(rule: &mut Value) {
    if !rule.is_object() {
        return;
    }
    let when = rule["when"].clone();
    if let Some(vital) = when["vital"].as_str() {
        let (signal, feature) = match vital.rsplit_once('.') {
            Some((s, f)) if crate::trial::FEATURES.contains(&f) => (s.to_string(), f.to_string()),
            _ => (vital.to_string(), "value".to_string()),
        };
        let (op, value) = match (when["above"].as_f64(), when["below"].as_f64()) {
            (Some(a), _) => (">", a),
            (None, Some(b)) => ("<", b),
            _ => (">", f64::INFINITY),
        };
        let mut check = json!({"signal": signal, "op": op, "value": value});
        if feature != "value" {
            check["feature"] = json!(feature);
        }
        rule["when"] = check;
    } else if when["event"].is_string() {
        if let Some(w) = when.get("withinSec").cloned() {
            rule["when"]["windowSec"] = w;
            if let Some(m) = rule["when"].as_object_mut() {
                m.remove("withinSec");
            }
        }
    }
    if let Some(code) = rule["then"]["raise"].as_str().map(ToString::to_string) {
        let mut raise = json!({"code": code, "severity": rule["then"]["severity"].as_str().unwrap_or("warning")});
        if let Some(summary) = rule["then"]["summary"].as_str() {
            raise["summary"] = json!(summary);
        }
        if let Some(t) = rule["then"].as_object_mut() {
            t.remove("severity");
            t.remove("summary");
        }
        rule["then"]["raise"] = raise;
    }
    if let Some(m) = rule.as_object_mut() {
        if m.remove("physical") == Some(json!(true)) {
            m.insert("adoptedPhysical".to_string(), json!(true));
        }
        m.entry("status").or_insert(json!("proposed"));
    }
}

fn full_ceiling() -> u8 {
    5
}
