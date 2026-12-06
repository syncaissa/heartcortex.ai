//! The Recall tier: finding an operation with no model.
use alloc::{collections::BTreeSet, string::String, vec::Vec};

/// Scores below this are treated as no match.
pub const THRESHOLD: f64 = 0.25;
/// Maximum candidates passed to a model.
pub const SHORTLIST: usize = 8;
/// Operations plain language may never reach (Core Standard, Section 6.2).
pub const NOT_SERVED: &[&str] = &["postTendingProposals"];

const STOP: &[&str] = &[
    "a", "an", "the", "to", "of", "for", "in", "on", "at", "is", "are", "was", "were", "be", "it", "its", "i", "me",
    "my", "we", "you", "your", "do", "does", "did", "can", "what", "which", "who", "how", "much", "many", "any", "all",
    "this", "that", "with", "by", "from", "please", "show", "give", "get", "set", "now", "right", "and", "or", "as",
    "have", "has",
];

/// One thing the Core can be asked for.
#[derive(Clone, Debug)]
pub struct Entry {
    /// Operation ID, capability or property name.
    pub name: String,
    /// Summary and phrases.
    pub texts: Vec<String>,
}

/// Normalises text to a set of stems.
pub fn tokens(text: &str) -> BTreeSet<String> {
    let lower = text.to_ascii_lowercase();
    lower
        .split(|c: char| !c.is_ascii_alphanumeric())
        .filter(|w| !w.is_empty() && !STOP.contains(w))
        .map(|w| {
            for suffix in ["ing", "ed", "es", "s"] {
                if w.ends_with(suffix) && w.len() - suffix.len() >= 3 {
                    return String::from(&w[..w.len() - suffix.len()]);
                }
            }
            String::from(w)
        })
        .collect()
}

/// Ranks every entry against a request, best first.
pub fn rank<'a>(text: &str, entries: &'a [Entry]) -> Vec<(f64, &'a str)> {
    let want = tokens(text);
    let mut scored: Vec<(f64, &str)> = entries
        .iter()
        .map(|entry| {
            let mut best = 0.0_f64;
            for t in &entry.texts {
                let have = tokens(t);
                if !have.is_empty() {
                    let shared = want.intersection(&have).count() as f64;
                    let denominator = libm::sqrt(have.len() as f64) * libm::sqrt(want.len().max(1) as f64);
                    best = best.max(shared / denominator);
                }
            }
            (best, entry.name.as_str())
        })
        .collect();
    scored.sort_by(|a, b| b.0.total_cmp(&a.0).then(a.1.cmp(b.1)));
    scored
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::Value;

    fn published_entries() -> Vec<Entry> {
        let index: Value = serde_json::from_str(crate::API_INDEX).unwrap();
        let mut entries: Vec<Entry> = index["operations"]
            .as_array()
            .unwrap()
            .iter()
            .filter(|o| !NOT_SERVED.contains(&o["id"].as_str().unwrap()))
            .map(|o| {
                let mut texts = alloc::vec![String::from(o["summary"].as_str().unwrap())];
                texts.extend(o["phrases"].as_array().unwrap().iter().map(|p| String::from(p.as_str().unwrap())));
                Entry { name: String::from(o["id"].as_str().unwrap()), texts }
            })
            .collect();
        let custom: Vec<Value> =
            serde_json::from_str(include_str!("../../../examples/pump-station/recall-custom.json")).unwrap();
        for d in custom {
            entries.push(Entry {
                name: String::from(d["name"].as_str().unwrap()),
                texts: alloc::vec![
                    String::from(d["title"].as_str().unwrap_or("")),
                    String::from(d["description"].as_str().unwrap()),
                ],
            });
        }
        entries
    }

    /// Ranking must agree with the independent Python implementation.
    #[test]
    fn matches_the_published_vectors() {
        let entries = published_entries();
        let vectors: Vec<Value> =
            serde_json::from_str(include_str!("../../../spec/1.0/conformance/recall.json")).unwrap();
        assert_eq!(vectors.len(), 53);
        for v in &vectors {
            let ranked = rank(v["text"].as_str().unwrap(), &entries);
            let names: Vec<&str> = ranked.iter().take(SHORTLIST).filter(|r| r.0 > 0.0).map(|r| r.1).collect();
            let expected: Vec<&str> = v["ranked"].as_array().unwrap().iter().map(|n| n.as_str().unwrap()).collect();
            assert_eq!(names, expected, "request {:?}", v["text"]);
        }
    }
}
