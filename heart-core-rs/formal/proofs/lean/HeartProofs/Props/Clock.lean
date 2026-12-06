-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Props.Invariant
/-!
# The monotonic clock, the Lift, the system's own cut and a restart

How `elapse` (the monotonic clock), `CutSet.lift`, `own_cut` and a restart
change the cut set, and that each keeps `InvCS`.
-/
set_option linter.unusedSimpArgs false
set_option linter.deprecated.syntax false

namespace HeartProofs.Props
open HeartProofs.Switch
open Std.Do

-- ---------------------------------------------------------------- the clock

/-- The lapse clock (rule 24) changes only the scratch epoch and the saved lapse. -/
theorem lapseClock_eq (st : CutSet) (a : Option Int) (b l : Nat) :
    ∃ se lm, st.lapseClock a b l = { st with scratchEpoch := se, lapseMs := lm } := by
  unfold CutSet.lapseClock
  split
  · exact ⟨_, _, rfl⟩
  · dsimp only; split <;> exact ⟨_, _, rfl⟩

@[simp] theorem lapseClock_cuts (st : CutSet) a b l : (st.lapseClock a b l).cuts = st.cuts := by
  obtain ⟨_, _, h⟩ := lapseClock_eq st a b l; rw [h]
@[simp] theorem lapseClock_held (st : CutSet) a b l : (st.lapseClock a b l).held = st.held := by
  obtain ⟨_, _, h⟩ := lapseClock_eq st a b l; rw [h]
@[simp] theorem lapseClock_wideHistory (st : CutSet) a b l : (st.lapseClock a b l).wideHistory = st.wideHistory := by
  obtain ⟨_, _, h⟩ := lapseClock_eq st a b l; rw [h]
@[simp] theorem lapseClock_cap (st : CutSet) a b l : (st.lapseClock a b l).cap = st.cap := by
  obtain ⟨_, _, h⟩ := lapseClock_eq st a b l; rw [h]
@[simp] theorem lapseClock_capRing (st : CutSet) a b l : (st.lapseClock a b l).capRing = st.capRing := by
  obtain ⟨_, _, h⟩ := lapseClock_eq st a b l; rw [h]
@[simp] theorem lapseClock_unloggedSlot (st : CutSet) a b l : (st.lapseClock a b l).unloggedSlot = st.unloggedSlot := by
  obtain ⟨_, _, h⟩ := lapseClock_eq st a b l; rw [h]
@[simp] theorem lapseClock_epoch (st : CutSet) a b l : (st.lapseClock a b l).epoch = st.epoch := by
  obtain ⟨_, _, h⟩ := lapseClock_eq st a b l; rw [h]
@[simp] theorem lapseClock_used (st : CutSet) a b l : (st.lapseClock a b l).used = st.used := by
  obtain ⟨_, _, h⟩ := lapseClock_eq st a b l; rw [h]
@[simp] theorem lapseClock_usedRestores (st : CutSet) a b l : (st.lapseClock a b l).usedRestores = st.usedRestores := by
  obtain ⟨_, _, h⟩ := lapseClock_eq st a b l; rw [h]
@[simp] theorem lapseClock_drills (st : CutSet) a b l : (st.lapseClock a b l).drills = st.drills := by
  obtain ⟨_, _, h⟩ := lapseClock_eq st a b l; rw [h]
@[simp] theorem lapseClock_revoked (st : CutSet) a b l : (st.lapseClock a b l).revoked = st.revoked := by
  obtain ⟨_, _, h⟩ := lapseClock_eq st a b l; rw [h]
@[simp] theorem lapseClock_timeFloor (st : CutSet) a b l : (st.lapseClock a b l).timeFloor = st.timeFloor := by
  obtain ⟨_, _, h⟩ := lapseClock_eq st a b l; rw [h]
@[simp] theorem lapseClock_revokedUntil (st : CutSet) a b l : (st.lapseClock a b l).revokedUntil = st.revokedUntil := by
  obtain ⟨_, _, h⟩ := lapseClock_eq st a b l; rw [h]
