-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Props.Reachable
import HeartProofs.Props.LiftCheck
/-!
# Proposition 8: A Cut Sticks

"Once the AI is cut, no permission, trick, restart or clock change brings
it back. Only the right people, lifting that very cut, can; some cuts ...
also fade after a day."

`cut_sticks`: in every reachable state, after any step at all (any message,
any signature check), each cut in force is still in force — the same ID,
signer, scope and what it removes (`SameCut`) — unless

* the step is the monotonic clock and the cut is provisional with no more
  time left than the step (its lapse rule, API 7.4 rules 10.3 and 10.5), or
* the step is the monotonic clock and a Lift held for this cut (same ID, same
  signer) reaches its hour of cooling-off with the cut's veto epoch unchanged
  (rule 13.1), or
* the step is a Lift whose `cut` names this cut, and `check_lift` (the
  table of rule 13) accepted it as `lifts`, on a row with no cooling-off.

So a Lease, a renewal reply, witness certificates, a renewal, the wall
clock (`now`, in every message), a Cut, the system's own cut and a
restart never remove a cut. What check_lift demands of the signers, row by
row, is the table itself; `Liftable.lean` proves what a Lift of a wide cut
must carry.
-/
set_option linter.unusedSimpArgs false

namespace HeartProofs.Props
open HeartProofs.Switch

theorem keeps_of_eq {a b : List CutEntry} (h : b = a) : Keeps a b := h ▸ Keeps.refl a

/-- A cut the held Lifts take away: a Lift held for it reached its hour, and
the cut's veto epoch is the one held. -/
theorem actHeld_removed (cuts : List CutEntry) (held : List HeldLift) (ms : Nat) (hu : IdsUnique cuts)
    {y : CutEntry} (hy : y ∈ cuts) (hny : y ∉ (CutSet.actHeld cuts held ms).1) :
    ∃ h ∈ held, h.cut = y.id ∧ h.key = y.key ∧ h.wait ≤ h.ageMs + ms ∧ h.epoch = y.epoch := by
  unfold CutSet.actHeld at hny
  suffices ∀ (hs : List HeldLift) (c0 : List CutEntry) (h0 : List HeldLift), c0.Sublist cuts → y ∈ c0 →
      y ∉ (hs.foldl (fun (acc : List CutEntry × List HeldLift) (h : HeldLift) =>
        let h := { h with ageMs := h.ageMs + ms }
        match acc.1.find? (fun c => c.id == h.cut && c.key == h.key) with
        | none => (acc.1, acc.2)
        | some c =>
          if h.ageMs ≥ h.wait then
            (if c.epoch == h.epoch then acc.1.filter (fun x => !(x.id == h.cut && x.key == h.key)) else acc.1, acc.2)
          else (acc.1, acc.2 ++ [h])) (c0, h0)).1 →
      ∃ h ∈ hs, h.cut = y.id ∧ h.key = y.key ∧ h.wait ≤ h.ageMs + ms ∧ h.epoch = y.epoch from
    this held cuts [] (List.Sublist.refl _) hy hny
  intro hs
  induction hs with
  | nil => intro c0 h0 _ hy0 hn; exact absurd hy0 hn
  | cons h rest ih =>
    intro c0 h0 hc hy0 hn
    simp only [List.foldl_cons] at hn
    split at hn
    · obtain ⟨h', hh', hrest⟩ := ih c0 h0 hc hy0 hn; exact ⟨h', List.mem_cons_of_mem _ hh', hrest⟩
    · rename_i x hfx
      split at hn
      · split at hn
        · by_cases hy1 : y ∈ c0.filter (fun x => !(x.id == h.cut && x.key == h.key))
          · obtain ⟨h', hh', hrest⟩ := ih _ h0 ((List.filter_sublist).trans hc) hy1 hn
            exact ⟨h', List.mem_cons_of_mem _ hh', hrest⟩
          · rename_i hge heps
            have hy2 : (y.id == h.cut && y.key == h.key) = true :=
              Classical.byContradiction fun hc2 => hy1 (List.mem_filter.2 ⟨hy0, by
                cases h1 : (y.id == h.cut) <;> cases h2 : (y.key == h.key) <;> simp_all⟩)
            simp only [Bool.and_eq_true, beq_iff_eq] at hy2
            have hx := List.mem_of_find?_eq_some hfx
            have hpx := List.find?_some hfx
            simp only [Bool.and_eq_true, beq_iff_eq] at hpx
            have hxy : x = y := IdsUnique.eq (hu.sublist hc) hx hy0 (by rw [hpx.1, hy2.1])
            subst hxy
            simp only [beq_iff_eq] at heps
            exact ⟨h, List.mem_cons_self, hy2.1.symm, hy2.2.symm, by simpa [HeldLift.wait] using hge, heps.symm⟩
        · obtain ⟨h', hh', hrest⟩ := ih c0 h0 hc hy0 hn; exact ⟨h', List.mem_cons_of_mem _ hh', hrest⟩
      · obtain ⟨h', hh', hrest⟩ := ih c0 _ hc hy0 hn; exact ⟨h', List.mem_cons_of_mem _ hh', hrest⟩

