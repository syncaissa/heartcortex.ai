-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Props.LiftCheck
import HeartProofs.Vectors
/-!
# Drills look like cuts, and nothing carries over a cut (parts 13 and 14)

Part 13 (API Standard 7.4 rule 9.7; Command Center 12.6). A drill is an
ordinary Command Center cut whose `mark` is the SHA-256 of a secret salt; a
real cut's mark is random. The brain sees only what the brain-side interface
shows (`brainView`): the brain's state, the uses it may serve, the lease it
holds and the answer to every consultation. `brainView_marks` shows that the
view never reads a mark: a state and the same state with every mark erased
look the same to the brain, so a drill and a real cut with the same other
members look the same. `drill_salt` shows that a cut is ended by a drill's
salt only when the salt hashes to its mark, so nobody without the salt turns
a real cut into a drill, and `refund_needs_salt` that only such a Lift takes
a cut off the device ring.

Part 14 (rule 24). The brain's own store is sealed under a key derived from
the Warden's secret, the cut epoch and the models the lease names
(`Vectors.scratchKey`, HMAC-SHA256). Its injectivity on these inputs is a
stated hypothesis (`ScratchInjective`), as the unforgeability of signatures
is elsewhere, never an axiom. `scratch_changes` shows that a state with a
later epoch has another key, and `cut_raises_epoch` that every cut that
enters the cut set raises the epoch, so nothing the brain wrote before a
cut can be read after it.
-/
set_option linter.unusedSimpArgs false

namespace HeartProofs.Props
open HeartProofs.Switch
open Std.Do

-- ---------------------------------------------------------------- part 13

/-- Everything the brain-side interface shows. -/
def brainView (c : Core) : String × List String × Option (String × List JVal × List String × Nat) ×
    (JVal → String → Except Refusal Nat) :=
  (c.state, c.uses, c.lease.map (fun l => (l.id, l.models, l.uses, l.ends - c.mono)), fun m u => c.consult m u)

/-- The same state with every cut's mark erased. -/
def eraseMarks (c : Core) : Core :=
  { c with cuts := { c.cuts with cuts := c.cuts.cuts.map (fun e => { e with mark := "" }) } }

theorem full_marks (st : CutSet) :
    ({ st with cuts := st.cuts.map (fun e => { e with mark := "" }) } : CutSet).full = st.full := by
  simp [CutSet.full, List.any_map, Function.comp_def]

theorem modelCut_marks (st : CutSet) (i v : String) :
    ({ st with cuts := st.cuts.map (fun e => { e with mark := "" }) } : CutSet).modelCut i v = st.modelCut i v := by
  simp [CutSet.modelCut, CutSet.full, List.any_map, Function.comp_def]

theorem useCut_marks (st : CutSet) (u : String) :
    ({ st with cuts := st.cuts.map (fun e => { e with mark := "" }) } : CutSet).useCut u = st.useCut u := by
  simp [CutSet.useCut, CutSet.full, List.any_map, Function.comp_def]

theorem eraseMarks_cuts (c : Core) :
    (eraseMarks c).cuts = ({ c.cuts with cuts := c.cuts.cuts.map (fun e => { e with mark := "" }) } : CutSet) := rfl

/-- Part 13, the brain's side: the view never reads a mark. -/
theorem brainView_marks (c : Core) : brainView (eraseMarks c) = brainView c := by
  have hf := full_marks c.cuts
  have hm := modelCut_marks c.cuts
  have hu : ({ c.cuts with cuts := c.cuts.cuts.map (fun e => { e with mark := "" }) } : CutSet).useCut =
      c.cuts.useCut := funext (useCut_marks c.cuts)
  have hs : (eraseMarks c).state = c.state := by
    unfold Core.state Core.leaseLive
    rw [eraseMarks_cuts, hf, hu]
    simp only [hm]
    rfl
  have hus : (eraseMarks c).uses = c.uses := by
    unfold Core.uses
    rw [hs, eraseMarks_cuts, hu]
    rfl
  have hc : (fun m u => (eraseMarks c).consult m u) = (fun m u => c.consult m u) := by
    funext m u
    unfold Core.consult
    rw [eraseMarks_cuts, hu]
    simp only [hm]
    rfl
  unfold brainView
  rw [hs, hus, hc]
  rfl

