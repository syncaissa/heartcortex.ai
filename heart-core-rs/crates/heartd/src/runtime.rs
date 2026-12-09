//! Ties the I/O-free Core to threads, files and the network.
use crate::adapters;
use crate::auth::Verifier_;
use crate::config::Config;
use crate::crypto::{Identity, Presence};
use crate::server::Limiter;
use crate::webhooks::Sender;
use heart_core::{Caller, Core, Effect, Level, Request, Response, Step};
use serde_json::Value;
use std::fs::{self, File, OpenOptions};
use std::io::Write;
use std::os::unix::fs::{DirBuilderExt, OpenOptionsExt};
use std::path::Path;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::mpsc::{self, Receiver, SyncSender};
use std::sync::{Arc, Mutex, MutexGuard, RwLock, RwLockReadGuard};
use std::time::{Duration, SystemTime, UNIX_EPOCH};

pub fn now_ms() -> u64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map_or(0, |d| d.as_millis() as u64)
}

/// Milliseconds since heartd started, on the monotonic clock: the brain
/// switch counts leases and waits on this, never on the wall clock.
pub fn mono_ms() -> u64 {
    static START: std::sync::OnceLock<std::time::Instant> = std::sync::OnceLock::new();
    u64::try_from(START.get_or_init(std::time::Instant::now).elapsed().as_millis()).unwrap_or(u64::MAX)
}

pub struct Runtime {
    pub cfg: Config,
    core: Mutex<Core>,
    pub auth: Verifier_,
    pub limiter: Limiter,
    pub sender: Sender,
    /// The system's identity key, which signs its Card. Rotating it changes it.
    id_key: RwLock<Identity>,
    /// Provider keys of a Reasoning Gateway, by upstream name. Never logged or returned.
    upstream_keys: std::collections::HashMap<String, String>,
    /// Passkeys that may prove presence, if configured.
    pub presence: Option<Presence>,
    /// The Gateway's public key, for signed caller headers.
    pub gateway_key: Option<[u8; 32]>,
    /// The pinned Gateway key that verifies signed caller headers.
    pub gateway_header_key: Option<Vec<u8>>,
    token: Option<String>,
    workers: AtomicUsize,
    hub: Mutex<Vec<SyncSender<Value>>>,
    deliveries: SyncSender<(String, String, Value)>,
    /// Signed offline audits not yet uploaded: the link went again first.
    audits: Mutex<std::collections::VecDeque<Value>>,
    /// The bytes of the Card the Command Center last took from a renewal:
    /// the Card is sent again only when it changed.
    card_sent: Mutex<Option<Vec<u8>>>,
}

type Reply = (Receiver<Response>, Arc<Mutex<Option<String>>>);

impl Runtime {
    pub fn new(
        cfg: Config,
        core: Core,
        auth: Verifier_,
        sender: Sender,
        identity: Identity,
        deliveries: SyncSender<(String, String, Value)>,
    ) -> Result<Self, String> {
        let token = cfg.model.as_ref().and_then(|m| m.token_env.as_ref()).and_then(|v| std::env::var(v).ok());
        let limiter = Limiter::new(cfg.server.rate_per_sec);
        // Configured passkeys are seeded into the Core, which keeps every
        // passkey that may prove presence (API Standard 13.2 rule 13).
        let presence = cfg.presence.as_ref().map(|p| Presence::new(&p.rp_id, p.origins.clone(), Vec::new()));
        // The pinned Gateway key: Ed25519 (32 bytes), or P-256 (65 bytes,
        // uncompressed), which verifies only signed caller headers (HC 4.9.4(1)).
        let gateway_header_key = match &cfg.server.gateway_public_key {
            Some(k) => {
                use base64::Engine;
                Some(base64::engine::general_purpose::STANDARD.decode(k).map_err(|e| e.to_string())?)
            }
            None => None,
        };
        let gateway_key = gateway_header_key.as_ref().and_then(|b| <[u8; 32]>::try_from(b.as_slice()).ok());
        let mut upstream_keys = std::collections::HashMap::new();
        for u in cfg.reasoning_gateway.iter().flat_map(|r| &r.upstreams) {
            let key = match (&u.api_key_env, &u.api_key_file) {
                (Some(var), _) => Some(
                    std::env::var(var)
                        .map_err(|_| format!("[reasoning_gateway] upstream {}: {var} is not set", u.name))?,
                ),
                (None, Some(file)) => Some(
                    fs::read_to_string(file)
                        .map_err(|e| format!("[reasoning_gateway] upstream {}: {}: {e}", u.name, file.display()))?,
                ),
                (None, None) => None,
            };
            if let Some(k) = key.map(|k| k.trim().to_string()).filter(|k| !k.is_empty()) {
                upstream_keys.insert(u.name.clone(), k);
            }
        }
        let rt = Self {
            cfg,
            core: Mutex::new(core),
            auth,
            limiter,
            sender,
            id_key: RwLock::new(identity),
            upstream_keys,
            presence,
            gateway_key,
            gateway_header_key,
            token,
            workers: AtomicUsize::new(0),
            hub: Mutex::new(Vec::new()),
            deliveries,
            audits: Mutex::new(std::collections::VecDeque::new()),
            card_sent: Mutex::new(None),
        };
        rt.sync_owner(&rt.lock());
        Ok(rt)
    }

