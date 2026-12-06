-- SPDX-License-Identifier: Apache-2.0
/-!
# Drills never cost a real cut, for any windows (part 21)

API Standard 7.4 rules 9.7 and 11.1. An abstract model of the device's drill
refund, for any day `DayW`, any 30 days `MonthW` (with `DayW ≤ MonthW`) and any
number of refunds `R` (2 in the standard). The device applies cuts from others,
each dated by when it applied it (`t`); the attacker sends any cut, drill or
not, at any time. A drill is ended by its salt within its day; the device then
takes it off the cap only if no `MonthW` that holds its date already holds `R`
drills taken off (each dated by its own `t`, as the Core does with the cut's
age, `CutSet::hold` and `drill_refund_ok`), and otherwise keeps it counted.

`refunds_bounded`: no `MonthW`, by drill date, ever holds more than `R` drills
off the cap, whatever the order of the salts.

`drills_never_cost_a_real_cut`: while the drills keep to their schedule (at
most `R` applied in any `MonthW`), every drill ended by its salt is off the
cap, so in every window the device counts exactly the cuts that are not such
drills: a real cut is refused only if it would be refused without them.
-/
set_option linter.deprecated false

namespace HeartProofs.Props.DrillSchedule

/-- How many of the indices below `k` satisfy `p`. -/
def cnt (p : Nat → Prop) [DecidablePred p] : Nat → Nat
  | 0 => 0
  | k + 1 => cnt p k + if p k then 1 else 0

theorem cnt_mono {p q : Nat → Prop} [DecidablePred p] [DecidablePred q] :
    ∀ (k : Nat), (∀ j, j < k → p j → q j) → cnt p k ≤ cnt q k
  | 0, _ => Nat.le_refl 0
  | k + 1, h => by
    have h1 := cnt_mono k (fun j hj => h j (Nat.lt_succ_of_lt hj))
    simp only [cnt]
    by_cases hp : p k
    · rw [if_pos hp, if_pos (h k (Nat.lt_succ_self k) hp)]; omega
    · rw [if_neg hp]; split <;> omega

theorem cnt_congr {p q : Nat → Prop} [DecidablePred p] [DecidablePred q] (k : Nat)
    (h : ∀ j, j < k → (p j ↔ q j)) : cnt p k = cnt q k :=
  Nat.le_antisymm (cnt_mono k (fun j hj hp => (h j hj).1 hp)) (cnt_mono k (fun j hj hq => (h j hj).2 hq))

theorem cnt_succ_ge (p : Nat → Prop) [DecidablePred p] (k : Nat) : cnt p k ≤ cnt p (k + 1) := by
  simp only [cnt]; exact Nat.le_add_right _ _

theorem cnt_add {p q : Nat → Prop} [DecidablePred p] [DecidablePred q] (i : Nat) (hnp : ¬ p i) (hq : q i) :
    ∀ (k : Nat), i < k → (∀ j, j < k → p j → q j) → cnt p k + 1 ≤ cnt q k
  | 0, hi, _ => absurd hi (Nat.not_lt_zero i)
  | k + 1, hi, h => by
    simp only [cnt]
    by_cases hik : i = k
    · subst hik
      have hm := cnt_mono i (fun j hj => h j (Nat.lt_succ_of_lt hj))
      rw [if_neg hnp, if_pos hq]; omega
    · have h1 := cnt_add i hnp hq k (by omega) (fun j hj => h j (Nat.lt_succ_of_lt hj))
      by_cases hp : p k
      · rw [if_pos hp, if_pos (h k (Nat.lt_succ_self k) hp)]; omega
      · rw [if_neg hp]; split <;> omega

/-- A strict count with one index more: if `q` holds only where `p` does,
but for index `i`, it counts at most one more than `p`, and none more below `i`. -/
theorem cnt_one_more_aux {p q : Nat → Prop} [DecidablePred p] [DecidablePred q] (i : Nat) :
    ∀ (k : Nat), (∀ j, j < k → j ≠ i → q j → p j) → (k ≤ i → cnt q k ≤ cnt p k) ∧ cnt q k ≤ cnt p k + 1
  | 0, _ => ⟨fun _ => Nat.le_refl 0, Nat.zero_le _⟩
  | k + 1, h => by
    have ih := cnt_one_more_aux i k (fun j hj => h j (Nat.lt_succ_of_lt hj))
    obtain ⟨ih1, ih2⟩ := ih
    simp only [cnt]
    by_cases hik : k = i
    · have e1 := ih1 (by omega)
      refine ⟨fun hle => absurd hle (by omega), ?_⟩
      split <;> split <;> omega
    · by_cases hq : q k
      · have hp := h k (Nat.lt_succ_self k) hik hq
        rw [if_pos hq, if_pos hp]
        exact ⟨fun hle => by have := ih1 (by omega); omega, by omega⟩
      · rw [if_neg hq]
        refine ⟨fun hle => ?_, ?_⟩
        · have := ih1 (by omega)
          split <;> omega
        · split <;> omega

