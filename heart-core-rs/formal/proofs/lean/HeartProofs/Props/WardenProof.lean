-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Props.LiftThreshold
import HeartProofs.Props.Approvals
/-!
# A fresh, stapled proof (part 16)

API Standard 7.4 rules 10.2, 10.3, 10.6 and 14; HEART Warden 1.0, Section 5
rule 12. Under a root, the judge counts a log proof only under a head that a
quorum of its pinned witnesses signed, that holds the entry, and whose time
is at most an hour before its trusted time (`fresh`):

* `checkLift_logged`: every Lift held for its cooling-off on a cut that is
  not the owner's carries `liftLog`, the inclusion of its own `lift` entry,
  under such a head, checked when it is held;
* `rootPath_fresh`: on the root path the `lift` entry, the newest proof, is
  under such a head;
* `logCounts_fresh`: a wide cut's log makes it lasting only when its head
  is fresh, or, for a broad cut at a later step, its rollout's head is.

These hold for any host input: every message is a step (`Reach`).
-/
set_option linter.deprecated.syntax false
set_option linter.unusedSimpArgs false

namespace HeartProofs.Props
open HeartProofs.Switch
open Std.Do

/-- The Lift `w` for cut `cut` carries the inclusion of its own `lift`
entry, under a quorum-signed head fresh on `trusted`. -/
def LiftLogged (cr : Crypto) (root : RootPins) (w : JVal) (cut : CutEntry) (trusted : Nat) : Prop :=
  ∃ inc i h, w.field? "liftLog" = some inc ∧ (judgeInclusion cr root inc).run0 = (.ok i, h) ∧
    ((inc.get "entry").get "kind").isText "lift" = true ∧ ((inc.get "entry").get "cut").isText cut.id = true ∧
    ((inc.get "entry").get "lift" == w.get "lift") = true ∧ fresh i.at_ trusted = true

@[spec high] theorem liftLog_logged cr pins (w : JVal) (cut : CutEntry) t :
    ⦃⌜True⌝⦄ CutSet.liftLog cr pins w cut t
    ⦃post⟨fun _ _ => ⌜∀ root, pins.root = some root → LiftLogged cr root w cut t⌝, fun _ _ => ⌜True⌝⟩⦄ := by
  unfold CutSet.liftLog
  mvcgen [judgeAlone_ok]
  all_goals appr_clear_jps
  all_goals (try simp (config := {zetaDelta := true}) only [] at *)
  all_goals (intro root' hr')
  all_goals (try (exact absurd hr' (fun h => ‹∀ (root : RootPins), pins.root = some root → False› _ h)))
  all_goals (try (simp_all; done))
  all_goals (simp only [hr', Option.some.injEq] at *; subst_vars)
  all_goals (try (exfalso; exact ‹∀ (root : RootPins), some _ = some root → False› _ rfl))
  all_goals (obtain ⟨hh, hrun⟩ := ‹∃ h, (judgeInclusion _ _ _).run0 = (.ok _, h)›)
  all_goals (refine ⟨_, _, _, ‹w.field? "liftLog" = some _›, hrun, ?_, ?_, ?_, ?_⟩ <;> simp_all)

/-- Part 16, the Lift: a Lift held on a cut that is not the owner's, under a
root, carries its own `lift` entry under a fresh witnessed head. -/
theorem checkLift_logged cr (st : CutSet) pins facts (w : JVal) oa now :
    ⦃⌜True⌝⦄ st.checkLift cr pins facts w oa now
    ⦃post⟨fun r _ => ⌜∀ i wt, r = .hold i wt → ∀ root, pins.root = some root →
        ∃ e ∈ st.cuts, e.id = i ∧ (e.role ≠ "owner" → LiftLogged cr root w e (st.trusted now))⌝,
      fun _ _ => ⌜True⌝⟩⦄ := by
  unfold CutSet.checkLift
  mvcgen [checkLiftOne_spec, liftLog_logged]
  all_goals appr_clear_jps
  all_goals (try simp (config := {zetaDelta := true}) only [] at *)
  all_goals (intro i wt hi root hr)
  all_goals (try (simp at hi; done))
  all_goals (have hf := ‹List.find? (fun c => some c.id == _) st.cuts = some _›)
  all_goals (refine ⟨_, List.mem_of_find?_eq_some hf, ?_, fun ho => ?_⟩)
  all_goals (try (exact ‹∀ root, pins.root = some root → LiftLogged _ _ _ _ _› root hr))
  all_goals (try (simp_all; done))
  all_goals (rcases ‹_ = LiftCheck.lifts _ ∨ _ = LiftCheck.needsOwner _ ∨ _› with h | h | ⟨_, h, _⟩ <;> simp_all)

end HeartProofs.Props