    fn lock(&self) -> MutexGuard<'_, Core> {
        self.core.lock().unwrap_or_else(|e| e.into_inner())
    }

    /// The identity key as it is now.
    pub fn identity(&self) -> RwLockReadGuard<'_, Identity> {
        self.id_key.read().unwrap_or_else(|e| e.into_inner())
    }

    /// Once the system is claimed, only its owner's key signs tokens it
    /// accepts; a transfer moves that at once (API Standard 13.2 rule 8).
    fn sync_owner(&self, core: &Core) {
        if self.cfg.provisioning.is_some() {
            self.auth.set_owner(core.owner_authority());
        }
    }

    /// Saves state atomically, before any effect leaves the process.
    fn persist(&self, core: &mut Core) {
        if !core.take_dirty() {
            return;
        }
        save_state(core, &self.cfg.storage.state_file);
    }

    pub fn view(&self, msg: &Value, clearance: Level) -> Value {
        self.lock().view(msg, clearance)
    }

    /// Runs a request on a worker, returning a channel for the response.
    pub fn start(self: &Arc<Self>, request: Request) -> Reply {
        let (tx, rx) = mpsc::sync_channel(1);
        let action = Arc::new(Mutex::new(None));
        let step = {
            let mut core = self.lock();
            let step = core.api(request, now_ms());
            self.sync_owner(&core);
            // Write ahead of anything leaving the process. Other changes are
            // saved by the next tick, so a flood cannot become a disk storm.
            if matches!(step, Step::Effect { .. }) {
                self.persist(&mut core);
            }
            step
        };
        match step {
            Step::Done(r) => {
                let _ = tx.send(r);
            }
            effect => {
                let (rt, slot) = (self.clone(), action.clone());
                self.spawn(move || {
                    let r = rt.drive(effect, Some(&slot));
                    let _ = tx.send(r);
                });
            }
        }
        (rx, action)
    }

    /// A request that is known to need no effect, or can wait for one.
    pub fn call(self: &Arc<Self>, request: Request) -> Response {
        let (rx, _) = self.start(request);
        rx.recv_timeout(Duration::from_secs(30)).unwrap_or_else(|_| Response {
            status: 503,
            content_type: "application/json".to_string(),
            headers: Vec::new(),
            body: Vec::new(),
        })
    }

    /// The passkeys the Core holds: seeded from the configuration and
    /// enrolled through `POST /heart/v1/presence/methods`.
    pub fn passkeys(&self) -> Vec<crate::crypto::Credential> {
        self.lock()
            .passkeys()
            .into_iter()
            .map(|k| crate::crypto::Credential {
                principal: k.principal,
                id: k.credential_id,
                alg: k.alg,
                public_key: k.public_key,
            })
            .collect()
    }

    /// This system's ID, from its Card.
    pub fn system_id(self: &Arc<Self>) -> String {
        let me = Caller {
            principal: None,
            kind: heart_core::Kind::Peer,
            clearance: heart_core::Level::Public,
            scopes: Vec::new(),
            presence: None,
            local: false,
            qualifications: Vec::new(),
        };
        self.call(Request::get("/heart/v1/card", me)).json()["data"]["system"]["id"].as_str().unwrap_or("").to_string()
    }

    /// Holds a caller to its grant (module `access`, API Standard 8.2).
    pub fn apply_grant(&self, caller: &mut Caller) {
        self.lock().apply_grant(caller);
    }

    /// Records that a passkey proved presence (`lastUsedAt`).
    pub fn passkey_used(&self, credential_id: &str) {
        self.lock().passkey_used(credential_id, now_ms());
    }

    pub fn action_view(self: &Arc<Self>, id: &str, caller: Caller) -> Response {
        self.call(Request::get(&format!("/heart/v1/actions/{id}"), caller))
    }

    fn spawn(self: &Arc<Self>, work: impl FnOnce() + Send + 'static) {
        self.workers.fetch_add(1, Ordering::SeqCst);
        let rt = self.clone();
        let spawned = std::thread::Builder::new().stack_size(512 * 1024).spawn(move || {
            work();
            rt.workers.fetch_sub(1, Ordering::SeqCst);
        });
        if spawned.is_err() {
            self.workers.fetch_sub(1, Ordering::SeqCst);
        }
    }

    /// Performs effects outside the lock, so a slow device blocks nothing.
    fn drive(&self, mut step: Step, slot: Option<&Arc<Mutex<Option<String>>>>) -> Response {
        loop {
            match step {
                Step::Done(r) => return r,
                Step::Effect { token, effect } => {
                    if let Some(slot) = slot {
                        if let Some(id) = self.lock().action_for(token) {
                            if let Ok(mut s) = slot.lock() {
                                *s = Some(id.to_string());
                            }
                        }
                    }
                    let result = self.perform(&effect);
                    let mut core = self.lock();
                    step = core.resume(token, result, now_ms());
                    self.sync_owner(&core);
                    self.persist(&mut core);
                }
            }
        }
    }

    fn perform(&self, effect: &Effect) -> Result<Value, String> {
        match effect {
            Effect::Native { native } => adapters::run(native),
            Effect::Handler { name, arguments } => Ok(serde_json::json!({"handler": name, "arguments": arguments})),
            Effect::Consult { request } => self.consult(request),
            Effect::Lifecycle { operation, request, .. } => self.lifecycle(operation, request),
            Effect::Safety { request } => self.safety(request),
            Effect::Simulate { mission } => self.simulate(mission),
            Effect::Machine { operation, request } => self.machine(operation, request),
            Effect::ApplyConfig { revision, values, .. } => self.apply_config(*revision, values),
            Effect::Diagnostic { test, action, timeout_sec, .. } => {
                self.diagnostic(test, action.as_deref(), *timeout_sec)
            }
            Effect::UpdateCheck => self.update_check(),
            Effect::UpdateDownload { update, action, manifest } => self.update_download(update, action, manifest),
            Effect::UpdateInstall { update, manifest, .. } => self.update_install(update, manifest),
            Effect::Rollback { package, version, .. } => self.rollback(package, version),
            Effect::ArtifactPut { id, content } => {
                let dir = self.artifact_dir()?;
                write_atomic(&dir.join(artifact_name(id)?), content).map_err(|e| format!("artifact store: {e}"))?;
                Ok(serde_json::json!({}))
            }
            Effect::ArtifactGet { id } => {
                use base64::Engine;
                let bytes = fs::read(self.artifact_dir()?.join(artifact_name(id)?))
                    .map_err(|e| format!("artifact store: {e}"))?;
                Ok(serde_json::json!({"content": base64::engine::general_purpose::STANDARD.encode(bytes)}))
            }
            Effect::ArtifactDelete { id } => match fs::remove_file(self.artifact_dir()?.join(artifact_name(id)?)) {
                Err(e) if e.kind() != std::io::ErrorKind::NotFound => Err(format!("artifact store: {e}")),
                _ => Ok(serde_json::json!({})),
            },
            Effect::Regression { action, purpose, candidate, suite, timeout_sec } => {
                self.regression(action.as_deref(), purpose, candidate, suite, *timeout_sec)
            }
            Effect::Attest { claims } => Ok(serde_json::json!({"jws": self.identity().evidence(claims)})),
            Effect::RotateKey { system, overlap_sec, .. } => {
                let path = self.cfg.identity.key_file.clone().ok_or("no identity key file")?;
                let mut id = self.id_key.write().unwrap_or_else(|e| e.into_inner());
                id.rotate(&path, system, *overlap_sec)
            }
            Effect::ClaimCode { code, owner_changed } => {
                // Ownership ended or changed: the Basic owner key is replaced
                // too, and shown only at the device (API Standard 8.2, 13.2 rule 8).
                if *owner_changed {
                    self.auth.renew_owner_key();
                }
                let p = self.cfg.provisioning.as_ref().ok_or("no [provisioning] settings")?;
                write_atomic(&p.claim_code_file, format!("{code}\n").as_bytes())
                    .map(|()| serde_json::json!({}))
                    .map_err(|e| format!("claim code file: {}", e.kind()))
            }
            Effect::Reason { upstream, model, prompt, .. } => self.upstream(upstream, model, prompt),
        }
    }

    /// Calls a model provider for the Reasoning Gateway, with the key only
    /// this daemon holds. An error names the status, never the provider's
    /// text, which could quote the key (API Standard 7.2 rule 6).
    fn upstream(&self, name: &str, model: &str, prompt: &Value) -> Result<Value, String> {
        let r = self.cfg.reasoning_gateway.as_ref().ok_or("not a Reasoning Gateway")?;
        let u = r.upstreams.iter().find(|u| u.name == name).ok_or("no such upstream")?;
        let key = self.upstream_keys.get(name);
        let base = u.base_url.trim_end_matches('/');
        let max = prompt["maxOutputTokens"].as_u64().unwrap_or(1024);
        let system = prompt["system"].as_str().unwrap_or("");
        let messages = prompt["messages"].clone();
        let timeout = Duration::from_millis(u.timeout_ms.clamp(100, 600_000));
        let (url, body) = if u.api == "anthropic" {
            (
                format!("{base}/v1/messages"),
                serde_json::json!({"model": model, "system": system, "messages": messages, "max_tokens": max}),
            )
        } else {
            let mut all = vec![serde_json::json!({"role": "system", "content": system})];
            all.extend(messages.as_array().cloned().unwrap_or_default());
            (
                format!("{base}/chat/completions"),
                serde_json::json!({"model": model, "messages": all, "max_tokens": max}),
            )
        };
        let mut call = ureq::post(&url).timeout(timeout).set("Content-Type", "application/json");
        if let Some(k) = key {
            call = if u.api == "anthropic" {
                call.set("x-api-key", k).set("anthropic-version", "2023-06-01")
            } else {
                call.set("Authorization", &format!("Bearer {k}"))
            };
        }
        let reply: Value = match call.send_json(body) {
            Ok(r) => r.into_json().map_err(|_| "upstream: the answer is not JSON".to_string())?,
            Err(ureq::Error::Status(code, _)) => return Err(format!("upstream: status {code}")),
            Err(_) => return Err("upstream: unreachable".to_string()),
        };
        if u.api == "anthropic" {
            let text: String = reply["content"]
                .as_array()
                .into_iter()
                .flatten()
                .filter(|c| c["type"] == "text")
                .filter_map(|c| c["text"].as_str())
                .collect();
            let stop = match reply["stop_reason"].as_str() {
                Some("max_tokens") => "length",
                Some("refusal") => "refused",
                _ => "end",
            };
            Ok(serde_json::json!({"text": text, "inputTokens": reply["usage"]["input_tokens"],
                "outputTokens": reply["usage"]["output_tokens"], "stop": stop}))
        } else {
            let choice = &reply["choices"][0];
            let stop = match choice["finish_reason"].as_str() {
                Some("length") => "length",
                Some("content_filter") => "refused",
                _ => "end",
            };
            let text = choice["message"]["content"].as_str().ok_or("upstream: no answer")?;
            Ok(serde_json::json!({"text": text, "inputTokens": reply["usage"]["prompt_tokens"],
                "outputTokens": reply["usage"]["completion_tokens"], "stop": stop}))
        }
    }

    fn artifact_dir(&self) -> Result<std::path::PathBuf, String> {
        let dir = self.cfg.artifacts.as_ref().and_then(|a| a.dir.clone()).ok_or("no artifact store")?;
        if !dir.is_dir() {
            fs::DirBuilder::new()
                .recursive(true)
                .mode(0o700)
                .create(&dir)
                .map_err(|e| format!("{}: {e}", dir.display()))?;
        }
        Ok(dir)
    }

    /// Removes stored bytes no artifact refers to, such as those of an
    /// upload cut off by a crash.
    pub fn sweep_artifacts(&self) {
        let Ok(dir) = self.artifact_dir() else { return };
        let known: std::collections::BTreeSet<String> = self.lock().artifact_ids().into_iter().collect();
        for entry in fs::read_dir(&dir).into_iter().flatten().flatten() {
            let name = entry.file_name().to_string_lossy().to_string();
            if !known.contains(&name) {
                let _ = fs::remove_file(entry.path());
            }
        }
    }

    fn software(&self) -> Result<&crate::config::SoftwareSettings, String> {
        self.cfg.software.as_ref().ok_or_else(|| "no [software] settings".to_string())
    }

    /// Lists what the update source offers, as it has it. The Core checks
    /// every signature itself.
    fn update_check(&self) -> Result<Value, String> {
        let s = self.software()?;
        let Some(src) = &s.update_source else { return Ok(serde_json::json!({"updates": []})) };
        let mut updates = Vec::new();
        if src.starts_with("https://") {
            let url = format!("{}/index.json", src.trim_end_matches('/'));
            let reply =
                ureq::get(&url).timeout(Duration::from_secs(20)).call().map_err(|e| format!("update source: {e}"))?;
            let mut text = String::new();
            use std::io::Read;
            reply.into_reader().take(1_048_576).read_to_string(&mut text).map_err(|e| format!("update source: {e}"))?;
            let v: Value = serde_json::from_str(&text).map_err(|e| format!("update source: {e}"))?;
            let list = if v.is_array() { v } else { v["updates"].clone() };
            updates.extend(list.as_array().cloned().unwrap_or_default().into_iter().take(100));
        } else {
            let mut files: Vec<std::path::PathBuf> = fs::read_dir(src)
                .map_err(|e| format!("update source: {e}"))?
                .flatten()
                .map(|e| e.path())
                .filter(|p| p.to_string_lossy().ends_with(".manifest.json"))
                .collect();
            files.sort();
            for f in files.into_iter().take(100) {
                if fs::metadata(&f).is_ok_and(|m| m.len() <= 65_536) {
                    if let Ok(v) =
                        fs::read(&f).map_err(|_| ()).and_then(|b| serde_json::from_slice::<Value>(&b).map_err(|_| ()))
                    {
                        updates.push(v);
                    }
                }
            }
        }
        Ok(serde_json::json!({"updates": updates}))
    }

    fn staged(&self, update: &str) -> Result<std::path::PathBuf, String> {
        let dir = self.software()?.staging_dir.clone().ok_or("no staging directory")?;
        fs::DirBuilder::new()
            .recursive(true)
            .mode(0o700)
            .create(&dir)
            .map_err(|e| format!("{}: {e}", dir.display()))?;
        Ok(dir.join(format!("{}.bin", artifact_name(update)?)))
    }

    /// Fetches a payload to the staging directory, hashing it as it comes,
    /// and stops at the next block if the update's Action is cancelled.
    fn update_download(&self, update: &str, action: &str, manifest: &Value) -> Result<Value, String> {
        use sha2::Digest;
        use std::io::Read;
        let s = self.software()?;
        let src = s.update_source.as_ref().ok_or("no update source")?;
        let payload = manifest["payload"].as_str().ok_or("no payload")?;
        let expected = manifest["sizeBytes"].as_u64().unwrap_or(0);
        let mut reader: Box<dyn Read> = if src.starts_with("https://") {
            let url = format!("{}/{payload}", src.trim_end_matches('/'));
            let reply =
                ureq::get(&url).timeout(Duration::from_secs(600)).call().map_err(|e| format!("download: {e}"))?;
            Box::new(reply.into_reader())
        } else {
            Box::new(File::open(Path::new(src).join(payload)).map_err(|e| format!("download: {e}"))?)
        };
        let path = self.staged(update)?;
        let mut out = OpenOptions::new()
            .write(true)
            .create(true)
            .truncate(true)
            .mode(0o600)
            .open(&path)
            .map_err(|e| e.to_string())?;
        let mut hash = sha2::Sha256::new();
        let mut size = 0u64;
        let mut buf = vec![0u8; 65_536];
        loop {
            // A safe point: nothing is installed yet.
            if self.lock().cancel_requested(action) {
                let _ = fs::remove_file(&path);
                return Ok(serde_json::json!({"cancelled": true}));
            }
            let n = reader.read(&mut buf).map_err(|e| format!("download: {e}"))?;
            if n == 0 {
                break;
            }
            size += n as u64;
            if size > expected.max(1) {
                let _ = fs::remove_file(&path);
                return Ok(serde_json::json!({"sha256": "", "sizeBytes": size}));
            }
            hash.update(&buf[..n]);
            out.write_all(&buf[..n]).map_err(|e| e.to_string())?;
        }
        out.sync_all().map_err(|e| e.to_string())?;
        let digest: String = hash.finalize().iter().map(|b| format!("{b:02x}")).collect();
        Ok(serde_json::json!({"sha256": digest, "sizeBytes": size}))
    }

    /// Installs a verified payload. If the install fails, the rollback
    /// command returns the package to the version it had.
    fn update_install(&self, update: &str, manifest: &Value) -> Result<Value, String> {
        let s = self.software()?;
        let argv = s.install_command.as_ref().ok_or("no install_command")?;
        let path = self.staged(update)?;
        let package = manifest["name"].as_str().unwrap_or("");
        let version = manifest["version"].as_str().unwrap_or("");
        let from = self.lock().installed_version(package).unwrap_or_default();
        let env = [
            ("HEART_UPDATE_FILE", path.display().to_string()),
            ("HEART_UPDATE_PACKAGE", package.to_string()),
            ("HEART_UPDATE_VERSION", version.to_string()),
            ("HEART_UPDATE_FROM", from.clone()),
            ("HEART_UPDATE_MANIFEST", manifest.to_string()),
        ];
        let result = run_command(argv, &env, s.install_timeout_sec);
        let _ = fs::remove_file(&path);
        match result {
            Ok(0) => Ok(serde_json::json!({"installed": true})),
            Ok(10) => Ok(serde_json::json!({"installed": true, "awaitingReboot": true})),
            outcome => {
                let why = match outcome {
                    Ok(code) => format!("install_command failed with exit code {code}"),
                    Err(e) => e,
                };
                let rolled = s.rollback_command.as_ref().is_some_and(|rb| {
                    let env = [("HEART_UPDATE_PACKAGE", package.to_string()), ("HEART_ROLLBACK_VERSION", from.clone())];
                    run_command(rb, &env, s.install_timeout_sec) == Ok(0)
                });
                Ok(serde_json::json!({"installed": false, "rolledBack": rolled, "error": why}))
            }
        }
    }

    fn rollback(&self, package: &str, version: &str) -> Result<Value, String> {
        let s = self.software()?;
        let argv = s.rollback_command.as_ref().ok_or("no rollback_command")?;
        let env = [("HEART_UPDATE_PACKAGE", package.to_string()), ("HEART_ROLLBACK_VERSION", version.to_string())];
        match run_command(argv, &env, s.install_timeout_sec)? {
            0 => Ok(serde_json::json!({})),
            code => Err(format!("rollback_command failed with exit code {code}")),
        }
    }

    /// Applies a checked configuration: writes the file, then runs the
    /// apply command. Either failing refuses the change.
    fn apply_config(&self, revision: u64, values: &Value) -> Result<Value, String> {
        let Some(conf) = &self.cfg.config else { return Ok(serde_json::json!({})) };
        if let Some(argv) = &conf.apply_command {
            let mut child = std::process::Command::new(&argv[0])
                .args(&argv[1..])
                .env("HEART_CONFIG_VALUES", values.to_string())
                .env("HEART_CONFIG_REVISION", revision.to_string())
                .stdin(std::process::Stdio::null())
                .stdout(std::process::Stdio::null())
                .spawn()
                .map_err(|e| format!("config apply: {e}"))?;
            let until = std::time::Instant::now() + Duration::from_secs(conf.timeout_sec.clamp(1, 600));
            loop {
                match child.try_wait() {
                    Ok(Some(status)) if status.success() => break,
                    Ok(Some(status)) => return Err(format!("config apply refused the change: {status}")),
                    Ok(None) if std::time::Instant::now() >= until => {
                        let _ = child.kill();
                        let _ = child.wait();
                        return Err("timeout: config apply took too long".to_string());
                    }
                    Ok(None) => std::thread::sleep(Duration::from_millis(20)),
                    Err(e) => return Err(format!("config apply: {e}")),
                }
            }
        }
        if let Some(file) = &conf.file {
            let text = serde_json::to_vec_pretty(values).map_err(|e| e.to_string())?;
            write_atomic(file, &text).map_err(|e| format!("{}: {e}", file.display()))?;
        }
        Ok(serde_json::json!({"applied": revision}))
    }

    /// Writes the current configuration to `[config] file` at start.
    pub fn apply_initial_config(&self) {
        let file = self.cfg.config.as_ref().and_then(|c| c.file.clone());
        let values = self.lock().config_values();
        if let (Some(file), Some(values)) = (file, values) {
            if let Err(e) = serde_json::to_vec_pretty(&values)
                .map_err(|e| e.to_string())
                .and_then(|t| write_atomic(&file, &t).map_err(|e| e.to_string()))
            {
                eprintln!("heartd: cannot write {}: {e}", file.display());
            }
        }
    }

    /// Runs a configured self-test with its time limit. A disruptive test's
    /// program is stopped if its Action is cancelled, or by Stop.
    fn diagnostic(&self, test: &str, action: Option<&str>, timeout_sec: u64) -> Result<Value, String> {
        let Some(def) = self.cfg.diagnostics.as_ref().and_then(|d| d.tests.get(test)) else {
            return Err(format!("test {test} is not configured"));
        };
        if let Some(native) = &def.native {
            return Ok(match adapters::run(native) {
                Ok(_) => serde_json::json!({"passed": true, "findings": ["The device answered"]}),
                Err(e) => serde_json::json!({"passed": false, "findings": [e]}),
            });
        }
        let argv = def.command.as_ref().ok_or("no command")?;
        let env = [("HEART_DIAGNOSTIC_TEST", test.to_string())];
        Ok(match self.run_watched(argv, &env, action, timeout_sec, &format!("test {test}"))? {
            None => serde_json::json!({"cancelled": true}),
            Some((passed, findings)) => serde_json::json!({"passed": passed, "findings": findings}),
        })
    }

    /// Runs the regression suite on a candidate model (module `evolving`).
    /// Exit 0: passed. A line `score: <number>` gives the score; the first
    /// 20 lines are the findings.
    fn regression(
        &self,
        action: Option<&str>,
        purpose: &str,
        candidate: &Value,
        suite: &str,
        timeout_sec: u64,
    ) -> Result<Value, String> {
        let argv = self
            .cfg
            .evolving
            .as_ref()
            .and_then(|e| e.regression_command.as_ref())
            .ok_or("no regression command is configured")?;
        let text = |k: &str| candidate[k].as_str().unwrap_or("").to_string();
        let env = [
            ("HEART_REGRESSION_SUITE", suite.to_string()),
            ("HEART_REGRESSION_PURPOSE", purpose.to_string()),
            ("HEART_REGRESSION_PROVIDER", text("provider")),
            ("HEART_REGRESSION_MODEL", text("model")),
            ("HEART_REGRESSION_VERSION", text("version")),
        ];
        Ok(match self.run_watched(argv, &env, action, timeout_sec, &format!("suite {suite}"))? {
            None => serde_json::json!({"cancelled": true}),
            Some((passed, findings)) => {
                let score = findings
                    .iter()
                    .find_map(|l| l.strip_prefix("score:").and_then(|s| s.trim().parse::<f64>().ok()))
                    .filter(|s| s.is_finite());
                let mut out = serde_json::json!({"passed": passed, "findings": findings});
                if let Some(s) = score {
                    out["score"] = serde_json::json!(s);
                }
                out
            }
        })
    }

    /// Runs a program with a time limit, without a shell. It is stopped if
    /// its Action is cancelled, or by Stop: then `None`. Otherwise whether it
    /// exited 0, and its first 20 lines of output.
    fn run_watched(
        &self,
        argv: &[String],
        env: &[(&str, String)],
        action: Option<&str>,
        timeout_sec: u64,
        what: &str,
    ) -> Result<Option<(bool, Vec<String>)>, String> {
        let mut command = std::process::Command::new(&argv[0]);
        command.args(&argv[1..]).stdin(std::process::Stdio::null()).stdout(std::process::Stdio::piped());
        for (k, v) in env {
            command.env(k, v);
        }
        let mut child = command.spawn().map_err(|e| format!("{what}: {e}"))?;
        let out = child.stdout.take();
        let reader = std::thread::spawn(move || {
            use std::io::Read;
            let mut kept = Vec::new();
            if let Some(mut out) = out {
                let mut buf = [0u8; 4096];
                while let Ok(n) = out.read(&mut buf) {
                    if n == 0 {
                        break;
                    }
                    if kept.len() < 65_536 {
                        kept.extend_from_slice(&buf[..n.min(65_536 - kept.len())]);
                    }
                }
            }
            kept
        });
        let until = std::time::Instant::now() + Duration::from_secs(timeout_sec.max(1));
        let status = loop {
            if action.is_some_and(|a| self.lock().cancel_requested(a)) {
                let _ = child.kill();
                let _ = child.wait();
                return Ok(None);
            }
            match child.try_wait() {
                Ok(Some(status)) => break status,
                Ok(None) if std::time::Instant::now() >= until => {
                    let _ = child.kill();
                    let _ = child.wait();
                    return Err(format!("timeout: {what} took longer than {timeout_sec} s"));
                }
                Ok(None) => std::thread::sleep(Duration::from_millis(20)),
                Err(e) => return Err(format!("{what}: {e}")),
            }
        };
        let text = String::from_utf8_lossy(&reader.join().unwrap_or_default()).to_string();
        let lines: Vec<String> =
            text.lines().map(str::trim).filter(|l| !l.is_empty()).take(20).map(ToString::to_string).collect();
        Ok(Some((status.success(), lines)))
    }

    pub fn host_log(&self, entry: &Value) -> Result<(), String> {
        self.lock().host_log(entry, now_ms())
    }

    pub fn dependency_status(&self, id: &str, reachable: bool) {
        let mut core = self.lock();
        core.dependency_status(id, reachable, now_ms());
        self.persist(&mut core);
    }

    /// Carries out a checked, approved lifecycle operation as configured.
    /// A stop or release request for the machine's controller (13.2 rule
    /// 25): written to `[safety] request_file` as one JSON line; the
    /// controller's answer `{"ok", "controller"}` is read from `answer_file`
    /// within `answer_ms`. With no answer the request stands as `requested`.
    fn safety(&self, request: &Value) -> Result<Value, String> {
        use std::io::Write;
        let Some(s) = &self.cfg.safety else { return Err("no [safety] settings".to_string()) };
        if let Some(a) = &s.answer_file {
            let _ = fs::remove_file(a);
        }
        let mut out =
            fs::OpenOptions::new().create(true).append(true).open(&s.request_file).map_err(|e| e.to_string())?;
        // One write for the whole line, so a reader never sees half a request.
        out.write_all(format!("{request}\n").as_bytes()).map_err(|e| e.to_string())?;
        let until = std::time::Instant::now() + Duration::from_millis(s.answer_ms.clamp(10, 10_000));
        while let Some(a) = &s.answer_file {
            if let Ok(text) = fs::read_to_string(a) {
                if let Ok(v) = serde_json::from_str::<Value>(&text) {
                    return Ok(v);
                }
            }
            if std::time::Instant::now() >= until {
                break;
            }
            std::thread::sleep(Duration::from_millis(20));
        }
        Ok(serde_json::json!({"ok": null, "controller": "Passed on; the controller has not answered yet"}))
    }

    /// A machine-module request for the controller (13.2 rule 27): one JSON
    /// line `{"operation", "request"}` in `[machine] request_file`; its answer
    /// is read from `answer_file` within `answer_ms`.
    fn machine(&self, operation: &str, request: &Value) -> Result<Value, String> {
        use std::io::Write;
        let Some(m) = &self.cfg.machine else { return Err("no [machine] settings".to_string()) };
        if let Some(a) = &m.answer_file {
            let _ = fs::remove_file(a);
        }
        let mut out =
            fs::OpenOptions::new().create(true).append(true).open(&m.request_file).map_err(|e| e.to_string())?;
        // One write for the whole line, so a reader never sees half a request.
        out.write_all(format!("{}\n", serde_json::json!({"operation": operation, "request": request})).as_bytes())
            .map_err(|e| e.to_string())?;
        let until = std::time::Instant::now() + Duration::from_millis(m.answer_ms.clamp(10, 10_000));
        while let Some(a) = &m.answer_file {
            if let Ok(text) = fs::read_to_string(a) {
                if let Ok(v) = serde_json::from_str::<Value>(&text) {
                    return Ok(v);
                }
            }
            if std::time::Instant::now() >= until {
                return Err("the controller did not answer".to_string());
            }
            std::thread::sleep(Duration::from_millis(20));
        }
        Ok(serde_json::json!({}))
    }

    /// Runs the mission against the machine's twin (`[mission] twin_command`):
    /// the mission as JSON on stdin, `{"steps": [...]}` on stdout.
    fn simulate(&self, mission: &Value) -> Result<Value, String> {
        use std::io::Write;
        let Some(cmd) = self.cfg.mission.as_ref().and_then(|m| m.twin_command.clone()).filter(|c| !c.is_empty()) else {
            return Err("this machine has no twin ([mission] twin_command)".to_string());
        };
        let mut child = std::process::Command::new(&cmd[0])
            .args(&cmd[1..])
            .stdin(std::process::Stdio::piped())
            .stdout(std::process::Stdio::piped())
            .stderr(std::process::Stdio::null())
            .spawn()
            .map_err(|e| e.to_string())?;
        if let Some(mut stdin) = child.stdin.take() {
            let _ = stdin.write_all(mission.to_string().as_bytes());
        }
        let out = child.wait_with_output().map_err(|e| e.to_string())?;
        if !out.status.success() {
            return Err(format!("the twin exited with {}", out.status));
        }
        serde_json::from_slice(&out.stdout).map_err(|e| format!("the twin's answer is not JSON: {e}"))
    }

    fn lifecycle(&self, operation: &str, request: &Value) -> Result<Value, String> {
        let Some(how) = self.cfg.lifecycle.get(operation) else {
            return Err(format!("lifecycle {operation} is not configured"));
        };
        if let Some(native) = &how.native {
            return adapters::run(native);
        }
        let argv = how.command.as_ref().ok_or("no command")?;
        let timeout = request["timeoutSec"].as_u64().unwrap_or(how.timeout_sec).max(1)
            + request["drainSec"].as_u64().unwrap_or(0);
        let mut child = std::process::Command::new(&argv[0])
            .args(&argv[1..])
            .env("HEART_LIFECYCLE_OPERATION", operation)
            .env("HEART_LIFECYCLE_REQUEST", request.to_string())
            .stdin(std::process::Stdio::null())
            .spawn()
            .map_err(|e| format!("lifecycle {operation}: {e}"))?;
        let until = std::time::Instant::now() + Duration::from_secs(timeout);
        loop {
            match child.try_wait() {
                Ok(Some(status)) if status.success() => return Ok(serde_json::json!({"exitCode": 0})),
                Ok(Some(status)) => return Err(format!("lifecycle {operation} failed: {status}")),
                Ok(None) if std::time::Instant::now() >= until => {
                    // A graceful operation that runs out of time fails; it never turns into a forced one.
                    let _ = child.kill();
                    let _ = child.wait();
                    return Err(format!("timeout: lifecycle {operation} took longer than {timeout} s"));
                }
                Ok(None) => std::thread::sleep(Duration::from_millis(50)),
                Err(e) => return Err(format!("lifecycle {operation}: {e}")),
            }
        }
    }

    fn consult(&self, request: &Value) -> Result<Value, String> {
        if let Some(b) = &self.cfg.brain {
            // Through the Command Center, which signs the answer (API Standard 7.4).
            let lease = self.lock().brain_lease_id().ok_or("no brain lease")?;
            // The Command Center the owner moved it to, once named (API 7.4 rule 18).
            let base = self.lock().command_center().unwrap_or_else(|| b.command_center.clone());
            let url = format!("{}/cc/v1/devices/{}/reason", base.trim_end_matches('/'), b.device_id);
            return self.cc_post(&url, &serde_json::json!({"lease": lease, "request": request}), 20_000, false);
        }
        let model = self.cfg.model.as_ref().ok_or("no model configured")?;
        let url = format!("{}/heart/v1/reason", model.gateway_url.trim_end_matches('/'));
        let mut call = ureq::post(&url)
            .timeout(Duration::from_millis(model.timeout_ms))
            .set("Heart-Version", heart_core::version::HEART_VERSION);
        if let Some(token) = &self.token {
            call = call.set("Authorization", &format!("Bearer {token}"));
        }
        let reply = call.send_json(request).map_err(|e| e.to_string())?;
        // A request that relies on a 1.1 behaviour is answered only by a
        // gateway that says 1.1 or later (HC 4.4.1(3), (3)(a)).
        if heart_core::version::relies_on_1_1(request)
            && !heart_core::version::at_least_1_1(reply.header("Heart-Version"))
        {
            return Err("the Reasoning Gateway does not answer as HEART-CORTEX 1.1".to_string());
        }
        reply.into_json().map_err(|e| e.to_string())
    }

    fn device_key(&self) -> String {
        self.cfg
            .brain
            .as_ref()
            .and_then(|b| std::fs::read_to_string(&b.device_key_file).ok())
            .map(|k| k.trim().to_string())
            .unwrap_or_default()
    }

    /// POSTs to the Command Center with the device key. A refusal is `Err`
    /// with the status; a network failure is `Err` starting with `link:`.
    /// POSTs to the Command Center. With `strict`, the reply is read with
    /// the switch's strict JSON (no key twice, integers only), as every
    /// signed object it carries must be (API Standard 7.4 rule 17).
    fn cc_post(&self, url: &str, body: &Value, timeout_ms: u64, strict: bool) -> Result<Value, String> {
        let call = ureq::post(url)
            .timeout(Duration::from_millis(timeout_ms))
            .set("Authorization", &format!("Bearer {}", self.device_key()));
        match call.send_json(body) {
            Ok(reply) if strict => {
                let text = reply.into_string().map_err(|e| e.to_string())?;
                heart_core::switch::strict_json(&text, false).ok_or_else(|| "the reply is not strict JSON".to_string())
            }
            Ok(reply) => reply.into_json().map_err(|e| e.to_string()),
            Err(ureq::Error::Status(code, reply)) => {
                // The problem's detail, for the log (at most 300 bytes).
                let detail = reply.into_string().unwrap_or_default();
                let detail: String = detail.chars().take(300).collect();
                Err(format!("status {code}: {detail}"))
            }
            Err(e) => Err(format!("link: {e}")),
        }
    }

    /// Renews the brain lease once (HEART Command Center 1.0, Section 3) and
    /// returns how long to wait before the next renewal, in ms.
    pub fn brain_renew(&self) -> u64 {
        let Some(b) = &self.cfg.brain else { return 60_000 };
        let mut body = self.lock().brain_renewal();
        sign_move_record(&mut body, &self.identity());
        // The Card, when it changed since the Command Center last took it:
        // its exact bytes and the detached JWS by the identity key, so the
        // Command Center knows the facts every cut scope is matched against
        // (HEART Command Center 1.0, Section 2).
        let card =
            Some(self.lock().card_for_command_center()).filter(Value::is_object).map(|c| c.to_string().into_bytes());
        let send_card = card.as_ref().is_some_and(|b| self.card_sent.lock().map_or(true, |c| c.as_ref() != Some(b)));
        if let (true, Some(b)) = (send_card, &card) {
            body["card"] = card_member(b, &self.identity());
        }
        let base = self.lock().command_center().unwrap_or_else(|| b.command_center.clone());
        let url = format!("{}/cc/v1/devices/{}/lease", base.trim_end_matches('/'), b.device_id);
        let reply = self.cc_post(&url, &body, 10_000, true);
        let mut core = self.lock();
        let now = now_ms();
        let reached = reply.is_ok();
        match reply {
            Err(e) if e.starts_with("link:") => core.brain_link(false, now),
            Err(e) => {
                core.brain_link(true, now);
                eprintln!("heartd: the Command Center refused a renewal: {e}");
            }
            Ok(v) => {
                if send_card {
                    if let Ok(mut c) = self.card_sent.lock() {
                        c.clone_from(&card);
                    }
                }
                // Reconnecting ends auto mode before anything else (7.4 rule 19.5).
                core.brain_link(true, now);
                core.brain_renewal_sent();
                core.brain_clock(mono_ms());
                if let Err(e) = core.brain_reply(&v, now) {
                    eprintln!("heartd: refused a brain lease: {e}");
                }
            }
        }
        let wait = core.brain_renew_in_ms();
        let ended = core.brain_take_offline_audits();
        self.persist(&mut core);
        drop(core);
        self.upload_offline_audits(&base, &b.device_id, ended, reached);
        wait
    }

    /// After reconnecting, and only once the renewal went through, uploads
    /// the audit of each auto mode that ended, signed with the system's
    /// identity key as a `renewal-audit` (API Standard 7.4 rules 17 and
    /// 19.5; HEART Command Center 1.0, Section 3 rule 9). Its `cut` names the
    /// system's own `offline-ended` cut: the signed evidence on which the
    /// Command Center lifts that cut without a person. An audit the link
    /// lost waits for the next renewal; a refused one is dropped (its cut
    /// then needs the owner).
    fn upload_offline_audits(&self, base: &str, device_id: &str, ended: Vec<Value>, reached: bool) {
        let todo: Vec<Value> = {
            let mut queue = self.audits.lock().unwrap_or_else(|e| e.into_inner());
            queue.extend(ended);
            while queue.len() > 8 {
                queue.pop_front();
            }
            if !reached {
                return;
            }
            queue.drain(..).collect()
        };
        let url = format!("{}/cc/v1/devices/{}/offline-log", base.trim_end_matches('/'), device_id);
        let mut again = Vec::new();
        for audit in todo {
            let signature = crate::crypto::b64url(
                &self.identity().sign(&heart_core::switch::signed_bytes("renewal-audit", &audit)),
            );
            match self.cc_post(&url, &serde_json::json!({"audit": audit, "signature": signature}), 10_000, false) {
                Ok(_) => {}
                Err(e) if e.starts_with("link:") => again.push(audit),
                Err(e) => eprintln!("heartd: the Command Center refused an offline audit: {e}"),
            }
        }
        let mut queue = self.audits.lock().unwrap_or_else(|e| e.into_inner());
        for a in again.into_iter().rev() {
            queue.push_front(a);
        }
    }

    pub fn subscribe(&self) -> Receiver<Value> {
        let (tx, rx) = mpsc::sync_channel(64);
        if let Ok(mut hub) = self.hub.lock() {
            hub.push(tx);
        }
        rx
    }

    /// One heartbeat of the daemon.
    pub fn tick(self: &Arc<Self>) {
        let (messages, effects, pending) = {
            let mut core = self.lock();
            core.brain_clock(mono_ms());
            core.tick(now_ms());
            let out = (core.take_outbox(), core.take_effects(), core.pending_subscriptions());
            self.persist(&mut core);
            out
        };
        for (token, effect) in effects {
            if self.workers.load(Ordering::SeqCst) >= self.cfg.core.max_workers {
                let mut core = self.lock();
                let _ = core.resume(token, Err("busy".to_string()), now_ms());
                continue;
            }
            let rt = self.clone();
            self.spawn(move || {
                let _ = rt.drive(Step::Effect { token, effect }, None);
            });
        }
        for message in messages {
            if message["type"] == "heart.rhythm" || message["type"] == "heart.log" {
                if let Ok(mut hub) = self.hub.lock() {
                    // A client that cannot keep up is dropped, not waited for.
                    hub.retain(|tx| tx.try_send(message.clone()).is_ok());
                }
            }
            let targets = self.lock().deliveries(&message);
            for target in targets {
                let _ = self.deliveries.try_send(target);
            }
        }
        for (id, sink) in pending {
            let rt = self.clone();
            self.lock().set_subscription_status(&id, "validating");
            self.spawn(move || {
                let origin = rt.cfg.system.instance.clone();
                let ok = rt.sender.validate(&sink, &origin);
                if !ok {
                    eprintln!("heartd: webhook handshake failed for {sink}");
                }
                rt.lock().set_subscription_status(&id, if ok { "active" } else { "suspended" });
            });
        }
        if let Some(path) = &self.cfg.supervisor.heartbeat_file {
            let _ = fs::write(path, b"");
        }
    }

    /// True while a direct-system subscription still wants deliveries.
    pub fn subscription_wanted(&self, id: &str) -> bool {
        self.lock().subscription_wanted(id)
    }

    pub fn suspend(&self, id: &str) {
        self.lock().set_subscription_status(id, "suspended");
    }

    /// Control of the machine: leases end within 50 ms of their time, a
    /// press of the reclaim button gives control to the person at the
    /// machine, and each lost lease is appended to the link-loss file for
    /// the controller. Never returns.
    fn authority_loop(self: Arc<Self>) {
        let Some(a) = &self.cfg.authority else { return };
        let mut pressed = false;
        let mut outcome = String::new();
        loop {
            {
                let mut core = self.lock();
                core.authority_poll(now_ms());
                let now = a.reclaim_file.as_ref().is_some_and(|f| fs::read_to_string(f).is_ok_and(|v| v.trim() == "1"));
                if now && !pressed {
                    core.authority_reclaim_button(now_ms());
                }
                pressed = now;
                for loss in core.take_link_losses() {
                    eprintln!("heartd: control lease ran out: {}", loss["policy"]);
                    if let Some(f) = &a.link_loss_file {
                        use std::io::Write;
                        if let Ok(mut out) = fs::OpenOptions::new().create(true).append(true).open(f) {
                            let _ = out.write_all(format!("{loss}\n").as_bytes());
                        }
                    }
                }
                if let Some(f) = &a.outcome_file {
                    let text = fs::read_to_string(f).map(|s| s.trim().to_string()).unwrap_or_default();
                    if !text.is_empty() && text != outcome {
                        core.link_loss_outcome(&text);
                    }
                    outcome = text;
                }
            }
            std::thread::sleep(Duration::from_millis(50));
        }
    }

    /// The model loader (API Standard 7.4 rule 6; HEART Warden 1.0, Section
    /// 5 rule 9): measures the local model file, asks the Warden (at KS-0,
    /// the Core) to load it once per lease, and keeps the runtime key file
    /// in step with the key the Warden releases: written while it is out,
    /// removed at once when it is withdrawn. Never returns.
    fn local_model_loop(self: Arc<Self>) {
        let Some(m) = self.cfg.brain.as_ref().and_then(|b| b.local_model.as_ref()) else { return };
        let mut measured: Option<(u64, std::time::SystemTime, String)> = None;
        let mut tried: Option<(String, String)> = None;
        let mut written: Option<[u8; 32]> = None;
        let _ = fs::remove_file(&m.key_file);
        loop {
            let stamp = fs::metadata(&m.file).ok().map(|md| (md.len(), md.modified().unwrap_or(std::time::UNIX_EPOCH)));
            if stamp.is_none() {
                measured = None;
            } else if measured.as_ref().map(|h| (h.0, h.1)) != stamp {
                measured = hash_file(&m.file).and_then(|h| stamp.map(|(len, at)| (len, at, h)));
            }
            let key = {
                let mut core = self.lock();
                let hash = measured.as_ref().map(|h| h.2.clone()).unwrap_or_default();
                if let Some(lease) = core.brain_lease_id() {
                    let attempt = (lease, hash.clone());
                    if !hash.is_empty() && core.brain_runtime_key().is_none() && tried.as_ref() != Some(&attempt) {
                        if let Err(e) = core.brain_load_model(&m.id, &m.version, &hash) {
                            eprintln!("heartd: model loader: {e}");
                        }
                        tried = Some(attempt);
                        self.persist(&mut core);
                    }
                }
                // Out only while the file is the one measured and the lease names it.
                core.brain_runtime_key()
                    .filter(|_| !hash.is_empty() && core.brain_model_loadable(&m.id, &m.version, &hash))
            };
            if key != written {
                let ok = match key {
                    Some(k) => write_atomic(&m.key_file, crate::crypto::b64url(&k).as_bytes()).is_ok(),
                    None => fs::remove_file(&m.key_file).is_ok() || !m.key_file.exists(),
                };
                if ok {
                    written = key;
                }
            }
            std::thread::sleep(Duration::from_millis(100));
        }
    }

    /// The software Warden: its own monotonic counter, and its local inputs
    /// and output. Never returns.
    fn warden_loop(self: Arc<Self>) {
        let Some(w) = &self.cfg.warden else { return };
        let start = std::time::Instant::now();
        let one = |p: &Option<std::path::PathBuf>| {
            p.as_ref().is_some_and(|f| fs::read_to_string(f).is_ok_and(|v| v.trim() == "1"))
        };
        let text = |p: &Option<std::path::PathBuf>| {
            p.as_ref().and_then(|f| fs::read_to_string(f).ok()).map(|s| s.trim().to_string()).unwrap_or_default()
        };
        let (mut pressed, mut reset, mut tamper, mut service, mut mrc) =
            (false, false, String::new(), String::new(), false);
        let store = w.store_file.clone().unwrap_or_else(|| w.key_file.with_extension("store"));
        let mut saved_gen = None;
        let mut shown = "";
        loop {
            let mono = u64::try_from(start.elapsed().as_millis()).unwrap_or(u64::MAX);
            {
                let mut core = self.lock();
                core.brain_clock(mono_ms());
                core.warden_clock(mono);
                let now = one(&w.button_file);
                if now && !pressed {
                    core.warden_button();
                }
                pressed = now;
                // The reset input is wired to the Warden: a press is its own
                // presence control, which it counts itself (HEART Warden 1.0,
                // Section 3 rule 8); no flag from the host is passed.
                let now = one(&w.reset_file);
                if now && !reset {
                    core.warden_presence_pressed();
                    if let Err(e) = core.warden_button_reset(None) {
                        eprintln!("heartd: Warden: {e}");
                    }
                }
                reset = now;
                let kind = text(&w.tamper_file);
                if !kind.is_empty() && kind != tamper {
                    core.warden_tamper(&kind);
                }
                tamper = kind;
                let step = text(&w.service_file);
                if step != service {
                    let r = match step.as_str() {
                        "inspected" => core.warden_release(true, None).or(Ok(())),
                        "released" => {
                            core.warden_presence_pressed();
                            core.warden_release(false, None)
                        }
                        _ => Ok(()),
                    };
                    if let Err(e) = r {
                        eprintln!("heartd: Warden: {e}");
                    }
                }
                service = step;
                let now = one(&w.mrc_file);
                if now && !mrc {
                    core.warden_mrc_reached();
                }
                mrc = now;
                // KS-3 (HEART Warden 1.0, Section 12 rule 5): the mission's area
                // and the position, read at every step, so a lease that comes
                // while the machine is still outside is cut again.
                if w.mission_area_file.is_some() || w.position_file.is_some() {
                    let (area, fix) = (text(&w.mission_area_file), text(&w.position_file));
                    core.warden_mission_area(!area.is_empty());
                    let inside = if w.position_file.is_some() && fix != "ok" {
                        None
                    } else {
                        match area.as_str() {
                            "in" => Some(true),
                            "out" => Some(false),
                            _ => None,
                        }
                    };
                    core.warden_position(inside);
                }
                if let Some(f) = &w.receiver_file {
                    if let Ok(body) = fs::read_to_string(f) {
                        let _ = fs::rename(f, f.with_extension("done"));
                        match heart_core::switch::strict_json(&body, false).ok_or(()) {
                            // Only signals: the receiver can carry nothing else.
                            Ok(v)
                                if v.get("signal").is_some() && v.get("lease").is_none() && v.get("lift").is_none() =>
                            {
                                if let Err((_, _, e, _)) = core.brain_signal(&v, now_ms()) {
                                    eprintln!("heartd: Warden receiver: {e}");
                                }
                            }
                            _ => eprintln!("heartd: Warden receiver: ignored, not a signal"),
                        }
                    }
                }
                warden_outputs(
                    &mut core,
                    &store,
                    w.power_file.as_deref(),
                    w.light_file.as_deref(),
                    &mut saved_gen,
                    &mut shown,
                );
                self.persist(&mut core);
            }
            std::thread::sleep(Duration::from_millis(100));
        }
    }

    /// A press of the device's presence button (API Standard 6.3): the one
    /// request waiting for it runs.
    pub fn button_pressed(self: &Arc<Self>) {
        let step = {
            let mut core = self.lock();
            let step = core.button_pressed(now_ms());
            self.persist(&mut core);
            step
        };
        if let Some(effect @ Step::Effect { .. }) = step {
            let rt = self.clone();
            self.spawn(move || {
                let _ = rt.drive(effect, None);
            });
        }
    }

    pub fn host_report(&self, report: &Value) -> Result<(), String> {
        self.lock().host_report(report, now_ms())
    }

    pub fn note(&self, name: &str, category: &str, severity: &str, summary: &str) {
        let mut core = self.lock();
        core.record(name, category, severity, None, summary);
        self.persist(&mut core);
    }

    /// Records what is about to go to a Gateway. Returns the receipt's salt,
    /// which must travel with the message (API Standard 4.5).
    pub fn receipt_to_gateway(&self, gateway: &str, message: &Value) -> Option<String> {
        let level = message["heartprivacy"].as_str().and_then(Level::parse).unwrap_or(Level::Private);
        if level > Level::Public {
            let bytes = message.to_string().into_bytes();
            let (_, salt) =
                self.lock().receipt("gateway", gateway, level, "announce to Gateway", &bytes, serde_json::json!([]));
            return Some(salt);
        }
        None
    }

    pub fn set_jwks_uri(&self, value: &str) {
        self.lock().set_jwks_uri(value);
    }

    pub fn set_endpoint(&self, name: &str, value: &str) {
        self.lock().set_endpoint(name, value);
    }

    /// One MCP message: the Core turns a `tools/call` or `resources/read`
    /// into its API request, which runs here exactly as the same request to
    /// the API would (one gate, HC 6.2.4(1)), and then into the MCP answer.
    pub fn mcp(self: &Arc<Self>, request: heart_core::mcp::McpRequest) -> Response {
        let step = self.lock().mcp(request, now_ms());
        match step {
            heart_core::mcp::McpStep::Reply(r) => r,
            heart_core::mcp::McpStep::Call { request, pending } => {
                let answer = crate::server::wait_for(self, request);
                let mut core = self.lock();
                let r = core.mcp_finish(pending, answer, now_ms());
                self.persist(&mut core);
                r
            }
        }
    }

    /// The RFC 9728 metadata of the MCP endpoint `resource`.
    /// A Card without `auth.issuer` names the issuer whose tokens heartd checks.
    pub fn mcp_resource_metadata(&self, resource: &str) -> Value {
        let mut m = self.lock().mcp_resource_metadata(resource);
        if m["authorization_servers"].as_array().is_some_and(Vec::is_empty) {
            if let Some(i) = &self.cfg.auth.issuer {
                m["authorization_servers"] = serde_json::json!([i]);
            }
        }
        m
    }
}

