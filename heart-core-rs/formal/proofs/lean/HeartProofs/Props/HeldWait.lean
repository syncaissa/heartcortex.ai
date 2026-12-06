-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Props.LiftThreshold
import HeartProofs.Props.RestartSaved
import HeartProofs.Props.CutRecords
/-!
# A held Lift waits an hour or a day

On every reachable state each held Lift's hold is the cooling-off of rule
13.1 (`waitMs` 0) or the 24 hours of a one-person safety Lift (rule 13.2):
`check_lift` answers `hold` with one of these two only, the clock keeps a
held Lift's hold, and a restart reads it back (`reach_heldWaits`).
-/
set_option linter.deprecated.syntax false
set_option linter.unusedSimpArgs false

namespace HeartProofs.Props
open HeartProofs.Switch
open HeartProofs.Props.Lift
open Std.Do

theorem waits_of_eq {c c' : Core} (h : HeldWaits c) (he : c'.cuts.held = c.cuts.held) : HeldWaits c' := by
  intro hl hh; rw [he] at hh; exact h hl hh

theorem applyCut_held (cr : Crypto) (st : CutSet) pins facts w now (hc : st.cap = none) :
    (st.applyCut cr pins facts w now).2.held = st.held := by
  unfold CutSet.applyCut
  split
  · rfl
  · rename_i a st' head _ heq
    obtain ⟨j, st'', hj, hrec⟩ := JM.ok_of_triple (applyCutInner_caps cr st pins facts w now hc) heq
    simp only at hj hrec ⊢
    rw [raiseFloor_held, hrec, recordApplied_held, hj.held, commitJobs_held]
  · rfl

theorem step_cut_waits (cr : Crypto) (d : Device) (c : Core) b now (hi : Inv d c) (h : HeldWaits c) :
    HeldWaits (step cr d c (.cut b now)) := by
  have hc : (c.advance now).cuts.cap = none := by simp [hi.cap]
  have ha : (c.advance now).cuts.held = c.cuts.held := by simp [Core.advance, dropEnded_held]
  have := applyCut_held cr (c.advance now).cuts ((c.advance now).pins d) d.facts b (Core.trustedWall now) hc
  apply waits_of_eq h
  simp only [step, Core.signalApplied]
  split
  · split <;> simp [CutSet.countForgery, ha]
  · rename_i a cuts heq
    rw [heq] at this
    simp only at this
    split <;> (try split) <;> simp_all [Core.brainless]

