// SPDX-License-Identifier: Apache-2.0
//! Bounded proofs (Kani) about the Core's kill-switch state, on the code as
//! written in `heart-core/src/switch.rs` (API Standard 7.4 rules 9.7, 9.8,
//! 9.9, 10.6, 11.1, 13.1 and 13.2):
//!
//! * the device ring's window arithmetic cannot overflow, and the clock drops
//!   exactly the records whose age reached 365 days, keeping the others aged
//!   by the step; every window count is the number of records younger than it;
//! * the bucket of a broad cut is below 10,000;
//! * a held Lift's timer saturates, its seconds left never pass its hold (the
//!   hour, or a one-person safety Lift's 24 hours), and it acts exactly when
//!   it reaches its hold (if its cut's veto epoch is unchanged);
//! * the freshness test of a log proof (rule 10.6) cannot overflow: a head
//!   counts exactly when it is at most an hour older than the trusted time;
//! * the drills ended by their salt (rule 9.7) cannot overflow their window:
//!   the clock keeps exactly those younger than 30 days, aged by the step,
//!   and the day count is at most the month count;
//! * a Merkle inclusion path (rule 9.9 `reach`, rule 10.2) of the wrong length
//!   is always rejected: a path is taken only if its length is the one the
//!   index and the tree size give (RFC 9162), for trees of up to 65,536 leaves;
//! * a passkey's key kind (rule 13) never panics, for every `alg` and every
//!   key of up to 66 bytes: Ed25519 exactly for 32 bytes with `alg` -8 or none,
//!   P-256 exactly for the 65-byte uncompressed point with `alg` -7.
//!
//! Kani also checks every arithmetic operation for overflow and every index
//! for bounds on the way.
#![cfg(kani)]

use heart_core::switch::{
    bucket, fresh, passkey_key, PasskeyKey, root_from_path, CutEntry, CutSet, HeldLift, RingItem, CAP_KEEP_MS, CAP_WINDOWS, COOLING_MS,
    DRILL_WINDOW_MS, FRESH_MS, SINGLE_PERSON_WAIT_MS,
};

/// The ring on the monotonic clock (rule 11.1): records of any ages below
/// 365 days, any step.
#[kani::proof]
#[kani::unwind(5)]
fn ring_window_arithmetic() {
    let ages: [u64; 3] = kani::any();
    let n: usize = kani::any();
    kani::assume(n <= 3);
    let mut s = CutSet::default();
    for a in ages.iter().take(n) {
        kani::assume(*a < CAP_KEEP_MS);
        s.cap_ring.push(RingItem { key: String::new(), id: String::new(), age_ms: *a });
    }
    let ms: u64 = kani::any();
    kani::assume(ms > 0);
    s.elapse_all(ms);
    let mut kept = 0;
    for a in ages.iter().take(n) {
        let aged = a.saturating_add(ms);
        if aged < CAP_KEEP_MS {
            assert!(s.cap_ring[kept].age_ms == aged);
            kept += 1;
        }
    }
    assert!(s.cap_ring.len() == kept);
    let caps = s.caps();
    for (k, (w, _)) in CAP_WINDOWS.iter().enumerate() {
        assert!(caps[k] == s.cap_ring.iter().filter(|r| r.age_ms < *w).count());
    }
}

/// A broad cut's bucket (rule 9.8) is below 10,000, for every signer key.
#[kani::proof]
fn bucket_below_10000() {
    let key: [u8; 32] = kani::any();
    assert!(bucket(&key, "00000000-0000-4000-8000-000000000000", "com.acme.greenhouse") < 10_000);
}

/// A held Lift (rules 13.1 and 13.2): the timer saturates, the seconds left
/// are at most its hold (the hour, or 24 hours) and never 0 before it, and
/// the clock acts it exactly at its hold, removing its cut when the veto
/// epoch is unchanged.
#[kani::proof]
#[kani::unwind(3)]
fn hold_timer() {
    let age: u64 = kani::any();
    let epoch: u64 = kani::any();
    let held_epoch: u64 = kani::any();
    let alone: bool = kani::any();
    let wait_ms = if alone { SINGLE_PERSON_WAIT_MS } else { 0 };
    let h = HeldLift { cut: String::from("c"), epoch: held_epoch, age_ms: age, wait_ms, ..HeldLift::default() };
    let hold = if alone { SINGLE_PERSON_WAIT_MS } else { COOLING_MS };
    assert!(h.wait() == hold);
    let secs = h.cooling_sec();
    assert!(secs <= hold / 1000);
    assert!((secs == 0) == (age >= hold));
    let mut s = CutSet::default();
    s.cuts.push(CutEntry { id: String::from("c"), epoch, ..CutEntry::default() });
    s.held.push(h);
    let ms: u64 = kani::any();
    kani::assume(ms > 0);
    let (_, acted) = s.elapse_all(ms);
    let aged = age.saturating_add(ms);
    if aged >= hold {
        assert!(s.held.is_empty());
        assert!((acted.len() == 1) == (epoch == held_epoch));
        assert!(s.cuts.is_empty() == (epoch == held_epoch));
    } else {
        assert!(s.held.len() == 1 && s.held[0].age_ms == aged);
        assert!(acted.is_empty() && s.cuts.len() == 1);
    }
}