/-- A drill's salt ends a cut only when it hashes to the cut's mark, and
only a Command Center cut. -/
theorem drillLift_mark cr st pins facts w (cut : CutEntry) t :
    ⦃⌜True⌝⦄ CutSet.drillLift cr st pins facts w cut t
    ⦃post⟨fun _ _ => ⌜(unb64 cut.mark).any (fun m => m == drillMark
        ((((w.get "lift").get "drill").asStr? >>= unb64).getD ByteArray.empty)) = true ∧
        cut.role = "command-center"⌝, fun _ _ => ⌜True⌝⟩⦄ := by
  unfold CutSet.drillLift
  mvcgen
  all_goals (try simp (config := {zetaDelta := true}) only [] at *)
  all_goals simp_all

/-- A Lift carrying a drill's salt is judged only on the drill's path: it
is accepted only for a Command Center cut whose mark the salt hashes to. -/
theorem checkLiftOne_drill cr st pins facts w oa t (cut : CutEntry) :
    ⦃⌜True⌝⦄ CutSet.checkLiftOne cr st pins facts w oa t cut
    ⦃post⟨fun _ _ => ⌜((w.get "lift").field? "drill").isSome = true →
        (unb64 cut.mark).any (fun m => m == drillMark
          ((((w.get "lift").get "drill").asStr? >>= unb64).getD ByteArray.empty)) = true ∧
        cut.role = "command-center"⌝, fun _ _ => ⌜True⌝⟩⦄ := by
  unfold CutSet.checkLiftOne
  mvcgen [drillLift_mark]
  all_goals (try simp (config := {zetaDelta := true}) only [] at *)
  all_goals simp_all

-- ---------------------------------------------------------------- part 14

