-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Props.LiftableWorld
import HeartProofs.Props.LiftCheck
import Lean
/-!
# Every cut lapses or is lifted, from the invariant

`liftable_of_inv`: for a state whose cut set (and the cut set one hour of
the clock later) meets the invariant `InvCS` (Invariant.lean), every cut in
force lapses, or, after one hour of the device's clock, a Lift exists that
the judge accepts and that removes it. Liftable.lean applies it to every
reachable state.
-/
set_option linter.deprecated.syntax false
set_option linter.unusedSimpArgs false

namespace HeartProofs.Props.Lift
open HeartProofs.Switch
open HeartProofs.Props

theorem atLift_used (c : Core) (now : Nat) : (atLift c now).cuts.used = c.cuts.used := by
  simp only [atLift, Core.advance, Core.clock, CutSet.dropEndedRevocations, lapseClock_used]
  (repeat' split) <;> simp [CutSet.elapse, CutSet.elapse0, CutSet.capsClock] <;> (repeat' split) <;> rfl

theorem atLift_usedRestores (c : Core) (now : Nat) : (atLift c now).cuts.usedRestores = c.cuts.usedRestores := by
  simp only [atLift, Core.advance, Core.clock, CutSet.dropEndedRevocations, lapseClock_usedRestores]
  (repeat' split) <;> simp [CutSet.elapse, CutSet.elapse0, CutSet.capsClock] <;> (repeat' split) <;> rfl

theorem atLift_cuts (c : Core) (now : Nat) : (atLift c now).cuts.cuts = (c.clock W).cuts.cuts := by
  simp [atLift]

theorem atLift_cap (c : Core) (now : Nat) : (atLift c now).cuts.cap = (c.clock W).cuts.cap := by
  simp [atLift]

/-- Lapses: a provisional cut is gone once its time left has run on the clock. -/
def Lapses (c : Core) (e : CutEntry) : Prop :=
  ∃ t, e.provisionalLeftMs = some t ∧ ∀ ms, max t 1 ≤ ms → ∀ x ∈ (c.clock ms).cuts.cuts, x.id ≠ e.id

/-- Lifted: after one hour of the device's clock the cut is gone (a Lift
held for it acted in that hour), or a Lift the judge accepts removes it: at
once on a row with no cooling-off, or, held for its cooling-off, when one
more hour of the clock has run (rule 13.1). -/
def Lifted (cr : Crypto) (d : Device) (c : Core) (e : CutEntry) (now : Nat) : Prop :=
  (∀ x ∈ (c.clock W).cuts.cuts, x.id ≠ e.id) ∨
  ∃ body oa c', ((c.clock W).liftAt cr d body oa now = (.ok "lifted", c') ∧ ∀ x ∈ c'.cuts.cuts, x.id ≠ e.id) ∨
    ((c.clock W).liftAt cr d body oa now = (.ok "held", c') ∧ ∀ x ∈ (c'.clock COOLING_MS).cuts.cuts, x.id ≠ e.id)

