//! Configuration file.
use serde::Deserialize;
use std::path::{Path, PathBuf};

/// The standard HEART port.
pub const HEART_PORT: u16 = 43278;

#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Config {
    pub system: System,
    #[serde(default)]
    pub server: Server,
    #[serde(default)]
    pub auth: Auth,
    pub storage: Storage,
    #[serde(default)]
    pub core: CoreSettings,
    #[serde(default)]
    pub model: Option<Model>,
    #[serde(default)]
    pub webhooks: Webhooks,
    #[serde(default)]
    pub supervisor: Supervisor,
    #[serde(default)]
    pub uplink: Option<Uplink>,
    #[serde(default)]
    pub identity: Identity,
    /// `[access]`: who may call the system, by role, and the client
    /// certificates they call with (module `access`). Offered only when set.
    #[serde(default)]
    pub access: Option<AccessSettings>,
    /// `[mutes]`: quiet for a work period (module `mutes`). Offered only when set.
    #[serde(default)]
    pub mutes: Option<MutesSettings>,
    /// `[monitoring]`: the HEART Hub this device reports to, and its pinned
    /// site key (module `monitoring`). Offered only when set.
    #[serde(default)]
    pub monitoring: Option<MonitoringSettings>,
    /// Passkeys of people who may approve (API Standard 6.3).
    #[serde(default)]
    pub presence: Option<PresenceSettings>,
    /// `[button]`: the device's own presence button (API Standard 6.3,
    /// method `device-button`). Offered only when set.
    #[serde(default)]
    pub button: Option<ButtonSettings>,
    /// How each lifecycle operation is carried out (API Standard 13.2 rule 3).
    /// Only the operations named here are offered, and the Card lists them.
    #[serde(default)]
    pub lifecycle: std::collections::BTreeMap<String, LifecycleAction>,
    /// The brain switch (API Standard 7.4): the one Command Center this
    /// system gets its brain from. With it, model calls go through the
    /// Command Center and no model keys are on the device.
    #[serde(default)]
    pub brain: Option<BrainSettings>,
    /// `[warden]`: a software Warden that holds the AI's power (HEART
    /// Warden 1.0), for kill switch classes KS-1 to KS-3.
    #[serde(default)]
    pub warden: Option<WardenSettings>,
    /// `[authority]`: one control holder for a machine that moves (API
    /// Standard 13.2 rule 24). Offered only when set.
    #[serde(default)]
    pub authority: Option<AuthoritySettings>,
    /// `[safety]`: the machine's safety system and stop requests (API
    /// Standard 13.2 rule 25). Offered only when set.
    #[serde(default)]
    pub safety: Option<SafetySettings>,
    /// `[mission]`: plans approved once and carried out by the machine (API
    /// Standard 13.2 rule 26). Offered only when set.
    #[serde(default)]
    pub mission: Option<MissionSettings>,
    /// `[machine]`: the machine modules (API Standard 13.2 rule 27).
    #[serde(default)]
    pub machine: Option<MachineSettings>,
    /// `[mcp]`: the MCP server at `/heart/v1/mcp` (HEART Agents 1.1, Section 15).
    #[serde(default)]
    pub mcp: McpSettings,
    /// `[inventory]`: the system's parts and the outside services it relies
    /// on (module `inventory`). Offered only when set.
    #[serde(default)]
    pub inventory: Option<InventorySettings>,
    /// `[config]`: the product's own settings, with their ranges and
    /// privacy, kept with their history (module `config`).
    #[serde(default)]
    pub config: Option<ConfigSettings>,
    /// `[telemetry]`: metrics from vitals and properties, and logs (module
    /// `telemetry`).
    #[serde(default)]
    pub telemetry: Option<TelemetrySettings>,
    /// `[diagnostics]`: named self-tests and support bundles (module
    /// `diagnostics`).
    #[serde(default)]
    pub diagnostics: Option<DiagnosticsSettings>,
    /// `[software]`: installed packages, the SBOM, and signed updates
    /// (module `software`).
    #[serde(default)]
    pub software: Option<SoftwareSettings>,
    /// `[artifacts]`: a bounded file store (module `artifacts`).
    #[serde(default)]
    pub artifacts: Option<ArtifactSettings>,
    /// `[schedules]`: operations to run later, and maintenance windows
    /// (module `schedules`).
    #[serde(default)]
    pub schedules: Option<ScheduleSettings>,
    /// `[privacy]`: the Valve policy, consents, and a person's rights of
    /// access and erasure (module `privacy`).
    #[serde(default)]
    pub privacy: Option<PrivacySettings>,
    /// `[ai]`: the AI policy and model use per day (module `ai`).
    #[serde(default)]
    pub ai: Option<AiSettings>,
    /// `[memory]`: what the system remembers (module `memory`).
    #[serde(default)]
    pub memory: Option<MemorySettings>,
    /// `[evolving]`: model pins with a regression suite, lessons and
    /// feedback (module `evolving`).
    #[serde(default)]
    pub evolving: Option<EvolvingSettings>,
    /// `[security]`: the security summary, attestation, identity key
    /// rotation and the audit log (module `security`).
    #[serde(default)]
    pub security: Option<SecuritySettings>,
    /// `[platform]`: hardware, operating system, power, network and clock
    /// (module `platform`).
    #[serde(default)]
    pub platform: Option<PlatformSettings>,
    /// `[provisioning]`: claiming with the code that came with the device,
    /// and transfer to a new owner (module `provisioning`).
    #[serde(default)]
    pub provisioning: Option<ProvisioningSettings>,
    /// `[peers]`: the systems this one trusts, and how far (module `peers`).
    #[serde(default)]
    pub peers: Option<PeerSettings>,
    /// `[batch]`: several operations in one call (module `batch`).
    #[serde(default)]
    pub batch: Option<BatchSettings>,
    /// `[native]`: raw protocol requests for an engineer (module `native`).
    /// Off unless set.
    #[serde(default)]
    pub native: Option<NativeSettings>,
    /// `[reasoning_gateway]`: serve `POST /heart/v1/reason` in front of
    /// model providers whose keys only this daemon holds (API Standard 7.2).
    #[serde(default)]
    pub reasoning_gateway: Option<ReasoningGatewaySettings>,
}

/// `[security]`.
#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct SecuritySettings {
    /// Audit entries kept (at most 100000).
    #[serde(default = "default_audit_capacity")]
    pub audit_capacity: u64,
    /// Whether the device booted with secure boot, if known.
    #[serde(default)]
    pub secure_boot: Option<bool>,
    /// When the TLS certificate expires (RFC 3339), if it should be shown.
    #[serde(default)]
    pub certificate_expires_at: Option<String>,
}

fn default_audit_capacity() -> u64 {
    1000
}

/// `[platform]`. What is not given is left out, except `os`, which is read
/// from `/etc/os-release`.
#[derive(Debug, Default, Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct PlatformSettings {
    pub model: Option<String>,
    pub cpu: Option<String>,
    /// Read from `/proc/meminfo` when not given.
    pub memory_bytes: Option<u64>,
    /// Private: shown only to callers with private clearance.
    pub serial: Option<String>,
    pub os: Option<String>,
    /// `mains`, `battery`, `solar`, `poe` or `other`.
    pub power_source: Option<String>,
    pub network_kind: Option<String>,
    /// The time source, such as `ntp` or `gnss`.
    pub clock_source: Option<String>,
    /// A file whose existence means the clock is synchronised, such as
    /// `/run/systemd/timesync/synchronized`. Checked every minute.
    pub clock_synced_file: Option<PathBuf>,
}