@[simp] theorem lapseClock_trusted (st : CutSet) a b l n : (st.lapseClock a b l).trusted n = st.trusted n := by
  obtain ⟨_, _, h⟩ := lapseClock_eq st a b l; rw [h]; rfl

theorem elapse_fold (ms : Nat) (l : List CutEntry) (k0 : List CutEntry) (i0 : List String) (l0 : List String) :
    (l.foldl (fun (acc : List CutEntry × List String × List String) c =>
      match CutSet.ageCut ms c with
      | some c' => (acc.1 ++ [c'], acc.2.1, acc.2.2)
      | none => (acc.1, acc.2.1 ++ [c.id], if c.wide && !c.limitProvisional then rememberBounded acc.2.2 c.id else acc.2.2))
      (k0, i0, l0)).1 = k0 ++ l.filterMap (CutSet.ageCut ms) := by
  induction l generalizing k0 i0 l0 with
  | nil => simp
  | cons c l ih =>
    simp only [List.foldl_cons, List.filterMap_cons]
    cases h : CutSet.ageCut ms c with
    | some c' => simp only [h]; rw [ih]; simp
    | none => simp only [h]; rw [ih]

/-- On the monotonic clock every cut ages; a provisional one lapses when its time is up. -/
theorem elapse0_cuts (st : CutSet) (ms : Nat) (h : ms ≠ 0) :
    (st.elapse0 ms).1.cuts = st.cuts.filterMap (CutSet.ageCut ms) := by
  unfold CutSet.elapse0
  simp only [beq_iff_eq, h, ↓reduceIte]
  have := elapse_fold ms st.cuts [] [] st.lapsed
  simp only [List.nil_append] at this
  exact this

theorem elapse0_wide (st : CutSet) (ms : Nat) (h : ms ≠ 0) :
    (st.elapse0 ms).1.wideHistory =
      (st.wideHistory.map fun w => { w with ageMs := w.ageMs + ms }).filter (·.ageMs < DAYS_30_MS) := by
  unfold CutSet.elapse0; simp [h]

@[simp] theorem elapse0_cap (st : CutSet) (ms : Nat) : (st.elapse0 ms).1.cap = st.cap := by
  unfold CutSet.elapse0; split <;> rfl

theorem elapse0_zero (st : CutSet) : (st.elapse0 0).1 = st := by unfold CutSet.elapse0; simp

-- The held Lifts (rule 13.1) only take cuts away.

theorem actHeld_sublist (cuts : List CutEntry) (held : List HeldLift) (ms : Nat) :
    (CutSet.actHeld cuts held ms).1.Sublist cuts := by
  unfold CutSet.actHeld
  suffices ∀ (hs : List HeldLift) (c0 : List CutEntry) (h0 : List HeldLift), c0.Sublist cuts →
      (hs.foldl (fun (acc : List CutEntry × List HeldLift) (h : HeldLift) =>
        let h := { h with ageMs := h.ageMs + ms }
        match acc.1.find? (fun c => c.id == h.cut && c.key == h.key) with
        | none => (acc.1, acc.2)
        | some c =>
          if h.ageMs ≥ h.wait then
            (if c.epoch == h.epoch then acc.1.filter (fun x => !(x.id == h.cut && x.key == h.key)) else acc.1, acc.2)
          else (acc.1, acc.2 ++ [h])) (c0, h0)).1.Sublist cuts from this held cuts [] (List.Sublist.refl _)
  intro hs
  induction hs with
  | nil => intro c0 h0 hc; exact hc
  | cons h rest ih =>
    intro c0 h0 hc
    simp only [List.foldl_cons]
    apply ih
    split
    · exact hc
    · split
      · split
        · exact (List.filter_sublist).trans hc
        · exact hc
      · exact hc

theorem capsClock_wide (st : CutSet) (ms : Nat) : (st.capsClock ms).wideHistory = st.wideHistory := rfl
theorem capsClock_cap (st : CutSet) (ms : Nat) : (st.capsClock ms).cap = st.cap := rfl
theorem capsClock_cuts (st : CutSet) (ms : Nat) : (st.capsClock ms).cuts = (CutSet.actHeld st.cuts st.held ms).1 := rfl

