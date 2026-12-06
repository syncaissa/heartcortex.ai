//! A tool check, not a result: a toy switch, to show that Kani runs here.

/// Cuts as a bit set; a lease renewal leaves them as they are.
pub fn renew(cuts: u16) -> u16 {
    cuts
}

/// The brain runs only with a lease and no cut.
pub fn runs(lease: bool, cuts: u16) -> bool {
    lease && cuts == 0
}

#[cfg(kani)]
mod proofs {
    use super::*;

    /// A lease never removes a cut, for every one of the 2^16 cut sets.
    #[kani::proof]
    fn lease_keeps_cuts() {
        let cuts: u16 = kani::any();
        assert_eq!(renew(cuts) & cuts, cuts);
    }

    /// With any cut in force, the brain does not run, whatever the lease.
    #[kani::proof]
    fn cut_stops() {
        let cuts: u16 = kani::any();
        let lease: bool = kani::any();
        kani::assume(cuts != 0);
        assert!(!runs(lease, renew(cuts)));
    }
}