/// `[access]`.
#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct AccessSettings {
    /// Most grants kept (at most 10000).
    #[serde(default = "default_max_grants")]
    pub max_grants: u64,
}

fn default_max_grants() -> u64 {
    100
}

/// `[mutes]`.
#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct MutesSettings {
    /// Most mutes in force at once (16 to 1000).
    #[serde(default = "default_max_mutes")]
    pub max_mutes: u64,
}

fn default_max_mutes() -> u64 {
    32
}

/// `[monitoring]`.
#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct MonitoringSettings {
    /// The HEART Hub this device reports to, such as `https://heartcortex.ai`.
    #[serde(default)]
    pub url: Option<String>,
    /// The site key already pinned there (base64url Ed25519). Missing: it
    /// is pinned at the first hello.
    #[serde(default)]
    pub site_key: Option<String>,
}

/// `[provisioning]`.
#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct ProvisioningSettings {
    /// The claim code that came with the device, readable only by heartd.
    /// After a claim or transfer heartd writes the new code here, mode 0600.
    pub claim_code_file: PathBuf,
    /// Wrong codes before claims stop (at most 20).
    #[serde(default = "default_claim_attempts")]
    pub max_attempts: u64,
    /// How long claims stop after that, in seconds (60 to 86400).
    #[serde(default = "default_claim_lock")]
    pub lock_sec: u64,
    /// Accept a claim only through the local interface (loopback or the Unix socket).
    #[serde(default)]
    pub local_only: bool,
}

fn default_claim_attempts() -> u64 {
    5
}

fn default_claim_lock() -> u64 {
    3600
}

/// `[peers]`.
#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct PeerSettings {
    /// Peers kept (at most 10000).
    #[serde(default = "default_peers")]
    pub max: u64,
}

fn default_peers() -> u64 {
    100
}

/// `[batch]`.
#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct BatchSettings {
    /// Requests in one batch (at most 100).
    #[serde(default = "default_batch")]
    pub max_items: u64,
}

fn default_batch() -> u64 {
    100
}

/// `[native]`.
#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct NativeSettings {
    /// Protocols open to passthrough. heartd has `modbus-tcp`; `process` is never open.
    pub protocols: Vec<String>,
    /// Targets open to passthrough, such as `tcp:127.0.0.1:502:1`.
    pub targets: Vec<String>,
    /// Let passthrough write. Off: it only reads.
    #[serde(default)]
    pub allow_writes: bool,
    /// Addresses passthrough never writes, beside those a custom
    /// definition marks physical or guards.
    #[serde(default)]
    pub protected: Vec<ProtectedAddress>,
    /// A request's longest time limit, in ms (at most 30000).
    #[serde(default = "default_native_timeout")]
    pub timeout_ms: u64,
    /// Largest request, in bytes (at most 65536).
    #[serde(default = "default_native_bytes")]
    pub max_request_bytes: u64,
}

#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct ProtectedAddress {
    pub target: String,
    #[serde(default)]
    pub register: Option<u64>,
}

fn default_native_timeout() -> u64 {
    2000
}

fn default_native_bytes() -> u64 {
    4096
}

/// `[reasoning_gateway]`.
#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct ReasoningGatewaySettings {
    /// Context above this level is refused with `valve-blocked`.
    #[serde(default = "default_ceiling")]
    pub ceiling: String,
    /// Each caller's budget per UTC day, in US dollars.
    #[serde(default)]
    pub daily_budget_usd: Option<f64>,
    /// The most one call may cost.
    #[serde(default)]
    pub max_call_usd: Option<f64>,
    /// Output tokens one call may ask for (at most 32768).
    #[serde(default = "default_reason_tokens")]
    pub max_output_tokens: u64,
    /// `[[reasoning_gateway.upstreams]]`, tried in order.
    pub upstreams: Vec<Upstream>,
}

fn default_ceiling() -> String {
    "internal".to_string()
}

fn default_reason_tokens() -> u64 {
    1024
}

/// One model provider behind the Reasoning Gateway.
#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Upstream {
    pub name: String,
    pub provider: String,
    pub model: String,
    /// `openai` (an OpenAI-compatible `/chat/completions`) or `anthropic`
    /// (the Messages API, `/v1/messages`).
    pub api: String,
    /// Such as `https://api.openai.com/v1` or `https://api.anthropic.com`.
    pub base_url: String,
    /// Environment variable holding the key. The key is never logged or returned.
    #[serde(default)]
    pub api_key_env: Option<String>,
    /// Or a file holding it, readable only by heartd.
    #[serde(default)]
    pub api_key_file: Option<PathBuf>,
    #[serde(default)]
    pub region: Option<String>,
    #[serde(default)]
    pub input_usd_per_mtok: f64,
    #[serde(default)]
    pub output_usd_per_mtok: f64,
    #[serde(default = "default_upstream_timeout")]
    pub timeout_ms: u64,
    /// Allow `http://127.0.0.1:...`, for a model on this machine or a test.
    #[serde(default)]
    pub allow_loopback_http: bool,
}

fn default_upstream_timeout() -> u64 {
    30_000
}

/// `[privacy]`.
#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct PrivacySettings {
    /// Kinds of recipient that receive private data only with a granted
    /// consent: `model-provider`, `subscriber`, `peer`, `gateway`.
    #[serde(default = "default_consent_required")]
    pub consent_required: Vec<String>,
    /// Longest Memory keeps an item, in days. Default: until forgotten.
    #[serde(default)]
    pub retention_days: Option<u64>,
    /// Consents kept (at most 10000).
    #[serde(default = "default_consents")]
    pub consents_kept: u64,
    /// Erasure records kept (at most 10000).
    #[serde(default = "default_erasures")]
    pub erasures_kept: u64,
    /// Largest export, in bytes (at most 16 MiB).
    #[serde(default = "default_export_bytes")]
    pub export_max_bytes: u64,
    /// How long a stored export is kept, with `[artifacts]` (at most 90 days).
    #[serde(default = "default_export_expires")]
    pub export_expires_sec: u64,
    /// An export also lists log lines that name the person.
    #[serde(default = "default_true")]
    pub search_logs: bool,
}

fn default_consent_required() -> Vec<String> {
    vec!["model-provider".to_string()]
}

fn default_consents() -> u64 {
    200
}

fn default_erasures() -> u64 {
    100
}

fn default_export_bytes() -> u64 {
    1_048_576
}

fn default_export_expires() -> u64 {
    604_800
}

fn default_true() -> bool {
    true
}

