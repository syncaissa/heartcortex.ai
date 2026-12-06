-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Props.Cut
import HeartProofs.Props.Clock
/-!
# Every reachable state keeps the invariant

`reach_inv`: on every state a Core can reach (`Reach`, Steps.lean), the saved
cut set meets `InvCS` (Invariant.lean). Each step's lemma also says what a
step keeps of the cuts (`Keeps`), which Proposition 8 uses.
-/
set_option linter.deprecated.syntax false
set_option linter.unusedSimpArgs false

namespace HeartProofs.Props
open HeartProofs.Switch
open Std.Do

/-- The device pinned a root (`card.brain.root.key`). -/
def rooted (d : Device) : Bool := (Pins.fromBrain d.brain d.restoreNeedsOwner).root.isSome

@[simp] theorem pins_root (d : Device) (c : Core) : (c.pins d).root.isSome = rooted d := by
  simp [Core.pins, rooted]

/-- The invariant of a Core. -/
def Inv (d : Device) (c : Core) : Prop := InvCS (rooted d) d.facts.id c.cuts

-- ---------------------------------------------------------------- each step

theorem applyCut_spec (cr : Crypto) (st : CutSet) (pins : Pins) (facts : Facts) w now
    (h : InvCS pins.root.isSome facts.id st) :
    Keeps st.cuts (st.applyCut cr pins facts w now).2.cuts ∧
      InvCS pins.root.isSome facts.id (st.applyCut cr pins facts w now).2 := by
  unfold CutSet.applyCut
  split
  · exact ⟨Keeps.refl _, h⟩
  · rename_i a st' head _ heq
    have := JM.ok_of_triple (applyCutInner_spec cr st pins facts w now h) heq
    exact ⟨by simpa using this.1, this.2.of_eq (by simp) (by simp) (by simp)⟩
  · exact ⟨Keeps.refl _, h⟩

theorem advance_inv {r : Bool} {sy : String} {c : Core} (h : InvCS r sy c.cuts) (now : Nat) : InvCS r sy (c.advance now).cuts :=
  h.of_eq (by simp) (by simp) (by simp)

theorem step_cut (cr : Crypto) (d : Device) (c : Core) b now (h : Inv d c) :
    Keeps c.cuts.cuts (step cr d c (.cut b now)).cuts.cuts ∧ Inv d (step cr d c (.cut b now)) := by
  simp only [step, Core.signalApplied, Inv] at *
  have ha := advance_inv h now
  rw [← pins_root d (c.advance now)] at ha
  have := applyCut_spec cr (c.advance now).cuts ((c.advance now).pins d) d.facts b (Core.trustedWall now) ha
  rw [pins_root] at this
  split
  · rename_i r _ heq
    split
    · refine ⟨by simpa using Keeps.refl c.cuts.cuts, ?_⟩; simpa using (h.of_eq (by simp) (by simp) (by simp))
    · refine ⟨by simpa using Keeps.refl c.cuts.cuts, ?_⟩; simpa using (h.of_eq (by simp) (by simp) (by simp))
  · rename_i a cuts heq
    rw [heq] at this
    simp only at this
    have hk : Keeps c.cuts.cuts cuts.cuts := by simpa using this.1
    split <;> (try split) <;> simp_all [Core.brainless]

