-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Props.Clock
/-!
# What `check_lift` can answer

`check_lift` answers only for the cut the Lift names: `lifts id` or
`needsOwner id`, where `id` is the Lift's `cut` and a cut with that ID is in
force (`checkLift_spec`). For the proofs of Proposition 8 and the Sannata
theorem.
-/
set_option linter.deprecated.syntax false
set_option linter.unusedSimpArgs false

namespace HeartProofs.Props
open HeartProofs.Switch
open Std.Do

@[spec] theorem rootPath_spec cr st pins w cut t :
    ⦃⌜True⌝⦄ CutSet.rootPath cr st pins w cut t ⦃post⟨fun _ _ => ⌜True⌝, fun _ _ => ⌜True⌝⟩⦄ := JM.triv _
@[spec] theorem retraction_spec cr st pins facts w cut t :
    ⦃⌜True⌝⦄ CutSet.retraction cr st pins facts w cut t ⦃post⟨fun _ _ => ⌜True⌝, fun _ _ => ⌜True⌝⟩⦄ := JM.triv _
@[spec] theorem liftKey_spec cr st pins facts w t :
    ⦃⌜True⌝⦄ CutSet.liftKey cr st pins facts w t ⦃post⟨fun _ _ => ⌜True⌝, fun _ _ => ⌜True⌝⟩⦄ := JM.triv _
@[spec] theorem liftKeyOf_spec cr st pins k facts w t s :
    ⦃⌜True⌝⦄ CutSet.liftKeyOf cr st pins k facts w t s ⦃post⟨fun _ _ => ⌜True⌝, fun _ _ => ⌜True⌝⟩⦄ := JM.triv _
theorem drillLift_spec cr st pins facts w cut t :
    ⦃⌜True⌝⦄ CutSet.drillLift cr st pins facts w cut t ⦃post⟨fun _ _ => ⌜True⌝, fun _ _ => ⌜True⌝⟩⦄ := JM.triv _
@[spec] theorem checkApprovals_spec cr pins facts a ac p :
    ⦃⌜True⌝⦄ checkApprovals cr pins facts a ac p ⦃post⟨fun _ _ => ⌜True⌝, fun _ _ => ⌜True⌝⟩⦄ := JM.triv _
/-- A safety cut's Lift is held an hour or 24 hours (rule 13.2). -/
theorem safetyHold_vals (pins : Pins) ks cc acc x (h : CutSet.safetyHold pins ks cc acc = some x) :
    x = COOLING_MS ∨ x = SINGLE_PERSON_WAIT_MS := by
  revert h
  unfold CutSet.safetyHold
  dsimp only
  split
  · intro h; cases h; exact Or.inl rfl
  · split
    · intro h; cases h; exact Or.inr rfl
    · intro h; cases h

@[spec] theorem safetyLift_spec cr st pins facts w cut o t p :
    ⦃⌜True⌝⦄ CutSet.safetyLift cr st pins facts w cut o t p
    ⦃post⟨fun r _ => ⌜∀ x, r = some x → x = COOLING_MS ∨ x = SINGLE_PERSON_WAIT_MS⌝, fun _ _ => ⌜True⌝⟩⦄ := by
  mvcgen [CutSet.safetyLift]
  all_goals (try simp (config := {zetaDelta := true}) only [] at *)
  all_goals exact fun x hx => safetyHold_vals _ _ _ _ _ hx
@[spec] theorem liftLog_spec cr pins w cut t :
    ⦃⌜True⌝⦄ CutSet.liftLog cr pins w cut t ⦃post⟨fun _ _ => ⌜True⌝, fun _ _ => ⌜True⌝⟩⦄ := JM.triv _
@[spec] theorem liftE_spec {α} (x : Except Refusal α) :
    ⦃⌜True⌝⦄ CutSet.liftE x ⦃post⟨fun _ _ => ⌜True⌝, fun _ _ => ⌜True⌝⟩⦄ := JM.triv _

set_option maxHeartbeats 8000000 in
/-- `check_lift_one` answers for its cut only. -/
@[spec] theorem checkLiftOne_spec cr st pins facts w oa t (cut : CutEntry) :
    ⦃⌜True⌝⦄ CutSet.checkLiftOne cr st pins facts w oa t cut
    ⦃post⟨fun r _ => ⌜r = .lifts cut.id ∨ r = .needsOwner cut.id ∨
      ∃ wt, r = .hold cut.id wt ∧ (wt = COOLING_MS ∨ wt = SINGLE_PERSON_WAIT_MS)⌝, fun _ _ => ⌜True⌝⟩⦄ := by
  mvcgen [CutSet.checkLiftOne, drillLift_spec]
  all_goals (try simp (config := {zetaDelta := true}) only [] at *)
  all_goals (try simp_all)
  all_goals grind

/-- `check_lift` answers for the cut the Lift names, which is in force: it
lifts it at once only on a row with no cooling-off (rule 13.1), holds it, or
waits for the owner; or it answers the time left on a held Lift. -/
theorem checkLift_spec cr (st : CutSet) pins facts w oa now :
    ⦃⌜True⌝⦄ CutSet.checkLift cr st pins facts w oa now
    ⦃post⟨fun r _ => ⌜(∃ s, r = .cooling s) ∨ ∃ e ∈ st.cuts, ((w.get "lift").get "cut").asStr? = some e.id ∧
      ((r = .lifts e.id ∧ CutSet.coolExempt (w.get "lift") e = true) ∨ r = .needsOwner e.id ∨
        ∃ wt, r = .hold e.id wt ∧ (wt = COOLING_MS ∨ wt = SINGLE_PERSON_WAIT_MS))⌝,
      fun _ _ => ⌜True⌝⟩⦄ := by
  mvcgen [CutSet.checkLift, checkLiftOne_spec]
  all_goals (try simp (config := {zetaDelta := true}) only [] at *)
  all_goals simp_all
  all_goals (try (obtain ⟨_, ⟨hh, _⟩, _⟩ := ‹∃ wt, (_ = _ ∧ _ = wt) ∧ _›; exact hh))
  all_goals
    have hf := ‹List.find? _ st.cuts = some _›
    have h2 := List.find?_some hf
    simp only [beq_iff_eq] at h2
    try (obtain ⟨_, ⟨hh, _⟩, _⟩ := ‹∃ wt, (_ = _ ∧ _ = wt) ∧ _›; subst hh)
    exact ⟨_, List.mem_of_find?_eq_some hf, by simp_all⟩

end HeartProofs.Props
