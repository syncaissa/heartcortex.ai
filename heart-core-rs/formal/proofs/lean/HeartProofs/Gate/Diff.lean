-- SPDX-License-Identifier: Apache-2.0
import HeartProofs.Gate.GateVectors
import HeartProofs.Gate.Props
import HeartProofs.Gate.Mission
import HeartProofs.Gate.Profile
/-!
# The model against the Rust tests

Each check runs the model on the case of a Rust test and asserts the outcome that test asserts on the
Rust Core. All are decided by evaluation. The published gate vectors are in `GateVectors.lean`; the
invariants of `tests/prop_gate.rs` are the theorems of `Basic.lean`, for every level.
-/
namespace HeartProofs.Gate.Diff

section Missions
open HeartProofs.Gate.Mission
/-! ## `tests/preapproved.rs` -/

/-- The steps of the tests have no `timeoutSec`: a long one. -/
def cfgR : Cfg := { at_ := 600, validFor := 300, initiator := 0, timeout := 1000000 }

def run' (es : List E) : M := runM cfgR init es

/-- Simulated, approved by persons 1 and 2, mission started (`ready` of `tests/preapproved.rs`). -/
def ready : List E := [.simulate 7, .approve 1 true, .approve 2 true, .resume]

/-- The same step with `timeoutSec` 1, for the branch-back test. -/
def cfgT : Cfg := { cfgR with timeout := 1 }