theorem cnt_one_more {p q : Nat → Prop} [DecidablePred p] [DecidablePred q] (i k : Nat)
    (h : ∀ j, j < k → j ≠ i → q j → p j) : cnt q k ≤ cnt p k + 1 :=
  (cnt_one_more_aux i k h).2

/-- Every index below `k` passes `f`. -/
def allBelow : Nat → (Nat → Bool) → Bool
  | 0, _ => true
  | k + 1, f => allBelow k f && f k

theorem allBelow_true (f : Nat → Bool) : ∀ (k : Nat), allBelow k f = true → ∀ j, j < k → f j = true
  | 0, _, j, hj => absurd hj (Nat.not_lt_zero j)
  | k + 1, h, j, hj => by
    simp only [allBelow, Bool.and_eq_true] at h
    obtain ⟨h1, h2⟩ := h
    by_cases hjk : j = k
    · rw [hjk]; exact h2
    · exact allBelow_true f k h1 j (by omega)

theorem allBelow_false (f : Nat → Bool) : ∀ (k : Nat), allBelow k f = false → ∃ j, j < k ∧ f j = false
  | 0, h => by simp [allBelow] at h
  | k + 1, h => by
    simp only [allBelow] at h
    cases hk : f k
    · exact ⟨k, Nat.lt_succ_self k, hk⟩
    · rw [hk, Bool.and_true] at h
      obtain ⟨j, hj, hf⟩ := allBelow_false f k h
      exact ⟨j, Nat.lt_succ_of_lt hj, hf⟩

/-- The device: real time `now`, `n` cuts applied, each with when it was
applied, whether it is a drill, when its salt ended it, and whether it is off
the cap. -/
structure DS where
  now : Nat
  n : Nat
  t : Nat → Nat
  drill : Nat → Bool
  salt : Nat → Option Nat
  off : Nat → Bool

/-- Time passes; a cut (a drill or not) is applied; a drill's salt Lift. -/
inductive DEv where
  | tick
  | cut (d : Bool)
  | salt (i : Nat)

def upd {α : Type} (f : Nat → α) (i : Nat) (a : α) : Nat → α := fun j => if j = i then a else f j

/-- The drills off the cap dated in the `MonthW` ending at `u`. -/
def refIn (MonthW : Nat) (s : DS) (u : Nat) : Nat :=
  cnt (fun k => s.off k = true ∧ s.t k ≤ u ∧ u < s.t k + MonthW) s.n

/-- A drill dated `d` may come off the cap: no `MonthW` that holds `d` (ending
at `d + j`, `j < MonthW`) already holds `R` drills off the cap. -/
def refOk (MonthW R : Nat) (s : DS) (d : Nat) : Bool :=
  allBelow MonthW (fun j => decide (refIn MonthW s (d + j) < R))

def dstep (DayW MonthW R : Nat) (s : DS) : DEv → DS
  | .tick => { s with now := s.now + 1 }
  | .cut d => { s with n := s.n + 1, t := upd s.t s.n s.now, drill := upd s.drill s.n d }
  | .salt i =>
    if i < s.n ∧ s.drill i = true ∧ s.salt i = none ∧ s.now < s.t i + DayW then
      { s with salt := upd s.salt i (some s.now), off := upd s.off i (refOk MonthW R s (s.t i)) }
    else s

def dinit : DS := ⟨0, 0, fun _ => 0, fun _ => false, fun _ => none, fun _ => false⟩

/-- The drills keep to their schedule: at most `R` applied in any `MonthW`. -/
def DSched (MonthW R : Nat) (s : DS) : Prop :=
  ∀ v, cnt (fun k => s.drill k = true ∧ s.t k ≤ v ∧ v < s.t k + MonthW) s.n ≤ R

