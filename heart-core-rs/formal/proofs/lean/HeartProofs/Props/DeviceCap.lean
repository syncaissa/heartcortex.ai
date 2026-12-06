-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Props.CutRecords
import HeartProofs.Props.RestartSaved
import HeartProofs.Props.Sannata
/-!
# The per-device cap and one cut outside the log (parts 3, 6 and 7)

Rule 11.1: a system obeys at most 4 cuts from others in 24 hours, 10 in 30
days and 40 in 365 days, counted on its saved monotonic clock in its device
ring, whoever signs. Rule 11: at most one wide cut outside the public log in
30 days, whoever signs (the unlogged slot). As every part of the device
theorem, these hold for any signature check and any messages: no statement
names a key or bounds the number of keys.

* `RingOk`: the ring's counts in the last 24 hours, 30 days and 365 days.
* `SlotOk`: every unlogged wide cut in force is the one in the slot, younger
  than 24 hours; the slot is younger than 30 days.

Both hold on every reachable state (`reach_caps`).
-/
set_option linter.unusedSimpArgs false

namespace HeartProofs.Props
open HeartProofs.Switch
open Std.Do

/-- Records of the ring younger than `w` (a window ending now, half-open). -/
def winCount (st : CutSet) (w : Nat) : Nat := (st.capRing.filter (·.ageMs < w)).length

/-- Rule 11.1 on the device ring. -/
structure RingOk (st : CutSet) : Prop where
  day : winCount st DAY_MS ≤ 4
  month : winCount st (30 * DAY_MS) ≤ 10
  year : winCount st (365 * DAY_MS) ≤ 40
  young : ∀ r ∈ st.capRing, r.ageMs < CAP_KEEP_MS

/-- Rule 11 on the unlogged slot: every unlogged wide cut in force is the
slot's, and lapses before the slot empties. -/
structure SlotOk (st : CutSet) : Prop where
  young : ∀ r, st.unloggedSlot = some r → r.ageMs < DAYS_30_MS
  held : ∀ e ∈ st.cuts, e.wide = true → e.logIndex = none →
    ∃ t, e.provisionalLeftMs = some t ∧ e.ageMs + t = PROVISIONAL_MS ∧
      st.unloggedSlot = some { key := e.key, id := e.id, ageMs := e.ageMs }

-- ---------------------------------------------------------------- the ring

theorem winCount_sublist {st st' : CutSet} (h : st'.capRing.Sublist st.capRing) (w : Nat) :
    winCount st' w ≤ winCount st w := (h.filter _).length_le

theorem ringOk_sublist {st st' : CutSet} (h : RingOk st) (hs : st'.capRing.Sublist st.capRing) : RingOk st' :=
  ⟨Nat.le_trans (winCount_sublist hs _) h.day, Nat.le_trans (winCount_sublist hs _) h.month,
    Nat.le_trans (winCount_sublist hs _) h.year, fun r hr => h.young r (hs.subset hr)⟩

theorem ringOk_eq {st st' : CutSet} (h : RingOk st) (hs : st'.capRing = st.capRing) : RingOk st' :=
  ringOk_sublist h (hs ▸ List.Sublist.refl _)

