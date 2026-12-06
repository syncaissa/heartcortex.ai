-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Props.Cut
/-!
# Broad cuts arrive in steps, on the device (part 12, device half)

A broad cut from anyone but the owner enters a system only when the
system's bucket for it is below the step the cut's wrapper proves: 100 at
step 1, 1,000 at step 2, 10,000 at step 3 (API Standard 7.4 rule 9.8). A step
above 1 is proved only by a `rollout` entry that `rolloutStep` accepts: this
cut, its signer's key, step 2 or 3, dated 30 (step 2) or 60 (step 3) minutes
or more after the head of the cut's own log, its inclusion verified.
-/
set_option linter.deprecated.syntax false
set_option linter.unusedSimpArgs false

namespace HeartProofs.Props
open HeartProofs.Switch
open Std.Do

/-- The step a broad cut's wrapper proves: 1, or what its rollout entry proves. -/
def StepProved (w : JVal) (id key : String) (s : Nat) : Prop :=
  s = 1 ∨ ∃ ok la, CutSet.rolloutStep ok ((w.get "rollout").get "entry") id key la = some s

theorem provenStep_proved cr pins w i k la t :
    ⦃⌜True⌝⦄ CutSet.provenStep cr pins w i k la t ⦃post⟨fun s _ => ⌜StepProved w i k s⌝, fun _ _ => ⌜True⌝⟩⦄ := by
  mvcgen [CutSet.provenStep, CutSet.provenRollout, JM.ok?]
  all_goals (try simp (config := {zetaDelta := true}) only [] at *)
  all_goals (try (left; rfl))
  all_goals (right; simp_all [JVal.get]; first | exact Or.inl ⟨_, ‹_›⟩ | exact Or.inr ⟨_, ‹_›⟩ | exact ⟨_, _, ‹_›⟩)

set_option maxHeartbeats 0 in
/-- A broad cut from anyone but the owner enters only below its step. -/
theorem applyCutAs_steps (cr : Crypto) (st : CutSet) pins facts w now (sg : CutSet.Signal) (signer : CutSet.Signer) :
    ⦃⌜True⌝⦄ CutSet.applyCutAs cr st pins facts w now sg signer
    ⦃post⟨fun r _ => ⌜∀ e, r.1 = .cut e → broad e.scope = true → e.role ≠ "owner" →
      ∃ s, bucket ((unb64 e.key).getD ByteArray.empty) e.id facts.id < stepBuckets s ∧ StepProved w e.id e.key s⌝,
      fun _ _ => ⌜True⌝⟩⦄ := by
  mvcgen [CutSet.applyCutAs, CutSet.confirm, provenStep_proved]
  all_goals clear_jps
  all_goals (intro e he hb ho)
  all_goals (try (simp at he; done))
  all_goals (cases he)
  all_goals (try simp (config := {zetaDelta := true}) only [] at *)
  all_goals (try simp_all)
  all_goals (first | exact ⟨_, ‹_›, ‹_›⟩ | (refine ⟨_, ‹_›, ?_⟩; assumption))

end HeartProofs.Props