theorem step_own_waits (cr : Crypto) (d : Device) (c : Core) id why (h : HeldWaits c) :
    HeldWaits (step cr d c (.own id why)) := by
  apply waits_of_eq h
  simp only [step, Core.ownCut]
  have key : ∀ a st', c.cuts.ownCut id why d.facts.id = .ok (a, st') → st'.held = c.cuts.held := by
    intro a st' heq
    unfold CutSet.ownCut at heq
    (repeat' split at heq) <;> (try simp only [reduceCtorEq, Except.ok.injEq, Prod.mk.injEq] at heq) <;>
      (try obtain ⟨_, rfl⟩ := heq) <;> (try simp at heq) <;> (try simp [CutSet.systemCut, memoryFull_held]) <;>
      (try (rename_i hs _; simp only [CutSet.systemCut, Prod.mk.injEq] at hs; rw [← hs.1]; simp))
  split
  · rename_i e cuts heq; simpa [Core.brainless] using key _ _ heq
  · rename_i a cuts _ heq; simpa using key _ _ heq
  · rfl

theorem step_lift_waits (cr : Crypto) (d : Device) (c : Core) b oa now (h : HeldWaits c) :
    HeldWaits (step cr d c (.lift b oa now)) := by
  intro hl hh
  rcases lift_step_held cr d c b oa now hl hh with h1 | ⟨_, wt, head, hc, hw⟩
  · exact h hl h1
  · have := JM.ok_of_triple (checkLift_spec cr (c.advance now).cuts ((c.advance now).pins d) d.facts b oa
      (Core.trustedWall now)) hc
    rcases this with ⟨_, hs⟩ | ⟨e, _, _, hr⟩
    · cases hs
    rcases hr with ⟨hx, _⟩ | hx | ⟨w', hx, hw'⟩
    · cases hx
    · cases hx
    · simp only [LiftCheck.hold.injEq] at hx
      obtain ⟨_, rfl⟩ := hx
      rcases hw' with rfl | rfl
      · left; simp [hw]
      · right; simp [hw, SINGLE_PERSON_WAIT_MS, DAY_MS, COOLING_MS]

theorem step_lease_waits (cr : Crypto) (d : Device) (c : Core) b now (h : HeldWaits c) :
    HeldWaits (step cr d c (.lease b now)) := by
  apply waits_of_eq h
  simp only [step, Core.leaseJudged]
  split
  · split <;> simp [CutSet.countForgery, Core.advance, dropEnded_held]
  · dsimp only
    (repeat' split) <;> simp [raiseFloor_held, Core.advance, dropEnded_held]

theorem step_reply_waits (cr : Crypto) (d : Device) (c : Core) r now (h : HeldWaits c) :
    HeldWaits (step cr d c (.reply r now)) := by
  apply waits_of_eq h
  simp only [step, Core.reply]
  unfold CutSet.revocations
  split
  · simp [Core.advance, dropEnded_held]
  · dsimp only
    split
    · rename_i st' added heq0
      have h1 := JM.ok_of_triple_fst (P := fun (p : CutSet × List String) => p.1.held = (c.advance now).cuts.held) (by
          mvcgen [JM.ok?]
          invariants
          · ⇓⟨_, acc⟩ => ⌜acc.1.held = (c.advance now).cuts.held⌝
          all_goals (try split) <;> simp_all) heq0
      simp only at h1
      simp [h1, raiseFloor_held, Core.advance, dropEnded_held]
    · simp [Core.advance, dropEnded_held]

theorem step_witness_waits (cr : Crypto) (d : Device) (c : Core) w (h : HeldWaits c) :
    HeldWaits (step cr d c (.witness w)) := by
  apply waits_of_eq h
  simp only [step, Core.witnessCertificates]
  split
  · rfl
  · split <;> (try split) <;> simp [raiseFloor_held]

theorem step_clock_waits (cr : Crypto) (d : Device) (c : Core) ms (h : HeldWaits c) :
    HeldWaits (step cr d c (.clock ms)) := by
  intro hl hh
  obtain ⟨h0, hh0, _, _, _, _, hw, _⟩ := clock_step_held cr d c ms hl hh
  rw [hw]; exact h h0 hh0

theorem restart_waits (c : Core) (h : HeldWaits c) : HeldWaits (restart c) := by
  intro hl hh
  rw [restart_held] at hh
  obtain ⟨h0, hh0, rfl⟩ := List.mem_map.1 hh
  have hm := List.mem_mergeSort.1 hh0
  have hw0 := h h0 hm
  have hlt : h0.wait < 2 ^ 64 := by
    rcases hw0 with hw0 | hw0 <;> simp [HeldLift.wait, hw0, COOLING_MS, SINGLE_PERSON_WAIT_MS, DAY_MS]
  show (heldOfJson (heldJson h0)).waitMs = 0 ∨ (heldOfJson (heldJson h0)).waitMs = SINGLE_PERSON_WAIT_MS
  rw [heldBack_wait h0 hlt]
  rcases hw0 with hw0 | hw0
  · left; simp [HeldLift.wait, hw0]
  · right; simp [HeldLift.wait, hw0, SINGLE_PERSON_WAIT_MS, DAY_MS, COOLING_MS]

/-- Every reachable state's held Lifts wait an hour or a day. -/
theorem reach_heldWaits {cr : Crypto} {d : Device} {c : Core} (hr : Reach cr d c) : HeldWaits c := by
  induction hr with
  | init => intro hl hh; simp at hh
  | @step c m hr ih =>
    have hi := reach_inv hr
    cases m with
    | cut b now => exact step_cut_waits cr d c b now hi ih
    | own id why => exact step_own_waits cr d c id why ih
    | lift b oa now => exact step_lift_waits cr d c b oa now ih
    | lease b now => exact step_lease_waits cr d c b now ih
    | reply r now => exact step_reply_waits cr d c r now ih
    | witness w => exact step_witness_waits cr d c w ih
    | renew n => exact ih
    | clock ms => exact step_clock_waits cr d c ms ih
    | restart => exact restart_waits c ih

end HeartProofs.Props