/// An artifact or update ID as a file name: a UUID, nothing else.
fn artifact_name(id: &str) -> Result<&str, String> {
    let ok = id.len() == 36 && id.bytes().all(|b| b.is_ascii_hexdigit() || b == b'-');
    if ok {
        Ok(id)
    } else {
        Err("not a valid ID".to_string())
    }
}

/// Runs a program without a shell, with extra environment and a time
/// limit. Returns its exit code.
fn run_command(argv: &[String], env: &[(&str, String)], timeout_sec: u64) -> Result<i32, String> {
    let mut command = std::process::Command::new(&argv[0]);
    command.args(&argv[1..]).stdin(std::process::Stdio::null()).stdout(std::process::Stdio::null());
    for (k, v) in env {
        command.env(k, v);
    }
    let mut child = command.spawn().map_err(|e| format!("{}: {e}", argv[0]))?;
    let until = std::time::Instant::now() + Duration::from_secs(timeout_sec.max(1));
    loop {
        match child.try_wait() {
            Ok(Some(status)) => return Ok(status.code().unwrap_or(-1)),
            Ok(None) if std::time::Instant::now() >= until => {
                let _ = child.kill();
                let _ = child.wait();
                return Err(format!("timeout: {} took longer than {timeout_sec} s", argv[0]));
            }
            Ok(None) => std::thread::sleep(Duration::from_millis(20)),
            Err(e) => return Err(format!("{}: {e}", argv[0])),
        }
    }
}