/// `[ai]`. Budgets left out come from `[core]`.
#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct AiSettings {
    /// `org-proxy` and/or `byok`. With `[brain]`, only `org-proxy`.
    #[serde(default = "default_modes")]
    pub modes: Vec<String>,
    /// Providers allowed. Empty: any.
    #[serde(default)]
    pub providers: Vec<String>,
    /// Regions allowed. Empty: any.
    #[serde(default)]
    pub regions: Vec<String>,
    /// Uses allowed: `explain`, `serve`, `propose`, `plan`, `chat`. Default: all.
    #[serde(default)]
    pub uses: Option<Vec<String>>,
    /// Model spending allowed per calendar month, in `currency`.
    #[serde(default)]
    pub monthly_budget_usd: Option<f64>,
    /// The currency of every AI amount, ISO 4217 (default `USD`).
    #[serde(default)]
    pub currency: Option<String>,
    /// The time zone budget days and months are counted in: `UTC` or a
    /// fixed offset such as `-08:00` (default `UTC`).
    #[serde(default)]
    pub timezone: Option<String>,
    /// Whether the Reasoning Gateway may use another model.
    #[serde(default = "default_true")]
    pub allow_fallback: bool,
    /// Days of model use kept (at most 3660).
    #[serde(default = "default_usage_days")]
    pub usage_days: u64,
}

fn default_modes() -> Vec<String> {
    vec!["org-proxy".to_string()]
}

fn default_usage_days() -> u64 {
    90
}

/// `[memory]`.
#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct MemorySettings {
    /// Items kept (at most 100000).
    #[serde(default = "default_memory_items")]
    pub max_items: u64,
    /// Longest summary, in bytes (at most 16384).
    #[serde(default = "default_summary_bytes")]
    pub max_summary_bytes: u64,
    /// How long a short-term item is kept (at most a year).
    #[serde(default = "default_short_term")]
    pub short_term_sec: u64,
}

fn default_memory_items() -> u64 {
    500
}

fn default_summary_bytes() -> u64 {
    2048
}

fn default_short_term() -> u64 {
    604_800
}

/// `[evolving]`.
#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct EvolvingSettings {
    /// The regression suite's name. Required to change a pin.
    #[serde(default)]
    pub suite: Option<String>,
    /// Program that runs the suite on a candidate, without a shell, with
    /// `HEART_REGRESSION_SUITE`, `_PURPOSE`, `_PROVIDER`, `_MODEL` and
    /// `_VERSION` set. Exit 0: passed. A line `score: 0.93` gives the score.
    #[serde(default)]
    pub regression_command: Option<Vec<String>>,
    /// Longest the suite may take (at most 3600).
    #[serde(default = "default_regression_timeout")]
    pub timeout_sec: u64,
    /// Purposes a model can be pinned for.
    #[serde(default)]
    pub purposes: Option<Vec<String>>,
    /// Candidate models kept (at most 200).
    #[serde(default = "default_candidates")]
    pub candidates_kept: u64,
    /// Ratings kept (at most 10000).
    #[serde(default = "default_feedback")]
    pub feedback_kept: u64,
}

fn default_regression_timeout() -> u64 {
    300
}

fn default_candidates() -> u64 {
    20
}

fn default_feedback() -> u64 {
    500
}

/// `[software]`.
#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct SoftwareSettings {
    /// `[[software.packages]]`: what is installed. heartd adds itself.
    #[serde(default)]
    pub packages: Vec<PackageEntry>,
    /// The update channel, such as `stable`. A manifest for another channel is not offered.
    #[serde(default)]
    pub channel: Option<String>,
    /// The channels offered, the most stable first, such as `["stable", "beta"]`.
    /// `PUT /software/policy` moves between them. Default: `channel` alone.
    #[serde(default)]
    pub channels: Vec<String>,
    /// The update policy before any change through the API: `none`,
    /// `download` or `install`.
    #[serde(default)]
    pub auto_update: Option<String>,
    /// When automatic installs may start, local `HH:MM-HH:MM`.
    #[serde(default)]
    pub update_window: Option<String>,
    /// The window's time zone: `UTC` or `±HH:MM`.
    #[serde(default)]
    pub update_timezone: Option<String>,
    /// The boot slot running now, such as `A`.
    #[serde(default)]
    pub boot_slot: Option<String>,
    /// An SBOM, SPDX or CycloneDX JSON, served by `GET /software/sbom`.
    #[serde(default)]
    pub sbom_file: Option<PathBuf>,
    /// Where updates come from: a directory, or an `https://` URL whose
    /// `index.json` lists them.
    #[serde(default)]
    pub update_source: Option<String>,
    /// Ed25519 public keys (base64url, 32 bytes) whose signature on a
    /// manifest is trusted. An update signed by no other key is never installed.
    #[serde(default)]
    pub update_keys: Vec<String>,
    /// Program that installs a verified payload, without a shell. Exit 0:
    /// installed; exit 10: installed, in effect at the next start.
    #[serde(default)]
    pub install_command: Option<Vec<String>>,
    /// Program that returns a package to its earlier version. Offered as
    /// `POST /software/rollback`, and run when an install fails.
    #[serde(default)]
    pub rollback_command: Option<Vec<String>>,
    /// Longest an install or rollback may take.
    #[serde(default = "default_install_timeout")]
    pub install_timeout_sec: u64,
    /// Update records kept (at most 1000).
    #[serde(default = "default_updates_kept")]
    pub updates_kept: u64,
    /// Largest payload accepted, in bytes.
    #[serde(default = "default_max_update")]
    pub max_update_bytes: u64,
    /// Where payloads are fetched to. Default: `updates` beside the state file.
    #[serde(default)]
    pub staging_dir: Option<PathBuf>,
}

fn default_install_timeout() -> u64 {
    600
}

fn default_updates_kept() -> u64 {
    20
}

fn default_max_update() -> u64 {
    268_435_456
}

/// One installed package (`software.schema.json`).
#[derive(Debug, Deserialize, serde::Serialize)]
#[serde(deny_unknown_fields)]
pub struct PackageEntry {
    pub name: String,
    pub version: String,
    /// `firmware`, `os`, `application`, `model` or `library`.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub kind: Option<String>,
}

/// `[artifacts]`.
#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct ArtifactSettings {
    /// Where files are kept. Default: `artifacts` beside the state file.
    #[serde(default)]
    pub dir: Option<PathBuf>,
    /// Files kept (at most 10000).
    #[serde(default = "default_artifact_count")]
    pub max_count: u64,
    /// Bytes of all files together (at most 4 GiB).
    #[serde(default = "default_artifact_total")]
    pub max_total_bytes: u64,
    /// Largest file (at most 256 MiB). Uploads are also bounded by
    /// `[server] max_body_bytes`, and base64 adds a third.
    #[serde(default = "default_artifact_file")]
    pub max_file_bytes: u64,
}

fn default_artifact_count() -> u64 {
    100
}

fn default_artifact_total() -> u64 {
    67_108_864
}

fn default_artifact_file() -> u64 {
    8_388_608
}

/// `[schedules]`.
#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct ScheduleSettings {
    /// Schedules kept (at most 1000).
    #[serde(default = "default_schedules")]
    pub max: u64,
    /// Shortest time between two runs of one schedule (at least 60).
    #[serde(default = "default_min_interval")]
    pub min_interval_sec: u64,
    /// Runs kept per schedule (at most 100).
    #[serde(default = "default_runs_kept")]
    pub runs_kept: u64,
    /// A run more than this late, because heartd was not running, is
    /// recorded as missed and not carried out.
    #[serde(default = "default_grace")]
    pub grace_sec: u64,
}

fn default_schedules() -> u64 {
    50
}

fn default_min_interval() -> u64 {
    60
}

fn default_runs_kept() -> u64 {
    10
}

fn default_grace() -> u64 {
    300
}