/-- The invariant: cuts are applied by now; nothing past `n`; a salted cut is a
drill salted within its day; only a salted drill is off the cap; one that
stays counted shares a `MonthW` with `R` drills off the cap; and no `MonthW`
holds more than `R` drills off the cap. -/
def DInv (DayW MonthW R : Nat) (s : DS) : Prop :=
  (∀ j, j < s.n → s.t j ≤ s.now) ∧
  (∀ j, s.n ≤ j → s.salt j = none ∧ s.off j = false) ∧
  (∀ j v, s.salt j = some v → s.drill j = true ∧ s.t j ≤ v ∧ v < s.t j + DayW) ∧
  (∀ j, s.off j = true → (s.salt j).isSome = true) ∧
  (∀ j v, s.salt j = some v → s.off j = false →
     ∃ u, s.t j ≤ u ∧ u < s.t j + MonthW ∧ R ≤ refIn MonthW s u) ∧
  (∀ u, refIn MonthW s u ≤ R)

theorem dinv_init (DayW MonthW R : Nat) : DInv DayW MonthW R dinit := by
  unfold DInv
  refine ⟨fun j hj => absurd hj (Nat.not_lt_zero j), fun j _ => ⟨rfl, rfl⟩, ?_, ?_, ?_, fun _ => Nat.zero_le _⟩
  · intro j v h; simp [dinit] at h
  · intro j h; simp [dinit] at h
  · intro j v h; simp [dinit] at h

/-- A new cut is not off the cap: the drills off it in any window stay. -/
theorem refIn_cut (DayW MonthW R : Nat) (s : DS) (d : Bool) (hn : s.off s.n = false) (u : Nat) :
    refIn MonthW (dstep DayW MonthW R s (.cut d)) u = refIn MonthW s u := by
  show cnt (fun k => s.off k = true ∧ upd s.t s.n s.now k ≤ u ∧ u < upd s.t s.n s.now k + MonthW) (s.n + 1) =
    cnt (fun k => s.off k = true ∧ s.t k ≤ u ∧ u < s.t k + MonthW) s.n
  rw [cnt]
  have hc : ¬ (s.off s.n = true ∧ upd s.t s.n s.now s.n ≤ u ∧ u < upd s.t s.n s.now s.n + MonthW) :=
    fun c => by simp [hn] at c
  rw [if_neg hc, Nat.add_zero]
  apply cnt_congr
  intro k hk
  simp only [upd, if_neg (Nat.ne_of_lt hk)]