/// Writes through a temporary file and a rename, so power loss at any moment
/// leaves either the old state or the new one.
/// Saves the Core's state atomically (a new file, flushed, then renamed),
/// then the generation kept outside it (API Standard 7.4 rule 9.3): beside
/// it in `<state>.gen`, and, with a Warden, in the Warden's sealed store,
/// which is the one that counts.
/// The Warden's outputs of one beat. Its sealed store, then its generation
/// (in hardware, a monotonic counter), before the heartbeat: a failed save
/// is a hard cut in this very beat. Then the heartbeat (HEART Warden 1.0,
/// Section 4): a new value every beat while the AI may have power, "0"
/// when it must not; the gate opens when the value stops changing, so a
/// hung or killed heartd cuts too, and a failed write is a hard cut and an
/// alarm. Then the machine's light (`green`, `amber` or `red`), after every
/// output of the beat, written when it changes.
pub fn warden_outputs(
    core: &mut Core,
    store: &Path,
    power: Option<&Path>,
    light_file: Option<&Path>,
    saved_gen: &mut Option<u64>,
    shown: &mut &'static str,
) {
    let gen = core.warden_generation();
    if gen != *saved_gen {
        if let (Some(s), Some(g)) = (core.warden_store(), gen) {
            let ok = write_atomic(store, s.to_string().as_bytes()).is_ok()
                && write_atomic(&store.with_extension("gen"), g.to_string().as_bytes()).is_ok();
            if ok {
                *saved_gen = gen;
            } else {
                core.warden_output_failed("cannot save the Warden's store");
            }
        }
    }
    if let Some(f) = power {
        let beat = core.warden_beat();
        let text = beat.map_or_else(|| "0\n".to_string(), |b| format!("{b}\n"));
        if let Err(e) = fs::write(f, text) {
            core.warden_output_failed(&e.to_string());
        }
    }
    if let (Some(f), Some(light)) = (light_file, core.warden_light()) {
        if light != *shown {
            if let Err(e) = fs::write(f, format!("{light}\n")) {
                eprintln!("heartd: Warden light: {e}");
            } else {
                *shown = light;
            }
        }
    }
}

