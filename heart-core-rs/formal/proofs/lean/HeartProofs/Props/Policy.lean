-- SPDX-License-Identifier: Apache-2.0
/-!
# Sannata part 15: a person approves the lease policy, and it ends

A model of the Command Center's lease policies (HEART Command Center 1.0,
Section 4.8; API Standard 7.4 rule 3.5). Each policy has the date a person
last approved it (`approvedAt`) and its end (`expiresAt`, at most 30 days
later). The Command Center signs a lease under a policy only until its end,
and the lease carries the policy's dates.

The events: a person's approval (the owner of their own device's policy in
one step; any other policy by two different persons, acting an hour or more
after the second approval); a change that gives the AI less (the dates stay);
a lease the Command Center signs; and every automatic action (renewals'
bookkeeping, a tripwire's release, its own processes), which changes no
policy. The persons act as they like; time never goes back.

Choices: a policy is named by a string; `own p` says whether `p` is an
owner's policy for their own device. A withdrawn extension is an event that
never happened. Leases are kept as a ghost list.
-/
namespace HeartProofs.Props.Policy

/-- 30 days, the life of an approval, and 1 hour, an extension's hold, in milliseconds. -/
def LIFE_MS : Nat := 30 * 24 * 3600000
def HOLD_MS : Nat := 3600000

structure Pol where
  approvedAt : Nat
  expiresAt : Nat

/-- A lease the Command Center signed: its policy, when, and the policy's
dates it carries. -/
structure Lease where
  pid : String
  at_ : Nat
  approvedAt : Nat
  expiresAt : Nat

/-- A person's approval: the policy, when, by whom, and how long it was held. -/
structure Approval where
  pid : String
  at_ : Nat
  persons : List String
  heldMs : Nat

structure State where
  now : Nat := 0
  pol : String → Option Pol := fun _ => none
  leases : List Lease := []
  approvals : List Approval := []

inductive Event where
  | approve (pid : String) (persons : List String) (heldMs expiresAt : Nat)
  | less (pid : String)
  | lease (pid : String)
  | auto
  | tick (dt : Nat)

/-- A person's approval is valid: the owner alone for their own device; two
different persons and the hour's hold otherwise (4.8 rule 3). -/
def approvalOk (own : String → Bool) (pid : String) (persons : List String) (heldMs : Nat) : Prop :=
  if own pid then persons.length = 1
  else ∃ a b, a ∈ persons ∧ b ∈ persons ∧ a ≠ b ∧ HOLD_MS ≤ heldMs

def set (f : String → Option Pol) (pid : String) (p : Pol) : String → Option Pol :=
  fun q => if q = pid then some p else f q

/-- One step of the Command Center. -/
inductive Step (own : String → Bool) : State → Event → State → Prop
  | approve {s : State} {pid : String} {persons : List String} {heldMs ex : Nat} :
      approvalOk own pid persons heldMs → s.now ≤ ex → ex ≤ s.now + LIFE_MS →
      Step own s (.approve pid persons heldMs ex)
        { s with pol := set s.pol pid ⟨s.now, ex⟩,
                 approvals := s.approvals ++ [⟨pid, s.now, persons, heldMs⟩] }
  | less {s : State} {pid : String} : Step own s (.less pid) s
  | lease {s : State} {pid : String} {p : Pol} : s.pol pid = some p → s.now ≤ p.expiresAt →
      Step own s (.lease pid) { s with leases := s.leases ++ [⟨pid, s.now, p.approvedAt, p.expiresAt⟩] }
  | auto {s : State} : Step own s .auto s
  | tick {s : State} {dt : Nat} : Step own s (.tick dt) { s with now := s.now + dt }

inductive Reach (own : String → Bool) : State → Prop
  | init : Reach own {}
  | step {s s' : State} {ev : Event} : Reach own s → Step own s ev s' → Reach own s'

/-- Only a person's approval moves a policy's dates. -/
theorem approved_only_by_person {own : String → Bool} {s s' : State} {ev : Event} (h : Step own s ev s')
    (hev : ∀ pid persons heldMs ex, ev ≠ .approve pid persons heldMs ex) : s'.pol = s.pol := by
  cases h with
  | approve => exact absurd rfl (hev _ _ _ _)
  | _ => rfl

theorem reach_inv {own : String → Bool} {s : State} (h : Reach own s) :
    (∀ pid p, s.pol pid = some p →
      p.expiresAt ≤ p.approvedAt + LIFE_MS ∧
      ∃ ap ∈ s.approvals, ap.pid = pid ∧ ap.at_ = p.approvedAt ∧ approvalOk own pid ap.persons ap.heldMs) ∧
    (∀ l ∈ s.leases, l.at_ ≤ l.expiresAt ∧ l.expiresAt ≤ l.approvedAt + LIFE_MS ∧
      ∃ ap ∈ s.approvals, ap.pid = l.pid ∧ ap.at_ = l.approvedAt ∧ approvalOk own l.pid ap.persons ap.heldMs) := by
  induction h with
  | init => exact ⟨fun _ _ h => by simp at h, fun _ h => by simp at h⟩
  | @step s s' ev _ hs ih =>
    obtain ⟨hp, hl⟩ := ih
    cases hs with
    | @approve pid persons heldMs ex hok h1 h2 =>
      refine ⟨?_, ?_⟩
      · intro q p hq
        simp only [set] at hq
        by_cases hqp : q = pid
        · simp [hqp] at hq; subst hq; subst hqp
          exact ⟨by simpa using h2, ⟨q, s.now, persons, heldMs⟩, by simp, rfl, rfl, hok⟩
        · simp [hqp] at hq
          obtain ⟨h3, ap, hap, h4⟩ := hp q p hq
          exact ⟨h3, ap, List.mem_append_left _ hap, h4⟩
      · intro l hl'
        obtain ⟨h3, h4, ap, hap, h5⟩ := hl l hl'
        exact ⟨h3, h4, ap, List.mem_append_left _ hap, h5⟩
    | less => exact ⟨hp, hl⟩
    | @lease pid p hq hle =>
      refine ⟨hp, ?_⟩
      intro l hl'
      rcases List.mem_append.mp hl' with hl' | hl'
      · exact hl l hl'
      · simp at hl'; subst hl'
        obtain ⟨h3, ap, hap, h4⟩ := hp pid p hq
        exact ⟨hle, h3, ap, hap, h4⟩
    | auto => exact ⟨hp, hl⟩
    | tick => exact ⟨hp, hl⟩

/-- Sannata part 15 (4.8 rules 2 and 3): every lease the Command Center
signs under a policy is signed at most 30 days after the policy's
`approvedAt`, and that date is the time of a person's approval of the
policy, made as a lift is: the owner of their own device alone, or two
different persons after the hour's hold. Automatic actions never move it
(`approved_only_by_person`). -/
theorem dead_man {own : String → Bool} {s : State} (h : Reach own s) :
    ∀ l ∈ s.leases, l.at_ ≤ l.approvedAt + LIFE_MS ∧
      ∃ ap ∈ s.approvals, ap.pid = l.pid ∧ ap.at_ = l.approvedAt ∧ approvalOk own l.pid ap.persons ap.heldMs := by
  intro l hl
  obtain ⟨h1, h2, h3⟩ := (reach_inv h).2 l hl
  exact ⟨Nat.le_trans h1 h2, h3⟩

end HeartProofs.Props.Policy
