-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Props.Reachable
/-!
# Proposition 7: Lower Only

"Messages from the Command Center can only take things away. They can
never make a device do something new." On the switch, what a device may do
with a brain is what `brain_consult` allows: a model and a use, under the
lease it holds, not covered by a cut (`Allowed`). For every message the
Command Center can send (a Cut, a Lift, a Lease, a renewal reply's
revocations and witness certificates), for any signature check:

* a Cut, revocations and witness certificates allow nothing that was not
  allowed before (`lower_only_cut`, `_reply`, `_witness`);
* a Lift allows only what the lease already held allows (`lower_only_lift`);
* a Lease allows only what that lease names, after the judge accepted it
  (`lower_only_lease`).

What an answer may then do passes the gate, which is agent B's part
(Propositions 3, 4, 10); this file is the switch's part.
-/
set_option linter.unusedSimpArgs false

namespace HeartProofs.Props
open HeartProofs.Switch

/-- The device may consult a brain for `model` and `use_` (`brain_consult` succeeds). -/
def Allowed (c : Core) (model : JVal) (use_ : String) : Prop := ∃ n, c.consult model use_ = .ok n

/-- The lease held names the model and the use and runs at this monotonic time. -/
def LeaseAllows (c : Core) (model : JVal) (use_ : String) : Prop :=
  ∃ l, c.lease = some l ∧ l.received ≤ c.mono ∧ c.mono < l.ends ∧
    l.models.any (fun m => m.get "id" == model.get "id" && m.get "version" == model.get "version") = true ∧
    l.uses.contains use_ = true

/-- A cut covers the model or the use. -/
def Covered (st : CutSet) (model : JVal) (use_ : String) : Bool :=
  st.modelCut (model.get "id").text (model.get "version").text || st.useCut use_