/// `[inventory]`.
#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct InventorySettings {
    /// `[[inventory.components]]`: the parts inside the system.
    #[serde(default)]
    pub components: Vec<ComponentEntry>,
    /// `[[inventory.dependencies]]`: outside services and systems.
    #[serde(default)]
    pub dependencies: Vec<ComponentEntry>,
    /// How often each dependency with a `probe` is tried.
    #[serde(default = "default_probe_every")]
    pub probe_every_sec: u64,
    /// How long one try may take.
    #[serde(default = "default_probe_timeout")]
    pub probe_timeout_ms: u64,
}

fn default_probe_every() -> u64 {
    30
}

fn default_probe_timeout() -> u64 {
    2000
}

/// One part, or one outside service (`component.schema.json`).
#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct ComponentEntry {
    pub id: String,
    pub kind: String,
    #[serde(default)]
    pub name: Option<String>,
    #[serde(default)]
    pub parent: Option<String>,
    #[serde(default)]
    pub version: Option<String>,
    #[serde(default)]
    pub vendor: Option<String>,
    #[serde(default)]
    pub depends_on: Vec<String>,
    /// For a dependency: `host:port` to connect to, to see if it answers.
    #[serde(default)]
    pub probe: Option<String>,
}

impl ComponentEntry {
    pub fn to_json(&self) -> serde_json::Value {
        let mut v = serde_json::json!({"id": self.id, "kind": self.kind});
        for (k, x) in
            [("name", &self.name), ("parent", &self.parent), ("version", &self.version), ("vendor", &self.vendor)]
        {
            if let Some(x) = x {
                v[k] = serde_json::json!(x);
            }
        }
        if !self.depends_on.is_empty() {
            v["dependsOn"] = serde_json::json!(self.depends_on);
        }
        v
    }
}

/// `[config]`.
#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct ConfigSettings {
    /// Revisions kept (at most 1000).
    #[serde(default = "default_history")]
    pub history: u64,
    /// Program run to apply a new configuration, without a shell. The
    /// values are in `HEART_CONFIG_VALUES` (JSON) and the revision in
    /// `HEART_CONFIG_REVISION`. A non-zero exit refuses the change.
    #[serde(default)]
    pub apply_command: Option<Vec<String>>,
    /// File the current values are written to (JSON, owner-only), at start
    /// and on every change, for the product to read.
    #[serde(default)]
    pub file: Option<PathBuf>,
    /// Longest `apply_command` may take.
    #[serde(default = "default_apply_timeout")]
    pub timeout_sec: u64,
    /// `[config.settings.<name>]`: each setting.
    #[serde(default)]
    pub settings: std::collections::BTreeMap<String, SettingDecl>,
}

fn default_history() -> u64 {
    20
}

fn default_apply_timeout() -> u64 {
    30
}

/// One setting: its type, range, default and privacy.
#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct SettingDecl {
    /// `string`, `number`, `integer` or `boolean`.
    #[serde(rename = "type")]
    pub kind: String,
    #[serde(default)]
    pub minimum: Option<f64>,
    #[serde(default)]
    pub maximum: Option<f64>,
    #[serde(default, rename = "enum")]
    pub one_of: Option<Vec<serde_json::Value>>,
    #[serde(default)]
    pub min_length: Option<u64>,
    #[serde(default)]
    pub max_length: Option<u64>,
    #[serde(default)]
    pub pattern: Option<String>,
    #[serde(default)]
    pub default: Option<serde_json::Value>,
    /// `public`, `internal` (the default), `private` or `never-share`.
    #[serde(default)]
    pub privacy: Option<String>,
    #[serde(default)]
    pub title: Option<String>,
    #[serde(default)]
    pub description: Option<String>,
}

impl SettingDecl {
    pub fn to_json(&self) -> serde_json::Value {
        let mut v = serde_json::json!({"type": self.kind});
        let mut put = |k: &str, x: Option<serde_json::Value>| {
            if let Some(x) = x {
                v[k] = x;
            }
        };
        put("minimum", self.minimum.map(|m| serde_json::json!(m)));
        put("maximum", self.maximum.map(|m| serde_json::json!(m)));
        put("enum", self.one_of.clone().map(serde_json::Value::from));
        put("minLength", self.min_length.map(serde_json::Value::from));
        put("maxLength", self.max_length.map(serde_json::Value::from));
        put("pattern", self.pattern.clone().map(serde_json::Value::from));
        put("default", self.default.clone());
        put("privacy", self.privacy.clone().map(serde_json::Value::from));
        put("title", self.title.clone().map(serde_json::Value::from));
        put("description", self.description.clone().map(serde_json::Value::from));
        v
    }
}

/// `[telemetry]`.
#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct TelemetrySettings {
    /// Log entries kept in memory (at most 100000).
    #[serde(default = "default_log_capacity")]
    pub log_capacity: u64,
    /// Longest log message kept, in bytes (at most 16384).
    #[serde(default = "default_max_line")]
    pub max_line_bytes: u64,
    /// Points kept per metric (at most 100000).
    #[serde(default = "default_points")]
    pub points_per_metric: u64,
    /// At most one point per metric in this time; a newer value replaces it.
    #[serde(default = "default_sample_every")]
    pub sample_every_sec: u64,
    /// Metrics kept (at most 1024).
    #[serde(default = "default_max_metrics")]
    pub max_metrics: u64,
    /// Keep every vital and numeric property as a metric. Default: true
    /// when no `[[telemetry.metrics]]` is declared.
    #[serde(default)]
    pub include_all: Option<bool>,
    /// A log file of the product to follow, line by line.
    #[serde(default)]
    pub log_file: Option<PathBuf>,
    /// A systemd unit whose journal to follow, through `journalctl`.
    #[serde(default)]
    pub journald_unit: Option<String>,
    /// `[[telemetry.metrics]]`: metrics with their kind, unit and privacy.
    #[serde(default)]
    pub metrics: Vec<MetricDecl>,
}

fn default_log_capacity() -> u64 {
    1000
}

fn default_max_line() -> u64 {
    2048
}

fn default_points() -> u64 {
    1440
}

fn default_sample_every() -> u64 {
    10
}

fn default_max_metrics() -> u64 {
    64
}

/// One declared metric.
#[derive(Debug, Deserialize, serde::Serialize)]
#[serde(deny_unknown_fields)]
pub struct MetricDecl {
    /// A vital or property name.
    pub name: String,
    /// `gauge` (default), `counter` or `histogram`.
    #[serde(default = "default_metric_kind")]
    pub kind: String,
    /// UCUM unit.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub unit: Option<String>,
    /// Level of its points. Default: `internal`, or its property's.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub privacy: Option<String>,
}

fn default_metric_kind() -> String {
    "gauge".to_string()
}

/// `[diagnostics]`.
#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct DiagnosticsSettings {
    /// Past runs kept (at most 1000).
    #[serde(default = "default_runs")]
    pub runs: u64,
    /// Largest support bundle, in bytes (at most 16 MiB).
    #[serde(default = "default_bundle")]
    pub bundle_max_bytes: u64,
    /// `[diagnostics.tests.<name>]`: each self-test.
    #[serde(default)]
    pub tests: std::collections::BTreeMap<String, TestDecl>,
}

fn default_runs() -> u64 {
    50
}