/-- A record added at age 0 while no window was full keeps every window within its cap. -/
theorem ringOk_add {st st' : CutSet} (h : RingOk st) (hover : st.overDeviceCap = false) (k i : String)
    (hs : st'.capRing = st.capRing ++ [{ key := k, id := i, ageMs := 0 }]) : RingOk st' := by
  have hc : ∀ w, 0 < w → winCount st' w = winCount st w + 1 := by
    intro w hw
    simp only [winCount, hs, List.filter_append, List.length_append, List.filter_cons, List.filter_nil]
    simp [hw]
  simp only [CutSet.overDeviceCap, CAP_WINDOWS, List.any_cons, List.any_nil, Bool.or_false, Bool.or_eq_false_iff,
    decide_eq_false_iff_not, Nat.not_le] at hover
  obtain ⟨h1, h2, h3⟩ := hover
  refine ⟨?_, ?_, ?_, ?_⟩
  · rw [hc _ (by decide)]; simp only [winCount]; omega
  · rw [hc _ (by decide)]; simp only [winCount]; omega
  · rw [hc _ (by decide)]; simp only [winCount]; omega
  · intro r hr
    rw [hs, List.mem_append, List.mem_singleton] at hr
    rcases hr with hr | rfl
    · exact h.young r hr
    · simp [CAP_KEEP_MS, DAY_MS]

/-- On the monotonic clock every record ages, and one 365 days old leaves: no window grows. -/
theorem ringOk_clock {st : CutSet} (h : RingOk st) (ms : Nat) : RingOk (st.capsClock ms) := by
  have hle : ∀ w, winCount (st.capsClock ms) w ≤ winCount st w := by
    intro w
    simp only [winCount, CutSet.capsClock]
    have h1 := (List.filter_sublist (p := fun r : RingItem => decide (r.ageMs < CAP_KEEP_MS))
      (l := st.capRing.map fun r => { r with ageMs := r.ageMs + ms })).filter (fun r : RingItem => decide (r.ageMs < w))
    have h2 := length_filter_map_le st.capRing (fun r => { r with ageMs := r.ageMs + ms })
      (fun r : RingItem => decide (r.ageMs < w)) (by intro a _ ha; simp only [decide_eq_true_eq] at ha ⊢; omega)
    exact Nat.le_trans h1.length_le h2
  refine ⟨Nat.le_trans (hle _) h.day, Nat.le_trans (hle _) h.month, Nat.le_trans (hle _) h.year, ?_⟩
  intro r hr
  simp only [CutSet.capsClock, List.mem_filter, decide_eq_true_eq] at hr
  exact hr.2

-- ---------------------------------------------------------------- the slot

theorem slotOk_same {st st' : CutSet} (h : SlotOk st) (h1 : st'.cuts = st.cuts) (h2 : st'.unloggedSlot = st.unloggedSlot) :
    SlotOk st' := ⟨by rw [h2]; exact h.young, by rw [h1, h2]; exact h.held⟩

theorem slotOk_sub {st st' : CutSet} (h : SlotOk st) (h1 : st'.cuts.Sublist st.cuts) (h2 : st'.unloggedSlot = st.unloggedSlot) :
    SlotOk st' := ⟨by rw [h2]; exact h.young, fun e he => by rw [h2]; exact h.held e (h1.subset he)⟩

/-- With the slot empty, no unlogged wide cut is in force. -/
theorem no_unlogged_of_empty {st : CutSet} (h : SlotOk st) (hs : st.unloggedSlot = none) :
    ∀ e ∈ st.cuts, e.wide = true → e.logIndex = none → False := by
  intro e he hw hl
  obtain ⟨_, _, _, h3⟩ := h.held e he hw hl
  rw [hs] at h3; cases h3

theorem countedBy_ring {st st' : CutSet} (h : st'.capRing = st.capRing) (e : CutEntry) :
    st'.countedBy e = st.countedBy e := by simp [CutSet.countedBy, h]

theorem recordApplied_capRing (st : CutSet) (e : CutEntry) :
    (st.recordApplied (.cut e)).capRing =
      if st.countedBy e = true then st.capRing ++ [{ key := e.key, id := e.id, ageMs := 0 }] else st.capRing := by
  simp only [CutSet.recordApplied]; split <;> split <;> rfl

theorem recordApplied_slot (st : CutSet) (e : CutEntry) :
    (st.recordApplied (.cut e)).unloggedSlot =
      if (e.wide && e.logIndex.isNone) = true then some { key := e.key, id := e.id, ageMs := 0 } else st.unloggedSlot := by
  simp only [CutSet.recordApplied]; split <;> split <;> rfl

theorem recordApplied_other (st : CutSet) (a : Applied) (h : ∀ e, a ≠ .cut e) : st.recordApplied a = st := by
  cases a <;> simp [CutSet.recordApplied] at h ⊢

theorem caps_of_cut {pins : Pins} {st st' : CutSet} {a : Applied}
    (hr : RingOk st) (hs : SlotOk st) (h : CutKeeps pins st a st') :
    RingOk (st'.recordApplied a) ∧ SlotOk (st'.recordApplied a) := by
  by_cases hcut : ∃ e, a = .cut e
  · obtain ⟨e, rfl⟩ := hcut
    obtain ⟨hc, ha0, _, hov, hunl, _⟩ := h.newcut e rfl
    have hr' : RingOk st' := ringOk_eq hr h.ring
    refine ⟨?_, ?_⟩
    · rw [show (st'.recordApplied (.cut e)) = (st'.recordApplied (.cut e)) from rfl]
      by_cases hcnt : st'.countedBy e = true
      · have hov' : st'.overDeviceCap = false := by
          have : st'.overDeviceCap = st.overDeviceCap := by simp [CutSet.overDeviceCap, h.ring]
          rw [this]; exact hov (by rw [← countedBy_ring h.ring e]; exact hcnt)
        exact ringOk_add hr' hov' e.key e.id (by rw [recordApplied_capRing, if_pos hcnt])
      · exact ringOk_eq hr' (by rw [recordApplied_capRing, if_neg hcnt])
    · have hcuts : (st'.recordApplied (.cut e)).cuts = st.cuts ++ [e] := by rw [recordApplied_cuts, hc]
      by_cases hw : e.wide = true ∧ e.logIndex = none
      · obtain ⟨hs0, hp0⟩ := hunl hw.1 hw.2
        have hif : (e.wide && e.logIndex.isNone) = true := by simp [hw.1, hw.2]
        have hsl : (st'.recordApplied (.cut e)).unloggedSlot = some { key := e.key, id := e.id, ageMs := 0 } := by
          rw [recordApplied_slot, if_pos hif]
        refine ⟨fun r hr' => ?_, ?_⟩
        · rw [hsl] at hr'; cases hr'; simp [DAYS_30_MS]
        · intro e' he' hw' hl'
          rw [hcuts, List.mem_append, List.mem_singleton] at he'
          rcases he' with he0 | rfl
          · exact absurd (no_unlogged_of_empty hs hs0 e' he0 hw' hl') id
          · exact ⟨PROVISIONAL_MS, hp0, by rw [ha0]; simp, by rw [hsl, ha0]⟩
      · have hif : (e.wide && e.logIndex.isNone) = false := by
          cases h1 : e.wide <;> cases h2 : e.logIndex <;> simp_all
        have hsl : (st'.recordApplied (.cut e)).unloggedSlot = st.unloggedSlot := by
          rw [recordApplied_slot, if_neg (by simp [hif]), h.slot]
        refine ⟨fun r hr' => hs.young r (hsl ▸ hr'), ?_⟩
        intro e' he' hw' hl'
        rw [hsl]
        rw [hcuts, List.mem_append, List.mem_singleton] at he'
        rcases he' with he0 | rfl
        · exact hs.held e' he0 hw' hl'
        · exact absurd ⟨hw', hl'⟩ hw
  · have hno : ∀ e, a ≠ .cut e := fun e he => hcut ⟨e, he⟩
    rw [recordApplied_other st' a hno]
    refine ⟨ringOk_eq hr h.ring, fun r hr' => hs.young r (h.slot ▸ hr'), ?_⟩
    intro e' he' hw' hl'
    obtain ⟨e, he, k1, k2, k3, k4, k5, k6⟩ := h.other hno e' he' hw' hl'
    obtain ⟨t, ht, hsum, hsl⟩ := hs.held e he k5 k6
    exact ⟨t, by rw [← k4]; exact ht, by rw [← k3]; exact hsum, by rw [h.slot, ← k1, ← k2, ← k3]; exact hsl⟩

-- ---------------------------------------------------------------- each step

/-- The counting invariant of a Core: the ring's counts and the slot. -/
def InvCaps (c : Core) : Prop := RingOk c.cuts ∧ SlotOk c.cuts

theorem caps_eq {st st' : CutSet} (h : RingOk st ∧ SlotOk st) (h1 : st'.cuts = st.cuts) (h2 : st'.capRing = st.capRing)
    (h3 : st'.unloggedSlot = st.unloggedSlot) : RingOk st' ∧ SlotOk st' :=
  ⟨ringOk_eq h.1 h2, slotOk_same h.2 h1 h3⟩

theorem caps_sub {st st' : CutSet} (h : RingOk st ∧ SlotOk st) (h1 : st'.cuts = st.cuts)
    (h2 : st'.capRing.Sublist st.capRing) (h3 : st'.unloggedSlot = st.unloggedSlot) : RingOk st' ∧ SlotOk st' :=
  ⟨ringOk_sublist h.1 h2, slotOk_same h.2 h1 h3⟩

theorem raiseFloor_caps (st : CutSet) a : (st.raiseFloor a).capRing = st.capRing ∧
    (st.raiseFloor a).unloggedSlot = st.unloggedSlot ∧ (st.raiseFloor a).held = st.held := by
  unfold CutSet.raiseFloor; split <;> simp

theorem applyCut_caps (cr : Crypto) (st : CutSet) pins facts w now (hc : st.cap = none) (h : RingOk st ∧ SlotOk st) :
    RingOk (st.applyCut cr pins facts w now).2 ∧ SlotOk (st.applyCut cr pins facts w now).2 := by
  unfold CutSet.applyCut
  split
  · exact h
  · rename_i a st' head _ heq
    obtain ⟨j, st'', hj, hrec⟩ := JM.ok_of_triple (applyCutInner_caps cr st pins facts w now hc) heq
    simp only at hj hrec ⊢
    have := caps_of_cut (ringOk_eq h.1 (by simp)) (slotOk_same h.2 (by simp) (by simp)) hj
    rw [← hrec] at this
    exact caps_eq this (by simp) (raiseFloor_caps _ _).1 (raiseFloor_caps _ _).2.1
  · exact h

theorem dropEnded_caps (st : CutSet) n : (st.dropEndedRevocations n).capRing = st.capRing ∧
    (st.dropEndedRevocations n).unloggedSlot = st.unloggedSlot ∧ (st.dropEndedRevocations n).held = st.held := by
  unfold CutSet.dropEndedRevocations; dsimp only; (repeat' split) <;> simp

theorem advance_caps {c : Core} (h : InvCaps c) (now : Nat) : InvCaps (c.advance now) :=
  caps_eq h (by simp) (by simp [Core.advance, (dropEnded_caps _ _).1]) (by simp [Core.advance, (dropEnded_caps _ _).2.1])

theorem step_cut_caps (cr : Crypto) (d : Device) (c : Core) b now (hi : Inv d c) (h : InvCaps c) :
    InvCaps (step cr d c (.cut b now)) := by
  have ha := advance_caps h now
  have hc : (c.advance now).cuts.cap = none := by simp [hi.cap]
  have := applyCut_caps cr (c.advance now).cuts ((c.advance now).pins d) d.facts b (Core.trustedWall now) hc ha
  simp only [step, Core.signalApplied]
  split
  · split
    · exact caps_eq ha (by simp) rfl rfl
    · exact ha
  · rename_i a cuts heq
    rw [heq] at this
    split <;> (try split) <;> simp_all [InvCaps, Core.brainless]

theorem ownCut_caps {st st' : CutSet} {a : Applied} {id why sys : String} (hc : st.cap = none)
    (heq : st.ownCut id why sys = .ok (a, st')) (h : RingOk st ∧ SlotOk st) : RingOk st' ∧ SlotOk st' := by
  unfold CutSet.ownCut at heq
  split at heq
  · cases heq
  · split at heq
    · cases heq
    · split at heq
      · cases heq; exact h
      · split at heq
        · rename_i hroom; simp [cutRoom_none _ hc] at hroom
        · cases heq
          try simp only [CutSet.systemCut]
          refine ⟨ringOk_eq h.1 (by simp), ⟨by simpa using h.2.young, ?_⟩⟩
          intro e he hw hl
          simp only [remember_cuts, List.mem_append, List.mem_singleton] at he
          rcases he with he | rfl
          · simpa using h.2.held e he hw hl
          · simp [CutSet.systemCutEntry] at hw

theorem step_own_caps (cr : Crypto) (d : Device) (c : Core) id why (hi : Inv d c) (h : InvCaps c) :
    InvCaps (step cr d c (.own id why)) := by
  simp only [step, Core.ownCut]
  split
  · rename_i e cuts heq; simpa [InvCaps, Core.brainless] using ownCut_caps hi.cap heq h
  · rename_i a cuts _ heq; simpa [InvCaps] using ownCut_caps hi.cap heq h
  · exact h

theorem lift_caps {st st' : CutSet} (hc : st.cap = none) {i : String} {w : JVal} {sys : String}
    (hl : st.lift i w sys = .ok st') (h : RingOk st ∧ SlotOk st) : RingOk st' ∧ SlotOk st' := by
  have p1 : (st.liftPrep i w).cuts = st.cuts ∧ (st.liftPrep i w).cap = st.cap ∧
      (st.liftPrep i w).capRing.Sublist st.capRing ∧ (st.liftPrep i w).unloggedSlot = st.unloggedSlot := by
    unfold CutSet.liftPrep; split <;> simp
  obtain ⟨p1, p2, p3, p4⟩ := p1
  have hc' : (st.liftPrep i w).cap = none := p2 ▸ hc
  unfold CutSet.lift at hl
  simp only [idFull_none _ hc', Option.any_false, Bool.or_false, Bool.false_eq_true, ↓reduceIte] at hl
  refine ⟨ringOk_sublist h.1 ?_, slotOk_sub h.2 ?_ ?_⟩ <;>
    (revert hl; (repeat' split) <;> intro hl <;> cases hl <;> simp [p1, p3, p4, List.filter_sublist])

theorem step_lift_caps (cr : Crypto) (d : Device) (c : Core) b oa now (hi : Inv d c) (h : InvCaps c) :
    InvCaps (step cr d c (.lift b oa now)) := by
  have ha := advance_caps h now
  have hc : (c.advance now).cuts.cap = none := by simp [hi.cap]
  simp only [step, Core.liftAt]
  split
  · split
    · exact caps_eq ha (by simp) rfl rfl
    · exact ha
  · exact ha
  · exact caps_eq ha (by simp) (by simp [(raiseFloor_caps _ _).1]) (by simp [(raiseFloor_caps _ _).2.1])
  · split
    · rename_i _ _ _ _ cuts hh
      obtain ⟨h1, _, _, h4, h5, _⟩ := hold_ok hh
      exact caps_sub ha (by simp [h1]) (by simp [(raiseFloor_caps _ _).1]; exact h4) (by simp [(raiseFloor_caps _ _).2.1, h5])
    · rename_i _ _ _ _ cuts hh
      have := hold_err hh
      rw [memoryFull_none _ hc] at this
      subst this; exact ha
  · split
    · rename_i _ _ cuts hl
      have := lift_caps hc hl ha
      exact caps_eq this (by simp) (by simp [(raiseFloor_caps _ _).1]) (by simp [(raiseFloor_caps _ _).2.1])
    · rename_i _ _ _ cuts hl
      obtain ⟨st', hl', _⟩ := lift_none hc _ b d.facts.id
      rw [hl] at hl'; cases hl'

theorem step_lease_caps (cr : Crypto) (d : Device) (c : Core) b now (h : InvCaps c) : InvCaps (step cr d c (.lease b now)) := by
  have ha := advance_caps h now
  simp only [step, Core.leaseJudged]
  split
  · split
    · exact caps_eq ha (by simp) rfl rfl
    · exact ha
  · dsimp only
    refine caps_eq ha ?_ ?_ ?_ <;> ((repeat' split) <;> simp [(raiseFloor_caps _ _).1, (raiseFloor_caps _ _).2.1])

theorem revocations_caps (cr : Crypto) (st : CutSet) (pins : Pins) (proofs : JVal) :
    (st.revocations cr pins proofs).1.cuts = st.cuts ∧ (st.revocations cr pins proofs).1.capRing = st.capRing ∧
      (st.revocations cr pins proofs).1.unloggedSlot = st.unloggedSlot := by
  unfold CutSet.revocations
  split
  · simp
  · dsimp only
    split
    · rename_i st' added heq0
      obtain ⟨h1, h2, h3⟩ := JM.ok_of_triple_fst (P := fun (p : CutSet × List String) =>
        p.1.cuts = st.cuts ∧ p.1.capRing = st.capRing ∧ p.1.unloggedSlot = st.unloggedSlot) (by
          mvcgen [JM.ok?]
          invariants
          · ⇓⟨_, acc⟩ => ⌜acc.1.cuts = st.cuts ∧ acc.1.capRing = st.capRing ∧ acc.1.unloggedSlot = st.unloggedSlot⌝
          all_goals (try split) <;> simp_all) heq0
      simp only at h1 h2 h3
      simp [h1, h2, h3, (raiseFloor_caps _ _).1, (raiseFloor_caps _ _).2.1]
    · simp

theorem step_reply_caps (cr : Crypto) (d : Device) (c : Core) r now (h : InvCaps c) : InvCaps (step cr d c (.reply r now)) := by
  have ha := advance_caps h now
  have := revocations_caps cr (c.advance now).cuts ((c.advance now).pins d) r
  simp only [step, Core.reply]
  exact caps_eq ha this.1 this.2.1 this.2.2

theorem step_witness_caps (cr : Crypto) (d : Device) (c : Core) w (h : InvCaps c) : InvCaps (step cr d c (.witness w)) := by
  simp only [step, Core.witnessCertificates]
  split
  · exact h
  · split <;> (try split) <;> exact caps_eq h (by simp) (by simp [(raiseFloor_caps _ _).1]) (by simp [(raiseFloor_caps _ _).2.1])

/-- The monotonic clock keeps the counting invariant: the ring ages, and the slot
outlives the unlogged wide cut it holds. -/
theorem clock_caps (st : CutSet) (ms : Nat) (h : RingOk st ∧ SlotOk st) : RingOk (st.elapse ms).1 ∧ SlotOk (st.elapse ms).1 := by
  by_cases h0 : ms = 0
  · subst h0; rw [elapse_zero]; exact h
  rw [elapse_eq, if_neg h0]
  have e0 : (st.elapse0 ms).1.capRing = st.capRing ∧ (st.elapse0 ms).1.unloggedSlot = st.unloggedSlot := by
    unfold CutSet.elapse0; simp [h0]
  refine ⟨ringOk_clock (ringOk_eq h.1 e0.1) ms, ?_, ?_⟩
  · intro r hr
    simp only [CutSet.capsClock] at hr
    cases hs : (st.elapse0 ms).1.unloggedSlot with
    | none => rw [hs] at hr; cases hr
    | some x =>
      rw [hs] at hr; simp only [Option.bind_some] at hr
      split at hr
      · cases hr
      · cases hr; simp; omega
  · intro e he hw hl
    rw [capsClock_cuts] at he
    have he1 := (actHeld_sublist _ _ _).subset he
    rw [elapse0_cuts st ms h0] at he1
    obtain ⟨c, hc, hce⟩ := List.mem_filterMap.1 he1
    obtain ⟨k1, _, k3, _, _, _, _, _, _, k10, _, _, k13, _, _, _, _, _, k19, _, k21⟩ := ageCut_some hce
    obtain ⟨t, ht, hsum, hslot⟩ := h.2.held c hc (k10 ▸ hw) (k13 ▸ hl)
    obtain ⟨hl1, hl2⟩ := k19 t ht
    refine ⟨t - ms, hl1, ?_, ?_⟩
    · rw [k21]; omega
    · simp only [CutSet.capsClock, e0.2, hslot, Option.bind_some]
      have : ¬(c.ageMs + ms ≥ DAYS_30_MS) := by simp [PROVISIONAL_MS, DAYS_30_MS] at hsum ⊢; omega
      simp only [this, ↓reduceIte, k1, k3, k21]

theorem step_clock_caps (cr : Crypto) (d : Device) (c : Core) ms (h : InvCaps c) : InvCaps (step cr d c (.clock ms)) := by
  simp only [step, Core.clock]
  have := clock_caps c.cuts ms h
  exact caps_eq this (by simp) (by simp) (by simp)

/-- A restart keeps the counting invariant: the ring, the slot and the cuts come back. -/
theorem restart_caps {d : Device} {c : Core} (hi : Inv d c) (h : InvCaps c) : InvCaps (restart c) := by
  have hring : ∀ r ∈ c.cuts.capRing, r.ageMs < 2 ^ 64 := fun r hr => by
    have := h.1.young r hr; simp [CAP_KEEP_MS, DAY_MS] at this; omega
  have hslot : ∀ r, c.cuts.unloggedSlot = some r → r.ageMs < 2 ^ 64 := fun r hr => by
    have := h.2.young r hr; simp [DAYS_30_MS] at this; omega
  refine ⟨⟨?_, ?_, ?_, ?_⟩, ⟨?_, ?_⟩⟩
  · simp only [winCount, restart_ring_count hring]; exact h.1.day
  · simp only [winCount, restart_ring_count hring]; exact h.1.month
  · simp only [winCount, restart_ring_count hring]; exact h.1.year
  · intro r hr; exact h.1.young r ((mem_restart_ring hring r).1 hr)
  · rw [restart_slot_eq hslot]; exact h.2.young
  · intro e he hw hl
    rw [restart_slot_eq hslot]
    obtain ⟨e0, he0, rfl⟩ := mem_restart_cuts.1 he
    have hk := hi.cuts e0 he0
    have hrole : e0.role ≠ "tripwire" := by intro hx; have := hk.role; rw [hx] at this; simp [ROLES] at this
    have hw0 : e0.wide = true := by simpa using hw
    have hl0 : e0.logIndex = none := by
      rw [cutBack_logIndex e0 (by have := hk.logIndex; cases hx : e0.logIndex <;> simp_all; omega)] at hl; exact hl
    obtain ⟨t, ht, hsum, hs⟩ := h.2.held e0 he0 hw0 hl0
    have hage : e0.ageMs < 2 ^ 64 := by simp [PROVISIONAL_MS] at hsum; omega
    have hprov : e0.provisionalLeftMs.all (· < 2 ^ 64) = true := by rw [ht]; simp [PROVISIONAL_MS] at hsum ⊢; omega
    have hkey : e0.role = "system" → e0.key = "" := fun hs' => (hk.system hs').1
    refine ⟨t, by rw [cutBack_provisional e0 hprov]; exact ht, by rw [cutBack_ageMs e0 hage]; exact hsum, ?_⟩
    rw [cutBack_key e0 hkey, cutBack_ageMs e0 hage]; simpa using hs

/-- Every reachable state keeps the counting invariant. -/
theorem reach_caps {cr : Crypto} {d : Device} {c : Core} (hr : Reach cr d c) : InvCaps c := by
  induction hr with
  | init => exact ⟨⟨by simp [winCount], by simp [winCount], by simp [winCount], by simp⟩, ⟨by simp, by simp⟩⟩
  | @step c m hr ih =>
    have hi := reach_inv hr
    cases m with
    | cut b now => exact step_cut_caps cr d c b now hi ih
    | own id why => exact step_own_caps cr d c id why hi ih
    | lift b oa now => exact step_lift_caps cr d c b oa now hi ih
    | lease b now => exact step_lease_caps cr d c b now ih
    | reply r now => exact step_reply_caps cr d c r now ih
    | witness w => exact step_witness_caps cr d c w ih
    | renew n => exact ih
    | clock ms => exact step_clock_caps cr d c ms ih
    | restart => exact restart_caps hi ih

end HeartProofs.Props