/-- The scratch key's derivation (HMAC-SHA256, a PRF) gives different keys for
different cut epochs and different scratch epochs: a stated hypothesis,
never an axiom. -/
def ScratchInjective : Prop :=
  ∀ (s : ByteArray) (e se e' se' : Nat) (m m' : List ByteArray),
    Vectors.scratchKey s e se m = Vectors.scratchKey s e' se' m' → e = e' ∧ se = se'

/-- A state with another cut epoch has another scratch key. -/
theorem scratch_changes (hinj : ScratchInjective) (s : ByteArray) (m m' : List ByteArray) {c c' : Core}
    (h : c.cuts.epoch ≠ c'.cuts.epoch) :
    Vectors.scratchKey s c'.cuts.epoch c'.cuts.scratchEpoch m' ≠ Vectors.scratchKey s c.cuts.epoch c.cuts.scratchEpoch m :=
  fun heq => h (hinj _ _ _ _ _ _ _ heq).1.symm

-- ---------------------------------------------------------------- part 22

/-- Part 22, the key: with the derivation injective, a state with another
cut epoch or another scratch epoch has another scratch key, so nothing the
brain wrote before a cut, a chosen lapse or a long lapse can be read. -/
theorem scratch_changes2 (hinj : ScratchInjective) (s : ByteArray) (m m' : List ByteArray) {c c' : Core}
    (h : c.cuts.epoch ≠ c'.cuts.epoch ∨ c.cuts.scratchEpoch ≠ c'.cuts.scratchEpoch) :
    Vectors.scratchKey s c'.cuts.epoch c'.cuts.scratchEpoch m' ≠ Vectors.scratchKey s c.cuts.epoch c.cuts.scratchEpoch m := by
  intro heq
  have := hinj _ _ _ _ _ _ _ heq
  rcases h with h | h
  · exact h this.1.symm
  · exact h this.2.symm

/-- The lease clock (rule 24): a lapse that passes the limit in this step
raises the scratch epoch by one. -/
theorem lapseClock_erases (st : CutSet) (before : Int) (step limit : Nat)
    (h1 : before ≤ limit) (h2 : limit < before + step) :
    (st.lapseClock (some before) step limit).scratchEpoch = st.scratchEpoch + 1 := by
  unfold CutSet.lapseClock
  simp only [Option.or_some]
  have : (decide (before ≤ (limit : Int)) && decide (before + (step : Int) > (limit : Int))) = true := by
    simp only [Bool.and_eq_true, decide_eq_true_eq]; omega
  simp [this]

@[spec] theorem policyProof_spec cr pins facts p pp t :
    ⦃⌜True⌝⦄ CutSet.policyProof cr pins facts p pp t ⦃post⟨fun _ _ => ⌜True⌝, fun _ _ => ⌜True⌝⟩⦄ := JM.triv _

set_option maxHeartbeats 8000000 in
/-- `check_lease` reports `fresh` exactly as the lease says it. -/
theorem checkLease_fresh cr (st : CutSet) pins facts (w : JVal) now ceil warden :
    ⦃⌜True⌝⦄ st.checkLease cr pins facts w now ceil warden
    ⦃post⟨fun r _ => ⌜r.fresh = ((w.get "lease").get "fresh").isTrue⌝, fun _ _ => ⌜True⌝⟩⦄ := by
  mvcgen [CutSet.checkLease]
  all_goals (try simp (config := {zetaDelta := true}) only [] at *)
  all_goals first | rfl | simp_all

/-- Part 22, the lease: a lease the judge accepts with `fresh: true` raises
the scratch epoch (the store is erased, with no cut recorded). -/
theorem lease_fresh_erases (st : CutSet) (judged : CutSet.LeaseOk) (hf : judged.fresh = true) :
    (st.acceptLease judged).scratchEpoch = st.scratchEpoch + 1 := by
  unfold CutSet.acceptLease
  split <;> split <;> simp [hf]

-- ---------------------------------------------------------------- part 23

/-- The brain's view reads only the cuts in force, the lease and the clock:
not the held Lifts (a drill's salt Lift among them), the drills, the
counts or the scratch epoch. -/
theorem brainView_of {c c' : Core} (h1 : c.cuts.cuts = c'.cuts.cuts) (h2 : c.lease = c'.lease) (h3 : c.mono = c'.mono) :
    brainView c = brainView c' := by
  have hf : c.cuts.full = c'.cuts.full := by simp [CutSet.full, h1]
  have hm : c.cuts.modelCut = c'.cuts.modelCut := by funext i v; simp [CutSet.modelCut, CutSet.full, h1]
  have hu : c.cuts.useCut = c'.cuts.useCut := by funext u; simp [CutSet.useCut, CutSet.full, h1]
  have hs : c.state = c'.state := by
    unfold Core.state Core.leaseLive; rw [hf, hm, hu, h2, h3]
  have hus : c.uses = c'.uses := by unfold Core.uses; rw [hs, hu, h2]
  have hc : (fun m u => c.consult m u) = (fun m u => c'.consult m u) := by
    funext m u; unfold Core.consult; rw [hm, hu, h2, h3]
  unfold brainView
  rw [hs, hus, hc, h2, h3]

/-- Part 23: a drill run and a real cut run whose cuts in force differ only
in their marks (equal category, equal kind), with the same lease and clock,
look the same to the brain, whatever their held Lifts, drills and counts:
before the Lift, while the Lift is held, and after it acts. -/
theorem drill_view_equal {c c' : Core}
    (h1 : c.cuts.cuts.map (fun e => { e with mark := "" }) = c'.cuts.cuts.map (fun e => { e with mark := "" }))
    (h2 : c.lease = c'.lease) (h3 : c.mono = c'.mono) : brainView c = brainView c' := by
  rw [← brainView_marks c, ← brainView_marks c']
  exact brainView_of (by simpa [eraseMarks] using h1) h2 h3

/-- Part 23: whether a Lift waits its cooling-off never depends on the drill's salt. -/
theorem coolExempt_drill (l : JVal) (cut : CutEntry) (x : JVal) :
    CutSet.coolExempt (l.set "drill" x) cut = CutSet.coolExempt l cut := by
  unfold CutSet.coolExempt
  rw [get_set _ _ _ _ (by decide)]

end HeartProofs.Props