theorem elapse_eq (st : CutSet) (ms : Nat) :
    (st.elapse ms).1 = if ms = 0 then (st.elapse0 ms).1 else (st.elapse0 ms).1.capsClock ms := by
  simp [CutSet.elapse]

/-- On the monotonic clock a cut leaves only by its lapse or a held Lift. -/
theorem elapse_cuts_sub (st : CutSet) (ms : Nat) (h : ms ≠ 0) :
    (st.elapse ms).1.cuts.Sublist (st.cuts.filterMap (CutSet.ageCut ms)) := by
  rw [elapse_eq, if_neg h, capsClock_cuts, ← elapse0_cuts st ms h]
  exact actHeld_sublist _ _ _

theorem elapse_wide (st : CutSet) (ms : Nat) (h : ms ≠ 0) :
    (st.elapse ms).1.wideHistory =
      (st.wideHistory.map fun w => { w with ageMs := w.ageMs + ms }).filter (·.ageMs < DAYS_30_MS) := by
  rw [elapse_eq, if_neg h, capsClock_wide, elapse0_wide st ms h]

@[simp] theorem elapse_cap (st : CutSet) (ms : Nat) : (st.elapse ms).1.cap = st.cap := by
  rw [elapse_eq]; split <;> simp [capsClock_cap]

theorem elapse_zero (st : CutSet) : (st.elapse 0).1 = st := by rw [elapse_eq]; simp [elapse0_zero]

