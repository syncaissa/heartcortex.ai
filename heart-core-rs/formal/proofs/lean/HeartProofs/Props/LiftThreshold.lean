-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Props.CutSticks
import HeartProofs.Props.LiftableMain
/-!
# A lift is harder than a cut (part 11)

API Standard 7.4 rule 13.1: a Lift needs more parties than its cut had
cutters, and a complete Lift waits an hour on the device's saved monotonic
clock before it acts, except on the rows of rule 13.1.3. `sannata_part11`
says, for every reachable state and every step:

* a cut leaves the cut set only (a) by its lapse, (b) by the clock acting a
  Lift held for it (same ID, same signer) whose timer reached the cooling-off
  (`COOLING_MS`, one hour) with the cut's veto epoch unchanged, or (c) at
  once, by a Lift that `check_lift` accepted on a row with no cooling-off
  (`CutSet.coolExempt`: the owner's own cut, the system's timer and move, the
  Command Center's broad cut with no root, a drill ended by its salt, the
  root path);
* a Lift is held only when it is complete with two parties (`LiftParties`):
  the signature of the Command Center's pinned lift key, or of the cut
  authority's own key on its own cut; and the owner's part (present, or a
  pinned owner key's signature); for a cut no other authority confirmed: one
  cutter, two parties; a Lift step adds a
  held Lift only after such an answer, with its timer at 0, and the clock
  only ages held Lifts and drops them once their hour has run;
* on the root path, the restore's own wait is the device's table: an hour
  for every cut but a confirmed wide cut (24 or 72 hours) and the root key's
  own cut (none).

The root path (five of the nine key holders) is exempt from the party
count; its own wait is the device's table.
-/
set_option linter.deprecated.syntax false
set_option linter.unusedSimpArgs false

namespace HeartProofs.Props
open HeartProofs.Switch
open HeartProofs.Props.Lift
open Std.Do

/-- The key `k` signed the Lift. -/
def KeySigned (cr : Crypto) (k : String) (w : JVal) : Prop :=
  ∃ sig, (w.get "signature").asStr? = some sig ∧ verifyTyped cr k "lift" (w.get "lift") sig = true

/-- The owner's part: the owner approved on the device, or a pinned owner key signed the Lift. -/
def OwnerSigned (cr : Crypto) (pins : Pins) (w : JVal) (oa : Bool) : Prop :=
  oa = true ∨ ∃ os k, (w.get "ownerSignature").asStr? = some os ∧ k ∈ pins.ownerKeys ∧
    verifyTyped cr k "lift" (w.get "lift") os = true

/-- The owner's part of a Lift: as `OwnerSigned`, or an approval the Lift
carries (part 19 shows each is a person's assertion over the Lift's action,
and an owner's is this system's owner's). -/
def OwnerPart (cr : Crypto) (pins : Pins) (w : JVal) (oa : Bool) : Prop :=
  OwnerSigned cr pins w oa ∨ (w.field? "approvals").isSome = true

/-- The two parties of a held Lift for cut `e`, as `check_lift` checks them on
any cut set: the Command Center's pinned lift key, or the lift key the cut was
recorded under, or the key that made the cut (on a wide or a cut authority's
cut); and the owner's part. -/
def TwoParties (cr : Crypto) (pins : Pins) (e : CutEntry) (w : JVal) (oa : Bool) : Prop :=
  (KeySigned cr pins.lift w ∨ (e.liftKey ≠ "" ∧ KeySigned cr e.liftKey w) ∨
    ((e.wide = true ∨ e.role = "authority") ∧ KeySigned cr e.key w)) ∧
  OwnerPart cr pins w oa

/-- The two parties of a held Lift on a reachable device (rule 13.1): the
Command Center's pinned lift key, or the cut authority's own key for its own
cut; and the owner's part. -/
def LiftParties (cr : Crypto) (pins : Pins) (e : CutEntry) (w : JVal) (oa : Bool) : Prop :=
  (KeySigned cr pins.lift w ∨ (e.role = "authority" ∧ KeySigned cr e.key w)) ∧ OwnerPart cr pins w oa

/-- The wait the device's table gives the root path (rules 13.1 and 14). -/
def rootWait (cut : CutEntry) (root : RootPins) : Nat :=
  if cut.wide && !cut.confirmers.isEmpty then (if cut.scope == "all" then WAIT_ALL_MS else WAIT_WIDE_MS)
  else if sameKey cut.key root.key then 0 else ROOT_PATH_MIN_MS

theorem ownerPart_true {cr : Crypto} {pins : Pins} {w : JVal} {oa : Bool}
    (h : CutSet.ownerPart cr pins w oa none = .ok true) : OwnerSigned cr pins w oa := by
  unfold OwnerSigned
  unfold CutSet.ownerPart at h
  by_cases ho : oa = true
  · exact Or.inl ho
  · right
    simp only [ho, Bool.false_eq_true, ↓reduceIte] at h
    split at h
    · cases h
    · rename_i os hos
      split at h
      · rename_i hany
        obtain ⟨k, hk, hv⟩ := List.any_eq_true.1 hany
        exact ⟨os, k, hos, hk, hv⟩
      · split at h <;> cases h

/-- The owner's part with an owner approval counted. -/
theorem ownerSigned_or {cr : Crypto} {pins : Pins} {w : JVal} {oa b : Bool} (h : OwnerSigned cr pins w (oa || b)) :
    OwnerSigned cr pins w oa ∨ b = true := by
  unfold OwnerSigned at h ⊢
  rcases h with h | h
  · cases oa <;> simp_all
  · exact Or.inl (Or.inr h)

/-- The owner's part of a Lift, with the owner approvals it carries counted. -/
theorem ownerPart_part {cr : Crypto} {pins : Pins} {w : JVal} {oa b : Bool}
    (h : CutSet.ownerPart cr pins w (oa || b) none = .ok true) (hb : b = true → (w.field? "approvals").isSome = true) :
    OwnerPart cr pins w oa := by
  rcases ownerSigned_or (ownerPart_true h) with h1 | h1
  · exact Or.inl h1
  · exact Or.inr (hb h1)

/-- The same, read off the answer of a row that lifts once the owner's part is there. -/
theorem ownerPart_if {cr : Crypto} {pins : Pins} {w : JVal} {oa b r : Bool} {x i : String}
    (hx : (if r = true then LiftCheck.lifts x else LiftCheck.needsOwner x) = LiftCheck.lifts i)
    (h : CutSet.ownerPart cr pins w (oa || b) none = .ok r) (hb : b = true → (w.field? "approvals").isSome = true) :
    OwnerPart cr pins w oa := by
  cases r
  · simp at hx
  · exact ownerPart_part h hb

theorem filter_some {p : String → Bool} {o : Option String} {x : String} (h : o.filter p = some x) : o = some x := by
  cases o with
  | none => simp [Option.filter] at h
  | some y => simp only [Option.filter] at h; split at h <;> simp_all

@[spec high] theorem liftKeyOf_true cr st pins k facts (w : JVal) t s :
    ⦃⌜True⌝⦄ CutSet.liftKeyOf cr st pins k facts w t s
    ⦃post⟨fun r _ => ⌜r = true → k ≠ "" ∧ KeySigned cr k w⌝, fun _ _ => ⌜True⌝⟩⦄ := by
  unfold CutSet.liftKeyOf
  mvcgen [JM.ok?]
  all_goals (try simp (config := {zetaDelta := true}) only [] at *)
  all_goals (try intro hr)
  all_goals first
    | (simp at hr; done)
    | (refine ⟨?_, _, ‹(w.get "signature").asStr? = some _›, ‹verifyTyped cr k "lift" (w.get "lift") _ = true›⟩
       intro hk; simp_all [String.isEmpty]; done)
    | simp_all [KeySigned, String.isEmpty]

@[spec high] theorem liftKey_true cr st pins facts (w : JVal) t :
    ⦃⌜True⌝⦄ CutSet.liftKey cr st pins facts w t
    ⦃post⟨fun r _ => ⌜r = true → KeySigned cr pins.lift w⌝, fun _ _ => ⌜True⌝⟩⦄ := by
  unfold CutSet.liftKey
  exact JM.triple_mono (liftKeyOf_true _ _ _ _ _ _ _ _) (fun _ h hr => (h hr).2)

@[spec high] theorem retraction_ok cr st pins facts (w : JVal) (cut : CutEntry) t :
    ⦃⌜True⌝⦄ CutSet.retraction cr st pins facts w cut t
    ⦃post⟨fun _ _ => ⌜KeySigned cr cut.key w⌝, fun _ _ => ⌜True⌝⟩⦄ := by
  unfold CutSet.retraction
  mvcgen
  all_goals (try simp (config := {zetaDelta := true}) only [] at *)
  all_goals exact ⟨_, filter_some ‹Option.filter _ (w.get "signature").asStr? = some _›,
    ‹verifyTyped cr cut.key "lift" (w.get "lift") _ = true›⟩

@[spec high] theorem liftE_ok {α} (x : Except Refusal α) :
    ⦃⌜True⌝⦄ CutSet.liftE x ⦃post⟨fun a _ => ⌜x = .ok a⌝, fun _ _ => ⌜True⌝⟩⦄ := by
  cases x <;> (unfold CutSet.liftE; mvcgen) <;> simp

@[spec high] theorem rootPath_wait cr st pins (w : JVal) (cut : CutEntry) t :
    ⦃⌜True⌝⦄ CutSet.rootPath cr st pins w cut t
    ⦃post⟨fun _ _ => ⌜((w.get "lift").get "by").isText "root" = true ∧ ∃ r, pins.root = some r ∧ ∃ a nb,
        timeOf (((w.get "restore").get "restore").get "at") = some a ∧
        timeOf (((w.get "restore").get "restore").get "notBefore") = some nb ∧ a + rootWait cut r ≤ nb⌝,
      fun _ _ => ⌜True⌝⟩⦄ := by
  unfold CutSet.rootPath
  mvcgen
  all_goals (try simp (config := {zetaDelta := true}) only [] at *)
  all_goals
    lift_clear_jps
    have hroot := ‹pins.root = some _›
    have hinc := ‹w.field? "restore" = some _›
    have hx := ‹(timeOf _, timeOf _, timeOf _) = (some _, some _, some _)›
    simp only [Prod.mk.injEq] at hx
    refine ⟨by simpa [JVal.path] using ‹¬(!(w.path ["lift", "by"]).isText "root") = true›, _, hroot, _, _,
      by rw [get_of_field hinc]; exact hx.1, by rw [get_of_field hinc]; exact hx.2.1, ?_⟩
    have hw := ‹¬(decide (_ < _) || decide (_ - _ < _)) = true›
    simp only [rootWait]
    revert hw
    (repeat' split) <;> simp_all <;> omega

set_option maxHeartbeats 8000000 in
/-- `check_lift` holds a Lift only when it is complete with two parties, for a
cut with no confirmers if it is wide; it lifts a cut at once by `by: root`
only on the root path, with the device's wait. -/
theorem checkLift_parties (cr : Crypto) (st : CutSet) (pins : Pins) (facts : Facts) (w : JVal) (oa : Bool)
    (now : Nat) :
    ⦃⌜True⌝⦄ st.checkLift cr pins facts w oa now
    ⦃post⟨fun r _ => ⌜∀ i wt, r = .hold i wt → ∃ e ∈ st.cuts, e.id = i ∧
      (((w.get "lift").field? "drill").isSome = true ∨ ((e.wide = true → e.confirmers = []) ∧
        ((e.role = "owner" ∧ e.safety = true) ∨
          ((e.role = "system" → OWN_WHY.contains e.why = true) → TwoParties cr pins e w oa))))⌝,
      fun _ _ => ⌜True⌝⟩⦄ := by
  mvcgen [CutSet.checkLift, CutSet.checkLiftOne, drillLift_spec]
  all_goals
    intro i wt hi
    try simp (config := {zetaDelta := true}) only [LiftCheck.hold.injEq, reduceCtorEq] at hi
  all_goals
    have hf := ‹List.find? (fun c => some c.id == _) st.cuts = some _›
    refine ⟨_, List.mem_of_find?_eq_some hf, ?_, ?_⟩
    · first
      | exact hi
      | exact hi.1
      | (exfalso; revert hi; split <;> simp)
      | (lift_clear_jps; simp_all; done)
      | (have hx := ‹(if _ = true then _ else _) = LiftCheck.lifts _›
         simp (config := {zetaDelta := true}) only [] at hx
         split at hx <;> simp_all)
      | (exfalso
         have hx := ‹(if _ = true then _ else _) = LiftCheck.hold _ _›
         simp (config := {zetaDelta := true}) only [] at hx
         split at hx <;> simp at hx)
  all_goals lift_clear_jps
  all_goals (try simp (config := {zetaDelta := true}) only [] at *)
  -- a drill's salt Lift, held like a real cut's (rule 9.7)
  all_goals (try (left; simp_all; done))
  all_goals (try right)
  all_goals (try refine ⟨?_, ?_⟩)
  -- the root path is not held
  all_goals (try (exfalso; simp_all [CutSet.coolExempt, JVal.path]; done))
  -- a wide cut that is held has no confirmer
  all_goals (try (intro hw; simp_all; done))
  -- the system's own cuts outside rule 13.1's exceptions always need the owner
  -- the owner's safety cut (rule 13.2)
  all_goals (try (left; constructor <;> simp_all; done))
  all_goals (try right)
  all_goals (try (intro hsys; exfalso; simp_all [CutSet.coolExempt, OWNER_ALWAYS, OWN_WHY, TIMER_OR_MOVE]; done))
  all_goals (try (intro hsys; refine ⟨?_, ?_⟩))
  all_goals (try (
    show OwnerPart _ _ _ _
    first
      | (apply ownerPart_part ‹CutSet.ownerPart _ _ _ _ none = .ok true›; intro hb; simp_all; done)
      | (apply ownerPart_if ‹(if _ = true then _ else _) = LiftCheck.lifts _› ‹CutSet.ownerPart _ _ _ _ none = .ok _›
         intro hb; simp_all; done)))
  all_goals (try (show OwnerPart _ _ _ _; unfold OwnerPart; left))
  all_goals (try unfold OwnerSigned)
  all_goals first
    | assumption
    | (apply Or.inr; apply Or.inr; exact ⟨by simp_all, ‹KeySigned cr _ w›⟩; done)
    | (apply Or.inl; apply ‹_ = true → KeySigned cr _ w›; simp_all; done)
    | (apply Or.inr; apply Or.inl; apply ‹_ = true → _ ≠ "" ∧ KeySigned cr _ w›; simp_all; done)
    | (exfalso; have hx := ‹(if _ = true then _ else _) = LiftCheck.hold _ _›; split at hx <;> simp at hx)
    | (exfalso
       simp only [CutSet.coolExempt, OWNER_ALWAYS, OWN_WHY, TIMER_OR_MOVE, List.mem_cons, List.not_mem_nil, or_false,
         List.contains_cons, List.contains_nil] at *
       grind)
    | (simp_all; done)
    | exact Or.inl ‹oa = true›
    | (apply ownerPart_true; simp_all; done)
    | (have hx := ‹(if _ = true then _ else _) = LiftCheck.lifts _›
       split at hx
       · apply ownerPart_true; simp_all
       · simp at hx)
    | (have hx := ‹(if _ = true then _ else _) = LiftCheck.lifts _›
       split at hx <;> simp_all; done)
    | (left; simp_all; done)

-- ---------------------------------------------------------------- held Lifts, step by step

theorem memoryFull_held (st : CutSet) (sys : String) : (st.memoryFull sys).held = st.held := by
  unfold CutSet.memoryFull; split
  · rfl
  · split
    · rfl
    · simp [CutSet.systemCut]

/-- Holding a Lift adds one held Lift, at age 0, for the cut it names, with
its hold. -/
theorem hold_held {st : CutSet} {i : String} {w : JVal} {sys : String} {wt n : Nat} {st' : CutSet}
    (h : st.hold i w sys wt = .ok (n, st')) : ∀ hl ∈ st'.held, hl ∈ st.held ∨
      (hl.ageMs = 0 ∧ hl.cut = i ∧ hl.waitMs = if wt == COOLING_MS then 0 else wt) := by
  unfold CutSet.hold at h
  split at h
  · cases h; intro hl hh; exact Or.inl hh
  · rename_i c hc
    have hid : c.id = i := by have := List.find?_some hc; simpa using this
    dsimp only at h
    split at h
    · split at h
      · cases h; intro hl hh
        simp only [List.mem_append, List.mem_singleton] at hh
        rcases hh with hh | rfl
        · exact Or.inl hh
        · exact Or.inr ⟨rfl, hid, rfl⟩
      · cases h
    · cases h; intro hl hh
      split at hh <;> simp only [rememberLimited_held, List.mem_append, List.mem_singleton] at hh <;>
        rcases hh with hh | rfl
      all_goals first | exact Or.inl hh | exact Or.inr ⟨rfl, hid, rfl⟩

theorem hold_err_held {st : CutSet} {i : String} {w : JVal} {sys : String} {wt : Nat} {r : Refusal} {st' : CutSet}
    (h : st.hold i w sys wt = .error (r, st')) : st'.held = st.held := by
  rw [hold_err h, memoryFull_held]

theorem liftPrep_held (st : CutSet) (i : String) (w : JVal) : ∀ hl ∈ (st.liftPrep i w).held, hl ∈ st.held := by
  unfold CutSet.liftPrep; split
  · intro hl hh; simp only [List.mem_filter] at hh; exact hh.1
  · intro hl hh; exact hh

theorem lift_held {st : CutSet} {i : String} {w : JVal} {sys : String} {st' : CutSet}
    (h : st.lift i w sys = .ok st') : ∀ hl ∈ st'.held, hl ∈ st.held := by
  have hp := liftPrep_held st i w
  unfold CutSet.lift at h
  dsimp only at h
  split at h
  · split at h
    · cases h; exact hp
    · cases h
  · (repeat' split at h) <;> (cases h; first | exact hp | (intro hl hh; simp at hh; exact hp hl hh))

theorem lift_err_held {st : CutSet} {i : String} {w : JVal} {sys : String} {r : Refusal} {st' : CutSet}
    (h : st.lift i w sys = .error (r, st')) : st'.held = st.held := by
  unfold CutSet.lift at h
  dsimp only at h
  split at h
  · split at h
    · cases h
    · cases h; exact memoryFull_held _ _
  · (repeat' split at h) <;> cases h

/-- A Lift step adds a held Lift only after `check_lift` answered `hold` for
its cut, and the new held Lift starts at age 0. -/
theorem lift_step_held (cr : Crypto) (d : Device) (c : Core) (b : JVal) (oa : Bool) (now : Nat) :
    ∀ hl ∈ (step cr d c (.lift b oa now)).cuts.held, hl ∈ c.cuts.held ∨
      (hl.ageMs = 0 ∧ ∃ wt head, ((c.advance now).cuts.checkLift cr ((c.advance now).pins d) d.facts b oa
        (Core.trustedWall now)).run0 = (.ok (.hold hl.cut wt), head) ∧ hl.waitMs = if wt == COOLING_MS then 0 else wt) := by
  have ha : (c.advance now).cuts.held = c.cuts.held := by simp [Core.advance, dropEnded_held]
  simp only [step, Core.liftAt]
  split
  · rename_i r _ heq
    split <;> (intro hl hh; left; simp_all [CutSet.countForgery])
  · intro hl hh; left; simp_all
  · intro hl hh; left; simp_all [raiseFloor_held]
  · rename_i cut wt head heq
    split
    · rename_i n cuts hh0
      intro hl hh
      simp only [raiseFloor_held, commitJobs_held] at hh
      rcases hold_held hh0 hl hh with h1 | ⟨h1, h2, h3⟩
      · left; rw [← ha]; exact h1
      · right; exact ⟨h1, wt, head, by rw [h2]; exact heq, h3⟩
    · rename_i r cuts hh0
      intro hl hh; left; simp only [hold_err_held hh0] at hh; rw [← ha]; exact hh
  · rename_i cut head heq
    split
    · rename_i cuts hl0
      intro hl hh; left
      simp only [raiseFloor_held, commitJobs_held] at hh
      rw [← ha]; exact lift_held hl0 hl hh
    · rename_i r cuts hl0
      intro hl hh; left; simp only [lift_err_held hl0] at hh; rw [← ha]; exact hh

/-- The held Lifts on the clock: each ages by the step; one stays held only
while its hour has not run. -/
theorem actHeld_held (cuts : List CutEntry) (held : List HeldLift) (ms : Nat) :
    ∀ hl ∈ (CutSet.actHeld cuts held ms).2, ∃ h0 ∈ held, hl = { h0 with ageMs := h0.ageMs + ms } ∧
      hl.ageMs < hl.wait := by
  unfold CutSet.actHeld
  suffices ∀ (hs : List HeldLift) (c0 : List CutEntry) (h0 : List HeldLift),
      ∀ hl ∈ (hs.foldl (fun (acc : List CutEntry × List HeldLift) (h : HeldLift) =>
        let h := { h with ageMs := h.ageMs + ms }
        match acc.1.find? (fun c => c.id == h.cut && c.key == h.key) with
        | none => (acc.1, acc.2)
        | some c =>
          if h.ageMs ≥ h.wait then
            (if c.epoch == h.epoch then acc.1.filter (fun x => !(x.id == h.cut && x.key == h.key)) else acc.1, acc.2)
          else (acc.1, acc.2 ++ [h])) (c0, h0)).2,
      hl ∈ h0 ∨ ∃ h1 ∈ hs, hl = { h1 with ageMs := h1.ageMs + ms } ∧ hl.ageMs < hl.wait by
    intro hl hh
    rcases this held cuts [] hl hh with h1 | h1
    · simp at h1
    · exact h1
  intro hs
  induction hs with
  | nil => intro c0 h0 hl hh; exact Or.inl hh
  | cons h rest ih =>
    intro c0 h0 hl hh
    simp only [List.foldl_cons] at hh
    rcases ih _ _ hl hh with h1 | ⟨h2, hh2, h3⟩
    · split at h1
      · exact Or.inl h1
      · split at h1
        · split at h1 <;> exact Or.inl h1
        · rename_i hlt
          simp only [List.mem_append, List.mem_singleton] at h1
          rcases h1 with h1 | rfl
          · exact Or.inl h1
          · exact Or.inr ⟨h, List.mem_cons_self, rfl, by simp [HeldLift.wait] at hlt ⊢; omega⟩
    · exact Or.inr ⟨h2, List.mem_cons_of_mem _ hh2, h3⟩

theorem clock_step_held (cr : Crypto) (d : Device) (c : Core) (ms : Nat) :
    ∀ hl ∈ (step cr d c (.clock ms)).cuts.held, ∃ h0 ∈ c.cuts.held, hl.lift = h0.lift ∧ hl.cut = h0.cut ∧
      hl.key = h0.key ∧ hl.epoch = h0.epoch ∧ hl.waitMs = h0.waitMs ∧ hl.ageMs = h0.ageMs + ms ∧
      (ms ≠ 0 → hl.ageMs < hl.wait) := by
  intro hl hh
  simp only [step, Core.clock, lapseClock_held] at hh
  rw [elapse_eq] at hh
  split at hh
  · rename_i h0; subst h0; rw [elapse0_zero] at hh; exact ⟨hl, hh, rfl, rfl, rfl, rfl, rfl, by simp, by simp⟩
  · rename_i hne
    obtain ⟨h0, hh0, rfl, hlt⟩ := actHeld_held _ _ _ hl hh
    rw [elapse0_held] at hh0
    exact ⟨h0, hh0, rfl, rfl, rfl, rfl, rfl, rfl, fun _ => hlt⟩

-- ---------------------------------------------------------------- part 11

/-- Part 11, a lift is harder than a cut (API Standard 7.4 rules 13.1 and 14),
in its proved form: how a cut leaves, when a Lift is held, how held Lifts
come and age, and the root path's wait. -/
theorem sannata_part11 {cr : Crypto} {d : Device} {c : Core} (hr : Reach cr d c) :
    -- a cut leaves only by its lapse, a held Lift whose hour ran, or at once on a row with no cooling-off
    (∀ m, ∀ e ∈ c.cuts.cuts, (∀ x ∈ (step cr d c m).cuts.cuts, x.id ≠ e.id) →
      (∃ ms t, m = .clock ms ∧ e.provisionalLeftMs = some t ∧ t ≤ ms) ∨
      (∃ ms hl, m = .clock ms ∧ hl ∈ c.cuts.held ∧ hl.cut = e.id ∧ hl.key = e.key ∧
        hl.wait ≤ hl.ageMs + ms ∧ hl.epoch = e.epoch) ∨
      (∃ b oa now head, m = .lift b oa now ∧
        ((c.advance now).cuts.checkLift cr ((c.advance now).pins d) d.facts b oa (Core.trustedWall now)).run0 =
          (.ok (.lifts e.id), head) ∧ CutSet.coolExempt (b.get "lift") e = true)) ∧
    -- a Lift is held only when complete with two parties (the Command Center's lift key, or the
    -- cut authority's own key; and the owner's part), for a cut no other authority confirmed
    (∀ b oa now i wt head, ((c.advance now).cuts.checkLift cr ((c.advance now).pins d) d.facts b oa
        (Core.trustedWall now)).run0 = (.ok (.hold i wt), head) →
      ∃ e ∈ c.cuts.cuts, e.id = i ∧ (((b.get "lift").field? "drill").isSome = true ∨
        ((e.wide = true → e.confirmers = []) ∧ ((e.role = "owner" ∧ e.safety = true) ∨
          LiftParties cr ((c.advance now).pins d) e b oa)))) ∧
    -- a Lift step adds a held Lift only after a `hold` answer, at age 0
    (∀ b oa now, ∀ hl ∈ (step cr d c (.lift b oa now)).cuts.held, hl ∈ c.cuts.held ∨
      (hl.ageMs = 0 ∧ ∃ wt head, ((c.advance now).cuts.checkLift cr ((c.advance now).pins d) d.facts b oa
        (Core.trustedWall now)).run0 = (.ok (.hold hl.cut wt), head) ∧ hl.waitMs = if wt == COOLING_MS then 0 else wt)) ∧
    -- the clock only ages held Lifts, and keeps one only while its hold has not run
    (∀ ms, ∀ hl ∈ (step cr d c (.clock ms)).cuts.held, ∃ h0 ∈ c.cuts.held, hl.lift = h0.lift ∧
      hl.cut = h0.cut ∧ hl.key = h0.key ∧ hl.epoch = h0.epoch ∧ hl.waitMs = h0.waitMs ∧ hl.ageMs = h0.ageMs + ms ∧
      (ms ≠ 0 → hl.ageMs < hl.wait)) ∧
    -- the root path waits as the device's table says
    (∀ st pins w cut t u s, (CutSet.rootPath cr st pins w cut t).run0 = (.ok u, s) →
      ∃ r, pins.root = some r ∧ ∃ a nb, timeOf (((w.get "restore").get "restore").get "at") = some a ∧
        timeOf (((w.get "restore").get "restore").get "notBefore") = some nb ∧ a + rootWait cut r ≤ nb) := by
  have hi := reach_inv hr
  refine ⟨?_, ?_, fun b oa now => lift_step_held cr d c b oa now, fun ms => clock_step_held cr d c ms, ?_⟩
  · intro m e he hgone
    rcases cut_sticks hr m he with ⟨e', he', hs⟩ | h1 | h2 | ⟨b, oa, now, head, rfl, hname, hcheck⟩
    · exact absurd hs.1 (hgone e' he')
    · exact Or.inl h1
    · exact Or.inr (Or.inl h2)
    · right; right
      refine ⟨b, oa, now, head, rfl, hcheck, ?_⟩
      have := JM.ok_of_triple (checkLift_spec cr (c.advance now).cuts ((c.advance now).pins d) d.facts b oa
        (Core.trustedWall now)) hcheck
      rcases this with ⟨_, hs⟩ | ⟨e0, he0, hn0, hr0⟩
      · cases hs
      rw [advance_cuts] at he0
      have hid : e0.id = e.id := by rw [hname] at hn0; exact (Option.some.inj hn0).symm
      have := IdsUnique.eq hi.ids he0 he hid
      subst this
      rcases hr0 with ⟨_, hx⟩ | h | ⟨_, h, _⟩
      · exact hx
      · cases h
      · cases h
  · intro b oa now i wt head hc
    have := JM.ok_of_triple (checkLift_parties cr (c.advance now).cuts ((c.advance now).pins d) d.facts b oa
      (Core.trustedWall now)) hc
    obtain ⟨e, he, hid, htp⟩ := this i wt rfl
    rw [advance_cuts] at he
    have hk := hi.cuts e he
    refine ⟨e, he, hid, ?_⟩
    rcases htp with hdrill | ⟨hw, htp⟩
    · exact Or.inl hdrill
    right
    refine ⟨hw, ?_⟩
    rcases htp with hsafe | htp
    · exact Or.inl hsafe
    right
    obtain ⟨hkey, hown⟩ := htp (fun hs => (hk.system hs).2.2.2)
    refine ⟨?_, hown⟩
    rcases hkey with h | ⟨hne, _⟩ | ⟨hr, h⟩
    · exact Or.inl h
    · exact absurd hk.liftKey hne
    · exact Or.inr ⟨hr.elim (fun hw' => (hk.wide hw').1) id, h⟩
  · intro st pins w cut t u s h
    exact (JM.ok_of_triple (rootPath_wait cr st pins w cut t) h).2

end HeartProofs.Props