theorem liftable_of_inv (cr : Crypto) (d : Device) (c : Core) (e : CutEntry) (now : Nat) (rt : Bool)
    (hrt : ∀ c' : Core, (c'.pins d).root.isSome = rt)
    (hinv : InvCS rt d.facts.id c.cuts) (hinv1 : InvCS rt d.facts.id (c.clock W).cuts)
    (he : e ∈ c.cuts.cuts) (hns : e.safety = false) (hhw : HeldWaits c) (hstart : Started d) (w : World cr d c e now) :
    Lapses c e ∨ Lifted cr d c e now := by
  cases hp : e.provisionalLeftMs with
  | some t => exact Or.inl ⟨t, hp, fun ms hms => clock_lapse hinv.ids he hp ms hms⟩
  | none =>
  right
  rcases (clock_lasting hinv.ids he).symm with hgone | ⟨e1, he1, hae⟩
  · exact Or.inl hgone
  right
  obtain ⟨hid, -, -, hsc, -, -, -, -, -, -, -, -, hli, hep, -, -, -, -, -, hp1', hage⟩ := ageCut_some hae
  have hp1 : e1.provisionalLeftMs = none := hp1' hp
  have hns1 : e1.safety = false := by
    unfold CutSet.ageCut at hae; rw [hp] at hae; simp at hae; rw [← hae]; exact hns
  have hage1 : W ≤ e1.ageMs := by rw [hage]; simp
  have k := hinv1.cuts e1 he1
  have hcap : (c.clock W).cuts.cap = none := hinv1.cap
  have hfind : (atLift c now).cuts.cuts.find? (fun x => x.id == e1.id) = some e1 := by
    rw [atLift_cuts]; exact find_of_mem hinv1.ids he1
  have hfresh : w.liftId ∉ (atLift c now).cuts.used := by rw [atLift_used]; exact w.liftFresh
  have hrfresh : w.restoreId ∉ (atLift c now).cuts.usedRestores := by
    rw [atLift_usedRestores]; exact w.restoreFresh
  have hep1 : e1.epoch < 2 ^ 53 := by rw [hep]; exact w.epoch
  have hlk : ((atLift c now).pins d).lift ≠ "" := by rw [pins_lift]; exact w.liftPinned
  have hheld : (atLift c now).cuts.held = [] := atLift_held c now hhw
  have hheld1 : (c.clock W).cuts.held = [] := clock_W_held c hhw
  have hage1' : WAIT_TRIP_MS ≤ e1.ageMs := Nat.le_trans (by decide) hage1
  -- a check that lifts at once, or holds the Lift for its cooling-off
  have fin : ∀ body hd, (((c.clock W).advance now).cuts.checkLift cr (((c.clock W).advance now).pins d) d.facts body true
      (Core.trustedWall now)).run0 = (.ok (.lifts e1.id), hd) ∨
      (((c.clock W).advance now).cuts.checkLift cr (((c.clock W).advance now).pins d) d.facts body true
      (Core.trustedWall now)).run0 = (.ok (.hold e1.id COOLING_MS), hd) →
      ∃ body oa c', ((c.clock W).liftAt cr d body oa now = (.ok "lifted", c') ∧ ∀ x ∈ c'.cuts.cuts, x.id ≠ e.id) ∨
        ((c.clock W).liftAt cr d body oa now = (.ok "held", c') ∧ ∀ x ∈ (c'.clock COOLING_MS).cuts.cuts, x.id ≠ e.id) := by
    intro body hd hc
    rcases hc with hc | hc
    · obtain ⟨c', h1, h2⟩ := liftAt_of_check cr d (c.clock W) _ true now e1.id hcap hd hc
      exact ⟨_, _, c', Or.inl ⟨h1, by rw [← hid]; exact h2⟩⟩
    · obtain ⟨c', h1, h2⟩ := liftAt_of_hold cr d (c.clock W) _ true now e1 hcap hd hinv1.ids he1 hp1 hheld1 hc
      exact ⟨_, _, c', Or.inr ⟨h1, by rw [← hid]; exact h2⟩⟩
  have hwide_of : e1.role ≠ "authority" → e1.wide = false := by
    intro hr; cases hw : e1.wide
    · rfl
    · exact absurd (k.wide hw).1 hr
  have hrole := k.role
  simp only [ROLES, List.mem_cons, List.not_mem_nil, or_false] at hrole
  -- the Lift by the lift key, for the system's own cut and a Command Center cut
  have keyCase : (e1.role = "system" ∨ e1.role = "command-center") → e1.wide = false →
      ¬(e1.role = "command-center" ∧ e1.broad = true ∧ e1.trip = false) →
      blen e1.scope ≤ 200 → scopeValid e1.scope = true →
      ∃ body oa c', ((c.clock W).liftAt cr d body oa now = (.ok "lifted", c') ∧ ∀ x ∈ c'.cuts.cuts, x.id ≠ e.id) ∨
        ((c.clock W).liftAt cr d body oa now = (.ok "held", c') ∧ ∀ x ∈ (c'.clock COOLING_MS).cuts.cuts, x.id ≠ e.id) := by
    intro hr hw hnb hs1 hs2
    obtain ⟨sig, hsig, hv⟩ := w.signLift (signedBytes "lift" (liftObj w.liftId e1.id e1.scope e1.epoch "command-center" w.at1))
    have hv' := verifyTyped_lift cr _ _ _ _ _ _ _ _ hep1 hv
    rw [← pins_lift d (atLift c now)] at hv'
    cases hr0 : ((atLift c now).pins d).root with
    | none =>
      have := check_key_noroot cr (atLift c now).cuts ((atLift c now).pins d) d.facts (Core.trustedWall now) e1
        w.liftId w.at1 sig w.τ1 w.liftUuid k.uuid hs1 hs2 hep1 w.at1_ok hfresh hfind hr hw k.liftKey hnb
        (fun _ => hage1') hr0 hlk hsig hheld hv'
      apply fin _ 0
      split at this
      · exact Or.inl this
      · exact Or.inr this
    | some r =>
      obtain ⟨cert, cc, hd, hcert, hck⟩ := w.cert r hr0
      rw [← pins_lift d (atLift c now)] at hck
      obtain ⟨hh0, ix, pp, il, zl, tl, hjl, hfr⟩ := w.liftLog r hr0
      rw [← hid, ← hsc, ← hep] at hjl
      obtain ⟨h', hh⟩ := check_key_root cr (atLift c now).cuts ((atLift c now).pins d) d.facts (Core.trustedWall now)
        e1 w.liftId w.at1 sig w.τ1 r cert cc hd w.liftUuid k.uuid hs1 hs2 hep1 w.at1_ok hfresh hfind hr hw k.liftKey
        hnb (fun _ => hage1') hr0 hlk hsig hheld hcert hck hv' hh0 ix pp il zl tl hjl hfr
      apply fin _ h'
      split at hh
      · exact Or.inl hh
      · exact Or.inr hh
  rcases hrole with hr | hr | hr | hr
  · -- the owner, present
    have hw := hwide_of (by rw [hr]; decide)
    have hs := k.scope (by rw [hr]; decide)
    have := check_owner cr (atLift c now).cuts ((atLift c now).pins d) d.facts (Core.trustedWall now) e1
      w.liftId w.at1 w.τ1 w.liftUuid k.uuid hs.1 hs.2 hep1 w.at1_ok hfresh hfind hr hns1 hw k.liftKey hheld
    exact fin _ 0 (Or.inl this)
  · -- a cut authority's cut: with a root, through the root; without, it is provisional
    cases hrt' : rt
    · have := k.rootless hrt' (by rw [hr]; decide) (by rw [hr]; decide)
      rw [hp1] at this; simp at this
    · have hsome := hrt (atLift c now)
      rw [hrt'] at hsome
      obtain ⟨r, hr0⟩ := Option.isSome_iff_exists.1 hsome
      have hs := k.scope (by rw [hr]; decide)
      obtain ⟨rsig, hrsig, hrv⟩ := w.signRoot r hr0
        (signedBytes "restore" (restoreObj w.restoreId e1.id e1.scope e1.epoch w.at0 w.at1))
      have hrv' := verifyTyped_restore cr _ _ _ _ _ _ _ _ hep1 hrv
      obtain ⟨rlog, llog, i1, z1, i2, z2, hl1, hj1, hl2, hj2, hi1, hi12, hz⟩ := w.log r hr0 rsig (by rw [hid, hsc, hep] at hrv; exact hrv)
      have hcase : (e1.wide = true ∧ e1.provisionalLeftMs = none) ∨ (e1.role = "authority" ∧ e1.wide = false) := by
        cases hw : e1.wide
        · exact Or.inr ⟨hr, rfl⟩
        · exact Or.inl ⟨rfl, hp1⟩
      obtain ⟨h', hh⟩ := check_root cr (atLift c now).cuts ((atLift c now).pins d) d.facts (Core.trustedWall now) e1
        w.liftId w.restoreId w.at0 w.at1 rsig w.τ0 w.τ1 r rlog llog i1 z1 i2 z2 w.liftUuid w.restoreUuid k.uuid
        hs.1 hs.2 hep1 w.at0_ok w.at1_ok hrsig w.wait w.trusted hfresh hrfresh hfind hcase hr0 hheld hrv'
        (by rw [hid, hsc, hep]; exact hl1) hj1 (by rw [hid]; exact hl2) hj2 (by rw [hli]; exact hi1) hi12 hz
      exact fin _ h' (Or.inl hh)
  · -- a Command Center cut: with a root, the lift key and the owner; without, it is provisional
    cases hrt' : rt
    · have := k.rootless hrt' (by rw [hr]; decide) (by rw [hr]; decide)
      rw [hp1] at this; simp at this
    · have hs := k.scope (by rw [hr]; decide)
      have hb := k.ccNarrow hrt' hr
      exact keyCase (Or.inr hr) (hwide_of (by rw [hr]; decide)) (by simp [hb]) hs.1 hs.2
  · -- the system's own cut: the lift key and the owner
    have hsc := k.sysScope hr
    exact keyCase (Or.inl hr) (hwide_of (by rw [hr]; decide)) (by simp [hr])
      (by rw [hsc]; exact (device_scope_ok hstart).1) (by rw [hsc]; exact (device_scope_ok hstart).2)

-- ---------------------------------------------------------------- four holders cannot

/-- Clears the join points `do` leaves in the context. -/
elab "lift_clear_jps" : tactic => do
  for _ in [0:3] do
    let g ← Lean.Elab.Tactic.getMainGoal
    let g' ← g.withContext do
      let mut g := g
      for d in (← Lean.getLCtx).decls.toList.reverse do
        if let some d := d then
          if d.userName.toString.startsWith "__do_jp" then
            try g ← g.clear d.fvarId catch _ => pure ()
      return g
    Lean.Elab.Tactic.replaceMainGoal [g']

open Std.Do in
theorem liftKey_triv cr st pins facts w t :
    ⦃⌜True⌝⦄ CutSet.liftKey cr st pins facts w t ⦃post⟨fun _ _ => ⌜True⌝, fun _ _ => ⌜True⌝⟩⦄ := JM.triv _
open Std.Do in
theorem liftKeyOf_triv cr st pins k facts w t s :
    ⦃⌜True⌝⦄ CutSet.liftKeyOf cr st pins k facts w t s ⦃post⟨fun _ _ => ⌜True⌝, fun _ _ => ⌜True⌝⟩⦄ := JM.triv _

theorem get_of_field {v x : JVal} {k : String} (h : v.field? k = some x) : v.get k = x := by
  simp [JVal.get, h]

/-- What removes a wide cut: its own signer's Lift, or a restore by the root. -/
def RootOrSigner (cr : Crypto) (pins : Pins) (body : JVal) (e : CutEntry) : Prop :=
  (∃ sig, (body.get "signature").asStr? = some sig ∧ verifyTyped cr e.key "lift" (body.get "lift") sig = true) ∨
  (∃ r, pins.root = some r ∧
    verifyTyped cr r.key "restore" ((body.get "restore").get "restore") ((body.get "restore").get "signature").text = true)

set_option maxHeartbeats 8000000 in
open Std.Do in
theorem checkLift_wide (cr : Crypto) (st : CutSet) (pins : Pins) (facts : Facts) (body : JVal) (oa : Bool)
    (now : Nat) (hcw : ∀ c ∈ st.cuts, c.wide = true → c.role = "authority") :
    ⦃⌜True⌝⦄ st.checkLift cr pins facts body oa now
    ⦃post⟨fun r _ => ⌜∀ i, (r = .lifts i ∨ ∃ wt, r = .hold i wt) → ∃ c0 ∈ st.cuts, c0.id = i ∧
      (c0.wide = true → RootOrSigner cr pins body c0)⌝,
      fun _ _ => ⌜True⌝⟩⦄ := by
  mvcgen [CutSet.checkLift, CutSet.checkLiftOne, CutSet.rootPath, CutSet.retraction, CutSet.liftE, liftKey_triv,
    liftKeyOf_triv, CutSet.drillLift]
  all_goals
    intro i hi
    try simp (config := {zetaDelta := true}) only [LiftCheck.lifts.injEq, LiftCheck.hold.injEq, reduceCtorEq, or_false,
      false_or, exists_false, exists_and_right, exists_eq', and_true] at hi
  all_goals (try (split at hi <;> simp only [LiftCheck.lifts.injEq, LiftCheck.hold.injEq, reduceCtorEq, or_false,
    false_or, exists_false, exists_and_right, exists_eq', and_true] at hi))
  all_goals
    have hf := ‹List.find? (fun c => some c.id == _) st.cuts = some _›
    refine ⟨_, List.mem_of_find?_eq_some hf, ?_, ?_⟩
    · first
      | exact hi
      | (lift_clear_jps; simp_all; done)
      | (have hx := ‹(if _ = true then _ else _) = LiftCheck.lifts _›
         simp (config := {zetaDelta := true}) only [] at hx
         split at hx <;> simp_all)
      | (exfalso
         have hx := ‹(if _ = true then _ else _) = LiftCheck.hold _ _›
         simp (config := {zetaDelta := true}) only [] at hx
         split at hx <;> simp at hx)
    intro hw
    have hcw0 := hcw _ (List.mem_of_find?_eq_some hf) hw
    first
    | (right
       refine ⟨_, ‹pins.root = some _›, ?_⟩
       have hinc := ‹body.field? "restore" = some _›
       rw [get_of_field hinc]
       first
       | exact ‹verifyTyped cr _ "restore" _ _ = true›
       | simpa (config := {zetaDelta := true}) using ‹¬(!verifyTyped cr _ "restore" _ _) = true›)
    | (left
       have hs := ‹Option.filter _ (body.get "signature").asStr? = some _›
       have hv := ‹verifyTyped cr _ "lift" _ _ = true›
       refine ⟨_, ?_, by simpa (config := {zetaDelta := true}) using hv⟩
       revert hs
       cases (body.get "signature").asStr? <;> simp [Option.filter])
    | (exfalso
       lift_clear_jps
       simp_all; done)

/-- A Lift that removes a wide cut is its signer's own, or carries a restore
signed by the root. -/
theorem wide_lift_of_inv (cr : Crypto) (d : Device) (c : Core) (hu : IdsUnique c.cuts.cuts)
    (hcap : c.cuts.cap = none) (hcw : ∀ x ∈ c.cuts.cuts, x.wide = true → x.role = "authority") (e : CutEntry) (he : e ∈ c.cuts.cuts) (hw : e.wide = true) (body : JVal) (oa : Bool)
    (now : Nat) (c' : Core) (hl : c.liftAt cr d body oa now = (.ok "lifted", c'))
    (hgone : ∀ x ∈ c'.cuts.cuts, x.id ≠ e.id) : RootOrSigner cr ((c.advance now).pins d) body e := by
  have hcap' : (c.advance now).cuts.cap = none := by simpa using hcap
  unfold Core.liftAt at hl
  dsimp only at hl
  split at hl
  · split at hl <;> simp at hl
  · simp at hl
  · simp at hl
  · split at hl <;> simp at hl
  · rename_i cut head heq
    obtain ⟨st', hlo, hcuts, -, -⟩ := lift_none hcap' cut body d.facts.id
    rw [hlo] at hl
    simp only [Prod.mk.injEq] at hl
    obtain ⟨-, rfl⟩ := hl
    have hid : e.id = cut := by
      by_cases hne : e.id = cut
      · exact hne
      · exfalso
        apply hgone e _ rfl
        simp only [raiseFloor_cuts, commitJobs_cuts, hcuts, List.mem_filter, advance_cuts, bne_iff_ne]
        exact ⟨he, hne⟩
    have hspec := JM.ok_of_triple (checkLift_wide cr (c.advance now).cuts ((c.advance now).pins d) d.facts body oa
      (Core.trustedWall now) (by simpa using hcw)) heq
    obtain ⟨c0, hc0, hc0id, hR⟩ := hspec cut (Or.inl rfl)
    rw [advance_cuts] at hc0
    have := IdsUnique.eq hu hc0 he (by rw [hc0id, hid])
    subst this
    exact hR hw

end HeartProofs.Props.Lift