fn default_bundle() -> u64 {
    262_144
}

/// One self-test: a program (no shell) or a native request.
#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct TestDecl {
    #[serde(default)]
    pub description: Option<String>,
    /// Changes what the system is doing while it runs, so it is `write`
    /// and passes the gate.
    #[serde(default)]
    pub disruptive: bool,
    /// The test can be stopped part way, leaving the system as before.
    #[serde(default)]
    pub cancellable: bool,
    /// Program and arguments. Exit 0 passes; each line it prints is a finding.
    #[serde(default)]
    pub command: Option<Vec<String>>,
    /// A native request: the test passes if the device answers.
    #[serde(default)]
    pub native: Option<serde_json::Value>,
    /// Longest the test may take (at most 600).
    #[serde(default = "default_test_timeout")]
    pub timeout_sec: u64,
}

fn default_test_timeout() -> u64 {
    30
}

/// `[brain]`: the Command Center, pinned.
#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct BrainSettings {
    /// Its base address, to which `/cc/v1/...` is added, such as
    /// `https://heartcortex.ai`.
    pub command_center: String,
    /// Its Ed25519 public keys, one per job (`lease`, `cut`, `lift`,
    /// `answer`, and optionally `decision`), base64url, pinned when this
    /// device joined (API Standard 7.4 rule 17).
    pub keys: std::collections::BTreeMap<String, String>,
    /// This device's ID at the Command Center (as on a monitor site).
    pub device_id: String,
    /// File holding the device key it sends as a bearer token.
    pub device_key_file: PathBuf,
    /// Longest lease accepted (card.brain.maxLeaseSec). Default 300.
    #[serde(default)]
    pub max_lease_sec: Option<u64>,
    /// After a cut, the owner must approve a restore. Default: yes if any
    /// capability is physical.
    #[serde(default)]
    pub restore_needs_owner: Option<bool>,
    /// Auto mode cap in seconds (card.brain.offline.maxSec). 0: none.
    #[serde(default)]
    pub offline_max_sec: u64,
    /// The owner's ID at the Command Center, written at claim
    /// (card.brain.owner): the fact `owner:` cut scopes are matched against.
    #[serde(default)]
    pub owner: Option<String>,
    /// The models this system may be leased (card.brain.models): the facts
    /// `model:` scopes are matched against. A lease naming any other model
    /// is refused; none listed, every lease naming a model is refused.
    #[serde(default)]
    pub models: Option<Vec<BrainModel>>,
    /// The uses this system may be leased (card.brain.uses).
    #[serde(default)]
    pub uses: Option<Vec<String>>,
    /// For tests only: allow `http://127.0.0.1`.
    #[serde(default)]
    pub allow_loopback_http: bool,
    /// A model that runs on the device itself (API Standard 7.4 rule 6).
    #[serde(default)]
    pub local_model: Option<LocalModel>,
}

/// `[brain.local_model]`: the model loader. heartd hashes the model file
/// (SHA-256) and asks the Warden (at KS-0, the Core) to load it; only a
/// lease naming the model with `local: true`, this version and exactly that
/// hash lets it. The runtime key, once released, is written to `key_file`
/// (mode 600) for the model runtime, and the file is removed at once when
/// the key is withdrawn (a cut, the lease's end, tamper).
#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct LocalModel {
    /// The model's ID, as in `models` and in the lease.
    pub id: String,
    /// Its version.
    pub version: String,
    /// The model file the loader measures.
    pub file: PathBuf,
    /// Where the runtime key is written (base64url of 32 bytes).
    pub key_file: PathBuf,
}

/// A model of `[brain] models`: its ID, and a version (none: every version).
#[derive(Debug, Deserialize, serde::Serialize)]
#[serde(deny_unknown_fields)]
pub struct BrainModel {
    pub id: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub version: Option<String>,
}

/// `[machine]`: the machine modules the controller offers, and the files
/// it shares with HEART: requests (one JSON line each), its answer, and its
/// state (`{"motion": {...}, "zones": {...}, ...}`).
#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct MachineSettings {
    /// Any of motion, zones, maps, tools, power, redundancy, recorder, operator, permits, environment.
    pub modules: Vec<String>,
    pub request_file: PathBuf,
    #[serde(default)]
    pub answer_file: Option<PathBuf>,
    #[serde(default = "default_answer_ms")]
    pub answer_ms: u64,
    #[serde(default)]
    pub state_file: Option<PathBuf>,
}

/// `[mission]`: the mission module (13.2 rule 26).
#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct MissionSettings {
    /// The machine's twin: a program given the mission as JSON on stdin,
    /// answering `{"steps": [expected, ...]}` on stdout. None: no simulation.
    #[serde(default)]
    pub twin_command: Option<Vec<String>>,
    /// Longest Heart-Valid-Until on a request that needs control (card `limits.maxValidSec`).
    #[serde(default)]
    pub max_valid_sec: Option<u64>,
}

/// `[safety]`: the machine's safety system, read from a file its
/// controller writes, and stop requests written for it (13.2 rule 25).
#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct SafetySettings {
    /// Where stop and release requests are appended, one JSON line each.
    pub request_file: PathBuf,
    /// The controller's answer to the last request: `{"ok", "controller"}`.
    #[serde(default)]
    pub answer_file: Option<PathBuf>,
    /// How long to wait for that answer.
    #[serde(default = "default_answer_ms")]
    pub answer_ms: u64,
    /// The safety state the controller keeps: `{"estop", "protectiveStop", "limits", "category"}`.
    #[serde(default)]
    pub state_file: Option<PathBuf>,
    /// Seconds an approved hazardous Action stays armed (card `limits.armWindowSec`).
    #[serde(default)]
    pub arm_window_sec: Option<u64>,
}

fn default_answer_ms() -> u64 {
    1000
}

/// `[authority]`: control of a machine that moves (API Standard 13.2 rule
/// 24). The reclaim button and the link-loss output are local files, like
/// GPIO pins.
#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct AuthoritySettings {
    /// Holder kinds the machine accepts: `local`, `remote`, `fleet`, `autonomy`.
    #[serde(default = "default_kinds")]
    pub kinds: Vec<String>,
    /// The link-loss policy per leased kind, such as `{ remote = "hold" }`.
    #[serde(default)]
    pub on_link_loss: std::collections::BTreeMap<String, String>,
    #[serde(default)]
    pub min_lease_sec: Option<f64>,
    #[serde(default)]
    pub max_lease_sec: Option<f64>,
    /// The machine's reclaim button: reads `1` while pressed.
    #[serde(default)]
    pub reclaim_file: Option<PathBuf>,
    /// Each lease that runs out is appended here as one JSON line
    /// `{"at", "kind", "policy", ...}` for the machine's controller to carry out.
    #[serde(default)]
    pub link_loss_file: Option<PathBuf>,
    /// The controller writes what it did here; it becomes `lastLoss.outcome`.
    #[serde(default)]
    pub outcome_file: Option<PathBuf>,
}

fn default_kinds() -> Vec<String> {
    vec!["local".to_string(), "remote".to_string()]
}