/-- `two_different_people_approve_the_step_after_the_simulation`: one approval leaves it waiting; the
same person again, the initiator and a proof that is not a passkey or CIBA are refused; the second
person leaves it approved, not armed. -/
example : (run' [.simulate 7]).status = .awaiting [] := by decide
example : (run' [.simulate 7, .approve 1 true]).status = .awaiting [1] := by decide
example : (run' [.simulate 7, .approve 1 true, .approve 1 true]).status = .awaiting [1] := by decide
example : (run' [.simulate 7, .approve 1 true, .approve 0 true]).status = .awaiting [1] := by decide
example : (run' [.simulate 7, .approve 1 true, .approve 3 false]).status = .awaiting [1] := by decide
example : (run' [.simulate 7, .approve 1 true, .approve 2 true]).status = .approved [1, 2] := by decide

/-- `a_changed_step_needs_new_approvals`: a new simulation with another expected result cancels the
approvals and gives a new step Action. -/
example : let s := run' (ready ++ [.simulate 8]); s.status = .awaiting [] ∧ s.gen = 2 := by decide

/-- `an_approved_step_fires_once_at_its_time`: not before its time; at its time, once; never again. -/
example : (run' (ready ++ [.tick 599])).reads = [] ∧ (run' (ready ++ [.tick 599])).sent = [] := by decide
example : (run' (ready ++ [.tick 600, .readReturn true 600])).sent.length = 1 := by decide
example : (run' (ready ++ [.tick 600, .readReturn true 600])).status = .succeeded := by decide
example : (run' (ready ++ [.tick 600, .readReturn true 600, .tick 610, .tick 2000])).sent.length = 1 := by decide

/-- `a_precondition_false_at_its_time_follows_on_failure`. -/
example : let s := run' (ready ++ [.tick 600, .readReturn false 600]); s.sent = [] ∧ s.status = .failed := by
  decide

/-- `an_approved_step_after_its_window_does_not_fire`. -/
example : let s := run' (ready ++ [.tick 901]); s.sent = [] ∧ s.status = .expired ∧ s.phase = .finished := by
  decide

/-- `a_lockout_a_stop_request_or_stop_prevents_it`: a lockout, the stop request, Stop; a pause, then a
resume inside the window. -/
example : let s := run' (ready ++ [.lockout true, .tick 600]); s.sent = [] ∧ s.status = .failed := by decide
example : let s := run' (ready ++ [.safety true, .tick 600]); s.sent = [] ∧ s.status = .failed := by decide
example : let s := run' (ready ++ [.stop, .tick 600]); s.sent = [] ∧ s.status = .cancelled ∧ s.running = false := by
  decide
example : let s := run' (ready ++ [.pause, .tick 600]); s.sent = [] ∧ s.status = .approved [1, 2] := by decide
example : (run' (ready ++ [.pause, .tick 600, .resume, .tick 601, .readReturn true 601])).sent.length = 1 := by
  decide

/-- `a_cancelled_step_fails_when_due`. -/
example : let s := run' (ready ++ [.cancel, .tick 600]); s.sent = [] ∧ s.status = .cancelled ∧ s.phase = .finished := by
  decide

/-- `a_restart_keeps_the_approval_and_never_fires_twice`. -/
example : (run' (ready ++ [.restart])).status = .approved [1, 2] := by decide
example : (run' (ready ++ [.restart, .tick 600, .readReturn true 600])).sent.length = 1 := by decide
example : (run' (ready ++ [.tick 600, .readReturn true 600, .restart, .tick 1000])).sent.length = 1 := by decide

/-- `stop_while_its_precondition_is_read_sends_nothing`,
`a_stop_request_while_its_precondition_is_read_sends_nothing`,
`a_lockout_or_a_cancel_while_its_precondition_is_read_sends_nothing`. -/
example : let s := run' (ready ++ [.tick 600, .stop, .readReturn true 600]); s.sent = [] ∧ s.status = .cancelled := by
  decide
example : let s := run' (ready ++ [.tick 600, .safety true, .readReturn true 600]); s.sent = [] ∧ s.status = .failed := by
  decide
example : (run' (ready ++ [.tick 600, .cut true, .readReturn true 600])).sent = [] := by decide
example : (run' (ready ++ [.tick 600, .lockout true, .readReturn true 600])).sent = [] := by decide
example : (run' (ready ++ [.tick 600, .cancel, .readReturn true 600])).sent = [] := by decide

/-- `a_pre_approved_step_fires_once_through_a_timeout_and_a_branch_back`. -/
example : let s := runM cfgT init (ready ++ [.tick 600, .tick 602, .reenter, .tick 603,
    .readReturn true 603, .readReturn true 603]); s.sent = [] ∧ s.status = .failed := by decide

/-- `a_definition_changed_after_the_approvals_fires_nothing`. -/
example : let s := run' (ready ++ [.redefine, .tick 600]); s.sent = [] ∧ s.status = .failed := by decide

end Missions

section Profiles
open HeartProofs.Gate.Profile
/-! ## `tests/profile.rs` and the unit tests of `profile.rs` -/

def robot : Card := { robotCard none with modules := ["authority", "safety", "motion", "zones", "permits"] }

/-- `a_missing_required_module_refuses_the_start`. -/
example : ¬ accepts { robot with modules := ["authority", "safety", "motion", "permits"] } := by
  simp [accepts, claimedKnown, known, mobileRobot, space, problemsOf, robot, robotCard, classOk]

/-- `a_looser_limit_refuses_the_start`: maxLeaseSec 2 and 1.5, maxValidSec 3, armWindowSec 31; and
0.8, 2 and 10 start and stay. -/
example : ¬ accepts { robot with maxLeaseMs := some 2000 } := by
  simp [accepts, claimedKnown, known, mobileRobot, space, problemsOf, robot, robotCard, classOk]
example : ¬ accepts { robot with maxLeaseMs := some 1500 } := by
  simp [accepts, claimedKnown, known, mobileRobot, space, problemsOf, robot, robotCard, classOk]
example : ¬ accepts { robot with maxValidSec := some 3 } := by
  simp [accepts, claimedKnown, known, mobileRobot, space, problemsOf, robot, robotCard, classOk]
example : ¬ accepts { robot with armWindowSec := some 31 } := by
  simp [accepts, claimedKnown, known, mobileRobot, space, problemsOf, robot, robotCard, classOk]
example : let c := { robot with maxLeaseMs := some 800, maxValidSec := some 2, armWindowSec := some 10 }
    accepts c ∧ effMaxLeaseMs c = 800 ∧ effMaxValidSec c = 2 ∧ effArmWindowSec c = 10 := by
  refine ⟨?_, by decide, by decide, by decide⟩
  simp [accepts, claimedKnown, known, mobileRobot, space, problemsOf, robot, robotCard, classOk]

/-- `a_looser_brain_refuses_the_start`: brain lease 120, auto mode 301, classes KS-1 and KS-2 refuse;
KS-0 with 60 and 300 starts; `space` allows a day of auto mode. -/
def robotBrain (b : BrainCard) : Card := robotCard (some b)
example : ¬ accepts (robotBrain ⟨some 120, none, none⟩) := by
  simp [accepts, claimedKnown, known, mobileRobot, space, problemsOf, robotBrain, robotCard, Card.brainClass, classRank, classOk]
example : ¬ accepts (robotBrain ⟨none, some 301, none⟩) := by
  simp [accepts, claimedKnown, known, mobileRobot, space, problemsOf, robotBrain, robotCard, Card.brainClass, classRank, classOk]
example : ¬ accepts (robotBrain ⟨none, none, some "KS-1"⟩) := by
  simp [accepts, claimedKnown, known, mobileRobot, space, problemsOf, robotBrain, robotCard, Card.brainClass, classRank, classOk]
example : ¬ accepts (robotBrain ⟨none, none, some "KS-2"⟩) := by
  simp [accepts, claimedKnown, known, mobileRobot, space, problemsOf, robotBrain, robotCard, Card.brainClass, classRank, classOk]
example : accepts (robotBrain ⟨some 60, some 300, some "KS-0"⟩) := by
  simp [accepts, claimedKnown, known, mobileRobot, space, problemsOf, robotBrain, robotCard, Card.brainClass, classRank, classOk]
def spaceDay : Card :=
  { profiles := ["space"], modules := ["authority", "safety", "mission", "power", "redundancy", "recorder", "brain"],
    maxLeaseMs := none, maxValidSec := none, armWindowSec := none, level := none, higher := [],
    brain := some ⟨none, some 86400, none⟩, physical := false }
example : accepts spaceDay := by
  simp [accepts, claimedKnown, known, mobileRobot, space, problemsOf, Card.brainClass, classRank, classOk, spaceDay]

/-- `the_profiles_brain_lease_applies_without_a_brain_object`: 60 s under `mobile-robot`, 300 s with no
profile. -/
example : accepts (robotCard none) ∧ effBrainLeaseSec (robotCard none) = 60 ∧
    effBrainLeaseSec { robotCard none with profiles := [] } = 300 := by
  refine ⟨?_, by decide, by decide⟩
  simp [accepts, claimedKnown, known, mobileRobot, space, problemsOf, robotCard, Card.brainClass, classRank, classOk]

/-- `an_unknown_kill_switch_class_refuses_the_start`: KS-9, ks-1, "" and KS-01 refuse; KS-0 starts. -/
example : ∀ k ∈ ["KS-9", "ks-1", "", "KS-01"], ¬ accepts (robotBrain ⟨none, none, some k⟩) := by
  intro k hk
  simp at hk
  rcases hk with rfl | rfl | rfl | rfl <;>
    simp [accepts, classOk, robotBrain, robotCard, classRank]
example : accepts (robotBrain ⟨none, none, some "KS-0"⟩) := by
  simp [accepts, claimedKnown, known, mobileRobot, space, problemsOf, robotBrain, robotCard, Card.brainClass,
    classRank, classOk]

/-- `offline_ceiling_follows_the_profiles` (profile.rs unit test). -/
def named (ps : List String) : Card := { robot with profiles := ps }
example : offlineCeiling (named []) = 3600 ∧ offlineCeiling (named ["greenhouse"]) = 3600 ∧
    offlineCeiling (named ["mobile-robot"]) = 300 ∧ offlineCeiling (named ["space"]) = 86400 ∧
    offlineCeiling (named ["space", "mobile-robot"]) = 300 ∧
    offlineCeiling (named ["space", "com.acme.rover"]) = 3600 := by decide

/-- `an_unknown_name_starts_without_profile_rules`. -/
example : accepts { named ["greenhouse"] with modules := [] } ∧ claimedKnown (named ["greenhouse"]) = [] := by
  refine ⟨?_, by decide⟩
  simp [accepts, claimedKnown, known, mobileRobot, space, named, robot, robotCard, classOk]

/-- `the_profile_fills_what_the_card_leaves_out` and `defaults_take_the_stricter_number_and_the_first_policy`:
the robot's limits 1, 2, 30 and brain lease 60; with `space` first and `mobile-robot` second, the
stricter numbers; `space` with its own `maxValidSec` 600 keeps it. -/
example : effMaxLeaseMs robot = 1000 ∧ effMaxValidSec robot = 2 ∧ effArmWindowSec robot = 30 ∧
    effBrainLeaseSec (robotBrain ⟨none, none, none⟩) = 60 := by decide
example : let c := { (robotBrain ⟨none, none, none⟩) with profiles := ["space", "mobile-robot"] }
    effMaxLeaseMs c = 1000 ∧ effMaxValidSec c = 2 ∧ effArmWindowSec c = 30 ∧ effBrainLeaseSec c = 60 := by decide
example : let c := { named ["space"] with maxValidSec := some 600 }
    effMaxLeaseMs c = 60000 ∧ effMaxValidSec c = 600 ∧ effArmWindowSec c = 30 := by decide

/-- `a_pre_approved_step_needs_a_profile_that_selects_it` (tests/preapproved.rs): selected under `space`
only; `live` wins when both are claimed. -/
example : preapprovedSteps (named ["space"]) = true ∧ preapprovedSteps (named ["mobile-robot"]) = false ∧
    preapprovedSteps (named ["space", "mobile-robot"]) = false ∧ preapprovedSteps (named []) = false := by decide

end Profiles

section Serve
/-! ## `tests/behaviour.rs` -/

def pump : Cap := ⟨5, .write, false, 0, some [.human, .ai], []⟩
def viewer : Caller := ⟨.human, some 1, 0, [], ["heart.read", "heart.ask"]⟩
def operator : Caller := ⟨.human, some 2, 0, [], ["heart.read", "heart.ask", "heart.invoke", "heart.operate",
  "heart.tend", "heart.admin", "heart.approve"]⟩

/-- `plain_language_never_changes_anything_without_approval`: setting the pump flow in plain words (a
`write`, allowlisted for nothing): nothing is sent, one Action waits, initiated by `ai` for the person. -/
example (D : Content → Digest) :
    let s := step D s0 (.serve operator (.cap pump 40))
    s.sent = [] ∧ s.actions.map (·.status) = [.awaiting] ∧ s.actions.map (·.origin) = [.ai (some 2) .serve] := by
  simp [step, serveStep, serveOut, serveGate, gateDecide, St.apply, St.add, s0, Cap.permits, physicalOf,
    St.mode, modeOf, Kind.isAiOrPeer, scopeOk, operator, pump]

/-- `serve_reaches_no_further_than_the_callers_scopes`: the viewer (`heart.read`, `heart.ask`) is refused,
with no Action, for setting the pump flow (`heart.invoke`), "only suggest" (`putTendingAutonomy`,
`heart.tend`) and adding a passkey (`postPresenceMethods`, `heart.admin`); the operator gets a waiting
`ai` Action for each; the viewer still reads. -/
example (D : Content → Digest) :
    (step D s0 (.serve viewer (.cap pump 40))).actions = [] ∧
    (step D s0 (.serve viewer (.opChange 8 .destructive (some "heart.tend") 3))).actions = [] ∧
    (step D s0 (.serve viewer (.opChange 9 .destructive (some "heart.admin") 0))).actions = [] ∧
    (step D s0 (.serve operator (.cap pump 40))).actions.map (·.origin.kind) = [.ai] ∧
    (step D s0 (.serve operator (.opChange 8 .destructive (some "heart.tend") 3))).actions.map (·.origin.kind) = [.ai] ∧
    (step D s0 (.serve operator (.opChange 9 .destructive (some "heart.admin") 0))).actions.map (·.origin.kind) = [.ai] ∧
    step D s0 (.serve viewer .opRead) = s0 := by
  simp [step, serveStep, serveOut, serveGate, gateDecide, St.apply, St.add, s0, Cap.permits, physicalOf,
    St.mode, modeOf, Kind.isAiOrPeer, scopeOk, operator, viewer, pump, Origin.kind]

end Serve

end HeartProofs.Gate.Diff
