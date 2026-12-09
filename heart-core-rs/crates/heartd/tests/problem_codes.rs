//! Every error the reference implementation emits uses a code of the API
//! Standard's error table (Section 5.6) with a status that table allows
//! (HC 14.5.6(1) and HC 14.5.6(1)(a)).
//!
//! The test reads the source of every crate and collects each literal
//! `(status, "code")` pair, as passed to `problem`, `fail`, `refuse` and the
//! error tuples that end in them. The codes the hazard checks hand to
//! `fail(409, code, ..)` are collected from `hazard.rs`. The table is kept
//! here, checked against `problem.schema.json` (spec/1.0), and against the
//! API Standard itself when the specification folder sits next to this
//! repository.

use std::collections::{BTreeMap, BTreeSet};
use std::fs;
use std::path::{Path, PathBuf};

/// API Standard 1.0, Section 5.6: each code with the statuses HC 14.5.6(1)
/// allows (its row's status, then the statuses its Exceptions add).
const TABLE: &[(&str, &[u16])] = &[
    ("invalid-request", &[400, 413, 416]),
    ("unsupported-version", &[400]),
    ("unauthenticated", &[401]),
    ("insufficient-clearance", &[403]),
    ("capability-not-allowed", &[403]),
    ("presence-required", &[403]),
    ("presence-invalid", &[403]),
    ("token-not-bound", &[401]),
    ("signature-required", &[403]),
    ("signature-invalid", &[403]),
    ("identity-changed", &[409]),
    ("valve-blocked", &[403]),
    ("autonomy-stopped", &[409]),
    ("guard-failed", &[409]),
    ("precondition-failed", &[409]),
    ("arm-expired", &[409]),
    ("not-qualified", &[403]),
    ("expired", &[409]),
    ("locked-out", &[409]),
    ("not-control-holder", &[409]),
    ("invariant-failed", &[409]),
    ("lineage-exceeded", &[403]),
    ("agent-ended", &[409]),
    ("plan-required", &[409]),
    ("caller-not-allowed", &[403]),
    ("not-found", &[404]),
    ("conflict", &[409]),
    ("idempotency-conflict", &[422]),
    ("out-of-range", &[422]),
    ("cannot-undo", &[422]),
    ("budget-exceeded", &[429]),
    ("rate-limited", &[429]),
    ("internal-error", &[500]),
    ("native-failed", &[502]),
    ("native-timeout", &[504]),
    ("not-implemented", &[501]),
    ("model-unavailable", &[503]),
    ("system-unreachable", &[502, 503, 504]),
];

fn table() -> BTreeMap<String, BTreeSet<u16>> {
    TABLE.iter().map(|(c, s)| ((*c).to_string(), s.iter().copied().collect())).collect()
}

fn repo() -> PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR")).join("../..")
}

fn rust_files(dir: &Path, out: &mut Vec<PathBuf>) {
    let Ok(entries) = fs::read_dir(dir) else { return };
    for e in entries.flatten() {
        let p = e.path();
        if p.is_dir() {
            rust_files(&p, out);
        } else if p.extension().is_some_and(|x| x == "rs") {
            out.push(p);
        }
    }
}

/// Every `(<4xx or 5xx>, "<code>"` in `text`, whitespace and newlines allowed.
fn pairs(text: &str) -> Vec<(u16, String, usize)> {
    let b = text.as_bytes();
    let mut out = Vec::new();
    let mut i = 0;
    while i < b.len() {
        if b[i] == b'(' {
            let mut j = i + 1;
            while j < b.len() && b[j].is_ascii_whitespace() {
                j += 1;
            }
            if j + 3 <= b.len()
                && (b[j] == b'4' || b[j] == b'5')
                && b[j + 1].is_ascii_digit()
                && b[j + 2].is_ascii_digit()
                && !(j + 3 < b.len() && (b[j + 3].is_ascii_alphanumeric() || b[j + 3] == b'_'))
            {
                let status: u16 = text[j..j + 3].parse().unwrap();
                let mut k = j + 3;
                while k < b.len() && b[k].is_ascii_whitespace() {
                    k += 1;
                }
                if k < b.len() && b[k] == b',' {
                    k += 1;
                    while k < b.len() && b[k].is_ascii_whitespace() {
                        k += 1;
                    }
                    if k < b.len() && b[k] == b'"' {
                        let end = text[k + 1..].find('"').map(|e| k + 1 + e);
                        if let Some(end) = end {
                            let code = &text[k + 1..end];
                            if !code.is_empty() && code.bytes().all(|c| c.is_ascii_lowercase() || c == b'-') {
                                let line = text[..i].matches('\n').count() + 1;
                                out.push((status, code.to_string(), line));
                            }
                        }
                    }
                }
            }
        }
        i += 1;
    }
    out
}