/-- `ageCut` keeps everything but the age and the time left. -/
theorem ageCut_some {ms : Nat} {c c' : CutEntry} (h : CutSet.ageCut ms c = some c') :
    c'.id = c.id ∧ c'.role = c.role ∧ c'.key = c.key ∧ c'.scope = c.scope ∧ c'.kind = c.kind ∧
    c'.model = c.model ∧ c'.use_ = c.use_ ∧ c'.category = c.category ∧ c'.broad = c.broad ∧ c'.wide = c.wide ∧
    c'.trip = c.trip ∧ c'.limitProvisional = c.limitProvisional ∧ c'.logIndex = c.logIndex ∧
    c'.epoch = c.epoch ∧ c'.confirmers = c.confirmers ∧ c'.why = c.why ∧ c'.liftKey = c.liftKey ∧
    c'.provisionalLeftMs.isSome = c.provisionalLeftMs.isSome ∧
    (∀ t, c.provisionalLeftMs = some t → c'.provisionalLeftMs = some (t - ms) ∧ t - ms ≠ 0) ∧
    (c.provisionalLeftMs = none → c'.provisionalLeftMs = none) ∧ c'.ageMs = c.ageMs + ms := by
  cases hp : c.provisionalLeftMs with
  | none => simp [CutSet.ageCut, hp] at h; subst h; simp [hp]
  | some t =>
    simp only [CutSet.ageCut, hp] at h
    split at h
    · cases h
    · rename_i hne; cases h; simp_all

/-- A cut lapses on the clock only when it is provisional and its time is up. -/
theorem ageCut_none {ms : Nat} {c : CutEntry} (h : CutSet.ageCut ms c = none) :
    ∃ t, c.provisionalLeftMs = some t ∧ t ≤ ms := by
  cases hp : c.provisionalLeftMs with
  | none => simp [CutSet.ageCut, hp] at h
  | some t =>
    simp only [CutSet.ageCut, hp] at h
    split at h
    · rename_i h0; exact ⟨t, rfl, by simp at h0; omega⟩
    · cases h

theorem len_filter_filterMap_le {α} (l : List α) (f : α → Option α) (p : α → Bool)
    (h : ∀ a b, f a = some b → p b = true → p a = true) :
    ((l.filterMap f).filter p).length ≤ (l.filter p).length := by
  induction l with
  | nil => simp
  | cons a l ih =>
    rw [List.filterMap_cons]
    cases hf : f a with
    | none =>
      try simp only
      rw [List.filter_cons]; split <;> (try simp only [List.length_cons]) <;> omega
    | some b =>
      try simp only
      rw [List.filter_cons, List.filter_cons]
      by_cases hb : p b = true
      · have := h a b hf hb; simp only [hb, this, ↓reduceIte, List.length_cons]; omega
      · have hb' : p b = false := by simpa using hb
        simp only [hb', Bool.false_eq_true, ↓reduceIte]; split <;> (try simp only [List.length_cons]) <;> omega

theorem ids_filterMap (l : List CutEntry) (f : CutEntry → Option CutEntry)
    (hf : ∀ a b, f a = some b → b.id = a.id) : ((l.filterMap f).map (·.id)).Sublist (l.map (·.id)) := by
  induction l with
  | nil => simp
  | cons a l ih =>
    simp only [List.filterMap_cons, List.map_cons]
    cases h : f a with
    | none => exact List.Sublist.cons _ ih
    | some b => simp only [List.map_cons, hf a b h]; exact List.Sublist.cons_cons _ ih

theorem inv_elapse0 {r : Bool} {sy : String} {st : CutSet} (h : InvCS r sy st) (ms : Nat) : InvCS r sy (st.elapse0 ms).1 := by
  by_cases h0 : ms = 0
  · subst h0; rw [elapse0_zero]; exact h
  obtain ⟨hc0, hu0, hok0, hone0, hthree0, hunl0, hrecs0, hyoung0⟩ := h
  have hfl : ∀ a b, CutSet.ageCut ms a = some b → b.id = a.id := fun a b hab => (ageCut_some hab).1
  refine ⟨by simp [hc0], ?_, ?_, ?_, ?_, ?_, ?_, ?_⟩
  · rw [elapse0_cuts st ms h0]; exact List.Nodup.sublist (ids_filterMap _ _ hfl) hu0
  · rw [elapse0_cuts st ms h0]; intro c hc
    simp only [List.mem_filterMap] at hc
    obtain ⟨a, ha, hac⟩ := hc
    have hk := hok0 a ha
    obtain ⟨e1, e2, e3, e4, e5, e6, e7, e8, e9, e10, e11, e12, e13, e14, e15, e16, e17, e18, e19, e20, _⟩ :=
      ageCut_some hac
    refine ⟨e5 ▸ hk.kind, e2 ▸ hk.role, e11 ▸ e2 ▸ hk.trip, ?_, e17 ▸ hk.liftKey, e8 ▸ hk.category, ?_, ?_, ?_, ?_,
      ?_, ?_, e13 ▸ hk.logIndex, ?_, ?_, e1 ▸ hk.uuid, ?_, ?_, ?_, ?_⟩
    · intro hs; rw [e2] at hs; rw [e3, e5, e8, e16]; exact hk.system hs
    · intro hb; rw [e9, e10, e2] at hb; rw [e8]; exact hk.gentle hb
    · intro hw; rw [e10] at hw; rw [e2]; exact hk.wide hw
    · intro hw hl; rw [e10] at hw; rw [e13] at hl; rw [e18]; exact hk.unlogged hw hl
    · intro hr h1 h2; rw [e2] at h1 h2; rw [e18]; exact hk.rootless hr h1 h2
    · intro hr hp; rw [e18] at hp; rw [e10, e2]; exact hk.provWide hr hp
    · cases hp : a.provisionalLeftMs with
      | none => rw [e20 hp]; rfl
      | some t =>
        obtain ⟨h1, _⟩ := e19 t hp
        have := hk.left; rw [hp] at this; simp at this
        rw [h1]; simp; omega
    · intro hl; rw [e12] at hl; rw [e18]; exact hk.limitProv hl
    · intro hs; rw [e2] at hs; rw [e9, e4]; exact hk.broadScope hs
    · intro hs; rw [e2] at hs; rw [e4]; exact hk.scope hs
    · intro hs; rw [e2] at hs; rw [e4]; exact hk.sysScope hs
    · intro hr hs; rw [e2] at hs; rw [e9]; exact hk.ccNarrow hr hs
    · intro hs; rw [e2] at hs; rw [e18]; exact hk.ccLapse hs
  · intro k; rw [elapse0_cuts st ms h0]
    have := hone0 k
    have hle := len_filter_filterMap_le st.cuts (CutSet.ageCut ms) (lastingUnconfirmed k) (by
      intro a b hab hb
      obtain ⟨_, _, e3, _, _, _, _, _, _, e10, _, _, _, _, e15, _, _, e18, _⟩ := ageCut_some hab
      simp only [lastingUnconfirmed, Option.isNone_iff_eq_none] at hb ⊢
      rw [e3, e10, e15] at hb
      have : b.provisionalLeftMs = none ↔ a.provisionalLeftMs = none := by
        constructor <;> intro hn
        · cases ha : a.provisionalLeftMs
          · rfl
          · rw [hn, ha] at e18; simp at e18
        · cases hb' : b.provisionalLeftMs
          · rfl
          · rw [hn, hb'] at e18; simp at e18
      simp_all)
    omega
  · intro k; rw [elapse0_wide st ms h0]
    have := hthree0 k
    have h1 := length_filter_sublist
      (List.filter_sublist (p := fun w => decide (w.ageMs < DAYS_30_MS))
        (l := st.wideHistory.map fun w => { w with ageMs := w.ageMs + ms })) (lastingRecord k)
    have h2 : ((st.wideHistory.map fun w => { w with ageMs := w.ageMs + ms }).filter (lastingRecord k)).length =
        (st.wideHistory.filter (lastingRecord k)).length := by
      rw [List.filter_map]; simp only [List.length_map]; rfl
    omega
  · intro k; rw [elapse0_wide st ms h0]
    have := hunl0 k
    have h1 := length_filter_sublist
      (List.filter_sublist (p := fun w => decide (w.ageMs < DAYS_30_MS))
        (l := st.wideHistory.map fun w => { w with ageMs := w.ageMs + ms })) (unloggedRecord k)
    have h2 : ((st.wideHistory.map fun w => { w with ageMs := w.ageMs + ms }).filter (unloggedRecord k)).length =
        (st.wideHistory.filter (unloggedRecord k)).length := by
      rw [List.filter_map]; simp only [List.length_map]; rfl
    omega
  · rw [elapse0_wide st ms h0]
    apply List.Nodup.sublist ((List.filter_sublist).map _)
    rw [List.map_map]; exact hrecs0
  · rw [elapse0_wide st ms h0]; intro w hw; simp only [List.mem_filter, decide_eq_true_eq] at hw; exact hw.2

-- ---------------------------------------------------------------- a sublist of the cuts

theorem inv_sublist {r : Bool} {sy : String} {st st' : CutSet} (h : InvCS r sy st) (hs : st'.cuts.Sublist st.cuts)
    (hwh : st'.wideHistory = st.wideHistory) (hcap : st'.cap = st.cap) : InvCS r sy st' := by
  obtain ⟨hc0, hu0, hok0, hone0, hthree0, hunl0, hrecs0, hyoung0⟩ := h
  exact ⟨hcap ▸ hc0, hu0.sublist hs, fun e he => hok0 e (hs.subset he),
    fun k => Nat.le_trans (length_filter_sublist hs _) (hone0 k), hwh ▸ hthree0, hwh ▸ hunl0, hwh ▸ hrecs0,
    hwh ▸ hyoung0⟩

theorem inv_sublist2 {r : Bool} {sy : String} {st st' : CutSet} (h : InvCS r sy st) (hs : st'.cuts.Sublist st.cuts)
    (hw : st'.wideHistory.Sublist st.wideHistory) (hcap : st'.cap = st.cap) : InvCS r sy st' := by
  obtain ⟨hc0, hu0, hok0, hone0, hthree0, hunl0, hrecs0, hyoung0⟩ := h
  exact ⟨hcap ▸ hc0, hu0.sublist hs, fun e he => hok0 e (hs.subset he),
    fun k => Nat.le_trans (length_filter_sublist hs _) (hone0 k),
    fun k => Nat.le_trans (length_filter_sublist hw _) (hthree0 k),
    fun k => Nat.le_trans (length_filter_sublist hw _) (hunl0 k),
    List.Nodup.sublist (hw.map _) hrecs0, fun x hx => hyoung0 x (hw.subset hx)⟩

theorem inv_elapse {r : Bool} {sy : String} {st : CutSet} (h : InvCS r sy st) (ms : Nat) : InvCS r sy (st.elapse ms).1 := by
  rw [elapse_eq]
  split
  · exact inv_elapse0 h ms
  · have h0 := inv_elapse0 h ms
    exact inv_sublist h0 (by rw [capsClock_cuts]; exact actHeld_sublist _ _ _) (capsClock_wide _ _) (capsClock_cap _ _)

/-- `CutSet.lift` with the standard's store: the named cut leaves, nothing else changes in the cut set. -/
theorem lift_none {st : CutSet} (hc : st.cap = none) (cutId : String) (w : JVal) (sys : String) :
    ∃ st', st.lift cutId w sys = .ok st' ∧ st'.cuts = st.cuts.filter (·.id != cutId) ∧
      st'.wideHistory.Sublist st.wideHistory ∧ st'.cap = st.cap := by
  have p1 : (st.liftPrep cutId w).cuts = st.cuts ∧ (st.liftPrep cutId w).cap = st.cap ∧
      (st.liftPrep cutId w).wideHistory.Sublist st.wideHistory := by
    unfold CutSet.liftPrep; split <;> simp
  obtain ⟨p1, p2, p3⟩ := p1
  have hc' : (st.liftPrep cutId w).cap = none := p2 ▸ hc
  unfold CutSet.lift
  simp only [idFull_none _ hc', Option.any_false, Bool.or_false, Bool.false_eq_true, ↓reduceIte]
  (repeat' split) <;> simp [p1, p2, p3]

/-- Holding a Lift (rules 13.1 and 13.2) changes no cut and not the slot; a
drill's salt Lift takes its cut's records off the limit history and, unless
30 days that hold its date hold 2 drills off it, off the device ring (rule 9.7). -/
theorem hold_ok {st : CutSet} {i : String} {w : JVal} {sys : String} {wt n : Nat} {st' : CutSet}
    (h : st.hold i w sys wt = .ok (n, st')) :
    st'.cuts = st.cuts ∧ st'.wideHistory.Sublist st.wideHistory ∧ st'.cap = st.cap ∧ st'.capRing.Sublist st.capRing ∧
      st'.unloggedSlot = st.unloggedSlot ∧ st'.epoch = st.epoch := by
  unfold CutSet.hold at h
  split at h
  · cases h; simp
  · dsimp only at h
    split at h
    · split at h
      · cases h; simp
      · cases h
    · cases h; split <;> simp [List.filter_sublist] <;> split <;> simp [List.filter_sublist]

theorem hold_err {st : CutSet} {i : String} {w : JVal} {sys : String} {wt : Nat} {r : Refusal} {st' : CutSet}
    (h : st.hold i w sys wt = .error (r, st')) : st' = st.memoryFull sys := by
  unfold CutSet.hold at h
  split at h
  · cases h
  · dsimp only at h
    split at h
    · split at h
      · cases h
      · cases h; rfl
    · cases h

-- ---------------------------------------------------------------- revocations

theorem JM.ok_of_triple_fst {α} {m : JM α} {P : α → Prop}
    (h : ⦃⌜True⌝⦄ m ⦃post⟨fun a _ => ⌜P a⌝, fun _ _ => ⌜True⌝⟩⦄) {a : α}
    (hr : m.run0.1 = .ok a) : P a := by
  have := JM.of_triple h 0
  simp only [JM.run0] at hr
  revert this; generalize (ExceptT.run m).run 0 = q at hr; rcases q with ⟨_ | _, _⟩ <;> simp_all

/-- `revocations` (a renewal reply's revocations) changes no cut and no limit record. -/
theorem revocations_same (cr : Crypto) (st : CutSet) (pins : Pins) (proofs : JVal) :
    (st.revocations cr pins proofs).1.cuts = st.cuts ∧ (st.revocations cr pins proofs).1.wideHistory = st.wideHistory ∧
      (st.revocations cr pins proofs).1.cap = st.cap := by
  unfold CutSet.revocations
  split
  · simp
  · dsimp only
    split
    · rename_i st' added heq0
      obtain ⟨h1, h2, h3⟩ := JM.ok_of_triple_fst (P := fun (p : CutSet × List String) =>
        p.1.cuts = st.cuts ∧ p.1.wideHistory = st.wideHistory ∧ p.1.cap = st.cap) (by
          mvcgen [JM.ok?]
          invariants
          · ⇓⟨_, acc⟩ => ⌜acc.1.cuts = st.cuts ∧ acc.1.wideHistory = st.wideHistory ∧ acc.1.cap = st.cap⌝
          all_goals (try split) <;> simp_all) heq0
      simp only at h1 h2 h3
      simp [h1, h2, h3]
    · simp

-- ---------------------------------------------------------------- a restart

theorem sortDedup_isEmpty (l : List String) : (sortDedup l).isEmpty = l.isEmpty := by
  unfold sortDedup
  cases h : l.mergeSort strLe with
  | nil =>
    have := List.mergeSort_perm l strLe
    rw [h] at this
    simp [List.Perm.nil_eq this |>.symm] at *
  | cons a t =>
    have := List.mergeSort_perm l strLe
    rw [h] at this
    have hl : l ≠ [] := by intro hn; subst hn; simp at this
    simp [List.eraseDups_cons, hl]

theorem cutOk_cutBack {r : Bool} {sy : String} {e : CutEntry} (h : CutOk r sy e) : CutOk r sy (cutBack e) := by
  have hrole : e.role ≠ "tripwire" := by
    intro hx; have := h.role; rw [hx] at this; simp [ROLES] at this
  have hprov : e.provisionalLeftMs.all (· < 2 ^ 64) = true := by
    have hl := h.left
    cases hp : e.provisionalLeftMs with
    | none => rfl
    | some v => rw [hp] at hl; simp only [Option.all_some, PROVISIONAL_MS] at hl; have hl2 := of_decide_eq_true hl; simp; omega
  have hlog : e.logIndex.all (· < 2 ^ 64) = true := by
    have hl := h.logIndex
    cases hp : e.logIndex with
    | none => rfl
    | some v => rw [hp] at hl; simp at hl ⊢; omega
  have r1 := cutBack_role e h.trip hrole
  have r2 := cutBack_trip e hrole
  have r3 := cutBack_key e (fun hs => (h.system hs).1)
  have r4 := cutBack_provisional e hprov
  have r5 := cutBack_logIndex e hlog
  exact ⟨by simpa using h.kind, by rw [r1]; exact h.role, by rw [r1, r2]; exact h.trip,
    by rw [r1, r3]; intro hs; have hsy := h.system hs; rw [cutBack_why e hs (by cases ht : e.trip <;> simp_all [h.trip])]; simpa using hsy, by simp, by simpa using h.category,
    by rw [r1]; simpa using h.gentle, by rw [r1]; simpa using h.wide, by rw [r4, r5]; simpa using h.unlogged,
    by rw [r1, r4]; exact h.rootless, by rw [r4, r1]; simpa using h.provWide, by rw [r4]; exact h.left,
    by rw [r5]; exact h.logIndex, by rw [r4]; simpa using h.limitProv, by rw [r1]; simpa using h.broadScope,
    by simpa using h.uuid, by rw [r1]; simpa using h.scope, by rw [r1]; simpa using h.sysScope,
    by rw [r1]; simpa using h.ccNarrow, by rw [r1, r4]; exact h.ccLapse⟩

theorem lu_cutBack {r : Bool} {sy : String} {e : CutEntry} (h : CutOk r sy e) (k : String) :
    lastingUnconfirmed k (cutBack e) = lastingUnconfirmed k e := by
  have hrole : e.role ≠ "tripwire" := by
    intro hx; have := h.role; rw [hx] at this; simp [ROLES] at this
  have hprov : e.provisionalLeftMs.all (· < 2 ^ 64) = true := by
    have hl := h.left
    cases hp : e.provisionalLeftMs with
    | none => rfl
    | some v => rw [hp] at hl; simp only [Option.all_some, PROVISIONAL_MS] at hl; have hl2 := of_decide_eq_true hl; simp; omega
  simp only [lastingUnconfirmed, cutBack_key e (fun hs => (h.system hs).1), cutBack_wide,
    cutBack_provisional e hprov, cutBack_confirmers, sortDedup_isEmpty]

theorem whBack_eq (h : WideItem) (hl : h.ageMs < 2 ^ 64) : whBack h = h := by
  cases h
  simp [whBack, whJson, whOfJson, get_mkObj, JVal.text, JVal.asStr?, JVal.isTrue, JVal.asBool?, asU64_ofNat _ hl]

theorem inv_restart {r : Bool} {sy : String} {c : Core} (h : InvCS r sy c.cuts) : InvCS r sy (restart c).cuts := by
  obtain ⟨hc0, hu0, hok0, hone0, hthree0, hunl0, hrecs0, hyoung0⟩ := h
  have hp := List.mergeSort_perm c.cuts.cuts (fun a b => strLe a.id b.id)
  have hpw := List.mergeSort_perm c.cuts.wideHistory whLe
  have hokS : ∀ e ∈ c.cuts.cuts.mergeSort (fun a b => strLe a.id b.id), CutOk r sy e :=
    fun e he => hok0 e (hp.subset he)
  have hW : (restart c).cuts.wideHistory = c.cuts.wideHistory.mergeSort whLe := by
    rw [restart_wide]
    conv => rhs; rw [← List.map_id (c.cuts.wideHistory.mergeSort whLe)]
    apply List.map_congr_left
    intro w hw
    have := hyoung0 w (hpw.subset hw)
    exact whBack_eq w (by simp [DAYS_30_MS] at this; omega)
  have hC := restart_cuts c
  refine ⟨by simp [hc0], ?_, ?_, ?_, ?_, ?_, ?_, ?_⟩
  · rw [hC]; unfold IdsUnique; rw [List.map_map]
    have : List.map ((·.id) ∘ cutBack) (c.cuts.cuts.mergeSort (fun a b => strLe a.id b.id)) =
        (c.cuts.cuts.mergeSort (fun a b => strLe a.id b.id)).map (·.id) :=
      List.map_congr_left (fun e _ => by simp)
    rw [this]; exact (hp.map _).nodup_iff.2 hu0
  · rw [hC]; intro e he; simp only [List.mem_map] at he; obtain ⟨e0, he0, rfl⟩ := he
    exact cutOk_cutBack (hokS e0 he0)
  · intro k; rw [hC, List.filter_map, List.length_map]
    have : (List.filter (lastingUnconfirmed k ∘ cutBack) (c.cuts.cuts.mergeSort (fun a b => strLe a.id b.id))).length =
        (List.filter (lastingUnconfirmed k) (c.cuts.cuts.mergeSort (fun a b => strLe a.id b.id))).length :=
      len_filter_congr _ _ _ (fun e he => by simp [lu_cutBack (hokS e he)])
    rw [this, (hp.filter _).length_eq]; exact hone0 k
  · intro k; rw [hW, (hpw.filter _).length_eq]; exact hthree0 k
  · intro k; rw [hW, (hpw.filter _).length_eq]; exact hunl0 k
  · rw [hW]; exact (hpw.map _).nodup_iff.2 hrecs0
  · rw [hW]; intro w hw; exact hyoung0 w (hpw.subset hw)

end HeartProofs.Props