/// The `card` member of a hello or a renewal: `{body, jws}`, the Card's
/// exact bytes as served and the detached compact JWS over them by the
/// identity key (API Standard 10.1 rule 6).
pub fn card_member(body: &[u8], identity: &Identity) -> Value {
    serde_json::json!({"body": String::from_utf8_lossy(body), "jws": identity.detached(body)})
}

/// Signs the record of a move the owner approved, carried in the first
/// renewal at the new Command Center (`move: {record}`), with the system's
/// identity key as the type `move` (API Standard 7.4 rules 17 and 18): the
/// new Command Center's signed evidence of the move.
pub fn sign_move_record(body: &mut Value, identity: &Identity) {
    if let Some(record) = body.pointer("/move/record").cloned() {
        let signature = crate::crypto::b64url(&identity.sign(&heart_core::switch::signed_bytes("move", &record)));
        body["move"]["signature"] = Value::String(signature);
    }
}

pub fn save_state(core: &mut Core, state_file: &Path) {
    if let Err(e) = write_atomic(state_file, &core.snapshot()) {
        eprintln!("heartd: cannot save state: {e}");
        return;
    }
    let generation = core.brain_generation();
    if let Err(e) = write_atomic(&state_file.with_extension("gen"), generation.to_string().as_bytes()) {
        eprintln!("heartd: cannot save the state generation: {e}");
    }
    core.warden_keep_core_generation(generation);
}