theorem ownCut_spec {r : Bool} {sys : String} {st st' : CutSet} {a : Applied} {id why : String}
    (h : InvCS r sys st) (heq : st.ownCut id why sys = .ok (a, st')) : Keeps st.cuts st'.cuts ∧ InvCS r sys st' := by
  have hc := h.cap
  unfold CutSet.ownCut at heq
  split at heq
  · cases heq
  · split at heq
    · cases heq
    · split at heq
      · cases heq; exact ⟨Keeps.refl _, h⟩
      · split at heq
        · rename_i hroom; simp [cutRoom_none _ hc] at hroom
        · cases heq
          simp only [CutSet.systemCut]
          rename_i hbad hconf hdup _
          have hu : isUuid id = true := by
            cases hh : isUuid id
            · simp [hh] at hbad
            · rfl
          have hwhy : why ∈ OWN_WHY := by
            cases hh : OWN_WHY.contains why
            · simp_all
            · simpa using hh
          refine ⟨by simpa using Keeps.append st.cuts _, ?_⟩
          refine inv_new h (CutSet.systemCutEntry id why "controlled" 0 sys) false (by simp) (by simp)
            ?_ ?_ (Or.inl ⟨by simp, rfl⟩)
          · intro x hx heq
            simp only [Bool.or_eq_true, List.any_eq_true, beq_iff_eq] at hdup
            exact hdup (Or.inl ⟨x, hx, heq⟩)
          · refine ⟨by simp [CutSet.systemCutEntry, KIND3], by simp [CutSet.systemCutEntry, ROLES],
              by simp [CutSet.systemCutEntry], by simp [CutSet.systemCutEntry, hwhy], rfl,
              by simp [CutSet.systemCutEntry, CATS], by simp [CutSet.systemCutEntry],
              by simp [CutSet.systemCutEntry], by simp [CutSet.systemCutEntry],
              by simp [CutSet.systemCutEntry], by simp [CutSet.systemCutEntry], by simp [CutSet.systemCutEntry],
              by simp [CutSet.systemCutEntry], by simp [CutSet.systemCutEntry], by simp [CutSet.systemCutEntry],
              by simpa [CutSet.systemCutEntry] using hu, by simp [CutSet.systemCutEntry],
              by simp [CutSet.systemCutEntry], by simp [CutSet.systemCutEntry], by simp [CutSet.systemCutEntry]⟩

theorem step_own (cr : Crypto) (d : Device) (c : Core) id why (h : Inv d c) :
    Keeps c.cuts.cuts (step cr d c (.own id why)).cuts.cuts ∧ Inv d (step cr d c (.own id why)) := by
  simp only [step, Core.ownCut, Inv] at *
  split
  · rename_i e cuts heq; simpa [Core.brainless] using ownCut_spec h heq
  · rename_i a cuts _ heq; simpa using ownCut_spec h heq
  · exact ⟨Keeps.refl _, h⟩

theorem step_lift (cr : Crypto) (d : Device) (c : Core) b oa now (h : Inv d c) :
    ((step cr d c (.lift b oa now)).cuts.cuts = c.cuts.cuts ∨
      ∃ id head, ((c.advance now).cuts.checkLift cr ((c.advance now).pins d) d.facts b oa
          (Core.trustedWall now)).run0 = (.ok (.lifts id), head) ∧
        (step cr d c (.lift b oa now)).cuts.cuts = c.cuts.cuts.filter (·.id != id)) ∧
    Inv d (step cr d c (.lift b oa now)) := by
  have hc := h.cap
  have ha := advance_inv h now
  simp only [step, Core.liftAt, Inv] at *
  split
  · refine ⟨Or.inl ?_, ?_⟩ <;> split <;> simp_all
    all_goals exact (h.of_eq (by simp) (by simp) (by simp))
  · exact ⟨Or.inl (by simp), ha.of_eq (by simp) (by simp) (by simp)⟩
  · exact ⟨Or.inl (by simp), ha.of_eq (by simp) (by simp) (by simp)⟩
  · rename_i id head heq
    split
    · rename_i secs cuts hh
      obtain ⟨h1, h2, h3, _⟩ := hold_ok hh
      refine ⟨Or.inl (by simp [h1]), ?_⟩
      have := inv_sublist2 ha (st' := cuts) (h1 ▸ List.Sublist.refl _) h2 h3
      exact this.of_eq (by simp) (by simp) (by simp)
    · rename_i r cuts hh
      have := hold_err hh
      rw [memoryFull_none _ (by simp [hc])] at this
      subst this
      exact ⟨Or.inl (by simp), ha.of_eq (by simp) (by simp) (by simp)⟩
  · rename_i id head heq
    obtain ⟨st', hl, h1, h2, h3⟩ := lift_none (st := (c.advance now).cuts) (by simp [hc]) id b d.facts.id
    simp only [hl]
    refine ⟨Or.inr ⟨id, head, heq, by simp [h1]⟩, ?_⟩
    have := inv_sublist2 ha (st' := st') (by rw [h1]; exact List.filter_sublist) h2 h3
    exact this.of_eq (by simp) (by simp) (by simp)

theorem step_same {d : Device} {c c' : Core} (h : Inv d c) (h1 : c'.cuts.cuts = c.cuts.cuts)
    (h2 : c'.cuts.wideHistory = c.cuts.wideHistory) (h3 : c'.cuts.cap = c.cuts.cap) : Inv d c' :=
  InvCS.of_eq h h1 h2 h3

theorem step_lease (cr : Crypto) (d : Device) (c : Core) b now :
    (step cr d c (.lease b now)).cuts.cuts = c.cuts.cuts ∧
      (step cr d c (.lease b now)).cuts.wideHistory = c.cuts.wideHistory ∧
      (step cr d c (.lease b now)).cuts.cap = c.cuts.cap := by
  simp only [step, Core.leaseJudged]
  (repeat' split) <;> simp

theorem step_reply (cr : Crypto) (d : Device) (c : Core) r now :
    (step cr d c (.reply r now)).cuts.cuts = c.cuts.cuts ∧
      (step cr d c (.reply r now)).cuts.wideHistory = c.cuts.wideHistory ∧
      (step cr d c (.reply r now)).cuts.cap = c.cuts.cap := by
  simp only [step, Core.reply]
  have := revocations_same cr (c.advance now).cuts ((c.advance now).pins d) r
  simp_all

theorem step_witness (cr : Crypto) (d : Device) (c : Core) w :
    (step cr d c (.witness w)).cuts.cuts = c.cuts.cuts ∧
      (step cr d c (.witness w)).cuts.wideHistory = c.cuts.wideHistory ∧
      (step cr d c (.witness w)).cuts.cap = c.cuts.cap := by
  simp only [step, Core.witnessCertificates]
  split
  · simp
  · split <;> (try split) <;> simp

/-- Every reachable state keeps the invariant. -/
theorem reach_inv {cr : Crypto} {d : Device} {c : Core} (hr : Reach cr d c) : Inv d c := by
  induction hr with
  | init =>
    refine ⟨rfl, by simp [IdsUnique], by simp, by simp, by simp, by simp, by simp, by simp⟩
  | @step c m _ ih =>
    cases m with
    | cut b now => exact (step_cut cr d c b now ih).2
    | own id why => exact (step_own cr d c id why ih).2
    | lift b oa now => exact (step_lift cr d c b oa now ih).2
    | lease b now => have := step_lease cr d c b now; exact step_same ih this.1 this.2.1 this.2.2
    | reply r now => have := step_reply cr d c r now; exact step_same ih this.1 this.2.1 this.2.2
    | witness w => have := step_witness cr d c w; exact step_same ih this.1 this.2.1 this.2.2
    | renew n => exact step_same ih rfl rfl rfl
    | clock ms => exact (inv_elapse ih ms).of_eq (by simp [step, Core.clock]) (by simp [step, Core.clock]) (by simp [step, Core.clock])
    | restart => exact inv_restart ih

end HeartProofs.Props