/// The freshness test (rule 10.6), for every head time and trusted time: no
/// overflow, and a head counts exactly when there is no trusted time yet or
/// the head is at most an hour older than it (a head dated later counts).
#[kani::proof]
fn freshness_exact() {
    let head: u64 = kani::any();
    let trusted: u64 = kani::any();
    let exact = trusted == 0 || u128::from(head) + u128::from(FRESH_MS) >= u128::from(trusted);
    assert!(fresh(head, trusted) == exact);
    assert!(fresh(head, trusted) == (trusted == 0 || trusted <= head || trusted - head <= FRESH_MS));
}

/// The drills ended by their salt (rule 9.7): for any ages below 30 days and
/// any step, the clock keeps exactly the drills younger than 30 days, each
/// aged by the step, in order; the counts are (younger than a day, all).
#[kani::proof]
#[kani::unwind(5)]
fn drill_window() {
    let ages: [u64; 3] = kani::any();
    let n: usize = kani::any();
    kani::assume(n <= 3);
    let mut s = CutSet::default();
    for a in ages.iter().take(n) {
        kani::assume(*a < DRILL_WINDOW_MS);
        s.drills.push(*a);
    }
    let ms: u64 = kani::any();
    kani::assume(ms > 0);
    s.elapse_all(ms);
    let mut kept = 0;
    let mut day = 0;
    for a in ages.iter().take(n) {
        let aged = a.saturating_add(ms);
        if aged < DRILL_WINDOW_MS {
            assert!(s.drills[kept] == aged);
            kept += 1;
            if aged < 24 * 3_600_000 {
                day += 1;
            }
        }
    }
    assert!(s.drills.len() == kept);
    assert!(s.drill_counts() == (day, kept));
}

/// The length of an RFC 9162 inclusion path for leaf `index` of a tree of
/// `size` leaves, from its definition: split at the largest power of two
/// below the size, one hash per level.
fn path_len(index: u64, size: u64) -> usize {
    let (mut m, mut n, mut len) = (index, size, 0);
    while n > 1 {
        let k = 1u64 << (63 - (n - 1).leading_zeros());
        if m < k {
            n = k;
        } else {
            m -= k;
            n -= k;
        }
        len += 1;
    }
    len
}

/// The hash of an interior node, replaced in this proof: whether a path is
/// taken never depends on the hashes, only on its length.
fn any_node(_l: &[u8; 32], _r: &[u8; 32]) -> [u8; 32] {
    kani::any()
}

/// A Merkle inclusion path (rules 9.9 and 10.2), for every tree of up to
/// 65,536 leaves, every leaf index and every path of up to 17 hashes (the
/// longest right path has 16): it gives a root only if the index is in the tree and
/// the path's length is the one they give, so a path of the wrong length is
/// always rejected. The walk depends on the size only through its bits, so
/// larger trees take the same steps.
#[kani::proof]
#[kani::stub(heart_core::switch::node_hash, any_node)]
#[kani::unwind(19)]
fn merkle_path_length() {
    let index: u64 = kani::any();
    let size: u64 = kani::any();
    kani::assume(size <= 65_536 && index <= 65_536);
    let len: usize = kani::any();
    kani::assume(len <= 17);
    let path = [[0u8; 32]; 17];
    let got = root_from_path(index, size, [0u8; 32], &path[..len]);
    if index >= size {
        assert!(got.is_none());
    } else {
        assert!(got.is_some() == (len == path_len(index, size)));
    }
}

/// A passkey entry's `alg` and raw key name its kind (API Standard 7.4 rule
/// 13): for every `alg` (or none) and every key of up to 66 bytes, the
/// dispatch never panics, and names Ed25519 exactly for 32 bytes under `alg`
/// -8 or none, P-256 exactly for 65 bytes starting `0x04` under `alg` -7.
#[kani::proof]
fn passkey_key_dispatch() {
    let bytes: [u8; 66] = kani::any();
    let len: usize = kani::any();
    kani::assume(len <= 66);
    let alg: Option<i64> = kani::any();
    let key = &bytes[..len];
    let kind = passkey_key(alg, key);
    assert!((kind == Some(PasskeyKey::Ed25519)) == (len == 32 && matches!(alg, None | Some(-8))));
    assert!((kind == Some(PasskeyKey::P256)) == (len == 65 && bytes[0] == 4 && alg == Some(-7)));
}