pub fn write_atomic(path: &Path, bytes: &[u8]) -> std::io::Result<()> {
    let temporary = path.with_extension("tmp");
    // State can hold private data, so only the owner may read it.
    let mut file = OpenOptions::new().write(true).create(true).truncate(true).mode(0o600).open(&temporary)?;
    file.write_all(bytes)?;
    file.sync_all()?;
    fs::rename(&temporary, path)?;
    if let Some(parent) = path.parent() {
        if let Ok(dir) = File::open(parent) {
            let _ = dir.sync_all();
        }
    }
    Ok(())
}

/// SHA-256 of a file, lower-case hex, read in pieces.
fn hash_file(path: &Path) -> Option<String> {
    use sha2::Digest;
    use std::io::Read;
    let mut f = File::open(path).ok()?;
    let mut h = sha2::Sha256::new();
    let mut buf = vec![0u8; 1 << 16];
    loop {
        let n = f.read(&mut buf).ok()?;
        if n == 0 {
            break;
        }
        h.update(&buf[..n]);
    }
    Some(h.finalize().iter().map(|b| format!("{b:02x}")).collect())
}

/// Background work of the optional modules: probing the outside services
/// declared with a `probe`, and following the product's log.
pub fn start_module_threads(rt: &Arc<Runtime>) {
    if let Some(inv) = &rt.cfg.inventory {
        let probes: Vec<(String, String)> =
            inv.dependencies.iter().filter_map(|d| d.probe.clone().map(|p| (d.id.clone(), p))).collect();
        if !probes.is_empty() {
            let (every, timeout) =
                (inv.probe_every_sec.max(1), Duration::from_millis(inv.probe_timeout_ms.clamp(50, 30_000)));
            let rt = rt.clone();
            std::thread::spawn(move || loop {
                for (id, target) in &probes {
                    use std::net::ToSocketAddrs;
                    let ok = target
                        .to_socket_addrs()
                        .ok()
                        .and_then(|mut a| a.next())
                        .is_some_and(|a| std::net::TcpStream::connect_timeout(&a, timeout).is_ok());
                    rt.dependency_status(id, ok);
                }
                std::thread::sleep(Duration::from_secs(every));
            });
        }
    }
    // Control leases end on time, and the reclaim button and link-loss
    // output (API Standard 13.2 rule 24), every 50 ms.
    if rt.cfg.authority.is_some() {
        let rt = rt.clone();
        std::thread::spawn(move || rt.authority_loop());
    }
    // The machine modules' state, as the controller reports it (13.2 rule 27), every 100 ms.
    if let Some(file) = rt.cfg.machine.as_ref().and_then(|m| m.state_file.clone()) {
        let rt = rt.clone();
        std::thread::spawn(move || {
            let mut last = String::new();
            loop {
                if let Ok(text) = fs::read_to_string(&file) {
                    if text != last {
                        if let Ok(Value::Object(map)) = serde_json::from_str::<Value>(&text) {
                            let mut core = rt.lock();
                            for (module, state) in map {
                                core.machine_state(&module, &state, now_ms());
                            }
                        }
                        last = text;
                    }
                }
                std::thread::sleep(Duration::from_millis(100));
            }
        });
    }
    // The machine's safety system, as its controller reports it (13.2 rule 25), every 100 ms.
    if let Some(s) = &rt.cfg.safety {
        if let Some(file) = s.state_file.clone() {
            let rt = rt.clone();
            std::thread::spawn(move || {
                let mut last = String::new();
                loop {
                    if let Ok(text) = fs::read_to_string(&file) {
                        if text != last {
                            if let Ok(v) = serde_json::from_str::<Value>(&text) {
                                rt.lock().safety_state(&v, now_ms());
                            }
                            last = text;
                        }
                    }
                    std::thread::sleep(Duration::from_millis(100));
                }
            });
        }
    }
    // The software Warden's inputs and output (HEART Warden 1.0), every 100 ms.
    if rt.cfg.brain.as_ref().is_some_and(|b| b.local_model.is_some()) {
        let rt = rt.clone();
        std::thread::spawn(move || rt.local_model_loop());
    }
    if rt.cfg.warden.is_some() {
        let rt = rt.clone();
        std::thread::spawn(move || rt.warden_loop());
    }
    // The presence button: each press, as a change of the file to `1`.
    if let Some(b) = &rt.cfg.button {
        let (rt, file) = (rt.clone(), b.file.clone());
        std::thread::spawn(move || {
            let mut held = false;
            loop {
                let now = fs::read_to_string(&file).is_ok_and(|v| v.trim() == "1");
                if now && !held {
                    rt.button_pressed();
                }
                held = now;
                std::thread::sleep(Duration::from_millis(100));
            }
        });
    }
    // Whether the clock is synchronised, as the host's time service says (module `platform`).
    if let Some(file) = rt.cfg.platform.as_ref().and_then(|p| p.clock_synced_file.clone()) {
        let rt = rt.clone();
        std::thread::spawn(move || loop {
            let _ = rt.host_report(&serde_json::json!({"platform": {"clock": {"synced": file.exists()}}}));
            std::thread::sleep(Duration::from_secs(60));
        });
    }
    let Some(t) = &rt.cfg.telemetry else { return };
    if let Some(path) = t.log_file.clone() {
        let rt = rt.clone();
        std::thread::spawn(move || follow_file(&rt, &path));
    }
    if let Some(unit) = t.journald_unit.clone() {
        let rt = rt.clone();
        std::thread::spawn(move || follow_journal(&rt, &unit));
    }
}

