//! The watchdog: restarts a dead or hung Core, with back-off, then gives up.
//!
//! Giving up leaves the Core off. The product it watches keeps running.
use crate::config::Config;
use std::path::Path;
use std::process::Command;
use std::time::{Duration, Instant, SystemTime};

pub fn run(cfg: &Config, config_path: &Path) -> Result<(), String> {
    let heartbeat = cfg.supervisor.heartbeat_file.as_ref().ok_or("supervise needs supervisor.heartbeat_file")?;
    let exe = std::env::current_exe().map_err(|e| e.to_string())?;
    let hung_after = Duration::from_secs(cfg.supervisor.hung_after_sec);
    let window = Duration::from_secs(cfg.supervisor.window_sec);
    let mut restarts: Vec<Instant> = Vec::new();
    let mut wait = Duration::from_secs(1);
    loop {
        let mut child = Command::new(&exe).arg("run").arg(config_path).spawn().map_err(|e| e.to_string())?;
        let started = Instant::now();
        eprintln!("watchdog: started Core, pid {}", child.id());
        let reason = loop {
            std::thread::sleep(Duration::from_millis(500));
            if let Some(status) = child.try_wait().map_err(|e| e.to_string())? {
                if status.success() {
                    return Ok(());
                }
                break "exited";
            }
            let age = std::fs::metadata(heartbeat)
                .and_then(|m| m.modified())
                .ok()
                .and_then(|t| SystemTime::now().duration_since(t).ok());
            if started.elapsed() > hung_after && age.is_none_or(|a| a > hung_after) {
                let _ = child.kill();
                let _ = child.wait();
                break "hung";
            }
        };
        restarts.retain(|t| t.elapsed() < window);
        restarts.push(Instant::now());
        if restarts.len() as u32 > cfg.supervisor.max_restarts {
            eprintln!("watchdog: Core {reason} too often; leaving it off");
            return Ok(());
        }
        if started.elapsed() > window {
            wait = Duration::from_secs(1);
        }
        eprintln!("watchdog: Core {reason}; restarting in {}s", wait.as_secs());
        std::thread::sleep(wait);
        wait = (wait * 2).min(Duration::from_secs(60));
    }
}