theorem dinv_step (DayW MonthW R : Nat) (s : DS) (e : DEv) (h : DInv DayW MonthW R s) :
    DInv DayW MonthW R (dstep DayW MonthW R s e) := by
  unfold DInv at h ⊢
  obtain ⟨h1, h2, h3, h4, h5, h6⟩ := h
  cases e with
  | tick =>
    exact ⟨fun j hj => Nat.le_succ_of_le (h1 j hj), h2, h3, h4, h5, h6⟩
  | cut d =>
    have lt : ∀ j v, s.salt j = some v → j < s.n := by
      intro j v hj
      refine Nat.lt_of_not_le (fun hn => ?_)
      simp [(h2 j hn).1] at hj
    have hoff : s.off s.n = false := (h2 s.n (Nat.le_refl _)).2
    have hr := refIn_cut DayW MonthW R s d hoff
    simp only [dstep] at hr ⊢
    refine ⟨?_, ?_, ?_, h4, ?_, ?_⟩
    · intro j hj
      unfold upd
      split
      · exact Nat.le_refl _
      · exact h1 j (by omega)
    · intro j hj
      exact h2 j (by omega)
    · intro j v hj
      have hjn : j ≠ s.n := Nat.ne_of_lt (lt j v hj)
      simp only [upd, if_neg hjn]
      exact h3 j v hj
    · intro j v hj ho
      obtain ⟨u, hu1, hu2, hu3⟩ := h5 j v hj ho
      have hjn : j ≠ s.n := Nat.ne_of_lt (lt j v hj)
      refine ⟨u, ?_, ?_, ?_⟩
      · simp only [upd, if_neg hjn]; exact hu1
      · simp only [upd, if_neg hjn]; exact hu2
      · rw [hr u]; exact hu3
    · intro u
      rw [hr u]; exact h6 u
  | salt i =>
    by_cases g : i < s.n ∧ s.drill i = true ∧ s.salt i = none ∧ s.now < s.t i + DayW
    · have e : dstep DayW MonthW R s (.salt i) =
          { s with salt := upd s.salt i (some s.now), off := upd s.off i (refOk MonthW R s (s.t i)) } := by
        simp only [dstep, if_pos g]
      rw [e]
      obtain ⟨gi, gd, gs, gt⟩ := g
      have hoffi : s.off i = false := by
        cases hx : s.off i with
        | false => rfl
        | true =>
          have := h4 i hx
          rw [gs] at this
          simp at this
      -- The drills off the cap only grow, and only by this drill.
      have hgrow : ∀ (b : Bool) k, s.off k = true → upd s.off i b k = true := by
        intro b k hk
        have hki : k ≠ i := fun he => by rw [he, hoffi] at hk; cases hk
        simp only [upd, if_neg hki]
        exact hk
      have hmono : ∀ u, refIn MonthW s u ≤
          refIn MonthW { s with salt := upd s.salt i (some s.now), off := upd s.off i (refOk MonthW R s (s.t i)) } u := by
        intro u
        unfold refIn
        apply cnt_mono
        intro k _ hk
        exact ⟨hgrow _ k hk.1, hk.2⟩
      dsimp only
      refine ⟨h1, ?_, ?_, ?_, ?_, ?_⟩
      · intro j hj
        have hji : j ≠ i := by omega
        simp only [upd, if_neg hji]
        exact h2 j hj
      · intro j v hj
        simp only [upd] at hj
        by_cases hji : j = i
        · rw [if_pos hji] at hj
          cases hj
          rw [hji]
          exact ⟨gd, h1 i gi, gt⟩
        · rw [if_neg hji] at hj
          exact h3 j v hj
      · intro j hj
        simp only [upd] at hj ⊢
        by_cases hji : j = i
        · rw [if_pos hji]; rfl
        · rw [if_neg hji] at hj ⊢; exact h4 j hj
      · intro j v hj ho
        simp only [upd] at hj ho
        by_cases hji : j = i
        · rw [if_pos hji] at ho
          obtain ⟨j', hj', hf⟩ := allBelow_false _ MonthW ho
          have hlt : ¬ refIn MonthW s (s.t i + j') < R := of_decide_eq_false hf
          refine ⟨s.t i + j', ?_, ?_, ?_⟩
          · rw [hji]; omega
          · rw [hji]; omega
          · exact Nat.le_trans (Nat.le_of_not_lt hlt) (hmono _)
        · rw [if_neg hji] at hj ho
          obtain ⟨u, hu1, hu2, hu3⟩ := h5 j v hj ho
          exact ⟨u, hu1, hu2, Nat.le_trans hu3 (hmono u)⟩
      · intro u
        by_cases hw : s.t i ≤ u ∧ u < s.t i + MonthW
        · have hw1 := hw.1
          have hw2 := hw.2
          cases hok : refOk MonthW R s (s.t i)
          · -- not off: the same drills off the cap
            refine Nat.le_trans ?_ (h6 u)
            unfold refIn
            apply cnt_mono
            intro k _ hk
            obtain ⟨hk1, hk2⟩ := hk
            refine ⟨?_, hk2⟩
            by_cases hki : k = i
            · rw [hki] at hk1
              simp [upd] at hk1
            · simp only [upd, if_neg hki] at hk1
              exact hk1
          · -- off: the window held fewer than `R` before
            have hlt0 := of_decide_eq_true (allBelow_true _ MonthW hok (u - s.t i) (by omega))
            have e2 : s.t i + (u - s.t i) = u := by omega
            rw [e2] at hlt0
            have h1' := cnt_one_more (p := fun k => s.off k = true ∧ s.t k ≤ u ∧ u < s.t k + MonthW)
              (q := fun k => upd s.off i true k = true ∧ s.t k ≤ u ∧ u < s.t k + MonthW) i s.n (by
                intro j _ hji hq
                simp only [upd, if_neg hji] at hq
                exact hq)
            exact Nat.le_trans h1' (Nat.succ_le_of_lt hlt0)
        · -- the window does not hold this drill: the same drills off the cap in it
          refine Nat.le_trans ?_ (h6 u)
          unfold refIn
          apply cnt_mono
          intro k _ hk
          obtain ⟨hk1, hk2⟩ := hk
          refine ⟨?_, hk2⟩
          by_cases hki : k = i
          · rw [hki] at hk2
            exact absurd hk2 hw
          · simp only [upd, if_neg hki] at hk1
            exact hk1
    · have e : dstep DayW MonthW R s (.salt i) = s := by simp only [dstep, if_neg g]
      rw [e]
      exact ⟨h1, h2, h3, h4, h5, h6⟩

theorem dinv_run (DayW MonthW R : Nat) :
    ∀ (evs : List DEv) (s : DS), DInv DayW MonthW R s → DInv DayW MonthW R (evs.foldl (dstep DayW MonthW R) s)
  | [], _, h => h
  | e :: evs, s, h => dinv_run DayW MonthW R evs _ (dinv_step DayW MonthW R s e h)

/-- On schedule every drill ended by its salt is off the cap: one that stays
counted shares a `MonthW` with `R` drills off the cap, each a drill, and is
one itself. -/
theorem salted_off (DayW MonthW R : Nat) (_hDM : DayW ≤ MonthW) (s : DS) (h : DInv DayW MonthW R s)
    (hs : DSched MonthW R s) : ∀ j, (s.salt j).isSome = true → s.off j = true := by
  unfold DInv at h
  unfold DSched at hs
  obtain ⟨_, h2, h3, h4, h5, _⟩ := h
  intro j hj
  cases hsj : s.salt j with
  | none => simp [hsj] at hj
  | some v =>
    cases ho : s.off j with
    | true => rfl
    | false =>
      exfalso
      obtain ⟨u, hu1, hu2, hu3⟩ := h5 j v hsj ho
      have dj := (h3 j v hsj).1
      have hjn : j < s.n := by
        refine Nat.lt_of_not_le (fun hn => ?_)
        simp [(h2 j hn).1] at hsj
      have more := cnt_add (p := fun k => s.off k = true ∧ s.t k ≤ u ∧ u < s.t k + MonthW)
        (q := fun k => s.drill k = true ∧ s.t k ≤ u ∧ u < s.t k + MonthW) j
        (fun c => by simp [ho] at c) ⟨dj, hu1, hu2⟩ s.n hjn (by
          intro k _ ⟨ko, kt⟩
          have ks := h4 k ko
          cases hk : s.salt k with
          | none => simp [hk] at ks
          | some w => exact ⟨(h3 k w hk).1, kt⟩)
      have := hs u
      unfold refIn at hu3
      omega

/-- Part 21, the refunds by drill date: for any windows and any order of the
salts, no `MonthW` by drill date holds more than `R` drills off the cap. -/
theorem refunds_bounded :
    ∀ (DayW MonthW R : Nat) (evs : List DEv),
      let s := evs.foldl (dstep DayW MonthW R) dinit
      ∀ u, cnt (fun k => s.off k = true ∧ s.t k ≤ u ∧ u < s.t k + MonthW) s.n ≤ R := by
  intro DayW MonthW R evs s u
  have h := dinv_run DayW MonthW R evs dinit (dinv_init DayW MonthW R)
  exact h.2.2.2.2.2 u

/-- Part 21, drills never cost a real cut: for any windows, on schedule every
drill ended by its salt is off the cap, and in every window `W` the device's
count of cuts on the cap is the count of the cuts that are not such drills. -/
theorem drills_never_cost_a_real_cut :
    ∀ (DayW MonthW R : Nat) (evs : List DEv), DayW ≤ MonthW →
      let s := evs.foldl (dstep DayW MonthW R) dinit
      DSched MonthW R s →
        (∀ j, (s.salt j).isSome = true → s.off j = true) ∧
        ∀ W, cnt (fun k => s.off k = false ∧ s.now < s.t k + W) s.n =
             cnt (fun k => (s.salt k).isSome = false ∧ s.now < s.t k + W) s.n := by
  intro DayW MonthW R evs hDM s hs
  have h := dinv_run DayW MonthW R evs dinit (dinv_init DayW MonthW R)
  have off := salted_off DayW MonthW R hDM s h hs
  unfold DInv at h
  obtain ⟨_, _, _, h4', _, _⟩ := h
  refine ⟨off, fun W => cnt_congr s.n (fun k _ => ?_)⟩
  have h4 := h4' k
  constructor
  · intro ⟨ok, kw⟩
    refine ⟨?_, kw⟩
    cases hk : (s.salt k).isSome
    · rfl
    · rw [off k hk] at ok; cases ok
  · intro ⟨ks, kw⟩
    refine ⟨?_, kw⟩
    cases hk : s.off k
    · rfl
    · rw [h4 hk] at ks; cases ks

end HeartProofs.Props.DrillSchedule