/// A log line's severity, from words such as ERROR or WARN in it.
fn line_severity(line: &str) -> &'static str {
    let upper = line.to_ascii_uppercase();
    if upper.contains("CRIT") || upper.contains("FATAL") || upper.contains("PANIC") {
        "critical"
    } else if upper.contains("ERROR") || upper.contains("ERR ") {
        "error"
    } else if upper.contains("WARN") {
        "warning"
    } else {
        "info"
    }
}

/// Follows a log file from its end, as `tail -F` does: a file that shrinks
/// or is replaced is read again from its start.
fn follow_file(rt: &Arc<Runtime>, path: &Path) {
    use std::io::{BufRead, BufReader, Read, Seek, SeekFrom};
    let mut pos = fs::metadata(path).map_or(0, |m| m.len());
    let mut partial = String::new();
    loop {
        std::thread::sleep(Duration::from_millis(500));
        let Ok(meta) = fs::metadata(path) else { continue };
        if meta.len() < pos {
            pos = 0;
            partial.clear();
        }
        if meta.len() == pos {
            continue;
        }
        let Ok(mut file) = File::open(path) else { continue };
        if file.seek(SeekFrom::Start(pos)).is_err() {
            continue;
        }
        // At most 1 MiB per pass, so a flood cannot starve the Core.
        let mut reader = BufReader::new((&mut file).take(1_048_576));
        let mut line = String::new();
        loop {
            line.clear();
            match reader.read_line(&mut line) {
                Ok(0) | Err(_) => break,
                Ok(n) => {
                    pos += n as u64;
                    if !line.ends_with('\n') {
                        partial.push_str(&line);
                        continue;
                    }
                    partial.push_str(line.trim_end());
                    let text = std::mem::take(&mut partial);
                    if !text.is_empty() {
                        let _ = rt.host_log(&serde_json::json!({"log": text, "severity": line_severity(&text)}));
                    }
                }
            }
        }
    }
}