#[test]
fn every_emitted_error_code_is_in_the_api_table_with_an_allowed_status() {
    let table = table();
    let mut files = Vec::new();
    for krate in ["heart-core", "heartd", "heart-wasm"] {
        rust_files(&repo().join("crates").join(krate).join("src"), &mut files);
    }
    files.sort();
    let mut seen = 0;
    let mut bad = Vec::new();
    for f in &files {
        let text = fs::read_to_string(f).unwrap();
        for (status, code, line) in pairs(&text) {
            seen += 1;
            match table.get(&code) {
                None => bad.push(format!("{}:{line}: code {code:?} is not in API Standard 5.6", f.display())),
                Some(allowed) if !allowed.contains(&status) => bad.push(format!(
                    "{}:{line}: {code} sent with {status}, API Standard 5.6 allows {allowed:?}",
                    f.display()
                )),
                Some(_) => {}
            }
        }
    }
    // The hazard checks name their code; api.rs sends it with fail(409, code, ..).
    let hazard = fs::read_to_string(repo().join("crates/heart-core/src/hazard.rs")).unwrap();
    for code in ["guard-failed", "precondition-failed"] {
        assert!(hazard.contains(&format!("\"{code}\"")), "hazard.rs no longer names {code}");
        assert!(table[code].contains(&409), "{code} is not 409 in the table");
    }
    assert!(seen > 400, "the scan found only {seen} (status, code) pairs: the call style changed");
    assert!(bad.is_empty(), "error codes outside API Standard 5.6:\n{}", bad.join("\n"));
}

fn schema_codes(path: &Path) -> Option<BTreeSet<String>> {
    let schema: serde_json::Value = serde_json::from_str(&fs::read_to_string(path).ok()?).unwrap();
    Some(
        schema["properties"]["code"]["enum"]
            .as_array()
            .unwrap()
            .iter()
            .map(|v| v.as_str().unwrap().to_string())
            .collect(),
    )
}

/// The specification's `problem.schema.json` lists exactly the table's codes;
/// the copy in spec/1.0 (synced by scripts/sync-spec.sh) lists no other code.
#[test]
fn the_table_is_the_problem_schema_enum() {
    let codes: BTreeSet<String> = table().into_keys().collect();
    let copy = schema_codes(&repo().join("spec/1.0/schemas/problem.schema.json")).unwrap();
    assert!(copy.is_subset(&codes), "spec/1.0 problem.schema.json has codes outside 5.6: {:?}", &copy - &codes);
    let spec = repo().join("../specification_heartcortex/Version1/schemas/1.1/problem.schema.json");
    if let Some(enumerated) = schema_codes(&spec) {
        assert_eq!(codes, enumerated, "the 5.6 table here and the specification's problem.schema.json differ");
    }
}

/// When the specification sits next to this repository, the table above is
/// the API Standard's: each row's status, plus the statuses in backticks that
/// its Meaning cell adds (the Exceptions of HC 14.5.6(1)).
#[test]
fn the_table_is_the_api_standard_table() {
    let doc = repo().join("../specification_heartcortex/Version1/HEART-API-Standard-1.0.md");
    let Ok(text) = fs::read_to_string(&doc) else {
        eprintln!("skipped: {} not found", doc.display());
        return;
    };
    let start = text.find("### 5.6 Errors").expect("Section 5.6");
    let section = &text[start..start + text[start..].find("\n## ").unwrap()];
    let mut from_doc: BTreeMap<String, BTreeSet<u16>> = BTreeMap::new();
    for line in section.lines() {
        let cells: Vec<&str> = line.split('|').map(str::trim).collect();
        if cells.len() < 5 || !cells[1].starts_with('`') {
            continue;
        }
        let Ok(status) = cells[2].parse::<u16>() else { continue };
        let code = cells[1].trim_matches('`').to_string();
        let mut set = BTreeSet::from([status]);
        for part in cells[3].split('`').skip(1).step_by(2) {
            if let Ok(s) = part.parse::<u16>() {
                set.insert(s);
            }
        }
        from_doc.insert(code, set);
    }
    assert_eq!(table(), from_doc, "the table in this test differs from API Standard 5.6");
}