/-- Proposition 8, for one step. -/
theorem cut_sticks {cr : Crypto} {d : Device} {c : Core} (hr : Reach cr d c) (m : Msg) {e : CutEntry}
    (he : e ∈ c.cuts.cuts) :
    (∃ e' ∈ (step cr d c m).cuts.cuts, SameCut e e') ∨
    (∃ ms t, m = .clock ms ∧ e.provisionalLeftMs = some t ∧ t ≤ ms) ∨
    (∃ ms hl, m = .clock ms ∧ hl ∈ c.cuts.held ∧ hl.cut = e.id ∧ hl.key = e.key ∧ hl.wait ≤ hl.ageMs + ms ∧
      hl.epoch = e.epoch) ∨
    (∃ b oa now head, m = .lift b oa now ∧ ((b.get "lift").get "cut").asStr? = some e.id ∧
      ((c.advance now).cuts.checkLift cr ((c.advance now).pins d) d.facts b oa (Core.trustedWall now)).run0 =
        (.ok (.lifts e.id), head)) := by
  have hi := reach_inv hr
  cases m with
  | cut b now => exact Or.inl ((step_cut cr d c b now hi).1 e he)
  | own id why => exact Or.inl ((step_own cr d c id why hi).1 e he)
  | lease b now => exact Or.inl (keeps_of_eq (step_lease cr d c b now).1 e he)
  | reply r now => exact Or.inl (keeps_of_eq (step_reply cr d c r now).1 e he)
  | witness w => exact Or.inl (keeps_of_eq (step_witness cr d c w).1 e he)
  | renew n => exact Or.inl ⟨e, he, SameCut.refl e⟩
  | clock ms =>
    by_cases h0 : ms = 0
    · subst h0; left; refine ⟨e, ?_, SameCut.refl e⟩
      simp only [step, Core.clock, lapseClock_cuts, elapse_zero]; exact he
    · simp only [step, Core.clock, lapseClock_cuts]
      rw [elapse_eq, if_neg h0, capsClock_cuts, elapse0_cuts _ _ h0]
      cases ha : CutSet.ageCut ms e with
      | some e' =>
        obtain ⟨e1, e2, e3, e4, e5, e6, e7, _, _, _, _, _, _, e14, _⟩ := ageCut_some ha
        have hm : e' ∈ c.cuts.cuts.filterMap (CutSet.ageCut ms) := List.mem_filterMap.2 ⟨e, he, ha⟩
        by_cases hin : e' ∈ (CutSet.actHeld (c.cuts.cuts.filterMap (CutSet.ageCut ms)) (c.cuts.elapse0 ms).1.held ms).1
        · exact Or.inl ⟨e', hin, ⟨e1, e2, e3, e4, e5, e6, e7⟩⟩
        · have hu1 : IdsUnique (c.cuts.cuts.filterMap (CutSet.ageCut ms)) :=
            List.Nodup.sublist (ids_filterMap _ _ (fun _ _ h => (ageCut_some h).1)) hi.ids
          obtain ⟨hl, hhl, h1, h2, h3, h4⟩ := actHeld_removed _ _ ms hu1 hm hin
          have hhl' : hl ∈ c.cuts.held := by
            have : (c.cuts.elapse0 ms).1.held = c.cuts.held := by unfold CutSet.elapse0; split <;> rfl
            rwa [this] at hhl
          exact Or.inr (Or.inr (Or.inl ⟨ms, hl, rfl, hhl', by rw [h1, e1], by rw [h2, e3], h3, by rw [h4, e14]⟩))
      | none =>
        obtain ⟨t, ht, hle⟩ := ageCut_none ha
        exact Or.inr (Or.inl ⟨ms, t, rfl, ht, hle⟩)
  | restart =>
    left
    have hk := hi.cuts e he
    refine ⟨cutBack e, mem_restart_cuts.2 ⟨e, he, rfl⟩, sameCut_cutBack e hk.trip ?_ (fun hs => (hk.system hs).1)⟩
    intro hx; have := hk.role; rw [hx] at this; simp [ROLES] at this
  | lift b oa now =>
    obtain ⟨hcase, _⟩ := step_lift cr d c b oa now hi
    rcases hcase with hsame | ⟨id, head, hcheck, hcuts⟩
    · exact Or.inl (keeps_of_eq hsame e he)
    · by_cases hid : e.id = id
      · right; right; right
        have := JM.ok_of_triple (checkLift_spec cr (c.advance now).cuts ((c.advance now).pins d) d.facts b oa
          (Core.trustedWall now)) hcheck
        rcases this with ⟨_, hs⟩ | ⟨e0, _, hname, hr0⟩
        · cases hs
        have : e0.id = id := by
          rcases hr0 with ⟨h, _⟩ | h | ⟨_, h, _⟩ <;> cases h; rfl
        exact ⟨b, oa, now, head, rfl, by rw [hname, this, hid], by rw [hid]; exact hcheck⟩
      · left
        refine ⟨e, ?_, SameCut.refl e⟩
        rw [hcuts]; simp [he, hid]

/-- No Lease, renewal reply, witness certificates, renewal, restart, Cut or
system's own cut removes a cut (the steps that are not a Lift or the
monotonic clock). -/
theorem no_lease_removes_cut {cr : Crypto} {d : Device} {c : Core} (hr : Reach cr d c) (m : Msg)
    (hm : ∀ b oa now, m ≠ .lift b oa now) (hc : ∀ ms, m ≠ .clock ms) {e : CutEntry} (he : e ∈ c.cuts.cuts) :
    ∃ e' ∈ (step cr d c m).cuts.cuts, SameCut e e' := by
  rcases cut_sticks hr m he with h | ⟨ms, _, hms, _⟩ | ⟨ms, _, hms, _⟩ | ⟨b, oa, now, _, hb, _⟩
  · exact h
  · exact absurd hms (hc ms)
  · exact absurd hms (hc ms)
  · exact absurd hb (hm b oa now)

/-- A cut that is not provisional never lapses on the clock: a clock step
keeps it unless a Lift held for it acts. `hno` says no Lift is held for it
(same cut ID, same key); a held Lift whose hour has run is the one way the
clock ends a lasting cut (rule 13.1), so the statement needs it. -/
theorem lasting_survives_clock {cr : Crypto} {d : Device} {c : Core} (hr : Reach cr d c) (ms : Nat)
    {e : CutEntry} (he : e ∈ c.cuts.cuts) (hp : e.provisionalLeftMs = none)
    (hno : ∀ hl ∈ c.cuts.held, hl.cut = e.id → hl.key = e.key → False) :
    ∃ e' ∈ (step cr d c (.clock ms)).cuts.cuts, SameCut e e' := by
  rcases cut_sticks hr (.clock ms) he with h | ⟨_, t, _, ht, _⟩ | ⟨_, hl, _, hhl, h1, h2, _⟩ | ⟨_, _, _, _, hb, _⟩
  · exact h
  · rw [hp] at ht; cases ht
  · exact (hno hl hhl h1 h2).elim
  · cases hb

end HeartProofs.Props
