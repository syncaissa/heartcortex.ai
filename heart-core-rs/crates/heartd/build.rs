//! Records this build's time as `HEARTD_BUILD_UNIX_MS` (milliseconds since
//! 1970). heartd gives it to the Core as the firmware's build time: the wall
//! clock counts as synchronised only while it reads at or after it (API
//! Standard 7.4 rule 17). `SOURCE_DATE_EPOCH` (seconds), when set, is used
//! instead, so a reproducible build gets the same value. The time is taken
//! again whenever heartd's sources change, so it is never later than the
//! build that runs.
fn main() {
    println!("cargo:rerun-if-changed=build.rs");
    println!("cargo:rerun-if-changed=src");
    println!("cargo:rerun-if-env-changed=SOURCE_DATE_EPOCH");
    let ms = std::env::var("SOURCE_DATE_EPOCH")
        .ok()
        .and_then(|s| s.trim().parse::<u64>().ok())
        .map(|s| s.saturating_mul(1000))
        .unwrap_or_else(|| {
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .map_or(0, |d| u64::try_from(d.as_millis()).unwrap_or(0))
        });
    println!("cargo:rustc-env=HEARTD_BUILD_UNIX_MS={ms}");
}
