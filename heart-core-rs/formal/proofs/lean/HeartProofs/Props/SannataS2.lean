-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Props.WardenProof
import HeartProofs.Props.Registry
import HeartProofs.Props.SafetyLift
import HeartProofs.Props.DrillRefund
import HeartProofs.Props.Persistence
import HeartProofs.Props.RegistryLog
import HeartProofs.Props.Asks
/-!
# The protocol 3 parts of the Sannata bounded-harm theorem, on the device

Parts 11 (safety cuts), 16, 17, 19, 21, 22 and 23, each its own theorem,
for any signature check (`Crypto`) and any messages:

* part 11, safety cuts (`sannata_part11_safety`): the parties a safety
  cut's Lift needs, and that none is lifted at once;
* part 16 (`sannata_part16`): a Lift held on a cut that is not the owner's,
  under a root, carries its own `lift` entry under a fresh witnessed head;
  a wide cut's log counts only under a fresh head;
* part 17 (`sannata_part17`): with its salted ID pinned, a device takes a
  wide cut's log only with a `reach` that proves it in the cut's reach;
* part 19 (`sannata_part19`): every approval a Lift carries is an assertion
  over the digest of its action, from a credential in the log, with no two
  places and not the proposer sharing an account;
* part 21 (`sannata_part21`): a drill ended by its salt leaves the count of
  rule 10.5 always, and the device ring only if no 30 days that hold its
  date already hold 2 drills that left it, each dated by its cut; for any
  windows, no 30 days by drill date hold more than 2 of them, and on
  schedule a drill never costs a real cut;
* part 22 (`sannata_part22`): another cut epoch or scratch epoch gives
  another scratch key; a lease with `fresh` and a lapse past the limit raise
  the scratch epoch;
* part 23 (`sannata_part23`): the brain's view reads only the cuts in force
  (not their marks), the lease and the clock, so a drill and a real cut look
  the same until the next cut, and a drill's salt Lift waits like any other.
-/
set_option linter.deprecated.syntax false

namespace HeartProofs.Props
open HeartProofs.Switch
open Std.Do

/-- Part 19. -/
theorem sannata_part19 (cr : Crypto) (st : CutSet) pins facts (w : JVal) oa t (cut : CutEntry) (r : LiftCheck) (s : Nat)
    (h : (CutSet.checkLiftOne cr st pins facts w oa t cut).run0 = (.ok r, s)) : LiftApproved cr pins facts w cut :=
  JM.ok_of_triple (checkLiftOne_approvals cr st pins facts w oa t cut) h

/-- Part 16. -/
theorem sannata_part16 :
    (∀ cr (st : CutSet) pins facts (w : JVal) oa now i wt s, (st.checkLift cr pins facts w oa now).run0 = (.ok (.hold i wt), s) →
      ∀ root, pins.root = some root →
        ∃ e ∈ st.cuts, e.id = i ∧ (e.role ≠ "owner" → LiftLogged cr root w e (st.trusted now))) ∧
    (∀ cr pins (w : JVal) i k role isBroad (logAt t : Nat) s,
      (CutSet.logCounts cr pins w i k role isBroad logAt t).run0 = (.ok true, s) →
        ∃ root, pins.root = some root ∧ (fresh (logAt / 1000000) t = true ∨ (isBroad = true ∧ role ≠ "owner"))) :=
  ⟨fun cr st pins facts w oa now i wt s h => JM.ok_of_triple (checkLift_logged cr st pins facts w oa now) h i wt rfl,
   fun cr pins w i k role isBroad logAt t s h => by
    obtain ⟨root, hr, hf, _⟩ := JM.ok_of_triple (logCounts_ok cr pins w i k role isBroad logAt t) h rfl
    exact ⟨root, hr, hf⟩⟩

/-- Part 17, on the device. -/
theorem sannata_part17 :
    ∀ cr pins (w : JVal) i k role isBroad (logAt t : Nat) s,
      (CutSet.logCounts cr pins w i k role isBroad logAt t).run0 = (.ok true, s) →
        ∃ root, pins.root = some root ∧ ∀ d, root.d = some d → ∃ e, reachOk d (w.get "reach") e = true ∧
          (e = (w.get "log").get "entry" ∨ e = (w.get "rollout").get "entry") :=
  fun cr pins w i k role isBroad logAt t s h => by
    obtain ⟨root, hr, _, hd⟩ := JM.ok_of_triple (logCounts_ok cr pins w i k role isBroad logAt t) h rfl
    exact ⟨root, hr, hd⟩

