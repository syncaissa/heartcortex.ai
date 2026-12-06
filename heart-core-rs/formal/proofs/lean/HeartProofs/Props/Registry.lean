-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Props.Cut
/-!
# Counted means obeyed, and a fresh log (parts 16 and 17, the cut)

API Standard 7.4 rules 9.9 and 10.6; HEART Warden 1.0, Section 6.2 rule 10.
A wide cut's log makes it lasting only through `cutLog`, which keeps the
log only when `logCounts` takes it (the judge records the cut's log index
from that value alone, so a cut whose log does not count is unlogged and
provisional). `logCounts_ok`: it takes a log only

* under a pinned root;
* when the cut's head is at most an hour older than the trusted time, or,
  for a broad cut at a later step, the step's rollout proves it;
* and, on a system that pinned its salted ID hash `d`, when the cut's
  `reach` proves `d` in the `reachRoot` of the entry that counts (the cut's
  own, or its rollout's): a device left out of a cut's reach never obeys it
  as lasting (part 17, on the device).
-/
set_option linter.deprecated.syntax false
set_option linter.unusedSimpArgs false

namespace HeartProofs.Props
open HeartProofs.Switch
open Std.Do

theorem getD_cases {α} (o : Option α) (L R : α) (P : α → Prop) (h : P (o.getD L)) (hr : ∀ e, o = some e → e = R) :
    ∃ e, P e ∧ (e = L ∨ e = R) := by
  cases o with
  | none => exact ⟨L, h, Or.inl rfl⟩
  | some e => exact ⟨e, h, Or.inr (hr e rfl)⟩

/-- The rollout entry a broad cut's later step rests on. -/
theorem provenRollout_entry cr pins (w : JVal) i k la t :
    ⦃⌜True⌝⦄ CutSet.provenRollout cr pins w i k la t
    ⦃post⟨fun r _ => ⌜∀ e, r.2 = some e → e = (w.get "rollout").get "entry"⌝, fun _ _ => ⌜True⌝⟩⦄ := by
  unfold CutSet.provenRollout
  mvcgen [JM.ok?]
  all_goals (try simp (config := {zetaDelta := true}) only [] at *)
  all_goals simp_all [JVal.get]

/-- Parts 16 and 17 on the device: what a wide cut's log needs to count. -/
theorem logCounts_ok cr pins (w : JVal) i k role isBroad (logAt t : Nat) :
    ⦃⌜True⌝⦄ CutSet.logCounts cr pins w i k role isBroad logAt t
    ⦃post⟨fun b _ => ⌜b = true → ∃ root, pins.root = some root ∧
        (fresh (logAt / 1000000) t = true ∨ (isBroad = true ∧ role ≠ "owner")) ∧
        ∀ d, root.d = some d → ∃ e, reachOk d (w.get "reach") e = true ∧
          (e = (w.get "log").get "entry" ∨ e = (w.get "rollout").get "entry")⌝, fun _ _ => ⌜True⌝⟩⦄ := by
  unfold CutSet.logCounts
  mvcgen [provenRollout_entry]
  all_goals clear_jps
  all_goals (try simp (config := {zetaDelta := true}) only [] at *)
  all_goals (try intro hb)
  all_goals (try (simp at hb; done))
  all_goals (refine ⟨_, ‹pins.root = some _›, ?_, ?_⟩)
  all_goals (try (simp_all; done))
  all_goals (try (simp only [Bool.and_eq_true, Bool.not_eq_true', bne_iff_ne, ne_eq, Option.isNone_iff_eq_none,
    not_and, Bool.not_eq_false] at *; first | (right; simp_all; done) | (left; simp_all; done)))
  all_goals (try intro d hd)
  all_goals (try (simp_all; done))
  all_goals (try (simp only [hd, Option.some.injEq] at *; subst_vars))
  all_goals
    first
      | exact getD_cases _ _ _ _ hb ‹_›
      | exact ⟨_, hb, Or.inl rfl⟩
      | exact ⟨_, by simpa using hb, Or.inl rfl⟩

end HeartProofs.Props