/// `[warden]`: the software Warden (HEART Warden 1.0). Its inputs and its
/// output are local files, like GPIO pins: having the machine's files in
/// hand is being at the machine.
#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct WardenSettings {
    /// `KS-1` (the default), `KS-2` or `KS-3`. This Warden is software the
    /// host controls: it reports KS-1 for testing, and KS-2 or KS-3 only
    /// where a test sets them (HEART Warden 1.0, Section 15 rule 2).
    #[serde(default = "default_warden_class")]
    pub class: String,
    /// The Warden's 32-byte identity seed (base64), made at first start, mode 600.
    pub key_file: PathBuf,
    /// The profile's cap on a lease, fixed here (HEART Warden 1.0, Section 5 rule 4).
    #[serde(default = "default_warden_lease")]
    pub max_lease_sec: u64,
    /// The profile's cap on auto mode.
    #[serde(default)]
    pub offline_max_sec: u64,
    /// SHA-256 (hex) of the published Warden firmware.
    #[serde(default)]
    pub firmware: Option<String>,
    #[serde(default = "default_mrc")]
    pub mrc_sec: u64,
    #[serde(default = "default_soft")]
    pub soft_sec: u64,
    #[serde(default = "default_watchdog")]
    pub watchdog_sec: u64,
    /// The AI-off control: reads `1` while pressed. A press latches.
    #[serde(default)]
    pub button_file: Option<PathBuf>,
    /// A person at the machine resets the AI-off control: reads `1`.
    #[serde(default)]
    pub reset_file: Option<PathBuf>,
    /// A tamper sensor: holds the kind (`enclosure`, `voltage`, ...) when it fires.
    #[serde(default)]
    pub tamper_file: Option<PathBuf>,
    /// After tamper: `inspected` when the machine was inspected, then
    /// `released` when its owner, at the machine, releases it.
    #[serde(default)]
    pub service_file: Option<PathBuf>,
    /// The cut-only receiver: a signed signal (brain-signal.schema.json)
    /// appears here. Anything else is ignored. Read, then renamed `.done`.
    #[serde(default)]
    pub receiver_file: Option<PathBuf>,
    /// The controller writes `1` when it reached its minimal risk condition.
    #[serde(default)]
    pub mrc_file: Option<PathBuf>,
    /// heartd writes `1` while the AI has power and `0` when it has none:
    /// the keep-alive gate, for the AI computer's power switch.
    #[serde(default)]
    pub power_file: Option<PathBuf>,
    /// KS-3 (HEART Warden 1.0, Section 12 rule 5): the controller writes
    /// `in` or `out`, the machine against the area of the running mission;
    /// absent (or empty) while the mission names no area. With an area, `out`
    /// is the Warden's own cut, and so is anything other than `in`.
    #[serde(default)]
    pub mission_area_file: Option<PathBuf>,
    /// KS-3: the position source writes `ok` while it has a fix and `lost`
    /// when it has none. While the mission names an area, anything but `ok`
    /// (also a missing file) is the Warden's own cut.
    #[serde(default)]
    pub position_file: Option<PathBuf>,
    /// The machine's light (Section 14 rule 1, Section 4 rule 4): heartd
    /// writes `green` while the AI is powered under a lease, `amber` while
    /// it is brainless (no lease, a lapse, or a cut by an authority, the
    /// owner, the Command Center or a drill), and `red` for tamper, one of
    /// the Warden's own cuts or a failed output.
    #[serde(default)]
    pub light_file: Option<PathBuf>,
    /// The Warden's sealed store (pins, cut set, counter, AI-off latch,
    /// tamper record), and beside it `<store>.gen`, its generation. Default:
    /// the key file with the extension `store`.
    #[serde(default)]
    pub store_file: Option<PathBuf>,
}

fn default_warden_class() -> String {
    "KS-1".to_string()
}

fn default_warden_lease() -> u64 {
    300
}
fn default_mrc() -> u64 {
    30
}
fn default_soft() -> u64 {
    10
}
fn default_watchdog() -> u64 {
    5
}

/// One lifecycle operation: a program to run (no shell), or a native request
/// through an adapter, for example a Modbus write.
#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct LifecycleAction {
    /// Program and arguments, run without a shell. The checked request is in
    /// the environment variable `HEART_LIFECYCLE_REQUEST`, as JSON.
    #[serde(default)]
    pub command: Option<Vec<String>>,
    /// A native request, as in a custom definition's `native`.
    #[serde(default)]
    pub native: Option<serde_json::Value>,
    /// Longest the operation may take, when the request gives no `timeoutSec`.
    #[serde(default = "default_lifecycle_timeout")]
    pub timeout_sec: u64,
}

fn default_lifecycle_timeout() -> u64 {
    120
}

/// The system's identity key (API Standard 10.1).
#[derive(Debug, Default, Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct Identity {
    /// Base64 of a 32-byte Ed25519 seed. Created on first start if missing.
    /// Defaults to `identity.key` beside the state file.
    pub key_file: Option<PathBuf>,
}

/// WebAuthn settings for proof of presence.
#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct PresenceSettings {
    /// The WebAuthn relying party ID, such as `ac-unit.example.com`.
    pub rp_id: String,
    /// Origins the approval page is served from.
    pub origins: Vec<String>,
    #[serde(default)]
    pub credentials: Vec<crate::crypto::Credential>,
}

/// `[button]`: a press of the device's own button proves presence for the
/// one request waiting for it (API Standard 6.3, `device-button`).
#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct ButtonSettings {
    /// A file that reads `1` while the button is held, such as a GPIO
    /// `value` file. Read every 100 ms; each change from not `1` to `1` is
    /// one press.
    pub file: PathBuf,
    /// How long a request waits for the press, in seconds (10 to 300).
    #[serde(default = "default_button_window")]
    pub window_sec: u64,
}

fn default_button_window() -> u64 {
    60
}

/// Announces this system to a HEART Gateway.
#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Uplink {
    /// Base URL of the Gateway, such as `https://hub:43278`.
    pub gateway_url: String,
    /// File holding the access token used to join.
    pub token_file: PathBuf,
    /// Extra PEM certificate to trust for the Gateway.
    #[serde(default)]
    pub extra_ca: Option<PathBuf>,
    /// Highest level sent to the Gateway.
    #[serde(default = "default_push_clearance")]
    pub push_clearance: String,
    #[serde(default = "default_every")]
    pub every_sec: u64,
    /// Keep a command channel to the Gateway (API Standard 9.3): the Card is
    /// pushed without endpoints, as a system behind NAT, and commands the
    /// Gateway signs arrive in answer to a long poll. Needs
    /// `[server] gateway_public_key`.
    #[serde(default)]
    pub commands: bool,
    /// How long one long poll waits for a command, in seconds (1 to 30).
    #[serde(default = "default_poll_wait")]
    pub poll_wait_sec: u64,
}

fn default_poll_wait() -> u64 {
    25
}

fn default_push_clearance() -> String {
    "internal".to_string()
}

fn default_every() -> u64 {
    30
}

/// Configuration of `heartd gateway`.
#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct GatewayConfig {
    pub gateway: GatewaySettings,
    #[serde(default)]
    pub server: Server,
    #[serde(default)]
    pub auth: Auth,
    /// Passkeys of people who may approve fleet commands at the Gateway
    /// (Part 6, Section 8 rule 5). Without them, no fleet command that is not
    /// `read` can ever be approved.
    #[serde(default)]
    pub presence: Option<PresenceSettings>,
}