/// Follows a systemd unit's journal through `journalctl -o json`.
fn follow_journal(rt: &Arc<Runtime>, unit: &str) {
    use std::io::{BufRead, BufReader};
    loop {
        let child = std::process::Command::new("journalctl")
            .args(["-f", "-n", "0", "-o", "json", "-u", unit])
            .stdin(std::process::Stdio::null())
            .stdout(std::process::Stdio::piped())
            .stderr(std::process::Stdio::null())
            .spawn();
        let Ok(mut child) = child else {
            eprintln!("heartd: cannot run journalctl for {unit}");
            return;
        };
        if let Some(out) = child.stdout.take() {
            for line in BufReader::new(out).lines().map_while(Result::ok) {
                let Ok(v) = serde_json::from_str::<Value>(&line) else { continue };
                let Some(message) = v["MESSAGE"].as_str() else { continue };
                // syslog priorities: 0-2 critical, 3 error, 4 warning, else info.
                let severity = match v["PRIORITY"].as_str().and_then(|p| p.parse::<u8>().ok()).unwrap_or(6) {
                    0..=2 => "critical",
                    3 => "error",
                    4 => "warning",
                    _ => "info",
                };
                let _ = rt.host_log(&serde_json::json!({"log": message, "severity": severity}));
            }
        }
        let _ = child.wait();
        std::thread::sleep(Duration::from_secs(5));
    }
}

/// A random UUID (version 4).
pub fn uuid() -> String {
    let mut b = [0u8; 16];
    let _ = getrandom::getrandom(&mut b);
    b[6] = (b[6] & 0x0f) | 0x40;
    b[8] = (b[8] & 0x3f) | 0x80;
    let h: String = b.iter().map(|x| format!("{x:02x}")).collect();
    format!("{}-{}-{}-{}-{}", &h[0..8], &h[8..12], &h[12..16], &h[16..20], &h[20..32])
}