theorem allowed_iff (c : Core) (model : JVal) (use_ : String) :
    Allowed c model use_ ↔
      ((model.asObj?.any fun m => m.all fun (k, _) => ["id", "version", "sha256", "local"].contains k) &&
        ((model.get "id").asStr?.any fun s => !s.isEmpty && blen s ≤ 200) &&
        ((model.get "version").asStr?.any fun s => !s.isEmpty && blen s ≤ 100) && USES.contains use_) = true ∧
      LeaseAllows c model use_ ∧ Covered c.cuts model use_ = false := by
  unfold Allowed LeaseAllows Covered Core.consult
  dsimp only
  cases hl : c.lease with
  | none => simp; intro x; (repeat' split) <;> simp
  | some l =>
    simp only [Option.some.injEq, exists_eq_left']
    (repeat' split) <;> (try simp_all) <;> (try omega)
    all_goals grind

/-- Every cut of `a` is still in `b`: whatever `a` covers, `b` covers. -/
theorem covered_mono {a b : CutSet} (h : Keeps a.cuts b.cuts) (model : JVal) (use_ : String) :
    Covered a model use_ = true → Covered b model use_ = true := by
  simp only [Covered, CutSet.modelCut, CutSet.useCut, CutSet.full, Bool.or_eq_true, List.any_eq_true]
  have lift : ∀ (P : CutEntry → Bool), (∀ e e', SameCut e e' → P e = P e') →
      (∃ x ∈ a.cuts, P x = true) → ∃ x ∈ b.cuts, P x = true := by
    intro P hP ⟨x, hx, hpx⟩
    obtain ⟨y, hy, hs⟩ := h x hx
    exact ⟨y, hy, (hP x y hs) ▸ hpx⟩
  have hk : ∀ e e' : CutEntry, SameCut e e' → (e.kind == "brain-off") = (e'.kind == "brain-off") := by
    intro e e' hs; rw [hs.2.2.2.2.1]
  have hm : ∀ e e' : CutEntry, SameCut e e' →
      (e.model.any fun (i, v) => i == (model.get "id").text && (v.isEmpty || v == (model.get "version").text)) =
      (e'.model.any fun (i, v) => i == (model.get "id").text && (v.isEmpty || v == (model.get "version").text)) := by
    intro e e' hs; rw [hs.2.2.2.2.2.1]
  have hu : ∀ e e' : CutEntry, SameCut e e' → (e.use_ == some use_) = (e'.use_ == some use_) := by
    intro e e' hs; rw [hs.2.2.2.2.2.2]
  intro hcov
  rcases hcov with (hf | hmod) | (hf | huse)
  · exact Or.inl (Or.inl (lift _ hk hf))
  · exact Or.inl (Or.inr (lift _ hm hmod))
  · exact Or.inr (Or.inl (lift _ hk hf))
  · exact Or.inr (Or.inr (lift _ hu huse))

theorem allowed_congr {c c' : Core} (model : JVal) (use_ : String) (hl : c'.lease = c.lease) (hm : c'.mono = c.mono)
    (hc : Covered c'.cuts model use_ = false → Covered c.cuts model use_ = false) :
    Allowed c' model use_ → Allowed c model use_ := by
  rw [allowed_iff, allowed_iff]
  intro ⟨h1, ⟨l, hl', h2, h3, h4, h5⟩, h6⟩
  exact ⟨h1, ⟨l, hl ▸ hl', hm ▸ h2, hm ▸ h3, h4, h5⟩, hc h6⟩

theorem cut_lease (cr : Crypto) (d : Device) (c : Core) b now :
    ((step cr d c (.cut b now)).lease = c.lease ∨ (step cr d c (.cut b now)).lease = none) ∧
      (step cr d c (.cut b now)).mono = c.mono := by
  simp only [step, Core.signalApplied]
  split
  · split <;> simp
  · split <;> (try split) <;> simp [Core.brainless]

/-- A Cut allows nothing that was not allowed before. -/
theorem lower_only_cut {cr : Crypto} {d : Device} {c : Core} (hr : Reach cr d c) b now (model : JVal) (use_ : String) :
    Allowed (step cr d c (.cut b now)) model use_ → Allowed c model use_ := by
  intro ha
  obtain ⟨hl, hm⟩ := cut_lease cr d c b now
  have hk := (step_cut cr d c b now (reach_inv hr)).1
  rcases hl with hl | hl
  · exact allowed_congr model use_ hl hm (fun h => by
      cases hcov : Covered c.cuts model use_
      · rfl
      · rw [covered_mono hk model use_ hcov] at h; cases h) ha
  · obtain ⟨_, ⟨l, hl', _⟩, _⟩ := (allowed_iff _ _ _).1 ha
    rw [hl] at hl'; cases hl'

/-- A renewal reply's revocations allow nothing new. -/
theorem lower_only_reply (cr : Crypto) (d : Device) (c : Core) r now (model : JVal) (use_ : String) :
    Allowed (step cr d c (.reply r now)) model use_ → Allowed c model use_ :=
  allowed_congr model use_ rfl rfl (fun h => by
    have := (step_reply cr d c r now).1
    simp only [Covered, CutSet.modelCut, CutSet.useCut, CutSet.full] at h ⊢; rw [this] at h; exact h)

/-- Witness certificates allow nothing new. -/
theorem lower_only_witness (cr : Crypto) (d : Device) (c : Core) w (model : JVal) (use_ : String) :
    Allowed (step cr d c (.witness w)) model use_ → Allowed c model use_ := by
  have hs : (step cr d c (.witness w)).lease = c.lease ∧ (step cr d c (.witness w)).mono = c.mono := by
    simp only [step, Core.witnessCertificates]; split
    · simp
    · split <;> simp
  exact allowed_congr model use_ hs.1 hs.2 (fun h => by
    have := (step_witness cr d c w).1
    simp only [Covered, CutSet.modelCut, CutSet.useCut, CutSet.full] at h ⊢; rw [this] at h; exact h)

/-- A Lift allows only what the lease already held allows. -/
theorem lower_only_lift (cr : Crypto) (d : Device) (c : Core) b oa now (model : JVal) (use_ : String) :
    Allowed (step cr d c (.lift b oa now)) model use_ → LeaseAllows c model use_ := by
  have hs : (step cr d c (.lift b oa now)).lease = c.lease ∧ (step cr d c (.lift b oa now)).mono = c.mono := by
    simp only [step, Core.liftAt]; split
    · split <;> simp
    · simp
    · simp
    · split <;> simp
    · split <;> simp
  intro ha
  obtain ⟨_, ⟨l, hl, h1, h2, h3, h4⟩, _⟩ := (allowed_iff _ _ _).1 ha
  exact ⟨l, hs.1 ▸ hl, hs.2 ▸ h1, hs.2 ▸ h2, h3, h4⟩

/-- A Lease allows only what that lease names, once the judge accepted it;
a refused lease changes nothing. -/
theorem lower_only_lease (cr : Crypto) (d : Device) (c : Core) b now (model : JVal) (use_ : String) :
    Allowed (step cr d c (.lease b now)) model use_ →
      Allowed c model use_ ∨
      ∃ judged fresh head, (Core.leaseChecks cr d (c.advance now) b now).run0 = (.ok (judged, fresh), head) ∧
        ((b.get "lease").get "models").items.any
          (fun m => m.get "id" == model.get "id" && m.get "version" == model.get "version") = true ∧
        ((b.get "lease").get "uses").strings.contains use_ = true ∧ Covered c.cuts model use_ = false := by
  intro ha
  have hcuts := (step_lease cr d c b now).1
  simp only [step, Core.leaseJudged] at ha hcuts
  split at ha
  · left
    refine allowed_congr model use_ ?_ ?_ ?_ ha
    · split <;> rfl
    · split <;> rfl
    · intro h; simp only [Covered, CutSet.modelCut, CutSet.useCut, CutSet.full] at h ⊢
      split at h <;> simpa using h
  · right
    rename_i judged fresh head heq
    obtain ⟨_, ⟨l, hl, _, _, h3, h4⟩, h5⟩ := (allowed_iff _ _ _).1 ha
    simp only [Option.some.injEq] at hl
    subst hl
    refine ⟨judged, fresh, head, heq, h3, h4, ?_⟩
    simp only [Covered, CutSet.modelCut, CutSet.useCut, CutSet.full, raiseFloor_cuts, advance_cuts, commitJobs_cuts] at h5 ⊢
    (repeat' split at h5) <;> simpa using h5

end HeartProofs.Props