#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct GatewaySettings {
    /// The Gateway's own system ID.
    pub id: String,
    #[serde(default = "default_gateway_name")]
    pub name: String,
    pub instance: String,
    pub state_file: PathBuf,
    /// Routed systems may only use sockets inside this directory.
    pub socket_dir: PathBuf,
    #[serde(default = "default_max_systems")]
    pub max_systems: usize,
    #[serde(default = "default_rhythm")]
    pub rhythm_per_system: usize,
    /// Browser origins allowed to push.
    #[serde(default)]
    pub allowed_origins: Vec<String>,
    /// Allow routed systems on private addresses.
    #[serde(default)]
    pub allow_private_routes: bool,
    /// Require credentials to list hosted systems.
    #[serde(default)]
    pub list_requires_auth: bool,
    #[serde(default)]
    pub extra_ca: Option<PathBuf>,
    /// Allow webhook sinks on private addresses for pushed systems'
    /// subscriptions. Off unless the owner chooses it (API Standard 8.1).
    #[serde(default)]
    pub allow_private_sinks: bool,
    /// How long a failing delivery to such a sink is retried before the
    /// subscription is suspended (Part 4, HC 4.8.2(4)): at least 24 hours.
    #[serde(default = "default_webhook_retry")]
    pub webhook_retry_for_sec: u64,
    /// The Gateway's identity key, which signs caller headers. Defaults to
    /// `identity.key` beside the state file.
    #[serde(default)]
    pub identity_key_file: Option<PathBuf>,
}

fn default_gateway_name() -> String {
    "HEART Gateway".to_string()
}

fn default_max_systems() -> usize {
    10_000
}

fn default_rhythm() -> usize {
    256
}

pub fn load_gateway(path: &Path) -> Result<GatewayConfig, String> {
    let text = std::fs::read_to_string(path).map_err(|e| format!("{}: {e}", path.display()))?;
    let mut cfg: GatewayConfig = toml::from_str(&text).map_err(|e| format!("{}: {e}", path.display()))?;
    let base = path.parent().unwrap_or(Path::new("."));
    let fix = |p: &mut PathBuf| {
        if p.is_relative() {
            *p = base.join(&*p);
        }
    };
    fix(&mut cfg.gateway.state_file);
    fix(&mut cfg.gateway.socket_dir);
    if cfg.gateway.identity_key_file.is_none() {
        cfg.gateway.identity_key_file = Some(cfg.gateway.state_file.with_file_name("identity.key"));
    }
    for p in [
        &mut cfg.gateway.extra_ca,
        &mut cfg.gateway.identity_key_file,
        &mut cfg.server.tls_cert,
        &mut cfg.server.tls_key,
        &mut cfg.server.unix_socket,
    ]
    .into_iter()
    .flatten()
    {
        fix(p);
    }
    Ok(cfg)
}

#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct System {
    pub card: PathBuf,
    pub instance: String,
    #[serde(default)]
    pub custom_dir: Option<PathBuf>,
    #[serde(default)]
    pub rules: Option<PathBuf>,
}

#[derive(Debug, Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct Server {
    pub bind: String,
    /// The port to listen on. Any port other than 43278 or 443 is
    /// published in the Card's `endpoints.api` and noted as `system.port.other`.
    pub port: u16,
    pub unix_socket: Option<PathBuf>,
    pub tls_cert: Option<PathBuf>,
    pub tls_key: Option<PathBuf>,
    pub max_connections: usize,
    pub rate_per_sec: u32,
    pub max_body_bytes: usize,
    /// Trust caller headers set by a Gateway on the Unix socket, from the
    /// operating-system user `gateway_uid` only.
    pub trust_gateway_headers: bool,
    /// The Gateway's operating-system user ID. Required with `trust_gateway_headers`.
    pub gateway_uid: Option<u32>,
    /// Base64 of the Gateway's 32-byte Ed25519 public key. With it, caller
    /// headers signed by the Gateway are trusted over the network too.
    pub gateway_public_key: Option<String>,
    /// Socket where the product reports its own events, one JSON per line.
    pub host_socket: Option<PathBuf>,
}

impl Default for Server {
    fn default() -> Self {
        Self {
            bind: "127.0.0.1".to_string(),
            port: HEART_PORT,
            unix_socket: None,
            tls_cert: None,
            tls_key: None,
            max_connections: 32,
            rate_per_sec: 50,
            max_body_bytes: 262_144,
            trust_gateway_headers: false,
            gateway_uid: None,
            gateway_public_key: None,
            host_socket: None,
        }
    }
}

#[derive(Debug, Default, Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct Auth {
    pub issuer: Option<String>,
    /// Base64 of the issuer's raw 32-byte Ed25519 public key.
    pub public_key: Option<String>,
    /// The Basic credential profile (API Standard 8.2): a file holding the
    /// SHA-256 of the owner key. heartd makes the key at first start, shows
    /// it once on standard error, and keeps only its hash here, mode 0600.
    /// Only for a Card whose `level` is `basic`.
    pub owner_key_file: Option<PathBuf>,
}

/// `[mcp]`: the system's capabilities as MCP tools (revision 2026-07-28),
/// on the API's own listeners at `/heart/v1/mcp`, published as `endpoints.mcp`.
#[derive(Debug, Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct McpSettings {
    /// Serve MCP. On by default: every call passes the same gate as `invoke`.
    pub enabled: bool,
    /// Browser origins allowed to call it, besides the system's own. A
    /// request with any other `Origin` gets `403` (DNS rebinding).
    pub allowed_origins: Vec<String>,
}

impl Default for McpSettings {
    fn default() -> Self {
        Self { enabled: true, allowed_origins: Vec::new() }
    }
}

#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Storage {
    pub state_file: PathBuf,
}

#[derive(Debug, Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct CoreSettings {
    pub log_capacity: usize,
    pub store_capacity: usize,
    pub escalate_after_sec: u64,
    pub escalate_to: Option<String>,
    pub daily_budget_usd: f64,
    pub max_call_usd: f64,
    /// Allowlist entries as in `heart.control` (`{target, initiators,
    /// envelope}`); a bare string is an entry for `rule` only.
    pub allowlist: Vec<serde_json::Value>,
    /// The autonomy ceiling a person set, 0 to 5 (Part 2, Section 7).
    pub autonomy_max: u8,
    pub max_workers: usize,
    /// The promised Autonomy Level, 0 to 5.
    pub autonomy_level: u8,
    /// How long an Action waits for approval.
    pub approval_timeout_sec: u64,
    /// Accept fleet approvals signed by the pinned Gateway for physical
    /// Actions too (API Standard 13.3). Set it on the device itself.
    pub fleet_physical: bool,
}

impl Default for CoreSettings {
    fn default() -> Self {
        Self {
            log_capacity: 4096,
            store_capacity: 512,
            escalate_after_sec: 900,
            escalate_to: None,
            daily_budget_usd: 1.0,
            max_call_usd: 0.05,
            allowlist: Vec::new(),
            autonomy_max: 5,
            max_workers: 8,
            autonomy_level: 4,
            approval_timeout_sec: 86_400,
            fleet_physical: false,
        }
    }
}

