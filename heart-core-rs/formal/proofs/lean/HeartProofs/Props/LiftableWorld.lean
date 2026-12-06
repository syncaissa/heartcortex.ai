-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Props.LiftableCases
import HeartProofs.Props.Clock
/-!
# Proposition 9: the world, and the step from check_lift to the Core

`every_cut_liftable`: in every reachable state, every cut in force either
lapses on the device's own clock, or, after at most one hour of that clock
(the tripwire's wait, rule 13), a Lift exists that the judge accepts and
that removes it. The Lift is the one its row of the table of rule 13 names:

* an owner's cut: the owner, present;
* the system's own cut, a Command Center cut: the Command Center's lift key
  (under a root with its logged certificate), and the owner, present;
* a cut authority's cut under a root, and every wide cut: a restore signed
  by the root, that is by five of the nine key holders (FROST), in the public
  log, then a `lift` entry (rule 14).

With no root, every cut but the owner's and the system's own is provisional
(rule 10.5), so it lapses.

What the world must do is a hypothesis (`World`), each field with its rule:
the key holders sign, the root's holders keep a current lift certificate,
the log and witnesses prove entries, time passes. The Core starts its brain
module only with a valid system ID (`system_id_ok`, rule 1; `Started`), so
`device:<system id>`, the scope of the system's own cuts, is in the switch's
grammar (`device_scope_ok`).

`wide_lift_needs_root_or_signer`: a wide cut leaves the cut set by a Lift
only if the Lift verifies under the key that made the cut (its own
retraction) or carries a restore that verifies under the root key. So, with
fewer than five of the nine root shares (FROST: no root signature), no one
but the cut's own signer removes a wide cut by a Lift.
-/
set_option linter.deprecated.syntax false
set_option linter.unusedSimpArgs false

namespace HeartProofs.Props.Lift
open HeartProofs.Switch
open HeartProofs.Props
open Std.Do

/-- How long the device's own clock runs before the Lift: a day, the longest
hold of a held Lift (a one-person safety Lift, rule 13.2), and longer than a
tripwire's wait (rule 13). -/
abbrev W : Nat := SINGLE_PERSON_WAIT_MS

/-- The pinned lift key (`card.brain.commandCenter.keys.lift`). -/
def liftKeyOf (d : Device) : String := (Pins.fromBrain d.brain d.restoreNeedsOwner).lift

@[simp] theorem pins_lift (d : Device) (c : Core) : (c.pins d).lift = liftKeyOf d := by
  simp [Core.pins, liftKeyOf]

/-- The state a Lift is judged in: the clock ran for `W`, then `advance`. -/
def atLift (c : Core) (now : Nat) : Core := (c.clock W).advance now

/-- The Core starts its brain module only with a valid system ID (`system_id_ok`,
rule 1: `core_impl.rs` refuses to start otherwise). -/
def Started (d : Device) : Prop := systemIdOk d.facts.id = true

theorem device_scope_ok {d : Device} (h : Started d) :
    blen ("device:" ++ d.facts.id) ≤ 200 ∧ scopeValid ("device:" ++ d.facts.id) = true := by
  unfold Started at h
  generalize d.facts.id = s at h ⊢
  have hne : s ≠ "" := by
    intro hs; subst hs
    have he : "".splitOn "." = [""] := by simp [String.splitOn]; unfold String.splitOnAux; simp; rfl
    simp [systemIdOk, he] at h
  simp only [systemIdOk, Bool.and_eq_true, decide_eq_true_eq] at h
  obtain ⟨⟨⟨⟨⟨hlen, _⟩, _⟩, _⟩, _⟩, hall⟩ := h
  have hb : blen ("device:" ++ s) = 7 + blen s := by
    simp [blen, String.utf8ByteSize_append]; rfl
  refine ⟨by omega, ?_⟩
  have hsplit : splitOnce ("device:" ++ s) ':' = some ("device", s) := by
    simp only [splitOnce, String.toList_append]
    have : "device:".toList = ['d', 'e', 'v', 'i', 'c', 'e', ':'] := rfl
    rw [this]
    simp [List.idxOf?, List.findIdx?, List.findIdx?.go, String.ofList_toList]
  have hall2 : (s.toList.all fun c => isAsciiAlnum c || ['.', '_', ':', '-'].contains c) = true := by
    simp only [List.all_eq_true] at hall ⊢
    intro c hc
    have := hall c hc
    simp only [isAsciiAlnum, Bool.or_eq_true, beq_iff_eq] at this ⊢
    rcases this with ((h1 | h1) | h1) | h1
    · exact Or.inl (Or.inl (Or.inl h1))
    · exact Or.inl (Or.inl (Or.inr h1))
    · right; subst h1; decide
    · right; subst h1; decide
  have hnall : ("device:" ++ s == "all") = false := by
    cases hq : ("device:" ++ s == "all")
    · rfl
    · simp only [beq_iff_eq] at hq
      have := congrArg blen hq
      have h3 : blen "all" = 3 := by decide
      rw [hb, h3] at this; omega
  unfold scopeValid
  rw [hnall, hsplit]
  have hne' : s.isEmpty = false := by
    cases hq : s.isEmpty
    · rfl
    · exact absurd (String.isEmpty_iff.1 (by simpa using hq)) hne
  simp only [List.all_eq_true] at hall2
  simp [hne', hlen]
  intro x hx
  have := hall2 x hx
  simpa using this

/-- What the world does for cut `e` of state `c`, the Lift being judged at
wall time `now`. Every field is a hypothesis; each names its rule. -/
structure World (cr : Crypto) (d : Device) (c : Core) (e : CutEntry) (now : Nat) : Type where
  /-- The Lift's and the restore's IDs: fresh UUIDs (rules 13, 14: an ID is used once). -/
  liftId : String
  restoreId : String
  liftUuid : isUuid liftId = true
  restoreUuid : isUuid restoreId = true
  liftFresh : liftId ∉ c.cuts.used
  restoreFresh : restoreId ∉ c.cuts.usedRestores
  /-- The times at which the restore and then the lift are logged, in the
  standard's time grammar (rule 17); the second at least the longest wait of
  rule 13 (72 hours) after the first, and not before the device's trusted time. -/
  at0 : String
  at1 : String
  τ0 : Nat
  τ1 : Nat
  at0_ok : parseRfc3339 at0 = some τ0
  at1_ok : parseRfc3339 at1 = some τ1
  wait : τ0 + WAIT_ALL_MS ≤ τ1
  trusted : (atLift c now).cuts.trusted (Core.trustedWall now) ≤ τ1
  /-- A Lift names the cut's veto epoch, an integer below 2^53 (rules 13, 17). -/
  epoch : e.epoch < 2 ^ 53
  /-- The device pinned the Command Center's lift key (rule 1). -/
  liftPinned : liftKeyOf d ≠ ""
  /-- The lift key's holder signs (rule 17). -/
  signLift : ∀ m, ∃ sig, sigOk (.str sig) = true ∧ cr.verify (liftKeyOf d) m sig = true
  /-- Five of the nine key holders sign with the root (FROST, rule 16; CC 4.2). -/
  signRoot : ∀ r, ((atLift c now).pins d).root = some r →
    ∀ m, ∃ sig, sigOk (.str sig) = true ∧ cr.verify r.key m sig = true
  /-- The root's holders keep a current, logged certificate for `lift` for the
  pinned lift key (rule 16, renewed daily). -/
  cert : ∀ r, ((atLift c now).pins d).root = some r →
    ∃ cert cc hd, certify cr r cert "lift" τ1 ((atLift c now).cuts.trusted (Core.trustedWall now))
        (atLift c now).cuts.revoked d.facts = (do noteHead hd; pure cc) ∧ sameKey cc.key (liftKeyOf d) = true
  /-- The public log and its witnesses (CC 6.1, 6.2): the restore's entry, after
  the cut's own, under a head at `τ0`; then the lift's entry under a later head
  at `τ1`. The witnesses log a restore only with a valid root signature (CC 6.2 rule 2). -/
  log : ∀ r, ((atLift c now).pins d).root = some r → ∀ rsig,
    cr.verify r.key (signedBytes "restore" (restoreObj restoreId e.id e.scope e.epoch at0 at1)) rsig = true →
    ∃ rlog llog i1 z1 i2 z2,
      rlog.field? "entry" = some (restoreEntry restoreId e.id e.scope e.epoch at0 at1 rsig) ∧
      judgeInclusion cr r rlog = (do noteHead τ0; pure { index := i1, size := z1, at_ := τ0 }) ∧
      llog.field? "entry" = some (liftEntry restoreId e.id at1) ∧
      judgeInclusion cr r llog = (do noteHead τ1; pure { index := i2, size := z2, at_ := τ1 }) ∧
      e.logIndex.all (· < i1) = true ∧ i1 < i2 ∧ z1 ≠ z2
  /-- Every Lift beyond the owner's own is in the public log (rule 10.6): the
  Command Center writes the Lift's `lift` entry, and the witnesses cosign a
  head of it no older than an hour on the device's trusted time. -/
  liftLog : ∀ r, ((atLift c now).pins d).root = some r →
    ∃ hh ix pp il zl tl,
      judgeInclusion cr r (keyLiftLog e.id (liftObj liftId e.id e.scope e.epoch "command-center" at1) hh ix pp) =
        (do noteHead tl; pure { index := il, size := zl, at_ := tl }) ∧
      fresh tl ((atLift c now).cuts.trusted (Core.trustedWall now)) = true

-- ---------------------------------------------------------------- list and clock facts

theorem ageCut_id {ms : Nat} {c c' : CutEntry} (h : CutSet.ageCut ms c = some c') : c'.id = c.id := by
  unfold CutSet.ageCut at h
  cases hp : c.provisionalLeftMs with
  | none => simp [hp] at h; subst h; rfl
  | some l => simp only [hp] at h; split at h <;> cases h; rfl

theorem find_of_mem {l : List CutEntry} (hu : IdsUnique l) {e : CutEntry} (he : e ∈ l) :
    l.find? (fun c => c.id == e.id) = some e := by
  induction l with
  | nil => simp at he
  | cons x xs ih =>
    simp only [IdsUnique, List.map_cons, List.nodup_cons, List.mem_map] at hu
    simp only [List.find?_cons]
    rcases List.mem_cons.1 he with rfl | he
    · simp
    · have hne : x.id ≠ e.id := fun h => hu.1 ⟨e, he, h.symm⟩
      have := ih hu.2 he
      have hb : (x.id == e.id) = false := by simpa using hne
      simp only [List.find?_cons, hb]; exact this

/-- In a list with distinct IDs, `find?` of a predicate that only the cut with
one ID meets finds that cut. -/
theorem find_unique {l : List CutEntry} (hu : IdsUnique l) {x : CutEntry} (hx : x ∈ l) (p : CutEntry → Bool)
    (hp : p x = true) (hpid : ∀ y, p y = true → y.id = x.id) : l.find? p = some x := by
  cases hf : l.find? p with
  | none => rw [List.find?_eq_none] at hf; exact absurd hp (by simpa using hf x hx)
  | some y =>
    have hy := List.mem_of_find?_eq_some hf
    have hpy := List.find?_some hf
    rw [IdsUnique.eq hu hy hx (hpid y hpy)]

theorem ids_filterMap_age (l : List CutEntry) (ms : Nat) (hu : IdsUnique l) :
    IdsUnique (l.filterMap (CutSet.ageCut ms)) :=
  List.Nodup.sublist (ids_filterMap l _ (fun _ _ h => ageCut_id h)) hu

/-- After the cooling-off, no Lift stays held: each acted or went with its cut. -/
theorem actHeld_big (cuts : List CutEntry) (held : List HeldLift) (ms : Nat) (hms : ∀ h ∈ held, h.wait ≤ ms) :
    (CutSet.actHeld cuts held ms).2 = [] := by
  unfold CutSet.actHeld
  suffices ∀ (hs : List HeldLift) (c0 : List CutEntry) (h0 : List HeldLift), (∀ h ∈ hs, h.wait ≤ ms) →
      (hs.foldl (fun (acc : List CutEntry × List HeldLift) (h : HeldLift) =>
        let h := { h with ageMs := h.ageMs + ms }
        match acc.1.find? (fun c => c.id == h.cut && c.key == h.key) with
        | none => (acc.1, acc.2)
        | some c =>
          if h.ageMs ≥ h.wait then
            (if c.epoch == h.epoch then acc.1.filter (fun x => !(x.id == h.cut && x.key == h.key)) else acc.1, acc.2)
          else (acc.1, acc.2 ++ [h])) (c0, h0)).2 = h0 from this held cuts [] hms
  intro hs
  induction hs with
  | nil => intro c0 h0 _; rfl
  | cons h rest ih =>
    intro c0 h0 hw
    simp only [List.foldl_cons]
    rw [ih _ _ (fun x hx => hw x (List.mem_cons_of_mem _ hx))]
    have := hw h List.mem_cons_self
    split
    · rfl
    · split
      · split <;> rfl
      · simp only [HeldLift.wait] at *; omega

/-- One held Lift that reached its cooling-off removes its cut, the veto epoch unchanged. -/
theorem actHeld_one (cuts : List CutEntry) (h : HeldLift) (ms : Nat) (x : CutEntry) (hms : h.wait ≤ h.ageMs + ms)
    (hf : cuts.find? (fun c => c.id == h.cut && c.key == h.key) = some x) (he : x.epoch = h.epoch) :
    (CutSet.actHeld cuts [h] ms).1 = cuts.filter (fun c => !(c.id == h.cut && c.key == h.key)) := by
  unfold CutSet.actHeld
  simp only [List.foldl_cons, List.foldl_nil]
  simp [hf, he, HeldLift.wait] at hms ⊢
  simp [hms]

theorem elapse0_held (st : CutSet) (ms : Nat) : (st.elapse0 ms).1.held = st.held := by
  unfold CutSet.elapse0; split <;> rfl

theorem dropEnded_held (st : CutSet) (n : Nat) : (st.dropEndedRevocations n).held = st.held := by
  unfold CutSet.dropEndedRevocations; dsimp only; (repeat' split) <;> rfl

theorem raiseFloor_held (st : CutSet) (a : Nat) : (st.raiseFloor a).held = st.held := by
  unfold CutSet.raiseFloor; split <;> rfl

/-- A held Lift's hold is the hour or a day (rules 13.1 and 13.2). -/
def HeldWaits (c : Core) : Prop := ∀ h ∈ c.cuts.held, h.waitMs = 0 ∨ h.waitMs = SINGLE_PERSON_WAIT_MS

theorem wait_le_W {h : HeldLift} (hw : h.waitMs = 0 ∨ h.waitMs = SINGLE_PERSON_WAIT_MS) : h.wait ≤ W := by
  rcases hw with hw | hw <;> simp [HeldLift.wait, hw, W, SINGLE_PERSON_WAIT_MS, DAY_MS, COOLING_MS]

/-- After a day of the clock no Lift is held. -/
theorem clock_W_held (c : Core) (hw : HeldWaits c) : (c.clock W).cuts.held = [] := by
  simp only [Core.clock, lapseClock_held]
  rw [elapse_eq, if_neg (by decide)]
  exact actHeld_big _ _ _ (fun h hh => wait_le_W (hw h (by rw [elapse0_held] at hh; exact hh)))

theorem atLift_held (c : Core) (now : Nat) (hw : HeldWaits c) : (atLift c now).cuts.held = [] := by
  simp only [atLift, Core.advance, dropEnded_held]; exact clock_W_held c hw

/-- A cut is still in force, aged by the clock, after an hour of the clock,
unless it lapsed or a Lift held for it acted in that hour. -/
theorem clock_lasting {c : Core} (hu : IdsUnique c.cuts.cuts) {e : CutEntry} (he : e ∈ c.cuts.cuts) :
    (∃ e1 ∈ (c.clock W).cuts.cuts, CutSet.ageCut W e = some e1) ∨ ∀ x ∈ (c.clock W).cuts.cuts, x.id ≠ e.id := by
  by_cases hm : ∃ e1 ∈ (c.clock W).cuts.cuts, CutSet.ageCut W e = some e1
  · exact Or.inl hm
  · right
    intro x hx hid
    have hx' := (elapse_cuts_sub _ _ (by decide)).subset (show x ∈ (c.cuts.elapse W).1.cuts by simpa [Core.clock] using hx)
    obtain ⟨y, hy, hyx⟩ := List.mem_filterMap.1 hx'
    have hyid : y.id = e.id := by rw [← ageCut_id hyx, hid]
    have := IdsUnique.eq hu hy he hyid
    subst this
    exact hm ⟨x, hx, hyx⟩

theorem clock_lapse {c : Core} (hu : IdsUnique c.cuts.cuts) {e : CutEntry} (he : e ∈ c.cuts.cuts) {t : Nat}
    (hp : e.provisionalLeftMs = some t) (ms : Nat) (hms : max t 1 ≤ ms) :
    ∀ x ∈ (c.clock ms).cuts.cuts, x.id ≠ e.id := by
  intro x hx hid
  simp only [Core.clock, lapseClock_cuts] at hx
  have hx' := (elapse_cuts_sub _ _ (by omega)).subset hx
  obtain ⟨y, hy, hyx⟩ := List.mem_filterMap.1 hx'
  have hyid : y.id = e.id := by rw [← ageCut_id hyx, hid]
  have := IdsUnique.eq hu hy he hyid
  subst this
  simp [CutSet.ageCut, hp] at hyx
  omega

-- ---------------------------------------------------------------- from check_lift to the Core

/-- A Lift that `check_lift` accepts for cut `i` on a row with no cooling-off
makes `brain_lift_at` lift it. -/
theorem liftAt_of_check (cr : Crypto) (d : Device) (c : Core) (body : JVal) (oa : Bool) (now : Nat) (i : String)
    (hcap : c.cuts.cap = none) (hd : Nat)
    (h : ((c.advance now).cuts.checkLift cr ((c.advance now).pins d) d.facts body oa (Core.trustedWall now)).run0 =
      (.ok (.lifts i), hd)) :
    ∃ c', c.liftAt cr d body oa now = (.ok "lifted", c') ∧ ∀ x ∈ c'.cuts.cuts, x.id ≠ i := by
  have hc' : (c.advance now).cuts.cap = none := by simpa using hcap
  obtain ⟨st', hl, hcuts, -, -⟩ := lift_none hc' i body d.facts.id
  unfold Core.liftAt
  dsimp only
  rw [h]
  dsimp only
  rw [hl]
  refine ⟨_, rfl, ?_⟩
  intro x hx
  simp only [raiseFloor_cuts, commitJobs_cuts, hcuts, List.mem_filter, bne_iff_ne] at hx
  exact hx.2

/-- A complete Lift that `check_lift` holds for a lasting cut `e` makes
`brain_lift_at` hold it, and the clock removes the cut once its hour of
cooling-off has run (rule 13.1). -/
theorem liftAt_of_hold (cr : Crypto) (d : Device) (c : Core) (body : JVal) (oa : Bool) (now : Nat) (e : CutEntry)
    (hcap : c.cuts.cap = none) (hd : Nat) (hu : IdsUnique c.cuts.cuts) (he : e ∈ c.cuts.cuts)
    (hp : e.provisionalLeftMs = none) (hheld : c.cuts.held = [])
    (h : ((c.advance now).cuts.checkLift cr ((c.advance now).pins d) d.facts body oa (Core.trustedWall now)).run0 =
      (.ok (.hold e.id COOLING_MS), hd)) :
    ∃ c', c.liftAt cr d body oa now = (.ok "held", c') ∧ ∀ x ∈ (c'.clock COOLING_MS).cuts.cuts, x.id ≠ e.id := by
  have hc' : (c.advance now).cuts.cap = none := by simpa using hcap
  have hfind : (c.advance now).cuts.cuts.find? (·.id == e.id) = some e := by
    rw [advance_cuts]; exact find_of_mem hu he
  let h0 : HeldLift := ⟨((body.path ["lift", "id"]).asStr?).getD "", e.id, e.key, e.epoch, 0, 0,
    ((body.get "lift").field? "drill").isSome⟩
  have hhold : ∃ n st2, (c.advance now).cuts.hold e.id body d.facts.id COOLING_MS = .ok (n, st2) ∧
      st2.cuts = c.cuts.cuts ∧ st2.held = [h0] := by
    unfold CutSet.hold
    rw [hfind]
    simp only [idFull_none _ hc', Bool.false_eq_true, ↓reduceIte]
    refine ⟨_, _, rfl, by split <;> simp, ?_⟩
    split <;> simp [Core.advance, dropEnded_held, hheld, h0]
  obtain ⟨n, st2, hh, hc2, hh2⟩ := hhold
  unfold Core.liftAt
  dsimp only
  rw [h]
  dsimp only
  rw [hh]
  refine ⟨_, rfl, ?_⟩
  -- one cooling-off later
  generalize hst : (st2.commitJobs (Core.liftJobs ((c.advance now).pins d) body)).raiseFloor hd = st3
  have hc3 : st3.cuts = c.cuts.cuts := by rw [← hst]; simp [hc2]
  have hh3 : st3.held = [h0] := by rw [← hst, raiseFloor_held, commitJobs_held, hh2]
  intro x hx hid
  simp only [Core.clock, lapseClock_cuts] at hx
  rw [elapse_eq, if_neg (by decide)] at hx
  simp only [capsClock_cuts, elapse0_held, hh3] at hx
  rw [elapse0_cuts _ _ (by decide), hc3] at hx
  have hu1 := ids_filterMap_age c.cuts.cuts COOLING_MS hu
  let e' : CutEntry := { e with ageMs := e.ageMs + COOLING_MS }
  have he' : e' ∈ c.cuts.cuts.filterMap (CutSet.ageCut COOLING_MS) :=
    List.mem_filterMap.2 ⟨e, he, by simp [CutSet.ageCut, hp, e']⟩
  have hf' : (c.cuts.cuts.filterMap (CutSet.ageCut COOLING_MS)).find?
      (fun c => c.id == ({ h0 with ageMs := h0.ageMs + COOLING_MS } : HeldLift).cut &&
        c.key == ({ h0 with ageMs := h0.ageMs + COOLING_MS } : HeldLift).key) = some e' :=
    find_unique hu1 he' _ (by simp [e', h0]) (fun y hy => by simp [h0] at hy; simp [e', hy.1])
  rw [actHeld_one _ h0 COOLING_MS e' (by simp [h0, HeldLift.wait]) hf' (by simp [e', h0])] at hx
  simp only [List.mem_filter] at hx
  have hxe : x = e' := IdsUnique.eq hu1 hx.1 he' (by rw [hid])
  subst hxe
  simp [e', h0] at hx

end HeartProofs.Props.Lift