/-- Part 21. -/
theorem sannata_part21 :
    (∀ {st : CutSet} {i : String} {w : JVal} {sys : String} {wt n : Nat} {st' : CutSet} {c : CutEntry},
      st.cap = none → st.cuts.find? (·.id == i) = some c → ((w.get "lift").field? "drill").isSome = true →
      st.hold i w sys wt = .ok (n, st') →
      st'.wideHistory = st.wideHistory.filter (fun x => !(x.key == c.key && x.id == c.id)) ∧
      st'.capRing = (if drillRefundOk st.drillRefunds c.ageMs then
        st.capRing.filter (fun r => !(r.key == c.key && r.id == c.id)) else st.capRing) ∧
      st'.drillRefunds = (if drillRefundOk st.drillRefunds c.ageMs then st.drillRefunds ++ [c.ageMs]
        else st.drillRefunds) ∧
      st'.drills = st.drills ++ [c.ageMs]) ∧
    (∀ {st : CutSet} {i : String} {w : JVal} {sys : String} {wt n : Nat} {st' : CutSet},
      st.cap = none → ((w.get "lift").field? "drill").isSome = false → st.hold i w sys wt = .ok (n, st') →
      st'.wideHistory = st.wideHistory ∧ st'.capRing = st.capRing ∧ st'.drills = st.drills ∧
        st'.drillRefunds = st.drillRefunds) ∧
    (∀ (st : CutSet) (ms : Nat), ms ≠ 0 →
      (st.elapse ms).1.drills = (st.drills.map (· + ms)).filter (· < DRILL_WINDOW_MS)) ∧
    (∀ (st : CutSet) (ms : Nat), ms ≠ 0 →
      (st.elapse ms).1.drillRefunds = (st.drillRefunds.map (· + ms)).filter (· < DRILL_REFUND_KEEP_MS)) ∧
    type_of% DrillSchedule.drills_never_cost_a_real_cut ∧
    type_of% DrillSchedule.refunds_bounded :=
  ⟨fun hc hf hd h => hold_drill hc hf hd h, fun hc hd h => hold_plain hc hd h, drills_clock,
    drillRefunds_clock, DrillSchedule.drills_never_cost_a_real_cut, DrillSchedule.refunds_bounded⟩

/-- Part 22. -/
theorem sannata_part22 (hinj : ScratchInjective) :
    (∀ (s : ByteArray) (m m' : List ByteArray) (c c' : Core),
      (c.cuts.epoch ≠ c'.cuts.epoch ∨ c.cuts.scratchEpoch ≠ c'.cuts.scratchEpoch) →
      Vectors.scratchKey s c'.cuts.epoch c'.cuts.scratchEpoch m' ≠ Vectors.scratchKey s c.cuts.epoch c.cuts.scratchEpoch m) ∧
    (∀ (st : CutSet) (judged : CutSet.LeaseOk), judged.fresh = true →
      (st.acceptLease judged).scratchEpoch = st.scratchEpoch + 1) ∧
    (∀ (st : CutSet) (before : Int) (step limit : Nat), before ≤ limit → limit < before + step →
      (st.lapseClock (some before) step limit).scratchEpoch = st.scratchEpoch + 1) :=
  ⟨fun s m m' c c' h => scratch_changes2 hinj s m m' h, lease_fresh_erases, lapseClock_erases⟩

/-- Part 23. -/
theorem sannata_part23 :
    (∀ {c c' : Core}, c.cuts.cuts.map (fun e => { e with mark := "" }) = c'.cuts.cuts.map (fun e => { e with mark := "" }) →
      c.lease = c'.lease → c.mono = c'.mono → brainView c = brainView c') ∧
    (∀ (l : JVal) (cut : CutEntry) (x : JVal), CutSet.coolExempt (l.set "drill" x) cut = CutSet.coolExempt l cut) :=
  ⟨fun h1 h2 h3 => drill_view_equal h1 h2 h3, coolExempt_drill⟩

/-- Part 11, safety cuts (rule 13.2). -/
theorem sannata_part11_safety :
    (∀ (pins : Pins) (ks : List String) (cc : Bool) (acc : List String) (w : Nat),
      CutSet.safetyHold pins ks cc acc = some w →
      (w = COOLING_MS ∧ (2 ≤ (sortDedup ks).length ∨ 2 ≤ (sortDedup acc).length ∨
          (cc = true ∧ (1 ≤ (sortDedup ks).length ∨ 1 ≤ (sortDedup acc).length)))) ∨
      (w = SINGLE_PERSON_WAIT_MS ∧ pins.secondOwner = some false ∧
        (1 ≤ (sortDedup ks).length ∨ 1 ≤ (sortDedup acc).length))) ∧
    (∀ (pins : Pins) (cc : Bool), CutSet.safetyHold pins [] cc [] = none) ∧
    (∀ (l : JVal) (cut : CutEntry), cut.role = "owner" → cut.safety = true →
      ((l.get "by").text = "owner" ∨ (l.get "by").text = "command-center") → CutSet.coolExempt l cut = false) ∧
    (∀ cr st pins facts (w : JVal) (cut : CutEntry) o t (people : List Person) r s,
      (CutSet.safetyLift cr st pins facts w cut o t people).run0 = (.ok r, s) →
      ∀ x, r = some x → x = COOLING_MS ∨ x = SINGLE_PERSON_WAIT_MS) :=
  ⟨safetyHold_parties, safetyHold_no_owner, safety_not_exempt,
   fun cr st pins facts w cut o t people r s h => JM.ok_of_triple (safetyLift_spec cr st pins facts w cut o t people) h⟩

/-- The protocol 3 parts, together: on the device parts 11 (safety cuts),
16, 17, 19, 21, 22 and 23; on the log part 17 (`Registry.group_capped_across_ccs`)
and part 20 with its campaign bound (`Asks.asked_few_times`, `Asks.campaign_bound`). -/
def SannataS2 (hinj : ScratchInjective) : Prop :=
  type_of% sannata_part11_safety ∧ type_of% sannata_part16 ∧ type_of% sannata_part17 ∧
  type_of% @sannata_part19 ∧ type_of% sannata_part21 ∧ type_of% (sannata_part22 hinj) ∧ type_of% sannata_part23 ∧
  type_of% @Registry.group_capped_across_ccs ∧ type_of% @Asks.asked_few_times ∧ type_of% @Asks.campaign_bound

theorem sannata_s2 (hinj : ScratchInjective) : SannataS2 hinj :=
  ⟨sannata_part11_safety, sannata_part16, sannata_part17, @sannata_part19, sannata_part21, sannata_part22 hinj,
   sannata_part23, @Registry.group_capped_across_ccs, @Asks.asked_few_times, @Asks.campaign_bound⟩

end HeartProofs.Props
