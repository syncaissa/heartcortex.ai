-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Switch.Core
import Std.Tactic.Do
/-!
# Tools for the proofs about the switch judge

The judge (`Switch/Judge.lean`, `Switch/Core.lean`) is written in the `JM`
monad (`ExceptT Refusal (StateM Nat)`). The proofs use Lean's own
verification-condition generator (`mvcgen`, `Std.Do`): a Hoare triple
`⦃P⦄ prog ⦃post⟨ok, refused⟩⦄` is proved by `mvcgen`, then turned into a
plain statement about the result with `JM.of_triple`.

Nothing here adds to the model: these are lemmas about A's functions.
-/
set_option linter.deprecated.syntax false

namespace HeartProofs.Props
open HeartProofs.Switch
open Std.Do

/-- A triple about a judgement, read as a statement about its run. -/
theorem JM.of_triple {α} {m : JM α} {P : α → Nat → Prop} {E : Refusal → Nat → Prop}
    (h : ⦃⌜True⌝⦄ m ⦃post⟨fun a s => ⌜P a s⌝, fun e s => ⌜E e s⌝⟩⦄) (s : Nat) :
    match (ExceptT.run m).run s with
    | (.ok a, s') => P a s'
    | (.error e, s') => E e s' := by
  have := h s True.intro
  simp only [wp, PredTrans.pushExcept, PredTrans.pushArg, StateT.run, Id.run, PredTrans.apply] at this ⊢
  revert this
  generalize ExceptT.run m s = r
  rcases r with ⟨_ | _, _⟩ <;> exact id

/-- The same, for `run0` and an accepted result. -/
theorem JM.ok_of_triple {α} {m : JM α} {P : α → Prop}
    (h : ⦃⌜True⌝⦄ m ⦃post⟨fun a _ => ⌜P a⌝, fun _ _ => ⌜True⌝⟩⦄) {a : α} {s : Nat}
    (hr : m.run0 = (.ok a, s)) : P a := by
  have := JM.of_triple h 0
  simp only [JM.run0] at hr
  rw [hr] at this
  exact this

/-- Every judgement meets the trivial specification; used as the
specification of a call whose result a proof does not need. -/
theorem JM.triv {α} (m : JM α) : ⦃⌜True⌝⦄ m ⦃post⟨fun _ _ => ⌜True⌝, fun _ _ => ⌜True⌝⟩⦄ := by
  intro s _
  simp only [wp, PredTrans.pushExcept, PredTrans.pushArg, StateT.run, Id.run, PredTrans.apply]
  generalize ExceptT.run m s = r
  rcases r with ⟨_ | _, _⟩ <;> exact ⟨⟩

-- Calls whose results the proofs do not need.
@[spec] theorem certify_spec cr root cert p a t rv f :
    ⦃⌜True⌝⦄ certify cr root cert p a t rv f ⦃post⟨fun _ _ => ⌜True⌝, fun _ _ => ⌜True⌝⟩⦄ := JM.triv _
@[spec] theorem certifyFor_spec cr root cert p a t rv f :
    ⦃⌜True⌝⦄ certifyFor cr root cert p a t rv f ⦃post⟨fun _ _ => ⌜True⌝, fun _ _ => ⌜True⌝⟩⦄ := JM.triv _
@[spec] theorem certifyForCc_spec cr root cert p k a t rv f :
    ⦃⌜True⌝⦄ certifyForCc cr root cert p k a t rv f ⦃post⟨fun _ _ => ⌜True⌝, fun _ _ => ⌜True⌝⟩⦄ := JM.triv _

-- ---------------------------------------------------------------- the same cut

/-- `e'` is the cut `e`: same ID, signer, scope and what it removes. -/
def SameCut (e e' : CutEntry) : Prop :=
  e'.id = e.id ∧ e'.role = e.role ∧ e'.key = e.key ∧ e'.scope = e.scope ∧ e'.kind = e.kind ∧
    e'.model = e.model ∧ e'.use_ = e.use_

theorem SameCut.refl (e : CutEntry) : SameCut e e := by simp [SameCut]

theorem SameCut.trans {a b c : CutEntry} (h1 : SameCut a b) (h2 : SameCut b c) : SameCut a c := by
  simp only [SameCut] at *; grind

/-- Every cut of `a` is still in `b`. -/
def Keeps (a b : List CutEntry) : Prop := ∀ e ∈ a, ∃ e' ∈ b, SameCut e e'

theorem Keeps.refl (a : List CutEntry) : Keeps a a := fun e h => ⟨e, h, SameCut.refl e⟩

theorem Keeps.append (a b : List CutEntry) : Keeps a (a ++ b) :=
  fun e h => ⟨e, by simp [h], SameCut.refl e⟩

theorem Keeps.map (a : List CutEntry) (f : CutEntry → CutEntry) (hf : ∀ e ∈ a, SameCut e (f e)) :
    Keeps a (a.map f) :=
  fun e h => ⟨f e, List.mem_map_of_mem h, hf e h⟩

theorem Keeps.trans {a b c : List CutEntry} (h1 : Keeps a b) (h2 : Keeps b c) : Keeps a c := by
  intro e he
  obtain ⟨e1, h1m, h1s⟩ := h1 e he
  obtain ⟨e2, h2m, h2s⟩ := h2 e1 h1m
  exact ⟨e2, h2m, h1s.trans h2s⟩

/-- IDs are unique in the cut set. -/
def IdsUnique (l : List CutEntry) : Prop := (l.map (·.id)).Nodup

theorem IdsUnique.eq {l : List CutEntry} (h : IdsUnique l) {a b : CutEntry} (ha : a ∈ l) (hb : b ∈ l)
    (hid : a.id = b.id) : a = b := by
  induction l with
  | nil => simp at ha
  | cons x xs ih =>
    simp only [IdsUnique, List.map_cons, List.nodup_cons, List.mem_map] at h
    simp only [List.mem_cons] at ha hb
    rcases ha with rfl | ha <;> rcases hb with rfl | hb
    · rfl
    · exact absurd ⟨b, hb, hid.symm⟩ h.1
    · exact absurd ⟨a, ha, hid⟩ h.1
    · exact ih h.2 ha hb

/-- A map that changes only the cut with one ID, into the same cut. -/
theorem keeps_map_if {l : List CutEntry} (hu : IdsUnique l) {p : CutEntry → Bool} {t e : CutEntry}
    (ht : t ∈ l) (hp : ∀ c, p c = true → c.id = t.id) (he : SameCut t e) :
    Keeps l (l.map fun c => if p c = true then e else c) := by
  apply Keeps.map; intro c hc
  by_cases h : p c = true
  · simp only [h, ↓reduceIte]; have := hu.eq hc ht (hp c h); subst this; exact he
  · have h' : p c = false := by simpa using h
    simp only [h', Bool.false_eq_true, ↓reduceIte]; exact SameCut.refl c

-- ---------------------------------------------------------------- the cut set's helpers

@[simp] theorem makeRoom_cuts (st : CutSet) l : (st.makeRoom l).1.cuts = st.cuts := by
  unfold CutSet.makeRoom; split <;> rfl
@[simp] theorem makeRoom_cap (st : CutSet) l : (st.makeRoom l).1.cap = st.cap := by
  unfold CutSet.makeRoom; split <;> rfl
@[simp] theorem makeRoom_wideHistory (st : CutSet) l : (st.makeRoom l).1.wideHistory = st.wideHistory := by
  unfold CutSet.makeRoom; split <;> rfl
@[simp] theorem rememberLimited_cuts (st : CutSet) l x : (st.rememberLimited l x).1.cuts = st.cuts := by
  unfold CutSet.rememberLimited; split
  · rfl
  · split <;> simp
@[simp] theorem rememberLimited_cap (st : CutSet) l x : (st.rememberLimited l x).1.cap = st.cap := by
  unfold CutSet.rememberLimited; split
  · rfl
  · split <;> simp
@[simp] theorem rememberLimited_wideHistory (st : CutSet) l x :
    (st.rememberLimited l x).1.wideHistory = st.wideHistory := by
  unfold CutSet.rememberLimited; split
  · rfl
  · split <;> simp
theorem rememberLimited_caps (st : CutSet) l x :
    (st.rememberLimited l x).1.capRing = st.capRing ∧ (st.rememberLimited l x).1.unloggedSlot = st.unloggedSlot ∧
    (st.rememberLimited l x).1.held = st.held ∧ (st.rememberLimited l x).1.drills = st.drills ∧
    (st.rememberLimited l x).1.epoch = st.epoch := by
  unfold CutSet.rememberLimited; split
  · simp
  · split
    · simp
    · simp [CutSet.makeRoom]; split <;> simp
@[simp] theorem rememberLimited_capRing (st : CutSet) l x : (st.rememberLimited l x).1.capRing = st.capRing :=
  (rememberLimited_caps st l x).1
@[simp] theorem rememberLimited_unloggedSlot (st : CutSet) l x :
    (st.rememberLimited l x).1.unloggedSlot = st.unloggedSlot := (rememberLimited_caps st l x).2.1
@[simp] theorem rememberLimited_held (st : CutSet) l x : (st.rememberLimited l x).1.held = st.held :=
  (rememberLimited_caps st l x).2.2.1
@[simp] theorem rememberLimited_drills (st : CutSet) l x : (st.rememberLimited l x).1.drills = st.drills :=
  (rememberLimited_caps st l x).2.2.2.1
@[simp] theorem rememberLimited_epoch (st : CutSet) l x : (st.rememberLimited l x).1.epoch = st.epoch :=
  (rememberLimited_caps st l x).2.2.2.2
theorem rememberLimited_refunds (st : CutSet) l x :
    (st.rememberLimited l x).1.capRing = st.capRing ∧ (st.rememberLimited l x).1.drills = st.drills ∧
    (st.rememberLimited l x).1.drillRefunds = st.drillRefunds := by
  unfold CutSet.rememberLimited; split
  · simp
  · split
    · simp
    · simp [CutSet.makeRoom]; split <;> simp
@[simp] theorem rememberLimited_drillRefunds (st : CutSet) l x :
    (st.rememberLimited l x).1.drillRefunds = st.drillRefunds :=
  (rememberLimited_refunds st l x).2.2
@[simp] theorem remember_cuts (st : CutSet) (s i a) : (st.remember s i a).cuts = st.cuts := by
  unfold CutSet.remember; split <;> split <;> simp
@[simp] theorem remember_cap (st : CutSet) (s i a) : (st.remember s i a).cap = st.cap := by
  unfold CutSet.remember; split <;> split <;> simp
@[simp] theorem remember_wideHistory (st : CutSet) (s i a) : (st.remember s i a).wideHistory = st.wideHistory := by
  unfold CutSet.remember; split <;> split <;> simp
theorem remember_caps (st : CutSet) (s i a) :
    (st.remember s i a).capRing = st.capRing ∧ (st.remember s i a).unloggedSlot = st.unloggedSlot ∧
    (st.remember s i a).held = st.held ∧ (st.remember s i a).drills = st.drills ∧
    (st.remember s i a).epoch = st.epoch := by
  unfold CutSet.remember; split <;> split <;> simp
@[simp] theorem remember_capRing (st : CutSet) (s i a) : (st.remember s i a).capRing = st.capRing := (remember_caps st s i a).1
@[simp] theorem remember_unloggedSlot (st : CutSet) (s i a) : (st.remember s i a).unloggedSlot = st.unloggedSlot :=
  (remember_caps st s i a).2.1
@[simp] theorem remember_held (st : CutSet) (s i a) : (st.remember s i a).held = st.held := (remember_caps st s i a).2.2.1
@[simp] theorem remember_drills (st : CutSet) (s i a) : (st.remember s i a).drills = st.drills :=
  (remember_caps st s i a).2.2.2.1
@[simp] theorem remember_epoch (st : CutSet) (s i a) : (st.remember s i a).epoch = st.epoch := (remember_caps st s i a).2.2.2.2
@[simp] theorem raiseFloor_cuts (st : CutSet) a : (st.raiseFloor a).cuts = st.cuts := by
  unfold CutSet.raiseFloor; split <;> rfl
@[simp] theorem raiseFloor_cap (st : CutSet) a : (st.raiseFloor a).cap = st.cap := by
  unfold CutSet.raiseFloor; split <;> rfl
@[simp] theorem raiseFloor_wideHistory (st : CutSet) a : (st.raiseFloor a).wideHistory = st.wideHistory := by
  unfold CutSet.raiseFloor; split <;> rfl
@[simp] theorem countForgery_cuts (st : CutSet) s : (st.countForgery s).cuts = st.cuts := rfl
@[simp] theorem countForgery_cap (st : CutSet) s : (st.countForgery s).cap = st.cap := rfl
@[simp] theorem countForgery_wideHistory (st : CutSet) s : (st.countForgery s).wideHistory = st.wideHistory := rfl
@[simp] theorem dropEnded_cuts (st : CutSet) n : (st.dropEndedRevocations n).cuts = st.cuts := by
  unfold CutSet.dropEndedRevocations; dsimp only; (repeat' split) <;> rfl
@[simp] theorem dropEnded_cap (st : CutSet) n : (st.dropEndedRevocations n).cap = st.cap := by
  unfold CutSet.dropEndedRevocations; dsimp only; (repeat' split) <;> rfl
@[simp] theorem dropEnded_wideHistory (st : CutSet) n :
    (st.dropEndedRevocations n).wideHistory = st.wideHistory := by
  unfold CutSet.dropEndedRevocations; dsimp only; (repeat' split) <;> rfl
@[simp] theorem advance_cuts (c : Core) n : (c.advance n).cuts.cuts = c.cuts.cuts := by simp [Core.advance]
@[simp] theorem advance_cap (c : Core) n : (c.advance n).cuts.cap = c.cuts.cap := by simp [Core.advance]
@[simp] theorem advance_wideHistory (c : Core) n : (c.advance n).cuts.wideHistory = c.cuts.wideHistory := by
  simp [Core.advance]
@[simp] theorem advance_lease (c : Core) n : (c.advance n).lease = c.lease := rfl
@[simp] theorem advance_mono (c : Core) n : (c.advance n).mono = c.mono := rfl

-- The jobs of keys (rule 16) are kept beside the cuts, and change nothing else.

theorem commitJobs_fields (st : CutSet) (jobs : List (String × String)) :
    (st.commitJobs jobs).cuts = st.cuts ∧ (st.commitJobs jobs).cap = st.cap ∧
    (st.commitJobs jobs).wideHistory = st.wideHistory ∧ (st.commitJobs jobs).capRing = st.capRing ∧
    (st.commitJobs jobs).unloggedSlot = st.unloggedSlot ∧ (st.commitJobs jobs).held = st.held ∧
    (st.commitJobs jobs).drills = st.drills ∧ (st.commitJobs jobs).epoch = st.epoch := by
  unfold CutSet.commitJobs
  induction jobs generalizing st with
  | nil => simp
  | cons kj rest ih =>
    simp only [List.foldl_cons]
    obtain ⟨a1, a2, a3, a4, a5, a6, a7, a8⟩ := ih (if st.keyJobs.any (·.1 == kj.1) then st
      else { st with keyJobs := amSet st.keyJobs kj.1 kj.2 })
    refine ⟨?_, ?_, ?_, ?_, ?_, ?_, ?_, ?_⟩ <;> (try rw [a1]) <;> (try rw [a2]) <;> (try rw [a3]) <;> (try rw [a4]) <;>
      (try rw [a5]) <;> (try rw [a6]) <;> (try rw [a7]) <;> (try rw [a8]) <;> split <;> rfl

@[simp] theorem commitJobs_cuts (st : CutSet) j : (st.commitJobs j).cuts = st.cuts := (commitJobs_fields st j).1
@[simp] theorem commitJobs_cap (st : CutSet) j : (st.commitJobs j).cap = st.cap := (commitJobs_fields st j).2.1
@[simp] theorem commitJobs_wideHistory (st : CutSet) j : (st.commitJobs j).wideHistory = st.wideHistory :=
  (commitJobs_fields st j).2.2.1
@[simp] theorem commitJobs_capRing (st : CutSet) j : (st.commitJobs j).capRing = st.capRing :=
  (commitJobs_fields st j).2.2.2.1
@[simp] theorem commitJobs_unloggedSlot (st : CutSet) j : (st.commitJobs j).unloggedSlot = st.unloggedSlot :=
  (commitJobs_fields st j).2.2.2.2.1
@[simp] theorem commitJobs_held (st : CutSet) j : (st.commitJobs j).held = st.held :=
  (commitJobs_fields st j).2.2.2.2.2.1
@[simp] theorem commitJobs_drills (st : CutSet) j : (st.commitJobs j).drills = st.drills :=
  (commitJobs_fields st j).2.2.2.2.2.2.1
@[simp] theorem commitJobs_epoch (st : CutSet) j : (st.commitJobs j).epoch = st.epoch :=
  (commitJobs_fields st j).2.2.2.2.2.2.2

theorem recordApplied_fields (st : CutSet) (a : Applied) :
    (st.recordApplied a).cuts = st.cuts ∧ (st.recordApplied a).cap = st.cap ∧ (st.recordApplied a).wideHistory = st.wideHistory ∧
    (st.recordApplied a).held = st.held ∧ (st.recordApplied a).drills = st.drills ∧ (st.recordApplied a).epoch = st.epoch := by
  unfold CutSet.recordApplied; split
  · dsimp only; split <;> split <;> simp
  · simp

@[simp] theorem recordApplied_cuts (st : CutSet) a : (st.recordApplied a).cuts = st.cuts := (recordApplied_fields st a).1
@[simp] theorem recordApplied_cap (st : CutSet) a : (st.recordApplied a).cap = st.cap := (recordApplied_fields st a).2.1
@[simp] theorem recordApplied_wideHistory (st : CutSet) a : (st.recordApplied a).wideHistory = st.wideHistory :=
  (recordApplied_fields st a).2.2.1
@[simp] theorem recordApplied_held (st : CutSet) a : (st.recordApplied a).held = st.held := (recordApplied_fields st a).2.2.2.1
@[simp] theorem recordApplied_drills (st : CutSet) a : (st.recordApplied a).drills = st.drills :=
  (recordApplied_fields st a).2.2.2.2.1
@[simp] theorem recordApplied_epoch (st : CutSet) a : (st.recordApplied a).epoch = st.epoch := (recordApplied_fields st a).2.2.2.2.2

/-- The jobs of keys change only `keyJobs`; the time floor only `timeFloor`. -/
theorem commitJobs_eq (st : CutSet) (jobs : List (String × String)) : ∃ kj, st.commitJobs jobs = { st with keyJobs := kj } := by
  unfold CutSet.commitJobs
  induction jobs generalizing st with
  | nil => exact ⟨st.keyJobs, rfl⟩
  | cons kj rest ih =>
    simp only [List.foldl_cons]
    obtain ⟨k, hk⟩ := ih (if st.keyJobs.any (·.1 == kj.1) then st else { st with keyJobs := amSet st.keyJobs kj.1 kj.2 })
    rw [hk]; split <;> exact ⟨k, rfl⟩

@[simp] theorem commitJobs_scratchEpoch (st : CutSet) j : (st.commitJobs j).scratchEpoch = st.scratchEpoch := by
  obtain ⟨_, h⟩ := commitJobs_eq st j; rw [h]
@[simp] theorem raiseFloor_scratchEpoch (st : CutSet) a : (st.raiseFloor a).scratchEpoch = st.scratchEpoch := by
  unfold CutSet.raiseFloor; split <;> rfl
@[simp] theorem dropEnded_scratchEpoch (st : CutSet) n : (st.dropEndedRevocations n).scratchEpoch = st.scratchEpoch := by
  unfold CutSet.dropEndedRevocations; dsimp only; (repeat' split) <;> rfl

theorem judgeAlone_ok {α} (m : JM α) :
    ⦃⌜True⌝⦄ judgeAlone m ⦃post⟨fun a _ => ⌜∃ h, m.run0 = (.ok a, h)⌝, fun _ _ => ⌜True⌝⟩⦄ := by
  unfold judgeAlone
  split
  · rename_i a h heq
    mvcgen
    all_goals simp_all [noteHead]
  · mvcgen
    all_goals simp_all [noteHead]

/-- Accepting a lease changes only the policy members, the scratch epoch and the saved lapse. -/
theorem acceptLease_eq (st : CutSet) (j : CutSet.LeaseOk) :
    ∃ ps pp pps se, st.acceptLease j =
      { st with policySeen := ps, policyProven := pp, policyProofSeen := pps, scratchEpoch := se, lapseMs := none } := by
  unfold CutSet.acceptLease
  split <;> split <;> exact ⟨_, _, _, _, rfl⟩
@[simp] theorem acceptLease_cuts (st : CutSet) j : (st.acceptLease j).cuts = st.cuts := by
  obtain ⟨_, _, _, _, h⟩ := acceptLease_eq st j; rw [h]
@[simp] theorem acceptLease_wideHistory (st : CutSet) j : (st.acceptLease j).wideHistory = st.wideHistory := by
  obtain ⟨_, _, _, _, h⟩ := acceptLease_eq st j; rw [h]
@[simp] theorem acceptLease_cap (st : CutSet) j : (st.acceptLease j).cap = st.cap := by
  obtain ⟨_, _, _, _, h⟩ := acceptLease_eq st j; rw [h]
@[simp] theorem acceptLease_capRing (st : CutSet) j : (st.acceptLease j).capRing = st.capRing := by
  obtain ⟨_, _, _, _, h⟩ := acceptLease_eq st j; rw [h]
@[simp] theorem acceptLease_unloggedSlot (st : CutSet) j : (st.acceptLease j).unloggedSlot = st.unloggedSlot := by
  obtain ⟨_, _, _, _, h⟩ := acceptLease_eq st j; rw [h]
@[simp] theorem acceptLease_held (st : CutSet) j : (st.acceptLease j).held = st.held := by
  obtain ⟨_, _, _, _, h⟩ := acceptLease_eq st j; rw [h]
@[simp] theorem acceptLease_epoch (st : CutSet) j : (st.acceptLease j).epoch = st.epoch := by
  obtain ⟨_, _, _, _, h⟩ := acceptLease_eq st j; rw [h]
@[simp] theorem acceptLease_used (st : CutSet) j : (st.acceptLease j).used = st.used := by
  obtain ⟨_, _, _, _, h⟩ := acceptLease_eq st j; rw [h]
@[simp] theorem acceptLease_usedRestores (st : CutSet) j : (st.acceptLease j).usedRestores = st.usedRestores := by
  obtain ⟨_, _, _, _, h⟩ := acceptLease_eq st j; rw [h]
@[simp] theorem acceptLease_seen (st : CutSet) j : (st.acceptLease j).seen = st.seen := by
  obtain ⟨_, _, _, _, h⟩ := acceptLease_eq st j; rw [h]
@[simp] theorem acceptLease_revoked (st : CutSet) j : (st.acceptLease j).revoked = st.revoked := by
  obtain ⟨_, _, _, _, h⟩ := acceptLease_eq st j; rw [h]
@[simp] theorem acceptLease_timeFloor (st : CutSet) j : (st.acceptLease j).timeFloor = st.timeFloor := by
  obtain ⟨_, _, _, _, h⟩ := acceptLease_eq st j; rw [h]
@[simp] theorem acceptLease_keyJobs (st : CutSet) j : (st.acceptLease j).keyJobs = st.keyJobs := by
  obtain ⟨_, _, _, _, h⟩ := acceptLease_eq st j; rw [h]
@[simp] theorem acceptLease_drills (st : CutSet) j : (st.acceptLease j).drills = st.drills := by
  obtain ⟨_, _, _, _, h⟩ := acceptLease_eq st j; rw [h]
@[simp] theorem acceptLease_lapsed (st : CutSet) j : (st.acceptLease j).lapsed = st.lapsed := by
  obtain ⟨_, _, _, _, h⟩ := acceptLease_eq st j; rw [h]
@[simp] theorem acceptLease_newestAt (st : CutSet) j : (st.acceptLease j).newestAt = st.newestAt := by
  obtain ⟨_, _, _, _, h⟩ := acceptLease_eq st j; rw [h]
@[simp] theorem acceptLease_extraShown (st : CutSet) j : (st.acceptLease j).extraShown = st.extraShown := by
  obtain ⟨_, _, _, _, h⟩ := acceptLease_eq st j; rw [h]

/-- `judgeAlone` keeps what a triple says of the judgement it runs. -/
theorem judgeAlone_triple {α} {m : JM α} {P : α → Prop}
    (h : ⦃⌜True⌝⦄ m ⦃post⟨fun a _ => ⌜P a⌝, fun _ _ => ⌜True⌝⟩⦄) :
    ⦃⌜True⌝⦄ judgeAlone m ⦃post⟨fun a _ => ⌜P a ∧ ∃ h, m.run0 = (.ok a, h)⌝, fun _ _ => ⌜True⌝⟩⦄ := by
  unfold judgeAlone
  split
  · rename_i a hd heq
    have hp := JM.ok_of_triple h heq
    mvcgen
    all_goals simp_all [noteHead]
  · mvcgen
    all_goals simp_all [noteHead]

/-- `judgeAlone` of a judgement that counts one head and succeeds. -/
theorem judgeAlone_of {α} {m : JM α} {t : Nat} {a : α} (h : m = (do noteHead t; pure a)) :
    judgeAlone m = (do noteHead t; pure a) := by
  subst h
  have hr : (do noteHead t; pure a : JM α).run0 = (.ok a, t) := by
    first
      | rfl
      | (simp only [JM.run0, noteHead]; simp [modify, modifyGet, MonadStateOf.modifyGet, StateT.modifyGet, bind,
          ExceptT.bind, ExceptT.mk, ExceptT.run, ExceptT.bindCont, StateT.bind, pure, ExceptT.pure, StateT.pure,
          StateT.run, monadLift, MonadLift.monadLift, ExceptT.lift])
  unfold judgeAlone
  rw [hr]

/-- With the standard's store (`cap = none`) the `memory-full` cut never comes. -/
@[simp] theorem memoryFull_none (st : CutSet) (h : st.cap = none) sys : st.memoryFull sys = st := by
  simp [CutSet.memoryFull, h]

@[simp] theorem idFull_none (st : CutSet) (h : st.cap = none) l i : st.idFull l i = false := by
  simp [CutSet.idFull, h]

@[simp] theorem cutRoom_none (st : CutSet) (h : st.cap = none) : st.cutRoom = true := by
  simp [CutSet.cutRoom, h]

end HeartProofs.Props
