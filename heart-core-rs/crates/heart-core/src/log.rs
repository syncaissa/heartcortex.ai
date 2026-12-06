//! Bounded event log.
use crate::vocab::severity_rank;
use alloc::{collections::VecDeque, string::String};
use serde::{Deserialize, Serialize};
use serde_json::Value;

/// A bounded log of message envelopes, ordered by sequence.
///
/// When full it removes the oldest entry of the lowest severity present.
/// `critical` entries go only when nothing else remains, and each such loss
/// is counted in `critical_lost`.
#[derive(Debug, Default, Serialize, Deserialize)]
pub struct BoundedLog {
    entries: VecDeque<(u64, u8, Value)>,
    capacity: usize,
    next: u64,
    /// Non-critical entries dropped to make room.
    pub dropped: u64,
    /// Critical entries lost because only critical entries remained.
    pub critical_lost: u64,
}

impl BoundedLog {
    /// Creates a log holding at most `capacity` entries.
    pub fn new(capacity: usize) -> Self {
        Self { entries: VecDeque::new(), capacity: capacity.max(1), next: 0, dropped: 0, critical_lost: 0 }
    }

    /// The sequence number the next entry will receive.
    pub fn next_sequence(&self) -> u64 {
        self.next
    }

    /// Adds an entry, returning its sequence number.
    pub fn push(&mut self, severity: &str, entry: Value) -> u64 {
        let rank = severity_rank(severity);
        if self.entries.len() >= self.capacity {
            let lowest = self.entries.iter().map(|e| e.1).min().unwrap_or(0);
            if let Some(at) = self.entries.iter().position(|e| e.1 == lowest) {
                self.entries.remove(at);
                if lowest >= 3 {
                    self.critical_lost += 1;
                } else {
                    self.dropped += 1;
                }
            }
        }
        let sequence = self.next;
        self.entries.push_back((sequence, rank, entry));
        self.next += 1;
        sequence
    }

    /// Entries after `cursor`, at most `limit`, with the cursor to continue
    /// from and whether any were lost to the bound.
    pub fn after(&self, cursor: Option<u64>, limit: usize) -> (alloc::vec::Vec<&Value>, Option<String>, bool) {
        let start = cursor.map_or(0, |c| c + 1);
        let mut gap = false;
        let mut expected = start;
        let mut out = alloc::vec::Vec::new();
        let mut last = None;
        let mut more = false;
        for (seq, _, value) in self.entries.iter().filter(|e| e.0 >= start) {
            if out.len() == limit {
                more = true;
                break;
            }
            gap |= *seq != expected;
            expected = seq + 1;
            last = Some(*seq);
            out.push(value);
        }
        gap |= out.is_empty() && self.next > start;
        (out, last.filter(|_| more).map(|s| alloc::format!("{s}")), gap)
    }

    /// Every entry held, to change in place (an erasure rewrites them).
    pub fn values_mut(&mut self) -> impl Iterator<Item = &mut Value> {
        self.entries.iter_mut().map(|e| &mut e.2)
    }

    /// Number of entries held.
    pub fn len(&self) -> usize {
        self.entries.len()
    }

    /// True when empty.
    pub fn is_empty(&self) -> bool {
        self.entries.is_empty()
    }
}

#[cfg(test)]
mod tests {
    use super::BoundedLog;
    use serde_json::json;

    #[test]
    fn drops_lowest_severity_first() {
        let mut log = BoundedLog::new(3);
        log.push("critical", json!(0));
        log.push("info", json!(1));
        log.push("warning", json!(2));
        log.push("info", json!(3));
        let (all, _, gap) = log.after(None, 10);
        assert_eq!(all, [&json!(0), &json!(2), &json!(3)]);
        assert!(gap);
        assert_eq!(log.dropped, 1);
        assert_eq!(log.critical_lost, 0);
    }

    #[test]
    fn counts_critical_loss_only_when_nothing_else_remains() {
        let mut log = BoundedLog::new(2);
        for i in 0..5 {
            log.push("critical", json!(i));
        }
        assert_eq!(log.len(), 2);
        assert_eq!(log.critical_lost, 3);
    }

    #[test]
    fn pages_with_a_cursor() {
        let mut log = BoundedLog::new(10);
        for i in 0..5 {
            log.push("info", json!(i));
        }
        let (page, next, gap) = log.after(None, 2);
        assert_eq!(page.len(), 2);
        assert_eq!(next.as_deref(), Some("1"));
        assert!(!gap);
        let (page, next, _) = log.after(Some(3), 2);
        assert_eq!(page, [&json!(4)]);
        assert_eq!(next, None);
    }
}