#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Model {
    /// Base URL of a Reasoning Gateway.
    pub gateway_url: String,
    /// Environment variable holding the Gateway token.
    #[serde(default)]
    pub token_env: Option<String>,
    #[serde(default = "default_tier")]
    pub tier: String,
    #[serde(default = "default_model_timeout")]
    pub timeout_ms: u64,
    #[serde(default)]
    pub pins: Vec<Pin>,
}

fn default_tier() -> String {
    "cloud".to_string()
}

fn default_model_timeout() -> u64 {
    20_000
}

#[derive(Debug, Deserialize, serde::Serialize)]
#[serde(deny_unknown_fields, rename_all = "camelCase")]
pub struct Pin {
    pub purpose: String,
    pub provider: String,
    pub model: String,
    pub pinned_at: String,
}

#[derive(Debug, Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct Webhooks {
    /// File holding the base64 of a 32-byte Ed25519 signing seed.
    pub signing_key_file: Option<PathBuf>,
    /// Extra PEM certificate to trust for sinks.
    pub extra_ca: Option<PathBuf>,
    /// Allow sinks on private addresses. Off unless the owner chooses it.
    pub allow_private_sinks: bool,
    /// How long a failing delivery is retried, with exponential backoff,
    /// before the subscription is suspended (Part 4, HC 4.8.2(4)): at least
    /// 24 hours. A shorter time is for tests only and does not meet the rule.
    pub retry_for_sec: u64,
    /// The longest wait between two retries.
    pub retry_max_wait_sec: u64,
}

impl Default for Webhooks {
    fn default() -> Self {
        Self {
            signing_key_file: None,
            extra_ca: None,
            allow_private_sinks: false,
            retry_for_sec: crate::webhooks::RETRY_FOR_SEC,
            retry_max_wait_sec: crate::webhooks::RETRY_MAX_WAIT_SEC,
        }
    }
}

#[derive(Debug, Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct Supervisor {
    pub heartbeat_file: Option<PathBuf>,
    pub hung_after_sec: u64,
    pub max_restarts: u32,
    pub window_sec: u64,
}

impl Default for Supervisor {
    fn default() -> Self {
        Self { heartbeat_file: None, hung_after_sec: 15, max_restarts: 5, window_sec: 300 }
    }
}

fn default_webhook_retry() -> u64 {
    crate::webhooks::RETRY_FOR_SEC
}

pub fn load(path: &Path) -> Result<Config, String> {
    let text = std::fs::read_to_string(path).map_err(|e| format!("{}: {e}", path.display()))?;
    let mut cfg: Config = toml::from_str(&text).map_err(|e| format!("{}: {e}", path.display()))?;
    let base = path.parent().unwrap_or(Path::new("."));
    let fix = |p: &mut PathBuf| {
        if p.is_relative() {
            *p = base.join(&*p);
        }
    };
    if let Some(u) = &mut cfg.uplink {
        fix(&mut u.token_file);
        if let Some(p) = &mut u.extra_ca {
            fix(p);
        }
    }
    fix(&mut cfg.system.card);
    fix(&mut cfg.storage.state_file);
    for p in [
        &mut cfg.auth.owner_key_file,
        &mut cfg.system.custom_dir,
        &mut cfg.system.rules,
        &mut cfg.server.tls_cert,
        &mut cfg.server.tls_key,
        &mut cfg.server.unix_socket,
        &mut cfg.server.host_socket,
        &mut cfg.webhooks.signing_key_file,
        &mut cfg.webhooks.extra_ca,
        &mut cfg.supervisor.heartbeat_file,
        &mut cfg.identity.key_file,
    ]
    .into_iter()
    .flatten()
    {
        fix(p);
    }
    if let Some(p) = cfg.config.as_mut().and_then(|c| c.file.as_mut()) {
        fix(p);
    }
    if let Some(p) = cfg.telemetry.as_mut().and_then(|t| t.log_file.as_mut()) {
        fix(p);
    }
    let state_dir = cfg.storage.state_file.parent().map(Path::to_path_buf).unwrap_or_default();
    if let Some(s) = cfg.software.as_mut() {
        for p in [&mut s.sbom_file, &mut s.staging_dir].into_iter().flatten() {
            fix(p);
        }
        if s.staging_dir.is_none() {
            s.staging_dir = Some(state_dir.join("updates"));
        }
        if let Some(src) = s.update_source.as_mut().filter(|x| !x.starts_with("https://")) {
            let mut p = PathBuf::from(&*src);
            fix(&mut p);
            *src = p.display().to_string();
        }
    }
    if let Some(p) = cfg.provisioning.as_mut() {
        fix(&mut p.claim_code_file);
    }
    if let Some(b) = cfg.button.as_mut() {
        if b.file.is_relative() {
            b.file = base.join(&b.file);
        }
    }
    if let Some(m) = cfg.machine.as_mut() {
        for p in [Some(&mut m.request_file), m.answer_file.as_mut(), m.state_file.as_mut()].into_iter().flatten() {
            if p.is_relative() {
                *p = base.join(&*p);
            }
        }
    }
    if let Some(s) = cfg.safety.as_mut() {
        for p in [Some(&mut s.request_file), s.answer_file.as_mut(), s.state_file.as_mut()].into_iter().flatten() {
            if p.is_relative() {
                *p = base.join(&*p);
            }
        }
    }
    if let Some(a) = cfg.authority.as_mut() {
        for p in [&mut a.reclaim_file, &mut a.link_loss_file, &mut a.outcome_file].into_iter().flatten() {
            if p.is_relative() {
                *p = base.join(&*p);
            }
        }
    }
    if let Some(w) = cfg.warden.as_mut() {
        let mut files: Vec<&mut PathBuf> = vec![&mut w.key_file];
        for f in [
            &mut w.button_file,
            &mut w.reset_file,
            &mut w.tamper_file,
            &mut w.service_file,
            &mut w.receiver_file,
            &mut w.mrc_file,
            &mut w.power_file,
            &mut w.mission_area_file,
            &mut w.position_file,
            &mut w.light_file,
        ] {
            if let Some(p) = f.as_mut() {
                files.push(p);
            }
        }
        for p in files {
            if p.is_relative() {
                *p = base.join(&*p);
            }
        }
    }
    if let Some(p) = cfg.platform.as_mut().and_then(|p| p.clock_synced_file.as_mut()) {
        if p.is_relative() {
            *p = base.join(&*p);
        }
    }
    for u in cfg.reasoning_gateway.iter_mut().flat_map(|r| r.upstreams.iter_mut()) {
        if let Some(p) = u.api_key_file.as_mut() {
            if p.is_relative() {
                *p = base.join(&*p);
            }
        }
    }
    if let Some(a) = cfg.artifacts.as_mut() {
        match a.dir.as_mut() {
            Some(p) => fix(p),
            None => a.dir = Some(state_dir.join("artifacts")),
        }
    }
    if cfg.identity.key_file.is_none() {
        cfg.identity.key_file = Some(cfg.storage.state_file.with_file_name("identity.key"));
    }
    if cfg.uplink.as_ref().is_some_and(|u| u.commands) && cfg.server.gateway_public_key.is_none() {
        return Err(
            "[uplink] commands needs [server] gateway_public_key, the Gateway key that signs commands".to_string()
        );
    }
    if cfg.server.trust_gateway_headers && cfg.server.gateway_uid.is_none() {
        return Err("trust_gateway_headers needs gateway_uid, the Gateway's user ID".to_string());
    }
    Ok(cfg)
}
