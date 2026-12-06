-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Props.LiftThreshold
import HeartProofs.Props.Persistence
import HeartProofs.Props.Approvals
/-!
# A safety cut needs two parties to lift (part 11, safety cuts)

API Standard 7.4 rule 13.2 (R31). The owner's cut with `safety: true` (the
owner suspects tampering, a fault or danger) is lifted only by a held Lift:

* a Lift of it by the owner or the Command Center is never on a row with
  no cooling-off (`safety_not_exempt`), and `safety_lift` holds it only for
  the hold `safetyHold` gives from the parties it counted (the owner's keys
  that signed, the key that cut or a pinned owner key, the owner in person
  counting as the key that cut, on a physical system only presence; the
  owner approvals' accounts; whether a person at the Command Center
  approved), an hour or a day (`safetyLift_spec`);
* `safetyHold_parties`: parties are counted, not signatures (one key twice
  is one party); the hour of rule 13.1 needs two owner parties, or one and
  a person at the Command Center; the owner alone is held 24 hours, and only
  when the Card states that no second owner is enrolled; anything less
  waits.

A held Lift acts only once its hold has run on the clock (part 11), and the
hold starts when the Lift is complete, that is with its second party.
-/
set_option linter.deprecated.syntax false
set_option linter.unusedSimpArgs false

namespace HeartProofs.Props
open HeartProofs.Switch
open HeartProofs.Props.Lift
open Std.Do

theorem le_max_or {n a b : Nat} (h : n ≤ max a b) : n ≤ a ∨ n ≤ b := by
  rw [Nat.max_def] at h; split at h <;> omega

/-- The hold `safetyHold` gives, and the parties behind it. -/
theorem safetyHold_parties (pins : Pins) (ks : List String) (cc : Bool) (acc : List String) (w : Nat)
    (h : CutSet.safetyHold pins ks cc acc = some w) :
    (w = COOLING_MS ∧ (2 ≤ (sortDedup ks).length ∨ 2 ≤ (sortDedup acc).length ∨
        (cc = true ∧ (1 ≤ (sortDedup ks).length ∨ 1 ≤ (sortDedup acc).length)))) ∨
    (w = SINGLE_PERSON_WAIT_MS ∧ pins.secondOwner = some false ∧
      (1 ≤ (sortDedup ks).length ∨ 1 ≤ (sortDedup acc).length)) := by
  revert h
  unfold CutSet.safetyHold
  dsimp only
  split
  · rename_i hc
    intro h; cases h
    left
    simp only [Bool.and_eq_true, decide_eq_true_eq, Bool.or_eq_true, ge_iff_le] at hc
    refine ⟨rfl, ?_⟩
    rcases hc with ⟨h1, h2 | h2⟩
    · rcases le_max_or h2 with h3 | h3
      · exact Or.inl h3
      · exact Or.inr (Or.inl h3)
    · exact Or.inr (Or.inr ⟨h2, le_max_or h1⟩)
  · split
    · rename_i _ hc
      intro h; cases h
      right
      simp only [Bool.and_eq_true, decide_eq_true_eq, beq_iff_eq, ge_iff_le] at hc
      exact ⟨rfl, hc.2, le_max_or hc.1⟩
    · intro h; cases h

/-- With no owner party, a safety cut's Lift always waits. -/
theorem safetyHold_no_owner (pins : Pins) (cc : Bool) :
    CutSet.safetyHold pins [] cc [] = none := by
  simp [CutSet.safetyHold, sortDedup]

/-- A safety cut's Lift by the owner or the Command Center always waits its
hold: it is never on a row with no cooling-off. -/
theorem safety_not_exempt (l : JVal) (cut : CutEntry) (hr : cut.role = "owner") (hs : cut.safety = true)
    (hb : (l.get "by").text = "owner" ∨ (l.get "by").text = "command-center") :
    CutSet.coolExempt l cut = false := by
  unfold CutSet.coolExempt
  have : (l.get "by").isText "root" = false := by
    rcases hb with hb | hb <;> simp [JVal.isText, JVal.text] at hb ⊢ <;> cases h : (l.get "by").asStr? <;> simp_all
  simp [this, hr, hs]

end HeartProofs.Props
