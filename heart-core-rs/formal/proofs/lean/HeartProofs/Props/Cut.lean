-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Props.LiftCheck
import Lean
/-!
# A Cut keeps the invariant (`applyCutInner_spec`)

`apply_cut_inner` changes the cut set in one of four ways: not at all (a
duplicate, `autonomy-stop`, a drill), a confirmation, the upgrade of a
provisional cut, or a new cut. `applyCutInner_spec` shows that each keeps
every cut in force (`Keeps`) and the invariant (`InvCS`). The proof runs
Lean's verification-condition generator on the judge and closes each
condition with the lemmas of Invariant.lean; the small tactics below only
find hypotheses and tidy the context.
-/
set_option linter.deprecated.syntax false
set_option linter.unusedSimpArgs false

namespace HeartProofs.Props
open HeartProofs.Switch
open Std.Do

/-- Clears the join points `do` leaves in the context. -/
elab "clear_jps" : tactic => do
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

/-- Adds `f h` for every hypothesis `h` it applies to (and `f h h'` for pairs, with `pairs`). -/
elab "apply_hyps " f:ident pairs:("pairs")? : tactic => do
  let g ← Lean.Elab.Tactic.getMainGoal
  g.withContext do
    let name ← Lean.Elab.realizeGlobalConstNoOverloadWithInfo f
    let hyps := (← Lean.getLCtx).decls.toList.filterMap id |>.filter (fun d => !d.isImplementationDetail)
    let mut g := g
    let mut facts : Array Lean.Expr := #[]
    if pairs.isSome then
      for a in hyps do
        if (← Lean.Meta.whnfR a.type).isForall then
          for b in hyps do
            if b.type.isAppOf ``Membership.mem then
              try facts := facts.push (← Lean.Meta.mkAppM name #[a.toExpr, b.toExpr]) catch _ => pure ()
    else
      for a in hyps do
        try facts := facts.push (← Lean.Meta.mkAppM name #[a.toExpr]) catch _ => pure ()
    for e in facts do
      let t ← Lean.Meta.inferType e
      let (_, g') ← (← g.assert `hf t e).intro1
      g := g'
    Lean.Elab.Tactic.replaceMainGoal [g]

/-- Clears the hypotheses that print longer than `n` characters (when nothing depends on them). -/
elab "clear_big " n:num : tactic => do
  let g ← Lean.Elab.Tactic.getMainGoal
  let g' ← g.withContext do
    let mut g := g
    for d in (← Lean.getLCtx).decls.toList.reverse do
      if let some d := d then
        if !d.isImplementationDetail then
          let s := toString (← Lean.Meta.ppExpr (← Lean.instantiateMVars d.type))
          if s.length > n.getNat then
            try g ← g.clear d.fvarId catch _ => pure ()
    return g
  Lean.Elab.Tactic.replaceMainGoal [g']

/-- Runs a tactic on each goal; a goal it fails on (also by running out of
recursion depth) stays as it was. -/
elab "safe " t:tactic : tactic => do
  let gs ← Lean.Elab.Tactic.getGoals
  let mut rest := []
  for g in gs do
    Lean.Elab.Tactic.setGoals [g]
    let st ← Lean.Elab.Tactic.saveState
    let ok ← Lean.tryCatchRuntimeEx (do Lean.Elab.Tactic.evalTactic t; pure true) (fun _ => pure false)
    if ok then rest := rest ++ (← Lean.Elab.Tactic.getGoals)
    else
      st.restore
      rest := rest ++ [g]
  Lean.Elab.Tactic.setGoals rest

@[spec] theorem namedSigners_spec (signers : List CutSet.Signer) (named : Option String) :
    ⦃⌜True⌝⦄ CutSet.namedSigners signers named ⦃post⟨fun r _ => ⌜∀ s ∈ r, s ∈ signers⌝, fun _ _ => ⌜True⌝⟩⦄ := by
  mvcgen [CutSet.namedSigners]
  all_goals (intro s hs; (try simp (config := {zetaDelta := true}) only [List.mem_filter] at hs); first | exact hs.1 | exact hs)

@[spec] theorem signerChecks_spec sg facts role scopes byRoot :
    ⦃⌜True⌝⦄ CutSet.signerChecks sg facts role scopes byRoot ⦃post⟨fun _ _ => ⌜True⌝, fun _ _ => ⌜True⌝⟩⦄ := JM.triv _

@[spec] theorem broadcastChecks_spec st key sg now :
    ⦃⌜True⌝⦄ CutSet.broadcastChecks st key sg now ⦃post⟨fun _ _ => ⌜True⌝, fun _ _ => ⌜True⌝⟩⦄ := JM.triv _

theorem sub_mem {l0 l1 : List CutSet.Signer} {x : CutSet.Signer} (h : ∀ s ∈ l1, s ∈ l0) (hx : x ∈ l1) : x ∈ l0 :=
  h x hx

/-- The roles a cut's signer can have. -/
def SignerOk (s : CutSet.Signer) : Prop :=
  s.role ∈ ["owner", "authority", "command-center"] ∧ (s.src = .root → s.role = "authority")

theorem signerOk_of {l : List CutSet.Signer} {x : CutSet.Signer}
    (h : ∀ s ∈ l, s.role ∈ ["owner", "authority", "command-center"] ∧ (s.src = .root → s.role = "authority"))
    (hx : x ∈ l) : SignerOk x := h x hx

/-- A root signer is the pinned root key. -/
def SignerRoot (pins : Pins) (s : CutSet.Signer) : Prop := s.src = .root → ∃ r, pins.root = some r ∧ s.key = r.key

theorem src_beq (a b : CutSet.Src) : (a == b) = true ↔ a = b := by simp

@[spec high] theorem cutSigners_root cr st pins facts w a t :
    ⦃⌜True⌝⦄ CutSet.cutSigners cr st pins facts w a t
    ⦃post⟨fun l _ => ⌜∀ s ∈ l, SignerOk s ∧ SignerRoot pins s⌝, fun _ _ => ⌜True⌝⟩⦄ := by
  unfold CutSet.cutSigners
  mvcgen
  all_goals (intro s hs; try simp (config := {zetaDelta := true}) only [] at *)
  all_goals (try simp only [List.mem_append, List.mem_map, List.mem_cons, List.mem_nil_iff, List.nil_append] at hs)
  all_goals (try simp only [SignerOk, SignerRoot])
  all_goals grind

@[spec] theorem pickSigner_spec cr st pins facts w sg now :
    ⦃⌜True⌝⦄ CutSet.pickSigner cr st pins facts w sg now
    ⦃post⟨fun r _ => ⌜SignerOk r.1 ∧ SignerRoot pins r.1⌝, fun _ _ => ⌜True⌝⟩⦄ := by
  unfold CutSet.pickSigner
  mvcgen [cutSigners_root, namedSigners_spec]
  all_goals (try simp (config := {zetaDelta := true}) only [] at *)
  all_goals
    have hm := List.mem_of_find?_eq_some ‹List.find? _ _ = some _›
    have hn := ‹∀ s ∈ _, s ∈ _› _ hm
    exact ‹∀ s ∈ _, SignerOk s ∧ SignerRoot _ s› _ hn

@[spec] theorem loggedAt_spec cr pins w k :
    ⦃⌜True⌝⦄ CutSet.loggedAt cr pins w k
    ⦃post⟨fun r _ => ⌜r.all (fun p => p.1 < 2 ^ 53) = true⌝, fun _ _ => ⌜True⌝⟩⦄ := by
  mvcgen [CutSet.loggedAt, JM.ok?]
  all_goals simp_all

theorem provenStep_spec cr pins w i k la t :
    ⦃⌜True⌝⦄ CutSet.provenStep cr pins w i k la t ⦃post⟨fun _ _ => ⌜True⌝, fun _ _ => ⌜True⌝⟩⦄ := JM.triv _

@[spec] theorem logCounts_spec cr pins w i k r b la t :
    ⦃⌜True⌝⦄ CutSet.logCounts cr pins w i k r b la t ⦃post⟨fun _ _ => ⌜True⌝, fun _ _ => ⌜True⌝⟩⦄ := JM.triv _

/-- A wide cut's log as it counts is its own log, or none, with an index
below 2^53; it never refuses. -/
@[spec] theorem cutLog_spec cr pins w i k r b t :
    ⦃⌜True⌝⦄ CutSet.cutLog cr pins w i k r b t
    ⦃post⟨fun x _ => ⌜x.2.all (fun p => decide (p.1 < 2 ^ 53)) = true⌝, fun _ _ => ⌜False⌝⟩⦄ := by
  unfold CutSet.cutLog CutSet.loggedAt CutSet.logCounts CutSet.provenRollout
  mvcgen [JM.ok?, judgeAlone_inclusion]
  all_goals (try split) <;> simp_all

/-- A triple whose result needs a fact `P`, read with `P` as a premise. -/
theorem JM.triple_imp {α} {m : JM α} {Q : α → Prop} {P : Prop}
    (h : P → ⦃⌜True⌝⦄ m ⦃post⟨fun a _ => ⌜Q a⌝, fun _ _ => ⌜True⌝⟩⦄) :
    ⦃⌜True⌝⦄ m ⦃post⟨fun a _ => ⌜P → Q a⌝, fun _ _ => ⌜True⌝⟩⦄ := by
  intro s _
  by_cases hP : P
  · have := h hP s True.intro
    simp only [wp, PredTrans.pushExcept, PredTrans.pushArg, StateT.run, Id.run, PredTrans.apply] at this ⊢
    revert this
    generalize ExceptT.run m s = r
    rcases r with ⟨_ | _, _⟩ <;> simp_all
  · simp only [wp, PredTrans.pushExcept, PredTrans.pushArg, StateT.run, Id.run, PredTrans.apply]
    generalize ExceptT.run m s = r
    rcases r with ⟨_ | _, _⟩
    · exact ⟨⟩
    · exact fun hp => absurd hp hP

/-- A triple's result facts, weakened. -/
theorem JM.triple_mono {α} {m : JM α} {Q R : α → Prop}
    (h : ⦃⌜True⌝⦄ m ⦃post⟨fun a _ => ⌜Q a⌝, fun _ _ => ⌜True⌝⟩⦄) (hqr : ∀ a, Q a → R a) :
    ⦃⌜True⌝⦄ m ⦃post⟨fun a _ => ⌜R a⌝, fun _ _ => ⌜True⌝⟩⦄ := by
  intro s _
  have := h s True.intro
  simp only [wp, PredTrans.pushExcept, PredTrans.pushArg, StateT.run, Id.run, PredTrans.apply] at this ⊢
  revert this
  generalize ExceptT.run m s = r
  rcases r with ⟨_ | _, _⟩
  · exact fun _ => ⟨⟩
  · exact fun hq => hqr _ hq

set_option maxHeartbeats 0 in
theorem applyCutAs_spec (cr : Crypto) (st : CutSet) pins facts wrapper now (sg : CutSet.Signal) (signer : CutSet.Signer)
    (h : InvCS pins.root.isSome facts.id st) (hsig : SignerOk signer) (hshape : CutSet.cutShape wrapper = .ok sg) :
    ⦃⌜True⌝⦄ CutSet.applyCutAs cr st pins facts wrapper now sg signer
    ⦃post⟨fun r _ => ⌜Keeps st.cuts r.2.cuts ∧ InvCS pins.root.isSome facts.id r.2⌝, fun _ _ => ⌜True⌝⟩⦄ := by
  have hc := h.cap
  have hL := invCS_iff.1 h
  have hsr := hsig.1
  have hsrt := hsig.2
  mvcgen [CutSet.applyCutAs, CutSet.confirm, provenStep_spec]
  all_goals try simp (config := {zetaDelta := true}) only [idFull_none, memoryFull_none, cutRoom_none, hc,
    remember_cuts, remember_wideHistory, remember_cap, Bool.false_eq_true, ↓reduceIte, invCS_iff,
    apply_ite CutSet.cuts, apply_ite CutSet.wideHistory, apply_ite CutSet.cap, ite_self]
  all_goals (try rw [← hc])
  -- Nothing changed in the cut set.
  all_goals (try exact ⟨Keeps.refl _, hL⟩)
  -- A confirmation.
  all_goals (try (
    have hf := ‹List.find? (fun c => c.id == _ && c.wide && c.role == "authority") st.cuts = some _›
    have ht := List.mem_of_find?_eq_some hf
    have hp := List.find?_some hf
    refine ⟨keeps_map_if h.ids ht ?_ (by simp [SameCut]), inv_confirmL h ht _ ?_⟩ <;>
    (intro c hc'; simp only [Bool.and_eq_true, beq_iff_eq] at hc' hp; rw [hc'.1.1, hp.1.1]); done))
  -- A provisional cut upgraded.
  all_goals (try (
    have hf := ‹List.find? (fun x => x.id == _) st.cuts = some _›
    have ht := List.mem_of_find?_eq_some hf
    have hp := List.find?_some hf
    refine ⟨keeps_map_if h.ids ht (fun c hc' => by simp only [beq_iff_eq] at hc' hp; rw [hc', hp])
      (by simp [SameCut]), inv_upgradeL h ht (by simpa using hp) ?_ ?_ ?_ ?_ ?_ ?_ ?_ ?_⟩
    all_goals clear_jps
    all_goals (try simp (config := {zetaDelta := true}) only [] at *)
    all_goals simp_all [Option.all_map, Option.isSome_map, Function.comp_def]
    done))
  -- A new cut in force.
  all_goals (try refine ⟨Keeps.append _ _, inv_newL h _ _ _ ?_ ?_ ?_ ?_ ?_⟩)
  all_goals clear_jps
  all_goals (try simp (config := {zetaDelta := true}) only [] at *)
  all_goals (try subst_vars)
  all_goals (try apply_hyps find_none_of_eq)
  all_goals (try apply_hyps find_none_of_forall)
  all_goals (try assumption)
  safe (intro c hc' heq; simp_all; done)
  safe (show CutOk _ _ _; apply_hyps cutShape_kind)
  safe (show CutOk _ _ _; apply_hyps cutShape_category)
  safe (show CutOk _ _ _; apply_hyps cutShape_idscope)
  safe (show CutOk _ _ _; apply_hyps List.mem_of_find?_eq_some)
  safe (show CutOk _ _ _; apply_hyps sub_mem pairs)
  safe (show CutOk _ _ _; apply_hyps role_of pairs)
  safe (show CutOk _ _ _; apply_hyps role_of_filter pairs)
  safe (show CutOk _ _ _; refine ⟨?_, ?_, ?_, ?_, rfl, cutCategory_mem ?_ _ _ _, ?_,
      ?_, ?_, ?_, ?_, ?_, ?_, ?_, fun _ => rfl, ?_, fun _ => ?_, ?_, ?_, ?_⟩)
  all_goals (try dsimp only)
  safe assumption
  safe (intro hg; apply cutCategory_gentle; simpa using hg)
  all_goals clear_big 600
  safe (simp_all [KIND3, ROLES, PROVISIONAL_MS, unloggedRecord]; done)
  safe (grind [KIND3, ROLES, PROVISIONAL_MS, unloggedRecord])

theorem applyCutInner_spec (cr : Crypto) (st : CutSet) pins facts wrapper now
    (h : InvCS pins.root.isSome facts.id st) :
    ⦃⌜True⌝⦄ CutSet.applyCutInner cr st pins facts wrapper now
    ⦃post⟨fun r _ => ⌜Keeps st.cuts r.2.cuts ∧ InvCS pins.root.isSome facts.id r.2⌝, fun _ _ => ⌜True⌝⟩⦄ := by
  have hAs : ∀ sg signer jobs, ⦃⌜True⌝⦄ CutSet.applyCutAs cr (st.commitJobs jobs) pins facts wrapper now sg signer
      ⦃post⟨fun r _ => ⌜(SignerOk signer ∧ CutSet.cutShape wrapper = .ok sg) →
        Keeps st.cuts r.2.cuts ∧ InvCS pins.root.isSome facts.id r.2⌝, fun _ _ => ⌜True⌝⟩⦄ := by
    intro sg signer jobs
    apply JM.triple_imp
    intro ⟨hs, hsh⟩
    have := applyCutAs_spec cr (st.commitJobs jobs) pins facts wrapper now sg signer
      (h.of_eq (by simp) (by simp) (by simp)) hs hsh
    simpa using this
  mvcgen [CutSet.applyCutInner, hAs]
  all_goals simp_all
  all_goals (rename_i h0; exact h0.2.of_eq (by simp) (by simp) (by simp))

end HeartProofs.Props
