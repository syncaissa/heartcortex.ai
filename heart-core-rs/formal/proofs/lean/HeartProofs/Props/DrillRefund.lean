-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Props.HeldWait
import HeartProofs.Props.DrillSchedule
/-!
# Every drill ended by its salt is refunded (part 21)

API Standard 7.4 rules 9.7, 10.5 and 11.1 (owner's decision D1). A drill's
salt Lift is held like a real cut's Lift (rule 9.7); when it is held
(`hold_drill`):

* the drill's record leaves the 30-day history of rule 10.5, always: a
  drill ended by its salt never takes the Command Center's one lapsing cut;
* its record leaves the device ring of rule 11.1 only if no 30 days that
  hold its date already hold 2 drills that left it (`drillRefundOk`, over the
  refunds' ages, which age on the clock and are kept 60 days,
  `drillRefunds_clock`), and then its age joins them; otherwise the drill
  stays counted;
* the drill is recorded with its cut's age, so dated by its cut, not by its
  salt Lift (the drill list keeps those younger than 30 days, `drills_clock`).

The ring itself keeps the caps of part 6 (`sannata_part6`). A Lift without
the salt changes neither count (`hold_plain`).

Over a whole run, for any day and 30 days, `DrillSchedule` proves on an
abstract model of this refund that no 30 days, by drill date, ever hold more
than 2 drills off the cap (`refunds_bounded`), and that while the drills keep
to their schedule every drill ended by its salt is off the cap, so a drill
never costs a real cut (`drills_never_cost_a_real_cut`).
-/
set_option linter.deprecated.syntax false
set_option linter.unusedSimpArgs false

namespace HeartProofs.Props
open HeartProofs.Switch

/-- Holding a drill's salt Lift for cut `c`. -/
theorem hold_drill {st : CutSet} {i : String} {w : JVal} {sys : String} {wt n : Nat} {st' : CutSet} {c : CutEntry}
    (hc : st.cap = none) (hf : st.cuts.find? (·.id == i) = some c) (hd : ((w.get "lift").field? "drill").isSome = true)
    (h : st.hold i w sys wt = .ok (n, st')) :
    st'.wideHistory = st.wideHistory.filter (fun x => !(x.key == c.key && x.id == c.id)) ∧
    st'.capRing = (if drillRefundOk st.drillRefunds c.ageMs then
      st.capRing.filter (fun r => !(r.key == c.key && r.id == c.id)) else st.capRing) ∧
    st'.drillRefunds = (if drillRefundOk st.drillRefunds c.ageMs then st.drillRefunds ++ [c.ageMs]
      else st.drillRefunds) ∧
    st'.drills = st.drills ++ [c.ageMs] := by
  unfold CutSet.hold at h
  rw [hf] at h
  simp only [idFull_none _ hc, Bool.false_eq_true, ↓reduceIte, hd] at h
  cases h
  simp

/-- Holding a Lift without a drill's salt changes neither count. -/
theorem hold_plain {st : CutSet} {i : String} {w : JVal} {sys : String} {wt n : Nat} {st' : CutSet}
    (hc : st.cap = none) (hd : ((w.get "lift").field? "drill").isSome = false)
    (h : st.hold i w sys wt = .ok (n, st')) :
    st'.wideHistory = st.wideHistory ∧ st'.capRing = st.capRing ∧ st'.drills = st.drills ∧
      st'.drillRefunds = st.drillRefunds := by
  unfold CutSet.hold at h
  split at h
  · cases h; simp
  · simp only [idFull_none _ hc, Bool.false_eq_true, ↓reduceIte, hd] at h
    cases h
    simp

/-- On the clock each drill ages by the step, and those 30 days old leave. -/
theorem drills_clock (st : CutSet) (ms : Nat) (h0 : ms ≠ 0) :
    (st.elapse ms).1.drills = (st.drills.map (· + ms)).filter (· < DRILL_WINDOW_MS) := by
  rw [elapse_eq, if_neg h0]
  simp only [CutSet.capsClock]
  unfold CutSet.elapse0
  simp [h0]

/-- On the clock each refund ages by the step, and those 60 days old leave. -/
theorem drillRefunds_clock (st : CutSet) (ms : Nat) (h0 : ms ≠ 0) :
    (st.elapse ms).1.drillRefunds = (st.drillRefunds.map (· + ms)).filter (· < DRILL_REFUND_KEEP_MS) := by
  rw [elapse_eq, if_neg h0]
  simp only [CutSet.capsClock]
  unfold CutSet.elapse0
  simp [h0]

end HeartProofs.Props
